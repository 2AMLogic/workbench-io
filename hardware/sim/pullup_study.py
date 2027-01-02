#!/usr/bin/env python3
"""Reproduce issue 70. Run JOBS=8 python3 hardware/sim/pullup_study.py --check."""
import argparse
import concurrent.futures
import itertools
import math
import os
import re
import subprocess

if __package__:
    from . import i2c_pullups as bus
else:
    import i2c_pullups as bus

board = bus.board
CONTACT_PF = board.CONTACT_PF    # new pads, contacts and stubs per side
CONTACT_R = bus.CONTACT_R
LINE, SWD_PULL, EXTRA = board.R_LINE, board.PULL, board.EXTRA   # the fitted values. test_two_way_path.py compares them with the BOM


def spice(deck, keys):
    proc = subprocess.run(["ngspice", "-n", "-b"], input=deck, capture_output=True, text=True)
    values = {k: float(v) for k, v in re.findall(r"^(\w+)\s*=\s*([-+.\deE]+)", proc.stdout, re.M)}
    missing = [k for k in keys if not math.isfinite(values.get(k, math.nan))]
    if proc.returncode or missing:
        raise RuntimeError(f"ngspice exit {proc.returncode}, missing {missing}\n{proc.stderr[-1000:]}\n{deck}")
    return values


def components(deck, **changes):
    """Change only named passive lines in the present board's deck. Detect drift."""
    for name, value in changes.items():
        deck, count = re.subn(rf"^{name} .*\n", f"{name} {value}\n" if value else "", deck, flags=re.M)
        if count != 1:
            raise ValueError(f"expected one {name} in two_way_path.deck")
    return deck


def baseline(external=math.inf, target_pull=True):
    deck, _, _ = board.deck(5.42, .4, .10, "od_reply", 60, 5.42, .999, 3.375)
    path, _ = deck.split("Vc c 0 PWL")
    # The board before #71: 270 ohm and 2.7 kohm, no relay contacts
    path = components(path, Rline="m t 267.3", Rpe="pu e 2178", Rpt=f"vt t {2700 * .999 + board.R_BUF[5.42]}")
    if not target_pull:
        path = components(path, Rpt=None)
    if math.isfinite(external):
        path += f"Rext vt t {external}\n"
    return 1000 * spice(path + """Vclamp t 0 0.4
.control
op
let sink = i(vclamp)
print sink
quit
.endc
.end
""", ["sink"])["sink"]


def swd(case, added=CONTACT_PF):
    """SWD only. NC contacts in series with the switch and connector."""
    target, threshold, beta, drive, vt, main, icepi, sign, line_sign = case
    deck, up, down = board.deck(target, threshold, beta, drive, 35, vt, 1, main, icepi)
    scale = 1 + sign * .01
    deck = components(deck, Rline=f"m t {LINE * (1 + line_sign * .01) + 2 * CONTACT_R}",
                      Rpe=f"pu e {2200 * scale}", Rswd=f"v33 e {EXTRA * scale}",
                      Rpt=f"vt t {SWD_PULL * (1 + sign * .001) + board.R_BUF[target] + CONTACT_R}",
                      Rpd=f"t 0 {100000 * (1 - sign * .01)}",
                      Ce=f"e 0 {board.C_EMULATOR + added}p", Ct=f"t 0 {board.C_BOARD + 35 + added}p")
    m = spice(deck, ("up", "down", "low", "emax", "tmax", "chip"))
    m["rise"] = (m.pop("up") - up) * 1e9
    m["fall"] = (m.pop("down") - down) * 1e9
    mhz = board.swd_mhz(target, icepi)
    limit = board.timing_limit_ns(drive, target, vt, mhz)
    if drive == "reply":
        # Include K1 on SWCLK too and take +1% on the 220 ohm clock resistor.
        clock = (.220 * 1.01 + CONTACT_R / 1000) * (sum(board.C_T["UIO2"].values()) + 7.5 + 35 + added)
        limit += (clock - board.CLOCK_RC_NS) * math.log1p(-.7 * target / vt)
    limit *= 1 - board.MARGIN
    ok = (board.within_limits(drive, target, m, vt, mhz)
          and 0 < m["rise"] <= limit and 0 < m["fall"] <= limit)
    return case, m, limit, ok


def swd_cases():
    for t, vt in board.supplies():
        # In addition to the original F2 loads, budget 2 mA for VCCA and changed pulls.
        rails = (vt,) if vt == t else (vt, round(vt - .002 * board.F2_R1_MAX, 6))
        for args in itertools.product(board.VTH, board.BETA, ("send", "reply"), rails,
                                      board.MAIN_V, (False, True), (-1, 1), (-1, 1)):
            yield t, *args


