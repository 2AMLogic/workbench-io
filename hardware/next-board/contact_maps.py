#!/usr/bin/env python3
"""Check the contact maps, and write the tables made from them. Needs kicad-cli.

  contact_maps.py           write contact-maps.csv and the table in docs/contact-maps.md
  contact_maps.py --check   exit 1 if a map is wrong or missing, or if a written file is out of date

Both also do the planned maps in planned/, through planned_maps.py, which needs no KiCad. With --maps only the given file is read.
contact-maps.json is written by hand. Format: docs/contact-maps.md. Each statement in it is compared with a second source:
program names and lengths with docs/protocols.txt, signal directions with docs/protocols.md, routing with routes.py, and contacts,
converters, pulls and termination with netlists exported from the KiCad schematics. This is evidence about drawings. Nothing has been built.
"""
import argparse, csv, filecmp, io, json, re, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check, design as d, routes                               # noqa: E402

ROOT = HERE.parents[1]
MAPS, TABLE, DOC, INVENTORY = HERE / "contact-maps.json", HERE / "contact-maps.csv", ROOT / "docs/contact-maps.md", ROOT / "docs/protocols.txt"
HEADERS = {"fast": ("FAST PINS", d.FAST_HEADER), "wide": ("WIDE PINS", d.WIDE_HEADER)}
WAY = {"UIO": "both", "UO": "out", "UI": "in", "W": "both", "TXP": "out", "TXN": "out"}     # what each bank of the board is for
# Signal paths inside parts: value -> [(from pin, to pin, sense)]. A minus inverts. Sources: docs/contact-maps.md
both = lambda *pairs: [(a, b, "+") for p in pairs for a, b in (p, p[::-1])]
TX_GATES = (("1", "2", "3"), ("4", "5", "6"), ("10", "9", "8"), ("13", "12", "11"))  # /OE, A, Y
THROUGH = {
    "SN74LXC1T45DCK": both(("3", "4")),
    "SN74LXC8T245PW": [(str(21 - n), str(3 + n), "+") for n in range(8)],
    "TMUX7462FRRP": both(("1", "16"), ("4", "5"), ("12", "13"), ("9", "8")),
    "TMUX7219DGK": [("6", "1", "+")],                           # SEL high picks pin 8. Used only where pin 8 is the high supply
    "TLV3202DGK": [("3", "1", "+"), ("5", "7", "+")],
    "SN74LV4T125PW": [(a, y, "+") for _, a, y in TX_GATES],
    "THVD1450D": [("4", "6", "+"), ("4", "7", "-"), ("6", "1", "+"), ("7", "1", "-")],
    "TCAN1044VD": [("1", "7", "-"), ("1", "6", "+"), ("7", "4", "-"), ("6", "4", "+")],
}
# Pins that must be tied for the paths above to work: receivers on, normal mode, high level on the high supply
TIED = {"THVD1450D": {"2": "GND", "5": "GND", "8": "VCC_IO"}, "TCAN1044VD": {"2": "GND", "3": "5V_SW", "5": "VCC_IO", "8": "GND"}}
# Mating contact -> footprint pad, where the numbers differ or a transformer lies between
PADS = {"Pmod": {str(c): str(13 - 2 * c if c < 7 else 26 - 2 * c) for c in range(1, 13)}, "RJ45": {"1": "1", "2": "2"}}
RAILS = {"GND", "GND_H", "VCC_IO", "5V_SW", "VCC_HV", "VREF", "VL", "VP", "VN", "VFP", "VCLAMP", "VWH", "VWL", "+3V3", "+3V3_H", "5V_IO", "VTH", "TX_CT"}
COLUMNS = ["program", "path", "adapter", "words", "disposition", "contacts", "electrical", "signal", "name", "direction", "drive", "inverted", "while", "polarity",
           "board_pin", "header_contact", "conversion", "target_contacts", "release", "reason"]
norm = lambda name: name.removesuffix(".asm")


