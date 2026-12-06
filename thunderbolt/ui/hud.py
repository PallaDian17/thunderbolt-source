"""In-flight HUD. Pure data in, drawing out."""
from __future__ import annotations

import math
from dataclasses import dataclass

import pygame

from thunderbolt import config
from thunderbolt.ui.text import draw_text
from thunderbolt.ui.widgets import draw_bar

AMBER = config.AMBER
GREEN = config.GREEN_HUD
RED = (230, 70, 60)
PANEL = (16, 18, 22, 150)


@dataclass(frozen=True)
class MinimapItem:
    x: float            # world x
    z_frac: float       # 0..1 along the level
    kind: str           # 'target', 'primary', 'flak', 'launcher', 'rocket', 'fighter', 'balloon', 'wall', 'ring', 'light'


@dataclass(frozen=True)
class ThreatMark:
    """A rocket coming at the missile: where it is on screen and how many seconds it needs to arrive."""
    sx: float
    sy: float
    seconds: float


@dataclass(frozen=True)
class AbilityHud:
    """The missile's ability as the HUD shows it."""
    name: str
    charges: int              # uses left
    on: bool
    fraction_left: float      # of the use that is running, 1 down to 0
    key: str = "E"


@dataclass(frozen=True)
class HudData:
    level_name: str
    target_name: str
    fuel_frac: float
    fuel_s: float
    thrusting: bool
    gliding: bool
    afterburner_frac: float | None
    speed: float
    altitude: float
    distance: float
    reticle: tuple[float, float] | None
    ghost: tuple[float, float] | None
    target_visible: bool
    wind_x: float
    warnings: tuple[str, ...]
    health_frac: float  # 0..1 of the missile's health
    terminal: bool
    lit: bool
    close_calls: int
    progress: float
    missile_x: float
    half_width: float
    minimap: tuple[MinimapItem, ...]
    radar: bool
    banner: str
    t: float
    impact: tuple[float, float] | None = None
    impact_on_target: bool = False
    flight_path: tuple[float, float] | None = None
    hurt: float = 0.0   # 1 the moment the missile is hit, fading to 0
    threats: tuple[ThreatMark, ...] = ()
    ability: AbilityHud | None = None


WARNING_Y = config.SCREEN_H - 96        # just under the missile, clear of its exhaust
HULL_ROW_H = 36                         # the health bar's row in the fuel panel
HULL_OK, HULL_LOW = 0.5, 0.25           # health above which the bar is green, then amber, then red
HURT_BANDS, HURT_BAND_PX, HURT_ALPHA = 6, 10, 150
THREAT_EDGE_PX = 30                     # a rocket off screen is marked this far inside the edge
THREAT_SIZE_PX = (12.0, 30.0)           # the diamond on a rocket about to arrive, and on one still far off
THREAT_FAR_S = 3.0
THREAT_URGENT_S = 1.2                   # under this the diamond flashes: break now
TERMINAL_Y = 140
ABILITY_GAP_PX, ABILITY_PANEL_H, ABILITY_PIP_PX = 6, 38, 10

def _panel(surface: pygame.Surface, rect: pygame.Rect) -> None:
    p = pygame.Surface(rect.size, pygame.SRCALPHA)
    p.fill(PANEL)
    surface.blit(p, rect.topleft)
    pygame.draw.rect(surface, (120, 124, 130), rect, 1)


