import math

import pytest

from thunderbolt.render import mesh as M


def _outward_everywhere(m: M.Mesh, centre):
    for f, n in zip(m.faces, m.normals):
        c = M.centroid(m.vertices, f.indices)
        assert M.dot(n, M.sub(c, centre)) > 0, f"face {f.indices} points inward"


def test_box_has_six_outward_faces():
    m = M.box(-1, 0, -2, 1, 3, 2, (100, 100, 100))
    assert m.face_count == 6 and len(m.vertices) == 8
    _outward_everywhere(m, (0, 1.5, 0))
    assert all(abs(math.hypot(*n) - 1) < 1e-6 for n in m.normals)


def test_frustum_cone_and_cylinder_face_counts():
    cyl = M.cylinder(0, 0, 0, 1, 2, (1, 2, 3), segments=8)
    assert cyl.face_count == 8 + 2
    _outward_everywhere(cyl, (0, 1, 0))
    cone = M.cone(0, 0, 0, 1, 2, (1, 2, 3), segments=6)
    assert cone.face_count == 6 + 1
    _outward_everywhere(cone, (0, 0.6, 0))


def test_ellipsoid_is_32_outward_faces():
    e = M.ellipsoid(0, 5, 0, 1, 2, 1, (9, 9, 9))
    assert e.face_count == 32
    _outward_everywhere(e, (0, 5, 0))
    assert max(v[1] for v in e.vertices) == pytest.approx(7)


def test_merge_offsets_indices_and_keeps_normals():
    a = M.box(0, 0, 0, 1, 1, 1, (1, 1, 1))
    b = M.box(5, 0, 0, 6, 1, 1, (2, 2, 2))
    m = M.merge(a, b)
    assert len(m.vertices) == 16 and m.face_count == 12
    assert max(i for f in m.faces for i in f.indices) == 15
    assert m.normals == a.normals + b.normals


def test_rotation_matrix_yaw_turns_z_into_x():
    r = M.rotation_matrix(yaw_deg=90)
    x, y, z = M.apply_matrix(r, (0, 0, 1))
    assert (x, y, z) == pytest.approx((1, 0, 0), abs=1e-9)


def test_transform_preserves_lengths_and_recomputes_normals():
    m = M.box(0, 0, 0, 2, 1, 1, (1, 1, 1))
    t = M.rotate(m, yaw=37, pitch=12, roll=5)
    assert t.radius == pytest.approx(m.radius)
    _outward_everywhere(t, M.apply_matrix(M.rotation_matrix(37, 12, 5), (1, 0.5, 0.5)))


def test_mirror_keeps_faces_outward():
    wing = M.wedge_z(1, 0, 0, 3, 1, 4, (5, 5, 5))
    mirrored = M.mirror_x(wing)
    _outward_everywhere(mirrored, (-2, 0.4, 2))


def test_ring_is_double_sided_and_tube_lies_along_x():
    ring = M.ring_xy(0, 10, 0, 5, 1, (1, 1, 1), segments=10)
    assert ring.face_count == 20
    tube = M.tube_x(-3, 3, 1, 0, 0.5, (1, 1, 1))
    xs = [v[0] for v in tube.vertices]
    assert min(xs) == pytest.approx(-3) and max(xs) == pytest.approx(3)
    assert max(v[1] for v in tube.vertices) == pytest.approx(1.5)


def test_shade_clamps():
    assert M.shade((200, 100, 50), 2.0) == (255, 200, 100)
    assert M.shade((200, 100, 50), 0.5) == (100, 50, 25)
