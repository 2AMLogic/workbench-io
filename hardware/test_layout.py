"""Regression checks for generated layout and fabrication outputs.

Run with python3 -m unittest discover -s hardware -p test_layout.py.
"""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from subprocess import CalledProcessError
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json
import math
import re
import sys
import unittest

import pcbnew

import export_fab
from export_fab import fabrication_content
from generate_boards import FINE_PITCH, MODELS, ROOT, Board, Rules, board_matches, place_board, version_mismatches
from kicpcb import GLOBAL_MARK, LOCAL_MARK, mark_faults
from route_boards import rules_for_router


class GroundViaTest(unittest.TestCase):
    def make_board(self):
        board = Board("test-board", None, Rules(hole_to_hole=0.45))
        board.outline(12, 12)
        board.net("GND")
        board.stitch_nets = ["CLK"]
        return board

    def ground_vias(self, board):
        return [v.GetPosition() for v in board.pcb.GetTracks() if v.Type() == pcbnew.PCB_VIA_T and v.GetNetname() == "GND"]

    def test_layer_change_gets_a_ground_via_clear_of_other_copper(self):
        board = self.make_board()
        board.via("CLK", 6, 6)
        wall = board.track("OTHER", 6.7, 2, 6.7, 10, 2, 0.15)     # on an inner layer: a via must clear every layer
        self.assertEqual(board.stitch(), 1)
        spot = self.ground_vias(board)[0]
        self.assertLessEqual((spot - pcbnew.VECTOR2I_MM(6, 6)).EuclideanNorm(), pcbnew.FromMM(2.0))
        self.assertGreaterEqual((spot - pcbnew.VECTOR2I_MM(6, 6)).EuclideanNorm(), pcbnew.FromMM(0.75))
        self.assertFalse(wall.GetEffectiveShape(pcbnew.In1_Cu).Collide(spot, pcbnew.FromMM(0.3 + 0.15)))

    def test_existing_ground_via_is_enough(self):
        board = self.make_board()
        board.via("CLK", 6, 6)
        board.via("GND", 7, 6)
        self.assertEqual(board.stitch(), 0)

    def test_no_via_where_none_fits(self):
        board = self.make_board()
        board.via("CLK", 6, 6)
        for k in range(17):
            board.track("OTHER", 2, 2 + k * 0.5, 10, 2 + k * 0.5, 0, 0.15)
        self.assertEqual(board.stitch(), 0)


class ViaInPadTest(unittest.TestCase):
    def test_via_touching_a_solder_pad_is_reported(self):
        board = Board("test-board", None, Rules())
        board.outline(12, 12)
        footprint = pcbnew.FOOTPRINT(board.pcb)
        footprint.SetReference("C1")
        pad = pcbnew.PAD(footprint)
        pad.SetNumber("1")
        pad.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
        pad.SetLayerSet(pcbnew.LSET.AllCuMask(1))
        pad.SetShape(pcbnew.PAD_SHAPE_RECT)
        pad.SetSize(pcbnew.VECTOR2I_MM(0.5, 0.5))
        pad.SetPosition(pcbnew.VECTOR2I_MM(6, 6))
        footprint.Add(pad)
        board.pcb.Add(footprint)
        board.via("GND", 6.6, 6)                              # 0.05 mm clear of the pad
        self.assertEqual(board.vias_in_pads(), [])
        board.via("GND", 5.5, 6)                              # its ring overlaps the pad
        self.assertEqual(board.vias_in_pads(), ["GND via in C1.1"])
        self.assertEqual(board.vias_in_pads(allowed=[("C1", "1")]), [])


# Every board that has to carry fiducials, and its folder
MARKED = {**{name: Path("hardware") / name for name in export_fab.COPPER},
          **{name: Path("hardware/next-board/adapters") / name for name in export_fab.ADAPTERS}}


