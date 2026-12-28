"""Electronic packages: one description gives the PCB footprint and the 3D body.

A `Package` holds the pads (number, position, size, drill), the body and the silkscreen, seen from
the top with y up; the 3D models are drawn from the same pads, so pin 1 of the model stands on pad 1.
The origin is the centre of the courtyard. Dimensions are nominal: `source` is "standard" where the
body and pitch are a JEDEC, EIA or IEC size, "datasheet" where they come from the named maker's
drawing, else "typical" (check the maker's drawing before ordering a board).

`components.py` lists the parts that use these packages; `ecad_export.py` writes both for the PCB
panel. Drawn from package standards and maker dimensions, not from another tool's library.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .build import Part

P = 2.54


@dataclass
class Pad:
    num: str
    x: float
    y: float
    w: float
    h: float
    round: bool = False
    drill: float = 0.0
    slot: float = 0.0        # a slot: how much longer than wide the hole is, along the pad's long side

    def box(self):
        return self.x - self.w / 2, self.y - self.h / 2, self.x + self.w / 2, self.y + self.h / 2


@dataclass
class Package:
    name: str
    pads: list[Pad]
    body: tuple              # (x0, y0, x1, y1)
    height: float
    source: str = "standard"
    half: tuple | None = None
    silk: list = field(default_factory=list)      # [(x0, y0, x1, y1), ...]
    models: dict = field(default_factory=dict)    # variant -> Part
    mount: str = "SMD"

    def nums(self):
        return list(dict.fromkeys(p.num for p in self.pads))


PACKAGES: dict[str, Package] = {}


def _finish(pk: Package, marks=(), keep_origin=False):
    """Centre the courtyard on the origin, draw the silkscreen clear of the pads, register."""
    x0 = min([pk.body[0]] + [p.box()[0] for p in pk.pads]) - 0.25
    y0 = min([pk.body[1]] + [p.box()[1] for p in pk.pads]) - 0.25
    x1 = max([pk.body[2]] + [p.box()[2] for p in pk.pads]) + 0.25
    y1 = max([pk.body[3]] + [p.box()[3] for p in pk.pads]) + 0.25
    if keep_origin or pk.half:
        cx = cy = 0.0
        pk.half = pk.half or (max(-x0, x1), max(-y0, y1))
    else:
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        pk.half = ((x1 - x0) / 2, (y1 - y0) / 2)
    for p in pk.pads:
        p.x, p.y = round(p.x - cx, 3), round(p.y - cy, 3)
    pk.body = (pk.body[0] - cx, pk.body[1] - cy, pk.body[2] - cx, pk.body[3] - cy)
    pk.half = (round(pk.half[0], 3), round(pk.half[1], 3))
    lines = []
    if pk.height > 0:
        bx0, by0, bx1, by1 = pk.body[0] - 0.12, pk.body[1] - 0.12, pk.body[2] + 0.12, pk.body[3] + 0.12
        lines = [(bx0, by1, bx1, by1), (bx1, by1, bx1, by0), (bx1, by0, bx0, by0), (bx0, by0, bx0, by1)]
    lines += [(a - cx, b - cy, c - cx, d - cy) for a, b, c, d in marks]
    for ln in lines:
        pk.silk += _clip(ln, pk.pads)
    if pk.name in PACKAGES:
        raise ValueError(f"package {pk.name} twice")
    PACKAGES[pk.name] = pk
    return pk


def _clip(ln, pads, gap=0.2):
    """The runs of a horizontal or vertical silkscreen line that stay `gap` clear of every pad
    (measured from the line's 0.15 mm wide edge)."""
    x0, y0, x1, y1 = ln
    horiz = abs(y1 - y0) < 1e-9
    a, b = sorted((x0, x1)) if horiz else sorted((y0, y1))
    across = y0 if horiz else x0
    g = gap + 0.075
    runs = [(a, b)]
    for p in pads:
        px0, py0, px1, py1 = p.box()
        lo, hi, clo, chi = (px0, px1, py0, py1) if horiz else (py0, py1, px0, px1)
        if not (clo - g < across < chi + g):
            continue
        out = []
        for r0, r1 in runs:
            if r1 <= lo - g or r0 >= hi + g:
                out.append((r0, r1))
                continue
            if r0 < lo - g:
                out.append((r0, lo - g))
            if r1 > hi + g:
                out.append((hi + g, r1))
        runs = out
    r3 = lambda v: round(v, 3)
    return [(r3(r0), r3(across), r3(r1), r3(across)) if horiz else (r3(across), r3(r0), r3(across), r3(r1))
            for r0, r1 in runs if r1 - r0 >= 0.2]


# ------------------------------------------------------------------------------------------ 3D models
class Model:
    """A 3D part drawn over a package's pads."""

    def __init__(self, pk: Package, name, category, family, desc, tags, variant=""):
        self.pk = pk
        self.p = Part(name, category, family, desc, pk.source, "through-hole" if pk.mount == "THT" else "SMD", tags)
        self.p.footprint = pk.name
        self.p.pin_source = "numbers as on the PCB footprint; pin 1 at the marked corner, seen from the top"
        self.done = {}
        pk.models[variant] = self.p

    def _pin_name(self, pad):
        k = self.done[pad.num] = self.done.get(pad.num, 0) + 1
        if k == 1:
            self.p.pinout.append({"group": "PINS", "num": int(pad.num) if pad.num.isdigit() else pad.num, "name": pad.num,
                                  "at": [pad.x, pad.y, 0.0], "kind": "lead"})
        return f"Pin {pad.num}" + (f" ({k})" if k > 1 else "")

    def gull(self, thick=0.2, lead_w=None, z=0.6, color="tin"):
        """Gull-wing leads: a foot on each pad and a riser at the body."""
        x0, y0, x1, y1 = self.pk.body
        for q in self.pk.pads:
            side_x = min(abs(q.x - x0), abs(q.x - x1)) if (q.x < x0 or q.x > x1) else 1e9
            side_y = min(abs(q.y - y0), abs(q.y - y1)) if (q.y < y0 or q.y > y1) else 1e9
            n = self._pin_name(q)
            if side_x == 1e9 and side_y == 1e9:           # exposed pad, tab under the body
                self.p.box(q.w * 0.95, q.h * 0.95, 0.1, (q.x - q.w * 0.475, q.y - q.h * 0.475, 0), color, n)
                continue
            if side_x <= side_y:
                w = lead_w or q.h * 0.72
                toe = q.x + math.copysign(q.w * 0.22, q.x)
                edge = x0 if q.x < 0 else x1
                lo, hi = sorted((toe, edge))
                self.p.box(hi - lo, w, thick, (lo, q.y - w / 2, 0), color, n)
                self.p.box(thick, w, z, (edge - (thick if q.x < 0 else 0), q.y - w / 2, thick), color, f"Lead {n[4:]}")
            else:
                w = lead_w or q.w * 0.72
                toe = q.y + math.copysign(q.h * 0.22, q.y)
                edge = y0 if q.y < 0 else y1
                lo, hi = sorted((toe, edge))
                self.p.box(w, hi - lo, thick, (q.x - w / 2, lo, 0), color, n)
                self.p.box(w, thick, z, (q.x - w / 2, edge - (thick if q.y < 0 else 0), thick), color, f"Lead {n[4:]}")

    def flat(self, thick=0.1, shrink=0.9, color="tin"):
        """Flat terminals on the underside."""
        x0, y0, x1, y1 = self.pk.body
        for q in self.pk.pads:
            a, b, c, d = q.box()
            a, c = max(a, x0 - 0.02), min(c, x1 + 0.02)
            b, d = max(b, y0 - 0.02), min(d, y1 + 0.02)
            if c - a < 0.05 or d - b < 0.05:
                continue
            w, h = (c - a) * (shrink if c - a > d - b else 1), (d - b) * (shrink if d - b >= c - a else 1)
            self.p.box(w, h, thick, ((a + c) / 2 - w / 2, (b + d) / 2 - h / 2, 0), color, self._pin_name(q))

    def pins(self, top=1.0, below=3.0, size=None, color="tin", square=False):
        """Through-hole leads, standing in the drilled pads."""
        for q in self.pk.pads:
            if not q.drill:
                self.p.box(q.w * 0.9, q.h * 0.9, 0.2, (q.x - q.w * 0.45, q.y - q.h * 0.45, 0), color, self._pin_name(q))
                continue
            d = size or max(0.4, round(q.drill - 0.3, 2))
            n = self._pin_name(q)
            if q.slot:
                a, b = (d + q.slot, d * 0.6) if q.w >= q.h else (d * 0.6, d + q.slot)
                self.p.box(a, b, top + below, (q.x - a / 2, q.y - b / 2, -below), color, n)
            elif square:
                self.p.box(d, d, top + below, (q.x - d / 2, q.y - d / 2, -below), color, n)
            else:
                self.p.cyl(d, top + below, (q.x, q.y, -below), "Z", color, n)

    def block(self, z0=0.0, h=None, color="black", name="Body", inset=0.0):
        x0, y0, x1, y1 = self.pk.body
        self.p.box(x1 - x0 - 2 * inset, y1 - y0 - 2 * inset, h or self.pk.height - z0, (x0 + inset, y0 + inset, z0), color, name)

    def dot(self, z, d=0.6, at=None):
        x0, y0, x1, y1 = self.pk.body
        x, y = at or (x0 + min(1.0, (x1 - x0) * 0.25), y1 - min(1.0, (y1 - y0) * 0.25))
        self.p.cyl(d, 0.02, (x, y, z), "Z", "grey", "Pin 1 mark")


IC, PAS, CON, SW, LED = "ICs and packages", "Passives", "Connectors", "Switches and controls", "LEDs"


# ------------------------------------------------------------------------------------------ chips
CHIPS = {  # code: (L, W, H, pad pitch, pad w, pad h)
    "0201": (0.6, 0.3, 0.23, 0.64, 0.35, 0.4), "0402": (1.0, 0.5, 0.35, 1.0, 0.6, 0.6), "0603": (1.6, 0.8, 0.45, 1.6, 0.9, 0.95),
    "0805": (2.0, 1.25, 0.5, 1.9, 1.0, 1.45), "1206": (3.2, 1.6, 0.55, 2.9, 1.15, 1.8), "1210": (3.2, 2.5, 0.55, 2.9, 1.15, 2.7),
    "1812": (4.5, 3.2, 0.6, 4.2, 1.3, 3.4), "2010": (5.0, 2.5, 0.6, 4.7, 1.3, 2.7), "2512": (6.35, 3.2, 0.6, 6.0, 1.45, 3.4),
}


def _chips():
    for code, (L, W, H, pitch, pw, ph) in CHIPS.items():
        pk = _finish(Package(code, [Pad("1", -pitch / 2, 0, pw, ph), Pad("2", pitch / 2, 0, pw, ph)], (-L / 2, -W / 2, L / 2, W / 2), H * 1.6),
                     marks=[(-0.2, ph / 2 + 0.28, 0.2, ph / 2 + 0.28), (-0.2, -ph / 2 - 0.28, 0.2, -ph / 2 - 0.28)])
        for v, label, color, hf in (("R", "resistor", "black", 1.0), ("C", "capacitor", "ceramic", 1.6), ("L", "inductor", "dark", 1.5),
                                    ("F", "fuse", "white", 1.2)):
            if v in "LF" and code in ("0201", "2010", "2512"):
                continue
            m = Model(pk, f"Chip {label} {code}", PAS, "chip", f"SMD {label}, EIA {code} ({L} × {W} mm).", f"smd chip {label} {code}", v)
            m.p.box(L * 0.7, W, H * hf, (-L * 0.35, -W / 2, 0), color, "Body")
            for q in pk.pads:
                m.p.box(L * 0.15, W, H * hf, (-L / 2 if q.x < 0 else L * 0.35, -W / 2, 0), "tin", m._pin_name(q))
        if code in ("0402", "0603", "0805", "1206"):
            m = Model(pk, f"LED SMD {code}", LED, "SMD LEDs", f"Chip LED {code}; pad 1 is the cathode (marked end).", f"led smd {code}", "LED")
            m.p.box(L * 0.7, W, H, (-L * 0.35, -W / 2, 0), "white", "Body")
            m.p.box(L * 0.55, W * 0.8, H * 0.6, (-L * 0.275, -W * 0.4, H), "led_yellow", "Lens")
            m.p.box(L * 0.08, W * 0.8, 0.02, (-L * 0.35, -W * 0.4, H), "green", "Cathode mark")
            for q in pk.pads:
                m.p.box(L * 0.15, W, H, (-L / 2 if q.x < 0 else L * 0.35, -W / 2, 0), "gold", m._pin_name(q))


def _two(name, label, L, W, H, pitch, pw, ph, cat, fam, desc, tags, color="black", lead="gull", band=True, over=None, old_half=None,
         source="standard", variant="", polar=True, lib=True):
    """A two-terminal SMD part, pad 1 (cathode or +) on the left."""
    marks = [(-pitch / 2 - pw / 2 - 0.3, ph / 2, -pitch / 2 - pw / 2 - 0.3, -ph / 2)] if polar else []
    pk = _finish(Package(name, [Pad("1", -pitch / 2, 0, pw, ph), Pad("2", pitch / 2, 0, pw, ph)], (-L / 2, -W / 2, L / 2, W / 2), H, source), marks)
    m = Model(pk, label, cat, fam, desc, tags, variant)
    if lead == "gull":
        m.gull(0.15, z=H * 0.4)
        m.block(0.05, H - 0.05, color)
    else:
        m.flat(0.15)
        m.block(0.1, H - 0.1, color)
    if band and polar:
        m.p.box(L * 0.12, W, 0.03, (-L / 2 + L * 0.1, -W / 2, H), "grey", "Pin 1 band")
    return pk


def _smd_two():
    _two("SOD-123", "SOD-123 package", 2.7, 1.6, 1.1, 3.3, 0.9, 1.2, IC, "small packages", "SMD diode; pad 1 is the cathode (band).", "sod-123 diode")
    _two("SOD-323", "SOD-323 package", 1.7, 1.25, 0.95, 2.2, 0.6, 0.6, IC, "small packages", "SMD diode; pad 1 is the cathode (band).", "sod-323 diode")
    _two("SMA", "SMA (DO-214AC) package", 4.3, 2.6, 2.1, 4.0, 1.5, 2.0, IC, "small packages", "SMD diode; pad 1 is the cathode (band).", "sma do-214ac diode")
    _two("SMB", "SMB (DO-214AA) package", 4.3, 3.6, 2.2, 4.3, 2.4, 2.3, IC, "small packages", "SMD diode; pad 1 is the cathode (band).", "smb do-214aa diode")
    _two("SMC", "SMC (DO-214AB) package", 6.9, 5.9, 2.2, 6.8, 2.5, 3.3, IC, "small packages", "SMD diode; pad 1 is the cathode (band).", "smc do-214ab diode")
    for n, code, L, W, H, pitch, pw, ph in (("A", "3216-18", 3.2, 1.6, 1.6, 2.7, 1.3, 1.4), ("B", "3528-21", 3.5, 2.8, 1.9, 3.0, 1.4, 2.4),
                                            ("C", "6032-28", 6.0, 3.2, 2.5, 5.0, 2.2, 2.4), ("D", "7343-31", 7.3, 4.3, 2.8, 6.2, 2.4, 2.6)):
        _two(f"Tantalum {n}", f"Tantalum capacitor case {n} ({code})", L, W, H, pitch, pw, ph, PAS, "tantalum",
             f"Moulded tantalum capacitor, EIA {code}; pad 1 is + (marked end).", f"capacitor tantalum {code} case {n.lower()}", "yellow", "flat")
    for s, h in ((3, 1.5), (4, 2), (5, 3), (6, 3), (8, 4), (10, 5), (12, 6)):
        pw, ph = round(0.3 * s, 2), round(0.85 * s, 2)
        _two(f"Power inductor {s}x{s}", f"Power inductor SMD {s} × {s} × {h} mm", s, s, h, s - pw + 0.4, pw, ph, PAS, "inductors",
             "Shielded SMD power inductor.", "inductor smd shielded power", "dark", "flat", source="typical", polar=False)
    _two("Inductor 1210", "Wound inductor 1210", 3.2, 2.5, 2.0, 3.0, 1.4, 2.6, PAS, "inductors", "SMD wire-wound inductor, 3.2 × 2.5 mm.",
         "inductor smd 1210 wound", "dark", "flat", polar=False)
    _two("Crystal 5032-2", "Crystal SMD 5032 (2 pads)", 5.0, 3.2, 1.2, 3.8, 1.9, 2.4, PAS, "crystals", "SMD crystal, 5.0 × 3.2 mm, two pads.",
         "crystal smd 5032", "metal", "flat", polar=False)
    _two("Crystal 3215", "Crystal SMD 3215 (32.768 kHz)", 3.2, 1.5, 0.9, 2.5, 1.0, 1.8, PAS, "crystals", "SMD watch crystal, 3.2 × 1.5 mm.",
         "crystal smd 32khz rtc", "metal", "flat", polar=False)
    # V-chip electrolytics: (D, H, pad pitch, pad w, pad h)
    for d, h, pitch, pw, ph, nm in ((4, 5.4, 3.6, 2.6, 1.6, None), (5, 5.4, 4.4, 3.0, 1.6, None), (6.3, 5.4, 4.9, 2.2, 1.6, "Electrolytic 6.3x5.4"),
                                    (8, 10.5, 6.5, 3.5, 2.5, None), (10, 10.5, 8.0, 4.0, 2.5, None)):
        b = d + 0.3
        pk = _finish(Package(nm or f"Electrolytic {d:g}x{h:g}", [Pad("1", -pitch / 2, 0, pw, ph), Pad("2", pitch / 2, 0, pw, ph)],
                             (-b / 2, -b / 2, b / 2, b / 2), h), marks=[(-b / 2 - 0.7, b / 2 - 0.4, -b / 2 - 0.1, b / 2 - 0.4)])
        m = Model(pk, f"Electrolytic capacitor SMD Ø{d:g} × {h:g} mm", PAS, "electrolytic", "SMD aluminium electrolytic (V-chip); pad 1 is +.",
                  "capacitor electrolytic smd")
        m.flat(0.1)
        m.p.box(b, b, 0.6, (-b / 2, -b / 2, 0.1), "black", "Base")
        m.p.cyl(d, h - 0.7, (0, 0, 0.7), "Z", "metal", "Can")
        m.p.box(d * 0.25, d * 0.6, 0.03, (d * 0.18, -d * 0.3, h), "black", "Minus mark")


# ------------------------------------------------------------------------------------------ rows of leads
def dual(name, n, pitch, row, pw, ph, bw, bl, h, label, fam, desc, tags, ep=None, drill=0.0, source="standard", skip=(), nums=None, dot=True,
         cat=IC, half=None, color="black", ep_num=None, build=None):
    """Two rows of pins along y, numbered anticlockwise from the top left. `row` is the pads' distance
    from the centre; `bw`, `bl` the body across and along the rows; `ep` an exposed pad (w, l)."""
    per = n // 2
    top = (per - 1) * pitch / 2
    pads = []
    for i in range(n):
        num = str(nums[i] if nums else i + 1)
        if i + 1 in skip:
            continue
        x, y = (-row, top - i * pitch) if i < per else (row, -top + (i - per) * pitch)
        pads.append(Pad(num, x, y, pw, ph, bool(drill) and i > 0, drill))
    if ep:
        pads.append(Pad(ep_num or str(n + 1), 0, 0, ep[0], ep[1]))
    mark = (-row - pw / 2, top + ph / 2 + 0.3, -row + pw / 2, top + ph / 2 + 0.3)
    pk = _finish(Package(name, pads, (-bw / 2, -bl / 2, bw / 2, bl / 2), h, source, half, mount="THT" if drill else "SMD"), [mark])
    m = Model(pk, label, cat, fam, desc, tags)
    if build:
        build(m)
    elif drill:
        for q in pads:
            nm = m._pin_name(q)
            m.p.box(0.25, 0.46, 3.0 + 1.6, (q.x - 0.125, q.y - 0.23, -3.0), "tin", nm)
            edge = bw / 2
            if abs(q.x) > edge:
                lo, hi = sorted((q.x, math.copysign(edge, q.x)))
                m.p.box(hi - lo + 0.12, 1.2, 0.25, (lo - (0.12 if q.x < 0 else 0), q.y - 0.6, 1.6), "tin", f"Lead {q.num}")
        m.block(0.5, h - 0.5, color)
    else:
        m.gull(0.15, z=max(0.2, h * 0.4))
        m.block(0.12, h - 0.12, color)
    if dot and not build:
        m.dot(h)
    return pk


def _ics():
    for n, L, w in ((4, 4.6, 7.62), (6, 7.1, 7.62), (8, 9.4, 7.62), (14, 19.05, 7.62), (16, 19.3, 7.62), (18, 22.9, 7.62), (20, 26.0, 7.62),
                    (24, 31.7, 7.62), (28, 34.7, 7.62), (28, 37.0, 15.24), (40, 52.3, 15.24)):
        wide = w > 10
        dual(f"DIP-{n}{' wide' if wide else ''}", n, P, w / 2, 1.6, 1.6, 13.8 if wide else 6.35, L, 4.5, f"DIP-{n}{' wide (600 mil)' if wide else ''}",
             "DIP", f"Dual in-line, {n} pins, rows {w} mm apart.", f"dip ic {n} through-hole", drill=0.8)
    for n, L in ((8, 4.9), (14, 8.65), (16, 9.9)):
        dual(f"SOIC-{n}", n, 1.27, 2.7, 1.55, 0.6, 3.9, L, 1.75, f"SOIC-{n}", "SOIC", f"Small-outline IC, {n} pins, 1.27 mm, body 3.9 mm.", "soic so ic")
    dual("SOIC-8-EP", 8, 1.27, 2.7, 1.55, 0.6, 3.9, 4.9, 1.7, "SOIC-8 with exposed pad", "SOIC", "SOIC-8 with a thermal pad underneath (pad 9).",
         "soic so-8 exposed pad hsop", ep=(2.4, 3.1))
    dual("SOIC-8 wide", 8, 1.27, 3.6, 1.7, 0.6, 5.28, 5.23, 2.0, "SOIC-8 5.3 mm body", "SOIC", "SOIC-8 with the 5.3 mm (208 mil) body, used by SPI flash.",
         "soic so-8 208 mil flash")
    for n, L in ((16, 10.3), (18, 11.55), (20, 12.8), (24, 15.4), (28, 17.9)):
        dual(f"SOIC-{n} wide", n, 1.27, 4.65, 2.05, 0.6, 7.5, L, 2.65, f"SOIC-{n} wide", "SOIC", f"Small-outline IC, {n} pins, 1.27 mm, body 7.5 mm.",
             "soic so ic wide")
    for n, L in ((8, 3.0), (14, 5.0), (16, 5.0), (20, 6.5), (24, 7.8), (28, 9.7)):
        dual(f"TSSOP-{n}", n, 0.65, 2.87, 1.5, 0.4, 4.4, L, 1.2, f"TSSOP-{n}", "TSSOP", f"Thin shrink small-outline, {n} pins, 0.65 mm.", "tssop ic")
    for n, L, ep in ((16, 5.0, (3.0, 3.0)), (28, 9.7, (3.1, 5.2))):
        dual(f"TSSOP-{n}-EP", n, 0.65, 2.87, 1.5, 0.4, 4.4, L, 1.2, f"TSSOP-{n} with exposed pad", "TSSOP",
             f"HTSSOP, {n} pins, 0.65 mm, thermal pad underneath (pad {n + 1}).", "tssop htssop ic exposed pad", ep=ep)
    dual("SSOP-28", 28, 0.65, 3.6, 1.75, 0.42, 5.3, 10.2, 2.0, "SSOP-28", "SSOP", "Shrink small-outline, 28 pins, 0.65 mm, body 5.3 mm.", "ssop ic")
    dual("SSOP-24 (5.6 mm)", 24, 0.65, 3.55, 1.7, 0.42, 5.6, 7.8, 1.6, "SSOP-24 5.6 mm body", "SSOP", "SSOP, 24 pins, 0.65 mm, body 5.6 mm (Toshiba SSOP24-P-300-0.65).",
         "ssop ic toshiba", source="typical")
    for n, pitch, ph in ((8, 0.65, 0.42), (10, 0.5, 0.3)):
        dual(f"MSOP-{n}", n, pitch, 2.2, 1.45, ph, 3.0, 3.0, 1.1, f"MSOP-{n}", "MSOP", f"Mini small-outline (VSSOP), {n} pins, {pitch} mm.", "msop vssop ic")
    dual("SOP-4 2.54", 4, 2.54, 3.2, 1.5, 0.8, 4.4, 4.1, 2.1, "SOP-4 2.54 mm (optocoupler)", "SOIC", "Mini-flat optocoupler package, 4 pins, 2.54 mm.",
         "sop-4 optocoupler", source="typical")
    # the bridge rectifier package, from Vishay's MB2S drawing: 2.54 mm pitch, 6.65 mm over the leads
    dual("MBS (TO-269AA)", 4, 2.54, 3.05, 1.0, 0.9, 3.9, 4.75, 2.55, "MBS (TO-269AA) package", "small packages",
         "SMD bridge rectifier package, 2.54 mm pitch.", "mbs to-269aa bridge rectifier", source="datasheet")

    def sot23(name, n, label):
        # leads on the left and right: 1-3 down the left; 5-pin parts leave out the middle right lead
        skip = {5: (5,), 6: ()}[n]
        nums = {5: [1, 2, 3, 4, 0, 5], 6: [1, 2, 3, 4, 5, 6]}[n]
        dual(name, 6, 0.95, 1.25, 1.1, 0.6, 1.6, 2.9, 1.3, label, "small packages", f"{n}-pin small-outline transistor package, 0.95 mm pitch.",
             name.lower() + " tsot ic", skip=skip, nums=nums)
    sot23("SOT-23-5", 5, "SOT-23-5 package")
    sot23("SOT-23-6", 6, "SOT-23-6 package")

    def quad(name, n, pitch, row, pw, ph, body, h, label, fam, desc, tags, ep=0.0, nolead=False, half=None):
        per = n // 4
        first = (per - 1) * pitch / 2
        pads = []
        for s in range(4):
            for i in range(per):
                t = first - i * pitch
                x, y, w, hh = ((-row, t, pw, ph), (-t, -row, ph, pw), (row, -t, pw, ph), (t, row, ph, pw))[s]
                pads.append(Pad(str(s * per + i + 1), x, y, w, hh))
        if ep:
            pads.append(Pad(str(n + 1), 0, 0, ep, ep))
        c = row + pw / 2
        b = body / 2
        pk = _finish(Package(name, pads, (-b, -b, b, b), h), [(-c, first + ph / 2 + 0.3, -c + 0.5, first + ph / 2 + 0.3)])
        m = Model(pk, label, IC, fam, desc, tags)
        if nolead:
            m.flat(0.05)
            m.block(0.05, h - 0.05)
        else:
            m.gull(0.12, z=h * 0.45)
            m.block(0.1, h - 0.1)
        m.dot(h)

    for n, s, pitch in ((32, 7, 0.8), (44, 10, 0.8), (48, 7, 0.5), (64, 10, 0.5), (100, 14, 0.5)):
        nm = {32: "TQFP-32"}.get(n, f"LQFP-{n}")
        quad(nm, n, pitch, s / 2 + 0.75, 1.5, 0.55 if pitch > 0.6 else 0.28, s, 1.6, f"LQFP-{n} {s} × {s} mm", "QFP",
             f"Quad flat package, {n} leads, {pitch} mm.", "lqfp tqfp ic stm32 atmega")
    for n, s, pitch, ep in ((16, 3, 0.5, 1.7), (20, 4, 0.5, 2.7), (24, 4, 0.5, 2.7), (28, 5, 0.5, 3.35), (32, 5, 0.5, 3.45), (48, 7, 0.5, 5.6), (56, 7, 0.4, 3.2)):
        quad(f"QFN-{n} {s}x{s}", n, pitch, s / 2 - 0.05, 0.8, 0.3 if pitch > 0.45 else 0.2, s, 0.9, f"QFN-{n} {s:g} × {s:g} mm", "QFN",
             f"Quad flat no-lead, {n} pads and a thermal pad, {pitch} mm.", "qfn ic", ep=ep, nolead=True)


# ------------------------------------------------------------------------------------------ transistors and power packages
def _transistors():
    def three(name, label, bw, bl, h, pads, desc, tags, source="standard", half=None):
        pk = _finish(Package(name, pads, (-bw / 2, -bl / 2, bw / 2, bl / 2), h, source, half))
        m = Model(pk, label, IC, "small packages", desc, tags)
        m.gull(0.15, z=h * 0.4)
        m.block(0.08, h - 0.08)
        return m

    three("SOT-23", "SOT-23 package", 2.9, 1.3, 1.1, [Pad("1", -0.95, -1.1, 0.6, 1.0), Pad("2", 0.95, -1.1, 0.6, 1.0), Pad("3", 0, 1.1, 0.6, 1.0)],
          "3-pin small-outline transistor package (TO-236).", "sot-23 transistor mosfet")
    three("SOT-323", "SC-70 package", 2.0, 1.25, 0.95, [Pad("1", -0.65, -0.95, 0.4, 0.8), Pad("2", 0.65, -0.95, 0.4, 0.8), Pad("3", 0, 0.95, 0.4, 0.8)],
          "3-pin SC-70 (SOT-323) package.", "sc-70 sot-323 transistor")
    three("SOT-223", "SOT-223 package", 6.5, 3.5, 1.7, [Pad("1", -2.3, -3.15, 1.2, 2.0), Pad("2", 0, -3.15, 1.2, 2.0), Pad("3", 2.3, -3.15, 1.2, 2.0),
          Pad("4", 0, 3.15, 3.6, 2.0)], "SOT-223 with a heat-sink tab (pad 4).", "sot-223 regulator transistor")
    three("SOT-89", "SOT-89 package", 4.5, 2.5, 1.5, [Pad("1", -1.5, -1.65, 0.9, 1.3), Pad("2", 0, -1.65, 0.9, 1.3), Pad("3", 1.5, -1.65, 0.9, 1.3),
          Pad("2", 0, 1.35, 1.8, 1.6)], "SOT-89 with a heat-sink tab (joined to pin 2).", "sot-89 regulator transistor", "typical")

    def dpak(name, label, bw, by0, by1, tab_y, tip, pins, pitch, pw, ph, tabnum, tw, th, ty, h, desc, tags, lead):
        """Leads along the bottom, the tab at the top; the tab is `tabnum`."""
        k = (len(pins) - 1) / 2
        full = 5 if len(pins) == 5 else 3
        k = (full - 1) / 2
        pads = [Pad(str(i), (i - 1 - k) * pitch, tip + ph / 2 - 0.4, pw, ph) for i in pins] + [Pad(tabnum, 0, ty, tw, th)]
        pk = _finish(Package(name, pads, (-bw / 2, by0, bw / 2, tab_y), h))
        dy = pk.body[1] - by0
        m = Model(pk, label, IC, "power packages", desc, tags)
        for q in pads[:-1]:
            nm = m._pin_name(q)
            m.p.box(lead, 1.6, 0.5, (q.x - lead / 2, tip + dy, 0), "tin", nm)
            m.p.box(lead, by0 - tip - 0.8, 0.5, (q.x - lead / 2, tip + 0.8 + dy, h * 0.45), "tin", f"Lead {nm[4:]}")
            m.p.box(lead, 0.5, h * 0.45 - 0.5, (q.x - lead / 2, tip + 1.1 + dy, 0.5), "tin", f"Riser {nm[4:]}")
        t = m._pin_name(pads[-1])
        m.p.box(bw * 0.8, tab_y - by0 - 1.5, 0.5, (-bw * 0.4, by0 + 1.5 + dy, 0), "tin", t)
        m.p.box(bw, by1 - by0, h - 0.5, (-bw / 2, by0 + dy, 0.5), "black", "Body")

    dpak("TO-252", "TO-252 (DPAK) package", 6.6, -2.0, 4.1, 5.0, -5.0, (1, 3), 2.28, 1.4, 2.2, "2", 5.8, 6.4, 2.2, 2.3,
         "DPAK; the tab is pin 2.", "to-252 dpak mosfet regulator", 0.76)
    dpak("TO-263", "TO-263 (D2PAK) package", 10.2, -2.4, 6.3, 7.6, -7.6, (1, 3), 2.54, 1.3, 3.2, "2", 10.4, 9.6, 3.2, 4.5,
         "D2PAK; the tab is pin 2.", "to-263 d2pak mosfet regulator", 0.8)
    dpak("TO-263-5", "TO-263-5 (D2PAK-5) package", 10.2, -2.4, 6.3, 7.6, -7.6, (1, 2, 3, 4, 5), 1.7, 1.0, 3.2, "3", 10.4, 9.6, 3.2, 4.5,
         "D2PAK, 5 leads; the tab is joined to pin 3.", "to-263-5 d2pak converter", 0.8)

    # PowerPAK SO-8 / SON 5x6: source pads 1-3 and gate 4 on the left, drain 5-8 on the right with the big pad
    pads = [Pad(str(i + 1), -2.75, 1.905 - i * 1.27, 1.2, 0.65) for i in range(4)] + [Pad(str(5 + i), 2.8, -1.905 + i * 1.27, 1.1, 0.65) for i in range(4)] \
        + [Pad("9", 0.4, 0, 3.3, 4.3)]
    pk = _finish(Package("PowerPAK SO-8", pads, (-3.0, -2.6, 3.0, 2.6), 1.04, "typical"), [(-3.4, 2.75, -2.6, 2.75)])
    m = Model(pk, "PowerPAK SO-8 package", IC, "small packages", "5 × 6 mm power package; pads 5-8 and the big pad 9 are the drain.",
              "powerpak so-8 son 5x6 mosfet")
    m.flat(0.2)
    m.block(0.2, 0.84)
    m.dot(1.04)

    def standing(name, label, n, pitch, drill, pw, ph, bw, back, front, z0, h, lead, desc, tags, tab=None, numbers=None, source="standard"):
        k = (n - 1) / 2
        pads = [Pad(str(i + 1), (i - k) * pitch, 0, pw, ph, i > 0, drill) for i in range(n)]
        pk = _finish(Package(name, pads, (-bw / 2, -front, bw / 2, back), z0 + h + (tab or 0), source, mount="THT"),
                     [(-bw / 2 + 0.1, back - 1.3, bw / 2 - 0.1, back - 1.3)] if tab else [])
        dy = pk.body[1] + front
        m = Model(pk, label, IC, "power packages", desc, tags)
        for q in pads:
            m.p.box(lead[0], lead[1], z0 + 3.0, (q.x - lead[0] / 2, q.y - lead[1] / 2, -3.0), "tin", m._pin_name(q))
        m.p.box(bw, back + front - (0 if not tab else 0), h, (-bw / 2, -front + dy, z0), "black", "Body")
        if tab:
            m.p.box(bw, 1.3, tab, (-bw / 2, back - 1.3 + dy, z0 + h), "tin", "Tab")
            m.p.hole(3.7, 1.5, (0, back - 1.4 + dy, z0 + h + tab - 2.8), "Y")
        return m

    standing("TO-220", "TO-220 package", 3, P, 1.2, 1.9, 2.4, 10.2, 2.7, 1.8, 3.5, 9.0, (0.8, 0.5),
             "Standing TO-220, 3 leads 2.54 mm apart; pin 1 on the left seen from the marked face.", "to220 transistor regulator mosfet", 6.4)
    standing("TO-220-2", "TO-220-2 (diode) package", 2, 5.08, 1.2, 1.9, 2.4, 10.2, 2.7, 1.8, 3.5, 9.0, (0.8, 0.5), "Standing TO-220 with two leads 5.08 mm apart.",
             "to220 diode", 6.4)
    standing("TO-126", "TO-126 package", 3, 2.29, 1.0, 1.6, 2.0, 7.8, 1.4, 1.2, 3.0, 11.0, (0.75, 0.5), "Standing TO-126, leads 2.29 mm apart.", "to126 transistor")
    standing("TO-247", "TO-247 package", 3, 5.45, 1.6, 2.6, 3.4, 15.9, 2.6, 2.4, 3.0, 20.8, (1.2, 0.6), "Standing TO-247, leads 5.45 mm apart; the tab is pin 2.",
             "to247 igbt mosfet")
    for name, label, pitch in (("TO-92", "TO-92 package", 1.27), ("TO-92 wide", "TO-92 package, leads formed to 2.54 mm", 2.54)):
        pads = [Pad(str(i + 1), (i - 1) * pitch, 0, 1.05 if pitch < 2 else 1.5, 1.6, i > 0, 0.7) for i in range(3)]
        pk = _finish(Package(name, pads, (-2.4, -1.3, 2.4, 2.4), 7.0, mount="THT"), keep_origin=True)
        m = Model(pk, label, IC, "power packages", "TO-92; pin 1 on the left seen from the flat face (the bottom edge of the footprint).", "to92 transistor sensor")
        for q in pads:
            n = m._pin_name(q)
            m.p.box(0.45, 0.4, 3.0 + (2.4 if pitch < 2 else 1.4), (q.x - 0.225, q.y - 0.2, -3.0), "tin", n)
            if pitch > 2:
                inner = (int(q.num) - 2) * 1.27
                lo, hi = sorted((q.x, inner))
                m.p.box(hi - lo + 0.45, 0.4, 0.45, (lo - 0.225, -0.2, 1.4), "tin", f"Lead {q.num}")
        m.p.cyl(4.8, 4.6, (0, 0, 2.4 if pitch < 2 else 1.85), "Z", "black", "Body")
        m.p.cut(6, 2, 6, (-3, -3.3, 1.5))
    # Multiwatt-15: odd pins in the front row, even pins 5.08 mm behind, 1.27 mm steps
    pads = [Pad(str(i + 1), (i - 7) * 1.27, 0 if i % 2 == 0 else 5.08, 1.7, 1.7, i > 0, 1.1) for i in range(15)]
    pk = _finish(Package("Multiwatt-15", pads, (-10.0, 2.0, 10.0, 7.0), 21.0, "typical", mount="THT"))
    dy = pk.body[1] - 2.0
    m = Model(pk, "Multiwatt-15 package (vertical)", IC, "power packages", "Multiwatt-15, staggered leads 1.27 mm apart in two rows 5.08 mm apart.", "multiwatt l298n")
    m.pins(4.5, 3.0, 0.7)
    m.p.box(20.0, 5.0, 10.7, (-10, 2.0 + dy, 4.5), "black", "Body")
    m.p.box(20.0, 1.6, 5.8, (-10, 5.4 + dy, 15.2), "tin", "Tab")
    m.p.hole(3.8, 2.0, (0, 5.2 + dy, 18.2), "Y")
    dual("Optocoupler DIP-4 SMD", 4, P, 4.3, 1.8, 1.4, 6.5, 4.6, 3.6, "DIP-4 SMD (gull wing)", "DIP", "DIP-4 with leads bent for surface mounting.",
         "dip-4 smd optocoupler", source="typical")


# ------------------------------------------------------------------------------------------ through-hole two-leaders
def _axial():
    for name, label, d, L, lead, pitch, drill, color, desc, tags, variants in (
            ("Axial 1/8W P7.62", "Resistor 1/8 W on board, 7.62 mm", 1.8, 3.3, 0.45, 7.62, 0.8, "res", "Axial resistor bent to 7.62 mm.", "resistor axial", "R"),
            ("Axial 1/4W P10.16", "Resistor 1/4 W on board, 10.16 mm", 2.4, 6.3, 0.6, 10.16, 0.9, "res_blue", "Axial resistor bent to 10.16 mm.", "resistor axial", "R"),
            ("Axial 1/2W P12.7", "Resistor 1/2 W on board, 12.7 mm", 3.2, 9.0, 0.6, 12.7, 0.9, "res_blue", "Axial resistor bent to 12.7 mm.", "resistor axial", "R"),
            ("Axial 1W P15.24", "Resistor 1 W on board, 15.24 mm", 4.5, 11.0, 0.8, 15.24, 1.1, "res_blue", "Axial resistor bent to 15.24 mm.", "resistor axial", "R"),
            ("Axial 2W P20.32", "Resistor 2 W on board, 20.32 mm", 5.0, 15.0, 0.8, 20.32, 1.1, "res_blue", "Axial resistor bent to 20.32 mm.", "resistor axial", "R"),
            ("Axial choke P12.7", "Axial inductor on board, 12.7 mm", 4.0, 9.5, 0.6, 12.7, 0.9, "green", "Axial choke bent to 12.7 mm.", "inductor axial choke", "L"),
            ("DO-35", "Diode DO-35 on board, 7.62 mm", 1.9, 3.8, 0.5, 7.62, 0.8, "orange", "DO-35 glass diode; pad 1 is the cathode (band).", "diode do-35", "D"),
            ("DO-41", "Diode DO-41 on board, 10.16 mm", 2.7, 5.2, 0.8, 10.16, 1.1, "black", "DO-41 diode; pad 1 is the cathode (band).", "diode do-41", "D"),
            ("DO-15", "Diode DO-15 on board, 12.7 mm", 3.6, 7.0, 0.8, 12.7, 1.1, "black", "DO-15 diode; pad 1 is the cathode (band).", "diode do-15 tvs", "D"),
            ("DO-201AD", "Diode DO-201AD on board, 15.24 mm", 5.3, 9.5, 1.3, 15.24, 1.6, "black", "DO-201AD diode; pad 1 is the cathode (band).", "diode do-201 do-27", "D")):
        ps = round(max(1.6, drill + 0.8), 2)
        band = variants == "D"
        pads = [Pad("1", -pitch / 2, 0, ps, ps, not band, drill), Pad("2", pitch / 2, 0, ps, ps, True, drill)]
        pk = _finish(Package(name, pads, (-L / 2, -d / 2, L / 2, d / 2), d, "standard", mount="THT"),
                     [(-L / 2 + L * 0.2, d / 2, -L / 2 + L * 0.2, -d / 2)] if band else [])
        m = Model(pk, label, PAS, "axial", desc, tags + " through-hole")
        m.p.cyl(d, L, (-L / 2, 0, d / 2), "X", color, "Body")
        if band:
            m.p.cyl(d + 0.04, L * 0.1, (-L / 2 + L * 0.15, 0, d / 2), "X", "black" if color == "orange" else "white", "Cathode band")
        for q in pads:
            m.p.cyl(lead, d / 2 + lead / 2 + 3.0, (q.x, 0, -3.0), "Z", "tin", m._pin_name(q))
            x0 = -pitch / 2 if q.x < 0 else L / 2
            m.p.cyl(lead, (pitch - L) / 2, (x0, 0, d / 2), "X", "tin", f"Lead {q.num}")


def _radial():
    def disc(name, label, d, t, pitch, lead, color, desc, tags, cat=PAS, fam="ceramic", source="typical"):
        ps = round(max(1.5, lead + 0.3 + 0.8), 2)
        pads = [Pad("1", -pitch / 2, 0, ps, ps, True, round(lead + 0.3, 2)), Pad("2", pitch / 2, 0, ps, ps, True, round(lead + 0.3, 2))]
        pk = _finish(Package(name, pads, (-d / 2, -t / 2, d / 2, t / 2), d + 1.5, source, mount="THT"))
        m = Model(pk, label, cat, fam, desc, tags + " through-hole")
        m.pins(1.5 + d * 0.3, 3.0, lead)
        m.p.cyl(d, t, (0, -t / 2, d / 2 + 1.5), "Y", color, "Body")

    disc("Disc D4 P2.54", "Ceramic disc capacitor Ø4 mm (2.54 mm)", 4.0, 2.5, 2.54, 0.5, "orange", "Ceramic disc or radial MLCC, 2.54 mm.", "capacitor ceramic disc")
    disc("Disc D5 P5.08", "Ceramic disc capacitor Ø5 mm (5.08 mm)", 5.0, 2.5, 5.08, 0.5, "orange", "Ceramic disc, 5.08 mm.", "capacitor ceramic disc")
    disc("Disc D7.5 P5.08", "Ceramic disc capacitor Ø7.5 mm (5.08 mm)", 7.5, 2.5, 5.08, 0.5, "orange", "Ceramic disc, 5.08 mm.", "capacitor ceramic disc")
    disc("Disc D10 P7.5", "Safety capacitor disc Ø10 mm (7.5 mm)", 10.0, 4.0, 7.5, 0.6, "blue", "Y-class safety disc capacitor, 7.5 mm.", "capacitor safety y2 disc")
    disc("Varistor 7D", "Varistor 7 mm disc (5 mm)", 9.0, 4.0, 5.0, 0.6, "blue", "Metal-oxide varistor, 7 mm element.", "varistor mov", fam="protection")
    disc("Varistor 10D", "Varistor 10 mm disc (7.5 mm)", 12.5, 4.5, 7.5, 0.8, "blue", "Metal-oxide varistor, 10 mm element.", "varistor mov", fam="protection")
    disc("Varistor 14D", "Varistor 14 mm disc (7.5 mm)", 16.5, 4.5, 7.5, 0.8, "blue", "Metal-oxide varistor, 14 mm element.", "varistor mov", fam="protection")
    disc("NTC disc D5 P5", "Thermistor 5 mm disc", 5.5, 3.0, 5.0, 0.5, "black", "Disc thermistor.", "thermistor ntc ptc", fam="sensors")
    disc("PTC fuse radial P5.1", "Resettable fuse radial, 5.1 mm", 8.0, 3.1, 5.1, 0.6, "yellow", "Radial resettable fuse (polyfuse).", "polyfuse ptc resettable fuse", fam="protection")
    # LDR, flat on its back
    pads = [Pad("1", -1.7, 0, 1.4, 1.6, True, 0.8), Pad("2", 1.7, 0, 1.4, 1.6, True, 0.8)]
    pk = _finish(Package("LDR 5 mm", pads, (-2.55, -2.15, 2.55, 2.15), 2.5, "typical", mount="THT"))
    m = Model(pk, "LDR 5 mm (GL55 type)", PAS, "sensors", "Photoresistor, 5 mm, leads 3.4 mm apart.", "ldr photoresistor light")
    m.pins(0.6, 3.0, 0.5)
    m.p.cyl(5.1, 2.0, (0, 0, 0.5), "Z", "beige", "Body")
    m.p.cyl(3.6, 0.05, (0, 0, 2.5), "Z", "red", "Track")
    # radial electrolytics
    for d, h, pitch, lead in ((4, 7, 1.5, 0.45), (5, 11, 2.0, 0.5), (6.3, 11, 2.5, 0.5), (8, 12, 3.5, 0.6), (10, 16, 5.0, 0.6), (12.5, 20, 5.0, 0.6),
                              (16, 25, 7.5, 0.8), (18, 35.5, 7.5, 0.8)):
        ps = 1.2 if pitch < 1.6 else 1.5 if pitch < 2.4 else 1.6 if d < 16 else 2.2
        dr = round(lead + 0.25, 2)
        pads = [Pad("1", -pitch / 2, 0, ps, ps, False, dr), Pad("2", pitch / 2, 0, ps, ps, True, dr)]
        r = d / 2
        pk = _finish(Package(f"Radial D{d:g} P{pitch:g}", pads, (-r, -r, r, r), h, mount="THT"), [(-r - 0.9, r * 0.6, -r - 0.3, r * 0.6), (-r - 0.6, r * 0.6 - 0.3, -r - 0.6, r * 0.6 + 0.3)])
        m = Model(pk, f"Electrolytic capacitor radial Ø{d:g} × {h:g} mm", PAS, "electrolytic", f"Radial aluminium electrolytic, leads {pitch:g} mm apart; pin 1 is +.",
                  "capacitor electrolytic radial")
        m.pins(0.3, 4.0, lead)
        m.p.cyl(d, h, (0, 0, 0), "Z", "cap_blue" if d < 16 else "cap_black", "Can")
        m.p.cyl(d * 0.8, 0.05, (0, 0, h), "Z", "metal", "Top")
        m.p.box(0.1, d * 0.3, h * 0.9, (r * 0.985, -d * 0.15, h * 0.05), "white", "Minus stripe")
    for d, h, pitch in ((8, 10, 5.0), (10, 12, 5.0)):
        pads = [Pad("1", -pitch / 2, 0, 1.8, 1.8, True, 1.0), Pad("2", pitch / 2, 0, 1.8, 1.8, True, 1.0)]
        pk = _finish(Package(f"Inductor radial D{d}", pads, (-d / 2, -d / 2, d / 2, d / 2), h, "typical", mount="THT"))
        m = Model(pk, f"Radial inductor Ø{d} × {h} mm", PAS, "inductors", "Drum-core radial inductor.", "inductor radial choke")
        m.pins(0.3, 3.5, 0.7)
        m.p.cyl(d, h, (0, 0, 0), "Z", "dark", "Core")
    # box film capacitors
    for pitch, L, W, H in ((5, 7.2, 3.5, 7.5), (10, 13.0, 5.0, 11.0), (15, 18.0, 6.0, 12.0), (22.5, 26.5, 8.5, 17.0)):
        lead = 0.5 if pitch < 10 else 0.6 if pitch < 15 else 0.8
        ps = 1.5 if pitch < 10 else 2.0
        pads = [Pad("1", -pitch / 2, 0, ps, ps, True, round(lead + 0.3, 1)), Pad("2", pitch / 2, 0, ps, ps, True, round(lead + 0.3, 1))]
        pk = _finish(Package(f"Film P{pitch:g}", pads, (-L / 2, -W / 2, L / 2, W / 2), H, "typical", mount="THT"))
        m = Model(pk, f"Film capacitor box, {pitch:g} mm", PAS, "film", f"Boxed film capacitor, leads {pitch:g} mm apart.", "capacitor film polyester polypropylene x2")
        m.pins(0.2, 3.5, lead)
        m.block(0, H, "red" if pitch < 15 else "yellow")
    # round LEDs, pin 1 the cathode on the flat side
    for d, h in ((3, 5.3), (5, 8.6), (10, 13.0)):
        for i, c in enumerate(("red", "green", "blue", "yellow", "white")):
            if i == 0:
                pads = [Pad("1", -1.27, 0, 1.6, 1.8, False, 0.9), Pad("2", 1.27, 0, 1.6, 1.8, True, 0.9)]
                f = (d + 0.8) / 2
                pk = _finish(Package(f"LED {d}mm", pads, (-f, -f, f, f), h, mount="THT"), [(-f - 0.35, -f * 0.5, -f - 0.35, f * 0.5)])
            if d == 10 and c == "yellow":
                continue
            m = Model(pk, f"LED {d} mm {c}", LED, "through-hole LEDs", f"Round {d} mm LED, leads 2.54 mm apart; pin 1 is the cathode (flat side, short lead).",
                      f"led {d}mm {c}", c)
            _dome(m, d, h, "led_" + c)
            m.p.cut(1.0, 12, 1.0, (-f - 0.62, -6, 0))
    pads = [Pad(str(i + 1), -3.81 + i * P, 0, 1.6, 1.8, i > 0, 0.9) for i in range(4)]
    pk = _finish(Package("LED 5mm RGB", pads, (-2.9, -2.9, 2.9, 2.9), 8.6, "typical", mount="THT"))
    m = Model(pk, "LED 5 mm clear RGB", LED, "through-hole LEDs", "5 mm RGB LED, 4 leads formed to 2.54 mm; pin 2 (longest) is common.", "led 5mm rgb")
    _dome(m, 5, 8.6, "led_clear")


def _dome(m, d, h, col):
    m.pins(0.5, 3.0, 0.5)
    m.p.cyl(d + 0.8, 1.0, (0, 0, 0.5), "Z", col, "Flange")
    m.p.cyl(d, h - 1.5 - d / 2, (0, 0, 1.5), "Z", col, "Body")
    m.p.cyl(d * 0.7, d / 2 * 0.8, (0, 0, h - d / 2), "Z", col, "Dome")


# ------------------------------------------------------------------------------------------ crystals, arrays, LEDs with 4+ pads
def _small_multi():
    def four(name, label, L, W, H, px, py, pw, ph, cat, fam, desc, tags, order=("1", "2", "3", "4"), color="metal", lens=False, source="standard"):
        """Four corner pads, numbered anticlockwise from the lower left."""
        at = ((-px, -py), (px, -py), (px, py), (-px, py))
        pk = _finish(Package(name, [Pad(n, x, y, pw, ph) for n, (x, y) in zip(order, at)], (-L / 2, -W / 2, L / 2, W / 2), H, source),
                     [(-px - pw / 2 - 0.3, -py - ph / 2, -px - pw / 2 - 0.3, -py + ph / 2)] if order[0] == "1" else [])
        m = Model(pk, label, cat, fam, desc, tags)
        m.flat(0.1)
        if lens:
            m.block(0.1, H - 0.1, "white")
            m.p.cyl(min(L, W) * 0.78, 0.03, (0, 0, H), "Z", "led_clear", "Lens")
        else:
            m.block(0.1, H - 0.1, color)
            m.dot(H, 0.35, (-L / 2 + 0.5, -W / 2 + 0.5))
        return pk

    four("Crystal 3225", "Crystal SMD 3225", 3.2, 2.5, 0.8, 1.1, 0.8, 1.4, 1.15, PAS, "crystals", "SMD crystal, 3.2 × 2.5 mm, 4 pads; the crystal is on 1 and 3.", "crystal smd 3225")
    four("Crystal 2016", "Crystal SMD 2016", 2.0, 1.6, 0.6, 0.7, 0.55, 0.9, 0.8, PAS, "crystals", "SMD crystal, 2.0 × 1.6 mm, 4 pads; the crystal is on 1 and 3.", "crystal smd 2016")
    four("Oscillator 3225", "Oscillator SMD 3225", 3.2, 2.5, 1.0, 1.05, 0.8, 1.2, 1.1, PAS, "crystals", "Crystal oscillator, 3.2 × 2.5 mm, 4 pads.", "oscillator smd clock")
    # WS2812B: 1 VDD top left, 2 DOUT below it, 3 VSS lower right, 4 DIN
    pads = [Pad("1", -2.45, 1.6, 1.5, 1.0), Pad("2", -2.45, -1.6, 1.5, 1.0), Pad("3", 2.45, -1.6, 1.5, 1.0), Pad("4", 2.45, 1.6, 1.5, 1.0)]
    for nm, label, pads, desc, tags in (
            ("WS2812B 5050", "LED SMD WS2812B 5050", pads, "Addressable RGB LED, 5 × 5 mm.", "led ws2812b neopixel 5050"),
            ("LED 5050-6", "LED SMD 5050", [Pad(str(i + 1), -2.4, 1.65 - 1.65 * i, 1.5, 1.05) for i in range(3)] + [Pad(str(4 + i), 2.4, -1.65 + 1.65 * i, 1.5, 1.05) for i in range(3)],
             "RGB LED, 5 × 5 mm, 6 pads.", "led rgb 5050 plcc-6")):
        pk = _finish(Package(nm, pads, (-2.5, -2.5, 2.5, 2.5), 1.6, "typical"), [(-3.2, 2.75, -2.5, 2.75)])
        m = Model(pk, label, LED, "SMD LEDs", desc, tags)
        m.flat(0.1)
        m.block(0.1, 1.5, "white")
        m.p.cyl(3.9, 0.03, (0, 0, 1.6), "Z", "led_clear", "Lens")
    dual("Array 4x0603", 8, 0.8, 0.85, 0.9, 0.45, 1.6, 3.2, 0.5, "Resistor array 4 × 0603", "chip", "Four isolated resistors, 3.2 × 1.6 mm; 1-8, 2-7, 3-6, 4-5.",
         "resistor array network smd 0603x4", cat=PAS, build=lambda m: (m.flat(0.05), m.block(0.05, 0.45, "black")))
    pads = [Pad(str(i + 1), -10.16 + i * P, 0, 1.6, 1.6, i > 0, 0.8) for i in range(9)]
    pk = _finish(Package("SIP-9", pads, (-11.4, -1.25, 11.4, 1.25), 6.0, mount="THT"))
    m = Model(pk, "Resistor network SIP-9", PAS, "chip", "Eight resistors from pin 1 (common) to pins 2-9.", "resistor array network sip bussed")
    m.pins(0.8, 3.0, 0.5)
    m.block(0.7, 5.3, "yellow")
    # crystals and resonators with leads
    for nm, label, h in (("HC-49/U", "Crystal HC-49/U", 13.5), ("HC-49/S", "Crystal HC-49/S", 3.5)):
        pads = [Pad("1", -2.44, 0, 1.5, 1.5, True, 0.8), Pad("2", 2.44, 0, 1.5, 1.5, True, 0.8)]
        pk = _finish(Package(nm, pads, (-5.5, -2.33, 5.5, 2.33), h, mount="THT"))
        m = Model(pk, label, PAS, "crystals", "Metal-can crystal, leads 4.88 mm apart.", "crystal hc49 through-hole")
        m.pins(0.3, 3.5, 0.45)
        m.block(0.2, h - 0.2, "metal")
    pads = [Pad("1", -1.27, 0, 1.4, 1.4, True, 0.6), Pad("2", 1.27, 0, 1.4, 1.4, True, 0.6)]
    pk = _finish(Package("Crystal cylinder 2x6", pads, (-1.0, 2.0, 1.0, 8.2), 2.1, "typical", mount="THT"))
    dy = pk.body[1] - 2.0
    m = Model(pk, "Watch crystal lying on board (2 × 6 mm)", PAS, "crystals", "32.768 kHz cylinder crystal laid flat, leads spread to 2.54 mm.", "crystal 32khz rtc cylinder")
    m.pins(1.2, 3.0, 0.3)
    m.p.cyl(2.0, 6.2, (0, 2.0 + dy, 1.05), "Y", "metal", "Can")
    pads = [Pad(str(i + 1), -2.5 + 2.5 * i, 0, 1.4, 1.6, i > 0, 0.7) for i in range(3)]
    pk = _finish(Package("Resonator 3-pin P2.5", pads, (-4.0, -1.5, 4.0, 1.5), 6.5, "typical", mount="THT"))
    m = Model(pk, "Ceramic resonator, 3 pins", PAS, "crystals", "Ceramic resonator with built-in capacitors, 2.5 mm pitch; pin 2 is ground.", "resonator ceramic")
    m.pins(1.0, 3.0, 0.4)
    m.block(1.0, 5.5, "orange")


# ------------------------------------------------------------------------------------------ connectors
def _row(n, pitch, pad, drill, x=0.0, h=None):
    top = (n - 1) * pitch / 2
    return [Pad(str(i + 1), x, round(top - i * pitch, 4), pad, h or pad, i > 0, drill) for i in range(n)]


def _two_rows(n, pitch, pad, drill):
    top = (n - 1) * pitch / 2
    return [Pad(str(2 * i + 1 + r), (-0.5 + r) * pitch, round(top - i * pitch, 4), pad, pad, (i, r) != (0, 0), drill) for i in range(n) for r in range(2)]


def _connectors():
    def put(name, pads, body, h, label, fam, desc, tags, build, source="standard", half=None, cat=CON, marks=()):
        pk = _finish(Package(name, pads, body, h, source, half, mount="THT" if any(q.drill for q in pads) else "SMD"), marks, keep_origin=half is not None)
        m = Model(pk, label, cat, fam, desc, tags)
        build(m)
        return pk

    def header(up, housing, side):
        return lambda m: (m.pins(housing + up, 3.0, side, "gold", True), m.block(0, housing, "black", "Housing"))

    def socket(side):
        def go(m):
            m.pins(1.0, 3.0, side, "gold", True)
            m.block(0, 8.5, "black", "Housing")
            for q in m.pk.pads:
                m.p.box(1.0, 1.0, 0.05, (q.x - 0.5, q.y - 0.5, 8.5), "dark", f"Opening {q.num}")
        return go

    for n in range(1, 41):
        L = n * P / 2
        put(f"Header 1x{n} 2.54", _row(n, P, 1.7, 1.0), (-1.27, -L, 1.27, L), 8.5, f"Pin header male 1×{n} 2.54 mm", "pin headers",
            f"{n} positions, 2.54 mm pitch.", "pin header male dupont", header(6.0, 2.5, 0.64), half=(1.47, round(L + 0.2, 3)))
        put(f"Socket 1x{n} 2.54", _row(n, P, 1.7, 1.0), (-1.27, -L, 1.27, L), 8.5, f"Pin header female 1×{n} 2.54 mm", "socket headers",
            f"{n} positions, 2.54 mm pitch.", "female header socket", socket(0.6), half=(1.47, round(L + 0.2, 3)))
    for n in (2, 3, 4, 5, 6, 7, 8, 10, 12, 13, 15, 17, 20, 25):
        L = n * P / 2
        put(f"Header 2x{n} 2.54", _two_rows(n, P, 1.7, 1.0), (-P, -L, P, L), 8.5, f"Pin header male 2×{n} 2.54 mm", "pin headers",
            f"{2 * n} positions, 2.54 mm pitch; odd pins left, even right.", "pin header male dual", header(6.0, 2.5, 0.64))
        put(f"Socket 2x{n} 2.54", _two_rows(n, P, 1.7, 1.0), (-P, -L, P, L), 8.5, f"Pin header female 2×{n} 2.54 mm", "socket headers",
            f"{2 * n} positions, 2.54 mm pitch; odd pins left, even right.", "female header socket dual", socket(0.6))
        if n in (3, 4, 5, 7, 8, 10, 13, 17, 20, 25):
            B = (P * n + 7.6) / 2

            def idc(m, n=n, B=B):
                m.pins(7.5, 3.0, 0.64, "gold", True)
                m.p.box(8.85, 2 * B, 9.0, (-4.425, -B, 0), "black", "Housing")
                m.p.cut(6.4, P * n + 0.8, 8.0, (-3.2, -(P * n + 0.8) / 2, 1.2))
                m.p.cut(2.0, 4.5, 8.0, (-5.0, -2.25, 1.2))
            put(f"IDC 2x{n}", _two_rows(n, P, 1.7, 1.0), (-4.425, -B, 4.425, B), 9.0, f"IDC box header 2×{n}", "idc",
                f"Shrouded box header, {2 * n} positions, 2.54 mm; key slot on the odd-pin side.", "idc box header ribbon", idc)
    for n in (2, 3, 4, 5, 6, 8, 10):
        L = n
        put(f"Header 1x{n} 2.0", _row(n, 2.0, 1.35, 0.8), (-1.0, -L, 1.0, L), 6.0, f"Pin header male 1×{n} 2.0 mm", "pin headers", f"{n} positions, 2.0 mm pitch.",
            "pin header 2mm", header(4.0, 2.0, 0.5))
    for n in (5, 7, 10):
        L = n * 1.27 / 2
        put(f"Header 2x{n} 1.27", _two_rows(n, 1.27, 0.95, 0.6), (-1.7, -L, 1.7, L), 5.0, f"Pin header male 2×{n} 1.27 mm", "pin headers",
            f"{2 * n} positions, 1.27 mm pitch (SWD and JTAG); odd pins left, even right.", "pin header 1.27mm swd jtag", header(3.0, 1.5, 0.4))

    def shrouded(h, side, color="white"):
        def go(m):
            m.pins(h - 1.5, 3.0, side, "tin", True)
            x0, y0, x1, y1 = m.pk.body
            m.block(0, h, color, "Housing")
            m.p.cut(x1 - x0 - 1.6, y1 - y0 - 1.6, h, (x0 + 0.8, y0 + 0.8, 1.6))
        return go

    # wire-to-board, vertical: (series, pitch, body from the pins left and right, height, body past the end pins, pad w, pad h, drill, side, positions)
    for s, lib, pitch, left, right, h, ext, pw, ph, dr, side, color, nmax, src in (
            ("JST XH", "JST XH", 2.5, 2.875, 2.875, 7.0, 2.45, 1.7, 1.7, 0.95, 0.64, "white", 20, "typical"),
            ("JST PH", "JST PH", 2.0, 1.7, 2.8, 6.0, 1.95, 1.75, 1.2, 0.75, 0.5, "white", 12, "typical"),
            ("JST VH", "JST VH", 3.96, 2.0, 6.5, 10.5, 1.95, 2.6, 2.6, 1.7, 1.14, "white", 8, "typical"),
            ("Molex KK 254", "Molex KK 254", 2.54, 2.9, 2.9, 12.4, 1.27, 2.2, 1.74, 1.2, 0.64, "white", 12, "typical")):
        for n in range(1 if s == "JST XH" else 2, nmax + 1):
            b = (n - 1) * pitch / 2 + ext
            half = (3.13, round(b + 0.25, 3)) if s == "JST XH" else None
            put(f"{s} 1x{n}", _row(n, pitch, pw, dr, h=ph), (-left, -b, right, b), h, f"{lib} {n}-pin header", "wire-to-board",
                f"{s}, {n} positions, {pitch} mm pitch, vertical.", s.lower(), shrouded(h, side, color), src, half)
    # side-entry SMD series: contacts along the top edge, wires leave at the bottom, two mounting pads "MP"
    for s, pitch, depth, h, ext, pw, ph, ysig, mpw, mph, ymp, mpx, counts in (
            ("JST SH", 1.0, 4.25, 2.95, 1.5, 0.6, 1.55, 1.9375, 1.2, 1.8, -1.9375, 1.3, (2, 3, 4, 5, 6, 8)),
            ("JST GH", 1.25, 4.05, 4.25, 2.25, 0.6, 1.7, 1.85, 1.0, 2.8, -1.35, 1.85, (2, 3, 4, 5, 6, 8))):
        for n in counts:
            a = (n - 1) * pitch / 2
            pads = [Pad(str(i + 1), round(-a + i * pitch, 4), ysig, pw, ph) for i in range(n)] + [Pad("MP", sx * (a + mpx), ymp, mpw, mph) for sx in (-1, 1)]

            def side(m, h=h):
                m.flat(0.1)
                m.block(0.1, h - 0.1, "white", "Housing")
            put(f"{s} 1x{n} side", pads, (-a - ext, -2.6, a + ext, depth - 2.6), h, f"{s} {n}-pin header", "wire-to-board",
                f"{s}, {n} positions, {pitch} mm pitch, side entry, surface mount.", s.lower() + " qwiic stemma smd", side, "typical",
                marks=[(-a - 0.75, ysig, -a - 0.75, ysig + 0.8)])
    for pitch, h, depth, color, drill, pad, nmax in ((5.08, 10.0, 7.6, "blue", 1.3, 2.6, 12), (5.0, 10.0, 7.6, "green", 1.3, 2.6, 8),
                                                     (3.5, 8.5, 7.0, "green", 1.2, 2.2, 12), (2.54, 8.5, 6.5, "blue", 1.1, 1.8, 8)):
        for n in range(2, nmax + 1):
            L = n * pitch / 2

            def screws(m, pitch=pitch, h=h, color=color):
                m.pins(1.0, 3.5, 1.0)
                m.block(0, h, color, "Block")
                for q in m.pk.pads:
                    m.p.cyl(pitch * 0.6, 0.1, (q.x, q.y, h), "Z", "metal", f"Screw {q.num}")
                    m.p.box(0.1, pitch * 0.6, h * 0.45, (m.pk.body[0] - 0.05, q.y - pitch * 0.3, 0.8), "dark", f"Wire entry {q.num}")
            put(f"Screw terminal 1x{n} {pitch:g}", _row(n, pitch, pad, drill), (-depth / 2, -L, depth / 2, L), h, f"Screw terminal {n}-pin {pitch} mm", "terminal blocks",
                f"PCB screw terminal, {n} ways, {pitch} mm; wires enter on the left.", "screw terminal block", screws, "typical")

    # ---- USB: contacts at the top, plug enters at the bottom (put that edge on the board's edge)
    def shell(color="metal", mouth=None):
        def go(m):
            m.pins(0.6, 1.6)
            m.block(0.05, None, color, "Shell")
            x0, y0, x1, _ = m.pk.body
            w, hh, z = mouth
            m.p.cut(w, 4.0, hh, ((x0 + x1) / 2 - w / 2, y0 - 0.1, z))
        return go
    names = [("A1", -3.2, 0.6), ("A4", -2.4, 0.6), ("B8", -1.75, 0.3), ("A5", -1.25, 0.3), ("B7", -0.75, 0.3), ("A6", -0.25, 0.3), ("A7", 0.25, 0.3),
             ("B6", 0.75, 0.3), ("A8", 1.25, 0.3), ("B5", 1.75, 0.3), ("B4", 2.4, 0.6), ("B1", 3.2, 0.6)]
    pads = [Pad(n, x, 4.045, w, 1.15) for n, x, w in names] + [Pad("SH", s * 4.32, y, 1.0, h, True, 0.6, sl) for s in (-1, 1) for y, h, sl in ((3.13, 2.1, 1.1), (-1.05, 1.8, 0.8))]
    put("USB-C 16P", pads, (-4.47, -3.65, 4.47, 3.65), 3.26, "USB-C receptacle 16-pin (SMD)", "board connectors",
        "USB 2.0 Type-C receptacle, 16 contacts on 12 pads; the lower edge goes on the board's edge.", "usb c type-c receptacle", shell(mouth=(8.3, 2.5, 0.4)), "typical")
    pads = [Pad(str(i + 1), -1.3 + 0.65 * i, 2.7, 0.4, 1.35) for i in range(5)] + [Pad("SH", s * 3.6, 0.0, 1.4, 1.9, True, 0.7, 0.5) for s in (-1, 1)] \
        + [Pad("SH", s * 2.5, 2.55, 1.05, 1.25, True, 0.65) for s in (-1, 1)]
    put("Micro-USB B", pads, (-3.75, -2.5, 3.75, 2.5), 2.5, "Micro-USB B receptacle (SMD)", "board connectors", "Micro-USB B receptacle, 5 contacts, 0.65 mm.",
        "micro usb", shell(mouth=(6.9, 1.8, 0.35)), "typical")
    pads = [Pad(str(i + 1), x, 0, 1.6, 1.6, i > 0, 0.95) for i, x in enumerate((-3.5, -1.0, 1.0, 3.5))] + [Pad("SH", s * 6.57, -2.71, 3.4, 3.4, True, 2.3) for s in (-1, 1)]
    put("USB-A", pads, (-7.0, -12.0, 7.0, 1.1), 7.0, "USB-A receptacle (THT)", "board connectors", "USB-A receptacle, lying; the lower edge goes on the board's edge.",
        "usb a host", shell(mouth=(12.5, 5.1, 0.95)), "typical")
    pads = [Pad("1", 1.25, 0, 1.7, 1.7, False, 1.0), Pad("2", -1.25, 0, 1.7, 1.7, True, 1.0), Pad("3", -1.25, -2.0, 1.7, 1.7, True, 1.0), Pad("4", 1.25, -2.0, 1.7, 1.7, True, 1.0)] \
        + [Pad("SH", s * 6.02, -4.71, 3.5, 3.5, True, 2.3) for s in (-1, 1)]
    put("USB-B", pads, (-6.0, -14.5, 6.0, 1.5), 11.0, "USB-B receptacle (THT)", "board connectors", "USB-B receptacle; the lower edge goes on the board's edge.",
        "usb b printer", shell(mouth=(8.5, 7.8, 1.5)), "typical")

    def jack(m):
        m.pins(1.5, 3.5)
        m.block(0, 11.0, "black")
        x0, y0, x1, y1 = m.pk.body
        m.p.hole(6.4, 9.0, (x0 - 0.1, (y0 + y1) / 2, 6.5), "X")
        m.p.cyl(2.0, 9.0, (x0, (y0 + y1) / 2, 6.5), "X", "metal", "Centre pin")
    put("DC jack 5.5x2.1", [Pad("1", 0, 0, 2.2, 4.2, False, 1.1, 1.9), Pad("2", -6.0, 0, 2.2, 4.0, True, 1.1, 1.7), Pad("3", -3.0, -4.7, 4.0, 2.2, True, 1.1, 1.7)],
        (-13.7, -4.5, 0.8, 4.5), 11.0, "DC barrel jack 5.5 × 2.1 (PCB)", "board connectors",
        "Barrel jack (DC-005): 1 centre pin, 2 sleeve, 3 switched sleeve; plug enters on the left.", "dc barrel jack power 5.5 2.1", jack, "typical")

    def xt(m, d, h):
        m.pins(h * 0.7, 3.0, d, "gold")
        m.block(0, h, "yellow")
    put("XT30 vertical", [Pad("1", -2.5, 0, 3.4, 3.4, False, 1.8), Pad("2", 2.5, 0, 3.4, 3.4, True, 1.8)], (-5.1, -2.6, 5.1, 2.6), 10.5, "XT30 connector (PCB)",
        "connectors", "XT30 board connector, pins 5 mm apart; 1 is −, 2 is + (check the marking on yours).", "xt30 power", lambda m: xt(m, 1.6, 10.5), "typical")
    put("XT60 vertical", [Pad("1", -3.6, 0, 6.0, 6.0, False, 4.5), Pad("2", 3.6, 0, 6.0, 6.0, True, 4.5)], (-7.8, -4.05, 7.8, 4.05), 16.0, "XT60 connector (PCB)",
        "connectors", "XT60 board connector, pins 7.2 mm apart; 1 is −, 2 is + (check the marking on yours).", "xt60 power battery", lambda m: xt(m, 4.2, 16.0), "typical")


# ------------------------------------------------------------------------------------------ switches, relays, controls, modules
def _electromech():
    def put(name, pads, body, h, label, cat, fam, desc, tags, build, source="typical", half=None, marks=()):
        pk = _finish(Package(name, pads, body, h, source, half, mount="THT" if any(q.drill for q in pads) else "SMD"), marks, keep_origin=half is not None)
        m = Model(pk, label, cat, fam, desc, tags)
        build(m)
        return pk

    def tact(s, base, plunger, h):
        def go(m):
            if m.pk.mount == "THT":
                m.pins(0.8, 3.0, 0.7)
            else:
                m.gull(0.2, z=0.6)
            m.block(0.1, base - 0.1, "black", "Base")
            m.block(base, 0.3, "metal", "Cover", 0.05)
            m.p.cyl(plunger, h - base - 0.3, (0, 0, base + 0.3), "Z", "black", "Plunger")
        return go
    # Omron B3F: holes 6.5 x 4.5 mm; the two legs 6.5 mm apart are one terminal
    legs = lambda x, y, w, h, d: [Pad("1", -x, y, w, h, bool(d), d), Pad("1", x, y, w, h, bool(d), d), Pad("2", -x, -y, w, h, bool(d), d), Pad("2", x, -y, w, h, bool(d), d)]
    put("Tactile 6x6 THT", legs(3.25, 2.25, 2.0, 2.0, 1.0), (-3, -3, 3, 3), 5.0, "Tactile switch 6 × 6 × 5 mm", SW, "tactile switches",
        "Through-hole push button; the legs 6.5 mm apart are joined.", "tactile switch push button", tact(6, 3.5, 3.5, 5.0), "datasheet", (4.5, 3.6))
    put("Tactile 6x6 SMD", legs(4.55, 2.25, 1.8, 1.2, 0), (-3, -3, 3, 3), 4.3, "Tactile switch 6 × 6 mm SMD", SW, "tactile switches",
        "Surface-mount push button; the legs on one line across the body are joined.", "tactile switch push button smd", tact(6, 3.5, 3.5, 4.3))
    put("Tactile 12x12 THT", legs(6.25, 2.5, 2.2, 2.2, 1.2), (-6, -6, 6, 6), 7.3, "Tactile switch 12 × 12 × 7.3 mm", SW, "tactile switches",
        "12 mm push button; the legs 12.5 mm apart are joined.", "tactile switch 12mm", tact(12, 4.0, 6.5, 7.3))

    def slide(m):
        m.pins(0.5, 3.0, 0.5)
        m.block(0.2, 3.5, "metal")
        m.p.box(2.0, 1.5, 4.0, (-3.0, -0.75, 3.7), "black", "Slider")
    put("Slide switch SS12D00", [Pad(str(i + 1), -2.5 + 2.5 * i, 0, 1.6, 1.8, i > 0, 0.9) for i in range(3)], (-4.3, -1.8, 4.3, 1.8), 7.7, "Slide switch SS12D00", SW, "switches",
        "SPDT slide switch, 3 pins 2.5 mm apart; pin 2 is common.", "slide switch spdt", slide)

    def toggle(m):
        m.pins(0.5, 4.0, 1.0)
        m.block(0.3, 10.0, "blue")
        m.p.cyl(6.0, 9.0, (0, 0, 10.3), "Z", "metal", "Bush")
        m.p.cyl(3.0, 10.0, (0, 0, 19.3), "Z", "metal", "Lever")
    put("Toggle switch MTS-102", [Pad(str(i + 1), -4.7 + 4.7 * i, 0, 2.6, 2.6, i > 0, 1.7) for i in range(3)], (-6.5, -4.0, 6.5, 4.0), 29.3, "Toggle switch MTS-102 on board", SW, "switches",
        "SPDT toggle standing on the board, 3 pins 4.7 mm apart; pin 2 is common.", "toggle switch spdt mts-102", toggle)
    for n in (2, 4, 8):
        def dips(m, n=n):
            m.pins(0.8, 3.0, 0.5)
            m.block(0.4, 4.6, "red")
            for i in range(n):
                y = (n - 1) * P / 2 - i * P
                m.p.box(3.6, 1.2, 0.6, (-1.8, y - 0.6, 5.0), "white", f"Slider {i + 1}")
        per = [Pad(str(i + 1), -3.81, (n - 1) * P / 2 - i * P, 1.6, 1.6, i > 0, 0.8) for i in range(n)] + [Pad(str(n + 1 + i), 3.81, -(n - 1) * P / 2 + i * P, 1.6, 1.6, True, 0.8) for i in range(n)]
        put(f"DIP switch {n}", per, (-4.95, -(n * P / 2 + 0.6), 4.95, n * P / 2 + 0.6), 5.6, f"DIP switch {n} positions", SW, "switches",
            f"{n} switches; switch 1 joins pins 1 and {2 * n}.", "dip switch", dips)

    def enc(m):
        m.pins(0.5, 3.5)
        m.block(0.2, 6.5, "metal")
        cx, cy = (m.pk.body[0] + m.pk.body[2]) / 2, (m.pk.body[1] + m.pk.body[3]) / 2
        m.p.cyl(7.0, 7.0, (cx, cy, 6.7), "Z", "metal", "Bush")
        m.p.cyl(6.0, 8.0, (cx, cy, 13.7), "Z", "metal", "Shaft")
    put("Rotary encoder EC11", [Pad(k, x, -7.5, 2.0, 2.0, k != "A", 1.0) for k, x in (("A", -2.5), ("C", 0), ("B", 2.5))]
        + [Pad(k, x, 7.0, 2.0, 2.0, True, 1.0) for k, x in (("S1", -2.5), ("S2", 2.5))] + [Pad("MP", s * 5.7, 0, 2.4, 3.6, True, 1.4, 1.2) for s in (-1, 1)],
        (-6.0, -6.6, 6.0, 5.9), 21.7, "Rotary encoder EC11 on board", SW, "potentiometers", "EC11 encoder with push switch: A, C (common), B, S1, S2, two mounting lugs.",
        "rotary encoder ec11 knob", enc)

    def pot(m):
        m.pins(0.6, 3.5)
        m.block(0.3, 6.5, "metal")
        cx, cy = 0.0, (m.pk.body[1] + m.pk.body[3]) / 2
        m.p.cyl(7.0, 6.0, (cx, cy, 6.8), "Z", "metal", "Bush")
        m.p.cyl(6.0, 8.2, (cx, cy, 12.8), "Z", "metal", "Shaft")
    put("Potentiometer RV09", [Pad(str(i + 1), -2.5 + 2.5 * i, -7.0, 1.8, 1.8, i > 0, 1.0) for i in range(3)] + [Pad("MP", s * 4.5, 0, 2.4, 3.2, True, 1.4, 0.8) for s in (-1, 1)],
        (-4.9, -5.5, 4.9, 6.0), 21.0, "Potentiometer 9 mm (RV09) on board", SW, "potentiometers", "9 mm pot standing on the board; pin 2 is the wiper, two mounting lugs.",
        "potentiometer pot rotary rv09 rk09", pot)

    def trim(top):
        def go(m):
            m.pins(0.5, 3.0, 0.5)
            m.block(0.2, None, "blue")
            m.p.cyl(2.4, 0.2, (*top, m.pk.height), "Z", "brass", "Screw")
        return go
    put("Trimmer 3296W", [Pad(str(i + 1), -2.54 + P * i, 0, 1.5, 1.8, i > 0, 0.8) for i in range(3)], (-4.77, -2.4, 4.77, 2.4), 10.0, "Trimmer 3296W", SW, "potentiometers",
        "25-turn trimmer, pins 2.54 mm apart; pin 2 is the wiper.", "trimmer pot 3296 multiturn", trim((-3.3, 0.8)))
    put("Trimmer 3362P", [Pad("1", -2.54, 0, 1.5, 1.5, False, 0.8), Pad("2", 0, -2.54, 1.5, 1.5, True, 0.8), Pad("3", 2.54, 0, 1.5, 1.5, True, 0.8)], (-3.3, -4.0, 3.3, 3.0), 4.9,
        "Trimmer 3362P", SW, "potentiometers", "Single-turn square trimmer; pin 2 is the wiper.", "trimmer pot 3362", trim((0, 0)))
    put("Buzzer 12mm", [Pad("1", -3.8, 0, 2.0, 2.0, False, 1.0), Pad("2", 3.8, 0, 2.0, 2.0, True, 1.0)], (-6, -6, 6, 6), 9.5, "Buzzer 12 × 9.5 mm (active)", "Audio", "audio",
        "12 mm buzzer, pins 7.6 mm apart; pin 1 is +.", "buzzer active magnetic", lambda m: (m.pins(0.5, 3.5, 0.6), m.p.cyl(12, 9.5, (0, 0, 0), "Z", "black", "Can"),
                                                                                               m.p.cyl(2.5, 0.05, (0, 0, 9.5), "Z", "grey", "Sound hole")),
        marks=[(-7.2, 2.5, -6.4, 2.5), (-6.8, 2.1, -6.8, 2.9)])
    # Songle SRD drawing: five 1.3 mm holes; seen from the top COM left, coil beside it, contacts right (NC upper, NO lower)
    put("Relay SRD", [Pad("1", 0, 0, 3.0, 3.0, False, 1.3), Pad("2", 1.95, -5.95, 2.5, 2.5, True, 1.3), Pad("5", 1.95, 5.95, 2.5, 2.5, True, 1.3), Pad("3", 14.15, -6.05, 3.0, 3.0, True, 1.3),
                      Pad("4", 14.15, 6.0, 3.0, 3.0, True, 1.3)], (-1.4, -7.8, 17.8, 7.8), 15.8, "Relay SRD on board (5 pins)", "Power and switching", "relays",
        "SPDT power relay (Songle SRD, Omron G5LE layout): 1 COM, 2 and 5 coil, 3 NO, 4 NC.", "relay spdt srd g5le songle", lambda m: (m.pins(0.4, 3.0, 0.9), m.block(0.2, 15.6, "blue")))
    pin16 = [(1, -3.81, 0), (4, -3.81, 3), (6, -3.81, 5), (8, -3.81, 7), (9, 3.81, 7), (11, 3.81, 5), (13, 3.81, 3), (16, 3.81, 0)]
    put("Relay DPDT signal", [Pad(str(n), x, 8.89 - i * P, 1.8, 1.8, n > 1, 1.0) for n, x, i in pin16], (-4.95, -10.1, 4.95, 10.1), 11.5, "Signal relay DPDT (G5V-2 layout)",
        "Power and switching", "relays", "DPDT signal relay on DIP-16 positions: 1, 16 coil; 4, 13 COM; 6, 11 NC; 8, 9 NO.", "relay dpdt signal g5v-2 hfd27",
        lambda m: (m.pins(0.5, 3.0, 0.5), m.block(0.3, 11.2, "white")))

    def fuse(m):
        m.pins(1.0, 3.5, 1.0)
        for i, x in enumerate((-12.0, 4.6)):
            m.p.box(7.4, 6.0, 6.5, (x, -3.0, 0.3), "metal", f"Clip {i + 1}")
            m.p.cut(7.6, 4.4, 5.5, (x - 0.1, -2.2, 1.6))
        m.p.cyl(5.0, 10.0, (-5.0, 0, 4.2), "X", "led_clear", "Glass")
        for i, x in enumerate((-10.0, 5.0)):
            m.p.cyl(5.2, 5.0, (x, 0, 4.2), "X", "metal", f"Cap {i + 1}")
    put("Fuse clips 5x20", [Pad("1", -11.3, 0, 2.6, 2.6, True, 1.3), Pad("2", 11.3, 0, 2.6, 2.6, True, 1.3)], (-12.6, -3.2, 12.6, 3.2), 6.8, "Fuse 5 × 20 mm in PCB clips", PAS, "protection",
        "5 × 20 mm glass fuse in two clips, 22.6 mm apart.", "fuse holder 5x20 clips", fuse)
    put("Transformer PCB 4-pin", [Pad("1", -12.5, 10, 2.5, 2.5, False, 1.3), Pad("2", -12.5, -10, 2.5, 2.5, True, 1.3), Pad("3", 12.5, -10, 2.5, 2.5, True, 1.3),
                                  Pad("4", 12.5, 10, 2.5, 2.5, True, 1.3)], (-16.2, -13.6, 16.2, 13.6), 24.0, "PCB transformer, 4 pins", PAS, "transformers",
        "Encapsulated transformer, 2 VA size: primary 1-2, secondary 4-3. Pin positions differ by maker.", "transformer mains pcb", lambda m: (m.pins(0.4, 3.5, 0.9), m.block(0.2, 23.8, "blue")))
    put("Choke common-mode 4-pin", [Pad("1", -5, 4, 2.0, 2.0, False, 1.1), Pad("2", 5, 4, 2.0, 2.0, True, 1.1), Pad("3", 5, -4, 2.0, 2.0, True, 1.1), Pad("4", -5, -4, 2.0, 2.0, True, 1.1)],
        (-8, -7.5, 8, 7.5), 17.0, "Common-mode choke, 4 pins", PAS, "inductors", "Mains-filter choke: windings 1-2 and 4-3. Pin positions differ by maker.", "choke common mode emi filter",
        lambda m: (m.pins(0.6, 3.5, 0.8), m.block(0.5, 16.5, "black")))

    def seg7(m):
        m.pins(0.6, 3.0, 0.5)
        m.block(0.5, 7.5, "black")
        for i, (x, y, w, h) in enumerate(((-3, 6.4, 6, 1.1), (3, 0.4, 1.1, 5.8), (3, -6.2, 1.1, 5.8), (-3, -7.5, 6, 1.1), (-4.1, -6.2, 1.1, 5.8), (-4.1, 0.4, 1.1, 5.8), (-3, -0.55, 6, 1.1))):
            m.p.box(w, h, 0.05, (x, y, 8.0), "led_red", f"Segment {'ABCDEFG'[i]}")
        m.p.cyl(1.4, 0.05, (5.3, -7.0, 8.0), "Z", "led_red", "Segment DP")
    put("7-segment 0.56in", [Pad(str(i + 1), -5.08 + P * i, -7.62, 1.6, 1.6, i > 0, 0.8) for i in range(5)] + [Pad(str(6 + i), 5.08 - P * i, 7.62, 1.6, 1.6, True, 0.8) for i in range(5)],
        (-6.3, -9.5, 6.3, 9.5), 8.05, "7-segment display 0.56 in on board (1 digit)", LED, "displays", "One 14.2 mm digit, 10 pins (5161 type).", "7-segment display led digit", seg7)

    # ---- modules soldered to a board (Espressif: 18 x 25.5 mm, 1.27 mm pitch)
    def module(name, label, L, y0, y1, pads, desc, tags, h=3.1):
        def go(m):
            dy = m.pk.body[1] - y0
            m.flat(0.05, 0.95, "gold")
            m.block(0.05, 0.8, "pcb_black", "Board")
            m.p.box(L - 2.2, (y1 - y0) * 0.69, h - 0.85, (-(L - 2.2) / 2, y0 + dy + 1.0, 0.85), "metal", "Shield")
        put(name, pads, (-L / 2, y0, L / 2, y1), h, label, IC, "modules", desc, tags, go, marks=[(-L / 2 - 0.1, y1 + 0.1, L / 2 + 0.1, y1 + 0.1)])
    for name, label, nb, ep, exy in (("ESP32-WROOM-32", "ESP32-WROOM-32 for your board", 10, 3.7, (-1.5, 0.7)), ("ESP32-S3-WROOM-1", "ESP32-S3-WROOM-1 for your board", 12, 3.7, (-1.5, 0.7))):
        pads = [Pad(str(i + 1), -8.75, 8.255 - 1.27 * i, 1.5, 0.9) for i in range(14)] \
            + [Pad(str(15 + i), -(nb - 1) * 0.635 + 1.27 * i, -9.5, 0.9, 1.5) for i in range(nb)] \
            + [Pad(str(15 + nb + i), 8.75, -8.255 + 1.27 * i, 1.5, 0.9) for i in range(14)] + [Pad(str(29 + nb), exy[0], exy[1], ep, ep)]
        module(name, label, 18.0, -9.885, 15.615, pads, "Wi-Fi module soldered to your board; keep copper away from the antenna (top end).", "esp32 wifi module wroom")
    pads = [Pad(str(i + 1), -7.6, 7.0 - 2.0 * i, 2.5, 1.0) for i in range(8)] + [Pad(str(9 + i), -5.0 + 2.0 * i, -8.6, 1.0, 1.8) for i in range(6)] \
        + [Pad(str(15 + i), 7.6, -7.0 + 2.0 * i, 2.5, 1.0) for i in range(8)]
    module("ESP-12F", "ESP-12F for your board", 16.0, -8.9, 15.1, pads, "ESP8266 Wi-Fi module, 22 pads, 2 mm pitch; keep copper away from the antenna (top end).", "esp8266 esp-12 wifi module")

    # ---- bare copper: no body
    for d in (1.0, 1.5, 2.0):
        _finish(Package(f"Test pad {d:g} mm", [Pad("1", 0, 0, d, d, True)], (-d / 2, -d / 2, d / 2, d / 2), 0.0))
    for name, d, pad in (("Mounting hole M2", 2.2, 4.4), ("Mounting hole M2.5", 2.7, 5.4), ("Mounting hole M3", 3.2, 6.0), ("Mounting hole M4", 4.3, 8.0)):
        _finish(Package(name, [Pad("1", 0, 0, pad, pad, True, d)], (-pad / 2, -pad / 2, pad / 2, pad / 2), 0.0, mount="THT"))
    pk = put("Test point loop", [Pad("1", 0, 0, 2.0, 2.0, True, 1.1)], (-1.27, -1.27, 1.27, 1.27), 4.5, "Test point loop", CON, "test points", "Wire-loop test point.", "test point probe loop",
             lambda m: (m.pins(0.5, 2.5, 0.8), m.p.cyl(2.5, 1.4, (0, 0, 0.1), "Z", "red", "Bead"), m.p.box(0.6, 2.0, 0.6, (-0.3, -1.0, 3.6), "tin", "Loop"),
                        m.p.box(0.6, 0.6, 2.2, (-0.3, -1.0, 1.4), "tin", "Leg A"), m.p.box(0.6, 0.6, 2.2, (-0.3, 0.4, 1.4), "tin", "Leg B")))


for _f in (_chips, _smd_two, _ics, _transistors, _axial, _radial, _small_multi, _connectors, _electromech):
    _f()


def models() -> list[Part]:
    """Every package's 3D parts, for the parts library."""
    return [m for pk in PACKAGES.values() for m in pk.models.values()]
