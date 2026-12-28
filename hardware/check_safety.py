#!/usr/bin/env python3
"""Test the exported netlists against the safety rules in docs/concept.md. Needs kicad-cli.

This reads the netlist KiCad exports, not the generator's tables, so a drawing mistake shows up here.
It checks connections, then works out which outputs are on for every combination of supplies, controls and faults, and how far a voltage on a
test header can lift the target supply. It does not check timing or the layout. test_check_safety.py proves that it catches faults.
"""
import collections, csv, itertools, os, re, subprocess, sys, tempfile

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
    comps = re.findall(r'\(comp \(ref "([^"]+)"\)\s*\(value "([^"]*)"\)', re.sub(r"\s*\n\s*", " ", s))
    twice = [r for r, k in collections.Counter(r for r, _ in comps).items() if k > 1]
    need(not twice, "references", f"used by two parts: {twice}")
    values = dict(comps)
    nets, seen = {}, set()
    for chunk in re.split(r"\(net\s", s[s.index("(nets"):])[1:]:
        name = re.search(r'\(name "([^"]*)"\)', chunk)[1].lstrip("/")
        nodes = set(re.findall(r'\(node\s*\(ref "([^"]+)"\)\s*\(pin "([^"]+)"\)', chunk))
        for x in nodes:
            need(x not in seen, "references", f"{x} is on two nets")
        seen |= nodes
        nets[name] = nodes
    return values, nets


class Net:
    def __init__(self, sch):
        self.val, self.nets = netlist(sch)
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

    def driver(self, net, table):
        return [(r, table[p]) for r, p in self.nets[net] if self.val[r].startswith(("SN74LV4T125",)) and p in table]


# U1 pins 49 to 58 are GPIO40-47, the analogue pads: IOVDD + 0.5 V at most, so only 3.3 V logic of this board may reach them
ADC_PADS = ("49", "52", "53", "54", "55", "56", "57", "58")
ADC_NETS = {"RXOE_UI", "SEL_TW", "OUT_EN", "OUT_OK", "VT_SENSE", "LED_STATUS", "ARM", "ARM_CLK"}
RECEIVERS = {**{f"UIO{i}": f"RXOE_UIO{i}" for i in range(4)}, **{f"UIO{i}": "RXOE_UIO47" for i in range(4, 8)},
             **{f"UI{i}": "RXOE_UI" for i in (1, 2, 4)}}                 # line to the emulator -> enable of its receiver
ANALOG_MAX_A = 0.025                  # TMUX1511 continuous current per channel (SCDS390B p4)
VT_MAX = 5.42                         # highest voltage at which outputs may be on


LIGHT_MCU = "U41"
LINES_SEEN = [f"UIO{i}" for i in range(8)] + [f"UO{i}" for i in range(8)]
MCU_NETS = {"+3V3", "GND", "LIGHT_NRST", "LIGHT_SWDIO", "LIGHT_SWCLK", "PRAC_SCL", "PRAC_SDA", "SEL_PRAC", "UIO7_MON", *(f"UO{i}_MON" for i in range(8)),
            *(f"UIO{i}_SENSE" for i in range(7)), *(f"COL{i}" for i in range(8)), *(f"ROW{i}_G" for i in range(3))}