class Bad(Exception):
    """The map file cannot be read."""


def load(text):
    def pairs(items):
        out = {}
        for k, v in items:
            if k in out:
                raise Bad(f"duplicate key {k}")
            out[k] = v
        return out
    try:
        return json.loads(text, object_pairs_hook=pairs)
    except ValueError as e:
        raise Bad(f"not valid JSON: {e}")


def inventory():
    """(emulator commit, {program without .asm: (exact name, words)})"""
    lines = INVENTORY.read_text(encoding="utf-8").splitlines()
    rows = [x.split() for x in lines[1:] if x.split()]
    return lines[0].strip(), {norm(r[-2]): (r[-2], int(r[-1])) for r in rows}


def scope():
    """({program: drawn adapter or port}, {program: planned adapter})"""
    drawn = {p: a["adapter"] for a in d.adapters() if a["set"] for p in a["programs"].split()} | {p: port for port, v in d.PORTS.items() for p in v.split()}
    return drawn, {p: a["adapter"] for a in d.adapters() if not a["set"] for p in a["programs"].split()}


def netlists(maps):
    """{"": next board, folder: adapter}, each {ref: (value, {pin: net})}, exported now from the saved schematics."""
    out = {"": check.export()}
    with tempfile.TemporaryDirectory() as t:
        for folder in sorted({a["folder"] for a in maps["adapters"].values() if a.get("folder")}):
            f = Path(t) / f"{folder}.net"
            subprocess.run(["kicad-cli", "sch", "export", "netlist", "-o", str(f), str(HERE / f"adapters/{folder}/{folder}.kicad_sch")], check=True, capture_output=True)
            out[folder] = check.read(f)
    return out


def reach(parts, start):
    """{net: {senses}} for every net that a level on start passes to, through resistors and the parts in THROUGH."""
    links = {}
    for ref, (value, pins) in parts.items():
        ways = both(("1", "2")) if re.fullmatch(r"R\d+", ref) else THROUGH.get(value, [])
        if value == "TMUX7219DGK" and (pins["2"], pins["8"]) != ("VWL", "VWH"):
            ways = []
        for a, b, sense in ways:
            if not {pins.get(a), pins.get(b)} & (RAILS | {None}):
                links.setdefault(pins[a], []).append((pins[b], sense))
    seen, todo = {start: {"+"}}, [(start, "+")]
    while todo:
        net, sense = todo.pop()
        for to, turn in links.get(net, []):
            new = "+" if sense == turn else "-"
            if new not in seen.setdefault(to, set()):
                seen[to].add(new); todo.append((to, new))
    return seen


# --- the parts of the map that need no netlist

def signals(maps, path):
    s = path.get("signals", [])
    return maps["bindings"].get(s, []) if isinstance(s, str) else s


def flows(sigs):
    """The map's signals in the form of routes.settings(): {(board pin, emulator signal, kind, enable, inverted)}"""
    kind = lambda s: "in" if s["direction"] == "in" else "both" if s["drive"] == "open-drain" else "out"
    return {(s["pin"], s["signal"], kind(s), s.get("while"), bool(s.get("inverted"))) for s in sigs if s.get("pin")}


def where(sigs):
    """The same as an argument for routes.settings()."""
    return {s["pin"]: (s["signal"], s["while"]) if s.get("while") else "~" * bool(s.get("inverted")) + s["signal"] for s in sigs if s.get("pin")}


