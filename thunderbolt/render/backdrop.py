"""Animated menu backdrop: a theme's sky and ground slowly scrolling under a fixed camera."""
from __future__ import annotations

import pygame

from thunderbolt import config
from thunderbolt.data.campaigns import Theme
from thunderbolt.render.ground import draw_ground
from thunderbolt.render.projector import CameraPose
from thunderbolt.render.sky import draw_sky

BACKDROP_SPEED = 40.0
FULL = 255


def draw_backdrop(surface: pygame.Surface, theme: Theme, t: float, dim: int = 110) -> None:
    cam = CameraPose(x=0.0, y=35.0, z=t * BACKDROP_SPEED)
    draw_sky(surface, theme)
    draw_ground(surface, theme, cam, config.DRAW_DISTANCE_M, 400.0)
    if dim > 0:
        # Darken in place. Multiplying every colour by (255 - dim) / 255 is what laying black over it at
        # that alpha comes to, without making and blending a second full-screen surface every frame.
        kept = max(0, FULL - dim)
        surface.fill((kept, kept, kept), special_flags=pygame.BLEND_RGB_MULT)
