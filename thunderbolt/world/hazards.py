"""Hazards: flak batteries, barrage balloons, walls, tunnel rings, fighters, searchlights, and (in
`threats`) machine-gun nests and rocket launchers.
All state is immutable; step functions return new HazardWorld values. The RNG is the only
stateful input and is passed in by the caller."""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, replace
from typing import Mapping

from thunderbolt import config
from thunderbolt.world import gunfire as gf
from thunderbolt.world import threats as th
from thunderbolt.world.gunfire import TRACER_RADIUS_M, TRACER_SPEED_M_S, TRACER_TTL_S, Tracer  # noqa: F401
from thunderbolt.world.level import HazardSpec, Level
from thunderbolt.world.missile import MissileState

SHELL_FLIGHT_TIME_S = 1.0
BURST_TTL_S = 1.6
BURST_LETHAL_S = 0.12             # only the flash of the burst kills; the smoke that lingers is harmless
FLAK_ENGAGE_AHEAD_M = 520.0
FLAK_ENGAGE_BEHIND_M = 80.0
LIGHT_FLAK_SPREAD_MULT = 1.0
LIT_SPREAD_MULT = 0.5             # a searchlight lock makes flak far more accurate
EXPOSED_SPREAD_MULT = 0.6         # so does flying high, silhouetted against the sky
FIGHTER_TRIGGER_AHEAD_M = 650.0
FIGHTER_SPAWN_AHEAD_M = 520.0
FIGHTER_SPAWN_ALT_M = 40.0
FIGHTER_BODY_RADIUS_M = 4.0
FIGHTER_FIRE_MIN_M = 60.0
FIGHTER_FIRE_MAX_M = 360.0
FIGHTER_STEER_M_S = 9.0
FIGHTER_STEER_GAIN = 1.5          # per second: how eagerly it closes on the line it wants
FIGHTER_LINE_UP_GAIN = 0.5        # ... and how gently it lines its guns up on the missile
FIGHTER_PASS_CLEAR_M = 10.0       # it attacks with its guns and passes this far over or under: it does not ram
FIGHTER_MIN_ALT_M = 12.0
FIGHTER_BREAK_GAP_M = 220.0       # this close it stops lining up and gets out of the missile's way ...
FIGHTER_BREAK_M_S = 36.0          # ... pulling away far faster than it lines up
FIGHTER_SIDE_MARGIN_M = 3.0       # the missile's line must cross it by this much before it changes over/under
BALLOON_CABLE_HALF_WIDTH_M = 1.2
BALLOON_CABLE_HALF_DEPTH_M = 1.6
BALLOON_BAG_RADIUS_M = 7.0
RING_RIM_M = 1.5
SEARCHLIGHT_BEAM_HALF_WIDTH_M = 10.0
SEARCHLIGHT_HALF_DEPTH_M = 120.0
TRACER_HIT_SLACK_M = 0.6          # a round counts this far outside its own radius: the missile has a body too
ROCKET_BURST_RADIUS_M = 4.0       # the puff a rocket leaves when it goes off
# What a hit costs the missile's health. Anything not listed here is flown into, and that is always the end.
DAMAGE: Mapping[str, float] = {"tracer": 14.0, "flak": 60.0, "rocket": 70.0}


@dataclass(frozen=True)
class Burst:
    x: float
    y: float
    z: float
    radius: float
    age: float = 0.0

    @property
    def lethal(self) -> bool:
        return self.age <= BURST_LETHAL_S

    @property
    def expired(self) -> bool:
        return self.age >= BURST_TTL_S


@dataclass(frozen=True)
class Shell:
    """A flak shell on its way up. It bursts at (x, y, z) once its age reaches the flight time."""
    gun_x: float
    gun_z: float
    x: float
    y: float
    z: float
    radius: float
    age: float = 0.0

    @property
    def arrived(self) -> bool:
        return self.age >= SHELL_FLIGHT_TIME_S


