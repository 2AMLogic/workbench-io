#!/usr/bin/env python3
"""Compare the symbols, footprints and daughterboard contacts with the datasheets. Needs kicad-cli.

  check_pinouts.py

The tables here were copied from the full datasheets on 2026-12-28 by someone other than the person who drew the
symbols, except where a comment says otherwise (revisions and pages: docs/schematics.md). This reads the netlist KiCad exports, so it checks what is on the
board: every part with an ordering code below uses the symbol and footprint named here, the symbol has the datasheet's
pins, and the footprint's pads lie where the package drawing puts them. check_safety.py tests what each pin connects to.
Documents only: nothing was measured. Set KICAD_SYMBOL_DIR and KICAD_FOOTPRINT_DIR when KiCad is not in its macOS place.
"""
import csv, os, re, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "lib"))
from kisch import Library, block  # noqa: E402

FOOTPRINTS = os.environ.get("KICAD_FOOTPRINT_DIR", "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints")
FAIL, COUNT = [], 0
I, O, OC, P, B, X = "input", "output", "open_collector", "power_in", "bidirectional", "passive"
# Pin tables: ordering code -> (symbol, footprint, pin -> (datasheet name, type)). ~{x} is the datasheet's overbar.
# The types are the ones this design needs from the datasheet (open-drain outputs drawn as open collectors, switch and
# reference pins as passive); the two KiCad library symbols keep KiCad's own types.
PARTS = {
    "SN74LVC1G38DBV": ("workbench_io:SN74LVC1G38", "Package_TO_SOT_SMD:SOT-23-5",
                       {"1": ("A", I), "2": ("B", I), "3": ("GND", P), "4": ("Y", OC), "5": ("VCC", P)}),
    "SN74LVC07APW": ("workbench_io:SN74LVC07A", "Package_SO:TSSOP-14_4.4x5mm_P0.65mm",
                     {"1": ("1A", I), "2": ("1Y", OC), "3": ("2A", I), "4": ("2Y", OC), "5": ("3A", I), "6": ("3Y", OC), "7": ("GND", P),
                      "8": ("4Y", OC), "9": ("4A", I), "10": ("5Y", OC), "11": ("5A", I), "12": ("6Y", OC), "13": ("6A", I), "14": ("VCC", P)}),
    "SN74LVC1G74DCU": ("workbench_io:SN74LVC1G74", "Package_SO:VSSOP-8_2.3x2mm_P0.5mm",
                       {"1": ("CLK", I), "2": ("D", I), "3": ("~{Q}", O), "4": ("GND", P), "5": ("Q", O), "6": ("~{CLR}", I), "7": ("~{PRE}", I),
                        "8": ("VCC", P)}),
    "TLV6700DDC": ("workbench_io:TLV6700", "Package_TO_SOT_SMD:SOT-23-6",
                   {"1": ("OUTA", OC), "2": ("GND", P), "3": ("INA+", I), "4": ("INB-", I), "5": ("VDD", P), "6": ("OUTB", OC)}),
    "TMUX1511PW": ("workbench_io:TMUX1511", "Package_SO:TSSOP-14_4.4x5mm_P0.65mm",
                   {"1": ("SEL1", I), "2": ("S1", X), "3": ("D1", X), "4": ("SEL2", I), "5": ("S2", X), "6": ("D2", X), "7": ("GND", P),
                    "8": ("D3", X), "9": ("S3", X), "10": ("SEL3", I), "11": ("D4", X), "12": ("S4", X), "13": ("SEL4", I), "14": ("VDD", P)}),
    "TPS3808G33DBV": ("workbench_io:TPS3808", "Package_TO_SOT_SMD:SOT-23-6",
                      {"1": ("~{RESET}", OC), "2": ("GND", P), "3": ("~{MR}", I), "4": ("CT", X), "5": ("SENSE", I), "6": ("VDD", P)}),
    "PCA9306DCU": ("workbench_io:PCA9306", "Package_SO:VSSOP-8_2.3x2mm_P0.5mm",
                   {"1": ("GND", P), "2": ("VREF1", X), "3": ("SCL1", B), "4": ("SDA1", B), "5": ("SDA2", B), "6": ("SCL2", B), "7": ("VREF2", X),
                    "8": ("EN", I)}),
    "USBLC6-2SC6": ("Power_Protection:USBLC6-2SC6", "Package_TO_SOT_SMD:SOT-23-6",
                    {"1": ("I/O1", X), "2": ("GND", X), "3": ("I/O2", X), "4": ("I/O2", X), "5": ("VBUS", X), "6": ("I/O1", X)}),
    "USB4105-GF-A": ("Connector:USB_C_Receptacle_USB2.0_16P", "Connector_USB:USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal",
                     {"A1": ("GND", X), "A4": ("VBUS", X), "A5": ("CC1", B), "A6": ("D+", B), "A7": ("D-", B), "A8": ("SBU1", B),
                      "A9": ("VBUS", X), "A12": ("GND", X), "B1": ("GND", X), "B4": ("VBUS", X), "B5": ("CC2", B), "B6": ("D+", B),
                      "B7": ("D-", B), "B8": ("SBU2", B), "B9": ("VBUS", X), "B12": ("GND", X), "SH": ("SHIELD", X)}),
}
# STM32C031C6T6, LQFP48: pin names in order (DS13867 Rev 4, figure and table of the LQFP48 pinout)
STM32 = """PC13 PC14 PC15 PF3 VREF+ VDD VSS PF0 PF1 PF2 PA0 PA1 PA2 PA3 PA4 PA5 PA6 PA7 PB0 PB1 PB2 PB10 PB11 PB12
           PB13 PB14 PB15 PA8 PA9 PC6 PC7 PA10 PA11 PA12 PA13 PA14 PA15 PD0 PD1 PD2 PD3 PB3 PB4 PB5 PB6 PB7 PB8 PB9""".split()
