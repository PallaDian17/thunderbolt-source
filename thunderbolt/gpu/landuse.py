"""A map of what stands where on the ground: roads, villages, forest and bare earth around the targets.

Built once per level in numpy. The terrain shader paints from it and the scenery placer plants
trees and houses from it, so the two always agree.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass

import numpy as np

from thunderbolt.gpu.biome import Biome, biome_for
from thunderbolt.gpu.terrain import _fbm, _smoothstep, heights, style_for
from thunderbolt.world.level import Level

TEXEL_M = 8.0
MARGIN_X_M = 1800.0          # the map reaches this far beyond the playable half width
BEFORE_M = 600.0
AFTER_M = 2600.0
SDF_RANGE_M = 32.0           # road distances are stored up to this many metres
ROAD_BESIDE_TARGET_M = 18.0
FOREST_SCALE_M = 380.0
URBAN_SCALE_M = 520.0
VILLAGE_MAX_HEIGHT_M = 16.0
MAX_VILLAGES = 6             # each brings a lane, and the shader draws at most MAX_ROADS roads
MAX_ROADS = 8
VILLAGE_RADIUS_M = (70.0, 120.0)
VILLAGE_OFFSET_M = (90.0, 460.0)       # how far outside the corridor a village centre sits
TARGET_CLEARING_M = 55.0
GUN_CLEARING_M = 22.0
ROAD_VERGE_M = 9.0
WATERLINE_M = 0.5
CHANNEL_ROAD, CHANNEL_FOREST, CHANNEL_TOWN, CHANNEL_DIRT = 0, 1, 2, 3


@dataclass(frozen=True)
class Road:
    """A meandering line. along_z: x = base + wiggle(z - anchor); otherwise z = base + wiggle(x - anchor)."""
    along_z: bool
    base: float
    anchor: float
    amp_a: float
    wave_a: float            # radians per metre
    amp_b: float
    wave_b: float

    def position(self, t: np.ndarray | float) -> np.ndarray | float:
        u = t - self.anchor
        return self.base + self.amp_a * np.sin(u * self.wave_a) + self.amp_b * np.sin(u * self.wave_b)

    def slope(self, t: np.ndarray | float) -> np.ndarray | float:
        u = t - self.anchor
        return self.amp_a * self.wave_a * np.cos(u * self.wave_a) + self.amp_b * self.wave_b * np.cos(u * self.wave_b)

    def distance(self, x: np.ndarray, z: np.ndarray) -> np.ndarray:
        along, across = (z, x) if self.along_z else (x, z)
        return np.abs(across - self.position(along)) / np.sqrt(1.0 + self.slope(along) ** 2)


@dataclass(frozen=True)
class Village:
    x: float
    z: float
    radius: float
    road: Road               # the lane the houses line up along


@dataclass(frozen=True)
class LandUse:
    data: np.ndarray         # (rows = z, cols = x, 4) uint8: road distance, forest, town, bare earth
    x0: float                # world x of the map's left edge
    z0: float                # world z of the map's near edge
    texel: float
    roads: tuple[Road, ...]
    villages: tuple[Village, ...]

    @property
    def size_m(self) -> tuple[float, float]:
        rows, cols = self.data.shape[:2]
        return cols * self.texel, rows * self.texel

    def sample(self, x: np.ndarray, z: np.ndarray) -> np.ndarray:
        """Nearest texel for world points, as floats 0..1 with shape (..., 4). Outside the map: the edge."""
        rows, cols = self.data.shape[:2]
        col = np.clip(((np.asarray(x) - self.x0) / self.texel).astype(np.int64), 0, cols - 1)
        row = np.clip(((np.asarray(z) - self.z0) / self.texel).astype(np.int64), 0, rows - 1)
        return self.data[row, col].astype(np.float64) / 255.0

    def road_distance(self, x: np.ndarray, z: np.ndarray) -> np.ndarray:
        return self.sample(x, z)[..., CHANNEL_ROAD] * SDF_RANGE_M


def _main_roads(level: Level, rng: random.Random) -> list[Road]:
    """One road up the valley past the primary target, and one across it through the target."""
    target = level.primary
    side = rng.choice((-1.0, 1.0))
    up = Road(True, target.x + side * ROAD_BESIDE_TARGET_M, target.z, rng.uniform(40.0, 70.0),
              2 * math.pi / rng.uniform(1200.0, 1700.0), rng.uniform(15.0, 28.0), 2 * math.pi / rng.uniform(420.0, 620.0))
    across = Road(False, target.z + rng.choice((-1.0, 1.0)) * ROAD_BESIDE_TARGET_M, target.x, rng.uniform(8.0, 16.0),
                  2 * math.pi / rng.uniform(700.0, 1100.0), 0.0, 0.0)
    return [up, across]


def _village_sites(level: Level, biome: Biome, theme_key: str, seed: int, rng: random.Random) -> list[Village]:
    if biome.villages_per_km <= 0:
        return []
    style = style_for(theme_key)
    spacing = 1000.0 / biome.villages_per_km
    out: list[Village] = []
    z = rng.uniform(0.3, 0.9) * spacing
    side = rng.choice((-1.0, 1.0))
    while z < level.length + AFTER_M * 0.5 and len(out) < MAX_VILLAGES:
        side = -side                                   # villages alternate sides of the valley
        for _ in range(6):
            x = side * (level.half_width + rng.uniform(*VILLAGE_OFFSET_M))
            height = float(heights(np.array([x]), np.array([z]), style, level.half_width, seed, level.length)[0])
            if height <= VILLAGE_MAX_HEIGHT_M and not (style.water and height < WATERLINE_M):
                lane = Road(False, z, x, rng.uniform(25.0, 60.0), 2 * math.pi / rng.uniform(900.0, 1500.0),
                            rng.uniform(8.0, 18.0), 2 * math.pi / rng.uniform(300.0, 500.0))
                out.append(Village(x, z, rng.uniform(*VILLAGE_RADIUS_M), lane))
                break
        z += spacing * rng.uniform(0.7, 1.3)
    return out


def _clearings(level: Level) -> list[tuple[float, float, float]]:
    """(x, z, radius) of ground that must stay open: targets and gun positions."""
    spots = [(t.x, t.z, TARGET_CLEARING_M) for t in level.targets]
    spots += [(h.x, h.z, GUN_CLEARING_M) for h in level.hazards if h.kind in ("flak", "searchlight", "balloon")]
    spots += [(h.x + dx, h.z, GUN_CLEARING_M) for h in level.hazards if h.kind == "wall"
              for dx in np.arange(-h.width / 2, h.width / 2 + 1.0, GUN_CLEARING_M)]
    return spots


def _disc_mask(gx: np.ndarray, gz: np.ndarray, spots: list[tuple[float, float, float]], soft: float) -> np.ndarray:
    """1 at the centre of any spot, easing to 0 at its radius. `soft` is the eased fraction of the radius.

    Each spot only touches the texels inside its own bounding box, so many spots stay cheap.
    """
    mask = np.zeros_like(gx)
    xs, zs = gx[0], gz[:, 0]
    for x, z, radius in spots:
        c0, c1 = np.searchsorted(xs, (x - radius, x + radius))
        r0, r1 = np.searchsorted(zs, (z - radius, z + radius))
        if c0 == c1 or r0 == r1:
            continue
        d = np.hypot(gx[r0:r1, c0:c1] - x, gz[r0:r1, c0:c1] - z)
        disc = 1.0 - _smoothstep((d - radius * (1.0 - soft)) / max(1.0, radius * soft))
        mask[r0:r1, c0:c1] = np.maximum(mask[r0:r1, c0:c1], disc)
    return mask


def _coverage(noise: np.ndarray, fraction: float) -> np.ndarray:
    """Turn fbm noise in [-1, 1] into a soft mask that covers roughly `fraction` of the area."""
    if fraction <= 0.0:
        return np.zeros_like(noise)
    threshold = 0.42 - 0.84 * min(1.0, fraction)        # fbm of four octaves rarely leaves +-0.45
    return _smoothstep((noise - threshold) / 0.1)


def build_landuse(level: Level, theme_key: str, seed: int) -> LandUse:
    biome, style = biome_for(theme_key), style_for(theme_key)
    rng = random.Random(seed * 7919 + 13)
    x0, z0 = -(level.half_width + MARGIN_X_M), -BEFORE_M
    xs = np.arange(x0, -x0, TEXEL_M) + TEXEL_M / 2
    zs = np.arange(z0, level.length + AFTER_M, TEXEL_M) + TEXEL_M / 2
    gx, gz = np.meshgrid(xs, zs)
    height = heights(gx, gz, style, level.half_width, seed, level.length)
    land = height > WATERLINE_M if style.water else np.ones_like(gx, dtype=bool)

    villages = _village_sites(level, biome, theme_key, seed, rng)
    roads = (_main_roads(level, rng) + [v.road for v in villages]) if biome.roads else []
    road_d = np.full_like(gx, SDF_RANGE_M)
    for road in roads:
        road_d = np.minimum(road_d, road.distance(gx, gz))
    road_d = np.where(land, road_d, SDF_RANGE_M)

    town = _disc_mask(gx, gz, [(v.x, v.z, v.radius) for v in villages], soft=0.5)
    town = np.maximum(town, _coverage(_fbm(gx, gz, seed + 53, URBAN_SCALE_M, 0.5), biome.urban))
    open_ground = _disc_mask(gx, gz, _clearings(level), soft=0.4)
    forest = _coverage(_fbm(gx, gz, seed + 29, FOREST_SCALE_M, 0.55), biome.forest)
    forest = forest * (1.0 - town) * (1.0 - open_ground) * _smoothstep((road_d - ROAD_VERGE_M) / 8.0)
    dirt = _disc_mask(gx, gz, [(x, z, r * 0.6) for x, z, r in _clearings(level)], soft=0.7)

    layers = [road_d / SDF_RANGE_M, forest * land, town * land, dirt * land]
    data = (np.clip(np.stack(layers, axis=-1), 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
    return LandUse(data, x0, z0, TEXEL_M, tuple(roads), tuple(villages))