@dataclass(frozen=True)
class Battery:
    spec: HazardSpec
    cooldown: float = 0.0
    shots: int = 0


@dataclass(frozen=True)
class Fighter:
    spec: HazardSpec
    x: float = 0.0
    y: float = FIGHTER_SPAWN_ALT_M
    z: float = 0.0
    active: bool = False
    done: bool = False
    cooldown: float = 0.0
    above: bool = True            # which side of the missile it passes on


@dataclass(frozen=True)
class Searchlight:
    spec: HazardSpec
    angle: float = 0.0

    def beam_x(self) -> float:
        return self.spec.x + math.sin(self.angle) * self.spec.range_x


@dataclass(frozen=True)
class HazardWorld:
    batteries: tuple[Battery, ...] = ()
    fighters: tuple[Fighter, ...] = ()
    searchlights: tuple[Searchlight, ...] = ()
    statics: tuple[HazardSpec, ...] = ()       # balloon, wall, ring
    shells: tuple[Shell, ...] = ()
    bursts: tuple[Burst, ...] = ()
    tracers: tuple[Tracer, ...] = ()
    lit: bool = False
    nests: tuple[th.GunNest, ...] = ()
    sites: tuple[th.RocketSite, ...] = ()
    rockets: tuple[th.Rocket, ...] = ()
    locking: bool = False                      # a launcher has the missile in its sights


@dataclass(frozen=True)
class CollisionReport:
    hit_kind: str | None            # None, or 'flak', 'tracer', 'rocket', 'fighter', 'balloon', 'wall', 'ring'
    close_calls: int
    damage: float = 0.0             # health the hit costs; infinite for anything flown into
    spent: Tracer | th.Rocket | None = None    # the round or rocket that hit, which is now used up


def build_world(level: Level) -> HazardWorld:
    return HazardWorld(
        batteries=tuple(Battery(h) for h in level.hazards if h.kind in ("flak_light", "flak_heavy")),
        fighters=tuple(Fighter(h, x=h.x) for h in level.hazards if h.kind == "fighter"),
        searchlights=tuple(Searchlight(h) for h in level.hazards if h.kind == "searchlight"),
        statics=tuple(h for h in level.hazards if h.kind in ("balloon", "wall", "ring")),
        nests=tuple(th.GunNest(h) for h in level.hazards if h.kind == "gun_nest"),
        sites=tuple(th.RocketSite(h) for h in level.hazards if h.kind == "rocket_site"),
    )


# --- stepping ------------------------------------------------------------------------------
def is_exposed(m: MissileState) -> bool:
    """High enough to stand out against the sky, which lets the gunners aim tighter."""
    return m.y > config.EXPOSED_ALTITUDE_M


def shell_position(s: Shell) -> tuple[float, float, float]:
    """Point along the straight climb from the gun to the burst point."""
    t = min(1.0, s.age / SHELL_FLIGHT_TIME_S)
    return s.gun_x + (s.x - s.gun_x) * t, s.y * t, s.gun_z + (s.z - s.gun_z) * t


def in_flak_range(b: Battery, m: MissileState) -> bool:
    """True while the missile is inside the stretch of corridor this battery can shoot at."""
    return -FLAK_ENGAGE_BEHIND_M <= b.spec.z - m.z <= FLAK_ENGAGE_AHEAD_M


def under_fire_risk(w: HazardWorld, m: MissileState) -> bool:
    """True when the missile is silhouetted against the sky in range of at least one battery."""
    return is_exposed(m) and any(in_flak_range(b, m) for b in w.batteries)


