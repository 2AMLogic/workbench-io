#!/usr/bin/env python3
"""Test the exported netlists against the safety rules in docs/concept.md. Needs kicad-cli.

This reads the netlist KiCad exports, not the generator's tables, so a drawing mistake shows up here.
It checks connections, then works out which outputs are on for every combination of supplies, controls and faults, and how far a voltage on a
test header can lift the target supply. It does not check timing or the layout. test_check_safety.py proves that it catches faults.
"""
import collections, csv, itertools, math, os, re, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FAIL, COUNT = [], collections.Counter()


def need(ok, rule, what):
    COUNT[rule] += 1
    if not ok:
        FAIL.append(f"{rule}: {what}")


def netlist(sch):
    with tempfile.TemporaryDirectory() as t:
        subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr", "-o", f"{t}/n.net", sch], check=True, capture_output=True)
        s = open(f"{t}/n.net", encoding="utf-8").read()
    comps = re.findall(r'\(comp \(ref "([^"]+)"\)\s*\(value "([^"]*)"\)\s*\(footprint "([^"]*)"\)', re.sub(r"\s*\n\s*", " ", s))
    twice = [r for r, k in collections.Counter(r for r, _, _ in comps).items() if k > 1]
    need(not twice, "references", f"used by two parts: {twice}")
    need(len(comps) == len(re.findall(r'\(comp\s*\(ref "', s)), "references", "a part has no footprint")
    values, footprints = {r: v for r, v, _ in comps}, {r: f for r, _, f in comps}
    tolerance = dict(re.findall(r'\(comp \(ref "([^"]+)"\)(?:(?!\(comp ).)*?\(field \(name "Tolerance"\) "([^"]*)"\)', re.sub(r"\s*\n\s*", " ", s)))
    # Supply pins by name as well as by type: hidden duplicates and references such as VREF+ are not typed as power inputs
    supply = {(r, p): name for r, p, name, kind in re.findall(
        r'\(node\s*\(ref "([^"]+)"\)\s*\(pin "([^"]+)"\)\s*\(pinfunction "([^"]*)"\)\s*\(pintype "([^"]*)"', s)
        if kind.startswith("power_in") or re.match(r"[A-Z_]*(VDD|VCC)|VREF\+", name)}
    nets, seen = {}, set()
    for chunk in re.split(r"\(net\s", s[s.index("(nets"):])[1:]:
        name = re.search(r'\(name "([^"]*)"\)', chunk)[1].lstrip("/")
        nodes = set(re.findall(r'\(node\s*\(ref "([^"]+)"\)\s*\(pin "([^"]+)"\)', chunk))
        for x in nodes:
            need(x not in seen, "references", f"{x} is on two nets")
        seen |= nodes
        nets[name] = nodes
    return values, footprints, tolerance, supply, nets


class Net:
    def __init__(self, sch):
        self.val, self.fp, self.tolerance, self.supply, self.nets = netlist(sch)
        self.of = {p: n for n, ps in self.nets.items() for p in ps}

    def pin(self, ref, p):
        return self.of.get((ref, str(p)))

    def refs(self, value):
        return sorted(r for r, v in self.val.items() if v.startswith(value))

    def resistors(self, net):
        """[(other net, value)] for each resistor on a net."""
        out = []
        for ref, p in self.nets.get(net, ()):
            if re.match(r"R\d", ref):
                out.append((self.pin(ref, "2" if p == "1" else "1"), self.val[ref]))
        return out

    def connectors(self):
        """Every part that something can be plugged into or clipped onto, found by its footprint."""
        return {r for r in self.val if self.fp[r].startswith("Connector") or r[0] == "J" or re.match("TP|JP", r)}

    def behind(self, net):
        """The net on the other side of a net's only resistor."""
        far = self.resistors(net)
        return far[0][0] if len(far) == 1 else None


def exact_nets():
    """net -> (pins, resistors), from exact_nets.txt."""
    out = {}
    for line in open(f"{HERE}/exact_nets.txt", encoding="utf-8"):
        if line.strip() and line[0] != "#":
            net, rest = line.split(":", 1)
            pins, _, res = rest.partition("|")
            pairs = res.split()
            out[net] = {tuple(p.split(".")) for p in pins.split()}, sorted(zip(pairs[::2], pairs[1::2]))
    return out


# U1 pins 49 to 58 are GPIO40-47, the analogue pads: IOVDD + 0.5 V at most, so only 3.3 V logic of this board may reach them
ADC_PADS = ("49", "52", "53", "54", "55", "56", "57", "58")
ADC_NETS = {"RXOE_UI", "SEL_TW", "OUT_EN_MCU", "OUT_OK_MCU", "VT_SENSE", "LED_STATUS", "ARM", "ARM_CLK"}
RECEIVERS = {**{f"UIO{i}": f"RXOE_UIO{i}" for i in range(4)}, **{f"UIO{i}": "RXOE_UIO47" for i in range(4, 8)},
             **{f"UI{i}": "RXOE_UI" for i in (1, 2, 4)}}                 # line to the emulator -> enable of its receiver
ANALOG_MAX_A = 0.025                  # TMUX1511 continuous current per channel (SCDS390B p4)
VT_MAX = 5.42                         # highest voltage at which outputs may be on


