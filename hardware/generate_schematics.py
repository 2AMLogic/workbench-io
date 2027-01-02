#!/usr/bin/env python3
"""Write the KiCad schematics of the main board and the Icepi Zero adapter.

  generate_schematics.py           write the files
  generate_schematics.py --check   fail if a committed file is out of date

Parts and limits: docs/parts.md. Contacts: hardware/daughterboard/contacts.csv. check_safety.py tests the result.
"""
import csv, os, sys, tempfile, filecmp

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "lib"))
from kisch import Library, Sheet, box_symbol, uid  # noqa: E402

TI = "https://www.ti.com/lit/ds/symlink/"
R0402, R1206 = "Resistor_SMD:R_0402_1005Metric", "Resistor_SMD:R_1206_3216Metric"
C0402, C0603, C0805 = ("Capacitor_SMD:C_0402_1005Metric",
                              "Capacitor_SMD:C_0603_1608Metric", "Capacitor_SMD:C_0805_2012Metric")
CONTACTS = list(csv.DictReader(open(f"{HERE}/daughterboard/contacts.csv")))


def symbols():
    """Symbols KiCad does not ship, or ships with pin types that hide open-drain outputs."""
    I, O, OC, P, B, X = "input", "output", "open_collector", "power_in", "bidirectional", "passive"
    s = [
        box_symbol("SN74LVC1G38", "U", [("1", "A", I), ("2", "B", I), None, ("5", "VCC", P)], [("4", "Y", OC), None, None, ("3", "GND", P)],
                   footprint="Package_TO_SOT_SMD:SOT-23-5", datasheet=TI + "sn74lvc1g38.pdf", desc="NAND gate, open-drain output"),
        box_symbol("SN74LVC07A", "U", [("1", "1A", I), ("3", "2A", I), ("5", "3A", I), ("9", "4A", I), ("11", "5A", I), ("13", "6A", I), None, ("14", "VCC", P)],
                   [("2", "1Y", OC), ("4", "2Y", OC), ("6", "3Y", OC), ("8", "4Y", OC), ("10", "5Y", OC), ("12", "6Y", OC), None, ("7", "GND", P)],
                   footprint="Package_SO:TSSOP-14_4.4x5mm_P0.65mm", datasheet=TI + "sn74lvc07a.pdf", desc="Six buffers, open-drain outputs"),
        box_symbol("SN74LVC1G74", "U", [("1", "CLK", I), ("2", "D", I), ("7", "~{PRE}", I), ("6", "~{CLR}", I), None, ("8", "VCC", P)],
                   [("5", "Q", O), ("3", "~{Q}", O), None, None, None, ("4", "GND", P)],
                   footprint="Package_SO:VSSOP-8_2.3x2mm_P0.5mm", datasheet=TI + "sn74lvc1g74.pdf", desc="D flip-flop with clear and preset"),
        box_symbol("TLV6700", "U", [("3", "INA+", I), ("4", "INB-", I), None, ("5", "VDD", P)], [("1", "OUTA", OC), ("6", "OUTB", OC), None, ("2", "GND", P)],
                   footprint="Package_TO_SOT_SMD:SOT-23-6", datasheet=TI + "tlv6700.pdf", desc="Window comparator, 0.4 V reference, open-drain outputs"),
        box_symbol("TMUX1511", "U", [("2", "S1", X), ("5", "S2", X), ("9", "S3", X), ("12", "S4", X), ("1", "SEL1", I), ("4", "SEL2", I), ("10", "SEL3", I),
                                     ("13", "SEL4", I), None, ("14", "VDD", P)],
                   [("3", "D1", X), ("6", "D2", X), ("8", "D3", X), ("11", "D4", X), None, None, None, None, None, ("7", "GND", P)],
                   footprint="Package_SO:TSSOP-14_4.4x5mm_P0.65mm", datasheet=TI + "tmux1511.pdf", desc="Four switches, off when SEL is low"),
        box_symbol("TPS3808", "U", [("5", "SENSE", I), ("3", "~{MR}", I), ("4", "CT", X), None, ("6", "VDD", P)], [("1", "~{RESET}", OC), None, None, ("2", "GND", P)],
                   footprint="Package_TO_SOT_SMD:SOT-23-6", datasheet=TI + "tps3808.pdf", desc="Supply supervisor, open-drain reset"),
        box_symbol("PCA9306", "U", [("3", "SCL1", B), ("4", "SDA1", B), None, ("2", "VREF1", X)], [("6", "SCL2", B), ("5", "SDA2", B), ("8", "EN", I), ("7", "VREF2", X), None, ("1", "GND", P)],
                   footprint="Package_SO:VSSOP-8_2.3x2mm_P0.5mm", datasheet=TI + "pca9306.pdf", desc="Two-line pass switch for open-drain buses. Reference pins drawn as passive"),
        box_symbol("SN74AUP2G17", "U", [("1", "1A", I), ("3", "2A", I), None, ("5", "VCC", P)], [("6", "1Y", O), ("4", "2Y", O), None, ("2", "GND", P)],
                   footprint="Package_TO_SOT_SMD:SOT-363_SC-70-6", datasheet=TI + "sn74aup2g17.pdf", desc="Two Schmitt-trigger buffers, 1.5 pF inputs"),
        box_symbol("SN74LVC3G17", "U", [("1", "1A", I), ("3", "2A", I), ("6", "3A", I), None, ("8", "VCC", P)],
                   [("7", "1Y", O), ("5", "2Y", O), ("2", "3Y", O), None, ("4", "GND", P)],
                   footprint="Package_SO:VSSOP-8_2.3x2mm_P0.5mm", datasheet=TI + "sn74lvc3g17.pdf", desc="Three Schmitt-trigger buffers"),
        box_symbol("SN74CB3Q3125", "U", [("2", "1A", X), ("5", "2A", X), ("9", "3A", X), ("12", "4A", X), ("1", "1~{OE}", I), ("4", "2~{OE}", I), ("10", "3~{OE}", I),
                                         ("13", "4~{OE}", I), None, ("14", "VCC", P)],
                   [("3", "1B", X), ("6", "2B", X), ("8", "3B", X), ("11", "4B", X), None, None, None, None, None, ("7", "GND", P)],
                   footprint="Package_SO:TSSOP-14_4.4x5mm_P0.65mm", datasheet=TI + "sn74cb3q3125.pdf", desc="Four switches, off when OE is high. I/O pins take 5.5 V at any supply"),
    ]
    # The I2C pull-up interlocks (docs/i2c-pullups.md): every pin of each gate package on one body
    s += [gate_symbol("SN74LV21A", [("1", "1A"), ("2", "1B"), ("4", "1C"), ("5", "1D"), ("9", "2A"), ("10", "2B"), ("12", "2C"), ("13", "2D")],
                      [("6", "1Y"), ("8", "2Y")], (3, 11), "sn74lv21a.pdf", "Dual 4-input positive-AND gate"),
          gate_symbol("SN74LVC11", [("1", "1A"), ("2", "1B"), ("13", "1C"), ("3", "2A"), ("4", "2B"), ("5", "2C"), ("9", "3A"), ("10", "3B"), ("11", "3C")],
                      [("12", "1Y"), ("6", "2Y"), ("8", "3Y")], (), "sn74lvc11a.pdf", "Triple 3-input positive-AND gate"),
          gate_symbol("SN74LVC08", [("1", "1A"), ("2", "1B"), ("4", "2A"), ("5", "2B"), ("9", "3A"), ("10", "3B"), ("12", "4A"), ("13", "4B")],
                      [("3", "1Y"), ("6", "2Y"), ("8", "3Y"), ("11", "4Y")], (), "sn74lvc08a.pdf", "Quad 2-input positive-AND gate"),
          gate_symbol("SN74LVC00", [("1", "1A"), ("2", "1B"), ("4", "2A"), ("5", "2B"), ("9", "3A"), ("10", "3B"), ("12", "4A"), ("13", "4B")],
                      [("3", "1Y"), ("6", "2Y"), ("8", "3Y"), ("11", "4Y")], (), "sn74lvc00a.pdf", "Quad 2-input positive-NAND gate"),
          gate_symbol("SN74LVC02", [("2", "1A"), ("3", "1B"), ("5", "2A"), ("6", "2B"), ("8", "3A"), ("9", "3B"), ("11", "4A"), ("12", "4B")],
                      [("1", "1Y"), ("4", "2Y"), ("10", "3Y"), ("13", "4Y")], (), "sn74lvc02a.pdf", "Quad 2-input positive-NOR gate"),
          gate_symbol("SN74LVC04", [("1", "1A"), ("3", "2A"), ("5", "3A"), ("9", "4A"), ("11", "5A"), ("13", "6A")],
                      [("2", "1Y"), ("4", "2Y"), ("6", "3Y"), ("8", "4Y"), ("10", "5Y"), ("12", "6Y")], (), "sn74lvc04a.pdf", "Hex inverter"),
          box_symbol("TCA9539", "U", [("4", "P00", B), ("5", "P01", B), ("6", "P02", B), ("7", "P03", B), ("8", "P04", B), ("9", "P05", B), ("10", "P06", B), ("11", "P07", B), None,
                                      ("21", "A0", I), ("2", "A1", I), ("3", "~{RESET}", I), ("24", "VCC", P)],
                     [("13", "P10", B), ("14", "P11", B), ("15", "P12", B), ("16", "P13", B), ("17", "P14", B), ("18", "P15", B), ("19", "P16", B), ("20", "P17", B), None,
                      ("22", "SCL", I), ("23", "SDA", B), ("1", "~{INT}", OC), ("12", "GND", P)],
                     footprint="Package_SO:TSSOP-24_4.4x7.8mm_P0.65mm", datasheet=TI + "tca9539.pdf",
                     desc="16-bit I2C I/O expander with interrupt and reset. Port bits are requests only"),
          # SOT-23 has the anode on 1 and the cathode on 3. Device:D would put the cathode on 1 and leave pad 3 open
          box_symbol("BAT54", "D", [("1", "A", X), ("2", "NC", "no_connect")], [("3", "K", X), None], footprint="Package_TO_SOT_SMD:SOT-23",
                     datasheet="https://www.diodes.com/datasheet/download/BAT54.pdf", desc="Schottky diode, SOT-23")]
    half = [(c["contact"], c["signal"], "no_connect" if c["signal"] == "KEY" else "passive") for c in CONTACTS]
    s.append(box_symbol("Emulator_Daughterboard_Contacts", "J", half[:20], half[:19:-1],
                        footprint="emulator_daughterboard:Emulator_Daughterboard_Edge", desc="Daughterboard edge contacts, drawn as passive for an adapter"))
    return '(kicad_symbol_lib (version 20241209) (generator "generate_py")\n' + "\n".join(s) + "\n)\n"


