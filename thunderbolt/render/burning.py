"""A wreck on fire: licks of flame at its base and a column of smoke above. Pure, and a function of the clock.

Each lick and each puff of smoke runs through a short cycle again and again (rise, swell, fade), out
of step with its neighbours, so the fire never repeats in a way the eye can follow and needs no state.
"""
from __future__ import annotations

from thunderbolt.render.blast import ASH, SOOT, mix, roll, smooth
from thunderbolt.render.plume import Colour, Puff

Vec3 = tuple[float, float, float]

FLAME_LICKS = 10
FLAME_HEIGHT = 1.1                # sizes of the wreck that a lick climbs before it goes out
FLAME_RADIUS = 0.34
FLAME_ALPHA = 0.72
FLAME_COVER = 0.85
FLAME_CYCLES_PER_S = (1.3, 0.9)   # slowest lick, and how much faster the quickest is
FLAME_SPREAD = 0.45               # how far from the middle of the wreck the licks stand
SMOKE_PUFFS = 10
SMOKE_HEIGHT = 5.5                # sizes of the wreck the smoke climbs before it has thinned away
SMOKE_RADIUS = (0.4, 1.1)         # at the base, and how much it has gained at the top
SMOKE_ALPHA = 0.62
SMOKE_CYCLES_PER_S = 0.2
SMOKE_LEAN = 1.2                  # sizes of the wreck the top of the column has drifted downwind
SMOKE_SOFTNESS = 0.5
HOT: Colour = (1.0, 0.86, 0.42)
EMBER: Colour = (0.85, 0.26, 0.06)


def _lick(at: Vec3, size: float, time: float, strength: float, seed: int, index: int) -> Puff:
    rate = FLAME_CYCLES_PER_S[0] + FLAME_CYCLES_PER_S[1] * roll(seed, index, 0)
    phase = (time * rate + roll(seed, index, 1)) % 1.0
    reach = size * FLAME_SPREAD
    x = at[0] + (roll(seed, index, 2) - 0.5) * 2.0 * reach
    z = at[2] + (roll(seed, index, 3) - 0.5) * 2.0 * reach
    radius = size * FLAME_RADIUS * (1.0 - 0.6 * phase)
    y = at[1] + radius * 0.6 + size * FLAME_HEIGHT * phase
    alpha = FLAME_ALPHA * strength * smooth(phase / 0.15) * (1.0 - phase)
    return Puff(x, y, z, radius, mix(HOT, EMBER, phase), alpha, 0.4, cover=FLAME_COVER)


def _smoke(at: Vec3, size: float, time: float, strength: float, seed: int, index: int) -> Puff:
    phase = (time * SMOKE_CYCLES_PER_S + (index + roll(seed, index, 4)) / SMOKE_PUFFS) % 1.0
    radius = size * (SMOKE_RADIUS[0] + SMOKE_RADIUS[1] * phase)
    x = at[0] + size * (SMOKE_LEAN * phase * phase + 0.2 * (roll(seed, index, 5) - 0.5))
    y = at[1] + radius * 0.5 + size * SMOKE_HEIGHT * phase
    alpha = SMOKE_ALPHA * strength * smooth(phase / 0.12) * (1.0 - phase) ** 1.3
    return Puff(x, y, at[2], radius, mix(SOOT, ASH, 0.15 + 0.7 * phase), alpha, SMOKE_SOFTNESS, additive=False)


def burning_puffs(at: Vec3, size: float, time: float, strength: float = 1.0, seed: int = 0) -> tuple[Puff, ...]:
    """The fire on a wreck `size` metres across at `at`: smoke first, then the flames over it.

    `strength` runs from 0 (not alight yet) to 1 (full blaze), for a fire that catches gradually.
    """
    if size <= 0:
        raise ValueError(f"wreck size must be positive, got {size}")
    if not 0.0 <= strength <= 1.0:
        raise ValueError(f"fire strength must be between 0 and 1, got {strength}")
    if strength == 0.0:
        return ()
    smoke = tuple(_smoke(at, size, time, strength, seed, index) for index in range(SMOKE_PUFFS))
    return smoke + tuple(_lick(at, size, time, strength, seed, index) for index in range(FLAME_LICKS))