LIGHT_MCU = "U41"
LINES_SEEN = [f"UIO{i}" for i in range(8)] + [f"UO{i}" for i in range(8)]
CONTROL_PREFIX = ("T_", "SEL_", "OE_", "RXOE_", "ARM", "TW_")
CONTROL_NETS = {"OUT_OK", "OUT_EN", "OUT_OK_B", "UV_IN", "OV_IN", "RST_N", "UI7", "RUN_OK", "STANDIN_RST_N"}
SAFETY_LIGHTS = {"D29": "+5V", "D30": "+3V3", "D2": "OUT_EN_LIGHT", "D32": "RST_N_LIGHT"}
HEADERS = {"J7": ("+5V", "10k"), "J8": ("+3V3", "10k"), "J9": ("DVDD", "10k"), "J10": ("VT", "100k"), "J11": ("CLK", "1k"), "J12": ("RST_N_LIGHT", "1k"),
           "J13": ("OUT_OK_LIGHT", "1k"), "J14": ("OUT_EN_LIGHT", "1k"), "J15": ("UIO0_SENSE", "100"), "J16": ("UIO1_SENSE", "100"), "J17": ("UIO2_SENSE", "1k"),
           "J18": ("UIO3_SENSE", "1k"), "J19": ("UIO7", "1k"), "J20": ("UO0", "1k"), "J21": ("BUF_A", "100k")}
OTHER_CONNECTORS = {"J1", "J2", "J3", "J4", "J5", "J6", "JP1", "JP2", "J22"}      # USB, slot, target, trigger, debug, stand-in, programming
# Headers whose voltage reaches a microcontroller pin through resistors only. docs/parts.md gives the limits without power
HEADERS_ON_PINS = {"J11": {"U1"}, "J15": {"U41"}, "J16": {"U41"}, "J17": {"U41"}, "J18": {"U41"}, "J19": {"U1", "U41"}, "J20": {"U1", "U41"}, "J22": {"U41"}}
# The rail each part must run from. A part that is not listed fails, and so does a supply pin on another rail
SUPPLY = {"VT": {"U10", "U15", "U20", "U25", "U32", "U33"}, "+5V": {"U3", "U30", "U31", "U40"},
          "+3V3": {"J2", "U1", "U4", *(f"U{n}" for n in (5, 6, 7, 8, 9, 11, 12, 13, 14, 16, 17, 18, 19, 21, 22, 23, 24, 26, 27, 28, 39, 41, 42, 43, 44, 45))}}
CORE = {"DVDD": "DVDD", "VREG_AVDD": "VREG_AVDD"}      # the controller's core supply, and its filtered regulator supply
WINDOW_NETS = ("UV_IN", "OV_IN", "SHOW_UV", "SHOW_OV")  # their resistors set the voltage window and must be 0.1% parts
RAILS = {"GND", "+3V3", "+5V", "VT", "DVDD", "VBUS"}
LIGHT_ROWS = [["UIO%d" % n for n in range(8)], ["UO%d" % n for n in range(8)], ["I2C", "SPI", "SWD", "JTAG", "UART", "BUSY", "PASS", "FAIL"]]
HEADER_MAX = 5.5                      # volts anyone may put on a test header

GATES = {"3": ("2", "1"), "6": ("5", "4"), "8": ("9", "10"), "11": ("12", "13")}   # output -> (input, enable)


