"""What the in-flight HUD shows, read off a sortie in progress. Pure: a scene in, HudData out."""
from __future__ import annotations

import math
from typing import TYPE_CHECKING

from thunderbolt import config
from thunderbolt.data.abilities import ACTION_KEY_NAME
from thunderbolt.gpu.atmosphere import target_visible
from thunderbolt.render.projector import fog_factor
from thunderbolt.ui.hud import AbilityHud, HudData, MinimapItem, ThreatMark
from thunderbolt.world import hazards as hz
from thunderbolt.world import missile as ms
from thunderbolt.world import threats as th
from thunderbolt.world.targets import predicted_position, primary_target

if TYPE_CHECKING:
    from thunderbolt.scenes.play import PlayScene

PHASE_FLIGHT, PHASE_BOOM = "flight", "boom"
TARGET_RETICLE_HEIGHT_M = 3.0
FLIGHT_PATH_MARKER_M = 600.0      # the flight path marker shows where the missile will be this far ahead
PULL_UP_WARNING_S = 1.3           # warn when the ground is this close in time and the dive is not on a target
LOW_ALTITUDE_M = 12.0
FOG_HIDES_TARGET = 0.85
HURT_SHOWN_S = 0.45               # how long the edge of the screen stays red after a hit


def seconds_to_ground(m: ms.MissileState) -> float:
    return m.y / -m.vy if m.vy < -0.05 else math.inf


def _impact_marker(scene: "PlayScene", primary) -> tuple[tuple[float, float] | None, bool]:
    """Screen position of the predicted ground impact, and whether it would destroy the primary."""
    if scene.phase != PHASE_FLIGHT:
        return None, False
    hit = ms.predicted_impact(scene.missile, scene._wind(), scene.stats)
    if hit is None:
        return None, False
    ip = scene._project(hit[0], 0.0, hit[1])
    if ip is None:
        return None, False
    reach = scene.stats.blast_radius + primary.footprint
    return (ip.sx, ip.sy), math.hypot(hit[0] - primary.x, hit[1] - primary.z) <= reach


def _flight_path_marker(scene: "PlayScene") -> tuple[float, float] | None:
    """Where the missile will be a few seconds from now if nothing changes, wind included."""
    m = scene.missile
    if scene.phase != PHASE_FLIGHT or m.speed <= 1.0 or m.phase == ms.PHASE_FALLING:
        return None
    t = min(FLIGHT_PATH_MARKER_M / m.speed, seconds_to_ground(m))
    drift = scene._wind() * scene.stats.wind_mult
    ahead = scene._project(m.x + (m.vx + drift) * t, max(0.0, m.y + m.vy * t), m.z + m.vz * t)
    return None if ahead is None else (ahead.sx, ahead.sy)


def _target_visible(scene: "PlayScene", depth: float) -> bool:
    """Whether haze still lets the pilot see the primary target (the 2D renderer keeps its fog wall)."""
    if scene.app.gpu is None:
        return fog_factor(depth, scene.level.weather.fog) < FOG_HIDES_TARGET
    return target_visible(depth, scene.level.weather, scene.cam.y, TARGET_RETICLE_HEIGHT_M)


def _reticle(scene: "PlayScene", primary):
    """Screen position of the primary target, of where a moving one will be, and whether it can be seen."""
    m = scene.missile
    pr = scene._project(primary.x, TARGET_RETICLE_HEIGHT_M, primary.z)
    if pr is None or scene.phase == PHASE_BOOM:
        return None, None, False
    ghost = None
    if scene.stats.target_lock and primary.spec.move is not None and m.speed > 1:
        eta = max(0.0, (primary.z - m.z) / max(30.0, m.speed))
        gx, gz = predicted_position(primary, eta)
        gp = scene._project(gx, TARGET_RETICLE_HEIGHT_M, gz)
        ghost = None if gp is None else (gp.sx, gp.sy)
    return (pr.sx, pr.sy), ghost, _target_visible(scene, pr.depth)


def threat_marks(scene: "PlayScene") -> tuple[ThreatMark, ...]:
    """Every rocket in the air that is closing on the missile: where it is on screen and how long it needs."""
    if scene.phase != PHASE_FLIGHT:
        return ()
    marks = []
    for r in scene.hazards.rockets:
        if r.veer != 0:
            continue                          # it has gone for a flare
        seconds = th.time_to_reach(r, scene.missile)
        at = scene._project(r.x, r.y, r.z)
        if at is not None and math.isfinite(seconds):
            marks.append(ThreatMark(at.sx, at.sy, seconds))
    return tuple(marks)


