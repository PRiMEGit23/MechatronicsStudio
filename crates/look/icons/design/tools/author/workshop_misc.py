"""Workshop icons: documents and utilities, sheet metal, frames, surfaces, plastic parts, assembly
constraints, status, timeline and the workspace marks."""
import math

from workshop import (A1, A2, A3, ACTIVE, CUR, GAP, GUIDE, INK, O1, O2, O3, OW, P1, P2, P3, PASSIVE, SW, Y1, Y2, Y3, P, Solid, arc_arrow, arrow,
                      badge, box, circle_pts, cone, convex_hull, cyl, ellipse3, frame_x, frame_y, prism, rrect_pts, scene3d, sphere)

R = {}


def r(*names):
    def deco(fn):
        for n in names:
            R[n] = fn
        return fn
    return deco


def sheet(sc, fill=P1, x0=-16, y0=-22, x1=16, y1=22, fold=8):
    sc.path([(x0, y0), (x1 - fold, y0), (x1, y0 + fold), (x1, y1), (x0, y1)], fill=fill, stroke=INK, w=OW)
    sc.path([(x1 - fold, y0), (x1 - fold, y0 + fold), (x1, y0 + fold)], fill=P2, stroke=INK, w=OW)


def lines(sc, x0, x1, ys, c=P3, w=3):
    for y in ys:
        sc.line([(x0, y), (x1, y)], c, w)


# ---------------------------------------------------------------- documents and utilities
@r('new')
def _new(sc):
    sheet(sc)
    badge(sc, 'plus')


@r('open')
def _open(sc):
    sc.path([(-22, -14), (-8, -14), (-4, -9), (18, -9), (18, 16), (-22, 16)], fill=P2, stroke=INK, w=OW)
    sc.path([(-16, -2), (24, -2), (18, 16), (-22, 16)], fill=A1, stroke=INK, w=OW)


@r('folder')
def _folder(sc):
    if sc.family == 'flat':
        from workshop_flat import _folder as f
        return f(sc)
    sc.path([(-22, -14), (-8, -14), (-4, -9), (22, -9), (22, 16), (-22, 16)], fill=A2, stroke=INK, w=OW)
    sc.path([(-22, -4), (22, -4), (22, 16), (-22, 16)], fill=A1, stroke=INK, w=OW)


@r('import', 'export', 'library', 'list', 'params', 'configuration_table', 'graph', 'filter', 'rename', 'edit', 'reorder', 'checkpoint',
   'rollback', 'restore', 'revert', 'update', 'compute', 'dots', 'chain', 'canvas', 'placeholder', 'activate', 'accessibility', 'agent_chat',
   'as_built', 'colored_components', 'print_face', 'select', 'align', 'break', 'path')
