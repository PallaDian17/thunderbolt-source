from thunderbolt import config
from thunderbolt.render.projector import CameraPose, fog_factor, ground_depth_at_row, mix, project


def test_point_on_camera_axis_projects_to_screen_centre():
    cam = CameraPose(0, 10, 0)
    p = project(0, 10, 100, cam)
    assert p is not None
    assert abs(p.sx - config.SCREEN_W / 2) < 1e-6
    assert abs(p.sy - config.HORIZON_Y) < 1e-6
    assert abs(p.scale - config.FOCAL_LENGTH_PX / 100) < 1e-9


def test_farther_points_are_smaller_and_closer_to_horizon():
    cam = CameraPose(0, 10, 0)
    near = project(20, 0, 50, cam)
    far = project(20, 0, 400, cam)
    assert near and far
    assert far.scale < near.scale
    assert far.sx < near.sx            # converges toward centre
    assert far.sy < near.sy            # ground point rises toward horizon


def test_points_behind_near_plane_are_culled():
    cam = CameraPose(0, 10, 100)
    assert project(0, 0, 100.5, cam) is None
    assert project(0, 0, 50, cam) is None


def test_ground_depth_increases_toward_horizon_and_is_none_above_it():
    cam = CameraPose(0, 8, 0)
    assert ground_depth_at_row(config.HORIZON_Y - 5, cam) is None
    close = ground_depth_at_row(config.SCREEN_H - 1, cam)
    far = ground_depth_at_row(config.HORIZON_Y + 2, cam)
    assert close is not None and far is not None
    assert far > close
    # Round trip: projecting the ground point at that depth lands on the same row.
    p = project(0, 0, far, cam)
    assert p is not None and abs(p.sy - (config.HORIZON_Y + 2)) < 1e-6


def test_fog_factor_ramps_from_zero_to_one():
    assert fog_factor(10, 600) == 0.0
    assert 0.0 < fog_factor(450, 600) < 1.0
    assert fog_factor(600, 600) == 1.0
    assert fog_factor(1000, 600) == 1.0
    assert fog_factor(100, 0) == 0.0


def test_mix_blends_colours_and_clamps():
    assert mix((0, 0, 0), (100, 200, 50), 0.5) == (50, 100, 25)
    assert mix((0, 0, 0), (100, 200, 50), 2.0) == (100, 200, 50)
