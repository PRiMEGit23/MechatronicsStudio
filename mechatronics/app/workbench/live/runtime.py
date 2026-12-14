"""The simulated board the programs run against: pins, time, serial, and the libraries they call."""
from __future__ import annotations

import builtins
import json
import math
import random as _random
import sys
import threading
import time
import types

T0 = time.monotonic()
_out_lock = threading.Lock()
OUT = sys.stdout


def now_ms() -> float:
    return (time.monotonic() - T0) * 1000.0


_last: dict = {}
_pending: dict = {}


def _write(kw):
    try:
        with _out_lock:
            OUT.write(json.dumps(kw) + "\n")
            OUT.flush()
    except (OSError, ValueError):
        import os
        os._exit(0)                      # the panel went away


def emit(ev: str, **kw):
    t = now_ms()
    kw = {"t": round(t, 1), "ev": ev, **kw}
    if ev in ("pin", "pwm", "rgb", "strip"):
        # a pin toggled faster than the eye can see is sent at most every 5 ms, its latest value kept
        key = (ev, kw.get("pin"))
        if t - _last.get(key, -1e9) < 5.0:
            _pending[key] = kw
            return
        _last[key] = t
        _pending.pop(key, None)
    _write(kw)


def _flusher():
    while True:
        time.sleep(0.02)
        for key, kw in list(_pending.items()):
            if _pending.pop(key, None) is not None:
                _last[key] = now_ms()
                _write(kw)


threading.Thread(target=_flusher, daemon=True).start()


class Board:
    """Pin state shared by every runtime."""

    def __init__(self, info: dict):
        self.info = info
        self.consts = info.get("consts", {})
        self.modes: dict[str, int] = {}
        self.out: dict[str, float] = {}
        self.inputs: dict[str, int] = {}
        self.analog: dict[str, int] = {}
        self.pulse: dict[str, int] = {}
        self.rx = []
        self.handlers: dict[str, list] = {}       # pin -> [(mode, fn)]
        self.lock = threading.Lock()
        self.ticks = 0

    def key(self, pin) -> str:
        if isinstance(pin, bool):
            pin = int(pin)
        if isinstance(pin, float):
            pin = int(pin)
        if isinstance(pin, int):
            return str(pin)
        s = str(pin)
        if s in self.consts:
            return str(self.consts[s])
        for pre in ("GPIO", "GP", "IO", "D"):
            if s.startswith(pre) and s[len(pre):].isdigit():
                return str(int(s[len(pre):]))
        return s

    def write(self, pin, v):
        k = self.key(pin)
        v = 1 if v else 0
        if self.out.get(k) != v:
            self.out[k] = v
            emit("pin", pin=k, v=v)

    def pwm(self, pin, frac):
        k = self.key(pin)
        frac = max(0.0, min(1.0, float(frac)))
        if self.out.get(k) != frac:
            self.out[k] = frac
            emit("pwm", pin=k, v=round(frac, 4))

    def read(self, pin) -> int:
        k = self.key(pin)
        if self.modes.get(k) == 1 and k in self.out:      # an output reads back its own level
            return 1 if self.out[k] else 0
        if k in self.inputs:
            return self.inputs[k]
        return 1 if self.modes.get(k) == 2 else 0          # INPUT_PULLUP idles high

    def set_input(self, k, v):
        old = self.read(k)
        self.inputs[k] = 1 if v else 0
        new = self.read(k)
        if old != new:
            for mode, fn in list(self.handlers.get(k, [])):
                if mode == "change" or (mode == "rising" and new) or (mode == "falling" and not new):
                    try:
                        fn()
                    except Exception as e:              # noqa: BLE001
                        emit("error", line=0, text=f"in the interrupt handler: {e}")

    def tick(self):
        self.ticks += 1
        if self.ticks % 200 == 0:
            time.sleep(0.001)


BOARD: Board | None = None


def listen(board: Board):
    """Read the panel's inputs from stdin."""
    def run():
        for line in sys.stdin:
            try:
                m = json.loads(line)
            except ValueError:
                continue
            if "pin" in m:
                board.set_input(board.key(m["pin"]), m.get("v", 0))
            elif "analog" in m:
                board.analog[board.key(m["analog"])] = int(m.get("v", 0))
            elif "pulse" in m:
                board.pulse[board.key(m["pulse"])] = int(m.get("v", 0))
            elif "serial" in m:
                board.rx.extend(str(m["serial"]))
            elif m.get("stop"):
                emit("end")
                import os
                os._exit(0)
    threading.Thread(target=run, daemon=True).start()


