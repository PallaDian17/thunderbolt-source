"""Things that shoot back: machine-gun nests, and launchers whose rockets chase the missile.

A rocket steers for where the missile is going, but its fins only turn it so fast and close in it
loses sight altogether and flies straight. Fly on and it finds you; break hard in the last second
and it goes by. All state is immutable: every step returns new values.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, replace

from thunderbolt.world import gunfire as gf
from thunderbolt.world.level import HazardSpec
from thunderbolt.world.missile import MissileState

NEST_NEAR_M, NEST_FAR_M = 80.0, 420.0     # a nest fires while the missile is this far short of it
NEST_BURST_ROUNDS = 6
NEST_PAUSE_S = 1.5                         # silence between bursts
NEST_RATE_PER_S = 8.0                      # rounds a second within a burst, unless the level says otherwise
NEST_SPREAD_M = 4.5

ROCKET_NEAR_M, ROCKET_FAR_M = 320.0, 760.0   # a launcher engages while the missile is this far short of it
ROCKET_LOCK_S = 1.0                        # it must hold the missile this long before it fires
ROCKET_RELOAD_S = 4.5
ROCKET_SPEED_M_S = 150.0
ROCKET_TURN_DEG_S = 16.0                   # how fast its fins can swing it round
ROCKET_BLIND_M = 140.0                     # closer than this it has lost sight and flies straight
ROCKET_FUSE_M = 5.0                        # it goes off within this distance of the missile
ROCKET_TTL_S = 7.0
ROCKET_PASSED_M = 25.0                     # this far behind the missile it is no longer a threat
ROCKET_MIN_ALT_M = 3.0
BREAK_CUE_S = 1.2                          # a break begun when the rocket is this many seconds out shakes it off
FLARE_VEER_DEG_S = 45.0                    # a rocket chasing a flare swings away this fast
FLARE_DIVE_ABOVE_M = 20.0                  # flares fall: the rocket follows them down, unless the missile is this low


@dataclass(frozen=True)
class GunNest:
    spec: HazardSpec
    cooldown: float = 0.0
    burst_left: int = 0


@dataclass(frozen=True)
class RocketSite:
    spec: HazardSpec
    lock: float = 0.0              # seconds it has held the missile in its sights
    cooldown: float = 0.0
    fired: int = 0


@dataclass(frozen=True)
class Rocket:
    x: float
    y: float
    z: float
    vx: float
    vy: float
    vz: float
    age: float = 0.0
    veer: int = 0                  # 0 while it homes; once fooled by a flare, -1 diving after it or +1 climbing


# --- machine-gun nests ---------------------------------------------------------------------
def nest_in_range(n: GunNest, m: MissileState) -> bool:
    return NEST_NEAR_M <= n.spec.z - m.z <= NEST_FAR_M


def step_nest(n: GunNest, m: MissileState, dt: float, rng: random.Random) -> tuple[GunNest, gf.Tracer | None]:
    """A nest fires a burst, falls silent, and fires again for as long as the missile is in range."""
    if not nest_in_range(n, m):
        return n, None
    cooldown = n.cooldown - dt
    if cooldown > 0:
        return replace(n, cooldown=cooldown), None
    rate = n.spec.rate if n.spec.rate > 0 else NEST_RATE_PER_S
    spread = n.spec.spread if n.spec.spread > 0 else NEST_SPREAD_M
    left = (n.burst_left if n.burst_left > 0 else NEST_BURST_ROUNDS) - 1
    tracer = gf.aimed_tracer((n.spec.x, gf.MUZZLE_HEIGHT_M, n.spec.z), m, spread, rng)
    return replace(n, cooldown=1.0 / rate if left > 0 else NEST_PAUSE_S, burst_left=left), tracer


# --- rocket launchers ----------------------------------------------------------------------
def site_in_range(s: RocketSite, m: MissileState) -> bool:
    return ROCKET_NEAR_M <= s.spec.z - m.z <= ROCKET_FAR_M


def site_locking(s: RocketSite) -> bool:
    """True while the launcher has the missile in its sights and has not fired yet."""
    return 0.0 < s.lock < ROCKET_LOCK_S


def _closing_speed(r: Rocket, m: MissileState) -> float:
    """How fast the gap between rocket and missile is shrinking, in m/s (negative when it is opening)."""
    dx, dy, dz = m.x - r.x, m.y - r.y, m.z - r.z
    gap = max(1e-6, math.sqrt(dx * dx + dy * dy + dz * dz))
    return ((r.vx - m.vx) * dx + (r.vy - m.vy) * dy + (r.vz - m.vz) * dz) / gap


def time_to_reach(r: Rocket, m: MissileState) -> float:
    """Seconds until the rocket is on the missile at the rate it is closing; infinite if it is not closing."""
    closing = _closing_speed(r, m)
    if closing <= 1.0:
        return math.inf
    return math.dist((r.x, r.y, r.z), (m.x, m.y, m.z)) / closing


def _aim(origin: gf.Vec3, m: MissileState, speed: float) -> gf.Vec3:
    """Unit vector from `origin` to where the missile will be when something flying at `speed` gets there."""
    gap = math.dist(origin, (m.x, m.y, m.z))
    px, py, pz = gf.predict(m, gap / max(1.0, speed + m.speed))
    dx, dy, dz = px - origin[0], py - origin[1], pz - origin[2]
    norm = max(1e-6, math.sqrt(dx * dx + dy * dy + dz * dz))
    return dx / norm, dy / norm, dz / norm


def _launch(s: RocketSite, m: MissileState) -> Rocket:
    speed = s.spec.speed if s.spec.speed > 0 else ROCKET_SPEED_M_S
    origin = (s.spec.x, ROCKET_MIN_ALT_M, s.spec.z)
    ax, ay, az = _aim(origin, m, speed)
    return Rocket(*origin, ax * speed, ay * speed, az * speed)


def step_site(s: RocketSite, m: MissileState, dt: float, decoy: bool = False) -> tuple[RocketSite, Rocket | None]:
    """A launcher locks on, fires one rocket, and reloads. Out of reach, or dazzled by flares, it loses its lock."""
    if decoy or not site_in_range(s, m):
        return (replace(s, lock=0.0) if s.lock else s), None
    if s.cooldown > 0:
        return replace(s, cooldown=max(0.0, s.cooldown - dt)), None
    lock = s.lock + dt
    if lock < ROCKET_LOCK_S:
        return replace(s, lock=lock), None
    reload = 1.0 / s.spec.rate if s.spec.rate > 0 else ROCKET_RELOAD_S
    return replace(s, lock=0.0, cooldown=reload, fired=s.fired + 1), _launch(s, m)


# --- rockets in flight ---------------------------------------------------------------------
def _turned(heading: gf.Vec3, wanted: gf.Vec3, max_angle: float) -> gf.Vec3:
    """`heading` swung towards `wanted` by at most `max_angle` radians. Both are unit vectors."""
    cos_angle = max(-1.0, min(1.0, sum(h * w for h, w in zip(heading, wanted))))
    angle = math.acos(cos_angle)
    if angle <= max_angle:
        return wanted
    side = tuple(w - h * cos_angle for h, w in zip(heading, wanted))
    norm = math.sqrt(sum(c * c for c in side))
    if norm < 1e-9:
        return heading
    cos_t, sin_t = math.cos(max_angle), math.sin(max_angle)
    return tuple(h * cos_t + c / norm * sin_t for h, c in zip(heading, side))


def _levelled(vx: float, vz: float, speed: float) -> tuple[float, float, float]:
    """A velocity turned level along the ground at the same speed (straight on down the run-in if it was vertical)."""
    across = math.hypot(vx, vz)
    if across < 1e-9:
        return 0.0, 0.0, -speed
    return vx * speed / across, 0.0, vz * speed / across


def decoyed(r: Rocket, m: MissileState) -> Rocket:
    """The rocket once it has gone for a flare: it swings away from the missile and does not come back.

    Flares fall, so it dives after them; when the missile is too low for that to take it clear, it
    goes for one thrown upwards instead.
    """
    if r.veer != 0:
        return r
    return replace(r, veer=-1 if m.y >= FLARE_DIVE_ABOVE_M else 1)


def _steered(r: Rocket, m: MissileState, speed: float, dt: float) -> gf.Vec3:
    """The rocket's velocity after a step of steering: for the missile, for a flare, or straight on when blind."""
    heading = (r.vx / speed, r.vy / speed, r.vz / speed)
    if r.veer != 0:
        wanted, rate = (0.0, float(r.veer), 0.0), FLARE_VEER_DEG_S
    elif math.dist((r.x, r.y, r.z), (m.x, m.y, m.z)) > ROCKET_BLIND_M:
        wanted, rate = _aim((r.x, r.y, r.z), m, speed), ROCKET_TURN_DEG_S
    else:
        return r.vx, r.vy, r.vz
    hx, hy, hz = _turned(heading, wanted, math.radians(rate) * dt)
    return hx * speed, hy * speed, hz * speed


def step_rocket(r: Rocket, m: MissileState, dt: float) -> Rocket | None:
    """The rocket a moment later, or None once it has burnt out or gone past the missile."""
    if r.age >= ROCKET_TTL_S or r.z < m.z - ROCKET_PASSED_M:
        return None
    speed = math.sqrt(r.vx * r.vx + r.vy * r.vy + r.vz * r.vz)
    vx, vy, vz = _steered(r, m, speed, dt)
    y = r.y + vy * dt
    if y < ROCKET_MIN_ALT_M and vy < 0.0:
        vx, vy, vz = _levelled(vx, vz, speed)
    return replace(r, x=r.x + vx * dt, y=max(ROCKET_MIN_ALT_M, y), z=r.z + vz * dt, vx=vx, vy=vy, vz=vz, age=r.age + dt)
