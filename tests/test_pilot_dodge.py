"""The bot pilot against rockets: it breaks at the last moment, as a person would be told to."""
from __future__ import annotations

import random

from thunderbolt.config import BASE_STATS
from thunderbolt.world import missile as ms
from thunderbolt.world import threats as th
from thunderbolt.world.level import Level, level_from_dict
from thunderbolt.world.targets import build_targets
from tools.pilot import Observation, Pilot

LEVEL = level_from_dict({"id": 6, "campaign": 1, "index": 6, "length": 2400,
                         "targets": [{"kind": "depot", "x": 0, "z": 2400, "primary": True}]})


def _missile(x: float = 0.0, z: float = 600.0) -> ms.MissileState:
    return ms.MissileState(x=x, y=80.0, z=z, speed=120.0, fuel=20.0, phase=ms.PHASE_THRUST)


def _rocket(seconds_out: float, x: float = 0.0) -> th.Rocket:
    """A rocket `seconds_out` from meeting a missile at z = 600, coming in from `x` metres to one side."""
    return th.Rocket(x, 80.0, 600.0 + seconds_out * (th.ROCKET_SPEED_M_S + 120.0),
                     -x / seconds_out, 0.0, -th.ROCKET_SPEED_M_S)


def _keys(pilot: Pilot, rockets, time: float = 5.0, missile: ms.MissileState | None = None):
    obs = Observation(time, missile or _missile(), build_targets(LEVEL), 0.0, rockets=tuple(rockets))
    return pilot.observe(obs)


def _pilot() -> Pilot:
    return Pilot(LEVEL, BASE_STATS, random.Random(4))


def test_the_pilot_breaks_when_a_rocket_is_about_to_arrive():
    # Arrange / Act
    keys = _keys(_pilot(), [_rocket(th.BREAK_CUE_S * 0.8)])

    # Assert
    assert keys.left != keys.right


def test_the_pilot_flies_on_while_the_rocket_is_still_far_off():
    # Arrange: on course for the target, so there is nothing to steer for
    keys = _keys(_pilot(), [_rocket(th.BREAK_CUE_S * 2.5)])

    # Assert
    assert not keys.left and not keys.right


def test_the_pilot_breaks_away_from_the_side_the_rocket_comes_from():
    # Arrange / Act
    from_the_right = _keys(_pilot(), [_rocket(th.BREAK_CUE_S * 0.8, x=25.0)])
    from_the_left = _keys(_pilot(), [_rocket(th.BREAK_CUE_S * 0.8, x=-25.0)])

    # Assert
    assert from_the_right.left and from_the_left.right


def test_the_pilot_holds_its_break_until_the_rocket_has_gone():
    # Arrange: it broke left, and a moment later the rocket has crossed to its other side
    pilot = _pilot()
    first = _keys(pilot, [_rocket(th.BREAK_CUE_S * 0.8, x=25.0)], time=5.0)
    crossed = [_rocket(th.BREAK_CUE_S * 0.4, x=-25.0)]

    # Act: it sees the world a reaction time late, so each moment is shown to it twice
    _keys(pilot, crossed, time=5.2)
    second = _keys(pilot, crossed, time=5.4)
    held = pilot.breaking
    _keys(pilot, [], time=6.0)
    _keys(pilot, [], time=6.2)

    # Assert: still left while the rocket is there, hands off once it is gone
    assert first.left and second.left and held
    assert not pilot.breaking


def test_the_pilot_does_not_break_for_a_rocket_that_is_not_closing():
    # Arrange: a rocket flying away
    leaving = th.Rocket(0.0, 80.0, 700.0, 0.0, 0.0, 300.0)

    # Act
    keys = _keys(_pilot(), [leaving])

    # Assert
    assert not keys.left and not keys.right


WALLED = level_from_dict({"id": 45, "campaign": 5, "index": 5, "length": 2400,
                          "targets": [{"kind": "depot", "x": 0, "z": 2400, "primary": True}],
                          "hazards": [{"kind": "wall", "x": -130, "z": 900, "width": 220, "height": 100, "radius": 3},
                                      {"kind": "wall", "x": 130, "z": 900, "width": 220, "height": 100, "radius": 3}]})


