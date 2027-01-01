#!/usr/bin/env python3
"""Power budget for the proposed PoE source on the next board. A calculation, not a measurement.

  poe_budget.py            print the tables used in docs/poe.md
  poe_budget.py --check    also exit 1 if docs/poe.md does not contain every row printed here

Nothing here has been designed, simulated or built. Figures marked "assumed" have no part behind them yet.
"""
import math, sys
from pathlib import Path

# Per type: maximum PSE power, power at the PD, lowest PSE voltage, highest current, cable loop resistance
# (TI SSZT530, February 2019, Table 1, p2) and the controller's overload threshold ICUT (TI SLUSBX9J p95).
TYPES = {1: dict(pse_w=15.4, pd_w=12.95, v_min=44.0, i_max=0.350, r_loop=20.0, icut=0.374),
         2: dict(pse_w=30.0, pd_w=25.5, v_min=50.0, i_max=0.600, r_loop=12.5, icut=0.645)}
ICUT_TOL = 0.05        # SLUSBX9J p7 and p95
R_SENSE = 0.255        # ohms, SLUSBX9J p89
R_FET = 0.100          # ohms. SLUSBX9J p89 asks for 50 to 150 mΩ. No part chosen
R_FUSE = 0.180         # ohms cold, the example on SLUSBX9J p89, which asks for less than 200 mΩ. No part chosen
I_VPWR, I_VDD, V_DD = 0.007, 0.006, 3.3   # controller supply currents, maximum (SLUSBX9J p5)
V_RAIL = 54.0          # assumed regulation point of the isolated converter, inside 44 to 57 V (SLUSBX9J p4)
R_WIRE = 0.100         # assumed: connector, copper and any choke on the power pairs
R_SWITCH = 0.100       # assumed: port switch in the positive lead
V_DIODE = 0.5          # assumed: blocking diode in the positive lead
P_ISO = 0.1            # assumed: isolators, sense circuit and the island's 3.3 V regulator loss
ETA = 0.85             # assumed isolated 24 V to 54 V converter efficiency. No part chosen
ETAS = (0.80, 0.85, 0.90)
V_ADAPTER = 24.0       # nominal output, the voltage an adapter's watts are rated at
V_IN = V_ADAPTER * 0.95  # DC input at the low end of an assumed ±5% adapter
R_IN = 0.150           # assumed: jack, fuse, reverse-polarity FET and input switch, shared by every load
RESERVE = 0.20         # assumed share of the adapter's rated current kept free
# Load without PoE, taken after the shared input path. Both come from the unmerged front-end proposal, PR #64 at
# f90e921: 0.8 A on 3V3_I supervised up to 3.45 V, a 5 V 0.5 A target supply, 80% conversion, and its 22.3 W with every
# rail granted.
BASE = {"low-voltage pins and a 5 V, 0.5 A target": (3.45 * 0.8 + 5.0 * 0.5) / 0.80,
        "every rail and module granted": 22.3}

R_PORT = R_SENSE + R_FET + R_FUSE + R_SWITCH + R_WIRE
P_HOUSE = I_VPWR * V_RAIL + I_VDD * V_DD + P_ISO


def current(volts, ohms, watts):
    """Current that delivers `watts` after `ohms` from a `volts` source. The lower root is the stable one."""
    return (volts - math.sqrt(volts * volts - 4 * ohms * watts)) / (2 * ohms)


def at_jack(amps, eta=None, other=0.0):
    """(W at the RJ45, W from the 54 V rail, W at the DC jack, A at the DC jack) for one port current.

    `other` is the load without PoE. It shares the jack and fuse, so their loss follows the total current."""
    port = (V_RAIL - V_DIODE - amps * R_PORT) * amps
    rail = V_RAIL * amps + P_HOUSE
    amps_in = current(V_IN, R_IN, rail / (eta or ETA) + other)
    return port, rail, V_IN * amps_in, amps_in


def adapter_w(amps_in):
    """Smallest whole-watt 24 V rating whose rated current still has RESERVE free at `amps_in`."""
    return math.ceil(amps_in / (1 - RESERVE) * V_ADAPTER)


def whole_box():
    """(base load, base W, PoE case, W at the DC jack, A at the DC jack) for every combination budgeted."""
    for base, watts in BASE.items():
        for kind in TYPES:
            for name, amps in list(cases(kind))[1:]:
                yield (base, watts, name, *at_jack(amps, other=watts)[2:])


def cases(kind):
    t = TYPES[kind]
    yield (f"Type {kind} device at {t['pd_w']:g} W through {t['r_loop']:g} Ω",
           current(V_RAIL - V_DIODE, R_PORT + t["r_loop"], t["pd_w"]))
    yield f"Type {kind} rated output, {t['pse_w']:g} W at the RJ45", current(V_RAIL - V_DIODE, R_PORT, t["pse_w"])
    yield f"Type {kind} held at the overload threshold", t["icut"] * (1 + ICUT_TOL)


def tables():
    out = ["| Type | Point | At the source | Cable loss | At the device |", "|---|---|---:|---:|---:|"]
    for kind, t in TYPES.items():
        loss = t["i_max"] ** 2 * t["r_loop"]
        out.append(f"| {kind} | {t['v_min']:g} V, {t['i_max'] * 1000:g} mA, {t['r_loop']:g} Ω | "
                   f"{t['v_min'] * t['i_max']:.2f} W | {loss:.2f} W | {t['v_min'] * t['i_max'] - loss:.2f} W |")
        amps = current(V_RAIL - V_DIODE, R_PORT + t["r_loop"], t["pd_w"])
        port = at_jack(amps)[0]
        out.append(f"| {kind} | {V_RAIL:g} V rail, {amps * 1000:.0f} mA, {t['r_loop']:g} Ω | {port:.2f} W | "
                   f"{amps ** 2 * t['r_loop']:.2f} W | {port - amps ** 2 * t['r_loop']:.2f} W |")
    out += ["", "| Case | Port current | At the RJ45 | From the 54 V rail | At the DC jack | DC current | Heat in the box |",
            "|---|---:|---:|---:|---:|---:|---:|"]
    for kind in TYPES:
        for name, amps in cases(kind):
            port, rail, jack, amps_in = at_jack(amps)
            out.append(f"| {name} | {amps * 1000:.0f} mA | {port:.1f} W | {rail:.1f} W | {jack:.1f} W | {amps_in:.2f} A "
                       f"| {jack - port:.1f} W |")
    out += ["", "| Converter efficiency | " + " | ".join(f"Type {k} rated, at the DC jack" for k in TYPES) + " |",
            "|---|---:|---:|"]
    for eta in ETAS:
        out.append(f"| {eta:.0%} | " + " | ".join(f"{at_jack(list(cases(k))[1][1], eta)[2]:.1f} W" for k in TYPES) + " |")
    out += ["", "| Load without PoE | PoE case | Whole box | DC current | Smallest 24 V adapter |",
            "|---|---|---:|---:|---:|"]
    for base, watts, name, total, amps_in in whole_box():
        out.append(f"| {base}, {watts:.1f} W | {name} | {total:.1f} W | {amps_in:.2f} A | {adapter_w(amps_in)} W |")
    return out


if __name__ == "__main__":
    rows = tables()
    print("\n".join(rows))
    if "--check" in sys.argv:
        doc = (Path(__file__).parents[2] / "docs/poe.md").read_text(encoding="utf-8")
        missing = [r for r in rows if r and r not in doc]
        if missing:
            sys.exit("docs/poe.md is missing:\n" + "\n".join(missing))
        print(f"\ndocs/poe.md contains all {sum(bool(r) for r in rows)} rows")
