"""Procedural placeholder sprites. Used whenever a manifest PNG is missing, so the game
always has something to draw. Each builder returns an RGBA Surface of the requested size."""
from __future__ import annotations

import math
from typing import Callable

import pygame

Colour = tuple[int, int, int]
Builder = Callable[[int, int], pygame.Surface]

STEEL = (108, 112, 118)
DARK_STEEL = (66, 70, 76)
OLIVE = (98, 104, 62)
DARK_OLIVE = (62, 66, 40)
SAND = (206, 180, 120)
CANVAS = (176, 160, 118)
RED = (190, 52, 40)
WHITE = (236, 232, 220)
NAVY = (54, 64, 80)
HULL = (84, 88, 96)
CONCRETE = (150, 146, 136)
DARK_CONCRETE = (96, 94, 88)
WOOD = (120, 86, 48)
GREEN = (62, 110, 58)
DARK_GREEN = (34, 70, 38)
BALLOON = (196, 196, 190)
FIRE = (248, 160, 48)
SMOKE = (70, 68, 66)


def _surf(w: int, h: int) -> pygame.Surface:
    return pygame.Surface((w, h), pygame.SRCALPHA)


def _rect(s: pygame.Surface, colour: Colour, x: float, y: float, w: float, h: float) -> None:
    pygame.draw.rect(s, colour, pygame.Rect(int(x), int(y), max(1, int(w)), max(1, int(h))))


def _outline(s: pygame.Surface, colour: Colour = (20, 20, 22)) -> pygame.Surface:
    """Add a 1px dark outline around opaque pixels (cheap cartoon look)."""
    mask = pygame.mask.from_surface(s)
    outline = mask.outline()
    if len(outline) > 2:
        pygame.draw.lines(s, colour, True, outline, 1)
    return s


def missile(w: int, h: int) -> pygame.Surface:
    """Rear view: round body, four fins, exhaust glow."""
    s = _surf(w, h)
    cx, cy = w / 2, h / 2
    r = min(w, h) * 0.22
    fin = min(w, h) * 0.46
    for ang in (45, 135, 225, 315):
        a = math.radians(ang)
        tip = (cx + math.cos(a) * fin, cy + math.sin(a) * fin)
        left = (cx + math.cos(a + 0.5) * r, cy + math.sin(a + 0.5) * r)
        right = (cx + math.cos(a - 0.5) * r, cy + math.sin(a - 0.5) * r)
        pygame.draw.polygon(s, DARK_OLIVE, (left, tip, right))
    pygame.draw.circle(s, OLIVE, (cx, cy), r)
    pygame.draw.circle(s, FIRE, (cx, cy), r * 0.62)
    pygame.draw.circle(s, WHITE, (cx, cy), r * 0.3)
    return _outline(s)


def bomber(w: int, h: int) -> pygame.Surface:
    s = _surf(w, h)
    _rect(s, DARK_STEEL, 0, h * 0.45, w, h * 0.08)                 # wing
    _rect(s, STEEL, w * 0.44, h * 0.3, w * 0.12, h * 0.4)          # fuselage
    _rect(s, DARK_STEEL, w * 0.47, h * 0.05, w * 0.06, h * 0.3)    # tail fin
    for x in (0.2, 0.33, 0.67, 0.8):
        _rect(s, STEEL, w * x - w * 0.03, h * 0.38, w * 0.06, h * 0.2)
    return _outline(s)


def depot(w: int, h: int) -> pygame.Surface:
    s = _surf(w, h)
    _rect(s, DARK_CONCRETE, 0, h * 0.35, w, h * 0.65)
    pygame.draw.polygon(s, (170, 70, 50), ((0, h * 0.35), (w / 2, h * 0.05), (w, h * 0.35)))
    _rect(s, (60, 48, 36), w * 0.4, h * 0.6, w * 0.2, h * 0.4)
    return _outline(s)


def tent(w: int, h: int) -> pygame.Surface:
    s = _surf(w, h)
    pygame.draw.polygon(s, CANVAS, ((0, h), (w / 2, h * 0.15), (w, h)))
    pygame.draw.polygon(s, (140, 126, 90), ((w * 0.35, h), (w / 2, h * 0.45), (w * 0.65, h)))
    return _outline(s)


