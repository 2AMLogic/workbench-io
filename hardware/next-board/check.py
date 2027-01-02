#!/usr/bin/env python3
"""Check the next board's netlist against its safety rules, and its power budget. Needs kicad-cli.

  check.py           print the results, exit 1 on a problem

The checks read the exported netlist, not the generator, so a wrong connection in the drawing is caught.
This checks connections and arithmetic. It does not prove that the circuit works.
"""
import re, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "sim")]
import design as d  # noqa: E402
import next_pins    # noqa: E402

CAP_LIMIT = {"100nF": 16, "1uF": 25, "4.7uF": 16, "10uF": 25, "22uF": 25, "220nF": 16}      # V. Others are 50 V parts
RAIL = {"VP": 26.8, "VWH": 24.6, "HV_RAW": 25.2, "VCC_HV": 25.2, "VN": 15, "PD_VBUS": 16, "VPD": 16, "5V_IO": 5.5, "5V_ISO": 5.9, "VL": 5.4, "VCC_IO": 5.4, "VFP": 5.5, "VCLAMP": 5.5}


def read(path):
    """{ref: (value, {pin: net})} from a KiCad netlist."""
    t = Path(path).read_text(encoding="utf-8")
    head, tail = t.split("(nets", 1)
    parts = {r: [v, {}] for r, v in re.findall(r'\(comp\s+\(ref "([^"]+)"\)\s*\(value "([^"]*)"\)', head)}
    for name, body in re.findall(r'\(net\s+\(code "\d+"\)\s+\(name "([^"]*)"\)(.*?)(?=\(net\s+\(code|\Z)', tail, re.S):
        for ref, pin in re.findall(r'\(ref "([^"]+)"\)\s*\(pin "([^"]+)"', body):
            parts[ref][1][pin] = name
    return parts


def export():
    with tempfile.TemporaryDirectory() as t:
        out = Path(t) / "n.net"
        subprocess.run(["kicad-cli", "sch", "export", "netlist", "-o", str(out), str(HERE / "next-board.kicad_sch")], check=True, capture_output=True)
        return read(out)


class Net:
    def __init__(self, parts):
        self.parts, self.on = parts, {}
        for ref, (value, pins) in parts.items():
            for pin, net in pins.items():
                self.on.setdefault(net, []).append((ref, value, pin))

    def refs(self, net, kind=None):
        return {r for r, v, _ in self.on.get(net, []) if kind is None or v.startswith(kind)}

    def pull(self, net, rail):
        """Is there one resistor, or array element, from net to rail?"""
        for ref, value, pin in self.on.get(net, []):
            pins = self.parts[ref][1]
            if ref.startswith("RN"):
                if pins[str(9 - int(pin))] == rail:
                    return True
            elif ref[0] == "R" and sorted(pins.values()) == sorted([net, rail]):
                return True
        return False


def driver_problems(n):
    """Check the gated enables all the way to the fast shifters and wide output switches."""
    parts, bad = n.parts, []
    need = lambda ok, text: None if ok else bad.append(text)
    gates = {}
    for v, pins in parts.values():
        if v == "74LVC244PW" and pins.get("1") == "OUT_EN_N" == pins.get("19"):
            for i, o in ((2, 18), (4, 16), (6, 14), (8, 12), (17, 3), (15, 5), (13, 7), (11, 9)):
                gates[pins.get(str(o))] = pins.get(str(i))
    drivers = {f"DIR_{x}": f"Q_{x}" for x in d.UIO + d.UO} | {f"{a}{k}": f"{b}{k}" for k in range(4) for a, b in (("WD_EN", "WD_EN_Q"), ("WL_ON", "WL_ON_Q"))}
    for net, q in drivers.items():
        need(gates.get(net) == q, f"{net} is not gated from {q}")
        need(n.pull(net, "GND"), f"{net} has no pull-down")
        need(all(v in ("74LVC244PW", "SN74LXC1T45DCK", "TMUX7219DGK") or r[0] == "R" for r, v, _ in n.on.get(net, [])), f"{net} has another driver")
    for x in d.UIO + d.UO:
        sh = [parts[r][1] for r, v, p in n.on.get(f"DIR_{x}", []) if v == "SN74LXC1T45DCK" and p == "5"]
        need(len(sh) == 1 and sh[0]["4"] == f"B_{x}" and sh[0]["6"] == "VL" and sh[0]["1"] == "+3V3", f"{x}: shifter wiring")
    ui = [p for v, p in parts.values() if v == "SN74LXC8T245PW"]
    need(len(ui) == 1 and ui[0].get("2") == ui[0].get("22") == "GND", "input shifter must be enabled towards the routing logic")
    for k in range(4):
        switches = [p for v, p in parts.values() if v == "TMUX7219DGK" and p.get("6") == f"WD_SEL{k}"]
        need(len(switches) == 1 and switches[0].get("5") == f"WD_EN{k}", f"W{k}: WD_EN{k} must enable its output switch")
    return bad


