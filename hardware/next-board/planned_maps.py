#!/usr/bin/env python3
"""Check the contact proposals for planned adapters, and write the tables made from them. Needs no KiCad.

  planned_maps.py           write planned/<batch>.csv and the tables in the batch's document
  planned_maps.py --check   exit 1 if a proposal is wrong or missing, or if a written file is out of date

planned/<batch>.json is written by hand. Formats: docs/planned-field.md, docs/planned-parallel.md and docs/planned-maps.md. The check compares it with adapters.csv, docs/protocols.txt,
docs/protocols.md, design.py, routes.py and routes.csv. There is no schematic to compare with, so nothing here counts as a traced contact or a
routed program. contact_maps.py runs this check separately from the drawn maps. routes.py keeps these programs waiting or refused.
"""
import argparse, collections, csv, io, re, shutil, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import contact_maps as cm, design as d, planned_variants as variants, routes  # noqa: E402

ROOT = HERE.parents[1]
# Field and parallel builds have fixed assignments. Other batches list their adapter groups in the map.
BATCHES = {"field": ("Vehicle buses", "DMX lighting", "MIDI", "Building buses", "IO-Link", "HP-IL", "SpaceWire", "Outside equipment"),
          "parallel": ("GPIB", "Parallel printer", "LED panel", "SD card", "Smart card", "Floppy drives", "IBM terminals", "CAMAC")}
WIDE_US = 6.25                                                  # shortest pulse of a wide pin: 160 kbit/s, docs/next-board.md
TOP = ("format", "about", "inventory", "batch", "methods", "sources", "builds", "programs")
BUILD = ("adapter", "headers", "ground", "grounded", "connectors", "parts", "channels", "rails", "returns", "open", "pulls", "termination", "isolation", "release", "sources")
OWN = "our choice"                                              # connector source for screw terminals, which no standard numbers
PATH = ("adapter", "words", "disposition", "contacts", "electrical", "signals", "shortest_us", "extent", "equipment", "missing", "sources")
COLUMNS = ["program", "path", "adapter", "build", "words", "disposition", "contacts", "electrical", "signal", "name", "direction", "drive", "inverted", "polarity", "board_pin",
           "header_contact", "conversion", "target_contacts", "release", "supplies", "returns", "header_ground", "id_contacts", "shortest_us", "reason", "missing"]
paths = cm.program_paths
numbers = lambda header, net: [i for i, n in enumerate(cm.HEADERS[header][1], 1) if n == net]


def files(batch, folder=None):
    folder = folder or HERE / "planned"
    doc = ROOT / f"docs/planned-{batch}.md" if batch in BATCHES else variants.DOC
    return folder / f"{batch}.json", folder / f"{batch}.csv", doc


def keys(what, have, want, may=()):
    return [f"{what}: {k} is missing" for k in want if k not in have] + [f"{what}: unknown field {k}" for k in have if k not in (*want, *may)]


def members(batch):
    """Keep every assignment of a batch program, even one on another adapter or a board port."""
    owners = collections.defaultdict(list)
    for a in d.adapters():
        for key in a["programs"].split():
            owners[cm.norm(key)].append(a["adapter"])
    for port, programs in d.PORTS.items():
        for key in programs.split():
            owners[cm.norm(key)].append(port)
    return {p: names for p, names in owners.items() if any(a in BATCHES[batch] for a in names)}


def allocation(adapter):
    return next(a for a in d.adapters() if a["adapter"] == adapter)


def beyond(build):
    """Exactly what the build uses that adapters.csv does not allow its adapter, in the form of a path's permission."""
    row = allocation(build["adapter"])
    return {"headers": [h for h in build["headers"] if row["header"] not in (h, "both")],
            "supplies": [r for r, v in build["rails"].items() if v.get("supply") and r not in row["supplies"].split()]}


def spoken(permission):
    """A permission in words."""
    return ", ".join([f"{h} header" for h in permission["headers"]] + permission["supplies"]) or "nothing"


