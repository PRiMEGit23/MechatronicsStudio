"""Wiring harness design: wire list, connectors, electrical checks, 3D routing, and the documents
a harness is built from (cut list, BOM, connection diagram).

Data lives in the project as harness/harness.json:
    connectors: {"J1": {"series": "JST XH", "label": "Controller X motor", "pins": 4}}
    wires:      [{"id": "W1", "from": "J1:1", "to": "J2:1", "signal": "MOT_X_A+", "awg": 22, "color": "red",
                  "current_a": 1.5, "voltage_v": 24, "route": "Motor X", "length_mm": 412.3}]
    routes:     {"Motor X": {"points": [[x,y,z]…], "radius": 9.6, "od": 4.2, "wires": [...]}}
    settings:   {"slack_pct": 10, "end_allow_mm": 15, "insulation": "PVC", "clearance_mm": 4, "grid_mm": 5}

The 3D routes themselves are Mechatronics Studio routes (route.create): their anchors sit on the parts and
follow them when an assembly moves. This module plans the path (auto-routing around the parts'
bounding boxes) and turns routes into lengths, checks, wire meshes and documents.
"""
from __future__ import annotations

import csv
import heapq
import io
import json
import math
import struct
from pathlib import Path

# AWG: conductor Ø mm, typical PVC hook-up OD mm (UL1007/1015), Ω/km at 20 °C, single-wire rating A (105 °C PVC, in air)
AWG = {
    30: (0.255, 1.0, 338.6, 0.8), 28: (0.321, 1.1, 212.9, 1.4), 26: (0.405, 1.3, 133.9, 2.2), 24: (0.511, 1.4, 84.2, 3.5),
    22: (0.644, 1.6, 52.9, 5.0), 20: (0.812, 1.9, 33.3, 7.5), 18: (1.024, 2.3, 20.9, 10.0), 16: (1.291, 3.0, 13.2, 13.0),
    14: (1.628, 3.4, 8.28, 17.0), 12: (2.053, 4.0, 5.21, 23.0), 10: (2.588, 4.9, 3.28, 33.0), 8: (3.264, 6.6, 2.06, 46.0),
}
INSULATION = {"PVC": 1.0, "Silicone": 1.3, "PTFE": 0.8, "XLPE": 0.95}
MIN_BEND_X_OD = {"PVC": 6, "Silicone": 4, "PTFE": 8, "XLPE": 6}
COLORS = {"red": "#d62828", "black": "#1b1b1b", "white": "#efefef", "blue": "#2563eb", "green": "#1f9d4d", "yellow": "#f2c31a",
          "orange": "#f07c1c", "brown": "#7a4a22", "violet": "#7c3aed", "grey": "#8a8f98", "pink": "#ec6fa8", "green-yellow": "#9cc43b"}
# series: A per pin, AWG max (thickest), AWG min (thinnest), pitch mm, terminal, housing name for n positions
SERIES = {
    "JST XH": (3.0, 22, 28, 2.5, "SXH-001T-P0.6", "XHP-{n}"),
    "JST PH": (2.0, 24, 32, 2.0, "SPH-002T-P0.5S", "PHR-{n}"),
    "JST SH": (1.0, 28, 32, 1.0, "SSH-003T-P0.2", "SHR-{n:02d}V-S"),
    "JST ZH": (1.0, 26, 32, 1.5, "SZH-002T-P0.5", "ZHR-{n}"),
    "JST GH": (1.0, 26, 30, 1.25, "SSHL-002T-P0.2", "GHR-{n:02d}V-S"),
    "JST VH": (10.0, 16, 22, 3.96, "SVH-21T-P1.1", "VHR-{n}N"),
    "Molex KK 254": (2.5, 22, 30, 2.54, "08-50-0114", "KK 254 housing {n}-pos"),
    "Molex Micro-Fit 3.0": (5.0, 18, 30, 3.0, "43030-0001", "43645-{n:02d}00"),
    "Molex Mini-Fit Jr": (9.0, 16, 24, 4.2, "39-00-0039", "Mini-Fit Jr {n}-pos receptacle"),
    "Molex Pico-Blade": (1.0, 26, 32, 1.25, "50079-8000", "51021-{n:02d}00"),
    "Dupont 2.54": (3.0, 22, 28, 2.54, "Dupont female crimp 2.54", "Dupont 1x{n} housing"),
    "XT30": (15.0, 14, 18, 0, "solder cup", "XT30 plug"),
    "XT60": (30.0, 12, 14, 0, "solder cup", "XT60 plug"),
    "XT90": (45.0, 8, 10, 0, "solder cup", "XT90 plug"),
    "Screw terminal 5.08": (15.0, 12, 26, 5.08, "ferrule", "(PCB terminal)"),
    "Screw terminal 3.5": (8.0, 16, 26, 3.5, "ferrule", "(PCB terminal)"),
    "Wago 221": (20.0, 12, 24, 0, "none (lever)", "Wago 221-41{n}"),
    "Solder": (99.0, 8, 32, 0, "solder", "(soldered)"),
}
STRIP_MM = {"ferrule": 8.0, "solder": 3.0, "solder cup": 4.0, "none (lever)": 11.0}


