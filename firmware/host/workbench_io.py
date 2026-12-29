#!/usr/bin/env python3
"""Talk to a workbench-io main board over USB. macOS and Linux, Python standard library only.

  workbench_io.py [--port PORT] info
  workbench_io.py [--port PORT] status
  workbench_io.py [--port PORT] run BUS PROGRAM.hex [--trigger] [--max-khz N] [--analog CH MV] [--seconds S]
                                      load and run, set the trigger lines and an analog channel if asked, stop, print the
                                      result. Default 0.1 s
  workbench_io.py [--port PORT] run BUS PROGRAM.hex --engine N PROGRAM.hex [--engine N PROGRAM.hex ...]
                                      also load engines 1 to 3. PROGRAM.hex before --engine is engine 0's, which has to
                                      enable the others and give them their pins
  workbench_io.py [--port PORT] analog CH MV [--seconds S]   set one analog channel in millivolts, wait, turn it off
  workbench_io.py [--port PORT] run i2c|swd PROGRAM.hex --practice [--max-khz N]    use the board's own practice target. Target outputs stay off
  workbench_io.py [--port PORT] lights                    what the lights were asked to show, and the UO lines
  workbench_io.py [--port PORT] lights off | test | i2c,busy,pass,...    show these, while nothing runs
  workbench_io.py [--port PORT] stop

The result is printed as result=, in hex. The emulator's host_txn.py builds programs that send one, and decodes it.
PROGRAM.hex has one 16-bit word in hex on each line, as the emulator's assembler writes it. Outputs turn off when the
port closes, so a program cannot be left running after this tool exits. Analog turns off with the program: stop, a fault
and the port closing all turn everything off, and a new run starts with analog off. A program that sends results cannot
keep the trigger output, because UO2 is bit 2 of every result byte: the board stops with reason trigger_result, after
result bits may already have made edges on the trigger output.
"""
import argparse, glob, os, select, sys, termios, time, tty

BUSES = ("spi", "jtag", "swd", "i2c", "uart")
ANALOG_CHANNELS = (1, 2)
SECONDARY_ENGINES = (1, 2, 3)


class BoardError(Exception):
    """The board refused a command, or did not answer."""


