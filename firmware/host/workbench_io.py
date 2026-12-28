#!/usr/bin/env python3
"""Talk to a workbench-io main board over USB. macOS and Linux, Python standard library only.

  workbench_io.py [--port PORT] info
  workbench_io.py [--port PORT] status
  workbench_io.py [--port PORT] run BUS PROGRAM.hex [--seconds S]   load and run, stop, print the result. Default 0.1 s
  workbench_io.py [--port PORT] stop

The result is printed as result=, in hex. The emulator's host_txn.py builds programs that send one, and decodes it.
PROGRAM.hex has one 16-bit word in hex on each line, as the emulator's assembler writes it. Outputs turn off when the
port closes, so a program cannot be left running after this tool exits.
"""
import argparse, glob, os, select, sys, termios, time, tty

BUSES = ("spi", "jtag", "swd", "i2c", "uart")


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

    def run(self, bus, words):
        """Load a program and start it. It runs until stop(), a fault, or the port closes."""
        return self.ask(f"run {bus} " + "".join(f"{w:04x}" for w in words))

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


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--port")
    sub = p.add_subparsers(dest="command", required=True)
    for name in ("info", "status", "stop"):
        sub.add_parser(name)
    r = sub.add_parser("run")
    r.add_argument("bus", choices=BUSES)
    r.add_argument("program")
    r.add_argument("--seconds", type=float, default=0.1)
    a = p.parse_args()
    show = lambda d: print(" ".join(f"{k}={v}" for k, v in d.items()))
    try:
        words = read_program(a.program) if a.command == "run" else None
        with Board(a.port or find_port()) as board:
            if a.command != "run":
                show(getattr(board, a.command)())
                return 0
            show(board.run(a.bus, words))
            time.sleep(a.seconds)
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