def warnings(scene: "PlayScene", on_target: bool) -> tuple[str, ...]:
    """Short words for everything that is trying to kill the missile right now, most urgent first."""
    m, w = scene.missile, scene.hazards
    flying = scene.phase == PHASE_FLIGHT
    closing = [th.time_to_reach(r, m) for r in w.rockets if r.veer == 0] if flying else []
    out: list[str] = []
    if any(seconds < th.BREAK_CUE_S for seconds in closing):
        out.append("BREAK")
    elif any(math.isfinite(seconds) for seconds in closing):
        out.append("MISSILE")
    elif flying and w.locking:
        out.append("LOCK")
    if flying and any(th.nest_in_range(n, m) for n in w.nests):
        out.append("GUNS")
    if w.shells or any(b.lethal for b in w.bursts):
        out.append("FLAK")
    if any(f.active and not f.done for f in w.fighters):
        out.append("FIGHTER")
    if w.lit:
        out.append("SEARCHLIGHT")
    if flying and hz.under_fire_risk(w, m):
        out.append("TOO HIGH")
    if m.phase == ms.PHASE_GLIDE:
        out.append("GLIDE")
    if flying and m.phase == ms.PHASE_THRUST:
        if seconds_to_ground(m) < PULL_UP_WARNING_S and not on_target:
            out.append("PULL UP")
        elif m.y < LOW_ALTITUDE_M:
            out.append("LOW ALT")
    return tuple(out)


def minimap(scene: "PlayScene") -> tuple[MinimapItem, ...]:
    w, length = scene.hazards, scene.level.length
    items = [MinimapItem(t.x, min(1.0, t.z / length), "primary" if t.spec.primary else "target")
             for t in scene.targets if not t.destroyed and not t.spec.nostrike]
    items += [MinimapItem(b.spec.x, b.spec.z / length, "flak") for b in w.batteries]
    items += [MinimapItem(n.spec.x, n.spec.z / length, "flak") for n in w.nests]
    items += [MinimapItem(s.spec.x, s.spec.z / length, "launcher") for s in w.sites]
    items += [MinimapItem(r.x, max(0.0, min(1.0, r.z / length)), "rocket") for r in w.rockets]
    items += [MinimapItem(f.x, min(1.0, f.z / length), "fighter") for f in w.fighters if f.active and not f.done]
    items += [MinimapItem(s.x, s.z / length, s.kind) for s in w.statics]
    items += [MinimapItem(s.spec.x, s.spec.z / length, "light") for s in w.searchlights]
    return tuple(items)


def hud_data(scene: "PlayScene") -> HudData:
    m, stats = scene.missile, scene.stats
    primary = primary_target(scene.targets)
    reticle, ghost, visible = _reticle(scene, primary)
    impact, on_target = _impact_marker(scene, primary)
    return HudData(
        impact=impact, impact_on_target=on_target, flight_path=_flight_path_marker(scene),
        level_name=scene.level.name, target_name=primary.spec.label or primary.kind,
        fuel_frac=m.fuel / max(1e-6, stats.fuel), fuel_s=m.fuel, thrusting=m.thrusting,
        gliding=m.phase == ms.PHASE_GLIDE,
        afterburner_frac=(m.afterburner_left / config.AFTERBURNER_DURATION_S) if stats.afterburner else None,
        speed=m.speed, altitude=m.y, distance=primary.z - m.z, reticle=reticle, ghost=ghost,
        target_visible=visible, wind_x=scene._wind(), warnings=warnings(scene, on_target),
        health_frac=max(0.0, min(1.0, m.health / max(1e-6, stats.health))),
        hurt=max(0.0, min(1.0, scene.hurt / HURT_SHOWN_S)), threats=threat_marks(scene),
        terminal=scene._terminal(), lit=scene.hazards.lit, close_calls=scene.close_calls,
        progress=max(0.0, min(1.0, m.z / scene.level.length)), missile_x=m.x, half_width=scene.level.half_width,
        minimap=minimap(scene), radar=stats.radar, banner=scene.banner, t=scene.time,
        ability=AbilityHud(scene.ability.ability.name, scene.ability.charges, scene.ability.on,
                           scene.ability.fraction_left, ACTION_KEY_NAME),
    )
