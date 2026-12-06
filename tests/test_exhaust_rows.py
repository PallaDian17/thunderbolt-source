"""The flame the GPU renderer draws sits on the missile's nozzle and points out of its tail."""
from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from thunderbolt.scenes import play_view as pv

CENTRE = (40.0, 80.0, 500.0)
SWAY_ROOM_M = 0.3      # the flame wanders a little off its axis


def _scene(yaw=0.0, pitch=0.0, roll=0.0, thrusting=True, phase="flight", afterburner=False):
    missile = SimpleNamespace(x=CENTRE[0], y=CENTRE[1], z=CENTRE[2], yaw=yaw, pitch=pitch, roll=roll,
                              thrusting=thrusting, afterburner_on=afterburner)
    return SimpleNamespace(missile=missile, time=2.5, phase=phase)


def _nose(yaw: float, pitch: float) -> tuple[float, float, float]:
    """Unit vector the missile points along: yaw turns it right, pitch lifts its nose."""
    y, p = math.radians(yaw), math.radians(pitch)
    return (math.sin(y) * math.cos(p), math.sin(p), math.cos(y) * math.cos(p))


@pytest.mark.parametrize("yaw, pitch, roll", [(0.0, 0.0, 0.0), (35.0, 0.0, 0.0), (0.0, 20.0, 0.0),
                                              (-25.0, -15.0, 40.0), (10.0, 30.0, -60.0)])
def test_the_flame_leaves_the_tail_however_the_missile_is_turned(yaw, pitch, roll):
    # Arrange
    nose = _nose(yaw, pitch)

    # Act
    rows = pv.exhaust_rows(_scene(yaw, pitch, roll))

    # Assert: every puff is behind the nozzle and close to the line through the missile
    assert rows
    for row in rows:
        offset = [row[i] - CENTRE[i] for i in range(3)]
        along = sum(o * n for o, n in zip(offset, nose))
        aside = math.sqrt(max(0.0, sum(o * o for o in offset) - along * along))
        assert along <= -pv.NOZZLE_BEHIND_M
        assert aside <= SWAY_ROOM_M


def test_the_flame_starts_at_the_nozzle():
    # Arrange / Act
    rows = pv.exhaust_rows(_scene())

    # Assert: flying straight ahead (+z), the nearest puff is just behind the nozzle
    nearest = max(row[2] for row in rows)
    assert nearest == pytest.approx(CENTRE[2] - pv.NOZZLE_BEHIND_M, abs=0.3)


def test_a_dead_motor_has_no_flame():
    # Arrange / Act
    rows = pv.exhaust_rows(_scene(thrusting=False))

    # Assert
    assert rows == []


def test_there_is_no_flame_once_the_missile_has_exploded():
    # Arrange / Act
    rows = pv.exhaust_rows(_scene(phase="boom"))

    # Assert
    assert rows == []


def test_the_afterburner_flame_reaches_further_back():
    # Arrange / Act
    cruise = pv.exhaust_rows(_scene())
    boosted = pv.exhaust_rows(_scene(afterburner=True))

    # Assert
    assert min(row[2] for row in boosted) < min(row[2] for row in cruise) - 1.0


def test_the_view_and_the_scene_agree_on_the_name_of_the_explosion_phase():
    # Arrange / Act
    from thunderbolt.scenes import play

    # Assert: the view cannot import it from the scene (the scene imports the view), so it keeps a copy
    assert pv.PHASE_BOOM == play.PHASE_BOOM
