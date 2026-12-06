"""Offscreen smoke test of the wgpu renderer. Skipped when no GPU adapter is available."""
import math

import numpy as np
import pytest

from thunderbolt.gpu import frame as fd
from thunderbolt.gpu.geometry import MeshAtlas
from thunderbolt.gpu.terrain import build_terrain, style_for
from thunderbolt.render import camera3d as c3
from thunderbolt.render import mesh as M
from thunderbolt.render.projector import CameraPose

wgpu = pytest.importorskip("wgpu")


@pytest.fixture(scope="module")
def device():
    from thunderbolt.gpu.device import GpuUnavailable, request_device
    try:
        return request_device()
    except GpuUnavailable as exc:
        pytest.skip(str(exc))


def _light(night=0.0):
    return fd.LightRig(sun_dir=(-0.4, 0.75, -0.5), sun_colour=(1.0, 0.95, 0.85), sun_intensity=1.0,
                       ambient=0.6, sky_hemi=(0.5, 0.6, 0.8), ground_hemi=(0.3, 0.25, 0.2),
                       sky_top=(0.2, 0.4, 0.8), sky_bottom=(0.8, 0.8, 0.7), fog_colour=(0.8, 0.8, 0.75),
                       fog_distance=900.0, night=night)


def test_frame_uniform_matches_the_shader_struct_size():
    cam = CameraPose(0, 10, 0, 0)
    data = fd.pack_frame_uniform(np.eye(4), np.eye(4), np.eye(4), np.eye(4), cam, _light(), 1.0, 1.7, 1.77, 0.16)
    assert data.nbytes == fd.FRAME_UNIFORM_BYTES == 704 and data.dtype == np.float32


def test_pack_instances_groups_by_key_with_shadow_casters_first():
    # Arrange
    draws = [fd.InstanceDraw("a", c3.model_matrix(0, 0, 10), shadow=False), fd.InstanceDraw("b", c3.model_matrix(5, 0, 10), shadow=False),
             fd.InstanceDraw("a", c3.model_matrix(1, 0, 20))]

    # Act
    inst, ranges, casters = fd.pack_instances(draws)

    # Assert
    assert ranges == {"a": (0, 2), "b": (2, 1)}
    assert casters == {"a": (0, 1)}
    assert inst.shape == (3, fd.INSTANCE_FLOATS)
    assert inst[0, 14] == 20.0          # the caster moved to the front of its group


def test_palette_uniform_matches_the_shader_struct_size():
    st = style_for("bocage")
    palette = fd.TerrainPalette(st.low, st.high, (0.1, 0.2, 0.3), st.snow_line, st.roughness, 100.0, 300.0)

    assert fd.pack_palette(palette).nbytes == fd.PALETTE_BYTES == 432


def test_offscreen_render_has_sky_and_ground(device, tmp_path):
    from thunderbolt.gpu.renderer import Renderer
    atlas = MeshAtlas.build({"cube": M.box(-2, 0, -2, 2, 4, 2, (200, 60, 40)), "cone": M.cone(0, 0, 0, 3, 6, (60, 200, 80))})
    r = Renderer(device, 320, 180, wgpu.TextureFormat.rgba8unorm_srgb, atlas)
    st = style_for("ardennes")
    r.set_terrain(build_terrain("ardennes", 100.0, 300.0, 3, cell=20.0),
                  fd.TerrainPalette(st.low, st.high, (0.1, 0.2, 0.3), st.snow_line, st.roughness, 100.0, 300.0))
    cam = CameraPose(0, 8, 0, 5.0)
    frame = fd.FrameData(cam=cam, light=_light(), time=1.0, instances=[
        fd.InstanceDraw("cube", c3.model_matrix(0, 0, 30, yaw=30)),
        fd.InstanceDraw("cone", c3.model_matrix(8, 0, 45)),
    ], particles=np.array([[2, 3, 25, 1.5, 1.0, 0.6, 0.2, 1.0, 0.5, 1.0]], dtype=np.float32))
    r.upload_ui(bytes(1280 * 720 * 4))
    r.render(frame, r.offscreen_target())
    px = np.frombuffer(r.read_pixels(), dtype=np.uint8).reshape(180, 320, 4)
    import pygame
    pygame.image.save(pygame.image.frombytes(px.tobytes(), (320, 180), "RGBA"), str(tmp_path / "frame.png"))
    top = px[5, 160, :3].astype(int)
    bottom = px[170, 160, :3].astype(int)
    assert top[2] > top[0]                 # sky is blue-ish
    assert bottom.sum() > 60               # ground is lit, not black
    assert not np.array_equal(top, bottom)
    # ui-only path
    r.render(None, r.offscreen_target())
    assert np.frombuffer(r.read_pixels(), dtype=np.uint8).reshape(180, 320, 4)[:, :, :3].max() == 0


