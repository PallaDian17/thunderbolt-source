"""What is left where a target stood: a burn mark, and a wreck that fits what was hit."""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from thunderbolt.render.camera3d import model_matrix
from thunderbolt.render.models import build_model
from thunderbolt.scenes import play_view as pv


def _target(kind: str, destroyed: bool = True, footprint: float = 7.0, x: float = 30.0, z: float = 900.0):
    return SimpleNamespace(kind=kind, destroyed=destroyed, footprint=footprint, x=x, z=z, dir_x=1.0)


def _keys(draws) -> list[str]:
    return [d.key for d in draws]


def test_a_standing_target_is_drawn_as_itself():
    # Arrange / Act
    draws = pv.target_instances(_target("depot", destroyed=False))

    # Assert
    assert _keys(draws) == ["depot"]
    assert np.allclose(draws[0].matrix, model_matrix(30.0, 0.0, 900.0))


@pytest.mark.parametrize("kind", ["depot", "tent", "building", "church", "hospital"])
def test_a_bombed_building_leaves_a_burn_mark_and_a_ruin(kind):
    # Arrange / Act
    draws = pv.target_instances(_target(kind))

    # Assert
    assert _keys(draws) == ["scorch", "wreck"]


@pytest.mark.parametrize("kind", ["truck", "halftrack", "tank", "train", "flak_gun"])
def test_a_bombed_vehicle_is_left_as_a_burnt_out_hulk(kind):
    # Arrange / Act
    scorch, hulk = pv.target_instances(_target(kind, footprint=4.0))

    # Assert: still the vehicle, blackened and knocked askew
    assert scorch.key == "scorch" and hulk.key == kind
    assert max(hulk.tint[:3]) < 0.5
    assert not np.allclose(hulk.matrix, model_matrix(30.0, 0.0, 900.0))


def test_a_bombed_fuel_dump_is_left_as_burnt_out_tanks():
    # Arrange / Act
    scorch, tanks = pv.target_instances(_target("fuel_dump", footprint=6.0))

    # Assert: steel does not fall down like a house, it stands there black
    assert scorch.key == "scorch" and tanks.key == "fuel_dump"
    assert max(tanks.tint[:3]) < 0.5
    assert np.allclose(tanks.matrix, model_matrix(30.0, 0.0, 900.0))


def test_the_ruin_takes_the_colour_of_what_stood_there():
    # Arrange / Act
    timber = pv.target_instances(_target("depot"))[1].tint
    plaster = pv.target_instances(_target("hospital"))[1].tint

    # Assert: a burnt plank shed is dark brown, a whitewashed hospital stays pale
    assert sum(timber[:3]) < sum(plaster[:3]) * 0.7
    assert timber[0] > timber[2]


def test_a_burnt_tent_leaves_only_low_debris():
    # Arrange / Act
    tent = pv.target_instances(_target("tent", footprint=4.0))[1].matrix
    house = pv.target_instances(_target("building", footprint=7.0))[1].matrix

    # Assert: canvas and poles do not leave walls standing
    height = lambda m: float(np.linalg.norm(m[:3, 1]))   # noqa: E731
    width = lambda m: float(np.linalg.norm(m[:3, 0]))    # noqa: E731
    assert height(tent) / width(tent) < 0.5
    assert height(house) / width(house) == pytest.approx(1.0)


@pytest.mark.parametrize("kind", ["bunker", "uboat_pen", "dam", "bridge", "v2_bunker"])
def test_bombed_concrete_stands_blackened(kind):
    # Arrange / Act
    scorch, shell = pv.target_instances(_target(kind, footprint=12.0))

    # Assert
    assert shell.key == kind and max(shell.tint[:3]) < 0.75
    assert np.allclose(shell.matrix, model_matrix(30.0, 0.0, 900.0))


@pytest.mark.parametrize("kind", ["ship", "battleship", "carrier"])
def test_a_sunk_ship_lists_and_leaves_no_burn_mark_on_the_sea(kind):
    # Arrange / Act
    draws = pv.target_instances(_target(kind, footprint=14.0))

    # Assert
    assert _keys(draws) == [kind]
    assert draws[0].matrix[1, 3] < 0.0