def test_with_a_wall_gap_just_ahead_the_pilot_dodges_up_and_keeps_its_line():
    # Arrange: 300 m short of a gap it has to fly through
    pilot = Pilot(WALLED, BASE_STATS, random.Random(4))
    obs = Observation(5.0, _missile(), build_targets(WALLED), 0.0, rockets=(_rocket(th.BREAK_CUE_S * 0.8, x=25.0),))

    # Act
    keys = pilot.observe(obs)

    # Assert
    assert keys.up and not keys.down and pilot.breaking


def test_the_pilot_eases_off_once_the_rocket_is_going_to_miss_anyway():
    # Arrange: a rocket close in, but already passing well to one side
    wide = th.Rocket(40.0, 80.0, 600.0 + 0.5 * (th.ROCKET_SPEED_M_S + 120.0), 0.0, 0.0, -th.ROCKET_SPEED_M_S)
    pilot = _pilot()

    # Act
    _keys(pilot, [wide])

    # Assert: it knows the rocket is there, and does not throw the missile about for nothing
    assert not pilot.pushing


def _level(hazards: list[dict]) -> Level:
    return level_from_dict({"id": 45, "campaign": 5, "index": 5, "length": 2400, "hazards": hazards,
                            "targets": [{"kind": "depot", "x": 0, "z": 2400, "primary": True}]})


def _break_keys(level, rocket_x: float):
    pilot = Pilot(level, BASE_STATS, random.Random(4))
    obs = Observation(5.0, _missile(), build_targets(level), 0.0, rockets=(_rocket(th.BREAK_CUE_S * 0.8, x=rocket_x),))
    return pilot.observe(obs)


def test_with_a_ring_just_ahead_the_pilot_breaks_towards_the_middle_of_the_ring():
    # Arrange: the next ring stands up and to the right of where the missile is now
    high = _level([{"kind": "ring", "x": 2.0, "y": 95.0, "z": 900, "radius": 20}])
    right = _level([{"kind": "ring", "x": 14.0, "y": 82.0, "z": 900, "radius": 20}])

    # Act
    to_the_high_ring, to_the_right_ring = _break_keys(high, -25.0), _break_keys(right, 25.0)

    # Assert: it dodges the way it has to go anyway, whichever side the rocket is on
    assert to_the_high_ring.up and not to_the_high_ring.down
    assert to_the_right_ring.right and not to_the_right_ring.left


def test_the_pilot_does_not_break_into_a_balloon():
    # Arrange: the rocket comes from the right, and a balloon hangs just to the left of the way ahead
    balloon = _level([{"kind": "balloon", "x": -22.0, "z": 820, "height": 120, "radius": 6}])

    # Act
    keys = _break_keys(balloon, 25.0)

    # Assert: left is where it would go, but the balloon is there
    assert keys.right and not keys.left


def test_with_balloons_on_both_sides_the_pilot_breaks_upwards():
    # Arrange
    boxed_in = _level([{"kind": "balloon", "x": -22.0, "z": 820, "height": 120, "radius": 6},
                       {"kind": "balloon", "x": 24.0, "z": 860, "height": 120, "radius": 6}])

    # Act
    keys = _break_keys(boxed_in, 25.0)

    # Assert
    assert keys.up and not keys.left and not keys.right


def test_the_pilot_does_not_break_back_into_a_balloon_it_is_steering_round():
    # Arrange: the way to a target far off to the left runs through a balloon, which the pilot will pass on
    # the left; the balloon is still on its left, and the rocket comes from the left too
    level = level_from_dict({"id": 45, "campaign": 5, "index": 5, "length": 2400,
                             "hazards": [{"kind": "balloon", "x": -17.0, "z": 800, "height": 83, "radius": 6}],
                             "targets": [{"kind": "depot", "x": -150, "z": 2400, "primary": True}]})
    fast = ms.MissileState(x=-4.0, y=82.0, z=600.0, speed=197.0, fuel=20.0, phase=ms.PHASE_THRUST)
    rocket = th.Rocket(-25.0, 82.0, 600.0 + 0.5 * (th.ROCKET_SPEED_M_S + 197.0), 21.0 / 0.5, 0.0, -th.ROCKET_SPEED_M_S)
    pilot = Pilot(level, BASE_STATS, random.Random(4))

    # Act
    keys = pilot.observe(Observation(5.0, fast, build_targets(level), 0.0, rockets=(rocket,)))

    # Assert: away from the rocket is to the right, across the balloon it means to leave on its right
    assert keys.up and not keys.right
