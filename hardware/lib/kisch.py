"""Small writer for KiCad schematics: places symbols in rows and names every pin's net with a label.

Symbols come from the installed KiCad libraries or from this repo. Output is deterministic, so generate.py --check works.
"""
import math, os, re, uuid

NS = uuid.UUID("6b1e2c52-55b0-4f63-9d1a-0f3a4f1a7e10")
KICAD = os.environ.get("KICAD_SYMBOL_DIR", "/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols")
POWER = {"GND": "power:GND", "+3V3": "power:+3V3", "+5V": "power:+5V"}
G = 1.27


def uid(*a):
    return str(uuid.uuid5(NS, "/".join(map(str, a))))


def block(text, start):
    depth, quoted, j = 0, False, start
    while True:
        c = text[j]
        if c == '"' and text[j - 1] != "\\":
            quoted = not quoted
        elif not quoted:
            depth += (c == "(") - (c == ")")
            if depth == 0:
                return text[start:j + 1]
        j += 1


def find(text, name):
    m = re.search(r'^[ \t]*\(symbol "' + re.escape(name) + '"', text, re.M)
    if not m:
        raise KeyError(name)
    return block(text, text.index("(", m.start()))


class Library:
    def __init__(self, local):
        self.local, self.cache, self.files = local, {}, {}

    def get(self, lib_id):
        if lib_id in self.cache:
            return self.cache[lib_id]
        lib, name = lib_id.split(":")
        path = self.local.get(lib, f"{KICAD}/{lib}.kicad_sym")
        text = self.files.setdefault(path, open(path, encoding="utf-8").read())
        b = find(text, name)
        parent = re.search(r'\(extends "([^"]+)"\)', b)
        if parent:                                    # flatten: parent's drawing, child's properties
            p = find(text, parent[1])
            for m in re.finditer(r'\(property "([^"]+)"', b):
                new = block(b, m.start())
                old = re.search(r'\(property "' + re.escape(m[1]) + '"', p)
                p = p.replace(block(p, old.start()), new, 1) if old else p
            b = p.replace(f'(symbol "{parent[1]}"', f'(symbol "{name}"', 1).replace(f'(symbol "{parent[1]}_', f'(symbol "{name}_')
        pins = {}
        for m in re.finditer(r'\(symbol "' + re.escape(name) + r'_(\d+)_(\d+)"', b):
            unit, body = int(m[1]), block(b, m.start())
            for q in re.finditer(r"\(pin (\w+) \w+", body):
                pb = block(body, q.start())
                x, y, r = map(float, re.search(r"\(at ([-\d.]+) ([-\d.]+) ([-\d.]+)\)", pb).groups())
                pins[re.search(r'\(number "([^"]*)"', pb)[1]] = (unit, x, y, int(r), q[1])
        b = b.replace(f'(symbol "{name}"', f'(symbol "{lib_id}"', 1)
        prop = lambda k: (re.search(r'\(property "' + k + r'" "([^"]*)"', b) or [0, ""])[1]
        body = {}
        for m in re.finditer(r'\(symbol "' + re.escape(name.split(":")[-1]) + r'_(\d+)_\d+"', b):
            d = block(b, m.start())
            ys = [float(v) for v in re.findall(r"\((?:start|end|xy|mid) [-\d.]+ ([-\d.]+)\)", d)]
            if ys:
                body[int(m[1])] = max(ys + [body.get(int(m[1]), -99)])
        if 0 in body:
            body = {u: max(v, body[0]) for u, v in body.items()}
        self.cache[lib_id] = dict(body=body, block=b, pins=pins, footprint=prop("Footprint"), datasheet=prop("Datasheet"))
        return self.cache[lib_id]


