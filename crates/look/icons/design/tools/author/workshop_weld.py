"""Workshop icons: welding (beads, joint types, groove preparations, symbols, states; flat controls too)."""
import math

from workshop import (A1, A2, A3, ACTIVE, CUR, GAP, GUIDE, INK, O2, OW, P1, P2, P3, PASSIVE, SW, Y2, P, Solid, arrow, badge, box, circle_pts,
                      frame_x, rrect_pts, scene3d)

R = {}


def r(*names):
    def deco(fn):
        for n in names:
            R[n] = fn
        return fn
    return deco


def plates(sc, kind='tee'):
    """Two plates in a joint, and the bead between them (in section, along X)."""
    if kind == 'butt':
        scene3d(sc, [box(-18, -10, 0, -1.5, 10, 4, PASSIVE), box(1.5, -10, 0, 18, 10, 4, PASSIVE)])
        return [P(0, -10, 4.2), P(0, 10, 4.2)]
    if kind == 'lap':
        scene3d(sc, [box(-18, -10, 0, 6, 10, 3, PASSIVE), box(-4, -10, 3, 18, 10, 6, PASSIVE)])
        return [P(-4, -10, 3.5), P(-4, 10, 3.5)]
    if kind == 'corner':
        scene3d(sc, [box(-16, -10, 0, 2, 10, 3, PASSIVE), box(2, -10, 0, 5, 10, 16, PASSIVE)])
        return [P(2, -10, 3.2), P(2, 10, 3.2)]
    if kind == 'edge':
        scene3d(sc, [box(-16, -10, 0, 0, 10, 3, PASSIVE), box(-16, -10, 3, 0, 10, 6, PASSIVE)])
        return [P(0, -10, 3), P(0, 10, 3)]
    scene3d(sc, [box(-18, -10, 0, 18, 10, 3, PASSIVE), box(-1.5, -10, 3, 1.5, 10, 18, PASSIVE)])
    return [P(-1.5, -10, 3.5), P(-1.5, 10, 3.5)]


def bead(sc, line, w=6.0, dashed=False):
    sc.line(line, A3, w + 2.4, dash=None)
    sc.line(line, A2, w, dash='3 2' if dashed else None)


def section(sc, prep):
    """A groove preparation in section: two plate ends (flat), weld metal in the active colour."""
    t = 18
    L, Rr = -16, 16
    shapes = {
        'square': ([(L, 0), (-1.5, 0), (-1.5, t), (L, t)], [(1.5, 0), (Rr, 0), (Rr, t), (1.5, t)], [(-1.5, 0), (1.5, 0), (1.5, t), (-1.5, t)]),
        'v': ([(L, 0), (-1, 0), (-6, t), (L, t)], [(1, 0), (Rr, 0), (Rr, t), (6, t)], [(-1, 0), (1, 0), (6, t), (-6, t)]),
        'u': ([(L, 0), (-1, 0), (-1, 4), (-6, t), (L, t)], [(1, 0), (Rr, 0), (Rr, t), (6, t), (1, 4)], [(-1, 0), (1, 0), (1, 4), (6, t), (-6, t), (-1, 4)]),
        'y': ([(L, 0), (-1, 0), (-1, 4), (-5, t), (L, t)], [(1, 0), (Rr, 0), (Rr, t), (5, t), (1, 4)], [(-1, 0), (1, 0), (1, 4), (5, t), (-5, t), (-1, 4)]),
        'x': ([(L, 0), (-5, 0), (-1, t / 2), (-5, t), (L, t)], [(5, 0), (Rr, 0), (Rr, t), (5, t), (1, t / 2)], [(-5, 0), (5, 0), (1, t / 2), (5, t), (-5, t), (-1, t / 2)]),
        'k': ([(L, 0), (-1, 0), (-1, t), (L, t)], [(5, 0), (Rr, 0), (Rr, t), (5, t), (1, t / 2)], [(-1, 0), (5, 0), (1, t / 2), (5, t), (-1, t)]),
        'hy': ([(L, 0), (-1, 0), (-1, t), (L, t)], [(1, 0), (Rr, 0), (Rr, t), (6, t), (1, 3)], [(-1, 0), (1, 0), (1, 3), (6, t), (-1, t)]),
        'j': ([(L, 0), (-1, 0), (-1, t), (L, t)], [(1, 0), (Rr, 0), (Rr, t), (7, t), (1, 4)], [(-1, 0), (1, 0), (1, 4), (7, t), (-1, t)]),
        'bevel': ([(L, 0), (-1, 0), (-1, t), (L, t)], [(1, 0), (Rr, 0), (Rr, t), (7, t)], [(-1, 0), (1, 0), (7, t), (-1, t)]),
    }[prep]
    a, b, w = shapes
    flip = lambda pts: [(x, -y) for x, y in pts]
    sc.path(flip(a), fill=P2, stroke=INK, w=OW)
    sc.path(flip(b), fill=P2, stroke=INK, w=OW)
    sc.path(flip(w), fill=A2, stroke=INK, w=OW)


