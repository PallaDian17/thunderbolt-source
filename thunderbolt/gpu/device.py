"""Device acquisition and the pygame-window-backed canvas context (Metal on macOS)."""
from __future__ import annotations

import ctypes
import os
import logging
import sys

import pygame

from thunderbolt.gpu import api as wgpu

log = logging.getLogger(__name__)


class GpuUnavailable(RuntimeError):
    pass


def request_device() -> wgpu.GPUDevice:
    try:
        adapter = wgpu.gpu.request_adapter_sync(power_preference="high-performance")
        return adapter.request_device_sync()
    except Exception as exc:  # wgpu raises plain RuntimeError when no adapter exists
        raise GpuUnavailable(f"no GPU adapter: {exc}") from exc


def _capsule_pointer(capsule, name: bytes) -> int:
    ctypes.pythonapi.PyCapsule_GetPointer.restype = ctypes.c_void_p
    ctypes.pythonapi.PyCapsule_GetPointer.argtypes = [ctypes.py_object, ctypes.c_char_p]
    ptr = ctypes.pythonapi.PyCapsule_GetPointer(capsule, name)
    if not ptr:
        raise GpuUnavailable(f"window capsule '{name.decode()}' is empty")
    return int(ptr)


def present_info_for_pygame_window() -> dict:
    info = pygame.display.get_wm_info()
    if "window" not in info:
        raise GpuUnavailable(f"no native window handle in {sorted(info)}")
    window = info["window"]
    if not isinstance(window, int):
        window = _capsule_pointer(window, b"window")
    present: dict = {"window": window}
    if sys.platform.startswith("linux"):
        display = info.get("display")
        present["platform"] = "wayland" if "wayland" in str(pygame.display.get_driver()) else "x11"
        if display is not None:
            present["display"] = display if isinstance(display, int) else _capsule_pointer(display, b"display")
    return present


def backing_scale(present: dict) -> float:
    """Retina scale on macOS; 1.0 elsewhere."""
    if not sys.platform.startswith("darwin"):
        return 1.0
    try:
        from rubicon.objc import ObjCInstance
        nsw = ObjCInstance(ctypes.c_void_p(present["window"]))
        scale = float(nsw.backingScaleFactor)
        nsw.contentView.layer.setContentsScale(scale) if nsw.contentView.layer else None
        return scale
    except Exception as exc:  # pragma: no cover - depends on the host
        log.warning("could not read backing scale: %s", exc)
        return 1.0


RENDER_SCALE_ENV = "THUNDERBOLT_RENDER_SCALE"
SDL_SURFACE_VIEW_CLASS = "SDL_cocoametalview"


def reveal_surface(present: dict) -> None:
    """macOS: make the layer wgpu draws into the thing the player actually sees.

    pygame's window keeps SDL's own opaque Metal view for its software surface, stacked above the
    content view's layer that wgpu presents to. Left alone it covers every frame with black. The
    window is also brought forward, because one opened behind other windows is reported as occluded
    and Metal then hands out no drawables at all.
    """
    if not sys.platform.startswith("darwin"):
        return
    try:
        from rubicon.objc import ObjCClass, ObjCInstance
        window = ObjCInstance(ctypes.c_void_p(present["window"]))
        for view in list(window.contentView.subviews):
            if str(view.objc_class.name) == SDL_SURFACE_VIEW_CLASS:
                view.setHidden(True)
        ObjCClass("NSApplication").sharedApplication.activateIgnoringOtherApps(True)
        window.makeKeyAndOrderFront(None)
    except Exception as exc:  # pragma: no cover - depends on the host
        log.warning("could not bring the GPU surface forward: %s", exc)


def render_scale(present: dict) -> float:
    """Pixels rendered per window point: the display's Retina scale, or an explicit override."""
    override = os.environ.get(RENDER_SCALE_ENV)
    if override:
        try:
            return max(0.5, min(3.0, float(override)))
        except ValueError:
            log.warning("ignoring non-numeric %s=%r", RENDER_SCALE_ENV, override)
    return backing_scale(present)


def create_canvas_context(device: wgpu.GPUDevice, size: tuple[int, int]) -> tuple[wgpu.GPUCanvasContext, str, float]:
    present = present_info_for_pygame_window()
    ctx = wgpu.gpu.get_canvas_context(present)
    fmt = ctx.get_preferred_format(device.adapter)
    ctx.configure(device=device, format=fmt)
    scale = render_scale(present)
    ctx.set_physical_size(int(size[0] * scale), int(size[1] * scale))
    reveal_surface(present)
    return ctx, fmt, scale
