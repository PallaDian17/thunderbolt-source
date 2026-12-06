"""What the play view hands the GPU for an explosion."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from thunderbolt.render import blast as bl
from thunderbolt.scenes import play_view as pv

RADIUS_M = 18.0


def _scene(age: float = 0.4, phase: str = pv.PHASE_BOOM, burst: bl.Blast | None = None):
    burst = bl.Blast(10.0, 0.0, 700.0, RADIUS_M) if burst is None else burst
    return SimpleNamespace(phase=phase, burst=burst, blast_age=age, bomblets=())


def test_the_view_draws_the_blast_at_its_age():
    # Arrange
    scene = _scene(age=0.4)

    # Act
    rows = pv.blast_rows(scene)

    # Assert
    assert rows == [puff.row() for puff in bl.blast_puffs(scene.burst, 0.4)]
    assert len(rows) > 20


def test_there_is_no_blast_before_the_missile_goes_off():
    # Arrange / Act / Assert
    assert pv.blast_rows(SimpleNamespace(phase="flight", burst=None, blast_age=0.0)) == []


def test_a_strike_on_land_is_a_ground_burst_in_the_colour_of_that_ground():
    # Arrange / Act
    desert = pv.burst_at("desert", False, (0.0, 0.0, 500.0), RADIUS_M, air_burst=False, shot_down=False)
    winter = pv.burst_at("winter", False, (0.0, 0.0, 500.0), RADIUS_M, air_burst=False, shot_down=False)

    # Assert
    assert desert.kind == bl.GROUND and desert.radius == RADIUS_M
    assert min(winter.dust) > 0.85            # snow
    assert desert.dust[0] > desert.dust[2]    # sand


def test_a_strike_at_sea_throws_spray():
    # Arrange / Act
    burst = pv.burst_at("atlantic", True, (0.0, 0.0, 500.0), RADIUS_M, air_burst=False, shot_down=False)

    # Assert
    assert burst.kind == bl.WATER


def test_a_missile_shot_down_goes_off_in_the_air_as_a_smaller_burst():
    # Arrange / Act
    burst = pv.burst_at("atlantic", True, (0.0, 90.0, 500.0), RADIUS_M, air_burst=True, shot_down=True)

    # Assert
    assert burst.kind == bl.AIR
    assert burst.radius == pytest.approx(RADIUS_M * pv.SHOT_DOWN_BLAST_SCALE)


def test_an_unknown_theatre_still_gets_a_blast():
    # Arrange / Act
    burst = pv.burst_at("moon", False, (0.0, 0.0, 500.0), RADIUS_M, air_burst=False, shot_down=False)

    # Assert
    assert burst.dust == bl.DEFAULT_DUST


def test_two_strikes_in_different_places_look_different():
    # Arrange / Act
    here = pv.burst_at("desert", False, (0.0, 0.0, 500.0), RADIUS_M, air_burst=False, shot_down=False)
    there = pv.burst_at("desert", False, (40.0, 0.0, 620.0), RADIUS_M, air_burst=False, shot_down=False)

    # Assert
    assert here.seed != there.seed


# --- wrecks on fire ----------------------------------------------------------------------
def _wreck(kind: str = "depot", destroyed: bool = True, footprint: float = 7.0):
    return SimpleNamespace(kind=kind, destroyed=destroyed, footprint=footprint, x=10.0, z=700.0, dir_x=1.0)


def _aftermath(age: float, targets, phase: str = pv.PHASE_BOOM, water: bool = False):
    theme = SimpleNamespace(water=water, key="atlantic" if water else "desert")
    return SimpleNamespace(phase=phase, blast_age=age, time=12.0, targets=targets, theme=theme)


def test_a_wreck_is_burning_once_the_fireball_has_cleared():
    # Arrange / Act
    rows = pv.burning_rows(_aftermath(2.0, (_wreck(),)))

    # Assert: flames (light) and smoke
    assert any(row[pv.ROW_LIGHT] > 0.0 for row in rows) and any(row[pv.ROW_LIGHT] == 0.0 for row in rows)


def test_the_fire_catches_after_the_flash_not_with_it():
    # Arrange / Act
    at_once = pv.burning_rows(_aftermath(0.1, (_wreck(),)))
    catching = pv.burning_rows(_aftermath(0.9, (_wreck(),)))
    ablaze = pv.burning_rows(_aftermath(2.5, (_wreck(),)))

    # Assert
    total = lambda rows: sum(row[pv.ROW_ALPHA] for row in rows)   # noqa: E731
    assert at_once == []
    assert 0.0 < total(catching) < total(ablaze)


def test_only_what_was_hit_burns():
    # Arrange / Act / Assert
    assert pv.burning_rows(_aftermath(2.0, (_wreck(destroyed=False),))) == []


def test_every_wreck_burns():
    # Arrange / Act
    one = pv.burning_rows(_aftermath(2.0, (_wreck(),)))
    two = pv.burning_rows(_aftermath(2.0, (_wreck(), _wreck("truck", footprint=3.5))))

    # Assert
    assert len(two) == 2 * len(one)


def test_a_ship_burns_on_its_deck_not_under_the_sea():
    # Arrange / Act
    rows = pv.burning_rows(_aftermath(2.0, (_wreck("ship", footprint=14.0),)))

    # Assert
    assert min(row[1] for row in rows) >= pv.SHIP_FIRE_HEIGHT_M


def test_a_wreck_on_an_islet_burns_from_the_top_of_the_islet():
    # Arrange / Act
    on_land = pv.burning_rows(_aftermath(2.0, (_wreck(),)))
    at_sea = pv.burning_rows(_aftermath(2.0, (_wreck(),), water=True))

    # Assert: the same fire, lifted by the height of the land under it
    lift = pv.islet_top(10.0, 700.0)
    assert len(at_sea) == len(on_land)
    assert all(sea[1] == pytest.approx(land[1] + lift) for sea, land in zip(at_sea, on_land))


def test_a_burning_ship_is_not_lifted_onto_an_islet():
    # Arrange / Act
    harbour = pv.burning_rows(_aftermath(2.0, (_wreck("ship", footprint=14.0),)))
    open_sea = pv.burning_rows(_aftermath(2.0, (_wreck("ship", footprint=14.0),), water=True))

    # Assert
    assert [row[1] for row in open_sea] == [row[1] for row in harbour]


@pytest.mark.parametrize("kind", ["dam", "fuel_dump"])
def test_a_huge_target_does_not_burn_as_one_huge_flame(kind):
    # Arrange / Act
    rows = pv.burning_rows(_aftermath(2.0, (_wreck(kind, footprint=30.0),)))

    # Assert: no single flame is wider than the widest fire allowed
    flames = [row for row in rows if row[pv.ROW_LIGHT] > 0.0]
    assert 2.0 * max(row[pv.ROW_SIZE] for row in flames) < pv.WRECK_FIRE_MAX_M


def test_burning_fuel_makes_a_bigger_fire_than_a_building_the_same_size():
    # Arrange / Act
    shed = pv.burning_rows(_aftermath(2.0, (_wreck("depot", footprint=6.0),)))
    fuel = pv.burning_rows(_aftermath(2.0, (_wreck("fuel_dump", footprint=6.0),)))

    # Assert
    biggest = lambda rows: max(row[pv.ROW_SIZE] for row in rows if row[pv.ROW_LIGHT] > 0.0)   # noqa: E731
    assert biggest(fuel) > biggest(shed) * 1.3
