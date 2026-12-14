"""Indicator LEDs on boards and modules, and what lights each one, so a placed board works in the Live
simulation as the real one does: the power LED comes on with power, the user LED follows its pin,
TX/RX flicker with serial traffic, an SBC's activity LED flickers once it boots, relay LEDs follow
their inputs, a charger's LEDs show charging and full, a GPS module's LED blinks once it has a fix.

Every LED is a body named "LED <label>" on the board's top (a 0805 or 0603 package in its unlit,
water-clear tint), recorded on the part as `p.leds`:
    {"label", "color", "body", "at": [x, y, z], "drive"}
Drives (the Live panel reads them):
    power                     on while the board is powered
    pin:<key>[!]              follows a firmware pin (key: the number the code uses, "13", "25",
                              "PC13", "LED"); "!" = lit when the pin is LOW
    rgb:<key>                 an addressable RGB pixel on that pin (neopixelWrite, rgbLedWrite …)
    rgb3:<r>,<g>,<b>[!]       a three-pin RGB LED
    tx | rx                   serial traffic out / in
    act | heartbeat           an SBC's storage activity / Linux heartbeat trigger, after boot
    eth_link | eth_act        Ethernet link / traffic, when the network is connected
    charge | full | level:<k> battery charging / charged / k-th of 4 level LEDs
    pps                       1 pulse per second once the GPS has a fix
    netlight                  a modem's network LED (fast while searching, slow when registered)
    blink:<on ms>:<off ms>    blinks while powered (a Bluetooth module waiting to pair)
    input:<pin label>[!]      follows the signal wired to this module's own pin (a relay's IN1)
    sensor                    a sensor module's output LED (the panel's trigger switch)
    matrix:<row>:<col>        a dot of an LED matrix (the panel animates it)
Positions are from the boards' layouts where known; elsewhere the LEDs sit by an edge as on most
clones ("typical"). Pin keys: `pin_keys(p)` maps each pinout label to the key firmware uses for it.
"""
import re

from .build import Part

LIT = {"red": "#ff2a1a", "green": "#2dff4a", "blue": "#2a6bff", "yellow": "#ffd400", "white": "#ffffff", "orange": "#ff8a00",
       "amber": "#ffb000", "rgb": "#ffffff"}


def _dims(p):
    """The board's length, width and thickness (its box when it was not built as a board)."""
    b = getattr(p, "board", None)
    if b:
        return b
    return (p.hi[0] - p.lo[0], p.hi[1] - p.lo[1], 1.0)


def led(p: Part, label, color, x, y, drive, size="0805", z=None):
    w, h = (2.0, 1.25) if size == "0805" else (1.6, 0.8) if size == "0603" else (3.0, 3.0)
    t = _dims(p)[2]
    zz = t if z is None else z
    body = f"LED {label}"
    p.box(w, h, 0.6, (x - w / 2, y - h / 2, zz), f"led_off_{color}", body)
    if not hasattr(p, "leds"):
        p.leds = []
    p.leds.append({"label": label, "color": color, "lit": LIT[color], "body": body, "at": [round(x, 3), round(y, 3), round(zz + 0.6, 3)],
                   "drive": drive})


def _col(p, items, x=None, y0=2.5, step=2.6):
    """LEDs in a column by the right edge (or at x)."""
    L, W, _ = _dims(p)
    xx = L - 2.4 if x is None else x
    for i, (label, color, drive) in enumerate(items):
        led(p, label, color, xx, y0 + i * step, drive)


def _row(p, items, y=None, x0=3.0, step=2.8):
    L, W, _ = _dims(p)
    yy = W - 2.4 if y is None else y
    for i, (label, color, drive) in enumerate(items):
        led(p, label, color, x0 + i * step, yy, drive)


# ------------------------------------------------------------------------------------------ boards by name
UNO_LIKE = ("Arduino Uno R3", "Arduino Leonardo", "Arduino Uno R4 Minima")


