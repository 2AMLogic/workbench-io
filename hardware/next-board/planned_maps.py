#!/usr/bin/env python3
"""Check the contact maps of planned adapters, and write the tables made from them. Needs no KiCad.

  planned_maps.py           write planned/*.csv and the tables in docs/planned-maps.md
  planned_maps.py --check   exit 1 if a map is wrong or missing, or if a written file is out of date

Each file planned/<batch>.json is written by hand and covers whole adapters of adapters.csv that are not drawn yet. Format:
docs/planned-maps.md. contact_maps.py runs this too. Names, lengths, directions, header contacts, supply permissions and the settings of
the routing logic are compared with the same sources as the drawn maps. There is no schematic, so target contacts are only checked against
the connector that the map itself declares. A planned path is never "traced", and its program stays waiting or refused in routes.csv.
"""
import argparse, csv, io, re, shutil, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import contact_maps as cm, design as d, routes                  # noqa: E402

FOLDER, DOC = HERE / "planned", cm.ROOT / "docs/planned-maps.md"
HEADERS = {"fast": d.FAST_HEADER, "wide": d.WIDE_HEADER}
DIFFERS = ("connector", "physical layer", "permission")
COLUMNS = ["program", "path", "differs", "adapter", "variant", "words", "disposition", "contacts", "electrical", "signal", "name", "direction", "drive", "inverted", "while",
           "polarity", "board_pin", "header_contact", "conversion", "target_contacts", "release", "reason", "missing", "prerequisites"]
paths = lambda entry: [("primary", entry.get("primary") or {})] + [("alternative", p) for p in entry.get("alternatives", [])]


def groups():
    """Planned adapters outside contact-maps.json, keyed by name."""
    return {a["adapter"]: a for a in d.adapters() if not a["set"] and a["adapter"] not in cm.PERIPHERALS}


def mating_roles(ref, connector):
    """Contact roles from the mating view, keyed like the wiring lists (e.g. J2.4)."""
    contacts = connector.get("contacts")
    if not isinstance(contacts, dict) or not all(isinstance(role, str) and role for role in contacts.values()):
        return {}
    return {f"{ref}.{n}": role for n, role in contacts.items()}


