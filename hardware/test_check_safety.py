"""Prove that check_safety.py can fail: wire one fault at a time into the netlist and expect a complaint. Needs kicad-cli."""
import copy, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_safety as check  # noqa: E402


class Faults(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.good = check.Net(f"{HERE}/main-board/main-board.kicad_sch")

    def setUp(self):
        self.n = copy.deepcopy(self.good)
        check.FAIL.clear()

    def tearDown(self):
        check.FAIL.clear()

    def move(self, ref, pin, net):
        """Put one pin on another net."""
        old = self.n.of[(ref, str(pin))]
        self.n.nets[old].discard((ref, str(pin)))
        self.n.nets.setdefault(net, set()).add((ref, str(pin)))
        self.n.of[(ref, str(pin))] = net

    def add(self, ref, value, footprint, *nets):
        """Add a part, with pin 1 on the first net, and so on."""
        self.n.val[ref], self.n.fp[ref] = value, footprint
        for pin, net in enumerate(nets, 1):
            self.n.nets.setdefault(net, set()).add((ref, str(pin)))
            self.n.of[(ref, str(pin))] = net

    def each(self, cases, wire, *rules):
        """Wire each case into a good netlist. Every one of the rules must complain."""
        for case in cases:
            with self.subTest(case):
                self.setUp()
                wire(*(case if isinstance(case, tuple) else (case,)))
                check.main_board(self.n)
                for rule in rules:
                    self.assertTrue([f for f in check.FAIL if f.startswith(rule + ":")], f"no {rule} fault in {check.FAIL}")

    def resistor(self, a, b):
        """The one resistor between two nets."""
        found = [r for r, p in self.n.nets[a] if r[0] == "R" and b in (self.n.pin(r, 1), self.n.pin(r, 2))]
        self.assertEqual(len(found), 1, f"{a} to {b}")
        return found[0]

    def expect(self, rule):
        check.main_board(self.n)
        self.assertTrue([f for f in check.FAIL if f.startswith(rule + ":")], f"no {rule} fault in {check.FAIL}")

    def test_good_board_passes(self):
        check.main_board(self.n)
        check.lockout_table(self.n)
        self.assertEqual(check.FAIL, [])

    def test_header_straight_on_a_safety_net(self):
        for source, tap in (("OUT_OK", "TP_OUT_OK"), ("OUT_EN", "TP_OUT_EN"), ("RST_N", "TP_RST_N")):
            with self.subTest(source):
                self.setUp()
                r = self.resistor(f"{source}_LIGHT", tap)
                self.move(r, 1 if self.n.pin(r, 1) != tap else 2, source)
                self.expect("headers")

    def test_header_on_an_analogue_pad(self):
        r = self.resistor("BUF_A", "TP_AN1")
        self.move(r, 1 if self.n.pin(r, 1) != "TP_AN1" else 2, "VT_SENSE")
        self.expect("headers")

    def test_header_that_can_power_the_target_side(self):
        self.n.val[self.resistor("VT", "TP_VT")] = "10k"
        check.main_board(self.n)
        self.assertTrue([f for f in check.FAIL if "lifts VT" in f], check.FAIL)

    def test_header_without_its_resistor(self):
        self.move("J8", 1, "+3V3")
        self.expect("headers")

    def test_light_on_a_safety_net(self):
        self.move("D31", 2, "OUT_OK")
        self.expect("bring-up")

    def test_light_powered_by_the_target(self):
        r = self.resistor("+3V3", "LED30_A")
        self.move(r, 1 if self.n.pin(r, 1) == "+3V3" else 2, "VT")
        self.expect("rule 5")

    def test_microcontroller_on_a_control_net(self):
        self.move("U41", 41, "ARM")
        self.expect("bring-up")

    def test_microcontroller_straight_on_a_line(self):
        self.move("U41", 24, "UIO0")
        self.expect("bring-up")

    def test_practice_switch_faults(self):
        for pin, net in ((1, "GND"), (4, "PRAC_OFF"), (13, "OUT_EN_SW"), (2, "PRAC_UIO2"), (1, "OUT_EN")):
            with self.subTest(pin):
                self.setUp()
                self.move("U43", pin, net)
                self.expect("practice")

    def test_practice_switch_that_ignores_the_lockout(self):
        self.move("U43", 1, "GND")
        check.lockout_table(self.n)
        self.assertTrue([f for f in check.FAIL if "joined while" in f])

    def test_practice_select_without_pull_up(self):
        self.move(self.resistor("PRAC_OFF", "+3V3"), 1, "GND")
        self.expect("practice")

    def test_row_transistor_on_a_control_net(self):
        self.each(("OE_UIO0", "OE_PU", "TW_EN", "RXOE_UIO2"), lambda net: self.move("Q1", 3, net), "exact nets", "bring-up")

    def test_extra_header(self):
        header = "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical"
        nets = ("ARM", "SEL_TW", "ARM_CLK", "VT", "T_UIO0", "OUT_EN", "UV_IN")
        self.each(nets, lambda net: self.add("J99", "X", header, net, "GND"), "exact nets", "headers")

        def behind_a_resistor(net, ref):
            self.add("R999", "1k", "", net, "TP_X")
            self.add(ref, "X", header, "TP_X", "GND")
        self.each([(net, "J99") for net in nets] + [("ARM", "U99")], behind_a_resistor, "exact nets", "headers")

    def test_programming_header_on_a_control_net(self):
        self.each([(pin, net) for pin in (1, 3, 4) for net in ("ARM", "SEL_TW")], lambda pin, net: self.move("J22", pin, net), "exact nets", "bring-up")

    def test_resistor_from_the_microcontroller_to_a_control_net(self):
        self.each([(a, b) for a in ("COL0", "ROW0_G", "PRAC_OFF") for b in ("ARM", "ARM_CLK", "SEL_UIO0", "VT", "UV_IN", "OUT_OK", "OUT_EN", "TW_EN", "OE_UIO0", "RXOE_UIO2")],
                  lambda a, b: self.add("R999", "1k", "", a, b), "exact nets")

    def test_tap_from_a_fast_line(self):
        self.each((("UIO2", "UIO2_SENSE"), ("UIO3", "COL0")), lambda a, b: self.add("R999", "1k", "", a, b), "exact nets")

    def test_light_the_wrong_way_round(self):
        def turn(ref):
            cathode, anode = self.n.pin(ref, 1), self.n.pin(ref, 2)
            self.move(ref, 1, anode)
            self.move(ref, 2, cathode)
        self.each(("D5", "D28", "D2", "D29", "D31"), turn, "bring-up")

    def test_part_without_ground_or_supply(self):
        self.each((("U42", 2), ("U44", 4), ("U43", 7), ("U45", 2), ("U42", 5), ("U41", 7)), lambda ref, pin: self.move(ref, pin, "unconnected-x"), "supplies")

    def test_tap_without_its_resistor(self):
        self.each((("U44", 1, "OUT_OK"), ("U44", 3, "OUT_EN"), ("U43", 1, "OUT_EN")), self.move, "exact nets", "bring-up")

    def test_two_senders_on_the_light_line(self):
        self.move("U41", 14, "UO3_MON")
        self.expect("backfeed")

    def test_target_ok_that_shows_something_else(self):
        self.each((("R168", 1, "OUT_OK_LIGHT"), ("U45", 3, "SHOW_OV"), ("U45", 1, "OUT_OK")), self.move, "bring-up")

    def test_extra_part_on_the_analog_path(self):
        nets = ("SW_A", "SW_B", "MID_A", "MID_B", "BUF_A", "BUF_B")
        self.each(nets, lambda net: self.move("U41", 41, net), "exact nets")
        self.each(nets, lambda net: self.add("R999", "1k", "", net, "+3V3"), "exact nets")
        self.each((("MID_A", "SW_A"), ("MID_B", "SW_B")), lambda a, b: self.add("R999", "0", "", a, b), "exact nets")

    def test_part_on_the_wrong_supply(self):
        parts = [("U41", 6), ("U41", 5), ("U1", 5), ("U1", 50), ("U1", 59), ("U5", 5), ("U6", 14), ("U9", 8), ("U11", 5), ("U26", 14), ("U39", 14), ("U45", 5)]
        self.each([(ref, pin, rail) for ref, pin in parts for rail in ("+5V", "VT", "GND")], self.move, "supplies")
        self.each([(ref, pin, rail) for ref, pin in (("U10", 14), ("U32", 8), ("U33", 14)) for rail in ("+3V3", "+5V")], self.move, "supplies")
        self.each((("U40", 6, "+3V3"), ("U1", 32, "+3V3"), ("U5", 2, "+3V3")), self.move, "supplies")

    def test_window_resistor_of_ordinary_tolerance(self):
        def ordinary(ref):
            self.n.tolerance.pop(ref)
        self.each(("R42", "R43", "R44", "R45", "R191", "R192", "R193"), ordinary, "tolerance")
        self.each((("R42", "1%"), ("R193", "1%")), lambda ref, value: self.n.tolerance.update({ref: value}), "tolerance")

    def test_controller_that_can_hold_the_lockout_open(self):
        self.each((("U1", 54, "OUT_OK"), ("U1", 53, "OUT_EN")), self.move, "rule 1", "exact nets")
        self.each(("R194", "R195"), lambda ref: self.n.val.update({ref: "1k"}), "rule 1", "exact nets")

    def test_brownout_during_practice(self):
        good = check.option_bits()
        check.brownout(self.n, {}, good)
        self.assertEqual(check.FAIL, [])

        def broken(what, bits=good, change=lambda: None):
            with self.subTest(what):
                self.setUp()
                change()
                check.brownout(self.n, {}, bits)
                self.assertTrue([f for f in check.FAIL if f.startswith("brown-out:")], check.FAIL)
        pull = self.resistor("PRAC_OFF", "+3V3")
        bulk = sorted({r for r, _ in self.good.nets["+3V3"] if r[0] == "C" and self.good.val[r] == "10uF"})
        broken("factory option bytes", 0x1E00)
        for level in range(3):
            broken(f"falling level {level + 1}", 0x0700 | level << 11)
        broken("no pull-up", change=lambda: self.move(pull, 1 if self.n.pin(pull, 1) == "+3V3" else 2, "GND"))
        broken("weak pull-up", change=lambda: self.n.val.update({pull: "100k"}))
        broken("no bulk capacitors", change=lambda: [self.n.val.update({r: "100nF"}) for r in bulk])

    def test_adapter_without_the_light_line_resistor(self):
        self.n = check.Net(f"{HERE}/icepi-adapter/icepi-adapter.kicad_sch")
        check.adapter(self.n)
        self.assertEqual(check.FAIL, [])
        self.move("J1", next(p for r, p in self.n.nets["H_UO3"] if r == "J1"), "UO3")
        check.adapter(self.n)
        self.assertTrue(check.FAIL)


if __name__ == "__main__":
    unittest.main()
