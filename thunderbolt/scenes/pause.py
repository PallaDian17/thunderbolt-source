"""Pause overlay during a sortie."""
from __future__ import annotations

import pygame

from thunderbolt import config
from thunderbolt.data.campaigns import campaign_for_level
from thunderbolt.scenes.base import Scene
from thunderbolt.scenes.flow import go_to_level_select
from thunderbolt.ui.text import draw_text
from thunderbolt.ui.widgets import draw_button, draw_panel

OPTIONS = ("RESUME", "RESTART SORTIE", "ABORT TO SORTIES")


class PauseScene(Scene):
    transparent = True

    def __init__(self, app, level_number: int) -> None:
        super().__init__(app)
        self.level_number = level_number
        self.selected = 0

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type != pygame.KEYDOWN:
            return
        if event.key in (pygame.K_UP, pygame.K_w):
            self.selected = (self.selected - 1) % len(OPTIONS)
        elif event.key in (pygame.K_DOWN, pygame.K_s):
            self.selected = (self.selected + 1) % len(OPTIONS)
        elif event.key == pygame.K_ESCAPE:
            self.app.pop()
        elif event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER):
            self._choose()

    def _choose(self) -> None:
        if self.selected == 0:
            self.app.pop()
        elif self.selected == 1:
            from thunderbolt.scenes.play import PlayScene
            self.app.pop()
            self.app.replace(PlayScene(self.app, self.level_number))
        else:
            go_to_level_select(self.app, campaign_for_level(self.level_number).number)

    def draw(self, surface: pygame.Surface) -> None:
        shade = pygame.Surface(surface.get_size())
        shade.fill((0, 0, 0))
        shade.set_alpha(140)
        surface.blit(shade, (0, 0))
        panel = pygame.Rect(0, 0, 420, 300)
        panel.center = (config.SCREEN_W // 2, config.SCREEN_H // 2)
        draw_panel(surface, panel)
        draw_text(surface, "PAUSED", (panel.centerx, panel.top + 36), size=32, colour=config.INK, anchor="center", bold=True)
        for i, label in enumerate(OPTIONS):
            rect = pygame.Rect(0, 0, 320, 44)
            rect.center = (panel.centerx, panel.top + 100 + i * 58)
            draw_button(surface, rect, label, i == self.selected, size=20)
