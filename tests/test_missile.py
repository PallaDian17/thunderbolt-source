import math

import pytest

from thunderbolt import config
from thunderbolt.config import BASE_STATS
from thunderbolt.data.upgrades import compute_stats
from thunderbolt.world import missile as m

DT = config.FIXED_DT
HANDS_OFF = m.StickInput()


def fly(state, stick, stats, wind=0.0, seconds=1.0):
    for _ in range(int(round(seconds / DT))):
        state = m.step(state, stick, stats, wind, DT)
    return state


def cruising(stats=BASE_STATS):
    """A missile whose motor has lit and that has settled into level flight."""
    return fly(m.release(0, 0, stats), HANDS_OFF, stats, seconds=config.RELEASE_FALL_TIME_S + 2.5)


# --- release and ignition --------------------------------------------------------------------
def test_release_falls_then_lights_motor():
    # Arrange
    s = m.release(0, 0, BASE_STATS)
    assert s.phase == m.PHASE_FALLING and s.fuel == BASE_STATS.fuel

    # Act
    s = fly(s, HANDS_OFF, BASE_STATS, seconds=config.RELEASE_FALL_TIME_S + 0.1)

    # Assert
    assert s.phase == m.PHASE_THRUST
    assert s.y < config.RELEASE_ALTITUDE_M
    assert s.z > 0


def test_missile_levels_itself_after_ignition_when_the_stick_is_untouched():
    s = cruising()

    later = fly(s, HANDS_OFF, BASE_STATS, seconds=2.0)

    assert abs(s.pitch) < 0.5
    assert abs(later.y - s.y) < 1.0
    assert later.y > config.RELEASE_ALTITUDE_M - 25


def test_motor_accelerates_to_cruise_speed():
    s = cruising()

    assert s.speed == pytest.approx(BASE_STATS.speed, rel=0.03)


# --- steering --------------------------------------------------------------------------------
def test_heading_stays_where_the_pilot_leaves_it():
    s = cruising()

    turned = fly(fly(s, m.StickInput(x=1.0), BASE_STATS, seconds=0.5), HANDS_OFF, BASE_STATS, seconds=1.0)
    later = fly(turned, HANDS_OFF, BASE_STATS, seconds=1.0)

    assert turned.yaw > 5.0
    assert later.yaw == pytest.approx(turned.yaw, abs=0.05)
    assert later.x > turned.x + 5.0


def test_held_stick_turns_at_the_rated_turn_rate():
    s = cruising()

    turned = fly(s, m.StickInput(x=-1.0), BASE_STATS, seconds=1.0)

    assert -BASE_STATS.turn_rate <= turned.yaw <= -BASE_STATS.turn_rate * 0.8
    assert turned.yaw_rate == pytest.approx(-BASE_STATS.turn_rate, rel=0.02)


def test_heading_is_limited_so_the_missile_cannot_turn_back():
    s = cruising()

    spun = fly(s, m.StickInput(x=1.0), BASE_STATS, seconds=6.0)

    assert spun.yaw <= config.MAX_YAW_DEG + 1e-6
    assert spun.vz > 0


def test_turning_rolls_the_missile_into_the_turn():
    s = cruising()

    right = fly(s, m.StickInput(x=1.0), BASE_STATS, seconds=0.6)

    assert right.roll < -10.0


def test_pitch_is_limited_in_both_directions():
    stats = compute_stats({"tank": 5})
    s = cruising(stats)

    dive = s
    for _ in range(1200):
        if dive.pitch <= -config.MAX_DIVE_DEG + 0.01 or dive.phase == m.PHASE_GROUND:
            break
        dive = m.step(dive, m.StickInput(y=-1.0), stats, 0.0, DT)
    climb = fly(s, m.StickInput(y=1.0), stats, seconds=1.2)

    assert dive.pitch >= -config.MAX_DIVE_DEG - 1e-6
    assert climb.pitch <= config.MAX_CLIMB_DEG + 1e-6


def test_small_pitch_error_returns_to_level_but_a_real_dive_persists():
    s = cruising()

    nudged = fly(m.with_attitude(s, pitch=-1.5), HANDS_OFF, BASE_STATS, seconds=1.5)
    diving = fly(m.with_attitude(s, pitch=-8.0), HANDS_OFF, BASE_STATS, seconds=1.0)

    assert abs(nudged.pitch) < 0.2
    assert diving.pitch == pytest.approx(-8.0, abs=0.05)


def test_velocity_components_follow_the_nose():
    s = fly(cruising(), m.StickInput(x=1.0, y=-1.0), BASE_STATS, seconds=0.7)

    assert math.sqrt(s.vx ** 2 + s.vy ** 2 + s.vz ** 2) == pytest.approx(s.speed)
    assert s.vx > 0 and s.vy < 0 and s.vz > 0


# --- energy ----------------------------------------------------------------------------------
def test_diving_gains_speed_and_climbing_loses_it():
    s = cruising()

    dive = fly(m.with_attitude(s, pitch=-30.0), HANDS_OFF, BASE_STATS, seconds=1.5)
    climb = fly(m.with_attitude(s, pitch=20.0), HANDS_OFF, BASE_STATS, seconds=1.5)

    assert dive.speed > BASE_STATS.speed * 1.08
    assert climb.speed < BASE_STATS.speed * 0.95


def test_steering_burns_fuel_faster():
    s = cruising()

    straight = fly(s, HANDS_OFF, BASE_STATS, seconds=1.0)
    turning = fly(s, m.StickInput(x=1.0), BASE_STATS, seconds=1.0)

    assert turning.fuel < straight.fuel
    assert turning.x > straight.x + 10


