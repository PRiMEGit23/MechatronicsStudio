"""Workshop icons: the Render workspace (scene, lights, camera, output)."""
import math

from workshop import (A1, A2, A3, ACTIVE, GAP, GUIDE, INK, OW, P1, P2, P3, PASSIVE, SW, Y1, Y2, Y3, P, arc_arrow, arrow, badge, box, circle_pts,
                      rrect_pts, scene3d, sphere)

R = {}


def r(*names):
    def deco(fn):
        for n in names:
            R[n] = fn
        return fn
    return deco


def frame_box(sc, fill=P1):
    sc.path(rrect_pts(-24, -17, 24, 17, 2.5), fill=fill, stroke=INK, w=OW)


def shot(sc, fill=A1):
    frame_box(sc, fill)
    sc.path([(-24, 17), (-24, 6), (-8, -4), (4, 6), (12, 0), (24, 8), (24, 17)], fill=A2)
    sc.dot(12, -8, 3.5, A3)


def bulb(sc, x, y, c=Y2, s=1.0):
    sc.path(circle_pts(x, y - 2 * s, 9 * s, 30)[:-1], fill=c, stroke=INK, w=OW)
    sc.path(rrect_pts(x - 4 * s, y + 6 * s, x + 4 * s, y + 12 * s, 1), fill=P2, stroke=INK, w=2)


def rays(sc, x, y, r0, r1, n=8, c=Y3, w=2.6):
    for i in range(n):
        t = 2 * math.pi * i / n
        sc.line([(x + r0 * math.cos(t), y + r0 * math.sin(t)), (x + r1 * math.cos(t), y + r1 * math.sin(t))], c, w)


def lens(sc, x, y):
    sc.path(rrect_pts(x - 14, y - 10, x + 8, y + 10, 3), fill=P2, stroke=INK, w=OW)
    sc.path([(x + 8, y - 6), (x + 16, y - 10), (x + 16, y + 10), (x + 8, y + 6)], fill=P3, stroke=INK, w=OW)


@r('render_execute', 'render_image', 'render_shot', 'render_results', 'render_update_shot', 'render_all_shots', 'render_shots_strip',
   'render_export_image', 'render_compare', 'render_cancel', 'render_check', 'render_output_size', 'render_aspect_frame', 'render_frame_guides',
   'render_fit_product', 'render_quality', 'render_transparent_background')
def _shots(sc):
    n = sc.name.replace('render_', '')
    if n == 'shots_strip' or n == 'all_shots':
        for i, x in enumerate((-20, 0, 20)):
            sc.path(rrect_pts(x - 9, -8, x + 9, 8, 1.5), fill=A1 if i == 1 else P1, stroke=INK, w=2.2)
        if n == 'all_shots':
            badge(sc, 'play')
        return
    if n == 'compare':
        frame_box(sc)
        sc.path([(-24, -17), (0, -17), (0, 17), (-24, 17)], fill=P2)
        sc.path([(0, -17), (24, -17), (24, 17), (0, 17)], fill=A1)
        sc.line([(0, -20), (0, 20)], A3, 3)
        return
    if n == 'transparent_background':
        for i in range(4):
            for j in range(3):
                sc.path(rrect_pts(-24 + i * 12, -17 + j * 11.4, -12 + i * 12, -5.6 + j * 11.4, 0), fill=P1 if (i + j) % 2 else P2)
        sc.path(rrect_pts(-24, -17, 24, 17, 2), fill=None, stroke=INK, w=OW)
        sphere(sc, 0, 0, 0, 8, ACTIVE)
        return
    if n in ('aspect_frame', 'frame_guides', 'output_size', 'fit_product'):
        frame_box(sc)
        if n == 'frame_guides':
            for v in (-8, 8):
                sc.line([(v * 2, -17), (v * 2, 17)], GUIDE, 1.8, dash='3 3')
                sc.line([(-24, v), (24, v)], GUIDE, 1.8, dash='3 3')
        elif n == 'fit_product':
            scene3d(sc, [box(-6, -6, -2, 6, 6, 8, ACTIVE)])
        else:
            arrow(sc, (-18, 10), (18, -10), A3, 3, 6, both=True)
        return
    shot(sc)
    k = {'execute': 'play', 'update_shot': 'refresh', 'export_image': 'down', 'cancel': 'cross', 'check': 'check', 'quality': 'star',
         'results': None, 'image': None, 'shot': 'plus'}.get(n)
    if k:
        badge(sc, k)


