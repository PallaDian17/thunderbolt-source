import numpy as np

from thunderbolt.data.levels import get_level
from thunderbolt.gpu import landuse as L

BOCAGE_LEVEL = 36
OCEAN_LEVEL = 22
ISLAND_LEVEL = 72


def _land(level_number: int) -> tuple[L.LandUse, object]:
    level = get_level(level_number)
    return L.build_landuse(level, level.theme, seed=level.id), level


def test_map_covers_the_corridor_and_the_country_beside_it():
    land, level = _land(BOCAGE_LEVEL)

    width, depth = land.size_m

    assert land.data.dtype == np.uint8 and land.data.shape[2] == 4
    assert land.x0 <= -(level.half_width + L.MARGIN_X_M) and width >= 2 * (level.half_width + L.MARGIN_X_M) - L.TEXEL_M
    assert land.z0 <= 0 and land.z0 + depth >= level.length + L.AFTER_M - L.TEXEL_M


def test_a_road_runs_right_past_the_primary_target():
    land, level = _land(BOCAGE_LEVEL)
    target = level.primary

    nearest = min(float(road.distance(np.array([target.x]), np.array([target.z]))[0]) for road in land.roads)

    assert nearest <= L.ROAD_BESIDE_TARGET_M + 1.0
    assert nearest >= 8.0          # beside the target, not through it


def test_no_trees_grow_on_roads_in_villages_or_around_targets():
    land, level = _land(BOCAGE_LEVEL)
    forest = land.data[..., L.CHANNEL_FOREST]

    on_road = land.data[..., L.CHANNEL_ROAD] < 255 * 4.0 / L.SDF_RANGE_M
    target = level.primary
    at_target = land.sample(np.array([target.x]), np.array([target.z]))[0]
    in_village = [land.sample(np.array([v.x]), np.array([v.z]))[0] for v in land.villages]

    assert forest.max() > 200                      # there is forest somewhere
    assert forest[on_road].max() == 0
    assert at_target[L.CHANNEL_FOREST] == 0 and at_target[L.CHANNEL_DIRT] > 0.5
    assert land.villages and all(v[L.CHANNEL_FOREST] == 0 and v[L.CHANNEL_TOWN] > 0.9 for v in in_village)


def test_villages_stand_outside_the_playable_corridor():
    land, level = _land(BOCAGE_LEVEL)

    assert all(abs(v.x) > level.half_width + 60.0 for v in land.villages)


def test_open_ocean_has_no_roads_trees_or_towns():
    land, _ = _land(OCEAN_LEVEL)

    assert not land.roads and not land.villages
    assert land.data[..., L.CHANNEL_FOREST].max() == 0 and land.data[..., L.CHANNEL_TOWN].max() == 0
    assert land.data[..., L.CHANNEL_ROAD].min() == 255


def test_island_forest_stays_on_dry_land():
    land, level = _land(ISLAND_LEVEL)
    centre = land.sample(np.zeros(20), np.linspace(0.0, level.length, 20))

    assert land.data[..., L.CHANNEL_FOREST].max() > 200
    assert centre[:, L.CHANNEL_FOREST].max() == 0          # the corridor itself is open water


def test_the_same_level_always_gets_the_same_map():
    first, _ = _land(BOCAGE_LEVEL)
    second, _ = _land(BOCAGE_LEVEL)

    assert np.array_equal(first.data, second.data)
