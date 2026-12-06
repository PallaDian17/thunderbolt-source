"""The missiles a player can carry. Each is a different starting point; the upgrade trees build on whichever is chosen.

None is better at everything: each gains somewhere and gives something up. They unlock as sorties are
cleared, not for points, so choosing one never costs an upgrade.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Mapping

from thunderbolt.config import BASE_STATS, MissileStats
from thunderbolt.data.abilities import BRACE, FLARES, FUSE, SPRINT, STICK, WINGS
from thunderbolt.data.upgrades import UPGRADE_BY_KEY, compute_stats, next_cost, tier_of

STANDARD = "standard"


@dataclass(frozen=True)
class MissileType:
    key: str
    name: str
    role: str                 # two or three words: what it is for
    blurb: str
    unlock_after: int         # the sortie that must be cleared before it can be carried; 0 = from the start
    base: MissileStats        # what it is before any upgrade
    model: str                # key of its 3D model (render/models.py)
    ability: str              # what the action key does (data/abilities.py)


MISSILES: tuple[MissileType, ...] = (
    MissileType(STANDARD, "Mk II Thunderbolt", "ALL-ROUNDER",
                "The service missile. Nothing it cannot do, nothing it does best.", 0, BASE_STATS, "missile", FLARES),
    MissileType("veteran", "Mk I Bulldog", "OLD AND TOUGH",
                "The first of the line. Slow and heavy on the stick, but its thick casing shrugs off hits "
                "and the slow run-in gives time to think.", 0,
                replace(BASE_STATS, speed=100.0, fuel=20.0, turn_rate=20.0, climb_rate=17.0, wind_mult=1.15,
                        glide_ratio=3.5, blast_radius=20.0, damage=110.0, health=160.0), "missile_veteran", BRACE),
    MissileType("longbow", "Mk III Longbow", "LONG RANGE",
                "Extra tanks and long wings: it flies half as far again and glides on after burnout. "
                "The warhead is small, so it has to land close.", 10,
                replace(BASE_STATS, speed=125.0, fuel=25.0, glide_ratio=6.5, blast_radius=14.0, damage=85.0,
                        health=80.0), "missile_longbow", WINGS),
    MissileType("hammer", "Mk IV Hammer", "HEAVY WARHEAD",
                "A semi-armour-piercing charge half as big again. Cracks light armour as it comes and "
                "forgives a near miss, but it is slow, short-legged and turns like a lorry.", 20,
                replace(BASE_STATS, speed=108.0, fuel=15.0, turn_rate=19.0, climb_rate=16.0, glide_ratio=3.2,
                        blast_radius=26.0, damage=170.0, warhead=2, health=130.0), "missile_hammer", FUSE),
    MissileType("swarm", "Mk V Swarm", "CLUSTER",
                "Bursts into six bomblets that come down in a wide ring. Wrecks convoys and camps; "
                "each charge is small, so thick walls stand.", 30,
                replace(BASE_STATS, speed=116.0, blast_radius=13.0, bomblets=6, bomblet_spread=2.2), "missile_swarm", STICK),
    MissileType("arrow", "Mk VI Arrow", "NEW GENERATION",
                "Fast, sharp and steady in a crosswind, with target lock and radar built in. "
                "Light casing and a light warhead: fly it well or lose it.", 50,
                replace(BASE_STATS, speed=150.0, fuel=14.0, turn_rate=32.0, climb_rate=27.0, wind_mult=0.6,
                        glide_ratio=4.5, blast_radius=14.0, damage=90.0, health=70.0, target_lock=True, radar=True),
                "missile_arrow", SPRINT),
)

MISSILE_BY_KEY: Mapping[str, MissileType] = {m.key: m for m in MISSILES}


def missile_type(key: str) -> MissileType:
    try:
        return MISSILE_BY_KEY[key]
    except (KeyError, TypeError) as exc:
        raise ValueError(f"no missile called '{key}'") from exc


def loadout_stats(upgrades: Mapping[str, int], missile: str = STANDARD) -> MissileStats:
    """What the chosen missile can do with the upgrades owned fitted to it."""
    return compute_stats(upgrades, missile_type(missile).base)


def upgrade_has_effect(upgrades: Mapping[str, int], missile: str, key: str) -> bool:
    """Whether the next tier of `key` would change the missile carried.

    False once the upgrade is at its top tier, and for what a missile has built in or cannot use:
    target lock on one that already has it, a warhead tier past the best there is.
    """
    if key not in UPGRADE_BY_KEY:
        raise ValueError(f"no upgrade called '{key}'")
    if next_cost(upgrades, key) is None:
        return False
    one_more = {**upgrades, key: tier_of(upgrades, key) + 1}
    return loadout_stats(one_more, missile) != loadout_stats(upgrades, missile)