PARTS.update({      # copied on 2026-12-28, by the person who drew the symbols
    "SN74AUP2G17DCK": ("workbench_io:SN74AUP2G17", "Package_TO_SOT_SMD:SOT-363_SC-70-6",
                       {"1": ("1A", I), "2": ("GND", P), "3": ("2A", I), "4": ("2Y", O), "5": ("VCC", P), "6": ("1Y", O)}),
    "SN74LVC3G17DCU": ("workbench_io:SN74LVC3G17", "Package_SO:VSSOP-8_2.3x2mm_P0.5mm",
                       {"1": ("1A", I), "2": ("3Y", O), "3": ("2A", I), "4": ("GND", P), "5": ("2Y", O), "6": ("3A", I), "7": ("1Y", O), "8": ("VCC", P)}),
    "SN74CB3Q3125PW": ("workbench_io:SN74CB3Q3125", "Package_SO:TSSOP-14_4.4x5mm_P0.65mm",
                       {"1": ("1~{OE}", I), "2": ("1A", X), "3": ("1B", X), "4": ("2~{OE}", I), "5": ("2A", X), "6": ("2B", X), "7": ("GND", P),
                        "8": ("3B", X), "9": ("3A", X), "10": ("3~{OE}", I), "11": ("4B", X), "12": ("4A", X), "13": ("4~{OE}", I), "14": ("VCC", P)}),
    "STM32C031C6T6": ("MCU_ST_STM32C0:STM32C031C6Tx", "Package_QFP:LQFP-48_7x7mm_P0.5mm",
                      {str(k + 1): (name, {"VREF+": I, "VDD": P, "VSS": P}.get(name, B)) for k, name in enumerate(STM32)}),
    "DMG2302UK": ("Transistor_FET:Q_NMOS_GSD", "Package_TO_SOT_SMD:SOT-23", {"1": ("G", I), "2": ("S", X), "3": ("D", X)}),
    # 2027-01-02, #71, by the person who drew the symbols. Revisions and pages: docs/schematics.md. Re-check each against the full datasheet before ordering
    "TCA9517ADGKR": ("Logic_LevelTranslator:TCA9517ADGK", "Package_SO:VSSOP-8_3x3mm_P0.65mm",          # SCPS245E p4, DGK
                     {"1": ("VCCA", P), "2": ("SCLA", B), "3": ("SDAA", B), "4": ("GND", P), "5": ("EN", X), "6": ("SDAB", B), "7": ("SCLB", B), "8": ("VCCB", P)}),
    "ADS1115IDGSR": ("Analog_ADC:ADS1115IDGS", "Package_SO:TSSOP-10_3x3mm_P0.5mm",                   # SBAS444E p4, DGS (the VSSOP land pattern is the TSSOP-10 one)
                     {"1": ("ADDR", I), "2": ("ALERT/RDY", O), "3": ("GND", P), "4": ("AIN0", I), "5": ("AIN1", I), "6": ("AIN2", I), "7": ("AIN3", I),
                      "8": ("VDD", P), "9": ("SDA", B), "10": ("SCL", I)}),
    "TCA9539PWR": ("workbench_io:TCA9539", "Package_SO:TSSOP-24_4.4x7.8mm_P0.65mm",                   # SCPS202C p3, PW. Same assignment as the TCA9535
                   {"1": ("P00", B), "2": ("P10", B), "3": ("P01", B), "4": ("P11", B), "5": ("P02", B), "6": ("P12", B), "7": ("P03", B), "8": ("P13", B),
                    "9": ("P04", B), "10": ("P14", B), "11": ("P05", B), "12": ("P15", B), "13": ("P06", B), "14": ("P16", B), "15": ("P07", B), "16": ("P17", B),
                    "17": ("A0", I), "18": ("A1", I), "19": ("VCC", P), "20": ("SDA", B), "21": ("SCL", I), "22": ("INT", O), "23": ("~{RESET}", I), "24": ("GND", P)}),
    "SN74LVC21APWR": ("workbench_io:SN74LVC21", "Package_SO:TSSOP-14_4.4x5mm_P0.65mm",               # SCES538  pin table
                      {"1": ("1A", I), "2": ("1B", I), "3": ("NC", X), "4": ("1C", I), "5": ("1D", I), "6": ("1Y", O), "7": ("GND", P), "8": ("2Y", O),
                       "9": ("2A", I), "10": ("2B", I), "11": ("NC", X), "12": ("2C", I), "13": ("2D", I), "14": ("VCC", P)}),
    "SN74LVC11APWR": ("workbench_io:SN74LVC11", "Package_SO:TSSOP-14_4.4x5mm_P0.65mm",
                      {"1": ("1A", I), "2": ("1B", I), "3": ("2A", I), "4": ("2B", I), "5": ("2C", I), "6": ("2Y", O), "7": ("GND", P), "8": ("3Y", O),
                       "9": ("3A", I), "10": ("3B", I), "11": ("3C", I), "12": ("1Y", O), "13": ("1C", I), "14": ("VCC", P)}),
    "SN74LVC08APWR": ("workbench_io:SN74LVC08", "Package_SO:TSSOP-14_4.4x5mm_P0.65mm",
                      {"1": ("1A", I), "2": ("1B", I), "3": ("1Y", O), "4": ("2A", I), "5": ("2B", I), "6": ("2Y", O), "7": ("GND", P), "8": ("3Y", O),
                       "9": ("3A", I), "10": ("3B", I), "11": ("4Y", O), "12": ("4A", I), "13": ("4B", I), "14": ("VCC", P)}),
    "SN74LVC00APWR": ("workbench_io:SN74LVC00", "Package_SO:TSSOP-14_4.4x5mm_P0.65mm",
                      {"1": ("1A", I), "2": ("1B", I), "3": ("1Y", O), "4": ("2A", I), "5": ("2B", I), "6": ("2Y", O), "7": ("GND", P), "8": ("3Y", O),
                       "9": ("3A", I), "10": ("3B", I), "11": ("4Y", O), "12": ("4A", I), "13": ("4B", I), "14": ("VCC", P)}),
    "SN74LVC02APWR": ("workbench_io:SN74LVC02", "Package_SO:TSSOP-14_4.4x5mm_P0.65mm",
                      {"1": ("1Y", O), "2": ("1A", I), "3": ("1B", I), "4": ("2Y", O), "5": ("2A", I), "6": ("2B", I), "7": ("GND", P), "8": ("3A", I),
                       "9": ("3B", I), "10": ("3Y", O), "11": ("4A", I), "12": ("4B", I), "13": ("4Y", O), "14": ("VCC", P)}),
    "SN74LVC04APWR": ("workbench_io:SN74LVC04", "Package_SO:TSSOP-14_4.4x5mm_P0.65mm",
                      {"1": ("1A", I), "2": ("1Y", O), "3": ("2A", I), "4": ("2Y", O), "5": ("3A", I), "6": ("3Y", O), "7": ("GND", P), "8": ("4Y", O),
                       "9": ("4A", I), "10": ("5Y", O), "11": ("5A", I), "12": ("6Y", O), "13": ("6A", I), "14": ("VCC", P)}),
    "G6K-2F DC5": ("Relay:Omron_G6K-2", "Relay_SMD:Relay_DPDT_Omron_G6K-2F",                      # Omron K106-E1-11 pp2-3, in IEC numbers as KiCad draws them
                   # KiCad names the pins by number. A1/A2 coil; 11-12 NC and 12-14 NO, 21-22 NC and 22-24 NO
                   {"A1": ("A1", X), "A2": ("A2", X), "11": ("11", X), "12": ("12", X), "14": ("14", X), "21": ("21", X), "22": ("22", X), "24": ("24", X)}),
    "BAT54": ("Device:D", "Package_TO_SOT_SMD:SOT-23", {"1": ("K", X), "2": ("A", X)}),                     # Diodes DS11005 Rev 35-2 p1, SOT-23
    "TPS3808G50DBV": ("workbench_io:TPS3808", "Package_TO_SOT_SMD:SOT-23-6",                      # SBVS050N pp3-7, 4.65 V
                      {"1": ("~{RESET}", OC), "2": ("GND", P), "3": ("~{MR}", I), "4": ("CT", X), "5": ("SENSE", I), "6": ("VDD", P)}),
})
# Package drawings, top view: footprint -> (pads down the left side from pin 1 at the top, pads up the right side, pitch)
PACKAGES = {
    "Package_TO_SOT_SMD:SOT-23-5": ([1, 2, 3], [4, 5], 0.95),            # DBV0005A
    "Package_TO_SOT_SMD:SOT-23-6": ([1, 2, 3], [4, 5, 6], 0.95),         # DDC0006A, DBV0006A, SOT23-6L
    "Package_SO:TSSOP-14_4.4x5mm_P0.65mm": (list(range(1, 8)), list(range(8, 15)), 0.65),   # PW0014A
    "Package_SO:VSSOP-8_2.3x2mm_P0.5mm": ([1, 2, 3, 4], [5, 6, 7, 8], 0.5),   # DCU0008A
    "Package_TO_SOT_SMD:SOT-363_SC-70-6": ([1, 2, 3], [4, 5, 6], 0.65),       # DCK
    "Package_TO_SOT_SMD:SOT-23": ([1, 2], [3], 1.9),                          # Diodes SOT23
    "Package_SO:VSSOP-8_3x3mm_P0.65mm": ([1, 2, 3, 4], [5, 6, 7, 8], 0.65),      # DGK0008A
    "Package_SO:TSSOP-10_3x3mm_P0.5mm": (list(range(1, 6)), list(range(6, 11)), 0.5),   # DGS00010A, same land pattern as TSSOP-10
    "Package_SO:TSSOP-24_4.4x7.8mm_P0.65mm": (list(range(1, 13)), list(range(13, 25)), 0.65),   # PW0024A
    # Omron G6K-2F, top view (K106-E1-11 p3): two rows 7 mm apart, four pads each on a 2.54 mm grid, numbered counter-clockwise from the coil
    "Relay_SMD:Relay_DPDT_Omron_G6K-2F": (["A1", "12", "11", "14"], ["24", "21", "22", "A2"], 2.54),
}
# GCT USB4105 recommended PCB layout, seen from the component side: the pads along the row, those sharing a place together
USB4105 = [("A1", "B12"), ("A4", "B9"), ("B8",), ("A5",), ("B7",), ("A6",), ("A7",), ("B6",), ("A8",), ("B5",), ("A9", "B4"), ("A12", "B1")]
# Each board's slot: footprint and symbol. The adapter is itself a daughterboard, so it carries the edge contacts
SLOTS = {"main-board": ("emulator_daughterboard:Emulator_Daughterboard_Slot", "emulator_daughterboard:Emulator_Daughterboard"),
         "icepi-adapter": ("emulator_daughterboard:Emulator_Daughterboard_Edge", "workbench_io:Emulator_Daughterboard_Contacts")}
