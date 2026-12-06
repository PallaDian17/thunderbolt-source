"""Light-space matrices for the cascaded shadow maps. Pure maths, no GPU."""
from __future__ import annotations

import math
from dataclasses import replace

import numpy as np

from thunderbolt.gpu.frame import ShadowRig
from thunderbolt.render.projector import CameraPose

RESOLUTION = 2048
CASCADE_FAR_M = (70.0, 280.0, 1100.0)   # view distance each cascade reaches
CENTRE_FRACTION = 0.6                   # the cascade box is centred this far along the view, as a fraction of far
RADIUS_FRACTION = 0.85                  # ... and is this wide, as a fraction of far
DEPTH_TOWARDS_SUN_M = 2600.0            # casters this far up-sun still reach the box (tall hills, low sun)
DEPTH_BEYOND_M = 400.0
MIN_SUN_ELEVATION = math.sin(math.radians(12.0))   # shadows never stretch further than this sun height allows
CASTER_REACH_M = 320.0                  # how far along the ground a tall object's shadow can fall


def _unit(v: np.ndarray) -> np.ndarray:
    return v / np.linalg.norm(v)


def shadow_sun(sun_dir: tuple[float, float, float]) -> np.ndarray:
    """Unit vector towards the light used for shadows: the sun, lifted clear of the horizon."""
    sun = _unit(np.asarray(sun_dir, dtype=np.float64))
    if sun[1] < MIN_SUN_ELEVATION:
        flat = math.hypot(sun[0], sun[2]) or 1.0
        scale = math.sqrt(1.0 - MIN_SUN_ELEVATION ** 2) / flat
        sun = np.array([sun[0] * scale, MIN_SUN_ELEVATION, sun[2] * scale])
    return sun


def view_forward(cam: CameraPose) -> np.ndarray:
    yaw, pitch = math.radians(cam.yaw), math.radians(cam.pitch)
    return np.array([math.sin(yaw) * math.cos(pitch), math.sin(pitch), math.cos(yaw) * math.cos(pitch)])


def cascade_centre(cam: CameraPose, far: float) -> np.ndarray:
    return np.array([cam.x, cam.y, cam.z]) + view_forward(cam) * far * CENTRE_FRACTION


def cascade_matrix(cam: CameraPose, sun_dir: tuple[float, float, float], far: float,
                   resolution: int = RESOLUTION) -> np.ndarray:
    """World -> shadow clip space (x, y in -1..1, depth 0..1 growing away from the sun).

    The box is snapped to whole shadow texels so the shadows do not shimmer as the camera moves.
    """
    sun = shadow_sun(sun_dir)
    right = _unit(np.cross(np.array([0.0, 1.0, 0.0]), sun))
    up = np.cross(sun, right)
    radius = far * RADIUS_FRACTION
    centre = cascade_centre(cam, far)
    texel = 2.0 * radius / resolution
    cx = math.floor(float(centre @ right) / texel) * texel
    cy = math.floor(float(centre @ up) / texel) * texel
    near = -float(centre @ sun) - DEPTH_TOWARDS_SUN_M
    depth = DEPTH_TOWARDS_SUN_M + radius + DEPTH_BEYOND_M
    m = np.eye(4)
    m[0, :3], m[0, 3] = right / radius, -cx / radius
    m[1, :3], m[1, 3] = up / radius, -cy / radius
    m[2, :3], m[2, 3] = -sun / depth, -near / depth
    return m


def depth_range(far: float) -> float:
    return DEPTH_TOWARDS_SUN_M + far * RADIUS_FRACTION + DEPTH_BEYOND_M


def texel_size(far: float, resolution: int = RESOLUTION) -> float:
    """Metres of ground covered by one shadow texel."""
    return 2.0 * far * RADIUS_FRACTION / resolution


def caster_z_range(cam: CameraPose, far: float) -> tuple[float, float]:
    """World z interval that can hold anything casting into this cascade."""
    centre_z = float(cascade_centre(cam, far)[2])
    reach = far * RADIUS_FRACTION + CASTER_REACH_M
    return centre_z - reach, centre_z + reach


def shadow_rig(cam: CameraPose, sun_dir: tuple[float, float, float]) -> ShadowRig:
    return ShadowRig(light_vp=tuple(cascade_matrix(cam, sun_dir, far) for far in CASCADE_FAR_M),
                     far=CASCADE_FAR_M, texel_m=tuple(texel_size(far) for far in CASCADE_FAR_M),
                     depth_range=tuple(depth_range(far) for far in CASCADE_FAR_M))


def cascades_due(frame_index: int, have_previous: bool = True) -> tuple[bool, ...]:
    """Which cascade maps to redraw this frame, nearest first.

    The nearest map follows the missile every frame. The two distant ones move by a fraction of a
    texel per frame, so they take turns, which halves the cost of drawing them.
    """
    if not have_previous:
        return (True,) * len(CASCADE_FAR_M)
    even = frame_index % 2 == 0
    return (True, even, not even)


def carry_over(fresh: ShadowRig, previous: ShadowRig | None, due: tuple[bool, ...]) -> ShadowRig:
    """The rig a frame is lit with: new matrices for the maps redrawn now, the earlier ones for the rest."""
    if previous is None:
        return fresh
    light_vp = tuple(new if redraw else old for new, old, redraw in zip(fresh.light_vp, previous.light_vp, due))
    return replace(fresh, light_vp=light_vp)
