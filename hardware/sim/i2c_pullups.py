"""Proposed isolated I2C branch, in V, ohms, A, pF and ns. See docs/i2c-pullups.md.

This is a design study. It deliberately does not describe the fitted netlist.
Run pullup_study.py --check for the complete experiment, including SWD.
"""
import math
from dataclasses import dataclass
from itertools import product

if __package__:
    from . import two_way_path as board
else:
    import two_way_path as board


OFF, WEAK, STRONG = "off", "weak", "strong"
PULL = {OFF: math.inf, WEAK: 2320, STRONG: 1820}
DIV = 2 * 49900
DOWN, UP, HOLD = 2210, 8200, 330
RON = 4.5                           # TMUX1511
TOL = 0.001                         # divider, probes and operating pulls
SERIES = 120
CONTACT_R = .5                      # relay contact acceptance ceiling
RMIN, RMAX = SERIES * .99, SERIES * 1.01 + CONTACT_R
LEAK = 25e-6                        # total on A, including the target, either sign
CAP_A = 115                         # including 60 pF outside
CAP_B = 70                          # emulator and B port
LOW, HIGH = 1.71, 5.42
MID = 3.6
RAILS = sorted(set(board.T_VT) | {math.nextafter(1.82, 2), 2, math.nextafter(2, 3),
                                   3, math.nextafter(3, 4), MID, math.nextafter(MID, 4)})


def bands(target):
    """Actual parallel external resistance per wire, including its tolerances."""
    if target <= 3:
        yield OFF, 1500 if target <= 2 else 1800, 2300
    elif target <= MID:
        yield OFF, 2000, 2450
    yield WEAK, 3300 if target <= MID else 6000, 13000
    yield STRONG, 15000, math.inf


def loaded(target):
    return target - board.F2_R1_MAX * (.010 if target <= 1.82 else .017)


@dataclass(frozen=True)
class Readings:
    idle: float
    down: float
    up: float


def sample(target, external, vt=None, leak=0, held=False):
    """Settled divider voltages referred to port A. A held line is shorted at J3."""
    vt = target if vt is None else vt
    g = 1 / SERIES if held else 1 / (SERIES + external)
    source = leak + (0 if held else g * target)
    load = g + 1 / DIV
    return Readings(max(0, source / load), max(0, source / (load + 1 / (DOWN + 2))),
                    max(0, (source + vt / (UP + 2)) / (load + 1 / (UP + 2))))


def bounds(v):
    """ADC acceptance budget |indicated - actual| <= 1% actual + 3 mV."""
    return max(0, (v - .003) / 1.01), (v + .003) / .99


def resistance(target, down):
    """Invert (T - A) / (Rext + Rs) = A / Rdiv + A / Rtest - Ileak.

    Use opposite extremes of every error. A zero or negative minimum current
    cannot distinguish a very large resistance from an open circuit.
    """
    tl, th = bounds(target)
    al, ah = bounds(down)
    imin = al * (1 / (DIV * (1 + TOL)) + 1 / (DOWN * (1 + TOL) + RON)) - LEAK
    imax = ah * (1 / (DIV * (1 - TOL)) + 1 / (DOWN * (1 - TOL))) + LEAK
    return max(0, (tl - ah) / imax - RMAX), math.inf if imin <= 0 else (th - al) / imin - RMIN


def consistent(tl, th, lo, hi, reading, probe):
    """A passive line must also explain the idle and weak-up observations."""
    possible = []
    for sign, path in product((-1, 1), (lo + RMIN, hi + RMAX)):
        t = tl if sign < 0 else th
        vt = tl - .017 * board.F2_R1_MAX if sign < 0 else th
        g = 0 if not probe else 1 / (UP * (1 - sign * TOL) + (RON if sign < 0 else 0))
        current = t / path + vt * g + sign * LEAK
        possible.append(current / (1 / path + g + 1 / (DIV * (1 + sign * TOL))))
    return reading[0] <= max(possible) and reading[1] >= min(possible)


def classify(target, readings):
    """Fail closed. Even a reading near a supply boundary must fit both bands."""
    if not all(math.isfinite(x) and 0 <= x <= HIGH + .1
               for x in (target, readings.idle, readings.down, readings.up)):
        return "invalid"
    tl, th = bounds(target)
    if tl < LOW or th > HIGH:
        return "supply"
    idle, down, up = map(bounds, (readings.idle, readings.down, readings.up))
    if up[1] <= .3 * tl:
        return "held low"
    if up[0] < .7 * th or down[0] > idle[1] or max(idle[0], up[0]) > th + .1:
        return "ambiguous"
    lo, hi = resistance(target, readings.down)
    # An idle low must behave as an open circuit with both probes.
    if idle[0] < .7 * th and not (idle[1] <= .3 * tl and hi == math.inf):
        return "ambiguous"
    if not (consistent(tl, th, lo, hi, idle, False) and consistent(tl, th, lo, hi, up, True)):
        return "ambiguous"
    # Each endpoint of a band's resistance window is nondecreasing in T.
    # Off disappears above MID. Intersect the two sets of safe settings.
    def fits(t):
        return {mode for mode, lower, upper in bands(t) if lower <= lo <= hi <= upper}

    choices = fits(tl) & fits(th)
    return choices.pop() if len(choices) == 1 else "unsupported"