def check_signals(sigs, adapter, channels, listed, routed, loose, need):
    """Compare a path's signals with docs/protocols.md, the adapter's channels and the routing. routed: flows of routes.py, or None to ask
    the router which settings it would use. loose: the path says that something is missing, so a driver may lack its enable."""
    need(sigs, "no signals")
    for s in sigs:
        what = f"signal {s.get('signal')}"
        for k in ("signal", "name", "direction", "drive", "polarity", "release"):
            need(s.get(k), f"{what}: {k} is missing")
        need("pin" in s, f"{what}: pin is missing")
        if "pin" not in s or not all(s.get(k) for k in ("signal", "direction", "drive")):
            return
        need(s["drive"] in ("input", "push-pull", "open-drain"), f"{what}: unknown drive {s['drive']}")
        need((s["direction"] == "in") == (s["drive"] == "input"), f"{what}: drive {s['drive']} does not fit direction {s['direction']}")
        if s["signal"] in listed:
            need(s["direction"] == listed[s["signal"]][0], f"{what}: direction {s['direction']}, and docs/protocols.md has {listed[s['signal']][0]}")
        else:
            need(s["signal"] == routes.ON or s.get("extra"), f"{what} is not in docs/protocols.md for this program")
        if s["pin"] is None:
            need(any(x.get("while") == s["signal"] for x in sigs), f"{what} has no board pin and enables nothing")
            continue
        c = channels.get(s["pin"])
        if c is None:
            need(False, f"{what}: {adapter} has no channel {s['pin']}")
            continue
        need(c.get("direction") in (s["direction"], "both"), f"{what}: direction {s['direction']}, and channel {s['pin']} is {c.get('direction')}")
        if c.get("enable") and s["direction"] != "in":
            need(any(x.get("pin") == c["enable"] for x in sigs) or loose, f"{what}: nothing controls {c['enable']}, which enables this driver")
    for p in listed:
        need(any(s["signal"] == p for s in sigs), f"signal {p} is not in the map")
    if routed is None and adapter != "RJ45":
        # Programs without a route row are compared with the modes that the router would use for the inventory signals.
        try:
            _, proposed = routes.settings(routes.pad_modes(listed), where(sigs))
            routed = set(proposed)
        except (KeyError, ValueError) as e:
            need(False, f"the routing logic cannot make this path: {e}")
    if routed is not None:
        actual = flows(sigs)
        need(actual == routed, f"routing differs from routes.py: {sorted(actual ^ routed, key=str)}")


def check_path(maps, name, label, path, listed, routed):
    """Problems of one path. listed: the program's signals in docs/protocols.md. routed: its flows in routes.py, or None."""
    exact, words = inventory()[1][name]
    at, bad = f"{exact}, {label}", []
    need = lambda ok, text: None if ok else bad.append(f"{at}: {text}")
    for k in ("adapter", "disposition", "contacts", "electrical", "signals", "extent", "equipment", "sources"):
        need(path.get(k), f"{k} is missing")
    a = maps["adapters"].get(path.get("adapter"))
    if a is None:
        return bad + [f"{at}: no adapter {path.get('adapter')!r} in the map"]
    need(path.get("words") == words, f"{path.get('words')} words, and the inventory has {words}")
    fits = words <= routes.LOADER
    need(path.get("disposition") == ("available" if fits else "refused"), f"disposition {path.get('disposition')!r} does not fit {words} words")
    need(fits or f"{words} words" in path.get("reason", ""), "a refused path needs its word count as the reason")
    need(path.get("contacts") in ("traced", "partial"), "contacts must be traced or partial")
    need((path.get("contacts") == "partial") == bool(path.get("missing")), "a partial path, and only that, lists what is missing")
    need(path.get("electrical") in ("not established", "blocked"), "electrical must be 'not established' or 'blocked'")
    need(path.get("electrical") != "blocked" or path.get("reason"), "a blocked path needs a reason")
    for s in path.get("sources") or []:
        need(s in maps["sources"], f"unknown source {s!r}")
    check_signals(signals(maps, path), path["adapter"], a["channels"], listed, routed, path.get("contacts") == "partial", need)
    return bad


