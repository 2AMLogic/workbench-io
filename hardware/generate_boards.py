"""Write the KiCad boards of the main board and the Icepi Zero adapter from the schematic netlists.

  generate_boards.py                   place and route both boards, then refill zones and run the rule check
  generate_boards.py --check           fail if a committed board or project file is out of date
  generate_boards.py --no-route        place only (fast, for working on the floorplan)

Needs kicad-cli 10 and its Python module pcbnew. Placement is in this file; the router is in lib/kicpcb.py.
Design rules and the floorplan: docs/layout.md.
"""
import json, os, re, subprocess, sys, tempfile, filecmp, time
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "lib"))
from kicpcb import Board, Netlist, Router, Rules, SIGNAL, POWER  # noqa: E402
import pcbnew  # noqa: E402

MM = pcbnew.ToMM
PLANES = {"GND": 2, "+3V3": 3, "VT": 3}             # main board: net -> layer of its zone
VT_STRIP = (72.0, 16.0, 84.0, 78.0)                 # x0, y0, x1, y1 of the VT zone on layer 3
POWER_NETS = ["+5V", "VBUS", "VT", "T_VT", "DVDD", "VREG_LX", "VREG_AVDD"]
WIDTH = {"+5V": 0.5, "VBUS": 0.5, "VT": 0.4, "T_VT": 0.4}
FAST = [f"UO{n}" for n in range(3)] + [f"UI{n}" for n in range(8)] + ["CLK"] + [f"UIO{n}" for n in range(8)] + [f"T_UIO{n}" for n in range(8)] \
       + ["T_UO0", "T_UO1", "T_UO2", "T_UI1", "T_UI2", "T_UI4"]
PTH = 0.28                      # JLCPCB: plated hole to track, 0.28 mm minimum (0.35 advised)
CUSTOM_RULES = f"""(version 1)
	# JLCPCB capabilities, read 2026-12-27: a plated through hole needs 0.28 mm to a track, more than the 0.15 mm default
	(rule "Plated hole to track"
		(condition "A.Type == 'Pad' && A.Pad_Type == 'Through-hole'")
		(constraint clearance (min {PTH}mm))
	)
"""
ROT = {"L": 0, "R": 180, "B": 90, "T": 270}         # where pad 1 of a two-pad part points
ONLY = [a.split("=")[1] for a in sys.argv if a.startswith("--only=")]   # --only=icepi-adapter: one board
LANES = ["UO2", "UO1", "UO0", "PU2", "UIO7", "UIO6", "UIO5", "UIO4", "UIO3", "UIO2", "UIO1", "UIO0", "UI1", "UI2", "UI4"]
LANE_Y = [18.5 + 3.9 * k for k in range(15)]        # lane y for each of LANES, top to bottom
PARTS = {                                           # per lane: gate (NAND), its resistors, the sender's and receiver's resistors
    "UO0": dict(gate="U21", sel="R80", oe="R79", tx="R81", pull="R39"), "UO1": dict(gate="U22", sel="R83", oe="R82", tx="R84", pull="R40"),
    "UO2": dict(gate="U23", sel="R86", oe="R85", tx="R87", pull="R41"), "PU2": dict(gate="U24", oe="R88"),
    "UIO0": dict(gate="U11", sel="R56", oe="R55", tx="R57", rx="R91", pd="R92", oerx="R93", pull="R33"),
    "UIO1": dict(gate="U12", sel="R59", oe="R58", tx="R60", rx="R94", pd="R95", oerx="R96", pull="R34"),
    "UIO2": dict(gate="U13", sel="R62", oe="R61", tx="R63", rx="R97", pd="R98", oerx="R99"),
    "UIO3": dict(gate="U14", sel="R65", oe="R64", tx="R66", rx="R100", pd="R101", oerx="R102"),
    "UIO4": dict(gate="U16", sel="R68", oe="R67", tx="R69", rx="R103", pd="R104", oerx="R105", pull="R35"),
    "UIO5": dict(gate="U17", sel="R71", oe="R70", tx="R72", rx="R106", pd="R107", oerx="R108", pull="R36"),
    "UIO6": dict(gate="U18", sel="R74", oe="R73", tx="R75", rx="R109", pd="R110", oerx="R111", pull="R37"),
    "UIO7": dict(gate="U19", sel="R77", oe="R76", tx="R78", rx="R112", pd="R113", oerx="R114", pull="R38"),
    "UI1": dict(rx="R115", pd="R116", oerx="R117"), "UI2": dict(rx="R118", pd="R119"), "UI4": dict(rx="R120", pd="R121")}