def _step_battery(b: Battery, m: MissileState, lit: bool, dt: float,
                  rng: random.Random) -> tuple[Battery, Shell | None]:
    if not in_flak_range(b, m) or b.spec.rate <= 0:
        return b, None
    cooldown = b.cooldown - dt
    if cooldown > 0:
        return replace(b, cooldown=cooldown), None
    px, py, pz = gf.predict(m, SHELL_FLIGHT_TIME_S)
    spread = b.spec.spread * (LIT_SPREAD_MULT if lit else 1.0) * (EXPOSED_SPREAD_MULT if is_exposed(m) else 1.0)
    if b.spec.kind == "flak_light":
        # Light flak is not aimed: it fills the sky around where the missile is heading.
        spread *= LIGHT_FLAK_SPREAD_MULT
    shell = Shell(gun_x=b.spec.x, gun_z=b.spec.z, x=px + rng.gauss(0, spread),
                  y=max(1.0, py + rng.gauss(0, spread * 0.6)), z=pz + rng.gauss(0, spread),
                  radius=max(2.0, b.spec.radius))
    jitter = rng.uniform(0.8, 1.2)
    return replace(b, cooldown=jitter / b.spec.rate, shots=b.shots + 1), shell


def _pass_line(f: Fighter, m: MissileState) -> tuple[float, float, float]:
    """Where the plane wants to be as it goes by (x, y), and how eagerly it steers sideways for it.

    Lined up to shoot and a clear height over or under the missile. With the missile too low to pass
    under, it slides past beside it instead.
    """
    if f.above:
        return m.x, m.y + FIGHTER_PASS_CLEAR_M, FIGHTER_LINE_UP_GAIN
    if m.y - FIGHTER_PASS_CLEAR_M >= FIGHTER_MIN_ALT_M:
        return m.x, m.y - FIGHTER_PASS_CLEAR_M, FIGHTER_LINE_UP_GAIN
    side = 1.0 if f.x >= m.x else -1.0
    return m.x + side * FIGHTER_PASS_CLEAR_M, FIGHTER_MIN_ALT_M, FIGHTER_STEER_GAIN


def break_side(was_over: bool, plane_y: float, missile_y: float) -> bool:
    """Whether a plane breaking clear goes over the missile's line (True) or under it.

    It keeps to the side it was on until the line has clearly crossed it, so a line that hovers at
    the plane's own height does not have it going up one moment and down the next.
    """
    if was_over:
        return plane_y >= missile_y - FIGHTER_SIDE_MARGIN_M
    return plane_y > missile_y + FIGHTER_SIDE_MARGIN_M


def _break_line(f: Fighter, m: MissileState, seconds_to_pass: float) -> tuple[float, float, bool]:
    """Where the plane goes to be clear of the missile as they pass (x, y), and whether that is over it.

    It goes by where the missile will be, not where it is: a missile nosing down to a ring would otherwise
    dive into a plane that meant to pass under it. Over or under, whichever side of that point the plane
    is on; beside it when there is no room underneath. Never below its own lowest height.
    """
    ahead_x, ahead_y = m.x + m.vx * seconds_to_pass, m.y + m.vy * seconds_to_pass
    if break_side(f.above, f.y, ahead_y):
        return f.x, max(FIGHTER_MIN_ALT_M, ahead_y + FIGHTER_PASS_CLEAR_M), True
    if ahead_y - FIGHTER_PASS_CLEAR_M >= FIGHTER_MIN_ALT_M:
        return f.x, ahead_y - FIGHTER_PASS_CLEAR_M, False
    side = 1.0 if f.x >= ahead_x else -1.0
    return ahead_x + side * FIGHTER_PASS_CLEAR_M, FIGHTER_MIN_ALT_M, False


def _toward(now: float, wanted: float, rate: float, dt: float) -> float:
    return now + max(-rate * dt, min(rate * dt, wanted - now))


