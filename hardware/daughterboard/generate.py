#!/usr/bin/env python3
"""Write the daughterboard symbol, footprints and check boards from contacts.csv.

  generate.py          write the files
  generate.py --check  exit 1 if a file, or the table in docs/daughterboard.md, is out of date

Dimensions are in mm and explained in docs/daughterboard.md. Only the standard library is needed.
"""
import csv, pathlib, sys, uuid

HERE = pathlib.Path(__file__).resolve().parent
DOC = HERE.parents[1] / "docs" / "daughterboard.md"
PITCH, ROW, WIDTH, LENGTH = 2.54, 22.86, 26.0, 54.0
EDGE_DRILL, EDGE_PAD, PIN_DRILL, PIN_PAD = 0.8, 1.5, 1.0, 1.7
LAND_IN, LAND_OUT, CHAMFER = 12.2, 14.6, 1.4
KEY = 40
CONTACTS = [(int(r["contact"]), r["signal"], r["type"], r["icepi_header_pin"])
            for r in csv.DictReader((HERE / "contacts.csv").open())]
LIB = "emulator_daughterboard"


def uid(*parts):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "/".join(map(str, parts))))


def place(c):
    """Side (-1 left, +1 right) and y of a contact, seen from above. Contact 1 is top left."""
    y = (c - 1 if c <= 20 else 40 - c) * PITCH - 19 * PITCH / 2
    return (-1 if c <= 20 else 1), round(y, 3)


def line(a, b, layer, w, tag):
    return (f'\t(fp_line (start {a[0]:g} {a[1]:g}) (end {b[0]:g} {b[1]:g}) '
            f'(stroke (width {w}) (type solid)) (layer "{layer}") (uuid "{uid(tag, layer, a, b)}"))')


def outline():
    x, y = WIDTH / 2, LENGTH / 2
    return [(-x + CHAMFER, -y), (x, -y), (x, y), (-x, y), (-x, -y + CHAMFER)]


def poly(pts, layer, w, tag):
    return [line(a, b, layer, w, tag) for a, b in zip(pts, pts[1:] + pts[:1])]


def pad(c, kind, shape, x, y, size, extra, layers, tag, net):
    n = f' (net "{net}")' if net else ""
    return (f'\t(pad "{c}" {kind} {shape} (at {x:g} {y:g}) (size {size[0]:g} {size[1]:g}) {extra} '
            f'(layers {layers}){n} (uuid "{uid(tag, c, x, kind)}"))')


def footprint(name, descr, attr, body, place_lib=""):
    text = "(effects (font (size 1 1) (thickness 0.15)))"
    y = LENGTH / 2 + 2
    head = [f'(footprint "{place_lib}{name}"', "\t(version 20241229)", '\t(generator "generate_py")', '\t(layer "F.Cu")']
    if place_lib:
        head = [f'(footprint "{place_lib}{name}"', '\t(layer "F.Cu")', f'\t(uuid "{uid(name, "fp")}")', "\t(at 100 100)"]
    ref = "J1" if place_lib else "REF**"
    return "\n".join(head + [
        f'\t(descr "{descr}")', '\t(tags "castellated daughterboard emulator")',
        f'\t(property "Reference" "{ref}" (at 0 {-y:g} 0) (layer "F.Fab") (uuid "{uid(name, "ref")}") {text})',
        f'\t(property "Value" "{name}" (at 0 {y:g} 0) (layer "F.Fab") (uuid "{uid(name, "val")}") {text})',
        f"\t(attr {attr})"] + body + [")"]) + "\n"


def edge(nets=False):
    """The daughterboard's own edge: half holes on the outline, a full hole behind each."""
    b = []
    for c, sig, *_ in CONTACTS:
        if c == KEY:
            continue
        s, y = place(c)
        net = sig if nets else ""
        b.append(pad(c, "thru_hole", "circle", s * WIDTH / 2, y, (EDGE_PAD,) * 2,
                     f"(drill {EDGE_DRILL}) (property pad_prop_castellated)", '"*.Cu" "*.Mask"', "edge", net))
        b.append(pad(c, "thru_hole", "circle" if c != 1 else "rect", s * ROW / 2, y, (PIN_PAD,) * 2,
                     f"(drill {PIN_DRILL})", '"*.Cu" "*.Mask"', "edge-pin", net))
    b += poly(outline(), "F.Fab", 0.1, "edge")
    return b


