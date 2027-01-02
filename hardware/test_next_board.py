"""Tests of the next board's design files: the checks pass, and each one fails when its fault is put in."""
import copy, json, re, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
NB = HERE / "next-board"
sys.path[:0] = [str(NB), str(HERE / "sim")]
import check                # noqa: E402
import design as d          # noqa: E402
import routes               # noqa: E402

PROGRAMS = {w[1].removesuffix(".asm") for w in (x.split() for x in (HERE.parent / "docs/protocols.txt").read_text(encoding="utf-8").splitlines()) if len(w) == 3}


class Tables(unittest.TestCase):
    def test_pin_maps(self):
        self.assertEqual(d.check(), [])

    def test_bad_identity_codes_are_refused(self):
        good = d.adapters()
        self.addCleanup(setattr, d, "adapters", d.adapters)
        for change in ("0 1", "1", "2 1 0", "1 1 1", "7"):   # an even count, codes that another adapter has in any order, no such contact
            rows = [dict(r) for r in good]
            at = next(i for i, r in enumerate(rows) if sorted(r["grounded"].split()) not in (["1"], ["0", "1", "2"]))
            rows[at]["grounded"] = change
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

    def test_wrong_plugs_are_refused(self):
        self.assertEqual([d.misplugs(25, 16), d.misplugs(10, 12)], [[], []])
        self.assertTrue(d.misplugs(10, 1))                 # a key in the corner lets the plug slide off the end
        for name, value in (("GENDER", {"fast": ("pins", 25), "wide": ("pins", 10)}), ("WIDE_HEADER", ["VCC_IO", *d.WIDE_HEADER[1:]])):
            good = getattr(d, name)
            setattr(d, name, value)
            self.assertTrue(d.check(), name)
            setattr(d, name, good)


