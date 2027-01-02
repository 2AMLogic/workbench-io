#!/usr/bin/env python3
"""Write the next board's KiCad schematic, symbol library, gateware pin constraints and parts list.

  generate.py           write the files
  generate.py --check   fail if a committed file is out of date

Design only: nothing has been built or tested. Explanation and limits: docs/next-board.md. Pin maps: design.py.
GND_H, +3V3_H and VBUS_H belong to the computer side. GND, +3V3 and 5V_IO belong to the target side. Only the seven
isolators and the isolated converter join the two. Away from a Mac, set KICAD_SYMBOL_DIR to KiCad's symbols folder.
"""
import csv, filecmp, io, re, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parent / "lib")]
import design as d                                              # noqa: E402
from project import project                                    # noqa: E402
from generate_schematics import GATES, TSSOP14, Board as Base   # noqa: E402
from kisch import Library, box_symbol                           # noqa: E402

NAME = "next-board"
TI = "https://www.ti.com/lit/ds/symlink/"
R0402, R0603, R0805, R1206 = (f"Resistor_SMD:R_{x}Metric" for x in ("0402_1005", "0603_1608", "0805_2012", "1206_3216"))
C0402, C0603, C0805, C1210 = (f"Capacitor_SMD:C_{x}Metric" for x in ("0402_1005", "0603_1608", "0805_2012", "1210_3225"))
SOT23 = "Package_TO_SOT_SMD:SOT-23"
QFN16 = "Package_DFN_QFN:Texas_RTY_WQFN-16-1EP_4x4mm_P0.65mm_EP2.1x2.1mm"
WSON6 = "Package_SON:WSON-6-1EP_2x2mm_P0.65mm_EP1x1.6mm"
RP2350_PINS = {"DVDD": "DVDD", "IOVDD": "+3V3_H", "VREG_AVDD": "VREG_AVDD", "VREG_PGND": "GND_H", "USB_OTP_VDD": "+3V3_H", "QSPI_IOVDD": "+3V3_H",
               "XIN": "XIN", "XOUT": "XOUT", "SWCLK": "RP_SWCLK", "SWDIO": "RP_SWDIO", "RUN": "RP_RUN", "ADC_AVDD": "+3V3_H", "VREG_LX": "VREG_LX",
               "VREG_VIN": "+3V3_H", "VREG_FB": "DVDD", "USB_DM": "RP_DM", "USB_DP": "RP_DP", "QSPI_SD0": "QSPI_SD0", "QSPI_SD1": "QSPI_SD1",
               "QSPI_SD2": "QSPI_SD2", "QSPI_SD3": "QSPI_SD3", "QSPI_SCLK": "QSPI_SCLK", "~{QSPI_SS}": "QSPI_SS", "GND": "GND_H"}

# Value -> (footprint, part number). Part numbers are candidates. Nothing has been quoted or ordered
CAPS = {"10pF": (C0402, "CL05C100JB5NNNC"), "15pF": (C0402, "CL05C150JB5NNNC"), "470pF": (C0402, "CL05B471KB5NNNC"), "1nF": (C0402, "CL05B102KB5NNNC"), "3.3nF 50V": (C0603, "GRM1885C1H332JA01D"),
        "4.7nF": (C0402, "CL05B472KB5NNNC"), "100nF": (C0402, "CL05B104KO5NNNC"), "100nF 50V": (C0603, "CL10B104KB8NNNC"),
        "220nF": (C0402, "CL05A224KO5NNNC"), "1uF": (C0402, "CL05A105KA5NQNC"), "1uF 50V": (C0805, "CL21B105KBFNNNE"),
        "4.7uF": (C0603, "CL10A475KO8NNNC"), "10uF": (C0805, "CL21A106KAYNNNE"), "4.7uF 50V": (C1210, "GRM32ER71H475KA88L"),
        "10uF 50V": (C1210, "GRM32ER71H106KA12L"), "22uF": (C0805, "CL21A226MAQNNNE")}
IC_MPN = {
    "RP2350B": "SC1510-A4", "W25Q32JVSS": "W25Q32JVSSIQ", "AP7361C-33E": "AP7361C-33E-13", "USBLC6-2SC6": "USBLC6-2SC6", "TLV3502DCN": "TLV3502AIDCNR",
    "74LVC125PW": "SN74LVC125APWR", "74LVC244PW": "SN74LVC244APWR", "74HC595PW": "SN74HC595PWR", "74HC165PW": "SN74HC165PWR", "ISO7763DBQ": "ISO7763DBQR",
    "ISO7762FDBQ": "ISO7762FDBQR", "ICE40HX4K-TQ144": "ICE40HX4K-TQ144", "ICE40UP5K-SG48": "ICE40UP5K-SG48I", "STM32G0B1RET6": "STM32G0B1RET6", "SN74LVC07APW": "SN74LVC07APWR",
    "SN74LVC1G38DBV": "SN74LVC1G38DBVR", "TPS3823-33DBV": "TPS3823-33DBVR",
    "TLV6700DDC": "TLV6700DDCR", "TMUX1108PW": "TMUX1108PWR", "TMUX1511PW": "TMUX1511PWR", "SN74LXC1T45DCK": "SN74LXC1T45DCKR",
    "SN74LXC8T245PW": "SN74LXC8T245PWR", "TMUX7462FRRP": "TMUX7462FRRPR", "TMUX7219DGK": "TMUX7219DGKR", "TLV3202DGK": "TLV3202AIDGKR",
    "ESD2CAN24DBZ": "ESD2CAN24DBZRQ1", "BAT54S": "BAT54S-7-F", "NXE2S0505MC": "NXE2S0505MC-R7", "TPS22950CDDC": "TPS22950CDDCR",
    "TPS2553-1DBV": "TPS2553DBVR-1", "CYPD3177": "CYPD3177-24LQXQ", "AO4407A": "AO4407A", "LMR33630ADDA": "LMR33630ADDAR", "AP2112K-3.3": "AP2112K-3.3TRG1",
    "AP2112K-1.2": "AP2112K-1.2TRG1", "TPS61170DRV": "TPS61170DRVR", "TPS63700DRC": "TPS63700DRCR", "TPS7A4901DGN": "TPS7A4901DGNR",
    "TPS26600PWP": "TPS26600PWPR", "TPS631000DRL": "TPS631000DRLR", "STM32C031C6T6": "STM32C031C6T6", "TLV431BDBZ": "TLV431BIDBZR", "SN74LV4T125PW": "SN74LV4T125PWR"}


def eseries(value):
    """Panasonic ERJ-2RKF code: three digits and a multiplier."""
    m = re.fullmatch(r"([\d.]+)([kM]?)", value)
    ohms = float(m[1]) * {"": 1, "k": 1e3, "M": 1e6}[m[2]]
    if ohms < 100:
        whole, frac = f"{ohms:.2f}".split(".")
        return (whole + "R" + frac)[:4]
    exp = len(str(round(ohms))) - 3
    return f"{round(ohms / 10 ** exp):03d}{exp}"


def symbols():
    I, O, OC, P, PO, B, X, N = "input", "output", "open_collector", "power_in", "power_out", "bidirectional", "passive", "no_connect"
    box = box_symbol
    mux7219 = ([("2", "S1", X), ("8", "S2", X), ("6", "SEL", I), ("5", "EN", I)], [("1", "D", X), ("4", "VDD", P), ("7", "VSS", P), ("3", "GND", P)])
    s = [
        box("TLV3502", "U", [("1", "+INA", I), ("2", "-INA", I), ("3", "+INB", I), ("4", "-INB", I), ("8", "V+", P)], [("7", "OUTA", O), ("6", "OUTB", O), None, None, ("5", "V-", P)],
            "Package_TO_SOT_SMD:SOT-23-8", TI + "tlv3502.pdf", "Two 4.5 ns comparators"),
        box("TLV3202", "U", [("3", "1IN+", I), ("2", "1IN-", I), ("5", "2IN+", I), ("6", "2IN-", I), ("8", "VCC", P)], [("1", "1OUT", O), ("7", "2OUT", O), None, None, ("4", "VEE", P)],
            "Package_SO:VSSOP-8_3x3mm_P0.65mm", TI + "tlv3202.pdf", "Two 40 ns comparators"),
        box("TMUX7462F", "U", [("1", "S1", X), ("12", "S2", X), ("9", "S3", X), ("4", "S4", X), ("6", "DR", I), ("7", "NC", N), ("11", "VDD", P), ("14", "VFP", P)],
            [("16", "D1", X), ("13", "D2", X), ("8", "D3", X), ("5", "D4", X), ("10", "~{FF}", OC), ("2", "VSS", P), ("15", "VFN", P), ("3", "GND", P), ("17", "EP", X)],
            QFN16, TI + "tmux7462f.pdf", "Four protectors, 60 V fault limit, powered or not. Contacts on the S side"),
        box("TMUX7219", "U", *mux7219, "Package_SO:VSSOP-8_3x3mm_P0.65mm", TI + "tmux7219.pdf", "44 V two-way switch with enable. SEL low picks S1, high picks S2 (SCDS407F Table 7-1)"),
        box("ESD2CAN24", "D", [("1", "IO1", X), ("2", "IO2", X)], [("3", "GND", X)], SOT23, TI + "esd2can24-q1.pdf", "Two 24 V two-way ESD clamps, 3 pF"),
        box("TPS3823", "U", [("3", "~{MR}", I), ("4", "WDI", I), ("5", "VDD", P)], [("1", "~{RESET}", O), None, ("2", "GND", P)], "Package_TO_SOT_SMD:SOT-23-5", TI + "tps3823.pdf",
            "Supervisor with watchdog"),
        box("TPS22950C", "U", [("2", "VIN", P), ("1", "ON", I), ("4", "ILIM", X)], [("5", "VOUT", PO), ("6", "~{FLT}", OC), ("3", "GND", P)], "Package_TO_SOT_SMD:SOT-23-6",
            TI + "tps22950.pdf", "Load switch, adjustable limit, reverse blocking"),
        box("TPS2553", "U", [("1", "IN", P), ("3", "EN", I), ("5", "ILIM", X)], [("6", "OUT", PO), ("4", "~{FAULT}", OC), ("2", "GND", P)], "Package_TO_SOT_SMD:SOT-23-6",
            TI + "tps2553.pdf", "Load switch, adjustable limit, latches off"),
        box("TPS61170", "U", [("6", "VIN", P), ("5", "CTRL", I), ("2", "COMP", X)], [("4", "SW", X), ("1", "FB", I), ("3", "GND", P), ("7", "EP", P)], WSON6, TI + "tps61170.pdf", "Boost converter, 40 V switch"),
        box("TPS63700", "U", [("5", "IN", P), ("3", "VIN", P), ("4", "EN", I), ("1", "COMP", X), ("10", "VREF", O)],
            [("6", "SW", X), ("8", "OUT", I), ("9", "FB", I), ("2", "GND", P), ("7", "PS_GND", P), ("11", "EP", P)], "Package_SON:VSON-10-1EP_3x3mm_P0.5mm_EP1.65x2.4mm", TI + "tps63700.pdf", "Inverter down to -15 V"),
        box("TPS7A4901", "U", [("8", "IN", P), ("5", "EN", I), ("6", "NR", X), ("3", "NC", N), ("7", "DNC", N)], [("1", "OUT", PO), ("2", "FB", I), ("4", "GND", P), ("9", "EP", P)],
            "Package_SO:Texas_DGN0008D_VSSOP-8-1EP_3x3mm_P0.65mm_EP2x2.94mm_Mask1.57x1.89mm", TI + "tps7a49.pdf", "36 V adjustable linear regulator, 150 mA"),
        box("TPS631000", "U", [("4", "VIN", P), ("5", "EN", I), ("6", "MODE", I), ("3", "LX1", X)], [("1", "VOUT", PO), ("8", "FB", I), ("2", "LX2", X), ("7", "GND", P)],
            "Package_TO_SOT_SMD:SOT-583-8", TI + "tps631000.pdf", "Buck-boost converter, 1.2 to 5.3 V"),
        box("TLV431", "U", [("1", "REF", I)], [("2", "K", X), ("3", "A", X)], SOT23, TI + "tlv431.pdf", "Adjustable shunt reference, 1.24 V"),
        box("AO4407A", "Q", [("1", "S", X), ("2", "S", X), ("3", "S", X), ("4", "G", I)], [("5", "D", X), ("6", "D", X), ("7", "D", X), ("8", "D", X)], "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
            "http://www.aosmd.com/pdfs/datasheet/AO4407A.pdf", "P-channel FET, 30 V, 25 V gate"),
    ]
    return '(kicad_symbol_lib (version 20241209) (generator "generate_py")\n' + "\n".join(s) + "\n)\n"