def slot(nets=False):
    """The main board's side: a land for soldering flat and a hole for a socket or header."""
    b = []
    for c, sig, *_ in CONTACTS:
        s, y = place(c)
        net = sig if nets and c != KEY else ""
        b.append(pad(c, "thru_hole", "circle" if c != 1 else "rect", s * ROW / 2, y, (PIN_PAD,) * 2,
                     f"(drill {PIN_DRILL})", '"*.Cu" "*.Mask"', "slot-pin", net))
        if c != KEY:
            b.append(pad(c, "smd", "rect", s * (LAND_IN + LAND_OUT) / 2, y, (LAND_OUT - LAND_IN, PIN_PAD),
                         "", '"F.Cu" "F.Mask" "F.Paste"', "slot", net))
    b += poly(outline(), "F.Fab", 0.1, "slot")
    x, y = WIDTH / 2, LENGTH / 2 + 0.2
    b += [line((-x + CHAMFER, -y), (x, -y), "F.SilkS", 0.15, "slot"), line((-x, y), (x, y), "F.SilkS", 0.15, "slot"),
          line((-x, -y + CHAMFER), (-x + CHAMFER, -y), "F.SilkS", 0.15, "slot")]
    cx, cy = LAND_OUT + 0.25, LENGTH / 2 + 0.5
    b += poly([(-cx, -cy), (cx, -cy), (cx, cy), (-cx, cy)], "F.CrtYd", 0.05, "slot")
    kx, ky = ROW / 2, place(KEY)[1]
    b.append(f'\t(fp_text user "KEY" (at {kx - 3:g} {ky:g} 0) (layer "F.SilkS") (uuid "{uid("key")}") '
             "(effects (font (size 1 1) (thickness 0.15))))")
    return b


EDGE = ("Emulator_Daughterboard_Edge", "Emulator daughterboard edge, 39 castellated contacts at 2.54 mm. Contact 40 is absent as a key",
        "exclude_from_pos_files exclude_from_bom")
SLOT = ("Emulator_Daughterboard_Slot", "Main board slot for the emulator daughterboard, soldered flat or socketed. Block position 40 of a socket",
        "through_hole")


def symbol(prefix=""):
    font = "(effects (font (size 1.27 1.27)))"
    name = "Emulator_Daughterboard"
    o = [f'(symbol "{prefix}{name}" (pin_names (offset 1.016)) (exclude_from_sim no) (in_bom yes) (on_board yes)']
    for k, v, y, hide in (("Reference", "J", 28, ""), ("Value", name, -28, ""),
                          ("Footprint", f"{LIB}:{SLOT[0]}", -30, " (hide yes)"), ("Datasheet", "", -32, " (hide yes)"),
                          ("Description", "Emulator daughterboard contacts", -34, " (hide yes)")):
        o.append(f'(property "{k}" "{v}" (at 0 {y} 0) (effects (font (size 1.27 1.27)){hide}))')
    o.append(f'(symbol "{name}_0_1" (rectangle (start -12.7 26.67) (end 12.7 -26.67) (stroke (width 0.254) (type default)) (fill (type background))))')
    o.append(f'(symbol "{name}_1_1"')
    for c, sig, typ, _ in CONTACTS:
        s, y = place(c)
        o.append(f'(pin {typ} line (at {s * 15.24:g} {-y:g} {0 if s < 0 else 180}) (length 2.54) '
                 f'(name "{sig}" {font}) (number "{c}" {font}))')
    return "\n".join(o + [")", ")"])


def board(name, descr, attr, body, own_outline):
    nets = sorted({s for _, s, *_ in CONTACTS if s != "KEY"})
    pts = outline() if own_outline else [(-20, -32), (20, -32), (20, 32), (-20, 32)]
    cuts = [f'(gr_line (start {100 + a[0]:g} {100 + a[1]:g}) (end {100 + b[0]:g} {100 + b[1]:g}) (stroke (width 0.05) (type solid)) '
            f'(layer "Edge.Cuts") (uuid "{uid(name, "cut", a)}"))' for a, b in zip(pts, pts[1:] + pts[:1])]
    layers = [(0, "F.Cu", "signal"), (2, "B.Cu", "signal"), (5, "F.SilkS", "user"), (7, "B.SilkS", "user"), (1, "F.Mask", "user"),
              (3, "B.Mask", "user"), (13, "F.Paste", "user"), (15, "B.Paste", "user"), (25, "Edge.Cuts", "user"),
              (31, "F.CrtYd", "user"), (29, "B.CrtYd", "user"), (35, "F.Fab", "user"), (33, "B.Fab", "user")]
    return "\n".join(['(kicad_pcb (version 20241229) (generator "generate_py")', "(general (thickness 1.6))", '(paper "A4")',
                      "(layers"] + [f'({n} "{l}" {t})' for n, l, t in layers] + [")", "(setup (pad_to_mask_clearance 0))", '(net 0 "")']
                     + [f'(net {i} "{n}")' for i, n in enumerate(nets, 1)]
                     + [footprint(name, descr, attr, body, LIB + ":")] + cuts + [")"]) + "\n"


