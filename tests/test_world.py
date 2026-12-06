import random

import pytest

from thunderbolt import config
from thunderbolt.config import BASE_STATS
from thunderbolt.world import hazards as hz
from thunderbolt.world.collision import apply_blast, blast_damage, in_box
from thunderbolt.world.level import level_from_dict
from thunderbolt.world.missile import MissileState, PHASE_THRUST
from thunderbolt.world.scoring import (OUTCOME_ARMOUR, OUTCOME_DIRECT, OUTCOME_MISS, OUTCOME_SHOT_DOWN,
                                       SortieFacts, compute_score)
from thunderbolt.world.targets import build_targets, predicted_position, step_targets


def make_level(targets, hazards=()):
    return level_from_dict({"id": 1, "campaign": 1, "index": 1, "length": 1200,
                            "targets": targets, "hazards": list(hazards)})


def flying(x=0.0, y=40.0, z=0.0, speed=120.0):
    return MissileState(x=x, y=y, z=z, speed=speed, fuel=10, phase=PHASE_THRUST)


# --- targets ---------------------------------------------------------------------------------
def test_moving_target_bounces_and_prediction_matches_stepping():
    lvl = make_level([{"kind": "truck", "x": 0, "z": 500, "primary": True,
                       "move": {"speed": 10, "range_x": 15}}])
    targets = build_targets(lvl)
    t = targets
    for _ in range(int(2.0 / config.FIXED_DT)):
        t = step_targets(t, config.FIXED_DT)
    assert t[0].x == pytest.approx(10.0, abs=0.2)         # bounced at +15 and came back
    px, _ = predicted_position(targets[0], 2.0)
    assert px == pytest.approx(t[0].x, abs=0.6)


# --- collision -------------------------------------------------------------------------------
def test_blast_damage_falloff_and_box():
    assert blast_damage(0, 20, 100) == 100
    assert blast_damage(20, 20, 100) == pytest.approx(50)
    assert blast_damage(21, 20, 100) == 0
    assert in_box(0, 5, 100, 0, 100, 10, 20, 6) and not in_box(6, 5, 100, 0, 100, 10, 20, 6)


def test_apply_blast_destroys_primary_and_respects_armour_and_nostrike():
    lvl = make_level([{"kind": "depot", "x": 0, "z": 1000, "primary": True},
                      {"kind": "bunker", "x": 10, "z": 1000, "armour": 1},
                      {"kind": "church", "x": -8, "z": 1000, "nostrike": True},
                      {"kind": "tent", "x": 300, "z": 1000}])
    result = apply_blast(build_targets(lvl), 0, 1000, radius=20, damage=100, warhead=1)
    kinds = [t.kind for t in result.destroyed]
    assert "depot" in kinds and "church" in kinds and "tent" not in kinds
    assert [t.kind for t in result.armour_blocked] == ["bunker"]
    assert [t.kind for t in result.nostrike_hit] == ["church"]
    assert result.primary_distance == 0.0
    with_ap = apply_blast(build_targets(lvl), 0, 1000, radius=20, damage=100, warhead=2)
    assert "bunker" in [t.kind for t in with_ap.destroyed]


# --- scoring ---------------------------------------------------------------------------------
def facts(**over):
    base = dict(primary_destroyed=True, primary_distance=0.0, blast_radius=18, secondaries_destroyed=0,
                fuel_left=5.0, close_calls=0, nostrike_hits=0, decoy_hit=False, missile_destroyed=False,
                armour_blocked=False, par=1000)
    base.update(over)
    return SortieFacts(**base)


def test_scoring_outcomes_and_stars():
    direct = compute_score(facts())
    assert direct.accuracy == 1000 and direct.fuel_bonus == 50 and direct.stars == 3
    assert direct.outcome == OUTCOME_DIRECT
    edge = compute_score(facts(primary_distance=17.9))
    assert 400 <= edge.accuracy < 450
    miss = compute_score(facts(primary_destroyed=False, primary_distance=40))
    assert miss.total == 0 and miss.stars == 0 and miss.outcome == OUTCOME_MISS
    shot = compute_score(facts(primary_destroyed=False, missile_destroyed=True))
    assert shot.outcome == OUTCOME_SHOT_DOWN
    armour = compute_score(facts(primary_destroyed=False, armour_blocked=True))
    assert armour.outcome == OUTCOME_ARMOUR
    penalised = compute_score(facts(nostrike_hits=1, par=1000))
    assert penalised.penalties == -600 and penalised.stars == 1
    chained = compute_score(facts(close_calls=5))
    assert chained.close_calls == 50 * (1 + 2 + 3 + 4 + 4)


# --- hazards ---------------------------------------------------------------------------------
def flak_level(spread=0.0):
    return make_level([{"kind": "depot", "x": 0, "z": 1200, "primary": True}],
                      [{"kind": "flak_heavy", "x": 0, "z": 600, "rate": 2.0, "spread": spread, "radius": 4}])


def test_flak_battery_holds_fire_until_the_missile_is_in_range():
    world = hz.build_world(flak_level())

    far = hz.step_world(world, flying(z=0.0), 0.1, random.Random(1))

    assert far.shells == () and far.bursts == ()


def test_flak_shell_is_aimed_ahead_and_only_bursts_after_its_flight_time():
    world = hz.build_world(flak_level())
    rng = random.Random(1)

    fired = hz.step_world(world, flying(z=300.0), 0.1, rng)
    shell = fired.shells[0]
    in_flight = hz.step_world(fired, flying(z=312.0), hz.SHELL_FLIGHT_TIME_S * 0.5, rng)
    arrived = hz.step_world(in_flight, flying(z=372.0), hz.SHELL_FLIGHT_TIME_S * 0.5, rng)

    assert fired.bursts == ()
    assert shell.z == pytest.approx(300 + 120 * hz.SHELL_FLIGHT_TIME_S, abs=0.01)   # aimed at the predicted spot
    assert in_flight.bursts == ()
    assert any(b.z == pytest.approx(shell.z) and b.lethal for b in arrived.bursts)