class Routes(unittest.TestCase):
    """Each of the 154 programs has a route that the routing logic can really make, or a reason why not."""

    def test_every_program_is_listed(self):
        rows = routes.routes()
        self.assertEqual({r["program"] for r, _, _ in rows}, PROGRAMS)
        for r, table, _ in rows:
            self.assertEqual(r["status"] == "routed", bool(table), r)
            self.assertEqual(bool(r["reason"]), r["status"] != "routed", r)
            self.assertFalse(r["status"] == "routed" and r["words"] > 256, r)

    def test_a_signal_without_a_contact_is_refused(self):
        for where in ({"UO0": "UO0"}, {"UO0": "UO0", "UI0": "UO1", "UIO0": "UO2"}, {"UI0": "UO0", "UI1": "UI1"}):
            with self.assertRaises(ValueError):
                routes.settings({"UO0": "out", "UI1": "in"}, where)

    @unittest.skipUnless(shutil.which("iverilog"), "needs Icarus Verilog")
    def test_routes_in_the_gateware(self):
        r = subprocess.run([sys.executable, str(NB / "routes.py"), "--check"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        rows = routes.routes()                             # fault: one return path listens to the wrong contact
        row, table, _ = next(x for x in rows if x[0]["program"] == "swd_probe")
        table[32 + 3] ^= 1
        self.assertIn("FAIL", routes.simulate(rows))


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
        def always_on(p): self.find(p, "74HC595PW", _12="PWR_RCLK")["13"] = "GND"
        def no_arm(p):
            g = self.find(p, "ICE40UP5K-SG48")
            g[next(k for k, n in g.items() if n == "X_ARM")] = "+3V3"
        def wrong_contact(p): p_ = self.find(p, "FAST PINS 1.2-5 V"); p_["5"], p_["6"] = p_["6"], p_["5"]
        def wide_limits(p): self.find(p, "TMUX7462FRRP", _1="WS0")["15"] = "GND"
        def loading(p): self.find(p, "74LVC244PW", _1="OE_UI_N")["1"] = "GND_H"
        # A permission that bypasses the guard, or a switch that does not listen to it
        def supply_on(p): self.find(p, "TPS22950CDDC", _1="VCCIO_EN")["1"] = "+3V3"
        def supply_5v_on(p): self.find(p, "TPS2553-1DBV", _3="V5SW_EN")["3"] = "5V_IO"
        def hv_on(p): self.find(p, "TPS26600PWP", _7="HV_SHDN_N")["7"] = "HV_RAW"
        def second_source(p): self.find(p, "SN74LVC07APW")["10"] = "VCC_IO"
        def bypass(p): self.find(p, "TPS22950CDDC", _1="VCCIO_EN")["5"] = "5V_SW"
        def latch_free(p): self.find(p, "74HC595PW", _12="RCLK_SIG_G")["12"] = "RCLK_SIG"
        def guard_open(p): self.find(p, "STM32G0B1RET6")["54"] = "GF_CS_N"
        def controller_enables(p): self.find(p, "STM32G0B1RET6")["54"] = "HV_EN"
        def no_rest(p): next(x for r, (v, x) in p.items() if r[0] == "R" and set(x.values()) == {"HV_EN", "GND"}).update({"1": "HV_EN", "2": "HV_EN"})
        def watches_wrong(p): self.find(p, "TLV6700DDC", _3="VCCIO_T")["3"] = "VLS_T"
        def no_flag(p): self.find(p, "TMUX7462FRRP", _1="WS0")["10"] = "unconnected"
        def shared_contact(p): self.find(p, "WIDE PINS -12 to +24 V")["2"] = "VCC_IO"
        def no_limit(p): next(x for v, x in p.values() if v == "110" and set(x.values()) == {"N_UIO0", "B_UIO0"}).update({"1": "B_UIO0", "2": "B_UIO0"})
        def no_strong_clamp(p): next(x for v, x in p.values() if v == "NSR0530P2" and x["2"] == "N_UIO0")["2"] = "GND"
        def weak_part(p): self.find(p, "TMUX1108PW", _8="VREF_SEL")["4"] = "B_UIO0"
        def test_pin_on_permission(p): next(x for v, x in p.values() if v == "1k" and set(x.values()) == {"OUT_EN_B", "TP_STATE0"}).update({"1": "OUT_EN", "2": "TP_STATE0"})
        def test_pin_bare(p): self.find(p, "UIO test")["1"] = "UIO0"
        def test_pin_no_ground(p): self.find(p, "RAILS test")["2"] = "TP_RAILS1"
        def light_drives(p): self.find(p, "STM32C031C6T6")["29"] = "HOST_OK"
        def light_on_line(p): self.find(p, "STM32C031C6T6")["24"] = "UIO0"
        def fakes_supply(p): next(x for v, x in p.values() if v == "470k" and "TP_RAILS3" in x.values()).update({"1": "VLS_T", "2": "TP_RAILS3"})
        def tap_without_resistor(p): self.find(p, "74LVC244PW", _2="OUT_EN_P")["2"] = "OUT_EN"
        def clamp_unwatched(p): self.find(p, "TLV6700DDC", _4="VCL_HI")["4"] = "VFP_T"
        for fault in (test_pin_on_permission, test_pin_bare, test_pin_no_ground, light_drives, light_on_line, fakes_supply, tap_without_resistor, no_strong_clamp, weak_part, clamp_unwatched, supply_on, supply_5v_on, hv_on, second_source, bypass, latch_free, guard_open, controller_enables, no_rest, watches_wrong, no_flag, shared_contact, no_limit, bridge, no_protector, ungated, always_on, no_arm, wrong_contact, wide_limits, loading):
            with self.subTest(fault.__name__):
                self.assertTrue(self.faulty(fault))


@unittest.skipUnless(shutil.which("ngspice"), "needs ngspice")
class Layout(unittest.TestCase):
    def test_saved_reports_are_clean(self):
        for name in ("next-board", *(f"adapters/{n}/{n}" for n in ("breakout", "rs232", "rs485", "can", "onewire", "pmod", "qwiic", "arm"))):
            r = json.loads((NB / f"{name}-drc.json").read_text())
            self.assertEqual([r["unconnected_items"], r["violations"], r["schematic_parity"]], [[], [], []], name)

    def test_marks_and_rows(self):
        """Fiducials for the assembly machine, and each row of lights level with its test pins."""
        at, text = {}, (NB / "next-board.kicad_pcb").read_text(encoding="utf-8")
        for block in text.split("\n\t(footprint ")[1:]:
            x, y = map(float, re.search(r"\n\t\t\(at ([-\d.]+) ([-\d.]+)", block).groups())
            ref, value = (re.search(rf'"{k}" "([^"]*)"', block)[1] for k in ("Reference", "Value"))
            at[ref if ref.startswith("FID") else value] = (x, y)
        big, small = [at[f"FID{k}"] for k in (1, 2, 3)], [at[f"FID{k}"] for k in (4, 5)]
        w, h = 200, max(float(y) for y in re.findall(r"\(end [\d.]+ ([\d.]+)\)", text))
        for x, y in big:                                        # turned half round, no mark falls on another
            self.assertGreater(min(abs(w - x - p) + abs(h - y - q) for p, q in big), 1)
        chip = at["RP2350B"]
        for axis in (0, 1):
            self.assertTrue(min(p[axis] for p in small) < chip[axis] < max(p[axis] for p in small))
        for title, column in zip(("UIO", "UO", "UI", "LINK"), d.LIGHT_GRID):
            x, y = at[f"{title} test"]
            for n, name in enumerate(column):
                self.assertAlmostEqual(at[f"{name} light"][1], y + 2.54 * n, places=2)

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
            self.assertIn("R_IN, R_OUT = 110, 51", text)
            for worse in ("110, 10", "22, 51"):              # too little at the contact, and too little in front of the shifter
                f.write_text(text.replace("R_IN, R_OUT = 110, 51", "R_IN, R_OUT = " + worse), encoding="utf-8")
                self.assertEqual(subprocess.run([sys.executable, str(f), "--check"], capture_output=True).returncode, 1, worse)


@unittest.skipUnless(shutil.which("iverilog"), "needs Icarus Verilog")
class Gateware(unittest.TestCase):
    def run_bench(self, source, guard=None):
        """The routing logic alone, or the guard with the routing logic beside it."""
        with tempfile.TemporaryDirectory() as t:
            files = [Path(t) / "router.v"]
            files[0].write_text(source, encoding="utf-8")
            if guard:
                files.append(Path(t) / "guard.v")
                files[1].write_text(guard, encoding="utf-8")
            bench = NB / f"gateware/test_{'guard' if guard else 'router'}.v"
            subprocess.run(["iverilog", "-g2012", "-I", str(NB / "gateware"), "-o", f"{t}/a", *map(str, files), str(bench)], check=True, capture_output=True)
            return subprocess.run(["vvp", f"{t}/a"], capture_output=True, text=True).stdout

    def test_router(self):
        source = (NB / "gateware/router.v").read_text(encoding="utf-8")
        self.assertTrue(self.run_bench(source).startswith("PASS"))
        for old, new in (("&& !held[1]) set", ") set"), ("trip <= |bad ||", "trip <= 0 &"), ("else if (late[i] != 0) late[i] <= late[i] - 12'd1;", "else late[i] <= 0;"),
                         ("space == SPACE_CLOCKS) alt_ref", "space != 0) alt_ref"), ("(q_uio[g] && out_en) ? va", "q_uio[g] ? va")):
            self.assertIn(old, source)
            self.assertIn("FAIL", self.run_bench(source.replace(old, new)), old)

    def test_guard(self):
        r, g = ((NB / f"gateware/{n}.v").read_text(encoding="utf-8") for n in ("router", "guard"))
        self.assertTrue(self.run_bench(r, g).startswith("PASS"))
        for old, new in ((") != 0 ? CONTACT : NONE;", ") != 0 ? NONE : NONE;"), ("if (timer == HOLD)", "if (1)"), ("(fid != want_f || wid != want_w) ? IDENT", "0 ? IDENT"), ("stranger = !may_f[4] || !may_w[4]", "stranger = !may_w[4]"), ("stranger = !may_f[4] || !may_w[4]", "stranger = !may_f[4]"), ("!prot_n ? PROTECT : (state", "(state"),
                         ("(want & ~live) != 0) ? ABSENT", "0) ? ABSENT"), ("out_en = drive && pwr_ok && window_ok", "out_en = drive"), ("rclk_sig_g <= rclk && !lock", "rclk_sig_g <= rclk"),
                         ("word[14:8] == 7'h5A", "1"), ("(charger && !pd) ? CHARGER", "0 ? CHARGER"), ("(started && !flt_n) ? SUPPLY", "0 ? SUPPLY")):
            self.assertEqual(g.count(old), 1, old)
            self.assertIn("FAIL", self.run_bench(r, g.replace(old, new)), old)


if __name__ == "__main__":
    unittest.main()
