#!/usr/bin/env python3
"""Check the next board's fast and wide pins (docs/next-board.md). Needs ngspice.

  next_pins.py           print the results
  next_pins.py --check   exit 1 if a limit is missed

A design study with simple models: switches are resistors that open after the datasheet's longest response time, drivers
are resistors, diodes are fitted to datasheet maximum voltages. It is not a test of real parts. Sources, by TI document:
SN74LXC1T45 SCES934A, TMUX7462F SCDS394B, TMUX7219 SCDS407F, ISO7763 SLLSER1H, TLV3502 SBOS321, iCE40 FPGA-DS-02029-4.3.
"""
import itertools, re, subprocess, sys, tempfile
from pathlib import Path

# Fast pin: driver - 22 ohm - node with two clamp diodes - protector - 100 ohm - contact
R_IN, R_OUT = 22, 100
PROT = (4, 13.5)                 # ohm, TMUX7462F on-resistance: assumed minimum, maximum at 85 C
PROT_TIME = 380e-9               # s, longest fault response at 85 C (p8)
V_CLAMP = 5.3                    # V, the clamp rail and the protector's upper fault supply
LXC_ABS = (-0.5, 6.5)            # V, SN74LXC1T45 absolute limits
NODE_C = 45e-12                  # F: protector 20, clamp diodes 12, shifter 6, pull-up and survey switches 7 (estimate)
DRIVER = {5.0: 17, 3.3: 23, 2.5: 25, 1.8: 56}   # ohm, from the VOL and VOH limits
# Wide pin: switch - 330 ohm - node with 3.3 nF and two clamp diodes - protector - 22 ohm - contact
W_DRIVE, W_OUT, W_CAP = 330, 22, 3.3e-9
VP, VN = 26.0, -14.4             # V, supplies of the wide pins
W_HIGH = 12.5                    # V, RS-232 high level from the adjustable supply
SENSE = 12                       # ohm, current limit of the strong pull-down

MODELS = """
.model dfast D(IS=3.3e-8 N=1.2 RS=3.4 CJO=10p)
.model dwide D(IS=1e-6 N=1.05 RS=0.2 CJO=60p)
.model dser D(IS=1e-6 N=1.05 RS=0.5 CJO=30p)
.model sw SW(RON={on} ROFF=1e9 VT=0.5 VH=0.1)
.model q NPN(IS=7e-15 BF=150 RB=10)
.model m NMOS(LEVEL=1 VTO=1.3 KP=0.12 LAMBDA=0.01 RD=1 RS=0.5)
"""


def run(body, measures, stop, step="1n", on=8.3):
    deck = f"next pins\n{MODELS.format(on=on)}\n{body}\n.control\nset noaskquit\ntran {step} {stop} 0 {step}\n"
    deck += "\n".join(f"meas tran {k} {v}" for k, v in measures.items()) + "\nquit\n.endc\n.end\n"
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "a.cir"
        p.write_text(deck)
        out = subprocess.run(["ngspice", "-b", str(p)], capture_output=True, text=True, timeout=120)
    got = dict(re.findall(r"^(\w+)\s*=\s*([-+.\deE]+)", out.stdout, re.M))
    missing = set(measures) - set(got)
    if missing:
        raise SystemExit(f"ngspice gave no {sorted(missing)}\n{out.stdout[-1500:]}{out.stderr[-500:]}")
    return {k: float(got[k]) for k in measures}


def fast_edge(v, load):
    """Worst rising and falling delay from the shifter's output step to 70% and 30% of the supply at the contact."""
    r = run(f"""
V1 a 0 PULSE(0 {v} 10n 1n 1n 200n 400n)
R1 a b {DRIVER[v]}
R2 b n {R_IN}
Cn n 0 {NODE_C}
R3 n s {PROT[1]}
R4 s p {R_OUT}
Cp p 0 {load + 4.2e-12}
""", {"t_up": f"when v(p)={0.7 * v} rise=1", "t_down": f"when v(p)={0.3 * v} fall=1"}, "400n", "0.2n")
    return max(r["t_up"] - 10.5e-9, r["t_down"] - 211.5e-9)


