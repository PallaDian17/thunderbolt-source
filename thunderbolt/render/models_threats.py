"""Things that shoot back: a machine-gun nest, a rocket launcher and the rocket it fires.

Ground models stand on y = 0 with their front towards -z, the way the missile comes from.
The rocket lies along z with its nose at +z, like the missile, and is turned to its line of flight.
"""
from __future__ import annotations

import math

from thunderbolt.render import palette as P
from thunderbolt.render.mesh import (Mesh, box, cone, cylinder, ellipsoid, merge, rotate, rotation_matrix, transform,
                                     translate, tube_x, tube_z)

NEST_RADIUS_M = 2.6
NEST_OPEN_BACK_DEG = 120          # the sandbags run this far round each side from the front; the back is open
BAG_STEP_DEG = 30
BAG_LAYER_M = 0.5
RAMP_ELEVATION_DEG = 37.0
RAMP_HALF_LENGTH_M = 3.0
ROCKET_RADIUS_M = 0.2


def _bag(angle_deg: float, layer: int) -> Mesh:
    """One sandbag of the ring, `angle_deg` round from the front, lying along the ring."""
    bag = rotate(ellipsoid(0.0, 0.0, 0.0, 0.78, 0.3, 0.42, P.SANDBAG), yaw=-angle_deg)
    a = math.radians(angle_deg)
    return translate(bag, math.sin(a) * NEST_RADIUS_M, 0.3 + layer * BAG_LAYER_M, -math.cos(a) * NEST_RADIUS_M)


def gun_nest() -> Mesh:
    """A horseshoe of sandbags, two bags high, with a tripod machine gun looking out over the front."""
    low = [_bag(a, 0) for a in range(-NEST_OPEN_BACK_DEG, NEST_OPEN_BACK_DEG + 1, BAG_STEP_DEG)]
    high = [_bag(a, 1) for a in range(-NEST_OPEN_BACK_DEG + 15, NEST_OPEN_BACK_DEG, BAG_STEP_DEG) if abs(a) > 20]
    floor = cylinder(0.0, 0.0, 0.0, NEST_RADIUS_M, 0.06, P.BURNT_EARTH, 10)
    legs = [transform(box(-0.04, 0.0, -0.04, 0.04, 1.3, 0.04, P.DARK), rotation_matrix(yaw_deg=yaw, pitch_deg=24.0),
                      (0.0, 0.06, -0.5)) for yaw in (0, 120, 240)]
    gun = box(-0.1, 1.2, -1.0, 0.1, 1.42, 0.2, P.PANZER_GREY)
    barrel = transform(cylinder(0.0, 0.0, 0.0, 0.06, 2.4, P.DARK, 6), rotation_matrix(pitch_deg=-72.0), (0.0, 1.32, -0.9))
    shield = box(-0.55, 1.0, -1.06, 0.55, 1.75, -1.0, P.PANZER_GREY)
    ammo = merge(box(0.5, 0.06, -0.3, 1.0, 0.4, 0.4, P.OLIVE_DARK), box(-1.2, 0.06, 0.2, -0.7, 0.36, 0.8, P.OLIVE_DARK))
    return merge(floor, *low, *high, *legs, gun, barrel, shield, ammo)


def _ramp() -> Mesh:
    """Launch rails with three rockets on them, lying flat along z with the noses towards -z."""
    half = RAMP_HALF_LENGTH_M
    rails = [box(x - 0.07, -0.08, -half, x + 0.07, 0.08, half, P.PANZER_GREY) for x in (-0.85, 0.85)]
    bars = [box(-0.85, -0.06, z - 0.06, 0.85, 0.06, z + 0.06, P.DARK) for z in (-half + 0.1, -1.0, 1.0, half - 0.1)]
    rockets = []
    for x in (-0.5, 0.0, 0.5):
        body = tube_z(-1.6, 1.9, x, 0.32, ROCKET_RADIUS_M, P.OLIVE_DARK, 8)
        nose = transform(cone(0.0, 0.0, 0.0, ROCKET_RADIUS_M, 0.75, P.RED, 8), rotation_matrix(pitch_deg=-90.0),
                         (x, 0.32, -1.6))
        rockets += [body, nose]
    return merge(*rails, *bars, *rockets)


def rocket_site() -> Mesh:
    """A wheeled launcher: three rockets on a ramp raised towards the front, on a carriage with outriggers."""
    carriage = box(-1.2, 0.55, -1.9, 1.2, 0.95, 2.3, P.PANZER_GREY)
    wheels = [tube_x(x0, x0 + 0.35, 0.5, z, 0.5, P.RUBBER, 10) for x0 in (-1.55, 1.2) for z in (-1.2, 1.5)]
    pads = [box(x - 0.3, 0.0, z - 0.3, x + 0.3, 0.12, z + 0.3, P.DARK) for x in (-2.0, 2.0) for z in (-2.2, 2.6)]
    arms = [box(min(x, x * 0.6), 0.12, z - 0.07, max(x, x * 0.6), 0.6, z + 0.07, P.PANZER_GREY)
            for x in (-2.0, 2.0) for z in (-2.2, 2.6)]
    ramp = translate(rotate(_ramp(), pitch=RAMP_ELEVATION_DEG), 0.0, 2.95, -0.3)
    props = [box(x - 0.08, 0.95, -1.75, x + 0.08, 3.7, -1.55, P.PANZER_GREY) for x in (-0.85, 0.85)]
    pivot = box(-0.95, 0.95, 1.7, 0.95, 1.5, 2.1, P.DARK)
    return merge(carriage, *wheels, *pads, *arms, ramp, *props, pivot)


def rocket() -> Mesh:
    """The enemy's rocket in flight: a grey dart with a red nose, four fins and a lit motor."""
    body = tube_z(-1.7, 1.2, 0.0, 0.0, ROCKET_RADIUS_M, P.PANZER_GREY, 8)
    nose = transform(cone(0.0, 0.0, 0.0, ROCKET_RADIUS_M, 0.8, P.RED, 8), rotation_matrix(pitch_deg=90.0), (0.0, 0.0, 1.2))
    motor = tube_z(-1.95, -1.7, 0.0, 0.0, 0.15, P.FLAME, 8)
    fins = [rotate(box(-0.025, 0.18, -1.7, 0.025, 0.6, -1.0, P.DARK), roll=angle) for angle in (0, 90, 180, 270)]
    return merge(body, nose, motor, *fins)
