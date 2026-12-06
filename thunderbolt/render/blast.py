"""The warhead going off, as a picture that depends only on how long ago it happened.

A real high-explosive burst is a blinding flash, then a ball of fire that swells in a fraction of a
second, cools from yellow-white to dull red within a second, and is swallowed by the black smoke it
makes. The smoke rolls upward and thins over many seconds. On the ground the shock front kicks a
low ring of dust outward; on water it throws up a column of spray. Pure: no GPU and no dice. Every
lobe's place is worked out from the blast's seed, so the same moment always draws the same cloud.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from thunderbolt.render.plume import Colour, Puff

GROUND, WATER, AIR = "ground", "water", "air"
KINDS = (GROUND, WATER, AIR)
DEFAULT_DUST: Colour = (0.74, 0.68, 0.58)
SPRAY: Colour = (0.92, 0.95, 0.97)

FLASH_S = 0.16
FIRE_S = 1.2
SMOKE_FROM_S = 0.1                # the first smoke shows this long after the flash
SMOKE_FULL_S = 0.8
SURFACE_S = 2.6                   # how long the dust ring or the spray lasts
BLAST_LIFE_S = 7.0

FIRE_LOBES = 28
SMOKE_LOBES = 26
STEM_PUFFS = 4                    # smoke between the ground and the cloud, so it reads as a column
RING_PUFFS = 20
COLUMN_PUFFS = 10                 # spray thrown straight up from water

SWELL_S = 0.14                    # the fireball reaches two thirds of its size in this time
FIRE_REACH_RADII = 0.8            # how far the outermost lobes travel, in blast radii
FIRE_LOBE_RADII = (0.26, 0.24)    # a lobe's own size: smallest, and how much bigger the biggest is
SMOKE_LOBE_RADII = (0.36, 0.28)
SMOKE_GROWTH_PER_S = 0.16         # the cloud keeps spreading at this share of its size per second
LIFT_RADII = 0.55                 # heat carries the cloud up by this many radii ...
LIFT_S = 1.8                      # ... over about this long,
DRIFT_RADII_PER_S = 0.06          # and it keeps climbing slowly after that
FIRE_ALPHA = 0.7
FIRE_COVER = 1.0
SMOKE_ALPHA = 0.9
SMOKE_SOFTNESS = 0.45            # low enough that the lobes have edges and the cloud billows
WATER_FIRE_SCALE = 0.55           # most of a hit on water goes into the spray
RING_REACH_RADII = (0.45, 1.5)    # the dust ring starts here and has spread by this much at the end
RING_S = 0.45
RING_HEIGHT_RADII = 0.12
RING_ALPHA = 0.7
COLUMN_HEIGHT_RADII = 2.0
COLUMN_S = 0.3
GLOW_RADII = 2.4                  # the light the fire throws on the air around it
GLOW_ALPHA = 0.22
# Fire colour by how far it has cooled, 0 fresh and 1 nearly out (display rgb).
COOLING: tuple[tuple[float, Colour], ...] = (
    (0.0, (1.0, 0.95, 0.74)), (0.25, (1.0, 0.74, 0.28)), (0.6, (0.95, 0.40, 0.10)), (1.0, (0.48, 0.12, 0.04)))
SOOT: Colour = (0.10, 0.09, 0.085)
ASH: Colour = (0.34, 0.32, 0.30)
FLASH_COLOUR: Colour = (1.0, 0.95, 0.8)
GLOW_COLOUR: Colour = (1.0, 0.6, 0.25)


@dataclass(frozen=True)
class Blast:
    """One detonation: where, how big (the warhead's blast radius in metres), and on what."""
    x: float
    y: float
    z: float
    radius: float
    kind: str = GROUND
    seed: int = 0
    dust: Colour = DEFAULT_DUST

    def __post_init__(self) -> None:
        if self.radius <= 0:
            raise ValueError(f"blast radius must be positive, got {self.radius}")
        if self.kind not in KINDS:
            raise ValueError(f"unknown blast kind '{self.kind}': expected one of {KINDS}")


def roll(seed: int, lobe: int, face: int) -> float:
    """A fixed number in [0, 1) for this lobe: the same every frame, different for every lobe and seed."""
    n = (seed * 73856093) ^ (lobe * 19349663) ^ (face * 83492791)
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFFFF) / float(1 << 24)


