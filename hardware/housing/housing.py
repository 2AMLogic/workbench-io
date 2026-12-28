#!/usr/bin/env python3
"""Generate the housing of the main board and check it against the board's 3D model.

  python3 housing.py [--check]   checks the fit and, without --check, writes the housing files and pictures

Needs CadQuery 2.6.1, KiCad 10's kicad-cli and its 3D model library. Millimetres. Board coordinates are KiCad's:
x to the right, y down from the top left corner, so CAD y = -board y. z = 0 is the top of the board.
"""
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import cadquery as cq

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BOARD = ROOT / "hardware/main-board/main-board.kicad_pcb"

W, H, PCB = 120.0, 80.0, 1.6
GAP, WALL, FLOOR, TOP = 0.5, 2.4, 2.0, 2.0
UNDER = 5.0                       # space under the board, for the through-hole pins
OVER = 16.5                       # space above it. See STACK
# The daughterboard on pins: socket, header strip, board, tallest part. The socket and strip are typical 0.1 inch parts.
STACK = {"socket": 8.5, "strip": 2.5, "board": 1.6, "parts": 3.0}
CLEAR = 0.4                       # least gap between the housing and anything on the board
SLOT = (2.6, 11.6, 31.5, 68.5)    # opening over the emulator daughterboard: x0, y0, x1, y1
CABLES = (107.9, 7.8, W + 9, 72.9)  # open to the top and the right, over J3 and J4
BOTTOM, CEILING = -PCB - UNDER, OVER


def footprints(text):
    return re.findall(r"\n\t\(footprint .*?\n\t\)", text, re.S)


def positions():
    """Reference -> board position, read from the KiCad board so that the housing follows the layout."""
    text = BOARD.read_text(encoding="utf-8")
    edge = [tuple(map(float, m)) for m in re.findall(r"\((?:start|end|mid) ([\d.]+) ([\d.]+)\)", "".join(
        c for c in re.findall(r"\n\t\(gr_(?:line|arc).*?\n\t\)", text, re.S) if '"Edge.Cuts"' in c))]
    x0, y0 = min(x for x, _ in edge), min(y for _, y in edge)
    if (round(max(x for x, _ in edge) - x0, 3), round(max(y for _, y in edge) - y0, 3)) != (W, H):
        raise SystemExit("the board outline is not 120 x 80")
    out = {}
    for block in footprints(text):
        at = re.search(r"\n\t\t\(at ([\d.-]+) ([\d.-]+)", block)
        out[re.search(r'"Reference" "([^"]+)"', block)[1]] = (float(at[1]) - x0, float(at[2]) - y0)
    return out


def box(x0, y0, x1, y1, z0, z1):
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, -y1, z0))


def rod(at, d, z0, z1):
    return cq.Workplane("XY").circle(d / 2).extrude(z1 - z0).translate((at[0], -at[1], z0))


def shell(grow, z0, z1, r):
    return box(-grow, -grow, W + grow, H + grow, z0, z1).edges("|Z").fillet(r)


def usb(at):
    """13.4 x 7.4 opening for the plug overmold. See docs/housing.md for dimensions and sources."""
    return box(at[0] - 6.7, -9, at[0] + 6.7, 0.2, 1.63 - 3.7, 1.63 + 3.7)


def label(text, x, y, size=3.2, turn=0):
    return (cq.Workplane("XY").text(text, size, -0.5, combine=False, halign="center", valign="center", kind="bold")
            .rotate((0, 0, 0), (0, 0, 1), turn).translate((x, -y, CEILING + TOP)))


def light_well(at, wall):
    """The two lights sit deep under the lid, so a flared well lets them be seen from the side as well as from above."""
    x, y = (at["D1"][0] + at["D2"][0]) / 2, at["D1"][1]
    low, high = (2.2, CEILING + TOP - 0.01) if wall else (2.0, CEILING + TOP + 0.02)
    size = lambda z, a, b: a + (b - a) * (z - 2.2) / (CEILING + TOP - 2.2) + 2 * wall
    return (cq.Workplane("XY", origin=(x, -y, low)).rect(size(low, 4.6, 11), size(low, 3.2, 10))
            .workplane(offset=high - low).rect(size(high, 4.6, 11), size(high, 3.2, 10)).loft(combine=True))


