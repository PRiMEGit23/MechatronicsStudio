"""The library's named pinouts: numbering, positions on their boards, and known facts."""
import unittest

from workbench.parts import _parts, pinout
from workbench.parts.pinouts import SPECS


class Pinouts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parts = _parts()
        cls.by_name = {p.name: p for p in cls.parts.values()}

    def test_every_spec_has_a_part(self):
        for n in SPECS:
            self.assertIn(n, self.by_name, n)

    def test_numbers_unique_and_pins_on_the_board(self):
        for p in self.parts.values():
            seen = set()
            for q in p.pinout:
                key = (q["group"], q["num"])
                self.assertNotIn(key, seen, f"{p.name} {key}")
                seen.add(key)
                if q["at"] and getattr(p, "board", None):
                    L, W, _ = p.board
                    x, y, _ = q["at"]
                    self.assertTrue(-2.5 <= x <= L + 2.5 and -2.5 <= y <= W + 2.5, f"{p.name} {q['name']} at {x}, {y}")

    def test_boards_all_have_pins(self):
        boards = [p for p in self.parts.values() if p.family == "boards"]
        self.assertEqual([p.name for p in boards if not p.pinout], [])

    def test_known_facts(self):
        pi = {q["num"]: q for q in self.by_name["Raspberry Pi 4 Model B"].pinout}
        self.assertEqual(pi[3]["name"], "GPIO2 SDA")
        self.assertEqual(pi[40]["name"], "GPIO21 PCM_DOUT")
        self.assertAlmostEqual(pi[1]["at"][0], 8.37, 2)
        self.assertLess(pi[1]["at"][1], pi[2]["at"][1])          # pin 1 on the inner row
        pico = {q["num"]: q for q in self.by_name["Raspberry Pi Pico"].pinout if q["group"] in ("J1", "J2")}
        self.assertEqual(pico[40]["name"], "VBUS")
        self.assertLess(pico[40]["at"][0], 3.0)                   # VBUS beside the USB end
        uno = {q["name"]: q for q in self.by_name["Arduino Uno R3"].pinout}
        self.assertAlmostEqual(uno["D0 RX"]["at"][0], 2.5 * 25.4, 2)
        a4988 = {q["name"]: q for q in self.by_name["A4988 stepper driver"].pinout}
        self.assertAlmostEqual(a4988["EN"]["at"][0], a4988["VMOT"]["at"][0], 2)   # EN faces VMOT
        self.assertEqual(len(self.by_name["ESP32 DevKitC V4"].pinout), 38)
        self.assertEqual(len(self.by_name["Arduino Mega 2560 R3"].pinout), 86)

    def test_tool(self):
        r = pinout("raspberry-pi-pico")
        self.assertTrue(r["ok"])
        self.assertIn("GP0", r["table"])


if __name__ == "__main__":
    unittest.main()