def main_board(n):
    bufs = n.refs("SN74LV4T125")
    gates = [(r, a, oe, y) for r in bufs for y, (a, oe) in GATES.items()]
    nand = {n.pin(r, 4): {n.pin(r, 1), n.pin(r, 2)} for r in n.refs("SN74LVC1G38") if n.pin(r, 4) != "OUT_OK"}
    send = [g for g in gates if n.pin(g[0], 14) == "VT"]
    recv = [g for g in gates if n.pin(g[0], 14) == "+3V3"]
    need(len(send) + len(recv) == len(gates), "rule 3", "a buffer has an unexpected supply")
    lines = [f"T_{x}" for x in [f"UIO{i}" for i in range(8)] + ["UO0", "UO1", "UO2", "UI1", "UI2", "UI4", "AN1", "AN2"]]
    connector = {n.pin("J3", 2 * i + 1) for i in range(13)} | {n.pin("J4", 2 * i + 1) for i in range(5)}
    need(connector == set(lines) | {"T_VT", "GND"}, "rule 4", f"connector signals are {sorted(connector)}")
    need(all(n.pin("J3", 2 * i) == "GND" for i in range(1, 14)), "connector", "an even pin is not GND")

    # Rules 1 and 2: every sending gate is off unless OUT_EN and its own select are both high
    reached = set()
    for r, a, oe, y in send:
        on, out = n.pin(r, oe), n.pin(r, y)
        if out is None or out.startswith("unconnected"):
            need(on == "VT", "rule 1", f"spare gate {r}.{y} is not tied off")
            continue
        need(("VT", "22k") in n.resistors(on), "rule 1", f"{on} has no pull-up to VT")
        need("OUT_EN" in nand.get(on, ()) and len(nand.get(on, ())) == 2, "rule 1", f"{on} does not depend on OUT_EN")
        sel = next(iter(nand.get(on, set()) - {"OUT_EN"}), None)
        if sel is None:
            continue
        need(("GND", "8.2k") in n.resistors(sel), "rule 1", f"{sel} has no pull-down")
        need({p for p in n.nets[on] if p[0][0] == "U"} <= {(g[0], g[2]) for g in send} | {(u, "4") for u in n.refs("SN74LVC1G38")}, "rule 1", f"{on} has another driver")
        reached |= {t for t, v in n.resistors(out)}
    need(reached == {f"T_{x}" for x in [f"UIO{i}" for i in range(8)] + ["UO0", "UO1", "UO2"]}, "rule 1", f"sending gates reach {sorted(reached)}")

    # What can drive OUT_OK and OUT_EN
    lvc = n.refs("SN74LVC07A")[0]
    follow = collections.defaultdict(set)
    for a, y in ((1, 2), (3, 4), (5, 6), (9, 8), (11, 10), (13, 12)):
        follow[n.pin(lvc, y)].add(n.pin(lvc, a))
    need(follow["OUT_OK"] == {"ARM", "RST_N", "RUN_OK", "STANDIN_RST_N"}, "rule 1", f"OUT_OK follows {follow['OUT_OK']}")
    need(follow["TW_EN"] == {"OUT_EN", "SEL_TW"}, "rule 1", f"TW_EN follows {follow['TW_EN']}")
    # The controller reads both nets through a resistor. Firmware that drives OUT_OK high must still lose against U5, the weakest
    # part that pulls it low: 3 mA at 0.25 V (SNVSAV2B p5). U9 holds OUT_EN with 24 mA
    for net in ("OUT_OK", "OUT_EN"):
        r = [ohms(v) for t, v in n.resistors(net) if t == f"{net}_MCU"]
        up = sum(1 / (0.99 * ohms(v)) for t, v in n.resistors(net) if t == "+3V3")
        need(len(r) == 1 and "U1" not in {x for x, _ in n.nets[net]} and 3.465 * (1 / (0.99 * r[0]) + up) <= 0.003, "rule 1",
             f"the controller could hold {net} high against the lock-out")
    inv = [r for r in n.refs("SN74LVC1G38") if n.pin(r, 4) == "OUT_OK"]
    need([{n.pin(r, 1), n.pin(r, 2)} for r in inv] == [{"UI7"}], "rule 1", "UI7 does not pull OUT_OK low")
    for x, v in (("ARM", "8.2k"), ("RST_N", "8.2k"), ("ARM_CLK", "8.2k"), ("SEL_TW", "8.2k"), ("SEL_AN", "8.2k"), ("UI7", "8.2k"), ("RUN_OK", "47k"), ("STANDIN_RST_N", "47k"), ("OUT_EN", "10k")):
        need(("GND", v) in n.resistors(x), "rule 1", f"{x} has no pull-down")
    ff, st = n.refs("SN74LVC1G74")[0], n.refs("SN74LVC1G17")[0]
    need((n.pin(st, 2), n.pin(st, 4)) == ("OUT_OK", n.pin(ff, 6)), "rule 1", "latch clear does not follow OUT_OK")
    need((n.pin(ff, 1), n.pin(ff, 2), n.pin(ff, 7), n.pin(ff, 5)) == ("ARM_CLK", "+3V3", "+3V3", "OUT_EN"), "rule 1", "latch is wired wrongly")

    # Rule 2: comparator inputs come from VT, before nothing else
    cmp_ = "U5"
    need(n.refs("TLV6700") == ["U45", "U5"], "rule 2", "the comparators are not U5 and U45")
    ratio = {}
    for p in (3, 4):
        d = dict(n.resistors(n.pin(cmp_, p)))
        k = lambda v: float(v.rstrip("k"))
        ratio[p] = (k(d["VT"]) + k(d["GND"])) / k(d["GND"])
    need(n.pin(cmp_, 1) == n.pin(cmp_, 6) == "OUT_OK", "rule 2", "comparator does not drive OUT_OK")
    e = lambda x, t, s: x * t * (1 + s * 0.002 * (1 - 1 / x))
    uv, ov = ratio[3], ratio[4]
    lim = dict(ratio=(uv, ov), on=(e(uv, .396, -1), e(uv, .404, 1)), off=e(uv, .387, -1), high=(e(ov, .396, -1), e(ov, .404, 1)))
    need(lim["off"] >= 1.6 and lim["on"][1] < 1.71 and lim["high"][0] > 5.25 and lim["high"][1] < 5.5, "rule 2", f"window is {lim}")

    # Rule 3: only VT-powered parts, or paths with a series resistor and an off state, reach the target
    tm, amp = analog_switch(n), [r for r in n.refs("TLV9062") if n.pin(r, 8) == "VT"]
    need(n.pin(tm, 14) == "VT" and len(amp) == 1, "rule 3", "analog switch or buffer is not powered by VT")
    for a in ("AMP_A", "AMP_B"):
        need([v for t, v in n.resistors(a)] == ["100k"], "rule 3", f"{a} is not behind 100k")
    need({n.pin(tm, p) for p in (1, 4)} == {"OUT_EN"} and {n.pin(tm, p) for p in (10, 13)} == {"SEL_AN"}, "rule 1", "analog switches are not locked out")
    for first, second in (((2, 3), (9, 8)), ((5, 6), (12, 11))):
        need(n.pin(tm, first[1]) == n.pin(tm, second[0]), "rule 1", "analog switches are not in series")

    for a in ("T_AN1", "T_AN2"):
        r = [float(v) for t, v in n.resistors(a) if t.startswith("SW_")]
        need(len(r) == 1 and VT_MAX / (0.99 * r[0]) <= ANALOG_MAX_A, "rule 4", f"{a}: a short draws more than the analog switch allows")

    # Independent supplies: the target or the Icepi Zero may be powered while this board is not
    for p in ADC_PADS:
        got = n.pin("U1", p) or ""
        need(got in ADC_NETS or got.startswith("unconnected"), "backfeed", f"{got} is on analogue pad {p}")
    for x in [f"UO{i}" for i in range(8)] + ["UIO7"]:
        mon = f"{x}_MON"
        need(sorted(n.resistors(mon)) == sorted([(x, "470")] + ([("UO3_RX", "1k")] if x == "UO3" else [])), "backfeed", f"{mon} is not {x} behind 470 ohm")
        need({r for r, p in n.nets.get(mon, ()) if r[0] != "R"} == ({"U1"} if x == "UO3" else {"U1", LIGHT_MCU}), "backfeed", f"{mon} does not go to the controller and the light microcontroller alone")
    need(("GND", "4.7k") in n.resistors("UIO7"), "strobe", "UIO7 needs its 4.7k idle pull-down for RP2350-E9")
    # Receivers: each is held off by a pull-up until the controller turns its own enable on
    receivers = {}
    for r in n.refs("SN74LV4T125"):
        if n.pin(r, 14) == "+3V3":
            receivers.update({n.pin(r, y): n.pin(r, oe) for y, (a, oe) in GATES.items() if n.pin(r, a) != "GND"})
    need(receivers == RECEIVERS, "receivers", f"wrong enables: {sorted(set(receivers.items()) ^ set(RECEIVERS.items()), key=str)}")
    for oe in sorted(set(RECEIVERS.values())):
        need(n.resistors(oe) == [("+3V3", "10k")] and "U1" in {r for r, p in n.nets[oe]}, "receivers", f"{oe} has no pull-up or controller pin")
    iso = [r for r in n.refs("TMUX1511") if r != tm]
    need(len(iso) == 1 and [n.pin(iso[0], p) for p in (1, 2, 3, 14)] == ["+3V3", "VT_DIV", "VT_SENSE", "+3V3"], "backfeed", "VT_SENSE is not cut off without 3.3 V")
    need({r for r, p in n.nets["VT_SENSE"] if r[0] != "C"} == {"U1", iso[0]}, "backfeed", "something else drives VT_SENSE")
    for x, pad in (("UIO2", "1"), ("UIO3", "2")):
        up = [t for t, v in n.resistors(x) if v == "2.2k"]
        need(len(up) == 1 and ("D4", pad) in n.nets.get(up[0], ()) and n.val["D4"] == "BAT54A" and n.pin("D4", 3) == "+3V3", "backfeed", f"{x} pull-up has no diode")
        need(not any(t == "+3V3" for t, v in n.resistors(x)), "backfeed", f"{x} has a resistor straight to 3.3 V")

    # The two-way switch is held off while 3.3 V is down
    sv = n.refs("TPS3808")
    need(len(sv) == 1 and [n.pin(sv[0], p) for p in (1, 5, 6)] == ["TW_EN", "+3V3", "+5V"], "rule 1", "no supervisor holds TW_EN low without 3.3 V")

    # Rule 4: every line has ESD protection, and nothing but resistors, ESD parts and the connector touches it
    esd = {n.pin(r, p) for r in n.refs("TPD4E05U06") for p in (1, 2, 4, 5)}
    need(set(lines) | {"T_VT"} <= esd, "rule 4", f"no ESD part on {sorted((set(lines) | {'T_VT'}) - esd)}")
    for l in lines:
        others = {r for r, p in n.nets[l] if r[0] != "R" and r not in ("J3", "J4") and not n.val[r].startswith("TPD4E05U06")}
        need(not others, "rule 4", f"{l} reaches {others} without a resistor")
        need(all(float(v.replace("k", "e3")) >= 100 for t, v in n.resistors(l)), "rule 4", f"{l} has a small resistor")

    need(("GND", "10k") in n.resistors("VT"), "rule 2", "VT has no bleed resistor")

    # Rule 5: VT is only fed from the connector, through the fuse
    feeds = {(r, p) for r, p in n.nets["VT"] if r[0] == "F"}
    need(len(feeds) == 1 and {n.pin(next(iter(feeds))[0], p) for p in (1, 2)} == {"VT", "T_VT"}, "rule 5", "VT feed is wrong")
    need(not any(t in ("+3V3", "+5V") for t, v in n.resistors("VT") + n.resistors("T_VT")), "rule 5", "VT is joined to a host supply")

    exact(n)
    bring_up(n, lim)

    # Contacts
    names = {"3V3": "+3V3"}
    for c in csv.DictReader(open(f"{HERE}/daughterboard/contacts.csv")):
        got = n.pin("J2", c["contact"]) or ""
        want = names.get(c["signal"], c["signal"])
        if want == "KEY":
            need(got.startswith("unconnected") or got == "", "contacts", f"contact {c['contact']} should be open")
        else:
            need(got == want, "contacts", f"contact {c['contact']} is {got}, not {want}")
    return lim


