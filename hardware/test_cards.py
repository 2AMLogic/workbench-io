"""Check the unbuilt card designs, including actual KiCad-exported pin connections."""

from decimal import Decimal, ROUND_CEILING
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

if __package__:
    from .sim import ports, routed_front_end, target_power
else:
    from sim import ports, routed_front_end, target_power

CARDS = Path(__file__).resolve().parent / "cards"
DOCS = CARDS.parents[1] / "docs/cards"
G, L, V = "GND_I", "3V3_I", "5V_M"


def contacts(name):
    text = (DOCS / "README.md").read_text(encoding="utf-8")
    table = text.split(f"| {name} odd |", 1)[1].split("\n\n", 1)[0]
    pins = {}
    for row in table.splitlines()[2:]:
        a, odd, b, even = (s.strip() for s in row.strip("|").split("|"))
        pins[int(a)] = odd
        pins[int(b)] = even
    return pins


def netlist(design):
    with tempfile.TemporaryDirectory() as tmp:
        xml = Path(tmp) / "card.xml"
        subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadxml",
                        "-o", xml, CARDS / f"{design}.kicad_sch"], check=True)
        root = ET.parse(xml)
    parts = {c.get("ref"): c.findtext("value") for c in root.findall("./components/comp")}
    pins = {ref: {} for ref in parts}
    for net in root.findall("./nets/net"):
        name = net.get("name")
        for node in net.findall("node"):
            pins[node.get("ref")][int(node.get("pin"))] = None if name.startswith("unconnected-") else name
    return {ref: (parts[ref], tuple(nodes[i] for i in range(1, len(nodes)+1))) for ref, nodes in pins.items()}


