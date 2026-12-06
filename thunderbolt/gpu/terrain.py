"""Per-level terrain heightfield: flat under the flight path, hills beside it, mountains on the horizon.

Pure numpy; deterministic per level so the same sortie always looks the same. The grid is fine
near the corridor and stretches out towards the horizon, so the far ranges cost few triangles.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

CELL_M = 10.0
DENSE_MARGIN_X_M = 500.0  # fine cells reach this far beyond the playable half width
DENSE_BEFORE_M = 200.0    # ... and this far behind the release point
DENSE_AFTER_M = 400.0     # ... and this far past the target
FAR_EXTENT_M = 7000.0     # the mesh ends this far out; the haze has closed in by then
BEHIND_EXTENT_M = 1500.0
CELL_GROWTH = 1.14
MAX_CELL_M = 320.0
START_FLAT_M = 300.0      # flat ground behind the release point
END_FLAT_M = 900.0        # flat ground past the target, so an overshoot never meets a visual hill
MOUNTAIN_RAMP_M = 1600.0  # metres over which the far range rises to full height
MOUNTAIN_SCALE_M = 1500.0
HILL_SCALE_M = 260.0
WATER_LEVEL_M = 0.0       # the sea lies at the floor of the height field; matches shaders/common.wgsl


@dataclass(frozen=True)
class TerrainStyle:
    amplitude: float          # peak hill height in metres
    ramp: float               # metres over which the ground rises from the corridor edge
    start: float              # metres beyond half_width before the rise begins
    roughness: float          # 0 smooth dunes .. 1 jagged rock
    low: tuple[float, float, float]      # colour at ground level (0..1)
    high: tuple[float, float, float]     # colour on slopes / high ground
    snow_line: float          # metres above which it is snow (very large = never)
    water: bool = False
    mountain: float = 0.0     # peak height of the far range in metres
    mountain_start: float = 1200.0       # metres beyond the corridor where the far range begins
    islands: float = 0.0      # 0 = continuous range, towards 1 = scattered peaks with sea level between


STYLES: dict[str, TerrainStyle] = {
    "desert": TerrainStyle(28, 160, 30, 0.2, (0.80, 0.69, 0.46), (0.68, 0.55, 0.36), 9e9, mountain=260, mountain_start=1400),
    "mediterranean": TerrainStyle(55, 180, 20, 0.45, (0.56, 0.58, 0.36), (0.52, 0.46, 0.36), 9e9, mountain=420, mountain_start=1000),
    "atlantic": TerrainStyle(0, 100, 0, 0.0, (0.24, 0.31, 0.39), (0.24, 0.31, 0.39), 9e9, water=True),
    "bocage": TerrainStyle(22, 220, 20, 0.3, (0.36, 0.50, 0.27), (0.30, 0.40, 0.24), 9e9, mountain=150, mountain_start=1500),
    "fjord": TerrainStyle(220, 70, 10, 0.75, (0.21, 0.30, 0.39), (0.33, 0.35, 0.37), 120.0, water=True, mountain=750,
                          mountain_start=400),
    "ruhr_night": TerrainStyle(30, 240, 40, 0.35, (0.30, 0.30, 0.34), (0.26, 0.26, 0.30), 9e9, mountain=160, mountain_start=1600),
    "winter": TerrainStyle(26, 200, 20, 0.3, (0.66, 0.71, 0.80), (0.46, 0.50, 0.60), -1.0, mountain=380, mountain_start=1200),
    "pacific": TerrainStyle(45, 90, 140, 0.5, (0.16, 0.55, 0.63), (0.25, 0.42, 0.22), 9e9, water=True, mountain=320,
                            mountain_start=700, islands=0.55),
    "ardennes": TerrainStyle(48, 200, 10, 0.5, (0.27, 0.31, 0.25), (0.22, 0.25, 0.20), 9e9, mountain=240, mountain_start=900),
    "berlin": TerrainStyle(12, 260, 60, 0.4, (0.27, 0.25, 0.24), (0.24, 0.22, 0.21), 9e9, mountain=90, mountain_start=2000),
}
DEFAULT_STYLE = STYLES["bocage"]


def style_for(theme_key: str) -> TerrainStyle:
    return STYLES.get(theme_key, DEFAULT_STYLE)


def _value_noise(x: np.ndarray, z: np.ndarray, seed: int, scale: float) -> np.ndarray:
    """Smooth lattice noise in [-1, 1] via cosine-interpolated hashed corners."""
    xs, zs = x / scale, z / scale
    x0, z0 = np.floor(xs), np.floor(zs)
    fx, fz = xs - x0, zs - z0
    fx = (1 - np.cos(fx * np.pi)) * 0.5
    fz = (1 - np.cos(fz * np.pi)) * 0.5

    def h(ix: np.ndarray, iz: np.ndarray) -> np.ndarray:
        n = (ix.astype(np.int64) * 374761393 + iz.astype(np.int64) * 668265263 + seed * 982451653) & 0x7FFFFFFF
        n = (n ^ (n >> 13)) * 1274126177 & 0x7FFFFFFF
        return (n % 10007) / 5003.5 - 1.0

    a, b, c, d = h(x0, z0), h(x0 + 1, z0), h(x0, z0 + 1), h(x0 + 1, z0 + 1)
    return (a * (1 - fx) + b * fx) * (1 - fz) + (c * (1 - fx) + d * fx) * fz


def _smoothstep(t: np.ndarray) -> np.ndarray:
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def _fbm(x: np.ndarray, z: np.ndarray, seed: int, scale: float, gain: float, octaves: int = 4) -> np.ndarray:
    """Layered value noise, normalised to roughly [-1, 1]."""
    total, norm, amp = 0.0, 0.0, 1.0
    for octave in range(octaves):
        total = total + _value_noise(x, z, seed + octave * 17, scale) * amp
        norm += amp
        amp *= gain
        scale *= 0.5
    return total / norm


def outside_distance(x: np.ndarray, z: np.ndarray, half_width: float, length: float) -> np.ndarray:
    """Metres outside the flat strip the missile flies over (negative inside it)."""
    beyond_end = z - (length + END_FLAT_M)
    behind_start = -(z + START_FLAT_M)
    return np.maximum(np.abs(x) - half_width, np.maximum(beyond_end, behind_start))


def _mountains(x: np.ndarray, z: np.ndarray, d: np.ndarray, style: TerrainStyle, seed: int) -> np.ndarray:
    """The far range: ridged noise that rises with distance from the corridor."""
    rise = _smoothstep((d - style.mountain_start) / MOUNTAIN_RAMP_M)
    ridged = 1.0 - np.abs(_fbm(x, z, seed + 101, MOUNTAIN_SCALE_M, 0.5 + 0.2 * style.roughness))
    shape = np.clip((ridged - style.islands) / (1.0 - style.islands), 0.0, 1.0)
    return rise * style.mountain * shape * shape


def heights(x: np.ndarray, z: np.ndarray, style: TerrainStyle, half_width: float, seed: int,
            length: float = 0.0) -> np.ndarray:
    """Height in metres for arrays of world x/z. Exactly zero under the flight path."""
    if style.amplitude <= 0 and style.mountain <= 0:
        return np.zeros_like(x, dtype=np.float64)
    d = outside_distance(x, z, half_width, length)
    ramp = _smoothstep((d - style.start) / max(1.0, style.ramp))
    base = 0.55 + 0.45 * _fbm(x, z, seed, HILL_SCALE_M, 0.45 + 0.3 * style.roughness)
    hills = ramp * style.amplitude * base
    if style.islands > 0:
        hills = hills * _smoothstep(1.0 - (d - style.start - style.ramp) / 400.0)   # the shore ridge sinks back to sea
    total = hills + (_mountains(x, z, d, style, seed) if style.mountain > 0 else 0.0)
    return np.where(d <= 0.0, 0.0, np.maximum(0.0, total))


@dataclass(frozen=True)
class TerrainMesh:
    vertices: np.ndarray     # (N, 6) float32: pos3, normal3
    indices: np.ndarray      # (M,) uint32
    cols: int
    rows: int


def _stretched_axis(dense_lo: float, dense_hi: float, far_lo: float, far_hi: float, cell: float) -> np.ndarray:
    """Evenly spaced inside [dense_lo, dense_hi], then growing cells out to the far limits."""
    def tail(start: float, limit: float) -> list[float]:
        out, pos, step = [], start, cell
        while pos < limit:
            step = min(step * CELL_GROWTH, MAX_CELL_M)
            pos += step
            out.append(pos)
        return out

    dense = np.arange(dense_lo, dense_hi + cell * 0.5, cell)
    low = [dense_lo - v for v in tail(0.0, dense_lo - far_lo)]
    high = [v + dense[-1] for v in tail(0.0, far_hi - dense[-1])]
    return np.concatenate([np.array(low[::-1]), dense, np.array(high)])


def _grid_normals(gy: np.ndarray, xs: np.ndarray, zs: np.ndarray) -> np.ndarray:
    dz, dx = np.gradient(gy, zs, xs)
    n = np.stack([-dx, np.ones_like(gy), -dz], axis=-1)
    return n / np.linalg.norm(n, axis=-1, keepdims=True)


def build_terrain(theme_key: str, half_width: float, length: float, seed: int,
                  cell: float = CELL_M) -> TerrainMesh:
    style = style_for(theme_key)
    dense_x = half_width + DENSE_MARGIN_X_M
    xs = _stretched_axis(-dense_x, dense_x, -FAR_EXTENT_M, FAR_EXTENT_M, cell)
    zs = _stretched_axis(-DENSE_BEFORE_M, length + DENSE_AFTER_M, -BEHIND_EXTENT_M, length + FAR_EXTENT_M, cell)
    gx, gz = np.meshgrid(xs, zs)                      # rows = z, cols = x
    gy = heights(gx, gz, style, half_width, seed, length)
    rows, cols = gy.shape
    n = _grid_normals(gy, xs, zs)
    verts = np.concatenate([np.stack([gx, gy, gz], axis=-1), n], axis=-1).reshape(-1, 6).astype(np.float32)
    r = np.arange(rows - 1)[:, None]
    c = np.arange(cols - 1)[None, :]
    i0 = (r * cols + c).ravel()
    i1, i2, i3 = i0 + 1, i0 + cols, i0 + cols + 1
    # winding so the normal (up) matches a counter-clockwise triangle seen from above
    tris = np.stack([i0, i2, i1, i1, i2, i3], axis=-1).ravel().astype(np.uint32)
    return TerrainMesh(verts, tris, cols, rows)
