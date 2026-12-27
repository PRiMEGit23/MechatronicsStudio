"""Simulation pre-processing (ANSA-style): meshing, mesh quality and repair, connections, loads,
solver decks and morphing.

The mesh is made by the Gmsh program, run as its own process (Gmsh is GPL; this module only writes
its script and reads its .msh output). Everything after that is here, in plain Python:

* mesh(step, kind, size, ...)            -> Mesh  (solid tet4/tet10, hex-dominant, shell tri/quad)
* quality(mesh, limits)                  -> per-element metrics, failures, worst elements
* repair(...)                            -> remesh with optimisation and smoothing
* Model: material + property, connections (spot welds, bolts, contacts), boundary conditions and
  load cases on node/face sets picked by side, box or a model face's bounding box
* write_inp / write_bdf / write_k        -> CalculiX & Abaqus, Nastran, LS-DYNA decks
* morph(mesh, handles)                   -> radial-basis-function morph of the nodes
* mesh_glb(mesh, colour_of)              -> the surface as glTF, coloured (by part or by quality)

Units: mm, N, MPa, tonne/mm³ (the consistent set CalculiX, Nastran and LS-DYNA users expect).
"""
from __future__ import annotations

import json
import math
import re
import struct
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .common import find_program, run

INSTALL_GMSH = "Install Gmsh (gmsh.info, free) and put gmsh.exe on PATH, or set GMSH to its path"

# Gmsh element type -> (name, node count, dimension)
ETYPES = {1: ("line2", 2, 1), 2: ("tri3", 3, 2), 3: ("quad4", 4, 2), 4: ("tet4", 4, 3), 5: ("hex8", 8, 3), 6: ("prism6", 6, 3),
          7: ("pyr5", 5, 3), 8: ("line3", 3, 1), 9: ("tri6", 6, 2), 10: ("quad9", 9, 2), 11: ("tet10", 10, 3), 15: ("point", 1, 0),
          16: ("quad8", 8, 2), 17: ("hex20", 20, 3)}
# Faces of solid elements (corner nodes, outward with right-hand rule)
SOLID_FACES = {"tet4": [(0, 2, 1), (0, 1, 3), (1, 2, 3), (0, 3, 2)], "tet10": [(0, 2, 1), (0, 1, 3), (1, 2, 3), (0, 3, 2)],
               "hex8": [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)],
               "prism6": [(0, 2, 1), (3, 4, 5), (0, 1, 4, 3), (1, 2, 5, 4), (2, 0, 3, 5)],
               "pyr5": [(0, 3, 2, 1), (0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)]}

MATERIALS = {  # E MPa, nu, density t/mm³, yield MPa
    "steel": (210000, 0.30, 7.85e-9, 250), "stainless_304": (193000, 0.29, 8.0e-9, 215), "al6061_t6": (68900, 0.33, 2.70e-9, 276),
    "al7075_t6": (71700, 0.33, 2.81e-9, 503), "titanium_6al4v": (113800, 0.34, 4.43e-9, 880), "pla": (3500, 0.36, 1.24e-9, 50),
    "petg": (2100, 0.38, 1.27e-9, 45), "abs": (2300, 0.35, 1.04e-9, 40), "nylon_pa12": (1700, 0.40, 1.01e-9, 48),
    "pc": (2400, 0.37, 1.20e-9, 62), "cfrp_quasi_iso": (50000, 0.30, 1.55e-9, 500), "fr4": (24000, 0.12, 1.85e-9, 300),
}


@dataclass
class Mesh:
    nodes: dict[int, tuple[float, float, float]]
    elements: dict[int, tuple[str, list[int], int]]          # id -> (type, nodes, geometry entity)
    kind: str = ""
    size: float = 0.0
    source: str = ""
    note: str = ""

    def of_dim(self, dim: int):
        return {e: v for e, v in self.elements.items() if ETYPES_BY_NAME[v[0]][1] == dim}

    def counts(self) -> dict:
        c: dict[str, int] = {}
        for t, _, _ in self.elements.values():
            c[t] = c.get(t, 0) + 1
        return c

    def bbox(self):
        xs, ys, zs = zip(*self.nodes.values())
        return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))

    def to_json(self) -> dict:
        return {"nodes": {str(k): v for k, v in self.nodes.items()}, "elements": {str(k): [t, ns, g] for k, (t, ns, g) in self.elements.items()},
                "kind": self.kind, "size": self.size, "source": self.source, "note": self.note}

    @classmethod
    def from_json(cls, d: dict) -> "Mesh":
        return cls({int(k): tuple(v) for k, v in d["nodes"].items()}, {int(k): (v[0], v[1], v[2]) for k, v in d["elements"].items()},
                   d.get("kind", ""), d.get("size", 0.0), d.get("source", ""), d.get("note", ""))


ETYPES_BY_NAME = {v[0]: (v[1], v[2]) for v in ETYPES.values()}

# ------------------------------------------------------------------------------------------ meshing

MESH_KINDS = {
    "solid_tet4": "Solid, linear tetrahedra (fast, stiff: use fine)",
    "solid_tet10": "Solid, quadratic tetrahedra (the usual choice for stress)",
    "solid_hex": "Solid, hex-dominant (recombined; hexes where it can)",
    "shell_tri": "Shell, triangles (sheet metal, mid-surfaces)",
    "shell_quad": "Shell, quad-dominant (sheet metal, mid-surfaces)",
}


def _geo(step: Path, kind: str, size: float, min_size: float, curvature: int, optimise: bool, smoothing: int) -> str:
    dim = 3 if kind.startswith("solid") else 2
    lines = ['SetFactory("OpenCASCADE");', 'Geometry.OCCTargetUnit = "MM";', f'Merge "{step.as_posix()}";',
             f"Mesh.MeshSizeMax = {size:g};", f"Mesh.MeshSizeMin = {min_size:g};", f"Mesh.MeshSizeFromCurvature = {curvature};",
             "Mesh.MshFileVersion = 2.2;", "Mesh.SaveAll = 1;", f"Mesh.Smoothing = {smoothing};",
             # bodies that touch or overlap share their interfaces (one connected mesh)
             "Coherence;"]
    if kind == "solid_tet10":
        lines += ["Mesh.ElementOrder = 2;", "Mesh.SecondOrderLinear = 0;", "Mesh.HighOrderOptimize = 1;" if optimise else ""]
    if kind == "solid_hex":
        lines += ["Mesh.Algorithm = 8;", "Mesh.RecombineAll = 1;", "Mesh.Recombine3DAll = 1;", "Mesh.Algorithm3D = 9;",
                  "Mesh.Recombine3DLevel = 2;", "Mesh.Recombine3DConformity = 2;"]
    if kind == "shell_quad":
        lines += ["Mesh.Algorithm = 8;", "Mesh.RecombineAll = 1;", "Mesh.RecombinationAlgorithm = 1;"]
    if optimise and dim == 3:
        lines += ["Mesh.Optimize = 1;", "Mesh.OptimizeNetgen = 1;"]
    lines.append(f"Mesh {dim};")
    return "\n".join(l for l in lines if l) + "\n"


