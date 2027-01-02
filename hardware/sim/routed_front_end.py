"""Exercise the next-board grant, port gates and shutdown timing.

Behavioural logic and event delays only. The slower source sequencer is
shared with target_power.py. Run with --check to enforce the design limits.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from itertools import product
import math
import sys

if __package__:
    from . import ports, target_power
else:
    import ports, target_power


PADS = tuple(prefix + str(i) for prefix in ("UI", "UO", "UIO") for i in range(8))
VERSION = 2


@dataclass(frozen=True)
class Route:
    pad: str
    cell: str
    mode: str
    rail: float = 0  # follow the live reference
    pull: int = 0
    direction: str = ""
    feedback: str = ""  # physical return decoded from a split M1 endpoint
    load_a: float | None = None  # declared worst external steady load, either polarity


WII = (Route("UIO0", "UIO3", "drain", pull=2200), Route("UIO1", "UIO2", "drain", pull=2200))
# A single route byte selects the send position. The locked map supplies the return.
PS2 = {"UIO2": ("drain", "UI2"), "UIO3": ("drain", "UI3")}


def routes_ok(routes, port, card_map=None):
    """Each pad has one endpoint and vice versa. OD uses both lanes."""
    cells = ports.PORTS.get(port, {})
    directions = {r.direction for r in routes if r.direction}
    if not directions.issubset(PADS[8:]) or len(directions) > 2:
        return False
    seen, used = set(), set()
    for r in routes:
        if r.pad not in PADS or r.pad in seen or r.pad in directions:
            return False
        if (r.mode == "turn") != bool(r.direction):
            return False
        positions = {r.cell}
        if port == "M1":
            if r.cell not in PADS or not card_map or r.rail or r.pull:
                return False
            if r.mode == "drain":
                if r.cell not in PADS[16:] or r.feedback not in PADS[:8]:
                    return False
                if card_map.get(r.cell) != (r.mode, r.feedback):
                    return False
                positions.add(r.feedback)
            elif r.feedback or card_map.get(r.cell) != r.mode:
                return False
        elif r.cell not in cells or r.feedback:
            return False
        if positions & used:
            return False
        if r.mode not in ("in", "out", "drain", "turn"):
            return False
        if (r.mode != "in" and r.pad in PADS[:8]) or (r.mode != "out" and r.pad in PADS[8:16]):
            return False
        if r.rail not in (0, 1.2, 1.8, 2.5, 3.3, 5) or r.pull not in (0, 2200, 4700, 47000):
            return False
        if port == "Qwiic" and (r.mode != "drain" or r.rail):
            return False
        seen.add(r.pad)
        used.update(positions)
    return bool(used)


def levels_ok(routes, port, reference, confirmed=(), sourcing=False):
    low, high = (3, 3.6) if port == "Qwiic" else (1.2, 5.1)
    if not routes_ok(routes, port) or reference is None or not low <= reference <= high:
        return False
    for r in routes:
        if r.rail and (sourcing or r.rail * 1.01 > reference and r.cell not in confirmed):
            return False
        if (r.rail or reference) <= 1.212 and r.mode in ("out", "turn"):
            pull = 1.212 / (0.99 * r.pull) if r.pull else 0
            if r.load_a is None or not 0 <= r.load_a <= ports.LOAD_1V2 - pull:
                return False
    return True


@dataclass(frozen=True)
class Inputs:
    computer: bool = True
    secondary: bool = True
    reset: bool = False
    loading: bool = False
    fault: bool = False
    write: bool = False
    configured: bool = True
    version: int = VERSION
    settings_ok: bool = True
    off_checked: bool = True
    code: int = 1
    complement: int = 6
    power_arm: bool = False
    signal_arm: bool = False
    confirm: bool = False
    valid: bool = True  # both paths fresh, valid and in agreement
    volts: float = 0
    current: float = 0
    reverse: bool = False
    local: float = 0  # X, upstream of the selected branch
    reference_ok: bool = False
    contact_ok: bool = False
    present: bool = True
    identity_ok: bool = True
    bias_ok: bool = True
    mod_ok: bool = False
    ack_ns: int | None = ports.GATE  # signal-off feedback delay from local trip


# Microseconds from signal arm or from verified card power, respectively.
SETTLE = 15_000 + 1
CONTACT_CHECK = 50
CONNECT_LIMIT = 25_000
MOD_ASSERT = 1_000
MOD_STABLE = 50_000


class Gates:
    """Hardware permits for one prevalidated, frozen grant.

    Source power and drive have separate edge latches. A fault consumes
    the grant even when the request sticks and the supplies return.
    """
    def __init__(self, port=1, source=True, card=None):
        # 50 mA fixtures: 3.3 V on the board or 5 V on a sourcing M2 card.
        if card is not None:
            if port != 7 or not source or card not in target_power.CARD_MIN:
                raise ValueError("incompatible card")
        elif port not in range(1, 6) or source and port not in (1, 3, 4):
            raise ValueError("incompatible port")
        self.port = port
        self.card = card
        self.window = {1: (3, 3.6), 7: (4.825, 5.175)}.get(port, (1.2, 5.1))
        self.supply = target_power.Interlock(5 if card else 3.3, 50) if source else None
        self.valid = self.ready = self.armed = self.connected = self.drive = False
        self.previous = Inputs()
        self.fault = False
        self.armed_at = self.contact_since = self.mod_since = None

    def card_ready(self, t, x):
        """MOD_OK may first rise after verification. Once high it is a live veto."""
        if self.supply.phase != "DRIVE":
            return False
        if self.mod_since is None:
            age = t - self.supply.since
            if x.mod_ok and age <= MOD_ASSERT:
                self.mod_since = t
            elif age >= MOD_ASSERT:
                self.fault = True
            return False
        if not x.mod_ok:
            self.fault = True
            return False
        return t - self.mod_since >= MOD_STABLE

    def check_contacts(self, t, good):
        if self.connected:
            if not good:
                self.fault = True
            return
        age = t - self.armed_at
        if age < SETTLE or not good:
            self.contact_since = None
        elif self.contact_since is None:
            self.contact_since = t
        passed = self.contact_since is not None and t - self.contact_since >= CONTACT_CHECK
        if passed and age <= CONNECT_LIMIT:
            self.connected = True
        elif age >= CONNECT_LIMIT:
            self.fault = True

    def healthy(self, x, selected):
        if not (x.computer and x.secondary and x.configured and x.version == VERSION
                and x.settings_ok and selected == {self.port}):
            return False
        if x.reset or x.loading or x.fault or x.write:
            return False
        if self.card:
            if not (x.present and x.identity_ok and x.bias_ok):
                return False
            # A stuck-high return cannot authorize power. Assert only once
            # the grade and voltage have passed the complete VERIFY interval.
            if x.mod_ok and (self.supply.phase != "DRIVE" or not x.reference_ok):
                return False
        # Require actual off feedback up to and including the closing sample.
        if not self.valid or (self.supply and self.supply.phase == "CHECK"):
            return x.off_checked
        return True

    def step(self, t, x):
        """Advance to t (µs). Return powered branches, signal permits and drive permits."""
        a, b = ports.banks(x.code, x.complement, self.port, True)
        signal_edge = x.signal_arm and not self.previous.signal_arm
        power_edge = x.power_arm and not self.previous.power_arm
        repeated = (power_edge and self.valid) or (signal_edge and self.armed)
        premature = self.supply and x.signal_arm and self.supply.phase not in ("VERIFY", "DRIVE")
        if repeated or premature or (x.power_arm and not self.supply) or not self.healthy(x, a & b):
            self.fault = True

        # The inner sequencer sees only an accepted, single-use edge. A denied
        # pulse cannot start CHECK or contribute time to a subsequent grant.
        accept = self.ready and not self.fault and not x.confirm
        was_opening = self.supply and self.supply.phase == "OPEN"
        if self.supply:
            self.supply.step(t, arm=accept and power_edge, inhibit="INHIBIT" if self.fault else "",
                             valid=x.valid, volts=x.volts, current=x.current, reverse=x.reverse, local=x.local)
            if accept and power_edge:
                self.valid = self.supply.phase == "CHECK"
            if self.supply.reason:
                self.fault = True
            live = self.supply.phase == "DRIVE"
        else:
            if accept and signal_edge:
                self.valid = True
            live = x.valid
        self.ready = not (self.fault or self.valid or x.power_arm or x.signal_arm or x.confirm)

        if self.card and not self.fault:
            live = self.card_ready(t, x)
        low, high = self.window
        if self.armed or signal_edge:
            if not (self.valid and live and x.reference_ok and low <= x.volts <= high):
                self.fault = True
            elif signal_edge:
                self.armed, self.armed_at = True, t
        if self.armed:
            self.check_contacts(t, x.contact_ok)

        if self.fault:
            self.valid = self.ready = self.armed = self.connected = self.drive = False
            self.armed_at = self.contact_since = self.mod_since = None
            # A signal or module veto reaches the power latch on this very
            # event, even if it followed a supply state change at the same t.
            if self.supply and not self.supply.reason:
                self.supply.trip(t, "INHIBIT")
        elif self.connected and x.confirm and not self.previous.confirm:
            self.drive = True
        self.previous = x

        if self.supply and not was_opening and self.supply.phase == "OPEN":
            _, _, opened = release(bool(self.card), not x.computer, x.ack_ns, None)
            self.supply.isolate_at = t + (ports.DETECT + opened) / 1000
            if x.ack_ns is None or x.ack_ns > ports.power_open(None):
                self.supply.lockouts += ("NO_ACK",)
        # Keep reporting the physical, frozen branch through OPEN, even on
        # a decoder mismatch. No subsequent input can redirect that current.
        power = {self.port} if self.supply and self.supply.power else set()
        signals = a & b if self.connected else set()
        return power, signals, signals if self.drive else set()


def release(card, lost_host, ack, stuck):
    """Times from loss to physical isolation in ns. One stage can stick on."""
    trip = ports.HOST_LOSS if lost_host else 0
    gates = ports.GATE + (ports.CARD if card else 0)
    stages = [math.inf if i == stuck else gates + ports.TURN_OFF for i in range(2)]
    opened = min(stages)
    command = ports.power_open(ack)
    # Latches hold the original branch address until the power command.
    return trip + opened, trip + command, trip + command + ports.POWER_DELAY


def card_startups():
    """Cold start, then one missing MOD_OK sample. Also try a card that never asserts."""
    for card, timeout in product(("ps2", "usb-a"), (False, True)):
        gate = Gates(port=7, card=card)
        # Power verified at 2020 µs. Allow 50 ms from the first high at 2030.
        trip = 3020 if timeout else 67_110
        for t in range(0, trip + 101, 10):
            x = Inputs(code=7, complement=0, power_arm=t == 10, off_checked=t <= 1010,
                       volts=5 if t >= 1020 else 0, reference_ok=t >= 1020,
                       mod_ok=not timeout and t >= 2030 and t != trip, ack_ns=None,
                       signal_arm=t >= 52_030, contact_ok=True, confirm=t >= 67_100)
            power, signals, drive = gate.step(t, x)
            expected = ({7} if 1010 <= t <= trip else set(),
                        {7} if 67_090 <= t < trip else set(),
                        {7} if 67_100 <= t < trip else set())
            if (power, signals, drive) != expected or gate.fault != (t >= trip):
                raise ValueError(f"{card} timeout={timeout} at {t}: {power}, {signals}, {drive}")


def interlocks():
    grant = Inputs()
    power = replace(grant, power_arm=True)
    rise = replace(power, volts=3.3)
    armed = replace(rise, signal_arm=True, reference_ok=True)
    good = replace(armed, contact_ok=True)
    run = replace(good, confirm=True)
    events = (dict(reset=True), dict(loading=True), dict(computer=False), dict(secondary=False),
              dict(fault=True), dict(write=True), dict(version=1), dict(configured=False), dict(valid=False),
              dict(reference_ok=False), dict(contact_ok=False), dict(code=3, complement=4),
              dict(settings_ok=False), dict(reverse=True))
    for event, ack in product(events, (70, None)):
        gate = Gates()
        for t, state in ((0, grant), (10, power), (1010, power), (1020, rise), (2020, armed),
                         (17_021, good), (18_000, run)):
            out = gate.step(t, state)
            expected_power = {1} if t >= 1010 else set()
            expected_signals = {1} if t == 18000 else set()
            if out != (expected_power, expected_signals, expected_signals):
                raise ValueError(f"unsafe power/drive order at {t}: {out}")
        if gate.step(18_100, replace(run, ack_ns=ack, **event)) != ({1}, set(), set()):
            raise ValueError(f"lost physical branch or late signal kill {event}")
        if not gate.fault or gate.supply.phase != "OPEN":
            raise ValueError(f"missed trip {event}")
        for t in (18_110, 20_000, 21_000):
            if any(gate.step(t, run)) or gate.supply.power:
                raise ValueError(f"late isolation or automatic restart {event}")
    for card, host, ack, stuck in product((False, True), (False, True), (70, 800, None), (None, 0, 1)):
        signals, command, opened = release(card, host, ack, stuck)
        if not (signals + ports.DETECT <= 1000 and signals < command and opened + ports.DETECT <= 10000):
            raise ValueError("late isolation")
    # With either order of power loss and return, a stuck command must
    # never reopen a route. Exercise a live, self-powered header too.
    for first, restored in product(("computer", "secondary"), repeat=2):
        gate = Gates(port=5, source=False)
        header = replace(grant, code=5, complement=2, reference_ok=True, volts=3.3)
        gate.step(0, header)
        gate.step(1, replace(header, signal_arm=True))
        active = replace(header, signal_arm=True, confirm=True, contact_ok=True)
        gate.step(15_002, replace(active, confirm=False))
        if gate.step(15_052, active) != (set(), {5}, {5}):
            raise ValueError("self-powered header missing or sourced")
        dead = replace(active, computer=False, secondary=False)
        for t, state in enumerate((replace(active, **{first: False}), dead,
                                   replace(dead, **{restored: True}), active), 15_053):
            if any(gate.step(t, state)):
                raise ValueError("loss or restoration left power, pulls or drive")
    return len(events)


def bridge(commands, removal=50, blank=100):
    """One command (+1, -1 or 0) per ns. Return permitted drive commands."""
    pending, previous, off_at = 0, 0, 0
    for now, command in enumerate(commands):
        if command != previous:
            if pending and now >= pending:
                off_at = now + removal
            pending = now + blank if command else 0
            previous = command
        if pending and now >= pending:
            if now < off_at:
                raise ValueError("driver overlap")
            yield command
        else:
            yield 0


def power_rows():
    for full, usb, dc in product((False, True), (target_power.DEFAULT_USB, target_power.HIGH_USB), (False, True)):
        # Conservative concurrent cold-start reservation, before pin rails.
        host, base = target_power.base_power(full)
        startup = base + 0.10
        start = usb - host - (0 if dc else startup / 0.70)
        run, other = target_power.headroom(3.3, 0, usb_w=usb, dc_w=target_power.DC if dc else 0, full=full)
        spare = f"{target_power.DC-startup/0.8:.3f} / {other:.3f}" if dc else "—"
        allowed = min(start, run, other) >= 0 and (dc or startup <= 3)
        high = usb == target_power.HIGH_USB
        expected = (dc and high) if full else (dc or high)
        if allowed != expected:
            raise ValueError("unexpected startup or running budget")
        yield (f"| {'Full' if full else 'Limited'} | {usb:.3f} | {'yes' if dc else 'no'} | {start:.3f} | "
               f"{run:.3f} | {spare} | {'pass' if allowed else 'refuse'} |")


if __name__ == "__main__":
    card_startups()
    print(f"{interlocks()} faults, 36 release cases and four M2 starts")
    rows = list(power_rows())
    print(*rows, sep="\n")
    if len(rows) != 8 or set(bridge([1]*200 + [-1]*200)) != {-1, 0, 1}:
        sys.exit("missing results")
    if "--check" in sys.argv and (not routes_ok(WII, "Qwiic") or not levels_ok(WII, "Qwiic", 3.3)
                                  or routes_ok(WII + (Route("UIO2", "UIO3", "drain"),), "Qwiic")):
        sys.exit("bad routes")
