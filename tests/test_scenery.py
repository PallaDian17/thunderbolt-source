import numpy as np
import pytest

from thunderbolt.data.levels import get_level
from thunderbolt.gpu import landuse as L
from thunderbolt.gpu import scenery as S
from thunderbolt.gpu.frame import INSTANCE_FLOATS
from thunderbolt.render.camera3d import model_matrix, to_gpu

BOCAGE_LEVEL = 36
OCEAN_LEVEL = 22
CITY_LEVEL = 96
TREE_KEYS = ("pine", "oak", "palm")


@pytest.fixture(scope="module")
def bocage():
    level = get_level(BOCAGE_LEVEL)
    land = L.build_landuse(level, level.theme, seed=level.id)
    return level, land, S.build_scenery(level, level.theme, land, seed=level.id)


def _positions(scenery: S.Scenery) -> np.ndarray:
    return scenery.instances[:, 12:15]


def test_farmland_gets_forests_and_villages_within_the_instance_budget(bocage):
    _, land, scenery = bocage

    assert 1500 < scenery.count(*TREE_KEYS) <= S.MAX_TREES
    assert scenery.count("house", "barn") >= 10
    assert scenery.count("church") == len(land.villages)
    assert scenery.instances.dtype == np.float32 and scenery.instances.shape[1] == INSTANCE_FLOATS


def test_nothing_is_planted_on_a_road_or_around_a_target(bocage):
    level, land, scenery = bocage
    pos = _positions(scenery)

    to_target = np.hypot(pos[:, 0] - level.primary.x, pos[:, 2] - level.primary.z)

    assert to_target.min() > L.TARGET_CLEARING_M
    assert land.road_distance(pos[:, 0], pos[:, 2]).min() > 3.0


def test_scenery_inside_the_corridor_stands_on_the_flat_ground(bocage):
    level, _, scenery = bocage
    pos = _positions(scenery)
    inside = (np.abs(pos[:, 0]) < level.half_width) & (pos[:, 2] > 0) & (pos[:, 2] < level.length)

    assert inside.any()
    assert np.all(pos[inside, 1] == 0.0)
    assert pos[~inside, 1].max() > 5.0             # trees climb the hills beside it


def test_groups_are_contiguous_and_sorted_along_the_flight_path(bocage):
    _, _, scenery = bocage

    first = 0
    for group in scenery.groups:
        assert group.first == first
        z = scenery.z[group.first:group.first + group.count]
        assert np.all(np.diff(z) >= 0)
        assert np.allclose(z, scenery.instances[group.first:group.first + group.count, 14], atol=1e-2)
        first += group.count
    assert first == len(scenery.instances)


def test_trees_swap_to_a_cheaper_model_at_distance(bocage):
    _, _, scenery = bocage

    trees = [g for g in scenery.groups if g.key in TREE_KEYS]

    assert trees and all(g.far_key == S.LOD_KEYS[g.key] for g in trees)


def test_packed_rows_match_the_renderer_model_matrix():
    # Arrange
    placement = S.Placement("house", np.array([12.0]), np.array([340.0]), np.array([np.radians(30.0)]),
                            np.array([1.5]), np.array([2.0]), np.array([[0.9, 0.8, 0.7]]))

    # Act
    row = S._pack(placement, np.array([4.0]))[0]

    # Assert
    expected = to_gpu(model_matrix(12.0, 4.0, 340.0, yaw=30.0, scale=(1.5, 2.0, 1.5))).ravel()
    assert np.allclose(row[:16], expected, atol=1e-5)
    assert np.allclose(row[16:], (0.9, 0.8, 0.7, 0.0))


def test_open_ocean_has_no_scenery():
    level = get_level(OCEAN_LEVEL)
    land = L.build_landuse(level, level.theme, seed=level.id)

    assert len(S.build_scenery(level, level.theme, land, seed=level.id).instances) == 0


def test_the_city_is_built_up_but_leaves_the_centre_lane_open():
    level = get_level(CITY_LEVEL)
    land = L.build_landuse(level, level.theme, seed=level.id)

    scenery = S.build_scenery(level, level.theme, land, seed=level.id)
    buildings = np.concatenate([_positions(scenery)[g.first:g.first + g.count] for g in scenery.groups
                                if g.key in ("ruin", "block", "building")])

    assert len(buildings) > 500
    assert np.abs(buildings[:, 0]).min() > S.CITY_MIN_X_M


def test_the_same_level_always_gets_the_same_scenery(bocage):
    level, land, scenery = bocage

    again = S.build_scenery(level, level.theme, land, seed=level.id)

    assert np.array_equal(scenery.instances, again.instances)


# --- picking what to draw -----------------------------------------------------------------------
def _rows(z_values, key="pine", far_key="conifer_far", first=0):
    z = np.asarray(z_values, dtype=np.float64)
    return S.SceneryGroup(key, far_key, first, len(z)), z


def _scenery(*groups):
    z = np.concatenate([g[1] for g in groups])
    return S.Scenery(np.zeros((len(z), INSTANCE_FLOATS), dtype=np.float32), z, tuple(g[0] for g in groups))


def test_draws_between_keeps_only_the_run_inside_the_z_window():
    scenery = _scenery(_rows([0, 100, 200, 300, 400, 500], far_key="pine"))

    draws = S.draws_between(scenery, z_lo=150.0, z_hi=450.0, detail_z=1e9)

    assert draws == [("pine", 2, 3)]


def test_draws_between_switches_to_the_far_model_past_the_detail_distance():
    scenery = _scenery(_rows([0, 100, 200, 300, 400, 500]))

    draws = S.draws_between(scenery, z_lo=-10.0, z_hi=1000.0, detail_z=250.0)

    assert draws == [("pine", 0, 3), ("conifer_far", 3, 3)]


def test_draws_between_offsets_later_groups_and_skips_empty_ones():
    trees = _rows([0, 100, 200])
    houses = _rows([900, 950], key="house", far_key="house", first=3)
    scenery = _scenery(trees, houses)

    draws = S.draws_between(scenery, z_lo=800.0, z_hi=2000.0, detail_z=820.0)

    assert draws == [("house", 3, 2)]


def test_draws_between_on_empty_scenery_is_empty():
    assert S.draws_between(S.EMPTY, 0.0, 100.0, 50.0) == []