def board_contacts(build):
    """(ground contacts, grounded ID contacts) on each header. The ID is open where adapters.csv does not give the adapter that header."""
    row = allocation(build["adapter"])
    ids = lambda h: [numbers(h, "ID" + n)[0] for n in row["grounded"].split()] if row["header"] in (h, "both") else "undecided"
    return {h: numbers(h, "GND") for h in build["headers"]}, {h: ids(h) for h in build["headers"]}


def spread(pins, title):
    """A name for each pin of a range: B/N1/S1/S2 for four pins, DIO1–8 or R1–8 for eight, A–D for four. One name for several pins gives none."""
    if len(pins) == 1:
        return [title]
    words = title.split("/")
    if len(words) == len(pins):
        return [w.strip() for w in words]
    m = re.fullmatch(r"(.*?)(\w)–(\w+)", title)
    if m and len(m[3]) == len(m[2]) == 1 and m[2].isalpha() and m[3].isalpha():
        seq = [chr(c) for c in range(ord(m[2]), ord(m[3]) + 1)]
    elif m and m[2].isdigit() and m[3].isdigit():
        seq = [m[1] + str(n) for n in range(int(m[2]), int(m[3]) + 1)]
    else:
        return []
    return seq if len(seq) == len(pins) else []


def labels():
    """{program: {emulator signal: name}}, from the same column of docs/protocols.md as routes.signals(). A range of pins with as many names,
    such as UO0–3 B/N1/S1/S2 or UI0–7 R1–8, names each pin. A range with one name, such as UIO0–7 data, names none. OD is a drive, not a name."""
    text = routes.DOC.read_text(encoding="utf-8")
    text = text[text.index("## README programs"):text.index("## Voltage references")]
    out = {}
    for name, lines in re.findall(r"^\| `([\w.]+)` \|[^|]*\|[^|]*\| ([^|]*) \|", text, re.M):
        names = {}
        for bank, first, last, title in re.findall(r"[→←↔](UIO|UO|UI)(\d)(?:[–-](\d))? ([^,|]+)", lines):
            pins = [f"{bank}{n}" for n in range(int(first), int(last or first) + 1)]
            names.update(zip(pins, spread(pins, re.sub(r"\s*OD\b", "", title.strip()))))
        out[cm.norm(name)] = names
    return out


