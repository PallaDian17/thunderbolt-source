"""Simple 3D particles drawn as projected discs. Immutable tuples, rebuilt every step."""
from __future__ import annotations

import random
from dataclasses import dataclass, replace

import pygame

from thunderbolt import config
from thunderbolt.render.projector import CameraPose, fog_factor, mix, project

MAX_PARTICLES = 700
MAX_PARTICLE_PX = 22
MIN_PARTICLE_DEPTH_M = 5.0
KIND_SMOKE = "smoke"
KIND_FIRE = "fire"
KIND_SPARK = "spark"
KIND_DEBRIS = "debris"
KIND_SPRAY = "spray"
KIND_TRAIL = "trail"        # smoke the motor leaves behind: clear hot gas at first, then spreading and fading
KIND_FLAME = "flame"        # flame puff for the 2D renderer; the GPU renderer draws a plume instead (render/plume.py)
TRAIL_TTL_S = 1.8

_COLOURS = {
    KIND_SMOKE: ((150, 148, 144), (70, 68, 66)),
    KIND_FIRE: ((255, 230, 120), (190, 60, 30)),
    KIND_SPARK: ((255, 240, 180), (255, 160, 60)),
    KIND_DEBRIS: ((60, 56, 52), (30, 28, 26)),
    KIND_SPRAY: ((230, 240, 250), (140, 180, 200)),
    KIND_TRAIL: ((226, 223, 216), (150, 150, 150)),
    KIND_FLAME: ((255, 230, 120), (190, 60, 30)),
}
_GRAVITY_KINDS = frozenset({KIND_DEBRIS, KIND_SPARK, KIND_SPRAY})
SMOKE_KINDS = frozenset({KIND_SMOKE, KIND_TRAIL})
CLOUD_KINDS = frozenset({KIND_FIRE, KIND_SMOKE})    # the part of an explosion that render/blast.py can draw instead
# Thrown earth and wreckage are chunks and the sparks are embers: both far smaller than a puff of smoke.
THROWN_SIZE = {KIND_DEBRIS: 0.3, KIND_SPARK: 0.14}


FLARES_PER_SIDE = 3
FLARE_ASIDE_M_S, FLARE_DOWN_M_S, FLARE_TTL_S = (10.0, 18.0), (6.0, 14.0), (0.9, 1.4)
FLARE_SIZE_M = 1.6


def colours(kind: str) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    """A particle's colour when new and when spent."""
    return _COLOURS[kind]


@dataclass(frozen=True)
class Particle:
    x: float
    y: float
    z: float
    vx: float
    vy: float
    vz: float
    ttl: float
    kind: str
    size: float                 # metres
    age: float = 0.0

    @property
    def life(self) -> float:
        return min(1.0, self.age / self.ttl)


def step_particles(ps: tuple[Particle, ...], dt: float) -> tuple[Particle, ...]:
    out = []
    for p in ps:
        age = p.age + dt
        if age >= p.ttl:
            continue
        vy = p.vy - (config.GRAVITY * dt if p.kind in _GRAVITY_KINDS else 0.0)
        if p.kind in SMOKE_KINDS:
            vy += 1.5 * dt
        y = p.y + vy * dt
        if y < 0 and p.kind in _GRAVITY_KINDS:
            continue
        out.append(replace(p, x=p.x + p.vx * dt, y=y, z=p.z + p.vz * dt, vy=vy, age=age))
    return tuple(out[-MAX_PARTICLES:])


def spawn_trail(x: float, y: float, z: float, rng: random.Random, afterburner: bool,
                carry: tuple[float, float, float] = (0.0, 0.0, 0.0), with_flame: bool = True) -> tuple[Particle, ...]:
    """Smoke and flame left at the motor nozzle (x, y, z).

    The smoke hangs in the air as the missile flies on. The flame puff keeps `carry` (most of the
    missile's velocity), so it stays at the nozzle rather than a ball of fire left behind. A renderer
    that draws its own flame passes `with_flame=False`; the dice are rolled the same either way, so
    the sortie that follows does not depend on the renderer.
    """
    jitter = 0.25
    smoke = Particle(x + rng.uniform(-jitter, jitter), y + rng.uniform(-jitter, jitter), z,
                     rng.uniform(-0.6, 0.6), rng.uniform(-0.3, 0.5), rng.uniform(-0.6, 0.6), ttl=TRAIL_TTL_S,
                     kind=KIND_TRAIL, size=0.5 if not afterburner else 0.75)
    fire = Particle(x, y, z, carry[0] + rng.uniform(-0.3, 0.3), carry[1] + rng.uniform(-0.3, 0.3),
                    carry[2] + rng.uniform(-0.3, 0.3), ttl=0.18 if not afterburner else 0.3, kind=KIND_FLAME, size=0.6)
    return (smoke, fire) if with_flame else (smoke,)


