"""Workshop icons: solids, features, bodies and assemblies."""
import math

from workshop import (A1, A2, A3, ACTIVE, GAP, GUIDE, INK, OW, P1, P2, P3, PASSIVE, SW, ORANGE, YELLOW, O2, O3, Y2, Solid, arc_arrow, arrow,
                      badge, box, circle_pts, cone, convex_hull, cyl, ellipse3, frame_x, frame_y, P, prism, rrect_pts, scene3d, sphere)

R = {}


def r(*names):
    def deco(fn):
        for n in names:
            R[n] = fn
        return fn
    return deco


def base(sc, tones=PASSIVE, h=10, w=26, d=20):
    return box(-w / 2, -d / 2, 0, w / 2, d / 2, h, tones)


def lshape(x0, y0, x1, y1, t):
    return [(x0, y0), (x1, y0), (x1, y0 + t), (x0 + t, y0 + t), (x0 + t, y1), (x0, y1)]


# ---------------------------------------------------------------- primitives
@r('box')
def _box(sc):
    scene3d(sc, [box(-12, -12, 0, 12, 12, 18, ACTIVE)])


@r('cylinder')
def _cylinder(sc):
    scene3d(sc, [cyl(0, 0, 0, 13, 24, ACTIVE)])


@r('sphere')
def _sphere(sc):
    sphere(sc, 0, 0, 0, 15, ACTIVE)


@r('cone')
def _cone(sc):
    cone(sc, 0, 0, 0, 14, 0, 28, ACTIVE)