def check_build(maps, name):
    b, at = maps["builds"][name], f"build {name}"
    bad = keys(at, b, BUILD, ("feeds", "switched", "shared", "terminated"))
    if bad:
        return bad
    need = lambda ok, text: None if ok else bad.append(f"{at}: {text}")
    need(b["adapter"] in BATCHES[maps["batch"]], f"adapter {b['adapter']} is not in this batch")
    need(b["headers"] and set(b["headers"]) <= set(cm.HEADERS), f"unknown header in {b['headers']}")
    if bad:
        return bad
    for k in ("pulls", "termination", "isolation", "release", "sources"):
        need(b[k], f"{k} is empty")
    bad += [f"{at}: unknown source {s!r}" for s in b["sources"] if s not in maps["sources"]]
    ground, ids = board_contacts(b)
    need(b["ground"] == ground, f"the header ground contacts are {ground}")
    need(b["grounded"] == ids, f"the grounded ID contacts are {ids}")
    for ref, c in b["connectors"].items():
        bad += keys(f"{at}, {ref}", c, ("name", "view", "source", "contacts"))
        need(isinstance(c.get("contacts"), list) and c["contacts"] and all(isinstance(r, str) and r for r in c["contacts"]), f"{ref}: contacts must list the role of each contact in order")
        need(c.get("source") in b["sources"] or (c.get("source") == OWN and "screw terminals" in c.get("name", "")), f"{ref}: no connector evidence {c.get('source')!r}")
    if bad:
        return bad
    # The mating view says what each contact is. Everything below must agree with it.
    mating = cm.mating_roles(b)
    every, fixed = set(mating), {"GND", "return", "open", "external", *cm.RAILS}
    def expect(target, *names):
        if target in mating:                                    # a contact that does not exist is reported below
            need(mating[target] in names, f"{target} is {mating[target]} in the mating view, not {' or '.join(names)}")
    need(every, "no connector")
    roles = collections.defaultdict(list)
    controls = {}
    order = {n for h in b["headers"] for n in cm.HEADERS[h][1]}
    for pin, c in b["channels"].items():
        what = f"{at}, channel {pin}"
        bad += keys(what, c, ("contact", "direction", "names", "conversion"), ("line", "inverts", "targets", "controls", "enable"))
        need(any(numbers(h, pin) == [c.get("contact")] for h in b["headers"]), f"channel {pin}: header contact {c.get('contact')} does not carry it")
        way = cm.WAY.get(pin.rstrip("0123456789"))
        need(c.get("direction") in ("in", "out", "both") and way in (c.get("direction"), "both"), f"channel {pin}: direction {c.get('direction')}, and the board has {way}")
        need(bool(c.get("targets")) != bool(c.get("controls")), f"channel {pin}: needs either target contacts or a control")
        need(bool(c.get("targets")) == bool(c.get("line")) and c.get("line") not in fixed, f"channel {pin}: a channel with target contacts, and only that, names its line")
        need(c.get("names") and set(c.get("inverts", [])) <= set(c["names"]), f"channel {pin}: names no signal, or inverts another one")
        need(all(s in ("+", "-") for s in c.get("targets", {}).values()), f"channel {pin}: a target needs + or -")
        for target, sense in c.get("targets", {}).items():
            roles[target].append(c.get("direction"))
            expect(target, f"{c.get('line')}{sense if len(c['targets']) > 1 else ''}")
        for contact in c.get("controls", {}):
            need(contact.split(".")[0] in b["parts"], f"channel {pin}: controls an unknown part")
            need(c.get("direction") == "out", f"channel {pin}: a control must be an output")
            need(contact not in controls, f"channel {pin}: {contact} already controlled by {controls.get(contact)}")
            controls[contact] = pin
    for pin, c in b["channels"].items():
        if "enable" in c:
            need(c["enable"] in controls.values(), f"channel {pin}: no control output {c['enable']}")
    given = [n for c in b["channels"].values() for n in c.get("names", [])]
    need(len(given) == len(set(given)), "two channels carry the same signal name")
    idle = set(controls.values()) - {c.get("enable") for c in (*b["channels"].values(), *b.get("switched", {}).values())}
    need(not idle, f"no channel or switched supply names the control outputs {sorted(idle)}")
    for target, feed in b.get("switched", {}).items():
        bad += keys(f"{at}, {target}", feed, ("line", "from", "enable", "control"))
        need(feed.get("line") not in fixed, f"{target}: a switched supply needs a line of its own")
        expect(target, feed.get("line"))
        need(feed.get("from") in b.get("feeds", {}), f"{target}: no feed {feed.get('from')}")
        pin = controls.get(feed.get("control"))
        need(pin and pin == feed.get("enable"), f"{target}: no control output {feed.get('enable')} for {feed.get('control')}")
    rails = order & cm.RAILS - {"GND"}
    need(set(b["rails"]) == rails, f"rails must cover {sorted(rails)}")
    for rail, r in b["rails"].items():
        bad += keys(f"{at}, {rail}", r, ("contacts", "targets", "use"), ("supply",))
        need(any(r.get("contacts") == numbers(h, rail) for h in b["headers"]), f"{rail}: wrong header contacts {r.get('contacts')}")
        need(r.get("supply") or not r.get("targets"), f"{rail}: reaches a target contact without the supply permission")
        for target in r.get("targets", []):
            roles[target].append(rail)
            expect(target, rail)
    need(any(b["rails"].get(r, {}).get("supply") for r in ("VCC_IO", "VCC_HV")), "the guard has no reference")
    for role, names in (("returns", ("GND", "return")), ("open", ("open",)), ("feeds", ("external",)), ("switched", ())):
        for target in b.get(role, []):
            roles[target].append(role)
            if names:
                expect(target, *names)
    for pair in b.get("terminated", []):
        if not isinstance(pair, list) or len(pair) != 2 or not all(isinstance(t, str) for t in pair):
            bad.append(f"{at}: terminated contacts must be pairs")
            continue
        for target in pair:
            roles[target].append("terminated")
        ends = [mating.get(target, "") for target in pair]
        need([e[-1:] for e in ends] == ["+", "-"] and ends[0][:-1] == ends[1][:-1], f"{' and '.join(pair)} are not + and - of one pair in the mating view")
    # Only a declared bus contact may combine two roles, one in each direction.
    shared = b.get("shared", [])
    for target in shared:
        uses = roles.get(target, [])
        need(len(uses) == 2 and set(uses) == {"in", "out"}, f"{target}: sharing needs one input and one output")
    clashes = sorted(t for t, uses in roles.items() if len(uses) > 1 and t not in shared)
    need(b["returns"], "no return contact")
    need(set(roles) <= every, f"no such contact: {sorted(set(roles) - every)}")
    need(every <= set(roles), f"contacts without an entry: {sorted(every - set(roles))}")
    need(not clashes, f"contacts with two roles: {clashes}")
    return bad