OHMS = lambda t: float(t.split()[0].rstrip("kM")) * (1e6 if t.split()[0].endswith("M") else 1e3 if t.split()[0].endswith("k") else 1)
FEED = 5.5                                                  # V, the most a 5 V probe or a slipped clip might put on a test pin
# Supplies that the guard judges: (lowest voltage that could count as good, V). See the comparator limits in problems()
JUDGED = {"VL": 1.8, "VPD": 7.6, "VP": 15.0, "VCLAMP": 4.3}


def bring_up_problems(n):
    """Lights and test headers only listen: every test pin has one resistor, its own ground, and no way to drive what it shows."""
    parts, bad = n.parts, []
    need = lambda ok, text: None if ok else bad.append(text)
    buffers = {}                                            # output -> input of each octal buffer that is always on
    for v, pins in parts.values():
        if v == "74LVC244PW" and pins["1"] == pins["19"] in ("GND", "GND_H"):
            need(pins["10"] == pins["1"], "a listening buffer is enabled from the other side")
            for i, o in ((2, 18), (4, 16), (6, 14), (8, 12), (17, 3), (15, 5), (13, 7), (11, 9)):
                buffers[pins[str(o)]] = pins[str(i)]
    permissions = {"RST_N", "HOST_OK", "OUT_EN_H"} | {x for _, x in d.GUARD_TAPS}
    for title, rows in d.TEST_HEADERS.items():
        found = [p for v, p in parts.values() if v == f"{title} test"]
        need(len(found) == 1, f"{title}: no such test header")
        ground = "GND" if title in ("STATE", "RAILS") else "GND_H"
        for k, (label, source, value) in enumerate(rows):
            tap, low = found[0][str(2 * k + 1)], found[0][str(2 * k + 2)]
            need(low == ground, f"{title} {label}: no ground beside it")
            users = [(r, v) for r, v, _ in n.on.get(tap, []) if r[0] != "J"]
            need(len(users) == 1 and users[0][0][0] == "R" and users[0][1] == value and set(parts[users[0][0]][1].values()) == {tap, source}, f"{title} {label}: not behind its own {value} resistor to {source}")
            need(source not in permissions, f"{title} {label}: a test pin reaches the permission {source} without a buffer")
    for name in [x for _, x in d.LINK + d.GUARD_TAPS] + d.UIO:
        want = f"{name}_P" if name in permissions else name
        need(buffers.get(f"{name}_B") == want, f"{name}_B is not buffered from {want}")
        if name in permissions:                             # the buffer's pin is 1 kilohm away, so a solder bridge there cannot move the permission
            need(any(v == "1k" and set(parts[r][1].values()) == {name, want} for r, v, _ in n.on.get(want, [])) and len(n.on.get(want, [])) == 2, f"{name}: no resistor between it and its buffer")
        need({r for r, _, _ in n.on[f"{name}_B"]} & {r for r, v, p in n.on[f"{name}_B"] if v == "74LVC244PW" and p not in ("18", "16", "14", "12", "3", "5", "7", "9")} == set(), f"{name}_B feeds another buffer")
    # The light controller touches the lines it watches, its lights and its own programming pins, nothing else
    chips = [p for v, p in parts.values() if v == "STM32C031C6T6"]
    need(len(chips) == 1, "expected one light controller")
    for pin, net in chips[0].items():
        need(net == d.LIGHT_MCU.get(int(pin), net) and (int(pin) in d.LIGHT_MCU or net.startswith("unconnected")), f"light controller pin {pin}: {net}")
    for name in d.UI:
        need(any(v == "1k" and set(parts[r][1].values()) == {name, f"{name}_T"} for r, v, _ in n.on[f"{name}_T"]), f"{name}: the light controller is not behind 1 kilohm")
    for x in d.LIGHT_MCU.values():
        need(x not in permissions | set(d.UIO + d.UO + d.UI), f"the light controller touches {x} directly")
    for k, column in enumerate(d.LIGHT_GRID):
        for name in column:
            need(any(v == f"{name} light" and parts[r][1]["1"] == f"LRK{k}" for r, v, _ in n.on[f"LRK{k}"]), f"no light for {name}")
    # A voltage on a test pin of a dead supply: it meets the dividers of the guard's comparators and nothing stiffer, the worst case
    for label, net, value in d.TEST_HEADERS["RAILS"]:
        if net in JUDGED:
            siemens = sum(1 / (OHMS(top) + OHMS(low)) for rail, _, top, low in d.TAPS if rail == net)
            volts = FEED / (1 + OHMS(value) * siemens)
            need(volts < 0.8 * JUDGED[net], f"{FEED} V on the {label} test pin lifts {net} to {volts:.2f} V, too close to {JUDGED[net]} V")
    return bad


