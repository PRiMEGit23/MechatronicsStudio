"""The Fasteners section: its catalogue against the standards' numbers, and its separation from the parts library."""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from workbench import fasteners as F  # noqa: E402
from workbench import parts as P  # noqa: E402


class Catalogue(unittest.TestCase):
    def test_families_and_sizes(self):
        fams = F.families()
        self.assertGreaterEqual(len(fams), 60)
        keys = [f.key for f in fams]
        self.assertEqual(len(keys), len(set(keys)))
        for want in ("socket_head_cap_screw", "hex_nut", "nyloc", "nyloc_thin", "flange_nut", "heat_set_insert", "standoff_ff",
                     "circlip_shaft", "e_clip", "blind_rivet_dome", "t_nut", "washer", "spring_washer", "dowel_pin"):
            self.assertIn(want, keys)
        for f in fams:
            self.assertTrue(f.sizes, f.key)

    def test_kernel_table_covers_every_kernel_family(self):
        table = F._kernel_table()
        for key in F.KERNEL:
            self.assertIn(key, table, key)
            self.assertTrue(table[key]["sizes"], key)

    def test_standards_numbers(self):
        # ISO 10511 thin nyloc M3: s 5.5, h 4; ISO 7040 M8: h 9.5; DIN 6923 M6 flange 14.2
        self.assertEqual(F.NYLOC_THIN["M3"], {"s": 5.5, "h": 4.0, "m": 2.4})
        self.assertEqual(F.NYLOC_REG["M8"]["h"], 9.5)
        self.assertEqual(F.FLANGE_6923["M6"]["dc"], 14.2)
        # ISO 273 medium clearance and ISO 2306 tap drills
        self.assertEqual(F.holes_for(3)["clearance_mm"]["medium"], 3.4)
        self.assertEqual(F.holes_for(6)["tap_drill_mm"], 5.0)
        self.assertAlmostEqual(F.minor(8), 6.647, places=3)
        for s, d in F.NYLOC_REG.items():
            self.assertGreater(d["h"], d["m"], s)
        for s, d in F.HEATSET.items():
            self.assertLess(d["hole"], d["od"], s)
            self.assertGreater(d["hole"], d["d"], s)
        for s, d in F.CIRCLIP_471.items():
            self.assertLess(d["groove"], d["d"], s)
        for s, d in F.CIRCLIP_472.items():
            self.assertGreater(d["groove"], d["d"], s)

    def test_every_built_family_builds_a_script(self):
        for f in F.families():
            if f.kernel:
                continue
            s, dims, L = next(iter(f.items()))
            p = f.make(s, L)
            cmds = p.script()["commands"]
            self.assertTrue(cmds, f.key)
            for c in cmds:
                self.assertFalse(any(k.startswith("_") for k in c), f.key)
                if c["command"] == "sketch.line":
                    pts = c["params"]["points"]
                    for a, b in zip(pts, pts[1:] + ([pts[0]] if c["params"].get("closed") else [])):
                        self.assertNotEqual(a, b, f"{f.key}: zero-length line")

    def test_search_info_get(self):
        r = F.search("nyloc m4")
        self.assertEqual({x["key"] for x in r["families"]}, {"nyloc", "nyloc_thin"})
        self.assertEqual(r["families"][0]["sizes"], ["M4"])
        self.assertEqual([x["key"] for x in F.search("brass insert")["families"]], ["heat_set_insert"])
        i = F.info("heat_set_insert", "M3 × 5.7")
        self.assertEqual(i["holes"]["insert_hole_mm"], 4.0)
        g = F.get("socket_head_cap_screw", "M3")
        self.assertEqual(g["command"], "parts.insert")
        self.assertTrue(g["params"]["auto_length"])
        self.assertFalse(F.get("nyloc", "M99")["ok"])


class Separation(unittest.TestCase):
    def test_no_fasteners_in_the_parts_library(self):
        pat = re.compile(r"\b(cap screw|hex bolt|hex nut|nyloc|lock nut|washer|heat-set|dowel pin|t-nut|standoff|thumb nut|rivet|circlip)\b", re.I)
        left = [p.name for p in P._parts().values() if pat.search(p.name)]
        self.assertEqual(left, [])

    def test_part_boxes_ignore_dropped_placeholders(self):
        parts = P._parts()
        L, W, _ = parts["arduino-nano"].size()
        self.assertLess(abs(L - 44.5), 1.5)
        self.assertLess(abs(W - 17.8), 1.0)
        L, W, _ = parts["a4988-stepper-driver"].size()
        self.assertLess(abs(L - 20.3), 0.5)


if __name__ == "__main__":
    unittest.main()
