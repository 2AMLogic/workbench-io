"""End-to-end design regressions for the proposed isolated I/O board."""
from dataclasses import replace
from itertools import product
from pathlib import Path
import subprocess
import sys
import unittest

from sim import joined_pin, ports, routed_front_end as model, spice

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
                for row in rows:
                    self.assertIn(row, proposal)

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
