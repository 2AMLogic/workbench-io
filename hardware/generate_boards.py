"""Write the KiCad boards of the main board and the Icepi Zero adapter from the schematic netlists.

  generate_boards.py                   place both boards, add the saved routing, refill zones and run the rule check
  generate_boards.py --check           check the committed boards, projects, DRC results and layout notes
  generate_boards.py --no-route        place only (fast, for working on the floorplan)

Needs kicad-cli 10 and its Python module pcbnew. Placement is in this file. The routing comes from the Specctra session
files that route_boards.py writes; run that first after changing the placement or the netlist.
Design rules and the floorplan: docs/layout.md.
"""
import argparse
import json, os, re, shutil, subprocess, sys, tempfile
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HERE = str(ROOT / "hardware")
sys.path.insert(0, os.path.join(HERE, "lib"))
from kicpcb import Board, Netlist, Rules  # noqa: E402
from generate_schematics import HEADERS, LIGHTS  # noqa: E402
import pcbnew  # noqa: E402

MM = pcbnew.ToMM
PLANES = {"GND": 2, "+3V3": 5, "VT": 5}             # main board: net -> layer of its zone
SIZE = (120.0, 90.0)                                # main board, mm
VT_STRIP = (72.0, 16.0, 84.0, 78.0)                 # x0, y0, x1, y1 of the VT zone on layer 5
POWER_NETS = ["+5V", "VBUS", "VT", "T_VT", "DVDD", "VREG_LX", "VREG_AVDD"]
WIDTH = {"VBUS": 0.5}                               # the other supply tracks use the Power class, 0.3 mm
FAST = [f"UO{n}" for n in range(8)] + [f"UI{n}" for n in range(8)] + ["CLK"] + [f"UIO{n}" for n in range(8)] + [f"T_UIO{n}" for n in range(8)] \
       + ["T_UO0", "T_UO1", "T_UO2", "T_UI1", "T_UI2", "T_UI4"]
CONTROLLER_LINES = {"CLK", *(f"UI{i}" for i in range(8))}
PTH = 0.28                      # JLCPCB: plated hole to track, 0.28 mm minimum (0.35 advised)
VIA_HOLES = 0.25                # JLCPCB: 0.2 mm between via holes
CUSTOM_RULES = f"""(version 1)
	# JLCPCB capabilities, read 2026-12-27: a plated through hole needs 0.28 mm to a track, more than the 0.15 mm default
	(rule "Plated hole to track"
		(condition "A.Type == 'Pad' && A.Pad_Type == 'Through-hole'")
		(constraint clearance (min {PTH}mm))
	)
	# JLCPCB asks for 0.2 mm between via holes. The 0.45 mm default is for the holes of pads
	(rule "Via hole to via hole"
		(condition "A.Type == 'Via' && B.Type == 'Via'")
		(constraint hole_to_hole (min {VIA_HOLES}mm))
	)
"""
ROT = {"L": 0, "R": 180, "B": 90, "T": 270}         # where pad 1 of a two-pad part points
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
    "UIO5": dict(gate="U17", oe="R70", tx="R72", rx="R106", pd="R107", pull="R36"),
    "UIO6": dict(gate="U18", oe="R73", tx="R75", rx="R109", pd="R110", pull="R37"),
    "UIO7": dict(gate="U19", oe="R76", tx="R78", rx="R112", pd="R113", pull="R38"),
    "UI1": dict(rx="R115", pd="R116", oerx="R117"), "UI2": dict(rx="R118", pd="R119"), "UI4": dict(rx="R120", pd="R121")}


