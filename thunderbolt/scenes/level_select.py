"""Ten sortie tiles for one campaign."""
from __future__ import annotations

import pygame

from thunderbolt import config
from thunderbolt.data.campaigns import CAMPAIGN_BY_NUMBER
from thunderbolt.data.levels import get_level
from thunderbolt.render.backdrop import draw_backdrop
from thunderbolt.scenes.base import Scene
from thunderbolt.scenes.flow import open_hangar
from thunderbolt.ui.text import draw_text
from thunderbolt.ui.widgets import draw_key_hints, draw_panel, draw_stars

TILE_W, TILE_H = 220, 190
COLS = 5


class LevelSelectScene(Scene):
    def __init__(self, app, campaign: int) -> None:
        super().__init__(app)
        self.campaign = CAMPAIGN_BY_NUMBER[campaign]
        self.first_level = (campaign - 1) * 10 + 1
        unlocked = app.save.highest_unlocked_level()
        self.cursor = max(0, min(9, unlocked - self.first_level))
        self.t = 0.0
        self.message = ""

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type != pygame.KEYDOWN:
            return
        if event.key in (pygame.K_LEFT, pygame.K_a):
            self.cursor = (self.cursor - 1) % 10
        elif event.key in (pygame.K_RIGHT, pygame.K_d):
            self.cursor = (self.cursor + 1) % 10
        elif event.key in (pygame.K_UP, pygame.K_w, pygame.K_DOWN, pygame.K_s):
            self.cursor = (self.cursor + COLS) % 10
        elif event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER):
            level = self.first_level + self.cursor
            if self.app.save.level_unlocked(level):
                from thunderbolt.scenes.briefing import BriefingScene
                self.app.push(BriefingScene(self.app, level))
            else:
                self.message = "Clear the previous sortie first."
        elif event.key == pygame.K_h:
            open_hangar(self.app)
        elif event.key == pygame.K_ESCAPE:
            self.app.pop()
        self.message = "" if event.key not in (pygame.K_RETURN, pygame.K_SPACE) else self.message

    def update(self, dt: float) -> None:
        self.t += dt

    def draw(self, surface: pygame.Surface) -> None:
        draw_backdrop(surface, self.campaign.theme, self.t, dim=120)
        draw_text(surface, f"CAMPAIGN {self.campaign.number}: {self.campaign.title.upper()}",
                  (config.SCREEN_W // 2, 40), size=32, colour=config.PAPER, anchor="center", bold=True, shadow=True)
        draw_text(surface, f"{self.campaign.location}, {self.campaign.year}", (config.SCREEN_W // 2, 76),
                  size=18, colour=config.BRASS, anchor="center", shadow=True)
        grid_w = COLS * TILE_W + (COLS - 1) * 16
        x0 = (config.SCREEN_W - grid_w) // 2
        y0 = 120
        for i in range(10):
            level = self.first_level + i
            col, row = i % COLS, i // COLS
            rect = pygame.Rect(x0 + col * (TILE_W + 16), y0 + row * (TILE_H + 16), TILE_W, TILE_H)
            self._draw_tile(surface, rect, level, i == self.cursor)
        if self.message:
            draw_text(surface, self.message, (config.SCREEN_W // 2, config.SCREEN_H - 60), size=18,
                      colour=config.RED, anchor="center", shadow=True)
        draw_key_hints(surface, [("ARROWS", "sortie"), ("ENTER", "briefing"), ("H", "hangar"), ("ESC", "map")])

    def _draw_tile(self, surface: pygame.Surface, rect: pygame.Rect, level: int, selected: bool) -> None:
        save = self.app.save
        unlocked = save.level_unlocked(level)
        lvl = get_level(level)
        fill = config.PAPER if unlocked else (120, 116, 104)
        draw_panel(surface, rect, fill=fill, border=config.BRASS if selected else config.INK, width=4 if selected else 2)
        draw_text(surface, f"SORTIE {level}", (rect.left + 16, rect.top + 14), size=15, colour=config.OLIVE)
        if lvl.boss:
            draw_text(surface, "BOSS", (rect.right - 16, rect.top + 14), size=15, colour=config.RED, anchor="topright", bold=True)
        name = lvl.name.split(": ", 1)[-1]
        draw_text(surface, name.upper(), (rect.left + 16, rect.top + 36), size=18, colour=config.INK, bold=True)
        if unlocked:
            sprite = self.app.assets.get_scaled_to_width(lvl.primary.kind, 96)
            surface.blit(sprite, sprite.get_rect(center=(rect.centerx, rect.top + 100)))
            draw_stars(surface, (rect.centerx, rect.bottom - 42), save.stars_for(level), size=10)
            best = save.best_score(level)
            draw_text(surface, f"BEST {best}" if best else f"PAR {lvl.par}", (rect.centerx, rect.bottom - 20),
                      size=14, colour=config.INK, anchor="center")
        else:
            draw_text(surface, "LOCKED", (rect.centerx, rect.centery + 10), size=22, colour=(60, 56, 50),
                      anchor="center", bold=True)
