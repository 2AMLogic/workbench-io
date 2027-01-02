"""Calculations for docs/ports.md. No circuit simulation or measurements.

Run with --check to exit 1 for a missed limit. Units are pF, ohms, ns, MHz and mm
unless noted. Component limits and the estimates used with them are in the proposal.
"""
from dataclasses import dataclass
from itertools import product
import math
import sys

if __package__:
    from . import target_power
else:
    import target_power


# TMUX7412F, SCDS404B pp13–14. Typical capacitances plus allowances for spread and stubs.
CELL = 35
OPEN, CLOSED = 13 + 3, 16 + 4
STAGES, R_ON = 2, 15
# BAS70, DS11007 Rev. 28-2 pp1-2: one on each outer-stage drain, 2 pF maximum at 0 V plus pads.
CLAMP, VF = 3, 0.41
PULL_PATH = 2222 + STAGES * R_ON
LEAK, BLEED = 20e-6, 4e-6  # front-end.md's allowance, and 1 Mohm on the node between the stages
LOAD_1V2 = 45e-6  # additional DC load, including pulls, after parking and leakage
# Minimum VL and recommended shifter current in A (SCES934A p5).
VL_1V2, VL_FULL = (1.1, 1.3), 1.65
SHIFTER_DC = {VL_1V2[0]: 100e-6, VL_FULL: 8e-3, 2.3: 12e-3, 3.0: 24e-3, 4.5: 32e-3}
FEED_LIMIT = 26e-3
PARK, DIVIDER = 47_000, 522_000
# FEED_DROP covers the supply upstream of each cell's TMUX1208 (9 ohm maximum, SCDS389C p6).
BOARD_ERROR, FEED_DROP, SELECTOR = 0.01, 0.01, 9
EXTERNAL = 35
# Allowed electrical modes at each physical contact, independent of pad routing.
GPIO = {f"UIO{i}": ("in", "out", "turn", "drain") for i in range(8)}
PORTS = {
    "Header": {**GPIO, "UO0": ("out",), "UO1": ("out",), "UI0": ("in",), "UI1": ("in",)},
    "Qwiic": {"UIO2": ("drain",), "UIO3": ("drain",)},
    "Arm debug": {"UIO0": ("out",), "UIO1": ("in",), "UIO2": ("out",), "UIO3": ("drain", "out")},
    "Pmod": GPIO,
    "Terminals": {"UO0": ("out",), "UIO0": ("in", "drain"), "UIO1": ("in", "drain"), "UIO3": ("in", "drain")},
}
TCK = {"Arm debug": "UIO2", "Pmod": "UIO3"}
I2S = {"LRCLK": "UIO0", "DATA": "UIO1", "BCLK": "UIO3"}  # Pmod contacts 1, 2 and 4, by routing
ISO, ISO_SKEW, ISO_PWD = 18.5, 4.4, 5.9  # ISO776x, SLLSER1H p20
LOGIC, FLIGHT, TARGET, CAPTURE, EMU = 10, 5, 20, 10, 2
# Emulator-side two-way network shared with pin_cell.py.
PAD_SUPPLIES = (3.15, 3.45)
PAD_PULL, PAD_RETURN, SWITCH_ON, PAD_PF = 2200, 430, 1, 46
PAD_VIL, PAD_VIH = 0.8, 2.0
PAD_DETECT = (0.30, 0.38)
PAD_LEAK = 30e-6  # either polarity at every pad, including 10 uA into the isolator (SLLSER1H p15)


def pad_delays(v3, pull, down, leak=0):
    """ns to read high, read low, or release the local low detector.

    Positive leakage sinks current from the pad.
    """
    high = v3 - leak * pull
    low = high * down / (pull + down)
    charge = pull * PAD_PF * 1e-3
    parallel = charge * down / (pull + down)
    rise = charge * math.log((high - low) / (high - PAD_VIH))
    fall = parallel * math.log((high - low) / (PAD_VIL - low))
    # Starting from zero with the weak sink still on bounds strong-low release.
    detect = parallel * math.log(low / (low - max(PAD_DETECT)))
    return rise, fall, detect


# Round up only after checking resistor tolerances and leakage independently.
PAD_DELAYS = [pad_delays(v, PAD_PULL * up, PAD_RETURN * down + SWITCH_ON, leak)
              for v, up, down, leak in product(PAD_SUPPLIES, (0.99, 1.01), (0.99, 1.01), (-PAD_LEAK, PAD_LEAK))]
