"""SWD timing regressions. Run with python3 -m unittest discover -s hardware -p test_two_way_path.py."""
import concurrent.futures
import csv
import math
import re
import unittest
from pathlib import Path
from unittest.mock import patch

from sim import pullup_study as study
from sim import two_way_path as sim

SWEEP = list(study.bus.sweep())


# The path before #71. These values and the absent relays set the clock limits the tests below explain, so the tests keep them
ORIGINAL = dict(R_LINE=270, PULL=2700, EXTRA=6800, CONTACT_R=0, CONTACT_PF=0, CLOCK_RC_NS=0.220 * (sum(sim.C_T["UIO2"].values()) + 7.5 + sim.LOAD_SWD))


class FittedPathTest(unittest.TestCase):
    """What the board has now: 221 ohm, 2.49 kohm and 5.6 kohm, with a contact of K1 and K2 in series."""
    # The reply that the original values miss once the relays are in the path: 1.82 V at divide-by-9, every tolerance against it
    corner = (1.82, 0.9, 0.035, "reply", sim.LOAD_SWD, 1.76, 1.001, 3.225)
    tolerances = lambda self, line, extra: dict(R_LINE=line * 1.01, EXTRA=extra * 1.01, PULL_E=2222, R_DOWN=99000)

    def test_fitted_values_meet_the_reply_budget_and_the_original_ones_do_not(self):
        with patch.multiple(sim, **self.tolerances(sim.R_LINE, sim.EXTRA)):
            _, fitted = sim.run(self.corner)
        self.assertTrue(sim.within_limits("reply", 1.82, fitted, 1.76), fitted)
        with patch.multiple(sim, PULL=2700, **self.tolerances(270, 6800)):
            _, original = sim.run(self.corner)
        self.assertGreater(original["rise"], 0.95 * sim.timing_limit_ns("reply", 1.82, 1.76))
        self.assertFalse(sim.within_limits("reply", 1.82, original, 1.76), original)

    def test_relays_are_in_the_path_and_in_the_clock(self):
        deck, _, _ = sim.deck(*self.corner)
        self.assertIn(f"Rline m t {sim.R_LINE + 2 * sim.CONTACT_R}", deck)
        self.assertIn(f"Ce e 0 {sim.C_EMULATOR + sim.CONTACT_PF}p", deck)
        self.assertIn(f"Ct t 0 {sim.C_BOARD + sim.CONTACT_PF + sim.LOAD_SWD}p", deck)
        # SWCLK also passes K1, and its 220 ohm may be 1% high
        clock = 13 - 0.2227 * math.log(0.3) * (sum(sim.C_T["UIO2"].values()) + 7.5 + 35 + 4)
        flight = 2 * (0.0059 * (sim.TRACK_MM + 134) + 1)
        self.assertAlmostEqual(sim.timing_limit_ns("reply", 3.3), 2 * 9000 / 150 - 30 - clock - flight)

    def test_i2c_uses_the_repeater_path(self):
        self.assertFalse([c for c in sim.cases() if c[3].startswith("od")])
        with concurrent.futures.ThreadPoolExecutor(2) as pool, patch.object(study.bus, "sweep", lambda: (c for c in SWEEP if c[0] in (1.8, 3.3, 5.42))):
            results = sim.i2c_results(pool)
        self.assertEqual({r[:2] for r in results}, {(mode, drive) for mode in ("off", "weak", "strong") for drive in ("od_send", "od_reply")})
        for mode, drive, target, measured, ok in results:
            self.assertTrue(ok and 0 < measured["rise"] <= 285, (mode, drive, target, measured))

    def test_fitted_parts_match_timing_model(self):
        with (Path(__file__).parent / "main-board/bom.csv").open(encoding="utf-8", newline="") as f:
            bom = {}
            for row in csv.DictReader(f):
                for span in row["Refs"].split(","):       # "R1" or "R1-R3"
                    (kind, first), (_, last) = (re.findall(r"([A-Z]+)(\d+)", span) * 2)[:2] if "-" not in span else re.findall(r"([A-Z]+)(\d+)", span)
                    bom.update({f"{kind}{k}": row for k in range(int(first), int(last) + 1)})
        self.assertEqual((bom["F2"]["MPN"], sim.F2_R1_MAX), ("NANOASMDCH010F-2", 7.5))
        self.assertEqual(bom["U3"]["MPN"], "AP7361C-33E-13")
        ohms = lambda ref: float(bom[ref]["Value"].replace("k", "")) * (1000 if "k" in bom[ref]["Value"] else 1)
        self.assertEqual([ohms(r) for r in ("R123", "R124", "R89", "R90", "R25")], [sim.R_LINE] * 2 + [sim.PULL] * 2 + [sim.EXTRA])
        self.assertEqual({bom[r]["Tolerance"] for r in ("R89", "R90")}, {f"{sim.PULL_TOL:.1%}"})


