#!/usr/bin/env python3
"""Simulate the circuit that sets the two-way switch's reference to the lower of VT and 3.3 V, with ngspice.

  reference.py --check    exit 1 if a limit is missed

The amplifiers are simple models: 10 MHz bandwidth, 6.5 V/us slew, outputs limited to their 5 V supply, 100 ohm output
resistance. The switch draws the bias current that its 200k resistor sets. Values are from the main board schematic.
The last cases add one signal switch, its line and a 3.3 V driver, and look at the target pin while VT falls.
"""
import re, subprocess, sys, tempfile

DECK = """reference
.model dsk D(IS=1e-6 RS=1 N=1.05 CJO=10p)
.model nfet NMOS(LEVEL=1 VTO=0.6 KP=0.07)
.subckt amp p n out
B1 0 x I=max(-103u,min(103u,1m*(v(p)-v(n))))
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
C49 vt a 220p
Ca a 0 5p
Xa a min k1 amp
Xb v33 min k2 amp
D1 min k1 dsk
D2 min k2 dsk
R126 v5 min 10k
R127 min ref 330
C48 ref 0 100p
R122 v5 g 200k
C47 g 0 100p
M1 g g ref 0 nfet W=1u L=1u
{extra}
.tran {tran}
.control
run
{meas}
quit
.endc
.end
"""


# One signal switch as drawn: emulator driving high, 270 ohm line, 2.7k target pull-up (plus its buffer), 100k pull-down
SIGNAL = """.model sig NMOS(LEVEL=1 VTO={vth} KP={beta})
Ve d 0 3.3
Rd d e 50
Msw m g e 0 sig W=1u L=1u
Rline m t 270
Rpt vt t 2812
Rpd t 0 100k
Ce e 0 25p
Cm m 0 8p
Ct t 0 50p"""


def run(wave, meas, extra="", tran="2u 200m 0 20u"):
    with tempfile.TemporaryDirectory() as d:
        open(f"{d}/a.cir", "w").write(DECK.format(wave=wave, meas="\n".join(meas), extra=extra, tran=tran))
        out = subprocess.run(["ngspice", "-b", f"{d}/a.cir"], capture_output=True, text=True).stdout
    got = {k: float(v) for k, v in re.findall(r"^(\w+)\s*=\s*([-\d.e+]+)", out, re.M)}
    if len(got) < sum(x.startswith("meas") for x in meas):
        raise SystemExit("no result\n" + out[-1500:])
    return got


bad = 0
print("  VT   reference  wanted  gate above reference")
for v in (1.61, 1.71, 1.8, 2.5, 3.2, 3.3, 3.4, 5.0, 5.42):
    m = run(f"DC {v}", ["meas tran vref_dc find v(ref) at=199m", "meas tran gate find v(g) at=199m",
                        "meas tran hi max v(ref) from=150m to=200m", "meas tran lo min v(ref) from=150m to=200m"])
    want, ripple = min(v, 3.3), m["hi"] - m["lo"]
    ok = abs(m["vref_dc"] - want) < 0.05 and ripple < 0.01 and m["gate"] - m["vref_dc"] > 0.55
    bad += not ok
    print(f"{v:5.2f} {m['vref_dc']:9.3f} {want:8.2f} {m['gate'] - m['vref_dc']:12.3f}   {'ok' if ok else 'OUTSIDE LIMIT'}")
m = run("PWL(0 5 100m 5 100.01m 1.8)", ["meas tran fall when v(ref)=1.85 fall=1", "meas tran under min v(ref) from=100m to=200m"])
print(f"VT falling from 5 to 1.8 V: reference follows in {(m['fall'] - 0.10001) * 1e3:.2f} ms, lowest {m['under']:.2f} V")
bad += m["under"] < 1.7
print("Target pin above VT while VT falls in 10 us, emulator driving high (limit 0.3 V):")
for v0, v1 in ((5.0, 1.8), (5.0, 1.71), (3.3, 1.8), (3.3, 1.71)):
    over = max(run(f"PWL(0 {v0} 3m {v0} 3.01m {v1})", ["let above = v(t)-v(vt)", "meas tran over max above from=2.9m to=3.6m"],
                   SIGNAL.format(vth=vth, beta=beta), "0.05u 3.6m 0 0.2u")["over"] for vth in (0.4, 0.6, 0.9) for beta in (0.035, 0.07, 0.10))
    print(f"  {v0} to {v1} V: {over:.3f} V   {'ok' if over <= 0.3 else 'OUTSIDE LIMIT'}")
    bad += over > 0.3
print("All within limits." if not bad else f"{bad} outside limits.")
sys.exit(1 if bad and "--check" in sys.argv else 0)
