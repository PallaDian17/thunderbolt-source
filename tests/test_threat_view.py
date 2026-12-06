"""How the things that shoot back are drawn: gun nests, rocket launchers and the rockets themselves."""
from __future__ import annotations

import math

import numpy as np
import pytest

from thunderbolt.render.models import MATERIALS, build_model
from thunderbolt.scenes import play_view as pv
from thunderbolt.world import hazards as hz
from thunderbolt.world import missile as ms
from thunderbolt.world import threats as th
from thunderbolt.world.level import HazardSpec


def _spec(kind: str, x: float, z: float) -> HazardSpec:
    return HazardSpec(kind=kind, x=x, z=z)


def _missile(x: float = 0.0, z: float = 500.0) -> ms.MissileState:
    return ms.MissileState(x=x, y=80.0, z=z, speed=120.0, fuel=20.0, phase=ms.PHASE_THRUST)


def _world(rockets=()) -> hz.HazardWorld:
    return hz.HazardWorld(nests=(th.GunNest(_spec("gun_nest", 20.0, 900.0)),),
                          sites=(th.RocketSite(_spec("rocket_site", -60.0, 1300.0)),), rockets=tuple(rockets))


def _span(mesh, axis: int) -> tuple[float, float]:
    values = [v[axis] for v in mesh.vertices]
    return min(values), max(values)


def _forward(draw) -> tuple[float, float, float]:
    """Where the model's own +z axis points once it is placed."""
    x, y, z = (float(draw.matrix[i, 2]) for i in range(3))
    length = math.sqrt(x * x + y * y + z * z)
    return x / length, y / length, z / length


# --- the models ---------------------------------------------------------------------------
def test_the_gun_nest_is_a_low_ring_of_sandbags_with_a_gun_looking_out_of_it():
    # Arrange / Act
    nest = build_model("gun_nest")

    # Assert: a few metres across, standing on the ground, with the barrel reaching out of the front (-z)
    assert _span(nest, 1)[0] == pytest.approx(0.0, abs=0.05) and 1.0 < _span(nest, 1)[1] < 3.0
    assert _span(nest, 0)[1] - _span(nest, 0)[0] < 8.0
    assert _span(nest, 2)[0] < -2.5


def test_the_launcher_holds_its_rockets_on_a_raised_ramp_pointing_forward():
    # Arrange / Act
    launcher = build_model("rocket_site")

    # Assert: taller than a gun nest, highest at the front (-z) where the rockets leave
    top = max(launcher.vertices, key=lambda v: v[1])
    assert 3.0 < top[1] < 7.0 and top[2] < 0.0
    assert _span(launcher, 1)[0] == pytest.approx(0.0, abs=0.05)


def test_the_rocket_is_a_slim_dart_lying_along_its_line_of_flight():
    # Arrange / Act
    rocket = build_model("rocket")

    # Assert: long in z, thin in x and y, and its tail glows
    length = _span(rocket, 2)[1] - _span(rocket, 2)[0]
    assert length > 3.0 and _span(rocket, 0)[1] - _span(rocket, 0)[0] < length / 2.5
    assert MATERIALS["rocket"][1] > 0.0


# --- on the ground ------------------------------------------------------------------------
def test_every_nest_and_launcher_is_drawn_where_it_stands():
    # Arrange / Act
    draws = pv.threat_instances(_world(), _missile(), water=False, theme_key="desert")

    # Assert
    assert [d.key for d in draws] == ["gun_nest", "rocket_site"]
    assert (draws[0].matrix[0, 3], draws[0].matrix[2, 3]) == (20.0, 900.0)
    assert (draws[1].matrix[0, 3], draws[1].matrix[2, 3]) == (-60.0, 1300.0)


def test_at_sea_they_stand_on_islets():
    # Arrange / Act
    draws = pv.threat_instances(_world(), _missile(), water=True, theme_key="atlantic")

    # Assert
    assert [d.key for d in draws] == ["islet", "gun_nest", "islet", "rocket_site"]
    assert float(draws[1].matrix[1, 3]) == pytest.approx(pv.islet_top(20.0, 900.0))


def test_a_launcher_turns_to_face_the_missile_coming_at_it():
    # Arrange: the missile is short of the launcher and well off to its right
    missile = _missile(x=140.0, z=900.0)

    # Act
    launcher = pv.threat_instances(_world(), missile, water=False, theme_key="desert")[1]

    # Assert: its front (the model's -z) points at the missile
    fx, _, fz = _forward(launcher)
    want = np.array([140.0 - -60.0, 900.0 - 1300.0])
    want /= np.linalg.norm(want)
    assert (-fx, -fz) == pytest.approx(tuple(want), abs=1e-6)


def test_once_the_missile_is_past_they_stop_turning_after_it():
    # Arrange / Act
    nest = pv.threat_instances(_world(), _missile(x=90.0, z=1000.0), water=False, theme_key="desert")[0]

    # Assert: left looking down the run-in, not spun round backwards
    assert _forward(nest) == pytest.approx((0.0, 0.0, 1.0))


# --- in the air ---------------------------------------------------------------------------
def test_a_rocket_in_flight_is_drawn_pointing_the_way_it_is_going():
    # Arrange: coming back down the run-in, a little to the left and downwards
    rocket = th.Rocket(10.0, 60.0, 1000.0, -30.0, -20.0, -140.0)

    # Act
    draws = pv.threat_instances(_world([rocket]), _missile(), water=False, theme_key="desert")

    # Assert
    dart = draws[-1]
    speed = math.sqrt(30.0 ** 2 + 20.0 ** 2 + 140.0 ** 2)
    assert dart.key == "rocket" and dart.shadow is False
    assert (dart.matrix[0, 3], dart.matrix[1, 3], dart.matrix[2, 3]) == (10.0, 60.0, 1000.0)
    assert _forward(dart) == pytest.approx((-30.0 / speed, -20.0 / speed, -140.0 / speed), abs=1e-6)


def test_a_rocket_shows_as_a_point_of_light_long_before_its_shape_can_be_made_out():
    # Arrange
    rocket = th.Rocket(10.0, 60.0, 1000.0, 0.0, 0.0, -150.0)

    # Act
    rows = pv.rocket_rows((rocket,))

    # Assert: a glow at the rocket, light that also hides the bright ground behind it, big enough to see from far off
    assert rows and all(row[pv.ROW_LIGHT] > 1.5 for row in rows)
    assert all((row[0], row[1]) == (10.0, 60.0) and abs(row[2] - 1000.0) < 4.0 for row in rows)
    assert max(row[pv.ROW_SIZE] for row in rows) >= 2.5
    assert pv.rocket_rows(()) == []
