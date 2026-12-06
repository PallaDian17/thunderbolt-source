"""The play scene under fire: hits cost health, the HUD says what is coming, and the last hit ends the sortie."""
from __future__ import annotations

from dataclasses import replace

import pygame
import pytest

from thunderbolt import config
from thunderbolt.scenes import play_hud
from thunderbolt.scenes.play import PHASE_BOOM, PlayScene
from thunderbolt.ui import hud
from thunderbolt.world import hazards as hz
from thunderbolt.world import threats as th

DT = config.FIXED_DT
THREAT_LEVEL = 8


@pytest.fixture()
def scene(tmp_path, monkeypatch):
    monkeypatch.setenv("THUNDERBOLT_SAVE_DIR", str(tmp_path))
    from thunderbolt.app import App, AppOptions
    app = App(AppOptions(gpu="off"))
    play = PlayScene(app, THREAT_LEVEL)
    app.push(play)
    play._launch()
    for _ in range(int(1.5 / DT)):       # let the motor light and the missile settle
        play.update(DT)
    play.hazards = hz.HazardWorld()      # an empty sky: each test puts in what it is about
    return play


def _round_about_to_hit(scene) -> hz.Tracer:
    m = scene.missile
    return hz.Tracer(m.x, m.y, m.z + 3.0, 0.0, 0.0, -hz.TRACER_SPEED_M_S)


def _rocket(scene, seconds_out: float) -> th.Rocket:
    m = scene.missile
    return th.Rocket(m.x, m.y, m.z + seconds_out * (th.ROCKET_SPEED_M_S + m.vz), 0.0, 0.0, -th.ROCKET_SPEED_M_S)


def test_a_round_that_hits_costs_health_and_the_sortie_goes_on(scene):
    # Arrange
    before = scene.missile.health
    scene.hazards = replace(scene.hazards, tracers=(_round_about_to_hit(scene),))

    # Act
    scene.update(DT)
    scene.update(DT)

    # Assert: hurt, still flying, and the round that hit is gone
    assert scene.missile.health == pytest.approx(before - hz.DAMAGE["tracer"])
    assert scene.phase != PHASE_BOOM and scene.hit_kinds == ("tracer",)
    assert scene.hazards.tracers == ()
    assert scene.hurt > 0.0


def test_one_round_is_only_ever_one_hit(scene):
    # Arrange
    before = scene.missile.health
    scene.hazards = replace(scene.hazards, tracers=(_round_about_to_hit(scene),))

    # Act
    for _ in range(12):
        scene.update(DT)

    # Assert
    assert scene.missile.health == pytest.approx(before - hz.DAMAGE["tracer"])


def test_a_rocket_that_gets_through_to_a_damaged_missile_shoots_it_down(scene):
    # Arrange: less health left than a rocket takes
    scene.missile = replace(scene.missile, health=hz.DAMAGE["rocket"] - 10.0)
    scene.hazards = replace(scene.hazards, rockets=(_rocket(scene, 0.05),))

    # Act
    for _ in range(12):
        scene.update(DT)

    # Assert
    assert scene.phase == PHASE_BOOM and scene.missile_destroyed
    assert scene.hit_kinds[-1] == "rocket" and scene.missile.health == 0.0


def test_the_hud_shows_how_much_health_is_left(scene):
    # Arrange
    scene.missile = replace(scene.missile, health=scene.stats.health * 0.4)

    # Act
    data = play_hud.hud_data(scene)

    # Assert
    assert data.health_frac == pytest.approx(0.4)


@pytest.mark.parametrize("seconds_out, warning", [(th.BREAK_CUE_S * 2.5, "MISSILE"), (th.BREAK_CUE_S * 0.6, "BREAK")])
def test_the_hud_warns_of_a_rocket_and_then_says_when_to_break(scene, seconds_out, warning):
    # Arrange
    scene.hazards = replace(scene.hazards, rockets=(_rocket(scene, seconds_out),))

    # Act
    data = play_hud.hud_data(scene)

    # Assert: the warning, and a mark on the rocket that counts down to it
    assert warning in data.warnings
    assert len(data.threats) == 1 and data.threats[0].seconds == pytest.approx(seconds_out, abs=0.05)


