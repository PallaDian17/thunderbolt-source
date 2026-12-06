"""Procedural level generation from a campaign template and the difficulty curves.
Deterministic: level n always uses seed 1000 + n."""
from __future__ import annotations

import random
from typing import Any

from thunderbolt import config
from thunderbolt.data import curves
from thunderbolt.data.campaigns import Campaign, campaign_for_level

SEED_BASE = 1000
NOSTRIKE_CAMPAIGNS = frozenset({2, 4, 6, 9, 10})
DECOY_CAMPAIGNS = frozenset({4, 6, 9, 10})
ARMOURED_FROM_CAMPAIGN = 4
NARROW_CAMPAIGNS = frozenset({5, 10})
NARROW_HALF_WIDTH_M = 140.0
# Obstacle placement. Nothing solid sits where the missile is still settling after release, or on
# the final dive, and consecutive gates are always close enough in line to be flown.
OBSTACLE_START_M = 750.0
FLAK_START_M = 600.0
BALLOON_APPROACH_CLEAR_M = 350.0
WALL_APPROACH_CLEAR_M = 450.0
WALL_MIN_ROW_SPACING_M = 300.0
WALL_GAP_SLOPE = 0.15             # a gap may shift sideways by at most this fraction of the distance flown
WALL_GAP_X_LIMIT_M = 40.0
WALL_OVERHANG_M = 20.0            # walls run past the corridor edge so there is no way round the end
BALLOON_WALL_CLEAR_M = 80.0
BALLOON_GAP_LANE_M = 220.0        # this far either side of a wall row its gap lane stays free of balloons
BALLOON_GAP_MARGIN_M = 14.0
BALLOON_CLUMP_Z_M = 100.0          # two balloons this close along the corridor ...
BALLOON_CLUMP_X_M = 35.0           # ... must be at least this far apart sideways
RING_SPACING_M = 260.0
RING_APPROACH_M = 450.0
RING_ZONE_BEFORE_M = 300.0
RING_ZONE_AFTER_M = 50.0
RING_MIN_Y_M = 41.0
RING_RADIUS_START_M = 23.0        # ring radius at the start of the tunnel campaign
RING_RADIUS_SHRINK_M = 0.3        # how much tighter each later sortie's rings are
RING_RADIUS_JITTER_M = 2.0
RING_STEP_X_M = 12.0              # largest sideways and vertical step from one ring to the next
RING_STEP_Y_M = 7.0
RING_START_Y_M = 55.0             # height of the first ring: a gentle descent from cruise height
RING_MAX_Y_M = 78.0
RING_CAMPAIGN_START = 90
NOSTRIKE_OFFSET_M = (50.0, 75.0)
PLACEMENT_TRIES = 8
TARGET_LABELS = {
    "depot": "Supply Depot", "tent": "Field Camp", "fuel_dump": "Fuel Dump", "truck": "Supply Truck",
    "halftrack": "Half-track", "tank": "Panzer", "ship": "Supply Ship", "battleship": "Battleship",
    "carrier": "Aircraft Carrier", "bunker": "Bunker", "uboat_pen": "U-boat Pen", "dam": "Dam",
    "bridge": "Bridge", "train": "Train", "v2_bunker": "V-2 Bunker", "flak_gun": "Flak Battery",
    "building": "Command Post", "church": "Church", "hospital": "Hospital",
}


def rng_for_level(n: int) -> random.Random:
    return random.Random(SEED_BASE + n)


def _pick_primary_kind(c: Campaign, rng: random.Random, index: int) -> str:
    pool = list(c.soft_targets)
    # Early in a campaign stick to its simplest kind so new mechanics arrive one at a time.
    if index <= 2 and pool:
        return pool[0]
    return rng.choice(pool)


def _move_for(kind: str, c: Campaign, d: int, rng: random.Random) -> dict[str, Any] | None:
    if kind not in c.moving_pool or rng.random() > curves.mover_chance(d):
        return None
    speed = curves.mover_speed(d) * rng.uniform(0.75, 1.0)
    if kind == "ship":
        speed *= 0.5
    if kind == "train":
        speed *= 1.3
    return {"dir_x": rng.choice((-1.0, 1.0)), "speed": round(speed, 1),
            "range_x": round(rng.uniform(30, 80), 1)}