def check_programs(maps):
    bad, (commit, known), (drawn, planned) = [], inventory(), scope()
    if maps.get("inventory") != commit:
        bad.append(f"the map is for emulator {maps.get('inventory')}, and docs/protocols.txt has {commit}")
    if set(drawn) | set(planned) != set(known) or set(drawn) & set(planned):
        bad.append("adapters.csv and docs/protocols.txt do not list the same programs once each")
    found, listed = {}, routes.signals()
    for key, entry in maps["programs"].items():
        name = norm(key)
        if name in found:
            bad.append(f"duplicate key {key}")
        elif name in planned:
            bad.append(f"{key}: out of scope, {planned[name]} is planned and not drawn")
        elif name not in drawn:
            bad.append(f"unknown key {key}")
        found[name] = entry
    bad += [f"missing key {known[n][0]}" for n in drawn if n not in found]
    made = {(r["program"], r["adapter"]): set(fl) for r, _, fl in routes.routes() if r["status"] == "routed"}
    for name, entry in found.items():
        if name not in drawn:
            continue
        paths = [("primary", entry.get("primary") or {})] + [("alternative", p) for p in entry.get("alternatives", [])]
        want = sorted(a for p, a, _ in routes.ALSO if p == name)
        have = sorted(str(p.get("adapter")) for _, p in paths[1:])
        bad += [f"{known[name][0]}: undeclared alternative {a}, routes.ALSO does not have it" for a in have if a not in want]
        bad += [f"{known[name][0]}: missing alternative {a}" for a in want if a not in have]
        bad += [f"{known[name][0]}: alternative {a} is there twice" for a in set(have) if have.count(a) > 1]
        if paths[0][1].get("adapter") != drawn[name]:
            bad.append(f"{known[name][0]}: the primary adapter is {drawn[name]}, not {paths[0][1].get('adapter')}")
        for label, p in paths:
            bad += check_path(maps, name, label, p, listed[name][1], made.get((name, p.get("adapter"))))
        if drawn[name] == "RJ45":
            pair = paths[0][1].get("with")
            other = set(d.PORTS["RJ45"].split()) - {name}
            if not isinstance(pair, str) or {norm(pair)} != other:
                bad.append(f"{known[name][0]}: needs the other half of the pair in 'with'")
    return bad


# --- the parts that are compared with netlists

def check_transmitter(n):
    """Reachability alone cannot tell whether both branches drive each leg of the pair."""
    bad = []
    need = lambda ok, text: None if ok else bad.append(f"RJ45: {text}")
    # With both adapter IDs zero, the external VREF input is the only source for the guard.
    selector = {"1": "VREF_A0", "16": "VREF_A1", "15": "GND", "2": "+3V3", "4": "VREF_R", "8": "VREF_SEL"}
    need(n.pull("VREF", "VREF_R") and any(v == "TMUX1108PW" and selector.items() <= p.items() for v, p in n.parts.values()),
         "external VREF must reach the reference selector at address 0")

    # TX_EN is a signal setting. The guard enables its latch, then the FET pulls all four /OE pins low.
    slot, bit = divmod(d.SIGNAL_BITS.index("TX_EN"), 8)
    data = f"CHAIN_S{slot - 1}" if slot else "S_MOSI"
    output = ("15", "1", "2", "3", "4", "5", "6", "7")[bit]
    latches = [p for v, p in n.parts.values() if v == "74HC595PW" and p.get("14") == data and p.get(output) == "TX_EN"]
    latch_controls = {"10": "+3V3", "11": "S_SCK", "12": "RCLK_SIG_G", "13": "OUT_EN_N"}
    need(len(latches) == 1 and latch_controls.items() <= latches[0].items(),
         "TX_EN must come from the guard-controlled signal latch")
    need(any(v == "2N7002" and p == {"1": "TX_EN", "2": "GND", "3": "TX_EN_N"} for v, p in n.parts.values()),
         "TX_EN must pull TX_EN_N low through the FET")
    need(n.pull("TX_EN", "GND") and n.pull("TX_EN_N", "+3V3"), "TX_EN and TX_EN_N must rest off")

    buffers = [p for v, p in n.parts.values() if v == "SN74LV4T125PW"]
    if len(buffers) != 1:
        return bad + ["RJ45: expected one SN74LV4T125PW"]
    pins = buffers[0]
    need(pins.get("14") == "5V_IO" and pins.get("7") == "GND", "wrong buffer supply")
    for oe, _, _ in TX_GATES:
        need(pins.get(oe) == "TX_EN_N", f"buffer enable pin {oe} must be on TX_EN_N")
    jack = n.parts.get("J9", ("", {}))[1]
    for leg, pad in (("TXP", "1"), ("TXN", "2")):
        outputs = [pins.get(y) for _, a, y in TX_GATES if pins.get(a) == leg]
        need(len(outputs) == len(set(outputs)) == 2, f"{leg} needs two distinct buffer outputs")
        for net in outputs:
            ends = n.on.get(net, [])
            need(len(ends) == 2 and any(r.startswith("R") and v == "78.7" and set(n.parts[r][1].values()) == {net, jack.get(pad)}
                                        for r, v, _ in ends), f"{net} needs its own 78.7 ohm resistor to J9:{pad}")
    return bad