class Placer:
    """Places parts and refuses overlapping bounding boxes."""
    def __init__(self, board):
        self.b, self.boxes, self.later = board, [], {}

    def two(self, ref, x, y, pad1):
        self.b.place(ref, x, y, ROT[pad1], hide_ref=True)
        self.check(ref)

    def ic(self, ref, x, y, rot=0, check=True, hide=False):
        fp = self.b.place(ref, x, y, rot, hide_ref=hide)
        for t in fp.GraphicalItems():                         # keep footprint text readable
            if isinstance(t, pcbnew.PCB_TEXT) and rot == 180:
                t.SetTextAngleDegrees(0)
        if check:
            self.check(ref)

    def ref(self, ref, x, y):
        """Move a footprint's reference text, once every part is placed."""
        self.later[ref] = (x, y)

    def finish(self):
        for ref, (x, y) in self.later.items():
            self.b.parts[ref].Reference().SetPosition(pcbnew.VECTOR2I_MM(x, y))

    def check(self, ref):
        box = self.b.parts[ref].GetBoundingBox(False, False)
        r = (MM(box.GetLeft()), MM(box.GetTop()), MM(box.GetRight()), MM(box.GetBottom()))
        for other, s in self.boxes:
            if r[0] < s[2] - 0.05 and s[0] < r[2] - 0.05 and r[1] < s[3] - 0.05 and s[1] < r[3] - 0.05:
                raise SystemExit(f"{ref} at {r} overlaps {other} at {s}")
        if (r[0] < 0.3 or r[1] < 0.3 or r[2] > self.b.width - 0.3 or r[3] > self.b.height - 0.3) and not ref.startswith("J"):
            raise SystemExit(f"{ref} at {r} leaves the board")
        self.boxes.append((ref, r))


