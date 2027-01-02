"""End-to-end design regressions for the proposed isolated I/O board."""
from dataclasses import replace
from itertools import combinations, product
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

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
        top = joined_pin.contact(ports.VL_1V2[1], 50, 0.99, park=47_000 * 0.99)
        self.assertLess(joined_pin.steady_load(top) + 24e-6 + 45e-6, 100e-6)
        followed = joined_pin.contact(1.2078, 50, 1.01, pull=2222)
        self.assertAlmostEqual(followed["dc_low"] * 1e6, 492.1, delta=0.1)
        # An actual 1.650 V reference can read 1.684 V on both channels.
        followed = joined_pin.contact(1.650 * 0.99, 50, 1.01, pull=2222)
        self.assertAlmostEqual(joined_pin.steady_load(followed) * 1e6, 665.5, delta=0.1)
        self.assertEqual(joined_pin.steady_load({"dc_high": -30e-6, "dc_low": 110e-6}), 110e-6)

    def test_one_to_one_routing(self):
        self.assertTrue(model.routes_ok(model.WII, "Qwiic"))
        for cell in ("UIO2", "UIO3", "UIO4"):
            self.assertFalse(model.routes_ok(model.WII + (model.Route("UIO5", cell, "drain"),), "Qwiic"))
        for pad, mode in (("UI0", "out"), ("UO0", "in"), ("UI1", "drain"), ("UIO8", "out")):
            self.assertFalse(model.routes_ok([model.Route(pad, "UIO0", mode)], "Header"))
        data = model.Route("UIO4", "UIO0", "turn", direction="UO2")
        self.assertTrue(model.routes_ok([data], "Header"))
        self.assertFalse(model.routes_ok([replace(data, direction="")], "Header"))
        self.assertFalse(model.routes_ok([data, model.Route("UO2", "UO0", "out")], "Header"))
        can = [model.Route("UO0", "UO0", "out"), model.Route("UI0", "UI0", "in")]
        self.assertTrue(model.routes_ok(can, "M1", model.CAN))
        self.assertFalse(model.routes_ok(can, "M1"))
        self.assertFalse(model.routes_ok(can, "M1", (can[0], replace(can[1], mode="out"))))

    def test_m1_profile_locks_every_pad_to_its_function(self):
        for name in ("CAN", "MODBUS", "PS2", "IBM_AT", "IBM_XT", "GPIB"):
            profile = getattr(model, name)
            self.assertTrue(model.routes_ok(profile[::-1], "M1", profile), name)
            self.assertFalse(model.routes_ok(profile[:-1], "M1", profile), name)
            self.assertFalse(model.routes_ok(profile[:-1] + profile[:1], "M1", profile), name)
            # Exchange pads, destinations or returns between every two routes.
            for (i, a), (j, b) in combinations(enumerate(profile), 2):
                for field in ("pad", "cell", "feedback"):
                    swapped = list(profile)
                    swapped[i] = replace(a, **{field: getattr(b, field)})
                    swapped[j] = replace(b, **{field: getattr(a, field)})
                    self.assertEqual(model.routes_ok(swapped, "M1", profile), swapped == list(profile),
                                     (name, field, a, b))
            for i, route in enumerate(profile):
                for change in (dict(direction="UO7"), dict(pull=2200), dict(rail=3.3), dict(idle=1), dict(load_a=0)):
                    bad = profile[:i] + (replace(route, **change),) + profile[i+1:]
                    self.assertFalse(model.routes_ok(bad, "M1", profile), (name, change))

        # The reported exchanges. Requesting only DAV would assert EOI.
        swap = {"UIO0": "UIO1", "UIO1": "UIO0"}
        bus = [replace(r, pad=swap.get(r.pad, r.pad)) for r in model.GPIB]
        self.assertFalse(model.routes_ok(bus, "M1", model.GPIB))
        self.assertEqual({r.cell: r.command(True, {}, {"UIO0"}) for r in bus if r.mode == "sink"},
                         {"UIO0": None, "UIO1": 0})
        # The Modbus idle word is D high, DE low. Exchanged pads enable the driver.
        idle = {"UO0": 1, "UO1": 0}
        swap = {"UO0": "UO1", "UO1": "UO0"}
        pair = [replace(r, pad=swap.get(r.pad, r.pad)) for r in model.MODBUS]
        self.assertFalse(model.routes_ok(pair, "M1", model.MODBUS))
        for routes, levels in ((model.MODBUS, (1, 0)), (pair, (0, 1))):
            sent = {r.cell: r.command(True, idle) for r in routes}
            self.assertEqual((sent["UO0"], sent["UO1"]), levels)

    def test_m1_direction_is_fixed_even_when_the_profile_is_wrong(self):
        swapped = (model.Route("UO0", "UI0", "out"), model.Route("UI0", "UO0", "in"))
        self.assertFalse(model.routes_ok(swapped, "M1", model.CAN))
        self.assertFalse(model.routes_ok(swapped, "M1", swapped))
        for cell in model.PADS:
            for pad, mode in product(model.PADS, ("in", "out", "turn", "drain", "listen", "sink")):
                r = model.Route(pad, cell, mode, direction="UO7" if mode == "turn" else "", idle=1 if mode == "out" and pad.startswith("UIO") else None,
                                feedback="UI7" if mode in ("drain", "listen") else "")
                capable = {"UI": ("in",), "UO": ("out",)}.get(pad[:-1], ("in", "out", "turn", "drain", "listen", "sink"))
                fixed = {"UI": ("in",), "UO": ("out",)}.get(cell[:-1], ("in", "out", "turn", "drain", "listen", "sink"))
                good = mode in capable and mode in fixed and pad != r.direction
                self.assertEqual(model.routes_ok([r], "M1", [r]), good, r)

    def test_ibm_xt_reads_both_lines_and_never_sends(self):
        both = {"UIO0", "UIO7"}
        self.assertEqual([(r.pad, r.cell, r.feedback) for r in model.IBM_XT],
                         [("UIO0", "UIO2", "UI2"), ("UIO7", "UIO3", "UI3")])
        for low in ((), {"UIO0"}, {"UIO7"}, both):
            self.assertEqual([r.command(True, {}, low) for r in model.IBM_XT], [None, None])
        self.assertEqual([r.command(True, {}, both) for r in model.IBM_AT], [0, 0])
        # The remap and the send permission each need their own profile.
        maps = (model.PS2, model.IBM_AT, model.IBM_XT)
        for routes, profile in product(maps, maps):
            self.assertEqual(model.routes_ok(routes, "M1", profile), routes is profile)
        half = (model.IBM_XT[0], model.IBM_AT[1])
        self.assertFalse(model.routes_ok(half, "M1", model.IBM_XT))
        for bad in (replace(model.IBM_XT[0], feedback=""), replace(model.IBM_XT[0], cell="UO2")):
            self.assertFalse(model.routes_ok([bad], "M1", (bad,)))
        self.assertFalse(model.routes_ok([model.Route("UIO2", "UIO2", "listen")], "Header"))

    def test_contact_roles_apply_to_every_pad(self):
        gpio = ("in", "out", "turn", "drain")
        cases = {
            "Header": [(model.PADS[16:], gpio), (("UI0", "UI1"), ("in",)), (("UO0", "UO1"), ("out",))],
            "Pmod": [(model.PADS[16:], gpio)],
            "Qwiic": [(("UIO2", "UIO3"), ("drain",))],
            "Arm debug": [(("UIO1",), ("in",)), (("UIO0", "UIO2"), ("out",)), (("UIO3",), ("out", "drain"))],
            "Terminals": [(("UO0",), ("out",)), (("UIO0", "UIO1", "UIO3"), ("in", "drain"))],
        }
        for port, contacts in cases.items():
            for cells, allowed in contacts:
                for cell, pad, mode in product(cells, model.PADS, (*gpio, "sink")):
                    modes = ("out",) if pad.startswith("UO") else gpio if pad.startswith("UIO") else ("in",)
                    r = model.Route(pad, cell, mode, direction="UO7" if mode == "turn" else "", load_a=0,
                                    idle=1 if mode == "out" and pad.startswith("UIO") else None)
                    self.assertEqual(model.levels_ok([r], port, 3.3, {cell}), mode in modes and mode in allowed,
                                     (port, r))
                    if r.idle:
                        self.assertFalse(model.routes_ok([replace(r, idle=None)], port))

    def test_arm_jtag_remap_and_swd_use_different_data_paths(self):
        jtag = [model.Route("UIO0", "UIO3", "out", idle=1, load_a=0),  # TMS
                model.Route("UIO1", "UIO0", "out", idle=0, load_a=0),  # TDI
                model.Route("UIO2", "UIO1", "in"),                     # TDO
                model.Route("UIO3", "UIO2", "out", idle=0, load_a=0)]  # TCK
        self.assertTrue(model.levels_ok(jtag, "Arm debug", 3.3))
        self.assertFalse(model.routes_ok([replace(r, cell=r.pad) for r in jtag], "Arm debug"))
        swd = [model.Route("UIO2", "UIO2", "out", idle=0, load_a=0), model.Route("UIO3", "UIO3", "drain", pull=2200)]
        self.assertTrue(model.levels_ok(swd, "Arm debug", 3.3))

    def test_sdi12_reserves_enable_and_releases_the_send(self):
        tx = replace(model.SDI12, load_a=0)
        self.assertTrue(model.levels_ok([tx], "Terminals", 3.3))
        self.assertFalse(model.levels_ok([replace(tx, load_a=0.030)], "Terminals", 3.3))
        for bad in (replace(tx, mode="turn"), replace(tx, direction="UI1"), replace(tx, direction="UO0"),
                    replace(tx, mode="drain", pad="UIO1", cell="UIO0")):
            self.assertFalse(model.routes_ok([bad], "Terminals"))
        self.assertFalse(model.routes_ok([tx, model.Route("UO1", "UO1", "out")], "Header"))
        # UO1:0 at reset, break, mark, start, stop and final release in sdi12.
        words = (0, 3, 2, 3, 2, 0)
        states = [dict(UO0=w & 1, UO1=w >> 1) for w in words]
        self.assertEqual([tx.command(True, x) for x in states], [None, 1, 0, 1, 0, None])
        self.assertIsNone(tx.command(False, states[1]))
        self.assertEqual(replace(tx, direction="").command(True, states[-1]), 0)

    def test_gpib_talker_uses_send_only_detectors(self):
        bus = [model.Route(f"UO{i}", f"UO{i}", "out") for i in range(8)]
        bus.extend(model.Route(p, p, "in") for p in ("UI0", "UI1"))
        dav, eoi = (model.Route(p, p, "sink") for p in ("UIO0", "UIO1"))
        self.assertTrue(model.routes_ok(bus + [dav, eoi], "M1", model.GPIB))
        self.assertFalse(model.routes_ok(bus + [dav], "M1", model.GPIB))
        for bad in (replace(dav, mode="out", idle=1), replace(dav, mode="drain", feedback="UI2"),
                    replace(dav, feedback="UI2"), replace(dav, idle=1), replace(dav, pad="UO0")):
            self.assertFalse(model.routes_ok(bus + [bad, eoi], "M1", model.GPIB))
        # A raw logic low alone is insufficient. Use the local low detector.
        raw = {"UIO0": 0, "UIO1": 0}
        for low, expected in (((), (None, None)), (("UIO0",), (0, None)), (("UIO1",), (None, 0)), (raw, (0, 0))):
            self.assertEqual(tuple(r.command(True, raw, low) for r in (dav, eoi)), expected)
            self.assertIsNone(dav.command(False, raw, low))

    def test_ps2_pairs_follow_the_pad_and_reserve_both_positions(self):
        clock = model.Route("UIO2", "UIO2", "drain", feedback="UI2")
        data = model.Route("UIO3", "UIO3", "drain", feedback="UI3")
        self.assertEqual((clock, data), model.PS2)
        for clk, dat in (model.PS2, model.IBM_AT):
            locked = (clk, dat)
            self.assertTrue(model.routes_ok([clk, dat], "M1", locked))
            for bad in ("", "UI3", "UIO2", "UI8"):
                self.assertFalse(model.routes_ok([replace(clk, feedback=bad), dat], "M1", locked))
            sink = replace(clk, mode="sink", feedback="")
            self.assertFalse(model.routes_ok([sink, dat], "M1", locked))
            other = model.Route("UI1", "UI2", "in")
            # A conflicting profile cannot authorize the same conflicting table.
            for routes in ((other, clk, dat), (clk, other, dat)):
                self.assertFalse(model.routes_ok(routes, "M1", routes))
        for bad in ((replace(clock, feedback=""),), (clock, replace(data, feedback="UI2"))):
            self.assertFalse(model.routes_ok(bad, "M1", bad))
        self.assertFalse(model.routes_ok([clock], "Header"))

    def test_user_choice_requires_live_reference(self):
        route = model.Route("UO0", "UO0", "out", rail=3.3, load_a=0)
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
                                        (0, 2200, False), (0, 4700, False), (17e-6, 47000, True),
                                        (19e-6, 47000, False)):
                signal = replace(route, pull=pull, load_a=load)
                self.assertEqual(model.levels_ok([signal], "Header", 1.232, {route.cell}), allowed)

    def test_entire_sense_interval_must_fit_the_port_window(self):
        for routes, port, lo, hi in ((model.WII, "Qwiic", 3.041, 3.556),
                                     ([model.Route("UI0", "UI0", "in")], "Header", 1.232, 5.0485)):
            self.assertTrue(model.levels_ok(routes, port, (lo, hi)))
            for window in ((lo - 0.0001, hi), (lo, hi + 0.0001)):
                self.assertFalse(model.levels_ok(routes, port, window, {"UI0", "UIO2", "UIO3"}))
        low, high = model.reference_bounds(1.684, 1.684)
        self.assertLess(low, 1.650)
        self.assertGreater(high, 1.718)
        self.assertEqual(model.supply_range(0, 1.684, 1.684), (low * 0.99, high))
        self.assertEqual(model.supply_range(1.2, 1.684, 1.684), (1.2 * 0.99 * 0.99, 1.212))

    def test_low_supply_limit_covers_the_whole_followed_range(self):
        def allowed(reference, rail=0, **kwargs):
            outputs = (model.Route("UO0", "UO0", "out", rail=rail, **kwargs),
                       model.Route("UIO0", "UIO0", "turn", direction="UO2", rail=rail, **kwargs))
            results = {model.levels_ok([r], "Header", reference, {r.cell}) for r in outputs}
            self.assertEqual(len(results), 1)
            return results.pop()

        # The reported bypass, then an unknown load just above 1.212 V.
        self.assertFalse(allowed(1.22, pull=2200, load_a=0))
        self.assertFalse(allowed(1.22))
        # The sense error includes 26 mV even when both readings agree.
        for reference, known, strong_pull in ((1.2, False, False), (1.232, True, False), (1.2675, True, False),
                                              (1.2676, False, False), (1.5, False, False), (1.684, False, False),
                                              (1.701, False, False), (1.702, False, False),
                                              (1.703, True, False), (1.7089, True, False), (1.709, True, True)):
            with self.subTest(reference=reference):
                self.assertEqual(allowed(reference, load_a=45e-6), known)
                self.assertFalse(allowed(reference))
                self.assertEqual(allowed(reference, pull=2200, load_a=0), strong_pull)
        # The pull draws from the top of the range, not from nominal 1.2 V.
        for reference, load, result in ((1.232, 17.8e-6, True), (1.232, 18e-6, False),
                                        (1.2675, 17.8e-6, False), (1.2675, 17e-6, True)):
            self.assertEqual(allowed(reference, pull=47000, load_a=load), result)
        # A locked window must fit one range from end to end.
        for window, result in (((1.232, 1.2675), True), ((1.232, 1.268), False), ((1.25, 1.8), False),
                               ((1.7, 1.9), False), ((1.701, 1.9), False), ((1.702, 1.9), True), ((1.9, 1.7), False),
                               ((1.7, float("nan")), False)):
            self.assertEqual(allowed(window, load_a=0), result)
        self.assertFalse(allowed((1.7, 1.9), rail=1.2))
        self.assertTrue(allowed((1.7, 1.9), rail=1.2, load_a=45e-6))
        # A receiver or an open drain never loads the shifter output.
        for route in (model.Route("UI0", "UI0", "in"), model.Route("UIO0", "UIO0", "drain", pull=2200)):
            self.assertTrue(model.levels_ok([route], "Header", 1.684))

    def test_override_compares_both_error_bounds(self):
        proposal = (HERE.parent / "docs/front-end.md").read_text()
        for rail, threshold in ((1.2, 1.245), (1.8, 1.854), (2.5, 2.564), (3.3, 3.376), (5, 5.102)):
            route = model.Route("UO0", "UO0", "out", rail=rail, load_a=0)
            upper = rail * 1.01
            self.assertIn(f"| {rail:g} V | {upper:.3f} V | {threshold:.3f} V", proposal)
            self.assertLess(model.reference_bounds(threshold - 0.001, threshold)[0], upper)
            self.assertGreaterEqual(model.reference_bounds(threshold, threshold)[0], upper)
            self.assertEqual(model.levels_ok([route], "Header", threshold), rail != 5)
            warning = min(threshold - 0.001, 5.0485)
            self.assertFalse(model.levels_ok([route], "Header", warning))
            self.assertTrue(model.levels_ok([route], "Header", warning, {"UO0"}))
        route = model.Route("UO0", "UO0", "out", rail=1.8, load_a=0)
        for reference in (1.837, (1.837, 1.90)):
            self.assertFalse(model.levels_ok([route], "Header", reference))
            self.assertTrue(model.levels_ok([route], "Header", reference, {"UO0"}))

    def test_consent_cannot_override_output_current(self):
        # Whole µA left at the top of each board rail after internal loads,
        # without a pull and with the strongest pull. The 5 V feed caps at 26 mA.
        limits = ((1.8, 7933, 7098), (2.5, 11916, 10757), (3.3, 23897, 22367), (5, 25856, 23537))
        for route in (model.Route("UO0", "UO0", "out"), model.Route("UIO0", "UIO0", "turn", direction="UO2")):
            consent = {route.cell}
            for rail, plain, pulled in limits:
                for pull, limit in ((0, plain), (2200, pulled)):
                    r = replace(route, rail=rail, pull=pull, load_a=limit / 1e6)
                    self.assertFalse(model.levels_ok([r], "Header", 1.837))
                    self.assertTrue(model.levels_ok([r], "Header", 1.837, consent))
                    for load in (None, -1e-9, float("nan"), float("inf"), (limit + 1) / 1e6):
                        bad = replace(r, load_a=load)
                        self.assertFalse(model.levels_ok([bad], "Header", 1.837, consent), bad)
                        self.assertFalse(model.levels_ok([bad], "Header", 5.0), bad)
            overloaded = replace(route, rail=1.8, load_a=0.0081)
            self.assertFalse(model.levels_ok([overloaded], "Header", 1.837, consent))
            self.assertFalse(model.levels_ok([overloaded], "Header", 3.3))

    def test_followed_output_uses_lowest_rating_and_highest_load(self):
        route = model.Route("UO0", "UO0", "out")
        for low, high, ma in ((2.4438, 2.4439, 9), (3.1911, 3.1912, 13), (4.8238, 4.8239, 25)):
            r = replace(route, load_a=ma / 1000)
            self.assertTrue(model.levels_ok([r], "Header", high))
            self.assertFalse(model.levels_ok([r], "Header", (low, high), {"UO0"}))
        for ma, allowed in ((5.5, True), (5.52, False)):
            r = replace(route, pull=2200, load_a=ma / 1000)
            self.assertTrue(model.levels_ok([r], "Header", 1.8))
            self.assertEqual(model.levels_ok([r], "Header", (1.8, 5.0485)), allowed)

    def selector_dc(self, source, load, selector=ports.SELECTOR):
        """VL and contact voltage for a high output with worst-case internal loads."""
        m = spice.run(f"""selector drop
Vsource source 0 {source}
Rselector source vl {selector}
Rout vl out 1
Rpark out 0 {47_000 * 0.99}
Rseries out cell 229
Rdivider cell 0 {522_000 * 0.99}
Ileak cell 0 20u
Rb cell middle 15
Rbleed middle 0 990k
Ra middle contact 15
{load}
.tran 1n 100n
.control
run
meas tran vl find v(vl) at=50n
meas tran contact find v(contact) at=50n
quit
.endc
.end
""")
        return m["vl"], m["contact"]

    def test_selector_drop_sets_the_shifter_rating(self):
        route = model.Route("UO0", "UO0", "out")
        # The reported grant, even with no drop upstream of the selector.
        # The contact still passes 70% of the reference.
        reference = model.reference_bounds(1.701, 1.701)[0]
        vl, contact = self.selector_dc(reference, "Rload contact 0 640")
        self.assertAlmostEqual(vl, 1.64969, delta=0.00002)
        self.assertLess(vl, ports.VL_FULL)
        self.assertGreater(contact, 0.7 * reference)
        for load in (0, 0.0019, 0.0021):
            self.assertFalse(model.levels_ok([replace(route, load_a=load)], "Header", 1.701, {"UO0"}))

        proposal = (HERE.parent / "docs/front-end.md").read_text()
        # Lowest followed reading at each VL limit, to 0.1 mV.
        for minimum, load, reading in ((1.65, 0, 1.7016), (1.65, 0.0021, 1.7208), (1.65, 0.0079, 1.7738),
                                       (2.3, 0.009, 2.4439), (3, 0.013, 3.1912), (4.5, 0.025, 4.8239)):
            with self.subTest(minimum=minimum, load=load):
                r = replace(route, load_a=load)
                self.assertTrue(model.levels_ok([r], "Header", reading))
                self.assertFalse(model.levels_ok([r], "Header", reading - 0.0001, {"UO0"}))
                self.assertIn(f"| {minimum:g} V | {load * 1000:g} mA | {reading:.4f} V |", proposal)
                bottom, top = model.supply_range(0, reading, reading)
                bound = bottom - ports.SELECTOR * ports.output_current(top, 0, load)
                vl, _ = self.selector_dc(bottom, f"Iload contact 0 {load}")
                self.assertGreaterEqual(bound, minimum)
                self.assertGreaterEqual(vl, bound - 1e-6)
                self.assertLess(vl - bound, 0.001)
        # Board rails keep their rating with the selector at the full allowed load.
        for rail, limit, minimum in ((1.8, 7933, 1.65), (2.5, 11916, 2.3), (3.3, 23897, 3), (5, 25856, 4.5)):
            with self.subTest(rail=rail):
                bottom, top = model.supply_range(rail, 1.837, 1.837)
                vl, _ = self.selector_dc(bottom, f"Iload contact 0 {limit}u")
                self.assertGreaterEqual(vl, minimum)
                self.assertGreaterEqual(vl, bottom - ports.SELECTOR * ports.output_current(top, 0, limit / 1e6) - 1e-6)
                # A larger drop must lower the ceiling instead of keeping the rating.
                self.assertTrue(ports.output_load_ok(bottom, top, 0, limit / 1e6))
                with patch.object(ports, "SELECTOR", 1.01 * (bottom - minimum) / (limit / 1e6)):
                    self.assertFalse(ports.output_load_ok(bottom, top, 0, limit / 1e6))

    def test_spi_pads_need_a_hold_through_handoff(self):
        for mode in range(4):
            polarity = mode >> 1
            spi = [model.Route("UIO0", "UIO0", "out", idle=1), model.Route("UIO1", "UIO1", "out", idle=0),
                   model.Route("UIO2", "UIO2", "in"), model.Route("UIO3", "UIO3", "out", idle=polarity)]
            self.assertTrue(model.routes_ok(spi, "Pmod"))
            for i, idle in ((0, None), (1, None), (2, 1), (3, None), (3, 2)):
                self.assertFalse(model.routes_ok(spi[:i] + [replace(spi[i], idle=idle)] + spi[i+1:], "Pmod"))
            traces = list(model.spi_start(mode, select=1, clock=polarity))
            self.assertEqual(len(traces), 8)
            self.assertEqual({state for trace in traces for state in trace}, {(1, polarity)})
            self.assertFalse(model.quiet_start(mode))
            self.assertFalse(model.quiet_start(mode, select=1, clock=1 - polarity))
            self.assertFalse(model.quiet_start(mode, select=0, clock=polarity))
        # The reported mode 2 failure: both low, then the clock rises before CS.
        self.assertIn([(0, 0), (0, 1), (1, 1)], list(model.spi_start(2)))
        self.assertFalse(model.routes_ok([model.Route("UO0", "UO0", "out", idle=1)], "Header"))

    def test_header_tx_needs_a_qualified_pull_and_restarts_in_mark(self):
        tx = replace(model.HEADER_TX, load_a=0)
        self.assertTrue(model.levels_ok([tx], "Header", 1.8))
        self.assertFalse(model.levels_ok([tx], "Header", 1.232))
        self.assertFalse(model.levels_ok([tx], "Terminals", 3.3))
        self.assertFalse(model.routes_ok([tx, model.Route("UI1", "UI1", "in")], "Header"))
        for change in (dict(pull=0), dict(cell="UO1"), dict(pad="UO1")):
            self.assertFalse(model.routes_ok([replace(tx, **change)], "Header"))
        self.assertIn("RX only", next(ports.timing_rows()))

        latch = model.HeaderTx()
        for disabled_level in (0, 1):
            self.assertIsNone(latch.step(False, disabled_level))
            self.assertEqual([latch.step(True, b) for b in (0, 0, 1, 0, 1, 0)], [1, 1, 1, 0, 1, 0])

    def test_header_tx_first_frame_across_clock_start_delays(self):
        def receive(edges, bit_ns):
            # Initially high. Trigger on the first falling edge and sample 8N1
            # at each bit centre, including the start and stop bits.
            start = next(t for t, level in edges if level == 0)
            samples = [next(level for t, level in reversed(edges) if t <= start + (i + 0.5) * bit_ns)
                       for i in range(10)]
            self.assertEqual((samples[0], samples[-1]), (0, 1))
            return start, sum(b << i for i, b in enumerate(samples[1:9]))

        for image, first, bit_ns in (("uart_tx", 10_500, 2000), ("uart_tx_115200", 17_510, 8680),
                                     ("uart_tx_9600", 208_430, 104_160)):
            for pause in (0, 1, bit_ns // 2, 4000, 2 * bit_ns, 250_000):
                trace = list(model.uart_start(image, pause))
                self.assertEqual(receive([(t, tx) for t, _, tx in trace], bit_ns), (pause + first, 0x5A))
        direct = [(t, raw) for t, raw, _ in model.uart_start("uart_tx", 4000)]
        self.assertEqual(direct[:3], [(0, 0), (4100, 1), (14500, 0)])
        self.assertEqual(receive(direct, 2000), (0, 0x3E))

    def test_confirmation_needs_idle_levels_and_a_fresh_edge(self):
        for port in (3, 5):  # Pmod and Header
            gate, good = self.arm(False, port)
            bad = replace(good, idle_ok=False)
            gate.step(65_001, bad)
            self.assertEqual(gate.step(65_051, bad)[1:], ({port}, set()))
            held = replace(good, confirm=True)
            # First good idle and confirmation coincide. A later glitch restarts
            # the timer, even if the pads had already qualified.
            for t, state in ((65_052, held), (65_053, good), (65_055, held), (65_102, good),
                             (65_103, bad), (65_104, good), (65_153, held), (65_154, good),
                             (65_154, held), (65_155, held), (65_156, good)):
                self.assertEqual(gate.step(t, state), (set(), {port}, set()), (port, t))
            self.assertEqual(gate.step(65_157, held)[2], {port})

    def test_self_powered_reference_must_qualify_before_signal_arm(self):
        gate = model.Gates(1, source=False)
        gate.step(0, model.Inputs())
        arm = model.Inputs(volts=3.3, reference_ok=True, contact_ok=True, signal_arm=True)
        for t in (1, 15_002, 15_052, 50_001, 65_052):
            self.assertFalse(any(gate.step(t, arm)))
        self.assertTrue(gate.fault)

        for port in range(1, 6):
            idle = model.Inputs(code=port, complement=port ^ 7, reference_ok=True, volts=3.3)
            vetoes = (dict(valid=False), dict(reference_ok=False), dict(volts=0),
                      dict(volts=3.040 if port == 1 else 1.231))
            for veto, elapsed in product(vetoes, (49_999, 50_000)):
                gate = model.Gates(port, source=False)
                gate.step(0, idle)
                gate.step(49_999, replace(idle, **veto))
                gate.step(50_000, idle)
                self.assertFalse(any(gate.step(50_000 + elapsed, replace(idle, signal_arm=True))))
                self.assertEqual(gate.armed, elapsed == 50_000, (port, veto, elapsed))
                self.assertEqual(gate.fault, not gate.armed)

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

    def arm(self, source, port=5):
        """Signal arm after power verification or a 50 ms external reference check."""
        port = 1 if source else port
        gate = model.Gates(port, source)
        idle = model.Inputs(code=port, complement=port ^ 7)
        live = replace(idle, power_arm=source, volts=3.3, reference_ok=True, off_checked=not source)
        if source:
            gate.step(0, idle)
            power = replace(idle, power_arm=True)
            gate.step(10, power)
            gate.step(1010, power)
            gate.step(1020, live)
        else:
            gate.step(0, live)
        arm = replace(live, signal_arm=True)
        gate.step(2020 if source else 50_000, arm)
        self.assertTrue(gate.armed)
        return gate, replace(arm, contact_ok=True, banks=("on", "on"), off_checked=False)

    def test_builtin_banks_must_follow_join_even_between_observations(self):
        for source, observe, late, banks in product((True, False), (True, False), (True, False),
                                                    (("off", "on"), ("on", "off"), ("off", "off"))):
            with self.subTest(source=source, observe=observe, late=late, banks=banks):
                gate, good = self.arm(source)
                join = gate.armed_at + 15_000
                waiting = replace(good, banks=banks, ack_ns=None)
                gate.step(join + 1, waiting)
                self.assertFalse(gate.fault)
                if observe:
                    gate.step(join + 2, waiting)
                    self.assertTrue(gate.fault)
                # No sample at expiry is needed. Even restoration of the
                # acknowledgement cannot defer isolation or recover the grant.
                restored = good if late else waiting
                for offset in (101, 151, 201, 202):
                    self.assertFalse(any(gate.step(join + offset, replace(restored, confirm=offset == 202))))
                    self.assertTrue(gate.fault)
                if source:
                    self.assertEqual(gate.supply.isolate_at, 17_031.7)
                    self.assertEqual(gate.supply.lockouts, ("NO_ACK",))

    def test_builtin_bank_deadline_and_voltage_retries_are_independent(self):
        for source in (True, False):
            gate, good = self.arm(source)
            join = gate.armed_at + 15_000
            gate.step(join + 1, replace(good, banks=("off", "on")))
            gate.step(join + 2, good)
            self.assertEqual(gate.contact_since, join + 2)
            gate.step(join + 51, replace(good, contact_ok=False))
            self.assertFalse(gate.fault)
            gate.step(join + 101, good)
            self.assertEqual(gate.step(join + 151, good)[1:], ({gate.port}, set()))
            self.assertEqual(gate.step(join + 202, replace(good, confirm=True))[2], {gate.port})

    def test_builtin_bank_early_invalid_or_lost_is_a_latched_fault(self):
        for offset, banks in ((-1, ("on", "off")), (1, ("on", "bad")), (1, ("on",)), (1.5, ("off", "off")),
                              (3, ("off", "on")), (51, ("on", "off")), (60, ("off", "off")), (110, ("off", "on"))):
            gate, good = self.arm(True)
            if offset > 1:
                gate.step(17_021, good)
            if offset > 102:
                self.assertEqual(gate.step(17_122, replace(good, confirm=True))[2], {1})
            trip = 17_020 + offset
            self.assertEqual(gate.step(trip, replace(good, banks=banks, ack_ns=None)), ({1}, set(), set()))
            self.assertTrue(gate.fault)
            self.assertEqual(gate.supply.isolate_at, trip + 9.7)
            self.assertFalse(any(gate.step(trip + 10, replace(good, confirm=True))))

    def test_contact_needs_continuous_good_time_after_settling(self):
        for source in (False, True):
            gate, good = self.arm(source)
            start = gate.armed_at
            gate.step(start + 1, replace(good, banks=("off", "off")))
            for t in (15_000, 15_001, 15_050):
                self.assertFalse(gate.step(start + t, good)[1])
            self.assertFalse(gate.step(start + 15_051, replace(good, contact_ok=False))[1])
            for t in (15_052, 15_101):
                self.assertFalse(gate.step(start + t, good)[1])
            self.assertEqual(gate.step(start + 15_102, good)[1:], ({gate.port}, set()))

    def test_contact_loss_with_only_pulls_cannot_reconnect(self):
        for source in (False, True):
            gate, good = self.arm(source)
            start = gate.armed_at
            gate.step(start + 15_001, good)
            self.assertEqual(gate.step(start + 15_060, good)[1:], ({gate.port}, set()))
            self.assertFalse(gate.step(start + 15_070, replace(good, contact_ok=False))[1])
            self.assertTrue(gate.fault)
            for t in (15_090, 15_100, 31_000):
                self.assertFalse(any(gate.step(start + t, replace(good, confirm=t >= 15_100))))

    def test_contact_latches_between_samples(self):
        for source, observe in product((False, True), repeat=2):
            gate, good = self.arm(source)
            start = gate.armed_at + 15_001
            for t in range(start, start + 159, 3):
                if t == start + 51 and observe:
                    self.assertEqual(gate.step(t - 1, good)[1], {gate.port})
                gate.step(t, replace(good, contact_ok=t != start + 51))
            self.assertTrue(gate.fault, (source, observe))
            self.assertFalse(any(gate.step(start + 159, replace(good, confirm=True))))

    def test_unobserved_settle_contact_and_idle_checks(self):
        for source, observe in product((False, True), repeat=2):
            gate, good = self.arm(source)
            start = gate.armed_at
            gate.step(start + 15_000, good)
            if observe:
                for offset in (15_001, 15_051, 15_101):
                    gate.step(start + offset, good)
            self.assertEqual(gate.step(start + 15_102, replace(good, confirm=True))[2], {gate.port})
            self.assertEqual(gate.connected_at, start + 15_051)
            self.assertEqual(gate.confirm_after, start + 15_101)

    def test_deadlines_start_shutdown_without_observation_or_ack(self):
        for failure, observe in product(("ps2", "usb-a", "contact", "rise"), (False, True)):
            with self.subTest(failure=failure, observe=observe):
                if failure == "contact":
                    gate, x = self.arm(True)
                    x = replace(x, contact_ok=False, ack_ns=None)
                    gate.step(17_021, x)
                    deadline = 27_020
                else:
                    card = failure if failure != "rise" else None
                    port = 7 if card else 1
                    gate = model.Gates(port, card=card)
                    x = model.Inputs(code=port, complement=port ^ 7, ack_ns=None)
                    gate.step(0, x)
                    x = replace(x, power_arm=True)
                    gate.step(10, x)
                    if observe:
                        gate.step(1010, x)
                    if card:
                        x = replace(x, volts=5, reference_ok=True, off_checked=False)
                        gate.step(1020, x)
                        if observe:
                            gate.step(2020, x)
                    deadline = 3020 if card else 41_010
                powered = ({gate.port}, set(), set())
                self.assertEqual(gate.step(deadline - 1, x), powered)
                if observe:
                    gate.step(deadline, x)
                # Restored feedback at the next observation cannot change the
                # missing acknowledgement at expiry or move the cut-off.
                self.assertEqual(gate.step(deadline + 9, replace(x, ack_ns=70)), powered)
                self.assertEqual(gate.supply.since, deadline)
                self.assertEqual(gate.supply.isolate_at, deadline + 9.7)
                self.assertEqual(gate.supply.lockouts, ("NO_ACK",))
                self.assertFalse(any(gate.step(deadline + 10, x)))
                self.assertEqual(gate.supply.phase, "ISOLATED")
                # Skip past bleed and the local discharge deadline as well.
                gate.step(deadline + 11, replace(x, local=1))
                self.assertFalse(any(gate.step(deadline + 1100, x)))
                self.assertEqual(gate.supply.phase, "OFF")
                self.assertIn("DISCHARGE", gate.supply.lockouts)

    def test_contact_deadline_includes_the_full_check(self):
        for source, start in product((False, True), (24_950, 24_951, 30_000)):
            gate, good = self.arm(source)
            arm = gate.armed_at
            gate.step(arm + 15_001, replace(good, contact_ok=False))
            gate.step(arm + start, good)
            if start == 24_950:
                self.assertEqual(gate.step(arm + 25_000, good)[1], {gate.port})
            else:
                if start < 25_000:
                    gate.step(arm + 25_000, good)
                self.assertTrue(gate.fault)
                self.assertFalse(any(gate.step(arm + 31_000, replace(good, confirm=True))))

    def test_early_confirmation_cannot_arm_later(self):
        gate, arm = self.arm(False)
        gate.step(65_001, arm)
        held = replace(arm, confirm=True)
        self.assertFalse(any(gate.step(65_050, held)))
        for t in (65_051, 65_101, 65_102):
            self.assertEqual(gate.step(t, held), (set(), {5}, set()))
        # An edge on the qualifying event itself is also too early.
        other, good = self.arm(False)
        other.step(65_001, good)
        other.step(65_051, good)
        for t in (65_101, 65_102, 80_000):
            self.assertEqual(other.step(t, replace(good, confirm=True))[1:], ({5}, set()))
        gate.step(65_103, arm)
        self.assertEqual(gate.step(65_104, held), (set(), {5}, {5}))
        self.assertFalse(any(gate.step(65_105, replace(held, volts=0))))
        self.assertFalse(any(gate.step(65_106, held)))
        with self.assertRaises(ValueError):
            model.Gates(port=5, source=True)

    def test_missing_feedback_does_not_delay_independent_release(self):
        self.assertEqual(model.release(True, True, None, 1), (660, 5900, 9900))
        self.assertEqual(model.release(False, False, 70, 0), (280, 500, 4500))
        self.assertEqual(model.interlocks(), 16)

    def test_physical_cutoff_starts_on_the_fault_event(self):
        for veto, ack in product(("reference_ok", "contact_ok", "computer"), (70, 800, None)):
            with self.subTest(veto=veto, ack=ack):
                gate, good = self.arm(True)
                gate.step(17_021, good)
                run = replace(good, confirm=True)
                self.assertEqual(gate.step(17_080, good), ({1}, {1}, set()))
                self.assertEqual(gate.step(17_130, good), ({1}, {1}, set()))
                self.assertEqual(gate.step(17_131, run), ({1}, {1}, {1}))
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
                start = gate.armed_at
                gate.step(start + 15_001, good)
                run = replace(good, confirm=True)
                self.assertEqual(gate.step(start + 15_051, good)[2], set())
                self.assertEqual(gate.step(start + 15_101, good)[2], set())
                self.assertEqual(gate.step(start + 15_102, run)[2], {gate.port})
                # Returning the pulse low leaves the edge latch set.
                low = replace(run, confirm=False, **{pulse: False})
                self.assertEqual(gate.step(start + 15_103, low)[2], {gate.port})
                again = replace(low, **{pulse: True})
                for elapsed in (0, 1, 10, 15_000, 15_050, 15_051, 30_000):
                    power = {1} if source and elapsed < 10 else set()
                    self.assertEqual(gate.step(start + 15_104 + elapsed, again), (power, set(), set()))
                    self.assertFalse(gate.drive)
                self.assertTrue(gate.fault)
                self.assertFalse(any(gate.step(start + 50_000, run)))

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
            on = replace(arm, socks=("on", "on"))
            run = replace(on, confirm=True)
            for t, x in ((3019, live), (3020, good), (53_019, good), (53_020, arm), (68_021, arm)):
                self.assertEqual(gate.step(t, x), ({7}, set(), set()))
                self.assertFalse(gate.fault)
            for t, x in ((68_071, arm), (68_072, on), (68_122, on)):
                self.assertEqual(gate.step(t, x), ({7}, {7}, set()))
            self.assertEqual(gate.step(68_123, run), ({7}, {7}, {7}))
            self.assertEqual(gate.step(68_130, replace(run, mod_ok=False, ack_ns=None)), ({7}, set(), set()))
            self.assertTrue(gate.fault)
            self.assertFalse(any(gate.step(68_140, run)))
            self.assertFalse(gate.supply.power)
            self.assertFalse(any(gate.step(120_000, run)))

    def connected_card(self, card):
        """Contacts pass at 67,081 µs, which first requests both socket banks."""
        gate, live = self.verified_card(card)
        good = replace(live, mod_ok=True)
        arm = replace(good, signal_arm=True, contact_ok=True)
        for t, x in ((2030, good), (52_030, arm), (67_031, arm)):
            self.assertEqual(gate.step(t, x), ({7}, set(), set()))
        self.assertEqual(gate.step(67_081, arm), ({7}, {7}, set()))
        return gate, arm

    def test_card_confirmation_waits_for_both_socket_banks(self):
        """Walk the whole cold start in 1 µs steps, as in the reported trace."""
        for card in ("ps2", "usb-a"):
            gate = model.Gates(port=7, card=card)
            for t in range(68_200):
                x = model.Inputs(code=7, complement=0, power_arm=t == 10, off_checked=t <= 1010,
                                 volts=5 if t >= 1011 else 0, reference_ok=t >= 1011, mod_ok=t >= 2030,
                                 signal_arm=t >= 52_030, contact_ok=True, confirm=t == 67_081)
                power, signals, drive = gate.step(t, x)
                self.assertFalse(drive, t)
                # Nothing ever reported either bank on, so the request times out.
                self.assertEqual(signals, {7} if 67_081 <= t < 68_081 else set())
            self.assertTrue(gate.fault)
            self.assertFalse(power)

    def test_socket_settling_rejects_early_confirmation(self):
        gate, arm = self.connected_card("ps2")
        on = replace(arm, socks=("on", "on"))
        # One bank may lead the other. Neither alone starts the settling time.
        gate.step(67_082, replace(arm, socks=("on", "off")))
        gate.step(67_200, replace(arm, socks=("on", "off"), confirm=True))
        gate.step(67_210, on)
        for t, confirm in ((67_220, True), (67_259, False), (67_260, True), (67_300, True)):
            self.assertEqual(gate.step(t, replace(on, confirm=confirm)), ({7}, {7}, set()), t)
        gate.step(67_301, on)
        self.assertEqual(gate.step(67_302, replace(on, confirm=True)), ({7}, {7}, {7}))

    def test_socket_bank_deadline(self):
        for card, since, sample in product(("ps2", "usb-a"), (68_031, 68_032), (68_081, 68_082, 68_092)):
            with self.subTest(card=card, since=since, sample=sample):
                gate, arm = self.connected_card(card)
                on = replace(arm, socks=("on", "on"), ack_ns=None)
                run = replace(on, confirm=True)
                for t in range(since, 68_081, 10):
                    self.assertEqual(gate.step(t, on), ({7}, {7}, set()))
                result = gate.step(sample, on)
                if since == 68_031:  # both on for exactly 50 µs at expiry
                    self.assertEqual(result, ({7}, {7}, set()))
                    self.assertEqual(gate.step(sample + 10, run), ({7}, {7}, {7}))
                    continue
                # Expiry is a hardware event even when the next observation is
                # after 68,081 µs. Missing acknowledgement cannot defer shutdown.
                self.assertTrue(gate.fault)
                self.assertEqual(gate.supply.isolate_at, 68_090.7)
                self.assertEqual(gate.supply.lockouts, ("NO_ACK",))
                self.assertEqual(result, ({7} if sample < 68_090.7 else set(), set(), set()))
                if sample < 68_090.7:
                    self.assertEqual(gate.step(68_090.699, on), ({7}, set(), set()))
                    self.assertFalse(any(gate.step(68_090.7, on)))
                self.assertFalse(any(gate.step(68_092, run)))
                self.assertFalse(any(gate.step(120_000, run)))

    def test_missing_mixed_and_lost_socket_feedback_through_shutdown(self):
        states = [pair for pair in product(("on", "off", "bad"), repeat=2) if pair != ("on", "on")]
        states.extend([(), ("on",), ("off",), ("on", "on", "on")])
        phases = ("before", "settling", "settled", "driving")
        for card, when, socks, host in product(("ps2", "usb-a"), phases, states, (True, False)):
            if when == "before":
                if socks == ("off", "off"):
                    continue
                gate, live = self.verified_card(card)
                last, trip = replace(live, mod_ok=True), 2030
            else:
                gate, arm = self.connected_card(card)
                last, trip = replace(arm, socks=("on", "on")), 67_100
                gate.step(67_090, last)
                if when in ("settled", "driving"):
                    gate.step(67_140, last)
                    self.assertTrue(gate.settled)
                    trip = 67_200
                if when == "driving":
                    last = replace(last, confirm=True)
                    self.assertEqual(gate.step(67_150, last), ({7}, {7}, {7}))
            with self.subTest(card=card, when=when, socks=socks, host=host):
                bad = replace(last, socks=socks, computer=host, ack_ns=None)
                self.assertEqual(gate.step(trip, bad), ({7}, set(), set()))
                self.assertTrue(gate.fault)
                self.assertEqual(gate.supply.phase, "OPEN")
                self.assertEqual(gate.supply.lockouts, ("NO_ACK",))
                opened = trip + (9.7 if host else 10)
                self.assertEqual(gate.step(opened - 0.001, bad), ({7}, set(), set()))
                for t, x in ((opened, bad), (trip + 20, last), (trip + 60_000, replace(last, confirm=False)),
                             (trip + 60_001, replace(last, confirm=True))):
                    self.assertFalse(any(gate.step(t, x)))
                    self.assertFalse(gate.supply.power)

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

    def test_sparse_contention_cannot_hide_behind_agreement(self):
        # Opposed in 1/3, 1/4 and 1/16 of the bits, at the fastest legal dwell.
        for rate, blank, delays, limit in ((6250, 140, (138, 138), 40_000), (4000, 200, (182, 182), 25_000),
                                           (250, 0, (481, 910), 5000), (230.4, 0, (481, 910), 5000)):
            for bits, short in product(("001", "0001", "0" * 15 + "1"), (0, 1)):
                pattern = bits if short == 0 else "".join("10"[int(b)] for b in bits)
                with self.subTest(rate=rate, pattern=pattern):
                    _, trip, conducting = joined_pin.monitor(pattern, rate, delays, blank, short=short)
                    self.assertIsNotNone(trip)
                    self.assertLessEqual(conducting, limit + joined_pin.TICK)
                    self.assertIsNone(joined_pin.monitor(pattern, rate, delays, blank)[1])

    def test_opposed_time_includes_partial_ticks_and_masked_intervals(self):
        for period, blank, delay, worst, bound in ((165, 140, 138, 41_250, 42_510),
                                                   (255, 200, 182, 25_500, 26_010)):
            self.assertEqual(joined_pin.contention_limit(period, blank), bound)
            for short, start, phase in product((0, 1), (0, 2.5, period - 9.75), range(10)):
                with self.subTest(period=period, short=short, start=start, phase=phase):
                    score, trip, on = joined_pin.monitor("01", 1e6/period, (delay, delay), blank,
                                                         short=short, start=start, phase=phase)
                    self.assertEqual(score, 5000)
                    # One opposed bit per pair, plus the fraction in the last
                    # pair. A short high also opposes the initial partial bit.
                    pairs, tail = divmod(start + trip, 2 * period)
                    partial = min(tail, period) - start if short else max(0, tail - period)
                    self.assertEqual(on, pairs * period + partial)
                    self.assertLessEqual(on, bound)
                    if start == 0 and phase == 5 * short:
                        self.assertEqual(on, worst)
        # With only 5 ns visible per bit, an unguarded sampler can miss every one.
        self.assertEqual(joined_pin.contention_limit(5, 0), float("inf"))
        self.assertEqual(joined_pin.contention_limit(4000, 0), 5030)

    def test_score_clears_only_on_evidence_at_the_same_level(self):
        pin = joined_pin.Readback()
        for _ in range(100):
            pin.sample(1, 0)
        for _ in range(10_000):
            pin.sample(0, 0)
            pin.sample(None, 1)
        self.assertEqual(pin.scores, [0, 300])
        for _ in range(299):
            pin.sample(1, 1)
        self.assertEqual(pin.score, 1)
        pin.sample(1, 1)
        self.assertEqual(pin.score, 0)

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
