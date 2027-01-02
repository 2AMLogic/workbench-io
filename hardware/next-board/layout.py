#!/usr/bin/env python3
"""Place, route and check the next board. Runs on KiCad's Python (pcbnew).

  layout.py --place [--moves N]   search for a placement with place.cpp, write placement.csv
  layout.py --dsn FILE            write the unrouted board for Freerouting
  layout.py                       build next-board.kicad_pcb from placement.csv and next-board.ses, fill and check it

Design only. The board has not been built or tested.
"""
import argparse, collections, csv, json, math, os, re, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parent / "lib")]
MAC = Path("/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints")
if MAC.is_dir():
    os.environ.setdefault("KICAD_FOOTPRINT_DIR", str(MAC))
import pcbnew                                                   # noqa: E402
import design as d                                              # noqa: E402
import generate as gen                                          # noqa: E402
from kicpcb import Board, Netlist, Rules                        # noqa: E402
from project import CLEARANCE, DRILL, POWER, TRACK, VIA         # noqa: E402

W, H = 200.0, 120.0
REAR = 20.0                                                     # strip behind the slot for the lights and test headers
LAYERS = int(os.environ.get("NB_LAYERS", "6"))
LIP = 4.0                                                       # extra board in front of the headers, for the contact names
BAR = 55.0                                                      # centre of the isolation gap
GAP = 1.75                                                      # half of it: no copper here
PLANES = {"GND", "GND_H", "+3V3", "+3V3_H"}
HOST = {"light_mcu", "light_uio", "light_ui", "light_link", "light_rows", "light_grid", "light_plain", "test_uio", "test_uo", "test_ui", "test_link", "usb", "rp", "flash", "host_ok", "slot", "ui_gate", "uio_hold", "uio_detect", "uio_return"}
HOT = {"BUCK_SW": 5, "VL_L1": 5, "VL_L2": 5, "VN_SW": 5, "VP_SW": 5, "HV_SW": 5, "VREG_LX": 5, "XIN": 4, "XOUT": 3, "XTAL2": 4, "USB_DP": 2, "USB_DM": 2, "USB_DP_C": 3, "USB_DM_C": 3,
       "PD_VBUS": 1.5, "VPD": 1.2, "5V_PD": 1.5, "HV_RAW": 1, "RP_DP": 2, "RP_DM": 2, "BUCK_FB": 3, "VL_FB": 3, "VN_FB": 3, "HV_FB": 3, "VP_FB": 3, "VWH_FB": 3, "VFP_R": 3, "VCL_R": 3, "VCL_B": 3, "GF_SCK": 2, "GF_DI": 2, "GF_DO": 2, "GF_CS_N": 2, "FPGA_CDONE": 2}
HOLES = [(4, 4), (W - 4, 4), (4, H - 4), (W - 4, H - 4), (65.5, H - 4)]


# KiCad's library has no 3D model for these. Library models of the same body size stand in, or a box made for this board
SHAPES = "${KICAD10_3DMODEL_DIR}/"
MODELS = {"RJ45_Hanrun_HR911105A": "${KIPRJMOD}/models/RJ45_envelope.step", "QFN-80-1EP_10x10mm": "${KIPRJMOD}/../main-board/models/RP2350B-clearance.step",
          "Texas_RTY_WQFN-16": SHAPES + "Package_DFN_QFN.3dshapes/QFN-16-1EP_4x4mm_P0.65mm_EP2.1x2.1mm.step", "QFN-48-1EP_7x7mm": SHAPES + "Package_DFN_QFN.3dshapes/QFN-48-1EP_7x7mm_P0.5mm_EP5.15x5.15mm.step",
          "QFN-24-1EP_4x4mm": SHAPES + "Package_DFN_QFN.3dshapes/QFN-24-1EP_4x4mm_P0.5mm_EP2.7x2.7mm.step",
          "Texas_HSOP-8-1EP_3.9x4.9mm": SHAPES + "Package_SO.3dshapes/HSOP-8-1EP_3.9x4.9mm_P1.27mm_EP2.41x3.1mm.step", "Texas_DGN0008D_VSSOP-8": SHAPES + "Package_SO.3dshapes/VSSOP-8_3x3mm_P0.65mm.step"}


GRID = (6.5, 12.0, 3.4)                                          # first light, and the step between columns
TESTS = (24.9, 6.15)                                             # first test header, and the step
HOST_TESTS = ("UIO", "UO", "UI", "LINK")
FIDUCIALS = [(3.4, 9.4), (W - 4, 11), (12, H + LIP - 4)]        # for the assembly machine: three, so a turned board is noticed
LOCAL_FIDUCIALS = {"FID4": (-7, -7), "FID5": (7, 7)}              # small ones at two corners of the controller, whose pads are 0.4 mm apart

NAMES = [(31.4, 3.1, 53.6, 4.9), (18.6, 10.7, 23.2, 31), (48, 10.7, 51, 31), (2.6, 11, 4.4, 31), (5, 8.7, 48.5, 10.5), (95.2, 7.0, 118, 10.3), (168.7, 7.0, 191.5, 10.3)]    # kept free for the names of lights and test pins


def fixed(nl):
    """{ref: (x, y, rotation)} of the connectors, buttons and lights."""
    by = collections.defaultdict(list)
    for r, c in nl.comps.items():
        by[c["value"]].append(r)
    one = lambda v: by[v][0]
    at = {one("Computer"): (3.1, REAR + 86, 270), one("Emulator daughterboard"): (17.5, REAR + 46, 180), one("BOOT"): (4.5, REAR + 76.5, 90), one("RESET"): (10, REAR + 76.5, 90),
          one("Controller debug"): (10, 2.9, 90),
          one("FAST PINS 1.2-5 V"): (75.5, H - 4.6, 90), one("WIDE PINS -12 to +24 V"): (176.86, H - 4.6, 270),
          one("Lights debug"): (20, 2.9, 90), one("STATE test"): (99, 5.44, 90), one("RAILS test"): (172.5, 5.44, 90),
          one("I/O controller debug"): (72, 2.9, 90), one("Guard program"): (88, 2.9, 90), one("10BASE-T TX"): (133, 17.2, 180), one("Power"): (152, 3.1, 180)}
    for k, v in enumerate(("HIGH POWER", "OUTPUTS ON", "FAULT")):
        at[one(v)] = (160 + 4.4 * k, 1.9, 0)
    for k, v in enumerate(("5V light", "3V3 light", "RUN light", "ARMED light", "HOLD")):
        at[one(v)] = (33.5 + 4.5 * k, 1.9, 0)
    for k, column in enumerate(d.LIGHT_GRID):                   # light n and header pair n share a row
        for n, name in enumerate(column):
            at[one(f"{name} light")] = (GRID[0] + GRID[2] * k, GRID[1] + 2.54 * n, 0)
    for k, title in enumerate(HOST_TESTS):
        at[one(f"{title} test")] = (TESTS[0] + TESTS[1] * k, GRID[1], 0)
    return at


def region(group, host):
    """Where the parts of a group may go: (x0, y0, x1, y1)."""
    if host:
        return 0.5, 0.5, BAR - GAP - 0.4, H - 0.5
    x0 = BAR + GAP + 0.4
    if re.match(r"cell_|protect_|pull_|ui_receive", group):
        return x0, REAR + 16, 165, H - 8
    if re.match(r"wide", group):
        return 138, REAR + 22, W - 0.5, H - 8
    if group in ("pd", "buck", "hv", "vn", "vp", "vwh"):
        return 118, 0.5, W - 0.5, REAR + 62
    return x0, 0.5, W - 0.5, H - 8


def sides(nl):
    """Which grounds a part touches decides its side."""
    host = {}
    for r, c in nl.comps.items():
        nets = set(c["pins"].values())
        host[r] = None if {"GND", "GND_H"} <= nets else "GND_H" in nets or "+3V3_H" in nets
    b = gen.build(gen.library(HERE))
    for g, refs in b.groups.items():
        for r in refs:
            if g in HOST:
                host[r] = True
    return host, b.groups


