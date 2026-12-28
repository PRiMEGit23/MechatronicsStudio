"""Named pinouts of the library's boards and modules: where each connection is and what it is.

Every board or module with a pinout here gets real connectors in its model (one body per pin,
named "<connector>-<number> <name>", so hovering a pin in the model names it), a pin table with
the library entry, and the stand-in headers it was drawn with before are dropped.

Coordinates are those of the part (board lower-left corner at the origin, component side up),
in mm. Pin names follow the maker's silkscreen or pinout card. How sure each one is goes in
its `pin_source`:
  * "maker pinout": names and positions from the maker's pinout and mechanical drawing;
  * "maker pinout, header position from the board size": names from the maker, positions placed
    on the 2.54 mm grid where the board's size puts them (within about 1 mm);
  * "typical clone": the common clone's silkscreen; clones differ in pin order, so check the
    printing on yours before wiring.
"""
from __future__ import annotations

P = 2.54
IN = 25.4


def _t(p) -> float:
    return getattr(p, "board", (0, 0, 1.6))[2]


def _wh(p):
    b = getattr(p, "board", None)
    if b:
        return b[0], b[1]
    return p.hi[0] - p.lo[0], p.hi[1] - p.lo[1]


def row(p, g, names, x, y, dx=P, dy=0.0, kind="male_down"):
    p.header(g, names, (x, y), (dx, dy), kind, _t(p))


def edge(p, g, names, side="left", kind="male_down", inset=1.27, at=None, pitch=P):
    """A single row centred on one edge of the board (or starting at `at` along it)."""
    L, W = _wh(p)
    n = len(names)
    span = (n - 1) * pitch
    if side in ("left", "right"):
        x = inset if side == "left" else L - inset
        y0 = at if at is not None else W / 2 + span / 2
        row(p, g, names, x, y0, 0.0, -pitch, kind)
    else:
        y = inset if side == "bottom" else W - inset
        x0 = at if at is not None else L / 2 - span / 2
        row(p, g, names, x0, y, pitch, 0.0, kind)


def two_rows(p, g1, n1, g2, n2, x0, y1, y2, dx=P, kind="male_down"):
    """Two facing rows (a DIP-style module): n1 along y1 from x0, n2 along y2 from x0."""
    row(p, g1, n1, x0, y1, dx, 0.0, kind)
    row(p, g2, n2, x0, y2, dx, 0.0, kind)


PI40 = ["3V3", "5V", "GPIO2 SDA", "5V", "GPIO3 SCL", "GND", "GPIO4", "GPIO14 TXD", "GND", "GPIO15 RXD", "GPIO17", "GPIO18 PCM_CLK",
        "GPIO27", "GND", "GPIO22", "GPIO23", "3V3", "GPIO24", "GPIO10 MOSI", "GND", "GPIO9 MISO", "GPIO25", "GPIO11 SCLK", "GPIO8 CE0",
        "GND", "GPIO7 CE1", "GPIO0 ID_SD", "GPIO1 ID_SC", "GPIO5", "GND", "GPIO6", "GPIO12 PWM0", "GPIO13 PWM1", "GND", "GPIO19 PCM_FS",
        "GPIO16", "GPIO26", "GPIO20 PCM_DIN", "GND", "GPIO21 PCM_DOUT"]

JETSON40 = ["3V3", "5V", "I2C1_SDA", "5V", "I2C1_SCL", "GND", "GPIO09", "UART1_TXD", "GND", "UART1_RXD", "UART1_RTS", "I2S0_SCLK",
            "SPI1_SCK", "GND", "GPIO12", "SPI1_CS1", "3V3", "SPI1_CS0", "SPI0_MOSI", "GND", "SPI0_MISO", "SPI1_MISO", "SPI0_SCK",
            "SPI0_CS0", "GND", "SPI0_CS1", "I2C0_SDA", "I2C0_SCL", "GPIO01", "GND", "GPIO11", "GPIO07", "GPIO13", "GND", "I2S0_FS",
            "UART1_CTS", "SPI1_MOSI", "I2S0_DIN", "GND", "I2S0_DOUT"]

# A Pi-format 40-pin header whose GPIO functions differ by board: power pins named, GPIOs by number.
PI_POWER = {1: "3V3", 2: "5V", 4: "5V", 6: "GND", 9: "GND", 14: "GND", 17: "3V3", 20: "GND", 25: "GND", 30: "GND", 34: "GND", 39: "GND"}
GENERIC40 = [PI_POWER.get(i, f"GPIO (pin {i})") for i in range(1, 41)]


def pi_header(p, x1, y_odd, y_even, names=PI40, kind="male_up", g="J8"):
    """A 2 × 20 header: pin 1 at (x1, y_odd), odd pins on the y_odd row, even on y_even."""
    p.header(g, names, (x1, y_odd), (P, 0.0), kind, _t(p), row2=("zigzag", (x1, y_even)))


def uno_headers(p, kind="female_up", mega=False):
    """Arduino Uno R3 headers at the shield-standard positions (inches from the lower-left corner,
    USB and power jack on the left edge)."""
    top = 2.0 * IN
    row(p, "J1", ["SCL", "SDA", "AREF", "GND", "D13 SCK", "D12 MISO", "D11 MOSI", "D10 SS", "D9", "D8"], 0.74 * IN, top, kind=kind)
    row(p, "J2", ["D7", "D6", "D5", "D4", "D3", "D2", "D1 TX", "D0 RX"], 1.80 * IN, top, kind=kind)
    row(p, "J3", ["NC", "IOREF", "RESET", "3V3", "5V", "GND", "GND", "VIN"], 1.10 * IN, 0.1 * IN, kind=kind)
    if not mega:
        row(p, "J4", ["A0", "A1", "A2", "A3", "A4 SDA", "A5 SCL"], 2.00 * IN, 0.1 * IN, kind=kind)
        return
    row(p, "J4", ["A0", "A1", "A2", "A3", "A4", "A5", "A6", "A7"], 2.00 * IN, 0.1 * IN, kind=kind)
    row(p, "J5", ["A8", "A9", "A10", "A11", "A12", "A13", "A14", "A15"], 2.80 * IN, 0.1 * IN, kind=kind)
    row(p, "J6", ["D14 TX3", "D15 RX3", "D16 TX2", "D17 RX2", "D18 TX1", "D19 RX1", "D20 SDA", "D21 SCL"], 2.60 * IN, top, kind=kind)
    left = ["5V"] + [f"D{n}" for n in range(22, 53, 2)] + ["GND"]
    right = ["5V"] + [f"D{n}" for n in range(23, 54, 2)] + ["GND"]
    row(p, "J7", left, 3.70 * IN, top, 0.0, -P, kind)
    row(p, "J8", right, 3.80 * IN, top, 0.0, -P, kind)


NANO_A = ["D13 SCK", "3V3", "AREF", "A0", "A1", "A2", "A3", "A4 SDA", "A5 SCL", "A6", "A7", "5V", "RESET", "GND", "VIN"]
NANO_B = ["D12 MISO", "D11 MOSI", "D10", "D9", "D8", "D7", "D6", "D5", "D4", "D3", "D2", "GND", "RESET", "D0 RX", "D1 TX"]


def nano(p, a=NANO_A, b=NANO_B, x0=5.07):
    L, W = _wh(p)
    row(p, "J1", a, x0, W / 2 - 7.62)
    row(p, "J2", b, x0, W / 2 + 7.62)


SPECS = {}


def spec(*names, source="maker pinout"):
    def deco(fn):
        for n in names:
            SPECS[n] = (fn, source)
        return fn
    return deco


# ---------------------------------------------------------------------------------------- Arduino
@spec("Arduino Uno R3", "Arduino Leonardo", "Arduino Uno R4 Minima", "Arduino Uno proto shield", "Arduino prototyping shield",
      "Arduino Ethernet Shield 2", "Adafruit Motor Shield V2", "L293D motor shield")
def _uno(p):
    uno_headers(p)


@spec("Arduino CNC Shield V3", source="maker pinout, header position from the board size")
def _cnc(p):
    # A shield: male pins down into the Uno, the GRBL axis drivers on top.
    uno_headers(p, "male_down")
    for i, axis in enumerate(("X", "Y", "Z", "A")):
        x = 6 + i * 15.5
        row(p, f"{axis}-DRV", ["EN", "MS1", "MS2", "MS3", "RST", "SLP", "STEP", "DIR"], x, 14.0, 0.0, P, "female_up")
        row(p, f"{axis}-MOT", ["2B", "2A", "1A", "1B"], x + 3.0, 44.0, P, 0.0, "male_up")
    row(p, "PWR", ["12-36V +", "GND"], 6.0, 50.0, 5.08, 0.0, "screw")


@spec("Arduino Mega 2560 R3", "Arduino Due", source="maker pinout, header position from the board size")
def _mega(p):
    uno_headers(p, mega=True)


@spec("Arduino Nano", "Arduino Nano Every", "Arduino Nano 33 BLE Sense")
def _nano(p):
    nano(p)


@spec("Arduino Nano 33 IoT", "Arduino Nano RP2040 Connect")
def _nano33(p):
    nano(p, [n.replace("5V", "+5V") for n in NANO_A])


@spec("Arduino Nano ESP32")
def _nano_esp(p):
    a = ["D13 SCK", "3V3", "B0", "A0", "A1", "A2", "A3", "A4 SDA", "A5 SCL", "A6", "A7", "VBUS", "B1", "GND", "VIN"]
    nano(p, a)


@spec("Arduino Pro Mini", source="typical clone")
def _promini(p):
    L, W = _wh(p)
    row(p, "J1", ["RAW", "GND", "RST", "VCC", "A3", "A2", "A1", "A0", "D13", "D12", "D11", "D10"], 1.27 + 2.54, W - 1.27)
    row(p, "J2", ["TX0", "RX1", "RST", "GND", "D2", "D3", "D4", "D5", "D6", "D7", "D8", "D9"], 1.27 + 2.54, 1.27)
    edge(p, "FTDI", ["GND", "GND", "VCC", "RX", "TX", "DTR"], "left", "male_up")


@spec("Arduino Micro", source="maker pinout, header position from the board size")
def _micro(p):
    L, W = _wh(p)
    a = ["D13", "3V3", "AREF", "A0", "A1", "A2", "A3", "A4", "A5", "NC", "NC", "5V", "RESET", "GND", "VIN", "MISO", "SCK"]
    b = ["D12", "D11", "D10", "D9", "D8", "D7", "D6", "D5", "D4", "D3 SCL", "D2 SDA", "GND", "RESET", "D0 RX", "D1 TX", "SS", "MOSI"]
    row(p, "J1", a, 3.0, W / 2 - 7.62)
    row(p, "J2", b, 3.0, W / 2 + 7.62)


# ---------------------------------------------------------------------------------------- ESP32 / ESP8266
@spec("ESP32 DevKitC V4", source="maker pinout, header position from the board size")
def _devkitc(p):
    L, W = _wh(p)
    j2 = ["3V3", "EN", "SENSOR_VP GPIO36", "SENSOR_VN GPIO39", "GPIO34", "GPIO35", "GPIO32", "GPIO33", "GPIO25", "GPIO26", "GPIO27",
          "GPIO14", "GPIO12", "GND", "GPIO13", "SD2 GPIO9", "SD3 GPIO10", "CMD GPIO11", "5V"]
    j3 = ["GND", "GPIO23", "GPIO22", "TXD0 GPIO1", "RXD0 GPIO3", "GPIO21", "GND", "GPIO19", "GPIO18", "GPIO5", "GPIO17", "GPIO16",
          "GPIO4", "GPIO0", "GPIO2", "GPIO15", "SD1 GPIO8", "SD0 GPIO7", "CLK GPIO6"]
    x1 = L - 5.0     # pin 1 at the antenna end
    row(p, "J2", j2, x1, W / 2 + 12.7, -P)
    row(p, "J3", j3, x1, W / 2 - 12.7, -P)


@spec("ESP32 DevKit V1 (30 pin)", source="typical clone")
def _doit(p):
    L, W = _wh(p)
    a = ["EN", "GPIO36 VP", "GPIO39 VN", "GPIO34", "GPIO35", "GPIO32", "GPIO33", "GPIO25", "GPIO26", "GPIO27", "GPIO14", "GPIO12",
         "GPIO13", "GND", "VIN"]
    b = ["GPIO23", "GPIO22", "GPIO1 TX0", "GPIO3 RX0", "GPIO21", "GPIO19", "GPIO18", "GPIO5", "GPIO17 TX2", "GPIO16 RX2", "GPIO4",
         "GPIO2", "GPIO15", "GND", "3V3"]
    x1 = L - 6.0
    row(p, "J1", a, x1, W / 2 + 11.43, -P)
    row(p, "J2", b, x1, W / 2 - 11.43, -P)


