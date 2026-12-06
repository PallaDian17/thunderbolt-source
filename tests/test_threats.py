"""Things that shoot back from level 6 on: machine-gun nests and rocket launchers."""
from __future__ import annotations

import math
from dataclasses import replace
import random

import pytest

from thunderbolt import config
from thunderbolt.config import BASE_STATS
from thunderbolt.world import gunfire as gf
from thunderbolt.world import hazards as hz
from thunderbolt.world import missile as ms
from thunderbolt.world import threats as th
from thunderbolt.world.level import HazardSpec, level_from_dict

DT = config.FIXED_DT


def flying(x=0.0, y=40.0, z=0.0, speed=120.0):
    return ms.MissileState(x=x, y=y, z=z, speed=speed, fuel=30.0, phase=ms.PHASE_THRUST)


def spec(kind: str, x: float = 0.0, z: float = 600.0, **extra) -> HazardSpec:
    return HazardSpec(kind=kind, x=x, z=z, **extra)


def _fly_straight(m: ms.MissileState, seconds: float) -> ms.MissileState:
    return ms.MissileState(x=m.x + m.vx * seconds, y=m.y + m.vy * seconds, z=m.z + m.vz * seconds,
                           speed=m.speed, fuel=m.fuel, phase=m.phase)


def _closest_pass(tracer: gf.Tracer, m: ms.MissileState, seconds: float = 2.0) -> float:
    best = math.inf
    for step in range(int(seconds / DT)):
        t = step * DT
        ahead = _fly_straight(m, t)
        best = min(best, math.dist((tracer.x + tracer.vx * t, tracer.y + tracer.vy * t, tracer.z + tracer.vz * t),
                                   (ahead.x, ahead.y, ahead.z)))
    return best


# --- gunfire -------------------------------------------------------------------------------
def test_a_round_aimed_without_scatter_meets_a_missile_that_flies_straight():
    # Arrange
    m = flying(x=12.0, y=45.0, z=100.0)

    # Act
    tracer = gf.aimed_tracer((40.0, 1.5, 420.0), m, spread=0.0, rng=random.Random(1))

    # Assert
    assert math.sqrt(tracer.vx ** 2 + tracer.vy ** 2 + tracer.vz ** 2) == pytest.approx(gf.TRACER_SPEED_M_S)
    assert _closest_pass(tracer, m) < 1.0


def test_rounds_in_the_air_fly_on_and_burn_out():
    # Arrange
    fresh = gf.Tracer(0.0, 10.0, 0.0, 0.0, 0.0, -320.0)
    old = gf.Tracer(0.0, 10.0, 0.0, 0.0, 0.0, -320.0, age=gf.TRACER_TTL_S)

    # Act
    flown = gf.fly((fresh, old), 0.5)

    # Assert
    assert len(flown) == 1 and flown[0].z == pytest.approx(-160.0) and flown[0].age == pytest.approx(0.5)


# --- machine-gun nests ---------------------------------------------------------------------
def test_a_nest_holds_its_fire_until_the_missile_is_in_range():
    # Arrange
    nest = th.GunNest(spec("gun_nest", z=2000.0, rate=8.0, spread=4.0))

    # Act
    stepped, tracer = th.step_nest(nest, flying(z=100.0), DT, random.Random(1))

    # Assert
    assert tracer is None and stepped == nest and not th.nest_in_range(nest, flying(z=100.0))


def test_a_nest_does_not_shoot_at_a_missile_that_has_gone_past():
    # Arrange
    nest = th.GunNest(spec("gun_nest", z=600.0, rate=8.0, spread=4.0))

    # Act / Assert
    assert not th.nest_in_range(nest, flying(z=700.0))


def _fire(nest: th.GunNest, m: ms.MissileState, seconds: float, seed: int = 3):
    rng, times = random.Random(seed), []
    for step in range(int(seconds / DT)):
        nest, tracer = th.step_nest(nest, m, DT, rng)
        if tracer is not None:
            times.append(step * DT)
    return nest, times


