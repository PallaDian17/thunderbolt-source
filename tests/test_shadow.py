from dataclasses import replace

import numpy as np
import pytest

from thunderbolt.gpu import shadow as S
from thunderbolt.render.projector import CameraPose

SUN = (-0.45, 0.72, -0.40)
CAM = CameraPose(x=10.0, y=80.0, z=500.0, yaw=12.0, pitch=-8.0)


def _clip(matrix: np.ndarray, point: tuple[float, float, float]) -> np.ndarray:
    return (matrix @ np.array([*point, 1.0]))[:3]


@pytest.mark.parametrize("far", S.CASCADE_FAR_M)
def test_points_on_the_view_axis_fall_inside_their_cascade(far):
    m = S.cascade_matrix(CAM, SUN, far)
    fwd = S.view_forward(CAM)
    eye = np.array([CAM.x, CAM.y, CAM.z])

    for fraction in (0.05, 0.5, 0.95):
        x, y, depth = _clip(m, tuple(eye + fwd * far * fraction))
        assert -1.0 < x < 1.0 and -1.0 < y < 1.0
        assert 0.0 < depth < 1.0


def test_depth_grows_away_from_the_sun():
    m = S.cascade_matrix(CAM, SUN, 280.0)
    ground = (0.0, 0.0, 600.0)
    above = tuple(np.array(ground) + S.shadow_sun(SUN) * 50.0)

    assert _clip(m, above)[2] < _clip(m, ground)[2]
    assert np.allclose(_clip(m, above)[:2], _clip(m, ground)[:2])     # same texel: one shadows the other


def test_tall_hills_far_up_sun_are_still_inside_the_depth_range():
    m = S.cascade_matrix(CAM, SUN, 1100.0)
    hilltop = tuple(S.cascade_centre(CAM, 1100.0) + S.shadow_sun(SUN) * 2000.0)

    assert 0.0 < _clip(m, hilltop)[2] < 1.0


def test_the_box_moves_in_whole_texels_so_shadows_do_not_shimmer():
    far = 280.0
    texel_ndc = 2.0 / S.RESOLUTION
    ground = (30.0, 0.0, 640.0)

    before = _clip(S.cascade_matrix(CAM, SUN, far), ground)[:2]
    after = _clip(S.cascade_matrix(CameraPose(10.3, 80.2, 501.7, yaw=12.0, pitch=-8.0), SUN, far), ground)[:2]

    steps = (after - before) / texel_ndc
    assert np.allclose(steps, np.round(steps), atol=1e-6)


def test_a_setting_sun_is_lifted_so_shadows_stay_a_sane_length():
    low = S.shadow_sun((-0.65, 0.02, 0.55))

    assert low[1] == pytest.approx(S.MIN_SUN_ELEVATION)
    assert np.linalg.norm(low) == pytest.approx(1.0)
    assert np.allclose(S.shadow_sun(SUN), np.array(SUN) / np.linalg.norm(SUN))


def test_caster_range_brackets_the_cascade_along_the_flight_path():
    lo, hi = S.caster_z_range(CAM, 280.0)
    centre_z = S.cascade_centre(CAM, 280.0)[2]

    assert lo < centre_z - 280.0 * S.RADIUS_FRACTION and hi > centre_z + 280.0 * S.RADIUS_FRACTION


def test_rig_carries_one_matrix_and_texel_size_per_cascade():
    rig = S.shadow_rig(CAM, SUN)

    assert len(rig.light_vp) == len(rig.far) == len(rig.texel_m) == len(S.CASCADE_FAR_M)
    assert rig.texel_m[0] < rig.texel_m[1] < rig.texel_m[2]


def test_the_nearest_cascade_is_redrawn_every_frame_and_the_others_take_turns():
    # Arrange
    frames = range(4)

    # Act
    due = [S.cascades_due(index) for index in frames]

    # Assert
    assert all(d[0] for d in due)
    assert [d[1] for d in due] == [True, False, True, False]
    assert [d[2] for d in due] == [False, True, False, True]


def test_a_cascade_left_alone_keeps_the_matrix_its_map_was_drawn_with():
    # Arrange
    previous = S.shadow_rig(CAM, SUN)
    fresh = S.shadow_rig(replace(CAM, z=CAM.z + 40.0), SUN)

    # Act
    lit = S.carry_over(fresh, previous, due=(True, False, True))

    # Assert
    assert lit.light_vp[0] is fresh.light_vp[0]
    assert lit.light_vp[1] is previous.light_vp[1]
    assert lit.light_vp[2] is fresh.light_vp[2]


def test_with_no_earlier_maps_every_cascade_is_drawn_fresh():
    # Arrange
    fresh = S.shadow_rig(CAM, SUN)

    # Act
    lit = S.carry_over(fresh, None, due=(True, False, False))

    # Assert
    assert lit is fresh


def test_the_first_frame_draws_every_cascade_whatever_its_turn():
    # Arrange
    odd_frame = 1

    # Act
    due = S.cascades_due(odd_frame, have_previous=False)

    # Assert
    assert due == (True, True, True)
