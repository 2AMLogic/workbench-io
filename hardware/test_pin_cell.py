import pathlib, re, subprocess, sys, unittest

if __package__:
    from .spice_table import assert_spice_table
else:
    from spice_table import assert_spice_table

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
        assert_spice_table(self, text, "| VTA | Total |", paths[7:])
        paired = re.search(r"i2c_txn: 288 paired corners, hold (-\d+) to (-\d+) ns, "
                           r"repeated START setup (\d+) to (\d+) ns, refuse", got.stdout)
        self.assertIsNotNone(paired, got.stdout)
        for prefix, group in (("simulated hold is", 1), ("Repeated START setup is", 3)):
            documented = re.search(prefix + r" \*\*(-?\d+) to (-?\d+) ns\*\*", text)
            self.assertIsNotNone(documented, prefix)
            for i in range(2):
                self.assertAlmostEqual(int(paired[group + i]), int(documented[1 + i]), delta=1)
        self.assertEqual(got.stdout.count("locked low as expected"), 2)
        for rail, *values in rows:
            if rail != "2.50":  # left out of the table
                self.assertIn("| {} V ({}) | {} V ({}) | {} V ({}) |".format(*values), text)

    def test_solver_tolerance_preserves_cases_units_and_limits(self):
        header = "| Load | Delay | Peak |"
        text = header + "\n|---|---|---|\n| 342 pF | 164 ns | 73.9 mA |"
        row = "| 342 pF | 163 ns | 74.0 mA |"
        assert_spice_table(self, text, header, [row])
        for rows in ([], [row, row], [row.replace("342", "343")], [row.replace("ns", "µs")],
                     [row.replace("163", "162")], [row.replace("74.0", "74.1")]):
            with self.assertRaises(AssertionError):
                assert_spice_table(self, text, header, rows)


if __name__ == "__main__":
    unittest.main()
