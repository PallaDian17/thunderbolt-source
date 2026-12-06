"""The drop: a bomber that looks like one, the missile hung on its rack, and a camera that shows it letting go."""
from __future__ import annotations

import math

import numpy as np
import pytest

from thunderbolt import config
from thunderbolt.data.missiles import MISSILES
from thunderbolt.render import camera, models_bomber as mb
from thunderbolt.render.models import MODEL_KEYS, build_model
from thunderbolt.render.projector import CameraPose
from thunderbolt.scenes import play_view, release
from thunderbolt.scenes.play import PHASE_FLIGHT, PlayScene
from thunderbolt.world import missile as ms

DT = config.FIXED_DT


def _span(mesh, axis: int, where=lambda v: True) -> float:
    values = [v[axis] for v in mesh.vertices if where(v)]
    return max(values) - min(values)


def _back_of(body, z: float) -> float:
    """How high the top of a missile's body is at a station z along it (its upward faces that cross z)."""
    tops = [max(body.vertices[i][1] for i in face.indices) for face, normal in zip(body.faces, body.normals)
            if normal[1] > 0.8 and min(body.vertices[i][2] for i in face.indices) <= z
            <= max(body.vertices[i][2] for i in face.indices)]
    return max(tops)


@pytest.fixture()
def scene(tmp_path, monkeypatch):
    monkeypatch.setenv("THUNDERBOLT_SAVE_DIR", str(tmp_path))
    from thunderbolt.app import App, AppOptions
    app = App(AppOptions(gpu="off"))
    play = PlayScene(app, 1)
    app.push(play)
    return play


# --- the bomber --------------------------------------------------------------------------------
def test_the_bomber_has_the_proportions_of_a_bomber():
    # Act
    bomber = build_model("bomber")

    # Assert: wider than it is long, and the same on both sides
    assert 24.0 <= _span(bomber, 0) <= 32.0 and 17.0 <= _span(bomber, 2) <= 24.0
    assert min(v[0] for v in bomber.vertices) == pytest.approx(-max(v[0] for v in bomber.vertices))


def test_its_wings_taper_toward_the_tips():
    assert mb.wing_chord(mb.WING_TIP_X) < 0.6 * mb.wing_chord(mb.WING_ROOT_X)
    with pytest.raises(ValueError):
        mb.wing_chord(mb.WING_TIP_X + 1.0)


def test_it_has_two_engines_with_a_propeller_each_clear_of_the_fuselage():
    # Arrange
    propeller = build_model("propeller")
    disc = max(math.hypot(v[0], v[1]) for v in propeller.vertices)

    # Assert
    assert "propeller" in MODEL_KEYS and len(mb.PROPELLER_HUBS) == 2
    (lx, ly, lz), (rx, ry, rz) = mb.PROPELLER_HUBS
    assert lx == -rx and (ly, lz) == (ry, rz)
    assert abs(rx) - disc > mb.FUSELAGE_RADIUS_M


def test_the_rack_reaches_down_to_the_missile_it_carries():
    # Arrange: the lowest part of the bomber right over where the missile hangs
    bomber = build_model("bomber")
    lowest = min(v[1] for v in bomber.vertices if abs(v[0]) < 0.5 and abs(v[2]) < 1.5)

    # Assert: for every missile the rear brace sits on its back, give or take a hand's width
    for missile in MISSILES:
        gap = (lowest + mb.RACK_DROP_M) - _back_of(build_model(missile.model), mb.REAR_BRACE_Z)
        assert -0.25 <= gap <= 0.15, f"{missile.key}: gap {gap:.2f} m"


# --- where the bomber is ------------------------------------------------------------------------
def test_on_the_rack_the_missile_hangs_right_under_a_level_bomber():
    # Act
    pose = release.bomber_pose(altitude=90.0, z=400.0, since_release=None)

    # Assert
    assert (pose.x, pose.z) == (0.0, 400.0) and pose.y - 90.0 == pytest.approx(mb.RACK_DROP_M)
    assert pose.climb_deg == 0.0 and pose.bank_deg == 0.0


def test_after_letting_go_the_bomber_holds_for_a_moment_then_climbs_away():
    # Act
    just_after = release.bomber_pose(90.0, 400.0, release.BOMBER_HOLD_S * 0.5)
    later = release.bomber_pose(90.0, 400.0, 3.0)
    much_later = release.bomber_pose(90.0, 400.0, 6.0)

    # Assert
    assert just_after == release.bomber_pose(90.0, 400.0, None)
    assert later.y > just_after.y + 3.0 and later.climb_deg > 0.0 and later.bank_deg != 0.0
    assert much_later.y > later.y and abs(much_later.x) > abs(later.x)


