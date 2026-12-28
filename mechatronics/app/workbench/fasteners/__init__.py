"""The Fasteners catalogue: screws, bolts, nuts, lock nuts, washers, brass inserts, standoffs, pins,
clips, rivets and threaded rod, kept apart from the parts library.

Two kinds of family:
  * kernel families: the CAD kernel's own standard parts (ISO 4762 cap screws, ISO 7380-1 button
    heads, ISO 10642 countersunk, ISO 4014/4017 hex bolts, ISO 4032 nuts, ISO 7089/7092 washers,
    DIN 127 spring washers, ISO 4026/4027/4028 set screws, ISO 7379 shoulder screws, ISO 8734 dowels
    and the inch series). They are made by the kernel's `parts.insert`, seated in the picked hole
    with a joint, with the length chosen from the hole's stack and threads cosmetic or modelled.
  * built families: everything the kernel lacks (lock nuts, flange nuts, heat-set brass inserts,
    standoffs, rivet nuts, circlips, e-clips, spring and cotter pins, blind rivets, T-nuts, pan and
    self-tapping screws, thumb screws, eye bolts, threaded rod …), modelled here from their
    standards' tables and built to STEP at install time.

Conventions of the built parts (as the kernel's): the seating plane is z = 0 and +Z points from the
shank's tip toward the head. A screw's head sits on z = 0 with its shank going down; a nut, washer
or standoff sits on z = 0 going up; an insert or rivet nut's top is flush at z = 0, its body going
down into the hole.

Dimensions are the standards' nominal values. `source` says how sure each family is: "standard"
(its ISO/DIN table), "typical" (makers differ by a few tenths: check the supplier's sheet before a
tight fit, as for heat-set inserts and T-nuts).
"""
from __future__ import annotations

import math
import re
from functools import lru_cache

from ..parts.build import Part

CAT = "Fasteners"

# ------------------------------------------------------------------------------------------ shared data
PITCH = {1.6: 0.35, 2: 0.4, 2.5: 0.45, 3: 0.5, 4: 0.7, 5: 0.8, 6: 1.0, 8: 1.25, 10: 1.5, 12: 1.75, 14: 2.0, 16: 2.0, 20: 2.5}
TAP_DRILL = {2: 1.6, 2.5: 2.05, 3: 2.5, 4: 3.3, 5: 4.2, 6: 5.0, 8: 6.8, 10: 8.5, 12: 10.2, 16: 14.0}
# ISO 273 clearance holes: fine, medium, coarse
CLEARANCE = {2: (2.2, 2.4, 2.6), 2.5: (2.7, 2.9, 3.1), 3: (3.2, 3.4, 3.6), 4: (4.3, 4.5, 4.8), 5: (5.3, 5.5, 5.8), 6: (6.4, 6.6, 7.0),
             8: (8.4, 9.0, 10.0), 10: (10.5, 11.0, 12.0), 12: (13.0, 13.5, 14.5), 16: (17.0, 17.5, 18.5)}
# Tightening torque, N·m, property class 8.8, µ = 0.14 (VDI 2230 tables, rounded)
TORQUE_88 = {2: 0.35, 2.5: 0.7, 3: 1.3, 4: 3.0, 5: 5.9, 6: 10.1, 8: 24.6, 10: 48, 12: 84, 16: 206}


def M(d) -> str:
    return f"M{d:g}"


def minor(d) -> float:
    """The internal thread's minor diameter (ISO 724 D1 = D - 1.0825 P), what a nut's bore is drilled to."""
    return round(d - 1.0825 * PITCH.get(d, 0.15 * d), 3)


def holes_for(d) -> dict:
    """Recommended holes for a metric screw of size d."""
    out = {}
    if d in CLEARANCE:
        f, m, c = CLEARANCE[d]
        out["clearance_mm"] = {"fine": f, "medium": m, "coarse": c}
    if d in TAP_DRILL:
        out["tap_drill_mm"] = TAP_DRILL[d]
    if d in TORQUE_88:
        out["torque_8.8_Nm"] = TORQUE_88[d]
    return out


# ------------------------------------------------------------------------------------------ the catalogue
class Family:
    def __init__(self, key, name, category, standard, sizes, lengths=None, kernel=None, build=None, source="standard",
                 notes="", hole=None, sizes_of=None):
        self.key, self.name, self.category, self.standard = key, name, category, standard
        self.sizes = sizes                  # {size label: dims dict}
        self.lengths = lengths              # {size label: [lengths]} or None
        self.kernel = kernel                # kernel family key for parts.insert, or None
        self.build = build                  # builder(part, size_label, dims, length)
        self.source, self.notes = source, notes
        self.hole = hole                    # function(size_label, dims, length) -> recommended hole info

    def items(self):
        for s, dims in self.sizes.items():
            for L in (self.lengths or {}).get(s, [None]):
                yield s, dims, L

    def part_name(self, s, L):
        return f"{self.name} {s}" + (f" × {L:g}" if L is not None else "")

    def part_id(self, s, L):
        base = f"{self.key}-{s.lower().replace(' ', '').replace('/', '-').replace('.', 'p')}"
        return base + (f"x{L:g}".replace(".", "p") if L is not None else "")

    def make(self, s, L) -> Part:
        dims = self.sizes[s]
        p = Part(self.part_name(s, L), CAT, self.name, self.notes, self.source, "", f"fastener {self.key} {s}", pid=self.part_id(s, L))
        self.build(p, s, dims, L)
        return p

    def record(self):
        sizes = []
        for s, dims in self.sizes.items():
            entry = {"size": s, "dims": dims, "lengths": (self.lengths or {}).get(s)}
            if self.hole:
                entry["holes"] = self.hole(s, dims)
            sizes.append(entry)
        return {"key": self.key, "name": self.name, "category": self.category, "standard": self.standard, "kernel": self.kernel,
                "source": self.source, "notes": self.notes, "sizes": sizes}


def _d(label: str) -> float:
    """The nominal diameter of a size label ("M3" -> 3, "ST3.5" -> 3.5, "Ø4" -> 4, "K30" -> 3.0)."""
    t = label.replace("ST", "").replace("Ø", "").replace("M", "").split()[0]
    if t.startswith("K"):
        return int(t[1:]) / 10
    return float(t)


def screw_holes(s, dims):
    return holes_for(_d(s))


def lens(lo, hi, choices=(3, 4, 5, 6, 8, 10, 12, 14, 16, 18, 20, 25, 30, 35, 40, 45, 50, 55, 60, 70, 80, 90, 100)):
    return [L for L in choices if lo <= L <= hi]


# ------------------------------------------------------------------------------------------ geometry helpers
def chamfer_hex(p: Part, s, z0, z1, top=True, bottom=True):
    """The 30° chamfer that rounds a hex's corners off at its faces (as on every nut and bolt head)."""
    R = s / math.sqrt(3) + 0.3
    r0 = 0.95 * s / 2
    rise = (R - r0) * math.tan(math.radians(30))
    if top:
        p.revolve([(r0, z1 + 0.01), (R + 0.01, z1 + 0.01), (R + 0.01, z1 - rise)], (0, 0, 0), op="cut")
    if bottom:
        p.revolve([(r0, z0 - 0.01), (R + 0.01, z0 - 0.01), (R + 0.01, z0 + rise)], (0, 0, 0), op="cut")


def bore(p: Part, d, z0, z1, thread_minor=True, countersink=True):
    """A threaded bore (drilled to the minor diameter) from z0 to z1, its mouths countersunk 90°."""
    dd = minor(d) if thread_minor else d
    p.hole(dd, z1 - z0 + 0.4, (0, 0, z0 - 0.2))
    if countersink:
        c = (d - dd) / 2 + 0.15
        p.revolve([(dd / 2 - 0.01, z1 + 0.01), (dd / 2 + c, z1 + 0.01), (dd / 2 - 0.01, z1 - c)], (0, 0, 0), op="cut")
        p.revolve([(dd / 2 - 0.01, z0 - 0.01), (dd / 2 + c, z0 - 0.01), (dd / 2 - 0.01, z0 + c)], (0, 0, 0), op="cut")