def test_afterburner_needs_upgrade_and_runs_out():
    s = cruising()
    ab_stats = compute_stats({"afterburner": 1})

    plain = fly(s, m.StickInput(afterburner=True), BASE_STATS, seconds=2.0)
    boosted = fly(s, m.StickInput(afterburner=True), ab_stats, seconds=2.0)
    spent = fly(boosted, m.StickInput(afterburner=True), ab_stats, seconds=2.0)

    assert plain.afterburner_on is False
    assert boosted.afterburner_on and boosted.speed > plain.speed * 1.3
    assert spent.afterburner_left == 0 and spent.afterburner_on is False


# --- burnout and glide -----------------------------------------------------------------------
def test_burnout_happens_after_fuel_seconds_and_then_the_nose_drops():
    s = fly(m.release(0, 0, BASE_STATS), HANDS_OFF, BASE_STATS,
            seconds=config.RELEASE_FALL_TIME_S + BASE_STATS.fuel - 0.5)
    assert s.phase == m.PHASE_THRUST and s.fuel > 0

    s = fly(s, HANDS_OFF, BASE_STATS, seconds=1.0)
    gliding = fly(s, HANDS_OFF, BASE_STATS, seconds=2.0)

    assert s.phase == m.PHASE_GLIDE and s.fuel == 0
    assert gliding.pitch < -5.0
    assert gliding.y < s.y
    assert gliding.speed < BASE_STATS.speed


def glide_ratio_flown(stats) -> float:
    s = fly(m.release(0, 0, stats), HANDS_OFF, stats, seconds=config.RELEASE_FALL_TIME_S + stats.fuel + 0.05)
    assert s.phase == m.PHASE_GLIDE
    start_z, start_y = s.z, s.y
    while s.phase != m.PHASE_GROUND:
        s = m.step(s, m.StickInput(y=1.0), stats, 0.0, DT)
    return (s.z - start_z) / start_y


def test_glide_covers_roughly_the_rated_glide_ratio():
    ratio = glide_ratio_flown(BASE_STATS)

    assert BASE_STATS.glide_ratio * 0.8 <= ratio <= BASE_STATS.glide_ratio * 1.25


def test_better_fins_glide_further():
    assert glide_ratio_flown(compute_stats({"fins": 3})) > glide_ratio_flown(BASE_STATS) * 1.6


# --- environment and limits ------------------------------------------------------------------
def test_wind_drifts_and_gyro_reduces_it():
    gyro_stats = compute_stats({"gyro": 3})
    s = cruising()

    drifted = fly(s, HANDS_OFF, BASE_STATS, wind=5.0, seconds=4.0)
    gyro = fly(cruising(gyro_stats), HANDS_OFF, gyro_stats, wind=5.0, seconds=4.0)

    assert drifted.x - s.x == pytest.approx(20.0, abs=0.5)
    assert 0 < gyro.x < drifted.x * 0.6


def test_ground_impact_stops_everything():
    s = fly(m.release(0, 0, BASE_STATS), m.StickInput(y=-1.0), BASE_STATS, seconds=20.0)

    again = m.step(s, HANDS_OFF, BASE_STATS, 0.0, DT)

    assert s.phase == m.PHASE_GROUND and s.y == 0
    assert again == s


def test_corridor_edge_turns_the_missile_back_instead_of_letting_it_leave():
    stats = compute_stats({"tank": 5})
    s = fly(cruising(stats), m.StickInput(x=1.0), stats, seconds=12.0)

    assert s.x <= config.LEVEL_HALF_WIDTH_M
    assert s.yaw < 3.0
    assert s.vz > stats.speed * 0.9


def test_ceiling_stops_the_climb():
    stats = compute_stats({"tank": 5})
    s = fly(cruising(stats), m.StickInput(y=1.0), stats, seconds=10.0)

    assert s.y <= config.MAX_ALTITUDE_M
    assert s.pitch < 3.0


def test_a_thicker_casing_takes_a_hit_that_would_finish_a_plain_one():
    s = m.release(0, 0, compute_stats({"casing": 1}))

    s, dead_first = m.take_hit(s, 100.0)
    s, dead_second = m.take_hit(s, 100.0)

    assert not dead_first and dead_second


# --- prediction ------------------------------------------------------------------------------
@pytest.mark.parametrize("pitch,yaw,wind", [(-12.0, 0.0, 0.0), (-30.0, 10.0, 0.0), (-20.0, -6.0, 4.0)])
def test_predicted_impact_is_where_a_hands_off_dive_lands(pitch, yaw, wind):
    s = m.with_attitude(cruising(), pitch=pitch, yaw=yaw)
    predicted = m.predicted_impact(s, wind, BASE_STATS)

    while s.phase != m.PHASE_GROUND:
        s = m.step(s, HANDS_OFF, BASE_STATS, wind, DT)

    assert predicted is not None
    assert predicted[0] == pytest.approx(s.x, abs=4.0)
    assert predicted[1] == pytest.approx(s.z, abs=4.0)


def test_no_predicted_impact_while_flying_level():
    assert m.predicted_impact(cruising(), 0.0, BASE_STATS) is None


def test_best_glide_is_never_steeper_than_the_dive_limit():
    from dataclasses import replace

    brick = replace(BASE_STATS, glide_ratio=0.2)

    assert m.best_glide_pitch(brick) >= -config.MAX_DIVE_DEG
