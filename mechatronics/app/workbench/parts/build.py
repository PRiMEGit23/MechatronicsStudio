"""A small language for library parts, turned into Mechatronics Studio command scripts.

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
    "led_off_red": ("#e8cdc8", None), "led_off_green": ("#d3e6d0", None), "led_off_blue": ("#ccd6ee", None),
    "led_off_yellow": ("#ece4c2", None), "led_off_white": ("#ebebe6", None), "led_off_orange": ("#efd8c4", None),
    "led_off_amber": ("#eedcbf", None), "led_off_rgb": ("#e4e4e0", None),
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
        # The part's electrical connections: [{"group", "num", "name", "at": [x, y, z], "kind"}].
        self.pinout: list[dict] = []
        self.pin_source = ""

    # ---------------------------------------------------------------- bookkeeping
    def _name(self, name):
        self.n += 1
        return name or f"B{self.n}"

    def _grow(self, lo, hi):
        # remember the box on the command that made it, so dropping commands (placeholders) can
        # recompute the part's box, and a pattern can repeat its seed's box rather than the part's
        self._last = (list(lo), list(hi))
        if self.cmds:
            self.cmds[-1]["_bb"] = self._last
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
        seed = getattr(self, "_last", None) or (self.lo, self.hi)
        lo = [seed[0][i] + min(0.0, d1[i] * sp1 * (n1 - 1)) + min(0.0, d2[i] * sp2 * (n2 - 1)) for i in range(3)]
        hi = [seed[1][i] + max(0.0, d1[i] * sp1 * (n1 - 1)) + max(0.0, d2[i] * sp2 * (n2 - 1)) for i in range(3)]
        self._grow(lo, hi)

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
        # drop repeated points (an arc ending where the next segment starts, a closing point)
        clean = []
        for q in pts:
            if not clean or abs(q[0] - clean[-1][0]) > 1e-4 or abs(q[1] - clean[-1][1]) > 1e-4:
                clean.append(q)
        while len(clean) > 2 and abs(clean[0][0] - clean[-1][0]) <= 1e-4 and abs(clean[0][1] - clean[-1][1]) <= 1e-4:
            clean.pop()
        pts = clean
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

    def side_prism(self, outline, thickness, color="steel", name=None, y=0.0):
        """A closed outline [(x, z), ...] drawn in the XZ plane, extruded `thickness` symmetric about y."""
        sk = self._sketch("XZ", -y) if y else self._sketch("XZ")
        self._loop([(x, -z) for x, z in outline])
        self.cmds.append({"command": "sketch.finish", "params": {}})
        name = self._name(name)
        self.cmds.append({"command": "solid.extrude", "params": {"sketch": sk, "distance": self._r(thickness), "direction": "symmetric",
                                                                 "operation": "new", "body_name": name}})
        xs = [x for x, _ in outline]
        zs = [z for _, z in outline]
        self._grow((min(xs), y - thickness / 2, min(zs)), (max(xs), y + thickness / 2, max(zs)))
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

    def revolve(self, profile, at=(0, 0, 0), color="steel", name=None, op="new"):
        """Revolve a closed profile [(r, z), ...] (r >= 0) about the Z axis, then place it at `at`.
        op="cut" takes the revolved shape away instead (chamfers, grooves), about the world Z axis
        through `at`."""
        x0, y0, z0 = at
        if op == "cut":
            sk = self._sketch("XZ", -y0) if y0 else self._sketch("XZ")
            self._loop([(x0 + r, -(z0 + z)) for r, z in profile])
            self.cmds.append({"command": "sketch.finish", "params": {}})
            self.cmds.append({"command": "solid.revolve", "params": {"sketch": sk, "axis": {"origin": [self._r(x0), self._r(y0), 0], "dir": [0, 0, 1]},
                                                                     "operation": "cut"}})
            return None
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
        k = len(self.cmds)
        self._pins(n1, pitch, at, n2, length, side, color, below, pitch2)
        self.mark_placeholder(k)

    def _pins(self, n1, pitch, at, n2=1, length=11.5, side=0.64, color="gold", below=3.0, pitch2=None):
        x, y, z = at
        p = self.box(side, side, length, (x - side / 2, y - side / 2, z - below), color, name=self._name("Pin"))
        self.pattern(p, n1, (1, 0, 0), pitch, n2, (0, 1, 0), pitch2 or pitch)

    def leads(self, n, pitch, at, d=0.5, length=4.0, color="tin", n2=1, pitch2=None, axis_dir=(1, 0, 0)):
        x, y, z = at
        p = self.cyl(d, length, (x, y, z - length), "Z", color)
        self.pattern(p, n, axis_dir, pitch, n2, (0, 1, 0), pitch2 or pitch)

    def header_female(self, n, at, rows=1, h=8.5, pitch=2.54):
        k = len(self.cmds)
        x, y, z = at
        self.box(n * pitch, rows * pitch, h, (x, y, z), "black")
        self.mark_placeholder(k)

    def header_male(self, n, at, rows=1, pitch=2.54):
        k = len(self.cmds)
        x, y, z = at
        self.box(n * pitch, rows * pitch, 2.5, (x, y, z), "black")
        self.pins(n, pitch, (x + pitch / 2, y + pitch / 2, z), rows, length=11.5, below=3.0)
        self.mark_placeholder(k)

    def mark_placeholder(self, since: int):
        """The commands from `since` on are an unnamed stand-in for a connector: a named pinout
        (header()) replaces them."""
        for c in self.cmds[since:]:
            c["_placeholder"] = True

    def drop_placeholders(self):
        self.cmds = [c for c in self.cmds if not c.get("_placeholder")]
        boxes = [c["_bb"] for c in self.cmds if "_bb" in c]
        if boxes:
            self.lo = [min(b[0][i] for b in boxes) for i in range(3)]
            self.hi = [max(b[1][i] for b in boxes) for i in range(3)]

    # ---------------------------------------------------------------- named connections
    HEADER_KINDS = ("male_down", "male_up", "female_up", "female_down", "pad", "castellated", "screw", "jst_xh", "jst_ph", "jst_sh", "smd_pad")

    def header(self, group, names, at, step=(2.54, 0.0), kind="male_down", t=1.6, row2=None, numbers=None):
        """A row of named connections. `names` in pin order from `at` (the first pin's centre, x, y)
        along `step` (dx, dy per pin); a name None leaves a gap. `row2` = (names, (x, y)) adds a second
        row of the same group (numbered on after the first; a "zigzag" list numbers 1, 3, 5… on the first
        row and 2, 4, 6… on the second, as on IDC and Raspberry Pi headers). Each pin is a body named
        "<group>-<num> <name>", so hovering it in the model names it.
        Kinds: male_down (pins under the board, housing under it), male_up, female_up (socket on top),
        female_down, pad / castellated / smd_pad (no pin, a gold pad), screw (5.08 mm terminal block),
        jst_xh / jst_ph / jst_sh (shrouded connectors)."""
        rows = [(list(names), at)]
        zig = False
        if row2:
            if row2[0] == "zigzag":
                zig = True
                rows.append((None, row2[1]))
            else:
                rows.append((list(row2[0]), row2[1]))
        if zig:
            both = list(names)
            rows = [(both[0::2], at), (both[1::2], row2[1])]
        pitch = (step[0] ** 2 + step[1] ** 2) ** 0.5 or 2.54
        num = 0
        for r, (row, (x0, y0)) in enumerate(rows):
            n = len(row)
            # housing along the row
            xs = [x0 + i * step[0] for i in range(n)]
            ys = [y0 + i * step[1] for i in range(n)]
            lo_x, hi_x = min(xs) - pitch / 2, max(xs) + pitch / 2
            lo_y, hi_y = min(ys) - pitch / 2, max(ys) + pitch / 2
            if not zig or r == 0:
                if zig:
                    xs2 = [rows[1][1][0] + i * step[0] for i in range(len(rows[1][0]))]
                    ys2 = [rows[1][1][1] + i * step[1] for i in range(len(rows[1][0]))]
                    lo_x, hi_x = min(lo_x, min(xs2) - pitch / 2), max(hi_x, max(xs2) + pitch / 2)
                    lo_y, hi_y = min(lo_y, min(ys2) - pitch / 2), max(hi_y, max(ys2) + pitch / 2)
                self._housing(kind, lo_x, lo_y, hi_x - lo_x, hi_y - lo_y, t, pitch)
            for i, name in enumerate(row):
                if zig:
                    num = 2 * i + 1 + r
                else:
                    num += 1
                if numbers is not None:
                    num = numbers[i]
                if name is None:
                    continue
                x, y = x0 + i * step[0], y0 + i * step[1]
                body = f"{group}-{num} {name}"
                z = self._pin(kind, x, y, t, body, first=(num == 1), pitch=pitch)
                self.pinout.append({"group": group, "num": num, "name": str(name), "at": [round(x, 3), round(y, 3), round(z, 3)], "kind": kind})

    def _housing(self, kind, x, y, L, W, t, pitch):
        if kind == "male_down":
            self.box(L, W, 2.5, (x, y, -2.5), "black", self._name("Header"))
        elif kind == "male_up":
            self.box(L, W, 2.5, (x, y, t), "black", self._name("Header"))
        elif kind == "female_up":
            self.box(L, W, 8.5, (x, y, t), "black", self._name("Socket"))
        elif kind == "female_down":
            self.box(L, W, 8.5, (x, y, -8.5), "black", self._name("Socket"))
        elif kind == "screw":
            self.box(L, max(W, 7.6), 10.0, (x, y + W / 2 - max(W, 7.6) / 2, t), "green", self._name("Terminal"))
        elif kind in ("jst_xh", "jst_ph", "jst_sh"):
            depth, h = {"jst_xh": (5.75, 7.0), "jst_ph": (4.5, 6.0), "jst_sh": (4.25, 2.9)}[kind]
            ext = 2.45 if kind == "jst_xh" else 1.95 if kind == "jst_ph" else 1.5
            if L >= W:
                self.box(L + ext * 2 - pitch, depth, h, (x - ext + pitch / 2, y + W / 2 - depth / 2, t), "white", self._name("Housing"))
            else:
                self.box(depth, W + ext * 2 - pitch, h, (x + L / 2 - depth / 2, y - ext + pitch / 2, t), "white", self._name("Housing"))

    def _pin(self, kind, x, y, t, body, first, pitch):
        """One named connection; returns the z of its contact point."""
        if kind in ("male_down", "male_up", "female_up", "female_down"):
            side = 0.64 if pitch > 2.2 else 0.5
            if kind == "male_down":
                lo, hi, cz = -8.5, t + 1.2, -8.5
            elif kind == "male_up":
                lo, hi, cz = -1.2, t + 8.5, t + 8.5
            elif kind == "female_up":
                lo, hi, cz = -3.0, t + 8.5, t + 8.5
                # the socket's opening
                self.box(1.0, 1.0, 0.2, (x - 0.5, y - 0.5, t + 8.35), "dark", self._name("Opening"))
            else:
                lo, hi, cz = -8.5, t + 1.2, -8.5
            self.box(side, side, hi - lo, (x - side / 2, y - side / 2, lo), "gold", body)
            if first:
                # pin 1: a square copper pad under the solder joint
                self.box(1.7, 1.7, 0.05, (x - 0.85, y - 0.85, t), "copper", self._name("Pin1"))
            return cz
        if kind == "screw":
            self.cyl(3.0, 0.6, (x, y, t + 10.0), "Z", "steel", body)
            return t + 10.0
        if kind in ("jst_xh", "jst_ph", "jst_sh"):
            side = 0.64 if kind == "jst_xh" else 0.5 if kind == "jst_ph" else 0.3
            h = {"jst_xh": 7.0, "jst_ph": 6.0, "jst_sh": 2.9}[kind]
            self.box(side, side, h + t + 2.0 - 0.5, (x - side / 2, y - side / 2, -2.0), "tin", body)
            return t + h - 0.5
        # pads
        w = min(pitch * 0.6, 1.6)
        self.box(w, w * 1.3, 0.05, (x - w / 2, y - w * 0.65, t), "gold", body)
        return t + 0.05

    def size(self):
        return [round(h - l, 2) for l, h in zip(self.lo, self.hi)]

    def pinout_text(self) -> str:
        """The pin table as plain text, grouped by connector."""
        if not self.pinout:
            return ""
        out = [f"{self.name}: pinout", ""]
        groups: dict[str, list] = {}
        for p in self.pinout:
            groups.setdefault(p["group"], []).append(p)
        for g, pins in groups.items():
            out.append(f"{g} ({pins[0]['kind'].replace('_', ' ')}, {len(pins)} pins)")
            for p in sorted(pins, key=lambda q: (isinstance(q["num"], str), q["num"])):
                where = f"at x {p['at'][0]:.2f}, y {p['at'][1]:.2f} mm" if p.get("at") else ""
                out.append(f"  {p['num']:>3}  {p['name']:<16} {where}".rstrip())
            out.append("")
        if self.pin_source:
            out.append(f"Source: {self.pin_source}")
        return "\n".join(out)

    def script(self):
        return {"commands": [{k: v for k, v in c.items() if not k.startswith("_")} for c in self.cmds]}

    def record(self):
        L, W, H = self.size()
        return {"id": self.id, "name": self.name, "category": self.category, "family": self.family, "desc": self.desc,
                "source": self.source, "mount": self.mount, "tags": self.tags, "size": f"{L:g} × {W:g} × {H:g} mm",
                "bbox": [self.lo, self.hi], "pins": len(self.pinout), "pin_source": self.pin_source,
                "leds": len(getattr(self, "leds", []))}
