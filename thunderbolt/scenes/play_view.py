"""Builds the GPU FrameData (instances, particles, lights, camera) from the play scene's state."""
from __future__ import annotations

import math
from dataclasses import replace
from typing import TYPE_CHECKING

import numpy as np

from thunderbolt import config
from thunderbolt.config import MissileStats
from thunderbolt.gpu.frame import PARTICLE_FLOATS, FrameData, InstanceDraw
from thunderbolt.gpu.lighting import light_rig
from thunderbolt.render import blast as bl
from thunderbolt.render import burning
from thunderbolt.render import particles as fx
from thunderbolt.render import plume
from thunderbolt.render.camera3d import model_matrix
from thunderbolt.render.models_bomber import PROPELLER_HUBS
from thunderbolt.render.projector import CameraPose, mix
from thunderbolt.scenes import release
from thunderbolt.world import hazards as hz
from thunderbolt.world import missile as ms
from thunderbolt.world.collision import CLUSTER_RADIUS_MULT, bomblet_offsets

if TYPE_CHECKING:
    from thunderbolt.scenes.play import PlayScene
    from thunderbolt.world.targets import Target

SHIP_KINDS = frozenset({"ship", "battleship", "carrier"})
VEHICLE_KINDS = frozenset({"truck", "halftrack", "tank", "train", "flak_gun"})   # left as burnt-out hulks
HARD_KINDS = frozenset({"bunker", "uboat_pen", "dam", "bridge", "v2_bunker"})    # concrete: blackened, still standing
SUNK_TINT = (0.35, 0.33, 0.32, 0.0)
CHARRED_TINT = (0.30, 0.28, 0.27, 0.0)
BLACKENED_TINT = (0.55, 0.52, 0.50, 0.0)
AFLOAT_KINDS = SHIP_KINDS | {"uboat_pen"}      # what belongs in the sea; anything else on a sea theatre needs land
ISLET_TOP_M = 0.45            # how far an islet, and whatever stands on it, rises clear of the water
ISLET_TOP_SPREAD_M = 0.10     # ... give or take, by where it lies, so two that touch never share a top to flicker
ISLET_TOP_STEPS = 97
ISLET_PER_FOOTPRINT, ISLET_MARGIN_M = 2.6, 2.0   # a target's islet reaches past its yard, with a strip of shore
PROP_ISLET_M, GUN_ISLET_M, LIGHT_ISLET_M = 4.0, 8.0, 6.0   # radius of the islet under a tree, a flak gun, a searchlight
NEST_ISLET_M, SITE_ISLET_M = 5.0, 7.0                      # ... under a machine-gun nest, a rocket launcher
ROCKET_DRAWN_SCALE = 1.6      # a rocket is drawn larger than life: it is seen head-on, for a second or two
ROCKET_GLOW_M = 2.8           # its motor shows as a point of light long before its shape does
ROCKET_CORE_M = 1.1
ROCKET_GLOW_COVER = 0.85      # ... and hides the ground behind it, or it would be lost against sand and snow
ROCKET_GLOW: tuple[float, float, float] = (1.0, 0.42, 0.10)
ROCKET_CORE: tuple[float, float, float] = (1.0, 0.95, 0.80)
ROCKET_GLOW_BEHIND_M = 2.6
ISLET_TINT = {"atlantic": (0.50, 0.50, 0.50, 0.0), "fjord": (0.40, 0.42, 0.46, 0.0), "pacific": (0.95, 0.88, 0.68, 0.0)}
DEFAULT_ISLET_TINT = (0.60, 0.58, 0.52, 0.0)
BURNT_OUT_KINDS = frozenset({"fuel_dump"})    # steel tanks do not fall down like a house: they stand there black
# What a ruin is made of: the pale masonry of the wreck model takes the colour of the building it was.
RUIN_TINT = {"depot": (0.40, 0.31, 0.24, 0.0), "tent": (0.36, 0.34, 0.26, 0.0), "building": (0.70, 0.64, 0.54, 0.0),
             "church": (0.58, 0.56, 0.53, 0.0), "hospital": (0.82, 0.81, 0.79, 0.0)}
