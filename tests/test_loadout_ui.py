"""What the armoury shows for a missile: stat bars, the things it has built in, and a picture of its model."""
from __future__ import annotations

import pygame
import pytest

from thunderbolt.data.missiles import MISSILES, STANDARD, loadout_stats
from thunderbolt.render.models import build_model
from thunderbolt.ui import loadout, model_icon


def _row(missile: str, label: str) -> loadout.StatRow:
    return next(r for r in loadout.stat_rows(loadout_stats({}, missile)) if r.label == label)


@pytest.mark.parametrize("missile", MISSILES, ids=lambda m: m.key)
def test_every_bar_fits_its_track_even_fully_upgraded(missile):
    # Arrange
    everything = {key: 9 for key in ("blast", "warhead", "casing", "tank", "engine", "fins", "control", "gyro")}

    # Act
    rows = loadout.stat_rows(loadout_stats(everything, missile.key))

    # Assert
    assert len(rows) >= 7
    assert all(0.0 < r.frac <= 1.0 and r.value for r in rows)


def test_a_better_number_makes_a_longer_bar():
    assert _row("arrow", "SPEED").frac > _row(STANDARD, "SPEED").frac > _row("veteran", "SPEED").frac
    assert _row("longbow", "FUEL").frac > _row("hammer", "FUEL").frac
    assert _row("veteran", "HEALTH").frac > _row("arrow", "HEALTH").frac


def test_the_steadiest_missile_in_a_crosswind_has_the_longest_bar_for_it():
    # wind_mult is the one number where less is better
    assert _row("arrow", "STEADY").frac > _row(STANDARD, "STEADY").frac > _row("veteran", "STEADY").frac


def test_what_a_missile_has_built_in_is_listed_in_words():
    assert any("6 bomblets" in t for t in loadout.traits(loadout_stats({}, "swarm")))
    assert any("SAP" in t for t in loadout.traits(loadout_stats({}, "hammer")))
    assert {"Target lock", "Radar"} <= set(loadout.traits(loadout_stats({}, "arrow")))
    assert loadout.traits(loadout_stats({}, STANDARD)) == ("HE warhead",)


def test_only_the_faces_turned_to_the_viewer_are_drawn_and_far_ones_first():
    # Arrange
    mesh = build_model("missile")

    # Act
    polygons = model_icon.side_polygons(mesh)

    # Assert
    assert 0 < len(polygons) < mesh.face_count
    depths = [p.depth for p in polygons]
    assert depths == sorted(depths, reverse=True)


def test_the_picture_of_a_model_fills_its_frame_with_the_nose_to_the_right():
    # Act
    picture = model_icon.side_view(build_model("missile"), (200, 80))

    # Assert: something is painted, it reaches both ends, and the thin nose is on the right
    box = picture.get_bounding_rect()
    assert picture.get_size() == (200, 80) and box.width > 150
    painted = pygame.mask.from_surface(picture)
    left = sum(painted.get_at((box.left + 4, y)) for y in range(80))
    right = sum(painted.get_at((box.right - 5, y)) for y in range(80))
    assert left > right


def test_a_picture_too_small_to_draw_is_refused():
    with pytest.raises(ValueError):
        model_icon.side_view(build_model("missile"), (0, 40))
