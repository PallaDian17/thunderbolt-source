import math

import pytest

from thunderbolt import config
from thunderbolt.render import camera3d as c3
from thunderbolt.render import camera
from thunderbolt.render.camera import follow, initial_camera
from thunderbolt.render.projector import CameraPose
from thunderbolt.world.missile import PHASE_THRUST, MissileState


def missile(**over):
    base = dict(x=0.0, y=80.0, z=500.0, speed=120.0, fuel=10.0, phase=PHASE_THRUST)
    base.update(over)
    return MissileState(**base)


def settle(cam, m, steps=600):
    for _ in range(steps):
        cam = follow(cam, m)
    return cam


def test_camera_sits_behind_and_above_a_level_missile():
    m = missile()

    cam = settle(initial_camera(m.x, m.y, m.z), m)

    assert cam.x == pytest.approx(0.0, abs=1e-6)
    assert cam.y == pytest.approx(m.y + config.CAMERA_UP_M, abs=1e-3)
    assert cam.z == pytest.approx(m.z - config.CAMERA_BACK_M, abs=1e-3)


def test_camera_turns_to_look_along_the_missile_heading():
    m = missile(yaw=25.0)

    cam = settle(initial_camera(m.x, m.y, m.z), m)

    assert cam.yaw == pytest.approx(25.0, abs=0.01)
    assert cam.x < m.x                       # behind a missile heading right means to its left
    vp = c3.view_projection(cam)
    seen = c3.project_point(vp, m.x, m.y, m.z)
    assert seen is not None and seen[0] == pytest.approx(config.SCREEN_W / 2, abs=1.0)


def test_camera_looks_down_the_dive_so_the_aim_point_stays_on_the_boresight():
    m = missile(pitch=-35.0)
    cam = settle(initial_camera(m.x, m.y, m.z), m)
    vp = c3.view_projection(cam)
    t = 3.0
    ahead = (m.x + m.vx * t, m.y + m.vy * t, m.z + m.vz * t)

    seen_missile = c3.project_point(vp, m.x, m.y, m.z)
    seen_ahead = c3.project_point(vp, *ahead)

    assert cam.pitch == pytest.approx(-35.0, abs=0.01)
    assert seen_missile is not None and seen_ahead is not None
    assert seen_ahead[0] == pytest.approx(config.SCREEN_W / 2, abs=1.0)
    assert seen_ahead[1] < seen_missile[1]   # the path ahead shows above the missile, never hidden by it


def test_camera_follows_a_turn_with_lag_not_instantly():
    m = missile(yaw=20.0)

    one_step = follow(initial_camera(m.x, m.y, m.z), m)

    assert 0.0 < one_step.yaw < 5.0


def test_camera_banks_with_the_missile_roll_but_less():
    m = missile(roll=-40.0)

    cam = settle(initial_camera(m.x, m.y, m.z), m)

    assert 0.0 < cam.bank < 40.0


def test_camera_never_goes_underground():
    m = missile(y=0.5, pitch=20.0)

    cam = settle(initial_camera(m.x, m.y, m.z), m)

    assert cam.y >= config.CAMERA_MIN_HEIGHT_M


def test_camera_for_the_2d_renderer_never_rotates_and_stays_straight_behind():
    m = missile(yaw=25.0, pitch=-30.0)

    cam = initial_camera(m.x, m.y, m.z)
    for _ in range(600):
        cam = follow(cam, m, turns=False)

    assert cam.yaw == pytest.approx(0.0, abs=1e-6) and cam.pitch == pytest.approx(0.0, abs=1e-6)
    assert cam.x == pytest.approx(m.x, abs=1e-3)
    assert cam.z == pytest.approx(m.z - config.CAMERA_BACK_M, abs=1e-3)


# --- watching the blast ------------------------------------------------------------------
BLAST = (30.0, 0.0, 900.0)
BLAST_RADIUS_M = 20.0
STEP_S = 1.0 / 120.0


def _at_impact() -> CameraPose:
    """Where the chase camera is when the missile hits: a few metres behind the blast, heading 10 degrees right."""
    return CameraPose(x=BLAST[0] - 2.0, y=6.0, z=BLAST[2] - 11.0, bank=8.0, yaw=10.0, pitch=-20.0)


