"""PoE budget checks. Run with python3 -m unittest discover -s hardware -p test_poe_budget.py."""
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

    def test_rated_and_device_cases_deliver_the_stated_power(self):
        for kind, t in poe.TYPES.items():
            (_, device), (_, rated), (_, held) = poe.cases(kind)
            self.assertAlmostEqual(poe.at_jack(rated)[0], t["pse_w"])
            self.assertAlmostEqual(poe.at_jack(device)[0] - device ** 2 * t["r_loop"], t["pd_w"])
            self.assertLess(device, rated)
            self.assertLess(rated, held)                       # the rated output stays under the overload threshold

    def test_figures_quoted_in_the_text(self):
        held = poe.TYPES[2]["icut"] * (1 + poe.ICUT_TOL)
        low = poe.V_RAIL * 0.97 - poe.V_DIODE - held * poe.R_PORT
        self.assertEqual((f"{low:.1f}", f"{poe.V_RAIL * 1.03:.1f}"), ("51.4", "55.6"))
        self.assertIn("51.4 to 55.6 V", DOC)
        # Sense voltages in mV over the 0.255 Ω resistor (SLUSBX9J p7): limits, foldback floor and disconnect
        amps = [round(mv / poe.R_SENSE) for mv in (102, 114.7, 260, 285, 15, 31, 1.275, 2.55)]
        self.assertEqual(amps, [400, 450, 1020, 1118, 59, 122, 5, 10])
        self.assertEqual(round(25e3 * 2e6 / (25e3 + 2e6) / 1e3, 1), 24.7)          # a 2 MΩ sense beside a 25 kΩ device
        decay = [47e-6 * (poe.V_RAIL - 28) / amps for amps in (poe.I_VPWR, poe.I_VPWR / 2)]
        self.assertEqual([round(s, 2) for s in decay], [0.17, 0.35])               # rail capacitor down to 28 V
        self.assertAlmostEqual(5 * 0.1e-6 * 190e3, 0.095)                          # port capacitor through 190 kΩ
        self.assertAlmostEqual(5 * 0.1e-6 * 2e6, 1.0)                              # cable side through the sense


if __name__ == "__main__":
    unittest.main()
