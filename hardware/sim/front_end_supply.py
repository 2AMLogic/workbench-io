#!/usr/bin/env python3
"""Check supply switches and reproduce the old USB-isolated comparison (docs/front-end.md). Arithmetic and ideal RC
steps only, no circuit simulation.

  front_end_supply.py --check    exit 1 if a limit is missed

Converter efficiencies and load currents are assumptions. Nothing here has been built or measured.
"""
import math, sys

LOW_MAX, HIGH_MIN, HIGH_MAX = 5.313, 10.79, 25.45       # V, edges of the two supply ranges with 1% trip error
LOADS = {"main": 100, "io": 60, "isolator": 16, "cells": 110, "misc": 24, "lights": 90, "module": 100, "daughterboard": 300}
V3_MAX = 3.45                                           # V, top of the supervised 3V3_I range
RAIL_DRAW, RAIL_EFF = 0.200, 0.75                       # W taken from 3V3_I for board rails on USB, and assumed efficiency
bad = []


def need(ok, what):
    if not ok:
        bad.append(what)


print("Supply switches")
r_hi, r_lo, r_bus = 2200 * 1.01, 1000 * 1.01 + 4, 100 * 1.01 + 4  # discharge of HA and HB, of VL, and of a selector source
c_lo, c_bus = 1.2e-6, 10e-6                             # largest capacitance on VL, HA and HB, and on a selector source
t_hi = 496.7e3 * 1.001 * 1e-9 * math.log(HIGH_MAX / 0.5) * 1e3  # VH, 1 nF at most, through its own reference divider
t_rail = r_hi * c_lo * math.log(HIGH_MAX / 0.5) * 1e3
t_lo = r_lo * c_lo * math.log(LOW_MAX / 0.5) * 1e3
p_dis = HIGH_MAX ** 2 / (2200 * 0.99)
print(f"  VH discharge {t_hi:.1f} ms.  VL discharge {t_lo:.1f} ms.  HA and HB discharge {t_rail:.1f} ms, {p_dis:.2f} W peak")
need(t_hi < 10 and t_lo < 10 and t_rail < 20 and p_dis < 0.5, "discharge")
n_min, n_max = 12 * 0.95 - LOW_MAX, 12 * 1.05 + 0.3     # N-channel pull-up pair, gate on a 12 V +-5% rail
p_min, p_max = (HIGH_MIN - 0.5) * 0.99 / 2, HIGH_MAX * 1.01 / 2  # P-channel, gate at half the supply, after one diode
print(f"  N-channel gate drive {n_min:.2f} to {n_max:.1f} V.  P-channel gate drive {p_min:.2f} to {p_max:.1f} V")
need(n_min >= 5 and n_max <= 20 and p_min >= 5 and p_max <= 20, "gate drive")
lift = (HIGH_MAX - LOW_MAX) / (2200 * 0.99) * 20e-6 / 0.8e-6   # foreign voltage through an on pull-up until the trip
print(f"  VL rises {lift:.2f} V in 20 us with {HIGH_MAX} V on the contact, to {LOW_MAX + lift:.2f} V")
need(LOW_MAX + lift < 5.32 + 0.5, "VL above the selector's limit")
drop = (2 * 4 + 9) / 2200 + 0.001
need(drop < 0.01, "pull-up tolerance")


def power_loss(fall, start, r, c, hold=True):
    """The selector's feed falls linearly from 5.32 V to zero in `fall` s, while a node on its pins discharges through r.

    Returns the largest node voltage above the selector's supply, when that first passes 0.5 V, and the node at 1 ms.
    With `hold`, a reverse block and 30 uF loaded by 1 mA keep the supply up. The discharge starts 20 us after the feed
    passes the lowest 5.2 V trip. Without it, the supply is the feed and the discharge works from the start.
    """
    dt, t, node, supply, trip, worst, crossed, at_1ms = 1e-6, 0.0, start, 5.32, None, 0.0, None, None
    while node > 0.5:
        feed = max(0.0, 5.32 * (1 - t / fall)) if fall else 0.0
        supply = max(feed, supply - 1e-3 / 30e-6 * dt) if hold else feed
        if trip is None and feed < 5.2 * 0.99:
            trip = t
        if not hold or (trip is not None and t >= trip + 20e-6):
            node -= node / (r * c) * dt
        t += dt
        worst = max(worst, node - supply)
        if crossed is None and node - supply > 0.5:
            crossed = t
        if at_1ms is None and t >= 1e-3:
            at_1ms = node
    return worst, crossed, at_1ms