DEFAULT_RUIN_TINT = (0.60, 0.50, 0.44, 0.0)
RUIN_HEIGHT = {"tent": 0.3}   # canvas and poles leave no walls standing: a ruin this share of the usual height
HULK_SKEW_DEG, HULK_LEAN_DEG = 17.0, 9.0    # a hulk is knocked round and over onto one side
SCORCH_PER_FOOTPRINT = 1.5    # the burn mark reaches this many footprints from the middle of the target ...
SCORCH_MAX_M = 16.0           # ... but under a dam or a bridge it is still only the size of a blast
SHAKE_M_PER_PX = 0.02
BEAM_TOP_M = 140.0
BEAM_SEGMENTS = 40
SHOT_DOWN_BLAST_SCALE = 0.4   # a missile hit in flight goes off as a much smaller burst
# What a ground burst kicks up, by theatre (display rgb); anywhere else it is plain earth.
DUST_BY_THEME = {"desert": (0.60, 0.51, 0.37), "mediterranean": (0.62, 0.56, 0.45), "bocage": (0.50, 0.44, 0.34),
                 "winter": (0.90, 0.92, 0.95), "ruhr_night": (0.42, 0.40, 0.40), "ardennes": (0.46, 0.42, 0.36),
                 "berlin": (0.55, 0.50, 0.46)}
_SOFTNESS = {fx.KIND_SMOKE: 0.85, fx.KIND_FIRE: 0.5, fx.KIND_SPARK: 0.2, fx.KIND_DEBRIS: 0.05, fx.KIND_SPRAY: 0.6}
_ALPHA = {fx.KIND_SMOKE: 0.5, fx.KIND_FIRE: 0.9, fx.KIND_SPARK: 1.0, fx.KIND_DEBRIS: 0.95, fx.KIND_SPRAY: 0.6}
_ADDITIVE = frozenset({fx.KIND_FIRE, fx.KIND_SPARK})
PHASE_BOOM = "boom"           # scenes/play.py PHASE_BOOM, which imports this module
BOMBER_BEHIND_M = 40.0         # the bomber is drawn until it is this far behind the camera
PROPELLER_DEG_PER_S = 1300.0   # slow enough to read as turning at 60 frames a second, not as a strobe
BOMBLET_RIPPLE_S = 0.09       # each bomblet of a cluster goes off this long after the one before
NOZZLE_BEHIND_M = 2.15        # the missile model's nozzle ends this far behind its centre
TRAIL_ALPHA = 0.42
TRAIL_COOL_S = 0.3            # exhaust is clear hot gas for this long before it shows as smoke
TRAIL_SPREAD = 4.0            # how many times its first width the smoke has gained by the end
TRAIL_FADE = 1.2
TRAIL_SOFTNESS = 0.9
PUFF_RADIUS_PER_SIZE = 0.55   # a particle's size is its width at birth; the GPU wants a radius
MIN_PUFF_RADIUS_M = 0.08
ROW_SIZE, ROW_ALPHA, ROW_LIGHT = 3, 7, 9    # where a GPU particle row keeps its radius, its alpha and whether it is light
BURN_FROM_S, BURN_FULL_S = 0.5, 1.6        # a wreck catches fire as the fireball clears
WRECK_FIRE_MIN_M, WRECK_FIRE_MAX_M = 3.0, 9.0   # the fire is as wide as the wreck, within reason
SHIP_FIRE_HEIGHT_M = 3.0      # a ship burns on its deck
FIERCE_FIRE = {"fuel_dump": 1.5}   # fuel burns far bigger than the tanks that held it
CRATER_PROP_M = 6.0           # old shell holes scattered as scenery are burn marks this wide
SHELL_GLOW_M = 0.9
BEAM_ALPHA_LIT = 0.16
BEAM_ALPHA_IDLE = 0.1
NO_TINT = (1.0, 1.0, 1.0, 0.0)
TERRAIN_PROPS = frozenset({"ridge"})   # stand-in hills from the 2D renderer: the GPU terrain has real ones
WALL_DEPTH_PER_HEIGHT = 0.18  # a cliff's base spreads with its height, so it reads as rock, not as a screen
SPEED_BLUR_FROM = 0.85        # fraction of cruise speed where the edges of the frame start to streak
SPEED_BLUR_FULL = 1.9         # ... and where the streaks are at full length (afterburner, steep dive)
# Walls and ridges are grey concrete / rock in the model; tint them to the theatre.
WALL_TINT = {"fjord": (0.62, 0.66, 0.72, 0.0), "ardennes": (0.50, 0.58, 0.46, 0.0),
             "ruhr_night": (0.55, 0.55, 0.62, 0.0), "berlin": (0.80, 0.68, 0.60, 0.0)}


