"""The electronic components: symbol pins, footprint pads and 3D bodies agree; sizes are the packages'."""
import unittest

from workbench import parts
from workbench.parts import ecad_export
from workbench.parts.components import COMPONENTS, SHEETS, SLOTS, WATTS
from workbench.parts.packages import PACKAGES


def gap(a, b):
    dx, dy = max(a[0] - b[2], b[0] - a[2]), max(a[1] - b[3], b[1] - a[3])
    return max(dx, dy) if dx < 0 or dy < 0 else (dx * dx + dy * dy) ** 0.5


class Packages(unittest.TestCase):
    def test_pads_do_not_touch(self):
        for pk in PACKAGES.values():
            for i, a in enumerate(pk.pads):
                for b in pk.pads[i + 1:]:
                    if a.num != b.num:
                        self.assertGreaterEqual(gap(a.box(), b.box()), 0.1999, f"{pk.name}: pads {a.num} and {b.num}")

    def test_holes_leave_a_ring(self):
        for pk in PACKAGES.values():
            for p in pk.pads:
                if p.drill:
                    self.assertGreaterEqual(min(p.w, p.h) - p.drill, 0.3, f"{pk.name} pad {p.num}")
                    self.assertGreaterEqual(max(p.w, p.h) - p.drill - p.slot, 0.3, f"{pk.name} pad {p.num}")

    def test_courtyard_holds_pads_and_body(self):
        for pk in PACKAGES.values():
            hx, hy = pk.half
            for x0, y0, x1, y1 in [p.box() for p in pk.pads] + [pk.body]:
                self.assertTrue(-hx - 0.01 <= x0 and x1 <= hx + 0.01 and -hy - 0.01 <= y0 and y1 <= hy + 0.01, pk.name)

    def test_silkscreen_is_clear_of_pads(self):
        for pk in PACKAGES.values():
            for x0, y0, x1, y1 in pk.silk:
                ln = (min(x0, x1) - 0.075, min(y0, y1) - 0.075, max(x0, x1) + 0.075, max(y0, y1) + 0.075)
                for p in pk.pads:
                    self.assertGreaterEqual(gap(ln, p.box()), 0.1, f"{pk.name} pad {p.num}")

    def test_package_dimensions(self):
        # (package, pads, pitch between pads 1 and 2, row to row) from the package standards
        for name, n, pitch, row in (("SOIC-8", 8, 1.27, 5.4), ("SOIC-16 wide", 16, 1.27, 9.3), ("TSSOP-20", 20, 0.65, 5.74), ("DIP-8", 8, 2.54, 7.62), ("DIP-40 wide", 40, 2.54, 15.24),
                                    ("LQFP-48", 48, 0.5, 8.5), ("TQFP-32", 32, 0.8, 8.5), ("QFN-56 7x7", 57, 0.4, 6.9), ("TO-220", 3, 2.54, None), ("TO-247", 3, 5.45, None),
                                    ("Header 1x4 2.54", 4, 2.54, None), ("JST XH 1x4", 4, 2.5, None), ("JST PH 1x2", 2, 2.0, None), ("Screw terminal 1x2 5.08", 2, 5.08, None),
                                    ("SOT-23", 3, 1.9, 2.2), ("SOT-23-5", 5, 0.95, 2.5)):
            pk = PACKAGES[name]
            at = {p.num: (p.x, p.y) for p in pk.pads}
            self.assertEqual(len(pk.nums()), n, name)
            d = ((at["1"][0] - at["2"][0]) ** 2 + (at["1"][1] - at["2"][1]) ** 2) ** 0.5
            self.assertAlmostEqual(d, pitch, 3, name)
            if row:
                xs, ys = [p.x for p in pk.pads], [p.y for p in pk.pads]
                self.assertAlmostEqual(max(ys) - min(ys) if name == "SOT-23" else max(xs) - min(xs), row, 3, name)

    def test_saved_boards_keep_their_pads(self):
        # these footprints were in the app before: a pad that moved would break routed boards
        for name, num, x, y in (("0402", "1", -0.5, 0), ("0603", "1", -0.8, 0), ("0805", "2", 0.95, 0), ("1206", "2", 1.45, 0), ("SOD-123", "1", -1.65, 0), ("SMA", "1", -2.0, 0),
                                ("Electrolytic 6.3x5.4", "1", -2.45, 0), ("Inductor 1210", "2", 1.5, 0), ("Crystal 3225", "3", 1.1, 0.8), ("SOT-23", "3", 0, 1.1), ("SOT-223", "4", 0, 3.15),
                                ("SOIC-8", "1", -2.7, 1.905), ("SOIC-14", "14", 2.7, 3.81), ("SOIC-16", "9", 2.7, -4.445), ("DIP-8", "5", 3.81, -3.81), ("DIP-14", "1", -3.81, 7.62),
                                ("TQFP-32", "9", -2.8, -4.25), ("QFN-32 5x5", "33", 0, 0), ("Mounting hole M3", "1", 0, 0), ("Header 1x20 2.54", "1", 0, 24.13), ("JST XH 1x20", "20", 0, -23.75)):
            p = next(p for p in PACKAGES[name].pads if p.num == num)
            self.assertAlmostEqual(p.x, x, 3, name)
            self.assertAlmostEqual(p.y, y, 3, name)

    def test_model_pins_stand_on_the_pads(self):
        lib = parts._parts()
        for pk in PACKAGES.values():
            for m in pk.models.values():
                self.assertIs(lib[m.id], m)
                self.assertEqual({q["name"] for q in m.pinout}, set(pk.nums()), m.name)
                bodies = {c["params"].get("body_name"): c for c in m.cmds}
                for q in m.pinout:
                    b = bodies[f"Pin {q['name']}"]
                    pad = next(p for p in pk.pads if p.num == q["name"])
                    v = b["params"]
                    if b["command"] == "solid.box":
                        lo, hi = v["corner"][:2], [v["corner"][0] + v["length"], v["corner"][1] + v["width"]]
                    else:
                        r = v["diameter"] / 2
                        lo, hi = [v["base"][0] - r, v["base"][1] - r], [v["base"][0] + r, v["base"][1] + r]
                    self.assertLess(gap((*lo, *hi), pad.box()), 0, f"{m.name} pin {q['name']}")
                    if pad.drill:
                        self.assertTrue(lo[0] < pad.x < hi[0] and lo[1] < pad.y < hi[1], f"{m.name} pin {q['name']}")


