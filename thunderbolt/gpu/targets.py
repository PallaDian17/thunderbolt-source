"""The textures the renderer draws into, and the bind groups that feed one pass's output to the next."""
from __future__ import annotations

from dataclasses import dataclass

from thunderbolt.gpu import api as wgpu
from thunderbolt.gpu import shadow
from thunderbolt.gpu.frame import SHADOW_CASCADES

HDR_FORMAT = wgpu.TextureFormat.rgba16float
DEPTH_FORMAT = wgpu.TextureFormat.depth32float
LDR_FORMAT = wgpu.TextureFormat.rgba8unorm          # holds display-encoded colour between composite and output
OCCLUSION_FORMAT = wgpu.TextureFormat.r8unorm
UI_FORMAT = wgpu.TextureFormat.rgba8unorm
BLOOM_DIV = 4
OCCLUSION_DIV = 2
MIRROR_DIV = 3                  # the water reflection is drawn at a third of the size: waves blur it anyway
ATTACH_AND_SAMPLE = wgpu.TextureUsage.RENDER_ATTACHMENT | wgpu.TextureUsage.TEXTURE_BINDING
FIXED_TARGETS = ("ui_texture", "ui", "shadow_map", "shadow_layers", "sampler", "shadow_sampler", "no_mirror")


@dataclass(frozen=True)
class Targets:
    scene: wgpu.GPUTextureView
    depth: wgpu.GPUTextureView
    bloom_a: wgpu.GPUTextureView
    bloom_b: wgpu.GPUTextureView
    occlusion_a: wgpu.GPUTextureView
    occlusion_b: wgpu.GPUTextureView
    ldr: wgpu.GPUTextureView
    mirror: wgpu.GPUTextureView                      # the world as still water reflects it, upside down
    mirror_depth: wgpu.GPUTextureView
    no_mirror: wgpu.GPUTextureView                   # one black texel, bound while the mirror itself is drawn
    ui_texture: wgpu.GPUTexture
    ui: wgpu.GPUTextureView
    shadow_map: wgpu.GPUTextureView                  # all cascades, as sampled by the scene shaders
    shadow_layers: tuple[wgpu.GPUTextureView, ...]   # one cascade each, as drawn into
    sampler: wgpu.GPUSampler
    shadow_sampler: wgpu.GPUSampler


def _fixed_targets(device: wgpu.GPUDevice, ui_size: tuple[int, int], ui_format: str = UI_FORMAT) -> dict:
    """The targets whose size does not follow the render size: the HUD texture and the shadow maps."""
    ui_texture = device.create_texture(size=(*ui_size, 1), format=ui_format,
                                       usage=wgpu.TextureUsage.TEXTURE_BINDING | wgpu.TextureUsage.COPY_DST)
    shadow_tex = device.create_texture(size=(shadow.RESOLUTION, shadow.RESOLUTION, SHADOW_CASCADES),
                                       format=DEPTH_FORMAT, usage=ATTACH_AND_SAMPLE)
    return {
        "ui_texture": ui_texture, "ui": ui_texture.create_view(),
        "no_mirror": device.create_texture(size=(1, 1, 1), format=HDR_FORMAT,
                                           usage=ATTACH_AND_SAMPLE).create_view(),
        "shadow_map": shadow_tex.create_view(dimension="2d-array"),
        "shadow_layers": tuple(shadow_tex.create_view(dimension="2d", base_array_layer=i, array_layer_count=1)
                               for i in range(SHADOW_CASCADES)),
        "sampler": device.create_sampler(mag_filter="linear", min_filter="linear",
                                         address_mode_u="clamp-to-edge", address_mode_v="clamp-to-edge"),
        "shadow_sampler": device.create_sampler(mag_filter="linear", min_filter="linear", compare="less-equal",
                                                address_mode_u="clamp-to-edge", address_mode_v="clamp-to-edge"),
    }


def make_targets(device: wgpu.GPUDevice, width: int, height: int, ui_size: tuple[int, int],
                 keep: Targets | None = None, ui_format: str = UI_FORMAT) -> Targets:
    """Targets for a render size. `keep` hands on the earlier HUD texture and shadow maps, which a
    change of render size leaves valid, so a resize neither reallocates nor redraws them."""
    def view(divisor: int, fmt: str) -> wgpu.GPUTextureView:
        size = (max(1, width // divisor), max(1, height // divisor), 1)
        return device.create_texture(size=size, format=fmt, usage=ATTACH_AND_SAMPLE).create_view()

    fixed = ({name: getattr(keep, name) for name in FIXED_TARGETS} if keep is not None
             else _fixed_targets(device, ui_size, ui_format))
    return Targets(
        scene=view(1, HDR_FORMAT), depth=view(1, DEPTH_FORMAT),
        bloom_a=view(BLOOM_DIV, HDR_FORMAT), bloom_b=view(BLOOM_DIV, HDR_FORMAT),
        occlusion_a=view(OCCLUSION_DIV, OCCLUSION_FORMAT), occlusion_b=view(OCCLUSION_DIV, OCCLUSION_FORMAT),
        ldr=view(1, LDR_FORMAT), mirror=view(MIRROR_DIV, HDR_FORMAT), mirror_depth=view(MIRROR_DIV, DEPTH_FORMAT),
        **fixed)


def post_groups(device: wgpu.GPUDevice, layout: wgpu.GPUBindGroupLayout, t: Targets) -> dict[str, wgpu.GPUBindGroup]:
    """One bind group per full-screen pass. A pass never reads the texture it is writing."""
    def group(source, bloom, occlusion):
        return device.create_bind_group(layout=layout, entries=[
            {"binding": 0, "resource": source}, {"binding": 1, "resource": t.sampler},
            {"binding": 2, "resource": bloom}, {"binding": 3, "resource": t.ui},
            {"binding": 4, "resource": t.depth}, {"binding": 5, "resource": occlusion}])

    return {
        "bright": group(t.scene, t.bloom_b, t.occlusion_b),
        "blur_h": group(t.bloom_a, t.scene, t.occlusion_b),
        "blur_v": group(t.bloom_b, t.scene, t.occlusion_b),
        "occlusion": group(t.scene, t.bloom_a, t.occlusion_b),
        "occlusion_blur": group(t.occlusion_a, t.bloom_a, t.occlusion_a),
        "composite": group(t.scene, t.bloom_a, t.occlusion_b),
        "final": group(t.ldr, t.bloom_a, t.occlusion_b),
    }