def _utility(sc):
    n = sc.name
    if n in ('import', 'export'):
        sheet(sc)
        if n == 'import':
            arrow(sc, (-26, 0), (4, 0), A3, SW, 8)
        else:
            arrow(sc, (-4, 0), (26, 0), A3, SW, 8)
        return
    if n == 'library':
        for i, (h, c) in enumerate(((40, P2), (34, A2), (40, P3), (30, P1))):
            x = -20 + i * 10
            sc.path(rrect_pts(x, 20 - h, x + 8, 20, 1), fill=c, stroke=INK, w=OW)
        sc.line([(-22, 21), (22, 21)], INK, OW)
        return
    if n == 'list':
        sheet(sc)
        for y in (-8, 0, 8):
            sc.dot(-9, y, 2, A3)
            sc.line([(-4, y), (9, y)], P3, 3)
        return
    if n in ('params', 'configuration_table'):
        sc.path(rrect_pts(-22, -18, 22, 18, 2), fill=P1, stroke=INK, w=OW)
        sc.line([(-22, -8), (22, -8)], INK, OW)
        sc.line([(-6, -18), (-6, 18)], INK, OW)
        sc.path([(-6, -8), (22, -8), (22, 2), (-6, 2)], fill=A1)
        lines(sc, 0, 16, (-3, 8), A3, 3)
        if n == 'params':
            sc.line([(-17, -13), (-11, -13)], INK, 2.2)
        return
    if n == 'graph':
        sc.line([(-20, -20), (-20, 20), (22, 20)], INK, OW)
        sc.line([(-16, 12), (-6, -2), (4, 6), (18, -16)], A3, SW)
        return
    if n == 'filter':
        sc.path([(-20, -18), (20, -18), (4, 2), (4, 18), (-4, 14), (-4, 2)], fill=A1, stroke=INK, w=OW)
        return
    if n in ('rename', 'edit'):
        sc.path(rrect_pts(-22, -10, 22, 10, 2), fill=P1, stroke=INK, w=OW)
        if n == 'rename':
            sc.line([(-14, 0), (6, 0)], P3, 3)
            sc.line([(12, -15), (12, 15)], A3, 3)
        else:
            sc.path([(-8, 14), (14, -8), (19, -3), (-3, 19), (-10, 21)], fill=A2, stroke=INK, w=OW)
        return
    if n == 'reorder':
        for i, y in enumerate((-14, 0, 14)):
            sc.path(rrect_pts(-14, y - 5, 10, y + 5, 2), fill=A2 if i == 1 else P1, stroke=INK, w=OW)
        arrow(sc, (18, 10), (18, -12), A3, 3.4, 6)
        return
    if n in ('checkpoint', 'rollback', 'restore', 'revert', 'update'):
        sc.line([(-22, 0), (22, 0)], P3, 3)
        for x in (-14, 0, 14):
            sc.dot(x, 0, 4, P2)
        if n == 'checkpoint':
            sc.path([(0, -22), (0, -2)], stroke=INK, w=OW, closed=False)
            sc.path([(0, -22), (14, -17), (0, -12)], fill=A2, stroke=INK, w=2)
            sc.dot(0, 0, 5, A3)
        elif n == 'rollback':
            sc.dot(-14, 0, 5, A3)
            arc_arrow(sc, 0, 0, 14, -20, -160, A3, 3.4, 6)
        elif n in ('restore', 'revert'):
            arc_arrow(sc, 0, 4, 14, 0, -200, A3, SW, 7)
        else:
            arc_arrow(sc, 0, 4, 14, 180, 380, A3, SW, 7)
        return
    if n == 'compute':
        sc.path(rrect_pts(-18, -18, 18, 18, 3), fill=P2, stroke=INK, w=OW)
        sc.path(rrect_pts(-9, -9, 9, 9, 2), fill=A2, stroke=INK, w=OW)
        for v in (-8, 0, 8):
            for a, b in (((v, -18), (v, -24)), ((v, 18), (v, 24)), ((-18, v), (-24, v)), ((18, v), (24, v))):
                sc.line([a, b], INK, 2.4)
        return
    if n == 'dots':
        for x in (-14, 0, 14):
            sc.dot(x, 0, 4.5, A3)
        return
    if n == 'chain':
        for i in range(3):
            x = -16 + i * 14
            sc.path(rrect_pts(x - 8, -6, x + 8, 6, 6), fill=None, stroke=A3 if i == 1 else INK, w=3.4)
        return
    if n == 'canvas':
        sc.path([(-20, -16), (20, -16), (20, 14), (-20, 14)], fill=P1, stroke=INK, w=OW)
        sc.path([(-20, 14), (-6, 0), (4, 8), (10, 2), (20, 12), (20, 14)], fill=A2)
        sc.dot(10, -6, 3.5, A3)
        return
    if n == 'placeholder':
        sc.path(rrect_pts(-18, -18, 18, 18, 3), fill=None, stroke=GUIDE, w=2.4, dash='4 3')
        return
    if n == 'activate':
        scene3d(sc, [box(-12, -10, 0, 12, 10, 10, ACTIVE)])
        badge(sc, 'check')
        return
    if n == 'accessibility':
        sc.ring(0, 0, 20, INK, OW, fill=P1)
        sc.dot(0, -10, 3.5, A3)
        sc.line([(-11, -3), (0, -1), (11, -3)], A3, 3.4)
        sc.line([(0, -1), (0, 6), (-6, 15)], A3, 3.4)
        sc.line([(0, 6), (6, 15)], A3, 3.4)
        return
    if n == 'agent_chat':
        sc.path(rrect_pts(-20, -16, 20, 8, 6), fill=A1, stroke=INK, w=OW)
        sc.path([(-8, 8), (-12, 18), (2, 8)], fill=A1, stroke=INK, w=OW)
        for x in (-8, 0, 8):
            sc.dot(x, -4, 2.6, A3)
        return
    if n in ('as_built', 'colored_components'):
        scene3d(sc, [box(-14, -10, 0, 0, 4, 10, ACTIVE if n == 'colored_components' else PASSIVE),
                     box(2, -2, 0, 14, 10, 14, (O1, O2, O3) if n == 'colored_components' else ACTIVE)])
        if n == 'as_built':
            badge(sc, 'check')
        return
    if n == 'print_face':
        scene3d(sc, [box(-16, -14, 0, 16, 14, 2, PASSIVE), box(-8, -6, 2, 8, 6, 14, ACTIVE)])
        sc.path([P(-8, -6, 2.1), P(8, -6, 2.1), P(8, 6, 2.1), P(-8, 6, 2.1)], fill=None, stroke=A3, w=SW)
        return
    if n == 'select':
        sc.path([(-12, -20), (-12, 14), (-4, 6), (2, 20), (8, 17), (2, 4), (12, 4)], fill=GAP, stroke=INK, w=3)
        return
    if n == 'align':
        sc.line([(-20, -20), (-20, 20)], A3, SW)
        sc.path(rrect_pts(-16, -14, 16, -4, 2), fill=P2, stroke=INK, w=OW)
        sc.path(rrect_pts(-16, 4, 6, 14, 2), fill=P1, stroke=INK, w=OW)
        return
    if n == 'break':
        sc.line([(-22, 4), (-4, 4)], A3, SW)
        sc.line([(4, -4), (22, -4)], A3, SW)
        sc.line([(-6, -12), (0, 0), (6, 12)], GUIDE, 2.2, dash='3 3')
        return
    if n == 'path':
        sc.line([(-20, 14), (-8, -6), (8, 6), (20, -14)], A3, SW)
        for p in ((-20, 14), (20, -14)):
            sc.point(*p)


