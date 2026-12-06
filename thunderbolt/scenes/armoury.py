"""The armoury: choose which missile to carry. Upgrades fit whichever is chosen."""
from __future__ import annotations

from functools import lru_cache

import pygame

from thunderbolt import config
from thunderbolt.data.abilities import ACTION_KEY_NAME, ability as ability_named
from thunderbolt.data.campaigns import CAMPAIGNS
from thunderbolt.data.missiles import MISSILES, STANDARD, MissileType, loadout_stats
from thunderbolt.render import mesh as M
from thunderbolt.render.backdrop import draw_backdrop
from thunderbolt.render.models import build_model
from thunderbolt.save import LockedMissileError
from thunderbolt.scenes.base import Scene
from thunderbolt.ui import loadout, model_icon
from thunderbolt.ui.text import draw_text, wrap_text
from thunderbolt.ui.widgets import draw_bar, draw_key_hints, draw_panel

CARD_W, CARD_H, CARD_GAP, CARD_TOP = 190, 150, 12, 96
CARD_PICTURE = (166, 58)
DETAIL = pygame.Rect(40, 262, 1200, 370)
DETAIL_PICTURE = (430, 150)
PICTURE_YAW_DEG, PICTURE_PITCH_DEG = 24.0, -10.0     # the big picture is turned a little toward the viewer
BAR_W, BAR_H, BAR_ROW_H = 300, 16, 36
DIM = (176, 168, 142)
LOCKED = (132, 128, 116)
TICK = (40, 42, 46)
LOCKED_PICTURE_ALPHA = 110
PICTURE_CENTRE_Y, BLURB_TOP_Y, BLURB_LINE_H, BLURB_LINES = 122, 198, 21, 3     # down from the top of the detail text
ABILITY_ABOVE_BOTTOM_PX = 80


@lru_cache(maxsize=32)
def _picture(model: str, size: tuple[int, int], turned: bool, alpha: int = 255) -> pygame.Surface:
    if alpha != 255:
        dimmed = _picture(model, size, turned, 255).copy()     # the same cache entry an unlocked card uses
        dimmed.set_alpha(alpha)
        return dimmed
    mesh = build_model(model)
    if turned:
        mesh = M.rotate(mesh, yaw=PICTURE_YAW_DEG, pitch=PICTURE_PITCH_DEG)
    return model_icon.side_view(mesh, size)