def _blank():
    return {"connectors": {}, "wires": [], "routes": {},
            "settings": {"slack_pct": 10, "end_allow_mm": 15, "insulation": "PVC", "clearance_mm": 4, "grid_mm": 5}}


def path_of(root: Path) -> Path:
    return Path(root) / "harness" / "harness.json"


def load(root) -> dict:
    f = path_of(root)
    h = json.loads(f.read_text()) if f.exists() else _blank()
    for k, v in _blank().items():
        h.setdefault(k, v)
    for k, v in _blank()["settings"].items():
        h["settings"].setdefault(k, v)
    return h


def save(root, h: dict):
    f = path_of(root)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(h, indent=1), encoding="utf-8")


def wire_od(awg: int, insulation: str = "PVC") -> float:
    return AWG.get(int(awg), AWG[22])[1] * INSULATION.get(insulation, 1.0)


def bundle_od(ods: list[float]) -> float:
    """Outside diameter of a round bundle of wires (packing factor about 0.75)."""
    if not ods:
        return 0.0
    if len(ods) == 1:
        return ods[0]
    return math.sqrt(sum(d * d for d in ods) / 0.75)


def _conn_pin(end: str) -> tuple[str, str]:
    c, _, p = (end or "").partition(":")
    return c.strip(), p.strip()


# ------------------------------------------------------------------------------------- editing
def add_wire(root, frm: str, to: str, signal: str = "", awg: int = 22, color: str = "red", current_a: float = 0.5,
             voltage_v: float = 5.0, notes: str = "") -> dict:
    h = load(root)
    if not frm or not to or ":" not in frm or ":" not in to:
        return {"ok": False, "error": "write the ends as connector:pin, for example J1:1 and J4:2"}
    n = 1 + max([int(w["id"][1:]) for w in h["wires"] if w["id"][1:].isdigit()] or [0])
    w = {"id": f"W{n}", "from": frm.strip(), "to": to.strip(), "signal": signal, "awg": int(awg), "color": color,
         "current_a": float(current_a or 0), "voltage_v": float(voltage_v or 0), "route": "", "length_mm": None, "notes": notes}
    h["wires"].append(w)
    for end in (w["from"], w["to"]):
        c, p = _conn_pin(end)
        h["connectors"].setdefault(c, {"series": "JST XH", "label": "", "pins": 0})
        if p.isdigit():
            h["connectors"][c]["pins"] = max(h["connectors"][c]["pins"], int(p))
    save(root, h)
    return {"ok": True, "wire": w}


def delete_wire(root, wid: str) -> dict:
    h = load(root)
    before = len(h["wires"])
    h["wires"] = [w for w in h["wires"] if w["id"] != wid]
    for r in h["routes"].values():
        r["wires"] = [x for x in r.get("wires", []) if x != wid]
    save(root, h)
    return {"ok": len(h["wires"]) < before}


def set_connector(root, cid: str, series: str | None = None, label: str | None = None) -> dict:
    h = load(root)
    c = h["connectors"].setdefault(cid, {"series": "JST XH", "label": "", "pins": 0})
    if series:
        if series not in SERIES:
            return {"ok": False, "error": f"unknown series; one of {', '.join(SERIES)}"}
        c["series"] = series
    if label is not None:
        c["label"] = label
    save(root, h)
    return {"ok": True, "connector": {cid: c}}


# ------------------------------------------------------------------------------------- routes
def corner_radii(points, want: float) -> list[float]:
    """The bend radius each inner corner can have, up to `want`: a corner's arc may use all of a run
    that ends at an end of the route, and half of a run shared with another corner."""
    pts = [list(map(float, p)) for p in points]
    out = []
    n = len(pts)
    for i in range(1, n - 1):
        a, b, c = pts[i - 1], pts[i], pts[i + 1]
        u = [b[k] - a[k] for k in range(3)]
        v = [c[k] - b[k] for k in range(3)]
        nu, nv = math.hypot(*u), math.hypot(*v)
        if nu < 1e-9 or nv < 1e-9:
            out.append(0.0)
            continue
        th = math.acos(max(-1.0, min(1.0, sum(u[k] * v[k] for k in range(3)) / (nu * nv))))
        if th < 1e-6:
            out.append(want)
            continue
        avail = min(nu if i - 1 == 0 else nu / 2, nv if i + 1 == n - 1 else nv / 2)
        out.append(max(0.5, min(want, avail / math.tan(th / 2))))
    return out