def shank(p: Part, d, L, color, tip="chamfer", from_z=0.0, name="Shank"):
    """A shank of nominal diameter d going down from from_z by L, with a chamfered (ISO 4753) or pointed tip."""
    if tip == "point":
        cone_h = min(1.6 * d, L * 0.4)
        p.cyl(d, L - cone_h, (0, 0, from_z - (L - cone_h)), "Z", color, name)
        p.cone(d * 0.35, d, cone_h, (0, 0, from_z - L), color, "Point")
        return
    p.cyl(d, L, (0, 0, from_z - L), "Z", color, name)
    if tip == "chamfer":
        c = min(0.6 * PITCH.get(d, 0.15 * d) + 0.1, d * 0.2)
        p.revolve([(d / 2 - c, from_z - L - 0.01), (d / 2 + 0.01, from_z - L - 0.01), (d / 2 + 0.01, from_z - L + c)], (0, 0, 0), op="cut")


def star(n, r_out, r_in, phase=0.0):
    pts = []
    for i in range(2 * n):
        a = math.pi * i / n + phase
        r = r_out if i % 2 == 0 else r_in
        pts.append((r * math.cos(a), r * math.sin(a)))
    return pts


def knurl(p: Part, od, h, z, color, name, teeth=None):
    """A straight-knurled band: a toothed prism of outer diameter od."""
    n = teeth or max(12, int(od * 4))
    return p.prism(star(n, od / 2, od / 2 - min(0.35, od * 0.05)), h, z, color, name)


def recess(p: Part, kind, dk, k, z_top):
    """The drive in a head's top: cross (Phillips), hexalobular (Torx) or slot."""
    depth = k * 0.55
    if kind == "cross":
        w, l = dk * 0.12, dk * 0.55
        p.cut(l, w, depth + 0.1, (0, 0, z_top - depth / 2 + 0.05), center=True)
        p.cut(w, l, depth + 0.1, (0, 0, z_top - depth / 2 + 0.05), center=True)
    elif kind == "torx":
        r = dk * 0.2
        sk = p._sketch("XY", z_top - depth)
        p._loop(star(6, r, r * 0.72, math.pi / 6))
        p.cmds.append({"command": "sketch.finish", "params": {}})
        p.cmds.append({"command": "solid.extrude", "params": {"sketch": sk, "distance": round(depth + 0.05, 4), "operation": "cut"}})
    elif kind == "slot":
        p.cut(dk + 1, dk * 0.16, depth + 0.1, (0, 0, z_top - depth / 2 + 0.05), center=True)


def pan_head(p: Part, dk, k, color, name="Head"):
    """A pan head: straight side for 70 % of its height, the top rounded off."""
    prof = [(0, 0), (dk / 2, 0), (dk / 2, k * 0.7)]
    for a in range(10, 91, 10):
        t = math.radians(a)
        prof.append(((dk / 2) * math.cos(t), k * 0.7 + k * 0.3 * math.sin(t)))
    prof.append((0, k))
    p.revolve(prof, (0, 0, 0), color, name)


# ------------------------------------------------------------------------------------------ screws (built)
PAN_7045 = {"M2": {"dk": 4.0, "k": 1.6}, "M2.5": {"dk": 5.0, "k": 2.0}, "M3": {"dk": 5.6, "k": 2.4}, "M4": {"dk": 8.0, "k": 3.1},
            "M5": {"dk": 9.5, "k": 3.7}, "M6": {"dk": 12.0, "k": 4.6}}
FLANGED_BUTTON = {"M3": {"dk": 5.7, "dc": 6.9, "k": 1.65, "key": 2}, "M4": {"dk": 7.6, "dc": 9.4, "k": 2.2, "key": 2.5},
                  "M5": {"dk": 9.5, "dc": 11.8, "k": 2.75, "key": 3}, "M6": {"dk": 10.5, "dc": 13.6, "k": 3.3, "key": 4},
                  "M8": {"dk": 14.0, "dc": 17.8, "k": 4.4, "key": 5}}
LOW_HEAD = {"M3": {"dk": 5.5, "k": 2.0, "key": 2}, "M4": {"dk": 7.0, "k": 2.8, "key": 2.5}, "M5": {"dk": 8.5, "k": 3.5, "key": 3},
            "M6": {"dk": 10.0, "k": 4.0, "key": 4}, "M8": {"dk": 13.0, "k": 5.0, "key": 5}}
ST_7981 = {"ST2.2": {"d": 2.2, "dk": 4.2, "k": 1.6}, "ST2.9": {"d": 2.9, "dk": 5.6, "k": 2.4}, "ST3.5": {"d": 3.5, "dk": 6.9, "k": 2.6},
           "ST4.2": {"d": 4.2, "dk": 8.2, "k": 3.1}, "ST4.8": {"d": 4.8, "dk": 9.5, "k": 3.7}}
PLASTIC = {"K25": {"d": 2.5, "dk": 5.0, "k": 1.9}, "K30": {"d": 3.0, "dk": 6.0, "k": 2.2}, "K35": {"d": 3.5, "dk": 7.0, "k": 2.6},
           "K40": {"d": 4.0, "dk": 8.0, "k": 3.0}, "K50": {"d": 5.0, "dk": 10.0, "k": 3.7}}
THUMB_464 = {"M3": {"dk": 12, "k": 7.5, "dc": 6, "c": 2.5}, "M4": {"dk": 16, "k": 9, "dc": 8, "c": 3.5}, "M5": {"dk": 20, "k": 11, "dc": 10, "c": 4},
             "M6": {"dk": 24, "k": 12, "dc": 12, "c": 5}, "M8": {"dk": 30, "k": 15, "dc": 16, "c": 6}}
EYE_580 = {"M6": {"ring_id": 16, "ring_od": 28, "collar": 16, "collar_h": 5, "thread": 11}, "M8": {"ring_id": 20, "ring_od": 36, "collar": 20, "collar_h": 6, "thread": 13},
           "M10": {"ring_id": 25, "ring_od": 45, "collar": 25, "collar_h": 8, "thread": 17}, "M12": {"ring_id": 30, "ring_od": 54, "collar": 30, "collar_h": 10, "thread": 20.5}}


def _pan(drive):
    def build(p, s, dims, L):
        d = _d(s)
        pan_head(p, dims["dk"], dims["k"], "steel")
        recess(p, drive, dims["dk"], dims["k"], dims["k"])
        shank(p, d, L, "steel")
    return build


def _flanged_button(p, s, dims, L):
    d = _d(s)
    p.cyl(dims["dc"], 0.35 * dims["k"], (0, 0, 0), "Z", "black", "Flange")
    prof = [(0, 0)] + [(dims["dk"] / 2 * math.cos(math.radians(a)), dims["k"] * math.sin(math.radians(a))) for a in range(0, 91, 15)]
    p.revolve(prof, (0, 0, 0), "black", "Head")
    p.hex_socket(dims["key"], dims["k"] * 0.6, (0, 0, dims["k"]))
    shank(p, d, L, "black")


def _low_head(p, s, dims, L):
    d = _d(s)
    p.cyl(dims["dk"], dims["k"], (0, 0, 0), "Z", "black", "Head")
    p.hex_socket(dims["key"], dims["k"] * 0.6, (0, 0, dims["k"]))
    shank(p, d, L, "black")


def _self_tap(p, s, dims, L):
    pan_head(p, dims["dk"], dims["k"], "steel")
    recess(p, "cross", dims["dk"], dims["k"], dims["k"])
    shank(p, dims["d"], L, "steel", tip="point")


def _plastic(p, s, dims, L):
    pan_head(p, dims["dk"], dims["k"], "black")
    recess(p, "torx", dims["dk"], dims["k"], dims["k"])
    shank(p, dims["d"], L, "black", tip="chamfer")


def _thumb(p, s, dims, L):
    d = _d(s)
    knurl(p, dims["dk"], dims["k"] - dims["c"], dims["c"], "steel", "Head")
    p.cyl(dims["dc"], dims["c"], (0, 0, 0), "Z", "steel", "Collar")
    shank(p, d, L, "steel")


def _eye(p, s, dims, L):
    d = _d(s)
    wire = (dims["ring_od"] - dims["ring_id"]) / 2
    Rm = (dims["ring_od"] + dims["ring_id"]) / 4
    p.cyl(dims["collar"], dims["collar_h"], (0, 0, 0), "Z", "steel", "Collar")
    # the ring stands upright above the collar: a disc in the XZ plane with the eye cut through it
    zc = dims["collar_h"] + Rm + wire * 0.35
    disc = [(math.cos(math.radians(a)) * dims["ring_od"] / 2, zc + math.sin(math.radians(a)) * dims["ring_od"] / 2) for a in range(0, 360, 10)]
    p.side_prism(disc, wire, "steel", "Ring")
    p.hole(dims["ring_id"], wire + 2, (0, -wire / 2 - 1, zc), axis="Y")
    shank(p, d, dims["thread"], "steel")


