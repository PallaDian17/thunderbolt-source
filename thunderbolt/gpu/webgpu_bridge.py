"""The renderer's GPU calls, carried out by the browser's own WebGPU.

The renderer is written against wgpu, whose calls are the WebGPU standard's in Python spelling:
create_render_pipeline(depth_stencil=...) for createRenderPipeline({depthStencil: ...}). wgpu cannot
run in a browser, so each class here holds the browser's object and respells the call for it.

Nothing here imports the browser. How a Python dict, list or block of bytes becomes a JavaScript one
is handed in as `Converters`, so the respelling can be tested on the desktop against stand-ins.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from thunderbolt.gpu.webgpu_names import BufferUsage, camel

WORD_BYTES = 4          # the browser takes buffer data in whole 4-byte words


@dataclass(frozen=True)
class Converters:
    to_js: Callable[[Any], Any]          # dicts and lists, to JavaScript objects and arrays
    to_bytes: Callable[[Any], Any]       # bytes or a numpy array, to the browser's byte array


class Handle:
    """One of the browser's GPU objects, as the renderer holds it."""
    __slots__ = ("js",)

    def __init__(self, js: Any) -> None:
        self.js = js


def descriptor(value: Any) -> Any:
    """A wgpu-style descriptor as the browser wants it: its spelling, its own objects, nothing left as None."""
    if isinstance(value, Handle):
        return value.js
    if isinstance(value, dict):
        return {camel(key): descriptor(item) for key, item in value.items() if item is not None}
    if isinstance(value, (list, tuple)):
        return [descriptor(item) for item in value]
    return value


def byte_count(data: Any) -> int:
    return memoryview(data).nbytes


def whole_words(data: Any) -> int:
    """The size of `data` in bytes. The browser only takes buffer data in whole 4-byte words."""
    size = byte_count(data)
    if size % WORD_BYTES:
        raise ValueError(f"GPU data must be whole 4-byte words, got {size} bytes")
    return size


class Buffer(Handle):
    __slots__ = ("size",)

    def __init__(self, js: Any, size: int) -> None:
        super().__init__(js)
        self.size = size


class Texture(Handle):
    __slots__ = ("_conv",)

    def __init__(self, js: Any, conv: Converters) -> None:
        super().__init__(js)
        self._conv = conv

    def create_view(self, **desc: Any) -> Handle:
        if not desc:
            return Handle(self.js.createView())
        return Handle(self.js.createView(self._conv.to_js(descriptor(desc))))


class RenderPass(Handle):
    __slots__ = ()

    def set_pipeline(self, pipeline: Handle) -> None:
        self.js.setPipeline(pipeline.js)

    # int() throughout: a numpy integer would reach the browser as a Python object, not a number

    def set_bind_group(self, index: int, group: Handle) -> None:
        self.js.setBindGroup(int(index), group.js)

    def set_vertex_buffer(self, slot: int, buffer: Buffer) -> None:
        self.js.setVertexBuffer(int(slot), buffer.js)

    def set_index_buffer(self, buffer: Buffer, index_format: str) -> None:
        self.js.setIndexBuffer(buffer.js, index_format)

    def draw(self, vertex_count: int, instance_count: int = 1, first_vertex: int = 0, first_instance: int = 0) -> None:
        self.js.draw(int(vertex_count), int(instance_count), int(first_vertex), int(first_instance))

    def draw_indexed(self, index_count: int) -> None:
        self.js.drawIndexed(int(index_count))

    def end(self) -> None:
        self.js.end()


class CommandEncoder(Handle):
    __slots__ = ("_conv",)

    def __init__(self, js: Any, conv: Converters) -> None:
        super().__init__(js)
        self._conv = conv

    def begin_render_pass(self, **desc: Any) -> RenderPass:
        return RenderPass(self.js.beginRenderPass(self._conv.to_js(descriptor(desc))))

    def finish(self) -> Handle:
        return Handle(self.js.finish())


class Queue(Handle):
    __slots__ = ("_conv",)

    def __init__(self, js: Any, conv: Converters) -> None:
        super().__init__(js)
        self._conv = conv

    def write_buffer(self, buffer: Buffer, offset: int, data: Any) -> None:
        whole_words(data)
        self.js.writeBuffer(buffer.js, int(offset), self._conv.to_bytes(data))

    def write_texture(self, destination: dict, data: Any, layout: dict, size: tuple[int, int, int]) -> None:
        to_js = self._conv.to_js
        self.js.writeTexture(to_js(descriptor(destination)), self._conv.to_bytes(data), to_js(descriptor(layout)),
                             to_js(descriptor(size)))

    def submit(self, command_buffers: list[Handle]) -> None:
        self.js.submit(self._conv.to_js(descriptor(command_buffers)))


class Device(Handle):
    __slots__ = ("_conv", "queue")

    def __init__(self, js: Any, conv: Converters) -> None:
        super().__init__(js)
        self._conv = conv
        self.queue = Queue(js.queue, conv)

    def _make(self, method: str, desc: dict) -> Any:
        return getattr(self.js, method)(self._conv.to_js(descriptor(desc)))

    def create_texture(self, **desc: Any) -> Texture:
        return Texture(self._make("createTexture", desc), self._conv)

    def create_sampler(self, **desc: Any) -> Handle:
        return Handle(self._make("createSampler", desc))

    def create_buffer(self, size: int, usage: int) -> Buffer:
        return Buffer(self._make("createBuffer", {"size": size, "usage": usage}), size)

    def create_buffer_with_data(self, data: Any, usage: int) -> Buffer:
        """A buffer holding `data`. The browser has no one call for that: make it writable, then write it."""
        buffer = self.create_buffer(whole_words(data), usage | BufferUsage.COPY_DST)
        self.queue.write_buffer(buffer, 0, data)
        return buffer

    def create_bind_group_layout(self, **desc: Any) -> Handle:
        return Handle(self._make("createBindGroupLayout", desc))

    def create_pipeline_layout(self, **desc: Any) -> Handle:
        return Handle(self._make("createPipelineLayout", desc))

    def create_bind_group(self, **desc: Any) -> Handle:
        return Handle(self._make("createBindGroup", desc))

    def create_shader_module(self, **desc: Any) -> Handle:
        return Handle(self._make("createShaderModule", desc))

    def create_render_pipeline(self, **desc: Any) -> Handle:
        return Handle(self._make("createRenderPipeline", desc))

    def create_command_encoder(self) -> CommandEncoder:
        return CommandEncoder(self.js.createCommandEncoder(), self._conv)


class CanvasContext(Handle):
    """The page's canvas: each frame it hands out the texture that will be shown."""
    __slots__ = ("_conv",)

    def __init__(self, js: Any, conv: Converters) -> None:
        super().__init__(js)
        self._conv = conv

    def get_current_texture(self) -> Texture:
        return Texture(self.js.getCurrentTexture(), self._conv)