# ------------------------------------------------------------------------------------------ Arduino
def _fmt(x, base=None):
    if base == 16:
        return format(int(x), "X")
    if base == 2:
        return format(int(x), "b")
    if base == 8:
        return format(int(x), "o")
    if isinstance(x, float):
        return f"{x:.{base if isinstance(base, int) and base < 8 else 2}f}"
    if isinstance(x, bool):
        return "1" if x else "0"
    return str(x)


class _Serial:
    def __init__(self, name):
        self.name = name

    def __bool__(self):
        return True

    def begin(self, *a):
        pass

    def end(self):
        pass

    def print(self, x="", base=None):
        emit("serial", port=self.name, text=_fmt(x, base))
        return len(_fmt(x, base))

    def println(self, x="", base=None):
        emit("serial", port=self.name, text=_fmt(x, base) + "\n")

    def printf(self, fmt, *a):
        try:
            emit("serial", port=self.name, text=fmt % a)
        except (TypeError, ValueError):
            emit("serial", port=self.name, text=fmt)

    def write(self, x):
        emit("serial", port=self.name, text=chr(x) if isinstance(x, int) else str(x))

    def available(self):
        return len(BOARD.rx)

    def read(self):
        return ord(BOARD.rx.pop(0)) if BOARD.rx else -1

    def peek(self):
        return ord(BOARD.rx[0]) if BOARD.rx else -1

    def readString(self):
        s = "".join(BOARD.rx)
        BOARD.rx.clear()
        return _S(s)

    def readStringUntil(self, c):
        c = chr(c) if isinstance(c, int) else c
        s = "".join(BOARD.rx)
        if c in s:
            a, _, b = s.partition(c)
            BOARD.rx[:] = list(b)
            return _S(a)
        BOARD.rx.clear()
        return _S(s)

    def parseInt(self):
        s = "".join(BOARD.rx).strip()
        BOARD.rx.clear()
        num = ""
        for ch in s:
            if ch.isdigit() or (ch == "-" and not num):
                num += ch
            elif num:
                break
        return int(num) if num and num != "-" else 0

    def flush(self):
        pass

    def setTimeout(self, *a):
        pass


class _S(str):
    """Arduino's String."""

    def __new__(cls, x="", base=None):
        return str.__new__(cls, _fmt(x, base) if not isinstance(x, str) else x)

    def length(self):
        return len(self)

    def toInt(self):
        try:
            return int(float(self.strip()))
        except ValueError:
            return 0

    def toFloat(self):
        try:
            return float(self.strip())
        except ValueError:
            return 0.0

    def indexOf(self, s, start=0):
        return self.find(chr(s) if isinstance(s, int) else s, start)

    def substring(self, a, b=None):
        return _S(self[a:b])

    def charAt(self, i):
        return self[i]

    def toUpperCase(self):
        return _S(self.upper())

    def toLowerCase(self):
        return _S(self.lower())

    def trim(self):
        return _S(self.strip())

    def equals(self, o):
        return str(self) == str(o)

    def startsWith(self, o):
        return self.startswith(o)

    def endsWith(self, o):
        return self.endswith(o)

    def c_str(self):
        return str(self)

    def __add__(self, o):
        return _S(str(self) + (o if isinstance(o, str) else _fmt(o)))

    def __radd__(self, o):
        return _S((o if isinstance(o, str) else _fmt(o)) + str(self))


class _Stub:
    """Any library object the sketch makes that the simulation does not model: every method answers 0."""

    def __init__(self, cls="", *a, **k):
        self._cls = cls

    def __getattr__(self, name):
        def f(*a, **k):
            return 0
        return f

    def __bool__(self):
        return True


class Servo:
    def __init__(self):
        self.pin, self.angle = None, 90

    def attach(self, pin, *a):
        self.pin = BOARD.key(pin)
        return 0

    def write(self, a):
        self.angle = max(0, min(180, int(a)))
        if self.pin:
            emit("servo", pin=self.pin, v=self.angle)

    def writeMicroseconds(self, us):
        self.write((int(us) - 544) * 180 / (2400 - 544))

    def read(self):
        return self.angle

    def attached(self):
        return self.pin is not None

    def detach(self):
        self.pin = None