def ohms(value):
    return float(value.replace("k", "e3")) if "k" in value else float(value)


def exact(n):
    """Every control net, line and target net has exactly the pins and resistors in exact_nets.txt, and every part has its supply."""
    want = exact_nets()
    for net, (pins, resistors) in want.items():
        got = {x for x in n.nets.get(net, ()) if not re.match(r"R\d", x[0])}
        need(got == pins, "exact nets", f"{net} has other pins: {sorted(got ^ pins)}")
        need(sorted(n.resistors(net)) == resistors, "exact nets", f"{net} has resistors {sorted(n.resistors(net))}, not {resistors}")
    control = {x for x in n.nets if re.match(r"(ARM|SEL_|OE_|RXOE_|TW_|OUT_|T_|TX_|RX_|SW_|MID_|BUF_|AMP_|DAC_[AB]$|PRAC_|LIGHT_|SHOW_|REF_|VT_|RUN_OK|STANDIN|RST_N|UI7$|CLK$|UIO\d|UO\d|COL\d$|ROW\d|VT$|UV_IN|OV_IN)", x)}
    need(control == set(want), "exact nets", f"only on one side: {sorted(control ^ set(want))}")
    for (ref, pin), name in n.supply.items():
        net = n.pin(ref, pin) or "unconnected"
        kind = re.sub(r"_\w?\d+$", "", name)
        rails = [rail for rail, refs in SUPPLY.items() if ref in refs]
        if "GND" in kind or kind in ("VSS", "V-"):
            rails = ["GND"]
        elif ref == "U1" and kind in CORE:
            rails = [CORE[kind]]
        need([net] == rails, "supplies", f"{ref} pin {pin} ({name}) is on {net}, not {rails}")
    for net in WINDOW_NETS:
        for ref in sorted({r for r, _ in n.nets[net] if re.match(r"R\d", r)}):
            need(n.tolerance.get(ref) == "0.1%", "tolerance", f"{ref} on {net} is not marked 0.1%")