def filled(corners):
    """A filled polygon from corners in mm."""
    polygon = pcbnew.SHAPE_POLY_SET()
    polygon.NewOutline()
    for corner in corners:
        polygon.Append(pcbnew.VECTOR2I_MM(*corner))
    return polygon


def read_gerber(path):
    """The flashes of a Gerber file as (x, y, aperture shape, size, function), in mm with y down, and everything it draws as KiCad shapes.

    Objects of clear polarity are left out: they remove silkscreen over the solder mask openings."""
    apertures, current, function, flashes, dark = {}, None, "", set(), True
    shapes, corners, at, turn = [], None, None, 0
    at_mm = pcbnew.VECTOR2I_MM
    for line in path.read_text(encoding="utf-8").splitlines():
        if m := re.fullmatch(r"G04 #@! TA\.AperFunction,(.*)\*", line):
            function = m[1]
        elif line.startswith("G04 #@! TD"):
            function = ""
        elif line.startswith("%AD"):
            m = re.fullmatch(r"%ADD(\d+)([CRO]),([\d.X]+)\*%", line)
            if not m:
                raise ValueError(f"{path.name}: unknown aperture {line}")
            sizes = [float(size) for size in m[3].split("X")]
            apertures[m[1]] = (m[2], sizes[0], sizes[-1], function)
        elif m := re.fullmatch(r"D(\d+)\*", line):
            current = m[1]
        elif line in ("%LPD*%", "%LPC*%"):
            dark = line == "%LPD*%"
        elif line in ("G01*", "G02*", "G03*"):
            turn = {"G01*": 0, "G02*": 1, "G03*": -1}[line]           # with y down, clockwise is a growing angle
        elif line == "G36*":
            corners = []
        elif line == "G37*":
            if dark:
                shapes.append(filled(corners))
            corners = None
        elif m := re.fullmatch(r"X(-?\d+)Y(-?\d+)(?:I(-?\d+)J(-?\d+))?D0([123])\*", line):
            start, at = at, (int(m[1]) / 1e6, -int(m[2]) / 1e6)
            if m[5] == "1":
                path_points = [at]
                if turn:
                    centre = start[0] + int(m[3]) / 1e6, start[1] - int(m[4]) / 1e6
                    first, last = (math.atan2(p[1] - centre[1], p[0] - centre[0]) for p in (start, at))
                    sweep = (last - first) * turn % math.tau or math.tau
                    path_points = [(centre[0] + math.dist(start, centre) * math.cos(first + turn * sweep * k / 16),
                                    centre[1] + math.dist(start, centre) * math.sin(first + turn * sweep * k / 16)) for k in range(1, 16)] + [at]
                if corners is not None:
                    corners += path_points
                elif dark:
                    width = pcbnew.FromMM(apertures[current][1])
                    shapes += [pcbnew.SHAPE_SEGMENT(at_mm(*p), at_mm(*q), width) for p, q in zip([start, *path_points], path_points)]
            elif corners is not None:
                corners.append(at)
            elif m[5] == "3" and dark:
                (x, y), (kind, w, h, role) = at, apertures[current]
                flashes.add((x, y, kind, w, role))
                if kind == "R":
                    shapes.append(filled([(x + i * w / 2, y + j * h / 2) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]))
                else:                                                     # a circle is an oval of no length
                    dx, dy = max(w - h, 0) / 2, max(h - w, 0) / 2
                    shapes.append(pcbnew.SHAPE_SEGMENT(at_mm(x - dx, y - dy), at_mm(x + dx, y + dy), pcbnew.FromMM(min(w, h))))
    return flashes, shapes


def drawn_near(shapes, x, y, mm):
    """How many of the shapes of a Gerber file come within mm of a point."""
    return sum(shape.Collide(pcbnew.VECTOR2I_MM(x, y), pcbnew.FromMM(mm)) for shape in shapes)