@spec("ESP32-S3-DevKitC-1", source="maker pinout, header position from the board size")
def _s3(p):
    L, W = _wh(p)
    j1 = ["3V3", "3V3", "RST", "GPIO4", "GPIO5", "GPIO6", "GPIO7", "GPIO15", "GPIO16", "GPIO17", "GPIO18", "GPIO8", "GPIO3", "GPIO46",
          "GPIO9", "GPIO10", "GPIO11", "GPIO12", "GPIO13", "GPIO14", "5V", "GND"]
    j3 = ["GND", "GPIO43 TX", "GPIO44 RX", "GPIO1", "GPIO2", "GPIO42", "GPIO41", "GPIO40", "GPIO39", "GPIO38", "GPIO37", "GPIO36",
          "GPIO35", "GPIO0", "GPIO45", "GPIO48", "GPIO47", "GPIO21", "GPIO20", "GPIO19", "GND", "GND"]
    x1 = L - 5.0
    row(p, "J1", j1, x1, W / 2 + 11.43, -P)
    row(p, "J3", j3, x1, W / 2 - 11.43, -P)


@spec("ESP32-C3-DevKitM-1", "ESP32-C6-DevKitC-1", "ESP32-H2-DevKitM-1", source="typical clone")
def _c3(p):
    L, W = _wh(p)
    if "C6" in p.name:
        j1 = ["3V3", "RST", "GPIO4", "GPIO5", "GPIO6", "GPIO7", "GPIO0", "GPIO1", "GPIO8", "GPIO10", "GPIO11", "GPIO2", "GPIO3", "5V", "GND", "NC"]
        j3 = ["GND", "GPIO16 TX", "GPIO17 RX", "GPIO15", "GPIO23", "GPIO22", "GPIO21", "GPIO20", "GPIO19", "GPIO18", "GPIO9", "GND",
              "GPIO13", "GPIO12", "GND", "NC"]
    elif "H2" in p.name:
        j1 = ["3V3", "RST", "GPIO0", "GPIO1", "GPIO2", "GPIO3", "GPIO13", "GPIO14", "GPIO4", "GPIO5", "NC", "5V", "GND", "NC", "NC"]
        j3 = ["GND", "GPIO24 TX", "GPIO23 RX", "GND", "GPIO22", "GPIO26", "GPIO25", "GPIO12", "GPIO11", "GPIO10", "GPIO9", "GPIO8", "GND",
              "NC", "NC"]
    else:
        j1 = ["GND", "3V3", "3V3", "GPIO2", "GPIO3", "GND", "RST", "GND", "GPIO0", "GPIO1", "GPIO10", "GND", "5V", "5V", "GND"]
        j3 = ["GND", "GPIO21 TX", "GPIO20 RX", "GND", "GPIO9", "GPIO8", "GND", "GPIO7", "GPIO6", "GPIO5", "GPIO4", "GND", "GPIO18",
              "GPIO19", "GND"]
    x1 = L - 5.0
    row(p, "J1", j1, x1, W / 2 + 11.43, -P)
    row(p, "J3", j3, x1, W / 2 - 11.43, -P)


@spec("NodeMCU ESP8266 v2", "NodeMCU ESP8266 v3 (LoLin)")
def _nodemcu(p):
    L, W = _wh(p)
    a = ["A0", "RSV", "RSV", "SD3 GPIO10", "SD2 GPIO9", "SD1", "CMD", "SD0", "CLK", "GND", "3V3", "EN", "RST", "GND", "VIN"]
    b = ["D0 GPIO16", "D1 GPIO5 SCL", "D2 GPIO4 SDA", "D3 GPIO0", "D4 GPIO2", "3V3", "GND", "D5 GPIO14 SCK", "D6 GPIO12 MISO",
         "D7 GPIO13 MOSI", "D8 GPIO15 CS", "RX GPIO3", "TX GPIO1", "GND", "3V3"]
    half = 11.43 if "v2" in p.name else 13.97
    x1 = L - 6.0
    row(p, "J1", a, x1, W / 2 + half, -P)
    row(p, "J2", b, x1, W / 2 - half, -P)


@spec("Wemos D1 mini")
def _d1(p):
    L, W = _wh(p)
    a = ["RST", "A0", "D0 GPIO16", "D5 GPIO14 SCK", "D6 GPIO12 MISO", "D7 GPIO13 MOSI", "D8 GPIO15 CS", "3V3"]
    b = ["TX GPIO1", "RX GPIO3", "D1 GPIO5 SCL", "D2 GPIO4 SDA", "D3 GPIO0", "D4 GPIO2 LED", "GND", "5V"]
    x1 = L - 7.0
    row(p, "J1", a, x1, W / 2 + 11.43, -P)
    row(p, "J2", b, x1, W / 2 - 11.43, -P)


@spec("ESP32-C3 SuperMini", source="typical clone")
def _supermini(p):
    L, W = _wh(p)
    row(p, "J1", ["5V", "GND", "3V3", "GPIO4", "GPIO3", "GPIO2", "GPIO1", "GPIO0"], 3.0, W / 2 - 7.62, kind="castellated")
    row(p, "J2", ["GPIO5", "GPIO6", "GPIO7", "GPIO8", "GPIO9", "GPIO10", "GPIO20 RX", "GPIO21 TX"], 3.0, W / 2 + 7.62, kind="castellated")


@spec("Seeed XIAO ESP32-C3", "Seeed XIAO ESP32-S3", "Seeed XIAO RP2040", "ESP-NOW / LoRa SX1262 module (Wio)")
def _xiao(p):
    L, W = _wh(p)
    a = ["D0 A0", "D1 A1", "D2 A2", "D3 A3", "D4 SDA", "D5 SCL", "D6 TX"]
    b = ["5V", "GND", "3V3", "D10 MOSI", "D9 MISO", "D8 SCK", "D7 RX"]
    x0 = L / 2 - 3 * P + 2.0
    row(p, "J1", a, x0, W / 2 - 7.62, kind="castellated")
    row(p, "J2", b, x0, W / 2 + 7.62, kind="castellated")


@spec("ESP32-CAM", source="typical clone")
def _cam(p):
    L, W = _wh(p)
    x1 = L - 3.0
    row(p, "J1", ["5V", "GND", "GPIO12", "GPIO13", "GPIO15", "GPIO14", "GPIO2", "GPIO4"], x1, W / 2 - 11.43, -P)
    row(p, "J2", ["3V3", "GPIO16", "GPIO0", "GND", "VCC", "U0R GPIO3", "U0T GPIO1", "GND"], x1, W / 2 + 11.43, -P)


@spec("ESP-01S (ESP8266)")
def _esp01(p):
    row(p, "J1", ["GND", "GPIO2", "GPIO0", "RXD"], 2.0 + 1.27, 3.0 + 1.27)
    row(p, "J1b", ["TXD", "EN", "RST", "3V3"], 2.0 + 1.27, 3.0 + 1.27 + P)


@spec("ESP32-WROOM-32 module")
def _wroom(p):
    # 38 castellated pads: 14 down the left, 10 along the bottom, 14 up the right (Espressif datasheet).
    left = ["GND", "3V3", "EN", "SENSOR_VP", "SENSOR_VN", "IO34", "IO35", "IO32", "IO33", "IO25", "IO26", "IO27", "IO14", "IO12"]
    bottom = ["GND", "IO13", "SD2", "SD3", "CMD", "CLK", "SD0", "SD1", "IO15", "IO2"]
    right = ["IO0", "IO4", "IO16", "IO17", "IO5", "IO18", "IO19", "NC", "IO21", "RXD0", "TXD0", "IO22", "IO23", "GND"]
    p.board = (18.0, 25.5, 0.8)
    row(p, "L", left, 0.0, 18.0, 0.0, -1.27, "castellated")
    p.header("B", bottom, (3.285, 0.0), (1.27, 0.0), "castellated", 0.8, numbers=list(range(15, 25)))
    p.header("R", right, (18.0, 18.0 - 13 * 1.27), (0.0, 1.27), "castellated", 0.8, numbers=list(range(25, 39)))


@spec("ESP32-S3-WROOM-1 module")
def _s3wroom(p):
    left = ["GND", "3V3", "EN", "IO4", "IO5", "IO6", "IO7", "IO15", "IO16", "IO17", "IO18", "IO8", "IO19", "IO20"]
    bottom = ["IO3", "IO46", "IO9", "IO10", "IO11", "IO12", "IO13", "IO14", "IO21", "IO47", "IO48", "IO45"]
    right = ["IO0", "IO35", "IO36", "IO37", "IO38", "IO39", "IO40", "IO41", "IO42", "RXD0", "TXD0", "IO2", "IO1", "GND"]
    p.board = (18.0, 25.5, 0.8)
    row(p, "L", left, 0.0, 18.0, 0.0, -1.27, "castellated")
    p.header("B", bottom, (2.015, 0.0), (1.27, 0.0), "castellated", 0.8, numbers=list(range(15, 27)))
    p.header("R", right, (18.0, 18.0 - 13 * 1.27), (0.0, 1.27), "castellated", 0.8, numbers=list(range(27, 41)))


# ---------------------------------------------------------------------------------------- Raspberry Pi and other SBCs
@spec("Raspberry Pi 5", "Raspberry Pi 4 Model B", "Raspberry Pi 3 Model B+")
def _pi(p):
    pi_header(p, 32.5 - 9.5 * P, 52.5 - P / 2, 52.5 + P / 2)


@spec("Raspberry Pi Zero 2 W", "Raspberry Pi Zero W")
def _zero(p):
    # the Zero ships with an empty 40-hole footprint (the "WH" has the header fitted)
    pi_header(p, 32.5 - 9.5 * P, 26.5 - P / 2, 26.5 + P / 2, kind="pad")


@spec("Raspberry Pi Sense HAT", "Raspberry Pi PoE+ HAT", "Raspberry Pi proto HAT")
def _hat(p):
    pi_header(p, 32.5 - 9.5 * P, 52.5 - P / 2, 52.5 + P / 2, kind="female_down")


@spec("HDMI 5 in touchscreen 800x480", source="typical clone")
def _hdmi5(p):
    # the resistive-touch HAT-style screen plugs onto pins 1-26 of the Pi header
    pi_header(p, 8.0, 4.0, 4.0 + P, names=PI40[:26], kind="female_down")


@spec("Raspberry Pi Pico", "Raspberry Pi Pico W", "Raspberry Pi Pico 2", "Raspberry Pi Pico 2 W")
def _pico(p):
    a = ["GP0", "GP1", "GND", "GP2", "GP3", "GP4", "GP5", "GND", "GP6", "GP7", "GP8", "GP9", "GND", "GP10", "GP11", "GP12", "GP13", "GND",
         "GP14", "GP15"]
    b = ["GP16", "GP17", "GND", "GP18", "GP19", "GP20", "GP21", "GND", "GP22", "RUN", "GP26 ADC0", "GP27 ADC1", "AGND", "GP28 ADC2",
         "ADC_VREF", "3V3_OUT", "3V3_EN", "GND", "VSYS", "VBUS"]
    x0 = (51.0 - 19 * P) / 2
    row(p, "J1", a, x0, 1.61, P, 0.0, "castellated")
    # pins 21-40 run back along the other edge, as on the board
    p.header("J2", b, (x0 + 19 * P, 19.39), (-P, 0.0), "castellated", _t(p), numbers=list(range(21, 41)))
    row(p, "SWD", ["SWCLK", "GND", "SWDIO"], 49.6, 10.5 + P, 0.0, -P, "pad")


@spec("Raspberry Pi Pico motor board (Maker Pi)", source="maker pinout, header position from the board size")
def _makerpi(p):
    row(p, "Grove", [f"GP{n}" for n in (0, 1, 2, 3, 4, 5, 16, 17, 6, 26, 7, 27, 28)], 8.0, 6.0, 5.0, 0.0, "jst_sh")
    row(p, "M1", ["M1A", "M1B"], 70.0, 58.0, 5.08, 0.0, "screw")
    row(p, "M2", ["M2A", "M2B"], 70.0, 40.0, 5.08, 0.0, "screw")
    row(p, "PWR", ["VIN +", "GND"], 70.0, 22.0, 5.08, 0.0, "screw")


@spec("NVIDIA Jetson Orin Nano Dev Kit", source="maker pinout, header position from the board size")
def _jetson(p):
    pi_header(p, 20.0, 75.0 - P, 75.0, names=JETSON40)