def _rod(p, s, dims, L):
    d = _d(s)
    shank(p, d, L, "steel", tip="chamfer", from_z=L)
    c = min(0.6 * PITCH.get(d, 0.15 * d) + 0.1, d * 0.2)
    p.revolve([(d / 2 - c, L + 0.01), (d / 2 + 0.01, L + 0.01), (d / 2 + 0.01, L - c)], (0, 0, 0), op="cut")


# ------------------------------------------------------------------------------------------ nuts (built)
NYLOC_THIN = {"M2": {"s": 4, "h": 2.8, "m": 1.6}, "M2.5": {"s": 5, "h": 3.0, "m": 2.0}, "M3": {"s": 5.5, "h": 4.0, "m": 2.4},
              "M4": {"s": 7, "h": 5.0, "m": 2.9}, "M5": {"s": 8, "h": 5.0, "m": 3.2}, "M6": {"s": 10, "h": 6.0, "m": 4.0},
              "M8": {"s": 13, "h": 8.0, "m": 5.5}, "M10": {"s": 16, "h": 10.0, "m": 6.5}, "M12": {"s": 18, "h": 12.0, "m": 8.0}}
NYLOC_REG = {"M3": {"s": 5.5, "h": 4.5, "m": 3.1}, "M4": {"s": 7, "h": 6.0, "m": 4.4}, "M5": {"s": 8, "h": 6.8, "m": 4.9},
             "M6": {"s": 10, "h": 8.0, "m": 5.6}, "M8": {"s": 13, "h": 9.5, "m": 7.0}, "M10": {"s": 16, "h": 11.9, "m": 8.7},
             "M12": {"s": 18, "h": 14.9, "m": 10.8}}
FLANGE_6923 = {"M4": {"s": 7, "dc": 9.8, "m": 5.0, "c": 1.0}, "M5": {"s": 8, "dc": 11.8, "m": 5.0, "c": 1.0}, "M6": {"s": 10, "dc": 14.2, "m": 6.0, "c": 1.1},
               "M8": {"s": 13, "dc": 17.9, "m": 8.0, "c": 1.2}, "M10": {"s": 15, "dc": 21.8, "m": 10.0, "c": 1.5}, "M12": {"s": 18, "dc": 26.0, "m": 12.0, "c": 1.8}}
THIN_4035 = {"M2": {"s": 4, "m": 1.2}, "M2.5": {"s": 5, "m": 1.6}, "M3": {"s": 5.5, "m": 1.8}, "M4": {"s": 7, "m": 2.2}, "M5": {"s": 8, "m": 2.7},
             "M6": {"s": 10, "m": 3.2}, "M8": {"s": 13, "m": 4.0}, "M10": {"s": 16, "m": 5.0}, "M12": {"s": 18, "m": 6.0}}
WING_315 = {"M3": {"e": 16, "h": 8, "hub": 6}, "M4": {"e": 20, "h": 10.5, "hub": 7}, "M5": {"e": 26, "h": 13, "hub": 9}, "M6": {"e": 32, "h": 17, "hub": 11},
            "M8": {"e": 38, "h": 20.5, "hub": 13}, "M10": {"e": 48, "h": 25, "hub": 16}}
SQUARE_562 = {"M3": {"s": 5.5, "m": 1.8}, "M4": {"s": 7, "m": 2.2}, "M5": {"s": 8, "m": 2.7}, "M6": {"s": 10, "m": 3.2}, "M8": {"s": 13, "m": 4.0}}
SQUARE_557 = {"M5": {"s": 8, "m": 4.0}, "M6": {"s": 10, "m": 5.0}, "M8": {"s": 13, "m": 6.5}, "M10": {"s": 17, "m": 8.0}, "M12": {"s": 19, "m": 10.0}}
ACORN_1587 = {"M3": {"s": 5.5, "h": 7.0, "m": 2.4}, "M4": {"s": 7, "h": 8.0, "m": 3.2}, "M5": {"s": 8, "h": 10.0, "m": 4.0}, "M6": {"s": 10, "h": 12.0, "m": 5.0},
              "M8": {"s": 13, "h": 15.0, "m": 6.5}, "M10": {"s": 17, "h": 18.0, "m": 8.0}, "M12": {"s": 19, "h": 22.0, "m": 10.0}}
COUPLING_6334 = {"M4": {"s": 7, "L": 12}, "M5": {"s": 8, "L": 15}, "M6": {"s": 10, "L": 18}, "M8": {"s": 13, "L": 24}, "M10": {"s": 17, "L": 30},
                 "M12": {"s": 19, "L": 36}}
THUMB_NUT_466 = {"M3": {"dk": 12, "h": 7.5, "dc": 6, "c": 2.5}, "M4": {"dk": 16, "h": 9.5, "dc": 8, "c": 3.5}, "M5": {"dk": 20, "h": 11.5, "dc": 10, "c": 4},
                 "M6": {"dk": 24, "h": 15, "dc": 12, "c": 5}, "M8": {"dk": 30, "h": 18, "dc": 16, "c": 6}}
THUMB_NUT_467 = {"M3": {"dk": 12, "h": 2.5}, "M4": {"dk": 16, "h": 3.5}, "M5": {"dk": 20, "h": 4}, "M6": {"dk": 24, "h": 5}, "M8": {"dk": 30, "h": 6}}
# T-nuts for slotted aluminium extrusion: slot width, nut length, body width (in the cavity), body height, neck height
TNUT = {"2020 slot 6 M3": {"slot": 6.0, "L": 10.0, "W": 10.0, "H": 3.0, "neck": 1.8, "d": 3}, "2020 slot 6 M4": {"slot": 6.0, "L": 10.0, "W": 10.0, "H": 3.0, "neck": 1.8, "d": 4},
        "2020 slot 6 M5": {"slot": 6.0, "L": 10.0, "W": 10.0, "H": 3.0, "neck": 1.8, "d": 5},
        "3030 slot 8 M4": {"slot": 8.0, "L": 14.0, "W": 14.0, "H": 4.0, "neck": 2.2, "d": 4}, "3030 slot 8 M5": {"slot": 8.0, "L": 14.0, "W": 14.0, "H": 4.0, "neck": 2.2, "d": 5},
        "3030 slot 8 M6": {"slot": 8.0, "L": 14.0, "W": 14.0, "H": 4.0, "neck": 2.2, "d": 6},
        "4040 slot 8 M5": {"slot": 8.0, "L": 16.0, "W": 16.0, "H": 5.0, "neck": 4.3, "d": 5}, "4040 slot 8 M6": {"slot": 8.0, "L": 16.0, "W": 16.0, "H": 5.0, "neck": 4.3, "d": 6},
        "4040 slot 8 M8": {"slot": 8.0, "L": 16.0, "W": 16.0, "H": 5.0, "neck": 4.3, "d": 8}}


def _hex_nut_body(p, s, z0, h, color="steel", name="Nut"):
    p.hexagon(s, h, (0, 0, z0), color, name)
    chamfer_hex(p, s, z0, z0 + h)


def _nyloc(p, sz, dims, L):
    d = _d(sz)
    s, h, m = dims["s"], dims["h"], dims["m"]
    _hex_nut_body(p, s, 0, m)
    # the crown that holds the nylon ring, its edge turned round
    p.hexagon(s, h - m, (0, 0, m), "steel", "Crown")
    p.revolve([(0.86 * s / 2, h + 0.01), (s, h + 0.01), (s, m + 0.15)], (0, 0, 0), op="cut")
    chamfer_hex(p, s, 0, m, top=False)
    bore(p, d, 0, h)
    p.ring(min(0.86 * s, d * 1.55), d * 0.94, (h - m) * 0.55, (0, 0, m + (h - m) * 0.25), "blue", "Nylon ring")


def _flange_nut(p, sz, dims, L):
    d = _d(sz)
    p.cyl(dims["dc"], dims["c"], (0, 0, 0), "Z", "steel", "Flange")
    p.cone(dims["dc"], dims["s"] * 0.95, dims["c"] * 0.6, (0, 0, dims["c"]), "steel", "Fillet")
    _hex_nut_body(p, dims["s"], dims["c"], dims["m"] - dims["c"])
    bore(p, d, 0, dims["m"])


