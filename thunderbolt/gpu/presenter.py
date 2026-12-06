"""Owns the renderer plus the surface it presents to: the pygame window (Metal) or an offscreen texture."""
from __future__ import annotations

import logging
import time

import pygame

from thunderbolt import config
from thunderbolt.data.campaigns import Theme
from thunderbolt.gpu import api as wgpu
from thunderbolt.gpu.device import GpuUnavailable, create_canvas_context, request_device
from thunderbolt.gpu.frame import FrameData
from thunderbolt.gpu.landuse import build_landuse
from thunderbolt.gpu.lighting import terrain_palette
from thunderbolt.gpu.pacing import LINE_STEPS, Pacer, observe, steps_for
from thunderbolt.gpu.renderer import Renderer
from thunderbolt.gpu.scenery import build_scenery
from thunderbolt.gpu.targets import UI_FORMAT
from thunderbolt.gpu.terrain import build_terrain
from thunderbolt.render.models import build_atlas
from thunderbolt.world.level import Level

log = logging.getLogger(__name__)
OCCLUDED_FRAME_S = 1.0 / 60.0   # idle this long when the window is hidden, instead of spinning


def render_size(width: int, height: int, max_height: int = LINE_STEPS[0]) -> tuple[int, int]:
    """Resolution the world is drawn at for a window of this many pixels, keeping its shape.

    A Retina window has four times the pixels of its size in points, and the ground and lighting
    shaders are paid per pixel. Past `max_height` lines the picture is upscaled by the final pass
    instead, where the HUD is still laid over at full window resolution.
    """
    if width <= 0 or height <= 0:
        raise ValueError(f"window size must be positive, got {width}x{height}")
    if height <= max_height:
        return width, height
    return max(1, round(width * max_height / height)), max_height


class BasePresenter:
    def __init__(self, device: wgpu.GPUDevice, width: int, height: int, fmt: str,
                 ui_format: str = UI_FORMAT) -> None:
        self.device = device
        self.theme_key = "desert"
        self.renderer = Renderer(device, width, height, fmt, build_atlas(self.theme_key), ui_format=ui_format)
        self._level_id: int | None = None

    def load_level(self, theme: Theme, level: Level) -> None:
        """Build the level's world: model atlas, terrain, painted land cover and scenery (once per level)."""
        if self._level_id == level.id:
            return
        if theme.key != self.theme_key:
            self.theme_key = theme.key
            self.renderer.set_atlas(build_atlas(theme.key))
        land = build_landuse(level, theme.key, seed=level.id)
        self.renderer.set_terrain(build_terrain(theme.key, level.half_width, level.length, seed=level.id),
                                  terrain_palette(theme, level, land), land)
        self.renderer.set_scenery(build_scenery(level, theme.key, land, seed=level.id))
        self._level_id = level.id

    def _upload_ui(self, ui: pygame.Surface) -> None:
        self.renderer.upload_ui(pygame.image.tobytes(ui, "RGBA"))


class GpuPresenter(BasePresenter):
    """Presents into the pygame-created window through a Metal (or platform) surface."""

    def __init__(self, window_size: tuple[int, int]) -> None:
        device = request_device()
        self.ctx, fmt, self.scale = create_canvas_context(device, window_size)
        pixels = (int(window_size[0] * self.scale), int(window_size[1] * self.scale))
        super().__init__(device, *render_size(*pixels), fmt)
        self._pixels = pixels
        self._occluded = False
        self.pacer = Pacer(steps=steps_for(pixels[1]))
        self._last_world_present: float | None = None
        log.info("GPU renderer: %s, world at %dx%d in a %dx%d window", device.adapter.summary,
                 self.renderer.width, self.renderer.height, *pixels)

    def present(self, frame: FrameData | None, ui: pygame.Surface) -> None:
        self._pace(world_drawn=frame is not None)
        self._upload_ui(ui)
        texture = self._acquire()
        if texture is None:
            return
        self.renderer.render(frame, texture.create_view())
        self.ctx.present()

    def _pace(self, world_drawn: bool) -> None:
        """Tell the pacer how long the last world frame took, and draw at the line count it settles on.

        Only frames that draw the world are judged: menus cost nothing and would win back lines that
        the next sortie cannot afford. A frame skipped because the window was hidden is not judged either.
        """
        now = time.perf_counter()
        last, self._last_world_present = self._last_world_present, (now if world_drawn else None)
        if last is None or not world_drawn or self._occluded:
            return
        before = self.pacer.lines
        self.pacer = observe(self.pacer, now - last)
        if self.pacer.lines != before:
            log.info("frame pacing: drawing the world at %d lines (was %d)", self.pacer.lines, before)
        self.renderer.resize(*render_size(*self._pixels, self.pacer.lines))

    def _acquire(self):
        """The next swapchain texture, or None when the window is hidden (minimised, covered, other Space).

        A hidden window is normal, not an error: skip the frame and return at once so input and the
        simulation keep running, rather than blocking the main loop on retries.
        """
        try:
            texture = self.ctx.get_current_texture()
        except wgpu.DrawCancelled as exc:
            if not self._occluded:
                log.info("window not visible (%s); skipping frames until it is", exc)
            self._occluded = True
            time.sleep(OCCLUDED_FRAME_S)
            return None
        self._occluded = False
        return texture


class OffscreenPresenter(BasePresenter):
    """Renders to a texture and copies the result into `output`, for tests and headless screenshots."""

    def __init__(self, size: tuple[int, int] = (config.SCREEN_W, config.SCREEN_H)) -> None:
        super().__init__(request_device(), size[0], size[1], wgpu.TextureFormat.rgba8unorm_srgb)
        self.output = pygame.Surface(size, pygame.SRCALPHA)

    def present(self, frame: FrameData | None, ui: pygame.Surface) -> None:
        self._upload_ui(ui)
        self.renderer.render(frame, self.renderer.offscreen_target())
        raw = self.renderer.read_pixels()
        self.output = pygame.image.frombytes(raw, (self.renderer.width, self.renderer.height), "RGBA")


def create_presenter(mode: str, window_size: tuple[int, int]) -> BasePresenter | None:
    """mode: 'auto' (window, fall back to None), 'off', or 'offscreen'."""
    if mode == "off":
        return None
    try:
        if mode == "offscreen":
            return OffscreenPresenter()
        if wgpu.IN_BROWSER:
            return _browser_presenter()
        return GpuPresenter(window_size)
    except (GpuUnavailable, RuntimeError, OSError) as exc:
        log.warning("GPU renderer unavailable, using the 2D renderer: %s", exc)
        return None


def _browser_presenter() -> BasePresenter | None:
    from thunderbolt.gpu import web_presenter

    try:
        return web_presenter.create_web_presenter()
    except Exception as exc:  # a browser raises its own error types (Pyodide's JsException), none of them OSError
        log.warning("GPU renderer unavailable in this browser, using the 2D renderer: %s", exc)
        return None
