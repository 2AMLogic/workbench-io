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
DISCHARGE = 100
BLEED = 1_000


# Guaranteed downstream of the input limiter. Upstream housekeeping
# has a separate 25 mA reservation. Limit estimates to the qualified range.
DEFAULT_USB = 4.5 * 0.43
HIGH_USB = 4.5 * 1.0
MAX_USB = 5.25 * 1.0
DC = 22.8 * 1.10
PINS = 0.15
CARD_MIN = {"ps2": 1.072, "usb-a": 1.055}  # docs/cards/power.md, including switch bias


def base_power(full=False):
    # 10 ISO7763F packages, mA per side. Round allocations up to 10 mW.
    iso = 10 * (22 if full else 9)
    host = (100 + 300 if full else 60 + 150) + 50 + iso
    secondary = (450 + 210 + 600 + 200 + 180 + math.ceil(3.45 * iso)) / 1000
    return math.ceil(host * 3.45 / 0.85 / 10) / 100, math.ceil(secondary * 100) / 100


def headroom(rail, grade, *, usb_w, dc_w=0, pins_w=PINS, card_w=0, poe_w=0, full=False):
    """Remaining input watts after reservations. Zero dc_w selects USB alone."""
    target = PRE[rail] * RESERVE[grade] / 1000
    host, base = base_power(full)
    base += pins_w + card_w
    usb_w = min(usb_w, MAX_USB)
    dc_w = min(dc_w, DC)
    if poe_w and grade:
        raise ValueError("only one target port")
    if dc_w:
        return (usb_w - host, dc_w - (base + target) / 0.80 - poe_w / 0.75)
    if poe_w:
        raise ValueError("PoE requires DC")
    secondary = base + target / 0.80
    return (usb_w - host - secondary / 0.70, 3.0 - secondary)


def offer(port, rail, grade, *, usb_w, dc_w=0, card_w=0):
    """Largest affordable grade at or below the request. Never auto-accept it."""
    rails, maximum = PORTS.get(port, ((), 0))
    if (rail not in rails or grade not in RESERVE
            or not all(math.isfinite(w) and w >= 0 for w in (usb_w, dc_w, card_w))):
        return 0
    if port in CARD_MIN and (card_w < CARD_MIN[port] or not dc_w):
        return 0
    if card_w > 9.445 or (not dc_w and card_w):
        return 0
    pins = 0 if port in CARD_MIN else PINS  # card runs disable every cell feed
    for option in reversed(RESERVE):
        if option <= min(grade, maximum) and min(headroom(
                rail, option, usb_w=usb_w, dc_w=dc_w, card_w=card_w, pins_w=pins)) >= 0:
            return option
    return 0


