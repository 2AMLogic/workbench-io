"""End-to-end design regressions for the proposed isolated I/O board."""
from dataclasses import replace
from itertools import product
from pathlib import Path
import subprocess
import sys
import unittest

if __package__:
    from .sim import joined_pin, ports, routed_front_end as model, spice
    from .spice_table import assert_spice_table
else:
    from sim import joined_pin, ports, routed_front_end as model, spice
    from spice_table import assert_spice_table

HERE = Path(__file__).resolve().parent


class RoutedBoard(unittest.TestCase):
    def test_reported_figures(self):
        proposal = (HERE.parent / "docs/front-end.md").read_text()
        for script, count in (("joined_pin", 13), ("routed_front_end", 8)):
            with self.subTest(script=script):
                result = subprocess.run([sys.executable, HERE / "sim" / f"{script}.py", "--check"],
                                        text=True, capture_output=True)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                rows = [r for r in result.stdout.splitlines() if r.startswith("|")]
                self.assertEqual(len(rows), count)
                if script == "joined_pin":
                    assert_spice_table(self, proposal, "| Supply | Load |", rows[:8])
                    rows = rows[8:]
                for row in rows:
                    self.assertIn(row, proposal.splitlines())

    def test_missing_measurement_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "missing never"):
            spice.run("""unreachable threshold
Vone node 0 1
Rone node 0 1k
.tran 1n 1u
.control
run
meas tran never WHEN v(node)=2 RISE=1
quit
.endc
.end
""")

    def test_one_to_one_routing(self):
        self.assertTrue(model.routes_ok(model.WII, "Qwiic"))
        for cell in ("UIO2", "UIO3", "UIO4"):
            self.assertFalse(model.routes_ok(model.WII + (model.Route("UIO5", cell, "drain"),), "Qwiic"))
        for pad, mode in (("UI0", "out"), ("UO0", "in"), ("UI1", "drain"), ("UIO8", "out")):
            self.assertFalse(model.routes_ok([model.Route(pad, "UIO0", mode)], "Header"))
        for port, cells in ports.PORTS.items():
            for cell, pad in product(cells, model.PADS):
                mode = "in" if pad.startswith("UI") else "out"
                if port != "Qwiic":
                    self.assertTrue(model.routes_ok([model.Route(pad, cell, mode)], port))
        data = model.Route("UIO4", "UIO0", "turn", direction="UO2")
        self.assertTrue(model.routes_ok([data], "Header"))
        self.assertFalse(model.routes_ok([replace(data, direction="")], "Header"))
        self.assertFalse(model.routes_ok([data, model.Route("UO2", "UO0", "out")], "Header"))
        can = [model.Route("UO0", "UO0", "out"), model.Route("UI0", "UI0", "in")]
        self.assertTrue(model.routes_ok(can, "M1", {"UO0": "out", "UI0": "in"}))
        self.assertFalse(model.routes_ok(can, "M1", {"UO0": "out", "UI0": "out"}))

    def test_ps2_pairs_follow_the_pad_and_reserve_both_positions(self):
        clock = model.Route("UIO2", "UIO2", "drain", feedback="UI2")
        data = model.Route("UIO3", "UIO3", "drain", feedback="UI3")
        for clk, dat in ((clock, data), (replace(clock, pad="UIO0"), replace(data, pad="UIO7"))):
            self.assertTrue(model.routes_ok([clk, dat], "M1", model.PS2))
            for bad in ("", "UI3", "UIO2", "UI8"):
                self.assertFalse(model.routes_ok([replace(clk, feedback=bad)], "M1", model.PS2))
            other = model.Route("UI1", "UI2", "in")
            for routes in ([other, clk], [clk, other]):
                self.assertFalse(model.routes_ok(routes, "M1", {**model.PS2, "UI2": "in"}))
        self.assertFalse(model.routes_ok([replace(clock, feedback="")], "M1", {"UIO2": "drain"}))
        alias = dict(model.PS2, UIO3=("drain", "UI2"))
        self.assertFalse(model.routes_ok([clock, replace(data, feedback="UI2")], "M1", alias))
        self.assertFalse(model.routes_ok([clock], "Header"))

    def test_user_choice_requires_live_reference(self):
        route = model.Route("UO0", "UO0", "out", rail=3.3)
        self.assertFalse(model.levels_ok([route], "Header", 1.8))
        self.assertTrue(model.levels_ok([route], "Header", 1.8, {"UO0"}))
        self.assertFalse(model.levels_ok([route], "Header", 1.8, {"UO0"}, sourcing=True))
        for reference in (None, float("nan"), 0, 1.1, 5.31, 24):
            self.assertFalse(model.levels_ok([route], "Header", reference, {"UO0"}))
        for rail in (-1, 5.5, 12, 24):
            self.assertFalse(model.levels_ok([replace(route, rail=rail)], "Header", 3.3, {"UO0"}))
        self.assertFalse(model.levels_ok(model.WII, "Qwiic", 5, {"UIO2", "UIO3"}))

    def test_denied_grant_never_sends_power_or_drive(self):
        for veto in (dict(computer=False), dict(secondary=False), dict(reset=True), dict(loading=True),
                     dict(configured=False), dict(version=0), dict(fault=True), dict(settings_ok=False),
                     dict(off_checked=False), dict(code=2, complement=5), dict(volts=0.15),
                     dict(valid=False), dict(reverse=True)):
            gate = model.Gates()
            for t in (0, 10, 1010, 2000, 4000, 20000):
                x = model.Inputs(power_arm=t > 0, signal_arm=t >= 4000, confirm=t >= 20000,
                                 reference_ok=True, contact_ok=True, volts=3.3 if t >= 2000 else 0)
                if t <= 1010:
                    x = replace(x, **veto)
                self.assertFalse(any(gate.step(t, x)), (t, veto))

    def test_early_confirmation_cannot_arm_later(self):
        gate = model.Gates(port=5, source=False)
        idle = model.Inputs(code=5, complement=2, reference_ok=True, contact_ok=True, volts=3.3)
        gate.step(0, idle)
        arm = replace(idle, signal_arm=True)
        gate.step(1, arm)
        held = replace(arm, confirm=True)
        self.assertFalse(any(gate.step(15_051, held)))
        self.assertEqual(gate.step(15_052, held), (set(), {5}, set()))
        gate.step(15_053, arm)
        self.assertEqual(gate.step(15_054, held), (set(), {5}, {5}))
        self.assertFalse(any(gate.step(15_055, replace(held, volts=0))))
        self.assertFalse(any(gate.step(15_056, held)))
        with self.assertRaises(ValueError):
            model.Gates(port=5, source=True)

    def test_missing_feedback_does_not_delay_independent_release(self):
        self.assertEqual(model.release(True, True, None, 1), (660, 5900, 9900))
        self.assertEqual(model.release(False, False, 70, 0), (280, 500, 4500))
        self.assertEqual(model.interlocks(), 13)

    def test_repeated_arm_cannot_reuse_confirmation(self):
        for source, pulse in ((False, "signal_arm"), (True, "signal_arm"), (True, "power_arm")):
            with self.subTest(source=source, pulse=pulse):
                port = 1 if source else 5
                gate = model.Gates(port, source)
                idle = model.Inputs(code=port, complement=port ^ 7, volts=0 if source else 3.3)
                gate.step(0, idle)
                power = replace(idle, power_arm=source)
                gate.step(10, power)
                gate.step(1010, power)
                live = replace(power, volts=3.3, reference_ok=True, off_checked=not source)
                gate.step(1020, live)
                arm = replace(live, signal_arm=True)
                gate.step(2020, arm)
                run = replace(arm, confirm=True, contact_ok=True, off_checked=False)
                self.assertEqual(gate.step(17_071, run)[2], {port})
                # Returning the pulse low leaves the edge latch set.
                low = replace(run, confirm=False, **{pulse: False})
                self.assertEqual(gate.step(17_072, low)[2], {port})
                again = replace(low, **{pulse: True})
                for elapsed in (0, 1, 15_000, 15_050, 15_051, 30_000):
                    self.assertFalse(any(gate.step(17_073 + elapsed, again)))
                    self.assertFalse(gate.drive)
                self.assertTrue(gate.fault)
                self.assertFalse(any(gate.step(50_000, run)))

    def test_reversal_and_retrigger(self):
        commands = [1]*150 + [-1]*10 + [1]*120 + [-1]*120
        trace = list(model.bridge(commands))
        self.assertEqual(trace, [0]*100 + [1]*50 + [0]*110 + [1]*20 + [0]*100 + [-1]*20)
        with self.assertRaisesRegex(ValueError, "overlap"):
            list(model.bridge(commands, removal=110))

    def test_pin_fault_retained_until_user_recovery(self):
        cells = [joined_pin.Readback() for _ in range(24)]
        for _ in range(500):
            cells[7].sample(1, 0)
            cells[21].sample(None, 0)
        for _ in range(2000):
            cells[7].sample(1, 1)
        for user, off in ((False, True), (True, False)):
            cells[7].recover(user=user, off=off)
            self.assertEqual([i for i, c in enumerate(cells) if c.latched], [7])
        cells[7].recover(user=True, off=True)
        self.assertFalse(any(c.latched or c.score for c in cells))

    def test_short_score_freezes_on_trip(self):
        for bit in ("0", "1"):
            self.assertEqual(joined_pin.monitor(bit, 250, (481, 910), short=1-int(bit)), (5000, 5000, 5000))
        self.assertIsNone(joined_pin.monitor("1", 250, (481, 910), short=0, released=True)[1])
        self.assertIsNotNone(joined_pin.monitor("01", 500, (481, 910))[1])

    def test_rate_guard_cannot_be_blanked(self):
        for delay, blank, dwell in ((138, 140, 160), (182, 200, 250)):
            def trip(period, bits="01", **kwargs):
                return joined_pin.monitor(bits, 1e6 / period, (delay, delay), blank, **kwargs)[1]

            with self.subTest(dwell=dwell):
                self.assertEqual(trip(100, short=0), 110)
                self.assertEqual(trip(100, short=1), 110)
                self.assertEqual(trip(5), 20)  # two edges between samples
                self.assertEqual(trip(dwell - 1), dwell + 10)
                self.assertIsNone(trip(dwell))
                self.assertIsNone(trip(dwell / 2, bits="0011"))
                self.assertIsNone(trip(100, released=True, short=0))

                pin = joined_pin.Readback(dwell)
                pin.transition(0)
                pin.transition(dwell - 1)
                pin.sample(0, 0, masked=True)
                self.assertTrue(pin.latched)
                for user, off in ((True, False), (False, True)):
                    pin.recover(user=user, off=off)
                    self.assertTrue(pin.latched)
                pin.recover(user=True, off=True)
                pin.transition(0)
                pin.transition(dwell)
                self.assertFalse(pin.latched)
