"""The GPU library the renderer is written against: wgpu on the desktop, its stand-in in a browser.

The rest of gpu/ imports this as `wgpu`. In a browser there is no wgpu to import, and the names the
renderer needs come from webgpu_names instead; the objects it calls are made by webgpu_bridge.
"""
from __future__ import annotations

import sys

IN_BROWSER = sys.platform == "emscripten"

if IN_BROWSER:
    from thunderbolt.gpu.webgpu_names import BufferUsage, ShaderStage, TextureFormat, TextureUsage

    gpu = None          # a device comes from the page (gpu/web_presenter.py), not from here

    class DrawCancelled(Exception):
        """Never raised in a browser, which simply does not ask for a frame while the tab is hidden."""
else:
    from wgpu import BufferUsage, DrawCancelled, ShaderStage, TextureFormat, TextureUsage, gpu

__all__ = ["IN_BROWSER", "BufferUsage", "DrawCancelled", "ShaderStage", "TextureFormat", "TextureUsage", "gpu"]
