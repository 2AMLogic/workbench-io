"""Tests of the planned contact maps: the saved batch passes, and the check exits with 1 for each fault that is put in."""
import contextlib, copy, csv, io, json, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
NB = HERE / "next-board"
sys.path.insert(0, str(NB))
import check                # noqa: E402
import contact_maps as cm   # noqa: E402
import planned_maps as pm, planned_variants as variants   # noqa: E402
import routes               # noqa: E402

FILE = pm.files("usb-audio-timing")[0]
GOOD = cm.load(FILE.read_text(encoding="utf-8"))
COUNTS = {"USB low speed": (1, 1, 0), "Infrared": (4, 3, 1), "Audio": (8, 4, 4), "Digital audio": (1, 0, 1), "Timing and pulses": (15, 15, 0), "Isolated switch": (5, 5, 0),
          "Measuring tools": (2, 2, 0), "Punched card and tape": (2, 2, 0)}
REFUSED = {"hp_ir": 886, "ltc": 967, "bell103": 273, "caller_id": 299, "kansas": 302, "spdif": 693}


def primary(m, name):
    return m["programs"][name]["primary"]


class Batch(unittest.TestCase):
    def run_main(self, maps):
        """(exit status, output) of planned_maps.py --check for another map, with the saved table next to it."""
        with tempfile.TemporaryDirectory() as t, contextlib.redirect_stdout(io.StringIO()) as out:
            (Path(t) / FILE.name).write_text(maps if isinstance(maps, str) else json.dumps(maps, ensure_ascii=False), encoding="utf-8")
            shutil.copy(FILE.with_suffix(".csv"), t)
            return pm.main(["--check", "--folder", t]), out.getvalue()

    def refused(self, change, message):
        m = copy.deepcopy(GOOD)
        change(m)
        status, out = self.run_main(m)
        self.assertEqual(status, 1, out)
        self.assertIn(message, out)

    def test_saved_batch_passes(self):
        for program in ("planned_maps.py", "contact_maps.py"):
            if program == "contact_maps.py" and not shutil.which("kicad-cli"):
                continue
            r = subprocess.run([sys.executable, str(NB / program), "--check"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("field: 20 of 20 planned programs, 2 alternatives", r.stdout)
            self.assertIn("parallel: 13 of 13 planned programs, 2 alternatives", r.stdout)
            self.assertIn("\n0 planned programs outside contact-maps.json and planned/", r.stdout)
            self.assertIn("38 programs (35 proposed, 3 unavailable) and 5 alternatives (0 proposed, 5 unavailable). Loader: 32 waiting, 6 refused", r.stdout)
            if program == "contact_maps.py":
                self.assertIn("contact-maps.json: 83 programs, 91 paths", r.stdout)

    def test_empty_folder_fails(self):
        with tempfile.TemporaryDirectory() as t, contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(pm.main(["--check", "--folder", t]), 1)
            self.assertIn("no planned maps", out.getvalue())

    def test_every_batch_is_required(self):
        # Normal checks must still notice a missing file when the others are present.
        batches = (*pm.BATCHES, "usb-audio-timing")
        for missing in batches:
            with self.subTest(missing=missing), tempfile.TemporaryDirectory() as t:
                folder = Path(t) / "planned"
                folder.mkdir()
                for path in (f for keep in batches if keep != missing for f in pm.files(keep)[:2]):
                    shutil.copy(path, folder)
                shutil.copy(NB / "routes.csv", t)
                with patch.object(pm, "HERE", Path(t)):
                    bad, _ = pm.run_all(check=True)
                self.assertEqual(len(bad), 1, bad)
                self.assertIn(f"{missing}.json", bad[0])

    def test_keys_and_counts(self):
        want = {p for a in variants.groups().values() if a["adapter"] in COUNTS for p in a["programs"].split()}
        keys = [cm.norm(k) for k in GOOD["programs"]]
        self.assertEqual((len(keys), set(keys)), (38, want))
        self.assertLessEqual(want, set(cm.inventory()[1]))
        self.assertEqual(variants.counts(GOOD)[0], COUNTS)
        self.assertEqual({k: p["words"] for k in keys if (p := (GOOD["programs"].get(k) or GOOD["programs"][k + ".asm"])["primary"])["disposition"] == "refused"}, REFUSED)

    def test_baseline_routes_are_unchanged(self):
        with open(NB / "routes.csv", encoding="utf-8", newline="") as f:
            rows = [r for r in csv.DictReader(f) if r["adapter"] in COUNTS]
        self.assertEqual([(r["program"], r["route"]) for r in rows if r["route"]], [])
        self.assertEqual({r["program"] for r in rows if r["status"] == "refused"}, set(REFUSED))
        self.assertEqual({r["status"] for r in rows}, {"waiting", "refused"})
        self.assertFalse(set(COUNTS) & set(cm.load(cm.MAPS.read_text(encoding="utf-8"))["adapters"]))

    def test_saved_route_is_checked(self):
        with (NB / "routes.csv").open(encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        next(r for r in rows if r["program"] == "geiger")["route"] = "UIO0←UI0"
        with tempfile.TemporaryDirectory() as t, patch.object(variants, "HERE", Path(t)):
            with (variants.HERE / "routes.csv").open("w", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(f, rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)
            status, out = self.run_main(GOOD)
        self.assertEqual(status, 1, out)
        self.assertIn("geiger: expected 13 words and one waiting row in routes.csv with no route", out)

    def test_usb_mating_contacts(self):
        # Keep the USB 2.0 Table 6-1 contacts even if the tables are regenerated.
        rows = [r for r in variants.rows(GOOD) if r["program"] == "usb_ls_tx.asm"]
        for path, p in pm.paths(GOOD["programs"]["usb_ls_tx.asm"]):
            connector = GOOD["variants"][p["variant"]]["connectors"]["J2"]
            vbus = "open" if path == "primary" else "5V_SW"
            self.assertEqual(connector["contacts"], {"1": vbus, "2": "D-", "3": "D+", "4": "GND", "SH": "shield"})
            self.assertEqual({(r["signal"], r["name"], r["target_contacts"]) for r in rows if r["path"] == path},
                             {("UO0", "D+", "J2.3+"), ("UO1", "D-", "J2.2+")})

    def test_internal_supply_grants(self):
        # Even with VBUS open, the reference and line drivers both need power.
        usb = "USB-A, VBUS open"
        for rail in ("VCC_IO", "5V_SW"):
            with self.subTest(rail=rail):
                self.refused(lambda m: m["variants"][usb]["grant"].remove(rail), f"{rail} is not in grant")
        self.refused(lambda m: m["variants"][usb]["rails"]["5V_SW"].pop("internal"), "5V_SW: internal")
        self.refused(lambda m: m["variants"]["Caliper edge contacts"]["grant"].append("VCC_IO"), "VCC_IO is unused")

        def drivers_only(m):
            v = m["variants"][usb]
            v["grant"] = ["5V_SW"]
            v["rails"]["VCC_IO"]["internal"] = False

        self.refused(drivers_only, "the guard needs a reference")

    def test_caliper_reference(self):
        name = primary(GOOD, "caliper")["variant"]
        v = GOOD["variants"][name]
        self.assertEqual(v["grant"], [])
        self.assertEqual(v["rails"]["VREF"]["header"], [39])
        self.assertEqual(v["rails"]["VREF"]["targets"], ["J2.4"])

        def no_reference(m):
            # Keep the mating view and rail list in agreement while losing the only reference.
            v = m["variants"][name]
            v["connectors"]["J2"]["contacts"]["4"] = "open"
            v["open"] = v["rails"]["VREF"]["targets"]
            v["rails"]["VREF"]["targets"] = []

        self.refused(no_reference, "caliper, primary: the guard needs a reference")

    def test_relay_connector_populations(self):
        rows = [r for r in variants.rows(GOOD) if r["adapter"] == "Isolated switch" and r["path"] == "primary"]
        for key in ("camera", "morse", "american_morse", "ita2", "rotary"):
            with self.subTest(program=key):
                camera = key == "camera"
                v = GOOD["variants"][primary(GOOD, key)["variant"]]
                self.assertEqual(set(v["connectors"]), {"J2", "J4"} if camera else {"J3"})
                self.assertEqual(set(v["commons"]), {"J2.S"} if camera else {"J3.2"})
                signals = [r for r in rows if r["program"] == key]
                self.assertEqual({r["signal"]: r["target_contacts"] for r in signals},
                                 {"UI0": "J4.1+", "UO0": "J2.R+", "UO1": "J2.T+"} if camera else {"UO0": "J3.1+"})
                for r in signals:
                    self.assertIn("Never connect a camera and an externally powered loop together", r["prerequisites"])
                    self.assertIn("omit J3" if camera else "omit J2", r["prerequisites"])

    def test_simulator_relay_sequence(self):
        rows = {r["program"]: r for r in variants.rows(GOOD) if r["path"] == "primary" and r["target_contacts"] == "J3.1+"}
        rotary, ita2 = rows["rotary"], rows["ita2"]
        self.assertEqual(rotary["inverted"], "yes")
        self.assertIn("emulator clock stopped", rotary["prerequisites"])
        self.assertIn("recognize the closed idle loop before clocking the first break", rotary["prerequisites"])
        self.assertEqual(ita2["inverted"], "")
        self.assertIn("HALT holds emulator UO0 high (mark)", ita2["prerequisites"])
        self.assertIn("disarm to drop OUT_EN and open the loop at J3", ita2["prerequisites"])

    def test_digimatic_release(self):
        # The handoff must include the pad settings even for the unnumbered alternative.
        req = [r for r in variants.rows(GOOD) if r["program"] == "digimatic" and r["name"] == "REQ"]
        self.assertEqual([r["path"] for r in req], ["primary", "alternative"])
        for row in req:
            with self.subTest(path=row["path"]):
                self.assertEqual((row["signal"], row["drive"], row["header_contact"]), ("UIO0", "open-drain", "fast 5"))
                self.assertIn("first falling edge of CK", row["release"])
                self.assertIn("HOLD0 high", row["prerequisites"])
                self.assertIn("PPEN0_N high", row["prerequisites"])
        for _, path in pm.paths(GOOD["programs"]["digimatic"]):
            self.assertIn("slot", path["sources"])

    @unittest.skipUnless(shutil.which("kicad-cli"), "needs kicad-cli")
    def test_digimatic_slot(self):
        parts = check.export()
        self.assertTrue(any(value == "2.2k" and set(p.values()) == {"HOLD0", "UIO0"} for value, p in parts.values()))
        self.assertTrue(any(value == "74LVC125PW" and (p.get("1"), p.get("2"), p.get("3")) == ("PPEN0_N", "H_UR0", "STRONG0")
                            for value, p in parts.values()))
        self.assertTrue(check.Net(parts).pull("STRONG0", "UIO0"))

    def test_return_and_supply_contacts(self):
        def shield_only(m):
            v = m["variants"]["USB-A, VBUS open"]
            v["returns"].remove("J2.4")
            v["open"].append("J2.4")

        def swapped_power(m):
            v = m["variants"]["USB-A, VBUS powered"]
            v["returns"] = ["J2.1", "J2.SH"]
            v["rails"]["5V_SW"]["targets"] = ["J2.4"]

        def shield_instead_of_ground(m):
            m["variants"]["USB-A, VBUS open"]["connectors"]["J2"]["contacts"]["4"] = "shield"

        for fault, message in ((shield_only, "J2.4"), (swapped_power, "5V_SW: contacts differ"),
                               (shield_instead_of_ground, "J2: a proposed path needs a return")):
            with self.subTest(fault.__name__):
                self.refused(fault, message)

    def test_optical_flag_and_wired_return(self):
        m = copy.deepcopy(GOOD)
        v = m["variants"]["Four BNC jacks, logic levels"]
        c = v["connectors"]["J2"]
        with patch.dict(c, optical=False):
            self.assertEqual(self.run_main(m)[0], 0)
        for flag in ("false", 1, None):
            with self.subTest(optical=flag), patch.dict(c, optical=flag):
                status, out = self.run_main(m)
                self.assertEqual(status, 1, out)
                self.assertIn("J2: optical must be a boolean", out)

        # Keep the mating view and return list consistent while removing the shell.
        c["contacts"]["2"] = "open"
        v["returns"].remove("J2.2")
        v["open"] = ["J2.2"]
        for flags in ({}, {"optical": False}, {"optical": "false"}, {"optical": 1}):
            with self.subTest(flags=flags), patch.dict(c, flags):
                status, out = self.run_main(m)
                self.assertEqual(status, 1, out)
                self.assertIn("J2: a proposed path needs a return contact", out)

    def test_bnc_reference(self):
        variant = "Four BNC jacks, logic levels"
        v = GOOD["variants"][variant]
        self.assertEqual(v["grant"], ["VCC_IO"])
        self.assertEqual(v["rails"]["VREF"]["targets"], [])
        self.assertIn("2.5 to 5 V", v["rails"]["VCC_IO"]["use"])
        for key, entry in GOOD["programs"].items():
            p = entry["primary"]
            if p["variant"] == variant:
                with self.subTest(program=key):
                    self.assertIn("VCC_IO at 5 V" if cm.norm(key) == "nim" else "2.5 to 5 V", p["equipment"])

    def test_suffix_is_optional(self):
        m = copy.deepcopy(GOOD)
        m["programs"] = {cm.norm(k): v for k, v in m["programs"].items()}
        self.assertEqual(self.run_main(m)[0], 0)

    def test_bad_keys(self):
        def missing(m): del m["programs"]["geiger"]
        def twice(m): m["programs"]["usb_ls_tx"] = m["programs"]["usb_ls_tx.asm"]
        def drawn(m): m["programs"]["sent"] = m["programs"]["geiger"]
        def other_batch(m): m["programs"]["lin"] = m["programs"]["geiger"]
        def unknown(m): m["programs"]["geigerr"] = m["programs"]["geiger"]
        for change, message in ((missing, "missing key geiger"), (twice, "duplicate key usb_ls_tx"), (drawn, "sent: out of scope"), (other_batch, "lin: out of scope"), (unknown, "unknown key geigerr")):
            with self.subTest(change.__name__):
                self.refused(change, message)
        line = '    "geiger": {\n'
        text = FILE.read_text(encoding="utf-8")
        self.assertEqual(text.count(line), 1)
        status, out = self.run_main(text.replace(line, '    "geiger": {},\n' + line))
        self.assertEqual(status, 1)
        self.assertIn("duplicate key geiger", out)

    def test_bad_groups(self):
        self.refused(lambda m: m["groups"].append("CAN"), "groups must be planned adapters")
        self.refused(lambda m: m["groups"].append("Nintendo"), "outside contact-maps.json")
        self.refused(lambda m: m["groups"].append("Vehicle buses"), "Vehicle buses is also in planned/field.json")
        self.refused(lambda m: m["groups"].append("Audio"), "groups must be planned adapters")
        self.refused(lambda m: m["groups"].remove("Measuring tools"), "digimatic: out of scope")
        with tempfile.TemporaryDirectory() as t:
            for name in ("a.json", "b.json"):
                shutil.copy(FILE, f"{t}/{name}")
            self.assertTrue(any("Audio is also in planned/a.json" in x for x in pm.run_all(True, Path(t))[0]))

    def test_missing_fields(self):
        for field in ("extent", "equipment", "sources", "prerequisites", "contacts", "electrical", "disposition", "words"):
            with self.subTest(field):
                self.refused(lambda m: primary(m, "geiger").pop(field), f"{field} is missing")
        for field in ("polarity", "release", "name", "direction", "drive", "pin"):
            with self.subTest(field):
                self.refused(lambda m: m["bindings"]["usb"][1].pop(field), f"{field} is missing")
        for field in ("connectors", "returns", "rails", "grant", "pulls", "termination", "reference", "release"):
            with self.subTest(field):
                self.refused(lambda m: m["variants"]["Four BNC jacks, logic levels"].pop(field), f"{field} is missing")
        for field in ("contact", "direction", "conversion", "targets"):
            with self.subTest(field):
                self.refused(lambda m: m["variants"]["USB-A, VBUS open"]["channels"]["UO1"].pop(field), f"channel UO1: {field}")
        self.refused(lambda m: m["variants"]["USB-A, VBUS open"]["connectors"]["J2"].pop("view"), "needs a name and a mating view")
        self.refused(lambda m: m["variants"]["USB-A, VBUS open"]["connectors"]["J2"].update(contacts=["GND"]), "expected a role for each numbered contact")
        self.refused(lambda m: m["sources"]["usb20"].pop("revision"), "source usb20: revision is missing")
        self.refused(lambda m: primary(m, "card").pop("missing"), "says what is missing")
        self.refused(lambda m: primary(m, "ltc").pop("reason"), "needs its word count")

    def test_a_proposal_is_not_a_trace(self):
        self.refused(lambda m: primary(m, "geiger").update(contacts="traced"), "a planned path is proposed or unavailable")
        self.refused(lambda m: primary(m, "geiger").update(disposition="available"), "routes.csv has 'waiting'")
        self.refused(lambda m: primary(m, "geiger").update(disposition="routed"), "routes.csv has 'waiting'")
        self.refused(lambda m: primary(m, "ltc").update(disposition="waiting"), "routes.csv has 'refused'")
        self.refused(lambda m: primary(m, "ltc").update(words=256), "the inventory has 967")

    def test_wrong_contacts(self):
        usb, bnc = "USB-A, VBUS open", "Four BNC jacks, logic levels"
        ch = lambda m, v, pin: m["variants"][v]["channels"][pin]
        def header(m): ch(m, bnc, "UI0")["contact"] = 30
        def key_contact(m): ch(m, bnc, "UI0")["contact"] = 16
        def no_such_contact(m): ch(m, usb, "UO0")["targets"] = {"J2.7": "+"}
        def both_on_one(m): ch(m, usb, "UO0")["targets"] = {"J2.2": "+"}
        def unused(m): m["variants"][usb]["open"] = []
        def no_target(m): ch(m, usb, "UO0")["targets"] = {}; m["variants"][usb]["open"].append("J2.3")
        def no_return(m): v = m["variants"][bnc]; v["open"] = v["returns"]; v["returns"] = []
        def backwards(m): ch(m, bnc, "UI0")["direction"] = "out"
        def rail(m): m["variants"][bnc]["rails"]["VCC_IO"]["header"] = [1]
        def no_rail(m): del m["variants"][bnc]["rails"]["VREF"]
        def not_allowed(m): m["variants"]["Caliper edge contacts"]["grant"] = ["5V_SW"]
        def permission(m): m["variants"]["Caliper edge contacts"]["rails"]["5V_SW"]["supply"] = True
        def not_granted(m):
            v = m["variants"]["USB-A, VBUS powered"]
            v["rails"]["5V_SW"]["internal"] = False  # The VBUS contact alone still needs a grant.
            v["grant"] = ["VCC_IO"]
        for fault, message in ((header, "header contact 30 carries UI1"), (key_contact, "header contact 16 carries KEY"), (no_such_contact, "contacts that no connector has"), (both_on_one, "contacts used twice"),
                               (unused, "contacts without an entry"), (no_target, "needs a numbered target contact"), (no_return, "needs a return contact"), (backwards, "the board pin cannot be out"),
                               (rail, "VCC_IO: header contacts must be [1, 49]"), (no_rail, "rails must cover"), (not_allowed, "adapters.csv allows"), (permission, "supply permission differs"), (not_granted, "is not in grant")):
            with self.subTest(fault.__name__):
                self.refused(fault, message)

    def test_wrong_signals(self):
        b = lambda m, name, k: m["bindings"][name][k]
        def one_line(m): m["bindings"]["usb"].pop()
        def no_strobe(m): m["bindings"]["card"].pop()
        def no_ui7(m): del m["bindings"]["paper"][7]
        def req_drives(m): b(m, "digimatic", 2).update(drive="push-pull")
        def reads_out(m): b(m, "irig", 0).update(direction="out", drive="push-pull")
        def same_pin(m): b(m, "pulse_ab", 1)["pin"] = "UI0"
        def other_pin(m): b(m, "usb", 0)["pin"] = "UO5"
        for fault, message in ((one_line, "signal UO1 is not in the map"), (no_strobe, "signal UIO7 is not in the map"), (no_ui7, "signal UI7 is not in the map"), (req_drives, "routing differs from routes.py"),
                               (reads_out, "docs/protocols.md has in"), (same_pin, "cannot make this path"), (other_pin, "has no channel UO5")):
            with self.subTest(fault.__name__):
                self.refused(fault, message)

    def test_alternatives(self):
        def same(m): m["programs"]["spdif"]["alternatives"][0]["variant"] = "Coaxial S/PDIF"
        def undeclared(m): m["programs"]["spdif"]["alternatives"][0].pop("differs")
        def other(m): m["programs"]["spdif"]["alternatives"][0]["variant"] = "3.5 mm jack, filtered audio"
        def unused(m): m["programs"]["spdif"].pop("alternatives")
        for fault, message in ((same, "two paths with the same variant"), (undeclared, "differs in one of"), (other, "adapters.csv has 'Digital audio'"), (unused, "Optical S/PDIF: no path uses it")):
            with self.subTest(fault.__name__):
                self.refused(fault, message)

    def test_readers_use_every_input(self):
        for name, want in (("card", "UI 8, UIO 5"), ("paper", "UI 8, UIO 1")):
            self.assertEqual(variants.demand(GOOD, primary(GOOD, name)), want)
            self.assertEqual(next(s["pin"] for s in cm.signals(GOOD, primary(GOOD, name)) if s["signal"] == "UI7"), "UI7")

    @unittest.skipUnless(shutil.which("iverilog"), "needs Icarus Verilog")
    def test_settings_in_the_gateware(self):
        self.assertIn("PASS", pm.simulate(GOOD).splitlines())
        good = routes.settings
        self.addCleanup(setattr, routes, "settings", good)
        def deaf(pads, where):                             # fault: return paths listen to the wrong contact
            table, flows = good(pads, where)
            return {k: v ^ 1 if 24 <= k < 40 else v for k, v in table.items()}, flows
        routes.settings = deaf
        self.assertIn("FAIL", pm.simulate(GOOD))

    @patch.object(pm.shutil, "which", return_value="iverilog")
    def test_simulation_must_report_pass(self, _which):
        # A bench that calls $finish(0) early can exit successfully with no output.
        for output, message in (("", "without PASS"), ("FAIL last signal", "FAIL last signal"),
                                ("PASSING", "PASSING"), ("PASS\nFAIL late", "FAIL late")):
            with self.subTest(output=output), patch.object(routes, "simulate", return_value=output):
                status, out = self.run_main(GOOD)
                self.assertEqual(status, 1, out)
                self.assertIn(message, out)
                self.assertNotIn("variant settings in router.v", out)

    def test_exit_status_of_the_program(self):
        def missing(m): del m["programs"]["geiger"]
        def twice(m): m["programs"]["usb_ls_tx"] = m["programs"]["usb_ls_tx.asm"]
        def out_of_scope(m): m["programs"]["lin"] = m["programs"]["geiger"]
        def no_polarity(m): m["bindings"]["usb"][1].pop("polarity")
        for change, message in ((missing, "missing key geiger"), (twice, "duplicate key usb_ls_tx"), (out_of_scope, "lin: out of scope"), (no_polarity, "polarity is missing")):
            with self.subTest(change.__name__), tempfile.TemporaryDirectory() as t:
                m = copy.deepcopy(GOOD)
                change(m)
                (Path(t) / FILE.name).write_text(json.dumps(m), encoding="utf-8")
                r = subprocess.run([sys.executable, str(NB / "planned_maps.py"), "--check", "--folder", t], capture_output=True, text=True)
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn(message, r.stdout)

    @unittest.skipUnless(shutil.which("kicad-cli"), "needs kicad-cli")
    def test_loading_disconnects_every_ui_pin(self):
        """docs/planned-maps.md relies on this for data on UI7."""
        parts = check.export()
        buffers = [p for v, p in parts.values() if v == "74LVC244PW" and "OE_UI_N" in p.values()]
        self.assertEqual(len(buffers), 1)
        p = buffers[0]
        self.assertEqual((p["1"], p["19"]), ("OE_UI_N", "OE_UI_N"))
        ways = {p[i]: p[o] for i, o in (("2", "18"), ("4", "16"), ("6", "14"), ("8", "12"), ("17", "3"), ("15", "5"), ("13", "7"), ("11", "9"))}
        self.assertEqual(ways, {f"H_UI{n}": f"UI{n}" for n in range(8)})
        self.assertTrue(check.Net(parts).pull("OE_UI_N", "+3V3_H"))
        guard = next(p for v, p in parts.values() if v == "ICE40UP5K-SG48")
        self.assertFalse([n for n in guard.values() if "UI7" in n])

    def test_old_tables_are_found(self):
        with tempfile.TemporaryDirectory() as t:
            shutil.copy(FILE, t)
            for doc, made, message in ((variants.DOC.read_text(encoding="utf-8"), FILE.with_suffix(".csv").read_text(encoding="utf-8").replace("fast 17", "fast 18", 1), "usb-audio-timing.csv is out of date"),
                                       (variants.DOC.read_text(encoding="utf-8").replace("35 proposed", "36 proposed", 1), FILE.with_suffix(".csv").read_text(encoding="utf-8"), "doc.md is out of date")):
                (Path(t) / FILE.with_suffix(".csv").name).write_text(made, encoding="utf-8")
                (Path(t) / "doc.md").write_text(doc, encoding="utf-8")
                with patch.object(variants, "DOC", Path(t) / "doc.md"):
                    self.assertTrue(any(message in x for x in pm.run_all(True, Path(t))[0]), message)


if __name__ == "__main__":
    unittest.main()
