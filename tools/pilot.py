"""A bot pilot with human-like limits, used to play-test levels headlessly.

It sees the world a reaction time late, decides a few times a second, and can only press keys
(left, right, up, down): the same on/off inputs a keyboard player has. It is deliberately not an
optimal controller. If this pilot cannot finish a level, a person will struggle too.
"""
from __future__ import annotations

import math
import random
from collections import deque
from dataclasses import dataclass

from thunderbolt import config
from thunderbolt.config import MissileStats
from thunderbolt.world import missile as ms
from thunderbolt.world import threats as th
from thunderbolt.world.level import HazardSpec, Level
from thunderbolt.world.targets import Target, predicted_position, primary_target

REACTION_S = 0.12             # the pilot acts on what it saw this long ago
DECISION_S = 1.0 / 30.0       # how often it reconsiders its keys
RATE_LEAD_S = 0.28            # it expects a turn to carry on this long after letting go
ATTACK_ANGLE_DEG = 16.0       # start the dive when the target is this far below the horizon
PITCH_OVER_S = 0.55           # time lost getting the nose down: the dive is started this much early
CRUISE_LOOKAHEAD_M = 300.0
MAX_CRUISE_PITCH_DEG = 12.0
RUN_IN_M = 700.0              # this close to the target it stops climbing back to cruise height
STEER_TOLERANCE_M = 1.5
MIN_DEADBAND_DEG = 0.3
BALLOON_CLEARANCE_M = 15.0
BALLOON_BAG_TOP_M = 20.0      # safe height above the tether top
WALL_CLEARANCE_M = 12.0
RING_NEAR_WALL_M = 300.0
RING_GAP_MARGIN_M = 12.0          # stay this far inside a wall gap's edges
PERCEPTION_NOISE = 0.015      # fraction of the range by which it misjudges an offset
AVOID_LOOKAHEAD_S = 3.5
GATE_PASSED_M = 2.0
COMMIT_S = 0.3                # a gate this close is flown as lined up: no more corrections for it
WEAVE_OFFSET_M = 12.0          # under fire it swings its aim point this far either side
WEAVE_PERIOD_S = 1.6
WEAVE_KEEP_CLEAR_M = 220.0     # no weaving this close to a gate that needs precision
DODGE_UNDER_S = th.BREAK_CUE_S # it breaks when the HUD tells a person to: the rocket this many seconds out
DEAD_AHEAD_M = 1.0             # a rocket this nearly in line is dodged towards the middle of the corridor
DODGE_SAFE_MISS_M = 12.0       # once the rocket is set to miss by this much it stops throwing the missile about
DODGE_GATE_NEAR_M = 500.0      # with a gap or ring this close ahead it dodges so as to keep its line
DODGE_BALLOON_AHEAD_M = 400.0  # a balloon this close ahead ...
DODGE_BALLOON_ASIDE_M = 45.0   # ... and this near to one side closes that side to a break
DODGE_CEILING_MARGIN_M = 30.0  # too near the ceiling to dodge upwards


@dataclass(frozen=True)
class Keys:
    left: bool = False
    right: bool = False
    up: bool = False
    down: bool = False


@dataclass(frozen=True)
class Gate:
    """A point the flight path should pass through. None means that axis is free."""
    z: float
    x: float | None
    y: float | None
    kind: str


@dataclass(frozen=True)
class Observation:
    time: float
    missile: ms.MissileState
    targets: tuple[Target, ...]
    wind_x: float
    flak_active: bool = False
    rockets: tuple[th.Rocket, ...] = ()


def _gap_aim(rings: list[Gate], z: float, gap_left: float, gap_right: float) -> float:
    """Where to cross a wall gap: its middle, or as near the neighbouring ring's line as the gap allows."""
    middle = (gap_left + gap_right) / 2
    near = [r for r in rings if abs(r.z - z) <= RING_NEAR_WALL_M and r.x is not None]
    if not near or gap_right - gap_left <= 2 * RING_GAP_MARGIN_M:
        return middle
    ring = min(near, key=lambda r: abs(r.z - z))
    return max(gap_left + RING_GAP_MARGIN_M, min(gap_right - RING_GAP_MARGIN_M, ring.x))


