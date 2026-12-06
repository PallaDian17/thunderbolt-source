"""Level provider: boss dicts or generated dicts, validated into Level objects and cached."""
from __future__ import annotations

from functools import lru_cache

from thunderbolt.data.bosses import boss_level, is_boss
from thunderbolt.data.generator import generate_level
from thunderbolt.data.threat_gen import with_threats
from thunderbolt.world.level import Level, level_from_dict

LEVEL_COUNT = 100


@lru_cache(maxsize=None)
def get_level(n: int) -> Level:
    if not 1 <= n <= LEVEL_COUNT:
        raise ValueError(f"level {n} out of range 1..{LEVEL_COUNT}")
    data = boss_level(n) if is_boss(n) else generate_level(n)
    return level_from_dict(with_threats(data, n))


def all_levels() -> tuple[Level, ...]:
    return tuple(get_level(n) for n in range(1, LEVEL_COUNT + 1))
