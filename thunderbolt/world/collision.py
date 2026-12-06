"""Geometry tests and blast resolution."""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

from thunderbolt.config import MissileStats
from thunderbolt.world.targets import Target

CLUSTER_OFFSET_M = 9.0            # how far from the main charge a bomblet lands, before any extra spread
CLUSTER_RADIUS_MULT = 0.7         # a bomblet's blast against the main charge's
CLUSTER_DAMAGE_MULT = 0.6
CLUSTER_ROW_STEP = 0.8            # a row's bomblets are this share of the ring's radius apart


def dist3(ax: float, ay: float, az: float, bx: float, by: float, bz: float) -> float:
    return math.sqrt((ax - bx) ** 2 + (ay - by) ** 2 + (az - bz) ** 2)


def dist2(ax: float, az: float, bx: float, bz: float) -> float:
    return math.hypot(ax - bx, az - bz)


def in_sphere(px: float, py: float, pz: float, cx: float, cy: float, cz: float, r: float) -> bool:
    return dist3(px, py, pz, cx, cy, cz) <= r


def in_box(px: float, py: float, pz: float, cx: float, cz: float, width: float, height: float,
           depth: float) -> bool:
    return (abs(px - cx) <= width / 2 and 0.0 <= py <= height and abs(pz - cz) <= depth / 2)


def blast_damage(distance: float, radius: float, damage: float) -> float:
    """Full damage at the centre, half at the edge, nothing outside."""
    if distance > radius or radius <= 0:
        return 0.0
    return damage * (1.0 - 0.5 * distance / radius)


@dataclass(frozen=True)
class BlastResult:
    targets: tuple[Target, ...]
    destroyed: tuple[Target, ...]
    armour_blocked: tuple[Target, ...]
    nostrike_hit: tuple[Target, ...]
    primary_distance: float | None     # ground distance from the nearest charge to the primary's footprint edge


def apply_blast(targets: tuple[Target, ...], x: float, z: float, radius: float, damage: float,
                warhead: int) -> BlastResult:
    """Resolve a detonation at ground point (x, z). Pure: returns new target tuple."""
    new_targets: list[Target] = []
    destroyed: list[Target] = []
    blocked: list[Target] = []
    nostrike: list[Target] = []
    primary_distance: float | None = None
    for t in targets:
        edge_distance = max(0.0, dist2(x, z, t.x, t.z) - t.footprint)
        if t.spec.primary:
            primary_distance = edge_distance
        dmg = blast_damage(edge_distance, radius, damage)
        if dmg <= 0 or t.destroyed:
            new_targets.append(t)
            continue
        if t.spec.nostrike:
            nostrike.append(t)
        if warhead <= t.spec.armour:
            blocked.append(t)
            new_targets.append(t)
            continue
        hp = t.hp - dmg
        if hp <= 0:
            nt = replace(t, hp=0.0, destroyed=True)
            destroyed.append(nt)
        else:
            nt = replace(t, hp=hp)
        new_targets.append(nt)
    return BlastResult(tuple(new_targets), tuple(destroyed), tuple(blocked), tuple(nostrike),
                       primary_distance)


def bomblet_offsets(count: int, spread: float, line_yaw: float | None = None) -> tuple[tuple[float, float], ...]:
    """Where `count` bomblets land round the main charge, as (dx, dz).

    Evenly round a ring, the first to the right; or, given a heading in degrees, in an evenly spaced
    row along that heading with the main charge in the middle.
    """
    if count < 0:
        raise ValueError(f"bomblet count must not be negative, got {count}")
    if spread <= 0:
        raise ValueError(f"bomblet spread must be positive, got {spread}")
    ring = CLUSTER_OFFSET_M * spread
    if line_yaw is not None:
        across, along = math.sin(math.radians(line_yaw)), math.cos(math.radians(line_yaw))
        places = ((i - (count - 1) / 2.0) * ring * CLUSTER_ROW_STEP for i in range(count))
        return tuple((across * d, along * d) for d in places)
    return tuple((ring * math.cos(2.0 * math.pi * i / count), ring * math.sin(2.0 * math.pi * i / count))
                 for i in range(count))


def _unseen(found: tuple[Target, ...], known: list[Target]) -> list[Target]:
    seen = {id(t.spec) for t in known}
    return [t for t in found if id(t.spec) not in seen]


def _nearer(so_far: float | None, bomblet_distance: float | None) -> float | None:
    """The closer of the best distance so far and a bomblet's, in terms of the main blast.

    A bomblet's blast is smaller, so its distance is stretched by the same amount: half way out of a
    bomblet's blast counts as half way out of the main one.
    """
    if bomblet_distance is None:
        return so_far
    scaled = bomblet_distance / CLUSTER_RADIUS_MULT
    return scaled if so_far is None else min(so_far, scaled)


def apply_cluster(targets: tuple[Target, ...], x: float, z: float, radius: float, stats: MissileStats,
                  line_yaw: float | None = None) -> BlastResult:
    """Resolve a detonation and the bomblets thrown out round it. Pure; nothing is counted twice.

    The distance to the primary is that of whichever charge landed nearest it. `line_yaw` lays the
    bomblets in a row along that heading instead of a ring.
    """
    result = apply_blast(targets, x, z, radius, stats.damage, stats.warhead)
    if stats.bomblets <= 0 or radius <= 0:
        return result
    destroyed, blocked, nostrike = list(result.destroyed), list(result.armour_blocked), list(result.nostrike_hit)
    targets, nearest = result.targets, result.primary_distance
    for dx, dz in bomblet_offsets(stats.bomblets, stats.bomblet_spread, line_yaw):
        sub = apply_blast(targets, x + dx, z + dz, radius * CLUSTER_RADIUS_MULT, stats.damage * CLUSTER_DAMAGE_MULT,
                          stats.warhead)
        targets, nearest = sub.targets, _nearer(nearest, sub.primary_distance)
        destroyed += _unseen(sub.destroyed, destroyed)
        blocked += _unseen(sub.armour_blocked, blocked)
        nostrike += _unseen(sub.nostrike_hit, nostrike)
    return BlastResult(targets, tuple(destroyed), tuple(blocked), tuple(nostrike), nearest)