def budgets():
    """Watts. Include intentionally unaffordable combinations as controls."""
    cases = [
        ("USB", 3.3, 50, PINS, 0, 0, False),
        ("USB", 3.3, 100, PINS, 0, 0, False),
        ("USB", 5, 50, PINS, 0, 0, False),
        ("USB", 5, 100, PINS, 0, 0, False),
        ("USB", 3.3, 500, PINS, 0, 0, False),
        ("USB", 5, 500, PINS, 0, 0, False),
        ("DC", 3.3, 500, PINS, 0, 0, True),
        ("DC", 5, 500, PINS, 0, 0, True),
        ("DC card", 5, 100, 0, 9.445, 0, True),
        ("DC stress", 3.3, 500, 4.62, 9.445, 0, True),
        ("DC stress", 5, 500, 4.62, 9.445, 0, False),
        ("DC RJ45", 5, 0, 0.81, 0, 15.4, True),
        ("DC RJ45", 5, 0, 0.81, 0, 30, False),
    ]
    for name, rail, grade, pins, card, poe, expected in cases:
        dc = name != "USB"
        host, other = headroom(rail, grade, usb_w=HIGH_USB, dc_w=DC if dc else 0,
                               pins_w=pins, card_w=card, poe_w=poe, full=dc)
        if (min(host, other) >= 0) != expected:
            raise ValueError(f"budget decision changed: {name}, {rail} V, {grade} mA")
        margin = other if dc else host
        used = (DC if dc else HIGH_USB) - margin
        target = PRE[rail] * RESERVE[grade] / 1000
        yield (f"| {name} | {rail:g} V × {grade} mA | {pins:g} | {card:g} | {target:.3f} | "
               f"{poe:g} | {used:.3f} | {margin:.3f} |")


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
    isolate_at: float = -DT  # a fixture starting in BLEED was isolated one tick ago
    bleed_at: float = 0

    def enter(self, phase, t):
        self.phase, self.since = phase, t

    def deadlines(self):
        """Hardware events for the routed model while the current inputs hold."""
        if self.phase == "CHECK":
            yield self.since + DEAD
        elif self.phase == "RAMP":
            yield self.since + RISE
        elif self.phase == "VERIFY":
            yield self.since + VERIFY
        elif self.phase == "OPEN":
            yield self.isolate_at
        elif self.phase == "ISOLATED":
            yield self.bleed_at
        elif self.phase == "BLEED":
            yield self.isolate_at + DISCHARGE
            yield self.since + BLEED

    def trip(self, t, reason):
        """Asynchronous veto. Further faults cannot restart the opening timer."""
        self.reason = self.reason or reason
        self.ready = False
        if self.phase in ("OFF", "CHECK"):
            self.enter("OFF", t)
        elif self.phase in ("RAMP", "VERIFY", "DRIVE"):
            self.enter("OPEN", t)
            # The routed model refines the one-tick bound with switch delays.
            self.isolate_at = t + DT
            self.bleed_at = t + 2 * DT

    def step(self, t, *, arm, inhibit, valid, volts, current, reverse, local=0., pass_feedback=False):
        """A low then a new user edge is required, even after power returns."""
        checking = self.phase in ("OFF", "CHECK")
        # The 100 us deadline runs from physical isolation.
        discharge_due = checking or (self.phase == "BLEED" and t >= self.isolate_at + DISCHARGE)
        failures = []
        if pass_feedback and not self.power:
            failures.append("STUCK")
        if discharge_due and not 0 <= local < 0.150:
            failures.append("DISCHARGE")
        if failures:
            inhibit = failures[0]
            self.reason = self.reason or inhibit
            self.lockouts += tuple(f for f in failures if f not in self.lockouts)

        if self.phase == "OPEN":
            if t >= self.isolate_at:
                self.enter("ISOLATED", t)
            return
        if self.phase == "ISOLATED":
            if t >= self.bleed_at:
                self.enter("BLEED", t)
            return
        if self.phase == "BLEED":
            if t >= self.since + BLEED:
                self.enter("OFF", t)
            return
        if self.phase == "OFF":
            requested = self.ready and arm and not inhibit
            self.ready = not arm and not inhibit
            if not requested:
                return

        # Apply the same vetoes on the arm edge and through connection.
        # Only a clean edge acknowledges the previous fault record.
        running = self.phase in ("VERIFY", "DRIVE")
        if inhibit:
            fault = inhibit
        elif not valid or not math.isfinite(volts) or not math.isfinite(current):
            fault = "SENSE"
        elif volts < 0:  # independent of P above X and the signed shunt trip
            fault = "POLARITY"
        elif checking and volts >= 0.150:
            fault = "LIVE"
        elif reverse or current < -10:
            fault = "REVERSE"
        elif current >= (trip(self.grade) if running else 40):
            fault = "OVERLOAD"
        elif volts > 1.035 * self.rail or (running and volts < 0.965 * self.rail):
            fault = "VOLTAGE"
        elif self.phase == "RAMP" and t >= self.since + RISE:
            fault = "RISE"
        else:
            fault = ""

        if fault:
            self.trip(t, fault)
        elif self.phase == "OFF":
            self.reason, self.lockouts = "", ()
            self.enter("CHECK", t)
        elif self.phase == "CHECK" and t >= self.since + DEAD:
            self.enter("RAMP", t)
        elif self.phase == "RAMP" and volts >= 0.965 * self.rail and current < 10:
            self.enter("VERIFY", t)
        elif self.phase == "VERIFY" and t >= self.since + VERIFY:
            self.enter("DRIVE", t)

    @property
    def power(self):
        # Physical cut-off trails the asynchronous signal kill by at most one tick.
        return self.phase in ("RAMP", "VERIFY", "DRIVE", "OPEN")


