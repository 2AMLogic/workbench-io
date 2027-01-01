"""Arithmetic behind docs/ports.md: loading, speed, switching time, USB grants, the RJ45 and the board edges.

Calculations from datasheet limits and labelled assumptions. This is not a circuit simulation and nothing was measured.
Run with --check to exit 1 if a figure is outside its limit.
"""

import math
import sys

bad = []


def need(ok, what):
    if not ok:
        bad.append(what)


# --- Loading. TMUX7412F, TI SCDS404B p14, typical at 25 C: 13 pF open on the cell side, 16 pF closed.
CELL = 35                       # pF, front-end.md's budget for one line, routing included
OPEN, CLOSED = 13 + 3, 16 + 4   # pF, typical plus an allowance for spread and the stub
EXTERNAL = 35                   # pF, cable, adapter and target, as on the first board
PORTS = {
    "Header": {f"UIO{i}" for i in range(8)} | {"UO0", "UO1", "UI0", "UI1"},
    "Qwiic": {"UIO2", "UIO3"},
    "Arm debug": {"UIO0", "UIO1", "UIO2", "UIO3"},
    "Pmod": {f"UIO{i}" for i in range(8)},
    "Terminals": {"UO0", "UIO0", "UIO1", "UIO3"},
}


def load(cell, external=EXTERNAL):
    return CELL + CLOSED + OPEN * (sum(cell in used for used in PORTS.values()) - 1) + external


print(f"Port switches: {sum(map(len, PORTS.values()))} channels")
for cell in ("UIO3", "UIO2", "UIO0", "UIO4", "UO0", "UI1"):
    print(f"  {cell}: {load(cell)} pF with {EXTERNAL} pF outside")

# --- Speed at 3.3 V, the model of front_end_supply.py with this load, the switch and the isolator added.
ISO, ISO_SKEW, ISO_PWD = 18.5, 4.4, 5.9     # ns, ISO776x at 3.3 V, TI SLLSER1H p20
LOGIC, OUT, IN, FLIGHT, TARGET, CAPTURE, EMU = 10, 13, 13, 5, 20, 10, 2
COMP, RETURN = 55, 84


def edge(cell, ohms=230 + 15):
    """ns to 70% of a step. 220 ohm, the cell's series FET and the port switch's 15 ohm (SCDS404B p13)."""
    return 1.204 * ohms * load(cell) * 1e-3


def clock(wait, cycles):
    """Emulator MHz that leaves `wait` ns plus a 5% reserve in this many cycles, from a divided 150 MHz."""
    return 150 / math.ceil(wait / 0.95 / cycles * 0.15)


reply = {c: LOGIC + OUT + edge(c) + TARGET + IN + EMU + LOGIC + CAPTURE + FLIGHT + 2 * ISO for c in ("UIO3", "UIO2")}
spi, jtag = clock(reply["UIO3"], 2) / 4, min(clock(reply["UIO2"], 4), 50)
hold = COMP + 2 * LOGIC + 1.204 * 2222 * load("UIO3") * 1e-3 + TARGET + ISO_SKEW + ISO_PWD
swd_reply = LOGIC + OUT + edge("UIO2") + TARGET + COMP + LOGIC + RETURN + CAPTURE + FLIGHT + 2 * ISO
swd = min(clock(hold, 2), clock(swd_reply, 2))
send = edge("UIO3") + ISO_SKEW + ISO_PWD + TARGET
uart = LOGIC + OUT + edge("UO0") + ISO
rise = 0.8473 * 2222 * load("UIO3") * 1e-3
slow = 0.8473 * 2222 * load("UIO3", 200) * 1e-3
print(f"  SPI reply {reply['UIO3']:.0f} ns, {spi:.1f} MHz. Send only needs {send:.0f} ns of an 80 ns half clock")
print(f"  JTAG reply {reply['UIO2']:.0f} ns, emulator clock {jtag:.1f} MHz")
print(f"  SWD hold {hold:.0f} ns, emulator clock {swd:.2f} MHz, SWCLK {swd / 9:.2f} MHz, line reset {swd / 4:.2f} MHz")
print(f"  UART edge {uart:.0f} ns. I2C rise {rise:.0f} ns with {EXTERNAL} pF outside, {slow:.0f} ns with 200 pF")
need(send <= 80, "SPI send at 6.25 MHz")
need(uart < 100, "UART edge")
need(rise <= 300 and slow <= 1000, "I2C rise")