def schematic():
    """One symbol with every contact brought to a label, so ERC reads the pin types."""
    sid = uid("sch")
    o = [f'(kicad_sch (version 20250114) (generator "generate_py") (uuid "{sid}") (paper "A4")', "(lib_symbols", symbol(LIB + ":"), ")"]
    ox, oy = 101.6, 101.6
    for c, sig, *_ in CONTACTS:
        s, y = place(c)
        x, y = ox + s * 15.24, oy + y
        o.append(f'(no_connect (at {x:g} {y:g}) (uuid "{uid("nc", c)}"))')
    o.append(f'(symbol (lib_id "{LIB}:Emulator_Daughterboard") (at {ox} {oy} 0) (unit 1) (exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no) '
             f'(uuid "{uid("sym")}") (property "Reference" "J1" (at {ox} 73 0) (effects (font (size 1.27 1.27)))) '
             f'(property "Value" "Emulator_Daughterboard" (at {ox} 130 0) (effects (font (size 1.27 1.27)))) '
             f'(property "Footprint" "{LIB}:{SLOT[0]}" (at {ox} 132 0) (effects (font (size 1.27 1.27)) (hide yes))) '
             f'(instances (project "slot_check" (path "/{sid}" (reference "J1") (unit 1)))))')
    return "\n".join(o + ['(sheet_instances (path "/" (page "1")))', ")"]) + "\n"


def lib_table(kind, path):
    return (f'({kind}_lib_table\n  (version 7)\n  (lib (name "{LIB}")(type "KiCad")(uri "${{KIPRJMOD}}/../{path}")'
            '(options "")(descr ""))\n)\n')


def table():
    rows = ["| Left | Signal | Icepi pin | | Right | Signal | Icepi pin |", "|---:|---|---|---|---:|---|---|"]
    by = {c[0]: c for c in CONTACTS}
    for i in range(1, 21):
        a, b = by[i], by[41 - i]
        rows.append(f"| {a[0]} | `{a[1]}` | {a[3]} | | {b[0]} | `{b[1]}` | {b[3]} |")
    return "\n".join(rows)


FILES = {
    f"{LIB}.kicad_sym": lambda: '(kicad_symbol_lib (version 20241209) (generator "generate_py")\n' + symbol() + "\n)\n",
    f"{LIB}.pretty/{EDGE[0]}.kicad_mod": lambda: footprint(*EDGE, edge()),
    f"{LIB}.pretty/{SLOT[0]}.kicad_mod": lambda: footprint(*SLOT, slot()),
    "check/edge_check.kicad_pcb": lambda: board(*EDGE, edge(True), True),
    "check/slot_check.kicad_pcb": lambda: board(*SLOT, slot(True), False),
    "check/slot_check.kicad_sch": schematic,
    "check/slot_check.kicad_pro": lambda: "{}\n",
    "check/edge_check.kicad_pro": lambda: "{}\n",
    "check/fp-lib-table": lambda: lib_table("fp", f"{LIB}.pretty"),
    "check/sym-lib-table": lambda: lib_table("sym", f"{LIB}.kicad_sym"),
}
B, E = "<!-- contacts:begin -->\n", "\n<!-- contacts:end -->"


def main():
    check, stale = "--check" in sys.argv[1:], []
    for name, make in FILES.items():
        p, text = HERE / name, make()
        if check:
            if not p.exists() or p.read_text() != text:
                stale.append(name)
        else:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
    doc = DOC.read_text()
    new = doc[:doc.index(B) + len(B)] + table() + doc[doc.index(E):]
    if check and new != doc:
        stale.append(str(DOC))
    elif not check:
        DOC.write_text(new)
    if stale:
        sys.exit("out of date, run generate.py: " + ", ".join(stale))
    print("up to date" if check else f"wrote {len(FILES)} files and the contact table")


if __name__ == "__main__":
    main()