def main_board(nl):
    rules = Rules(layers=4, pth=PTH, hole_to_hole=0.45, halo_power=0.5, hole=0.19)
    b = Board("main-board", nl, rules, {"emulator_daughterboard": f"{HERE}/daughterboard/emulator_daughterboard.pretty"})
    b.outline(120, 80, radius=3)
    b.plane_nets = PLANES
    p = Placer(b)
    for i, (x, y) in enumerate(((4, 4), (116, 4), (4, 76), (116, 76)), 1):
        b.add(f"H{i}", "MountingHole:MountingHole_3.2mm_M3", x, y).Reference().SetVisible(False)

    # --- emulator slot: contacts 1-20 on the right, beside the controller and its series resistors
    p.ic("J2", 17, 40, 180)
    for ref, y in (("R16", 46.35), ("R17", 43.81), ("R18", 41.27), ("R19", 38.73), ("R20", 33.65), ("R21", 31.11), ("R22", 28.57),
                   ("R23", 26.03), ("R24", 20.95), ("R15", 59.05)):
        p.two(ref, 33.3, y, "R")
    for ref, y in (("R28", 56.51), ("R29", 53.97), ("R30", 51.43)):
        p.two(ref, 37.6, y, "L")
    p.two("R32", 37.6, 28.6, "L"); p.two("R31", 37.6, 62.0, "L")
    p.two("C29", 34.5, 64.13, "L"); p.two("C30", 34.5, 66.6, "L")

    # --- controller: select lines on the right, USB, flash and core supply towards the top left
    p.ic("U1", 44.5, 24, 90)
    for k, ref in enumerate(("C15", "C16", "C17", "C18", "C19")):
        p.two(ref, 39.6 + 1.1 * k, 13.0, "B"); p.two(f"C{20 + k}", 39.6 + 1.1 * k, 14.9, "B")
    p.two("C14", 46.5, 13.0, "B"); p.two("C25", 50.6, 13.0, "B")
    p.ic("U4", 41.5, 5.0, 270); p.two("R7", 46.8, 1.5, "R"); p.two("R8", 47.5, 5.5, "L"); p.two("C26", 50.0, 6.0, "B"); p.ic("SW1", 51.0, 2.5, 0); p.ref("SW1", 52.5, 5.0); p.ref("U1", 44.5, 17.4)
    p.two("L1", 47.8, 8.5, "L"); p.two("C9", 51.0, 8.5, "L"); p.two("C10", 51.0, 10.5, "L"); p.two("C12", 45.8, 11.3, "L"); p.two("C13", 48.0, 11.3, "L")
    p.two("C11", 40.8, 11.3, "R"); p.two("R6", 43.5, 11.3, "R")
    p.ic("Y1", 45.5, 34.0, 0, hide=True); p.two("C27", 42.3, 37.0, "L"); p.two("C28", 48.5, 36.5, "T"); p.two("R10", 48.5, 33.0, "T")
    p.ic("J5", 40.8, 40.5, 0); p.ic("SW2", 46.5, 40.5, 0); p.two("R9", 46.5, 43.5, "T"); p.ref("SW2", 48.5, 38.1)

    # --- USB-C and power, top left
    p.ic("J1", 13.5, 3.1, 180); p.ic("U2", 13.5, 10.4, 0, hide=True); p.ref("J1", 7.5, 9.5); p.ref("U3", 26.5, 11.0); p.ref("U4", 37.5, 2.0)
    p.two("R1", 16.7, 9.5, "T"); p.two("R2", 10.3, 9.5, "T")
    p.two("F1", 21.0, 4.5, "B"); p.two("C1", 24.0, 4.0, "B"); p.two("C2", 24.0, 7.5, "T")
    p.ic("U3", 29.5, 6.0, 0); p.two("C3", 35.2, 4.0, "B"); p.two("C4", 35.2, 8.0, "B"); p.two("C5", 30.5, 11.0, "L")
    p.two("R11", 20.5, 11.0, "T"); p.two("R12", 21.7, 11.0, "T")

    # --- lock-out and stand-in headers, top right
    for k, ref in enumerate(("C31", "C32", "R42", "R43", "R44", "R45", "R46", "R47", "R48", "R49")):
        p.two(ref, 55.5 + 2.1 * k, 1.6, "L")
    p.ic("U6", 58.0, 6.0, 0); p.ic("U5", 64.0, 6.0, 0, hide=True); p.ic("U39", 70.5, 6.0, 0)
    p.ic("U7", 56.5, 11.0, 0, hide=True); p.ic("U8", 61.0, 11.0, 0, hide=True); p.ic("U9", 65.5, 11.0, 0, hide=True)
    p.two("C33", 69.0, 11.0, "L"); p.two("C34", 71.1, 11.0, "L"); p.two("C35", 73.2, 11.0, "L")
    for k, ref in enumerate(("C36", "C37", "C8", "C7", "R3", "R4", "R5", "C6", "R50", "R51")):
        p.two(ref, 55.0 + 2.1 * k, 13.5, "L")
    p.two("R52", 76.1, 13.5, "L"); p.two("R53", 78.2, 13.5, "L"); p.two("R54", 80.3, 13.5, "L")
    p.ic("J6", 77.5, 3.0, 0); p.ic("JP1", 74.3, 16.0, 0); p.ic("JP2", 78.3, 16.0, 0)
    p.ref("J6", 81.5, 5.5); p.ref("JP1", 71.5, 19.0); p.ref("JP2", 80.5, 19.5)
    p.ref("U6", 58.0, 3.0); p.ref("U39", 70.5, 3.0); p.ref("U7", 56.5, 9.1); p.ref("U8", 61.0, 9.1); p.ref("U9", 65.5, 9.1)

    # --- lanes: gate, receiver, sender, then the resistors towards the target. Lane order follows the controller's
    # select pins (top to bottom: UO2 .. UO0, UIO7, UIO6, UIO5 .. UIO0), so the select lines never cross.
    ylane = dict(zip(LANES, LANE_Y))
    centre = lambda *names: sum(ylane[n] for n in names) / len(names)
    for ref, y in (("U27", centre("UIO7", "UIO6", "UIO5", "UIO4")), ("U26", centre("UIO3", "UIO2", "UIO1", "UIO0")), ("U28", centre("UI1", "UI2", "UI4"))):
        p.ic(ref, 67.5, y, 0); p.ref(ref, 67.5, y - (3.75 if ref != "U28" else 3.4))
    for ref, y in (("U20", centre("UO2", "UO1", "UO0", "PU2")), ("U15", centre("UIO7", "UIO6", "UIO5", "UIO4")),
                   ("U10", centre("UIO3", "UIO2", "UIO1", "UIO0")), ("U25", ylane["UI1"])):
        p.ic(ref, 76, y, 0); p.ref(ref, 76, y - 3.75)
    p.ic("D1", 85.0, 12.5, 270, hide=True); p.two("R13", 85.0, 15.3, "B"); p.ic("D2", 87.0, 12.5, 270, hide=True); p.two("R14", 87.0, 15.3, "B")
    for sig, y in ylane.items():
        parts = PARTS.get(sig, ())
        if "gate" in parts:
            p.ic(parts["gate"], 56, y, 0, hide=True); p.two(parts["oe"], 81.5, y - 1.0, "R")
            if "sel" in parts:
                p.two(parts["sel"], 51.6, y + 0.9, "L")
            if "tx" in parts:
                p.two(parts["tx"], 86, y - 0.9, "L")
        if "rx" in parts:
            p.two(parts["rx"], 86 if sig not in ("UI1", "UI2", "UI4") else 83.5, y + 0.9, "L")
            p.two(parts["pd"], 89 if sig not in ("UI1", "UI2", "UI4") else 85.5, y + 0.9, "T")
        if "oerx" in parts:
            p.two(parts["oerx"], 61.3, y, "L")
        if "pull" in parts:
            p.two(parts["pull"], 59.0, y + 1.0, "L")
    p.ic("D4", 66.0, ylane["UIO1"] + 3.0, 0, hide=True)
    p.two("R27", 66.5, ylane["UIO1"] + 6.5, "L"); p.two("R26", 69.0, ylane["UIO1"] + 6.5, "L"); p.two("R25", 64.0, ylane["UIO1"] + 6.5, "L")
    p.two("R89", 94.0, ylane["UIO2"] - 1.6, "L"); p.two("R90", 93.0, ylane["UIO2"] + 8.4, "L")
    for ref, sig, x in (("C38", "PU2", 81.5), ("C39", "UIO4", 81.5), ("C40", "UIO0", 81.5), ("C41", "UI1", 81.0)):
        p.two(ref, x, ylane[sig] + 1.45, "R")
    for ref, sig in (("C42", "PU2"), ("C43", "UIO3"), ("C44", "UIO2")):
        p.two(ref, 59.0, ylane[sig] + 1.0, "B")
    p.two("C45", 68.5, ylane["UIO4"] + 2.9, "B"); p.two("C46", 70.0, ylane["UIO1"] + 1.9, "B"); p.two("C47", 68.5, ylane["UI4"] + 2.9, "B")

    # --- two-way switch and its reference, between the lanes and the protection
    p.two("R123", 91.0, ylane["UIO2"] + 1.6, "R"); p.two("R124", 91.0, ylane["UIO3"] + 1.6, "R")
    p.ic("U29", 96.5, ylane["UIO2"] + 0.6, 0); p.ic("U30", 96.0, ylane["UIO2"] + 5.1, 0)
    p.ic("U40", 101.8, ylane["UIO2"] + 0.1, 0, hide=True); p.ic("D3", 102.0, ylane["UIO2"] + 5.1, 0, hide=True)
    p.ref("U29", 96.5, ylane["UIO2"] - 1.65); p.ref("U30", 96.0, ylane["UIO2"] + 10.0)
    for k, ref in enumerate(("R122", "C50", "C51", "R126")):
        p.two(ref, 93.0 + 2.1 * k, ylane["UIO2"] - 2.9, "L")
    for k, ref in enumerate(("C48", "C49", "C52", "R127")):
        p.two(ref, 92.5 + 2.1 * k, ylane["UIO2"] + 9.6, "L")
    p.two("R125", 92.5, ylane["UIO2"] + 11.9, "L")

    # --- target side: protection, connectors, analog
    p.ic("U38", 105.5, 11.5, 0, hide=True); p.two("F2", 99.5, 14.0, "R")
    for ref, y in (("U34", 20.4), ("U35", 30.5), ("U36", 41.0), ("U37", 60.0)):
        p.ic(ref, 105.5, y, 0, hide=True)
    p.ic("J3", 113.5, 14.0, 0); p.ic("J4", 113.5, 56.0, 0); p.ref("J3", 113.5, 7.5); p.ref("J4", 110.5, 72.3)
    p.ic("U31", 90.5, 69, 0); p.ic("U32", 98.5, 71, 0); p.ic("U33", 105.5, 69, 90)
    p.ref("U31", 90.5, 67.0); p.ref("U32", 98.5, 67.2); p.ref("U33", 110.0, 76.0)
    p.two("C53", 88.5, 66.3, "T"); p.two("C54", 93.6, 66.8, "L"); p.two("R128", 93.6, 70.2, "R")
    p.two("R129", 89.0, 72.3, "R"); p.two("R130", 93.6, 68.5, "L")
    p.two("C55", 97.5, 65.5, "B"); p.two("C56", 99.0, 65.5, "B"); p.two("R131", 101.5, 65.5, "L")
    p.two("R132", 104.0, 75.0, "R"); p.two("R133", 104.0, 77.3, "R")
    missing = [ref for ref in nl.comps if ref not in b.parts]
    if missing:
        raise SystemExit(f"not placed: {missing}")
    p.finish()
    for net, layer in PLANES.items():
        b.zone(net, layer, box=VT_STRIP if net == "VT" else None, name=f"{net} plane" if net != "VT" else "VT strip")
    b.text("workbench-io main board  -  design only, not built or tested", 40, 77.5, size=1.2)
    return b, rules


