#!/usr/bin/env python3
"""Simulate the two-way path (PCA9306 with a tracking reference) with ngspice.

  two_way_path.py            run every case and print the worst result for each
  JOBS=8 two_way_path.py     the same with 8 simulations at a time instead of 2
  two_way_path.py --check    also exit 1 if a receiver misses a level or timing limit

TI publishes no transistor model, so each switch is a level-1 NMOS fitted to the on-resistance table in the PCA9306
datasheet (SCPS113O p6). The threshold and gain are swept well beyond that fit. Results are only as good as the fit.
"""
import concurrent.futures as cf, itertools, math, os, re, subprocess, sys, tempfile

VT = (1.71, 1.8, 2.5, 3.3, 4.0, 5.0, 5.42)       # 5.42 V is the highest VT the voltage check lets through
VTH, BETA = (0.4, 0.6, 0.9), (0.035, 0.07, 0.10)   # V, A/V^2. Table fit: about 0.6 and 0.07
R_LINE = float(os.environ.get("R_LINE", 270))    # series resistor between the switch and the target
PULL = float(os.environ.get("PULL", 2700))       # pull-up on the target side
PULL_E = float(os.environ.get("PULL_E", 2200))   # pull-up on the emulator side, fed through a BAT54A diode
# Target pull-up buffer resistance estimated from loaded VOH (SN74LV4T125, SCLS749C p6).
# The model reuses its 5 V estimate at 4.0 and 5.42 V, which have no loaded VOH rows.
R_BUF = {1.71: 150, 1.8: 150, 2.5: 100, 3.3: 80, 4.0: 112, 5.0: 112, 5.42: 112}
R_DOWN = 100e3                                   # pull-down on the receiving line, loads the target side
EXTRA = float(os.environ.get("EXTRA", 6800))     # emulator-side pull-up the controller adds for SWD (push-pull cases)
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
MARGIN = 0.05                                    # part of every timing limit that must stay unused
C_MIDDLE = 6.25 + 1.75                           # between the PCA9306 and its 270 ohm resistor: its other half, pads and about 15 mm of track
# Flight time that the lumped model leaves out: SWCLK out and SWDIO back, each over this board, a 200 mm cable and the adapter
TRACK_DELAY_NS = float(os.environ.get("TRACK_DELAY_NS", 2 * (0.0059 * (TRACK_MM + 80 + 54) + 0.005 * 200)))


# SWCLK out: SN74LV4T125's largest delay (13 ns at 1.8 V, 30 pF, p7), then 220 ohm into UIO2's load, to 70%.
# The path through the two-way switch is off but still attached: at most 6 pF (SCPS113O p6) and 1.5 pF of track
CLOCK_OUT_NS = 13 + 0.220 * 1.2 * (sum(C_T["UIO2"].values()) + 7.5 + LOAD_SWD)


def deck(vt, vth, beta, drive, c_load):
    """c_load: pF outside this board, on top of C_BOARD. drive: 'send' emulator pushes, 'reply' target pushes, 'od_send'/'od_reply' pull low only."""
    ref = min(vt, 3.3)
    hi = 3.3 if "send" in drive else vt
    node = "e" if "send" in drive else "t"
    od = drive.startswith("od")
    if od:
        src = f"Vc c 0 PWL(0 5 4u 5 4.002u 0)\nS1 {node} 0 c 0 sw\n.model sw SW(VT=2.5 VH=0.1 RON=50 ROFF=1e9)"
        up, down = 4e-6, None
    else:
        src = f"Vd d 0 PULSE(0 {hi} 1u 2n 2n 1u 10u)\nRd d {node} 50"
        up, down = 1e-6, 2.002e-6
    far, vmax = ("t", vt) if node == "e" else ("e", 3.3)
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
V33 v33 0 3.3
Vt vt 0 {vt}
Rb v5 g 200k
Cg g 0 100p
.ic v(g)={ref + vth}
Mref g g vref 0 nfet W=1u L=1u
Msw m g e 0 nfet W=1u L=1u
Rline m t {R_LINE}
Dpu v33 pu bat54
Rpe pu e {PULL_E}
{"" if od else f"Rswd v33 e {EXTRA}"}
Rpt vt t {PULL + R_BUF[vt]}
Rpd t 0 {R_DOWN}
Ce e 0 {C_EMULATOR}p
Cm m 0 {C_MIDDLE}p
Ct t 0 {C_BOARD + c_load}p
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


def timing_limit_ns(drive, vt):
    if drive.startswith("od"):
        return 300  # I2C 30%-to-70% rise time
    divider = 9 if vt <= 4.0 else 10
    two_cycles_ns = 2 * divider * 1000 / 150  # 150 MHz controller clock
    if drive == "send":
        # Reserve 20 ns of target setup before rising SWCLK OUT (design allowance).
        return two_cycles_ns - 20
    # Turnaround rise to first ACK IN. Allow for outbound SWCLK, target and capture.
    return two_cycles_ns - CLOCK_OUT_NS - 20 - 10 - TRACK_DELAY_NS


def within_limits(drive, vt, measured):
    edge_ns = measured["rise"]
    if drive in ("send", "reply"):
        edge_ns = max(edge_ns, measured["fall"])
    low_limit = 0.8 if "reply" in drive else 0.3 * vt
    return (edge_ns <= (1 - MARGIN) * timing_limit_ns(drive, vt)
            and measured["low"] <= low_limit
            and measured["emax"] <= 3.465
            and measured["tmax"] <= vt + 0.3)


def main():
    cases = [(v, t, b, d, c) for v, t, b in itertools.product(VT, VTH, BETA)
             for d, c in (("send", LOAD_SWD), ("reply", LOAD_SWD), ("od_send", LOAD_I2C), ("od_reply", LOAD_I2C))]
    with cf.ThreadPoolExecutor(max_workers=int(os.environ.get("JOBS", 2))) as ex:
        res = list(ex.map(run, cases))
    print(f"{len(res)} runs. Worst over threshold and gain. This board's own load on the target side is {C_BOARD:.1f} pF.")
    print(f"External load: {LOAD_SWD:.0f} pF for SWD (send, reply), {LOAD_I2C:.0f} pF for I2C (od_). Limits: send {timing_limit_ns('send', 4):.1f} and "
          f"{timing_limit_ns('send', 5):.1f} ns, reply {timing_limit_ns('reply', 4):.1f} and {timing_limit_ns('reply', 5):.1f} ns up to and above 4 V, I2C 300 ns; "
          f"{MARGIN:.0%} of each must stay free.")
    print(f"{'case':9}{'VT':>6}{'rise ns':>9}{'to 70% ns':>11}{'fall ns':>9}{'low V':>8}{'emulator max V':>16}{'target max V':>14}")
    bad = []
    for d in ("send", "reply", "od_send", "od_reply"):
        for v in VT:
            r = [x for c, x in res if c[0] == v and c[3] == d]
            w = {k: max(x[k] for x in r) for k in r[0]}
            fall = f"{w['fall']:.2f}" if "fall" in w else "—"
            print(f"{d:9}{v:6}{w['rise']:9.2f}{w['chip']:11.2f}{fall:>9}{w['low']:8.3f}{w['emax']:16.3f}{w['tmax']:14.3f}")
            if not within_limits(d, v, w):
                bad.append(f"{d} at {v} V")
    print("Outside a limit: " + (", ".join(bad) or "none"))
    if "--check" in sys.argv and bad:
        sys.exit(1)


if __name__ == "__main__":
    main()
