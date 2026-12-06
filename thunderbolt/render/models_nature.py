"""Trees, rocks, ridges and islets."""
from __future__ import annotations

import math

from thunderbolt.render import palette as P
from thunderbolt.render.mesh import (Face, Mesh, box, cone, cylinder, frustum, merge, oriented, pyramid, rotate, transform,
                                     rotation_matrix)

ISLET_SIDES = 11
ISLET_TOP_SHARE = 0.72       # of the radius: where the flat top ends and the shore starts to fall away
ISLET_FOOT_Y = -1.5          # the shore runs this far under the water, in units of the islet's height


def islet() -> Mesh:
    """Unit islet for things to stand on at sea: 1 m in radius, flat on top at y = 1, ragged at the shore.

    Scale x and z by the radius wanted and y by the height above the water. The colours are pale so
    the instance tint can make it rock or sand.
    """
    reach = [0.86 + 0.14 * ((i * 37) % ISLET_SIDES) / (ISLET_SIDES - 1) for i in range(ISLET_SIDES)]
    around = [2.0 * math.pi * i / ISLET_SIDES for i in range(ISLET_SIDES)]
    top = [(r * ISLET_TOP_SHARE * math.cos(a), 1.0, r * ISLET_TOP_SHARE * math.sin(a)) for r, a in zip(reach, around)]
    foot = [(r * math.cos(a), ISLET_FOOT_Y, r * math.sin(a)) for r, a in zip(reach, around)]
    faces = []
    for i in range(ISLET_SIDES):
        j = (i + 1) % ISLET_SIDES
        faces.append(Face((0, 1 + i, 1 + j), P.ISLET_TOP))
        faces.append(Face((1 + i, 1 + j, 1 + ISLET_SIDES + j, 1 + ISLET_SIDES + i), P.ISLET_SHORE))
    return oriented([(0.0, 1.0, 0.0), *top, *foot], faces, (0.0, -100.0, 0.0))


def palm() -> Mesh:
    trunk = transform(cylinder(0.0, 0.0, 0.0, 0.35, 8.0, P.TRUNK, 6), rotation_matrix(roll_deg=-8.0))
    top_x = 8.0 * 0.139
    fronds = []
    for yaw in range(0, 360, 60):
        frond = box(-0.9, -0.08, 0.0, 0.9, 0.08, 4.2, P.PALM_GREEN)
        fronds.append(transform(frond, rotation_matrix(yaw_deg=yaw, pitch_deg=-28.0), (top_x, 7.9, 0.0)))
    return merge(trunk, *fronds)


def pine(snow: bool = False) -> Mesh:
    trunk = cylinder(0.0, 0.0, 0.0, 0.3, 2.5, P.TRUNK, 6)
    tiers = [cone(0.0, 1.5, 0.0, 3.0, 4.0, P.PINE_DARK, 7), cone(0.0, 3.8, 0.0, 2.3, 3.5, P.PINE_GREEN, 7),
             cone(0.0, 5.8, 0.0, 1.5, 3.0, P.SNOW if snow else P.PINE_GREEN, 7)]
    return merge(trunk, *tiers)


def ridge() -> Mesh:
    main = pyramid(-35.0, -10.0, 35.0, 10.0, 0.0, 18.0, P.ROCK, apex=(-8.0, 0.0, 2.0))
    shoulder = pyramid(10.0, -8.0, 40.0, 8.0, 0.0, 11.0, P.ROCK)
    return merge(main, shoulder)


def oak() -> Mesh:
    """Broadleaf tree: a short trunk under a rounded three-tier crown."""
    trunk = cylinder(0.0, 0.0, 0.0, 0.42, 3.0, P.TRUNK, 6)
    crown = [frustum(0.0, 2.4, 0.0, 2.4, 3.6, 2.0, P.OAK_DARK, 7, cap=False),
             frustum(0.0, 4.4, 0.0, 3.6, 2.7, 2.2, P.OAK_GREEN, 7, cap=False),
             frustum(0.0, 6.6, 0.0, 2.7, 0.7, 1.5, P.OAK_GREEN, 7)]
    return merge(trunk, *crown)


def conifer_far(snow: bool = False) -> Mesh:
    """A pine seen from far away: a three-sided trunk and two bare cones with the pine's outline."""
    return merge(frustum(0.0, 0.0, 0.0, 0.4, 0.35, 1.4, P.TRUNK, 3, cap=False),
                 frustum(0.0, 1.2, 0.0, 3.0, 0.0, 5.0, P.PINE_DARK, 5, cap=False),
                 frustum(0.0, 4.4, 0.0, 2.0, 0.0, 4.4, P.SNOW if snow else P.PINE_GREEN, 5, cap=False))


def broadleaf_far() -> Mesh:
    """An oak seen from far away: a three-sided trunk under one faceted crown."""
    return merge(frustum(0.0, 0.0, 0.0, 0.45, 0.4, 1.8, P.TRUNK, 3, cap=False),
                 frustum(0.0, 1.6, 0.0, 2.6, 3.6, 2.8, P.OAK_DARK, 5, cap=False),
                 frustum(0.0, 4.4, 0.0, 3.6, 0.9, 3.6, P.OAK_GREEN, 5))


def palm_far() -> Mesh:
    trunk = frustum(0.9, 0.0, 0.0, 0.3, 0.25, 8.0, P.TRUNK, 4, cap=False)
    crown = frustum(1.1, 7.2, 0.0, 3.6, 0.3, 1.4, P.PALM_GREEN, 6, cap=False)
    return merge(trunk, crown)


def rock() -> Mesh:
    """A boulder about 3 m across, lopsided so that turning it gives variety."""
    return merge(pyramid(-1.8, -1.2, 1.5, 1.4, 0.0, 1.9, P.ROCK, apex=(-0.4, 0.0, 0.2)),
                 pyramid(0.2, -0.6, 2.4, 1.8, 0.0, 1.1, P.ROCK, apex=(1.4, 0.0, 0.7)))