def read_msh(path: Path) -> Mesh:
    """Read a Gmsh 2.2 ASCII mesh."""
    nodes, elements = {}, {}
    with open(path, encoding="utf-8", errors="replace") as f:
        lines = iter(f.read().splitlines())
    for line in lines:
        if line.strip() == "$Nodes":
            n = int(next(lines))
            for _ in range(n):
                p = next(lines).split()
                nodes[int(p[0])] = (float(p[1]), float(p[2]), float(p[3]))
        elif line.strip() == "$Elements":
            n = int(next(lines))
            for _ in range(n):
                p = list(map(int, next(lines).split()))
                eid, et, ntags = p[0], p[1], p[2]
                if et not in ETYPES:
                    continue
                tags = p[3:3 + ntags]
                ent = tags[1] if len(tags) > 1 else 0
                elements[eid] = (ETYPES[et][0], p[3 + ntags:], ent)
    return Mesh(nodes, elements)


def mesh(step: str | Path, kind: str = "solid_tet10", size: float | None = None, min_size: float | None = None,
         curvature: int = 12, optimise: bool = True, smoothing: int = 2, timeout: int = 900) -> Mesh:
    """Mesh a STEP file with Gmsh. `size`: target element size (mm, default the part's size / 20)."""
    step = Path(step)
    if kind not in MESH_KINDS:
        raise ValueError(f"mesh kind must be one of {', '.join(MESH_KINDS)}")
    exe = find_program("gmsh", "gmsh.exe", env_var="GMSH")
    if not exe:
        raise RuntimeError(INSTALL_GMSH)
    if not size:
        from .fea import _step_bbox
        bb = _step_bbox(step)
        diag = math.dist(bb[0], bb[1]) if bb else 100.0
        size = max(diag / 20, 0.2)
    min_size = min_size or size / 6
    with tempfile.TemporaryDirectory() as td:
        geo = Path(td) / "mesh.geo"
        out = Path(td) / "mesh.msh"
        geo.write_text(_geo(step, kind, size, min_size, curvature, optimise, smoothing), encoding="utf-8")
        r = run([exe, str(geo), "-o", str(out), "-format", "msh2", "-save"] + (["-3"] if kind.startswith("solid") else ["-2"]),
                timeout=timeout)
        note = ""
        if not out.exists() and kind == "solid_hex":
            # hex-dominant recombination failed on this shape: quadratic tets are the honest fallback
            geo.write_text(_geo(step, "solid_tet10", size, min_size, curvature, optimise, smoothing), encoding="utf-8")
            r = run([exe, str(geo), "-o", str(out), "-format", "msh2", "-save", "-3"], timeout=timeout)
            kind, note = "solid_tet10", "hex-dominant could not recombine this shape; meshed with quadratic tets instead"
        if not out.exists():
            raise RuntimeError("Gmsh did not mesh it: " + (r.get("stdout", "") + r.get("stderr", ""))[-900:])
        m = read_msh(out)
    # keep only the elements of the analysed dimension (and the boundary faces for solids, for sets)
    dim = 3 if kind.startswith("solid") else 2
    m.elements = {e: v for e, v in m.elements.items() if ETYPES_BY_NAME[v[0]][1] == dim}
    used = {n for _, ns, _ in m.elements.values() for n in ns}
    m.nodes = {n: c for n, c in m.nodes.items() if n in used}
    m.kind, m.size, m.source, m.note = kind, size, str(step), note
    if not m.elements:
        raise RuntimeError("Gmsh made no elements: for a shell mesh give surfaces or a mid-surface; for a solid, a closed body")
    return m


# ------------------------------------------------------------------------------------------ quality

def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _norm(a):
    return math.sqrt(_dot(a, a))


def _angle(a, b):
    c = _dot(a, b) / ((_norm(a) * _norm(b)) or 1e-30)
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))


DEFAULT_LIMITS = {"aspect": 5.0, "min_angle": 20.0, "max_angle": 140.0, "skew": 60.0, "warp": 15.0, "gamma": 0.1, "jacobian": 0.3}


def _tri_metrics(p):
    e = [_norm(_sub(p[(i + 1) % 3], p[i])) for i in range(3)]
    ang = [_angle(_sub(p[(i + 1) % 3], p[i]), _sub(p[(i + 2) % 3], p[i])) for i in range(3)]
    area = _norm(_cross(_sub(p[1], p[0]), _sub(p[2], p[0]))) / 2
    hmin = 2 * area / max(e) if max(e) else 0
    aspect = max(e) / (hmin * 2 / math.sqrt(3)) if hmin else 1e9
    skew = max(abs(a - 60) for a in ang) / 60 * 90
    return {"aspect": aspect, "min_angle": min(ang), "max_angle": max(ang), "skew": skew, "jacobian": 1.0 if area > 0 else -1.0}


def _quad_metrics(p):
    e = [_norm(_sub(p[(i + 1) % 4], p[i])) for i in range(4)]
    ang = [_angle(_sub(p[(i + 1) % 4], p[i]), _sub(p[(i - 1) % 4], p[i])) for i in range(4)]
    n1 = _cross(_sub(p[1], p[0]), _sub(p[3], p[0]))
    n2 = _cross(_sub(p[3], p[2]), _sub(p[1], p[2]))
    warp = _angle(n1, n2) if _norm(n1) and _norm(n2) else 90.0
    # corner Jacobians (scaled): the smallest over the largest
    js = []
    for i in range(4):
        a, b = _sub(p[(i + 1) % 4], p[i]), _sub(p[(i - 1) % 4], p[i])
        js.append(_norm(_cross(a, b)) * (1 if _dot(_cross(a, b), n1) >= 0 else -1))
    jac = min(js) / (max(js) or 1e-30)
    skew = max(abs(a - 90) for a in ang)
    return {"aspect": max(e) / (min(e) or 1e-30), "min_angle": min(ang), "max_angle": max(ang), "skew": skew, "warp": warp, "jacobian": jac}


