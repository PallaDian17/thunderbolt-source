"""Chase camera: sits behind and above the missile and looks along its flight path. After the hit it backs off to watch."""
from __future__ import annotations

import math

from thunderbolt import config
from thunderbolt.render.projector import CameraPose
from thunderbolt.world.missile import MissileState


def initial_camera(mx: float, my: float, mz: float) -> CameraPose:
    return CameraPose(x=mx, y=my + config.CAMERA_UP_M, z=mz - config.CAMERA_BACK_M)


Vec3 = tuple[float, float, float]
# Where the camera goes to watch an explosion, measured from the blast and scaled by its radius.
BLAST_VIEW_BACK_RADII = 2.6
BLAST_VIEW_BACK_MIN_M = 46.0
BLAST_VIEW_UP_RADII = 1.0
BLAST_VIEW_UP_MIN_M = 16.0
BLAST_LOOK_ABOVE_RADII = 0.45     # it looks at the middle of the fireball, not at the ground under it
BLAST_VIEW_RATE_PER_S = 3.2       # how briskly it gets there: about four fifths of the way in half a second


def _lerp(current: float, target: float, t: float) -> float:
    return current + (target - current) * t


def follow(cam: CameraPose, m: MissileState, lerp: float = config.CAMERA_LERP, turns: bool = True) -> CameraPose:
    """One fixed step of the chase camera. Pure: returns a new pose.

    The view direction eases toward the missile's heading and dive angle, so the point the missile
    is flying at stays on the same spot of the screen. The camera sits rigidly behind and above
    along that eased direction, which keeps the missile itself low in the frame and off the target.
    `turns=False` is for the 2D renderer, which cannot rotate its view: the camera then stays
    straight behind the missile, looking down the corridor.
    """
    yaw = _lerp(cam.yaw, m.yaw if turns else 0.0, lerp)
    pitch = _lerp(cam.pitch, m.pitch if turns else 0.0, lerp)
    bank = _lerp(cam.bank, -m.roll * config.CAMERA_ROLL_FRACTION, lerp)
    cy, sy = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    cp, sp = math.cos(math.radians(pitch)), math.sin(math.radians(pitch))
    back, up = config.CAMERA_BACK_M, config.CAMERA_UP_M
    x = m.x - sy * cp * back - sy * sp * up
    y = m.y - sp * back + cp * up
    z = m.z - cy * cp * back - cy * sp * up
    return CameraPose(x=x, y=max(config.CAMERA_MIN_HEIGHT_M, y), z=z, bank=bank, yaw=yaw, pitch=pitch)


def blast_vantage(yaw: float, blast: Vec3, radius: float, turns: bool = True) -> CameraPose:
    """Where the camera settles to watch a blast: back along its own heading, above, looking at the fireball."""
    back = max(BLAST_VIEW_BACK_MIN_M, radius * BLAST_VIEW_BACK_RADII)
    up = max(BLAST_VIEW_UP_MIN_M, radius * BLAST_VIEW_UP_RADII)
    heading = math.radians(yaw if turns else 0.0)
    x = blast[0] - math.sin(heading) * back
    y = max(config.CAMERA_MIN_HEIGHT_M, blast[1] + up)
    z = blast[2] - math.cos(heading) * back
    look_y = blast[1] + radius * BLAST_LOOK_ABOVE_RADII
    pitch = math.degrees(math.atan2(look_y - y, back)) if turns else 0.0
    return CameraPose(x=x, y=y, z=z, bank=0.0, yaw=yaw if turns else 0.0, pitch=pitch)


def watch_blast(cam: CameraPose, blast: Vec3, radius: float, dt: float, turns: bool = True) -> CameraPose:
    """One step of the camera after the missile has gone off: it eases out of the fireball to a vantage point.

    Pure: returns a new pose. The heading is kept, so the camera retreats the way the missile came and
    the blast stays ahead of it. `turns=False` is for the 2D renderer, which cannot rotate its view.
    """
    if radius <= 0:
        raise ValueError(f"blast radius must be positive, got {radius}")
    if dt < 0:
        raise ValueError(f"time step must not be negative, got {dt}")
    goal = blast_vantage(cam.yaw, blast, radius, turns)
    t = 1.0 - math.exp(-BLAST_VIEW_RATE_PER_S * dt)
    return CameraPose(x=_lerp(cam.x, goal.x, t), y=_lerp(cam.y, goal.y, t), z=_lerp(cam.z, goal.z, t),
                      bank=_lerp(cam.bank, 0.0, t), yaw=goal.yaw, pitch=_lerp(cam.pitch, goal.pitch, t))
