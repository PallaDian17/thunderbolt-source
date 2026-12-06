"""Each missile to choose from has its own 3D model, and the flame still starts at its nozzle."""
from __future__ import annotations

import pytest

from thunderbolt.data.missiles import MISSILES, missile_type
from thunderbolt.render.models import MATERIALS, MODEL_KEYS, build_model
from thunderbolt.scenes.play_view import NOZZLE_BEHIND_M


def _extent(key: str, axis: int) -> tuple[float, float]:
    values = [v[axis] for v in build_model(missile_type(key).model).vertices]
    return min(values), max(values)


@pytest.mark.parametrize("missile", MISSILES, ids=lambda m: m.key)
def test_every_missile_has_a_model_with_a_shine_of_its_own(missile):
    assert missile.model in MODEL_KEYS and missile.model in MATERIALS


@pytest.mark.parametrize("missile", MISSILES, ids=lambda m: m.key)
def test_the_nozzle_of_every_missile_is_where_the_flame_starts(missile):
    # Act
    tail, nose = _extent(missile.key, 2)

    # Assert: the nose points forward and nothing sticks out behind the nozzle
    assert tail == pytest.approx(-NOZZLE_BEHIND_M, abs=1e-6)
    assert nose > 0.8


def test_no_two_missiles_look_alike():
    shapes = {build_model(m.model).vertices for m in MISSILES}

    assert len(shapes) == len(MISSILES)


def test_the_long_range_missile_is_the_longest_and_has_the_widest_wings():
    for other in (m.key for m in MISSILES if m.key != "longbow"):
        assert _extent("longbow", 2)[1] > _extent(other, 2)[1], other
        assert _extent("longbow", 0)[1] > _extent(other, 0)[1], other


def test_the_old_missile_is_the_shortest_and_the_heavy_one_the_fattest_up_front():
    # Arrange: how thick each one is ahead of its middle
    def girth_up_front(key: str) -> float:
        return max(abs(v[1]) for v in build_model(missile_type(key).model).vertices if v[2] > 0.2)

    # Assert
    assert all(_extent("veteran", 2)[1] <= _extent(m.key, 2)[1] for m in MISSILES)
    assert all(girth_up_front("hammer") >= girth_up_front(m.key) for m in MISSILES)