def _fighter_xy(f: Fighter, m: MissileState, gap: float, speed: float, dt: float) -> tuple[float, float, bool]:
    """The plane's next x and y, and whether it is going over the missile.

    It lines its guns up while it is far off and breaks clear once it is close.
    """
    if 0.0 < gap < FIGHTER_BREAK_GAP_M:
        want_x, want_y, over = _break_line(f, m, gap / max(1.0, speed + m.vz))
        return _toward(f.x, want_x, FIGHTER_BREAK_M_S, dt), _toward(f.y, want_y, FIGHTER_BREAK_M_S, dt), over
    pass_x, pass_y, x_gain = _pass_line(f, m)
    return _steered(f.x, pass_x, x_gain, dt), _steered(f.y, pass_y, FIGHTER_STEER_GAIN, dt), f.above


def _steered(now: float, wanted: float, gain: float, dt: float) -> float:
    return now + max(-FIGHTER_STEER_M_S, min(FIGHTER_STEER_M_S, (wanted - now) * gain)) * dt


def _step_fighter(f: Fighter, m: MissileState, dt: float,
                  rng: random.Random) -> tuple[Fighter, Tracer | None]:
    if f.done:
        return f, None
    if not f.active:
        if m.z >= f.spec.z - FIGHTER_TRIGGER_AHEAD_M:
            alt = f.spec.y if f.spec.y > 0 else FIGHTER_SPAWN_ALT_M
            above = alt >= m.y or m.y < FIGHTER_MIN_ALT_M + FIGHTER_PASS_CLEAR_M
            return replace(f, active=True, z=m.z + FIGHTER_SPAWN_AHEAD_M, y=alt, x=f.spec.x, above=above), None
        return f, None
    speed = f.spec.speed if f.spec.speed > 0 else 70.0
    z = f.z - speed * dt
    gap = z - m.z
    x, y, above = _fighter_xy(f, m, gap, speed, dt)
    if z < m.z - 30:
        return replace(f, x=x, y=y, z=z, above=above, done=True), None
    cooldown = f.cooldown - dt
    tracer = None
    if cooldown <= 0 and FIGHTER_FIRE_MIN_M <= gap <= FIGHTER_FIRE_MAX_M and f.spec.rate > 0:
        tracer = gf.aimed_tracer((x, y, z), m, f.spec.spread if f.spec.spread > 0 else 3.0, rng)
        cooldown = 1.0 / f.spec.rate
    return replace(f, x=x, y=y, z=z, above=above, cooldown=cooldown), tracer


def _step_searchlight(s: Searchlight, dt: float) -> Searchlight:
    rate = s.spec.rate if s.spec.rate > 0 else 0.6
    return replace(s, angle=s.angle + rate * dt)


def _is_lit(lights: tuple[Searchlight, ...], m: MissileState) -> bool:
    return any(abs(s.beam_x() - m.x) <= SEARCHLIGHT_BEAM_HALF_WIDTH_M
               and abs(s.spec.z - m.z) <= SEARCHLIGHT_HALF_DEPTH_M for s in lights)


def _step_flak(w: HazardWorld, m: MissileState, lit: bool, dt: float,
               rng: random.Random) -> tuple[tuple[Battery, ...], tuple[Shell, ...], tuple[Burst, ...]]:
    """Guns fire shells; shells in the air climb; shells that arrive become bursts; old bursts fade."""
    bursts: list[Burst] = [replace(b, age=b.age + dt) for b in w.bursts if not b.expired]
    shells: list[Shell] = []
    for s in w.shells:
        flown = replace(s, age=s.age + dt)
        if flown.arrived:
            bursts.append(Burst(flown.x, flown.y, flown.z, flown.radius))
        else:
            shells.append(flown)
    batteries: list[Battery] = []
    for b in w.batteries:
        nb, shell = _step_battery(b, m, lit, dt, rng)
        batteries.append(nb)
        if shell is not None:
            shells.append(shell)
    return tuple(batteries), tuple(shells), tuple(bursts)


def _step_nests(nests: tuple[th.GunNest, ...], m: MissileState, dt: float,
                rng: random.Random) -> tuple[tuple[th.GunNest, ...], tuple[Tracer, ...]]:
    stepped = tuple(th.step_nest(n, m, dt, rng) for n in nests)
    return tuple(n for n, _ in stepped), tuple(t for _, t in stepped if t is not None)