EDGE, SLOT = SLOTS["icepi-adapter"][0], SLOTS["main-board"][0]
CONTACTS = {int(r["contact"]): (r["signal"], r["type"]) for r in csv.DictReader(open(f"{HERE}/daughterboard/contacts.csv"))}
ROW = lambda c: c - 1 if c <= 20 else 40 - c   # position down its side, seen from above with contact 1 at top left


def need(ok, what, detail=""):
    global COUNT
    COUNT += 1
    if not ok:
        FAIL.append(f"{what}: {detail}")
    return ok


def near(a, b):
    return abs(a - b) < 0.002


def netlist(sch):
    """Reference -> (ordering code, footprint, symbol) of a schematic, as KiCad exports it."""
    with tempfile.TemporaryDirectory() as t:
        subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr", "-o", f"{t}/n.net", sch], check=True, capture_output=True)
        s = re.sub(r"\s+", " ", open(f"{t}/n.net", encoding="utf-8").read())
    comps = {}
    for chunk in s.split("(comp ")[1:]:
        m = re.match(r'\(ref "([^"]+)"\) \(value "([^"]*)"\) \(footprint "([^"]*)"\)', chunk)
        p = re.search(r'\(libsource \(lib "([^"]*)"\) \(part "([^"]*)"\)', chunk)
        if m and p:
            comps[m[1]] = (m[2], m[3], f"{p[1]}:{p[2]}")
    return comps


