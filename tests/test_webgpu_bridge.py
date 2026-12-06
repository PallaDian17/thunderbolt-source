"""The browser stand-in for the GPU library: the same calls, respelt the way the browser's WebGPU wants them."""
from __future__ import annotations

import numpy as np
import pytest
import wgpu

from thunderbolt.gpu import webgpu_bridge as bridge
from thunderbolt.gpu import webgpu_names as names


class FakeJs:
    """Stands in for a browser object: remembers every call made on it and hands back another of itself."""

    def __init__(self, log: list | None = None, label: str = "device") -> None:
        self.log = log if log is not None else []
        self.label = label

    @property
    def queue(self) -> "FakeJs":
        return FakeJs(self.log, f"{self.label}.queue")

    def __getattr__(self, method: str):
        def call(*args):
            made = FakeJs(self.log, f"{self.label}.{method}")
            self.log.append((method, args, made))
            return made
        return call

    def last(self, method: str) -> tuple:
        return next(args for name, args, _ in reversed(self.log) if name == method)


CONVERTERS = bridge.Converters(to_js=lambda value: value, to_bytes=lambda data: bytes(memoryview(data)))


@pytest.fixture()
def js() -> FakeJs:
    return FakeJs()


@pytest.fixture()
def device(js) -> bridge.Device:
    return bridge.Device(js, CONVERTERS)


# --- names ----------------------------------------------------------------------------------------
@pytest.mark.parametrize("flags", ["BufferUsage", "TextureUsage", "ShaderStage"])
def test_the_flags_have_the_same_values_as_the_desktop_library(flags):
    ours, theirs = getattr(names, flags), getattr(wgpu, flags)
    mine = {name: value for name, value in vars(ours).items() if name.isupper()}

    assert mine and all(int(getattr(theirs, name)) == value for name, value in mine.items())


def test_the_texture_formats_are_spelt_as_the_desktop_library_spells_them():
    mine = {name: value for name, value in vars(names.TextureFormat).items() if not name.startswith("_")}

    assert mine and all(getattr(wgpu.TextureFormat, name) == value for name, value in mine.items())


@pytest.mark.parametrize("python, browser", [("format", "format"), ("depth_stencil", "depthStencil"),
                                             ("depth_bias_slope_scale", "depthBiasSlopeScale"),
                                             ("address_mode_u", "addressModeU")])
def test_a_python_name_becomes_the_browsers_name(python, browser):
    assert names.camel(python) == browser


# --- descriptors ----------------------------------------------------------------------------------
def test_a_descriptor_is_respelt_all_the_way_down_and_loses_what_was_left_out():
    # Arrange
    view = bridge.Handle("the-view")
    given = {"color_attachments": [{"view": view, "load_op": "clear", "clear_value": (0.0, 0.0, 0.0, 1.0)}],
             "depth_stencil_attachment": None}

    # Act
    made = bridge.descriptor(given)

    # Assert: browser spelling, the browser's own object in place of ours, a list for a tuple, no None
    assert made == {"colorAttachments": [{"view": "the-view", "loadOp": "clear", "clearValue": [0.0, 0.0, 0.0, 1.0]}]}


def test_a_descriptor_leaves_the_one_it_was_given_alone():
    given = {"depth_stencil": {"depth_compare": "less"}}

    bridge.descriptor(given)

    assert given == {"depth_stencil": {"depth_compare": "less"}}


# --- the device -----------------------------------------------------------------------------------
def test_making_a_texture_and_a_view_of_one_layer_of_it(device, js):
    # Act
    texture = device.create_texture(size=(64, 64, 3), format="depth32float", usage=20)
    texture.create_view(dimension="2d", base_array_layer=1, array_layer_count=1)

    # Assert
    assert js.last("createTexture") == ({"size": [64, 64, 3], "format": "depth32float", "usage": 20},)
    assert js.last("createView") == ({"dimension": "2d", "baseArrayLayer": 1, "arrayLayerCount": 1},)


