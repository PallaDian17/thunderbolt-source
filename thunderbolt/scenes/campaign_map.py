"""War-room map: pick one of the ten campaigns."""
from __future__ import annotations

import pygame

from thunderbolt import config
from thunderbolt.data.campaigns import CAMPAIGNS
from thunderbolt.render.backdrop import draw_backdrop
from thunderbolt.scenes.base import Scene
from thunderbolt.scenes.flow import open_hangar
from thunderbolt.ui.text import draw_text, wrap_text
from thunderbolt.ui.widgets import draw_key_hints, draw_panel, draw_stars

MAP_RECT = pygame.Rect(40, 70, 760, 560)
INFO_RECT = pygame.Rect(830, 70, 410, 560)


class CampaignMapScene(Scene):
    def __init__(self, app, selected: int = 1) -> None:
        super().__init__(app)
        self.selected = max(1, min(10, selected))
        self.t = 0.0
        self.message = ""

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type != pygame.KEYDOWN:
            return
        if event.key in (pygame.K_LEFT, pygame.K_UP, pygame.K_a, pygame.K_w):
            self.selected = (self.selected - 2) % 10 + 1
            self.message = ""
        elif event.key in (pygame.K_RIGHT, pygame.K_DOWN, pygame.K_d, pygame.K_s):
            self.selected = self.selected % 10 + 1
            self.message = ""
        elif event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER):
            if self.app.save.campaign_unlocked(self.selected):
                from thunderbolt.scenes.level_select import LevelSelectScene
                self.app.push(LevelSelectScene(self.app, self.selected))
            else:
                self.message = f"Clear campaign {self.selected - 1} to unlock this theatre."
        elif event.key == pygame.K_h:
            open_hangar(self.app)
        elif event.key == pygame.K_ESCAPE:
            self.app.pop()

    def update(self, dt: float) -> None:
        self.t += dt

    def _campaign_stars(self, number: int) -> int:
        return sum(self.app.save.stars_for((number - 1) * 10 + i) for i in range(1, 11))

    def draw(self, surface: pygame.Surface) -> None:
        campaign = CAMPAIGNS[self.selected - 1]
        draw_backdrop(surface, campaign.theme, self.t, dim=120)
        draw_text(surface, "WAR ROOM", (config.SCREEN_W // 2, 34), size=34, colour=config.PAPER,
                  anchor="center", bold=True, shadow=True)
        self._draw_map(surface)
        self._draw_info(surface, campaign)
        draw_key_hints(surface, [("LEFT/RIGHT", "theatre"), ("ENTER", "sorties"), ("H", "hangar"), ("ESC", "back")])

    def _draw_map(self, surface: pygame.Surface) -> None:
        draw_panel(surface, MAP_RECT, fill=(196, 186, 150))
        inner = MAP_RECT.inflate(-30, -30)
        for gx in range(inner.left, inner.right, 40):
            pygame.draw.line(surface, (170, 160, 126), (gx, inner.top), (gx, inner.bottom), 1)
        for gy in range(inner.top, inner.bottom, 40):
            pygame.draw.line(surface, (170, 160, 126), (inner.left, gy), (inner.right, gy), 1)
        # Rough coastlines as a few polygons: Europe block, Africa top, Pacific island chain.
        land = (176, 166, 128)
        pygame.draw.polygon(surface, land, [(inner.left + 180, inner.top + 40), (inner.left + 520, inner.top + 30),
                                            (inner.right - 60, inner.top + 120), (inner.left + 560, inner.top + 300),
                                            (inner.left + 420, inner.top + 330), (inner.left + 330, inner.top + 290),
                                            (inner.left + 240, inner.top + 260), (inner.left + 200, inner.top + 180)])
        pygame.draw.polygon(surface, land, [(inner.left + 230, inner.top + 380), (inner.left + 520, inner.top + 370),
                                            (inner.left + 560, inner.bottom - 10), (inner.left + 200, inner.bottom - 10)])
        for i in range(5):
            pygame.draw.ellipse(surface, land, pygame.Rect(inner.right - 150 + i * 22, inner.top + 300 + i * 30, 40, 18))
        pygame.draw.rect(surface, config.INK, inner, 1)
        previous = None
        for c in CAMPAIGNS:
            px = inner.left + int(c.map_pos[0] * inner.width)
            py = inner.top + int(c.map_pos[1] * inner.height)
            if previous is not None:
                pygame.draw.line(surface, (120, 60, 50), previous, (px, py), 2)
            previous = (px, py)
        for c in CAMPAIGNS:
            px = inner.left + int(c.map_pos[0] * inner.width)
            py = inner.top + int(c.map_pos[1] * inner.height)
            unlocked = self.app.save.campaign_unlocked(c.number)
            colour = config.RED if unlocked else (110, 104, 96)
            if c.number == self.selected:
                pygame.draw.circle(surface, config.BRASS, (px, py), 18, 3)
            pin = self.app.assets.get("pin")
            if not unlocked:
                pin = pin.copy()
                pin.fill((110, 110, 110), special_flags=pygame.BLEND_RGB_MULT)
            surface.blit(pin, pin.get_rect(midbottom=(px, py)))
            draw_text(surface, str(c.number), (px, py + 6), size=14, colour=colour, anchor="midtop", bold=True)

    def _draw_info(self, surface: pygame.Surface, c) -> None:
        draw_panel(surface, INFO_RECT)
        x = INFO_RECT.left + 24
        y = INFO_RECT.top + 22
        unlocked = self.app.save.campaign_unlocked(c.number)
        draw_text(surface, f"CAMPAIGN {c.number}", (x, y), size=16, colour=config.OLIVE)
        draw_text(surface, c.title.upper(), (x, y + 22), size=30, colour=config.INK, bold=True)
        draw_text(surface, f"{c.location}, {c.year}", (x, y + 60), size=18, colour=(90, 80, 60))
        draw_stars(surface, (x + 40, y + 96), min(3, self._campaign_stars(c.number) // 10), size=11)
        draw_text(surface, f"{self._campaign_stars(c.number)} / 30 stars", (x + 90, y + 88), size=16, colour=config.INK)
        yy = y + 126
        for line in wrap_text(c.intro, 18, INFO_RECT.width - 48):
            draw_text(surface, line, (x, yy), size=18, colour=config.INK)
            yy += 24
        yy += 12
        draw_text(surface, "BOSS: " + c.boss_name.upper(), (x, yy), size=16, colour=config.RED, bold=True)
        yy += 30
        hazard_text = ", ".join(sorted({h.replace("_", " ") for h in c.hazards})) or "none (training)"
        for line in wrap_text("Expect: " + hazard_text, 16, INFO_RECT.width - 48):
            draw_text(surface, line, (x, yy), size=16, colour=(80, 70, 50))
            yy += 20
        if not unlocked:
            draw_text(surface, "LOCKED", (INFO_RECT.centerx, INFO_RECT.bottom - 70), size=28, colour=config.RED,
                      anchor="center", bold=True)
        if self.message:
            draw_text(surface, self.message, (INFO_RECT.centerx, INFO_RECT.bottom - 36), size=15, colour=config.RED,
                      anchor="center")