print("Power loss, selector pins against the selector's own supply")
_, crossed, left = power_loss(1e-3, 5.0, 1 / (1 / 2231 + 1 / 610e3), c_lo, hold=False)
print(f"  without hold-up: over the 0.5 V limit after {crossed * 1e3:.2f} ms, {left:.2f} V left at 1 ms")
need(crossed is not None, "the power-loss check misses a supply without hold-up")
worst = max(power_loss(fall, start, r, c)[0] for fall in (0, 1e-4, 1e-3, 1e-2, 1e-1, 1)
            for start, r, c in ((LOW_MAX + lift, r_lo, c_lo), (LOW_MAX, r_bus, c_bus)))
t_bus = r_bus * c_bus * math.log(LOW_MAX / 0.5) * 1e3
print(f"  with hold-up: at most {worst:.2f} V above it, for feeds that fall in 0 to 1 s. Sources empty in {t_bus:.1f} ms")
need(worst < 0.45, "selector pins during power loss")
need(24 * 2.7e-6 < 1e-3, "hold-up load")              # SCDS389C p6


def connect(bus, rail, gated=True, later=None):
    """Arm at 0, ramp the pin supply in 10 ms, stop at 30 ms. Returns when the contact connects and when a fault latches, in ms.

    The contact idles at `bus` through 4.7k against the cell's divider, and changes to `later` at 20 ms. Without `gated`
    the too-high trip watches from arming.
    """
    supply, divider_r = rail * 0.99, 940e3 if rail <= 5.5 else 522.3e3
    level = lambda volts: volts * divider_r / (divider_r + 4700)
    connected, over, calm = None, 0, 0
    for us in range(40000):
        on = us < 30000
        node = supply * min(us / 10000, 1) if on else supply * math.exp(-(us - 30000) / (r_lo * c_lo * 1e6))
        limit = 1.25 * node + 0.3
        high = level(later if later and us >= 20000 else bus) > (min(limit, 5.6 * 0.99) if rail <= 5.5 else limit)
        if on and us >= 15000 and connected is None:    # settled: the contact must be below the limit for 50 us
            calm = 0 if high else calm + 1
            connected = us / 1e3 if calm >= 50 else None
        watching = on and (connected is not None or not gated)
        over = over + 1 if high and watching else 0
        if over >= 2:
            return connected, us / 1e3
    return connected, None


print("Connecting a contact")
level = 3.3 * 940 / 944.7
above = (level - 0.3) / (1.25 * 3.3) * 10
print(f"  a 3.3 V bus idles at {level:.3f} V, above the too-high limit for {above:.2f} ms of a 10 ms ramp")
need(connect(3.3, 3.3, gated=False)[1] is not None, "the ramp check misses a trip that watches from arming")
for rail in (1.2, 1.8, 2.5, 3.3, 5.0, LOW_MAX, 11.5, 23.0):
    joined, fault = connect(rail, rail)
    need(joined is not None and fault is None, f"idle bus at {rail} V")
for bus, rail in ((24, 3.3), (24, 5.0), (24, 11.5), (5.0, 1.8)):
    need(connect(bus, rail) == (None, None), f"{bus} V on a {rail} V pin connects or latches before connecting")
joined, fault = connect(3.3, 3.3, later=24)
need(joined is not None and fault is not None and 20 <= fault < 20.01, "24 V arriving after connecting")
print(f"  idle buses at every supply connect after {joined:.2f} ms without a fault. 24 V before that never connects, "
      f"and after it trips")
settings = 48 + 4 + 24 + 4 + 2 + 16  # pins, run, routes, version, port, card profile
frame, reply = 1 + settings, 4 + settings
print(f"  largest install {frame} bytes, its readback {reply} bytes, of 128")
need(max(frame, reply) <= 128, "setup frame")

print("Historical comparison only (no pin isolation, no port switches). Do not use for grants.")
print("Power on USB, worst case at 3.45 V")
default = 4.5 * 0.43 * 0.70
full = min(4.5 * 1.0 * 0.70, 3.15 * 1.0, 3.0)
base = sum(LOADS[k] for k in ("main", "io", "isolator", "cells", "misc"))
spare = math.floor(default / V3_MAX * 1e3) - base - 20
total = sum(LOADS.values())
reserve = full - total * V3_MAX / 1e3 - RAIL_DRAW
print(f"  default current: {default:.3f} W, {default / V3_MAX * 1e3:.0f} mA. Base {base} mA, dim lights 20 mA, {spare} mA left")
print(f"  1.5 A or more: {full:.3f} W. Loads {total} mA, {total * V3_MAX / 1e3:.3f} W, rails {RAIL_DRAW:.3f} W, reserve {reserve:.3f} W")
need(spare > 0 and reserve > 0, "USB budget")
need(0.475 + 0.025 <= 0.5, "default current limit")
start_in = 0.100 - 0.025                                # A for the converter before configuration (USB 2.0 Table 7-7)
start, first = 4.5 * start_in * 0.70 / V3_MAX * 1e3, LOADS["main"] + LOADS["isolator"]
print(f"  before configuration: {start:.1f} mA at most, and the main controller and isolator need {first} mA")
need(start < first, "default current could start the board: update the document")
out = RAIL_DRAW * RAIL_EFF
print(f"  board rails: {out / 5.6 * 1e3:.0f} mA at 5 or 3.3 V, {RAIL_DRAW / V3_MAX * 1e3:.0f} mA at 2.5 V or less, "
      f"{out / 11.615 * 1e3:.0f} mA at 11.5 V, {out / 23.23 * 1e3:.1f} mA at 23 V")

