"""Upgrade trees: definitions, costs and how tiers map onto MissileStats."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Mapping

from thunderbolt.config import BASE_STATS, MissileStats


@dataclass(frozen=True)
class Upgrade:
    key: str
    tree: str
    name: str
    blurb: str
    costs: tuple[int, ...]           # cost of tier 1, tier 2, ... (len = max tier)

    @property
    def max_tier(self) -> int:
        return len(self.costs)

    def cost_for_tier(self, tier: int) -> int:
        """Cost to buy `tier` (1-based). Raises ValueError when out of range."""
        if not 1 <= tier <= self.max_tier:
            raise ValueError(f"{self.key} has no tier {tier}")
        return self.costs[tier - 1]


CASING_HEALTH = 50.0             # health each tier of casing adds
CLUSTER_BOMBLETS = 2             # sub-munitions the cluster upgrade adds
BEST_WARHEAD = 3                 # armour piercing: there is nothing better to fit

TREE_NAMES: Mapping[str, str] = {"power": "POWER", "fuel": "FUEL", "nav": "NAVIGATION"}

UPGRADES: tuple[Upgrade, ...] = (
    Upgrade("blast", "power", "Blast Radius", "Wider explosion. Forgives a near miss.",
            (150, 350, 700, 1200, 2000)),
    Upgrade("warhead", "power", "Warhead", "HE > SAP > AP. Needed to crack armoured targets.",
            (500, 1400)),
    Upgrade("casing", "power", "Casing", "Thicker casing. 50 more health per tier.",
            (300, 700, 1500)),
    Upgrade("cluster", "power", "Cluster", "Two sub-munitions burst either side of the main charge.",
            (1800,)),
    Upgrade("tank", "fuel", "Fuel Tank", "More seconds of thrust.",
            (150, 350, 700, 1200, 2000)),
    Upgrade("engine", "fuel", "Engine", "Higher cruise speed. Less time for flak to aim.",
            (400, 900, 1600)),
    Upgrade("fins", "fuel", "Glide Fins", "Better glide ratio after burnout.",
            (250, 600, 1100)),
    Upgrade("afterburner", "fuel", "Afterburner", "Hold SHIFT for a 3 second burst of speed.",
            (900,)),
    Upgrade("control", "nav", "Control Fins", "Sharper turning and climbing.",
            (150, 350, 700, 1200, 2000)),
    Upgrade("gyro", "nav", "Gyro", "Resists wind drift.",
            (300, 700, 1400)),
    Upgrade("lock", "nav", "Target Lock", "Reticle predicts where a moving target will be.",
            (600,)),
    Upgrade("terminal", "nav", "Terminal Camera", "Longer slow motion on final approach.",
            (400, 900)),
    Upgrade("radar", "nav", "Radar", "Minimap shows flak and fighters through fog and night.",
            (800,)),
)

UPGRADE_BY_KEY: Mapping[str, Upgrade] = {u.key: u for u in UPGRADES}


def upgrades_in_tree(tree: str) -> tuple[Upgrade, ...]:
    return tuple(u for u in UPGRADES if u.tree == tree)


MIN_WIND_MULT = 0.3               # no gyro steadies a missile past this share of the wind


def tier_of(owned: Mapping[str, int], key: str) -> int:
    return int(owned.get(key, 0))


def next_cost(owned: Mapping[str, int], key: str) -> int | None:
    """Cost of the next tier, or None when maxed."""
    upgrade = UPGRADE_BY_KEY[key]
    tier = tier_of(owned, key)
    if tier >= upgrade.max_tier:
        return None
    return upgrade.cost_for_tier(tier + 1)


def compute_stats(owned: Mapping[str, int], base: MissileStats = BASE_STATS) -> MissileStats:
    """Fold owned upgrade tiers into a MissileStats. Pure function.

    `base` is the missile being upgraded (data/missiles.py); what it has built in is kept.
    """
    t = lambda key: tier_of(owned, key)  # noqa: E731
    warhead = min(BEST_WARHEAD, base.warhead + t("warhead"))
    return replace(
        base,
        blast_radius=base.blast_radius + 5.4 * t("blast"),
        warhead=warhead,
        damage=base.damage + 70.0 * (warhead - base.warhead) + 10.0 * t("blast"),   # only for tiers that fit
        health=base.health + CASING_HEALTH * t("casing"),
        bomblets=base.bomblets + CLUSTER_BOMBLETS * t("cluster"),
        fuel=base.fuel + 8.8 * t("tank"),
        speed=base.speed + 23.3 * t("engine"),
        glide_ratio=base.glide_ratio + 1.67 * t("fins"),
        afterburner=base.afterburner or t("afterburner") >= 1,
        turn_rate=base.turn_rate + 4.6 * t("control"),
        climb_rate=base.climb_rate + 3.4 * t("control"),
        wind_mult=max(MIN_WIND_MULT, base.wind_mult - 0.233 * t("gyro")),
        target_lock=base.target_lock or t("lock") >= 1,
        terminal_bonus=0.5 * t("terminal"),
        radar=base.radar or t("radar") >= 1,
    )