def _tet_metrics(p):
    a, b, c = _sub(p[1], p[0]), _sub(p[2], p[0]), _sub(p[3], p[0])
    vol = _dot(a, _cross(b, c)) / 6
    edges = [_norm(_sub(p[i], p[j])) for i in range(4) for j in range(i + 1, 4)]
    rms = math.sqrt(sum(x * x for x in edges) / 6)
    # gamma: normalised volume / rms edge³ (1 for a regular tet, 0 for a sliver)
    gamma = abs(vol) / (rms ** 3 / (6 * math.sqrt(2))) if rms else 0
    faces = [(0, 1, 2), (0, 1, 3), (0, 2, 3), (1, 2, 3)]
    area = sum(_norm(_cross(_sub(p[j], p[i]), _sub(p[k], p[i]))) / 2 for i, j, k in faces)
    inr = 3 * abs(vol) / area if area else 0
    aspect = max(edges) / (2 * math.sqrt(6) * inr) if inr else 1e9
    return {"aspect": aspect, "gamma": gamma, "jacobian": 1.0 if vol > 0 else -1.0}


def _hex_metrics(p):
    corners = [(0, 1, 3, 4), (1, 2, 0, 5), (2, 3, 1, 6), (3, 0, 2, 7), (4, 7, 5, 0), (5, 4, 6, 1), (6, 5, 7, 2), (7, 6, 4, 3)]
    js = []
    for o, a, b, c in corners:
        u, v, w = _sub(p[a], p[o]), _sub(p[b], p[o]), _sub(p[c], p[o])
        d = _norm(u) * _norm(v) * _norm(w) or 1e-30
        js.append(_dot(u, _cross(v, w)) / d)
    e = [_norm(_sub(p[i], p[j])) for i, j in ((0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7))]
    return {"aspect": max(e) / (min(e) or 1e-30), "jacobian": min(js)}


def element_metrics(m: Mesh, eid: int) -> dict:
    t, ns, _ = m.elements[eid]
    p = [m.nodes[n] for n in ns]
    if t in ("tri3", "tri6"):
        return _tri_metrics(p[:3])
    if t in ("quad4", "quad8", "quad9"):
        return _quad_metrics(p[:4])
    if t in ("tet4", "tet10"):
        return _tet_metrics(p[:4])
    if t in ("hex8", "hex20"):
        return _hex_metrics(p[:8])
    if t == "prism6":
        return {"aspect": 1.0, "jacobian": 1.0}
    return {}


def _fails(mt: dict, lim: dict) -> list[str]:
    out = []
    if mt.get("aspect", 0) > lim["aspect"]:
        out.append("aspect")
    if "min_angle" in mt and mt["min_angle"] < lim["min_angle"]:
        out.append("min angle")
    if "max_angle" in mt and mt["max_angle"] > lim["max_angle"]:
        out.append("max angle")
    if "skew" in mt and mt["skew"] > lim["skew"]:
        out.append("skew")
    if "warp" in mt and mt["warp"] > lim["warp"]:
        out.append("warp")
    if "gamma" in mt and mt["gamma"] < lim["gamma"]:
        out.append("gamma (sliver)")
    if mt.get("jacobian", 1) < lim["jacobian"]:
        out.append("jacobian" if mt.get("jacobian", 1) > 0 else "inverted")
    return out


def quality(m: Mesh, limits: dict | None = None, worst: int = 12) -> dict:
    lim = {**DEFAULT_LIMITS, **(limits or {})}
    per = {}
    failed = {}
    stats: dict[str, list[float]] = {}
    for eid in m.elements:
        mt = element_metrics(m, eid)
        per[eid] = mt
        for k, v in mt.items():
            stats.setdefault(k, []).append(v)
        f = _fails(mt, lim)
        if f:
            failed[eid] = f
    summary = {}
    for k, vals in stats.items():
        vals.sort()
        summary[k] = {"min": vals[0], "max": vals[-1], "mean": sum(vals) / len(vals), "p05": vals[int(0.05 * (len(vals) - 1))],
                      "p95": vals[int(0.95 * (len(vals) - 1))]}
    by_reason: dict[str, int] = {}
    for f in failed.values():
        for r in f:
            by_reason[r] = by_reason.get(r, 0) + 1

    def badness(eid):
        mt = per[eid]
        return (mt.get("jacobian", 1) < 0, mt.get("aspect", 1) / lim["aspect"] + (lim["gamma"] / max(mt.get("gamma", 1), 1e-6) if "gamma" in mt else 0))
    worst_ids = sorted(failed, key=badness, reverse=True)[:worst]
    worst_rows = []
    for eid in worst_ids:
        t, ns, _ = m.elements[eid]
        c = tuple(sum(m.nodes[n][k] for n in ns) / len(ns) for k in range(3))
        worst_rows.append({"element": eid, "type": t, "why": ", ".join(failed[eid]), "at": [round(x, 2) for x in c],
                           **{k: round(v, 3) for k, v in per[eid].items()}})
    n = len(m.elements)
    return {"elements": n, "nodes": len(m.nodes), "failed": len(failed), "failed_pct": round(100 * len(failed) / n, 2) if n else 0,
            "by_reason": by_reason, "summary": summary, "worst": worst_rows, "limits": lim, "failed_ids": list(failed)}


# ------------------------------------------------------------------------------------------ sets

def _surface_faces(m: Mesh):
    """Boundary faces of a solid mesh (or the shell elements themselves): (element, corner nodes, face number).
    The face number is the solver's (Abaqus S1.., Nastran/LS-DYNA by its corners); 0 for a shell element."""
    if m.kind.startswith("shell"):
        return [(e, ns[:4] if t.startswith("quad") else ns[:3], 0) for e, (t, ns, _) in m.elements.items()]
    count: dict[tuple, list] = {}
    for e, (t, ns, _) in m.elements.items():
        for k, f in enumerate(SOLID_FACES.get(t, []), 1):
            nodes = tuple(ns[i] for i in f)
            count.setdefault(tuple(sorted(nodes)), []).append((e, nodes, k))
    return [v[0] for v in count.values() if len(v) == 1]


def parse_selector(text: str):
    """A selector as typed in a panel: 'x_min', 'box x0 y0 z0 x1 y1 z1', 'near x y z r', or a JSON selector."""
    t = (text or "").strip()
    if not t:
        raise ValueError("empty selector")
    if t[0] in "{[":
        return json.loads(t)
    words = t.replace(",", " ").split()
    if words[0] == "box" and len(words) == 7:
        return [float(x) for x in words[1:]]
    if words[0] == "near" and len(words) in (4, 5):
        v = [float(x) for x in words[1:]]
        return {"point": v[:3], "radius": v[3] if len(v) == 4 else None} if len(v) == 4 else {"point": v[:3]}
    return t


