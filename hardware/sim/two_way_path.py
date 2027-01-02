#!/usr/bin/env python3
"""Simulate the two-way paths with ngspice: SWD through the PCA9306 with a tracking reference, I2C through the TCA9517A.

  two_way_path.py            run every case and print the worst result for each
  JOBS=8 two_way_path.py     the same with 8 simulations at a time instead of 2
  two_way_path.py --check    also exit 1 if a receiver misses a level or timing limit

TI publishes no transistor model, so each switch is a level-1 NMOS fitted to the on-resistance table in the PCA9306
datasheet (SCPS113O p6). The threshold and gain are swept well beyond that fit. Results are only as good as the fit.
I2C takes the relays and the repeater since #71, so its rows are the transients of pullup_study.py at the ends of every setting.
"""
import concurrent.futures as cf, itertools, math, os, re, subprocess, sys, tempfile

MAIN_V = (3.225, 3.267, 3.3, 3.333, 3.375)      # U3 initial accuracy and line/load estimates (Diodes DS37274 Rev. 5-2 p5)
ICEPI_V = float(os.environ.get("ICEPI_V", 3.3))  # assumed independent I/O supply, verify on the stand-in
ICEPI_MHZ = 10                                   # required cap in the stand-in FPGA, independent of the controller
F2_R1_MAX = 7.5                                  # ohms, one hour after reflow at 25 °C (Littelfuse RF5029-000, GD 06/18/26 p2)
DIGITAL_A = 0.006                                # estimated F2 load before sourcing analog current (docs/parts.md)
ANALOG_A = 2 * 0.002                             # both outputs at their design load
PULL_TOL = 0.001                                 # R89 and R90, 0.1% parts
VTH, BETA = (0.4, 0.6, 0.9), (0.035, 0.07, 0.10)   # V, A/V^2. Table fit: about 0.6 and 0.07
R_LINE = float(os.environ.get("R_LINE", 221))    # R123 and R124, between the switch and the target
PULL = float(os.environ.get("PULL", 2490))       # R89 and R90, pull-up on the target side
PULL_E = float(os.environ.get("PULL_E", 2200))   # pull-up on the emulator side, fed through a BAT54A diode
# Target pull-up buffer resistance estimated from loaded VOH (SN74LV4T125, SCLS749C p6).
# Use the nearest nominal rail's estimate after the small F2 drop, and the 5 V estimate from 4 V up.
R_BUF = {1.71: 150, 1.8: 150, 1.82: 150, 1.9: 150, 2.5: 100, 3.3: 80, 4.0: 112, 4.05: 112, 5.0: 112, 5.42: 112}
T_VT = tuple(R_BUF)                              # J3 pin 1, before F2, including both edges of the fast SWD range
R_DOWN = 100e3                                   # pull-down on the receiving line, loads the target side
EXTRA = float(os.environ.get("EXTRA", 5600))     # R25, emulator-side pull-up the controller adds for SWD (push-pull cases)
# Capacitance in pF on the emulator side of one line. Datasheet maximum where there is one, otherwise the typical value
TRACK_MM = float(os.environ.get("TRACK_MM", 122))     # longest of UIO2 and UIO3 on this board, all copper of the net (docs/layout.md)
TRACK_PF_MM = 0.095                              # 0.15 mm track, 0.2 mm above its plane, er 4.4: about 62 ohm and 5.9 ps/mm (calculated)
C_E = {
    "emulator pin": 8,                           # ECP5 I/O, maximum (FPGA-DS-02012 p54). The chip's own pad is not known
    "emulator board": 5,                         # assumed: the adapter's track is about half of this, the rest is the Icepi Zero's
    "sending buffer U10, input": 1.6,            # SN74LV4T125 Ci (SCLS749C p6)
    "receiving buffer U26, output off": 4.8,     # SN74LV4T125 Co (p6)
    "PCA9306, this side": 6.25,                  # half of its on capacitance, 12.5 maximum (SCPS113O p6). The other half is on the target side
    "practice switch U43, off": 5,               # SN74CB3Q3125 maximum (SCDS143E p5)
    "light buffer U42, input": 1.5,              # SN74AUP2G17 typical (SCES750A p5)
    "slot contact and pads": 2,                  # assumed
    "track": TRACK_MM * TRACK_PF_MM,
}
C_EMULATOR = float(os.environ.get("C_EMULATOR", sum(C_E.values())))
# The same for this board's part of the target side, per line: millimetres of T_ net, then of its TX_ and RX_ stubs (measured from the board file)
TARGET_MM = {"UIO2": (62, 9 + 31), "UIO3": (79, 10 + 21)}
C_T = {line: {
    "sending buffer U10, output off": 4.8,       # SN74LV4T125 Co, typical (p6)
    "receiving buffer U26, input": 1.6,          # SN74LV4T125 Ci, typical (p6)
    "ESD array U34": 0.5,                        # TPD4E05U06 typical (SLVSBO7O p7)
    "connector J3 and pads": 2,                  # assumed
    "track to the connector": t * TRACK_PF_MM,
    "track to the buffers": stub * TRACK_PF_MM,  # behind 220 ohm, counted as if it were not
} for line, (t, stub) in TARGET_MM.items()}
C_BOARD = float(os.environ.get("C_BOARD", max(sum(c.values()) for c in C_T.values())))     # the worse line stands for both
# What the user may add: target pin, cable and adapter together
LOAD_SWD = float(os.environ.get("LOAD_SWD", 35))
LOAD_I2C = float(os.environ.get("LOAD_I2C", 60))
CONTACT_R = 0.5                                  # each closed relay contact, acceptance limit (docs/i2c-pullups.md)
CONTACT_PF = 4                                   # pads, contacts and stubs of K1 and K2, on each side
MARGIN = 0.05                                    # part of every timing limit that must stay unused
C_MIDDLE = 6.25 + 1.75                           # between the PCA9306 and its 221 ohm resistor: its other half, pads and about 15 mm of track
# Flight time that the lumped model leaves out: SWCLK out and SWDIO back, each over this board, a 200 mm cable and the adapter
TRACK_DELAY_NS = float(os.environ.get("TRACK_DELAY_NS", 2 * (0.0059 * (TRACK_MM + 80 + 54) + 0.005 * 200)))