class Adafruit_NeoPixel:
    def __init__(self, n=1, pin=6, *a):
        self.n, self.pin = int(n), BOARD.key(pin)
        self.px = [[0, 0, 0] for _ in range(self.n)]
        self.bright = 255

    def begin(self):
        pass

    @staticmethod
    def Color(r, g, b, w=0):
        return (int(r) << 16) | (int(g) << 8) | int(b)

    @staticmethod
    def ColorHSV(h, s=255, v=255):
        h = (int(h) % 65536) / 65536.0
        i = int(h * 6)
        f = h * 6 - i
        p_, q, t = v * (1 - s / 255), v * (1 - f * s / 255), v * (1 - (1 - f) * s / 255)
        r, g, b = [(v, t, p_), (q, v, p_), (p_, v, t), (p_, q, v), (t, p_, v), (v, p_, q)][i % 6]
        return Adafruit_NeoPixel.Color(r, g, b)

    @staticmethod
    def gamma32(c):
        return c

    def setPixelColor(self, i, r, g=None, b=None, w=None):
        if not 0 <= int(i) < self.n:
            return
        if g is None:
            c = int(r)
            r, g, b = (c >> 16) & 255, (c >> 8) & 255, c & 255
        self.px[int(i)] = [int(r), int(g), int(b)]

    def fill(self, c=0, first=0, count=0):
        count = count or self.n - first
        for i in range(first, min(self.n, first + count)):
            self.setPixelColor(i, c)

    def clear(self):
        self.px = [[0, 0, 0] for _ in range(self.n)]

    def setBrightness(self, b):
        self.bright = int(b)

    def numPixels(self):
        return self.n

    def getPixelColor(self, i):
        r, g, b = self.px[int(i)]
        return self.Color(r, g, b)

    def show(self):
        k = self.bright / 255.0
        emit("strip", pin=self.pin, v=[[round(c * k) for c in p] for p in self.px])


class _DHT(_Stub):
    def readTemperature(self, *a):
        return 24.5

    def readHumidity(self, *a):
        return 55.0


def _obj(cls, *args):
    known = {"Servo": Servo, "Adafruit_NeoPixel": Adafruit_NeoPixel, "DHT": _DHT, "String": _S}
    k = known.get(cls)
    if k is None:
        return _Stub(cls, *args)
    return k(*args) if k is not Servo else k()


_seen_static: set = set()


def _once(name: str) -> bool:
    """True the first time a static local's declaration runs."""
    if name in _seen_static:
        return False
    _seen_static.add(name)
    return True


