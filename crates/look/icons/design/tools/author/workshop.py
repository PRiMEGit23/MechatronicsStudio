#!/usr/bin/env python3
"""Mechatronics Studio's "Workshop" icon set: every interface icon master, drawn from code.

usage: workshop.py [--only id,id] [--sheet out.png]   (writes design/svg/<family>/<id>.svg)

Original artwork for Mechatronics Studio (MIT OR Apache-2.0). It draws in the shared palette roles
(ink, line, passive-1..3, gap, guide, active-1..3) so the app's themes and accents recolour it,
but its projection, solids and motifs are its own:

* Solids use a low three-quarter view (X runs down-right at 21°, Y down-left at 31°), so the
  front-left face is the large one; three tones from one light, a 2.6 ink outline drawn only on
  silhouettes and sharp edges.
* The thing an operation makes or changes is in the active ramp; references are passive.
* Sketch and constraint geometry is flat, 4.0 strokes, round points ringed in gap.
* Application controls (flat/) are single-colour currentColor glyphs, 5.0 strokes.

Each recipe draws into a Scene in its own units; the scene is fitted into the 64 grid, then
overlays (badges, arrows that sit on the frame) are drawn in grid units.
"""
from __future__ import annotations

import math
import os
import sys
import tomllib

HERE = os.path.dirname(os.path.abspath(__file__))
DESIGN = os.path.dirname(os.path.dirname(HERE))
PALETTE = tomllib.load(open(os.path.join(DESIGN, '..', '..', '..', 'color', 'inputs', 'palette.toml'), 'rb'))


def role(r):
    v = PALETTE['roles'][r]
    return v.get('source', v['light'])


INK, LINE, P1, P2, P3, GAP, GUIDE, A1, A2, A3 = (role(r) for r in
                                                 ('ink', 'line', 'passive-1', 'passive-2', 'passive-3', 'gap', 'guide', 'active-1', 'active-2', 'active-3'))
O1, O2, O3 = role('component-orange-1'), role('component-orange-2'), role('component-orange-3')
Y1, Y2, Y3 = role('component-yellow-1'), role('component-yellow-2'), role('component-yellow-3')
CUR = 'currentColor'
OW, SW, FW = 2.6, 4.0, 5.0          # outline, sketch/action, flat
PASSIVE = (P1, P2, P3)
ACTIVE = (A1, A2, A3)
ORANGE = (O1, O2, O3)
YELLOW = (Y1, Y2, Y3)


def fmt(v):
    s = f'{v:.2f}'.rstrip('0').rstrip('.')
    return '0' if s in ('-0', '') else s


# ------------------------------------------------------------------------------------------ 2D

