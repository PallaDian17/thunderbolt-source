"""Running in a browser: the page calls the game once a frame, and the save lives in the browser's storage."""
from __future__ import annotations

import json

import pygame
import pytest

from thunderbolt import web_main
from thunderbolt.app import App, AppOptions
from thunderbolt.save import SaveState, load_save, save_path, write_save


class FakeStorage:
    """Stands in for the browser's localStorage."""

    def __init__(self, items: dict | None = None) -> None:
        self.items = dict(items or {})

    def getItem(self, key: str):  # noqa: N802 - the browser's spelling
        return self.items.get(key)

    def setItem(self, key: str, value: str) -> None:  # noqa: N802
        self.items[key] = value


@pytest.fixture()
def save_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("THUNDERBOLT_SAVE_DIR", str(tmp_path))
    return tmp_path


@pytest.fixture()
def app(save_dir):
    return App(AppOptions(gpu="off", host_paced=True))


# --- one frame at a time --------------------------------------------------------------------------
def test_a_started_game_can_be_run_one_frame_at_a_time(app):
    # Arrange
    app.start()

    # Act
    kept_going = [app.step() for _ in range(3)]

    # Assert
    assert kept_going == [True, True, True] and app.scene is not None


def test_a_step_after_quitting_says_to_stop(app):
    app.start()
    app.quit()

    assert app.step() is False


def test_a_step_passes_key_presses_to_the_scene_on_top(app):
    # Arrange
    app.start()
    seen = []
    app.scene.handle_event = seen.append
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_DOWN))

    # Act
    app.step()

    # Assert
    assert [event.key for event in seen if event.type == pygame.KEYDOWN] == [pygame.K_DOWN]


def test_run_plays_until_the_game_is_quit(app, monkeypatch):
    # Arrange: quit on the third frame
    steps = []
    real_step = app.step

    def counted_step() -> bool:
        steps.append(1)
        if len(steps) == 3:
            app.quit()
        return real_step()

    monkeypatch.setattr(app, "step", counted_step)
    monkeypatch.setattr(pygame, "quit", lambda: None)

    # Act
    app.run()

    # Assert
    assert len(steps) == 3


# --- the save in the browser ----------------------------------------------------------------------
def test_a_save_kept_by_the_browser_is_there_when_the_game_starts(save_dir):
    # Arrange
    kept, _ = SaveState().with_level_result(1, 1500, 3)
    storage = FakeStorage({web_main.SAVE_KEY: json.dumps(kept.to_dict())})

    # Act
    web_main.restore_save(storage)

    # Assert
    assert load_save() == kept


def test_with_nothing_kept_the_game_starts_fresh(save_dir):
    web_main.restore_save(FakeStorage())

    assert not save_path().exists() and load_save() == SaveState()


def test_every_save_is_handed_to_the_browser_to_keep(save_dir):
    # Arrange
    storage = FakeStorage()
    played, _ = SaveState().with_level_result(2, 900, 2)
    write_save(played)

    # Act
    web_main.persist_save(storage)

    # Assert
    assert SaveState.from_dict(json.loads(storage.items[web_main.SAVE_KEY])) == played


def test_a_browser_that_refuses_to_keep_things_does_not_stop_the_game(save_dir, caplog):
    # Arrange: private windows can refuse storage
    class Refusing(FakeStorage):
        def setItem(self, key, value):  # noqa: N802
            raise RuntimeError("QuotaExceededError")

        def getItem(self, key):  # noqa: N802
            raise RuntimeError("SecurityError")

    write_save(SaveState())

    # Act
    web_main.restore_save(Refusing())
    web_main.persist_save(Refusing())

    # Assert
    assert "could not" in caplog.text.lower()


def test_the_web_game_keeps_its_save_in_the_browser_after_each_change(save_dir):
    # Arrange
    storage = FakeStorage()
    game = web_main.WebApp(AppOptions(gpu="off", host_paced=True), storage)
    played, _ = SaveState().with_level_result(1, 1200, 2)

    # Act
    game.update_save(played)

    # Assert
    assert SaveState.from_dict(json.loads(storage.items[web_main.SAVE_KEY])) == played


# --- options in the page address ------------------------------------------------------------------
def test_a_plain_address_starts_the_normal_game():
    assert web_main.options_from_query("") == AppOptions(host_paced=True)


def test_the_address_can_ask_for_the_frame_rate_a_level_and_the_2d_view():
    options = web_main.options_from_query("?fps&level=12&2d&god")

    assert options == AppOptions(start_level=12, god_mode=True, show_fps=True, gpu="off", host_paced=True)


@pytest.mark.parametrize("query", ["?level=0", "?level=101", "?level=soon", "?level="])
def test_a_level_that_does_not_exist_is_ignored(query):
    assert web_main.options_from_query(query).start_level is None


# --- from the review ------------------------------------------------------------------------------
class FakeElement:
    hidden = False


class FakeDocument:
    """Stands in for the page: one element per id, made when first asked for."""

    def __init__(self) -> None:
        self.elements: dict[str, FakeElement] = {}

    def getElementById(self, element_id: str) -> FakeElement:  # noqa: N802 - the browser's spelling
        return self.elements.setdefault(element_id, FakeElement())


def test_a_game_that_fell_back_to_the_2d_view_takes_the_world_canvas_out_of_its_way(app):
    # Arrange: the page got a GPU device and left its canvas on top, but the renderer could not be built
    document = FakeDocument()

    # Act
    web_main.uncover_2d_view(document, app)

    # Assert
    assert document.elements[web_main.WORLD_CANVAS_ID].hidden is True


def test_a_game_drawing_in_3d_leaves_the_world_canvas_showing(app):
    # Arrange
    document = FakeDocument()
    app.gpu = object()

    # Act
    web_main.uncover_2d_view(document, app)

    # Assert
    assert not document.elements
