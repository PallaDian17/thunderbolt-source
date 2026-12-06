"""What a missile can do, in the form the screens show it: a row per number with a bar, and its built-in kit in words."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Callable

from thunderbolt.config import MissileStats
from thunderbolt.data.missiles import MISSILES, loadout_stats
from thunderbolt.data.upgrades import UPGRADES

WARHEAD_NAMES = {1: "HE", 2: "SAP", 3: "AP"}


@dataclass(frozen=True)
class StatRow:
    label: str
    value: str        # the number as the player reads it
    frac: float       # 0..1: how long its bar is, 1 being the best any missile can reach


@dataclass(frozen=True)
class _Stat:
    label: str
    field: str
    text: Callable[[float], str]
    less_is_better: bool = False


STATS: tuple[_Stat, ...] = (
    _Stat("SPEED", "speed", lambda v: f"{v:.0f} m/s"),
    _Stat("FUEL", "fuel", lambda v: f"{v:.0f} s"),
    _Stat("TURN", "turn_rate", lambda v: f"{v:.0f} deg/s"),
    _Stat("GLIDE", "glide_ratio", lambda v: f"1:{v:.1f}"),
    _Stat("BLAST", "blast_radius", lambda v: f"{v:.0f} m"),
    _Stat("POWER", "damage", lambda v: f"{v:.0f}"),
    _Stat("HEALTH", "health", lambda v: f"{v:.0f}"),
    _Stat("STEADY", "wind_mult", lambda v: f"drift x{v:.2f}", less_is_better=True),
)


@lru_cache(maxsize=None)
def _best(stat: _Stat) -> float:
    """The best value of one number over every missile with every upgrade fitted."""
    everything = {u.key: u.max_tier for u in UPGRADES}
    values = [getattr(loadout_stats(everything, m.key), stat.field) for m in MISSILES]
    return min(values) if stat.less_is_better else max(values)


def _frac(stat: _Stat, value: float) -> float:
    best = _best(stat)
    if stat.less_is_better:
        return 1.0 if value <= best else best / value
    return min(1.0, value / best) if best > 0 else 0.0


def stat_rows(stats: MissileStats) -> tuple[StatRow, ...]:
    return tuple(StatRow(s.label, s.text(getattr(stats, s.field)), _frac(s, getattr(stats, s.field))) for s in STATS)


def traits(stats: MissileStats) -> tuple[str, ...]:
    """What the missile carries besides its numbers: the warhead first, then anything fitted."""
    fitted = [(True, f"{WARHEAD_NAMES[stats.warhead]} warhead"), (stats.bomblets > 0, f"{stats.bomblets} bomblets"),
              (stats.afterburner, "Afterburner"), (stats.target_lock, "Target lock"), (stats.radar, "Radar")]
    return tuple(text for present, text in fitted if present)