def test_a_nest_fires_in_bursts_with_a_pause_between_them():
    # Arrange
    nest = th.GunNest(spec("gun_nest", z=400.0, rate=10.0, spread=4.0))

    # Act
    _, times = _fire(nest, flying(z=100.0), seconds=th.NEST_BURST_ROUNDS / 10.0 + th.NEST_PAUSE_S + 0.2)

    # Assert: one whole burst, a silence, then the next burst begins
    first, rest = times[:th.NEST_BURST_ROUNDS], times[th.NEST_BURST_ROUNDS:]
    assert len(first) == th.NEST_BURST_ROUNDS and rest
    assert first[-1] - first[0] == pytest.approx((th.NEST_BURST_ROUNDS - 1) / 10.0, abs=0.05)
    assert rest[0] - first[-1] >= th.NEST_PAUSE_S - DT


def test_a_nest_fires_from_its_own_position_towards_the_missile():
    # Arrange
    nest = th.GunNest(spec("gun_nest", x=30.0, z=400.0, rate=10.0, spread=0.0))

    # Act
    _, tracer = th.step_nest(nest, flying(z=100.0), DT, random.Random(1))

    # Assert
    assert tracer is not None
    assert (tracer.x, tracer.z) == (30.0, 400.0) and tracer.y == pytest.approx(gf.MUZZLE_HEIGHT_M)
    assert tracer.vz < 0 and tracer.vy > 0 and tracer.vx < 0


# --- rocket launchers ----------------------------------------------------------------------
def _run_site(site: th.RocketSite, m: ms.MissileState, seconds: float):
    rockets = []
    for _ in range(int(seconds / DT)):
        site, rocket = th.step_site(site, m, DT)
        if rocket is not None:
            rockets.append(rocket)
    return site, rockets


def test_a_launcher_must_hold_its_lock_before_it_fires():
    # Arrange
    site = th.RocketSite(spec("rocket_site", z=600.0))
    m = flying(z=100.0)

    # Act
    locking, none_yet = _run_site(site, m, th.ROCKET_LOCK_S * 0.5)
    _, fired = _run_site(site, m, th.ROCKET_LOCK_S + 0.1)

    # Assert
    assert none_yet == [] and th.site_locking(locking)
    assert len(fired) == 1


def test_a_rocket_leaves_the_launcher_heading_for_the_missile():
    # Arrange
    site = th.RocketSite(spec("rocket_site", x=50.0, z=600.0))

    # Act
    _, (rocket,) = _run_site(site, flying(z=100.0), th.ROCKET_LOCK_S + 0.1)

    # Assert
    assert (rocket.x, rocket.z) == (50.0, 600.0) and rocket.y > 0.0
    assert rocket.vz < 0 and rocket.vx < 0 and rocket.vy > 0
    assert math.sqrt(rocket.vx ** 2 + rocket.vy ** 2 + rocket.vz ** 2) == pytest.approx(th.ROCKET_SPEED_M_S)


def test_a_launcher_reloads_before_it_fires_again():
    # Arrange
    site = th.RocketSite(spec("rocket_site", z=600.0))

    # Act
    _, rockets = _run_site(site, flying(z=100.0), th.ROCKET_LOCK_S + th.ROCKET_RELOAD_S * 0.9)

    # Assert
    assert len(rockets) == 1


def test_a_launcher_loses_its_lock_when_the_missile_is_out_of_reach():
    # Arrange
    site = th.RocketSite(spec("rocket_site", z=600.0))
    half_locked, _ = _run_site(site, flying(z=100.0), th.ROCKET_LOCK_S * 0.5)

    # Act
    lost, rockets = _run_site(half_locked, flying(z=590.0), 0.1)

    # Assert: too close to turn onto, so it gives up and starts again next time
    assert rockets == [] and lost.lock == 0.0 and not th.site_in_range(site, flying(z=590.0))


# --- rockets in flight ---------------------------------------------------------------------
def _launch_at(m: ms.MissileState, x: float = 30.0, z: float = 650.0) -> th.Rocket:
    _, (rocket,) = _run_site(th.RocketSite(spec("rocket_site", x=x, z=z)), m, th.ROCKET_LOCK_S + 0.1)
    return rocket


def _duel(m: ms.MissileState, rocket: th.Rocket, break_under_s: float | None, stick_x: float = 1.0):
    """Fly a missile and a rocket at each other. Returns the closest they came to one another."""
    closest = math.inf
    while rocket is not None:
        breaking = break_under_s is not None and th.time_to_reach(rocket, m) < break_under_s
        m = ms.step(m, ms.StickInput(x=stick_x if breaking else 0.0), BASE_STATS, 0.0, DT, config.LEVEL_HALF_WIDTH_M)
        rocket = th.step_rocket(rocket, m, DT)
        if rocket is not None:
            closest = min(closest, math.dist((rocket.x, rocket.y, rocket.z), (m.x, m.y, m.z)))
    return closest


