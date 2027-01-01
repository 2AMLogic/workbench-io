"""Calculations for docs/ports.md. No circuit simulation or measurements.

Run with --check to exit 1 for a missed limit. Units are pF, ohms, ns, MHz and mm
unless noted. Component limits and the estimates used with them are in the proposal.
"""
import math
import sys


# TMUX7412F, SCDS404B pp13–14. Typical capacitances plus allowances for spread and stubs.
CELL = 35
OPEN, CLOSED = 13 + 3, 16 + 4
STAGES, R_ON = 2, 15
# BAS70, DS11007 Rev. 28-2 pp1-2: one on each outer-stage drain, 2 pF maximum at 0 V plus pads.
CLAMP, VF = 3, 0.41
PULL_PATH = 2222 + STAGES * R_ON
LEAK, BLEED = 20e-6, 4e-6  # front-end.md's allowance, and 1 Mohm on the node between the stages
EXTERNAL = 35
PORTS = {
    "Header": {f"UIO{i}" for i in range(8)} | {"UO0", "UO1", "UI0", "UI1"},
    "Qwiic": {"UIO2", "UIO3"},
    "Arm debug": {"UIO0", "UIO1", "UIO2", "UIO3"},
    "Pmod": {f"UIO{i}" for i in range(8)},
    "Terminals": {"UO0", "UIO0", "UIO1", "UIO3"},
}
TCK = {"Arm debug": "UIO2", "Pmod": "UIO3"}
I2S = {"LRCLK": "UIO0", "DATA": "UIO1", "BCLK": "UIO3"}  # Pmod contacts 1, 2 and 4, by routing
ISO, ISO_SKEW, ISO_PWD = 18.5, 4.4, 5.9  # ISO776x, SLLSER1H p20
LOGIC, OUT, IN, FLIGHT, TARGET, CAPTURE, EMU = 10, 13, 13, 5, 20, 10, 2
COMP, RETURN = 55, 84


def banks(code, portn, grant, enable):
    """Ports commanded on by each decoder for one signal or reference path."""
    if not enable or not code or code != grant or portn != (code ^ 7):
        return set(), set()
    return {code}, {portn ^ 7}


def load(cell, external=EXTERNAL):
    # The innermost open channel screens the rest of each idle branch.
    idle = sum(cell in used for used in PORTS.values()) - 1
    return CELL + STAGES * CLOSED + CLAMP + idle * OPEN + external


def edge(cell):
    return 1.204 * (230 + STAGES * R_ON) * load(cell) * 1e-3


def pull_time(capacitance, start=0.3, resistance=2222, leak=LEAK):
    """Time to 70% including 1% feed drop and leakage at 3.0 V (front-end.md)."""
    x = 0.99 - leak * resistance / 3.0
    return resistance * capacitance * 1e-3 * math.log((x - start) / (x - 0.7))


def qwiic(external):
    # Charge the entire lumped capacitance through both switches.
    return pull_time(load("UIO3", external), resistance=PULL_PATH, leak=LEAK + BLEED)


def clock(wait, cycles):
    """Divided 150 MHz clock with 5% of the interval left over."""
    return 150 / math.ceil(wait / 0.95 / cycles * 0.15)


def reply(cell):
    return LOGIC + OUT + edge(cell) + TARGET + IN + EMU + LOGIC + CAPTURE + FLIGHT + 2 * ISO


def timing():
    spi = clock(reply("UIO3"), 2) / 4
    send = edge("UIO3") + ISO_SKEW + ISO_PWD + TARGET
    print(f"SPI reply {reply('UIO3'):.0f} ns, {spi:.1f} MHz. Send only needs {send:.0f} ns, {clock(send, 2) / 4:.2f} MHz")
    for port, cell in TCK.items():
        print(f"{port} JTAG reply {reply(cell):.0f} ns, emulator clock {min(clock(reply(cell), 4), 50):.1f} MHz")
    pull = pull_time(load("UIO3"), start=0, resistance=PULL_PATH, leak=LEAK + BLEED)
    hold = COMP + 2 * LOGIC + pull + TARGET + ISO_SKEW + ISO_PWD
    read = LOGIC + OUT + edge("UIO2") + TARGET + COMP + LOGIC + RETURN + CAPTURE + FLIGHT + 2 * ISO
    swd = min(clock(hold, 2), clock(read, 2))
    print(f"SWD hold {hold:.0f} ns, emulator clock {swd:.2f} MHz, SWCLK {swd / 9:.2f} MHz, line reset {swd / 4:.2f} MHz")
    uart = LOGIC + OUT + edge("UO0") + ISO
    print(f"UART edge {uart:.0f} ns")
    need(uart < 100, "UART edge")
    need(send <= 0.95 * 2 * 7 / 0.15, "SPI send with divider 7")
    # i2s_tx.asm: data and LRCLK change on the falling BCLK edge, 8 cycles before the rising one.
    half, apart = 8 * 1000 / 50, ISO_SKEW + ISO_PWD
    setup = half - max(edge(I2S["DATA"]), edge(I2S["LRCLK"])) - apart
    hold = half - edge(I2S["BCLK"]) - apart
    print(f"I2S at {500 / half:.3f} MHz BCLK: setup {setup:.0f} ns, hold {hold:.0f} ns")
    need(min(setup, hold) >= 8, "I2S setup and hold")
    ns_per_pf = pull_time(1, resistance=PULL_PATH, leak=LEAK + BLEED)
    fast = math.floor(300 / ns_per_pf) - load("UIO3", 0)
    print(f"I2C rise {qwiic(fast):.1f} ns at {fast} pF outside, {qwiic(fast + 1):.1f} ns at {fast + 1} pF")
    print(f"I2C standard rise {qwiic(200):.0f} ns with 200 pF outside")
    need(fast >= 0 and qwiic(fast) <= 300 < qwiic(fast + 1) and qwiic(200) <= 1000, "I2C rise")


