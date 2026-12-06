"""Sky gradient per theme, cached. Night themes get a fixed star field."""
from __future__ import annotations

import random
from functools import lru_cache

import pygame

from thunderbolt import config
from thunderbolt.data.campaigns import Theme
from thunderbolt.render.projector import mix

STAR_COUNT = 140


@lru_cache(maxsize=16)
def _sky_surface(theme_key: str, top: tuple, bottom: tuple, stars: bool, w: int, h: int,
                 horizon: int) -> pygame.Surface:
    surf = pygame.Surface((w, h))
    for y in range(h):
        t = min(1.0, y / max(1, horizon)) if horizon > 0 else 1.0
        # ease so the band near the horizon is wider
        t = t * t * (3 - 2 * t)
        pygame.draw.line(surf, mix(top, bottom, t), (0, y), (w, y))
    if stars:
        rng = random.Random(hash(theme_key) & 0xFFFF)
        for _ in range(STAR_COUNT):
            x, y = rng.randrange(w), rng.randrange(int(horizon * 0.9))
            b = rng.randint(140, 240)
            surf.set_at((x, y), (b, b, min(255, b + 10)))
    return surf


def draw_sky(surface: pygame.Surface, theme: Theme, horizon_y: float = config.HORIZON_Y) -> None:
    sky = _sky_surface(theme.key, theme.sky_top, theme.sky_bottom, theme.stars,
                       surface.get_width(), int(horizon_y) + 2, int(horizon_y))
    surface.blit(sky, (0, 0))
