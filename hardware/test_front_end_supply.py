import pathlib, re, subprocess, sys, unittest

HERE = pathlib.Path(__file__).resolve().parent


class FrontEndSupply(unittest.TestCase):
    def test_limits_and_documented_figures(self):
        got = subprocess.run([sys.executable, HERE / "sim/front_end_supply.py", "--check"], capture_output=True, text=True)
        self.assertEqual(got.returncode, 0, got.stdout + got.stderr)
        text = " ".join((HERE.parent / "docs/front-end.md").read_text(encoding="utf-8").split())
        # each pattern reads figures from the script's output, and each template must then appear in the document
        for pattern, *templates in (
            (r"VH discharge ([\d.]+) ms", "takes {0} ms from 25.45 V"),
            (r"HA and HB discharge ([\d.]+) ms, ([\d.]+) W peak", "takes {0} ms, at a peak of {1} W"),
            (r"VL discharge ([\d.]+) ms", "takes {0} ms from 5.31 V"),
            (r"N-channel gate drive ([\d.]+) to ([\d.]+) V", "rail: {0:.1f}–{1} V"),
            (r"P-channel gate drive ([\d.]+) to ([\d.]+) V", "half the supply: {0:.1f}–{1} V"),
            (r"VL rises ([\d.]+) V", "it rises {0} V in 20 µs"),
            (r"default current: ([\d.]+) W, (\d+) mA. Base (\d+) mA, dim lights 20 mA, (\d+) mA left",
             "is {0} W, {1} mA at 3.45 V", "watchdogs ({2} mA)", "**{3} mA is left**", "assumed {3} mA left"),
            (r"before configuration: ([\d.]+) mA at most, and the main controller and isolator need (\d+) mA",
             "**{0} mA** at 3.45 V", "isolator, **{1} mA**"),
            (r"without hold-up: over the 0.5 V limit after ([\d.]+) ms, ([\d.]+) V left",
             "pass the limit after {0} ms", "still hold {1} V"),
            (r"with hold-up: at most ([\d.]+) V .* Sources empty in ([\d.]+) ms", "more than {0} V above `V_SEL`", "empties in {1} ms"),
            (r"bus idles at ([\d.]+) V, above the too-high limit for ([\d.]+) ms", "idles at {0} V", "limit for {1} ms"),
            (r"connect after ([\d.]+) ms", "connects after {0} ms"),
            (r"largest install (\d+) bytes, its readback (\d+) bytes, of (\d+)",
             "{0} bytes in all", "largest reply is {1} bytes", "up to {2} data bytes"),
            (r"SWDIO needs (\d+) ns. .* rise (\d+) ns after SWCLK", "needs {0} ns before SWCLK", "about {1} ns *after* SWCLK"),
            (r"Loads (\d+) mA, ([\d.]+) W, rails ([\d.]+) W, reserve ([\d.]+) W",
             "All {0} mA above ({1} W), plus {2} W for board rails. Reserve **{3} W**"),
            (r"board rails: (\d+) mA at 5 or 3.3 V, (\d+) mA at 2.5 V or less, (\d+) mA at 11.5 V, ([\d.]+) mA",
             "{0} mA at 5 or 3.3 V, {1} mA at 2.5 V or less, {2} mA at 11.5 V or {3} mA at 23 V"),
            (r"one pin on 23 V: ([\d.]+) W held low through 4.7k, ([\d.]+) W driven high, of ([\d.]+) W",
             "takes {0} W held low through 4.7 kΩ or {1} W driven high", "one pin fits in the {2} W"),
            (r"driven high: ([\d.]+) W of 3.5 W.  Input ([\d.]+) W of ([\d.]+) W", "take {0} W", "needs {1} W, of {2} W"),
            *((rf"  {v} V: reply (\d+) ns, SPI ([\d.]+) MHz, JTAG clock ([\d.]+) MHz, UART edge (\d+) ns\n"
               r"    SWD clock, SWCLK, line reset: probe ([\d.]+), ([\d.]+), ([\d.]+) MHz, request ([\d.]+), ([\d.]+), ([\d.]+) MHz",
               f"| {v} V | {{0}} ns | {{1}} MHz | {{2}} MHz | {{3}} ns |",
               "| Fixed `swd_probe.asm` | 2 cycles | {4} MHz | {5} MHz | {6} MHz |",
               "| Built by `host_txn.py` | 1 cycle | {7} MHz | {8} MHz | {9} MHz |") for v in ("1.2", "1.8", "3.3", "5.0")),
        ):
            found = re.search(pattern, got.stdout)
            self.assertIsNotNone(found, pattern)
            for template in templates:
                figures = [float(v) if ":" in template else v for v in found.groups()]
                self.assertIn(template.format(*figures), text)


if __name__ == "__main__":
    unittest.main()