def base(at):
    out = GAP + WALL
    part = shell(out, BOTTOM - FLOOR, 0, 5.0).cut(shell(GAP, BOTTOM, 1, 3.0))
    part = part.faces("<Z").edges().chamfer(0.8)
    part = part.cut(shell(out + 1, -2.0, 1, 5.0).cut(shell(GAP + WALL / 2, -2.0, 1, 4.0)))      # step that locates the lid
    for n in range(1, 5):
        hole = at[f"H{n}"]
        part = part.union(rod(hole, 7.0, BOTTOM - 0.5, -PCB))
        part = part.cut(rod(hole, 3.4, BOTTOM - FLOOR - 1, 1)).cut(rod(hole, 6.2, BOTTOM - FLOOR - 1, BOTTOM - FLOOR + 3.2))
        foot = (hole[0] + (12 if hole[0] < W / 2 else -12), hole[1])
        part = part.cut(rod(foot, 8.4, BOTTOM - FLOOR - 1, BOTTOM - FLOOR + 0.6))              # stick-on feet, 8 mm
    for k in range(6):
        part = part.cut(box(45 + 6 * k, 26, 47 + 6 * k, 54, BOTTOM - FLOOR - 1, BOTTOM + 1))
    return part.cut(usb(at["J1"]))


def lid(at, labels=True):
    out = GAP + WALL
    part = shell(out, 0, CEILING + TOP, 5.0).cut(shell(GAP, -1, CEILING, 3.0))
    part = part.faces(">Z").edges().chamfer(0.8)
    part = part.union(shell(out, -1.9, 0.01, 5.0).cut(shell(GAP + WALL / 2 + 0.15, -3, 1, 4.0)))   # overlaps the base's step
    x0, y0, x1, y1 = CABLES
    part = part.union(box(x0 - 1.6, y0 - 1.6, x0, y1 + 1.6, 2.4, CEILING + 0.5))                # closes the cable opening
    for y in (y0 - 1.6, y1):
        part = part.union(box(x0 - 1.6, y, W + GAP + 0.5, y + 1.6, 2.4, CEILING + 0.5))
    part = part.cut(box(x0, y0, x1, y1, 0.6, CEILING + TOP + 1))
    x0, y0, x1, y1 = SLOT
    part = part.cut(box(x0, y0, x1, y1, CEILING - 1, CEILING + TOP + 1))
    part = part.cut(box(x0 - 1.5, y0 - 1.5, x1 + 1.5, y1 + 1.5, CEILING + 1.0, CEILING + TOP + 1))  # ledge for the cover
    part = part.cut(box(x1 + 1, 36, x1 + 4, 44, CEILING + 1.0, CEILING + TOP + 1))                  # fingernail notch
    for n in range(1, 5):                                       # posts that hold the board down, with M3 threaded inserts
        part = part.union(rod(at[f"H{n}"], 7.0, 0, CEILING + 0.5)).cut(rod(at[f"H{n}"], 4.0, -1, 8.0))
    for name in ("SW1", "SW2"):
        part = part.cut(rod(at[name], 2.6, CEILING - 1, CEILING + TOP + 1))
    part = part.union(light_well(at, 1.2)).cut(light_well(at, 0))
    for name in ("J5", "J6"):                                   # three-pin headers, pin 1 at the top
        x, y = at[name]
        part = part.cut(box(x - 2.2, y - 2.2, x + 2.2, y + 7.3, CEILING - 1, CEILING + TOP + 1))
    for k in range(7):                                          # air, over the controller and the 3.3 V regulator
        part = part.cut(box(38.5 + 4 * k, 21, 40.1 + 4 * k, 33, CEILING - 1, CEILING + TOP + 1))
    for text, x, y, size, turn in () if not labels else (
            ("workbench-io", 72, 72, 6.0, 0), ("TARGET", 103.5, 36, 3.6, 90), ("TRIGGER + ANALOG", 103.5, 61, 2.6, 90),
            ("BOOT", at["SW1"][0], at["SW1"][1] + 4, 2.6, 0), ("RESET", at["SW2"][0] + 8, at["SW2"][1], 2.6, 0),
            ("STATUS", at["D1"][0] - 7, at["D1"][1] + 8, 2.6, 0), ("OUTPUTS ON", at["D2"][0] + 7, at["D2"][1] + 8, 2.6, 0),
            ("RUN", at["J6"][0] - 6.5, at["J6"][1] + 2.5, 2.4, 0), ("DEBUG", at["J5"][0], at["J5"][1] - 4, 2.4, 0)):
        part = part.cut(label(text, x, y, size, turn))
    return part.cut(usb(at["J1"]))