def fast_fault(volts, source=1, protector=PROT[0]):
    """A stiff supply touches the contact while the shifter only listens. The protector opens late."""
    r = run(f"""
Vf f 0 PWL(0 0 1u 0 1.01u {volts})
Rs f p {source}
R4 p s {R_OUT}
S1 s n ctl 0 sw
Vc ctl 0 PWL(0 1 {1e-6 + PROT_TIME} 1 {1.001e-6 + PROT_TIME} 0)
Cn n 0 {NODE_C}
Vk k 0 {V_CLAMP}
D1 n k dfast
D2 0 n dfast
Vm n b 0
R2 b i {R_IN}
Ci i 0 6p
D3 0 i dfast
""", {"hi": "max v(i) from=1u to=3u", "lo": "min v(i) from=1u to=3u", "ipk": "max i(vf) from=1u to=3u", "ineg": "min i(vf) from=1u to=3u",
      "after": "find i(vf) at=2.9u"}, "3u", "1n", on=protector)
    r["peak"] = max(abs(r["ipk"]), abs(r["ineg"]))
    return r


def wide_drive(high, low, rload, cload, protector):
    r = run(f"""
V1 a 0 PULSE({low} {high} 5u 50n 50n 60u 120u)
R0 a b 4
R1 b n {W_DRIVE}
Cn n 0 {W_CAP}
R2 n s {protector}
R3 s p {W_OUT}
Cp p 0 {cload}
Rl p 0 {rload}
""", {"top": "find v(p) at=60u", "bot": "find v(p) at=119u", "t1": "when v(p)=-3 rise=1", "t2": "when v(p)=3 rise=1"}, "120u", "20n")
    r["slew"] = 6 / (r["t2"] - r["t1"]) / 1e6        # V/us between the two RS-232 thresholds
    return r


def wide_low(bus, pull, short=False, vbe_scale=1.0):
    """The strong pull-down against a bus pull-up, or straight against the supply."""
    r = run(f"""
Vb f 0 {bus}
Rp f p {0.5 if short else pull}
R3 p s {W_OUT}
R2 s n {PROT[1]}
Cn n 0 {W_CAP} IC={bus}
D1 n d dser
M1 d g e 0 m
Rg h g 1k
Vh h 0 PWL(0 0 1u 0 1.01u 3.15)
Q1 g e 0 q {vbe_scale}
Re e 0 {SENSE}
""", {"vol": "find v(p) at=30u", "i": "find i(vb) at=30u", "drain": "find v(d) at=30u", "fall": "when v(p)=" + str(0.3 * bus) + " fall=1"} if not short else
            {"vol": "find v(p) at=30u", "i": "find i(vb) at=30u", "drain": "find v(d) at=30u", "pk": "min i(vb) from=1u to=30u"}, "31u", "10n")
    r["i"] = -r["i"]
    return r


# --- timing, arithmetic only. ns, longest at 85 C. Level shifter: 3.3 V side to the pin supply (SCES934A p13)
SHIFT = {5.0: (12, 12), 3.3: (13, 13), 2.5: (14, 13), 1.8: (18, 16)}
COMPARATOR, ISOLATOR, ROUTER, RETURN = 10, 18.5, 21, 5       # TLV3502, ISO7763, slowest path of the placed gateware, host buffer
TARGET, CAPTURE = 20, 10                                     # assumed: target clock to data, emulator pad and sampling


def spi_read(v, load=35e-12):
    """Clock edge leaving the emulator until the reply can be sampled."""
    edge = fast_edge(v, load) * 1e9
    out = COMPARATOR + ISOLATOR + ROUTER + SHIFT[v][0] + edge
    back = edge + SHIFT[v][1] + ROUTER + ISOLATOR + RETURN
    return edge, out + TARGET + back + CAPTURE


def divider(vn, scale=(1, 1, 1)):
    """Wide reader: 330k from the node, 43k to ground, 43k to 3.3 V."""
    g = (1 / (330e3 * scale[0]), 1 / (43e3 * scale[1]), 1 / (43e3 * scale[2]))
    return (vn * g[0] + 3.3 * g[2]) / sum(g)