def test_a_plain_view_asks_for_nothing_in_particular(device, js):
    device.create_texture(size=(4, 4, 1), format="rgba8unorm", usage=4).create_view()

    assert js.last("createView") == ()


def test_a_buffer_knows_its_size(device, js):
    buffer = device.create_buffer(size=256, usage=names.BufferUsage.UNIFORM | names.BufferUsage.COPY_DST)

    assert buffer.size == 256 and js.last("createBuffer") == ({"size": 256, "usage": 72},)


def test_a_buffer_made_from_data_is_filled_with_it(device, js):
    # Arrange
    vertices = np.arange(12, dtype=np.float32).reshape(2, 6)

    # Act
    buffer = device.create_buffer_with_data(data=vertices, usage=names.BufferUsage.VERTEX)

    # Assert: the browser has no call that does both, so it is made writable and then written
    assert buffer.size == 48
    assert js.last("createBuffer") == ({"size": 48, "usage": names.BufferUsage.VERTEX | names.BufferUsage.COPY_DST},)
    target, offset, data = js.last("writeBuffer")
    assert target is buffer.js and offset == 0 and data == vertices.tobytes()


def test_data_that_is_not_whole_words_is_refused(device):
    with pytest.raises(ValueError, match="4-byte"):
        device.create_buffer_with_data(data=b"abcde", usage=names.BufferUsage.VERTEX)


def test_a_pipeline_gets_the_browsers_own_layout_and_shader_objects(device, js):
    # Arrange
    layout = device.create_pipeline_layout(bind_group_layouts=[device.create_bind_group_layout(entries=[])])
    module = device.create_shader_module(code="// wgsl")

    # Act
    device.create_render_pipeline(
        layout=layout, vertex={"module": module, "entry_point": "vs_main", "buffers": []},
        primitive={"topology": "triangle-list", "front_face": "cw", "cull_mode": "back"}, depth_stencil=None,
        multisample={"count": 1, "mask": 0xFFFFFFFF, "alpha_to_coverage_enabled": False})

    # Assert
    (made,) = js.last("createRenderPipeline")
    assert made["layout"] is layout.js and made["vertex"] == {"module": module.js, "entryPoint": "vs_main", "buffers": []}
    assert made["primitive"] == {"topology": "triangle-list", "frontFace": "cw", "cullMode": "back"}
    assert "depthStencil" not in made and made["multisample"]["alphaToCoverageEnabled"] is False


def test_a_bind_group_binds_part_of_a_buffer(device, js):
    buffer = device.create_buffer(size=64, usage=64)
    layout = device.create_bind_group_layout(entries=[])

    device.create_bind_group(layout=layout, entries=[{"binding": 0, "resource": {"buffer": buffer, "offset": 0, "size": 64}}])

    (made,) = js.last("createBindGroup")
    assert made == {"layout": layout.js, "entries": [{"binding": 0, "resource": {"buffer": buffer.js, "offset": 0, "size": 64}}]}


# --- the queue ------------------------------------------------------------------------------------
def test_writing_a_texture_names_the_browsers_texture_and_the_layout_of_the_bytes(device, js):
    texture = device.create_texture(size=(2, 1, 1), format="rgba8unorm", usage=6)

    device.queue.write_texture({"texture": texture}, bytes(8), {"bytes_per_row": 8, "rows_per_image": 1}, (2, 1, 1))

    assert js.last("writeTexture") == ({"texture": texture.js}, bytes(8), {"bytesPerRow": 8, "rowsPerImage": 1}, [2, 1, 1])


def test_submitting_hands_over_the_browsers_command_buffers(device, js):
    commands = device.create_command_encoder().finish()

    device.queue.submit([commands])

    assert js.last("submit") == ([commands.js],)


