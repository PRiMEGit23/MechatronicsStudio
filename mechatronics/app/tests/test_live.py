"""The Live simulation: boards' indicator LEDs, and the firmware runtime that drives them."""
import json
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from workbench import parts as P  # noqa: E402
from workbench.live.arduino import SketchError, transpile  # noqa: E402
from workbench.parts.indicators import runtime_info  # noqa: E402

DRIVE = re.compile(r"^(power|tx|rx|act|heartbeat|eth_link|eth_act|charge|full|pps|netlight|sensor|pin:[\w]+!?|rgb:\w+|"
                   r"rgb3:\w+,\w+,\w+!?|level:\d|blink:\d+:\d+|input:[\w+\- ]+!?|matrix:\d+:\d+)$")


def run(program_text, suffix, board, inputs=(), seconds=1.2):
    d = Path(tempfile.mkdtemp())
    prog = d / f"prog{suffix}"
    prog.write_text(program_text)
    bj = d / "board.json"
    bj.write_text(json.dumps(board))
    p = subprocess.Popen([sys.executable, "-m", "workbench.live", str(prog), "--board", str(bj)], cwd=APP, stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, text=True)
    time.sleep(0.3)
    for line in inputs:
        p.stdin.write(json.dumps(line) + "\n")
        p.stdin.flush()
        time.sleep(0.15)
    time.sleep(seconds)
    p.stdin.write('{"stop": true}\n')
    p.stdin.flush()
    out, _ = p.communicate(timeout=10)
    return [json.loads(x) for x in out.splitlines() if x.strip().startswith("{")]


class Indicators(unittest.TestCase):
    def test_every_controller_and_sbc_has_leds(self):
        lib = P._parts()
        boards = [p for p in lib.values() if p.family == "boards"]
        sbcs = [p for p in boards if p.category == "Single-board computers"]
        self.assertGreaterEqual(len(sbcs), 90)
        for p in boards:
            if p.category in ("Controller boards", "Single-board computers") and "module" not in p.name and "Camera" not in p.name:
                self.assertTrue(getattr(p, "leds", None), p.name)

    def test_leds_are_bodies_with_known_drives(self):
        for p in P._parts().values():
            if p.family != "boards":
                continue
            bodies = {c["params"].get("body_name") for c in p.script()["commands"]}
            labels = set()
            for led in getattr(p, "leds", []):
                self.assertIn(led["body"], bodies, p.name)
                self.assertRegex(led["drive"], DRIVE, f"{p.name}: {led['drive']}")
                self.assertNotIn(led["label"], labels, p.name)
                labels.add(led["label"])

    def test_pin_drives_name_real_pins(self):
        special = {"LED", "LEDR", "LEDG", "LEDB"}
        for p in P._parts().values():
            if p.family != "boards" or not getattr(p, "leds", None):
                continue
            info = runtime_info(p)
            keys = set(info["pins"].values()) | special
            for led in p.leds:
                m = re.match(r"pin:(\w+)", led["drive"])
                if m and info["kind"] == "mcu" and p.pinout:
                    # the LED's pin is a pin of the board, or one wired only to the LED (GPIO25 on a Pico, 13 on a Teensy)
                    self.assertTrue(m.group(1) in keys or m.group(1).isdigit() or re.fullmatch(r"P[A-K]\d+", m.group(1)), (p.name, led))
                m = re.match(r"input:(\S+?)!?$", led["drive"])
                if m:
                    self.assertIn(m.group(1), [x["name"] for x in p.pinout], (p.name, led))

    def test_pin_keys(self):
        lib = P._parts()
        uno = runtime_info(lib["arduino-uno-r3"])
        self.assertEqual(uno["pins"]["D13 SCK"], "13")
        self.assertEqual(uno["pins"]["A0"], "14")
        self.assertEqual(uno["led_builtin"], "13")
        node = runtime_info(next(p for p in lib.values() if p.name == "NodeMCU ESP8266 v3 (LoLin)"))
        self.assertEqual(node["consts"]["D4"], "2")
        pi = runtime_info(lib["raspberry-pi-4-model-b"])
        self.assertEqual(pi["pins"]["GPIO17"], "17")
        self.assertEqual(pi["kind"], "sbc")
        self.assertIn("ETH LINK", [x["label"] for x in pi["leds"]])


class Arduino(unittest.TestCase):
    def test_transpile_constructs(self):
        src = """
        #define WAIT 100
        int leds[] = {9, 10, 11};
        Servo s;
        int twice(int x) { return x * 2; }
        void setup() { pinMode(13, OUTPUT); for (int i = 0; i < 3; i++) pinMode(leds[i], OUTPUT); }
        void loop() {
          static int n = 0;
          n++;
          digitalWrite(13, n % 2 ? HIGH : LOW);
          switch (n) { case 1: break; default: n = twice(n) > 100 ? 0 : n; }
          int k = 0;
          do { k++; } while (k < 2);
          if (n > 3) delay(WAIT); else if (n == 2) { delay(1); } else delay(2);
        }
        """
        py, lines = transpile(src)
        compile(py, "x", "exec")
        self.assertEqual(len(py.splitlines()), len(lines))

    def test_errors_name_the_line(self):
        with self.assertRaises(SketchError) as e:
            transpile("struct P { int x; };\nvoid setup() {}\nvoid loop() {}\n")
        self.assertEqual(e.exception.line, 1)
        with self.assertRaises(SketchError):
            transpile("void setup() {}\n")

    def test_blink_and_button_run(self):
        sketch = """
        void setup() { pinMode(LED_BUILTIN, OUTPUT); pinMode(2, INPUT_PULLUP); pinMode(7, OUTPUT); Serial.begin(9600); }
        void loop() {
          digitalWrite(LED_BUILTIN, HIGH); delay(100); digitalWrite(LED_BUILTIN, LOW); delay(100);
          digitalWrite(7, digitalRead(2) == LOW);
          Serial.println("ok");
        }
        """
        ev = run(sketch, ".ino", {"kind": "mcu", "consts": {}, "led_builtin": "13"}, inputs=[{"pin": "2", "v": 0}])
        pins13 = [e["v"] for e in ev if e.get("ev") == "pin" and e["pin"] == "13"]
        self.assertGreaterEqual(len(pins13), 4)
        self.assertIn(1, [e["v"] for e in ev if e.get("ev") == "pin" and e["pin"] == "7"])
        self.assertTrue(any(e.get("ev") == "serial" for e in ev))


class Python(unittest.TestCase):
    def test_micropython(self):
        ev = run("from machine import Pin\nimport time\nled = Pin('LED', Pin.OUT)\nfor i in range(4):\n    led.toggle()\n    time.sleep(0.1)\n",
                 ".py", {"kind": "mcu", "consts": {}, "led_builtin": "LED"})
        self.assertEqual([e["v"] for e in ev if e.get("ev") == "pin"], [1, 0, 1, 0])

    def test_gpiozero(self):
        prog = "from gpiozero import LED, Button\nfrom signal import pause\nled = LED(17)\nb = Button(2)\nb.when_pressed = led.on\npause()\n"
        ev = run(prog, ".py", {"kind": "sbc", "consts": {}, "led_builtin": "17"}, inputs=[{"pin": "2", "v": 0}], seconds=0.5)
        self.assertEqual([e["v"] for e in ev if e.get("ev") == "pin" and e["pin"] == "17"], [0, 1])


if __name__ == "__main__":
    unittest.main()
