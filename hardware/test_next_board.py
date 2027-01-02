"""Tests of the next board's design files: the checks pass, and each one fails when its fault is put in."""
import copy, json, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
NB = HERE / "next-board"
sys.path[:0] = [str(NB), str(HERE / "sim")]
import check                # noqa: E402
import design as d          # noqa: E402

PROGRAMS = {w[1].removesuffix(".asm") for w in (x.split() for x in (HERE.parent / "docs/protocols.txt").read_text(encoding="utf-8").splitlines()) if len(w) == 3}


class Tables(unittest.TestCase):
    def test_pin_maps(self):
        self.assertEqual(d.check(), [])

    def test_bad_identity_codes_are_refused(self):
        good = d.adapters()
        self.addCleanup(setattr, d, "adapters", d.adapters)
        for change in ("0 1", "1"):                       # an even count, and a code that another adapter has
            rows = [dict(r) for r in good]
            rows[0]["grounded"] = change
            d.adapters = lambda rows=rows: rows
            self.assertTrue(d.check(), change)

    def test_every_program_has_one_place(self):
        places = [p for a in d.adapters() for p in a["programs"].split()] + [p for v in d.PORTS.values() for p in v.split()]
        self.assertEqual(len(places), len(set(places)))
        self.assertEqual(set(places), PROGRAMS)
        self.assertEqual(len(PROGRAMS), 154)

    def test_headers_cannot_be_reversed(self):
        for h in (d.FAST_HEADER, d.WIDE_HEADER):
            self.assertNotEqual(h[len(h) - 1 - h.index("KEY")], "KEY")


@unittest.skipUnless(shutil.which("kicad-cli"), "needs kicad-cli")
class Netlist(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parts = check.export()

    def faulty(self, change):
        parts = copy.deepcopy(self.parts)
        change(parts)
        return check.problems(parts)

    def find(self, parts, value, **pins):
        return next(p for v, p in parts.values() if v == value and all(p[k[1:]] == n for k, n in pins.items()))

    def test_clean(self):
        self.assertEqual(check.problems(self.parts), [])

    def test_power_budget(self):
        self.assertEqual(check.budget()[1], [])

    def test_files_are_current(self):
        r = subprocess.run([sys.executable, str(NB / "generate.py"), "--check"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_faults_are_found(self):
        def bridge(p): p["R1"][1]["1"] = "GND_H"; p["R1"][1]["2"] = "GND"
        def no_protector(p): self.find(p, "TMUX7462FRRP", _1="S_UIO0")["1"] = "N_UIO0"
        def ungated(p): self.find(p, "SN74LXC1T45DCK", _5="DIR_UO3")["5"] = "Q_UO3"
        def always_on(p): self.find(p, "74HC595PW", _12="RCLK_PWR")["13"] = "GND"
        def no_arm(p): self.find(p, "SN74LVC07APW", _11="X_ARM")["11"] = "+3V3"
        def wrong_contact(p): p_ = self.find(p, "FAST PINS 1.2-5 V"); p_["5"], p_["6"] = p_["6"], p_["5"]
        def wide_limits(p): self.find(p, "TMUX7462FRRP", _1="WS0")["15"] = "GND"
        def loading(p): self.find(p, "74LVC244PW", _1="OE_UI_N")["1"] = "GND_H"
        for fault in (bridge, no_protector, ungated, always_on, no_arm, wrong_contact, wide_limits, loading):
            with self.subTest(fault.__name__):
                self.assertTrue(self.faulty(fault))


@unittest.skipUnless(shutil.which("ngspice"), "needs ngspice")
class Layout(unittest.TestCase):
    def test_saved_reports_are_clean(self):
        for name in ("next-board", *(f"adapters/{n}/{n}" for n in ("breakout", "rs232", "rs485", "can", "onewire"))):
            r = json.loads((NB / f"{name}-drc.json").read_text())
            self.assertEqual([r["unconnected_items"], r["violations"], r["schematic_parity"]], [[], [], []], name)

    def test_isolation_gap(self):
        try:
            import pcbnew
            import layout
        except ImportError:
            self.skipTest("needs KiCad's Python")
        board = pcbnew.LoadBoard(str(NB / "next-board.kicad_pcb"))
        self.assertGreaterEqual(min(d for d, _, _ in layout.isolation(board).values()), 2 * layout.GAP - 0.005)
        t = pcbnew.PCB_TRACK(board)                             # fault: a track that reaches into the gap
        t.SetStart(pcbnew.VECTOR2I_MM(50, 50)); t.SetEnd(pcbnew.VECTOR2I_MM(54.5, 50))
        t.SetLayer(pcbnew.B_Cu); t.SetNet(board.FindNet("GND_H")); board.Add(t)
        with self.assertRaises(SystemExit):
            layout.isolation(board)


class Simulation(unittest.TestCase):
    def test_pins(self):
        r = subprocess.run([sys.executable, str(HERE / "sim/next_pins.py"), "--check"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_a_missed_limit_fails(self):
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "next_pins.py"
            text = (HERE / "sim/next_pins.py").read_text(encoding="utf-8")
            self.assertIn("R_IN, R_OUT = 22, 100", text)
            f.write_text(text.replace("R_IN, R_OUT = 22, 100", "R_IN, R_OUT = 22, 10"), encoding="utf-8")       # too little resistance at the contact
            self.assertEqual(subprocess.run([sys.executable, str(f), "--check"], capture_output=True).returncode, 1)


@unittest.skipUnless(shutil.which("iverilog"), "needs Icarus Verilog")
class Gateware(unittest.TestCase):
    def run_bench(self, source):
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "router.v"
            f.write_text(source, encoding="utf-8")
            subprocess.run(["iverilog", "-g2012", "-o", f"{t}/a", str(f), str(NB / "gateware/test_router.v")], check=True, capture_output=True)
            return subprocess.run(["vvp", f"{t}/a"], capture_output=True, text=True).stdout

    def test_router(self):
        source = (NB / "gateware/router.v").read_text(encoding="utf-8")
        self.assertTrue(self.run_bench(source).startswith("PASS"))
        for old, new in (("&& !lock[1]) set", ") set"), ("trip <= |bad ||", "trip <= 0 &"), ("(q_uio[g] && out_en) ? va", "q_uio[g] ? va")):
            self.assertIn(old, source)
            self.assertIn("FAIL", self.run_bench(source.replace(old, new)), old)


if __name__ == "__main__":
    unittest.main()
