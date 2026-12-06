"""Presents into the page's WebGPU canvas. Used only in a browser (Pyodide).

The page (web/boot.js) asks the browser for a GPU device before Python starts, because that request
is one the browser only answers later and Python here cannot wait for it. It leaves the device, the
canvas context and the canvas format in `window.thunderbolt`.
"""
from __future__ import annotations

import logging
from typing import Any

import pygame

from thunderbolt.gpu.device import GpuUnavailable
from thunderbolt.gpu.frame import FrameData
from thunderbolt.gpu.presenter import BasePresenter, render_size
from thunderbolt.gpu.webgpu_bridge import CanvasContext, Converters, Device
from thunderbolt.gpu.webgpu_names import TextureFormat

log = logging.getLogger(__name__)
WEB_MAX_LINES = 720        # the world is drawn at up to this many lines; the page scales the canvas to fit


# How a 32-bit pygame surface lays out a pixel (its red, green, blue and alpha masks), and the texture
# format that reads those four bytes as they stand.
RAW_FORMATS = {
    (0x00FF0000, 0x0000FF00, 0x000000FF, 0xFF000000): TextureFormat.bgra8unorm,
    (0x000000FF, 0x0000FF00, 0x00FF0000, 0xFF000000): TextureFormat.rgba8unorm,
}
BYTES_PER_PIXEL = 4


def raw_ui_format(masks: tuple[int, int, int, int]) -> str | None:
    """The texture format a surface with these masks can be uploaded as without converting it, if any."""
    return RAW_FORMATS.get(tuple(mask & 0xFFFFFFFF for mask in masks))


class WebPresenter(BasePresenter):
    def __init__(self, device: Device, context: CanvasContext, fmt: str, pixels: tuple[int, int]) -> None:
        # The HUD is sent to the GPU every frame. Sending the surface's own memory, in whatever order
        # it keeps its bytes, saves converting 3.6 MB a frame, which costs far more here than on a desktop.
        self._raw_ui = raw_ui_format(pygame.Surface((1, 1), pygame.SRCALPHA).get_masks())
        super().__init__(device, *render_size(*pixels, WEB_MAX_LINES), fmt,
                         ui_format=self._raw_ui or TextureFormat.rgba8unorm)
        self.ctx = context
        log.info("WebGPU renderer: world at %dx%d on a %dx%d canvas", self.renderer.width, self.renderer.height, *pixels)

    def present(self, frame: FrameData | None, ui: pygame.Surface) -> None:
        self._upload_ui(ui)
        self.renderer.render(frame, self.ctx.get_current_texture().create_view())

    def _upload_ui(self, ui: pygame.Surface) -> None:
        unpadded = ui.get_pitch() == ui.get_width() * BYTES_PER_PIXEL
        if self._raw_ui is None or not unpadded or raw_ui_format(ui.get_masks()) != self._raw_ui:
            super()._upload_ui(ui)          # an unexpected layout: convert it the slow, sure way
            return
        self.renderer.upload_ui(ui.get_buffer())


def _browser_converters() -> Converters:
    import js
    from pyodide.ffi import to_js

    def as_js(value: Any) -> Any:
        return to_js(value, dict_converter=js.Object.fromEntries)

    def as_bytes(data: Any) -> Any:
        view = memoryview(data)
        if not view.c_contiguous:
            view = memoryview(bytes(view))
        return to_js(view.cast("B"))

    return Converters(to_js=as_js, to_bytes=as_bytes)


def create_web_presenter() -> WebPresenter:
    """The presenter for this page. Raises GpuUnavailable when the browser gave the page no device."""
    import js

    page = getattr(js, "thunderbolt", None)
    if page is None or getattr(page, "device", None) is None:
        raise GpuUnavailable("this browser gave the page no WebGPU device")
    converters = _browser_converters()
    canvas = page.context.canvas
    return WebPresenter(Device(page.device, converters), CanvasContext(page.context, converters), str(page.format),
                        (int(canvas.width), int(canvas.height)))