def _uno(p, on_x=61.2):
    for label, color, y, drive in (("L", "yellow", 42.6, "pin:13"), ("TX", "yellow", 39.8, "tx"), ("RX", "yellow", 37.4, "rx")):
        led(p, label, color, 27.3, y, drive)
    led(p, "ON", "green", on_x, 38.0, "power")


def _nano(p, rgb=None, txrx=True):
    L, W, _ = _dims(p)
    items = [("L", "yellow", "pin:13"), ("ON", "green", "power")]
    if txrx:
        items += [("TX", "yellow", "tx"), ("RX", "yellow", "rx")]
    for i, (label, color, drive) in enumerate(items):
        led(p, label, color, L * 0.42 + i * 2.6, W / 2 + 3.0, drive)
    if rgb:
        led(p, "RGB", "rgb", L * 0.42, W / 2 - 3.0, f"rgb3:{rgb}", "0805")


def _esp_rgb(p, pin):
    L, W, _ = _dims(p)
    led(p, "PWR", "red", 9.0, W - 6.0, "power")
    led(p, "RGB", "rgb", 13.0, W / 2, f"rgb:{pin}", "rgb5050")


def place(p: Part):
    n = p.name
    L, W, t = _dims(p)
    cat = p.category
    # ------------------------------------------------------------- Arduino and MCU boards
    if n in UNO_LIKE:
        return _uno(p)
    if n in ("Arduino Mega 2560 R3", "Arduino Due"):
        return _uno(p, on_x=80.0)
    if n == "Arduino UNO Q":
        led(p, "PWR", "green", 61.2, 42.0, "power")
        for r in range(8):
            for c in range(13):
                led(p, f"M{r}.{c}", "blue", 37.0 + c * 2.15, 28.5 - r * 2.15, f"matrix:{r}:{c}", "0603")
        return
    if n == "Arduino Nano":
        return _nano(p)
    if n in ("Arduino Nano Every", "Arduino Nano 33 IoT"):
        return _nano(p, txrx=False)
    if n == "Arduino Nano ESP32":
        return _nano(p, rgb="14,15,16!", txrx=False)
    if n == "Arduino Nano 33 BLE Sense":
        return _nano(p, rgb="LEDR,LEDG,LEDB!", txrx=False)
    if n == "Arduino Nano RP2040 Connect":
        return _nano(p, rgb="LEDR,LEDG,LEDB", txrx=False)
    if n == "Arduino Pro Mini":
        return _col(p, [("PWR", "red", "power"), ("L", "green", "pin:13")])
    if n == "Arduino Micro":
        return _nano(p)
    if n == "Arduino Portenta H7":
        led(p, "RGB", "rgb", L * 0.5, W * 0.6, "rgb3:LEDR,LEDG,LEDB!")
        led(p, "CHG", "orange", L * 0.5 + 3, W * 0.6, "charge")
        return
    if n == "ESP32 DevKitC V4":
        return led(p, "PWR", "red", 9.0, W - 6.0, "power")
    if n == "ESP32 DevKit V1 (30 pin)":
        led(p, "PWR", "red", 8.0, W - 7.0, "power")
        return led(p, "IO2", "blue", 8.0, 7.0, "pin:2")
    if n == "ESP32-S3-DevKitC-1":
        return _esp_rgb(p, "48")
    if n in ("ESP32-C3-DevKitM-1", "ESP32-C6-DevKitC-1", "ESP32-H2-DevKitM-1"):
        return _esp_rgb(p, "8")
    if n.startswith("NodeMCU"):
        led(p, "IO2", "blue", L - 9.0, W / 2 + 4.0, "pin:2!")
        return led(p, "IO16", "blue", 9.0, W / 2 - 4.0, "pin:16!")
    if n == "Wemos D1 mini":
        return led(p, "IO2", "blue", L - 6.0, W - 4.0, "pin:2!")
    if n == "Wemos D1 mini ESP32":
        return led(p, "IO2", "blue", L - 6.0, W - 4.0, "pin:2")
    if n == "ESP32-C3 SuperMini":
        led(p, "PWR", "red", 5.0, W - 3.0, "power")
        return led(p, "IO8", "blue", 5.0, 3.0, "pin:8!")
    if n == "Seeed XIAO ESP32-C3":
        return led(p, "CHG", "red", 4.0, W - 3.0, "charge")
    if n == "Seeed XIAO ESP32-S3":
        led(p, "USER", "orange", 4.0, 3.0, "pin:21!")
        return led(p, "CHG", "red", 4.0, W - 3.0, "charge")
    if n == "Seeed XIAO RP2040":
        led(p, "PWR", "red", 4.0, W - 3.0, "power")
        led(p, "USER", "rgb", 4.0, 3.0, "rgb3:17,16,25!")
        return led(p, "NEOPIXEL", "rgb", 8.0, W / 2, "rgb:12", "rgb5050")
    if n == "ESP32-CAM":
        led(p, "FLASH", "white", 8.0, 4.0, "pin:4", "rgb5050")
        return led(p, "IO33", "red", 34.0, 4.0, "pin:33!")
    if n == "ESP-01S (ESP8266)":
        return led(p, "IO2", "blue", 4.0, W - 3.0, "pin:2!")
    if n in ("Raspberry Pi Pico", "Raspberry Pi Pico 2"):
        return led(p, "LED", "green", 4.8, 16.2, "pin:25")
    if n in ("Raspberry Pi Pico W", "Raspberry Pi Pico 2 W"):
        return led(p, "LED", "green", 4.8, 16.2, "pin:LED")
    if n == "STM32 Blue Pill (F103C8)":
        led(p, "PWR", "red", L * 0.62, W / 2 + 4.0, "power")
        return led(p, "PC13", "green", L * 0.62, W / 2 - 4.0, "pin:PC13!")
    if n == "STM32 Black Pill (F411)":
        led(p, "PWR", "red", L * 0.62, W / 2 + 4.0, "power")
        return led(p, "C13", "blue", L * 0.62, W / 2 - 4.0, "pin:PC13!")
    if n.startswith("Teensy"):
        return led(p, "13", "orange", L * 0.55, W / 2, "pin:13")
    if n == "Adafruit Feather (generic)":
        led(p, "13", "red", 6.0, W - 4.0, "pin:13")
        return led(p, "CHG", "orange", 6.0, 4.0, "charge")
    if n == "Adafruit Feather RP2040":
        led(p, "13", "red", 6.0, W - 4.0, "pin:13")
        led(p, "NEOPIXEL", "rgb", 12.0, W / 2, "rgb:16", "rgb5050")
        return led(p, "CHG", "orange", 6.0, 4.0, "charge")
    if n == "micro:bit V2":
        for r in range(5):
            for c in range(5):
                led(p, f"M{r}.{c}", "red", L / 2 - 8.0 + c * 4.0, W / 2 + 8.0 - r * 4.0, f"matrix:{r}:{c}", "0603")
        return led(p, "MIC", "red", L / 2 + 13.0, W / 2 + 10.0, "power", "0603")
    if n == "STM32 Nucleo-64":
        led(p, "LD1 COM", "red", 12.0, W - 6.0, "power")
        led(p, "LD2", "green", 35.0, 33.0, "pin:13")
        return led(p, "LD3 PWR", "red", 18.0, W - 6.0, "power")
    if n == "STM32 Nucleo-32 L432KC":
        led(p, "LD1 COM", "red", 6.0, W - 3.0, "power")
        led(p, "LD2 PWR", "green", 9.0, W - 3.0, "power")
        return led(p, "LD3", "green", L - 6.0, W / 2, "pin:13")
    if n == "STM32 Nucleo-144 F767ZI":
        led(p, "LD1", "green", 30.0, 30.0, "pin:PB0")
        led(p, "LD2", "blue", 33.0, 30.0, "pin:PB7")
        led(p, "LD3", "red", 36.0, 30.0, "pin:PB14")
        led(p, "LD4 COM", "red", 12.0, W - 6.0, "power")
        return led(p, "LD5 PWR", "green", 18.0, W - 6.0, "power")
    # ------------------------------------------------------------- single-board computers
    if cat == "Single-board computers":
        return _sbc_leds(p)
    # ------------------------------------------------------------- modules by kind
    m = re.match(r"Relay module (\d+) channel", n)
    if m:
        k = int(m.group(1))
        from .families_boards import relay_slot
        led(p, "PWR", "red", 5.0, 2.5, "power")
        for i in range(k):
            x0, y0 = relay_slot(k, L, W, i)
            if y0 > 5.0:
                led(p, f"IN{i + 1}", "red", x0 + 7.75, y0 - 2.4, f"input:IN{i + 1}!")
            else:
                led(p, f"IN{i + 1}", "red", x0 + 17.5, y0 + 4.0, f"input:IN{i + 1}!")
        return
    if n == "ULN2003 stepper board":
        for i, c in enumerate("ABCD"):
            led(p, c, "red", L - 5.0, 8.0 + i * 4.5, f"input:IN{i + 1}")
        return
    if n.startswith("TP4056"):
        led(p, "CHRG", "red", L / 2 - 2.0, W - 3.5, "charge")
        return led(p, "STDBY", "blue", L / 2 + 2.0, W - 3.5, "full")
    if n.startswith("TP5100") or n.startswith("XL4015"):
        led(p, "CHG", "red", L - 4.0, W - 3.5, "charge")
        return led(p, "FULL", "green", L - 4.0, W - 6.5, "full")
    if n.startswith("IP5306"):
        for i in range(4):
            led(p, f"BAT{i + 1}", "blue", 4.0 + i * 3.0, W - 3.0, f"level:{i + 1}")
        return
    if n.startswith("HC-05"):
        return led(p, "STATE", "red", L - 5.0, W - 3.0, "blink:120:120")
    if n.startswith("NEO-"):
        return led(p, "PPS", "green", L - 5.0, 4.0, "pps")
    if n.startswith("SIM800L"):
        return led(p, "NET", "red", L - 4.0, W - 3.0, "netlight")
    if n in ("CH340G USB-UART", "CP2102 USB-UART"):
        return _col(p, [("PWR", "red", "power"), ("TXD", "blue", "tx"), ("RXD", "blue", "rx")])
    if n == "MAX7219 8x8 LED matrix module":
        for r in range(8):
            for c in range(8):
                led(p, f"M{r}.{c}", "red", 2.0 + c * 4.0, 2.0 + r * 4.0, f"matrix:{r}:{c}", "rgb5050")
        return
    if n == "Raspberry Pi Sense HAT":
        for r in range(8):
            for c in range(8):
                led(p, f"M{r}.{c}", "rgb", 20.0 + c * 3.0, 10.0 + r * 3.0, f"matrix:{r}:{c}", "0805")
        return
    if n == "TTP223 capacitive touch":
        return led(p, "TOUCH", "red", L - 3.0, W / 2, "sensor")
    if n == "TCS34725 colour sensor":
        return led(p, "ILLUM", "white", L / 2 + 3.0, W / 2, "power", "rgb5050")
    if n == "MAX30102 pulse oximeter":
        return led(p, "EMITTER", "red", L / 2 + 1.5, W / 2, "power", "0603")
    if re.search(r"IR obstacle|TCRT5000|Sound sensor|LDR light sensor|Flame sensor|Rain sensor|Gas sensor MQ|MQ-\d|Hall sensor module|A3144|Reed switch",
                 n):
        return _col(p, [("PWR", "red", "power"), ("DO", "green", "sensor")])
    POWER_ONLY = {
        "red": ("MPU-6050", "MPU-9250", "ICM-20948", "DS3231", "ACS712", "DHT11 module", "RC522", "PN532", "MCP2515", "MAX485", "PCF8574",
                "AMS1117", "L298N", "Arduino CNC Shield", "DFPlayer", "SX1278", "HC-12", "W5500", "MicroSD", "HX711"),
        "green": ("BNO055", "LSM6DSOX", "PCA9685", "Adafruit Motor Shield", "L293D motor shield", "Cytron MDD10A", "Arduino Ethernet Shield",
                  "BTT SKR", "BTT Octopus", "RAMPS", "Raspberry Pi PoE+ HAT", "INA226", "INA219", "ADS1115", "BME280", "SHT31", "VL53L1X"),
    }
    for color, names in POWER_ONLY.items():
        if any(n.startswith(k) or k in n for k in names):
            if n in ("HX711 load cell amplifier", "MicroSD card module", "SX1278 LoRa module (Ra-02)", "DFPlayer Mini MP3"):
                return None              # these have no LEDs
            items = [("PWR", color, "power")]
            if "Ethernet Shield" in n or n.startswith("W5500"):
                items += [("LINK", "green", "eth_link"), ("ACT", "yellow", "eth_act")]
            if n.startswith("BTT") or n.startswith("RAMPS"):
                items += [("STATUS", "blue", "heartbeat")]
            return _col(p, items)
    return None


