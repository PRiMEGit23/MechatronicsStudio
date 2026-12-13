"""Workshop icons: reference planes, axes, points and the origin."""
import math

from workshop import (A1, A2, A3, ACTIVE, GAP, GUIDE, INK, OW, P1, P2, P3, PASSIVE, SW, P, Solid, arrow, badge, box, circle_pts, cyl,
                      ellipse3, scene3d)

R = {}


def r(*names):
    def deco(fn):
        for n in names:
            R[n] = fn
        return fn
    return deco


def plane(sc, corners3, fill=A1, c=A3, w=2.6, dash=None):
    pts = [P(*q) for q in corners3]
    sc.path(pts, fill=fill, stroke=c, w=w, dash=dash)


def hplane(sc, z=0, s=16, fill=A1, c=A3, dash=None):
    plane(sc, [(-s, -s, z), (s, -s, z), (s, s, z), (-s, s, z)], fill, c, dash=dash)


def vplane(sc, x=0, s=14, h=24, fill=A1, c=A3, dash=None):
    plane(sc, [(x, -s, 0), (x, s, 0), (x, s, h), (x, -s, h)], fill, c, dash=dash)


def axis(sc, a, b, c=A3, w=SW):
    sc.line([P(*a), P(*b)], c, w)
    for q in (a, b):
        sc.dot(*P(*q), 2.4, c)


def ref_axis(sc, a, b):
    sc.line([P(*a), P(*b)], GUIDE, 2.2, dash='5 3')


@r('plane')
def _plane(sc):
    hplane(sc)


@r('plane_angle')
def _plane_angle(sc):
    hplane(sc, 0, 16, P1, GUIDE, '4 3')
    plane(sc, [(-16, -16, 0), (-16, 16, 0), (8, 16, 18), (8, -16, 18)])
    c = P(-16, 16, 0)
    sc.line([P(-6, 16, 0), P(-8, 16, 6)], A3, 2.4)


@r('plane_midplane')
def _midplane(sc):
    for x in (-14, 14):
        plane(sc, [(x, -12, 0), (x, 12, 0), (x, 12, 22), (x, -12, 22)], P1, GUIDE, dash='4 3')
    vplane(sc, 0, 12, 22)


@r('plane_three_points')
def _p3(sc):
    plane(sc, [(-16, -10, 0), (16, -14, 6), (14, 14, 16), (-14, 14, 6)])
    for q in ((-10, -6, 1.5), (12, -8, 6.5), (0, 10, 10)):
        sc.point(*P(*q))


@r('plane_axis_point', 'plane_tangent', 'plane_perpendicular', 'plane_two_edges', 'plane_square_to_line', 'plane_along_path', 'plane_auto')
def _plane_misc(sc):
    n = sc.name
    if n == 'plane_tangent':
        scene3d(sc, [cyl(0, 0, 0, 9, 20, PASSIVE)])
        plane(sc, [(9, -16, -2), (9, 16, -2), (9, 16, 22), (9, -16, 22)])
        return
    if n == 'plane_along_path':
        pts = [P(-18 + i * 3, 8 * math.sin(i / 2.5), 0) for i in range(13)]
        sc.line(pts, GUIDE, 2.4, dash='4 3')
        plane(sc, [(0, 8 * math.sin(6 / 2.5) - 10, -6), (0, 8 * math.sin(6 / 2.5) + 10, -6), (0, 8 * math.sin(6 / 2.5) + 10, 14), (0, 8 * math.sin(6 / 2.5) - 10, 14)])
        return
    if n == 'plane_perpendicular' or n == 'plane_square_to_line':
        ref_axis(sc, (-20, 0, 8), (20, 0, 8))
        vplane(sc, 0, 12, 18)
        sc.line([P(0, 0, 8), P(4, 0, 8)], A3, 2.6)
        return
    if n == 'plane_two_edges':
        scene3d(sc, [box(-14, -12, 0, 14, 12, 8, PASSIVE)])
        plane(sc, [(-14, 12, 8), (14, 12, 8), (14, -12, 22), (-14, -12, 22)])
        return
    if n == 'plane_auto':
        hplane(sc)
        badge(sc, 'star')
        return
    ref_axis(sc, (0, -18, 0), (0, 18, 0))
    plane(sc, [(-16, -14, 0), (-16, 14, 0), (10, 14, 16), (10, -14, 16)])
    sc.point(*P(10, 0, 16))