def main():
    bad = []

    def need(ok, text):
        if not ok:
            bad.append(text)

    print("Fast pin, 35 pF at the contact. SPI read: full round trip, longest datasheet delays")
    print("| Supply | Contact edge | Contact edge, 100 pF | SPI read delay | Highest read clock | Short to ground |")
    print("|---|---:|---:|---:|---:|---:|")
    for v in (5.0, 3.3, 2.5, 1.8):
        edge, total = spi_read(v)
        slow = fast_edge(v, 100e-12) * 1e9
        short = v / (DRIVER[v] * 0.5 + R_IN + PROT[0] + R_OUT) * 1e3      # a strong driver has half the resistance
        print(f"| {v:.1f} V | {edge:.0f} ns | {slow:.0f} ns | {total:.0f} ns | {500 / total:.1f} MHz | {short:.0f} mA |")
        need(slow < 40, f"edge at {v} V is slower than half a 12.5 MHz clock")
        need(short < 50, f"short current at {v} V is over the shifter's 50 mA limit")
    print("\nFast pin, a stiff supply touches the contact")
    print("| Fault | Highest at the shifter | Lowest | Peak current | After the protector opens |")
    print("|---|---:|---:|---:|---:|")
    for volts in (24, 12, -12, -24):
        r = fast_fault(volts)
        print(f"| {volts:+d} V | {r['hi']:.2f} V | {r['lo']:.2f} V | {r['peak'] * 1e3:.0f} mA | {abs(r['after']) * 1e6:.0f} µA |")
        need(r["hi"] <= LXC_ABS[1], f"{volts} V fault lifts the shifter to {r['hi']:.2f} V")
        need(r["peak"] < 0.6, f"{volts} V fault exceeds the clamp diode's surge current")
        need(abs(r["after"]) < 1e-5, "the protector does not block")
        # Below -0.5 V the input diode conducts. The limit then is its 50 mA
        need((-r["lo"] - 0.5) / R_IN < 0.05 if r["lo"] < -0.5 else True, f"{volts} V fault drives too much current into the shifter")

    print("\nWide pin as an RS-232 driver. Limits: ±5 V to ±15 V, at most 30 V/µs")
    print("| Load | High | Low | Slope |")
    print("|---|---:|---:|---:|")
    for rload, cload, prot in itertools.product((3e3, 7e3), (50e-12, 2.5e-9), (PROT[1],)):
        r = wide_drive(W_HIGH, -12.0, rload, cload, prot)
        print(f"| {rload / 1e3:.0f} kΩ, {cload * 1e9:.2f} nF | {r['top']:+.1f} V | {r['bot']:+.1f} V | {r['slew']:.0f} V/µs |")
        need(5 < r["top"] < 15 and -15 < r["bot"] < -5, "RS-232 level")
        need(r["slew"] < 30, "RS-232 slope")
    hi = wide_drive(W_HIGH, VN, 7e3, 50e-12, PROT[0])
    need(hi["slew"] * 1.1 < 30 and hi["bot"] > -15, "RS-232 slope or level straight from the negative supply")
    print(f"Low level straight from {VN} V: {hi['bot']:.1f} V, {hi['slew']:.0f} V/µs")

    print("\nWide pin, strong pull-down")
    print("| Case | Level | Current |")
    print("|---|---:|---:|")
    for name, bus, pull, limit in (("LIN, 12 V through 1 kΩ", 12, 1000, 0.2), ("LIN, 18 V through 1 kΩ", 18, 1000, 0.2),
                                   ("K-line, 12 V through 510 Ω", 12, 510, 0.2), ("K-line, 16 V through 510 Ω", 16, 510, 0.2)):
        r = wide_low(bus, pull)
        print(f"| {name} | {r['vol']:.2f} V | {r['i'] * 1e3:.0f} mA |")
        need(r["vol"] < limit * bus, f"{name}: low level {r['vol']:.2f} V")
    s = wide_low(24, 0, short=True)
    watts = (s["drain"] - 0.65) * s["i"]
    print(f"| Short to 24 V | {s['vol']:.1f} V | {s['i'] * 1e3:.0f} mA, {watts:.1f} W in the transistor until the trip |")
    need(0.03 < s["i"] < 0.1, "strong pull-down current limit")
    push = 24 / (W_DRIVE + 2 + PROT[0] + W_OUT)
    print(f"\nHigh level 24 V into a short: {push * 1e3:.0f} mA, {push ** 2 * W_DRIVE:.1f} W in the 330 Ω resistor until the trip")
    need(push < 0.1, "wide driver short current")

    lo, top = divider(VN - 0.4), divider(VP + 0.4)
    print(f"Wide reader: {VN - 0.4:.1f} to {VP + 0.4:.1f} V at the node gives {lo:.2f} to {top:.2f} V")
    need(0 < lo and top < 3.3, "wide reader range")
    gain = divider(1) - divider(0)
    spread = max(abs((divider(v, s) - divider(v)) / gain) for v in (-12, 0, 12, 24)
                 for s in itertools.product((0.999, 1.001), repeat=3))
    print(f"Wide reader error: {spread:.2f} V from 0.1% resistors, {0.005 / gain:.2f} V for each 5 mV of comparator offset")
    need(spread + 0.005 / gain < 0.4, "wide reader error")
    if bad:
        print("\nMISSED: " + "; ".join(bad))
    return 1 if bad and "--check" in sys.argv else 0


if __name__ == "__main__":
    raise SystemExit(main())
