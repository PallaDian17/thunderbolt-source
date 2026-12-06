"""The names and numbers the browser's WebGPU uses, for the few the renderer needs.

They are the WebGPU standard's, so they are the same ones wgpu uses on the desktop; a test holds the
two together.
"""
from __future__ import annotations

from functools import lru_cache


class TextureFormat:
    rgba8unorm = "rgba8unorm"
    rgba8unorm_srgb = "rgba8unorm-srgb"
    bgra8unorm = "bgra8unorm"
    rgba16float = "rgba16float"
    depth32float = "depth32float"
    r8unorm = "r8unorm"


class BufferUsage:
    COPY_SRC = 4
    COPY_DST = 8
    INDEX = 16
    VERTEX = 32
    UNIFORM = 64


class TextureUsage:
    COPY_SRC = 1
    COPY_DST = 2
    TEXTURE_BINDING = 4
    RENDER_ATTACHMENT = 16


class ShaderStage:
    VERTEX = 1
    FRAGMENT = 2


@lru_cache(maxsize=None)        # the same few dozen names, thousands of times a second
def camel(name: str) -> str:
    """depth_stencil -> depthStencil: a Python argument name as the browser spells it."""
    first, *rest = name.split("_")
    return first + "".join(word.capitalize() for word in rest)