def adapter(nl):
    rules = Rules(layers=2, pth=PTH, hole_to_hole=0.45, hole=0.19)
    b = Board("icepi-adapter", nl, rules, {"emulator_daughterboard": f"{HERE}/daughterboard/emulator_daughterboard.pretty"})
    b.polygon([(1.4, 0), (26, 0), (26, 54), (0, 54), (0, 1.4)])
    b.plane_nets, b.zone_nets, b.route_last = {}, ["GND"], ["GND"]   # pours join GND; tracks back them up, routed last
    p = Placer(b)
    p.ic("J2", 13, 27, 0, False)
    p.ic("J1", 11.73, 51.13, 180)                              # pin 1 at the bottom right: the UI pins face the resistors
    for k, ref in enumerate(("R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8")):
        p.two(ref, 6.0, 20.65 + 2.54 * k, "L")
    p.ic("J3", 6.0, 47.0, 0); p.two("R9", 6.0, 42.3, "R"); p.two("R10", 6.0, 43.7, "R")
    p.ref("J1", 19.8, 8.0); p.ref("J3", 9.5, 49.5); p.ref("J2", 19.8, 4.5)
    missing = [ref for ref in nl.comps if ref not in b.parts]
    if missing:
        raise SystemExit(f"not placed: {missing}")
    b.zone("GND", 0, name="GND top")
    b.zone("GND", 1, name="GND bottom")
    b.text("KEY", 22.0, 2.87, size=1.0)
    b.text("workbench-io Icepi Zero adapter - design only, not built", 20.0, 30.0, size=0.8, angle=90)
    return b, rules


