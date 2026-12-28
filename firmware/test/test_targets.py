#!/usr/bin/env python3
"""Whole transactions: the emulator's host_txn.py builds a program, the Python tool sends it to the firmware and the
simulated board, the emulator's real design runs it against a simulated target, and the answer comes back the same way.

  test_targets.py <emulator clone>
"""
import os, subprocess, sys, tempfile, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "../host"))
from workbench_io import Board

I2C = lambda i: (i * 7 + 1) & 0xFF            # what test/targets.c starts with
SWD = lambda a: 0xCAFE0000 + ((a >> 2) & 63) * 0x1235


class TargetTest(unittest.TestCase):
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

    def run_program(self, bus, *request):
        args = [sys.executable, os.path.join(self.emulator, "firmware/tools/host_txn.py"), bus, *map(str, request)]
        words = [int(w, 16) for w in subprocess.run(args, capture_output=True, text=True, check=True).stdout.split()]
        self.board.run(bus, words)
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

    def i2c(self, address, write=(), read=0):
        return self.run_program("i2c", "--address", address, *(["--write", *write] if write else []), "--read", read)

    def test_trace_requires_path(self):
        self.assertEqual(self.control("trace"), "0")
        self.assertEqual(self.control("trace "), "0")
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "trace with spaces")
            self.assertEqual(self.control(f"trace {path}"), "1")
            self.assertTrue(os.path.isfile(path))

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

    def test_i2c_nobody_there(self):
        self.attach("i2c")
        self.assertEqual(self.i2c(0x51, [0x20], 1), b"\x02\x01")
        self.attach("none")
        self.assertEqual(self.i2c(0x50, [0x20], 1), b"\x02\x01")

    def swd_read(self, address):
        got = self.run_program("swd", "read", "--address", hex(address))
        bits = got[1:64:2]
        return got[-1], sum(b << i for i, b in enumerate(bits)), self.decode("swd", got, "--op", "read")[0]

    def swd_works(self, name):
        for volts in (3.3, 5.0):                  # the two SWD clocks
            self.control(f"vt {volts}")
            self.attach(name)
            for a in (0x20000004, 0x200000FC):
                self.assertEqual(self.swd_read(a), (0, SWD(a), 0))
            self.assertEqual(self.run_program("swd", "write", "--address", "0x20000008", "--value", "0x80000001"), b"\x02\x00")
            self.assertEqual((self.peek(0x20000008), self.peek(0x2000000C)), (0x80000001, SWD(0x2000000C)))
            self.assertEqual(self.swd_read(0x20000008), (0, 0x80000001, 0))

    def test_swd_lenient_target(self):
        self.swd_works("swd-lenient")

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


if __name__ == "__main__":
    TargetTest.emulator = sys.argv.pop(1)
    unittest.main()
