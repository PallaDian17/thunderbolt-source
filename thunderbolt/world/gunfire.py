"""Rounds in the air: tracer fire from fighters and machine-gun nests. Immutable, like every other hazard."""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, replace

from thunderbolt.world.missile import MissileState

Vec3 = tuple[float, float, float]

TRACER_SPEED_M_S = 320.0
TRACER_TTL_S = 2.2
TRACER_RADIUS_M = 1.6
MUZZLE_HEIGHT_M = 1.5             # a gun on the ground fires from this high


@dataclass(frozen=True)
class Tracer:
    x: float
    y: float
    z: float
    vx: float
    vy: float
    vz: float
    age: float = 0.0


def predict(m: MissileState, t: float) -> Vec3:
    """Where the missile will be in t seconds if it holds its heading and dive angle."""
    return m.x + m.vx * t, max(1.0, m.y + m.vy * t), m.z + m.vz * t


def intercept_time(origin: Vec3, m: MissileState, speed: float) -> float:
    """Seconds until something leaving `origin` at `speed` can meet the missile if it flies straight on."""
    dx, dy, dz = m.x - origin[0], m.y - origin[1], m.z - origin[2]
    a = m.vx * m.vx + m.vy * m.vy + m.vz * m.vz - speed * speed
    b = 2.0 * (dx * m.vx + dy * m.vy + dz * m.vz)
    c = dx * dx + dy * dy + dz * dz
    root = b * b - 4.0 * a * c
    if a >= 0.0 or root < 0.0:                 # too slow ever to catch it: aim where it is now
        return math.sqrt(c) / max(1.0, speed)
    return (-b - math.sqrt(root)) / (2.0 * a)


def aimed_tracer(origin: Vec3, m: MissileState, spread: float, rng: random.Random) -> Tracer:
    """One round from `origin`, led onto where the missile is going, scattered by `spread` metres."""
    if spread < 0:
        raise ValueError(f"spread must not be negative, got {spread}")
    ox, oy, oz = origin
    px, py, pz = predict(m, intercept_time(origin, m, TRACER_SPEED_M_S))
    px += rng.gauss(0.0, spread)
    py += rng.gauss(0.0, spread)
    dx, dy, dz = px - ox, py - oy, pz - oz
    scale = TRACER_SPEED_M_S / max(1e-6, math.sqrt(dx * dx + dy * dy + dz * dz))
    return Tracer(ox, oy, oz, dx * scale, dy * scale, dz * scale)


def fly(tracers: tuple[Tracer, ...], dt: float) -> tuple[Tracer, ...]:
    """Every round moved on by dt; those that have burnt out are dropped."""
    return tuple(replace(t, x=t.x + t.vx * dt, y=t.y + t.vy * dt, z=t.z + t.vz * dt, age=t.age + dt)
                 for t in tracers if t.age < TRACER_TTL_S)