# KiCad's 3D library has no STEP file for these packages. The main board uses clearance envelopes instead: docs/housing.md
MODELS = {"U1": "RP2350B-clearance.step", "U31": "DAC80502DRX-clearance.step"}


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
    rules = Rules(layers=6, pth=PTH, hole_to_hole=0.45, hole=0.19, via_drill=0.2, via_dia=0.45)
    b = Board("main-board", nl, rules, {"emulator_daughterboard": f"{HERE}/daughterboard/emulator_daughterboard.pretty"})
    b.outline(*SIZE, radius=3)
    p = Placer(b)
    for i, (x, y) in enumerate(((4, 4), (116, 4), (4, SIZE[1] - 4), (116, SIZE[1] - 4)), 1):
        b.add(f"H{i}", "MountingHole:MountingHole_3.2mm_M3", x, y).Reference().SetVisible(False)

    # --- emulator slot: contacts 1-20 on the right, beside the controller and its series resistors
    p.ic("J2", 17, 40, 180)
    for ref, y in (("R16", 46.35), ("R17", 43.81), ("R18", 41.27), ("R19", 38.73), ("R20", 33.65), ("R21", 31.11), ("R22", 28.57),
                   ("R23", 26.03), ("R24", 20.95), ("R15", 59.05)):
        p.two(ref, 33.3, y, "R")
    for ref, y in (("R28", 56.51), ("R29", 53.97), ("R30", 51.43)):
        p.two(ref, 37.6, y, "L")
    for k in range(8):                                    # results from the emulator, UO1 to UO7 and UIO7
        p.two(f"R{134 + k}", 36.8, 33.2 + 1.6 * k, "L")
    p.two("R32", 36.8, 30.4, "L"); p.two("R31", 37.6, 62.0, "L")
    p.two("C29", 34.5, 64.13, "L"); p.two("C30", 34.5, 66.6, "L")

    # --- controller. Each supply pin has a capacitor within about 3 mm, the core regulator's parts sit beside its pins on
    # the left, and the crystal is below right, next to XIN and XOUT.
    p.ic("U1", 44.5, 24, 90); p.ref("U1", 50.9, 16.9)
    for ref, x in (("C20", 40.9), ("C12", 43.7), ("C19", 45.1), ("C18", 48.3)):               # top: pins 59/60, 51 (core), 50, 41
        p.two(ref, x, 16.9, "B")
    for ref, x in (("C22", 40.9), ("C23", 42.7), ("C24", 45.1), ("C25", 48.3)):
        p.two(ref, x, 14.6, "B")
    for ref, x in (("C15", 42.3), ("C14", 44.3), ("C16", 46.3)):                              # bottom: pins 5, 10 (core), 15
        p.two(ref, x, 31.0, "T")
    p.two("C13", 51.6, 24.6, "L"); p.two("C17", 51.6, 25.7, "L")                              # right: pins 32 (core), 24/29
    p.two("C21", 36.8, 26.2, "R")                                                             # left: pin 76
    p.two("L1", 36.4, 20.6, "R"); p.two("C9", 35.6, 18.0, "B"); p.two("C10", 36.7, 23.2, "R") # regulator: pins 62 to 69
    p.two("C11", 37.6, 17.8, "B"); p.two("R6", 39.2, 17.1, "T")                               # and its filtered supply, pin 61
    p.ic("Y1", 52.0, 30.9, 270, hide=True); p.two("C27", 48.9, 31.4, "T"); p.two("C28", 52.4, 33.6, "R"); p.two("R10", 51.6, 28.3, "L")
    p.ic("U4", 41.5, 8.0, 270); p.two("R7", 46.8, 1.5, "R"); p.two("R8", 47.5, 5.5, "L"); p.two("C26", 45.9, 11.4, "L")
    p.ic("SW1", 51.0, 2.5, 0); p.ref("SW1", 52.5, 5.0)
    p.ic("J5", 40.8, 40.5, 0); p.ic("SW2", 46.5, 40.5, 0); p.two("R9", 46.5, 43.5, "T"); p.ref("SW2", 48.5, 38.1)

    # --- USB-C and power, top left
    p.ic("J1", 13.5, 3.1, 180); p.ic("U2", 13.5, 10.4, 0, hide=True); p.ref("J1", 7.5, 9.5); p.ref("U3", 29.5, 6.0); p.ref("U4", 41.5, 2.6)
    p.two("R1", 16.7, 9.5, "T"); p.two("R2", 10.3, 9.5, "T")
    p.two("F1", 21.0, 4.5, "B"); p.two("C1", 24.0, 4.0, "B"); p.two("C2", 24.0, 7.5, "T")
    p.ic("U3", 29.5, 6.0, 0); p.two("C3", 28.0, 11.4, "L"); p.two("C4", 31.9, 11.4, "L"); p.two("C5", 36.2, 9.6, "L")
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
    p.ref("J6", 81.5, 5.5); p.ref("JP1", 71.1, 16.0); p.ref("JP2", 80.9, 16.0)
    p.ref("U6", 58.0, 6.0); p.ref("U39", 70.5, 6.0); p.ref("U7", 56.5, 9.1); p.ref("U8", 61.0, 9.1); p.ref("U9", 65.5, 9.1)

    # --- lanes: gate, receiver, sender, then the resistors towards the target. Lane order follows the controller's
    # select pins (top to bottom: UO2 .. UO0, UIO7, UIO6, UIO5 .. UIO0), so the select lines never cross.
    ylane = dict(zip(LANES, LANE_Y))
    # KiCad truncates to integer nanometres. Round the mean to that grid before placing the footprint.
    centre = lambda *names: round(sum(ylane[n] for n in names) / len(names), 6)
    for ref, y in (("U27", centre("UIO7", "UIO6", "UIO5", "UIO4")), ("U26", centre("UIO3", "UIO2", "UIO1", "UIO0")), ("U28", centre("UI1", "UI2", "UI4"))):
        p.ic(ref, 67.5, y, 0); p.ref(ref, 67.5, y - (3.75 if ref != "U28" else 3.4))
    for ref, y in (("U20", centre("UO2", "UO1", "UO0", "PU2")), ("U15", centre("UIO7", "UIO6", "UIO5", "UIO4")),
                   ("U10", centre("UIO3", "UIO2", "UIO1", "UIO0")), ("U25", ylane["UI1"])):
        p.ic(ref, 76, y, 0); p.ref(ref, 76, y)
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
            p.two(parts["oerx"], 61.3 if sig != "UI1" else 61.6, y, "L")
        if "pull" in parts:
            p.two(parts["pull"], 59.0, y + 1.0, "L")
    p.ic("D4", 66.0, ylane["UIO1"] + 3.0, 0, hide=True)
    p.two("R27", 66.5, ylane["UIO1"] + 6.5, "L"); p.two("R26", 69.0, ylane["UIO1"] + 6.5, "L"); p.two("R25", 64.0, ylane["UIO1"] + 6.5, "L")
    p.two("R89", 94.0, ylane["UIO2"] - 1.6, "L"); p.two("R90", 93.0, ylane["UIO2"] + 8.4, "L")
    for ref, sig, x in (("C38", "PU2", 81.5), ("C39", "UIO4", 81.5), ("C40", "UIO0", 81.5), ("C41", "UI1", 81.0)):
        p.two(ref, x, ylane[sig] + 1.45, "R")
    for ref, sig in (("C42", "PU2"), ("C43", "UIO3"), ("C44", "UIO2")):
        p.two(ref, 59.0, ylane[sig] + 1.0, "B")
    p.two("C45", 70.0, ylane["UIO4"] + 2.9, "B"); p.two("C46", 70.0, ylane["UIO1"] + 1.9, "B"); p.two("C47", 73.4, ylane["UI4"] - 2.8, "B")

    # --- two-way switch and its reference, between the lanes and the protection
    p.two("R123", 91.0, ylane["UIO2"] + 1.6, "R"); p.two("R124", 91.0, ylane["UIO3"] + 1.6, "R")
    p.ic("U29", 96.5, ylane["UIO2"] + 0.6, 0); p.ic("U30", 96.0, ylane["UIO2"] + 5.1, 0)
    p.ic("U40", 101.8, ylane["UIO2"] + 0.1, 0, hide=True); p.ic("D3", 102.0, ylane["UIO2"] + 5.1, 0, hide=True)
    p.ref("U29", 96.5, ylane["UIO2"] - 1.65); p.ref("U30", 96.0, ylane["UIO2"] + 5.1)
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
    bring_up(b, p, ylane)
    pullups(b, p)
    missing = [ref for ref in nl.comps if ref not in b.parts]
    if missing:
        raise SystemExit(f"not placed: {missing}")
    p.finish()
    for ref, filename in MODELS.items():
        b.model(ref, "${KIPRJMOD}/models/" + filename)
    b.via_grid("U1", "81", 1.0, 3)
    power_path(b)
    for net, layer in PLANES.items():
        b.zone(net, layer, box=VT_STRIP if net == "VT" else None, name=f"{net} plane" if net != "VT" else "VT strip",
               priority=1 if net == "VT" else 0)
    for layer, side in ((0, "top"), (1, "bottom")):       # joins vias only: the pads already reach the plane
        b.zone("GND", layer, name=f"GND {side}", connection=pcbnew.ZONE_CONNECTION_NONE)
    b.stitch_nets = FAST + ["C_CLK", "T_SCL", "T_SDA", "PCA_SCL", "PCA_SDA"] + [f"C_UI{n}" for n in range(8)]
    b.text("workbench-io main board  -  design only, not built or tested", 36, 88.75, size=1.0)
    return b, rules