RETURN = math.ceil(100 * max(map(max, PAD_DELAYS))) / 100


def banks(code, portn, grant, enable):
    """Ports commanded on by each decoder for one signal or reference path."""
    if not enable or not code or code != grant or portn != (code ^ 7):
        return set(), set()
    return {code}, {portn ^ 7}


def load(cell, external=EXTERNAL):
    # The innermost open channel screens the rest of each idle branch.
    idle = sum(cell in used for used in PORTS.values()) - 1
    return CELL + STAGES * CLOSED + CLAMP + idle * OPEN + external


# The window of reference readings that each published timing row covers: 1% either side of nominal, inside the
# limits a grant accepts. At 1.2 V the lowest accepted reading is 1.232 V, and at 5 V the highest is 5.048 V.
READINGS = {1.2: (1.232, 1.257), 1.8: (1.782, 1.818), 2.5: (2.475, 2.525), 3.3: (3.267, 3.333), 5: (4.95, 5.048)}


def reference_bounds(low, high):
    """Invert the port sense error in target-power.md for a window of readings."""
    # Both channels may err in the same direction by 0.5% of actual V + 26 mV.
    return (low - 0.026) / 1.005, (high + 0.026) / 0.995


def signal_supply(rail, board=False, window=None):
    """(reference, lowest selector input as a fraction of it) for the window of readings locked in the grant.

    A followed reference loses only the feed drop, and leakage costs most at
    its lowest actual voltage. A board rail is a separate supply: take it at
    its lowest against the highest actual target.
    """
    low, high = reference_bounds(*(window or READINGS[rail]))
    if not board:
        return low, 1 - FEED_DROP
    return high, rail * (1 - BOARD_ERROR) * (1 - FEED_DROP) / high


def edge(cell, supply=1 - FEED_DROP):
    return -math.log(1 - 0.7 / supply) * (230 + STAGES * R_ON) * load(cell) * 1e-3


def pull_time(capacitance, start=0.3, resistance=2222, leak=LEAK, rail=3.0, supply=1 - FEED_DROP):
    """Time to 70% of the reference including the supply's drop and leakage (front-end.md)."""
    x = supply - leak * resistance / rail
    return resistance * capacitance * 1e-3 * math.log((x - start) / (x - 0.7))


def qwiic(external):
    # Charge the entire lumped capacitance through both switches.
    return pull_time(load("UIO3", external), resistance=PULL_PATH, leak=LEAK + BLEED)


@dataclass(frozen=True)
class I2CBudget:
    low: float
    high: float
    ack_spare: float
    hold: float
    restart: float

    def standard_ok(self):
        # UM10204 rev 7, Table 11. Necessary conditions only.
        return (self.low >= 4700 and self.high >= 4000 and self.ack_spare > 0
                and self.hold >= 0 and self.restart >= 4700)


def i2c_txn(core, *, scl_fall=200, scl_rise=1300, scl_read=0, sda_fall=0, sda_rise=0):
    """Pinned i2c_txn.asm. Times in ns from each OUT, core in MHz.

    Default to late SCL, immediate read and early SDA for a conservative bound.
    pin_cell.py supplies the paired contact and pad crossings for each corner.
    """
    cycle = 1000 / core
    # Line 124 changes SDA in the same OUT as SCL. Data must stay outside
    # the 30–70% band on either transition until SCL has fallen through 30%.
    hold = min(sda_fall, sda_rise) - scl_fall
    # Lines 170–179: 34 cycles from successful SCL read to repeated START.
    # Compare SCL rising through 70% with SDA falling through 70% at the port.
    restart = scl_read + 34 * cycle + sda_fall - scl_rise
    return I2CBudget(70 * cycle - scl_fall, 55 * cycle - scl_rise, 28 * cycle - 200, hold, restart)


def clock(wait, cycles):
    """Divided 150 MHz clock with 5% of the interval left over."""
    return 150 / math.ceil(wait / 0.95 / cycles * 0.15)


# SCES934A p13, sending and receiving at 85 C. All times in ns.
SHIFTER = {1.2: (57, 34), 1.8: (18, 16), 2.5: (14, 13), 3.3: (13, 13), 5: (12, 12)}
# Use max-minus-min between packages instead of assuming matched conditions.
APART = max(ISO_SKEW, ISO - 6) + ISO_PWD
CROSS = ISO + ISO_PWD + LOGIC
PAD = 3  # additional RC to receiver
SENSE = 80  # divider, comparator and local gating