@r('weld', 'weld_new_bead', 'weld_define', 'weld_type_fillet', 'weld_type_bead_line', 'weld_backing_run', 'weld_convert', 'weld_folder',
   'weld_folder_tack', 'weld_type_groove_fillet', 'weld_type_overlay', 'weld_type_seam_only', 'weld_type_root_gap')
def _bead(sc):
    n = sc.name
    if n.startswith('weld_folder'):
        sc.path([(-22, -14), (-8, -14), (-4, -9), (22, -9), (22, 16), (-22, 16)], fill=A1, stroke=INK, w=OW)
        sc.line([(-12, 6), (12, 6)], A3, 5, dash='3 2' if n == 'weld_folder_tack' else None)
        return
    if n == 'weld_type_overlay':
        scene3d(sc, [box(-18, -10, 0, 18, 10, 4, PASSIVE)])
        for y in (-6, 0, 6):
            bead(sc, [P(-16, y, 4.5), P(16, y, 4.5)], 3.5)
        return
    if n == 'weld_type_root_gap':
        section(sc, 'square')
        return
    line = plates(sc, 'tee' if n not in ('weld_type_bead_line', 'weld_type_seam_only') else 'butt')
    bead(sc, line)
    k = {'weld_new_bead': 'plus', 'weld_define': 'edit', 'weld_convert': 'flip', 'weld_backing_run': 'down'}.get(n)
    if k:
        badge(sc, k)


@r('weld_type_groove', 'weld_groove_square', 'weld_groove_v', 'weld_groove_u', 'weld_groove_y', 'weld_groove_x', 'weld_groove_k',
   'weld_groove_hy', 'weld_groove_j', 'weld_groove_bevel')
def _groove(sc):
    prep = sc.name.replace('weld_groove_', '') if sc.name.startswith('weld_groove_') else 'v'
    section(sc, prep)


@r('weld_type_spot', 'weld_type_fusion_spot', 'weld_type_projection', 'weld_type_stud', 'weld_type_plug_slot', 'weld_type_stake',
   'weld_type_resistance_seam', 'weld_type_fusion_seam', 'weld_type_friction', 'weld_type_friction_stir', 'weld_type_ultrasonic',
   'weld_type_explosion', 'weld_type_magnetic_pulse', 'weld_type_diffusion', 'weld_type_cold_pressure', 'weld_type_edge',
   'weld_type_flanged_butt', 'weld_type_flanged_corner', 'weld_type_sheet_rip')