def _wall_gates(walls: list[HazardSpec], cruise_alt: float, rings: list[Gate]) -> list[Gate]:
    """Each row of walls becomes one gate: over the top when it is low enough, else through the gap."""
    rows: dict[float, list[HazardSpec]] = {}
    for w in walls:
        rows.setdefault(round(w.z, 1), []).append(w)
    gates: list[Gate] = []
    for z, row in sorted(rows.items()):
        tallest = max(w.height for w in row)
        row = sorted(row, key=lambda w: w.x)
        if tallest + WALL_CLEARANCE_M <= cruise_alt or len(row) != 2:
            gates.append(Gate(z, None, tallest + WALL_CLEARANCE_M, "over"))
            continue
        gap_left = row[0].x + row[0].width / 2
        gap_right = row[1].x - row[1].width / 2
        gates.append(Gate(z, _gap_aim(rings, z, gap_left, gap_right), None, "gap"))
    return gates


def plan_gates(level: Level, cruise_alt: float) -> tuple[Gate, ...]:
    """The fixed route for a level: every ring, and every wall row (over it, or through its gap)."""
    rings = [Gate(h.z, h.x, h.y, "ring") for h in level.hazards if h.kind == "ring"]
    walls = [h for h in level.hazards if h.kind == "wall"]
    return tuple(sorted(rings + _wall_gates(walls, cruise_alt, rings), key=lambda g: g.z))


