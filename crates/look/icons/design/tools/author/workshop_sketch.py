"""Workshop icons: sketch geometry, sketch tools, constraints and construction lines (flat)."""
import math

from workshop import A1, A2, A3, GAP, GUIDE, INK, OW, P1, P2, P3, SW, arc_arrow, arrow, badge, circle_pts, rrect_pts

R = {}


def r(*names):
    def deco(fn):
        for n in names:
            R[n] = fn
        return fn
    return deco


def sk(sc, pts, closed=False, fill=None, w=SW, dash=None):
    if closed:
        sc.path(pts, fill=fill, stroke=A3, w=w, dash=dash)
    else:
        sc.line(pts, A3, w, dash=dash)


def guide(sc, pts, dash='4 3'):
    sc.line(pts, GUIDE, 2.2, dash=dash)


def pts(sc, *ps):
    for p in ps:
        sc.point(*p)


def frame(sc):
    """The extent of a sketch icon (keeps sizes consistent between sketch icons)."""
    sc.path([(-24, -24), (24, -24), (24, 24), (-24, 24)], fill=None, stroke=None)


# ---------------------------------------------------------------- lines, arcs, circles
@r('line')
def _line(sc):
    frame(sc)
    sk(sc, [(-18, 14), (18, -14)])
    pts(sc, (-18, 14), (18, -14))


@r('line_mid')
def _line_mid(sc):
    frame(sc)
    sk(sc, [(-18, 14), (18, -14)])
    pts(sc, (0, 0))
    sc.ring(18, -14, 3, A3, 2.2)
    sc.ring(-18, 14, 3, A3, 2.2)


@r('centerline')
def _centerline(sc):
    frame(sc)
    sk(sc, [(-20, 16), (20, -16)], dash='10 4 2 4')


@r('construction', 'construction_line')
def _cl(sc):
    frame(sc)
    sk(sc, [(-22, 16), (22, -16)], dash='6 4')
    pts(sc, (-8, 6), (8, -6))


@r('construction_line_horizontal', 'construction_line_vertical', 'construction_line_angle', 'construction_line_parallel',
   'construction_line_perpendicular', 'construction_line_bisector', 'construction_line_tangent_at', 'construction_line_tangent_external',
   'construction_line_tangent_two')
def _cl_kind(sc):
    frame(sc)
    n = sc.name.replace('construction_line_', '')
    if n == 'horizontal':
        sk(sc, [(-22, 0), (22, 0)], dash='6 4')
        pts(sc, (0, 0))
    elif n == 'vertical':
        sk(sc, [(0, -22), (0, 22)], dash='6 4')
        pts(sc, (0, 0))
    elif n == 'angle':
        guide(sc, [(-20, 14), (22, 14)], None)
        sk(sc, [(-20, 14), (14, -20)], dash='6 4')
        sc.line(circle_pts(-20, 14, 14, 10, -math.pi / 4, 0), A3, 2.4)
    elif n == 'parallel':
        guide(sc, [(-20, 4), (14, -20)], None)
        sk(sc, [(-14, 20), (20, -4)], dash='6 4')
    elif n == 'perpendicular':
        guide(sc, [(-22, 10), (22, 10)], None)
        sk(sc, [(0, 10), (0, -22)], dash='6 4')
        sc.line([(0, 4), (6, 4), (6, 10)], A3, 2.2)
    elif n == 'bisector':
        guide(sc, [(-18, 18), (22, 18)], None)
        guide(sc, [(-18, 18), (22, -22)], None)
        sk(sc, [(-18, 18), (22, -2)], dash='6 4')
    else:
        sc.ring(-6, 4, 10, GUIDE, 2.4)
        if n == 'tangent_two':
            sc.ring(14, 4, 6, GUIDE, 2.4)
            sk(sc, [(-16, -6), (22, -2)], dash='6 4')
        elif n == 'tangent_external':
            pts(sc, (20, -18))
            sk(sc, [(20, -18), (-10, -6.2)], dash='6 4')
        else:
            sk(sc, [(-22, -6), (12, -6)], dash='6 4')
            pts(sc, (-6, -6))


@r('arc3', 'arc_center', 'arc_tangent')
def _arc(sc):
    frame(sc)
    n = sc.name
    if n == 'arc_tangent':
        sk(sc, [(-22, 14), (-4, 14)])
        sk(sc, circle_pts(-4, 0, 14, 24, math.pi / 2, -math.pi / 6))
        pts(sc, (-22, 14), (-4, 14))
        return
    a = circle_pts(0, 8, 18, 30, math.pi * 1.1, math.pi * 1.9)
    sk(sc, a)
    if n == 'arc_center':
        pts(sc, (0, 8), a[0], a[-1])
        guide(sc, [(0, 8), a[0]])
    else:
        pts(sc, a[0], a[15], a[-1])


