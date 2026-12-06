"""The warhead going off: a flash, a fireball that cools into rising smoke, and dust or spray thrown out along the surface."""
from __future__ import annotations

import math

import pytest

from thunderbolt.render import blast as bl

RADIUS_M = 20.0
GROUND = bl.Blast(100.0, 0.0, 800.0, RADIUS_M, bl.GROUND, seed=3)
AIR = bl.Blast(100.0, 150.0, 800.0, RADIUS_M, bl.AIR, seed=3)
WATER = bl.Blast(100.0, 0.0, 800.0, RADIUS_M, bl.WATER, seed=3)


def _reach(puffs, blast=GROUND) -> float:
    """How far the furthest puff centre is from the point of detonation."""
    return max(math.dist((p.x, p.y, p.z), (blast.x, blast.y, blast.z)) for p in puffs)


def _mean_height(puffs) -> float:
    return sum(p.y for p in puffs) / len(puffs)


def _total_alpha(puffs) -> float:
    return sum(p.alpha for p in puffs)


def test_there_is_nothing_before_the_warhead_goes_off():
    # Arrange / Act / Assert
    assert bl.blast_puffs(GROUND, -0.1) == ()


def test_the_blast_has_cleared_when_its_life_is_over():
    # Arrange / Act / Assert
    assert bl.blast_puffs(GROUND, bl.BLAST_LIFE_S + 0.1) == ()


def test_it_starts_with_a_flash_bigger_than_the_blast():
    # Arrange / Act
    flash = bl.flash_puffs(GROUND, 0.02)

    # Assert
    brightest = max(flash, key=lambda p: p.alpha)
    assert brightest.additive and brightest.radius > RADIUS_M
    assert brightest.alpha > 0.6


def test_the_flash_is_over_in_a_blink():
    # Arrange / Act
    early, late = bl.flash_puffs(GROUND, 0.02), bl.flash_puffs(GROUND, bl.FLASH_S + 0.05)

    # Assert: what is left is only the dim light the fire throws around it
    assert _total_alpha(late) < _total_alpha(early) * 0.4


def test_the_fireball_bursts_outwards():
    # Arrange / Act
    newborn, grown = bl.fire_puffs(GROUND, 0.02), bl.fire_puffs(GROUND, 0.35)

    # Assert
    assert _reach(grown) > _reach(newborn) * 2.5
    assert RADIUS_M * 0.5 < _reach(grown) < RADIUS_M * 1.5


def test_the_fire_is_light_that_hides_what_is_behind_it():
    # Arrange / Act
    fire = bl.fire_puffs(GROUND, 0.2)

    # Assert: otherwise it would wash out against sand and snow
    assert fire and all(p.additive and p.cover > 0.5 for p in fire)


def test_the_fire_cools_from_yellow_white_to_red():
    # Arrange / Act
    hot, cooling = bl.fire_puffs(GROUND, 0.05), bl.fire_puffs(GROUND, 0.8)

    # Assert
    green = lambda puffs: sum(p.colour[1] for p in puffs) / len(puffs)   # noqa: E731
    assert green(hot) > 0.75
    assert green(cooling) < green(hot) - 0.25
    assert all(p.colour[0] >= p.colour[1] >= p.colour[2] for p in hot + cooling)


def test_the_fire_burns_out():
    # Arrange / Act / Assert
    assert bl.fire_puffs(GROUND, bl.FIRE_S + 0.01) == ()


def test_smoke_takes_over_as_the_fire_dies():
    # Arrange / Act
    at_birth, later = bl.smoke_puffs(GROUND, 0.02), bl.smoke_puffs(GROUND, 1.0)

    # Assert
    assert _total_alpha(at_birth) < 0.05
    assert _total_alpha(later) > 3.0
    assert all(not p.additive for p in later)
    assert all(max(p.colour) < 0.5 for p in later)     # sooty, not white


def test_the_smoke_rises_and_spreads():
    # Arrange / Act
    young, old = bl.smoke_puffs(GROUND, 1.0), bl.smoke_puffs(GROUND, 3.0)

    # Assert
    assert _mean_height(old) > _mean_height(young) + RADIUS_M * 0.15
    assert sum(p.radius for p in old) > sum(p.radius for p in young) * 1.15


