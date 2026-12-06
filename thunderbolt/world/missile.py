"""Missile flight model. Pure functions over an immutable MissileState.

The missile flies where its nose points. The stick commands a turn rate and a pitch rate, and both
angles stay where the pilot leaves them, as in an aircraft. Speed is an energy balance: thrust
against drag, with a dive gaining speed and a climb losing it. After burnout the nose drops to the
best glide slope the fins allow. Angles are in degrees; yaw is positive to the right, pitch is
positive nose-up, roll is negative with the right wing down.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

from thunderbolt import config
from thunderbolt.config import MissileStats

PHASE_FALLING = "falling"      # just released, motor not yet lit
PHASE_THRUST = "thrust"
PHASE_GLIDE = "glide"          # out of fuel
PHASE_GROUND = "ground"        # hit the ground; the scene decides what that means
STICK_DEADZONE = 0.05


@dataclass(frozen=True)
class StickInput:
    x: float = 0.0           # -1 left .. +1 right
    y: float = 0.0           # -1 dive .. +1 climb
    afterburner: bool = False
    detonate: bool = False

    @property
    def magnitude(self) -> float:
        return min(1.0, math.hypot(self.x, self.y))


@dataclass(frozen=True)
class MissileState:
    x: float
    y: float
    z: float
    speed: float = 0.0           # airspeed along the flight path, m/s
    yaw: float = 0.0
    pitch: float = 0.0
    roll: float = 0.0
    yaw_rate: float = 0.0        # degrees per second
    pitch_rate: float = 0.0
    fuel: float = 0.0
    phase: str = PHASE_FALLING
    fall_timer: float = config.RELEASE_FALL_TIME_S
    settle_left: float = 0.0     # seconds of post-ignition pull-out still to run
    afterburner_left: float = config.AFTERBURNER_DURATION_S
    afterburner_on: bool = False
    health: float = 0.0          # what is left of the casing: gone at zero
    time: float = 0.0
    hits_taken: int = 0

    @property
    def vx(self) -> float:
        return self.speed * math.cos(math.radians(self.pitch)) * math.sin(math.radians(self.yaw))

    @property
    def vy(self) -> float:
        return self.speed * math.sin(math.radians(self.pitch))

    @property
    def vz(self) -> float:
        return self.speed * math.cos(math.radians(self.pitch)) * math.cos(math.radians(self.yaw))

    @property
    def thrusting(self) -> bool:
        return self.phase == PHASE_THRUST

    @property
    def airborne(self) -> bool:
        return self.phase in (PHASE_FALLING, PHASE_THRUST, PHASE_GLIDE)


def release(x: float, z: float, stats: MissileStats,
            altitude: float = config.RELEASE_ALTITUDE_M) -> MissileState:
    """State at the moment the bomber lets go."""
    return MissileState(x=x, y=altitude, z=z, speed=stats.speed * 0.65, fuel=stats.fuel,
                        health=stats.health)


def with_attitude(state: MissileState, pitch: float | None = None, yaw: float | None = None) -> MissileState:
    """Copy of the state pointing along a new flight path, with no residual turn rate."""
    return replace(state, pitch=state.pitch if pitch is None else pitch,
                   yaw=state.yaw if yaw is None else yaw, pitch_rate=0.0, yaw_rate=0.0)


def _chase(current: float, target: float, dt: float, response: float) -> float:
    return current + (target - current) * min(1.0, response * dt)


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else hi if v > hi else v


def step(state: MissileState, stick: StickInput, stats: MissileStats, wind_x: float, dt: float,
         half_width: float = config.LEVEL_HALF_WIDTH_M) -> MissileState:
    """Advance the missile by dt seconds. Returns a new state; never mutates."""
    if state.phase == PHASE_GROUND:
        return state
    if state.phase == PHASE_FALLING:
        return _step_falling(state, stats, wind_x, dt, half_width)
    if state.phase == PHASE_THRUST:
        return _step_thrust(state, stick, stats, wind_x, dt, half_width)
    return _step_glide(state, stick, stats, wind_x, dt, half_width)


# --- attitude ------------------------------------------------------------------------------
def _steer_axis(angle: float, rate: float, command: float, lo: float, hi: float,
                dt: float) -> tuple[float, float]:
    """Integrate one steering axis. The rate lags the command; hitting a limit stops the rate."""
    rate = _chase(rate, command, dt, config.ANGULAR_RESPONSE)
    angle = angle + rate * dt
    if angle <= lo:
        return lo, max(0.0, rate)
    if angle >= hi:
        return hi, min(0.0, rate)
    return angle, rate


def _yaw_limits(x: float, half_width: float) -> tuple[float, float]:
    """Heading limits. Near a corridor edge the outward limit shrinks to zero, turning the missile back."""
    right_room = _clamp((half_width - x) / config.EDGE_SOFT_M, 0.0, 1.0)
    left_room = _clamp((half_width + x) / config.EDGE_SOFT_M, 0.0, 1.0)
    return -config.MAX_YAW_DEG * left_room, config.MAX_YAW_DEG * right_room


def _climb_limit(y: float) -> float:
    room = _clamp((config.MAX_ALTITUDE_M - y) / config.CEILING_SOFT_M, 0.0, 1.0)
    return config.MAX_CLIMB_DEG * room


def _pitch_command(state: MissileState, stick: StickInput, stats: MissileStats) -> float:
    """Pitch rate asked for: the pilot's, or the autopilot's gentle return to level when hands are off."""
    if abs(stick.y) > STICK_DEADZONE:
        return stick.y * stats.climb_rate
    if state.settle_left > 0:
        return _clamp(-state.pitch * config.IGNITION_SETTLE_GAIN, -stats.climb_rate, stats.climb_rate)
    if abs(state.pitch) < config.LEVEL_DETENT_DEG:
        return -state.pitch * config.LEVEL_DETENT_GAIN
    return 0.0


def _roll_toward(state: MissileState, yaw_rate: float, dt: float) -> float:
    target = -config.MAX_ROLL_DEG * _clamp(yaw_rate / config.ROLL_FULL_RATE_DEG_S, -1.0, 1.0)
    return _chase(state.roll, target, dt, config.ROLL_RESPONSE)


# --- phases --------------------------------------------------------------------------------
def _step_falling(state: MissileState, stats: MissileStats, wind_x: float, dt: float,
                  half_width: float) -> MissileState:
    """Ballistic drop: forward speed carries on, gravity adds sink, and the nose follows the path."""
    vy = state.vy - config.GRAVITY * dt
    forward = state.speed * math.cos(math.radians(state.pitch))
    timer = state.fall_timer - dt
    lit = timer <= 0
    moved = replace(state, speed=math.hypot(forward, vy), pitch=math.degrees(math.atan2(vy, forward)),
                    fall_timer=max(0.0, timer), phase=PHASE_THRUST if lit else PHASE_FALLING,
                    settle_left=config.IGNITION_SETTLE_S if lit else 0.0)
    return _integrate(moved, wind_x, stats, dt, half_width)


def _thrust_speed(state: MissileState, stats: MissileStats, afterburner: bool, dt: float) -> float:
    """Thrust against quadratic drag, plus gravity along the path. Settles at cruise in level flight."""
    cruise = max(1.0, stats.speed)
    target = cruise * (config.AFTERBURNER_SPEED_MULT if afterburner else 1.0)
    drag_k = 1.0 / (2.0 * config.SPEED_RESPONSE_S * cruise)
    gravity = config.GRAVITY * config.ENERGY_TRADE * math.sin(math.radians(state.pitch))
    accel = drag_k * (target * target - state.speed * state.speed) - gravity
    return max(config.BURNOUT_MIN_SPEED, state.speed + accel * dt)


def _step_thrust(state: MissileState, stick: StickInput, stats: MissileStats, wind_x: float,
                 dt: float, half_width: float) -> MissileState:
    ab_on = bool(stats.afterburner and stick.afterburner and state.afterburner_left > 0)
    ab_left = max(0.0, state.afterburner_left - dt) if ab_on else state.afterburner_left
    yaw_lo, yaw_hi = _yaw_limits(state.x, half_width)
    yaw, yaw_rate = _steer_axis(state.yaw, state.yaw_rate, stick.x * stats.turn_rate, yaw_lo, yaw_hi, dt)
    pitch, pitch_rate = _steer_axis(state.pitch, state.pitch_rate, _pitch_command(state, stick, stats),
                                    -config.MAX_DIVE_DEG, _climb_limit(state.y), dt)
    burn = (1.0 + config.STEER_FUEL_BURN * stick.magnitude) * (config.AFTERBURNER_BURN_MULT if ab_on else 1.0)
    fuel = max(0.0, state.fuel - burn * dt)
    piloted = abs(stick.y) > STICK_DEADZONE
    moved = replace(state, speed=_thrust_speed(state, stats, ab_on, dt), yaw=yaw, yaw_rate=yaw_rate,
                    pitch=pitch, pitch_rate=pitch_rate, roll=_roll_toward(state, yaw_rate, dt), fuel=fuel,
                    phase=PHASE_GLIDE if fuel <= 0 else PHASE_THRUST, afterburner_left=ab_left,
                    afterburner_on=ab_on, settle_left=0.0 if piloted else max(0.0, state.settle_left - dt))
    return _integrate(moved, wind_x, stats, dt, half_width)


def best_glide_pitch(stats: MissileStats) -> float:
    """Shallowest flight path the fins can hold without thrust, in degrees (negative)."""
    return max(-config.MAX_DIVE_DEG, -math.degrees(math.atan2(1.0, max(0.5, stats.glide_ratio))))


def _step_glide(state: MissileState, stick: StickInput, stats: MissileStats, wind_x: float,
                dt: float, half_width: float) -> MissileState:
    authority = config.GLIDE_STICK_AUTHORITY
    gravity = config.GRAVITY * config.ENERGY_TRADE * math.sin(math.radians(state.pitch))
    accel = -config.GLIDE_DRAG * state.speed * state.speed - gravity
    speed = max(config.BURNOUT_MIN_SPEED, state.speed + accel * dt)
    best = best_glide_pitch(stats)
    ceiling = max(best, state.pitch - config.GLIDE_NOSE_DROP_DEG_S * dt)   # the nose falls to the slope
    yaw_lo, yaw_hi = _yaw_limits(state.x, half_width)
    yaw, yaw_rate = _steer_axis(state.yaw, state.yaw_rate, stick.x * stats.turn_rate * authority,
                                yaw_lo, yaw_hi, dt)
    pitch, pitch_rate = _steer_axis(state.pitch, state.pitch_rate, stick.y * stats.climb_rate * authority,
                                    -config.MAX_DIVE_DEG, ceiling, dt)
    moved = replace(state, speed=speed, yaw=yaw, yaw_rate=yaw_rate, pitch=pitch, pitch_rate=pitch_rate,
                    roll=_roll_toward(state, yaw_rate, dt), afterburner_on=False, settle_left=0.0)
    return _integrate(moved, wind_x, stats, dt, half_width)


def _integrate(state: MissileState, wind_x: float, stats: MissileStats, dt: float,
               half_width: float) -> MissileState:
    """Move along the velocity for dt, then apply the corridor, the ground and the ceiling."""
    x = _clamp(state.x + (state.vx + wind_x * stats.wind_mult) * dt, -half_width, half_width)
    y = state.y + state.vy * dt
    z = state.z + state.vz * dt
    if y <= config.GROUND_Y:
        return replace(state, x=x, y=config.GROUND_Y, z=z, phase=PHASE_GROUND, time=state.time + dt)
    return replace(state, x=x, y=min(y, config.MAX_ALTITUDE_M), z=z, time=state.time + dt)


# --- queries -------------------------------------------------------------------------------
def take_hit(state: MissileState, damage: float) -> tuple[MissileState, bool]:
    """Take `damage` off the missile's health. Returns (new_state, destroyed)."""
    if damage < 0:
        raise ValueError(f"damage must not be negative, got {damage}")
    health = max(0.0, state.health - damage)
    return replace(state, health=health, hits_taken=state.hits_taken + 1), health <= 0.0


def estimated_range(state: MissileState, stats: MissileStats) -> float:
    """Rough forward distance still reachable: thrust range plus glide from current altitude."""
    thrust = state.fuel * stats.speed if state.phase in (PHASE_THRUST, PHASE_FALLING) else 0.0
    glide = max(0.0, state.y) * stats.glide_ratio
    return thrust + glide


def predicted_impact(state: MissileState, wind_x: float, stats: MissileStats) -> tuple[float, float] | None:
    """Ground point (x, z) where the missile lands if it holds its heading and dive angle.
    None while it is not descending."""
    vy = state.vy
    if vy >= -0.05 or state.speed <= 0:
        return None
    t = state.y / -vy
    return (state.x + (state.vx + wind_x * stats.wind_mult) * t, state.z + state.vz * t)
