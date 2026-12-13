"""Mechanism generators: parametric gear pairs, belt drives, springs, cams, four-bar linkages and
rack-and-pinion sets, each as a library Part (built to STEP by solidcraft-cli) plus the numbers
that size it.

Every generator returns {"part": Part, "summary": [(name, value), ...], "warnings": [...]}.
Millimetres; parts lie on the XY plane, shafts along Z.
"""
from __future__ import annotations

import math

from .parts.build import Part
from .parts.families_transmission import _stadium, gear_outline, toothed_outline

GT2_LOOPS = [110, 122, 140, 158, 160, 188, 200, 202, 210, 232, 252, 280, 300, 320, 350, 400, 456, 500, 556, 610, 752, 852, 1000, 1220]

GENERATORS = {
    "gear_pair": {"label": "Spur gear pair", "inputs": {"module": 1.0, "z1": 20, "z2": 40, "width": 8, "bore1": 5, "bore2": 8}},
    "belt_drive": {"label": "GT2 belt drive", "inputs": {"z1": 20, "z2": 60, "centre": 80, "width": 6, "bore1": 5, "bore2": 8}},
    "spring": {"label": "Compression spring", "inputs": {"wire": 1.0, "od": 10, "free_length": 30, "active_coils": 8, "load": 20}},
    "cam": {"label": "Disc cam (cycloidal)", "inputs": {"base_radius": 20, "lift": 10, "rise_deg": 120, "dwell_deg": 60, "return_deg": 120,
                                                       "thickness": 8, "bore": 8}},
    "four_bar": {"label": "Four-bar linkage", "inputs": {"ground": 80, "crank": 25, "coupler": 70, "rocker": 60, "crank_deg": 60,
                                                        "width": 10, "thickness": 4, "hole": 4}},
    "rack_pinion": {"label": "Rack and pinion", "inputs": {"module": 1.5, "pinion_teeth": 20, "rack_length": 200, "width": 12, "bore": 8}},
}


def _f(p: dict, k: str) -> float:
    return float(p.get(k, GENERATORS_DEFAULTS.get(k, 0)) or 0)


GENERATORS_DEFAULTS = {k: v for g in GENERATORS.values() for k, v in g["inputs"].items()}


def _rot(pts, a, dx=0.0, dy=0.0):
    c, s = math.cos(a), math.sin(a)
    return [(x * c - y * s + dx, x * s + y * c + dy) for x, y in pts]


def gear_pair(p):
    m, z1, z2, w = _f(p, "module"), int(_f(p, "z1")), int(_f(p, "z2")), _f(p, "width")
    if m <= 0 or z1 < 8 or z2 < 8:
        raise ValueError("module above 0 and at least 8 teeth on each gear")
    a = m * (z1 + z2) / 2
    part = Part(f"Gear pair m{m:g} {z1}:{z2}", "Generated", "gear pair", "Generated spur gear pair.", "generated", pid="gen-gear-pair")
    part.prism(gear_outline(m, z1), w, 0, "steel", "Gear 1", holes=[(0, 0, min(_f(p, "bore1"), m * z1 * 0.45))])
    # Gear 1 has a tooth pointing at gear 2 (+X); gear 2 is turned to face it with a gap.
    g2 = _rot(gear_outline(m, z2), math.pi / z2 if z2 % 2 == 0 else 0.0, a, 0)
    part.prism(g2, w, 0, "brass", "Gear 2", holes=[(a, 0, min(_f(p, "bore2"), m * z2 * 0.45))])
    pa = math.radians(20)
    ra1, ra2, rb1, rb2 = m * z1 / 2 + m, m * z2 / 2 + m, m * z1 / 2 * math.cos(pa), m * z2 / 2 * math.cos(pa)
    contact = (math.sqrt(ra1 ** 2 - rb1 ** 2) + math.sqrt(ra2 ** 2 - rb2 ** 2) - a * math.sin(pa)) / (math.pi * m * math.cos(pa))
    warn = []
    if min(z1, z2) < 17:
        warn.append(f"{min(z1, z2)} teeth undercut at 20° without profile shift (17 is the limit)")
    if contact < 1.2:
        warn.append("contact ratio under 1.2: noisy")
    return {"part": part, "summary": [("Ratio", f"{z2 / z1:.3f} : 1"), ("Centre distance", f"{a:g} mm"), ("Pitch Ø", f"{m * z1:g} / {m * z2:g} mm"),
                                      ("Outside Ø", f"{m * (z1 + 2):g} / {m * (z2 + 2):g} mm"), ("Contact ratio", f"{contact:.2f}")],
            "warnings": warn}