def _targets(c: Campaign, d: int, index: int, length: float, rng: random.Random) -> list[dict[str, Any]]:
    kind = _pick_primary_kind(c, rng, index)
    spread = curves.primary_x_spread(d)
    px = round(rng.uniform(-spread, spread), 1)
    armour = 1 if (kind == "bunker" and c.number >= ARMOURED_FROM_CAMPAIGN) else 0
    if kind == "v2_bunker":
        armour = 2 if index >= 4 else 1
    targets = [{"kind": kind, "x": px, "z": length, "primary": True, "armour": armour,
                "hp": 50.0 if armour == 0 else 90.0, "move": _move_for(kind, c, d, rng),
                "label": TARGET_LABELS.get(kind, kind.title())}]
    for _ in range(curves.target_count(d) - 1):
        sk = rng.choice(c.soft_targets)
        sx = px + rng.choice((-1, 1)) * rng.uniform(14, 45)
        sz = length + rng.uniform(-60, 60)
        targets.append({"kind": sk, "x": round(sx, 1), "z": round(sz, 1), "armour": 0,
                        "move": _move_for(sk, c, d, rng), "label": TARGET_LABELS.get(sk, sk)})
    if c.number in NOSTRIKE_CAMPAIGNS and rng.random() < 0.6:
        nk = rng.choice(("church", "hospital"))
        targets.append({"kind": nk, "x": round(px + rng.choice((-1, 1)) * rng.uniform(*NOSTRIKE_OFFSET_M), 1),
                        "z": round(length + rng.uniform(-30, 30), 1), "nostrike": True,
                        "label": TARGET_LABELS[nk]})
    if c.number in DECOY_CAMPAIGNS and index >= 3 and rng.random() < 0.55:
        targets.append({"kind": kind, "x": round(px + rng.choice((-1, 1)) * rng.uniform(45, 80), 1),
                        "z": round(length + rng.uniform(-40, 40), 1), "decoy": True,
                        "label": f"Decoy {TARGET_LABELS.get(kind, kind)}"})
    return targets


def _flak(c: Campaign, d: int, length: float, rng: random.Random) -> list[dict[str, Any]]:
    kinds = [k for k in c.hazards if k.startswith("flak")]
    out = []
    for _ in range(curves.flak_count(d)):
        if not kinds:
            break
        kind = rng.choice(kinds)
        z = rng.uniform(FLAK_START_M, length - 60)
        out.append({"kind": kind, "x": round(rng.uniform(-150, 150), 1), "z": round(z, 1),
                    "rate": curves.flak_rate(d) * (0.8 if kind == "flak_light" else 1.0),
                    "spread": curves.flak_spread(d) * (1.5 if kind == "flak_light" else 1.0),
                    "radius": curves.flak_radius(d)})
    return out


def _rings(c: Campaign, d: int, length: float, rng: random.Random) -> list[dict[str, Any]]:
    """A run of rings ending a clear dive short of the target. Each is a gentle step from the last."""
    if "ring" not in c.hazards:
        return []
    out = []
    n = curves.ring_count(d)
    start = max(OBSTACLE_START_M, length - RING_APPROACH_M - RING_SPACING_M * (n - 1))
    x, y = 0.0, RING_START_Y_M
    radius = RING_RADIUS_START_M - RING_RADIUS_SHRINK_M * max(0, d - RING_CAMPAIGN_START)
    for i in range(n):
        x = max(-50.0, min(50.0, x + rng.uniform(-RING_STEP_X_M, RING_STEP_X_M)))
        y = max(RING_MIN_Y_M, min(RING_MAX_Y_M, y + rng.uniform(-RING_STEP_Y_M, RING_STEP_Y_M)))
        out.append({"kind": "ring", "x": round(x, 1), "y": round(y, 1), "z": round(start + i * RING_SPACING_M, 1),
                    "radius": round(radius + rng.uniform(-RING_RADIUS_JITTER_M, RING_RADIUS_JITTER_M), 1)})
    return out


