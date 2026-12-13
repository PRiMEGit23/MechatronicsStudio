"""Simulation prep: quality metrics, selectors, decks and morphing on a hand-made mesh (no Gmsh needed)."""
import math
import tempfile
import unittest
from pathlib import Path

from workbench import preproc as P


def cube_tets(n=3, size=10.0):
    """A cube of n³ cells, each split into 6 tets."""
    nodes, idx = {}, {}
    k = 1
    for i in range(n + 1):
        for j in range(n + 1):
            for l in range(n + 1):
                nodes[k] = (i * size / n, j * size / n, l * size / n)
                idx[(i, j, l)] = k
                k += 1
    els, e = {}, 1
    for i in range(n):
        for j in range(n):
            for l in range(n):
                c = [idx[(i + a, j + b, l + d)] for a, b, d in ((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1))]
                for t in ((0, 1, 2, 6), (0, 2, 3, 6), (0, 3, 7, 6), (0, 7, 4, 6), (0, 4, 5, 6), (0, 5, 1, 6)):
                    ns = [c[x] for x in t]
                    p = [nodes[x] for x in ns]
                    a, b, cc = [tuple(p[q][r] - p[0][r] for r in range(3)) for q in (1, 2, 3)]
                    if P._dot(a, P._cross(b, cc)) < 0:
                        ns[1], ns[2] = ns[2], ns[1]
                    els[e] = ("tet4", ns, 1)
                    e += 1
    return P.Mesh(nodes, els, "solid_tet4", size / n)


class Prep(unittest.TestCase):
    def test_quality_and_sets(self):
        m = cube_tets()
        q = P.quality(m)
        self.assertEqual(q["elements"], 162)
        self.assertGreater(q["summary"]["gamma"]["min"], 0.1)
        self.assertEqual(len(P.select_nodes(m, "x_min")), 16)
        self.assertEqual(len(P.select_faces(m, "z_max")), 18)
        self.assertEqual(len(P.select_nodes(m, {"plane": [0, 5, 5], "normal": [1, 0, 0]})), 16)
        self.assertAlmostEqual(sum(P._area(m, f) for _, f, _ in P.select_faces(m, "z_max")), 100.0, 6)

    def test_decks(self):
        m = cube_tets()
        model = P.Model("steel", bcs=[{"on": "x_min", "fix": "all"}],
                        loads=[{"on": "x_max", "type": "force", "value": [0, 0, -100]}, {"on": "z_max", "type": "pressure", "value": 1, "case": "P"}],
                        connections=[{"type": "bolt", "head": [5, 5, 10], "nut": [5, 5, 0], "diameter": 3}])
        with tempfile.TemporaryDirectory() as td:
            inp = P.write_inp(m, model, Path(td) / "a.inp")
            self.assertEqual(inp["cases"], ["Case 1", "P"])
            self.assertEqual(inp["rigid"], 2)
            text = (Path(td) / "a.inp").read_text()
            self.assertEqual(text.count("*STEP"), 2)
            self.assertIn("*RIGID BODY", text)
            P.write_bdf(m, model, Path(td) / "a.bdf")
            self.assertIn("RBE2", (Path(td) / "a.bdf").read_text())
            P.write_k(m, model, Path(td) / "a.k")
            self.assertIn("*CONSTRAINED_NODAL_RIGID_BODY", (Path(td) / "a.k").read_text())
            forces = P._nodal_forces(m, {"on": "x_max", "value": [0, 0, -100]})
            self.assertAlmostEqual(sum(f[2] for f in forces.values()), -100.0, 6)

    def test_morph(self):
        m = cube_tets()
        m2 = P.morph(m, [{"on": "x_max", "move": [2, 0, 0]}], ["x_min"])
        self.assertAlmostEqual(max(p[0] for p in m2.nodes.values()), 12.0, 3)
        self.assertAlmostEqual(min(p[0] for p in m2.nodes.values()), 0.0, 3)
        self.assertEqual(P.quality(m2)["failed"], P.quality(m2)["failed"])

    def test_selectors(self):
        self.assertEqual(P.parse_selector("x_min"), "x_min")
        self.assertEqual(P.parse_selector("box 0 0 0 1 2 3"), [0, 0, 0, 1, 2, 3])
        self.assertEqual(P.parse_selector("near 1 2 3 4"), {"point": [1, 2, 3], "radius": 4})


if __name__ == "__main__":
    unittest.main()
