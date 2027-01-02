"""Tests of the contact maps: the saved map passes, and the check exits with 1 for each fault that is put in."""
import contextlib, copy, io, json, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
NB = HERE / "next-board"
sys.path.insert(0, str(NB))
import contact_maps as cm   # noqa: E402

CLI = [sys.executable, str(NB / "contact_maps.py"), "--check"]
GOOD = cm.load(cm.MAPS.read_text(encoding="utf-8"))


def primary(m, name):
    return m["programs"][name]["primary"]


class Reading(unittest.TestCase):
    def test_duplicate_keys_are_refused(self):
        with self.assertRaisesRegex(cm.Bad, "duplicate key ws2812.asm"):
            cm.load('{"programs": {"ws2812.asm": {}, "ws2812.asm": {}}}')

    def test_scope(self):
        drawn, planned = cm.scope()
        self.assertEqual([len(drawn), len(planned), len(cm.inventory()[1])], [52, 102, 154])
        self.assertEqual({cm.norm(k) for k in GOOD["programs"]}, set(drawn))
        self.assertEqual(sum(len(e.get("alternatives", [])) for e in GOOD["programs"].values()), 6)

    def test_refusals_are_kept(self):
        refused = {k: p["words"] for k, e in GOOD["programs"].items() if (p := e["primary"])["disposition"] == "refused"}
        self.assertEqual(refused, {"wiegand26": 453, "wiegand34": 598, "biss_c": 399, "nmea0183": 991, "ax25": 919, "track2": 522, "bacnet": 299, "ft12": 616})