def fuel_dump(w: int, h: int) -> pygame.Surface:
    s = _surf(w, h)
    cols = 3
    bw = w / cols
    for i in range(cols):
        _rect(s, (150, 60, 40) if i % 2 else (120, 120, 110), i * bw + 2, h * 0.3, bw - 4, h * 0.7)
        _rect(s, (40, 40, 40), i * bw + 2, h * 0.3, bw - 4, h * 0.08)
    return _outline(s)


def truck(w: int, h: int) -> pygame.Surface:
    s = _surf(w, h)
    _rect(s, CANVAS, w * 0.3, h * 0.2, w * 0.7, h * 0.5)       # canvas back
    _rect(s, OLIVE, 0, h * 0.35, w * 0.32, h * 0.35)            # cab
    _rect(s, (120, 170, 200), w * 0.05, h * 0.4, w * 0.2, h * 0.15)
    for x in (0.12, 0.5, 0.82):
        pygame.draw.circle(s, (30, 30, 30), (w * x, h * 0.8), h * 0.14)
    return _outline(s)


def halftrack(w: int, h: int) -> pygame.Surface:
    s = _surf(w, h)
    _rect(s, DARK_OLIVE, w * 0.25, h * 0.3, w * 0.75, h * 0.4)
    _rect(s, OLIVE, 0, h * 0.4, w * 0.3, h * 0.3)
    _rect(s, (30, 30, 30), w * 0.3, h * 0.68, w * 0.68, h * 0.22)
    pygame.draw.circle(s, (30, 30, 30), (w * 0.12, h * 0.8), h * 0.14)
    return _outline(s)


def tank(w: int, h: int) -> pygame.Surface:
    s = _surf(w, h)
    _rect(s, (40, 40, 40), 0, h * 0.6, w, h * 0.3)
    _rect(s, DARK_OLIVE, w * 0.05, h * 0.4, w * 0.9, h * 0.25)
    _rect(s, OLIVE, w * 0.3, h * 0.2, w * 0.4, h * 0.25)
    _rect(s, DARK_STEEL, w * 0.65, h * 0.28, w * 0.35, h * 0.06)
    return _outline(s)


def ship(w: int, h: int) -> pygame.Surface:
    s = _surf(w, h)
    pygame.draw.polygon(s, HULL, ((0, h * 0.6), (w * 0.08, h), (w * 0.92, h), (w, h * 0.6)))
    _rect(s, (130, 130, 130), w * 0.35, h * 0.3, w * 0.3, h * 0.32)
    _rect(s, (60, 60, 60), w * 0.55, h * 0.1, w * 0.06, h * 0.25)
    return _outline(s)


def battleship(w: int, h: int) -> pygame.Surface:
    s = _surf(w, h)
    pygame.draw.polygon(s, NAVY, ((0, h * 0.62), (w * 0.05, h), (w * 0.95, h), (w, h * 0.62)))
    _rect(s, HULL, w * 0.3, h * 0.35, w * 0.4, h * 0.3)
    _rect(s, (90, 90, 96), w * 0.45, h * 0.12, w * 0.1, h * 0.3)
    for x in (0.12, 0.8):
        _rect(s, DARK_STEEL, w * x, h * 0.5, w * 0.1, h * 0.12)
        _rect(s, DARK_STEEL, w * x + w * 0.1, h * 0.52, w * 0.08, h * 0.03)
    return _outline(s)


def carrier(w: int, h: int) -> pygame.Surface:
    s = _surf(w, h)
    pygame.draw.polygon(s, NAVY, ((0, h * 0.55), (w * 0.05, h), (w * 0.95, h), (w, h * 0.55)))
    _rect(s, (70, 72, 78), 0, h * 0.45, w, h * 0.12)
    _rect(s, HULL, w * 0.6, h * 0.2, w * 0.15, h * 0.27)
    for i in range(6):
        _rect(s, (210, 200, 60), w * (0.1 + i * 0.14), h * 0.5, w * 0.06, h * 0.02)
    return _outline(s)


