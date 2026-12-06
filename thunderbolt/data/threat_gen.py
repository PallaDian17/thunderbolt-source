"""Things that shoot back, added to every level from 6 on: machine-gun nests, rocket launchers and planes.

Placed with their own random stream (seed 5000 + level), so the layout a level already had is untouched.
Fairness wins over numbers: a launcher with no fair place to stand is left out.
"""
from __future__ import annotations

import random
from typing import Any, Mapping

from thunderbolt.data import curves

THREAT_SEED_BASE = 5000
NEST_START_M = 600.0              # nothing fires on the missile while it is still settling after release
NEST_END_CLEAR_M = 130.0
NEST_SIDE_M = 70.0                # nests stand close to the run-in, where they can be seen
SITE_START_M = 950.0
SITE_END_CLEAR_M = 250.0          # no rocket is launched into the final dive
SITE_SIDE_M = 110.0
SITE_SPACING_M = 500.0            # two launchers this far apart never have rockets arriving together
SITE_STEP_M = 20.0
# A launcher's rocket reaches the missile between these distances short of the launcher. No wall row or
# ring may stand there: dodging a rocket and threading a gap at the same moment is not a fair ask.
MEETING_FROM_M, MEETING_TO_M = 450.0, 150.0
RING_RECOVER_M = 50.0             # a ring needs lining up in both axes: none for this far past the launcher either
PLANE_START_M, PLANE_END_CLEAR_M = 600.0, 100.0
PLANE_SPREAD_SHARE = 0.4          # a plane's guns scatter this share of what the flak of the level does


def _nests(d: int, length: float, rng: random.Random) -> list[dict[str, Any]]:
    if length - NEST_END_CLEAR_M <= NEST_START_M:
        return []
    return [{"kind": "gun_nest", "x": round(rng.uniform(-NEST_SIDE_M, NEST_SIDE_M), 1),
             "z": round(rng.uniform(NEST_START_M, length - NEST_END_CLEAR_M), 1),
             "rate": curves.gun_rate(d), "spread": curves.gun_spread(d)}
            for _ in range(curves.gun_nest_count(d))]


def _fair_site(z: float, walls: list[float], rings: list[float], taken: list[float]) -> bool:
    if any(z - MEETING_FROM_M <= wall <= z - MEETING_TO_M for wall in walls):
        return False
    if any(z - MEETING_FROM_M <= ring <= z + RING_RECOVER_M for ring in rings):
        return False
    return all(abs(z - other) >= SITE_SPACING_M for other in taken)


def _sites(d: int, length: float, walls: list[float], rings: list[float], rng: random.Random) -> list[dict[str, Any]]:
    """Launchers, each where its rocket will meet the missile in open air."""
    last = length - SITE_END_CLEAR_M
    steps = int(max(0.0, last - SITE_START_M) // SITE_STEP_M) + 1 if last >= SITE_START_M else 0
    taken: list[float] = []
    for _ in range(curves.rocket_site_count(d)):
        spots = [z for z in (SITE_START_M + i * SITE_STEP_M for i in range(steps)) if _fair_site(z, walls, rings, taken)]
        if not spots:
            break
        taken.append(rng.choice(spots))
    return [{"kind": "rocket_site", "x": round(rng.uniform(-SITE_SIDE_M, SITE_SIDE_M), 1), "z": z} for z in sorted(taken)]


def _planes(d: int, length: float, rng: random.Random) -> list[dict[str, Any]]:
    if length - PLANE_END_CLEAR_M <= PLANE_START_M:
        return []
    return [{"kind": "fighter", "x": round(rng.uniform(-30, 30), 1), "y": round(rng.uniform(30, 70), 1),
             "z": round(rng.uniform(PLANE_START_M, length - PLANE_END_CLEAR_M), 1),
             "rate": round(rng.uniform(2.0, 3.5), 1), "speed": round(rng.uniform(60, 90), 1),
             "spread": round(curves.flak_spread(d) * PLANE_SPREAD_SHARE, 1)}
            for _ in range(curves.plane_count(d))]


def threats_for(level: Mapping[str, Any], n: int) -> list[dict[str, Any]]:
    """The nests, launchers and planes for level `n`, fitted round the hazards it already has."""
    if n < curves.THREATS_FROM_LEVEL:
        return []
    rng = random.Random(THREAT_SEED_BASE + n)
    length = float(level["length"])
    if length <= 0:
        raise ValueError(f"level {n} has no length to stand threats in, got {length}")
    hazards = level.get("hazards", [])
    walls, rings = ([float(h["z"]) for h in hazards if h["kind"] == kind] for kind in ("wall", "ring"))
    out = _nests(n, length, rng) + _sites(n, length, walls, rings, rng)
    if not any(h["kind"] == "fighter" for h in hazards):
        out += _planes(n, length, rng)
    return out


def with_threats(level: Mapping[str, Any], n: int) -> dict[str, Any]:
    """A copy of the level dict with its threats added after the hazards it already had."""
    return {**level, "hazards": list(level.get("hazards", [])) + threats_for(level, n)}