def polyline_length(points, radius: float = 0.0) -> float:
    """Length of a route through `points`, with every inner corner rounded at `radius`."""
    pts = [tuple(map(float, p)) for p in points]
    L = sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))
    if radius > 0:
        for a, b, c in zip(pts, pts[1:], pts[2:]):
            u = [b[i] - a[i] for i in range(3)]
            v = [c[i] - b[i] for i in range(3)]
            nu, nv = math.hypot(*u), math.hypot(*v)
            if nu < 1e-9 or nv < 1e-9:
                continue
            cos = max(-1.0, min(1.0, sum(u[i] * v[i] for i in range(3)) / (nu * nv)))
            th = math.acos(cos)
            if th > 1e-6:
                t = radius * math.tan(th / 2)
                if t < min(nu, nv) / 2 + 1e-9:
                    L -= 2 * t - radius * th
    return L


def record_route(root, name: str, points, radius: float, wires: list[str]) -> dict:
    h = load(root)
    ins = h["settings"]["insulation"]
    ods = [wire_od(w["awg"], ins) for w in h["wires"] if w["id"] in wires]
    h["routes"][name] = {"points": [list(map(float, p)) for p in points], "radius": radius, "od": round(bundle_od(ods), 2), "wires": wires}
    L = polyline_length(points, radius)
    for w in h["wires"]:
        if w["id"] in wires:
            w["route"], w["length_mm"] = name, round(L, 1)
    save(root, h)
    return {"ok": True, "length_mm": round(L, 1), "od": round(bundle_od(ods), 2)}


def update_from_route_list(root, route_list: dict) -> int:
    """Take the anchors' current world positions from Mechatronics Studio's route.list; lengths follow the parts."""
    h = load(root)
    n = 0
    for r in route_list.get("routes", []):
        name = r.get("name")
        if name not in h["routes"]:
            continue
        pts = [a["at"] for a in r.get("anchors", []) if a.get("state") == "at"]
        if len(pts) >= 2:
            h["routes"][name]["points"] = pts
            L = polyline_length(pts, h["routes"][name].get("radius", 0))
            for w in h["wires"]:
                if w["id"] in h["routes"][name]["wires"]:
                    w["length_mm"] = round(L, 1)
            n += 1
    save(root, h)
    return n


