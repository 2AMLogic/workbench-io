"""Design study only. Run python3 -m unittest discover -s hardware -p test_i2c_pullups.py."""
import itertools
import math
import unittest
from dataclasses import replace
from unittest.mock import patch

from sim import i2c_pullups as bus
from sim import pullup_study as study


class SenseTest(unittest.TestCase):
    def test_one_passive_path_must_explain_all_three_readings(self):
        good = bus.sample(3.3, 2200)
        # Each extreme paired with nominal readings fits a weak setting.
        # Together they require disjoint paths, even with the same down reading.
        mixed = bus.Readings(3.170, .581, 2.900)
        self.assertEqual(bus.classify(3.3, replace(mixed, up=3.045)), bus.WEAK)
        self.assertEqual(bus.classify(3.3, replace(mixed, idle=2.907)), bus.WEAK)
        for bad in (bus.Readings(3.300, .581, 2.900), bus.Readings(3.200, .581, 2.860),
                    mixed, replace(good, down=.581)):
            self.assertEqual(bus.classify(3.3, bad), "ambiguous")
            self.assertIsNone(bus.select(3.3, bad, good))
            self.assertIsNone(bus.select(3.3, good, bad))

    def test_common_path_allows_independent_leakage_signs(self):
        # Check feasibility alone. A consistent circuit can still be unsafe.
        pulls = (0, 1000, 1500, 2200, 4700, 10000, 22000, 100000, 1e6, math.inf)
        for t, r in itertools.product(bus.RAILS, pulls):
            for vt in (t, bus.loaded(t)):
                low = bus.sample(t, r, vt, -bus.LEAK)
                high = bus.sample(t, r, vt, bus.LEAK)
                for values in itertools.product((low.idle, high.idle), (low.down, high.down),
                                                (low.up, high.up)):
                    self.assertTrue(bus.consistent(t, *map(bus.bounds, values)), (t, r, vt, values))

    def test_select_both_or_neither(self):
        t = 3.3
        for a, b in itertools.product((math.inf, 10000, 2200), repeat=2):
            settings = {math.inf: bus.STRONG, 10000: bus.WEAK, 2200: bus.OFF}
            for vt in (t, bus.loaded(t)):
                self.assertEqual(bus.select(t, bus.sample(t, a, vt), bus.sample(t, b, vt)),
                                 (settings[a], settings[b]))
        good = bus.sample(t, 4700)
        short = bus.sample(t, 4700, held=True)
        self.assertEqual(bus.classify(t, short), "held low")
        for bad in (short, bus.sample(t, 1500), replace(good, idle=1.6), replace(good, up=2.4),
                    replace(good, down=math.nan), replace(good, idle=0), replace(good, down=3.2)):
            self.assertIsNone(bus.select(t, bad, good))
            self.assertIsNone(bus.select(t, good, bad))

    def test_low_idle_requires_two_probes(self):
        for t in (1.8, 3.3, 5.3):
            floating = bus.sample(t, math.inf, bus.loaded(t))
            stuck = bus.sample(t, math.inf, bus.loaded(t), held=True)
            self.assertEqual((floating.idle, floating.down), (stuck.idle, stuck.down))
            self.assertEqual(bus.classify(t, floating), bus.STRONG)
            self.assertEqual(bus.classify(t, stuck), "held low")
            self.assertIsNone(bus.select(t, replace(floating, up=t * .65), floating))
        for v, label in ((.966, "held low"), (.967, "ambiguous")):
            self.assertEqual(bus.classify(3.3, bus.Readings(0, 0, v)), label)

    def test_guard_bands_are_not_rounded_to_the_nearest_setting(self):
        for down, expected in ((1.56, "unsupported"), (1.57, bus.OFF),
                               (1.59, bus.OFF), (1.60, "unsupported")):
            self.assertEqual(bus.classify(3.3, bus.Readings(3.201, down, 3.195)), expected)
        for t, expected in ((1.71, "supply"), (1.8, bus.WEAK), (5.3, bus.WEAK), (5.42, "supply")):
            self.assertEqual(bus.classify(t, bus.sample(t, 10000, bus.loaded(t))), expected)

    def test_uncertainty_across_voltage_bands(self):
        # 3.59 V could actually be above 3.6 V. Only 10k fits on both sides.
        for r, mode in ((2200, bus.OFF), (4700, bus.WEAK), (10000, bus.WEAK)):
            self.assertEqual(bus.classify(3.54, bus.sample(3.54, r)), mode)
            expected = mode if r == 10000 else "unsupported"
            self.assertEqual(bus.classify(3.59, bus.sample(3.59, r)), expected)

    def test_inversion_contains_actual_resistance_at_error_extremes(self):
        # Independently forward-solve the loaded divider, including contact, ADC
        # and leakage polarities. Exercise both sides of every supported band.
        for t in (1.8, 2.5, 3.3, 5.3):
            for _, lower, upper in bus.bands(t):
                for r, rs, rd, rt, leak, et, ea in itertools.product(
                        (lower - 1, lower, upper, upper + 1), (118.8, 121.7),
                        (74800 * .999, 74800 * 1.001), (2210 * .999, 2210 * 1.001 + 4.5),
                        (-25e-6, 25e-6), (-1, 1), (-1, 1)):
                    a = max(0, (t / (r + rs) + leak) / (1 / (r + rs) + 1 / rd + 1 / rt))
                    lo, hi = bus.resistance(t + et * (.01 * t + .003), max(0, a + ea * (.01 * a + .003)))
                    self.assertLessEqual(lo, r + 1e-6)
                    self.assertGreaterEqual(hi, r - 1e-6)


