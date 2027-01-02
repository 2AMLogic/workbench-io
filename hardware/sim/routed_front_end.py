"""Exercise the next-board grant, port gates and shutdown timing.

Behavioural logic and event delays only. The slower source sequencer is
shared with target_power.py. Run with --check to enforce the design limits.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from itertools import combinations, product
import math
import sys

if __package__:
    from . import ports, target_power
else:
    import ports, target_power


PADS = tuple(prefix + str(i) for prefix in ("UI", "UO", "UIO") for i in range(8))
VERSION = 2
QWIIC_WINDOW = (3.0, 3.6)
LOGIC_WINDOW = (1.2, 5.1)


@dataclass(frozen=True)
class Route:
    pad: str
    cell: str
    mode: str
    rail: float = 0  # follow the live reference
    pull: int = 0
    direction: str = ""  # active-high output enable, also selects receive on a turn
    feedback: str = ""  # physical return decoded from a split M1 endpoint
    load_a: float | None = None  # declared worst external steady load, either polarity
    idle: int | str | None = None  # UIO pad hold (0/1), or the Header TX mark latch

    def command(self, drive, data, detected_low=()):
        """Forward drive after startup and direction settling. None means released."""
        if not drive or self.mode in ("in", "listen") or (self.direction and data.get(self.direction) != 1):
            return None
        if self.mode in ("drain", "sink"):
            return 0 if self.pad in detected_low else None
        return data[self.pad]


WII = (Route("UIO0", "UIO3", "drain", pull=2200), Route("UIO1", "UIO2", "drain", pull=2200))
HEADER_TX = Route("UO0", "UO0", "out", pull=4700, idle="mark")
SDI12 = Route("UO0", "UO0", "out", direction="UO1")
# Locked M1 profiles, one per image map. A single route byte selects the send
# position and the locked entry supplies the return. "listen" keeps that return
# but locks the send off.
PS2 = tuple(Route(f"UIO{i}", f"UIO{i}", "drain", feedback=f"UI{i}") for i in (2, 3))
IBM_AT = tuple(replace(r, pad=pad) for r, pad in zip(PS2, ("UIO0", "UIO7")))
IBM_XT = tuple(replace(r, mode="listen") for r in IBM_AT)
CAN = (Route("UO0", "UO0", "out"), Route("UI0", "UI0", "in"))
MODBUS = (Route("UO0", "UO0", "out"), Route("UO1", "UO1", "out"), Route("UI1", "UI1", "in"))
# The GPIB talker selects the pad low detectors for DAV and EOI, with no return.
GPIB = tuple(Route(p, p, mode) for mode, group in (("out", PADS[8:16]), ("in", PADS[:2]), ("sink", PADS[16:18]))
             for p in group)


def routes_ok(routes, port, profile=None):
    """Check pad capability, physical contact mode and the locked profile.

    M1 always needs a profile. Every pad, destination, mode, direction and
    return must equal its entry, so functions cannot trade places.
    """
    cells = ports.PORTS.get(port, {})
    if port == "M1" and not profile:
        return False
    if profile and (len(routes) != len(profile) or set(routes) != set(profile)):
        return False
    directions = {r.direction for r in routes if r.direction}
    if not directions.issubset(PADS[8:]) or len(directions) > 2:
        return False
    seen, used = set(), set()
    for r in routes:
        if r.pad not in PADS or r.pad in seen or r.pad in directions:
            return False
        # A direction bit is mandatory for turns and optional for a cell send.
        if r.mode == "turn" and not r.direction:
            return False
        if r.direction and r.mode != "turn" and (r.mode != "out" or port == "M1"):
            return False
        positions = {r.cell}
        if port == "M1":
            if r.cell not in PADS or r.rail or r.pull:
                return False
            if r.mode in ("drain", "listen", "sink") and r.cell not in PADS[16:]:
                return False
            # The connector fixes UI as card outputs and UO as card inputs
            # (cards/README.md). Check it even if the profile says otherwise.
            if r.cell in PADS[:8] and r.mode != "in" or r.cell in PADS[8:16] and r.mode != "out":
                return False
            if r.mode in ("drain", "listen"):
                if r.feedback not in PADS[:8]:
                    return False
                positions.add(r.feedback)
            elif r.feedback:
                return False
        elif r.mode not in cells.get(r.cell, ()) or r.feedback:
            return False
        if positions & used:
            return False
        if r.mode not in ("in", "out", "drain", "listen", "sink", "turn"):
            return False
        if (r.mode != "in" and r.pad in PADS[:8]) or (r.mode != "out" and r.pad in PADS[8:16]):
            return False
        if r.rail not in (0, 1.2, 1.8, 2.5, 3.3, 5) or r.pull not in (0, 2200, 4700, 47000):
            return False
        if port == "Qwiic" and r.rail:
            return False
        # UIO pads are inputs until the program enables them. Without a hold a
        # fixed send would pass an undefined level to the target.
        held = r.mode == "out" and r.pad in PADS[16:]
        if r.idle == "mark":
            if port != "Header" or len(routes) != 1 or r != replace(HEADER_TX, rail=r.rail, load_a=r.load_a):
                return False
        elif r.idle not in ((0, 1) if held else (None,)):
            return False
        seen.add(r.pad)
        used.update(positions)
    return bool(used)


def reference_bounds(low, high):
    """Invert the port sense error in target-power.md for a window of readings."""
    # Both channels may err in the same direction by 0.5% of actual V + 26 mV.
    return (low - 0.026) / 1.005, (high + 0.026) / 0.995


def supply_range(rail, low, high):
    """Selector input limits over a window of readings, including upstream feed drop."""
    if rail:
        bottom, top = rail * (1 - ports.BOARD_ERROR), rail * (1 + ports.BOARD_ERROR)
    else:
        bottom, top = reference_bounds(low, high)
    return bottom * (1 - ports.FEED_DROP), top


def levels_ok(routes, port, reference, confirmed=(), sourcing=False):
    """reference is one reading, or the (low, high) window locked in the grant."""
    minimum, maximum = QWIIC_WINDOW if port == "Qwiic" else LOGIC_WINDOW
    if not routes_ok(routes, port) or reference is None:
        return False
    low, high = reference if isinstance(reference, tuple) else (reference, reference)
    ref_min, ref_max = reference_bounds(low, high)
    if not (low <= high and minimum <= ref_min and ref_max <= maximum):
        return False
    for r in routes:
        bottom, top = supply_range(r.rail, low, high)
        if r.rail and (sourcing or top > ref_min and r.cell not in confirmed):
            return False
        if r.mode in ("out", "turn") and not ports.output_load_ok(bottom, top, r.pull, r.load_a):
            return False
    return True


def check_routes():
    if not levels_ok(WII, "Qwiic", 3.3) or routes_ok(WII + (Route("UIO2", "UIO3", "drain"),), "Qwiic"):
        raise ValueError("Qwiic route or collision")
    for port, cell in (("Arm debug", "UIO1"), ("Terminals", "UIO0")):
        if levels_ok([Route("UO1", cell, "out", load_a=0)], port, 3.3):
            raise ValueError(f"push-pull allowed on {port} {cell}")
    tx = replace(SDI12, load_a=0)
    levels = [tx.command(True, {"UO0": word & 1, "UO1": word >> 1}) for word in (0, 3, 2, 0)]
    if not levels_ok([tx], "Terminals", 3.3) or levels != [None, 1, 0, None]:
        raise ValueError("SDI-12 enable or release")
    for profile in (CAN, MODBUS, PS2, IBM_AT, IBM_XT, GPIB):
        if not routes_ok(profile, "M1", profile):
            raise ValueError("M1 profile")
        # Exchange the pads of every two routes under the same profile.
        for a, b in combinations(profile, 2):
            swap = {a: replace(a, pad=b.pad), b: replace(b, pad=a.pad)}
            if routes_ok([swap.get(r, r) for r in profile], "M1", profile):
                raise ValueError(f"exchanged M1 pads {a.pad} and {b.pad}")
    if any(r.command(True, {}, PADS) is not None for r in IBM_XT):
        raise ValueError("IBM XT send not inhibited")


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
    reference_ok: bool = False  # both sense paths meet the locked signal profile
    contact_ok: bool = False  # contact voltage only
    banks: tuple = ("off", "off")  # built-in signal gate returns A and B
    socks: tuple = ("off", "off")  # M2.3 and M2.4 window comparators: off, on or bad
    idle_ok: bool = True  # held pads and CS or TX contacts read their granted idle levels
    present: bool = True
    identity_ok: bool = True
    bias_ok: bool = True
    mod_ok: bool = False
    ack_ns: int | None = ports.GATE  # signal-off feedback delay from local trip


# All qualification times in microseconds.
REFERENCE_STABLE = 50_000  # self-powered, before signal arm
JOIN = 15_000
SETTLE = JOIN + 1
BANK_LIMIT = 2  # from JOIN, independent of the voltage check
CONTACT_CHECK = 50
CONNECT_LIMIT = 25_000
IDLE_STABLE = 50  # after connect, before final confirmation
MOD_ASSERT = 1_000
MOD_STABLE = 50_000
# Microseconds from the socket bank request on a sourcing card.
SOCK_LIMIT = 1_000
SOCK_SETTLE = 50


def bank_transition_ok(previous, levels):
    """While both gates are requested, either can lead but neither may drop."""
    return (isinstance(levels, tuple) and len(levels) == 2
            and all(new == "on" or old == new == "off" for old, new in zip(previous, levels)))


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
        self.window = {1: QWIIC_WINDOW, 7: (4.825, 5.175)}.get(port, LOGIC_WINDOW)
        self.supply = target_power.Interlock(5 if card else 3.3, 50) if source else None
        self.previous = Inputs()
        self.now = -math.inf
        self.fault = False
        self.clear()

    def clear(self):
        self.valid = self.ready = self.armed = self.connected = self.settled = self.drive = False
        self.armed_at = self.contact_since = self.mod_since = self.connected_at = self.socks_since = None
        self.reference_since = self.idle_since = self.confirm_after = None

    def reference_ready(self, t, x):
        """Qualify an external reference while the power branch stays open."""
        low, high = reference_bounds(x.volts, x.volts)
        if not (x.valid and x.reference_ok and self.window[0] <= low <= high <= self.window[1]):
            self.reference_since = None
            return False
        if self.reference_since is None:
            self.reference_since = t
        return t >= self.reference_since + REFERENCE_STABLE

    def card_ready(self, t, x):
        """MOD_OK may first rise after verification. Once high it is a live veto."""
        if self.supply.phase != "DRIVE":
            return False
        if self.mod_since is None:
            deadline = self.supply.since + MOD_ASSERT
            if x.mod_ok and t <= deadline:
                self.mod_since = t
            elif t >= deadline:
                self.fault = True
            return False
        if not x.mod_ok:
            self.fault = True
            return False
        return t >= self.mod_since + MOD_STABLE

    def check_contacts(self, t, good):
        if self.connected:
            if not good:
                self.fault = True
            return
        deadline = self.armed_at + CONNECT_LIMIT
        if t < self.armed_at + SETTLE or not good:
            self.contact_since = None
        elif self.contact_since is None:
            self.contact_since = t
        if self.contact_since is not None and self.contact_since + CONTACT_CHECK <= min(t, deadline):
            self.connected, self.connected_at = True, t
            # A card's socket banks are requested only now.
            self.settled = self.card is None
        elif t >= deadline:
            self.fault = True

    def check_socks(self, t, socks):
        """Both socket returns must turn on, stay on and settle before any drive."""
        if not bank_transition_ok(self.previous.socks, socks):
            self.fault = True
            return
        if self.settled:
            return
        deadline = self.connected_at + SOCK_LIMIT
        if socks == ("on", "on"):
            if self.socks_since is None:
                self.socks_since = t
            self.settled = self.socks_since + SOCK_SETTLE <= min(t, deadline)
        if not self.settled and t >= deadline:
            self.fault = True

    def check_idle(self, t, good):
        """Time held pads and select independently of contact and socket feedback."""
        if not good:
            self.idle_since = self.confirm_after = None
        elif self.idle_since is None:
            self.idle_since = t
        elif self.settled and self.confirm_after is None and t >= self.idle_since + IDLE_STABLE:
            self.confirm_after = t

    def banks_ok(self, t, banks):
        """Built-in gates stay off until JOIN, then each must follow and hold."""
        if self.card or not self.armed or t < self.armed_at + JOIN:
            return banks == ("off", "off")
        if t >= self.armed_at + JOIN + BANK_LIMIT:
            return banks == ("on", "on")
        return bank_transition_ok(self.previous.banks, banks)

    def healthy(self, t, x, selected):
        if not (x.computer and x.secondary and x.configured and x.version == VERSION
                and x.settings_ok and selected == {self.port}):
            return False
        if x.reset or x.loading or x.fault or x.write or not self.banks_ok(t, x.banks):
            return False
        if self.card:
            if not (x.present and x.identity_ok and x.bias_ok):
                return False
            # Both socket banks must prove off until connect requests them.
            if not self.connected and x.socks != ("off", "off"):
                return False
            # A stuck-high return cannot authorize power. Assert only once
            # the grade and voltage have passed the complete VERIFY interval.
            if x.mod_ok and (self.supply.phase != "DRIVE" or not x.reference_ok):
                return False
        # Require actual off feedback up to and including the closing sample.
        if not self.valid or (self.supply and self.supply.phase == "CHECK"):
            return x.off_checked
        return True

    def deadlines(self):
        """Timers that can change state without an input edge."""
        if self.supply:
            yield from self.supply.deadlines()
            if self.card and self.supply.phase == "DRIVE" and self.mod_since is None:
                yield self.supply.since + MOD_ASSERT
        if self.armed and not self.connected:
            yield self.armed_at + SETTLE
            if not self.card:
                yield self.armed_at + JOIN + BANK_LIMIT
            yield self.armed_at + CONNECT_LIMIT
            if self.contact_since is not None:
                yield self.contact_since + CONTACT_CHECK
        if self.connected and not self.settled:
            yield self.connected_at + SOCK_LIMIT
            if self.socks_since is not None:
                yield self.socks_since + SOCK_SETTLE
        if self.idle_since is not None and self.confirm_after is None:
            yield self.idle_since + IDLE_STABLE

    def step(self, t, x):
        """Advance to t (µs). Return powered branches, signal permits and drive permits."""
        if not math.isfinite(t) or t < self.now:
            raise ValueError("events must be in time order")
        # An input at the exact deadline participates in that check. Earlier
        # deadlines see the previous inputs and may start or cancel other timers.
        while True:
            due = min((d for d in self.deadlines() if d > self.now), default=math.inf)
            if due >= t:
                return self._step(t, x)
            self._step(due, self.previous)

    def _step(self, t, x):
        self.now = t
        a, b = ports.banks(x.code, x.complement, self.port, True)
        signal_edge = x.signal_arm and not self.previous.signal_arm
        power_edge = x.power_arm and not self.previous.power_arm
        repeated = (power_edge and self.valid) or (signal_edge and self.armed)
        premature = self.supply and x.signal_arm and self.supply.phase not in ("VERIFY", "DRIVE")
        if repeated or premature or (x.power_arm and not self.supply) or not self.healthy(t, x, a & b):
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
            live = self.reference_ready(t, x)
        self.ready = not (self.fault or self.valid or x.power_arm or x.signal_arm or x.confirm)

        if self.card and not self.fault:
            live = self.card_ready(t, x)
        low, high = self.window
        if self.armed or signal_edge:
            if not (self.valid and live and x.reference_ok and low <= x.volts <= high):
                self.fault = True
            elif signal_edge:
                self.armed, self.armed_at = True, t
        if self.connected and self.card:
            self.check_socks(t, x.socks)
        if self.armed:
            self.check_contacts(t, x.contact_ok and (self.card is not None or x.banks == ("on", "on")))
        if self.connected and not self.drive:
            self.check_idle(t, x.idle_ok)

        if self.fault:
            self.clear()
            # A signal or module veto reaches the power latch on this very
            # event, even if it followed a supply state change at the same t.
            if self.supply and not self.supply.reason:
                self.supply.trip(t, "INHIBIT")
        elif (self.confirm_after is not None and t > self.confirm_after
              and x.confirm and not self.previous.confirm):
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
    """Cold starts of both sourcing cards, each ended by one fault.

    Power verifies at 2020 µs, MOD_OK rises at 2030 and contacts pass at 67,081,
    which first requests the socket banks. Both read on from 67,100 and settle
    at 67,150. Confirmation is held too early, then pulsed again at 67,170.
    """
    on, off = "on", "off"
    faults = {  # trip time, then what differs from that time on
        "no MOD_OK": (3_020, {}), "MOD_OK lost": (67_310, dict(mod_ok=False)),
        "no bank on": (68_081, {}), "one bank on": (68_081, {}),
        "bank on early": (67_050, dict(socks=(on, off))), "bad level": (67_120, dict(socks=("bad", on))),
        "lost while settling": (67_140, dict(socks=(on, off))), "bank lost": (67_310, dict(socks=(off, on))),
        "open return": (67_310, dict(socks=(on, "bad")))}
    for card, (name, (trip, change)) in product(("ps2", "usb-a"), faults.items()):
        gate = Gates(port=7, card=card)
        replies = {"no bank on": (off, off), "one bank on": (on, off)}.get(name, (on, on))
        drives = replies == (on, on) and trip > 67_170
        for t in range(0, trip + 101, 10):
            x = Inputs(code=7, complement=0, power_arm=t == 10, off_checked=t <= 1010,
                       volts=5 if t >= 1020 else 0, reference_ok=t >= 1020,
                       mod_ok=name != "no MOD_OK" and t >= 2030, ack_ns=None,
                       socks=replies if t >= 67_100 else (off, off),
                       signal_arm=t >= 52_030, contact_ok=True, confirm=t >= 67_090 and t != 67_160)
            # A stuck command and restored feedback must not restart anything.
            power, signals, drive = gate.step(t, replace(x, **change) if t == trip else x)
            expected = ({7} if 1010 <= t < trip + 9.7 else set(),
                        {7} if 67_081 <= t < trip else set(),
                        {7} if drives and 67_170 <= t < trip else set())
            if (power, signals, drive) != expected or gate.fault != (t >= trip):
                raise ValueError(f"{card} {name} at {t}: {power}, {signals}, {drive}")
    return 2 * len(faults)


def spi_start(mode, select=None, clock=None):
    """(CS, SCLK) at the contact from confirmation to the first select.

    spi_mode0..3.asm at firmware/emulator.sha write the idle image, then
    enable the pads in their fourth instruction, at least 13 cycles before CS
    falls. Until then each pad follows its hold, or reads either way without
    one. The two lanes can change in either order. Yield one trace per case.
    """
    idle = (1, mode >> 1)  # CPOL
    for floating, order in product(product((0, 1), repeat=2), ((0, 1), (1, 0))):
        levels = [f if hold is None else hold for hold, f in zip((select, clock), floating)]
        trace = [tuple(levels)]
        for lane in order:
            levels[lane] = idle[lane]
            trace.append(tuple(levels))
        yield trace


def quiet_start(mode, **holds):
    """Target stays unselected with SCLK at CPOL throughout the handoff."""
    return all(state == (1, mode >> 1) for trace in spi_start(mode, **holds) for state in trace)


def spi_starts():
    for mode in range(4):
        polarity = mode >> 1
        if not quiet_start(mode, select=1, clock=polarity):
            raise ValueError(f"SPI mode {mode} handoff")
        for holds in ({}, dict(select=1), dict(clock=polarity), dict(select=1, clock=1 - polarity)):
            if quiet_start(mode, **holds):
                raise ValueError(f"missed floating or wrong SPI hold, mode {mode}: {holds}")
    # Unheld pads can clock a selected target when CPOL is high.
    if not any(a[0] == b[0] == 0 and a[1] != b[1] for trace in spi_start(2) for a, b in zip(trace, trace[1:])):
        raise ValueError("missing SPI startup clock control")
    # 2.2 kohm up or 10 kohm down, 1%, against 30 uA of pad and input leakage.
    # Logic levels at the isolator are 0.7 and 0.3 VCC, SLLSER1H p7.
    high = 1 - 2222 * ports.PAD_LEAK / 3.15
    low = 10_100 * ports.PAD_LEAK / 3.15
    if high < 0.7 or low > 0.3:
        raise ValueError("pad hold level")
    return f"SPI pad holds: high {high:.2f}, low {low:.2f} of supply"


class HeaderTx:
    """Hold the contact high through reset-low UO0. Clear on loss of drive."""

    def __init__(self):
        self.mark_seen = False

    def step(self, drive, uo0):
        if not drive:
            self.mark_seen = False
            return None  # high impedance, subject to the separate contact pull
        if uo0 == 1:
            self.mark_seen = True
        return uo0 if self.mark_seen else 1


# Pinned TX images: core period (ns), instruction writing the first high,
# cycles from that high to START, cycles per bit.
UART_TIMING = {"uart_tx": (40, 2, 260, 50), "uart_tx_115200": (20, 3, 872, 434),
               "uart_tx_9600": (20, 3, 10418, 5208)}


def uart_start(image, pause):
    """Yield (ns from confirmation, raw UO0, Header TX) through the first stop bit."""
    cycle, instruction, idle, bit = UART_TIMING[image]
    # First rising edge half a cycle after clock start, then one fetch cycle.
    mark = pause + cycle // 2 + instruction * cycle
    start = mark + idle * cycle
    tx = HeaderTx()
    yield 0, 0, tx.step(True, 0)
    yield mark, 1, tx.step(True, 1)
    frame = [0] + [(0x5A >> i) & 1 for i in range(8)] + [1]
    for i, level in enumerate(frame):
        yield start + i * bit * cycle, level, tx.step(True, level)


def uart_starts():
    pauses = (0, 1_000, 4_000, 20_000, 250_000)
    for image, pause in product(UART_TIMING, pauses):
        trace = list(uart_start(image, pause))
        if len(trace) != 12 or trace[0] != (0, 0, 1) or any(raw != tx for _, raw, tx in trace[1:]):
            raise ValueError(f"Header TX startup: {image} after {pause} ns")
    return len(UART_TIMING) * len(pauses)


def interlocks():
    grant = Inputs()
    power = replace(grant, power_arm=True)
    rise = replace(power, volts=3.3)
    armed = replace(rise, signal_arm=True, reference_ok=True)
    good = replace(armed, contact_ok=True, banks=("on", "on"))
    run = replace(good, confirm=True)
    events = (dict(reset=True), dict(loading=True), dict(computer=False), dict(secondary=False),
              dict(fault=True), dict(write=True), dict(version=1), dict(configured=False), dict(valid=False),
              dict(reference_ok=False), dict(contact_ok=False), dict(code=3, complement=4),
              dict(settings_ok=False), dict(reverse=True), dict(banks=("off", "on")), dict(banks=("on", "off")))
    for event, ack in product(events, (70, None)):
        gate = Gates()
        for t, state in ((0, grant), (10, power), (1010, power), (1020, rise), (2020, armed),
                         (17_021, good), (17_071, good), (17_121, good), (18_000, run)):
            out = gate.step(t, state)
            expected_power = {1} if t >= 1010 else set()
            expected_signals = {1} if t >= 17_071 else set()
            if out != (expected_power, expected_signals, {1} if t == 18_000 else set()):
                raise ValueError(f"unsafe power/drive order at {t}: {out}")
        if gate.step(18_100, replace(run, ack_ns=ack, **event)) != ({1}, set(), set()):
            raise ValueError(f"lost physical branch or late signal kill {event}")
        if not gate.fault or gate.supply.phase != "OPEN":
            raise ValueError(f"missed trip {event}")
        for t in (18_110, 20_000, 21_000):
            if any(gate.step(t, run)) or gate.supply.power:
                raise ValueError(f"late isolation or automatic restart {event}")
    # No observation at the gate deadline. Late feedback cannot revive the run.
    gate = Gates()
    for t, state in ((0, grant), (10, power), (1020, rise), (2020, armed),
                     (17_021, replace(good, banks=("on", "off"), ack_ns=None))):
        gate.step(t, state)
    if any(gate.step(17_121, good)) or not gate.fault or gate.supply.isolate_at != 17_031.7:
        raise ValueError("missed built-in bank deadline")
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
        gate.step(50_000, replace(header, signal_arm=True))
        active = replace(header, signal_arm=True, confirm=True, contact_ok=True, banks=("on", "on"))
        good = replace(active, confirm=False)
        gate.step(65_001, good)
        for t in (65_051, 65_101):
            if gate.step(t, good) != (set(), {5}, set()):
                raise ValueError("self-powered header missing or sourced")
        if gate.step(65_102, active)[2] != {5}:
            raise ValueError("self-powered header not confirmed")
        dead = replace(active, computer=False, secondary=False)
        for t, state in enumerate((replace(active, **{first: False}), dead,
                                   replace(dead, **{restored: True}), active), 65_103):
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
    print(f"{interlocks()} faults, 36 release cases and {card_startups()} M2 starts")
    print(spi_starts())
    print(f"{uart_starts()} Header UART starts")
    rows = list(power_rows())
    print(*rows, sep="\n")
    if len(rows) != 8 or set(bridge([1]*200 + [-1]*200)) != {-1, 0, 1}:
        sys.exit("missing results")
    if "--check" in sys.argv:
        check_routes()
