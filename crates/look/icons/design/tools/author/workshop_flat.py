"""Workshop icons: single-colour application controls (flat/)."""
import math

from workshop import CUR, GAP, arc_arrow, arrow, badge, circle_pts, rrect_pts

R = {}
W = 5.0


def r(*names):
    def deco(fn):
        for n in names:
            R[n] = fn
        return fn
    return deco


def ln(sc, pts, w=W, dash=None):
    sc.line(pts, CUR, w, dash=dash)


def fill(sc, pts):
    sc.path(pts, fill=CUR)


def outline(sc, pts, w=W):
    sc.path(pts, fill=None, stroke=CUR, w=w)


def box(sc):
    sc.path([(-24, -24), (24, -24), (24, 24), (-24, 24)])


def gear(sc, cx, cy, R0, teeth=8, hole=None):
    pts = []
    for i in range(teeth * 4):
        t = 2 * math.pi * (i + 0.5) / (teeth * 4)
        rr = R0 if (i % 4) in (1, 2) else R0 * 0.78
        pts.append((cx + rr * math.cos(t), cy + rr * math.sin(t)))
    sc.path([pts, circle_pts(cx, cy, hole or R0 * 0.36, 24)[:-1]], fill=CUR, evenodd=True)


@r('plus')
def _plus(sc):
    box(sc)
    ln(sc, [(-16, 0), (16, 0)], 6)
    ln(sc, [(0, -16), (0, 16)], 6)


@r('close', 'stop')
def _close(sc):
    box(sc)
    if sc.name == 'stop':
        fill(sc, rrect_pts(-15, -15, 15, 15, 4))
        return
    ln(sc, [(-14, -14), (14, 14)], 6)
    ln(sc, [(14, -14), (-14, 14)], 6)


@r('chevron', 'disclosure_open')
def _chev(sc):
    box(sc)
    ln(sc, [(-14, -6), (0, 8), (14, -6)], 6)


@r('chevron_right', 'disclosure_closed')
def _chev_r(sc):
    box(sc)
    ln(sc, [(-6, -14), (8, 0), (-6, 14)], 6)


@r('home')
def _home(sc):
    box(sc)
    outline(sc, [(-18, -2), (0, -18), (18, -2), (18, 18), (-18, 18)])
    fill(sc, rrect_pts(-5, 6, 5, 18, 1.5))


@r('save')
def _save(sc):
    box(sc)
    outline(sc, rrect_pts(-19, -19, 19, 19, 4))
    fill(sc, rrect_pts(-10, -19, 8, -7, 1.5))
    fill(sc, rrect_pts(-11, 5, 11, 19, 1.5))


@r('undo', 'redo')
def _undo(sc):
    box(sc)
    s = -1 if sc.name == 'redo' else 1
    # a hook: from the lower end up round a half circle and back along the top, arrow at the end
    pts = [(s * -2, 16), (s * 2, 16)] + [(s * 2 + 12 * math.sin(t) * 1.0, 4 + 12 * math.cos(t)) for t in [math.pi * i / 14 for i in range(15)]]
    pts = [(s * x if False else x, y) for x, y in pts]
    ln(sc, [(-s * 4, 16), (s * 4, 16)] + [(s * 4 + s * 12 * math.sin(t), 4 + 12 * math.cos(t)) for t in [math.pi * i / 14 for i in range(15)]] + [(-s * 16, -8)])
    ln(sc, [(-s * 9, -15), (-s * 16, -8), (-s * 9, -1)])


@r('refresh', 'reload', 'spin', 'reset')
def _refresh(sc):
    box(sc)
    arc_arrow(sc, 0, 0, 16, -50, 250, CUR, W, 10)
    if sc.name == 'reset':
        sc.dot(0, 0, 3.5, CUR)


@r('help')
def _help(sc):
    box(sc)
    outline(sc, circle_pts(0, 0, 19, 48)[:-1])
    ln(sc, circle_pts(0, -4, 7, 12, math.pi, 2.5 * math.pi)[:-3] + [(0, 6)])
    sc.dot(0, 12, 3, CUR)


@r('bug_report')
def _bug(sc):
    box(sc)
    fill(sc, circle_pts(0, 4, 11, 32, ry=14)[:-1])
    for y in (-2, 6, 14):
        ln(sc, [(-11, y), (-18, y - 3)], 4)
        ln(sc, [(11, y), (18, y - 3)], 4)
    ln(sc, [(-5, -12), (-9, -19)], 4)
    ln(sc, [(5, -12), (9, -19)], 4)


