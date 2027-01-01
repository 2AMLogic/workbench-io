"""Regression checks for the proposed ports. No hardware needed."""
import itertools
import pathlib
import re
import subprocess
import sys
import unittest

if __package__:
    from .sim import ports
else:
    from sim import ports


HERE = pathlib.Path(__file__).resolve().parent


class Ports(unittest.TestCase):
    def test_single_stuck_branch(self):
        # Each stage can fail on, even with every signal reading low. This applies
        # to JOIN (signals), SUPPLY (references) and the two M2 socket permits.
        for code, portn, grant in itertools.product(range(8), repeat=3):
            selected = {code} if code and code == grant and (code ^ portn) == 7 else set()
            for enable in (False, True):
                a, b = ports.banks(code, portn, grant, enable)
                expected = selected if enable else set()
                self.assertEqual(a & b, expected)
                for stuck in range(1, 8):
                    self.assertEqual((a | {stuck}) & b, expected)
                    self.assertEqual(a & (b | {stuck}), expected)

    def test_signal_release_precedes_power(self):
        self.assertGreater(ports.power_open(70), ports.GATE + ports.CARD + ports.TURN_OFF)
        self.assertEqual(ports.power_open(800), 800)
        self.assertGreater(ports.POWER_DELAY, 2700)
        self.assertEqual(ports.power_open(None), 6000)
        self.assertEqual(ports.power_open(9500), 6000)
        self.assertLessEqual(ports.power_open(None) + ports.POWER_DELAY, 10_000)

    def test_i2c_rise_with_leakage_and_both_switches(self):
        # Sanity-check the original single-switch counterexample independently.
        self.assertAlmostEqual(ports.pull_time(154), 307.1, places=1)
        self.assertLessEqual(ports.pull_time(119 + 31), 300)
        self.assertGreater(ports.pull_time(119 + 32), 300)
        self.assertEqual(ports.load("UIO3", 0), 35 + 2 * 20 + 3 + 4 * 16)
        self.assertLessEqual(ports.qwiic(5), 300)
        self.assertGreater(ports.qwiic(6), 300)
        self.assertLess(ports.qwiic(200), 1000)

    def test_lost_bias_with_one_shorted_stage(self):
        for contact in (0, 1.2, 3.3, 5.31):
            for b_short, a_short in ((False, False), (True, False), (False, True)):
                after = ports.dead_bias(contact, b_short, a_short)
                self.assertEqual((after["cell"], after["shared"]), (0, 0))
                self.assertLessEqual(after["middle"] - after["rail"], 0.7)
        # The reviewed circuit: a common 12 V feed is back-powered from Pmod 4.
        self.assertGreater(ports.dead_bias(3.3, b_short=True, blocked=False)["shared"], 2)
        # Isolation rests on one good stage.
        self.assertEqual(ports.dead_bias(3.3, b_short=True, a_short=True)["cell"], 3.3)

    def test_rj45_feedback_needs_a_rail(self):
        ramp = [0, 1, 2.5, 4, 4.7, 4.9, 5, 5]
        # Cold start, or another port selected: both enables read low, yet this is off.
        self.assertTrue(ports.tx_off(0))
        self.assertEqual(ports.tx_arm(ramp), "QUALIFIED")
        # After a run the next port waits for the rail, then may arm.
        self.assertEqual([ports.tx_off(v) for v in (5, 4.6, 1, 0.31, 0.29, 0)], [False] * 4 + [True] * 2)
        self.assertEqual(ports.tx_arm(ramp), "QUALIFIED")
        # A sink stuck on passes the dead-rail check but never lets the relay close.
        for low in ((0,), (1,), (0, 1)):
            self.assertEqual(ports.tx_arm(ramp, low), "STUCK")
        for n in range(6):
            self.assertEqual(ports.tx_arm(ramp[:n]), "NO_RAIL")
        self.assertEqual(ports.tx_arm([4.7, 4, 4.7, 4]), "NO_RAIL")
        # A live gate, coil or rail is never off.
        self.assertFalse(ports.tx_off(0, gates=(0, 1)) or ports.tx_off(0, coil=1) or ports.tx_off(5))

    def test_i2s_uses_the_codec_contacts(self):
        text = (HERE.parent / "docs/ports.md").read_text(encoding="utf-8")
        for contact, signal, source, cell in ((1, "LRCLK", "UO5", "UIO0"), (2, "DATA", "UO7", "UIO1"), (4, "BCLK", "UO6", "UIO3")):
            self.assertEqual(ports.I2S[signal], cell)
            self.assertRegex(text, rf"\| {contact} \| [^|]+ \| `{source}` \w+ \| `{cell}` \|")

    def test_jtag_clock_uses_physical_pad(self):
        self.assertEqual(ports.TCK, {"Arm debug": "UIO2", "Pmod": "UIO3"})
        self.assertGreater(ports.reply("UIO3"), ports.reply("UIO2"))

    def test_residual_charge(self):
        for v in (-57, 57):
            self.assertEqual(ports.injector(v, v), (0, 0))
            self.assertEqual(ports.injector(0, v)[0], 380)
            peak, heat = ports.injector(-v, v)
            self.assertEqual(peak, 760)
            self.assertAlmostEqual(heat, 32.49)

    def test_limits_and_documented_figures(self):
        got = subprocess.run([sys.executable, HERE / "sim/ports.py", "--check"], capture_output=True, text=True)
        self.assertEqual(got.returncode, 0, got.stdout + got.stderr)
        text = " ".join((HERE.parent / "docs/ports.md").read_text(encoding="utf-8").split())
        for pattern, *templates in (
            (r"Port switches: (\d+)", "**{0} channels for 30 contacts**"),
            (r"UIO3: (\d+) pF", "| `UIO3` | Header, Qwiic, Arm debug, Pmod, Terminals | 4 | {0} pF |"),
            (r"UIO2: (\d+) pF", "| `UIO2` | Header, Qwiic, Arm debug, Pmod | 3 | {0} pF |"),
            (r"UIO0: (\d+) pF", "| `UIO0`, `UIO1` | Header, Arm debug, Pmod, Terminals | 3 | {0} pF |"),
            (r"UIO4: (\d+) pF", "| `UIO4` to `UIO7` | Header, Pmod | 1 | {0} pF |"),
            (r"UO0: (\d+) pF", "| `UO0` (UART TX) | Header, Terminals | 1 | {0} pF |"),
            (r"UI1: (\d+) pF", "| `UO1`, `UI0`, `UI1` (UART RX) | Header | 0 | {0} pF |"),
            (r"SPI reply (\d+) ns, ([\d.]+) MHz. Send only needs (\d+) ns, ([\d.]+) MHz",
             "{0} ns round trip", "**{1} MHz**", "{2} ns in all", "**{3} MHz** (divide by 7, then 4)"),
            (r"Arm debug JTAG reply (\d+) ns, emulator clock ([\d.]+) MHz",
             "| Arm debug, JTAG | `UIO2` cell, {0} ns reply in four cycles | Emulator clock **{1} MHz**"),
            (r"Pmod JTAG reply (\d+) ns, emulator clock ([\d.]+) MHz",
             "| Pmod, JTAG | `UIO3` cell, {0} ns reply in four cycles | Emulator clock **{1} MHz**"),
            (r"SWD hold (\d+) ns, .* SWCLK ([\d.]+) MHz, line reset ([\d.]+) MHz",
             "needs {0} ns before SWCLK", "**{1} MHz** SWCLK, {2} MHz"),
            (r"UART edge (\d+) ns", "{0} ns edge delay"),
            (r"I2S at ([\d.]+) MHz BCLK: setup (\d+) ns, hold (\d+) ns",
             "{1} ns setup and {2} ns hold", "BCLK **{0} MHz**"),
            (r"Switch bias: ([\d.]+) V .* drain ([\d.]+) V above its rail, ([\d.]+) mA, ([\d.]+) uC",
             "leaves {0} V from", "follows, {1} V below", "at TI's {2} mA maximum", "{3} µC"),
            (r"RJ45 local rail below ([\d.]+) V in (\d+) ms", "from 5.25 V to {0} V in {1} ms"),
            (r"I2C rise ([\d.]+) ns at (\d+) pF outside, ([\d.]+) ns at (\d+) pF",
             "Rise {0} ns at {1} pF outside, {2} ns at {3} pF"),
            (r"I2C standard rise (\d+) ns", "Rise {0} ns with 200 pF outside"),
            (r"Main signal release (\d+) ns, card (\d+) ns, power hold (\d+) ns",
             "≤{0} ns main, ≤{1} ns card", "**{2} ns earliest**"),
            (r"Forced power command (\d+) us, gate budget (\d+) us",
             "| {0} µs latest |", "Allow {1} µs for the FETs to open by the 10 µs deadline"),
            (r"3.3 V, 50 mA: ([\d.]+) W, so at least ([\d.]+) V", "| 3.3 V, 50 mA | {0} W | {1} V |"),
            (r"5.0 V, 50 mA: ([\d.]+) W, so at least ([\d.]+) V", "| 5 V, 50 mA | {0} W | {1} V |"),
            (r"3.3 V, 100 mA: ([\d.]+) W, so at least ([\d.]+) V", "| 3.3 V, 100 mA | {0} W (1.188 A at 4.5 V) | {1} V |"),
            (r"RJ45: ([\d.]+) to ([\d.]+) V peak, up to ([\d.]+) mA. Shorted pair ([\d.]+) mA",
             "**{0} to {1} V**", "At most {2} mA", "could draw {3} mA"),
            (r"opposite edges up to ([\d.]+) ns", "Up to **{0} ns** of the 50 ns half bit"),
            (r"OE# reaches VIH in ([\d.]+) ns, ([\d.]+) ns/V", "**{0} ns**, with {1} ns/V"),
            (r"TX hold-up drop (\d+) mV, margin (\d+) mV", "costs {0} mV, leaving {1} mV"),
            (r"57 V step: (\d+) mA peak and ([\d.]+) uJ", "| 57 V | {0} mA | {1} µJ |"),
            (r"114 V step: (\d+) mA peak and ([\d.]+) uJ", "| 114 V | {0} mA | {1} µJ |"),
            (r"reversal corners: ([\d.]+) A, ([\d.]+) W per resistor, ([\d.]+) V/us, ([\d.]+) uJ",
             "peak by {0} A, each resistor by {1} W, capacitor slew by {2} V/µs and total heat by {3} µJ"),
        ):
            with self.subTest(pattern=pattern):
                found = re.search(pattern, got.stdout)
                self.assertIsNotNone(found, got.stdout)
                for template in templates:
                    self.assertIn(template.format(*found.groups()), text)
        for edge, (length, parts) in ports.EDGES.items():
            with self.subTest(edge=edge):
                for name, (width, _, _) in parts.items():
                    self.assertRegex(text, rf"\| {re.escape(name)} \| [^|]+ \| {width} \|")
                used, spare = re.search(rf"{edge} edge: (\d+) of {length} mm, (\d+) mm spare", got.stdout).groups()
                names = ", ".join(parts)
                self.assertIn(f"| {length} mm | {names} | {used} mm | {spare} mm |", text)


if __name__ == "__main__":
    unittest.main()
