"""SWD timing regressions. Run with python3 -m unittest discover -s hardware -p test_two_way_path.py."""
import unittest
from unittest.mock import patch

from sim import two_way_path as sim


class SWDReplyTimingTest(unittest.TestCase):
    corner = (5.42, 0.9, 0.035, "reply", 50)

    def test_late_falling_edge_fails_despite_valid_settled_low(self):
        # Increase line resistance until only the falling edge misses the sample.
        with patch.object(sim, "R_LINE", 380):
            _, measured = sim.run(self.corner)
        self.assertLess(measured["low"], 0.8)
        self.assertLess(measured["rise"], 69)
        self.assertGreater(measured["fall"], 69)
        self.assertFalse(sim.within_limits("reply", 5.42, measured))

    def test_missing_falling_edge_fails_measurement(self):
        with patch.object(sim, "R_LINE", 430):
            with self.assertRaisesRegex(SystemExit, "no finite down measurement"):
                sim.run(self.corner)

    def test_limits_at_clock_change(self):
        for drive, low_v_limit, high_v_limit in (
            ("send", 280 / 3, 120),
            ("reply", 127 / 3, 69),
            ("od_send", 300, 300),
            ("od_reply", 300, 300),
        ):
            with self.subTest(drive=drive):
                self.assertAlmostEqual(sim.timing_limit_ns(drive, 4.0), low_v_limit)
                self.assertAlmostEqual(sim.timing_limit_ns(drive, 5.42), high_v_limit)
