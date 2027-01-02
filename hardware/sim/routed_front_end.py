"""Exercise the next-board grant, port gates and shutdown timing.

Behavioural logic and event delays only. The slower source sequencer is
shared with target_power.py. Run with --check to enforce the design limits.
"""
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
    valid: bool = True
    volts: float = 0
    current: float = 0
    reverse: bool = False
    reference_ok: bool = False
    contact_ok: bool = False


class Gates:
    """Hardware permits for one prevalidated, frozen grant.

    Source power and drive have separate edge latches. A fault consumes
    the grant even when the request sticks and the supplies return.
    """
    def __init__(self, port=1, source=True):
        # This fixture uses only a 3.3 V / 50 mA source, no card.
        if port not in range(1, 6) or source and port not in (1, 3, 4):
            raise ValueError("incompatible port")
        self.port = port
        self.supply = target_power.Interlock(3.3, 50) if source else None
        self.valid = self.ready = self.armed = self.drive = False
        self.previous = Inputs()
        self.fault = False
        self.armed_at = None

    def step(self, t, x):
        a, b = ports.banks(x.code, x.complement, self.port, True)
        signal_edge = x.signal_arm and not self.previous.signal_arm
        power_edge = x.power_arm and not self.previous.power_arm
        healthy = (x.computer and x.secondary and not (x.reset or x.loading or x.fault or x.write)
                   and x.configured and x.version == VERSION and x.settings_ok and a & b == {self.port})
        if not self.valid and (not x.off_checked or (x.signal_arm and self.supply)):
            healthy = False
        # One arm pulse per latch per grant. A second edge must not restart
        # the ramp with the old confirmation or keep a sourced target live.
        if (x.power_arm and not self.supply) or (power_edge and self.valid) or (signal_edge and self.armed):
            healthy = False
        if self.supply:
            self.supply.step(t, arm=x.power_arm, inhibit="" if healthy and not self.fault else "INHIBIT",
                             valid=x.valid, volts=x.volts, current=x.current, reverse=x.reverse)
            live = self.supply.phase == "DRIVE"
            healthy = healthy and not self.supply.reason
        else:
            live = x.valid and not x.power_arm
        low, high = (3, 3.6) if self.port == 1 else (1.2, 5.1)
        qualified = live and x.reference_ok and low <= x.volts <= high
        if (not healthy or ((self.armed or signal_edge) and not qualified) or (self.drive and not x.contact_ok)
                or (self.valid and self.supply and self.supply.phase == "OFF")):
            self.fault = True
            self.valid = self.ready = self.armed = False
            self.armed_at = None
        if not self.fault:
            if not (self.valid or x.power_arm or x.signal_arm or x.confirm) and x.off_checked:
                self.ready = True
            grant = power_edge if self.supply else signal_edge
            if self.ready and grant:
                self.valid, self.ready = x.off_checked, False
            if signal_edge:
                self.armed = self.valid and qualified
                self.armed_at = t if self.armed else None
        # Loss of connection dominates the final pulse, even during a ramp.
        connected = self.connected(t, x)
        if not connected:
            self.drive = False
        elif x.confirm and not self.previous.confirm:
            self.drive = True
        self.previous = x
        # Logical permits. Physical power latch holds the original branch
        # through release(), even if the requested port has changed.
        power = a & b if self.supply and self.supply.power and self.valid else set()
        signals = a & b if connected else set()
        return power, signals, signals if self.drive else set()

    def connected(self, t, x):
        return self.armed and x.contact_ok and t - self.armed_at >= 15_051


def release(card, lost_host, ack, stuck):
    """Times from loss to physical isolation in ns. One stage can stick on."""
    trip = ports.HOST_LOSS if lost_host else 0
    gates = ports.GATE + (ports.CARD if card else 0)
    stages = [math.inf if i == stuck else gates + ports.TURN_OFF for i in range(2)]
    opened = min(stages)
    command = ports.power_open(ack)
    # Latches hold the original branch address until the power command.
    return trip + opened, trip + command, trip + command + ports.POWER_DELAY


def interlocks():
    grant = Inputs()
    power = replace(grant, power_arm=True)
    rise = replace(power, volts=3.3)
    armed = replace(rise, signal_arm=True, reference_ok=True)
    run = replace(armed, confirm=True, contact_ok=True)
    events = (dict(reset=True), dict(loading=True), dict(computer=False), dict(secondary=False),
              dict(fault=True), dict(write=True), dict(version=1), dict(configured=False), dict(valid=False),
              dict(reference_ok=False), dict(code=3, complement=4), dict(settings_ok=False), dict(reverse=True))
    for event in events:
        gate = Gates()
        for t, state in ((0, grant), (10, power), (1010, power), (1020, rise), (2020, armed), (18000, run)):
            out = gate.step(t, state)
            expected_power = {1} if t >= 1010 else set()
            expected_signals = {1} if t == 18000 else set()
            if out != (expected_power, expected_signals, expected_signals):
                raise ValueError(f"unsafe power/drive order at {t}: {out}")
        for t, state in ((18100, replace(run, **event)), (18110, run), (20000, run), (21000, run)):
            if any(gate.step(t, state)) or not gate.fault:
                raise ValueError(f"fault or automatic restart {event}")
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
    print(f"{interlocks()} faults and 36 release cases")
    rows = list(power_rows())
    print(*rows, sep="\n")
    if len(rows) != 8 or set(bridge([1]*200 + [-1]*200)) != {-1, 0, 1}:
        sys.exit("missing results")
    if "--check" in sys.argv and (not routes_ok(WII, "Qwiic") or not levels_ok(WII, "Qwiic", 3.3)
                                  or routes_ok(WII + (Route("UIO2", "UIO3", "drain"),), "Qwiic")):
        sys.exit("bad routes")