# Order codes for both boards. Keep the schematic values independent of package and packing suffixes.
# The higher-power PA2 and CRCW-HP parts cover line shorts. See docs/parts.md for the ratings and DC bias checks.
RESISTORS = {
    "27": "ERJ2RKF27R0X", "33": "ERJ2RKF33R0X", "100": "ERJPA2F1000X", "120": "ERJ2RKF1200X",
    "150": "ERJ2RKF1500X", "220": "ERJPA2F2200X", "221": "CRCW0402221RFKEDHP", "330": "ERJPA2F3300X",
    "470": "ERJ2RKF4700X", "560": "ERJ2RKF5600X", "1k": "ERJ2RKF1001X", "2.2k": "ERJ2RKF2201X",
    "4.7k": "ERJ2RKF4701X", "5.1k": "ERJ2RKF5101X", "5.6k": "ERJ2RKF5601X",
    "8.2k": "ERJ2RKF8201X", "10k": "ERJ2RKF1002X", "22k": "ERJ2RKF2202X", "47k": "ERJ2RKF4702X",
    "100k": "ERJ2RKF1003X", "200k": "ERJ2RKF2003X", "82k": "ERJ2RKF8202X",
}
PRECISION_RESISTORS = {
    "2.49k": "RT0402BRD072K49L",
    "10k": "RT0402BRD0710KL", "22.1k": "RT0402BRD0722K1L", "31.6k": "RT0402BRD0731K6L",
    "102k": "RT0402BRD07102KL", "124k": "ARG02BTC1243",
    # The I2C branch (docs/i2c-pullups.md): the two pulls, the two test loads, the sense dividers and the B-side bleed
    "2.32k": "RT0402BRD072K32L", "1.82k": "RT0402BRD071K82L", "2.21k": "RT0402BRD072K21L", "8.2k": "RT0402BRD078K2L",
    "49.9k": "RT0402BRD0749K9L", "24.9k": "RT0402BRD0724K9L", "82k": "RT0402BRD0782KL",
}
CAPACITORS = {
    "15pF": (C0402, "CL05C150JB5NNNC"), "100pF": (C0402, "CL05C101JB5NNNC"), "220pF": (C0402, "CL05C221JB5NNNC"),
    "1nF": (C0402, "CL05B102KB5NNNC"), "100nF": (C0402, "CL05B104KO5NNNC"), "150nF": (C0402, "GRM155R71C154KA12D"),
    "1uF": (C0402, "CL05A105KA5NQNC"), "4.7uF": (C0603, "CL10A475KO8NNNC"), "10uF": (C0805, "CL21A106KAYNNNE"),
}
ICS = {
    "RP2350B": "SC1510-A4", "USBLC6-2SC6": "USBLC6-2SC6", "AP7361C-33E": "AP7361C-33E-13", "W25Q32JVSS": "W25Q32JVSSIQ",
    "TLV6700DDC": "TLV6700DDCR", "SN74LVC07APW": "SN74LVC07APWR", "SN74LVC1G38DBV": "SN74LVC1G38DBVR",
    "SN74LVC1G17DBV": "SN74LVC1G17DBVT", "SN74LVC1G74DCU": "SN74LVC1G74DCUR", "SN74LV4T125PW": "SN74LV4T125PWR",
    "PCA9306DCU": "PCA9306DCUR", "TLV9062IDR": "TLV9062IDR", "DAC80502DRX": "DAC80502DRXR", "TMUX1511PW": "TMUX1511PWR",
    "TPD4E05U06DQA": "TPD4E05U06DQAR", "TPS3808G33DBV": "TPS3808G33DBVR", "STM32C031C6T6": "STM32C031C6T6",
    "SN74AUP2G17DCK": "SN74AUP2G17DCKR", "SN74CB3Q3125PW": "SN74CB3Q3125PWR", "SN74LVC3G17DCU": "SN74LVC3G17DCUR",
    # The I2C branch
    "TPS3808G50DBV": "TPS3808G50DBVR", "TCA9517ADGKR": "TCA9517ADGKR", "ADS1115IDGSR": "ADS1115IDGSR", "TCA9539PWR": "TCA9539PWR",
    "SN74LV21APWR": "SN74LV21APWR", "SN74LVC11APWR": "SN74LVC11APWR", "SN74LVC08APWR": "SN74LVC08APWR", "SN74LVC00APWR": "SN74LVC00APWR",
    "SN74LVC02APWR": "SN74LVC02APWR", "SN74LVC04APWR": "SN74LVC04APWR",
}
RELAY = "G6K-2F DC5"                           # Omron, two change-over contacts, 5 V coil (K106-E1-11 pp2-3,6)
HEADER2, HEADER3 = "TSW-102-07-G-S", "TSW-103-07-G-S"



def gate_symbol(name, inputs, outputs, spare, datasheet, desc):
    """A quad, triple or dual LVC gate package as one box: inputs down the left with VCC, outputs up the right with GND.

    inputs and outputs are (number, name) in datasheet order. spare are the package's unconnected pins.
    """
    I, O, P, X = "input", "output", "power_in", "passive"
    left = [(n, a, I) for n, a in inputs] + [None] * (len(outputs) + len(spare) + 1 - len(inputs)) + [("14", "VCC", P)]
    right = [(n, y, O) for n, y in outputs] + [(str(n), "NC", X) for n in spare] + [None] * (len(left) - len(outputs) - len(spare) - 1) + [("7", "GND", P)]
    assert len(left) == len(right), (name, left, right)
    return box_symbol(name, "U", left, right, footprint="Package_SO:TSSOP-14_4.4x5mm_P0.65mm", datasheet=TI + datasheet, desc=desc)


class Board:
    def __init__(self, project, lib):
        self.project, self.lib, self.count, self.sheets = project, lib, {}, []

    def ref(self, p):
        self.count[p] = self.count.get(p, 0) + 1
        return f"{p}{self.count[p]}"

    def sheet(self, name, title, note="", paper=(420, 297)):
        s = Sheet(self.project, self.lib, name, title, paper, note)
        root = uid(self.project, self.project)
        s.path = f"/{root}" if name == self.project else f"/{root}/{uid(self.project, 'sheet', name)}"
        self.sheets.append(s)
        self.s = s
        return s

    def r(self, a, b, value, ref=None, **fields):
        parts = RESISTORS
        if fields.get("Tolerance") == "0.1%":
            parts = PRECISION_RESISTORS          # 8.2k and 82k exist in both tables, so the tolerance names the part
            fields.setdefault("Tolerance", "0.1%")
        self.s.two(ref or self.ref("R"), "Device:R", a, b, value, R0402, {**fields, "MPN": parts[value]})

    def c(self, a, value, b="GND", ref=None):
        fp, mpn = CAPACITORS[value]
        self.s.two(ref or self.ref("C"), "Device:C", a, b, value, fp, {"MPN": mpn})

    def pull(self, net, rail="GND", value="8.2k"):
        self.r(net, rail, value)

    def led(self, ref, cathode, anode, name, part):
        self.s.two(ref, "Device:LED", cathode, anode, name, "LED_SMD:LED_0603_1608Metric", {"MPN": part})

    def u(self, lib_id, nets, value, ref=None, **k):
        ref = ref or self.ref("U")
        self.s.part(ref, lib_id, nets, value, fields={"MPN": ICS[value]}, **k)
        return ref


