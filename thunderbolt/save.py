"""Save game: an immutable SaveState plus JSON load/write with safe fallbacks."""
from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Mapping

from thunderbolt.config import POINTS_PER_SCORE, REPLAY_POINTS_FRACTION
from thunderbolt.data.missiles import (MISSILE_BY_KEY, MISSILES, STANDARD, MissileType, missile_type,
                                       upgrade_has_effect)
from thunderbolt.data.upgrades import UPGRADE_BY_KEY, next_cost, tier_of

log = logging.getLogger(__name__)

SAVE_VERSION = 1
LEVELS_PER_CAMPAIGN = 10
CAMPAIGN_COUNT = 10


class PurchaseError(Exception):
    """Raised when an upgrade cannot be bought."""


class LockedMissileError(Exception):
    """Raised when a missile that has not been unlocked yet is chosen."""


def save_dir() -> Path:
    override = os.environ.get("THUNDERBOLT_SAVE_DIR")
    return Path(override) if override else Path.home() / ".thunderbolt"


def save_path() -> Path:
    return save_dir() / "save.json"


@dataclass(frozen=True)
class SaveState:
    balance: int = 0
    upgrades: Mapping[str, int] = field(default_factory=dict)
    best_scores: Mapping[str, int] = field(default_factory=dict)   # level id -> best score
    stars: Mapping[str, int] = field(default_factory=dict)         # level id -> stars 0..3
    missile: str = STANDARD                                        # which missile is carried (data/missiles.py)

    # --- queries -------------------------------------------------------------------
    def best_score(self, level: int) -> int:
        return int(self.best_scores.get(str(level), 0))

    def stars_for(self, level: int) -> int:
        return int(self.stars.get(str(level), 0))

    def level_cleared(self, level: int) -> bool:
        return self.stars_for(level) >= 1

    def highest_unlocked_level(self) -> int:
        """First level not yet cleared, capped at 100."""
        for level in range(1, CAMPAIGN_COUNT * LEVELS_PER_CAMPAIGN + 1):
            if not self.level_cleared(level):
                return level
        return CAMPAIGN_COUNT * LEVELS_PER_CAMPAIGN

    def level_unlocked(self, level: int) -> bool:
        return 1 <= level <= self.highest_unlocked_level()

    def campaign_unlocked(self, campaign: int) -> bool:
        first_level = (campaign - 1) * LEVELS_PER_CAMPAIGN + 1
        return self.level_unlocked(first_level)

    def total_stars(self) -> int:
        return sum(int(v) for v in self.stars.values())

    def missile_unlocked(self, key: str) -> bool:
        """True once the sortie that unlocks the missile has been cleared (some are open from the start)."""
        gate = missile_type(key).unlock_after
        return gate == 0 or self.level_cleared(gate)

    # --- transitions ---------------------------------------------------------------
    def with_level_result(self, level: int, score: int, stars: int) -> tuple["SaveState", int]:
        """Record a level result. Returns (new_state, points_banked).

        Beating your best banks the improvement in full. The part of a score that was banked before
        pays out again at a reduced rate, so a player short of points can always earn more by flying.
        """
        key = str(level)
        previous = self.best_score(level)
        improvement = max(0, score - previous)
        repeated = min(score, previous)
        points = int((improvement + repeated * REPLAY_POINTS_FRACTION) * POINTS_PER_SCORE)
        new_scores = {**self.best_scores, key: max(previous, score)}
        new_stars = {**self.stars, key: max(self.stars_for(level), stars)}
        return replace(self, balance=self.balance + points, best_scores=new_scores,
                       stars=new_stars), points

    def with_purchase(self, key: str) -> "SaveState":
        if key not in UPGRADE_BY_KEY:
            raise PurchaseError(f"Unknown upgrade '{key}'")
        cost = next_cost(self.upgrades, key)
        if cost is None:
            raise PurchaseError("Already at maximum tier")
        if not upgrade_has_effect(self.upgrades, self.missile, key):
            raise PurchaseError(f"The {missile_type(self.missile).name} gains nothing from this")
        if cost > self.balance:
            raise PurchaseError(f"Need {cost} points, have {self.balance}")
        new_upgrades = {**self.upgrades, key: tier_of(self.upgrades, key) + 1}
        return replace(self, balance=self.balance - cost, upgrades=new_upgrades)

    def with_missile(self, key: str) -> "SaveState":
        """Carry a different missile from now on. Raises LockedMissileError if it is not unlocked yet."""
        chosen = missile_type(key)
        if not self.missile_unlocked(key):
            raise LockedMissileError(f"Clear sortie {chosen.unlock_after} to unlock the {chosen.name}")
        return replace(self, missile=key)

    # --- serialisation -------------------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        return {
            "version": SAVE_VERSION,
            "balance": self.balance,
            "upgrades": dict(self.upgrades),
            "best_scores": dict(self.best_scores),
            "stars": dict(self.stars),
            "missile": self.missile,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "SaveState":
        """Validate loosely: unknown keys are ignored, bad types raise ValueError."""
        try:
            balance = int(data.get("balance", 0))
            upgrades = {str(k): max(0, min(UPGRADE_BY_KEY[str(k)].max_tier, int(v)))
                        for k, v in dict(data.get("upgrades", {})).items() if str(k) in UPGRADE_BY_KEY}
            best_scores = {str(k): int(v) for k, v in dict(data.get("best_scores", {})).items()}
            stars = {str(k): max(0, min(3, int(v))) for k, v in dict(data.get("stars", {})).items()}
        except (TypeError, ValueError, AttributeError) as exc:
            raise ValueError(f"Malformed save data: {exc}") from exc
        if balance < 0:
            raise ValueError("Balance cannot be negative")
        state = cls(balance=balance, upgrades=upgrades, best_scores=best_scores, stars=stars)
        missile = data.get("missile", STANDARD)
        if not isinstance(missile, str) or missile not in MISSILE_BY_KEY or not state.missile_unlocked(missile):
            log.warning("Save names a missile it cannot carry (%r); carrying the %s instead", missile,
                        missile_type(STANDARD).name)
            return state
        return replace(state, missile=missile)


def missiles_unlocked_between(before: SaveState, after: SaveState) -> tuple[MissileType, ...]:
    """The missiles that could not be carried before and can be now."""
    return tuple(m for m in MISSILES if after.missile_unlocked(m.key) and not before.missile_unlocked(m.key))


def load_save(path: Path | None = None) -> SaveState:
    """Load the save file. Missing or corrupt files yield a fresh state (corruption is logged)."""
    path = path or save_path()
    if not path.exists():
        return SaveState()
    try:
        with path.open("r", encoding="utf-8") as fh:
            return SaveState.from_dict(json.load(fh))
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        log.error("Save file %s unreadable (%s); starting fresh", path, exc)
        return SaveState()


def write_save(state: SaveState, path: Path | None = None) -> None:
    """Write atomically: temp file then rename."""
    path = path or save_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        json.dump(state.to_dict(), fh, indent=2)
    tmp.replace(path)