@r('material', 'appearance', 'environment_map', 'camera', 'capture', 'cam')
def _look(sc):
    n = sc.name
    if n == 'material':
        sphere(sc, 0, 0, 0, 16, PASSIVE)
        badge(sc, 'dot', A2)
        return
    if n == 'appearance':
        sphere(sc, 0, 0, 0, 16, ACTIVE)
        return
    if n == 'environment_map':
        sc.path(circle_pts(0, 0, 20, 48)[:-1], fill=A1, stroke=INK, w=OW)
        sc.path(circle_pts(0, 0, 20, 24, 0, math.pi)[:-1] + [(-20, 0)], fill=P2)
        sc.ring(0, 0, 20, INK, OW)
        sc.line(circle_pts(0, 0, 20, 30, ry=6), INK, 2)
        return
    if n in ('camera', 'capture'):
        sc.path(rrect_pts(-22, -12, 22, 16, 4), fill=P2, stroke=INK, w=OW)
        sc.path([(-8, -12), (-4, -18), (6, -18), (10, -12)], fill=P2, stroke=INK, w=OW)
        sc.ring(0, 2, 9, INK, OW, fill=A2)
        sc.dot(0, 2, 4, A1)
        if n == 'capture':
            badge(sc, 'dot')
        return
    # CAM: a cutter over a stock with a toolpath
    scene3d(sc, [box(-16, -12, 0, 16, 12, 6, PASSIVE)])
    sc.line([P(-12, -8, 6.2), P(12, -8, 6.2), P(12, 0, 6.2), P(-12, 0, 6.2), P(-12, 8, 6.2), P(12, 8, 6.2)], A3, 2.6)
    scene3d(sc, [cyl(12, 8, 7, 3, 16, ACTIVE)])


# ---------------------------------------------------------------- sheet metal
def bent(sc, flange_h=14, tones=ACTIVE, base_tones=PASSIVE):
    scene3d(sc, [box(-14, -12, 0, 14, 12, 2, base_tones), box(10, -12, 2, 14, 12, flange_h, tones)])


