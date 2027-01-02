"""Tests of the contact proposals: the saved batch passes, and the check exits with 1 for each fault that is put in."""
import contextlib, copy, io, json, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "next-board"))
import contact_maps as cm, planned_maps as pm, routes   # noqa: E402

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


class Batch(unittest.TestCase):
    def faults(self, change=None, text=None):
        """Problems of the saved map after change(map)."""
        m = copy.deepcopy(GOOD)
        if change:
            change(m)
        with mock.patch.object(pm, "simulate", lambda _: None):
            return pm.run("field", maps=text or json.dumps(m, ensure_ascii=False))[0]

    def refused(self, change, message, text=None):
        self.assertRegex("\n".join(self.faults(change, text)), message)

    def path(self, name, label="primary", **new):
        def change(m):
            e = m["programs"][name]
            (e["primary"] if label == "primary" else e["alternatives"][0]).update(new)
        return change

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


if __name__ == "__main__":
    unittest.main()
