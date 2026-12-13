"""Workshop icons: the Drawing workspace (sheets, views, annotations, tables)."""
import math

from workshop import A1, A2, A3, GAP, GUIDE, INK, OW, P1, P2, P3, SW, arc_arrow, arrow, badge, circle_pts, rrect_pts

R = {}


def r(*names):
    def deco(fn):
        for n in names:
            R[n] = fn
        return fn
    return deco


def sheet(sc, title=True):
    sc.path(rrect_pts(-24, -18, 24, 18, 1.5), fill=P1, stroke=INK, w=OW)
    if title:
        sc.path([(8, 10), (24, 10), (24, 18), (8, 18)], fill=P2, stroke=INK, w=2)


def view(sc, x, y, s=1.0, c=A3, fill=A1):
    """A small orthographic view: an L-shaped part outline."""
    pts = [(x - 8 * s, y - 7 * s), (x + 2 * s, y - 7 * s), (x + 2 * s, y - 1 * s), (x + 8 * s, y - 1 * s), (x + 8 * s, y + 7 * s), (x - 8 * s, y + 7 * s)]
    sc.path(pts, fill=fill, stroke=c, w=3)


def dim(sc, a, b, off=6, c=A3):
    sc.line([(a[0], a[1]), (a[0], a[1] - off)], GUIDE, 1.8)
    sc.line([(b[0], b[1]), (b[0], b[1] - off)], GUIDE, 1.8)
    arrow(sc, (a[0], a[1] - off + 2), (b[0], b[1] - off + 2), c, 2.4, 4.5, both=True)


@r('drawing_base_view', 'drawing_projected_view', 'drawing_view_auxiliary', 'drawing_view_pictorial', 'drawing_view_draft',
   'drawing_view_flat_pattern', 'drawing_section_view', 'drawing_detail_view', 'drawing_view_break', 'drawing_view_copy_to_sheet',
   'drawing_view_move_to_sheet', 'drawing_replace_model', 'drawing_sheet_sketch', 'drawing_resources', 'drawing_update', 'drawing_print',
   'drawing_image', 'drawing_check', 'drawing_align_views')