@r('circle', 'circle2', 'circle3', 'circle_tt', 'circle_ttt')
def _circle(sc):
    frame(sc)
    n = sc.name
    sk(sc, circle_pts(0, 0, 17, 48)[:-1], closed=True, fill=A1)
    if n == 'circle':
        pts(sc, (0, 0), (17, 0))
        guide(sc, [(0, 0), (17, 0)])
    elif n == 'circle2':
        pts(sc, (-17, 0), (17, 0))
        guide(sc, [(-17, 0), (17, 0)])
    elif n == 'circle3':
        pts(sc, (-17, 0), (8.5, -14.7), (8.5, 14.7))
    elif n == 'circle_tt':
        guide(sc, [(-24, 17), (24, 17)], None)
        guide(sc, [(-17, -24), (-17, 24)], None)
    else:
        guide(sc, [(-24, 17), (24, 17)], None)
        guide(sc, [(-17, -24), (-17, 24)], None)
        guide(sc, [(4, -24), (24, -4)], None)


@r('ellipse')
def _ellipse(sc):
    frame(sc)
    sk(sc, circle_pts(0, 0, 21, 48, ry=12)[:-1], closed=True, fill=A1)
    pts(sc, (0, 0), (21, 0), (0, -12))


@r('conic')
def _conic(sc):
    frame(sc)
    a, c, b = (-20, 16), (0, -24), (20, 16)
    q = [((1 - t) ** 2 * a[0] + 2 * (1 - t) * t * c[0] + t * t * b[0], (1 - t) ** 2 * a[1] + 2 * (1 - t) * t * c[1] + t * t * b[1]) for t in
         [i / 24 for i in range(25)]]
    guide(sc, [a, c, b])
    sk(sc, q)
    pts(sc, a, b)


@r('spline', 'spline_cv', 'equation_curve', 'fit_section', 'airfoil')
def _spline(sc):
    frame(sc)
    n = sc.name
    if n == 'airfoil':
        up = [(x, -9 * math.sqrt(max(0, (x + 22) / 44)) * (1 - (x + 22) / 44) * 2.2) for x in range(-22, 23, 2)]
        lo = [(x, 3 * math.sqrt(max(0, (x + 22) / 44)) * (1 - (x + 22) / 44) * 2.2) for x in range(22, -23, -2)]
        sk(sc, up + lo, closed=True, fill=A1)
        return
    if n == 'equation_curve':
        sk(sc, [(x, -14 * math.sin(x / 7)) for x in [i * 0.5 for i in range(-44, 45)]])
        guide(sc, [(-22, 0), (22, 0)], None)
        return
    cps = [(-20, 14), (-10, -16), (8, 18), (20, -12)]
    q = []
    for i in range(41):
        t = i / 40
        x = (1 - t) ** 3 * cps[0][0] + 3 * (1 - t) ** 2 * t * cps[1][0] + 3 * (1 - t) * t * t * cps[2][0] + t ** 3 * cps[3][0]
        y = (1 - t) ** 3 * cps[0][1] + 3 * (1 - t) ** 2 * t * cps[1][1] + 3 * (1 - t) * t * t * cps[2][1] + t ** 3 * cps[3][1]
        q.append((x, y))
    if n == 'spline_cv':
        guide(sc, cps)
        sk(sc, q)
        for p in cps:
            sc.path(rrect_pts(p[0] - 2.8, p[1] - 2.8, p[0] + 2.8, p[1] + 2.8, 0), fill=GAP, stroke=A3, w=2.2)
        return
    sk(sc, q)
    pts(sc, cps[0], q[13], q[27], cps[3])


@r('rect', 'rect3', 'rect_center', 'rect_edge_center', 'rect_rounded')
def _rect(sc):
    frame(sc)
    n = sc.name
    if n == 'rect3':
        pp = [(-20, 6), (6, -18), (20, -4), (-6, 20)]
        sk(sc, pp, closed=True, fill=A1)
        pts(sc, pp[0], pp[1], pp[2])
        return
    if n == 'rect_rounded':
        sk(sc, rrect_pts(-21, -15, 21, 15, 7), closed=True, fill=A1)
        return
    sk(sc, [(-21, -15), (21, -15), (21, 15), (-21, 15)], closed=True, fill=A1)
    if n == 'rect':
        pts(sc, (-21, -15), (21, 15))
    elif n == 'rect_center':
        pts(sc, (0, 0), (21, 15))
        guide(sc, [(0, 0), (21, 15)])
    else:
        pts(sc, (0, 15), (21, -15))