def test_the_burn_mark_spreads_with_the_target_but_stays_flat():
    # Arrange / Act
    small = pv.target_instances(_target("tent", footprint=4.0))[0].matrix
    large = pv.target_instances(_target("depot", footprint=7.0))[0].matrix

    # Assert: wider for a bigger target, never taller
    width = lambda m: float(np.linalg.norm(m[:3, 0]))    # noqa: E731
    height = lambda m: float(np.linalg.norm(m[:3, 1]))   # noqa: E731
    assert width(large) > width(small) * 1.5
    assert height(small) == pytest.approx(1.0) and height(large) == pytest.approx(1.0)


def test_the_burn_mark_stops_growing_under_a_huge_target():
    # Arrange / Act
    width = lambda kind, footprint: float(np.linalg.norm(   # noqa: E731
        pv.target_instances(_target(kind, footprint=footprint))[0].matrix[:3, 0]))

    # Assert: one missile does not scorch a whole dam, so the mark is the same under anything very large
    assert width("dam", 30.0) == pytest.approx(width("uboat_pen", 18.0))
    assert width("dam", 30.0) < 30.0


def test_the_ruin_is_as_big_as_the_building_was():
    # Arrange / Act
    ruin = pv.target_instances(_target("depot", footprint=7.0))[1].matrix

    # Assert
    assert float(np.linalg.norm(ruin[:3, 0])) == pytest.approx(7.0)


def test_the_burn_mark_and_the_ruin_cast_no_shadow_that_would_hide_them():
    # Arrange / Act
    scorch, ruin = pv.target_instances(_target("depot"))

    # Assert: the mark lies flat on the ground; the ruin stands, so it does cast one
    assert scorch.shadow is False and ruin.shadow is True


# --- the models --------------------------------------------------------------------------
def _span(mesh, axis: int) -> tuple[float, float]:
    values = [v[axis] for v in mesh.vertices]
    return min(values), max(values)


def test_the_burn_mark_is_a_thin_ragged_disc_one_metre_in_radius():
    # Arrange / Act
    mark = build_model("scorch")

    # Assert
    assert _span(mark, 1)[0] >= 0.0 and _span(mark, 1)[1] < 0.6
    reach = [float(np.hypot(v[0], v[2])) for v in mark.vertices]
    assert 0.95 <= max(reach) <= 1.0
    far = sorted(r for r in reach if r > 0.55)
    assert far[-1] - far[0] > 0.2       # the rays are not all the same length: a splash, not a plate


def test_the_ruin_fills_a_plan_two_metres_wide_and_has_broken_walls():
    # Arrange / Act
    ruin = build_model("wreck")

    # Assert
    assert _span(ruin, 0)[0] >= -1.05 and _span(ruin, 0)[1] <= 1.05
    assert _span(ruin, 2)[0] >= -1.05 and _span(ruin, 2)[1] <= 1.05
    assert _span(ruin, 0)[1] - _span(ruin, 0)[0] > 1.8        # ... and fills it
    assert 0.3 < _span(ruin, 1)[1] < 0.6          # stubs of wall, not a whole building
    tops = {round(v[1], 2) for v in ruin.vertices if v[1] > 0.1}
    assert len(tops) >= 6                          # walls broken off at many heights


def test_the_ruin_is_pale_masonry_on_a_sooted_floor():
    # Arrange / Act
    ruin = build_model("wreck")

    # Assert: walls pale enough to take the colour of any building, over a floor burnt black
    walls = [f for f, n in zip(ruin.faces, ruin.normals) if abs(n[1]) < 0.1]
    floor = [f for f, n in zip(ruin.faces, ruin.normals)
             if n[1] > 0.9 and max(ruin.vertices[i][1] for i in f.indices) < 0.05]
    assert max(min(f.colour) for f in walls) > 170
    assert floor and max(max(f.colour) for f in floor) < 80


def test_the_burn_mark_is_a_blot_with_broad_tongues_not_a_star_of_spikes():
    # Arrange / Act
    mark = build_model("scorch")

    # Assert: every tongue of soot is broad where it leaves the mark
    tongues = [f for f in mark.faces if max(float(np.hypot(*mark.vertices[i][::2])) for i in f.indices) > 0.65]
    assert tongues
    for face in tongues:
        root = sorted((mark.vertices[i] for i in face.indices), key=lambda v: float(np.hypot(v[0], v[2])))[:2]
        assert float(np.hypot(root[0][0] - root[1][0], root[0][2] - root[1][2])) > 0.18
