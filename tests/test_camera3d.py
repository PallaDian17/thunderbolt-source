import numpy as np
import pytest

from thunderbolt import config
from thunderbolt.render import camera3d as c3
from thunderbolt.render.projector import CameraPose, project


@pytest.mark.parametrize("pt", [(0, 0, 50), (12.5, 8.0, 30.0), (-80.0, 0.0, 400.0)])
def test_matches_2d_projector_with_no_bank(pt):
    cam = CameraPose(3.0, 20.0, 100.0, 0.0)
    vp = c3.view_projection(cam)
    x, y, z = pt
    got = c3.project_point(vp, x, y, z + cam.z)
    want = project(x, y, z + cam.z, cam)
    assert got is not None and want is not None
    assert got[0] == pytest.approx(want.sx, abs=1e-6)
    assert got[1] == pytest.approx(want.sy, abs=1e-6)
    assert got[2] == pytest.approx(want.depth)


def test_horizon_row_is_config_horizon():
    cam = CameraPose(0, 30, 0, 0)
    vp = c3.view_projection(cam)
    far = c3.project_point(vp, 0, 30, 3000)
    assert far is not None and far[1] == pytest.approx(config.HORIZON_Y, abs=1e-6)


def test_behind_camera_is_none_and_depth_maps_to_unit_range():
    cam = CameraPose(0, 10, 0, 0)
    vp = c3.view_projection(cam)
    assert c3.project_point(vp, 0, 10, -5) is None
    near = vp @ (0, 10, c3.NEAR_M, 1)
    far = vp @ (0, 10, c3.FAR_M, 1)
    assert near[2] / near[3] == pytest.approx(0.0, abs=1e-9)
    assert far[2] / far[3] == pytest.approx(1.0, abs=1e-9)


def test_bank_rolls_the_screen_about_the_centre_axis():
    cam = CameraPose(0, 10, 0, 20.0)
    level = c3.view_projection(CameraPose(0, 10, 0, 0.0))
    banked = c3.view_projection(cam)
    straight = c3.project_point(level, 10, 10, 50)
    rolled = c3.project_point(banked, 10, 10, 50)
    assert straight is not None and rolled is not None
    assert rolled[1] != pytest.approx(straight[1])       # a point off-axis moves vertically
    centre = c3.project_point(banked, 0, 10, 50)
    assert centre is not None and centre[0] == pytest.approx(config.SCREEN_W / 2)


def test_model_matrix_agrees_with_mesh_rotation():
    from thunderbolt.render.mesh import apply_matrix, rotation_matrix
    m = c3.model_matrix(1, 2, 3, yaw=40, pitch=-15, roll=7, scale=2.0)
    v = (0.3, -0.7, 1.1)
    want = apply_matrix(rotation_matrix(40, -15, 7), tuple(c * 2 for c in v))
    got = m @ (*v, 1.0)
    assert got[:3] == pytest.approx((want[0] + 1, want[1] + 2, want[2] + 3))


def test_to_gpu_is_column_major_float32():
    m = np.arange(16, dtype=np.float64).reshape(4, 4)
    g = c3.to_gpu(m)
    assert g.dtype == np.float32 and g.flags["C_CONTIGUOUS"]
    assert g[0, 1] == 4.0


def test_yawed_camera_centres_a_point_on_its_heading():
    cam = CameraPose(0, 30, 0, yaw=20.0)
    vp = c3.view_projection(cam)
    import math
    ahead = (math.sin(math.radians(20.0)) * 500, 30.0, math.cos(math.radians(20.0)) * 500)

    seen = c3.project_point(vp, *ahead)
    straight_on = c3.project_point(vp, 0, 30, 500)

    assert seen is not None and seen[0] == pytest.approx(config.SCREEN_W / 2, abs=1e-6)
    assert seen[1] == pytest.approx(config.HORIZON_Y, abs=1e-6)
    assert straight_on is not None and straight_on[0] < config.SCREEN_W / 2      # world +z is now to the left


def test_pitched_down_camera_raises_the_horizon_and_centres_its_aim_point():
    cam = CameraPose(0, 100, 0, pitch=-30.0)
    vp = c3.view_projection(cam)
    import math
    ground_aim = (0.0, 0.0, 100.0 / math.tan(math.radians(30.0)))

    aim = c3.project_point(vp, *ground_aim)
    horizon = c3.project_point(vp, 0, 100, 5000)

    assert aim is not None and aim[1] == pytest.approx(config.HORIZON_Y, abs=1e-6)
    assert horizon is not None and horizon[1] < config.HORIZON_Y - 200


@pytest.mark.parametrize("point", [(0.0, 60.0, 400.0), (-35.0, 12.0, 150.0), (80.0, 200.0, 900.0)])
def test_mirrored_camera_sees_the_reflection_upside_down(point):
    # Arrange: what the real camera sees in a water mirror is the point's image below the surface
    cam = CameraPose(4.0, 25.0, 10.0, bank=12.0, yaw=8.0, pitch=-6.0)
    x, y, z = point
    reflection = c3.project_point(c3.view_projection(cam), x, -y, z)

    # Act
    mirror_vp = c3.mirror_projection() @ c3.view(c3.mirrored(cam))
    seen = c3.project_point(mirror_vp, x, y, z)

    # Assert: same column, rows counted from the bottom instead of the top
    assert seen[0] == pytest.approx(reflection[0], abs=1e-6)
    assert seen[1] == pytest.approx(config.SCREEN_H - reflection[1], abs=1e-6)
    assert seen[2] == pytest.approx(reflection[2], abs=1e-6)


def test_mirrored_camera_sits_as_far_below_the_water_as_the_camera_is_above():
    # Arrange
    cam = CameraPose(1.0, 30.0, 5.0)

    # Act
    below = c3.mirrored(cam, plane_y=2.0)

    # Assert
    assert (below.x, below.y, below.z) == (1.0, -26.0, 5.0)


def test_mirroring_twice_gives_the_camera_back():
    # Arrange
    cam = CameraPose(1.0, 30.0, 5.0, bank=3.0, yaw=20.0, pitch=4.0)

    # Act
    back = c3.mirrored(c3.mirrored(cam))

    # Assert
    assert back == cam