def _sbc_leds(p):
    n = p.name
    L, W, t = _dims(p)
    if n in ("Raspberry Pi 5",):
        led(p, "PWR", "red", 3.5, 10.0, "power", "0603")
        led(p, "ACT", "green", 3.5, 12.5, "act", "0603")
    elif n.startswith("Raspberry Pi Zero"):
        led(p, "ACT", "green", 58.0, 6.5, "act", "0603")
    elif n.startswith("Raspberry Pi Compute Module"):
        led(p, "ACT", "green", 50.0, 33.0, "act", "0603")
    elif n.startswith("Raspberry Pi") and "Camera" not in n:
        led(p, "PWR", "red", 1.6, 41.0, "power", "0603")
        led(p, "ACT", "green", 1.6, 44.0, "act", "0603")
    elif n.startswith("Beagle") or n.startswith("PocketBeagle"):
        led(p, "PWR", "blue", L - 6.0, 4.0, "power")
        for i, d in enumerate(("heartbeat", "act", "act", "act")):
            led(p, f"USR{i}", "blue", L - 18.0 + i * 2.6, W - 4.0, d)
    elif "Jetson" in n:
        led(p, "PWR", "green", 6.0, 6.0, "power")
    elif n.startswith(("Radxa", "Rock")):
        led(p, "PWR", "green", 4.0, 8.0, "power")
        led(p, "STATUS", "blue", 4.0, 10.6, "heartbeat")
    elif n.startswith(("ODROID", "Khadas", "Pine64", "FriendlyElec", "Orange Pi", "Banana Pi", "Libre Computer", "ASUS Tinker",
                       "StarFive", "Milk-V", "Sipeed", "Luckfox", "Mango Pi", "Google Coral", "Particle")):
        led(p, "PWR", "red", 4.0, 8.0, "power")
        led(p, "STATUS", "green", 4.0, 10.6, "heartbeat")
    elif n.startswith(("LattePanda", "UP ", "UP Board", "UP Squared", "Seeed ODYSSEY", "Arduino UNO Q")):
        led(p, "PWR", "green", 4.0, 8.0, "power")
        led(p, "SATA/eMMC", "orange", 4.0, 10.6, "act")
    elif n == "Raspberry Pi Camera Module 3":
        return
    else:
        led(p, "PWR", "red", 4.0, 8.0, "power")
    # Ethernet jack LEDs: on the front of each RJ45, link (green) and activity (amber)
    for kind, edge, off, z_top in getattr(p, "_jacks", []):
        a = 16.0
        if edge == "R":
            pts = ((L + 0.5, off + 2.5), (L + 0.5, off + a - 2.5))
        elif edge == "L":
            pts = ((-0.5, off + 2.5), (-0.5, off + a - 2.5))
        elif edge == "B":
            pts = ((off + 2.5, -0.5), (off + a - 2.5, -0.5))
        else:
            pts = ((off + 2.5, W + 0.5), (off + a - 2.5, W + 0.5))
        k = sum(1 for x in getattr(p, "leds", []) if x["label"].startswith("ETH LINK"))
        suffix = f" {k + 1}" if k else ""
        led(p, f"ETH LINK{suffix}", "green", pts[0][0], pts[0][1], "eth_link", "0805", z=z_top)
        led(p, f"ETH ACT{suffix}", "amber", pts[1][0], pts[1][1], "eth_act", "0805", z=z_top)


