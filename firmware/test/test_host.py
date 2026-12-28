#!/usr/bin/env python3
"""The Python tool against the firmware and the simulated board, through a virtual serial port."""
import os, select, subprocess, sys, tempfile, time, unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, "../host/workbench_io.py")
sys.path.insert(0, os.path.dirname(TOOL))
from workbench_io import BUSES, Board, BoardError, main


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
        self.assertTrue(select.select([self.sim.stdout], [], [], 2)[0], f"simulator stalled on {text}")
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

    def test_power_up_result(self):
        self.assertEqual(self.board.ask("result"), {"count": "0", "full": "0", "overflow": "0", "bytes": ""})
        self.assertEqual(self.board.result(), b"")

    def test_result(self):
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

    def test_result_at_capacity(self):
        self.board.run("i2c", [0xF000])
        self.control("strobes 4095")
        expected = (bytes(range(256)) * 16)[:-1]
        self.assertEqual(self.board.result(), expected)
        self.control("strobes 1")
        self.assertEqual(self.board.result(), expected + b"\x00")
        r = self.board.ask("result")
        self.assertEqual((r["count"], r["full"], r["overflow"]), ("4096", "1", "0"))
        self.control("strobes 1")
        self.board.stop()
        with self.assertRaisesRegex(BoardError, "more than the board can store"):
            self.board.result()
        r = self.board.ask("result")
        self.assertEqual((r["count"], r["overflow"], bytes.fromhex(r["bytes"])), ("4096", "1", expected + b"\x00"))
        self.board.run("i2c", [0xF000])
        self.assertEqual(self.board.result(), b"")

    def test_legacy_full_result(self):
        with patch.object(self.board, "ask", return_value={"count": "4096", "full": "1", "bytes": "aa" * 4096}):
            with self.assertRaisesRegex(BoardError, "cannot report overflow"):
                self.board.result()

    def test_voltage_change_while_result_write_is_stalled(self):
        self.board.run("swd", [0xF000])
        self.control("strobes 256")
        self.control("tx 7")
        with ThreadPoolExecutor(max_workers=1) as pool:
            result = pool.submit(self.board.result)
            try:
                deadline = time.monotonic() + 1
                while self.control("tx?") != "0":
                    self.assertLess(time.monotonic(), deadline, "the reply never reached the stalled writer")
                self.control("strobes 10")   # arrive after the live snapshot
                self.control("vt 5")
                deadline = time.monotonic() + 1
                while not self.all_off():
                    self.assertLess(time.monotonic(), deadline, "outputs still on with USB stalled")
                self.assertFalse(result.done())
            finally:
                self.control("tx -1")
            self.assertEqual(result.result(2), bytes(range(256)))
        self.assertEqual(self.board.status()["reason"], "voltage_changed")
        self.assertEqual(self.board.result(), bytes(range(256)) + bytes(range(10)))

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

    def test_disconnect_discards_stalled_reply(self):
        self.board.run("swd", [0xF000])
        self.control("tx 2")
        os.write(self.board.fd, b"result\n")
        self.assertTrue(select.select([self.board.fd], [], [], 1)[0])
        self.assertEqual(os.read(self.board.fd, 2), b"ok")
        self.control("unplug")
        self.assertTrue(self.all_off())
        self.control("tx -1")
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


class CliTest(unittest.TestCase):
    def test_prints_final_result_after_stop(self):
        with tempfile.NamedTemporaryFile("w", suffix=".hex") as f:
            f.write("f000\n")
            f.flush()
            with patch("sys.argv", [TOOL, "--port", "sim", "run", "swd", f.name, "--seconds", "0"]), patch("workbench_io.Board") as cls:
                board = cls.return_value.__enter__.return_value
                board.status.return_value = {"state": "running"}
                captured = bytearray([0xa5])

                def stop():
                    captured.append(0x5a)   # last strobe before the clock stops
                    return {"state": "stopped"}

                board.stop.side_effect = stop
                board.result.side_effect = lambda: bytes(captured)
                with redirect_stdout(StringIO()) as output:
                    self.assertEqual(main(), 0)
                self.assertIn("result=a5 5a", output.getvalue().splitlines())


if __name__ == "__main__":
    unittest.main()
