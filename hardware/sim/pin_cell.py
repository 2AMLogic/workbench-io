#!/usr/bin/env python3
"""Check the proposed front end's two-way pin circuit and input thresholds (docs/front-end.md). Needs ngspice.

  pin_cell.py --check    exit 1 if a limit is missed

A design study for a later board, with ideal switches and comparators. No part has been chosen from these results.
Thresholds are worst-case arithmetic. The two-way path is simulated for four phases: the emulator pulls low, both sides
let go, the target holds the line low after the emulator lets go (clock stretching), and the target pulls low alone (ACK).
"""
import itertools, re, subprocess, sys, tempfile

RAILS = (1.2, 1.8, 2.5, 3.3, 5.0, 11.5, 23.0)
OFFSET = 0.010                       # V, comparator error: 6 mV offset, about 2.5 mV from common mode, and bias current
TOL = 0.001                          # resistor tolerance
FEED = 0.99                          # the pin's rail can sit 1% below the target's own supply
EMU_VIL, EMU_VIH = 0.8, 2.0          # V, the FPGA's 3.3 V input levels (ECP5 p57)
# Lower legs in ohms against 470k uppers: contact divider, reference, and the leg switched in while the input reads high
RANGES = {"low": (470e3, 174e3, 732e3), "high": (52.3e3, 26.7e3, 150e3)}


def par(a, b):
    return a * b / (a + b)


def trips(rail, scale=(1, 1, 1, 1, 1), offset=0.0):
    """Falling and rising trip points at the contact, in volts."""
    contact, ref, hyst = RANGES["low" if rail <= 5.5 else "high"]
    a, b, c, d, e = scale
    k = contact * b / (470e3 * a + contact * b)
    tap = lambda leg: leg / (470e3 * c + leg)
    return (rail * tap(par(ref * d, hyst * e)) + offset) / k, (rail * tap(ref * d) + offset) / k


DECK = """pin cell
.param vp={rail}
V3 v3 0 {v3}
Vp vp 0 {{vp}}
Vemu emu 0 PWL(0 0 1u 0 1.005u 1 3u 1 3.005u 0 5u 0 5.005u 1 7u 1 7.005u 0)
Vtgt tgt 0 PWL(0 0 6u 0 6.005u 1 9u 1 9.005u 0 11u 0 11.005u 1 13u 1 13.005u 0)
.model sw SW(RON=1 ROFF=1e9 VT=0.5 VH=0.05)
Re v3 e {{2200*{rs}}}
Ce e 0 {ce}
Remu e e1 {remu}
Semu e1 0 emu 0 sw
Rret e e2 {{{rret}*{rt}}}
Sret e2 0 ret 0 sw
Rp vp t {rp}
Ct t 0 {ct}
Rsink t t1 {rsink}
Ssink t1 0 sink 0 sw
Rtgt t t2 50
Stgt t2 0 tgt 0 sw
* sink only on a strong emulator low
Bs s0 0 V=0.5*(1+tanh(500*({vth}-v(e))))
Rs s0 sink 1k
Cs sink 0 {cd}
* return a weak low when the contact reads low. The reference moves with the output
Br r0 0 V=0.5*(1+tanh(500*({lo}+({hi}-{lo})*v(ret)-v(t))/{{vp}}))
Rr r0 ret 1k
Cr ret 0 {cd}
.ic v(e)={v3} v(t)={{vp}}
.tran 2n 15u 0 2n
.control
run
meas tran drive_low find v(t) at=2.9u
meas tran idle_e find v(e) at=4.9u
meas tran idle_t find v(t) at=4.9u
meas tran stretch_max max v(e) from=7.2u to=8.9u
meas tran stretch_min min v(e) from=7.2u to=8.9u
meas tran stretch_sink max v(sink) from=7.2u to=8.9u
meas tran free_e find v(e) at=10.9u
meas tran free_t find v(t) at=10.9u
meas tran ack_max max v(e) from=11.3u to=12.9u
meas tran ack_sink max v(sink) from=11.3u to=12.9u
meas tran end_t find v(t) at=14.9u
quit
.endc
.end
"""


