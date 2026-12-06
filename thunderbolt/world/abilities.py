"""What a missile's ability does, and the state of it through a sortie. Pure functions, immutable state.

An ability is used with the action key. Most run for a few seconds (flares, brace, wings, sprint);
two are set once and stay set until the missile goes off (delay fuse, stick). Every effect is a
function the play scene asks at the point it matters, so a missile that never uses its ability
flies exactly as it did before there were any.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

from thunderbolt.config import MissileStats
from thunderbolt.data import abilities as data
from thunderbolt.data.abilities import Ability
from thunderbolt.data.upgrades import BEST_WARHEAD
from thunderbolt.world.missile import MissileState

SPRINT_SPEED_MULT = 1.35
SPRINT_STEER_MULT = 1.25
WINGS_GLIDE_MULT = 3.0
FUSE_DAMAGE_MULT = 1.5            # the whole charge goes off inside ...
FUSE_RADIUS_MULT = 0.6            # ... so less of it gets out


@dataclass(frozen=True)
class AbilityState:
    ability: Ability
    charges: int                  # uses left
    active_left: float = 0.0      # seconds the current use still has to run
    armed: bool = False           # set, for an ability with no running time
    fuel_spared: float = 0.0      # seconds of fuel the wings have put back so far this sortie

    @property
    def on(self) -> bool:
        return self.armed or self.active_left > 0.0

    @property
    def fraction_left(self) -> float:
        """How much of the current use is left, 1 down to 0; an armed ability stays at 1."""
        if self.armed:
            return 1.0
        return self.active_left / self.ability.duration_s if self.ability.duration_s > 0.0 else 0.0

    def doing(self, key: str) -> bool:
        return self.on and self.ability.key == key


def ready(ability: Ability) -> AbilityState:
    """The ability at release: every use still to come."""
    return AbilityState(ability, ability.charges)


def trigger(state: AbilityState) -> AbilityState:
    """The action key was pressed. Nothing is spent if it is already on or there are no uses left."""
    if state.on or state.charges <= 0:
        return state
    if state.ability.duration_s <= 0.0:
        return replace(state, charges=state.charges - 1, armed=True)
    return replace(state, charges=state.charges - 1, active_left=state.ability.duration_s)


def step(state: AbilityState, dt: float) -> AbilityState:
    if dt < 0.0:
        raise ValueError(f"time step must not be negative, got {dt}")
    if state.active_left <= 0.0:
        return state
    return replace(state, active_left=max(0.0, state.active_left - dt))


# --- flight ----------------------------------------------------------------------------------------
def flight_stats(state: AbilityState, stats: MissileStats) -> MissileStats:
    """What the missile flies on this step: faster and sharper in a sprint, a flatter glide with wings out."""
    if state.doing(data.SPRINT):
        return replace(stats, speed=stats.speed * SPRINT_SPEED_MULT, turn_rate=stats.turn_rate * SPRINT_STEER_MULT,
                       climb_rate=stats.climb_rate * SPRINT_STEER_MULT)
    if state.doing(data.WINGS):
        return replace(stats, glide_ratio=stats.glide_ratio * WINGS_GLIDE_MULT)
    return stats


def after_step(state: AbilityState, before: MissileState, after: MissileState) -> MissileState:
    """The missile after a step of flight, with what the ability changes about it.

    Wings out: the fuel the step burnt is put back, unless that step was the motor's last. A sprint
    shows as a long flame.
    """
    if state.doing(data.WINGS) and after.thrusting:
        return replace(after, fuel=before.fuel)
    if state.doing(data.SPRINT) and after.thrusting:
        return replace(after, afterburner_on=True)
    return after


def with_fuel_spared(state: AbilityState, seconds: float) -> AbilityState:
    """The ability after a step in which it put `seconds` of fuel back in the tank."""
    if seconds <= 0.0:
        return state
    return replace(state, fuel_spared=state.fuel_spared + seconds)


def scored_fuel(state: AbilityState, fuel: float) -> float:
    """The fuel the score pays for: what is in the tank less what the wings saved, so gliding is not paid twice."""
    return max(0.0, fuel - state.fuel_spared)


def decoying(state: AbilityState) -> bool:
    """True while flares are burning."""
    return state.doing(data.FLARES)


# --- damage ----------------------------------------------------------------------------------------
def absorbs(state: AbilityState, damage: float) -> bool:
    """Whether a braced missile shrugs this hit off: anything that only costs health, not a wall or a balloon."""
    return state.doing(data.BRACE) and math.isfinite(damage)


# --- the blast -------------------------------------------------------------------------------------
def blast_stats(state: AbilityState, stats: MissileStats, air_burst: bool) -> MissileStats:
    """What goes off: a delay fuse on a missile that reaches the ground bursts inside what it hits."""
    if air_burst or not state.doing(data.FUSE):
        return stats
    return replace(stats, warhead=min(BEST_WARHEAD, stats.warhead + 1), damage=stats.damage * FUSE_DAMAGE_MULT,
                   blast_radius=stats.blast_radius * FUSE_RADIUS_MULT)


def stick_heading(state: AbilityState, m: MissileState) -> float | None:
    """The heading to lay a row of bomblets along, in degrees, or None when they are to fall in a ring."""
    return m.yaw if state.doing(data.STICK) else None
