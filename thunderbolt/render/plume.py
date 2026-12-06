"""The rocket motor's flame: a tapered plume of glowing puffs fixed to the nozzle, rebuilt every frame.

A flame left behind as drifting particles reads as a string of dots. A real exhaust is a standing
shape: white-hot and narrow at the nozzle with bright shock diamonds, swelling a little, then
cooling through yellow and orange to a thin red tip that flickers. Pure: no GPU and no randomness.
The flicker comes from the clock, so the same moment always draws the same flame.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

Vec3 = tuple[float, float, float]
Colour = tuple[float, float, float]

FLAME_LENGTH_M = 4.6
AFTERBURNER_STRETCH = 1.7
AFTERBURNER_GAIN = 1.25            # the boosted flame is this much wider and brighter
FLAME_PUFFS = 30                   # close enough together to merge into one shape, not a string of dots
NOZZLE_RADIUS_M = 0.18             # matches the nozzle of the missile model
TIP_RADIUS_M = 0.07
# Width along the flame, as a multiple of the nozzle radius: it starts at SWELL_START, would grow by
# SWELL_GROWTH by the tip, and is pulled in to a point by the taper.
SWELL_START, SWELL_GROWTH, TAPER = 1.2, 1.6, 0.6
SOFT_AT_NOZZLE, SOFT_GAIN = 0.3, 0.35   # the edge is crisp at the nozzle and feathered at the tip
CROWDING = 1.15                    # above 1 packs the puffs towards the nozzle, where the flame is brightest
FLAME_BRIGHTNESS = 0.3             # per puff: they overlap, and the sum is what the eye sees
TIP_BRIGHTNESS = 0.05
FLAME_COVER = 0.75                 # how far the flame also hides the ground behind it (0 none, 1 the most)
DIMMING = 1.15                     # how fast the glow dies away along the flame
WANDER_M = 0.12                    # sideways wobble of the tip
RIPPLE_PER_S = (34.0, 43.0)        # the wobble runs down the flame as a wave, in two directions across it
RIPPLE_ALONG = (9.0, 7.0)          # radians of that wave from nozzle to tip
# (share of the usual length, sine frequency in rad/s, phase): together they stay within a quarter of the length
FLICKER = ((0.10, 41.0, 0.0), (0.07, 97.0, 1.3), (0.04, 173.0, 0.7))
# Colour by distance along the flame, 0 at the nozzle and 1 at the tip (display rgb).
HEAT_RAMP: tuple[tuple[float, Colour], ...] = (
    (0.0, (1.0, 0.96, 0.86)), (0.14, (1.0, 0.84, 0.42)), (0.42, (1.0, 0.52, 0.15)), (1.0, (0.80, 0.20, 0.06)))
# Shock diamonds: (metres behind the nozzle, radius, brightness) at the usual flame length.
DIAMONDS = ((0.35, 0.15, 0.45), (0.85, 0.12, 0.25))
DIAMOND_COLOUR: Colour = (1.0, 0.95, 0.80)
DIAMOND_SOFTNESS = 0.2
GLOW_RADIUS_M = 1.3                # the soft light the flame throws around the tail
GLOW_ALPHA = 0.12
GLOW_COLOUR: Colour = (1.0, 0.62, 0.28)
GLOW_SOFTNESS = 0.75
GLOW_BEHIND_M = 0.6


@dataclass(frozen=True)
class Puff:
    """One soft disc of light or smoke, in world metres."""
    x: float
    y: float
    z: float
    radius: float
    colour: Colour
    alpha: float
    softness: float
    additive: bool = True
    cover: float = 0.0     # light only: 0 adds to the picture, 1 also hides what is behind it (particles.wgsl)

    def __post_init__(self) -> None:
        if not 0.0 <= self.cover <= 1.0:
            raise ValueError(f"cover must be between 0 and 1, got {self.cover}")
        if self.cover and not self.additive:
            raise ValueError("only light takes a cover: smoke already hides what is behind it by its alpha")

    def row(self) -> list[float]:
        """As one GPU particle (gpu/frame.py PARTICLE_FLOATS). The last float is 0 for smoke, 1 + cover for light."""
        return [self.x, self.y, self.z, self.radius, *self.colour, self.alpha, self.softness,
                1.0 + self.cover if self.additive else 0.0]


def flame_length(time: float, afterburner: bool) -> float:
    """Metres from nozzle to tip at this moment: the usual length, flickering."""
    flicker = 1.0 + sum(share * math.sin(freq * time + phase) for share, freq, phase in FLICKER)
    return FLAME_LENGTH_M * (AFTERBURNER_STRETCH if afterburner else 1.0) * flicker


def _unit(v: Vec3) -> Vec3:
    norm = math.sqrt(sum(c * c for c in v))
    if norm < 1e-9:
        raise ValueError("the exhaust needs a direction, got a zero vector")
    return (v[0] / norm, v[1] / norm, v[2] / norm)


def _cross(a: Vec3, b: Vec3) -> Vec3:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _across(axis: Vec3) -> tuple[Vec3, Vec3]:
    """Two unit vectors square to the axis and to each other."""
    reference = (0.0, 1.0, 0.0) if abs(axis[1]) < 0.9 else (1.0, 0.0, 0.0)
    side = _unit(_cross(reference, axis))
    return side, _cross(axis, side)


def _heat_colour(along: float) -> Colour:
    for (lo, cold_end), (hi, hot_end) in zip(HEAT_RAMP, HEAT_RAMP[1:]):
        if along <= hi:
            t = (along - lo) / (hi - lo)
            return tuple(a + (b - a) * t for a, b in zip(cold_end, hot_end))  # type: ignore[return-value]
    return HEAT_RAMP[-1][1]


def _at(nozzle: Vec3, axis: Vec3, behind: float, sideways: Vec3 = (0.0, 0.0, 0.0)) -> Vec3:
    return (nozzle[0] + axis[0] * behind + sideways[0], nozzle[1] + axis[1] * behind + sideways[1],
            nozzle[2] + axis[2] * behind + sideways[2])


def _sway(along: float, time: float, across: tuple[Vec3, Vec3]) -> Vec3:
    """Sideways drift at this point of the flame: nothing at the nozzle, a travelling wave towards the tip."""
    reach = WANDER_M * along
    a = reach * math.sin(time * RIPPLE_PER_S[0] - along * RIPPLE_ALONG[0])
    b = reach * math.cos(time * RIPPLE_PER_S[1] - along * RIPPLE_ALONG[1])
    return tuple(across[0][k] * a + across[1][k] * b for k in range(3))  # type: ignore[return-value]


def _body_puff(i: int, nozzle: Vec3, axis: Vec3, across: tuple[Vec3, Vec3], length: float, time: float,
               gain: float) -> Puff:
    along = (i + 0.5) / FLAME_PUFFS
    swell = (SWELL_START + SWELL_GROWTH * along) * (1.0 - along) ** TAPER
    radius = (NOZZLE_RADIUS_M * swell + TIP_RADIUS_M) * gain
    x, y, z = _at(nozzle, axis, length * along ** CROWDING, _sway(along, time, across))
    alpha = (FLAME_BRIGHTNESS * (1.0 - along) ** DIMMING + TIP_BRIGHTNESS * (1.0 - along)) * gain
    return Puff(x, y, z, radius, _heat_colour(along), alpha, softness=SOFT_AT_NOZZLE + SOFT_GAIN * along, cover=FLAME_COVER)


def flame_puffs(nozzle: Vec3, backwards: Vec3, time: float, afterburner: bool) -> tuple[Puff, ...]:
    """The flame itself, from the nozzle along `backwards` (the way the exhaust leaves)."""
    axis = _unit(backwards)
    across = _across(axis)
    length = flame_length(time, afterburner)
    gain = AFTERBURNER_GAIN if afterburner else 1.0
    body = tuple(_body_puff(i, nozzle, axis, across, length, time, gain) for i in range(FLAME_PUFFS))
    stretch = length / FLAME_LENGTH_M
    diamonds = tuple(Puff(*_at(nozzle, axis, behind * stretch), radius * gain, DIAMOND_COLOUR, brightness,
                          DIAMOND_SOFTNESS, cover=FLAME_COVER) for behind, radius, brightness in DIAMONDS)
    return body + diamonds


def glow_puff(nozzle: Vec3, backwards: Vec3, time: float, afterburner: bool) -> Puff:
    """The wide soft light around the tail. It breathes with the flame."""
    axis = _unit(backwards)
    breath = flame_length(time, afterburner) / FLAME_LENGTH_M
    return Puff(*_at(nozzle, axis, GLOW_BEHIND_M), GLOW_RADIUS_M * math.sqrt(breath), GLOW_COLOUR,
                GLOW_ALPHA * breath, GLOW_SOFTNESS)


def exhaust_puffs(nozzle: Vec3, backwards: Vec3, time: float, afterburner: bool) -> tuple[Puff, ...]:
    """Everything the lit motor draws: the glow first, then the flame over it."""
    return (glow_puff(nozzle, backwards, time, afterburner),) + flame_puffs(nozzle, backwards, time, afterburner)
