"""On the sea theatres, whatever belongs on land gets land to stand on."""
from __future__ import annotations

import math
from types import SimpleNamespace

import numpy as np
import pytest

from thunderbolt.render.models import build_model
from thunderbolt.scenes import play_view as pv


def _target(kind: str, destroyed: bool = False, footprint: float = 7.0, x: float = 30.0, z: float = 900.0):
    return SimpleNamespace(kind=kind, destroyed=destroyed, footprint=footprint, x=x, z=z, dir_x=1.0)


def _keys(draws) -> list[str]:
    return [d.key for d in draws]


def _height(draw) -> float:
    return float(draw.matrix[1, 3])


def _width(draw) -> float:
    return float(np.linalg.norm(draw.matrix[:3, 0]))


# --- the model ----------------------------------------------------------------------------
def test_the_islet_is_a_flat_topped_mound_whose_shore_runs_under_the_water():
    # Arrange / Act
    islet = build_model("islet")

    # Assert: flat at y = 1 out to most of its radius, then down below the waterline within 1 m
    top = [v for v in islet.vertices if v[1] == pytest.approx(1.0)]
    foot = [v for v in islet.vertices if v[1] < 0.0]
    assert top and foot
    assert max(v[1] for v in islet.vertices) == pytest.approx(1.0)
    assert max(math.hypot(v[0], v[2]) for v in top) > 0.6
    assert max(math.hypot(v[0], v[2]) for v in foot) == pytest.approx(1.0)


def test_the_islet_has_a_ragged_shoreline_not_a_perfect_circle():
    # Arrange / Act
    islet = build_model("islet")

    # Assert
    shore = [math.hypot(v[0], v[2]) for v in islet.vertices if v[1] < 0.0]
    assert max(shore) - min(shore) > 0.08


def test_every_face_of_the_islet_can_be_seen_from_above_or_the_side():
    # Arrange / Act
    islet = build_model("islet")

    # Assert: nothing faces down, so nothing is wasted under the water
    assert all(normal[1] >= 0.0 for normal in islet.normals)


# --- targets ------------------------------------------------------------------------------
def test_a_depot_at_sea_stands_on_an_islet_clear_of_the_water():
    # Arrange / Act
    islet, depot = pv.grounded_target(_target("depot"), water=True, theme_key="atlantic")

    # Assert
    assert islet.key == "islet" and depot.key == "depot"
    assert _height(depot) == pytest.approx(pv.islet_top(30.0, 900.0)) and _height(depot) > 0.2
    assert (islet.matrix[0, 3], islet.matrix[2, 3]) == (30.0, 900.0)
    assert _width(islet) > 2.0 * 7.0          # the land reaches well past the building


@pytest.mark.parametrize("kind", ["ship", "battleship", "carrier", "uboat_pen"])
def test_what_belongs_in_the_water_gets_no_islet(kind):
    # Arrange / Act
    draws = pv.grounded_target(_target(kind, footprint=14.0), water=True, theme_key="atlantic")

    # Assert
    assert _keys(draws) == [kind] and _height(draws[0]) == 0.0


def test_on_dry_land_a_target_stands_on_the_ground_as_before():
    # Arrange / Act
    draws = pv.grounded_target(_target("depot"), water=False, theme_key="desert")

    # Assert
    assert _keys(draws) == ["depot"] and _height(draws[0]) == 0.0


def test_a_ruin_at_sea_lies_on_its_islet_not_under_it():
    # Arrange / Act
    islet, scorch, ruin = pv.grounded_target(_target("depot", destroyed=True), water=True, theme_key="fjord")

    # Assert
    assert _keys([islet, scorch, ruin]) == ["islet", "scorch", "wreck"]
    top = pv.islet_top(30.0, 900.0)
    assert _height(scorch) == pytest.approx(top) and _height(ruin) == pytest.approx(top)
    assert _width(scorch) < _width(islet)      # the burn mark does not spill onto the sea


def test_a_bigger_target_gets_a_bigger_islet():
    # Arrange / Act
    small = pv.grounded_target(_target("flak_gun", footprint=3.5), water=True, theme_key="fjord")[0]
    large = pv.grounded_target(_target("depot", footprint=7.0), water=True, theme_key="fjord")[0]

    # Assert
    assert _width(large) > _width(small) * 1.4


def test_islets_take_the_colour_of_their_theatre():
    # Arrange / Act
    sand = pv.islet_under(0.0, 0.0, 10.0, "pacific").tint
    rock = pv.islet_under(0.0, 0.0, 10.0, "fjord").tint

    # Assert: pale warm sand in the Pacific, dark cold rock in the fjords
    assert sum(sand[:3]) > sum(rock[:3]) * 1.3
    assert sand[0] > sand[2] and rock[2] >= rock[0]


def test_an_islet_rejects_a_radius_that_is_not_positive():
    with pytest.raises(ValueError, match="radius"):
        pv.islet_under(0.0, 0.0, 0.0, "pacific")


