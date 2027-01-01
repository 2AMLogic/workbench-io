"""Regression tests for the next-board proposal. No hardware needed."""
import unittest
from dataclasses import replace

from sim import target_power as sim


class TargetPowerTest(unittest.TestCase):
    def test_waveforms(self):
        for case, expected, *lockouts in sim.CASES:
            with self.subTest(case=case.name):
                trace = list(sim.simulate(case))
                self.assertEqual(list(sim.check(case, expected, trace, *lockouts)), [])

    def test_checker_rejects_unsafe_waveforms(self):
        case = sim.Case("5V")
        trace = list(sim.simulate(case))
        faults = (
            (2_500, dict(drive=True)),               # still rising
            (34_000, dict(power=False, ma=0)),       # no gap after signal shutoff
            (34_000, dict(phase="BLEED")),           # discharging while connected
            (34_110, dict(local=1.0)),               # failed to discharge
            (34_110, dict(reason="DISCHARGE")),      # first fault overwritten
            (50_000, dict(lockouts=("STUCK",))),     # unexpected lockout
            (39_000, dict(power=True, drive=True)),  # unsolicited restart
        )
        for t, changes in faults:
            with self.subTest(t=t, changes=changes):
                bad = trace.copy()
                index = t // sim.DT
                bad[index] = replace(bad[index], **changes)
                self.assertTrue(list(sim.check(case, "STOP", bad)))

    def test_live_and_invalid_at_last_sample(self):
        for voltage, valid in ((0.150, True), (-0.1, True), (0, False), (float("nan"), True)):
            with self.subTest(voltage=voltage, valid=valid):
                gate = sim.Interlock(5, 50, phase="CHECK")
                gate.step(1000, arm=True, inhibit="", valid=valid, volts=voltage, current=0, reverse=False)
                self.assertFalse(gate.power)
                self.assertIn(gate.reason, ("LIVE", "SENSE"))

    def test_startup_trips_veto_connection_until_a_new_grant(self):
        clean = dict(volts=0, current=0, reverse=False)
        for t, changes, reason in ((1_000, dict(volts=0.120, reverse=True), "REVERSE"),
                                   (1_000, dict(current=-11), "REVERSE"), (1_000, dict(current=45), "OVERLOAD"),
                                   (1_000, dict(current=40), "OVERLOAD"), (500, dict(current=-11), "REVERSE")):
            with self.subTest(t=t, changes=changes):
                gate = sim.Interlock(5, 50, phase="CHECK")
                for now in range(0, 50_000, sim.DT):  # one bad sample, enable held
                    sample = clean | changes if now == t else clean
                    gate.step(now, arm=True, inhibit="", valid=True, **sample)
                    self.assertFalse(gate.power)
                self.assertEqual((gate.phase, gate.reason), ("OFF", reason))
                for now, arm, phase in ((50_000, False, "OFF"), (50_010, True, "CHECK"), (51_010, True, "RAMP")):
                    gate.step(now, arm=arm, inhibit="", valid=True, **clean)
                    self.assertEqual(gate.phase, phase)

    def test_failed_rise_voltage_over_clamp_and_load_tolerance(self):
        for start, idle, peak in ((25, 4, 0.382), (27.5, 4, 0.427), (28, 4, 0.436), (28, 0, 0.509)):
            with self.subTest(start=start, idle=idle):
                case = sim.Case("corner", cap=2200, start=start, idle=idle, event="")
                trace = list(sim.simulate(case))
                self.assertEqual(list(sim.check(case, "RISE", trace)), [])
                self.assertAlmostEqual(max(s.volts for s in trace), peak, places=3)
        case = sim.Case("nominal", cap=2000, event="")  # 0.42 V breaks the nominal limit
        self.assertTrue(list(sim.check(case, "RISE", list(sim.simulate(case)))))

    def test_held_enable_cannot_arm_at_boot_or_retry_after_a_fault(self):
        gate = sim.Interlock(5, 100)

        def tick(t, arm=True, volts=0):
            gate.step(t, arm=arm, inhibit="", valid=True, volts=volts, current=0, reverse=False)

        tick(0)
        self.assertEqual(gate.phase, "OFF")
        tick(10, False)
        tick(20)
        tick(30, volts=3.3)
        self.assertEqual(gate.reason, "LIVE")
        tick(10_000)
        self.assertEqual(gate.phase, "OFF")
        tick(10_010, False)
        tick(10_020)
        self.assertEqual(gate.phase, "CHECK")
        tick(11_020)
        self.assertEqual(gate.phase, "RAMP")

    def test_discharge_failure_blocks_reconnection(self):
        gate = sim.Interlock(5, 50, phase="BLEED")
        for t, arm in ((90, False), (1000, False), (1010, False), (1020, True), (2020, True)):
            gate.step(t, arm=arm, inhibit="", valid=True, volts=0, current=0, reverse=False, local=2.0)
            self.assertFalse(gate.power)
        self.assertEqual(gate.reason, "DISCHARGE")

    def test_compound_fault_keeps_the_first_reason_until_a_new_grant(self):
        gate = sim.Interlock(5, 100, phase="DRIVE")

        def tick(t, arm=True, current=0, local=2.0, stuck=False):
            gate.step(t, arm=arm, inhibit="", valid=True, volts=5 if t <= 10 else 0, current=current,
                      reverse=False, local=local, pass_feedback=stuck)

        tick(10, current=140)
        self.assertEqual((gate.phase, gate.reason, gate.lockouts), ("OPEN", "OVERLOAD", ()))
        for t in range(20, 2_000, sim.DT):
            tick(t, stuck=t < 60)
            self.assertEqual(gate.reason, "OVERLOAD")
        self.assertEqual((gate.phase, gate.lockouts), ("OFF", ("STUCK", "DISCHARGE")))
        tick(2_000, arm=False)
        tick(2_010)  # refused while X is high, so not an acknowledgement
        self.assertEqual((gate.phase, gate.reason, gate.lockouts), ("OFF", "OVERLOAD", ("STUCK", "DISCHARGE")))
        tick(2_020, local=0)  # X recovers but the enable is still held
        self.assertEqual((gate.phase, gate.reason), ("OFF", "OVERLOAD"))
        tick(2_030, arm=False, local=0)
        tick(2_040, local=0)
        self.assertEqual((gate.phase, gate.reason, gate.lockouts), ("CHECK", "", ()))

    def test_overload_trips_at_exactly_the_nominal_current(self):
        for grade, nominal in ((50, 60), (100, 115), (250, 280), (500, 555)):
            for phase in ("VERIFY", "DRIVE"):
                for current, expected in ((nominal, ("OPEN", "OVERLOAD")), (nominal - 0.001, (phase, ""))):
                    with self.subTest(grade=grade, phase=phase, current=current):
                        gate = sim.Interlock(5, grade, phase=phase)
                        gate.step(10, arm=True, inhibit="", valid=True, volts=5, current=current, reverse=False)
                        self.assertEqual((gate.phase, gate.reason), expected)

    def test_signed_current_and_voltage_window_trip_independently(self):
        for v, ma, reason in ((5, -11, "REVERSE"), (5, 116, "OVERLOAD"), (5.18, 5, "VOLTAGE"),
                              (4.82, 5, "VOLTAGE"), (5, float("nan"), "SENSE")):
            with self.subTest(v=v, ma=ma):
                gate = sim.Interlock(5, 100, phase="DRIVE")
                gate.step(10, arm=True, inhibit="", valid=True, volts=v, current=ma, reverse=False)
                self.assertEqual((gate.phase, gate.reason), ("OPEN", reason))

    def test_clamp_and_trip_tolerances(self):
        for grade in (50, 100, 250, 500):
            trip = sim.trip(grade)
            clamp = grade * 1.20 + 15
            self.assertLess(grade, trip * 0.98 - 5)
            self.assertLess(trip * 1.02 + 5, clamp * 0.98 - 2)
            self.assertLess(clamp * 1.02 + 2, sim.RESERVE[grade])
        for rail in sim.PRE:
            self.assertLess((0.965 * rail + 0.026) / 0.995, 0.99 * rail)
            self.assertGreater((1.035 * rail - 0.026) / 1.005, 1.01 * rail)
            self.assertGreater((0.965 * rail - 0.026) / 1.005, 0.95 * rail)
            self.assertLess((1.035 * rail + 0.026) / 0.995, 1.05 * rail)