def _belt_length(d1, d2, c):
    return 2 * c + math.pi * (d1 + d2) / 2 + (d2 - d1) ** 2 / (4 * c)


def belt_drive(p):
    z1, z2, c, w = int(_f(p, "z1")), int(_f(p, "z2")), _f(p, "centre"), _f(p, "width")
    d1, d2 = z1 * 2 / math.pi, z2 * 2 / math.pi
    L = _belt_length(d1, d2, c)
    best = min(GT2_LOOPS, key=lambda x: abs(x - L))
    lo, hi = max(d1, d2) / 2 + 2, 2000.0
    for _ in range(80):                                   # the centre distance the standard belt gives
        mid = (lo + hi) / 2
        if _belt_length(d1, d2, mid) < best:
            lo = mid
        else:
            hi = mid
    cs = (lo + hi) / 2
    part = Part(f"GT2 belt drive {z1}T:{z2}T", "Generated", "belt drive", "Generated GT2 belt drive.", "generated", pid="gen-belt-drive")
    for i, (z, d, x, bore) in enumerate(((z1, d1, 0.0, _f(p, "bore1")), (z2, d2, cs, _f(p, "bore2")))):
        od = d - 0.508
        part.ring(od + 3.5, bore, 1, (x, 0, 0), "alu", f"Flange {i + 1}a")
        part.prism(toothed_outline(z, od, 0.75, 1.0) if x == 0 else [(px + x, py) for px, py in toothed_outline(z, od, 0.75, 1.0)],
                   w + 1, 1, "alu", f"Pulley {i + 1}", holes=[(x, 0, bore)])
        part.ring(od + 3.5, bore, 1, (x, 0, w + 2), "alu", f"Flange {i + 1}b")
    r1, r2 = d1 / 2, d2 / 2
    part.prism([_open_belt(r1 + 1.4, r2 + 1.4, cs), list(reversed(_open_belt(r1 - 0.2, r2 - 0.2, cs)))], w, 1.5, "black", "Belt")
    warn = []
    wrap = 180 - 2 * math.degrees(math.asin((r2 - r1) / cs))
    if wrap < 120:
        warn.append(f"only {wrap:.0f}° of belt on the small pulley: add an idler")
    teeth_in_mesh = z1 * min(wrap, 180) / 360
    if teeth_in_mesh < 6:
        warn.append(f"{teeth_in_mesh:.1f} teeth in mesh on the small pulley (6 or more wanted)")
    return {"part": part, "summary": [("Ratio", f"{z2 / z1:.3f} : 1"), ("Belt for your centre", f"{L:.1f} mm"),
                                      ("Nearest stock belt", f"{best} mm ({best // 2} teeth)"), ("Centre for that belt", f"{cs:.2f} mm"),
                                      ("Wrap on small pulley", f"{wrap:.0f}°")], "warnings": warn}


def _open_belt(r1, r2, c, n=40):
    """Outline of an open belt round circles r1 at (0,0) and r2 at (c,0)."""
    beta = math.asin((r2 - r1) / c)
    pts = []
    a0, a1 = math.pi / 2 + beta, 3 * math.pi / 2 - beta          # left wrap on pulley 1
    for i in range(n + 1):
        a = a0 + (a1 - a0) * i / n
        pts.append((r1 * math.cos(a), r1 * math.sin(a)))
    b0, b1 = -math.pi / 2 - beta, math.pi / 2 + beta              # right wrap on pulley 2
    for i in range(n + 1):
        a = b0 + (b1 - b0) * i / n
        pts.append((c + r2 * math.cos(a), r2 * math.sin(a)))
    return pts