@r('render_light_point', 'render_light_spot', 'render_light_area', 'render_light_by_highlight', 'render_sun', 'render_lighting_presets',
   'render_solo_light', 'render_exposure', 'render_environment')
def _lights(sc):
    n = sc.name.replace('render_', '')
    if n == 'sun':
        sc.dot(0, 0, 9, Y2)
        sc.ring(0, 0, 9, INK, OW)
        rays(sc, 0, 0, 13, 20)
        return
    if n == 'light_spot':
        sc.path([(-6, -20), (6, -20), (4, -10), (-4, -10)], fill=P2, stroke=INK, w=OW)
        sc.path([(-4, -10), (4, -10), (16, 18), (-16, 18)], fill=Y1)
        sc.line([(-4, -10), (-16, 18)], Y3, 2)
        sc.line([(4, -10), (16, 18)], Y3, 2)
        return
    if n == 'light_area':
        sc.path([(-18, -18), (14, -18), (18, -10), (-14, -10)], fill=Y2, stroke=INK, w=OW)
        for x in (-10, 0, 10):
            sc.line([(x, -6), (x - 2, 14)], Y3, 2.4, dash='3 3')
        return
    if n == 'environment':
        sc.path(circle_pts(0, 0, 20, 48)[:-1], fill=A1, stroke=INK, w=OW)
        sc.path(circle_pts(0, 0, 20, 24, 0, math.pi)[:-1], fill=P2)
        sc.ring(0, 0, 20, INK, OW)
        sc.dot(8, -8, 3.5, Y2)
        return
    if n == 'exposure':
        sc.path(rrect_pts(-20, -20, 20, 20, 3), fill=P1, stroke=INK, w=OW)
        sc.path([(-20, 20), (20, -20), (20, 20)], fill=P3)
        sc.line([(-14, -10), (-6, -10)], INK, 2.6)
        sc.line([(-10, -14), (-10, -6)], INK, 2.6)
        sc.line([(6, 10), (14, 10)], GAP, 2.6)
        return
    bulb(sc, 0, -2)
    rays(sc, 0, -4, 13, 19, 8)
    k = {'light_by_highlight': 'eye', 'lighting_presets': 'star', 'solo_light': 'dot'}.get(n)
    if k:
        badge(sc, k)


@r('render_lens', 'render_paint', 'render_appearance', 'render_library', 'render_from_material', 'render_pick_up', 'render_copy_look',
   'render_same_look', 'render_replace_all', 'render_backdrop', 'render_ground', 'render_scene')
def _look(sc):
    n = sc.name.replace('render_', '')
    if n == 'lens':
        lens(sc, -2, 0)
        sc.ring(-3, 0, 5, INK, 2, fill=A2)
        return
    if n in ('backdrop', 'ground', 'scene'):
        if n == 'backdrop':
            sc.path([(-22, -18), (22, -18), (22, 4), (14, 12), (-14, 12), (-22, 4)], fill=P1, stroke=INK, w=OW)
            sc.path([(-22, 4), (22, 4), (14, 12), (-14, 12)], fill=P2)
        else:
            sc.path([P(-18, -14, 0), P(18, -14, 0), P(18, 14, 0), P(-18, 14, 0)], fill=P2, stroke=INK, w=OW)
        if n != 'backdrop':
            sphere(sc, 0, 0, 7, 7, ACTIVE)
            if n == 'scene':
                rays(sc, -14, -20, 3, 7, 6, Y3, 2)
        return
    if n == 'paint':
        sc.path(rrect_pts(-6, -22, 6, 4, 2), fill=P2, stroke=INK, w=OW)
        sc.path([(-8, 4), (8, 4), (10, 18), (-10, 18)], fill=A2, stroke=INK, w=OW)
        return
    if n == 'library':
        for i, c in enumerate((A1, A2, P2, Y2)):
            x, y = -10 + (i % 2) * 20, -10 + (i // 2) * 20
            sphere(sc, x, y, 0, 8, (c, c, c) if c not in (A2,) else ACTIVE)
        return
    if n in ('pick_up', 'copy_look', 'same_look', 'from_material'):
        sphere(sc, -8, 0, 0, 10, ACTIVE)
        sc.path([(6, 18), (18, -10), (22, -8), (10, 20)], fill=P2, stroke=INK, w=OW)
        if n in ('copy_look', 'same_look'):
            badge(sc, 'plus' if n == 'copy_look' else 'check')
        return
    sphere(sc, 0, 0, 0, 16, ACTIVE)
    if n == 'replace_all':
        badge(sc, 'flip')


@r('render_compare_dummy')
def _x(sc):
    shot(sc)