# Both series switches open concurrently. Signal-off acknowledgement must also wait
# out the physical turn-off. These are design allowances to verify under actual load.
GATE = 50 + 20
CARD = 80
TURN_OFF = 210
GUARD = 500
CUTOFF = 10_000
POWER_DELAY = 4000  # includes 27 nC / 10 mA per pair, target-power.md


def power_open(ack):
    """Time of the supply opening command, including a missing gate acknowledgement."""
    forced = CUTOFF - POWER_DELAY
    return forced if ack is None else min(forced, max(ack, GUARD))


def shutdown():
    release = GATE + TURN_OFF
    print(f"Main signal release {release} ns, card {release + CARD} ns, power hold {GUARD} ns")
    need(release + CARD < power_open(GATE) <= 1000, "signal release before supply cut-off")
    print(f"Forced power command {power_open(None) / 1000:g} us, gate budget {POWER_DELAY / 1000:g} us")
    need(2700 < POWER_DELAY and power_open(None) + POWER_DELAY <= CUTOFF, "forced power cut-off")


IDD = 0.5  # mA, TMUX7412F maximum to 85 C at 13.2 V (SCDS404B p14)
LOCAL = 0.1  # uF at each VDD pin, TI's minimum (p3)


def dead_bias(contact, b_short=False, a_short=False, blocked=True):
    """Settled node voltages after the shared 12 V is lost, with the contact still driven.

    An open stage passes nothing from S. A shorted outer stage puts the contact on its
    drain, and that package's own rail follows through the clamp. The feed diode blocks it
    from the shared rail. blocked=False is the same circuit with a common, unblocked feed.
    """
    middle = contact if b_short else 0
    rail = max(0, middle - VF)
    return {"middle": middle, "rail": rail, "shared": 0 if blocked else rail, "cell": middle if a_short else 0}


def bias():
    worst = 5.31
    after = dead_bias(worst, b_short=True)
    over = after["middle"] - after["rail"]
    print(f"Switch bias: {12 * 0.95 - VF:.2f} V at each package. With 12 V lost and an outer stage shorted, "
          f"drain {over:.2f} V above its rail, {IDD} mA, {LOCAL * after['rail']:.2f} uC")
    need(12 * 0.95 - VF >= 10.8, "switch bias after the feed diode")
    need(over <= 0.7 and not after["cell"] and not after["shared"], "contact isolation without bias")


def usb():
    # target-power.md, limited by front-end.md's guaranteed input current
    print("USB alone, at the limiter's guaranteed 1.0 A")
    for volts, pre, grade, clamp in ((3.3, 5.5, 50, 80), (5.0, 7.2, 50, 80), (3.3, 5.5, 100, 140)):
        watts = 1.90 + (1.25 + 0.20 + pre * clamp / 1e3 / 0.80) / 0.70
        print(f"  {volts} V, {grade} mA: {watts:.3f} W, so at least {watts / 1.0:.2f} V measured at the input")
        need(watts > 4.5, "a grade fits at 4.5 V and 1.0 A: update the document")


def injector(initial, final, resistance=75, capacitance=10e-9):
    """Two equal series RC branches. Return initial mA and total dissipated µJ."""
    step = abs(final - initial)
    return step / (2 * resistance) * 1e3, 0.5 * (capacitance / 2) * step**2 * 1e6


TX_DEAD, TX_GOOD = 0.3, 4.65
TX_BLEED = 1000 * 1.01, 22e-6  # bleed and the most local capacitance, ohms and farads


def tx_off(vcc, gates=(0, 0), coil=0):
    """Off proof for loading, grants and every other port. Enable pins are not used: they follow VCC_TX."""
    return vcc < TX_DEAD and not any(gates) and not coil


def tx_arm(rail, low=()):
    """Qualify the buffer before the relay may close, both sinks commanded off.

    rail is VCC_TX each millisecond. low names the enables that a stuck sink holds down.
    """
    good = 0
    for vcc in rail:
        good = good + 1 if vcc >= TX_GOOD else 0  # the pins mean nothing below this
        if good == 2:
            pins = [0 if i in low else vcc for i in range(2)]
            return "QUALIFIED" if all(pin >= 0.7 * vcc for pin in pins) else "STUCK"
    return "NO_RAIL"


