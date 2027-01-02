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

W, H = 200.0, 100.0
LAYERS = int(os.environ.get("NB_LAYERS", "6"))
LIP = 4.0                                                       # extra board in front of the headers, for the contact names
BAR = 55.0                                                      # centre of the isolation gap
GAP = 1.75                                                      # half of it: no copper here
PLANES = {"GND", "GND_H", "+3V3", "+3V3_H"}
HOST = {"usb", "rp", "flash", "host_ok", "slot", "ui_gate", "uio_hold", "uio_detect", "uio_return"}
HOT = {"BUCK_SW": 5, "VL_L1": 5, "VL_L2": 5, "VN_SW": 5, "VP_SW": 5, "HV_SW": 5, "VREG_LX": 5, "XIN": 4, "XOUT": 3, "XTAL2": 4, "USB_DP": 2, "USB_DM": 2, "USB_DP_C": 3, "USB_DM_C": 3,
       "PD_VBUS": 1.5, "VPD": 1.2, "5V_PD": 1.5, "HV_RAW": 1, "RP_DP": 2, "RP_DM": 2, "BUCK_FB": 3, "VL_FB": 3, "VN_FB": 3, "HV_FB": 3, "VP_FB": 3, "VWH_FB": 3, "VFP_R": 3}
HOLES = [(4, 4), (W - 4, 4), (4, H - 4), (W - 4, H - 4), (65.5, H - 4)]


# KiCad's library has no 3D model for these. Library models of the same body size stand in, or a box made for this board
SHAPES = "${KICAD10_3DMODEL_DIR}/"
MODELS = {"RJ45_Hanrun_HR911105A": "${KIPRJMOD}/models/RJ45_envelope.step", "QFN-80-1EP_10x10mm": "${KIPRJMOD}/../main-board/models/RP2350B-clearance.step",
          "Texas_RTY_WQFN-16": SHAPES + "Package_DFN_QFN.3dshapes/QFN-16-1EP_4x4mm_P0.65mm_EP2.1x2.1mm.step", "QFN-24-1EP_4x4mm": SHAPES + "Package_DFN_QFN.3dshapes/QFN-24-1EP_4x4mm_P0.5mm_EP2.7x2.7mm.step",
          "Texas_HSOP-8-1EP_3.9x4.9mm": SHAPES + "Package_SO.3dshapes/HSOP-8-1EP_3.9x4.9mm_P1.27mm_EP2.41x3.1mm.step", "Texas_DGN0008D_VSSOP-8": SHAPES + "Package_SO.3dshapes/VSSOP-8_3x3mm_P0.65mm.step"}


def fixed(nl):
    """{ref: (x, y, rotation)} of the connectors, buttons and lights."""
    by = collections.defaultdict(list)
    for r, c in nl.comps.items():
        by[c["value"]].append(r)
    one = lambda v: by[v][0]
    at = {one("Computer"): (3.1, 86, 270), one("Emulator daughterboard"): (17.5, 46, 180), one("BOOT"): (4.5, 76.5, 90), one("RESET"): (10, 76.5, 90),
          one("Controller debug"): (10, 2.9, 90),
          one("FAST PINS 1.2-5 V"): (75.5, 95.4, 90), one("WIDE PINS -12 to +24 V"): (154, 95.4, 90),
          one("PMOD"): (72, 13.4, 270), one("QWIIC"): (91.5, 4.2, 180), one("ARM DEBUG"): (101.5, 4.9, 0),
          one("I/O controller debug"): (109, 2.9, 90), one("10BASE-T TX"): (133, 17.2, 180), one("Power"): (152, 3.1, 180)}
    for k, v in enumerate(("HIGH POWER", "OUTPUTS ON", "FAULT")):
        at[one(v)] = (161.5 + 5 * k, 1.9, 0)
    at[one("HOLD")] = (24, 2, 0)
    return at