# --- Signal release. 50 ns for the latch and 20 ns for the gate are allowances.
release = 50 + 20 + 210         # ns, TMUX7412F turn-off at 12 V up to 125 C, SCDS404B p14
print(f"Signal release {release} ns, of 1000 ns. Supply cut-off follows, 10000 ns at the latest")
need(release <= 1000, "signal release")

# --- USB alone, with target-power.md's formulas. The limiter of front-end.md guarantees 1.0 A.
print("USB alone, at the limiter's guaranteed 1.0 A")
for volts, pre, grade, clamp in ((3.3, 5.5, 50, 80), (5.0, 7.2, 50, 80), (3.3, 5.5, 100, 140)):
    watts = 1.90 + (1.25 + 0.20 + pre * clamp / 1e3 / 0.80) / 0.70
    print(f"  {volts} V, {grade} mA: {watts:.3f} W, so at least {watts / 1.0:.2f} V measured at the input")
    need(watts > 4.5, "a grade fits at 4.5 V and 1.0 A: update the document")

# --- RJ45. SN74LVC2G125, TI SCES204Q p5 and p7. TG110-E050N5LF winding 1 ohm at most.
high, low = (4.5 - 3.8) / 0.032, 0.55 / 0.032
weak = 4.75 * 100 / (100 + 2 * 39 * 1.01 + high + low + 2)
strong = 5.25 * 100 / (100 + 2 * 39 * 0.99)
short = 5.25 / (2 * 39 * 0.99)
skew = ISO_SKEW + ISO_PWD + (3.7 - 1.0) + 4.5
print(f"RJ45: {weak:.2f} to {strong:.2f} V peak into a matched line, up to {strong * 10:.0f} mA. Shorted pair {short * 1e3:.0f} mA")
print(f"  opposite edges up to {skew:.1f} ns apart, of a 50 ns half bit")
need(strong / 100 <= 0.032, "buffer current")
need(skew < 50, "TD+ and TD- skew")
volts, pair = 57.0, 10e-9
print(f"  57 V between pairs: {volts ** 2 / 150 / 2:.2f} W in each 75 ohm without blocking capacitors. With them no steady")
print(f"  current, {volts / 150 * 1e3:.0f} mA peak for {150 * pair / 2 * 1e6:.2f} us and {pair / 2 * volts ** 2 / 2 * 1e6:.0f} uJ in total")

# --- Board edges, mm. Widths of the wider of connector and plug. See docs/ports.md for which are estimates.
GAP, CORNER = 5, 6
EDGES = {
    "front": (90, {"USB-C": 12.85}),
    "right": (90, {"Header": 41, "Pmod": 20.5}),
    "rear": (130, {"DC barrel": 11, "RJ45": 16.5, "card": 70}),
    "bottom": (130, {"Qwiic": 7, "Terminals": 24, "supply plug": 12, "Arm debug": 14}),
}
for name, (length, parts) in EDGES.items():
    used = sum(parts.values()) + GAP * (len(parts) - 1) + 2 * CORNER
    print(f"{name} edge: {used:.1f} of {length} mm, {length - used:.1f} mm spare")
    need(used <= length, f"{name} edge")

print("All within limits." if not bad else "OUTSIDE LIMIT: " + ", ".join(bad))
sys.exit(1 if bad and "--check" in sys.argv else 0)