def check_adapter(maps, name, boards):
    a, bad = maps["adapters"][name], []
    need = lambda ok, text: None if ok else bad.append(f"{name}: {text}")
    for k in ("connectors", "channels", "returns", "rails", "reference", "pull_ups", "release", "sources"):
        need(a.get(k) is not None and a.get(k) != "", f"{k} is missing")
    if bad:
        return bad
    for s in a["sources"]:
        need(s in maps["sources"], f"unknown source {s!r}")
    row = next((x for x in d.adapters() if x["adapter"] == name), None)
    main, own = boards[""], boards[a["folder"]] if a["folder"] else boards[""]
    need(a["header"] == (row["header"] if row else None), f"header {a['header']} differs from adapters.csv")
    for ref, c in a["connectors"].items():
        need(c.get("name") and c.get("view"), f"{ref} needs a name and a mating view")
        need(c.get("pads") == PADS.get(name), f"{ref}: mating contacts and footprint pads do not match the connector's numbering")
        need(ref in own, f"{ref} is not in the schematic")

    def pad(contact):
        """J2.1 is mating contact 1, J2:1 is footprint pad 1. Returns (ref, pad)."""
        match = re.fullmatch(r"(J\d+)([.:])(\w+)", contact)
        if not match:
            raise Bad(f"{name}: invalid contact {contact!r}")
        ref, mark, n = match.groups()
        pads = a["connectors"].get(ref, {}).get("pads")
        if mark == "." and pads is not None:
            if n not in pads:
                raise Bad(f"{name}: {contact} has no pad mapping to the schematic")
            return ref, pads[n]
        return ref, n

    def net(contact):
        ref, n = pad(contact)
        return own.get(ref, ("", {}))[1].get(n)

    used = []
    if row:
        title, order = HEADERS[row["header"]]
        board = next(p for v, p in main.values() if v.startswith(title))
        mine = own["J1"][1]
        for i, n in enumerate(order):                           # the two halves of the header carry the same net on the same number
            if n != "KEY" and not n.startswith("ID"):
                need(board[str(i + 1)] == (f"P_{n}" if n in d.FAST + d.WIDE else n) and mine[str(i + 1)] == n, f"header contact {i + 1} is not {n} on both sides")
        rails = (set(order) & RAILS) - {"GND"}
        need(set(a["rails"]) == rails, f"rails must cover {sorted(rails)} on the {a['header']} header")
        for rail, r in a["rails"].items():
            numbers = [i for i, n in enumerate(order, 1) if n == rail]
            need(sorted(r.get("header") or []) == numbers, f"{rail}: header contacts must be {numbers}")
            need(r.get("supply", False) is (rail in row["supplies"].split()), f"{rail}: supply permission differs from adapters.csv")
    # On a THVD1450, pin 3 enables the driver whose data is on pin 4.
    enables = set()
    for ref, (value, pins) in own.items():
        if value != "THVD1450D":
            continue
        pin, enable, control = pins.get("4"), pins.get("3"), f"{ref}.3"
        enables.add(pin)
        need(enable and a["channels"].get(pin, {}).get("enable") == enable, f"{pin}: enable must be {enable} at {control}")
        need(control in a["channels"].get(enable, {}).get("controls", {}), f"{enable} must control {control}")
    for pin, c in a["channels"].items():
        bank = pin if pin.startswith("TX") else pin.rstrip("0123456789")
        what = f"channel {pin}"
        for k in ("direction", "conversion"):
            need(c.get(k), f"{what}: {k} is missing")
        need(c.get("targets") or c.get("controls"), f"{what}: no target contact")
        start, back = pin, pin
        if row:
            need(mine.get(str(c.get("contact"))) == pin, f"{what}: header contact {c.get('contact')} carries {mine.get(str(c.get('contact')))}")
            # on the board, from the routing chip to the header and back
            out, heard = (f"WD_SEL{pin[1]}", f"W_RD{pin[1]}") if bank == "W" else (f"D_{pin}", f"D_{pin}")
            if WAY[bank] != "in":
                need(reach(main, out).get(f"P_{pin}") == {"+"}, f"{what}: no path on the board from {out} to the header")
            if WAY[bank] != "out":
                need(reach(main, f"P_{pin}").get(heard) == {"+"}, f"{what}: no path on the board from the header to {heard}")
        # from the header, or the routing chip for the RJ45, to the connector
        sent, got, heard = reach(own, start), {}, {}
        for ref in a["connectors"]:
            for p, n in own.get(ref, ("", {}))[1].items():
                if n in sent and n not in RAILS:
                    got[ref, p] = sent[n]
                elif not n.startswith("unconnected") and n not in RAILS and back in reach(own, n):
                    heard[ref, p] = reach(own, n)[back]
                if n == pin:
                    heard[ref, p] = {"+"}
        can = "both" if got and heard else "out" if got or c.get("controls") else "in"
        can = WAY[bank] if can == "both" else can
        need(c.get("direction") == can, f"{what}: direction {c.get('direction')}, and the schematic has {can}")
        need(all("." in t for t in c.get("targets", {})), f"{what}: give mating contacts for signal targets")
        said = {pad(t): {sense} for t, sense in c.get("targets", {}).items()}
        true = got if can != "in" else heard
        need(said == true, f"{what}: target contacts {show(said)}, and the schematic has {show(true)}")
        used += said
        for part, _ in c.get("controls", {}).items():
            ref, n = part.split(".")
            need(own.get(ref, ("", {}))[1].get(n) == pin, f"{what}: {part} is not on this net")
        need(not c.get("enable") or pin in enables, f"{what}: no driver enable in the schematic")
    for rail, r in a["rails"].items():
        need(r.get("use"), f"{rail}: use is missing")
        for t in r.get("targets", []):
            need(net(t) == rail, f"{rail}: {t} carries {net(t)}")
            used.append(pad(t))
    for t in a["returns"]:
        need(net(t) == "GND", f"return {t} carries {net(t)}")
        used.append(pad(t))
    for t in a.get("open", []):
        need(str(net(t)).startswith("unconnected"), f"open contact {t} carries {net(t)}")
        used.append(pad(t))
    every = [(ref, p) for ref in a["connectors"] for p in own.get(ref, ("", {}))[1]]
    need(set(used) == set(every), f"contacts without an entry: {show(dict.fromkeys(set(every) - set(used), ''))}")
    if a["folder"]:
        loose = {r for r, (v, p) in own.items() if r[0] == "J"} - {"J1", *a["connectors"], *a.get("jumpers", {}), *(t["jumper"] for t in a.get("termination", []))}
        need(not loose, f"connectors without an entry: {sorted(loose)}")
        need({r: v for r, (v, _) in own.items() if r[0] == "U"} == a.get("parts", {}), "converter parts differ from the schematic")
        for ref, (value, pins) in own.items():
            for n, tie in TIED.get(value, {}).items():
                need(pins[n] == tie, f"{ref} pin {n} carries {pins[n]}, not {tie}")
        left = {tuple(sorted(p.values())) + (v,) for r, (v, p) in own.items() if re.fullmatch(r"R\d+", r)}
        for pin, (ohms, rail) in a.get("pulls", {}).items():
            need(tuple(sorted((pin, rail))) + (ohms,) in left, f"no {ohms} resistor from {pin} to {rail}")
            left.discard(tuple(sorted((pin, rail))) + (ohms,))
        for t in a.get("termination", []):
            one, two = (net(x) for x in t["across"])
            link = own.get(t["jumper"], ("", {}))[1]
            r = tuple(sorted((str(one), str(link.get("1"))))) + (t["ohms"],)
            need(r in left and link.get("2") == two, f"termination at {t['jumper']} differs from the schematic")
            left.discard(r)
        need(not left, f"resistors without an entry: {sorted(left)}")
        for ref, nets in a.get("jumpers", {}).items():
            need(sorted(own.get(ref, ("", {}))[1].values()) == sorted(nets), f"jumper {ref} does not join {nets}")
    return bad