class Board(Base):
    """The repo's schematic helper with this board's part lists and a named group for every part, used for placement."""

    def __init__(self, lib):
        super().__init__(NAME, lib)
        self.groups, self.g = {}, None
        self.gnd, self.v33 = "GND", "+3V3"

    def ref(self, p):
        r = super().ref(p)
        self.groups.setdefault(self.g, []).append(r)
        return r

    def group(self, name):
        self.g = name

    def side(self, host):
        self.gnd, self.v33 = ("GND_H", "+3V3_H") if host else ("GND", "+3V3")

    def r(self, a, b, value, fp=R0402, mpn=None, **fields):
        v = value.split()[0]
        part = mpn or {R0402: f"ERJ-2RKF{eseries(v)}X", R0603: f"ERJ-P03F{eseries(v)}V", R0805: f"ERJ-P06F{eseries(v)}V", R1206: f"ERJ-P08F{eseries(v)}V"}[fp]
        ref = self.ref("R")
        self.s.two(ref, "Device:R", a, b, value, fp, {**fields, "MPN": part})
        return ref

    def c(self, a, value, b=None):
        fp, mpn = CAPS[value]
        ref = self.ref("C")
        self.s.two(ref, "Device:C", a, b or self.gnd, value, fp, {"MPN": mpn})
        return ref

    def pull(self, net, rail=None, value="10k"):
        return self.r(net, rail or self.gnd, value)

    def pulls(self, nets, rail=None, value="10k"):
        """Four pulls to one rail in one array. Spare elements join the rail on both ends."""
        for i in range(0, len(nets), 4):
            four = (nets[i:i + 4] + [rail or self.gnd] * 4)[:4]
            n = {str(k + 1): x for k, x in enumerate(four)} | {str(8 - k): rail or self.gnd for k in range(4)}
            self.s.part(self.ref("RN"), "Device:R_Pack04", n, value, footprint="Resistor_SMD:R_Array_Convex_4x0402", fields={"MPN": f"EXB-28V{eseries(value)[:2]}{eseries(value)[3]}JX"})

    def u(self, lib_id, nets, value, ref=None, decouple=(), prefix="U", **k):
        ref = ref or self.ref(prefix)
        self.s.part(ref, lib_id, {str(a): b for a, b in nets.items()}, value, fields={"MPN": IC_MPN[value]}, **k)
        for rail in decouple:
            self.c(rail, "100nF")
        return ref

    def diode(self, k, a, value, lib_id="Diode:PMEG6010CEH", fp=None, mpn=None):
        ref = self.ref("D")
        self.s.two(ref, lib_id, k, a, value, fp if fp is not None else self.lib.get(lib_id)["footprint"], {"MPN": mpn or value})
        return ref

    def led(self, cathode, anode, name, part):
        self.s.two(self.ref("D"), "Device:LED", cathode, anode, name, "LED_SMD:LED_0603_1608Metric", {"MPN": part})

    def inductor(self, a, b, value, fp, mpn):
        self.s.two(self.ref("L"), "Device:L", a, b, value, fp, {"MPN": mpn})

    def conn(self, lib_id, nets, value, fp, mpn, prefix="J", **k):
        ref = self.ref(prefix)
        self.s.part(ref, lib_id, {str(a): b for a, b in nets.items()}, value, footprint=fp, fields={"MPN": mpn}, **k)
        return ref


def quad(b, gates, rail, value, lib_id):
    """Quad three-state buffers. gates: (input, enable, output). Spare gates are switched off."""
    gates = gates + [(b.gnd, rail, None)] * (-len(gates) % 4)
    for i in range(0, len(gates), 4):
        ref = b.ref("U")
        for k, (a, oe, y) in enumerate(gates[i:i + 4]):
            p = GATES[k]
            b.u(lib_id, {p[0]: a, p[1]: oe, p[2]: y}, value, ref=ref, unit=k + 1, footprint=TSSOP14)
        b.u(lib_id, {14: rail, 7: b.gnd}, value, ref=ref, unit=5, footprint=TSSOP14, decouple=(rail,))


def octal(b, pairs, oe1, oe2):
    """74LVC244: (input, output) pairs, four on each enable."""
    pins = [(2, 18), (4, 16), (6, 14), (8, 12), (17, 3), (15, 5), (13, 7), (11, 9)]
    pairs = pairs + [(b.gnd, None)] * (8 - len(pairs))
    nets = {1: oe1, 19: oe2, 20: b.v33, 10: b.gnd}
    for (i, o), (a, y) in zip(pins, pairs):
        nets[i], nets[o] = a, y
    b.u("74xx:74HC244", nets, "74LVC244PW", footprint="Package_SO:TSSOP-20_4.4x6.5mm_P0.65mm", decouple=(b.v33,))


def latches(b, bits, chain_in, rclk, oe, tag, tail=None):
    """A chain of 74HC595 latches. Outputs float while OE is high, so each one needs its own pull-down or an inactive default."""
    data = chain_in
    for i in range(0, len(bits), 8):
        nets = {14: data, 11: "S_SCK", 12: rclk, 13: oe, 10: b.v33, 16: b.v33, 8: b.gnd}
        nets.update(zip((15, 1, 2, 3, 4, 5, 6, 7), bits[i:i + 8]))
        last = i + 8 >= len(bits)
        data = tail if last else f"CHAIN_{tag}{i // 8}"
        nets[9] = data
        b.u("74xx:74HC595", nets, "74HC595PW", footprint="Package_SO:TSSOP-16_4.4x5mm_P0.65mm", decouple=(b.v33,))


def mux8(b, sel, common, ins, rail):
    """TMUX1108 eight-way switch. sel: A0, A1, A2."""
    pins = (4, 5, 6, 7, 12, 11, 10, 9)
    b.u("Analog_Switch:TMUX1108PW", {1: sel[0], 16: sel[1], 15: sel[2], 2: b.v33, 13: rail, 3: b.gnd, 14: b.gnd, 8: common, **dict(zip(pins, ins))},
        "TMUX1108PW", decouple=(rail,))


def boost(b, name, en, out, r1, r2, extra):
    """TPS61170 from 5V_IO, after its datasheet's typical circuit (SLVS789D)."""
    b.u(f"{LOCAL}:TPS61170", {6: "5V_IO", 5: en, 2: f"{name}_COMP", 4: f"{name}_SW", 1: f"{name}_FB", 3: "GND", 7: "GND"}, "TPS61170DRV")
    b.c("5V_IO", "10uF")
    b.inductor("5V_IO", f"{name}_SW", "10uH 1.3A", "Inductor_SMD:L_APV_ANR4020", "ANR4020T100M")
    b.diode(out, f"{name}_SW", "PMEG6010CEH")
    b.c(out, "4.7uF 50V"); b.c(out, "4.7uF 50V")
    b.r(f"{name}_COMP", f"{name}_CC", "10k"); b.c(f"{name}_CC", "4.7nF")
    b.r(out, f"{name}_FB", r1); b.r(f"{name}_FB", "GND", r2)
    if extra:
        bit, r3 = extra
        b.r(f"{name}_FB", f"{name}_FBX", r3)
        b.conn("Transistor_FET:2N7002", {1: bit, 2: "GND", 3: f"{name}_FBX"}, "2N7002", SOT23, "2N7002-7-F", prefix="Q")


