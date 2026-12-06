"""Pure perspective-projection math. No pygame dependency so it tests anywhere."""
from __future__ import annotations

from dataclasses import dataclass

from thunderbolt import config


@dataclass(frozen=True)
class CameraPose:
    x: float
    y: float
    z: float
    bank: float = 0.0   # degrees of roll about the view axis
    yaw: float = 0.0    # degrees, positive looks right. The 2D projector ignores yaw and pitch.
    pitch: float = 0.0  # degrees, positive looks up


@dataclass(frozen=True)
class Projected:
    sx: float
    sy: float
    scale: float   # pixels per world metre at this depth
    depth: float   # metres in front of the camera


def project(px: float, py: float, pz: float, cam: CameraPose,
            focal: float = config.FOCAL_LENGTH_PX,
            cx: float = config.SCREEN_W / 2, cy: float = config.HORIZON_Y,
            near: float = config.NEAR_CLIP_M) -> Projected | None:
    """Project a world point to the screen. Returns None if it is behind the near plane."""
    depth = pz - cam.z
    if depth < near:
        return None
    scale = focal / depth
    return Projected(sx=cx + (px - cam.x) * scale, sy=cy - (py - cam.y) * scale,
                     scale=scale, depth=depth)


def ground_depth_at_row(sy: float, cam: CameraPose, focal: float = config.FOCAL_LENGTH_PX,
                        cy: float = config.HORIZON_Y) -> float | None:
    """Depth (metres ahead of the camera) of the ground plane (y=0) seen at screen row sy.
    Returns None for rows at or above the horizon."""
    dy = sy - cy
    if dy <= 0 or cam.y <= config.GROUND_Y:
        return None
    return (cam.y - config.GROUND_Y) * focal / dy


def fog_factor(depth: float, fog_distance: float) -> float:
    """0 = clear, 1 = fully fogged. Quadratic ramp starting at 35% of the fog distance."""
    if fog_distance <= 0:
        return 0.0
    start = fog_distance * 0.35
    if depth <= start:
        return 0.0
    t = (depth - start) / max(1e-6, fog_distance - start)
    return min(1.0, t * t)


def mix(c1: tuple[int, int, int], c2: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    return (int(c1[0] + (c2[0] - c1[0]) * t), int(c1[1] + (c2[1] - c1[1]) * t),
            int(c1[2] + (c2[2] - c1[2]) * t))