def check_variant(batch, name):
    """One way to build an adapter: its connectors, and what each contact is."""
    v, bad = batch["variants"][name], []
    need = lambda ok, text: None if ok else bad.append(f"variant {name}: {text}")
    for k in ("adapter", "connectors", "channels", "rails", "grant", "returns", "commons", "pulls", "termination", "reference", "pull_ups", "release", "sources"):
        need(v.get(k) is not None and v.get(k) != "", f"{k} is missing")
    if bad:
        return bad
    row = groups().get(v["adapter"])
    if row is None or v["adapter"] not in batch["groups"]:
        return [f"variant {name}: {v['adapter']} is not an adapter of this batch"]
    for s in v["sources"]:
        need(s in batch["sources"], f"unknown source {s!r}")
    headers = [HEADERS[h] for h in (("fast", "wide") if row["header"] == "both" else (row["header"],))]
    roles = {}
    for ref, c in v["connectors"].items():
        need(c.get("name") and c.get("view"), f"{ref} needs a name and a mating view")
        declared = mating_roles(ref, c)
        need(declared, f"{ref}: expected a role for each numbered contact")
        roles.update(declared)
    known = set(roles)

    def check_contacts(field, actual, *expected):
        declared = {t for t, role in roles.items() if role in expected}
        different = set(actual) ^ declared
        need(not different, f"{field}: contacts differ from the mating view at {sorted(different)}")

    check_contacts("returns", v["returns"], "GND", "shield")
    check_contacts("commons", v["commons"], "common")
    check_contacts("open", v.get("open", []), "open")
    used = []
    for pin, c in v["channels"].items():
        for k in ("contact", "direction", "conversion"):
            need(c.get(k), f"channel {pin}: {k} is missing")
        need("targets" in c, f"channel {pin}: targets are missing")
        at = [h[c["contact"] - 1] for h in headers if isinstance(c.get("contact"), int) and 1 <= c["contact"] <= len(h)]
        need(pin in d.FAST + d.WIDE and pin in at, f"channel {pin}: header contact {c.get('contact')} carries {' or '.join(at) or 'nothing'}")
        way = cm.WAY.get(pin.rstrip("0123456789"))
        need(way == "both" and c.get("direction") in ("in", "out", "both") or c.get("direction") == way, f"channel {pin}: the board pin cannot be {c.get('direction')}")
        need(all(sense in ("+", "-") for sense in (c.get("targets") or {}).values()), f"channel {pin}: a target is + or -")
        used += c.get("targets") or {}
    allowed = set(row["supplies"].split())
    rails = {x: [i for i, n in enumerate(h, 1) if n == x] for h in headers for x in set(h) & cm.RAILS - {"GND"}}
    need(set(v["rails"]) == set(rails), f"rails must cover {sorted(rails)}")
    need(set(v["grant"]) <= allowed, f"grant {sorted(v['grant'])}, and adapters.csv allows {sorted(allowed)}")
    for rail, r in v["rails"].items():
        need(r.get("use"), f"{rail}: use is missing")
        need(sorted(r.get("header") or []) == rails.get(rail), f"{rail}: header contacts must be {rails.get(rail)}")
        need(r.get("supply", False) is (rail in allowed), f"{rail}: supply permission differs from adapters.csv")
        if rail in allowed:
            need(isinstance(r.get("internal"), bool), f"{rail}: internal must say whether the variant uses this supply locally")
        # A local reference or driver can need power even with no supply contact on the target.
        if r.get("internal") or (r.get("targets") and rail != "VREF"):
            need(rail in v["grant"], f"{rail} is not in grant")
        else:
            need(rail not in v["grant"], f"{rail} is unused but in grant")
        check_contacts(rail, r.get("targets", []), rail)
        used += r.get("targets", [])
    used += [*v["returns"], *v["commons"], *v.get("open", [])]
    need(len(used) == len(set(used)), f"contacts used twice: {sorted({x for x in used if used.count(x) > 1})}")
    need(set(used) <= known, f"contacts that no connector has: {sorted(set(used) - known)}")
    need(known <= set(used), f"contacts without an entry: {sorted(known - set(used))}")
    need(set(v["pulls"]) <= known | set(v["channels"]), f"pulls on unknown contacts: {sorted(set(v['pulls']) - known - set(v['channels']))}")
    return bad


