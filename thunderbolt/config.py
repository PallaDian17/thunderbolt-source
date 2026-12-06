"""Global constants: screen, timing, physics and palette. Everything tunable lives here."""
from __future__ import annotations

from dataclasses import dataclass

# --- Window and timing ---------------------------------------------------------------
SCREEN_W = 1280
SCREEN_H = 720
TARGET_FPS = 60
FIXED_DT = 1.0 / 120.0
MAX_FRAME_DT = 0.1
WINDOW_TITLE = "THUNDERBOLT"

# --- Camera / projection ---------------------------------------------------------------
FOCAL_LENGTH_PX = 620.0          # pixels; larger = narrower field of view
HORIZON_Y = SCREEN_H * 0.42      # screen row of the horizon when the camera is level
CAMERA_BACK_M = 12.0             # metres behind the missile
CAMERA_UP_M = 4.0                # metres above the missile
CAMERA_LERP = 0.07               # per fixed step, 0..1: how quickly the view catches up with the missile
CAMERA_ROLL_FRACTION = 0.3       # how much of the missile's bank the camera shares
CAMERA_MIN_HEIGHT_M = 1.5        # the camera never goes below this, even in a ground-level pull-out
DRAW_DISTANCE_M = 650.0
NEAR_CLIP_M = 1.0
TERMINAL_RANGE_M = 300.0         # distance to target at which terminal phase starts
TERMINAL_TIME_SCALE = 0.8

# --- World ------------------------------------------------------------------------------
GRAVITY = 9.81
GROUND_Y = 0.0
MAX_ALTITUDE_M = 160.0
LEVEL_HALF_WIDTH_M = 220.0       # lateral bounds unless a level narrows them
RELEASE_ALTITUDE_M = 90.0
RELEASE_FALL_TIME_S = 1.2        # free fall before the motor lights
STEER_FUEL_BURN = 0.6            # extra burn fraction at full stick
BURNOUT_MIN_SPEED = 55.0

# --- Flight model (angles in degrees) -----------------------------------------------------
MAX_YAW_DEG = 38.0               # heading limit either side of the run-in, so the missile cannot turn back
MAX_CLIMB_DEG = 30.0
MAX_DIVE_DEG = 50.0
ANGULAR_RESPONSE = 9.0           # per second: how fast the turn rate follows the stick (fin inertia)
SPEED_RESPONSE_S = 0.9           # seconds for speed to settle under thrust
ENERGY_TRADE = 4.0               # arcade multiplier on gravity along the flight path (dive = speed)
IGNITION_SETTLE_S = 0.8          # after the motor lights the autopilot pulls out of the release drop
IGNITION_SETTLE_GAIN = 6.0       # per second
LEVEL_DETENT_DEG = 2.5           # hands off and nearly level: ease to exactly level
LEVEL_DETENT_GAIN = 3.0          # per second
EDGE_SOFT_M = 60.0               # outward heading is progressively limited this close to the corridor edge
CEILING_SOFT_M = 30.0            # climb angle is progressively limited this close to the ceiling
GLIDE_DRAG = 0.0008              # 1/m: speed lost to drag after burnout, per (m/s)^2
GLIDE_NOSE_DROP_DEG_S = 14.0     # how fast the nose falls to the glide slope at burnout
GLIDE_STICK_AUTHORITY = 0.7      # fraction of turn and pitch rate available while gliding
MAX_ROLL_DEG = 50.0              # bank at ROLL_FULL_RATE_DEG_S of turn
ROLL_FULL_RATE_DEG_S = 40.0
ROLL_RESPONSE = 6.0              # per second
AFTERBURNER_SPEED_MULT = 2.0
AFTERBURNER_BURN_MULT = 3.0
AFTERBURNER_DURATION_S = 3.0
CLOSE_CALL_RANGE_M = 2.5
EXPOSED_ALTITUDE_M = 100.0       # above this the missile stands out against the sky and flak aims better


@dataclass(frozen=True)
class MissileStats:
    """Effective stats after upgrades. Base values here are the un-upgraded missile."""
    speed: float = 120.0           # m/s cruise airspeed in level flight
    fuel: float = 16.0             # seconds of thrust at zero stick
    turn_rate: float = 24.0        # degrees per second of heading at full stick
    climb_rate: float = 20.0       # degrees per second of pitch at full stick
    wind_mult: float = 1.0         # 1.0 = full drift, lower is better
    glide_ratio: float = 4.0       # metres forward per metre of descent after burnout
    blast_radius: float = 18.0     # metres
    warhead: int = 1               # 1 HE, 2 SAP, 3 AP (armour tier it can defeat)
    damage: float = 100.0
    health: float = 100.0          # what it can take before it breaks up: every hit costs some
    afterburner: bool = False
    bomblets: int = 0              # sub-munitions thrown out round the main charge
    bomblet_spread: float = 1.0    # how wide they are thrown, as a multiple of the usual ring
    target_lock: bool = False
    terminal_bonus: float = 0.0    # extra seconds of slow-mo range as a fraction
    radar: bool = False


BASE_STATS = MissileStats()

# --- Scoring ------------------------------------------------------------------------------
SCORE_ACCURACY_MAX = 1000
SCORE_SECONDARY_HIT = 400
SCORE_PER_FUEL_SECOND = 10
SCORE_CLOSE_CALL = 50
SCORE_NO_STRIKE_PENALTY = -600
STAR_TWO_FRACTION = 0.60
STAR_THREE_FRACTION = 0.90
POINTS_PER_SCORE = 0.1
REPLAY_POINTS_FRACTION = 0.25     # share of a score that banks again when a level is replayed

# --- Palette (shared UI colours; campaign palettes live in data/campaigns.py) -------------
WHITE = (240, 236, 220)
BLACK = (12, 12, 14)
INK = (28, 30, 34)
PAPER = (222, 210, 176)
OLIVE = (96, 108, 66)
BRASS = (196, 160, 72)
RED = (190, 52, 40)
AMBER = (232, 160, 48)
GREEN_HUD = (120, 220, 130)
GREY = (120, 124, 130)