class Sheet:
    def __init__(self, project, lib, name, title, paper=(420, 297), note=""):
        self.project, self.lib, self.name, self.title, self.paper, self.note = project, lib, name, title, paper, note
        self.items, self.used, self.x, self.y, self.colw = [], set(), 20.32, 25.4, 0
        self.path, self.n = None, 0

    def add(self, s):
        self.items.append(s)

    def text(self, s, x, y, size=2):
        self.add(f'(text "{s}" (exclude_from_sim no) (at {x:.2f} {y:.2f} 0) (effects (font (size {size} {size})) (justify left bottom)) '
                 f'(uuid "{uid(self.name, "t", s, x, y)}"))')

    def heading(self, s, need=30):
        if self.y > 30 and self.y + need > self.paper[1] - 45:
            self.column()
        self.y += 7.62
        self.text(s, self.x, self.y)
        self.colw = max(self.colw, len(s) * 1.75 + 7.62)
        self.y += 7.62

    def column(self):
        self.x = round(self.x + math.ceil(max(self.colw, 60.96) / 2.54) * 2.54, 2)
        self.y, self.colw = 25.4, 0

    def symbol(self, ref, lib_id, x, y, rot=0, unit=1, value="", footprint=None, fields=None, show=True, hide_ref=False, side=False, at_value=None):
        L = self.lib.get(lib_id)
        self.used.add(lib_id)
        fp = L["footprint"] if footprint is None else footprint
        u = uid(self.project, self.name, ref, unit, lib_id, x, y)
        self.n += 1
        hidden = " (hide yes)"
        ta = 90 if rot in (90, 270) else 0             # keeps the text level when the part is turned
        rx = vx = x
        if at_value:
            (vx, vy), ry = at_value, y
        elif side:
            k = 3.3 if lib_id == "Device:C" else 2.54
            ry, vy = y - k, y + k + 0.25
        else:
            vy = y - L["body"].get(unit, L["body"].get(0, 5.08)) - 1.6
            ry = vy - 2.2
            if any(p[3] == 270 and p[0] in (0, unit) for p in L["pins"].values()):
                rx = vx = x + 10.16
        out = [f'(symbol (lib_id "{lib_id}") (at {x:.2f} {y:.2f} {rot}) (unit {unit}) (exclude_from_sim no) (in_bom {"no" if ref[0] == "#" else "yes"}) '
               f'(on_board yes) (dnp no) (uuid "{u}")',
               f'(property "Reference" "{ref}" (at {rx:.2f} {ry:.2f} {ta}) (effects (font (size 1.27 1.27)){hidden if hide_ref else ""}))',
               f'(property "Value" "{value}" (at {vx:.2f} {vy:.2f} {ta}) (effects (font (size 1.27 1.27)){"" if show else hidden}))',
               f'(property "Footprint" "{fp}" (at {x:.2f} {y:.2f} 0) (effects (font (size 1.27 1.27)){hidden}))',
               f'(property "Datasheet" "{L["datasheet"]}" (at {x:.2f} {y:.2f} 0) (effects (font (size 1.27 1.27)){hidden}))']
        for k, v in (fields or {}).items():
            out.append(f'(property "{k}" "{v}" (at {x:.2f} {y:.2f} 0) (effects (font (size 1.27 1.27)){hidden}))')
        for num, p in L["pins"].items():
            if p[0] in (0, unit):
                out.append(f'(pin "{num}" (uuid "{uid(u, num)}"))')
        out.append(f'(instances (project "{self.project}" (path "{self.path}" (reference "{ref}") (unit {unit})))))')
        self.add("\n".join(out))

    def wire(self, a, b):
        self.add(f'(wire (pts (xy {a[0]:.2f} {a[1]:.2f}) (xy {b[0]:.2f} {b[1]:.2f})) (stroke (width 0) (type default)) (uuid "{uid(self.name, "w", a, b)}"))')

    def end(self, net, x, y, d):
        """Finish a pin at x, y with its net. d is the direction pointing away from the part, in sheet coordinates."""
        if net is None:
            self.add(f'(no_connect (at {x:.2f} {y:.2f}) (uuid "{uid(self.name, "nc", x, y)}"))')
            return
        e = (round(x + 2.54 * d[0], 2), round(y + 2.54 * d[1], 2))
        self.wire((x, y), e)
        if net in POWER:
            down = net == "GND"
            rot = {(0, 1): 0, (0, -1): 180, (1, 0): 90, (-1, 0): 270}[d] if down else {(0, -1): 0, (0, 1): 180, (-1, 0): 90, (1, 0): 270}[d]
            self.symbol(f"#PWR{uid(self.name, *e)[:6]}", POWER[net], *e, rot, value=net, hide_ref=True,
                        at_value=(e[0] + 5.6 * d[0], e[1] + 4.2 * d[1]))
            return
        rot, just = {(1, 0): (0, "left"), (-1, 0): (180, "right"), (0, -1): (90, "left"), (0, 1): (270, "right")}[d]
        self.add(f'(global_label "{net}" (shape passive) (at {e[0]:.2f} {e[1]:.2f} {rot}) (effects (font (size 1.27 1.27)) (justify {just})) '
                 f'(uuid "{uid(self.name, "g", net, *e)}"))')

    def pins(self, lib_id, nets, x, y, rot, unit):
        done, seen = {}, set()
        for num, (u, px, py, pr, _) in self.lib.get(lib_id)["pins"].items():
            if u not in (0, unit):
                continue
            if num not in nets:
                raise KeyError(f"{lib_id} pin {num} has no net")
            seen.add(num)
            for _ in range(rot // 90):
                px, py, pr = -py, px, (pr + 90) % 360
            at = (round(x + px, 2), round(y - py, 2))
            if at in done:
                if done[at] != nets[num]:
                    raise ValueError(f"{lib_id} pin {num}: stacked pins on different nets")
                continue
            done[at] = nets[num]
            self.end(nets[num], *at, {0: (-1, 0), 180: (1, 0), 90: (0, 1), 270: (0, -1)}[pr])
        return seen

    def two(self, ref, lib_id, a, b, value, footprint, fields=None):
        """A two-pin part lying on its side: net a, part, net b."""
        if self.y > self.paper[1] - 40:
            self.column()
        x, y = self.x + 25.4, self.y
        vertical = self.lib.get(lib_id)["pins"]["1"][1] == 0
        rot = 90 if vertical else 0
        self.symbol(ref, lib_id, x, y, rot, value=value, footprint=footprint, fields=fields, side=True)
        self.pins(lib_id, {"1": a, "2": b}, x, y, rot, 1)
        self.y += 8.89
        self.colw = max(self.colw, 58.42)

    def part(self, ref, lib_id, nets, value, unit=1, footprint=None, fields=None, margin=20.32):
        L = self.lib.get(lib_id)
        ps = [p for p in L["pins"].values() if p[0] in (0, unit)]
        up, down = max(p[2] for p in ps), -min(p[2] for p in ps)
        left, right = -min(p[1] for p in ps), max(p[1] for p in ps)
        vert = any(p[3] in (90, 270) for p in ps)
        lead = max([len(str(n)) for k, n in nets.items() if k in L["pins"] and L["pins"][k][0] in (0, unit) and L["pins"][k][3] in (90, 270)
                    and n not in POWER and n] + [0]) * 1.27 + 5.08 if vert else 0
        h = up + down + 2 * lead + 16.51
        if self.y + h > self.paper[1] - 35 and self.y > 45:
            self.column()
        g = lambda v: round(round(v / G) * G, 2)
        x, y = g(self.x + margin + left), g(self.y + up + lead + 7.62)
        self.symbol(ref, lib_id, x, y, 0, unit, value, footprint, fields)
        self.pins(lib_id, nets, x, y, 0, unit)
        self.y = g(y + down + lead + 11.43)
        self.colw = max(self.colw, g(left + right + 2 * margin + 5.08))

    def flag(self, net):
        x, y = self.x + 25.4, self.y
        self.symbol(f"#FLG{uid(self.name, net)[:6]}", "power:PWR_FLAG", x, y, 90, value="PWR_FLAG", hide_ref=True, show=False)
        self.end(net, x, y, (1, 0))
        self.y += 7.62

    def write(self, path, children=(), date="2026-12-27", rev="1"):
        out = [f'(kicad_sch (version 20250114) (generator "generate_py") (uuid "{uid(self.project, self.name)}") '
               f'(paper "User" {self.paper[0]} {self.paper[1]})',
               f'(title_block (title "{self.title}") (date "{date}") (rev "{rev}") (company "workbench-io") '
               f'(comment 1 "Design only. Nothing has been built or tested."){f""" (comment 2 "{self.note}")""" if self.note else ""})', "(lib_symbols"]
        out += [self.lib.get(i)["block"] for i in sorted(self.used)] + [")"] + self.items
        for i, c in enumerate(children):
            x, y = 25.4 + (i % 3) * 95.25, 63.5 + (i // 3) * 50.8
            out.append(f'(sheet (at {x} {y}) (size 76.2 25.4) (exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no) (stroke (width 0.15) (type solid)) '
                       f'(fill (color 0 0 0 0)) (uuid "{uid(self.project, "sheet", c.name)}") (property "Sheetname" "{c.title}" (at {x} {y - 0.7} 0) '
                       f'(effects (font (size 1.8 1.8)) (justify left bottom))) (property "Sheetfile" "{c.name}.kicad_sch" (at {x} {y + 26} 0) '
                       f'(effects (font (size 1.27 1.27)) (justify left top))) (instances (project "{self.project}" (path "/{uid(self.project, self.name)}" (page "{i + 2}")))))')
        if children or self.name == self.project:
            out.append('(sheet_instances (path "/" (page "1")))')
        out.append("(embedded_fonts no))")
        open(path, "w", encoding="utf-8").write("\n".join(out) + "\n")


def box_symbol(name, ref, left, right, top=(), bottom=(), footprint="", datasheet="", desc="", width=None):
    """Plain box symbol. Each pin is (number, name, type); None leaves a gap."""
    rows = max(len(left), len(right))
    w = width or max(10.16, G * round((max([len(p[1]) for p in left if p] + [0]) + max([len(p[1]) for p in right if p] + [0]) + 4) * 0.55) * 2)
    w = round(w / 2 / 2.54 + 0.49) * 2.54
    h = round((rows + 1) * 2.54 / 2 / 2.54 + 0.49) * 2.54
    eff = "(effects (font (size 1.27 1.27)))"
    pin = lambda p, x, y, r: f'(pin {p[2]} line (at {x:.2f} {y:.2f} {r}) (length 2.54) (name "{p[1]}" {eff}) (number "{p[0]}" {eff}))'
    ps = [pin(p, -w - 2.54, h - 2.54 * (i + 1), 0) for i, p in enumerate(left) if p]
    ps += [pin(p, w + 2.54, h - 2.54 * (i + 1), 180) for i, p in enumerate(right) if p]
    ps += [pin(p, (i - (len(top) - 1) // 2) * 2.54, h + 2.54, 270) for i, p in enumerate(top) if p]
    ps += [pin(p, (i - (len(bottom) - 1) // 2) * 2.54, -h - 2.54, 90) for i, p in enumerate(bottom) if p]
    props = "".join(f'\n(property "{k}" "{v}" (at 0 {o} 0) (effects (font (size 1.27 1.27)){"" if i < 2 else " (hide yes)"}))'
                    for i, (k, v, o) in enumerate((("Reference", ref, h + 5.08), ("Value", name, -h - 5.08), ("Footprint", footprint, 0),
                                                   ("Datasheet", datasheet, 0), ("Description", desc, 0))))
    return (f'(symbol "{name}" (pin_names (offset 1.016)) (exclude_from_sim no) (in_bom yes) (on_board yes){props}\n'
            f'(symbol "{name}_0_1" (rectangle (start {-w:.2f} {h:.2f}) (end {w:.2f} {-h:.2f}) (stroke (width 0.254) (type default)) (fill (type background))))\n'
            f'(symbol "{name}_1_1"\n' + "\n".join(ps) + "\n)\n(embedded_fonts no)\n)")