LOCAL = "next_board"


def build(lib):
    b = Board(lib)
    root = b.sheet(NAME, "workbench-io next board", "Sheets are joined by global labels", (420, 330))
    root.text("Design only. Nothing has been built or tested. See docs/next-board.md.", 25.4, 40)
    L = LOCAL

    # ================================================================= computer side
    b.side(True)
    s = b.sheet("host_power", "Computer side: USB-C and power")
    b.group("usb")
    s.heading("USB-C to the computer")
    cc = {"A5": "CC1", "B5": "CC2", "A6": "USB_DP_C", "B6": "USB_DP_C", "A7": "USB_DM_C", "B7": "USB_DM_C", "A8": None, "B8": None, "SH": "GND_H"}
    usb_fp = "Connector_USB:USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal"
    b.conn("Connector:USB_C_Receptacle_USB2.0_16P", {**cc, **{p: "VBUS_C" for p in ("A4", "A9", "B4", "B9")}, **{p: "GND_H" for p in ("A1", "A12", "B1", "B12")}},
           "Computer", usb_fp, "USB4105-GF-A")
    b.r("CC1", "GND_H", "5.1k"); b.r("CC2", "GND_H", "5.1k"); b.r("CC1", "CC1_SENSE", "10k"); b.r("CC2", "CC2_SENSE", "10k")
    b.u("Power_Protection:USBLC6-2SC6", {1: "USB_DP_C", 6: "USB_DP", 3: "USB_DM_C", 4: "USB_DM", 2: "GND_H", 5: "VBUS_C"}, "USBLC6-2SC6")
    s.two(b.ref("F"), "Device:Polyfuse", "VBUS_C", "VBUS_H", "1.1 A hold, 6 V", "Fuse:Fuse_1206_3216Metric", {"MPN": "MF-NSMF110-2"})
    b.c("VBUS_H", "10uF"); b.c("VBUS_H", "100nF")
    s.heading("3.3 V")
    b.u("Regulator_Linear:AP7361C-33E", {1: "VBUS_H", 2: "GND_H", 3: "+3V3_H"}, "AP7361C-33E")
    b.c("+3V3_H", "10uF"); b.c("+3V3_H", "10uF")
    s.column()
    b.group("iso_power")
    s.heading("Isolated 5 V for the target side, switched on after start-up")
    b.u(f"{L}:TPS22950C", {2: "VBUS_H", 1: "ISO_PWR_EN", 4: "ISO_ILIM", 5: "VBUS_ISO", 6: None, 3: "GND_H"}, "TPS22950CDDC")
    b.r("ISO_ILIM", "GND_H", "1.5k"); b.pull("ISO_PWR_EN", value="100k")
    b.c("VBUS_ISO", "4.7uF")
    b.u("Converter_DCDC_Isolated:NXE2S0505MC", {1: "GND_H", 3: "VBUS_ISO", 7: "GND", 8: "5V_ISO", 14: None}, "NXE2S0505MC")
    b.c("5V_ISO", "4.7uF", "GND"); b.r("5V_ISO", "GND", "470", fp=R0603)
    b.diode("5V_IO", "5V_ISO", "PMEG6010CEH")
    s.column()
    s.heading("Power markers for the rule check")
    for n in ("VBUS_C", "VBUS_H", "GND_H", "DVDD", "VREG_AVDD", "5V_IO"):
        s.flag(n)

    s = b.sheet("controller", "Computer side: main controller", "", (594, 420))
    b.group("rp")
    s.heading("RP2350B")
    sym = lib.get("MCU_RaspberryPi:RP2350B")
    names = dict((n, m) for m, n in re.findall(r'\(name "([^"]*)".*?\(number "([^"]*)"', sym["block"], re.S))
    nets = {}
    for num in sym["pins"]:
        m = re.match(r"GPIO(\d+)", names[num])
        nets[num] = d.CONTROLLER[int(m[1])] if m else RP2350_PINS[names[num]]
    b.u("MCU_RaspberryPi:RP2350B", nets, "RP2350B", margin=25.4)
    s.column()
    s.heading("Core supply, as in the RP2350 hardware design guide")
    b.inductor("VREG_LX", "DVDD", "3.3uH", "Inductor_SMD:L_Abracon_AOTA-B201610S", "AOTA-B201610S3R3-101-T")
    b.c("DVDD", "4.7uF"); b.c("+3V3_H", "4.7uF"); b.r("+3V3_H", "VREG_AVDD", "33"); b.c("VREG_AVDD", "4.7uF")
    for _ in range(3):
        b.c("DVDD", "100nF")
    for _ in range(9):
        b.c("+3V3_H", "100nF")
    s.column()
    b.group("flash")
    s.heading("Flash, clock, USB and debug")
    b.u("Memory_Flash:W25Q32JVSS", {1: "QSPI_SS", 2: "QSPI_SD1", 3: "QSPI_SD2", 4: "GND_H", 5: "QSPI_SD0", 6: "QSPI_SCLK", 7: "QSPI_SD3", 8: "+3V3_H"}, "W25Q32JVSS", decouple=("+3V3_H",))
    b.r("+3V3_H", "QSPI_SS", "10k"); b.r("QSPI_SS", "BOOT", "1k"); b.r("+3V3_H", "RP_RUN", "10k")
    for net, label in (("BOOT", "BOOT"), ("RP_RUN", "RESET")):
        s.two(b.ref("SW"), "Switch:SW_Push", net, "GND_H", label, "Button_Switch_SMD:SW_SPST_PTS810", {"MPN": "PTS810SJG250SMTRLFS"})
    b.conn("Device:Crystal_GND24", {1: "XIN", 2: "GND_H", 3: "XTAL2", 4: "GND_H"}, "12 MHz", "Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm", "ABM8-272-T3", prefix="Y")
    b.r("XOUT", "XTAL2", "1k"); b.c("XIN", "15pF"); b.c("XTAL2", "15pF")
    b.r("RP_DP", "USB_DP", "27"); b.r("RP_DM", "USB_DM", "27")
    b.conn("Connector_Generic:Conn_01x03", {1: "RP_SWCLK", 2: "GND_H", 3: "RP_SWDIO"}, "Controller debug", "Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical", "TSW-103-07-G-S")
    s.column()
    b.group("host_ok")
    s.heading("HOST_OK: low in reset, while loading, or if the controller stops")
    b.r("+3V3_H", "HOST_OK", "4.7k")
    b.u(f"{L}:TPS3823", {3: "+3V3_H", 4: "HOST_WDI", 5: "+3V3_H", 1: "HOST_ALIVE", 2: "GND_H"}, "TPS3823-33DBV", decouple=("+3V3_H",))
    b.u("workbench_io:SN74LVC07A", {1: "RST_N", 2: "HOST_OK", 3: "HOST_ALIVE", 4: "HOST_OK", 5: "HOST_OK", 6: "LED_H_K", 9: "GND_H", 8: None, 11: "GND_H", 10: None,
                                    13: "GND_H", 12: None, 14: "+3V3_H", 7: "GND_H"}, "SN74LVC07APW", decouple=("+3V3_H",))
    b.u("workbench_io:SN74LVC1G38", {1: "OE_UI_N", 2: "+3V3_H", 4: "HOST_OK", 5: "+3V3_H", 3: "GND_H"}, "SN74LVC1G38DBV", decouple=("+3V3_H",))
    b.r("+3V3_H", "LED_H_A", "1k"); b.led("LED_H_A", "LED_H_K", "HOLD", "APT1608SYCK")
    b.pull("ENA", "+3V3_H")
    for n in ("RST_N", "SEL_RST_N", "SEL_INC", "ARM", "ARM_CLK"):
        b.pull(n)
    b.pull("OE_UI_N", "+3V3_H")

    s = b.sheet("slot", "Computer side: emulator slot and pad logic", "", (820, 420))
    b.group("slot")
    s.heading("Emulator daughterboard")
    nets = {c["contact"]: None if c["signal"] == "KEY" else {"3V3": "+3V3_H", "GND": "GND_H"}.get(c["signal"], c["signal"]) for c in CONTACTS}
    b.conn("emulator_daughterboard:Emulator_Daughterboard", nets, "Emulator daughterboard", lib.get("emulator_daughterboard:Emulator_Daughterboard")["footprint"], "", in_bom=False)
    b.c("+3V3_H", "10uF"); b.c("+3V3_H", "100nF"); b.r("C_CLK", "CLK", "33")
    for n in range(8):
        b.r(f"UO{n}", f"UO{n}_MON", "470")
    s.column()
    b.group("ui_gate")
    s.heading("Target inputs reach the emulator only after loading")
    octal(b, [(f"H_UI{n}", f"UI{n}") for n in range(8)], "OE_UI_N", "OE_UI_N")
    for n in range(8):
        b.r(f"C_UI{n}", f"UI{n}", "1k")
    s.column()
    b.group("uio_hold")
    s.heading("Two-way pads: idle level or pull-up from the controller")
    for n in range(8):
        b.r(f"HOLD{n}", f"UIO{n}", "2.2k")
    s.column()
    b.group("uio_detect")
    s.heading("An emulator low (under 0.34 V) is told apart from the returned weak low (0.5 V)")
    b.r("+3V3_H", "V034", "10k"); b.r("V034", "GND_H", "1.15k"); b.c("V034", "100nF")
    for n in range(0, 8, 2):
        b.u(f"{L}:TLV3502", {1: f"UIO{n}", 2: "V034", 7: f"US{n}", 3: f"UIO{n + 1}", 4: "V034", 6: f"US{n + 1}", 8: "+3V3_H", 5: "GND_H"}, "TLV3502DCN", decouple=("+3V3_H",))
    s.column()
    b.group("uio_return")
    s.heading("Returned level: weak low always, full drive only for an input pin")
    quad(b, [("GND_H", f"H_UR{n}", f"WEAK{n}") for n in range(8)], "+3V3_H", "74LVC125PW", "74xx:74LVC125")
    quad(b, [(f"H_UR{n}", f"PPEN{n}_N", f"STRONG{n}") for n in range(8)], "+3V3_H", "74LVC125PW", "74xx:74LVC125")
    s.column()
    for n in range(8):
        b.r(f"WEAK{n}", f"UIO{n}", "430"); b.r(f"STRONG{n}", f"UIO{n}", "100")
    b.pulls([f"PPEN{n}_N" for n in range(8)], "+3V3_H")

    # ================================================================= the barrier
    s = b.sheet("barrier", "Isolation barrier", "Functional isolation only. No working-voltage or safety rating is claimed", (594, 420))
    s.heading("Data. These outputs idle high when the other side is off")
    for i in range(6):
        b.group(f"iso{i}")
        fwd, back = d.TO_IO[3 * i:3 * i + 3], d.TO_HOST[3 * i:3 * i + 3]
        host = lambda n: n and n.replace("X_", "H_")
        io_ = lambda n: "X_" + n.replace("H_", "")
        ref = b.u("Isolator:ISO7763DBQ", {1: "+3V3_H", 8: "GND_H", 16: "+3V3", 9: "GND", 2: fwd[0], 3: fwd[1], 4: fwd[2], 15: io_(fwd[0]), 14: io_(fwd[1]), 13: io_(fwd[2]),
                                          12: back[0] or "GND", 11: back[1] or "GND", 10: back[2] or "GND", 5: host(back[0]), 6: host(back[1]), 7: host(back[2])}, "ISO7763DBQ")
        b.side(True); b.c("+3V3_H", "100nF"); b.side(False); b.c("+3V3", "100nF")
    s.column()
    b.group("iso6")
    s.heading("Permissions. These idle low")
    b.u("Isolator:ISO7762FDBQ", {1: "+3V3_H", 8: "GND_H", 16: "+3V3", 9: "GND", 2: "H_MOSI", 3: "ARM", 4: "ARM_CLK", 5: "HOST_OK", 15: "X_MOSI", 14: "X_ARM", 13: "X_ARM_CLK", 12: "X_HOST_OK",
                                 11: "OUT_EN", 10: "GND", 6: "OUT_EN_H", 7: None}, "ISO7762FDBQ")
    b.side(True); b.c("+3V3_H", "100nF"); b.side(False); b.c("+3V3", "100nF")

    # ================================================================= target side
    s = b.sheet("router", "Routing logic", "Gateware: hardware/next-board/gateware", (594, 420))
    b.group("fpga")
    sym = lib.get("FPGA_Lattice:ICE40HX4K-TQ144")
    names = dict((n, m) for m, n in re.findall(r'\(name "([^"]*)".*?\(number "([^"]*)"', sym["block"], re.S))
    nets = {}
    for num, p in sym["pins"].items():
        n, name = int(num), names[num]
        nets[num] = (d.FPGA.get(n) or d.FPGA_FIXED.get(n) or
                     {"GND": "GND", "VCC": "+1V2", "VCC_SPI": "+3V3", "VPP_2V5": "+3V3", "VCCPLL0": "VPLL0", "VCCPLL1": "VPLL1", "GNDPLL0": "GPLL0", "GNDPLL1": "GPLL1"}.get(name)
                     or ("+3V3" if name.startswith("VCCIO") else None))
    fpga = b.ref("U")
    for unit in range(1, 6):
        s.heading(f"iCE40HX4K, part {unit} of 5", 60)
        b.u("FPGA_Lattice:ICE40HX4K-TQ144", nets, "ICE40HX4K-TQ144", ref=fpga, unit=unit, margin=25.4)
        if unit in (2, 4):
            s.column()
    s.column()
    b.group("fpga_power")
    s.heading("Supplies")
    b.u("Regulator_Linear:AP2112K-1.2", {1: "+3V3", 2: "GND", 3: "+3V3", 4: None, 5: "+1V2"}, "AP2112K-1.2")
    b.c("+3V3", "1uF"); b.c("+1V2", "4.7uF")
    b.group("fpga")
    for _ in range(4):
        b.c("+1V2", "100nF")
    for _ in range(8):
        b.c("+3V3", "100nF")
    for n in (0, 1):
        b.r("+1V2", f"VPLL{n}", "100"); b.c(f"VPLL{n}", "4.7uF", f"GPLL{n}"); b.c(f"VPLL{n}", "100nF", f"GPLL{n}")
    b.pull("FPGA_CDONE", "+3V3", "4.7k"); b.pull("FPGA_CRESET", "GND")
    s.column()
    s.heading("Output requests pass only while OUT_EN is set")
    b.group("gate_uio")
    octal(b, [(f"Q_UIO{n}", f"DIR_UIO{n}") for n in range(8)], "OUT_EN_N", "OUT_EN_N"); b.pulls([f"DIR_UIO{n}" for n in range(8)])
    b.group("gate_uo")
    octal(b, [(f"Q_UO{n}", f"DIR_UO{n}") for n in range(8)], "OUT_EN_N", "OUT_EN_N"); b.pulls([f"DIR_UO{n}" for n in range(8)])
    b.group("gate_wide")
    octal(b, [(f"WD_EN_Q{n}", f"WD_EN{n}") for n in range(4)] + [(f"WL_ON_Q{n}", f"WL_ON{n}") for n in range(4)], "OUT_EN_N", "OUT_EN_N")
    b.pulls([f"WD_EN{n}" for n in range(4)] + [f"WL_ON{n}" for n in range(4)])
    for n in ("VPLL0", "VPLL1", "GPLL0", "GPLL1"):
        s.flag(n)

    s = b.sheet("io_controller", "I/O controller, settings and identity", "", (800, 420))
    b.group("mcu")
    s.heading("STM32G0B1")
    b.u("MCU_ST_STM32G0:STM32G0B1RETx", d.IO_MCU, "STM32G0B1RET6", margin=25.4)
    for _ in range(3):
        b.c("+3V3", "100nF")
    b.c("+3V3", "4.7uF"); b.c("IO_NRST", "100nF")
    b.conn("Connector_Generic:Conn_01x04", {1: "IO_SWCLK", 2: "GND", 3: "IO_SWDIO", 4: "IO_NRST"}, "I/O controller debug",
           "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical", "TSW-104-07-G-S")
    for net, name, part in (("LED_PD", "HIGH POWER", "APT1608LZGCK"), ("LED_ARM", "OUTPUTS ON", "APT1608SYCK"), ("LED_FAULT", "FAULT", "APT1608LSECK/J3-PRV")):
        b.r(net, f"{net}_A", "1k"); b.led("GND", f"{net}_A", name, part)
    s.column()
    b.group("latch_sig")
    s.heading("Signal settings: float until OUT_EN. The switches they drive have pull-downs inside")
    latches(b, d.SIGNAL_BITS, "S_MOSI", "RCLK_SIG_G", "OUT_EN_N", "S", "SIG_TAIL")
    b.pull("RCLK_SIG_G"); b.pull("RCLK_SIG")
    b.pulls([f"WT_EN{n}" for n in range(4)])
    s.column()
    b.group("latch_pwr")
    s.heading("Supply settings: copied and turned on by the guard")
    latches(b, d.POWER_BITS, "S_MOSI", "PWR_RCLK", "PWR_EN_N", "P")
    b.pull("PWR_RCLK")
    b.pulls([x for x in d.POWER_BITS if x])
    s.column()
    b.group("ident")
    s.heading("Adapter identity. Every contact is pulled up here and grounded or left open by the adapter")
    ids = [f"FID{n}" for n in range(7)] + [f"WID{n}" for n in range(7)]
    for k, head in enumerate(("F", "W")):
        q = "ID_Q" if k else "ID_LINK"
        b.u("74xx:74HC165", {1: "ID_LOAD_N", 2: "ID_CK", 15: "GND", 10: "GND" if k == 0 else "ID_LINK", 9: q, 7: None, 16: "+3V3", 8: "GND",
                             **dict(zip((11, 12, 13, 14, 3, 4, 5), [f"{head}ID{n}_R" for n in range(7)])), 6: "GND"}, "74HC165PW",
            footprint="Package_SO:TSSOP-16_4.4x5mm_P0.65mm", decouple=("+3V3",))
    b.pulls([f"{x}_R" for x in ids] , "+3V3", "47k")
    s.column()
    for x in ids:
        b.r(x, f"{x}_R", "1k")

    s = b.sheet("lockout", "Guard and output lock-out", "The guard alone can turn on a target supply or an output. Logic: gateware/guard.v", (700, 420))
    b.group("lockout")
    s.heading("PWR_OK: computer side healthy and I/O controller alive")
    b.r("+3V3", "PWR_OK", "4.7k")
    b.u(f"{L}:TPS3823", {3: "+3V3", 4: "IO_WDI", 5: "+3V3", 1: "IO_ALIVE", 2: "GND"}, "TPS3823-33DBV", decouple=("+3V3",))
    b.u("workbench_io:SN74LVC07A", {1: "X_HOST_OK", 2: "PWR_OK", 3: "IO_ALIVE", 4: "PWR_OK", 5: "MCU_OK", 6: "PWR_OK", 9: "GND", 8: None, 11: "GND", 10: None,
                                    13: "GND", 12: None, 14: "+3V3", 7: "GND"}, "SN74LVC07APW", decouple=("+3V3",))
    b.pull("MCU_OK"); b.pull("X_ARM_CLK")
    s.column()
    b.group("guard")
    s.heading("Guard. With no logic loaded its pins are weakly pulled up, so the 2.2 k resistors hold everything off")
    sym = lib.get("FPGA_Lattice:ICE40UP5K-SG48ITR")
    names = dict((n, m) for m, n in re.findall(r'\(name "([^"]*)".*?\(number "([^"]*)"', sym["block"], re.S))
    rail = {"GND": "GND", "VCC": "+1V2", "VCCPLL": "GUARD_PLL"}
    nets = {num: d.GUARD.get(int(num)) or d.GUARD_FIXED.get(int(num)) or rail.get(names[num]) or ("+3V3" if names[num][:3] in ("VCC", "VPP", "SPI") else None) for num in sym["pins"]}
    guard = b.ref("U")
    for unit in range(1, 5):
        b.u("FPGA_Lattice:ICE40UP5K-SG48ITR", nets, "ICE40UP5K-SG48", ref=guard, unit=unit, margin=25.4)
    for _ in range(4):
        b.c("+3V3", "100nF")
    b.c("+1V2", "100nF"); b.c("+1V2", "1uF"); b.r("+1V2", "GUARD_PLL", "100"); b.c("GUARD_PLL", "4.7uF")
    s.column()
    b.group("guard_flash")
    s.heading("Its own program memory. Only this socket can write it")
    b.u("Memory_Flash:W25Q32JVSS", {1: "GF_CS_N", 2: "GF_DO", 3: "+3V3", 4: "GND", 5: "GF_DI", 6: "GF_SCK", 7: "+3V3", 8: "+3V3"}, "W25Q32JVSS", decouple=("+3V3",))
    b.pull("GF_CS_N", "+3V3"); b.pull("GF_SCK", "+3V3"); b.pull("GUARD_CDONE", "+3V3", "4.7k"); b.pull("GUARD_CRESET", "+3V3"); b.c("GUARD_CRESET", "1uF")      # about 10 ms in reset while the supplies settle, datasheet section 4.6
    b.conn("Connector_Generic:Conn_01x06", {1: "GUARD_CRESET", 2: "GF_CS_N", 3: "GF_SCK", 4: "GF_DI", 5: "GF_DO", 6: "GND"}, "Guard program", "Connector_PinHeader_1.27mm:PinHeader_1x06_P1.27mm_Vertical", "GRPB061VWVN-RC")
    b.group("guard")
    s.heading("Every permission rests off")
    for n in ("OUT_EN", "VCCIO_EN", "V5SW_EN", "HV_EN"):
        b.pull(n, value="2.2k")
    b.pull("OUT_EN_N", "+3V3", "2.2k"); b.pull("PWR_EN_N", "+3V3", "2.2k"); b.pull("LOCK"); b.pull("GO")
    s.column()
    b.group("sense")
    s.heading("What the guard watches, by comparator: 0.40 V rising, 0.3945 V falling")
    for net in ("RAILS_OK", "PD_OK", "VL_SOURCE_OK", "VL_LOW_OK", "VCCIO_LIVE", "V5SW_LIVE_N", "HV_LIVE_N", "WINDOW_OK"):
        b.pull(net, "+3V3")
    # INA+ pulls OUTA low when its input is low. INB- pulls OUTB low when its input is high
    for a, outa, c, outb in (("VCCIO_T", "VCCIO_LIVE", "V5SW_T", "V5SW_LIVE_N"), ("PD_T", "PD_OK", "HV_DIV5", "HV_LIVE_N"), ("VLS_T", "VL_SOURCE_OK", "VLL_T", "VL_LOW_OK"), ("VP_T", "RAILS_OK", "VFP_T", "RAILS_OK"), ("VCL_LO", "RAILS_OK", "VCL_HI", "RAILS_OK")):
        b.u("workbench_io:TLV6700", {3: a, 4: c, 5: "+3V3", 2: "GND", 1: outa, 6: outb}, "TLV6700DDC", decouple=("+3V3",))
    b.r("VCC_IO", "VCCIO_T", "10k"); b.r("5V_SW", "V5SW_T", "10k")                   # anything above 0.4 V counts as powered
    for net, tap, top, low in d.TAPS:
        for one, two, value in ((net, tap, top), (tap, "GND", low)):
            b.r(one, two, value, mpn=f"ERA-2AEB{eseries(value.split()[0])}X" if "0.1%" in value else None)
    s.column()
    b.group("lockout")
    s.heading("Reference window: about 1.1 to 5.5 V, or no outputs")
    b.r("VREF", "VREF_R", "10k", fp=R0603)
    b.conn("Diode:BAT54S", {1: "GND", 2: "VFP", 3: "VREF_R"}, "BAT54S", SOT23, "BAT54S-7-F", prefix="D")
    mux8(b, ("VREF_A0", "VREF_A1", "GND"), "VREF_SEL", ["VREF_R", "VCC_IO", "HV_DIV5", "ALT_REF", "GND", "GND", "GND", "GND"], "5V_IO")
    b.r("VCC_HV", "HV_DIV5", "100k"); b.r("HV_DIV5", "GND", "24.9k")
    b.r("VREF_SEL", "UV_IN", "169k"); b.r("UV_IN", "GND", "100k"); b.c("UV_IN", "1nF")
    b.r("VREF_SEL", "OV_IN", "1.21M"); b.r("OV_IN", "GND", "100k"); b.c("OV_IN", "100nF")
    b.u("workbench_io:TLV6700", {3: "UV_IN", 4: "OV_IN", 5: "+3V3", 2: "GND", 1: "WINDOW_OK", 6: "WINDOW_OK"}, "TLV6700DDC", decouple=("+3V3",))
    b.r("VREF_SEL", "VREF_ADC", "100k"); b.r("VREF_ADC", "GND", "100k"); b.c("VREF_ADC", "100nF")

    # --- fast pins
    for bank, title in (("UIO", "Fast two-way pins"), ("UO", "Fast output pins"), ("UI", "Fast input pins")):
        s = b.sheet(f"fast_{bank.lower()}", title, "1.2 to 5 V. Contacts are meant to survive 24 V, powered or not: simulated only", (594, 420))
        if bank == "UI":
            b.group("ui_receive")
            s.heading("Eight receivers in one part")
            b.u("Logic_LevelTranslator:SN74LVC8T245", {1: "+3V3", 2: "GND", 22: "GND", 23: "VL", 24: "VL", 11: "GND", 12: "GND", 13: "GND",
                                                       **{3 + n: f"D_UI{n}" for n in range(8)}, **{21 - n: f"B_UI{n}" for n in range(8)}}, "SN74LXC8T245PW",
                footprint="Package_SO:TSSOP-24_4.4x7.8mm_P0.65mm", decouple=("+3V3", "VL"))
        for n in range(8):
            p = f"{bank}{n}"
            b.group(f"cell_{p}")
            s.heading(p, 70)
            if bank != "UI":
                b.r(f"D_{p}", f"A_{p}", "100")
                b.u("Logic_LevelTranslator:SN74LVC1T45DCK", {1: "+3V3", 2: "GND", 3: f"A_{p}", 4: f"B_{p}", 5: f"DIR_{p}", 6: "VL"}, "SN74LXC1T45DCK")
                b.c("VL", "100nF")
            # The strong clamp keeps the protector's own output pin in range until it opens. 110 ohm then keeps what it lets through
            # under 50 mA at the shifter, and the small clamp at the end holds the shifter and the pull-up switches
            b.r(f"B_{p}", f"N_{p}", "110", fp=R0603 if bank == "UI" else R0805)
            for k, a in (("VCLAMP", f"N_{p}"), (f"N_{p}", "GND")):
                b.diode(k, a, "NSR0530P2", "Device:D_Schottky", "Diode_SMD:D_SOD-923", "NSR0530P2T5G")
            b.conn("Diode:BAT54S", {1: "GND", 2: "VCLAMP", 3: f"B_{p}"}, "BAT54S", SOT23, "BAT54S-7-F", prefix="D")
            if bank == "UIO":
                b.r(f"PRA_{p}", "VL", "4.7k"); b.r(f"PRB_{p}", "VL", "2.2k")
            elif bank == "UI":
                b.r(f"PR_{p}", "VL", "10k")
            b.r(f"B_{p}", f"SV_{p}", "100k")
            b.r(f"S_{p}", f"P_{p}", "51", fp=R0805)
            if n % 2:
                s.column()
        for n in (0, 4):
            b.group(f"protect_{bank}{n}")
            s.heading(f"Protector for {bank}{n} to {bank}{n + 3}", 80)
            c = [f"{bank}{k}" for k in range(n, n + 4)]
            b.u(f"{L}:TMUX7462F", {**dict(zip((1, 4, 12, 9), [f"S_{x}" for x in c])), **dict(zip((16, 5, 13, 8), [f"N_{x}" for x in c])), 6: "+3V3", 7: None, 11: "VP", 14: "VFP",
                                   10: "FF_N", 2: "GND", 15: "GND", 3: "GND", 17: "GND"}, "TMUX7462FRRP")
            b.c("VP", "100nF 50V"); b.c("VFP", "100nF")
            for k in (n, n + 2):
                b.u(f"{L}:ESD2CAN24", {1: f"P_{bank}{k}", 2: f"P_{bank}{k + 1}", 3: "GND"}, "ESD2CAN24DBZ", prefix="D")
        b.group(f"pull_{bank}")
        sets = {"UIO": ("A", "B"), "UI": ("",)}.get(bank, ())
        for x in sets:
            for n in (0, 4):
                s.heading("Pull-up switches", 60)
                c = [f"{bank}{k}" for k in range(n, n + 4)]
                pre = f"P{x or 'U'}_"
                b.u("workbench_io:TMUX1511", {**dict(zip((2, 5, 9, 12), [f"PR{x}_{y}" for y in c])), **dict(zip((3, 6, 8, 11), [f"B_{y}" for y in c])),
                                              **dict(zip((1, 4, 10, 13), [pre + y for y in c])), 14: "+3V3", 7: "GND"}, "TMUX1511PW", decouple=("+3V3",))
        s.heading("Level survey with the pins floating", 60)
        k = {"UIO": 0, "UO": 1, "UI": 2}[bank]
        mux8(b, ("MUX_A0", "MUX_A1", "MUX_A2"), f"SURVEY{k}", [f"SV_{bank}{n}" for n in range(8)], "5V_IO")
        b.r(f"SURVEY{k}", "GND", "150k"); b.c(f"SURVEY{k}", "1nF")
        if k == 0:
            b.pull("FF_N", "+3V3", "1k")

    # --- wide pins
    s = b.sheet("wide", "Wide-voltage pins", "-12 to +24 V. Simulated only", (841, 420))
    b.group("wide_shared")
    s.heading("One protector for the four contacts", 80)
    b.u(f"{L}:TMUX7462F", {**dict(zip((1, 4, 12, 9), [f"WS{n}" for n in range(4)])), **dict(zip((16, 5, 13, 8), [f"WN{n}" for n in range(4)])), 6: "+3V3", 7: None, 11: "VP", 14: "VP",
                           10: "FF_N", 2: "VN", 15: "VN", 3: "GND", 17: "VN"}, "TMUX7462FRRP")
    b.c("VP", "100nF 50V"); b.c("VN", "100nF 50V")
    for n in (0, 2):
        b.u(f"{L}:ESD2CAN24", {1: f"P_W{n}", 2: f"P_W{n + 1}", 3: "GND"}, "ESD2CAN24DBZ", prefix="D")
    s.heading("Low level: ground, or VN for RS-232", 60)
    b.u(f"{L}:TMUX7219", {2: "GND", 8: "VN", 6: "VWL_NEG", 5: "+3V3", 1: "VWL", 4: "VP", 7: "VN", 3: "GND"}, "TMUX7219DGK")
    b.c("VP", "100nF 50V"); b.c("VN", "100nF 50V")
    s.heading("Receive threshold", 40)
    b.r("VTH_PWM", "VTH_F", "10k"); b.c("VTH_F", "1uF"); b.r("VTH_F", "VTH", "10k"); b.c("VTH", "100nF")
    for n in range(0, 4, 2):
        b.u(f"{L}:TLV3202", {3: f"W{n}_DIV", 2: "VTH", 1: f"W_RD{n}", 5: f"W{n + 1}_DIV", 6: "VTH", 7: f"W_RD{n + 1}", 8: "+3V3", 4: "GND"}, "TLV3202DGK", decouple=("+3V3",))
    s.column()
    for n in range(4):
        b.group(f"wide{n}")
        s.heading(f"W{n}: high, low or off", 60)
        b.u(f"{L}:TMUX7219", {2: "VWL", 8: "VWH", 6: f"WD_SEL{n}", 5: f"WD_EN{n}", 1: f"WD{n}", 4: "VP", 7: "VN", 3: "GND"}, "TMUX7219DGK")
        b.c("VP", "100nF 50V"); b.c("VN", "100nF 50V")
        b.r(f"WD{n}", f"WN{n}", "330", fp=R1206); b.c(f"WN{n}", "3.3nF 50V")
        b.r(f"WS{n}", f"P_W{n}", "22", fp=R1206)
        b.diode("VP", f"WN{n}", "PMEG6010CEH"); b.diode(f"WN{n}", "VN", "PMEG6010CEH")
        s.heading(f"W{n}: 5.1 k load or 1 k pull-up", 60)
        b.u(f"{L}:TMUX7219", {2: f"WLD{n}", 8: f"WPU{n}", 6: f"WT_SEL{n}", 5: f"WT_EN{n}", 1: f"WN{n}", 4: "VP", 7: "VN", 3: "GND"}, "TMUX7219DGK")
        b.r("VWH", f"WPU{n}", "1k", fp=R1206); b.r(f"WLD{n}", "GND", "5.1k", fp=R0603)
        s.column()
        s.heading(f"W{n}: strong pull-down, about 50 mA")
        b.diode(f"WQ{n}", f"WN{n}", "PMEG6010CEH")
        b.conn("Transistor_FET:BSS138", {1: f"WG{n}", 2: f"WE{n}", 3: f"WQ{n}"}, "BSS138", SOT23, "BSS138-7-F", prefix="Q")
        b.conn("Transistor_BJT:MMBT3904", {1: f"WE{n}", 2: "GND", 3: f"WG{n}"}, "MMBT3904", SOT23, "MMBT3904-7-F", prefix="Q")
        b.r(f"WL_ON{n}", f"WG{n}", "1k"); b.r(f"WE{n}", "GND", "12", fp=R0603)
        s.heading(f"W{n}: receiver divider, 0.1 %")
        b.r(f"WN{n}", f"W{n}_DIV", "330k 0.1%", mpn="ERA-3AEB334V", fp=R0603); b.c(f"W{n}_DIV", "10pF")
        b.r(f"W{n}_DIV", "GND", "43k 0.1%", mpn="ERA-2AEB433X"); b.r(f"W{n}_DIV", "+3V3", "43k 0.1%", mpn="ERA-2AEB433X")
        s.column()

    # --- supplies
    s = b.sheet("supplies", "Target-side supplies", "", (920, 420))
    b.group("pd")
    s.heading("USB-C power input. 9 to 15 V at up to 3 A, or nothing", 90)
    nets = {"A5": "PD_CC1", "B5": "PD_CC2", "A6": None, "B6": None, "A7": None, "B7": None, "A8": None, "B8": None, "SH": "GND", **{p: "PD_VBUS" for p in ("A4", "A9", "B4", "B9")},
            **{p: "GND" for p in ("A1", "A12", "B1", "B12")}}
    b.conn("Connector:USB_C_Receptacle_USB2.0_16P", nets, "Power", usb_fp, "USB4105-GF-A")
    b.diode("PD_VBUS", "GND", "SMAJ18A", "Diode:SMAJ18A")
    b.c("PD_VBUS", "1uF 50V"); b.c("PD_CC1", "1nF"); b.c("PD_CC2", "1nF")
    b.u("Interface_USB:CYPD3177-24LQ", {1: "PD_MIN", 2: "PD_MAX", 3: "PD_GATE", 4: "PD_SAFE_N", 5: "PD_ISNK", 6: "GND", 7: "PD_INT_N", 8: None, 9: "PD_FAULT_RAW", 10: None, 11: "PD_VOUT",
                                        12: "PD_SDA", 13: "PD_SCL", 14: "PD_CC2", 15: "PD_CC1", 16: None, 17: None, 18: "PD_VBUS", 19: "GND", 20: None, 21: None, 22: "GND", 23: "PD_3V3",
                                        24: "PD_1V8", 25: "GND"}, "CYPD3177")
    b.c("PD_3V3", "1uF"); b.c("PD_1V8", "1uF"); b.c("PD_VBUS", "100nF 50V"); b.r("VPD", "PD_VOUT", "10", fp=R0603)
    s.column()
    s.heading("Straps: at least 9 V, at most 15 V, 2 A")
    b.r("PD_3V3", "PD_MIN", "5.1k"); b.r("PD_MIN", "GND", "1k"); b.r("PD_3V3", "PD_MAX", "5.1k"); b.r("PD_MAX", "GND", "5.1k")
    b.r("PD_3V3", "PD_ISNK", "5.1k"); b.r("PD_ISNK", "GND", "2.4k")
    b.pull("PD_INT_N", "+3V3"); b.pull("PD_SDA", "+3V3", "4.7k"); b.pull("PD_SCL", "+3V3", "4.7k"); b.pull("PD_SAFE_N", "+3V3"); b.r("PD_FAULT_RAW", "PD_FAULT", "1k")
    b.r("PD_GATE", "PD_G", "1k"); b.r("PD_VBUS", "PD_G", "49.9k")
    b.u(f"{L}:AO4407A", {1: "PD_VBUS", 2: "PD_VBUS", 3: "PD_VBUS", 4: "PD_G", 5: "VPD", 6: "VPD", 7: "VPD", 8: "VPD"}, "AO4407A", prefix="Q")
    b.group("buck")
    s.heading("5.4 V from the power input, joined to 5V_IO through a diode", 80)
    b.u("Regulator_Switching:LMR33630ADDA", {1: "GND", 2: "VPD", 3: "VPD", 4: "PG_5V", 5: "BUCK_FB", 6: "BUCK_VCC", 7: "BUCK_BT", 8: "BUCK_SW", 9: "GND"}, "LMR33630ADDA")
    b.c("VPD", "10uF 50V"); b.c("VPD", "10uF 50V"); b.c("VPD", "100nF 50V"); b.c("BUCK_VCC", "1uF"); b.c("BUCK_BT", "100nF", "BUCK_SW")
    b.inductor("BUCK_SW", "5V_PD", "8.2uH 4A", "Inductor_SMD:L_Coilcraft_XAL6060-XXX", "XAL6060-822MEC")
    for _ in range(4):
        b.c("5V_PD", "22uF")
    b.r("5V_PD", "BUCK_FB", "100k"); b.r("BUCK_FB", "GND", "22.6k"); b.pull("PG_5V", "+3V3")
    b.diode("5V_IO", "5V_PD", "PMEG045V050EPD", "Device:D_Schottky", "Diode_SMD:D_SMA", "SK54A")
    b.c("5V_IO", "22uF"); b.c("5V_IO", "22uF")
    s.column()
    b.group("logic_supply")
    s.heading("3.3 V")
    b.u("Regulator_Linear:AP2112K-3.3", {1: "5V_IO", 2: "GND", 3: "5V_IO", 4: None, 5: "+3V3"}, "AP2112K-3.3")
    b.c("5V_IO", "1uF"); b.c("+3V3", "10uF")
    b.group("vp")
    s.heading("VP, 26 V, for the protectors and wide pins", 60)
    boost(b, "VP", "VP_EN", "VP", "205k", "10k 1%", None)
    b.pull("VP_EN", "+3V3", "100k")
    b.group("vfp")
    s.heading("VFP, 5.3 V: where the fast protectors open", 60)
    b.r("VP", "VFP", "10k", fp=R1206)
    b.u(f"{L}:TLV431", {1: "VFP_R", 2: "VFP", 3: "GND"}, "TLV431BDBZ"); b.r("VFP", "VFP_R", "33.2k 0.1%", mpn="ERA-2AEB3322X"); b.r("VFP_R", "GND", "10.2k 0.1%", mpn="ERA-2AEB1022X"); b.c("VFP", "10uF"); b.c("VFP", "10uF")
    s.column()
    b.group("vclamp")
    s.heading("VCLAMP, 5.2 V: takes the current of a fault, 0.5 A", 60)
    b.r("VP", "VCLAMP", "10k", fp=R1206)
    b.u(f"{L}:TLV431", {1: "VCL_R", 2: "VCL_B", 3: "GND"}, "TLV431BDBZ"); b.r("VCLAMP", "VCL_R", "32.4k 0.1%", mpn="ERA-2AEB3242X"); b.r("VCL_R", "GND", "10.2k 0.1%", mpn="ERA-2AEB1022X")
    b.c("VCLAMP", "470pF", "VCL_R"); b.r("VCLAMP", "VCL_B", "1k")
    b.conn("Transistor_BJT:Q_PNP_BCE", {1: "VCL_B", 2: "GND", 3: "VCLAMP"}, "MJD45H11", "Package_TO_SOT_SMD:TO-252-2", "MJD45H11T4G", prefix="Q")
    for _ in range(6):
        b.c("VCLAMP", "22uF")
    s.column()
    b.group("vn")
    s.heading("VN, -14.4 V", 70)
    b.u(f"{L}:TPS63700", {5: "5V_IO", 3: "VN_VIN", 4: "VN_EN", 1: "VN_COMP", 10: "VN_REF", 6: "VN_SW", 8: "VN", 9: "VN_FB", 2: "GND", 7: "GND", 11: "GND"}, "TPS63700DRC")
    b.r("5V_IO", "VN_VIN", "10"); b.c("VN_VIN", "100nF"); b.c("5V_IO", "10uF"); b.c("VN_COMP", "4.7nF"); b.c("VN_REF", "220nF"); b.pull("VN_EN", "+3V3", "100k")
    b.inductor("VN_SW", "GND", "10uH 1.3A", "Inductor_SMD:L_APV_ANR4020", "ANR4020T100M")
    b.diode("VN_SW", "VN", "PMEG6010CEH")
    b.r("VN_REF", "VN_FB", "118k"); b.r("VN_FB", "VN", "1.4M"); b.c("VN_FB", "10pF", "VN"); b.c("VN", "4.7uF 50V"); b.c("VN", "4.7uF 50V"); b.c("VN", "4.7uF 50V")
    b.group("vwh")
    s.heading("VWH, 3.3 to 24 V high level of the wide pins, set by VWH_DAC", 60)
    b.u(f"{L}:TPS7A4901", {8: "VP", 5: "VWH_EN", 6: "VWH_NR", 3: None, 7: None, 1: "VWH", 2: "VWH_FB", 4: "GND", 9: "GND"}, "TPS7A4901DGN")
    b.c("VP", "1uF 50V"); b.c("VWH_NR", "4.7nF"); b.c("VWH", "4.7uF 50V"); b.r("VWH", "VWH_FB", "100k"); b.r("VWH_FB", "GND", "7.68k"); b.r("VWH_FB", "VWH_DAC", "15.8k")
    s.column()
    b.group("vl")
    s.heading("VL, 1.1 to 5.25 V for the fast pins, set by VL_DAC", 60)
    b.u(f"{L}:TPS631000", {4: "5V_IO", 5: "VL_EN", 6: "GND", 3: "VL_L1", 1: "VL", 8: "VL_FB", 2: "VL_L2", 7: "GND"}, "TPS631000DRL")
    b.c("5V_IO", "10uF"); b.inductor("VL_L1", "VL_L2", "1uH 4A", "Inductor_SMD:L_1008_2520Metric", "DFE252012P-1R0M=P2"); b.c("VL", "22uF"); b.c("VL", "22uF")
    b.r("VL", "VL_FB", "412k"); b.r("VL_FB", "GND", "49.9k"); b.r("VL_FB", "VL_DAC", "330k"); b.c("VL", "10pF", "VL_FB")
    b.group("vccio")
    s.heading("VCC_IO for the target, same voltage as the pins, 2.5 V and up: the switch needs 1.8 V", 60)
    b.u(f"{L}:TPS22950C", {2: "VL", 1: "VCCIO_EN", 4: "VCCIO_LIM", 5: "VCC_IO", 6: "SUP_FLT_N", 3: "GND"}, "TPS22950CDDC")
    b.r("VCCIO_LIM", "GND", "2.21k"); b.pull("SUP_FLT_N", "+3V3", "4.7k"); b.c("VCC_IO", "4.7uF"); b.r("VCC_IO", "GND", "10k"); b.diode("VCC_IO", "GND", "SMAJ5.0A", "Diode:SMAJ5.0A")
    b.group("v5sw")
    s.heading("5V_SW for adapters", 60)
    b.u(f"{L}:TPS2553", {1: "5V_IO", 3: "V5SW_EN", 5: "V5SW_LIM", 6: "5V_SW", 4: "SUP_FLT_N", 2: "GND"}, "TPS2553-1DBV")
    b.r("V5SW_LIM", "GND", "49.9k"); b.c("5V_SW", "4.7uF"); b.r("5V_SW", "GND", "10k"); b.diode("5V_SW", "GND", "SMAJ5.0A", "Diode:SMAJ5.0A")
    s.column()
    b.group("hv")
    s.heading("VCC_HV, 12 or 24 V for the target", 60)
    boost(b, "HV", "HV_EN", "HV_RAW", "187k", "20.5k", ("HV_24", "19.1k"))
    b.u("Power_Management:TPS26600PWP", {1: "HV_RAW", 2: "HV_RAW", 3: "GND", 4: None, 5: "GND", 6: "GND", 7: "HV_SHDN_N", 8: "GND", 9: "GND", 10: None, 11: "HV_LIM", 12: "HV_RAMP", 13: None,
                                         14: "HV_FLT_N", 15: "VCC_HV", 16: "VCC_HV", 17: "GND"}, "TPS26600PWP")
    b.r("HV_EN", "HV_SHDN_N", "10k"); b.r("HV_LIM", "GND", "88.7k"); b.pull("HV_FLT_N", "+3V3"); b.c("HV_RAMP", "100nF"); b.c("HV_RAW", "1uF 50V"); b.c("VCC_HV", "1uF 50V")
    b.r("VCC_HV", "GND", "47k", fp=R0603); b.diode("VCC_HV", "GND", "SMAJ28A", "Diode:SMAJ28A")
    s.column()
    b.group("rails")
    s.heading("Supply readings")
    mux8(b, ("MUX_A0", "MUX_A1", "MUX_A2"), "RAIL_ADC", ["RM_VL", "RM_VCCIO", "RM_5V", "RM_HV", "RM_VP", "RM_VN", "RM_VWH", "RM_VPD"], "+3V3")
    b.c("RAIL_ADC", "1nF")
    for net, tap, top in (("VL", "RM_VL", "20k"), ("VCC_IO", "RM_VCCIO", "20k"), ("5V_SW", "RM_5V", "20k"), ("VCC_HV", "RM_HV", "200k"), ("VP", "RM_VP", "200k"), ("VWH", "RM_VWH", "200k"),
                          ("VPD", "RM_VPD", "200k")):
        b.r(net, tap, top); b.r(tap, "GND", "20k")
    b.r("VN", "RM_VN", "200k"); b.r("RM_VN", "+3V3", "20k")
    s.column()
    s.heading("Power markers for the rule check")
    for n in ("PD_VBUS", "VPD", "VP", "VN", "VFP", "VN_VIN", "HV_RAW"):
        s.flag(n)

    # --- connectors
    s = b.sheet("connectors", "Headers and Ethernet", "Each contact is on one connector only", (594, 420))
    contact = lambda n: f"P_{n}" if n in d.FAST + d.WIDE else None if n == "KEY" else n
    b.group("fast_header")
    s.heading("Fast header. Contact 16 is the key", 110)
    b.conn("Connector_Generic:Conn_02x25_Odd_Even", {i + 1: f"F{n}" if n.startswith("ID") else contact(n) for i, n in enumerate(d.FAST_HEADER)}, "FAST PINS 1.2-5 V",
           "Connector_IDC:IDC-Header_2x25_P2.54mm_Vertical", "SBH11-PBPC-D25-ST-BK")
    b.group("wide_header")
    s.heading("Wide-voltage header, a socket so that no fast adapter fits. Contact 12 is the key", 60)
    b.conn("Connector_Generic:Conn_02x10_Odd_Even", {i + 1: f"W{n}" if n.startswith("ID") else contact(n) for i, n in enumerate(d.WIDE_HEADER)}, "WIDE PINS -12 to +24 V",
           "Connector_PinSocket_2.54mm:PinSocket_2x10_P2.54mm_Vertical", "SSW-110-01-G-D")
    s.column()
    b.group("rj45")
    s.heading("10BASE-T, transmit only. No link pulses and no receiver", 70)
    b.conn("Transistor_FET:2N7002", {1: "TX_EN", 2: "GND", 3: "TX_EN_N"}, "2N7002", SOT23, "2N7002-7-F", prefix="Q")
    b.pull("TX_EN"); b.pull("TX_EN_N", "+3V3")
    quad(b, [("TXP", "TX_EN_N", "TXP_A"), ("TXP", "TX_EN_N", "TXP_B"), ("TXN", "TX_EN_N", "TXN_A"), ("TXN", "TX_EN_N", "TXN_B")], "5V_IO", "SN74LV4T125PW", "74xx:SN74LV4T125")
    for x in ("TXP", "TXN"):
        for y in "AB":
            b.r(f"{x}_{y}", f"{x}_J", "78.7", fp=R0603)
    b.conn("Connector:RJ45_Hanrun_HR911105A_Horizontal", {1: "TXP_J", 2: "TXN_J", 3: None, 6: None, 4: "TX_CT", 5: None, 7: None, 8: "GND", 9: None, 10: None, 11: None, 12: None, "SH": "GND"},
           "10BASE-T TX", "Connector_RJ:RJ45_Hanrun_HR911105A_Horizontal", "HR911105A")
    b.c("TX_CT", "100nF")
    bring_up(b)
    return b