def test_renderer_draws_at_a_new_resolution_after_a_resize(device):
    # Arrange
    from thunderbolt.gpu.renderer import Renderer
    atlas = MeshAtlas.build({"cube": M.box(-2, 0, -2, 2, 4, 2, (200, 60, 40))})
    r = Renderer(device, 320, 180, wgpu.TextureFormat.rgba8unorm_srgb, atlas)
    st = style_for("ardennes")
    r.set_terrain(build_terrain("ardennes", 100.0, 300.0, 3, cell=20.0),
                  fd.TerrainPalette(st.low, st.high, (0.1, 0.2, 0.3), st.snow_line, st.roughness, 100.0, 300.0))
    frame = fd.FrameData(cam=CameraPose(0, 8, 0, 5.0), light=_light(), time=1.0,
                         instances=[fd.InstanceDraw("cube", c3.model_matrix(0, 0, 30))],
                         particles=np.zeros((0, 10), dtype=np.float32))
    r.upload_ui(bytes(1280 * 720 * 4))
    r.render(frame, r.offscreen_target())

    # Act
    r.resize(160, 90)
    r.upload_ui(bytes(1280 * 720 * 4))
    r.render(frame, r.offscreen_target())
    px = np.frombuffer(r.read_pixels(), dtype=np.uint8).reshape(90, 160, 4)

    # Assert
    assert (r.width, r.height) == (160, 90)
    assert px[:20].mean() != px[-20:].mean()      # sky above, ground below: a real picture, not a blank


def test_renderer_refuses_an_empty_render_size(device):
    # Arrange
    from thunderbolt.gpu.renderer import Renderer, RenderError
    r = Renderer(device, 320, 180, wgpu.TextureFormat.rgba8unorm_srgb, MeshAtlas.build({"cube": M.box(-1, 0, -1, 1, 2, 1, (9, 9, 9))}))

    # Act / Assert
    with pytest.raises(RenderError, match="positive"):
        r.resize(0, 90)


def _small_world(device):
    from thunderbolt.gpu.renderer import Renderer
    atlas = MeshAtlas.build({"cube": M.box(-2, 0, -2, 2, 4, 2, (200, 60, 40))})
    r = Renderer(device, 160, 90, wgpu.TextureFormat.rgba8unorm_srgb, atlas)
    st = style_for("ardennes")
    terrain = build_terrain("ardennes", 100.0, 300.0, 3, cell=20.0)
    palette = fd.TerrainPalette(st.low, st.high, (0.1, 0.2, 0.3), st.snow_line, st.roughness, 100.0, 300.0)
    r.set_terrain(terrain, palette)
    r.upload_ui(bytes(1280 * 720 * 4))
    return r, atlas, terrain, palette


def _frame_at(z: float, shadow_strength: float = 1.0) -> fd.FrameData:
    from dataclasses import replace
    return fd.FrameData(cam=CameraPose(0, 8, z, 5.0), light=replace(_light(), shadow_strength=shadow_strength),
                        time=1.0, instances=[fd.InstanceDraw("cube", c3.model_matrix(0, 0, z + 30))],
                        particles=np.zeros((0, 10), dtype=np.float32))


def test_the_first_frame_draws_every_shadow_cascade(device):
    # Arrange
    r, *_ = _small_world(device)

    # Act
    _, due = r._plan_shadows(_frame_at(0.0))

    # Assert
    assert due == (True,) * fd.SHADOW_CASCADES


def test_a_cascade_left_for_next_frame_keeps_the_matrix_its_map_was_drawn_with(device):
    # Arrange
    r, *_ = _small_world(device)
    first, _ = r._plan_shadows(_frame_at(0.0))

    # Act: the camera has flown on, and one distant cascade is not redrawn
    second, due = r._plan_shadows(_frame_at(200.0))
    skipped = due.index(False)
    redrawn = [i for i, redraw in enumerate(due) if redraw and i != 0][0]

    # Assert
    assert np.array_equal(second.light_vp[skipped], first.light_vp[skipped])
    assert not np.array_equal(second.light_vp[redrawn], first.light_vp[redrawn])


@pytest.mark.parametrize("change", ["terrain", "scenery", "atlas", "shadows_off"])
def test_a_change_of_world_redraws_every_shadow_cascade(device, change):
    # Arrange
    from thunderbolt.gpu.scenery import EMPTY as NO_SCENERY
    r, atlas, terrain, palette = _small_world(device)
    r._plan_shadows(_frame_at(0.0))

    # Act
    if change == "terrain":
        r.set_terrain(terrain, palette)
    elif change == "scenery":
        r.set_scenery(NO_SCENERY)
    elif change == "atlas":
        r.set_atlas(atlas)
    else:
        r._plan_shadows(_frame_at(0.0, shadow_strength=0.0))
    _, due = r._plan_shadows(_frame_at(1.0))

    # Assert
    assert due == (True,) * fd.SHADOW_CASCADES