MONITOR = [f"UO{n}" for n in range(8)] + ["UIO7"]   # the emulator's result byte and its strobe
CTRL = {  # RP2350B GPIO -> net. MONITOR needs neighbouring pins below 40, C_CLK a clock output, VT_SENSE an analogue input
    **{i: f"{s}_MON" for i, s in enumerate(MONITOR)}, **{9 + i: f"C_UI{i}" for i in range(8)},
    17: "RST_N", 18: "ENA", 19: "SEL_RST_N", 20: "SEL_INC", 21: "C_CLK", 22: "DAC_CS_N", 23: "DAC_SCK", 24: "DAC_SDI", 25: "SEL_AN", 26: "SWD_PU",
    **{27 + i: f"SEL_{s}" for i, s in enumerate(["UIO0", "UIO1", "UIO2", "UIO3", "UIO47", "UO0", "UO1", "UO2"])},
    # GPIO31 and GPIO35 are the private sensing bus (ADS1115 and TCA9539). SEL_UIO47 and RXOE_UIO47 moved to the expander
    **{35 + i: f"RXOE_{s}" for i, s in enumerate([None, "UIO3", "UIO2", "UIO1", "UIO0", "UI"]) if s},
    31: "I2C_SCL", 35: "I2C_SDA", 41: "SEL_TW", 42: "OUT_EN", 43: "OUT_OK", 44: "VT_SENSE", 45: "LED_STATUS", 46: "ARM", 47: "ARM_CLK"}
GROUP = {f"UIO{n}": "UIO47" for n in range(4, 8)}   # these four lines are switched together
# GPIO40-47 are the RP2350B's analogue pads, rated to IOVDD + 0.5 V only: nothing powered from outside this board may reach them
SEND = [f"UIO{n}" for n in range(8)] + ["UO0", "UO1", "UO2"]
RECV = [f"UIO{n}" for n in range(8)] + ["UI1", "UI2", "UI4"]
# The lights that the light microcontroller drives, row by row. Each row is one FET, each column one 150 ohm resistor
LIGHTS = [[f"UIO{n}" for n in range(8)], [f"UO{n}" for n in range(8)], ["I2C", "SPI", "SWD", "JTAG", "UART", "BUSY", "PASS", "FAIL"]]
COLOUR = {"PASS": "APT1608LZGCK", "FAIL": "APT1608LSECK/J3-PRV"}      # green and red. The other lights are blue
BLUE, GREEN, AMBER = "APT1608LVBC/D", "APT1608LZGCK", "APT1608SYCK"
# Test headers: reference -> (label, source net, series resistor). The source of a safety net is a buffer's output
HEADERS = {"J7": ("+5V", "+5V", "10k"), "J8": ("+3V3", "+3V3", "10k"), "J9": ("DVDD", "DVDD", "10k"), "J10": ("VT", "VT", "100k"), "J11": ("CLK", "CLK", "1k"),
           "J12": ("RST_N", "RST_N_LIGHT", "1k"), "J13": ("OUT_OK", "OUT_OK_LIGHT", "1k"), "J14": ("OUT_EN", "OUT_EN_LIGHT", "1k"),
           "J15": ("UIO0", "UIO0_SENSE", "100"), "J16": ("UIO1", "UIO1_SENSE", "100"), "J17": ("UIO2", "UIO2_SENSE", "1k"), "J18": ("UIO3", "UIO3_SENSE", "1k"),
           "J19": ("UIO7", "UIO7", "1k"), "J20": ("UO0", "UO0", "1k"), "J21": ("AN1", "BUF_A", "100k")}
LIGHT_PINS = {  # STM32C031C6T6 (LQFP48) pin -> net. The sixteen lines use EXTI numbers 0 to 15, one each, so no short pulse is missed
    "6": "+3V3", "5": "+3V3", "7": "GND", "10": "LIGHT_NRST", "14": "UO3_RX", "38": "UO0_MON", "39": "UO1_MON", "40": "UO2_MON", "43": "UO4_MON", "44": "UO5_MON",
    "17": "UO6_MON", "18": "UO7_MON", "47": "UIO7_MON", "24": "UIO0_SENSE", "25": "UIO1_SENSE", "26": "UIO2_SENSE", "27": "UIO3_SENSE", "33": "UIO4_SENSE",
    "48": "UIO5_SENSE", "22": "UIO6_SENSE", "13": "COL0", "15": "COL1", "16": "COL2", "45": "COL3", "46": "COL4", "19": "COL5", "20": "COL6", "21": "COL7",
    "23": "ROW0_G", "28": "ROW1_G", "31": "ROW2_G", "29": "PRAC_SCL", "32": "PRAC_SDA", "35": "LIGHT_SWDIO", "36": "LIGHT_SWCLK", "30": "PRAC_OFF"}
BUF = "74xx:SN74LV4T125"
GATES = [("2", "1", "3"), ("5", "4", "6"), ("9", "10", "8"), ("12", "13", "11")]
TSSOP14 = "Package_SO:TSSOP-14_4.4x5mm_P0.65mm"


