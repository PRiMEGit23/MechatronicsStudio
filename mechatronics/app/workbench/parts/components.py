"""The electronic components of the PCB panel: symbol, pins, packages, ratings, simulation numbers.

One entry is one part number, or one kind of part whose value you type (a resistor is one entry, not
one per value). `packages.py` has the footprints and 3D bodies; `ecad_export.py` writes both into the
app. Pins are listed by pad number: a list is pads 1, 2, 3 …, a dict gives the pad numbers.

`source` is "datasheet" only where the pin order was read from the maker's drawing for this table;
everything else is "typical": check pins and ratings against the datasheet before ordering a board.
`spice` holds approximate models worked out from the headline ratings, not the makers' models.

Every rating has a source: `SHEETS` gives, for a part number, the maker's datasheet and the ratings that
were read in it. A rating that is not there is "typical", and the app says so. Add one only after reading
the number in that document, for that very part number.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from .packages import PACKAGES

# the pin names a symbol needs (in any order); IC and connector symbols draw every pin
SLOTS = {
    "Resistor": "1 2", "Capacitor": "1 2", "Polarized": "1 2", "Inductor": "1 2", "Ferrite": "1 2", "Fuse": "1 2", "Thermistor": "1 2",
    "Varistor": "1 2", "Ldr": "1 2", "Switch": "1 2", "Crystal": "1 2", "Buzzer": "1 2", "Potentiometer": "1 W 3", "Transformer": "P1 P2 S1 S2",
    "Diode": "A K", "Led": "A K", "Zener": "A K", "Schottky": "A K", "Tvs": "A K", "Bridge": "AC1 AC2 + -",
    "Npn": "B C E", "Pnp": "B C E", "Nmos": "G D S", "Pmos": "G D S", "Njf": "G D S", "Pjf": "G D S", "Igbt": "G C E",
    "Scr": "A K G", "Triac": "MT1 MT2 G", "Opto": "A K C E", "Regulator": "IN OUT GND", "Relay": "COIL1 COIL2 COM NO NC", "SwitchSpdt": "COM NO NC",
    "TestPoint": "1", "Source": "+ -", "Ic": "", "Connector": "", "Power": "", "Ground": "",
}
PREFIX = {"Resistor": "R", "Capacitor": "C", "Polarized": "C", "Inductor": "L", "Ferrite": "FB", "Fuse": "F", "Thermistor": "TH", "Varistor": "RV",
          "Ldr": "LDR", "Switch": "SW", "SwitchSpdt": "SW", "Crystal": "Y", "Buzzer": "BZ", "Potentiometer": "RV", "Transformer": "T", "Relay": "K",
          "Npn": "Q", "Pnp": "Q", "Nmos": "Q", "Pmos": "Q", "Njf": "Q", "Pjf": "Q", "Igbt": "Q", "Scr": "D", "Triac": "D", "Connector": "J",
          "TestPoint": "TP", "Diode": "D", "Led": "D", "Zener": "D", "Schottky": "D", "Tvs": "D", "Bridge": "D", "Power": "#PWR", "Ground": "#PWR", "Source": "V"}


@dataclass
class Option:
    footprint: str
    mpn: str = ""
    pins: list = field(default_factory=list)     # [(pad number, name)]
    variant: str = ""

    @property
    def sheet(self) -> tuple[str, tuple]:
        """The datasheet its ratings were read in, and which ones; ("", ()) for none."""
        return SHEETS.get(self.mpn, ("", ()))

    @property
    def model(self) -> str:
        """The id of the 3D part in the parts library ("" for bare copper)."""
        ms = PACKAGES[self.footprint].models
        m = ms.get(self.variant) or next(iter(ms.values()), None)
        return m.id if m else ""


@dataclass
class Component:
    name: str
    group: str
    kind: str
    prefix: str
    value: str
    options: list
    ratings: str = ""
    spice: str = ""
    source: str = "typical"
    tags: str = ""
    limits: tuple = (0.0, 0.0, 0.0)     # the most volts, amps and watts, as in `ratings`; 0: not known

    @property
    def rated(self) -> list[str]:
        """The single ratings of `ratings`: its pieces with a number in them."""
        return [t for t in re.split(r"[,;] (?![^()]*\))", self.ratings) if re.search(r"\d", t)]


# Part number -> (the maker's datasheet, the ratings read in it). Read on 2026-12-29.
SHEETS = {
    "1N4148": ("https://www.vishay.com/docs/81857/1n4148.pdf", ("100 V", "150 mA (300 mA DO-35)")),
    "1N4007": ("https://www.vishay.com/docs/88503/1n4001.pdf", ("1000 V", "1 A")),
    "1N5819": ("https://www.vishay.com/docs/88525/1n5817.pdf", ("40 V", "1 A")),
    "SS14": ("https://www.vishay.com/docs/88746/ss12.pdf", ("40 V", "1 A")),
    "MMBT3904": ("https://www.diodes.com/assets/Datasheets/ds30036.pdf", ("40 V", "200 mA")),
    "AO3400A": ("https://www.aosmd.com/pdfs/datasheet/AO3400A.pdf", ("30 V", "5.7 A", "27 mΩ at 10 V")),
    "AO3401A": ("https://www.aosmd.com/pdfs/datasheet/AO3401A.pdf", ("30 V", "4 A", "50 mΩ at 10 V")),
    "LM358DR": ("https://www.ti.com/lit/ds/symlink/lm358.pdf", ("3–30 V", "0.7 MHz")),
    "LM358P": ("https://www.ti.com/lit/ds/symlink/lm358.pdf", ("3–30 V", "0.7 MHz")),
    "NE555DR": ("https://www.ti.com/lit/ds/symlink/ne555.pdf", ("4.5–16 V", "200 mA output")),
    "NE555P": ("https://www.ti.com/lit/ds/symlink/ne555.pdf", ("4.5–16 V", "200 mA output")),
    "DRV8833PWPR": ("https://www.ti.com/lit/ds/symlink/drv8833.pdf", ("2.7–10.8 V", "1.5 A")),
    "MCP6001T-I/OT": ("https://ww1.microchip.com/downloads/en/DeviceDoc/MCP6001-1R-1U-2-4-1-MHz-Low-Power-Op-Amp-DS20001733L.pdf", ("1.8–6 V", "1 MHz")),
    "ESP32-WROOM-32E-N4": ("https://documentation.espressif.com/esp32-wroom-32e_esp32-wroom-32ue_datasheet_en.pdf", ("3.3 V", "supply of 500 mA or more")),
}


# The power a package can lose in still air on a small board, with no heatsink (W): typical values.
WATTS = {"0201": 0.05, "0402": 0.0625, "0603": 0.1, "0805": 0.125, "1206": 0.25, "1210": 0.5, "1812": 0.75, "2010": 0.75, "2512": 1.0,
         "Axial 1/8W P7.62": 0.125, "Axial 1/4W P10.16": 0.25, "Axial 1/2W P12.7": 0.5, "Axial 1W P15.24": 1.0, "Axial 2W P20.32": 2.0,
         "SOT-23": 0.35, "TO-92": 0.625, "TO-92 wide": 0.625, "TO-126": 1.25, "TO-220": 2.0, "TO-252": 1.5}


COMPONENTS: list[Component] = []


def _pins(p):
    if isinstance(p, dict):
        return [(str(k), v) for k, v in p.items()]
    if isinstance(p, str):
        p = p.split()
    return [(str(i + 1), n) for i, n in enumerate(p)]


def add(group, name, kind, value, pins, options, ratings="", spice="", prefix="", source="typical", tags="", variant="", limits=(0, 0, 0)):
    """`options`: footprints, or (footprint, part number[, its own pins])."""
    out = []
    for o in options:
        o = (o,) if isinstance(o, str) else o
        out.append(Option(o[0], o[1] if len(o) > 1 else "", _pins(o[2] if len(o) > 2 else pins), variant))
    COMPONENTS.append(Component(name, group, kind, prefix or PREFIX.get(kind, "U"), value, out, ratings, spice, source, tags, limits))


# ------------------------------------------------------------------------------------------ models from ratings
def _f(v):
    return f"{v:.4g}"


def most(ratings):
    """The first voltage and current of a rating such as "40 V, 200 mA"."""
    v = re.search(r"([\d.]+) V\b", ratings)
    a = re.search(r"([\d.]+) (m?)A\b", ratings)
    return (float(v[1]) if v else 0.0, float(a[1]) * (1e-3 if a[2] else 1.0) if a else 0.0, 0.0)


def d_model(vf, i, n=1.8, rs=0.05, bv=0.0, cj=0.0):
    """A diode through (vf, i)."""
    is_ = i / (math.exp((vf - i * rs) / (n * 0.02585)) - 1)
    return f"D(IS={_f(is_)} N={n} RS={rs}" + (f" BV={_f(bv)} IBV=10u" if bv else "") + (f" CJO={_f(cj)}" if cj else "") + ")"


def q_model(kind, beta, ft, cjc=4e-12):
    return f"{kind}(IS=1e-14 BF={beta} VAF=100 TF={_f(1 / (2 * math.pi * ft))} CJC={_f(cjc)} CJE={_f(2 * cjc)})"


def m_model(kind, vth, rds, vgs):
    """Level 1, sized so that the on resistance at `vgs` is `rds` (W = L)."""
    return f"{kind}MOS(LEVEL=1 VTO={'-' if kind == 'P' else ''}{vth} KP={_f(1 / (rds * (vgs - vth)))} LAMBDA=0.01)"


def j_model(kind, vto, idss):
    return f"{kind}JF(VTO=-{vto} BETA={_f(idss / vto ** 2)} LAMBDA=0.01)"


# ------------------------------------------------------------------------------------------ passives
CHIPS = ["0603", "0201", "0402", "0805", "1206", "1210", "1812", "2010", "2512"]


def _passives():
    g = "Passives"
    ax = ["Axial 1/4W P10.16", "Axial 1/8W P7.62", "Axial 1/2W P12.7", "Axial 1W P15.24", "Axial 2W P20.32"]
    add(g, "Resistor", "Resistor", "10k", "1 2", CHIPS + ax,
        "Usual power: 0402 1/16 W, 0603 1/10 W, 0805 1/8 W, 1206 1/4 W, 2512 1 W; axial as named", source="standard", tags="smd tht film", variant="R")
    add(g, "Capacitor, ceramic", "Capacitor", "100n", "1 2", CHIPS[:7] + ["Disc D4 P2.54", "Disc D5 P5.08", "Disc D7.5 P5.08"],
        "X7R loses capacitance near its rated voltage; use C0G for timing", source="standard", tags="mlcc smd disc", variant="C")
    add(g, "Capacitor, electrolytic", "Polarized", "100u 16V", "1 2",
        ["Electrolytic 6.3x5.4", "Electrolytic 4x5.4", "Electrolytic 5x5.4", "Electrolytic 8x10.5", "Electrolytic 10x10.5", "Radial D5 P2", "Radial D4 P1.5",
         "Radial D6.3 P2.5", "Radial D8 P3.5", "Radial D10 P5", "Radial D12.5 P5", "Radial D16 P7.5", "Radial D18 P7.5"],
        "Pin 1 is +; choose a voltage rating well above the rail", source="standard", tags="aluminium polarized")
    add(g, "Capacitor, tantalum", "Polarized", "10u 16V", "1 2", ["Tantalum A", "Tantalum B", "Tantalum C", "Tantalum D"], "Pin 1 is + (marked end); use at half its rated voltage",
        source="standard", tags="polarized smd")
    add(g, "Capacitor, film", "Capacitor", "100n 100V", "1 2", ["Film P5", "Film P10", "Film P15", "Film P22.5"], "Polyester or polypropylene box", tags="mkt mkp polyester")
    add(g, "Capacitor, safety X2/Y2", "Capacitor", "2.2n 250VAC", "1 2", ["Disc D10 P7.5", "Film P15", "Film P22.5"], "Mains: use only parts marked X or Y", tags="mains emi")
    add(g, "Inductor", "Inductor", "10u", "1 2",
        ["Inductor 1210"] + [(c, "") for c in ("0402", "0603", "0805", "1206", "1812")] + [f"Power inductor {s}x{s}" for s in (3, 4, 5, 6, 8, 10, 12)]
        + ["Axial choke P12.7", "Inductor radial D8", "Inductor radial D10"], "Check the saturation current", tags="choke coil", variant="L")
    add(g, "Ferrite bead", "Ferrite", "600R@100MHz", "1 2", ["0603", "0402", "0805", "1206"], "Value is the impedance at 100 MHz", source="standard", tags="emi filter", variant="L")
    add(g, "Common-mode choke", "Transformer", "10mH", {"1": "P1", "2": "P2", "3": "S2", "4": "S1"}, ["Choke common-mode 4-pin"], "Pin positions differ by maker", prefix="L", tags="emi mains filter")
    add(g, "Transformer, mains", "Transformer", "230V/12V 2VA", {"1": "P1", "2": "P2", "3": "S2", "4": "S1"}, ["Transformer PCB 4-pin"], "Pin positions differ by maker; keep mains clearances", tags="power supply")
    add(g, "Potentiometer", "Potentiometer", "10k", {"1": "1", "2": "W", "3": "3", "MP": "LUG"}, ["Potentiometer RV09"], "9 mm, 0.05 W; two lugs hold it to the board", tags="pot variable knob volume", limits=(0, 0, 0.05))
    add(g, "Trimmer", "Potentiometer", "10k", "1 W 3", [("Trimmer 3296W", "3296W-1-103LF"), ("Trimmer 3362P", "3362P-1-103LF")], "0.5 W", tags="trimpot preset variable bourns", limits=(0, 0, 0.5))
    add(g, "Resistor array, 4 isolated", "Ic", "10k", "R1A R2A R3A R4A R4B R3B R2B R1B", ["Array 4x0603"], "1/16 W each", prefix="RN", tags="network")
    add(g, "Resistor network, 8 bussed", "Ic", "10k", "COM R1 R2 R3 R4 R5 R6 R7 R8", ["SIP-9"], "1/8 W each", prefix="RN", tags="network array pull-up")
    add(g, "Thermistor, NTC", "Thermistor", "10k B3950", "1 2", ["NTC disc D5 P5", "0603", "0805"], "Value is the resistance at 25 °C and the B constant", tags="temperature sensor", variant="R")
    add(g, "Light-dependent resistor", "Ldr", "GL5528", "1 2", ["LDR 5 mm"], "10–20 kΩ at 10 lux, 1 MΩ dark, 150 V, 100 mW", tags="ldr photoresistor light sensor")
    add(g, "Varistor", "Varistor", "275VAC", "1 2", ["Varistor 10D", "Varistor 7D", "Varistor 14D"], "Put a fuse in front of it", tags="mov surge protection")
    add(g, "Fuse, SMD", "Fuse", "1A", "1 2", ["1206", "0603", "0805"], "", tags="protection", variant="F")
    add(g, "Fuse, 5 × 20 mm in clips", "Fuse", "1A 250V", "1 2", ["Fuse clips 5x20"], "Fuse and clips are ordered separately", tags="protection glass holder")
    add(g, "Resettable fuse", "Fuse", "500mA", "1 2", ["1206", "0805", "1210", "1812", "PTC fuse radial P5.1"], "Value is the hold current; it trips at about twice that", tags="polyfuse ptc protection", variant="F")
    add(g, "Crystal", "Crystal", "16MHz", "1 2", [("Crystal 3225", "", "1 GND 2 GND"), ("Crystal 2016", "", "1 GND 2 GND"), "Crystal 5032-2", "HC-49/S", "HC-49/U"],
        "Load capacitors: 2 × (CL − stray), often 18–22 pF", source="standard", tags="quartz clock")
    add(g, "Crystal, 32.768 kHz", "Crystal", "32.768kHz", "1 2", ["Crystal 3215", "Crystal cylinder 2x6"], "CL 6–12.5 pF", source="standard", tags="watch rtc clock")
    add(g, "Ceramic resonator", "Ic", "16MHz", "1 GND 2", ["Resonator 3-pin P2.5"], "Load capacitors built in", prefix="Y", tags="clock")
    add(g, "Oscillator", "Ic", "25MHz", "EN GND OUT VCC", ["Oscillator 3225"], "1.8–3.3 V", prefix="Y", tags="clock xo")


# ------------------------------------------------------------------------------------------ diodes and LEDs
def _diodes():
    g = "Diodes"
    ka = "K A"
    for name, opts, rat, sp in (
            ("1N4148", [("SOD-123", "1N4148W"), ("SOD-323", "1N4148WS"), ("DO-35", "1N4148")], "100 V, 150 mA (300 mA DO-35), 4 ns", d_model(0.72, 0.01, 1.9, 0.6, 100, 2e-12)),
            ("1N4007", [("DO-41", "1N4007"), ("SMA", "M7")], "1000 V, 1 A", d_model(0.93, 1, 1.8, 0.04, 1000, 15e-12)),
            ("1N5408", [("DO-201AD", "1N5408")], "1000 V, 3 A", d_model(0.95, 3, 1.8, 0.02, 1000, 40e-12)),
            ("UF4007", [("DO-41", "UF4007")], "1000 V, 1 A, 75 ns", d_model(1.4, 1, 2.0, 0.15, 1000, 15e-12))):
        add(g, name, "Diode", name, ka, opts, rat, sp, tags="rectifier signal switching", limits=most(rat))
    for name, opts, rat, sp in (
            ("1N5819", [("DO-41", "1N5819"), ("SOD-123", "B5819W")], "40 V, 1 A", d_model(0.55, 1, 1.1, 0.06, 40, 110e-12)),
            ("1N5822", [("DO-201AD", "1N5822")], "40 V, 3 A", d_model(0.5, 3, 1.1, 0.03, 40, 190e-12)),
            ("SS14", [("SMA", "SS14")], "40 V, 1 A", d_model(0.5, 1, 1.1, 0.05, 40, 110e-12)),
            ("SS34", [("SMA", "SS34"), ("SMC", "SS34")], "40 V, 3 A", d_model(0.5, 3, 1.1, 0.03, 40, 180e-12)),
            ("SS54", [("SMC", "SS54"), ("SMA", "SS54")], "40 V, 5 A", d_model(0.55, 5, 1.1, 0.02, 40, 300e-12)),
            ("MBR1045", [("TO-220-2", "MBR1045")], "45 V, 10 A", d_model(0.57, 10, 1.1, 0.012, 45, 500e-12)),
            ("BAT54", [("SOT-23", "BAT54", "A NC K")], "30 V, 200 mA", d_model(0.4, 0.01, 1.1, 2.0, 30, 10e-12))):
        add(g, name, "Schottky", name, ka, opts, rat, sp, tags="schottky low drop", limits=most(rat))
    add(g, "Zener diode, 0.5 W", "Zener", "5V1", ka, [("SOD-123", "BZT52C5V1"), ("DO-35", "BZX55C5V1")], "0.5 W, 5 %; value is the Zener voltage", d_model(0.9, 0.01, 1.5, 1.0), tags="bzt52 bzx55 voltage reference", limits=(0, 0, 0.5))
    add(g, "Zener diode, 1 W", "Zener", "5V1", ka, [("DO-41", "1N4733A"), ("SMA", "SMAZ5V1")], "1 W; value is the Zener voltage (1N4728A 3V3 to 1N4764A 100 V)", d_model(1.0, 0.1, 1.5, 0.5), tags="1n47 voltage reference", limits=(0, 0, 1))
    add(g, "TVS diode, one way", "Tvs", "5V0", ka, [("SMA", "SMAJ5.0A"), ("SMB", "SMBJ5.0A"), ("SMC", "SMCJ5.0A"), ("DO-15", "P6KE6.8A"), ("DO-201AD", "1.5KE6.8A"), ("SOD-323", "PESD5V0S1BA")],
        "SMA 400 W, SMB 600 W, SMC 1500 W; value is the standing voltage", tags="esd surge protection transient")
    add(g, "USBLC6-2", "Ic", "USBLC6-2SC6", "IO1 GND IO2 IO2 VBUS IO1", [("SOT-23-6", "USBLC6-2SC6")], "USB data line ESD protection, 3.5 pF", prefix="D", tags="tvs esd usb")
    add(g, "BAV99", "Ic", "BAV99", "A1 K2 K1A2", [("SOT-23", "BAV99")], "Two diodes in series, 100 V, 200 mA", prefix="D", tags="dual clamp")
    add(g, "Bridge rectifier MB6S", "Bridge", "MB6S", "AC1 AC2 + -", [("MBS (TO-269AA)", "MB6S")], "600 V, 0.5 A", d_model(0.95, 0.4, 1.8, 0.1, 600), source="datasheet", tags="mb10s rectifier", limits=(600, 0.5, 0))
    g = "LEDs"
    for c, vf in (("Red", 1.9), ("Green", 2.9), ("Blue", 3.0), ("Yellow", 2.0), ("White", 3.0)):
        # chip LEDs share one 3D body, so only the round LEDs differ by colour
        add(g, f"LED, {c.lower()}", "Led", c, ka, ["0603", "0402", "0805", "1206", "LED 5mm", "LED 3mm"] + (["LED 10mm"] if c != "Yellow" else []),
            f"About {vf} V, 20 mA at most; pin 1 is the cathode", d_model(vf, 0.01, 2.5, 5), tags="light indicator", variant=c.lower(), limits=(0, 0.02, 0))
        for o in COMPONENTS[-1].options:
            if o.footprint[0].isdigit():
                o.variant = "LED"
    add(g, "LED, RGB common cathode", "Ic", "RGB", "R K G B", ["LED 5mm RGB"], "R 2 V, G and B 3 V, 20 mA each", prefix="D", tags="colour light")
    add(g, "LED, RGB 5050", "Ic", "RGB", "RK GK BK BA GA RA", ["LED 5050-6"], "R 2 V, G and B 3 V, 20 mA each; pin order differs by maker", prefix="D", tags="colour light")
    add(g, "WS2812B", "Ic", "WS2812B", "VDD DOUT VSS DIN", [("WS2812B 5050", "WS2812B")], "5 V, 60 mA at full white; 100 nF beside each", prefix="D", tags="neopixel addressable rgb led")
    add(g, "7-segment digit, common cathode", "Ic", "5161AS", "E D COM C DP B A COM F G", [("7-segment 0.56in", "5161AS")], "0.56 in, 2 V, 20 mA per segment", prefix="DS", tags="display")


# ------------------------------------------------------------------------------------------ transistors
def _transistors():
    g = "Transistors"
    for name, k, to92, sot, rat, beta, ft in (
            ("2N3904", "NPN", "E B C", "MMBT3904", "40 V, 200 mA", 200, 300e6), ("2N3906", "PNP", "E B C", "MMBT3906", "40 V, 200 mA", 200, 250e6),
            ("2N2222A", "NPN", "E B C", "MMBT2222A", "40 V, 600 mA", 200, 300e6), ("2N2907A", "PNP", "E B C", "MMBT2907A", "60 V, 600 mA", 200, 200e6),
            ("BC547B", "NPN", "C B E", "BC847B", "45 V, 100 mA", 290, 300e6), ("BC557B", "PNP", "C B E", "BC857B", "45 V, 100 mA", 290, 150e6),
            ("BC337-40", "NPN", "C B E", "BC817-40", "45 V, 500 mA", 400, 100e6), ("BC327-40", "PNP", "C B E", "BC807-40", "45 V, 500 mA", 400, 100e6),
            ("S8050", "NPN", "E B C", "S8050", "25 V, 500 mA", 200, 150e6), ("S8550", "PNP", "E B C", "S8550", "25 V, 500 mA", 200, 150e6),
            ("2N5551", "NPN", "E B C", "MMBT5551", "160 V, 600 mA", 150, 100e6), ("2N5401", "PNP", "E B C", "MMBT5401", "150 V, 600 mA", 150, 100e6)):
        mpn = {"2N2222A": "PN2222A", "2N2907A": "PN2907A"}.get(name, name)
        add(g, name, k.capitalize(), name, to92, [("SOT-23", sot, "B E C"), ("TO-92", mpn), ("TO-92 wide", mpn)], rat, q_model(k, beta, ft), tags=f"bjt bipolar {k.lower()} {sot}", limits=most(rat))
    for name, k, rat, beta in (("TIP31C", "NPN", "100 V, 3 A", 40), ("TIP32C", "PNP", "100 V, 3 A", 40), ("TIP41C", "NPN", "100 V, 6 A", 40), ("TIP42C", "PNP", "100 V, 6 A", 40)):
        add(g, name, k.capitalize(), name, "B C E", [("TO-220", name)], rat + "; the tab is the collector", q_model(k, beta, 3e6, 80e-12), tags=f"bjt power {k.lower()}", limits=most(rat))
    for name, k in (("TIP120", "NPN"), ("TIP122", "NPN"), ("TIP125", "PNP"), ("TIP127", "PNP")):
        v = 60 if name in ("TIP120", "TIP125") else 100
        add(g, name, k.capitalize(), name, "B C E", [("TO-220", name)], f"{v} V, 5 A Darlington, hFE 1000; the tab is the collector", tags=f"darlington power {k.lower()}")
    for name, k in (("BD139", "NPN"), ("BD140", "PNP")):
        add(g, name, k.capitalize(), name, "E C B", [("TO-126", name)], "80 V, 1.5 A", q_model(k, 100, 50e6, 20e-12), tags=f"bjt power {k.lower()}", limits=(80, 1.5, 0))
    for name, ch, opts, rat, vth, rds, vgs in (
            ("2N7002", "N", [("SOT-23", "2N7002"), ("TO-92", "2N7000", "S G D")], "60 V, 115 mA (200 mA 2N7000), 5 Ω", 2.1, 3.0, 10),
            ("BSS138", "N", [("SOT-23", "BSS138")], "50 V, 200 mA, 3.5 Ω; for level shifting", 1.3, 1.5, 4.5),
            ("AO3400A", "N", [("SOT-23", "AO3400A")], "30 V, 5.7 A, 27 mΩ at 10 V; logic level", 1.05, 0.024, 4.5),
            ("AO3401A", "P", [("SOT-23", "AO3401A")], "30 V, 4 A, 50 mΩ at 10 V; logic level", 0.9, 0.047, 4.5),
            ("SI2302", "N", [("SOT-23", "SI2302")], "20 V, 2.5 A, 60 mΩ; logic level", 0.8, 0.055, 4.5),
            ("SI2301", "P", [("SOT-23", "SI2301")], "20 V, 2.3 A, 110 mΩ; logic level", 0.8, 0.09, 4.5),
            ("IRLML6402", "P", [("SOT-23", "IRLML6402")], "20 V, 3.7 A, 65 mΩ; logic level", 0.55, 0.05, 4.5),
            ("BSS84", "P", [("SOT-23", "BSS84")], "50 V, 130 mA, 10 Ω", 1.6, 5.0, 5)):
        add(g, name, "Nmos" if ch == "N" else "Pmos", name, "G S D", opts, rat, m_model(ch, vth, rds, vgs), tags=f"mosfet {ch.lower()}-channel" + (" 2N7000" if name == "2N7002" else ""), limits=most(rat))
    for name, ch, opts, rat, vth, rds, vgs in (
            ("IRLZ44N", "N", ["TO-220"], "55 V, 47 A, 22 mΩ; logic level", 1.5, 0.022, 10), ("IRFZ44N", "N", ["TO-220"], "55 V, 49 A, 17.5 mΩ; needs 10 V on the gate", 3.0, 0.0175, 10),
            ("IRLB8721", "N", ["TO-220"], "30 V, 62 A, 8.7 mΩ; logic level", 1.8, 0.0065, 10), ("IRF3205", "N", ["TO-220"], "55 V, 110 A, 8 mΩ; needs 10 V on the gate", 3.0, 0.008, 10),
            ("IRF520N", "N", ["TO-220"], "100 V, 9.7 A, 200 mΩ; needs 10 V on the gate", 3.0, 0.2, 10), ("IRF540N", "N", ["TO-220"], "100 V, 33 A, 44 mΩ; needs 10 V on the gate", 3.0, 0.044, 10),
            ("IRF840", "N", ["TO-220"], "500 V, 8 A, 850 mΩ", 3.0, 0.85, 10), ("IRF9540N", "P", ["TO-220"], "100 V, 23 A, 117 mΩ; needs 10 V on the gate", 3.0, 0.117, 10),
            ("IRF4905", "P", ["TO-220"], "55 V, 74 A, 20 mΩ; needs 10 V on the gate", 3.0, 0.02, 10), ("AOD4184A", "N", ["TO-252"], "40 V, 50 A, 7 mΩ", 2.1, 0.007, 10),
            ("IRLR7843", "N", ["TO-252"], "30 V, 161 A, 3.3 mΩ; logic level", 1.9, 0.0033, 10)):
        add(g, name, "Nmos" if ch == "N" else "Pmos", name, "G D S", [(o, name) for o in opts], rat + "; the tab is the drain", m_model(ch, vth, rds, vgs), tags=f"mosfet power {ch.lower()}-channel", limits=most(rat))
    add(g, "N-MOSFET, PowerPAK SO-8", "Nmos", "NMOS", "S S S G D D D D D", ["PowerPAK SO-8"], "Usual pin order for 5 × 6 mm power MOSFETs", tags="mosfet power son 5x6")
    add(g, "J113", "Njf", "J113", "D S G", [("TO-92", "J113")], "35 V, 2 mA at least, 100 Ω; drain and source can be swapped", j_model("N", 1.5, 0.01), tags="jfet n-channel", limits=(35, 0, 0))
    add(g, "2N5457", "Njf", "2N5457", "D S G", [("TO-92", "2N5457")], "25 V, 1–5 mA", j_model("N", 1.8, 0.003), tags="jfet n-channel", limits=(25, 0, 0))
    add(g, "2N5460", "Pjf", "2N5460", "S D G", [("TO-92", "2N5460")], "40 V, 1–5 mA", j_model("P", 2.5, 0.003), source="datasheet", tags="jfet p-channel", limits=(40, 0, 0))
    add(g, "FGH40N60SMD", "Igbt", "FGH40N60SMD", "G C E", [("TO-247", "FGH40N60SMD")], "600 V, 40 A, 1.9 V, diode inside", tags="igbt power")
    add(g, "IKW25N120", "Igbt", "IKW25N120", "G C E", [("TO-247", "IKW25N120")], "1200 V, 25 A, diode inside", tags="igbt power")
    add(g, "BT151", "Scr", "BT151", "K A G", [("TO-220", "BT151-500R")], "500 V, 12 A RMS, 15 mA gate; the tab is the anode", tags="thyristor scr")
    add(g, "MCR100-6", "Scr", "MCR100-6", "K G A", [("TO-92", "MCR100-6")], "400 V, 0.8 A, 200 µA gate", tags="thyristor scr")
    add(g, "BT136", "Triac", "BT136-600E", "MT1 MT2 G", [("TO-220", "BT136-600E")], "600 V, 4 A, 10 mA gate; the tab is MT2", tags="triac mains")
    add(g, "BTA16", "Triac", "BTA16-600B", "MT1 MT2 G", [("TO-220", "BTA16-600BRG")], "600 V, 16 A, 50 mA gate; insulated tab", tags="triac mains")
    add(g, "MAC97A6", "Triac", "MAC97A6", "MT1 G MT2", [("TO-92", "MAC97A6")], "400 V, 0.6 A", tags="triac")
    g = "Optocouplers"
    add(g, "PC817", "Opto", "PC817", "A K E C", [("DIP-4", "PC817C"), ("Optocoupler DIP-4 SMD", "PC817C"), ("SOP-4 2.54", "LTV-357T")], "80 V (35 V some makers), 50 mA, 5 kV isolation", tags="ltv-817 el817 isolation")
    for name, pins, pk, rat in (
            ("4N35", "A K NC E C B", "DIP-6", "30 V transistor output"), ("6N137", "NC A K NC GND OUT EN VCC", "DIP-8", "10 Mbit/s logic output, 5 V"),
            ("6N138", "NC A K NC GND OUT B VCC", "DIP-8", "Darlington output"), ("MOC3021", "A K NC MT1 SUB MT2", "DIP-6", "400 V triac driver, random phase; leave SUB open"),
            ("MOC3041", "A K NC MT1 SUB MT2", "DIP-6", "400 V triac driver, zero crossing; leave SUB open"), ("TLP250", "NC A K NC GND OUT OUT VCC", "DIP-8", "1.5 A gate driver, 10–35 V"),
            ("LTV-847", "A1 K1 A2 K2 A3 K3 A4 K4 E4 C4 E3 C3 E2 C2 E1 C1", "DIP-16", "Four transistor outputs, 35 V")):
        add(g, name, "Ic", name, pins, [(pk, name)], rat, tags="isolation")


# ------------------------------------------------------------------------------------------ ICs
def _run(p, a, b):
    s = 1 if b >= a else -1
    return " ".join(f"{p}{i}" for i in range(a, b + s, s))


def ic(group, name, pins, options, ratings, tags="", value=None, kind="Ic"):
    add(group, name, kind, value or name, pins, options, ratings, tags=tags)


def _power_ics():
    g = "Regulators and power"
    for v in ("05", "09", "12"):
        ic(g, f"78{v} regulator", "IN GND OUT", [("TO-220", f"L78{v}CV"), ("TO-252", f"78M{v}"), ("TO-92", f"78L{v}", "OUT GND IN"), ("SOT-89", f"78L{v}", "OUT GND IN")],
           f"{int(v)} V; 1.5 A (78), 0.5 A (78M), 0.1 A (78L); needs 2 V more in than out", "linear 7805 lm7805 positive", f"78{v}", "Regulator")
    for v in ("05", "12"):
        ic(g, f"79{v} regulator", "GND IN OUT", [("TO-220", f"L79{v}CV")], f"−{int(v)} V, 1.5 A", "linear negative", f"79{v}", "Regulator")
    ic(g, "LM317", "GND OUT IN", [("TO-220", "LM317T"), ("SOT-223", "LM317MDCY", "GND OUT IN OUT")], "1.25–37 V adjustable, 1.5 A (0.5 A SOT-223); the GND pin is ADJ", "linear adjustable", kind="Regulator")
    ic(g, "LM337", "GND IN OUT", [("TO-220", "LM337T")], "−1.25 to −37 V adjustable, 1.5 A; the GND pin is ADJ", "linear negative adjustable", kind="Regulator")
    for v in ("3.3", "5.0", "ADJ"):
        ic(g, f"AMS1117-{v}", "GND OUT IN OUT", [("SOT-223", f"AMS1117-{v}"), ("TO-252", f"AMS1117-{v}", "GND OUT IN"), ("SOT-89", f"AMS1117-{v}", "GND OUT IN")],
           "1 A, 1.1 V dropout, 15 V in at most" + ("; the GND pin is ADJ" if v == "ADJ" else ""), "ldo linear lm1117 ld1117", kind="Regulator")
    ic(g, "MCP1700-3.3", "GND OUT IN", [("SOT-23", "MCP1700T-3302E/TT"), ("SOT-89", "MCP1700T-3302E/MB", "GND IN OUT"), ("TO-92", "MCP1700-3302E/TO", "GND IN OUT")],
       "3.3 V, 250 mA, 1.6 µA quiescent, 6 V in at most", "ldo low power battery", kind="Regulator")
    ic(g, "HT7333", "GND IN OUT", [("SOT-89", "HT7333-A"), ("TO-92", "HT7333-A")], "3.3 V, 250 mA, 12 V in at most", "ldo low power battery", kind="Regulator")
    ic(g, "XC6206-3.3", "GND OUT IN", [("SOT-23", "XC6206P332MR")], "3.3 V, 200 mA, 6 V in at most", "ldo low power", kind="Regulator")
    ic(g, "AP2112K-3.3", "VIN GND EN NC VOUT", [("SOT-23-5", "AP2112K-3.3TRG1")], "3.3 V, 600 mA, 6 V in at most", "ldo")
    ic(g, "LP2985-3.3", "VIN GND ON BYP VOUT", [("SOT-23-5", "LP2985-33DBVR")], "3.3 V, 150 mA, 16 V in at most", "ldo low noise")
    ic(g, "TL431", "REF A K", [("TO-92", "TL431ACLP")], "2.495 V shunt reference, 36 V, 100 mA", "voltage reference")
    ic(g, "LM2596", "VIN OUT GND FB ON/OFF", [("TO-263-5", "LM2596S-ADJ")], "Buck, 40 V in, 3 A, 150 kHz; low ON/OFF is on", "buck step-down switching dc-dc lm2576")
    ic(g, "MP1584", "SW EN COMP FB GND FREQ VIN BST GND", [("SOIC-8-EP", "MP1584EN")], "Buck, 28 V in, 3 A, 1.5 MHz", "buck step-down switching dc-dc")
    ic(g, "MP2307", "BS IN SW GND FB COMP EN SS GND", [("SOIC-8-EP", "MP2307DN")], "Synchronous buck, 23 V in, 3 A, 340 kHz", "buck step-down switching dc-dc")
    ic(g, "TPS54331", "BOOT VIN EN SS VSENSE COMP GND PH", [("SOIC-8", "TPS54331DR")], "Buck, 28 V in, 3 A, 570 kHz", "buck step-down switching dc-dc")
    ic(g, "MT3608", "SW GND FB EN IN NC", [("SOT-23-6", "MT3608")], "Boost, 2–24 V in, 28 V out, 2 A switch, 1.2 MHz", "boost step-up switching dc-dc")
    ic(g, "XL6009", "GND EN SW VIN FB", [("TO-263-5", "XL6009E1")], "Boost, 5–32 V in, 4 A switch, 400 kHz", "boost step-up switching dc-dc")
    ic(g, "MC34063A", "SWC SWE TC GND FB VCC IPK DRC", [("DIP-8", "MC34063AP1G"), ("SOIC-8", "MC34063ADR")], "Buck, boost or inverting, 3–40 V, 1.5 A switch", "buck boost switching dc-dc")
    ic(g, "ICL7660", "NC CAP+ GND CAP- VOUT LV OSC V+", [("DIP-8", "ICL7660CPAZ"), ("SOIC-8", "ICL7660CBAZ")], "Charge pump inverter, 1.5–10 V, 20 mA", "charge pump negative")
    ic(g, "TP4056", "TEMP PROG GND VCC BAT STDBY CHRG CE GND", [("SOIC-8-EP", "TP4056")], "1-cell Li-ion charger, 1 A, 4.2 V", "battery charger lithium")
    ic(g, "MCP73831", "STAT VSS VBAT VDD PROG", [("SOT-23-5", "MCP73831T-2ACI/OT")], "1-cell Li-ion charger, 500 mA, 4.2 V", "battery charger lithium")
    ic(g, "DW01A", "OD CS OC TD VCC GND", [("SOT-23-6", "DW01A")], "1-cell Li-ion protection", "battery protection lithium")


def _analog():
    g = "Analog"
    dual = "OUT1 IN1- IN1+ V- IN2+ IN2- OUT2 V+"
    quad = "OUT1 IN1- IN1+ V+ IN2+ IN2- OUT2 OUT3 IN3- IN3+ V- IN4+ IN4- OUT4"
    for n, a, b, r in (("LM358", "LM358DR", "LM358P", "Dual, 3–30 V, 0.7 MHz, output reaches ground"), ("TL072", "TL072CDR", "TL072CP", "Dual JFET input, ±15 V, 3 MHz"),
                       ("NE5532", "NE5532DR", "NE5532P", "Dual low noise, ±15 V, 10 MHz"), ("MCP6002", "MCP6002-I/SN", "MCP6002-I/P", "Dual rail-to-rail, 1.8–6 V, 1 MHz")):
        ic(g, n, dual, [("SOIC-8", a), ("DIP-8", b)], r, "op-amp opamp operational amplifier")
    for n, a, b, r in (("LM324", "LM324DR", "LM324N", "Quad, 3–32 V, 1.2 MHz"), ("TL074", "TL074CDR", "TL074CN", "Quad JFET input, ±15 V, 3 MHz"),
                       ("MCP6004", "MCP6004-I/SL", "MCP6004-I/P", "Quad rail-to-rail, 1.8–6 V, 1 MHz")):
        ic(g, n, quad, [("SOIC-14", a), ("DIP-14", b)], r, "op-amp opamp operational amplifier")
    ic(g, "TL071", "OFS1 IN- IN+ V- OFS2 OUT V+ NC", [("SOIC-8", "TL071CDR"), ("DIP-8", "TL071CP")], "Single JFET input, ±15 V, 3 MHz", "op-amp opamp")
    ic(g, "OP07", "TRIM1 IN- IN+ V- NC OUT V+ TRIM2", [("SOIC-8", "OP07CDR"), ("DIP-8", "OP07CP")], "Single, low offset (60 µV), ±15 V, 0.6 MHz", "op-amp opamp precision")
    ic(g, "MCP6001", "OUT VSS IN+ IN- VDD", [("SOT-23-5", "MCP6001T-I/OT")], "Single rail-to-rail, 1.8–6 V, 1 MHz", "op-amp opamp")
    ic(g, "LMV321", "IN+ V- IN- OUT V+", [("SOT-23-5", "LMV321IDBVR")], "Single, 2.7–5.5 V, 1 MHz", "op-amp opamp")
    ic(g, "INA128", "RG1 IN- IN+ V- REF OUT V+ RG2", [("SOIC-8", "INA128U"), ("DIP-8", "INA128P")], "Instrumentation amplifier, gain 1 + 50k/RG", "ad620 instrumentation amplifier")
    ic(g, "LM386", "GAIN1 IN- IN+ GND OUT VS BYP GAIN8", [("DIP-8", "LM386N-1"), ("SOIC-8", "LM386M-1")], "Audio amplifier, 4–12 V, 0.3 W into 8 Ω", "audio amplifier speaker")
    ic(g, "LM393", dual, [("SOIC-8", "LM393DR"), ("DIP-8", "LM393P")], "Dual comparator, 2–36 V, open-collector outputs", "comparator")
    ic(g, "LM339", "OUT2 OUT1 V+ IN1- IN1+ IN2- IN2+ IN3- IN3+ IN4- IN4+ GND OUT4 OUT3", [("SOIC-14", "LM339DR"), ("DIP-14", "LM339N")], "Quad comparator, 2–36 V, open-collector outputs", "comparator")
    ic(g, "LM311", "EMIT IN+ IN- V- BAL STRB OUT V+", [("SOIC-8", "LM311DR"), ("DIP-8", "LM311P")], "Fast comparator, 200 ns", "comparator")
    ic(g, "NE555", "GND TRIG OUT RESET CTRL THR DIS VCC", [("SOIC-8", "NE555DR"), ("DIP-8", "NE555P")], "Timer, 4.5–16 V, 200 mA output", "timer 555 tlc555 lmc555")
    ic(g, "NE556", "DIS1 THR1 CTRL1 RESET1 OUT1 TRIG1 GND TRIG2 OUT2 RESET2 CTRL2 THR2 DIS2 VCC", [("SOIC-14", "NE556DR"), ("DIP-14", "NE556N")], "Two 555 timers", "timer 555 dual")
    g = "Sensors"
    ic(g, "LM35", "VS OUT GND", [("TO-92", "LM35DZ")], "10 mV/°C, 4–30 V", "temperature sensor")
    ic(g, "TMP36", "VS OUT GND", [("TO-92", "TMP36GT9Z")], "10 mV/°C, 0.5 V at 0 °C, 2.7–5.5 V", "temperature sensor")
    ic(g, "DS18B20", "GND DQ VDD", [("TO-92", "DS18B20+")], "1-Wire, ±0.5 °C, 3–5.5 V, 4.7 kΩ pull-up", "temperature sensor 1-wire")
    ic(g, "INA219", "A1 A0 SDA SCL VS GND IN- IN+", [("SOIC-8", "INA219AIDR")], "Current and power over I2C, 26 V bus", "current sensor i2c")
    ic(g, "ACS712", "IP+ IP+ IP- IP- GND FILTER VIOUT VCC", [("SOIC-8", "ACS712ELCTR-20A-T")], "Hall current sensor, 5, 20 or 30 A, isolated", "current sensor hall")
    g = "Converters"
    ic(g, "ADS1115", "ADDR ALERT GND AIN0 AIN1 AIN2 AIN3 VDD SDA SCL", [("MSOP-10", "ADS1115IDGSR")], "16-bit ADC, 4 inputs, I2C, 860 samples/s", "adc analog i2c")
    ic(g, "MCP3008", _run("CH", 0, 7) + " DGND CS DIN DOUT CLK AGND VREF VDD", [("SOIC-16", "MCP3008-I/SL"), ("DIP-16", "MCP3008-I/P")], "10-bit ADC, 8 inputs, SPI, 200 ksamples/s", "adc analog spi")
    ic(g, "MCP3201", "VREF IN+ IN- VSS CS DOUT CLK VDD", [("SOIC-8", "MCP3201-CI/SN"), ("DIP-8", "MCP3201-CI/P")], "12-bit ADC, SPI, 100 ksamples/s", "adc analog spi")
    ic(g, "MCP4725", "VOUT VSS VDD SDA SCL A0", [("SOT-23-6", "MCP4725A0T-E/CH")], "12-bit DAC, I2C", "dac analog i2c")
    ic(g, "MCP4921", "VDD CS SCK SDI LDAC VREFA AVSS VOUTA", [("SOIC-8", "MCP4921-E/SN"), ("DIP-8", "MCP4921-E/P")], "12-bit DAC, SPI", "dac analog spi")
    ic(g, "HX711", "VSUP BASE AVDD VFB AGND VBG INA- INA+ INB- INB+ PD_SCK DOUT XO XI RATE DVDD", [("SOIC-16", "HX711")], "24-bit ADC for load cells, 10 or 80 samples/s", "adc load cell scale")
    ic(g, "MAX6675", "GND T- T+ VCC SCK CS SO NC", [("SOIC-8", "MAX6675ISA+")], "K thermocouple to SPI, 0–1024 °C, 5 V", "thermocouple temperature spi")
    ic(g, "MAX31855K", "GND T- T+ VCC SCK CS SO NC", [("SOIC-8", "MAX31855KASA+")], "K thermocouple to SPI, −200 to 1350 °C, 3.3 V", "thermocouple temperature spi")


def _logic():
    g = "Logic"
    q = "1A 1B 1Y 2A 2B 2Y GND 3Y 3A 3B 4Y 4A 4B VCC"
    inv = "1A 1Y 2A 2Y 3A 3Y GND 4Y 4A 5Y 5A 6Y 6A VCC"
    cd = "1A 1B 1Y 2Y 2A 2B GND 3A 3B 3Y 4Y 4A 4B VCC"
    sizes = {14: ("SOIC-14", "DIP-14", "TSSOP-14"), 16: ("SOIC-16", "DIP-16", "TSSOP-16"), 20: ("SOIC-20 wide", "DIP-20", "TSSOP-20")}

    def hc(n, pins, what, tags="", first="74HC"):
        name, k = first + n, len(pins.split())
        suf = ("D", "N", "PW") if first == "74HC" else ("BM", "BE", "BPW")
        ic(g, name, pins, [(pk, ("SN" if first == "74HC" else "") + name + s) for pk, s in zip(sizes[k], suf)], what + ("; 2–6 V" if first == "74HC" else "; 3–18 V"), f"logic {tags} 74hct{n}" if first == "74HC" else f"logic cmos {tags}")
    hc("00", q, "Four 2-input NAND gates", "nand gate")
    hc("02", "1Y 1A 1B 2Y 2A 2B GND 3A 3B 3Y 4A 4B 4Y VCC", "Four 2-input NOR gates", "nor gate")
    hc("04", inv, "Six inverters", "not inverter")
    hc("08", q, "Four 2-input AND gates", "and gate")
    hc("14", inv, "Six Schmitt-trigger inverters", "schmitt inverter")
    hc("32", q, "Four 2-input OR gates", "or gate")
    hc("86", q, "Four 2-input XOR gates", "xor gate")
    hc("74", "1CLR 1D 1CLK 1PRE 1Q 1NQ GND 2NQ 2Q 2PRE 2CLK 2D 2CLR VCC", "Two D flip-flops", "flip-flop")
    hc("125", "1OE 1A 1Y 2OE 2A 2Y GND 3Y 3A 3OE 4Y 4A 4OE VCC", "Four three-state buffers", "buffer level shifter")
    hc("138", "A B C G2A G2B G1 Y7 GND Y6 Y5 Y4 Y3 Y2 Y1 Y0 VCC", "3-to-8 decoder, outputs low", "decoder demux")
    hc("164", "A B QA QB QC QD GND CLK CLR QE QF QG QH VCC", "8-bit shift register, serial in", "shift register")
    hc("165", "SH/LD CLK E F G H NQH GND QH SER A B C D INH VCC", "8-bit shift register, parallel in", "shift register inputs")
    hc("595", "QB QC QD QE QF QG QH GND QHS SRCLR SRCLK RCLK OE SER QA VCC", "8-bit shift register with output latch", "shift register outputs")
    hc("245", "DIR A1 A2 A3 A4 A5 A6 A7 A8 GND B8 B7 B6 B5 B4 B3 B2 B1 OE VCC", "8-bit bus transceiver", "buffer level shifter")
    hc("573", "OE " + " ".join(f"{i}D" for i in range(1, 9)) + " GND LE " + " ".join(f"{i}Q" for i in range(8, 0, -1)) + " VCC", "8-bit latch", "latch")
    hc("4051", "Y4 Y6 COM Y7 Y5 INH VEE GND C B A Y3 Y0 Y1 Y2 VCC", "8-channel analog switch", "analog multiplexer mux cd4051")
    hc("4001", cd, "Four 2-input NOR gates", "nor gate", "CD")
    hc("4011", cd, "Four 2-input NAND gates", "nand gate", "CD")
    hc("4093", cd, "Four Schmitt-trigger NAND gates", "nand schmitt gate", "CD")
    hc("4013", "Q1 NQ1 CLK1 RST1 D1 SET1 GND SET2 D2 RST2 CLK2 NQ2 Q2 VCC", "Two D flip-flops", "flip-flop", "CD")
    hc("4017", "Q5 Q1 Q0 Q2 Q6 Q7 Q3 GND Q8 Q4 Q9 CO CKE CLK RST VCC", "Decade counter, 10 outputs", "counter", "CD")
    hc("4040", "Q12 Q6 Q5 Q7 Q4 Q3 Q2 GND Q1 CLK RST Q9 Q8 Q10 Q11 VCC", "12-bit binary counter", "counter divider", "CD")
    hc("4066", "IO1A IO1B IO2B IO2A CTL2 CTL3 GND IO3A IO3B IO4B IO4A CTL4 CTL1 VCC", "Four analog switches", "analog switch", "CD")
    ic(g, "74LVC1G08", "A B GND Y VCC", [("SOT-23-5", "SN74LVC1G08DBVR")], "One AND gate, 1.65–5.5 V", "logic and gate single")
    ic(g, "74LVC1G14", "NC A GND Y VCC", [("SOT-23-5", "SN74LVC1G14DBVR")], "One Schmitt-trigger inverter, 1.65–5.5 V", "logic inverter single")
    ic(g, "74AHCT1G125", "OE A GND Y VCC", [("SOT-23-5", "SN74AHCT1G125DBVR")], "One three-state buffer; takes 3.3 V in to 5 V out", "logic buffer level shifter neopixel")
    ic(g, "TXS0108E", "A1 VCCA A2 A3 A4 A5 A6 A7 A8 OE GND B8 B7 B6 B5 B4 B3 B2 VCCB B1", [("TSSOP-20", "TXS0108EPWR")], "8-bit level shifter, A 1.2–3.6 V, B 1.65–5.5 V; also open drain", "level shifter translator")
    ic(g, "TXB0104", "VCCA A1 A2 A3 A4 NC GND OE NC B4 B3 B2 B1 VCCB", [("TSSOP-14", "TXB0104PWR")], "4-bit level shifter, push-pull only", "level shifter translator")


def _drivers():
    g = "Drivers"
    ic(g, "IR2104", "VCC IN SD COM LO VS HO VB", [("SOIC-8", "IR2104STRPBF"), ("DIP-8", "IR2104PBF")], "Half-bridge gate driver, 600 V, 10–20 V supply", "gate driver mosfet")
    ic(g, "IR2101", "VCC HIN LIN COM LO VS HO VB", [("SOIC-8", "IR2101STRPBF"), ("DIP-8", "IR2101PBF")], "High and low side gate driver, 600 V", "gate driver mosfet")
    ic(g, "IR2110", "LO COM VCC NC VS VB HO NC VDD HIN SD LIN VSS NC", [("DIP-14", "IR2110PBF")], "High and low side gate driver, 500 V, 2 A", "gate driver mosfet")
    ic(g, "TC4427", "NC INA GND INB OUTB VDD OUTA NC", [("SOIC-8", "TC4427ACOA"), ("DIP-8", "TC4427ACPA")], "Two low-side gate drivers, 1.5 A, 4.5–18 V", "gate driver mosfet")
    ic(g, "L293D", "EN12 1A 1Y GND GND 2Y 2A VCC2 EN34 3A 3Y GND GND 4Y 4A VCC1", [("DIP-16", "L293DNE")], "Two H-bridges, 36 V, 0.6 A, diodes inside", "motor driver h-bridge dc stepper")
    ic(g, "L298N", "SENSEA OUT1 OUT2 VS IN1 ENA IN2 GND VSS IN3 ENB IN4 OUT3 OUT4 SENSEB", [("Multiwatt-15", "L298N")], "Two H-bridges, 46 V, 2 A; needs outside diodes", "motor driver h-bridge dc stepper")
    ic(g, "DRV8833", "nSLEEP AOUT1 AISEN AOUT2 BOUT2 BISEN BOUT1 nFAULT BIN1 BIN2 VCP VM GND VINT AIN2 AIN1 GND", [("TSSOP-16-EP", "DRV8833PWPR")], "Two H-bridges, 2.7–10.8 V, 1.5 A", "motor driver h-bridge dc stepper")
    ic(g, "DRV8871", "GND IN2 IN1 ILIM VM OUT1 PGND OUT2 GND", [("SOIC-8-EP", "DRV8871DDAR")], "H-bridge, 6.5–45 V, 3.6 A peak", "motor driver h-bridge dc")
    ic(g, "TB6612FNG", "AO1 AO1 PGND1 PGND1 AO2 AO2 BO2 BO2 PGND2 PGND2 BO1 BO1 VM2 VM3 PWMB BIN2 BIN1 GND STBY VCC AIN1 AIN2 PWMA VM1", [("SSOP-24 (5.6 mm)", "TB6612FNG")],
       "Two H-bridges, 15 V, 1.2 A", "motor driver h-bridge dc")
    ic(g, "DRV8825", "CP1 CP2 VCP VMA AOUT1 ISENA AOUT2 BOUT2 ISENB BOUT1 VMB AVREF BVREF GND V3P3OUT nRESET nSLEEP nFAULT DECAY DIR nENBL STEP NC MODE0 MODE1 MODE2 nHOME GND GND",
       [("TSSOP-28-EP", "DRV8825PWPR")], "Stepper driver, 8.2–45 V, 2.5 A, 1/32 step", "stepper motor driver")
    ic(g, "A4988", "OUT2B ENABLE GND CP1 CP2 VCP NC VREG MS1 MS2 MS3 RESET ROSC SLEEP VDD STEP REF GND DIR NC OUT1B VBB1 SENSE1 OUT1A NC OUT2A SENSE2 VBB2 GND",
       [("QFN-28 5x5", "A4988SETTR-T")], "Stepper driver, 8–35 V, 2 A, 1/16 step", "stepper motor driver")
    ic(g, "ULN2003A", _run("IN", 1, 7) + " GND COM " + _run("OUT", 7, 1), [("SOIC-16", "ULN2003ADR"), ("DIP-16", "ULN2003AN")], "Seven Darlington switches, 50 V, 500 mA, diodes inside", "relay driver darlington stepper")
    ic(g, "ULN2803A", _run("IN", 1, 8) + " GND COM " + _run("OUT", 8, 1), [("SOIC-18 wide", "ULN2803ADWR"), ("DIP-18", "ULN2803APG")], "Eight Darlington switches, 50 V, 500 mA, diodes inside", "relay driver darlington")
    ic(g, "MAX7219", "DIN DIG0 DIG4 GND DIG6 DIG2 DIG3 DIG7 GND DIG5 DIG1 LOAD CLK SEGA SEGF SEGB SEGG ISET VCC SEGC SEGE SEGDP SEGD DOUT", [("SOIC-24 wide", "MAX7219CWG+"), ("DIP-24", "MAX7219CNG+")],
       "8-digit LED driver, 5 V, SPI", "led display driver matrix 7-segment")
    ic(g, "PCA9685", _run("A", 0, 4) + " " + _run("LED", 0, 7) + " VSS " + _run("LED", 8, 15) + " OE A5 EXTCLK SCL SDA VDD", [("TSSOP-28", "PCA9685PW")], "16-channel 12-bit PWM, I2C", "led servo pwm driver i2c")


def _digital():
    g = "Memory and clocks"
    ic(g, "24LC256", "A0 A1 A2 VSS SDA SCL WP VCC", [("SOIC-8", "24LC256-I/SN"), ("DIP-8", "24LC256-I/P")], "256 kbit EEPROM, I2C, 2.5–5.5 V", "eeprom memory i2c at24c256 24c02")
    ic(g, "25LC256", "CS SO WP VSS SI SCK HOLD VCC", [("SOIC-8", "25LC256-I/SN"), ("DIP-8", "25LC256-I/P")], "256 kbit EEPROM, SPI, 2.5–5.5 V", "eeprom memory spi")
    ic(g, "W25Q128JV", "CS IO1 IO2 GND IO0 CLK IO3 VCC", [("SOIC-8 wide", "W25Q128JVSIQ")], "128 Mbit flash, SPI, 2.7–3.6 V", "flash memory spi w25q32 w25q64")
    ic(g, "DS1307", "X1 X2 VBAT GND SDA SCL SQW VCC", [("SOIC-8", "DS1307Z+"), ("DIP-8", "DS1307+")], "Real-time clock, I2C, 5 V, 32.768 kHz crystal", "rtc clock i2c")
    ic(g, "DS3231", "32KHZ VCC INT/SQW RST NC NC NC NC NC NC NC NC GND VBAT SDA SCL", [("SOIC-16 wide", "DS3231SN#")], "Real-time clock, crystal inside, ±2 ppm, I2C", "rtc clock i2c")
    ic(g, "PCF8563", "OSCI OSCO INT VSS SDA SCL CLKOUT VDD", [("SOIC-8", "PCF8563T"), ("DIP-8", "PCF8563P")], "Real-time clock, 0.25 µA, I2C", "rtc clock i2c")
    g = "Interface"
    ic(g, "MAX232", "C1+ VS+ C1- C2+ C2- VS- T2OUT R2IN R2OUT T2IN T1IN R1OUT R1IN T1OUT GND VCC", [("SOIC-16", "MAX232DR"), ("DIP-16", "MAX232N")], "RS-232, 5 V, two channels", "rs232 serial")
    ic(g, "MAX485", "RO RE DE DI GND A B VCC", [("SOIC-8", "MAX485ESA+"), ("DIP-8", "MAX485CPA+")], "RS-485, 5 V, 2.5 Mbit/s", "rs485 modbus serial sp3485")
    ic(g, "MCP2515", "TXCAN RXCAN CLKOUT TX0RTS TX1RTS TX2RTS OSC2 OSC1 VSS RX1BF RX0BF INT SCK SI SO CS RESET VDD", [("SOIC-18 wide", "MCP2515-I/SO"), ("DIP-18", "MCP2515-I/P")], "CAN controller, SPI, 1 Mbit/s", "can bus spi")
    ic(g, "MCP2551", "TXD VSS VDD RXD VREF CANL CANH RS", [("SOIC-8", "MCP2551-I/SN"), ("DIP-8", "MCP2551-I/P")], "CAN transceiver, 5 V", "can bus tja1050")
    ic(g, "SN65HVD230", "D GND VCC R VREF CANL CANH RS", [("SOIC-8", "SN65HVD230DR")], "CAN transceiver, 3.3 V", "can bus")
    ic(g, "CH340G", "GND TXD RXD V3 UD+ UD- XI XO CTS DSR RI DCD DTR RTS R232 VCC", [("SOIC-16", "CH340G")], "USB to serial, 12 MHz crystal", "usb uart serial")
    ic(g, "FT232RL", "TXD DTR RTS VCCIO RXD RI GND NC DSR DCD CTS CBUS4 CBUS2 CBUS3 USBDP USBDM 3V3OUT GND RESET VCC GND CBUS1 CBUS0 NC AGND TEST OSCI OSCO", [("SSOP-28", "FT232RL-REEL")], "USB to serial, no crystal", "usb uart serial ftdi")
    ic(g, "PCF8574", "A0 A1 A2 P0 P1 P2 P3 VSS P4 P5 P6 P7 INT SCL SDA VDD", [("SOIC-16 wide", "PCF8574T"), ("DIP-16", "PCF8574P")], "8-bit port expander, I2C", "io expander i2c lcd")
    ic(g, "MCP23017", _run("GPB", 0, 7) + " VDD VSS NC SCL SDA NC A0 A1 A2 RESET INTB INTA " + _run("GPA", 0, 7), [("SOIC-28 wide", "MCP23017-E/SO"), ("DIP-28", "MCP23017-E/SP"), ("SSOP-28", "MCP23017-E/SS")], "16-bit port expander, I2C", "io expander i2c")
    ic(g, "TCA9548A", "A0 A1 RESET SD0 SC0 SD1 SC1 SD2 SC2 SD3 SC3 GND SD4 SC4 SD5 SC5 SD6 SC6 SD7 SC7 A2 SCL SDA VCC", [("TSSOP-24", "TCA9548APWR")], "8-channel I2C switch", "i2c multiplexer mux")
    g = "Microcontrollers"
    ic(g, "ATmega328P", "PD3 PD4 GND VCC GND VCC PB6 PB7 PD5 PD6 PD7 PB0 PB1 PB2 PB3 PB4 PB5 AVCC ADC6 AREF GND ADC7 PC0 PC1 PC2 PC3 PC4 PC5 RESET PD0 PD1 PD2",
       [("TQFP-32", "ATMEGA328P-AU"), ("DIP-28", "ATMEGA328P-PU", "RESET PD0 PD1 PD2 PD3 PD4 VCC GND PB6 PB7 PD5 PD6 PD7 PB0 PB1 PB2 PB3 PB4 PB5 AVCC AREF GND PC0 PC1 PC2 PC3 PC4 PC5")],
       "8-bit, 32 KB flash, 1.8–5.5 V, 20 MHz (Arduino Uno)", "avr arduino uno mcu")
    ic(g, "ATmega2560", "PG5 " + _run("PE", 0, 7) + " VCC GND " + _run("PH", 0, 6) + " " + _run("PB", 0, 7) + " PH7 PG3 PG4 RESET VCC GND XTAL2 XTAL1 " + _run("PL", 0, 7) + " " + _run("PD", 0, 7)
       + " PG0 PG1 " + _run("PC", 0, 7) + " VCC GND " + _run("PJ", 0, 6) + " PG2 " + _run("PA", 7, 0) + " PJ7 VCC GND " + _run("PK", 7, 0) + " " + _run("PF", 7, 0) + " AREF GND AVCC",
       [("LQFP-100", "ATMEGA2560-16AU")], "8-bit, 256 KB flash, 4.5–5.5 V, 16 MHz (Arduino Mega)", "avr arduino mega mcu")
    ic(g, "ATmega32U4", "PE6 UVCC D- D+ UGND UCAP VBUS PB0 PB1 PB2 PB3 PB7 RESET VCC GND XTAL2 XTAL1 PD0 PD1 PD2 PD3 PD5 GND AVCC PD4 PD6 PD7 PB4 PB5 PB6 PC6 PC7 PE2 VCC GND PF7 PF6 PF5 PF4 PF1 PF0 AREF GND AVCC",
       [("LQFP-44", "ATMEGA32U4-AU")], "8-bit with USB, 32 KB flash (Arduino Leonardo)", "avr arduino leonardo micro usb mcu")
    ic(g, "ATtiny85", "PB5 PB3 PB4 GND PB0 PB1 PB2 VCC", [("SOIC-8 wide", "ATTINY85-20SU"), ("DIP-8", "ATTINY85-20PU")], "8-bit, 8 KB flash, 2.7–5.5 V", "avr mcu")
    ic(g, "ATtiny84A", "VCC PB0 PB1 PB3 PB2 PA7 PA6 PA5 PA4 PA3 PA2 PA1 PA0 GND", [("SOIC-14", "ATTINY84A-SSU"), ("DIP-14", "ATTINY84A-PU")], "8-bit, 8 KB flash, 1.8–5.5 V", "avr mcu")
    ic(g, "STM32F103C8", "VBAT PC13 PC14 PC15 PD0 PD1 NRST VSSA VDDA " + _run("PA", 0, 7) + " PB0 PB1 PB2 PB10 PB11 VSS VDD " + _run("PB", 12, 15) + " " + _run("PA", 8, 13) + " VSS VDD PA14 PA15 " + _run("PB", 3, 7)
       + " BOOT0 PB8 PB9 VSS VDD", [("LQFP-48", "STM32F103C8T6")], "32-bit Cortex-M3, 64 KB flash, 72 MHz, 3.3 V (Blue Pill)", "arm cortex blue pill mcu")
    ic(g, "STM32F030F4", "BOOT0 PF0 PF1 NRST VDDA " + _run("PA", 0, 7) + " PB1 VSS VDD PA9 PA10 PA13 PA14", [("TSSOP-20", "STM32F030F4P6")], "32-bit Cortex-M0, 16 KB flash, 48 MHz, 3.3 V", "arm cortex mcu")
    ic(g, "RP2040", "IOVDD " + _run("GPIO", 0, 7) + " IOVDD " + _run("GPIO", 8, 15) + " TESTEN XIN XOUT IOVDD DVDD SWCLK SWDIO RUN " + _run("GPIO", 16, 21) + " IOVDD " + _run("GPIO", 22, 29)
       + " IOVDD ADC_AVDD VREG_VIN VREG_VOUT USB_DM USB_DP USB_VDD IOVDD DVDD QSPI_SD3 QSPI_SCLK QSPI_SD0 QSPI_SD2 QSPI_SD1 QSPI_SS GND", [("QFN-56 7x7", "RP2040")],
       "Two Cortex-M0+, 133 MHz, 264 KB RAM, flash outside (Pico)", "arm cortex raspberry pi pico mcu")
    ic(g, "PIC16F877A", "MCLR RA0 RA1 RA2 RA3 RA4 RA5 RE0 RE1 RE2 VDD VSS OSC1 OSC2 RC0 RC1 RC2 RC3 RD0 RD1 RD2 RD3 RC4 RC5 RC6 RC7 RD4 RD5 RD6 RD7 VSS VDD " + _run("RB", 0, 7), [("DIP-40 wide", "PIC16F877A-I/P")],
       "8-bit, 14 KB flash, 5 V, 20 MHz", "microchip pic mcu")
    ic(g, "CH32V003F4", "PD4 PD5 PD6 PD7 PA1 PA2 VSS PD0 VDD " + _run("PC", 0, 7) + " PD1 PD2 PD3", [("TSSOP-20", "CH32V003F4P6")], "32-bit RISC-V, 16 KB flash, 48 MHz, 3.3–5 V", "wch riscv mcu")
    ic(g, "ESP32-WROOM-32E", "GND 3V3 EN SENSOR_VP SENSOR_VN IO34 IO35 IO32 IO33 IO25 IO26 IO27 IO14 IO12 GND IO13 NC NC NC NC NC NC IO15 IO2 IO0 IO4 IO16 IO17 IO5 IO18 IO19 NC IO21 RXD0 TXD0 IO22 IO23 GND GND",
       [("ESP32-WROOM-32", "ESP32-WROOM-32E-N4")], "Wi-Fi and Bluetooth, 3.3 V, supply of 500 mA or more", "esp32 espressif wifi module mcu")
    ic(g, "ESP32-S3-WROOM-1", "GND 3V3 EN IO4 IO5 IO6 IO7 IO15 IO16 IO17 IO18 IO8 IO19 IO20 IO3 IO46 IO9 IO10 IO11 IO12 IO13 IO14 IO21 IO47 IO48 IO45 IO0 IO35 IO36 IO37 IO38 IO39 IO40 IO41 IO42 RXD0 TXD0 IO2 IO1 GND GND",
       [("ESP32-S3-WROOM-1", "ESP32-S3-WROOM-1-N8")], "Wi-Fi and Bluetooth LE, USB, 3.3 V, supply of 500 mA or more", "esp32 espressif wifi module mcu usb")
    ic(g, "ESP-12F", "RST ADC EN GPIO16 GPIO14 GPIO12 GPIO13 VCC CS0 MISO GPIO9 GPIO10 MOSI SCLK GND GPIO15 GPIO2 GPIO0 GPIO4 GPIO5 RXD0 TXD0", [("ESP-12F", "ESP-12F")], "ESP8266 Wi-Fi, 3.3 V, 350 mA peaks",
       "esp8266 wifi module mcu")
    ic("Generic ICs", "IC, any package", [], [(n, "", {k: k for k in PACKAGES[n].nums()}) for n in PACKAGES if n.startswith(("SOIC", "DIP-", "TSSOP", "SSOP", "MSOP", "LQFP", "TQFP", "QFN", "SOT-23-", "TO-263-5"))],
       "Type the pin names yourself", "blank custom", "IC")


# ------------------------------------------------------------------------------------------ electromechanical
def _electromech():
    g = "Switches and relays"
    add(g, "Push button", "Switch", "Push", "1 2", [("Tactile 6x6 THT", "B3F-1000"), "Tactile 6x6 SMD", "Tactile 12x12 THT"], "12–24 V, 50 mA", source="datasheet", tags="tactile switch momentary sw", limits=(24, 0.05, 0))
    add(g, "Slide switch", "SwitchSpdt", "SPDT", "NC COM NO", [("Slide switch SS12D00", "SS12D00G4")], "30 V, 0.3 A", tags="spdt on-on", limits=(30, 0.3, 0))
    add(g, "Toggle switch", "SwitchSpdt", "SPDT", "NC COM NO", [("Toggle switch MTS-102", "MTS-102")], "125 VAC, 6 A", tags="spdt on-on lever", limits=(125, 6, 0))
    for n in (2, 4, 8):
        add(g, f"DIP switch, {n} way", "Ic", f"DIP x{n}", " ".join([f"{i}A" for i in range(1, n + 1)] + [f"{i}B" for i in range(n, 0, -1)]), [f"DIP switch {n}"], "24 V, 25 mA", prefix="SW", tags="setting")
    add(g, "Rotary encoder", "Ic", "EC11", {"A": "A", "C": "C", "B": "B", "S1": "S1", "S2": "S2", "MP": "LUG"}, [("Rotary encoder EC11", "EC11")], "Push switch between S1 and S2", prefix="SW", tags="knob")
    add(g, "Relay, 5 V SPDT", "Relay", "SRD-05VDC-SL-C", "COM COIL1 NO NC COIL2", [("Relay SRD", "SRD-05VDC-SL-C")], "Coil 5 V, 70 Ω; contacts 10 A 250 VAC; put a diode across the coil", tags="songle g5le power")
    add(g, "Relay, 12 V SPDT", "Relay", "SRD-12VDC-SL-C", "COM COIL1 NO NC COIL2", [("Relay SRD", "SRD-12VDC-SL-C")], "Coil 12 V, 400 Ω; contacts 10 A 250 VAC; put a diode across the coil", tags="songle g5le power")
    add(g, "Relay, signal DPDT", "Ic", "G5V-2-5VDC", {"1": "COIL1", "4": "COM1", "6": "NC1", "8": "NO1", "9": "NO2", "11": "NC2", "13": "COM2", "16": "COIL2"}, [("Relay DPDT signal", "G5V-2 DC5")], "Coil 5 V; contacts 2 A 30 VDC", prefix="K", tags="hfd27 signal")
    add(g, "Buzzer, active", "Buzzer", "5V", "1 2", ["Buzzer 12mm"], "Sounds when powered, about 30 mA; pin 1 is +", tags="beeper sounder")
    g = "Connectors"

    def conn(name, prefix, mpn=None, ratings="", tags=""):
        opts = []
        for n in PACKAGES:
            if n.startswith(prefix[0]) and n.endswith(prefix[1]):
                nums = PACKAGES[n].nums()
                k = len([x for x in nums if x.isdigit()])
                opts.append((n, mpn(k) if mpn else "", {x: "MOUNT" if x == "MP" else x for x in nums}))
        add(g, name, "Connector", "", [], opts, ratings, tags=tags)
    conn("Pin header, 1 row", ("Header 1x", " 2.54"), None, "2.54 mm, 3 A", "male dupont conn")
    conn("Pin header, 2 rows", ("Header 2x", " 2.54"), None, "2.54 mm, 3 A; odd pins on the left", "male dupont conn")
    conn("Socket header, 1 row", ("Socket 1x", " 2.54"), None, "2.54 mm, 3 A", "female")
    conn("Socket header, 2 rows", ("Socket 2x", " 2.54"), None, "2.54 mm, 3 A; odd pins on the left", "female")
    conn("Pin header, 2.0 mm", ("Header 1x", " 2.0"), None, "2.0 mm, 2 A", "male")
    conn("Pin header, 1.27 mm", ("Header 2x", " 1.27"), None, "1.27 mm, 1 A", "swd jtag debug")
    conn("Box header, IDC", ("IDC", ""), None, "2.54 mm, for ribbon cable", "ribbon shrouded")
    conn("JST XH", ("JST XH", ""), lambda k: f"B{k}B-XH-A" if k > 1 else "", "2.5 mm, 3 A", "battery balance wire")
    conn("JST PH", ("JST PH", ""), lambda k: f"B{k}B-PH-K-S", "2.0 mm, 2 A", "battery lipo wire")
    conn("JST VH", ("JST VH", ""), lambda k: f"B{k}P-VH", "3.96 mm, 10 A", "power wire")
    conn("JST SH, side entry", ("JST SH", ""), lambda k: f"SM{k:02d}B-SRSS-TB", "1.0 mm, 1 A", "qwiic stemma qt smd wire")
    conn("JST GH, side entry", ("JST GH", ""), lambda k: f"SM{k:02d}B-GHS-TB", "1.25 mm, 1 A, locking", "drone pixhawk smd wire")
    conn("Molex KK 254", ("Molex KK", ""), lambda k: f"22-27-2{k:02d}1", "2.54 mm, 4 A, locking", "fan wire")
    conn("Screw terminal, 5.08 mm", ("Screw terminal", " 5.08"), None, "300 V, 10–15 A", "terminal block wire")
    conn("Screw terminal, 5.0 mm", ("Screw terminal", " 5"), None, "300 V, 10–15 A", "terminal block wire")
    conn("Screw terminal, 3.5 mm", ("Screw terminal", " 3.5"), None, "150–300 V, 8 A", "terminal block wire")
    conn("Screw terminal, 2.54 mm", ("Screw terminal", " 2.54"), None, "150 V, 6 A", "terminal block wire")
    add(g, "USB-C receptacle", "Connector", "USB-C", {"A1": "GND", "A4": "VBUS", "B8": "SBU2", "A5": "CC1", "B7": "D-2", "A6": "D+1", "A7": "D-1", "B6": "D+2", "A8": "SBU1", "B5": "CC2", "B4": "VBUS2", "B1": "GND2", "SH": "SHIELD"},
        ["USB-C 16P"], "USB 2.0, 5 V 3 A; 5.1 kΩ from CC1 and from CC2 to GND; join both D+ and both D−", tags="usb type-c power")
    add(g, "Micro-USB receptacle", "Connector", "Micro-USB", {"1": "VBUS", "2": "D-", "3": "D+", "4": "ID", "5": "GND", "SH": "SHIELD"}, ["Micro-USB B"], "5 V, 1.8 A", tags="usb")
    add(g, "USB-A receptacle", "Connector", "USB-A", {"1": "VBUS", "2": "D-", "3": "D+", "4": "GND", "SH": "SHIELD"}, ["USB-A"], "5 V, 1.5 A", tags="usb host")
    add(g, "USB-B receptacle", "Connector", "USB-B", {"1": "VBUS", "2": "D-", "3": "D+", "4": "GND", "SH": "SHIELD"}, ["USB-B"], "5 V, 1.5 A", tags="usb printer")
    add(g, "DC jack", "Connector", "5.5x2.1", "TIP SLEEVE SWITCH", [("DC jack 5.5x2.1", "DC-005")], "24 V, 2–5 A; SWITCH joins SLEEVE with no plug in", tags="barrel power supply")
    add(g, "XT30", "Connector", "XT30", "- +", [("XT30 vertical", "XT30PB")], "15 A", tags="battery power lipo")
    add(g, "XT60", "Connector", "XT60", "- +", [("XT60 vertical", "XT60PB")], "30 A", tags="battery power lipo")
    add(g, "Test point", "TestPoint", "TP", "1", ["Test pad 1.5 mm", "Test pad 1 mm", "Test pad 2 mm", "Test point loop"], "", source="standard", tags="probe pad")
    add(g, "Mounting hole", "Connector", "", "1", ["Mounting hole M3", "Mounting hole M2", "Mounting hole M2.5", "Mounting hole M4"], "Plated, with a copper ring", prefix="H", source="standard", tags="screw m3")
    g = "Power symbols"
    add(g, "GND", "Ground", "GND", [], [])
    for v in ("+3V3", "+5V", "+12V", "VBAT", "VCC", "-12V"):
        add(g, v, "Power", v, [], [])
    g = "Simulation sources"
    how = "Only for the simulation: not on the board or in the BOM. "
    add(g, "Voltage source", "Source", "5V", [], [], how + "Examples: 5V, 12V 50Hz (sine, peak voltage), 12Vrms 50Hz, 5V 1kHz 50% (pulse, time high); +2.5V at the end shifts it", tags="battery supply dc ac sine pulse signal generator")
    add(g, "Current source", "Source", "10mA", [], [], how + "The current comes out at +. Examples: 10mA, 1mA 1kHz (sine), 20mA 100Hz 50% (pulse)", prefix="I", tags="dc ac sine pulse")


for _fn in (_passives, _diodes, _transistors, _power_ics, _analog, _logic, _drivers, _digital, _electromech):
    _fn()