def shaken_camera(cam: CameraPose, offset: tuple[int, int]) -> CameraPose:
    return replace(cam, x=cam.x + offset[0] * SHAKE_M_PER_PX, y=cam.y - offset[1] * SHAKE_M_PER_PX)


def _prop_yaw(x: float, z: float) -> float:
    return float((int(x * 7.31 + z * 3.17) * 37) % 360)


def target_instances(t: "Target", ground: float = 0.0) -> list[InstanceDraw]:
    """A target as it stands, or what the hit left of it: a burn mark under a ruin, a hulk or a blackened shell.

    `ground` is the height of the land it stands on: 0 everywhere but on an islet.
    """
    yaw = 0.0 if t.dir_x >= 0 else 180.0
    if not t.destroyed:
        return [InstanceDraw(t.kind, model_matrix(t.x, ground, t.z, yaw=yaw))]
    if t.kind in SHIP_KINDS:
        return [InstanceDraw(t.kind, model_matrix(t.x, -2.5, t.z, yaw=yaw, pitch=14.0, roll=22.0), tint=SUNK_TINT,
                             shadow=False)]
    spread = min(SCORCH_MAX_M, t.footprint * SCORCH_PER_FOOTPRINT)
    turned = _prop_yaw(t.x, t.z)
    scorch = InstanceDraw("scorch", model_matrix(t.x, ground, t.z, yaw=turned, scale=(spread, 1.0, spread)), shadow=False)
    if t.kind in VEHICLE_KINDS:
        askew = model_matrix(t.x, ground, t.z, yaw=yaw + HULK_SKEW_DEG, roll=HULK_LEAN_DEG)
        return [scorch, InstanceDraw(t.kind, askew, tint=CHARRED_TINT)]
    if t.kind in HARD_KINDS:
        return [scorch, InstanceDraw(t.kind, model_matrix(t.x, ground, t.z, yaw=yaw), tint=BLACKENED_TINT)]
    if t.kind in BURNT_OUT_KINDS:
        return [scorch, InstanceDraw(t.kind, model_matrix(t.x, ground, t.z, yaw=yaw), tint=CHARRED_TINT)]
    height = t.footprint * RUIN_HEIGHT.get(t.kind, 1.0)
    ruin = model_matrix(t.x, ground, t.z, yaw=yaw, scale=(t.footprint, height, t.footprint))
    return [scorch, InstanceDraw("wreck", ruin, tint=RUIN_TINT.get(t.kind, DEFAULT_RUIN_TINT))]


def islet_top(x: float, z: float) -> float:
    """How high the islet at this spot rises: always the same there, and not the same as its neighbours."""
    step = (int(x * 3.7) * 73 + int(z * 3.7) * 151) % ISLET_TOP_STEPS
    return ISLET_TOP_M + (step / (ISLET_TOP_STEPS - 1) - 0.5) * ISLET_TOP_SPREAD_M


def standing_height(t: "Target", water: bool) -> float:
    """How high the land under a target lies: the top of its islet at sea, the ground anywhere else."""
    if not water or t.kind in AFLOAT_KINDS:
        return 0.0
    return islet_top(t.x, t.z)