def check_path(batch, name, label, path, listed, row):
    """Problems of one path. row: the program's baseline row of routes.csv."""
    exact, words = cm.inventory()[1][name]
    at, bad = f"{exact}, {label}", []
    need = lambda ok, text: None if ok else bad.append(f"{at}: {text}")
    for k in ("adapter", "variant", "words", "disposition", "contacts", "electrical", "signals", "extent", "equipment", "sources", "prerequisites"):
        need(path.get(k), f"{k} is missing")
    v = batch["variants"].get(path.get("variant"))
    if v is None:
        return bad + [f"{at}: no variant {path.get('variant')!r} in the map"]
    need(path.get("adapter") == row["adapter"] == v.get("adapter"), f"adapter {path.get('adapter')!r} with variant of {v.get('adapter')!r}, and adapters.csv has {row['adapter']!r}")
    # The loader decides the disposition, and nothing in the map may change it
    need(path.get("words") == words, f"{path.get('words')} words, and the inventory has {words}")
    need(path.get("disposition") == row["status"] and not row["route"], f"disposition {path.get('disposition')!r}, and routes.csv has {row['status']!r}")
    need(row["status"] != "refused" or f"{words} words" in path.get("reason", ""), "a refused path needs its word count as the reason")
    need(path.get("electrical") in ("not established", "blocked"), "electrical must be 'not established' or 'blocked'")
    need(path.get("electrical") != "blocked" or path.get("reason"), "a blocked path needs a reason")
    need(path.get("contacts") in ("proposed", "unavailable"), f"contacts {path.get('contacts')!r}: a planned path is proposed or unavailable")
    need((path.get("contacts") == "unavailable") == bool(path.get("missing")), "an unavailable path, and only that, says what is missing")
    need((label == "alternative") == bool(path.get("differs")) and path.get("differs") in (None, *DIFFERS), f"an alternative, and only that, differs in one of {', '.join(DIFFERS)}")
    for s in path.get("sources") or []:
        need(s in batch["sources"], f"unknown source {s!r}")
    sigs = cm.signals(batch, path)
    channels = v.get("channels") or {}
    cm.check_signals(sigs, row["adapter"], channels, listed, None, need, allow_missing_enable=path.get("contacts") == "unavailable")
    if path.get("contacts") == "proposed":
        refs = set()
        for pin in {s.get("pin") for s in sigs} & set(channels):
            need(channels[pin].get("targets") or channels[pin].get("controls"), f"{pin}: a proposed path needs a numbered target contact")
            refs.update(t.partition(".")[0] for t in channels[pin].get("targets") or {})
        need(refs, "a proposed path needs a target connector")
        returns = set(v.get("returns") or []) | set(v.get("commons") or {})
        for ref in sorted(refs):
            c = (v.get("connectors") or {}).get(ref, {})
            # A grounded shield cannot replace the signal return on this connector.
            signal_returns = {t for t, role in mating_roles(ref, c).items() if role in ("GND", "common")}
            need(c.get("optical") or signal_returns & returns, f"{ref}: a proposed path needs a return contact")
    return bad


def check_batch(batch):
    bad = [f"the map has no {k}" for k in ("inventory", "groups", "methods", "sources", "variants", "bindings", "programs") if not batch.get(k)]
    if bad:
        return bad
    (commit, known), planned, listed = cm.inventory(), groups(), routes.signals()
    if batch["inventory"] != commit:
        bad.append(f"the map is for emulator {batch['inventory']}, and docs/protocols.txt has {commit}")
    wrong = [g for g in batch["groups"] if g not in planned]
    if wrong or len(set(batch["groups"])) != len(batch["groups"]):
        return bad + [f"groups must be planned adapters outside contact-maps.json, once each: {wrong or batch['groups']}"]
    mine = {cm.norm(p): planned[g] for g in batch["groups"] for p in planned[g]["programs"].split()}
    if mine.keys() - known.keys() or mine.keys() - listed.keys():
        return bad + ["required program missing from protocols.txt or protocols.md"]
    with (HERE / "routes.csv").open(encoding="utf-8", newline="") as f:
        saved = list(csv.DictReader(f))
    bad += cm.check_batch_routes(mine, known, listed, saved)
    if bad:
        return bad
    rows = {cm.norm(r["program"]): r for r in saved if cm.norm(r["program"]) in mine}
    bad += cm.check_sources(batch)
    for name in batch["variants"]:
        bad += check_variant(batch, name)
    found = {}
    for key, entry in batch["programs"].items():
        name = cm.norm(key)
        if name in found:
            bad.append(f"duplicate key {key}")
        elif name not in known:
            bad.append(f"unknown key {key}")
        elif name not in mine:
            bad.append(f"{key}: out of scope, its adapter is not in this batch")
        found[name] = entry
    bad += [f"missing key {known[n][0]}" for n in known if n in mine and n not in found]
    for name in (n for n in found if n in mine):
        have = [p.get("variant") for _, p in paths(found[name])]
        if len(set(have)) != len(have):
            bad.append(f"{known[name][0]}: two paths with the same variant")
        for label, p in paths(found[name]):
            bad += check_path(batch, name, label, p, listed[name][1], rows[name])
    unused = set(batch["variants"]) - {p.get("variant") for e in found.values() for _, p in paths(e)}
    return bad + [f"variant {v}: no path uses it" for v in sorted(unused)]


