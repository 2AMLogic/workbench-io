#!/usr/bin/env python3
"""The Python tool against the firmware and the simulated board, through a virtual serial port."""
import os, subprocess, sys, tempfile, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, "../host/workbench_io.py")
sys.path.insert(0, os.path.dirname(TOOL))
from workbench_io import BUSES, Board, BoardError


class HostTest(unittest.TestCase):
    def setUp(self):
        self.sim = subprocess.Popen([os.path.join(HERE, "../build/sim_board")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.port = self.sim.stdout.readline().strip()
        self.board = Board(self.port)

    def tearDown(self):
        self.board.close()
        self.sim.stdin.close()
        self.assertEqual(self.sim.wait(5), 0, "a safety rule was broken")
        self.sim.stdout.close()

    def control(self, text):
        self.sim.stdin.write(text + "\n")
        self.sim.stdin.flush()
        return self.sim.stdout.readline().strip()

    def all_off(self):
        return self.control("off?") == "1"

    def refused(self, command, why):
        with self.assertRaises(BoardError) as e:
            self.board.ask(command)
        self.assertEqual(str(e.exception), why)

    def test_every_bus(self):
        self.assertEqual(self.board.info()["buses"].split(","), list(BUSES))
        for bus in BUSES:
            s = self.board.run(bus, [0xF000] * 256)
            self.assertEqual((s["state"], s["bus"]), ("running", bus))
            self.assertFalse(self.all_off())
            self.assertEqual(self.board.stop()["reason"], "stopped")
            self.assertTrue(self.all_off())

    def test_swd_clock_follows_the_target(self):
        for volts, khz in ((1.8, "21428"), (3.3, "21428"), (5.0, "16666")):
            self.control(f"vt {volts}")
            s = self.board.run("swd", [0xF000])
            self.assertEqual(s["clock_khz"], khz)
            self.assertAlmostEqual(int(s["vt_mv"]) / 1000, volts, delta=0.05)

    def test_result(self):
        self.assertEqual(self.board.result(), b"")
        self.board.run("i2c", [0xEE01, 0xEEB4, 0xEE02, 0xEE00])
        time.sleep(0.05)
        self.assertEqual(self.board.result(), bytes.fromhex("01b40200"))
        self.board.stop()
        self.assertEqual(self.board.result(), bytes.fromhex("01b40200"))
        self.board.run("i2c", [0xEE00 | i for i in range(256)])
        time.sleep(0.05)
        self.assertEqual(self.board.result(), bytes(range(256)))
        self.board.run("i2c", [0xF000])
        self.assertEqual(self.board.result(), b"")

    def test_target_removed(self):
        self.board.run("spi", [0xF000])
        self.control("vt 0")
        time.sleep(0.05)
        self.assertEqual(self.board.status()["reason"], "fault")
        self.assertTrue(self.all_off())
        self.refused("run spi f000", "no_target")
        self.assertEqual(self.board.status()["reason"], "no_target")

    def test_computer_goes_away(self):
        self.board.run("spi", [0xF000])
        os.write(self.board.fd, b"half a comm")
        time.sleep(0.05)
        self.control("unplug")
        self.assertTrue(self.all_off())
        self.assertEqual(self.board.status()["reason"], "stopped")

    def test_bad_commands_change_nothing(self):
        self.board.run("i2c", [0xF000])
        for command, why in (("run", "unknown_command"), ("run can f000", "unknown_bus"), ("run  f000", "unknown_bus"), ("run sw f000", "unknown_bus"),
                             ("run swd", "bad_program"), ("run swd ", "bad_program"), ("run swd f00", "bad_program"), ("run swd f00g", "bad_program"),
                             ("run swd " + "f000" * 257, "bad_program"), ("run swd " + "f000" * 5000, "bad_line"), ("stop\0", "bad_line"), ("STOP", "unknown_command")):
            self.refused(command, why)
            self.assertEqual(self.board.status()["state"], "running", command[:20])

    def test_split_and_joined_lines(self):
        os.write(self.board.fd, b"sta")
        time.sleep(0.02)
        os.write(self.board.fd, b"tus\r\n\n")
        self.assertEqual(self.board.info()["state"], "stopped")   # the answer to "status" comes first
        self.board.pending = b""

    def test_command_line(self):
        with tempfile.NamedTemporaryFile("w", suffix=".hex") as f:
            f.write("F000\n" * 3)
            f.flush()
            tool = lambda *a: subprocess.run([sys.executable, TOOL, "--port", self.port, *a], capture_output=True, text=True)
            r = tool("run", "swd", f.name)
            self.assertEqual((r.returncode, len(r.stdout.splitlines())), (0, 4), r.stderr)
            self.assertTrue(self.all_off())
            self.control("vt 0")
            r = tool("run", "swd", f.name)
            self.assertEqual((r.returncode, r.stderr), (1, "error: no_target\n"))


if __name__ == "__main__":
    unittest.main()