@r('discord', 'kofi', 'shield', 'briefcase', 'send', 'link', 'link_broken', 'moon', 'eye', 'review_mark', 'status_pin')
def _misc(sc):
    box(sc)
    n = sc.name
    if n == 'discord':
        outline(sc, rrect_pts(-19, -14, 19, 14, 9))
        sc.dot(-7, 0, 3.2, CUR)
        sc.dot(7, 0, 3.2, CUR)
    elif n == 'kofi':
        outline(sc, [(-18, -10), (10, -10), (10, 8), (4, 16), (-12, 16), (-18, 8)])
        ln(sc, [(10, -4), (16, -4), (16, 4), (10, 6)])
    elif n == 'shield':
        outline(sc, [(0, -20), (16, -14), (16, 0), (0, 20), (-16, 0), (-16, -14)])
        ln(sc, [(-7, 0), (-2, 5), (8, -6)], 4)
    elif n == 'briefcase':
        outline(sc, rrect_pts(-19, -10, 19, 16, 3))
        outline(sc, rrect_pts(-7, -18, 7, -10, 2), 4)
    elif n == 'send':
        fill(sc, [(-18, -16), (18, 0), (-18, 16), (-12, 0)])
    elif n in ('link', 'link_broken'):
        outline(sc, rrect_pts(-20, -7, 2, 7, 7), 4.5)
        outline(sc, rrect_pts(-2, -7, 20, 7, 7), 4.5)
        if n == 'link_broken':
            sc.path([(-4, -14), (4, -14), (4, 14), (-4, 14)], fill=GAP)
    elif n == 'moon':
        pts = circle_pts(0, 0, 17, 32, -2.2, 2.2) + list(reversed(circle_pts(7, -4, 14, 32, -1.6, 2.6)))
        fill(sc, pts)
    elif n == 'eye':
        outline(sc, circle_pts(0, 0, 20, 40, ry=11)[:-1])
        sc.dot(0, 0, 6, CUR)
    elif n == 'review_mark':
        ln(sc, [(-14, 0), (-4, 10), (16, -12)], 6)
    elif n == 'status_pin':
        fill(sc, circle_pts(0, -6, 11, 32)[:-1])
        ln(sc, [(0, 4), (0, 20)])


@r('assistant', 'agent_link')
def _assistant(sc):
    box(sc)
    outline(sc, rrect_pts(-19, -16, 19, 10, 6))
    ln(sc, [(-8, 10), (-12, 19), (2, 10)], 4.5)
    for x in (-8, 0, 8):
        sc.dot(x, -3, 2.6, CUR)
    if sc.name == 'agent_link':
        badge(sc, 'link')


@r('folder', 'document_browser')
def _folder(sc):
    box(sc)
    outline(sc, [(-20, -14), (-6, -14), (-2, -9), (20, -9), (20, 16), (-20, 16)])
    if sc.name == 'document_browser':
        for y in (0, 7):
            ln(sc, [(-10, y), (10, y)], 3.5)


@r('import_tray', 'export_tray')
def _tray(sc):
    box(sc)
    ln(sc, [(-19, 4), (-19, 18), (19, 18), (19, 4)])
    if sc.name == 'import_tray':
        arrow(sc, (0, -20), (0, 8), CUR, W, 11)
    else:
        arrow(sc, (0, 8), (0, -20), CUR, W, 11)


@r('find_kinds', 'zoom')
def _find(sc):
    box(sc)
    outline(sc, circle_pts(-4, -4, 12, 36)[:-1])
    ln(sc, [(5, 5), (17, 17)], 6)
    if sc.name == 'zoom':
        ln(sc, [(-10, -4), (2, -4)], 4)
        ln(sc, [(-4, -10), (-4, 2)], 4)


@r('fit')
def _fit(sc):
    box(sc)
    for sx in (-1, 1):
        for sy in (-1, 1):
            ln(sc, [(sx * 19, sy * 8), (sx * 19, sy * 19), (sx * 8, sy * 19)])
    outline(sc, rrect_pts(-7, -7, 7, 7, 2), 4)


@r('orbit')
def _orbit(sc):
    box(sc)
    sc.dot(0, 0, 6, CUR)
    arc_arrow(sc, 0, 0, 19, 200, 500, CUR, 4.5, 9, ry=9)


@r('pan')
def _pan(sc):
    box(sc)
    for a in (0, 90, 180, 270):
        t = math.radians(a)
        arrow(sc, (3 * math.cos(t), 3 * math.sin(t)), (19 * math.cos(t), 19 * math.sin(t)), CUR, 4.5, 9)


@r('lookat', 'turn_around')
def _lookat(sc):
    box(sc)
    if sc.name == 'turn_around':
        arc_arrow(sc, 0, 0, 16, 20, 330, CUR, W, 10)
        return
    outline(sc, rrect_pts(-6, -6, 18, 18, 2), 4.5)
    arrow(sc, (-19, -19), (2, 2), CUR, W, 10)