def plan_route(start, end, obstacles, start_normal=None, end_normal=None, clearance=4.0, grid=5.0, wire_od_mm=2.0,
               existing=(), ignore=(), min_radius=0.0):
    """A path from start to end around the bodies' bounding boxes, along the axes (as harnesses run),
    keeping to surfaces and to routes already laid (so wires bundle). Returns corner points.

    obstacles: [{"name", "bbox": {"min": [..], "max": [..]}}]; ignore: body names the ends sit on.
    """
    start, end = [float(v) for v in start], [float(v) for v in end]
    lead = max(2 * grid, 8.0, 1.1 * min_radius)

    def out(p, n):
        if not n:
            return list(p)
        k = math.hypot(*n) or 1.0
        return [p[i] + n[i] / k * lead for i in range(3)]
    s2, e2 = out(start, start_normal), out(end, end_normal)
    boxes = []
    for o in obstacles:
        if o.get("name") in ignore:
            continue
        b = o.get("bbox") or {}
        lo, hi = b.get("min"), b.get("max")
        if not lo or not hi:
            continue
        pad = clearance + wire_od_mm / 2
        boxes.append(([lo[i] - pad for i in range(3)], [hi[i] + pad for i in range(3)]))
    pts = [s2, e2] + [c for bx in boxes for c in bx]
    lo = [min(p[i] for p in pts) - 4 * grid for i in range(3)]
    hi = [max(p[i] for p in pts) + 4 * grid for i in range(3)]
    vol = max(1.0, (hi[0] - lo[0]) * (hi[1] - lo[1]) * (hi[2] - lo[2]))
    g = max(grid, (vol / 250000.0) ** (1 / 3))
    lo = [s2[i] - math.ceil((s2[i] - lo[i]) / g) * g for i in range(3)]      # the start's lead-out point is a grid node
    nx, ny, nz = (max(2, int(math.ceil((hi[i] - lo[i]) / g)) + 1) for i in range(3))

    def cell(p):
        return tuple(min(n - 1, max(0, int(round((p[i] - lo[i]) / g)))) for i, n in enumerate((nx, ny, nz)))

    def center(c):
        return [lo[i] + c[i] * g for i in range(3)]
    blocked = bytearray(nx * ny * nz)
    idx = lambda c: (c[2] * ny + c[1]) * nx + c[0]
    for blo, bhi in boxes:
        a, b = cell(blo), cell(bhi)
        for z in range(a[2], b[2] + 1):
            for y in range(a[1], b[1] + 1):
                for x in range(a[0], b[0] + 1):
                    p = center((x, y, z))
                    if all(blo[i] <= p[i] <= bhi[i] for i in range(3)):
                        blocked[idx((x, y, z))] = 1
    S, E = cell(s2), cell(e2)
    for c in (S, E):        # the ends may sit inside their own part's clearance
        blocked[idx(c)] = 0
    near_route = set()
    for r in existing:
        for a, b in zip(r, r[1:]):
            n = max(1, int(math.dist(a, b) / g))
            for k in range(n + 1):
                t = k / n
                near_route.add(cell([a[i] + (b[i] - a[i]) * t for i in range(3)]))
    dirs = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)]

    def hugging(c):
        for d in dirs:
            q = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
            if 0 <= q[0] < nx and 0 <= q[1] < ny and 0 <= q[2] < nz and blocked[idx(q)]:
                return True
        return False
    h = lambda c: (abs(c[0] - E[0]) + abs(c[1] - E[1]) + abs(c[2] - E[2])) * 0.5
    openq = [(h(S), 0.0, S, -1)]
    best = {(S, -1): 0.0}
    came = {}
    found = None
    steps = 0
    while openq and steps < 600000:
        steps += 1
        f, gc, c, di = heapq.heappop(openq)
        if c == E:
            found = (c, di)
            break
        if gc > best.get((c, di), 1e18):
            continue
        for k, d in enumerate(dirs):
            q = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
            if not (0 <= q[0] < nx and 0 <= q[1] < ny and 0 <= q[2] < nz) or blocked[idx(q)]:
                continue
            cost = 1.0
            if q in near_route:
                cost = 0.5
            elif hugging(q):
                cost = 0.75
            if di != -1 and k != di:
                cost += 3.0
            ng = gc + cost
            if ng < best.get((q, k), 1e18):
                best[(q, k)] = ng
                came[(q, k)] = (c, di)
                heapq.heappush(openq, (ng + h(q), ng, q, k))
    if not found:
        return {"ok": False, "points": [start, s2, e2, end], "note": "no clear path found; straight route drawn — move parts or route by points"}
    path = []
    node = found
    while node in came:
        path.append(node[0])
        node = came[node]
    path.append(S)
    path.reverse()
    corners = [path[0]]
    for a, b, c in zip(path, path[1:], path[2:]):
        if (b[0] - a[0], b[1] - a[1], b[2] - a[2]) != (c[0] - b[0], c[1] - b[1], c[2] - b[2]):
            corners.append(b)
    corners.append(path[-1])
    mid = [center(c) for c in corners]
    mid[0] = s2                                       # exact (it is a node)
    last = mid[-1]
    if len(mid) >= 2:                                 # reach the end's lead-out point square to the last run
        prev = mid[-2]
        axis = max(range(3), key=lambda i: abs(last[i] - prev[i]))
        jog = list(last)
        jog[axis] = e2[axis]
        mid[-1] = jog
    pts = [start] + mid + [e2, end]
    clean = [pts[0]]
    for p in pts[1:]:
        if math.dist(p, clean[-1]) > 0.5:
            clean.append(p)
    clean = _relax(clean, boxes, 2.2 * min_radius, (start, end)) if min_radius > 0 else clean
    return {"ok": True, "points": clean, "cell_mm": round(g, 2), "searched": steps}


def _seg_hits_box(a, b, lo, hi) -> bool:
    """Does the segment a→b pass through the box (slab test)?"""
    t0, t1 = 0.0, 1.0
    for i in range(3):
        d = b[i] - a[i]
        if abs(d) < 1e-12:
            if a[i] < lo[i] or a[i] > hi[i]:
                return False
            continue
        u, v = (lo[i] - a[i]) / d, (hi[i] - a[i]) / d
        if u > v:
            u, v = v, u
        t0, t1 = max(t0, u), min(t1, v)
        if t0 > t1:
            return False
    return True