def footprints(nl):
    """{ref: (width, height, centre x, centre y, [(pad, x, y)])} at 0 degrees."""
    cache, out, scratch = {}, {}, Board("x", nl, Rules(), {"emulator_daughterboard": str(HERE.parent / "daughterboard/emulator_daughterboard.pretty")})
    for r, c in nl.comps.items():
        f = c["footprint"]
        if f not in cache:
            lib, item = f.split(":")
            fp = pcbnew.FootprintLoad(scratch.libdir(lib), item)
            b, mm = fp.GetCourtyard(pcbnew.F_CrtYd).BBox(), pcbnew.ToMM
            cache[f] = (mm(b.GetWidth()), mm(b.GetHeight()), mm(b.GetCenter().x), mm(b.GetCenter().y),
                        [(p.GetNumber(), mm(p.GetPosition().x), mm(p.GetPosition().y)) for p in fp.Pads() if p.GetNumber()])
        out[r] = cache[f]
    return out


def margin(w, h, pins):
    """Free space around a part for its tracks and vias."""
    return 1.4 if pins > 100 else 0.9 if pins > 40 else 0.5 if pins > 12 else 0.3 if pins > 4 else 0.12


def paths(nl):
    """The supply paths that carry current: (net, from, to, amperes). Each end is (part, pin)."""
    def find(net, value, other=None):
        for ref, c in nl.comps.items():
            if c["value"] == value and (other is None or other in c["pins"].values()):
                for n, x in c["pins"].items():
                    if x == net:
                        return ref, n
        raise SystemExit(f"no {value} on {net}")
    fast, wide = "FAST PINS 1.2-5 V", "WIDE PINS -12 to +24 V"
    return [("PD_VBUS", find("PD_VBUS", "Power"), find("PD_VBUS", "AO4407A"), 1.4), ("VPD", find("VPD", "AO4407A"), find("VPD", "LMR33630ADDA"), 1.4),
            ("BUCK_SW", find("BUCK_SW", "LMR33630ADDA"), find("BUCK_SW", "8.2uH 4A"), 2.0), ("5V_PD", find("5V_PD", "8.2uH 4A"), find("5V_PD", "PMEG045V050EPD"), 2.0),
            ("5V_IO", find("5V_IO", "PMEG045V050EPD"), find("5V_IO", "TPS631000DRL"), 0.7), ("5V_IO", find("5V_IO", "PMEG045V050EPD"), find("5V_IO", "TPS2553-1DBV"), 0.5),
            ("5V_IO", find("5V_IO", "PMEG045V050EPD"), find("5V_IO", "10uH 1.3A", "HV_SW"), 0.7), ("5V_IO", find("5V_IO", "PMEG045V050EPD"), find("5V_IO", "AP2112K-3.3"), 0.15),
            ("5V_IO", find("5V_IO", "PMEG6010CEH", "5V_ISO"), find("5V_IO", "AP2112K-3.3"), 0.3),
            ("VL", find("VL", "TPS631000DRL"), find("VL", "TPS22950CDDC"), 0.6), ("VCC_IO", find("VCC_IO", "TPS22950CDDC"), find("VCC_IO", fast), 0.5),
            ("5V_SW", find("5V_SW", "TPS2553-1DBV"), find("5V_SW", fast), 0.5), ("VCC_HV", find("VCC_HV", "TPS26600PWP"), find("VCC_HV", wide), 0.15),
            ("VBUS_ISO", find("VBUS_ISO", "TPS22950CDDC"), find("VBUS_ISO", "NXE2S0505MC"), 0.5),
            *(("VCLAMP", find("VCLAMP", "NSR0530P2", f"N_{x}"), find("VCLAMP", "MJD45H11"), 0.25) for x in ("UO0", "UI0", "UIO0"))]


