"""PoE budget checks. Run with python3 -m unittest discover -s hardware -p test_poe_budget.py."""
import math
import unittest
from pathlib import Path

from sim import poe_budget as poe

DOC = (Path(__file__).parents[1] / "docs/poe.md").read_text(encoding="utf-8")


class PoeBudgetTest(unittest.TestCase):
    def test_document_has_every_calculated_row(self):
        self.assertEqual([row for row in poe.tables() if row and row not in DOC], [])

    def test_ti_figures_agree_when_the_cable_figure_is_the_loop(self):
        for t in poe.TYPES.values():
            self.assertAlmostEqual(t["v_min"] * t["i_max"], t["pse_w"])
            self.assertAlmostEqual(t["pse_w"] - t["i_max"] ** 2 * t["r_loop"], t["pd_w"])

    def test_every_watt_at_the_jack_is_accounted_for(self):
        for kind in poe.TYPES:
            for _, amps in poe.cases(kind):
                port, rail, jack, amps_in = poe.at_jack(amps)
                self.assertAlmostEqual(port + amps ** 2 * poe.R_PORT + poe.V_DIODE * amps + poe.P_HOUSE, rail)
                self.assertAlmostEqual(jack - amps_in ** 2 * poe.R_IN, rail / poe.ETA)
                self.assertAlmostEqual(jack, poe.V_IN * amps_in)

    def test_adapter_rating_keeps_the_reserve_in_every_row(self):
        rows = [row.split("|")[4:6] for row in poe.tables() if row.startswith(tuple(f"| {base}," for base in poe.BASE))]
        boxes = list(poe.whole_box())
        self.assertEqual(len(rows), len(boxes))
        for (amps_shown, watts_shown), (_, _, _, _, amps) in zip(rows, boxes):
            self.assertEqual(amps_shown.strip(), f"{amps:.2f} A")
            rating = int(watts_shown.split()[0])
            self.assertLessEqual(amps, (1 - poe.RESERVE) * rating / poe.V_ADAPTER)
            self.assertGreater(amps, (1 - poe.RESERVE) * (rating - 1) / poe.V_ADAPTER)   # one watt less is too small
        type1 = max(amps for _, _, name, _, amps in boxes if name.startswith("Type 1"))
        both = max(amps for *_, amps in boxes)
        self.assertEqual((poe.adapter_w(type1), poe.adapter_w(both), f"{both:.2f}"), (64, 89, "2.95"))
        self.assertEqual(f"{1 - type1 * poe.V_ADAPTER / 60:.1%}", "14.9%")         # what a 60 W adapter keeps free

    def test_shared_input_loss_follows_the_total_current(self):
        for _, watts, name, total, amps in poe.whole_box():
            port_amps = next(a for kind in poe.TYPES for n, a in poe.cases(kind) if n == name)
            _, rail, alone, alone_amps = poe.at_jack(port_amps)
            self.assertAlmostEqual(total, rail / poe.ETA + watts + amps ** 2 * poe.R_IN)
            self.assertGreater(total, alone + watts + watts ** 2 / poe.V_IN ** 2 * poe.R_IN)   # more than the parts
            self.assertGreater(amps, alone_amps)

    def test_rated_and_device_cases_deliver_the_stated_power(self):
        for kind, t in poe.TYPES.items():
            (_, device), (_, rated), (_, held) = poe.cases(kind)
            self.assertAlmostEqual(poe.at_jack(rated)[0], t["pse_w"])
            self.assertAlmostEqual(poe.at_jack(device)[0] - device ** 2 * t["r_loop"], t["pd_w"])
            self.assertLess(device, rated)
            self.assertLess(rated, held)                       # the rated output stays under the overload threshold

    def test_power_figures_quoted_in_the_text(self):
        text = " ".join(DOC.split())
        box = [f"{total:.1f} W" for _, _, _, total, _ in poe.whole_box()]
        jack = [f"{poe.at_jack(amps)[2]:.1f} W" for kind in poe.TYPES for _, amps in poe.cases(kind)]
        for quote in (f"calculated {jack[1]} from the DC jack", f"needs {box[0]} with low-voltage pins",
                      f"and {box[4]} with every rail granted", f"and {box[5]} at the overload threshold",
                      f"calculated {jack[4]} from the DC jack",
                      f"{float(box[2][:-2]):.0f} to {float(box[6][:-2]):.0f} W for the whole box"):
            self.assertIn(quote, text)

    def test_figures_quoted_in_the_text(self):
        held = poe.TYPES[2]["icut"] * (1 + poe.ICUT_TOL)
        low = poe.V_RAIL * 0.97 - poe.V_DIODE - held * poe.R_PORT
        self.assertEqual((f"{low:.1f}", f"{poe.V_RAIL * 1.03:.1f}"), ("51.4", "55.6"))
        self.assertIn("51.4 to 55.6 V", DOC)
        # Sense voltages in mV over the 0.255 Ω resistor (SLUSBX9J p7): limits, foldback floor and disconnect
        amps = [round(mv / poe.R_SENSE) for mv in (102, 114.7, 260, 285, 15, 31, 1.275, 2.55)]
        self.assertEqual(amps, [400, 450, 1020, 1118, 59, 122, 5, 10])
        self.assertEqual(round(25e3 * 2e6 / (25e3 + 2e6) / 1e3, 1), 24.7)          # a 2 MΩ sense beside a 25 kΩ device
        # Rail capacitor down to 28 V at the maximum and typical supply current. Neither bounds the real time
        decay = [47e-6 * (poe.V_RAIL - 28) / amps for amps in (poe.I_VPWR, 0.0035)]
        self.assertEqual([round(s, 2) for s in decay], [0.17, 0.35])
        inrush = [round(mv / poe.R_SENSE) for mv in (10, 31, 102, 114.7)]          # at 1 V, then from 30 V up (p7)
        self.assertEqual(inrush, [39, 122, 400, 450])
        # A reading with 3.5% error that still proves the source voltage is in the reported window
        self.assertEqual([math.ceil(v * 1.035 * 10) / 10 for v in (44, 50)] + [math.floor(57 * 0.965 * 10) / 10],
                         [45.6, 51.8, 55.0])
        missed = poe.V_DIODE + held * (poe.R_SWITCH + poe.R_FUSE + poe.R_WIRE)     # between the chip's pins and RJ45
        self.assertEqual(round(missed, 1), 0.8)
        cycle = 0.5 + 0.5 + 2 * (0.013 + 0.012)                # pause, detection, two class and mark events (p10)
        self.assertAlmostEqual(cycle, 1.05)
        self.assertLessEqual(2 * cycle + 0.07 + 0.3, 2.5)                          # the attempt timer's starting value
        self.assertAlmostEqual(5 * 0.1e-6 * 190e3, 0.095)                          # port capacitor through 190 kΩ
        self.assertAlmostEqual(5 * 0.1e-6 * 2e6, 1.0)                              # cable side through the sense


if __name__ == "__main__":
    unittest.main()