def islet_under(x: float, z: float, radius: float, theme_key: str) -> InstanceDraw:
    """Land `radius` metres across for something to stand on at sea, in the rock or sand of the theatre."""
    if radius <= 0:
        raise ValueError(f"islet radius must be positive, got {radius}")
    matrix = model_matrix(x, 0.0, z, yaw=_prop_yaw(x, z), scale=(radius, islet_top(x, z), radius))
    return InstanceDraw("islet", matrix, tint=ISLET_TINT.get(theme_key, DEFAULT_ISLET_TINT), shadow=False)


def grounded(key: str, x: float, z: float, water: bool, theme_key: str, radius: float, yaw: float = 0.0,
             scale: float = 1.0) -> list[InstanceDraw]:
    """Something that stands on the ground. On a sea theatre it gets an islet `radius` metres across to stand on."""
    if not water:
        return [InstanceDraw(key, model_matrix(x, 0.0, z, yaw=yaw, scale=scale))]
    stood = InstanceDraw(key, model_matrix(x, islet_top(x, z), z, yaw=yaw, scale=scale))
    return [islet_under(x, z, radius, theme_key), stood]


def grounded_target(t: "Target", water: bool, theme_key: str) -> list[InstanceDraw]:
    """A target and the land under it: ships and pens sit in the sea, anything else at sea gets an islet."""
    ground = standing_height(t, water)
    if ground == 0.0:
        return target_instances(t)
    radius = t.footprint * ISLET_PER_FOOTPRINT + ISLET_MARGIN_M
    return [islet_under(t.x, t.z, radius, theme_key), *target_instances(t, ground=ground)]


def _prop_instances(scene: "PlayScene") -> list[InstanceDraw]:
    """Scattered scenery: trees and buildings, and old shell holes drawn as burn marks (on land only)."""
    out: list[InstanceDraw] = []
    water, theme_key = scene.theme.water, scene.theme.key
    for p in scene.level.props:
        if p.kind == "crater" and water:
            continue
        if p.kind == "crater":
            wide = CRATER_PROP_M * p.scale
            out.append(InstanceDraw("scorch", model_matrix(p.x, 0.0, p.z, yaw=_prop_yaw(p.x, p.z),
                                                           scale=(wide, 1.0, wide)), shadow=False))
        elif p.kind not in TERRAIN_PROPS:
            out += grounded(p.kind, p.x, p.z, water, theme_key, PROP_ISLET_M * p.scale, yaw=_prop_yaw(p.x, p.z),
                            scale=p.scale)
    return out


def _along(vx: float, vy: float, vz: float) -> tuple[float, float]:
    """Yaw and pitch that lay a model's +z axis along a velocity."""
    speed = math.sqrt(vx * vx + vy * vy + vz * vz) or 1.0
    return math.degrees(math.atan2(vx, vz)), -math.degrees(math.asin(max(-1.0, min(1.0, vy / speed))))


def facing_yaw(x: float, z: float, m: ms.MissileState) -> float:
    """Yaw that turns a ground model's front (-z) to the missile coming at it; 0 once the missile is past."""
    if m.z >= z:
        return 0.0
    return math.degrees(math.atan2(x - m.x, z - m.z))


def threat_instances(world: hz.HazardWorld, m: ms.MissileState, water: bool, theme_key: str) -> list[InstanceDraw]:
    """Machine-gun nests and rocket launchers turned towards the missile, and every rocket in flight."""
    out: list[InstanceDraw] = []
    for key, things, islet in (("gun_nest", world.nests, NEST_ISLET_M), ("rocket_site", world.sites, SITE_ISLET_M)):
        for thing in things:
            x, z = thing.spec.x, thing.spec.z
            out += grounded(key, x, z, water, theme_key, islet, yaw=facing_yaw(x, z, m))
    for r in world.rockets:
        yaw, pitch = _along(r.vx, r.vy, r.vz)
        out.append(InstanceDraw("rocket", model_matrix(r.x, r.y, r.z, yaw=yaw, pitch=pitch, scale=ROCKET_DRAWN_SCALE),
                                shadow=False))
    return out