def _process(sc):
    n = sc.name.replace('weld_type_', '')
    if n in ('edge', 'flanged_butt', 'flanged_corner'):
        bead(sc, plates(sc, 'edge' if n != 'flanged_corner' else 'corner'))
        return
    if n == 'sheet_rip':
        scene3d(sc, [box(-16, -12, 0, 16, 12, 2.4, PASSIVE)])
        sc.line([P(-10, 0, 2.5), P(-2, 4, 2.5), P(4, -3, 2.5), P(12, 1, 2.5)], A3, SW)
        return
    scene3d(sc, [box(-18, -10, 0, 12, 10, 3, PASSIVE), box(-12, -10, 3, 18, 10, 6, PASSIVE)])
    if n in ('spot', 'fusion_spot', 'projection', 'resistance_seam', 'fusion_seam', 'plug_slot', 'stake'):
        if 'seam' in n:
            sc.line([P(-8, 0, 6.2), P(8, 0, 6.2)], A2, 6, dash='4 2' if n == 'resistance_seam' else None)
        else:
            for x in (-6, 2, 10) if n != 'plug_slot' else (2,):
                e = [P(x + 2.4 * math.cos(t), 2.4 * math.sin(t), 6.1) for t in [2 * math.pi * i / 20 for i in range(20)]]
                sc.path(e, fill=A2, stroke=INK, w=2)
        return
    if n == 'stud':
        scene3d(sc, [Solid([circle_pts(0, 0, 2.5, 20)[:-1]], 6, 22, ACTIVE)])
        return
    if n in ('friction', 'friction_stir'):
        scene3d(sc, [Solid([circle_pts(0, 0, 4, 24)[:-1]], 7, 24, ACTIVE)])
        c = P(0, 0, 26)
        from workshop import arc_arrow
        arc_arrow(sc, c[0], c[1], 8, 200, 470, A3, 3, 5, ry=3.5)
        return
    if n in ('ultrasonic', 'magnetic_pulse', 'explosion'):
        c = P(0, 0, 10)
        for rr in (5, 9, 13):
            sc.line(circle_pts(c[0], c[1] - 6, rr, 16, math.pi * 1.15, math.pi * 1.85), A3, 2.6)
        return
    if n in ('diffusion', 'cold_pressure'):
        arrow(sc, P(0, 0, 22), P(0, 0, 8), A3, SW)
        if n == 'diffusion':
            badge(sc, 'dot')


@r('weld_symbol')
def _symbol(sc):
    sc.line([(-22, 6), (10, 6)], A3, 3)
    sc.line([(10, 6), (20, -8)], A3, 3)
    sc.path([(-8, 6), (2, 6), (-3, -4)], fill=A3)
    sc.line([(-22, 6), (-26, 2)], A3, 3)
    sc.line([(-22, 6), (-26, 10)], A3, 3)


@r('weld_state_clash', 'weld_state_lost_reference', 'weld_state_no_mass', 'weld_state_tight')
def _state(sc):
    bead(sc, plates(sc))
    k = {'weld_state_clash': ('cross', O2), 'weld_state_lost_reference': ('question', A2), 'weld_state_no_mass': ('warn', Y2),
         'weld_state_tight': ('warn', O2)}[sc.name]
    badge(sc, k[0], k[1])


# ---------------------------------------------------------------- flat weld controls (single colour)
def fl(sc):
    sc.path([(-24, -24), (24, -24), (24, 24), (-24, 24)])


@r('weld_both_sides', 'weld_flip_side', 'weld_corner_mitre', 'weld_corner_wrap', 'weld_end_rounded', 'weld_end_square', 'weld_end_tapered',
   'weld_extent_chain', 'weld_extent_staggered', 'weld_face_blended', 'weld_face_concave', 'weld_face_convex', 'weld_face_flat',
   'weld_flag_all_around', 'weld_flag_field', 'weld_flag_tack', 'weld_show_passes', 'weld_show_penetration', 'weld_show_section',
   'weld_tangent_chain', 'weld_tint_concave')
