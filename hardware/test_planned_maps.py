"""Tests of the contact proposals: each saved batch passes, and the check exits with 1 for each fault that is put in."""
import contextlib, copy, io, json, math, re, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "next-board"))
import contact_maps as cm, planned_maps as pm, routes   # noqa: E402

PARALLEL_KEYS = "gpib centronics epp hub75 sd_1bit iso7816 mfm disk_ii c1541 fm ibm3270 ibm5250 camac".split()
PARALLEL_REFUSED = {"sd_1bit": 704, "disk_ii": 363, "c1541": 945, "fm": 423}
# Even contacts of the TEAC 3.5-inch ribbon (Table 1-2), as the read build uses them: drive select 0 and motor on are grounded on the adapter
TEAC = {2: "open", 4: "open", 6: "open", 8: "open", 10: "GND", 12: "open", 14: "open", 16: "GND", 18: "open", 20: "open", 22: "open", 24: "open", 26: "open", 28: "open",
        30: "READ DATA", 32: "open", 34: "open"}
RIBBON = "|".join("GND" if n % 2 else TEAC[n] for n in range(1, 35))
TEXT = pm.files("field")[0].read_text(encoding="utf-8")
GOOD = cm.load(TEXT)
KEYS = """lin lin_sync psi5 vpw pwm kline dmx512_tx.asm dmx512_rx.asm midi_tx.asm dali_master.asm knx mbus opentherm ebus
          io_link hpil spacewire hart x10 profibus""".split()
# Each contact in order, from the documents in field.json's sources. Kept apart from the map, so that a wrong copy there shows up
STANDARD = {("DMX", "J2"): "GND|Data 1 out-|Data 1 out+|open|open",                 # ANSI E1.11, Table 3
            ("DMX", "J3"): "GND|Data 1 in-|Data 1 in+|open|open",
            ("MIDI", "J2"): "open|GND|open|5V_SW|current sink",                     # CA-033, Figure 1
            ("IO-Link, fast header", "J2"): "L+|open|GND|C/Q|open",                 # IO-Link 1.1.4, Table 12, port class A
            ("SpaceWire", "J2"): "Din+|Sin+|GND|Sout-|Dout-|Din-|Sin-|Sout+|Dout+"}  # ECSS-E-ST-50-12C Rev.1, Table 5-7
REFUSED = {"lin": 333, "vpw": 455, "pwm": 499, "kline": 275, "opentherm": 567, "hart": 282, "x10": 494}


class _Batch:
    """Helpers for one saved batch: its name in planned_maps.BATCHES, its keys and its refusals."""
    BATCH, KEYS, REFUSED = "field", KEYS, REFUSED

    @classmethod
    def setUpClass(cls):
        cls.GOOD = cm.load(pm.files(cls.BATCH)[0].read_text(encoding="utf-8"))

    def faults(self, change=None, text=None):
        """Problems of the saved map after change(map)."""
        m = copy.deepcopy(self.GOOD)
        if change:
            change(m)
        with mock.patch.object(pm, "simulate", lambda _: None):
            return pm.run(self.BATCH, maps=text or json.dumps(m, ensure_ascii=False))[0]

    def refused(self, change, message, text=None):
        self.assertRegex("\n".join(self.faults(change, text)), message)

    def path(self, name, label="primary", **new):
        def change(m):
            e = m["programs"][name]
            (e["primary"] if label == "primary" else e["alternatives"][0]).update(new)
        return change