SAFETY_NETS = {"OUT_OK": {"U1", "U5", "U6", "U7", "U8", "U44"}, "OUT_EN": {"U1", "U6", "U9", "U33", "U43", "U44"}}   # besides the select gates
SAFETY_LIGHTS = {"D29": "+5V", "D30": "+3V3", "D31": "OUT_OK_LIGHT", "D2": "OUT_EN_LIGHT", "D32": "RST_N_LIGHT"}
HEADERS = {"J7": ("+5V", "10k"), "J8": ("+3V3", "10k"), "J9": ("DVDD", "10k"), "J10": ("VT", "100k"), "J11": ("CLK", "1k"), "J12": ("RST_N_LIGHT", "1k"),
           "J13": ("OUT_OK_LIGHT", "1k"), "J14": ("OUT_EN_LIGHT", "1k"), "J15": ("UIO0", "1k"), "J16": ("UIO1", "1k"), "J17": ("UIO2_SENSE", "1k"),
           "J18": ("UIO3_SENSE", "1k"), "J19": ("UIO7", "1k"), "J20": ("UO0", "1k"), "J21": ("BUF_A", "100k")}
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
        need("OUT_EN" in nand.get(on, ()) and len(nand[on]) == 2, "rule 1", f"{on} does not depend on OUT_EN")
        sel = (nand[on] - {"OUT_EN"}).pop()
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
    inv = [r for r in n.refs("SN74LVC1G38") if n.pin(r, 4) == "OUT_OK"]
    need([{n.pin(r, 1), n.pin(r, 2)} for r in inv] == [{"UI7"}], "rule 1", "UI7 does not pull OUT_OK low")
    for x, v in (("ARM", "8.2k"), ("RST_N", "8.2k"), ("ARM_CLK", "8.2k"), ("SEL_TW", "8.2k"), ("SEL_AN", "8.2k"), ("UI7", "8.2k"), ("RUN_OK", "47k"), ("STANDIN_RST_N", "47k"), ("OUT_EN", "10k")):
        need(("GND", v) in n.resistors(x), "rule 1", f"{x} has no pull-down")
    ff, st = n.refs("SN74LVC1G74")[0], n.refs("SN74LVC1G17")[0]
    need((n.pin(st, 2), n.pin(st, 4)) == ("OUT_OK", n.pin(ff, 6)), "rule 1", "latch clear does not follow OUT_OK")
    need((n.pin(ff, 1), n.pin(ff, 2), n.pin(ff, 7), n.pin(ff, 5)) == ("ARM_CLK", "+3V3", "+3V3", "OUT_EN"), "rule 1", "latch is wired wrongly")

    # Rule 2: comparator inputs come from VT, before nothing else
    cmp_ = n.refs("TLV6700")[0]
    ratio = {}
    for p in (3, 4):
        d = dict(n.resistors(n.pin(cmp_, p)))
        k = lambda v: float(v.rstrip("k"))
        ratio[p] = (k(d["VT"]) + k(d["GND"])) / k(d["GND"])
    need(n.pin(cmp_, 1) == n.pin(cmp_, 6) == "OUT_OK", "rule 2", "comparator does not drive OUT_OK")
    e = lambda x, t, s: x * t * (1 + s * 0.002 * (1 - 1 / x))
    uv, ov = ratio[3], ratio[4]
    lim = dict(on=(e(uv, .396, -1), e(uv, .404, 1)), off=e(uv, .387, -1), high=(e(ov, .396, -1), e(ov, .404, 1)))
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
        need(n.resistors(mon) == [(x, "470")], "backfeed", f"{mon} is not {x} behind 470 ohm")
        need({r for r, p in n.nets.get(mon, ()) if r[0] != "R"} == {"U1", LIGHT_MCU}, "backfeed", f"{mon} does not go to the controller and the light microcontroller alone")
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
        up = [t for t, v in n.resistors(x) if v == "3k"]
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