V = 23.23                                               # V, the 23 V rail 1% high
extra = V * V * (1 / 522.3e3 + 1 / 492.7e3 + 1 / 200e3)  # both input dividers and the rail select's gate divider
low = V * V / (4700 * 0.99) + V * V / 200e3 + extra     # held low through the pull-up, with the pull-up's gate divider
high = V * V / (4400 * 0.99) + extra                    # driven high, through the 2.2k + 2.2k gate divider. Load comes on top
print(f"  one pin on 23 V: {low:.3f} W held low through 4.7k, {high:.3f} W driven high, of {out:.3f} W")
need(max(low, high) < out < 2 * min(low, high), "one 23 V pin on USB")

print("Power with the 24 V DC input")
every = 24 * max(low, high)
target = 5.25 * 0.5                                     # W, the target supply at 5 V + 5%
load = (total * V3_MAX / 1e3 + 5.6 * 0.7 + 3.5 + target) / 0.80 + 25.2 * 0.25
source = 22.8 * 1.1
print(f"  all 24 pins driven high: {every:.2f} W of 3.5 W.  Input {load:.1f} W of {source:.1f} W")
need(every <= 3.5 and load <= source, "DC budget")

print("Speed, from the SN74LXC1T45's largest delays at 85 C (SCES934A p13) and 10 ns for each pass through the direct logic")
LOGIC, FLIGHT, TARGET, CAPTURE, LOAD = 10, 5, 20, 10, 2  # ns, assumed as in docs/parts.md. LOAD is for 46 pF at the emulator
edge = 1.204 * 230 * 70e-12 * 1e9                       # 220 ohm and the series FET into 70 pF, to 70%
pull = 1.204 * 2222 * 70e-12 * 1e9                      # a pull-up edge on the contact
COMP, RETURN = 55, 84                                   # ns, comparator, and the emulator pin's rise to 2.0 V


def divider(wait, cycles):
    """Smallest divider of 150 MHz that leaves `wait` ns plus a 5% reserve in this many emulator cycles."""
    return math.ceil(wait / 0.95 / cycles * 150 / 1e3)


# Emulator cycles from SWDIO to the clock edge, from the clock edge to the sample, per data bit, and per line-reset clock
IMAGES = {"probe": (2, 2, 9, 4), "request": (1, 5, 16, 4)}  # swd_probe.asm, and swd_txn.asm as host_txn.py fills it
send_swd = COMP + 2 * LOGIC + pull + TARGET             # SWDIO rises through 2.2k and is set up before SWCLK
fall = 100 / 0.4 * 0.7                                  # ns, a sink edge of 100 ns from 70% to 30%, from the top to 30%
need(fall <= pull, "a falling SWDIO is slower than a rising one")
for rail, out_ns, in_ns in ((1.2, 57, 34), (1.8, 18, 16), (3.3, 13, 13), (5.0, 12, 12)):
    send = LOGIC + out_ns + edge
    reply = send + TARGET + in_ns + LOAD + LOGIC + CAPTURE + FLIGHT
    spi, jtag = divider(reply, 2), divider(reply, 4)
    swd = []
    for setup, sample, bit, reset in IMAGES.values():
        wire = max(divider(send_swd, setup), divider(send + TARGET + COMP + LOGIC + RETURN + CAPTURE + FLIGHT, sample))
        swd += [150 / wire, 150 / wire / bit, 150 / wire / reset]
    print(f"  {rail} V: reply {reply:.0f} ns, SPI {150 / spi / 4:.1f} MHz, JTAG clock {150 / max(jtag, 3):.1f} MHz, "
          f"UART edge {send:.0f} ns")
    print("    SWD clock, SWCLK, line reset: probe {:.2f}, {:.2f}, {:.2f} MHz, request {:.2f}, {:.2f}, {:.2f} MHz".format(*swd))
    need(send < 100, "UART edge")                       # a tenth of a 1 Mbaud bit
late = COMP + 2 * LOGIC + pull - 23 / 0.15 - (LOGIC + 13 + edge)
print(f"  SWDIO needs {send_swd:.0f} ns. At the probe's clock a request's parity bit would rise {late:.0f} ns after SWCLK at 3.3 V")
need(late > 0, "the parity check misses the probe's clock")
print("All within limits." if not bad else "OUTSIDE LIMIT: " + ", ".join(bad))
sys.exit(1 if bad and "--check" in sys.argv else 0)