class Batch(_Batch, unittest.TestCase):
    def test_saved_batch_passes(self):
        bad, lines = pm.run("field")
        self.assertEqual(bad, [])
        self.assertIn("20 of 20 planned programs, 2 alternatives", lines[0])
        self.assertIn("13 waiting, 7 refused. 0 traced, 0 routed. 82 planned programs are outside", lines[0])
        self.assertRegex(lines[1], "^(PASS: 17 proposed settings|skipped)")

    def test_keys_and_refusals(self):
        self.assertEqual(sorted(GOOD["programs"]), sorted(KEYS))
        self.assertEqual({k: e["primary"]["words"] for k, e in GOOD["programs"].items() if e["primary"]["disposition"] == "refused"}, REFUSED)

    def test_wrong_keys(self):
        entry = GOOD["programs"]["knx"]
        self.refused(lambda m: m["programs"].pop("knx"), "missing key knx")
        self.refused(lambda m: m["programs"].update(nothing=entry), "unknown key nothing")
        self.refused(lambda m: m["programs"].update({"ws2812.asm": entry}), "extra key ws2812.asm: Labelled breakout is drawn")
        other = next(p for p in cm.scope()[1] if p not in pm.members("field"))
        self.refused(lambda m: m["programs"].update({other: entry}), f"extra key {other}: .* is outside this batch")
        self.refused(lambda m: m["programs"].update({"knx.asm": entry}), "duplicate key knx.asm")
        self.refused(lambda m: m["programs"].update(midi_tx=m["programs"].pop("midi_tx.asm")), "the inventory calls it midi_tx.asm")
        self.refused(None, "duplicate key knx", TEXT.replace('    "ebus": {\n      "primary"', '    "knx": {\n      "primary"'))

    def test_one_primary(self):
        self.refused(lambda m: m["programs"]["knx"].update(primary=[]), "knx, primary: adapter is missing")
        self.refused(lambda m: m["programs"]["knx"].update(second={}), "unknown field second")

    def test_wrong_adapter(self):
        self.refused(self.path("knx", adapter="Vehicle buses"), "the adapter is Building buses, not Vehicle buses")
        self.refused(self.path("knx", build="MIDI"), "build MIDI belongs to MIDI")

    def test_missing_assignment(self):
        rows = pm.d.adapters()
        vehicle = next(a for a in rows if a["adapter"] == "Vehicle buses")
        vehicle["programs"] = vehicle["programs"].replace("lin ", "")
        with mock.patch.object(pm.d, "adapters", return_value=rows):
            self.refused(None, "routes.py cannot resolve 'lin'")

    def test_duplicate_assignment(self):
        for adapter, key in (("PC keyboard and mouse", "lin"), ("Vehicle buses", "lin"), ("Labelled breakout", "lin.asm")):
            rows = pm.d.adapters()
            next(a for a in rows if a["adapter"] == adapter)["programs"] += " " + key
            with self.subTest(adapter=adapter), mock.patch.object(pm.d, "adapters", return_value=rows):
                self.refused(None, "lin: duplicate assignment")
        with mock.patch.dict(pm.d.PORTS, {"RJ45": "eth_10bt_p eth_10bt_n lin"}):
            self.refused(None, "lin: duplicate assignment")

    def test_primary_route_must_agree(self):
        # Both counts exceed the loader limit. Checking only the status would miss this.
        listed = routes.signals()
        listed["lin"] = 334, listed["lin"][1]
        with mock.patch.object(routes, "signals", return_value=listed):
            self.refused(None, "lin.*routes.py has 334 words")
            del listed["lin"]
            self.refused(None, "lin: no primary in routes.py")
        rows = routes.routes()
        primary = next(r for r, _, _ in rows if r["program"] == "lin")
        rows.append((primary.copy(), {}, []))  # a later row cannot hide a wrong primary
        primary["adapter"] = "PC keyboard and mouse"
        with mock.patch.object(routes, "routes", return_value=rows):
            self.refused(None, "lin.*routes.py has PC keyboard and mouse")

    def test_duplicate_saved_route(self):
        saved = (pm.HERE / "routes.csv").read_text(encoding="utf-8")
        lin = next(line for line in saved.splitlines() if line.startswith("lin,"))
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(pm, "HERE", Path(folder)):
            (pm.HERE / "routes.csv").write_text(saved + lin + "\n", encoding="utf-8")
            self.refused(None, "lin: expected 333 words and one refused row in routes.csv")

    def test_loader_result(self):
        for name in REFUSED:
            with self.subTest(program=name):
                self.refused(self.path(name, disposition="waiting"), "give 'refused'")
        self.refused(self.path("knx", disposition="refused", reason="70 words"), "give 'waiting'")
        self.refused(self.path("lin", words=200), "200 words, and the inventory has 333")
        self.refused(self.path("lin", reason="too long"), "needs its word count")
        with mock.patch.object(routes, "LOADER", 300):
            self.refused(None, "lin_sync|hart, primary: disposition 'refused'")

    def test_a_refusal_does_not_depend_on_contacts(self):
        contacts = {GOOD["programs"][n]["primary"]["contacts"] for n in REFUSED}
        self.assertEqual(contacts, {"proposed", "unavailable"})

    def test_a_proposal_is_not_a_trace_or_a_route(self):
        for word in ("traced", "partial"):
            self.refused(self.path("knx", contacts=word), "because it has no schematic")
        for word in ("available", "routed"):
            self.refused(self.path("knx", disposition=word), "give 'waiting'")
        self.refused(self.path("knx", route="UO0→UO0"), "unknown field route")
        self.refused(lambda m: m["builds"]["KNX"].update(folder="knx"), "unknown field folder")
        # The other two checks keep these programs out as well
        drawn = cm.load(cm.MAPS.read_text(encoding="utf-8"))
        drawn["programs"]["knx"] = GOOD["programs"]["knx"]
        self.assertIn("knx: out of scope, Building buses is outside this batch", cm.check_programs(drawn))
        for r, settings, flows in routes.routes():
            if r["program"] in pm.members("field"):
                self.assertEqual((r["status"] in ("waiting", "refused"), r["route"], settings, flows), (True, "", {}, []))

    def test_a_drawn_program_is_not_a_proposal(self):
        row = {"program": "knx", "status": "routed", "route": "UO0→UO0"}
        real = routes.routes()
        with mock.patch.object(routes, "routes", lambda: [x for x in real if x[0]["program"] != "knx"] + [(row, {}, [])]):
            self.refused(None, "knx: also counted as a drawn program")

    def test_wide_pin_speed(self):
        for name in ("io_link", "psi5"):
            self.refused(self.path(name, electrical="not established"), "a wide pin takes 6.25 µs or more")
        self.refused(self.path("kline", shortest_us=4), "a wide pin takes 6.25 µs or more")
        self.refused(self.path("mbus", contacts="proposed"), "a blocked path cannot be proposed")

    def test_reasons_and_prerequisites(self):
        self.refused(self.path("pwm", reason="499 words, and the loader takes 256"), "needs its own reason")
        self.refused(lambda m: m["programs"]["hpil"]["primary"].pop("reason"), "needs its own reason")
        self.refused(self.path("hart", missing=[]), "missing is empty")
        self.refused(self.path("hart", sources=["hearsay"]), "unknown source 'hearsay'")
        self.refused(self.path("io_link", "alternative", differs=""), "differs is empty")
        self.refused(lambda m: m["sources"]["e111"].update(revision=""), "source e111: revision is missing")

    def test_permissions(self):
        self.refused(lambda m: m["programs"]["psi5"]["alternatives"][0].pop("permission"), "fast header, VCC_IO goes beyond adapters.csv")
        # An exception covers what it names and nothing else
        for name, build in (("io_link", "IO-Link, fast header"), ("psi5", "PSI5 sensor, fast header")):
            with self.subTest(program=name):
                self.refused(lambda m: m["builds"][build]["rails"]["5V_SW"].update(supply=True), "fast header, VCC_IO, 5V_SW goes beyond adapters.csv")
                for wrong in ({"headers": ["fast"], "supplies": ["VCC_IO", "5V_SW"]}, {"headers": [], "supplies": ["VCC_IO"]}, {"headers": ["fast"]}, "the fast header"):
                    self.refused(self.path(name, "alternative", permission=wrong), "must name exactly that")
        self.refused(lambda m: m["programs"]["psi5"].update(primary=m["programs"]["psi5"]["alternatives"][0]), "primary: unknown field differs")
        self.refused(lambda m: m["builds"]["KNX"]["rails"]["5V_SW"].update(supply=True), "5V_SW goes beyond adapters.csv")

    def test_signals(self):
        def signal(**new):
            return lambda m: m["programs"]["dmx512_rx.asm"]["primary"]["signals"][0].update(new)
        self.refused(signal(direction="out"), r"direction out, and docs/protocols.md has in")
        self.refused(signal(signal="UI3"), "UI3 is not in docs/protocols.md")
        self.refused(signal(pin="UI4"), "has no channel UI4")
        self.refused(lambda m: m["programs"]["spacewire"]["primary"]["signals"].pop(), "no contact for UO1")
        self.refused(lambda m: m["programs"]["lin"]["primary"]["signals"].pop(), "nothing controls W2")

    def test_contacts(self):
        b = lambda m: m["builds"]["DMX"]
        self.refused(lambda m: b(m)["channels"]["UO0"].update(contact=18), "header contact 18 does not carry it")
        self.refused(lambda m: b(m)["open"].remove("J2.4"), r"contacts without an entry: \['J2.4'\]")
        self.refused(lambda m: b(m)["open"].append("J2.3"), r"contacts with two roles: \['J2.3'\]")
        self.refused(lambda m: b(m)["returns"].append("J2.9"), r"no such contact: \['J2.9'\]")
        self.refused(lambda m: b(m)["connectors"]["J2"].pop("view"), "view is missing")
        self.refused(lambda m: b(m)["rails"]["VCC_IO"].update(contacts=[1]), "VCC_IO: wrong header contacts")
        self.refused(lambda m: b(m)["rails"]["VCC_IO"].pop("supply"), "the guard has no reference")
        self.refused(lambda m: b(m).update(release=""), "release is empty")

    def test_contact_roles(self):
        def short_outputs(m):
            channels = m["builds"]["SpaceWire"]["channels"]
            channels["UO1"]["targets"].update(channels["UO0"]["targets"])

        self.refused(lambda m: m["builds"]["IO-Link, fast header"]["feeds"].update({"J2.4": "+24 V in"}),
                     r"contacts with two roles: \['J2.4'\]")
        self.refused(short_outputs, r"contacts with two roles: \['J2.5', 'J2.9'\]")
        self.refused(lambda m: m["builds"]["SpaceWire"]["open"].append("J2.6"), "contacts with two roles.*J2.6")
        self.refused(lambda m: m["builds"]["SpaceWire"]["terminated"][0].pop(), "terminated.*pair")
        self.refused(lambda m: m["builds"]["DALI"].pop("shared"), "contacts with two roles.*J2.1")
        self.refused(lambda m: m["builds"]["LIN"]["channels"]["W1"].update(direction="out"), "J2.1.*one input and one output")

    def test_mating_view(self):
        for (build, ref), roles in STANDARD.items():
            self.assertEqual(GOOD["builds"][build]["connectors"][ref]["contacts"], roles.split("|"))
        link = lambda m: m["builds"]["IO-Link, fast header"]

        def move_supply(m):
            link(m)["switched"]["J2.5"] = link(m)["switched"].pop("J2.1")
            link(m)["open"] = ["J2.1", "J2.2"]

        def move_feed(m):
            link(m)["feeds"] = {"J3.2": "+24 V in"}
            link(m)["switched"]["J2.1"]["from"] = "J3.2"
            link(m)["returns"] = ["J2.3", "J3.1"]

        def move_return(m):
            link(m).update(returns=["J2.2", "J3.2"], open=["J2.3", "J2.5"])

        def move_signal(m):
            link(m)["channels"]["UO0"]["targets"] = {"J2.2": "-"}
            link(m)["open"] = ["J2.4", "J2.5"]

        def move_rail(m):
            m["builds"]["MIDI"]["rails"]["5V_SW"]["targets"] = ["J2.1"]
            m["builds"]["MIDI"]["open"] = ["J2.3", "J2.4"]

        self.refused(move_supply, r"J2.5 is open in the mating view, not L\+")
        self.refused(move_feed, "J3.2 is GND in the mating view, not external")
        self.refused(move_return, "J2.2 is open in the mating view, not GND or return")
        self.refused(move_signal, "J2.2 is open in the mating view, not C/Q")
        self.refused(move_rail, "J2.1 is open in the mating view, not 5V_SW")
        self.refused(lambda m: m["builds"]["DMX"]["channels"]["UO0"].update(targets={"J2.2": "+", "J2.3": "-"}), r"J2.2 is Data 1 out- in the mating view, not Data 1 out\+")
        self.refused(lambda m: m["builds"]["SpaceWire"].update(terminated=[["J2.1", "J2.7"], ["J2.2", "J2.6"]]), "J2.1 and J2.7 are not")
        self.refused(lambda m: link(m)["connectors"]["J2"].update(source="our choice"), "J2: no connector evidence")
        self.refused(lambda m: link(m)["connectors"]["J2"].update(contacts=5), "J2: contacts must list the role")

    def test_header_ground_and_id(self):
        builds = GOOD["builds"]
        self.assertEqual(builds["DMX"]["grounded"], {"fast": [41, 42, 43]})
        self.assertEqual(builds["LIN"]["grounded"], {"wide": [18]})
        self.assertEqual([n for n, b in builds.items() if "undecided" in b["grounded"].values()], ["PSI5 sensor, fast header", "IO-Link, fast header"])
        self.assertIn(40, builds["DMX"]["ground"]["fast"])          # the return beside VREF
        self.refused(lambda m: m["builds"]["DMX"]["ground"]["fast"].remove(40), "the header ground contacts are")
        self.refused(lambda m: m["builds"]["DMX"].update(grounded={"fast": [41, 42, 44]}), "the grounded ID contacts are")
        self.refused(lambda m: m["builds"]["DMX"].update(grounded={"fast": "undecided"}), "the grounded ID contacts are")
        self.refused(lambda m: m["builds"]["IO-Link, fast header"].update(grounded={"fast": [41, 43, 46]}), "the grounded ID contacts are.*undecided")

    def test_control_sources(self):
        signals = lambda m, name="dmx512_tx.asm", label="primary": m["programs"][name][label]["signals"]

        def swap(key, name, label="primary"):
            def change(m):
                p = m["programs"][name][label]
                a, b = (p if label == "primary" else p[0])["signals"][:2]
                a[key], b[key] = b[key], a[key]
            return change

        # Data on a driver's enable would let go of the pair on every zero
        self.refused(lambda m: signals(m)[1].update(signal="UO0"), "signal UO0 is there twice")
        self.refused(lambda m: m["programs"]["dmx512_tx.asm"]["primary"].update(signals=[dict(signals(m)[0], pin="UO1")]), "UO1 is a control and must be held high, not follow UO0")
        self.refused(lambda m: signals(m).append(dict(signals(m)[0], pin="UO2")), "signal UO0 is there twice")
        for name, label in (("dmx512_tx.asm", "primary"), ("lin", "primary"), ("vpw", "primary"), ("io_link", "alternatives")):
            with self.subTest(program=name):
                self.refused(swap("pin", name, label), "is a control and must be held high")
                self.refused(swap("signal", name, label), "signal UO0 is called .*, and docs/protocols.md has TX")

        def swap_enables(m):
            first, second = m["programs"]["io_link"]["alternatives"][0]["signals"][1:]
            first["pin"], second["pin"] = second["pin"], first["pin"]

        self.refused(swap_enables, r"UO2 carries L\+ on, not C/Q driver on")
        for name in ("spacewire", "hart"):
            self.refused(swap("pin", name), "UO0 carries .*data.*, not (strobe|enable)")
            self.refused(swap("signal", name), "is called .*, and docs/protocols.md has")
        self.refused(lambda m: signals(m)[1].update(name="L+ on"), "UO1 carries driver enable, not L. on")
        self.refused(lambda m: signals(m)[0].update(inverted=True), "does not take an inverted TX")
        self.refused(lambda m: signals(m, "hart")[1].pop("inverted"), "needs an inverted enable")
        channels = lambda m: m["builds"]["DMX"]["channels"]
        self.refused(lambda m: channels(m)["UO0"].pop("enable"), r"no channel or switched supply names the control outputs \['UO1'\]")
        self.refused(lambda m: channels(m)["UO1"].update(targets={"J2.4": "+"}), "needs either target contacts or a control")

    def test_switched_supply_enable(self):
        signals = lambda m: m["programs"]["io_link"]["alternatives"][0]["signals"]
        self.refused(lambda m: signals(m).pop(), r"J2.1.*nothing controls UO2")
        self.refused(lambda m: signals(m).append(signals(m)[-1]), "duplicate pin UO2")
        self.refused(lambda m: signals(m)[-1].update(pin="UO1"), "duplicate pin UO1")
        self.refused(lambda m: signals(m)[-1].update(inverted=True), "UO2.*held high")
        feed = lambda m: m["builds"]["IO-Link, fast header"]["switched"]["J2.1"]
        self.refused(lambda m: feed(m).pop("enable"), "J2.1.*enable is missing")
        self.refused(lambda m: feed(m).update(enable="UO3"), "J2.1.*no control output UO3")
        self.refused(lambda m: feed(m).update(enable="UO1"), "J2.1.*no control output UO1 for U1.13")
        self.refused(lambda m: feed(m).update({"from": "J3.2"}), "J2.1.*no feed J3.2")
        self.refused(lambda m: m["builds"]["IO-Link, fast header"]["channels"]["UO1"]["controls"].update({"U1.13": "high"}),
                     "U1.13 already controlled")

    def test_written_files(self):
        bad, _ = pm.run("field", csv_text=pm.table(GOOD).replace("fast 17", "fast 18", 1))
        self.assertRegex("\n".join(bad), "field.csv is out of date")
        self.refused(self.path("knx", extent="Something else"), "planned-field.md is out of date")

    def test_exit_status(self):
        for bad, want in ((["a fault"], 1), ([], 0)):
            with mock.patch.object(pm, "run", lambda *a, **k: (bad, [])), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(pm.main(["--check"]), want)

    def test_simulation_failure_is_a_problem(self):
        with mock.patch.object(pm, "simulate", lambda _: "FAIL knx"):
            self.assertEqual(pm.run("field")[0], ["FAIL knx"])