def check_swd():
    groups = {}
    failed = 0
    with concurrent.futures.ThreadPoolExecutor(int(os.getenv("JOBS", "2"))) as pool:
        for case, m, limit, ok in pool.map(swd, swd_cases()):
            t, _, _, drive, _, _, icepi, _, _ = case
            key = "Icepi" if icepi else "shared", drive, board.swd_mhz(t, icepi)
            groups.setdefault(key, []).append((m, limit))
            if not ok:
                if failed < 5:
                    print("SWD outside limit", case, m, limit, flush=True)
                failed += 1
    print("SWD supply, direction, MHz, rise/fall ns, min reserved budget ns, low/Emax/Tmax V")
    for key, results in groups.items():
        maxima = {k: max(m[k] for m, _ in results) for k in results[0][0]}
        print(*key[:2], f"{key[2]:.2f} {maxima['rise']:.2f} {maxima['fall']:.2f}",
              f"{min(limit for _, limit in results):.2f}",
              *(f"{maxima[k]:.3f}" for k in ("low", "emax", "tmax")))
    print(f"SWD: {sum(map(len, groups.values()))} cases, {failed} failures")
    return not failed


def target_line(external, sign):
    """J3, K1 and the loaded ADC divider, common to sensing and operation."""
    scale = 1 + sign * bus.TOL
    pull = "" if math.isinf(external) else f"Rext target t {external}"
    return f"""{pull}
Rseries a t {bus.RMAX}
Rtop a sense {bus.TOP * scale}
Rbottom sense 0 {(bus.DIV - bus.TOP) * scale}
Csense sense 0 30p
Ca a 0 {bus.CAP_A - 70}p
Ct t 0 70p"""


def probe_peak(target, external, held=False):
    """Peak from K1 closure through both passes of idle, down and up.

    Start discharged, source all leakage at J3, use maximum divider
    resistance and take no credit for F2 drop on the up probe. Allow
    10 ms to settle, 3 ms per reading and 250 us after each release.
    """
    deck = f"""I2C startup
Vt target 0 {target}
{target_line(external, 1)}
{"Vshort t 0 0" if held else ""}
Ileak 0 t {bus.LEAK}
Vdown down 0 PULSE(0 1 13m 1n 1n 3m 9.5m)
Vup up 0 PULSE(0 1 16.25m 1n 1n 3m 9.5m)
Sdown a 0 down 0 sink
Sup a target up 0 source
.model sink SW(VT=.5 RON={bus.DOWN * (1 + bus.TOL) + bus.RON} ROFF=1e12)
.model source SW(VT=.5 RON={bus.UP * (1 - bus.TOL)} ROFF=1e12)
.tran 1u 29m uic
.control
run
meas tran tmax max v(t)
meas tran amax max v(a)
quit
.endc
.end
"""
    m = spice(deck, ("tmax", "amax"))
    return max(m["tmax"], m["amax"])


def transient(case):
    """TCA9517A behavioural model for one direction at a time (SCPS245E p16).

    Begin with a settled low. Release at 1 us. On send the B driver first
    climbs past 0.4 V, then waits on the offset plateau until A crosses VIL.
    On reply the target driver is a VOL clamp. No path conducts from B to A.
    """
    t, vt, main, icepi, mode, ext, drive = case
    emulator = board.ICEPI_V if icepi else main
    send = drive == "od_send"
    pull = "" if mode == bus.OFF else f"Rpull vt a {bus.PULL[mode] * 1.001 + bus.RON}"
    driver = f"""Sdriver e 0 run 0 driver
.model driver SW(VT=.5 RON=50 ROFF=1e12)
Vfloor floor 0 .2
Sa a floor 0 e follow
.model follow SW(VT=-.4 RON=.01 ROFF=1e12)
Bhold e 0 I=V(a)<{.3 * vt} ? max(0,(V(e)-.60)/1) : 0""" if send else f"""Vclamp floor 0 {bus.vol(t)}
Sdriver t floor run 0 driver
.model driver SW(VT=.5 RON=.01 ROFF=1e12)
Voffset offset 0 .6
Sb e offset 0 a follow
.model follow SW(VT={-.3 * vt} RON=.5 ROFF=1e12)"""
    deck = f"""isolated I2C release
Vt target 0 {t}
Vrail vt 0 {vt}
Vmain main 0 {main}
.model bat54 D(IS=7.6e-9 N=1.05 CJO=10p)
Dpu main pu bat54
Rpe pu e 2222
Rbleed e 0 81180
Ce e 0 {bus.CAP_B}p
Ie e 0 {bus.LEAK}
{target_line(ext, -1)}
{pull}
Ia a 0 {bus.LEAK}
Vrun run 0 PWL(0 1 1u 1 1.001u 0)
{driver}
.tran .5n 4u
.control
run
meas tran elo find v(e) at=.9u
meas tran tlo find v(t) at=.9u
meas tran alo find v(a) at=.9u
meas tran emax max v(e)
meas tran tmax max v(t)
meas tran t30 when v(t)={.3 * t} rise=1
meas tran t70 when v(t)={.7 * t} rise=1
meas tran a30 when v(a)={.3 * vt} rise=1
meas tran a70 when v(a)={.7 * vt} rise=1
meas tran e30 when v(e)={.3 * emulator} rise=1
meas tran e70 when v(e)={.7 * emulator} rise=1
quit
.endc
.end
"""
    m = spice(deck, "elo tlo alo emax tmax t30 t70 a30 a70 e30 e70".split())
    m["low"] = m["tlo"] if send else m["elo"]
    rises = [(m[node + "70"] - m[node + "30"]) * 1e9 for node in "tae"]
    m["rise"] = max(rises)
    ok = (min(rises) > 0 and board.within_limits(drive, t, m, vt)
          and m["alo"] <= .3 * vt and m["tlo"] <= .3 * t
          and m["elo"] <= (.4 if send else .8))
    return case, m, ok