def show(contacts):
    return ", ".join(f"{r}:{p}{'/'.join(sorted(s)) if s else ''}" for (r, p), s in sorted(contacts.items())) or "none"


def check_sources(maps):
    return [f"source {k}: {f} is missing" for k, s in maps["sources"].items() for f in ("title", "revision", "where", "url") if not s.get(f)]


def problems(maps, boards):
    bad = [f"the map has no {k}" for k in ("inventory", "methods", "sources", "adapters", "bindings", "programs") if not maps.get(k)]
    if bad:
        return bad
    main = check.Net(boards[""])
    bad += check.driver_problems(main) + check_transmitter(main)
    want = {a["adapter"] for a in d.adapters() if a["set"]} | set(d.PORTS)
    bad += [f"adapter {a}: only in the {'map' if a in maps['adapters'] else 'drawings'}" for a in sorted(want ^ set(maps["adapters"]))]
    for name in sorted(want & set(maps["adapters"])):
        bad += check_adapter(maps, name, boards)
    return bad + check_sources(maps) + check_programs(maps)


def drawings():
    """Adapter schematics that differ from their generator, or None without KiCad's Python and symbols."""
    try:
        import adapter_boards
        with tempfile.TemporaryDirectory() as t:
            return [f"adapters/{n}/{n}.kicad_sch" for n in adapter_boards.ADAPTERS
                    if not filecmp.cmp(adapter_boards.schematic(n, Path(t)), HERE / f"adapters/{n}/{n}.kicad_sch", shallow=False)]
    except (ImportError, FileNotFoundError):
        return None


