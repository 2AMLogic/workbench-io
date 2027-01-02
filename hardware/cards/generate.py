"""Draw the two unbuilt adapter circuits with the repository's KiCad writer."""

import argparse
from collections import Counter
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
from kisch import Library, Sheet, box_symbol, uid  # noqa: E402

L, V, G = "3V3_I", "5V_M", "GND_I"
M1 = ["P_OUT", G]
for bus in ("UI", "UO", "UIO"):
    for i in (0, 4):
        M1.extend([f"{bus}{i}", f"{bus}{i+1}", G, G, f"{bus}{i+2}", f"{bus}{i+3}"])
M1.extend(["ID_SDA", "ID_SCL", "MOD_CS", "SCK", "MOSI", "MISO", "EN", "DRIVE", "MOD_OK", "MOD_V",
           L, L, V, V, G, G, "OPEN", "OPEN", "24V_M", "24V_M", G, "P_RET"])
M2 = ["SOCK_A", "SOCK_B", "FB_A", "FB_B", "P2_OUT", "P2_RET", "T0", "T1", "T2", "T3", G, G]

# Pin syntax for the blocks below. Left and right are drawing positions, numbers are physical pins.
TYPES = dict(i="input", o="output", p="power_in", s="power_out", b="bidirectional",
             x="passive", d="open_collector", t="tri_state")


def symbol(name, left, right, ref="U", url=""):
    def pins(side):
        return [(spec[1:].split(":")[0], spec.split(":")[1], TYPES[spec[0]]) for spec in side.split()]

    if url and not url.startswith("https:"):
        url = f"https://www.ti.com/lit/ds/symlink/{url}.pdf"
    return box_symbol(name, ref, pins(left), pins(right), datasheet=url)


def socket(name, names):
    def pin(n):
        kind = "s" if name == "M1" and n in (2, 49, 51) else "x"
        return f"{kind}{n}:{names[n-1]}"

    return symbol(name, " ".join(map(pin, range(1, len(names), 2))),
                  " ".join(map(pin, range(2, len(names)+1, 2))), "M")