# Each contact in order, from the documents in parallel.json's sources, kept apart from the map
PARALLEL_STANDARD = {("GPIB talker", "J2"): "DIO1|DIO2|DIO3|DIO4|EOI|DAV|NRFD|NDAC|open|open|open|GND|DIO5|DIO6|DIO7|DIO8|open|GND|GND|GND|GND|GND|GND|GND",  # NI 371851C, Figure A-1
                     ("EPP host", "J2"): "nWRITE|" + "|".join(f"Data {n}" for n in range(8)) + "|open|WAIT|open|open|nDATASTROBE|open|open|nADDRSTROBE|" + "GND|" * 7 + "GND",
                     ("Centronics host", "J2"): "nSTROBE|" + "|".join(f"Data {n}" for n in range(8)) + "|nACK|BUSY|open|open|open|open|open|open|" + "GND|" * 7 + "GND",  # BeyondLogic, Table 1
                     ("LED panel", "J2"): "R1|G1|B1|GND|R2|G2|B2|GND|A|B|C|D|CLK|LAT|OE|GND",              # mbedded.ninja
                     ("SD card socket", "J2"): "open|CMD|GND|VCC_IO|CLK|GND|DAT0|open|open",               # Wikipedia: 1 CD/DAT3, 8 DAT1, 9 DAT2 are unused here
                     ("Smart card, card-shaped paddle", "J2"): "external|open|open|open|GND|open|I/O|open",  # Microchip AN1370, Figure 2: VCC, RST, CLK, RFU, GND, VPP, I/O, RFU
                     ("Floppy, 34-pin read", "J2"): RIBBON}                                                  # TEAC FD-235HF Rev. B, Table 1-2