def describe_selector(sel) -> str:
    if isinstance(sel, str):
        return sel
    if isinstance(sel, list):
        return "box " + " ".join(f"{x:g}" for x in sel)
    if "plane" in sel:
        return "face at " + " ".join(f"{x:.1f}" for x in sel["plane"])
    if "point" in sel:
        return "near " + " ".join(f"{x:.1f}" for x in sel["point"]) + (f" r{sel['radius']:g}" if sel.get("radius") else "")
    return json.dumps(sel)


def select_nodes(m: Mesh, sel, tol: float | None = None) -> list[int]:
    """Nodes on a side ('x_min'..'z_max'), in a box [x0,y0,z0,x1,y1,z1], or {"face_box": [...] } (a model face's bounds),
    or {"point": [x,y,z], "radius": r}."""
    tol = tol if tol is not None else max(m.size * 0.25, 1e-3)
    lo, hi = m.bbox()
    if isinstance(sel, dict) and "plane" in sel:
        # a picked planar face: nodes on that plane (optionally within `radius` of the pick)
        c, nv = sel["plane"], sel["normal"]
        nn = _norm(nv) or 1
        nv = (nv[0] / nn, nv[1] / nn, nv[2] / nn)
        r = sel.get("radius")
        return [n for n, p in m.nodes.items() if abs(_dot(_sub(p, c), nv)) <= tol and (not r or math.dist(p, c) <= r)]
    if isinstance(sel, dict) and "point" in sel:
        c, r = sel["point"], sel.get("radius") or m.size
        return [n for n, p in m.nodes.items() if math.dist(p, c) <= r]
    if isinstance(sel, dict) and "face_box" in sel:
        sel = sel["face_box"]
    if isinstance(sel, str):
        mm = re.fullmatch(r"([xyz])_(min|max)", sel.strip().lower())
        if not mm:
            raise ValueError(f"bad selector '{sel}'")
        ax = "xyz".index(mm.group(1))
        target = lo[ax] if mm.group(2) == "min" else hi[ax]
        return [n for n, p in m.nodes.items() if abs(p[ax] - target) <= tol]
    x0, y0, z0, x1, y1, z1 = sel
    return [n for n, (x, y, z) in m.nodes.items() if x0 - tol <= x <= x1 + tol and y0 - tol <= y <= y1 + tol and z0 - tol <= z <= z1 + tol]


def select_faces(m: Mesh, sel, tol=None):
    ns = set(select_nodes(m, sel, tol))
    return [(e, f, k) for e, f, k in _surface_faces(m) if all(n in ns for n in f)]


def _area(m: Mesh, f):
    p = [m.nodes[n] for n in f]
    a = _norm(_cross(_sub(p[1], p[0]), _sub(p[2], p[0]))) / 2
    if len(p) == 4:
        a += _norm(_cross(_sub(p[2], p[0]), _sub(p[3], p[0]))) / 2
    return a


# ------------------------------------------------------------------------------------------ model

@dataclass
class Model:
    """What the deck says beyond the mesh."""
    material: str = "steel"
    thickness: float = 2.0                                      # shells
    bcs: list[dict] = field(default_factory=list)               # {"name","on","fix":"all|x|y|z|xy|..."}
    loads: list[dict] = field(default_factory=list)             # {"name","case","on","type":"force|pressure|gravity","value":[..]|p}
    connections: list[dict] = field(default_factory=list)       # {"type":"spot|bolt|contact","...}
    title: str = "Mechatronics Studio model"


def _resolve_connections(m: Mesh, model: Model):
    """Spot welds and bolts become extra nodes/elements: rigid spiders (RBE2) and beams (CBAR/B31)."""
    extra_nodes, rigid, beams, contacts = {}, [], [], []
    nid = max(m.nodes) + 1
    for c in model.connections:
        kind = c.get("type")
        if kind == "spot":
            r = c.get("radius", 3.0)
            for i, pt in enumerate(c.get("points", [])):
                near = sorted(m.nodes, key=lambda n: math.dist(m.nodes[n], pt))
                # the two sheets: nodes near the point split by distance along the sheet normal (z by default)
                close = [n for n in near[:40] if math.dist(m.nodes[n], pt) <= max(r, m.size)]
                if len(close) < 2:
                    continue
                axis = c.get("axis", 2)
                vals = sorted({round(m.nodes[n][axis], 3) for n in close})
                lo_set = [n for n in close if round(m.nodes[n][axis], 3) == vals[0]]
                hi_set = [n for n in close if round(m.nodes[n][axis], 3) == vals[-1]]
                if not lo_set or not hi_set or lo_set == hi_set:
                    continue
                a, b = nid, nid + 1
                extra_nodes[a] = tuple(sum(m.nodes[n][k] for n in lo_set) / len(lo_set) for k in range(3))
                extra_nodes[b] = tuple(sum(m.nodes[n][k] for n in hi_set) / len(hi_set) for k in range(3))
                rigid += [(a, lo_set), (b, hi_set)]
                beams.append((a, b, c.get("diameter", 5.0), f"spot {i + 1}"))
                nid += 2
        elif kind == "bolt":
            d = c.get("diameter", 6.0)
            a_c, b_c = c["head"], c["nut"]
            sa = select_nodes(m, {"point": a_c, "radius": c.get("head_radius", d)})
            sb = select_nodes(m, {"point": b_c, "radius": c.get("head_radius", d)})
            if sa and sb:
                a, b = nid, nid + 1
                extra_nodes[a], extra_nodes[b] = tuple(a_c), tuple(b_c)
                rigid += [(a, sa), (b, sb)]
                beams.append((a, b, d, c.get("name", "bolt")))
                nid += 2
        elif kind == "contact":
            contacts.append((select_faces(m, c["master"]), select_faces(m, c["slave"]), c.get("friction", 0.0), c.get("name", "contact")))
    return extra_nodes, rigid, beams, contacts


DOF = {"x": [1], "y": [2], "z": [3], "xy": [1, 2], "xz": [1, 3], "yz": [2, 3], "all": [1, 2, 3, 4, 5, 6], "xyz": [1, 2, 3]}


