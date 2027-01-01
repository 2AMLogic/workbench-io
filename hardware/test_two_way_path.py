"""SWD timing regressions. Run with python3 -m unittest discover -s hardware -p test_two_way_path.py."""
import csv
import math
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

    def test_fuse_drop_must_not_lower_target_threshold(self):
        # The old 15 Ω fuse at just 6 mA misses the margin, despite meeting the raw deadline.
        case = (5.42, 0.4, 0.035, "send", 35)
        _, ideal = sim.run(case)
        _, old = sim.run((*case, 5.33))
        limit = sim.timing_limit_ns("send", 5.42)
        self.assertTrue(sim.within_limits("send", 5.42, ideal))
        self.assertGreater(old["rise"], 0.95 * limit)
        self.assertLess(old["rise"], limit)
        self.assertFalse(sim.within_limits("send", 5.42, old, 5.33))

    def test_loaded_send_requires_precision_pull_up(self):
        vt = 5.42 - sim.F2_R1_MAX * 0.010
        self.assertAlmostEqual(vt, 5.345)
        self.assertIn((5.42, vt), sim.supplies())
        case = (5.42, 0.4, 0.035, "send", 35, vt)
        # Also take 1% high series resistance and emulator pull-ups, 1% low pull-down.
        with patch.multiple(sim, R_LINE=272.7, PULL_E=2222, EXTRA=6868, R_DOWN=99000):
            _, fitted = sim.run((*case, 1 + sim.PULL_TOL))
        _, ordinary = sim.run((*case, 1.01))
        self.assertTrue(sim.within_limits("send", 5.42, fitted, vt))
        self.assertFalse(sim.within_limits("send", 5.42, ordinary, vt))

    def test_fitted_parts_match_timing_model(self):
        with (Path(__file__).parent / "main-board/bom.csv").open(encoding="utf-8", newline="") as f:
            bom = {row["Refs"]: row for row in csv.DictReader(f)}
        self.assertEqual((bom["F2"]["MPN"], sim.F2_R1_MAX), ("NANOASMDCH010F-2", 7.5))
        pulls = bom["R89,R90"]
        self.assertEqual(pulls["MPN"], "ERA2VEB2701X")
        self.assertEqual(pulls["Tolerance"], f"{sim.PULL_TOL:.1%}")

    def test_loaded_reply_uses_target_driver_and_board_reference(self):
        target, vt = 1.71, 1.71 - 0.006 * sim.F2_R1_MAX
        self.assertIn((target, vt), sim.supplies())
        deck, _, _ = sim.deck(target, 0.4, 0.035, "reply", 35, vt)
        self.assertIn(f"Vref vref 0 {vt}", deck)
        self.assertIn("PULSE(0 1.71 ", deck)
        # The lower SWCLK drive takes longer to cross 70% of 1.71 V.
        self.assertAlmostEqual(sim.timing_limit_ns("reply", target, vt), 54.92, places=2)
        with patch.multiple(sim, R_LINE=272.7, PULL_E=2178, EXTRA=6732, R_DOWN=99000):
            _, measured = sim.run((target, 0.9, 0.035, "reply", 35, vt, 1 - sim.PULL_TOL))
        self.assertTrue(sim.within_limits("reply", target, measured, vt))

    def test_limits_at_clock_change(self):
        # SWCLK out: 13 ns of buffer, then 220 ohm into this board's UIO2, 7.5 pF of the idle two-way path and 35 pF outside
        clock = 13 - 0.220 * math.log(0.3) * (sum(sim.C_T["UIO2"].values()) + 7.5 + 35)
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