def symbols():
    parts = [
        socket("M1", M1), socket("M2", M2),
        symbol("C1", "s1:5V_IN x2:GND", "x3:H x4:L", "J"),
        symbol("Terminal", "x1:COM x2:I- x3:I+", "x4:II- x5:II+", "J"),
        symbol("G6K", "x1:+ x8:- x3:COM1 x6:COM2", "x2:NC1 x4:NO1 x7:NC2 x5:NO2", "K",
               "https://omronfs.omron.com/en_US/ecb/products/pdf/en-g6k.pdf"),
        symbol("NMOS", "i1:G", "x3:D x2:S", "Q"),
        symbol("M24C02-W", "i1:E0 i2:E1 i3:E2 p4:VSS", "p8:VCC i7:WC i6:SCL b5:SDA",
               url="https://www.st.com/resource/en/datasheet/m24c02-w.pdf"),
        symbol("TPD2E007", "x1:IO1 x2:IO2", "p3:GND", "D", "tpd2e007"),
        symbol("TCAN1042H", "i1:TXD p2:GND p3:VCC o4:RXD", "i8:STB b7:CANH b6:CANL x5:NC",
               url="tcan1042h"),
        symbol("THVD1450", "t1:R i2:RE# i3:DE i4:D", "p8:VCC b7:B b6:A p5:GND", url="thvd1450"),
        symbol("TLV3201", "i3:IN+ i4:IN-", "o1:OUT p5:VCC p2:GND", url="tlv3201"),
        symbol("TLV6700", "i3:INA+ i4:INB- p5:VDD", "d1:A d6:B p2:GND", url="tlv6700"),
        symbol("TMUX1511", "x2:S1 x5:S2 x9:S3 x12:S4 p14:VDD p7:GND",
               "x3:D1 x6:D2 x8:D3 x11:D4 i1:SEL1 i4:SEL2 i10:SEL3 i13:SEL4", url="tmux1511"),
        symbol("SN74LVC1G74", "i1:CLK i2:D i7:PRE# i6:CLR#", "o5:Q o3:Q# p8:VCC p4:GND", url="sn74lvc1g74"),
        # Design blocks, not purchasable parts. Pin numbers on X blocks are ports only.
        symbol("Feed", "p1:IN p2:GND", "s3:OUT d4:FAULT# x5:PRE x6:SENSE", "X"),
        symbol("Rail", "p1:5V p2:GND", "s3:3V3 o4:PG", "X"),
        symbol("Follower", "i1:IN p2:GND", "o3:OUT p4:VCC", "X"),
        symbol("Trip", "i1:P i2:N p5:VCC p6:GND", "i3:A i4:B o7:OC", "X"),
        symbol("Route", "p1:VCC p2:GND i3:NORMAL i4:MODBUS i5:SSI i6:ENDAT i7:FIX_TX i8:UO0 i9:UO1 i10:UO2 i11:UIO1",
               "o12:D1 o13:D2 o14:SEND1 o15:SEND2 o16:RX1_N o17:RX2_N i18:GO i19:PG1 i20:PG2", "X"),
        symbol("Witness", "p1:VCC p2:GND", "o3:PEER_OK", "X"),
    ]
    for suffix, inputs, output in (("17", "x1:NC i2:A", "o"), ("04", "x1:NC i2:A", "o"), ("08", "i1:A i2:B", "o"),
                                   ("125", "i1:OE# i2:A", "t")):
        name = "SN74LVC1G" + suffix
        parts.append(symbol(name, inputs + " p3:GND", f"{output}4:Y p5:VCC", url=name.lower()))
    for can in (True, False):
        checks, selects = control_ports(can)
        left = ["p1:VCC", "p2:GND"] + [f"i{i}:{n}_FB" if n in selects else f"i{i}:{n}" for i, n in enumerate(checks, 3)]
        right = [("d" if n in ("RE1_N", "RE2_N") else "o") + f"{i}:{n}"
                 for i, n in enumerate(selects, len(left) + 1)]
        parts.append(symbol("CAN_lock" if can else "Pair_lock", " ".join(left), " ".join(right), "X"))
    return '(kicad_symbol_lib (version 20241209) (generator "generate_py")\n' + "\n".join(parts) + "\n)\n"


def control_ports(can):
    common = ["MOD_CS", "SCK", "MOSI", "SOCK_A", "SOCK_B", "EN", "DRIVE", "NORMAL", "GO"]
    out = ["MISO", "FB_A", "FB_B", "MOD_OK", "SETTLED", "TERM_I"]
    if can:
        return common + ["VC_OK", "I_A1", "I_B1", "I_T1", "TX_GATE", "RISE", "RX_OFF",
                         "UO0", "SEEN_H", "TERM1"], out
    return common + ["PEER_OK", "PG1", "PG2", "I_A1", "I_B1", "I_T1", "I_A2", "I_B2", "I_T2",
                     "DE1", "DE2", "RE1_N", "RE2_N", "RX1_N", "RX2_N", "OC1", "OC2",
                     "UO0", "UO1", "UO2", "UIO1", "A1", "B1", "A2", "B2", "TERM1", "TERM2"], out + [
        "TERM_II", "USE1", "USE2", "MODBUS", "SSI", "ENDAT", "FIX_TX", "RE1_N", "RE2_N"]