def problems(parts):
    n, bad = Net(parts), list(d.check())
    need = lambda ok, text: None if ok else bad.append(text)

    # 1. The barrier. Spread from each ground through every part except the isolators and the isolated converter
    bridge = {r for r, (v, _) in parts.items() if v.startswith(("ISO776", "NXE2"))}
    need(len(bridge) == 8, f"expected 7 isolators and one converter across the barrier, found {len(bridge)}")
    nets = {"GND_H"}
    todo = ["GND_H"]
    while todo:
        for ref, _, _ in n.on.get(todo.pop(), []):
            if ref not in bridge:
                new = {x for x in parts[ref][1].values() if not x.startswith("unconnected")} - nets
                nets |= new
                todo += new
    need("GND" not in nets and "+3V3" not in nets, "the computer and target sides are joined by something other than an isolator")
    for ref in bridge:
        v, pins = parts[ref]
        host = {p for p, x in pins.items() if x in nets}
        want = {str(k) for k in range(1, 9)} if v.startswith("ISO") else {"1", "3"}
        need({p for p in host if not pins[p].startswith("unconnected")} <= want and all(pins[p] in nets or pins[p].startswith("unconnected") for p in want), f"{ref} is turned around on the barrier")

    # 2. Every contact: header and ports, one ESD part, one resistor to the protector, and nothing else
    for x in d.FAST + d.WIDE:
        net = f"P_{x}"
        users = [(r, v) for r, v, _ in n.on[net] if r[0] != "J"]
        res = [r for r, v in users if r[0] == "R"]
        need(len(res) == 1 and sum(v.startswith("ESD2CAN24") for _, v in users) == 1 and len(users) == 2, f"{x}: something bypasses the contact's protection")
        want = "22" if x in d.WIDE else "51"
        need(res and parts[res[0]][0] == want, f"{x}: contact resistor is not {want} ohm")
        inner = next((y for y in parts[res[0]][1].values() if y != net), "") if res else ""
        need([(v, p in ("1", "12", "9", "4")) for r, v, p in n.on.get(inner, []) if r not in res] == [("TMUX7462FRRP", True)], f"{x}: the protector does not sit directly behind the contact resistor")
    for ref, (v, pins) in parts.items():
        if v == "TMUX7462FRRP":
            for s, k in (("1", "16"), ("12", "13"), ("9", "8"), ("4", "5")):
                a, b = pins[s], pins[k]
                need(a[2:] == b[2:], f"{ref}: crossed protector channels {a} and {b}")
            wide = pins["1"].startswith("WS")
            need((pins["14"], pins["15"]) == (("VP", "VN") if wide else ("VFP", "GND")) and pins["6"] == "+3V3", f"{ref}: wrong fault limits")
    for x in d.FAST:
        need(any(v == "BAT54S" and parts[r][1] == {"1": "GND", "2": "VCLAMP", "3": f"B_{x}"} for r, v, _ in n.on[f"B_{x}"]), f"{x}: no clamp at the shifter")
        # Only the protector, its two strong clamps and the 110 ohm resistor may touch the node between them
        inside = [(v, parts[r][1]) for r, v, _ in n.on[f"N_{x}"] if v != "TMUX7462FRRP"]
        clamps = sorted((p["1"], p["2"]) for v, p in inside if v == "NSR0530P2")
        need(clamps == sorted([("VCLAMP", f"N_{x}"), (f"N_{x}", "GND")]), f"{x}: no clamp at the protector")
        rest_ = [(v, set(p.values())) for v, p in inside if v != "NSR0530P2"]
        need(rest_ == [("110", {f"N_{x}", f"B_{x}"})], f"{x}: the current limit is bypassed")
        # The simulation compares each node with the limits of these chips, so the lists must be complete
        for node in "NB":
            chips = {v for r, v, _ in n.on[f"{node}_{x}"] if r[0] == "U"}
            need(chips <= set(next_pins.LIMITS[node]), f"{x}: {sorted(chips - set(next_pins.LIMITS[node]))} at {node} has no voltage limit in next_pins.py")

    # Each contact and each target supply reaches one connector only, so two targets can never meet on the board
    for net in [f"P_{x}" for x in d.FAST + d.WIDE] + ["VCC_IO", "5V_SW", "VCC_HV"]:
        plugs = n.refs(net) & {r for r in parts if r[0] == "J"}
        need(len(plugs) == 1, f"{net} is on {len(plugs)} connectors: {sorted(plugs)}")

    # 3. Requests reach a driver only through a gate that OUT_EN opens, and each has a pull-down
    bad += driver_problems(n) + bring_up_problems(n)

    # 4. Setting latches: only the guard copies and enables them, and nothing they drive floats on
    safe_inside = ("TMUX1511PW",)                                   # 6 Mohm pull-downs inside, SCDS390
    for ref, (v, pins) in parts.items():
        if v != "74HC595PW":
            continue
        need((pins["12"], pins["13"]) in (("PWR_RCLK", "PWR_EN_N"), ("RCLK_SIG_G", "OUT_EN_N")), f"{ref}: its clock or enable does not come from the guard")
        for p in (15, 1, 2, 3, 4, 5, 6, 7):
            net = pins[str(p)]
            if not net.startswith("unconnected"):
                users = [v2 for r2, v2, _ in n.on[net] if r2 != ref and r2[0] in "UQ"]
                sel_only = net.startswith("WT_SEL")                 # harmless alone: its enable has a pull-down
                need(n.pull(net, "GND") or sel_only or (users and all(u in safe_inside for u in users)), f"{net} floats while its latch is off")

    # 5. The guard is the only driver of every permission, each rests off, and its switches are the ones in the supply path
    guard = next(r for r, (v, _) in parts.items() if v == "ICE40UP5K-SG48")
    for pin, net in {**d.GUARD, **d.GUARD_FIXED}.items():
        need(parts[guard][1][str(pin)] == net, f"guard pin {pin}: {parts[guard][1][str(pin)]}, expected {net}")
    OUTPUT = {"SN74LVC07APW": "2 4 6 8 10 12", "SN74LVC1G38DBV": "4", "TLV6700DDC": "1 6", "TPS3823-33DBV": "1", "74HC595PW": "15 1 2 3 4 5 6 7 9", "STM32G0B1RET6": None,
              "ICE40HX4K-TQ144": None, "74LVC244PW": "18 16 14 12 3 5 7 9", "ISO7762FDBQ": "15 14 13 12 6 7", "TPS22950CDDC": "6", "TPS2553-1DBV": "4", "TPS26600PWP": "14", "TMUX7462FRRP": "10", "STM32C031C6T6": None}

    def drivers_of(net):
        """Chips that could drive the net, apart from the guard. A controller or the routing logic counts wherever it touches it."""
        return {(r, v) for r, v, p in n.on.get(net, []) if v in OUTPUT and r != guard and (OUTPUT[v] is None or p in OUTPUT[v].split())}
    rest = {"OUT_EN": "GND", "VCCIO_EN": "GND", "V5SW_EN": "GND", "HV_EN": "GND", "OUT_EN_N": "+3V3", "PWR_EN_N": "+3V3", "PWR_RCLK": "GND", "RCLK_SIG_G": "GND", "LOCK": "GND"}
    listens = {"OUT_EN": {"STM32G0B1RET6", "ICE40HX4K-TQ144"}, "LOCK": {"ICE40HX4K-TQ144"}}       # inputs there, by their firmware and gateware
    for net, rail in rest.items():
        need(net in d.GUARD.values() and n.pull(net, rail), f"{net} does not rest at {rail}")
        need({v for _, v in drivers_of(net)} <= listens.get(net, set()), f"{net} has another driver: {sorted(v for _, v in drivers_of(net))}")
    switch = {"TPS22950CDDC": {"2": "VL", "1": "VCCIO_EN", "5": "VCC_IO", "6": "SUP_FLT_N"}, "TPS2553-1DBV": {"1": "5V_IO", "3": "V5SW_EN", "6": "5V_SW", "4": "SUP_FLT_N"},
              "TPS26600PWP": {"1": "HV_RAW", "2": "HV_RAW", "7": "HV_SHDN_N", "14": "HV_FLT_N", "15": "VCC_HV", "16": "VCC_HV"}}
    for value, want in switch.items():
        fits = [r for r, (v, pins) in parts.items() if v == value and all(pins[p] == x for p, x in want.items())]
        need(len(fits) == 1, f"{value}: the target supply switch is not wired to the guard's enable")
    need(n.pull("HV_SHDN_N", "HV_EN") and len(n.on["HV_SHDN_N"]) == 2, "VCC_HV: the switch's shutdown pin has another source")
    boosts = [pins for v, pins in parts.values() if v == "TPS61170DRV" and pins["4"] == "HV_SW"]
    need(len(boosts) == 1 and boosts[0]["5"] == "HV_EN", "VCC_HV: the converter is not wired to the guard's enable")
    for net, ends in {"VCC_IO": ("TPS22950CDDC",), "5V_SW": ("TPS2553-1DBV",), "VCC_HV": ("TPS26600PWP",)}.items():
        feeds = {v for r, v, p in n.on[net] if r[0] == "U" and v not in ("TMUX1108PW",)}
        need(feeds == set(ends), f"{net} is fed by {sorted(feeds)}")
    # The guard's own view: each comparator watches the right rail through the right divider
    watch = {"VCCIO_LIVE": ("1", "3", "VCCIO_T"), "V5SW_LIVE_N": ("6", "4", "V5SW_T"), "PD_OK": ("1", "3", "PD_T"), "HV_LIVE_N": ("6", "4", "HV_DIV5"), "VL_SOURCE_OK": ("1", "3", "VLS_T"),
             "VL_LOW_OK": ("6", "4", "VLL_T")}
    for net, (o, i, tap) in watch.items():
        got = [parts[r][1][i] for r, v, p in n.on[net] if v == "TLV6700DDC" and p == o]
        need(got == [tap] and len(drivers_of(net)) == 1 and n.pull(net, "+3V3"), f"{net} does not watch {tap}")
    rails = sorted(parts[r][1]["3" if p == "1" else "4"] for r, v, p in n.on["RAILS_OK"] if v == "TLV6700DDC")
    need(rails == ["VCL_HI", "VCL_LO", "VFP_T", "VP_T"], f"RAILS_OK watches {rails}")
    need([p for _, v, p in n.on["FF_N"] if v == "TMUX7462FRRP"] == ["10"] * 7, "a protector's fault flag does not reach the guard")
    ohms = lambda t: float(t.split()[0].rstrip("kM")) * (1e6 if t.endswith("M") else 1e3 if t.split()[0].endswith("k") else 1)
    for net, tap, top, low in d.TAPS:
        have = sorted((next(x for x in parts[r][1].values() if x != tap), v) for r, v, _ in n.on[tap] if r[0] == "R")
        need(have == sorted([(net, top), ("GND", low)]), f"{tap}: divider is {have}")
    # Comparator limits over temperature, TLV6700 datasheet section 7.5: 387 to 400 mV falling, 396 to 404 mV rising. Resistors 1% or 0.1%
    for tap, low_side, high_side in (("PD_T", 7.6, 9.0 * 0.95), ("VLS_T", 1.8, 2.5 * 0.97), ("VLL_T", 3.3 * 1.03, 3.63), ("VP_T", 15.0, 26.0 * 0.9), ("VFP_T", 5.46, 6.1), ("VCL_HI", 5.46, 6.1), ("VCL_LO", 4.3, 5.1)):
        _, _, top, low = next(t for t in d.TAPS if t[1] == tap)
        e = 0.001 if "0.1%" in top and "0.1%" in low else 0.01
        k = [1 + ohms(top) * a / (ohms(low) * b) for a, b in ((1 - e, 1 + e), (1 + e, 1 - e))]
        need(low_side <= 0.387 * k[0] and 0.404 * k[1] <= high_side, f"{tap} switches between {0.387 * k[0]:.2f} and {0.404 * k[1]:.2f} V, outside {low_side:.2f} to {high_side:.2f} V")

    def lowers(net):
        """What holds a wired permission low: the inputs of its open-drain gates."""
        gate = {"2": "1", "4": "3", "6": "5", "8": "9", "10": "11", "12": "13"}
        got = {parts[r][1][gate[p]] for r, v, p in n.on[net] if v == "SN74LVC07APW" and p in gate}
        return got | {"not " + parts[r][1]["1"] for r, v, p in n.on[net] if v == "SN74LVC1G38DBV" and p == "4"}
    for net, want in (("HOST_OK", {"RST_N", "HOST_ALIVE", "not OE_UI_N"}), ("PWR_OK", {"X_HOST_OK", "IO_ALIVE", "MCU_OK"})):
        need(lowers(net) == want, f"{net} is held low by {sorted(lowers(net))}, expected {sorted(want)}")
    window = [p for v, p in parts.values() if v == "TLV6700DDC" and p["1"] == p["6"] == "WINDOW_OK"]
    need(len(window) == 1 and (window[0]["3"], window[0]["4"]) == ("UV_IN", "OV_IN"), "WINDOW_OK does not watch the reference")
    need({v for _, v in drivers_of("GO")} == {"ICE40HX4K-TQ144"} and n.pull("GO", "GND"), "GO does not rest low")
    ids = [p for v, p in parts.values() if v == "74HC165PW"]
    need(len(ids) == 2 and all(p["1"] == "ID_LOAD_N" and p["2"] == "ID_CK" for p in ids), "the adapter contacts are not read by the guard")
    flash = [r for r, v, _ in n.on["GF_SCK"] if v == "W25Q32JVSS"]
    need(len(flash) == 1 and not {v for net in ("GF_SCK", "GF_DI", "GF_DO", "GF_CS_N", "GUARD_CRESET") for _, v, _ in n.on[net]} & {"STM32G0B1RET6", "RP2350B"}, "a controller can rewrite the guard")
    need(n.pull("GUARD_CRESET", "+3V3") and any(v.startswith("1uF") and set(p.values()) == {"GUARD_CRESET", "GND"} for v, p in parts.values()), "the guard is not held in reset at power-up")
    oe = [p for v, p in parts.values() if v == "74LVC244PW" and p["1"] == "OE_UI_N"]
    need(len(oe) == 1, "target inputs are not gated during loading")

    # 6. Headers carry exactly what design.py says
    for label, header, prefix in (("FAST PINS 1.2-5 V", d.FAST_HEADER, "F"), ("WIDE PINS -12 to +24 V", d.WIDE_HEADER, "W")):
        pins = next(p for v, p in parts.values() if v == label)
        for i, x in enumerate(header):
            want = f"P_{x}" if x in d.FAST + d.WIDE else prefix + x if x.startswith("ID") else x
            got = pins[str(i + 1)]
            need(got == want or x == "KEY" and got.startswith("unconnected"), f"{label} contact {i + 1}: {got}, expected {want}")
    fpga = next(p for v, p in parts.values() if v == "ICE40HX4K-TQ144")
    for pin, net in {**d.FPGA, **d.FPGA_FIXED}.items():
        need(fpga[str(pin)] == net, f"routing logic pin {pin}: {fpga[str(pin)]}, expected {net}")

    # 7. Capacitor ratings on the higher rails
    for ref, (v, pins) in parts.items():
        if ref[0] == "C" and "50V" not in v:
            volts = max((RAIL.get(x, 0) for x in pins.values()), default=0)
            need(volts <= CAP_LIMIT.get(v, 50) * (0.8 if volts > 6 else 1), f"{ref} {v} is under-rated for {volts} V")
    return bad