def _views(sc):
    n = sc.name.replace('drawing_', '')
    sheet(sc)
    if n == 'base_view':
        view(sc, -6, -2)
    elif n == 'projected_view':
        view(sc, -12, -6, 0.7, INK, P2)
        view(sc, 8, -6, 0.7)
        arrow(sc, (-3, -6), (0, -6), A3, 2.4, 4)
    elif n == 'view_auxiliary':
        view(sc, -12, -2, 0.7, INK, P2)
        sc.path([(2, 6), (10, -10), (18, -6), (10, 10)], fill=A1, stroke=A3, w=3)
    elif n == 'view_pictorial':
        sc.path([(-6, -12), (6, -6), (6, 8), (-6, 14), (-18, 8), (-18, -6)], fill=A1, stroke=A3, w=3)
        sc.line([(-18, -6), (-6, 0), (6, -6)], A3, 2.4)
        sc.line([(-6, 0), (-6, 14)], A3, 2.4)
    elif n == 'view_draft':
        sc.path([(-16, -10), (4, -10), (4, 8), (-16, 8)], fill=None, stroke=A3, w=3, dash='4 3')
        sc.line([(-12, 4), (-4, -6), (2, 2)], A3, 3)
    elif n == 'view_flat_pattern':
        sc.path([(-18, -4), (-10, -4), (-10, -12), (6, -12), (6, -4), (14, -4), (14, 4), (6, 4), (6, 12), (-10, 12), (-10, 4), (-18, 4)], fill=A1, stroke=A3, w=3)
        sc.line([(-10, -4), (-10, 4)], A3, 1.8)
        sc.line([(6, -4), (6, 4)], A3, 1.8)
    elif n == 'section_view':
        view(sc, -12, -2, 0.7, INK, P2)
        sc.path([(2, -8), (18, -8), (18, 6), (2, 6)], fill=A2, stroke=A3, w=3)
        for x in range(4, 18, 4):
            sc.line([(x, 6), (x + 4, -8)], A3, 1.6)
    elif n == 'detail_view':
        view(sc, -10, -2, 0.8, INK, P2)
        sc.ring(-4, 2, 5, A3, 2.4)
        sc.ring(10, -4, 9, A3, 3, fill=A1)
    elif n == 'view_break':
        sc.path([(-20, -6), (-4, -6), (-6, 0), (-4, 6), (-20, 6)], fill=A1, stroke=A3, w=3)
        sc.path([(4, -6), (20, -6), (20, 6), (4, 6), (2, 0)], fill=A1, stroke=A3, w=3)
    elif n in ('view_copy_to_sheet', 'view_move_to_sheet'):
        view(sc, -10, -2, 0.7)
        arrow(sc, (0, -2), (18, -2), A3, 3, 6)
        if n == 'view_copy_to_sheet':
            badge(sc, 'plus')
    elif n == 'replace_model':
        view(sc, -6, -2)
        badge(sc, 'flip')
    elif n == 'sheet_sketch':
        sc.line([(-16, 6), (-6, -8), (6, 2), (16, -6)], A3, 3)
    elif n == 'resources':
        for i in range(3):
            sc.path(rrect_pts(-16 + i * 4, -12 + i * 4, 2 + i * 4, 4 + i * 4, 1), fill=A1 if i == 2 else P2, stroke=INK, w=2)
    elif n == 'update':
        view(sc, -6, -2)
        badge(sc, 'refresh')
    elif n == 'print':
        view(sc, -6, -2)
        badge(sc, 'down')
    elif n == 'image':
        sc.path([(-18, -12), (4, -12), (4, 6), (-18, 6)], fill=A1, stroke=A3, w=2.4)
        sc.path([(-18, 6), (-10, -2), (-4, 3), (0, 0), (4, 4), (4, 6)], fill=A2)
    elif n == 'check':
        view(sc, -6, -2)
        badge(sc, 'check')
    elif n == 'align_views':
        view(sc, -12, -6, 0.6)
        view(sc, 10, -6, 0.6)
        sc.line([(-22, -6), (22, -6)], GUIDE, 2, dash='3 3')


@r('drawing_dimension', 'drawing_dimension_chain', 'drawing_dimension_suggest', 'drawing_dimension_tidy', 'drawing_model_dimensions',
   'drawing_align_annotations', 'drawing_space_annotations', 'drawing_hole_callout', 'drawing_chamfer_note', 'drawing_centre_mark',
   'drawing_leader', 'drawing_note', 'drawing_balloon', 'drawing_auto_balloon', 'drawing_datum', 'drawing_gdt', 'drawing_surface_texture',
   'drawing_hatch', 'drawing_weld')
