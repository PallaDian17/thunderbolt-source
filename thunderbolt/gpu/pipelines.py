"""Builds every render pipeline once. Vertex layouts here must match gpu/geometry.py and gpu/frame.py."""
from __future__ import annotations

from dataclasses import dataclass

from thunderbolt.gpu import api as wgpu
from thunderbolt.gpu import frame as fd
from thunderbolt.gpu.geometry import VERTEX_STRIDE
from thunderbolt.gpu.shaders import source

MESH_VERTEX_LAYOUT = {
    "array_stride": VERTEX_STRIDE, "step_mode": "vertex",
    "attributes": [
        {"format": "float32x3", "offset": 0, "shader_location": 0},
        {"format": "float32x3", "offset": 12, "shader_location": 1},
        {"format": "float32x3", "offset": 24, "shader_location": 2},
        {"format": "float32x3", "offset": 36, "shader_location": 3},
    ],
}
INSTANCE_LAYOUT = {
    "array_stride": fd.INSTANCE_STRIDE, "step_mode": "instance",
    "attributes": [{"format": "float32x4", "offset": 16 * i, "shader_location": 4 + i} for i in range(5)],
}
TERRAIN_LAYOUT = {
    "array_stride": 24, "step_mode": "vertex",
    "attributes": [{"format": "float32x3", "offset": 0, "shader_location": 0},
                   {"format": "float32x3", "offset": 12, "shader_location": 1}],
}
PARTICLE_LAYOUT = {
    "array_stride": fd.PARTICLE_STRIDE, "step_mode": "instance",
    "attributes": [
        {"format": "float32x3", "offset": 0, "shader_location": 0},
        {"format": "float32", "offset": 12, "shader_location": 1},
        {"format": "float32x4", "offset": 16, "shader_location": 2},
        {"format": "float32x2", "offset": 32, "shader_location": 3},
    ],
}
# The depth-only shadow shader reads position and the model matrix, not normals, colours or tint.
SHADOW_MESH_LAYOUT = {**MESH_VERTEX_LAYOUT, "attributes": MESH_VERTEX_LAYOUT["attributes"][:1]}
SHADOW_INSTANCE_LAYOUT = {**INSTANCE_LAYOUT, "attributes": INSTANCE_LAYOUT["attributes"][:4]}
SHADOW_TERRAIN_LAYOUT = {**TERRAIN_LAYOUT, "attributes": TERRAIN_LAYOUT["attributes"][:1]}
ALPHA_BLEND = {
    "color": {"src_factor": "one", "dst_factor": "one-minus-src-alpha", "operation": "add"},
    "alpha": {"src_factor": "one", "dst_factor": "one-minus-src-alpha", "operation": "add"},
}
SHADOW_SLOPE_BIAS = 2.0
SHADOW_CONSTANT_BIAS = 2
FRAGMENT = wgpu.ShaderStage.FRAGMENT
BOTH_STAGES = wgpu.ShaderStage.VERTEX | wgpu.ShaderStage.FRAGMENT
UNIFORM = {"buffer": {"type": "uniform"}}
COLOUR_TEXTURE = {"texture": {"sample_type": "float", "view_dimension": "2d"}}
DEPTH_TEXTURE = {"texture": {"sample_type": "depth", "view_dimension": "2d"}}


@dataclass(frozen=True)
class Pipelines:
    frame_layout: wgpu.GPUBindGroupLayout
    palette_layout: wgpu.GPUBindGroupLayout
    post_layout: wgpu.GPUBindGroupLayout
    light_layout: wgpu.GPUBindGroupLayout
    sky: wgpu.GPURenderPipeline
    terrain: wgpu.GPURenderPipeline
    mesh: wgpu.GPURenderPipeline
    particles: wgpu.GPURenderPipeline
    shadow_mesh: wgpu.GPURenderPipeline
    shadow_terrain: wgpu.GPURenderPipeline
    bright: wgpu.GPURenderPipeline
    blur_h: wgpu.GPURenderPipeline
    blur_v: wgpu.GPURenderPipeline
    occlusion: wgpu.GPURenderPipeline
    occlusion_blur: wgpu.GPURenderPipeline
    composite: wgpu.GPURenderPipeline
    final: wgpu.GPURenderPipeline
    ui_only: wgpu.GPURenderPipeline


def _depth(write: bool, compare: str = "less") -> dict:
    return {"format": "depth32float", "depth_write_enabled": write, "depth_compare": compare}