def send(cell, rail, supply=1 - FEED_DROP):
    return CROSS + SHIFTER[rail][0] + edge(cell, supply)


def reply(cell, rail=3.3, supply=1 - FEED_DROP):
    return send(cell, rail, supply) + TARGET + PAD + SHIFTER[rail][1] + EMU + CROSS + CAPTURE + FLIGHT + APART


@dataclass(frozen=True)
class SPIBurst:
    cycles: int  # core cycles per bit
    sample: int  # from the peripheral's launch edge to IN
    kept: bool

    def min_cycle(self, half, delay):
        # Both bursts must meet MOSI setup/hold and minimum SCLK dwell.
        return max(2 * half / self.cycles, delay / self.sample if self.kept else 0)

    def reply_spare(self, core, delay):
        return self.sample * 1000 / core - delay


def spi_bursts(mode):
    """spi_mode0..3.asm at firmware/emulator.sha, in execution order."""
    if mode not in range(4):
        raise ValueError("invalid SPI mode")
    # CPHA=0 launches on the previous trailing edge. IN comes one
    # cycle after the leading edge. CPHA=1 launches on the leading edge.
    phase = mode & 1
    return SPIBurst(4, 1 if phase else 3, False), SPIBurst(10, 4 if phase else 6, True)


def shifter_limit(vl):
    return max((amps for minimum, amps in SHIFTER_DC.items() if vl >= minimum), default=0)


def output_current(top, pull, load):
    """Largest steady current through the selector for one push-pull output."""
    # Reserve parking, the divider, switch leakage and the midpoint bleed even
    # when a particular polarity would not draw all of them at once.
    internal = top / (0.99 * PARK) + top / (0.99 * DIVIDER) + LEAK + max(BLEED, top / 990_000)
    return load + internal + (top / (0.99 * pull) if pull else 0)


def output_load_ok(bottom, top, pull, load):
    """Necessary steady-current check for either polarity of a push-pull output.

    bottom and top bound the selector input. Its drop sets the lowest VL.
    """
    if load is None or not math.isfinite(load) or load < 0:
        return False
    # Use the weakest drive over the window, but the largest possible loads.
    current = output_current(top, pull, load)
    lowest = bottom - SELECTOR * current
    if not VL_1V2[0] <= lowest <= top <= 5.5 or (lowest < VL_FULL and top > VL_1V2[1]):
        return False
    if lowest < VL_FULL and load + (top / (0.99 * pull) if pull else 0) > LOAD_1V2:
        return False
    return current <= min(shifter_limit(lowest), FEED_LIMIT)


def spi_select_ok(rail, board=False):
    """CS and Header TX must idle high and tolerate the same pull when low."""
    pull = 4700
    reference, supply = signal_supply(rail, board)
    bottom, top = reference * supply, rail * (1 + BOARD_ERROR) if board else reference_bounds(*READINGS[rail])[1]
    high = bottom - (LEAK + BLEED) * (1.01 * pull + STAGES * R_ON)
    return high >= 0.7 * reference and output_load_ok(bottom, top, pull, 0)


def can_loop(cable_contacts):
    # docs/cards/can.md: FET gate, TXD rise, transceiver, RXD divider,
    # comparator and capture. Replace the sheet's 67 ns crossing estimate.
    return 2 * CROSS + APART + 2 * 10 + 50 + 85 + 175 + cable_contacts + 300 + 55 + 50


# Core cycles for data setup, SWCLK to the ACK sample, per data bit and for the turn
SWD = {"Probe": (2, 2, 9, 1), "Host": (1, 5, 16, 2)}


def swd_divider(image, rail, board=False, window=None):
    """(core divider, data setup, ACK, turn release) in ns for one grant. Call it for any window outside READINGS."""
    reference, supply = signal_supply(rail, board, window)
    setup, sample, _, turn = SWD[image]
    pull = pull_time(load("UIO3"), start=0, resistance=PULL_PATH, leak=LEAK + BLEED, rail=reference, supply=supply)
    # The local detector must let go first. Allow pad release, detector,
    # route and flight even if the clock arrived instantly.
    release = RETURN + SENSE + CROSS + FLIGHT + APART
    hold = release + max(pull, 175) + TARGET
    read = send("UIO2", rail, supply) + TARGET + SENSE + CROSS + RETURN + CAPTURE + FLIGHT + APART
    minimum = max(hold/setup, read/sample, release/turn, read/3, 250 + ISO_PWD + LOGIC)
    return round(150 / clock(minimum, 1)), hold, read, release