def test_a_resize_keeps_the_shadow_maps_it_already_drew(device):
    # Arrange
    r, *_ = _small_world(device)
    r.render(_frame_at(0.0), r.offscreen_target())
    maps_before = r.targets.shadow_map

    # Act
    r.resize(320, 180)
    _, due = r._plan_shadows(_frame_at(1.0))

    # Assert
    assert r.targets.shadow_map is maps_before
    assert due.count(False) == 1


MIRROR_FLAG_INDEX = 7 * 16 + 9 * 4 + 3     # seven matrices, then the fourth float of the tenth vector


def test_frame_uniform_marks_the_mirror_pass():
    # Arrange
    cam = CameraPose(0, 10, 0)
    args = (np.eye(4), np.eye(4), np.eye(4), np.eye(4), cam, _light(), 1.0, 1.7, 1.77, 0.16)

    # Act
    plain = fd.pack_frame_uniform(*args)
    mirror = fd.pack_frame_uniform(*args, mirror=True)

    # Assert
    assert plain[MIRROR_FLAG_INDEX] == 0.0
    assert mirror[MIRROR_FLAG_INDEX] == 1.0


def _lake_with_a_red_tower(device, width=640, height=360, tower_x=0.0, cam=CameraPose(0.0, 20.0, 0.0)):
    """Flat water as far as the eye can see, with one glowing red tower standing in it 200 m ahead."""
    from thunderbolt.gpu.renderer import Renderer
    from thunderbolt.gpu.terrain import TerrainMesh
    atlas = MeshAtlas.build({"tower": M.box(-10, 0, -10, 10, 60, 10, (255, 20, 20))})
    r = Renderer(device, width, height, wgpu.TextureFormat.rgba8unorm_srgb, atlas)
    corners = [(-3000.0, 0.0, -100.0), (3000.0, 0.0, -100.0), (-3000.0, 0.0, 6000.0), (3000.0, 0.0, 6000.0)]
    lake = TerrainMesh(vertices=np.array([[*c, 0.0, 1.0, 0.0] for c in corners], dtype=np.float32),
                       indices=np.array([0, 2, 1, 1, 2, 3], dtype=np.uint32), cols=2, rows=2)
    r.set_terrain(lake, fd.TerrainPalette((0.3, 0.3, 0.3), (0.4, 0.4, 0.4), (0.05, 0.12, 0.2), 9e9, 0.0,
                                          3000.0, 6000.0, is_water=True))
    r.upload_ui(bytes(1280 * 720 * 4))
    frame = fd.FrameData(cam=cam, light=_light(), time=1.0, particles=np.zeros((0, 10), dtype=np.float32),
                         instances=[fd.InstanceDraw("tower", c3.model_matrix(tower_x, 0, 200), tint=(1.0, 1.0, 1.0, 2.0))])
    return r, cam, frame


def _redness(px: np.ndarray, column: int, row: int, half: int = 4) -> float:
    patch = px[row - half:row + half + 1, column - half:column + half + 1, :3].astype(float)
    return float(patch[..., 0].mean() - patch[..., 2].mean())


