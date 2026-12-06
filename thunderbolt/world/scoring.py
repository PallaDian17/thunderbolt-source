"""Score breakdown, stars and outcome text for one sortie."""
from __future__ import annotations

from dataclasses import dataclass

from thunderbolt import config

OUTCOME_DIRECT = "DIRECT HIT"
OUTCOME_HIT = "TARGET DESTROYED"
OUTCOME_MISS = "MISSED"
OUTCOME_SHOT_DOWN = "SHOT DOWN"
OUTCOME_ARMOUR = "ARMOUR TOO THICK"
OUTCOME_DECOY = "WRONG TARGET"


@dataclass(frozen=True)
class SortieFacts:
    """Everything scoring needs to know about how the sortie ended."""
    primary_destroyed: bool
    primary_distance: float | None       # metres from blast to primary footprint, None if no blast
    blast_radius: float
    secondaries_destroyed: int
    fuel_left: float
    close_calls: int
    nostrike_hits: int
    decoy_hit: bool
    missile_destroyed: bool
    armour_blocked: bool
    par: int


@dataclass(frozen=True)
class ScoreBreakdown:
    accuracy: int
    secondary: int
    fuel_bonus: int
    close_calls: int
    penalties: int
    total: int
    stars: int
    outcome: str

    @property
    def success(self) -> bool:
        return self.stars >= 1


def stars_for(total: int, par: int, hit: bool) -> int:
    if not hit:
        return 0
    if par > 0 and total >= par * config.STAR_THREE_FRACTION:
        return 3
    if par > 0 and total >= par * config.STAR_TWO_FRACTION:
        return 2
    return 1


def compute_score(f: SortieFacts) -> ScoreBreakdown:
    """Pure scoring. Only a destroyed primary earns stars."""
    accuracy = 0
    if f.primary_destroyed and f.primary_distance is not None and f.blast_radius > 0:
        closeness = max(0.0, 1.0 - f.primary_distance / f.blast_radius)
        accuracy = int(round(config.SCORE_ACCURACY_MAX * (0.4 + 0.6 * closeness)))
    secondary = f.secondaries_destroyed * config.SCORE_SECONDARY_HIT
    fuel_bonus = int(f.fuel_left * config.SCORE_PER_FUEL_SECOND) if f.primary_destroyed else 0
    close = 0
    for i in range(f.close_calls):
        close += config.SCORE_CLOSE_CALL * min(4, i + 1)
    penalties = f.nostrike_hits * config.SCORE_NO_STRIKE_PENALTY
    total = max(0, accuracy + secondary + fuel_bonus + close + penalties)
    if not f.primary_destroyed:
        total = min(total, 0)  # a miss banks nothing
    stars = stars_for(total, f.par, f.primary_destroyed)
    if f.missile_destroyed:
        outcome = OUTCOME_SHOT_DOWN
    elif f.primary_destroyed:
        outcome = OUTCOME_DIRECT if (f.primary_distance or 0.0) < 1.0 else OUTCOME_HIT
    elif f.armour_blocked:
        outcome = OUTCOME_ARMOUR
    elif f.decoy_hit:
        outcome = OUTCOME_DECOY
    else:
        outcome = OUTCOME_MISS
    return ScoreBreakdown(accuracy, secondary, fuel_bonus, close, penalties, total, stars, outcome)