def _thin_nut(p, sz, dims, L):
    d = _d(sz)
    _hex_nut_body(p, dims["s"], 0, dims["m"])
    bore(p, d, 0, dims["m"])


def _wing(p, sz, dims, L):
    d = _d(sz)
    hub_h = dims["h"] * 0.45
    p.cone(dims["hub"] * 1.25, dims["hub"], hub_h, (0, 0, 0), "steel", "Hub")
    e, h = dims["e"], dims["h"]
    t = max(1.2, d * 0.35)
    wing = [(dims["hub"] * 0.35, 0.3 * hub_h), (e / 2 - 0.25 * e * 0.15, 0.55 * h), (e / 2, 0.8 * h), (e / 2 - 0.12 * e, h),
            (dims["hub"] * 0.55, hub_h)]
    p.side_prism(wing, t, "steel", "Wing A")
    p.side_prism([(-x, z) for x, z in wing], t, "steel", "Wing B")
    bore(p, d, 0, hub_h)


def _square(p, sz, dims, L):
    d = _d(sz)
    s, m = dims["s"], dims["m"]
    p.prism([(-s / 2, -s / 2), (s / 2, -s / 2), (s / 2, s / 2), (-s / 2, s / 2)], m, 0, "steel", "Nut")
    bore(p, d, 0, m)


def _acorn(p, sz, dims, L):
    d = _d(sz)
    s, h, m = dims["s"], dims["h"], dims["m"] + 0.5 * d
    _hex_nut_body(p, s, 0, m)
    R = s / 2 * 0.95
    dome = [(0, m), (R, m)] + [(R * math.cos(math.radians(a)), m + (h - m) * math.sin(math.radians(a))) for a in range(10, 91, 10)] + [(0, h)]
    p.revolve(dome, (0, 0, 0), "steel", "Dome")
    p.hole(minor(d), m + 0.2, (0, 0, -0.1))


def _coupling(p, sz, dims, L):
    d = _d(sz)
    _hex_nut_body(p, dims["s"], 0, dims["L"])
    bore(p, d, 0, dims["L"])


def _thumb_nut_high(p, sz, dims, L):
    d = _d(sz)
    p.cyl(dims["dc"], dims["c"], (0, 0, 0), "Z", "steel", "Collar")
    knurl(p, dims["dk"], dims["h"] - dims["c"], dims["c"], "steel", "Knurl")
    bore(p, d, 0, dims["h"])


def _thumb_nut_thin(p, sz, dims, L):
    d = _d(sz)
    knurl(p, dims["dk"], dims["h"], 0, "steel", "Knurl")
    bore(p, d, 0, dims["h"])


def _tnut(p, sz, dims, L):
    """A hammer-head T-nut seen from its slot side: the neck fills the slot opening at z = 0 to its
    neck height, the wide body sits in the profile's cavity below."""
    d, slot, Ln, W, H, neck = dims["d"], dims["slot"], dims["L"], dims["W"], dims["H"], dims["neck"]
    body = [(-W / 2, -neck), (W / 2, -neck), (W / 2 - H * 0.6, -neck - H), (-W / 2 + H * 0.6, -neck - H)]
    p.side_prism(body, Ln, "steel", "Body")
    p.box(slot - 0.4, Ln, neck, (0, 0, -neck / 2), "steel", "Neck", center=True)
    p.hole(minor(d), neck + H + 1, (0, 0, -neck - H - 0.5))


# ------------------------------------------------------------------------------------------ washers (built)
LARGE_7093 = {"M3": {"d1": 3.2, "d2": 9, "h": 0.8}, "M4": {"d1": 4.3, "d2": 12, "h": 1.0}, "M5": {"d1": 5.3, "d2": 15, "h": 1.2},
              "M6": {"d1": 6.4, "d2": 18, "h": 1.6}, "M8": {"d1": 8.4, "d2": 24, "h": 2.0}, "M10": {"d1": 10.5, "d2": 30, "h": 2.5},
              "M12": {"d1": 13, "d2": 37, "h": 3.0}}
SERRATED_6798 = {"M3": {"d1": 3.2, "d2": 6, "h": 0.4, "n": 9}, "M4": {"d1": 4.3, "d2": 8, "h": 0.5, "n": 9}, "M5": {"d1": 5.3, "d2": 10, "h": 0.6, "n": 9},
                 "M6": {"d1": 6.4, "d2": 11, "h": 0.7, "n": 9}, "M8": {"d1": 8.4, "d2": 15, "h": 0.8, "n": 11}, "M10": {"d1": 10.5, "d2": 18, "h": 0.9, "n": 11},
                 "M12": {"d1": 13, "d2": 20.5, "h": 1.0, "n": 12}}
WEDGE_LOCK = {"M3": {"d1": 3.4, "d2": 7.0, "h": 1.8}, "M4": {"d1": 4.4, "d2": 7.6, "h": 1.8}, "M5": {"d1": 5.4, "d2": 9.0, "h": 1.8},
              "M6": {"d1": 6.5, "d2": 10.8, "h": 2.5}, "M8": {"d1": 8.7, "d2": 13.5, "h": 2.5}, "M10": {"d1": 10.7, "d2": 16.6, "h": 3.4},
              "M12": {"d1": 13.0, "d2": 19.5, "h": 3.4}}
NYLON_WASHER = {"M2": {"d1": 2.2, "d2": 5, "h": 0.5}, "M2.5": {"d1": 2.7, "d2": 6, "h": 0.5}, "M3": {"d1": 3.2, "d2": 7, "h": 0.8},
                "M4": {"d1": 4.3, "d2": 9, "h": 1.0}, "M5": {"d1": 5.3, "d2": 10, "h": 1.0}, "M6": {"d1": 6.4, "d2": 12, "h": 1.5}}


def _flat(color):
    def build(p, s, dims, L):
        p.ring(dims["d2"], dims["d1"], dims["h"], (0, 0, 0), color, "Washer")
    return build


def _serrated(internal):
    def build(p, s, dims, L):
        d1, d2, h, n = dims["d1"], dims["d2"], dims["h"], dims["n"]
        if internal:
            outer = [(d2 / 2 * math.cos(math.radians(a)), d2 / 2 * math.sin(math.radians(a))) for a in range(0, 360, 10)]
            inner = star(n, d1 / 2 + (d2 - d1) * 0.22, d1 / 2)
            p.prism([outer, inner], h, 0, "steel", "Washer")
        else:
            p.prism([star(n, d2 / 2, d2 / 2 - (d2 - d1) * 0.22), [(d1 / 2 * math.cos(math.radians(a)), d1 / 2 * math.sin(math.radians(a)))
                                                                  for a in range(0, 360, 10)]], h, 0, "steel", "Washer")
    return build


def _wedge(p, s, dims, L):
    h = dims["h"] / 2
    p.ring(dims["d2"], dims["d1"], h, (0, 0, 0), "steel", "Lower")
    p.ring(dims["d2"], dims["d1"], h, (0, 0, h), "steel", "Upper")


# ------------------------------------------------------------------------------------------ inserts (built)
# Heat-set brass inserts for 3D prints, the common straight-knurled kind: length, outer Ø, hole Ø in the print
HEATSET = {"M2 × 4": {"d": 2, "L": 4.0, "od": 3.6, "hole": 3.2}, "M2.5 × 5.7": {"d": 2.5, "L": 5.7, "od": 4.6, "hole": 4.0},
           "M3 × 4": {"d": 3, "L": 4.0, "od": 4.6, "hole": 4.0}, "M3 × 5.7": {"d": 3, "L": 5.7, "od": 4.6, "hole": 4.0},
           "M4 × 8.1": {"d": 4, "L": 8.1, "od": 6.3, "hole": 5.6}, "M5 × 9.5": {"d": 5, "L": 9.5, "od": 7.0, "hole": 6.4},
           "M6 × 12.7": {"d": 6, "L": 12.7, "od": 8.8, "hole": 8.0}, "M8 × 12.7": {"d": 8, "L": 12.7, "od": 10.1, "hole": 9.7}}
RIVET_NUT = {"M3": {"od": 5.0, "head": 7.0, "hk": 0.8, "L": 9.0, "grip": "0.5–1.5"}, "M4": {"od": 6.0, "head": 9.0, "hk": 0.8, "L": 10.0, "grip": "0.5–2.0"},
             "M5": {"od": 7.0, "head": 10.0, "hk": 1.0, "L": 12.0, "grip": "0.5–3.0"}, "M6": {"od": 9.0, "head": 13.0, "hk": 1.5, "L": 15.0, "grip": "0.5–3.0"},
             "M8": {"od": 11.0, "head": 16.0, "hk": 1.5, "L": 17.0, "grip": "0.5–3.0"}}
