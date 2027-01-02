#!/usr/bin/env python3
"""Generate the case of the next board and check it against the board's 3D model. Design only, nothing has been printed.

  python3 next_housing.py [--check]   checks the fit and, without --check, writes the case files and pictures

Needs CadQuery 2.6.1, KiCad 10's kicad-cli and its 3D model library. Coordinates as in housing.py, whose helpers it uses.
"""
import os, re, subprocess, sys, tempfile
from pathlib import Path

import cadquery as cq
import housing as h

W, H, BOARD = 200.0, 124.0, h.ROOT / "hardware/next-board/next-board.kicad_pcb"
h.W, h.H, h.BOARD = W, H, BOARD
h.SLOT = SLOT = (3.1, 37.6, 32.0, 93.2)
BENCH = (3.0, 8.5, 53.5, 33.5)           # open over the lights and the computer-side test headers
FRONT = (66.9, 106.0, 188.0)            # open to the top and the front, for plugs and adapters: x0, y0, x1
box, rod, shell, CEILING, TOP, BOTTOM, FLOOR, GAP, WALL = h.box, h.rod, h.shell, h.CEILING, h.TOP, h.BOTTOM, h.FLOOR, h.GAP, h.WALL
OUT = h.HERE / "next"


def read():
    """{value: (ref, x, y)} of the connectors, lights and buttons, and {ref: (x, y)}."""
    text = BOARD.read_text(encoding="utf-8")
    at, values = h.positions(), {}
    for block in h.footprints(text):
        ref = re.search(r'"Reference" "([^"]+)"', block)[1]
        values[re.search(r'"Value" "([^"]+)"', block)[1]] = (ref, *at[ref])
    return values, at


def openings(v):
    """Everything cut through the walls and the lid, as one list of (name, shape)."""
    _, x, y = v["Computer"]
    cuts = [("computer USB-C", box(-9, y - 6.7, 0.2, y + 6.7, 1.63 - 3.7, 1.63 + 3.7)), ("power USB-C", h.usb(v["Power"][1:])),
            ("RJ45", box(v["10BASE-T TX"][1] - 4.44 - 8.6, -9, v["10BASE-T TX"][1] - 4.44 + 8.6, 0.2, -0.2, 14.2)),
            ("front", box(FRONT[0], FRONT[1], FRONT[2], H + 9, 0.6, CEILING + TOP + 1))]
    x, y = v["Controller debug"][1:]
    cuts.append(("controller debug", box(x - 2.2, y - 2.2, x + 7.3, y + 2.2, CEILING - 1, CEILING + TOP + 1)))
    x, y = v["I/O controller debug"][1:]
    cuts.append(("I/O debug", box(x - 2.2, y - 2.2, x + 9.9, y + 2.2, CEILING - 1, CEILING + TOP + 1)))
    x, y = v["Lights debug"][1:]
    cuts.append(("lights debug", box(x - 2.2, y - 2.2, x + 9.9, y + 2.2, CEILING - 1, CEILING + TOP + 1)))
    cuts.append(("lights and test headers", box(*BENCH, CEILING - 1, CEILING + TOP + 1)))
    for n in ("STATE test", "RAILS test"):                      # pin 1 is at the left front of each
        x, y = v[n][1:]
        cuts.append((n, box(x - 3.5, y - 4.8, x + 20.0, y + 5.4, CEILING - 1, CEILING + TOP + 1)))
    cuts += [(n, rod(v[n][1:], 2.6, CEILING - 1, CEILING + TOP + 1)) for n in ("BOOT", "RESET")]
    cuts += [(n, rod(v[n][1:], 2.8, CEILING - 1, CEILING + TOP + 1)) for n in ("5V light", "3V3 light", "RUN light", "ARMED light", "HOLD", "HIGH POWER", "OUTPUTS ON", "FAULT")]
    return cuts