# --- written files

def rows(maps):
    """One row for each signal of each path, in the order of the inventory."""
    known, given = inventory()[1], {norm(k): v for k, v in maps["programs"].items()}
    for name in (n for n in known if n in given):
        entry = given[name]
        for label, p in [("primary", entry["primary"])] + [("alternative", x) for x in entry.get("alternatives", [])]:
            a = maps["adapters"][p["adapter"]]
            for s in signals(maps, p):
                c = a["channels"].get(s["pin"], {})
                reason = "; ".join(x for x in (p.get("reason"), p.get("missing") and "missing: " + p["missing"]) if x)
                yield {**{k: p[k] for k in ("adapter", "words", "disposition", "contacts", "electrical")}, "program": known[name][0], "path": label, "reason": reason,
                       **{k: s.get(k) or "" for k in ("signal", "name", "direction", "drive", "while", "polarity", "release")}, "inverted": "yes" if s.get("inverted") else "",
                       "board_pin": s["pin"] or "", "header_contact": f"{a['header']} {c['contact']}" if c.get("contact") else "", "conversion": c.get("conversion", ""),
                       "target_contacts": " ".join([f"{t}{sense}" for t, sense in c.get("targets", {}).items()] + list(c.get("controls", {})))}


def table(maps):
    f = io.StringIO()
    w = csv.DictWriter(f, COLUMNS, lineterminator="\n")
    w.writeheader()
    w.writerows(rows(maps))
    return f.getvalue()