def _watch(seconds: float, cam: CameraPose | None = None, turns: bool = True) -> CameraPose:
    cam = _at_impact() if cam is None else cam
    for _ in range(round(seconds / STEP_S)):
        cam = camera.watch_blast(cam, BLAST, BLAST_RADIUS_M, STEP_S, turns=turns)
    return cam


def _distance(cam: CameraPose) -> float:
    return math.dist((cam.x, cam.y, cam.z), BLAST)


def test_the_camera_backs_out_of_the_blast_to_watch_it():
    # Arrange / Act
    cam = _watch(1.0)

    # Assert: at impact it was inside the fireball
    assert _distance(_at_impact()) < BLAST_RADIUS_M
    assert _distance(cam) > BLAST_RADIUS_M * 2.5


def test_the_camera_ends_above_the_blast_looking_down_at_it():
    # Arrange / Act
    cam = _watch(2.0)

    # Assert
    assert cam.y > BLAST[1] + BLAST_RADIUS_M * 0.5
    assert -45.0 < cam.pitch < -5.0
    assert abs(cam.bank) < 0.5


def test_the_camera_pulls_back_smoothly_not_in_one_jump():
    # Arrange
    start = _at_impact()

    # Act
    first = camera.watch_blast(start, BLAST, BLAST_RADIUS_M, STEP_S)

    # Assert
    travelled = math.dist((first.x, first.y, first.z), (start.x, start.y, start.z))
    assert 0.0 < travelled < _distance(_watch(2.0)) * 0.1


def test_the_camera_settles_at_its_vantage_point():
    # Arrange / Act
    settled, later = _watch(3.0), _watch(4.0)

    # Assert
    assert math.dist((settled.x, settled.y, settled.z), (later.x, later.y, later.z)) < 1.0


def test_the_camera_keeps_its_heading_while_it_backs_away():
    # Arrange / Act
    cam = _watch(1.5)

    # Assert: it retreats along the way the missile came, so the blast stays ahead of it
    assert cam.yaw == pytest.approx(10.0)
    assert cam.z < BLAST[2] and cam.x < BLAST[0]


def test_a_bigger_blast_is_watched_from_further_away():
    # Arrange
    small, big = _at_impact(), _at_impact()

    # Act
    for _ in range(360):
        small = camera.watch_blast(small, BLAST, 12.0, STEP_S)
        big = camera.watch_blast(big, BLAST, 40.0, STEP_S)

    # Assert
    assert _distance(big) > _distance(small) + 20.0


def test_the_2d_renderer_backs_straight_out_without_turning_its_view():
    # Arrange
    start = CameraPose(x=BLAST[0], y=6.0, z=BLAST[2] - 11.0)

    # Act
    cam = _watch(2.0, cam=start, turns=False)

    # Assert: that renderer cannot rotate its view
    assert cam.yaw == 0.0 and cam.pitch == 0.0
    assert cam.z < BLAST[2] - BLAST_RADIUS_M * 2


def test_an_air_burst_is_watched_from_its_own_height():
    # Arrange
    burst = (0.0, 120.0, 500.0)
    cam = CameraPose(x=0.0, y=124.0, z=488.0)

    # Act
    for _ in range(360):
        cam = camera.watch_blast(cam, burst, BLAST_RADIUS_M, STEP_S)

    # Assert: above the burst by the usual vantage height, not on the ground and not far overhead
    above = max(camera.BLAST_VIEW_UP_MIN_M, BLAST_RADIUS_M * camera.BLAST_VIEW_UP_RADII)
    assert cam.y == pytest.approx(burst[1] + above, abs=0.5)


def test_watching_a_blast_needs_a_real_radius_and_time_step():
    # Arrange / Act / Assert
    with pytest.raises(ValueError, match="radius"):
        camera.watch_blast(_at_impact(), BLAST, 0.0, STEP_S)
    with pytest.raises(ValueError, match="time step"):
        camera.watch_blast(_at_impact(), BLAST, BLAST_RADIUS_M, -1.0)