def test_the_smoke_thins_out():
    # Arrange / Act
    thick, thin = bl.smoke_puffs(GROUND, 1.5), bl.smoke_puffs(GROUND, bl.BLAST_LIFE_S - 0.5)

    # Assert
    assert _total_alpha(thin) < _total_alpha(thick) * 0.3


def test_a_ground_burst_throws_a_ring_of_dust_along_the_ground():
    # Arrange / Act
    early, later = bl.surface_puffs(GROUND, 0.1), bl.surface_puffs(GROUND, 0.8)

    # Assert
    flat = lambda p: math.hypot(p.x - GROUND.x, p.z - GROUND.z)   # noqa: E731
    assert min(flat(p) for p in later) > min(flat(p) for p in early)
    assert max(flat(p) for p in later) > RADIUS_M * 1.3
    assert all(p.y < RADIUS_M * 0.5 and not p.additive for p in later)


def test_the_dust_takes_the_colour_of_the_ground():
    # Arrange
    snow = bl.Blast(0.0, 0.0, 0.0, RADIUS_M, bl.GROUND, dust=(0.9, 0.92, 0.95))

    # Act
    dust = bl.surface_puffs(snow, 0.5)

    # Assert
    assert all(p.colour == (0.9, 0.92, 0.95) for p in dust)


def test_nothing_of_a_ground_burst_is_under_the_ground():
    # Arrange / Act
    for age in (0.02, 0.2, 0.6, 1.5, 3.0):
        puffs = bl.blast_puffs(GROUND, age)

        # Assert
        assert all(p.y >= GROUND.y for p in puffs)


def test_an_air_burst_is_a_ball_with_no_dust():
    # Arrange / Act
    fire = bl.fire_puffs(AIR, 0.3)

    # Assert
    assert bl.surface_puffs(AIR, 0.5) == ()
    assert any(p.y < AIR.y - 1.0 for p in fire) and any(p.y > AIR.y + 1.0 for p in fire)


def test_a_hit_on_water_throws_up_a_pale_column_of_spray():
    # Arrange / Act
    spray = bl.surface_puffs(WATER, 0.6)

    # Assert
    assert max(p.y for p in spray) > RADIUS_M * 0.8
    assert all(min(p.colour) > 0.8 for p in spray)


def test_the_same_blast_always_looks_the_same_at_the_same_moment():
    # Arrange / Act / Assert
    assert bl.blast_puffs(GROUND, 0.4) == bl.blast_puffs(GROUND, 0.4)


def test_two_blasts_do_not_look_alike():
    # Arrange
    other = bl.Blast(GROUND.x, GROUND.y, GROUND.z, RADIUS_M, bl.GROUND, seed=4)

    # Act / Assert
    assert bl.fire_puffs(GROUND, 0.4) != bl.fire_puffs(other, 0.4)


def test_a_bigger_warhead_makes_a_bigger_fireball():
    # Arrange
    big = bl.Blast(GROUND.x, GROUND.y, GROUND.z, RADIUS_M * 2, bl.GROUND, seed=3)

    # Act / Assert
    assert _reach(bl.fire_puffs(big, 0.4), big) > _reach(bl.fire_puffs(GROUND, 0.4)) * 1.8


def test_the_whole_blast_is_drawn_smoke_first_and_light_last():
    # Arrange / Act
    puffs = bl.blast_puffs(GROUND, 0.5)

    # Assert: the particles are not depth sorted, so the order is the layering
    first_light = next(i for i, p in enumerate(puffs) if p.additive)
    assert all(p.additive for p in puffs[first_light:])


@pytest.mark.parametrize("radius, kind, message", [(0.0, "ground", "radius"), (-5.0, "ground", "radius"),
                                                    (10.0, "lava", "kind")])
def test_a_blast_must_make_sense(radius, kind, message):
    # Arrange / Act / Assert
    with pytest.raises(ValueError, match=message):
        bl.Blast(0.0, 0.0, 0.0, radius, kind)


def test_a_low_air_burst_does_not_bury_its_cloud_in_the_ground():
    # Arrange: set off by hand a few metres up, so half the fireball would hang below the surface
    low = bl.Blast(0.0, 3.0, 0.0, 20.0, kind=bl.AIR, seed=5)

    # Act
    puffs = bl.fire_puffs(low, 0.4) + bl.smoke_puffs(low, 1.5)

    # Assert
    assert puffs and min(p.y for p in puffs) >= 0.0