# --- trees, guns and lights ---------------------------------------------------------------
def test_a_palm_at_sea_grows_on_its_own_islet():
    # Arrange / Act
    islet, palm = pv.grounded("palm", 12.0, 340.0, water=True, theme_key="pacific", radius=4.0)

    # Assert
    assert islet.key == "islet" and palm.key == "palm"
    assert _height(palm) == pytest.approx(pv.islet_top(12.0, 340.0))
    assert (palm.matrix[0, 3], palm.matrix[2, 3]) == (12.0, 340.0)


def test_a_flak_gun_on_dry_land_needs_no_islet():
    # Arrange / Act
    draws = pv.grounded("flak_gun", 12.0, 340.0, water=False, theme_key="bocage", radius=8.0)

    # Assert
    assert _keys(draws) == ["flak_gun"] and _height(draws[0]) == 0.0


def test_a_bad_islet_radius_is_rejected_for_whatever_stands_on_it():
    with pytest.raises(ValueError, match="radius"):
        pv.grounded("palm", 12.0, 340.0, water=True, theme_key="pacific", radius=-1.0)


# --- islets that touch --------------------------------------------------------------------
def test_the_top_of_an_islet_is_as_high_as_what_stands_on_it():
    # Arrange / Act
    islet, gun = pv.grounded("flak_gun", 55.0, 1210.0, water=True, theme_key="atlantic", radius=8.0)

    # Assert: the model is one unit tall, so its height scale is where its top lies
    assert float(np.linalg.norm(islet.matrix[:3, 1])) == pytest.approx(_height(gun))


def test_neighbouring_islets_top_out_at_different_heights_so_they_do_not_flicker_where_they_meet():
    # Arrange: a patch of sea with something every four metres
    spots = [(x * 4.0, 600.0 + z * 4.0) for x in range(5) for z in range(5)]

    # Act
    tops = [pv.islet_top(x, z) for x, z in spots]

    # Assert: nearly all differ, and all stay within a hand's width of the usual height
    assert len({round(top, 3) for top in tops}) >= 20
    assert all(abs(top - pv.ISLET_TOP_M) <= pv.ISLET_TOP_SPREAD_M / 2 for top in tops)
    assert max(tops) - min(tops) > pv.ISLET_TOP_SPREAD_M * 0.5


def test_an_islet_is_always_the_same_height_in_the_same_place():
    assert pv.islet_top(31.5, 902.25) == pv.islet_top(31.5, 902.25)


# --- what the hit leaves, at sea ----------------------------------------------------------
@pytest.mark.parametrize("kind", ["fuel_dump", "flak_gun", "bunker", "tent"])
def test_whatever_is_left_of_a_land_target_at_sea_stays_on_its_islet(kind):
    # Arrange / Act
    islet, *left = pv.grounded_target(_target(kind, destroyed=True), water=True, theme_key="atlantic")

    # Assert
    assert islet.key == "islet" and left
    assert all(_height(draw) == pytest.approx(pv.islet_top(30.0, 900.0)) for draw in left)


def test_a_sunk_ship_at_sea_gets_no_islet_and_stays_sunk():
    # Arrange / Act
    draws = pv.grounded_target(_target("ship", destroyed=True, footprint=14.0), water=True, theme_key="atlantic")

    # Assert
    assert _keys(draws) == ["ship"] and _height(draws[0]) < 0.0


# --- the whole scene ----------------------------------------------------------------------
def _prop(kind: str, x: float = 20.0, z: float = 400.0, scale: float = 1.0):
    return SimpleNamespace(kind=kind, x=x, z=z, scale=scale)


def _sea(props=(), water: bool = True, key: str = "pacific"):
    return SimpleNamespace(theme=SimpleNamespace(water=water, key=key), level=SimpleNamespace(props=props))


def test_a_scaled_up_tree_gets_a_scaled_up_islet():
    # Arrange / Act
    small = pv._prop_instances(_sea((_prop("palm"),)))[0]
    large = pv._prop_instances(_sea((_prop("palm", scale=2.0),)))[0]

    # Assert
    assert small.key == large.key == "islet"
    assert _width(large) == pytest.approx(2.0 * _width(small))


def test_stand_in_hills_are_still_left_out_at_sea():
    assert pv._prop_instances(_sea((_prop("ridge"),))) == []


def test_an_old_shell_hole_is_not_drawn_floating_on_the_sea():
    # Arrange / Act
    at_sea = pv._prop_instances(_sea((_prop("crater"),)))
    on_land = pv._prop_instances(_sea((_prop("crater"),), water=False, key="desert"))

    # Assert
    assert at_sea == [] and _keys(on_land) == ["scorch"]


def test_scenery_on_dry_land_gets_no_islets():
    # Arrange / Act
    draws = pv._prop_instances(_sea((_prop("palm"), _prop("house", x=40.0)), water=False, key="desert"))

    # Assert
    assert _keys(draws) == ["palm", "house"]