def test_a_rocket_finds_a_missile_that_flies_straight_on():
    # Arrange
    m = flying(z=100.0)

    # Act
    closest = _duel(m, _launch_at(m), break_under_s=None)

    # Assert
    assert closest < th.ROCKET_FUSE_M


@pytest.mark.parametrize("stick_x", [1.0, -1.0])
def test_a_hard_break_at_the_last_moment_shakes_a_rocket_off(stick_x):
    # Arrange
    m = flying(z=100.0)

    # Act
    closest = _duel(m, _launch_at(m), break_under_s=th.BREAK_CUE_S, stick_x=stick_x)

    # Assert
    assert closest > th.ROCKET_FUSE_M + config.CLOSE_CALL_RANGE_M


def test_a_rocket_cannot_turn_faster_than_its_fins_allow():
    # Arrange: the missile is far off to one side, so the rocket wants to turn hard
    rocket = th.Rocket(0.0, 40.0, 900.0, 0.0, 0.0, -th.ROCKET_SPEED_M_S)
    m = flying(x=200.0, z=100.0)

    # Act
    for _ in range(int(1.0 / DT)):
        rocket = th.step_rocket(rocket, m, DT)

    # Assert
    turned = math.degrees(math.atan2(rocket.vx, -rocket.vz))
    assert 0.0 < turned <= th.ROCKET_TURN_DEG_S * 1.05


def test_a_rocket_close_in_has_lost_sight_and_flies_straight():
    # Arrange: inside the blind range, with the missile off to one side
    rocket = th.Rocket(0.0, 40.0, 100.0 + th.ROCKET_BLIND_M * 0.8, 0.0, 0.0, -th.ROCKET_SPEED_M_S)
    m = flying(x=30.0, z=100.0)

    # Act
    stepped = th.step_rocket(rocket, m, DT)

    # Assert
    assert stepped is not None and stepped.vx == 0.0 and stepped.vy == 0.0


def test_a_rocket_that_has_gone_past_or_burnt_out_is_gone():
    # Arrange
    behind = th.Rocket(0.0, 40.0, 100.0 - th.ROCKET_PASSED_M - 5.0, 0.0, 0.0, -th.ROCKET_SPEED_M_S)
    spent = th.Rocket(0.0, 40.0, 900.0, 0.0, 0.0, -th.ROCKET_SPEED_M_S, age=th.ROCKET_TTL_S)

    # Act / Assert
    assert th.step_rocket(behind, flying(z=100.0), DT) is None
    assert th.step_rocket(spent, flying(z=100.0), DT) is None


def test_a_rocket_never_flies_into_the_ground():
    # Arrange: chasing a missile that is skimming the ground
    m = flying(y=2.0, z=100.0)
    rocket = _launch_at(m)

    # Act
    lowest = math.inf
    while rocket is not None:
        rocket = th.step_rocket(rocket, m, DT)
        if rocket is not None:
            lowest = min(lowest, rocket.y)

    # Assert
    assert lowest >= th.ROCKET_MIN_ALT_M - 1e-6


def test_time_to_reach_shrinks_as_the_rocket_closes():
    # Arrange
    m = flying(z=100.0)
    far = th.Rocket(0.0, 40.0, 700.0, 0.0, 0.0, -th.ROCKET_SPEED_M_S)
    near = th.Rocket(0.0, 40.0, 300.0, 0.0, 0.0, -th.ROCKET_SPEED_M_S)

    # Act / Assert
    assert th.time_to_reach(near, m) < th.time_to_reach(far, m)
    assert th.time_to_reach(far, m) == pytest.approx(600.0 / (th.ROCKET_SPEED_M_S + 120.0), rel=0.05)


# --- in the hazard world -------------------------------------------------------------------
def _level(hazards):
    return level_from_dict({"id": 6, "campaign": 1, "index": 6, "length": 1400,
                            "targets": [{"kind": "depot", "x": 0, "z": 1400, "primary": True}],
                            "hazards": hazards})


def test_the_world_sorts_nests_and_launchers_out_of_the_level():
    # Arrange / Act
    world = hz.build_world(_level([{"kind": "gun_nest", "x": 10, "z": 500, "rate": 8, "spread": 4},
                                   {"kind": "rocket_site", "x": -20, "z": 700}]))

    # Assert
    assert len(world.nests) == 1 and len(world.sites) == 1 and world.rockets == ()


