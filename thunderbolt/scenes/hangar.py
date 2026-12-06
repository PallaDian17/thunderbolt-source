"""The hangar: spend requisition points on the three upgrade trees."""
from __future__ import annotations

import pygame

from thunderbolt import config
from thunderbolt.data.campaigns import CAMPAIGNS
from thunderbolt.data.missiles import loadout_stats, missile_type, upgrade_has_effect
from thunderbolt.data.upgrades import TREE_NAMES, next_cost, tier_of, upgrades_in_tree
from thunderbolt.render.backdrop import draw_backdrop
from thunderbolt.save import PurchaseError
from thunderbolt.scenes.base import Scene
from thunderbolt.scenes.flow import open_armoury
from thunderbolt.ui.loadout import WARHEAD_NAMES
from thunderbolt.ui.text import draw_text, wrap_text
from thunderbolt.ui.widgets import draw_key_hints, draw_panel

TREES = ("power", "fuel", "nav")
COL_W = 370
COL_TOP = 110
ROW_H = 74
CANNOT_AFFORD = (120, 60, 50)


class HangarScene(Scene):
    def __init__(self, app) -> None:
        super().__init__(app)
        self.col = 0
        self.row = 0
        self.message = ""
        self.message_ok = True
        self.t = 0.0

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type != pygame.KEYDOWN:
            return
        rows = len(upgrades_in_tree(TREES[self.col]))
        if event.key in (pygame.K_LEFT, pygame.K_a):
            self.col = (self.col - 1) % 3
            self.row = min(self.row, len(upgrades_in_tree(TREES[self.col])) - 1)
        elif event.key in (pygame.K_RIGHT, pygame.K_d):
            self.col = (self.col + 1) % 3
            self.row = min(self.row, len(upgrades_in_tree(TREES[self.col])) - 1)
        elif event.key in (pygame.K_UP, pygame.K_w):
            self.row = (self.row - 1) % rows
        elif event.key in (pygame.K_DOWN, pygame.K_s):
            self.row = (self.row + 1) % rows
        elif event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER):
            self._buy()
        elif event.key == pygame.K_m:
            open_armoury(self.app)
        elif event.key == pygame.K_ESCAPE:
            self.app.pop()

    def _buy(self) -> None:
        upgrade = upgrades_in_tree(TREES[self.col])[self.row]
        try:
            new_state = self.app.save.with_purchase(upgrade.key)
        except PurchaseError as exc:
            self.message, self.message_ok = str(exc), False
            return
        self.app.update_save(new_state)
        tier = tier_of(new_state.upgrades, upgrade.key)
        self.message, self.message_ok = f"Fitted {upgrade.name} tier {tier}.", True

    def update(self, dt: float) -> None:
        self.t += dt

    def draw(self, surface: pygame.Surface) -> None:
        draw_backdrop(surface, CAMPAIGNS[0].theme, self.t, dim=150)
        draw_text(surface, "HANGAR", (config.SCREEN_W // 2, 34), size=34, colour=config.PAPER, anchor="center", bold=True, shadow=True)
        carried = missile_type(self.app.save.missile).name
        draw_text(surface, f"REQUISITION POINTS: {self.app.save.balance}     CARRYING: {carried}", (config.SCREEN_W // 2, 70), size=20,
                  colour=config.BRASS, anchor="center", shadow=True)
        x0 = (config.SCREEN_W - (3 * COL_W + 2 * 20)) // 2
        for ci, tree in enumerate(TREES):
            self._draw_tree(surface, pygame.Rect(x0 + ci * (COL_W + 20), COL_TOP, COL_W, 440), tree, ci == self.col)
        self._draw_stats(surface)
        if self.message:
            draw_text(surface, self.message, (config.SCREEN_W // 2, config.SCREEN_H - 52), size=18,
                      colour=config.GREEN_HUD if self.message_ok else config.RED, anchor="center", shadow=True)
        draw_key_hints(surface, [("ARROWS", "choose"), ("ENTER", "buy"), ("M", "missile"), ("ESC", "back")])

    def _draw_tree(self, surface: pygame.Surface, rect: pygame.Rect, tree: str, active: bool) -> None:
        draw_panel(surface, rect, fill=config.PAPER if active else (190, 180, 150))
        draw_text(surface, TREE_NAMES[tree], (rect.centerx, rect.top + 18), size=22, colour=config.INK, anchor="center", bold=True)
        owned = self.app.save.upgrades
        for ri, up in enumerate(upgrades_in_tree(tree)):
            y = rect.top + 50 + ri * ROW_H
            selected = active and ri == self.row
            row_rect = pygame.Rect(rect.left + 14, y, rect.width - 28, ROW_H - 8)
            if selected:
                pygame.draw.rect(surface, config.BRASS, row_rect, border_radius=4)
            tier = tier_of(owned, up.key)
            draw_text(surface, up.name.upper(), (row_rect.left + 10, y + 6), size=17, colour=config.INK, bold=True)
            for p in range(up.max_tier):
                pip = pygame.Rect(row_rect.right - 12 - (up.max_tier - p) * 16, y + 10, 12, 12)
                pygame.draw.rect(surface, config.OLIVE if p < tier else (150, 140, 110), pip)
                pygame.draw.rect(surface, config.INK, pip, 1)
            cost_text, colour = self._price(up.key)
            draw_text(surface, cost_text, (row_rect.right - 10, y + 30), size=15, colour=colour, anchor="topright")
            blurb = wrap_text(up.blurb, 13, row_rect.width - 110)
            for li, line in enumerate(blurb[:2]):
                draw_text(surface, line, (row_rect.left + 10, y + 28 + li * 15), size=13, colour=(70, 60, 40))

    def _price(self, key: str) -> tuple[str, tuple[int, int, int]]:
        """What the price tag of an upgrade says, and its colour: nothing is priced that would do nothing."""
        save = self.app.save
        cost = next_cost(save.upgrades, key)
        if cost is None:
            return "MAXED", config.GREY
        if not upgrade_has_effect(save.upgrades, save.missile, key):
            return ("BUILT IN" if tier_of(save.upgrades, key) == 0 else "NO MORE TO GAIN"), config.GREY
        return f"{cost} pts", config.OLIVE if cost <= save.balance else CANNOT_AFFORD

    def _draw_stats(self, surface: pygame.Surface) -> None:
        stats = loadout_stats(self.app.save.upgrades, self.app.save.missile)
        rect = pygame.Rect(80, config.SCREEN_H - 150, config.SCREEN_W - 160, 76)
        draw_panel(surface, rect, fill=(40, 42, 46), border=config.GREY)
        items = [("SPEED", f"{stats.speed:.0f} m/s"), ("FUEL", f"{stats.fuel:.0f} s"), ("TURN", f"{stats.turn_rate:.0f} deg/s"),
                 ("PITCH", f"{stats.climb_rate:.0f} deg/s"), ("GLIDE", f"1:{stats.glide_ratio:.0f}"),
                 ("BLAST", f"{stats.blast_radius:.0f} m"), ("WARHEAD", WARHEAD_NAMES[stats.warhead]),
                 ("HEALTH", f"{stats.health:.0f}"), ("WIND", f"x{stats.wind_mult:.2f}")]
        step = (rect.width - 40) // len(items)
        for i, (label, value) in enumerate(items):
            x = rect.left + 20 + i * step + step // 2
            draw_text(surface, label, (x, rect.top + 14), size=13, colour=config.GREY, anchor="center")
            draw_text(surface, value, (x, rect.top + 36), size=20, colour=config.WHITE, anchor="center", bold=True)