def summary(maps):
    """The table in docs/contact-maps.md: one row for each path."""
    lines, cells = ["| Program | Path | Emulator signal, header contact, target contacts | Contacts | Loader | Electrical |", "|---|---|---|---|---|---|"], {}
    for r in rows(maps):
        sign = {"out": "→", "in": "←", "both": "↔"}[r["direction"]]
        targets = ", ".join(t[:-1] + " inverted" if t[-1] == "-" else t.rstrip("+") for t in r["target_contacts"].split())
        text = f"{'high' if r['signal'] == routes.ON else r['signal']} {r['name']}"
        if r["board_pin"]:
            text += f"{' inverted' * bool(r['inverted'])} {sign} {r['header_contact'] or r['board_pin']} {sign} {targets}"
        fit = "fits" if r["disposition"] == "available" else f"refused, {r['words']} words"
        cells.setdefault((f"`{r['program']}`", r["adapter"], r["contacts"], fit, r["electrical"]), []).append(text)
    return "\n".join(lines + [f"| {p} | {a} | {'<br>'.join(s)} | {c} | {fit} | {e} |" for (p, a, c, fit, e), s in cells.items()])


def document(text, maps):
    text, n = re.subn(r"<!-- maps -->\n.*?<!-- end -->", lambda m: f"<!-- maps -->\n{summary(maps)}\n<!-- end -->", text, count=1, flags=re.S)
    if n != 1:
        raise Bad(f"{DOC.name} has no maps marker")
    return text


def stale(maps, csv_text, doc_text):
    return [f"{f} is out of date: run contact_maps.py" for f, now, want in (("contact-maps.csv", csv_text, table(maps)), ("docs/contact-maps.md", doc_text, document(doc_text, maps))) if now != want]


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--check", action="store_true")
    a.add_argument("--maps", type=Path, help="another map file, for the tests. Leaves out the planned maps")
    a.add_argument("--table", type=Path, default=TABLE, help="another written table, for the tests")
    a = a.parse_args(argv)
    planned, lines = [], []
    if not a.maps:
        import planned_maps                                     # it imports this file
        planned, lines = planned_maps.run(a.check)
    try:
        maps = load((a.maps or MAPS).read_text(encoding="utf-8"))
        bad = problems(maps, netlists(maps))
        if not bad and a.check:
            bad = stale(maps, a.table.read_text(encoding="utf-8"), DOC.read_text(encoding="utf-8"))
        old = drawings()
        bad += [f"{f} differs from adapter_boards.py" for f in old or []]
    except Bad as e:
        bad, old = [str(e)], []
    except FileNotFoundError as e:
        bad, old = [f"cannot check: {e.filename} not found"], []
    for x in bad + planned:
        print(x)
    if bad or planned:
        return 1
    if not a.check:
        a.table.write_text(table(maps), encoding="utf-8")
        DOC.write_text(document(DOC.read_text(encoding="utf-8"), maps), encoding="utf-8")
    paths = [p for e in maps["programs"].values() for p in (e["primary"], *e.get("alternatives", []))]
    n = lambda k, v: sum(p[k] == v for p in paths)
    print(f"{len(maps['programs'])} programs, {len(paths)} paths: {n('disposition', 'available')} available, {n('disposition', 'refused')} refused; contacts of {n('contacts', 'traced')} traced and "
          f"{n('contacts', 'partial')} partial; {n('electrical', 'blocked')} blocked electrically. {len(scope()[1])} programs wait for an adapter drawing")
    print("\n".join(lines), end="\n" * bool(lines))
    if old is None:
        print("skipped: comparing the adapter schematics with adapter_boards.py needs KiCad's Python (pcbnew) and KICAD_SYMBOL_DIR")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