def check_path(maps, name, label, p, adapter, listed, route):
    """Problems of one path. listed: the program's signals in docs/protocols.md. route: its primary row in routes.py."""
    exact, words = cm.inventory()[1][name]
    at = f"{exact}, {label}"
    bad = keys(at, p, PATH, ("build", "reason") + ("differs", "permission") * (label == "alternative"))
    if bad:
        return bad
    need = lambda ok, text: None if ok else bad.append(f"{at}: {text}")
    need(p["adapter"] == adapter, f"the adapter is {adapter}, not {p['adapter']}")
    need(p["words"] == words, f"{p['words']} words, and the inventory has {words}")
    want = "waiting" if words <= routes.LOADER else "refused"
    need(p["disposition"] == want, f"disposition {p['disposition']!r}, and {words} words give {want!r}")
    need(p["adapter"] == route["adapter"], f"adapter {p['adapter']}, and routes.py has {route['adapter']}")
    need(p["words"] == route["words"], f"{p['words']} words, and routes.py has {route['words']} words")
    need(p["disposition"] == route["status"], f"disposition {p['disposition']!r}, and routes.py has {route['status']!r}")
    need(want == "waiting" or f"{words} words" in p.get("reason", ""), "a refused path needs its word count as the reason")
    need(p["contacts"] in ("proposed", "unavailable"), f"contacts {p['contacts']!r}: a planned path is proposed or unavailable, because it has no schematic")
    need(p["electrical"] in ("not established", "blocked"), "electrical must be 'not established' or 'blocked'")
    need(p["electrical"] != "blocked" or p["contacts"] == "unavailable", "a blocked path cannot be proposed")
    need(p["contacts"] != "unavailable" or p.get("reason", "").replace(f"{words} words, and the loader takes {routes.LOADER}", "").strip("; "), "an unavailable path needs its own reason")
    need((p["contacts"] == "proposed") == ("build" in p), "a proposed path, and only that, names a build")
    for k in ("extent", "equipment", "missing", "sources", "signals", *["differs"] * (label == "alternative")):
        need(p.get(k), f"{k} is empty")
    bad += [f"{at}: unknown source {s!r}" for s in p["sources"] if s not in maps["sources"]]
    for s in p["signals"]:
        what = f"{at}, signal {s.get('signal')}"
        bad += keys(what, s, ("signal", "name", "direction", "drive", "pin", "polarity", "release"), ("inverted",))
    if bad:
        return bad
    sigs, named = p["signals"], labels()[name]
    pins, used = {}, set()
    for s in sigs:
        pin = s["pin"]
        need(pin not in pins, f"duplicate pin {pin}")
        pins[pin] = s
        need(s["signal"] == routes.ON or s["signal"] not in used, f"signal {s['signal']} is there twice")
        used.add(s["signal"])
        if s["signal"] in listed:
            way, drain = listed[s["signal"]]
            need(s["direction"] == way, f"signal {s['signal']}: direction {s['direction']}, and docs/protocols.md has {way}")
            need(s["drive"] == ("input" if way == "in" else "open-drain" if drain else "push-pull"), f"signal {s['signal']}: wrong drive {s['drive']}")
            need(s["signal"] not in named or s["name"] == named[s["signal"]], f"signal {s['signal']} is called {s['name']}, and docs/protocols.md has {named.get(s['signal'])}")
        elif s["signal"] == routes.ON:
            need(s["direction"] == "out" and s["drive"] == "push-pull" and not s.get("inverted"), f"{pin} must be held high")
        else:
            bad.append(f"{at}: signal {s['signal']} is not in docs/protocols.md for this program")
    if bad:
        return bad
    try:
        _, flows = routes.settings(routes.pad_modes(listed), cm.where(sigs))
        need(set(flows) == cm.flows(sigs), "the routing logic would do something else")
    except (KeyError, ValueError) as e:
        bad.append(f"{at}: the routing logic cannot make this path: {e}")
    driven = [s["pin"] for s in sigs if s["pin"].startswith("W") and s["signal"] != routes.ON]
    slow = driven and p["shortest_us"] < WIDE_US
    need(not slow or (p["contacts"], p["electrical"]) == ("unavailable", "blocked"), f"{p['shortest_us']} µs on {', '.join(driven)}: a wide pin takes {WIDE_US} µs or more, so this path is blocked")
    if "build" not in p:
        need("permission" not in p, "only a proposed path asks for a permission")
        return bad
    b = maps["builds"].get(p["build"])
    if b is None:
        return bad + [f"{at}: no build {p['build']!r}"]
    need(b["adapter"] == adapter, f"build {p['build']} belongs to {b['adapter']}")
    more = beyond(b)
    need(p.get("permission", {"headers": [], "supplies": []}) == more, f"{spoken(more)} goes beyond adapters.csv, and the path's permission must name exactly that")
    for s in sigs:
        c = b["channels"].get(s["pin"])
        need(c, f"signal {s['signal']}: build {p['build']} has no channel {s['pin']}")
        if c:
            need(c["direction"] in (s["direction"], "both"), f"signal {s['signal']}: direction {s['direction']}, and channel {s['pin']} is {c['direction']}")
            need("enable" not in c or c["enable"] in pins, f"signal {s['signal']}: nothing controls {c.get('enable')}, which enables this channel")
            # A control is a constant, and a line carries data. What may go where is fixed by the build.
            need((s["signal"] == routes.ON) == bool(c.get("controls")), f"{s['pin']} " + ("is a control and must be held high, not follow " + s["signal"] if c.get("controls") else "carries a line and cannot be held high"))
            need(s["name"] in c["names"], f"{s['pin']} carries {' or '.join(c['names'])}, not {s['name']}")
            need(bool(s.get("inverted")) == (s["name"] in c.get("inverts", [])), f"signal {s['signal']}: the build {'needs' if s['name'] in c.get('inverts', []) else 'does not take'} an inverted {s['name']}")
    for target, feed in b.get("switched", {}).items():
        pin = feed["enable"]
        need(pins.get(pin, {}).get("signal") == routes.ON, f"{target}: nothing controls {pin} to hold the supply on")
    return bad


