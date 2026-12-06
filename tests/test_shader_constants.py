"""Numbers the shaders repeat from Python must stay equal to their Python source of truth."""
from __future__ import annotations

import re

import pytest

pytest.importorskip("wgpu")

from thunderbolt.gpu import frame, landuse, scenery, shadow, terrain  # noqa: E402
from thunderbolt.gpu.shaders import source  # noqa: E402


def _shader_constant(shader: str, name: str, kind: str = "f32") -> float:
    match = re.search(rf"const {name}: {kind} = ([0-9.]+);", source(shader))
    if match is None:
        raise AssertionError(f"{shader}.wgsl has no {kind} constant named {name}")
    return float(match.group(1))


def test_terrain_shader_reads_road_distances_at_the_scale_the_land_map_stores_them():
    # Arrange
    stored_range = landuse.SDF_RANGE_M

    # Act
    shader_range = _shader_constant("terrain", "ROAD_MAP_RANGE_M")

    # Assert
    assert shader_range == stored_range


def test_terrain_shader_paints_city_blocks_where_the_scenery_builds_them():
    # Arrange
    built_block = scenery.CITY_BLOCK_M

    # Act
    painted_block = _shader_constant("terrain", "CITY_BLOCK_M")

    # Assert
    assert painted_block == built_block


def test_road_skip_distance_stays_inside_the_stored_road_range():
    # Arrange
    stored_range = landuse.SDF_RANGE_M

    # Act
    reach = _shader_constant("terrain", "ROAD_REACH_M")

    # Assert
    assert reach < stored_range


def _array_length(shader: str, field: str) -> int:
    match = re.search(rf"{field}: array<[^,]+, (\d+)>", source(shader))
    if match is None:
        raise AssertionError(f"{shader}.wgsl has no array field named {field}")
    return int(match.group(1))


def test_shadow_filter_steps_by_the_size_the_shadow_maps_are_made_at():
    # Arrange
    made_at = shadow.RESOLUTION

    # Act
    filtered_at = _shader_constant("common", "SHADOW_MAP_PX")

    # Assert
    assert filtered_at == made_at


def test_shaders_expect_as_many_shadow_cascades_as_are_drawn():
    # Arrange
    drawn = frame.SHADOW_CASCADES

    # Act
    matrices = _array_length("common", "light_vp")
    looped = int(_shader_constant("common", "SHADOW_CASCADES", kind="i32"))

    # Assert
    assert matrices == drawn
    assert looped == drawn


def test_terrain_shader_has_room_for_every_road_the_land_map_can_hold():
    # Arrange
    rows_per_road = 2

    # Act
    rows = _array_length("terrain", "roads")

    # Assert
    assert rows == rows_per_road * landuse.MAX_ROADS


def test_terrain_shader_paints_city_lots_where_the_scenery_puts_buildings():
    # Arrange
    centre = _shader_constant("terrain", "CITY_LOT_CENTRE_M")
    offset = _shader_constant("terrain", "CITY_LOT_OFFSET_M")

    # Act
    painted_lots = (centre - offset, centre + offset)

    # Assert
    assert painted_lots == scenery.CITY_LOTS_M


def test_shaders_and_palette_agree_on_the_display_gamma():
    # Arrange
    palette_gamma = frame.DISPLAY_GAMMA

    # Act
    decode = _shader_constant("common", "DISPLAY_GAMMA")
    encode = _shader_constant("post", "GAMMA")

    # Assert
    assert decode == palette_gamma
    assert encode == palette_gamma


def test_shaders_cut_the_mirror_image_at_the_height_the_camera_is_mirrored_in():
    # Arrange
    mirrored_in = terrain.WATER_LEVEL_M

    # Act
    cut_at = _shader_constant("common", "WATER_LEVEL_M")

    # Assert
    assert cut_at == mirrored_in