@spec("Orange Pi 5", "Rock 5B", source="typical clone")
def _rk(p):
    L, W = _wh(p)
    pi_header(p, 20.0, W - 3.5 - P, W - 3.5, names=GENERIC40)


@spec("Raspberry Pi Compute Module 4 IO Board (CM4)", source="maker pinout, header position from the board size")
def _cm4io(p):
    pi_header(p, 30.0, 90 - 3.5 - P, 90 - 3.5)


@spec("BeagleBone Black", source="maker pinout, header position from the board size")
def _bbb(p):
    p9 = ["GND", "GND", "VDD_3V3", "VDD_3V3", "VDD_5V", "VDD_5V", "SYS_5V", "SYS_5V", "PWR_BUT", "SYS_RESETn", "UART4_RXD", "GPIO1_28",
          "UART4_TXD", "EHRPWM1A", "GPIO1_16", "EHRPWM1B", "I2C1_SCL", "I2C1_SDA", "I2C2_SCL", "I2C2_SDA", "UART2_TXD", "UART2_RXD",
          "GPIO1_17", "UART1_TXD", "GPIO3_21", "UART1_RXD", "GPIO3_19", "SPI1_CS0", "SPI1_D0", "SPI1_D1", "SPI1_SCLK", "VDD_ADC", "AIN4",
          "GNDA_ADC", "AIN6", "AIN5", "AIN2", "AIN3", "AIN0", "AIN1", "GPIO0_20", "GPIO0_7", "GND", "GND", "GND", "GND"]
    p8 = ["GND", "GND"] + [f"P8_{i}" for i in range(3, 47)]
    p.header("P9", p9, (17.0, 2.0), (P, 0.0), "female_up", _t(p), row2=("zigzag", (17.0, 2.0 + P)))
    p.header("P8", p8, (17.0, 54.61 - 2.0 - P), (P, 0.0), "female_up", _t(p), row2=("zigzag", (17.0, 54.61 - 2.0)))


# ---------------------------------------------------------------------------------------- other MCU boards
@spec("STM32 Blue Pill (F103C8)")
def _bluepill(p):
    L, W = _wh(p)
    near_usb_a = ["3V3", "GND", "5V", "PB9", "PB8", "PB7", "PB6", "PB5", "PB4", "PB3", "PA15", "PA12", "PA11", "PA10", "PA9", "PA8", "PB15",
                  "PB14", "PB13", "PB12"]
    near_usb_b = ["GND", "GND", "3V3", "NRST", "PB11", "PB10", "PB1", "PB0", "PA7", "PA6", "PA5", "PA4", "PA3", "PA2", "PA1", "PA0",
                  "PC15", "PC14", "PC13", "VBAT"]
    x0 = (L - 19 * P) / 2
    row(p, "J1", near_usb_a, x0, W / 2 - 7.62)
    row(p, "J2", near_usb_b, x0, W / 2 + 7.62)
    row(p, "SWD", ["3V3", "SWDIO", "SWCLK", "GND"], L - 1.27, W / 2 + 1.5 * P, 0.0, -P, "male_up")


@spec("STM32 Black Pill (F411)", source="typical clone")
def _blackpill(p):
    L, W = _wh(p)
    a = ["5V", "GND", "3V3", "PB10", "PB2", "PB1", "PB0", "PA7", "PA6", "PA5", "PA4", "PA3", "PA2", "PA1", "PA0", "NRST", "PC15", "PC14",
         "PC13", "VBAT"]
    b = ["3V3", "GND", "5V", "PB9", "PB8", "PB7", "PB6", "PB5", "PB4", "PB3", "PA15", "PA12", "PA11", "PA10", "PA9", "PA8", "PB15", "PB14",
         "PB13", "PB12"]
    x0 = (L - 19 * P) / 2
    row(p, "J1", a, x0, W / 2 + 7.62)
    row(p, "J2", b, x0, W / 2 - 7.62)
    row(p, "SWD", ["3V3", "SWDIO", "SWCLK", "GND"], L - 1.27, W / 2 + 1.5 * P, 0.0, -P, "male_up")


@spec("Teensy 4.0", "Teensy 4.1")
def _teensy(p):
    L, W = _wh(p)
    if "4.1" in p.name:
        a = ["GND"] + [str(i) for i in range(0, 13)] + ["3V3"] + [str(i) for i in range(24, 33)]
        b = ["VIN", "GND", "3V3"] + [str(i) for i in range(23, 12, -1)] + ["GND"] + [str(i) for i in range(41, 32, -1)]
    else:
        a = ["GND"] + [str(i) for i in range(0, 13)]
        b = ["VIN", "GND", "3V3"] + [str(i) for i in range(23, 12, -1)]
    row(p, "J1", a, 1.27, W / 2 - 7.62)
    row(p, "J2", b, 1.27, W / 2 + 7.62)


@spec("Adafruit Feather (generic)", "Adafruit Feather RP2040", source="maker pinout, header position from the board size")
def _feather(p):
    L, W = _wh(p)
    if "RP2040" in p.name:
        a = ["RST", "3V", "3V", "GND", "A0", "A1", "A2", "A3", "D24", "D25", "SCK", "MO", "MI", "RX", "TX", "D4"]
        b = ["BAT", "EN", "USB", "D13", "D12", "D11", "D10", "D9", "D6", "D5", "SCL", "SDA"]
    else:
        a = ["RST", "3V", "AREF", "GND", "A0", "A1", "A2", "A3", "A4", "A5", "SCK", "MOSI", "MISO", "RX", "TX", "NC"]
        b = ["BAT", "EN", "USB", "13", "12", "11", "10", "9", "6", "5", "SCL", "SDA"]
    x0 = 6.35
    row(p, "JP1", a, x0, W / 2 - 10.16)
    row(p, "JP3", b, x0 + 4 * P, W / 2 + 10.16)


@spec("micro:bit V2", source="maker pinout, header position from the board size")
def _microbit(p):
    for g, x, w in (("P0", 6.5, 8.0), ("P1", 17.5, 8.0), ("P2", 28.5, 8.0), ("3V", 38.5, 6.0), ("GND", 47.0, 6.0)):
        p.header(g, [g], (x, 3.0), (0.0, 0.0), "pad", 1.6)


@spec("STM32 Nucleo-32 L432KC")
def _nucleo32(p):
    L, W = _wh(p)
    cn3 = ["D1 TX", "D0 RX", "NRST", "GND", "D2", "D3", "D4", "D5", "D6", "D7", "D8", "D9", "D10", "D11", "D12"]
    cn4 = ["VIN", "GND", "NRST", "+5V", "A7", "A6", "A5", "A4", "A3", "A2", "A1", "A0", "AREF", "+3V3", "D13"]
    x0 = L - 6.0
    row(p, "CN3", cn3, x0, W / 2 - 7.62, -P)
    row(p, "CN4", cn4, x0, W / 2 + 7.62, -P)


@spec("STM32 Nucleo-64", "STM32 Nucleo-144 F767ZI", source="maker pinout, header position from the board size")
def _nucleo(p):
    # the Arduino Uno V3 connectors (CN5, CN6, CN8, CN9) set on the board's middle
    L, W = _wh(p)
    dx, dy = (L - 2.7 * IN) / 2, (W - 2.1 * IN) / 2
    top, bot = dy + 2.0 * IN, dy + 0.1 * IN
    row(p, "CN5", ["SCL D15", "SDA D14", "AREF", "GND", "D13", "D12", "D11", "D10", "D9", "D8"], dx + 0.74 * IN, top, kind="female_up")
    row(p, "CN9", ["D7", "D6", "D5", "D4", "D3", "D2", "D1", "D0"], dx + 1.80 * IN, top, kind="female_up")
    row(p, "CN6", ["NC", "IOREF", "RESET", "+3V3", "+5V", "GND", "GND", "VIN"], dx + 1.10 * IN, bot, kind="female_up")
    row(p, "CN8", ["A0", "A1", "A2", "A3", "A4", "A5"], dx + 2.00 * IN, bot, kind="female_up")


@spec("Arduino Portenta H7", source="maker pinout, header position from the board size")
def _portenta(p):
    L, W = _wh(p)
    a = ["VIN", "GND", "3V3", "A0", "A1", "A2", "A3", "A4", "A5", "A6", "D0", "D1", "D2", "D3"]
    b = ["D4", "D5", "D6", "D7", "D8 SDA", "D9 SCL", "D10 SCK", "D11 MOSI", "D12 MISO", "D13 RX", "D14 TX", "GND", "5V", "RST"]
    row(p, "J1", a, 3.5, 1.27, kind="castellated")
    row(p, "J2", b, 3.5, W - 1.27, kind="castellated")


# ---------------------------------------------------------------------------------------- sensors (clone modules)
def _sensor(*names, pins, side="left", kind="male_down", source="typical clone"):
    def fn(p, pins=pins, side=side, kind=kind):
        edge(p, "J1", pins, side, kind)
    for n in names:
        SPECS[n] = (fn, source)


_sensor("HC-SR04 ultrasonic sensor", "HC-SR04P ultrasonic sensor (3.3 V)", pins=["VCC", "TRIG", "ECHO", "GND"], side="bottom")
_sensor("US-100 ultrasonic sensor", pins=["VCC", "TRIG TX", "ECHO RX", "GND", "GND"], side="bottom")
_sensor("HC-SR501 PIR motion sensor", pins=["VCC", "OUT", "GND"], side="bottom")
_sensor("MPU-6050 (GY-521) IMU", pins=["VCC", "GND", "SCL", "SDA", "XDA", "XCL", "AD0", "INT"], side="bottom")
_sensor("MPU-9250 IMU", pins=["VCC", "GND", "SCL", "SDA", "EDA", "ECL", "AD0", "INT", "NCS", "FSYNC"], side="bottom")
_sensor("BNO055 IMU (Adafruit)", pins=["VIN", "3VO", "GND", "SDA", "SCL", "RST", "INT", "ADR", "PS0", "PS1"], side="bottom",
        source="maker pinout, header position from the board size")
_sensor("ICM-20948 IMU", pins=["VIN", "3V3", "GND", "SCL", "SDA", "SDO", "CS", "INT", "FSYNC"], side="bottom")
_sensor("BME280 sensor", pins=["VIN", "GND", "SCL", "SDA"], side="bottom")
_sensor("BMP280 sensor", pins=["VCC", "GND", "SCL", "SDA", "CSB", "SDO"], side="bottom")
_sensor("SHT31 sensor", pins=["VIN", "GND", "SCL", "SDA", "ADR", "AL"], side="bottom")
_sensor("SHT40 humidity sensor", "SCD40 CO2 sensor", "MLX90614 IR thermometer", pins=["VIN", "GND", "SCL", "SDA"], side="bottom")
_sensor("VL53L0X ToF sensor", pins=["VIN", "GND", "SCL", "SDA", "GPIO1", "XSHUT"], side="bottom")
_sensor("VL53L1X ToF sensor", pins=["VIN", "GND", "SDA", "SCL", "XSHUT", "GPIO1"], side="bottom")
_sensor("VL6180X ToF sensor", pins=["VIN", "GND", "SCL", "SDA", "GPIO1", "XSHUT"], side="bottom")
_sensor("APDS-9960 gesture sensor", pins=["VL", "GND", "VCC", "SDA", "SCL", "INT"], side="bottom")
_sensor("TCS34725 colour sensor", pins=["LED", "INT", "SDA", "SCL", "3V3", "GND", "VIN"], side="bottom",
        source="maker pinout, header position from the board size")