class CardDesigns(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.can = netlist("can")
        cls.rs = netlist("rs485")

    def test_erc(self):
        with tempfile.TemporaryDirectory() as tmp:
            for design in ("can", "rs485"):
                with self.subTest(design=design):
                    report = Path(tmp) / (design + ".rpt")
                    result = subprocess.run(
                        ["kicad-cli", "sch", "erc", "--severity-all", "--exit-code-violations",
                         "-o", report, CARDS / f"{design}.kicad_sch"], capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, result.stderr + (
                        report.read_text(encoding="utf-8") if report.exists() else result.stdout))

    def test_mating_views(self):
        m1, m2 = contacts("M1"), contacts("M2")
        self.assertEqual(set(m1), set(range(1, 61)))
        self.assertEqual(set(m2), set(range(1, 25)))
        self.assertEqual([m2[i] for i in range(13, 25)], [
            "X", "Power return", "A[p]", "B[p]", "Gate A feedback", "Gate B feedback",
            "Analog half voltage", "Analog Kelvin return", "ADC sense", "ADC Kelvin return",
            "Sense loop out", "Sense loop return"])
        self.assertEqual([i for i in m1 if m1[i] == "OPEN"], [55, 56])
        self.assertEqual(list(m1.values()).count(G), 16)
        self.assertEqual([(r.cell, r.mode, r.feedback) for r in routed_front_end.PS2],
                         [(m1[31], "drain", m1[7]), (m1[32], "drain", m1[8])])
        signals = {f"{bus}{i}" for bus in ("UI", "UO", "UIO") for i in range(8)}
        self.assertEqual({m1[i] for i in range(3, 39)} - {G}, signals)
        for code, circuit, used in ((1, self.can, {"UI0", "UO0"}),
                                    (2, self.rs, {"UI1", "UO0", "UO1", "UO2", "UIO0", "UIO1"})):
            disabled = (signals - used) | {"24V_M", "OPEN"}
            self.assertEqual(circuit["M1"][1], tuple(
                "LOOP1" if i in (1, 60) else None if n in disabled else n for i, n in m1.items()))
            self.assertEqual(circuit["M2"][1], tuple(
                "LOOP2" if i in (5, 6) else m2[i] for i in range(1, 13)))
            self.assertIn(("M24C02-W", (G, G, G, G, "ID_SDA", "ID_SCL", L, L)), circuit.values())
            for bit in range(4):
                self.assertIn(("1k", (f"T{bit}", L if code & (1 << bit) else G)), circuit.values())
            self.assertIn(("SN74LVC1G08", ("SETTLED", "EN", G, "NORMAL", L)), circuit.values())
            self.assertIn(("SN74LVC1G08", ("NORMAL", "DRIVE", G, "GO", L)), circuit.values())

    def test_both_wires_through_both_banks(self):
        for circuit, pairs in ((self.can, [("CANH", "CANL")]), (self.rs, [("I_P", "I_N"), ("II_P", "II_N")])):
            for i, (pos, neg) in enumerate(pairs, 1):
                self.assertIn(("TPD2E007", (pos, neg, G)), circuit.values())
                for bank, a, b in (("B", f"MID_P{i}", f"MID_N{i}"), ("A", f"P{i}", f"N{i}"),
                                   ("T", f"RT_P{i}", f"RT_N{i}")):
                    tag = f"{bank}{i}"
                    coil = "K_" + tag
                    self.assertIn((f"G6K-2F DC5 / {tag}", (V, None, pos, a, b, neg, None, coil)),
                                  circuit.values())
                    self.assertIn(("flyback", (V, coil)), circuit.values())
                    if bank == "T":
                        gate = f"TERM{i}"
                        self.assertIn(("SN74LVC1G08", ("NORMAL", "TERM_" + "I"*i, G, gate, L)), circuit.values())
                    elif circuit is self.rs:
                        gate = tag
                        self.assertIn(("SN74LVC1G08", ("SOCK_" + bank, f"USE{i}", G, gate, L)), circuit.values())
                    else:
                        gate = "SOCK_" + bank
                    self.assertIn(gate, circuit["X1"][1])
                    self.assertIn(("logic NMOS", (gate, "I_" + tag, coil)), circuit.values())
                    self.assertIn(("4R7 1%", ("I_" + tag, G)), circuit.values())
                    self.assertIn("I_" + tag, circuit["X1"][1])
                    pos, neg = a, b
                self.assertIn(("120 1% 1W", (pos, neg)), circuit.values())

    def test_can_recessive_start_and_readback(self):
        self.assertEqual(self.can["J1"][1], ("VIN", G, "CANH", "CANL"))
        for component in [
            ("Reverse block / 100 mA", ("VIN", G, "VC", "VC_OK", "PRE", "SENSE")),
            ("0R5 0.1%", ("PRE", "SENSE")),
            ("TLV6700 DDC", ("VC_OK", G, "UV", "OV", L, "VC_OK")),
            ("107.5k 0.1%", ("VC", "UV")), ("125k 0.1%", ("PRE", "OV")),
            ("TCAN1042H", ("TXD", G, "VC", "RXD", None, "N1", "P1", "STB")),
            ("SN74LVC1G74", ("RISE", L, None, G, "SEEN_H", "GO", L, L)),
            ("SN74LVC1G08", ("SEEN_H", "GO", G, "ALLOW", L)),
            ("SN74LVC1G08", ("DOM", "ALLOW", G, "TX_GATE", L)),
            ("logic NMOS", ("TX_GATE", G, "TXD")), ("1k", ("TXD", "VC")),
            ("logic NMOS", ("NORMAL", G, "STB")), ("4k7", ("STB", "VC")),
            ("10k 0.1%", ("RXD", "RXD_2")), ("10k 0.1%", ("RXD_2", G)),
            ("TLV3201", ("BIT", G, "RX_IN", "VREF", L)),
            ("SN74LVC1G125", ("RX_OFF", "BIT", G, "UI0", L)),
        ]:
            self.assertIn(component, self.can.values())
        self.assertTrue({"RISE", "UO0", "TX_GATE", "GO", "VC_OK"} <= set(self.can["X1"][1]))
        self.assertEqual(self.can["U15"][1][:3], ("NORMAL", "RXD_2", "RX_IN"))
        loop_ns = 2*(18.5 + 10 + 5) + 50 + 85 + 175 + 50 + 300 + 55 + 50
        self.assertLess(loop_ns, 1000)
        self.assertIn(f"**{loop_ns:g} ns**", (DOCS / "can.md").read_text(encoding="utf-8"))
        routed = loop_ns - 67 + 2 * (ports.CROSS + 10) + ports.APART
        self.assertAlmostEqual(ports.can_loop(50), routed)
        self.assertLess(routed, 1000)
        self.assertGreater(ports.can_loop(200), 1000)
        self.assertIn(f"Total {routed:.1f} ns", (DOCS.parent / "front-end.md").read_text(encoding="utf-8"))

    def test_rs485_independent_enables(self):
        self.assertEqual(self.rs["J1"][1], (G, "I_N", "I_P", "II_N", "II_P"))
        self.assertEqual(self.rs["X4"][1], (
            L, G, "NORMAL", "MODBUS", "SSI", "ENDAT", "FIX_TX", "UO0", "UO1", "UO2", "UIO1",
            "D1_IN", "D2_IN", "SEND1", "SEND2", "RX1_N", "RX2_N", "GO", "PG1", "PG2"))
        for i, rx in enumerate(("UI1", "UIO0"), 1):
            self.assertIn(("THVD1450", (f"R{i}_OUT", f"RE{i}_N", f"DE{i}", f"D{i}_IN", G,
                                        f"A_PIN{i}", f"B_PIN{i}", f"V{i}")), self.rs.values())
            self.assertIn(("SN74LVC1G08", ("GO", f"SEND{i}", G, f"DE{i}", L)), self.rs.values())
            self.assertIn(("10k", (f"DE{i}", G)), self.rs.values())
            self.assertIn(("SN74LVC1G125", (f"RX{i}_N", f"R{i}_OUT", G, rx, L)), self.rs.values())
            self.assertTrue({f"PG{i}", f"OC{i}", f"DE{i}", f"RX{i}_N", f"RE{i}_N"} <= set(self.rs["X1"][1]))
            self.assertIn(("1R 0.1%", (f"P{i}", f"A_PIN{i}")), self.rs.values())
            self.assertIn(("1R 0.1%", (f"N{i}", f"B_PIN{i}")), self.rs.values())
            self.assertEqual(self.rs[f"XOC{i}"][1], (f"P{i}", f"N{i}", f"A_PIN{i}", f"B_PIN{i}", L, G, f"OC{i}"))

    def test_power_reservations(self):
        text = (DOCS / "power.md").read_text(encoding="utf-8")
        rows = re.findall(r"^\| (\d+) \| [^|]+ \| (.+) \|$", text, re.MULTILINE)
        self.assertEqual([int(code) for code, _ in rows], list(range(1, 16)))
        for code, fields in rows:
            with self.subTest(code=code):
                logic, coils, other, five, high, card, dc = map(Decimal, fields.split(" | "))
                self.assertEqual(five, coils * 26 + other)
                self.assertTrue(logic <= 100 and five <= 500 and high <= 250)
                self.assertGreater(five + high, 0)
                watts = (345 * logic + 560 * five + 2520 * high) / 100000
                target = Decimal("1.008") if code in ("5", "6") else 0
                base = Decimal(str(target_power.base_power(full=True)[1]))
                at_jack = (base + watts + target) / Decimal("0.8")
                self.assertEqual(card, watts.quantize(Decimal(".001"), rounding=ROUND_CEILING))
                if code in ("5", "6"):
                    port = "ps2" if code == "5" else "usb-a"
                    self.assertEqual(float(card), target_power.CARD_MIN[port])
                self.assertEqual(dc, round(at_jack, 3))
                self.assertLess(at_jack, Decimal("25.08"))
                if code in ("1", "2"):
                    circuit = self.can if code == "1" else self.rs
                    self.assertEqual(coils, sum(ref.startswith("K") for ref in circuit))


if __name__ == "__main__":
    unittest.main()