def main_board(lib):
    b = Board("main-board", lib)
    b.count["U"] = 1                              # U1 is the controller
    root = b.sheet("main-board", "workbench-io main board", "Sheets are joined by global labels", (297, 210))
    root.text("Protocol driver main board. Parts and limits: docs/parts.md. Safety trace: docs/schematics.md.", 25.4, 40)

    # --- power and USB
    s = b.sheet("power", "Power and USB-C")
    s.heading("USB-C")
    cc = {"A5": "CC1", "B5": "CC2", "A6": "USB_DP_C", "B6": "USB_DP_C", "A7": "USB_DM_C", "B7": "USB_DM_C", "A8": None, "B8": None, "SH": "GND"}
    s.part("J1", "Connector:USB_C_Receptacle_USB2.0_16P", {**cc, **{p: "VBUS" for p in ("A4", "A9", "B4", "B9")}, **{p: "GND" for p in ("A1", "A12", "B1", "B12")}},
           "USB4105-GF-A", footprint="Connector_USB:USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal", fields={"MPN": "USB4105-GF-A"})
    b.r("CC1", "GND", "5.1k"); b.r("CC2", "GND", "5.1k")
    b.u("Power_Protection:USBLC6-2SC6", {"1": "USB_DP_C", "6": "USB_DP", "3": "USB_DM_C", "4": "USB_DM", "2": "GND", "5": "VBUS"}, "USBLC6-2SC6")
    s.column()
    s.heading("5 V and 3.3 V")
    s.two("F1", "Device:Polyfuse", "VBUS", "+5V", "0.75 A hold, 6 V", "Fuse:Fuse_1206_3216Metric", fields={"MPN": "MF-NSMF075-2"})
    b.c("+5V", "10uF"); b.c("+5V", "100nF")
    b.u("Regulator_Linear:AP7361C-33E", {"1": "+5V", "2": "GND", "3": "+3V3"}, "AP7361C-33E")
    b.c("+3V3", "10uF"); b.c("+3V3", "10uF"); b.c("+3V3", "100nF")
    s.heading("Target voltage, input only")
    s.two("F2", "Device:Polyfuse", "T_VT", "VT", "0.1 A hold, 6 V", "Fuse:Fuse_1206_3216Metric", fields={"MPN": "NANOASMDCH010F-2"})
    b.c("VT", "1uF")
    b.r("VT", "GND", "10k")          # keeps leakage from lifting VT when no target is attached
    b.r("VT", "VT_DIV", "100k"); b.r("VT_DIV", "GND", "100k"); b.c("VT_SENSE", "100nF")
    s.heading("Cuts the measurement off while 3.3 V is down")
    b.u("workbench_io:TMUX1511", {"2": "VT_DIV", "3": "VT_SENSE", "1": "+3V3", "4": "+3V3", "10": "+3V3", "13": "+3V3", "5": "T_DIV", "6": "ADC_T", "9": "SCL_DIV",
                                   "8": "ADC_SCL", "12": "SDA_DIV", "11": "ADC_SDA", "14": "+3V3", "7": "GND"}, "TMUX1511PW", ref="U39")
    b.c("+3V3", "100nF")
    s.column()
    s.heading("Power markers for the rule check")
    for n in ("+5V", "GND", "VT", "DVDD", "VREG_AVDD"):
        s.flag(n)

    # --- controller
    s = b.sheet("controller", "Controller")
    s.heading("RP2350B")
    pins = lib.get("MCU_RaspberryPi:RP2350B")["pins"]
    text = lib.get("MCU_RaspberryPi:RP2350B")["block"]
    import re
    names = dict((n, m) for m, n in re.findall(r'\(name "([^"]*)".*?\(number "([^"]*)"', text, re.S))
    fixed = {"DVDD": "DVDD", "IOVDD": "+3V3", "VREG_AVDD": "VREG_AVDD", "VREG_PGND": "GND", "USB_OTP_VDD": "+3V3", "QSPI_IOVDD": "+3V3", "XIN": "XIN", "XOUT": "XOUT",
             "SWCLK": "RP_SWCLK", "SWDIO": "RP_SWDIO", "RUN": "RP_RUN", "ADC_AVDD": "+3V3", "VREG_LX": "VREG_LX", "VREG_VIN": "+3V3", "VREG_FB": "DVDD", "USB_DM": "RP_DM",
             "USB_DP": "RP_DP", "QSPI_SD0": "QSPI_SD0", "QSPI_SD1": "QSPI_SD1", "QSPI_SD2": "QSPI_SD2", "QSPI_SD3": "QSPI_SD3", "QSPI_SCLK": "QSPI_SCLK", "~{QSPI_SS}": "QSPI_SS", "GND": "GND"}
    nets = {}
    for num in pins:
        m = re.match(r"GPIO(\d+)", names[num])
        nets[num] = CTRL[int(m[1])] if m else fixed[names[num]]
        if nets[num] in ("OUT_OK", "OUT_EN"):
            nets[num] += "_MCU"                          # behind 2.2k
    b.u("MCU_RaspberryPi:RP2350B", nets, "RP2350B", ref="U1", margin=25.4)
    s.column()
    s.heading("Core supply, as in the RP2350 hardware design guide")
    s.two("L1", "Device:L", "VREG_LX", "DVDD", "3.3uH", "Inductor_SMD:L_Abracon_AOTA-B201610S", {"MPN": "AOTA-B201610S3R3-101-T"})
    b.c("DVDD", "4.7uF"); b.c("+3V3", "4.7uF"); b.r("+3V3", "VREG_AVDD", "33"); b.c("VREG_AVDD", "4.7uF")
    for _ in range(3):
        b.c("DVDD", "100nF")
    for _ in range(11):
        b.c("+3V3", "100nF")
    s.column()
    s.heading("Flash")
    b.u("Memory_Flash:W25Q32JVSS", {"1": "QSPI_SS", "2": "QSPI_SD1", "3": "QSPI_SD2", "4": "GND", "5": "QSPI_SD0", "6": "QSPI_SCLK", "7": "QSPI_SD3", "8": "+3V3"}, "W25Q32JVSS")
    b.c("+3V3", "100nF"); b.r("+3V3", "QSPI_SS", "10k"); b.r("QSPI_SS", "BOOT", "1k")
    s.two("SW1", "Switch:SW_Push", "BOOT", "GND", "BOOT", "Button_Switch_SMD:SW_SPST_PTS810", fields={"MPN": "PTS810SJG250SMTRLFS"})
    b.r("+3V3", "RP_RUN", "10k")
    s.two("SW2", "Switch:SW_Push", "RP_RUN", "GND", "RESET", "Button_Switch_SMD:SW_SPST_PTS810", fields={"MPN": "PTS810SJG250SMTRLFS"})
    s.heading("Clock, USB and debug")
    s.part("Y1", "Device:Crystal_GND24", {"1": "XIN", "2": "GND", "3": "XTAL2", "4": "GND"}, "ABM8-272-T3 12 MHz", fields={"MPN": "ABM8-272-T3"}, footprint="Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm")
    b.r("XOUT", "XTAL2", "1k"); b.c("XIN", "15pF"); b.c("XTAL2", "15pF")
    b.r("RP_DP", "USB_DP", "27"); b.r("RP_DM", "USB_DM", "27")
    s.part("J5", "Connector_Generic:Conn_01x03", {"1": "RP_SWCLK", "2": "GND", "3": "RP_SWDIO"}, "Controller debug", footprint="Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical", fields={"MPN": HEADER3})
    s.column()
    s.heading("STATUS from the firmware, OUTPUTS ON from the latch")
    b.r("LED_STATUS", "LED1_A", "150"); b.led("D1", "GND", "LED1_A", "STATUS", BLUE)
    b.r("OUT_EN_LIGHT", "LED2_A", "560"); b.led("D2", "GND", "LED2_A", "OUTPUTS ON", AMBER)      # driven by U44, not by the latch

    # --- slot
    s = b.sheet("slot", "Emulator daughterboard slot")
    s.heading("Slot")
    s.part("J2", "emulator_daughterboard:Emulator_Daughterboard",
        {c["contact"]: None if c["signal"] == "KEY" else "+3V3" if c["signal"] == "3V3" else c["signal"] for c in CONTACTS}, "Emulator daughterboard", in_bom=False)
    b.c("+3V3", "10uF"); b.c("+3V3", "100nF")
    s.column()
    s.heading("Controller to emulator")
    b.r("C_CLK", "CLK", "33")
    for i in range(8):
        b.r(f"C_UI{i}", f"UI{i}", "1k" if i in (1, 2, 4) else "100")
    b.r("UO0", "UO0_MON", "470")
    b.r("SWD_PU", "UIO3", "5.6k"); b.r("PU_E2", "UIO2", "2.2k"); b.r("PU_E3", "UIO3", "2.2k")
    s.heading("Pull-up diodes: the Icepi Zero cannot power 3.3 V")
    s.part("D4", "Diode:BAT54A", {"1": "PU_E2", "2": "PU_E3", "3": "+3V3"}, "BAT54A", fields={"MPN": "BAT54A-7-F"})
    s.heading("Results from the emulator, with the strobe on UIO7")
    for k, n in enumerate(MONITOR[1:]):
        b.r(n, f"{n}_MON", "470", ref=f"R{134 + k}")
    s.column()
    s.heading("Defaults: emulator in reset, lines not floating")
    for n in ("RST_N", "ENA", "SEL_RST_N", "SEL_INC", "UI7"):
        b.pull(n)
    for n in ("UIO0", "UIO1", "UIO4", "UIO5", "UIO6", "UIO7", "UO0", "UO1", "UO2"):
        b.pull(n, value="4.7k" if n == "UIO7" else "100k")   # GPIO8 sees the strobe pull-down through 470 ohms

    # --- lock-out
    s = b.sheet("lockout", "Output lock-out")
    s.heading("Target voltage window: about 1.66 to 5.36 V")
    b.r("VT", "UV_IN", "31.6k", Tolerance="0.1%"); b.r("UV_IN", "GND", "10k", Tolerance="0.1%"); b.c("UV_IN", "1nF")
    b.r("VT", "OV_IN", "124k", Tolerance="0.1%"); b.r("OV_IN", "GND", "10k", Tolerance="0.1%"); b.c("OV_IN", "1nF")
    b.u("workbench_io:TLV6700", {"3": "UV_IN", "4": "OV_IN", "5": "+3V3", "2": "GND", "1": "OUT_OK", "6": "OUT_OK"}, "TLV6700DDC")
    b.c("+3V3", "100nF")
    s.column()
    s.heading("OUT_OK: any one of these pulls it low")
    b.r("+3V3", "OUT_OK", "4.7k")
    b.u("workbench_io:SN74LVC07A", {"1": "ARM", "2": "OUT_OK", "3": "RST_N", "4": "OUT_OK", "5": "RUN_OK", "6": "OUT_OK", "9": "STANDIN_RST_N", "8": "OUT_OK",
                                    "11": "OUT_EN", "10": "TW_EN", "13": "TW_SEL", "12": "TW_EN", "14": "+3V3", "7": "GND"}, "SN74LVC07APW")
    b.c("+3V3", "100nF")
    b.u("workbench_io:SN74LVC1G38", {"1": "UI7", "2": "UI7", "4": "OUT_OK", "5": "+3V3", "3": "GND"}, "SN74LVC1G38DBV")
    b.c("+3V3", "100nF")
    b.pull("ARM"); b.pull("ARM_CLK"); b.pull("SEL_TW")
    # The controller only reads these two. If its firmware drives them high by mistake, U5 and U9 still win
    b.r("OUT_OK_MCU", "OUT_OK", "2.2k", ref="R194"); b.r("OUT_EN_MCU", "OUT_EN", "2.2k", ref="R195")
    s.column()
    s.heading("OUT_EN: set by a new ARM_CLK edge, cleared by OUT_OK low")
    b.u("74xGxx:74LVC1G17", {"1": None, "2": "OUT_OK", "3": "GND", "4": "OUT_OK_B", "5": "+3V3"}, "SN74LVC1G17DBV", footprint="Package_TO_SOT_SMD:SOT-23-5")
    b.c("+3V3", "100nF")
    # In I2C mode U9's D comes from the qualification latch and the requests (sheet pullups); otherwise it stays high
    b.u("workbench_io:SN74LVC1G74", {"1": "ARM_CLK", "2": "U9_D", "7": "+3V3", "6": "OUT_OK_B", "5": "OUT_EN", "3": "OUT_EN_N", "8": "+3V3", "4": "GND"}, "SN74LVC1G74DCU")
    b.c("+3V3", "100nF"); b.pull("OUT_EN", value="10k")
    s.column()
    s.heading("Stand-in only: run signal from the adapter")
    s.part("J6", "Connector_Generic:Conn_01x03", {"1": "RUN_OK", "2": "GND", "3": "STANDIN_RST_N"}, "Stand-in run",
           footprint="Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical", fields={"MPN": HEADER3})
    b.pull("RUN_OK", value="47k"); b.pull("STANDIN_RST_N", value="47k")
    s.text("Fit both jumpers for a chip or FPGA daughterboard. Remove them for the stand-in.", s.x, s.y, 1.5); s.y += 7.62
    for j, n in (("JP1", "RUN_OK"), ("JP2", "STANDIN_RST_N")):
        s.two(j, "Jumper:Jumper_2_Open", n, f"{j}_PU", "No stand-in", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical", fields={"MPN": HEADER2})
        b.r("+3V3", f"{j}_PU", "10k")

    # --- sending and receiving
    ref4 = []

    def bank(rail):
        ref = b.ref("U"); ref4.append((ref, rail)); return ref

    s = b.sheet("send", "Sending buffers, powered by VT", "OE is pulled up to VT, which is off. It goes low only with OUT_EN and its own select", (594, 420))
    gates = [(n, n, f"OE_{n}", f"TX_{n}") for n in SEND] + [("PU2", "VT", "OE_PU", "PU_UIO2"), ("PU3", "VT", "OE_PU", "PU_UIO3")]
    gates += [(None, "GND", "VT", None)] * (-len(gates) % 4)
    for i, (name, a, oe, y) in enumerate(gates):
        if i % 4 == 0:
            ref = bank("VT")
        s.heading({"PU2": "UIO2 pull-up, target side", "PU3": "UIO3 pull-up, target side", None: "Spare"}.get(name, f"{name} to target"), 100 if name in SEND else 60)
        p = GATES[i % 4]
        b.u(BUF, {p[0]: a, p[1]: oe, p[2]: y}, "SN74LV4T125PW", ref=ref, unit=i % 4 + 1, footprint=TSSOP14)
        if name in SEND:
            b.u("workbench_io:SN74LVC1G38", {"1": "OUT_EN", "2": f"SEL_{GROUP.get(name, name)}", "4": oe, "5": "+3V3", "3": "GND"}, "SN74LVC1G38DBV")
            b.r("VT", oe, "22k")
            if name in ("UIO5", "UIO6", "UIO7"):
                b.count["R"] += 1             # shares UIO4's pull-down. The number stays unused, so later parts keep theirs
            else:
                b.pull(f"SEL_{GROUP.get(name, name)}")
            b.r(y, f"T_{name}", "220")
        elif name:
            if name == "PU2":
                b.u("workbench_io:SN74LVC1G38", {"1": "OUT_EN", "2": "TW_SEL", "4": oe, "5": "+3V3", "3": "GND"}, "SN74LVC1G38DBV")
                b.r("VT", oe, "22k")
            # F2's voltage drop and the pull-up tolerance both cost SWDIO rise time.
            b.r(y, f"T_{name.replace('PU', 'UIO')}", "2.49k", Tolerance="0.1%")
    s.column(); s.heading("Supplies")
    for ref, rail in ref4:
        b.u(BUF, {"14": rail, "7": "GND"}, "SN74LV4T125PW", ref=ref, unit=5, footprint=TSSOP14)
        b.c(rail, "100nF")
    for _ in range(3):
        b.c("+3V3", "100nF")

    ref4 = []
    s = b.sheet("receive", "Receiving buffers and the two-way path", "Receivers are powered by 3.3 V and never drive the target", (594, 420))
    gates = [(n, f"RX_{n}", "RXOE_UI" if n[:2] == "UI" and n[2] != "O" else f"RXOE_{GROUP.get(n, n)}", n) for n in RECV] + [(None, "GND", "+3V3", None)]
    for i, (name, a, oe, y) in enumerate(gates):
        if i % 4 == 0:
            ref = bank("+3V3")
        s.heading(f"{name} from target" if name else "Spare", 70)
        p = GATES[i % 4]
        b.u(BUF, {p[0]: a, p[1]: oe, p[2]: y}, "SN74LV4T125PW", ref=ref, unit=i % 4 + 1, footprint=TSSOP14)
        if name:
            b.r(f"T_{name}", a, "220"); b.pull(f"T_{name}", value="100k")
            if name in ("UIO5", "UIO6", "UIO7"):
                b.count["R"] += 1             # shares UIO4's pull-up
            elif oe != "RXOE_UI" or name == "UI1":
                b.r("+3V3", oe, "10k")
    s.column(); s.heading("Supplies")
    for ref, rail in ref4:
        b.u(BUF, {"14": rail, "7": "GND"}, "SN74LV4T125PW", ref=ref, unit=5, footprint=TSSOP14)
        b.c(rail, "100nF")
    s.column(); s.heading("Two-way switch for I2C and SWDIO")
    b.u("workbench_io:PCA9306", {"3": "PCA_SCL", "4": "PCA_SDA", "2": "TW_REF", "1": "GND", "6": "TW_UIO2", "5": "TW_UIO3", "8": "TW_EN", "7": "TW_EN"}, "PCA9306DCU")
    b.r("+5V", "TW_EN", "200k"); b.c("TW_EN", "100pF"); b.c("TW_REF", "100pF")   # small, so the reference can follow a falling VT
    b.r("TW_UIO2", "T_UIO2", "221"); b.r("TW_UIO3", "T_UIO3", "221")
    s.heading("Switch held off while 3.3 V is down")
    b.u("workbench_io:TPS3808", {"1": "TW_EN", "2": "GND", "3": None, "4": None, "5": "+3V3", "6": "+5V"}, "TPS3808G33DBV", ref="U40")
    b.c("+5V", "100nF")
    s.heading("Reference: the lower of VT and 3.3 V", 90)
    AMP = "Amplifier_Operational:TLV9062xD"
    ref = b.ref("U")
    b.u(AMP, {"3": "REF_VT", "2": "REF_MIN", "1": "REF_K1"}, "TLV9062IDR", ref=ref, unit=1)
    b.u(AMP, {"5": "+3V3", "6": "REF_MIN", "7": "REF_K2"}, "TLV9062IDR", ref=ref, unit=2)
    b.u(AMP, {"8": "+5V", "4": "GND"}, "TLV9062IDR", ref=ref, unit=3)
    b.c("+5V", "100nF"); b.r("VT", "REF_VT", "100k"); b.c("VT", "220pF", "REF_VT")
    s.part("D3", "Diode:BAT54A", {"1": "REF_K1", "2": "REF_K2", "3": "REF_MIN"}, "BAT54A", fields={"MPN": "BAT54A-7-F"})
    b.r("+5V", "REF_MIN", "10k"); b.r("REF_MIN", "TW_REF", "330")

    # --- analog and connectors
    s = b.sheet("target", "Analog outputs, protection and target connectors")
    s.heading("DAC, powered from the host side")
    b.u("Analog_DAC:DAC80502", {"1": "+5V", "2": "DAC_A", "3": "GND", "4": "GND", "5": "GND", "6": "DAC_SCK", "7": "DAC_CS_N", "8": "DAC_SDI", "9": "DAC_B", "10": "DAC_REF"}, "DAC80502DRX")
    b.c("+5V", "100nF"); b.c("DAC_REF", "150nF"); b.r("+3V3", "DAC_CS_N", "10k")
    b.r("DAC_A", "AMP_A", "100k"); b.r("DAC_B", "AMP_B", "100k")
    s.column(); s.heading("Buffer and switches, powered by VT")
    ref = b.ref("U")
    b.u(AMP, {"3": "AMP_A", "2": "BUF_A", "1": "BUF_A"}, "TLV9062IDR", ref=ref, unit=1)
    b.u(AMP, {"5": "AMP_B", "6": "BUF_B", "7": "BUF_B"}, "TLV9062IDR", ref=ref, unit=2)
    b.u(AMP, {"8": "VT", "4": "GND"}, "TLV9062IDR", ref=ref, unit=3)
    b.c("VT", "100nF")
    b.u("workbench_io:TMUX1511", {"2": "BUF_A", "3": "MID_A", "9": "MID_A", "8": "SW_A", "5": "BUF_B", "6": "MID_B", "12": "MID_B", "11": "SW_B", "1": "OUT_EN", "4": "OUT_EN",
                                  "10": "SEL_AN", "13": "SEL_AN", "14": "VT", "7": "GND"}, "TMUX1511PW")
    b.c("VT", "100nF"); b.pull("SEL_AN")
    for a, y in (("SW_A", "T_AN1"), ("SW_B", "T_AN2")):      # 5.42 V across 270 ohm is 20 mA and 0.11 W
        s.two(b.ref("R"), "Device:R", a, y, "270", R1206, {"Rating": "0.25 W", "MPN": "RC1206FR-07270RL"})
    s.column(); s.heading("ESD, at the connectors")
    lines = [f"T_UIO{n}" for n in range(8)] + ["T_UO0", "T_UI1", "T_UO1", "T_AN1", "T_AN2", "T_UI2", "T_UI4", "T_UO2"] + ["T_VT"] * 4
    lines[2], lines[3] = "T_SCL", "T_SDA"          # ESD at the connector, ahead of K1 (docs/i2c-pullups.md, rule 4)
    for i in range(0, len(lines), 4):
        l = lines[i:i + 4]
        b.u("Power_Protection:TPD4E05U06DQA", {"1": l[0], "2": l[1], "4": l[2], "5": l[3], "3": "GND", "8": "GND", "6": None, "7": None, "9": None, "10": None}, "TPD4E05U06DQA")
    s.column(); s.heading("Target connector")
    odd = ["T_VT"] + [f"T_UIO{n}" for n in range(8)] + ["T_UO0", "T_UI1", "T_UO1", "T_AN1"]
    odd[3], odd[4] = "T_SCL", "T_SDA"             # through relay K1: the old path, or the I2C branch
    s.part("J3", "Connector_Generic:Conn_02x13_Odd_Even", {**{str(2 * i + 1): n for i, n in enumerate(odd)}, **{str(2 * i + 2): "GND" for i in range(13)}}, "Target",
           footprint="Connector_IDC:IDC-Header_2x13_P2.54mm_Vertical", fields={"MPN": "DC3-2.54-26PAS"})
    s.heading("Second connector: analog 2, spare input, trigger in, trigger out")
    odd = ["T_AN2", "T_UI2", "T_UI4", "T_UO2", "GND"]
    s.part("J4", "Connector_Generic:Conn_02x05_Odd_Even", {**{str(2 * i + 1): n for i, n in enumerate(odd)}, **{str(2 * i + 2): "GND" for i in range(5)}}, "Trigger and analog",
           footprint="Connector_IDC:IDC-Header_2x05_P2.54mm_Vertical", fields={"MPN": "DC3-2.54-10PAS"})

    pullups(b)
    lights(b)
    test_headers(b)
    return b


def pullups(b):
    """The I2C branch of docs/i2c-pullups.md: relays, repeater, pulls, probes, sensing and their interlocks.

    Reference numbers are explicit and above the ones the other sheets and lights() use, so this sheet can change alone.
    The port bits of U62 are requests only. Nothing closes without Q (U47), which needs OUT_OK and I2C mode.
    """
    s = b.sheet("pullups", "I2C pull-up selection and line sensing",
                "Port bits are requests. Q, OUT_EN and the validity of the settings gate every enable. docs/i2c-pullups.md", (1400, 420))
    rn, cn = (iter(range(start, start + 60)) for start in (200, 70))   # R200 and C70 upward; the other sheets stop at R193 and C63
    res = lambda a, c, value, **fields: b.r(a, c, value, ref=f"R{next(rn)}", **fields)
    cap = lambda a, value, bb="GND": b.c(a, value, bb, ref=f"C{next(cn)}")
    u = lambda lib_id, nets, value, ref, **k: b.u(lib_id, nets, value, ref=ref, **k)
    pull = lambda net, value="8.2k": res(net, "GND", value)
    T = {"Tolerance": "0.1%"}
    G17 = "workbench_io:SN74LVC3G17"

    s.heading("Host supplies present: HOST_OK. Either supervisor, or the practice target, pulls OUT_OK low", 60)
    b.u("workbench_io:TPS3808", {"1": "HOST_OK", "2": "GND", "3": None, "4": None, "5": "+3V3", "6": "+3V3"}, "TPS3808G33DBV", ref="U59")
    b.u("workbench_io:TPS3808", {"1": "HOST_OK", "2": "GND", "3": None, "4": None, "5": "+5V", "6": "+5V"}, "TPS3808G50DBV", ref="U60")
    cap("+3V3", "100nF"); cap("+5V", "100nF")
    res("+3V3", "HOST_OK", "10k")
    b.u("workbench_io:SN74LVC07A", {"1": "HOST_OK", "2": "OUT_OK", "3": "PRAC_OFF", "4": "OUT_OK", "5": "GND", "6": None, "9": "GND", "8": None,
                                    "11": "GND", "10": None, "13": "GND", "12": None, "14": "+3V3", "7": "GND"}, "SN74LVC07APW", ref="U48")
    cap("+3V3", "100nF")
    s.column(); s.heading("Q: set by a qualification clock in I2C mode, cleared whenever OUT_OK is low or the mode is not I2C", 60)
    u("workbench_io:SN74LVC08", {"1": "VALID_SCL", "2": "VALID_SDA", "3": "VALID", "4": "SEL_TW", "5": "I2C_MODE_N", "6": "TW_SEL", "7": "GND", "8": "CLR_Q_N",
                                 "9": "OUT_OK_B", "10": "I2C_MODE", "11": "X", "12": "Y", "13": "OUT_EN", "14": "+3V3"}, "SN74LVC08APWR", "U54")
    cap("+3V3", "100nF")
    u("workbench_io:SN74LVC1G74", {"1": "QUAL_CLK", "2": "+3V3", "7": "+3V3", "6": "CLR_Q_N", "5": "Q_OUT", "3": None, "8": "+3V3", "4": "GND"}, "SN74LVC1G74DCU", "U47")
    cap("+3V3", "100nF")
    pull("Q_OUT", value="10k"); pull("TW_SEL"); pull("I2C_MODE"); pull("QUAL_CLK")
    s.heading("Q drives the three relay coils. Flyback diodes to host 5 V", 60)
    for k in (1, 2, 3):
        s.part(f"Q{k + 3}", "Transistor_FET:Q_NMOS_GSD", {"1": "Q_OUT", "2": "GND", "3": f"K{k}_COIL"}, "DMG2302UK", footprint="Package_TO_SOT_SMD:SOT-23", fields={"MPN": "DMG2302UK-7"})
        s.part(f"D{32 + k}", "workbench_io:BAT54", {"1": f"K{k}_COIL", "2": None, "3": "+5V"}, "BAT54", footprint="Package_TO_SOT_SMD:SOT-23", fields={"MPN": "BAT54-7-F"})
    # Omron terminals 3 and 6 are the commons: KiCad 11 and 21. 12/22 rest closed (terminals 2, 7), 14/24 close with the coil on (4, 5)
    s.column(); s.heading("Relays. K1 and K2 move both lines from the PCA9306 path to the repeater, K3 feeds the pulls from VT", 60)
    s.part("K1", "Relay:Omron_G6K-2", {"A1": "+5V", "A2": "K1_COIL", "11": "T_SCL", "12": "T_UIO2", "14": "P_SCL", "21": "T_SDA", "22": "T_UIO3", "24": "P_SDA"},
           RELAY, footprint="Relay_SMD:Relay_DPDT_Omron_G6K-2F", fields={"MPN": RELAY})
    s.part("K2", "Relay:Omron_G6K-2", {"A1": "+5V", "A2": "K2_COIL", "11": "UIO2", "12": "PCA_SCL", "14": "B_SCL", "21": "UIO3", "22": "PCA_SDA", "24": "B_SDA"},
           RELAY, footprint="Relay_SMD:Relay_DPDT_Omron_G6K-2F", fields={"MPN": RELAY})
    s.part("K3", "Relay:Omron_G6K-2", {"A1": "+5V", "A2": "K3_COIL", "11": "VT", "12": None, "14": "VT_P", "21": "+3V3", "22": None, "24": "K3_SENSE"},
           RELAY, footprint="Relay_SMD:Relay_DPDT_Omron_G6K-2F", fields={"MPN": RELAY})
    s.flag("VT_P")
    res("VT_P", "GND", "100k"); pull("K3_SENSE", value="10k")
    s.heading("Repeater TCA9517A: A on VT_P through K3, B on 3.3 V. 82 kohm bleeds on B", 60)
    u("Logic_LevelTranslator:TCA9517ADGK", {"1": "VT_P", "2": "A_SCL", "3": "A_SDA", "4": "GND", "5": "REP_EN", "6": "B_SDA", "7": "B_SCL", "8": "+3V3"}, "TCA9517ADGKR",
      "U46", footprint="Package_SO:VSSOP-8_3x3mm_P0.65mm")
    cap("VT_P", "100nF"); cap("+3V3", "100nF")
    res("B_SCL", "GND", "82k", **T); res("B_SDA", "GND", "82k", **T); pull("REP_EN", value="4.7k")
    s.column(); s.heading("Each line: 120 ohm from K1, then the divider, the pulls and the probes all meet at A", 60)
    for line in ("SCL", "SDA"):
        res(f"P_{line}", f"A_{line}", "120")
        res(f"A_{line}", f"{line}_DIV", "49.9k", **T); res(f"{line}_DIV", "GND", "24.9k", **T)
    res("T_VT", "T_DIV", "49.9k", **T); res("T_DIV", "GND", "49.9k", **T)
    s.heading("Switch supply H: host 5 V through 33 ohm and a diode, so H cannot feed the host", 60)
    res("+5V", "H_IN", "33")
    s.part("D36", "workbench_io:BAT54", {"1": "H_IN", "2": None, "3": "H"}, "BAT54", footprint="Package_TO_SOT_SMD:SOT-23", fields={"MPN": "BAT54-7-F"})
    cap("H", "10uF")
    b.c("H", "10uF", ref="C93")   # parallel with C77 for the DC bias loss at 5 V
    s.flag("H")
    s.heading("Operating pulls need Q, OUT_EN and valid settings. Probes need Q and OUT_EN low", 60)
    for line, sw in (("SCL", "U63"), ("SDA", "U64")):
        b.u("workbench_io:TMUX1511", {"2": f"A_{line}", "3": f"PULL_{line}_W", "1": f"EN_{line}_W", "5": f"A_{line}", "6": f"PULL_{line}_S", "9": f"A_{line}", "8": f"TEST_{line}_D",
                                      "12": f"A_{line}", "11": f"TEST_{line}_U", "4": f"EN_{line}_S", "10": f"EN_{line}_D", "13": f"EN_{line}_U", "14": "H", "7": "GND"}, "TMUX1511PW", ref=sw)
        cap("H", "100nF")
        res(f"PULL_{line}_W", "VT_P", "2.32k", **T); res(f"PULL_{line}_S", "VT_P", "1.82k", **T)
        res(f"TEST_{line}_D", "GND", "2.21k", **T); res(f"TEST_{line}_U", "VT_P", "8.2k", **T)
        for ch in "WSDU":
            pull(f"EN_{line}_{ch}", value="4.7k")
    b.u("workbench_io:TMUX1511", {"2": "A_SCL", "3": "HOLD_SCL", "1": "EN_SCL_H", "5": "GND", "6": "GND", "9": "GND", "8": "GND", "12": "GND", "11": "GND",
                                  "4": "GND", "10": "GND", "13": "GND", "14": "H", "7": "GND"}, "TMUX1511PW", ref="U65")
    cap("H", "100nF")
    res("HOLD_SCL", "GND", "330"); pull("EN_SCL_H", value="4.7k")
    s.column(); s.heading("Requests from U62 have pull-downs. Any 11 on a pair disables both pairs and the link", 60)
    for n in ("LINK_REQ", "SCL_HOLD", "SCL_WEAK", "SCL_STRONG", "SDA_WEAK", "SDA_STRONG", "SCL_DOWN", "SCL_UP", "SDA_DOWN", "SDA_UP"):
        pull(n)
    u("workbench_io:SN74LVC00", {"1": "SCL_WEAK", "2": "SCL_STRONG", "3": "VALID_SCL", "4": "SDA_WEAK", "5": "SDA_STRONG", "6": "VALID_SDA", "7": "GND", "8": "U9_D",
                                 "9": "I2C_MODE", "10": "Y_N", "11": None, "12": "GND", "13": "GND", "14": "+3V3"}, "SN74LVC00APWR", "U55")
    cap("+3V3", "100nF")
    u("workbench_io:SN74LVC02", {"1": "N_SCL_TEST", "2": "SCL_DOWN", "3": "SCL_UP", "4": "N_SDA_TEST", "5": "SDA_DOWN", "6": "SDA_UP", "7": "GND", "8": "SDA_DOWN",
                                 "9": "GND", "10": "SDA_DOWN_N", "11": "SDA_UP", "12": "GND", "13": "SDA_UP_N", "14": "+3V3"}, "SN74LVC02APWR", "U56")
    cap("+3V3", "100nF")
    u("workbench_io:SN74LVC04", {"1": "I2C_MODE", "2": "I2C_MODE_N", "3": "SCL_HOLD", "4": "HOLD_N", "5": "LINK_REQ", "6": "LINK_N", "7": "GND", "8": "Y_N",
                                 "9": "Y", "10": "SCL_DOWN_N", "11": "SCL_DOWN", "12": "SCL_UP_N", "13": "SCL_UP", "14": "+3V3"}, "SN74LVC04APWR", "U57")
    cap("+3V3", "100nF")
    for ref, kind, ch in (("U49", "WEAK", "W"), ("U50", "STRONG", "S")):
        b.u("workbench_io:SN74LV21A", {"1": f"SCL_{kind}", "2": "OUT_EN", "3": None, "4": "VALID", "5": "Q_OUT", "6": f"EN_SCL_{ch}", "7": "GND", "8": f"EN_SDA_{ch}",
                                       "9": f"SDA_{kind}", "10": "OUT_EN", "11": None, "12": "VALID", "13": "Q_OUT", "14": "+3V3"}, "SN74LV21APWR", ref=ref)
        cap("+3V3", "100nF")
    b.u("workbench_io:SN74LV21A", {"1": "Q_OUT", "2": "VALID", "3": None, "4": "N_SCL_TEST", "5": "N_SDA_TEST", "6": "Y", "7": "GND", "8": "EN_SCL_H",
                                   "9": "Q_OUT", "10": "SCL_HOLD", "11": None, "12": "LINK_N", "13": "N_SCL_TEST", "14": "+3V3"}, "SN74LV21APWR", ref="U51")
    cap("+3V3", "100nF")
    s.column(); s.heading("Probes: Q, OUT_EN low and one request alone. An SDA probe also needs the SCL hold on, so SDA cannot move while SCL is high", 60)
    b.u("workbench_io:SN74LVC11", {"1": "PROBE_SCL", "2": "SCL_DOWN", "3": "PROBE_SCL", "4": "SCL_UP", "5": "SCL_DOWN_N", "6": "EN_SCL_U", "7": "GND", "8": "EN_SDA_D",
                                   "9": "PROBE_SDA", "10": "SDA_DOWN", "11": "SDA_UP_N", "12": "EN_SCL_D", "13": "SCL_UP_N", "14": "+3V3"}, "SN74LVC11APWR", ref="U52")
    cap("+3V3", "100nF")
    b.u("workbench_io:SN74LVC11", {"1": "PROBE_SDA", "2": "SDA_UP", "3": "X", "4": "LINK_REQ", "5": "HOLD_N", "6": "REP_EN", "7": "GND", "8": "IDLE_BUF",
                                   "9": "K3_SENSE", "10": "UIO2_SENSE", "11": "UIO3_SENSE", "12": "EN_SDA_U", "13": "SDA_DOWN_N", "14": "+3V3"}, "SN74LVC11APWR", ref="U53")
    cap("+3V3", "100nF")
    s.heading("U62 reads Q and the idle indication through buffers and 2.2 kohm", 60)
    b.u(G17, {"1": "Q_OUT", "7": "Q_BUF", "3": "GND", "5": None, "6": "GND", "2": None, "8": "+3V3", "4": "GND"}, "SN74LVC3G17DCU", ref="U58")
    cap("+3V3", "100nF")
    res("Q_BUF", "Q_SENSE", "2.2k"); res("IDLE_BUF", "IDLE_SENSE", "2.2k")
    s.column(); s.heading("The sensing bus: ADS1115 and TCA9539 on GPIO31 and GPIO35, pull-ups to 3.3 V", 60)
    res("+3V3", "I2C_SCL", "4.7k"); res("+3V3", "I2C_SDA", "4.7k")
    b.u("Analog_ADC:ADS1115IDGS", {"1": "GND", "2": None, "3": "GND", "4": "ADC_T", "5": "ADC_SCL", "6": "ADC_SDA", "7": "GND", "8": "+3V3", "9": "I2C_SDA", "10": "I2C_SCL"},
       "ADS1115IDGSR", ref="U61", footprint="Package_SO:TSSOP-10_3x3mm_P0.5mm")
    cap("+3V3", "100nF")
    b.u("workbench_io:TCA9539", {"1": None, "2": "GND", "3": "HOST_OK", "4": "I2C_MODE", "5": "QUAL_CLK", "6": "LINK_REQ", "7": "SCL_HOLD", "8": "SCL_WEAK", "9": "SCL_STRONG",
                                 "10": "SDA_WEAK", "11": "SDA_STRONG", "12": "GND", "13": "SEL_UIO47", "14": "RXOE_UIO47", "15": "SCL_DOWN", "16": "SCL_UP", "17": "SDA_DOWN",
                                 "18": "SDA_UP", "19": "Q_SENSE", "20": "IDLE_SENSE", "21": "GND", "22": "I2C_SCL", "23": "I2C_SDA", "24": "+3V3"}, "TCA9539PWR", ref="U62")
    cap("+3V3", "100nF")
    s.heading("What the probes of each line share. SCL: no SDA probe asked for. SDA: the hold's own enable", 60)
    b.u("workbench_io:SN74LV21A", {"1": "Q_OUT", "2": "OUT_EN_N", "3": None, "4": "N_SDA_TEST", "5": "+3V3", "6": "PROBE_SCL", "7": "GND", "8": "PROBE_SDA",
                                   "9": "Q_OUT", "10": "OUT_EN_N", "11": None, "12": "EN_SCL_H", "13": "N_SCL_TEST", "14": "+3V3"}, "SN74LV21APWR", ref="U66")
    cap("+3V3", "100nF")


def lights(b):
    """Bring-up lights. Supply and safety lights come from hardware; a small microcontroller drives the rest."""
    b.count.update(R=141, C=56, U=40, D=4)        # the numbers above are taken, some of them by hand
    s = b.sheet("lights", "Bring-up lights and practice target", "The light microcontroller cannot reach a target line or turn an output on", (594, 420))
    s.heading("Light microcontroller", 120)
    pins = b.lib.get("MCU_ST_STM32C0:STM32C031C6Tx")["pins"]
    b.u("MCU_ST_STM32C0:STM32C031C6Tx", {p: LIGHT_PINS.get(p) for p in pins}, "STM32C031C6T6", margin=30.48)
    b.c("+3V3", "100nF"); b.c("+3V3", "4.7uF"); b.c("LIGHT_NRST", "100nF")
    b.r("UO3_MON", "UO3_RX", "1k", ref="R190")     # the controller and the light microcontroller share this line
    s.column(); s.heading("Lines to watch. UO0 to UO7 and UIO7 come from their 470 ohm resistors", 120)
    for n in (0, 1, 4, 5, 6):
        b.r(f"UIO{n}", f"UIO{n}_SENSE", "1k")
    s.heading("UIO2 and UIO3 carry I2C and SWD, so they see only 1.5 pF", 120)
    b.u("workbench_io:SN74AUP2G17", {"1": "UIO2", "3": "UIO3", "6": "UIO2_SENSE", "4": "UIO3_SENSE", "5": "+3V3", "2": "GND"}, "SN74AUP2G17DCK")
    b.c("+3V3", "100nF")
    s.heading("Programming", 60)
    s.part("J22", "Connector_Generic:Conn_01x04", {"1": "LIGHT_SWCLK_H", "2": "GND", "3": "LIGHT_SWDIO_H", "4": "LIGHT_NRST_H"}, "Lights debug",
           footprint="Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical", fields={"MPN": "TSW-104-07-G-S"})
    # A blank part's loader drives PA9, which reaches SWCLK through 440 ohm. The probe needs the stronger path
    b.r("LIGHT_SWCLK_H", "LIGHT_SWCLK", "100"); b.r("LIGHT_SWDIO_H", "LIGHT_SWDIO", "100"); b.r("LIGHT_NRST_H", "LIGHT_NRST", "1k", ref="R185")
    s.column(); s.heading("Practice target: joined only with OUT_EN low and PRAC_OFF low", 120)
    b.r("OUT_EN", "OUT_EN_SW", "1k", ref="R189")
    b.u("workbench_io:SN74CB3Q3125", {"1": "OUT_EN_SW", "2": "UIO2", "3": "PRAC_MID2", "4": "OUT_EN_SW", "5": "UIO3", "6": "PRAC_MID3", "9": "PRAC_MID3", "8": "PRAC_UIO3", "10": "PRAC_OFF",
                                      "12": "PRAC_MID2", "11": "PRAC_UIO2", "13": "PRAC_OFF", "14": "+3V3", "7": "GND"}, "SN74CB3Q3125PW")
    b.c("+3V3", "100nF"); b.r("+3V3", "PRAC_OFF", "8.2k")
    b.r("PRAC_UIO2", "PRAC_SCL", "220"); b.r("PRAC_UIO3", "PRAC_SDA", "220"); b.r("PRAC_UIO2", "LIGHT_SWCLK", "220"); b.r("PRAC_UIO3", "LIGHT_SWDIO", "220")
    s.heading("Lights that need no firmware", 120)
    # 1k beside each safety net: a solder bridge at a small part cannot drive that net
    b.r("OUT_OK", "OUT_OK_TAP", "1k", ref="R186"); b.r("OUT_EN", "OUT_EN_TAP", "1k", ref="R187"); b.r("RST_N", "RST_N_TAP", "1k", ref="R188")
    b.u("workbench_io:SN74LVC3G17", {"1": "OUT_OK_TAP", "3": "OUT_EN_TAP", "6": "RST_N_TAP", "7": "OUT_OK_LIGHT", "5": "OUT_EN_LIGHT", "2": "RST_N_LIGHT", "8": "+3V3", "4": "GND"}, "SN74LVC3G17DCU")
    b.c("+3V3", "100nF")
    s.column(); s.heading("Rows: off until the firmware runs", 100)
    for k in range(3):
        s.part(f"Q{k + 1}", "Transistor_FET:Q_NMOS_GSD", {"1": f"ROW{k}_G", "2": "GND", "3": f"ROW{k}"}, "DMG2302UK", footprint="Package_TO_SOT_SMD:SOT-23", fields={"MPN": "DMG2302UK-7"})
        b.r(f"ROW{k}_G", "GND", "10k")
    s.heading("Columns", 60)
    for k in range(8):
        b.r(f"COL{k}", f"COL{k}_A", "150")
    for k, row in enumerate(LIGHTS):
        if k != 1:
            s.column()
        s.heading(("Lines UIO", "Lines UO", "Protocol and result")[k], 60)
        for c, name in enumerate(row):
            anode = f"COL{c}_A"
            if name == "FAIL":                    # red needs less voltage, so it gets more resistance
                b.r(anode, "FAIL_A", "120"); anode = "FAIL_A"
            b.led(b.ref("D"), f"ROW{k}", anode, name, COLOUR.get(name, BLUE))
    s.heading("Supply and safety lights", 70)
    for source, name, r in (("+5V", "5V", "1k"), ("+3V3", "3V3", "150"), ("+3V3", "TARGET OK", "1k"), ("RST_N_LIGHT", "EMU RUN", "150")):
        ref = b.ref("D")
        b.r(source, f"LED{ref[1:]}_A", r); b.led(ref, "GND", f"LED{ref[1:]}_A", name, GREEN)
    s.heading("TARGET OK: shorted out unless VT is 1.67 to 5.36 V", 90)
    b.r("VT", "SHOW_UV", "102k", ref="R191", Tolerance="0.1%"); b.r("SHOW_UV", "SHOW_OV", "22.1k", ref="R192", Tolerance="0.1%"); b.r("SHOW_OV", "GND", "10k", ref="R193", Tolerance="0.1%")
    b.u("workbench_io:TLV6700", {"3": "SHOW_UV", "4": "SHOW_OV", "5": "+3V3", "2": "GND", "1": "LED31_A", "6": "LED31_A"}, "TLV6700DDC", ref="U45")
    b.c("+3V3", "100nF", ref="C63")


def test_headers(b):
    s = b.sheet("headers", "Test headers", "Pin 1 is the signal behind its resistor, pin 2 is GND", (420, 297))
    s.heading("A jumper cap shorts only a resistor", 80)
    for ref, (label, source, value) in HEADERS.items():
        net = f"TP_{label.lstrip('+')}"
        b.r(source, net, value)
        s.part(ref, "Connector_Generic:Conn_01x02", {"1": net, "2": "GND"}, label, footprint="Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical", fields={"MPN": HEADER2})


def adapter(lib):
    b = Board("icepi-adapter", lib)
    s = b.sheet("icepi-adapter", "Icepi Zero adapter", "Joins GND only. The Icepi Zero powers itself, so 3V3 is left open")
    s.heading("Icepi Zero 40-pin header")
    hdr = {str(n): None for n in range(1, 41)}
    hdr.update({str(n): "GND" for n in (6, 9, 14, 20, 25, 30, 34, 39)})
    edge = {}
    for c in CONTACTS:
        sig, pin = c["signal"], c["icepi_header_pin"]
        edge[c["contact"]] = "GND" if sig == "GND" else None if pin == "-" else sig
        if pin.isdigit():
            hdr[pin] = f"H_{sig}" if sig[:2] == "UI" and sig[2] != "O" or sig == "UO3" else sig
    hdr["18"], hdr["22"] = "H_RUN", "H_RST_N"
    s.part("J1", "Connector_Generic:Conn_02x20_Odd_Even", hdr, "Icepi Zero", footprint="Connector_PinSocket_2.54mm:PinSocket_2x20_P2.54mm_Vertical", fields={"MPN": "SSW-120-01-G-D"})
    s.flag("GND")
    s.column(); s.heading("Contacts to the main board")
    s.part("J2", "workbench_io:Emulator_Daughterboard_Contacts", edge, "Emulator daughterboard contacts", in_bom=False)
    s.column(); s.heading("Series resistors: either side may be unpowered")
    for i in range(8):
        b.r(f"UI{i}", f"H_UI{i}", "1k")
    b.r("H_RUN", "RUN_OK", "1k"); b.r("H_RST_N", "STANDIN_RST_N", "1k")
    b.r("H_UO3", "UO3", "1k")                     # the controller may drive this line for the lights
    s.heading("Run signal to the main board's J6")
    s.part("J3", "Connector_Generic:Conn_01x03", {"1": "RUN_OK", "2": "GND", "3": "STANDIN_RST_N"}, "Run", footprint="Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical", fields={"MPN": HEADER3})
    return b


def write(out):
    os.makedirs(f"{out}/lib", exist_ok=True)
    open(f"{out}/lib/workbench_io.kicad_sym", "w", encoding="utf-8").write(symbols())
    lib = Library({"workbench_io": f"{out}/lib/workbench_io.kicad_sym", "emulator_daughterboard": f"{HERE}/daughterboard/emulator_daughterboard.kicad_sym"})
    files = ["lib/workbench_io.kicad_sym"]
    for d, make in (("main-board", main_board), ("icepi-adapter", adapter)):
        os.makedirs(f"{out}/{d}", exist_ok=True)
        b = make(lib)
        for i, s in enumerate(b.sheets):
            s.write(f"{out}/{d}/{s.name}.kicad_sch", b.sheets[1:] if i == 0 else ())
            files.append(f"{d}/{s.name}.kicad_sch")
        tables = {"sym-lib-table": "(sym_lib_table\n  (version 7)\n" + "".join(
            f'  (lib (name "{n}")(type "KiCad")(uri "${{KIPRJMOD}}/../{p}")(options "")(descr ""))\n'
            for n, p in (("workbench_io", "lib/workbench_io.kicad_sym"), ("emulator_daughterboard", "daughterboard/emulator_daughterboard.kicad_sym"))) + ")\n",
            "fp-lib-table": '(fp_lib_table\n  (version 7)\n  (lib (name "emulator_daughterboard")(type "KiCad")(uri "${KIPRJMOD}/../daughterboard/emulator_daughterboard.pretty")(options "")(descr ""))\n)\n'}
        for n, t in tables.items():
            open(f"{out}/{d}/{n}", "w", encoding="utf-8").write(t)
            files.append(f"{d}/{n}")
    return files


if __name__ == "__main__":
    if "--check" in sys.argv:
        with tempfile.TemporaryDirectory() as t:
            old = [f for f in write(t) if not os.path.exists(f"{HERE}/{f}") or not filecmp.cmp(f"{t}/{f}", f"{HERE}/{f}", shallow=False)]
        print("Out of date: " + ", ".join(old) if old else "All schematic files are up to date.")
        sys.exit(1 if old else 0)
    print("Wrote " + ", ".join(write(HERE)))