def bunker(w: int, h: int) -> pygame.Surface:
    s = _surf(w, h)
    pygame.draw.polygon(s, CONCRETE, ((0, h), (w * 0.1, h * 0.3), (w * 0.9, h * 0.3), (w, h)))
    _rect(s, (30, 30, 30), w * 0.35, h * 0.55, w * 0.3, h * 0.12)
    _rect(s, DARK_CONCRETE, 0, h * 0.9, w, h * 0.1)
    return _outline(s)


def uboat_pen(w: int, h: int) -> pygame.Surface:
    s = _surf(w, h)
    _rect(s, CONCRETE, 0, h * 0.2, w, h * 0.8)
    for i in range(3):
        pygame.draw.rect(s, (24, 28, 36), pygame.Rect(int(w * (0.08 + i * 0.3)), int(h * 0.5),
                                                        int(w * 0.22), int(h * 0.5)),
                         border_top_left_radius=int(w * 0.1), border_top_right_radius=int(w * 0.1))
    return _outline(s)


def dam(w: int, h: int) -> pygame.Surface:
    s = _surf(w, h)
    _rect(s, CONCRETE, 0, 0, w, h)
    for i in range(1, 6):
        _rect(s, DARK_CONCRETE, w * i / 6 - 2, 0, 3, h)
    _rect(s, (40, 80, 120), 0, h * 0.85, w, h * 0.15)
    return _outline(s)


def bridge(w: int, h: int) -> pygame.Surface:
    s = _surf(w, h)
    _rect(s, DARK_STEEL, 0, h * 0.45, w, h * 0.1)
    for i in range(5):
        _rect(s, DARK_STEEL, w * (0.1 + i * 0.2), h * 0.45, w * 0.04, h * 0.55)
    for i in range(4):
        pygame.draw.line(s, STEEL, (w * (0.12 + i * 0.2), h * 0.45), (w * (0.3 + i * 0.2), h * 0.1), 3)
        pygame.draw.line(s, STEEL, (w * (0.12 + i * 0.2), h * 0.1), (w * (0.3 + i * 0.2), h * 0.45), 3)
    return _outline(s)


def train(w: int, h: int) -> pygame.Surface:
    s = _surf(w, h)
    _rect(s, (40, 40, 44), 0, h * 0.3, w, h * 0.5)
    _rect(s, (90, 30, 30), w * 0.72, h * 0.15, w * 0.28, h * 0.65)   # locomotive cab
    pygame.draw.circle(s, (60, 60, 66), (w * 0.86, h * 0.45), h * 0.22)
    _rect(s, (30, 30, 30), w * 0.9, h * 0.0, w * 0.06, h * 0.25)
    for x in (0.1, 0.3, 0.5, 0.8):
        pygame.draw.circle(s, (20, 20, 20), (w * x, h * 0.85), h * 0.1)
    return _outline(s)


def v2_bunker(w: int, h: int) -> pygame.Surface:
    s = _surf(w, h)
    _rect(s, DARK_CONCRETE, 0, h * 0.4, w, h * 0.6)
    pygame.draw.polygon(s, WHITE, ((w * 0.5, 0), (w * 0.42, h * 0.3), (w * 0.58, h * 0.3)))
    _rect(s, (40, 40, 40), w * 0.44, h * 0.3, w * 0.12, h * 0.4)
    _rect(s, (24, 24, 28), w * 0.1, h * 0.6, w * 0.3, h * 0.4)
    return _outline(s)


def balloon(w: int, h: int) -> pygame.Surface:
    s = _surf(w, h)
    pygame.draw.ellipse(s, BALLOON, pygame.Rect(0, 0, w, int(h * 0.7)))
    for x in (0.25, 0.5, 0.75):
        pygame.draw.line(s, (120, 120, 118), (w * x, 0), (w * x, h * 0.7), 1)
    pygame.draw.polygon(s, (170, 170, 166), ((w * 0.1, h * 0.35), (0, h * 0.75), (w * 0.3, h * 0.6)))
    pygame.draw.line(s, (30, 30, 30), (w / 2, h * 0.7), (w / 2, h), 2)
    return _outline(s)


def flak_gun(w: int, h: int) -> pygame.Surface:
    s = _surf(w, h)
    _rect(s, DARK_OLIVE, w * 0.1, h * 0.6, w * 0.8, h * 0.3)
    pygame.draw.line(s, DARK_STEEL, (w * 0.5, h * 0.6), (w * 0.75, h * 0.05), max(2, int(w * 0.08)))
    _rect(s, SAND, 0, h * 0.85, w, h * 0.15)
    return _outline(s)