def reached(n, net):
    """The parts a voltage on a net gets to through resistors alone. Supplies stop it."""
    seen, todo, found = set(), [net], set()
    while todo:
        x = todo.pop()
        if x in seen or x in RAILS:
            continue
        seen.add(x)
        found |= {r for r, p in n.nets.get(x, ()) if not re.match(r"[RC]\d", r)}
        todo += [far for far, _ in n.resistors(x)]
    return found


def bring_up(n, lim):
    """The lights, the practice target and the test headers. exact_nets.txt holds the wiring; these are the reasons for it."""
    parts = lambda net: {r for r, p in n.nets.get(net, ()) if not re.match(r"R\d", r)}
    buf = n.refs("SN74LVC3G17")
    need(len(buf) == 1 and [(n.pin(buf[0], a), n.pin(buf[0], y)) for a, y in ((1, 7), (3, 5), (6, 2))] ==
         [(f"{x}_TAP", f"{x}_LIGHT") for x in ("OUT_OK", "OUT_EN", "RST_N")] and n.pin(buf[0], 8) == "+3V3", "bring-up", "the light buffer is wired wrongly")
    # 1k at the safety net: a solder bridge from the small part to 3.3 V or to a neighbour cannot move the net
    for net, tap in (("OUT_OK", "OUT_OK_TAP"), ("OUT_EN", "OUT_EN_TAP"), ("RST_N", "RST_N_TAP"), ("OUT_EN", "OUT_EN_SW")):
        need(n.resistors(tap) == [(net, "1k")], "bring-up", f"{tap} is not behind 1k")
    for net in ("OUT_OK", "OUT_EN", "RST_N"):
        need(not {"U43", "U44"} & parts(net), "bring-up", f"{net} goes to a bring-up part without 1k")
    # Lights: anode to the column, cathode to the row. No light takes current from the target or loads a safety net
    ref = 5
    for k, row in enumerate(LIGHT_ROWS):
        for c, name in enumerate(row):
            d = f"D{ref}"
            ref += 1
            need(n.val.get(d) == name and (n.pin(d, 1), n.pin(d, 2)) == (f"ROW{k}", "FAIL_A" if name == "FAIL" else f"COL{c}_A"), "bring-up", f"{d} is not {name}, or is the wrong way round")
    for d, source in SAFETY_LIGHTS.items():
        need(n.pin(d, 1) == "GND" and [t for t, _ in n.resistors(n.pin(d, 2))] == [source], "bring-up", f"{d} does not show {source}")
    lit = [d for d in n.val if re.match(r"D\d", d) and "VT" in {n.pin(d, 1), n.pin(d, 2), *(t for t, _ in n.resistors(n.pin(d, 2) or ""))}]
    need(not lit, "rule 5", f"{lit} would take current from the target")

    # TARGET OK: a comparator of its own shorts the light out when VT is outside the window
    ohm = {x: dict(n.resistors(x)) for x in ("SHOW_UV", "SHOW_OV")}
    need([n.pin("U45", p) for p in range(1, 7)] == ["LED31_A", "GND", "SHOW_UV", "SHOW_OV", "+3V3", "LED31_A"] and n.pin("D31", 1) == "GND" and n.pin("D31", 2) == "LED31_A"
         and n.resistors("LED31_A") == [("+3V3", "1k")] and set(ohm["SHOW_UV"]) == {"VT", "SHOW_OV"} and set(ohm["SHOW_OV"]) == {"SHOW_UV", "GND"},
         "bring-up", "TARGET OK does not show the voltage window")
    top, mid, low = ohms(ohm["SHOW_UV"].get("VT", "1")), ohms(ohm["SHOW_UV"].get("SHOW_OV", "1")), ohms(ohm["SHOW_OV"].get("GND", "1"))
    lim["shown"] = 0.4 * (top + mid + low) / (mid + low), 0.4 * (top + mid + low) / low
    need(all(abs(a - b) < 0.03 for a, b in zip(lim["shown"], (0.4 * lim["ratio"][0], 0.4 * lim["ratio"][1]))), "bring-up", f"TARGET OK shows another window: {lim['shown']}")

    # The light microcontroller is dark until its firmware runs, and never on a line without a resistor or buffer
    for line in LINES_SEEN:
        need(LIGHT_MCU not in parts(line), "bring-up", f"{line} reaches {LIGHT_MCU} without a resistor")
    need(not any(r in (LIGHT_MCU, "U43", "J22") or re.match("Q", r) for net in n.nets if net in CONTROL_NETS or net.startswith(CONTROL_PREFIX) for r in parts(net)), "bring-up",
         "the light microcontroller, its transistors or its header are on a control net")
    aup = n.refs("SN74AUP2G17")
    need(len(aup) == 1 and [n.pin(aup[0], p) for p in (1, 6, 3, 4, 5)] == ["UIO2", "UIO2_SENSE", "UIO3", "UIO3_SENSE", "+3V3"], "bring-up", "the UIO2 and UIO3 buffer is wired wrongly")
    for i in range(3):
        need(("GND", "10k") in n.resistors(f"ROW{i}_G"), "bring-up", f"ROW{i}_G has no pull-down")

    # Practice target: two switches in series on each line. The first is off while OUT_EN is high, the second until the firmware asks
    sw = n.refs("SN74CB3Q3125")
    want = {1: "OUT_EN_SW", 4: "OUT_EN_SW", 10: "PRAC_OFF", 13: "PRAC_OFF", 2: "UIO2", 3: "PRAC_MID2", 12: "PRAC_MID2", 11: "PRAC_UIO2",
            5: "UIO3", 6: "PRAC_MID3", 9: "PRAC_MID3", 8: "PRAC_UIO3", 14: "+3V3", 7: "GND"}
    need(len(sw) == 1 and all(n.pin(sw[0], p) == net for p, net in want.items()), "practice", "the practice switch is wired wrongly")
    need(n.resistors("PRAC_OFF") == [("+3V3", "8.2k")] and parts("PRAC_OFF") == {LIGHT_MCU, sw[0]}, "practice", "PRAC_OFF has no pull-up, or another driver")
    for net in ("PRAC_UIO2", "PRAC_UIO3"):
        need(parts(net) == {sw[0]} and all(ohms(v) >= 200 for _, v in n.resistors(net)), "practice", f"{net} is wrong")

    # Connectors are found by footprint. All but the known ones are test headers: one resistor each, from a harmless net, and GND on pin 2
    found = n.connectors() - OTHER_CONNECTORS
    need(found == set(HEADERS) and OTHER_CONNECTORS <= n.connectors(), "headers", f"connectors differ: {sorted(found ^ set(HEADERS))}")
    pads, lifted = {n.pin("U1", p) for p in ADC_PADS}, []
    for ref in sorted(found):
        tap = n.pin(ref, 1)
        need(n.pin(ref, 2) == "GND" and {p for r, p in n.of if r == ref} == {"1", "2"}, "headers", f"{ref} pin 2 is {n.pin(ref, 2)}, or it has more pins")
        need(parts(tap) == {ref} and n.resistors(tap) == [HEADERS.get(ref)], "headers", f"{ref} is {n.resistors(tap)} and {sorted(parts(tap))}, not {HEADERS.get(ref)}")
        for far, v in n.resistors(tap):
            need(far not in pads and far not in CONTROL_NETS and not far.startswith(CONTROL_PREFIX), "headers", f"{ref} reaches {far}")
            if far in ("VT", "BUF_A"):       # the analog buffer's output is taken as shorted to its supply, VT
                lifted.append(ohms(v))
        far = n.behind(tap)
        lim.setdefault("on pins", {})[ref] = {r for r in reached(n, tap) if r in ("U1", LIGHT_MCU)} if far not in RAILS else set()
    lim["on pins"]["J22"] = set().union(*(reached(n, n.pin("J22", p)) for p in (1, 3, 4))) & {"U1", LIGHT_MCU}
    got = {ref: r for ref, r in lim["on pins"].items() if r}
    need(got == HEADERS_ON_PINS, "headers", f"headers that reach a microcontroller pin: {got}")
    # Every header that can lift VT, at once, against the 10k bleed alone (1% parts). The other loads on VT only lower it
    need(("GND", "10k") in n.resistors("VT"), "headers", "VT has no bleed resistor")
    feed = 0.99 / sum(1 / r for r in lifted) if lifted else float("inf")
    lim["header"] = HEADER_MAX * 10.1e3 / (10.1e3 + feed)
    need(lim["header"] < lim["off"], "headers", f"{HEADER_MAX} V on the headers lifts VT to {lim['header']:.2f} V, and outputs may stay on from {lim['off']:.2f} V")