class SWDTimingTest(unittest.TestCase):
    def setUp(self):
        original = patch.multiple(sim, **ORIGINAL)
        original.start()
        self.addCleanup(original.stop)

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
        with patch.object(sim, "PULL", 3600):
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
        limit = sim.timing_limit_ns("send", 5.42, core_mhz=15)
        self.assertTrue(sim.within_limits("send", 5.42, ideal, core_mhz=15))
        self.assertGreater(old["rise"], 0.95 * limit)
        self.assertLess(old["rise"], limit)
        self.assertFalse(sim.within_limits("send", 5.42, old, 5.33, core_mhz=15))

    def test_loaded_send_at_15_mhz_requires_precision_pull_up(self):
        vt = 5.42 - sim.F2_R1_MAX * 0.010
        self.assertAlmostEqual(vt, 5.345)
        self.assertIn((5.42, vt), sim.supplies())
        case = (5.42, 0.4, 0.035, "send", 35, vt)
        # Also take 1% high series resistance and emulator pull-ups, 1% low pull-down.
        with patch.multiple(sim, R_LINE=272.7, PULL_E=2222, EXTRA=6868, R_DOWN=99000):
            _, fitted = sim.run((*case, 1 + sim.PULL_TOL))
        _, ordinary = sim.run((*case, 1.01))
        self.assertTrue(sim.within_limits("send", 5.42, fitted, vt, core_mhz=15))
        self.assertFalse(sim.within_limits("send", 5.42, ordinary, vt, core_mhz=15))

    def test_low_main_rail_and_loaded_fuse_together_rule_out_divide_by_10(self):
        target, vt = 5.42, 5.345
        case = (target, 0.4, 0.035, "send", 35)
        _, nominal = sim.run((*case, vt, 1.001))
        self.assertTrue(sim.within_limits("send", target, nominal, vt, core_mhz=15))
        for icepi in (True, False):
            with self.subTest(icepi=icepi):
                loaded = (*case, vt, 1.001, 3.267, icepi)
                self.assertIn(loaded, sim.cases())
                text, _, _ = sim.deck(*loaded)
                self.assertIn("V33 v33 0 3.267", text)
                self.assertIn("Vref vref 0 3.267", text)
                self.assertIn(".ic v(g)=3.667", text)
                self.assertIn("PULSE(0 3.3 " if icepi else "PULSE(0 3.267 ", text)
                _, ideal = sim.run((*case, target, 1.001, 3.267, icepi))
                _, measured = sim.run(loaded)
                self.assertTrue(sim.within_limits("send", target, ideal, target, core_mhz=15))
                self.assertLess(measured["rise"], 2 * 1000 / 15 - 20)
                self.assertGreater(measured["rise"], 0.95 * (2 * 1000 / 15 - 20))
                self.assertFalse(sim.within_limits("send", target, measured, vt, core_mhz=15))
                self.assertTrue(sim.within_limits("send", target, measured, vt, sim.swd_mhz(target, icepi)))

    def test_icepi_needs_its_own_clock_cap(self):
        # A higher U3 keeps the pass switch conducting longer against the independent 3.3 V driver.
        case = (5.42, 0.4, 0.10, "send", 35, 5.345, 1.001, 3.375, True)
        self.assertIn(case, sim.cases())
        _, measured = sim.run(case)
        self.assertFalse(sim.within_limits("send", 5.42, measured, 5.345, core_mhz=150 / 11))
        self.assertEqual(sim.swd_mhz(5.42, icepi=True), 10)
        self.assertTrue(sim.within_limits("send", 5.42, measured, 5.345, sim.ICEPI_MHZ))
        # The cap alone cannot guarantee timing if the stand-in's own supply is lower.
        with patch.object(sim, "ICEPI_V", 3.267):
            _, lower = sim.run(case)
        self.assertFalse(sim.within_limits("send", 5.42, lower, 5.345, sim.ICEPI_MHZ))

    def test_loaded_reply_uses_target_driver_and_board_reference(self):
        target, vt = 1.71, 1.71 - 0.006 * sim.F2_R1_MAX
        self.assertIn((target, vt), sim.supplies())
        deck, _, _ = sim.deck(target, 0.4, 0.035, "reply", 35, vt)
        self.assertIn(f"Vref vref 0 {vt}", deck)
        self.assertIn("PULSE(0 1.71 ", deck)
        # The lower SWCLK drive takes longer to cross 70% of 1.71 V.
        self.assertAlmostEqual(sim.timing_limit_ns("reply", target, vt), 68.26, places=2)
        with patch.multiple(sim, R_LINE=272.7, PULL_E=2178, EXTRA=6732, R_DOWN=99000):
            _, measured = sim.run((target, 0.9, 0.035, "reply", 35, vt, 1 - sim.PULL_TOL, 3.333))
        self.assertGreater(measured["fall"], 0.95 * sim.timing_limit_ns("reply", target, vt, core_mhz=150 / 9))
        self.assertFalse(sim.within_limits("reply", target, measured, vt, core_mhz=150 / 9))
        self.assertTrue(sim.within_limits("reply", target, measured, vt))

    def test_limits_at_clock_change(self):
        # SWCLK out: 13 ns of buffer, then 220 ohm into this board's UIO2, 7.5 pF of the idle two-way path and 35 pF outside
        clock = 13 - 0.220 * math.log(0.3) * (sum(sim.C_T["UIO2"].values()) + 7.5 + 35)
        flight = 2 * (0.0059 * (sim.TRACK_MM + 134) + 1)          # out and back: boards at 5.9 ps/mm and 1 ns of cable
        for target, divider in ((1.71, 10), (1.8, 10), (1.82, 9), (1.9, 9), (3.3, 9), (4.05, 9), (5.0, 11), (5.42, 11)):
            with self.subTest(target=target):
                self.assertIn(target, sim.T_VT)
                cycles = 2 * divider * 1000 / 150
                self.assertAlmostEqual(sim.timing_limit_ns("send", target), cycles - 20)
                self.assertAlmostEqual(sim.timing_limit_ns("reply", target), cycles - 30 - clock - flight)
                for drive in ("od_send", "od_reply"):
                    self.assertEqual(sim.timing_limit_ns(drive, target), 300)

    def test_capacitance_uses_the_real_track_length(self):
        layout = (Path(__file__).parents[1] / "docs/layout.md").read_text(encoding="utf-8")
        table = layout.split("<!-- fast:begin -->")[1].split("<!-- fast:end -->")[0]
        # The four-layer report predates K1/K2. The six-layer report includes their separate throws.
        split = "Top / bottom / inner copper" in table

        def length(net):
            row = re.search(rf"^\| `{net}` .*?\| Connected \| ([\d. /]+) mm", table, re.M)
            self.assertIsNotNone(row, net)
            layers = list(map(float, row[1].split(" / ")))
            self.assertEqual(len(layers), 3 if split else 2, net)
            self.assertGreater(sum(layers), 0, net)
            return sum(layers)

        for line, bus in (("UIO2", "SCL"), ("UIO3", "SDA")):
            emulator = length(line)
            target = length("T_" + line)
            if split:
                # The SWD switch is behind K2, the connector behind K1. Count all branches, including stubs.
                emulator += length("PCA_" + bus)
                target += length("T_" + bus)
                self.assertLessEqual(length("TX_" + line) + length("RX_" + line), sim.TARGET_MM[line][1], line)
                self.assertLessEqual(length("TW_" + line), 15, line)
                # I2C limits from docs/i2c-pullups.md. Pads and vias must fit in the remaining allowance.
                self.assertLessEqual((length("T_" + bus) + length("P_" + bus)) * sim.TRACK_PF_MM + 62.5, 70, bus)
                self.assertLessEqual(length("A_" + bus) * sim.TRACK_PF_MM, 6, bus)
                self.assertLessEqual(length("B_" + bus) * sim.TRACK_PF_MM, 7.26, bus)
            self.assertLessEqual(emulator, sim.TRACK_MM, line)
            self.assertLessEqual(target, sim.TARGET_MM[line][0], line)


if __name__ == "__main__":
    unittest.main()