class BudgetTest(unittest.TestCase):
    def test_port_caps(self):
        for port, rail, expected in (("qwiic", 3.3, 100), ("qwiic", 5, 0), ("pmod", 3.3, 250),
                                     ("pmod", 5, 0), ("ps2", 5, 100), ("usb-a", 5, 100),
                                     ("arm", 3.3, 0), ("terminals", 24, 0), ("unknown", 5, 0)):
            with self.subTest(port=port, rail=rail):
                self.assertEqual(sim.offer(port, rail, 500, usb_w=2.025, dc_w=25.08, card_w=0.345), expected)

    def test_usb_derating_and_refusal(self):
        for rail, watts, expected in ((3.3, 5.625, 100), (5, 5.625, 50), (3.3, 5, 50),
                                       (5, 4.9, 0), (3.3, 2.025, 0), (5, float("nan"), 0)):
            self.assertEqual(sim.offer("terminals", rail, 500, usb_w=watts), expected)
        self.assertEqual(sim.offer("usb-a", 5, 100, usb_w=5.625, card_w=0.345), 50)
        self.assertEqual(sim.offer("usb-a", 5, 100, usb_w=5.625, card_w=3.145), 0)
        for request in (0, 500):
            self.assertFalse(any(s.power for s in sim.simulate(sim.Case("denied", dc=False, grade=request))))

    def test_dc_and_poe_reservations(self):
        both = dict(usb_w=2.025, dc_w=25.08)
        for rail, spare in ((3.3, 1.605), (5, 0.26625)):
            self.assertEqual(sim.offer("terminals", rail, 500, **both), 500)
            usb, dc = sim.headroom(rail, 500, pins_w=4.62, card_w=9.445, **both)
            self.assertAlmostEqual(usb, 0.125)
            self.assertAlmostEqual(dc, spare)
        self.assertGreater(sim.headroom(5, 0, poe_w=15.4, **both)[1], 0)
        self.assertLess(sim.headroom(5, 0, poe_w=30, **both)[1], 0)
        with self.assertRaises(ValueError):
            sim.headroom(5, 0, poe_w=15.4, usb_w=5.625)
        with self.assertRaises(ValueError):
            sim.headroom(5, 50, poe_w=15.4, **both)
