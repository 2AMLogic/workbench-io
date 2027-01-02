"""Tests of the contact maps: the saved map passes, and the check exits with 1 for each fault that is put in."""
import contextlib, copy, csv, io, json, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
NB = HERE / "next-board"
sys.path.insert(0, str(NB))
import contact_maps as cm   # noqa: E402

CLI = [sys.executable, str(NB / "contact_maps.py"), "--check"]
GOOD = cm.load(cm.MAPS.read_text(encoding="utf-8"))
GROUPS = {
    "PC keyboard and mouse": "ps2_device ibm_xt ibm_at",
    "Nintendo": "nes snes n64_joybus gamecube wii_nunchuk",
    "9-pin controllers and mice": "atari_joystick atari_paddles genesis3 genesis6 amiga_mouse atari_st_mouse",
    "Other consoles": "saturn dreamcast_maple playstation pc_engine neo_geo three_do",
    "PC game port": "pc_gameport",
    "Link cables": "gameboy gameboy_color ti_link",
    "Vintage keyboards": "adb sun_type4 lk201 amiga_keyboard mac_m0110",
    "Commodore": "commodore_iec datasette",
}


def primary(m, name):
    return m["programs"][name]["primary"]


class Reading(unittest.TestCase):
    def test_duplicate_keys_are_refused(self):
        with self.assertRaisesRegex(cm.Bad, "duplicate key ws2812.asm"):
            cm.load('{"programs": {"ws2812.asm": {}, "ws2812.asm": {}}}')

    def test_scope(self):
        drawn, planned = cm.scope()
        self.assertEqual([len(drawn), len(planned), len(cm.inventory()[1])], [52, 102, 154])
        batch = {k: group for group, keys in GROUPS.items() for k in keys.split()}
        self.assertEqual({k: a["adapter"] for k, a in cm.batch().items()}, batch)
        self.assertEqual(len(planned.keys() - batch.keys()), 71)
        given = {cm.norm(k): e for k, e in GOOD["programs"].items()}
        self.assertEqual(set(given), drawn.keys() | batch.keys())
        self.assertEqual(sum(len(given[k].get("alternatives", [])) for k in drawn), 6)
        self.assertEqual({k: [p["variant"] for p in given[k]["alternatives"]] for k in batch if "alternatives" in given[k]},
                         {"pc_engine": ["TurboGrafx-16"], "amiga_keyboard": ["Amiga A4000"]})
        self.assertIn("| Total | 31 | 27 | 4 | 28 | 3 |", cm.batch_report(GOOD))

    def test_refusals_are_kept(self):
        refused = {k: p["words"] for k, e in GOOD["programs"].items() if (p := e["primary"])["disposition"] == "refused"}
        self.assertEqual(refused, {"wiegand26": 453, "wiegand34": 598, "biss_c": 399, "nmea0183": 991, "ax25": 919, "track2": 522, "bacnet": 299, "ft12": 616,
                                   "ibm_at": 425, "dreamcast_maple": 302, "playstation": 603, "datasette": 374})

    def test_pending_routes_are_unique_and_empty(self):
        with (NB / "routes.csv").open(encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        ps2 = next(r for r in rows if r["program"] == "ps2_device")
        ps2["program"] += ".asm"
        args = cm.batch(), cm.inventory()[1], cm.routes.signals()
        self.assertEqual(cm.check_batch_routes(*args, rows), [])
        self.assertIn("ps2_device", cm.check_batch_routes(*args, rows + [ps2])[0])
        ps2["route"] = "UIO2→UIO2"
        self.assertIn("ps2_device", cm.check_batch_routes(*args, rows)[0])

    def test_lamp_mask_and_serial_driver_are_separate(self):
        rows = [r for r in cm.rows(GOOD) if r["program"] == "lk201"]
        self.assertEqual({(r["signal"], r["direction"], r["header_contact"], r["target_contacts"]) for r in rows},
                         {(f"UI{i}", "in", f"fast {29 + i}", f"J3.{i + 1}+") for i in range(4)} | {("UO0", "out", "fast 17", "J2.1-")})
        self.assertTrue(all(r["contacts"] == "unavailable" and "RS-423" in r["reason"] for r in rows))

    @unittest.skipUnless(shutil.which("iverilog") and shutil.which("vvp"), "needs Icarus Verilog")
    def test_proposed_settings_in_router(self):
        # Exercise the pin logic in the route bench only. These have no deployed settings in routes.csv.
        modes, cases = cm.routes.programs(), []
        for key, entry in GOOD["programs"].items():
            for path in (entry["primary"], *entry.get("alternatives", [])):
                if path["contacts"] == "proposed" and path["disposition"] == "available":
                    _, pads = modes[cm.norm(key)]
                    table, flows = cm.routes.settings(pads, cm.where(cm.signals(GOOD, path)))
                    cases.append(({"program": key, "adapter": path["variant"], "status": "routed"}, table, flows))
        self.assertEqual(len(cases), 28)
        result = cm.routes.simulate(cases)
        self.assertTrue(result.startswith("PASS"), result)

    def test_timing_sources_point_to_the_program(self):
        for key, entry in GOOD["programs"].items():
            if not key.startswith(("uart_", "spi_mode")):
                continue
            file = cm.inventory()[1][cm.norm(key)][0]
            suffix = f"/{GOOD['inventory']}/firmware/asm/{file}"
            for path in (entry["primary"], *entry.get("alternatives", [])):
                with self.subTest(program=key, adapter=path["adapter"]):
                    self.assertTrue(any(GOOD["sources"][s]["url"].endswith(suffix) for s in path["sources"]))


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
        self.assertIn("83 programs, 91 paths: 79 fit the loader, 12 refused", r.stdout)
        self.assertIn("56 traced, 2 partial, 30 proposed, 3 unavailable", r.stdout)

    def test_suffix_is_optional(self):
        m = copy.deepcopy(GOOD)
        m["programs"] = {cm.norm(k): v for k, v in m["programs"].items()}
        for name in ("eth_10bt_p", "eth_10bt_n"):
            p = primary(m, name)
            p["with"] = cm.norm(p["with"])
        self.assertEqual(self.run_main(m)[0], 0)

    def test_ethernet_requires_the_opposite_program(self):
        def self_pair(m):
            for name in ("eth_10bt_p.asm", "eth_10bt_n.asm"):
                primary(m, name)["with"] = cm.norm(name)
        self.refused(self_pair, "needs the other half of the pair")

    def test_jack_pads_are_not_cable_contacts(self):
        def cable_ground(m): m["adapters"]["RJ45"]["returns"][0] = "J9.8"
        def cable_tap(m): m["adapters"]["RJ45"]["rails"]["TX_CT"]["targets"] = ["J9.4"]
        def cable_open(m): m["adapters"]["RJ45"]["open"][0] = "J9.3"
        for change in (cable_ground, cable_tap, cable_open):
            with self.subTest(change.__name__):
                self.refused(change, "no pad mapping")
        self.refused(lambda m: m["adapters"]["RJ45"]["channels"]["TXP"].update(targets={"J9:1": "+"}), "give mating contacts")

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

    def test_planned_coverage(self):
        def missing(m): del m["programs"]["nes"]
        def twice(m): m["programs"]["ps2_device"] = m["programs"]["ps2_device.asm"]
        def undeclared(m): m["programs"]["nes"]["alternatives"] = [primary(m, "snes")]
        def dropped(m): del m["programs"]["pc_engine"]["alternatives"]
        def other(m): primary(m, "nes")["variant"] = "SNES pad"
        for change, message in ((missing, "missing key nes"), (twice, "duplicate key ps2_device"), (undeclared, "nes: undeclared alternative"),
                                (dropped, "missing alternative TurboGrafx-16"), (other, "variant SNES pad is for snes")):
            with self.subTest(change.__name__):
                self.refused(change, message)

    def test_proposed_contacts(self):
        def channel(m): return m["variants"]["NES pad"]["channels"]["UO0"]
        def wrong_contact(m): channel(m)["contact"] = 16
        def reversed(m): m["bindings"]["shift_pad"][0].update(direction="in", drive="input")
        def bidirectional(m): m["variants"]["XT Type 2"]["channels"]["UIO0"]["direction"] = "both"
        def wrong_target(m): channel(m)["targets"] = {"J2.3": "+"}
        def no_evidence(m): del m["variants"]["NES pad"]["connectors"]["J2"]["source"]
        def wrong_id(m): m["variants"]["NES pad"]["grounded"] = [41]
        def missing_group(m): del primary(m, "nes")["adapter"]
        def wrong_bank(m): m["variants"]["LK201 lamps"]["header"] = "wide"
        def supply(m): m["variants"]["NES pad"]["rails"]["VCC_IO"]["targets"] = ["J2.7"]
        def status(m): primary(m, "nes")["contacts"] = "traced"
        def no_blocker(m): del primary(m, "lk201")["missing"]
        def no_input(m): del m["bindings"]["lk201"][1]
        for change, message in ((wrong_contact, "invalid fast header contact 16"), (reversed, "docs/protocols.md has out"),
                                (bidirectional, "direction in, and channel UIO0 is both"), (wrong_target, "J2.3 is not CLK"),
                                (no_evidence, "needs connector evidence"), (wrong_id, "grounded ID"),
                                (supply, "describe use and mating contacts"), (status, "proposed or unavailable"),
                                (missing_group, "adapter is missing"), (wrong_bank, "expected a fast-only allocation"),
                                (no_blocker, "lists what is missing"), (no_input, "signal UI1 is not in the map")):
            with self.subTest(change.__name__):
                self.refused(change, message)

        old = cm.TABLE.read_text(encoding="utf-8").replace("NES pad", "SNES pad", 1)
        status, out = self.run_main(GOOD, table=old)
        self.assertEqual(status, 1)
        self.assertIn("contact-maps.csv is out of date", out)

    def test_missing_fields(self):
        for field in ("extent", "equipment", "sources", "contacts", "electrical", "disposition"):
            with self.subTest(field):
                self.refused(lambda m: primary(m, "can_2a.asm").pop(field), f"{field} is missing")
        for field in ("polarity", "release", "name", "direction", "drive", "pin"):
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

    def test_required_rails_and_driver_enables(self):
        def no_rails(m): m["adapters"]["CAN"]["rails"].clear()
        def no_supply(m): del m["adapters"]["CAN"]["rails"]["5V_SW"]["supply"]
        def missing_pin(m): m["adapters"]["CAN"]["rails"]["VCC_IO"]["header"].remove(49)
        def no_enable(m): del m["adapters"]["RS-485 and RS-422"]["channels"]["UO0"]["enable"]
        def no_pair_two(m): del m["adapters"]["RS-485 and RS-422"]["channels"]["UO2"]["enable"]
        def no_control(m): del m["adapters"]["RS-485 and RS-422"]["channels"]["UO1"]["controls"]
        def traced(m):
            no_enable(m)
            p = primary(m, "bacnet")
            p["contacts"] = "traced"
            del p["missing"]
        for change, message in ((no_rails, "CAN: rails"), (no_supply, "5V_SW: supply"), (missing_pin, "VCC_IO: header"),
                                (no_enable, "UO0: enable"), (no_pair_two, "UO2: enable"), (no_control, "UO1 must control U1.3"), (traced, "UO0: enable")):
            with self.subTest(change.__name__):
                self.refused(change, message)

    def test_proposed_drive_is_checked_before_generating_tables(self):
        self.refused(lambda m: m["bindings"]["wiegand"][0].update(drive="push-pull"), "wiegand26, primary: routing differs from routes.py")
        self.refused(lambda m: m["bindings"]["track2"][0].update(drive="open-drain"), "track2, primary: routing differs from routes.py")
        self.refused(lambda m: m["bindings"]["track2"][0].update(drive="unknown"), "unknown drive")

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

    def test_driver_enables_and_series_resistors(self):
        def disabled(p): p["U109"][1].update(dict.fromkeys(("1", "4", "10", "13"), "5V_IO"))
        def one_disabled(p): p["U109"][1]["10"] = "5V_IO"
        def missing_branch(p): del p["R363"]
        def wrong_value(p): p["R366"][0] = "787"
        def doubled_branch(p): p["R365"][1]["1"] = "TXN_B"
        def no_inverter(p): p["Q12"][1]["1"] = "GND"
        def latch_off(p): p["U36"][1]["13"] = "+3V3"
        def no_reference(p): p["U49"][1]["4"] = "GND"
        def inputs_off(p): next(pins for v, pins in p.values() if v == "SN74LXC8T245PW")["22"] = "+3V3"
        def rts_off(p): p[self.switch()][1]["5"] = "GND"
        def rts_wrong_gate(p): p["U30"][1]["6"] = "WD_EN_Q0"
        for fault, message in ((disabled, "TX_EN_N"), (one_disabled, "TX_EN_N"), (missing_branch, "78.7"), (wrong_value, "78.7"),
                               (doubled_branch, "78.7"), (no_inverter, "TX_EN_N"), (latch_off, "TX_EN"), (no_reference, "external VREF"),
                               (inputs_off, "input shifter"), (rts_off, "WD_EN2"), (rts_wrong_gate, "WD_EN2")):
            with self.subTest(fault.__name__):
                boards = copy.deepcopy(self.boards)
                fault(boards[""])
                status, out = self.run_main(GOOD, boards)
                self.assertEqual(status, 1, out)
                self.assertIn(message, out)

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
