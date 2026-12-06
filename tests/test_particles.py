"""Exhaust left behind the missile: a flame for the 2D renderer, and smoke that only shows once it has cooled."""
from __future__ import annotations

import random

from thunderbolt.render import particles as fx
from thunderbolt.scenes import play_view as pv


def _trail(afterburner: bool = False) -> tuple[fx.Particle, ...]:
    return fx.spawn_trail(0.0, 50.0, 100.0, random.Random(1), afterburner, carry=(0.0, 0.0, 90.0))


def test_the_trail_leaves_smoke_and_a_flame_puff():
    # Arrange / Act
    kinds = {p.kind for p in _trail()}

    # Assert
    assert kinds == {fx.KIND_TRAIL, fx.KIND_FLAME}


def test_the_gpu_renderer_does_not_draw_flame_puffs_because_it_draws_a_plume():
    # Arrange
    flame = next(p for p in _trail() if p.kind == fx.KIND_FLAME)

    # Act
    row = pv.particle_row(flame)

    # Assert
    assert row is None


def test_exhaust_smoke_is_invisible_while_it_is_still_hot_gas():
    # Arrange
    newborn = next(p for p in _trail() if p.kind == fx.KIND_TRAIL)

    # Act
    row = pv.particle_row(newborn)

    # Assert
    assert row[pv.ROW_ALPHA] == 0.0


def test_exhaust_smoke_shows_once_it_has_cooled_and_fades_out_at_the_end():
    # Arrange
    newborn = next(p for p in _trail() if p.kind == fx.KIND_TRAIL)
    cooled = fx.step_particles((newborn,), newborn.ttl * 0.4)[0]
    dying = fx.step_particles((newborn,), newborn.ttl * 0.98)[0]

    # Act
    cooled_alpha = pv.particle_row(cooled)[pv.ROW_ALPHA]
    dying_alpha = pv.particle_row(dying)[pv.ROW_ALPHA]

    # Assert
    assert cooled_alpha > 0.15
    assert dying_alpha < cooled_alpha * 0.2


def test_exhaust_smoke_spreads_as_it_ages():
    # Arrange
    newborn = next(p for p in _trail() if p.kind == fx.KIND_TRAIL)
    old = fx.step_particles((newborn,), newborn.ttl * 0.8)[0]

    # Act
    young_size, old_size = pv.particle_row(newborn)[pv.ROW_SIZE], pv.particle_row(old)[pv.ROW_SIZE]

    # Assert
    assert old_size > young_size * 2.5


def test_explosion_smoke_is_visible_from_the_start():
    # Arrange
    smoke = fx.Particle(0.0, 1.0, 0.0, 0.0, 0.0, 0.0, ttl=2.0, kind=fx.KIND_SMOKE, size=1.0)

    # Act
    row = pv.particle_row(smoke)

    # Assert
    assert row[pv.ROW_ALPHA] > 0.3


def test_a_trail_without_a_flame_puff_is_smoke_only():
    # Arrange / Act: the GPU renderer draws a plume, so a flame puff would only take a slot from real particles
    trail = fx.spawn_trail(0.0, 50.0, 100.0, random.Random(1), False, carry=(0.0, 0.0, 90.0), with_flame=False)

    # Assert
    assert [p.kind for p in trail] == [fx.KIND_TRAIL]


def test_leaving_the_flame_puff_out_does_not_change_the_dice():
    # Arrange: both renderers must fly the same sortie from the same seed
    with_puff, without_puff = random.Random(7), random.Random(7)

    # Act
    fx.spawn_trail(0.0, 50.0, 100.0, with_puff, False, carry=(0.0, 0.0, 90.0), with_flame=True)
    fx.spawn_trail(0.0, 50.0, 100.0, without_puff, False, carry=(0.0, 0.0, 90.0), with_flame=False)

    # Assert
    assert with_puff.random() == without_puff.random()


def _explosion(fireball: bool, water: bool = False, seed: int = 5) -> tuple[fx.Particle, ...]:
    return fx.spawn_explosion(0.0, 0.0, 100.0, 20.0, random.Random(seed), water=water, fireball=fireball)


def test_an_explosion_drawn_by_the_gpu_keeps_only_what_is_thrown():
    # Arrange / Act: the fireball and its smoke are drawn as a cloud (render/blast.py), not as particles
    kinds = {p.kind for p in _explosion(fireball=False)}

    # Assert
    assert kinds == {fx.KIND_DEBRIS, fx.KIND_SPARK}


def test_a_hit_on_water_still_throws_spray():
    # Arrange / Act
    kinds = {p.kind for p in _explosion(fireball=False, water=True)}

    # Assert
    assert kinds == {fx.KIND_SPRAY}


def test_the_2d_renderer_still_gets_fire_and_smoke_particles():
    # Arrange / Act
    kinds = {p.kind for p in _explosion(fireball=True)}

    # Assert
    assert {fx.KIND_FIRE, fx.KIND_SMOKE} <= kinds


def test_leaving_the_fireball_out_does_not_change_the_dice():
    # Arrange
    with_fire, without_fire = random.Random(9), random.Random(9)

    # Act
    fx.spawn_explosion(0.0, 0.0, 100.0, 20.0, with_fire, fireball=True)
    fx.spawn_explosion(0.0, 0.0, 100.0, 20.0, without_fire, fireball=False)

    # Assert
    assert with_fire.random() == without_fire.random()


def test_debris_is_chunks_not_clouds():
    # Arrange / Act
    thrown = _explosion(fireball=True)
    debris = [p.size for p in thrown if p.kind == fx.KIND_DEBRIS]
    smoke = [p.size for p in thrown if p.kind == fx.KIND_SMOKE]

    # Assert
    assert max(debris) < min(smoke)