def _step_rockets(w: HazardWorld, m: MissileState, dt: float,
                  decoy: bool) -> tuple[tuple[th.RocketSite, ...], tuple[th.Rocket, ...]]:
    """Rockets in the air fly on; launchers lock, fire and reload. Flares draw the rockets off and break the locks."""
    in_air = tuple(th.decoyed(r, m) for r in w.rockets) if decoy else w.rockets
    flown = tuple(r for r in (th.step_rocket(r, m, dt) for r in in_air) if r is not None)
    stepped = tuple(th.step_site(s, m, dt, decoy) for s in w.sites)
    return tuple(s for s, _ in stepped), flown + tuple(r for _, r in stepped if r is not None)


def step_world(w: HazardWorld, m: MissileState, dt: float, rng: random.Random, decoy: bool = False) -> HazardWorld:
    """The defences a moment later. `decoy` is true while the missile's flares are burning."""
    lights = tuple(_step_searchlight(s, dt) for s in w.searchlights)
    lit = _is_lit(lights, m)
    batteries, shells, bursts = _step_flak(w, m, lit, dt, rng)
    fighters: list[Fighter] = []
    tracers: list[Tracer] = list(gf.fly(w.tracers, dt))
    for f in w.fighters:
        nf, tracer = _step_fighter(f, m, dt, rng)
        fighters.append(nf)
        if tracer is not None:
            tracers.append(tracer)
    nests, bursts_of_fire = _step_nests(w.nests, m, dt, rng)
    sites, rockets = _step_rockets(w, m, dt, decoy)
    return HazardWorld(batteries=batteries, fighters=tuple(fighters), searchlights=lights,
                       statics=w.statics, shells=shells, bursts=bursts, tracers=tuple(tracers) + bursts_of_fire,
                       lit=lit, nests=nests, sites=sites, rockets=rockets,
                       locking=any(th.site_locking(s) for s in sites))


# --- collisions ----------------------------------------------------------------------------
def _dist(ax, ay, az, bx, by, bz) -> float:
    return math.sqrt((ax - bx) ** 2 + (ay - by) ** 2 + (az - bz) ** 2)


def _hit(kind: str, close: int, spent: Tracer | th.Rocket | None = None) -> CollisionReport:
    return CollisionReport(kind, close, DAMAGE.get(kind, math.inf), spent)


def without(w: HazardWorld, spent: Tracer | th.Rocket | None) -> HazardWorld:
    """The world once a round or rocket has hit: the round is gone, the rocket has gone off in a harmless puff."""
    if spent is None:
        return w
    if isinstance(spent, th.Rocket):
        puff = Burst(spent.x, spent.y, spent.z, ROCKET_BURST_RADIUS_M, age=BURST_LETHAL_S + 1e-3)
        return replace(w, rockets=tuple(r for r in w.rockets if r is not spent), bursts=w.bursts + (puff,))
    return replace(w, tracers=tuple(t for t in w.tracers if t is not spent))


def _swept_miss(shot: Tracer | th.Rocket, prev: MissileState, m: MissileState, dt: float) -> float:
    """The nearest a round or rocket came to the missile during the last step.

    Head-on they close by several metres a step, more than a round is wide: looking only at where the
    two are now would let a round pass through the missile between one step and the next.
    """
    ax, ay, az = shot.x - shot.vx * dt - prev.x, shot.y - shot.vy * dt - prev.y, shot.z - shot.vz * dt - prev.z
    dx, dy, dz = shot.x - m.x - ax, shot.y - m.y - ay, shot.z - m.z - az
    span = dx * dx + dy * dy + dz * dz
    t = 0.0 if span < 1e-12 else max(0.0, min(1.0, -(ax * dx + ay * dy + az * dz) / span))
    return math.sqrt((ax + dx * t) ** 2 + (ay + dy * t) ** 2 + (az + dz * t) ** 2)


