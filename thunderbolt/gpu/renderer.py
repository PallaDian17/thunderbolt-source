"""wgpu forward renderer.

Each frame: three shadow cascades (depth only), on levels with water the world as the water mirrors
it, then the lit scene (sky, painted terrain, static scenery, moving models, particles) into an HDR
target, then bloom, ambient occlusion, the tonemapped and graded composite, and a final anti-aliased
pass with the pygame HUD on top. Works on a window surface or offscreen.
"""
from __future__ import annotations

from dataclasses import replace

import numpy as np

from thunderbolt import config
from thunderbolt.gpu import api as wgpu
from thunderbolt.gpu import frame as fd
from thunderbolt.gpu import shadow as sh
from thunderbolt.gpu import targets as tg
from thunderbolt.gpu.geometry import MeshAtlas
from thunderbolt.gpu.landuse import LandUse
from thunderbolt.gpu.pipelines import Pipelines, make_pipelines
from thunderbolt.gpu.scenery import EMPTY as NO_SCENERY
from thunderbolt.gpu.scenery import MeshDraw, Scenery, draws_between
from thunderbolt.gpu.terrain import WATER_LEVEL_M, TerrainMesh
from thunderbolt.render import camera3d as c3
from thunderbolt.render.projector import CameraPose

MIN_INSTANCE_CAPACITY = 1024
MIN_PARTICLE_CAPACITY = 2048
LIGHT_UNIFORM_BYTES = 64
SCENERY_BEHIND_M = 80.0       # scenery this far behind the camera can still be in view when it banks and turns
SCENERY_VIEW_M = 2600.0       # trees and houses further than this are lost in the haze
SCENERY_DETAIL_M = 420.0      # full models nearer than this, cheap far models beyond
NO_LAND = bytes((255, 0, 0, 0))   # one texel of open ground, for a terrain with no land-use map
BLACK = (0.0, 0.0, 0.0, 1.0)


class RenderError(RuntimeError):
    pass