def add_pad(board, fp, gap, margin, shape=pcbnew.PAD_SHAPE_CIRCLE, turned=0):
    """A 0.5 mm wide pad right of a mark, its copper gap mm from the mark's centre, with a solder paste margin."""
    part = pcbnew.FOOTPRINT(board)
    part.SetReference("X9")
    part.Reference().SetVisible(False)
    part.SetAttributes(pcbnew.FP_BOARD_ONLY | pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
    pad = pcbnew.PAD(part)
    pad.SetNumber("1")
    pad.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
    pad.SetLayerSet(pcbnew.PAD.SMDMask())
    pad.SetShape(shape)
    pad.SetSize(pcbnew.VECTOR2I_MM(0.5, 0.9 if shape == pcbnew.PAD_SHAPE_OVAL else 0.5))
    pad.SetLocalSolderPasteMargin(pcbnew.FromMM(margin))
    part.Add(pad)
    board.Add(part)
    part.SetPosition(fp.GetPosition() + pcbnew.VECTOR2I_MM(gap + 0.25, 0))
    part.SetOrientationDegrees(turned)


def add_fill(board, fp, layer):
    """A filled 1.2 mm square over a mark."""
    zone = pcbnew.ZONE(board)
    zone.SetLayer(layer)
    outline = zone.Outline()
    outline.NewOutline()
    for x, y in ((-0.6, -0.6), (0.6, -0.6), (0.6, 0.6), (-0.6, 0.6)):
        outline.Append(fp.GetPosition() + pcbnew.VECTOR2I_MM(x, y))
    board.Add(zone)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())