def flak_puff(w: int, h: int) -> pygame.Surface:
    s = _surf(w, h)
    cx, cy = w / 2, h / 2
    pygame.draw.circle(s, (40, 38, 36), (cx, cy), w * 0.48)
    pygame.draw.circle(s, SMOKE, (cx * 0.85, cy * 0.9), w * 0.3)
    pygame.draw.circle(s, (110, 106, 100), (cx * 1.15, cy * 0.8), w * 0.22)
    pygame.draw.circle(s, FIRE, (cx, cy), w * 0.1)
    return s


def fighter(w: int, h: int) -> pygame.Surface:
    s = _surf(w, h)
    _rect(s, DARK_STEEL, 0, h * 0.5, w, h * 0.1)
    _rect(s, STEEL, w * 0.42, h * 0.3, w * 0.16, h * 0.45)
    _rect(s, (60, 60, 64), w * 0.47, h * 0.1, w * 0.06, h * 0.25)
    pygame.draw.circle(s, (20, 20, 20), (w * 0.5, h * 0.5), w * 0.08)
    return _outline(s)


def searchlight(w: int, h: int) -> pygame.Surface:
    s = _surf(w, h)
    _rect(s, DARK_STEEL, w * 0.3, h * 0.5, w * 0.4, h * 0.5)
    pygame.draw.circle(s, (250, 250, 220), (w / 2, h * 0.4), w * 0.3)
    return _outline(s)


def ring(w: int, h: int) -> pygame.Surface:
    s = _surf(w, h)
    pygame.draw.ellipse(s, DARK_CONCRETE, pygame.Rect(0, 0, w, h), max(3, int(w * 0.07)))
    pygame.draw.ellipse(s, (220, 200, 60), pygame.Rect(w * 0.06, h * 0.06, w * 0.88, h * 0.88), 2)
    return s