@r('polygon', 'polygon_circumscribed', 'polygon_edge', 'c_polygon', 'star')
def _polygon(sc):
    frame(sc)
    n = sc.name
    if n == 'star':
        p = [((19 if i % 2 == 0 else 8) * math.cos(-math.pi / 2 + i * math.pi / 5), (19 if i % 2 == 0 else 8) * math.sin(-math.pi / 2 + i * math.pi / 5))
             for i in range(10)]
        sk(sc, p, closed=True, fill=A1)
        return
    hexp = [(19 * math.cos(math.radians(a)), 19 * math.sin(math.radians(a))) for a in range(0, 360, 60)]
    if n == 'polygon_circumscribed':
        sc.ring(0, 0, 16.5, GUIDE, 2.2)
    elif n == 'polygon':
        sc.ring(0, 0, 19, GUIDE, 2.2)
    sk(sc, hexp, closed=True, fill=A1)
    if n == 'polygon_edge':
        pts(sc, hexp[1], hexp[2])
    elif n == 'c_polygon':
        badge(sc, 'lock', A2)
    else:
        pts(sc, (0, 0))


@r('slot', 'slot_center', 'slot_overall', 'arc_slot', 'arc_slot_center')
def _slot(sc):
    frame(sc)
    n = sc.name
    if n.startswith('arc_slot'):
        o = circle_pts(0, 18, 26, 20, math.pi * 1.2, math.pi * 1.8)
        i = circle_pts(0, 18, 14, 20, math.pi * 1.8, math.pi * 1.2)
        e1 = circle_pts((o[-1][0] + i[0][0]) / 2, (o[-1][1] + i[0][1]) / 2, 6, 10, math.pi * 1.8 - math.pi, math.pi * 1.8)
        sk(sc, o + list(reversed(circle_pts((o[-1][0] + i[0][0]) / 2, (o[-1][1] + i[0][1]) / 2, 6, 10, math.radians(-36), math.radians(144)))) + i +
           circle_pts((o[0][0] + i[-1][0]) / 2, (o[0][1] + i[-1][1]) / 2, 6, 10, math.radians(36), math.radians(216)), closed=True, fill=A1)
        pts(sc, (0, 18) if n == 'arc_slot_center' else o[10])
        return
    sk(sc, rrect_pts(-22, -9, 22, 9, 9, 10), closed=True, fill=A1)
    if n == 'slot_center':
        pts(sc, (0, 0), (13, 0))
    elif n == 'slot_overall':
        pts(sc, (-22, 0), (22, 0))
    else:
        pts(sc, (-13, 0), (13, 0))


# ---------------------------------------------------------------- sketch tools
@r('sketch')
def _sketch(sc):
    frame(sc)
    sc.path([(-22, -6), (6, -22), (22, 6), (-6, 22)], fill=P1, stroke=GUIDE, w=2.2, dash='4 3')
    sk(sc, [(-12, 4), (2, -12), (12, 2)])
    sc.ring(2, 6, 6, A3, SW)


@r('sketch3d')
def _sketch3d(sc):
    frame(sc)
    sk(sc, [(-20, 14), (-6, 4), (-6, -14), (16, -4), (20, 12)])
    pts(sc, (-20, 14), (20, 12))
    guide(sc, [(-6, 4), (-6, 18)])


@r('trim', 'extend', 'untrim')
def _trim(sc):
    frame(sc)
    guide(sc, [(0, -22), (0, 22)], None)
    if sc.name == 'trim':
        sk(sc, [(-22, 0), (0, 0)])
        sc.line([(0, 0), (22, 0)], GUIDE, 2.4, dash='3 3')
        badge(sc, 'cut')
    elif sc.name == 'extend':
        sk(sc, [(-22, 0), (-6, 0)])
        arrow(sc, (-6, 0), (-1, 0), A3, SW, 6)
        sc.line([(-6, 0), (0, 0)], A3, 2.4, dash='2 2')
    else:
        sk(sc, [(-22, 0), (22, 0)])
        badge(sc, 'plus')