U41_ROT = 0
LIGHT_X, LIGHT_PITCH, LIGHT_Y = 17.5, 4.9, (73.0, 77.0, 81.0)      # first light, spacing, and the three rows the microcontroller drives
POWER_LIGHTS = [("D29", "R166", "5V"), ("D30", "R167", "3V3"), ("D31", "R168", "TARGET\nOK"), ("D2", "R14", "OUTPUTS\nON"), ("D32", "R169", "EMU\nRUN"),
                ("D1", "R13", "STATUS")]
POWER_Y, POWER_PITCH = 86.2, 7.0
HEADER_ROWS = [(["J10", "J13", "J14", "J12"], 85.3, 6.4, 3.0),       # headers, first x, spacing, y of pin 1
               (["J9", "J11", "J20", "J15", "J16", "J17", "J18", "J19", "J21"], 75.6, 4.3, 82.0), (["J7", "J8"], 55.2, 3.6, 67.0)]


def bring_up(b, p, ylane):
    """Lights, their microcontroller, the practice switch and the test headers. Resistors on fast lines sit at the line."""
    # lights: three rows of eight, then the supply and safety lights
    refs = iter(range(5, 29))
    for row, y in zip(LIGHTS, LIGHT_Y):
        for k, name in enumerate(row):
            x = LIGHT_X + LIGHT_PITCH * k
            p.ic(f"D{next(refs)}", x, y, 180, hide=True)
            b.text(name, x, y - 1.75)
    for k, (d, r, name) in enumerate(POWER_LIGHTS):
        x = LIGHT_X + POWER_PITCH * k
        p.ic(d, x, POWER_Y, 180, hide=True); p.two(r, x + 2.75, POWER_Y, "R")
        lines = name.split("\n")
        for i, line in enumerate(lines):
            b.text(line, x, POWER_Y - 1.75 - 1.4 * (len(lines) - 1 - i))
    for heading, x, y in (("LINES", 9.6, (LIGHT_Y[0] + LIGHT_Y[1]) / 2 - 0.8), ("PROTOCOL", 9.6, LIGHT_Y[2] - 0.8), ("RESULT", 57.9, LIGHT_Y[2]),
                          ("POWER", 11.5, POWER_Y - 1.2)):
        b.text(heading, x, y, size=1.2, thickness=0.2)
    # their microcontroller, below the lanes and out of the way of the lines from the slot
    p.ic("U41", 67.4, 77.6, U41_ROT); p.ref("U41", 67.4, 77.6)
    p.two("C57", 61.3, 74.0, "B"); p.two("C58", 61.3, 76.6, "B"); p.two("C59", 61.3, 79.2, "B")
    for k in range(8):                                        # columns
        p.two(f"R{157 + k}", 62.4 + 2.1 * (k % 4), 84.2 + 1.1 * (k // 4), "L")
    p.two("R165", 62.4, 86.4, "L")
    for q, r, x, y in (("Q1", "R154", 57.2, 74.2), ("Q2", "R155", 57.2, 77.8), ("Q3", "R156", 58.4, 84.4)):
        p.ic(q, x, y, 0, hide=True)
        p.two(r, x + 2.5, y, "T")
    p.ic("J22", 43.0, 66.6, 90, hide=True); b.text("LIGHTS SWD", 46.8, 68.9)
    for k, pin in enumerate(("CK", "G", "IO", "RST")):
        b.text(pin, 43.0 + 2.54 * k, 64.55)
    p.two("R147", 39.8, 66.0, "R"); p.two("R148", 39.8, 67.2, "R"); p.two("R185", 46.5, 62.8, "L")
    # taps on the lines
    for ref, sig in (("R142", "UIO0"), ("R143", "UIO1"), ("R144", "UIO4"), ("R145", "UIO5"), ("R146", "UIO6")):
        p.two(ref, 59.0, ylane[sig] + 2.2, "R")
    for ref, sig in (("R182", "UIO7"), ("R183", "UO0")):
        p.two(ref, 61.3, ylane[sig] + 1.6, "L")
    p.two("R174", 33.3, 60.2, "L"); p.two("R190", 39.0, 34.8, "L")
    p.ic("U42", 61.4, (ylane["UIO2"] + ylane["UIO3"]) / 2, 180, hide=True); p.two("C60", 64.6, 51.7, "L")
    # practice switch. Its 1k sits where OUT_EN passes, beside the gates
    p.ic("U43", 46.2, 54.0, 0, hide=True); p.two("C61", 45.2, 57.6, "L"); p.two("R149", 47.3, 57.6, "L")
    p.two("R189", 51.6, 52.5, "R")
    for k, ref in enumerate(("R150", "R151", "R152", "R153")):
        p.two(ref, 75.6 + 2.1 * (k // 2), 71.2 + 1.1 * (k % 2), "R")
    # hardware lights, beside the lock-out. The 1k taps sit at the safety nets
    p.ic("U44", 84.6, 10.8, 0, hide=True); p.two("C62", 84.6, 13.0, "L")
    p.two("R194", 51.0, 12.2, "L"); p.two("R195", 53.35, 19.35, "T")     # between the controller and the safety nets it reads
    p.two("R186", 63.4, 3.1, "L"); p.two("R187", 69.0, 9.5, "L"); p.two("R188", 71.1, 9.5, "L")
    # the comparator behind TARGET OK, on the VT plane
    p.ic("U45", 77.0, 76.2, 0, hide=True); p.two("C63", 73.8, 76.2, "B")
    for k, ref in enumerate(("R191", "R192", "R193")):
        p.two(ref, 80.4, 75.1 + 1.1 * k, "L")
    # test headers
    for refs, x0, pitch, y in HEADER_ROWS:
        for k, ref in enumerate(refs):
            x = x0 + pitch * k
            p.ic(ref, x, y, 0, hide=True)
            b.text(HEADERS[ref][0], x - (0.5 if ref == "J7" else 0), y - 2.1); b.text("G", x, y + 4.7)
    for ref, x in (("R173", 88.5), ("R176", 91.7), ("R177", 98.1), ("R175", 102.9)):
        p.two(ref, x, 9.4, "L")
    p.two("R170", 48.7, 62.8, "L"); p.two("R171", 62.4, 69.6, "B"); p.two("R172", 37.4, 14.9, "L"); p.two("R184", 98.5, 75.4, "R")
    for k, ref in enumerate(("R178", "R179", "R180", "R181")):    # behind the line resistors and the buffer, so their place does not matter
        p.two(ref, 85.0 + 4.2 * k, 78.6, "L")


def pullups(b, p):
    """Keep the relays on top. Low-profile parts fit within the 5 mm under the board, clear of through-hole headers."""
    # K1 at J3, K2 at U29. Both have the NC throws towards the two-way switch.
    for k, y in ((1, 21.5), (3, 33), (2, 44.5)):
        p.ic(f"K{k}", 96, y, 180, hide=True)

    # Positions viewed through the board from the top. Mirroring around the horizontal axis puts pin 1 at lower left.
    back = Placer(b)

    def place(ref, x, y, angle=0):
        fp = b.place(ref, x, y, angle, hide_ref=True)
        fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_TOP_BOTTOM)
        back.check(ref)

    def row(first, count, x, y):
        for i in range(count):
            place(f"R{first + i}", x + i * 2.4, y)

    # Interlocks and their bypass capacitors, below the controller's select lines and the buffer lanes.
    for ic, cap, x, y in ((48, 72, 60, 5), (54, 73, 60, 15), (55, 81, 60, 25),
                          (57, 83, 60, 35), (56, 82, 60, 45), (66, 92, 60, 55),
                          (49, 84, 81, 24), (50, 85, 81, 34), (51, 86, 81, 44),
                          (52, 87, 71, 55), (53, 88, 81, 55)):
        place(f"U{ic}", x, y)
        place(f"C{cap}", x + 3, y + 3.8)
    for ic, cap, x, y in ((59, 70, 48, 6), (60, 71, 53, 6), (47, 74, 52, 14), (58, 89, 70, 45)):
        place(f"U{ic}", x, y)
        place(f"C{cap}", x + 1, y + 2.9)
    row(200, 5, 48, 11)
    place("U62", 70, 29)
    place("C91", 73, 34.2)
    row(237, 5, 65, 22)
    row(242, 5, 65, 37)
    row(247, 2, 68, 40)
    place("U61", 69, 6)
    place("C90", 71, 9)
    row(249, 2, 67, 11)
    # Coil drivers and clamps near the relays, between the protection arrays and the signal switches.
    for k, y in ((1, 24), (3, 36), (2, 48)):
        place(f"Q{k + 3}", 105, y)
        place(f"D{32 + k}", 105, y + 4)
    row(205, 2, 101, 32)
    # Repeater and B-side bleeds towards K2. Keep the A dividers and switches towards K1.
    place("U46", 94, 48)
    place("C75", 91, 51)
    place("C76", 97, 51)
    row(207, 3, 92, 54)
    row(210, 4, 91, 13)
    row(214, 4, 91, 15)
    place("R218", 89, 10)
    place("D36", 83, 12)
    place("C77", 88, 13)
    place("C93", 88, 16)
    for k, y in enumerate((21, 31, 41)):
        place(f"U{63 + k}", 94, y)
        place(f"C{78 + k}", 97, y + 3.8)
        if k < 2:
            row(219 + 8 * k, 4, 87, y + 5.5)
            row(223 + 8 * k, 4, 86.6, y + 4)
        else:
            row(235, 2, 87, y + 4)


def power_path(b):
    """USB supply, fuse, regulator and its outputs. Drawn here and locked: this path carries the whole board's current, and
    an autorouter treats it as one more net."""
    def line(net, layer, width, *points):
        for (x0, y0), (x1, y1) in zip(points, points[1:]):
            b.track(net, x0, y0, x1, y1, layer, width).SetLocked(True)

    def vias(net, *points):
        for x, y in points:
            b.via(net, x, y).SetLocked(True)

    line("VBUS", 0, 0.5, (15.9, 6.78), (15.9, 8.1), (20.1, 8.1), (21.0, 7.2), (21.0, 5.9))     # J1 to F1
    line("VBUS", 0, 0.5, (11.1, 6.78), (11.1, 8.1)); line("VBUS", 1, 0.5, (11.1, 8.1), (15.9, 8.1))
    vias("VBUS", (11.1, 8.1), (15.9, 8.1))
    line("+5V", 0, 0.8, (21.0, 3.1), (22.5, 3.1), (22.5, 4.95), (24.0, 4.95), (24.0, 7.02))    # F1 to C1 and C2
    line("+5V", 0, 0.5, (24.0, 4.95), (24.6, 4.35), (25.25, 3.7), (26.35, 3.7))                # to the regulator's input
    line("+3V3", 0, 0.8, (26.35, 8.3), (26.35, 9.9), (27.05, 10.6), (27.05, 11.4))             # its output to C3
    line("+3V3", 0, 0.8, (24.0, 9.9), (28.4, 9.9))
    vias("+3V3", (24.0, 9.9), (24.7, 9.9), (25.4, 9.9), (27.7, 9.9), (28.4, 9.9))              # and into the 3.3 V plane
    line("GND", 0, 1.5, (32.65, 6.0), (34.7, 6.0))                                            # ground and heat from its tab
    line("GND", 0, 0.8, (34.7, 4.2), (34.7, 7.8))
    vias("GND", *((34.7, 4.2 + 0.9 * k) for k in range(5)))


def adapter(nl):
    rules = Rules(layers=2, pth=PTH, hole_to_hole=0.45, hole=0.19)
    b = Board("icepi-adapter", nl, rules, {"emulator_daughterboard": f"{HERE}/daughterboard/emulator_daughterboard.pretty"})
    b.polygon([(1.4, 0), (26, 0), (26, 54), (0, 54), (0, 1.4)])
    p = Placer(b)
    p.ic("J2", 13, 27, 0, False)
    p.ic("J1", 11.73, 51.13, 180)                              # pin 1 at the bottom right: the UI pins face the resistors
    for k, ref in enumerate(("R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8")):
        p.two(ref, 6.0, 20.65 + 2.54 * k, "L")
    p.ic("J3", 6.0, 47.0, 0); p.two("R9", 6.0, 42.3, "R"); p.two("R10", 6.0, 43.7, "R"); p.two("R11", 17.3, 24.5, "L")
    p.ref("J1", 19.8, 8.0); p.ref("J3", 9.5, 49.5); p.ref("J2", 19.8, 4.5)
    missing = [ref for ref in nl.comps if ref not in b.parts]
    if missing:
        raise SystemExit(f"not placed: {missing}")
    p.finish()
    b.zone("GND", 0, name="GND top")
    b.zone("GND", 1, name="GND bottom")
    b.text("KEY", 22.0, 2.87, size=1.0)
    b.text("workbench-io Icepi Zero adapter - design only, not built", 20.0, 30.0, size=0.8, angle=90)
    return b, rules


BOARDS = {"main-board": main_board, "icepi-adapter": adapter}
LAYOUT_DOC = Path("docs/layout.md")
DIAGNOSTICS = ("violations", "schematic_parity", "unconnected_items")
IGNORED_REASONS = {     # checks KiCad switches off by default; the project leaves them off
    "footprint_filters_mismatch": "compares a footprint's name with the symbol's suggested patterns, a library hint and not a "
                                  "board rule",
    "footprint_type_mismatch": "compares a footprint's SMD or through-hole attribute with its pads, not copper; check the "
                               "placement files before any assembly",
    "missing_courtyard": "reports footprints with no courtyard outline; overlaps of the courtyards that exist are still "
                         "checked",
    "track_not_centered_on_via": "reports a track that meets a via off centre; open connections are still checked",
    "tuning_profile_track_geometries": "the project defines no tuning profile or controlled impedance",
}


ACCEPTED = {            # warnings that stay, and why
    ("icepi-adapter", "net_conflict"): "contact 40 is the key position of daughterboard.md; it has no copper on purpose",
}


def canonicalize_report(report):
    """Sort diagnostics for stable comparisons and for the layout notes."""
    def item_key(item):
        return (item["description"], item["pos"]["x"], item["pos"]["y"], item.get("uuid", ""))

    for key in DIAGNOSTICS:
        for entry in report[key]:
            entry["items"].sort(key=item_key)
        report[key].sort(key=lambda e: (e["severity"], e["type"], e["description"], [item_key(i) for i in e["items"]]))
    report["ignored_checks"].sort(key=lambda entry: entry["key"])
    return report


FILL_POINTS = re.compile(r'(\(filled_polygon\s+\(layer "[^"]*"\)(?:\s+\(island(?: yes)?\))?\s+\(pts)((?:\s+\(xy [-\d.]+ [-\d.]+\))+)')


def canonicalize_board(text):
    """Drop the points of a zone fill that lie on a straight edge between their neighbours.

    KiCad's refill keeps or leaves out such a point from one machine to another. The copper is the same either way.
    """
    def redundant(a, b, c):
        ux, uy, vx, vy = b[0] - a[0], b[1] - a[1], c[0] - b[0], c[1] - b[1]
        return ux * vy == uy * vx and ux * vx + uy * vy > 0            # on the line, and not where the outline turns back

    def outline(match):
        points = []                                                    # (x, y) in whole nanometres
        for x, y in re.findall(r"\(xy (\S+) ([^\s)]+)\)", match[2]):
            point = (round(float(x) * 1e6), round(float(y) * 1e6))
            while len(points) > 1 and redundant(points[-2], points[-1], point):
                points.pop()
            points.append(point)
        while len(points) > 2 and redundant(points[-2], points[-1], points[0]):    # the outline is closed
            points.pop()
        while len(points) > 2 and redundant(points[-1], points[0], points[1]):
            points.pop(0)
        return match[1] + "".join(f" {x},{y}" for x, y in points)

    return FILL_POINTS.sub(outline, text)


def board_matches(generated, committed):
    if not committed.is_file():
        return False
    if committed.name.endswith("-drc.json"):
        def diagnostics(path):
            report = canonicalize_report(json.loads(path.read_text(encoding="utf-8")))
            for key in ("date", "kicad_version"):
                report.pop(key, None)
            # KiCad can pick any track or via from a disconnected cluster to
            # illustrate the same open connection. The board geometry is
            # compared separately, and all other diagnostics retain their items.
            report["unconnected_items"] = Counter(
                (v["type"], v["severity"], v["description"],
                 tuple(sorted(nets_in(v))) or json.dumps(v["items"], sort_keys=True))
                for v in report["unconnected_items"]
            )
            return report

        return diagnostics(generated) == diagnostics(committed)
    if committed.suffix == ".kicad_pcb":
        return canonicalize_board(generated.read_text(encoding="utf-8")) == canonicalize_board(committed.read_text(encoding="utf-8"))
    return generated.read_bytes() == committed.read_bytes()


def kicad_version():
    return subprocess.run(["kicad-cli", "version"], check=True, capture_output=True, text=True).stdout.strip()


def version_mismatches(names, current, root=ROOT):
    """Boards whose committed files another KiCad wrote. Even a patch release can serialize a board differently."""
    mismatches = []
    for name in names:
        report = root / "hardware" / name / f"{name}-drc.json"
        if report.is_file():
            committed = json.loads(report.read_text(encoding="utf-8")).get("kicad_version")
            if committed != current:
                mismatches.append(f"{name} was written with KiCad {committed}, this host has {current}")
    return mismatches


def stage_drc_inputs(out, names):
    """Give KiCad the same schematic, subsheets and libraries in every scratch project."""
    hardware = out / "hardware"
    hardware.mkdir()
    for name in ("daughterboard", "lib"):
        (hardware / name).symlink_to(ROOT / "hardware" / name, target_is_directory=True)
    for name in names:
        source = ROOT / "hardware" / name
        target = hardware / name
        target.mkdir()
        for path in sorted(source.glob("*.kicad_sch")) + [source / "sym-lib-table"]:
            (target / path.name).symlink_to(path)


def write_footprint_table(path, libraries):
    """Check footprints against the libraries used for placement on this run."""
    rows = ["(fp_lib_table", "  (version 7)"]
    for name, directory in sorted(libraries.items()):
        rows.append(f'  (lib (name {json.dumps(name)})(type "KiCad")(uri {json.dumps(directory)})(options "")(descr ""))')
    path.write_text("\n".join(rows + [")", ""]), encoding="utf-8")


def place_board(name, scratch):
    """The unrouted board, built from a netlist exported into scratch."""
    net = scratch / f"{name}.net"
    subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr", "-o", net,
                    ROOT / "hardware" / name / f"{name}.kicad_sch"], check=True, stdout=subprocess.DEVNULL)
    return BOARDS[name](Netlist(net))


def write(out, names, drc=True, route_it=True):
    """Generate into a scratch tree. Return the paths of files to check or publish."""
    if drc:
        stage_drc_inputs(out, names)
    files, doc_updates = [], []
    for name in names:
        board_dir = out / "hardware" / name
        board_dir.mkdir(parents=True, exist_ok=True)
        b, rules = place_board(name, board_dir)
        if route_it:
            tracks, vias = b.import_session(ROOT / "hardware" / name / f"{name}.ses", board_dir)
            print(f"{name}: {tracks} tracks and {vias} vias from the saved session, "
                  f"{b.stitch()} ground vias added beside layer changes", flush=True)
            in_pads = b.vias_in_pads(allowed=[("U1", "81")])          # the controller's thermal pad needs its vias
            if in_pads:
                raise SystemExit(f"{name}: {len(in_pads)} vias in solder pads: {', '.join(in_pads[:10])}")
        pcb = board_dir / f"{name}.kicad_pcb"
        project = pcb.with_suffix(".kicad_pro")
        custom_rules = pcb.with_suffix(".kicad_dru")
        b.save(str(pcb))
        project.write_text(rules.project(b.name, POWER_NETS), encoding="utf-8")
        custom_rules.write_text(CUSTOM_RULES, encoding="utf-8")
        files.extend(f.relative_to(out) for f in (pcb, project, custom_rules))
        if drc:
            write_footprint_table(board_dir / "fp-lib-table", b.libdirs)
            report_path = board_dir / f"{name}-drc.json"
            subprocess.run(["kicad-cli", "pcb", "drc", "--schematic-parity", "--severity-all", "--refill-zones",
                            "--save-board", "--format", "json", "--units", "mm", "-o", report_path, pcb],
                           check=True, stdout=subprocess.DEVNULL)
            report = canonicalize_report(json.loads(report_path.read_text(encoding="utf-8")))
            report_path.write_text(json.dumps(report, indent=4, ensure_ascii=False) + "\n", encoding="utf-8")
            files.append(report_path.relative_to(out))
            doc_updates.append((name, str(pcb), report))
            print(f"{name}: {len(report['unconnected_items'])} unconnected, {len(report['schematic_parity'])} parity, "
                  f"{len(report['violations'])} other DRC findings", flush=True)
    if doc_updates:
        (out / LAYOUT_DOC).parent.mkdir()
        shutil.copyfile(ROOT / LAYOUT_DOC, out / LAYOUT_DOC)
        for name, pcb, report in doc_updates:
            update_doc(out / LAYOUT_DOC, name, pcb, report)
        files.append(LAYOUT_DOC)
    return files


def nets_in(violation):
    return {match.group(1) for item in violation["items"] if (match := re.search(r"\[([^\]]+)\]", item["description"]))}


def fast_line_table(board, disconnected):
    ground = [t.GetPosition() for t in board.GetTracks() if t.Type() == pcbnew.PCB_VIA_T and t.GetNetname() == "GND"]
    ground += [p.GetPosition() for fp in board.GetFootprints() for p in fp.Pads()
               if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH and p.GetNetname() == "GND"]

    lengths = defaultdict(lambda: [0, 0, 0])
    vias = defaultdict(list)
    for track in board.GetTracks():
        net = track.GetNetname()
        if track.Type() == pcbnew.PCB_VIA_T:
            vias[net].append(track.GetPosition())
        else:
            layer = {pcbnew.F_Cu: 0, pcbnew.B_Cu: 1}.get(track.GetLayer(), 2)
            lengths[net][layer] += track.GetLength()

    def cells(net):
        top, bottom, inner = (MM(length) for length in lengths[net])
        gaps = [min(MM((g - v).EuclideanNorm()) for g in ground) for v in vias[net]]
        status = "Incomplete" if net in disconnected or not any(lengths[net]) else "Connected"
        return f"{status} | {top:.2f} / {bottom:.2f} / {inner:.2f} mm | {len(gaps)} | {f'{max(gaps):.1f} mm' if gaps else '—'}"

    nets = sorted(net.GetNetname() for net in board.GetNetsByName().values())
    rows = ["| Line | Between | In the rule check | Top / bottom / inner copper | Layer changes | Farthest from a ground via |",
            "|---|---|---|---:|---:|---:|"]
    for net in sorted(nets, key=lambda n: (n.removeprefix("C_"), n.startswith("C_"))):
        if net in CONTROLLER_LINES:
            span = "slot J2 to series resistor"
        elif net.startswith("C_") and net[2:] in CONTROLLER_LINES:
            span = "series resistor to controller U1"
        elif net not in FAST or net.startswith("T_"):
            continue
        elif net.startswith("UO"):
            span = "slot J2 to controller resistor" + (" and buffer U20" if net in ("UO0", "UO1", "UO2") else "")
        else:
            span = "slot J2 to buffers U10, U15 and U26, U27"
        rows.append(f"| `{net}` | {span} | {cells(net)} |")
    rows += ["", "K1 splits the target paths at `T_SCL` and `T_SDA`. K2 splits the emulator paths at `UIO2` and `UIO3`. The table includes the branch lengths on either side of each contact.",
             "", "| Line | In the rule check | Top / bottom / inner copper | Layer changes | Farthest from a ground via |",
             "|---|---|---:|---:|---:|"]
    for net in nets:
        if (net.startswith("T_") and net != "T_VT") or re.fullmatch(r"(A|B|P|PCA)_(SCL|SDA)|(TX|RX|TW)_UIO[23]", net):
            rows.append(f"| `{net}` | {cells(net)} |")
    return rows


def update_doc(doc, name, pcb, report):
    """Refresh the marked sections using the board and its own DRC results."""
    text = doc.read_text(encoding="utf-8")
    disconnected = Counter(net for violation in report["unconnected_items"] for net in sorted(nets_in(violation)))
    if name == "main-board":
        rows = fast_line_table(pcbnew.LoadBoard(pcb), disconnected)
        section = "fast"
    else:
        rows = ["The adapter routes the same lines from the Icepi Zero socket to the edge contacts, with 1 kΩ in each",
                "`UI` line and in `UO3`. The 2-layer board has ground pours on both sides. The through-hole ground contacts and the",
                "ground vias join the two pours."]
        thermal = any(v["type"] == "starved_thermal" and "GND" in nets_in(v) for v in report["violations"])
        if "GND" in disconnected or thermal:
            rows += ["", "The DRC reports incomplete ground connections or thermal reliefs. See the adapter checks below",
                     "for the affected contacts."]
        section = "adapter-returns"
    text = replace_section(text, section, rows)

    findings = [v for key in DIAGNOSTICS for v in report[key]]
    counts = Counter((v["severity"], v["type"]) for v in findings)
    rows = [f"### {name}", "", f"Written with KiCad {report['kicad_version']}.", "", "| Result | Count |", "|---|---:|"]
    rows += [f"| {sev} {typ} | {n} |" for (sev, typ), n in sorted(counts.items())]
    if not counts:
        rows += ["| Errors and warnings | 0 |"]
    rows += ["", "Checks switched off, and why:", ""]
    rows += [f"- `{c['key']}` — {IGNORED_REASONS[c['key']]}." for c in report["ignored_checks"]]
    rows += [""]
    if disconnected:
        by_net = sorted(disconnected.items(), key=lambda entry: (-entry[1], entry[0]))
        rows += ["Unconnected items by net — " + ", ".join(f"`{n}` ({k})" for n, k in by_net) + ".", ""]
    if any(v["type"] == "lib_footprint_issues" for v in findings):
        rows += ["The footprint library warnings are listed in the DRC JSON report.", ""]
    other = [v for v in findings if v["type"] not in ("lib_footprint_issues", "unconnected_items")]
    if other:
        rows += ["Other findings", ""]
        for v in other:
            items = ", ".join(f"{i['description']} at ({i['pos']['x']}, {i['pos']['y']})" for i in v["items"])
            reason = ACCEPTED.get((name, v["type"]))
            rows.append(f"- {v['severity']} {v['type']} — {v['description']} ({items})" + (f". Accepted: {reason}." if reason else ""))
    doc.write_text(replace_section(text, f"drc:{name}", rows), encoding="utf-8")


def replace_section(text, section, lines):
    start, end = f"<!-- {section}:begin -->", f"<!-- {section}:end -->"
    pattern = re.escape(start) + r"\n.*?" + re.escape(end)
    replacement = "\n".join([start, *lines, end])
    text, count = re.subn(pattern, lambda _: replacement, text, flags=re.S)
    if count != 1:
        raise ValueError(f"Expected one layout section named {section}, found {count}")
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--only", choices=BOARDS)
    parser.add_argument("--no-route", action="store_true")
    parser.add_argument("--no-drc", action="store_true")
    args = parser.parse_args()
    names = [args.only] if args.only else BOARDS
    if args.check and (mismatches := version_mismatches(names, kicad_version())):
        print("Cannot check: " + "; ".join(mismatches) + ". Check with that version, or regenerate with this one and commit.")
        return 2
    with tempfile.TemporaryDirectory() as scratch:
        out = Path(scratch)
        files = write(out, names, drc=not args.no_drc, route_it=not args.no_route)
        if args.check:
            stale = [str(f) for f in files if not board_matches(out / f, ROOT / f)]
            print("Out of date: " + ", ".join(stale) if stale else "All board files are up to date.")
            return int(bool(stale))
        for f in files:
            shutil.copyfile(out / f, ROOT / f)
        print("Wrote " + ", ".join(map(str, files)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
