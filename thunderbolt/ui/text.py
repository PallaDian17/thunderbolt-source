"""Font loading and cached text rendering."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import pygame

FONT_DIR = Path(__file__).resolve().parents[2] / "assets" / "fonts"
FONT_FILE = FONT_DIR / "thunderbolt.ttf"


@lru_cache(maxsize=16)
def get_font(size: int, bold: bool = False) -> pygame.font.Font:
    """Return the game font at a size; falls back to pygame's default if the TTF is missing."""
    if not pygame.font.get_init():
        pygame.font.init()
    if FONT_FILE.exists():
        try:
            return pygame.font.Font(str(FONT_FILE), size)
        except pygame.error:
            pass
    font = pygame.font.Font(None, int(size * 1.25))
    font.set_bold(bold)
    return font


@lru_cache(maxsize=512)
def render_text(text: str, size: int, colour: tuple[int, int, int], bold: bool = False) -> pygame.Surface:
    return get_font(size, bold).render(text, True, colour)


def draw_text(surface: pygame.Surface, text: str, pos: tuple[int, int], size: int = 22,
              colour: tuple[int, int, int] = (240, 236, 220), anchor: str = "topleft",
              bold: bool = False, shadow: bool = False) -> pygame.Rect:
    """Draw text with an anchor name such as 'center', 'topright', 'midbottom'."""
    img = render_text(text, size, colour, bold)
    rect = img.get_rect(**{anchor: pos})
    if shadow:
        shade = render_text(text, size, (0, 0, 0), bold)
        surface.blit(shade, rect.move(2, 2))
    surface.blit(img, rect)
    return rect


def wrap_text(text: str, size: int, max_width: int) -> list[str]:
    """Greedy word wrap for a paragraph."""
    font = get_font(size)
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        trial = f"{current} {word}".strip()
        if font.size(trial)[0] <= max_width or not current:
            current = trial
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines
