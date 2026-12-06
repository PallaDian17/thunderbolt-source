"""Billboard sprites sorted far-to-near, scaled by depth and tinted toward the fog colour."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

import pygame

from thunderbolt import config
from thunderbolt.assets_loader import AssetLoader
from thunderbolt.render.projector import CameraPose, fog_factor, project

FOG_BUCKETS = 6
MAX_SPRITE_PX = 900
NEAR_CULL_M = 8.0     # anything closer than this is behind the missile and only clutters the view


@dataclass(frozen=True)
class Billboard:
    key: str
    x: float
    y: float                 # world y of the anchor point
    z: float
    width_m: float
    height_m: float | None = None     # None keeps the sprite's aspect ratio
    anchor: str = "bottom"            # 'bottom' or 'center'
    alpha: int = 255
    flip: bool = False


_fog_cache: dict[tuple, pygame.Surface] = {}


def _tinted(assets: AssetLoader, key: str, w_px: int, h_px: int | None, fog_colour: tuple,
            fog_bucket: int, flip: bool) -> pygame.Surface:
    cache_key = (key, w_px, h_px, fog_colour, fog_bucket, flip)
    cached = _fog_cache.get(cache_key)
    if cached is not None:
        return cached
    if h_px is None:
        sprite = assets.get_scaled_to_width(key, w_px)
    else:
        base = assets.get(key)
        sprite = pygame.transform.smoothscale(base, (max(2, w_px), max(2, h_px)))
    if flip:
        sprite = pygame.transform.flip(sprite, True, False)
    if fog_bucket > 0:
        t = fog_bucket / FOG_BUCKETS
        sprite = sprite.copy()
        k = int(255 * (1 - t))
        sprite.fill((k, k, k), special_flags=pygame.BLEND_RGB_MULT)
        sprite.fill((int(fog_colour[0] * t), int(fog_colour[1] * t), int(fog_colour[2] * t)),
                    special_flags=pygame.BLEND_RGB_ADD)
    if len(_fog_cache) > 4000:
        _fog_cache.clear()
    _fog_cache[cache_key] = sprite
    return sprite


def draw_billboards(surface: pygame.Surface, assets: AssetLoader, cam: CameraPose,
                    items: Iterable[Billboard], fog_colour: tuple, fog_distance: float,
                    horizon_y: float = config.HORIZON_Y) -> int:
    """Draw all billboards in depth order. Returns how many were drawn."""
    drawn = 0
    sw, sh = surface.get_size()
    for b in sorted(items, key=lambda it: -it.z):
        p = project(b.x, b.y, b.z, cam, cy=horizon_y)
        if p is None or p.depth < NEAR_CULL_M or p.depth > config.DRAW_DISTANCE_M * 1.3:
            continue
        fog_t = fog_factor(p.depth, fog_distance)
        if fog_t >= 1.0:
            continue
        w_px = int(b.width_m * p.scale)
        if w_px < 1 or w_px > MAX_SPRITE_PX:
            continue
        h_px = int(b.height_m * p.scale) if b.height_m is not None else None
        if h_px is not None and h_px > MAX_SPRITE_PX:
            continue
        sprite = _tinted(assets, b.key, max(2, w_px), h_px, fog_colour,
                         int(round(fog_t * (FOG_BUCKETS - 1))), b.flip)
        rect = sprite.get_rect()
        if b.anchor == "center":
            rect.center = (int(p.sx), int(p.sy))
        else:
            rect.midbottom = (int(p.sx), int(p.sy))
        if rect.right < 0 or rect.left > sw or rect.bottom < 0 or rect.top > sh:
            continue
        if b.alpha < 255:
            sprite = sprite.copy()
            sprite.set_alpha(b.alpha)
        surface.blit(sprite, rect)
        drawn += 1
    return drawn


def draw_world_line(surface: pygame.Surface, cam: CameraPose, a: tuple[float, float, float],
                    b: tuple[float, float, float], colour: tuple, width: int = 1,
                    horizon_y: float = config.HORIZON_Y) -> None:
    pa = project(*a, cam, cy=horizon_y)
    pb = project(*b, cam, cy=horizon_y)
    if pa is None or pb is None:
        return
    pygame.draw.line(surface, colour, (pa.sx, pa.sy), (pb.sx, pb.sy), width)


def draw_world_polygon(surface: pygame.Surface, cam: CameraPose,
                       points: Iterable[tuple[float, float, float]], colour: tuple,
                       horizon_y: float = config.HORIZON_Y) -> None:
    projected = [project(*pt, cam, cy=horizon_y) for pt in points]
    if any(p is None for p in projected) or len(projected) < 3:
        return
    pygame.draw.polygon(surface, colour, [(p.sx, p.sy) for p in projected])  # type: ignore[union-attr]
