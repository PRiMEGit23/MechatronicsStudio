"""The machine-element families: present, searchable, and true to the standards they name."""
import sys
import unittest
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from workbench import parts as P  # noqa: E402
from workbench.parts import families_mechanical as M  # noqa: E402

FAMS = (M.gears_more, M.bearings_extra, M.joints, M.handles_clamps, M.locating, M.springs_more, M.seals, M.cables, M.stock, M.fluid, M.rigging)


class Mechanical(unittest.TestCase):
    def test_every_family_is_in_the_library(self):
        lib = P._parts()
        made = [p for f in FAMS for p in f()]
        self.assertGreater(len(made), 700)
        for p in made:
            self.assertIn(p.id, lib)
        cats = Counter(p.category for p in made)
        for c in (M.T, M.B, M.J, M.H, M.L, M.S, M.SE, M.C, M.ST, M.F, M.R):
            self.assertGreater(cats[c], 5, c)

    def test_scripts_are_clean(self):
        for f in FAMS:
            for p in f():
                cmds = p.script()["commands"]
                self.assertTrue(cmds, p.id)
                for c in cmds:
                    if c["command"] == "sketch.line":
                        pts = c["params"]["points"]
                        self.assertGreaterEqual(len(pts), 3, p.id)
                        for a, b in zip(pts, pts[1:]):
                            self.assertNotEqual(a, b, p.id)

    def test_standard_numbers(self):
        lib = P._parts()
        # DIN 6885 A: 5 × 5 key for Ø12–17 shafts, keyway 3.0 deep in the shaft
        k = lib["key-5x5x20"]
        self.assertEqual(k.size(), [20, 5, 5])
        self.assertIn("5 P9 × 3.0 deep", k.mount)
        # ISO 3601 O-ring 20 × 2.5: outside Ø25, groove 3.38 × 1.88
        o = lib["oring-20x2.5"]
        self.assertAlmostEqual(o.size()[0], 25.0, places=2)
        self.assertIn("3.38 wide × 1.88 deep", o.mount)
        # DIN 3760 seal 20 × 35 × 7
        self.assertEqual(lib["oilseal-20x35x7"].size(), [35, 35, 7])
        # ISO 3245 HK0810: Ø12 × 10
        self.assertEqual(lib["needle-hk0810"].size(), [12, 12, 10])
        # tapered roller 30204: 47 × 15.25
        s = lib["taper-30204"].size()
        self.assertEqual((s[0], s[2]), (47, 15.25))
        # DIN 2093 A 20: 20 outside, 1.55 free height
        s = lib["discspring-20"].size()
        self.assertEqual((s[0], round(s[2], 2)), (20, 1.55))

    def test_search_finds_them(self):
        for q, want in (("rod end m8", "rodend-"), ("toggle clamp", "toggle-"), ("o-ring 20", "oring-20"), ("gas spring", "gasspring-"),
                        ("drag chain", "cablechain-"), ("worm wheel", "wormwheel-"), ("carbon tube", "cf-tube-"), ("indexing plunger", "indexplunger-")):
            hits = [r["id"] for r in P.search(q, "", 50)]
            self.assertTrue(any(h.startswith(want) for h in hits), (q, hits[:5]))


if __name__ == "__main__":
    unittest.main()
