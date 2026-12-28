"""SWD timing regressions. Run with python3 -m unittest discover -s hardware -p test_two_way_path.py."""
import re
import unittest
from pathlib import Path
from unittest.mock import patch

from sim import two_way_path as sim


class SWDTimingTest(unittest.TestCase):
    corner = (5.42, 0.9, 0.035, "reply", sim.LOAD_SWD)

    def test_late_falling_edge_fails_despite_valid_settled_low(self):
        # Increase line resistance until only the falling edge misses the sample.
        with patch.object(sim, "R_LINE", 440):
            _, measured = sim.run(self.corner)
        self.assertLess(measured["low"], 0.8)
        limit = sim.timing_limit_ns("reply", 5.42)
        self.assertLess(measured["rise"], limit)
        self.assertGreater(measured["fall"], limit)
        self.assertFalse(sim.within_limits("reply", 5.42, measured))

    def test_missing_falling_edge_fails_measurement(self):
        # At 480 Ω the reply never reaches 0.8 V. ngspice omits "down" from its
        # measurements even when the batch process exits successfully.
        with patch.object(sim, "R_LINE", 480):
            with self.assertRaisesRegex(SystemExit, "no finite down measurement"):
                sim.run(self.corner)

    def test_send_must_leave_setup_time_before_clock_rises(self):
        # A weaker target pull-up delays the rising edge into the setup window.
        with patch.object(sim, "PULL", 3400):
            _, measured = sim.run((5.42, 0.4, 0.035, "send", sim.LOAD_SWD))
        limit = sim.timing_limit_ns("send", 5.42)              # keeps 20 ns for the target's setup
        self.assertLess(measured["fall"], limit)
        self.assertGreater(measured["rise"], limit)
        self.assertLess(measured["rise"], limit + 20)
        self.assertFalse(sim.within_limits("send", 5.42, measured))
        self.assertTrue(sim.within_limits("send", 5.42, {**measured, "rise": 0.95 * limit}))
        self.assertFalse(sim.within_limits("send", 5.42, {**measured, "rise": 0.96 * limit}))   # 5% must stay free

    def test_limits_at_clock_change(self):
        # SWCLK out: 13 ns of buffer, then 220 ohm into this board's UIO2, 7.5 pF of the idle two-way path and 35 pF outside
        clock = 13 + 0.264 * (sum(sim.C_T["UIO2"].values()) + 7.5 + 35)
        flight = 2 * (0.0059 * (sim.TRACK_MM + 134) + 1)          # out and back: boards at 5.9 ps/mm and 1 ns of cable
        for drive, low_v_limit, high_v_limit in (
            ("send", 100, 340 / 3),
            ("reply", 90 - clock - flight, 310 / 3 - clock - flight),
            ("od_send", 300, 300),
            ("od_reply", 300, 300),
        ):
            with self.subTest(drive=drive):
                self.assertAlmostEqual(sim.timing_limit_ns(drive, 4.0), low_v_limit)
                self.assertAlmostEqual(sim.timing_limit_ns(drive, 5.42), high_v_limit)

    def test_capacitance_uses_the_real_track_length(self):
        layout = (Path(__file__).parents[1] / "docs/layout.md").read_text(encoding="utf-8")
        for line in ("UIO2", "UIO3"):
            top, bottom = map(int, re.search(rf"^\| `{line}` \| slot.*\| (\d+) / (\d+) mm", layout, re.M).groups())
            self.assertLessEqual(top + bottom, sim.TRACK_MM, line)
            top, bottom = map(int, re.search(rf"^\| `T_{line}` \|.*?\| (\d+) / (\d+) mm", layout, re.M).groups())
            self.assertLessEqual(top + bottom, sim.TARGET_MM[line][0], line)


if __name__ == "__main__":
    unittest.main()
