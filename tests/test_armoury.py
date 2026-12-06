"""The armoury screen: look through the missiles, carry one that is unlocked, be told how to earn the rest."""
from __future__ import annotations

import pygame
import pytest

from thunderbolt.data.missiles import MISSILES, STANDARD, missile_type
from thunderbolt.save import SaveState, load_save
from thunderbolt.scenes.armoury import ArmouryScene
from thunderbolt.scenes.briefing import BriefingScene
from thunderbolt.scenes.hangar import HangarScene

KEYS = [m.key for m in MISSILES]


def _press(scene, key: int) -> None:
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key))


@pytest.fixture()
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("THUNDERBOLT_SAVE_DIR", str(tmp_path))
    from thunderbolt.app import App, AppOptions
    return App(AppOptions(gpu="off"))


@pytest.fixture()
def armoury(app):
    scene = ArmouryScene(app)
    app.push(scene)
    return scene


def test_it_opens_on_the_missile_being_carried(app):
    # Arrange
    app.save = SaveState().with_missile("veteran")

    # Act
    scene = ArmouryScene(app)

    # Assert
    assert scene.selected.key == "veteran"


def test_left_and_right_go_through_every_missile_and_wrap_round(armoury):
    # Act
    seen = []
    for _ in KEYS:
        seen.append(armoury.selected.key)
        _press(armoury, pygame.K_RIGHT)

    # Assert
    assert seen == KEYS and armoury.selected.key == STANDARD
    _press(armoury, pygame.K_LEFT)
    assert armoury.selected.key == KEYS[-1]


def test_enter_carries_an_unlocked_missile_and_saves_the_choice(armoury):
    # Arrange
    _press(armoury, pygame.K_RIGHT)

    # Act
    _press(armoury, pygame.K_RETURN)

    # Assert
    assert armoury.app.save.missile == "veteran" and load_save().missile == "veteran"
    assert armoury.message_ok and "Bulldog" in armoury.message


def test_a_locked_missile_is_not_carried_and_the_screen_says_how_to_earn_it(armoury):
    # Arrange
    while armoury.selected.key != "arrow":
        _press(armoury, pygame.K_RIGHT)

    # Act
    _press(armoury, pygame.K_RETURN)

    # Assert
    assert armoury.app.save.missile == STANDARD
    assert not armoury.message_ok and f"sortie {missile_type('arrow').unlock_after}" in armoury.message


def test_clearing_the_sortie_opens_the_missile(app):
    # Arrange
    gate = missile_type("longbow").unlock_after
    app.save, _ = SaveState().with_level_result(gate, 1500, 2)
    scene = ArmouryScene(app)
    while scene.selected.key != "longbow":
        _press(scene, pygame.K_RIGHT)

    # Act
    _press(scene, pygame.K_RETURN)

    # Assert
    assert app.save.missile == "longbow"


def test_escape_goes_back_to_the_screen_it_was_opened_from(app):
    # Arrange
    briefing = BriefingScene(app, 1)
    app.push(briefing)
    _press(briefing, pygame.K_m)
    assert isinstance(app.scene, ArmouryScene)

    # Act
    _press(app.scene, pygame.K_ESCAPE)

    # Assert
    assert app.scene is briefing


def test_the_briefing_shows_what_the_chosen_missile_can_do(app):
    # Arrange
    briefing = BriefingScene(app, 1)
    app.push(briefing)
    before = briefing.stats

    # Act: pick the old missile in the armoury and come back
    _press(briefing, pygame.K_m)
    _press(app.scene, pygame.K_RIGHT)
    _press(app.scene, pygame.K_RETURN)
    _press(app.scene, pygame.K_ESCAPE)

    # Assert
    assert briefing.stats.health > before.health and briefing.stats.speed < before.speed


def test_the_hangar_opens_the_armoury_too(app):
    # Arrange
    hangar = HangarScene(app)
    app.push(hangar)

    # Act
    _press(hangar, pygame.K_m)

    # Assert
    assert isinstance(app.scene, ArmouryScene)


@pytest.mark.parametrize("key", KEYS)
def test_every_card_draws_locked_or_not(armoury, key):
    # Arrange
    while armoury.selected.key != key:
        _press(armoury, pygame.K_RIGHT)
    _press(armoury, pygame.K_RETURN)
    armoury.update(0.5)

    # Act / Assert: nothing raises
    armoury.draw(armoury.app.canvas)