def spawn_explosion(x: float, y: float, z: float, radius: float, rng: random.Random,
                    water: bool = False, fireball: bool = True) -> tuple[Particle, ...]:
    """What an explosion throws out. A renderer that draws the fireball and smoke as a cloud of its own
    (render/blast.py) passes `fireball=False` and gets only the debris, sparks and spray; the dice are
    rolled the same either way."""
    out = []
    n = int(min(220, 40 + radius * 4))
    for _ in range(n):
        kind = rng.choice((KIND_FIRE, KIND_FIRE, KIND_SMOKE, KIND_DEBRIS, KIND_SPARK)) if not water \
            else rng.choice((KIND_SPRAY, KIND_SPRAY, KIND_SMOKE, KIND_FIRE))
        speed = rng.uniform(4, 14 + radius * 0.6)
        vx, vy, vz = rng.uniform(-1, 1), rng.uniform(0.2, 1.4), rng.uniform(-1, 1)
        norm = max(1e-6, (vx * vx + vy * vy + vz * vz) ** 0.5)
        ttl = rng.uniform(0.8, 2.6) if kind != KIND_SPARK else rng.uniform(0.3, 0.9)
        size = rng.uniform(0.8, 2.2) * (1 + radius / 30) * THROWN_SIZE.get(kind, 1.0)
        if fireball or kind not in CLOUD_KINDS:
            out.append(Particle(x, y + 0.5, z, vx / norm * speed, vy / norm * speed, vz / norm * speed,
                                ttl, kind, size))
    return tuple(out)


def spawn_flares(x: float, y: float, z: float, carry: tuple[float, float, float],
                 rng: random.Random) -> tuple[Particle, ...]:
    """Decoy flares thrown out either side of the missile: bright, slow to fade, falling away behind it."""
    return tuple(Particle(x, y, z, carry[0] + side * rng.uniform(*FLARE_ASIDE_M_S), carry[1] - rng.uniform(*FLARE_DOWN_M_S),
                          carry[2], rng.uniform(*FLARE_TTL_S), KIND_SPARK, FLARE_SIZE_M)
                 for side in (-1.0, 1.0) for _ in range(FLARES_PER_SIDE))


def spawn_hit_sparks(x: float, y: float, z: float, rng: random.Random) -> tuple[Particle, ...]:
    return tuple(Particle(x, y, z, rng.uniform(-8, 8), rng.uniform(-2, 8), rng.uniform(-10, -2),
                          rng.uniform(0.3, 0.7), KIND_SPARK, 0.35) for _ in range(18))


def draw_particles(surface: pygame.Surface, cam: CameraPose, ps: tuple[Particle, ...],
                   fog_colour: tuple, fog_distance: float, horizon_y: float = config.HORIZON_Y) -> None:
    for p in sorted(ps, key=lambda q: -q.z):
        pr = project(p.x, p.y, p.z, cam, cy=horizon_y)
        if pr is None or pr.depth < MIN_PARTICLE_DEPTH_M:
            continue
        fog_t = fog_factor(pr.depth, fog_distance)
        if fog_t >= 1.0:
            continue
        c0, c1 = _COLOURS[p.kind]
        colour = mix(mix(c0, c1, p.life), fog_colour, fog_t)
        size = p.size * (1 + p.life * 1.6) if p.kind in SMOKE_KINDS else p.size * (1 - p.life * 0.6)
        r = max(1, min(MAX_PARTICLE_PX, int(size * pr.scale * 0.5)))
        pygame.draw.circle(surface, colour, (int(pr.sx), int(pr.sy)), r)
