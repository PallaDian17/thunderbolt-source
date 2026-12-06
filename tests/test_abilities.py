"""Each missile has one ability on the action key: what it is, how often, and what it does."""
from __future__ import annotations

import math
from dataclasses import replace

import pygame
import pytest

from thunderbolt import config
from thunderbolt.config import BASE_STATS
from thunderbolt.data import abilities as data
from thunderbolt.data import missiles as mt
from thunderbolt.data.upgrades import BEST_WARHEAD
from thunderbolt.save import SaveState
from thunderbolt.scenes.play import PHASE_FLIGHT, PlayScene
from thunderbolt.world import abilities as ab
from thunderbolt.world import collision as col
from thunderbolt.world import hazards as hz
from thunderbolt.world import missile as ms
from thunderbolt.world import threats as th
from thunderbolt.world.level import HazardSpec, TargetSpec
from thunderbolt.world.targets import Target

DT = config.FIXED_DT


def _on(key: str) -> ab.AbilityState:
    """The ability just switched on."""
    return ab.trigger(ab.ready(data.ability(key)))


def _off(key: str) -> ab.AbilityState:
    return ab.ready(data.ability(key))


# --- what there is --------------------------------------------------------------------------------
def test_every_missile_has_an_ability_of_its_own():
    keys = [m.ability for m in mt.MISSILES]

    assert len(set(keys)) == len(mt.MISSILES)
    for key in keys:
        ability = data.ability(key)
        assert ability.name and ability.blurb and ability.charges >= 1 and ability.duration_s >= 0.0


def test_asking_for_an_ability_that_does_not_exist_is_an_error():
    with pytest.raises(ValueError, match="teleport"):
        data.ability("teleport")


# --- using it -------------------------------------------------------------------------------------
def test_an_ability_starts_with_all_its_uses_and_switched_off():
    state = _off(data.FLARES)

    assert state.charges == data.ability(data.FLARES).charges and not state.on


def test_using_an_ability_spends_one_use_and_it_runs_for_its_time():
    # Arrange
    flares = data.ability(data.FLARES)
    state = _on(data.FLARES)

    # Act
    half_way = ab.step(state, flares.duration_s / 2)
    over = ab.step(half_way, flares.duration_s)

    # Assert
    assert state.charges == flares.charges - 1 and state.on
    assert half_way.on and half_way.fraction_left == pytest.approx(0.5)
    assert not over.on and over.charges == flares.charges - 1


def test_using_it_again_while_it_is_running_wastes_nothing():
    state = _on(data.SPRINT)

    assert ab.trigger(state) == state


def test_with_no_uses_left_nothing_happens():
    # Arrange
    spent = _off(data.FLARES)
    for _ in range(data.ability(data.FLARES).charges):
        spent = ab.step(ab.trigger(spent), 60.0)

    # Act / Assert
    assert spent.charges == 0 and ab.trigger(spent) == spent


def test_an_ability_with_no_running_time_stays_armed_until_the_missile_goes_off():
    # Arrange
    fuse = _on(data.FUSE)

    # Act
    later = ab.step(fuse, 30.0)

    # Assert
    assert fuse.on and later.on and ab.trigger(later) == later


def test_time_cannot_run_backwards():
    with pytest.raises(ValueError):
        ab.step(_on(data.SPRINT), -0.1)


# --- sprint ---------------------------------------------------------------------------------------
def test_a_sprinting_missile_is_faster_and_turns_harder():
    arrow = mt.loadout_stats({}, "arrow")

    sprinting, cruising = ab.flight_stats(_on(data.SPRINT), arrow), ab.flight_stats(_off(data.SPRINT), arrow)

    assert sprinting.speed == pytest.approx(arrow.speed * ab.SPRINT_SPEED_MULT)
    assert sprinting.turn_rate > arrow.turn_rate and sprinting.climb_rate > arrow.climb_rate
    assert cruising == arrow


def test_another_missiles_ability_does_not_make_it_sprint():
    assert ab.flight_stats(_on(data.BRACE), BASE_STATS) == BASE_STATS