def test_flak_shell_climbs_from_the_gun_to_its_burst_point():
    world = hz.build_world(flak_level())
    fired = hz.step_world(world, flying(z=300.0), 0.1, random.Random(1))
    shell = fired.shells[0]

    at_gun = hz.shell_position(shell)
    halfway = hz.shell_position(hz.Shell(shell.gun_x, shell.gun_z, shell.x, shell.y, shell.z, shell.radius,
                                         age=hz.SHELL_FLIGHT_TIME_S / 2))

    assert at_gun == pytest.approx((0.0, 0.0, 600.0))
    assert halfway[1] == pytest.approx(shell.y / 2)


def test_turning_after_the_shot_makes_aimed_flak_miss():
    world = hz.build_world(flak_level())
    fired = hz.step_world(world, flying(z=300.0), 0.1, random.Random(1))
    shell = fired.shells[0]

    # the missile jinked 30 m to the side while the shell was in the air
    dodged = MissileState(x=30.0, y=40.0, z=shell.z, speed=120, fuel=10, phase=PHASE_THRUST)
    arrived = hz.step_world(fired, dodged, hz.SHELL_FLIGHT_TIME_S, random.Random(1))

    assert hz.check_collisions(arrived, dodged, dodged).hit_kind is None


def shell_error(world, missile, shots=300):
    """Mean distance between where shells are aimed and where a straight-flying missile will be."""
    rng = random.Random(7)
    total = 0.0
    for _ in range(shots):
        fired = hz.step_world(world, missile, 10.0, rng)       # long step: every call fires one shell
        shell = fired.shells[-1]
        total += abs(shell.x - missile.x)
    return total / shots


def test_flying_high_exposes_the_missile_to_more_accurate_flak():
    world = hz.build_world(flak_level(spread=12.0))

    low = shell_error(world, flying(y=60.0, z=300.0))
    high = shell_error(world, flying(y=config.EXPOSED_ALTITUDE_M + 20.0, z=300.0))

    assert high < low * 0.75


def test_flak_bursts_fade_out():
    with_burst = hz.HazardWorld(bursts=(hz.Burst(0, 40, 100, radius=5),))

    aged = with_burst
    for _ in range(int(hz.BURST_TTL_S / 0.1) + 2):
        aged = hz.step_world(aged, flying(z=0.0), 0.1, random.Random(1))

    assert aged.bursts == ()


def test_collisions_with_balloon_wall_ring_and_burst():
    lvl = make_level([{"kind": "depot", "x": 0, "z": 1200, "primary": True}],
                     [{"kind": "balloon", "x": 0, "z": 400, "height": 60},
                      {"kind": "wall", "x": 50, "z": 500, "width": 20, "height": 30},
                      {"kind": "ring", "x": 0, "y": 30, "z": 600, "radius": 10}])
    world = hz.build_world(lvl)
    assert hz.check_collisions(world, flying(z=398), flying(y=30, z=400)).hit_kind == "balloon"
    assert hz.check_collisions(world, flying(z=398), flying(x=30, y=30, z=400)).hit_kind is None
    assert hz.check_collisions(world, flying(z=498), flying(x=52, y=10, z=500)).hit_kind == "wall"
    assert hz.check_collisions(world, flying(z=599), flying(x=0, y=30, z=601)).hit_kind is None
    assert hz.check_collisions(world, flying(z=599), flying(x=9.5, y=30, z=601)).hit_kind == "ring"
    near_rim = hz.check_collisions(world, flying(z=599), flying(x=7.5, y=30, z=601))
    assert near_rim.hit_kind is None and near_rim.close_calls == 1
    with_burst = hz.HazardWorld(bursts=(hz.Burst(0, 40, 100, radius=5),))
    assert hz.check_collisions(with_burst, flying(z=99), flying(z=100)).hit_kind == "flak"
    close = hz.check_collisions(with_burst, flying(z=99), flying(z=106.5))
    assert close.hit_kind is None and close.close_calls == 1


def test_fighter_activates_closes_and_fires():
    lvl = make_level([{"kind": "depot", "x": 0, "z": 2000, "primary": True}],
                     [{"kind": "fighter", "x": 0, "z": 1200, "rate": 3.0, "speed": 70, "spread": 0}])
    world = hz.build_world(lvl)
    rng = random.Random(2)
    world = hz.step_world(world, flying(z=100), 0.1, rng)
    assert not world.fighters[0].active
    m = flying(z=600)
    world = hz.step_world(world, m, 0.1, rng)
    f = world.fighters[0]
    assert f.active and f.z == pytest.approx(600 + hz.FIGHTER_SPAWN_AHEAD_M)
    fired = False
    for _ in range(60):
        m = MissileState(x=0, y=40, z=m.z + 12, speed=120, fuel=10, phase=PHASE_THRUST)
        world = hz.step_world(world, m, 0.1, rng)
        fired = fired or bool(world.tracers)
    assert fired
    assert world.fighters[0].z < 600 + hz.FIGHTER_SPAWN_AHEAD_M


def test_too_high_risk_needs_both_altitude_and_a_battery_in_range():
    world = hz.build_world(flak_level())
    high, low = config.EXPOSED_ALTITUDE_M + 20, config.EXPOSED_ALTITUDE_M - 20

    assert hz.under_fire_risk(world, flying(y=high, z=400.0))
    assert not hz.under_fire_risk(world, flying(y=low, z=400.0))
    assert not hz.under_fire_risk(world, flying(y=high, z=0.0))
