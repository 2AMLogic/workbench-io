#!/usr/bin/env python3
"""Check the next board's netlist against its safety rules, and its power budget. Needs kicad-cli.

  check.py           print the results, exit 1 on a problem

The checks read the exported netlist, not the generator, so a wrong connection in the drawing is caught.
This checks connections and arithmetic. It does not prove that the circuit works.
"""
import re, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import design as d  # noqa: E402

CAP_LIMIT = {"100nF": 16, "1uF": 25, "4.7uF": 16, "10uF": 25, "22uF": 25, "220nF": 16}      # V. Others are 50 V parts
RAIL = {"VP": 26.8, "VWH": 24.6, "HV_RAW": 25.2, "VCC_HV": 25.2, "VN": 15, "PD_VBUS": 16, "VPD": 16, "5V_IO": 5.5, "5V_ISO": 5.9, "VL": 5.4, "VCC_IO": 5.4, "VFP": 5.5}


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
        want = "22" if x in d.WIDE else "100"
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
        need(any(v == "BAT54S" and parts[r][1] == {"1": "GND", "2": "VFP", "3": f"N_{x}"} for r, v, _ in n.on[f"N_{x}"]), f"{x}: no clamp behind the protector")

    # 3. Requests reach a driver only through a gate that OUT_EN opens, and each has a pull-down
    gates = {}
    for ref, (v, pins) in parts.items():
        if v == "74LVC244PW" and pins["1"] == "OUT_EN_N" == pins["19"]:
            for i, o in ((2, 18), (4, 16), (6, 14), (8, 12), (17, 3), (15, 5), (13, 7), (11, 9)):
                gates[pins[str(o)]] = pins[str(i)]
    drivers = {f"DIR_{x}": f"Q_{x}" for x in d.UIO + d.UO} | {f"{a}{k}": f"{b}{k}" for k in range(4) for a, b in (("WD_EN", "WD_EN_Q"), ("WL_ON", "WL_ON_Q"))}
    for net, q in drivers.items():
        need(gates.get(net) == q, f"{net} is not gated from {q}")
        need(n.pull(net, "GND"), f"{net} has no pull-down")
        need(all(v in ("74LVC244PW", "SN74LXC1T45DCK", "TMUX7219DGK") or r[0] == "R" for r, v, _ in n.on[net]), f"{net} has another driver")
    for x in d.UIO + d.UO:
        sh = [parts[r][1] for r, v, p in n.on[f"DIR_{x}"] if v == "SN74LXC1T45DCK"]
        need(len(sh) == 1 and sh[0]["4"] == f"B_{x}" and sh[0]["6"] == "VL" and sh[0]["1"] == "+3V3", f"{x}: shifter wiring")
    ui = next(p for v, p in parts.values() if v == "SN74LXC8T245PW")
    need(ui["2"] == "GND", "the input pins' shifter could drive the contacts")

    # 4. Setting latches float until allowed, and nothing they drive floats on
    safe_inside = ("TMUX1511PW",)                                   # 6 Mohm pull-downs inside, SCDS390
    for ref, (v, pins) in parts.items():
        if v != "74HC595PW":
            continue
        power = pins["12"] == "RCLK_PWR"
        need(pins["13"] == ("PWR_EN_N" if power else "OUT_EN_N"), f"{ref}: wrong enable")
        for p in (15, 1, 2, 3, 4, 5, 6, 7):
            net = pins[str(p)]
            if not net.startswith("unconnected"):
                users = [v2 for r2, v2, _ in n.on[net] if r2 != ref and r2[0] in "UQ"]
                sel_only = net.startswith("WT_SEL")                 # harmless alone: its enable has a pull-down
                need(n.pull(net, "GND") or sel_only or (users and all(u in safe_inside for u in users)), f"{net} floats while its latch is off")
    for en, pin_value in (("PWR_EN_N", "PWR_OK_B"), ("OUT_EN_N", "OUT_OK_B")):
        latch = [parts[r][1] for r, v, p in n.on[en] if v == "SN74LVC1G74DCU"]
        need(len(latch) == 1 and latch[0]["6"] == pin_value and latch[0]["7"] == "+3V3" and latch[0]["2"] == "+3V3", f"{en}: latch wiring")
        need(n.pull(en, "+3V3"), f"{en} has no pull-up")

    # 5. What holds each permission low
    def lowers(net):
        got = set()
        for r, v, p in n.on[net]:
            pins = parts[r][1]
            if v == "SN74LVC07APW" and p in ("2", "4", "6", "8", "10", "12"):
                got.add(pins[{"2": "1", "4": "3", "6": "5", "8": "9", "10": "11", "12": "13"}[p]])
            if v == "SN74LVC1G38DBV" and p == "4":
                got.add("not " + pins["1"])
            if v == "TLV6700DDC" and p in "16":
                got.add("window " + p)
        return got
    for net, want in (("HOST_OK", {"RST_N", "HOST_ALIVE", "not OE_UI_N"}), ("PWR_OK", {"X_HOST_OK", "IO_ALIVE", "MCU_OK"}),
                      ("OUT_OK", {"PWR_OK", "X_ARM", "FPGA_CDONE", "not TRIP", "window 1", "window 6"})):
        need(lowers(net) == want, f"{net} is held low by {sorted(lowers(net))}, expected {sorted(want)}")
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
HOST_3V3 = {"controller ~": 60, "emulator board, allowance ~": 120, "detectors, 4 x TLV3502": 40, "isolators, computer side": 7 * 6, "buffers and supervisor ~": 5}
IO_3V3 = {"routing logic ~": 40, "I/O controller ~": 25, "isolators, target side": 7 * 6, "buffers, latches, comparators ~": 12, "lights": 6}
VP_LOAD = {"six fast protectors": 6 * 0.5, "wide protector": 0.5, "nine two-way switches ~": 9 * 0.1, "clamp rail": 2.1}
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