# --- wings ----------------------------------------------------------------------------------------
def test_with_its_wings_out_a_missile_flies_on_without_burning_fuel():
    # Arrange
    stats = mt.loadout_stats({}, "longbow")
    before = ms.MissileState(x=0.0, y=90.0, z=500.0, speed=stats.speed, fuel=10.0, phase=ms.PHASE_THRUST)
    after = ms.step(before, ms.StickInput(), stats, 0.0, DT)

    # Act
    soaring, burning = ab.after_step(_on(data.WINGS), before, after), ab.after_step(_off(data.WINGS), before, after)

    # Assert
    assert after.fuel < 10.0
    assert soaring.fuel == 10.0 and soaring.z == after.z
    assert burning == after


def test_wings_do_not_relight_a_motor_that_has_burnt_out():
    before = ms.MissileState(x=0.0, y=90.0, z=500.0, speed=120.0, fuel=0.001, phase=ms.PHASE_THRUST)
    after = ms.step(before, ms.StickInput(), BASE_STATS, 0.0, DT)

    assert after.phase == ms.PHASE_GLIDE and ab.after_step(_on(data.WINGS), before, after) == after


def test_with_its_wings_out_a_missile_glides_much_flatter():
    longbow = mt.loadout_stats({}, "longbow")

    assert ab.flight_stats(_on(data.WINGS), longbow).glide_ratio == pytest.approx(longbow.glide_ratio * ab.WINGS_GLIDE_MULT)


# --- brace ----------------------------------------------------------------------------------------
@pytest.mark.parametrize("damage, shrugged_off", [(14.0, True), (70.0, True), (math.inf, False)])
def test_a_braced_missile_shrugs_off_gunfire_and_rockets_but_not_a_wall(damage, shrugged_off):
    assert ab.absorbs(_on(data.BRACE), damage) is shrugged_off
    assert not ab.absorbs(_off(data.BRACE), damage)


# --- delay fuse -----------------------------------------------------------------------------------
def test_a_delay_fuse_cracks_one_tier_more_armour_and_hits_harder_in_a_smaller_space():
    hammer = mt.loadout_stats({}, "hammer")

    fused = ab.blast_stats(_on(data.FUSE), hammer, air_burst=False)

    assert fused.warhead == hammer.warhead + 1
    assert fused.damage == pytest.approx(hammer.damage * ab.FUSE_DAMAGE_MULT)
    assert fused.blast_radius == pytest.approx(hammer.blast_radius * ab.FUSE_RADIUS_MULT)


def test_a_delay_fuse_never_makes_a_warhead_better_than_the_best():
    best = replace(BASE_STATS, warhead=BEST_WARHEAD)

    assert ab.blast_stats(_on(data.FUSE), best, air_burst=False).warhead == BEST_WARHEAD


def test_a_delay_fuse_does_nothing_for_a_missile_set_off_in_the_air_or_not_armed():
    hammer = mt.loadout_stats({}, "hammer")

    assert ab.blast_stats(_on(data.FUSE), hammer, air_burst=True) == hammer
    assert ab.blast_stats(_off(data.FUSE), hammer, air_burst=False) == hammer


# --- stick of bomblets ----------------------------------------------------------------------------
def test_bomblets_dropped_as_a_stick_land_in_a_row_along_the_way_the_missile_is_heading():
    # Act
    straight = col.bomblet_offsets(6, 2.2, line_yaw=0.0)
    to_the_right = col.bomblet_offsets(6, 2.2, line_yaw=90.0)

    # Assert: evenly spaced either side of the main charge
    assert all(dx == pytest.approx(0.0, abs=1e-6) for dx, _ in straight)
    along = sorted(dz for _, dz in straight)
    steps = [b - a for a, b in zip(along, along[1:])]
    assert along[0] == pytest.approx(-along[-1]) and all(s == pytest.approx(steps[0]) for s in steps)
    assert all(dz == pytest.approx(0.0, abs=1e-6) for _, dz in to_the_right)