def symbol_pins(lib, lib_id):
    """Pin number -> (name, type) of a symbol, as the schematic loads it."""
    text = lib.get(lib_id)["block"]
    pins = {}
    for m in re.finditer(r"\(pin (\w+) \w+", text):
        p = block(text, m.start())
        pins[re.search(r'\(number "([^"]*)"', p)[1]] = (re.search(r'\(name "([^"]*)"', p)[1], m[1])
    return pins


def pads(footprint):
    """Pad number -> [(x, y, width, height, drill)] in mm. Locating holes have no number."""
    lib, name = footprint.split(":")
    path = f"{HERE}/daughterboard/{lib}.pretty/{name}.kicad_mod" if lib == "emulator_daughterboard" else f"{FOOTPRINTS}/{lib}.pretty/{name}.kicad_mod"
    out = {}
    for m in re.finditer(r'\(pad "([^"]*)" \w+ \w+ \(at ([-\d.]+) ([-\d.]+)(?: [-\d.]+)?\) \(size ([-\d.]+) ([-\d.]+)\)(?: \(drill (?:oval )?([\d.]+))?',
                         re.sub(r"\s+", " ", open(path, encoding="utf-8").read())):
        out.setdefault(m[1], []).append(tuple(float(v or 0) for v in m.groups()[1:]))
    return out