# SWCLK out: 220 ohm into UIO2's load, including 6 pF of switch (SCPS113O p6) and 1.5 pF of track.
CLOCK_RC_NS = (0.220 * 1.01 + CONTACT_R / 1000) * (sum(C_T["UIO2"].values()) + 7.5 + LOAD_SWD + CONTACT_PF)   # and K1, with the resistor 1% high


def supplies():
    """Check both the ideal feed and the loaded pull-up rail, in volts."""
    for target in T_VT:
        yield target, target
        # Even a 4% high reading at 1.82 V is below the 1.895 V minimum for analog.
        load = DIGITAL_A if target <= 1.82 else DIGITAL_A + ANALOG_A
        yield target, target - F2_R1_MAX * load


def deck(target, vth, beta, drive, c_load, vt=None, pull_scale=1.0, main_v=3.3, icepi=False):
    """The target drives and senses at T_VT. Its pull-up sees VT after F2. K1 and K2 are at rest, in series with the switch.

    U3 feeds the reference and emulator-side pull-ups even when the Icepi powers itself.
    c_load is in pF outside this board. The emulator drives on send, the target on reply.
    The od_ cases pull low only. They are I2C on this path as it was before #71, kept for pullup_study.baseline().
    """
    if vt is None:
        vt = target
    ref = min(vt, main_v)
    emulator = ICEPI_V if icepi else main_v
    hi = emulator if "send" in drive else target
    node = "e" if "send" in drive else "t"
    od = drive.startswith("od")
    if od:
        src = f"Vc c 0 PWL(0 5 4u 5 4.002u 0)\nS1 {node} 0 c 0 sw\n.model sw SW(VT=2.5 VH=0.1 RON=50 ROFF=1e9)"
        up, down = 4e-6, None
    else:
        src = f"Vd d 0 PULSE(0 {hi} 1u 2n 2n 1u 10u)\nRd d {node} 50"
        up, down = 1e-6, 2.002e-6
    far, vmax = ("t", target) if node == "e" else ("e", emulator)
    # The FPGA's push-pull input uses absolute thresholds (ECP5 p57).
    if not od and far == "e":
        vih, vil = 2.0, 0.8
    else:
        vih, vil = 0.7 * vmax, 0.3 * vmax
    if od:
        second_crossing = f"meas tran mid when v({far})={vil} rise=1 td={up}"
    else:
        second_crossing = f"meas tran down when v({far})={vil} fall=1 td={down}"
    return f"""two-way path
.model nfet NMOS(LEVEL=1 VTO={vth} KP={beta} LAMBDA=0.02)
.model bat54 D(IS=7.6e-9 N=1.05 CJO=10p)
Vref vref 0 {ref}
V5 v5 0 5
V33 v33 0 {main_v}
Vt vt 0 {vt}
Rb v5 g 200k
Cg g 0 100p
.ic v(g)={ref + vth}
Mref g g vref 0 nfet W=1u L=1u
Msw m g e 0 nfet W=1u L=1u
Rline m t {R_LINE + 2 * CONTACT_R}
Dpu v33 pu bat54
Rpe pu e {PULL_E}
{"" if od else f"Rswd v33 e {EXTRA}"}
Rpt vt t {PULL * pull_scale + R_BUF[target] + CONTACT_R}
Rpd t 0 {R_DOWN}
Ce e 0 {C_EMULATOR + CONTACT_PF}p
Cm m 0 {C_MIDDLE}p
Ct t 0 {C_BOARD + CONTACT_PF + c_load}p
{src}
.tran 0.5n 8u uic
.control
run
meas tran up when v({far})={vih} rise=1 td={up}
{second_crossing}
meas tran chip when v({far})={0.7 * vmax} rise=1 td={up}
meas tran low find v({far}) at={3.9e-6 if od else 0.95e-6}
meas tran emax max v(e) from=0.5u to=8u
meas tran tmax max v(t) from=0.5u to=8u
quit
.endc
.end
""", up, down