class Renderer:
    def __init__(self, device: wgpu.GPUDevice, width: int, height: int, output_format: str,
                 atlas: MeshAtlas, ui_size: tuple[int, int] = (config.SCREEN_W, config.SCREEN_H),
                 ui_format: str = tg.UI_FORMAT) -> None:
        self.device = device
        self.width, self.height = width, height
        self.output_format = output_format
        self.ui_size = ui_size
        self.pipes: Pipelines = make_pipelines(device, output_format, tg.HDR_FORMAT, tg.LDR_FORMAT, tg.OCCLUSION_FORMAT)
        self.targets = tg.make_targets(device, width, height, ui_size, ui_format=ui_format)
        self.post = tg.post_groups(device, self.pipes.post_layout, self.targets)
        self.frame_buf = self._uniform_buffer(fd.FRAME_UNIFORM_BYTES)
        self.mirror_frame_buf = self._uniform_buffer(fd.FRAME_UNIFORM_BYTES)
        self.palette_buf = self._uniform_buffer(fd.PALETTE_BYTES)
        self.light_bufs = [self._uniform_buffer(LIGHT_UNIFORM_BYTES) for _ in range(fd.SHADOW_CASCADES)]
        self.instance_buf = self._vertex_buffer(MIN_INSTANCE_CAPACITY * fd.INSTANCE_STRIDE)
        self.particle_buf = self._vertex_buffer(MIN_PARTICLE_CAPACITY * fd.PARTICLE_STRIDE)
        self.frame_group, self.mirror_frame_group = self._frame_groups()
        self.light_groups = [device.create_bind_group(layout=self.pipes.light_layout,
                                                      entries=[{"binding": 0, "resource": self._whole(buf)}])
                             for buf in self.light_bufs]
        self.terrain_vbuf = None
        self.terrain_ibuf = None
        self.terrain_index_count = 0
        self.palette_group = self._palette_group(None)
        self.scenery: Scenery = NO_SCENERY
        self.scenery_buf = None
        self.has_water = False
        self.output_tex = None  # only used offscreen
        self._frame_index = 0
        self._shadow_rig: fd.ShadowRig | None = None   # what the shadow maps currently hold
        self.set_atlas(atlas)

    # --- resources -------------------------------------------------------------------------
    def _uniform_buffer(self, nbytes: int):
        return self.device.create_buffer(size=nbytes, usage=wgpu.BufferUsage.UNIFORM | wgpu.BufferUsage.COPY_DST)

    def _vertex_buffer(self, nbytes: int):
        return self.device.create_buffer(size=nbytes, usage=wgpu.BufferUsage.VERTEX | wgpu.BufferUsage.COPY_DST)

    @staticmethod
    def _whole(buf) -> dict:
        return {"buffer": buf, "offset": 0, "size": buf.size}

    def _palette_group(self, land: LandUse | None):
        """Terrain bind group: the palette plus the level's land-use map (or one texel of open ground)."""
        rows, cols = land.data.shape[:2] if land is not None else (1, 1)
        texels = np.ascontiguousarray(land.data).tobytes() if land is not None else NO_LAND
        texture = self.device.create_texture(size=(cols, rows, 1), format=wgpu.TextureFormat.rgba8unorm,
                                             usage=wgpu.TextureUsage.TEXTURE_BINDING | wgpu.TextureUsage.COPY_DST)
        self.device.queue.write_texture({"texture": texture}, texels,
                                        {"bytes_per_row": cols * 4, "rows_per_image": rows}, (cols, rows, 1))
        return self.device.create_bind_group(layout=self.pipes.palette_layout, entries=[
            {"binding": 0, "resource": self._whole(self.palette_buf)},
            {"binding": 1, "resource": texture.create_view()},
            {"binding": 2, "resource": self.targets.sampler}])

    def set_atlas(self, atlas: MeshAtlas) -> None:
        self.atlas = atlas
        self.atlas_buf = self.device.create_buffer_with_data(
            data=np.ascontiguousarray(atlas.vertices), usage=wgpu.BufferUsage.VERTEX)
        self._shadow_rig = None   # other models: every shadow map is stale

    def set_terrain(self, terrain: TerrainMesh, palette: fd.TerrainPalette, land: LandUse | None = None) -> None:
        d = self.device
        self.terrain_vbuf = d.create_buffer_with_data(data=np.ascontiguousarray(terrain.vertices),
                                                      usage=wgpu.BufferUsage.VERTEX)
        self.terrain_ibuf = d.create_buffer_with_data(data=np.ascontiguousarray(terrain.indices),
                                                      usage=wgpu.BufferUsage.INDEX)
        self.terrain_index_count = int(len(terrain.indices))
        d.queue.write_buffer(self.palette_buf, 0, fd.pack_palette(palette))
        self.palette_group = self._palette_group(land)
        self.has_water = palette.is_water
        self._shadow_rig = None   # a new world: every shadow map is stale

    def _frame_groups(self) -> tuple:
        """Frame bind groups for the scene, which reads the water's mirror image, and for the pass that
        draws that image, which must not read the texture it is drawing into."""
        def group(buf, mirror):
            return self.device.create_bind_group(layout=self.pipes.frame_layout, entries=[
                {"binding": 0, "resource": self._whole(buf)},
                {"binding": 1, "resource": self.targets.shadow_map},
                {"binding": 2, "resource": self.targets.shadow_sampler},
                {"binding": 3, "resource": mirror}])
        return group(self.frame_buf, self.targets.mirror), group(self.mirror_frame_buf, self.targets.no_mirror)

    def resize(self, width: int, height: int) -> None:
        """Draw the world at a new resolution from the next frame on. A no-op at the current size."""
        if (width, height) == (self.width, self.height):
            return
        if width <= 0 or height <= 0:
            raise RenderError(f"render size must be positive, got {width}x{height}")
        targets = tg.make_targets(self.device, width, height, self.ui_size, keep=self.targets)
        post = tg.post_groups(self.device, self.pipes.post_layout, targets)
        self.targets, self.post = targets, post   # the shadow maps carry over and stay valid
        self.frame_group, self.mirror_frame_group = self._frame_groups()
        self.width, self.height = width, height
        self.output_tex = None

    def set_scenery(self, scenery: Scenery) -> None:
        """Upload the level's static scenery once; each frame only picks which runs of it to draw."""
        self.scenery = scenery
        self.scenery_buf = None
        self._shadow_rig = None   # other casters: every shadow map is stale
        if len(scenery.instances):
            self.scenery_buf = self.device.create_buffer_with_data(
                data=np.ascontiguousarray(scenery.instances), usage=wgpu.BufferUsage.VERTEX)

    def upload_ui(self, pixels) -> None:
        """The HUD for this frame: four bytes a pixel in the order of the HUD texture's format, as bytes
        or anything else that lends out its memory (a pygame surface's buffer)."""
        w, h = self.ui_size
        nbytes = memoryview(pixels).nbytes
        if nbytes != w * h * 4:
            raise RenderError(f"UI buffer is {nbytes} bytes, expected {w * h * 4}")
        self.device.queue.write_texture({"texture": self.targets.ui_texture}, pixels,
                                        {"bytes_per_row": w * 4, "rows_per_image": h}, (w, h, 1))

    def _ensure_capacity(self, name: str, needed: int) -> None:
        buf = getattr(self, name)
        if buf.size >= needed:
            return
        setattr(self, name, self._vertex_buffer(max(needed * 2, buf.size * 2)))

    # --- frame ------------------------------------------------------------------------------
    def render(self, frame: fd.FrameData | None, target_view) -> None:
        enc = self.device.create_command_encoder()
        if frame is None:
            self._fullscreen(enc, target_view, self.pipes.ui_only, self.post["final"])
            self.device.queue.submit([enc.finish()])
            return
        shadows, due = self._plan_shadows(frame)
        self._write_frame_uniforms(frame, shadows)
        instances, ranges, casters = fd.pack_instances(frame.instances)
        particles = np.ascontiguousarray(frame.particles.astype(np.float32, copy=False))
        self._upload("instance_buf", instances)
        self._upload("particle_buf", particles)
        if shadows is not None:
            self._shadow_passes(enc, frame.cam, shadows, due, [(key, first, n) for key, (first, n) in casters.items()])
        draws = [(key, first, n) for key, (first, n) in ranges.items()]
        if self.has_water:
            self._mirror_pass(enc, frame.cam, draws)
        self._scene_pass(enc, frame.cam, draws, len(particles))
        self._post_passes(enc)
        self._fullscreen(enc, target_view, self.pipes.final, self.post["final"])
        self.device.queue.submit([enc.finish()])

    def _plan_shadows(self, frame: fd.FrameData) -> tuple[fd.ShadowRig | None, tuple[bool, ...]]:
        """The shadow rig this frame is lit with, and which of its cascade maps to redraw now."""
        self._frame_index += 1
        if frame.light.shadow_strength <= 0.0:
            self._shadow_rig = None
            return None, ()
        due = sh.cascades_due(self._frame_index, have_previous=self._shadow_rig is not None)
        self._shadow_rig = sh.carry_over(sh.shadow_rig(frame.cam, frame.light.sun_dir), self._shadow_rig, due)
        return self._shadow_rig, due

    def _upload(self, name: str, rows: np.ndarray) -> None:
        if len(rows):
            self._ensure_capacity(name, rows.nbytes)
            self.device.queue.write_buffer(getattr(self, name), 0, rows)

    def _write_frame_uniforms(self, frame: fd.FrameData, shadows: fd.ShadowRig | None) -> None:
        proj = c3.projection(self.width, self.height)
        self.device.queue.write_buffer(self.frame_buf, 0, self._frame_uniform(
            frame, frame.cam, proj, c3.horizon_shift(), self.height, shadows))
        if self.has_water:
            mirror_proj = c3.mirror_projection(self.width, self.height)
            self.device.queue.write_buffer(self.mirror_frame_buf, 0, self._frame_uniform(
                frame, c3.mirrored(frame.cam, WATER_LEVEL_M), mirror_proj, -c3.horizon_shift(),
                self.height // tg.MIRROR_DIV, shadows, mirror=True))

    def _frame_uniform(self, frame: fd.FrameData, cam: CameraPose, proj: np.ndarray, shift: float,
                       lines: int, shadows: fd.ShadowRig | None, mirror: bool = False) -> np.ndarray:
        view = c3.view(cam)
        inv_rot = np.linalg.inv(c3.view(replace(cam, x=0.0, y=0.0, z=0.0)))
        return fd.pack_frame_uniform(proj @ view, view, proj, inv_rot, cam, frame.light, frame.time,
                                     c3.focal_scale(), self.width / self.height, shift, float(lines),
                                     shadow=shadows, speed_blur=0.0 if mirror else frame.speed_blur, mirror=mirror)

    def _draw_meshes(self, rp, instance_buf, draws: list[MeshDraw]) -> None:
        if instance_buf is None or not draws:
            return
        rp.set_vertex_buffer(1, instance_buf)
        for key, first, count in draws:
            r = self.atlas.ranges.get(key)
            if r is not None and count:
                rp.draw(r.vertex_count, count, r.first_vertex, first)

    def _draw_terrain(self, rp) -> None:
        rp.set_vertex_buffer(0, self.terrain_vbuf)
        rp.set_index_buffer(self.terrain_ibuf, "uint32")
        rp.draw_indexed(self.terrain_index_count)

    def _scenery_in_view(self, cam: CameraPose) -> list[MeshDraw]:
        return draws_between(self.scenery, cam.z - SCENERY_BEHIND_M, cam.z + SCENERY_VIEW_M, cam.z + SCENERY_DETAIL_M)

    def _shadow_passes(self, enc, cam: CameraPose, shadows: fd.ShadowRig, due: tuple[bool, ...],
                       casters: list[MeshDraw]) -> None:
        """Depth of everything that can cast a shadow, seen from the sun, for each cascade due a redraw."""
        for i, far in enumerate(shadows.far):
            if not due[i]:
                continue
            self.device.queue.write_buffer(self.light_bufs[i], 0, c3.to_gpu(shadows.light_vp[i]))
            rp = enc.begin_render_pass(color_attachments=[], depth_stencil_attachment={
                "view": self.targets.shadow_layers[i], "depth_clear_value": 1.0,
                "depth_load_op": "clear", "depth_store_op": "store"})
            rp.set_bind_group(0, self.light_groups[i])
            if self.terrain_vbuf is not None:
                rp.set_pipeline(self.pipes.shadow_terrain)
                self._draw_terrain(rp)
            rp.set_pipeline(self.pipes.shadow_mesh)
            rp.set_vertex_buffer(0, self.atlas_buf)
            z_lo, z_hi = sh.caster_z_range(cam, far)
            self._draw_meshes(rp, self.scenery_buf, draws_between(self.scenery, z_lo, z_hi, cam.z + SCENERY_DETAIL_M))
            self._draw_meshes(rp, self.instance_buf, casters)
            rp.end()

    def _mirror_pass(self, enc, cam: CameraPose, draws: list[MeshDraw]) -> None:
        """The world as still water reflects it: seen by the camera's mirror image, everything under the
        water left out (the shaders do that), no particles."""
        rp = self._begin_world_pass(enc, self.targets.mirror, self.targets.mirror_depth, self.mirror_frame_group)
        behind = cam.z - SCENERY_BEHIND_M
        # scenery as far as the scene itself shows it, but always as the cheap far models
        self._draw_world(rp, draws_between(self.scenery, behind, cam.z + SCENERY_VIEW_M, behind), draws)
        rp.end()

    def _scene_pass(self, enc, cam: CameraPose, draws: list[MeshDraw], particle_count: int) -> None:
        rp = self._begin_world_pass(enc, self.targets.scene, self.targets.depth, self.frame_group)
        self._draw_world(rp, self._scenery_in_view(cam), draws)
        if particle_count:
            rp.set_pipeline(self.pipes.particles)
            rp.set_vertex_buffer(0, self.particle_buf)
            rp.draw(6, particle_count)
        rp.end()

    def _begin_world_pass(self, enc, colour, depth, frame_group):
        rp = enc.begin_render_pass(
            color_attachments=[{"view": colour, "load_op": "clear", "store_op": "store", "clear_value": BLACK}],
            depth_stencil_attachment={"view": depth, "depth_clear_value": 1.0,
                                      "depth_load_op": "clear", "depth_store_op": "store"})
        rp.set_bind_group(0, frame_group)
        return rp

    def _draw_world(self, rp, scenery: list[MeshDraw], draws: list[MeshDraw]) -> None:
        """Sky, ground, scenery and moving models, into whichever world pass is open."""
        rp.set_pipeline(self.pipes.sky)
        rp.draw(3)
        if self.terrain_vbuf is not None:
            rp.set_pipeline(self.pipes.terrain)
            rp.set_bind_group(1, self.palette_group)
            self._draw_terrain(rp)
        rp.set_pipeline(self.pipes.mesh)
        rp.set_vertex_buffer(0, self.atlas_buf)
        self._draw_meshes(rp, self.scenery_buf, scenery)
        self._draw_meshes(rp, self.instance_buf, draws)

    def _post_passes(self, enc) -> None:
        t, p = self.targets, self.pipes
        self._fullscreen(enc, t.bloom_a, p.bright, self.post["bright"])
        self._fullscreen(enc, t.bloom_b, p.blur_h, self.post["blur_h"])
        self._fullscreen(enc, t.bloom_a, p.blur_v, self.post["blur_v"])
        self._fullscreen(enc, t.occlusion_a, p.occlusion, self.post["occlusion"])
        self._fullscreen(enc, t.occlusion_b, p.occlusion_blur, self.post["occlusion_blur"])
        self._fullscreen(enc, t.ldr, p.composite, self.post["composite"])

    def _fullscreen(self, enc, view, pipeline, group) -> None:
        rp = enc.begin_render_pass(color_attachments=[{"view": view, "load_op": "clear", "store_op": "store",
                                                      "clear_value": BLACK}])
        rp.set_bind_group(0, self.frame_group)
        rp.set_pipeline(pipeline)
        rp.set_bind_group(1, group)
        rp.draw(3)
        rp.end()

    # --- offscreen helpers --------------------------------------------------------------------
    def offscreen_target(self):
        if self.output_tex is None:
            self.output_tex = self.device.create_texture(
                size=(self.width, self.height, 1), format=self.output_format,
                usage=wgpu.TextureUsage.RENDER_ATTACHMENT | wgpu.TextureUsage.COPY_SRC)
        return self.output_tex.create_view()

    def read_pixels(self) -> bytes:
        if self.output_tex is None:
            raise RenderError("nothing rendered offscreen yet")
        mem = self.device.queue.read_texture({"texture": self.output_tex},
                                             {"bytes_per_row": self.width * 4, "rows_per_image": self.height},
                                             (self.width, self.height, 1))
        return bytes(mem)
