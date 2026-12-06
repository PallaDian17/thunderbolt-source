"""Turns a campaign theme and the level weather into a LightRig and terrain palette."""
from __future__ import annotations

import math

from thunderbolt.data.campaigns import Theme
from thunderbolt.gpu.atmosphere import HAZE_SCALE_HEIGHT_M, visual_range
from thunderbolt.gpu.biome import biome_for
from thunderbolt.gpu.frame import DISPLAY_GAMMA, LightRig, TerrainPalette
from thunderbolt.gpu.landuse import LandUse
from thunderbolt.gpu.terrain import style_for
from thunderbolt.world.level import Level

Colour3 = tuple[float, float, float]


def linear(c: tuple[int, int, int], gain: float = 1.0) -> Colour3:
    return tuple(((v / 255.0) ** DISPLAY_GAMMA) * gain for v in c)  # type: ignore[return-value]


def _unit(v: tuple[float, float, float]) -> tuple[float, float, float]:
    n = math.sqrt(sum(a * a for a in v)) or 1.0
    return (v[0] / n, v[1] / n, v[2] / n)


# sun direction (towards the sun), colour, intensity, ambient, exposure, night
_TIME_PRESETS = {
    "day": (_unit((-0.45, 0.72, -0.40)), (1.0, 0.96, 0.88), 1.15, 0.55, 1.0, 0.0),
    "dawn": (_unit((0.55, 0.20, 0.60)), (1.0, 0.66, 0.40), 1.1, 0.45, 1.05, 0.0),
    "dusk": (_unit((-0.65, 0.16, 0.55)), (1.0, 0.52, 0.32), 1.0, 0.42, 1.05, 0.15),
    "night": (_unit((0.30, 0.62, -0.50)), (0.62, 0.72, 0.98), 0.45, 0.55, 1.6, 1.0),
}
_CLOUDS_BY_PRECIP = {"rain": 0.82, "snow": 0.78, "fog": 0.7, "sand": 0.3}
_CLOUDS_BY_THEME = {"desert": 0.12, "pacific": 0.35, "mediterranean": 0.3}
WORLD_FADE_M = 6400.0
OVERCAST_SHADOW_STRENGTH = 0.45   # rain, snow and fog scatter the sun: shadows go soft and faint
# Colour grade per theatre: saturation, contrast, tint of the darks, tint of the lights.
_GRADES: dict[str, tuple[float, float, Colour3, Colour3]] = {
    "desert": (1.05, 1.06, (0.96, 0.98, 1.06), (1.05, 1.0, 0.92)),
    "mediterranean": (1.12, 1.05, (0.95, 0.99, 1.07), (1.04, 1.0, 0.94)),
    "atlantic": (0.85, 1.08, (0.94, 1.0, 1.06), (0.99, 1.0, 1.02)),
    "bocage": (1.08, 1.05, (0.95, 1.0, 1.06), (1.05, 1.0, 0.93)),
    "fjord": (0.92, 1.1, (0.93, 1.0, 1.08), (1.0, 1.0, 1.02)),
    "ruhr_night": (0.8, 1.12, (0.9, 0.97, 1.12), (1.04, 1.0, 0.94)),
    "winter": (0.82, 1.06, (0.94, 1.0, 1.08), (1.0, 1.0, 1.03)),
    "pacific": (1.18, 1.05, (0.94, 1.02, 1.06), (1.04, 1.01, 0.95)),
    "ardennes": (0.78, 1.08, (0.95, 1.0, 1.05), (1.02, 1.0, 0.97)),
    "berlin": (0.9, 1.12, (0.96, 0.96, 1.08), (1.08, 0.98, 0.9)),
}
_NEUTRAL_GRADE = (1.0, 1.0, (1.0, 1.0, 1.0), (1.0, 1.0, 1.0))


def light_rig(theme: Theme, level: Level) -> LightRig:
    w = level.weather
    sun_dir, sun_colour, intensity, ambient, exposure, night = _TIME_PRESETS.get(w.time_of_day, _TIME_PRESETS["day"])
    clouds = _CLOUDS_BY_PRECIP.get(w.precipitation, _CLOUDS_BY_THEME.get(theme.key, 0.45))
    saturation, contrast, tint_shadow, tint_high = _GRADES.get(theme.key, _NEUTRAL_GRADE)
    return LightRig(
        sun_dir=sun_dir, sun_colour=sun_colour, sun_intensity=intensity, ambient=ambient,
        sky_hemi=linear(theme.sky_bottom, 0.9), ground_hemi=linear(theme.ground_a, 0.7),
        sky_top=linear(theme.sky_top), sky_bottom=linear(theme.sky_bottom), fog_colour=linear(theme.fog),
        fog_distance=visual_range(w), night=night, exposure=exposure, clouds=clouds, water=theme.water,
        haze_height=HAZE_SCALE_HEIGHT_M, world_fade=WORLD_FADE_M, saturation=saturation, contrast=contrast,
        tint_shadow=tint_shadow, tint_high=tint_high,
        shadow_strength=OVERCAST_SHADOW_STRENGTH if w.precipitation in _CLOUDS_BY_PRECIP else 1.0,
    )


def terrain_palette(theme: Theme, level: Level, land: LandUse | None = None) -> TerrainPalette:
    style = style_for(theme.key)
    width, depth = land.size_m if land is not None else (1.0, 1.0)
    return TerrainPalette(low=style.low, high=style.high, water=tuple(v / 255.0 for v in theme.ground_a),  # type: ignore[arg-type]
                          snow_line=style.snow_line, roughness=style.roughness, half_width=level.half_width,
                          length=level.length, is_water=style.water, biome=biome_for(theme.key),
                          roads=land.roads if land is not None else (),
                          map_rect=(land.x0, land.z0, width, depth) if land is not None else (0.0, 0.0, 1.0, 1.0))