# --- a render pass --------------------------------------------------------------------------------
def test_a_render_pass_draws_with_whole_numbers_the_browser_can_take(device, js):
    # Arrange
    buffer = device.create_buffer(size=64, usage=32)
    rp = device.create_command_encoder().begin_render_pass(color_attachments=[], depth_stencil_attachment={
        "view": bridge.Handle("depth"), "depth_clear_value": 1.0, "depth_load_op": "clear", "depth_store_op": "store"})

    # Act
    rp.set_vertex_buffer(1, buffer)
    rp.set_index_buffer(buffer, "uint32")
    rp.draw(np.int64(6), np.int64(3), np.int64(12), np.int64(2))
    rp.draw(3)
    rp.draw_indexed(np.int32(9))
    rp.end()

    # Assert
    assert js.last("beginRenderPass") == ({"colorAttachments": [], "depthStencilAttachment": {
        "view": "depth", "depthClearValue": 1.0, "depthLoadOp": "clear", "depthStoreOp": "store"}},)
    assert js.last("setVertexBuffer") == (1, buffer.js) and js.last("setIndexBuffer") == (buffer.js, "uint32")
    draws = [args for name, args, _ in js.log if name == "draw"]
    assert draws == [(6, 3, 12, 2), (3, 1, 0, 0)] and all(type(n) is int for n in draws[0])
    assert js.last("drawIndexed") == (9,) and js.last("end") == ()


def test_the_canvas_hands_out_the_texture_to_draw_this_frame_into(js):
    context = bridge.CanvasContext(js, CONVERTERS)

    context.get_current_texture().create_view()

    assert [name for name, _, _ in js.log] == ["getCurrentTexture", "createView"]


# --- the HUD surface as it stands -----------------------------------------------------------------
def test_a_surface_that_keeps_blue_first_is_uploaded_as_a_blue_first_texture():
    from thunderbolt.gpu.web_presenter import raw_ui_format

    assert raw_ui_format((0xFF0000, 0xFF00, 0xFF, 0xFF000000)) == "bgra8unorm"
    assert raw_ui_format((0xFF, 0xFF00, 0xFF0000, 0xFF000000)) == "rgba8unorm"


def test_a_surface_laid_out_some_other_way_has_to_be_converted():
    from thunderbolt.gpu.web_presenter import raw_ui_format

    assert raw_ui_format((0xFF000000, 0xFF0000, 0xFF00, 0xFF)) is None
    assert raw_ui_format((0xFF0000, 0xFF00, 0xFF, 0)) is None


def test_masks_reported_as_negative_numbers_are_read_as_the_bits_they_are():
    from thunderbolt.gpu.web_presenter import raw_ui_format

    assert raw_ui_format((0xFF0000, 0xFF00, 0xFF, -0x1000000)) == "bgra8unorm"


# --- from the review ------------------------------------------------------------------------------
def test_a_write_that_is_not_whole_words_is_refused_before_it_reaches_the_browser(device, js):
    # Arrange
    buffer = device.create_buffer(size=16, usage=names.BufferUsage.UNIFORM | names.BufferUsage.COPY_DST)

    # Act / Assert
    with pytest.raises(ValueError, match="4-byte"):
        device.queue.write_buffer(buffer, 0, b"abcde")
    assert not [name for name, _, _ in js.log if name == "writeBuffer"]


def test_numbers_from_numpy_reach_the_browser_as_plain_numbers(device, js):
    # Arrange: counts and slots worked out with numpy are numpy integers, which the browser cannot read
    buffer = device.create_buffer(size=16, usage=names.BufferUsage.VERTEX | names.BufferUsage.COPY_DST)
    group = device.create_bind_group(layout=device.create_bind_group_layout(entries=[]), entries=[])
    render_pass = device.create_command_encoder().begin_render_pass(color_attachments=[])

    # Act
    render_pass.set_bind_group(np.int64(1), group)
    render_pass.set_vertex_buffer(np.int32(2), buffer)
    device.queue.write_buffer(buffer, np.int64(8), np.zeros(2, dtype=np.float32))

    # Assert
    assert type(js.last("setBindGroup")[0]) is int and js.last("setBindGroup")[0] == 1
    assert type(js.last("setVertexBuffer")[0]) is int and js.last("setVertexBuffer")[0] == 2
    assert type(js.last("writeBuffer")[1]) is int and js.last("writeBuffer")[1] == 8