def rocket_rows(rockets: tuple) -> list[list[float]]:
    """The motor of each rocket in flight: an orange glow with a white-hot core, just behind it."""
    rows: list[list[float]] = []
    for r in rockets:
        speed = math.sqrt(r.vx * r.vx + r.vy * r.vy + r.vz * r.vz) or 1.0
        back = ROCKET_GLOW_BEHIND_M / speed
        x, y, z = r.x - r.vx * back, r.y - r.vy * back, r.z - r.vz * back
        rows.append(plume.Puff(x, y, z, ROCKET_GLOW_M, ROCKET_GLOW, 0.9, 0.5, cover=ROCKET_GLOW_COVER).row())
        rows.append(plume.Puff(x, y, z, ROCKET_CORE_M, ROCKET_CORE, 1.0, 0.25, cover=ROCKET_GLOW_COVER).row())
    return rows


def build_instances(scene: "PlayScene") -> list[InstanceDraw]:
    level = scene.level
    water, theme_key = scene.theme.water, scene.theme.key
    out = _prop_instances(scene)
    for t in scene.targets:
        out += grounded_target(t, water, theme_key)
    for b in scene.hazards.batteries:
        out += grounded("flak_gun", b.spec.x, b.spec.z, water, theme_key, GUN_ISLET_M)
    for s in scene.hazards.statics:
        if s.kind == "balloon":
            out.append(InstanceDraw("balloon", model_matrix(s.x, s.height, s.z)))
            out.append(InstanceDraw("cable", model_matrix(s.x, 0.0, s.z, scale=(1.0, max(1.0, s.height - 2.0), 1.0)),
                                    shadow=False))
        elif s.kind == "wall":
            height = max(1.0, s.height)
            out.append(InstanceDraw("wall", model_matrix(s.x, 0.0, s.z, scale=(max(1.0, s.width), height,
                                                                              max(1.0, height * WALL_DEPTH_PER_HEIGHT))),
                                    tint=WALL_TINT.get(theme_key, NO_TINT)))
        elif s.kind == "ring":
            out.append(InstanceDraw("ring", model_matrix(s.x, s.y, s.z, scale=max(1.0, s.radius)), shadow=False))
    for s in scene.hazards.searchlights:
        out += grounded("searchlight", s.spec.x, s.spec.z, water, theme_key, LIGHT_ISLET_M)
    for f in scene.hazards.fighters:
        if f.active and not f.done:
            out.append(InstanceDraw("fighter", model_matrix(f.x, f.y, f.z, yaw=180.0)))
    for t in scene.hazards.tracers:
        yaw, pitch = _along(t.vx, t.vy, t.vz)
        out.append(InstanceDraw("tracer", model_matrix(t.x, t.y, t.z, yaw=yaw, pitch=pitch), shadow=False))
    out += threat_instances(scene.hazards, scene.missile, water, theme_key)
    out += bomber_instances(scene)
    out += _missile(scene)
    return out


def bomber_instances(scene: "PlayScene") -> list[InstanceDraw]:
    """The bomber and its turning propellers, until it has fallen well behind the camera."""
    if scene.bomber_z < scene.cam.z - BOMBER_BEHIND_M:
        return []
    pose = release.bomber_pose(scene.level.spawn_alt, scene.bomber_z, scene.release_age)
    body = model_matrix(pose.x, pose.y, pose.z, pitch=-pose.climb_deg, roll=pose.bank_deg)
    spin = (scene.time * PROPELLER_DEG_PER_S) % 360.0
    blades = [InstanceDraw("propeller", body @ model_matrix(*hub, roll=spin * side), shadow=False)
              for hub, side in zip(PROPELLER_HUBS, (1.0, -1.0))]
    return [InstanceDraw("bomber", body), *blades]


def _missile(scene: "PlayScene") -> list[InstanceDraw]:
    if scene.phase == PHASE_BOOM:
        return []
    m = scene.missile
    return [InstanceDraw(scene.missile_type.model, model_matrix(m.x, m.y, m.z, yaw=m.yaw, pitch=-m.pitch, roll=m.roll))]