def test_header(b, title):
    """Eight pairs at 0.1 inch: the signal behind its own resistor, and ground beside it."""
    nets = {}
    for k, (_, source, value) in enumerate(d.TEST_HEADERS[title]):
        tap = f"TP_{title}{k}"
        b.r(source, tap, value)
        nets[2 * k + 1], nets[2 * k + 2] = tap, b.gnd
    b.conn("Connector_Generic:Conn_02x08_Odd_Even", nets, f"{title} test", "Connector_PinHeader_2.54mm:PinHeader_2x08_P2.54mm_Vertical", "TSW-108-07-G-D")


def bring_up(b):
    """Lights and test headers. They only listen: a buffer or a resistor stands between them and every line."""
    b.side(True)
    s = b.sheet("lights", "Computer side: lights and test headers", "The light controller cannot reach a target line, a permission or a supply switch", (820, 420))
    b.group("light_mcu")
    s.heading("Light controller, the same part as on the first board", 120)
    pins = b.lib.get("MCU_ST_STM32C0:STM32C031C6Tx")["pins"]
    b.u("MCU_ST_STM32C0:STM32C031C6Tx", {p: d.LIGHT_MCU.get(int(p)) for p in pins}, "STM32C031C6T6", margin=30.48)
    b.c("+3V3_H", "100nF"); b.c("+3V3_H", "4.7uF"); b.c("LIGHT_NRST", "100nF")
    b.r("UO3_MON", "UO3_RX", "1k")                          # both controllers may drive this line
    b.conn("Connector_Generic:Conn_01x04", {1: "LIGHT_CK_J", 2: "GND_H", 3: "LIGHT_IO_J", 4: "LIGHT_RST_J"}, "Lights debug", "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical", "TSW-104-07-G-S")
    b.r("LIGHT_CK_J", "LIGHT_SWCLK", "100"); b.r("LIGHT_IO_J", "LIGHT_SWDIO", "100"); b.r("LIGHT_RST_J", "LIGHT_NRST", "1k")
    s.column()
    b.group("light_uio")
    s.heading("UIO through a one-way buffer, so nothing here loads or drives it")
    octal(b, [(f"UIO{n}", f"UIO{n}_B") for n in range(8)], "GND_H", "GND_H")
    b.group("light_ui")
    for n in range(8):
        b.r(f"UI{n}", f"UI{n}_T", "1k")
    b.group("light_link")
    s.heading("Clock, reset, permissions and the link to the I/O controller")
    for _, n in d.LINK:
        b.r(n, f"{n}_P", "1k") if n in ("RST_N", "HOST_OK", "OUT_EN_H") else None      # beside a permission: a solder bridge at the buffer cannot move it
    octal(b, [(f"{n}_P" if n in ("RST_N", "HOST_OK", "OUT_EN_H") else n, f"{n}_B") for _, n in d.LINK], "GND_H", "GND_H")
    s.column()
    b.group("light_rows")
    s.heading("Columns of lights: off until the light controller runs", 100)
    for k in range(4):
        b.conn("Transistor_FET:Q_NMOS_GSD", {1: f"LR{k}", 2: "GND_H", 3: f"LRK{k}"}, "DMG2302UK", SOT23, "DMG2302UK-7", prefix="Q")
        b.pull(f"LR{k}")
    for n in range(8):
        b.r(f"LC{n}", f"LC{n}_A", "150")
    b.group("light_grid")
    for k, column in enumerate(d.LIGHT_GRID):
        s.column()
        s.heading(("UIO", "UO", "UI", "Protocol and result")[k])
        for n, name in enumerate(column):
            anode = f"LC{n}_A"
            if name == "FAIL":                              # red needs less voltage, so it gets more resistance
                b.r(anode, "FAIL_A", "120"); anode = "FAIL_A"
            b.led(f"LRK{k}", anode, f"{name} light", {"PASS": "APT1608LZGCK", "FAIL": "APT1608LSECK/J3-PRV"}.get(name, "APT1608LVBC/D"))
    s.column()
    b.group("light_plain")
    s.heading("Lights that need no firmware")
    for net, name, r in (("VBUS_H", "5V", "1k"), ("+3V3_H", "3V3", "150"), ("RST_N_B", "RUN", "150"), ("OUT_EN_H_B", "ARMED", "150")):
        b.r(net, f"L_{name}", r); b.led("GND_H", f"L_{name}", f"{name} light", "APT1608LZGCK")
    s.column()
    for title in ("UIO", "UO", "UI", "LINK"):
        b.group(f"test_{title.lower()}")
        s.heading(f"{title} test header", 120)
        test_header(b, title)
        if title == "UO":
            s.column()

    b.side(False)
    s = b.sheet("test_points", "Target side: test headers", "For a meter or a logic analyser. Do not feed a voltage in", (594, 420))
    b.group("test_state")
    s.heading("What the guard sees and allows, through a one-way buffer", 120)
    for _, n in d.GUARD_TAPS:
        b.r(n, f"{n}_P", "1k")
    octal(b, [(f"{n}_P", f"{n}_B") for _, n in d.GUARD_TAPS], "GND", "GND")
    s.column()
    test_header(b, "STATE")
    s.column()
    b.group("test_rails")
    s.heading("Supplies, each behind a resistor", 120)
    test_header(b, "RAILS")


