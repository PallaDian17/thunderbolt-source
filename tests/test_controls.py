import pytest

from thunderbolt import config
from thunderbolt.world.controls import ramp_axis

DT = config.FIXED_DT


def hold(value, target, seconds):
    for _ in range(int(round(seconds / DT))):
        value = ramp_axis(value, target, DT)
    return value


def test_a_short_tap_gives_a_small_deflection():
    assert 0.1 < hold(0.0, 1.0, 0.06) < 0.5


def test_holding_a_key_reaches_full_deflection_quickly():
    assert hold(0.0, -1.0, 0.3) == pytest.approx(-1.0)


def test_releasing_recentres_faster_than_pressing_builds():
    pressed = hold(0.0, 1.0, 0.1)
    released = hold(1.0, 0.0, 0.1)

    assert released < 1.0 - pressed


def test_reversing_direction_passes_through_centre_without_a_jump():
    value = hold(0.0, 1.0, 0.3)

    after = ramp_axis(value, -1.0, DT)
    later = hold(value, -1.0, 0.5)

    assert 0.8 < after < 1.0
    assert later == pytest.approx(-1.0)


def test_never_overshoots_the_target():
    assert ramp_axis(0.99, 1.0, 0.5) == 1.0
    assert ramp_axis(0.01, 0.0, 0.5) == 0.0
