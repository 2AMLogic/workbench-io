#!/usr/bin/env python3
"""The Python tool against the firmware and the simulated board, through a virtual serial port."""
import os, select, subprocess, sys, tempfile, time, unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

PULL = {"off": 0, "weak": 1, "strong": 2}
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

    def analog(self):
        """The voltage on both analog outputs, -1 for a disconnected channel."""
        return tuple(int(x) for x in self.control("an?").split())

    def trigger(self):
        """The trigger output's level and the trigger input's state, -1 when off."""
        return tuple(int(x) for x in self.control("trig?").split())

    def wait_until(self, condition):
        deadline = time.monotonic() + 1
        while not condition():
            self.assertLess(time.monotonic(), deadline, "the board did not react")
            time.sleep(0.005)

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

    def bank(self, engine, address=0):
        """The word an engine's bank took in the last load, or -1."""
        return int(self.control(f"bank {engine} {address:x}"))

    def test_one_program_loads_engine_0_only(self):
        self.board.run("spi", [0xF000], engines={1: [0x1111], 2: [0x2222], 3: [0x3333]})
        self.board.run("spi", [0xABCD])
        self.assertEqual([self.bank(e) for e in range(4)], [0xABCD, -1, -1, -1])

    def test_sparse_engines(self):
        s = self.board.run("spi", [0x1234], engines={3: [0x3333, 0x4444]}, trigger=True, max_khz=8000)
        self.assertEqual((s["state"], s["trigger"], s["clock_khz"]), ("running", "on", "7894"))
        self.assertEqual([self.bank(e) for e in range(4)], [0x1234, -1, -1, 0x3333])
        self.assertEqual([self.bank(3, a) for a in (1, 2, 255)], [0x4444, 0xF000, 0xF000])
        # in any order, as typed
        self.board.ask("run i2c f000 engine2=2222 engine1=1111")
        self.assertEqual([self.bank(e) for e in range(4)], [0xF000, 0x1111, 0x2222, -1])

    def test_four_full_programs(self):
        images = [[(e << 12) | i for i in range(256)] for e in range(4)]
        s = self.board.run("uart", images[0], engines=dict(enumerate(images[1:], 1)), trigger=True, max_khz=150000)
        self.assertEqual(s["state"], "running")
        for e in range(4):
            self.assertEqual([self.bank(e, a) for a in (0, 128, 255)], [images[e][a] for a in (0, 128, 255)])

    def test_corrupted_engine_is_load_failed(self):
        engines = {1: [0x1111], 2: [0x2222], 3: [0x3333]}
        for bank in range(4):
            self.control(f"flip {bank * 4096 + 100}")
            with self.assertRaisesRegex(BoardError, "load_failed"):
                self.board.run("spi", [0xF000], engines=engines)
            self.assertTrue(self.all_off())
            self.assertEqual(self.board.status()["reason"], "load_failed")
            self.control("flip -1")
            self.assertEqual(self.board.run("spi", [0xF000], engines=engines)["state"], "running")
            self.board.stop()

    def test_bad_engines_change_nothing(self):
        self.board.run("i2c", [0xF000])
        for command, why in (("engine0=f000", "bad_engine"), ("engine4=f000", "bad_engine"), ("engine=f000", "bad_engine"),
                             ("engine1 f000", "bad_engine"), ("engine1=f000 engine1=f000", "bad_engine"),
                             ("engine1=", "bad_program"), ("engine1=f00", "bad_program"), ("engine2=f00g", "bad_program"),
                             ("engine3=" + "f000" * 257, "bad_program"), ("trigger engine1=f000", "bad_program"),
                             ("engine1=f000 practice", "bad_practice"), ("engine1=f000 max_khz=2", "bad_clock")):
            with self.subTest(command=command[:40]):
                self.refused(f"run swd f000 {command}", why)
                self.assertEqual((self.board.status()["state"], self.board.status()["bus"]), ("running", "i2c"))
        for engines in ({0: [0]}, {4: [0]}, {"1": [0]}, {1: []}, {1: [0] * 257}, {1: [0x10000]}, {1: [-1]}):
            with self.subTest(engines=str(engines)[:40]):
                with self.assertRaises(ValueError):
                    self.board.run("swd", [0xF000], engines=engines)
        self.assertEqual(self.board.status()["bus"], "i2c")

    def test_engine_command_line(self):
        with tempfile.TemporaryDirectory() as folder:
            paths = []
            for e, text in enumerate(("F000", "1111", "2222", "3333", "zz")):
                paths.append(os.path.join(folder, f"{e}.hex"))
                with open(paths[-1], "w") as f:
                    f.write(text + "\n")
            tool = lambda *a: subprocess.run([sys.executable, TOOL, "--port", self.port, "run", "swd", paths[0], *a],
                                             capture_output=True, text=True)
            with ThreadPoolExecutor(max_workers=1) as pool:   # the banks are read while it runs: its stop resets them
                run = pool.submit(tool, "--engine", "3", paths[3], "--engine", "1", paths[1], "--seconds", "1")
                self.wait_until(lambda: self.bank(3) == 0x3333)
                self.assertEqual([self.bank(e) for e in range(4)], [0xF000, 0x1111, -1, 0x3333])
                self.assertEqual(run.result(5).returncode, 0, run.result().stderr)
            for bad in (("--engine", "0", paths[1]), ("--engine", "4", paths[1]), ("--engine", "1"),
                        ("--engine", "1", paths[1], "--engine", "1", paths[2]), ("--engine", "1", paths[1], "--practice")):
                self.assertEqual(tool(*bad).returncode, 2, bad)
            self.assertEqual(tool("--engine", "1", paths[4]).returncode, 1)

    def test_swd_clock_follows_the_target(self):
        for volts, khz in ((1.8, "15000"), (3.3, "16666"), (5.0, "13636")):
            self.control(f"vt {volts}")
            s = self.board.run("swd", [0xF000])
            self.assertEqual(s["clock_khz"], khz)
            self.assertAlmostEqual(int(s["vt_mv"]) / 1000, volts, delta=0.05)

    def test_run_clock_limit(self):
        for bus, baseline in (("spi", 6), ("jtag", 3), ("swd", 9), ("i2c", 3), ("uart", 3)):
            for volts in ((1.75, 1.898, 1.902, 3.8, 3.802, 5.29) if bus == "i2c" else (1.72, 1.898, 1.902, 3.8, 3.802, 5.29)):
                self.control(f"vt {volts}")
                default = baseline
                if bus == "swd":
                    default = 10 if volts < 1.9 else 11 if volts > 3.8 else baseline
                # Divide-by-9 and divide-by-11 fall between whole kHz. Check both adjacent caps.
                ceiling = (150000 + default - 1) // default
                for cap, divider in ((8000, 19), (ceiling - 1, default + 1), (ceiling, default),
                                     (150000, default), (3, 50000), (None, default)):
                    with self.subTest(bus=bus, volts=volts, max_khz=cap):
                        s = self.board.run(bus, [0xF000], trigger=True, max_khz=cap)
                        self.assertEqual(int(self.control("divider?")), divider)
                        for reply in (s, self.board.status()):
                            self.assertEqual((reply["clock_khz"], reply["trigger"]), (str(150000 // divider), "on"))
                            if bus == "uart":
                                self.assertEqual(int(reply["baud"]), 3000000 // divider)

    def test_practice_clock_limit(self):
        for bus, baseline in (("i2c", 3), ("swd", 9)):
            for volts in (0, 5.29):
                self.control(f"vt {volts}")
                for cap, divider in ((8000, 19), (7894, 20), (3, 50000), (150000, baseline), (None, baseline)):
                    with self.subTest(bus=bus, volts=volts, max_khz=cap):
                        s = self.board.practice(bus, [0xDD55], max_khz=cap)
                        self.assertEqual(int(self.control("divider?")), divider)
                        for reply in (s, self.board.status()):
                            self.assertEqual((reply["target"], int(reply["clock_khz"])), ("practice", 150000 // divider))
                        self.assertEqual(self.control("buffers?"), "0")

    def test_bad_clock_preserves_run(self):
        self.board.run("spi", [0xF000], trigger=True)
        before = self.board.analog(1, 1000)
        for mode in ("", " trigger", " practice"):
            for bad in ("", "-1", "+8", "3.5", " 8000", "8000x", "0", "2", "150001", "4294975296", "9" * 100):
                with self.subTest(mode=mode, cap=bad):
                    self.refused(f"run swd f000{mode} max_khz={bad}", "bad_clock")
                    self.assertEqual(self.board.status(), before)
                    self.assertEqual(self.analog(), (1000, 0))
        self.refused("run spi f000 practice max_khz=8000", "bad_practice")
        self.refused("run swd f000 trigger practice max_khz=8000", "bad_program")
        self.assertEqual(self.board.status(), before)

        self.control("vt 0")
        self.board.practice("i2c", [0xF000], max_khz=3)
        self.refused("run swd f000 practice max_khz=2", "bad_clock")
        s = self.board.status()
        self.assertEqual((s["target"], s["bus"], s["clock_khz"]), ("practice", "i2c", "3"))
        self.assertEqual(self.control("buffers?"), "0")

    def pulls(self, scl, sda, stuck=(0, 0)):
        """What the target puts on the two I2C lines: its pull-ups in ohms (-1 for none) and whether either line is shorted."""
        self.control(f"pulls {scl} {sda}")
        self.control(f"stuck {stuck[0]} {stuck[1]}")

    def test_i2c_pull_settings_are_reported(self):
        """Each line's setting, including off, comes back with every running reply. The study's 3.3 V table (docs/i2c-pullups.md)."""
        for scl, sda, want in ((-1, -1, ("strong", "strong")), (22000, 22000, ("strong", "strong")), (10000, 10000, ("weak", "weak")),
                               (2200, 2200, ("off", "off")), (2200, 10000, ("off", "weak")), (10000, 2200, ("weak", "off")), (-1, 2200, ("strong", "off"))):
            with self.subTest(scl=scl, sda=sda):
                self.control("vt 3.3")
                self.pulls(scl, sda)
                s = self.board.run("i2c", [0xF000])
                self.assertEqual((s["state"], s["pulls"]), ("running", f"scl:{want[0]},sda:{want[1]}"))
                self.assertEqual(self.board.status()["pulls"], s["pulls"])
                # I2C_MODE and the link, then each line's weak or strong bit
                self.assertEqual(self.control("pulls?"), f"{PULL[want[0]]} {PULL[want[1]]} 1 {5 | {'off': 0, 'weak': 0x10, 'strong': 0x20}[want[0]] | {'off': 0, 'weak': 0x40, 'strong': 0x80}[want[1]]:x}")
        self.control("vt 3.3"); self.pulls(2200, 10000)
        self.board.run("i2c", [0xF000], engines={1: [0x1234]})
        self.assertEqual(self.board.status()["pulls"], "scl:off,sda:weak")
        # Other buses never report a setting, and a stopped board does not either
        self.board.run("swd", [0xF000])
        self.assertNotIn("pulls", self.board.status())
        self.board.stop()
        self.assertNotIn("pulls", self.board.status())
        self.board.practice("i2c", [0xF000])
        self.assertNotIn("pulls", self.board.status())
        self.assertEqual(self.control("pulls?"), "0 0 0 0")

    def test_i2c_refuses_with_the_line_or_the_cause(self):
        """A stuck line is named. A pull that allows no safe setting, a supply outside the window and a sensing fault each have their reason."""
        for scl, sda, stuck, why in ((-1, -1, (1, 0), "i2c_scl"), (-1, -1, (0, 1), "i2c_sda"), (1500, 10000, (0, 0), "i2c_unsupported"),
                                     (10000, 1500, (0, 0), "i2c_unsupported"), (1000, 1000, (0, 0), "i2c_unsupported")):
            with self.subTest(scl=scl, sda=sda, stuck=stuck):
                self.control("vt 3.3")
                self.pulls(scl, sda, stuck)
                self.refused("run i2c f000", why)
                self.assertEqual(self.board.status()["reason"], why)
                self.assertEqual(self.control("pulls?"), "0 0 0 0")          # nothing committed, relays at rest
                self.assertTrue(self.all_off())
                self.board.run("spi", [0xF000])                              # another bus is not affected
                self.assertEqual(self.control("pulls?"), "0 0 0 0")
        self.pulls(10000, 10000, (0, 0))
        # U5 already keeps the outputs off outside 1.66 to 5.36 V. The ADC's interval check is stricter at the bottom: 1.73 V
        # indicated could be below 1.71 V (1.727 / 1.01), so it is refused before any probe; 1.74 V is accepted
        for volts, why in ((0, "no_target"), (1.66, "no_target"), (1.72, "i2c_supply"), (1.73, "i2c_supply"), (5.37, "no_target"), (5.45, "no_target")):
            with self.subTest(volts=volts):
                self.control(f"vt {volts}")
                self.refused("run i2c f000", why)
                self.assertEqual(self.control("pulls?"), "0 0 0 0")
        self.control("vt 1.74")
        self.assertEqual(self.board.run("i2c", [0xF000])["pulls"], "scl:weak,sda:weak")   # 10 kohm at 1.74 V is in the weak band
        # Near the top of the range 10 kohm leaves the weak setting the only safe one
        self.control("vt 5.3")
        self.assertEqual(self.board.run("i2c", [0xF000])["pulls"], "scl:weak,sda:weak")
        # The sensing bus, the qualification latch and a target that moves during the checks
        self.control("vt 3.3"); self.control("sense 1")
        self.refused("run i2c f000", "i2c_sense")
        self.control("sense 0"); self.control("q 1")
        self.refused("run i2c f000", "i2c_sense")
        self.control("q 0"); self.control("adcgain 1.08")
        self.refused("run i2c f000", "i2c_supply")
        self.control("adcgain 1")
        self.assertTrue(self.all_off())
        self.assertEqual(self.board.run("i2c", [0xF000])["pulls"], "scl:weak,sda:weak")

    def test_i2c_stops_when_the_supply_leaves_the_safe_range(self):
        """3.9 kohm is weak at 3.3 V. At 5.3 V the same setting would sink 3.293 mA a line, so the run stops and a new one is refused."""
        self.control("vt 3.3"); self.pulls(3900, 3900)
        self.assertEqual(self.board.run("i2c", [0xF000])["pulls"], "scl:weak,sda:weak")
        time.sleep(0.3)
        self.assertEqual(self.board.status()["state"], "running")
        self.control("vt 5.3")
        time.sleep(0.5)
        s = self.board.status()
        self.assertEqual((s["state"], s["reason"]), ("stopped", "i2c_supply"))
        self.assertTrue(self.all_off())
        self.refused("run i2c f000", "i2c_unsupported")

    def test_i2c_needs_the_calibration_record(self):
        self.control("vt 3.3"); self.pulls(10000, 10000)
        for cal in (1, 2):                                                 # none, and one with a wrong checksum
            self.control(f"cal {cal} 0")
            self.refused("run i2c f000", "i2c_calibration")
            self.assertTrue(self.all_off())
        self.control("cal 0 0")
        self.assertEqual(self.board.run("i2c", [0xF000])["pulls"], "scl:weak,sda:weak")

    def test_i2c_refusal_keeps_what_runs(self):
        self.control("vt 3.3"); self.pulls(10000, 10000)
        self.board.run("i2c", [0xF000])
        before = self.board.status()
        self.pulls(-1, -1, (1, 1))
        self.refused("run i2c f000", "i2c_scl")                            # a second run stops the first, then re-qualifies and refuses
        self.assertEqual(self.board.status()["state"], "stopped")
        self.assertEqual(self.control("pulls?"), "0 0 0 0")
        self.assertTrue(self.all_off())
        self.board.run("spi", [0xF000])                                    # the old path does not look at the lines
        self.assertEqual(self.control("pulls?"), "0 0 0 0")
        self.assertFalse(self.all_off())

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

    def test_analog_alone(self):
        self.assertEqual(self.analog(), (-1, -1))
        s = self.board.analog(1, 2500)
        self.assertEqual((s["state"], s["an1"], s["an2"], s["trigger"]), ("analog", "2500", "off", "off"))
        self.assertEqual(self.analog(), (2500, 0))   # the other channel is driven to 0 V while the switch is closed
        self.assertFalse(self.all_off())
        s = self.board.analog(2, 1000)
        self.assertEqual((s["an1"], s["an2"]), ("2500", "1000"))
        self.assertEqual(self.analog(), (2500, 1000))
        self.board.analog(1, 0)
        self.assertEqual(self.analog(), (0, 1000))
        self.board.analog(2, 0)
        self.assertEqual(self.analog(), (-1, -1))
        self.assertTrue(self.all_off())
        self.assertEqual(self.board.status()["state"], "stopped")
        self.board.analog(1, 2500)
        self.assertEqual(self.board.analog_off()["state"], "stopped")
        self.assertTrue(self.all_off())
        self.board.analog(1, 2500)
        self.board.stop()
        self.assertTrue(self.all_off())
        self.assertEqual(self.analog(), (-1, -1))
        self.board.analog(1, 2500)
        self.control("unplug")
        self.assertTrue(self.all_off())
        self.assertEqual(self.board.status()["an1"], "off")

    def test_analog_refused(self):
        for command, why in (("analog 0 100", "bad_analog"), ("analog x 100", "bad_analog"), ("analog 1", "bad_analog"), ("analog 1 2500 1", "bad_analog"), ("analog 1+500", "bad_analog"), ("analog 1 500run", "bad_analog"),
                             ("analog 1 2500V", "bad_analog"), ("analog 1 -5", "bad_analog"), ("analog 1 999999999999", "analog_range"), ("analog 999999999999 1", "bad_analog"),
                             ("analog 1 5001", "analog_range"), ("analog 1 3300", "analog_vt"), ("analog 1 3200", "analog_vt")):
            self.refused(command, why)
            self.assertTrue(self.all_off(), command)
            self.assertEqual(self.board.status()["state"], "stopped", command)
        self.board.analog(1, 1)   # arms the outputs and lets VT_SENSE settle
        top = int(self.board.status()["vt_mv"]) * 95 // 100   # the most a channel may take: 95% of the measured VT
        self.board.analog(2, top)
        self.refused(f"analog 1 {top + 1}", "analog_vt")   # a refusal leaves the other channel alone
        self.assertEqual(self.board.status()["an2"], str(top))
        self.assertEqual(self.analog(), (1, top))

    def test_analog_needs_1_8_v(self):
        for volts, why in ((1.0, "no_target"), (1.6, "no_target"), (1.8, "analog_vt"), (1.89, "analog_vt")):
            self.control(f"vt {volts}")
            self.refused("analog 1 500", why)
            self.assertTrue(self.all_off())
        self.control("vt 1.9")
        self.assertEqual(self.board.analog(1, 500)["an1"], "500")
        self.assertEqual(self.analog(), (500, 0))
        self.control("vt 5.3")
        time.sleep(0.1)   # VT_SENSE settles with 5 ms
        self.assertEqual(self.board.analog(1, 5000)["an1"], "5000")   # the DAC's full scale
        self.assertEqual(self.analog(), (5000, 0))

    def test_analog_with_a_program(self):
        self.board.run("i2c", [0xF000])
        s = self.board.analog(1, 1500)
        self.assertEqual((s["state"], s["an1"], s["an2"]), ("running", "1500", "off"))
        self.assertEqual(self.analog(), (1500, 0))
        self.board.analog_off()
        self.assertEqual(self.board.status()["state"], "running")
        self.assertEqual(self.analog(), (-1, -1))
        self.assertFalse(self.all_off())   # the program keeps running
        self.board.analog(2, 2000)
        self.assertEqual(self.analog(), (0, 2000))
        self.board.stop()
        self.assertTrue(self.all_off())
        self.board.run("i2c", [0xF000])   # a new program starts with analog off
        self.assertEqual(self.board.status()["an2"], "off")

    def test_analog_loses_the_target(self):
        for volts, why in ((0, "fault"), (1.7, "analog_vt"), (3.0, "analog_vt")):   # below 1.8 V, then below the channel
            self.control("vt 3.3")
            time.sleep(0.1)   # VT_SENSE settles with 5 ms, and the firmware judges a request on what it measures
            self.board.analog(1, 3000)
            self.control(f"vt {volts}")
            self.wait_until(self.all_off)
            self.assertEqual(self.board.status()["reason"], why)
            self.assertEqual(self.analog(), (-1, -1))
        self.board.run("i2c", [0xF000])   # the target is at 3.0 V now
        self.board.analog(1, 1500)
        self.control("vt 0")
        self.wait_until(self.all_off)
        self.assertEqual(self.board.status()["reason"], "fault")

    def test_trigger(self):
        for bus in BUSES:
            alone = (-1, 0) if bus == "uart" else (-1, -1)   # as before: only UART's receiver is on, for UI1
            self.board.run(bus, [0xF000])
            self.assertEqual(self.trigger(), alone, bus)
            s = self.board.run(bus, [0xF000], trigger=True)
            self.assertEqual((s["state"], s["trigger"]), ("running", "on"), bus)
            self.assertEqual(self.trigger(), (0, 0), bus)   # the halted program holds UO2 low; the input is pulled low
            self.board.run(bus, [0xF000])   # the request was for one program
            self.assertEqual(self.trigger(), alone, bus)
            self.board.run(bus, [0xF000], trigger=True)
            self.board.stop()
            self.assertEqual(self.trigger(), (-1, -1))
            self.assertTrue(self.all_off())

    def test_trigger_stops_at_the_first_result(self):
        self.board.run("i2c", [0xEE01, 0xEEB4, 0xEE02, 0xEE00], trigger=True)
        self.wait_until(self.all_off)
        self.assertEqual(self.board.status()["reason"], "trigger_result")
        self.board.run("i2c", [0xEE01, 0xEE02])   # without trigger out, results are fine
        time.sleep(0.05)
        self.assertEqual(self.board.result(), bytes.fromhex("0102"))
        self.assertEqual(self.board.status()["state"], "running")

    def test_analog_for_a_run_that_has_stopped(self):
        self.board.run("i2c", [0xEE01, 0xEE02], trigger=True)
        self.wait_until(self.all_off)
        self.refused("analog 1 1000 run", "trigger_result")
        self.assertEqual(self.analog(), (-1, -1))
        self.assertEqual(self.board.status()["reason"], "trigger_result")
        with tempfile.NamedTemporaryFile("w", suffix=".hex") as f:
            f.write("ee01\nee02\n")
            f.flush()
            r = subprocess.run([sys.executable, TOOL, "--port", self.port, "run", "i2c", f.name, "--trigger", "--analog", "1", "1000",
                                "--seconds", "0"], capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stderr), (1, "error: stopped early: trigger_result\n"))
        self.assertEqual(self.analog(), (-1, -1))

    def test_analog_off_after_a_refusal(self):
        self.board.analog(1, 1000)
        self.refused("analog 2 4500", "analog_vt")
        self.assertEqual(self.board.analog_off()["reason"], "stopped")

    def test_analog_zero_command_line(self):
        r = subprocess.run([sys.executable, TOOL, "--port", self.port, "analog", "1", "0", "--seconds", "0"], capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertEqual(self.analog(), (-1, -1))

    def test_trigger_input(self):
        self.board.run("spi", [0xF000], trigger=True)
        for level in (1, 0):
            self.control(f"trigin {level}")
            self.assertEqual(self.trigger(), (0, level))

    def test_analog_and_trigger_command_line(self):
        with tempfile.NamedTemporaryFile("w", suffix=".hex") as f:
            f.write("f000\n")
            f.flush()
            tool = lambda *a: subprocess.run([sys.executable, TOOL, "--port", self.port, *a], capture_output=True, text=True)
            r = tool("run", "swd", f.name, "--trigger", "--analog", "1", "1000", "--seconds", "0", "--max-khz", "8000")
            self.assertEqual(r.returncode, 0, r.stderr)
            lines = r.stdout.splitlines()
            self.assertEqual(len(lines), 5, lines)   # run, analog, status, stop, result
            self.assertIn("trigger=on", lines[0])
            self.assertIn("clock_khz=7894", lines[0])
            self.assertIn("an1=1000", lines[1])
            self.assertTrue(self.all_off())
            r = tool("analog", "2", "2000", "--seconds", "0")
            self.assertEqual((r.returncode, len(r.stdout.splitlines())), (0, 3), r.stderr)   # analog, status, stop
            self.assertIn("an2=2000", r.stdout.splitlines()[0])
            self.assertTrue(self.all_off())
            r = tool("analog", "2", "5001")
            self.assertEqual((r.returncode, r.stderr), (1, "error: analog_range\n"))

    def test_split_and_joined_lines(self):
        os.write(self.board.fd, b"sta")
        time.sleep(0.02)
        os.write(self.board.fd, b"tus\r\n\n")
        self.assertEqual(self.board.info()["state"], "stopped")   # the answer to "status" comes first
        self.board.pending = b""

    def lamps(self):
        """What the light microcontroller received: protocol, state, and whether the practice target is joined."""
        return tuple(int(x, 16) for x in self.control("lights?").split())

    def test_lights(self):
        first = self.board.lights()
        self.assertEqual((first["source"], first["on"], first["frames"], first["measured"]), ("controller", "none", "0", "no"))
        self.assertEqual(self.board.lights("i2c,busy")["on"], "i2c,busy")
        self.assertEqual(self.lamps(), (0x01, 0x21, 0))
        self.assertEqual(self.board.lights("test")["on"], "test")
        self.assertEqual(self.board.lights("off")["on"], "none")
        self.assertEqual(self.lamps(), (0, 0x20, 0))
        for bad in ("lights pass,fail", "lights practice", "lights i2c,", "lights ,", "lights I2C"):
            self.refused(bad, "bad_lights")
        self.board.run("swd", [0xF000])
        self.assertEqual(self.board.lights()["on"], "swd,busy")
        self.refused("lights off", "running")
        self.assertEqual(self.board.status()["state"], "running")
        for byte in (0x00, 0xC5, 0x13, 0xC5, 0x04, 0x02, 0x17):    # rubbish, then a frame: SWD and PASS
            self.control(f"light {byte:x}")
        self.wait_until(lambda: self.board.lights()["source"] == "emulator")
        self.assertEqual((self.board.lights()["on"], self.board.lights()["frames"]), ("swd,pass", "1"))
        self.board.stop()
        self.assertEqual(self.board.lights()["on"], "swd,pass")
        self.control("vt 0")
        self.refused("run swd f000", "no_target")
        self.assertEqual(self.board.lights()["on"], "swd,fail")

    def test_a_refused_request_keeps_the_running_bus(self):
        self.board.run("swd", [0xF000])
        self.refused("run spi f000 practice", "bad_practice")
        self.assertEqual(self.board.status()["bus"], "swd")

    def test_lights_report_the_result_lines(self):
        self.board.lights()
        self.board.run("i2c", [0xEE81, 0xEE00])
        time.sleep(0.05)
        r = self.board.lights()
        self.assertEqual((int(r["uo_changed"], 16) & 0x81, r["uio7_changed"]), (0x81, "1"))
        time.sleep(0.05)
        self.assertEqual(self.board.lights()["uo_changed"], "00")

    def row(self):
        """The I2C to UART, BUSY, PASS and FAIL lights, bit 0 first."""
        return int(self.control("row?"), 16)

    def test_practice_selects_and_parks(self):
        def next_run():
            self.control("vt 3.3")
            self.board.run("i2c", [0xF000])

        for park in (self.board.stop, next_run):
            self.control("vt 0")
            self.board.practice("i2c", [0xF000])
            self.assertEqual(self.lamps(), (0x01, 0x31, 1))       # PRACTICE selected while running
            self.assertEqual(self.row(), 0x21)                    # I2C and BUSY
            self.assertEqual(self.control("buffers?"), "0")       # nothing to the connector, with VT at 0 V
            self.assertEqual(self.analog(), (-1, -1))
            park()
            self.assertEqual(self.lamps()[2], 0)
        self.assertEqual(self.board.status()["state"], "running")

    def test_practice_without_brown_out_reset(self):
        self.control("vt 0")
        self.assertEqual(self.control("bor 0"), "set")
        self.assertEqual(self.board.practice("i2c", [0xF000])["target"], "practice")   # the controller cannot tell
        self.assertEqual(self.lamps(), (0x01, 0x31, 0))           # the switch stays open
        self.assertEqual(self.row(), 0xA1)                        # I2C, BUSY and FAIL
        self.board.stop()
        self.assertEqual(self.row(), 0x01)

    def test_practice(self):
        self.control("vt 0")
        self.assertEqual(self.board.practice("i2c", [0xEE5A])["target"], "practice")
        self.assertEqual(self.lamps(), (0x01, 0x31, 1))
        time.sleep(0.02)
        self.assertEqual(self.board.result(), b"\x5a")
        self.board.stop()
        self.assertEqual(self.lamps(), (0x01, 0x20, 0))
        self.control("vt 3.3")
        self.board.run("i2c", [0xF000])
        self.refused("run spi f000 practice", "bad_practice")
        self.assertEqual((self.board.status()["state"], self.board.status()["bus"]), ("running", "i2c"))   # a refusal changes nothing
        self.board.stop()
        self.refused("run i2c f000 practice trigger", "bad_program")
        self.control("vt 3.3")
        self.assertNotIn("target", self.board.run("i2c", [0xF000]))
        self.assertEqual(self.lamps()[2], 0)

    def test_command_line(self):
        with tempfile.NamedTemporaryFile("w", suffix=".hex") as f:
            f.write("F000\n" * 3)
            f.flush()
            tool = lambda *a: subprocess.run([sys.executable, TOOL, "--port", self.port, *a], capture_output=True, text=True)
            r = tool("run", "swd", f.name)
            self.assertEqual((r.returncode, len(r.stdout.splitlines())), (0, 4), r.stderr)
            self.assertTrue(self.all_off())
            self.assertIn("on=i2c", tool("lights", "i2c").stdout)
            self.assertEqual(tool("run", "spi", f.name, "--practice").returncode, 2)
            for bad in ("no", "0", "2", "150001", "4294975296"):
                self.assertEqual(tool("run", "swd", f.name, "--max-khz", bad).returncode, 2)
            self.control("vt 0")
            r = tool("run", "swd", f.name)
            self.assertEqual((r.returncode, r.stderr), (1, "error: no_target\n"))
            r = tool("run", "swd", f.name, "--practice", "--max-khz", "8000")
            self.assertEqual((r.returncode, "target=practice" in r.stdout), (0, True), r.stderr)
            self.assertIn("clock_khz=7894", r.stdout)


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