def arduino_api(board: Board) -> dict:
    sleep = time.sleep
    start = time.monotonic()
    rnd = _random.Random()

    def pinMode(p, m):
        board.modes[board.key(p)] = int(m)

    def digitalWrite(p, v):
        board.write(p, v)

    def digitalRead(p):
        return board.read(p)

    def analogWrite(p, v):
        board.pwm(p, max(0, min(255, int(v))) / 255.0)

    def analogRead(p):
        return board.analog.get(board.key(p), 0)

    def delay(ms):
        sleep(max(0.0, float(ms)) / 1000.0)

    def delayMicroseconds(us):
        sleep(max(0.0, float(us)) / 1e6)

    def millis():
        return int((time.monotonic() - start) * 1000)

    def micros():
        return int((time.monotonic() - start) * 1e6)

    def _map(x, a, b, c, d):
        if b == a:
            return c
        return int((x - a) * (d - c) / (b - a) + c)

    def random(a, b=None):
        if b is None:
            a, b = 0, a
        return rnd.randrange(int(a), int(b)) if int(b) > int(a) else int(a)

    def tone(p, f, d=None):
        emit("tone", pin=board.key(p), v=int(f))

    def noTone(p):
        emit("tone", pin=board.key(p), v=0)

    def pulseIn(p, level=1, timeout=1000000):
        return board.pulse.get(board.key(p), 1166)

    def attachInterrupt(p, fn, mode):
        names = {1: "change", 2: "falling", 3: "rising", "CHANGE": "change"}
        board.handlers.setdefault(board.key(p), []).append((names.get(mode, "change"), fn))

    def neopixelWrite(p, r, g, b):
        emit("rgb", pin=board.key(p), v=[int(r), int(g), int(b)])

    api = {
        "HIGH": 1, "LOW": 0, "INPUT": 0, "OUTPUT": 1, "INPUT_PULLUP": 2, "INPUT_PULLDOWN": 3, "CHANGE": 1, "FALLING": 2, "RISING": 3,
        "DEC": 10, "HEX": 16, "BIN": 2, "OCT": 8, "PI": math.pi, "TWO_PI": 2 * math.pi, "HALF_PI": math.pi / 2, "DEG_TO_RAD": math.pi / 180,
        "RAD_TO_DEG": 180 / math.pi, "LSBFIRST": 0, "MSBFIRST": 1, "WL_CONNECTED": 3, "NEO_GRB": 0, "NEO_RGB": 0, "NEO_KHZ800": 0,
        "RGB_BRIGHTNESS": 64, "DHT11": 11, "DHT22": 22,
        "pinMode": pinMode, "digitalWrite": digitalWrite, "digitalRead": digitalRead, "analogWrite": analogWrite, "analogRead": analogRead,
        "analogReadResolution": lambda *a: None, "analogWriteResolution": lambda *a: None, "analogReference": lambda *a: None,
        "ledcAttach": lambda p, f, r: pinMode(p, 1), "ledcWrite": lambda p, v: board.pwm(p, int(v) / 255.0),
        "delay": delay, "delayMicroseconds": delayMicroseconds, "millis": millis, "micros": micros, "yield": lambda: None,
        "map": _map, "constrain": lambda x, a, b: max(a, min(b, x)), "min": min, "max": max, "abs": abs, "pow": pow,
        "sqrt": math.sqrt, "sq": lambda x: x * x, "sin": math.sin, "cos": math.cos, "tan": math.tan, "atan2": math.atan2,
        "floor": math.floor, "ceil": math.ceil, "round": round, "radians": math.radians, "degrees": math.degrees,
        "random": random, "randomSeed": lambda s: rnd.seed(s),
        "bitRead": lambda x, n: (int(x) >> int(n)) & 1, "bitSet": lambda x, n: int(x) | (1 << int(n)),
        "bitClear": lambda x, n: int(x) & ~(1 << int(n)), "bitWrite": lambda x, n, b: (int(x) | (1 << int(n))) if b else (int(x) & ~(1 << int(n))),
        "bit": lambda n: 1 << int(n), "lowByte": lambda x: int(x) & 255, "highByte": lambda x: (int(x) >> 8) & 255,
        "tone": tone, "noTone": noTone, "pulseIn": pulseIn, "attachInterrupt": attachInterrupt,
        "detachInterrupt": lambda p: board.handlers.pop(board.key(p), None), "digitalPinToInterrupt": lambda p: p,
        "interrupts": lambda: None, "noInterrupts": lambda: None, "F": lambda s: s, "PSTR": lambda s: s,
        "neopixelWrite": neopixelWrite, "rgbLedWrite": neopixelWrite,
        "Serial": _Serial("Serial"), "Serial1": _Serial("Serial1"), "Serial2": _Serial("Serial2"), "SerialUSB": _Serial("Serial"),
        "Wire": _Stub("Wire"), "SPI": _Stub("SPI"), "WiFi": _Stub("WiFi"), "EEPROM": _Stub("EEPROM"), "BLE": _Stub("BLE"),
        "_S": _S, "_obj": _obj, "_tick": board.tick, "_once": _once, "String": _S, "len": len, "int": int, "float": float, "str": str, "range": range,
    }
    for name, key in board.consts.items():
        api[name] = int(key) if str(key).isdigit() else key
    lb = board.info.get("led_builtin") or "13"
    api["LED_BUILTIN"] = int(lb) if lb.isdigit() else lb
    for nm in ("LEDR", "LEDG", "LEDB", "LED_RED", "LED_GREEN", "LED_BLUE", "LED"):
        api.setdefault(nm, nm)
    for k in range(0, 8):
        api.setdefault(f"A{k}", f"A{k}")
    return api