def _relax(points, boxes, min_seg, ends=()):
    """Drop inner corners whose runs are too short for the bend radius, where the straight
    shortcut stays clear of every part; the ends and their lead-out points stay."""
    pts = [list(p) for p in points]
    changed = True
    while changed and len(pts) > 4:
        changed = False
        order = sorted(range(2, len(pts) - 2), key=lambda i: min(math.dist(pts[i - 1], pts[i]), math.dist(pts[i], pts[i + 1])))
        for i in order:
            if min(math.dist(pts[i - 1], pts[i]), math.dist(pts[i], pts[i + 1])) >= min_seg:
                break
            a, b = pts[i - 1], pts[i + 1]
            # the zones around the wire's own ends (the parts they sit on) may be crossed
            near_end = lambda lo, hi: any(all(lo[k] <= e[k] <= hi[k] for k in range(3)) for e in ends)
            if not any(_seg_hits_box(a, b, lo, hi) for lo, hi in boxes if not near_end(lo, hi)):
                del pts[i]
                changed = True
                break
    return pts


# ------------------------------------------------------------------------------------- checks
def check(root) -> list[dict]:
    h = load(root)
    s = h["settings"]
    ins = s["insulation"]
    out = []
    per_route = {}
    for w in h["wires"]:
        if w.get("route"):
            per_route.setdefault(w["route"], []).append(w)
    for w in h["wires"]:
        awg = int(w["awg"])
        _, od, ohm_km, amp = AWG.get(awg, AWG[22])
        n = len(per_route.get(w.get("route"), [w]))
        derate = 1.0 if n == 1 else 0.8 if n <= 3 else 0.7 if n <= 6 else 0.6 if n <= 24 else 0.5
        rating = amp * derate
        I = float(w.get("current_a") or 0)
        if I > rating:
            better = next((a for a in sorted(AWG, reverse=True) if AWG[a][3] * derate >= I), 8)
            out.append({"severity": "critical", "wire": w["id"], "message": f"{I:g} A exceeds {rating:.1f} A for {awg} AWG in a bundle of {n}; use {better} AWG or thicker"})
        elif I > 0.8 * rating:
            out.append({"severity": "major", "wire": w["id"], "message": f"{I:g} A is over 80 % of the {rating:.1f} A rating ({awg} AWG, bundle of {n})"})
        L = w.get("length_mm")
        if L is None:
            out.append({"severity": "minor", "wire": w["id"], "message": "not routed yet: length unknown"})
        elif I > 0 and float(w.get("voltage_v") or 0) > 0:
            cut = L * (1 + s["slack_pct"] / 100) + 2 * s["end_allow_mm"]
            drop = I * ohm_km * cut / 1e6 * 2          # out and back on its pair
            pct = drop / float(w["voltage_v"]) * 100
            if pct > 5:
                out.append({"severity": "major", "wire": w["id"], "message": f"voltage drop {drop:.2f} V ({pct:.1f} %) over the loop; thicker wire or shorter run"})
            elif pct > 3 and I >= 1:
                out.append({"severity": "minor", "wire": w["id"], "message": f"voltage drop {drop:.2f} V ({pct:.1f} %)"})
        for end in (w["from"], w["to"]):
            c, _ = _conn_pin(end)
            ser = h["connectors"].get(c, {}).get("series", "Solder")
            amps, thick, thin, *_ = SERIES.get(ser, SERIES["Solder"])
            if I > amps:
                out.append({"severity": "critical", "wire": w["id"], "message": f"{I:g} A is over {ser}'s {amps:g} A per contact at {end}"})
            if awg < thick or awg > thin:
                out.append({"severity": "major", "wire": w["id"], "message": f"{awg} AWG does not fit {ser} contacts ({thick}–{thin} AWG) at {end}"})
    pins = {}
    for w in h["wires"]:
        for end in (w["from"], w["to"]):
            pins.setdefault(end, []).append(w["id"])
    for end, ws in pins.items():
        if len(ws) > 1:
            out.append({"severity": "major", "wire": ", ".join(ws), "message": f"{len(ws)} wires on one contact {end}: splice them before the connector"})
    for name, r in h["routes"].items():
        rad = r.get("radius", 0)
        need = MIN_BEND_X_OD.get(ins, 6) * r.get("od", 0)
        if len(r.get("points", [])) > 2 and rad + 1e-6 < need:
            out.append({"severity": "minor", "wire": name, "message": f"bend radius {rad:g} mm is under {need:.1f} mm ({MIN_BEND_X_OD.get(ins, 6)}× OD)"})
    order = {"critical": 0, "major": 1, "minor": 2}
    return sorted(out, key=lambda x: order[x["severity"]])