def problem(nl, start=None):
    """The text that place.cpp reads, and the order of the parts."""
    at, fps = fixed(nl), footprints(nl)
    host, groups = sides(nl)
    group = {r: g for g, rs in groups.items() for r in rs}
    isos = [r for g, rs in groups.items() if g.startswith("iso") and g != "iso_power" for r in rs if nl.comps[r]["value"].startswith("ISO776")]
    for k, r in enumerate(isos):
        at[r] = (BAR, REAR + 24.0 + 8.2 * k, 0)
    nxe = next(r for r, c in nl.comps.items() if c["value"] == "NXE2S0505MC")
    at[nxe] = (BAR, REAR + 89.0, 90)                                 # inputs 1 and 3 on the left of the gap, outputs 7 and 8 on the right
    refs, lines = list(nl.comps), []
    index = {r: i for i, r in enumerate(refs)}
    for r in refs:
        w, h, ox, oy, pads = fps[r]
        g = group[r]
        box = region(g, host[r])
        if r in at:
            x, y, rot = at[r]
        elif start:
            x, y, rot = start[r]
        else:
            x, y, rot = -999, 0, 0
        m = margin(w, h, len(pads)) if r[0] != "J" else 0.3
        lines.append(f"P {r} {w:.3f} {h:.3f} {ox:.3f} {oy:.3f} {int(r in at)} {x} {y} {int(rot) // 90} {' '.join(map(str, box))} {m}")
    chip = next(r for r, c in nl.comps.items() if c["value"] == "RP2350B")
    for k, mark in enumerate(LOCAL_FIDUCIALS):
        index[mark] = len(refs) + k
        x, y, _ = (start or {}).get(mark, (-999, 0, 0))
        lines.append(f"P {mark} 1.5 1.5 0 0 0 {x} {y} 0 {' '.join(map(str, region('rp', True)))} 0.1")
    for k, (x, y) in enumerate(HOLES):
        lines.append(f"P hole{k} 6.4 6.4 0 0 1 {x} {y} 0 0 0 {W} {H} 0.3")
    for k, (x, y) in enumerate(FIDUCIALS):
        lines.append(f"P fiducial{k} 2.6 2.6 0 0 1 {x} {y} 0 0 0 {W} {H + LIP} 0.3")
    for k, (x0, y0, x1, y1) in enumerate(NAMES):
        lines.append(f"P names{k} {x1 - x0:.2f} {y1 - y0:.2f} 0 0 1 {(x0 + x1) / 2:.2f} {(y0 + y1) / 2:.2f} 0 0 0 {W} {H + LIP} 0")
    lines.append(f"P barrier {2 * GAP} {H} 0 0 1 {BAR} {H / 2} 0 0 0 {W} {H} 0.2")
    pad = lambda r, n: next(((x, y) for num, x, y in fps[r][4] if num == n), None)
    nets = collections.defaultdict(list)
    for r, c in nl.comps.items():
        for n, net in c["pins"].items():
            for num, x, y in fps[r][4]:
                if num == n:
                    nets[net].append((r, x, y))
    for net, pins in nets.items():
        if net in PLANES or net.startswith("unconnected") or len({r for r, _, _ in pins}) < 2:
            continue
        weight = HOT.get(net, 0.35 if net in POWER or len(pins) > 9 else 1.3 if net[:2] in ("N_", "S_", "B_", "A_") or re.fullmatch(r"UIO\d", net) else 1)
        lines.append(f"N {weight}")
        lines += [f"C {index[r]} {x:.3f} {y:.3f}" for r, x, y in pins]
    for mark, (x, y) in LOCAL_FIDUCIALS.items():
        lines += ["N 4", f"C {index[mark]} 0 0", f"C {index[chip]} {x} {y}"]
    for net, a, z, _ in paths(nl):                              # short, wide supply paths
        for (r1, n1), (r2, n2) in ((a, z),):
            (x1, y1), (x2, y2) = pad(r1, n1), pad(r2, n2)
            lines += ["N 1.5", f"C {index[r1]} {x1:.3f} {y1:.3f}", f"C {index[r2]} {x2:.3f} {y2:.3f}"]
    # Tie each bypass capacitor to one supply pin of a chip in its own group, taking the pins in turn
    for g, rs in groups.items():
        chips = [r for r in rs if r[0] in "UQJ"]
        turn = collections.Counter()
        for c in (r for r in rs if r[0] == "C"):
            pins = nl.comps[c]["pins"]
            rail = next((x for x in pins.values() if x not in ("GND", "GND_H")), None)
            ground = next((x for x in pins.values() if x in ("GND", "GND_H")), None)
            if not rail or not ground or not (rail in PLANES or rail in POWER):
                continue
            want = [(r, *pad(r, n)) for r in chips for n, x in nl.comps[r]["pins"].items() if x == rail and pad(r, n)]
            if not want:
                continue
            spots = want if len(chips) > 1 or len(want) < 4 else want
            r, x, y = spots[turn[rail] * max(1, len(spots) // max(1, sum(1 for q in rs if q[0] == "C" and rail in nl.comps[q]["pins"].values()))) % len(spots)]
            turn[rail] += 1
            cx, cy = pad(c, next(n for n, v in pins.items() if v == rail))
            lines += ["N 2.2", f"C {index[c]} {cx:.3f} {cy:.3f}", f"C {index[r]} {x:.3f} {y:.3f}"]
            if g in ("buck", "vp", "vn", "vl", "hv", "rp"):
                gx, gy = pad(c, next(n for n, v in pins.items() if v == ground))
                near = [(abs(px - x) + abs(py - y), px, py) for n, v in nl.comps[r]["pins"].items() if v == ground for num, px, py in fps[r][4] if num == n]
                if near:
                    _, px, py = min(near)
                    lines += ["N 1", f"C {index[c]} {gx:.3f} {gy:.3f}", f"C {index[r]} {px:.3f} {py:.3f}"]
    return "\n".join(lines) + "\n", refs


def netlist(folder):
    out = Path(folder) / "next-board.net"
    subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr", "-o", str(out), str(HERE / "next-board.kicad_sch")], check=True, stdout=subprocess.DEVNULL)
    return Netlist(str(out))


def read_placement():
    with open(HERE / "placement.csv", encoding="utf-8", newline="") as f:
        return {r["ref"]: (float(r["x"]), float(r["y"]), int(r["rotation"])) for r in csv.DictReader(f)}


def place(nl, moves, seeds, start, warm=0.0):
    with tempfile.TemporaryDirectory() as t:
        exe = Path(t) / "place"
        subprocess.run(["c++", "-O3", "-march=native", "-std=c++17", "-o", str(exe), str(HERE / "place.cpp")], check=True)
        text, refs = problem(nl, start)
        runs = [subprocess.Popen([str(exe), str(moves), str(s), str(warm)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for s in range(1, seeds + 1)]
        for p in runs:
            p.stdin.write(text); p.stdin.close()
        best = None
        for p in runs:
            out, err = p.stdout.read(), p.stderr.read()
            p.wait()
            m = re.search(r"wire (\d+) overlap ([\d.]+)", err)
            score = float(m[1]) + 2000 * float(m[2])
            print(err.splitlines()[0], flush=True)
            if best is None or score < best[0]:
                best = (score, out, err)
    print("\n".join(best[2].splitlines()[1:]))
    with open(HERE / "placement.csv", "w", encoding="utf-8", newline="") as f:
        f.write("ref,x,y,rotation\n")
        for line in best[1].splitlines():
            r, x, y, rot = line.split()
            if r in nl.comps or r in LOCAL_FIDUCIALS:
                f.write(f"{r},{float(x):.2f},{float(y):.2f},{rot}\n")


def assign(cost):
    """Hungarian method: the column for each row with the least total cost."""
    n, m, inf = len(cost), len(cost[0]), float("inf")
    u, v, p, way = [0.0] * (n + 1), [0.0] * (m + 1), [0] * (m + 1), [0] * (m + 1)
    for i in range(1, n + 1):
        p[0], j0, low, used = i, 0, [inf] * (m + 1), [False] * (m + 1)
        while True:
            used[j0] = True
            i0, delta, j1 = p[j0], inf, 0
            for j in range(1, m + 1):
                if not used[j]:
                    cur = cost[i0 - 1][j - 1] - u[i0] - v[j]
                    if cur < low[j]:
                        low[j], way[j] = cur, j0
                    if low[j] < delta:
                        delta, j1 = low[j], j
            for j in range(m + 1):
                if used[j]:
                    u[p[j]] += delta; v[j] -= delta
                else:
                    low[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while j0:
            p[j0] = p[way[j0]]; j0 = way[j0]
    out = [0] * n
    for j in range(1, m + 1):
        if p[j]:
            out[p[j] - 1] = j - 1
    return out


def choose_pins(nl):
    """Give the interchangeable pins the order with the shortest wires at the present placement. Writes pins.json."""
    b = board(nl)
    where = collections.defaultdict(list)
    for r, fp in b.parts.items():
        for p in fp.Pads():
            if p.GetNetname():
                where[p.GetNetname()].append((r, p.GetNumber(), pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)))
    spot = {(r, n): (x, y) for v in where.values() for r, n, x, y in v}
    for r, fp in b.parts.items():                               # pins without a net too
        for p in fp.Pads():
            spot[r, p.GetNumber()] = (pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y))
    num = lambda r: int(re.sub(r"\D", "", r))
    chips = lambda value: sorted((r for r, c in nl.comps.items() if c["value"] == value), key=num)

    def far(net, own, x, y):
        others = [(a, c) for r, _, a, c in where.get(net, ()) if r not in own]
        return min((abs(a - x) + abs(c - y) + 0.02 * ((a - x) ** 2 + (c - y) ** 2) for a, c in others), default=0)

    def solve(names, slots, own, alias=lambda n: [n]):
        """slots: for each place, the pads it uses. alias: the nets on those pads."""
        cost = [[sum(far(net, own, *spot[s]) for net, s in zip(alias(n), pads)) if n else 0 for pads in slots] for n in names]
        col = assign(cost)
        out = [None] * len(slots)
        for n, c in zip(names, col):
            out[c] = n
        return out, sum(cost[i][c] for i, c in enumerate(col))

    iso = chips("ISO7763DBQ")
    fwd = [((r, str(h)), (r, str(t))) for r in iso for h, t in ((2, 15), (3, 14), (4, 13))]
    back = [((r, str(h)), (r, str(t))) for r in iso for h, t in ((5, 12), (6, 11), (7, 10))]
    fpga = chips("ICE40HX4K-TQ144")[0]
    best, total = {}, {}
    # The routing logic can follow, so only the computer side counts for its lanes
    best["TO_IO"], total["TO_IO"] = solve(d.TO_IO, fwd, set(iso), lambda n: [n])
    best["TO_HOST"], total["TO_HOST"] = solve(d.TO_HOST, back, set(iso), lambda n: [n.replace("X_", "H_")])
    lane = {}
    for names, slots in ((best["TO_IO"], fwd), (best["TO_HOST"], back)):
        for n, (_, t) in zip(names, slots):
            if n:
                lane["X_" + n.replace("H_", "").replace("X_", "")] = spot[t]
    for n, (x, y) in lane.items():
        where[n] = [(r, p, a, c) for r, p, a, c in where[n] if r not in iso] + [("lane", "", x, y)]
    latch = [r for r in chips("74HC595PW") if nl.comps[r]["pins"]["12"] == "RCLK_SIG_G"]
    outs = [((r, str(p)),) for r in latch for p in (15, 1, 2, 3, 4, 5, 6, 7)]
    best["SIGNAL_BITS"], total["SIGNAL_BITS"] = solve(d.SIGNAL_BITS, outs, set(latch))
    pins = [p for p in sorted({*d._west, *d._south, *d._east, *d._north}) if p != 21]
    names = [n for p, n in d.FPGA.items() if p != 21]
    got, total["FPGA"] = solve(names, [((fpga, str(p)),) for p in pins], {fpga})
    best["FPGA"] = {"21": "FPGA_CLK", **{str(p): n for p, n in zip(pins, got) if n}}
    guard = chips("ICE40UP5K-SG48")[0]
    got, total["GUARD"] = solve(d.GUARD_NETS, [((guard, str(p)),) for p in d._guard], {guard})
    best["GUARD"] = {str(p): n for p, n in zip(d._guard, got) if n}
    (HERE / "pins.json").write_text(json.dumps(best, indent=1) + "\n", encoding="utf-8")
    print({k: round(v) for k, v in total.items()})


def board(nl):
    """The placed board with planes, texts and holes, without tracks."""
    rules = Rules(layers=LAYERS, clearance=CLEARANCE, track=TRACK, via_drill=DRILL, via_dia=VIA, hole=0.2, pth=0.15)
    b = Board("next-board", nl, rules, {"emulator_daughterboard": str(HERE.parent / "daughterboard/emulator_daughterboard.pretty")})
    b.outline(W, H + LIP, 3.0)
    spots = read_placement()
    at = {r: v for r, v in spots.items() if r not in LOCAL_FIDUCIALS}
    if set(at) != set(nl.comps):
        raise SystemExit("placement.csv is out of date: run layout.py --place")
    for r in nl.comps:
        b.place(r, *at[r], hide_ref=True)
    slot = next(fp for fp in b.pcb.GetFootprints() if fp.GetValue() == "Emulator daughterboard")
    slot.SetField("MPN", ""); slot.GetField("MPN").SetVisible(False)   # the schematic has the field, empty: nothing is bought for it
    for r, c in nl.comps.items():
        for part, model in MODELS.items():
            if c["footprint"].split(":")[1].startswith(part):
                b.model(r, model)
    for k, (x, y) in enumerate(HOLES):
        b.add(f"H{k + 1}", "MountingHole:MountingHole_3.2mm_M3", x, y)
        b.parts[f"H{k + 1}"].Reference().SetVisible(False)
    for k, (x, y) in enumerate(FIDUCIALS):
        b.add(f"FID{k + 1}", "Fiducial:Fiducial_1mm_Mask2mm", x, y)
        b.parts[f"FID{k + 1}"].Reference().SetVisible(False)
    for mark in LOCAL_FIDUCIALS:
        if mark in spots:                                       # a placement from before they were added has none
            b.add(mark, "Fiducial:Fiducial_0.5mm_Mask1mm", *spots[mark][:2])
            b.parts[mark].Reference().SetVisible(False)
    host, target = (0.5, 0.5, BAR - GAP, H + LIP - 0.5), (BAR + GAP, 0.5, W - 0.5, H + LIP - 0.5)
    for side, g, v in ((host, "GND_H", "+3V3_H"), (target, "GND", "+3V3")):
        b.zone(g, 2, side)
        b.zone(v, 3 if LAYERS == 4 else 5, side)
    keep_out(b, [(BAR - GAP, -1), (BAR + GAP, -1), (BAR + GAP, H + LIP + 1), (BAR - GAP, H + LIP + 1)])
    for x, y, r in [(x, y, 1.3) for x, y in FIDUCIALS] + [(*spots[m][:2], 0.8) for m in LOCAL_FIDUCIALS if m in spots]:    # bare board around each mark
        keep_out(b, [(x + r * math.cos(k * math.pi / 8), y + r * math.sin(k * math.pi / 8)) for k in range(16)], top_only=True)
    for x, y in HOLES:
        keep_out(b, [(x + 3.3 * math.cos(k * math.pi / 8), y + 3.3 * math.sin(k * math.pi / 8)) for k in range(16)])
    for r, fp in b.parts.items():                               # heat and ground vias under the exposed pads
        pads = [p for p in fp.Pads() if p.GetNetname() and p.IsOnLayer(pcbnew.F_Cu) and p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD]
        if len(pads) < 6 or r[0] == "J" or any(p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH for p in fp.Pads()):
            continue
        big = max(pads, key=lambda p: p.GetSize().x * p.GetSize().y)
        side = min(pcbnew.ToMM(big.GetSize().x), pcbnew.ToMM(big.GetSize().y))
        if side >= 0.95 and (big.GetPosition() - fp.GetPosition()).EuclideanNorm() < pcbnew.FromMM(0.3):
            b.via_grid(r, big.GetNumber(), *((0.8, 4) if side > 3 else (0.75, 3) if side > 2 else (0.7, 2) if side > 1.2 else (0.5, 1)))
    b.via_grid(next(r for r, c in nl.comps.items() if c["value"] == "MJD45H11"), "2", 1.1, 4)      # the clamp transistor's tab heats the ground plane
    widen(b, nl, before=True)
    return b


def keep_out(b, pts, top_only=False):
    """No copper in this polygon, on any layer or on the top only."""
    z = pcbnew.ZONE(b.pcb)
    z.SetIsRuleArea(True)
    layers = pcbnew.LSET() if top_only else pcbnew.LSET.AllCuMask(LAYERS)
    layers.AddLayer(pcbnew.F_Cu)
    z.SetLayerSet(layers)
    z.SetDoNotAllowTracks(True); z.SetDoNotAllowVias(True); z.SetDoNotAllowZoneFills(True); z.SetDoNotAllowPads(False); z.SetDoNotAllowFootprints(False)
    z.Outline().NewOutline()
    for x, y in pts:
        z.Outline().Append(pcbnew.VECTOR2I_MM(x, y))
    b._identify(z, "keep out", *pts[0])
    b.pcb.Add(z)


def export_dsn(b, path):
    """Write the board for Freerouting, with what KiCad's export leaves out."""
    pcb = Path(path).with_suffix(".kicad_pcb")
    b.save(str(pcb))
    pcb.with_suffix(".kicad_pro").write_text(gen.project("next-board"), encoding="utf-8")
    # In a new process: this one keeps the project settings it had before the file above was written
    subprocess.run([sys.executable, "-c", "import pcbnew, sys; sys.exit(not pcbnew.ExportSpecctraDSN(pcbnew.LoadBoard(sys.argv[1]), sys.argv[2]))", str(pcb), str(path)],
                   check=True, stderr=subprocess.DEVNULL)
    text = Path(path).read_text(encoding="utf-8")
    text = re.sub(r"(\(layer In\d\.(?:GND|PWR)\s+\(type )signal", r"\1power", text)
    i = 200                                                     # the router keeps less than the edge rule from the outline
    w, h = round(W * 1000), round((H + LIP) * 1000)
    text, n = re.subn(r"\(boundary\s+\(path pcb 0 [^)]*\)\s*\)", f"(boundary (path pcb 0  {i} -{i}  {w - i} -{i}  {w - i} -{h - i}  {i} -{h - i}  {i} -{i}))", text)
    assert n == 1, "expected one outline"
    Path(path).write_text(re.sub(r'^\(pcb "[^"]*"', f'(pcb "{Path(path).name}"', text), encoding="utf-8")


DRU = """(version 1)
# The USB-C socket's own land pattern puts ground pads 0.19 mm from its locating holes
(rule "USB-C locating holes"
  (condition "A.Pad_Type == 'NPTH, mechanical' || B.Pad_Type == 'NPTH, mechanical'")
  (constraint hole_clearance (min 0.19mm)))
"""


def labels(b, nl):
    """Names on the board. Each goes to the free place nearest to where it is wanted."""
    taken = []
    for fp in b.pcb.GetFootprints():
        c = fp.GetCourtyard(pcbnew.F_CrtYd)
        box = c.BBox() if c.OutlineCount() else fp.GetBoundingBox(False)
        taken.append([pcbnew.ToMM(v) for v in (box.GetLeft(), box.GetTop(), box.GetRight(), box.GetBottom())])
        if fp.GetValue() == "Emulator daughterboard":            # the middle of the slot is free
            x0, y0, x1, y1 = taken.pop()
            taken += [[x0, y0, x0 + 5.5, y1], [x1 - 5.5, y0, x1, y1]]

    def put(text, x, y, size=1.0, angle=0, move=9.0, bold=1.0):
        w, h = (1.05 if text.startswith("POWER") else 0.93) * size * len(text) * (0.95 if len(text) > 3 else 1.05), 1.25 * size
        if angle:
            w, h = h, w
        best = None
        n = int(move / 0.25)
        for i in range(-n, n + 1):
            for j in range(-n, n + 1):
                cx, cy = x + i * 0.25, y + j * 0.25
                box = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
                if box[0] < 0.6 or box[1] < 0.6 or box[2] > W - 0.6 or box[3] > H + LIP - 0.4:
                    continue
                if (best is None or i * i + j * j < best[0]) and not any(box[0] < t[2] and box[2] > t[0] and box[1] < t[3] and box[3] > t[1] for t in taken):
                    best = (i * i + j * j, cx, cy, box)
        if best is None:
            print(f"  no room for the label {text}")
            return
        q = best[3]
        taken.append([q[0] - 0.5, q[1] - 0.3, q[2] + 0.5, q[3] + 0.3])
        b.text(text, best[1], best[2], size=size, thickness=0.15 * size * bold, angle=angle)

    at = {nl.comps[r]["value"]: b.parts[r] for r in nl.comps if r[0] in "JD" or r.startswith("SW")}
    place_of = lambda v: (pcbnew.ToMM(at[v].GetPosition().x), pcbnew.ToMM(at[v].GetPosition().y))
    for value, header in (("FAST PINS 1.2-5 V", d.FAST_HEADER), ("WIDE PINS -12 to +24 V", d.WIDE_HEADER)):
        x, _ = place_of(value)
        way = -1 if value.startswith("WIDE") else 1             # a socket is numbered from the other end
        for i, n in enumerate(header):                          # left of each pair: the contact nearest the edge
            b.text("-" if n == "KEY" else n, x + way * 2.54 * (i // 2) + (-0.6 if i % 2 == 0 else 0.6), H + LIP - 2.0, size=0.62, thickness=0.11, angle=90)
        end = x + way * 2.54 * (len(header) // 2 - 1)
        taken.append([min(x, end) - 2, H, max(x, end) + 2, H + LIP])
    def small(text, x, y, angle=0, size=0.7):                   # names in fixed places beside the lights and test pins
        b.text(text, x, y, size=size, thickness=0.17 * size, angle=angle)
        w, h = 0.95 * size * len(text), 1.3 * size
        w, h = (h, w) if angle else (w, h)
        taken.append([x - w / 2, y - h / 2, x + w / 2, y + h / 2])
    for n in range(8):
        y = GRID[1] + 2.54 * n
        small(str(n), GRID[0] - 2.8, y, size=0.9)
        small(d.STATE[n], GRID[0] + 3 * GRID[2] + 4.2, y)
        small(d.TEST_HEADERS["LINK"][n][0], TESTS[0] + 3 * TESTS[1] + 6.1, y)
    for k, t in enumerate(("UIO", "UO", "UI")):
        small(t, GRID[0] + GRID[2] * k, GRID[1] - 2.2, size=0.9)
    for k, t in enumerate(HOST_TESTS):
        small(t, TESTS[0] + k * TESTS[1] + 0.2, GRID[1] - 2.4, size=0.9); small("G", TESTS[0] + k * TESTS[1] + 3.1, GRID[1] - 2.4, size=0.9)
    for title in ("STATE", "RAILS"):
        x, y = place_of(f"{title} test")
        for n, (name, _, _) in enumerate(d.TEST_HEADERS[title]):
            small(name, x + 2.54 * n, y + 3.2, 90)
        small("G", x + 7 * 2.54 + 2.3, y - 2.54); small(title, x - 2.6, y + 3.2, 90, 0.9)
    x, y = place_of("Emulator daughterboard")
    for k, (t, z) in enumerate((("workbench-io", 1.7), ("next board", 1.7), ("", 1), ("", 1), ("", 1), ("", 1), ("EMULATOR", 1.5), ("SLOT", 1.5))):
        if t:
            put(t, x, y - 11 + 2.6 * k, z, move=1)
    put("design only, not built or tested", 30, H + 1.2, 1.1, move=14)
    put("FAST PINS", 62.5, H + 0.9, 1.1, bold=1.3, move=3); put("1.2 to 5 V", 62.5, H + 2.7, 1.0, move=3)
    put("WIDE PINS", 189, H - 4.5, 1.2, bold=1.3); put("-12 to +24 V", 189, H - 2.5, 1.1); put("odd left, even right", 188, H + 2.6, 0.7, move=5)
    for value, text, dx, dy in (("Computer", "COMPUTER", 6.5, 7), ("10BASE-T TX", "10BASE-T TX", -4, 9), ("Power", "POWER 9-15 V", 15, 9),
                                ("Controller debug", "CTRL SWD", 2.5, 3), ("I/O controller debug", "I/O SWD", 4, 3), ("Guard program", "GUARD", 3, 3),
                                ("HOLD", "HOLD", 0, 2.1), ("5V light", "5V", 0, 2.1), ("3V3 light", "3V3", 0, 2.1), ("RUN light", "RUN", 0, 2.1), ("ARMED light", "ARMED", 0, 2.1), ("Lights debug", "LIGHT SWD", 4, 3), ("HIGH POWER", "PD", 0, 2.2), ("OUTPUTS ON", "ON", 0, 2.2), ("FAULT", "FAULT", 0, 2.2)):
        x, y = place_of(value)
        put(text, x + dx, y + dy, move=16, size=0.85 if value in ("HIGH POWER", "OUTPUTS ON", "FAULT", "HOLD", "5V light", "3V3 light", "RUN light", "ARMED light", "10BASE-T TX") else 1.0)
    for value, dx in (("BOOT", -2.6), ("RESET", 2.8)):           # beside the buttons: below them is the USB-C connector
        x, y = place_of(value)
        put(value, x + dx, y, 0.85, angle=90, move=2)
    put("ISOLATION", BAR, 22, 1.2, angle=90, move=12); put("COMPUTER SIDE", 24, 112, 1.0, move=16); put("TARGET SIDE", 66, 14, 1.0)


INNER_OUTER = (0.035, 0.035)                                     # copper thickness in mm. Thinner inner copper would not carry the 1.4 A supplies


def capacity(w, outer):
    """Amperes for a 20 C rise, by IPC-2221."""
    return (0.048 if outer else 0.024) * 20 ** 0.44 * (w * INNER_OUTER[outer] / 0.0254 ** 2) ** 0.725


VIA_AMPS = capacity(math.pi * DRILL * 0.025 / 0.035, False)      # one via, 25 um of plating


def copper(b, nl):
    """For each supply path, the best single route: voltage drop, and its weakest section against the current it carries."""
    import heapq
    rows = []
    for net, a, z, amps in paths(nl):
        links = collections.defaultdict(list)
        key = lambda p, layer: (round(pcbnew.ToMM(p.x), 2), round(pcbnew.ToMM(p.y), 2), layer)
        cu = [n for n in range(64) if pcbnew.IsCopperLayer(n) and b.pcb.IsLayerEnabled(n)]
        tracks = [t for t in b.pcb.GetTracks() if t.GetNetname() == net]
        for t in tracks:
            if t.Type() == pcbnew.PCB_VIA_T:
                near = sum(1 for o in tracks if o.Type() == pcbnew.PCB_VIA_T and (o.GetPosition() - t.GetPosition()).EuclideanNorm() < pcbnew.FromMM(1.5))
                hub = key(t.GetPosition(), cu[0])
                for n in cu[1:]:
                    there = key(t.GetPosition(), n)
                    links[hub].append((there, 0.001, VIA_AMPS * near, f"{near} via" + "s" * (near > 1))); links[there].append((hub, 0.001, VIA_AMPS * near, f"{near} via" + "s" * (near > 1)))
            else:
                p, q = key(t.GetStart(), t.GetLayer()), key(t.GetEnd(), t.GetLayer())
                w, length, outer = pcbnew.ToMM(t.GetWidth()), pcbnew.ToMM(t.GetLength()), t.GetLayer() in (pcbnew.F_Cu, pcbnew.B_Cu)
                ohm = 1.75e-5 * length / (w * INNER_OUTER[outer])
                for m, o in ((p, q), (q, p)):
                    links[m].append((o, ohm, capacity(w, outer), f"{w:.2f} mm {'outer' if outer else 'inner'}"))
        for r, fp in b.parts.items():
            for p in fp.Pads():
                if p.GetNetname() == net:                       # every track end inside a pad meets there
                    for node in list(links):
                        if isinstance(node, tuple) and p.IsOnLayer(node[2]) and p.HitTest(pcbnew.VECTOR2I_MM(node[0], node[1])):
                            links[f"{r}.{p.GetNumber()}"].append((node, 0.0, 99.0, "")); links[node].append((f"{r}.{p.GetNumber()}", 0.0, 99.0, ""))
        start, goal = f"{a[0]}.{a[1]}", f"{z[0]}.{z[1]}"
        best, queue = {start: 0.0}, [(0.0, 99.0, "", start, start)]
        while queue:
            ohm, weak, what, _, node = heapq.heappop(queue)
            if node == goal:
                rows.append((net, start, goal, amps, 1000 * ohm * amps, what, weak))
                break
            if ohm > best.get(node, 1e9):
                continue
            for other, x, can, name in links[node]:
                if ohm + x < best.get(other, 1e9):
                    best[other] = ohm + x
                    heapq.heappush(queue, (ohm + x, *min((weak, what), (can, name)), str(other), other))
        else:
            raise SystemExit(f"{net} {start} to {goal}: no track route")
    return rows


def isolation(pcb):
    """Closest approach of computer-side and target-side copper on each layer, as {layer: (mm, x, y)}. Stops if a net or item crosses."""
    mm, edge = pcbnew.ToMM, pcbnew.FromMM(BAR)
    side, out = {}, {}
    for fp in pcb.GetFootprints():
        for p in fp.Pads():
            left = p.GetPosition().x < edge
            if p.GetNetname() and side.setdefault(p.GetNetname(), left) != left:
                raise SystemExit(f"{p.GetNetname()} has pads on both sides of the gap")
    for n in [n for n in range(64) if pcbnew.IsCopperLayer(n) and pcb.IsLayerEnabled(n)]:
        near = {True: [], False: []}
        items = [t for t in pcb.GetTracks() if t.IsOnLayer(n)] + [p for fp in pcb.GetFootprints() for p in fp.Pads() if p.IsOnLayer(n)]
        for it in items:
            box, left = it.GetBoundingBox(), it.GetPosition().x < edge
            if (box.GetRight() > edge) if left else (box.GetLeft() < edge) or side.get(it.GetNetname(), left) != left:
                raise SystemExit(f"{it.GetNetname()} reaches the other side of the gap on {pcb.GetLayerName(n)}")
            near[left].append((mm(box.GetRight() if left else box.GetLeft()), mm(box.Centre().y), mm(box.GetHeight()) / 2))
        for z in pcb.Zones():
            if z.IsOnLayer(n) and not z.GetIsRuleArea():
                poly = z.GetFilledPolysList(n)
                for k in range(poly.OutlineCount()):
                    line = poly.Outline(k)
                    pts = [line.CPoint(q) for q in range(line.PointCount())]
                    left = pts[0].x < edge
                    if any((q.x < edge) != left for q in pts):
                        raise SystemExit(f"a pour crosses the gap on {pcb.GetLayerName(n)}")
                    for a, c in zip(pts, pts[1:] + pts[:1]):
                        near[left].append((mm(max(a.x, c.x) if left else min(a.x, c.x)), mm((a.y + c.y) / 2), abs(mm(a.y - c.y)) / 2))
        a = [q for q in near[True] if q[0] > BAR - 8]; c = [q for q in near[False] if q[0] < BAR + 8]
        if a and c:                                             # boxes, so never more than the true distance
            d, x, y = min((math.hypot(v[0] - u[0], max(0.0, abs(u[1] - v[1]) - u[2] - v[2])), (u[0] + v[0]) / 2, (u[1] + v[1]) / 2) for u in a for v in c)
            out[pcb.GetLayerName(n)] = (d, x, y)
            if d < 2 * GAP - 0.005:
                raise SystemExit(f"only {d:.2f} mm across the gap on {pcb.GetLayerName(n)} at ({x:.1f}, {y:.1f})")
    return out


def report(r, tracks, vias, gaps, rows):
    """Write the results into docs/next-board.md."""
    doc = HERE.parents[1] / "docs/next-board.md"
    version = subprocess.run(["kicad-cli", "version"], capture_output=True, text=True).stdout.strip()
    text = [f"Checked with KiCad {version} by `hardware/next-board/layout.py`, with zones refilled and the board compared to the schematic:",
            f"{len(r['unconnected_items'])} unconnected items, {len(r['violations'])} rule findings and {len(r['schematic_parity'])} differences from the schematic.",
            f"The {W:.0f} x {H + LIP:.0f} mm board has {LAYERS} copper layers, {len(placed())} parts, all on the top side, {tracks} tracks and {vias} vias. Full report: [next-board-drc.json](../hardware/next-board/next-board-drc.json).", "",
            f"Computer-side and target-side copper must stay {2 * GAP:.1f} mm apart. This is a design choice to break ground loops, not a safety rating.", "",
            "| Layer | Closest approach | Near x, y |", "|---|---|---|", *(f"| {k} | {d:.2f} mm | {x:.0f}, {y:.0f} |" for k, (d, x, y) in gaps.items()), "",
            "Supply paths, calculated from the routed copper. \"Good for\" is the continuous current that warms the weakest section by 20 °C (IPC-2221, 35 µm copper on every layer, 25 µm via plating). "
            "The drop is along the single best route. Current returns through the inner ground plane and the ground pours.", "",
            "| Supply | From, to | Current | Drop | Weakest section | Good for |", "|---|---|---|---|---|---|",
            *(f"| {n} | {a}, {z} | {i:g} A | {mv:.0f} mV | {what} | {can:.1f} A |" for n, a, z, i, mv, what, can in rows)]
    old = doc.read_text(encoding="utf-8")
    head, rest = old.split("<!-- layout -->", 1)
    doc.write_text(head + "<!-- layout -->\n" + "\n".join(text) + "\n<!-- end -->" + rest.split("<!-- end -->", 1)[1], encoding="utf-8")


def placed():
    return [r for r in read_placement() if r not in LOCAL_FIDUCIALS]


WIDEN = {**{n: w for n, w in POWER.items() if n not in PLANES}, "VCC_IO": 1.2, "5V_SW": 1.2, "VCC_HV": 0.8, "VL": 1.0, "VPD": 1.5, "PD_VBUS": 1.5, "5V_IO": 1.0, "VBUS_ISO": 0.8, "HV_RAW": 0.8, "VCLAMP": 0.6}


# Corrections to the routed session: (net, layer, x, y, dx, dy) moves the track ends at that point
NUDGES = [("VL", "In2.Cu", 131.0876, 48.73, -0.3059, 0.3059)]    # a stub that lies inside the wider track beside it
FIRST = {"VCC_IO": 0.6, "VL": 0.6, "5V_SW": 0.6, "5V_IO": 0.8}       # supplies drawn before the routing, while there is room: width
BYPASS = {"VPD": (1.0,), "5V_PD": (1.0, 0.8, 0.6)}              # supplies that get a second, wider path: widths to try


def nudge(b):
    for net, layer, x, y, dx, dy in NUDGES:
        moved = 0
        for t in b.pcb.GetTracks():
            if t.GetNetname() == net and t.GetLayerName() == layer:
                for get, put in ((t.GetStart, t.SetStart), (t.GetEnd, t.SetEnd)):
                    if math.hypot(pcbnew.ToMM(get().x) - x, pcbnew.ToMM(get().y) - y) < 0.003:
                        put(pcbnew.VECTOR2I_MM(x + dx, y + dy)); moved += 1
        if not moved:
            raise SystemExit(f"no {net} track ends at ({x}, {y}) on {layer}")
    # Leftovers: tracks that a correction shrank to a point, and vias that the router left with at most one layer in use
    tracks = [t for t in b.pcb.GetTracks() if t.Type() != pcbnew.PCB_VIA_T]
    for t in [t for t in tracks if t.GetStart() == t.GetEnd()]:
        b.pcb.Remove(t); tracks.remove(t)
    pads = [p for fp in b.pcb.GetFootprints() for p in fp.Pads()]
    for v in [t for t in b.pcb.GetTracks() if t.Type() == pcbnew.PCB_VIA_T and t.GetNetname() not in PLANES and t.GetNetname() in WIDEN]:
        at, net = v.GetPosition(), v.GetNetname()
        used = {t.GetLayer() for t in tracks if t.GetNetname() == net and t.HitTest(at)} | {p.GetLayer() for p in pads if p.GetNetname() == net and p.HitTest(at)}
        if len(used) < 2:
            print("  unused via removed from", net, [round(pcbnew.ToMM(k), 2) for k in (at.x, at.y)])
            b.pcb.Remove(v)


def widen(b, nl, before=False):
    """Cut the supply tracks into short pieces and make each one as wide as its neighbours allow. Add wider paths and vias.

    Before the routing it only draws the supplies in FIRST."""
    import heapq
    mm, cell = pcbnew.FromMM, pcbnew.FromMM(3)
    cu = [n for n in range(64) if pcbnew.IsCopperLayer(n) and b.pcb.IsLayerEnabled(n)]
    grid = collections.defaultdict(list)

    def spread(box):
        for i in range(box.GetLeft() // cell, box.GetRight() // cell + 1):
            for j in range(box.GetTop() // cell, box.GetBottom() // cell + 1):
                yield i, j
    items = list(b.pcb.GetTracks()) + [p for fp in b.pcb.GetFootprints() for p in fp.Pads()]
    for it in items:
        npth = isinstance(it, pcbnew.PAD) and it.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH
        for n in cu:
            if it.IsOnLayer(n) or npth:
                shape = it.GetEffectiveHoleShape() if npth else it.GetEffectiveShape(n)
                for k in spread(it.GetBoundingBox()):
                    grid[n, k].append((it.GetNetname(), shape, mm(0.2 if npth else CLEARANCE + 0.005)))
    clear = lambda net, n, shape: all(other == net or not s.Collide(shape, gap) for k in spread(shape.BBox(mm(0.3))) for other, s, gap in grid[n, k])
    holes = [(t.GetPosition(), t.GetDrillValue()) for t in b.pcb.GetTracks() if t.Type() == pcbnew.PCB_VIA_T]
    holes += [(p.GetPosition(), max(p.GetDrillSize())) for fp in b.pcb.GetFootprints() for p in fp.Pads() if p.GetDrillSize().x]
    boxes = [p.GetBoundingBox().GetInflated(mm(0.25)) for fp in b.pcb.GetFootprints() for p in fp.Pads()]
    drills, lands = collections.defaultdict(list), collections.defaultdict(list)
    for h, dia in holes:                                        # by 3 mm square, each hole also in the squares around it
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                drills[h.x // cell + i, h.y // cell + j].append((h, dia))
    for q in boxes:
        for k in spread(q):
            lands[k].append(q)
    names = {v: k for k, v in __import__("kicpcb").PCB_LAYERS.items()}

    def add(net, t):
        for n in cu:
            if t.IsOnLayer(n):
                for c in spread(t.GetBoundingBox()):
                    grid[n, c].append((net, t.GetEffectiveShape(n), mm(CLEARANCE + 0.005)))
        if t.Type() == pcbnew.PCB_VIA_T:
            h = t.GetPosition()
            for i in (-1, 0, 1):
                for j in (-1, 0, 1):
                    drills[h.x // cell + i, h.y // cell + j].append((h, t.GetDrillValue()))

    def drillable(spot):
        x, y = pcbnew.ToMM(spot.x), pcbnew.ToMM(spot.y)
        return (0.8 < x < W - 0.8 and 0.8 < y < H + LIP - 0.8 and abs(x - BAR) > GAP + 0.3 and not any(q.Contains(spot) for q in lands[spot.x // cell, spot.y // cell])
                and all((spot - h).EuclideanNorm() >= (dia + mm(DRILL)) / 2 + mm(0.25) for h, dia in drills[spot.x // cell, spot.y // cell]))

    def bypass(net, one, other, width, step=0.25):
        """Shortest free path for a wide track between two pads, off the plane layers. Narrower within 2.5 mm of its ends."""
        ends = [next(p for p in b.parts[q].Pads() if p.GetNumber() == n) for q, n in (one, other)]
        mid = [(pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)) for p in ends]
        layers = [n for n in cu if b.pcb.GetLayerName(n) not in ("In1.GND", "In4.PWR")]
        spot = lambda q: pcbnew.VECTOR2I_MM(mid[0][0] + q[1] * step, mid[0][1] + q[2] * step)
        wide = lambda q: 0.25 if min(math.hypot(mid[0][0] + q[1] * step - x, mid[0][1] + q[2] * step - y) for x, y in mid) < 2.5 else width
        seen, through = {}, {}

        def free(q):
            if q not in seen:
                x, y = mid[0][0] + q[1] * step, mid[0][1] + q[2] * step
                seen[q] = (1 < x < W - 1 and 1 < y < H + LIP - 1 and abs(x - BAR) > GAP + width) and clear(net, q[0], pcbnew.SHAPE_CIRCLE(spot(q), mm(wide(q) / 2 + 0.03)))
            return seen[q]
        far = lambda q: math.hypot(mid[1][0] - mid[0][0] - q[1] * step, mid[1][1] - mid[0][1] - q[2] * step) / step
        first = [(n, 0, 0) for n in layers if ends[0].IsOnLayer(n)]
        cost, came, queue = {q: 0.0 for q in first}, {}, [(far(q), q) for q in first]
        while queue:
            _, q = heapq.heappop(queue)
            if far(q) < 0.9 and ends[1].IsOnLayer(q[0]):
                break
            nexts = [((q[0], q[1] + i, q[2] + j), math.hypot(i, j)) for i in (-1, 0, 1) for j in (-1, 0, 1) if i or j]
            if q[1:] not in through:
                through[q[1:]] = drillable(spot(q)) and all(clear(net, n, pcbnew.SHAPE_CIRCLE(spot(q), mm(0.55))) for n in cu)
            if through[q[1:]]:
                nexts += [((n, q[1], q[2]), 25.0) for n in layers if n != q[0]]
            for o, d in nexts:
                if before and o[0] == pcbnew.F_Cu and far(o) * step > 3 and math.hypot(o[1], o[2]) * step > 3:
                    d *= 6                                      # leave the top to the parts
                if free(o) and cost[q] + d < cost.get(o, 1e9):
                    cost[o], came[o] = cost[q] + d, q
                    heapq.heappush(queue, (cost[o] + far(o), o))
        else:
            return False
        trail = [q]
        while trail[-1] in came:
            trail.append(came[trail[-1]])
        trail.reverse()
        new, at = [], lambda q: (mid[0][0] + q[1] * step, mid[0][1] + q[2] * step)
        last = trail[0]
        for k, q in enumerate(trail[1:], 1):                    # one track for each straight run of one width
            if q[0] != trail[k - 1][0]:
                new.append(b.via(net, *at(q))); last = q
                continue
            after = trail[k + 1] if k + 1 < len(trail) else None
            way = lambda u, v: (v[0] - u[0], v[1] - u[1], v[2] - u[2])
            size = lambda u, v: min(wide(u), wide(v))
            if after is None or way(q, after) != way(trail[k - 1], q) or size(q, after) != size(trail[k - 1], q):
                new.append(b.track(net, *at(last), *at(q), names[q[0]], size(trail[k - 1], q))); last = q
        new.append(b.track(net, *at(trail[-1]), *mid[1], names[trail[-1][0]], 0.25))
        for t in new:
            add(net, t)
            t.SetLocked(before)                                 # the router leaves a locked track alone
        print(f"  {width} mm path added on {net}, {cost[q] * step:.0f} mm")
        return True
    if before:
        spread_of = lambda one, other: (b.parts[one[0]].GetPosition() - b.parts[other[0]].GetPosition()).EuclideanNorm()
        long = {one[0] + other[0] for _, one, other, _ in paths(nl) if spread_of(one, other) > mm(20)}
        for net, one, other, _ in paths(nl):
            if net in FIRST and (net != "5V_IO" or one[0] + other[0] in long) and not bypass(net, one, other, FIRST[net]):
                raise SystemExit(f"no room for {net}")
        return
    for net, one, other, _ in paths(nl):
        if net in BYPASS:
            if not any(bypass(net, one, other, w) for w in BYPASS[net]):
                print(f"  no room for a second path on {net}: one path must carry it, see the supply table")
    gained = 0
    for t in [t for t in b.pcb.GetTracks() if t.Type() != pcbnew.PCB_VIA_T and t.GetNetname() in WIDEN]:
        net, layer, a, z, was = t.GetNetname(), t.GetLayer(), t.GetStart(), t.GetEnd(), pcbnew.ToMM(t.GetWidth())
        n = max(1, math.ceil(pcbnew.ToMM(t.GetLength()) / 1.5))
        cuts = [pcbnew.VECTOR2I(round(a.x + (z.x - a.x) * k / n), round(a.y + (z.y - a.y) * k / n)) for k in range(n + 1)]
        ours = {v: k for k, v in __import__("kicpcb").PCB_LAYERS.items()}[layer]
        pieces = []
        for p, q in zip(cuts, cuts[1:]):
            width = was
            for w in (x / 20 for x in range(round(WIDEN[net] * 20), round(was * 20), -1)):
                seg = pcbnew.SHAPE_SEGMENT(p, q, mm(w))
                box = seg.BBox(mm(0.3))
                e = mm(0.35)
                if box.GetLeft() < e or box.GetTop() < e or box.GetRight() > mm(W) - e or box.GetBottom() > mm(H + LIP) - e or box.GetLeft() < mm(BAR + GAP) and box.GetRight() > mm(BAR - GAP):
                    continue
                if all(other == net or not shape.Collide(seg, gap) for k in spread(box) for other, shape, gap in grid[layer, k]):
                    width = w
                    break
            pieces.append((p, q, width))
        if all(w == was for _, _, w in pieces):
            continue
        b.pcb.Remove(t)
        for p, q, w in pieces:
            new = b.track(net, pcbnew.ToMM(p.x), pcbnew.ToMM(p.y), pcbnew.ToMM(q.x), pcbnew.ToMM(q.y), ours, w)
            for k in spread(new.GetBoundingBox()):
                grid[layer, k].append((net, new.GetEffectiveShape(layer), mm(CLEARANCE + 0.005)))
            gained += w > was
    added = 0
    for net in sorted(WIDEN):                                   # more vias beside each via of a supply
        mine = [t for t in b.pcb.GetTracks() if t.GetNetname() == net]
        for via in [t for t in mine if t.Type() == pcbnew.PCB_VIA_T]:
            at, extra = via.GetPosition(), 0
            on = {t.GetLayer() for t in mine if t.Type() != pcbnew.PCB_VIA_T and t.HitTest(at)}          # track ends can be some nanometres off
            if any(p.GetNetname() == net and p.HitTest(at) for fp in b.pcb.GetFootprints() for p in fp.Pads()):
                on.add(pcbnew.F_Cu)                             # every part is on top
            if len(on) < 2:                                     # a second via would join nothing
                continue
            for k in range(112):
                if extra == 2:
                    break
                reach, turn = 0.5 + 0.15 * (k // 16), math.pi * (k % 16) / 8
                spot = pcbnew.VECTOR2I(at.x + mm(reach * math.cos(turn)), at.y + mm(reach * math.sin(turn)))
                x, y = pcbnew.ToMM(spot.x), pcbnew.ToMM(spot.y)
                if not drillable(spot):
                    continue
                ring, link = pcbnew.SHAPE_CIRCLE(spot, mm(VIA / 2)), pcbnew.SHAPE_SEGMENT(at, spot, mm(VIA))
                if not (all(clear(net, n, ring) for n in cu) and all(clear(net, n, link) for n in on)):
                    continue
                new = [b.via(net, x, y)] + [b.track(net, pcbnew.ToMM(at.x), pcbnew.ToMM(at.y), x, y, names[n], VIA) for n in on]
                for t in new:
                    add(net, t)
                extra += 1; added += 1
    print(gained, "pieces of supply track widened,", added, "supply vias added")


def finish(nl, ses, folder):
    """Import the routing, pour ground on the outer layers, run the rule check. Returns the findings."""
    b = board(nl)
    with tempfile.TemporaryDirectory() as t:
        tracks, vias = b.import_session(ses, t)
    nudge(b)
    widen(b, nl)
    labels(b, nl)
    host, target = (0.5, 0.5, BAR - GAP, H + LIP - 0.5), (BAR + GAP, 0.5, W - 0.5, H + LIP - 0.5)
    for layer in (0, 1):
        b.zone("GND_H", layer, host, name=f"GND_H outer {layer}")
        b.zone("GND", layer, target, name=f"GND outer {layer}")
    pcb = Path(folder) / "next-board.kicad_pcb"
    b.save(str(pcb))
    pcb.with_suffix(".kicad_pro").write_text(gen.project("next-board"), encoding="utf-8")
    pcb.with_suffix(".kicad_dru").write_text(DRU, encoding="utf-8")
    rep = pcb.with_name("next-board-drc.json")
    subprocess.run(["kicad-cli", "pcb", "drc", *(["--schematic-parity"] if Path(folder) == HERE else []), "--severity-all", "--refill-zones", "--save-board", "--format", "json", "--units", "mm", "-o", str(rep), str(pcb)],
                   check=True, stdout=subprocess.DEVNULL)
    r = json.loads(rep.read_text(encoding="utf-8"))
    print(f"{tracks} tracks, {vias} vias, {len(r['unconnected_items'])} unconnected, {len(r['schematic_parity'])} parity, {len(r['violations'])} other findings")
    print(dict(collections.Counter(v["type"] for v in r["violations"])))
    thin = collections.defaultdict(float)                       # how much of each supply runs narrower than intended
    for t in b.pcb.GetTracks():
        n = t.GetNetname()
        if n in POWER and t.Type() != pcbnew.PCB_VIA_T and pcbnew.ToMM(t.GetWidth()) < POWER[n] - 0.01:
            thin[n] += pcbnew.ToMM(t.GetLength())
    print("narrow supply tracks, mm:", {k: round(v) for k, v in sorted(thin.items(), key=lambda kv: -kv[1])})
    rows = copper(b, nl)
    for n, one, other, amps, mv, what, can in rows:
        print(f"  {n} {one} to {other}: {amps} A, {mv:.0f} mV, weakest {what}, good for {can:.2f} A{'' if can >= amps else '  TOO THIN'}")
    gaps = isolation(pcbnew.LoadBoard(str(pcb)))
    print("  closest approach:", {k: round(d, 2) for k, (d, _, _) in gaps.items()})
    for v in (r["unconnected_items"] + r["violations"] + r["schematic_parity"])[:60]:
        print("  ", v["type"], [f"{i['description'][:60]} ({i['pos']['x']:.1f}, {i['pos']['y']:.1f})" for i in v["items"]])
    if Path(folder) == HERE:
        report(r, tracks, vias, gaps, rows)
    return len(r["unconnected_items"]) + len(r["violations"]) + len(r["schematic_parity"]) + sum(can < amps for *_, amps, _, _, can in rows)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--place", action="store_true"); p.add_argument("--warm", type=float, default=0.0, help="start from placement.csv, this far into the cooling: 0.3 moves parts far, 0.55 only refines")
    p.add_argument("--moves", type=int, default=30_000_000); p.add_argument("--seeds", type=int, default=10)
    p.add_argument("--pins", action="store_true"); p.add_argument("--dsn"); p.add_argument("--pcb"); p.add_argument("--try", dest="trial", nargs=2, metavar=("SES", "FOLDER"))
    a = p.parse_args()
    with tempfile.TemporaryDirectory() as t:
        nl = netlist(t)
        if a.place:
            return place(nl, a.moves, a.seeds, read_placement() if a.warm else None, a.warm)
        if a.pins:
            return choose_pins(nl)
        if a.trial:
            return finish(nl, a.trial[0], a.trial[1])
        if not (a.pcb or a.dsn):
            return int(finish(nl, HERE / "next-board.ses", HERE) > 0)
        b = board(nl)
        if a.pcb:
            b.save(a.pcb)
        if a.dsn:
            export_dsn(b, a.dsn)


if __name__ == "__main__":
    raise SystemExit(main())