class ArmouryScene(Scene):
    def __init__(self, app) -> None:
        super().__init__(app)
        self.index = next((i for i, m in enumerate(MISSILES) if m.key == app.save.missile), 0)
        self.message = ""
        self.message_ok = True
        self.t = 0.0

    @property
    def selected(self) -> MissileType:
        return MISSILES[self.index]

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type != pygame.KEYDOWN:
            return
        if event.key in (pygame.K_LEFT, pygame.K_a, pygame.K_UP, pygame.K_w):
            self._look_at(self.index - 1)
        elif event.key in (pygame.K_RIGHT, pygame.K_d, pygame.K_DOWN, pygame.K_s):
            self._look_at(self.index + 1)
        elif event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER):
            self._carry()
        elif event.key in (pygame.K_ESCAPE, pygame.K_m):
            self.app.pop()

    def _look_at(self, index: int) -> None:
        self.index = index % len(MISSILES)
        self.message = ""                    # what was said was about the missile just left

    def _carry(self) -> None:
        try:
            new_state = self.app.save.with_missile(self.selected.key)
        except LockedMissileError as exc:
            self.message, self.message_ok = f"{exc}.", False
            return
        self.app.update_save(new_state)
        self.message, self.message_ok = f"You now carry the {self.selected.name}.", True

    def update(self, dt: float) -> None:
        self.t += dt

    def draw(self, surface: pygame.Surface) -> None:
        draw_backdrop(surface, CAMPAIGNS[0].theme, self.t, dim=150)
        centre_x = config.SCREEN_W // 2
        draw_text(surface, "ARMOURY", (centre_x, 34), size=34, colour=config.PAPER, anchor="center", bold=True, shadow=True)
        draw_text(surface, "Choose the missile you carry. Your upgrades fit whichever you pick.", (centre_x, 70),
                  size=18, colour=config.BRASS, anchor="center", shadow=True)
        x0 = (config.SCREEN_W - (len(MISSILES) * CARD_W + (len(MISSILES) - 1) * CARD_GAP)) // 2
        for i, missile in enumerate(MISSILES):
            self._draw_card(surface, pygame.Rect(x0 + i * (CARD_W + CARD_GAP), CARD_TOP, CARD_W, CARD_H), missile,
                            i == self.index)
        self._draw_detail(surface)
        if self.message:
            draw_text(surface, self.message, (centre_x, config.SCREEN_H - 52), size=18,
                      colour=config.GREEN_HUD if self.message_ok else config.RED, anchor="center", shadow=True)
        draw_key_hints(surface, [("LEFT/RIGHT", "look"), ("ENTER", "carry"), ("ESC", "back")])

    def _status(self, missile: MissileType) -> tuple[str, tuple[int, int, int]]:
        if missile.key == self.app.save.missile:
            return "CARRIED", config.OLIVE
        if self.app.save.missile_unlocked(missile.key):
            return "READY", config.INK
        return f"CLEAR SORTIE {missile.unlock_after}", config.RED

    def _draw_card(self, surface: pygame.Surface, rect: pygame.Rect, missile: MissileType, selected: bool) -> None:
        unlocked = self.app.save.missile_unlocked(missile.key)
        draw_panel(surface, rect, fill=config.PAPER if selected else DIM if unlocked else LOCKED,
                   border=config.BRASS if selected else config.INK)
        picture = _picture(missile.model, CARD_PICTURE, False, 255 if unlocked else LOCKED_PICTURE_ALPHA)
        surface.blit(picture, picture.get_rect(center=(rect.centerx, rect.top + 44)))
        draw_text(surface, missile.name.upper(), (rect.centerx, rect.top + 84), size=15, colour=config.INK,
                  anchor="center", bold=True)
        draw_text(surface, missile.role, (rect.centerx, rect.top + 104), size=13, colour=(70, 60, 40), anchor="center")
        status, colour = self._status(missile)
        draw_text(surface, status, (rect.centerx, rect.top + 128), size=13, colour=colour, anchor="center", bold=True)

    def _draw_detail(self, surface: pygame.Surface) -> None:
        missile = self.selected
        draw_panel(surface, DETAIL)
        x, y = DETAIL.left + 30, DETAIL.top + 22
        draw_text(surface, missile.name.upper(), (x, y), size=28, colour=config.INK, bold=True)
        draw_text(surface, missile.role, (x, y + 34), size=16, colour=config.OLIVE, bold=True)
        picture = _picture(missile.model, DETAIL_PICTURE, True)
        surface.blit(picture, picture.get_rect(center=(x + DETAIL_PICTURE[0] // 2 + 20, y + PICTURE_CENTRE_Y)))
        yy = y + BLURB_TOP_Y
        for line in wrap_text(missile.blurb, 17, 520)[:BLURB_LINES]:
            draw_text(surface, line, (x, yy), size=17, colour=config.INK)
            yy += BLURB_LINE_H
        self._draw_ability(surface, missile, (x, DETAIL.bottom - ABILITY_ABOVE_BOTTOM_PX))
        stats = loadout_stats(self.app.save.upgrades, missile.key)
        draw_text(surface, "   ".join(loadout.traits(stats)), (x, DETAIL.bottom - 40), size=15, colour=config.OLIVE, bold=True)
        self._draw_bars(surface, stats)

    @staticmethod
    def _draw_ability(surface: pygame.Surface, missile: MissileType, at: tuple[int, int]) -> None:
        """What the action key does on this missile, and how many times."""
        ability = ability_named(missile.ability)
        uses = "once" if ability.charges == 1 else f"x{ability.charges}"
        x, y = at
        draw_text(surface, f"[{ACTION_KEY_NAME}] {ability.name} {uses}", (x, y), size=15, colour=config.RED, bold=True)
        draw_text(surface, ability.blurb, (x, y + 19), size=14, colour=config.INK)

    def _draw_bars(self, surface: pygame.Surface, stats) -> None:
        """A bar per number, with a tick where the standard missile stands for comparison."""
        usual = loadout.stat_rows(loadout_stats(self.app.save.upgrades, STANDARD))
        label_x, bar_x = DETAIL.left + 610, DETAIL.left + 700
        y = DETAIL.top + 30
        for row, base in zip(loadout.stat_rows(stats), usual):
            better = row.frac > base.frac + 1e-6
            worse = row.frac < base.frac - 1e-6
            draw_text(surface, row.label, (label_x, y), size=15, colour=config.INK, bold=True)
            bar = pygame.Rect(bar_x, y + 1, BAR_W, BAR_H)
            draw_bar(surface, bar, row.frac, config.OLIVE if better else config.RED if worse else config.BRASS,
                     back=(196, 186, 156), border=config.INK)
            tick_x = bar.left + int(BAR_W * base.frac)
            pygame.draw.line(surface, TICK, (tick_x, bar.top - 4), (tick_x, bar.bottom + 3), 2)
            draw_text(surface, row.value, (bar.right + 14, y), size=15, colour=config.INK)
            y += BAR_ROW_H
        draw_text(surface, "The tick on each bar is the Mk II Thunderbolt with the same upgrades.",
                  (label_x, DETAIL.bottom - 40), size=13, colour=(70, 60, 40))