def run(case):
    text, up, down = deck(*case)
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "a.cir")
        with open(p, "w") as netlist:
            netlist.write(text)
        result = subprocess.run(["ngspice", "-b", p], capture_output=True, text=True, cwd=d)
    if result.returncode:
        diagnostic = result.stderr.strip() or result.stdout.strip()
        raise SystemExit(f"ngspice exited {result.returncode} for {case}\n{diagnostic[-1500:]}")
    m = {k: float(v) for k, v in re.findall(r"^(up|down|mid|chip|low|emax|tmax)\s*=\s*([-\d.e+]+)", result.stdout, re.M)}
    required = {"up", "chip", "low", "emax", "tmax", "down" if down is not None else "mid"}
    missing = sorted(k for k in required if k not in m or not math.isfinite(m[k]))
    if missing:
        raise SystemExit(f"no finite {', '.join(missing)} measurement for {case}\n{result.stderr[-1500:]}")
    rise_start = up if down is not None else m["mid"]
    measurements = {
        "rise": (m["up"] - rise_start) * 1e9,
        "chip": (m["chip"] - up) * 1e9,
        "low": m["low"], "emax": m["emax"], "tmax": m["tmax"],
    }
    if down is not None:
        measurements["fall"] = (m["down"] - down) * 1e9
    return case, measurements


def swd_mhz(target, icepi=False):
    """Fastest controller clock to check at each J3 sample, or the stand-in's own clock."""
    if icepi:
        return ICEPI_MHZ
    # The controller uses measured VT. Test /9 out to 1.82 and 4.05 V at J3 to cover both transitions.
    divider = 10 if target < 1.82 else 11 if target > 4.05 else 9
    return 150 / divider


def timing_limit_ns(drive, target, vt=None, core_mhz=None):
    if drive.startswith("od"):
        return 300  # I2C 30%-to-70% rise time
    two_cycles_ns = 2000 / (swd_mhz(target) if core_mhz is None else core_mhz)
    if drive == "send":
        # Reserve 20 ns of target setup before rising SWCLK OUT (design allowance).
        return two_cycles_ns - 20
    # SWCLK charges towards VT but must cross 70% of the target's supply.
    # Allow 13 ns of buffer delay (SN74LV4T125, SCLS749C p7, 1.8 V at 30 pF).
    if vt is None:
        vt = target
    clock_out_ns = 13 - CLOCK_RC_NS * math.log1p(-0.7 * target / vt)
    return two_cycles_ns - clock_out_ns - 20 - 10 - TRACK_DELAY_NS


def within_limits(drive, target, measured, vt=None, core_mhz=None):
    edge_ns = measured["rise"]
    if drive in ("send", "reply"):
        edge_ns = max(edge_ns, measured["fall"])
    low_limit = 0.8 if "reply" in drive else 0.3 * target
    return (edge_ns <= (1 - MARGIN) * timing_limit_ns(drive, target, vt, core_mhz)
            and measured["low"] <= low_limit
            and measured["emax"] <= 3.465
            and measured["tmax"] <= target + 0.3)