def test_stepping_the_world_puts_rounds_and_rockets_in_the_air():
    # Arrange
    world = hz.build_world(_level([{"kind": "gun_nest", "x": 10, "z": 400, "rate": 8, "spread": 4},
                                   {"kind": "rocket_site", "x": -20, "z": 600}]))
    m, rng = flying(z=100.0), random.Random(2)

    # Act
    for _ in range(int((th.ROCKET_LOCK_S + 0.2) / DT)):
        world = hz.step_world(world, m, DT, rng)

    # Assert
    assert world.tracers and len(world.rockets) == 1 and world.locking is False


def test_the_world_says_when_a_launcher_is_locking_on():
    # Arrange
    world = hz.build_world(_level([{"kind": "rocket_site", "x": -20, "z": 600}]))

    # Act
    world = hz.step_world(world, flying(z=100.0), DT, random.Random(2))

    # Assert
    assert world.locking is True


def test_a_round_that_hits_costs_a_little_and_is_used_up():
    # Arrange
    tracer = gf.Tracer(0.0, 40.0, 100.0, 0.0, 0.0, -320.0)
    world = hz.HazardWorld(tracers=(tracer, gf.Tracer(50.0, 40.0, 300.0, 0.0, 0.0, -320.0)))

    # Act
    report = hz.check_collisions(world, flying(z=99.0), flying(z=100.0))
    after = hz.without(world, report.spent)

    # Assert
    assert report.hit_kind == "tracer" and report.damage == hz.DAMAGE["tracer"] and report.spent is tracer
    assert len(after.tracers) == 1 and after.tracers[0].x == 50.0


def test_a_rocket_that_hits_costs_a_lot_and_goes_off():
    # Arrange
    rocket = th.Rocket(1.0, 40.0, 101.0, 0.0, 0.0, -th.ROCKET_SPEED_M_S)
    world = hz.HazardWorld(rockets=(rocket,))

    # Act
    report = hz.check_collisions(world, flying(z=99.0), flying(z=100.0))
    after = hz.without(world, report.spent)

    # Assert: the rocket is gone and leaves a burst that harms nobody
    assert report.hit_kind == "rocket" and report.damage == hz.DAMAGE["rocket"]
    assert after.rockets == () and len(after.bursts) == 1 and not after.bursts[0].lethal


def test_a_rocket_that_only_just_misses_is_a_close_call():
    # Arrange
    off = th.ROCKET_FUSE_M + config.CLOSE_CALL_RANGE_M * 0.5
    world = hz.HazardWorld(rockets=(th.Rocket(off, 40.0, 100.0, 0.0, 0.0, -th.ROCKET_SPEED_M_S),))

    # Act
    report = hz.check_collisions(world, flying(z=99.0), flying(z=100.0))

    # Assert
    assert report.hit_kind is None and report.close_calls == 1


def test_flak_hurts_more_than_a_round_and_a_rocket_more_than_flak():
    assert 0 < hz.DAMAGE["tracer"] < hz.DAMAGE["flak"] < hz.DAMAGE["rocket"] < BASE_STATS.health
    assert 2 * hz.DAMAGE["rocket"] >= BASE_STATS.health        # nobody shrugs off two rockets


def test_flying_into_something_solid_is_always_the_end():
    # Arrange
    world = hz.build_world(_level([{"kind": "balloon", "x": 0, "z": 400, "height": 50}]))

    # Act
    report = hz.check_collisions(world, flying(z=398.0), flying(y=30.0, z=400.0))

    # Assert
    assert report.hit_kind == "balloon" and report.damage == math.inf and report.spent is None


def test_taking_nothing_away_leaves_the_world_alone():
    world = hz.HazardWorld(tracers=(gf.Tracer(0.0, 40.0, 100.0, 0.0, 0.0, -320.0),))
    assert hz.without(world, None) is world