# The practice switch works from 2.3 V (SCDS143E p4). U41's brown-out reset must release PRAC_OFF before 3.3 V falls that far.
SWITCH_MIN = 2.3
BOR_FALL_MIN = (1.95, 2.10, 2.40, 2.70)   # lowest falling threshold of levels 1 to 4 (DS13867 p43)
PDR_FALL_MIN = 1.88                       # the reset that is always there (p42)
LOAD_A = 1.0                              # fastest fall: the input is gone and the board still draws the regulator's full rating,
CAP_LEFT = 0.5                            # from half the marked capacitance (assumed, for tolerance and DC bias). The input's own is ignored
PRAC_OFF_PF = 25                          # U41 5 pF, two switch inputs of 3.5 pF, 42 mm of track, rounded up
PRAC_OFF_LEAK = 12.1e-6                   # U41 10.07 uA (p65), two switch inputs of 1 uA (SCDS143E p5)
RESET_US = 5                              # wanted for U41's reset to act. ST gives no figure, so this is a design choice


def option_bits():
    """The option bits the light microcontroller's firmware insists on before it joins the practice target."""
    text = open(f"{HERE}/../firmware/lights/practice.h", encoding="utf-8").read()
    return int(re.search(r"#define BOR_OPTION_BITS 0x([0-9A-F]+)u", text)[1], 16)


def reset_below(bits):
    """The lowest supply at which U41 may still run and hold PRAC_OFF low."""
    # BORF_LEV, the falling level, is bits 12:11. Bits 10:9 are the rising level (RM0490 Rev 6 p85)
    return BOR_FALL_MIN[bits >> 11 & 3] if bits >> 8 & 1 else PDR_FALL_MIN


