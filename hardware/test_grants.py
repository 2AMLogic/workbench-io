"""Tests of the next board's grant table: what it allows comes from the evidence, and each rule fails when its fault is put in."""
import copy, csv, io, json, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
NB = HERE / "next-board"
sys.path[:0] = [str(NB), str(HERE / "sim")]
import design as d          # noqa: E402
import grants as g          # noqa: E402
import routes               # noqa: E402

# By hand: the programs of each drawn adapter that may be granted
ALLOWED = {
    "Labelled breakout": "uart_tx uart_tx_115200 uart_tx_9600 uart_rx uart_rx_115200 uart_rx_9600 ws2812 sent dshot600 quadrature mdio dht22 sdi12 quad_decode spi_monitor wwvb dcf77 msf pocsag aiken",
    "RS-232": "uart_tx_115200 uart_tx_9600 uart_rx_115200 uart_rx_9600", "RS-485 and RS-422": "modbus_rtu ssi endat", "CAN": "can_2a", "1-Wire": "onewire_master teds microlan",
    "Pmod": "spi_mode0 spi_mode1 spi_mode2 spi_mode3 spi_mode0_burst3 i2s_tx", "Qwiic": "i2c_std i2c_fast i2c_std_sr i2c_std_sr_poll i2c_fast_sr i2c_fast_sr_poll",
    "Arm debug": "swd_probe jtag_probe", "RJ45": "eth_10bt_p eth_10bt_n"}


