"""Regression checks for generated layout and fabrication outputs.

Run with python3 -m unittest discover -s hardware -p test_layout.py.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import json
import re
import unittest

import pcbnew

from export_fab import fabrication_content
from generate_boards import MODELS, ROOT, Board, Rules, board_matches, place_board, version_mismatches
from route_boards import rules_for_router


class GroundViaTest(unittest.TestCase):
    def make_board(self):
        board = Board("test-board", SimpleNamespace(nets={}), Rules(hole_to_hole=0.45))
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
        board = Board("test-board", SimpleNamespace(nets={}), Rules())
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
           '    (class kicad_default A XIN XOUT\n XTAL2 RP_DP RP_DM USB_DP USB_DM Z\n      (circuit))\n'
           '    (class Power +5V DVDD VBUS VT\n      (circuit\n        (use_via "V")\n      )\n      (rule\n        (width 300)\n      )\n    )\n')

    def test_router_gets_the_rules_kicad_leaves_out(self):
        text = rules_for_router(self.DSN, "main-board")
        self.assertIn("(type power)", text)
        self.assertIn("(clearance 290 (type pin_wire))", text)
        self.assertIn("(clearance 290 (type pin_via))", text)
        self.assertEqual(re.findall(r"plane GND \(polygon (\S+)", text), ["In1.GND"])
        self.assertRegex(text, r"\(class Critical XIN XOUT")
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


if __name__ == "__main__":
    unittest.main()
