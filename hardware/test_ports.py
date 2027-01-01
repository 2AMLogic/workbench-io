"""The figures in docs/ports.md match hardware/sim/ports.py. No hardware needed."""
import pathlib, re, subprocess, sys, unittest

HERE = pathlib.Path(__file__).resolve().parent


class Ports(unittest.TestCase):
    def test_limits_and_documented_figures(self):
        got = subprocess.run([sys.executable, HERE / "sim/ports.py", "--check"], capture_output=True, text=True)
        self.assertEqual(got.returncode, 0, got.stdout + got.stderr)
        text = " ".join((HERE.parent / "docs/ports.md").read_text(encoding="utf-8").split())
        # each pattern reads figures from the script's output, and each template must then appear in the document
        for pattern, *templates in (
            (r"UIO3: (\d+) pF", "| `UIO3` | Header, Qwiic, Arm debug, Pmod, Terminals | 4 | {0} pF |"),
            (r"UIO2: (\d+) pF", "| `UIO2` | Header, Qwiic, Arm debug, Pmod | 3 | {0} pF |"),
            (r"UIO0: (\d+) pF", "| `UIO0`, `UIO1` | Header, Arm debug, Pmod, Terminals | 3 | {0} pF |"),
            (r"UIO4: (\d+) pF", "| `UIO4` to `UIO7` | Header, Pmod | 1 | {0} pF |"),
            (r"UO0: (\d+) pF", "| `UO0` (UART TX) | Header, Terminals | 1 | {0} pF |"),
            (r"UI1: (\d+) pF", "| `UO1`, `UI0`, `UI1` (UART RX) | Header | 0 | {0} pF |"),
            (r"SPI reply (\d+) ns, ([\d.]+) MHz. Send only needs (\d+) ns", "{0} ns round trip", "**{1} MHz**", "{2} ns in all"),
            (r"JTAG reply (\d+) ns, emulator clock ([\d.]+) MHz", "{0} ns reply in four cycles", "clock **{1} MHz**"),
            (r"SWD hold (\d+) ns, .* SWCLK ([\d.]+) MHz, line reset ([\d.]+) MHz", "needs {0} ns before SWCLK", "**{1} MHz** SWCLK, {2} MHz"),
            (r"UART edge (\d+) ns. I2C rise (\d+) ns with 35 pF outside, (\d+) ns", "{0} ns edge delay", "Rise {1} ns", "Rise {2} ns"),
            (r"3.3 V, 50 mA: ([\d.]+) W, so at least ([\d.]+) V", "| 3.3 V, 50 mA | {0} W | {1} V |"),
            (r"5.0 V, 50 mA: ([\d.]+) W, so at least ([\d.]+) V", "| 5 V, 50 mA | {0} W | {1} V |"),
            (r"3.3 V, 100 mA: ([\d.]+) W, so at least ([\d.]+) V", "| 3.3 V, 100 mA | {0} W (1.188 A at 4.5 V) | {1} V |"),
            (r"up to (\d+) mA. Shorted pair (\d+) mA", "At most {0} mA", "could draw {1} mA"),
            (r"opposite edges up to ([\d.]+) ns", "Up to **{0} ns** of the 50 ns half bit"),
            (r"(\d+) mA peak for ([\d.]+) us and (\d+) uJ", "at most {0} mA", "of {1} µs, about {2} µJ"),
            (r"front edge: ([\d.]+) of 90 mm, ([\d.]+) mm spare", "| USB-C | {0} mm | {1} mm |"),
            (r"right edge: ([\d.]+) of 90 mm, ([\d.]+) mm spare", "| Header, Pmod | {0} mm | {1} mm |"),
            (r"rear edge: ([\d.]+) of 130 mm, ([\d.]+) mm spare", "| DC barrel, RJ45, card | {0} mm | {1} mm |"),
            (r"bottom edge: ([\d.]+) of 130 mm, ([\d.]+) mm spare", "| Qwiic, Terminals, supply plug, Arm debug | {0} mm | {1} mm |"),
        ):
            with self.subTest(pattern=pattern):
                found = re.search(pattern, got.stdout)
                self.assertIsNotNone(found, got.stdout)
                for template in templates:
                    self.assertIn(template.format(*found.groups()), text)


if __name__ == "__main__":
    unittest.main()