def tx_discharge():
    wait = TX_BLEED[0] * TX_BLEED[1] * math.log(5.25 / TX_DEAD) * 1000
    print(f"RJ45 local rail below {TX_DEAD} V in {wait:.0f} ms")
    need(wait <= 100, "RJ45 discharge")


def ethernet():
    # SN74LVC2G125, SCES204Q pp5–7. Two winding resistances and two relay poles.
    high, low = (4.5 - 3.8) / 0.032, 0.55 / 0.032
    weak = 4.75 * 100 / (100 + 2 * 56 * 1.01 + high + low + 2 + 0.2)
    strong = 5.25 * 100 / (100 + 2 * 56 * 0.99)
    short = 5.25 / (2 * 56 * 0.99)
    skew = ISO_SKEW + ISO_PWD + (3.7 - 1.0) + 4.5
    print(f"RJ45: {weak:.2f} to {strong:.2f} V peak, up to {strong * 10:.1f} mA. Shorted pair {short * 1e3:.1f} mA")
    print(f"  opposite edges up to {skew:.1f} ns apart, of a 50 ns half bit")
    need(strong / 100 <= 0.032 and short < 0.050, "buffer current")
    need(skew < 50, "TD+ and TD- skew")
    # One 330 ohm pull-up per OE#, ±1%, 10 pF budget, 10 µA total leakage per node.
    r = 330 * 1.01
    final = 4.5 - 10e-6 * r
    rise = r * 10e-3 * math.log(final / (final - 0.7 * 4.5))
    slope = r * 10e-3 / (final - 0.7 * 4.5)
    print(f"  OE# reaches VIH in {rise:.2f} ns, {slope:.2f} ns/V at VIH")
    need(slope <= 5 and rise < 5 and GATE + rise + 3.4 < 80, "RJ45 disable")
    # Local trip at 4.65 V, a 1 µs supervisor, 80 ns command and 10 µF behind the reverse block.
    drop = 0.100 * 1.08e-6 / 10e-6
    print(f"  TX hold-up drop {drop * 1000:.0f} mV, margin {(4.65 - drop - 4.5) * 1000:.0f} mV")
    need(4.65 - drop >= 4.5, "RJ45 supply during disable")


def termination():
    # Comparison only. The proposed jack leaves the spare contacts and centre taps open.
    for initial in (0, -57):
        peak, energy = injector(initial, 57)
        print(f"  {57 - initial} V step: {peak:.0f} mA peak and {energy:.1f} uJ total")
    # ±1% resistors and ±5% capacitors. Bound current, C dV/dt and energy separately.
    current = injector(-57, 57, 75 * 0.99)[0] / 1000
    watts = current**2 * 75 * 1.01
    slew = current / (10e-9 * 0.95) / 1e6
    energy = injector(-57, 57, capacitance=10e-9 * 1.05)[1]
    print(f"  reversal corners: {current:.3f} A, {watts:.1f} W per resistor, {slew:.1f} V/us, {energy:.1f} uJ total")
    need(current < 1.25 and watts < 100 and slew < 390, "injector pulse")


# Each tuple gives (lane, body, mate or keyed sleeve), from the drawings in docs/ports.md.
GAP, CORNER = 5, 6
EDGES = {
    "front": (90, {"USB-C": (14, 8.94, 12.85)}),
    "right": (90, {"Header": (42, 40.68 + 0.20, 37.70 + 0.15), "Pmod": (24, 15.75 + 0.25, 23)}),
    "rear": (160, {"DC barrel": (12, 9, 7.8), "RJ45": (24, 21.64, 20), "Card exit": (92, 72.4, 88.9)}),
    "bottom": (160, {"Qwiic": (9, 7, 7), "Terminals": (24, 5 * 3.5 + 4.9, 6 * 3.5),
                     "Supply": (12, 10.66, 10.66), "Arm debug": (14, 12.70, 10.54)}),
}


def board():
    for name, (length, parts) in EDGES.items():
        used = GAP * (len(parts) - 1) + 2 * CORNER
        for connector, (width, body, plug) in parts.items():
            need(max(body, plug) <= width, f"{connector} clearance")
            used += width
        print(f"{name} edge: {used} of {length} mm, {length - used} mm spare")
        need(used <= length, f"{name} edge")


bad = []


def need(ok, what):
    if not ok:
        bad.append(what)


if __name__ == "__main__":
    print(f"Port switches: {STAGES * sum(map(len, PORTS.values()))} channels")
    for cell in ("UIO3", "UIO2", "UIO0", "UIO4", "UO0", "UI1"):
        print(f"  {cell}: {load(cell)} pF with {EXTERNAL} pF outside")
    timing()
    shutdown()
    bias()
    usb()
    ethernet()
    tx_discharge()
    termination()
    board()
    print("All within limits." if not bad else "OUTSIDE LIMIT: " + ", ".join(bad))
    sys.exit(1 if bad and "--check" in sys.argv else 0)