@r('offset', 'offset_two_sides', 'offset_symmetric', 'offset_surface')
def _offset(sc):
    frame(sc)
    base = [(-20, 10), (-4, -12), (20, -4)]
    if sc.name == 'offset_surface':
        guide(sc, base, None)
        sk(sc, [(x, y - 8) for x, y in base])
        return
    guide(sc, base, None)
    sk(sc, [(x - 4, y - 7) for x, y in base])
    if sc.name in ('offset_two_sides', 'offset_symmetric'):
        sk(sc, [(x + 4, y + 7) for x, y in base])


@r('sketch_fillet', 'sketch_chamfer', 'sketch_chamfer_angle', 'sketch_chamfer_two_distances', 'blend')
def _sk_fillet(sc):
    frame(sc)
    n = sc.name
    guide(sc, [(-18, 18), (-18, -18), (18, -18)], '3 3')
    if n == 'sketch_fillet':
        sk(sc, [(-18, 18), (-18, -4)] + circle_pts(-4, -4, 14, 12, math.pi, 1.5 * math.pi)[1:] + [(18, -18)])
    elif n == 'blend':
        sk(sc, [(-18, 18), (-18, 4)] + [(-18 + 22 * t * t * 0 + 14 * (1 - (1 - t) ** 2), 4 - 22 * t ** 1.5) for t in [i / 12 for i in range(1, 13)]] + [(18, -18)])
    else:
        sk(sc, [(-18, 18), (-18, -4), (-4, -18), (18, -18)])
        if n == 'sketch_chamfer_angle':
            sc.line(circle_pts(-18, -4, 6, 8, -math.pi / 2, -math.pi / 4), A3, 2.2)


@r('sketch_mirror')
def _sk_mirror(sc):
    frame(sc)
    guide(sc, [(0, -24), (0, 24)], '8 3 2 3')
    sc.line([(-20, 12), (-6, -14), (-4, 10)], GUIDE, 3)
    sk(sc, [(20, 12), (6, -14), (4, 10)])


@r('project', 'project_surface', 'include', 'intersection_curve', 'trace', 'svg', 'dxf')
def _project(sc):
    frame(sc)
    n = sc.name
    if n in ('svg', 'dxf'):
        sc.path([(-16, -22), (8, -22), (16, -14), (16, 22), (-16, 22)], fill=P1, stroke=INK, w=OW)
        sc.line([(8, -22), (8, -14), (16, -14)], INK, OW)
        sk(sc, [(-10, 12), (-4, -2), (4, 8), (10, -8)])
        return
    if n == 'trace':
        sc.path(rrect_pts(-22, -18, 22, 18, 2), fill=P1, stroke=INK, w=OW)
        sc.path([(-22, 18), (-6, 2), (6, 12), (12, 6), (22, 14), (22, 18)], fill=P2)
        sk(sc, [(-22, 14), (-6, -2), (6, 8), (12, 2), (22, 10)])
        return
    sc.path([(-22, 6), (0, -6), (22, 6), (0, 18)], fill=A1, stroke=GUIDE, w=2.2, dash='4 3')
    sc.ring(0, -16, 6, INK, OW, fill=P2)
    for x in (-6, 6):
        sc.line([(x, -14), (x * 1.3, 6)], GUIDE, 2, dash='2 3')
    sk(sc, circle_pts(0, 6, 8, 32, ry=4)[:-1], closed=True)


@r('snap', 'auto_constrain', 'constrainer', 'constrain')
def _snap(sc):
    frame(sc)
    if sc.name == 'snap':
        for x in range(-18, 19, 9):
            for y in range(-18, 19, 9):
                sc.dot(x, y, 1.6, GUIDE)
        sk(sc, [(-18, 9), (0, -9), (18, 9)])
        pts(sc, (0, -9))
        return
    sk(sc, [(-18, 12), (-18, -12), (16, -12)])
    sc.line([(-12, -12), (-12, -6), (-18, -6)], A2, 2.4)
    if sc.name == 'auto_constrain':
        badge(sc, 'star')
    elif sc.name == 'constrainer':
        badge(sc, 'gear')


@r('dimension')
def _dimension(sc):
    frame(sc)
    sk(sc, [(-18, 10), (18, 10)])
    guide(sc, [(-18, 6), (-18, -14)], None)
    guide(sc, [(18, 6), (18, -14)], None)
    arrow(sc, (-18, -8), (18, -8), A2, 2.8, 6, both=True)


# ---------------------------------------------------------------- constraints (red accent via the palette)
def cbase(sc):
    frame(sc)


