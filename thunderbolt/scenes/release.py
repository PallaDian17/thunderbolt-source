"""The drop, before and just after the missile leaves the bomber: where the bomber is and where the camera looks from.

Pure functions. The play scene owns the clock; these only say what the picture is at a given moment.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from thunderbolt.render.models_bomber import RACK_DROP_M
from thunderbolt.render.projector import CameraPose
from thunderbolt.world.missile import MissileState

# The camera before release, measured from the missile: out past the left engine, below the wings, behind
# the tail, so the whole bomber is in the picture with the missile under it.
VIEW_SIDE_M, VIEW_BELOW_M, VIEW_BACK_M = -12.5, -3.2, -15.0
LOOK_AHEAD_M, LOOK_ABOVE_M = 2.0, 1.4      # it looks at a point just ahead of the missile, between it and the belly
BLEND_S = 1.5                              # after release the view swings round to the chase camera in this time

BOMBER_HOLD_S = 0.45                       # it flies on level this long after letting go ...
BOMBER_EASE_S = 1.6                        # ... then takes this long to settle into its climb
BOMBER_CLIMB_M_S = 7.0
BOMBER_CLIMB_DEG = 7.0
BOMBER_BANK_DEG = -14.0                    # a gentle climbing turn to the left, out of the missile's way
BOMBER_SLIDE_M_S = -5.0


@dataclass(frozen=True)
class BomberPose:
    x: float
    y: float
    z: float
    climb_deg: float = 0.0      # nose up
    bank_deg: float = 0.0       # positive rolls the right wing up


def _smooth(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def bomber_pose(altitude: float, z: float, since_release: float | None) -> BomberPose:
    """Where the bomber is: carrying the missile at `altitude`, or `since_release` seconds after letting it go."""
    level = BomberPose(0.0, altitude + RACK_DROP_M, z)
    if since_release is None:
        return level
    if since_release < 0.0:
        raise ValueError(f"time since release must not be negative, got {since_release}")
    climbing = since_release - BOMBER_HOLD_S
    if climbing <= 0.0:
        return level
    eased = _smooth(climbing / BOMBER_EASE_S)
    # distance covered at a rate that eases from nothing to full: the integral of the eased rate
    run = climbing - BOMBER_EASE_S / 2.0 if climbing >= BOMBER_EASE_S else _eased_run(climbing)
    return BomberPose(BOMBER_SLIDE_M_S * run, level.y + BOMBER_CLIMB_M_S * run, z, BOMBER_CLIMB_DEG * eased,
                      BOMBER_BANK_DEG * eased)


def _eased_run(t: float) -> float:
    """Seconds' worth of full-rate travel after t seconds of easing in (the integral of smoothstep)."""
    u = t / BOMBER_EASE_S
    return BOMBER_EASE_S * (u ** 3 - u ** 4 / 2.0)


def release_camera(m: MissileState) -> CameraPose:
    """Beside and below the bomber, looking forward at the missile on its rack."""
    x, y, z = m.x + VIEW_SIDE_M, m.y + VIEW_BELOW_M, m.z + VIEW_BACK_M
    dx, dy, dz = m.x - x, m.y + LOOK_ABOVE_M - y, m.z + LOOK_AHEAD_M - z
    return CameraPose(x=x, y=y, z=z, bank=0.0, yaw=math.degrees(math.atan2(dx, dz)),
                      pitch=math.degrees(math.atan2(dy, math.hypot(dx, dz))))


def blend(a: CameraPose, b: CameraPose, t: float) -> CameraPose:
    """The pose a share t of the way from a to b, eased at both ends. t outside 0..1 is clamped."""
    if t <= 0.0:
        return a
    if t >= 1.0:
        return b
    k = _smooth(t)
    return CameraPose(x=a.x + (b.x - a.x) * k, y=a.y + (b.y - a.y) * k, z=a.z + (b.z - a.z) * k,
                      bank=a.bank + (b.bank - a.bank) * k, yaw=a.yaw + (b.yaw - a.yaw) * k,
                      pitch=a.pitch + (b.pitch - a.pitch) * k)


def view(chase: CameraPose, m: MissileState, since_release: float | None, turns: bool) -> CameraPose:
    """The camera for this moment of the drop. `turns=False` is the 2D renderer, which can only chase."""
    if not turns:
        return chase
    if since_release is None:
        return release_camera(m)
    return blend(release_camera(m), chase, since_release / BLEND_S)