def problems(maps, batch):
    bad = keys("the map", maps, TOP)
    if bad:
        return bad
    (commit, known), want, (drawn, planned) = cm.inventory(), members(batch), cm.scope()
    if maps["batch"] != batch:
        bad.append(f"the map is for batch {maps['batch']!r}, not {batch!r}")
    if maps["inventory"] != commit:
        bad.append(f"the map is for emulator {maps['inventory']}, and docs/protocols.txt has {commit}")
    for name, owners in want.items():
        if len(owners) != 1:
            bad.append(f"{name}: duplicate assignment to {', '.join(owners)}")
        if name not in known:
            bad.append(f"{name}: assigned but absent from docs/protocols.txt")
    bad += [f"adapter {a} is not a planned one in adapters.csv" for a in BATCHES[batch] if a not in set(planned.values())]
    if bad:
        return bad
    bad += cm.check_sources(maps)
    for name in maps["builds"]:
        bad += check_build(maps, name)
    if bad:
        return bad
    # routes.py emits the primary first. Never let a later alternative replace it.
    rows = collections.defaultdict(list)
    try:
        generated = routes.routes()
    except KeyError as e:
        return [f"routes.py cannot resolve {e} from the assignments"]
    for r, _, _ in generated:
        rows[r["program"]].append(r)
    mapped = {cm.norm(k) for k in cm.load(cm.MAPS.read_text(encoding="utf-8"))["programs"]}
    listed, seen = routes.signals(), set()
    for key, entry in maps["programs"].items():
        name = cm.norm(key)
        if name in seen:
            bad.append(f"duplicate key {key}")
        elif name not in known:
            bad.append(f"unknown key {key}")
        elif name not in want:
            bad.append(f"extra key {key}: {f'{drawn[name]} is drawn' if name in drawn else f'{planned[name]} is outside this batch'}")
        elif key != known[name][0]:
            bad.append(f"{key}: the inventory calls it {known[name][0]}")
        elif not rows[name]:
            bad.append(f"{key}: no primary in routes.py")
        elif name in mapped:
            bad.append(f"{key}: already in the drawn or peripheral maps")
        elif any(r["status"] == "routed" or r["route"] for r in rows[name]):
            bad.append(f"{key}: also counted as a drawn program")
        elif keys(key, entry, ("primary",), ("alternatives",)):
            bad += keys(key, entry, ("primary",), ("alternatives",))
        else:
            for label, p in paths(entry):
                bad += check_path(maps, name, label, p, want[name][0], listed[name][1], rows[name][0])
        seen.add(name)
    bad += [f"missing key {known[n][0]}" for n in want if n not in seen]
    if not bad:
        # Check the saved route inventory with the same rules as the peripheral proposals.
        assigned = {name: {"adapter": owners[0]} for name, owners in want.items()}
        with (HERE / "routes.csv").open(encoding="utf-8", newline="") as f:
            bad += cm.check_batch_routes(assigned, known, listed, csv.DictReader(f))
        used = {p.get("build") for e in maps["programs"].values() for _, p in paths(e)}
        cited = {s for b in maps["builds"].values() for s in b["sources"]} | {s for e in maps["programs"].values() for _, p in paths(e) for s in p["sources"]}
        bad += [f"build {b} has no program" for b in maps["builds"] if b not in used] + [f"source {s} is not used" for s in maps["sources"] if s not in cited]
    return bad