# {build: {channel: (board side, cable side) pins of its transceiver}}, from the data sheets' pin diagrams and kept apart from the map
PARALLEL_PINS = {"GPIB talker": {**{f"UO{n}": ("U1", 19 - n, 2 + n) for n in range(8)},                         # SN75160B, SLLS004B p1: D1 to D8, B1 to B8
                                 "UI0": ("U2", 16, 5), "UI1": ("U2", 17, 4), "UIO0": ("U2", 15, 6), "UIO1": ("U2", 14, 7)},  # SN75161B, SLLS005B p1: NRFD, NDAC, DAV, EOI
                 "EPP host": {f"UIO{n}": ("U1", 2 + n, 18 - n) for n in range(8)}}                               # SN74HCT245, SCLS020H p3: A1 to A8, B1 to B8


class Parallel(_Batch, unittest.TestCase):
    BATCH, KEYS, REFUSED = "parallel", PARALLEL_KEYS, PARALLEL_REFUSED

    def build(self, name, **new):
        return lambda m: m["builds"][name].update(new)

    def test_saved_batch_passes(self):
        bad, lines = pm.run("parallel")
        self.assertEqual(bad, [])
        self.assertIn("13 of 13 planned programs, 2 alternatives. Primary paths: 9 proposed, 4 unavailable; 9 waiting, 4 refused. 0 traced, 0 routed. 89 planned programs are outside", lines[0])
        self.assertRegex(lines[1], "^(PASS: 10 proposed settings|skipped)")

    def test_keys_and_refusals(self):
        self.assertEqual(sorted(self.GOOD["programs"]), sorted(PARALLEL_KEYS))
        first = {k: e["primary"] for k, e in self.GOOD["programs"].items()}
        self.assertEqual({k: p["words"] for k, p in first.items() if p["disposition"] == "refused"}, PARALLEL_REFUSED)
        self.assertEqual(sorted(k for k, p in first.items() if p["contacts"] == "unavailable"), ["camac", "ibm3270", "ibm5250", "iso7816"])
        self.assertEqual([(k, p["contacts"]) for k, e in self.GOOD["programs"].items() for p in e.get("alternatives", [])], [("iso7816", "proposed"), ("disk_ii", "unavailable")])
        self.assertEqual({k: p["adapter"] for k, p in first.items()}["epp"], "Parallel printer")

    def test_wrong_keys(self):
        entry = self.GOOD["programs"]["hub75"]
        self.refused(lambda m: m["programs"].pop("hub75"), "missing key hub75")
        self.refused(lambda m: m["programs"].update(nothing=entry), "unknown key nothing")
        self.refused(lambda m: m["programs"].update({"ws2812.asm": entry}), "extra key ws2812.asm: Labelled breakout is drawn")
        other = next(p for p in cm.scope()[1] if p not in pm.members("parallel") and p not in cm.batch())
        self.refused(lambda m: m["programs"].update({other: entry}), f"extra key {other}: .* is outside this batch")
        self.refused(lambda m: m["programs"].update({"mfm.asm": entry}), "duplicate key mfm.asm")
        self.refused(lambda m: m["programs"].update({"camac.asm": m["programs"].pop("camac")}), "camac.asm: the inventory calls it camac")

    def test_loader_result(self):
        for name in PARALLEL_REFUSED:
            with self.subTest(program=name):
                self.refused(self.path(name, disposition="waiting"), "give 'refused'")
        self.refused(self.path("epp", disposition="refused", reason="51 words"), "give 'waiting'")
        self.refused(self.path("fm", words=200), "200 words, and the inventory has 423")
        self.refused(self.path("camac", disposition="refused", reason="52 words"), "disposition 'refused', and 52 words give 'waiting'")

    def test_a_refusal_does_not_depend_on_contacts(self):
        self.assertEqual({self.GOOD["programs"][n]["primary"]["contacts"] for n in PARALLEL_REFUSED}, {"proposed"})
        self.refused(self.path("sd_1bit", electrical="blocked"), "a blocked path cannot be proposed")

    def test_unavailable_paths_give_their_own_reason(self):
        for name in ("camac", "ibm3270", "ibm5250", "iso7816"):
            with self.subTest(program=name):
                self.refused(self.path(name, reason=""), "needs its own reason")
        self.refused(lambda m: m["programs"]["disk_ii"]["alternatives"][0].update(reason="363 words, and the loader takes 256"), "disk_ii, alternative: an unavailable path needs its own reason")
        self.refused(self.path("camac", contacts="proposed"), "a proposed path, and only that, names a build")
        self.refused(self.path("hub75", build="Nothing"), "no build 'Nothing'")

    def test_a_proposal_is_not_a_trace_or_a_route(self):
        for word in ("traced", "partial"):
            self.refused(self.path("hub75", contacts=word), "because it has no schematic")
        for word in ("available", "routed"):
            self.refused(self.path("hub75", disposition=word), "give 'waiting'")
        self.refused(self.path("hub75", route="UO0→UO0"), "unknown field route")
        self.refused(lambda m: m["builds"]["LED panel"].update(folder="led"), "unknown field folder")
        drawn = cm.load(cm.MAPS.read_text(encoding="utf-8"))
        drawn["programs"]["hub75"] = self.GOOD["programs"]["hub75"]
        self.assertIn("hub75: out of scope, LED panel is outside this batch", cm.check_programs(drawn))
        for r, settings, flows in routes.routes():
            if r["program"] in pm.members("parallel"):
                self.assertEqual((r["status"] in ("waiting", "refused"), r["route"], settings, flows), (True, "", {}, []))

    def test_a_drawn_program_is_not_a_proposal(self):
        row = {"program": "hub75", "status": "routed", "route": "UO0→UO0"}
        real = routes.routes()
        with mock.patch.object(routes, "routes", lambda: [x for x in real if x[0]["program"] != "hub75"] + [(row, {}, [])]):
            self.refused(None, "hub75: also counted as a drawn program")

    def test_primary_route_must_agree(self):
        listed = routes.signals()
        listed["c1541"] = 946, listed["c1541"][1]
        with mock.patch.object(routes, "signals", return_value=listed):
            self.refused(None, "c1541.*routes.py has 946 words")

    def test_names_from_protocols(self):
        labels = pm.labels()
        self.assertEqual(labels["camac"], {**{f"UO{n}": name for n, name in enumerate(["B", "N1", "S1", "S2"])}, **{f"UI{n}": f"R{n + 1}" for n in range(8)}})
        self.assertEqual(labels["hub75"], {"UO6": "CLK", "UO7": "LAT", **{f"UIO{n}": "ABCD"[n] for n in range(4)}, "UIO4": "nOE"})
        self.assertEqual(labels["epp"], {"UI0": "WAIT", "UO0": "nWrite", "UO1": "nAddrStrobe", "UO2": "nDataStrobe"})
        self.assertEqual(labels["gpib"]["UO4"], "DIO5")
        self.assertEqual((labels["centronics"]["UIO0"], labels["iso7816"]["UIO0"]), ("nSTROBE", "I/O"))     # OD is a drive, not a name
        self.assertNotIn("UIO0", labels["epp"])                                                           # one word for eight pins names none
        self.assertEqual(pm.spread(["UI0", "UI1"], "zone"), [])

    def test_wrong_name(self):
        def rename(program, index, **new):
            return lambda m: m["programs"][program]["primary"]["signals"][index].update(new)
        self.refused(rename("camac", 4, name="R2"), "signal UI0 is called R2, and docs/protocols.md has R1")
        self.refused(rename("epp", 9, name="nWRITE"), "signal UO0 is called nWRITE, and docs/protocols.md has nWrite")
        self.refused(rename("gpib", 8, direction="out"), "signal UI0: direction out, and docs/protocols.md has in")
        self.refused(rename("gpib", 10, drive="push-pull"), "signal UIO0: wrong drive push-pull")
        self.refused(rename("hub75", 12, signal="UIO5"), "UIO5 is not in docs/protocols.md for this program")
        self.refused(rename("hub75", 12, pin="UIO5"), "signal UIO4: build LED panel has no channel UIO5")
        self.refused(lambda m: m["programs"]["epp"]["primary"]["signals"].pop(), "no contact for UO2")

    def test_a_two_way_push_pull_signal_is_open_drain_at_the_pin(self):
        # protocols.md gives the EPP data lines as two-way push-pull. The routing logic has no direction signal, so the pin pulls low and releases
        sig = self.GOOD["programs"]["epp"]["primary"]["signals"][0]
        self.assertEqual((sig["direction"], sig["drive"]), ("both", "push-pull"))
        self.assertEqual(cm.flows([sig]), {("UIO0", "UIO0", "both", None, False)})
        self.assertEqual(cm.flows([self.GOOD["programs"]["gpib"]["primary"]["signals"][8]]), {("UI0", "UI0", "in", None, False)})
        self.refused(lambda m: m["programs"]["epp"]["primary"]["signals"][0].update(drive="open-drain"), "signal UIO0: wrong drive open-drain")

    def test_signals_invert_only_where_the_build_does(self):
        mfm = lambda m: m["programs"]["mfm"]["primary"]["signals"][0]
        self.assertTrue(mfm(self.GOOD)["inverted"])
        self.refused(lambda m: mfm(m).pop("inverted"), "signal UI0: the build needs an inverted read pulses")
        self.refused(lambda m: m["builds"]["Floppy, 34-pin read"]["channels"]["UI0"].pop("inverts"), "signal UI0: the build does not take an inverted read pulses")
        self.refused(lambda m: m["programs"]["c1541"]["primary"]["signals"][0].update(inverted=True), "signal UI0: the build does not take an inverted zone 0")

    def test_alternatives(self):
        alt = lambda m: m["programs"]["iso7816"]["alternatives"][0]
        self.refused(lambda m: alt(m).pop("differs"), "differs is empty")
        self.refused(lambda m: alt(m).update(build="Floppy, 34-pin read"), "build Floppy, 34-pin read belongs to Floppy drives")
        for wrong in ({"headers": ["fast"], "supplies": []}, {"headers": [], "supplies": ["VCC_IO"]}, {"headers": ["fast"], "supplies": ["5V_SW"]}):
            self.refused(lambda m: alt(m).update(permission=wrong), "nothing goes beyond adapters.csv, and the path's permission must name exactly that")
        self.refused(lambda m: alt(m).update(adapter="SD card"), "the adapter is Smart card, not SD card")
        disk = lambda m: m["programs"]["disk_ii"]["alternatives"][0]
        self.refused(lambda m: disk(m).update(permission={"headers": [], "supplies": []}), "only a proposed path asks for a permission")
        self.refused(lambda m: disk(m).pop("differs"), "differs is empty")
        self.refused(lambda m: disk(m).update(electrical="blocked", reason="363 words, and the loader takes 256"), "needs its own reason")
        self.refused(self.path("iso7816", contacts="proposed"), "a proposed path, and only that, names a build")

    def test_supply_permissions(self):
        self.refused(self.build("SD card socket", rails={**self.GOOD["builds"]["SD card socket"]["rails"], "5V_SW": {"contacts": [2, 50], "targets": [], "supply": True, "use": "not allowed"}}), "5V_SW goes beyond adapters.csv")
        self.refused(self.build("LED panel", rails={**self.GOOD["builds"]["LED panel"]["rails"], "VCC_IO": {"contacts": [1, 49], "targets": [], "supply": False, "use": "off"}}), "the guard has no reference")
        self.refused(self.build("SD card socket", rails={**self.GOOD["builds"]["SD card socket"]["rails"], "VCC_IO": {"contacts": [1, 49], "targets": [], "supply": True, "use": "3.3 V"}}), "contacts without an entry: \['J2.4'\]")
        self.refused(lambda m: m["builds"]["SD card socket"]["rails"]["VCC_IO"].update(targets=["J2.2"]), "J2.2 is CMD in the mating view, not VCC_IO")

    def test_contacts(self):
        b = lambda m: m["builds"]["GPIB talker"]
        self.refused(lambda m: b(m)["channels"]["UO4"].update(contact=21), "header contact 21 does not carry it")
        self.refused(lambda m: b(m)["channels"]["UIO0"].update(direction="in"), "signal UIO0: direction out, and channel UIO0 is in")
        self.refused(lambda m: b(m)["connectors"]["J2"].update(contacts=b(m)["connectors"]["J2"]["contacts"][:-1]), r"no such contact: \['J2.24'\]")
        self.refused(lambda m: b(m)["connectors"]["J2"].update(contacts=5), "J2: contacts must list the role")
        self.refused(lambda m: b(m)["connectors"]["J2"].pop("view"), "view is missing")
        self.refused(lambda m: b(m).update(release=""), "release is empty")
        self.refused(lambda m: b(m)["returns"].append("J2.25"), r"no such contact: \['J2.25'\]")

    def test_mating_view(self):
        for (build, ref), roles in PARALLEL_STANDARD.items():
            self.assertEqual(self.GOOD["builds"][build]["connectors"][ref]["contacts"], roles.split("|"))
        g = lambda m: m["builds"]["GPIB talker"]
        # The management lines are open for this talker, even though the receptacle names them
        self.refused(lambda m: g(m)["connectors"]["J2"]["contacts"].__setitem__(8, "IFC"), "J2.9 is IFC in the mating view, not open")
        self.refused(lambda m: g(m)["open"].remove("J2.9"), "contacts without an entry: \['J2.9'\]")
        self.refused(lambda m: g(m)["open"].append("J2.7"), "contacts with two roles: \['J2.7'\]")
        self.refused(lambda m: g(m)["channels"]["UO0"].update(targets={"J2.5": "+"}), r"J2.5 is EOI in the mating view, not DIO1")
        self.refused(lambda m: g(m)["channels"]["UO0"].update(targets={"J2.2": "-", "J2.3": "+"}), r"J2.2 is DIO2 in the mating view, not DIO1-")

    def test_transceiver_pins(self):
        for build, channels in PARALLEL_PINS.items():
            b = self.GOOD["builds"][build]
            for pin, (part, board, cable) in channels.items():
                with self.subTest(build=build, channel=pin):
                    text = b["channels"][pin]["conversion"]
                    self.assertTrue(text.startswith(part + " "), text)
                    # The text names the pins in the direction of the signal
                    want = [cable, board] if b["channels"][pin]["direction"] == "in" else [board, cable]
                    self.assertEqual([int(n) for n in re.findall(r"\((\d+)\)", text)], want)
        # Every driver input of the GPIB transceivers has a pull-up on its terminal side, and no bus pin has one
        pulls = self.GOOD["builds"]["GPIB talker"]["pulls"]
        for words in ("10 kΩ each to 5V_SW: U1 D1 to D8 (19 to 12), U2 DAV (15) and U2 EOI (14)", "U2 SRQ (12)", "DC (U2.11)", "PE (U1.11) to ground"):
            self.assertIn(words, pulls)
        self.assertIn("/OE (19) to ground", self.GOOD["builds"]["EPP host"]["pulls"])

    def test_floppy_write_pulse(self):
        b = self.GOOD["builds"]["Floppy, 34-pin write"]
        # XOR, two buffers and a sink: the XOR is low at rest, so an inverting stage would hold WRITE DATA low between pulses
        self.assertEqual({k: v.split(",")[0] for k, v in b["parts"].items()}, {"U1": "SN74LVC1G86", "U2": "SN74LVC2G17", "Q1": "2N7002"})
        kohm, r, pf, c = map(float, re.search(r"Delay: ([\d.]+) kΩ ([\d.]+) % and ([\d.]+) pF ([\d.]+) %", b["pulls"]).groups())
        # SN74LVC2G17 at 3 V, SCES381O 5.5: rising threshold 1.3 to 2.0 V, falling 0.8 to 1.3 V. 9 pF for its input (4 pF) and the wiring
        tau = [kohm * (1 - r / 100) * pf * (1 - c / 100) / 1000, kohm * (1 + r / 100) * (pf * (1 + c / 100) + 9) / 1000]
        part = lambda rise, fall: (-math.log(1 - rise / 3), -math.log(fall / 3))
        low, high = tau[0] * min(part(1.3, 1.3)), tau[1] * max(part(2.0, 0.8))
        self.assertIn(f"{low:.2f} to {high:.2f} µs (calculated)", b["channels"]["UO0"]["conversion"])
        self.assertGreater(low, 0.2)                            # Shugart 455 and 465, Figure 1-8
        self.assertLess(high, 1.1)                              # TEAC FD-235HF, 8.3.6

    def test_contacts_grounded_by_jumper_or_switch(self):
        w = lambda m: m["builds"]["Floppy, 34-pin write"]
        self.assertEqual([c for c in w(self.GOOD)["returns"] if c in ("J2.10", "J2.16", "J2.24")], ["J2.10", "J2.16", "J2.24"])
        self.refused(lambda m: w(m)["returns"].remove("J2.24"), "contacts without an entry: \['J2.24'\]")
        self.refused(lambda m: w(m)["connectors"]["J2"]["contacts"].__setitem__(23, "WRITE GATE"), "J2.24 is WRITE GATE in the mating view, not GND or return")
        self.refused(lambda m: w(m)["returns"].append("J2.22"), "contacts with two roles: \['J2.22'\]")
        self.refused(lambda m: w(m)["channels"]["UI0"].update(direction="out"), "channel UI0: direction out, and the board has in")
        self.refused(lambda m: w(m)["channels"]["UI0"].update(targets={"J2.30": "+"}), "J2.30 is open in the mating view, not zone 0")

    def test_header_ground_and_id(self):
        builds = self.GOOD["builds"]
        self.assertEqual({n: b["grounded"]["fast"] for n, b in builds.items()}, {"GPIB talker": [41, 43, 47], "Centronics host": [41, 44, 45], "EPP host": [41, 44, 45], "LED panel": [41, 44, 46],
                                                                            "SD card socket": [41, 44, 47], "Smart card, card-shaped paddle": [41, 45, 46],
                                                                            "Floppy, 34-pin write": [42, 45, 46], "Floppy, 34-pin read": [42, 45, 46]})
        self.assertTrue(all(40 in b["ground"]["fast"] and b["headers"] == ["fast"] for b in builds.values()))
        self.refused(self.build("GPIB talker", grounded={"fast": [41, 43, 46]}), "the grounded ID contacts are")
        self.refused(self.build("LED panel", ground={"fast": [3, 4, 9]}), "the header ground contacts are")

    def test_control_sources(self):
        signals = lambda m: m["programs"]["gpib"]["primary"]["signals"]

        def swap(key):
            def change(m):
                a, b = signals(m)[:2]
                a[key], b[key] = b[key], a[key]
            return change
        self.refused(swap("pin"), "UO0 carries DIO1, not DIO2")
        self.refused(swap("signal"), "signal UO1 is called DIO1, and docs/protocols.md has DIO2")
        self.refused(lambda m: signals(m)[8].update(signal="1"), "UI0 must be held high")
        self.refused(lambda m: signals(m)[0].update(signal="1"), "UO0 carries a line and cannot be held high")
        self.refused(lambda m: m["builds"]["GPIB talker"]["channels"]["UO0"].update(controls={"U1.19": "high"}), "needs either target contacts or a control")

    def test_written_files(self):
        bad, _ = pm.run("parallel", csv_text=pm.table(self.GOOD).replace("fast 17", "fast 18", 1))
        self.assertRegex("\n".join(bad), "parallel.csv is out of date")
        self.refused(self.path("hub75", extent="Something else"), "planned-parallel.md is out of date")

    def test_simulation_failure_is_a_problem(self):
        with mock.patch.object(pm, "simulate", lambda _: "FAIL camac"):
            self.assertEqual(pm.run("parallel")[0], ["FAIL camac"])

    def test_exit_status(self):
        for bad, want in ((["a fault"], 1), ([], 0)):
            with mock.patch.object(pm, "run", lambda *a, **k: (bad, [])), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(pm.main(["--check"]), want)
        self.assertEqual(set(pm.BATCHES), {"field", "parallel"})
        self.assertEqual(sum(len(v) for v in pm.BATCHES.values()), 16)


if __name__ == "__main__":
    unittest.main()