# ------------------------------------------------------------------------------------------ MicroPython / CircuitPython
def micropython_modules(board: Board) -> dict:
    m = types.ModuleType("machine")

    class Pin:
        IN, OUT, OPEN_DRAIN = 0, 1, 2
        PULL_UP, PULL_DOWN = 1, 2
        IRQ_RISING, IRQ_FALLING = 1, 2

        def __init__(self, pin, mode=-1, pull=-1, value=None):
            self.k = board.key(pin)
            if mode == Pin.OUT:
                board.modes[self.k] = 1
            elif pull == Pin.PULL_UP:
                board.modes[self.k] = 2
            else:
                board.modes.setdefault(self.k, 0)
            if value is not None:
                self.value(value)

        def init(self, mode=-1, pull=-1, value=None):
            self.__init__(self.k, mode, pull, value)

        def value(self, v=None):
            if v is None:
                return board.read(self.k)
            board.write(self.k, v)

        __call__ = value

        def on(self):
            board.write(self.k, 1)

        def off(self):
            board.write(self.k, 0)

        high, low = on, off

        def toggle(self):
            board.write(self.k, 0 if board.read(self.k) else 1)

        def irq(self, handler=None, trigger=3):
            mode = "change" if trigger == 3 else "rising" if trigger == 1 else "falling"
            board.handlers.setdefault(self.k, []).append((mode, lambda: handler(self)))

    class PWM:
        def __init__(self, pin, freq=1000, duty_u16=None, **k):
            self.k = pin.k if isinstance(pin, Pin) else board.key(pin)
            if duty_u16 is not None:
                self.duty_u16(duty_u16)

        def freq(self, f=None):
            return 1000 if f is None else None

        def duty_u16(self, d=None):
            if d is not None:
                board.pwm(self.k, int(d) / 65535.0)

        def duty(self, d=None):
            if d is not None:
                board.pwm(self.k, int(d) / 1023.0)

        def duty_ns(self, d=None):
            pass

        def deinit(self):
            board.pwm(self.k, 0)

    class ADC:
        ATTN_11DB = 3

        def __init__(self, pin, *a, **k):
            self.k = pin.k if isinstance(pin, Pin) else board.key(pin)

        def read_u16(self):
            return board.analog.get(self.k, 0) * 64

        def read(self):
            return board.analog.get(self.k, 0) * 4

        def atten(self, *a):
            pass

    class Timer:
        PERIODIC, ONE_SHOT = 1, 0

        def __init__(self, *a, **k):
            self.t = None
            if k:
                self.init(**k)

        def init(self, mode=1, period=1000, freq=None, callback=None):
            per = 1.0 / freq if freq else period / 1000.0

            def run():
                while True:
                    time.sleep(per)
                    callback(self)
                    if mode == 0:
                        break
            self.t = threading.Thread(target=run, daemon=True)
            self.t.start()

        def deinit(self):
            pass

    m.Pin, m.PWM, m.ADC, m.Timer = Pin, PWM, ADC, Timer
    for nm in ("I2C", "SoftI2C", "SPI", "UART", "RTC", "WDT"):
        setattr(m, nm, _Stub)
    m.freq = lambda *a: 125000000
    m.reset = lambda: None
    m.unique_id = lambda: b"\x00" * 8

    def _sleep_ms(ms):
        time.sleep(ms / 1000.0)

    t = types.ModuleType("utime")
    t.sleep, t.sleep_ms, t.sleep_us = time.sleep, _sleep_ms, lambda us: time.sleep(us / 1e6)
    t.ticks_ms = lambda: int(now_ms())
    t.ticks_us = lambda: int(now_ms() * 1000)
    t.ticks_diff = lambda a, b: a - b
    t.ticks_add = lambda a, b: a + b
    t.time, t.localtime, t.monotonic = time.time, time.localtime, time.monotonic
    t.time_ns = time.time_ns

    np = types.ModuleType("neopixel")

    class NeoPixel:
        def __init__(self, pin, n, *a, **k):
            self.k = pin.k if isinstance(pin, Pin) else board.key(pin)
            self.px = [(0, 0, 0)] * n
            self.n = n

        def __setitem__(self, i, c):
            self.px[i] = tuple(int(x) for x in c[:3])

        def __getitem__(self, i):
            return self.px[i]

        def __len__(self):
            return self.n

        def fill(self, c):
            self.px = [tuple(int(x) for x in c[:3])] * self.n

        def write(self):
            emit("strip", pin=self.k, v=[list(p) for p in self.px])

        show = write

    np.NeoPixel = NeoPixel

    # micro:bit
    mb = types.ModuleType("microbit")

    class Image:
        HEART = "09090:99999:99999:09990:00900"
        HAPPY = "00000:09090:00000:90009:09990"
        SAD = "00000:09090:00000:09990:90009"
        YES = "00000:00009:00090:90900:09000"
        NO = "90009:09090:00900:09090:90009"
        SMILE = HAPPY

        def __init__(self, s="00000:00000:00000:00000:00000"):
            self.s = s

    class _Display:
        def __init__(self):
            self.g = [[0] * 5 for _ in range(5)]

        def _send(self):
            emit("matrix", v=self.g)

        def show(self, x, delay=400, **k):
            s = x.s if isinstance(x, Image) else x if isinstance(x, str) and ":" in x else None
            if s:
                self.g = [[int(c) for c in row] for row in s.split(":")]
                self._send()
            else:
                for ch in str(x):
                    self.g = [[9 if (ord(ch) * (r + 3) + c) % 3 == 0 else 0 for c in range(5)] for r in range(5)]
                    self._send()
                    time.sleep(delay / 1000.0)

        def scroll(self, x, delay=150, **k):
            self.show(str(x), delay)

        def set_pixel(self, x, y, v):
            self.g[y][x] = int(v)
            self._send()

        def get_pixel(self, x, y):
            return self.g[y][x]

        def clear(self):
            self.g = [[0] * 5 for _ in range(5)]
            self._send()

    class _Button:
        def __init__(self, k):
            self.k = k
            self.n = 0

        def is_pressed(self):
            return board.read(self.k) == 0 and self.k in board.inputs

        def was_pressed(self):
            return self.is_pressed()

        def get_presses(self):
            return 0

    class _MbPin:
        def __init__(self, k):
            self.k = k

        def write_digital(self, v):
            board.write(self.k, v)

        def read_digital(self):
            return board.read(self.k)

        def write_analog(self, v):
            board.pwm(self.k, int(v) / 1023.0)

        def read_analog(self):
            return board.analog.get(self.k, 0)

        def is_touched(self):
            return bool(board.inputs.get(self.k))

    mb.display, mb.Image = _Display(), Image
    mb.button_a, mb.button_b = _Button("5"), _Button("11")
    for i in range(0, 21):
        setattr(mb, f"pin{i}", _MbPin(str(i)))
    mb.sleep = _sleep_ms
    mb.running_time = lambda: int(now_ms())
    mb.temperature = lambda: 22

    # CircuitPython
    brd = types.ModuleType("board")
    for k in list(board.info.get("consts", {})) + ["LED", "NEOPIXEL"]:
        setattr(brd, k, k if k in ("LED", "NEOPIXEL") else board.consts[k])
    if board.info.get("led_builtin"):
        brd.LED = board.info["led_builtin"]
    dio = types.ModuleType("digitalio")

    class Direction:
        INPUT, OUTPUT = 0, 1

    class Pull:
        UP, DOWN = 1, 2

    class DigitalInOut:
        def __init__(self, pin):
            self.k = board.key(pin)
            self._dir = 0

        @property
        def direction(self):
            return self._dir

        @direction.setter
        def direction(self, d):
            self._dir = d
            board.modes[self.k] = 1 if d else 0

        @property
        def pull(self):
            return None

        @pull.setter
        def pull(self, p):
            if p == 1:
                board.modes[self.k] = 2

        @property
        def value(self):
            return bool(board.read(self.k))

        @value.setter
        def value(self, v):
            board.write(self.k, v)

        def switch_to_output(self, value=False):
            self.direction = 1
            self.value = value

        def switch_to_input(self, pull=None):
            self.direction = 0
            self.pull = pull

    dio.DigitalInOut, dio.Direction, dio.Pull = DigitalInOut, Direction, Pull
    return {"machine": m, "utime": t, "time": _time_module(), "neopixel": np, "microbit": mb, "board": brd, "digitalio": dio}


