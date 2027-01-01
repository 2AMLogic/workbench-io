#!/usr/bin/env python3
"""Check the proposed front end's supply switches, power budget and speed (docs/front-end.md). Arithmetic only, no circuit.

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
r_hi, c_lo = 2200 * 1.01, 1.2e-6                        # discharge resistor, largest capacitance on VL, HA and HB
t_hi = 496.7e3 * 1.001 * 1e-9 * math.log(HIGH_MAX / 0.5) * 1e3  # VH, 1 nF at most, through its own reference divider
t_rail = r_hi * c_lo * math.log(HIGH_MAX / 0.5) * 1e3
t_lo = (r_hi + 9) * c_lo * math.log(LOW_MAX / 0.5) * 1e3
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


for rail, out_ns, in_ns in ((1.2, 57, 34), (1.8, 18, 16), (3.3, 13, 13), (5.0, 12, 12)):
    send = LOGIC + out_ns + edge
    reply = send + TARGET + in_ns + LOAD + LOGIC + CAPTURE + FLIGHT
    swd = max(send + TARGET + COMP + LOGIC + RETURN + CAPTURE + FLIGHT, COMP + 2 * LOGIC + pull + TARGET)
    spi, jtag, wire = divider(reply, 2), divider(reply, 4), divider(swd, 2)
    print(f"  {rail} V: reply {reply:.0f} ns, SPI {150 / spi / 4:.1f} MHz, JTAG clock {150 / max(jtag, 3):.1f} MHz, "
          f"SWD wait {swd:.0f} ns, SWCLK {150 / wire / 9:.2f} MHz, UART edge {send:.0f} ns")
    need(send < 100, "UART edge")                       # a tenth of a 1 Mbaud bit
print("All within limits." if not bad else "OUTSIDE LIMIT: " + ", ".join(bad))
sys.exit(1 if bad and "--check" in sys.argv else 0)