def smooth(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def mix(a: Colour, b: Colour, t: float) -> Colour:
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def _ramp(ramp: tuple[tuple[float, Colour], ...], t: float) -> Colour:
    for (lo, first), (hi, second) in zip(ramp, ramp[1:]):
        if t <= hi:
            return mix(first, second, max(0.0, (t - lo) / (hi - lo)))
    return ramp[-1][1]


def _swell(age: float) -> float:
    """0..1: how far the fireball has burst outward."""
    return 1.0 - math.exp(-age / SWELL_S)


def _lift(blast: Blast, age: float) -> float:
    """Metres the hot cloud has climbed."""
    # slow off the mark: the fireball sits on the ground while it burns, and only the smoke climbs away
    return blast.radius * (LIFT_RADII * (1.0 - math.exp(-(age / LIFT_S) ** 1.6)) + DRIFT_RADII_PER_S * age)


def _direction(blast: Blast, lobe: int) -> tuple[float, float, float]:
    """Unit vector a lobe is thrown along: any way for an air burst, upward half only off a surface."""
    around = 2.0 * math.pi * roll(blast.seed, lobe, 0)
    up = roll(blast.seed, lobe, 1)
    rise = 2.0 * up - 1.0 if blast.kind == AIR else up ** 1.2
    flat = math.sqrt(max(0.0, 1.0 - rise * rise))
    return (math.cos(around) * flat, rise, math.sin(around) * flat)


def _lobe_centre(blast: Blast, lobe: int, age: float, radius: float) -> tuple[float, float, float]:
    """Where a lobe of the cloud is now. It never sinks into the surface it burst on, nor into the ground."""
    dx, dy, dz = _direction(blast, lobe)
    scale = WATER_FIRE_SCALE if blast.kind == WATER else 1.0
    reach = blast.radius * FIRE_REACH_RADII * scale * (0.3 + 0.7 * roll(blast.seed, lobe, 2)) * _swell(age)
    y = blast.y + dy * reach + _lift(blast, age)
    surface = 0.0 if blast.kind == AIR else blast.y
    return (blast.x + dx * reach, max(y, surface + radius * 0.5), blast.z + dz * reach)


def flash_puffs(blast: Blast, age: float) -> tuple[Puff, ...]:
    """The instant of detonation, and the dimmer light the fire throws around itself while it burns."""
    if not 0.0 <= age < FIRE_S:
        return ()
    burn = 1.0 - age / FIRE_S
    centre_y = blast.y + (0.0 if blast.kind == AIR else blast.radius * 0.3) + _lift(blast, age)
    glow = Puff(blast.x, centre_y, blast.z, blast.radius * GLOW_RADII, GLOW_COLOUR, GLOW_ALPHA * burn * burn, 0.8)
    if age >= FLASH_S:
        return (glow,)
    fade = 1.0 - age / FLASH_S
    flash = Puff(blast.x, centre_y, blast.z, blast.radius * (1.2 + 1.6 * (1.0 - fade)), FLASH_COLOUR, fade * fade, 0.5)
    return (glow, flash)


def _fire_lobe(blast: Blast, lobe: int, age: float) -> Puff | None:
    # the heart of the fireball burns longest; the lobes thrown furthest cool first
    burn_time = FIRE_S * (1.0 - 0.55 * roll(blast.seed, lobe, 2))
    if age >= burn_time:
        return None
    cooled = age / burn_time
    scale = WATER_FIRE_SCALE if blast.kind == WATER else 1.0
    size = FIRE_LOBE_RADII[0] + FIRE_LOBE_RADII[1] * roll(blast.seed, lobe, 3)
    radius = blast.radius * size * scale * (0.35 + 0.65 * _swell(age)) * (1.0 - 0.3 * cooled)
    x, y, z = _lobe_centre(blast, lobe, age, radius)
    return Puff(x, y, z, radius, _ramp(COOLING, cooled), FIRE_ALPHA * (1.0 - cooled) ** 0.8, 0.45, cover=FIRE_COVER)


def fire_puffs(blast: Blast, age: float) -> tuple[Puff, ...]:
    """The fireball: lobes of flame thrown outward, each cooling and going out in its own time."""
    if not 0.0 <= age < FIRE_S:
        return ()
    lobes = (_fire_lobe(blast, lobe, age) for lobe in range(FIRE_LOBES))
    return tuple(puff for puff in lobes if puff is not None)


def _smoke_strength(age: float) -> float:
    """0..1: thick as the fire dies, then thinning until the cloud has gone."""
    arriving = smooth((age - SMOKE_FROM_S) / (SMOKE_FULL_S - SMOKE_FROM_S))
    leaving = max(0.0, 1.0 - age / BLAST_LIFE_S) ** 1.6
    return arriving * leaving


def _smoke_lobe(blast: Blast, lobe: int, age: float, strength: float) -> Puff:
    size = SMOKE_LOBE_RADII[0] + SMOKE_LOBE_RADII[1] * roll(blast.seed, lobe, 5)
    radius = blast.radius * size * (0.5 + 0.5 * _swell(age)) * (1.0 + SMOKE_GROWTH_PER_S * age)
    x, y, z = _lobe_centre(blast, lobe + FIRE_LOBES, age, radius)
    shade = mix(SOOT, ASH, min(1.0, age / BLAST_LIFE_S + 0.25 * roll(blast.seed, lobe, 6)))
    return Puff(x, y, z, radius, shade, SMOKE_ALPHA * strength, SMOKE_SOFTNESS, additive=False)


def _stem_puff(blast: Blast, step: int, age: float, strength: float) -> Puff:
    """Smoke still pouring up from the ground under the cloud."""
    share = (step + 0.5) / STEM_PUFFS
    radius = blast.radius * (0.3 - 0.1 * share) * (1.0 + SMOKE_GROWTH_PER_S * age)
    y = blast.y + max(radius * 0.5, _lift(blast, age) * share)
    return Puff(blast.x, y, blast.z, radius, mix(SOOT, ASH, 0.2 + 0.3 * share), SMOKE_ALPHA * strength,
                SMOKE_SOFTNESS, additive=False)


def smoke_puffs(blast: Blast, age: float) -> tuple[Puff, ...]:
    """The black cloud the fire turns into, rolling upward and thinning."""
    if not SMOKE_FROM_S <= age < BLAST_LIFE_S:
        return ()
    strength = _smoke_strength(age)
    stem = () if blast.kind == AIR else tuple(_stem_puff(blast, step, age, strength) for step in range(STEM_PUFFS))
    return stem + tuple(_smoke_lobe(blast, lobe, age, strength) for lobe in range(SMOKE_LOBES))


def _ring_puff(blast: Blast, index: int, age: float, colour: Colour) -> Puff:
    spread = 1.0 - math.exp(-age / RING_S)
    wobble = 0.85 + 0.3 * roll(blast.seed, index, 7)
    reach = blast.radius * (RING_REACH_RADII[0] + (RING_REACH_RADII[1] - RING_REACH_RADII[0]) * spread) * wobble
    around = 2.0 * math.pi * (index + roll(blast.seed, index, 8)) / RING_PUFFS
    radius = blast.radius * (0.2 + 0.3 * spread) * wobble
    alpha = RING_ALPHA * smooth(age / 0.08) * (1.0 - age / SURFACE_S) ** 1.5
    return Puff(blast.x + math.cos(around) * reach, blast.y + max(radius * 0.5, blast.radius * RING_HEIGHT_RADII),
                blast.z + math.sin(around) * reach, radius, colour, alpha, 0.55, additive=False)


def _column_puff(blast: Blast, index: int, age: float) -> Puff:
    """Spray thrown straight up: it shoots to its height, hangs, and falls back."""
    share = (index + 0.5) / COLUMN_PUFFS
    top = blast.radius * COLUMN_HEIGHT_RADII * share
    fallen = max(0.0, age - 1.0) ** 2 * blast.radius * 0.12
    radius = blast.radius * (0.3 - 0.16 * share) * (1.0 + 0.3 * age)
    y = blast.y + max(radius * 0.5, top * (1.0 - math.exp(-age / COLUMN_S)) - fallen)
    side = blast.radius * 0.12 * (roll(blast.seed, index, 9) - 0.5)
    alpha = 0.7 * smooth(age / 0.08) * (1.0 - age / SURFACE_S) ** 1.2
    return Puff(blast.x + side, y, blast.z - side, radius, SPRAY, alpha, 0.6, additive=False)


def surface_puffs(blast: Blast, age: float) -> tuple[Puff, ...]:
    """What the shock front kicks up: a low ring of dust off the ground, a ring and a column of spray off water."""
    if blast.kind == AIR or not 0.0 <= age < SURFACE_S:
        return ()
    colour = SPRAY if blast.kind == WATER else blast.dust
    ring = tuple(_ring_puff(blast, index, age, colour) for index in range(RING_PUFFS))
    if blast.kind != WATER:
        return ring
    return ring + tuple(_column_puff(blast, index, age) for index in range(COLUMN_PUFFS))


def blast_puffs(blast: Blast, age: float) -> tuple[Puff, ...]:
    """Everything to draw at this moment, back layer first: dust or spray, smoke, then the light."""
    if not 0.0 <= age < BLAST_LIFE_S:
        return ()
    return surface_puffs(blast, age) + smoke_puffs(blast, age) + fire_puffs(blast, age) + flash_puffs(blast, age)