def check_package(footprint):
    left, right, pitch = PACKAGES[footprint]
    p = pads(footprint)
    if not need(set(p) == {str(n) for n in left + right}, footprint, f"pads are {sorted(p)}"):
        return
    for side, order in ((-1, left), (1, right)):
        at = [p[str(n)][0][:2] for n in order]
        ys = [y for _, y in at]
        need(all(near(x, side * abs(at[0][0])) for x, _ in at) and all(near((y - ys[0]) / pitch, round((y - ys[0]) / pitch)) for y in ys)
             and ys == sorted(ys, reverse=side > 0), footprint, f"pins {order} are not in one column on a {pitch} mm grid")
    need(p[str(left[0])][0][0] < 0 and near(p[str(left[0])][0][1], min(p[str(n)][0][1] for n in left)), footprint, f"pin {left[0]} is not at the top left")


def check_quad(footprint, side, pitch):
    """Four equal sides, numbered counterclockwise from the top left corner, seen from above."""
    p = pads(footprint)
    if not need(set(p) == {str(n) for n in range(1, 4 * side + 1)}, footprint, f"pads are {sorted(p)}"):
        return
    at = [p[str(n)][0][:2] for n in range(1, 4 * side + 1)]
    edge, first = abs(at[0][0]), -pitch * (side - 1) / 2
    turn = lambda k: first + pitch * k
    want = [(-edge, turn(k)) for k in range(side)] + [(turn(k), edge) for k in range(side)] + [(edge, -turn(k)) for k in range(side)] + [(-turn(k), -edge) for k in range(side)]
    need(all(near(a[0], b[0]) and near(a[1], b[1]) for a, b in zip(at, want)), footprint, "pads do not run round the package from the top left")


def check_usb(footprint):
    p = pads(footprint)
    row = sorted((x, n) for n, ps in p.items() if n not in ("SH", "") for x, y, *_ in ps if y < -3)
    groups = []
    for x, n in row:
        if groups and near(groups[-1][0], x):
            groups[-1][1].append(n)
        else:
            groups.append([x, [n]])
    need([tuple(sorted(g[1])) for g in groups] == USB4105, footprint, f"pad row is {[g[1] for g in groups]}")
    need("" in p and sorted(at[:2] for at in p[""]) == [(-2.89, -2.605), (2.89, -2.605)] and all(at[4] == 0.65 for at in p[""]),
         footprint, f"locating holes are {p.get('')}")
    need("SH" in p and sorted((abs(at[0]), at[4]) for at in p["SH"]) == [(4.32, 0.6)] * 4, footprint, f"shell stakes are {p.get('SH')}")


