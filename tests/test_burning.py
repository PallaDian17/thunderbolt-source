"""A wreck burns after the hit: licks of flame at its base and a column of smoke that leans, widens and thins."""
from __future__ import annotations

import pytest

from thunderbolt.render import burning as bn

AT = (50.0, 0.0, 900.0)
SIZE_M = 6.0


def _fire(time: float = 2.0, strength: float = 1.0, size: float = SIZE_M, seed: int = 1):
    return bn.burning_puffs(AT, size, time, strength, seed)


def _flames(puffs):
    return [p for p in puffs if p.additive]


def _smoke(puffs):
    return [p for p in puffs if not p.additive]


def test_a_wreck_has_flames_at_its_base_and_smoke_above():
    # Arrange / Act
    puffs = _fire()

    # Assert
    flames, smoke = _flames(puffs), _smoke(puffs)
    assert flames and smoke
    assert max(p.y for p in flames) < AT[1] + SIZE_M * 1.6
    assert max(p.y for p in smoke) > AT[1] + SIZE_M * 2.5


def test_the_flames_show_against_bright_ground():
    # Arrange / Act / Assert
    assert all(p.cover > 0.5 for p in _flames(_fire()))


def test_the_flames_flicker():
    # Arrange / Act / Assert
    assert _flames(_fire(time=2.0)) != _flames(_fire(time=2.05))


def test_the_same_moment_always_looks_the_same():
    # Arrange / Act / Assert
    assert _fire(time=3.3) == _fire(time=3.3)


def test_the_smoke_widens_and_thins_as_it_climbs():
    # Arrange / Act
    smoke = sorted(_smoke(_fire()), key=lambda p: p.y)
    low, high = smoke[1], smoke[-1]

    # Assert
    assert high.radius > low.radius * 1.5
    assert high.alpha < low.alpha


def test_nothing_is_drawn_under_the_ground():
    # Arrange / Act / Assert
    for time in (0.0, 0.7, 1.9, 4.4):
        assert all(p.y >= AT[1] for p in _fire(time=time))


def test_smoke_is_drawn_before_the_flames():
    # Arrange / Act
    puffs = _fire()

    # Assert: the particles are not depth sorted, so the order is the layering
    first_flame = next(i for i, p in enumerate(puffs) if p.additive)
    assert all(p.additive for p in puffs[first_flame:])


def test_a_fire_that_has_not_caught_yet_draws_nothing():
    # Arrange / Act / Assert
    assert _fire(strength=0.0) == ()


def test_a_fire_catching_is_fainter_than_one_in_full_blaze():
    # Arrange / Act
    catching, blazing = _fire(strength=0.3), _fire(strength=1.0)

    # Assert
    assert sum(p.alpha for p in catching) < sum(p.alpha for p in blazing) * 0.5


def test_a_bigger_wreck_makes_a_bigger_fire():
    # Arrange / Act
    small, big = _fire(size=4.0), _fire(size=10.0)

    # Assert
    assert max(p.radius for p in big) > max(p.radius for p in small) * 2


def test_two_wrecks_do_not_burn_in_step():
    # Arrange / Act / Assert
    assert _fire(seed=1) != _fire(seed=2)


@pytest.mark.parametrize("size, strength, message", [(0.0, 1.0, "size"), (5.0, 1.5, "strength"), (5.0, -0.1, "strength")])
def test_a_fire_must_make_sense(size, strength, message):
    # Arrange / Act / Assert
    with pytest.raises(ValueError, match=message):
        bn.burning_puffs(AT, size, 1.0, strength)