def _annot(sc):
    n = sc.name.replace('drawing_', '')
    sheet(sc, title=False)
    if n.startswith('dimension') or n == 'model_dimensions':
        sc.path([(-16, 2), (14, 2), (14, 12), (-16, 12)], fill=P2, stroke=INK, w=2)
        if n == 'dimension_chain':
            dim(sc, (-16, 2), (-2, 2))
            dim(sc, (-2, 2), (14, 2))
        else:
            dim(sc, (-16, 2), (14, 2), 8)
        if n == 'dimension_suggest':
            badge(sc, 'star')
        elif n == 'dimension_tidy':
            badge(sc, 'check')
        elif n == 'model_dimensions':
            badge(sc, 'down')
        return
    if n in ('align_annotations', 'space_annotations'):
        for i, x in enumerate((-14, -2, 10)):
            sc.path(rrect_pts(x, -6 + (0 if n == 'align_annotations' else i * 3), x + 8, 0 + (0 if n == 'align_annotations' else i * 3), 1),
                    fill=A2, stroke=INK, w=2)
        sc.line([(-18, 4), (22, 4)], GUIDE, 2, dash='3 3')
        return
    if n == 'hole_callout':
        sc.ring(-8, 4, 6, INK, 2.4, fill=P2)
        sc.line([(-4, 0), (6, -10), (20, -10)], A3, 2.4)
        sc.line([(8, -13), (18, -13)], A3, 2)
        return
    if n == 'chamfer_note':
        sc.path([(-18, 12), (-18, -2), (-12, -8), (8, -8), (8, 12)], fill=P2, stroke=INK, w=2)
        sc.line([(-15, -5), (-4, -14), (14, -14)], A3, 2.4)
        return
    if n == 'centre_mark':
        sc.ring(0, 0, 10, INK, 2.4, fill=P2)
        sc.line([(-14, 0), (14, 0)], A3, 2.2, dash='6 2 2 2')
        sc.line([(0, -14), (0, 14)], A3, 2.2, dash='6 2 2 2')
        return
    if n in ('leader', 'note'):
        sc.path(rrect_pts(-4, -14, 20, -4, 1.5), fill=A1, stroke=A3, w=2.2)
        sc.line([(2, -10), (14, -10)], A3, 2)
        arrow(sc, (-4, -6), (-18, 10), A3, 2.4, 5)
        return
    if n in ('balloon', 'auto_balloon'):
        sc.ring(6, -6, 8, A3, 2.6, fill=GAP)
        sc.line([(0, 0), (-14, 12)], A3, 2.4)
        sc.dot(-14, 12, 2.2, A3)
        if n == 'auto_balloon':
            badge(sc, 'star')
        return
    if n in ('datum', 'gdt'):
        if n == 'datum':
            sc.path(rrect_pts(-6, -16, 8, -4, 1), fill=GAP, stroke=A3, w=2.4)
            sc.line([(1, -4), (1, 6)], A3, 2.4)
            sc.path([(-5, 12), (7, 12), (1, 6)], fill=A3)
        else:
            sc.path(rrect_pts(-20, -8, 20, 6, 1), fill=GAP, stroke=A3, w=2.4)
            for x in (-8, 6):
                sc.line([(x, -8), (x, 6)], A3, 2.2)
            sc.ring(-14, -1, 3.5, A3, 1.8)
        return
    if n == 'surface_texture':
        sc.line([(-14, 8), (-6, 14), (8, -10), (20, -10)], A3, 2.6)
        sc.line([(-18, 14), (14, 14)], INK, 2)
        return
    if n == 'hatch':
        sc.path([(-16, -10), (14, -10), (14, 10), (-16, 10)], fill=A1, stroke=A3, w=2.6)
        for x in range(-14, 16, 5):
            sc.line([(max(-16, x - 10), min(10, -10 + (x - (x - 10)) * 0 + 20) if False else 10), (x, -10)], A3, 1.6)
        return
    if n == 'weld':
        sc.line([(-18, 4), (10, 4)], A3, 2.4)
        sc.line([(10, 4), (18, -6)], A3, 2.4)
        sc.path([(-6, 4), (2, 4), (-2, -4)], fill=A3)


@r('drawing_parts_list', 'drawing_parts_renumber', 'drawing_revision_table', 'drawing_edit_table', 'drawing_revision', 'drawing_revision_tag',
   'drawing_issue_revision')
def _tables(sc):
    n = sc.name.replace('drawing_', '')
    sheet(sc, title=False)
    if n in ('parts_list', 'parts_renumber', 'revision_table', 'edit_table'):
        sc.path([(-16, -12), (18, -12), (18, 12), (-16, 12)], fill=GAP, stroke=INK, w=2.2)
        for y in (-4, 4):
            sc.line([(-16, y), (18, y)], INK, 1.8)
        sc.line([(-8, -12), (-8, 12)], INK, 1.8)
        sc.path([(-16, -12), (18, -12), (18, -4), (-16, -4)], fill=A2)
        if n == 'parts_renumber':
            badge(sc, 'refresh')
        elif n == 'edit_table':
            badge(sc, 'edit')
        return
    sc.path([(0, -14), (14, 10), (-14, 10)], fill=A1, stroke=A3, w=2.6)
    sc.line([(-3, 4), (0, -4), (3, 4)], A3, 2.2)
    if n == 'issue_revision':
        badge(sc, 'up')
    elif n == 'revision':
        badge(sc, 'plus')