class Card:
    def __init__(self, lib, name, title):
        self.sheet = Sheet(name, lib, name, title, (594, 460),
                           "Unbuilt. X = circuit requirement, see docs/cards. No PCB or safety rating.")
        self.sheet.path = "/" + uid(name, name)
        self.count = Counter()
        self.capacitors = []

    def section(self, col, row, title):
        self.sheet.x = 20.32 + 93.98 * col
        self.sheet.y = row * 1.27
        self.sheet.colw = 0
        self.sheet.heading(title)

    def ref(self, prefix):
        self.count[prefix] += 1
        return f"{prefix}{self.count[prefix]}"

    def part(self, name, nets, value=None, ref=None):
        lib_id = "Cards:" + name
        pins = self.sheet.lib.get(lib_id)["pins"]
        if set(pins) != {str(i) for i in range(1, len(nets) + 1)}:
            raise ValueError(f"{name}: wrong pin count")
        ref = ref or self.ref("U")
        self.sheet.part(ref, lib_id, {str(i): n for i, n in enumerate(nets, 1)}, value or name,
                        margin=25.4)
        if ref.startswith("U"):
            rail = next(nets[int(i)-1] for i, p in pins.items() if p[-1] == "power_in" and nets[int(i)-1] != G)
            self.capacitors.append((ref, rail))

    def two(self, kind, a, b, value, fields=None):
        self.sheet.two(self.ref(kind), "Device:" + kind, a, b, value, "", fields)

    def r(self, a, b, value="10k"):
        self.two("R", a, b, value)

    def gate(self, a, b, y):
        self.part("SN74LVC1G08", [a, b, G, y, L])

    def invert(self, a, y):
        self.part("SN74LVC1G04", [None, a, G, y, L])

    def sink(self, gate, drain, source=G):
        self.part("NMOS", [gate, source, drain], "logic NMOS", self.ref("Q"))
        self.r(gate, G, "47k")

    def relay(self, tag, enable, a, b, c, d):
        low = "K_" + tag
        sense = "I_" + tag
        self.part("G6K", [V, None, a, b, d, c, None, low], "G6K-2F DC5 / " + tag, self.ref("K"))
        self.two("D", V, low, "flyback")
        self.sink(enable, low, sense)
        self.r(sense, G, "4R7 1%")

    def pair(self, i, plus, minus, en_a, en_b, term):
        self.section(2+i, 16, f"Bank B then A / pair {i}")
        mid_p, mid_n = f"MID_P{i}", f"MID_N{i}"
        pos, neg = f"P{i}", f"N{i}"
        self.relay(f"B{i}", en_b, plus, mid_p, minus, mid_n)
        self.relay(f"A{i}", en_a, mid_p, pos, mid_n, neg)
        self.section(2+i, 156, "End node only")
        self.gate("NORMAL", term, f"TERM{i}")
        self.relay(f"T{i}", f"TERM{i}", pos, f"RT_P{i}", neg, f"RT_N{i}")
        self.r(f"RT_P{i}", f"RT_N{i}", "120 1% 1W")

    def common(self, can):
        self.section(0, 16, "M1 / 3.3 V logic")
        used = ["UO0", "UI0"] if can else ["UO0", "UO1", "UO2", "UI1", "UIO0", "UIO1"]
        nets = [None if n in ("OPEN", "24V_M") or (n.startswith("U") and n not in used) else n for n in M1]
        nets[0] = nets[-1] = "LOOP1"
        self.part("M1", nets, ref="M1")
        self.section(0, 110, "M2 / no pins 13 to 24")
        self.part("M2", M2[:4] + ["LOOP2", "LOOP2"] + M2[6:], ref="M2")
        for bit in range(4):
            self.r(f"T{bit}", L if bit == (0 if can else 1) else G, "1k")
        self.section(0, 181, "Read-only ID / 0x50")
        self.part("M24C02-W", [G, G, G, G, "ID_SDA", "ID_SCL", L, L])
        for permit in ("EN", "DRIVE", "SOCK_A", "SOCK_B", "SETTLED"):
            self.r(permit, G)
        self.section(1, 16, "Locked profile and monitors")
        checks, selects = control_ports(can)
        self.part("CAN_lock" if can else "Pair_lock", [L, G] + checks + selects, "Interlock / see notes", "X1")
        self.section(1, 124, "Last gates / asynchronous")
        self.gate("SETTLED", "EN", "NORMAL")
        self.gate("NORMAL", "DRIVE", "GO")
        self.r("GO", G)
        self.r("NORMAL", G)

    def finish(self, path, notes):
        self.section(1, 187, "Local bypass / 100 nF per IC")
        for i, (ref, rail) in enumerate(self.capacitors):
            if i == 12:
                self.section(5, 272, "Bypass continued")
            self.two("C", rail, G, "100n", {"At": ref})
        for i, line in enumerate(notes):
            self.sheet.text(line, 24, 409 + 5*i, 1.6)
        self.sheet.write(path, date="2027-01-02", rev="A")


