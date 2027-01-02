#!/usr/bin/env python3
"""Whole transactions: the emulator's host_txn.py builds a program, the Python tool sends it to the firmware and the
simulated board, the emulator's real design runs it against a simulated target, and the answer comes back the same way.
Then the shipped SPI, JTAG and UART programs run unchanged: the tests look at what each simulated target received and
at the emulator's outputs, and check that a missing target, backwards buffers, swapped wires or a wrong clock defeat
them.

  test_targets.py <emulator clone>
"""
import bisect, os, subprocess, sys, tempfile, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "../host"))
from workbench_io import Board

I2C = lambda i: (i * 7 + 1) & 0xFF            # what test/targets.c starts with
SWD = lambda a: 0xCAFE0000 + ((a >> 2) & 63) * 0x1235


class SimulatedBoard(unittest.TestCase):
    simulator = os.path.join(HERE, "../build/sim_board_rtl")

    def setUp(self):
        self.sim = subprocess.Popen([self.simulator], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.board = Board(self.sim.stdout.readline().strip())

    def tearDown(self):
        self.board.close()
        self.sim.stdin.close()
        rest = self.sim.stdout.read()
        self.assertEqual(self.sim.wait(10), 0, "a safety rule was broken: " + rest)
        self.sim.stdout.close()

    def control(self, text):
        self.sim.stdin.write(text + "\n")
        self.sim.stdin.flush()
        return self.sim.stdout.readline().strip()

    def attach(self, name):
        self.assertEqual(self.control("target " + name), "1")

    def peek(self, address):
        return int(self.control(f"peek {address:x}"), 16)


class TargetTest(SimulatedBoard):
    def run_program(self, bus, *request, practice=False, max_khz=None):
        args = [sys.executable, os.path.join(self.emulator, "firmware/tools/host_txn.py"), bus, *map(str, request)]
        words = [int(w, 16) for w in subprocess.run(args, capture_output=True, text=True, check=True).stdout.split()]
        if practice:
            self.assertEqual(self.board.practice(bus, words, max_khz=max_khz)["target"], "practice")
        else:
            self.started = self.board.run(bus, words, max_khz=max_khz)
        if max_khz is not None:
            # Read the divider driving the RTL model independently of the firmware's rounded status.
            self.assertLessEqual(150000, max_khz * int(self.control("divider?")))
        end, got = time.monotonic() + 20, b""
        while time.monotonic() < end and 0x02 not in got[::2]:
            time.sleep(0.02)
            got = self.board.result()
        self.assertEqual(self.board.stop()["reason"], "stopped")
        return got

    def decode(self, bus, got, *shape):
        args = [sys.executable, os.path.join(self.emulator, "firmware/tools/host_txn.py"), "decode", bus, *map(str, shape), "--bytes", got.hex(" ")]
        r = subprocess.run(args, capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr

    def i2c(self, address, write=(), read=0, practice=False):
        return self.run_program("i2c", "--address", address, *(["--write", *write] if write else []), "--read", read, practice=practice)

    def test_output_history_and_wire_trace(self):
        self.assertEqual(self.control("trace"), "0")
        self.assertEqual(self.control("trace "), "0")
        self.assertEqual(self.control("trace " + "x" * 1300), "0")
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "trace with spaces")
            self.assertEqual(self.control(f"trace {path}"), "1")
            self.attach("i2c")
            got = self.i2c(0x50, read=1)
            self.assertEqual(got, bytes([1, I2C(0), 2, 0]))
            cycles, *changes = self.control("trace").split()
            self.assertGreater(int(cycles), 0)
            self.assertRegex(changes[0], r"^0:[0-9a-f]+:[0-9a-f]+$")
            with open(path) as trace:
                events = [line.split() for line in trace]
            self.assertEqual(bytes(int(e[2]) for e in events if e[1] == "r"), got)
            self.assertEqual({int(e[4]) for e in events if e[1] == "w"}, {0, 1, 2})

    def test_i2c_read(self):
        self.attach("i2c")
        got = self.i2c(0x50, [0x5A], 16)
        self.assertEqual(got, bytes(x for i in range(16) for x in (1, I2C(0x5A + i))) + b"\x02\x00")
        self.assertEqual(self.decode("i2c", got, "--read", 16)[0], 0)

    def test_i2c_write_then_read_back(self):
        self.attach("i2c")
        data = [0x00, 0xFF, 0xA5, 0x3C]
        self.assertEqual(self.i2c(0x50, [0x20, *data]), b"\x02\x00")
        self.assertEqual([self.peek(0x20 + i) for i in range(5)], data + [I2C(0x24)])
        self.assertEqual(self.i2c(0x50, [0x20], 4)[1:8:2], bytes(data))

    def test_i2c_with_each_pull_setting(self):
        """Reads and writes through the repeater with the pulls the controller chose, including off on both lines and unequal lines."""
        self.attach("i2c")
        for scl, sda, pulls in ((2200, 2200, "scl:off,sda:off"), (10000, 10000, "scl:weak,sda:weak"), (22000, 22000, "scl:strong,sda:strong"),
                                (-1, -1, "scl:strong,sda:strong"), (2200, 22000, "scl:off,sda:strong"), (22000, 2200, "scl:strong,sda:off")):
            with self.subTest(scl=scl, sda=sda):
                self.assertEqual(self.control(f"pulls {scl} {sda}"), "set")
                data = [(scl + 7 * k) & 0xFF for k in range(4)]
                self.assertEqual(self.i2c(0x50, [0x20, *data]), b"\x02\x00")
                self.assertEqual(self.started["pulls"], pulls)
                self.assertEqual(self.i2c(0x50, [0x20], 4)[1:8:2], bytes(data))

    def test_i2c_line_without_any_pull_up_does_not_work(self):
        """With the setting off, only the target's own pull-up raises the line. Take it away during the run's start and nothing answers."""
        self.attach("i2c")
        self.control("pulls 2200 2200")
        self.board.run("i2c", [0xF000])
        self.assertEqual(self.control("line?"), "1 1")
        self.control("pulls -1 2200")
        self.assertEqual(self.control("line?"), "0 1")

    def test_i2c_nobody_there(self):
        self.attach("i2c")
        self.assertEqual(self.i2c(0x51, [0x20], 1), b"\x02\x01")
        self.attach("none")
        self.assertEqual(self.i2c(0x50, [0x20], 1), b"\x02\x01")

    def registers(self, first, count):
        """Read the practice target's registers in a practice run."""
        got = self.i2c(0x2A, [first], count, practice=True)
        self.assertEqual((got[-2:], got[:-2:2]), (b"\x02\x00", b"\x01" * count), got.hex(" "))
        return got[1:-2:2]

    def test_practice_target(self):
        """The practice target needs no external target: VT is 0 V and nothing is on the connector."""
        self.control("vt 0")
        self.attach("none")
        self.assertEqual(self.registers(0x00, 3), bytes([0x57, 0x42, 0x01]))
        self.assertEqual(self.registers(0x03, 2), bytes([0x01, 0x31]))   # I2C; BUSY, PRACTICE, CONTROLLER, from the frame on UO3
        scratch = bytes((i * 29 + 0x80) & 0xFF for i in range(16))       # one program writes at most 15 and the register
        self.assertEqual(self.i2c(0x2A, [0x10, *scratch[:15]], practice=True), b"\x02\x00")
        self.assertEqual(self.i2c(0x2A, [0x1F, scratch[15]], practice=True), b"\x02\x00")
        self.assertEqual(self.registers(0x10, 16), scratch)
        self.assertEqual(self.i2c(0x50, [0x20], 1, practice=True), b"\x02\x01")   # only 0x2A is there

    def test_practice_target_without_brown_out_reset(self):
        self.control("vt 0")
        self.assertEqual(self.control("bor 0"), "set")
        self.assertEqual(self.i2c(0x2A, [0x00], 1, practice=True), b"\x02\x01")

    def test_practice_target_is_parted_in_a_normal_run(self):
        self.attach("i2c")
        self.assertEqual(self.registers(0x00, 1), b"\x57")               # joined, then parked by the next run
        self.assertEqual(self.i2c(0x2A, [0x00], 1), b"\x02\x01")
        self.assertEqual(self.i2c(0x50, [0x20], 1), bytes([1, I2C(0x20), 2, 0]))

    def swd_read(self, address, max_khz=None):
        got = self.run_program("swd", "read", "--address", hex(address), max_khz=max_khz)
        bits = got[1:64:2]
        return got[-1], sum(b << i for i, b in enumerate(bits)), self.decode("swd", got, "--op", "read")[0]

    def swd_works(self, name):
        for volts in (1.8, 3.3, 5.0):             # all three SWD clocks
            self.control(f"vt {volts}")
            self.attach(name)
            for a in (0x20000004, 0x200000FC):
                self.assertEqual(self.swd_read(a), (0, SWD(a), 0))
            self.assertEqual(self.run_program("swd", "write", "--address", "0x20000008", "--value", "0x80000001"), b"\x02\x00")
            self.assertEqual((self.peek(0x20000008), self.peek(0x2000000C)), (0x80000001, SWD(0x2000000C)))
            self.assertEqual(self.swd_read(0x20000008), (0, 0x80000001, 0))

    def test_swd_lenient_target(self):
        self.swd_works("swd-lenient")

    def test_swd_read_with_clock_limit(self):
        self.attach("swd-lenient")
        address = 0x20000004
        self.assertEqual(self.swd_read(address, max_khz=8000), (0, SWD(address), 0))

    @unittest.expectedFailure
    def test_swd(self):
        """host_txn.py does not read DPIDR after the line reset, request debug power or set the access size:
        https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/issues/1060"""
        self.swd_works("swd")

    def test_swd_errors(self):
        self.attach("swd-lenient")
        self.assertEqual(self.run_program("swd", "read", "--address", "0x30000000"), b"\x02\x11")    # FAULT
        self.attach("none")
        self.assertEqual(self.run_program("swd", "read", "--address", "0x20000004"), b"\x02\x12")    # no answer


# ---- the shipped programs, unchanged. They send no strobe, so nothing comes back through the board: the tests look at
# what the target received and at the emulator's output pins. Each check returns its problems, each starting with the
# bus's name, so that a negative test can ask for one.

IDCODE = 0x1F0F01F           # the tap's IDCODE, test/targets.c "jtag"
LINES = ("UIO0", "UIO1", "UIO2", "UIO3", "UIO4", "UIO5", "UIO6", "UIO7", "UO0", "UO1", "UO2", "UI1", "UI2", "UI4")
# The tap controller's next state for TMS = 0 and 1, IEEE 1149.1 figure 6-1, in the order of targets.c
(TLR, RTI, SELECT_DR, CAPTURE_DR, SHIFT_DR, EXIT1_DR, PAUSE_DR, EXIT2_DR, UPDATE_DR,
 SELECT_IR, CAPTURE_IR, SHIFT_IR, EXIT1_IR, PAUSE_IR, EXIT2_IR, UPDATE_IR) = range(16)
TAP_NEXT = {TLR: (RTI, TLR), RTI: (RTI, SELECT_DR), SELECT_DR: (CAPTURE_DR, SELECT_IR), CAPTURE_DR: (SHIFT_DR, EXIT1_DR),
            SHIFT_DR: (SHIFT_DR, EXIT1_DR), EXIT1_DR: (PAUSE_DR, UPDATE_DR), PAUSE_DR: (PAUSE_DR, EXIT2_DR),
            EXIT2_DR: (SHIFT_DR, UPDATE_DR), UPDATE_DR: (RTI, SELECT_DR), SELECT_IR: (CAPTURE_IR, TLR),
            CAPTURE_IR: (SHIFT_IR, EXIT1_IR), SHIFT_IR: (SHIFT_IR, EXIT1_IR), EXIT1_IR: (PAUSE_IR, UPDATE_IR),
            PAUSE_IR: (PAUSE_IR, EXIT2_IR), EXIT2_IR: (SHIFT_IR, UPDATE_IR), UPDATE_IR: (RTI, SELECT_DR)}
TAP_NAME = ("Test-Logic-Reset", "Run-Test/Idle", "Select-DR-Scan", "Capture-DR", "Shift-DR", "Exit1-DR", "Pause-DR", "Exit2-DR", "Update-DR",
           "Select-IR-Scan", "Capture-IR", "Shift-IR", "Exit1-IR", "Pause-IR", "Exit2-IR", "Update-IR")
# jtag_probe.asm: five clocks with TMS high to reset, then the paths between and through its three scans. One bit
# per TCK edge
PROBE_TMS = "1" * 5 + "0100" + "0" * 31 + "1" + "11100" + "0" * 15 + "1" + "1100" + "0" * 8 + "1" + "10"


def lsb_first(value, bits):
    return [(value >> i) & 1 for i in range(bits)]


def cycles_text(n):
    return "none" if n in (0, 255) else str(n)     # the targets report 255 when they saw no edge


def outputs_at(changes, cycle):
    """The emulator's UO and driven UIO at a cycle, from what the trace holds: one entry at each cycle where either
    changed, as (cycle, UIO, UO)."""
    i = bisect.bisect_right(changes[0], cycle) - 1
    return changes[1][i], changes[2][i]


class ShippedProgramTest(SimulatedBoard):
    def image(self, name):
        with open(os.path.join(self.emulator, "firmware/build", name + ".hex")) as f:
            return [int(w, 16) for w in f.read().split()]

    def words(self, address, count):
        return [int(x, 16) for x in self.control(f"peek {address:x} {count}").split()]

    def pins(self):
        """The emulator's UO byte, the UIO it drives, and the connector lines the board and the target drove at once."""
        return [int(x, 16) for x in self.control("pins?").split()]

    def trace(self):
        text = self.control("trace").split()
        entries = [tuple(int(x, 16) for x in e.split(":")) for e in text[1:]]
        return int(text[0]), tuple(map(list, zip(*entries)))      # the cycles run, then (cycles, UIO, UO) as lists

    def start(self, bus, program, target, wiring="ok", slow=1):
        """Attach a target, break the board if asked, and run a shipped program through the Python tool and the firmware."""
        self.attach(target)
        self.assertEqual(self.control("wiring " + wiring), "1")
        self.assertEqual(self.control(f"slow {slow}"), "set")
        return self.board.run(bus, self.image(program))

    def finish(self):
        self.assertEqual(self.board.stop()["reason"], "stopped")
        self.assertEqual(self.control("wiring ok"), "1")
        self.assertEqual(self.control("slow 1"), "set")

    def check(self, problems, ok, message):
        if not ok:
            problems.append(message)

    def fought_over(self, problems, name, mask):
        if mask:
            problems.append(f"{name}: the board and the target drove {', '.join(LINES[k] for k in range(14) if mask >> k & 1)} at the same time")

    # SPI: spi_mode0 to spi_mode3 against a slave in that mode. The firmware gives the emulator 25 MHz, so the
    # programs' 4-cycle SCLK is 6.25 MHz, within the 10 MHz that docs/parts.md allows for SPI with replies
    def spi(self, mode, target=None, wiring="ok"):
        bad, name = [], f"SPI mode {mode}"
        reply = self.start("spi", f"spi_mode{mode}", target or f"spi{mode}", wiring)
        self.check(bad, reply.get("clock_khz") == "25000", f"{name}: the firmware set the emulator's clock to {reply.get('clock_khz', '?')} kHz, expected 25000")
        self.control("cycles 1000")                # the program takes about 200
        bursts, flags, *rest = self.words(0, 10)
        received = [(w & 0xFF, w >> 16) for w in rest[:4]]
        shown = " then ".join(f"0x{b:02x} in {n} clocks" for b, n in received[:min(bursts, 4)])
        self.check(bad, bursts == 2 and received[:2] == [(0xA5, 8), (0x3C, 8)],
                   f"{name}: the target saw {bursts} bursts" + (", MOSI " + shown if shown else "") + ", expected 0xa5 then 0x3c in 8 clocks each")
        for bit, what in ((1, "a burst ended without a whole number of bytes"), (2, "SCLK was at its active level when CS fell"),
                          (4, "MOSI changed in the cycle of a sampling edge"), (8, "a burst had more than 8 clocks")):
            self.check(bad, not flags & bit, f"{name}: {what}")
        half = self.words(10, 1)[0]
        self.check(bad, (half & 0xFF, half >> 8) == (2, 2),
                   f"{name}: the shortest SCLK half-period was {cycles_text(half & 0xFF)} cycles high and {cycles_text(half >> 8)} low, expected 2 and 2")
        uo, _, fought = self.pins()
        miso = rest[5] & 0xFF                       # the target's answer to the second burst
        self.fought_over(bad, name, fought)
        if bursts < 2:
            bad.append(f"{name}: UO shows 0x{uo:02x}, and the target got no second burst to answer")
        else:
            self.check(bad, uo == miso, f"{name}: UO shows 0x{uo:02x} after the program, expected the target's MISO reply 0x{miso:02x}")
        self.finish()
        return bad

    def test_spi(self):
        for mode in range(4):
            self.assertEqual(self.spi(mode), [])

    def test_spi_target_in_another_mode(self):
        """The slave samples with its mode's clock polarity and phase: a program of another mode does not decode."""
        for mode in range(4):
            self.assertTrue(self.spi(mode, target=f"spi{(mode + 2) % 4}"))

    # JTAG: jtag_probe against one tap with a 6-bit instruction register
    def jtag(self, target="jtag", wiring="ok"):
        bad, name = [], "JTAG"
        reply = self.start("jtag", "jtag_probe", target, wiring)
        self.check(bad, reply.get("clock_khz") == "50000", f"{name}: the firmware set the emulator's clock to {reply.get('clock_khz', '?')} kHz, expected 50000")
        self.control("cycles 600")                 # the program takes 128
        edges, flags, pulses, state, ir, counts, scans, idcode, ir_info = self.words(0, 9)
        ir_len, ir_capture, start = ir_info & 0xFF, ir_info >> 8 & 0xFF, ir_info >> 16
        record = self.words(0x100, 2 * edges)
        tms = [(r >> 4) & 1 for r in record[1::2]]
        seen = [r & 15 for r in record[1::2]]
        # The reset and the scans: the TMS bits are the program's, and the tap's states follow from them alone
        if "".join(map(str, tms)) != PROBE_TMS:
            bad.append(f"{name}: {edges} TCK edges with TMS {''.join(map(str, tms))}, expected {PROBE_TMS}")
        else:
            expected, before = [], [start]
            for t in tms:
                expected.append(TAP_NEXT[before[-1]][t])
                before.append(expected[-1])
            before.pop()
            first = next((k for k in range(len(seen)) if seen[k] != expected[k]), None)
            if first is not None:
                bad.append(f"{name}: after TCK edge {first} the tap is in state {TAP_NAME[seen[first]]}, "
                           f"but TMS alone puts it in state {TAP_NAME[expected[first]]} (IEEE 1149.1 figure 6-1)")
            self.check(bad, expected[4] == TLR, f"{name}: five TCK edges with TMS high left the tap in state {TAP_NAME[expected[4]]}, not Test-Logic-Reset")
            # What the probe reported on UO at each scan position: the sample it writes is on UO at the TCK edge that
            # takes the next bit, including where consecutive bits are equal
            changes = self.trace()[1]
            update_ir = expected.index(UPDATE_IR)
            idcode_scan = [k for k in range(len(tms)) if before[k] == SHIFT_DR and k < update_ir]
            bypass_scan = [k for k in range(len(tms)) if before[k] == SHIFT_DR and k > update_ir]
            ir_scan = [k for k in range(len(tms)) if before[k] == SHIFT_IR]
            for what, positions, bits in (("IDCODE scan", idcode_scan, lsb_first(IDCODE, 32)),
                                          ("IR scan", ir_scan, lsb_first(ir_capture, ir_len) + [1] * (16 - ir_len)),
                                          ("BYPASS scan", bypass_scan, [0] + lsb_first(0x4B, 8))):
                got = [outputs_at(changes, record[2 * k])[1] for k in positions]
                self.check(bad, got == [4 * b for b in bits], f"{name}: on UO the {what} read "
                           f"{''.join('1' if u == 4 else '0' if u == 0 else '?' for u in got)} LSB first, expected {''.join(map(str, bits))}")
        # What the tap clocked in: all ones select BYPASS, then 0x4B goes through its one bit
        self.check(bad, ir == (1 << ir_len) - 1 and counts & 0xFF == 1, f"{name}: the instruction register holds 0x{ir:x} after {counts & 0xFF} updates, "
                   f"expected all ones, BYPASS, after one")
        scan = [self.words(0x10 + 4 * n, 4) for n in range(min(scans, 4))]
        self.check(bad, scans == 2 and len(scan) == 2 and scan[1][0] == (1 << ir_len) - 1 and scan[0][0] not in (0, (1 << ir_len) - 1),
                   f"{name}: {scans} DR scans under instructions {' '.join(hex(s[0]) for s in scan)}, expected one after the reset's IDCODE and one under BYPASS")
        if len(scan) == 2:
            self.check(bad, scan[0][1:] == [32, 0, IDCODE], f"{name}: the first DR scan shifted in {scan[0][2]:#x} and out 0x{scan[0][3]:08x} in {scan[0][1]} clocks, expected 0 and the IDCODE 0x{IDCODE:08x} in 32")
            self.check(bad, scan[1][1:] == [9, 0x4B, 0x96], f"{name}: the BYPASS scan shifted in 0x{scan[1][2]:x} and out 0x{scan[1][3]:x} in {scan[1][1]} clocks, "
                       f"expected 0x4b LSB first then a 0, and the captured 0 followed by 0x4b LSB first (0x96), in 9")
        self.check(bad, not flags & 3, f"{name}: TMS or TDI changed in the cycle of a TCK rising edge, with no setup time")
        self.check(bad, pulses & 0xFF == 1, f"{name}: the shortest TCK high pulse was {cycles_text(pulses & 0xFF)} cycles, expected 1")
        self.check(bad, state == RTI, f"{name}: the tap ended in state {TAP_NAME[state] if state < 16 else state}, expected Run-Test/Idle")
        self.fought_over(bad, name, self.pins()[2])
        self.finish()
        return bad

    def test_jtag(self):
        self.assertEqual(self.jtag(), [])

    # UART: 8N1 at 1 Mbaud, which is 50 emulator cycles per bit at the 50 MHz the firmware selects
    def uart_tx(self, target="uart", wiring="ok", slow=1):
        bad, name = [], "UART"
        reply = self.start("uart", "uart_tx", target, wiring, slow)
        self.check(bad, reply.get("clock_khz") == "50000", f"{name}: the firmware set the emulator's clock to {reply.get('clock_khz', '?')} kHz, expected 50000")
        self.control("cycles 1500")                # the program takes 979
        frames, flags, *data = self.words(0, 10)
        data = data[:min(frames, 8)]
        shown = " ".join(f"0x{d & 0xFF:02x}" + (" with a bad stop bit" if d >> 8 else "") for d in data)
        self.check(bad, frames == 2 and [d & 0xFF for d in data] == [0x5A, 0xA5] and not flags,
                   f"{name}: the target decoded {frames} frames" + (": " + shown if shown else "") + ", expected 5a then a5 with clean stop bits")
        # The framing on UO0 in emulator cycles: every bit of both frames lasts 50
        cycles, changes = self.trace()
        level = [outputs_at(changes, c)[1] & 1 for c in range(cycles)]
        starts, c = [], 1                   # a falling edge, then nothing until the stop bit
        while c < cycles - 500:
            if not level[c] and level[c - 1]:
                starts.append(c)
                c += 450
            else:
                c += 1
        for i, byte in enumerate((0x5A, 0xA5)):
            if i >= len(starts):
                break
            s = starts[i]
            bits = [0] + lsb_first(byte, 8) + [1]
            wrong = next((k * 50 + off for k in range(10) for off in (0, 25, 49) if level[s + k * 50 + off] != bits[k]), None)
            self.check(bad, wrong is None, f"{name}: frame {i} on UO0 is wrong {wrong} cycles after its start bit: the bits do not each last 50 cycles, as 8N1 at 1 Mbaud needs at 50 MHz")
        self.check(bad, len(starts) >= 2, f"{name}: UO0 carried {len(starts)} start bits, expected 2")
        self.fought_over(bad, name, self.pins()[2])
        self.finish()
        return bad

    def test_uart_tx(self):
        self.assertEqual(self.uart_tx(), [])

    def uart_rx(self, byte=0x3C, target="uart", wiring="ok", slow=1):
        bad, name = [], "UART"
        reply = self.start("uart", "uart_rx", target, wiring, slow)
        self.check(bad, reply.get("clock_khz") == "50000", f"{name}: the firmware set the emulator's clock to {reply.get('clock_khz', '?')} kHz, expected 50000")
        self.control("cycles 200")                 # by then the program is waiting for a start bit
        self.check(bad, self.control(f"send {byte:02x}") == "1", f"{name}: the target cannot send through UI1")
        self.control("cycles 600")                 # a frame is 500 cycles
        uo, uio, fought = self.pins()
        self.check(bad, uo == byte, f"{name}: UO shows 0x{uo:02x} after the target sent 0x{byte:02x} through UI1")
        self.check(bad, not uio & 6, f"{name}: the emulator left UIO at 0x{uio:02x}: a sample mark is still high, or it flagged a framing error")
        status = self.peek(10)
        self.check(bad, status == byte << 8 | 2, f"{name}: the target's transmitter is in state {status & 0xFF} with 0x{status >> 8:02x}, expected done")
        self.fought_over(bad, name, fought)
        self.finish()
        return bad

    def test_uart_rx(self):
        self.assertEqual(self.uart_rx(), [])

    # Negative cases: each bus passes with its target, and fails with the target removed, the buffers backwards, the
    # data wires swapped, or (UART) a clock other than the firmware's. The problems are bounded and name the bus.
    def defeated(self, bus, problems):
        self.assertTrue(problems, "the check still passed")
        self.assertLessEqual(len(problems), 7, problems)
        for p in problems:
            self.assertTrue(p.startswith(bus + ":") or p.startswith(bus + " "), p)

    def test_spi_negative_cases(self):
        self.defeated("SPI", self.spi(0, target="none"))
        self.defeated("SPI", self.spi(0, wiring="reversed"))
        self.defeated("SPI", self.spi(0, wiring="swapped"))

    def test_jtag_negative_cases(self):
        self.defeated("JTAG", self.jtag(target="none"))
        self.defeated("JTAG", self.jtag(wiring="reversed"))
        self.defeated("JTAG", self.jtag(wiring="swapped"))

    def test_uart_negative_cases(self):
        self.defeated("UART", self.uart_tx(target="none"))
        self.defeated("UART", self.uart_tx(wiring="reversed"))
        self.defeated("UART", self.uart_tx(wiring="swapped"))
        self.defeated("UART", self.uart_rx(target="none"))
        self.defeated("UART", self.uart_rx(wiring="reversed"))
        self.defeated("UART", self.uart_rx(wiring="swapped"))

    def test_uart_with_the_clock_halved(self):
        """The target keeps real time, so the programs' 50 cycles per bit only make 1 Mbaud at the firmware's 50 MHz."""
        self.defeated("UART", self.uart_tx(slow=2))
        self.defeated("UART", self.uart_rx(slow=2))


if __name__ == "__main__":
    SimulatedBoard.emulator = sys.argv.pop(1)
    unittest.main()