@r('torus')
def _torus(sc):
    o = ellipse3(sc, 0, 0, 0, 16)
    i = ellipse3(sc, 0, 0, 0, 7)
    lo = [(x, y + 5) for x, y in o]
    sc.path(convex_hull(o + lo), fill=A3)
    sc.path([o, list(reversed(i))], fill=A1, evenodd=True)
    sc.path([(x, y + 2.5) for x, y in i[len(i) // 2:]] + list(reversed(i[len(i) // 2:])), fill=A3)
    sc.line(convex_hull(o + lo) + [convex_hull(o + lo)[0]], INK, OW)
    sc.line(i + [i[0]], INK, OW)


@r('wedge')
def _wedge(sc):
    scene3d(sc, [Solid([[(0, 0), (22, 0), (0, 16)]], 0, 18, ACTIVE, frame=frame_y((-11, 9, 0)))])


@r('dome')
def _dome(sc):
    scene3d(sc, [base(sc, PASSIVE, 6, 30, 26)])
    pts = []
    c = P(0, 0, 6)
    for i in range(25):
        t = math.pi * i / 24
        pts.append((c[0] - 12 * math.cos(t), c[1] - 12 * math.sin(t) * 1.05))
    e = ellipse3(sc, 0, 0, 6, 10)
    hull = convex_hull(pts + e)
    sc.path(hull, fill=A2)
    sc.path(circle_pts(c[0] - 3, c[1] - 6, 5)[:-1], fill=A1)
    sc.line(hull + [hull[0]], INK, OW)


@r('coil')
def _coil(sc):
    pts = []
    for i in range(5 * 24 + 1):
        t = 2 * math.pi * i / 24
        pts.append(P(11 * math.cos(t), 11 * math.sin(t), i * 0.22))
    sc.line(pts, INK, 7.2)
    sc.line(pts, A2, 4.2)


@r('pipe')
def _pipe(sc):
    path = [(-14, 8), (-14, -4), (-10, -8), (12, -8)]
    for (a, b) in zip(path, path[1:]):
        pass
    scene3d(sc, [Solid([circle_pts(0, 0, 6, 32)[:-1], circle_pts(0, 0, 3.6, 32)[:-1]], -14, 10, ACTIVE, frame=frame_x((0, -6, 8))),
                 Solid([circle_pts(0, 0, 6, 32)[:-1], circle_pts(0, 0, 3.6, 32)[:-1]], 0, 16, ACTIVE, frame=((10, -6, 8), (1, 0, 0), (0, 0, 1), (0, 1, 0)))])


@r('gear')
def _gear(sc):
    pts = []
    for i in range(10 * 4):
        t = 2 * math.pi * (i + 0.5) / 40
        rr = 15 if (i % 4) in (1, 2) else 11
        pts.append((rr * math.cos(t), rr * math.sin(t)))
    scene3d(sc, [prism(pts, 0, 8, ACTIVE, holes=[circle_pts(0, 0, 4.5, 24)[:-1]], smooth_deg=200)])


@r('rack_pinion')
def _rack(sc):
    rack = [(-22, 0), (22, 0), (22, 5)]
    for i in range(7, -8, -1):
        x = i * 5.5
        rack += [(x + 1.8, 5), (x + 1, 8), (x - 1, 8), (x - 1.8, 5)]
    rack += [(-22, 5)]
    pts = []
    for i in range(12 * 4):
        t = 2 * math.pi * i / 48
        rr = 10 if (i % 4) in (1, 2) else 7.5
        pts.append((rr * math.cos(t), 17 + rr * math.sin(t)))
    scene3d(sc, [prism(rack, 0, 6, PASSIVE, frame=((0, 0, 0), (1, 0, 0), (0, 0, 1), (0, -1, 0)), smooth_deg=200),
                 prism(pts, 0, 6, ACTIVE, holes=[circle_pts(0, 17, 3, 20)[:-1]], frame=((0, 0, 0), (1, 0, 0), (0, 0, 1), (0, -1, 0)), smooth_deg=200)])


@r('shaft_spline')
def _spline_shaft(sc):
    pts = []
    for i in range(10 * 4):
        t = 2 * math.pi * i / 40
        rr = 7 if (i % 4) in (0, 1) else 5.5
        pts.append((rr * math.cos(t), rr * math.sin(t)))
    scene3d(sc, [Solid([pts], 0, 30, ACTIVE, frame=frame_x((-15, 0, 8)), smooth_deg=200)])


@r('screw', 'fastener')
def _screw(sc):
    hexp = [(8 * math.cos(math.radians(a)), 8 * math.sin(math.radians(a))) for a in range(0, 360, 60)]
    scene3d(sc, [cyl(0, 0, -20, 4, 20, PASSIVE), prism(hexp, 0, 6, ACTIVE)])
    for i in range(6):
        z = -18 + i * 3
        sc.line([P(-4, 0, z), P(4, 0, z + 1.4)], INK, 1.8)


@r('thread')
def _thread(sc):
    scene3d(sc, [cyl(0, 0, 0, 8, 28, ACTIVE)])
    for i in range(8):
        z = 3 + i * 3.2
        a, b = P(-8 * 0.9, 8 * 0.5, z), P(8 * 0.95, -8 * 0.3, z + 1.6)
        sc.line([P(-7.6, 2.4, z), P(0, 8, z + 0.8), P(7.6, 2.4, z + 1.6)], INK, 1.9)


@r('spun', 'revolve')
def _revolve(sc):
    prof = [(4, 0), (14, 0), (14, 4), (9, 8), (9, 18), (4, 18)]
    pts = []
    sc_s = []
    scene3d(sc, [cyl(0, 0, 0, 14, 4, PASSIVE), cyl(0, 0, 4, 9, 14, ACTIVE)])
    arc_arrow(sc, P(0, 0, 22)[0], P(0, 0, 22)[1], 13, 200, 470, A3, SW, ry=5)


@r('extrude')
def _extrude(sc):
    scene3d(sc, [box(-12, -9, 0, 12, 9, 2, PASSIVE), box(-9, -6, 2, 9, 6, 16, ACTIVE)])
    arrow(sc, P(0, 0, 18), P(0, 0, 30), A3, SW)


@r('extrude_cut')
def _extrude_cut(sc):
    scene3d(sc, [Solid([[(-14, -11), (14, -11), (14, 11), (-14, 11)], [(-6, -5), (6, -5), (6, 5), (-6, 5)]], 0, 14, PASSIVE)])
    arrow(sc, P(0, 0, 28), P(0, 0, 15), A3, SW)


@r('presspull')
def _presspull(sc):
    scene3d(sc, [box(-12, -10, 0, 12, 10, 10, PASSIVE), box(-12, -10, 10, 12, 10, 16, ACTIVE)])
    arrow(sc, P(0, 0, 18), P(0, 0, 30), A3, SW, both=True)


@r('boss')
def _boss(sc):
    scene3d(sc, [base(sc), cyl(0, 0, 10, 6, 10, ACTIVE, hole=2.8)])


@r('rib')
def _rib(sc):
    scene3d(sc, [Solid([lshape(0, 0, 22, 22, 4)], -10, 10, PASSIVE, frame=frame_y((-11, 0, 0))),
                 Solid([[(4, 4), (18, 4), (4, 18)]], -1.5, 1.5, ACTIVE, frame=frame_y((-11, 0, 0)))])


@r('web')
def _web(sc):
    scene3d(sc, [Solid([lshape(0, 0, 22, 22, 4)], -12, 12, PASSIVE, frame=frame_y((-11, 0, 0)))] +
            [Solid([[(4, 4), (16, 4), (4, 16)]], z - 1.2, z + 1.2, ACTIVE, frame=frame_y((-11, 0, 0))) for z in (-7, 0, 7)])


@r('gusset', 'gusset_side_center', 'gusset_side_negative', 'gusset_side_positive')
def _gusset(sc):
    off = {'gusset_side_negative': -6, 'gusset_side_positive': 6}.get(sc.name, 0)
    scene3d(sc, [Solid([lshape(0, 0, 22, 22, 3)], -9, 9, PASSIVE, frame=frame_y((-11, 0, 0))),
                 Solid([[(3, 3), (15, 3), (3, 15)]], off - 1.5, off + 1.5, ACTIVE, frame=frame_y((-11, 0, 0)))])


@r('hole')
def _hole(sc):
    scene3d(sc, [Solid([rrect_pts(-14, -12, 14, 12, 0), circle_pts(0, 0, 6, 36)[:-1]], 0, 12, PASSIVE)])
    e = ellipse3(sc, 0, 0, 12, 6)
    sc.line(e + [e[0]], A3, SW)


@r('fillet')
def _fillet(sc):
    o = [(-12, -12), (12, -12), (12, 4)] + [(12 - 8 + 8 * math.cos(t), 4 + 8 * math.sin(t)) for t in [math.pi * i / 16 / 2 for i in range(1, 16)]] + [(4, 12), (-12, 12)]
    scene3d(sc, [Solid([o], 0, 16, PASSIVE)])
    pts = [P(4 + 8 * math.cos(t), 4 + 8 * math.sin(t), 16) for t in [math.pi / 2 * i / 12 for i in range(13)]]
    pb = [P(4 + 8 * math.cos(t), 4 + 8 * math.sin(t), 0) for t in [math.pi / 2 * i / 12 for i in range(13)]]
    sc.path(pts + list(reversed(pb)), fill=A2)
    sc.line(pts, INK, OW)


@r('chamfer')
def _chamfer(sc):
    o = [(-12, -12), (12, -12), (12, 4), (4, 12), (-12, 12)]
    scene3d(sc, [Solid([o], 0, 16, PASSIVE)])
    sc.path([P(12, 4, 0), P(12, 4, 16), P(4, 12, 16), P(4, 12, 0)], fill=A2, stroke=INK, w=OW)


@r('shell')
def _shell(sc):
    scene3d(sc, [Solid([rrect_pts(-14, -12, 14, 12, 0), rrect_pts(-11, -9, 11, 9, 0)], 0, 16, PASSIVE)])
    t = [P(x, y, 16) for x, y in rrect_pts(-11, -9, 11, 9, 0)]
    sc.line(t + [t[0]], A3, SW)


@r('draft')
def _draft(sc):
    scene3d(sc, [Solid([[(-12, -10), (12, -10), (12, 10), (-12, 10)]], 0, 4, PASSIVE),
                 Solid([[(-10, -8), (10, -8), (10, 8), (-10, 8)]], 4, 18, ACTIVE, frame=None)])
    sc.line([P(12, -10, 4), P(16, -10, 18)], GUIDE, 2.2, dash='3 3')


@r('thicken')
def _thicken(sc):
    o = [(-14, -11), (14, -11), (14, 11), (-14, 11)]
    scene3d(sc, [Solid([o], 0, 1.2, PASSIVE), Solid([o], 1.2, 8, ACTIVE)])
    arrow(sc, P(10, 8, 9), P(10, 8, 20), A3, SW)


@r('offset_face')
def _offset_face(sc):
    scene3d(sc, [box(-12, -10, 0, 12, 10, 12, PASSIVE), box(-12, -10, 12, 12, 10, 18, ACTIVE)])
    arrow(sc, P(13, 0, 6), P(13, 0, 22), A3, SW)


@r('scale')
def _scale(sc):
    scene3d(sc, [box(-14, -12, 0, 14, 12, 20, (A1, A1, A1), outline=True, edge=GUIDE), box(-14, -12, 0, 2, 0, 10, ACTIVE)])
    arrow(sc, P(3, 1, 11), P(13, 11, 20), A3, SW)


@r('split_body')
def _split_body(sc):
    scene3d(sc, [box(-13, -10, 0, -1, 10, 16, PASSIVE), box(2, -10, 0, 14, 10, 16, ACTIVE)])


@r('split_face')
def _split_face(sc):
    scene3d(sc, [box(-12, -11, 0, 12, 11, 14, PASSIVE)])
    sc.path([P(-12, 11, 0), P(-12, 11, 14), P(0, 11, 14), P(0, 11, 0)], fill=A2, stroke=INK, w=OW)


@r('boolean_union', 'combine', 'merge_lines')
def _union(sc):
    scene3d(sc, [box(-14, -8, 0, 4, 8, 12, ACTIVE), cyl(6, 2, 0, 9, 12, ACTIVE)])


@r('boolean_subtract', 'cut')
def _subtract(sc):
    scene3d(sc, [Solid([rrect_pts(-14, -10, 10, 10, 0), circle_pts(4, 2, 6, 32)[:-1]], 0, 12, PASSIVE)])
    e = ellipse3(sc, 4, 2, 12, 6)
    sc.line(e + [e[0]], A3, SW)


@r('boolean_intersect', 'intersect')
def _intersect(sc):
    e1 = [P(x, y, 0) for x, y in circle_pts(-5, 0, 11, 40)]
    e2 = [P(x, y, 0) for x, y in circle_pts(5, 0, 11, 40)]
    lens = [p for p in circle_pts(-5, 0, 11, 80) if math.hypot(p[0] - 5, p[1]) <= 11.01]
    lens2 = [p for p in circle_pts(5, 0, 11, 80) if math.hypot(p[0] + 5, p[1]) <= 11.01]
    sc.line(e1, GUIDE, 2.2, dash='3 3')
    sc.line(e2, GUIDE, 2.2, dash='3 3')
    lp = sorted(lens + lens2, key=lambda q: math.atan2(q[1], q[0]))
    sc.poly([P(x, y, 0) for x, y in lp], A2, INK, OW)


@r('mirror')
def _mirror(sc):
    scene3d(sc, [box(-16, -8, 0, -4, 8, 12, PASSIVE), box(4, -8, 0, 16, 8, 12, ACTIVE)])
    sc.path([P(0, -14, -2), P(0, 14, -2), P(0, 14, 18), P(0, -14, 18)], fill=None, stroke=GUIDE, w=2.2, dash='4 3')


@r('pattern', 'pattern_rect')
def _pattern(sc):
    sol = []
    for i in range(3):
        for j in range(2):
            sol.append(box(-16 + i * 12, -10 + j * 12, 0, -9 + i * 12, -3 + j * 12, 7, ACTIVE if (i, j) != (0, 0) else PASSIVE))
    scene3d(sc, sol)


@r('pattern_circ', 'pattern_center')
def _pattern_circ(sc):
    sol = [cyl(0, 0, 0, 3, 3, PASSIVE)]
    for k in range(6):
        t = 2 * math.pi * k / 6
        sol.append(cyl(13 * math.cos(t), 13 * math.sin(t), 0, 4, 7, ACTIVE if k else PASSIVE))
    scene3d(sc, sol)


@r('pattern_path')
def _pattern_path(sc):
    pts = [(-18 + i * 3, 10 * math.sin(i / 3.5)) for i in range(13)]
    sc.line([P(x, y, 0) for x, y in pts], GUIDE, 2.2, dash='3 3')
    scene3d(sc, [cyl(x, y, 0, 3.5, 6, ACTIVE if i else PASSIVE) for i, (x, y) in enumerate(pts[::4])])


@r('pattern_flip')
def _pattern_flip(sc):
    _pattern(sc)
    badge(sc, 'flip')


@r('move')
def _move(sc):
    scene3d(sc, [box(-14, -14, 0, -2, -2, 10, (P1, P1, P1), edge=GUIDE), box(2, 2, 0, 14, 14, 10, ACTIVE)])
    arrow(sc, P(-4, -4, 12), P(6, 6, 12), A3, SW)


@r('copy')
def _copy(sc):
    scene3d(sc, [box(-14, -14, 0, -2, -2, 10, PASSIVE), box(2, 2, 0, 14, 14, 10, ACTIVE)])


@r('paste')
def _paste(sc):
    sc.poly(rrect_pts(-14, -16, 10, 16, 2.5), P2)
    sc.poly(rrect_pts(-8, -19, 4, -13, 2), P1)
    sc.poly(rrect_pts(-2, -6, 18, 20, 2), A1, INK)
    for y in (0, 6, 12):
        sc.line([(3, y), (13, y)], A3, 3)


@r('delete', 'delete_face', 'eraser')
def _delete(sc):
    if sc.name == 'eraser':
        sc.poly([(-16, 6), (2, -12), (16, 2), (-2, 20)], P1)
        sc.poly([(-16, 6), (-7, -3), (7, 11), (-2, 20)], A2)
        return
    scene3d(sc, [box(-12, -10, 0, 12, 10, 14, PASSIVE)])
    if sc.name == 'delete_face':
        sc.path([P(-12, 10, 0), P(-12, 10, 14), P(12, 10, 14), P(12, 10, 0)], fill=A1, stroke=INK, w=OW)
    badge(sc, 'cross', A2)


@r('replace_face')
def _replace_face(sc):
    scene3d(sc, [box(-12, -10, 0, 12, 10, 12, PASSIVE)])
    t = [P(-12, -10, 12), P(12, -10, 12), P(12, 10, 12), P(-12, 10, 12)]
    sc.path([P(-14, -12, 18), P(14, -12, 18), P(14, 12, 14), P(-14, 12, 14)], fill=A1, stroke=A3, w=OW)
    badge(sc, 'flip')


@r('morph')
def _morph(sc):
    o = [(x, 10 * math.sin(x / 9)) for x in range(-16, 17, 2)]
    pts = [P(x, y - 10, 0) for x, y in o] + [P(x, y + 10, 0) for x, y in reversed(o)]
    sc.poly(pts, A1, INK)
    for i in range(0, len(o), 4):
        x, y = o[i]
        sc.line([P(x, y - 10, 0), P(x, y + 10, 0)], A3, 2)
    sc.point(*P(0, 10, 0))


@r('emboss', 'decal', 'text')
def _emboss(sc):
    scene3d(sc, [box(-14, -12, 0, 14, 12, 6, PASSIVE)])
    if sc.name == 'decal':
        sc.path([P(x, y, 6) for x, y in rrect_pts(-8, -7, 8, 7, 1)], fill=A2, stroke=INK, w=OW)
        sc.line([P(-6, 0, 6), P(0, -5, 6), P(6, 3, 6)], GAP, 2.6)
        return
    # a raised "T"
    T = [(-7, -6), (7, -6), (7, -2), (2, -2), (2, 8), (-2, 8), (-2, -2), (-7, -2)]
    scene3d(sc, [Solid([T], 6, 10, ACTIVE)])


@r('snap_fit')
def _snap_fit(sc):
    prof = [(0, 0), (4, 0), (4, 14), (8, 16), (4, 20), (0, 20)]
    scene3d(sc, [box(-14, -8, 0, 14, 8, 4, PASSIVE), Solid([prof], -6, 6, ACTIVE, frame=frame_y((-2, 0, 4)))])


@r('press_in_hardware')
def _pih(sc):
    scene3d(sc, [Solid([rrect_pts(-14, -12, 14, 12, 0), circle_pts(0, 0, 5, 30)[:-1]], 0, 6, PASSIVE),
                 cyl(0, 0, 6, 7, 3, ACTIVE, hole=3), cyl(0, 0, -2, 5, 8, ACTIVE, hole=3)])


@r('finger_joint', 'tab_slot')
def _finger(sc):
    plate = [(-16, 0), (-10, 0), (-10, 4), (-4, 4), (-4, 0), (2, 0), (2, 4), (8, 4), (8, 0), (16, 0), (16, -14), (-16, -14)]
    scene3d(sc, [Solid([plate], 0, 3, PASSIVE, frame=((0, 0, 0), (1, 0, 0), (0, 0, 1), (0, -1, 0))),
                 box(-10, -3, 0, -4, 0, 18, ACTIVE), box(2, -3, 0, 8, 0, 18, ACTIVE), box(-16, -3, 4, 16, 0, 18, ACTIVE)])


@r('dogbone')
def _dogbone(sc):
    o = [(-14, -12), (14, -12), (14, 12), (-14, 12)]
    inner = [(-6, -6), (6, -6), (6, 6), (-6, 6)]
    scene3d(sc, [Solid([o, inner], 0, 8, PASSIVE)] + [cyl(x, y, 0.1, 2.4, 8, ACTIVE) for x, y in ((-6, -6), (6, -6), (6, 6), (-6, 6))])


@r('lip')
def _lip(sc):
    scene3d(sc, [Solid([rrect_pts(-14, -11, 14, 11, 0), rrect_pts(-11, -8, 11, 8, 0)], 0, 12, PASSIVE),
                 Solid([rrect_pts(-12.5, -9.5, 12.5, 9.5, 0), rrect_pts(-11, -8, 11, 8, 0)], 12, 16, ACTIVE)])


@r('end_cap', 'end_cap_inward', 'end_cap_outward', 'end_plate')
def _end_cap(sc):
    sq = rrect_pts(-6, -6, 6, 6, 0)
    inner = rrect_pts(-4.5, -4.5, 4.5, 4.5, 0)
    z = {'end_cap_inward': 18, 'end_cap_outward': 22}.get(sc.name, 22)
    scene3d(sc, [Solid([sq, inner], -14, 18, PASSIVE, frame=frame_x((0, 0, 8))),
                 Solid([rrect_pts(-7.5, -7.5, 7.5, 7.5, 0) if sc.name == 'end_plate' else sq], 18 if sc.name != 'end_cap_inward' else 15, z if sc.name != 'end_cap_inward' else 18, ACTIVE, frame=frame_x((0, 0, 8)))])


@r('body')
def _body(sc):
    scene3d(sc, [box(-12, -10, 0, 12, 10, 8, ACTIVE), cyl(4, 0, 8, 6, 8, ACTIVE)])


@r('bounding_solid')
def _bounding(sc):
    scene3d(sc, [cyl(0, 0, 0, 8, 16, PASSIVE)])
    b = [P(-12, -12, 20), P(12, -12, 20), P(12, 12, 20), P(-12, 12, 20)]
    for e in ([P(-12, -12, 0), P(12, -12, 0), P(12, 12, 0), P(-12, 12, 0)], b):
        sc.line(e + [e[0]], A3, 2.4, dash='4 3')
    for x, y in ((12, -12), (12, 12), (-12, 12)):
        sc.line([P(x, y, 0), P(x, y, 20)], A3, 2.4, dash='4 3')


@r('mesh_body', 'insert_mesh', 'mesh_reduce')
def _mesh(sc):
    n = 4 if sc.name != 'mesh_reduce' else 2
    g = [[P(-14 + 28 * i / n, -14 + 28 * j / n, 6 * math.sin(i * 1.3 + j)) for j in range(n + 1)] for i in range(n + 1)]
    for i in range(n):
        for j in range(n):
            a, b, c, d = g[i][j], g[i + 1][j], g[i + 1][j + 1], g[i][j + 1]
            sc.path([a, b, c], fill=A1 if (i + j) % 2 else A2, stroke=INK, w=1.8)
            sc.path([a, c, d], fill=A2 if (i + j) % 2 else A1, stroke=INK, w=1.8)
    if sc.name == 'insert_mesh':
        badge(sc, 'plus')


@r('component')
def _component(sc):
    scene3d(sc, [box(-14, -12, 0, 14, 12, 6, PASSIVE), box(-8, -6, 6, 6, 6, 16, ACTIVE)])


@r('rigid_group', 'feature_group', 'c_group')
def _group(sc):
    scene3d(sc, [box(-14, -6, 0, -4, 4, 10, ACTIVE), cyl(8, -2, 0, 6, 10, ACTIVE)])
    b = [P(-18, -10, -2), P(16, -10, -2), P(16, 10, -2), P(-18, 10, -2)]
    sc.line(b + [b[0]], A3, 2.4, dash='4 3')
    if sc.name == 'rigid_group':
        badge(sc, 'lock')


@r('explode')
def _explode(sc):
    scene3d(sc, [box(-12, -10, 0, 12, 10, 5, PASSIVE), box(-12, -10, 12, 12, 10, 17, ACTIVE), box(-12, -10, 24, 12, 10, 29, ACTIVE)])
    for x, y in ((-12, 10), (12, 10)):
        sc.line([P(x, y, 6), P(x, y, 11)], GUIDE, 2.2, dash='2 3')


@r('interference', 'collision_auto')
def _interference(sc):
    scene3d(sc, [box(-14, -8, 0, 4, 8, 12, PASSIVE), box(-2, -6, 4, 14, 10, 16, PASSIVE)])
    sc.path([P(-2, -6, 12), P(4, -6, 12), P(4, 8, 12), P(-2, 8, 12)], fill=O2, stroke=INK, w=OW)
    if sc.name == 'collision_auto':
        badge(sc, 'bolt', O2)


@r('contact_sets', 'contact_new', 'contact_all', 'contact_off')
def _contact(sc):
    scene3d(sc, [box(-14, -10, 0, 14, 10, 6, PASSIVE), box(-6, -6, 6, 8, 6, 14, PASSIVE)])
    sc.path([P(-6, -6, 6.1), P(8, -6, 6.1), P(8, 6, 6.1), P(-6, 6, 6.1)], fill=None, stroke=A3, w=SW)
    k = {'contact_new': 'plus', 'contact_all': 'check', 'contact_off': 'cross'}.get(sc.name)
    if k:
        badge(sc, k)


@r('joint', 'joint_origin', 'motion_link', 'drive')
def _joint(sc):
    scene3d(sc, [box(-16, -6, 0, 0, 6, 6, PASSIVE), Solid([rrect_pts(-3, -3, 20, 3, 3)], 6, 10, ACTIVE, frame=None), cyl(0, 0, 0, 4, 12, PASSIVE)])
    if sc.name in ('joint', 'motion_link', 'drive'):
        c = P(0, 0, 14)
        arc_arrow(sc, c[0], c[1], 10, 200, 390, A3, SW, ry=4.5)
    if sc.name == 'joint_origin':
        badge(sc, 'dot')
    if sc.name == 'drive':
        badge(sc, 'play')


@r('center_of_mass')
def _com(sc):
    scene3d(sc, [box(-12, -10, 0, 12, 10, 14, (P1, P1, P1), edge=GUIDE)])
    c = P(0, 0, 7)
    sc.ring(c[0], c[1], 6, INK, OW, fill=GAP)
    sc.path([c, (c[0] + 6, c[1]), *circle_pts(c[0], c[1], 6, 8, 0, math.pi / 2)[1:], c], fill=INK)
    sc.path([c, (c[0] - 6, c[1]), *circle_pts(c[0], c[1], 6, 8, math.pi, 1.5 * math.pi)[1:], c], fill=INK)


@r('measure')
def _measure(sc):
    scene3d(sc, [box(-14, -6, 0, 14, 6, 6, PASSIVE)])
    a, b = P(-14, 6, 10), P(14, 6, 10)
    arrow(sc, a, b, A3, SW, 6, both=True)
    for p in (P(-14, 6, 6), P(14, 6, 6)):
        sc.line([p, (p[0], p[1] - 9)], A3, 2.2)


@r('inspect')
def _inspect(sc):
    scene3d(sc, [box(-14, -10, 0, 14, 10, 10, PASSIVE)])
    c = P(-2, -2, 18)
    sc.ring(c[0], c[1], 8, INK, OW, fill=A1)
    sc.line([(c[0] + 6, c[1] + 6), (c[0] + 13, c[1] + 13)], INK, 5)


@r('section', 'silhouette')
def _section(sc):
    scene3d(sc, [Solid([rrect_pts(-14, -12, 0, 12, 0), circle_pts(-7, 0, 4, 24)[:-1]], 0, 16, PASSIVE)])
    sc.path([P(0, -12, 0), P(0, 12, 0), P(0, 12, 16), P(0, -12, 16)], fill=A2, stroke=INK, w=OW)
    if sc.name == 'silhouette':
        sc.line([P(0, -12, 16), P(0, 12, 16)], A3, SW)


@r('zebra', 'curvature_map', 'iso_analysis', 'draft_analysis', 'overhang_analysis', 'curvature_comb', 'edge_continuity', 'min_radius',
   'iso_curve')
def _analysis(sc):
    n = sc.name
    o = [(x, 0) for x in range(-16, 17, 2)]
    surf = lambda x, y: 7 * math.exp(-((x / 12) ** 2 + (y / 12) ** 2))
    grid = [[P(x, y, surf(x, y)) for y in range(-14, 15, 4)] for x in range(-16, 17, 4)]
    cols = {'zebra': [P1, P3], 'curvature_map': [A1, A2, A3, O2], 'iso_analysis': [A1, A2], 'draft_analysis': [A2, O2],
            'overhang_analysis': [P1, O2], 'curvature_comb': [P1], 'edge_continuity': [P1], 'min_radius': [P1], 'iso_curve': [P1]}[n]
    for i in range(len(grid) - 1):
        for j in range(len(grid[0]) - 1):
            c = cols[(i + j) % len(cols)] if n not in ('curvature_map',) else cols[min(len(cols) - 1, int((abs(i - 3.5) + abs(j - 3)) / 2))]
            if n == 'zebra':
                c = cols[i % 2]
            sc.path([grid[i][j], grid[i + 1][j], grid[i + 1][j + 1], grid[i][j + 1]], fill=c)
    edge = [grid[0][0], grid[-1][0], grid[-1][-1], grid[0][-1]]
    out = [g[0] for g in grid] + [grid[-1][j] for j in range(len(grid[0]))] + [g[-1] for g in reversed(grid)] + [grid[0][j] for j in reversed(range(len(grid[0])))]
    sc.line(out + [out[0]], INK, OW)
    if n == 'curvature_comb':
        for x in range(-16, 17, 3):
            p = P(x, 0, surf(x, 0))
            k = 6 * math.exp(-(x / 10) ** 2)
            sc.line([p, (p[0], p[1] - k - 2)], A3, 2)
        sc.line([P(x, 0, surf(x, 0)) for x in range(-16, 17, 2)], A3, SW)
    if n == 'iso_curve':
        for y in (-6, 0, 6):
            sc.line([P(x, y, surf(x, y)) for x in range(-16, 17, 2)], A3, 2.6)
    if n == 'edge_continuity':
        sc.line([P(-16, y, surf(-16, y)) for y in range(-14, 15, 2)], A3, SW)
        badge(sc, 'check')
    if n == 'min_radius':
        c = P(0, 0, 7)
        sc.ring(c[0], c[1] - 4, 5, A3, 2.6)


@r('compare')
def _compare(sc):
    scene3d(sc, [box(-14, -10, 0, 4, 8, 12, PASSIVE), box(-6, -4, 0, 14, 12, 8, (A1, A1, A1), edge=A3)])


@r('reach')
def _reach(sc):
    c = P(0, 0, 0)
    sc.path([P(x, y, 0) for x, y in circle_pts(0, 0, 18, 48)[:-1]], fill=A1, stroke=A3, w=2.4, dash='4 3')
    scene3d(sc, [cyl(0, 0, 0, 4, 6, PASSIVE), Solid([rrect_pts(-2, -2, 14, 2, 2)], 6, 9, ACTIVE)])


@r('wedge_cut')
def _unused(sc):
    _box(sc)