def wall(w: int, h: int) -> pygame.Surface:
    s = _surf(w, h)
    _rect(s, (120, 108, 96), 0, 0, w, h)
    for y in range(0, h, max(6, h // 6)):
        pygame.draw.line(s, (90, 80, 70), (0, y), (w, y), 1)
    return _outline(s)


def ridge(w: int, h: int) -> pygame.Surface:
    s = _surf(w, h)
    pygame.draw.polygon(s, (128, 118, 102), ((0, h), (w * 0.3, h * 0.2), (w * 0.55, h * 0.5),
                                              (w * 0.75, 0), (w, h)))
    pygame.draw.polygon(s, WHITE, ((w * 0.7, h * 0.15), (w * 0.75, 0), (w * 0.8, h * 0.15)))
    return _outline(s)


def palm(w: int, h: int) -> pygame.Surface:
    s = _surf(w, h)
    pygame.draw.line(s, WOOD, (w * 0.5, h), (w * 0.55, h * 0.3), max(2, int(w * 0.08)))
    for ang in range(0, 360, 60):
        a = math.radians(ang)
        pygame.draw.line(s, GREEN, (w * 0.55, h * 0.3),
                         (w * 0.55 + math.cos(a) * w * 0.45, h * 0.3 + math.sin(a) * h * 0.25), 3)
    return s


def pine(w: int, h: int) -> pygame.Surface:
    s = _surf(w, h)
    pygame.draw.polygon(s, DARK_GREEN, ((0, h * 0.9), (w / 2, 0), (w, h * 0.9)))
    _rect(s, WOOD, w * 0.45, h * 0.9, w * 0.1, h * 0.1)
    return _outline(s)


def building(w: int, h: int) -> pygame.Surface:
    s = _surf(w, h)
    _rect(s, (150, 130, 110), 0, h * 0.15, w, h * 0.85)
    pygame.draw.polygon(s, (110, 60, 50), ((0, h * 0.15), (w / 2, 0), (w, h * 0.15)))
    for yy in (0.3, 0.55):
        for xx in (0.15, 0.45, 0.75):
            _rect(s, (40, 40, 50), w * xx, h * yy, w * 0.12, h * 0.15)
    return _outline(s)


def ruin(w: int, h: int) -> pygame.Surface:
    s = _surf(w, h)
    pygame.draw.polygon(s, (110, 100, 92), ((0, h), (0, h * 0.4), (w * 0.3, h * 0.2), (w * 0.4, h * 0.5),
                                             (w * 0.7, h * 0.1), (w * 0.8, h * 0.6), (w, h * 0.5), (w, h)))
    _rect(s, (30, 30, 34), w * 0.1, h * 0.6, w * 0.12, h * 0.2)
    return _outline(s)


def church(w: int, h: int) -> pygame.Surface:
    s = _surf(w, h)
    _rect(s, (190, 180, 160), w * 0.2, h * 0.45, w * 0.8, h * 0.55)
    pygame.draw.polygon(s, (90, 60, 50), ((w * 0.2, h * 0.45), (w * 0.6, h * 0.25), (w, h * 0.45)))
    _rect(s, (190, 180, 160), 0, h * 0.3, w * 0.22, h * 0.7)
    pygame.draw.polygon(s, (90, 60, 50), ((0, h * 0.3), (w * 0.11, h * 0.05), (w * 0.22, h * 0.3)))
    pygame.draw.line(s, (60, 60, 60), (w * 0.11, 0), (w * 0.11, h * 0.08), 2)
    return _outline(s)


def hospital(w: int, h: int) -> pygame.Surface:
    s = _surf(w, h)
    _rect(s, WHITE, 0, h * 0.25, w, h * 0.75)
    _rect(s, RED, w * 0.42, h * 0.35, w * 0.16, h * 0.45)
    _rect(s, RED, w * 0.28, h * 0.5, w * 0.44, h * 0.15)
    return _outline(s)


def explosion(w: int, h: int) -> pygame.Surface:
    s = _surf(w, h)
    cx, cy = w / 2, h / 2
    pygame.draw.circle(s, (120, 60, 40), (cx, cy), w * 0.48)
    pygame.draw.circle(s, FIRE, (cx, cy), w * 0.36)
    pygame.draw.circle(s, (255, 230, 120), (cx, cy), w * 0.2)
    return s


def crater(w: int, h: int) -> pygame.Surface:
    s = _surf(w, h)
    pygame.draw.ellipse(s, (40, 36, 32), pygame.Rect(0, 0, w, h))
    pygame.draw.ellipse(s, (70, 62, 54), pygame.Rect(int(w * 0.15), int(h * 0.15), int(w * 0.7), int(h * 0.7)))
    return s


def pin(w: int, h: int) -> pygame.Surface:
    s = _surf(w, h)
    pygame.draw.circle(s, RED, (w / 2, h * 0.35), w * 0.35)
    pygame.draw.polygon(s, RED, ((w * 0.2, h * 0.45), (w / 2, h), (w * 0.8, h * 0.45)))
    pygame.draw.circle(s, WHITE, (w / 2, h * 0.35), w * 0.14)
    return _outline(s)


BUILDERS: dict[str, Builder] = {
    "missile": missile, "bomber": bomber,
    "depot": depot, "tent": tent, "fuel_dump": fuel_dump,
    "truck": truck, "halftrack": halftrack, "tank": tank,
    "ship": ship, "battleship": battleship, "carrier": carrier,
    "bunker": bunker, "uboat_pen": uboat_pen, "dam": dam, "bridge": bridge,
    "train": train, "v2_bunker": v2_bunker,
    "balloon": balloon, "flak_gun": flak_gun, "flak_puff": flak_puff,
    "fighter": fighter, "searchlight": searchlight, "ring": ring, "wall": wall, "ridge": ridge,
    "palm": palm, "pine": pine, "building": building, "ruin": ruin,
    "church": church, "hospital": hospital,
    "explosion": explosion, "crater": crater, "pin": pin,
}


def build_placeholder(key: str, w: int, h: int) -> pygame.Surface:
    """Build the procedural sprite for `key`, or a labelled magenta box for unknown keys."""
    builder = BUILDERS.get(key)
    if builder is not None:
        return builder(w, h)
    s = _surf(w, h)
    s.fill((200, 40, 200, 255))
    pygame.draw.rect(s, (20, 20, 20), s.get_rect(), 2)
    return s