def _flak_hits(w: HazardWorld, m: MissileState) -> tuple[bool, int]:
    """Whether the missile is inside a burst that is still lethal, and how many it is only just outside."""
    close = 0
    for b in w.bursts:
        if not b.lethal:
            continue
        d = _dist(m.x, m.y, m.z, b.x, b.y, b.z)
        if d <= b.radius:
            return True, close
        if d <= b.radius + config.CLOSE_CALL_RANGE_M:
            close += 1
    return False, close


def _fire_hits(w: HazardWorld, prev: MissileState, m: MissileState, dt: float, flak_immune: bool) -> CollisionReport:
    """Flak, rounds, rockets and fighters: everything that comes at the missile rather than standing in its way."""
    cc = config.CLOSE_CALL_RANGE_M
    in_flak, close = _flak_hits(w, m)
    if in_flak and not flak_immune:
        return _hit("flak", close)
    for t in w.tracers:
        if _swept_miss(t, prev, m, dt) <= TRACER_RADIUS_M + TRACER_HIT_SLACK_M:
            return _hit("tracer", close, t)
    for r in w.rockets:
        d = _swept_miss(r, prev, m, dt)
        if d <= th.ROCKET_FUSE_M:
            return _hit("rocket", close, r)
        if d <= th.ROCKET_FUSE_M + cc:
            close += 1
    for f in w.fighters:
        if f.active and not f.done and _dist(m.x, m.y, m.z, f.x, f.y, f.z) <= FIGHTER_BODY_RADIUS_M:
            return _hit("fighter", close)
    return CollisionReport(None, close)


def check_collisions(w: HazardWorld, prev: MissileState, m: MissileState, dt: float = config.FIXED_DT,
                     flak_immune: bool = False) -> CollisionReport:
    """Test the missile against every hazard. Returns the first hit, what it costs, and the close-call count.

    `prev` is the missile one step of `dt` seconds ago. `flak_immune` is set while it is still inside a
    burst it has already been hurt by: that burst must not hide a wall, a rocket or a plane.
    """
    if dt <= 0:
        raise ValueError(f"step must be positive, got {dt}")
    fire = _fire_hits(w, prev, m, dt, flak_immune)
    if fire.hit_kind is not None:
        return fire
    close = fire.close_calls
    cc = config.CLOSE_CALL_RANGE_M
    for s in w.statics:
        if s.kind == "balloon":
            cable = (abs(m.x - s.x) <= BALLOON_CABLE_HALF_WIDTH_M and abs(m.z - s.z) <= BALLOON_CABLE_HALF_DEPTH_M
                     and m.y <= s.height)
            bag = _dist(m.x, m.y, m.z, s.x, s.height + BALLOON_BAG_RADIUS_M * 0.6, s.z) <= BALLOON_BAG_RADIUS_M
            if cable or bag:
                return _hit("balloon", close)
            if abs(m.z - s.z) <= BALLOON_CABLE_HALF_DEPTH_M and abs(m.x - s.x) <= BALLOON_CABLE_HALF_WIDTH_M + cc:
                close += 1
        elif s.kind == "wall":
            depth = max(4.0, s.radius * 2) if s.radius else 6.0
            if abs(m.x - s.x) <= s.width / 2 and m.y <= s.height and abs(m.z - s.z) <= depth / 2:
                return _hit("wall", close)
            if abs(m.z - s.z) <= depth / 2 and abs(m.x - s.x) <= s.width / 2 + cc and m.y <= s.height + cc:
                close += 1
        elif s.kind == "ring":
            if prev.z < s.z <= m.z:
                off = math.hypot(m.x - s.x, m.y - s.y)
                if off >= s.radius - RING_RIM_M:
                    return _hit("ring", close)
                if off >= s.radius - RING_RIM_M - cc:
                    close += 1
    return CollisionReport(None, close)
