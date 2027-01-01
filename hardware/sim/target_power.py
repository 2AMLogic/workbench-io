#!/usr/bin/env python3
"""Next-board target supply proposal. Run with --check from docs/target-power.md.

Time in us, current in mA, voltage in V and capacitance in uF. This is a
behavioural model of the protection and load, not a regulator stability test.
"""
import argparse
import math
from dataclasses import dataclass

# Maximum preregulator voltages and current reservations including clamp error.
PRE = {3.3: 5.5, 5.0: 7.2}
RESERVE = {0: 0, 50: 80, 100: 140, 250: 325, 500: 630}
# Accepted rails and maximum continuous load, pending connector qualification.
PORTS = {"qwiic": ((3.3,), 100), "pmod": ((3.3,), 250), "terminals": ((3.3, 5.0), 500),
         "ps2": ((5.0,), 100), "usb-a": ((5.0,), 100)}
DT = 10
DEAD = 1_000
RISE = 40_000
VERIFY = 1_000


def headroom(rail, grade, *, usb_w, dc_w=0, pins_w=0.2, card_w=0, poe_w=0):
    """Remaining input watts after reservations. Zero dc_w selects USB alone."""
    target = PRE[rail] * RESERVE[grade] / 1000
    base = 1.25 + pins_w + card_w
    if poe_w and grade:
        raise ValueError("only one target port")
    if dc_w:
        return (usb_w - 1.90, dc_w - (base + target) / 0.80 - poe_w / 0.75)
    if poe_w:
        raise ValueError("PoE requires DC")
    secondary = base + target / 0.80
    return (usb_w - 1.90 - secondary / 0.70, 3.0 - secondary)


def offer(port, rail, grade, *, usb_w, dc_w=0, card_w=0):
    """Largest affordable grade at or below the request. Never auto-accept it."""
    rails, maximum = PORTS.get(port, ((), 0))
    if (rail not in rails or grade not in RESERVE
            or not all(math.isfinite(w) and w >= 0 for w in (usb_w, dc_w, card_w))):
        return 0
    if port in ("ps2", "usb-a") and card_w < 0.345:
        return 0
    if not dc_w and card_w > 0.345:
        return 0
    for option in reversed(RESERVE):
        if option <= min(grade, maximum) and min(headroom(rail, option, usb_w=usb_w, dc_w=dc_w, card_w=card_w)) >= 0:
            return option
    return 0


def trip(grade):
    """Nominal running trip in mA, inclusive. 1.1 * grade rounds above it."""
    return 11 * grade / 10 + 5


@dataclass
class Interlock:
    rail: float
    grade: int
    phase: str = "OFF"
    since: int = 0
    reason: str = ""  # first fault, kept until a new grant is accepted
    lockouts: tuple = ()  # failed off checks since then, in order
    ready: bool = False

    def enter(self, phase, t):
        self.phase, self.since = phase, t

    def step(self, t, *, arm, inhibit, valid, volts, current, reverse, local=0., pass_feedback=False):
        """A low then a new user edge is required, even after power returns."""
        window = 0.965 * self.rail <= volts <= 1.035 * self.rail
        age = t - self.since
        discharged = 0 <= local < 0.150
        lockout = ""
        if pass_feedback and not self.power:
            lockout = "STUCK"
        elif not discharged and (self.phase == "OFF" or self.phase == "BLEED" and age >= 90):
            lockout = "DISCHARGE"
        if lockout:
            inhibit = lockout
            self.reason = self.reason or lockout
            if lockout not in self.lockouts:
                self.lockouts += (lockout,)
        if self.phase == "OPEN":
            if age >= DT:
                self.enter("ISOLATED", t)
        elif self.phase == "ISOLATED":
            if age >= DT:
                self.enter("BLEED", t)
        elif self.phase == "BLEED":
            if age >= 1_000:
                self.enter("OFF", t)
        elif self.phase == "OFF":
            if self.ready and arm and not inhibit:
                self.reason, self.lockouts = "", ()
                self.enter("CHECK", t)
            self.ready = not arm and not inhibit
        else:
            fault = inhibit
            if not fault:
                if not valid or not math.isfinite(volts) or not math.isfinite(current):
                    fault = "SENSE"
                elif self.phase == "CHECK" and not 0 <= volts < 0.150:
                    fault = "LIVE"
                elif self.phase == "CHECK" and not discharged:
                    fault = "DISCHARGE"
                # These trips also veto the connection, before any power.
                elif reverse or current < -10:
                    fault = "REVERSE"
                elif current >= (40 if self.phase in ("CHECK", "RAMP") else trip(self.grade)):
                    fault = "OVERLOAD"
                elif self.phase == "CHECK":
                    if age >= DEAD:
                        self.enter("RAMP", t)
                elif volts > 1.035 * self.rail:
                    fault = "VOLTAGE"
                elif self.phase == "RAMP":
                    if age >= RISE:
                        fault = "RISE"
                    elif window and current < 10:
                        self.enter("VERIFY", t)
                elif not window:
                    fault = "VOLTAGE"
                elif self.phase == "VERIFY" and age >= VERIFY:
                    self.enter("DRIVE", t)
            if fault:
                self.reason = fault
                self.enter("OFF" if self.phase == "CHECK" else "OPEN", t)
                self.ready = False

    @property
    def power(self):
        # Physical cut-off trails the asynchronous signal kill by one tick.
        return self.phase in ("RAMP", "VERIFY", "DRIVE", "OPEN")


