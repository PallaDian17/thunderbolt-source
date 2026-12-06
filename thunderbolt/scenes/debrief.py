"""Post-sortie debrief: score breakdown, stars, points banked, story beat."""
from __future__ import annotations

import pygame

from thunderbolt import config
from thunderbolt.data.campaigns import campaign_for_level
from thunderbolt.data.levels import LEVEL_COUNT, get_level
from thunderbolt.render.backdrop import draw_backdrop
from thunderbolt.scenes.base import Scene
from thunderbolt.save import missiles_unlocked_between
from thunderbolt.scenes.flow import go_to_level_select, open_armoury, open_hangar
from thunderbolt.ui.text import draw_text, wrap_text
from thunderbolt.ui.widgets import draw_key_hints, draw_panel, draw_star
from thunderbolt.world.scoring import (OUTCOME_ARMOUR, OUTCOME_DECOY, OUTCOME_MISS, OUTCOME_SHOT_DOWN, ScoreBreakdown,
                                       SortieFacts)

PANEL = pygame.Rect(240, 60, 800, 600)
FAIL_LINES = {
    OUTCOME_MISS: "Control: 'Negative impact on target. Reload and go again.'",
    OUTCOME_SHOT_DOWN: "Control: 'We lost the signal. The gunners got lucky. Next one won't be.'",
    OUTCOME_ARMOUR: "Control: 'It bounced. That concrete wants a heavier warhead. See the hangar.'",
    OUTCOME_DECOY: "Control: 'That was the decoy. Study the recon photo before you commit.'",
}


class DebriefScene(Scene):
    def __init__(self, app, level_number: int, result: ScoreBreakdown, facts: SortieFacts) -> None:
        super().__init__(app)
        self.level_number = level_number
        self.level = get_level(level_number)
        self.campaign = campaign_for_level(level_number)
        self.result = result
        self.facts = facts
        self.points = 0
        self.new_missiles: tuple = ()      # missiles this sortie unlocked
        self.saved = False
        self.t = 0.0

    def on_enter(self) -> None:
        if self.saved:
            return
        self.saved = True
        new_state, self.points = self.app.save.with_level_result(self.level_number, self.result.total, self.result.stars)
        self.new_missiles = missiles_unlocked_between(self.app.save, new_state)
        self.app.update_save(new_state)

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type != pygame.KEYDOWN:
            return
        if event.key in (pygame.K_n, pygame.K_RETURN, pygame.K_KP_ENTER) and self._can_continue():
            from thunderbolt.scenes.briefing import BriefingScene
            go_to_level_select(self.app, campaign_for_level(self.level_number + 1).number)
            self.app.push(BriefingScene(self.app, self.level_number + 1))
        elif event.key == pygame.K_r:
            from thunderbolt.scenes.play import PlayScene
            self.app.replace(PlayScene(self.app, self.level_number))
        elif event.key == pygame.K_h:
            open_hangar(self.app)
        elif event.key == pygame.K_m:
            open_armoury(self.app)
        elif event.key == pygame.K_ESCAPE:
            go_to_level_select(self.app, self.campaign.number)

    def _can_continue(self) -> bool:
        return self.result.success and self.level_number < LEVEL_COUNT

    def update(self, dt: float) -> None:
        self.t += dt

    def _story_line(self) -> str:
        if self.result.success:
            if self.level.debrief:
                return self.level.debrief
            return "Control: 'Good hit. Bomber crew confirms smoke on target. Come home.'"
        return FAIL_LINES.get(self.result.outcome, "Control: 'Negative result. Debrief and try again.'")

    def draw(self, surface: pygame.Surface) -> None:
        draw_backdrop(surface, self.campaign.theme, self.t, dim=140)
        draw_panel(surface, PANEL)
        cx = PANEL.centerx
        colour = config.OLIVE if self.result.success else config.RED
        draw_text(surface, self.result.outcome, (cx, PANEL.top + 36), size=40, colour=colour, anchor="center", bold=True)
        draw_text(surface, f"SORTIE {self.level_number}: {self.level.name.split(': ', 1)[-1].upper()}",
                  (cx, PANEL.top + 78), size=16, colour=config.INK, anchor="center")
        for i in range(3):
            reveal = self.t > 0.4 + i * 0.35
            draw_star(surface, (cx - 60 + i * 60, PANEL.top + 130), 22, reveal and i < self.result.stars)
        rows = [("ACCURACY", self.result.accuracy), ("SECONDARY TARGETS", self.result.secondary),
                ("FUEL REMAINING", self.result.fuel_bonus), ("CLOSE CALLS", self.result.close_calls),
                ("PENALTIES", self.result.penalties)]
        y = PANEL.top + 185
        for label, value in rows:
            draw_text(surface, label, (PANEL.left + 120, y), size=18, colour=config.INK)
            val_colour = config.RED if value < 0 else config.INK
            draw_text(surface, f"{value:+d}" if label == "PENALTIES" else str(value), (PANEL.right - 120, y),
                      size=18, colour=val_colour, anchor="topright")
            y += 30
        pygame.draw.line(surface, config.INK, (PANEL.left + 120, y + 4), (PANEL.right - 120, y + 4), 2)
        y += 14
        draw_text(surface, "TOTAL", (PANEL.left + 120, y), size=22, colour=config.INK, bold=True)
        draw_text(surface, str(self.result.total), (PANEL.right - 120, y), size=22, colour=config.INK, anchor="topright", bold=True)
        draw_text(surface, f"PAR {self.level.par}", (PANEL.right - 120, y + 26), size=14, colour=config.GREY, anchor="topright")
        y += 56
        banked = f"+{self.points} REQUISITION POINTS" if self.points else "NO POINTS BANKED (destroy the primary target to earn)"
        draw_text(surface, banked, (cx, y), size=18, colour=config.OLIVE if self.points else config.GREY, anchor="center", bold=True)
        draw_text(surface, f"BALANCE {self.app.save.balance}", (cx, y + 24), size=15, colour=config.INK, anchor="center")
        y += 54
        for missile in self.new_missiles:
            draw_text(surface, f"NEW MISSILE UNLOCKED: {missile.name.upper()}  ({missile.role})  -  press M", (cx, y),
                      size=17, colour=config.RED, anchor="center", bold=True)
            y += 24
        y += 6
        for line in wrap_text(self._story_line(), 17, PANEL.width - 160):
            draw_text(surface, line, (cx, y), size=17, colour=(70, 60, 40), anchor="center")
            y += 22
        hints = [("R", "retry"), ("H", "hangar"), ("M", "missile"), ("ESC", "sorties")]
        if self._can_continue():
            hints.insert(0, ("ENTER", "next sortie"))
        draw_key_hints(surface, hints)