def span(b, name):
    """Longest Manhattan distance between two pads of a net, in mm."""
    pts = [(pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)) for ref, pin in b.nl.nets[name] if ref in b.parts
           for p in b.parts[ref].Pads() if p.GetNumber() == pin]
    return max(abs(a[0] - c[0]) + abs(a[1] - c[1]) for a in pts for c in pts) if len(pts) > 1 else 0.0


def route(b, rules):
    """Place the plane vias, then route every net. Nets that fail go first in the next attempt."""
    t0 = time.time()
    last = list(getattr(b, "route_last", []))
    first, best, best_path = [], (10 ** 9, None), f"{tempfile.gettempdir()}/{b.name}-best.kicad_pcb"
    for attempt in range(1):
        for t in list(b.pcb.GetTracks()):
            b.pcb.Remove(t)
        r = Router(b)
        for net in b.plane_nets:
            r.stubs(net)
        for fp, pad in r.pads("GND"):
            if fp.GetReference() == "U1" and pad.GetNumber() == "81":
                r.via_array(pad, "GND", 1.0, 3)
        print(f"   plane vias: {r.vias}, no room: {len(r.failed)}")
        planes = [n for n in b.plane_nets if n != "VT"]
        order = [n for n in b.nl.nets if n not in planes and len(b.nl.nets[n]) > 1]
        order.sort(key=lambda n: span(b, n))                     # short connections first: they have the fewest options
        order = first + [n for n in order if n not in first and n not in last] + last + list(b.plane_nets)
        for k, name in enumerate(order):
            if k % 25 == 0:
                print(f"   {k}/{len(order)} nets, {len(r.failed)} failed, {time.time() - t0:.0f} s", flush=True)
            if name in b.plane_nets:
                r.connect(name, width=WIDTH.get(name), cls=POWER if name == "VT" else SIGNAL, via_cost=60)   # pads without a via
            else:
                r.connect(name, width=WIDTH.get(name), cls=POWER if name in POWER_NETS else SIGNAL, via_cost=300 if name in FAST else 100)
        bad = [f.split(" to ")[0] for f in r.failed if " to " in f]
        print(f"   attempt {attempt + 1}: {len(bad)} nets failed, {r.vias} vias", flush=True)
        for f in r.failed:
            print("      " + f, flush=True)
        if len(r.failed) < best[0]:
            best = (len(r.failed), r)
            b.pcb.Save(best_path)
        if not bad:
            break
        first = bad + [n for n in first if n not in bad]
    if best[1] is not r:
        b.pcb = pcbnew.LoadBoard(best_path)                   # keep the attempt with the fewest failures
        r = best[1]
    os.remove(best_path)
    return r