@r('perspective')
def _persp(sc):
    box(sc)
    outline(sc, [(-19, -12), (19, -19), (19, 19), (-19, 12)])
    ln(sc, [(-19, 0), (19, 0)], 3.5)


@r('grid')
def _grid(sc):
    box(sc)
    for v in (-18, -6, 6, 18):
        ln(sc, [(v, -18), (v, 18)], 3.5)
        ln(sc, [(-18, v), (18, v)], 3.5)


@r('ground_shadow', 'ambient_occlusion')
def _ground(sc):
    box(sc)
    if sc.name == 'ground_shadow':
        fill(sc, circle_pts(0, 14, 18, 32, ry=5)[:-1])
        outline(sc, rrect_pts(-10, -18, 10, 6, 2))
    else:
        outline(sc, rrect_pts(-18, -18, 18, 18, 2))
        fill(sc, [(-18, 18), (-18, 2), (2, 18)])


@r('isolate', 'unisolate', 'suppress')
def _isolate(sc):
    box(sc)
    if sc.name == 'suppress':
        outline(sc, rrect_pts(-16, -16, 16, 16, 3), 4.5)
        ln(sc, [(-20, 20), (20, -20)])
        return
    fill(sc, rrect_pts(-8, -8, 8, 8, 2))
    for sx in (-1, 1):
        for sy in (-1, 1):
            ln(sc, [(sx * 19, sy * 10), (sx * 19, sy * 19), (sx * 10, sy * 19)], 4, dash=None if sc.name == 'isolate' else '3 4')


@r('display', 'settings_monitor')
def _display(sc):
    box(sc)
    outline(sc, rrect_pts(-20, -16, 20, 10, 3))
    ln(sc, [(-8, 18), (8, 18)])
    ln(sc, [(0, 10), (0, 18)])


@r('settings', 'nav_settings', 'prefs_general')
def _settings(sc):
    box(sc)
    gear(sc, 0, 0, 20)


@r('settings_keyboard', 'prefs_shortcuts')
def _kbd(sc):
    box(sc)
    outline(sc, rrect_pts(-21, -13, 21, 13, 3), 4)
    for x in (-12, -4, 4, 12):
        sc.dot(x, -4, 2.3, CUR)
    ln(sc, [(-10, 5), (10, 5)], 3.5)


@r('settings_mouse', 'prefs_mouse3d', 'prefs_navigation')
def _mouse(sc):
    box(sc)
    if sc.name == 'prefs_mouse3d':
        fill(sc, circle_pts(0, 8, 18, 32, ry=8)[:-1])
        outline(sc, circle_pts(0, -6, 9, 24, ry=6)[:-1], 4)
        return
    outline(sc, rrect_pts(-12, -19, 12, 19, 12))
    ln(sc, [(0, -19), (0, -6)], 4)
    if sc.name == 'prefs_navigation':
        badge(sc, 'dot')


@r('settings_palette', 'prefs_appearance', 'style')
def _palette(sc):
    box(sc)
    pts = circle_pts(0, 0, 19, 40, 0.6, 2 * math.pi + 0.2)
    sc.path(pts + [(8, 6)], fill=None, stroke=CUR, w=W)
    for a in (200, 250, 300, 350):
        t = math.radians(a)
        sc.dot(11 * math.cos(t), 11 * math.sin(t), 2.8, CUR)


@r('settings_plug', 'prefs_plugins')
def _plug(sc):
    box(sc)
    outline(sc, rrect_pts(-12, -8, 12, 8, 3))
    ln(sc, [(-5, -8), (-5, -18)], 4)
    ln(sc, [(5, -8), (5, -18)], 4)
    ln(sc, [(0, 8), (0, 20)])


@r('settings_profile')
def _profile(sc):
    box(sc)
    outline(sc, circle_pts(0, -7, 8, 24)[:-1])
    ln(sc, circle_pts(0, 20, 16, 20, math.pi * 1.1, math.pi * 1.9))