def base(v, at):
    out = GAP + WALL
    part = shell(out, BOTTOM - FLOOR, 0, 5.0).cut(shell(GAP, BOTTOM, 1, 3.0))
    part = part.faces("<Z").edges().chamfer(0.8)
    part = part.cut(shell(out + 1, -2.0, 1, 5.0).cut(shell(GAP + WALL / 2, -2.0, 1, 4.0)))
    for n in range(1, 6):
        hole = at[f"H{n}"]
        part = part.union(rod(hole, 6.4, BOTTOM - 0.5, -h.PCB))
        part = part.cut(rod(hole, 3.4, BOTTOM - FLOOR - 1, 1)).cut(rod(hole, 6.2, BOTTOM - FLOOR - 1, BOTTOM - FLOOR + 3.2))
    for x, y in ((18, 12), (182, 12), (18, H - 12), (182, H - 12)):
        part = part.cut(rod((x, y), 8.4, BOTTOM - FLOOR - 1, BOTTOM - FLOOR + 0.6))
    for x0 in (40, 140):
        for k in range(8):
            part = part.cut(box(x0 + 5 * k, 42, x0 + 2 + 5 * k, 78, BOTTOM - FLOOR - 1, BOTTOM + 1))
    for name, cut in openings(v)[:3]:
        part = part.cut(cut)
    return part


def lid(v, at, labels=True):
    out = GAP + WALL
    part = shell(out, 0, CEILING + TOP, 5.0).cut(shell(GAP, -1, CEILING, 3.0))
    part = part.faces(">Z").edges().chamfer(0.8)
    part = part.union(shell(out, -1.9, 0.01, 5.0).cut(shell(GAP + WALL / 2 + 0.15, -3, 1, 4.0)))
    x0, y0, x1, y1 = SLOT
    part = part.cut(box(x0, y0, x1, y1, CEILING - 1, CEILING + TOP + 1))
    part = part.cut(box(x0 - 1.5, y0 - 1.5, x1 + 1.5, y1 + 1.5, CEILING + 1.0, CEILING + TOP + 1))
    part = part.cut(box(x1 + 1, 62, x1 + 4, 70, CEILING + 1.0, CEILING + TOP + 1))
    for n in range(1, 5):                                       # H5, beside the headers, only rests on the base
        part = part.union(rod(at[f"H{n}"], 6.4, 0, CEILING + 0.5)).cut(rod(at[f"H{n}"], 4.0, -1, 8.0))
    for x0, n in ((72, 7), (145, 11)):                          # air, over the routing logic and the supplies
        for k in range(n):
            part = part.cut(box(x0 + 4 * k, 48, x0 + 1.6 + 4 * k, 70, CEILING - 1, CEILING + TOP + 1))
    words = (("workbench-io", 105, 86, 7.0, 0), ("FAST PINS 1.2 to 5 V", 106, 101, 3.4, 0), ("WIDE PINS -12 to +24 V", 168, 101, 3.0, 0), ("COMPUTER", 16, 112, 3.0, 0),
             ("POWER", v["Power"][1], 10, 3.0, 0), ("10BASE-T TX", v["10BASE-T TX"][1] - 4.4, 10, 2.8, 0), 
             ("PD  ON  FAULT", v["OUTPUTS ON"][1] - 2, 5.6, 1.6, 0), ("5V  3V3  RUN  ARM  HOLD", v["RUN light"][1] + 0.3, 5.6, 1.6, 0),
             ("STATE", v["STATE test"][1] + 9, 13.5, 2.4, 0), ("RAILS", v["RAILS test"][1] + 9, 13.5, 2.4, 0), ("BOOT RESET", 11, 99.8, 2.0, 0))
    for text, x, y, size, turn in words if labels else ():
        part = part.cut(h.label(text, x, y, size, turn))
    for _, cut in openings(v):
        part = part.cut(cut)
    return part


def board_model():
    """The board in 3D. Stops if KiCad leaves a part out."""
    with tempfile.TemporaryDirectory() as t:
        step = Path(t) / "b.step"
        r = subprocess.run(["kicad-cli", "pcb", "export", "step", "--subst-models", "-o", str(step), str(BOARD)], capture_output=True, text=True, errors="replace", env={**os.environ, "LC_ALL": "C"})
        absent = re.findall(r"Could not add 3D model[^\n]*", r.stdout + r.stderr)
        if r.returncode or absent:
            raise SystemExit("\n".join(absent) or r.stdout + r.stderr)
        board = cq.importers.importStep(str(step))
    b = h.split_board(board)[0].BoundingBox()
    return board.translate((-b.xmin, -b.ymax, -b.zmax))