def cases():
    """SWD. I2C does not use this path any more: i2c_results()."""
    for drive, (target, vt), icepi in itertools.product(("send", "reply"), supplies(), (False, True)):
        for main_v, t, b, scale in itertools.product(MAIN_V, VTH, BETA, (1 - PULL_TOL, 1 + PULL_TOL)):
            yield target, t, b, drive, LOAD_SWD, vt, scale, main_v, icepi


def i2c_results(pool):
    """The fitted I2C path through K1, K2 and the TCA9517A: both directions at both ends of each setting's range. (setting, drive, T, measured, ok)"""
    if __package__:
        from . import pullup_study as study
    else:
        import pullup_study as study
    sweep = [(*case, drive) for case in study.bus.sweep() for drive in ("od_send", "od_reply")]
    return [(case[4], case[-1], case[0], m, ok) for case, m, ok in pool.map(study.transient, sweep)]


def main():
    groups = {}
    with cf.ThreadPoolExecutor(max_workers=int(os.environ.get("JOBS", 2))) as ex:
        for (target, _, _, drive, _, vt, _, _, icepi), measured in ex.map(run, cases()):
            groups.setdefault((drive, target, vt, icepi), []).append(measured)
        i2c = i2c_results(ex)
    print(f"{sum(map(len, groups.values()))} runs. Worst over U3 {MAIN_V} V, threshold, gain and ±{PULL_TOL:.1%} pull-ups. "
          f"Icepi I/O {ICEPI_V} V. Board load {C_BOARD:.1f} pF.")
    print(f"Fitted: {R_LINE:g} and {PULL:g} ohm on the target side, {EXTRA:g} ohm for SWD, {CONTACT_R} ohm a contact, {CONTACT_PF} pF a side. "
          f"External load: {LOAD_SWD:.0f} pF for SWD, {LOAD_I2C:.0f} pF for I2C (od_). "
          f"F2: ideal and {F2_R1_MAX} Ω at {DIGITAL_A * 1000:g} mA plus {ANALOG_A * 1000:g} mA above 1.82 V. "
          f"Keep {MARGIN:.0%} of each limit free.")
    print(f"{'case':9}{'supply':8}{'T_VT':>6}{'VT':>7}{'MHz':>7}{'limit ns':>10}{'rise ns':>9}{'to 70% ns':>11}{'fall ns':>9}{'low V':>8}{'emulator max V':>16}{'target max V':>14}")
    bad = []
    for (drive, target, vt, icepi), results in groups.items():
        w = {k: max(x[k] for x in results) for k in results[0]}
        fall = f"{w['fall']:.2f}" if "fall" in w else "—"
        supply = "Icepi" if icepi else "shared"
        core = swd_mhz(target, icepi)
        mhz = "—" if drive.startswith("od") else f"{core:.2f}"
        limit = timing_limit_ns(drive, target, vt, core)
        print(f"{drive:9}{supply:8}{target:6}{vt:7.3f}{mhz:>7}{limit:10.2f}{w['rise']:9.2f}{w['chip']:11.2f}{fall:>9}"
              f"{w['low']:8.3f}{w['emax']:16.3f}{w['tmax']:14.3f}")
        if not within_limits(drive, target, w, vt, core):
            bad.append(f"{drive} ({supply}) at T_VT={target} V, VT={vt:.3f} V")
    print(f"I2C through the repeater: {len(i2c)} runs. Limit {(1 - MARGIN) * timing_limit_ns('od_send', 3.3):.0f} ns from 30% to 70%")
    for key in sorted({r[:2] for r in i2c}):
        rows = [r for r in i2c if r[:2] == key]
        print(f"{key[1]:9}{key[0]:8} rise {max(r[3]['rise'] for r in rows):6.1f} ns, low {max(r[3]['low'] for r in rows):.3f} V")
        bad += [f"{key[1]} ({key[0]}) at T_VT={r[2]} V" for r in rows if not r[4]]
    print("Outside a limit: " + (", ".join(bad) or "none"))
    if "--check" in sys.argv and bad:
        sys.exit(1)


if __name__ == "__main__":
    main()
