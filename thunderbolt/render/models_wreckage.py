"""What a hit leaves behind: a burn mark on the ground and the ruin of a building. Unit-sized, floor at y = 0."""
from __future__ import annotations

import math

from thunderbolt.render import palette as P
from thunderbolt.render.mesh import Mesh, box, disc_xz, frustum, merge, pyramid, quad, rotate, translate

SCORCH_TONGUES = 11
TONGUE_ROOT = (0.5, 0.24)        # radius where a tongue of soot leaves the mark, and its half-width in radians
TONGUE_TIP_HALF_WIDTH = 0.06     # radians: blunt, so the mark is a blot and not a star of spikes
# Broken walls of the ruin: (x0, z0, x1, z1, height). The plan is 2 x 1.44 with gaps blown in it.
WALL_STUBS = (
    (-1.00, 0.64, -0.35, 0.72, 0.38), (-0.35, 0.64, 0.25, 0.72, 0.14), (0.25, 0.64, 1.00, 0.72, 0.46),
    (-1.00, 0.05, -0.92, 0.64, 0.42), (-1.00, -0.40, -0.92, 0.05, 0.12),
    (0.92, -0.05, 1.00, 0.64, 0.24), (0.92, -0.72, 1.00, -0.42, 0.34),
    (-1.00, -0.72, -0.50, -0.64, 0.14), (0.35, -0.72, 1.00, -0.64, 0.28),
    (-0.20, -0.30, -0.12, 0.64, 0.20),
)
STUB_STEP = (0.4, 0.25)          # the broken end of a wall stands this share of its height, give or take
# Heaps of rubble: (x, z, half-width, height, colour).
RUBBLE = (
    (-0.45, 0.20, 0.32, 0.16, P.RUIN_WALL_SHADE), (0.38, 0.25, 0.28, 0.13, P.CHARRED), (0.10, -0.25, 0.36, 0.18, P.RUIN_WALL_SHADE),
    (-0.65, -0.80, 0.22, 0.09, P.CHARRED), (0.70, -0.85, 0.18, 0.08, P.RUIN_WALL_SHADE), (0.92, 0.15, 0.10, 0.06, P.CHARRED),
    (-0.05, 0.83, 0.20, 0.08, P.RUIN_WALL_SHADE), (-0.6, -0.2, 0.2, 0.1, P.SOOT),
)
# Fallen roof timbers: (x, y, z, length, yaw, pitch).
BEAMS = ((-0.30, 0.20, 0.10, 1.3, 25.0, 12.0), (0.40, 0.14, -0.10, 1.0, -40.0, -9.0), (0.05, 0.24, 0.32, 1.4, 80.0, 14.0),
         (-0.55, 0.09, -0.34, 0.8, -15.0, 6.0), (0.6, 0.12, 0.3, 0.9, 110.0, -8.0))


def _tongue(index: int) -> Mesh:
    """One tongue of soot thrown outward. Lengths differ, so the mark is a splash and not a plate."""
    jitter = ((index * 37) % 11) / 10.0
    around = 2.0 * math.pi * (index + 0.5 * jitter) / SCORCH_TONGUES
    radius, half_width = TONGUE_ROOT
    reach = 0.72 + 0.28 * jitter
    root = [(radius * math.cos(around + side), 0.04, radius * math.sin(around + side)) for side in (-half_width, half_width)]
    tip = [(reach * math.cos(around + side), 0.04, reach * math.sin(around + side))
           for side in (TONGUE_TIP_HALF_WIDTH, -TONGUE_TIP_HALF_WIDTH)]
    return quad(root[0], root[1], tip[0], tip[1], P.BURNT_EARTH, double_sided=True)


def scorch() -> Mesh:
    """Unit burn mark, 1 m in radius and a few centimetres thick. Scale it in x and z only."""
    burnt = disc_xz(0.0, 0.06, 0.0, 0.62, P.BURNT_EARTH, 16)
    soot = disc_xz(0.0, 0.09, 0.0, 0.42, P.SOOT, 14)
    lip = frustum(0.0, 0.0, 0.0, 0.3, 0.2, 0.3, P.CHARRED, 12, cap=False)
    pit = disc_xz(0.0, 0.12, 0.0, 0.2, P.DARK, 12)
    return merge(*[_tongue(index) for index in range(SCORCH_TONGUES)], burnt, soot, lip, pit)


def _wall_stub(x0: float, z0: float, x1: float, z1: float, height: float, index: int) -> Mesh:
    """A length of wall broken off in two steps, with a jagged tooth of masonry left on the taller one."""
    colour = P.RUIN_WALL if index % 2 == 0 else P.RUIN_WALL_SHADE
    cut = 0.35 + 0.3 * ((index * 5) % 7) / 6.0
    low = height * (STUB_STEP[0] + STUB_STEP[1] * ((index * 3) % 5) / 4.0)
    along_x = (x1 - x0) > (z1 - z0)
    mid = (x0 + (x1 - x0) * cut) if along_x else (z0 + (z1 - z0) * cut)
    first, second = (height, low) if index % 2 == 0 else (low, height)
    if along_x:
        pieces = [(x0, z0, mid, z1, first), (mid, z0, x1, z1, second)]
    else:
        pieces = [(x0, z0, x1, mid, first), (x0, mid, x1, z1, second)]
    tall = max(pieces, key=lambda piece: piece[4])
    apex = (tall[0] + (tall[2] - tall[0]) * cut, 0.0, tall[1] + (tall[3] - tall[1]) * cut)
    tooth = pyramid(tall[0], tall[1], tall[2], tall[3], tall[4], 0.05 + 0.01 * (index % 4), colour, apex=apex)
    return merge(*[box(a, 0.0, b, c, top, d, colour) for a, b, c, d, top in pieces], tooth)


def _beam(x: float, y: float, z: float, length: float, yaw: float, pitch: float) -> Mesh:
    timber = box(-length / 2.0, -0.025, -0.03, length / 2.0, 0.025, 0.03, P.SOOT)
    return translate(rotate(timber, yaw=yaw, pitch=pitch), x, y, z)


def wreck() -> Mesh:
    """Unit ruin of a building, as wide as its footprint is. Scale it by the footprint of what stood there.

    The masonry is pale so the instance tint can make it the plank, stone or plaster of the building it was.
    """
    floor = box(-0.99, 0.0, -0.71, 0.99, 0.03, 0.71, P.SOOT)     # inside the walls, so their feet do not flicker
    walls = [_wall_stub(*stub, index) for index, stub in enumerate(WALL_STUBS)]
    rubble = [pyramid(x - half, z - half, x + half, z + half, 0.0, height, colour,
                      apex=(x + half * 0.3, 0.0, z - half * 0.2)) for x, z, half, height, colour in RUBBLE]
    beams = [_beam(*beam) for beam in BEAMS]
    return merge(floor, *walls, *rubble, *beams)
