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
        for pin, net in ((9, "GND"), (1, "+3V3"), (2, "PRAC_UIO2")):
            with self.subTest(pin):
                self.setUp()
                self.move("U43", pin, net)
                self.expect("practice")

    def test_practice_switch_that_ignores_the_lockout(self):
        self.move("U43", 9, "GND")
        check.lockout_table(self.n)
        self.assertTrue([f for f in check.FAIL if "joined while" in f])

    def test_practice_select_without_pull_down(self):
        self.move(self.resistor("SEL_PRAC", "GND"), 2, "+3V3")
        self.expect("practice")


if __name__ == "__main__":
    unittest.main()