def _time_module():
    tm = types.ModuleType("time")
    for k in dir(time):
        if not k.startswith("__"):
            setattr(tm, k, getattr(time, k))
    tm.sleep_ms = lambda ms: time.sleep(ms / 1000.0)
    tm.sleep_us = lambda us: time.sleep(us / 1e6)
    tm.ticks_ms = lambda: int(now_ms())
    tm.ticks_us = lambda: int(now_ms() * 1000)
    tm.ticks_diff = lambda a, b: a - b
    tm.ticks_add = lambda a, b: a + b
    return tm


# ------------------------------------------------------------------------------------------ Raspberry Pi
BOARD_TO_BCM = {3: 2, 5: 3, 7: 4, 8: 14, 10: 15, 11: 17, 12: 18, 13: 27, 15: 22, 16: 23, 18: 24, 19: 10, 21: 9, 22: 25, 23: 11, 24: 8,
                26: 7, 27: 0, 28: 1, 29: 5, 31: 6, 32: 12, 33: 13, 35: 19, 36: 16, 37: 26, 38: 20, 40: 21}


def rpi_modules(board: Board) -> dict:
    g = types.ModuleType("RPi.GPIO")
    state = {"mode": 11}
    g.BCM, g.BOARD, g.OUT, g.IN, g.HIGH, g.LOW = 11, 10, 0, 1, 1, 0
    g.PUD_UP, g.PUD_DOWN, g.PUD_OFF, g.RISING, g.FALLING, g.BOTH = 22, 21, 20, 31, 32, 33

    def ch(c):
        c = int(c)
        return str(BOARD_TO_BCM.get(c, c) if state["mode"] == 10 else c)

    def setmode(m):
        state["mode"] = m

    def setup(c, d, pull_up_down=20, initial=None):
        for one in (c if isinstance(c, (list, tuple)) else [c]):
            k = ch(one)
            board.modes[k] = 1 if d == 0 else (2 if pull_up_down == 22 else 0)
            if initial is not None and d == 0:
                board.write(k, initial)

    def output(c, v):
        for one in (c if isinstance(c, (list, tuple)) else [c]):
            board.write(ch(one), v)

    def _input(c):
        return board.read(ch(c))

    def add_event_detect(c, edge, callback=None, bouncetime=0):
        mode = {31: "rising", 32: "falling"}.get(edge, "change")
        if callback:
            board.handlers.setdefault(ch(c), []).append((mode, lambda: callback(int(c))))

    def wait_for_edge(c, edge, timeout=None):
        k = ch(c)
        old = board.read(k)
        t0 = time.monotonic()
        while board.read(k) == old:
            time.sleep(0.01)
            if timeout and (time.monotonic() - t0) * 1000 > timeout:
                return None
        return int(c)

    class PWM:
        def __init__(self, c, f):
            self.k = ch(c)

        def start(self, d):
            board.pwm(self.k, d / 100.0)

        def ChangeDutyCycle(self, d):
            board.pwm(self.k, d / 100.0)

        def ChangeFrequency(self, f):
            pass

        def stop(self):
            board.pwm(self.k, 0)

    g.setmode, g.setup, g.output, g.input, g.PWM = setmode, setup, output, _input, PWM
    g.setwarnings = lambda *a: None
    g.cleanup = lambda *a: None
    g.add_event_detect, g.wait_for_edge = add_event_detect, wait_for_edge
    g.add_event_callback = lambda c, cb: add_event_detect(c, 33, cb)
    g.remove_event_detect = lambda c: board.handlers.pop(ch(c), None)
    g.getmode = lambda: state["mode"]
    rpi = types.ModuleType("RPi")
    rpi.GPIO = g

    z = types.ModuleType("gpiozero")

    def k_of(pin):
        if isinstance(pin, str) and pin.upper().startswith("BOARD"):
            return str(BOARD_TO_BCM.get(int(pin[5:]), 0))
        return board.key(pin)

    class OutputDevice:
        def __init__(self, pin, active_high=True, initial_value=False, **k):
            self.k, self.ah = k_of(pin), active_high
            board.modes[self.k] = 1
            self._blink = None
            self.off() if not initial_value else self.on()

        def on(self):
            self._stop()
            board.write(self.k, 1 if self.ah else 0)

        def off(self):
            self._stop()
            board.write(self.k, 0 if self.ah else 1)

        def toggle(self):
            board.write(self.k, 0 if board.read(self.k) else 1)

        @property
        def value(self):
            return board.read(self.k) == (1 if self.ah else 0)

        @value.setter
        def value(self, v):
            board.write(self.k, (1 if v else 0) if self.ah else (0 if v else 1))

        is_active = value
        is_lit = value

        def _stop(self):
            if self._blink:
                self._blink[0] = False
                self._blink = None

        def blink(self, on_time=1, off_time=1, n=None, background=True, **k):
            self._stop()
            flag = [True]
            self._blink = flag

            def run():
                i = 0
                while flag[0] and (n is None or i < n):
                    board.write(self.k, 1 if self.ah else 0)
                    time.sleep(on_time)
                    if not flag[0]:
                        break
                    board.write(self.k, 0 if self.ah else 1)
                    time.sleep(off_time)
                    i += 1
            if background:
                threading.Thread(target=run, daemon=True).start()
            else:
                run()

        def close(self):
            self._stop()

    class PWMOutputDevice(OutputDevice):
        @property
        def value(self):
            return board.out.get(self.k, 0)

        @value.setter
        def value(self, v):
            board.pwm(self.k, float(v))

        def pulse(self, fade_in_time=1, fade_out_time=1, n=None, background=True):
            flag = [True]
            self._blink = flag

            def run():
                while flag[0]:
                    for i in range(21):
                        board.pwm(self.k, i / 20)
                        time.sleep(fade_in_time / 20)
                    for i in range(20, -1, -1):
                        board.pwm(self.k, i / 20)
                        time.sleep(fade_out_time / 20)
            threading.Thread(target=run, daemon=True).start()

    class InputDevice:
        def __init__(self, pin, pull_up=True, active_state=None, bounce_time=None, **k):
            self.k = k_of(pin)
            self.pull_up = pull_up
            board.modes[self.k] = 2 if pull_up else 0
            self._pressed = None
            self._released = None
            board.handlers.setdefault(self.k, []).append(("change", self._edge))

        def _edge(self):
            fn = self._pressed if self.is_active else self._released
            if fn:
                fn()

        @property
        def is_active(self):
            v = board.read(self.k)
            return (v == 0) if self.pull_up else (v == 1)

        is_pressed = is_held = motion_detected = is_active

        @property
        def value(self):
            return 1 if self.is_active else 0

        @property
        def when_pressed(self):
            return self._pressed

        @when_pressed.setter
        def when_pressed(self, f):
            self._pressed = f

        when_activated = when_pressed
        when_motion = when_pressed

        @property
        def when_released(self):
            return self._released

        @when_released.setter
        def when_released(self, f):
            self._released = f

        when_deactivated = when_released

        def wait_for_press(self, timeout=None):
            t0 = time.monotonic()
            while not self.is_active:
                time.sleep(0.01)
                if timeout and time.monotonic() - t0 > timeout:
                    return False
            return True

        wait_for_active = wait_for_motion = wait_for_press

        def wait_for_release(self, timeout=None):
            while self.is_active:
                time.sleep(0.01)
            return True

        def close(self):
            pass

    class Button(InputDevice):
        pass

    class MotionSensor(InputDevice):
        def __init__(self, pin, **k):
            super().__init__(pin, pull_up=False)

    class Servo:
        def __init__(self, pin, **k):
            self.k = k_of(pin)
            self._v = 0

        @property
        def value(self):
            return self._v

        @value.setter
        def value(self, v):
            self._v = v
            emit("servo", pin=self.k, v=round(90 + 90 * (v or 0)))

        def min(self):
            self.value = -1

        def mid(self):
            self.value = 0

        def max(self):
            self.value = 1

    class AngularServo(Servo):
        def __init__(self, pin, min_angle=-90, max_angle=90, **k):
            super().__init__(pin)
            self.lo, self.hi = min_angle, max_angle

        @property
        def angle(self):
            return self.lo + (self._v + 1) / 2 * (self.hi - self.lo)

        @angle.setter
        def angle(self, a):
            self.value = (a - self.lo) / (self.hi - self.lo) * 2 - 1

    class RGBLED:
        def __init__(self, red, green, blue, **k):
            self.p = [k_of(red), k_of(green), k_of(blue)]

        @property
        def color(self):
            return tuple(board.out.get(p, 0) for p in self.p)

        @color.setter
        def color(self, c):
            for p, v in zip(self.p, c):
                board.pwm(p, v)

        def on(self):
            self.color = (1, 1, 1)

        def off(self):
            self.color = (0, 0, 0)

    class DistanceSensor:
        def __init__(self, echo=None, trigger=None, **k):
            self.k = k_of(echo) if echo is not None else "0"

        @property
        def distance(self):
            return board.pulse.get(self.k, 1166) / 58.0 / 100.0

    z.OutputDevice = z.DigitalOutputDevice = OutputDevice
    z.LED = z.Buzzer = OutputDevice
    z.PWMOutputDevice = z.PWMLED = PWMOutputDevice
    z.InputDevice = z.DigitalInputDevice = InputDevice
    z.Button, z.MotionSensor, z.LineSensor = Button, MotionSensor, InputDevice
    z.Servo, z.AngularServo, z.RGBLED, z.DistanceSensor = Servo, AngularServo, RGBLED, DistanceSensor
    z.Device = InputDevice
    sig = types.ModuleType("signal")
    import signal as _sg
    for k in dir(_sg):
        if not k.startswith("__"):
            setattr(sig, k, getattr(_sg, k))
    sig.pause = lambda: threading.Event().wait()
    return {"RPi": rpi, "RPi.GPIO": g, "gpiozero": z, "signal": sig}


def patch_print():
    real = builtins.print

    def p(*a, sep=" ", end="\n", file=None, flush=False):
        if file not in (None, sys.stdout):
            return real(*a, sep=sep, end=end, file=file, flush=flush)
        emit("serial", port="stdout", text=sep.join(str(x) for x in a) + end)
    builtins.print = p