# ------------------------------------------------------------------------------------------ pins
def pin_keys(p) -> dict:
    """Each pinout label -> the key firmware uses for it ("D13 SCK" -> "13", "GPIO2" -> "2",
    "GP25" -> "25", "PC13" -> "PC13", "A0" on an Uno -> "14"), and the board's named constants."""
    n = p.name
    analog_base = 54 if ("Mega" in n or "Due" in n) else 17 if ("ESP8266" in n or "D1 mini" in n and "ESP32" not in n) else 14
    keys, consts = {}, {}
    for pin in getattr(p, "pinout", []):
        label = pin["name"]
        toks = label.replace("/", " ").split()
        key = None
        for tok in toks:
            m = re.fullmatch(r"(?:GPIO|IO|GP|G)(\d+)", tok)
            if m:
                key = str(int(m.group(1)))
                break
        if key is None:
            for tok in toks:
                if re.fullmatch(r"P[A-K]\d{1,2}", tok):
                    key = tok
                    break
        if key is None:
            for tok in toks:
                m = re.fullmatch(r"D(\d+)", tok)
                if m:
                    key = m.group(1)
                    break
        if key is None:
            for tok in toks:
                m = re.fullmatch(r"A(\d+)", tok)
                if m and "Nucleo" not in n:
                    key = str(analog_base + int(m.group(1)))
                    break
                if m:
                    key = tok
                    break
        if key is None and toks and re.fullmatch(r"\d+", toks[0]):
            key = toks[0]
        if key is None and toks and re.fullmatch(r"P(\d+)", toks[0]) and "micro:bit" in n:
            key = toks[0][1:]
        if key is not None:
            keys[label] = key
            for tok in toks:
                if re.fullmatch(r"(?:D|A|GP|GPIO|IO)\d+|P[A-K]\d{1,2}", tok):
                    consts[tok] = key
    return {"keys": keys, "consts": consts}