def burst_at(theme_key: str, water: bool, at: tuple[float, float, float], radius: float, air_burst: bool,
             shot_down: bool) -> bl.Blast:
    """The explosion to draw for a detonation at `at`: in the air, on water, or on this theatre's ground."""
    kind = bl.AIR if air_burst else bl.WATER if water else bl.GROUND
    seed = int(at[0] * 7.0 + at[2] * 13.0) & 0xFFFF
    return bl.Blast(at[0], at[1], at[2], radius * (SHOT_DOWN_BLAST_SCALE if shot_down else 1.0), kind, seed,
                    DUST_BY_THEME.get(theme_key, bl.DEFAULT_DUST))


def bomblet_bursts(theme_key: str, water: bool, at: tuple[float, float, float], radius: float,
                   stats: MissileStats, line_yaw: float | None = None) -> tuple[bl.Blast, ...]:
    """A small burst on the surface where each bomblet of a cluster comes down round a hit at `at`.

    In a ring, or in a row along `line_yaw` when the bomblets were dropped as a stick.
    """
    return tuple(burst_at(theme_key, water, (at[0] + dx, 0.0, at[2] + dz), radius * CLUSTER_RADIUS_MULT,
                          air_burst=False, shot_down=False)
                 for dx, dz in bomblet_offsets(stats.bomblets, stats.bomblet_spread, line_yaw))


def burning_rows(scene: "PlayScene") -> list[list[float]]:
    """Fire and smoke on everything the blast destroyed, catching as the fireball clears."""
    if scene.phase != PHASE_BOOM:
        return []
    strength = bl.smooth((scene.blast_age - BURN_FROM_S) / (BURN_FULL_S - BURN_FROM_S))
    rows: list[list[float]] = []
    water = scene.theme.water
    for t in scene.targets:
        if t.destroyed and strength > 0.0:
            size = max(WRECK_FIRE_MIN_M, min(WRECK_FIRE_MAX_M, t.footprint * FIERCE_FIRE.get(t.kind, 1.0)))
            at = (t.x, SHIP_FIRE_HEIGHT_M if t.kind in SHIP_KINDS else standing_height(t, water), t.z)
            seed = int(t.x * 3.0 + t.z) & 0xFFFF
            rows.extend(puff.row() for puff in burning.burning_puffs(at, size, scene.time, strength, seed))
    return rows


def blast_rows(scene: "PlayScene") -> list[list[float]]:
    """The explosion as GPU particle rows, back layer first. Nothing until the missile has gone off."""
    if scene.burst is None or scene.phase != PHASE_BOOM:
        return []
    rows = [puff.row() for puff in bl.blast_puffs(scene.burst, scene.blast_age)]
    for i, burst in enumerate(scene.bomblets):
        age = scene.blast_age - BOMBLET_RIPPLE_S * (i + 1)
        if age > 0.0:
            rows.extend(puff.row() for puff in bl.blast_puffs(burst, age))
    return rows


def _trail_row(p: fx.Particle, colour: tuple) -> list[float]:
    """Exhaust smoke: nothing while it is still hot gas, then a puff that spreads and thins."""
    cooled = min(1.0, p.age / TRAIL_COOL_S)
    alpha = TRAIL_ALPHA * cooled * cooled * (3.0 - 2.0 * cooled) * (1.0 - p.life) ** TRAIL_FADE
    radius = max(MIN_PUFF_RADIUS_M, p.size * (1.0 + p.life * TRAIL_SPREAD) * PUFF_RADIUS_PER_SIZE)
    return [p.x, p.y, p.z, radius, colour[0] / 255, colour[1] / 255, colour[2] / 255, alpha, TRAIL_SOFTNESS, 0.0]


def particle_row(p: fx.Particle) -> list[float] | None:
    """One simulated particle as a GPU particle row, or None for a kind the GPU renderer does not draw."""
    if p.kind == fx.KIND_FLAME:
        return None
    colour = mix(*fx.colours(p.kind), p.life)
    if p.kind == fx.KIND_TRAIL:
        return _trail_row(p, colour)
    size = p.size * (1 + p.life * 1.6) if p.kind == fx.KIND_SMOKE else p.size * (1 - p.life * 0.6)
    alpha = _ALPHA[p.kind] * (1.0 - p.life * (0.9 if p.kind == fx.KIND_SMOKE else 0.5))
    return [p.x, p.y, p.z, max(MIN_PUFF_RADIUS_M, size * PUFF_RADIUS_PER_SIZE), colour[0] / 255, colour[1] / 255,
            colour[2] / 255, alpha, _SOFTNESS[p.kind], 1.0 if p.kind in _ADDITIVE else 0.0]