def test_only_an_armed_stick_says_which_way_to_lay_the_row():
    heading_right = ms.MissileState(x=0.0, y=40.0, z=500.0, yaw=20.0, speed=110.0)

    assert ab.stick_heading(_on(data.STICK), heading_right) == 20.0
    assert ab.stick_heading(_off(data.STICK), heading_right) is None
    assert ab.stick_heading(_on(data.FUSE), heading_right) is None


def test_a_stick_wrecks_a_column_on_a_road_that_a_ring_would_straddle():
    # Arrange: five trucks nose to tail down the run-in
    swarm = mt.loadout_stats({}, "swarm")
    column = tuple(Target(TargetSpec(kind="truck", x=0.0, z=z), 0.0, z, hp=50.0) for z in (962.0, 980.0, 1000.0, 1020.0, 1038.0))

    # Act
    ring = col.apply_cluster(column, 0.0, 1000.0, swarm.blast_radius, swarm)
    stick = col.apply_cluster(column, 0.0, 1000.0, swarm.blast_radius, swarm, line_yaw=0.0)

    # Assert
    assert len(stick.destroyed) == 5 > len(ring.destroyed)


# --- flares ---------------------------------------------------------------------------------------
def _head_on(seconds_out: float, m: ms.MissileState) -> th.Rocket:
    return th.Rocket(m.x, m.y, m.z + seconds_out * (th.ROCKET_SPEED_M_S + m.vz), 0.0, 0.0, -th.ROCKET_SPEED_M_S)


def _closest_pass(rocket: th.Rocket, m: ms.MissileState) -> float:
    closest = math.inf
    while rocket is not None:
        closest = min(closest, math.dist((rocket.x, rocket.y, rocket.z), (m.x, m.y, m.z)))
        m = replace(m, z=m.z + m.vz * DT)
        rocket = th.step_rocket(rocket, m, DT)
    return closest


@pytest.mark.parametrize("height", [80.0, 10.0])
def test_a_rocket_that_has_gone_for_a_flare_misses_a_missile_flying_straight_on(height):
    # Arrange
    m = ms.MissileState(x=0.0, y=height, z=600.0, speed=120.0, fuel=20.0, phase=ms.PHASE_THRUST)
    rocket = _head_on(0.8, m)

    # Act
    homing, fooled = _closest_pass(rocket, m), _closest_pass(th.decoyed(rocket, m), m)

    # Assert
    assert homing < th.ROCKET_FUSE_M < fooled


def test_flares_draw_off_every_rocket_in_the_air_and_break_a_launchers_lock():
    # Arrange: a launcher half way to firing, and a rocket already on its way
    m = ms.MissileState(x=0.0, y=80.0, z=600.0, speed=120.0, fuel=20.0, phase=ms.PHASE_THRUST)
    site = th.RocketSite(HazardSpec(kind="rocket_site", x=-40.0, z=1100.0), lock=0.5)
    world = hz.HazardWorld(sites=(site,), rockets=(_head_on(1.5, m),))

    # Act
    import random
    fooled = hz.step_world(world, m, DT, random.Random(1), decoy=True)
    as_usual = hz.step_world(world, m, DT, random.Random(1))

    # Assert
    assert all(r.veer != 0 for r in fooled.rockets) and fooled.sites[0].lock == 0.0 and not fooled.locking
    assert all(r.veer == 0 for r in as_usual.rockets) and as_usual.sites[0].lock > 0.5


def test_a_rocket_stays_fooled_after_the_flares_burn_out():
    import random
    m = ms.MissileState(x=0.0, y=80.0, z=600.0, speed=120.0, fuel=20.0, phase=ms.PHASE_THRUST)
    world = hz.step_world(hz.HazardWorld(rockets=(_head_on(1.5, m),)), m, DT, random.Random(1), decoy=True)

    later = hz.step_world(world, m, DT, random.Random(1))

    assert later.rockets[0].veer != 0


# --- in a sortie ----------------------------------------------------------------------------------
@pytest.fixture()
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("THUNDERBOLT_SAVE_DIR", str(tmp_path))
    from thunderbolt.app import App, AppOptions
    return App(AppOptions(gpu="off"))


