"""How far the eye can see: distance haze that thins with height. Mirrors fog_amount in common.wgsl."""
from __future__ import annotations

import math

from thunderbolt.world.level import Weather

HAZE_SCALE_HEIGHT_M = 260.0      # haze density halves roughly every 180 m of altitude
OPTICAL_DEPTH_AT_RANGE = 3.0     # at the visual range, 95% of the scene colour is lost to haze
MAX_VISUAL_RANGE_M = 7800.0
MIN_VISUAL_RANGE_M = 500.0
# The level's fog figure is the old gameplay draw distance; the eye sees this many times further.
RANGE_MULTIPLIER = {"none": 12.0, "rain": 5.0, "snow": 4.0, "sand": 3.0, "fog": 3.0}
TARGET_VISIBLE_BELOW = 0.85      # the reticle reports NO VISUAL once haze hides more than this


def visual_range(weather: Weather) -> float:
    """Distance in metres at which ground-level haze has swallowed almost everything."""
    multiplier = RANGE_MULTIPLIER.get(weather.precipitation, RANGE_MULTIPLIER["none"])
    return max(MIN_VISUAL_RANGE_M, min(MAX_VISUAL_RANGE_M, weather.fog * multiplier))


def haze_amount(distance: float, range_m: float, eye_y: float = 0.0, point_y: float = 0.0,
                scale_height: float = HAZE_SCALE_HEIGHT_M) -> float:
    """0 = clear, 1 = lost in haze, for a point `distance` metres away seen from height eye_y."""
    if distance <= 0.0 or range_m <= 0.0:
        return 0.0
    rise = (point_y - eye_y) / scale_height
    density = math.exp(-max(eye_y, 0.0) / scale_height)
    if abs(rise) > 1e-3:
        density *= (1.0 - math.exp(-rise)) / rise
    return 1.0 - math.exp(-OPTICAL_DEPTH_AT_RANGE * distance / range_m * density)


def target_visible(distance: float, weather: Weather, eye_y: float, target_y: float = 0.0) -> bool:
    return haze_amount(distance, visual_range(weather), eye_y, target_y) < TARGET_VISIBLE_BELOW