def exhaust_rows(scene: "PlayScene") -> list[list[float]]:
    """The standing flame behind a lit motor, along the missile's own axis. Nothing once it has burnt out or hit."""
    m = scene.missile
    if not m.thrusting or scene.phase == PHASE_BOOM:
        return []
    forward = model_matrix(0.0, 0.0, 0.0, yaw=m.yaw, pitch=-m.pitch, roll=m.roll) @ (0.0, 0.0, 1.0, 0.0)
    backwards = (-float(forward[0]), -float(forward[1]), -float(forward[2]))
    nozzle = (m.x + backwards[0] * NOZZLE_BEHIND_M, m.y + backwards[1] * NOZZLE_BEHIND_M,
              m.z + backwards[2] * NOZZLE_BEHIND_M)
    return [puff.row() for puff in plume.exhaust_puffs(nozzle, backwards, scene.time, m.afterburner_on)]


def _particle_rows(scene: "PlayScene") -> list[list[float]]:
    rows = [row for row in (particle_row(p) for p in scene.particles) if row is not None]
    for b in scene.hazards.bursts:
        life = b.age / hz.BURST_TTL_S
        grow = 0.6 + min(1.0, b.age * 1.6) * 0.6
        rows.append([b.x, b.y, b.z, b.radius * grow, 0.22, 0.2, 0.19, 0.85 * (1 - life), 0.9, 0.0])
        if b.age < 0.14:
            flash = 1.0 - b.age / 0.14
            rows.append([b.x, b.y, b.z, b.radius * 1.4, 1.0, 0.75, 0.35, flash, 0.6, 1.0])
    for shell in scene.hazards.shells:
        sx, sy, sz = hz.shell_position(shell)
        rows.append([sx, sy, sz, SHELL_GLOW_M, 1.0, 0.55, 0.25, 0.9, 0.3, 1.0])
    rows.extend(rocket_rows(scene.hazards.rockets))
    for s in scene.hazards.searchlights:
        bx = s.beam_x()
        alpha = BEAM_ALPHA_LIT if scene.hazards.lit else BEAM_ALPHA_IDLE
        for i in range(BEAM_SEGMENTS):
            t = (i + 0.5) / BEAM_SEGMENTS
            rows.append([s.spec.x + (bx - s.spec.x) * t, BEAM_TOP_M * t, s.spec.z, 3.0 + 12.0 * t,
                         0.95, 0.93, 0.75, alpha * (1.0 - t * 0.5), 1.0, 1.0])
    rows.extend(exhaust_rows(scene))
    # the cloud goes behind the fires it leaves, and both behind the debris and sparks thrown out of them
    return blast_rows(scene) + burning_rows(scene) + rows


def speed_blur(speed: float, cruise_speed: float) -> float:
    """0..1: how hard the edges of the frame streak at this airspeed."""
    ratio = speed / max(1.0, cruise_speed)
    return max(0.0, min(1.0, (ratio - SPEED_BLUR_FROM) / (SPEED_BLUR_FULL - SPEED_BLUR_FROM)))


def build_frame(scene: "PlayScene", cam: CameraPose) -> FrameData:
    rows = _particle_rows(scene)
    particles = np.asarray(rows, dtype=np.float32) if rows else np.zeros((0, PARTICLE_FLOATS), dtype=np.float32)
    flying = scene.phase not in (PHASE_BOOM, "release")
    blur = speed_blur(scene.missile.speed, scene.stats.speed) if flying else 0.0
    return FrameData(cam=cam, light=light_rig(scene.theme, scene.level), time=scene.time,
                     instances=build_instances(scene), particles=particles, speed_blur=blur)