CONTACTS = list(csv.DictReader(open(HERE.parent / "daughterboard/contacts.csv")))


def library(folder):
    return Library({LOCAL: str(Path(folder) / "NextBoard.kicad_sym"), "workbench_io": str(HERE.parent / "lib/workbench_io.kicad_sym"),
                    "emulator_daughterboard": str(HERE.parent / "daughterboard/emulator_daughterboard.kicad_sym")})


def generate(out):
    out = Path(out)
    (out / "gateware").mkdir(parents=True, exist_ok=True)
    (out / "NextBoard.kicad_sym").write_text(symbols(), encoding="utf-8")
    b = build(library(out))
    for s in b.sheets:
        s.write(str(out / f"{s.name}.kicad_sch"), b.sheets[1:] if s.name == NAME else (), date="2027-01-02")
    (out / "sym-lib-table").write_text('(sym_lib_table\n  (version 7)\n' + "".join(
        f'  (lib (name "{n}")(type "KiCad")(uri "${{KIPRJMOD}}/{u}")(options "")(descr ""))\n' for n, u in
        ((LOCAL, "NextBoard.kicad_sym"), ("workbench_io", "../lib/workbench_io.kicad_sym"), ("emulator_daughterboard", "../daughterboard/emulator_daughterboard.kicad_sym"))) + ")\n")
    (out / "fp-lib-table").write_text('(fp_lib_table\n  (version 7)\n  (lib (name "emulator_daughterboard")(type "KiCad")'
                                      '(uri "${KIPRJMOD}/../daughterboard/emulator_daughterboard.pretty")(options "")(descr ""))\n)\n')
    (out / f"{NAME}.kicad_pro").write_text(project(NAME), encoding="utf-8")
    (out / "gateware/pins.pcf").write_text(d.pcf(), encoding="utf-8")
    (out / "gateware/guard.pcf").write_text(d.guard_pcf(), encoding="utf-8")
    (out / "gateware/adapters.vh").write_text(d.permits(), encoding="utf-8")
    return b