@r('sheet', 'flange', 'hem', 'jog', 'fold', 'unfold', 'refold', 'flat', 'bendtable', 'convert_sheet', 'path_flange', 'perforate', 'corner_join',
   'sheet_corner_butt', 'sheet_corner_overlap', 'sheet_corner_overlap_flipped', 'sheet_rules', 'sheet_tab')
def _sheet_metal(sc):
    n = sc.name
    if n == 'sheet':
        scene3d(sc, [box(-16, -12, 0, 16, 12, 2.4, ACTIVE)])
    elif n == 'flange':
        bent(sc)
    elif n == 'hem':
        scene3d(sc, [box(-14, -12, 0, 14, 12, 2, PASSIVE), box(-14, -12, 4, 6, 12, 6, ACTIVE)])
        sc.path([P(14, 12, 0), P(14, 12, 2), P(14, 12, 6), P(14, 12, 4)], fill=A3)
        sc.line([P(14, 12, 2), P(16, 12, 3), P(14, 12, 4)], INK, OW)
    elif n == 'jog':
        scene3d(sc, [box(-16, -12, 0, -2, 12, 2, PASSIVE), box(-2, -12, 0, 1, 12, 8, ACTIVE), box(1, -12, 6, 16, 12, 8, ACTIVE)])
    elif n in ('fold', 'refold'):
        scene3d(sc, [box(-14, -12, 0, 0, 12, 2, PASSIVE),
                     Solid([[(0, 0), (16, 0), (16, 2), (0, 2)]], -12, 12, ACTIVE, frame=((0, 0, 0), (0.6, 0, 0.8), (-0.8, 0, 0.6), (0, 1, 0)))])
        c = P(0, 14, 6)
        arc_arrow(sc, c[0], c[1], 8, 120, -20, A3, 3.4, 6)
    elif n in ('unfold', 'flat', 'convert_sheet'):
        scene3d(sc, [box(-16, -12, 0, 0, 12, 2, PASSIVE), box(0, -12, 0, 16, 12, 2, ACTIVE)])
        sc.line([P(0, -12, 2.1), P(0, 12, 2.1)], A3, 2.4, dash='4 3')
        if n == 'convert_sheet':
            badge(sc, 'flip')
    elif n == 'bendtable':
        sc.path(rrect_pts(-20, -18, 20, 18, 2), fill=P1, stroke=INK, w=OW)
        for y in (-6, 6):
            sc.line([(-20, y), (20, y)], INK, 2)
        sc.line([(-4, -18), (-4, 18)], INK, 2)
        sc.line([(-17, -12), (-11, -12), (-8, -15)], A3, 2.6)
    elif n == 'path_flange':
        pts = [(-14, -10), (8, -10), (14, -2), (14, 12)]
        for a, b in zip(pts, pts[1:]):
            pass
        scene3d(sc, [box(-16, -12, 0, 16, 12, 2, PASSIVE)] + [Solid([[(0, 0), (1, 0), (1, 10), (0, 10)]], 0, 1, ACTIVE,
                                                                       frame=((a[0], a[1], 2), (0, 0, 0), (0, 0, 0), (0, 0, 0))) for a, b in []])
        sc.path([P(-14, 12, 2), P(14, 12, 2), P(14, 12, 12), P(-14, 12, 12)], fill=A2, stroke=INK, w=OW)
        sc.path([P(14, 12, 2), P(14, -12, 2), P(14, -12, 12), P(14, 12, 12)], fill=A3, stroke=INK, w=OW)
    elif n == 'perforate':
        scene3d(sc, [Solid([rrect_pts(-16, -12, 16, 12, 0)] + [circle_pts(x, y, 2.6, 16)[:-1] for x in (-9, 0, 9) for y in (-5, 5)], 0, 2.4, PASSIVE)])
    elif n in ('corner_join', 'sheet_corner_butt', 'sheet_corner_overlap', 'sheet_corner_overlap_flipped'):
        scene3d(sc, [box(-14, -14, 0, 14, 14, 2, PASSIVE), box(11, -14, 2, 14, 14, 14, ACTIVE),
                     box(-14, 11 if n != 'sheet_corner_overlap_flipped' else 11, 2, 11 if n == 'sheet_corner_butt' else 14, 14, 14, ACTIVE)])
    elif n == 'sheet_rules':
        scene3d(sc, [box(-16, -12, 0, 16, 12, 2.4, PASSIVE)])
        badge(sc, 'gear')
    elif n == 'sheet_tab':
        scene3d(sc, [box(-16, -12, 0, 8, 12, 2.4, PASSIVE), box(8, -5, 0, 16, 5, 2.4, ACTIVE)])