def spring(p):
    d, od, L0, n, F = _f(p, "wire"), _f(p, "od"), _f(p, "free_length"), _f(p, "active_coils"), _f(p, "load")
    D = od - d
    if d <= 0 or D <= d or n < 1:
        raise ValueError("wire above 0, outside diameter above 2 × wire, at least 1 active coil")
    G = 79300.0
    k = G * d ** 4 / (8 * D ** 3 * n)
    total = n + 2
    Ls = total * d
    C = D / d
    Kw = (4 * C - 1) / (4 * C - 4) + 0.615 / C
    defl = F / k if k else 0
    tau = Kw * 8 * F * D / (math.pi * d ** 3)
    pitch = (L0 - 2 * d) / n
    part = Part(f"Spring Ø{od:g} × {L0:g}", "Generated", "spring", "Generated compression spring.", "generated", pid="gen-spring")
    part.coil(D, d, max(pitch, d * 1.05), round(total - 1, 2), (0, 0, d / 2), "steel", "Spring")
    warn = []
    if L0 - defl < Ls * 1.15:
        warn.append("the load closes it almost solid")
    if tau > 0.45 * 1600:
        warn.append(f"shear {tau:.0f} MPa is over 45 % of music wire's 1600 MPa tensile")
    if C < 4 or C > 12:
        warn.append(f"spring index {C:.1f} (4 to 12 winds easily)")
    return {"part": part, "summary": [("Rate", f"{k:.2f} N/mm"), ("Deflection at load", f"{defl:.2f} mm"), ("Length at load", f"{L0 - defl:.1f} mm"),
                                      ("Solid length", f"{Ls:.1f} mm"), ("Shear at load", f"{tau:.0f} MPa"), ("Index D/d", f"{C:.1f}")],
            "warnings": warn}


def cam(p):
    rb, h = _f(p, "base_radius"), _f(p, "lift")
    b1, dw, b2 = (math.radians(_f(p, k)) for k in ("rise_deg", "dwell_deg", "return_deg"))
    if b1 + dw + b2 > 2 * math.pi + 1e-6:
        raise ValueError("rise + dwell + return must be at most 360°")
    pts, n = [], 240
    max_slope = 0.0
    for i in range(n):
        t = 2 * math.pi * i / n
        if t < b1:
            u = t / b1
            s = h * (u - math.sin(2 * math.pi * u) / (2 * math.pi))
            max_slope = max(max_slope, h * 2 / b1)
        elif t < b1 + dw:
            s = h
        elif t < b1 + dw + b2:
            u = (t - b1 - dw) / b2
            s = h * (1 - (u - math.sin(2 * math.pi * u) / (2 * math.pi)))
        else:
            s = 0.0
        r = rb + s
        pts.append((r * math.cos(t), r * math.sin(t)))
    part = Part("Disc cam", "Generated", "cam", "Generated disc cam, cycloidal rise and return.", "generated", pid="gen-cam")
    part.prism(pts, _f(p, "thickness"), 0, "steel", "Cam", holes=[(0, 0, _f(p, "bore"))])
    pressure = math.degrees(math.atan(max_slope / rb))
    warn = [f"pressure angle about {pressure:.0f}° (keep it under 30°: larger base circle or longer rise)"] if pressure > 30 else []
    return {"part": part, "summary": [("Lift", f"{h:g} mm"), ("Rise / dwell / return", f"{math.degrees(b1):.0f}° / {math.degrees(dw):.0f}° / {math.degrees(b2):.0f}°"),
                                      ("Peak pressure angle (radial follower)", f"{pressure:.1f}°"), ("Largest radius", f"{rb + h:g} mm")],
            "warnings": warn}


def _bar(part, x0, y0, x1, y1, w, t, hole, z, color, name):
    L = math.hypot(x1 - x0, y1 - y0)
    a = math.atan2(y1 - y0, x1 - x0)
    outline = _rot(_stadium(L, w / 2, 16), a, x0, y0)
    part.prism(outline, t, z, color, name, holes=[(x0, y0, hole), (x1, y1, hole)])