DOC = HERE.parent.parent / "docs/next-board.md"


def tables():
    """The generated parts of docs/next-board.md: {marker: text}."""
    from check import budget
    from routes import summary
    head = []
    for name, h in (("Fast header, 50 contacts", d.FAST_HEADER), ("Wide header, 20 contacts", d.WIDE_HEADER)):
        n = len(h) // 2
        head += [f"**{name}.**", ""]
        for start in range(0, n, 13):
            cols = range(start, min(n, start + 13))
            cell = lambda i: "no pin" if h[i] == "KEY" else h[i]
            if name.startswith("Wide"):                         # a socket is numbered from the other end
                cols = range(n - 1, -1, -1)
            head += ["| | " + " | ".join("" for _ in cols) + " |", "|---|" + "---|" * len(cols),
                     "| " + f"{2 * cols[0] + 2}–{2 * cols[-1] + 2} | " + " | ".join(cell(2 * k + 1) for k in cols) + " |",
                     "| " + f"{2 * cols[0] + 1}–{2 * cols[-1] + 1} | " + " | ".join(cell(2 * k) for k in cols) + " |", ""]
    ad = ["| Adapter | Connector | Header | Grounded ID contacts | Supplies it may use | Programs |", "|---|---|---|---|---|---|"]
    for a in d.adapters():
        ad.append(f"| {'**' + a['adapter'] + '**' if a['set'] else a['adapter']} | {a['connector']} | {a['header']} | {a['grounded']} | {(a['supplies'].replace(' ', ', ') or 'none') + (', 3.3 V only' if a['volts'] else '')} | {', '.join(f'`{p}`' for p in a['programs'].split())} |")
    return {"headers": "\n".join(head[:-1]), "adapters": "\n".join(ad), "power": "\n".join(budget()[0]), "routes": "\n".join(summary())}


def document(text):
    for k, v in tables().items():
        text, n = re.subn(rf"<!-- {k} -->\n.*?<!-- end -->", lambda m: f"<!-- {k} -->\n{v}\n<!-- end -->", text, count=1, flags=re.S)
        assert n == 1, f"docs/next-board.md has no {k} marker"
    return text


def main():
    bad = d.check()
    if bad:
        raise SystemExit("\n".join(bad))
    if "--check" not in sys.argv:
        generate(HERE)
        DOC.write_text(document(DOC.read_text(encoding="utf-8")), encoding="utf-8")
        return 0
    with tempfile.TemporaryDirectory() as t:
        generate(t)
        stale = [str(p.relative_to(t)) for p in Path(t).rglob("*") if p.is_file() and
                 not ((HERE / p.relative_to(t)).is_file() and filecmp.cmp(p, HERE / p.relative_to(t), shallow=False))]
    if DOC.read_text(encoding="utf-8") != document(DOC.read_text(encoding="utf-8")):
        stale.append("docs/next-board.md")
    if stale:
        print("out of date: " + ", ".join(sorted(stale)))
    return bool(stale)


if __name__ == "__main__":
    raise SystemExit(main())