class Components(unittest.TestCase):
    def test_names_are_unique(self):
        names = [c.name for c in COMPONENTS]
        self.assertEqual(len(names), len(set(names)))

    def test_every_pin_has_its_pad(self):
        for c in COMPONENTS:
            for o in c.options:
                nums = [n for n, _ in o.pins]
                self.assertEqual(len(nums), len(set(nums)), f"{c.name} {o.footprint}")
                self.assertEqual(set(nums), set(PACKAGES[o.footprint].nums()), f"{c.name} {o.footprint}")

    def test_symbols_find_their_pins(self):
        for c in COMPONENTS:
            need = SLOTS[c.kind].split()
            for o in c.options:
                have = [n for _, n in o.pins]
                for s in need:
                    self.assertIn(s, have, f"{c.name} {o.footprint}")

    def test_packages_of_one_part_have_the_same_pins(self):
        for c in COMPONENTS:
            if c.group in ("Generic ICs", "Connectors") or c.kind != "Ic":
                continue
            sets = [{n for _, n in o.pins if n not in ("NC", "GND", "ADC6", "ADC7")} for o in c.options]
            for s in sets[1:]:
                self.assertEqual(s, sets[0], c.name)

    def test_models_exist(self):
        lib = parts._parts()
        for c in COMPONENTS:
            for o in c.options:
                if PACKAGES[o.footprint].height > 0:
                    self.assertIn(o.model, lib, f"{c.name} {o.footprint}")

    def test_limits_are_the_ratings(self):
        by = {c.name: c for c in COMPONENTS}
        for name, limits in (("2N3904", (40, 0.2, 0)), ("1N4007", (1000, 1, 0)), ("1N4148", (100, 0.15, 0)), ("IRLZ44N", (55, 47, 0)), ("AO3400A", (30, 5.7, 0)),
                             ("BD139", (80, 1.5, 0)), ("LED, red", (0, 0.02, 0)), ("Resistor", (0, 0, 0))):
            self.assertEqual(by[name].limits, limits, name)
        for c in COMPONENTS:
            if c.spice and c.kind != "Zener":
                self.assertTrue(any(c.limits), f"{c.name} is simulated, and nothing says what it stands")
        self.assertLessEqual(set(WATTS), set(PACKAGES))

    def test_every_datasheet_rating_is_one_of_the_parts(self):
        # a datasheet stands behind the exact words shown, for a part number the library has
        seen = set()
        for c in COMPONENTS:
            for o in c.options:
                url, read = o.sheet
                if url:
                    seen.add(o.mpn)
                    self.assertTrue(url.startswith("https://") and read, o.mpn)
                    self.assertLessEqual(set(read), set(c.rated), f"{c.name} {o.mpn}")
        self.assertEqual(seen, set(SHEETS))
        by = {c.name: c for c in COMPONENTS}
        self.assertEqual(by["1N4148"].rated, ["100 V", "150 mA (300 mA DO-35)", "4 ns"])
        self.assertEqual(by["LM358"].rated, ["3–30 V", "0.7 MHz"], "TI recommends 30 V at most; 32 V is what destroys it")
        self.assertEqual(next(o for o in by["2N3904"].options if o.mpn == "2N3904").sheet, ("", ()), "read for MMBT3904 only")

    def test_the_apps_table_is_current(self):
        self.assertTrue(ecad_export.TARGET.is_file() and ecad_export.TARGET.read_text(encoding="utf-8") == ecad_export.render(),
                        "run: python -m workbench.parts.ecad_export")


if __name__ == "__main__":
    unittest.main()
