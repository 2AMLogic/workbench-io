#!/usr/bin/env python3
"""Simulate the circuit that sets the two-way switch's reference to the lower of VT and 3.3 V, with ngspice.

  reference.py --check    exit 1 if a limit is missed

The amplifiers are simple models: 10 MHz bandwidth, outputs limited to their 5 V supply, 100 ohm output resistance.
The switch draws the bias current that its 200k resistor sets. Values are from the main board schematic.
"""
import re, subprocess, sys, tempfile

DECK = """reference
.model dsk D(IS=1e-6 RS=1 N=1.05 CJO=10p)
.model nfet NMOS(LEVEL=1 VTO=0.6 KP=0.07)
.subckt amp p n out
G1 0 x p n 1e-3
R1 x 0 1e8
C1 x 0 15.9p
Dh x vh dl
Dl vl x dl
Vh vh 0 5
Vl vl 0 0
.model dl D(IS=1e-9 N=0.05)
E1 y 0 x 0 1
R2 y out 100
.ends
V5 v5 0 5
V33 v33 0 3.3
Vt vt 0 {wave}
R125 vt a 100k
Ca a 0 5p
Xa a min k1 amp
Xb v33 min k2 amp
D1 min k1 dsk
D2 min k2 dsk
R126 v5 min 10k
R127 min ref 1k
C48 ref 0 100n
R122 v5 g 200k
C47 g 0 100n
M1 g g ref 0 nfet W=1u L=1u
.tran 2u 200m 0 20u
.control
run
{meas}
quit
.endc
.end
"""


def run(wave, meas):
    with tempfile.TemporaryDirectory() as d:
        open(f"{d}/a.cir", "w").write(DECK.format(wave=wave, meas="\n".join(meas)))
        out = subprocess.run(["ngspice", "-b", f"{d}/a.cir"], capture_output=True, text=True).stdout
    got = {k: float(v) for k, v in re.findall(r"^(\w+)\s*=\s*([-\d.e+]+)", out, re.M)}
    if len(got) < len(meas):
        raise SystemExit("no result\n" + out[-1500:])
    return got


bad = 0
print("  VT   reference  wanted  gate above reference")
for v in (1.61, 1.71, 1.8, 2.5, 3.2, 3.3, 3.4, 5.0, 5.42):
    m = run(f"DC {v}", ["meas tran ref find v(ref) at=199m", "meas tran gate find v(g) at=199m",
                        "meas tran hi max v(ref) from=150m to=200m", "meas tran lo min v(ref) from=150m to=200m"])
    want, ripple = min(v, 3.3), m["hi"] - m["lo"]
    ok = abs(m["ref"] - want) < 0.05 and ripple < 0.01 and m["gate"] - m["ref"] > 0.55
    bad += not ok
    print(f"{v:5.2f} {m['ref']:9.3f} {want:8.2f} {m['gate'] - m['ref']:12.3f}   {'ok' if ok else 'OUTSIDE LIMIT'}")
m = run("PWL(0 5 100m 5 100.01m 1.8)", ["meas tran fall when v(ref)=1.85 fall=1", "meas tran under min v(ref) from=100m to=200m"])
print(f"VT falling from 5 to 1.8 V: reference follows in {(m['fall'] - 0.10001) * 1e3:.2f} ms, lowest {m['under']:.2f} V")
bad += m["under"] < 1.7
print("All within limits." if not bad else f"{bad} outside limits.")
sys.exit(1 if bad and "--check" in sys.argv else 0)