def adapters(v):
    """The breakout and the RS-232 adapter on their headers, and ribbon plugs. Adapter boards 11 mm above the board."""
    out = {}
    for name, header, w, dep, x, y in (("breakout", "FAST PINS 1.2-5 V", 75.5, 44, 7.5, 8), ("RS-232 adapter", "WIDE PINS -12 to +24 V", 42, 42, 9.5, 8)):
        _, px, py = v[header]
        wide = w < 50
        px -= 22.86 if wide else 0                              # the socket's contact 1 is at its right end
        plug = box(px - 5.1, py - 5.8, px + 22.86 + 5.1, py + 3.2, 2, 11) if wide else box(px - 2, py - 4, px + 2.54 * 24 + 2, py + 1.5, 2, 11)
        out[name] = box(px - x, py - y, px - x + w, py - y + dep, 11, 12.6).union(plug)
    return out


def check(v, at, parts, board):
    lines = []
    need = lambda ok, text: lines.append(("ok    " if ok else "FAIL  ") + text)
    pcb, fitted = h.split_board(board)
    for name, part in parts.items():
        need(part.solids().size() == 1 and part.val().isValid(), f"{name}: one valid solid")
        near = min(h.nearest(s, fitted) for s in part.solids().vals())
        need(near >= h.CLEAR, f"{name}: nearest part on the board is {near:.2f} mm away, at least {h.CLEAR} wanted")
    need(h.overlap(parts["base"], cq.Workplane(pcb)) + h.overlap(parts["lid"], cq.Workplane(pcb)) < 0.01, "the bare board fits between base and lid")
    for a, b in (("base", "lid"), ("lid", "cover")):
        need(h.overlap(parts[a], parts[b]) < 0.01, f"{a} and {b} do not overlap")
    things = {"daughterboard on pins": h.daughterboard({"J2": v["Emulator daughterboard"][1:]}), **adapters(v)}
    for name, thing in things.items():
        near = min(h.distance(p, thing) for p in parts.values())
        need(near >= h.CLEAR, f"{name}: {near:.2f} mm to the case")
    _, px, py = v["WIDE PINS -12 to +24 V"]                     # the adapter's shroud goes around the socket, down to 2 mm above the board
    own = lambda s: (c := s.val().BoundingBox() if hasattr(s, "val") else s.BoundingBox()).xmin > px - 25.5 and c.xmax < px + 2.6 and -c.ymax > py - 5.2 and -c.ymin < py + 2.6
    others = [s for s in fitted if not own(s)]
    shroud = things["RS-232 adapter"]
    need(h.nearest(shroud.solids().vals()[0], others) >= 0.2, f"the wide adapter's shroud clears the parts beside the socket by {h.nearest(shroud.solids().vals()[0], others):.2f} mm")
    need(h.distance(things["breakout"], things["RS-232 adapter"]) >= 0.4, "both adapters fit at the same time")
    bad = [f"H{n}" for n in range(1, 6) if h.distance(cq.Workplane(pcb), rod(at[f"H{n}"], 3.0, -h.PCB, 0)) <= 0.02]
    need(not bad, "3 mm screws pass the board's five holes")
    return lines


def main():
    v, at = read()
    board = board_model()
    parts = {"base": base(v, at), "lid": lid(v, at), "cover": h.cover()}
    lines = check(v, at, parts, board)
    b = [p.val().BoundingBox() for p in parts.values()]
    print("\n".join(lines))
    print("Outside: " + " x ".join(f"{max(getattr(x, k + 'max') for x in b) - min(getattr(x, k + 'min') for x in b):.1f}" for k in "xyz") + " mm")
    if "--check" not in sys.argv:
        OUT.mkdir(exist_ok=True)
        for name, part in parts.items():
            plain = lid(v, at, labels=False) if name == "lid" else part
            cq.exporters.export(plain, str(OUT / f"{name}.step"))
            turned = part.rotate((0, 0, 0), (1, 0, 0), 180) if name != "base" else part
            turned = turned.translate((0, 0, -turned.val().BoundingBox().zmin))
            cq.exporters.export(turned, str(OUT / f"{name}.stl"), tolerance=0.02, angularTolerance=0.15)
        where = {"J2": v["Emulator daughterboard"][1:]}
        h.render(parts, board, where, h.ROOT / "docs/images/next-housing.png", False)
        h.render(parts, board, where, h.ROOT / "docs/images/next-housing-exploded.png", True)
    return any(x.startswith("FAIL") for x in lines)


if __name__ == "__main__":
    sys.exit(main())
