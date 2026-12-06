import numpy as np

from thunderbolt.gpu import terrain as T

HALF_WIDTH = 220.0
LENGTH = 2000.0


def test_ground_stays_flat_under_the_whole_flight_path_and_past_the_target():
    # Arrange
    style = T.style_for("fjord")
    x = np.array([0.0, 219.0, -219.0, 0.0, 100.0])
    z = np.array([-100.0, 500.0, LENGTH, LENGTH + T.END_FLAT_M - 1.0, LENGTH + 400.0])

    # Act
    h = T.heights(x, z, style, HALF_WIDTH, seed=5, length=LENGTH)

    # Assert
    assert np.all(h == 0.0)


def test_far_mountains_stand_taller_than_the_hills_beside_the_corridor():
    # Arrange
    style = T.style_for("mediterranean")
    z = np.linspace(0.0, LENGTH, 60)
    near = np.full_like(z, HALF_WIDTH + 300.0)
    far = np.full_like(z, HALF_WIDTH + style.mountain_start + 2500.0)

    # Act
    near_h = T.heights(near, z, style, HALF_WIDTH, seed=5, length=LENGTH)
    far_h = T.heights(far, z, style, HALF_WIDTH, seed=5, length=LENGTH)

    # Assert
    assert far_h.max() > near_h.max() * 2
    assert far_h.max() <= style.amplitude + style.mountain + 1.0


def test_mountains_close_the_horizon_beyond_the_end_of_the_level():
    style = T.style_for("ardennes")
    x = np.linspace(-150.0, 150.0, 40)
    z = np.full_like(x, LENGTH + T.END_FLAT_M + style.mountain_start + 2500.0)

    h = T.heights(x, z, style, HALF_WIDTH, seed=5, length=LENGTH)

    assert h.max() > 40.0


def test_mesh_reaches_the_horizon_with_coarse_cells_far_away():
    # Act
    tm = T.build_terrain("bocage", HALF_WIDTH, LENGTH, seed=3)
    xs = tm.vertices[: tm.cols, 0]
    zs = tm.vertices[:: tm.cols, 2]

    # Assert
    assert xs.min() <= -T.FAR_EXTENT_M and xs.max() >= T.FAR_EXTENT_M
    assert zs.max() >= LENGTH + T.FAR_EXTENT_M
    inside = np.abs(xs) < HALF_WIDTH
    assert np.diff(xs[inside]).max() <= T.CELL_M + 1e-3
    assert T.CELL_M * 8 < np.diff(xs).max() <= T.MAX_CELL_M + 1e-3
    assert np.all(np.diff(xs) > 0) and np.all(np.diff(zs) > 0)
    assert len(tm.vertices) < 250_000


def test_normals_stay_unit_length_on_the_stretched_grid():
    tm = T.build_terrain("fjord", HALF_WIDTH, LENGTH, seed=3)

    n = tm.vertices[:, 3:6]

    assert np.allclose(np.linalg.norm(n, axis=1), 1.0, atol=1e-4)
    assert np.all(n[:, 1] > 0)


def test_open_ocean_has_no_land_at_all():
    tm = T.build_terrain("atlantic", HALF_WIDTH, LENGTH, seed=3)

    assert np.all(tm.vertices[:, 1] == 0.0)