@dataclass(frozen=True)
class Case:
    name: str
    rail: float = 5.0
    cap: float = 100
    start: float = 25
    initial: float = 0  # initial charge on the target capacitor, in volts
    event: str = "STOP"
    grade: int = 500
    dc: bool = True
    short: bool = False
    idle: float = 4  # load during startup
    stuck: bool = False  # pass enable sticks high from EVENT
    external: float = 0  # voltage maintained by a stiff supply, zero if absent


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
    allowed = offer("terminals", case.rail, case.grade, usb_w=MAX_USB, dc_w=DC if case.dc else 0)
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
        external = 5.0 if case.event == "BACKFEED" and t >= EVENT else case.external
        if external:
            port = external
        elif event == "DROOP":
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
            if not external:
                port = max(0., port + (ma - load) * DT / (1000 * case.cap))
            if ma:
                local = port + 0.8
        else:
            # Worst-case no target load after disconnect, only the two
            # sense dividers. A live external supply holds its own voltage.
            if not external:
                port *= math.exp(-DT / (10_000 * case.cap))
            resistance = 1_000 if control.phase == "BLEED" else 100_000
            local *= math.exp(-DT / (resistance * 0.010))
        yield Sample(t, control.phase, control.reason, control.lockouts, pass_enabled, power, drive,
                     port, ma, local, valid)


# Stimulus, independent expected first trip, then any expected lockouts.
CASES = (
    (Case("3V3", 3.3), "STOP"),
    (Case("5V"), "STOP"),
    (Case("USB only", rail=3.3, grade=50, dc=False), "STOP"),
    (Case("low clamp", start=22), "STOP"),
    (Case("high clamp", start=28), "STOP"),
    (Case("short", short=True, event=""), "RISE"),
    (Case("2200 uF", cap=2200, event=""), "RISE"),
    (Case("2200 uF high", cap=2200, start=28, event=""), "RISE"),
    (Case("2200 uF worst", cap=2200, start=28, idle=0, event=""), "RISE"),
    (Case("2200 uF +50mV", cap=2200, start=28, idle=0, initial=0.05, event=""), "RISE"),
    (Case("live", external=3.3), "LIVE"),
    (Case("residual", initial=0.120), "REVERSE"),
    (Case("overload", event="OVERLOAD"), "OVERLOAD"),
    (Case("bad sample", event="INVALID"), "SENSE"),
    (Case("low voltage", event="DROOP"), "VOLTAGE"),
    (Case("reverse", 3.3, event="BACKFEED"), "REVERSE"),
    (Case("USB loss", event="USB_LOSS"), "USB_LOSS"),
    (Case("DC loss", event="DC_LOSS"), "DC_LOSS"),
    (Case("USB only loss", rail=3.3, grade=50, dc=False, event="USB_LOSS"), "USB_LOSS"),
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
    if case.external and any(s.power or s.volts != case.external for s in trace):
        yield "disturbed live port"
    if expected in ("LIVE", "POLARITY") or (expected == "REVERSE" and case.event != "BACKFEED"):
        if power or signal or any(s.phase != "OFF" for s in trace):
            yield "failed to veto the arm edge"
        return

    if len(power) != 2 or power[0] != 2_000:
        yield "missing, early or repeated power"
        return
    on, off = power
    # The arm edge starts a full millisecond of dead-port measurements.
    # The sample at connection contains the first integrated rise step.
    dead = [s for s in trace if on - DEAD <= s.t < on]
    if len(dead) != DEAD // DT or any(
            s.phase != "CHECK" or not s.valid or s.pass_enabled or not 0 <= s.local < 0.150
            or not 0 <= s.volts < 0.150 or s.volts > s.local + 0.100 for s in dead):
        yield "missing or unsafe dead-port check"
        return
    ramp = [s for s in trace if s.phase == "RAMP"]
    if any(not s.valid or not 0 <= s.volts <= 1.035 * case.rail for s in ramp):
        yield "unsafe rise"
    if not ramp or not 22 <= max(s.ma for s in ramp) <= 28:
        yield "wrong starting current"
    if expected == "RISE":
        if signal or off != on + 40_010 or max(s.ma for s in trace) > 28:
            yield "failed rise not contained"
        # Limit added charge from the last unpowered sample. A short stays at zero.
        rise_limit = 0.4 if case.start <= 25 and case.idle >= 4 else 0.51
        bound = 0 if case.short else dead[-1].volts + rise_limit
        if any(not 0 <= s.volts <= bound for s in trace if s.t >= on):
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
    budget_rows = list(budgets())
    if len(budget_rows) != 13 or not CASES:
        raise ValueError("missing budget or supply cases")
    print(*budget_rows, sep="\n")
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
