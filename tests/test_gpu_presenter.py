"""The window presenter must treat a hidden window as a skipped frame, not a blocking retry loop."""
from __future__ import annotations

import time

import pygame
import pytest

wgpu = pytest.importorskip("wgpu")

from thunderbolt.gpu import pacing  # noqa: E402
from thunderbolt.gpu import presenter as pr  # noqa: E402


class _FakeContext:
    def __init__(self, results: list) -> None:
        self.results = results
        self.calls = 0

    def get_current_texture(self):
        self.calls += 1
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


def _presenter(results: list) -> pr.GpuPresenter:
    presenter = object.__new__(pr.GpuPresenter)   # skip __init__: no window or GPU needed here
    presenter.ctx = _FakeContext(results)
    presenter._occluded = False
    return presenter


def test_acquire_returns_the_texture_when_the_window_is_visible():
    # Arrange
    texture = object()
    presenter = _presenter([texture])

    # Act
    acquired = presenter._acquire()

    # Assert
    assert acquired is texture
    assert presenter._occluded is False


def test_acquire_skips_the_frame_without_retrying_when_the_window_is_occluded():
    # Arrange
    presenter = _presenter([wgpu.DrawCancelled("Occluded")])

    # Act
    started = time.perf_counter()
    acquired = presenter._acquire()
    elapsed = time.perf_counter() - started

    # Assert
    assert acquired is None
    assert presenter.ctx.calls == 1
    assert presenter._occluded is True
    assert elapsed < 0.2


def test_acquire_recovers_once_the_window_is_visible_again():
    # Arrange
    texture = object()
    presenter = _presenter([wgpu.DrawCancelled("Occluded"), texture])

    # Act
    first = presenter._acquire()
    second = presenter._acquire()

    # Assert
    assert first is None
    assert second is texture
    assert presenter._occluded is False


def test_a_window_within_the_line_budget_is_drawn_at_its_own_size():
    # Arrange
    width, height = 1280, 720

    # Act
    size = pr.render_size(width, height)

    # Assert
    assert size == (1280, 720)


def test_a_retina_window_is_drawn_at_the_line_budget_in_the_same_shape():
    # Arrange
    width, height = 2560, 1440

    # Act
    size = pr.render_size(width, height, max_height=1080)

    # Assert
    assert size == (1920, 1080)


def test_render_size_rejects_an_empty_window():
    # Arrange
    width, height = 0, 720

    # Act / Assert
    with pytest.raises(ValueError, match="positive"):
        pr.render_size(width, height)


def _paced_presenter(sizes: list) -> pr.GpuPresenter:
    presenter = object.__new__(pr.GpuPresenter)   # skip __init__: no window or GPU needed here
    presenter._occluded = False
    presenter._pixels = (2560, 1440)
    presenter.pacer = pacing.Pacer()
    presenter._last_world_present = None

    class _Renderer:
        def resize(self, width: int, height: int) -> None:
            sizes.append((width, height))

    presenter.renderer = _Renderer()
    return presenter


def test_world_frames_that_keep_arriving_late_lower_the_resolution(monkeypatch):
    # Arrange
    sizes: list = []
    presenter = _paced_presenter(sizes)
    late_frame_s = 2.0 / 60.0
    ticks = iter(i * late_frame_s for i in range(pacing.WINDOW_FRAMES + 2))
    monkeypatch.setattr(pr.time, "perf_counter", lambda: next(ticks))

    # Act
    for _ in range(pacing.WINDOW_FRAMES + 1):
        presenter._pace(world_drawn=True)

    # Assert
    assert sizes[0] == pr.render_size(2560, 1440, pacing.LINE_STEPS[0])
    assert sizes[-1] == pr.render_size(2560, 1440, pacing.LINE_STEPS[1])


def test_menu_frames_are_not_judged(monkeypatch):
    # Arrange
    sizes: list = []
    presenter = _paced_presenter(sizes)
    ticks = iter(float(i) for i in range(10))     # a whole second between frames
    monkeypatch.setattr(pr.time, "perf_counter", lambda: next(ticks))

    # Act
    for _ in range(5):
        presenter._pace(world_drawn=False)

    # Assert
    assert sizes == []
    assert presenter.pacer == pacing.Pacer()


def test_a_pacer_step_the_window_cannot_show_is_never_tried(monkeypatch):
    # Arrange: a window only 720 pixels tall, where 900 and 760 lines would be the same picture
    sizes: list = []
    presenter = _paced_presenter(sizes)
    presenter._pixels = (1280, 720)
    presenter.pacer = pacing.Pacer(steps=pacing.steps_for(720))
    late_frame_s = 2.0 / 60.0
    ticks = iter(i * late_frame_s for i in range(pacing.WINDOW_FRAMES + 2))
    monkeypatch.setattr(pr.time, "perf_counter", lambda: next(ticks))

    # Act
    for _ in range(pacing.WINDOW_FRAMES + 1):
        presenter._pace(world_drawn=True)

    # Assert
    assert sizes[0] == (1280, 720)
    assert sizes[-1] == pr.render_size(1280, 720, 640)


# --- the browser presenter ------------------------------------------------------------------------
def test_in_a_browser_any_failure_to_build_the_renderer_falls_back_to_the_2d_view(monkeypatch, caplog):
    # Arrange: the browser raises its own kind of error, which is none of the ones a desktop raises
    from thunderbolt.gpu import api, web_presenter

    class BrowserError(Exception):
        pass

    def refuse():
        raise BrowserError("GPUPipelineError: shader rejected")

    monkeypatch.setattr(api, "IN_BROWSER", True)
    monkeypatch.setattr(web_presenter, "create_web_presenter", refuse)

    # Act
    with caplog.at_level("WARNING"):
        presenter = pr.create_presenter("auto", (1280, 720))

    # Assert
    assert presenter is None
    assert "shader rejected" in caplog.text


class _UploadsSeen:
    def __init__(self) -> None:
        self.sent: list = []

    def upload_ui(self, pixels) -> None:
        self.sent.append(pixels)


def _web_presenter(raw_format):
    from thunderbolt.gpu.web_presenter import WebPresenter
    presenter = object.__new__(WebPresenter)      # skip __init__: no page or GPU needed here
    presenter._raw_ui = raw_format
    presenter.renderer = _UploadsSeen()
    return presenter


def test_the_browser_presenter_sends_the_huds_own_memory_when_its_layout_matches_the_texture():
    # Arrange
    from thunderbolt.gpu.web_presenter import raw_ui_format
    ui = pygame.Surface((64, 36), pygame.SRCALPHA)
    ui.fill((200, 40, 90, 128))
    presenter = _web_presenter(raw_ui_format(ui.get_masks()))

    # Act
    presenter._upload_ui(ui)

    # Assert: the surface's bytes as they stand, not a converted copy
    (sent,) = presenter.renderer.sent
    assert bytes(memoryview(sent)) == ui.get_buffer().raw


@pytest.mark.parametrize("raw_format", [None, "some-other-layout"])
def test_the_browser_presenter_converts_a_hud_whose_layout_does_not_match(raw_format):
    # Arrange
    ui = pygame.Surface((64, 36), pygame.SRCALPHA)
    ui.fill((200, 40, 90, 128))
    presenter = _web_presenter(raw_format)

    # Act
    presenter._upload_ui(ui)

    # Assert
    (sent,) = presenter.renderer.sent
    assert bytes(memoryview(sent)) == pygame.image.tobytes(ui, "RGBA")
