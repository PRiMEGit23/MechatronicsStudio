"""A small language for library parts, turned into SolidCraft command scripts.

Conventions every part follows, so parts drop into an assembly predictably:
  * millimetres; the part sits on the XY plane (its underside at z = 0), its leads or pins go below;
  * boards and modules: lower-left corner of the board at the origin, component side up (+Z);
  * motors: mounting face at z = 0, body below it (-Z), shaft up (+Z), shaft on the Z axis;
  * connectors and packages: centred on the origin in X and Y.
Each body gets its colour as it is made, so patterned copies (pins) keep it.
"""
from __future__ import annotations

import re

COLORS = {
    "pcb": ("#1f6f3a", None), "pcb_blue": ("#1d4f91", None), "pcb_black": ("#1b1b1b", None), "pcb_red": ("#9b1c1c", None),
    "pcb_teal": ("#1f6f8b", None), "pcb_purple": ("#4b2a7a", None), "pcb_yellow": ("#c9a227", None),
    "black": ("#161616", None), "dark": ("#2b2b2b", None), "grey": ("#7a7a7a", None), "white": ("#ece9e2", None),
    "beige": ("#d8ccb0", None), "blue": ("#2a62c9", None), "red": ("#c42727", None), "green": ("#2f9e44", None),
    "yellow": ("#e8c21a", None), "orange": ("#e8761a", None), "brown": ("#7a4a22", None), "tan": ("#c8a26a", None),
    "glass": ("#101a24", None), "screen": ("#0b0f14", None), "lcd_green": ("#9bc33b", None), "lcd_blue": ("#2d5bd8", None),
    "metal": ("#c4c7cc", {"metallic": 1, "roughness": 0.35, "dielectric_ior": 1.5}),
    "steel": ("#9aa0a6", {"metallic": 1, "roughness": 0.4, "dielectric_ior": 1.5}),
    "alu": ("#b9bcc2", {"metallic": 1, "roughness": 0.5, "dielectric_ior": 1.5}),
    "gold": ("#d4af37", {"metallic": 1, "roughness": 0.3, "dielectric_ior": 1.5}),
    "brass": ("#c9a54a", {"metallic": 1, "roughness": 0.35, "dielectric_ior": 1.5}),
    "copper": ("#b87333", {"metallic": 1, "roughness": 0.35, "dielectric_ior": 1.5}),
    "tin": ("#d9dadc", {"metallic": 1, "roughness": 0.3, "dielectric_ior": 1.5}),
    "led_red": ("#ff3030", None), "led_green": ("#36d94a", None), "led_blue": ("#3a6bff", None), "led_yellow": ("#ffd21f", None),
    "led_white": ("#f4f7ff", None), "led_orange": ("#ff8a1f", None), "led_clear": ("#dfe8ee", None),
    "cap_blue": ("#1f3f8f", None), "cap_black": ("#1a1a1a", None), "cap_orange": ("#d9822b", None),
    "res": ("#d2b48c", None), "res_blue": ("#5b8bd1", None), "ceramic": ("#c9a16e", None), "lipo": ("#3c4a5a", None),
    "cell_blue": ("#2b5fb8", None), "cell_green": ("#3d8a3d", None), "cell_red": ("#b02a2a", None),
}


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