def _bind_layouts(device: wgpu.GPUDevice) -> dict[str, wgpu.GPUBindGroupLayout]:
    frame = device.create_bind_group_layout(entries=[
        {"binding": 0, "visibility": BOTH_STAGES, **UNIFORM},
        {"binding": 1, "visibility": FRAGMENT, "texture": {"sample_type": "depth", "view_dimension": "2d-array"}},
        {"binding": 2, "visibility": FRAGMENT, "sampler": {"type": "comparison"}},
        {"binding": 3, "visibility": FRAGMENT, **COLOUR_TEXTURE},
    ])
    palette = device.create_bind_group_layout(entries=[
        {"binding": 0, "visibility": BOTH_STAGES, **UNIFORM},
        {"binding": 1, "visibility": FRAGMENT, **COLOUR_TEXTURE},
        {"binding": 2, "visibility": FRAGMENT, "sampler": {"type": "filtering"}},
    ])
    post = device.create_bind_group_layout(entries=[
        {"binding": 0, "visibility": FRAGMENT, **COLOUR_TEXTURE},
        {"binding": 1, "visibility": FRAGMENT, "sampler": {"type": "filtering"}},
        {"binding": 2, "visibility": FRAGMENT, **COLOUR_TEXTURE},
        {"binding": 3, "visibility": FRAGMENT, **COLOUR_TEXTURE},
        {"binding": 4, "visibility": FRAGMENT, **DEPTH_TEXTURE},
        {"binding": 5, "visibility": FRAGMENT, **COLOUR_TEXTURE},
    ])
    light = device.create_bind_group_layout(entries=[{"binding": 0, "visibility": wgpu.ShaderStage.VERTEX, **UNIFORM}])
    return {"frame": frame, "palette": palette, "post": post, "light": light}


# The world is left-handed (x right, y up, z forward), so a face seen from outside winds clockwise.
MESH_FRONT_FACE = "cw"


def _shadow_pipeline(device: wgpu.GPUDevice, layout, module, entry: str, buffers: list) -> wgpu.GPURenderPipeline:
    """Depth only: no fragment stage. Both faces are drawn, with a slope bias to keep acne away."""
    return device.create_render_pipeline(
        layout=layout,
        vertex={"module": module, "entry_point": entry, "buffers": buffers},
        primitive={"topology": "triangle-list", "front_face": "ccw", "cull_mode": "none"},
        depth_stencil={**_depth(True), "depth_bias": SHADOW_CONSTANT_BIAS, "depth_bias_slope_scale": SHADOW_SLOPE_BIAS},
        multisample={"count": 1, "mask": 0xFFFFFFFF, "alpha_to_coverage_enabled": False},
    )


def make_pipelines(device: wgpu.GPUDevice, output_format: str, hdr_format: str, ldr_format: str,
                   occlusion_format: str) -> Pipelines:
    modules = {name: device.create_shader_module(code=source(name))
               for name in ("sky", "mesh", "terrain", "particles", "post", "shadow")}
    binds = _bind_layouts(device)
    layouts = {
        "frame": device.create_pipeline_layout(bind_group_layouts=[binds["frame"]]),
        "terrain": device.create_pipeline_layout(bind_group_layouts=[binds["frame"], binds["palette"]]),
        "post": device.create_pipeline_layout(bind_group_layouts=[binds["frame"], binds["post"]]),
        "light": device.create_pipeline_layout(bind_group_layouts=[binds["light"]]),
    }

    def pipeline(module: str, fs: str, buffers: list, target_format: str, depth: dict | None,
                 blend: dict | None = None, cull: str = "back", layout: str = "frame",
                 front: str = "ccw") -> wgpu.GPURenderPipeline:
        target = {"format": target_format}
        if blend is not None:
            target["blend"] = blend
        return device.create_render_pipeline(
            layout=layouts[layout],
            vertex={"module": modules[module], "entry_point": "vs_main", "buffers": buffers},
            primitive={"topology": "triangle-list", "front_face": front, "cull_mode": cull},
            depth_stencil=depth,
            multisample={"count": 1, "mask": 0xFFFFFFFF, "alpha_to_coverage_enabled": False},
            fragment={"module": modules[module], "entry_point": fs, "targets": [target]},
        )

    def post(fs: str, target_format: str) -> wgpu.GPURenderPipeline:
        return pipeline("post", fs, [], target_format, None, cull="none", layout="post")

    return Pipelines(
        frame_layout=binds["frame"], palette_layout=binds["palette"], post_layout=binds["post"],
        light_layout=binds["light"],
        sky=pipeline("sky", "fs_main", [], hdr_format, _depth(False, "always"), cull="none"),
        terrain=pipeline("terrain", "fs_main", [TERRAIN_LAYOUT], hdr_format, _depth(True), cull="none", layout="terrain"),
        mesh=pipeline("mesh", "fs_main", [MESH_VERTEX_LAYOUT, INSTANCE_LAYOUT], hdr_format, _depth(True),
                      front=MESH_FRONT_FACE),
        particles=pipeline("particles", "fs_main", [PARTICLE_LAYOUT], hdr_format, _depth(False), ALPHA_BLEND, cull="none"),
        shadow_mesh=_shadow_pipeline(device, layouts["light"], modules["shadow"], "vs_mesh",
                                     [SHADOW_MESH_LAYOUT, SHADOW_INSTANCE_LAYOUT]),
        shadow_terrain=_shadow_pipeline(device, layouts["light"], modules["shadow"], "vs_terrain", [SHADOW_TERRAIN_LAYOUT]),
        bright=post("fs_bright", hdr_format), blur_h=post("fs_blur_h", hdr_format), blur_v=post("fs_blur_v", hdr_format),
        occlusion=post("fs_occlusion", occlusion_format), occlusion_blur=post("fs_occlusion_blur", occlusion_format),
        composite=post("fs_composite", ldr_format), final=post("fs_final", output_format),
        ui_only=post("fs_ui_only", output_format),
    )
