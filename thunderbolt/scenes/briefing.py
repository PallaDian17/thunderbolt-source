"""Pre-sortie briefing: story text, recon photo, weather, warnings."""
from __future__ import annotations

from typing import Mapping

import pygame

from thunderbolt import config
from thunderbolt.data.abilities import ACTION_KEY_NAME, ability as ability_named
from thunderbolt.data.campaigns import campaign_for_level
from thunderbolt.data.levels import LEVEL_COUNT, get_level
from thunderbolt.data.missiles import loadout_stats, missile_type
from thunderbolt.data.upgrades import UPGRADE_BY_KEY
from thunderbolt.render.backdrop import draw_backdrop
from thunderbolt.scenes.base import Scene
from thunderbolt.scenes.flow import open_armoury, open_hangar
from thunderbolt.ui.loadout import WARHEAD_NAMES
from thunderbolt.ui.text import draw_text, wrap_text
from thunderbolt.ui.widgets import draw_key_hints, draw_panel

TYPE_SPEED_CPS = 55.0
WARHEAD_LOOKAHEAD = 4            # warn this many sorties before armour the player cannot crack yet
LEFT = pygame.Rect(60, 70, 740, 580)
RIGHT = pygame.Rect(830, 70, 390, 580)


def upcoming_armour(level_number: int, warhead: int, lookahead: int = WARHEAD_LOOKAHEAD) -> tuple[int, int] | None:
    """(sortie, warhead tier) of the first sortie soon after this one whose armour needs a better warhead."""
    last = min(LEVEL_COUNT, level_number + lookahead)
    for n in range(level_number + 1, last + 1):
        needed = get_level(n).min_warhead
        if needed > warhead:
            return n, needed
    return None


def warhead_cost(upgrades: Mapping[str, int], warhead: int) -> int:
    """Points needed to go from the warhead fitted now to the given warhead (1 = HE, 2 = SAP, 3 = AP)."""
    costs = UPGRADE_BY_KEY["warhead"].costs
    return sum(costs[upgrades.get("warhead", 0):warhead - 1])