def top_down(pins):
    """Pin numbers of a symbol from the top. In a symbol, y grows upwards."""
    return sorted(pins, key=lambda n: -pins[n][2])


def check_contacts(lib):
    """Both symbols and both footprints against contacts.csv, contact by contact, on both sides."""
    edge, slot = pads(EDGE), pads(SLOT)
    if not need(set(edge) == {str(c) for c in CONTACTS if c != 40} and set(slot) == {str(c) for c in CONTACTS},
                "contacts", f"the daughterboard has pads {sorted(edge, key=int)} and the main board {sorted(slot, key=int)}"):
        return
    need(slot["40"][0][4] == 1.0, "contacts", "contact 40 on the main board is not a hole for the socket's plug")
    for c, (signal, kind) in CONTACTS.items():
        side = -1 if c <= 20 else 1
        for lib_id, want in ((SLOTS["main-board"][1], kind), (SLOTS["icepi-adapter"][1], "no_connect" if signal == "KEY" else "passive")):
            pins, got = lib.get(lib_id)["pins"], symbol_pins(lib, lib_id).get(str(c))
            need(got == (signal, want), lib_id.split(":")[1], f"contact {c} is {got}, not {(signal, want)}")
            if str(c) in pins and str(41 - c) in pins:
                need(pins[str(c)][1] * side > 0 and near(pins[str(c)][2], pins[str(41 - c)][2]), lib_id.split(":")[1], f"contact {c} does not face contact {41 - c}")
        if c != 40:   # the main board's hole at 40 takes the socket's plug, so a turned board does not go in
            for name, fp, want in (("Emulator_Daughterboard_Edge", edge, ((13.0, 0.8), (11.43, 1.0))),
                                   ("Emulator_Daughterboard_Slot", slot, ((13.4, 0), (11.43, 1.0)))):
                at = fp[str(c)]
                need(sorted((abs(x), d) for x, y, w, h, d in at) == sorted(want) and all(near(y, ROW(c) * 2.54 - 24.13) and x * side > 0 for x, y, *_ in at),
                     name, f"contact {c} is at {at}")
    for _, lib_id in SLOTS.values():
        pins = lib.get(lib_id)["pins"]
        rows = [[n for n in top_down(pins) if pins[n][1] < 0], [n for n in top_down(pins) if pins[n][1] > 0]]
        need(rows == [[str(c) for c in range(1, 21)], [str(c) for c in range(40, 20, -1)]], lib_id.split(":")[1],
             "contacts do not run 1 to 20 down the left and 21 to 40 up the right")


def main():
    lib = Library({"workbench_io": f"{HERE}/lib/workbench_io.kicad_sym", "emulator_daughterboard": f"{HERE}/daughterboard/emulator_daughterboard.kicad_sym"})
    boards = {name: netlist(f"{HERE}/{name}/{name}.kicad_sch") for name in SLOTS}
    comps = {(name, ref): part for name, board in boards.items() for ref, part in board.items()}
    for code, (symbol, footprint, table) in PARTS.items():
        refs = sorted(r for r, (value, _, _) in comps.items() if value == code)
        need(refs, code, "no part on either board has this ordering code")
        for ref in refs:
            need(comps[ref][1:] == (footprint, symbol), " ".join(ref), f"uses {comps[ref][1:]}, not {(footprint, symbol)}")
        got = symbol_pins(lib, symbol)
        need(got == table, symbol.split(":")[1], f"pins are {got}")
        if code == "USB4105-GF-A":
            check_usb(footprint)
        elif "LQFP-48" in footprint:
            check_quad(footprint, 12, 0.5)
        else:
            check_package(footprint)
    for name, board in boards.items():
        slots = sorted(r for r, (_, fp, _) in board.items() if fp in (EDGE, SLOT))
        if need(len(slots) == 1, name, f"the parts with a slot footprint are {slots}"):
            need(board[slots[0]][1:] == SLOTS[name], name, f"{slots[0]} uses {board[slots[0]][1:]}, not {SLOTS[name]}")
    check_contacts(lib)
    print(f"Pin tables: {len(PARTS)} ordering codes, {sum(len(t) for _, _, t in PARTS.values())} pins, on {sum(1 for c in comps.values() if c[0] in PARTS)} parts")
    print(f"Daughterboard contacts: {len(CONTACTS)} contacts, two symbols and two footprints")
    print(f"Checks: {COUNT}")
    print("\n".join(FAIL) if FAIL else "All passed.")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