@r('axis', 'axis_two_points', 'axis_two_planes', 'axis_through_cylinder', 'axis_normal_to_face', 'axis_edge', 'axis_center_pole')
def _axis(sc):
    n = sc.name
    if n == 'axis_through_cylinder':
        scene3d(sc, [cyl(0, 0, 0, 9, 18, PASSIVE)])
        axis(sc, (0, 0, -6), (0, 0, 28))
        return
    if n == 'axis_two_planes':
        hplane(sc, 0, 16, P1, GUIDE, '4 3')
        vplane(sc, 0, 16, 20, P1, GUIDE, '4 3')
        axis(sc, (0, -18, 0), (0, 18, 0))
        return
    if n == 'axis_normal_to_face':
        scene3d(sc, [box(-14, -12, 0, 14, 12, 8, PASSIVE)])
        axis(sc, (0, 0, 8), (0, 0, 30))
        sc.point(*P(0, 0, 8))
        return
    if n == 'axis_edge':
        scene3d(sc, [box(-14, -12, 0, 14, 12, 12, PASSIVE)])
        axis(sc, (-20, 12, 12), (20, 12, 12))
        return
    if n == 'axis_two_points':
        axis(sc, (-16, -10, 0), (16, 10, 14))
        sc.point(*P(-16, -10, 0))
        sc.point(*P(16, 10, 14))
        return
    if n == 'axis_center_pole':
        sc.line([P(x, y, 0) for x, y in circle_pts(0, 0, 14, 40)], GUIDE, 2.4, dash='4 3')
        axis(sc, (0, 0, -4), (0, 0, 26))
        return
    axis(sc, (-18, -12, 0), (18, 12, 16))


@r('point', 'point_vertex', 'point_center', 'point_three_planes', 'point_two_edges', 'point_edge_plane', 'point_along_path')
def _point(sc):
    n = sc.name
    if n == 'point_vertex':
        scene3d(sc, [box(-14, -12, 0, 10, 10, 14, PASSIVE)])
        sc.point(*P(10, 10, 14))
        return
    if n == 'point_center':
        scene3d(sc, [cyl(0, 0, 0, 12, 10, PASSIVE)])
        sc.point(*P(0, 0, 10))
        return
    if n == 'point_three_planes':
        hplane(sc, 0, 14, P1, GUIDE, '4 3')
        vplane(sc, 0, 14, 18, P1, GUIDE, '4 3')
        plane(sc, [(-14, 0, 0), (14, 0, 0), (14, 0, 18), (-14, 0, 18)], P1, GUIDE, dash='4 3')
        sc.point(*P(0, 0, 0))
        return
    if n == 'point_two_edges':
        ref_axis(sc, (-18, 0, 4), (18, 0, 4))
        ref_axis(sc, (0, -18, 4), (0, 18, 4))
        sc.point(*P(0, 0, 4))
        return
    if n == 'point_edge_plane':
        hplane(sc, 0, 14, P1, GUIDE, '4 3')
        ref_axis(sc, (-6, -6, -14), (6, 6, 14))
        sc.point(*P(0, 0, 0))
        return
    if n == 'point_along_path':
        pts = [P(-18 + i * 3, 8 * math.sin(i / 2.5), 0) for i in range(13)]
        sc.line(pts, GUIDE, 2.4, dash='4 3')
        sc.point(*pts[7])
        return
    sc.ring(0, 0, 14, GUIDE, 2.2, fill=None)
    sc.line([(-20, 0), (-8, 0)], GUIDE, 2.2)
    sc.line([(8, 0), (20, 0)], GUIDE, 2.2)
    sc.line([(0, -20), (0, -8)], GUIDE, 2.2)
    sc.line([(0, 8), (0, 20)], GUIDE, 2.2)
    sc.point(0, 0)


@r('origin')
def _origin(sc):
    for q, c in (((20, 0, 0), A3), ((0, 20, 0), A2), ((0, 0, 20), INK)):
        arrow(sc, P(0, 0, 0), P(*q), c, 3.4, 6)
    sc.dot(*P(0, 0, 0), 4.2, INK)


@r('normal', 'reverse_normal')
def _normal(sc):
    plane(sc, [(-16, -14, 0), (16, -14, 0), (16, 14, 0), (-16, 14, 0)], P1, INK)
    if sc.name == 'reverse_normal':
        arrow(sc, P(0, 0, 22), P(0, 0, 1), A3, SW)
    else:
        arrow(sc, P(0, 0, 0), P(0, 0, 24), A3, SW)
    sc.dot(*P(0, 0, 0), 2.6, A3)


@r('infinite')
def _infinite(sc):
    pts = [(14 * math.sin(t) / (1 + math.cos(t) ** 2), 14 * math.sin(t) * math.cos(t) / (1 + math.cos(t) ** 2)) for t in
           [2 * math.pi * i / 60 for i in range(61)]]
    pts = [(y * 1.6, x * 0.9) for x, y in pts]
    sc.line(pts, A3, SW, dash='6 4')