def brownout(n, lim, bits):
    """3.3 V falls during practice, with OUT_EN low: the second switch must be off before U43 leaves its range, and in time."""
    level = {"OUT_EN": False}
    for mv in range(3300, 0, -10):
        joined = practice_joined(n, level, mv / 1000, set(), reset_below(bits))
        need(not joined if mv / 1000 < SWITCH_MIN else joined or mv / 1000 < reset_below(bits), "brown-out", f"the practice switch is {'on' if joined else 'off'} at {mv / 1000} V")
    farad = CAP_LEFT * sum(float(n.val[r][:-2]) * {"u": 1e-6, "n": 1e-9, "p": 1e-12}[n.val[r][-2]] for r, _ in n.nets["+3V3"] if re.match(r"C\d", r))
    slew = LOAD_A / farad                                                    # V/s
    need(slew <= 1e5, "brown-out", f"3.3 V can fall faster than U41 allows, 10 us/V (DS13867 p42): {slew / 1e6:.2f} V/us")
    r = sum(1.01 * ohms(v) for t, v in n.resistors("PRAC_OFF") if t == "+3V3") or float("inf")
    rise = 0
    for rail, high in ((2.7, 2.0), (SWITCH_MIN, 1.7)):                       # the switch's high level, above and below 2.7 V
        top = rail - r * PRAC_OFF_LEAK
        rise = max(rise, r * PRAC_OFF_PF * 1e-12 * math.log(top / (top - high))) if top > high else float("inf")
    left = (reset_below(bits) - SWITCH_MIN) / slew - rise - 12e-9            # 12 ns: the switch turns off (SCDS143E p6)
    lim["brown-out"] = reset_below(bits), farad, slew, rise, left
    need(left >= RESET_US * 1e-6, "brown-out", f"only {left * 1e6:.1f} us for U41's reset to act")


def practice_joined(n, level, volts, high, runs_from=0):
    """Whether the practice target is joined to a line: 3.3 V present, and both switches in series on, which means both enables low.

    volts = the 3.3 V supply. Below runs_from U41 is in reset, its pins are open, and the pull-up decides PRAC_OFF."""
    if volts < runs_from and any(t == "+3V3" for t, _ in n.resistors("PRAC_OFF")):
        high = high | {"PRAC_OFF"}
    sw = n.refs("SN74CB3Q3125")[0]

    def is_high(net):
        through = n.behind(net) if net not in level and net not in high else None    # a tap follows its safety net
        return level.get(net, net in high) or bool(through) and level.get(through, through in high) and through != "+3V3"
    return volts > 0 and any(not is_high(n.pin(sw, a)) and not is_high(n.pin(sw, b)) for a, b in ((1, 13), (4, 10)))


def analog_switch(n):
    return next((r for r in n.refs("TMUX1511") if n.pin(r, 3) == "MID_A"), "U33")      # by its wiring, so that a wrong supply is reported


def outputs_on(n, v5, v33, target, in_range, high, clock, level=None):
    """Work out which lines are driven, from the parts in the netlist. high = nets the controller or emulator holds high.

    The latch starts cleared, which the ARM pull-down ensures. clock = a new ARM_CLK edge arrives after everything else settles.
    """
    rail = {"+3V3": v33, "+5V": v5, "VT": target, "GND": False}
    powered = lambda r, p: rail[n.pin(r, p)]
    level = {} if level is None else level

    def read(net):
        if net in rail:
            return rail[net]
        if net in level:
            return level[net]
        return v33 and net in high           # otherwise its pull-down holds it low

    def wired(net):                          # open-drain net: low if any powered part pulls, else its pull-up rail
        for r, p in n.nets[net]:
            v = n.val[r]
            if v.startswith("SN74LVC07A") and powered(r, 14) and p in ("2", "4", "6", "8", "10", "12"):
                a = {"2": 1, "4": 3, "6": 5, "8": 9, "10": 11, "12": 13}[p]
                if not read(n.pin(r, a)):
                    return False
            if v.startswith("SN74LVC1G38") and p == "4" and powered(r, 5) and read(n.pin(r, 1)) and read(n.pin(r, 2)):
                return False
            if v.startswith("TPS3808") and p == "1" and powered(r, 6) and not rail[n.pin(r, 5)]:
                return False
            if v.startswith("TLV6700") and p in ("1", "6") and powered(r, 5) and not (target and in_range):
                return False
        return any(rail.get(t) for t, _ in n.resistors(net))

    level["OUT_OK"] = wired("OUT_OK")
    ff, st = n.refs("SN74LVC1G74")[0], n.refs("SN74LVC1G17")[0]
    level[n.pin(st, 4)] = powered(st, 5) and read(n.pin(st, 2))
    clear = not read(n.pin(ff, 6))
    level[n.pin(ff, 5)] = bool(powered(ff, 8) and not clear and clock)
    level["TW_EN"] = wired("TW_EN")
    on = set()
    for r in n.refs("SN74LV4T125"):
        if n.pin(r, 14) == "VT" and target:
            for y, (a, oe) in GATES.items():
                if n.pin(r, oe) != "VT" and not wired(n.pin(r, oe)):
                    on.add(n.pin(r, y))
    if level["TW_EN"]:
        on.add("two-way")
    tm = analog_switch(n)
    if powered(tm, 14) and all(read(n.pin(tm, p)) for p in (1, 4, 10, 13)):
        on.add("analog")
    return on