def region(group, host):
    """Where the parts of a group may go: (x0, y0, x1, y1)."""
    if host:
        return 0.5, 0.5, BAR - GAP - 0.4, H - 0.5
    x0 = BAR + GAP + 0.4
    if re.match(r"cell_|protect_|pull_|ui_receive", group):
        return x0, 34, 165, 92
    if re.match(r"wide", group):
        return 138, 40, W - 0.5, 92
    if group in ("pd", "buck", "hv", "vn", "vp", "vwh"):
        return 118, 0.5, W - 0.5, 62
    return x0, 0.5, W - 0.5, 92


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
            ("VBUS_ISO", find("VBUS_ISO", "TPS22950CDDC"), find("VBUS_ISO", "NXE2S0505MC"), 0.5)]


def problem(nl, start=None):
    """The text that place.cpp reads, and the order of the parts."""
    at, fps = fixed(nl), footprints(nl)
    host, groups = sides(nl)
    group = {r: g for g, rs in groups.items() for r in rs}
    isos = [r for g, rs in groups.items() if g.startswith("iso") and g != "iso_power" for r in rs if nl.comps[r]["value"].startswith("ISO776")]
    for k, r in enumerate(isos):
        at[r] = (BAR, 24.0 + 8.2 * k, 0)
    nxe = next(r for r, c in nl.comps.items() if c["value"] == "NXE2S0505MC")
    at[nxe] = (BAR, 89.0, 90)                                 # inputs 1 and 3 on the left of the gap, outputs 7 and 8 on the right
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
    for k, (x, y) in enumerate(HOLES):
        lines.append(f"P hole{k} 6.4 6.4 0 0 1 {x} {y} 0 0 0 {W} {H} 0.3")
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


