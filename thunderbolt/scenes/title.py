"""Title screen and main menu."""
from __future__ import annotations

import pygame

from thunderbolt import config
from thunderbolt.data.campaigns import CAMPAIGNS
from thunderbolt.render.backdrop import draw_backdrop
from thunderbolt.scenes.base import Scene
from thunderbolt.scenes.flow import open_hangar
from thunderbolt.ui.text import draw_text
from thunderbolt.ui.widgets import draw_button, draw_key_hints, draw_stencil_title

MENU = ("CAMPAIGN", "HANGAR", "QUIT")


class TitleScene(Scene):
    def __init__(self, app) -> None:
        super().__init__(app)
        self.selected = 0
        self.t = 0.0

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type != pygame.KEYDOWN:
            return
        if event.key in (pygame.K_UP, pygame.K_w):
            self.selected = (self.selected - 1) % len(MENU)
        elif event.key in (pygame.K_DOWN, pygame.K_s):
            self.selected = (self.selected + 1) % len(MENU)
        elif event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER):
            self._choose()
        elif event.key == pygame.K_ESCAPE:
            self.app.quit()

    def _choose(self) -> None:
        choice = MENU[self.selected]
        if choice == "CAMPAIGN":
            from thunderbolt.scenes.campaign_map import CampaignMapScene
            current = (self.app.save.highest_unlocked_level() - 1) // 10 + 1
            self.app.push(CampaignMapScene(self.app, selected=current))
        elif choice == "HANGAR":
            open_hangar(self.app)
        else:
            self.app.quit()

    def update(self, dt: float) -> None:
        self.t += dt

    def draw(self, surface: pygame.Surface) -> None:
        theme = CAMPAIGNS[int(self.t / 12) % len(CAMPAIGNS)].theme
        draw_backdrop(surface, theme, self.t, dim=90)
        cx = config.SCREEN_W // 2
        draw_stencil_title(surface, "THUNDERBOLT", (cx, 150), size=84, colour=config.PAPER)
        draw_text(surface, "A WW2 GUIDED-MISSILE STORY IN 100 SORTIES", (cx, 215), size=20,
                  colour=config.BRASS, anchor="center", shadow=True)
        for i, label in enumerate(MENU):
            rect = pygame.Rect(0, 0, 300, 48)
            rect.center = (cx, 330 + i * 64)
            draw_button(surface, rect, label, i == self.selected, size=24)
        save = self.app.save
        draw_text(surface, f"STARS {save.total_stars()} / 300     POINTS {save.balance}     "
                           f"NEXT SORTIE {save.highest_unlocked_level()}",
                  (cx, 560), size=18, colour=config.WHITE, anchor="center", shadow=True)
        draw_key_hints(surface, [("UP/DOWN", "select"), ("ENTER", "confirm"), ("ESC", "quit")])