# ------------------------------------------------------------------------------------- 3D wires
def tube_glb(routes: dict, wires: list[dict], path: Path, insulation="PVC", seg=12) -> int:
    """Wires as tubes along their routes (each route a bundle: one tube per wire, side by side for
    small bundles, a sleeved bundle for larger ones), written as glTF with metres."""
    meshes, accessors, views, materials, nodes = [], [], [], [], []
    blob = bytearray()
    mat_index = {}

    def material(color):
        if color not in mat_index:
            hx = COLORS.get(color, color if str(color).startswith("#") else "#888888").lstrip("#")
            rgb = [int(hx[i:i + 2], 16) / 255 for i in (0, 2, 4)]
            materials.append({"name": color, "pbrMetallicRoughness": {"baseColorFactor": rgb + [1.0], "metallicFactor": 0.0, "roughnessFactor": 0.6}})
            mat_index[color] = len(materials) - 1
        return mat_index[color]

    def frame(t):
        a = (0.0, 0.0, 1.0) if abs(t[2]) < 0.9 else (1.0, 0.0, 0.0)
        u = (t[1] * a[2] - t[2] * a[1], t[2] * a[0] - t[0] * a[2], t[0] * a[1] - t[1] * a[0])
        k = math.hypot(*u) or 1.0
        u = tuple(x / k for x in u)
        v = (t[1] * u[2] - t[2] * u[1], t[2] * u[0] - t[0] * u[2], t[0] * u[1] - t[1] * u[0])
        return u, v

    def rounded(points, radius):
        pts = [list(map(float, p)) for p in points]
        if radius <= 0 or len(pts) < 3:
            return pts
        out = [pts[0]]
        for a, b, c in zip(pts, pts[1:], pts[2:]):
            u = [b[i] - a[i] for i in range(3)]
            v = [c[i] - b[i] for i in range(3)]
            nu, nv = math.hypot(*u), math.hypot(*v)
            if nu < 1e-9 or nv < 1e-9:
                continue
            u = [x / nu for x in u]
            v = [x / nv for x in v]
            th = math.acos(max(-1, min(1, sum(u[i] * v[i] for i in range(3)))))
            t = min(radius * math.tan(th / 2), nu / 2, nv / 2)
            p0 = [b[i] - u[i] * t for i in range(3)]
            p1 = [b[i] + v[i] * t for i in range(3)]
            for k in range(7):                      # quadratic Bézier through the corner
                s = k / 6
                out.append([(1 - s) ** 2 * p0[i] + 2 * (1 - s) * s * b[i] + s * s * p1[i] for i in range(3)])
        out.append(pts[-1])
        return out

    def tube(points, r, color, name, offset=(0.0, 0.0)):
        nonlocal blob
        pts = points
        verts = []
        tris = []
        for k, p in enumerate(pts):
            q = pts[min(k + 1, len(pts) - 1)]
            o = pts[max(k - 1, 0)]
            t = [q[i] - o[i] for i in range(3)]
            n = math.hypot(*t) or 1.0
            t = [x / n for x in t]
            u, v = frame(t)
            c = [p[i] + offset[0] * u[i] + offset[1] * v[i] for i in range(3)]
            for j in range(seg):
                a = 2 * math.pi * j / seg
                verts.append([(c[i] + r * (math.cos(a) * u[i] + math.sin(a) * v[i])) / 1000 for i in range(3)])
        for k in range(len(pts) - 1):
            for j in range(seg):
                a, b = k * seg + j, k * seg + (j + 1) % seg
                c, d = a + seg, b + seg
                tris += [a, c, b, b, c, d]
        off = len(blob)
        for vtx in verts:
            blob += struct.pack("<3f", *vtx)
        views.append({"buffer": 0, "byteOffset": off, "byteLength": 12 * len(verts), "target": 34962})
        accessors.append({"bufferView": len(views) - 1, "componentType": 5126, "count": len(verts), "type": "VEC3",
                          "min": [min(v[i] for v in verts) for i in range(3)], "max": [max(v[i] for v in verts) for i in range(3)]})
        pos = len(accessors) - 1
        off = len(blob)
        for i in tris:
            blob += struct.pack("<I", i)
        views.append({"buffer": 0, "byteOffset": off, "byteLength": 4 * len(tris), "target": 34963})
        accessors.append({"bufferView": len(views) - 1, "componentType": 5125, "count": len(tris), "type": "SCALAR"})
        meshes.append({"name": name, "primitives": [{"attributes": {"POSITION": pos}, "indices": len(accessors) - 1, "material": material(color)}]})
        nodes.append({"name": name, "mesh": len(meshes) - 1})

    byid = {w["id"]: w for w in wires}
    for rname, r in routes.items():
        ws = [byid[x] for x in r.get("wires", []) if x in byid]
        if not ws or len(r.get("points", [])) < 2:
            continue
        pts = rounded(r["points"], r.get("radius", 0))
        if len(ws) <= 4:
            ods = [wire_od(w["awg"], insulation) for w in ws]
            span = sum(ods)
            x = -span / 2
            for w, od in zip(ws, ods):
                tube(pts, od / 2, w["color"], f"{w['id']} {w.get('signal', '')}".strip(), (x + od / 2, 0.0))
                x += od
        else:
            tube(pts, bundle_od([wire_od(w["awg"], insulation) for w in ws]) / 2 + 0.3, "black", f"{rname} ({len(ws)} wires, sleeved)")
    if not nodes:
        return 0
    while len(blob) % 4:
        blob += b"\0"
    gltf = {"asset": {"version": "2.0", "generator": "mstudio-agent harness"}, "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}],
            "nodes": nodes, "meshes": meshes, "materials": materials, "accessors": accessors, "bufferViews": views,
            "buffers": [{"byteLength": len(blob)}]}
    js = json.dumps(gltf, separators=(",", ":")).encode()
    js += b" " * ((4 - len(js) % 4) % 4)
    data = struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(blob)) + struct.pack("<II", len(js), 0x4E4F534A) + js \
        + struct.pack("<II", len(blob), 0x004E4942) + bytes(blob)
    Path(path).write_bytes(data)
    return len(nodes)