class FiducialTest(unittest.TestCase):
    """The committed boards carry their marks, and losing or covering one is noticed."""

    def load(self, name):
        return pcbnew.LoadBoard(str(ROOT / MARKED[name] / f"{name}.kicad_pcb"))

    def faults(self, name, change=lambda board: None):
        board = self.load(name)
        change(board)
        return mark_faults(board, FINE_PITCH.get(name))

    def marks(self, board):
        return sorted(fp.GetReference() for fp in board.GetFootprints() if fp.GetReference().startswith("FID"))

    def test_every_board_has_its_marks(self):
        self.assertEqual(len(MARKED), 10)
        for name in MARKED:
            with self.subTest(name):
                self.assertEqual(self.marks(self.load(name)), [f"FID{n}" for n in range(1, 6 if name == "main-board" else 4)])
                self.assertEqual(self.faults(name), [])
                for fp in self.load(name).GetFootprints():
                    if fp.GetReference().startswith("FID"):
                        want = LOCAL_MARK if fp.GetReference() in ("FID4", "FID5") else GLOBAL_MARK
                        self.assertEqual([pad.GetProperty() for pad in fp.Pads()], [want["role"]], fp.GetReference())

    def test_a_removed_mark_is_reported(self):
        for name in MARKED:
            for ref in self.marks(self.load(name)):
                with self.subTest(name, mark=ref):
                    found = self.faults(name, lambda board: board.Delete(board.FindFootprintByReference(ref)))
                    self.assertEqual(found, ["top: U1 lacks two usable local marks at opposite corners" if ref in ("FID4", "FID5")
                                             else "top: 2 usable global marks, not 3"])

    def test_a_covered_mark_is_reported(self):
        def pad(fp):
            return next(iter(fp.Pads()))

        def clear(fp):
            return 0.6 if fp.GetReference() == "FID4" else 1.1

        def track(board, fp, offset=0.0):
            t = pcbnew.PCB_TRACK(board)
            at = fp.GetPosition() + pcbnew.VECTOR2I_MM(0, offset)
            t.SetStart(at - pcbnew.VECTOR2I_MM(2, 0))
            t.SetEnd(at + pcbnew.VECTOR2I_MM(2, 0))
            t.SetWidth(pcbnew.FromMM(0.15))
            t.SetLayer(pcbnew.F_Cu)
            t.SetNet(board.FindNet("GND"))
            board.Add(t)

        def silkscreen(board, fp):
            t = pcbnew.PCB_TEXT(board)
            t.SetText("X")
            t.SetPosition(fp.GetPosition())
            t.SetLayer(pcbnew.F_SilkS)
            board.Add(t)

        def part(board, fp):
            other = next(f for f in board.GetFootprints() if f.GetReference() == "J1")
            other.SetPosition(other.GetPosition() + fp.GetPosition() - pad(other).GetPosition())

        def fill(board, fp):
            pad(fp).SetLocalClearance(pcbnew.FromMM(0.2))
            pcbnew.ZONE_FILLER(board).Fill(board.Zones())

        def no_opening(board, fp):
            layers = pcbnew.LSET()
            layers.AddLayer(pcbnew.F_Cu)
            pad(fp).SetLayerSet(layers)

        cases = {
            "GND track": track,
            "a GND track beside the mark": lambda board, fp: track(board, fp, 1.1 if fp.GetReference() == "FID1" else 0.6),
            "silkscreen": silkscreen,
            "J1": part,
            "fill within": fill,
            "opening is 0 mm": no_opening,
            "opening is": lambda board, fp: pad(fp).SetLocalSolderMaskMargin(0),
            "solder paste": lambda board, fp: pad(fp).SetLayerSet(pcbnew.PAD.SMDMask()),
            "paste fill": lambda board, fp: add_fill(board, fp, pcbnew.F_Paste),
            "X9.1 pad": lambda board, fp: add_pad(board, fp, clear(fp) - 0.05, 0),
            "X9.1 paste opening": lambda board, fp: add_pad(board, fp, clear(fp) + 0.05, 0.8),
            "a X9.1 paste opening beside the mark": lambda board, fp: add_pad(board, fp, clear(fp) + 0.01, 0.05),
            "silkscreen fill": lambda board, fp: add_fill(board, fp, pcbnew.F_SilkS),
            "not marked as a": lambda board, fp: pad(fp).SetProperty(
                pcbnew.PAD_PROP_FIDUCIAL_GLBL if fp.GetReference() == "FID4" else pcbnew.PAD_PROP_FIDUCIAL_LOCAL),
            "listed as a part": lambda board, fp: fp.SetExcludedFromPosFiles(False),
        }
        for name, ref in (("main-board", "FID1"), ("main-board", "FID4"), ("icepi-adapter", "FID1"), ("arm", "FID1")):
            for what, cover in cases.items():
                if cover is fill and ref == "FID4":               # the ground fill does not reach between the parts there
                    continue
                with self.subTest(name, mark=ref, by=what):
                    found = self.faults(name, lambda board: cover(board, board.FindFootprintByReference(ref)))
                    self.assertTrue(any(f.startswith(f"{ref} (top)") and what.removeprefix("a ").split(" beside")[0] in f for f in found), found)
                    self.assertTrue(any("usable" in f for f in found), found)

    def test_marks_in_a_line_or_an_even_triangle_are_refused(self):
        def faults(*corners):
            board = Board("test-board", None, Rules())
            board.outline(42, 42)
            board.fiducials(corners)
            return mark_faults(board.pcb)

        self.assertEqual(faults((4, 4), (38, 4), (4, 32)), [])
        self.assertEqual(faults((4, 4), (14, 4), (38, 4)), ["top: the global marks are not near three corners", "top: the global marks are nearly in a line"])
        self.assertEqual(faults((4, 4), (38, 4), (4, 38)), ["top: the triangle of global marks is not uneven enough"])

    def test_marks_outside_the_board_or_in_a_slanted_line_are_refused(self):
        def move(**places):
            def change(board):
                for ref, at in places.items():
                    board.FindFootprintByReference(ref).SetPosition(pcbnew.VECTOR2I_MM(*at))
                pcbnew.ZONE_FILLER(board).Fill(board.Zones())
            return change

        self.assertEqual(self.faults("pmod", move(FID3=(-4, 28))), ["FID3 (top): is outside the board", "top: 2 usable global marks, not 3"])
        self.assertEqual(self.faults("qwiic", move(FID1=(1.8, 13.2), FID2=(71.8, 2.7), FID3=(5.8, 12.6))),
                         ["top: the global marks are nearly in a line"])
        self.assertIn("FID2 (top): is outside the board",          # inside the bounding box, beyond the cut corner
                      self.faults("icepi-adapter", move(FID2=(0.1, 0.1))))

    def test_a_board_without_a_closed_outline_is_refused(self):
        def cut(board):
            board.Delete(next(d for d in board.GetDrawings() if d.GetLayer() == pcbnew.Edge_Cuts))

        self.assertEqual(self.faults("arm", cut), ["the board has no closed outline"])

    def test_a_surface_mount_part_underneath_needs_marks_underneath(self):
        def flip(board):
            part = board.FindFootprintByReference("J2")
            part.Flip(part.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)

        self.assertEqual(self.faults("arm", flip), ["bottom: 0 usable global marks, not 3"])

    def test_exported_layers_show_the_marks(self):
        for name, folder in MARKED.items():
            board = self.load(name)
            at = {ref: board.FindFootprintByReference(ref).GetPosition() for ref in self.marks(board)}
            at = {ref: (pcbnew.ToMM(p.x), pcbnew.ToMM(p.y)) for ref, p in at.items()}
            with self.subTest(name), TemporaryDirectory() as tmp:
                out = Path(tmp)
                copper = export_fab.COPPER.get(name, "F.Cu,B.Cu")
                files = [out / f for f in export_fab.write_fab(ROOT, out, folder, name, copper)]
                layer = {f.stem.removeprefix(f"{name}-"): f for f in files}
                sheets = {k: read_gerber(layer[k]) for k in ("F_Cu", "F_Mask", "F_Paste", "F_Silkscreen", "B_Cu", "B_Mask", "B_Paste")}
                for ref, (x, y) in at.items():
                    size, role, clear = (0.5, "Local", 0.6) if ref in ("FID4", "FID5") else (1.0, "Global", 1.1)
                    self.assertIn((x, y, "C", size, f"FiducialPad,{role}"), sheets["F_Cu"][0], ref)
                    self.assertIn((x, y, "C", 2 * size), {flash[:4] for flash in sheets["F_Mask"][0]}, ref)
                    for other in ("F_Paste", "F_Silkscreen", "B_Cu", "B_Mask", "B_Paste"):
                        self.assertNotIn((x, y), {flash[:2] for flash in sheets[other][0]}, f"{ref} {other}")
                    for other, own in (("F_Cu", 1), ("F_Paste", 0), ("F_Silkscreen", 0)):        # the mark itself is copper
                        self.assertEqual(drawn_near(sheets[other][1], x, y, clear - 0.001), own, f"{ref} {other}")
                self.assertNotIn("FID", layer["positions"].read_text(encoding="utf-8"))
                bom = ROOT / folder / "bom.csv"
                if name in export_fab.COPPER:
                    self.assertNotIn("FID", bom.read_text(encoding="utf-8"))

    def exported_paste(self, change):
        """What the exported paste layer of the arm board draws after a change near FID1, and where that mark is."""
        with TemporaryDirectory() as tmp:
            source, out = Path(tmp) / "source", Path(tmp) / "out"
            (source / "arm").mkdir(parents=True)
            board = self.load("arm")
            mark = board.FindFootprintByReference("FID1")
            change(board, mark)
            board.Save(str(source / "arm/arm.kicad_pcb"))
            export_fab.write_fab(source, out, Path("arm"), "arm", "F.Cu,B.Cu")
            at = mark.GetPosition()
            return read_gerber(next((out / "arm/fab").glob("arm-F_Paste.*")))[1], pcbnew.ToMM(at.x), pcbnew.ToMM(at.y)

    def test_a_paste_fill_over_a_mark_shows_in_the_exported_layer(self):
        shapes, x, y = self.exported_paste(lambda board, fp: add_fill(board, fp, pcbnew.F_Paste))
        self.assertEqual(drawn_near(shapes, x, y, 0), 1)

    def test_the_paste_margin_of_a_pad_counts_in_the_check_and_the_exported_layer(self):
        circle, rect, oval, rounded = (getattr(pcbnew, f"PAD_SHAPE_{s}") for s in ("CIRCLE", "RECT", "OVAL", "ROUNDRECT"))
        for shape, turned, gap, margin, near in ((circle, 0, 1.15, 0, 0), (circle, 0, 1.15, 0.8, 1), (circle, 0, 1.11, 0.05, 1),
                                                 (circle, 0, 1.15, 0.04, 0), (rect, 0, 1.15, 0.8, 1), (rect, 0, 1.15, 0.04, 0),
                                                 (rect, 30, 1.25, 0.1, 1), (oval, 0, 1.15, 0.8, 1), (rounded, 0, 1.15, 0.8, 1)):
            def add(board, fp):
                add_pad(board, fp, gap, margin, shape, turned)

            with self.subTest(shape=shape, turned=turned, gap=gap, margin=margin):
                shapes, x, y = self.exported_paste(add)
                self.assertEqual(drawn_near(shapes, x, y, 1.1), near)
                self.assertEqual(drawn_near(shapes, x, y, 0.5), int(margin == 0.8))             # on the mark's own copper
                self.assertEqual(self.faults("arm", lambda board: add(board, board.FindFootprintByReference("FID1"))),
                                 ["FID1 (top): X9.1 paste opening within 1.1 mm", "top: 2 usable global marks, not 3"] if near else [])