# ---------------------------------------------------------------- frames (structural members)
def tube(x0, y0, z0, x1, y1, z1, tones):
    return box(x0, y0, z0, x1, y1, z1, tones)


@r('frame_member', 'frame_trim', 'frame_cope', 'frame_plate', 'rotate_member')
def _frame(sc):
    n = sc.name
    sq = rrect_pts(-4, -4, 4, 4, 0)
    inner = rrect_pts(-2.6, -2.6, 2.6, 2.6, 0)
    if n == 'frame_member':
        scene3d(sc, [Solid([sq, inner], -18, 18, ACTIVE, frame=frame_x((0, 0, 4)))])
    elif n == 'frame_trim':
        scene3d(sc, [Solid([sq, inner], -18, 4, ACTIVE, frame=frame_x((0, 0, 4))), Solid([sq, inner], -14, 14, PASSIVE, frame=frame_y((8, 0, 4)))])
    elif n == 'frame_cope':
        scene3d(sc, [Solid([sq, inner], -14, 14, PASSIVE, frame=frame_y((0, 0, 4))),
                     Solid([circle_pts(0, 0, 4, 28)[:-1]], 4, 20, ACTIVE, frame=frame_x((0, 0, 4)))])
    elif n == 'frame_plate':
        scene3d(sc, [Solid([sq, inner], 0, 24, PASSIVE), box(-9, -9, 24, 9, 9, 26.5, ACTIVE)])
    else:
        scene3d(sc, [Solid([[(-6, -4), (6, -4), (6, -2), (1, -2), (1, 2), (6, 2), (6, 4), (-6, 4), (-6, 2), (-1, 2), (-1, -2), (-6, -2)]], -16, 16,
                           ACTIVE, frame=frame_x((0, 0, 6)))])
        c = P(18, 0, 6)
        arc_arrow(sc, c[0], c[1], 9, 200, 470, A3, 3.4, 6, ry=9)


# ---------------------------------------------------------------- surfaces (orange accent via the palette)
def patch(sc, f=lambda x, y: 0, tones=ACTIVE, n=8, xs=(-16, 16), ys=(-12, 12)):
    gx = [xs[0] + (xs[1] - xs[0]) * i / n for i in range(n + 1)]
    gy = [ys[0] + (ys[1] - ys[0]) * j / n for j in range(n + 1)]
    out = [P(x, ys[0], f(x, ys[0])) for x in gx] + [P(xs[1], y, f(xs[1], y)) for y in gy] + \
          [P(x, ys[1], f(x, ys[1])) for x in reversed(gx)] + [P(xs[0], y, f(xs[0], y)) for y in reversed(gy)]
    sc.path(out, fill=tones[0], stroke=INK, w=OW)
    return out


