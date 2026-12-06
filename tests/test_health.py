"""The missile's health: every hit costs some, and it is lost when none is left."""
from __future__ import annotations

import pytest

from thunderbolt.config import BASE_STATS
from thunderbolt.data.upgrades import compute_stats
from thunderbolt.world import missile as ms


def test_a_missile_is_released_in_full_health():
    # Arrange / Act
    state = ms.release(0.0, 0.0, BASE_STATS)

    # Assert
    assert state.health == BASE_STATS.health == 100.0


def test_a_hit_costs_health_and_the_missile_flies_on():
    # Arrange
    state = ms.release(0.0, 0.0, BASE_STATS)

    # Act
    hurt, destroyed = ms.take_hit(state, 30.0)

    # Assert
    assert hurt.health == pytest.approx(70.0) and not destroyed and hurt.hits_taken == 1
    assert state.health == 100.0                    # the state passed in is left as it was


def test_the_hit_that_takes_the_last_of_its_health_destroys_it():
    # Arrange
    state, _ = ms.take_hit(ms.release(0.0, 0.0, BASE_STATS), 70.0)

    # Act
    wreck, destroyed = ms.take_hit(state, 45.0)

    # Assert: health never goes below nothing
    assert destroyed and wreck.health == 0.0 and wreck.hits_taken == 2


def test_a_hit_cannot_heal():
    with pytest.raises(ValueError, match="damage"):
        ms.take_hit(ms.release(0.0, 0.0, BASE_STATS), -5.0)


def test_a_thicker_casing_is_more_health():
    # Arrange / Act
    plain, thick = compute_stats({}), compute_stats({"casing": 2})

    # Assert
    assert thick.health == pytest.approx(plain.health + 100.0)
    assert ms.release(0.0, 0.0, thick).health == thick.health
