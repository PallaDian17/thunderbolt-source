"""Runtime target state and movement. Pure step functions."""
from __future__ import annotations

from dataclasses import dataclass, replace

from thunderbolt.world.level import Level, TargetSpec


@dataclass(frozen=True)
class Target:
    spec: TargetSpec
    x: float
    z: float
    hp: float
    dir_x: float = 1.0
    destroyed: bool = False

    @property
    def kind(self) -> str:
        return self.spec.kind

    @property
    def footprint(self) -> float:
        return self.spec.footprint


def build_targets(level: Level) -> tuple[Target, ...]:
    return tuple(Target(spec=t, x=t.x, z=t.z, hp=t.hp,
                        dir_x=t.move.dir_x if t.move else 1.0) for t in level.targets)


def step_target(t: Target, dt: float) -> Target:
    """Move along x, bouncing inside the spec's range; optionally creep along z."""
    move = t.spec.move
    if move is None or move.speed <= 0 or t.destroyed:
        return t
    x = t.x + t.dir_x * move.speed * dt
    dir_x = t.dir_x
    lo, hi = t.spec.x - move.range_x, t.spec.x + move.range_x
    if x > hi:
        x, dir_x = hi - (x - hi), -1.0      # reflect so prediction and stepping agree
    elif x < lo:
        x, dir_x = lo + (lo - x), 1.0
    z = t.z + move.dir_z * move.speed * dt
    return replace(t, x=x, z=z, dir_x=dir_x)


def step_targets(targets: tuple[Target, ...], dt: float) -> tuple[Target, ...]:
    return tuple(step_target(t, dt) for t in targets)


def predicted_position(t: Target, seconds: float) -> tuple[float, float]:
    """Where the target will be after `seconds`, honouring the bounce."""
    move = t.spec.move
    if move is None or move.speed <= 0:
        return t.x, t.z
    cur = t
    remaining = seconds
    slice_dt = 0.1
    while remaining > 0:
        cur = step_target(cur, min(slice_dt, remaining))
        remaining -= slice_dt
    return cur.x, cur.z


def primary_target(targets: tuple[Target, ...]) -> Target:
    for t in targets:
        if t.spec.primary:
            return t
    raise ValueError("no primary target")