def _obstacle_end(length: float, approach_clear: float, rings: list[dict[str, Any]]) -> float:
    """Last z at which a wall or balloon may stand: before the ring run if there is one, else before the dive."""
    end = length - approach_clear
    if rings:
        end = min(end, rings[0]["z"] - RING_ZONE_BEFORE_M)
    return end


def _wall_row(z: float, gap_x: float, half_width: float, rng: random.Random) -> list[dict[str, Any]]:
    gap_half = rng.uniform(18, 28)
    height = round(rng.uniform(45, 110), 1)
    edge = half_width + WALL_OVERHANG_M
    row = []
    for side in (-1, 1):
        inner = gap_x + side * gap_half
        width = edge - side * inner
        row.append({"kind": "wall", "x": round(inner + side * width / 2, 1), "z": round(z, 1),
                    "width": round(width, 1), "height": height, "radius": 3.0})
    return row


def _walls(c: Campaign, d: int, length: float, half_width: float, rings: list[dict[str, Any]],
           rng: random.Random) -> list[dict[str, Any]]:
    """Rows of cliff with one gap each, spread evenly along the run-in."""
    if "wall" not in c.hazards:
        return []
    end = _obstacle_end(length, WALL_APPROACH_CLEAR_M, rings)
    span = end - OBSTACLE_START_M
    rows = min(curves.wall_count(d), int(span // WALL_MIN_ROW_SPACING_M))
    if rows <= 0:
        return []
    segment = span / rows
    out: list[dict[str, Any]] = []
    prev_z, gap_x = None, rng.uniform(-WALL_GAP_X_LIMIT_M, WALL_GAP_X_LIMIT_M)
    for i in range(rows):
        z = OBSTACLE_START_M + (i + rng.uniform(0.3, 0.7)) * segment
        if prev_z is not None:
            reach = WALL_GAP_SLOPE * (z - prev_z)
            gap_x = max(-WALL_GAP_X_LIMIT_M, min(WALL_GAP_X_LIMIT_M, gap_x + rng.uniform(-reach, reach)))
        out += _wall_row(z, gap_x, half_width, rng)
        prev_z = z
    return out


def _gap_spans(walls: list[dict[str, Any]]) -> list[tuple[float, float, float]]:
    """(z, left edge, right edge) of the gap in every wall row."""
    rows: dict[float, list[dict[str, Any]]] = {}
    for w in walls:
        rows.setdefault(w["z"], []).append(w)
    spans = []
    for z, row in sorted(rows.items()):
        left, right = sorted(row, key=lambda w: w["x"])[:2] if len(row) >= 2 else (row[0], row[0])
        spans.append((z, left["x"] + left["width"] / 2, right["x"] - right["width"] / 2))
    return spans


def _plugs_a_gap(x: float, z: float, gaps: list[tuple[float, float, float]]) -> bool:
    """True when a balloon at (x, z) would sit beside a wall row or in the lane leading through its gap."""
    for wall_z, lo, hi in gaps:
        distance = abs(z - wall_z)
        if distance < BALLOON_WALL_CLEAR_M:
            return True
        if distance < BALLOON_GAP_LANE_M and lo - BALLOON_GAP_MARGIN_M <= x <= hi + BALLOON_GAP_MARGIN_M:
            return True
    return False


def _clumps(x: float, z: float, balloons: list[dict[str, Any]]) -> bool:
    """True when a balloon at (x, z) would form a cluster with one already placed."""
    return any(abs(z - b["z"]) < BALLOON_CLUMP_Z_M and abs(x - b["x"]) < BALLOON_CLUMP_X_M for b in balloons)


def _balloons(c: Campaign, d: int, length: float, walls: list[dict[str, Any]], rings: list[dict[str, Any]],
              rng: random.Random) -> list[dict[str, Any]]:
    """Barrage balloons along the run-in, never beside a wall where they would plug its gap.

    Fairness wins over numbers: a balloon with no fair spot after a few tries is left out.
    """
    if "balloon" not in c.hazards:
        return []
    end = _obstacle_end(length, BALLOON_APPROACH_CLEAR_M, rings)
    if end <= OBSTACLE_START_M:
        return []
    gaps = _gap_spans(walls)
    out = []
    for _ in range(curves.balloon_count(d)):
        for _try in range(PLACEMENT_TRIES):
            x, z = round(rng.uniform(-45, 45), 1), round(rng.uniform(OBSTACLE_START_M, end), 1)
            if not _plugs_a_gap(x, z, gaps) and not _clumps(x, z, out):
                out.append({"kind": "balloon", "x": x, "z": z,
                            "height": round(rng.uniform(35, 95), 1)})
                break
    return out


def _fighters(c: Campaign, d: int, length: float, rng: random.Random) -> list[dict[str, Any]]:
    if "fighter" not in c.hazards:
        return []
    return [{"kind": "fighter", "x": round(rng.uniform(-30, 30), 1), "y": round(rng.uniform(30, 70), 1),
             "z": round(rng.uniform(600, length - 100), 1), "rate": round(rng.uniform(2.0, 3.5), 1),
             "speed": round(rng.uniform(60, 90), 1), "spread": round(curves.flak_spread(d) * 0.4, 1)}
            for _ in range(curves.fighter_count(d))]


def _searchlights(c: Campaign, d: int, length: float, rng: random.Random) -> list[dict[str, Any]]:
    if "searchlight" not in c.hazards:
        return []
    return [{"kind": "searchlight", "x": round(rng.uniform(-60, 60), 1), "z": round(rng.uniform(350, length - 80), 1),
             "range_x": round(rng.uniform(40, 80), 1), "rate": round(rng.uniform(0.4, 0.9), 2)}
            for _ in range(curves.searchlight_count(d))]


def _props(c: Campaign, length: float, rng: random.Random) -> list[dict[str, Any]]:
    theme = c.theme
    if not theme.props or theme.prop_density <= 0:
        return []
    out = []
    count = int(length / 100 * theme.prop_density)
    for _ in range(count):
        side = rng.choice((-1, 1))
        out.append({"kind": rng.choice(theme.props), "x": round(side * rng.uniform(70, 210), 1),
                    "z": round(rng.uniform(40, length + 150), 1), "scale": round(rng.uniform(0.8, 1.4), 2)})
    return out


def _weather(c: Campaign, index: int, rng: random.Random) -> dict[str, Any]:
    t = (index - 1) / 9.0
    wind = rng.uniform(*c.wind) * rng.choice((-1.0, 1.0))
    fog = c.fog[0] + (c.fog[1] - c.fog[0]) * t
    precip = c.precipitation
    if c.number == 1 and index == 6:
        fog, precip = 420.0, "sand"
    elif c.number == 1 and index != 6:
        precip = "none"
    return {"wind_x": round(wind, 1), "gust": round(abs(wind) * rng.uniform(0.2, 0.5), 1),
            "fog": round(fog, 0), "time_of_day": c.time_of_day, "precipitation": precip}


def generate_level(n: int) -> dict[str, Any]:
    """Build the dict for a regular (non-boss) level n in 1..100."""
    if not 1 <= n <= 100:
        raise ValueError(f"level {n} out of range")
    c = campaign_for_level(n)
    index = (n - 1) % 10 + 1
    rng = rng_for_level(n)
    length = curves.level_length(n)
    targets = _targets(c, n, index, length, rng)
    half_width = NARROW_HALF_WIDTH_M if c.number in NARROW_CAMPAIGNS else config.LEVEL_HALF_WIDTH_M
    rings = _rings(c, n, length, rng)
    walls = _walls(c, n, length, half_width, rings, rng)
    hazards = (_flak(c, n, length, rng) + _balloons(c, n, length, walls, rings, rng) + walls + rings
               + _fighters(c, n, length, rng) + _searchlights(c, n, length, rng))
    briefing = c.briefings[index - 1] if index <= len(c.briefings) else ""
    primary_kind = targets[0]["kind"]
    return {
        "id": n, "campaign": c.number, "index": index,
        "name": f"{c.title} {index}: {TARGET_LABELS.get(primary_kind, primary_kind)}",
        "length": length, "theme": c.theme.key, "weather": _weather(c, index, rng),
        "targets": targets, "hazards": hazards, "props": _props(c, length, rng),
        "par": curves.par_score(n, curves.target_count(n)), "briefing": briefing,
        "half_width": half_width,
        "min_warhead": 2 if any(t.get("armour", 0) >= 1 for t in targets if t.get("primary")) else 1,
    }
