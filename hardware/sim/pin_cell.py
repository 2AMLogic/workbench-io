#!/usr/bin/env python3
"""Check the proposed front end's two-way pin circuit and input thresholds (docs/front-end.md). Needs ngspice.

  pin_cell.py --check    exit 1 if a limit is missed

A design study for a later board, with ideal switches and comparators. No part has been chosen from these results.
Thresholds are worst-case arithmetic. The two-way path is simulated for four phases: the emulator pulls low, both sides
let go, the target holds the line low after the emulator lets go (clock stretching), and the target pulls low alone (ACK).
"""
import itertools
import sys

if __package__:
    from . import ports, spice
else:
    import ports, spice

RAILS = (1.2, 1.8, 2.5, 3.3, 5.0, 11.5, 23.0)
OFFSET = 0.010                       # V, comparator error: 6 mV offset, about 2.5 mV from common mode, and bias current
TOL = 0.001                          # resistor tolerance
FEED = 0.99                          # the pin's rail can sit 1% below the target's own supply
EMU_VIL, EMU_VIH = ports.PAD_VIL, ports.PAD_VIH  # V, the FPGA's 3.3 V input levels (ECP5 p57)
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
Vp vp 0 {{vp*{feed}}}
Vemu emu 0 PWL(0 0 1u 0 1.005u 1 3u 1 3.005u 0 5u 0 5.005u 1 7u 1 7.005u 0)
Vtgt tgt 0 PWL(0 0 6u 0 6.005u 1 9u 1 9.005u 0 11u 0 11.005u 1 13u 1 13.005u 0)
.model sw SW(RON={ron} ROFF=1e9 VT=0.5 VH=0.05)
Re v3 e {{{pull}*{rs}}}
Ce e 0 {ce}
Ipad e 0 {pad_leak}
Remu e e1 {remu}
Semu e1 0 emu 0 sw
Rret e e2 {{{rret}*{rt}}}
Sret e2 0 ret 0 sw
Rp vp t {rp}
Ileak t 0 {leak}
Ct t 0 {ct}
Rsink t t1 {rsink}
Ssink t1 0 sink 0 sw
Rtgt t t2 {rtarget}
Stgt t2 0 tgt 0 sw
* sink only on a strong emulator low
Bs s0 0 V=0.5*(1+tanh(500*({vth}-v(e))))
Rs s0 sf 1k
Cs sf 0 {cd}
{forward}
* return a weak low when the contact reads low. The reference moves with the output
Br r0 0 V=0.5*(1+tanh(500*({lo}+({hi}-{lo})*v(ret)-v(t))/{{vp}}))
Rr r0 rf 1k
Cr rf 0 {cd}
{reverse}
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
{extra}
quit
.endc
.end
"""


def delay_line(source, dest, delay):
    if not delay:
        return f"E{dest} {dest} 0 {source} 0 1"
    return f"""E{dest} buf{dest} 0 {source} 0 1
T{dest} buf{dest} 0 {dest} 0 Z0=50 TD={delay}n
R{dest}load {dest} 0 50"""


def transitions(path):
    # Count *all* digital changes, including any ringing between the sample windows.
    last = [False, False]
    changes = [0, 0]
    for row in (path / "states").read_text().splitlines():
        _, sink, ret = map(float, row.split())
        for i, v in enumerate((sink, ret)):
            if (v > 0.5) != last[i]:
                last[i] = not last[i]
                changes[i] += 1
    if changes != [4, 6]:
        raise ValueError(f"unexpected sink/return transitions {changes}")


def simulate(rret=ports.PAD_RETURN, delay=0, leak=0, pad_leak=0, feed=1, rtarget=50, **values):
    rail = values["rail"]
    extra = ""
    if rret == ports.PAD_RETURN:
        extra = f"""meas tran drive_t WHEN v(t)={0.3 * rail} FALL=1