# --- power budget, mA. (largest datasheet value or an estimate marked ~)
HOST_3V3 = {"controller ~": 60, "emulator board, allowance ~": 120, "detectors, 4 x TLV3502": 40, "isolators, computer side": 7 * 6, "buffers and supervisor ~": 5,
            "lights, one column of eight at a time, and their controller": 58 + 5, "lights without firmware": 24}
IO_3V3 = {"routing logic ~": 40, "guard and its memory ~": 15, "I/O controller ~": 25, "isolators, target side": 7 * 6, "buffers, latches, comparators ~": 12, "lights": 6}
VP_LOAD = {"six fast protectors": 6 * 0.5, "wide protector": 0.5, "nine two-way switches ~": 9 * 0.1, "fault limit and clamp supply": 4.2}
VN_LOAD = {"wide protector": 0.4, "nine two-way switches ~": 9 * 0.1}
EFF = {"iso": 0.74, "vp": 0.75, "vn": 0.7, "vl": 0.88, "hv": 0.8, "buck": 0.9}
RS232 = 4 * 12.5 / 3.3                                      # four drivers into 3 kilohms, mA from VWH, or from VN when low


def budget():
    """(text lines, problems)."""
    out, bad = [], []
    fixed = sum(IO_3V3.values())                            # a linear regulator: the same current from 5V_IO
    vp, vn = sum(VP_LOAD.values()), sum(VN_LOAD.values())
    rails = (26 * vp / EFF["vp"] + 14.4 * vn / EFF["vn"]) / 5
    rs232 = max(26 * RS232 / EFF["vp"], 14.4 * RS232 / EFF["vn"]) / 5
    out += ["| Load on 5V_IO | USB alone | With the power input |", "|---|---:|---:|"]
    usb = {"Logic and barrier": fixed, "Pin supplies, idle": rails, "RS-232, four drivers": rs232}
    left = 400 * 0.9 - sum(usb.values())
    for k, v in usb.items():
        out.append(f"| {k} | {v:.0f} mA | {v:.0f} mA |")
    target = {"VCC_IO 5 V at 500 mA": 5 * 500 / EFF["vl"] / 5, "5V_SW at 500 mA": 500, "VCC_HV 24 V at 100 mA": 24 * 100 / EFF["hv"] / 5}
    for k, v in target.items():
        out.append(f"| {k} | off or reduced | {v:.0f} mA |")
    full = sum(usb.values()) + sum(target.values())
    watts = full / 1000 * 5.1 / EFF["buck"]
    host = sum(HOST_3V3.values()) + sum(usb.values()) * 5 / EFF["iso"] / 5
    out += [f"| **Total** | **{sum(usb.values()):.0f} mA** | **{full:.0f} mA** |", "",
            f"USB alone: {host:.0f} mA from the computer with RS-232 running, {host - rs232 / EFF['iso']:.0f} mA without. "
            f"The isolated supply has {left:.0f} mA left for a target with RS-232 running and {left + rs232:.0f} mA without.",
            f"Power input: {watts:.1f} W of the 18 W that a 9 V, 2 A charger gives."]
    if left < 0:
        bad.append("the isolated supply cannot carry the board on USB alone")
    if full > 2800:
        bad.append("the 3 A converter is overloaded")
    if watts > 18 * 0.9:
        bad.append("the power input exceeds the smallest accepted charger")
    return out, bad, host


def main():
    bad = problems(export())
    lines, more, _ = budget()
    print("\n".join(lines))
    bad += more
    print("\n" + ("\n".join(bad) if bad else "netlist checks pass"))
    return bool(bad)


if __name__ == "__main__":
    raise SystemExit(main())