def simulate(maps):
    """Output of the router.v bench for the proposed settings, or None without Icarus Verilog. This routes nothing in routes.csv."""
    if not shutil.which("iverilog"):
        return None
    rows, listed = [], routes.signals()
    for key, entry in maps["programs"].items():
        for label, p in paths(entry):
            # Variants allocate board pins even when the target connector is still unknown.
            if p["contacts"] == "proposed" or "variant" in p:
                pads = routes.pad_modes(listed[cm.norm(key)][1])
                row = {"program": key, "adapter": p.get("variant", f"{label} proposal"), "status": "routed"}
                rows.append((row, *routes.settings(pads, cm.where(cm.signals(maps, p)))))
    return routes.simulate(rows)


# --- written files

def listing(contacts):
    """{"fast": [3, 4]} as text."""
    return "; ".join(f"{h} {v if isinstance(v, str) else ' '.join(map(str, v))}" for h, v in contacts.items())


def rows(maps):
    """One row for each signal of each path, in the order of the inventory."""
    known, given = cm.inventory()[1], {cm.norm(k): v for k, v in maps["programs"].items()}
    for name in (n for n in known if n in given):
        for label, p in paths(given[name]):
            b = maps["builds"].get(p.get("build"), {"headers": [], "channels": {}, "rails": {}, "returns": [], "ground": {}, "grounded": {}})
            for s in p["signals"]:
                c = b["channels"].get(s["pin"], {})
                header = next((h for h in cm.HEADERS if numbers(h, s["pin"])), "")
                yield {**{k: p[k] for k in ("adapter", "words", "disposition", "contacts", "electrical", "shortest_us")}, "program": known[name][0], "path": label, "build": p.get("build", ""),
                       **{k: s[k] for k in ("signal", "name", "direction", "drive", "polarity", "release")}, "inverted": "yes" if s.get("inverted") else "", "board_pin": s["pin"],
                       "header_contact": f"{header} {numbers(header, s['pin'])[0]}", "conversion": c.get("conversion", ""),
                       "target_contacts": " ".join([f"{t}{sense}" for t, sense in c.get("targets", {}).items()] + list(c.get("controls", {}))),
                       "supplies": " ".join(r for r, v in b["rails"].items() if v.get("supply")), "returns": " ".join(b["returns"]), "header_ground": listing(b["ground"]), "id_contacts": listing(b["grounded"]),
                       "reason": p.get("reason", ""), "missing": "; ".join(p["missing"])}