def four_bar(p):
    g, a, b, c = _f(p, "ground"), _f(p, "crank"), _f(p, "coupler"), _f(p, "rocker")
    s, l = min(g, a, b, c), max(g, a, b, c)
    pq = g + a + b + c - s - l
    grashof = s + l <= pq
    kind = "non-Grashof: no link turns fully (triple rocker)"
    if grashof:
        kind = {g: "double crank (drag link)", a: "crank-rocker: the crank turns fully", c: "rocker-crank", b: "double rocker"}.get(s, "Grashof")
        if s + l == pq:
            kind += " (change point: it can fold flat)"
    th = math.radians(_f(p, "crank_deg"))
    A, B = (0.0, 0.0), (a * math.cos(th), a * math.sin(th))
    D = (g, 0.0)
    dx, dy = D[0] - B[0], D[1] - B[1]
    dist = math.hypot(dx, dy)
    if dist > b + c or dist < abs(b - c):
        raise ValueError(f"the linkage does not close at a crank angle of {math.degrees(th):g}°")
    k = (b * b - c * c + dist * dist) / (2 * dist)
    hgt = math.sqrt(max(b * b - k * k, 0))
    Cx, Cy = B[0] + k * dx / dist - hgt * dy / dist, B[1] + k * dy / dist + hgt * dx / dist
    w, t, hole = _f(p, "width"), _f(p, "thickness"), _f(p, "hole")
    part = Part("Four-bar linkage", "Generated", "linkage", f"Generated four-bar linkage: {kind}.", "generated", pid="gen-four-bar")
    _bar(part, A[0], A[1], D[0], D[1], w, t, hole, 0, "grey", "Ground")
    _bar(part, A[0], A[1], B[0], B[1], w, t, hole, t, "alu", "Crank")
    _bar(part, B[0], B[1], Cx, Cy, w, t, hole, 2 * t, "steel", "Coupler")
    _bar(part, D[0], D[1], Cx, Cy, w, t, hole, t, "alu", "Rocker")
    tr = math.degrees(math.acos(max(-1, min(1, (b * b + c * c - dist * dist) / (2 * b * c)))))
    warn = [] if 40 <= tr <= 140 else [f"transmission angle {tr:.0f}° at this position (40°–140° moves well)"]
    return {"part": part, "summary": [("Type", kind), ("Grashof", "yes" if grashof else "no"), ("Coupler joint C", f"({Cx:.1f}, {Cy:.1f}) mm"),
                                      ("Transmission angle", f"{tr:.0f}°")], "warnings": warn}


def rack_pinion(p):
    m, z, L, w = _f(p, "module"), int(_f(p, "pinion_teeth")), _f(p, "rack_length"), _f(p, "width")
    r = m * z / 2
    h = 10 * m + 5
    part = Part(f"Rack and pinion m{m:g}", "Generated", "rack and pinion", "Generated rack and pinion.", "generated", pid="gen-rack-pinion")
    pitch = math.pi * m
    pts = [(0, 0), (L, 0), (L, h)]
    for i in range(int(L // pitch), 0, -1):
        x = (i - 0.5) * pitch
        if x + pitch * 0.3 > L:
            continue
        pts += [(x + pitch * 0.29, h), (x + pitch * 0.21, h + 2.25 * m), (x - pitch * 0.21, h + 2.25 * m), (x - pitch * 0.29, h)]
    pts.append((0, h))
    part.prism(pts, w, 0, "steel", "Rack")
    cy = h + 1.25 * m + r
    cx = round(L / 2 / pitch) * pitch                     # over a gap between rack teeth
    part.prism(_rot(gear_outline(m, z), -math.pi / 2, cx, cy), w, 0, "brass", "Pinion", holes=[(cx, cy, _f(p, "bore"))])
    return {"part": part, "summary": [("Travel per pinion turn", f"{math.pi * m * z:.2f} mm"), ("Pinion pitch Ø", f"{2 * r:g} mm"),
                                      ("Pinion centre above rack base", f"{cy:.2f} mm")], "warnings": []}


def generate(kind: str, params: dict):
    fn = {"gear_pair": gear_pair, "belt_drive": belt_drive, "spring": spring, "cam": cam, "four_bar": four_bar,
          "rack_pinion": rack_pinion}.get(kind)
    if not fn:
        raise ValueError(f"no generator {kind}")
    return fn(params)