meas tran leave_high WHEN v(t)={0.7 * rail} FALL=1
meas tran leave_low WHEN v(t)={0.3 * rail} RISE=1
meas tran release_e WHEN v(e)={EMU_VIH} RISE=1
meas tran release_t WHEN v(t)={0.7 * rail} RISE=1
meas tran stretch_e WHEN v(e)={EMU_VIH} RISE=2
meas tran ack_e WHEN v(e)={EMU_VIL} FALL=3
meas tran stretch_contact max v(t) from=7.2u to=8.9u
meas tran ack_contact max v(t) from=11.3u to=12.9u
set wr_singlescale
wrdata states v(sink) v(ret)"""
    deck = DECK.format(rret=rret, pull=ports.PAD_PULL, ron=ports.SWITCH_ON, leak=leak, pad_leak=pad_leak,
                       feed=feed, rtarget=rtarget, extra=extra, forward=delay_line("sf", "sink", delay),
                       reverse=delay_line("rf", "ret", delay), **values)
    return spice.run(deck, transitions if extra else None)


def paired_timing(sda, scl):
    # The two paths are independent. Align the falling commands at 1 us
    # and the releases at 3 us to test both possible data transitions.
    return ports.i2c_txn(10, scl_fall=scl["drive_t"] * 1e9 - 1000,
                         scl_rise=scl["release_t"] * 1e9 - 3000,
                         scl_read=scl["release_e"] * 1e9 - 3000,
                         sda_fall=sda["leave_high"] * 1e9 - 1000,
                         sda_rise=sda["leave_low"] * 1e9 - 3000)


def line_ok(m, rail, vth, routed):
    levels = (max(m["drive_low"], m["stretch_contact"], m["ack_contact"]) < 0.3 * rail
              and max(m["stretch_max"], m["ack_max"]) < EMU_VIL
              and m["stretch_min"] > vth and max(m["stretch_sink"], m["ack_sink"]) < 0.45
              and min(m["idle_e"], m["free_e"]) > EMU_VIH and min(m["idle_t"], m["free_t"], m["end_t"]) > 0.7 * rail)
    return levels and (not routed or (m["drive_t"] <= 1.2e-6 and m["ack_e"] <= 11.2e-6
                                      and max(m["release_t"], m["release_e"]) <= 4.3e-6
                                      and m["stretch_e"] <= 10.3e-6))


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

print("Two-way path. Worst delays from start of 5 ns stimulus, in ns")
total = 0
paired = []
# Keep the original seven-rail sweep. Pair SDA and SCL in every routed case.
for rail, external in ([(v, None) for v in RAILS] + list(itertools.product((3.0, 3.3, 3.6), (5, 35, 200)))):
    lo, hi = trips(rail)
    routed = external is not None
    load = ports.load("UIO3", external) if routed else 100
    # Include both isolators' distortion allowance with their respective routes.
    delay = ports.CROSS if routed else 0
    sweep = []
    if routed:
        leak = ports.LEAK + ports.BLEED
        # Sinking leakage slows both releases. Sourcing leakage slows both falls.
        paths = [(ports.PULL_PATH, FEED, leak, ports.PAD_LEAK), (2178, 1, -leak, -ports.PAD_LEAK)]
    else:
        paths = [(2200 if rail <= 5.5 else 4700, 1, 0, 0)]
    for v3, (rs, rt), vth, cd, (rp, feed, leak, pad_leak) in itertools.product(
            ports.PAD_SUPPLIES, ((0.99, 1.01), (1.01, 0.99)), ports.PAD_DETECT, ("40p", "80p"), paths):
        corner = dict(rail=rail, v3=v3, rs=rs, rt=rt, vth=vth, cd=cd, lo=lo, hi=hi, ce=f"{ports.PAD_PF}p", remu=100,
                      rsink=110 if routed else 80, rp=rp, rtarget=80 if routed else 50,
                      delay=delay, leak=leak, pad_leak=pad_leak, feed=feed)
        m = simulate(ct=f"{load}p", **corner)
        if not line_ok(m, rail, vth, routed):
            print(f"OUTSIDE LIMIT at {load} pF, {corner}: {m}")
            bad += 1
        if routed:
            scl = simulate(ct=f"{ports.load('UIO2', external)}p", **corner)
            if not line_ok(scl, rail, vth, routed):
                print(f"OUTSIDE LIMIT on SCL at {external} pF external, {corner}: {scl}")
                bad += 1
            timing = paired_timing(m, scl)
            paired.append(timing)
            # Negative controls: this image fails even with matched paths.
            if timing.standard_ok() or timing.hold >= 0 or timing.restart >= 4700:
                print(f"Unexpected i2c_txn timing at {external} pF external, {corner}: {timing}")
                bad += 1
        sweep.append(m)
    def worst(key, us):
        return max(m[key] * 1e9 - us * 1000 for m in sweep)
    drive, release, pad = worst("drive_t", 1), worst("release_t", 3), worst("release_e", 3)
    stretch, ack = worst("stretch_e", 9), worst("ack_e", 11)
    held = max(max(m["stretch_max"], m["ack_max"]) for m in sweep)
    idle = min(min(m["idle_e"], m["free_e"]) for m in sweep)
    low = max(m["drive_low"] for m in sweep)
    total += len(sweep)
    bad += len(sweep) != 16 * len(paths)
    print(f"| {rail:g} V | {load} pF | {low:.3f} V | {held:.3f} V | {idle:.3f} V | {drive:.0f} ns | "
          f"{release:.0f} ns | {pad:.0f} ns | {stretch:.0f} ns | {ack:.0f} ns |")

bad += total != 400
bad += len(paired) != 288
print(f"i2c_txn: {len(paired)} paired corners, hold {min(t.hold for t in paired):.0f} to "
      f"{max(t.hold for t in paired):.0f} ns, repeated START setup {min(t.restart for t in paired):.0f} to "
      f"{max(t.restart for t in paired):.0f} ns, refuse")
for rail, delay, load in ((1.8, 0, 100), (3.3, ports.CROSS, ports.load("UIO3"))):
    lo, hi = trips(rail)
    m = simulate(rret=150, rail=rail, v3=3.3, rs=1, rt=1, vth=0.34, cd="40p", lo=lo, hi=hi, ce=f"{ports.PAD_PF}p",
                 remu=100, rsink=110 if delay else 80, rp=ports.PULL_PATH if delay else 2200, ct=f"{load}p", delay=delay)
    locked = max(m["idle_t"], m["free_t"], m["end_t"]) < 0.3 * rail
    bad += not locked
    print(f"150 ohm return at {load} pF: " + ("locked low as expected" if locked else "OUTSIDE LIMIT: no latch"))
print("All within limits." if not bad else f"{bad} outside limits.")
sys.exit(1 if bad and "--check" in sys.argv else 0)