def circle_pts(cx, cy, r, n=48, a0=0.0, a1=2 * math.pi, ry=None):
    ry = r if ry is None else ry
    return [(cx + r * math.cos(a0 + (a1 - a0) * i / n), cy + ry * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]


def rrect_pts(x0, y0, x1, y1, r, n=6):
    r = max(0.0, min(r, (x1 - x0) / 2, (y1 - y0) / 2))
    if r == 0:
        return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    pts = []
    for cx, cy, a in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        for i in range(n + 1):
            t = math.radians(a + 90 * i / n)
            pts.append((cx + r * math.cos(t), cy + r * math.sin(t)))
    return pts


def lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


class El:
    """One SVG element in scene units: subpaths of points, or a circle."""

    def __init__(self, kind, data, fill=None, stroke=None, width=None, dash=None, evenodd=False, fixed=False, opacity=None):
        self.kind, self.data, self.fill, self.stroke, self.width = kind, data, fill, stroke, width
        self.dash, self.evenodd, self.fixed = dash, evenodd, fixed


class Scene:
    def __init__(self, name, title, family='model'):
        self.name, self.title, self.family = name, title, family
        self.els: list[El] = []
        self.over: list[El] = []
        self.fit_box = 52.0 if family != 'flat' else 50.0
        self.center = (32.0, 32.0)

    # 2D drawing, scene units
    def path(self, subpaths, fill=None, stroke=None, w=None, closed=True, dash=None, evenodd=False, overlay=False):
        if subpaths and isinstance(subpaths[0][0], (int, float)):
            subpaths = [subpaths]
        el = El('path', [(list(sp), closed) for sp in subpaths], fill, stroke, w, dash, evenodd)
        (self.over if overlay else self.els).append(el)
        return el

    def line(self, pts, c=INK, w=OW, dash=None, overlay=False):
        return self.path([pts], None, c, w, closed=False, dash=dash, overlay=overlay)

    def poly(self, pts, fill=P1, c=INK, w=OW, overlay=False):
        return self.path([pts], fill, c, w, overlay=overlay)

    def dot(self, x, y, r, c=INK, overlay=False):
        (self.over if overlay else self.els).append(El('circle', (x, y, r), c))

    def ring(self, x, y, r, c=INK, w=OW, fill=None, overlay=False):
        (self.over if overlay else self.els).append(El('circle', (x, y, r), fill, c, w))

    def point(self, x, y, c=A3, overlay=False):
        """A sketch point: a dot ringed in the gap colour (radius in grid units, kept on fit)."""
        self.els.append(El('point', (x, y), c))

    # fitting
    def bounds(self):
        xs, ys = [], []
        for e in self.els:
            hw = (e.width or 0) / 2 if e.stroke else 0
            if e.kind == 'circle':
                x, y, r = e.data
                xs += [x - r, x + r]
                ys += [y - r, y + r]
            elif e.kind == 'point':
                xs.append(e.data[0])
                ys.append(e.data[1])
            else:
                for sp, _ in e.data:
                    for x, y in sp:
                        xs.append(x)
                        ys.append(y)
        if not xs:
            return (0, 0, 1, 1)
        return min(xs), min(ys), max(xs), max(ys)

    def svg(self):
        x0, y0, x1, y1 = self.bounds()
        w, h = max(x1 - x0, 1e-6), max(y1 - y0, 1e-6)
        k = min(self.fit_box / w, self.fit_box / h, 6.0)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2

        def T(p):
            return (self.center[0] + (p[0] - cx) * k, self.center[1] + (p[1] - cy) * k)
        out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">', f'  <title>{self.title}</title>']
        for e, fixed in [(e, False) for e in self.els] + [(e, True) for e in self.over]:
            tf = (lambda p: p) if fixed else T
            if e.kind == 'circle':
                x, y = tf(e.data[:2])
                r = e.data[2] * (1 if fixed else k)
                attrs = f'cx="{fmt(x)}" cy="{fmt(y)}" r="{fmt(r)}"'
                out.append('  <circle ' + attrs + paint(e) + '/>')
            elif e.kind == 'point':
                x, y = tf(e.data)
                out.append(f'  <circle cx="{fmt(x)}" cy="{fmt(y)}" r="5" fill="{GAP}"/>')
                out.append(f'  <circle cx="{fmt(x)}" cy="{fmt(y)}" r="3" fill="{e.fill}"/>')
            else:
                d = ''
                for sp, closed in e.data:
                    if not sp:
                        continue
                    pts = [tf(p) for p in sp]
                    d += 'M' + 'L'.join(f'{fmt(x)} {fmt(y)}' for x, y in pts) + ('Z' if closed else '')
                if d:
                    out.append(f'  <path d="{d}"' + paint(e) + '/>')
        out.append('</svg>')
        return '\n'.join(out) + '\n'


def paint(e):
    a = f' fill="{e.fill}"' if e.fill else ' fill="none"'
    if e.stroke:
        a += f' stroke="{e.stroke}" stroke-width="{fmt(e.width or OW)}" stroke-linejoin="round" stroke-linecap="round"'
        if e.dash:
            a += f' stroke-dasharray="{e.dash}"'
    if e.evenodd:
        a += ' fill-rule="evenodd"'
    return a


# ------------------------------------------------------------------------------------------ 3D

AX = (0.93, 0.36)      # screen direction of +X per unit
AY = (-0.70, 0.42)     # +Y
VIEW = (0.42 * 1.0, 0.70, 0.0)   # filled below


def _view():
    # The direction that projects to a point (toward the viewer): solve P(v) = 0 with v.z > 0.
    a, b = AX, AY
    # x*a0 + y*b0 = 0 ; x*a1 + y*b1 - z = 0
    x, y = b[0], -a[0]
    if x < 0:
        x, y = -x, -y
    z = x * a[1] + y * b[1]
    n = math.sqrt(x * x + y * y + z * z)
    return (x / n, y / n, z / n)


VIEW = _view()
LIGHT = (-0.35, -0.55, 0.76)


def P(x, y, z=0.0):
    return (x * AX[0] + y * AY[0], x * AX[1] + y * AY[1] - z)


def depth(x, y, z):
    return x * VIEW[0] + y * VIEW[1] + z * VIEW[2]


def norm(v):
    n = math.sqrt(sum(c * c for c in v)) or 1
    return tuple(c / n for c in v)


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def dot3(a, b):
    return sum(x * y for x, y in zip(a, b))


def shade(n, tones):
    """Pick a tone of three for a face with outward normal n."""
    l = dot3(norm(n), norm(LIGHT))
    if n[2] > 0.75:
        return tones[0]
    return tones[1] if l > -0.05 else tones[2]


class Solid:
    """A prism: an outline (list of loops; the first outer, others holes) in the XY plane from z0
    to z1, possibly sheared/placed by a 3D frame (origin, u, v, w)."""

    def __init__(self, loops, z0, z1, tones=PASSIVE, frame=None, smooth_deg=24, outline=True, edge=INK):
        self.loops = [list(l) for l in loops]
        self.z0, self.z1, self.tones, self.frame = z0, z1, tones, frame
        self.smooth = smooth_deg
        self.outline = outline
        self.edge = edge

    def X(self, x, y, z):
        if not self.frame:
            return (x, y, z)
        o, u, v, w = self.frame
        return tuple(o[i] + u[i] * x + v[i] * y + w[i] * z for i in range(3))

    def center_depth(self):
        xs = [p[0] for p in self.loops[0]]
        ys = [p[1] for p in self.loops[0]]
        c = self.X(sum(xs) / len(xs), sum(ys) / len(ys), (self.z0 + self.z1) / 2)
        return depth(*c)


def _orient(loop, ccw=True):
    a = sum(loop[i][0] * loop[(i + 1) % len(loop)][1] - loop[(i + 1) % len(loop)][0] * loop[i][1] for i in range(len(loop)))
    return loop if (a > 0) == ccw else list(reversed(loop))


def draw_solid(sc: Scene, s: Solid):
    loops = [_orient(s.loops[0], True)] + [_orient(l, False) for l in s.loops[1:]]
    z0, z1 = s.z0, s.z1
    top_n = s.X(0, 0, 1)
    o = s.X(0, 0, 0)
    up = sub(top_n, o)
    cap_visible = dot3(up, VIEW) > 0
    zc, zb = (z1, z0) if cap_visible else (z0, z1)
    faces = []
    for li, lp in enumerate(loops):
        n = len(lp)
        for i in range(n):
            a, b = lp[i], lp[(i + 1) % n]
            q = [s.X(a[0], a[1], z0), s.X(b[0], b[1], z0), s.X(b[0], b[1], z1), s.X(a[0], a[1], z1)]
            nn = cross(sub(q[1], q[0]), sub(q[3], q[0]))
            vis = dot3(nn, VIEW) > 1e-9
            if (z1 < z0):
                vis = not vis
            faces.append((li, i, q, nn, vis))
    # floor of holes first
    for lp in loops[1:]:
        sc.path([P(*s.X(x, y, zb)) for x, y in lp], fill=s.tones[2])
    # Walls: runs of neighbouring visible faces with the same tone are filled as one strip (no
    # seams between facets); inner walls (seen through holes) first, then outer walls by depth.
    strips = []
    for li, lp in enumerate(loops):
        fl = [f for f in faces if f[0] == li]
        n = len(fl)
        tone = [(s.tones[2] if li else shade(f[3], s.tones)) if f[4] else None for f in fl]
        if all(t is None for t in tone):
            continue
        start = next((i for i in range(n) if tone[i] is not None and tone[i - 1] != tone[i]), 0)
        i, seen = start, 0
        while seen < n:
            t = tone[i % n]
            if t is None:
                i += 1
                seen += 1
                continue
            run = []
            while seen < n and tone[i % n] == t:
                run.append(fl[i % n])
                i += 1
                seen += 1
            bottom = [run[0][2][0]] + [f[2][1] for f in run]
            top = [run[0][2][3]] + [f[2][2] for f in run]
            dep = sum(depth(*[sum(c[k] for c in f[2]) / 4 for k in range(3)]) for f in run) / len(run)
            strips.append((li == 0, dep, [P(*q) for q in bottom + list(reversed(top))], t))
    for _, _, pts, t in sorted(strips, key=lambda x: (x[0], x[1])):
        sc.path(pts, fill=t)
    # cap
    cap = [[P(*s.X(x, y, zc)) for x, y in lp] for lp in loops]
    sc.path(cap, fill=s.tones[0] if cap_visible else s.tones[1], evenodd=True)
    if not s.outline:
        return
    # edges: cap outline; for outer walls: bottom edge of visible faces; vertical edges where
    # the wall turns sharply or the visibility changes (silhouette)
    for lp in cap:
        sc.line(lp + [lp[0]], s.edge, OW)
    lp = loops[0]
    n = len(lp)
    vis = {f[1]: f[4] for f in faces if f[0] == 0}
    for i in range(n):
        a, b = lp[i], lp[(i + 1) % n]
        if vis[i]:
            sc.line([P(*s.X(a[0], a[1], zb)), P(*s.X(b[0], b[1], zb))], s.edge, OW)
    for i in range(n):
        prev, cur = vis[(i - 1) % n], vis[i]
        a0, a, a1 = lp[(i - 1) % n], lp[i], lp[(i + 1) % n]
        t1 = math.atan2(a[1] - a0[1], a[0] - a0[0])
        t2 = math.atan2(a1[1] - a[1], a1[0] - a[0])
        turn = abs((math.degrees(t2 - t1) + 180) % 360 - 180)
        if (prev != cur) or (cur and prev and turn > s.smooth):
            sc.line([P(*s.X(a[0], a[1], z0)), P(*s.X(a[0], a[1], z1))], s.edge, OW)


def scene3d(sc: Scene, solids):
    for s in sorted(solids, key=lambda s: s.center_depth()):
        draw_solid(sc, s)


def box(x0, y0, z0, x1, y1, z1, tones=PASSIVE, **k):
    return Solid([[(x0, y0), (x1, y0), (x1, y1), (x0, y1)]], z0, z1, tones, **k)


def cyl(cx, cy, z0, r, h, tones=PASSIVE, hole=0.0, n=48, **k):
    loops = [circle_pts(cx, cy, r, n)[:-1]]
    if hole:
        loops.append(circle_pts(cx, cy, hole, n)[:-1])
    return Solid(loops, z0, z0 + h, tones, **k)


def prism(outline, z0, z1, tones=PASSIVE, holes=(), **k):
    return Solid([outline] + list(holes), z0, z1, tones, **k)


def frame_x(o=(0, 0, 0)):
    """A frame whose prism axis (local z) runs along world +X: local x → world y, local y → world z."""
    return (o, (0, 1, 0), (0, 0, 1), (1, 0, 0))


def frame_y(o=(0, 0, 0)):
    return (o, (1, 0, 0), (0, 0, 1), (0, -1, 0))


def ellipse3(sc, cx, cy, cz, r, plane='z', n=48):
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        c, s_ = r * math.cos(t), r * math.sin(t)
        q = (cx + c, cy + s_, cz) if plane == 'z' else (cx, cy + c, cz + s_) if plane == 'x' else (cx + c, cy, cz + s_)
        pts.append(P(*q))
    return pts


def sphere(sc, cx, cy, cz, r, tones=PASSIVE):
    c = P(cx, cy, cz)
    sc.path(circle_pts(c[0], c[1], r)[:-1], fill=tones[1])
    sc.path(circle_pts(c[0] - r * 0.18, c[1] - r * 0.22, r * 0.7)[:-1], fill=tones[0])
    sc.ring(c[0], c[1], r, INK, OW)


def cone(sc, cx, cy, z0, r0, r1, h, tones=PASSIVE):
    b = ellipse3(sc, cx, cy, z0, r0)
    t = ellipse3(sc, cx, cy, z0 + h, r1) if r1 > 0.01 else [P(cx, cy, z0 + h)]
    hull = convex_hull(b + t)
    sc.path(hull, fill=tones[1])
    # darker right half
    right = convex_hull([p for p in b + t if p[0] >= P(cx, cy, 0)[0] - 0.01])
    if len(right) > 2:
        sc.path(right, fill=tones[2])
    if r1 > 0.01:
        sc.path(t, fill=tones[0])
        sc.line(t + [t[0]], INK, OW)
    sc.line(hull + [hull[0]], INK, OW)


def convex_hull(pts):
    pts = sorted(set((round(x, 3), round(y, 3)) for x, y in pts))
    if len(pts) < 3:
        return pts

    def half(ps):
        h = []
        for p in ps:
            while len(h) >= 2 and (h[-1][0] - h[-2][0]) * (p[1] - h[-2][1]) - (h[-1][1] - h[-2][1]) * (p[0] - h[-2][0]) <= 0:
                h.pop()
            h.append(p)
        return h
    lo, hi = half(pts), half(list(reversed(pts)))
    return lo[:-1] + hi[:-1]


def arrow(sc, a, b, c=A3, w=SW, head=7.0, overlay=False, both=False):
    """A straight arrow from a to b (2D)."""
    ang = math.atan2(b[1] - a[1], b[0] - a[0])
    L = math.hypot(b[0] - a[0], b[1] - a[1])
    if L < 1e-6:
        return
    hb = (b[0] - math.cos(ang) * head * 0.6, b[1] - math.sin(ang) * head * 0.6)
    st = a
    if both:
        st = (a[0] + math.cos(ang) * head * 0.6, a[1] + math.sin(ang) * head * 0.6)
    sc.line([st, hb], c, w, overlay=overlay)
    for tip, d in ((b, 1),) + (((a, -1),) if both else ()):
        an = ang if d == 1 else ang + math.pi
        l = (tip[0] - math.cos(an - 0.5) * head, tip[1] - math.sin(an - 0.5) * head)
        r = (tip[0] - math.cos(an + 0.5) * head, tip[1] - math.sin(an + 0.5) * head)
        sc.path([l, tip, r], fill=c, stroke=c, w=w * 0.5, overlay=overlay)


def arc_arrow(sc, cx, cy, r, a0, a1, c=A3, w=SW, head=7.0, ry=None, overlay=False):
    pts = circle_pts(cx, cy, r, 32, math.radians(a0), math.radians(a1), ry=ry)
    sc.line(pts[:-2], c, w, overlay=overlay)
    arrow(sc, pts[-3], pts[-1], c, w, head, overlay=overlay)


# ------------------------------------------------------------------------------------------ badges

BADGE = (49.5, 49.5, 11.5)


def badge(sc: Scene, kind: str, c=A2, at=None):
    """A round badge in the lower right of the 64 grid (drawn over the fitted artwork)."""
    x, y, r = at or BADGE
    sc.dot(x, y, r + 2.2, GAP, overlay=True)
    flat = sc.family == 'flat'
    col = CUR if flat else c
    if kind in ('plus', 'minus', 'check', 'cross', 'warn', 'stop', 'up', 'down', 'refresh', 'gear', 'pin', 'link', 'play', 'eye',
                'lock', 'star', 'dot', 'question', 'clock', 'sum', 'flip', 'cut', 'edit', 'bolt'):
        sc.dot(x, y, r, col, overlay=True)
        ink = GAP if not flat else GAP
        g = r * 0.5
        if kind == 'plus':
            sc.line([(x - g, y), (x + g, y)], ink, 3.4, overlay=True)
            sc.line([(x, y - g), (x, y + g)], ink, 3.4, overlay=True)
        elif kind == 'minus':
            sc.line([(x - g, y), (x + g, y)], ink, 3.4, overlay=True)
        elif kind == 'check':
            sc.line([(x - g, y + 0.2), (x - g * 0.25, y + g * 0.75), (x + g, y - g * 0.7)], ink, 3.2, overlay=True)
        elif kind == 'cross':
            sc.line([(x - g * 0.8, y - g * 0.8), (x + g * 0.8, y + g * 0.8)], ink, 3.2, overlay=True)
            sc.line([(x + g * 0.8, y - g * 0.8), (x - g * 0.8, y + g * 0.8)], ink, 3.2, overlay=True)
        elif kind in ('warn', 'stop'):
            sc.line([(x, y - g), (x, y + g * 0.2)], ink, 3.4, overlay=True)
            sc.dot(x, y + g * 0.85, 1.8, ink, overlay=True)
        elif kind == 'question':
            sc.line(circle_pts(x, y - g * 0.4, g * 0.6, 10, math.pi, 2.6 * math.pi)[:-2] + [(x, y + g * 0.25)], ink, 3.0, overlay=True)
            sc.dot(x, y + g * 0.9, 1.7, ink, overlay=True)
        elif kind in ('up', 'down'):
            s = -1 if kind == 'up' else 1
            sc.line([(x, y - g * s), (x, y + g * s)], ink, 3.2, overlay=True)
            sc.line([(x - g * 0.7, y + g * 0.1 * s), (x, y + g * s), (x + g * 0.7, y + g * 0.1 * s)], ink, 3.2, overlay=True)
        elif kind == 'refresh':
            arc_arrow(sc, x, y, g, -60, 230, ink, 2.8, 4.5, overlay=True)
        elif kind == 'gear':
            pts = []
            for i in range(32):
                t = 2 * math.pi * i / 32
                rr = g * (1.15 if (i // 2) % 2 == 0 else 0.85)
                pts.append((x + rr * math.cos(t), y + rr * math.sin(t)))
            sc.path(pts, fill=ink, overlay=True)
            sc.dot(x, y, g * 0.4, col, overlay=True)
        elif kind == 'play':
            sc.path([(x - g * 0.5, y - g * 0.8), (x + g * 0.8, y), (x - g * 0.5, y + g * 0.8)], fill=ink, overlay=True)
        elif kind == 'eye':
            sc.path(circle_pts(x, y, g * 1.05, 24, 0, 2 * math.pi, ry=g * 0.55)[:-1], fill=ink, overlay=True)
            sc.dot(x, y, g * 0.38, col, overlay=True)
        elif kind == 'lock':
            sc.path(rrect_pts(x - g * 0.8, y - g * 0.1, x + g * 0.8, y + g * 0.9, 1.0), fill=ink, overlay=True)
            sc.line(circle_pts(x, y - g * 0.1, g * 0.5, 10, math.pi, 2 * math.pi), ink, 2.4, overlay=True)
        elif kind == 'pin':
            sc.dot(x, y - g * 0.3, g * 0.55, ink, overlay=True)
            sc.line([(x, y), (x, y + g)], ink, 2.8, overlay=True)
        elif kind == 'link':
            for dx in (-g * 0.45, g * 0.45):
                sc.path(rrect_pts(x + dx - g * 0.55, y - g * 0.35, x + dx + g * 0.55, y + g * 0.35, g * 0.35), stroke=ink, w=2.2, overlay=True)
        elif kind == 'star':
            pts = [(x + (g * 1.1 if i % 2 == 0 else g * 0.45) * math.cos(-math.pi / 2 + i * math.pi / 5),
                    y + (g * 1.1 if i % 2 == 0 else g * 0.45) * math.sin(-math.pi / 2 + i * math.pi / 5)) for i in range(10)]
            sc.path(pts, fill=ink, overlay=True)
        elif kind == 'dot':
            sc.dot(x, y, g * 0.6, ink, overlay=True)
        elif kind == 'clock':
            sc.ring(x, y, g, ink, 2.2, overlay=True)
            sc.line([(x, y - g * 0.6), (x, y), (x + g * 0.5, y + g * 0.3)], ink, 2.2, overlay=True)
        elif kind == 'sum':
            sc.line([(x + g * 0.6, y - g * 0.8), (x - g * 0.6, y - g * 0.8), (x + g * 0.1, y), (x - g * 0.6, y + g * 0.8), (x + g * 0.6, y + g * 0.8)],
                    ink, 2.6, overlay=True)
        elif kind == 'flip':
            sc.line([(x - g, y - g * 0.4), (x + g * 0.7, y - g * 0.4)], ink, 2.6, overlay=True)
            sc.line([(x + g * 0.3, y - g * 0.9), (x + g * 0.8, y - g * 0.4), (x + g * 0.3, y + 0.1)], ink, 2.6, overlay=True)
            sc.line([(x + g, y + g * 0.5), (x - g * 0.7, y + g * 0.5)], ink, 2.6, overlay=True)
        elif kind == 'cut':
            sc.line([(x - g, y + g), (x + g, y - g)], ink, 3.0, overlay=True)
        elif kind == 'edit':
            sc.line([(x - g * 0.8, y + g * 0.8), (x + g * 0.8, y - g * 0.8)], ink, 3.4, overlay=True)
        elif kind == 'bolt':
            sc.path([(x + g * 0.2, y - g), (x - g * 0.6, y + g * 0.15), (x, y + g * 0.15), (x - g * 0.2, y + g), (x + g * 0.6, y - g * 0.15),
                     (x, y - g * 0.15)], fill=ink, overlay=True)


# ------------------------------------------------------------------------------------------ writing

def write(sc: Scene, family=None):
    fam = family or sc.family
    path = os.path.join(DESIGN, 'svg', fam, sc.name + '.svg')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as f:
        f.write(sc.svg())
    return path