def can_card(lib, out):
    c = Card(lib, "can", "CAN card / type 1 / Classic CAN 2.0A")
    c.common(True)
    c.pair(1, "CANH", "CANL", "SOCK_A", "SOCK_B", "TERM_I")
    c.section(4, 16, "C1 / target supply IN")
    c.part("C1", ["VIN", G, "CANH", "CANL"], "Key up / pin 1 left", "J1")
    c.part("TPD2E007", ["CANH", "CANL", G], ref=c.ref("D"))
    c.part("TPD2E007", ["VIN", G, G], ref=c.ref("D"))
    c.part("Feed", ["VIN", G, "VC", "VC_OK", "PRE", "SENSE"], "Reverse block / 100 mA", "X2")
    c.r("PRE", "SENSE", "0R5 0.1%")
    c.two("C", "VC", G, "1u")
    c.section(4, 131, "Watch pre-limit high and VC low")
    c.part("TLV6700", ["VC_OK", G, "UV", "OV", L, "VC_OK"], "TLV6700 DDC")
    c.r("VC_OK", L)
    for net, node, r in (("VC", "UV", "107.5k"), ("PRE", "OV", "125k")):
        c.r(net, node, r + " 0.1%")
        c.r(node, G, "10k 0.1%")
    c.section(4, 219, "Standby unless selected")
    c.part("TCAN1042H", ["TXD", G, "VC", "RXD", None, "N1", "P1", "STB"])
    c.r("TXD", "VC", "1k")
    c.r("STB", "VC", "4k7")
    c.sink("NORMAL", "STB")
    c.section(2, 16, "Recessive start / first rise")
    c.r("UO0", L, "47k")
    c.r("UO0", "DELAY", "2k2")
    c.two("C", "DELAY", G, "100p")
    c.part("SN74LVC1G17", [None, "DELAY", G, "RISE", L])
    c.part("SN74LVC1G74", ["RISE", L, None, G, "SEEN_H", "GO", L, L])
    c.invert("UO0", "DOM")
    c.gate("SEEN_H", "GO", "ALLOW")
    c.gate("DOM", "ALLOW", "TX_GATE")
    c.sink("TX_GATE", "TXD")
    c.section(2, 200, "Read back the bus")
    c.part("TLV3201", ["BIT", G, "RX_IN", "VREF", L])
    c.r(L, "VREF", "20k")
    c.r("VREF", G)
    c.r("RX_IN", G, "1M")
    c.invert("NORMAL", "RX_OFF")
    c.part("SN74LVC1G125", ["RX_OFF", "BIT", G, "UI0", L])
    c.section(5, 16, "No 5 V on logic")
    for net in ("RXD", "VC"):
        c.r(net, net + "_2", "10k 0.1%")
        c.r(net + "_2", G, "10k 0.1%")
    c.part("TMUX1511", ["NORMAL", "RXD_2", "RX_IN", L, "VC_2", "VM", G,
                        None, G, G, None, G, G, L])
    c.part("Follower", ["VM", G, "MOD_V", L], "Unity / 0 to 2.75 V", "X3")
    c.finish(out, [
        "X1: mod_cs setup only while off. SETTLED needs A1 + B1 coil windows for 10 ms. Delay GO until STB low for 50 us and termination verified.",
        "X2: VIN -> reverse block -> PRE -> 0R5 -> SENSE -> limit -> VC. Trip at 47 +/-1 mV to VC_OK. X3: high-Z follower. TLV6700 outputs wired AND. Admitted VC = 4.85 to 5.15 V.",
        "K tags: B outer, A inner, T optional 120 ohm. Compare I_* at 4R7 shunts. Drop NORMAL on mismatch. EN does not authorize dominant.",
        "Unbuilt design. See docs/cards/can.md and docs/cards/README.md for gate equations, limits, feedback, timing and qualification holds.",
    ])