@r('c_horizontal')
def _c_h(sc):
    cbase(sc)
    sk(sc, [(-20, 4), (20, 4)])
    sc.path(rrect_pts(-6, -18, 6, -8, 2), fill=A3)
    sc.line([(-3, -13), (3, -13)], GAP, 2.4)


@r('c_vertical')
def _c_v(sc):
    cbase(sc)
    sk(sc, [(-4, -20), (-4, 20)])
    sc.path(rrect_pts(8, -6, 18, 6, 2), fill=A3)
    sc.line([(13, -3), (13, 3)], GAP, 2.4)


@r('c_hv')
def _c_hv(sc):
    cbase(sc)
    sk(sc, [(-20, 14), (14, 14), (14, -20)])


@r('c_parallel')
def _c_par(sc):
    cbase(sc)
    sk(sc, [(-20, 4), (4, -20)])
    sk(sc, [(-4, 20), (20, -4)])


@r('c_perpendicular')
def _c_perp(sc):
    cbase(sc)
    sk(sc, [(-18, 18), (-18, -18), (18, -18)])
    sc.line([(-18, -8), (-8, -8), (-8, -18)], A3, 2.6)


@r('c_coincident')
def _c_coin(sc):
    cbase(sc)
    sk(sc, [(-20, 14), (0, 0)])
    sk(sc, [(0, 0), (20, 12)])
    sc.ring(0, 0, 6, A3, 3)


@r('c_collinear')
def _c_col(sc):
    cbase(sc)
    sk(sc, [(-22, 14), (-6, 4)])
    sk(sc, [(6, -4), (22, -14)])
    guide(sc, [(-6, 4), (6, -4)], '2 3')


@r('c_concentric')
def _c_con(sc):
    cbase(sc)
    sk(sc, circle_pts(0, 0, 19, 40)[:-1], closed=True)
    sk(sc, circle_pts(0, 0, 9, 30)[:-1], closed=True)
    sc.dot(0, 0, 2.6, A3)


@r('c_equal')
def _c_eq(sc):
    cbase(sc)
    sk(sc, [(-20, -10), (-2, -10)])
    sk(sc, [(2, 10), (20, 10)])
    sc.line([(-6, -1), (6, -1)], A3, 2.6)
    sc.line([(-6, 3), (6, 3)], A3, 2.6)


@r('c_fix')
def _c_fix(sc):
    cbase(sc)
    sk(sc, [(-20, 10), (20, 10)])
    sc.point(0, 10)
    sc.line([(-10, 18), (10, 18)], A3, 2.6)
    for x in (-8, -2, 4, 10):
        sc.line([(x, 18), (x - 4, 23)], A3, 2)


@r('c_midpoint')
def _c_mid(sc):
    cbase(sc)
    sk(sc, [(-22, 12), (22, -12)])
    sc.path([(0, -6), (6, 0), (0, 6), (-6, 0)], fill=A3)


@r('c_pierce')
def _c_pierce(sc):
    cbase(sc)
    sc.path([(-22, 4), (0, -8), (22, 4), (0, 16)], fill=A1, stroke=GUIDE, w=2.2)
    sk(sc, [(0, -22), (0, 22)])
    sc.ring(0, 4, 4.5, A3, 3)


@r('c_smooth', 'c_tangent')
def _c_tan(sc):
    cbase(sc)
    sk(sc, circle_pts(-4, 6, 13, 36)[:-1], closed=True)
    sk(sc, [(-22, -7), (22, -7)])
    if sc.name == 'c_smooth':
        sc.line([(-22, -7)] + circle_pts(-4, 6, 13, 12, -math.pi / 2, 0)[1:], A2, SW)


@r('c_symmetry')
def _c_sym(sc):
    cbase(sc)
    guide(sc, [(0, -24), (0, 24)], '8 3 2 3')
    sc.point(-14, 4)
    sc.point(14, 4)
    sc.line([(-10, 4), (-4, 4)], A3, 2.4)
    sc.line([(4, 4), (10, 4)], A3, 2.4)


@r('finish', 'finish_edit')
def _finish(sc):
    frame(sc)
    sc.path([(-22, -6), (6, -22), (22, 6), (-6, 22)], fill=P1, stroke=GUIDE, w=2.2, dash='4 3')
    sc.line([(-10, 0), (-2, 8), (12, -8)], A3, 5)


@r('merge_lines_sketch')
def _noop(sc):
    _line(sc)