class RouterInputTest(unittest.TestCase):
    DSN = ('(boundary\n (path pcb 0  1 -1\n 2 -2)\n )\n(layer In1.GND\n      (type signal)\n(plane GND (polygon F.Cu 0  1 -1\n 2 -2))\n(plane GND (polygon B.Cu 0  1 -1  2 -2))\n(plane GND (polygon In1.GND 0  1 -1  2 -2))\n(plane VT (polygon In2.PWR 0  1 -1  2 -2))\n(plane +3V3 (polygon In2.PWR 0  1 -1\n 2 -2))\n'
           '(via "V")\n(rule (clearance 37.5 (type smd_smd)))\n'
           '    (class kicad_default A XIN XOUT\n XTAL2 RP_DP RP_DM USB_DP USB_DM UIO0 UIO1 UIO2 UIO3 Z\n      (circuit))\n'
           '    (class Power +5V DVDD VBUS VT\n      (circuit\n        (use_via "V")\n      )\n      (rule\n        (width 300)\n      )\n    )\n')

    def test_router_gets_the_rules_kicad_leaves_out(self):
        text = rules_for_router(self.DSN, "main-board")
        self.assertIn("(type power)", text)
        self.assertIn("(clearance 290 (type pin_wire))", text)
        self.assertIn("(clearance 290 (type pin_via))", text)
        self.assertEqual(re.findall(r"plane GND \(polygon (\S+)", text), ["In1.GND"])
        self.assertRegex(text, r"\(class Critical XIN XOUT")
        self.assertRegex(text, r"\(class Fast UIO0 UIO1 UIO2 UIO3\n")
        self.assertRegex(text, r"\(class kicad_default A\s+Z\n")
        for width, net in ((500, "VBUS"), (300, "+5V DVDD VT")):
            self.assertRegex(text, rf"\(class Power{width} {re.escape(net)}\n")
            self.assertIn(f"(width {width})", text)

    def test_missing_rule_is_an_error(self):
        with self.assertRaises(SystemExit):
            rules_for_router("(rule)", "icepi-adapter")


