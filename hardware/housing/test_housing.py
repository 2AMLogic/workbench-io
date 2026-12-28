import os
from pathlib import Path
from subprocess import CompletedProcess
import unittest
from unittest.mock import patch

import cadquery as cq

from hardware.housing import housing


class BoardModelTests(unittest.TestCase):
    def test_missing_model_warning_fails_even_when_kicad_exits_zero(self):
        result = CompletedProcess([], 0, "Could not add 3D model for D1.\n", "File not found: LED.step\n")

        with patch.object(housing.subprocess, "run", return_value=result):
            with self.assertRaises(SystemExit) as error:
                housing.board_model()

        message = str(error.exception)
        self.assertIn("KICAD10_3DMODEL_DIR", message)
        self.assertIn(result.stdout.strip(), message)
        self.assertIn(result.stderr.strip(), message)

    def test_board_only_export_fails_without_a_warning(self):
        result = CompletedProcess([], 0, "STEP file created.\n", "")
        bare = housing.box(0, 0, housing.W, housing.H, -housing.PCB, 0)

        with patch.object(housing.subprocess, "run", return_value=result):
            with patch.object(cq.importers, "importStep", return_value=bare):
                with self.assertRaisesRegex(SystemExit, "0 component solids for .* modeled footprints"):
                    housing.board_model()

    def test_nearest_requires_a_solid(self):
        part = cq.Workplane("XY").box(1, 1, 1).val()

        with self.assertRaisesRegex(ValueError, "at least one solid"):
            housing.nearest(part, [])

    def test_clearance_is_zero_for_an_embedded_component(self):
        wall = cq.Workplane("XY").box(3, 3, 3).val()
        component = cq.Workplane("XY").box(1, 1, 1).val()

        self.assertEqual(housing.nearest(wall, [component]), 0)

    def test_lid_to_led_collision_is_detected(self):
        try:
            board = housing.board_model()
        except SystemExit as error:
            library = Path(os.environ.get("KICAD10_3DMODEL_DIR", "/usr/share/kicad/3dmodels"))
            if library.is_dir():
                raise
            self.skipTest(f"needs KiCad's 3D model library, not found at {library}: {str(error).splitlines()[0]}")
        at = housing.positions()
        x, y = at["D1"]
        # A rib from the side of the light window intrudes over the LED.
        rib = housing.box(x - 0.3, y - 0.3, x + 0.3, y + 2.8, 0.5, 2.6)
        parts = {
            "base": housing.base(at),
            "lid": housing.lid(at, labels=False).union(rib),
            "cover": housing.cover(),
        }

        report = housing.check(at, parts, board)

        failures = [line for line in report if line.startswith("FAIL")]
        self.assertEqual(len(failures), 1, "\n".join(report))
        self.assertIn("lid: nearest part on the board is 0.00 mm away", failures[0])


if __name__ == "__main__":
    unittest.main()