def _flying(app, missile: str, level: int = 1) -> PlayScene:
    """A sortie with `missile`, released and with its motor lit."""
    cleared, _ = SaveState().with_level_result(max(1, mt.missile_type(missile).unlock_after), 1500, 2)
    app.save = cleared.with_missile(missile)
    scene = PlayScene(app, level)
    app.push(scene)
    scene._launch()
    while scene.missile.phase != ms.PHASE_THRUST:
        scene.update(DT)
    return scene


def _press_action(scene: PlayScene) -> None:
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_e))
    scene.handle_event(pygame.event.Event(pygame.KEYUP, key=pygame.K_e))


def test_the_action_key_uses_the_ability_of_the_missile_carried(app):
    scene = _flying(app, "standard")

    _press_action(scene)

    assert scene.ability.ability.key == data.FLARES and scene.ability.on
    assert scene.ability.charges == data.ability(data.FLARES).charges - 1


def test_the_action_key_does_nothing_while_the_missile_is_still_on_the_rack(app):
    scene = PlayScene(app, 1)
    app.push(scene)

    _press_action(scene)

    assert not scene.ability.on and scene.ability.charges == data.ability(data.FLARES).charges


def test_an_ability_runs_out_as_the_sortie_goes_on(app):
    scene = _flying(app, "standard")
    _press_action(scene)

    for _ in range(int(data.ability(data.FLARES).duration_s / DT) + 5):
        scene.update(DT)

    assert scene.phase == PHASE_FLIGHT and not scene.ability.on


def test_a_braced_bulldog_takes_a_burst_of_gunfire_without_a_scratch(app):
    # Arrange
    scene = _flying(app, "veteran")
    health = scene.missile.health
    _press_action(scene)

    # Act
    scene._on_hit("tracer", 14.0)
    scene._on_hit("rocket", 70.0)

    # Assert
    assert scene.missile.health == health and not scene.missile_destroyed


def test_a_sprinting_arrow_gets_well_above_its_cruising_speed(app):
    scene = _flying(app, "arrow")
    _press_action(scene)

    for _ in range(int(1.5 / DT)):
        scene.update(DT)

    assert scene.missile.speed > scene.stats.speed * 1.15


def test_a_longbow_with_its_wings_out_keeps_its_fuel(app):
    scene = _flying(app, "longbow")
    fuel = scene.missile.fuel
    _press_action(scene)

    for _ in range(int(2.0 / DT)):
        scene.update(DT)

    assert scene.missile.fuel == fuel


def _bunker(z: float, armour: int) -> Target:
    return Target(TargetSpec(kind="bunker", x=0.0, z=z, primary=True, armour=armour, hp=60.0), 0.0, z, hp=60.0)


def test_a_hammer_with_its_fuse_set_cracks_a_bunker_it_would_otherwise_only_scorch(app):
    # Arrange: armour the Hammer's own warhead cannot get through
    armour = mt.missile_type("hammer").base.warhead
    plain, fused = _flying(app, "hammer"), _flying(app, "hammer")
    plain.targets, fused.targets = (_bunker(900.0, armour),), (_bunker(900.0, armour),)
    _press_action(fused)

    # Act
    plain._detonate(0.0, 0.0, 900.0, air_burst=False)
    fused._detonate(0.0, 0.0, 900.0, air_burst=False)

    # Assert
    assert fused.targets[0].destroyed and not plain.targets[0].destroyed


def test_a_swarm_dropped_as_a_stick_bursts_in_a_row(app):
    # Arrange
    scene = _flying(app, "swarm")
    _press_action(scene)

    # Act
    scene._detonate(0.0, 0.0, 900.0, air_burst=False)

    # Assert: the missile was flying straight down the run-in, so the row lies along it
    assert len(scene.bomblets) == scene.stats.bomblets
    assert all(abs(b.x) < 1.0 for b in scene.bomblets) and len({round(b.z) for b in scene.bomblets}) == len(scene.bomblets)