@unittest.skipUnless(shutil.which("kicad-cli"), "needs kicad-cli")
class Maps(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.boards = cm.netlists(GOOD)

    def run_main(self, maps, boards=None, table=None):
        """(exit status, output) of contact_maps.py --check, with the exported netlists kept from setUpClass."""
        saved = cm.netlists, cm.drawings
        cm.netlists, cm.drawings = (lambda _: boards or self.boards), (lambda: [])
        self.addCleanup(lambda: (setattr(cm, "netlists", saved[0]), setattr(cm, "drawings", saved[1])))
        with tempfile.TemporaryDirectory() as t, contextlib.redirect_stdout(io.StringIO()) as out:
            f = Path(t) / "maps.json"
            f.write_text(maps if isinstance(maps, str) else json.dumps(maps, ensure_ascii=False), encoding="utf-8")
            args = ["--check", "--maps", str(f)]
            if table is not None:
                (Path(t) / "maps.csv").write_text(table, encoding="utf-8")
                args += ["--table", f"{t}/maps.csv"]
            return cm.main(args), out.getvalue()

    def refused(self, change, message):
        m = copy.deepcopy(GOOD)
        change(m)
        status, out = self.run_main(m)
        self.assertEqual(status, 1, out)
        self.assertIn(message, out)

    def test_saved_map_passes(self):
        r = subprocess.run(CLI, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("52 programs, 58 paths: 50 available, 8 refused", r.stdout)

    def test_suffix_is_optional(self):
        m = copy.deepcopy(GOOD)
        m["programs"] = {cm.norm(k): v for k, v in m["programs"].items()}
        self.assertEqual(self.run_main(m)[0], 0)

    def test_bad_keys(self):
        def missing(m): del m["programs"]["bacnet"]
        def unknown(m): m["programs"]["uart_txx"] = m["programs"]["uart_tx.asm"]
        def planned(m): m["programs"]["lin"] = m["programs"]["sent"]
        def twice(m): m["programs"]["uart_tx"] = m["programs"]["uart_tx.asm"]
        for change, message in ((missing, "missing key bacnet"), (unknown, "unknown key uart_txx"), (planned, "lin: out of scope"), (twice, "duplicate key uart_tx")):
            with self.subTest(change.__name__):
                self.refused(change, message)
        text = cm.MAPS.read_text(encoding="utf-8")
        line = '    "sent": {\n'
        status, out = self.run_main(text.replace(line, '    "sent": {},\n' + line, 1))
        self.assertEqual((status, out.strip()), (1, "duplicate key sent"))

    def test_bad_alternatives(self):
        def undeclared(m): m["programs"]["sent"]["alternatives"] = [copy.deepcopy(primary(m, "ft12"))]
        def dropped(m): del m["programs"]["uart_rx.asm"]["alternatives"]
        def doubled(m): m["programs"]["uart_rx.asm"]["alternatives"] *= 2
        def swapped(m): primary(m, "ft12")["adapter"] = "Labelled breakout"
        for change, message in ((undeclared, "sent: undeclared alternative RS-232"), (dropped, "uart_rx.asm: missing alternative RS-232"), (doubled, "is there twice"),
                                (swapped, "the primary adapter is RS-232")):
            with self.subTest(change.__name__):
                self.refused(change, message)

    def test_missing_fields(self):
        for field in ("extent", "equipment", "sources", "contacts", "electrical", "disposition"):
            with self.subTest(field):
                self.refused(lambda m: primary(m, "can_2a.asm").pop(field), f"{field} is missing")
        for field in ("polarity", "release", "name", "direction", "drive"):
            with self.subTest(field):
                self.refused(lambda m: m["bindings"]["can"][0].pop(field), f"{field} is missing")
        self.refused(lambda m: m["adapters"]["Pmod"].pop("returns"), "Pmod: returns is missing")
        self.refused(lambda m: m["adapters"]["Pmod"]["connectors"]["J2"].pop("view"), "needs a name and a mating view")
        self.refused(lambda m: m["sources"]["tcan1044v"].pop("revision"), "source tcan1044v: revision is missing")
        self.refused(lambda m: primary(m, "bacnet").pop("missing"), "lists what is missing")
        self.refused(lambda m: primary(m, "eth_10bt_p.asm").pop("with"), "needs the other half of the pair")

    def test_wrong_contacts(self):
        """Each fault is a number or a role that looks right."""
        ch = lambda m, a, pin: m["adapters"][a]["channels"][pin]
        def transmit_on_receive(m): ch(m, "RS-232", "W0")["targets"] = {"J2.2": "+"}; ch(m, "RS-232", "W1")["targets"] = {"J2.3": "+"}
        def rts_is_cts(m): ch(m, "RS-232", "W2")["targets"] = {"J2.8": "+"}
        def pair_swapped(m): ch(m, "RS-485 and RS-422", "UO0")["targets"] = {"J4.1": "-", "J4.2": "+"}
        def can_swapped(m): ch(m, "CAN", "UO0")["targets"].update({"J2.7": "+", "J2.2": "-"})
        def pmod_pad(m): ch(m, "Pmod", "UIO0")["targets"] = {"J2.11": "+"}
        def pmod_numbering(m): m["adapters"]["Pmod"]["connectors"]["J2"]["pads"]["1"] = "1"
        def qwiic_swapped(m): c = m["adapters"]["Qwiic"]["channels"]; c["UIO2"]["targets"], c["UIO3"]["targets"] = c["UIO3"]["targets"], c["UIO2"]["targets"]
        def header(m): ch(m, "CAN", "UI0")["contact"] = 30
        def one_terminal_missing(m): del ch(m, "Labelled breakout", "UO0")["targets"]["J5.4"]
        def other_enable(m): ch(m, "RS-485 and RS-422", "UO1")["controls"] = {"U2.3": "driver enable"}
        def cable_pair(m): ch(m, "RJ45", "TXP")["targets"] = {"J9.3": "+"}
        def ground(m): m["adapters"]["CAN"]["returns"].remove("J2.3"); m["adapters"]["CAN"]["returns"].append("J2.6")
        def supply(m): m["adapters"]["1-Wire"]["rails"]["VCC_IO"]["targets"] = ["J3.3"]
        def pull(m): m["adapters"]["1-Wire"]["pulls"]["UIO0"] = ["2.2k", "VCC_IO"]
        def termination(m): m["adapters"]["CAN"]["termination"] = []
        for fault in (transmit_on_receive, rts_is_cts, pair_swapped, can_swapped, pmod_pad, pmod_numbering, qwiic_swapped, header, one_terminal_missing, other_enable, cable_pair, ground, supply, pull, termination):
            with self.subTest(fault.__name__):
                self.refused(fault, "schematic" if fault in (transmit_on_receive, rts_is_cts, pair_swapped, can_swapped, pmod_pad, qwiic_swapped, one_terminal_missing, cable_pair) else ": ")

    def test_wrong_directions_and_routing(self):
        b = lambda m, name, k: m["bindings"][name][k]
        def miso_out(m): b(m, "spi", 2).update(direction="out", drive="push-pull")
        def channel(m): m["adapters"]["CAN"]["channels"]["UI0"]["direction"] = "out"
        def board_input(m): b(m, "modbus", 0)["pin"] = "UI1"           # the other receiver, with the emulator's own number
        def not_inverted(m): del b(m, "rs232_tx", 0)["inverted"]
        def no_enable(m): del m["bindings"]["modbus"][2]
        def other_words(m): primary(m, "ft12")["words"] = 256
        def allowed(m): primary(m, "ft12")["disposition"] = "available"
        for fault, message in ((miso_out, "direction out, and docs/protocols.md has in"), (channel, "channel UI0: direction out, and the schematic has in"), (board_input, "routing differs from routes.py"),
                               (not_inverted, "routing differs from routes.py"), (no_enable, "which enables this driver"), (other_words, "the inventory has 616"), (allowed, "does not fit 616 words")):
            with self.subTest(fault.__name__):
                self.refused(fault, message)

    def test_changed_drawings_are_found(self):
        def swap(folder, ref, a, b):
            boards = copy.deepcopy(self.boards)
            pins = boards[folder][ref][1]
            pins[a], pins[b] = pins[b], pins[a]
            return boards
        for name, boards in (("RS-485 terminals", swap("rs485", "J4", "1", "2")), ("RS-485 receiver off", swap("rs485", "U1", "2", "8")), ("Pmod socket", swap("pmod", "J2", "11", "9")), ("jack", swap("", "J9", "1", "2")),
                             ("wide switch", swap("", self.switch(), "2", "8")), ("adapter's header", swap("can", "J1", "29", "30"))):
            with self.subTest(name):
                self.assertEqual(self.run_main(GOOD, boards)[0], 1)

    def switch(self):
        return next(r for r, (v, p) in self.boards[""].items() if v == "TMUX7219DGK" and p["6"] == "WD_SEL2")

    def test_old_table_is_found(self):
        old = cm.TABLE.read_text(encoding="utf-8").replace("fast 17", "fast 18", 1)
        status, out = self.run_main(GOOD, table=old)
        self.assertEqual(status, 1)
        self.assertIn("contact-maps.csv is out of date", out)
        text = cm.DOC.read_text(encoding="utf-8")
        self.assertEqual(cm.stale(GOOD, cm.TABLE.read_text(encoding="utf-8"), text), [])
        self.assertTrue(cm.stale(GOOD, cm.TABLE.read_text(encoding="utf-8"), text.replace("fast 17", "fast 18", 1)))

    def test_exit_status_of_the_program(self):
        m = copy.deepcopy(GOOD)
        m["adapters"]["CAN"]["channels"]["UI0"]["contact"] = 30
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "maps.json"
            f.write_text(json.dumps(m), encoding="utf-8")
            r = subprocess.run([*CLI, "--maps", str(f)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("header contact 30 carries UI1", r.stdout)


if __name__ == "__main__":
    unittest.main()