def draw_hud(surface: pygame.Surface, h: HudData) -> None:
    _draw_hurt(surface, h)
    _draw_fuel(surface, h)
    _draw_ability(surface, h)
    _draw_readouts(surface, h)
    _draw_flight_path(surface, h)
    _draw_impact(surface, h)
    _draw_reticle(surface, h)
    _draw_wind(surface, h)
    _draw_threats(surface, h)
    _draw_minimap(surface, h)
    _draw_warnings(surface, h)
    if h.banner:
        draw_text(surface, h.banner, (config.SCREEN_W // 2, config.HORIZON_Y - 120), size=40,
                  colour=config.WHITE, anchor="center", bold=True, shadow=True)
    if h.terminal:
        draw_text(surface, "TERMINAL", (config.SCREEN_W // 2, TERMINAL_Y), size=22,
                  colour=AMBER, anchor="center", bold=True, shadow=True)


def _fuel_panel(h: HudData) -> pygame.Rect:
    return pygame.Rect(16, 16, 300, (92 if h.afterburner_frac is not None else 70) + HULL_ROW_H)


def _draw_ability(surface: pygame.Surface, h: HudData) -> None:
    """Under the fuel panel: the action key, what it does, a pip for each use left, and a bar while it runs."""
    a = h.ability
    if a is None:
        return
    rect = pygame.Rect(16, _fuel_panel(h).bottom + ABILITY_GAP_PX, 300, ABILITY_PANEL_H)
    _panel(surface, rect)
    spent = not a.on and a.charges <= 0
    colour = AMBER if a.on else config.GREY if spent else config.WHITE
    draw_text(surface, f"[{a.key}]", (rect.left + 12, rect.centery - 3), size=16, colour=config.GREY, anchor="midleft")
    draw_text(surface, a.name, (rect.left + 48, rect.centery - 3), size=16, colour=colour, anchor="midleft", bold=True)
    for i in range(a.charges):
        pip = pygame.Rect(rect.right - 12 - (i + 1) * (ABILITY_PIP_PX + 4), rect.centery - 3 - ABILITY_PIP_PX // 2,
                          ABILITY_PIP_PX, ABILITY_PIP_PX)
        pygame.draw.rect(surface, GREEN, pip)
    if a.on:
        draw_bar(surface, pygame.Rect(rect.left + 12, rect.bottom - 9, rect.width - 24, 5), a.fraction_left, AMBER)


def _draw_fuel(surface: pygame.Surface, h: HudData) -> None:
    rect = _fuel_panel(h)
    _panel(surface, rect)
    draw_text(surface, "FUEL", (28, 24), size=16, colour=config.GREY)
    colour = GREEN if h.fuel_frac > 0.35 else AMBER if h.fuel_frac > 0.12 else RED
    if h.gliding:
        colour = (90, 90, 96)
    draw_bar(surface, pygame.Rect(28, 44, 240, 16), h.fuel_frac, colour)
    label = "GLIDE" if h.gliding else f"{h.fuel_s:4.1f}s"
    draw_text(surface, label, (300, 52), size=16, colour=config.WHITE, anchor="midright")
    hull = GREEN if h.health_frac > HULL_OK else AMBER if h.health_frac > HULL_LOW else RED
    draw_text(surface, "HULL", (28, 66), size=16, colour=config.GREY)
    draw_bar(surface, pygame.Rect(28, 86, 240, 12), h.health_frac, hull)
    draw_text(surface, f"{round(h.health_frac * 100):3d}%", (300, 92), size=16, colour=config.WHITE, anchor="midright")
    if h.afterburner_frac is not None:
        top = 68 + HULL_ROW_H
        draw_text(surface, "BURN", (28, top), size=16, colour=config.GREY)
        draw_bar(surface, pygame.Rect(28, top + 18, 240, 10), h.afterburner_frac, (120, 180, 255))
        draw_text(surface, "SHIFT", (300, top + 23), size=14, colour=config.GREY, anchor="midright")


def _draw_hurt(surface: pygame.Surface, h: HudData) -> None:
    """A red edge round the screen the moment the missile is hit, fading out."""
    if h.hurt <= 0.0:
        return
    band = pygame.Surface((config.SCREEN_W, config.SCREEN_H), pygame.SRCALPHA)
    for i in range(HURT_BANDS):
        alpha = int(HURT_ALPHA * h.hurt * (1.0 - i / HURT_BANDS))
        pygame.draw.rect(band, (*RED, alpha), band.get_rect().inflate(-2 * i * HURT_BAND_PX, -2 * i * HURT_BAND_PX),
                         HURT_BAND_PX)
    surface.blit(band, (0, 0))


def _draw_threats(surface: pygame.Surface, h: HudData) -> None:
    """A red diamond on every rocket coming in, with the seconds it needs; it closes up as the rocket nears."""
    for mark in h.threats:
        sx = max(THREAT_EDGE_PX, min(config.SCREEN_W - THREAT_EDGE_PX, mark.sx))
        sy = max(THREAT_EDGE_PX, min(config.SCREEN_H - THREAT_EDGE_PX, mark.sy))
        urgent = mark.seconds < THREAT_URGENT_S
        size = THREAT_SIZE_PX[0] + (THREAT_SIZE_PX[1] - THREAT_SIZE_PX[0]) * min(1.0, mark.seconds / THREAT_FAR_S)
        if urgent and int(h.t * 10) % 2 == 0:
            size *= 1.3
        points = ((sx, sy - size), (sx + size, sy), (sx, sy + size), (sx - size, sy))
        pygame.draw.polygon(surface, RED, points, 3 if urgent else 2)
        draw_text(surface, f"{mark.seconds:3.1f}s", (int(sx), int(sy + size + 4)), size=14, colour=RED,
                  anchor="midtop", bold=True, shadow=True)


def _draw_readouts(surface: pygame.Surface, h: HudData) -> None:
    rect = pygame.Rect(config.SCREEN_W - 236, 16, 220, 96)
    _panel(surface, rect)
    x_label, x_val = rect.left + 12, rect.right - 12
    for i, (label, value) in enumerate((("RANGE", f"{max(0.0, h.distance):6.0f} m"),
                                        ("SPEED", f"{h.speed:6.0f} m/s"),
                                        ("ALT", f"{h.altitude:6.0f} m"))):
        y = rect.top + 14 + i * 26
        draw_text(surface, label, (x_label, y), size=16, colour=config.GREY)
        colour = RED if label == "ALT" and h.altitude < 12 else config.WHITE
        draw_text(surface, value, (x_val, y), size=20, colour=colour, anchor="topright")
    draw_text(surface, h.target_name.upper(), (config.SCREEN_W - 16, 120), size=16, colour=AMBER,
              anchor="topright")


def _draw_reticle(surface: pygame.Surface, h: HudData) -> None:
    if h.reticle is None:
        return
    sx, sy = h.reticle
    sx = max(30, min(config.SCREEN_W - 30, sx))
    sy = max(30, min(config.SCREEN_H - 30, sy))
    size = 34 if not h.terminal else 46
    colour = GREEN if h.target_visible else AMBER
    if h.ghost is not None:
        gx, gy = h.ghost
        pygame.draw.circle(surface, (120, 200, 255), (int(gx), int(gy)), 10, 1)
        pygame.draw.line(surface, (120, 200, 255), (int(sx), int(sy)), (int(gx), int(gy)), 1)
    spin = h.t * 1.2
    pts = []
    for i in range(4):
        a = spin + i * math.pi / 2
        pts.append((sx + math.cos(a) * size, sy + math.sin(a) * size))
    pygame.draw.polygon(surface, colour, pts, 2)
    gap = 8
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        pygame.draw.line(surface, colour, (sx + dx * gap, sy + dy * gap),
                         (sx + dx * size * 0.8, sy + dy * size * 0.8), 2)
    if not h.target_visible:
        draw_text(surface, "NO VISUAL", (int(sx), int(sy) + size + 8), size=14, colour=AMBER, anchor="midtop")


def _draw_impact(surface: pygame.Surface, h: HudData) -> None:
    """Predicted ground impact point: an X that turns green when it lands within the blast."""
    if h.impact is None:
        return
    sx, sy = h.impact
    if not (-40 < sx < config.SCREEN_W + 40 and -40 < sy < config.SCREEN_H + 40):
        return
    colour = GREEN if h.impact_on_target else (255, 255, 255)
    r = 9
    pygame.draw.line(surface, colour, (sx - r, sy - r), (sx + r, sy + r), 2)
    pygame.draw.line(surface, colour, (sx - r, sy + r), (sx + r, sy - r), 2)
    pygame.draw.circle(surface, colour, (int(sx), int(sy)), r + 5, 1)


def _draw_flight_path(surface: pygame.Surface, h: HudData) -> None:
    """Flight path marker: a small winged circle showing where the missile is heading.
    Hidden once the impact cross is on screen, since both would mark the same spot."""
    if h.flight_path is None or h.impact is not None:
        return
    sx, sy = h.flight_path
    if not (0 < sx < config.SCREEN_W and 0 < sy < config.SCREEN_H):
        return
    r, wing = 7, 14
    pygame.draw.circle(surface, GREEN, (int(sx), int(sy)), r, 2)
    pygame.draw.line(surface, GREEN, (sx - r - wing, sy), (sx - r, sy), 2)
    pygame.draw.line(surface, GREEN, (sx + r, sy), (sx + r + wing, sy), 2)
    pygame.draw.line(surface, GREEN, (sx, sy - r - 6), (sx, sy - r), 2)


def _draw_wind(surface: pygame.Surface, h: HudData) -> None:
    cx, cy = config.SCREEN_W // 2, config.SCREEN_H - 40
    draw_text(surface, f"WIND {abs(h.wind_x):3.1f} m/s", (cx, cy - 22), size=14, colour=config.GREY, anchor="center")
    if abs(h.wind_x) > 0.05:
        d = 1 if h.wind_x > 0 else -1
        length = min(60, 10 + abs(h.wind_x) * 7)
        pygame.draw.line(surface, config.WHITE, (cx - d * length / 2, cy), (cx + d * length / 2, cy), 2)
        tip = cx + d * length / 2
        pygame.draw.polygon(surface, config.WHITE, ((tip, cy), (tip - d * 8, cy - 5), (tip - d * 8, cy + 5)))


def _draw_minimap(surface: pygame.Surface, h: HudData) -> None:
    rect = pygame.Rect(16, config.SCREEN_H - 176, 120, 160)
    _panel(surface, rect)
    inner = rect.inflate(-12, -12)
    pygame.draw.rect(surface, (30, 34, 40), inner)

    def to_screen(x: float, z_frac: float) -> tuple[int, int]:
        px = inner.centerx + (x / max(1.0, h.half_width)) * (inner.width / 2 - 2)
        py = inner.bottom - 6 - z_frac * (inner.height - 22)
        return int(px), int(py)

    for item in h.minimap:
        if item.kind in ("flak", "launcher", "fighter", "light") and not h.radar:
            continue
        px, py = to_screen(item.x, item.z_frac)
        if item.kind == "primary":
            pygame.draw.rect(surface, RED, pygame.Rect(px - 4, py - 4, 8, 8))
        elif item.kind == "target":
            pygame.draw.rect(surface, AMBER, pygame.Rect(px - 3, py - 3, 6, 6))
        elif item.kind == "flak":
            pygame.draw.circle(surface, (255, 120, 60), (px, py), 3)
        elif item.kind == "launcher":
            pygame.draw.rect(surface, (255, 80, 60), pygame.Rect(px - 3, py - 3, 6, 6), 1)
        elif item.kind == "rocket":
            pygame.draw.circle(surface, RED, (px, py), 2)
        elif item.kind == "fighter":
            pygame.draw.polygon(surface, (255, 220, 80), ((px, py - 4), (px - 4, py + 3), (px + 4, py + 3)))
        elif item.kind == "light":
            pygame.draw.circle(surface, (240, 240, 200), (px, py), 2)
        else:
            pygame.draw.circle(surface, (150, 150, 160), (px, py), 2)
    mx, my = to_screen(h.missile_x, h.progress)
    pygame.draw.polygon(surface, GREEN, ((mx, my - 6), (mx - 4, my + 4), (mx + 4, my + 4)))
    draw_text(surface, "RADAR" if h.radar else "MAP", (rect.left + 6, rect.top + 2), size=11,
              colour=config.GREY)


def _draw_warnings(surface: pygame.Surface, h: HudData) -> None:
    if not h.warnings:
        return
    blink = int(h.t * 4) % 2 == 0
    y = WARNING_Y
    text = "   ".join(h.warnings)
    colour = RED if blink else AMBER
    if h.lit:
        colour = (255, 255, 220)
    draw_text(surface, text, (config.SCREEN_W // 2, y), size=20, colour=colour, anchor="center", bold=True, shadow=True)