def select(target, scl, sda):
    """Commit neither setting if either line fails."""
    modes = classify(target, scl), classify(target, sda)
    return modes if all(mode in PULL for mode in modes) else None


def vol(target):
    return .2 * target if target <= 2 else .4


def sink(target, mode, external, clamp=.4):
    """Upper bound at the J3 clamp. No credit for shunts, switch drop or F2."""
    return LEAK + (target - clamp) * (1 / external + 1 / (PULL[mode] * (1 - TOL) + RMIN))


def current_ok(target, mode, external):
    return (sink(target, mode, external) <= .003
            and sink(target, mode, external, vol(target)) <= (.002 if target <= 2 else .003))


def rise(supply, high, tau_ns):
    """Time from 30% to 70% on an exponential toward high."""
    if high <= .7 * supply:
        return math.inf
    return tau_ns * math.log((high - .3 * supply) / (high - .7 * supply))


def held_scl(target, mode, external):
    """Upper bound at J3 while SDA is tested or the operating pulls start.

    Maximise the leakage contribution separately, at the high-impedance
    end of the band, by allowing all of it through the hold and series path.
    """
    hold = HOLD * 1.01 + RON
    g = 1 / (external + RMAX) + 1 / (PULL[mode] * (1 - TOL))
    a = target * g / (g + 1 / hold)
    return a + (target - a) * RMAX / (external + RMAX) + LEAK * (hold + RMAX)


def i2c(target, vt, main, icepi, mode, external, cap=CAP_A):
    """Bound either release, putting all C behind the series resistance.

    Use the lower final voltage for timing, higher for the absolute maxima.
    Both segments must rise even if the receiver is on the other segment.
    """
    emulator = board.ICEPI_V if icepi else main
    ga = 1 / (PULL[mode] * (1 + TOL) + RON + RMAX)
    gx = 1 / (external + RMAX)
    # During a rising edge the ADC divider midpoint could still be at zero.
    ra = 1 / (ga + gx + 2 / (DIV * (1 - TOL)))
    high_a = (vt * ga + target * gx - LEAK) * ra
    # D4 blocks reverse current. Use 0.45 V forward drop and add a B-side bleed.
    rb = 1 / (1 / 2222 + 1 / 81180)
    high_b = ((main - .45) / 2222 - LEAK) * rb
    a_ns = rise(target, high_a, cap * ra / 1000)
    b_ns = rise(max(main, emulator), high_b, CAP_B * rb / 1000)

    # Worst low at the other end of the 120 ohm guard, in each direction.
    send = .2 + (target - .2) * RMAX / (external + RMAX) + LEAK * RMAX
    reply = vol(target) + sink(target, mode, math.inf, vol(target)) * RMAX
    b_current = main / 2178 + LEAK
    b_driver = b_current * (50 + CONTACT_R)
    b_offset = .60 + b_current * CONTACT_R
    levels = (send <= vol(target) and reply <= .3 * vt and b_driver <= .4
              and held_scl(target, mode, external) <= .3 * target
              and b_offset <= .3 * min(main, emulator) and high_a >= .7 * target
              and high_b >= .7 * max(main, emulator))
    # At the positive leakage corner, the 82k bleed alone sinks more than
    # LEAK at U3. On A give no credit for the divider or the lower VT rail.
    tmax = target + LEAK * min(PULL[mode] * (1 + TOL) + RON + RMAX, external + RMAX)
    edges = {"rise": max(a_ns, b_ns), "emax": main, "tmax": tmax}
    ok = all(board.within_limits(drive, target, dict(edges, low=low), vt)
             for drive, low in (("od_send", send), ("od_reply", b_offset)))
    return a_ns, b_ns, send, reply, tmax <= 5.5 and levels and ok and current_ok(target, mode, external)


def sweep():
    for t in RAILS:
        for mode, low, high in bands(t):
            for r, vt, main, icepi in product((low, high), (t, loaded(t)), board.MAIN_V, (False, True)):
                yield t, vt, main, icepi, mode, r