class ElectricalTest(unittest.TestCase):
    def test_preflight_voltage_before_any_decision(self):
        floating = bus.sample(1.8, math.inf, bus.loaded(1.8), leak=bus.LEAK)
        self.assertLess(floating.idle, 2.1)
        for t in bus.RAILS:
            self.assertLessEqual(bus.preflight_peak(t), min(5.5, t + .3))
        # A refused line is still connected throughout relay settling and sensing.
        for t, r, held in ((1.8, math.inf, False), (3.3, 1500, False), (3.3, 4700, True)):
            peak = study.probe_peak(t, r, held)
            self.assertLessEqual(peak, bus.preflight_peak(t))
            self.assertLessEqual(peak, min(5.5, t + .3))
        with patch.object(bus, "DIV", 99800):
            self.assertGreater(bus.preflight_peak(1.8), 2.1)
            self.assertGreater(study.probe_peak(1.8, math.inf), 2.1)

    def test_original_board_dc(self):
        self.assertAlmostEqual(study.baseline(), 2.866, places=3)
        self.assertAlmostEqual(study.baseline(10000), 3.368, places=3)
        self.assertAlmostEqual(study.baseline(target_pull=False), 1.079, places=3)
        self.assertLess(study.baseline(39000), 3)
        self.assertGreater(study.baseline(36000), 3)

    def test_overcurrent_fails_with_fast_edges(self):
        # The strong setting crosses 3 mA between 13.095 and 13.096 kohms.
        self.assertFalse(bus.current_ok(5.42, bus.STRONG, 13095))
        self.assertTrue(bus.current_ok(5.42, bus.STRONG, 13096))
        args = 5.42, bus.loaded(5.42), 3.375, True
        a, b, _, _, ok = bus.i2c(*args, bus.STRONG, 10000)
        self.assertLess(max(a, b), 285)
        self.assertGreater(bus.sink(5.42, bus.STRONG, 10000), .003)
        self.assertFalse(ok)
        self.assertTrue(bus.i2c(*args, bus.WEAK, 10000)[-1])

    def test_low_supply_needs_the_two_milliamp_check(self):
        self.assertLess(bus.sink(1.8, bus.OFF, 710), .002)
        self.assertGreater(bus.sink(1.8, bus.OFF, 710, .36), .002)
        self.assertFalse(bus.current_ok(1.8, bus.OFF, 710))

    def test_off_is_bidirectional_and_has_no_board_source(self):
        self.assertAlmostEqual(bus.sink(3.3, bus.OFF, 2200), 2.9 / 2200 + 25e-6)
        for drive in ("od_send", "od_reply"):
            case = (3.3, bus.loaded(3.3), 3.225, True, bus.OFF, 2200, drive)
            _, m, ok = study.transient(case)
            self.assertTrue(ok, m)
            self.assertLess(m["rise"], 285)
            self.assertLess(m["alo"], .3 * case[1])
            self.assertLess(m["elo"], .8)

    def test_excess_capacitance_fails_with_safe_current(self):
        args = 3.01, bus.loaded(3.01), 3.225, False, bus.OFF, 2450
        self.assertTrue(bus.current_ok(3.01, bus.OFF, 2450))
        self.assertTrue(bus.i2c(*args)[-1])
        a, _, _, _, ok = bus.i2c(*args, cap=120)
        self.assertGreater(a, 285)
        self.assertLess(a, 300)
        self.assertFalse(ok)

    def test_swd_reply_counts_contacts_and_clock_load(self):
        case = (1.82, .9, .035, "reply", 1.76, 3.225, False, 1, 1)
        self.assertIn(case, study.swd_cases())
        self.assertTrue(study.swd(case)[-1])
        _, m, budget, ok = study.swd(case, added=6)
        self.assertLess(m["low"], .8)
        self.assertLess(m["fall"], budget)
        self.assertGreater(m["rise"], budget)
        self.assertFalse(ok)

    def test_all_advertised_endpoints(self):
        for case in bus.sweep():
            self.assertTrue(bus.i2c(*case)[-1], case)


if __name__ == "__main__":
    unittest.main()
