"""Perspective ground plane: banded strips scrolling with camera z, plus converging lateral lines."""
from __future__ import annotations

import pygame

from thunderbolt import config
from thunderbolt.data.campaigns import Theme
from thunderbolt.render.projector import CameraPose, fog_factor, ground_depth_at_row, mix, project

BAND_M = 20.0
FAR_ROW_DEPTH_M = 220.0   # beyond this, rows are drawn two at a time
LATERAL_GRID_M = 40.0
MAX_ROWS_PER_BAND_SKIP = 1


def draw_ground(surface: pygame.Surface, theme: Theme, cam: CameraPose, fog_distance: float,
                half_width: float, horizon_y: float = config.HORIZON_Y) -> None:
    w, h = surface.get_size()
    top = int(horizon_y) + 1
    pygame.draw.rect(surface, theme.fog, pygame.Rect(0, int(horizon_y), w, h - int(horizon_y)))
    nearest_depth = None
    sy = h - 1
    while sy >= top:
        depth = ground_depth_at_row(sy, cam, cy=horizon_y)
        if depth is None:
            sy -= 1
            continue
        if nearest_depth is None:
            nearest_depth = depth
        fog_t = fog_factor(depth, fog_distance)
        if fog_t >= 1.0:
            break  # everything above this row is pure fog already
        world_z = cam.z + depth
        base = theme.ground_a if int(world_z // BAND_M) % 2 == 0 else theme.ground_b
        if theme.water and int(world_z // 4) % 7 == 0:
            base = mix(base, (255, 255, 255), 0.08)
        step = 1 if depth < FAR_ROW_DEPTH_M else 2
        pygame.draw.line(surface, mix(base, theme.fog, fog_t), (0, sy), (w, sy), step)
        sy -= step
    if nearest_depth is None:
        return
    _draw_lateral_lines(surface, theme, cam, fog_distance, half_width, nearest_depth, horizon_y)
    _draw_boundary(surface, theme, cam, fog_distance, half_width, nearest_depth, horizon_y)


def _draw_lateral_lines(surface, theme, cam, fog_distance, half_width, near_depth, horizon_y) -> None:
    far_depth = min(fog_distance * 0.95, config.DRAW_DISTANCE_M)
    colour = mix(theme.grid, theme.fog, 0.45)
    start_x = -half_width - (cam.x % LATERAL_GRID_M)
    k = int(start_x // LATERAL_GRID_M)
    x = k * LATERAL_GRID_M
    while x <= half_width + LATERAL_GRID_M:
        wx = x
        near = project(wx, 0.0, cam.z + near_depth, cam, cy=horizon_y)
        far = project(wx, 0.0, cam.z + far_depth, cam, cy=horizon_y)
        if near and far and -200 < near.sx < surface.get_width() + 200:
            pygame.draw.line(surface, colour, (near.sx, near.sy), (far.sx, far.sy), 1)
        x += LATERAL_GRID_M


def _draw_boundary(surface, theme, cam, fog_distance, half_width, near_depth, horizon_y) -> None:
    """Dashed edge lines showing the playable lateral bounds."""
    colour = mix((220, 60, 50), theme.fog, 0.5)
    far_depth = min(fog_distance * 0.9, config.DRAW_DISTANCE_M)
    for side in (-half_width, half_width):
        near = project(side, 0.5, cam.z + near_depth, cam, cy=horizon_y)
        far = project(side, 0.5, cam.z + far_depth, cam, cy=horizon_y)
        if near and far:
            pygame.draw.line(surface, colour, (near.sx, near.sy), (far.sx, far.sy), 2)
