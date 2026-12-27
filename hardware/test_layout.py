"""Regression checks for generated layout and fabrication outputs.

Run with python3 -m unittest discover -s hardware -p test_layout.py.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import json
import unittest
from unittest.mock import patch

import pcbnew

from export_fab import fabrication_content
from generate_boards import Board, Router, Rules, board_matches, version_mismatches
from kicpcb import BLOCKED, POWER


class RouterTest(unittest.TestCase):
    def make_board(self):
        board = Board("test-board", SimpleNamespace(nets={}), Rules(hole_to_hole=0.45))
        board.outline(8, 8)
        return board

    def test_plane_stub_places_via_at_end_of_track(self):
        board = self.make_board()
        board.zone("GND", 2)
        footprint = pcbnew.FOOTPRINT(board.pcb)
        pad = pcbnew.PAD(footprint)
        pad.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
        pad.SetLayerSet(pcbnew.LSET.AllCuMask(1))
        pad.SetShape(pcbnew.PAD_SHAPE_RECT)
        pad.SetSize(pcbnew.VECTOR2I_MM(0.5, 0.5))
        pad.SetPosition(pcbnew.VECTOR2I_MM(3, 3))
        footprint.Add(pad)
        board.pcb.Add(footprint)
        pad.SetNet(board.pcb.FindNet("GND"))
        board.parts["C1"] = footprint

        router = Router(board)
        self.assertTrue(router.stub(pad, "GND"))
        vias = [item for item in board.pcb.GetTracks() if isinstance(item, pcbnew.PCB_VIA)]
        tracks = [item for item in board.pcb.GetTracks() if not isinstance(item, pcbnew.PCB_VIA)]
        self.assertEqual(len(vias), 1)
        self.assertTrue(any(track.GetEnd() == vias[0].GetPosition() for track in tracks))
        self.assertTrue(any(pad.HitTest(track.GetStart()) for track in tracks))

    def test_hole_clearance_reserves_same_net_via_sites(self):
        board = self.make_board()
        board.net("+5V")
        router = Router(board)
        router._via("+5V", 3.05, 3.05)
        self.assertEqual(router.vh[router.cell(3.55, 3.55)], BLOCKED)

    def test_pad_centre_does_not_override_clearance_halo(self):
        router = Router(self.make_board())
        start = router.cell(3.05, 3.05)
        end = router.cell(4.05, 3.05)
        net = 1
        router.padnet[0][start] = net
        router.ph_p[0][start] = BLOCKED
        targets = bytearray(2 * router.N)
        targets[end] = 1
        self.assertIsNone(router._search(net, POWER, [(0, start)], targets, (40, 30), 100))

    def test_retries_path_with_two_new_vias_too_close_together(self):
        router = Router(self.make_board())
        first = router.cell(3.05, 3.05)
        too_close = router.cell(3.55, 3.55)
        clear = router.cell(4.05, 4.05)
        bad = [(0, first), (1, first), (1, too_close), (0, too_close)]
        good = [(0, first), (1, first), (1, clear), (0, clear)]
        banned = []

        def find_path(_net, _cls, _starts, _targets, _anchor, _via_cost, blocked):
            banned.append(set(blocked))
            return good if blocked else bad

        with patch.object(router, "_find_path", side_effect=find_path):
            self.assertEqual(router._search(1, POWER, [], [], (0, 0), 100), good)
        self.assertEqual(banned, [set(), {too_close}])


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