def table(maps):
    f = io.StringIO()
    w = csv.DictWriter(f, COLUMNS, lineterminator="\n")
    w.writeheader()
    w.writerows(rows(maps))
    return f.getvalue()


def tables(maps):
    """{marker: table} for the document."""
    out = {"paths": ["| Program | Path | Emulator signal, header contact, target contacts | Contacts | Loader | Electrical |", "|---|---|---|---|---|---|"],
           "builds": ["| Build | Connector, and the view of its contacts | Supplies | Header ground; ID contacts | Pulls and termination | Isolation | Released |", "|---|---|---|---|---|---|---|"],
           "needs": ["| Program | What it does | Equipment | Why not, or how it differs | Still missing |", "|---|---|---|---|---|"]}
    cells = collections.defaultdict(list)
    for r in rows(maps):
        sign = {"out": "→", "in": "←", "both": "↔"}[r["direction"]]
        targets = ", ".join(t[:-1] + " inverted" if t[-1] == "-" else t.rstrip("+") for t in r["target_contacts"].split()) or "none"
        fit = "fits" if r["disposition"] == "waiting" else f"refused, {r['words']} words"
        where = r["build"] or r["adapter"]
        cells[f"`{r['program']}`", f"{r['path']}: {where}", r["contacts"], fit, r["electrical"]].append(
            f"{'high' if r['signal'] == routes.ON else r['signal']} {r['name']}{' inverted' * bool(r['inverted'])} {sign} {r['header_contact']} {sign} {targets}")
    out["paths"] += [f"| {p} | {a} | {'<br>'.join(s)} | {c} | {fit} | {e} |" for (p, a, c, fit, e), s in cells.items()]
    for name, b in maps["builds"].items():
        seen = "<br>".join(f"{ref}: {c['name']}. {c['view']}. Contacts: {', '.join(f'{i} {r}' for i, r in enumerate(c['contacts'], 1))}" for ref, c in b["connectors"].items())
        out["builds"].append(f"| {name} | {seen} | {', '.join(r for r, v in b['rails'].items() if v.get('supply'))} | {listing(b['ground'])}; ID {listing(b['grounded'])} | {b['pulls']}. Termination: {b['termination']} | {b['isolation']} | {b['release']} |")
    known, given = cm.inventory()[1], {cm.norm(k): v for k, v in maps["programs"].items()}
    for name in (n for n in known if n in given):
        for label, p in paths(given[name]):
            why = ". ".join([p[k] for k in ("reason", "differs") if p.get(k)] + ([f"adapters.csv would also have to allow: {spoken(p['permission'])}"] if "permission" in p else []))
            out["needs"].append(f"| `{known[name][0]}`{', alternative' * (label == 'alternative')} | {p['extent']} | {p['equipment']} | {why[:1].upper() + why[1:]} | {'<br>'.join(p['missing'])} |")
    return {k: "\n".join(v) for k, v in out.items()}


def document(text, maps):
    for mark, body in tables(maps).items():
        text, n = re.subn(rf"<!-- {mark} -->\n.*?<!-- end -->", lambda _: f"<!-- {mark} -->\n{body}\n<!-- end -->", text, count=1, flags=re.S)
        if n != 1:
            raise cm.Bad(f"the document has no {mark} marker")
    return text