_sensor("INA219 current sensor", pins=["VCC", "GND", "SCL", "SDA", "VIN-", "VIN+"], side="bottom")
_sensor("INA226 power monitor", pins=["VBS", "GND", "VCC", "SCL", "SDA", "ALE"], side="bottom")
_sensor("INA3221 3-ch power monitor", pins=["VS", "GND", "SCL", "SDA", "WAR", "CRI", "PV", "TC"], side="bottom")
_sensor("ACS712 current sensor", pins=["VCC", "OUT", "GND"], side="right")
_sensor("ACS758 200 A current sensor", pins=["VCC", "GND", "OUT"], side="bottom")
_sensor("HMC5883L compass", pins=["VCC", "GND", "SCL", "SDA", "DRDY"], side="bottom")
_sensor("MAX30102 pulse oximeter", pins=["VIN", "SDA", "SCL", "INT", "IRD", "RD", "GND"], side="bottom")
_sensor("AS5600 magnetic encoder", pins=["VCC", "OUT", "GND", "GPO", "SDA", "SCL", "DIR"], side="bottom")
_sensor("ADS1115 ADC", pins=["VDD", "GND", "SCL", "SDA", "ADDR", "ALRT", "A0", "A1", "A2", "A3"], side="bottom")
_sensor("DS3231 RTC", pins=["32K", "SQW", "SCL", "SDA", "VCC", "GND"], side="right")
_sensor("HX711 load cell amplifier", pins=["GND", "DT", "SCK", "VCC"], side="right")
_sensor("MAX6675 thermocouple", pins=["GND", "VCC", "SCK", "CS", "SO"], side="right")
_sensor("DS18B20 module", pins=["GND", "VCC", "DQ"], side="left")
_sensor("LDR light sensor module", "TCRT5000 line sensor", "Flame sensor module", "Gas sensor MQ-2 module", "Gas sensor MQ-135 module",
        "MQ-3 alcohol sensor module", "MQ-4 methane sensor module", "MQ-7 CO sensor module", "MQ-9 gas sensor module",
        pins=["VCC", "GND", "DO", "AO"], side="left")
_sensor("IR obstacle sensor module", "A3144 hall switch module", "Reed switch module", pins=["VCC", "GND", "OUT"], side="left")
_sensor("Sound sensor module (KY-038)", pins=["AO", "GND", "VCC", "DO"], side="left")
_sensor("INMP441 I2S microphone", pins=["L/R", "WS", "SCK"], side="left")
_sensor("Hall sensor module (KY-003)", pins=["SIG", "VCC", "GND"], side="left")
_sensor("Soil moisture sensor (capacitive)", pins=["GND", "VCC", "AOUT"], side="right", kind="jst_ph")
_sensor("Rain sensor board", pins=["+", "-"], side="right")
_sensor("PMS5003 particulate sensor", pins=["VCC", "GND", "SET", "RX", "TX", "RESET", "NC", "NC"], side="right", kind="smd_pad")
_sensor("DHT11 module", pins=["DATA", "VCC", "GND"], side="left")
_sensor("KY-040 rotary encoder", "Rotary encoder module EC11 with button", pins=["CLK", "DT", "SW", "+", "GND"], side="left")
_sensor("Joystick module (KY-023)", pins=["GND", "+5V", "VRX", "VRY", "SW"], side="left")
_sensor("BH1750 light sensor", pins=["VCC", "GND", "SCL", "SDA", "ADDR"], side="bottom")
_sensor("GY-87 10-DOF IMU", pins=["VCC_IN", "3V3", "GND", "SCL", "SDA", "FSYNC", "INTA", "DRDY"], side="bottom")
_sensor("LSM6DSOX + LIS3MDL 9-DOF", pins=["VIN", "3VO", "GND", "SCL", "SDA", "DO", "CS", "INT1", "INT2"], side="bottom")
_sensor("MAX4466 microphone amp", pins=["OUT", "GND", "VCC"], side="bottom")
_sensor("TTP223 capacitive touch", pins=["I/O", "VCC", "GND"], side="left")
_sensor("XGZP6847 pressure sensor", pins=["VCC", "GND", "OUT"], side="left")
_sensor("BMP388 barometer", pins=["VIN", "3VO", "GND", "SCK", "SDO", "SDI", "CS", "INT"], side="bottom")
_sensor("CCS811 air quality", pins=["VCC", "GND", "SCL", "SDA", "WAK", "INT", "RST", "ADD"], side="bottom")
_sensor("ZMPT101B voltage sensor", pins=["VCC", "OUT", "GND", "GND"], side="right")
_sensor("TF-Luna LiDAR", pins=["+5V", "RXD SDA", "TXD SCL", "GND", "CONFIG", "MUX"], side="bottom", kind="jst_sh",
        source="maker pinout, header position from the board size")
_sensor("TFmini-S LiDAR", pins=["+5V", "GND", "RXD", "TXD"], side="right", kind="jst_sh")
_sensor("Garmin LIDAR-Lite v3", pins=["5V", "PWR EN", "MODE", "SCL", "SDA", "GND"], side="bottom", kind="jst_ph",
        source="maker pinout, header position from the board size")
_sensor("Keypad 4×4 PCB tactile", pins=["R1", "R2", "R3", "R4", "C1", "C2", "C3", "C4"], side="bottom")


@spec("TCS3200 colour sensor", source="typical clone")
def _tcs3200(p):
    L, W = _wh(p)
    row(p, "J1", ["S0", "S1", "OE", "GND"], 1.27, W / 2 + 1.5 * P, 0.0, -P)
    row(p, "J2", ["VCC", "OUT", "S2", "S3"], L - 1.27, W / 2 + 1.5 * P, 0.0, -P)


# ---------------------------------------------------------------------------------------- motor drivers
STEPSTICK = {
    "A4988 stepper driver": (["EN", "MS1", "MS2", "MS3", "RST", "SLP", "STEP", "DIR"], ["GND", "VDD", "1B", "1A", "2A", "2B", "GND", "VMOT"]),
    "DRV8825 stepper driver": (["EN", "M0", "M1", "M2", "RST", "SLP", "STEP", "DIR"], ["GND", "FAULT", "A2", "A1", "B1", "B2", "GND", "VMOT"]),
    "TMC2208 stepper driver": (["EN", "MS1", "MS2", "PDN", "PDN_UART", "CLK", "STEP", "DIR"],
                               ["GND", "VIO", "OB2", "OB1", "OA1", "OA2", "GND", "VM"]),
    "TMC2209 stepper driver": (["EN", "MS1", "MS2", "PDN", "PDN_UART", "CLK", "STEP", "DIR"],
                               ["GND", "VIO", "M1B", "M1A", "M2A", "M2B", "GND", "VM"]),
    "TMC2226 stepper driver": (["EN", "MS1", "MS2", "PDN", "PDN_UART", "CLK", "STEP", "DIR"],
                               ["GND", "VIO", "M1B", "M1A", "M2A", "M2B", "GND", "VM"]),
}


def _stepstick(p):
    logic, power = STEPSTICK[p.name]
    # 2 × 8, rows 12.7 mm apart; logic row from EN at the top, power row from GND at the bottom
    p.header("J1", logic, (1.27 + 0.1, 15.2 / 2 + 6.35), (P, 0.0), "male_down", 1.6)
    p.header("J2", power, (1.27 + 0.1 + 7 * P, 15.2 / 2 - 6.35), (-P, 0.0), "male_down", 1.6)


for _n in STEPSTICK:
    SPECS[_n] = (_stepstick, "maker pinout (Pololu/BIGTREETECH StepStick)")




@spec("TB6612FNG driver", source="maker pinout (SparkFun ROB-14451), header position from the board size")
def _tb6612(p):
    L, W = _wh(p)
    row(p, "J1", ["PWMA", "AIN2", "AIN1", "STBY", "BIN1", "BIN2", "PWMB", "GND"], 1.27, W / 2 + 3.5 * P, 0.0, -P)
    row(p, "J2", ["VM", "VCC", "GND", "AO1", "AO2", "BO2", "BO1", "GND"], L - 1.27, W / 2 + 3.5 * P, 0.0, -P)


@spec("DRV8833 driver", source="typical clone")
def _drv8833(p):
    L, W = _wh(p)
    row(p, "J1", ["IN1", "IN2", "IN3", "IN4", "EEP", "ULT"], 1.27, W / 2 + 2.5 * P, 0.0, -P)
    row(p, "J2", ["OUT1", "OUT2", "OUT3", "OUT4", "VCC", "GND"], L - 1.27, W / 2 + 2.5 * P, 0.0, -P)


@spec("Pololu DRV8876 carrier", source="maker pinout, header position from the board size")
def _drv8876(p):
    L, W = _wh(p)
    row(p, "J1", ["VIN", "GND", "OUT1", "OUT2", "GND", "VREF"], 1.27, W / 2 + 2.5 * P, 0.0, -P)
    row(p, "J2", ["EN/IN1", "PH/IN2", "nSLEEP", "nFAULT", "CS", "PMODE"], L - 1.27, W / 2 + 2.5 * P, 0.0, -P)


_sensor("L9110S driver", pins=["B-IA", "B-IB", "GND", "VCC", "A-IA", "A-IB"], side="left")
_sensor("BTS7960 43 A driver", pins=["RPWM", "LPWM", "R_EN", "L_EN", "R_IS", "L_IS", "VCC", "GND"], side="left")
_sensor("DRV8871 driver", pins=["IN1", "IN2", "GND", "VM", "OUT1", "OUT2"], side="bottom")
_sensor("VNH5019 driver", pins=["VIN", "GND", "VDD", "INA", "INB", "PWM", "EN/DIAG", "CS"], side="bottom")
_sensor("SimpleFOC Mini", pins=["GND", "IN1", "IN2", "IN3", "EN", "nSLP", "nRT", "nFT", "3V3"], side="left")
_sensor("Cytron MDD10A dual 10 A driver", pins=["PWM1", "DIR1", "PWM2", "DIR2", "GND"], side="left",
        source="maker pinout, header position from the board size")


@spec("L298N motor driver", source="typical clone")
def _l298n(p):
    row(p, "OUT1", ["OUT1", "OUT2"], 2.5, 30.0, 0.0, -5.08, "screw")
    row(p, "OUT2", ["OUT3", "OUT4"], 40.5, 30.0, 0.0, -5.08, "screw")
    row(p, "PWR", ["+12V", "GND", "+5V"], 16.4, 2.5, 5.08, 0.0, "screw")
    row(p, "CTRL", ["ENA", "IN1", "IN2", "IN3", "IN4", "ENB"], 15.15, 9.0, P, 0.0, "male_up")


@spec("ULN2003 stepper board", source="typical clone")
def _uln(p):
    row(p, "IN", ["IN1", "IN2", "IN3", "IN4"], 1.27, 22.0, 0.0, -P)
    row(p, "PWR", ["-", "+"], 1.27, 8.0, 0.0, -P)
    row(p, "MOTOR", ["1 BLUE", "2 PINK", "3 YELLOW", "4 ORANGE", "5 RED +"], 30.0, 6.0, 0.0, P, "jst_xh")


