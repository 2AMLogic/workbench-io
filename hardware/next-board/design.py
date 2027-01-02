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
WIDE_HEADER = ["VCC_HV", "5V_SW", "GND", "VCC_IO", "W0", "GND", "W1", "GND", "W2", "GND", "W3", "KEY", "ID0", "ID1", "ID2", "ID3", "ID4", "ID5",
               "ID6", "GND"]
# Ports share the fast pins. Only one connector may be used at a time
PMOD = {1: "UIO0", 2: "UIO1", 3: "UIO2", 4: "UIO3", 7: "UIO4", 8: "UIO5", 9: "UIO6", 10: "UIO7"}
QWIIC = {3: "UIO3", 4: "UIO2"}                      # SDA, SCL
ARM = {2: "UIO4", 4: "UIO5", 6: "UI0", 8: "UO0", 10: "UO1"}   # SWDIO/TMS, SWCLK/TCK, SWO/TDO, TDI, nRESET

# Programs that need no adapter: they use a port on the board
PORTS = {"Pmod": "spi_mode0 spi_mode1 spi_mode2 spi_mode3 spi_mode0_burst3 i2s_tx", "Qwiic": "i2c_std i2c_fast i2c_std_sr i2c_std_sr_poll i2c_fast_sr i2c_fast_sr_poll",
         "Arm debug": "swd_probe jtag_probe", "RJ45": "eth_10bt_p eth_10bt_n"}


def adapters():
    """Rows of adapters.csv. The code is the list of grounded ID contacts."""
    with open(HERE / "adapters.csv", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


# --- main controller, RP2350B GPIO -> net
CONTROLLER = {**{n: f"UO{n}_MON" for n in N8}, **{8 + n: f"C_UI{n}" for n in N8},
              16: "RST_N", 17: "PPEN0_N", 18: "SEL_RST_N", 19: "SEL_INC", 20: "OE_UI_N", 21: "C_CLK", 22: "ARM", 23: "ARM_CLK",
              **{24 + n: f"HOLD{n}" for n in N8}, 32: "HOST_WDI", 33: "ISO_PWR_EN", 34: "OUT_EN_H", 35: "PPEN1_N",
              36: "H_MISO", 37: "H_CS_N", 38: "H_SCK", 39: "H_MOSI", 40: "CC1_SENSE", 41: "CC2_SENSE", **{40 + n: f"PPEN{n}_N" for n in range(2, 8)}}

# --- isolators: (part, [computer -> target], [target -> computer]). Names without suffix H are on the computer side
TO_IO = [f"UO{n}" for n in N8] + [f"US{n}" for n in N8] + ["H_SCK", "H_CS_N"]
TO_HOST = [f"X_UR{n}" for n in N8] + [f"X_UI{n}" for n in N8] + ["X_MISO", None]

# --- I/O controller, STM32G0B1RET6 (LQFP64) pin -> net
IO_MCU = {1: "MCU_OK", 2: "OUT_EN", 3: "OUT_OK_B", 4: "VP_EN", 5: "VN_EN", 6: "+3V3", 7: "+3V3", 8: "+3V3", 9: "GND", 10: "LED_ARM", 11: "LED_FAULT",
          12: "IO_NRST", 13: "MUX_A0", 14: "MUX_A1", 15: "MUX_A2", 16: "PD_INT_N", 17: "SURVEY0", 18: "SURVEY1", 19: "SURVEY2", 20: "RAIL_ADC",
          21: "VL_DAC", 22: "VWH_DAC", 23: "W0_DIV", 24: "W1_DIV", 25: "PD_FAULT", 26: "PWR_ARM", 27: "W2_DIV", 28: "W3_DIV", 29: "VREF_ADC",
          30: "LED_PD", 31: "PG_5V", 32: "FPGA_SS", 33: "S_SCK", 34: "S_MISO", 35: "S_MOSI", 36: "FPGA_CLK", 37: "VREF_A1", 38: "FPGA_CRESET",
          39: "FPGA_CDONE", 40: "FF_WIDE_N", 41: "PD_SAFE_N", 42: None, 43: None, 44: None, 45: "IO_SWDIO", 46: "IO_SWCLK", 47: "X_CS_N", 48: "RCLK_SIG",
          49: "RCLK_PWR", 50: "ID_LOAD_N", 51: "ID_Q", 52: None, 53: "VCCIO_FLT_N", 54: "V5SW_FLT_N", 55: "HV_FLT_N", 56: "FF_FAST_N",
          57: "X_SCK", 58: "X_MISO", 59: "X_MOSI", 60: "PD_SCL", 61: "PD_SDA", 62: "VTH_PWM", 63: "VREF_A0", 64: "IO_WDI"}

# --- setting latches. Each chain starts at the data input. Power bits need PWR_EN, signal bits need OUT_EN
POWER_BITS = ["VL_EN", "VCCIO_EN", "V5SW_EN", "HV_EN", "HV_24", "VWH_EN", "VWL_NEG", None]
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
    pins.update(zip(reversed(_north), rest + ["OUT_EN", "TRIP", "ALT_REF"] + wide))
    assert len(rest) + 3 + len(wide) <= len(_north)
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
FPGA_FIXED = {65: "FPGA_CDONE", 66: "FPGA_CRESET", 67: "S_MISO", 68: "S_MOSI", 70: "S_SCK", 71: "FPGA_SS"}


def pcf():
    """Pin constraints for the gateware. Port names follow the nets, with buses in brackets."""
    import re
    lines = ["# Written by hardware/next-board/generate.py. Do not edit"]
    for pin, net in sorted({**FPGA, **{k: v for k, v in FPGA_FIXED.items() if k >= 67}}.items(), key=lambda kv: kv[1]):
        m = re.fullmatch(r"(.*?)(\d)", net)
        lines.append(f"set_io {m[1].lower()}[{m[2]}] {pin}" if m else f"set_io {net.lower()} {pin}")
    return "\n".join(lines) + "\n"


def check():
    """Problems in the tables above, as a list of strings."""
    bad = []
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
    codes = {}
    for a in adapters():
        g = tuple(int(c) for c in a["grounded"].split())
        if len(set(g)) != len(g) or not set(g) <= set(range(7)) or len(g) % 2 == 0:
            bad.append(f"{a['adapter']}: code {g} needs an odd number of grounded contacts")
        if g in codes:
            bad.append(f"{a['adapter']} and {codes[g]} share code {g}")
        codes[g] = a["adapter"]
    for a in adapters():                                 # one wrong contact must never turn one adapter into another
        g = set(int(c) for c in a["grounded"].split())
        for n in range(7):
            if tuple(sorted(g ^ {n})) in codes:
                bad.append(f"{a['adapter']}: contact {n} alone changes it into {codes[tuple(sorted(g ^ {n}))]}")
    return bad