def finish(b, rules, path, drc=True):
    b.save(path)
    pro = path[:-10] + ".kicad_pro"
    open(pro, "w", encoding="utf-8").write(rules.project(b.name, POWER_NETS))
    open(path[:-10] + ".kicad_dru", "w", encoding="utf-8").write(CUSTOM_RULES)
    if drc:
        cmd = ["kicad-cli", "pcb", "drc", "--schematic-parity", "--severity-all", "--refill-zones", "--save-board", "--format", "json",
               "--units", "mm", "-o", path[:-10] + "-drc.json", path]
        subprocess.run(cmd, check=True, capture_output=True, text=True)
    return json.load(open(path[:-10] + "-drc.json")) if drc else None


def write(out, drc=True, route_it=True):
    files = []
    for name, make in ((("main-board", main_board), ("icepi-adapter", adapter)) if not ONLY else ((ONLY, {"main-board": main_board, "icepi-adapter": adapter}[ONLY]),)):
        os.makedirs(f"{out}/{name}", exist_ok=True)
        net = f"{out}/{name}/{name}.net"
        subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr", "-o", net, f"{HERE}/{name}/{name}.kicad_sch"],
                       check=True, capture_output=True)
        nl = Netlist(net)
        b, rules = make(nl)
        t = time.time()
        if route_it:
            r = route(b, rules)
            print(f"{name}: {len(r.failed)} failed of {len(nl.nets)} nets, {r.vias} vias, {r.expanded} cells expanded, {time.time() - t:.0f} s")
            for f in r.failed[:40]:
                print("   ", f)
        os.remove(net)
        pcb = f"{out}/{name}/{name}.kicad_pcb"
        report = finish(b, rules, pcb, drc)
        if report and os.path.abspath(out) == os.path.abspath(os.path.dirname(HERE)):
            update_doc(os.path.dirname(HERE), name, pcb, report)   # not from --check: the temp dir has no schematic
        if report:
            sev = Counter((v["severity"], v["type"]) for v in report["violations"] + report["schematic_parity"] + report["unconnected_items"])
            print(f"{name}: {len(report['unconnected_items'])} unconnected, {len(report['schematic_parity'])} parity, "
                  f"{len(report['violations'])} other: " + ", ".join(f"{k[0]} {k[1]} x{n}" for k, n in sev.most_common()))
        files += [f"{name}/{name}.kicad_pcb", f"{name}/{name}.kicad_pro", f"{name}/{name}.kicad_dru"]
    return files