class Part:
    def __init__(self, name: str, category: str, family: str, desc: str = "", source: str = "typical",
                 mount: str = "", tags: str = "", pid: str | None = None):
        self.id = pid or slug(name)
        self.name, self.category, self.family, self.desc = name, category, family, desc
        self.source = source          # "standard" (dimensions set by a standard), "datasheet", "typical" (±1 mm module envelope)
        self.mount, self.tags = mount, tags
        self.cmds: list[dict] = []
        self.n = 0
        self.lo = [0.0, 0.0, 0.0]
        self.hi = [0.0, 0.0, 0.0]
        self.first = True

    # ---------------------------------------------------------------- bookkeeping
    def _name(self, name):
        self.n += 1
        return name or f"B{self.n}"

    def _grow(self, lo, hi):
        if self.first:
            self.lo, self.hi, self.first = list(lo), list(hi), False
        else:
            self.lo = [min(a, b) for a, b in zip(self.lo, lo)]
            self.hi = [max(a, b) for a, b in zip(self.hi, hi)]

    def _color(self, body, color):
        c, pbr = COLORS.get(color, (color, None))
        p = {"bodies": [body], "color": c}
        if pbr:
            p["pbr"] = pbr
        self.cmds.append({"command": "appearance.assign", "params": p})

    @staticmethod
    def _r(v):
        return round(float(v), 4)

    # ---------------------------------------------------------------- shapes
    def box(self, L, W, H, at=(0, 0, 0), color="black", name=None, center=False):
        """A box L (x) × W (y) × H (z); `at` is its lower corner, or its centre with center=True."""
        x, y, z = at
        if center:
            x, y, z = x - L / 2, y - W / 2, z - H / 2
        name = self._name(name)
        self.cmds.append({"command": "solid.box", "params": {"length": self._r(L), "width": self._r(W), "height": self._r(H),
                                                             "corner": [self._r(x), self._r(y), self._r(z)],
                                                             "body_name": name, "operation": "new"}})
        self._grow((x, y, z), (x + L, y + W, z + H))
        self._color(name, color)
        return name

    def cyl(self, d, h, at=(0, 0, 0), axis="Z", color="black", name=None):
        """A cylinder of diameter d, height h, from the centre of its base `at` along +axis."""
        name = self._name(name)
        x, y, z = at
        self.cmds.append({"command": "solid.cylinder", "params": {"diameter": self._r(d), "height": self._r(h),
                                                                  "base": [self._r(x), self._r(y), self._r(z)],
                                                                  "axis": axis, "body_name": name, "operation": "new"}})
        r = d / 2
        if axis == "Z":
            self._grow((x - r, y - r, z), (x + r, y + r, z + h))
        elif axis == "X":
            self._grow((x, y - r, z - r), (x + h, y + r, z + r))
        else:
            self._grow((x - r, y, z - r), (x + r, y + h, z + r))
        self._color(name, color)
        return name

    def hole(self, d, h, at, axis="Z"):
        """Cut a round hole (mounting holes, bores) through whatever it meets."""
        x, y, z = at
        self.cmds.append({"command": "solid.cylinder", "params": {"diameter": self._r(d), "height": self._r(h),
                                                                  "base": [self._r(x), self._r(y), self._r(z)],
                                                                  "axis": axis, "operation": "cut"}})

    def cut(self, L, W, H, at, center=False):
        x, y, z = at
        if center:
            x, y, z = x - L / 2, y - W / 2, z - H / 2
        self.cmds.append({"command": "solid.box", "params": {"length": self._r(L), "width": self._r(W), "height": self._r(H),
                                                             "corner": [self._r(x), self._r(y), self._r(z)], "operation": "cut"}})

    def pattern(self, body, n1, d1, sp1, n2=1, d2=(0, 1, 0), sp2=0.0):
        """Copies of `body` (made with its colour), n1 along d1 and n2 along d2."""
        if n1 * n2 <= 1:
            return
        p = {"bodies": [body], "dir1": list(d1), "count1": int(n1), "spacing1": self._r(sp1)}
        if n2 > 1:
            p.update({"dir2": list(d2), "count2": int(n2), "spacing2": self._r(sp2)})
        self.cmds.append({"command": "solid.pattern.rectangular", "params": p})
        ext = [abs(d1[i]) * sp1 * (n1 - 1) + abs(d2[i]) * sp2 * (n2 - 1) for i in range(3)]
        self.hi = [h + e for h, e in zip(self.hi, ext)]

    # ---------------------------------------------------------------- shapes from sketches and revolutions
    def _sketch(self, plane="XY", offset=0.0):
        self.n += 1
        name = f"S{self.n}"
        p = {"plane": plane, "name": name}
        if offset:
            p["offset"] = self._r(offset)
        self.cmds.append({"command": "sketch.create", "params": p})
        return name

    def _loop(self, pts):
        pts = [[self._r(x), self._r(y)] for x, y in pts]
        self.cmds.append({"command": "sketch.line", "params": {"points": pts, "closed": True}})

    def prism(self, outline, h, z=0.0, color="black", name=None, holes=(), op="new"):
        """A closed outline [(x, y), ...] on the XY plane at height z, extruded up by h; `holes` are
        (x, y, d) circles left open, and `outline` may also be a list of outlines (the inner ones holes)."""
        sk = self._sketch("XY", z)
        loops = outline if outline and isinstance(outline[0][0], (list, tuple)) else [outline]
        for lp in loops:
            self._loop(lp)
        for x, y, d in holes:
            self.cmds.append({"command": "sketch.circle.center", "params": {"center": [self._r(x), self._r(y)], "diameter": self._r(d)}})
        self.cmds.append({"command": "sketch.finish", "params": {}})
        prm = {"sketch": sk, "distance": self._r(h), "operation": op}
        if op == "new":
            name = self._name(name)
            prm["body_name"] = name
        self.cmds.append({"command": "solid.extrude", "params": prm})
        if op == "new":
            xs = [x for lp in loops for x, _ in lp]
            ys = [y for lp in loops for _, y in lp]
            self._grow((min(xs), min(ys), z), (max(xs), max(ys), z + h))
            self._color(name, color)
        return name

    def hexagon(self, af, h, at=(0, 0, 0), color="steel", name=None, hole=0.0):
        """A hexagonal prism `af` across flats, flats facing ±Y, centred at (x, y), from z up by h."""
        import math
        x, y, z = at
        r = af / math.sqrt(3)
        pts = [(x + r * math.cos(math.radians(a)), y + r * math.sin(math.radians(a))) for a in range(0, 360, 60)]
        return self.prism(pts, h, z, color, name, holes=[(x, y, hole)] if hole else ())

    def hex_socket(self, af, depth, at_top):
        """Cut a hex socket of `af` across flats `depth` deep down from (x, y, z_top)."""
        import math
        x, y, z = at_top
        r = af / math.sqrt(3)
        pts = [(x + r * math.cos(math.radians(a + 30)), y + r * math.sin(math.radians(a + 30))) for a in range(0, 360, 60)]
        sk = self._sketch("XY", z - depth)
        self._loop(pts)
        self.cmds.append({"command": "sketch.finish", "params": {}})
        self.cmds.append({"command": "solid.extrude", "params": {"sketch": sk, "distance": self._r(depth + 0.05), "operation": "cut"}})

    def revolve(self, profile, at=(0, 0, 0), color="steel", name=None):
        """Revolve a closed profile [(r, z), ...] (r >= 0) about the Z axis, then place it at `at`."""
        sk = self._sketch("XZ")
        self._loop([(r, -z) for r, z in profile])       # the XZ sketch's y runs along -Z
        self.cmds.append({"command": "sketch.finish", "params": {}})
        name = self._name(name)
        self.cmds.append({"command": "solid.revolve", "params": {"sketch": sk, "axis": {"type": "world", "axis": "Z"},
                                                                 "operation": "new", "body_name": name}})
        x, y, z = at
        if any(at):
            self.cmds.append({"command": "solid.move", "params": {"bodies": [name], "translate": [self._r(x), self._r(y), self._r(z)]}})
        R = max(r for r, _ in profile)
        self._grow((x - R, y - R, z + min(q for _, q in profile)), (x + R, y + R, z + max(q for _, q in profile)))
        self._color(name, color)
        return name

    def cone(self, d1, d2, h, at=(0, 0, 0), color="steel", name=None):
        name = self._name(name)
        x, y, z = at
        self.cmds.append({"command": "solid.cone", "params": {"diameter": self._r(d1), "top_diameter": self._r(d2), "height": self._r(h),
                                                              "base": [self._r(x), self._r(y), self._r(z)], "operation": "new", "body_name": name}})
        r = max(d1, d2) / 2
        self._grow((x - r, y - r, z), (x + r, y + r, z + h))
        self._color(name, color)
        return name

    def sphere(self, d, at=(0, 0, 0), color="steel", name=None):
        name = self._name(name)
        x, y, z = at
        self.cmds.append({"command": "solid.sphere", "params": {"diameter": self._r(d), "center": [self._r(x), self._r(y), self._r(z)],
                                                                "operation": "new", "body_name": name}})
        r = d / 2
        self._grow((x - r, y - r, z - r), (x + r, y + r, z + r))
        self._color(name, color)
        return name

    def torus(self, D, d, at=(0, 0, 0), color="black", name=None):
        """A ring of mean diameter D and section d, in the XY plane, centred at `at`."""
        name = self._name(name)
        x, y, z = at
        self.cmds.append({"command": "solid.torus", "params": {"major": self._r(D / 2), "minor": self._r(d / 2),
                                                               "center": [self._r(x), self._r(y), self._r(z)], "operation": "new", "body_name": name}})
        r = (D + d) / 2
        self._grow((x - r, y - r, z - d / 2), (x + r, y + r, z + d / 2))
        self._color(name, color)
        return name

    def coil(self, D, wire, pitch, turns, at=(0, 0, 0), color="steel", name=None):
        name = self._name(name)
        x, y, z = at
        self.cmds.append({"command": "solid.coil", "params": {"diameter": self._r(D), "pitch": self._r(pitch), "turns": turns, "section": "circular",
                                                              "section_size": self._r(wire), "base": [self._r(x), self._r(y), self._r(z)],
                                                              "operation": "new", "body_name": name}})
        r = (D + wire) / 2
        self._grow((x - r, y - r, z - wire / 2), (x + r, y + r, z + pitch * turns + wire / 2))
        self._color(name, color)
        return name

    def ring(self, D, d, h, at=(0, 0, 0), color="steel", name=None):
        """A tube or washer: outer D, bore d, height h, centred on (x, y), from z up."""
        x, y, z = at
        return self.revolve([(d / 2, 0), (D / 2, 0), (D / 2, h), (d / 2, h)], (x, y, z), color, name) if d > 0 else \
            self.cyl(D, h, (x, y, z), "Z", color, name)

    # ---------------------------------------------------------------- helpers used by many families
    def pins(self, n1, pitch, at, n2=1, length=11.5, side=0.64, color="gold", below=3.0, pitch2=None):
        """Square pins on a grid from the first pin's centre `at` (x, y, z of the body's underside)."""
        x, y, z = at
        p = self.box(side, side, length, (x - side / 2, y - side / 2, z - below), color, name=self._name("Pin"))
        self.pattern(p, n1, (1, 0, 0), pitch, n2, (0, 1, 0), pitch2 or pitch)

    def leads(self, n, pitch, at, d=0.5, length=4.0, color="tin", n2=1, pitch2=None, axis_dir=(1, 0, 0)):
        x, y, z = at
        p = self.cyl(d, length, (x, y, z - length), "Z", color)
        self.pattern(p, n, axis_dir, pitch, n2, (0, 1, 0), pitch2 or pitch)

    def header_female(self, n, at, rows=1, h=8.5, pitch=2.54):
        x, y, z = at
        self.box(n * pitch, rows * pitch, h, (x, y, z), "black")

    def header_male(self, n, at, rows=1, pitch=2.54):
        x, y, z = at
        self.box(n * pitch, rows * pitch, 2.5, (x, y, z), "black")
        self.pins(n, pitch, (x + pitch / 2, y + pitch / 2, z), rows, length=11.5, below=3.0)

    def size(self):
        return [round(h - l, 2) for l, h in zip(self.lo, self.hi)]

    def script(self):
        return {"commands": self.cmds}

    def record(self):
        L, W, H = self.size()
        return {"id": self.id, "name": self.name, "category": self.category, "family": self.family, "desc": self.desc,
                "source": self.source, "mount": self.mount, "tags": self.tags, "size": f"{L:g} × {W:g} × {H:g} mm",
                "bbox": [self.lo, self.hi]}