HELICOIL = {f"M{d:g} × {k:g}D": {"d": d, "L": round(d * k, 2), "tap": f"STI M{d:g}", "drill": dr} for d, dr in ((3, 3.2), (4, 4.2), (5, 5.2), (6, 6.3), (8, 8.4))
            for k in (1, 1.5, 2)}


def _heatset(p, s, dims, L):
    d, Li, od = dims["d"], dims["L"], dims["od"]
    band = Li * 0.38
    knurl(p, od, band, -band, "brass", "Knurl top", teeth=18)
    p.cyl(od - 0.55, Li - 2 * band, (0, 0, -Li + band), "Z", "brass", "Waist")
    knurl(p, od - 0.15, band - 0.3, -Li + 0.3, "brass", "Knurl bottom", teeth=18)
    p.cyl(od - 0.9, 0.3, (0, 0, -Li), "Z", "brass", "Lead-in")
    bore(p, d, -Li, 0)


def _rivet_nut(p, s, dims, L):
    d = _d(s)
    p.cyl(dims["head"], dims["hk"], (0, 0, 0), "Z", "steel", "Head")
    knurl(p, dims["od"], dims["L"] - dims["hk"], -(dims["L"] - dims["hk"]), "steel", "Body", teeth=16)
    p.hole(minor(d), dims["L"] + 1, (0, 0, -dims["L"] - 0.5))
    p.hole(d + 0.2, dims["L"] * 0.45, (0, 0, -dims["L"] * 0.45 + dims["hk"]))


def _helicoil(p, s, dims, L):
    d = dims["d"]
    P = PITCH[d]
    turns = max(1.0, dims["L"] / P - 0.5)
    p.coil(d + 0.35 * P, 0.6 * P, P, round(turns, 2), (0, 0, -dims["L"] + 0.3 * P), "steel", "Coil")


# ------------------------------------------------------------------------------------------ standoffs (built)
STANDOFF = {"M2": {"s": 3.5, "stud": 4.0}, "M2.5": {"s": 5.0, "stud": 5.0}, "M3": {"s": 5.0, "stud": 6.0}, "M4": {"s": 7.0, "stud": 7.0}}
STANDOFF_LENGTHS = {"M2": [3, 4, 5, 6, 8, 10, 12, 15, 16, 20, 25, 30, 35, 40], "M2.5": [3, 4, 5, 6, 8, 10, 12, 15, 16, 20, 25, 30, 35, 40],
                    "M3": [3, 4, 5, 6, 8, 10, 12, 15, 16, 20, 25, 30, 35, 40, 50], "M4": [5, 6, 8, 10, 12, 15, 20, 25, 30, 40]}


def _standoff(male, color):
    def build(p, s, dims, L):
        d = _d(s)
        _hex_nut_body(p, dims["s"], 0, L, color, "Body")
        bore(p, d, 0 if not male else L - min(L, 1.5 * d + 2), L)
        if not male:
            bore(p, d, 0, L)
        else:
            shank(p, d, dims["stud"], color, name="Stud")
    return build


# ------------------------------------------------------------------------------------------ pins and clips (built)
SPRING_PIN = {"Ø1.5": {"d": 1.5, "s": 0.3}, "Ø2": {"d": 2, "s": 0.4}, "Ø2.5": {"d": 2.5, "s": 0.5}, "Ø3": {"d": 3, "s": 0.6}, "Ø4": {"d": 4, "s": 0.8},
              "Ø5": {"d": 5, "s": 1.0}, "Ø6": {"d": 6, "s": 1.2}, "Ø8": {"d": 8, "s": 1.5}}
CIRCLIP_471 = {"Ø3": {"d": 3, "groove": 2.8, "s": 0.4}, "Ø4": {"d": 4, "groove": 3.8, "s": 0.4}, "Ø5": {"d": 5, "groove": 4.8, "s": 0.6},
               "Ø6": {"d": 6, "groove": 5.7, "s": 0.7}, "Ø8": {"d": 8, "groove": 7.6, "s": 0.8}, "Ø10": {"d": 10, "groove": 9.6, "s": 1.0},
               "Ø12": {"d": 12, "groove": 11.5, "s": 1.0}, "Ø15": {"d": 15, "groove": 14.3, "s": 1.0}, "Ø20": {"d": 20, "groove": 19.0, "s": 1.2},
               "Ø25": {"d": 25, "groove": 23.9, "s": 1.2}}
CIRCLIP_472 = {"Ø8": {"d": 8, "groove": 8.4, "s": 0.8}, "Ø10": {"d": 10, "groove": 10.4, "s": 1.0}, "Ø12": {"d": 12, "groove": 12.5, "s": 1.0},
               "Ø15": {"d": 15, "groove": 15.7, "s": 1.0}, "Ø16": {"d": 16, "groove": 16.8, "s": 1.0}, "Ø20": {"d": 20, "groove": 21.0, "s": 1.0},
               "Ø22": {"d": 22, "groove": 23.0, "s": 1.0}, "Ø25": {"d": 25, "groove": 26.2, "s": 1.2}}
ECLIP_6799 = {"1.5": {"groove": 1.5, "shaft": "2–2.5", "s": 0.4, "D": 4.25}, "1.9": {"groove": 1.9, "shaft": "2.5–3", "s": 0.6, "D": 4.5},
              "2.3": {"groove": 2.3, "shaft": "3–4", "s": 0.6, "D": 6.0}, "3.2": {"groove": 3.2, "shaft": "4–5", "s": 0.6, "D": 7.3},
              "4": {"groove": 4, "shaft": "5–7", "s": 0.7, "D": 9.3}, "5": {"groove": 5, "shaft": "6–8", "s": 0.7, "D": 11.3},
              "6": {"groove": 6, "shaft": "7–9", "s": 0.7, "D": 12.3}, "7": {"groove": 7, "shaft": "8–11", "s": 0.9, "D": 14.3},
              "8": {"groove": 8, "shaft": "9–12", "s": 1.0, "D": 16.3}, "10": {"groove": 10, "shaft": "11–15", "s": 1.2, "D": 20.4}}
COTTER = {"Ø1": {"d": 1.0}, "Ø1.6": {"d": 1.6}, "Ø2": {"d": 2.0}, "Ø2.5": {"d": 2.5}, "Ø3.2": {"d": 3.2}, "Ø4": {"d": 4.0}}


def _spring_pin(p, s, dims, L):
    d, w = dims["d"], dims["s"]
    p.ring(d, d - 2 * w, L, (0, 0, 0), "steel", "Pin")
    p.cut(d * 0.2, d, L + 1, (d * 0.25 + d * 0.25, 0, L / 2), center=True)
    c = d * 0.12
    p.revolve([(d / 2 - c, -0.01), (d / 2 + 0.01, -0.01), (d / 2 + 0.01, c)], (0, 0, 0), op="cut")
    p.revolve([(d / 2 - c, L + 0.01), (d / 2 + 0.01, L + 0.01), (d / 2 + 0.01, L - c)], (0, 0, 0), op="cut")