def update_doc(root, name, pcb, report):
    """Write the fast-line table (main board) and the rule-check results into docs/layout.md, between the markers."""
    doc = f"{root}/docs/layout.md"
    text = open(doc, encoding="utf-8").read()
    if name == "main-board":
        board = pcbnew.LoadBoard(pcb)
        decoupling = []
        for fp in board.GetFootprints():
            if fp.GetReference().startswith("C") and any(p.GetNetname() == "GND" for p in fp.Pads()) and \
                    any(p.GetNetname() == "+3V3" for p in fp.Pads()):
                decoupling.append((fp.GetReference(), fp.GetPosition()))
        rows = ["| Line | Runs from | Top / bottom length | Layer changes | Nearest 3.3 V decoupling capacitor to each layer change |",
                "|---|---|---:|---:|---|"]
        for net in board.GetNetsByName().values():
            netname = net.GetNetname()
            if netname not in FAST or netname.startswith("T_"):
                continue
            top = bottom = 0.0
            vias = []
            for t in board.GetTracks():
                if t.GetNetname() != netname:
                    continue
                if t.Type() == pcbnew.PCB_VIA_T:
                    vias.append(t.GetPosition())
                elif t.GetLayer() == pcbnew.F_Cu:
                    top += pcbnew.ToMM(t.GetLength())
                else:
                    bottom += pcbnew.ToMM(t.GetLength())
            refs = []
            for v in vias:
                near = min(decoupling, key=lambda c: (c[1] - v).EuclideanNorm()) if decoupling else None
                refs.append(f"{near[0]}, {pcbnew.ToMM((near[1] - v).EuclideanNorm()):.1f} mm" if near else "-")
            where = "slot J2 to " + ("buffer U20" if netname.startswith("UO") else "controller U1" if netname == "CLK" or netname.startswith("UI") and not netname.startswith("UIO")
                                     else "buffers U10, U15 and U26, U27")
            rows.append(f"| `{netname}` | {where} | {top:.0f} / {bottom:.0f} mm | {len(vias)} | {'; '.join(refs) or 'none, whole line on top over ground'} |")
        rows += ["", "Lines on the target side (`T_` nets) run from the 220 Ω resistor to the ESD array and `J3`, see the table below.",
                 "", "| Line | Top / bottom length | Layer changes | Nearest decoupling capacitor |", "|---|---:|---:|---|"]
        for net in sorted(board.GetNetsByName().values(), key=lambda n: n.GetNetname()):
            netname = net.GetNetname()
            if not netname.startswith("T_") or netname == "T_VT":
                continue
            top = bottom = 0.0
            vias = []
            for t in board.GetTracks():
                if t.GetNetname() != netname:
                    continue
                if t.Type() == pcbnew.PCB_VIA_T:
                    vias.append(t.GetPosition())
                elif t.GetLayer() == pcbnew.F_Cu:
                    top += pcbnew.ToMM(t.GetLength())
                else:
                    bottom += pcbnew.ToMM(t.GetLength())
            refs = [f"{min(decoupling, key=lambda c: (c[1] - v).EuclideanNorm())[0]}, "
                    f"{pcbnew.ToMM((min(decoupling, key=lambda c: (c[1] - v).EuclideanNorm())[1] - v).EuclideanNorm()):.1f} mm" for v in vias]
            rows.append(f"| `{netname}` | {top:.0f} / {bottom:.0f} mm | {len(vias)} | {'; '.join(refs) or 'none'} |")
        block = "\n".join(rows) + "\n"
    else:
        block = ("On the adapter the same lines run from the Icepi Zero socket to the edge contacts, with 1 kΩ in each `UI` line.\n"
                 "The board is 2-layer with a ground pour on both sides, so every trace has ground beside it on its own layer,\n"
                 "and the ground contacts are through-hole and join the two pours.\n")
    text = re.sub(r"<!-- fast:begin -->\n.*?<!-- fast:end -->", "<!-- fast:begin -->\n" + block + "<!-- fast:end -->", text, flags=re.S)
    drc = [f"### {name}", ""]
    v = report["violations"] + report["schematic_parity"] + report["unconnected_items"]
    counts = Counter((x["severity"], x["type"]) for x in v)
    drc += [f"| Result | Count |", "|---|---:|", f"| Unconnected items | {len(report['unconnected_items'])} |"]
    drc += [f"| {sev} {typ} | {n} |" for (sev, typ), n in sorted(counts.items())]
    drc += ["", "Checks the project switches off: " + ", ".join(f"{c['key']}" for c in report["ignored_checks"]) + ".", ""]
    lib = [x for x in v if x["type"] == "lib_footprint_issues"]
    if lib:
        drc += [f"{len(lib)} warnings of type lib_footprint_issues are not listed: the project's library table does not name KiCad's "
                "standard libraries, which is where the script took the footprints from.", ""]
    unc = Counter(m.group(1) for x in report["unconnected_items"] for i in x["items"] for m in [re.search(r"\[([^\]]*)\]", i["description"])] if m)
    if unc:
        drc += ["Unconnected items by net: " + ", ".join(f"`{n}` ({k})" for n, k in unc.most_common()) + ".", ""]
    rest = [x for x in v if x["type"] not in ("lib_footprint_issues", "unconnected_items")]
    if rest:
        drc += ["Every other violation:", ""] + [f"- {x['severity']} {x['type']}: {x['description']} — " + "; ".join(f"{i['description']} at ({i['pos']['x']}, {i['pos']['y']})" for i in x["items"]) for x in rest]
    block = "\n".join(drc) + "\n"
    mark = f"<!-- drc:{name}:begin -->"
    if mark in text:                                           # one section per board, so both boards end up on the page
        text = re.sub(re.escape(mark) + r"\n.*?<!-- drc:" + re.escape(name) + r":end -->", mark + "\n" + block + f"<!-- drc:{name}:end -->", text, flags=re.S)
    else:
        text = text.replace("<!-- drc:begin -->\n", "<!-- drc:begin -->\n" + mark + "\n" + block + f"<!-- drc:{name}:end -->\n")
    open(doc, "w", encoding="utf-8").write(text)


if __name__ == "__main__":
    check, drc, route_it = "--check" in sys.argv, "--no-drc" not in sys.argv, "--no-route" not in sys.argv
    ONLY = ONLY[0] if ONLY else None
    if check:
        with tempfile.TemporaryDirectory() as t:
            old = [f for f in write(t) if not os.path.exists(f"{HERE}/{f}") or not filecmp.cmp(f"{t}/{f}", f"{HERE}/{f}", shallow=False)]
        print("Out of date: " + ", ".join(old) if old else "All board files are up to date.")
        sys.exit(1 if old else 0)
    print("Wrote " + ", ".join(write(HERE, drc, route_it)))
