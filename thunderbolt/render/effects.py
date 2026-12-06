"""Screen-space effects: shake, vignette, precipitation streaks, flash."""
from __future__ import annotations

import random
from dataclasses import dataclass, replace
from functools import lru_cache

import pygame

from thunderbolt import config


@dataclass(frozen=True)
class Shake:
    intensity: float = 0.0       # pixels
    decay: float = 6.0           # per second

    def step(self, dt: float) -> "Shake":
        return replace(self, intensity=max(0.0, self.intensity - self.intensity * self.decay * dt - 2 * dt))

    def bump(self, amount: float) -> "Shake":
        return replace(self, intensity=min(28.0, self.intensity + amount))

    def offset(self, rng: random.Random) -> tuple[int, int]:
        if self.intensity <= 0.2:
            return (0, 0)
        return (int(rng.uniform(-self.intensity, self.intensity)),
                int(rng.uniform(-self.intensity, self.intensity)))


@dataclass(frozen=True)
class Streak:
    x: float
    y: float
    speed: float
    length: float
    drift: float


@dataclass(frozen=True)
class Precipitation:
    kind: str                       # 'rain', 'snow', 'sand', 'fog', 'none'
    streaks: tuple[Streak, ...] = ()

    @staticmethod
    def create(kind: str, rng: random.Random, count: int = 90) -> "Precipitation":
        if kind not in ("rain", "snow", "sand"):
            return Precipitation(kind)
        streaks = tuple(Streak(rng.uniform(0, config.SCREEN_W), rng.uniform(0, config.SCREEN_H),
                               rng.uniform(380, 640) if kind == "rain" else rng.uniform(60, 140),
                               rng.uniform(10, 22) if kind == "rain" else rng.uniform(2, 4),
                               rng.uniform(-40, 40) if kind != "sand" else rng.uniform(300, 520))
                        for _ in range(count))
        return Precipitation(kind, streaks)

    def step(self, dt: float, wind_x: float) -> "Precipitation":
        if not self.streaks:
            return self
        out = []
        for s in self.streaks:
            x = s.x + (s.drift + wind_x * 12) * dt
            y = s.y + s.speed * dt
            if y > config.SCREEN_H:
                y -= config.SCREEN_H
            if x > config.SCREEN_W:
                x -= config.SCREEN_W
            elif x < 0:
                x += config.SCREEN_W
            out.append(replace(s, x=x, y=y))
        return replace(self, streaks=tuple(out))

    def draw(self, surface: pygame.Surface) -> None:
        if self.kind == "rain":
            for s in self.streaks:
                pygame.draw.line(surface, (200, 210, 230), (s.x, s.y), (s.x + s.drift * 0.03, s.y + s.length), 1)
        elif self.kind == "snow":
            for s in self.streaks:
                pygame.draw.circle(surface, (245, 245, 250), (int(s.x), int(s.y)), int(s.length))
        elif self.kind == "sand":
            for s in self.streaks:
                pygame.draw.line(surface, (222, 196, 140), (s.x, s.y), (s.x + 28, s.y + 3), 1)


@lru_cache(maxsize=4)
def _vignette(w: int, h: int, strength: int) -> pygame.Surface:
    """Radial darkening: built at 1/16 resolution with per-pixel alpha, then smooth-scaled."""
    small_w, small_h = max(8, w // 16), max(8, h // 16)
    small = pygame.Surface((small_w, small_h), pygame.SRCALPHA)
    cx, cy = (small_w - 1) / 2, (small_h - 1) / 2
    for y in range(small_h):
        for x in range(small_w):
            dx, dy = (x - cx) / cx, (y - cy) / cy
            d = min(1.0, (dx * dx + dy * dy) ** 0.5)
            t = max(0.0, (d - 0.45) / 0.55)
            small.set_at((x, y), (0, 0, 0, int(strength * t * t)))
    return pygame.transform.smoothscale(small, (w, h))


def draw_vignette(surface: pygame.Surface, strength: int = 140) -> None:
    surface.blit(_vignette(surface.get_width(), surface.get_height(), strength), (0, 0))


def draw_flash(surface: pygame.Surface, alpha: int, colour: tuple = (255, 240, 200)) -> None:
    if alpha <= 0:
        return
    # per-pixel alpha, so that over the transparent HUD canvas the flash stays a see-through tint of its
    # own colour; a whole-surface alpha there turns into an opaque dark sheet that hides the world
    flash = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
    flash.fill((*colour[:3], min(255, alpha)))
    surface.blit(flash, (0, 0))
