"""Regression checks for generated layout and fabrication outputs.

Run with python3 -m unittest discover -s hardware -p test_layout.py.
"""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from subprocess import CalledProcessError
from tempfile import TemporaryDirectory
from unittest.mock import patch
import csv
import json
import re
import sys
import unittest

import pcbnew

import export_fab
from export_fab import fabrication_content
from generate_boards import MODELS, ROOT, Board, Rules, board_matches, place_board, version_mismatches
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


class RouterInputTest(unittest.TestCase):
    DSN = ('(boundary\n (path pcb 0  1 -1\n 2 -2)\n )\n(layer In1.GND\n      (type signal)\n(plane GND (polygon F.Cu 0  1 -1\n 2 -2))\n(plane GND (polygon B.Cu 0  1 -1  2 -2))\n(plane GND (polygon In1.GND 0  1 -1  2 -2))\n(plane VT (polygon In2.PWR 0  1 -1  2 -2))\n(plane +3V3 (polygon In2.PWR 0  1 -1\n 2 -2))\n'
           '(via "V")\n(rule (clearance 37.5 (type smd_smd)))\n'
           '    (class kicad_default A XIN XOUT\n XTAL2 RP_DP RP_DM USB_DP USB_DM UIO0 UIO1 UIO2 UIO3 PCA_SCL PCA_SDA TW_UIO2 TW_UIO3 T_UIO2 T_UIO3 T_SCL T_SDA P_SCL P_SDA A_SCL A_SDA B_SCL B_SDA Z\n      (circuit))\n'
           '    (class Power +5V DVDD VBUS VT\n      (circuit\n        (use_via "V")\n      )\n      (rule\n        (width 300)\n      )\n    )\n')

    def test_router_gets_the_rules_kicad_leaves_out(self):
        text = rules_for_router(self.DSN, "main-board")
        self.assertIn("(type power)", text)
        self.assertIn("(clearance 290 (type pin_wire))", text)
        self.assertIn("(clearance 290 (type pin_via))", text)
        self.assertEqual(re.findall(r"plane GND \(polygon (\S+)", text), ["In1.GND"])
        self.assertRegex(text, r"\(class Critical XIN XOUT")
        self.assertRegex(text, r"\(class Fast UIO0 UIO1 UIO2 UIO3 PCA_SCL PCA_SDA .*T_SCL T_SDA .*B_SCL B_SDA\n")
        self.assertRegex(text, r"\(class kicad_default A\s+Z\n")
        for width, net in ((500, "VBUS"), (300, "+5V DVDD VT")):
            self.assertRegex(text, rf"\(class Power{width} {re.escape(net)}\n")
            self.assertIn(f"(width {width})", text)

    def test_inner_signal_layers_are_routable_and_exported(self):
        dsn = self.DSN.replace("In2.PWR", "In4.PWR") + "".join(
            f"(layer In{i}.Cu (type signal))" for i in (2, 3)) + "(layer In4.PWR (type signal))"
        text = rules_for_router(dsn, "main-board")
        for layer in ("In2.Cu", "In3.Cu"):
            self.assertIn(f"(layer {layer} (type signal))", text)
        self.assertIn("(layer In4.PWR (type power))", text)
        self.assertEqual(export_fab.COPPER["main-board"].split(","),
                         ["F.Cu", "In1.GND", "In2.Cu", "In3.Cu", "In4.PWR", "B.Cu"])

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

    KEY = {"type": "net_conflict", "description": "No pad found for pin 40 in schematic"}
    parity = {"icepi-adapter": [KEY]}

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
            if cmd[2] == "drc":
                self.assertIn("--schematic-parity", cmd)
                Path(cmd[cmd.index("--output") + 1]).write_text(json.dumps({"schematic_parity": self.parity.get(cmd[-1].stem, [])}))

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
        self.assertEqual((status, report), (0, "All fabrication checksums and BOMs are up to date, and both PCBs match their schematics."))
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

    def test_check_rejects_a_pcb_that_predates_the_schematic(self):
        # The old board's own checksums and a current BOM both pass, so only the comparison with the schematic shows this
        missing = {"type": "missing_footprint", "description": "Missing footprint K1 (G6K-2F DC5)"}
        for name, entries, want in (("main-board", [missing, self.KEY], "main-board: 2 differences, 1 of them missing footprints"),
                                    ("icepi-adapter", [self.KEY, dict(self.KEY, description="Pad net differs")],
                                     "icepi-adapter: 1 differences, 0 of them missing footprints")):
            with self.subTest(name):
                self.parity = {"icepi-adapter": [self.KEY], name: entries}
                status, report, _ = self.export(self.current_tree(), "--check")
                self.assertEqual((status, report), (1, "PCB does not match the schematic, do not fabricate: " + want))

    def test_check_fails_when_a_render_fails(self):
        with self.assertRaises(CalledProcessError):
            self.export(self.current_tree(), "--check", render_fails=True)


class PartsTest(unittest.TestCase):
    def test_order_codes_match_precision_values_and_have_ratings(self):
        tables = (ROOT / "docs/parts.md").read_text(encoding="utf-8")
        with (ROOT / "hardware/main-board/bom.csv").open(encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                mpn = row["MPN"]
                with self.subTest(refs=row["Refs"]):
                    self.assertIn(f"| `{mpn}` |", tables)
                    if mpn.startswith("RT0402BRD07"):
                        # Yageo RT v16 p2. K marks the decimal point, so 82K5 orders 82.5k.
                        code = mpn.removeprefix("RT0402BRD07").removesuffix("L")
                        self.assertEqual(float(code.replace("K", ".")), float(row["Value"].removesuffix("k")))
                        self.assertTrue(row["Value"].endswith("k") and "K" in code)
                        self.assertEqual(row["Tolerance"], "0.1%")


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