def simulate(rret=430, **values):
    values["rret"] = rret
    with tempfile.TemporaryDirectory() as d:
        open(f"{d}/a.cir", "w").write(DECK.format(**values))
        out = subprocess.run(["ngspice", "-b", f"{d}/a.cir"], capture_output=True, text=True).stdout
    got = {k: float(v) for k, v in re.findall(r"^(\w+)\s*=\s*([-\d.e+]+)", out, re.M)}
    if len(got) < DECK.count("\nmeas "):
        raise SystemExit("no result\n" + out[-1500:])
    return got


bad = 0
print("Input trip points at the contact, worst case. Limits are 0.3 and 0.7 of the target supply, 0.05 apart")
print("  rail   falling (min)   rising (max)   apart (min)")
corners = list(itertools.product((1 - TOL, 1 + TOL), repeat=5))
for rail in RAILS:
    low = min(trips(rail, s, -OFFSET)[0] for s in corners)
    high = max(trips(rail, s, OFFSET)[1] for s in corners)
    apart = min(hi - lo for lo, hi in (trips(rail, s) for s in corners))
    supply = rail / FEED
    ok = low >= 0.3 * supply and high <= 0.7 * rail and apart >= 0.05 * supply
    bad += not ok
    print(f"{rail:6.2f} {low:8.3f} ({low / rail:.3f}) {high:7.3f} ({high / rail:.3f}) {apart:7.3f} ({apart / rail:.3f})   "
          f"{'ok' if ok else 'OUTSIDE LIMIT'}")

print("Two-way path, worst of the corners. Emulator side low limit 0.8 V, high limit 2.0 V")
print("  rail   contact low   held low at the emulator   idle high")
for rail in RAILS:
    worst = {"low": 0.0, "held": 0.0, "idle": 9.0}
    lo, hi = trips(rail)
    for v3, (rs, rt), vth, delay in itertools.product((3.15, 3.45), ((0.99, 1.01), (1.01, 0.99)), (0.30, 0.38), ("40p", "80p")):
        m = simulate(rail=rail, v3=v3, rs=rs, rt=rt, vth=vth, cd=delay, lo=lo, hi=hi, ce="46p", remu=100, rsink=80,
                     rp=2200 if rail <= 5.5 else 4700, ct="100p")
        ok = (m["drive_low"] < 0.3 * rail and max(m["stretch_max"], m["ack_max"]) < EMU_VIL
              and m["stretch_min"] > vth and max(m["stretch_sink"], m["ack_sink"]) < 0.45   # the sink is off: no latch-up on its own return
              and min(m["idle_e"], m["free_e"]) > EMU_VIH and min(m["idle_t"], m["free_t"], m["end_t"]) > 0.7 * rail)
        bad += not ok
        worst = {"low": max(worst["low"], m["drive_low"]), "held": max(worst["held"], m["stretch_max"], m["ack_max"]),
                 "idle": min(worst["idle"], m["idle_e"], m["free_e"])}
        if not ok:
            print(f"  OUTSIDE LIMIT at {rail} V, v3={v3} rs={rs} rt={rt} vth={vth} cd={delay}: {m}")
    print(f"{rail:6.2f} {worst['low']:10.3f} V {worst['held']:18.3f} V {worst['idle']:18.3f} V")
lo, hi = trips(1.8)
m = simulate(rret=150, rail=1.8, v3=3.3, rs=1, rt=1, vth=0.34, cd="40p", lo=lo, hi=hi, ce="46p", remu=100, rsink=80, rp=2200, ct="100p")
locked = m["free_t"] < 0.3 * 1.8
bad += not locked
print("A 150 ohm return, which looks like the emulator's own low, locks the line low as expected." if locked
      else "OUTSIDE LIMIT: the latch-up check did not catch a 150 ohm return")
print("All within limits." if not bad else f"{bad} outside limits.")
sys.exit(1 if bad and "--check" in sys.argv else 0)