@r('prefs_assistant', 'prefs_design', 'prefs_graphics', 'prefs_layout', 'prefs_pen', 'prefs_sketch', 'prefs_tools')
def _prefs(sc):
    box(sc)
    n = sc.name
    if n == 'prefs_assistant':
        _assistant(sc)
    elif n == 'prefs_design':
        outline(sc, [(0, -19), (17, -9), (17, 11), (0, 21), (-17, 11), (-17, -9)])
        ln(sc, [(-17, -9), (0, 1), (17, -9)], 4)
        ln(sc, [(0, 1), (0, 21)], 4)
    elif n == 'prefs_graphics':
        outline(sc, rrect_pts(-19, -15, 19, 15, 3))
        ln(sc, [(-19, 10), (-6, -2), (4, 6), (10, 0), (19, 8)], 4)
    elif n == 'prefs_layout':
        outline(sc, rrect_pts(-19, -17, 19, 17, 3))
        ln(sc, [(-6, -17), (-6, 17)], 4)
        ln(sc, [(-6, 4), (19, 4)], 4)
    elif n == 'prefs_pen':
        ln(sc, [(-16, 16), (12, -12)], 7)
        fill(sc, [(-19, 19), (-17, 11), (-11, 17)])
    elif n == 'prefs_sketch':
        ln(sc, [(-18, 12), (-4, -14), (18, 8)])
        sc.dot(-18, 12, 4, CUR)
        sc.dot(18, 8, 4, CUR)
    else:
        ln(sc, [(-14, 14), (10, -10)], 6)
        outline(sc, circle_pts(13, -13, 7, 24, 0.9, 2 * math.pi - 0.2), 5)


@r('panel_dock_bottom', 'panel_dock_left', 'panel_dock_right', 'panel_float', 'panel_popout', 'panel_reset_height', 'window_here',
   'window_other')
def _panel(sc):
    box(sc)
    n = sc.name
    outline(sc, rrect_pts(-20, -17, 20, 17, 3), 4)
    if n == 'panel_dock_bottom':
        fill(sc, rrect_pts(-20, 5, 20, 17, 2))
    elif n == 'panel_dock_left':
        fill(sc, rrect_pts(-20, -17, -6, 17, 2))
    elif n == 'panel_dock_right':
        fill(sc, rrect_pts(6, -17, 20, 17, 2))
    elif n == 'panel_float':
        fill(sc, rrect_pts(-6, -6, 14, 10, 2))
    elif n in ('panel_popout', 'window_other'):
        arrow(sc, (-6, 6), (14, -12), CUR, 4.5, 9)
    elif n == 'window_here':
        fill(sc, rrect_pts(-20, -17, 20, -9, 2))
    else:
        arrow(sc, (0, -10), (0, 12), CUR, 4, 8, both=True)


@r('select_bodies', 'select_components', 'select_faces_edges', 'select_features', 'select_parts', 'select_sketch', 'sort_by', 'swap')
def _select(sc):
    box(sc)
    n = sc.name
    if n == 'sort_by':
        for i, w_ in enumerate((34, 24, 14)):
            ln(sc, [(-18, -12 + i * 12), (-18 + w_, -12 + i * 12)])
        return
    if n == 'swap':
        arrow(sc, (-18, -8), (18, -8), CUR, 4.5, 9)
        arrow(sc, (18, 8), (-18, 8), CUR, 4.5, 9)
        return
    fill(sc, [(-8, -20), (-8, 12), (-1, 5), (4, 17), (9, 15), (4, 3), (13, 3)])
    mark = {'select_bodies': 'cube', 'select_components': 'two', 'select_faces_edges': 'face', 'select_features': 'list', 'select_parts': 'cube',
            'select_sketch': 'line'}[n]
    if mark == 'cube':
        outline(sc, [(10, -20), (20, -15), (20, -5), (10, 0), (0, -5), (0, -15)], 3.5) if False else outline(sc, rrect_pts(8, -20, 22, -6, 2), 3.5)
    elif mark == 'two':
        outline(sc, rrect_pts(8, -21, 16, -13, 1), 3)
        outline(sc, rrect_pts(14, -13, 22, -5, 1), 3)
    elif mark == 'face':
        fill(sc, [(8, -20), (22, -20), (22, -6)])
    elif mark == 'list':
        for y in (-20, -13, -6):
            ln(sc, [(10, y), (22, y)], 3)
    else:
        ln(sc, [(8, -6), (22, -20)], 3.5)


@r('style_shaded', 'style_wireframe', 'style_hidden_edges', 'style_translucent')
def _style(sc):
    box(sc)
    n = sc.name
    top = [(0, -19), (17, -10), (0, -1), (-17, -10)]
    left = [(-17, -10), (0, -1), (0, 19), (-17, 10)]
    right = [(0, -1), (17, -10), (17, 10), (0, 19)]
    if n == 'style_shaded':
        fill(sc, top)
        fill(sc, left)
        outline(sc, right, 4)
    elif n == 'style_translucent':
        for f in (top, left, right):
            outline(sc, f, 3.5)
        sc.path(left, fill=CUR)
    else:
        for f in (top, left, right):
            outline(sc, f, 3.5)
        if n == 'style_hidden_edges':
            ln(sc, [(0, 6), (-17, -3)], 2.5, dash='2 3')


@r('help_about')
def _x(sc):
    _help(sc)