def place(nl, moves, seeds, start):
    with tempfile.TemporaryDirectory() as t:
        exe = Path(t) / "place"
        subprocess.run(["c++", "-O3", "-march=native", "-std=c++17", "-o", str(exe), str(HERE / "place.cpp")], check=True)
        text, refs = problem(nl, start)
        runs = [subprocess.Popen([str(exe), str(moves), str(s), "warm" if start else "cold"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for s in range(1, seeds + 1)]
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
            if r in nl.comps:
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
    latch = [r for r in chips("74HC595PW") if nl.comps[r]["pins"]["12"] == "RCLK_SIG"]
    outs = [((r, str(p)),) for r in latch for p in (15, 1, 2, 3, 4, 5, 6, 7)]
    best["SIGNAL_BITS"], total["SIGNAL_BITS"] = solve(d.SIGNAL_BITS, outs, set(latch))
    pins = [p for p in sorted({*d._west, *d._south, *d._east, *d._north}) if p != 21]
    names = [n for p, n in d.FPGA.items() if p != 21]
    got, total["FPGA"] = solve(names, [((fpga, str(p)),) for p in pins], {fpga})
    best["FPGA"] = {"21": "FPGA_CLK", **{str(p): n for p, n in zip(pins, got) if n}}
    (HERE / "pins.json").write_text(json.dumps(best, indent=1) + "\n", encoding="utf-8")
    print({k: round(v) for k, v in total.items()})


def board(nl):
    """The placed board with planes, texts and holes, without tracks."""
    rules = Rules(layers=LAYERS, clearance=CLEARANCE, track=TRACK, via_drill=DRILL, via_dia=VIA, hole=0.2, pth=0.15)
    b = Board("next-board", nl, rules, {"emulator_daughterboard": str(HERE.parent / "daughterboard/emulator_daughterboard.pretty")})
    b.outline(W, H + LIP, 3.0)
    at = read_placement()
    if set(at) != set(nl.comps):
        raise SystemExit("placement.csv is out of date: run layout.py --place")
    for r in nl.comps:
        b.place(r, *at[r], hide_ref=True)
    for r, c in nl.comps.items():
        for part, model in MODELS.items():
            if c["footprint"].split(":")[1].startswith(part):
                b.model(r, model)
    for k, (x, y) in enumerate(HOLES):
        b.add(f"H{k + 1}", "MountingHole:MountingHole_3.2mm_M3", x, y)
        b.parts[f"H{k + 1}"].Reference().SetVisible(False)
    host, target = (0.5, 0.5, BAR - GAP, H + LIP - 0.5), (BAR + GAP, 0.5, W - 0.5, H + LIP - 0.5)
    for side, g, v in ((host, "GND_H", "+3V3_H"), (target, "GND", "+3V3")):
        b.zone(g, 2, side)
        b.zone(v, 3 if LAYERS == 4 else 5, side)
    keep_out(b, [(BAR - GAP, -1), (BAR + GAP, -1), (BAR + GAP, H + LIP + 1), (BAR - GAP, H + LIP + 1)])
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
    return b


def keep_out(b, pts):
    """No copper in this polygon on any layer."""
    z = pcbnew.ZONE(b.pcb)
    z.SetIsRuleArea(True)
    z.SetLayerSet(pcbnew.LSET.AllCuMask(LAYERS))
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
        w, h = 0.93 * size * len(text) * (0.95 if len(text) > 3 else 1.05), 1.25 * size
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
        taken.append(list(best[3]))
        b.text(text, best[1], best[2], size=size, thickness=0.15 * size * bold, angle=angle)

    at = {nl.comps[r]["value"]: b.parts[r] for r in nl.comps if r[0] in "JD" or r.startswith("SW")}
    place_of = lambda v: (pcbnew.ToMM(at[v].GetPosition().x), pcbnew.ToMM(at[v].GetPosition().y))
    for value, header in (("FAST PINS 1.2-5 V", d.FAST_HEADER), ("WIDE PINS -12 to +24 V", d.WIDE_HEADER)):
        x, _ = place_of(value)
        for i, n in enumerate(header):                          # left of each pair: the contact nearest the edge
            b.text("-" if n == "KEY" else n, x + 2.54 * (i // 2) + (-0.6 if i % 2 == 0 else 0.6), H + LIP - 2.2, size=0.66, thickness=0.11, angle=90)
        taken.append([x - 2, H, x + 2.54 * (len(header) // 2), H + LIP])
    x, y = place_of("Emulator daughterboard")
    for k, (t, z) in enumerate((("workbench-io", 1.7), ("next board", 1.7), ("", 1), ("Design only.", 1.2), ("Not built", 1.2), ("or tested.", 1.2), ("", 1), ("EMULATOR", 1.5), ("SLOT", 1.5))):
        if t:
            put(t, x, y - 11 + 2.6 * k, z, move=1)
    put("FAST PINS", 62.5, H + 0.9, 1.1, bold=1.3, move=3); put("1.2 to 5 V", 62.5, H + 2.7, 1.0, move=3)
    put("WIDE PINS", 189, H - 4.5, 1.2, bold=1.3); put("-12 to +24 V", 189, H - 2.5, 1.1); put("odd left, even right", 188, H + 2.6, 0.7, move=5)
    for value, text, dx, dy in (("Computer", "COMPUTER", 6.5, 7), ("PMOD", "PMOD", 2, 5), ("QWIIC", "QWIIC 3.3 V", 0, 5), ("ARM DEBUG", "ARM DEBUG", 0, 5.5), ("10BASE-T TX", "10BASE-T TX only", -4, 9), ("Power", "POWER 9-15 V", 12, 6),
                                ("Controller debug", "CTRL SWD", 2.5, 3), ("I/O controller debug", "I/O SWD", 4, 3), ("BOOT", "BOOT", 0, 4), ("RESET", "RESET", 1, 4),
                                ("HOLD", "HOLD", 0, 2), ("HIGH POWER", "PD", 0, 2.2), ("OUTPUTS ON", "ON", 0, 2.2), ("FAULT", "FAULT", 0, 2.2)):
        x, y = place_of(value)
        put(text, x + dx, y + dy, move=16, size=0.85 if value in ("HIGH POWER", "OUTPUTS ON", "FAULT", "HOLD") else 1.0)
    put("ISOLATION", BAR, 12, 1.2, angle=90, move=12); put("COMPUTER SIDE", BAR - 4, 12, 0.9, angle=90, move=10); put("TARGET SIDE", BAR + 5, 12, 0.9, angle=90, move=10)
    put("Use one connector at a time", 95, 20, 1.0, move=14)


def copper(b, nl):
    """For each supply path: length, narrowest track and voltage drop along the best single route. 35 um copper outside, 17 um inside."""
    import heapq
    for net, a, z, amps in paths(nl):
        spots, links = {}, collections.defaultdict(list)
        key = lambda p, layer: (round(pcbnew.ToMM(p.x), 2), round(pcbnew.ToMM(p.y), 2), layer)
        cu = [n for n in range(64) if pcbnew.IsCopperLayer(n) and b.pcb.IsLayerEnabled(n)]
        tracks = [t for t in b.pcb.GetTracks() if t.GetNetname() == net]
        for t in tracks:
            if t.Type() == pcbnew.PCB_VIA_T:
                hub = key(t.GetPosition(), cu[0])
                for n in cu[1:]:
                    links[hub].append((key(t.GetPosition(), n), 0.001, 9)); links[key(t.GetPosition(), n)].append((hub, 0.001, 9))
            else:
                p, q = key(t.GetStart(), t.GetLayer()), key(t.GetEnd(), t.GetLayer())
                w, length = pcbnew.ToMM(t.GetWidth()), pcbnew.ToMM(t.GetLength())
                ohm = 1.75e-5 * length / (w * (0.035 if t.GetLayer() in (pcbnew.F_Cu, pcbnew.B_Cu) else 0.017))
                links[p].append((q, ohm, w)); links[q].append((p, ohm, w))
        pads = [(f"{r}.{p.GetNumber()}", p) for r, fp in b.parts.items() for p in fp.Pads() if p.GetNetname() == net]
        for name, p in pads:                                    # every track end inside a pad meets there
            for node in list(links):
                if isinstance(node, tuple) and p.IsOnLayer(node[2]) and p.HitTest(pcbnew.VECTOR2I_MM(node[0], node[1])):
                    links[name].append((node, 0.0, 9)); links[node].append((name, 0.0, 9))
        start, goal = f"{a[0]}.{a[1]}", f"{z[0]}.{z[1]}"
        best, queue = {start: 0.0}, [(0.0, 9, start)]
        while queue:
            ohm, narrow, node = heapq.heappop(queue)
            if node == goal:
                print(f"  {net} {start} to {goal}: narrowest {narrow:.2f} mm, {1000 * ohm:.0f} mohm, {1000 * ohm * amps:.0f} mV at {amps} A")
                break
            if ohm > best.get(node, 1e9):
                continue
            for other, x, w in links[node]:
                if ohm + x < best.get(other, 1e9):
                    best[other] = ohm + x
                    heapq.heappush(queue, (ohm + x, min(narrow, w), other))
        else:
            print(f"  {net} {start} to {goal}: no track route found")


WIDEN = {**{n: w for n, w in POWER.items() if n not in PLANES}, "VCC_IO": 1.2, "5V_SW": 1.2, "VCC_HV": 0.8, "VL": 1.0, "VPD": 1.5, "PD_VBUS": 1.5, "5V_IO": 1.0, "VBUS_ISO": 0.8, "HV_RAW": 0.8}


def widen(b):
    """Cut the supply tracks into short pieces and make each one as wide as its neighbours allow."""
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
    print(gained, "pieces of supply track widened")


def finish(nl, ses, folder):
    """Import the routing, pour ground on the outer layers, run the rule check. Returns the findings."""
    b = board(nl)
    with tempfile.TemporaryDirectory() as t:
        tracks, vias = b.import_session(ses, t)
    widen(b)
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
    copper(b, nl)
    for v in (r["unconnected_items"] + r["violations"] + r["schematic_parity"])[:60]:
        print("  ", v["type"], [f"{i['description'][:60]} ({i['pos']['x']:.1f}, {i['pos']['y']:.1f})" for i in v["items"]])
    return len(r["unconnected_items"]) + len(r["violations"]) + len(r["schematic_parity"])


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--place", action="store_true"); p.add_argument("--warm", action="store_true")
    p.add_argument("--moves", type=int, default=30_000_000); p.add_argument("--seeds", type=int, default=10)
    p.add_argument("--pins", action="store_true"); p.add_argument("--dsn"); p.add_argument("--pcb"); p.add_argument("--try", dest="trial", nargs=2, metavar=("SES", "FOLDER"))
    a = p.parse_args()
    with tempfile.TemporaryDirectory() as t:
        nl = netlist(t)
        if a.place:
            return place(nl, a.moves, a.seeds, read_placement() if a.warm else None)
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
