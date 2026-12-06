"""Difficulty curves: level number d (1..100) -> tuning parameters. Pure functions."""
from __future__ import annotations


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * max(0.0, min(1.0, t))


def frac(d: int) -> float:
    """0 at level 1, 1 at level 100."""
    return (d - 1) / 99.0


def level_length(d: int) -> float:
    return round(_lerp(1100.0, 3600.0, frac(d)), -1)


def target_count(d: int) -> int:
    if d <= 10:
        return 1
    if d <= 40:
        return 2
    return 3


def flak_count(d: int) -> int:
    if d <= 10:
        return 0
    return 1 + (d - 11) // 14


def flak_rate(d: int) -> float:
    return round(_lerp(0.45, 1.25, frac(d)), 2)


def flak_spread(d: int) -> float:
    return round(_lerp(16.0, 11.0, frac(d)), 1)


def flak_radius(d: int) -> float:
    return round(_lerp(3.5, 5.0, frac(d)), 1)


def mover_speed(d: int) -> float:
    if d <= 10:
        return 0.0
    return round(_lerp(6.0, 35.0, (d - 11) / 89.0), 1)


def mover_chance(d: int) -> float:
    if d <= 10:
        return 0.0
    return _lerp(0.5, 0.9, (d - 11) / 89.0)


def balloon_count(d: int) -> int:
    return 2 + d // 15


def wall_count(d: int) -> int:
    return 2 + d // 20


def ring_count(d: int) -> int:
    return 3 + max(0, d - 90) // 2


def fighter_count(d: int) -> int:
    return 1 + max(0, d - 71) // 8


def searchlight_count(d: int) -> int:
    return 2 + max(0, d - 51) // 15


THREATS_FROM_LEVEL = 6            # from here on things shoot back: gun nests, rocket launchers, planes


def _stepped(d: int, every: int) -> int:
    """None before the threats begin, then one, and one more every `every` levels."""
    return 0 if d < THREATS_FROM_LEVEL else 1 + (d - THREATS_FROM_LEVEL) // every


def gun_nest_count(d: int) -> int:
    return _stepped(d, 24)


def rocket_site_count(d: int) -> int:
    return _stepped(d, 30)


def plane_count(d: int) -> int:
    return _stepped(d, 45)


def gun_rate(d: int) -> float:
    """Rounds a second within a machine-gun burst."""
    return round(_lerp(7.0, 10.0, frac(d)), 1)


def gun_spread(d: int) -> float:
    """Metres by which a machine-gun round scatters: tighter later on, never a sniper."""
    return round(_lerp(5.5, 3.8, frac(d)), 1)


def primary_x_spread(d: int) -> float:
    return _lerp(40.0, 110.0, frac(d))


def par_score(d: int, n_targets: int) -> int:
    return int(1000 + 300 * (n_targets - 1) + 4 * d)


def difficulty_index(d: int) -> float:
    """A single monotonic number used by tests and the level-select screen."""
    return (level_length(d) / 100.0 + flak_count(d) * 6 + flak_rate(d) * 4 + mover_speed(d) * 0.5
            + target_count(d) * 2 + (16.0 - flak_spread(d))
            + gun_nest_count(d) * 3 + rocket_site_count(d) * 5 + plane_count(d) * 3)