@dataclass(frozen=True)
class Case:
    name: str
    rail: float = 5.0
    cap: float = 100
    start: float = 25
    initial: float = 0
    event: str = "STOP"
    grade: int = 500
    dc: bool = True
    short: bool = False
    idle: float = 4  # load during startup
    stuck: bool = False  # pass enable sticks high from EVENT


@dataclass(frozen=True)
class Sample:
    t: int
    phase: str
    reason: str
    lockouts: tuple
    pass_enabled: bool
    power: bool
    drive: bool
    volts: float
    ma: float
    local: float
    valid: bool


EVENT = 34_000


def simulate(case):
    """Hold ARM high after a single edge and request signal drive throughout."""
    allowed = offer("terminals", case.rail, case.grade, usb_w=5.625, dc_w=25.08 if case.dc else 0)
    control = Interlock(case.rail, case.grade)
    limit, load = case.start, case.idle
    port, local, ma = case.initial, 0., 0.
    for t in range(0, 50_001, DT):
        # Temporary disturbances go away at 36 ms. Keep requesting drive.
        event = case.event if EVENT <= t < EVENT + 2_000 else ""
        usb = event != "USB_LOSS"
        dc = case.dc and event != "DC_LOSS"
        stuck = case.stuck and t >= EVENT
        inhibit = event if event in ("STOP", "LOAD", "RESET") else ""
        if not usb:
            inhibit = "USB_LOSS"
        elif case.dc and not dc:
            inhibit = "DC_LOSS"
        if t < 500:
            inhibit = "RESET" if t < 250 else "LOAD"
        if not allowed or case.grade != allowed:
            inhibit = "BUDGET"
        valid = event != "INVALID"
        if case.event == "BACKFEED" and t >= EVENT:
            port = 5.0
        if event == "DROOP":
            port = 0.90 * case.rail
        if case.short:
            port = 0.

        control.step(t, arm=t >= 1_000, inhibit=inhibit, valid=valid, volts=port,
                     current=ma, reverse=port > local + 0.100, local=local,
                     pass_feedback=control.power or stuck)
        drive = control.phase == "DRIVE"
        # The pass enable may stick high. K must still break the path.
        pass_enabled = control.power or stuck
        power = pass_enabled and control.power
        ma = 0.
        if power:
            if control.phase in ("VERIFY", "DRIVE"):
                limit, load = 1.2 * case.grade + 15, case.grade
            if event == "OVERLOAD" or case.short:
                load = 1000
            # Ideal CV/CC source with a series diode. Never sink target charge.
            ma = min(limit, max(0., load + (case.rail - port) * 1000 * case.cap / DT))
            if event != "BACKFEED":
                port = max(0., port + (ma - load) * DT / (1000 * case.cap))
            if ma:
                local = port + 0.8
        else:
            # Worst-case no target load after disconnect, only the two
            # sense dividers. A live external supply holds its own voltage.
            if not case.initial and case.event != "BACKFEED":
                port *= math.exp(-DT / (10_000 * case.cap))
            resistance = 1_000 if control.phase == "BLEED" else 100_000
            local *= math.exp(-DT / (resistance * 0.010))
        yield Sample(t, control.phase, control.reason, control.lockouts, pass_enabled, power, drive,
                     port, ma, local, valid)


# Stimulus, independent expected first trip, then any expected lockouts.
CASES = (
    (Case("3V3", 3.3), "STOP"),
    (Case("5V"), "STOP"),
    (Case("USB only", grade=50, dc=False), "STOP"),
    (Case("low clamp", start=22), "STOP"),
    (Case("high clamp", start=28), "STOP"),
    (Case("short", short=True, event=""), "RISE"),
    (Case("2200 uF", cap=2200, event=""), "RISE"),
    (Case("2200 uF high", cap=2200, start=28, event=""), "RISE"),
    (Case("2200 uF worst", cap=2200, start=28, idle=0, event=""), "RISE"),
    (Case("live", initial=3.3), "LIVE"),
    (Case("residual", initial=0.120), "REVERSE"),
    (Case("overload", event="OVERLOAD"), "OVERLOAD"),
    (Case("bad sample", event="INVALID"), "SENSE"),
    (Case("low voltage", event="DROOP"), "VOLTAGE"),
    (Case("reverse", 3.3, event="BACKFEED"), "REVERSE"),
    (Case("USB loss", event="USB_LOSS"), "USB_LOSS"),
    (Case("DC loss", event="DC_LOSS"), "DC_LOSS"),
    (Case("USB only loss", grade=50, dc=False, event="USB_LOSS"), "USB_LOSS"),
    (Case("stuck enable", stuck=True), "STOP", "STUCK"),
    (Case("stuck overload", event="OVERLOAD", stuck=True), "OVERLOAD", "STUCK"),
    (Case("reset", event="RESET"), "RESET"),
    (Case("loading", event="LOAD"), "LOAD"),
)