def test_the_bomber_never_jumps_as_it_starts_to_climb():
    # Arrange
    times = [i * 0.02 for i in range(300)]

    # Act
    heights = [release.bomber_pose(90.0, 0.0, t).y for t in times]

    # Assert
    assert all(0.0 <= b - a < 0.3 for a, b in zip(heights, heights[1:]))


def test_time_cannot_run_backwards_for_the_bomber():
    with pytest.raises(ValueError):
        release.bomber_pose(90.0, 0.0, -1.0)


# --- the camera ---------------------------------------------------------------------------------
def _forward(cam: CameraPose) -> tuple[float, float, float]:
    yaw, pitch = math.radians(cam.yaw), math.radians(cam.pitch)
    return math.sin(yaw) * math.cos(pitch), math.sin(pitch), math.cos(yaw) * math.cos(pitch)


def test_before_release_the_camera_is_off_to_one_side_below_the_bomber_looking_at_the_missile():
    # Arrange
    m = ms.release(0.0, 400.0, config.BASE_STATS, 90.0)

    # Act
    cam = release.release_camera(m)

    # Assert: behind, beside and below the wings, with the missile near the middle of the view
    assert cam.z < m.z - 6.0 and abs(cam.x - m.x) > 4.0 and cam.y < m.y + mb.RACK_DROP_M
    to_missile = (m.x - cam.x, m.y - cam.y, m.z - cam.z)
    length = math.hypot(*to_missile)
    cosine = sum(a * b for a, b in zip(_forward(cam), to_missile)) / length
    assert math.degrees(math.acos(cosine)) < 14.0


def test_the_view_swings_from_the_release_camera_to_the_chase_camera_and_stays_there():
    # Arrange
    m = ms.release(0.0, 400.0, config.BASE_STATS, 90.0)
    chase = camera.initial_camera(m.x, m.y, m.z)
    beside = release.release_camera(m)

    # Act
    on_rack = release.view(chase, m, None, turns=True)
    just_gone = release.view(chase, m, 0.0, turns=True)
    half_way = release.view(chase, m, release.BLEND_S * 0.5, turns=True)
    settled = release.view(chase, m, release.BLEND_S, turns=True)

    # Assert
    assert on_rack == beside and just_gone == beside
    assert min(beside.x, chase.x) < half_way.x < max(beside.x, chase.x)
    assert settled == chase and release.view(chase, m, release.BLEND_S * 5, turns=True) == chase


def test_the_2d_view_cannot_turn_so_it_keeps_the_chase_camera_throughout():
    # Arrange
    m = ms.release(0.0, 400.0, config.BASE_STATS, 90.0)
    chase = camera.initial_camera(m.x, m.y, m.z)

    # Act / Assert
    assert release.view(chase, m, None, turns=False) == chase
    assert release.view(chase, m, 0.3, turns=False) == chase


# --- in the scene -------------------------------------------------------------------------------
def test_during_the_countdown_the_bomber_is_drawn_carrying_the_missile(scene):
    # Arrange
    for _ in range(60):
        scene.update(DT)

    # Act
    drawn = play_view.bomber_instances(scene)

    # Assert: the bomber and its two propellers, right over the missile
    assert [d.key for d in drawn] == ["bomber", "propeller", "propeller"]
    at = drawn[0].matrix[:3, 3]
    assert at[0] == pytest.approx(scene.missile.x) and at[2] == pytest.approx(scene.missile.z)
    assert at[1] - scene.missile.y == pytest.approx(mb.RACK_DROP_M)


def test_the_propellers_turn(scene):
    # Arrange
    before = play_view.bomber_instances(scene)[1].matrix

    # Act
    for _ in range(7):
        scene.update(DT)
    after = play_view.bomber_instances(scene)[1].matrix

    # Assert: same hub, blades somewhere else
    assert not np.allclose(before[:3, :3], after[:3, :3])


def test_the_bomber_flies_at_the_speed_the_missile_leaves_it_with(scene):
    # Arrange
    start = scene.bomber_z

    # Act
    for _ in range(120):
        scene.update(DT)

    # Assert: no sliding forward or back along the rack when it lets go
    assert scene.bomber_z - start == pytest.approx(ms.release(0.0, 0.0, scene.stats).speed, rel=0.01)


def test_once_released_the_missile_drops_away_and_the_bomber_climbs(scene):
    # Arrange
    scene._launch()

    # Act
    for _ in range(int(2.5 / DT)):
        scene.update(DT)

    # Assert
    bomber = play_view.bomber_instances(scene)[0].matrix[:3, 3]
    assert scene.phase == PHASE_FLIGHT and scene.release_age == pytest.approx(2.5, abs=0.05)
    assert bomber[1] > scene.level.spawn_alt + mb.RACK_DROP_M + 1.0
    assert bomber[1] - scene.missile.y > 5.0