def simulate(batch):
    """Send both levels through the gateware with the settings that each path would need. Returns what failed. The rows are made here
    and marked as routed only for the test bench: routes.csv keeps them as waiting or refused."""
    rows, listed = [], routes.signals()
    for key, entry in batch["programs"].items():
        for _, p in paths(entry):
            table, flows = routes.settings(routes.pad_modes(listed[cm.norm(key)][1]), cm.where(cm.signals(batch, p)))
            rows.append(({"program": cm.norm(key), "adapter": p["variant"], "status": "routed"}, table, flows))
    # Icarus may print a $finish notice after PASS, or exit cleanly before any assertion.
    lines = routes.simulate(rows).splitlines()
    if any(line.startswith("FAIL") for line in lines):
        return lines
    return [] if "PASS" in lines else lines + ["routing simulation ended without PASS"]


# --- written files

def rows(batch):
    """One row for each signal of each path, in the order of the inventory."""
    known, given = cm.inventory()[1], {cm.norm(k): v for k, v in batch["programs"].items()}
    for name in (n for n in known if n in given):
        for label, p in paths(given[name]):
            v = batch["variants"][p["variant"]]
            for s in cm.signals(batch, p):
                c = v["channels"].get(s["pin"], {})
                yield {**{k: p.get(k, "") for k in ("differs", "adapter", "variant", "words", "disposition", "contacts", "electrical", "reason", "missing")},
                       "program": known[name][0], "path": label, "prerequisites": "; ".join(p["prerequisites"]),
                       **{k: s.get(k) or "" for k in ("signal", "name", "direction", "drive", "while", "polarity", "release")}, "inverted": "yes" if s.get("inverted") else "",
                       "board_pin": s["pin"] or "", "header_contact": f"{'wide' if str(s['pin'])[0] == 'W' else 'fast'} {c['contact']}" if c else "", "conversion": c.get("conversion", ""),
                       "target_contacts": " ".join([f"{t}{sense}" for t, sense in c.get("targets", {}).items()] + list(c.get("controls", {})))}


def table(batch):
    f = io.StringIO()
    w = csv.DictWriter(f, COLUMNS, lineterminator="\n")
    w.writeheader()
    w.writerows(rows(batch))
    return f.getvalue()


def demand(batch, path):
    """Board pins that the path occupies, by bank: 'UI 8, UIO 5'."""
    pins = sorted({s["pin"] for s in cm.signals(batch, path) if s.get("pin")})
    banks = [p.rstrip("0123456789") for p in pins]
    return ", ".join(f"{b} {banks.count(b)}" for b in sorted(set(banks)))


def counts(batch):
    """{adapter: (programs, waiting, refused)} and a line for the terminal and the page."""
    every = [(cm.norm(k), label, p) for k, e in batch["programs"].items() for label, p in paths(e)]
    first = [p for _, label, p in every if label == "primary"]
    per = {g: tuple(sum(p["adapter"] == g and p["disposition"] in want for p in first) for want in (("waiting", "refused"), ("waiting",), ("refused",))) for g in batch["groups"]}
    say = lambda some: f"{sum(p['contacts'] == 'proposed' for p in some)} proposed, {sum(p['contacts'] == 'unavailable' for p in some)} unavailable"
    rest = [p for _, label, p in every if label == "alternative"]
    return per, f"{len(first)} programs ({say(first)}) and {len(rest)} alternatives ({say(rest)}). Loader: {sum(x[1] for x in per.values())} waiting, {sum(x[2] for x in per.values())} refused"


