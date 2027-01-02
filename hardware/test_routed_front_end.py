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

    def test_shifter_current_includes_parking_and_both_plateaux(self):
        old = joined_pin.contact(1.2, 50, 1.01, park=10_000)
        self.assertAlmostEqual(-old["dc_high"] * 1e6, 122.2, delta=0.1)
        self.assertGreater(joined_pin.steady_load(old), 100e-6)
        for factor in (0.99, 1.01):
            run = joined_pin.contact(1.212, 50, factor, park=47_000 * 0.99)
            self.assertAlmostEqual(joined_pin.steady_load(run) * 1e6, 28.3, delta=0.1)
            self.assertLess(joined_pin.steady_load(run) + 24e-6 + 45e-6, 100e-6)
        self.assertEqual(joined_pin.steady_load({"dc_high": -30e-6, "dc_low": 110e-6}), 110e-6)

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

    def test_1v2_steady_load_includes_selected_pulls(self):
        for route in (model.Route("UO0", "UO0", "out", rail=1.2),
                      model.Route("UIO0", "UIO0", "turn", direction="UO2")):
            for load, pull, allowed in ((None, 0, False), (45e-6, 0, True), (46e-6, 0, False),
                                        (0, 2200, False), (0, 4700, False), (18e-6, 47000, True),
                                        (19e-6, 47000, False)):
                signal = replace(route, pull=pull, load_a=load)
                self.assertEqual(model.levels_ok([signal], "Header", 1.2, {route.cell}), allowed)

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

    def test_denied_pulse_cannot_prequalify_a_dead_port(self):
        for voltage in (0, 0.150):
            gate = model.Gates()
            for t in range(0, 1040, 10):
                state = model.Inputs(confirm=t <= 10, power_arm=t in (10, 1030),
                                     volts=voltage if t == 1030 else 0)
                self.assertFalse(any(gate.step(t, state)))
                self.assertFalse(gate.supply.power)
                if t < 1030:
                    self.assertFalse(gate.valid)
                    self.assertEqual(gate.supply.phase, "OFF")
            if voltage:
                self.assertEqual(gate.supply.reason, "LIVE")
                self.assertTrue(gate.fault)
                self.assertFalse(any(gate.step(2030, model.Inputs())))
            else:
                self.assertEqual(gate.supply.phase, "CHECK")
                self.assertFalse(any(gate.step(2029, model.Inputs())))
                self.assertEqual(gate.step(2030, model.Inputs())[0], {1})

    def test_veto_through_power_closure(self):
        for when, veto in product((10, 510, 1010), (dict(off_checked=False), dict(valid=False),
                                                    dict(volts=0.150), dict(local=0.150), dict(reverse=True))):
            with self.subTest(when=when, veto=veto):
                gate = model.Gates()
                for t in range(0, 2030, 10):
                    sample = model.Inputs(power_arm=t == 10)
                    self.assertFalse(any(gate.step(t, replace(sample, **veto) if t == when else sample)))
                    self.assertFalse(gate.supply.power)
                self.assertTrue(gate.fault)

    def arm(self, source):
        """Arm at 2020 µs, with no contact check or final confirmation yet."""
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
        self.assertTrue(gate.armed)
        return gate, replace(arm, contact_ok=True, off_checked=False)

    def test_contact_needs_continuous_good_time_after_settling(self):
        for source in (False, True):
            gate, good = self.arm(source)
            for t in (2021, 17_020, 17_021, 17_070):
                self.assertFalse(gate.step(t, good)[1])
            self.assertFalse(gate.step(17_071, replace(good, contact_ok=False))[1])
            for t in (17_072, 17_121):
                self.assertFalse(gate.step(t, good)[1])
            self.assertEqual(gate.step(17_122, good)[1:], ({gate.port}, set()))

    def test_contact_loss_with_only_pulls_cannot_reconnect(self):
        for source in (False, True):
            gate, good = self.arm(source)
            gate.step(17_030, good)
            self.assertEqual(gate.step(17_080, good)[1:], ({gate.port}, set()))
            self.assertFalse(gate.step(17_090, replace(good, contact_ok=False))[1])
            self.assertTrue(gate.fault)
            for t in (17_110, 17_120, 33_000):
                self.assertFalse(any(gate.step(t, replace(good, confirm=t >= 17_120))))

    def test_contact_deadline_includes_the_full_check(self):
        for source, start in product((False, True), (24_950, 24_951, 30_000)):
            gate, good = self.arm(source)
            gate.step(17_021, replace(good, contact_ok=False))
            gate.step(2020 + start, good)
            if start == 24_950:
                self.assertEqual(gate.step(27_020, good)[1], {gate.port})
            else:
                if start < 25_000:
                    gate.step(27_020, good)
                self.assertTrue(gate.fault)
                self.assertFalse(any(gate.step(33_000, replace(good, confirm=True))))

    def test_early_confirmation_cannot_arm_later(self):
        gate = model.Gates(port=5, source=False)
        idle = model.Inputs(code=5, complement=2, reference_ok=True, contact_ok=True, volts=3.3)
        gate.step(0, idle)
        arm = replace(idle, signal_arm=True)
        gate.step(1, arm)
        gate.step(15_002, arm)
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
        self.assertEqual(model.interlocks(), 14)

    def test_physical_cutoff_starts_on_the_fault_event(self):
        for veto, ack in product(("reference_ok", "contact_ok", "computer"), (70, 800, None)):
            with self.subTest(veto=veto, ack=ack):
                gate, good = self.arm(True)
                gate.step(17_030, good)
                run = replace(good, confirm=True)
                self.assertEqual(gate.step(17_080, run), ({1}, {1}, {1}))
                trip = replace(run, **{veto: False}, ack_ns=ack)
                self.assertEqual(gate.step(17_200, trip), ({1}, set(), set()))
                self.assertEqual(gate.supply.phase, "OPEN")
                self.assertTrue(gate.supply.power)
                self.assertEqual(gate.supply.lockouts, ("NO_ACK",) if ack is None else ())
                # Restore the input and acknowledgement. Neither can move the deadline.
                elapsed = {70: 4.6, 800: 4.9, None: 9.7}[ack] + (0.3 if veto == "computer" else 0)
                self.assertEqual(gate.step(17_200 + elapsed - 0.001, run), ({1}, set(), set()))
                self.assertFalse(any(gate.step(17_200 + elapsed, run)))
                self.assertFalse(gate.supply.power)
                self.assertEqual(gate.supply.phase, "ISOLATED")
                self.assertFalse(any(gate.step(17_210, run)))

    def test_repeated_arm_cannot_reuse_confirmation(self):
        for source, pulse in ((False, "signal_arm"), (True, "signal_arm"), (True, "power_arm")):
            with self.subTest(source=source, pulse=pulse):
                gate, good = self.arm(source)
                gate.step(17_021, good)
                run = replace(good, confirm=True)
                self.assertEqual(gate.step(17_071, run)[2], {gate.port})
                # Returning the pulse low leaves the edge latch set.
                low = replace(run, confirm=False, **{pulse: False})
                self.assertEqual(gate.step(17_072, low)[2], {gate.port})
                again = replace(low, **{pulse: True})
                for elapsed in (0, 1, 10, 15_000, 15_050, 15_051, 30_000):
                    power = {1} if source and elapsed < 10 else set()
                    self.assertEqual(gate.step(17_073 + elapsed, again), (power, set(), set()))
                    self.assertFalse(gate.drive)
                self.assertTrue(gate.fault)
                self.assertFalse(any(gate.step(50_000, run)))

    def verified_card(self, card):
        gate = model.Gates(port=7, card=card)
        idle = model.Inputs(code=7, complement=0)
        power = replace(idle, power_arm=True)
        live = replace(power, off_checked=False, volts=5, reference_ok=True)
        for t, x, phase in ((0, idle, "OFF"), (10, power, "CHECK"), (1010, power, "RAMP"),
                            (1020, live, "VERIFY"), (2020, live, "DRIVE")):
            expected = {7} if t >= 1010 else set()
            self.assertEqual(gate.step(t, x), (expected, set(), set()))
            self.assertEqual(gate.supply.phase, phase)
            self.assertFalse(gate.fault)
        return gate, live

    def test_card_cold_start_and_loss_of_mod_ok(self):
        for card in ("ps2", "usb-a"):
            gate, live = self.verified_card(card)
            good = replace(live, mod_ok=True)
            arm = replace(good, signal_arm=True, contact_ok=True)
            run = replace(arm, confirm=True)
            for t, x in ((3019, live), (3020, good), (53_019, good), (53_020, arm), (68_021, arm)):
                self.assertEqual(gate.step(t, x), ({7}, set(), set()))
                self.assertFalse(gate.fault)
            self.assertEqual(gate.step(68_071, arm), ({7}, {7}, set()))
            self.assertEqual(gate.step(68_081, run), ({7}, {7}, {7}))
            self.assertEqual(gate.step(68_090, replace(run, mod_ok=False, ack_ns=None)), ({7}, set(), set()))
            self.assertTrue(gate.fault)
            self.assertFalse(any(gate.step(68_100, run)))
            self.assertFalse(gate.supply.power)
            self.assertFalse(any(gate.step(120_000, run)))

    def test_card_timeout_loss_during_qualification_and_early_arm(self):
        for card, fault in product(("ps2", "usb-a"), ("timeout", "lost", "early")):
            gate, live = self.verified_card(card)
            good = replace(live, mod_ok=True)
            if fault == "timeout":
                t, bad = 3020, live
            else:
                gate.step(2030, good)
                t = 52_029
                bad = live if fault == "lost" else replace(good, signal_arm=True)
            self.assertEqual(gate.step(t, bad), ({7}, set(), set()))
            self.assertTrue(gate.fault)
            self.assertFalse(any(gate.step(t + 10, good)))
            self.assertFalse(any(gate.step(t + 60_000, replace(good, signal_arm=True))))

    def test_card_wait_never_masks_power_or_identity_faults(self):
        for when, fault in product((10, 1010, 1020, 2010, 2030),
                                   ("present", "identity_ok", "bias_ok", "valid", "reverse", "mod_ok")):
            if fault == "mod_ok" and when > 2020:
                continue  # first assertion in the permitted window
            with self.subTest(when=when, fault=fault):
                gate = model.Gates(port=7, card="ps2")
                for t in (0, 10, 1010, 1020, 2010, 2020, 2030, 2040):
                    x = model.Inputs(code=7, complement=0, power_arm=t >= 10, volts=5 if t >= 1020 else 0)
                    if t == when:
                        x = replace(x, **{fault: fault in ("reverse", "mod_ok")})
                    power, signals, drive = gate.step(t, x)
                    self.assertFalse(signals or drive)
                    if t >= when:
                        self.assertTrue(gate.fault)
                        if t >= when + 10 or when <= 1010:
                            self.assertFalse(power)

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