def edges(trace, field):
    """Return all transition times including any unexpected extra pulses."""
    previous = False
    for s in trace:
        value = getattr(s, field)
        if value != previous:
            yield s.t
            previous = value


def check(case, expected, trace, *lockouts):
    """Check the waveform, including the period after the inputs recover."""
    power, signal = list(edges(trace, "power")), list(edges(trace, "drive"))
    if trace[-1].reason != expected or trace[-1].phase != "OFF":
        yield "wrong fault or did not stay off"
    if {s.reason for s in trace if s.reason} != {expected} or trace[-1].lockouts != lockouts:
        yield "first fault overwritten or wrong lockouts"
    if any(s.drive and (not s.power or not s.valid or not 0.95 * case.rail <= s.volts <= 1.05 * case.rail)
           for s in trace):
        yield "unsafe drive"
    if any(not 0 <= s.ma <= RESERVE[case.grade] or (s.ma and not s.power) for s in trace):
        yield "current outside limits"
    if case.initial:
        if power or signal or any(s.volts != case.initial or s.phase == "BLEED" for s in trace):
            yield "disturbed live port"
        return

    if len(power) != 2 or power[0] != 2_000:
        yield "missing, early or repeated power"
        return
    on, off = power
    ramp = [s for s in trace if s.phase == "RAMP"]
    if not ramp or not 22 <= max(s.ma for s in ramp) <= 28:
        yield "wrong starting current"
    if expected == "RISE":
        if signal or off != on + 40_010 or max(s.ma for s in trace) > 28:
            yield "failed rise not contained"
        # Nominal clamp and load, or the clamp and load tolerances combined.
        bound = 0 if case.short else 0.4 if case.start <= 25 and case.idle >= 4 else 0.51
        if max(s.volts for s in trace) > bound:
            yield "short or large capacitor exceeded voltage limit"
    elif len(signal) != 2:
        yield "missing or repeated drive"
    else:
        start, stop = signal
        if not on < start < stop or not EVENT <= stop <= EVENT + 10 or off != stop + 10:
            yield "wrong enable order or trip delay"
        stable = [s for s in trace if start - 1_000 <= s.t < start]
        if len(stable) != 100 or any(not s.valid or not 0.965 * case.rail <= s.volts <= 1.035 * case.rail
                                    or abs(s.ma - case.grade) > 0.1 for s in stable):
            yield "missing 1 ms at the selected limit"
    bleed = [s for s in trace if s.phase == "BLEED"]
    if not bleed or bleed[0].t != off + 10 or any(s.power for s in bleed):
        yield "bleed before isolation or missing"
    if any(not 0 <= s.local < 0.15 for s in trace if s.t >= off + 100):
        yield "local discharge too slow"
    if expected == "REVERSE" and any(s.volts != 5 or s.ma for s in trace if s.t >= EVENT):
        yield "loaded external source"
    if case.stuck and not any(s.pass_enabled and not s.power for s in bleed):
        yield "stuck master not exercised"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="exit nonzero on any failed limit")
    args = parser.parse_args()
    failed = 0
    print("case           power ms      drive ms      port peak V  start/peak mA   first status + lockouts")
    for case, expected, *lockouts in CASES:
        trace = list(simulate(case))
        errors = list(check(case, expected, trace, *lockouts))
        failed += bool(errors)
        power, drive = ("-".join(f"{t/1000:.2f}" for t in edges(trace, field)) or "off"
                        for field in ("power", "drive"))
        start = max((s.ma for s in trace if s.phase == "RAMP"), default=0)
        print(f"{case.name:14} {power:13} {drive:13} {max(s.volts for s in trace):11.3f}"
              f" {start:7.1f}/{max(s.ma for s in trace):5.1f}   ",
              " + ".join((trace[-1].reason, *trace[-1].lockouts)), *errors)
    print(f"{len(CASES) - failed}/{len(CASES)} cases passed")
    return int(args.check and failed > 0)


if __name__ == "__main__":
    raise SystemExit(main())