def _nodal_forces(m: Mesh, load: dict) -> dict[int, tuple]:
    """A total force on a set, spread over its nodes by tributary area (faces) or evenly."""
    faces = select_faces(m, load["on"])
    fx, fy, fz = load["value"]
    out: dict[int, list] = {}
    if faces:
        total = sum(_area(m, f) for _, f, _k in faces) or 1
        for _, f, _k in faces:
            share = _area(m, f) / total / len(f)
            for n in f:
                v = out.setdefault(n, [0.0, 0.0, 0.0])
                v[0] += fx * share
                v[1] += fy * share
                v[2] += fz * share
    else:
        ns = select_nodes(m, load["on"])
        for n in ns:
            out[n] = [fx / len(ns), fy / len(ns), fz / len(ns)]
    return {n: tuple(v) for n, v in out.items()}


# ------------------------------------------------------------------------------------------ decks

INP_TYPES = {"tet4": "C3D4", "tet10": "C3D10", "hex8": "C3D8", "prism6": "C3D6", "pyr5": "C3D8", "tri3": "S3", "quad4": "S4",
             "tri6": "S6", "quad8": "S8R", "hex20": "C3D20"}
TET10_TO_INP = [0, 1, 2, 3, 4, 5, 6, 7, 9, 8]


def _cases(model: Model):
    names = []
    for l in model.loads:
        c = l.get("case", "Case 1")
        if c not in names:
            names.append(c)
    return names or ["Case 1"]


def write_inp(m: Mesh, model: Model, path: Path) -> dict:
    """CalculiX / Abaqus input deck."""
    E, nu, rho, _ = MATERIALS.get(model.material, MATERIALS["steel"])
    extra, rigid, beams, contacts = _resolve_connections(m, model)
    L = [f"** {model.title}", "** written by Mechatronics Studio (mm, N, MPa, t/mm^3)", "*HEADING", model.title, "*NODE, NSET=NALL"]
    L += [f"{n}, {x:.6g}, {y:.6g}, {z:.6g}" for n, (x, y, z) in sorted({**m.nodes, **extra}.items())]
    by_type: dict[str, list] = {}
    for e, (t, ns, _) in m.elements.items():
        by_type.setdefault(t, []).append((e, ns))
    for t, els in by_type.items():
        L.append(f"*ELEMENT, TYPE={INP_TYPES[t]}, ELSET=E{t.upper()}")
        for e, ns in els:
            if t == "tet10":
                ns = [ns[i] for i in TET10_TO_INP]
            if t == "pyr5":
                ns = ns[:4] + [ns[4]] * 4
            L.append(f"{e}, " + ", ".join(map(str, ns)))
    L.append("*ELSET, ELSET=EALL")
    L += [f"E{t.upper()}" for t in by_type]
    eid = max(m.elements) + 1
    if beams:
        L.append("*ELEMENT, TYPE=B31, ELSET=EBEAMS")
        for a, b, d, _ in beams:
            L.append(f"{eid}, {a}, {b}")
            eid += 1
    L += ["*MATERIAL, NAME=MAT", "*ELASTIC", f"{E:g}, {nu:g}", "*DENSITY", f"{rho:g}"]
    if m.kind.startswith("shell"):
        L += ["*SHELL SECTION, ELSET=EALL, MATERIAL=MAT", f"{model.thickness:g}"]
    else:
        L += ["*SOLID SECTION, ELSET=EALL, MATERIAL=MAT"]
    for k, (a, b, d, name) in enumerate(beams):
        pass
    if beams:
        L += ["*BEAM SECTION, ELSET=EBEAMS, MATERIAL=MAT, SECTION=CIRC", f"{beams[0][2] / 2:g}", "1., 0., 0."]
    for k, (ref, ns) in enumerate(rigid):
        L += [f"*NSET, NSET=RIG{k}"] + [", ".join(map(str, ns[i:i + 12])) for i in range(0, len(ns), 12)]
        L += [f"*RIGID BODY, NSET=RIG{k}, REF NODE={ref}"]
    for k, (mf, sf, mu, name) in enumerate(contacts):
        if not mf or not sf:
            continue
        L += [f"*SURFACE, NAME=CM{k}, TYPE=ELEMENT"] + [f"{e}, S{k}" if k else f"{e}, SPOS" for e, _f, k in mf]
        L += [f"*SURFACE, NAME=CS{k}, TYPE=ELEMENT"] + [f"{e}, S{k}" if k else f"{e}, SPOS" for e, _f, k in sf]
        L += [f"*SURFACE INTERACTION, NAME=SI{k}", "*SURFACE BEHAVIOR, PRESSURE-OVERCLOSURE=LINEAR", "1e6"]
        if mu:
            L += ["*FRICTION", f"{mu:g}, 1e4"]
        L += [f"*CONTACT PAIR, INTERACTION=SI{k}, TYPE=SURFACE TO SURFACE", f"CS{k}, CM{k}"]
    for k, bc in enumerate(model.bcs):
        ns = select_nodes(m, bc["on"])
        L += [f"*NSET, NSET=BC{k}"] + [", ".join(map(str, ns[i:i + 12])) for i in range(0, len(ns), 12)]
    for case in _cases(model):
        L += ["*STEP", "*STATIC", "*BOUNDARY"]
        for k, bc in enumerate(model.bcs):
            for d in DOF.get(bc.get("fix", "all"), [1, 2, 3]):
                if m.kind.startswith("solid") and d > 3:
                    continue
                L.append(f"BC{k}, {d}, {d}, 0.")
        cl, dl = [], []
        for l in model.loads:
            if l.get("case", "Case 1") != case:
                continue
            if l["type"] == "force":
                for n, f in _nodal_forces(m, l).items():
                    for d in range(3):
                        if abs(f[d]) > 0:
                            cl.append(f"{n}, {d + 1}, {f[d]:.6g}")
            elif l["type"] == "pressure":
                for e, f, k in select_faces(m, l["on"]):
                    dl.append(f"{e}, P{k if k else ''}, {float(l['value']):.6g}")
            elif l["type"] == "gravity":
                g = l.get("value", [0, 0, -9810])
                gm = math.sqrt(sum(x * x for x in g)) or 1
                dl.append(f"EALL, GRAV, {gm:.6g}, {g[0] / gm:.6g}, {g[1] / gm:.6g}, {g[2] / gm:.6g}")
        if cl:
            L += ["*CLOAD"] + cl
        if dl:
            L += ["*DLOAD"] + dl
        L += ["*NODE FILE", "U", "*EL FILE", "S", "*NODE PRINT, NSET=NALL", "U", "*EL PRINT, ELSET=EALL", "S", "*END STEP"]
    path.write_text("\n".join(L) + "\n", encoding="utf-8")
    return {"path": str(path), "format": "CalculiX/Abaqus .inp", "cases": _cases(model), "beams": len(beams), "rigid": len(rigid),
            "contacts": len(contacts)}


