"""The rocket flame is a tapered plume fixed to the nozzle: hot and bright at the motor, cooler and thinner behind."""
from __future__ import annotations

import pytest

from thunderbolt.render import plume as pl

NOZZLE = (10.0, 50.0, 200.0)
BACKWARDS = (0.0, 0.0, -1.0)


def _behind(puff: pl.Puff) -> float:
    """Metres behind the nozzle, measured along the exhaust."""
    return sum((a - b) * d for a, b, d in zip((puff.x, puff.y, puff.z), NOZZLE, BACKWARDS))


def _flame(time: float = 1.0, afterburner: bool = False) -> tuple[pl.Puff, ...]:
    return pl.flame_puffs(NOZZLE, BACKWARDS, time, afterburner)


def test_the_flame_starts_at_the_nozzle_and_runs_backwards():
    # Arrange / Act
    flame = _flame()

    # Assert
    assert min(_behind(p) for p in flame) == pytest.approx(0.0, abs=0.3)
    assert all(_behind(p) >= -0.05 for p in flame)


def test_the_flame_is_no_longer_than_its_stated_length():
    # Arrange
    length = pl.flame_length(1.0, afterburner=False)

    # Act
    flame = _flame(1.0)

    # Assert
    assert max(_behind(p) for p in flame) <= length


def test_the_flame_tapers_to_a_point():
    # Arrange / Act
    flame = sorted(_flame(), key=_behind)

    # Assert
    widest = max(p.radius for p in flame)
    assert flame[-1].radius < widest * 0.5


def test_the_flame_is_white_hot_at_the_nozzle_and_red_at_the_tip():
    # Arrange / Act
    flame = sorted(_flame(), key=_behind)
    hot, cool = flame[0].colour, flame[-1].colour

    # Assert
    assert hot[2] > 0.6                       # nearly white: plenty of blue
    assert cool[0] > cool[1] * 2 > cool[2]    # deep red-orange


def test_the_flame_dims_towards_the_tip():
    # Arrange / Act
    flame = sorted(_flame(), key=_behind)

    # Assert
    assert flame[0].alpha > flame[len(flame) // 2].alpha > flame[-1].alpha


def test_the_flame_is_drawn_as_light_not_as_smoke():
    # Arrange / Act
    flame = _flame()

    # Assert
    assert all(p.additive for p in flame)


def test_the_afterburner_flame_is_longer():
    # Arrange / Act
    cruise = pl.flame_length(1.0, afterburner=False)
    boosted = pl.flame_length(1.0, afterburner=True)

    # Assert
    assert boosted > cruise * 1.4


def test_the_flame_flickers_but_never_far_from_its_usual_length():
    # Arrange
    times = [i * 0.013 for i in range(200)]

    # Act
    lengths = [pl.flame_length(t, afterburner=False) for t in times]

    # Assert
    assert max(lengths) > min(lengths)
    assert min(lengths) > pl.FLAME_LENGTH_M * 0.7 and max(lengths) < pl.FLAME_LENGTH_M * 1.3


def test_the_same_moment_always_gives_the_same_flame():
    # Arrange / Act
    first, second = _flame(2.5), _flame(2.5)

    # Assert
    assert first == second


def test_the_flame_follows_the_direction_the_exhaust_leaves_in():
    # Arrange
    sideways = (1.0, 0.0, 0.0)

    # Act
    flame = pl.flame_puffs(NOZZLE, sideways, 1.0, False)
    tip = max(flame, key=lambda p: p.x)

    # Assert
    assert tip.x - NOZZLE[0] > pl.FLAME_LENGTH_M * 0.5
    assert abs(tip.z - NOZZLE[2]) < 0.5


def test_a_flame_needs_a_direction():
    # Arrange / Act / Assert
    with pytest.raises(ValueError, match="direction"):
        pl.flame_puffs(NOZZLE, (0.0, 0.0, 0.0), 1.0, False)


def test_a_puff_packs_into_one_gpu_particle_row():
    # Arrange
    puff = pl.Puff(1.0, 2.0, 3.0, 0.5, (1.0, 0.5, 0.25), 0.8, 0.4, additive=True)

    # Act
    row = puff.row()

    # Assert
    assert row == [1.0, 2.0, 3.0, 0.5, 1.0, 0.5, 0.25, 0.8, 0.4, 1.0]


def test_the_flame_covers_some_of_what_is_behind_it():
    # Arrange / Act: light alone vanishes against bright sand or snow, so the flame also hides part of the ground
    flame = _flame()

    # Assert
    assert all(0.0 < p.cover <= 1.0 for p in flame)


def test_the_glow_around_the_tail_covers_nothing():
    # Arrange / Act
    glow = pl.glow_puff(NOZZLE, BACKWARDS, 1.0, False)

    # Assert
    assert glow.additive and glow.cover == 0.0


def test_a_covering_puff_carries_its_cover_in_the_last_float():
    # Arrange
    puff = pl.Puff(1.0, 2.0, 3.0, 0.5, (1.0, 0.5, 0.25), 0.8, 0.4, cover=0.5)

    # Act
    row = puff.row()

    # Assert
    assert row[-1] == pytest.approx(1.5)


def test_only_light_can_cover():
    # Arrange / Act / Assert: smoke already hides what is behind it by its alpha
    with pytest.raises(ValueError, match="cover"):
        pl.Puff(1.0, 2.0, 3.0, 0.5, (1.0, 0.5, 0.25), 0.8, 0.4, additive=False, cover=0.5)


@pytest.mark.parametrize("backwards", [(0.0, -1.0, 0.0), (0.0, 1.0, 0.0), (0.6, -0.7, 0.4), (1.0, 0.0, 0.0)])
def test_the_flame_holds_its_shape_whichever_way_it_points(backwards):
    # Arrange
    norm = sum(c * c for c in backwards) ** 0.5
    axis = tuple(c / norm for c in backwards)

    # Act
    flame = pl.flame_puffs(NOZZLE, backwards, 1.0, False)

    # Assert: each puff is behind the nozzle and no further off the axis than the flame wanders
    for puff in flame:
        offset = [a - b for a, b in zip((puff.x, puff.y, puff.z), NOZZLE)]
        along = sum(o * a for o, a in zip(offset, axis))
        aside = max(0.0, sum(o * o for o in offset) - along * along) ** 0.5
        assert 0.0 <= along <= pl.flame_length(1.0, False)
        assert aside <= pl.WANDER_M * 2 ** 0.5 + 1e-6