class FabricationTest(unittest.TestCase):
    def test_exporter_metadata_is_ignored_but_geometry_is_checked(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "board.drl"
            path.write_bytes(b"; DRILL file KiCad 10.0.8 date yesterday\n; #@! TF.GenerationSoftware,KiCad,Pcbnew,10.0.8\nX1Y2\n")
            expected = fabrication_content(path)
            path.write_bytes(b"; DRILL file KiCad 10.0.9 date today\n; #@! TF.GenerationSoftware,KiCad,Pcbnew,10.0.9\nX1Y2\n")
            self.assertEqual(fabrication_content(path), expected)
            path.write_bytes(b"; DRILL file KiCad 10.0.9 date today\nX1Y3\n")
            self.assertNotEqual(fabrication_content(path), expected)


class ExportCheckTest(unittest.TestCase):
    BOM = 'Refs,MPN,DNP\n"R1,R2",ERJ2RKF5101X,\nJ7,,DNP\n'
    VIEWS = ["docs/images/icepi-adapter-bottom.png", "docs/images/icepi-adapter-top.png",
             "docs/images/main-board-bottom.png", "docs/images/main-board-top.png"]

    def export(self, root, *argv, render_fails=False):
        commands, report = [], StringIO()

        def kicad(*cmd):
            commands.append(cmd)
            if cmd[2] == "render" and render_fails:
                raise CalledProcessError(1, cmd)
            if cmd[3] == "bom":
                Path(cmd[cmd.index("--output") + 1]).write_text(self.BOM, encoding="utf-8")
            if cmd[2] == "render":
                Path(cmd[cmd.index("--output") + 1]).touch()

        with patch.object(export_fab, "ROOT", root), patch.object(export_fab, "run", kicad), \
                patch.object(sys, "argv", ["export_fab.py", *argv]), redirect_stdout(report):
            status = export_fab.main()
        return status, report.getvalue().strip(), [cmd for cmd in commands if cmd[2] == "render"]

    def current_tree(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.export(root)
        return root

    def sizes(self, renders):
        return [tuple(cmd[cmd.index(flag) + 1] for flag in ("--width", "--height")) for cmd in renders]

    def test_export_writes_full_size_views_to_the_tracked_paths(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            _, _, renders = self.export(root)
            self.assertEqual(self.sizes(renders), [("2000", "1400")] * 4)
            self.assertEqual(sorted(p.relative_to(root).as_posix() for p in (root / "docs/images").glob("*.png")), self.VIEWS)

    def test_check_passes_on_a_current_tree_with_small_renders(self):
        root = self.current_tree()
        status, report, renders = self.export(root, "--check")
        self.assertEqual((status, report), (0, "All fabrication checksums and BOMs are up to date."))
        self.assertEqual(self.sizes(renders), [("200", "140")] * 4)

    def test_check_rejects_blank_mpns_even_when_boms_match(self):
        self.BOM = self.BOM.replace("ERJ2RKF5101X", "  ")
        status, report, _ = self.export(self.current_tree(), "--check")
        self.assertEqual(status, 1)
        self.assertEqual(report, "Missing MPN: main-board: R1,R2, icepi-adapter: R1,R2")

    def test_check_names_missing_mpn_in_stale_committed_bom(self):
        root = self.current_tree()
        (root / "hardware/icepi-adapter/bom.csv").write_text("Refs,MPN,DNP\nJ1,,\n", encoding="utf-8")
        status, report, _ = self.export(root, "--check")
        self.assertEqual(status, 1)
        self.assertIn("Missing MPN: icepi-adapter: J1", report)

    def test_check_names_a_missing_view_and_stale_files(self):
        root = self.current_tree()
        (root / self.VIEWS[0]).unlink()
        (root / "hardware/main-board/bom.csv").write_text("stale\n", encoding="utf-8")
        (root / "hardware/fab-checksums.json").write_text("stale\n", encoding="utf-8")
        status, report, _ = self.export(root, "--check")
        self.assertEqual(status, 1)
        self.assertEqual(report, "Out of date: hardware/main-board/bom.csv, docs/images/icepi-adapter-bottom.png, "
                                 "hardware/fab-checksums.json")

    def test_check_fails_when_a_render_fails(self):
        with self.assertRaises(CalledProcessError):
            self.export(self.current_tree(), "--check", render_fails=True)


class ModelOverrideTest(unittest.TestCase):
    def test_generator_writes_the_local_clearance_models(self):
        with TemporaryDirectory() as tmp:
            board, _ = place_board("main-board", Path(tmp))
        for ref, filename in MODELS.items():
            self.assertEqual([m.m_Filename for m in board.parts[ref].Models()], ["${KIPRJMOD}/models/" + filename])
            self.assertTrue((ROOT / "hardware/main-board/models" / filename).is_file(), filename)


class BoardCheckTest(unittest.TestCase):
    def test_another_kicad_patch_release_is_reported_as_such(self):
        with TemporaryDirectory() as tmp:
            board = Path(tmp) / "hardware" / "b"
            board.mkdir(parents=True)
            (board / "b-drc.json").write_text(json.dumps({"kicad_version": "10.0.8"}), encoding="utf-8")
            self.assertEqual(version_mismatches(["b"], "10.0.8", Path(tmp)), [])
            self.assertEqual(version_mismatches(["b"], "10.0.9", Path(tmp)),
                             ["b was written with KiCad 10.0.8, this host has 10.0.9"])

    def test_open_connection_matches_by_net_without_ignoring_a_changed_net(self):
        def report(path, net, item):
            path.write_text(json.dumps({
                "ignored_checks": [], "schematic_parity": [], "violations": [],
                "unconnected_items": [{
                    "type": "unconnected_items", "severity": "error", "description": "Missing connection between items",
                    "items": [{"description": f"{item} [{net}]", "pos": {"x": 3, "y": 4}}],
                }],
            }), encoding="utf-8")

        with TemporaryDirectory() as tmp:
            committed = Path(tmp) / "committed-drc.json"
            generated = Path(tmp) / "generated-drc.json"
            report(committed, "VT", "Via")
            report(generated, "VT", "Track")
            self.assertTrue(board_matches(generated, committed))
            report(generated, "GND", "Track")
            self.assertFalse(board_matches(generated, committed))

    def test_a_redundant_point_on_a_fill_edge_matches_but_changed_copper_does_not(self):
        def board(path, points, track=1):
            xy = " ".join(f"(xy {x} {y})" for x, y in points)
            path.write_text(f'(segment (end {track} 0))\n(filled_polygon\n\t(layer "F.Cu")\n\t(pts\n\t\t{xy}\n\t)\n)\n',
                            encoding="utf-8")

        outline = [(0, 0), (4, 0), (4, 2), (2, 4), (0, 4)]
        with TemporaryDirectory() as tmp:
            committed, generated = Path(tmp) / "committed.kicad_pcb", Path(tmp) / "generated.kicad_pcb"
            board(committed, outline)
            for extra in ([(0, 0), (4, 0), (4, 2), (3, 3), (2, 4), (0, 4)],      # on the slanted edge
                          outline + [(0, 1.5)]):                                 # on the closing edge
                board(generated, extra)
                self.assertTrue(board_matches(generated, committed), extra)
            for changed in ([(0, 0), (4, 0), (4, 2), (3, 3.000001), (2, 4), (0, 4)],     # 1 nm off the edge
                            [(0, 0), (5, 0), (4, 0), (4, 2), (2, 4), (0, 4)],            # a spike along an edge
                            [(0, 0), (4, 0), (4, 4), (0, 4)]):
                board(generated, changed)
                self.assertFalse(board_matches(generated, committed), changed)
            board(generated, outline, track=2)
            self.assertFalse(board_matches(generated, committed))


if __name__ == "__main__":
    unittest.main()