def lockout_table(n):
    """Try every combination of supplies, controls and faults with every select line high."""
    selects = {x for x in n.nets if x.startswith("SEL_")}
    controls = ["ARM", "RST_N", "RUN_OK", "STANDIN_RST_N", "UI7"]
    good = {"ARM", "RST_N", "RUN_OK", "STANDIN_RST_N"}
    count = 0
    for v5, v33, target, in_range, clock in itertools.product((False, True), repeat=5):
        for bits in itertools.product((False, True), repeat=5):
            high = {c for c, b in zip(controls, bits) if b}
            allowed = v33 and target and in_range and clock and high == good
            level = {}
            on = outputs_on(n, v5, v33, target, in_range, high | selects, clock, level)
            joined = practice_joined(n, level, 3.3 * v33, high | selects)          # PRAC_OFF low: the firmware always asks
            need(not practice_joined(n, level, 3.3 * v33, high | selects | {"PRAC_OFF"}), "practice", "the practice target is joined without being asked for")
            need(not (joined and on), "practice", f"the practice target is joined while {sorted(on)} are on")
            need(joined == (v33 and not allowed), "practice", "the practice target does not follow OUT_EN")
            need(bool(on) == allowed, "lock-out", f"+5V {v5}, +3V3 {v33}, target {target}, in range {in_range}, edge {clock}, high {sorted(high)}: {sorted(on)}")
            if allowed:
                want = 15 if v5 else 14          # the two-way switch is biased from +5 V
                need(len(on) == want, "lock-out", f"{len(on)} outputs can be turned on, not {want}")
                need(not outputs_on(n, v5, v33, target, in_range, high, clock), "lock-out", "an output is on with no select high")
            count += 1
    # Energize each select alone. The four upper UIO senders must only turn on together.
    selected = {f"SEL_{line}": {f"TX_{line}"} for line in ("UIO0", "UIO1", "UIO2", "UIO3", "UO0", "UO1", "UO2")}
    selected.update(SEL_UIO47={f"TX_UIO{i}" for i in range(4, 8)}, SEL_TW={"two-way", "PU_UIO2", "PU_UIO3"}, SEL_AN={"analog"})
    for sel, expected in selected.items():
        on = outputs_on(n, True, True, True, True, good | {sel}, True)
        need(on == expected, "selects", f"{sel} drives {sorted(on)}, expected {sorted(expected)}")
    return count


def adapter(n):
    for c in csv.DictReader(open(f"{HERE}/daughterboard/contacts.csv")):
        sig, pin, got = c["signal"], c["icepi_header_pin"], n.pin("J2", c["contact"]) or "unconnected"
        if pin == "-":
            need(got.startswith("unconnected"), "adapter", f"contact {c['contact']} {sig} should be open")
        elif pin == "GND":
            need(got == "GND", "adapter", f"contact {c['contact']} should be GND")
        elif sig == "UO3" or sig.startswith("UI") and not sig.startswith("UIO"):     # UO3 too: the controller may drive it
            need((n.pin("J1", pin), "1k") in n.resistors(got), "adapter", f"{sig} has no 1k to header pin {pin}")
        else:
            need(got == n.pin("J1", pin) == sig, "adapter", f"{sig} does not reach header pin {pin}")
    for p in (1, 2, 4, 17):
        need((n.pin("J1", p) or "unconnected").startswith("unconnected"), "adapter", f"header supply pin {p} is connected")
    for p, sig in ((18, "RUN_OK"), (22, "STANDIN_RST_N")):
        need((sig, "1k") in n.resistors(n.pin("J1", p)), "adapter", f"header pin {p} does not reach {sig}")
    need([n.pin("J3", i) for i in (1, 2, 3)] == ["RUN_OK", "GND", "STANDIN_RST_N"], "adapter", "run header order")


if __name__ == "__main__":
    m = Net(f"{HERE}/main-board/main-board.kicad_sch")
    need([m.pin("J6", i) for i in (1, 2, 3)] == ["RUN_OK", "GND", "STANDIN_RST_N"], "adapter", "main board run header order")
    lim = main_board(m)
    states = lockout_table(m)
    brownout(m, lim, option_bits())
    adapter(Net(f"{HERE}/icepi-adapter/icepi-adapter.kicad_sch"))
    print(f"Target voltage: on above {lim['on'][0]:.2f}-{lim['on'][1]:.2f} V, off below {lim['off']:.2f} V or above {lim['high'][0]:.2f}-{lim['high'][1]:.2f} V")
    print(f"Test headers: {HEADER_MAX} V on all of them lifts VT to {lim['header']:.2f} V at most, below the {lim['off']:.2f} V where outputs turn off")
    print("Headers that reach a microcontroller pin through resistors only: " + ", ".join(f"{m.val[r]} ({r}: {' '.join(sorted(u))})" for r, u in sorted(lim["on pins"].items(), key=lambda x: int(x[0][1:])) if u))
    v, farad, slew, rise, left = lim["brown-out"]
    print(f"3.3 V failing during practice: U41 resets at {v:.2f} V or above, the switch works to {SWITCH_MIN} V. At {LOAD_A:.0f} A from {farad * 1e6:.0f} uF that is "
          f"{(v - SWITCH_MIN) / slew * 1e6:.1f} us. PRAC_OFF rises in {rise * 1e6:.2f} us, which leaves {left * 1e6:.1f} us for the reset to act")
    print(f"Lock-out, worked out from the netlist: {states} combinations of supplies, controls and faults")
    print("Checks: " + ", ".join(f"{k} {v}" for k, v in sorted(COUNT.items())))
    print("\n".join(FAIL) if FAIL else "All passed.")
    sys.exit(1 if FAIL else 0)