class Board:
    def __init__(self, port):
        self.fd = os.open(port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        tty.setraw(self.fd)
        termios.tcflush(self.fd, termios.TCIOFLUSH)
        self.pending = b""

    def close(self):
        os.close(self.fd)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def ask(self, command, timeout=2.0):
        """Send one command. Returns its answer as a dict of text values, or raises BoardError."""
        if "\n" in command:
            raise ValueError("a command is one line")
        end = time.monotonic() + timeout
        data = command.encode("ascii") + b"\n"
        while data:
            if not select.select([], [self.fd], [], max(0, end - time.monotonic()))[1]:
                raise BoardError("the board does not accept data")
            data = data[os.write(self.fd, data):]
        while b"\n" not in self.pending:
            if not select.select([self.fd], [], [], max(0, end - time.monotonic()))[0]:
                raise BoardError("no answer from the board")
            chunk = os.read(self.fd, 4096)
            if not chunk:
                raise BoardError("the board disconnected")
            self.pending += chunk
        line, self.pending = self.pending.split(b"\n", 1)
        kind, _, rest = line.decode("ascii", "replace").strip().partition(" ")
        if kind != "ok":
            raise BoardError(rest or kind)
        return dict(x.partition("=")[::2] for x in rest.split())

    def info(self):
        return self.ask("info")

    def status(self):
        return self.ask("status")

    def stop(self):
        return self.ask("stop")

    def lights(self, show=None):
        """What the lights were asked to show. Nothing measures the lights themselves. With show, asks for "off" or for names
        joined by commas: i2c, spi, swd, jtag, uart, busy, pass, fail, test. Refused while a program or analog output is on."""
        return self.ask("lights" + (f" {show}" if show else ""))

    def _run(self, bus, words, mode, max_khz, engines=None):
        cap = "" if max_khz is None else f" max_khz={max_khz:d}"
        hex_words = lambda program: "".join(f"{w:04x}" for w in program)
        extra = ""
        for engine, program in (engines or {}).items():
            if engine not in SECONDARY_ENGINES:
                raise ValueError(f"engine {engine!r}: expected 1, 2 or 3")
            program = list(program)
            if not 1 <= len(program) <= 256 or not all(0 <= w <= 0xFFFF for w in program):
                raise ValueError(f"engine {engine}: need 1 to 256 words of 16 bits")
            extra += f" engine{engine:d}={hex_words(program)}"
        return self.ask(f"run {bus} " + hex_words(words) + extra + mode + cap)

    def practice(self, bus, words, max_khz=None):
        """Run I2C or SWD against the light microcontroller with connector outputs off.
        max_khz optionally caps the emulator clock for this run (3 to 150000 kHz)."""
        return self._run(bus, words, " practice", max_khz)

    def run(self, bus, words, trigger=False, max_khz=None, engines=None):
        """Load a program and start it. It runs until stop(), a fault, or the port closes. With trigger, the trigger lines
        are on for this program only; if it then sends a result byte, the board stops everything (reason trigger_result), though
        the trigger output follows bit 2 of that byte until it does.
        max_khz optionally caps the emulator clock for this run (3 to 150000 kHz).
        words is engine 0's program. engines optionally maps 1, 2 or 3 to that engine's program. Engine 0's program has to
        enable those engines and give them their pins. An engine left out does not run."""
        return self._run(bus, words, " trigger" if trigger else "", max_khz, engines)

    def analog(self, channel, millivolts, during_run=False):
        """Set analog channel 1 or 2, in millivolts, and answer like status(). 0 turns that channel off; analog turns off
        when both channels are. A refusal raises BoardError and changes nothing: analog_range above 5000 mV, analog_vt for
        more than the target's voltage allows. With during_run, the board sets the channel only while a program is running, and
        otherwise raises BoardError with the reason it stopped."""
        return self.ask(f"analog {channel} {millivolts}" + (" run" if during_run else ""))

    def analog_off(self):
        """Turn both analog channels off. A running program keeps running."""
        return self.ask("analog off")

    def result(self):
        """The bytes the last program has sent so far. They stay readable after it stops."""
        r = self.ask("result", timeout=5.0)
        data = bytes.fromhex(r["bytes"])
        if len(data) != int(r["count"]):
            raise BoardError("the result was cut short")
        if r.get("overflow") == "1":
            raise BoardError(f"the program sent more than the board can store, {len(data)} bytes")
        if "overflow" not in r and r["full"] == "1":
            raise BoardError("the board filled its result buffer and this firmware cannot report overflow")
        return data


def read_program(path):
    with open(path) as f:
        words = [int(x, 16) for x in f.read().split()]
    if not 1 <= len(words) <= 256 or not all(0 <= w <= 0xFFFF for w in words):
        raise ValueError(f"{path}: need 1 to 256 words of 16 bits")
    return words


def find_port():
    ports = sorted(glob.glob("/dev/cu.usbmodem*") + glob.glob("/dev/ttyACM*"))
    if len(ports) != 1:
        raise BoardError(f"found {len(ports)} USB serial ports {ports}, choose one with --port")
    return ports[0]


def clock_cap(text):
    if not text.isascii() or not text.isdecimal() or not 3 <= int(text) <= 150000:
        raise argparse.ArgumentTypeError("expected a whole number from 3 to 150000 kHz")
    return int(text)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--port")
    sub = p.add_subparsers(dest="command", required=True)
    for name in ("info", "status", "stop"):
        sub.add_parser(name)
    r = sub.add_parser("run")
    r.add_argument("bus", choices=BUSES)
    r.add_argument("program")
    r.add_argument("--engine", nargs=2, action="append", default=[], metavar=("N", "PROGRAM.hex"),
                   help="also load engine 1, 2 or 3; may be repeated")
    r.add_argument("--seconds", type=float, default=0.1)
    r.add_argument("--practice", action="store_true", help="use the board's own practice target, with the outputs off")
    r.add_argument("--trigger", action="store_true", help="turn on the trigger lines for this program")
    r.add_argument("--max-khz", type=clock_cap, metavar="N", help="maximum emulator clock for this run, 3 to 150000 kHz")
    r.add_argument("--analog", nargs=2, type=int, metavar=("CHANNEL", "MILLIVOLTS"), help="set an analog channel once the program runs")
    lamps = sub.add_parser("lights")
    lamps.add_argument("show", nargs="?", help="off, test, or names joined by commas")
    a = sub.add_parser("analog")
    a.add_argument("channel", type=int, choices=ANALOG_CHANNELS)
    a.add_argument("millivolts", type=int)
    a.add_argument("--seconds", type=float, default=0.1)
    args = p.parse_args()
    if args.command == "run" and args.practice and (args.trigger or args.analog or args.bus not in ("i2c", "swd")):
        p.error("--practice is for i2c and swd, without --trigger or --analog")
    if args.command == "run":
        numbers = [n for n, _ in args.engine]
        if any(n not in ("1", "2", "3") for n in numbers) or len(set(numbers)) != len(numbers):
            p.error("--engine takes 1, 2 or 3, each once")
        if args.practice and args.engine:
            p.error("--practice runs engine 0 only")
    show = lambda d: print(" ".join(f"{k}={v}" for k, v in d.items()))
    try:
        words = read_program(args.program) if args.command == "run" else None
        engines = {int(n): read_program(path) for n, path in args.engine} if args.command == "run" else {}
        with Board(args.port or find_port()) as board:
            if args.command == "analog":
                first = board.analog(args.channel, args.millivolts)
                show(first)
                if first["state"] != "analog":   # 0 V with nothing on leaves the outputs disconnected
                    return 0
                time.sleep(args.seconds)
                after = board.status()
                show(after)
                if after["state"] != "analog":
                    raise BoardError(f"stopped early: {after['reason']}")
                show(board.stop())
                return 0
            if args.command == "lights":
                show(board.lights(args.show))
                return 0
            if args.command != "run":
                show(getattr(board, args.command)())
                return 0
            if args.practice:
                show(board.practice(args.bus, words, max_khz=args.max_khz))
            else:
                show(board.run(args.bus, words, trigger=args.trigger, max_khz=args.max_khz, engines=engines))
            if args.analog:
                try:
                    show(board.analog(*args.analog, during_run=True))
                except BoardError:
                    if board.status()["state"] == "running":
                        raise   # the setting was refused. Otherwise the run has ended, and its reason is reported below
            time.sleep(args.seconds)
            after = board.status()
            show(after)
            if after["state"] != "running":
                raise BoardError(f"stopped early: {after['reason']}")
            show(board.stop())
            print("result=" + board.result().hex(" "))
            return 0
    except (BoardError, OSError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
