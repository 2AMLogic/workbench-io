"""Regression checks for the proposed ports. No hardware needed."""
import itertools
import pathlib
import re
import subprocess
import sys
import unittest

if __package__:
    from .sim import ports, routed_front_end as model, spice
else:
    from sim import ports, routed_front_end as model, spice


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
        self.assertEqual(ports.power_open(None), 5600)
        self.assertEqual(ports.power_open(9500), 5600)
        self.assertLessEqual(ports.power_open(None) + ports.POWER_DELAY + 400, 10_000)

    def test_i2c_rise_with_leakage_and_both_switches(self):
        # Sanity-check the original single-switch counterexample independently.
        self.assertAlmostEqual(ports.pull_time(154), 307.1, places=1)
        self.assertLessEqual(ports.pull_time(119 + 31), 300)
        self.assertGreater(ports.pull_time(119 + 32), 300)
        self.assertEqual(ports.load("UIO3", 0), 35 + 2 * 20 + 3 + 4 * 16)
        self.assertLessEqual(ports.qwiic(5), 300)
        self.assertGreater(ports.qwiic(6), 300)
        self.assertLess(ports.qwiic(200), 1000)

    def test_i2c_txn_requires_hold_and_repeated_start_at_contacts(self):
        # UIO3 and UIO2 with the same external load, different internal stubs.
        self.assertEqual((ports.load("UIO3", 200), ports.load("UIO2", 200)), (342, 326))
        edges = dict(scl_fall=157.9, sda_fall=125.9, sda_rise=300, scl_rise=1000, scl_read=900)
        txn = ports.i2c_txn(10, **edges)
        self.assertAlmostEqual(txn.hold, -32)
        self.assertAlmostEqual(txn.restart, 3425.9)
        self.assertFalse(txn.standard_ok())
        slow = ports.i2c_txn(5, **edges)
        self.assertGreater(slow.restart, 4700)
        self.assertEqual(slow.hold, txn.hold)
        self.assertFalse(slow.standard_ok())

        # Synthetic delayed SDA controls, including an early low-to-high edge.
        edges.update(sda_fall=200, scl_read=1250)
        self.assertEqual(ports.i2c_txn(8, **edges).restart, 4700)
        self.assertTrue(ports.i2c_txn(8, **edges).standard_ok())
        self.assertFalse(ports.i2c_txn(8, **dict(edges, scl_read=1249)).standard_ok())
        self.assertFalse(ports.i2c_txn(8, **dict(edges, sda_rise=150)).standard_ok())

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

    def test_swd_pad_corners(self):
        # Measure from the switch thresholds. A second pad starts discharged
        # with its weak return still on, bounding release of the low detector.
        # Apply the 30 uA pad allowance in both directions.
        for v, up, down, leak in itertools.product((3.15, 3.45), (2178, 2222), (425.7, 434.3), (-30e-6, 30e-6)):
            m = spice.run(f"""SWD weak return
Vcc rail 0 {v}
Rpull rail pad {up}
Cpad pad 0 46p
Ipad pad 0 {leak}
Rret pad mid {down}
Venable en 0 PULSE(1 0 100n 0.01n 0.01n 1200n 2400n)
Sret mid 0 en 0 sw
.model sw SW(RON=1 ROFF=1e9 VT=0.5 VH=0.05)
Rup rail det {up}
Rdown det 0 {down + 1}
Cdet det 0 46p
Idet det 0 {leak}
.ic v(det)=0
.tran 0.025n 1400n
.control
run
meas tran low find v(pad) at=99n
meas tran rise trig v(en) val=0.45 fall=1 targ v(pad) val=2 rise=1
meas tran fall trig v(en) val=0.55 rise=1 targ v(pad) val=0.8 fall=1
meas tran detect when v(det)=0.38 rise=1
quit
.endc
.end
""")
            self.assertAlmostEqual(m["low"], (v - leak * up) * (down + 1) / (up + down + 1), delta=1e-6)
            self.assertTrue(0.38 < m["low"] < 0.8)
            calculated = ports.pad_delays(v, up, down + 1, leak)
            self.assertIn(calculated, ports.PAD_DELAYS)
            for edge, delay in zip(("rise", "fall", "detect"), calculated):
                self.assertAlmostEqual(m[edge] * 1e9, delay, delta=0.01)
                self.assertLessEqual(m[edge] * 1e9, ports.RETURN)

    def test_swd_host_divider_includes_weak_low_release(self):
        rise = ports.pad_delays(3.15, 2222, 426.7, 30e-6)[0]
        self.assertAlmostEqual(ports.pad_delays(3.15, 2222, 426.7)[0], 85.038263, places=6)
        self.assertAlmostEqual(rise, 88.955, places=3)
        self.assertEqual(len(ports.PAD_DELAYS), 16)
        self.assertEqual(max(map(max, ports.PAD_DELAYS)), rise)
        self.assertEqual(ports.RETURN, 88.96)
        pull = ports.pull_time(177, start=0, resistance=2252, leak=24e-6, rail=(1.782 - 0.026) / 1.005)
        setup = ports.RETURN + 80 + 34.4 + 5 + 18.4 + pull + 20
        self.assertAlmostEqual(setup, 768.48, delta=0.01)
        self.assertGreater(setup, 0.95 * 121 * 1000 / 150)
        self.assertLessEqual(setup, 0.95 * 122 * 1000 / 150)
        self.assertEqual(ports.clock(setup, 1), 150 / 122)
        self.assertIn("| 1.8 V | Host | 768 / 361 | 1.230 | 0.077 | 0.307 | 45 / 3706 / 1400 |",
                      list(ports.timing_rows()))

    def test_swd_divider_follows_the_window_in_the_grant(self):
        # Leakage opposes the pull, charged from zero. Measure the rise apart from the closed form.
        for rail, window, rise, host, probe in ((3.3, (3.267, 3.333), 541.656, 125, 63), (3.3, (3.3, 3.3), None, 123, 62),
                                                (1.2, (1.232, 1.232), 619.699, 137, 69)):
            with self.subTest(rail=rail, window=window):
                found = {image: ports.swd_divider(image, rail, True, window) for image in ports.SWD}
                self.assertEqual((found["Host"][0], found["Probe"][0]), (host, probe))
                top = (window[1] + 0.026) / 0.995
                m = spice.run(f"""SWD rise on a board rail
Vcc rail 0 {rail * 0.99 * 0.99}
Rpull rail line 2252
Cline line 0 177p
Ileak line 0 24u
.ic v(line)=0
.tran 0.1n 1500n uic
.control
run
meas tran rise when v(line)={0.7 * top} rise=1
quit
.endc
.end
""")
                if rise:
                    self.assertAlmostEqual(m["rise"] * 1e9, rise, delta=0.05)
                setup = m["rise"] * 1e9 + 246.76
                self.assertAlmostEqual(found["Host"][1], setup, delta=0.1)
                for image, cycles in (("Host", 1), ("Probe", 2)):
                    divider = found[image][0]
                    self.assertLessEqual(setup, 0.95 * cycles * divider * 1000 / 150)
                    self.assertGreater(setup, 0.95 * cycles * (divider - 1) * 1000 / 150)
        # A lower followed reference and a higher board target are each slower.
        self.assertGreater(ports.swd_divider("Host", 3.3, False, (3.0, 3.3))[1], ports.swd_divider("Host", 3.3)[1])
        self.assertGreater(ports.swd_divider("Host", 3.3, True, (3.3, 3.4))[1], ports.swd_divider("Host", 3.3, True)[1])

    def test_each_published_window_can_be_granted(self):
        for rail, window in ports.READINGS.items():
            for board in (False, True):
                swd = [model.Route("UIO2", "UIO2", "out", idle=0, load_a=0, rail=rail if board else 0),
                       model.Route("UIO3", "UIO3", "drain", pull=2200, rail=rail if board else 0)]
                self.assertTrue(model.levels_ok(swd, "Arm debug", window, {"UIO2", "UIO3"}), (rail, board))
                for image in ports.SWD:
                    self.assertLess(ports.swd_divider(image, rail, False)[1], ports.swd_divider(image, rail, True)[1])
        self.assertFalse(ports.spi_select_ok(1.2, board=True))

    def test_spi_select_must_pass_before_advertising_a_rate(self):
        self.assertFalse(ports.spi_select_ok(1.2))
        self.assertTrue(all(ports.spi_select_ok(v) for v in (1.8, 2.5, 3.3, 5)))
        low, full = list(ports.timing_rows())[:2]
        self.assertIn("| 1.2 V | 275 ns | — | Refuse (CS) | Refuse (CS) |", low)
        self.assertIn("| 1.8 V | 218 ns | 21 |", full)

    def test_spi_samples_follow_the_pinned_launch_edges(self):
        delay = ports.reply("UIO3", 3.3)
        self.assertAlmostEqual(delay, 209.7, places=1)
        for mode in range(4):
            first, second = ports.spi_bursts(mode)
            self.assertEqual((first.cycles, first.kept), (4, False))
            self.assertEqual((second.cycles, second.kept), (10, True))
            if mode in (1, 3):
                self.assertEqual((first.sample, second.sample), (1, 4))
                self.assertAlmostEqual(first.reply_spare(150/17, delay), -96.4, places=1)
                self.assertAlmostEqual(second.reply_spare(150/14, delay), 163.6, places=1)
            else:
                self.assertEqual((first.sample, second.sample), (3, 6))
                self.assertAlmostEqual(second.reply_spare(150/14, delay), 350.3, places=1)
            # Same divider for both bursts. Dwell limits the first burst,
            # but the later IN must still meet its own reply budget.
            cycle = max(b.min_cycle(175.9, delay) for b in (first, second))
            core = ports.clock(cycle, 1)
            self.assertEqual(core, 150/14)
            self.assertAlmostEqual(core/first.cycles, 2.679, places=3)
            self.assertAlmostEqual(core/second.cycles, 1.071, places=3)
            self.assertGreater(second.min_cycle(175.9, 600), cycle)
            self.assertEqual(first.min_cycle(175.9, 600), cycle)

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
            (r"Arm debug JTAG reply (\d+) ns at 3.3 V", "Arm UIO2 {0} ns"),
            (r"Pmod JTAG reply (\d+) ns at 3.3 V", "Pmod UIO3 {0} ns"),
            (r"SPI modes 1/3 at divider 17: first IN spare (-[\d.]+) ns, discarded",
             "first IN spare {0} ns, discarded"),
            (r"1.2 V SPI: target CS pull at most (\d+) kΩ, low load at least (\d+) µA, refuse",
             "the target pull must be at most {0} kΩ", "draws at least {1} µA when low"),
            (r"I2S pulse ([\d.]+) ns, below 160 ns; divider 4 gives ([\d.]+) ns",
             "{0} ns pulse below 160 ns", "Divider 4 gives {1} ns minimum pulse"),
            (r"CAN loop ([\d.]+) ns, spare ([\d.]+) ns", "CAN loop {0} ns, spare {1} ns"),
            (r"I2S at ([\d.]+) MHz BCLK: setup (\d+) ns, hold (\d+) ns",
             "{1} ns setup and {2} ns hold", "BCLK **{0} MHz**"),
            (r"Switch bias: ([\d.]+) V .* drain ([\d.]+) V above its rail, ([\d.]+) mA, ([\d.]+) uC",
             "leaves {0} V from", "follows, {1} V below", "at TI's {2} mA maximum", "{3} µC"),
            (r"RJ45 local rail below ([\d.]+) V in (\d+) ms", "from 5.25 V to {0} V in {1} ms"),
            (r"I2C rise ([\d.]+) ns at (\d+) pF outside, ([\d.]+) ns at (\d+) pF",
             "Rise {0} ns at {1} pF outside, {2} ns at {3} pF"),
            (r"I2C standard rise (\d+) ns", "Rise {0} ns with 200 pF outside"),
            (r"I2C at 10 MHz core: low (\d+) ns, high (\d+) ns, ACK spare (\d+) ns",
             "{0} ns low, {1} ns high and {2} ns ACK spare"),
            (r"i2c_txn bounds: hold (-\d+) ns, repeated START setup (\d+) ns, refuse",
             "hold {0} ns and repeated START setup {1} ns"),
            (r"Main signal release (\d+) ns, card (\d+) ns, power hold (\d+) ns",
             "≤{0} ns main, ≤{1} ns card", "**{2} ns earliest**"),
            (r"Forced power command ([\d.]+) us, gate budget (\d+) us",
             "| {0} µs latest |", "Allow {1} µs for the FETs to open by the 10 µs deadline"),
            (r"3.3 V, 50 mA: ([\d.]+) W, so at least ([\d.]+) V", "| 3.3 V, 50 mA | {0} W | {1} V |"),
            (r"5.0 V, 50 mA: ([\d.]+) W, so at least ([\d.]+) V", "| 5 V, 50 mA | {0} W | {1} V |"),
            (r"3.3 V, 100 mA: ([\d.]+) W, so at least ([\d.]+) V", "| 3.3 V, 100 mA | {0} W | {1} V |"),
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
        rows = [r for r in got.stdout.splitlines() if r.startswith("|")]
        self.assertEqual(len(rows), 30)
        front = (HERE.parent / "docs/front-end.md").read_text(encoding="utf-8")
        pad = next(line for line in got.stdout.splitlines() if line.startswith("SWD pad rise"))
        self.assertIn(pad, " ".join(front.split()))
        swd = next(row for row in rows if row.startswith("| 3.3 V | Probe"))
        setup, ack = swd.split("|")[3].strip().split(" / ")
        self.assertIn(f"Arm debug SWD at 3.3 V | {setup} ns setup, {ack} ns ACK.", text)
        for row in rows:
            self.assertIn(row, front)
            if "Probe" not in row and "Host" not in row:
                self.assertIn(row, text)
        for edge, (length, parts) in ports.EDGES.items():
            with self.subTest(edge=edge):
                for name, (width, _, _) in parts.items():
                    self.assertRegex(text, rf"\| {re.escape(name)} \| [^|]+ \| {width} \|")
                used, spare = re.search(rf"{edge} edge: (\d+) of {length} mm, (\d+) mm spare", got.stdout).groups()
                names = ", ".join(parts)
                self.assertIn(f"| {length} mm | {names} | {used} mm | {spare} mm |", text)


if __name__ == "__main__":
    unittest.main()