def test_the_hud_shows_the_ability_its_uses_and_how_long_it_has_left(app):
    # Arrange
    scene = _flying(app, "standard")
    before = scene._hud_data().ability
    _press_action(scene)

    # Act
    during = scene._hud_data().ability

    # Assert
    flares = data.ability(data.FLARES)
    assert (before.name, before.charges, before.on) == (flares.name, flares.charges, False)
    assert (during.charges, during.on) == (flares.charges - 1, True) and 0.9 < during.fraction_left <= 1.0


def test_a_rocket_drawn_off_by_flares_is_no_longer_called_out_as_a_threat(app):
    # Arrange
    scene = _flying(app, "standard")
    scene.hazards = replace(scene.hazards, rockets=(_head_on(1.0, scene.missile),))
    assert "BREAK" in scene._hud_data().warnings

    # Act
    _press_action(scene)
    scene.update(DT)

    # Assert
    warnings = scene._hud_data().warnings
    assert "BREAK" not in warnings and "MISSILE" not in warnings


# --- from the review ------------------------------------------------------------------------------
def test_a_stick_laid_while_heading_right_runs_forward_and_to_the_right():
    # Act
    row = col.bomblet_offsets(6, 2.2, line_yaw=30.0)

    # Assert: every charge off the middle is on the line of flight, not its mirror image
    off_centre = [(dx, dz) for dx, dz in row if abs(dz) > 1e-6]
    assert off_centre and all(dx / dz == pytest.approx(math.tan(math.radians(30.0))) for dx, dz in off_centre)


def test_fuel_the_wings_saved_is_not_paid_for_in_the_fuel_bonus():
    # Arrange
    wings = _on(data.WINGS)

    # Act
    after_two_steps = ab.with_fuel_spared(ab.with_fuel_spared(wings, 0.5), 0.25)

    # Assert
    assert ab.scored_fuel(after_two_steps, 10.0) == pytest.approx(9.25)
    assert ab.scored_fuel(after_two_steps, 0.5) == 0.0
    assert ab.with_fuel_spared(wings, 0.0) is wings and ab.scored_fuel(wings, 10.0) == 10.0


def test_a_longbow_scores_no_more_fuel_for_having_had_its_wings_out(app):
    # Arrange
    plain, winged = _flying(app, "longbow"), _flying(app, "longbow")
    _press_action(winged)

    # Act
    for _ in range(int(2.0 / DT)):
        plain.update(DT)
        winged.update(DT)
    plain._detonate(0.0, 0.0, 900.0, air_burst=False)
    winged._detonate(0.0, 0.0, 900.0, air_burst=False)

    # Assert: it has more in the tank, and is scored as if it had burnt it
    assert winged.missile.fuel > plain.missile.fuel
    assert winged.facts.fuel_left == pytest.approx(plain.facts.fuel_left, abs=0.02)


def test_the_action_key_is_not_spent_while_the_missile_is_still_falling_from_the_rack(app):
    # Arrange
    scene = PlayScene(app, 1)
    app.push(scene)
    scene._launch()
    assert scene.missile.phase == ms.PHASE_FALLING

    # Act
    _press_action(scene)

    # Assert
    assert not scene.ability.on and scene.ability.charges == scene.ability.ability.charges


def test_both_action_keys_pressed_together_spend_one_use(app):
    # Arrange
    scene = _flying(app, "standard")

    # Act
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_e))
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))

    # Assert
    assert scene.ability.charges == data.ability(data.FLARES).charges - 1


def test_a_flak_burst_a_braced_missile_flew_through_is_still_one_hit_and_not_two(app):
    # Arrange
    scene = _flying(app, "veteran")
    health = scene.missile.health
    _press_action(scene)

    # Act
    scene._on_hit("flak", 60.0)

    # Assert: no harm done, and the same burst cannot hit again as the brace comes off
    assert scene.missile.health == health and scene.flak_grace > 0.0


def test_an_air_burst_on_the_space_bar_goes_off_as_usual_with_the_fuse_set(app):
    # Arrange
    scene = _flying(app, "hammer")
    _press_action(scene)

    # Act
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE))

    # Assert
    assert scene.ability.armed and scene.facts.blast_radius == scene.stats.blast_radius