def cover():
    x0, y0, x1, y1 = SLOT
    c = 0.25
    part = box(x0 - 1.5 + c, y0 - 1.5 + c, x1 + 1.5 - c, y1 + 1.5 - c, CEILING + 1.0, CEILING + TOP)
    ring = box(x0 + c, y0 + c, x1 - c, y1 - c, CEILING - 0.6, CEILING + 1.0)
    part = part.union(ring.cut(box(x0 + 1.6, y0 + 1.6, x1 - 1.6, y1 - 1.6, CEILING - 1, CEILING + 1.0)))
    return part.cut(label("EMULATOR", (x0 + x1) / 2, (y0 + y1) / 2, 4.0, 90))


def daughterboard(at):
    """The largest thing meant to sit under the cover."""
    x, y = at["J2"]
    s = STACK
    low = s["socket"] + s["strip"]
    part = box(x - 13, y - 27, x + 13, y + 27, low, low + s["board"])
    part = part.union(box(x - 10.5, y - 25, x + 10.5, y + 25, low + s["board"], sum(s.values())))
    for side in (-11.43, 11.43):
        part = part.union(box(x + side - 1.27, y - 25.4, x + side + 1.27, y + 25.4, 0, low))
    return part


def cables(at):
    """Ribbon plugs in J3 and J4: the header's outline, 16 above the board."""
    parts = None
    for name, length in (("J3", 41.7), ("J4", 21.4)):
        x, y = at[name]
        p = box(x - 4.7, y - 5.6, x + 6.2, y - 5.6 + length, 0, 16)
        parts = p if parts is None else parts.union(p)
    return parts


def board_model():
    expected = sum("\n\t\t(model " in block for block in footprints(BOARD.read_text(encoding="utf-8")))
    if not expected:
        raise SystemExit("The board has no footprint 3D models to check.")
    with tempfile.TemporaryDirectory() as directory:
        step = Path(directory) / "board.step"
        try:
            result = subprocess.run(
                ["kicad-cli", "pcb", "export", "step", "--subst-models", "-o", str(step), str(BOARD)],
                capture_output=True, text=True, errors="replace", env={**os.environ, "LC_ALL": "C"},
            )
        except FileNotFoundError:
            raise SystemExit("Install KiCad 10's kicad-cli to check the housing.") from None
        diagnostics = "\n".join(output.strip() for output in (result.stdout, result.stderr) if output.strip())
        if result.returncode:
            raise SystemExit(f"KiCad STEP export failed (exit {result.returncode}).\n{diagnostics}")
        # KiCad can exit successfully with missing models. A multi-solid package
        # can make the total solid count look complete even with a footprint missing.
        if "Could not add 3D model" in diagnostics:
            raise SystemExit(
                "KiCad STEP export omitted footprint models. Install kicad-packages3d and check "
                f"KICAD10_3DMODEL_DIR and the board's model paths.\n{diagnostics}"
            )
        try:
            board = cq.importers.importStep(str(step))
        except ValueError as error:
            raise SystemExit(f"Could not import the board STEP: {error}\n{diagnostics}") from None

    # The export contains the bare PCB plus at least one solid per modeled footprint.
    count = board.solids().size() - 1
    if count < expected:
        raise SystemExit(
            f"KiCad STEP contains {max(0, count)} component solids for {expected} modeled footprints. "
            f"Check the board's 3D models and KICAD10_3DMODEL_DIR.\n{diagnostics}"
        )
    pcb, _ = split_board(board)
    bounds = pcb.BoundingBox()
    if abs(bounds.xlen - W) > 0.1 or abs(bounds.ylen - H) > 0.1:
        raise SystemExit(f"Could not find the bare board in the 3D model.\n{diagnostics}")
    return board.translate((-bounds.xmin, -bounds.ymax, -bounds.zmax))