class Pilot:
    def __init__(self, level: Level, stats: MissileStats, rng: random.Random) -> None:
        self.level = level
        self.stats = stats
        self.rng = rng
        self.cruise_alt = level.spawn_alt - 8.0
        self.gates = plan_gates(level, self.cruise_alt)
        self.balloons = tuple(h for h in level.hazards if h.kind == "balloon")
        self._seen: deque[Observation] = deque()
        self._keys = Keys()
        self._next_decision = 0.0
        self.attacking = False
        self._break = (0, 0)          # which way it is breaking away from a rocket: (sideways, up or down)
        self.pushing = False          # True while it is actually holding the stick over for that break

    @property
    def breaking(self) -> bool:
        """True while it is holding a break away from a rocket."""
        return self._break != (0, 0)

    def observe(self, obs: Observation) -> Keys:
        """Feed the current world state; returns the keys held right now."""
        self._seen.append(obs)
        while len(self._seen) > 1 and self._seen[1].time <= obs.time - REACTION_S:
            self._seen.popleft()
        if obs.time >= self._next_decision:
            self._next_decision = obs.time + DECISION_S
            self._keys = self._decide(self._seen[0])
        return self._keys

    # --- route -------------------------------------------------------------------------------
    def _target_gate(self, obs: Observation) -> Gate:
        m = obs.missile
        primary = primary_target(obs.targets)
        eta = max(0.0, (primary.z - m.z) / max(30.0, m.vz))
        tx, tz = predicted_position(primary, eta)
        return Gate(tz, tx, 0.0, "target")

    def _route(self, obs: Observation) -> tuple[Gate, ...]:
        """Every gate still ahead, ending with the target."""
        m = obs.missile
        target = self._target_gate(obs)
        return tuple(g for g in self.gates if m.z + self._commit_m(m) < g.z < target.z) + (target,)

    def _next_gate(self, obs: Observation) -> Gate:
        gate = self._route(obs)[0]
        return self._avoid_balloon(obs.missile, gate) or self._weave(obs, gate)

    @staticmethod
    def _commit_m(m: ms.MissileState) -> float:
        return max(GATE_PASSED_M, m.vz * COMMIT_S)

    def _weave(self, obs: Observation, gate: Gate) -> Gate:
        """Under flak, swing the aim point from side to side so shells burst where the missile is not."""
        distance = gate.z - obs.missile.z
        if not obs.flak_active or gate.x is None or self.attacking or distance < WEAVE_KEEP_CLEAR_M:
            return gate
        side = 1.0 if math.sin(2.0 * math.pi * obs.time / WEAVE_PERIOD_S) >= 0 else -1.0
        return Gate(gate.z, gate.x + side * WEAVE_OFFSET_M, gate.y, gate.kind)

    def _balloon_in_way(self, m: ms.MissileState, gate: Gate) -> tuple[object, int] | None:
        """The first balloon on the way to the gate, and the side of it to pass on (-1 left, +1 right)."""
        reach = max(1.0, m.vz) * AVOID_LOOKAHEAD_S
        span = max(1.0, gate.z - m.z)
        aim_x = m.x if gate.x is None else gate.x
        for b in sorted(self.balloons, key=lambda h: h.z):
            if not (m.z + self._commit_m(m) < b.z < min(gate.z, m.z + reach)):
                continue
            t = (b.z - m.z) / max(1.0, m.vz)
            if m.y + m.vy * t > b.height + BALLOON_BAG_TOP_M:
                continue
            line_x = m.x + (aim_x - m.x) * (b.z - m.z) / span
            if abs(line_x - b.x) < BALLOON_CLEARANCE_M:
                return b, (1 if line_x >= b.x else -1)
        return None

    def _avoid_balloon(self, m: ms.MissileState, gate: Gate) -> Gate | None:
        """If a balloon sits on the way to the gate, aim beside it first."""
        in_way = self._balloon_in_way(m, gate)
        if in_way is None:
            return None
        balloon, side = in_way
        return Gate(balloon.z, balloon.x + side * (BALLOON_CLEARANCE_M + 3.0), None, "balloon")

    @staticmethod
    def _miss_distance(r: th.Rocket, m: ms.MissileState) -> float:
        """How close the rocket will pass if it and the missile both fly straight on from here."""
        px, py, pz = r.x - m.x, r.y - m.y, r.z - m.z
        vx, vy, vz = r.vx - m.vx, r.vy - m.vy, r.vz - m.vz
        t = max(0.0, -(px * vx + py * vy + pz * vz) / max(1e-6, vx * vx + vy * vy + vz * vz))
        return math.sqrt((px + vx * t) ** 2 + (py + vy * t) ** 2 + (pz + vz * t) ** 2)

    def _balloon_on(self, side: int, m: ms.MissileState, gate: Gate) -> bool:
        """True if a break to that side would carry the missile towards a balloon close ahead.

        That is a balloon on that side of it, or the balloon it is already steering round the other way:
        a person going left round a balloon does not jink right into it.
        """
        in_way = self._balloon_in_way(m, gate)
        if in_way is not None and side == -in_way[1]:
            return True
        return any(0.0 < b.z - m.z < DODGE_BALLOON_AHEAD_M and 0.0 < (b.x - m.x) * side < DODGE_BALLOON_ASIDE_M
                   and m.y < b.height + BALLOON_BAG_TOP_M for b in self.balloons)

    @staticmethod
    def _vertical_break(m: ms.MissileState) -> tuple[int, int]:
        return (0, -1 if m.y > config.MAX_ALTITUDE_M - DODGE_CEILING_MARGIN_M else 1)

    @staticmethod
    def _towards_ring(ring: Gate, m: ms.MissileState) -> tuple[int, int]:
        """The way the missile has to go anyway to pass through the middle of the ring."""
        across, up = ring.x - m.x, ring.y - m.y
        return ((1 if across > 0 else -1), 0) if abs(across) > abs(up) else (0, 1 if up > 0 else -1)

    def _break_direction(self, r: th.Rocket, m: ms.MissileState, route: tuple[Gate, ...]) -> tuple[int, int]:
        """Which way to break: one that dodges the rocket without throwing away the line or meeting a balloon."""
        gate = next((g for g in route if g.kind in ("gap", "ring") and g.z - m.z < DODGE_GATE_NEAR_M), None)
        if gate is not None:
            return self._towards_ring(gate, m) if gate.kind == "ring" else self._vertical_break(m)
        aside = r.x - m.x
        towards_middle = -1 if m.x > 0 else 1
        away = towards_middle if abs(aside) < DEAD_AHEAD_M else (-1 if aside > 0 else 1)
        side = next((s for s in (away, -away) if not self._balloon_on(s, m, route[0])), 0)
        return (side, 0) if side else self._vertical_break(m)

    def _dodge(self, obs: Observation, route: tuple[Gate, ...]) -> tuple[int, int]:
        """Stick to hold to break away from a rocket about to arrive; (0, 0) when there is nothing to dodge."""
        m = obs.missile
        closing = [r for r in obs.rockets if th.time_to_reach(r, m) < DODGE_UNDER_S]
        self.pushing = False
        if not closing or self.attacking:
            self._break = (0, 0)
            return self._break
        nearest = min(closing, key=lambda r: th.time_to_reach(r, m))
        if self._break == (0, 0):
            self._break = self._break_direction(nearest, m, route)
        self.pushing = self._miss_distance(nearest, m) < DODGE_SAFE_MISS_M
        return self._break if self.pushing else (0, 0)

    # --- steering ----------------------------------------------------------------------------
    def _misjudge(self, offset: float, distance: float) -> float:
        return offset + self.rng.gauss(0.0, PERCEPTION_NOISE * distance + 0.3)

    def _axis(self, error_m: float, distance: float, rate: float) -> int:
        """-1, 0 or +1: which way to push to remove an offset `error_m` at `distance` ahead."""
        wanted = math.degrees(math.atan2(self._misjudge(error_m, distance), distance)) - rate * RATE_LEAD_S
        deadband = max(MIN_DEADBAND_DEG, math.degrees(math.atan2(STEER_TOLERANCE_M, distance)))
        return 0 if abs(wanted) < deadband else (1 if wanted > 0 else -1)

    def _steer_x(self, obs: Observation, gate: Gate) -> int:
        m = obs.missile
        if gate.x is None:
            return 0
        distance = max(5.0, gate.z - m.z)
        drift = obs.wind_x * self.stats.wind_mult
        pass_x = m.x + (m.vx + drift) * distance / max(1.0, m.vz)
        return self._axis(gate.x - pass_x, distance, m.yaw_rate)

    def _steer_y(self, obs: Observation, gate: Gate) -> int:
        m = obs.missile
        distance = max(5.0, gate.z - m.z)
        if gate.kind == "target":
            depression = math.degrees(math.atan2(m.y, max(5.0, distance - m.speed * PITCH_OVER_S)))
            self.attacking = self.attacking or depression >= ATTACK_ANGLE_DEG or m.phase == ms.PHASE_GLIDE
            if not self.attacking:
                return self._hold_altitude(m, m.y if distance < RUN_IN_M else self.cruise_alt)
        pass_y = m.y + m.vy * distance / max(1.0, m.vz)
        if gate.kind == "over" and min(m.y, pass_y) >= gate.y:
            return self._hold_altitude(m)
        return self._axis(gate.y - pass_y, distance, m.pitch_rate)

    def _hold_altitude(self, m: ms.MissileState, altitude: float | None = None) -> int:
        altitude = self.cruise_alt if altitude is None else altitude
        wanted = math.degrees(math.atan2(altitude - m.y, CRUISE_LOOKAHEAD_M))
        wanted = max(-MAX_CRUISE_PITCH_DEG, min(MAX_CRUISE_PITCH_DEG, wanted))
        error = wanted - (m.pitch + m.pitch_rate * RATE_LEAD_S)
        return 0 if abs(error) < 0.8 else (1 if error > 0 else -1)

    def _decide(self, obs: Observation) -> Keys:
        if obs.missile.phase == ms.PHASE_FALLING:
            return Keys()
        route = self._route(obs)
        first = self._next_gate(obs)
        x_gate = first if first.x is not None else next(g for g in route if g.x is not None)
        y_gate = first if first.y is not None else next(g for g in route if g.y is not None)
        x, y = self._steer_x(obs, x_gate), self._steer_y(obs, y_gate)
        break_x, break_y = self._dodge(obs, route)
        x, y = break_x or x, break_y or y
        return Keys(left=x < 0, right=x > 0, up=y > 0, down=y < 0)


__all__ = ["Gate", "Keys", "Observation", "Pilot", "plan_gates"]
