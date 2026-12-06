"""Shared UI drawing helpers: panels, bars, stars, buttons, key hints."""
from __future__ import annotations

import math

import pygame

from thunderbolt import config
from thunderbolt.ui.text import draw_text

Colour = tuple[int, int, int]


def draw_panel(surface: pygame.Surface, rect: pygame.Rect, fill: Colour = config.PAPER,
               border: Colour = config.INK, alpha: int = 235, width: int = 3) -> None:
    panel = pygame.Surface(rect.size, pygame.SRCALPHA)
    panel.fill((*fill, alpha))
    surface.blit(panel, rect.topleft)
    pygame.draw.rect(surface, border, rect, width)
    inner = rect.inflate(-10, -10)
    pygame.draw.rect(surface, border, inner, 1)


def draw_bar(surface: pygame.Surface, rect: pygame.Rect, frac: float, colour: Colour,
             back: Colour = (40, 42, 46), border: Colour = config.WHITE) -> None:
    pygame.draw.rect(surface, back, rect)
    fill = rect.copy()
    fill.width = max(0, int(rect.width * max(0.0, min(1.0, frac))))
    pygame.draw.rect(surface, colour, fill)
    pygame.draw.rect(surface, border, rect, 2)


def draw_star(surface: pygame.Surface, centre: tuple[int, int], size: int, filled: bool,
              colour: Colour = config.BRASS, empty: Colour = (90, 86, 70)) -> None:
    pts = []
    for i in range(10):
        r = size if i % 2 == 0 else size * 0.45
        a = -math.pi / 2 + i * math.pi / 5
        pts.append((centre[0] + math.cos(a) * r, centre[1] + math.sin(a) * r))
    pygame.draw.polygon(surface, colour if filled else empty, pts)
    pygame.draw.polygon(surface, config.INK, pts, 1)


def draw_stars(surface: pygame.Surface, centre: tuple[int, int], count: int, size: int = 12,
               gap: int | None = None) -> None:
    gap = gap or int(size * 2.4)
    start_x = centre[0] - gap
    for i in range(3):
        draw_star(surface, (start_x + i * gap, centre[1]), size, i < count)


def draw_button(surface: pygame.Surface, rect: pygame.Rect, label: str, selected: bool,
                enabled: bool = True, size: int = 22) -> None:
    fill = config.BRASS if selected else (60, 62, 66)
    if not enabled:
        fill = (50, 50, 52)
    pygame.draw.rect(surface, fill, rect, border_radius=4)
    pygame.draw.rect(surface, config.WHITE if selected else config.GREY, rect, 2, border_radius=4)
    colour = config.INK if selected else (config.WHITE if enabled else config.GREY)
    draw_text(surface, label, rect.center, size=size, colour=colour, anchor="center", bold=selected)


def draw_key_hints(surface: pygame.Surface, hints: list[tuple[str, str]], y: int | None = None,
                   size: int = 16) -> None:
    """Draw '[KEY] action' pairs along the bottom of the screen."""
    y = y if y is not None else config.SCREEN_H - 22
    text = "     ".join(f"[{k}] {v}" for k, v in hints)
    draw_text(surface, text, (config.SCREEN_W // 2, y), size=size, colour=config.GREY, anchor="center")


def draw_stencil_title(surface: pygame.Surface, text: str, pos: tuple[int, int], size: int = 64,
                       colour: Colour = config.WHITE) -> None:
    draw_text(surface, text, (pos[0] + 4, pos[1] + 4), size=size, colour=config.BLACK, anchor="center", bold=True)
    draw_text(surface, text, pos, size=size, colour=colour, anchor="center", bold=True)