def rs485_card(lib, out):
    c = Card(lib, "rs485", "RS-485 card / type 2 / two-pair terminals")
    c.common(False)
    c.section(2, 16, "Keyed terminals / 1 left")
    c.part("Terminal", [G, "I_N", "I_P", "II_N", "II_P"], ref="J1")
    c.part("Witness", [L, G, "PEER_OK"], "Fixture voltage witness", "X2")
    for i, roman in ((1, "I"), (2, "II")):
        c.part("TPD2E007", [roman + "_P", roman + "_N", G], ref=c.ref("D"))
        c.gate("SOCK_A", f"USE{i}", f"A{i}")
        c.gate("SOCK_B", f"USE{i}", f"B{i}")
    for i, roman in ((1, "I"), (2, "II")):
        c.pair(i, roman + "_P", roman + "_N", f"A{i}", f"B{i}", "TERM_" + roman)
        c.section(2+i, 272, "Kelvin sense / both wires")
        c.r(f"P{i}", f"A_PIN{i}", "1R 0.1%")
        c.r(f"N{i}", f"B_PIN{i}", "1R 0.1%")
        column, row = (5, 16) if i == 1 else (2, 177)
        c.section(column, row, f"Pair {roman} / independent DE")
        rail = f"V{i}"
        c.part("Rail", [V, G, rail, f"PG{i}"], "3V3 / 80 mA limit", c.ref("XREG"))
        c.two("C", rail, G, "1u")
        c.part("Trip", [f"P{i}", f"N{i}", f"A_PIN{i}", f"B_PIN{i}", L, G, f"OC{i}"],
               "Trip at +/-58 mV", c.ref("XOC"))
        c.part("THVD1450", [f"R{i}_OUT", f"RE{i}_N", f"DE{i}", f"D{i}_IN", G,
                            f"A_PIN{i}", f"B_PIN{i}", rail])
        c.r(f"DE{i}", G)
        c.r(f"RE{i}_N", rail)
        c.r(f"R{i}_OUT", rail)
        c.r(f"RX{i}_N", L)
        c.gate("GO", f"SEND{i}", f"DE{i}")
        c.part("SN74LVC1G125", [f"RX{i}_N", f"R{i}_OUT", G, "UI1" if i == 1 else "UIO0", L])
    c.section(0, 249, "Rail monitor and RX idle")
    c.r("UI1", L, "10k")
    c.r("V1", "VM", "10k 0.1%")
    c.r("VM", G, "10k 0.1%")
    c.part("Follower", ["VM", G, "MOD_V", L], "Unity / V1 divided by 2", "X3")
    c.section(5, 174, "Static mode / live data")
    c.part("Route", [L, G, "NORMAL", "MODBUS", "SSI", "ENDAT", "FIX_TX", "UO0", "UO1", "UO2",
                     "UIO1", "D1_IN", "D2_IN", "SEND1", "SEND2", "RX1_N", "RX2_N", "GO", "PG1", "PG2"],
           "Mode and first mark", "X4")
    for n in ("UO0", "UO1", "UO2", "UIO1"):
        c.r(n, G, "47k")
    c.finish(out, [
        "X1: qualify both banks on used pairs. Match actual DE, RE#, RX gates and coil currents. SETTLED only after 10 ms. X2: fail low on loss of peer power.",
        "X4: Both PGs required for D and SEND. D1 = SSI ? UIO1 : UO0. D2 = UO1. SEND1 = (MODBUS & UO1) OR (SEEN_D1 & (SSI OR ENDAT OR FIX_TX)). SEND2 = ENDAT & UO2.",
        "X4: RX1_N = !(NORMAL & MODBUS & !UO1). RX2_N = !(NORMAL & SSI). SEEN_D1 sets on first D1 high after GO, clears with GO. RE# low on active pairs.",
        "Unbuilt. X blocks are design requirements. See docs/cards/rs485.md for grants, DE timing, other builds and open limits. No XLR on this build.",
    ])


def generate(directory):
    library = directory / "Cards.kicad_sym"
    library.write_text(symbols(), encoding="utf-8")
    lib = Library({"Cards": library})
    can_card(lib, directory / "can.kicad_sch")
    rs485_card(lib, directory / "rs485.kicad_sch")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    if parser.parse_args().check:
        with tempfile.TemporaryDirectory() as temp:
            generate(Path(temp))
            for generated in Path(temp).iterdir():
                if generated.read_bytes() != (HERE / generated.name).read_bytes():
                    sys.exit(f"Stale {generated.name}")
    else:
        generate(HERE)