def summary(batch):
    per, line = counts(batch)
    out = [line + ".", "", "| Planned adapter | Programs | Waiting | Loader refused |", "|---|---:|---:|---:|", *(f"| {g} | {n} | {w} | {r} |" for g, (n, w, r) in per.items()), "",
           "| Program | Variant | Emulator signal, header contact, target contacts | Board pins | Contacts | Loader |", "|---|---|---|---|---|---|"]
    known, given = cm.inventory()[1], {cm.norm(k): v for k, v in batch["programs"].items()}
    for name in (n for n in known if n in given):
        for label, p in paths(given[name]):
            v, cells = batch["variants"][p["variant"]], []
            for s in cm.signals(batch, p):
                c = v["channels"].get(s["pin"], {})
                to = ", ".join(t + " inverted" * (sense == "-") for t, sense in c.get("targets", {}).items()) or "none yet"
                sign = {"out": "→", "in": "←", "both": "↔"}[s["direction"]]
                cells.append(f"{'high' if s['signal'] == routes.ON else s['signal']} {s['name']}{' inverted' * bool(s.get('inverted'))} {sign} {c.get('contact', '')} {sign} {to}")
            fit = "fits" if p["disposition"] == "waiting" else f"refused, {p['words']} words"
            out.append(f"| `{known[name][0]}` | {p['variant']}{' (alternative)' * (label == 'alternative')} | {'<br>'.join(cells)} | {demand(batch, p)} | {p['contacts']} | {fit} |")
    return "\n".join(out)


def document(text, stem, batch):
    a, b = f"<!-- planned {stem} -->", "<!-- end -->"
    text, n = re.subn(re.escape(a) + r"\n.*?" + re.escape(b), lambda m: f"{a}\n{summary(batch)}\n{b}", text, count=1, flags=re.S)
    if n != 1:
        raise cm.Bad(f"{DOC.name} has no marker {a}")
    return text


def run(check, folder=FOLDER, doc=DOC):
    """(problems, lines to print). Writes the tables unless check is set."""
    bad, lines, taken = [], [], {}
    files = sorted(folder.glob("*.json"))
    if not files:
        return [f"no planned maps in {folder}"], []
    for f in files:
        try:
            batch = cm.load(f.read_text(encoding="utf-8"))
            now = check_batch(batch)
            now += [f"{g} is also in planned/{taken[g]}.json" for g in batch.get("groups", []) if g in taken]
            taken.update(dict.fromkeys(batch.get("groups", []), f.stem))
            if not now and shutil.which("iverilog"):
                now = simulate(batch)
                if not now:
                    lines.append(f"planned/{f.stem}: the routing logic passes every signal of these proposals in simulation")
            elif not now:
                lines.append(f"skipped: simulating the settings of planned/{f.stem} needs Icarus Verilog")
            if not now:
                text, made = doc.read_text(encoding="utf-8"), f.with_suffix(".csv")
                fresh = document(text, f.stem, batch)
                if check:
                    now = [f"{x} is out of date: run contact_maps.py" for x, old, new in ((f"planned/{made.name}", made.read_text(encoding="utf-8") if made.is_file() else None, table(batch)),
                                                                                         (f"docs/{doc.name}", text, fresh)) if old != new]
                else:
                    made.write_text(table(batch), encoding="utf-8")
                    doc.write_text(fresh, encoding="utf-8")
                lines.append(f"planned/{f.stem}: {counts(batch)[1]}")
        except (cm.Bad, OSError) as e:
            now = [str(e)]
        bad += [f"planned/{f.name}: {x}" for x in now]
    if not bad:
        remaining = sum(len(row["programs"].split()) for g, row in groups().items() if g not in taken)
        lines.append(f"{remaining} planned programs outside contact-maps.json and {folder.name}/")
    return bad, lines


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--check", action="store_true")
    a.add_argument("--folder", type=Path, default=FOLDER, help="other map files, for the tests")
    a = a.parse_args(argv)
    bad, lines = run(a.check, a.folder)
    print("\n".join(bad or lines))
    return int(bool(bad))


if __name__ == "__main__":
    raise SystemExit(main())