def report(batch, maps):
    """Counts for the batch and the settings sent to the routing test."""
    if batch not in BATCHES:
        return f"planned/{batch}: {variants.counts(maps)[1]}", sum(len(paths(e)) for e in maps["programs"].values())
    first, every = [e["primary"] for e in maps["programs"].values()], [p for e in maps["programs"].values() for _, p in paths(e)]
    n = lambda some, k, v: sum(p[k] == v for p in some)
    line = (f"{batch}: {len(first)} of {len(members(batch))} planned programs, {len(every) - len(first)} alternatives. Primary paths: {n(first, 'contacts', 'proposed')} proposed, {n(first, 'contacts', 'unavailable')} "
             f"unavailable; {n(first, 'disposition', 'waiting')} waiting, {n(first, 'disposition', 'refused')} refused. 0 traced, 0 routed. {len(cm.scope()[1]) - len(first)} planned programs are outside this batch")
    return line, n(every, "contacts", "proposed")


def run(batch, write=False, maps=None, csv_text=None, *, folder=None, taken=None):
    """(problems, lines to print) of one batch. The tests pass another map or table."""
    source, sheet, doc = files(batch, folder)
    try:
        maps = cm.load(source.read_text(encoding="utf-8") if maps is None else maps)
        if batch in BATCHES:
            bad = problems(maps, batch)
        else:
            bad = variants.check_batch(maps)
            if taken is not None:
                for group in maps.get("groups", []):
                    if group in taken:
                        bad.append(f"{group} is also in planned/{taken[group]}.json")
                    else:
                        taken[group] = batch
        if bad:
            return bad, []
        summary, count = report(batch, maps)
        out = simulate(maps)
        if out is None:
            result = "skipped: the logic simulation of the proposed settings needs Icarus Verilog"
        else:
            # Icarus can exit cleanly before the assertions or print a $finish notice after PASS.
            lines = out.splitlines()
            if any(line.startswith("FAIL") for line in lines):
                return lines, []
            if "PASS" not in lines:
                return lines + ["routing simulation ended without PASS"], []
            kind = "proposed settings" if batch in BATCHES else "variant settings"
            result = f"PASS: {count} {kind} in router.v, logic simulation only"

        text = doc.read_text(encoding="utf-8")
        if batch in BATCHES:
            rows, page = table(maps), document(text, maps)
        else:
            rows, page = variants.table(maps), variants.document(text, batch, maps)
        if write:
            sheet.write_text(rows, encoding="utf-8")
            doc.write_text(page, encoding="utf-8")
        else:
            now = sheet.read_text(encoding="utf-8") if csv_text is None else csv_text
            bad = [f"{f.name} is out of date: run planned_maps.py" for f, a, b in ((sheet, now, rows), (doc, text, page)) if a != b]
    except (cm.Bad, OSError) as e:
        return [str(e)], []
    return bad, [summary, result]


def run_all(check, folder=None):
    """Run every batch, keeping each adapter in just one file."""
    names = {p.stem for p in (folder or HERE / "planned").glob("*.json")}
    if folder is None:  # Deleting a whole batch must fail the normal check.
        names.update(BATCHES)
        names.add("usb-audio-timing")
    if not names:
        return [f"no planned maps in {folder}"], []
    taken = {g: b for b, groups in BATCHES.items() for g in groups}
    bad, lines = [], []
    for batch in sorted(names):
        issues, info = run(batch, write=not check, folder=folder, taken=taken)
        bad.extend(f"planned/{batch}.json: {x}" for x in issues)
        lines.extend(info)
    if not bad and folder is None:
        remaining = sum(len(row["programs"].split()) for g, row in variants.groups().items() if g not in taken)
        lines.append(f"{remaining} planned programs outside contact-maps.json and planned/")
    return bad, lines


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--check", action="store_true")
    a.add_argument("--folder", type=Path, help="other map files, for the tests")
    a = a.parse_args(argv)
    bad, lines = run_all(a.check, a.folder)
    print("\n".join(bad or lines))
    return int(bool(bad))


if __name__ == "__main__":
    raise SystemExit(main())
