"""Real 4x4 camera matrices for the GPU renderer, matching the 2D projector's framing exactly.

Conventions: world x right, y up, z forward (a level camera with no yaw looks down +z). Column-vector maths:
clip = P @ V @ world. The projection carries a vertical lens shift so the horizon sits at
config.HORIZON_Y just as in render/projector.py; with zero bank both agree to the pixel.
"""
from __future__ import annotations

import math
from dataclasses import replace

import numpy as np

from thunderbolt import config
from thunderbolt.render.projector import CameraPose

NEAR_M = 0.5
FAR_M = 9000.0


def focal_scale() -> float:
    """f = 1 / tan(fov_y / 2), fixed by the design focal length so the FOV never depends on resolution."""
    return config.FOCAL_LENGTH_PX / (config.SCREEN_H / 2)


def horizon_shift() -> float:
    """NDC y of the horizon (y up): 0.16 for a horizon at 42% from the top."""
    return 2.0 * (0.5 - config.HORIZON_Y / config.SCREEN_H)


def projection(screen_w: int = config.SCREEN_W, screen_h: int = config.SCREEN_H,
               near: float = NEAR_M, far: float = FAR_M, shift: float | None = None) -> np.ndarray:
    f = focal_scale()
    aspect = screen_w / screen_h
    shift = horizon_shift() if shift is None else shift
    p = np.zeros((4, 4), dtype=np.float64)
    p[0, 0] = f / aspect
    p[1, 1] = f
    p[1, 2] = shift
    p[2, 2] = far / (far - near)
    p[2, 3] = -far * near / (far - near)
    p[3, 2] = 1.0
    return p


def view(cam: CameraPose) -> np.ndarray:
    """World -> camera: move the camera to the origin, turn to its heading and pitch, then roll by the bank."""
    t = np.eye(4)
    t[0, 3], t[1, 3], t[2, 3] = -cam.x, -cam.y, -cam.z
    yaw, pitch = math.radians(cam.yaw), math.radians(cam.pitch)
    cy, sy, cp, sp = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch)
    look = np.eye(4)
    look[0, :3] = (cy, 0.0, -sy)                  # camera right
    look[1, :3] = (-sy * sp, cp, -cy * sp)        # camera up
    look[2, :3] = (sy * cp, sp, cy * cp)          # camera forward
    a = math.radians(cam.bank)
    c, s = math.cos(a), math.sin(a)
    r = np.eye(4)
    r[0, 0], r[0, 1], r[1, 0], r[1, 1] = c, -s, s, c
    return r @ look @ t


def mirrored(cam: CameraPose, plane_y: float = 0.0) -> CameraPose:
    """The camera's own image in a level mirror at height plane_y (still water).

    Drawn through mirror_projection, what it sees is the reflection the real camera sees in that
    mirror, turned top to bottom. It is an ordinary camera, so faces keep their winding.
    """
    return replace(cam, y=2.0 * plane_y - cam.y, bank=-cam.bank, pitch=-cam.pitch)


def mirror_projection(screen_w: int = config.SCREEN_W, screen_h: int = config.SCREEN_H) -> np.ndarray:
    """The projection that goes with `mirrored`: the lens shift turned over with the picture."""
    return projection(screen_w, screen_h, shift=-horizon_shift())


def view_projection(cam: CameraPose, screen_w: int = config.SCREEN_W,
                    screen_h: int = config.SCREEN_H) -> np.ndarray:
    return projection(screen_w, screen_h) @ view(cam)


def project_point(vp: np.ndarray, x: float, y: float, z: float, screen_w: int = config.SCREEN_W,
                  screen_h: int = config.SCREEN_H) -> tuple[float, float, float] | None:
    """World point -> (sx, sy, depth_m). None when behind the near plane."""
    cx, cy, cz, cw = vp @ (x, y, z, 1.0)
    if cw < NEAR_M:
        return None
    ndc_x, ndc_y = cx / cw, cy / cw
    return ((ndc_x + 1) * 0.5 * screen_w, (1 - ndc_y) * 0.5 * screen_h, cw)


def to_gpu(matrix: np.ndarray) -> np.ndarray:
    """Column-major float32 copy, the layout WGSL mat4x4 expects."""
    return np.ascontiguousarray(matrix.T, dtype=np.float32)


def model_matrix(x: float, y: float, z: float, yaw: float = 0.0, pitch: float = 0.0,
                 roll: float = 0.0, scale: float | tuple[float, float, float] = 1.0) -> np.ndarray:
    """Translation * rotation(yaw, pitch, roll) * scale, matching render.mesh.rotation_matrix."""
    cy, sy = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    cp, sp = math.cos(math.radians(pitch)), math.sin(math.radians(pitch))
    cr, sr = math.cos(math.radians(roll)), math.sin(math.radians(roll))
    sx, sy_, sz = (scale, scale, scale) if isinstance(scale, (int, float)) else scale
    m = np.array([
        [cy * cr + sy * sp * sr, -cy * sr + sy * sp * cr, sy * cp, x],
        [cp * sr, cp * cr, -sp, y],
        [-sy * cr + cy * sp * sr, sy * sr + cy * sp * cr, cy * cp, z],
        [0.0, 0.0, 0.0, 1.0],
    ])
    m[:3, 0] *= sx
    m[:3, 1] *= sy_
    m[:3, 2] *= sz
    return m