BUILTIN = {"Arduino": "13", "ESP32 DevKit V1 (30 pin)": "2", "ESP32 DevKitC V4": "2", "NodeMCU": "2", "Wemos D1 mini": "2",
           "ESP32-C3 SuperMini": "8", "Seeed XIAO ESP32-S3": "21", "Seeed XIAO RP2040": "17", "Raspberry Pi Pico W": "LED",
           "Raspberry Pi Pico 2 W": "LED", "Raspberry Pi Pico": "25", "STM32 Blue Pill": "PC13", "STM32 Black Pill": "PC13",
           "Teensy": "13", "Adafruit Feather": "13", "ESP32-S3-DevKitC-1": "48", "ESP32-C3-DevKitM-1": "8", "ESP32-C6-DevKitC-1": "8",
           "ESP32-H2-DevKitM-1": "8", "ESP32-CAM": "33", "ESP-01S": "2", "STM32 Nucleo": "13", "Arduino Nano ESP32": "13"}


def runtime_info(p) -> dict:
    """What the Live panel needs about a board: its LEDs, pin keys, built-in LED and kind."""
    kind = "sbc" if p.category == "Single-board computers" else "mcu" if p.category == "Controller boards" else "module"
    if p.name == "Arduino UNO Q":
        kind = "mcu"                     # its sketch runs on the STM32; the Linux side is not simulated
    builtin = ""
    for k in sorted(BUILTIN, key=len, reverse=True):
        if p.name.startswith(k):
            builtin = BUILTIN[k]
            break
    if kind == "sbc":
        builtin = "17"
    if p.name == "Arduino UNO Q":
        builtin = "13"                   # the demo blinks GPIO17 (pin 11) on a 40-pin header
    pk = pin_keys(p)
    return {"id": p.id, "name": p.name, "kind": kind, "leds": getattr(p, "leds", []), "pins": pk["keys"], "consts": pk["consts"],
            "led_builtin": builtin}


def apply(p) -> bool:
    if p.family != "boards":
        return False
    place(p)
    return bool(getattr(p, "leds", None))