def timing_rows(board=False):
    """Select an integer divider satisfying *every* deadline with 5% reserve."""
    kind = " board" if board else ""
    for rail, (out, receive) in SHIFTER.items():
        _, supply = signal_supply(rail, board)
        dwell = (160 if rail == 3.3 else 250) + ISO_PWD + LOGIC
        setup = out + edge("UIO3", supply) + LOGIC + APART + TARGET + FLIGHT
        spi = reply("UIO3", rail, supply)
        # One divider for the complete image, limited by either burst.
        first, second = spi_bursts(0)
        _, second_odd = spi_bursts(1)
        cycle = max(b.min_cycle(max(dwell, setup), spi) for mode in range(4) for b in spi_bursts(mode))
        core = clock(cycle, 1)
        half = first.cycles * 500 / core
        send_spare = half - setup
        even, odd = (b.reply_spare(core, spi) for b in (second, second_odd))
        jtag = max(reply(cell, rail, supply) for cell in TCK.values())
        # One-cycle TCK high and one-cycle setup, *four* cycles for TDO.
        jclock = clock(max(jtag / 4, dwell, setup), 1)
        uart = max(send("UO0", rail, supply) + FLIGHT, receive + PAD + CROSS + EMU + FLIGHT) + APART
        baud = 1 if uart <= 100 else 0.5
        jsetup, jreply = 1000/jclock - setup, 4000/jclock - jtag
        spare = 100/baud - uart
        need(min(send_spare, even, odd, jsetup, jreply, spare) >= 0
             and min(half, 1000/jclock) >= dwell, "clock or monitor")
        rates = (f"{150/core:.0f} | {core/first.cycles:.3f} / {send_spare:.0f} | "
                 f"{core/second.cycles:.3f} / {even:.0f}, {odd:.0f}")
        uart_rate = f"{baud:g} / {spare:.0f}"
        if not spi_select_ok(rail, board):
            rates = "— | Refuse (CS) | Refuse (CS)"
            uart_rate += " (RX only)"
        yield (f"| {rail:g} V{kind} | {spi:.0f} ns | {rates} | {jclock:.3f} / {jsetup:.0f}, {jreply:.0f} | "
               f"{uart:.0f} ns | {uart_rate} |")

    for rail, image in product(SHIFTER, SWD):
        setup, sample, bit, turn = SWD[image]
        divider, hold, read, release = swd_divider(image, rail, board)
        core = 150 / divider
        cycle = 1000 / core
        margins = (setup*cycle - hold, sample*cycle - read, turn*cycle - release, 3*cycle - read)
        need(all(0.95 * n * cycle >= t for n, t in ((setup, hold), (sample, read), (turn, release), (3, read))), f"SWD {image} {rail:g} V reserve")
        yield (f"| {rail:g} V{kind} | {image} | {hold:.0f} / {read:.0f} | {core:.3f} | {core/bit:.3f} | {core/4:.3f} | "
               f"{margins[0]:.0f} / {margins[1]:.0f} / {min(margins[2:]):.0f} |")