def _nas(fields: list) -> str:
    """A small-field Nastran card (8 characters a field)."""
    out = ""
    for i, f in enumerate(fields):
        if isinstance(f, float):
            s = f"{f:.4g}"
            if "e" in s or len(s) > 8:
                s = f"{f:.2e}".replace("e+0", "+").replace("e-0", "-").replace("e+", "+").replace("e-", "-")
            elif "." not in s:
                s += "."
        else:
            s = str(f)
        out += s[:8].ljust(8)
    return out.rstrip()


NAS_TYPES = {"tet4": "CTETRA", "tet10": "CTETRA", "hex8": "CHEXA", "prism6": "CPENTA", "tri3": "CTRIA3", "quad4": "CQUAD4",
             "tri6": "CTRIA6", "quad8": "CQUAD8", "pyr5": "CPYRAM", "hex20": "CHEXA"}


def write_bdf(m: Mesh, model: Model, path: Path) -> dict:
    """Nastran bulk data deck (SOL 101 linear static), one SUBCASE per load case."""
    E, nu, rho, _ = MATERIALS.get(model.material, MATERIALS["steel"])
    extra, rigid, beams, _ = _resolve_connections(m, model)
    cases = _cases(model)
    L = ["$ " + model.title, "$ written by Mechatronics Studio (mm, N, MPa, t/mm^3)", "SOL 101", "CEND", f"TITLE = {model.title}",
         "DISPLACEMENT = ALL", "STRESS = ALL", "SPC = 1"]
    for i, c in enumerate(cases):
        L += [f"SUBCASE {i + 1}", f"  LABEL = {c}", f"  LOAD = {100 + i}"]
    L.append("BEGIN BULK")
    L.append(_nas(["MAT1", 1, float(E), "", float(nu), float(rho)]))
    if m.kind.startswith("shell"):
        L.append(_nas(["PSHELL", 1, 1, float(model.thickness), 1, "", 1]))
    else:
        L.append(_nas(["PSOLID", 1, 1]))
    for n, (x, y, z) in sorted({**m.nodes, **extra}.items()):
        L.append(_nas(["GRID", n, "", float(x), float(y), float(z)]))
    for e, (t, ns, _) in sorted(m.elements.items()):
        card = [NAS_TYPES[t], e, 1] + ns
        if len(card) <= 9:
            L.append(_nas(card))
        else:
            L.append(_nas(card[:9]) + "+")
            rest = card[9:]
            while rest:
                L.append(_nas(["+"] + rest[:8]) + ("+" if len(rest) > 8 else ""))
                rest = rest[8:]
    eid = max(m.elements) + 1
    if beams:
        L.append(_nas(["PROD", 2, 1, float(math.pi * beams[0][2] ** 2 / 4)]))
    for a, b, d, _ in beams:
        L.append(_nas(["CROD", eid, 2, a, b]))
        eid += 1
    for ref, ns in rigid:
        card = ["RBE2", eid, ref, 123456] + ns
        L.append(_nas(card[:9]) + ("+" if len(card) > 9 else ""))
        rest = card[9:]
        while rest:
            L.append(_nas(["+"] + rest[:8]) + ("+" if len(rest) > 8 else ""))
            rest = rest[8:]
        eid += 1
    for bc in model.bcs:
        comps = "".join(str(d) for d in DOF.get(bc.get("fix", "all"), [1, 2, 3]))
        for n in select_nodes(m, bc["on"]):
            L.append(_nas(["SPC1", 1, comps, n]))
    for i, c in enumerate(cases):
        sid = 100 + i
        for l in model.loads:
            if l.get("case", "Case 1") != c:
                continue
            if l["type"] == "force":
                for n, f in _nodal_forces(m, l).items():
                    mag = math.sqrt(sum(x * x for x in f))
                    if mag > 0:
                        L.append(_nas(["FORCE", sid, n, "", float(mag), f[0] / mag, f[1] / mag, f[2] / mag]))
            elif l["type"] == "pressure":
                for e, f, k in select_faces(m, l["on"]):
                    if not k:
                        L.append(_nas(["PLOAD4", sid, e, float(l["value"])]))
                        continue
                    t, ns, _ = m.elements[e]
                    # solids: a face corner, and the corner off the face (tets) or diagonal on it (hexes)
                    g34 = next(n for n in ns[:4] if n not in f) if t.startswith("tet") else f[2]
                    L.append(_nas(["PLOAD4", sid, e, float(l["value"]), "", "", "", f[0], g34]))
            elif l["type"] == "gravity":
                g = l.get("value", [0, 0, -9810])
                gm = math.sqrt(sum(x * x for x in g)) or 1
                L.append(_nas(["GRAV", sid, "", float(gm), g[0] / gm, g[1] / gm, g[2] / gm]))
    L.append("ENDDATA")
    path.write_text("\n".join(L) + "\n", encoding="utf-8")
    return {"path": str(path), "format": "Nastran .bdf (SOL 101)", "cases": cases, "rbe2": len(rigid), "rods": len(beams)}


