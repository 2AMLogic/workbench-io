"""Pin maps, headers and adapter codes of the next board. The schematic, gateware constraints and checks all read this file.

Design only. Nothing here has been built or tested. See docs/next-board.md.
"""
import csv, json
from pathlib import Path

HERE = Path(__file__).resolve().parent
N8 = range(8)
UIO, UO, UI = ([f"{s}{n}" for n in N8] for s in ("UIO", "UO", "UI"))
FAST, WIDE = UIO + UO + UI, [f"W{n}" for n in range(4)]

# --- headers. KEY has no pin, and the mating socket is blocked there
FAST_HEADER = ["VCC_IO", "5V_SW", "GND", "GND", "UIO0", "UIO1", "UIO2", "UIO3", "GND", "GND", "UIO4", "UIO5", "UIO6", "UIO7", "GND", "KEY",
               "UO0", "UO1", "UO2", "UO3", "GND", "GND", "UO4", "UO5", "UO6", "UO7", "GND", "GND", "UI0", "UI1", "UI2", "UI3", "GND", "GND",
               "UI4", "UI5", "UI6", "UI7", "VREF", "GND", "ID0", "ID1", "ID2", "ID3", "ID4", "ID5", "ID6", "GND", "VCC_IO", "5V_SW"]
# The wide header has no supply in common with the fast one, so a target on each can never meet through the board
WIDE_HEADER = ["VCC_HV", "GND", "GND", "GND", "W0", "GND", "W1", "GND", "W2", "GND", "W3", "KEY", "ID0", "ID1", "ID2", "ID3", "ID4", "ID5",
               "ID6", "GND"]
# Programs that need no adapter: they use the one port on the board, which has its own driver
PORTS = {"RJ45": "eth_10bt_p eth_10bt_n"}
# Each header's gender on the board, its contact rows and columns. An adapter has the opposite one
GENDER = {"fast": ("pins in a shroud", 25), "wide": ("socket", 10)}