# --- planes --------------------------------------------------------------------------------
def _fighter_pass(plane_y: float, missile_y: float) -> float:
    """Fly a plane head-on past a missile that holds its height. Returns the closest they came."""
    world = hz.build_world(_level([{"kind": "fighter", "x": 0, "y": plane_y, "z": 700, "rate": 0.0, "speed": 75}]))
    m, rng, closest = flying(y=missile_y, z=100.0), random.Random(5), math.inf
    for _ in range(int(6.0 / DT)):
        m = _fly_straight(m, DT)
        world = hz.step_world(world, m, DT, rng)
        f = world.fighters[0]
        if f.active and not f.done:
            closest = min(closest, math.dist((f.x, f.y, f.z), (m.x, m.y, m.z)))
    return closest


@pytest.mark.parametrize("plane_y", [30.0, 55.0, 70.0, 82.0, 95.0])
def test_a_plane_attacks_with_its_guns_and_passes_clear_of_a_missile_that_holds_its_course(plane_y):
    # Arrange / Act
    closest = _fighter_pass(plane_y, missile_y=80.0)

    # Assert: it comes in below or above, whichever side it started on, and never through the missile
    assert closest > hz.FIGHTER_BODY_RADIUS_M + 2.0


def test_a_plane_goes_over_a_missile_that_is_too_low_to_pass_under():
    # Arrange / Act
    closest = _fighter_pass(plane_y=14.0, missile_y=16.0)

    # Assert
    assert closest > hz.FIGHTER_BODY_RADIUS_M + 2.0


def test_a_plane_slides_past_beside_a_missile_that_comes_down_too_low_to_pass_under():
    # Arrange: the plane starts below the missile, which then dives to just over the plane's lowest height
    world = hz.build_world(_level([{"kind": "fighter", "x": 0, "y": 30.0, "z": 700, "rate": 0.0, "speed": 75}]))
    m, rng, closest = flying(y=40.0, z=100.0), random.Random(5), math.inf

    # Act
    for _ in range(int(6.0 / DT)):
        m = ms.MissileState(x=m.x, y=max(14.0, m.y - 12.0 * DT), z=m.z + m.vz * DT, speed=m.speed, fuel=m.fuel,
                            phase=m.phase)
        world = hz.step_world(world, m, DT, rng)
        f = world.fighters[0]
        if f.active and not f.done:
            closest = min(closest, math.dist((f.x, f.y, f.z), (m.x, m.y, m.z)))

    # Assert
    assert closest > hz.FIGHTER_BODY_RADIUS_M + 2.0


@pytest.mark.parametrize("speed", [120.0, 160.0, 195.0])
@pytest.mark.parametrize("plane_y, nose_deg", [(62.0, -8.0), (72.0, 8.0)])
def test_a_plane_gets_out_of_the_way_of_a_missile_that_turns_across_its_path_at_the_last_moment(speed, plane_y, nose_deg):
    # Arrange: a plane coming in just under (or over) a fast missile, as on the run-in to a ring
    world = hz.build_world(_level([{"kind": "fighter", "x": 0, "y": plane_y, "z": 700, "rate": 0.0, "speed": 90}]))
    m, rng, closest = flying(y=67.0, z=100.0, speed=speed), random.Random(5), math.inf

    # Act: the missile holds level until the plane is 130 m off, then noses toward the plane's side
    for _ in range(int(6.0 / DT)):
        f = world.fighters[0]
        turning = f.active and not f.done and f.z - m.z < 130.0
        m = replace(m, pitch=nose_deg if turning else 0.0)
        m = replace(m, x=m.x + m.vx * DT, y=m.y + m.vy * DT, z=m.z + m.vz * DT)
        world = hz.step_world(world, m, DT, rng)
        f = world.fighters[0]
        if f.active and not f.done:
            closest = min(closest, math.dist((f.x, f.y, f.z), (m.x, m.y, m.z)))

    # Assert: the plane breaks away; it does not ram
    assert closest > hz.FIGHTER_BODY_RADIUS_M + 1.0


def test_a_plane_breaking_away_never_goes_below_its_lowest_height():
    # Arrange: a low missile diving at a plane that is already near the ground
    world = hz.build_world(_level([{"kind": "fighter", "x": 0, "y": 16.0, "z": 700, "rate": 0.0, "speed": 90}]))
    m, rng, lowest = flying(y=30.0, z=100.0, speed=180.0), random.Random(5), math.inf

    # Act
    for _ in range(int(5.0 / DT)):
        f = world.fighters[0]
        m = replace(m, pitch=-6.0 if f.active and f.z - m.z < 200.0 and m.y > 14.0 else 0.0)
        m = replace(m, x=m.x + m.vx * DT, y=m.y + m.vy * DT, z=m.z + m.vz * DT)
        world = hz.step_world(world, m, DT, rng)
        if world.fighters[0].active:
            lowest = min(lowest, world.fighters[0].y)

    # Assert
    assert lowest >= hz.FIGHTER_MIN_ALT_M - 1e-6