class BriefingScene(Scene):
    def __init__(self, app, level_number: int) -> None:
        super().__init__(app)
        self.level_number = level_number
        self.level = get_level(level_number)
        self.campaign = campaign_for_level(level_number)
        self.stats = loadout_stats(app.save.upgrades, app.save.missile)
        self.t = 0.0
        self.shown_chars = 0.0

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type != pygame.KEYDOWN:
            return
        if event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER):
            if self.shown_chars < len(self.level.briefing):
                self.shown_chars = float(len(self.level.briefing))
            else:
                from thunderbolt.scenes.play import PlayScene
                self.app.replace(PlayScene(self.app, self.level_number))
        elif event.key == pygame.K_h:
            open_hangar(self.app)
        elif event.key == pygame.K_m:
            open_armoury(self.app)
        elif event.key == pygame.K_ESCAPE:
            self.app.pop()

    def on_enter(self) -> None:
        self.stats = loadout_stats(self.app.save.upgrades, self.app.save.missile)

    def update(self, dt: float) -> None:
        self.t += dt
        self.shown_chars = min(len(self.level.briefing), self.shown_chars + TYPE_SPEED_CPS * dt)

    def _warnings(self) -> list[str]:
        out = []
        if self.level.min_warhead > self.stats.warhead:
            out.append(f"INTEL: target armour needs a {WARHEAD_NAMES[self.level.min_warhead]} warhead. "
                       f"You carry {WARHEAD_NAMES[self.stats.warhead]}. Visit the hangar (H).")
        ahead = upcoming_armour(self.level_number, self.stats.warhead)
        if ahead is not None and self.level.min_warhead <= self.stats.warhead:
            cost = warhead_cost(self.app.save.upgrades, ahead[1])
            out.append(f"INTEL: sortie {ahead[0]} is armoured and needs a {WARHEAD_NAMES[ahead[1]]} warhead. "
                       f"Keep {cost} points for it.")
        needed = self.level.length / max(1.0, self.stats.speed) + 2
        if needed > self.stats.fuel + 4:
            out.append("INTEL: fuel is marginal for this range. Fly straight, glide the last stretch.")
        if any(t.decoy for t in self.level.targets):
            out.append("INTEL: decoys reported near the target. Check the photo before you commit.")
        if any(t.nostrike for t in self.level.targets):
            out.append("ORDERS: a protected building stands near the target. Do not hit it.")
        return out

    def draw(self, surface: pygame.Surface) -> None:
        draw_backdrop(surface, self.campaign.theme, self.t, dim=130)
        draw_panel(surface, LEFT)
        x, y = LEFT.left + 28, LEFT.top + 22
        draw_text(surface, f"SORTIE {self.level_number}  -  {self.campaign.location.upper()}, {self.campaign.year}",
                  (x, y), size=16, colour=config.OLIVE)
        draw_text(surface, self.level.name.split(": ", 1)[-1].upper(), (x, y + 24), size=32, colour=config.INK, bold=True)
        if self.level.boss:
            draw_text(surface, "BOSS SORTIE", (LEFT.right - 28, y + 30), size=20, colour=config.RED, anchor="topright", bold=True)
        pygame.draw.line(surface, config.INK, (x, y + 70), (LEFT.right - 28, y + 70), 2)
        text = self.level.briefing[: int(self.shown_chars)]
        yy = y + 86
        for line in wrap_text(text, 21, LEFT.width - 56):
            draw_text(surface, line, (x, yy), size=21, colour=config.INK)
            yy += 28
        yy = max(yy + 16, y + 250)
        draw_text(surface, "OBJECTIVES", (x, yy), size=16, colour=config.OLIVE, bold=True)
        yy += 24
        for t in self.level.targets:
            if t.nostrike:
                continue
            tag = "PRIMARY" if t.primary else ("DECOY?" if t.decoy else "BONUS")
            if t.decoy:
                tag = "BONUS"  # never reveal the decoy outright
            draw_text(surface, f"[{tag}] {t.label or t.kind}" + ("  (moving)" if t.move else "")
                      + ("  (armoured)" if t.armour else ""), (x + 10, yy), size=18, colour=config.INK)
            yy += 24
        yy += 10
        for w in self._warnings():
            for line in wrap_text(w, 17, LEFT.width - 56):
                draw_text(surface, line, (x, yy), size=17, colour=config.RED, bold=True)
                yy += 22
        self._draw_photo(surface)
        hint = "ENTER to launch" if self.shown_chars >= len(self.level.briefing) else "ENTER to skip"
        draw_key_hints(surface, [("ENTER", hint.split(" to ")[1]), ("M", "missile"), ("H", "hangar"), ("ESC", "back")])

    def _ability_line(self) -> str:
        """What the action key does on the missile carried, and how many times."""
        ability = ability_named(missile_type(self.app.save.missile).ability)
        return f"{ability.name.capitalize()}, {'once' if ability.charges == 1 else f'{ability.charges} uses'}"

    def _draw_photo(self, surface: pygame.Surface) -> None:
        draw_panel(surface, RIGHT, fill=(60, 62, 66), border=config.PAPER)
        photo = RIGHT.inflate(-40, -40)
        photo.height = 260
        pygame.draw.rect(surface, (150, 146, 134), photo)
        sprite = self.app.assets.get_scaled_to_width(self.level.primary.kind, min(photo.width - 40, 300))
        surface.blit(sprite, sprite.get_rect(center=photo.center))
        pygame.draw.rect(surface, config.PAPER, photo, 3)
        draw_text(surface, "RECON PHOTO", (photo.left + 8, photo.top + 8), size=14, colour=config.INK)
        draw_text(surface, (self.level.primary.label or self.level.primary.kind).upper(), (photo.centerx, photo.bottom + 10),
                  size=20, colour=config.PAPER, anchor="midtop", bold=True)
        w = self.level.weather
        rows = [("WIND", f"{abs(w.wind_x):.0f} m/s {'from the left' if w.wind_x > 0 else 'from the right' if w.wind_x < 0 else ''}"),
                ("VISIBILITY", f"{w.fog:.0f} m" + (f", {w.precipitation}" if w.precipitation != 'none' else "")),
                ("TIME", w.time_of_day), ("RANGE", f"{self.level.length:.0f} m"),
                ("MISSILE", missile_type(self.app.save.missile).name),
                (f"{ACTION_KEY_NAME} KEY", self._ability_line()),
                ("YOUR FUEL", f"{self.stats.fuel:.0f} s at {self.stats.speed:.0f} m/s"),
                ("WARHEAD", f"{WARHEAD_NAMES[self.stats.warhead]}, blast {self.stats.blast_radius:.0f} m"),
                ("PAR", str(self.level.par))]
        yy = photo.bottom + 50
        for label, value in rows:
            draw_text(surface, label, (RIGHT.left + 28, yy), size=15, colour=config.GREY)
            draw_text(surface, value, (RIGHT.right - 28, yy), size=16, colour=config.PAPER, anchor="topright")
            yy += 25