def _arc(r, a0, a1, step=8):
    n = max(2, int(abs(a1 - a0) / step))
    return [(r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def _circlip(external):
    def build(p, s, dims, L):
        d, g, t = dims["d"], dims["groove"], dims["s"]
        width = 0.08 * d + 0.7
        if external:
            ri = g / 2 - 0.05 * d * 0.1
            ro = ri + width
        else:
            ro = g / 2 + 0.05
            ri = ro - width
        gap = 30 if external else 26
        outline = _arc(ro, gap, 360 - gap) + list(reversed(_arc(ri, gap, 360 - gap)))
        p.prism(outline, t, 0, "black", "Ring")
        # the two lugs with their plier holes at the opening
        lug = width * 1.4
        for side in (1, -1):
            a = math.radians(gap) * side
            cx, cy = (ro + ri) / 2 * math.cos(a), (ro + ri) / 2 * math.sin(a)
            hx, hy = (cx * 1.0, cy * 1.0)
            pts = [(hx + lug * math.cos(k * math.pi / 8), hy + lug * math.sin(k * math.pi / 8)) for k in range(16)]
            p.prism(pts, t, 0, "black", "Lug")
            p.hole(max(0.6, lug * 0.9), t + 1, (hx, hy, -0.5))
    return build


def _eclip(p, s, dims, L):
    g, t, D = dims["groove"], dims["s"], dims["D"]
    ro = D / 2
    ri = g / 2
    outline = _arc(ro, 55, 305) + list(reversed(_arc(ri * 1.3, 55, 305)))
    p.prism(outline, t, 0, "steel", "Clip")
    for a in (180, 120, 240):
        x, y = (ri * 1.15) * math.cos(math.radians(a)), (ri * 1.15) * math.sin(math.radians(a))
        p.cyl(max(0.5, (ri * 0.3)), t, (x, y, 0), "Z", "steel", "Tab")


def _cotter(p, s, dims, L):
    d = dims["d"]
    leg = d / 2
    p.cyl(leg, L, (0, leg / 2, -L), "Z", "steel", "Leg A")
    p.cyl(leg, L * 0.88, (0, -leg / 2, -L * 0.88), "Z", "steel", "Leg B")
    p.side_prism([(math.cos(math.radians(a)) * d * 1.1, d * 1.1 + math.sin(math.radians(a)) * d * 1.1) for a in range(-90, 271, 15)], leg, "steel", "Eye")
    p.hole(d * 1.1, leg + 1, (0, -leg / 2 - 0.5, d * 1.1), axis="Y")


# ------------------------------------------------------------------------------------------ rivets (built)
BLIND_DOME = {"Ø3.2": {"d": 3.2, "dk": 6.5, "k": 1.1, "mandrel": 1.8}, "Ø4": {"d": 4.0, "dk": 8.0, "k": 1.4, "mandrel": 2.2},
              "Ø4.8": {"d": 4.8, "dk": 9.5, "k": 1.6, "mandrel": 2.6}, "Ø6.4": {"d": 6.4, "dk": 13.0, "k": 2.1, "mandrel": 3.6}}
BLIND_CSK = {"Ø3.2": {"d": 3.2, "dk": 6.0, "k": 1.2, "mandrel": 1.8}, "Ø4": {"d": 4.0, "dk": 7.5, "k": 1.5, "mandrel": 2.2},
             "Ø4.8": {"d": 4.8, "dk": 9.0, "k": 1.8, "mandrel": 2.6}}


def _blind(csk):
    def build(p, s, dims, L):
        d, dk, k = dims["d"], dims["dk"], dims["k"]
        if csk:
            p.cone(d, dk, k, (0, 0, -k), "alu", "Head")
            p.cyl(d, L - k, (0, 0, -L), "Z", "alu", "Body")
            p.cyl(dims["mandrel"], 25, (0, 0, -L + 0.5), "Z", "steel", "Mandrel")
        else:
            prof = [(0, 0), (dk / 2, 0)] + [(dk / 2 * math.cos(math.radians(a)), k * math.sin(math.radians(a))) for a in range(10, 91, 10)]
            p.revolve(prof, (0, 0, 0), "alu", "Head")
            p.cyl(d, L, (0, 0, -L), "Z", "alu", "Body")
            p.cyl(dims["mandrel"], 25 + L, (0, 0, -L + 0.5), "Z", "steel", "Mandrel")
    return build


# ------------------------------------------------------------------------------------------ kernel families
# The kernel's own families: key -> (category, standard). Sizes, dimensions and standard lengths come from
# kernel_families.json, the kernel's `parts.library` answer.
KERNEL = {
    "socket_head_cap_screw": ("Screws and bolts", "ISO 4762"), "button_head_cap_screw": ("Screws and bolts", "ISO 7380-1"),
    "countersunk_socket_screw": ("Screws and bolts", "ISO 10642"), "hex_bolt": ("Screws and bolts", "ISO 4014 / ISO 4017"),
    "shoulder_screw": ("Screws and bolts", "ISO 7379"), "set_screw": ("Screws and bolts", "ISO 4026 (flat point)"),
    "set_screw_cone": ("Screws and bolts", "ISO 4027 (cone point)"), "set_screw_dog": ("Screws and bolts", "ISO 4028 (dog point)"),
    "hex_cap_screw_inch": ("Screws and bolts", "ASME B18.2.1"),
    "hex_nut": ("Nuts", "ISO 4032"), "hex_nut_inch": ("Nuts", "ASME B18.2.2"),
    "washer": ("Washers", "ISO 7089"), "washer_narrow": ("Washers", "ISO 7092 / DIN 433"), "spring_washer": ("Washers", "DIN 127 B"),
    "washer_sae": ("Washers", "ANSI B18.22.1 SAE"), "washer_uss": ("Washers", "ANSI B18.22.1 USS"),
    "dowel_pin": ("Pins and clips", "ISO 8734"),
    "socket_head_cap_screw_gost": ("GOST", "GOST 11738"), "hex_bolt_gost": ("GOST", "GOST 7798"), "set_screw_gost": ("GOST", "GOST 1476"),
    "hex_nut_gost": ("GOST", "GOST 5915"), "hex_nut_thin_gost": ("GOST", "GOST 5916"), "washer_gost": ("GOST", "GOST 11371"),
    "washer_large_gost": ("GOST", "GOST 6958"), "dowel_pin_gost": ("GOST", "GOST 3128"),
}


def _kernel_table() -> dict:
    import json
    from pathlib import Path
    return json.loads((Path(__file__).with_name("kernel_families.json")).read_text(encoding="utf-8"))


def _kernel_family(key, table):
    cat, std = KERNEL[key]
    t = table.get(key, {"name": key.replace("_", " ").capitalize(), "sizes": {}, "lengths": None})

    def hole(s, dims):
        if key.startswith("dowel_pin"):
            return {"press_fit_hole": f"Ø{s} H7 (reamed)", "slip_fit_hole": f"Ø{s} G7"}
        if key == "shoulder_screw":
            th = dims.get("thread", 0)
            return {"shoulder_hole": f"Ø{s} H8", "tapped": f"M{th:g}", "tap_drill_mm": TAP_DRILL.get(th),
                    "tap_depth_mm": round(dims.get("thread_length", 0) + 2, 1)}
        if key.startswith("set_screw"):
            out = holes_for(_d(s))
            out.pop("clearance_mm", None)
            return out
        try:
            return holes_for(_d(s))
        except ValueError:
            return {}
    lengths = None
    if t.get("lengths"):
        lengths = {}
        for s in t["sizes"]:
            try:
                d = _d(s)
            except ValueError:
                d = 6
            lengths[s] = [L for L in t["lengths"] if 1.5 * d <= L <= max(12 * d, 30)] or t["lengths"]
    f = Family(key, t["name"], cat, std, t["sizes"], lengths, kernel=key, source="standard",
               notes="The CAD kernel's own standard part: seated in the picked hole with a joint, its length chosen from the "
                     "hole's stack (auto length), threads cosmetic or modelled, property class saved on the part.", hole=hole)
    return f


# ------------------------------------------------------------------------------------------ all families
def families() -> list[Family]:
    F = Family
    table = _kernel_table()
    out = [_kernel_family(k, table) for k in KERNEL]
    pan_len = {s: lens(3, min(40, 8 * _d(s) + 8)) for s in PAN_7045}
    out += [
        F("pan_cross", "Pan head screw, cross recess", "Screws and bolts", "ISO 7045 (Phillips)", PAN_7045, pan_len, build=_pan("cross"),
          hole=screw_holes),
        F("pan_torx", "Pan head screw, Torx", "Screws and bolts", "ISO 14583", PAN_7045, pan_len, build=_pan("torx"), hole=screw_holes),
        F("button_flanged", "Flanged button head screw", "Screws and bolts", "ISO 7380-2", FLANGED_BUTTON,
          {s: lens(4, min(50, 8 * _d(s))) for s in FLANGED_BUTTON}, build=_flanged_button, hole=screw_holes),
        F("low_head_cap", "Low head cap screw", "Screws and bolts", "DIN 7984", LOW_HEAD, {s: lens(5, min(50, 8 * _d(s))) for s in LOW_HEAD},
          build=_low_head, hole=screw_holes),
        F("self_tapping", "Self-tapping screw, pan head", "Screws and bolts", "DIN 7981 C (ISO 7049)", ST_7981,
          {s: [L for L in (6.5, 9.5, 13, 16, 19, 25) if L <= 8 * dims["d"] + 6] for s, dims in ST_7981.items()}, build=_self_tap,
          notes="Thread-forming into sheet metal: pilot hole about 0.8 × d in steel sheet.",
          hole=lambda s, dims: {"pilot_hole_steel_sheet_mm": round(dims["d"] * 0.8, 1)}),
        F("plastic_screw", "Screw for plastics (thread-forming)", "Screws and bolts", "PT/Delta PT-style, typical", PLASTIC,
          {s: lens(6, min(30, 8 * dims["d"])) for s, dims in PLASTIC.items()}, build=_plastic, source="typical",
          notes="For screwing straight into a printed or moulded boss: hole 0.8 × d, boss Ø 2.5 × d, engagement 2 × d.",
          hole=lambda s, dims: {"boss_hole_mm": round(0.8 * dims["d"], 2), "boss_od_mm": round(2.5 * dims["d"], 1),
                                "engagement_mm": round(2 * dims["d"], 1)}),
        F("thumb_screw", "Knurled thumb screw", "Screws and bolts", "DIN 464", THUMB_464, {s: lens(6, min(30, 6 * _d(s))) for s in THUMB_464},
          build=_thumb, hole=screw_holes),
        F("eye_bolt", "Lifting eye bolt", "Screws and bolts", "DIN 580", EYE_580, None, build=_eye, hole=screw_holes),
        F("threaded_rod", "Threaded rod", "Rod and studs", "DIN 976-1", {s: {} for s in ("M3", "M4", "M5", "M6", "M8", "M10", "M12")},
          {s: [100, 200, 300, 500, 1000] for s in ("M3", "M4", "M5", "M6", "M8", "M10", "M12")}, build=_rod, hole=screw_holes),
        # nuts
        F("nyloc_thin", "Nyloc nut (thin)", "Nuts", "ISO 10511 / DIN 985", NYLOC_THIN, build=_nyloc, hole=screw_holes,
          notes="Self-locking with a nylon ring: use once, about 120 °C at most. Leave 2 threads showing past it."),
        F("nyloc", "Nyloc nut (regular)", "Nuts", "ISO 7040", NYLOC_REG, build=_nyloc, hole=screw_holes,
          notes="Self-locking with a nylon ring, full-height nut part: for loaded joints."),
        F("flange_nut", "Flange nut", "Nuts", "DIN 6923", FLANGE_6923, build=_flange_nut, hole=screw_holes,
          notes="Flange spreads the load (serrated versions also lock: the serrations are not modelled)."),
        F("thin_nut", "Thin hex nut (jam nut)", "Nuts", "ISO 4035", THIN_4035, build=_thin_nut, hole=screw_holes),
        F("wing_nut", "Wing nut", "Nuts", "DIN 315", WING_315, build=_wing, source="typical", hole=screw_holes),
        F("square_nut_thin", "Square nut, thin", "Nuts", "DIN 562", SQUARE_562, build=_square, hole=screw_holes,
          notes="The nut to drop into a printed slot: slot width s + 0.2 mm, depth m + 0.2 mm."),
        F("square_nut", "Square nut", "Nuts", "DIN 557", SQUARE_557, build=_square, hole=screw_holes),
        F("acorn_nut", "Acorn (cap) nut", "Nuts", "DIN 1587", ACORN_1587, build=_acorn, hole=screw_holes),
        F("coupling_nut", "Coupling (long) nut", "Nuts", "DIN 6334", COUPLING_6334, build=_coupling, hole=screw_holes),
        F("thumb_nut_high", "Knurled thumb nut, high", "Nuts", "DIN 466", THUMB_NUT_466, build=_thumb_nut_high, hole=screw_holes),
        F("thumb_nut_thin", "Knurled thumb nut, thin", "Nuts", "DIN 467", THUMB_NUT_467, build=_thumb_nut_thin, hole=screw_holes),
        F("t_nut", "Hammer-head T-nut", "Nuts", "for slotted aluminium extrusion", TNUT, build=_tnut, source="typical",
          notes="Turns a quarter turn into the slot. Sizes vary between extrusion makers: match the slot width."),
        # washers
        F("washer_large", "Large washer", "Washers", "ISO 7093", LARGE_7093, build=_flat("steel")),
        F("washer_serrated_ext", "Serrated lock washer, external teeth", "Washers", "DIN 6798 A", SERRATED_6798, build=_serrated(False)),
        F("washer_serrated_int", "Serrated lock washer, internal teeth", "Washers", "DIN 6798 J", SERRATED_6798, build=_serrated(True)),
        F("washer_wedge", "Wedge-locking washer pair", "Washers", "Nord-Lock style, typical", WEDGE_LOCK, build=_wedge, source="typical",
          notes="A pair, cams facing: locks by tension rather than friction."),
        F("washer_nylon", "Nylon washer", "Washers", "ISO 7089 size, polyamide", NYLON_WASHER, build=_flat("white"), source="typical"),
        # inserts
        F("heat_set_insert", "Heat-set brass insert", "Inserts", "straight-knurl, Ruthex-style", HEATSET, build=_heatset, source="typical",
          notes="Pressed in with a soldering iron: PLA about 210 °C, PETG 235 °C, ABS/ASA 250 °C. Hole as given, 1 mm deeper than the insert; "
                "wall around it at least 1.5 × its Ø. Sizes differ between brands: check yours.",
          hole=lambda s, dims: {"insert_hole_mm": dims["hole"], "hole_depth_mm": round(dims["L"] + 1.0, 1), "min_wall_mm": round(dims["od"] * 0.75, 1),
                                "screw": f"M{dims['d']:g}"}),
        F("rivet_nut", "Rivet nut (blind threaded insert)", "Inserts", "flat head, knurled, typical", RIVET_NUT, build=_rivet_nut, source="typical",
          notes="Set with a rivet-nut tool into sheet or tube: hole = body Ø + 0.1 mm.",
          hole=lambda s, dims: {"sheet_hole_mm": round(dims["od"] + 0.1, 1), "grip_mm": dims["grip"]}),
        F("helicoil", "Wire thread insert", "Inserts", "DIN 8140 (Helicoil type)", HELICOIL, build=_helicoil,
          notes="Repairs or strengthens a thread in aluminium or plastic: drill, tap with the STI tap, wind in, break the tang.",
          hole=lambda s, dims: {"drill_mm": dims["drill"], "tap": dims["tap"], "depth_mm": round(dims["L"] + 1, 1)}),
        # standoffs
        F("standoff_ff", "Hex standoff, female-female (brass)", "Standoffs", "PCB standoff, typical", STANDOFF, STANDOFF_LENGTHS,
          build=_standoff(False, "brass"), source="typical", hole=screw_holes),
        F("standoff_mf", "Hex standoff, male-female (brass)", "Standoffs", "PCB standoff, typical", STANDOFF, STANDOFF_LENGTHS,
          build=_standoff(True, "brass"), source="typical", hole=screw_holes),
        F("standoff_nylon", "Hex standoff, female-female (nylon)", "Standoffs", "PCB standoff, typical", {"M3": {"s": 5.5, "stud": 6}},
          {"M3": [5, 6, 8, 10, 12, 15, 20, 25]}, build=_standoff(False, "white"), source="typical", hole=screw_holes),
        # pins and clips
        F("spring_pin", "Spring (roll) pin", "Pins and clips", "ISO 8752", SPRING_PIN,
          {s: lens(2 * dims["d"], 10 * dims["d"] + 10, (4, 5, 6, 8, 10, 12, 14, 16, 20, 25, 30, 35, 40, 50)) for s, dims in SPRING_PIN.items()},
          build=_spring_pin, notes="Hole = nominal Ø (H12): the pin is larger before it goes in."),
        F("circlip_shaft", "Retaining ring for shafts (circlip)", "Pins and clips", "DIN 471", CIRCLIP_471, build=_circlip(True),
          notes="Groove Ø and width are in the size data: groove width = ring thickness + 0.1 mm.",
          hole=lambda s, dims: {"groove_diameter_mm": dims["groove"], "groove_width_mm": round(dims["s"] + 0.1, 2)}),
        F("circlip_bore", "Retaining ring for bores (circlip)", "Pins and clips", "DIN 472", CIRCLIP_472, build=_circlip(False),
          hole=lambda s, dims: {"groove_diameter_mm": dims["groove"], "groove_width_mm": round(dims["s"] + 0.1, 2)}),
        F("e_clip", "E-clip", "Pins and clips", "DIN 6799", ECLIP_6799, build=_eclip,
          notes="Sized by its groove Ø; the shaft range is in the size data.",
          hole=lambda s, dims: {"groove_diameter_mm": dims["groove"], "shaft_mm": dims["shaft"], "groove_width_mm": round(dims["s"] + 0.04, 2)}),
        F("cotter_pin", "Split (cotter) pin", "Pins and clips", "ISO 1234", COTTER,
          {s: lens(8, 12 * dims["d"] + 10, (8, 10, 12, 16, 20, 25, 30, 40, 50)) for s, dims in COTTER.items()}, build=_cotter,
          hole=lambda s, dims: {"hole_mm": round(dims["d"] + 0.2 if dims["d"] < 3 else dims["d"] + 0.4, 1)}),
        # rivets
        F("blind_rivet_dome", "Blind rivet, dome head", "Rivets", "ISO 15983", BLIND_DOME, {s: [6, 8, 10, 12, 16] for s in BLIND_DOME},
          build=_blind(False), source="standard",
          hole=lambda s, dims: {"hole_mm": round(dims["d"] + 0.1, 1), "grip_rule": "grip ≈ length − 1.5 × Ø"}),
        F("blind_rivet_csk", "Blind rivet, countersunk head", "Rivets", "ISO 15984", BLIND_CSK, {s: [6, 8, 10, 12] for s in BLIND_CSK},
          build=_blind(True), hole=lambda s, dims: {"hole_mm": round(dims["d"] + 0.1, 1), "countersink": "120°"}),
    ]
    return out


def family(key: str) -> Family | None:
    return next((f for f in families() if f.key == key), None)


families = lru_cache(maxsize=1)(families)


def built_parts() -> list[Part]:
    """Every built family's parts (all sizes and lengths), for the STEP tree."""
    out = []
    for f in families():
        if f.kernel:
            continue
        for s, dims, L in f.items():
            if L is None and f.lengths:
                continue
            out.append(f.make(s, L))
    return out


def catalog() -> dict:
    return {"version": 1, "families": [f.record() for f in families()]}


# ------------------------------------------------------------------------------------------ queries
def bundled_dir():
    """The fasteners STEP tree the installer ships (<install>/mechatronics/fasteners)."""
    from pathlib import Path
    d = Path(__file__).resolve().parents[3] / "fasteners"
    return d if (d / "catalog.json").is_file() else None


def search(query: str = "", category: str = "") -> dict:
    """Families matching the words (name, standard, category, key), each with its sizes."""
    words = [w for w in query.lower().replace(",", " ").split() if w]
    out = []
    for f in families():
        if category and f.category.lower() != category.lower():
            continue
        hay = f"{f.key} {f.name} {f.standard} {f.category} {f.notes}".lower()
        sizes = list(f.sizes)
        size_words = [w for w in words if any(w == s.lower() or w == s.lower().split()[0] for s in sizes)]
        rest = [w for w in words if w not in size_words]
        if rest and not all(w in hay for w in rest):
            continue
        if size_words:
            sizes = [s for s in sizes if any(w == s.lower() or w == s.lower().split()[0] for w in size_words)]
            if not sizes:
                continue
        out.append({"key": f.key, "name": f.name, "category": f.category, "standard": f.standard, "sizes": sizes,
                    "lengths": {s: (f.lengths or {}).get(s) for s in sizes} if f.lengths else None,
                    "kind": "kernel" if f.kernel else "built", "source": f.source})
    return {"ok": True, "families": out, "categories": sorted({f.category for f in families()})}


def _find(key: str, size: str, first: bool = False):
    """(family, size, None) for a family's key or plain name in any spelling, or (None, "", what to use instead).
    With `first`, "M3" also finds the first of several M3 sizes."""
    f = family(key)
    if not f:
        words = re.findall(r"[a-z0-9]+", key.lower())
        near = [x for x in families() if words and all(w in f"{x.key} {x.name} {x.standard}".lower() for w in words)]
        if len(near) != 1:
            near = near or [x for x in families() if any(len(w) > 3 and w in f"{x.key} {x.name}".lower() for w in words)]
            return None, "", {"ok": False, "error": f"no fastener family '{key}'",
                              "use_one_of": {x.key: x.name for x in near[:12]} or "fasteners_search"}
        f = near[0]
    want = size.lower().replace(" ", "")
    sizes = [s for s in f.sizes if s.lower().replace(" ", "") == want] or [s for s in f.sizes if s.lower().split()[0] == want]
    if not sizes and first and (m := re.match(r"m\d+(?:\.\d+)?(?=[-x×/@]|8\.8|10\.9|12\.9)", want)):   # "M6-8.8", "M6x20"
        sizes = [s for s in f.sizes if s.lower().split()[0] == m.group()]
    if not sizes or len(sizes) > 1 and not first:
        return None, "", {"ok": False, "error": f"{f.name} comes in {', '.join(f.sizes)}"}
    return f, sizes[0], None


def info(key: str, size: str) -> dict:
    f, size, error = _find(key, size, first=True)
    if error:
        return error
    out = {"ok": True, "family": f.name, "standard": f.standard, "size": size, "dims": f.sizes[size],
           "lengths": (f.lengths or {}).get(size), "notes": f.notes, "source": f.source}
    others = [s for s in f.sizes if s != size and s.split()[0] == size.split()[0]]
    if others:
        out["also_in"] = others
    if f.hole:
        out["holes"] = f.hole(size, f.sizes[size])
    return out


def get(key: str, size: str, length: float | None = None) -> dict:
    """How to put the fastener in the design: a kernel family's `parts.insert` command (seats itself in picked
    holes and sizes its length from the hole when `auto_length` is set), or a built family's STEP file."""
    f, size, error = _find(key, size)
    if error:
        return error
    if f.kernel:
        prm = {"family": f.kernel, "size": size}
        if length:
            prm["length"] = float(length)
        else:
            prm["auto_length"] = True
        return {"ok": True, "kind": "kernel", "command": "parts.insert", "params": prm,
                "how": "call_command parts.insert with these params plus `at` (hole picks) to seat it in holes, or point + "
                       "direction; add property_class (8.8, 10.9, 12.9), material, thread cosmetic|modeled as needed."}
    Ls = (f.lengths or {}).get(size)
    if Ls:
        if length is None:
            return {"ok": False, "error": f"{f.name} {size} needs a length: {', '.join(f'{v:g}' for v in Ls)}"}
        L = min(Ls, key=lambda v: abs(v - float(length)))
    else:
        L = None
    import json as _json
    d = bundled_dir()
    if d:
        cat = _json.loads((d / "catalog.json").read_text(encoding="utf-8"))
        fam = next((x for x in cat["families"] if x["key"] == key), None)
        sz = next((x for x in (fam or {}).get("sizes", []) if x["size"] == size), None)
        rel = ((sz or {}).get("steps") or {}).get("" if L is None else f"{L:g}")
        if rel and (d / rel).is_file():
            return {"ok": True, "kind": "step", "path": str(d / rel), "name": f.part_name(size, L),
                    "how": "call_command file.insert_step {path, name}. Seating plane is z = 0, +Z toward the head; place it "
                           "with parts.seats on the hole (origin, axis) and occurrence.move."}
    # not installed: build it now
    import os, subprocess, tempfile, shutil
    from pathlib import Path
    from ..parts import library_dir, mstudio_cli
    p = f.make(size, L)
    out = library_dir() / "fasteners" / f"{p.id}.step"
    out.parent.mkdir(parents=True, exist_ok=True)
    if not out.exists():
        cli = mstudio_cli()
        if not cli:
            return {"ok": False, "error": "mstudio-cli was not found, so the fastener cannot be built"}
        with tempfile.TemporaryDirectory() as td:
            sp, tmp = Path(td) / "f.json", Path(td) / "f.step"
            sp.write_text(_json.dumps(p.script()))
            kw = {"creationflags": 0x08000000} if os.name == "nt" else {}
            r = subprocess.run([cli, "run", str(sp), "--out", str(tmp), "--quiet"], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=180, **kw)
            if r.returncode or not tmp.exists():
                return {"ok": False, "error": (r.stderr or r.stdout)[-600:]}
            shutil.move(str(tmp), out)
    return {"ok": True, "kind": "step", "path": str(out), "name": p.name,
            "how": "call_command file.insert_step {path, name}. Seating plane is z = 0, +Z toward the head."}
