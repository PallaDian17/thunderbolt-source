"""Buildings, fortifications and level furniture. Footprints centred on the origin, floor at y = 0."""
from __future__ import annotations

from thunderbolt.render import palette as P
from thunderbolt.render.mesh import (Mesh, box, cylinder, extrude, frustum, merge, pyramid, ring_xy, rotate, translate,
                                     wedge_x, wedge_z)


def bunker() -> Mesh:
    body = extrude([(-8.0, -6.0), (8.0, -6.0), (9.0, 0.0), (8.0, 6.0), (-8.0, 6.0), (-9.0, 0.0)], 0.0, 3.2, P.CONCRETE)
    cap = frustum(0.0, 3.2, 0.0, 8.5, 6.0, 1.4, P.CONCRETE_DARK, 6)
    slit = box(-5.0, 1.6, -6.3, 5.0, 2.2, -5.9, P.DARK)
    door = box(6.0, 0.0, 6.0, 7.6, 2.2, 6.3, P.DARK)
    return merge(body, cap, slit, door)


def uboat_pen() -> Mesh:
    body = box(-18.0, 0.0, -14.0, 18.0, 10.0, 14.0, P.CONCRETE)
    roof = box(-19.0, 10.0, -15.0, 19.0, 12.5, 15.0, P.CONCRETE_DARK)
    openings = [box(x - 4.0, 0.0, -14.4, x + 4.0, 7.5, -13.9, P.DARK) for x in (-11.0, 0.0, 11.0)]
    pillars = [box(x - 0.8, 0.0, -15.2, x + 0.8, 10.0, -14.0, P.CONCRETE_DARK) for x in (-16.5, -5.5, 5.5, 16.5)]
    return merge(body, roof, *openings, *pillars)


def dam() -> Mesh:
    wall = extrude([(-30.0, -1.5), (30.0, -1.5), (30.0, 4.5), (-30.0, 4.5)], 0.0, 22.0, P.CONCRETE)
    face = wedge_z(-30.0, 0.0, -7.0, 30.0, 22.0, -1.5, P.CONCRETE_DARK)
    road = box(-31.0, 22.0, -2.0, 31.0, 23.0, 5.0, P.CONCRETE_DARK)
    towers = [box(x - 2.0, 22.0, -2.5, x + 2.0, 27.0, 5.5, P.CONCRETE) for x in (-30.0, 0.0, 30.0)]
    return merge(wall, face, road, *towers)


def bridge() -> Mesh:
    deck = box(-22.0, 8.0, -3.0, 22.0, 9.2, 3.0, P.CONCRETE_DARK)
    piers = [box(x - 1.6, 0.0, -2.4, x + 1.6, 8.0, 2.4, P.CONCRETE) for x in (-14.0, 0.0, 14.0)]
    rails = merge(box(-22.0, 9.2, -3.0, 22.0, 10.2, -2.7, P.STEEL), box(-22.0, 9.2, 2.7, 22.0, 10.2, 3.0, P.STEEL))
    arches = [wedge_x(x - 5.0, 4.0, -2.2, x + 5.0, 8.0, 2.2, P.CONCRETE) for x in (-7.0, 7.0)]
    return merge(deck, *piers, rails, *arches)


def v2_bunker() -> Mesh:
    base = box(-12.0, 0.0, -10.0, 12.0, 5.0, 10.0, P.CONCRETE)
    dome = merge(frustum(0.0, 5.0, 0.0, 11.0, 8.0, 3.0, P.CONCRETE_DARK, 12),
                 frustum(0.0, 8.0, 0.0, 8.0, 4.0, 2.5, P.CONCRETE_DARK, 12),
                 frustum(0.0, 10.5, 0.0, 4.0, 0.0, 1.5, P.CONCRETE_DARK, 12))
    door = box(-4.0, 0.0, -10.4, 4.0, 4.5, -9.9, P.DARK)
    rocket = merge(cylinder(16.0, 0.0, 2.0, 0.85, 10.0, P.OLIVE_DARK, 10), frustum(16.0, 10.0, 2.0, 0.85, 0.0, 3.5, P.DARK, 10),
                   *[rotate(box(-0.05, 0.0, 0.9, 0.05, 2.4, 2.1, P.OLIVE_DARK), yaw=a) for a in (0, 90, 180, 270)])
    rocket = translate(rocket, 0.0, 0.0, 0.0)
    gantry = box(18.5, 0.0, 1.0, 19.3, 12.0, 3.0, P.STEEL)
    return merge(base, dome, door, rocket, gantry)


def ruin() -> Mesh:
    a = box(-8.0, 0.0, -5.0, -1.5, 5.5, 5.0, P.BRICK)
    b = box(1.0, 0.0, -5.0, 8.0, 3.0, 5.0, P.BRICK)
    stub = box(-8.0, 5.5, 2.0, -5.0, 8.5, 5.0, P.BRICK)
    rubble = merge(box(-2.0, 0.0, -6.0, 2.5, 1.2, -3.0, P.CONCRETE_DARK), box(0.0, 0.0, 5.0, 4.0, 0.8, 7.0, P.CONCRETE_DARK))
    return merge(a, b, stub, rubble)


WALL_PEAKS = 9


def wall() -> Mesh:
    """Unit cliff: 1 m wide, 1 m tall, 3 m thick. Broad overlapping peaks that read as a jagged rock
    ridge once the hazard scales it to its width, height and depth."""
    step = 1.0 / WALL_PEAKS
    peaks = []
    for i in range(WALL_PEAKS):
        x0 = -0.5 + i * step
        jitter = ((i * 37) % 11) / 11.0
        height = 0.6 + 0.4 * jitter
        apex = (x0 + step * (0.1 + 0.8 * jitter), 0.0, (jitter - 0.5) * 1.0)
        # peaks overlap their neighbours but never spill past the unit width (the collision box)
        peaks.append(pyramid(max(-0.5, x0 - step * 1.4), -1.5, min(0.5, x0 + step * 2.4), 1.5, 0.0, height,
                             P.CONCRETE, apex=apex))
    return merge(*peaks)


def ring() -> Mesh:
    """Unit hoop (radius 1) standing in the x-y plane."""
    return ring_xy(0.0, 0.0, 0.0, 1.0, 0.14, P.YELLOW, 18)


def cable() -> Mesh:
    """Unit-height balloon cable."""
    return box(-0.07, 0.0, -0.07, 0.07, 1.0, 0.07, P.DARK)


def boundary() -> Mesh:
    """Unit-length marker strip along +z; scaled to the level length."""
    return box(-0.6, 0.02, 0.0, 0.6, 0.25, 1.0, P.RED)


def block() -> Mesh:
    """Five-storey city tenement with a flat roof, a stair tower and window bands."""
    body = box(-9.0, 0.0, -7.0, 9.0, 15.0, 7.0, P.CONCRETE, top=P.CONCRETE_DARK)
    stair = box(-2.0, 15.0, -2.0, 2.0, 17.5, 2.0, P.CONCRETE_DARK)
    bands = [box(-9.15, y, -7.15, 9.15, y + 1.3, 7.15, P.WINDOW) for y in (2.2, 5.2, 8.2, 11.2)]
    return merge(body, stair, *bands)


def chimney() -> Mesh:
    """Factory stack on a brick boiler house."""
    house_ = box(-8.0, 0.0, -5.0, 8.0, 7.0, 5.0, P.SOOT_BRICK, top=P.DARK)
    stack = frustum(4.0, 7.0, 0.0, 1.9, 1.2, 31.0, P.SOOT_BRICK, 8, top=P.DARK)
    return merge(house_, stack)