@r('surface', 'patch', 'ruled', 'boundary', 'boundary_fill', 'blend_surface', 'stitch', 'unstitch', 'loft', 'sweep')
def _surface(sc):
    n = sc.name
    wave = lambda x, y: 4 * math.sin(x / 7) + 3 * math.cos(y / 6)
    if n == 'surface':
        patch(sc, wave)
    elif n == 'patch':
        pts = [P(x, y, 0) for x, y in [(-16, -8), (-4, -14), (14, -10), (16, 6), (2, 14), (-14, 10)]]
        sc.path(pts, fill=A1, stroke=A3, w=SW)
    elif n == 'ruled':
        a = [P(x, -12, 6 * math.sin(x / 6)) for x in range(-16, 17, 2)]
        b = [P(x, 12, 0) for x in range(-16, 17, 2)]
        sc.path(a + list(reversed(b)), fill=A1)
        for i in range(0, len(a), 3):
            sc.line([a[i], b[i]], A3, 1.8)
        sc.line(a, INK, OW)
        sc.line(b, INK, OW)
    elif n in ('boundary', 'boundary_fill'):
        o = patch(sc, wave, (A1, A2, A3) if n == 'boundary' else (A2, A2, A2))
        sc.line(o + [o[0]], A3, SW)
    elif n == 'blend_surface':
        sc.path([P(-16, -12, 0), P(-4, -12, 0), P(-4, 12, 0), P(-16, 12, 0)], fill=P1, stroke=INK, w=OW)
        sc.path([P(4, -12, 6), P(16, -12, 6), P(16, 12, 6), P(4, 12, 6)], fill=P1, stroke=INK, w=OW)
        a = [P(-4 + 8 * t, -12, 6 * (3 * t * t - 2 * t ** 3)) for t in [i / 10 for i in range(11)]]
        b = [P(-4 + 8 * t, 12, 6 * (3 * t * t - 2 * t ** 3)) for t in [i / 10 for i in range(11)]]
        sc.path(a + list(reversed(b)), fill=A2, stroke=INK, w=OW)
    elif n in ('stitch', 'unstitch'):
        g = 0 if n == 'stitch' else 3
        sc.path([P(-16, -12, 0), P(-g, -12, 0), P(-g, 12, 0), P(-16, 12, 0)], fill=A1, stroke=INK, w=OW)
        sc.path([P(g, -12, 0), P(16, -12, 0), P(16, 12, 0), P(g, 12, 0)], fill=A1, stroke=INK, w=OW)
        if n == 'stitch':
            sc.line([P(0, -12, 0), P(0, 12, 0)], A3, SW)
    elif n == 'loft':
        a = [P(x, y, 0) for x, y in rrect_pts(-12, -12, 12, 12, 0)]
        b = [P(x, y, 22) for x, y in circle_pts(0, 0, 8, 40)[:-1]]
        hull = convex_hull(a + b)
        sc.path(hull, fill=A2)
        sc.path(b, fill=A1, stroke=INK, w=OW)
        sc.line(hull + [hull[0]], INK, OW)
        sc.line(a[1:3] + a[3:4], INK, OW)
    else:  # sweep
        pts = [(-16, -10, 0), (0, -10, 0), (12, -4, 6), (16, 8, 14)]
        sc.line([P(*q) for q in pts], GUIDE, 2.2, dash='3 3')
        scene3d(sc, [Solid([circle_pts(0, 0, 4, 24)[:-1]], -16, 0, ACTIVE, frame=frame_x((0, -10, 6)))])
        sc.path([P(0, -14, 6), P(14, -8, 12), P(18, 4, 20), P(18, 12, 12), P(10, 0, 2), P(0, -6, 6)], fill=A2, stroke=INK, w=OW)


# ---------------------------------------------------------------- plastic parts
@r('plastic_assign', 'plastic_rule')
def _plastic(sc):
    scene3d(sc, [Solid([rrect_pts(-14, -12, 14, 12, 4), rrect_pts(-11, -9, 11, 9, 2)], 0, 12, (O1, O2, O3))])
    badge(sc, 'gear' if sc.name == 'plastic_rule' else 'plus')


# ---------------------------------------------------------------- assembly constraints
@r('constraint_mate', 'constraint_flush', 'constraint_insert', 'constraint_angle', 'constraint_distance', 'constraint_tangent',
   'constraint_concentric', 'constraint_point_on_axis')
def _constraint(sc):
    n = sc.name.replace('constraint_', '')
    if n in ('insert', 'concentric', 'point_on_axis'):
        scene3d(sc, [Solid([rrect_pts(-14, -12, 14, 12, 0), circle_pts(0, 0, 5, 30)[:-1]], 0, 6, PASSIVE), cyl(0, 0, 10, 4.5, 14, ACTIVE)])
        sc.line([P(0, 0, -4), P(0, 0, 30)], A3, 2.2, dash='4 3')
        return
    if n == 'tangent':
        scene3d(sc, [box(-16, -12, 0, 16, 12, 4, PASSIVE)])
        scene3d(sc, [Solid([circle_pts(0, 0, 7, 32)[:-1]], -10, 10, ACTIVE, frame=frame_y((0, 0, 11)))])
        return
    z = 10 if n != 'flush' else 0
    scene3d(sc, [box(-16, -12, 0, 0, 12, 8, PASSIVE), box(2 if n == 'flush' else -10, -8, 8 if n != 'flush' else 0, 16, 8,
                                                               16 if n != 'flush' else 8, ACTIVE)])
    if n == 'distance':
        arrow(sc, P(18, 10, 8), P(18, 10, 18), A3, 3, 5, both=True)
    if n == 'angle':
        badge(sc, 'dot')
    if n == 'mate':
        sc.path([P(-10, -8, 8.05), P(0, -8, 8.05), P(0, 8, 8.05), P(-10, 8, 8.05)], fill=None, stroke=A3, w=SW)