def split_board(board):
    solids = board.solids().vals()
    pcb = max(solids, key=lambda s: s.BoundingBox().xlen * s.BoundingBox().ylen)
    return pcb, [s for s in solids if s is not pcb]


def nearest(part, solids):
    """Smallest solid-to-solid distance, pruning face comparisons by bounding box."""
    if not solids:
        raise ValueError("Clearance requires at least one solid to compare.")

    def gap(a, b):
        dx = max(a.xmin - b.xmax, b.xmin - a.xmax, 0)
        dy = max(a.ymin - b.ymax, b.ymin - a.ymax, 0)
        dz = max(a.zmin - b.zmax, b.zmin - a.zmax, 0)
        return (dx * dx + dy * dy + dz * dz) ** 0.5

    bounds = part.BoundingBox()
    faces = [(face, face.BoundingBox()) for face in part.Faces()]
    candidates = [(solid, solid.BoundingBox()) for solid in solids]
    best = float("inf")
    for solid, other in sorted(candidates, key=lambda candidate: gap(bounds, candidate[1])):
        if gap(bounds, other) >= best:
            break
        # Face distances alone miss a solid entirely enclosed by another solid.
        if bounds.isInside(other) and part.isInside(solid.Vertices()[0].Center()):
            return 0.0
        if other.isInside(bounds) and solid.isInside(part.Vertices()[0].Center()):
            return 0.0
        for face, face_bounds in faces:
            if gap(face_bounds, other) < best:
                best = min(best, face.distance(solid))
    return best


def distance(a, b):
    return min(nearest(x, b.solids().vals()) for x in a.solids().vals())


def overlap(a, b):
    return sum(s.Volume() for s in a.intersect(b).solids().vals())


def check(at, parts, board):
    """Report the result of each fit check."""
    lines = []

    def need(ok, text):
        lines.append(("ok    " if ok else "FAIL  ") + text)
    pcb, fitted = split_board(board)
    for name in ("base", "lid", "cover"):
        part = parts[name]
        need(part.solids().size() == 1 and part.val().isValid(), f"{name}: one valid solid")
        near = min(nearest(solid, fitted) for solid in part.solids().vals())
        need(near >= CLEAR, f"{name}: nearest part on the board is {near:.2f} mm away, at least {CLEAR} wanted")
    need(overlap(parts["base"], cq.Workplane(pcb)) + overlap(parts["lid"], cq.Workplane(pcb)) < 0.01, "the bare board fits between base and lid")
    for a, b in (("base", "lid"), ("lid", "cover")):
        need(overlap(parts[a], parts[b]) < 0.01, f"{a} and {b} do not overlap")
    for name, thing in (("daughterboard on pins", daughterboard(at)), ("ribbon plugs", cables(at))):
        near = min(distance(parts[p], thing) for p in ("base", "lid", "cover"))
        need(near >= CLEAR, f"{name}: {near:.2f} mm to the housing")
    holes = [s for s in ("H1", "H2", "H3", "H4") if not distance(cq.Workplane(pcb), rod(at[s], 3.0, -PCB, 0)) > 0.02]
    need(not holes, "3 mm screws pass the board's four holes")
    return lines