# ------------------------------------------------------------------------------------- documents
def documents(root) -> dict:
    """Cut list, BOM and connection diagram in harness/, plus one HTML page with all of it and the checks."""
    root = Path(root)
    h = load(root)
    s = h["settings"]
    d = root / "harness"
    d.mkdir(parents=True, exist_ok=True)
    rows = []
    for w in h["wires"]:
        L = w.get("length_mm")
        cut = None if L is None else round(L * (1 + s["slack_pct"] / 100) + 2 * s["end_allow_mm"])
        ends = []
        for end in (w["from"], w["to"]):
            c, _ = _conn_pin(end)
            ser = h["connectors"].get(c, {}).get("series", "Solder")
            term = SERIES.get(ser, SERIES["Solder"])[4]
            ends.append((ser, term, STRIP_MM.get(term, 2.5)))
        rows.append({"wire": w["id"], "from": w["from"], "to": w["to"], "signal": w.get("signal", ""), "awg": w["awg"], "color": w["color"],
                     "routed_mm": "" if L is None else round(L), "cut_mm": "" if cut is None else cut,
                     "end_a": f"{ends[0][1]} (strip {ends[0][2]:g} mm)", "end_b": f"{ends[1][1]} (strip {ends[1][2]:g} mm)", "route": w.get("route", "")})
    with (d / "cut_list.csv").open("w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["wire"])
        wr.writeheader()
        wr.writerows(rows)
    bom = {}

    def add(item, qty, unit):
        k = (item, unit)
        bom[k] = bom.get(k, 0) + qty
    for r in rows:
        if r["cut_mm"] != "":
            add(f"Wire {r['awg']} AWG {s['insulation']} {r['color']}", r["cut_mm"] / 1000, "m")
    for cid, c in h["connectors"].items():
        ser = c.get("series", "Solder")
        _, _, _, _, term, housing = SERIES.get(ser, SERIES["Solder"])
        used = sum(1 for w in h["wires"] for end in (w["from"], w["to"]) if _conn_pin(end)[0] == cid)
        npos = max(c.get("pins", 0), used)
        if housing and not housing.startswith("("):
            add(f"{ser} housing {housing.format(n=npos)}", 1, "pcs")
        if term not in ("solder", "none (lever)", "solder cup"):
            add(f"{ser} contact {term}", used, "pcs")
    for name, r in h["routes"].items():
        L = polyline_length(r.get("points", []), r.get("radius", 0))
        if len(r.get("wires", [])) > 1:
            add(f"Braided sleeve for Ø{max(3, math.ceil(r.get('od', 0) * 1.3))} mm bundle", round(L / 1000 * 1.05, 2), "m")
            add("Cable tie 100 mm", max(2, math.ceil(L / 100)), "pcs")
        add("Heat shrink 2:1 (ends)", 2 * len(r.get("wires", [])), "pcs")
    bom_rows = [{"item": k[0], "qty": round(v, 3) if k[1] == "m" else int(math.ceil(v)), "unit": k[1]} for k, v in sorted(bom.items())]
    with (d / "bom.csv").open("w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=["item", "qty", "unit"])
        wr.writeheader()
        wr.writerows(bom_rows)
    (d / "diagram.svg").write_text(diagram_svg(h), encoding="utf-8")
    issues = check(root)
    esc = lambda x: str(x).replace("&", "&amp;").replace("<", "&lt;")
    table = lambda rs, cols: "<table><tr>" + "".join(f"<th>{esc(c)}</th>" for c in cols) + "</tr>" + "".join(
        "<tr>" + "".join(f"<td>{esc(r.get(c, ''))}</td>" for c in cols) + "</tr>" for r in rs) + "</table>"
    html = f"""<!doctype html><meta charset="utf-8"><title>Harness — {esc(root.name)}</title>
<style>body{{font:14px/1.45 system-ui,sans-serif;margin:32px;color:#1d2430}}h1{{font-size:22px}}h2{{font-size:16px;margin-top:28px}}
table{{border-collapse:collapse;margin:8px 0}}td,th{{border:1px solid #d5d9e0;padding:4px 8px;text-align:left}}th{{background:#f1f3f6}}
.critical{{color:#b00020}}.major{{color:#a15c00}}</style>
<h1>Wiring harness — {esc(root.name)}</h1>
<p>{len(h['wires'])} wires, {len(h['connectors'])} connectors, {len(h['routes'])} routes. Cut lengths include {s['slack_pct']} % slack and {s['end_allow_mm']} mm at each end.</p>
<h2>Checks</h2>{''.join(f"<p class='{i['severity']}'>{esc(i['severity'])}: {esc(i['wire'])} — {esc(i['message'])}</p>" for i in issues) or '<p>No problems found.</p>'}
<h2>Connection diagram</h2>{diagram_svg(h)}
<h2>Cut list</h2>{table(rows, ['wire', 'from', 'to', 'signal', 'awg', 'color', 'routed_mm', 'cut_mm', 'end_a', 'end_b', 'route'])}
<h2>Bill of materials</h2>{table(bom_rows, ['item', 'qty', 'unit'])}
<h2>Connectors</h2>{table([{'id': k, **v} for k, v in h['connectors'].items()], ['id', 'series', 'label', 'pins'])}"""
    (d / "harness.html").write_text(html, encoding="utf-8")
    return {"ok": True, "folder": str(d), "files": ["harness.html", "cut_list.csv", "bom.csv", "diagram.svg"], "issues": len(issues)}


def diagram_svg(h: dict) -> str:
    conns = sorted(h["connectors"])
    used = {c: sorted({_conn_pin(e)[1] for w in h["wires"] for e in (w["from"], w["to"]) if _conn_pin(e)[0] == c},
                      key=lambda p: (len(p), p)) for c in conns}
    cols = 2 if len(conns) > 1 else 1
    left = conns[0::2]
    right = conns[1::2]
    pin_h, box_w, gap = 22, 170, 360
    pos = {}
    y_l = y_r = 40
    parts = []

    def box(c, x, y, side):
        pins = used[c] or ["1"]
        hgt = 34 + pin_h * len(pins)
        ser = h["connectors"][c].get("series", "")
        lab = h["connectors"][c].get("label", "")
        parts.append(f'<rect x="{x}" y="{y}" width="{box_w}" height="{hgt}" rx="6" fill="#f6f7f9" stroke="#3b4350"/>')
        parts.append(f'<text x="{x + 10}" y="{y + 18}" font-weight="600">{c}</text><text x="{x + 40}" y="{y + 18}" fill="#5a6270" font-size="11">{ser} {lab}</text>')
        for k, p in enumerate(pins):
            py = y + 34 + k * pin_h + pin_h / 2
            px = x + box_w if side == "L" else x
            parts.append(f'<text x="{x + (box_w - 22 if side == "L" else 10)}" y="{py + 4}" font-size="12">{p}</text>')
            parts.append(f'<circle cx="{px}" cy="{py}" r="3" fill="#3b4350"/>')
            pos[f"{c}:{p}"] = (px, py)
        return hgt
    for c in left:
        y_l += box(c, 40, y_l, "L") + 24
    for c in right:
        y_r += box(c, 40 + box_w + gap, y_r, "R") + 24
    for w in h["wires"]:
        a, b = pos.get(w["from"]), pos.get(w["to"])
        if not a or not b:
            continue
        col = COLORS.get(w["color"], "#888")
        mx = (a[0] + b[0]) / 2
        parts.append(f'<path d="M{a[0]},{a[1]} C{mx},{a[1]} {mx},{b[1]} {b[0]},{b[1]}" fill="none" stroke="{col}" stroke-width="2.4"/>')
        parts.append(f'<text x="{mx}" y="{(a[1] + b[1]) / 2 - 4}" font-size="10" text-anchor="middle" fill="#3b4350">{w["id"]} {w.get("signal", "")} {w["awg"]}AWG</text>')
    W = 40 + box_w * cols + (gap if cols > 1 else 0) + 40
    H = max(y_l, y_r) + 20
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="system-ui,sans-serif">' + "".join(parts) + "</svg>"
