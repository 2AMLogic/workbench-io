import pathlib, re, subprocess, sys, unittest

HERE = pathlib.Path(__file__).resolve().parent


class PinCell(unittest.TestCase):
    def test_limits_and_documented_thresholds(self):
        got = subprocess.run([sys.executable, HERE / "sim/pin_cell.py", "--check"], capture_output=True, text=True)
        self.assertEqual(got.returncode, 0, got.stdout + got.stderr)
        rows = re.findall(r"^ *([\d.]+) +([\d.]+) \(([\d.]+)\) +([\d.]+) \(([\d.]+)\) +([\d.]+) \(([\d.]+)\)", got.stdout, re.M)
        self.assertEqual(len(rows), 7)
        text = (HERE.parent / "docs/front-end.md").read_text(encoding="utf-8")
        paths = [r for r in got.stdout.splitlines() if r.startswith("|")]
        self.assertEqual(len(paths), 16)
        for row in paths[7:]:
            self.assertIn(row, text)
        self.assertEqual(got.stdout.count("locked low as expected"), 2)
        for rail, *values in rows:
            if rail != "2.50":  # left out of the table
                self.assertIn("| {} V ({}) | {} V ({}) | {} V ({}) |".format(*values), text)


if __name__ == "__main__":
    unittest.main()