class Table(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.table = g.entries()
        cls.rows = list(csv.DictReader(io.StringIO(g.table_csv())))

    def test_rules_and_files(self):
        self.assertEqual(g.problems(), [])
        for name, text in g.files().items():
            self.assertEqual((NB / name).read_text(encoding="utf-8"), text, name)

    def test_allowed_programs(self):
        got = {}
        for e in self.table:
            got.setdefault(e["adapter"], set()).add(e["program"])
        self.assertEqual({k: v for k, v in got.items() if k != "Loose wires"}, {k: set(v.split()) for k, v in ALLOWED.items()})
        self.assertEqual(got["Loose wires"], {p for a in ("Labelled breakout", "1-Wire", "Pmod", "Qwiic", "Arm debug") for p in ALLOWED[a].split()})

    def test_everything_else_has_a_reason(self):
        self.assertEqual(len({r["program"] for r in self.rows}), 154)
        for r in self.rows:
            self.assertEqual(r["status"] == "available", r["program"] in ALLOWED.get(r["adapter"], "").split(), r)
            self.assertEqual(bool(r["reason"]), r["status"] == "unavailable", r)
            self.assertEqual(bool(r["entry"]), r["status"] == "available", r)
        why = {(r["program"], r["adapter"]): r["reason"] for r in self.rows}
        self.assertIn("616 words", why["ft12", "RS-232"])
        self.assertIn("1 Mbaud", why["uart_tx", "RS-232"])
        self.assertIn("partial", why["ibutton", "1-Wire"])
        self.assertIn("not drawn", why["nes", "Nintendo"])

    def test_no_supply_without_its_conditions(self):
        for e in self.table:
            self.assertNotIn("VCC_HV", e["supplies"])
            self.assertFalse(e["fast"] and e["wide"])
            if "board" in e["modes"]:
                self.assertGreaterEqual(e["modes"]["board"][0], 25)

    def test_usb_cost_is_never_too_low(self):
        for ma in range(1, 1024):
            self.assertGreaterEqual(g.usb_cost(ma), ma / 0.88)
        self.assertEqual(g.usb_max(), 155)

    def test_largest_loads(self):
        """The figures in grants.csv, by hand: VCC_IO and 5V_SW with the power input, then on USB alone."""
        got = {r["adapter"]: [int(r[f"target_{k}_mA"]) for k in ("VCC_IO", "5V_SW", "VCC_IO_usb", "5V_SW_usb")] for r in self.rows if r["entry"]}
        self.assertEqual(got, {"Labelled breakout": [380, 475, 135, 155], "1-Wire": [378, 0, 133, 0], "Pmod": [380, 0, 135, 0], "Qwiic": [380, 0, 135, 0], "RS-232": [0] * 4, "RS-485 and RS-422": [0] * 4,
                               "CAN": [0] * 4, "Arm debug": [0] * 4, "RJ45": [0] * 4})

    def test_aliases(self):
        """What a broken contact can look like: the numbers in docs/grants.md."""
        codes = {h: {d.code(a): a for a in d.adapters() if a["header"] in (h, "both")} for h in ("fast", "wide")}
        single = {h: sorted(c for c in v if bin(c).count("1") == 1) for h, v in codes.items()}
        self.assertEqual(single, {"fast": [0x01, 0x04, 0x08, 0x10, 0x40], "wide": [0x02, 0x20]})
        for v in codes.values():                                # one contact gives another assigned code only as no adapter at all
            self.assertFalse([1 for a in v for n in range(7) if a ^ 1 << n in v])
        pairs = {h: sum(1 for a in v for b in v if a < b and bin(a ^ b).count("1") == 2) for h, v in codes.items()}
        text = (HERE.parent / "docs/grants.md").read_text(encoding="utf-8")
        self.assertIn(f"{pairs['fast']} pairs of fast codes and {pairs['wide']} pairs of wide codes", text)
        drawn = {c for c, a in codes["fast"].items() if a["set"]}
        got = {frozenset((a, b)) for a in drawn for b in drawn if bin(a ^ b).count("1") == 2}
        self.assertEqual(got, {frozenset(x) for x in ((1, 4), (1, 8), (1, 0x10), (4, 8), (4, 0x10), (8, 0x10), (4, 0x64), (8, 0x38), (0x10, 0x38), (8, 0x58), (0x10, 0x58), (0x38, 0x58))})

    # --- faults in the table

    def fails(self, words, change):
        table = copy.deepcopy(self.table)
        change(table, lambda n: next(e for e in table if e["entry"] == n))
        bad = g.problems(table)
        self.assertTrue(any(words in b for b in bad), bad)

    def test_faults_in_an_entry(self):
        def set_(n, **new): return lambda t, at: at(n).update(new)
        for words, change in (
                ("same number", set_(0x20, entry=0x28)), ("no such number", set_(0x01, entry=0x80)), ("only loose wires", set_(0x01, entry=0xa0)), ("the loader refuses", set_(0x01, words=257)),
                ("no pairing rule", set_(0x01, wide=0x02)), ("not the ID", set_(0x01, fast=0x04)), ("adapters.csv does not allow", set_(0x38, supplies={"VCC_IO", "5V_SW"})),
                ("3.3 V limit differs", set_(0x38, low=False)), ("VCC_HV has 1 contact", set_(0x50, supplies={"VCC_HV"})), ("VCC_HV mode", set_(0x50, modes={"vcc_hv": (0, 0)})), ("no reference mode", set_(0x01, modes={})),
                ("board mode and the VCC_IO", set_(0x48, modes={"board": (33, 33)})), ("needs a supply", set_(0x28, supplies={"VCC_IO"})), ("level 2.4", set_(0x01, modes={"board": (24, 50)})),
                ("level 3.3 to 5.0", set_(0x38, modes={"board": (33, 50)})), ("level 1.1", set_(0x48, modes={"external": (11, 50)})), ("the adapter alone", set_(0x20, load=(140, 0))),
                ("a supply that it does not have", set_(0x48, load=(1, 0))), ("no route", set_(0x01, table={})), ("no route", set_(0x01, table={23: 1})), ("no adapter, so no ID", set_(0x81, supplies={"VCC_IO"}))):
            with self.subTest(words):
                self.fails(words, change)

    def test_bad_assignments(self):
        """Malformed and colliding ID codes."""
        good = d.adapters()
        self.addCleanup(setattr, d, "adapters", d.adapters)
        for name, change, words in (("CAN", "2", "share code"), ("CAN", "2 3", "odd number"), ("CAN", "7", "odd number"), ("CAN", "3 3 3", "odd number"), ("Pmod", "5", "three grounded contacts"), ("RS-232", "5", "share code")):
            with self.subTest(change):
                rows = [dict(r) for r in good]
                next(r for r in rows if r["adapter"] == name)["grounded"] = change
                d.adapters = lambda rows=rows: rows
                self.assertTrue(any(words in b for b in g.problems()), g.problems())

    def test_numbers_follow_the_evidence(self):
        good = g.NUMBERS
        self.addCleanup(setattr, g, "NUMBERS", good)
        for adapter, names, words in (("RS-232", "uart_tx", "numbered, but unavailable: 1 Mbaud"), ("RS-232", "ft12", "numbered, but unavailable: 616"), ("1-Wire", "onewire_master teds microlan ibutton", "contacts are partial"),
                                      ("CAN", "nes", "no such path"), ("Arm debug", "swd_probe", "has no number")):
            with self.subTest(names):
                g.NUMBERS = good | {adapter: (good[adapter][0], names)}
                self.assertTrue(any(words in b for b in g.problems()), g.problems())

    def test_a_map_that_loses_its_evidence_ends_the_grant(self):
        maps = json.loads(g.contact_maps.MAPS.read_text(encoding="utf-8"))
        self.addCleanup(setattr, g.contact_maps, "MAPS", g.contact_maps.MAPS)
        with tempfile.TemporaryDirectory() as t:
            g.contact_maps.MAPS = Path(t) / "maps.json"
            for key, value in (("contacts", "partial"), ("electrical", "blocked")):
                new = copy.deepcopy(maps)
                new["programs"]["can_2a.asm"]["primary"][key] = value
                g.contact_maps.MAPS.write_text(json.dumps(new), encoding="utf-8")
                self.assertTrue(any("can_2a" in b and "unavailable" in b for b in g.problems()), key)


@unittest.skipUnless(shutil.which("iverilog"), "needs Icarus Verilog")
class Simulation(unittest.TestCase):
    def run_(self, files, **new):
        """Output of a bench. files: Verilog sources by name. new: changed headers by stem."""
        with tempfile.TemporaryDirectory() as t:
            for name, text in {**{n: (NB / "gateware" / n).read_text(encoding="utf-8") for n in ("grants.vh", "routes.vh")}, **files, **{f"{k}.vh": v for k, v in new.items()}}.items():
                (Path(t) / name).write_text(text, encoding="utf-8")
            subprocess.run(["iverilog", "-g2012", "-I", t, "-o", f"{t}/a", *(f"{t}/{n}" for n in files)], check=True, capture_output=True)
            return subprocess.run(["vvp", f"{t}/a"], capture_output=True, text=True).stdout

    def guard(self, source=None):
        text = lambda n: (NB / "gateware" / n).read_text(encoding="utf-8")
        return self.run_({"guard.v": source or text("guard.v"), "test_grants.v": text("test_grants.v")})

    def test_guard_table(self):
        out = self.guard()
        self.assertIn("PASS", out); self.assertNotIn("FAIL", out)

    def test_guard_faults_are_found(self):
        source = (NB / "gateware/guard.v").read_text(encoding="utf-8")
        for old, new in (("e_f == r_f && ", ""), ("&& e_w == r_w ", ""), (" && word[35:32] == 0", ""), (" && e_modes[r_mode]", ""), ("(!r_s[1] || e_may5)", "1"), ("(r_s[1] || !e_need5)", "1"),
                         (": r_s == 3'b000;", ": 1;"), ("r_level >= e_blo && ", ""), ("&& r_level <= e_bhi", ""), ("r_level >= e_elo && ", ""), ("n_io <= IO_MAX && ", ""), ("n_5v <= V5_MAX && ", ""),
                         (" && n_io + n_5v <= SHARED_MAX", ""), ("(pd || n_usb <= USB_MAX)", "1"), ("(e_feedio || r_io == 0) && ", ""), ("(r_s[1] && e_feed5)", "1"), ("r_io + e_io", "r_io"), ("r_serial != next ? STALE :", ""),
                         ("if (r_serial == next) last <= next;", "last <= next;"), (" || moved) ? IDENT", ") ? IDENT"), ("!seen_ok ? IDENT :", ""), ("known && fid == r_f", "fid == r_f"),
                         ("IDLE, FAULT: begin", "FAULT: if (known && fid == want_f && wid == want_w) state <= BIASED; else if (commit) state <= IDLE;\n            IDLE: begin")):
            with self.subTest(old):
                self.assertEqual(source.count(old), 1)
                self.assertIn("FAIL", self.guard(source.replace(old, new)))

    def bench(self):
        """Each entry with each route, and each route with one setting changed, all with a correct seal."""
        made = {(r["program"], r["adapter"]): t | ({21: 1} if r["adapter"] == "RS-232" else {}) for r, t, _ in routes.routes() if t}
        own = {}
        for adapter, names in ALLOWED.items():
            for p in names.split():
                n = g.NUMBERS[adapter][0] + g.NUMBERS[adapter][1].split().index(p)
                own[n] = made[p, adapter]
                if adapter in ("Labelled breakout", "1-Wire", "Pmod", "Qwiic", "Arm debug"):
                    own[n | 0x80] = made[p, adapter]
        kinds = []
        for t in own.values():
            if t not in kinds:
                kinds.append(t)
        v = ["`timescale 1ns/1ps", "module test; reg clk = 0; always #31.25 clk = !clk; integer bad = 0, j, n; reg [7:0] a, b; wire go; wire [7:0] x1, x2, x3, x4, q1, q2; wire [3:0] w1, w2, w3; wire p1, p2, p3, p4;",
             "router r(clk, 1'b0, 1'b0, go, 8'h00, 8'hff, x1, x2, x3, q1, x4, q2, 8'h00, w1, w2, w3, 4'h0, p1, p2, p3, 1'b0, 1'b0, p4, 1'b1);",
             "task clear; for (j = 0; j < 64; j = j + 1) r.set[j] = (j >= 24 && j < 40) ? 8'h1f : 8'h00; endtask",
             "task expect_(input yes, input [8*40:1] t); begin a = 0; b = 0; for (j = 0; j < 62; j = j + 1) begin a = a + r.set[j]; b = b + a; end r.set[62] = a; r.set[63] = b; @(negedge clk) r.at = 0; r.s1 = 0; r.s2 = 0; r.fits = 1;",
             'repeat (70) @(negedge clk); if (go !== yes) begin bad = bad + 1; $display("FAIL %0s: entry %h", t, r.set[23]); if (bad == 20) $finish; end end endtask', "initial begin repeat (20) @(negedge clk);"]
        count = 0
        for i, t in enumerate(kinds):
            load = "clear; " + " ".join(f"r.set[{k}] = {x};" for k, x in t.items())
            v.append(load)
            for n in [*own, 0, 0x15, 0x7e, 0x80, 0xa0, 0xa8, 0xd0, 0xd8, 0xff]:
                v.append(f'r.set[23] = {n}; expect_({int(own.get(n) == t)}, "route {i}");')
                count += own.get(n) == t
            n = next(k for k, x in own.items() if x == t)
            v.append(f'r.set[23] = {n}; for (n = 0; n < 496; n = n + 1) if (n / 8 != 23) begin r.set[n / 8] = r.set[n / 8] ^ (1 << n % 8); expect_(0, "one bit changed"); r.set[n / 8] = r.set[n / 8] ^ (1 << n % 8); end expect_(1, "restored");')
        self.assertEqual((count, len(own)), (84, 84))
        return "\n".join(v + ['if (bad == 0) $display("PASS"); $finish; end endmodule']) + "\n"

    def test_router_table(self):
        source, bench = (NB / "gateware/router.v").read_text(encoding="utf-8"), self.bench()
        self.assertTrue(self.run_({"router.v": source, "bench.v": bench}).startswith("PASS"))
        vh = (NB / "gateware/routes.vh").read_text(encoding="utf-8")
        for old, new in (("&& value == right", "&& value[7:6] == right[7:6]"), ("&& value == right", "&& value[5:0] == right[5:0]"), ("8'h28: kind = 6'd13", "8'h28: kind = 6'd12")):
            with self.subTest(new):
                self.assertEqual(vh.count(old), 1)
                out = self.run_({"router.v": source, "bench.v": bench}, routes=vh.replace(old, new))
                self.assertIn("FAIL", out)


if __name__ == "__main__":
    unittest.main()