def check_i2c():
    groups = {}
    failed = 0
    cases = list(bus.sweep())
    for case in cases:
        t, _, _, _, mode, r = case
        a, b, send, reply, ok = bus.i2c(*case)
        groups.setdefault(mode, []).append((bus.sink(t, mode, r) * 1000, a, b, send, reply))
        if not ok:
            if failed < 5:
                print("Outside I2C bound", case, a, b, send, reply)
            failed += 1
    print("I2C setting, mA at 0.4 V, A/B rise ns, J3 send low V, A reply low V")
    for mode, rows in groups.items():
        print(mode, *(f"{max(column):.3f}" for column in zip(*rows)))

    worst = {}
    directions = ((*case, drive) for case in cases for drive in ("od_send", "od_reply"))
    with concurrent.futures.ThreadPoolExecutor(int(os.getenv("JOBS", "2"))) as pool:
        for case, m, ok in pool.map(transient, directions):
            key = case[4], case[-1]
            worst[key] = max(worst.get(key, 0), m["rise"])
            if not ok:
                if failed < 5:
                    print("Outside I2C transient limit", case, m)
                failed += 1
    for key, ns in worst.items():
        print(*key, f"{ns:.2f} ns")
    print(f"I2C: {len(cases)} bounds and {2 * len(cases)} transients, {failed} failures")
    return not failed


def check_probes():
    ok = True
    # The limit applies before classification, even for rejected probes.
    lines = ((math.inf, False), (1500, False), (10000, False), (4700, True))
    for t, (r, held) in itertools.product(bus.RAILS, lines):
        peak = probe_peak(t, r, held)
        bound = bus.preflight_peak(t)
        if not peak <= bound <= min(5.5, t + .3):
            print("Outside preflight voltage limit", t, r, held, peak, bound)
            ok = False
    print(f"Preflight: {len(bus.RAILS) * len(lines)} transients,",
          f"bound at {bus.LOW} V: {bus.preflight_peak(bus.LOW):.4f} V")
    print("T_VT, Rext, A idle/down/up V, inferred ohms and disposition")
    for t, r, held, expected in (
            (1.8, math.inf, False, bus.STRONG), (1.8, 2000, False, bus.OFF),
            (3.3, 22000, False, bus.STRONG), (3.3, 10000, False, bus.WEAK),
            (3.3, 2200, False, bus.OFF), (3.3, 1500, False, "unsupported"),
            (3.3, 4700, True, "held low"), (5.3, 10000, False, bus.WEAK),
            (5.42, 10000, False, "supply")):
        readings = bus.sample(t, r, bus.loaded(t), held=held)
        decision = bus.classify(t, readings)
        lo, hi = bus.resistance(t, readings.down)
        print(t, "short" if held else r, f"{readings.idle:.3f} {readings.down:.3f} {readings.up:.3f}",
              f"{lo:.0f}..{hi:.0f}", decision)
        ok &= decision == expected
    # Do this before arming. A refusal on either wire suppresses both pulls.
    scl, sda = (bus.sample(3.3, r, bus.loaded(3.3)) for r in (2200, 10000))
    short = bus.sample(3.3, 4700, bus.loaded(3.3), held=True)
    for name, a, b, expected in (("unequal", scl, sda, (bus.OFF, bus.WEAK)),
                                 ("SCL held", short, sda, None), ("SDA held", scl, short, None)):
        selected = bus.select(3.3, a, b)
        print(name, selected or "refuse both")
        ok &= selected == expected
    return ok


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="exit 1 on any failure")
    args = parser.parse_args()
    print("Existing board, 5.42 V, mA per line clamped at 0.4 V")
    ok = True
    for r, pull, expected in ((math.inf, True, 2.866), (39000, True, 2.995), (36000, True, 3.006),
                              (10000, True, 3.368), (math.inf, False, 1.079)):
        current = baseline(r, pull)
        print("both" if pull else "emulator", r, f"{current:.3f}")
        ok &= abs(current - expected) < .0005
    print("Proposed branch, 5.42 V / 10k, weak setting electrical bound:",
          f"{1000 * bus.sink(5.42, bus.WEAK, 10000):.3f} mA")
    ok &= check_probes()
    ok &= check_i2c()
    ok &= check_swd()
    print("All within limits." if ok else "FAILED")
    if args.check and not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
