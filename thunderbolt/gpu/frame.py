"""Plain data handed from the game to the GPU renderer each frame. No pygame, no wgpu."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from thunderbolt.gpu.biome import DEFAULT_BIOME, Biome
from thunderbolt.gpu.landuse import MAX_ROADS, Road
from thunderbolt.render.projector import CameraPose

Colour3 = tuple[float, float, float]
PARTICLE_FLOATS = 10          # pos3, size, rgba, softness, then 0 for smoke or 1 + cover for light (render/plume.py)
PARTICLE_STRIDE = PARTICLE_FLOATS * 4
INSTANCE_FLOATS = 20          # mat4 (column major) + tint rgba
INSTANCE_STRIDE = INSTANCE_FLOATS * 4
SHADOW_CASCADES = 3
FRAME_UNIFORM_BYTES = 704     # struct Frame in shaders/common.wgsl: seven mat4 then sixteen vec4
PALETTE_VEC4S = 11 + 2 * MAX_ROADS   # struct Palette in shaders/terrain.wgsl
PALETTE_BYTES = PALETTE_VEC4S * 16
MAIN_ROAD_HALF_WIDTH_M = 3.2
LANE_HALF_WIDTH_M = 2.2
DISPLAY_GAMMA = 2.2             # matches srgb_to_linear in shaders/common.wgsl
MAIN_ROADS = 2                       # the first roads of a level are the highways; the rest are village lanes
IDENTITY = np.eye(4)


@dataclass(frozen=True)
class LightRig:
    sun_dir: tuple[float, float, float]      # unit vector towards the sun
    sun_colour: Colour3                      # linear rgb
    sun_intensity: float
    ambient: float
    sky_hemi: Colour3
    ground_hemi: Colour3
    sky_top: Colour3
    sky_bottom: Colour3
    fog_colour: Colour3
    fog_distance: float                      # visual range in metres (see gpu/atmosphere.py)
    night: float = 0.0
    exposure: float = 1.0
    clouds: float = 0.45
    water: bool = False
    haze_height: float = 260.0               # metres: haze thins with altitude at this scale
    world_fade: float = 6400.0               # metres: everything is pure haze by here (the mesh edge)
    saturation: float = 1.0
    contrast: float = 1.0
    vignette: float = 0.4
    ambient_occlusion: float = 0.7
    shadow_strength: float = 1.0
    tint_shadow: Colour3 = (1.0, 1.0, 1.0)   # colour grade multiplied into the darks
    tint_high: Colour3 = (1.0, 1.0, 1.0)     # ... and into the lights


@dataclass(frozen=True)
class ShadowRig:
    """Light-space matrices for the shadow cascades, nearest first. far = 0 switches shadows off."""
    light_vp: tuple[np.ndarray, ...] = (IDENTITY,) * SHADOW_CASCADES
    far: tuple[float, ...] = (0.0,) * SHADOW_CASCADES          # view distance each cascade covers
    texel_m: tuple[float, ...] = (1.0,) * SHADOW_CASCADES      # metres of ground per shadow texel
    depth_range: tuple[float, ...] = (1.0,) * SHADOW_CASCADES  # metres spanned by shadow depth 0..1


@dataclass(frozen=True)
class TerrainPalette:
    low: Colour3
    high: Colour3
    water: Colour3
    snow_line: float
    roughness: float
    half_width: float
    length: float
    is_water: bool = False
    biome: Biome = DEFAULT_BIOME
    roads: tuple[Road, ...] = ()
    map_rect: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0)   # land-use map: x0, z0, width, depth (m)


@dataclass(frozen=True)
class InstanceDraw:
    key: str
    matrix: np.ndarray                       # 4x4 model matrix (row-major, column vectors)
    tint: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 0.0)
    shadow: bool = True


@dataclass
class FrameData:
    cam: CameraPose
    light: LightRig
    time: float
    instances: list[InstanceDraw] = field(default_factory=list)
    particles: np.ndarray = field(default_factory=lambda: np.zeros((0, PARTICLE_FLOATS), dtype=np.float32))
    speed_blur: float = 0.0                  # 0..1: how hard the edges of the frame streak


def pack_frame_uniform(view_proj: np.ndarray, view: np.ndarray, proj: np.ndarray, inv_view_rot: np.ndarray,
                       cam: CameraPose, light: LightRig, time: float, focal_scale: float, aspect: float,
                       horizon_shift: float, render_height: float = 720.0, shadow: ShadowRig | None = None,
                       speed_blur: float = 0.0, mirror: bool = False) -> np.ndarray:
    """Matches struct Frame in shaders/common.wgsl (FRAME_UNIFORM_BYTES).

    `mirror` marks the pass that draws the world as the water reflects it.
    """
    from thunderbolt.render.camera3d import to_gpu
    shadow = shadow or ShadowRig()
    vecs = np.array([
        [cam.x, cam.y, cam.z, time],
        [*light.sun_dir, light.sun_intensity],
        [*light.sun_colour, light.ambient],
        [*light.sky_hemi, light.clouds],
        [*light.ground_hemi, light.world_fade],
        [*light.fog_colour, light.fog_distance],
        [light.haze_height, 1.0 if light.water else 0.0, light.night, light.exposure],
        [focal_scale, aspect, horizon_shift, render_height],
        [*light.sky_top, speed_blur],
        [*light.sky_bottom, 1.0 if mirror else 0.0],
        [*shadow.far[:SHADOW_CASCADES], light.shadow_strength],
        [*(t / d for t, d in zip(shadow.texel_m, shadow.depth_range)), 0.0],
        [light.saturation, light.contrast, light.vignette, light.ambient_occlusion],
        [*light.tint_shadow, 0.0],
        [*light.tint_high, 0.0],
        [*shadow.texel_m[:SHADOW_CASCADES], 0.0],
    ], dtype=np.float32)
    mats = [view_proj, view, proj, inv_view_rot, *shadow.light_vp[:SHADOW_CASCADES]]
    return np.concatenate([to_gpu(m).ravel() for m in mats] + [vecs.ravel()]).astype(np.float32)


def _road_rows(roads: tuple[Road, ...]) -> list[list[float]]:
    rows: list[list[float]] = []
    for i, road in enumerate(roads[:MAX_ROADS]):
        half_width = MAIN_ROAD_HALF_WIDTH_M if i < MAIN_ROADS else LANE_HALF_WIDTH_M
        rows.append([1.0 if road.along_z else 0.0, road.base, road.anchor, half_width])
        rows.append([road.amp_a, road.wave_a, road.amp_b, road.wave_b])
    return rows + [[0.0] * 4] * (2 * MAX_ROADS - len(rows))


def _to_linear(colour: tuple[float, float, float]) -> tuple[float, ...]:
    """Display-encoded 0..1 colour to linear light, done here once so the shader does not do it per pixel."""
    return tuple(max(v, 0.0) ** DISPLAY_GAMMA for v in colour)


def pack_palette(p: TerrainPalette) -> np.ndarray:
    """Matches struct Palette in shaders/terrain.wgsl (PALETTE_BYTES). Colours go out in linear light."""
    b = p.biome
    x0, z0, width, depth = p.map_rect
    return np.array([
        [*_to_linear(p.low), p.snow_line],
        [*_to_linear(p.high), p.roughness],
        [*_to_linear(p.water), 1.0 if p.is_water else 0.0],
        [p.half_width, p.length, b.dunes, b.beach],
        [b.fields, b.field_size, b.hedges, b.urban],
        [*_to_linear(b.field_a), float(min(len(p.roads), MAX_ROADS))],
        [*_to_linear(b.field_b), 0.0],
        [*_to_linear(b.forest_floor), b.forest],
        [*_to_linear(b.road_colour), 0.0],
        [*_to_linear(b.town_colour), 0.0],
        [x0, z0, 1.0 / width, 1.0 / depth],
        *_road_rows(p.roads),
    ], dtype=np.float32).ravel()


def pack_instances(draws: list[InstanceDraw]) -> tuple[np.ndarray, dict[str, tuple[int, int]], dict[str, tuple[int, int]]]:
    """Group instances by mesh key, shadow casters first within each key.

    Returns (instance array, key -> (first, count), key -> (first, count of shadow casters)).
    """
    from thunderbolt.render.camera3d import to_gpu
    by_key: dict[str, list[InstanceDraw]] = {}
    for d in draws:
        by_key.setdefault(d.key, []).append(d)
    rows: list[np.ndarray] = []
    ranges: dict[str, tuple[int, int]] = {}
    casters: dict[str, tuple[int, int]] = {}
    first = 0
    for key, group in by_key.items():
        ordered = [d for d in group if d.shadow] + [d for d in group if not d.shadow]
        rows += [np.concatenate([to_gpu(d.matrix).ravel(), np.asarray(d.tint, dtype=np.float32)]) for d in ordered]
        ranges[key] = (first, len(ordered))
        n_casters = sum(1 for d in group if d.shadow)
        if n_casters:
            casters[key] = (first, n_casters)
        first += len(ordered)
    inst = np.stack(rows).astype(np.float32) if rows else np.zeros((0, INSTANCE_FLOATS), dtype=np.float32)
    return inst, ranges, casters
