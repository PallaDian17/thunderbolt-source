"""Plants the static scenery for a level: forests, lone trees, villages, city blocks and boulders.

Pure numpy, deterministic per level. Everything is placed from the land-use map, so trees stand
where the ground is painted as forest and houses line the painted lanes. The result is one packed
instance array that the renderer uploads once.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from thunderbolt.gpu.biome import Biome, biome_for
from thunderbolt.gpu.frame import INSTANCE_FLOATS
from thunderbolt.gpu.landuse import (CHANNEL_DIRT, CHANNEL_FOREST, CHANNEL_TOWN, WATERLINE_M, LandUse, Village,
                                     _clearings)
from thunderbolt.gpu.terrain import heights, style_for
from thunderbolt.world.level import Level

TREE_SPACING_M = 12.0
TREE_BAND_M = 1100.0          # trees are planted this far beyond the playable half width
TREE_BEFORE_M = 250.0
TREE_AFTER_M = 1500.0
TREE_FULL_DENSITY_M = 300.0   # beyond this distance from the corridor the planting thins out
TREE_FAR_DENSITY = 0.35
MAX_TREES = 14000
HOUSE_SPACING_M = 15.0
HOUSE_SETBACK_M = (10.0, 15.0)
LANDMARK_SETBACK_M = 26.0
CITY_BLOCK_M = 72.0           # must match the street grid in shaders/terrain.wgsl
CITY_LOTS_M = (22.0, 54.0)
CITY_BAND_M = 650.0
CITY_MIN_X_M = 75.0           # the centre lane stays free of visual-only buildings
CITY_FILL = 0.8
ROAD_CLEARANCE_M = 7.0
PROP_CLEARANCE_M = 14.0
LOD_KEYS = {"pine": "conifer_far", "oak": "broadleaf_far", "palm": "palm_far"}
HOUSE_TINTS = ((1.0, 1.0, 1.0), (0.92, 0.88, 0.82), (1.05, 0.98, 0.9), (0.86, 0.88, 0.92), (0.98, 0.9, 0.84))


@dataclass(frozen=True)
class Placement:
    """Where instances of one model stand. All arrays have the same length."""
    key: str
    x: np.ndarray
    z: np.ndarray
    yaw: np.ndarray           # radians
    scale: np.ndarray         # horizontal scale
    scale_y: np.ndarray
    tint: np.ndarray          # (n, 3)


@dataclass(frozen=True)
class SceneryGroup:
    key: str                  # model drawn close to the camera
    far_key: str              # cheaper model drawn further away (may be the same)
    first: int
    count: int


@dataclass(frozen=True)
class Scenery:
    instances: np.ndarray     # (N, INSTANCE_FLOATS) float32, grouped by model, each group sorted by z
    z: np.ndarray             # (N,) world z of every instance, in the same order
    groups: tuple[SceneryGroup, ...]

    def count(self, *keys: str) -> int:
        return sum(g.count for g in self.groups if g.key in keys)


EMPTY = Scenery(np.zeros((0, INSTANCE_FLOATS), dtype=np.float32), np.zeros(0), ())
MeshDraw = tuple[str, int, int]   # model key, first instance, instance count


def draws_between(scenery: Scenery, z_lo: float, z_hi: float, detail_z: float) -> list[MeshDraw]:
    """What to draw of the scenery standing between two world z planes.

    Every group is sorted by z, so its visible part is one run of instances. That run is split at
    `detail_z`: the full model nearer than it, the cheap far model beyond.
    """
    out: list[MeshDraw] = []
    for g in scenery.groups:
        z = scenery.z[g.first:g.first + g.count]
        lo, split, hi = (int(v) for v in np.searchsorted(z, (z_lo, min(max(detail_z, z_lo), z_hi), z_hi)))
        if g.far_key == g.key:
            split = hi
        if split > lo:
            out.append((g.key, g.first + lo, split - lo))
        if hi > split:
            out.append((g.far_key, g.first + split, hi - split))
    return out


def _jittered_grid(x_lo: float, x_hi: float, z_lo: float, z_hi: float, spacing: float,
                   rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    gx, gz = np.meshgrid(np.arange(x_lo, x_hi, spacing), np.arange(z_lo, z_hi, spacing))
    jitter = spacing * 0.45
    return (gx.ravel() + rng.uniform(-jitter, jitter, gx.size), gz.ravel() + rng.uniform(-jitter, jitter, gz.size))


def _clear_of(x: np.ndarray, z: np.ndarray, spots: list[tuple[float, float, float]]) -> np.ndarray:
    """True for points outside every (x, z, radius) spot."""
    keep = np.ones(len(x), dtype=bool)
    for sx, sz, radius in spots:
        keep &= np.hypot(x - sx, z - sz) > radius
    return keep


def _keep_out(level: Level) -> list[tuple[float, float, float]]:
    return _clearings(level) + [(p.x, p.z, PROP_CLEARANCE_M) for p in level.props]


def _tree_tints(n: int, rng: np.random.Generator) -> np.ndarray:
    shade = rng.uniform(0.78, 1.12, n)
    return np.stack([shade * rng.uniform(0.92, 1.08, n), shade, shade * rng.uniform(0.9, 1.05, n)], axis=-1)


def _trees(level: Level, biome: Biome, land: LandUse, rng: np.random.Generator) -> list[Placement]:
    reach = level.half_width + TREE_BAND_M
    x, z = _jittered_grid(-reach, reach, -TREE_BEFORE_M, level.length + TREE_AFTER_M, TREE_SPACING_M, rng)
    cover = land.sample(x, z)
    forest, town, dirt = cover[:, CHANNEL_FOREST], cover[:, CHANNEL_TOWN], cover[:, CHANNEL_DIRT]
    beyond = np.clip((np.abs(x) - level.half_width - TREE_FULL_DENSITY_M) / (TREE_BAND_M - TREE_FULL_DENSITY_M), 0.0, 1.0)
    density = forest ** 1.3 * (1.0 - beyond * (1.0 - TREE_FAR_DENSITY))
    lone = (forest < 0.05) & (town < 0.1) & (dirt < 0.05) & (rng.random(len(x)) < biome.lone_trees)
    keep = ((rng.random(len(x)) < density) | lone) & (land.road_distance(x, z) > ROAD_CLEARANCE_M)
    keep &= _clear_of(x, z, _keep_out(level))
    x, z = x[keep], z[keep]
    if len(x) > MAX_TREES:
        pick = rng.choice(len(x), MAX_TREES, replace=False)
        x, z = x[pick], z[pick]
    species = rng.integers(0, len(biome.trees), len(x))
    out = []
    for i, key in enumerate(biome.trees):
        mine = species == i
        n = int(mine.sum())
        out.append(Placement(key, x[mine], z[mine], rng.uniform(0.0, 2 * math.pi, n), rng.uniform(0.8, 1.5, n),
                             rng.uniform(0.85, 1.35, n), _tree_tints(n, rng)))
    return out


def _village_houses(village: Village, rng: np.random.Generator) -> list[tuple[float, float, float]]:
    """(x, z, yaw) for the houses lining one village lane, door towards the lane."""
    spots: list[tuple[float, float, float]] = []
    for _ in range(int(village.radius / 2.5)):
        x = village.x + rng.uniform(-0.85, 0.85) * village.radius
        side = rng.choice((-1.0, 1.0))
        z = float(village.road.position(x)) + side * rng.uniform(*HOUSE_SETBACK_M)
        if any(math.hypot(x - ox, z - oz) < HOUSE_SPACING_M for ox, oz, _ in spots):
            continue
        along = -math.atan(float(village.road.slope(x)))
        spots.append((x, z, along if side > 0 else along + math.pi))
    return spots


def _villages(biome: Biome, land: LandUse, rng: np.random.Generator) -> list[Placement]:
    by_key: dict[str, list[tuple[float, float, float]]] = {}
    for village in land.villages:
        for spot in _village_houses(village, rng):
            by_key.setdefault(str(rng.choice(biome.houses)), []).append(spot)
        if biome.landmark:
            x = village.x + 8.0
            by_key.setdefault(biome.landmark, []).append((x, float(village.road.position(x)) + LANDMARK_SETBACK_M, 0.0))
    out = []
    for key, spots in by_key.items():
        arr = np.array(spots)
        n = len(arr)
        tint = np.array(HOUSE_TINTS)[rng.integers(0, len(HOUSE_TINTS), n)]
        out.append(Placement(key, arr[:, 0], arr[:, 1], arr[:, 2], rng.uniform(0.9, 1.15, n), rng.uniform(0.9, 1.2, n), tint))
    return out


def _city(level: Level, biome: Biome, land: LandUse, rng: np.random.Generator) -> list[Placement]:
    if biome.urban <= 0.0:
        return []
    reach = level.half_width + CITY_BAND_M
    blocks_x = np.arange(math.floor(-reach / CITY_BLOCK_M), math.ceil(reach / CITY_BLOCK_M)) * CITY_BLOCK_M
    blocks_z = np.arange(math.floor(-TREE_BEFORE_M / CITY_BLOCK_M),
                         math.ceil((level.length + TREE_AFTER_M * 0.7) / CITY_BLOCK_M)) * CITY_BLOCK_M
    lots = np.array(CITY_LOTS_M)
    x = (blocks_x[:, None] + lots[None, :]).ravel()
    z = (blocks_z[:, None] + lots[None, :]).ravel()
    gx, gz = (a.ravel() for a in np.meshgrid(x, z))
    gx = gx + rng.uniform(-4.0, 4.0, gx.size)
    gz = gz + rng.uniform(-4.0, 4.0, gz.size)
    cover = land.sample(gx, gz)
    keep = (cover[:, CHANNEL_TOWN] > 0.5) & (cover[:, CHANNEL_DIRT] < 0.02) & (np.abs(gx) > CITY_MIN_X_M)
    keep &= (rng.random(gx.size) < CITY_FILL) & (land.road_distance(gx, gz) > ROAD_CLEARANCE_M + 6.0)
    keep &= _clear_of(gx, gz, _keep_out(level))
    gx, gz = gx[keep], gz[keep]
    kind = rng.integers(0, len(biome.houses), len(gx))
    out = []
    for i, key in enumerate(dict.fromkeys(biome.houses)):
        mine = np.array([biome.houses[k] == key for k in kind], dtype=bool)
        n = int(mine.sum())
        grey = rng.uniform(0.75, 1.1, n)
        out.append(Placement(key, gx[mine], gz[mine], rng.integers(0, 4, n) * (math.pi / 2), rng.uniform(0.85, 1.2, n),
                             rng.uniform(0.7, 1.45, n), np.stack([grey, grey * 0.98, grey * 0.96], axis=-1)))
    return out


def _rocks(level: Level, biome: Biome, land: LandUse, rng: np.random.Generator) -> list[Placement]:
    if biome.rocks <= 0.0:
        return []
    reach = level.half_width + TREE_BAND_M * 0.6
    x, z = _jittered_grid(-reach, reach, -TREE_BEFORE_M, level.length + TREE_AFTER_M, TREE_SPACING_M * 2, rng)
    cover = land.sample(x, z)
    keep = (rng.random(len(x)) < biome.rocks) & (cover[:, CHANNEL_TOWN] < 0.1) & (cover[:, CHANNEL_DIRT] < 0.05)
    keep &= (land.road_distance(x, z) > ROAD_CLEARANCE_M) & _clear_of(x, z, _keep_out(level))
    n = int(keep.sum())
    grey = rng.uniform(0.8, 1.15, n)
    return [Placement("rock", x[keep], z[keep], rng.uniform(0.0, 2 * math.pi, n), rng.uniform(0.6, 2.4, n),
                      rng.uniform(0.6, 1.8, n), np.stack([grey, grey, grey], axis=-1))]


def _pack(p: Placement, y: np.ndarray) -> np.ndarray:
    """Instance rows (column-major model matrix, then tint) matching camera3d.model_matrix + to_gpu."""
    n = len(p.x)
    rows = np.zeros((n, INSTANCE_FLOATS), dtype=np.float32)
    cos, sin = np.cos(p.yaw) * p.scale, np.sin(p.yaw) * p.scale
    rows[:, 0], rows[:, 2] = cos, -sin
    rows[:, 5] = p.scale_y
    rows[:, 8], rows[:, 10] = sin, cos
    rows[:, 12], rows[:, 13], rows[:, 14], rows[:, 15] = p.x, y, p.z, 1.0
    rows[:, 16:19] = p.tint
    return rows


def build_scenery(level: Level, theme_key: str, land: LandUse, seed: int) -> Scenery:
    biome, style = biome_for(theme_key), style_for(theme_key)
    rng = np.random.default_rng(seed * 104729 + 7)
    placements = [p for p in (_trees(level, biome, land, rng) + _villages(biome, land, rng)
                              + _city(level, biome, land, rng) + _rocks(level, biome, land, rng)) if len(p.x)]
    rows, zs, groups, first = [], [], [], 0
    for p in placements:
        y = heights(p.x, p.z, style, level.half_width, seed, level.length)
        dry = y > WATERLINE_M if style.water else np.ones(len(y), dtype=bool)
        order = np.argsort(p.z[dry], kind="stable")
        packed = _pack(p, y)[dry][order]
        if not len(packed):
            continue
        rows.append(packed)
        zs.append(p.z[dry][order])
        groups.append(SceneryGroup(p.key, LOD_KEYS.get(p.key, p.key), first, len(packed)))
        first += len(packed)
    if not rows:
        return EMPTY
    return Scenery(np.concatenate(rows), np.concatenate(zs), tuple(groups))