# --- hits that must not be missed -------------------------------------------------------------
def test_a_fast_round_cannot_slip_through_the_missile_between_two_steps():
    # Arrange: a missile in a fast dive, and a round that was just ahead of it a step ago and is just behind it now
    speed = 250.0
    before, now = flying(z=100.0, speed=speed), flying(z=100.0 + speed * DT, speed=speed)
    reach = hz.TRACER_RADIUS_M + hz.TRACER_HIT_SLACK_M
    tracer = gf.Tracer(0.0, 40.0, now.z - reach - 0.1, 0.0, 0.0, -gf.TRACER_SPEED_M_S)
    a_step_ago = tracer.z + gf.TRACER_SPEED_M_S * DT - before.z
    assert a_step_ago > reach                      # out of reach at both moments the old test looked at

    # Act
    report = hz.check_collisions(hz.HazardWorld(tracers=(tracer,)), before, now)

    # Assert
    assert report.hit_kind == "tracer" and report.spent is tracer


def test_a_round_that_passes_wide_is_still_a_miss():
    # Arrange: the same round, three metres off to one side
    speed = 250.0
    before, now = flying(z=100.0, speed=speed), flying(z=100.0 + speed * DT, speed=speed)
    tracer = gf.Tracer(3.0, 40.0, now.z - 1.0, 0.0, 0.0, -gf.TRACER_SPEED_M_S)

    # Act / Assert
    assert hz.check_collisions(hz.HazardWorld(tracers=(tracer,)), before, now).hit_kind is None


def test_a_flak_burst_the_missile_has_already_paid_for_does_not_hide_what_else_hits_it():
    # Arrange: inside a burst that is still lethal, and flying into a wall, with a rocket going off beside it
    burst = hz.Burst(0.0, 30.0, 400.0, 8.0)
    wall = spec("wall", x=0.0, z=400.0, width=40.0, height=60.0)
    rocket = th.Rocket(1.0, 30.0, 401.0, 0.0, 0.0, -th.ROCKET_SPEED_M_S)
    before, now = flying(y=30.0, z=399.0), flying(y=30.0, z=400.0)

    # Act
    fresh = hz.check_collisions(hz.HazardWorld(bursts=(burst,), statics=(wall,)), before, now)
    into_wall = hz.check_collisions(hz.HazardWorld(bursts=(burst,), statics=(wall,)), before, now, flak_immune=True)
    by_rocket = hz.check_collisions(hz.HazardWorld(bursts=(burst,), rockets=(rocket,)), before, now, flak_immune=True)

    # Assert
    assert fresh.hit_kind == "flak"
    assert into_wall.hit_kind == "wall" and into_wall.damage == math.inf
    assert by_rocket.hit_kind == "rocket" and by_rocket.spent is rocket


def test_a_rocket_skimming_the_ground_keeps_its_speed():
    # Arrange: at its lowest height and still pointing down, well inside the range where it no longer steers
    m = flying(y=5.0, z=0.0)
    rocket = th.Rocket(0.0, th.ROCKET_MIN_ALT_M, 100.0, 0.0, -40.0, -math.sqrt(th.ROCKET_SPEED_M_S ** 2 - 40.0 ** 2))

    # Act
    after = th.step_rocket(rocket, m, DT)

    # Assert: it levels off, it does not slow down
    assert after.y == th.ROCKET_MIN_ALT_M and after.vy == 0.0
    assert math.sqrt(after.vx ** 2 + after.vy ** 2 + after.vz ** 2) == pytest.approx(th.ROCKET_SPEED_M_S)


def test_a_nest_with_no_spread_of_its_own_scatters_its_fire_like_any_other():
    # Arrange
    m = flying(z=300.0)
    nest = th.GunNest(spec("gun_nest", z=600.0))

    # Act
    _, tracer = th.step_nest(nest, m, DT, random.Random(3))

    # Assert: the same round an explicit standard spread gives, not a perfect shot
    expected = gf.aimed_tracer((0.0, gf.MUZZLE_HEIGHT_M, 600.0), m, th.NEST_SPREAD_M, random.Random(3))
    assert tracer == expected