@spec("PCA9685 16-ch servo driver", source="maker pinout (Adafruit), header position from the board size")
def _pca(p):
    ctl = ["GND", "OE", "SCL", "SDA", "VCC", "V+"]
    row(p, "J1", ctl, 1.27, 19.0, 0.0, -P)
    row(p, "J2", ctl, 62.5 - 1.27, 19.0, 0.0, -P)
    for i in range(16):
        x = 12.0 + (i // 4) * 11.5 + (i % 4) * P
        row(p, f"CH{i}", [f"PWM{i}", "V+", "GND"], x, 24.0, 0.0, -P, "male_up")
    row(p, "PWR", ["V+", "GND"], 30.0, 4.0, 5.08, 0.0, "screw")


@spec("ESC 30 A (brushless)", source="typical clone")
def _esc(p):
    row(p, "MOTOR", ["A", "B", "C"], 44.0, 6.0, 0.0, 6.0, "pad")
    row(p, "BATT", ["+", "-"], 1.0, 8.0, 0.0, 8.0, "pad")
    for i, n in enumerate(("SIGNAL white", "+5V BEC red", "GND black")):
        p.pinout.append({"group": "SERVO LEAD", "num": i + 1, "name": n, "at": [0.0, 20.0, 1.6], "kind": "wire"})


@spec("ODrive-style BLDC driver", source="typical clone")
def _odrive(p):
    row(p, "M0", ["M0 A", "M0 B", "M0 C"], 30.0, 2.5, 5.08, 0.0, "screw")
    row(p, "M1", ["M1 A", "M1 B", "M1 C"], 95.0, 2.5, 5.08, 0.0, "screw")
    row(p, "DC", ["DC+", "DC-"], 136.0, 20.0, 0.0, 10.0, "screw")
    row(p, "GPIO", [f"GPIO{i}" for i in range(1, 9)] + ["GND", "3V3", "5V"], 30.0, 47.0, P, 0.0, "male_up")


@spec("BTT SKR Mini E3 V3", "BTT Octopus V1.1", "RAMPS 1.4", source="typical clone")
def _printer_board(p):
    L, W = _wh(p)
    row(p, "PWR", ["VIN +", "GND"], 4.0, W - 6.0, 5.08, 0.0, "screw")
    for i, a in enumerate(("X", "Y", "Z", "E")):
        row(p, f"{a}-MOT", ["2B", "2A", "1A", "1B"], 20.0 + i * 14.0, 3.0, P, 0.0, "jst_xh")
        row(p, f"{a}-STOP", ["SIG", "GND"], 20.0 + i * 14.0, 10.0, P, 0.0, "jst_xh")


# ---------------------------------------------------------------------------------------- relays and power
def _relays(p):
    ch = int(p.name.split()[2])
    L, W = _wh(p)
    edge(p, "J1", ["GND"] + [f"IN{i}" for i in range(1, ch + 1)] + ["VCC"], "left")
    per_row = ch if ch <= 8 else 8
    for i in range(ch):
        x = 6.0 + (i % per_row) * (L - 12) / max(per_row, 1)
        y = W - 4.0 if i < 8 else W - 34.0
        p.header(f"K{i + 1}", [f"NO{i + 1}", f"COM{i + 1}", f"NC{i + 1}"], (x, y), (5.0, 0.0), "screw", 1.6)


for _ch in (1, 2, 4, 8, 16):
    SPECS[f"Relay module {_ch} channel"] = (_relays, "typical clone")


def _converter(p, names=("IN+", "IN-", "OUT+", "OUT-")):
    L, W = _wh(p)
    row(p, "IN", list(names[:2]), 1.5, W - 2.5, 0.0, -(W - 5.0), "pad")
    row(p, "OUT", list(names[2:]), L - 1.5, W - 2.5, 0.0, -(W - 5.0), "pad")


for _n in ("LM2596 buck converter", "XL4015 5 A buck converter", "MP1584 mini buck converter", "XL6009 boost converter", "MT3608 boost converter",
           "Mini 360 buck converter", "XL6019 buck-boost converter", "ZK-4KX buck-boost with display", "DC-DC 300 W 20 A buck converter",
           "LM317 adjustable regulator module"):
    SPECS[_n] = (_converter, "typical clone")


@spec("TP4056 Li-ion charger (USB-C)", source="typical clone")
def _tp4056(p):
    L, W = _wh(p)
    row(p, "IN", ["IN+", "IN-"], 2.0, W - 3.0, 0.0, -(W - 6.0), "pad")
    row(p, "BAT", ["B+", "B-"], L - 2.0, W / 2 + 2.5, 0.0, -5.0, "pad")
    row(p, "OUT", ["OUT+", "OUT-"], L - 2.0, W - 2.0, 0.0, -(W - 4.0), "pad")


@spec("TP5100 2S Li-ion charger", "IP5306 power bank board", source="typical clone")
def _charger(p):
    _converter(p, ("VIN+", "VIN-", "BAT+", "BAT-"))


@spec("AMS1117 3.3 V regulator board", source="typical clone")
def _ams(p):
    edge(p, "J1", ["VIN", "GND", "3V3"], "left")


@spec("USB-C PD trigger board", source="typical clone")
def _pd(p):
    L, W = _wh(p)
    row(p, "OUT", ["VOUT+", "VOUT-"], L - 1.5, W / 2 + 2.5, 0.0, -5.0, "pad")


@spec("3S BMS 20 A", "4S BMS 30 A", source="typical clone")
def _bms(p):
    L, W = _wh(p)
    cells = 3 if "3S" in p.name else 4
    row(p, "BAL", ["B-"] + [f"B{i}" for i in range(1, cells)] + ["B+"], 3.0, W - 2.0, (L - 6.0) / cells, 0.0, "pad")
    row(p, "LOAD", ["P-", "P+"], 3.0, 2.5, L - 6.0, 0.0, "pad")


@spec("Pololu S9V11F5 5 V step-up/down", source="maker pinout, header position from the board size")
def _s9v(p):
    edge(p, "J1", ["EN", "VIN", "GND", "VOUT", "PG"], "bottom")


@spec("12 V to 5 V 3 A step-down (potted)", source="typical clone")
def _potted(p):
    for i, n in enumerate(("IN+ red", "IN- black", "OUT+ yellow", "OUT- black")):
        p.pinout.append({"group": "WIRES", "num": i + 1, "name": n, "at": [0.0 if i < 2 else 46.0, 8.0 + (i % 2) * 10.0, 4.0], "kind": "wire"})


@spec("ATX breakout board", source="typical clone")
def _atx(p):
    row(p, "OUT", ["3V3", "GND", "5V", "GND", "12V", "GND", "5VSB", "-12V"], 6.0, 4.0, 5.08, 0.0, "screw")


# ---------------------------------------------------------------------------------------- radio, comms, storage
@spec("nRF24L01+ radio", "nRF24L01+ PA/LNA radio", source="maker pinout")
def _nrf(p):
    p.header("J1", ["GND", "VCC", "CE", "CSN", "SCK", "MOSI", "MISO", "IRQ"], (1.27 + 1.0, 15.0 / 2 - P / 2), (P, 0.0), "male_down", 1.6,
             row2=("zigzag", (1.27 + 1.0, 15.0 / 2 + P / 2)))


_sensor("HC-05 Bluetooth module", pins=["STATE", "RXD", "TXD", "GND", "VCC", "EN"], side="left")
_sensor("HC-12 433 MHz radio", pins=["VCC", "GND", "RXD", "TXD", "SET"], side="left")
_sensor("NEO-6M GPS module", pins=["VCC", "RX", "TX", "GND"], side="bottom")
_sensor("NEO-M8N GPS module", pins=["VCC", "GND", "TX", "RX", "SDA", "SCL"], side="bottom")
_sensor("RC522 RFID reader", pins=["SDA SS", "SCK", "MOSI", "MISO", "IRQ", "GND", "RST", "3V3"], side="right")
_sensor("PN532 NFC module", pins=["GND", "VCC", "SDA", "SCL"], side="left")
_sensor("MCP2515 CAN module", pins=["INT", "SCK", "SI", "SO", "CS", "GND", "VCC"], side="left")
_sensor("W5500 Ethernet module", pins=["3V3", "MISO", "MOSI", "SCS", "SCLK", "INT", "RST", "GND", "5V", "NC"], side="left")
_sensor("MicroSD card module", pins=["GND", "VCC", "MISO", "MOSI", "SCK", "CS"], side="left")
_sensor("CP2102 USB-UART", pins=["DTR", "RXD", "TXD", "5V", "GND", "3V3"], side="right")
_sensor("CH340G USB-UART", pins=["GND", "CTS", "VCC", "TXD", "RXD", "DTR"], side="right")
_sensor("PCF8574 I2C expander", pins=["GND", "VCC", "SDA", "SCL", "INT"], side="left")
_sensor("MCP4725 DAC", pins=["VDD", "GND", "SCL", "SDA", "A0", "VOUT"], side="bottom", source="maker pinout (Adafruit), header position from the board size")
_sensor("CAN transceiver SN65HVD230", pins=["3V3", "GND", "CTX", "CRX", "CANH", "CANL"], side="left")
_sensor("PAM8403 amplifier", pins=["L", "GND", "R", "+5V", "GND"], side="left")
_sensor("MAX98357A I2S amplifier", pins=["LRC", "BCLK", "DIN", "GAIN", "SD", "GND", "VIN"], side="bottom",
        source="maker pinout (Adafruit), header position from the board size")
_sensor("LCD 1602 (16x2) with I2C", "LCD 2004 (20x4) with I2C", pins=["GND", "VCC", "SDA", "SCL"], side="left")


@spec("MAX485 RS-485 module", source="typical clone")
def _max485(p):
    L, W = _wh(p)
    row(p, "J1", ["RO", "RE", "DE", "DI"], 1.27, W / 2 + 1.5 * P, 0.0, -P)
    row(p, "J2", ["VCC", "B", "A", "GND"], L - 1.27, W / 2 + 1.5 * P, 0.0, -P)


@spec("SX1278 LoRa module (Ra-02)", source="maker pinout (Ai-Thinker)")
def _ra02(p):
    row(p, "L", ["ANT", "GND", "3V3", "RESET", "DIO0", "DIO1", "DIO2", "DIO3"], 0.0, 16.0 - 1.15, 0.0, -2.0, "castellated")
    p.header("R", ["GND", "DIO4", "DIO5", "SCK", "MISO", "MOSI", "NSS", "GND"], (17.0, 16.0 - 1.15 - 7 * 2.0), (0.0, 2.0), "castellated",
             _t(p), numbers=list(range(9, 17)))


@spec("RFM95W LoRa module", source="maker pinout (HopeRF)")
def _rfm95(p):
    row(p, "L", ["GND", "MISO", "MOSI", "SCK", "NSS", "RESET", "DIO5", "GND"], 0.0, 16.0 - 1.0, 0.0, -2.0, "castellated")
    row(p, "R", ["ANT", "GND", "DIO3", "DIO4", "3V3", "DIO0", "DIO1", "DIO2"], 16.0, 16.0 - 1.0, 0.0, -2.0, "castellated")


@spec("SIM800L GSM module", source="typical clone")
def _sim800(p):
    L, W = _wh(p)
    row(p, "J1", ["NET", "VCC", "RST", "RXD", "TXD", "GND"], 1.27, W / 2 + 2.5 * P, 0.0, -P)
    row(p, "J2", ["RING", "DTR", "MIC+", "MIC-", "SPK+", "SPK-"], L - 1.27, W / 2 + 2.5 * P, 0.0, -P)


@spec("TXS0108E level shifter", source="typical clone")
def _txs(p):
    L, W = _wh(p)
    row(p, "A", ["VA", "A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "OE"], (L - 9 * P) / 2, 1.27)
    row(p, "B", ["VB", "B1", "B2", "B3", "B4", "B5", "B6", "B7", "B8", "GND"], (L - 9 * P) / 2, W - 1.27)


@spec("4-ch logic level converter", source="maker pinout (SparkFun BOB-12009)")
def _llc(p):
    L, W = _wh(p)
    row(p, "HV", ["HV1", "HV2", "HV", "GND", "HV3", "HV4"], L - 1.27, W / 2 + 2.5 * P, 0.0, -P)
    row(p, "LV", ["LV1", "LV2", "LV", "GND", "LV3", "LV4"], 1.27, W / 2 + 2.5 * P, 0.0, -P)


@spec("TCA9548A I2C multiplexer", source="maker pinout (Adafruit), header position from the board size")
def _tca(p):
    L, W = _wh(p)
    row(p, "J1", ["VIN", "GND", "SDA", "SCL", "RST", "A0", "A1", "A2"], (L - 7 * P) / 2, 1.27)
    row(p, "J2", ["SD0", "SC0", "SD1", "SC1", "SD2", "SC2", "SD3", "SC3", "SD4", "SC4", "SD5", "SC5", "SD6", "SC6", "SD7", "SC7"][:11],
        (L - 10 * P) / 2, W - 1.27)


@spec("MCP23017 I/O expander", source="typical clone")
def _mcp23017(p):
    L, W = _wh(p)
    row(p, "J1", ["VCC", "GND", "SCL", "SDA", "RST", "INTA", "INTB", "A0", "A1", "A2"], (L - 9 * P) / 2, W / 2, P, 0.0)
    row(p, "PA", [f"GPA{i}" for i in range(8)], (L - 7 * P) / 2, 1.27)
    row(p, "PB", [f"GPB{i}" for i in range(8)], (L - 7 * P) / 2, W - 1.27)


@spec("DFPlayer Mini MP3", source="maker pinout (DFRobot)")
def _dfplayer(p):
    a = ["VCC", "RX", "TX", "DAC_R", "DAC_L", "SPK1", "GND", "SPK2"]
    b = ["BUSY", "USB-", "USB+", "ADKEY2", "ADKEY1", "IO2", "GND", "IO1"]
    row(p, "J1", a, 1.27, 21.0 / 2 + 3.5 * P, 0.0, -P)
    # pins 9-16 run back up the right side: 16 BUSY at the top … 9 IO1 at the bottom
    p.header("J2", b, (21.0 - 1.27, 21.0 / 2 + 3.5 * P), (0.0, -P), "male_down", 1.6, numbers=list(range(16, 8, -1)))


# ---------------------------------------------------------------------------------------- displays
_sensor("OLED 0.96 in SSD1306 I2C", "OLED 0.91 in SSD1306 128x32", pins=["GND", "VCC", "SCL", "SDA"], side="top")
_sensor("OLED 1.3 in SH1106", pins=["VCC", "GND", "SCL", "SDA"], side="top")
_sensor("OLED 1.5 in SSD1327 grey", pins=["GND", "VCC", "DIN", "CLK", "CS", "DC", "RST"], side="top")
_sensor("TFT 1.8 in ST7735", pins=["LED", "SCK", "SDA", "A0", "RESET", "CS", "GND", "VCC"], side="left")
_sensor("TFT 2.4 in ILI9341 touch", "TFT 2.8 in ILI9341 touch", "TFT 3.5 in ILI9488",
        pins=["VCC", "GND", "CS", "RESET", "DC", "SDI MOSI", "SCK", "LED", "SDO MISO", "T_CLK", "T_CS", "T_DIN", "T_DO", "T_IRQ"], side="left")
_sensor("IPS 1.14 in ST7789", pins=["GND", "VCC", "SCL", "SDA", "RES", "DC", "CS", "BLK"], side="left")
_sensor("IPS 1.3 in ST7789 240x240", pins=["GND", "VCC", "SCL", "SDA", "RES", "DC", "BLK"], side="top")
_sensor("Round GC9A01 1.28 in", pins=["VCC", "GND", "DIN", "CLK", "CS", "DC", "RST", "BL"], side="bottom")
_sensor("E-paper 2.9 in module", "E-paper 4.2 in module", pins=["VCC", "GND", "DIN", "CLK", "CS", "DC", "RST", "BUSY"], side="left",
        source="maker pinout (Waveshare), header position from the board size")
_sensor("Nextion 3.5 in HMI", pins=["+5V", "TX", "RX", "GND"], side="left", kind="jst_xh", source="maker pinout (Nextion)")
_sensor("TM1637 4-digit display module", pins=["CLK", "DIO", "VCC", "GND"], side="right")
_sensor("Raspberry Pi Touch Display 7 in", pins=["5V", "SCL", "SDA", "INT", "GND"], side="bottom", source="maker pinout, header position from the board size")


@spec("MAX7219 8x8 LED matrix module", source="typical clone")
def _max7219(p):
    row(p, "IN", ["VCC", "GND", "DIN", "CS", "CLK"], 1.27, 16.0 + 2 * P, 0.0, -P)
    row(p, "OUT", ["VCC", "GND", "DOUT", "CS", "CLK"], 32.0 - 1.27, 16.0 + 2 * P, 0.0, -P)


# ---------------------------------------------------------------------------------------- the last boards
@spec("Wemos D1 mini ESP32", source="typical clone (outer rows, D1-mini compatible; the inner rows carry more GPIOs)")
def _d1esp32(p):
    L, W = _wh(p)
    a = ["RST", "GPIO36 SVP", "GPIO26", "GPIO18 SCK", "GPIO19 MISO", "GPIO23 MOSI", "GPIO5 SS", "3V3"]
    b = ["TX GPIO1", "RX GPIO3", "GPIO22 SCL", "GPIO21 SDA", "GPIO17", "GPIO16", "GND", "VCC 5V"]
    x1 = L - 7.0
    row(p, "J1", a, x1, W / 2 + 13.97, -P)
    row(p, "J2", b, x1, W / 2 - 13.97, -P)


@spec("Raspberry Pi Camera Module 3", "Raspberry Pi Camera v2")
def _picam(p):
    L, W = _wh(p)
    names = ["GND", "CAM_D0_N", "CAM_D0_P", "GND", "CAM_D1_N", "CAM_D1_P", "GND", "CAM_CK_N", "CAM_CK_P", "GND", "CAM_IO0", "CAM_IO1",
             "CAM_SCL", "CAM_SDA", "3V3"]
    # the 15-way 1 mm FPC connector on the back, along the bottom edge
    p.header("CSI", names, (L / 2 - 7.0, 1.5), (1.0, 0.0), "smd_pad", 0.0)


@spec("DHT22 (AM2302) sensor")
def _dht22(p):
    for i, n in enumerate(("VCC", "DATA", "NC", "GND")):
        p.pinout.append({"group": "LEADS", "num": i + 1, "name": n, "at": [round(-3.81 + i * P, 3), 0.0, -8.0], "kind": "lead"})


@spec("FSR 402 force sensor")
def _fsr(p):
    for i, n in enumerate(("Lead 1", "Lead 2")):
        p.pinout.append({"group": "TAIL", "num": i + 1, "name": n, "at": [-1.25 + i * 2.5, -45.0, 0.0], "kind": "lead"})


# ---------------------------------------------------------------------------------------- parts named by their leads or wires
# (no new geometry: the part's own pins or wires are already modelled; this names them)
NAMED = [
    # (name prefix, group, names, source)
    ("LED 3 mm", "LEADS", ["A (long lead, +)", "K (short lead, flat side)"], "standard"),
    ("LED 5 mm", "LEADS", ["A (long lead, +)", "K (short lead, flat side)"], "standard"),
    ("LED 10 mm", "LEADS", ["A (long lead, +)", "K (short lead, flat side)"], "standard"),
    ("LED RGB", "LEADS", ["R", "COMMON (longest)", "G", "B"], "typical clone"),
    ("Electrolytic capacitor", "LEADS", ["+ (long lead)", "- (stripe)"], "standard"),
    ("Potentiometer", "PINS", ["1 CCW end", "2 WIPER", "3 CW end"], "standard"),
    ("SOT-23 package", "PINS", ["1", "2", "3"], "standard"),
    ("SOT-223 package", "PINS", ["1", "2", "3", "4 TAB"], "standard"),
    ("TO-92", "PINS", ["1", "2", "3"], "standard"),
    ("TO-220", "PINS", ["1", "2", "3", "TAB"], "standard"),
    ("USB-C receptacle 16-pin", "PINS", ["A1 GND", "A4 VBUS", "B8 SBU2", "A5 CC1", "B7 D-", "A6 D+", "A7 D-", "B6 D+", "A8 SBU1", "B5 CC2",
                                          "B4 VBUS", "B1 GND", "SHIELD"], "maker pinout (USB Type-C spec)"),
    ("USB-C receptacle", "PINS", ["GND", "VBUS", "CC1", "D+", "D-", "SBU1", "CC2", "SBU2", "VBUS", "GND", "SHIELD"], "maker pinout (USB Type-C spec)"),
    ("Micro-USB B receptacle", "PINS", ["1 VBUS", "2 D-", "3 D+", "4 ID", "5 GND", "SHIELD"], "standard"),
    ("Mini-USB B receptacle", "PINS", ["1 VBUS", "2 D-", "3 D+", "4 ID", "5 GND", "SHIELD"], "standard"),
    ("USB-A receptacle", "PINS", ["1 VBUS", "2 D-", "3 D+", "4 GND", "SHIELD"], "standard"),
    ("USB-B receptacle", "PINS", ["1 VBUS", "2 D-", "3 D+", "4 GND", "SHIELD"], "standard"),
    ("RJ45 jack", "PINS", ["1 TX+ (white-orange, T568B)", "2 TX- (orange)", "3 RX+ (white-green)", "4 (blue)", "5 (white-blue)",
                           "6 RX- (green)", "7 (white-brown)", "8 (brown)"], "standard (T568B)"),
    ("D-sub DE-9", "PINS", ["1 DCD", "2 RXD", "3 TXD", "4 DTR", "5 GND", "6 DSR", "7 RTS", "8 CTS", "9 RI"], "standard (RS-232 DTE)"),
    ("D-sub DE-15 VGA", "PINS", ["1 RED", "2 GREEN", "3 BLUE", "4 ID2", "5 GND", "6 RED RTN", "7 GREEN RTN", "8 BLUE RTN", "9 +5V",
                                "10 GND", "11 ID0", "12 SDA", "13 HSYNC", "14 VSYNC", "15 SCL"], "standard (VESA)"),
    ("DC barrel jack", "PINS", ["CENTRE (usually +)", "SLEEVE (usually -)", "SWITCH"], "typical"),
    ("XT30", "CONTACTS", ["+ (rounded corner side)", "-"], "standard"),
    ("XT60", "CONTACTS", ["+ (rounded corner side)", "-"], "standard"),
    ("XT90", "CONTACTS", ["+", "-"], "standard"),
    ("SG90 micro servo", "LEAD", ["Brown GND", "Red V+ (4.8-6 V)", "Orange SIGNAL (PWM)"], "maker pinout"),
    ("MG90S micro servo", "LEAD", ["Brown GND", "Red V+ (4.8-6 V)", "Orange SIGNAL (PWM)"], "maker pinout"),
    ("MG996R standard servo", "LEAD", ["Brown GND", "Red V+ (4.8-7.2 V)", "Orange SIGNAL (PWM)"], "maker pinout"),
    ("NEMA ", "WIRES", ["A+ (black)", "A- (green)", "B+ (red)", "B- (blue)"], "typical (colours vary by maker: check with a meter, a coil reads a few ohms)"),
    ("28BYJ-48", "WIRES", ["1 Blue (coil 4)", "2 Pink (coil 2)", "3 Yellow (coil 3)", "4 Orange (coil 1)", "5 Red (common +5 V)"], "maker pinout"),
    ("Fan ", "WIRES", ["Black GND", "Red +V", "Yellow TACH (3/4-wire)", "Blue PWM (4-wire)"], "standard (PC fan)"),
    ("BLDC outrunner", "WIRES", ["Phase A", "Phase B", "Phase C"], "standard (swap any two to reverse)"),
    ("Brushless outrunner", "WIRES", ["Phase A", "Phase B", "Phase C"], "standard (swap any two to reverse)"),
    ("RC LiPo", "LEADS", ["Main + (red)", "Main - (black)", "Balance plug (JST XH: cell taps)"], "standard"),
    ("Relay SRD-05VDC", "PINS", ["COIL 1", "COIL 2", "COM", "NO", "NC"], "maker pinout (Songle)"),
    ("Relay Omron G5LE", "PINS", ["COIL 1", "COIL 2", "COM", "NO", "NC"], "maker pinout"),
    ("Automotive relay", "PINS", ["30 COM (battery)", "87 NO (load)", "85 COIL -", "86 COIL +"], "standard (DIN 72552)"),
    ("Incremental encoder", "WIRES", ["Red +V", "Black 0 V", "Green A", "White B", "Yellow Z", "Shield"], "typical (check the label)"),
    ("Electric linear actuator", "WIRES", ["Red (+ extends)", "Black (- extends)"], "typical"),
    ("Micro linear actuator", "WIRES", ["Motor +", "Motor -"], "typical"),
    ("Crystal", "PINS", ["1 XTAL", "2 XTAL (or GND on 4-pad SMD)"], "standard"),
    ("Tactile switch", "PINS", ["1 (joined to 2)", "2", "3 (joined to 4)", "4"], "standard"),
    ("Slide potentiometer", "PINS", ["1 END", "2 WIPER", "3 END"], "standard"),
    ("Trimmer", "PINS", ["1 END", "2 WIPER", "3 END"], "standard"),
    ("SOT-23-5 package", "PINS", ["1", "2", "3", "4", "5"], "standard"),
    ("SOT-23-6 package", "PINS", ["1", "2", "3", "4", "5", "6"], "standard"),
    ("SOT-89 package", "PINS", ["1", "2 (and TAB)", "3"], "standard"),
    ("SC-70 package", "PINS", ["1", "2", "3"], "standard"),
    ("TO-252", "PINS", ["1", "2 TAB", "3"], "standard"),
    ("TO-263", "PINS", ["1", "2 TAB", "3"], "standard"),
    ("SOD-", "PINS", ["1 K (band)", "2 A"], "standard"),
    ("SMA (DO-214AC)", "PINS", ["1 K (band)", "2 A"], "standard"),
    ("SMB (DO-214AA)", "PINS", ["1 K (band)", "2 A"], "standard"),
    ("SMC (DO-214AB)", "PINS", ["1 K (band)", "2 A"], "standard"),
    ("PowerPAK SO-8", "PINS", ["1 S", "2 S", "3 S", "4 G", "5 D", "6 D", "7 D", "8 D", "PAD D"], "standard (MOSFET pinout)"),
    ("LED SMD WS2812B", "PINS", ["1 VDD", "2 DOUT", "3 GND", "4 DIN"], "maker pinout (Worldsemi)"),
    ("LED SMD SK6812", "PINS", ["1 DOUT", "2 GND", "3 DIN", "4 VDD"], "maker pinout"),
    ("LED SMD 5050", "PINS", ["1 A R", "2 A G", "3 A B", "4 K B", "5 K G", "6 K R"], "typical"),
    ("LED SMD", "PINS", ["A", "K (marked end)"], "standard"),
    ("DS3218", "LEAD", ["Brown GND", "Red V+ (5-6.8 V)", "Orange SIGNAL (PWM)"], "maker pinout"),
    ("Futaba S3003", "LEAD", ["Black GND", "Red V+", "White SIGNAL (PWM)"], "maker pinout"),
    ("ES08MA", "LEAD", ["Brown GND", "Red V+", "Orange SIGNAL (PWM)"], "maker pinout"),
    ("Feetech STS3215", "BUS", ["GND", "VCC (6-12 V)", "DATA (half-duplex TTL)"], "maker pinout"),
    ("Dynamixel XL430", "BUS", ["1 GND", "2 VDD (6.5-12 V)", "3 DATA (TTL)"], "maker pinout (ROBOTIS, JST EHR-03)"),
    ("Rocker switch KCD1", "TERMINALS", ["1", "2"], "standard (SPST)"),
    ("Rocker switch KCD3 lit", "TERMINALS", ["LINE", "LOAD", "LAMP N"], "typical"),
    ("Rocker switch KCD3", "TERMINALS", ["1", "2", "3", "4"], "standard (DPST)"),
    ("Rocker switch round", "TERMINALS", ["1", "2"], "standard (SPST)"),
    ("Round rocker switch", "TERMINALS", ["1", "2"], "standard (SPST)"),
    ("Toggle switch MTS-101", "TERMINALS", ["1", "2 COM", "3"], "standard (SPDT on-on)"),
    ("Toggle switch MTS-102", "TERMINALS", ["1", "2 COM", "3"], "standard (SPDT)"),
    ("Toggle switch MTS-20", "TERMINALS", ["1A", "COM A", "3A", "1B", "COM B", "3B"], "standard (DPDT)"),
    ("Mini toggle switch", "TERMINALS", ["1", "COM", "3"], "standard (SPDT)"),
    ("Metal push button", "TERMINALS", ["COM", "NO"], "typical (momentary)"),
    ("Push button", "TERMINALS", ["COM", "NO", "NC", "LED +", "LED -"], "typical (lit, momentary)"),
    ("Emergency stop", "TERMINALS", ["11 NC", "12 NC"], "standard (IEC 60947-5-5)"),
    ("Arcade button", "TERMINALS", ["COM", "NO", "NC"], "typical (micro switch)"),
    ("Key switch", "TERMINALS", ["1", "2"], "typical"),
    ("Panel LED indicator", "TERMINALS", ["+", "-"], "typical"),
    ("Slide switch", "PINS", ["1", "2 COM", "3"], "standard (SPDT)"),
    ("Micro limit switch", "TERMINALS", ["C COM", "NO", "NC"], "standard"),
    ("Snap-action switch", "TERMINALS", ["C COM", "NO", "NC"], "standard"),
    ("Mechanical keyswitch", "PINS", ["1", "2"], "standard"),
    ("Low-profile keyswitch", "PINS", ["1", "2"], "standard"),
    ("Reed switch", "LEADS", ["1", "2"], "standard"),
    ("Tilt switch", "LEADS", ["1", "2"], "standard"),
    ("Optical endstop", "PINS", ["VCC", "GND", "SIGNAL"], "typical"),
    ("RJ11 jack", "PINS", ["1", "2", "3", "4", "5", "6"], "standard (6P; 4C use 2-5)"),
    ("Audio jack 3.5 mm", "PINS", ["TIP L", "RING R", "SLEEVE GND", "TIP switch", "RING switch"], "typical"),
    ("3.5 mm audio jack", "PINS", ["TIP L", "RING R", "SLEEVE GND", "TIP switch", "RING switch"], "typical"),
    ("microSD", "PINS", ["1 DAT2", "2 CD/DAT3 (CS)", "3 CMD (MOSI)", "4 VDD", "5 CLK (SCK)", "6 VSS", "7 DAT0 (MISO)", "8 DAT1", "CD"],
     "standard (SD spec)"),
    ("SD card socket", "PINS", ["1 CD/DAT3 (CS)", "2 CMD (MOSI)", "3 VSS", "4 VDD", "5 CLK", "6 VSS", "7 DAT0 (MISO)", "8 DAT1", "9 DAT2",
                                "CD", "WP"], "standard (SD spec)"),
    ("HDMI receptacle", "PINS", ["1 D2+", "2 D2 SH", "3 D2-", "4 D1+", "5 D1 SH", "6 D1-", "7 D0+", "8 D0 SH", "9 D0-", "10 CK+",
                                 "11 CK SH", "12 CK-", "13 CEC", "14 UTIL", "15 SCL", "16 SDA", "17 GND", "18 +5V", "19 HPD"],
     "standard (type A)"),
    ("Micro-HDMI", "PINS", ["1 HPD", "2 UTIL", "3 D2+", "4 D2 SH", "5 D2-", "6 D1+", "7 D1 SH", "8 D1-", "9 D0+", "10 D0 SH", "11 D0-",
                            "12 CK+", "13 CK SH", "14 CK-", "15 CEC", "16 GND", "17 SCL", "18 SDA", "19 +5V"], "standard (type D)"),
    ("SMA edge", "PINS", ["CENTRE signal", "BODY ground"], "standard"),
    ("u.FL", "PINS", ["CENTRE signal", "GND"], "standard"),
    ("U.FL", "PINS", ["CENTRE signal", "GND"], "standard"),
    ("Deans T-plug", "CONTACTS", ["+ (vertical blade)", "- (horizontal blade)"], "standard"),
    ("EC5", "CONTACTS", ["+", "-"], "standard"),
    ("Anderson Powerpole", "CONTACTS", ["+ (red)", "- (black)"], "standard"),
    ("JST RCY", "CONTACTS", ["+ (red)", "- (black)"], "standard"),
    ("MR30", "CONTACTS", ["Phase A", "Phase B", "Phase C"], "standard"),
    ("CAN/RS485 DB9", "PINS", ["1", "2 CAN_L", "3 CAN_GND", "4", "5 (shield)", "6 GND", "7 CAN_H", "8", "9 V+"], "standard (CiA 303-1)"),
    ("D-sub DB-15", "PINS", [str(i) for i in range(1, 16)], "standard"),
    ("D-sub DB-25", "PINS", [str(i) for i in range(1, 26)], "standard"),
    ("Banana socket", "PINS", ["CONTACT"], "standard"),
    ("Aviation connector GX16-4", "PINS", ["1", "2", "3", "4"], "standard (numbers moulded on the insert)"),
    ("Aviation connector GX12-4", "PINS", ["1", "2", "3", "4"], "standard (numbers moulded on the insert)"),
    ("GX12 aviation", "PINS", ["1", "2", "3", "4"], "standard (numbers moulded on the insert)"),
    ("GX16 aviation", "PINS", ["1", "2", "3", "4", "5"], "standard (numbers moulded on the insert)"),
    ("GX20 aviation", "PINS", [str(i) for i in range(1, 8)], "standard (numbers moulded on the insert)"),
    ("M8 sensor connector 4-pin", "PINS", ["1 Brown +V", "2 White", "3 Blue 0 V", "4 Black signal"], "standard (IEC 61076-2-104)"),
    ("M12 sensor connector 4-pin", "PINS", ["1 Brown +V", "2 White", "3 Blue 0 V", "4 Black signal"], "standard (IEC 61076-2-101)"),
    ("Panel-mount DC jack", "PINS", ["CENTRE (usually +)", "SLEEVE (usually -)", "SWITCH"], "typical"),
    ("Panel-mount BNC", "PINS", ["CENTRE signal", "SHELL ground"], "standard"),
    ("Panel-mount USB-C", "PINS", ["Pass-through cable"], "typical"),
    ("IEC C14", "PINS", ["L (right, seen from the front)", "N (left)", "PE (centre, top)"], "standard (IEC 60320)"),
    ("Wago 221-413", "POLES", ["1", "2", "3"], "standard"),
    ("Wago 221-415", "POLES", ["1", "2", "3", "4", "5"], "standard"),
    ("Wago 2273", "POLES", ["joined poles"], "standard (all poles common)"),
    ("FFC/FPC connector 15-pin", "PINS", [str(i) for i in range(1, 16)], "standard"),
    ("FFC/FPC connector 22-pin", "PINS", [str(i) for i in range(1, 23)], "standard"),
    ("Battery holder CR2032", "PINS", ["+ (clip)", "- (pad under the cell)"], "standard"),
    ("Solid-state relay", "TERMINALS", ["1 LOAD", "2 LOAD", "3 INPUT +", "4 INPUT -"], "maker pinout (Fotek)"),
    ("Relay HF46F", "PINS", ["COIL +", "COIL -", "COM", "NO"], "maker pinout (Hongfa)"),
    ("Reed relay SIP", "PINS", ["1 SW", "2 COIL", "6 COIL", "7 SW"], "typical (SIP-1A: check the datasheet)"),
    ("DIN-rail relay module", "TERMINALS", ["A1 COIL +", "A2 COIL -", "11 COM", "12 NC", "14 NO"], "standard (EN 50005)"),
    ("Contactor", "TERMINALS", ["A1 COIL", "A2 COIL", "1/L1", "2/T1", "3/L2", "4/T2", "5/L3", "6/T3", "13 NO", "14 NO"], "standard (EN 50005)"),
    ("Hollow shaft encoder", "WIRES", ["Red +V", "Black 0 V", "Green A", "White B", "Yellow Z", "Shield"], "typical (check the label)"),
    ("Magnetic encoder AS5048A", "PINS", ["CSn", "CLK", "MISO", "MOSI", "3V3", "5V", "GND", "PWM"], "maker pinout (ams adapter board)"),
    ("Capsule slip ring", "WIRES", ["wires in matching colours: rotor ↔ stator"], "standard"),
    ("OV2640 camera module", "PINS", ["3V3", "GND", "SIOC SCL", "SIOD SDA", "VSYNC", "HREF", "PCLK", "XCLK", "D9", "D8", "D7", "D6", "D5",
                                      "D4", "D3", "D2", "RESET", "PWDN"], "typical clone (18-pin)"),
    ("OV7670 camera module", "PINS", ["3V3", "GND", "SIOC SCL", "SIOD SDA", "VSYNC", "HREF", "PCLK", "XCLK", "D7", "D6", "D5", "D4", "D3",
                                      "D2", "D1", "D0", "RESET", "PWDN"], "typical clone (18-pin)"),
    ("Raspberry Pi HQ Camera", "CSI", ["GND", "CAM_D0_N", "CAM_D0_P", "GND", "CAM_D1_N", "CAM_D1_P", "GND", "CAM_CK_N", "CAM_CK_P", "GND",
                                       "CAM_IO0", "CAM_IO1", "CAM_SCL", "CAM_SDA", "3V3"], "maker pinout (15-way CSI)"),
    ("Raspberry Pi Global Shutter", "CSI", ["GND", "CAM_D0_N", "CAM_D0_P", "GND", "CAM_D1_N", "CAM_D1_P", "GND", "CAM_CK_N", "CAM_CK_P",
                                            "GND", "CAM_IO0", "CAM_IO1", "CAM_SCL", "CAM_SDA", "3V3"], "maker pinout (15-way CSI)"),
    ("HuskyLens", "PORT", ["T / SDA (green)", "R / SCL (blue)", "- GND (black)", "+ 3.3-5 V (red)"], "maker pinout (DFRobot)"),
    ("Pixy2", "ICSP", ["1 MISO", "2 5V", "3 SCK", "4 MOSI", "5 RX/SCL", "6 GND", "7 SS/TX", "8 GND", "9 SDA", "10 GND"],
     "maker pinout (ICSP-style 2 × 5)"),
    ("Intel RealSense", "PORT", ["USB-C 3.1"], "maker pinout"),
    ("USB webcam", "PORT", ["USB 2.0"], "typical"),
    ("ESP32-S3 EYE", "PORT", ["USB-C"], "maker pinout"),
    ("Piezo disc", "LEADS", ["Brass (−)", "Ceramic (+)"], "standard"),
    ("Speaker", "LEADS", ["+ (red mark)", "-"], "standard"),
    ("DIP switch", "PINS", ["two pins per position: 1-n on one side, n+1-2n opposite"], "standard"),
    ("Molex KK 254", "PINS", ["numbered from the locking-ramp end"], "standard"),
    ("LQFP", "PINS", ["numbered anticlockwise from the dot, seen from the top"], "standard"),
    ("BGA", "BALLS", ["A1 at the marked corner; rows A, B, C…; columns 1, 2, 3…"], "standard"),
    ("Chip resistor", "PADS", ["1", "2"], "standard"),
    ("Chip capacitor", "PADS", ["1", "2"], "standard"),
    ("Power inductor", "PADS", ["1", "2"], "standard"),
    ("Resistor", "LEADS", ["1", "2"], "standard"),
    ("Ceramic disc", "LEADS", ["1", "2"], "standard"),
    ("Coreless", "TERMINALS", ["+ (red)", "- (black)"], "typical"),
    ("Load cell bar", "WIRES", ["Red E+ (excitation +)", "Black E- (excitation -)", "Green A+ (signal +)", "White A- (signal -)"], "typical (to HX711 E+ E- A+ A-)"),
    ("Meanwell-style", "TERMINALS", ["L", "N", "PE (earth)", "-V", "-V", "+V", "+V", "ADJ (trimmer)"], "maker pinout (LRS series)"),
    ("7-segment display 0.56 in (1 digit)", "PINS", ["1 E", "2 D", "3 COM", "4 C", "5 DP", "6 B", "7 A", "8 COM", "9 F", "10 G"], "standard (5161 type)"),
    ("7-segment display 0.56 in (4 digit)", "PINS", ["1 E", "2 D", "3 DP", "4 C", "5 G", "6 DIG4", "7 B", "8 DIG3", "9 DIG2", "10 F", "11 A",
                                                       "12 DIG1"], "standard (5641 type)"),
    ("WS2812B ring", "PADS", ["DIN", "5V", "GND", "DOUT"], "typical (Adafruit NeoPixel ring)"),
    ("WS2812B strip", "PADS", ["+5V", "DIN (arrow end)", "GND"], "standard"),
    ("DC motor", "TERMINALS", ["+ (red dot)", "-"], "typical"),
    ("130 DC", "TERMINALS", ["+ (red dot)", "-"], "typical"),
    ("280 DC", "TERMINALS", ["+ (red dot)", "-"], "typical"),
    ("370 DC", "TERMINALS", ["+ (red dot)", "-"], "typical"),
    ("385 DC", "TERMINALS", ["+ (red dot)", "-"], "typical"),
    ("540 DC", "TERMINALS", ["+ (red dot)", "-"], "typical"),
    ("550 DC", "TERMINALS", ["+ (red dot)", "-"], "typical"),
    ("775 DC", "TERMINALS", ["+ (red dot)", "-"], "typical"),
    ("Peltier", "WIRES", ["Red + (cold side up with this polarity)", "Black -"], "standard"),
    ("18650 Li-ion", "TERMINALS", ["+ (button)", "- (flat)"], "standard"),
    ("21700 Li-ion", "TERMINALS", ["+ (button)", "- (flat)"], "standard"),
    ("26650 Li-ion", "TERMINALS", ["+ (button)", "- (flat)"], "standard"),
    ("14500 Li-ion", "TERMINALS", ["+ (button)", "- (flat)"], "standard"),
    ("AA battery", "TERMINALS", ["+ (button)", "- (flat)"], "standard"),
    ("CR123A", "TERMINALS", ["+ (button)", "- (flat)"], "standard"),
    ("CR", "TERMINALS", ["+ (flat face, marked)", "- (rim side)"], "standard"),
    ("LR44", "TERMINALS", ["+ (flat face, marked)", "-"], "standard"),
    ("Peristaltic pump", "WIRES", ["+ (red)", "- (black); reverse the polarity to pump backwards"], "typical"),
    ("Mini diaphragm pump", "TERMINALS", ["+ (red dot)", "-"], "typical"),
    ("Submersible mini pump", "WIRES", ["+ (red)", "- (black)"], "typical"),
    ("Brushless water pump", "WIRES", ["+ (red)", "- (black)"], "typical"),
    ("Solenoid water valve", "COIL", ["COIL (either way round)", "COIL; fit a flyback diode across it"], "typical"),
    ("LiPo pouch", "TABS", ["+ (red, or aluminium tab)", "- (black, or nickel tab)", "protection board"], "standard"),
    ("18650 holder", "LEADS", ["+ (red)", "- (black)"], "typical"),
    ("AA holder", "LEADS", ["+ (red)", "- (black)"], "typical"),
    ("Diode", "LEADS", ["K (band)", "A"], "standard"),
    ("Cement resistor", "LEADS", ["1", "2"], "standard"),
    ("Toroid inductor", "LEADS", ["1", "2"], "standard"),
    ("Watch crystal", "LEADS", ["1", "2"], "standard"),
    ("LED 8 mm", "LEADS", ["A (long lead, +)", "K (short lead, flat side)"], "standard"),
    ("TO-126", "PINS", ["1", "2", "3"], "standard"),
    ("TO-247", "PINS", ["1", "2 (and TAB)", "3"], "standard"),
    ("TO-3P", "PINS", ["1", "2 (and TAB)", "3"], "standard"),
    ("RPLIDAR A1", "PORT", ["GND", "TX", "RX", "V5.0", "GND", "MOTOCTL", "VMOTO"], "maker pinout (SLAMTEC, XH2.54-5P + 2P)"),
    ("LD19", "PORT", ["TX", "PWM", "GND", "P5V"], "maker pinout (LDROBOT, ZH1.5-4P)"),
    ("Membrane keypad 4×4", "PINS", ["R1", "R2", "R3", "R4", "C1", "C2", "C3", "C4"], "typical"),
    ("Membrane keypad 3×4", "PINS", ["R1", "R2", "R3", "R4", "C1", "C2", "C3"], "typical"),
    ("Membrane keypad 1×4", "PINS", ["COM", "K1", "K2", "K3", "K4"], "typical"),
    ("Fuse holder", "TERMINALS", ["1", "2"], "standard"),
    ("Resettable PTC", "LEADS", ["1", "2"], "standard"),
    ("Circuit breaker", "TERMINALS", ["LINE", "LOAD"], "standard"),
    ("Buzzer", "LEADS", ["+ (long lead)", "-"], "standard"),
]

_IDC = "IDC box header"


def _named(p) -> bool:
    for prefix, group, names, source in NAMED:
        if p.name.startswith(prefix):
            for i, n in enumerate(names):
                p.pinout.append({"group": group, "num": i + 1, "name": n, "at": None, "kind": "lead"})
            p.pin_source = source
            return True
    import re
    m = re.match(r"(?:Pin header|JST \w+|Screw terminal|IDC box header|Molex \w+|DIP|QFN|SOIC|TSSOP|QFP)\D*(\d+)\s*[×x-]?\s*(\d+)?", p.name)
    if m and p.category in ("Connectors", "ICs and packages"):
        a, b = int(m.group(1)), int(m.group(2) or 1)
        n = a * b if "×" in p.name or "x" in p.name.split()[-2:-1] else a
        if p.name.startswith("DIP") or p.name.startswith("QFN"):
            n = a
        if 0 < n <= 200:
            for i in range(n):
                p.pinout.append({"group": "PINS", "num": i + 1, "name": str(i + 1), "at": None, "kind": "lead"})
            p.pin_source = "standard (pin 1 at the marked corner; numbers run anticlockwise seen from the top on ICs)" \
                if p.category == "ICs and packages" else "standard (pin 1 at the marked end)"
            return True
    return False


def apply(p) -> bool:
    """Give `p` its named pinout, if there is one. Returns whether it has one."""
    if p.pinout:                     # drawn from a PCB package, with its pins (packages.py)
        return True
    entry = SPECS.get(p.name)
    if not entry:
        return _named(p)
    fn, source = entry
    p.drop_placeholders()
    fn(p)
    p.pin_source = source
    return True


# the Arduino UNO Q keeps the UNO R3 shield headers
SPECS["Arduino UNO Q"] = (SPECS["Arduino Uno R3"][0], "maker pinout (UNO shield headers)")


# ---------------------------------------------------------------------------------------- more SBCs' headers
def _gen(n, power=None, prefix="GPIO (pin"):
    """n pin names: the power/ground pins given by number, the rest "GPIO (pin k)"."""
    power = power or {}
    return [power.get(i, f"{prefix} {i})") for i in range(1, n + 1)]


for _n in ("BeagleV-Fire", "BeagleV-Ahead", "BeagleBone Green Gateway", "BeagleBone AI-64"):
    SPECS[_n] = (SPECS["BeagleBone Black"][0], "BeagleBone cape headers P8/P9 (names from the BeagleBone Black; check the board's table)")


@spec("Raspberry Pi Compute Module 5", "Raspberry Pi Compute Module 4", source="maker drawing: two 100-pin Hirose DF40 connectors underneath")
def _cm(p):
    # the board-to-board connectors on the underside, 0.4 mm pitch, two rows of 50 each
    for g, y in (("J1", 6.0), ("J2", 34.0)):
        names = [("GND" if i % 10 in (0, 9) else f"{g}-{i}") for i in range(1, 101)]
        p.header(g, names, (17.0, y - 0.6), (0.4, 0.0), "smd_pad", 0.0, row2=("zigzag", (17.0, y + 0.6)))


@spec("Radxa ROCK Pi S", source="typical (two 26-pin headers)")
def _rockpis(p):
    pi_header(p, 3.0, 35.0 - P, 35.0, names=_gen(26, {1: "3V3", 2: "5V", 4: "5V", 6: "GND", 9: "GND", 14: "GND", 17: "3V3", 20: "GND", 25: "GND"}), g="H1")


@spec("ODROID-H4", "ASUS Tinker Board 3N", "Khadas Edge2", "LattePanda Sigma", source="typical (expansion header; check the maker's table)")
def _exp24(p):
    L, W = _wh(p)
    pi_header(p, 8.0, W - 4.0 - P, W - 4.0, names=_gen(24, {1: "5V", 2: "GND", 23: "3V3", 24: "GND"}), g="EXP")


@spec("BeaglePlay", source="maker pinout (mikroBUS)")
def _beagleplay(p):
    row(p, "MB-L", ["AN", "RST", "CS", "SCK", "MISO", "MOSI", "3V3", "GND"], 20.0, 70.0, P, 0.0, "female_up")
    row(p, "MB-R", ["PWM", "INT", "RX", "TX", "SCL", "SDA", "5V", "GND"], 20.0, 70.0 - 22.86, P, 0.0, "female_up")


@spec("PocketBeagle 2", source="maker pinout layout (P1/P2 2 × 18); names by number")
def _pocket(p):
    pi_header(p, 6.0, 2.0, 2.0 + P, names=_gen(36, {1: "VIN", 2: "GND", 14: "3V3", 15: "GND", 22: "GND", 24: "VOUT"}, "P1 (pin"), g="P1")
    pi_header(p, 6.0, 33.0 - P, 33.0, names=_gen(36, {15: "GND", 21: "GND", 23: "3V3"}, "P2 (pin"), g="P2")


@spec("NVIDIA Jetson AGX Orin Developer Kit", source="maker pinout, header position from the enclosure")
def _agx(p):
    pi_header(p, 30.0, 110.0 - 6.0 - P, 110.0 - 6.0, names=JETSON40)


@spec("Milk-V Duo", "Luckfox Pico Max", source="Pico-footprint pinout; names by number, check the maker's table")
def _picolike(p):
    a = _gen(20, {3: "GND", 8: "GND", 13: "GND", 18: "GND"}, "GP (pin")
    b = _gen(20, {3: "GND", 8: "GND", 13: "GND", 18: "GND", 16: "3V3_OUT", 19: "VSYS", 20: "VBUS"}, "GP (pin")
    x0 = (51.0 - 19 * P) / 2
    row(p, "J1", a, x0, 1.61, P, 0.0, "castellated")
    p.header("J2", b, (x0 + 19 * P, 19.39), (-P, 0.0), "castellated", _t(p), numbers=list(range(21, 41)))


@spec("Milk-V Duo S", "FriendlyElec NanoPi NEO3", source="typical (26-pin header; check the maker's table)")
def _h26(p):
    L, W = _wh(p)
    pi_header(p, 4.0, W - 3.5 - P, W - 3.5, names=_gen(26, {1: "3V3", 2: "5V", 4: "5V", 6: "GND", 9: "GND", 14: "GND", 17: "3V3", 20: "GND", 25: "GND"}))


@spec("LattePanda 3 Delta", source="typical (Arduino Leonardo co-processor header, 2 × 25)")
def _lpdelta(p):
    pi_header(p, 12.0, 78.0 - 4.0 - P, 78.0 - 4.0, names=[("GND" if i in (1, 2, 49, 50) else f"D{i - 3}" if i < 30 else f"A{i - 30}" if i < 42 else f"GPIO (pin {i})") for i in range(1, 51)])


@spec("LattePanda IOTA", source="typical (RP2040 GPIO header)")
def _lpiota(p):
    pi_header(p, 10.0, 70.0 - 4.0 - P, 70.0 - 4.0, names=[{1: "3V3", 2: "5V", 3: "GND", 4: "GND"}.get(i, f"GP{i - 5}") for i in range(1, 31)])


@spec("FriendlyElec NanoPi R6S", source="maker pinout (debug UART)")
def _r6s(p):
    row(p, "DBG", ["GND", "TX", "RX"], 70.0, 4.0, P, 0.0, "male_up")