def render(parts, board, at, path, exploded):
    import vtk
    ren = vtk.vtkRenderer()
    ren.SetBackground(0.96, 0.96, 0.97)
    lift = {"base": -28, "board": 0, "daughterboard": 22, "lid": 52, "cover": 74} if exploded else {}
    colour = {"base": (0.20, 0.22, 0.26), "lid": (0.86, 0.87, 0.88), "cover": (0.93, 0.45, 0.13), "board": (0.10, 0.36, 0.22), "daughterboard": (0.15, 0.30, 0.55)}
    show = dict(parts, board=board)
    if exploded:
        show["daughterboard"] = daughterboard(at)
    for name, part in show.items():
        for solid in part.solids().vals():
            poly = solid.toVtkPolyData(0.01, 0.2, True)
            m = vtk.vtkPolyDataMapper()
            m.SetInputData(poly)
            m.ScalarVisibilityOff()
            a = vtk.vtkActor()
            a.SetMapper(m)
            big = solid.BoundingBox().xlen > 100
            a.GetProperty().SetColor(*(colour[name] if name != "board" or big else (0.25, 0.25, 0.27)))
            a.GetProperty().SetAmbient(0.25)
            a.GetProperty().SetDiffuse(0.75)
            a.SetPosition(0, 0, lift.get(name, 0))
            ren.AddActor(a)
    for x, y, z, k in ((1, -1.4, 2, 0.75), (-1.5, -0.6, 1, 0.35)):
        light = vtk.vtkLight()
        light.SetPosition(x, y, z)
        light.SetFocalPoint(0, 0, 0)
        light.SetIntensity(k)
        light.SetLightTypeToSceneLight()
        light.SetPositional(False)
        ren.AddLight(light)
    win = vtk.vtkRenderWindow()
    win.SetOffScreenRendering(1)
    win.SetMultiSamples(8)
    win.SetSize(1400, 1500 if exploded else 950)
    win.AddRenderer(ren)
    cam = ren.GetActiveCamera()
    cam.SetFocalPoint(W / 2, -H / 2, 20 if exploded else 4)
    cam.SetPosition(W / 2 + 120, -H / 2 - 230, 190 if exploded else 210)
    cam.SetViewUp(0, 0, 1)
    cam.SetViewAngle(24)
    ren.ResetCamera()
    cam.Zoom(1.12 if exploded else 1.25)
    ren.ResetCameraClippingRange()
    win.Render()
    grab = vtk.vtkWindowToImageFilter()
    grab.SetInput(win)
    grab.ReadFrontBufferOff()
    png = vtk.vtkPNGWriter()
    png.SetFileName(str(path))
    png.SetInputConnection(grab.GetOutputPort())
    png.Write()


def main():
    board = board_model()
    at = positions()
    parts = {"base": base(at), "lid": lid(at), "cover": cover()}
    lines = check(at, parts, board)
    b = [p.val().BoundingBox() for p in parts.values()]
    size = [max(getattr(x, k + "max") for x in b) - min(getattr(x, k + "min") for x in b) for k in "xyz"]
    print("\n".join(lines))
    print("Outside: " + " x ".join(f"{v:.1f}" for v in size) + " mm")
    for name, part in parts.items():
        print(f"{name}: {part.val().Volume() / 1000:.1f} cm3")
    if "--check" not in sys.argv:
        for name, part in parts.items():
            plain = lid(at, labels=False) if name == "lid" else part       # without the lettering, which makes it 20 times bigger
            cq.exporters.export(plain, str(HERE / f"{name}.step"))
            turned = part.rotate((0, 0, 0), (1, 0, 0), 180) if name != "base" else part          # flat side down, ready to print
            turned = turned.translate((0, 0, -turned.val().BoundingBox().zmin))
            cq.exporters.export(turned, str(HERE / f"{name}.stl"), tolerance=0.02, angularTolerance=0.15)
        render(parts, board, at, ROOT / "docs/images/housing.png", False)
        render(parts, board, at, ROOT / "docs/images/housing-exploded.png", True)
    return any(x.startswith("FAIL") for x in lines)


if __name__ == "__main__":
    sys.exit(main())