def adapters():
    """Rows of adapters.csv. The code is the list of grounded ID contacts."""
    with open(HERE / "adapters.csv", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


# --- main controller, RP2350B GPIO -> net
CONTROLLER = {**{n: f"UO{n}_MON" for n in N8}, **{8 + n: f"C_UI{n}" for n in N8},
              16: "RST_N", 17: "PPEN0_N", 18: "SEL_RST_N", 19: "SEL_INC", 20: "OE_UI_N", 21: "C_CLK", 22: "ARM", 23: "ARM_CLK",
              **{24 + n: f"HOLD{n}" for n in N8}, 32: "HOST_WDI", 33: "ISO_PWR_EN", 34: "OUT_EN_H", 35: "PPEN1_N",
              36: "H_MISO", 37: "H_CS_N", 38: "H_SCK", 39: "H_MOSI", 40: "CC1_SENSE", 41: "CC2_SENSE", **{40 + n: f"PPEN{n}_N" for n in range(2, 8)}}

# --- bring-up, computer side. Lights and test headers share one order: light n sits beside header pair n
STATE = ["I2C", "SPI", "SWD", "JTAG", "UART", "BUSY", "PASS", "FAIL"]
LIGHT_GRID = [UIO, UO, UI, STATE]                                       # one column of eight each, scanned by the light controller
LIGHT_TAP = {**{f"UIO{n}": f"UIO{n}_B" for n in N8}, **{f"UO{n}": f"UO{n}_MON" for n in N8}, **{f"UI{n}": f"UI{n}_T" for n in N8}}
# STM32C031C6T6 (LQFP48) pin -> net. UIO and UO keep one edge interrupt number each. UI shares numbers, so its lines are polled
LIGHT_MCU = {5: "+3V3_H", 6: "+3V3_H", 7: "GND_H", 10: "LIGHT_NRST", 35: "LIGHT_SWDIO", 36: "LIGHT_SWCLK", 14: "UO3_RX",
             38: "UO0_MON", 39: "UO1_MON", 40: "UO2_MON", 43: "UO4_MON", 44: "UO5_MON", 17: "UO6_MON", 18: "UO7_MON",
             24: "UIO0_B", 25: "UIO1_B", 26: "UIO2_B", 27: "UIO3_B", 33: "UIO4_B", 48: "UIO5_B", 22: "UIO6_B", 47: "UIO7_B",
             1: "UI0_T", 2: "UI1_T", 3: "UI2_T", 11: "UI3_T", 12: "UI4_T", 34: "UI5_T", 41: "UI6_T", 42: "UI7_T",
             13: "LC0", 15: "LC1", 16: "LC2", 45: "LC3", 46: "LC4", 19: "LC5", 20: "LC6", 21: "LC7", 23: "LR0", 28: "LR1", 31: "LR2", 30: "LR3"}
# Test headers: title -> [(label, source net, series resistor)]. Every signal has a ground contact beside it
LINK = [("CLK", "CLK"), ("RST", "RST_N"), ("OK", "HOST_OK"), ("EN", "OUT_EN_H"), ("CS", "H_CS_N"), ("SCK", "H_SCK"), ("SDO", "H_MOSI"), ("SDI", "H_MISO")]
GUARD_TAPS = [("OUT", "OUT_EN"), ("GO", "GO"), ("LOCK", "LOCK"), ("PWR", "PWR_OK"), ("RAIL", "RAILS_OK"), ("WIN", "WINDOW_OK"), ("PD", "PD_OK"), ("HOST", "X_HOST_OK")]
TEST_HEADERS = {"UIO": [(str(n), f"UIO{n}_B", "1k") for n in N8], "UO": [(str(n), f"UO{n}_MON", "2.2k") for n in N8], "UI": [(str(n), f"UI{n}_T", "1k") for n in N8],
                "LINK": [(a, f"{b}_B", "1k") for a, b in LINK], "STATE": [(a, f"{b}_B", "1k") for a, b in GUARD_TAPS],
                "RAILS": [("5V", "5V_IO", "10k"), ("3V3", "+3V3", "10k"), ("1V2", "+1V2", "10k"), ("VL", "VL", "470k"), ("VCL", "VCLAMP", "100k"), ("VP", "VP", "100k"), ("VN", "VN", "100k"), ("PD", "VPD", "100k")]}

# --- isolators: (part, [computer -> target], [target -> computer]). Names without suffix H are on the computer side
TO_IO = [f"UO{n}" for n in N8] + [f"US{n}" for n in N8] + ["H_SCK", "H_CS_N"]
TO_HOST = [f"X_UR{n}" for n in N8] + [f"X_UI{n}" for n in N8] + ["X_MISO", None]

# --- I/O controller, STM32G0B1RET6 (LQFP64) pin -> net
IO_MCU = {1: "MCU_OK", 2: "OUT_EN", 3: "WINDOW_OK", 4: "VP_EN", 5: "VN_EN", 6: "+3V3", 7: "+3V3", 8: "+3V3", 9: "GND", 10: "LED_ARM", 11: "LED_FAULT",
          12: "IO_NRST", 13: "MUX_A0", 14: "MUX_A1", 15: "MUX_A2", 16: "PD_INT_N", 17: "SURVEY0", 18: "SURVEY1", 19: "SURVEY2", 20: "RAIL_ADC",
          21: "VL_DAC", 22: "VWH_DAC", 23: "W0_DIV", 24: "W1_DIV", 25: "PD_FAULT", 26: "GUARD_CDONE", 27: "W2_DIV", 28: "W3_DIV", 29: "VREF_ADC",
          30: "LED_PD", 31: "PG_5V", 32: "FPGA_SS", 33: "S_SCK", 34: "S_MISO", 35: "S_MOSI", 36: "FPGA_CLK", 37: "VREF_A1", 38: "FPGA_CRESET",
          39: "FPGA_CDONE", 40: "FF_N", 41: "PD_SAFE_N", 42: None, 43: None, 44: None, 45: "IO_SWDIO", 46: "IO_SWCLK", 47: "X_CS_N", 48: "RCLK_SIG",
          49: "GUARD_SS_N", 50: "SIG_TAIL", 51: "GUARD_Q", 52: None, 53: "SUP_FLT_N", 54: None, 55: None, 56: None,
          57: "X_SCK", 58: "X_MISO", 59: "X_MOSI", 60: "PD_SCL", 61: "PD_SDA", 62: "VTH_PWM", 63: "VREF_A0", 64: "IO_WDI"}

# --- setting latches. Each chain starts at the data input. The guard decides when each chain is copied to its outputs and when those turn on
POWER_BITS = ["VL_EN", "HV_24", "VWH_EN", "VWL_NEG", None, None, None, None]
SIGNAL_BITS = ([f"PA_UIO{n}" for n in N8] + [f"PB_UIO{n}" for n in N8] + [f"PU_UI{n}" for n in N8] +
               [f"WT_EN{n}" for n in range(4)] + [f"WT_SEL{n}" for n in range(4)] + ["TX_EN", None, None, None, None, None, None, None])

# --- routing FPGA, iCE40HX4K-TQ144 pin -> net. Configuration and supply pins are fixed by the package
_west = [1, 2, 3, 4, 7, 8, 9, 10, 11, 12, 15, 16, 17, 18, 19, 20, 22, 23, 24, 25, 26, 28, 29, 31, 32, 33, 34]
_south = [37, 38, 39, 41, 42, 43, 44, 45, 47, 48, 49, 52, 55, 56, 60, 61]
_east = [73, 74, 75, 76, 78, 79, 80, 81, 82, 83, 84, 85, 87, 88, 90, 91, 93, 94, 95, 96, 97, 98, 99, 101, 102, 104, 105, 106]
_north = [110, 112, 113, 114, 115, 116, 117, 118, 119, 120, 121, 122, 124, 125, 128, 129, 130, 134, 135, 136, 137, 138, 139, 141, 142]


def _fpga():
    barrier = [x for n in N8 for x in (f"X_UO{n}", f"X_US{n}", f"X_UR{n}", f"X_UI{n}")]
    pins = dict(zip(_west, barrier[:len(_west)]))
    pins[21] = "FPGA_CLK"                                               # global clock input
    rest = barrier[len(_west):]
    pins.update(zip(_south, [x for n in N8 for x in (f"D_UIO{n}", f"Q_UIO{n}")]))      # Q: direction request, before the gate
    pins.update(zip(_east, [x for n in N8 for x in (f"D_UO{n}", f"Q_UO{n}")] + [f"D_UI{n}" for n in N8] + ["TXP", "TXN"]))
    wide = [f"{s}{n}" for n in range(4) for s in ("WD_EN_Q", "WD_SEL", "WL_ON_Q", "W_RD")]
    pins.update(zip(reversed(_north), rest + ["OUT_EN", "LOCK", "GO", "ALT_REF"] + wide))
    assert len(rest) + 4 + len(wide) <= len(_north)
    return pins


FPGA = _fpga()

# Lanes, latch outputs and routing-logic pins are interchangeable. layout.py --pins picks the order that gives short tracks
if (HERE / "pins.json").is_file():
    _best = json.loads((HERE / "pins.json").read_text(encoding="utf-8"))
    for _name, _now in (("TO_IO", TO_IO), ("TO_HOST", TO_HOST), ("SIGNAL_BITS", SIGNAL_BITS)):
        assert sorted(map(str, _best[_name])) == sorted(map(str, _now)), f"pins.json is out of date: {_name}"
        _now[:] = _best[_name]
    _new = {int(k): v for k, v in _best["FPGA"].items()}
    assert sorted(_new.values()) == sorted(FPGA.values()) and _new[21] == "FPGA_CLK", "pins.json is out of date: FPGA"
    FPGA = _new
# --- what the guard's comparators see: (supply, tap, upper resistor, lower resistor). They switch at 0.40 V rising and 0.3945 V falling
TAPS = [("VPD", "PD_T", "191k", "10k"), ("VL", "VLS_T", "47.5k", "10k"), ("VL", "VLL_T", "78.7k 0.1%", "10k 0.1%"), ("VP", "VP_T", "487k", "10k"), ("VFP", "VFP_T", "137k", "10k"),
        ("VCLAMP", "VCL_HI", "137k", "10k"), ("VCLAMP", "VCL_LO", "107k", "10k")]

# --- guard, iCE40UP5K-SG48 pin -> net. It starts from its own flash on pins 14 to 17, which no other chip can reach
GUARD_NETS = ["S_SCK", "S_MOSI", "GUARD_SS_N", "GUARD_Q", "ID_LOAD_N", "ID_CK", "ID_Q", "PWR_OK", "RAILS_OK", "PD_OK", "VL_SOURCE_OK", "VL_LOW_OK", "VCCIO_LIVE", "V5SW_LIVE_N",
              "HV_LIVE_N", "SUP_FLT_N", "HV_FLT_N", "FF_N", "WINDOW_OK", "X_ARM", "X_ARM_CLK", "GO", "RCLK_SIG", "PWR_RCLK", "PWR_EN_N", "VCCIO_EN", "V5SW_EN", "HV_EN", "LOCK", "RCLK_SIG_G",
              "OUT_EN", "OUT_EN_N"]
_guard = [2, 3, 4, 6, 9, 10, 11, 12, 13, 18, 19, 20, 21, 23, 25, 26, 27, 28, 31, 32, 34, 35, 36, 37, 38, 42, 43, 44, 45, 46, 47, 48]
GUARD = dict(zip(_guard, GUARD_NETS))
if (HERE / "pins.json").is_file() and "GUARD" in _best:
    _new = {int(k): v for k, v in _best["GUARD"].items()}
    assert sorted(_new.values()) == sorted(GUARD_NETS) and set(_new) <= set(_guard), "pins.json is out of date: GUARD"
    GUARD = _new
GUARD_FIXED = {7: "GUARD_CDONE", 8: "GUARD_CRESET", 14: "GF_DO", 15: "GF_SCK", 16: "GF_CS_N", 17: "GF_DI"}
FPGA_FIXED = {65: "FPGA_CDONE", 66: "FPGA_CRESET", 67: "S_MISO", 68: "S_MOSI", 70: "S_SCK", 71: "FPGA_SS"}


def pcf():
    """Pin constraints for the gateware. Port names follow the nets, with buses in brackets."""
    import re
    lines = ["# Written by hardware/next-board/generate.py. Do not edit"]
    for pin, net in sorted({**FPGA, **{k: v for k, v in FPGA_FIXED.items() if k >= 67}}.items(), key=lambda kv: kv[1]):
        m = re.fullmatch(r"(.*?)(\d)", net)
        lines.append(f"set_io {m[1].lower()}[{m[2]}] {pin}" if m else f"set_io {net.lower()} {pin}")
    return "\n".join(lines) + "\n"


def guard_pcf():
    return "\n".join(["# Written by hardware/next-board/generate.py. Do not edit", *(f"set_io {n.lower()} {p}" for p, n in sorted(GUARD.items(), key=lambda kv: kv[1]))]) + "\n"


def code(a):
    """An adapter's ID as a number: bit n is set if it grounds contact n. The order in the file does not matter."""
    return sum(1 << n for n in {int(c) for c in a["grounded"].split()})


def permits():
    """adapters.vh: what the guard allows each adapter, {known, 3.3 V only, VCC_HV, 5V_SW, VCC_IO}. No adapter is known too: outputs, but no supply."""
    out = ["// Written by hardware/next-board/generate.py from adapters.csv. Do not edit", "// {known, 3.3 V only, VCC_HV, 5V_SW, VCC_IO}. Bit n of a code is set if the adapter grounds contact n"]
    for side in ("fast", "wide"):
        mine = [x for x in adapters() if x["header"] in (side, "both")]
        out += [f"function [4:0] allowed_{side}(input [6:0] c);", "    case (c)", f"        7'h00: allowed_{side} = 5'b10000;        // No adapter fitted"]
        for x in mine:
            ok = {k: k in x["supplies"].split() and (k == "VCC_HV") == (side == "wide") for k in ("VCC_HV", "5V_SW", "VCC_IO")}
            out.append(f"        7'h{code(x):02x}: allowed_{side} = 5'b1{int(x['volts'] == '3.3')}{''.join(str(int(v)) for v in ok.values())};        // {x['adapter']}")
        out += [f"        default: allowed_{side} = 5'b00000;", "    endcase", "endfunction"]
    return "\n".join(out) + "\n"


def misplugs(columns, key, slack=4):
    """Ways to push a plug onto a header with one missing pin whose hole is blocked: both orientations and every offset of up to
    slack columns, which is more than the shroud's own play. The shroud rules out the other row. Returns what the blocked hole lets through."""
    bad = []
    block = ((key - 1) // 2, (key - 1) % 2)
    pins = {((k - 1) // 2, (k - 1) % 2) for k in range(1, 2 * columns + 1) if k != key}
    for turned in (False, True):
        for dc in range(-slack, slack + 1):
            hole = (columns - 1 - block[0], 1 - block[1]) if turned else block
            if (hole[0] + dc, hole[1]) not in pins and (turned or dc):
                bad.append((turned, dc))
    return bad


def check():
    """Problems in the tables above, as a list of strings."""
    bad = []
    for x in adapters():                                 # with its only contact lost, the guard would see no adapter and drop the limit
        if x["volts"] == "3.3" and len(x["grounded"].split()) < 3:
            bad.append(f"{x['adapter']}: a 3.3 V adapter needs three grounded contacts")
    for name, header, size in (("fast", FAST_HEADER, 50), ("wide", WIDE_HEADER, 20)):
        if len(header) != size:
            bad.append(f"{name} header has {len(header)} contacts, not {size}")
        key = header.index("KEY") + 1
        if header.count("KEY") != 1 or header[size - key] == "KEY":
            bad.append(f"{name} header can be plugged in backwards")
        if [x for x in header if x.startswith("ID")] != [f"ID{n}" for n in range(7)]:
            bad.append(f"{name} header lacks an ID contact")
    if sorted(x for x in FAST_HEADER if x in FAST) != sorted(FAST) or sorted(x for x in WIDE_HEADER if x in WIDE) != WIDE:
        bad.append("a pin is missing from its header or there twice")
    for i, x in enumerate(FAST_HEADER):                  # each fast signal touches ground within its own or the next pair of contacts
        if x in FAST and "GND" not in FAST_HEADER[max(0, i // 2 * 2 - 2):i // 2 * 2 + 4] + (["GND"] if x[:2] == "UI" and x[2:] in "4567" else []):
            bad.append(f"{x} has no ground next to it")
    if GENDER["fast"][0] == GENDER["wide"][0]:
        bad.append("an adapter for one header fits the other")
    for name, header in (("fast", FAST_HEADER), ("wide", WIDE_HEADER)):
        for turned, dc in misplugs(len(header) // 2, header.index("KEY") + 1):
            bad.append(f"{name} header takes a plug {'turned and ' if turned else ''}{dc} columns off")
    shared = {x for x in FAST_HEADER if x not in ("GND", "KEY") and x[:2] != "ID"} & set(WIDE_HEADER)
    if shared:
        bad.append(f"both headers carry {sorted(shared)}")
    codes = {}
    for a in adapters():
        g = [int(c) for c in a["grounded"].split()]
        if len(set(g)) != len(g) or not set(g) <= set(range(7)) or len(g) % 2 == 0:
            bad.append(f"{a['adapter']}: code {g} needs an odd number of grounded contacts")
        if code(a) in codes:
            bad.append(f"{a['adapter']} and {codes[code(a)]} share code {sorted(g)}")
        codes[code(a)] = a["adapter"]
        if set(a["supplies"].split()) - {"fast": {"VCC_IO", "5V_SW"}, "wide": {"VCC_HV"}, "both": {"VCC_IO", "5V_SW", "VCC_HV"}}[a["header"]]:
            bad.append(f"{a['adapter']}: a supply that its header does not carry")
    for a in adapters():                                 # one wrong contact must never turn one adapter into another
        for n in range(7):
            if code(a) ^ 1 << n in codes:
                bad.append(f"{a['adapter']}: contact {n} alone changes it into {codes[code(a) ^ 1 << n]}")
    return bad