def write_k(m: Mesh, model: Model, path: Path) -> dict:
    """LS-DYNA keyword deck (implicit static by default; units mm, t, s, N, MPa)."""
    E, nu, rho, _ = MATERIALS.get(model.material, MATERIALS["steel"])
    extra, rigid, beams, contacts = _resolve_connections(m, model)
    shell = m.kind.startswith("shell")
    L = ["*KEYWORD", "*TITLE", model.title, "$ written by Mechatronics Studio (mm, t, s, N, MPa)",
         "*CONTROL_IMPLICIT_GENERAL", "         1       1.0", "*CONTROL_TERMINATION", "       1.0",
         "*PART", "body", "         1         1         1", "*SECTION_SHELL" if shell else "*SECTION_SOLID",
         ("         1        16" if shell else "         1        13" if m.kind == "solid_tet10" else "         1         1")]
    if shell:
        L.append(f"{model.thickness:10.4g}{model.thickness:10.4g}{model.thickness:10.4g}{model.thickness:10.4g}")
    L += ["*MAT_ELASTIC", f"{1:10d}{rho:10.3e}{E:10.4g}{nu:10.4g}", "*NODE"]
    L += [f"{n:8d}{x:16.6g}{y:16.6g}{z:16.6g}" for n, (x, y, z) in sorted({**m.nodes, **extra}.items())]
    L.append("*ELEMENT_SHELL" if shell else ("*ELEMENT_SOLID_TET4TOTET10" if m.kind == "solid_tet10" else "*ELEMENT_SOLID"))
    for e, (t, ns, _) in sorted(m.elements.items()):
        if t in ("tri3",):
            ns = ns + [ns[2]]
        if t == "tet4":
            ns = ns[:3] + [ns[2]] + [ns[3]] * 4
        if t == "tet10":
            L.append(f"{e:8d}{1:8d}")
            L.append("".join(f"{n:8d}" for n in ns))
            continue
        if t == "prism6":
            ns = ns[:3] + [ns[2]] + ns[3:6] + [ns[5]]
        L.append(f"{e:8d}{1:8d}" + "".join(f"{n:8d}" for n in ns[:8]))
    for k, (ref, ns) in enumerate(rigid):
        L += ["*SET_NODE_LIST", f"{1000 + k:10d}"] + ["".join(f"{n:10d}" for n in ns[i:i + 8]) for i in range(0, len(ns), 8)]
        L += ["*CONSTRAINED_NODAL_RIGID_BODY", f"{1000 + k:10d}{0:10d}{1000 + k:10d}"]
    if beams:
        L += ["*PART", "connections", "         2         2         1", "*SECTION_BEAM", "         2         1",
              f"{beams[0][2]:10.4g}{beams[0][2]:10.4g}", "*ELEMENT_BEAM"]
        eid = max(m.elements) + 1
        for a, b, d, _ in beams:
            L.append(f"{eid:8d}{2:8d}{a:8d}{b:8d}")
            eid += 1
    for k, bc in enumerate(model.bcs):
        ns = select_nodes(m, bc["on"])
        dof = DOF.get(bc.get("fix", "all"), [1, 2, 3])
        L += ["*SET_NODE_LIST", f"{2000 + k:10d}"] + ["".join(f"{n:10d}" for n in ns[i:i + 8]) for i in range(0, len(ns), 8)]
        L += ["*BOUNDARY_SPC_SET", f"{2000 + k:10d}{0:10d}" + "".join(f"{1 if d in dof else 0:10d}" for d in range(1, 7))]
    L += ["*DEFINE_CURVE", "         1", "       0.0       0.0", "       1.0       1.0"]
    for l in model.loads:
        if l["type"] == "force":
            for n, f in _nodal_forces(m, l).items():
                for d in range(3):
                    if abs(f[d]) > 0:
                        L += ["*LOAD_NODE_POINT", f"{n:10d}{d + 1:10d}{1:10d}{f[d]:10.4g}"]
        elif l["type"] == "pressure" and shell:
            for e, f, k in select_faces(m, l["on"]):
                L += ["*LOAD_SHELL_ELEMENT", f"{e:10d}{1:10d}{float(l['value']):10.4g}"]
        elif l["type"] == "pressure":
            for e, f, k in select_faces(m, l["on"]):
                q = list(f) + [f[-1]] * (4 - len(f))
                L += ["*LOAD_SEGMENT", f"{1:10d}{float(l['value']):10.4g}{0.0:10.4g}" + "".join(f"{n:10d}" for n in q)]
        elif l["type"] == "gravity":
            g = l.get("value", [0, 0, -9810])
            for d, v in enumerate(g):
                if v:
                    L += ["*LOAD_BODY_" + "XYZ"[d], f"{1:10d}{v:10.4g}"]
    for k, (mf, sf, mu, name) in enumerate(contacts):
        L += ["*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE", f"{1:10d}{1:10d}{3:10d}{3:10d}", f"{mu:10.4g}{mu:10.4g}", ""]
    L.append("*END")
    path.write_text("\n".join(L) + "\n", encoding="utf-8")
    return {"path": str(path), "format": "LS-DYNA .k", "rigid": len(rigid), "beams": len(beams), "contacts": len(contacts),
            "note": "multiple load cases go to one implicit run; split the deck per case for separate results"}


# ------------------------------------------------------------------------------------------ morph

