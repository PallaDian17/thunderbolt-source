import numpy as np

from thunderbolt.gpu import geometry as G
from thunderbolt.gpu import terrain as T
from thunderbolt.render import mesh as M


def test_flatten_triangulates_quads_with_flat_normals():
    cube = M.box(0, 0, 0, 1, 1, 1, (255, 0, 0))
    v = G.flatten(cube, specular=0.5, emissive=0.1)
    assert v.shape == (36, G.VERTEX_FLOATS) and v.dtype == np.float32
    assert np.allclose(np.linalg.norm(v[:, 3:6], axis=1), 1.0)
    assert np.allclose(v[:, 6:9], (1.0, 0.0, 0.0))
    assert np.all(v[:, 9] == np.float32(0.5)) and np.all(v[:, 10] == np.float32(0.1))


def test_box_corners_stay_hard_edged():
    # Arrange
    cube = M.box(0, 0, 0, 1, 1, 1, (255, 0, 0))

    # Act
    normals = G.flatten(cube)[:, 3:6]

    # Assert: every normal still points straight along one axis
    assert np.allclose(np.abs(normals).max(axis=1), 1.0)


def test_round_shapes_get_smooth_normals_across_their_facets():
    # Arrange
    barrel = M.cylinder(0.0, 0.0, 0.0, 1.0, 2.0, (90, 90, 90), 12)

    # Act
    v = G.flatten(barrel)
    side = v[np.abs(v[:, 4]) < 0.5]            # vertices whose normal is not the flat cap

    # Assert: on the curved wall the normal points out from the axis, not along the facet
    radial = side[:, [0, 2]] / np.linalg.norm(side[:, [0, 2]], axis=1, keepdims=True)
    assert len(side) > 0
    assert np.allclose(side[:, [3, 5]], radial, atol=0.05)
    assert np.allclose(np.linalg.norm(v[:, 3:6], axis=1), 1.0, atol=1e-5)


def test_atlas_ranges_are_contiguous():
    atlas = G.MeshAtlas.build({"a": M.box(0, 0, 0, 1, 1, 1, (1, 1, 1)), "b": M.cone(0, 0, 0, 1, 1, (1, 1, 1), 6)})
    assert atlas.ranges["a"].first_vertex == 0 and atlas.ranges["a"].vertex_count == 36
    assert atlas.ranges["b"].first_vertex == 36 and atlas.ranges["b"].vertex_count == 6 * 3 + (6 - 2) * 3
    assert len(atlas.vertices) == 36 + atlas.ranges["b"].vertex_count


def test_terrain_is_flat_inside_corridor_and_rises_outside():
    style = T.style_for("fjord")
    x = np.array([0.0, 100.0, -139.0, 300.0, -400.0])
    z = np.full_like(x, 500.0)
    h = T.heights(x, z, style, half_width=140.0, seed=7)
    assert np.all(h[:3] == 0.0)
    assert h[3] > 20 and h[4] > 20
    assert np.array_equal(h, T.heights(x, z, style, 140.0, 7))   # deterministic


def test_water_theme_is_dead_flat_and_mesh_shapes_line_up():
    tm = T.build_terrain("atlantic", 220.0, 1500.0, seed=3, cell=50.0)
    assert np.all(tm.vertices[:, 1] == 0.0)
    assert tm.indices.max() < len(tm.vertices)
    assert len(tm.indices) == (tm.cols - 1) * (tm.rows - 1) * 6
    assert np.allclose(tm.vertices[:, 3:6], (0, 1, 0))


def test_hill_normals_point_up_and_are_unit():
    tm = T.build_terrain("ardennes", 220.0, 1000.0, seed=11, cell=20.0)
    n = tm.vertices[:, 3:6]
    assert np.allclose(np.linalg.norm(n, axis=1), 1.0, atol=1e-5)
    assert np.all(n[:, 1] > 0)
    assert tm.vertices[:, 1].max() > 10