def timing():
    rise, fall, detect = map(max, zip(*PAD_DELAYS))
    print(f"SWD pad rise {rise:.3f} ns, fall {fall:.3f} ns, detector {detect:.3f} ns, allow {RETURN:.2f} ns")
    rows = [*timing_rows(), *timing_rows(board=True)]
    need(len(rows) == 30, "missing rate")
    print(*rows, sep="\n")
    # Even an ideal target pull (no tolerance, switch or feed loss) must hold
    # CS above 70% against leakage, then allow selection at or below 30%.
    max_pull = 0.3 * 1.2 / (LEAK + BLEED)
    min_load = 0.7 * 1.2 / max_pull
    print(f"1.2 V SPI: target CS pull at most {max_pull/1000:g} kΩ, low load at least {min_load*1e6:g} µA, refuse")
    need(min_load > LOAD_1V2 and all(spi_select_ok(v, board) == (v != 1.2) for v in SHIFTER for board in (False, True)),
         "SPI select idle or DC load")
    # The old two-cycle estimate at divider 17 fails the first CPHA=1 IN.
    first, second = spi_bursts(1)
    delay = reply("UIO3")
    early = first.reply_spare(150/17, delay)
    print(f"SPI modes 1/3 at divider 17: first IN spare {early:.1f} ns, discarded")
    need(early < 0 < second.reply_spare(150/17, delay) and not first.kept and second.kept,
         "SPI launch-to-sample control")
    for port, cell in TCK.items():
        print(f"{port} JTAG reply {reply(cell):.0f} ns at 3.3 V")
    # i2s_tx.asm: data and LRCLK change on falling BCLK, eight cycles before rising.
    half = 8 * 1000 / 50
    apart = APART + LOGIC + SHIFTER[3.3][0] + FLIGHT
    setup = half - max(edge(I2S["DATA"]), edge(I2S["LRCLK"])) - apart
    hold = half - edge(I2S["BCLK"]) - apart
    print(f"I2S at {500 / half:.3f} MHz BCLK: setup {setup:.0f} ns, hold {hold:.0f} ns")
    shortest = half - ISO_PWD - LOGIC
    slower = 8 * 1000 / (150 / 4) - ISO_PWD - LOGIC
    print(f"I2S pulse {shortest:.1f} ns, below 160 ns; divider 4 gives {slower:.1f} ns")
    need(min(setup, hold) >= 8 and shortest < 160 <= slower, "I2S setup, hold and dwell")
    ns_per_pf = pull_time(1, resistance=PULL_PATH, leak=LEAK + BLEED)
    fast = math.floor(300 / ns_per_pf) - load("UIO3", 0)
    print(f"I2C rise {qwiic(fast):.1f} ns at {fast} pF outside, {qwiic(fast + 1):.1f} ns at {fast + 1} pF")
    print(f"I2C standard rise {qwiic(200):.0f} ns with 200 pF outside")
    need(fast >= 0 and qwiic(fast) <= 300 < qwiic(fast + 1) and qwiic(200) <= 1000, "I2C rise")
    txn = i2c_txn(10)
    print(f"I2C at 10 MHz core: low {txn.low:g} ns, high {txn.high:g} ns, ACK spare {txn.ack_spare:g} ns")
    print(f"i2c_txn bounds: hold {txn.hold:g} ns, repeated START setup {txn.restart:g} ns, refuse")
    need(txn.low >= 4700 and txn.high >= 4000 and txn.ack_spare > 0 and i2c_txn(50).low < 1300,
         "I2C phase budget")
    need(txn.hold < 0 and txn.restart < 4700 and not txn.standard_ok(), "I2C refusal controls")
    can = can_loop(50)
    print(f"CAN loop {can:.1f} ns, spare {1000-can:.1f} ns")
    need(can < 1000 < can_loop(200), "CAN loop and long path control")


# Both series switches open concurrently. Signal-off acknowledgement must also wait
# out the physical turn-off. These are design allowances to verify under actual load.
GATE = 50 + 20
CARD = 80
TURN_OFF = 210
GUARD = 500
CUTOFF = 10_000
HOST_LOSS = 300  # SLLSER1H p20, after input supply falls below 1.7 V
DETECT = 100     # independent supervisor allowance
POWER_DELAY = 4000  # includes 27 nC / 10 mA per pair, target-power.md


def power_open(ack):
    """Time of the supply opening command, including a missing gate acknowledgement."""
    forced = CUTOFF - POWER_DELAY - HOST_LOSS - DETECT
    return forced if ack is None else min(forced, max(ack, GUARD))


def shutdown():
    release = GATE + TURN_OFF
    print(f"Main signal release {release} ns, card {release + CARD} ns, power hold {GUARD} ns")
    need(release + CARD < power_open(GATE) <= 1000, "signal release before supply cut-off")
    print(f"Forced power command {power_open(None) / 1000:g} us, gate budget {POWER_DELAY / 1000:g} us")
    need(2700 < POWER_DELAY and DETECT + HOST_LOSS + power_open(None) + POWER_DELAY <= CUTOFF, "forced power cut-off")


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
    for volts, grade in ((3.3, 50), (5.0, 50), (3.3, 100)):
        watts = -target_power.headroom(volts, grade, usb_w=0)[0]
        print(f"  {volts} V, {grade} mA: {watts:.3f} W, so at least {math.ceil(watts * 100) / 100:.2f} V measured at the input")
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
    skew = ISO_SKEW + ISO_PWD + 5 + (3.7 - 1.0) + 4.5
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