def test_water_mirrors_what_stands_in_it(device):
    # Arrange
    width, height = 640, 360
    r, cam, frame = _lake_with_a_red_tower(device, width, height)
    column, row, _ = c3.project_point(c3.view_projection(cam, width, height), 0.0, -30.0, 200.0, width, height)

    # Act
    r.render(frame, r.offscreen_target())
    px = np.frombuffer(r.read_pixels(), dtype=np.uint8).reshape(height, width, 4)

    # Assert: the water under the tower is red, the water well to the side of it is not
    under_tower = _redness(px, int(column), int(row))
    open_water = _redness(px, width // 8, int(row))
    assert under_tower > open_water + 40.0


def test_the_mirror_follows_the_render_size(device):
    # Arrange
    from thunderbolt.gpu import targets as tg
    r, _, frame = _lake_with_a_red_tower(device, 640, 360)

    # Act
    r.resize(320, 180)
    r.render(frame, r.offscreen_target())

    # Assert
    assert r.targets.mirror.texture.size[:2] == (320 // tg.MIRROR_DIV, 180 // tg.MIRROR_DIV)


@pytest.mark.parametrize("tower_x, cam", [
    (60.0, CameraPose(0.0, 20.0, 0.0)),                          # off to the right
    (-60.0, CameraPose(0.0, 20.0, 0.0)),                         # off to the left
    (30.0, CameraPose(0.0, 20.0, 0.0, bank=10.0, pitch=-5.0)),   # banked, nose down
    (0.0, CameraPose(0.0, 20.0, 0.0, yaw=12.0)),                 # looking to one side
])
def test_the_reflection_lies_under_what_it_reflects(device, tower_x, cam):
    # Arrange
    width, height = 640, 360
    r, cam, frame = _lake_with_a_red_tower(device, width, height, tower_x, cam)
    view_proj = c3.view_projection(cam, width, height)
    column, row, _ = c3.project_point(view_proj, tower_x, -30.0, 200.0, width, height)
    elsewhere, other_row, _ = c3.project_point(view_proj, tower_x - math.copysign(90.0, tower_x or 1.0), -30.0, 200.0,
                                               width, height)

    # Act
    r.render(frame, r.offscreen_target())
    px = np.frombuffer(r.read_pixels(), dtype=np.uint8).reshape(height, width, 4)

    # Assert
    assert _redness(px, int(column), int(row)) > _redness(px, int(elsewhere), int(other_row)) + 40.0


def test_a_level_without_water_draws_no_mirror(device):
    # Arrange
    r, _, frame = _lake_with_a_red_tower(device)
    r.render(frame, r.offscreen_target())
    st = style_for("ardennes")
    mirror_passes: list = []
    r._mirror_pass = lambda *args: mirror_passes.append(args)

    # Act
    r.set_terrain(build_terrain("ardennes", 100.0, 300.0, 3, cell=20.0),
                  fd.TerrainPalette(st.low, st.high, (0.1, 0.2, 0.3), st.snow_line, st.roughness, 100.0, 300.0))
    r.render(frame, r.offscreen_target())

    # Assert
    assert not r.has_water
    assert mirror_passes == []


def _white_sky_with_a_puff(device, last_float: float) -> np.ndarray:
    """Looking up into a white sky with one orange glow puff ahead; returns the pixels as int rows of rgba."""
    from dataclasses import replace
    renderer = _small_world(device)[0]
    ahead, pitch = 40.0, math.radians(35.0)
    puff = np.array([[0.0, 30.0 + ahead * math.sin(pitch), ahead * math.cos(pitch), 6.0, 1.0, 0.45, 0.1, 0.8, 0.2,
                      last_float]], dtype=np.float32)
    light = replace(_light(), sky_top=(1.0, 1.0, 1.0), sky_bottom=(1.0, 1.0, 1.0), clouds=0.0)
    frame = fd.FrameData(cam=CameraPose(0.0, 30.0, 0.0, pitch=35.0), light=light, time=1.0, particles=puff)
    renderer.render(frame, renderer.offscreen_target())
    raw = np.frombuffer(renderer.read_pixels(), dtype=np.uint8)
    return raw.reshape(renderer.height, renderer.width, 4).astype(int)


def test_a_covering_glow_shows_its_colour_against_a_bright_sky(device):
    # Arrange / Act: the same orange glow, as pure light and as light that also covers what is behind it
    light_only = _white_sky_with_a_puff(device, 1.0)
    covering = _white_sky_with_a_puff(device, 2.0)

    # Assert: pure light on a white sky stays white; the covering glow takes the blue out, so it reads orange
    blue_removed = light_only[..., 2] - covering[..., 2]
    assert blue_removed.max() > 40
    assert blue_removed.min() > -3      # and nowhere does covering make the picture brighter


def test_a_hud_sent_as_the_surfaces_own_bytes_looks_the_same_as_one_converted(device):
    # Arrange: the browser build sends the HUD surface's memory as it stands, to a texture of the matching format
    import pygame
    from thunderbolt.gpu.renderer import Renderer
    from thunderbolt.gpu.web_presenter import raw_ui_format
    ui = pygame.Surface((1280, 720), pygame.SRCALPHA)
    ui.fill((200, 40, 90, 255), (100, 100, 400, 200))
    ui.fill((10, 220, 30, 128), (600, 300, 300, 300))
    raw_format = raw_ui_format(ui.get_masks())
    atlas = MeshAtlas.build({"cube": M.box(-1, 0, -1, 1, 2, 1, (9, 9, 9))})

    def menu_frame(renderer, pixels) -> bytes:
        renderer.upload_ui(pixels)
        renderer.render(None, renderer.offscreen_target())
        return renderer.read_pixels()

    # Act
    converted = menu_frame(Renderer(device, 320, 180, wgpu.TextureFormat.rgba8unorm_srgb, atlas),
                           pygame.image.tobytes(ui, "RGBA"))
    as_it_stands = menu_frame(Renderer(device, 320, 180, wgpu.TextureFormat.rgba8unorm_srgb, atlas, ui_format=raw_format),
                              ui.get_buffer())

    # Assert
    assert raw_format is not None and as_it_stands == converted