def bring_up(n, lim):
    """The lights, the practice target and the test headers must not reach a safety net, and must not reach the target."""
    parts = lambda net: {r for r, p in n.nets.get(net, ()) if not re.match(r"R\d", r)}
    # Safety nets go only to the parts that need them. No light, header or microcontroller pin
    nands = set(n.refs("SN74LVC1G38"))
    for net, allowed in SAFETY_NETS.items():
        extra = parts(net) - allowed - nands
        need(not extra, "bring-up", f"{net} reaches {sorted(extra)}")
        need(n.resistors(net) == [("+3V3", "4.7k")] if net == "OUT_OK" else n.resistors(net) == [("GND", "10k")], "bring-up", f"{net} has resistors {n.resistors(net)}")
    buf = n.refs("SN74LVC3G17")
    need(len(buf) == 1 and [(n.pin(buf[0], a), n.pin(buf[0], y)) for a, y in ((1, 7), (3, 5), (6, 2))] ==
         [(x, f"{x}_LIGHT") for x in ("OUT_OK", "OUT_EN", "RST_N")] and n.pin(buf[0], 8) == "+3V3", "bring-up", "the light buffer is wired wrongly")
    for x in ("OUT_OK", "OUT_EN", "RST_N"):
        need(parts(f"{x}_LIGHT") == set(buf), "bring-up", f"{x}_LIGHT reaches {parts(f'{x}_LIGHT') - set(buf)}")
    for d, source in SAFETY_LIGHTS.items():
        need(n.pin(d, 1) == "GND" and [t for t, _ in n.resistors(n.pin(d, 2))] == [source], "bring-up", f"{d} does not show {source}")
    lit = [d for d in n.val if re.match(r"D\d", d) and "VT" in {n.pin(d, 1), n.pin(d, 2), *(t for t, _ in n.resistors(n.pin(d, 2) or ""))}]
    need(not lit, "rule 5", f"{lit} would take current from the target")

    # The light microcontroller: only its own nets, only resistors or an input buffer to the lines, and dark until its firmware runs
    got = {net for (r, _), net in n.of.items() if r == LIGHT_MCU and not net.startswith("unconnected")}
    need(got == MCU_NETS, "bring-up", f"{LIGHT_MCU} differs on {sorted(got ^ MCU_NETS)}")
    for line in LINES_SEEN:
        need(LIGHT_MCU not in parts(line), "bring-up", f"{line} reaches {LIGHT_MCU} without a resistor")
    aup = n.refs("SN74AUP2G17")
    need(len(aup) == 1 and [n.pin(aup[0], p) for p in (1, 6, 3, 4, 5)] == ["UIO2", "UIO2_SENSE", "UIO3", "UIO3_SENSE", "+3V3"], "bring-up", "the UIO2 and UIO3 buffer is wired wrongly")
    for i in (0, 1, 4, 5, 6):
        need((f"UIO{i}", "1k") in n.resistors(f"UIO{i}_SENSE") and parts(f"UIO{i}_SENSE") == {LIGHT_MCU}, "bring-up", f"UIO{i}_SENSE is wrong")
    for i in range(3):
        need(("GND", "10k") in n.resistors(f"ROW{i}_G"), "bring-up", f"ROW{i}_G has no pull-down")

    # Practice target: one switch, off while OUT_EN is high, and parked on an open contact until the firmware selects it
    sw = n.refs("TS3USB30E")
    want = {4: "UIO2", 6: "UIO3", 9: "OUT_EN", 1: "SEL_PRAC", 3: "PRAC_UIO2", 7: "PRAC_UIO3", 10: "+3V3", 5: "GND"}
    need(len(sw) == 1 and all(n.pin(sw[0], p) == net for p, net in want.items()), "practice", "the practice switch is wired wrongly")
    need(all((n.pin(sw[0], p) or "unconnected").startswith("unconnected") for p in (2, 8)), "practice", "the parked side of the switch is connected")
    need(("GND", "8.2k") in n.resistors("SEL_PRAC") and parts("SEL_PRAC") == {LIGHT_MCU, sw[0]}, "practice", "SEL_PRAC has no pull-down, or another driver")
    for net in ("PRAC_UIO2", "PRAC_UIO3"):
        need(parts(net) == {sw[0]} and all(ohms(v) >= 200 for _, v in n.resistors(net)), "practice", f"{net} is wrong")

    # Test headers: one resistor each, from a net on the list, and GND on pin 2
    lifted = []
    for ref, (source, value) in HEADERS.items():
        tap = n.pin(ref, 1)
        need(n.pin(ref, 2) == "GND", "headers", f"{ref} pin 2 is {n.pin(ref, 2)}")
        need(parts(tap) == {ref} and n.resistors(tap) == [(source, value)], "headers", f"{ref} is {n.resistors(tap)} and {sorted(parts(tap))}, not {value} to {source}")
        for far, v in n.resistors(tap):
            pads = {n.pin("U1", p) for p in ADC_PADS}
            need(far not in pads and far not in SAFETY_NETS and not far.startswith(("T_", "SEL_", "ARM", "TW_")) and far not in ("RST_N", "UI7", "RUN_OK", "STANDIN_RST_N"),
                 "headers", f"{ref} reaches {far}")
            if far in ("VT", "BUF_A"):       # the analog buffer's output is taken as shorted to its supply, VT
                lifted.append(ohms(v))
    # Every header that can lift VT, at once, against the 10k bleed alone (1% parts). The other loads on VT only lower it
    need(("GND", "10k") in n.resistors("VT"), "headers", "VT has no bleed resistor")
    feed = 0.99 / sum(1 / r for r in lifted) if lifted else float("inf")
    lim["header"] = HEADER_MAX * 10.1e3 / (10.1e3 + feed)
    need(lim["header"] < lim["off"], "headers", f"{HEADER_MAX} V on the headers lifts VT to {lim['header']:.2f} V, and outputs may stay on from {lim['off']:.2f} V")


def practice_joined(n, level, v33, high):
    """Whether the practice target is joined to UIO2 and UIO3."""
    sw = n.refs("TS3USB30E")[0]
    enable, select = n.pin(sw, 9), n.pin(sw, 1)
    return v33 and not level.get(enable, enable in high) and select in high


def analog_switch(n):
    return next(r for r in n.refs("TMUX1511") if n.pin(r, 14) == "VT")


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
            joined = practice_joined(n, level, v33, high | selects)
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
    selected.update(SEL_UIO47={f"TX_UIO{i}" for i in range(4, 8)}, SEL_TW={"two-way", "PU_UIO2", "PU_UIO3"}, SEL_AN={"analog"}, SEL_PRAC=set())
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
        elif sig.startswith("UI") and not sig.startswith("UIO"):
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
    adapter(Net(f"{HERE}/icepi-adapter/icepi-adapter.kicad_sch"))
    print(f"Target voltage: on above {lim['on'][0]:.2f}-{lim['on'][1]:.2f} V, off below {lim['off']:.2f} V or above {lim['high'][0]:.2f}-{lim['high'][1]:.2f} V")
    print(f"Test headers: {HEADER_MAX} V on all of them lifts VT to {lim['header']:.2f} V at most, below the {lim['off']:.2f} V where outputs turn off")
    print(f"Lock-out, worked out from the netlist: {states} combinations of supplies, controls and faults")
    print("Checks: " + ", ".join(f"{k} {v}" for k, v in sorted(COUNT.items())))
    print("\n".join(FAIL) if FAIL else "All passed.")
    sys.exit(1 if FAIL else 0)