# ---------------------------------------------------------------- status and timeline
@r('status_error', 'status_warning', 'status_recovery')
def _status(sc):
    n = sc.name
    if n == 'status_warning':
        sc.path([(0, -20), (22, 18), (-22, 18)], fill=Y2, stroke=INK, w=OW)
        sc.line([(0, -6), (0, 6)], INK, 4.2)
        sc.dot(0, 12, 2.4, INK)
    elif n == 'status_error':
        sc.path(circle_pts(0, 0, 20, 48)[:-1], fill=O2, stroke=INK, w=OW)
        sc.line([(-7, -7), (7, 7)], GAP, 4.2)
        sc.line([(7, -7), (-7, 7)], GAP, 4.2)
    else:
        sc.path(circle_pts(0, 0, 20, 48)[:-1], fill=A1, stroke=INK, w=OW)
        arc_arrow(sc, 0, 0, 11, -40, 250, A3, 3.4, 6)


@r('timeline_1d', 'timeline_2d', 'timeline_play', 'timeline_stop', 'play', 'rest')
def _timeline(sc):
    n = sc.name
    if n in ('play', 'timeline_play'):
        sc.path([(-12, -18), (18, 0), (-12, 18)], fill=A2, stroke=INK, w=OW)
        return
    if n == 'timeline_stop':
        sc.path(rrect_pts(-15, -15, 15, 15, 3), fill=A2, stroke=INK, w=OW)
        return
    if n == 'rest':
        sc.path([(-20, 10), (20, 10)], stroke=INK, w=OW, closed=False)
        sc.path(circle_pts(0, 2, 8, 24)[:-1], fill=A2, stroke=INK, w=OW)
        return
    sc.line([(-22, 6), (22, 6)], INK, OW)
    for x in range(-20, 21, 8):
        sc.line([(x, 6), (x, 10)], INK, 2)
    sc.path(rrect_pts(-16, -8, 2, -1, 2), fill=A2, stroke=INK, w=2.2)
    if n == 'timeline_2d':
        sc.path(rrect_pts(-6, -18, 16, -11, 2), fill=A1, stroke=INK, w=2.2)
    sc.line([(6, -22), (6, 14)], A3, 2.6)


# ---------------------------------------------------------------- workspace marks
@r('ws_design', 'ws_drawing', 'ws_render', 'ws_animate')
def _ws(sc):
    n = sc.name
    if n == 'ws_design':
        scene3d(sc, [box(-14, -12, 0, 14, 12, 8, PASSIVE), box(-14, -12, 8, 2, 2, 20, ACTIVE)])
    elif n == 'ws_drawing':
        sc.path(rrect_pts(-22, -16, 22, 16, 2), fill=P1, stroke=INK, w=OW)
        sc.path(rrect_pts(8, 6, 22, 16, 0), fill=None, stroke=INK, w=2)
        sc.path([(-14, 4), (-14, -8), (-2, -8), (-2, 4)], fill=None, stroke=A3, w=3)
        sc.line([(-14, 9), (-2, 9)], GUIDE, 2)
    elif n == 'ws_render':
        sphere(sc, 0, 0, 0, 15, ACTIVE)
        for a in (210, 240, 270):
            t = math.radians(a)
            sc.line([(22 * math.cos(t), 22 * math.sin(t)), (28 * math.cos(t), 28 * math.sin(t))], A3, 3)
    else:
        scene3d(sc, [box(-16, -6, 0, -4, 6, 10, (P1, P1, P1), edge=GUIDE), box(4, -6, 0, 16, 6, 10, ACTIVE)])
        arrow(sc, P(-2, 0, 14), P(10, 0, 14), A3, SW, 7)