def _flat_weld(sc):
    n = sc.name.replace('weld_', '')
    fl(sc)
    c, w = CUR, 5.0
    base = lambda: sc.line([(-20, 12), (20, 12)], c, w)
    if n == 'both_sides':
        sc.line([(-20, 0), (20, 0)], c, 3.5)
        sc.path([(-6, 0), (6, 0), (0, -11)], fill=c)
        sc.path([(-6, 0), (6, 0), (0, 11)], fill=c)
    elif n == 'flip_side':
        sc.line([(-20, 0), (20, 0)], c, 3.5)
        sc.path([(-6, 0), (6, 0), (0, -11)], fill=c)
        arrow(sc, (14, -14), (14, 14), c, 3.5, 7, both=True)
    elif n in ('corner_mitre', 'corner_wrap'):
        sc.line([(-18, -16), (-18, 16), (18, 16)], c, w)
        if n == 'corner_mitre':
            sc.line([(-18, 16), (-6, 4)], c, 3)
        else:
            sc.line([(-12, -16), (-12, 10), (18, 10)], c, 3, dash='3 3')
    elif n.startswith('end_'):
        k = n[4:]
        body = [(-20, -8), (8, -8)]
        if k == 'rounded':
            pts = [(-20, -8), (8, -8)] + [(8 + 8 * math.cos(t), 8 * math.sin(t)) for t in [-math.pi / 2 + math.pi * i / 12 for i in range(13)]] + [(-20, 8)]
        elif k == 'tapered':
            pts = [(-20, -8), (6, -8), (18, 0), (6, 8), (-20, 8)]
        else:
            pts = [(-20, -8), (14, -8), (14, 8), (-20, 8)]
        sc.path(pts, fill=c)
    elif n.startswith('extent_'):
        ys = (0,) if n == 'extent_chain' else (-8, 8)
        for j, y in enumerate(ys):
            for i in range(3):
                x = -18 + i * 14 + (7 if (n == 'extent_staggered' and j) else 0)
                sc.line([(x, y), (x + 8, y)], c, 6)
    elif n.startswith('face_') or n == 'tint_concave':
        base()
        k = n[5:] if n.startswith('face_') else 'concave'
        if k == 'flat':
            sc.path([(-16, 12), (16, 12), (0, -8)], fill=c)
        elif k == 'convex':
            sc.path([(-16, 12)] + [(16 * math.cos(t), 12 - 14 * math.sin(t)) for t in [math.pi - math.pi * i / 16 for i in range(17)]], fill=c)
        elif k == 'concave':
            sc.path([(-16, 12), (16, 12), (16, -6)] + [(16 - 16 * (1 - math.cos(t)), -6 + 18 * math.sin(t)) for t in [math.pi / 2 * i / 10 for i in range(11)]][::-1][:0] +
                    [(0, 6), (-16, 12)], fill=c)
            sc.path([(-16, 12), (16, 12), (16, -10), (6, 2), (-16, 12)], fill=c)
        else:
            sc.path([(-18, 12), (18, 12), (6, -6), (-6, -6)], fill=c)
    elif n.startswith('flag_'):
        sc.line([(-20, 12), (14, 12)], c, 3.5)
        if n == 'flag_all_around':
            sc.ring(14, 12, 6, c, 3.5)
        elif n == 'flag_field':
            sc.line([(14, 12), (14, -16)], c, 3.5)
            sc.path([(14, -16), (2, -10), (14, -4)], fill=c)
        else:
            for x in (-14, -4, 6):
                sc.line([(x, 4), (x + 4, 4)], c, 5)
    elif n.startswith('show_'):
        k = n[5:]
        sc.path([(-20, 12), (-2, 12), (-2, -6), (-20, -6)], fill=None, stroke=c, w=3.5)
        sc.path([(2, 12), (20, 12), (20, -6), (2, -6)], fill=None, stroke=c, w=3.5)
        if k == 'passes':
            for x, y in ((0, 8), (-3, 2), (3, 2)):
                sc.dot(x, y, 3, c)
        elif k == 'penetration':
            sc.path([(-6, -6), (6, -6), (0, 14)], fill=c)
        else:
            sc.path([(-4, -6), (4, -6), (4, 12), (-4, 12)], fill=c)
    elif n == 'tangent_chain':
        sc.line([(-20, 10), (-6, 10)] + [(-6 + 12 * math.sin(t), -2 + 12 * math.cos(t)) for t in [math.pi * i / 12 for i in range(1, 7)]] + [(14, -14)], c, w)