def test_the_hud_says_when_a_launcher_is_locking_on_and_when_guns_are_in_range(scene):
    # Arrange: a nest just ahead, and a launcher that has the missile in its sights
    m = scene.missile
    nest = th.GunNest(hz.HazardSpec(kind="gun_nest", x=0.0, z=m.z + th.NEST_NEAR_M + 50.0))
    scene.hazards = replace(scene.hazards, nests=(nest,), locking=True)

    # Act
    data = play_hud.hud_data(scene)

    # Assert
    assert "LOCK" in data.warnings and "GUNS" in data.warnings


def test_with_nothing_shooting_there_is_nothing_to_warn_of(scene):
    # Arrange / Act
    data = play_hud.hud_data(scene)

    # Assert
    assert not {"LOCK", "MISSILE", "BREAK", "GUNS"} & set(data.warnings) and data.threats == ()


def test_the_hud_draws_the_hull_bar_the_hurt_flash_and_the_rocket_mark(scene):
    # Arrange
    scene.hazards = replace(scene.hazards, rockets=(_rocket(scene, th.BREAK_CUE_S * 0.6),))
    scene.missile = replace(scene.missile, health=scene.stats.health * 0.2)
    calm = play_hud.hud_data(scene)
    hurt = replace(calm, hurt=1.0)
    plain, flashed = (pygame.Surface((config.SCREEN_W, config.SCREEN_H), pygame.SRCALPHA) for _ in range(2))

    # Act
    hud.draw_hud(plain, calm)
    hud.draw_hud(flashed, hurt)

    # Assert: the edge of the screen goes red when hurt, and the mark is drawn on the rocket
    edge = (2, config.SCREEN_H // 2)
    assert flashed.get_at(edge).r > plain.get_at(edge).r + 60
    mark = calm.threats[0]
    box = pygame.Rect(0, 0, 60, 60)
    box.center = (int(mark.sx), int(mark.sy))
    assert any(plain.get_at((x, y)).a > 0 and plain.get_at((x, y)).r > 150
               for x in range(max(0, box.left), min(config.SCREEN_W, box.right))
               for y in range(max(0, box.top), min(config.SCREEN_H, box.bottom)))


def test_flak_already_paid_for_does_not_let_the_missile_through_a_wall(scene):
    # Arrange: still inside a burst it has just been hurt by, with a cliff dead ahead
    m = scene.missile
    burst = hz.Burst(m.x, m.y, m.z + 1.0, 10.0)
    wall = hz.HazardSpec(kind="wall", x=m.x, z=m.z + 2.0, width=60.0, height=m.y + 50.0)
    scene.hazards = replace(scene.hazards, bursts=(burst,), statics=(wall,))
    scene.flak_grace = 0.5

    # Act
    for _ in range(6):
        scene.update(DT)

    # Assert
    assert scene.phase == PHASE_BOOM and scene.hit_kinds == ("wall",)


def test_in_god_mode_nothing_can_bring_the_missile_down(tmp_path, monkeypatch):
    # Arrange
    monkeypatch.setenv("THUNDERBOLT_SAVE_DIR", str(tmp_path))
    from thunderbolt.app import App, AppOptions
    app = App(AppOptions(gpu="off", god_mode=True))
    play = PlayScene(app, THREAT_LEVEL)
    app.push(play)
    play._launch()

    # Act: a rocket, then a cliff
    play._on_hit("rocket", hz.DAMAGE["rocket"])
    play._on_hit("wall", float("inf"))

    # Assert
    assert play.phase != PHASE_BOOM and not play.missile_destroyed and play.missile.health > 0.0