def morph(m: Mesh, handles: list[dict], fixed: list | None = None, radius: float | None = None) -> Mesh:
    """Move nodes smoothly: each handle {"on": selector, "move": [dx,dy,dz]} drags its nodes; nodes on `fixed`
    selectors stay; everything between follows a Wendland C2 radial-basis interpolation of support `radius`
    (default half the part's size)."""
    lo, hi = m.bbox()
    R = radius or math.dist(lo, hi) / 2
    ctrl: list[tuple[tuple, tuple]] = []
    for h in handles:
        ns = select_nodes(m, h["on"])
        step = max(1, len(ns) // 60)
        for n in ns[::step]:
            ctrl.append((m.nodes[n], tuple(h["move"])))
    for f in fixed or []:
        ns = select_nodes(m, f)
        step = max(1, len(ns) // 60)
        for n in ns[::step]:
            ctrl.append((m.nodes[n], (0.0, 0.0, 0.0)))
    if not ctrl:
        raise ValueError("no handle nodes found")

    def phi(r):
        q = r / R
        return (1 - q) ** 4 * (4 * q + 1) if q < 1 else 0.0
    n = len(ctrl)
    A = [[phi(math.dist(ctrl[i][0], ctrl[j][0])) + (1e-9 if i == j else 0) for j in range(n)] for i in range(n)]
    W = []
    for d in range(3):
        b = [c[1][d] for c in ctrl]
        W.append(_solve(A, b))
    out = {}
    for nid, p in m.nodes.items():
        ws = [phi(math.dist(p, c[0])) for c in ctrl]
        out[nid] = (p[0] + sum(w * x for w, x in zip(ws, W[0])), p[1] + sum(w * x for w, x in zip(ws, W[1])),
                    p[2] + sum(w * x for w, x in zip(ws, W[2])))
    return Mesh(out, dict(m.elements), m.kind, m.size, m.source)


def _solve(A, b):
    n = len(b)
    M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(M[r][c]))
        M[c], M[p] = M[p], M[c]
        if abs(M[c][c]) < 1e-14:
            continue
        for r in range(c + 1, n):
            f = M[r][c] / M[c][c]
            if f:
                for k in range(c, n + 1):
                    M[r][k] -= f * M[c][k]
    x = [0.0] * n
    for r in range(n - 1, -1, -1):
        s = M[r][n] - sum(M[r][k] * x[k] for k in range(r + 1, n))
        x[r] = s / M[r][r] if abs(M[r][r]) > 1e-14 else 0.0
    return x


# ------------------------------------------------------------------------------------------ view

def mesh_glb(m: Mesh, path: Path, colour_of=None, edges: bool = True) -> int:
    """The mesh surface as glTF (metres): triangles grouped by colour, plus element edges as lines."""
    groups: dict[tuple, list] = {}
    faces = _surface_faces(m)
    for e, f, _k in faces:
        col = colour_of(e) if colour_of else (0.55, 0.62, 0.70)
        tris = [(f[0], f[1], f[2])] + ([(f[0], f[2], f[3])] if len(f) == 4 else [])
        groups.setdefault(tuple(col), []).extend(tris)
    blob = bytearray()
    views, accessors, meshes, nodes_out, materials = [], [], [], [], []

    def add(data: bytes, target, comp, count, typ, mn=None, mx=None):
        while len(blob) % 4:
            blob.append(0)
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(data), "target": target})
        blob.extend(data)
        a = {"bufferView": len(views) - 1, "componentType": comp, "count": count, "type": typ}
        if mn is not None:
            a["min"], a["max"] = mn, mx
        accessors.append(a)
        return len(accessors) - 1
    for col, tris in groups.items():
        idx_of, pos = {}, []
        idx = []
        for t in tris:
            for n in t:
                if n not in idx_of:
                    idx_of[n] = len(pos)
                    x, y, z = m.nodes[n]
                    pos.append((x / 1000, y / 1000, z / 1000))
                idx.append(idx_of[n])
        pdata = b"".join(struct.pack("<3f", *p) for p in pos)
        mn = [min(p[k] for p in pos) for k in range(3)]
        mx = [max(p[k] for p in pos) for k in range(3)]
        pa = add(pdata, 34962, 5126, len(pos), "VEC3", mn, mx)
        ia = add(b"".join(struct.pack("<I", i) for i in idx), 34963, 5125, len(idx), "SCALAR")
        materials.append({"pbrMetallicRoughness": {"baseColorFactor": list(col) + [1.0], "metallicFactor": 0.0, "roughnessFactor": 0.7},
                          "doubleSided": True})
        meshes.append({"primitives": [{"attributes": {"POSITION": pa}, "indices": ia, "material": len(materials) - 1}]})
        nodes_out.append({"mesh": len(meshes) - 1, "name": "mesh"})
    if edges:
        seen, pos, idx, idx_of = set(), [], [], {}
        for _, f, _k in faces:
            for i in range(len(f)):
                a, b = f[i], f[(i + 1) % len(f)]
                k = (min(a, b), max(a, b))
                if k in seen:
                    continue
                seen.add(k)
                for n in k:
                    if n not in idx_of:
                        idx_of[n] = len(pos)
                        x, y, z = m.nodes[n]
                        pos.append((x / 1000, y / 1000, z / 1000))
                    idx.append(idx_of[n])
        if pos:
            mn = [min(p[k] for p in pos) for k in range(3)]
            mx = [max(p[k] for p in pos) for k in range(3)]
            pa = add(b"".join(struct.pack("<3f", *p) for p in pos), 34962, 5126, len(pos), "VEC3", mn, mx)
            ia = add(b"".join(struct.pack("<I", i) for i in idx), 34963, 5125, len(idx), "SCALAR")
            materials.append({"pbrMetallicRoughness": {"baseColorFactor": [0.08, 0.08, 0.09, 1.0], "metallicFactor": 0.0}})
            meshes.append({"primitives": [{"attributes": {"POSITION": pa}, "indices": ia, "material": len(materials) - 1, "mode": 1}]})
            nodes_out.append({"mesh": len(meshes) - 1, "name": "edges"})
    gltf = {"asset": {"version": "2.0", "generator": "Mechatronics Studio"}, "scene": 0, "scenes": [{"nodes": list(range(len(nodes_out)))}],
            "nodes": nodes_out, "meshes": meshes, "materials": materials, "accessors": accessors, "bufferViews": views,
            "buffers": [{"byteLength": len(blob)}]}
    js = json.dumps(gltf, separators=(",", ":")).encode()
    js += b" " * ((4 - len(js) % 4) % 4)
    while len(blob) % 4:
        blob.append(0)
    out = struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(blob)) + struct.pack("<II", len(js), 0x4E4F534A) + js + \
        struct.pack("<II", len(blob), 0x004E4942) + bytes(blob)
    path.write_bytes(out)
    return len(faces)


def quality_colour(q: dict):
    failed = set(q.get("failed_ids", []))

    def colour(e):
        return (0.86, 0.22, 0.18) if e in failed else (0.38, 0.72, 0.44)
    return colour


# ------------------------------------------------------------------------------------------ solve

def solve(m: Mesh, model: Model, work: Path, timeout: int = 1800) -> dict:
    """Write the CalculiX deck and run it (ccx, if installed). Per load case: max displacement, max von Mises,
    safety factor against the material's yield."""
    work.mkdir(parents=True, exist_ok=True)
    deck = work / "model.inp"
    info = write_inp(m, model, deck)
    exe = find_program("ccx", "ccx.exe", "ccx_static", env_var="CCX")
    if not exe:
        return {**info, "solved": False, "note": "Install CalculiX (ccx) to solve here, or take the deck to any Abaqus/CalculiX"}
    r = run([exe, "model"], cwd=work, timeout=timeout)
    dat = work / "model.dat"
    if not dat.exists():
        return {**info, "solved": False, "note": "ccx failed: " + (r.get("stdout", "") + r.get("stderr", ""))[-600:]}
    yld = MATERIALS.get(model.material, MATERIALS["steel"])[3]
    cases = []
    for block in dat.read_text().split(" displacements")[1:]:
        disp, vm = 0.0, 0.0
        part, _, rest = block.partition(" stresses")
        for l in part.splitlines()[2:]:
            p = l.split()
            if len(p) == 4:
                try:
                    disp = max(disp, math.sqrt(sum(float(x) ** 2 for x in p[1:4])))
                except ValueError:
                    break
        for l in rest.splitlines()[2:]:
            p = l.split()
            if len(p) == 8:
                try:
                    sx, sy, sz, txy, txz, tyz = map(float, p[2:8])
                except ValueError:
                    break
                vm = max(vm, math.sqrt(0.5 * ((sx - sy) ** 2 + (sy - sz) ** 2 + (sz - sx) ** 2) + 3 * (txy ** 2 + txz ** 2 + tyz ** 2)))
        cases.append({"max_displacement_mm": round(disp, 6), "max_von_mises_mpa": round(vm, 3),
                      "safety_factor": round(yld / vm, 2) if vm else None})
    names = _cases(model)
    for c, n in zip(cases, names):
        c["case"] = n
    return {**info, "solved": True, "results": cases, "frd": str(work / "model.frd")}
