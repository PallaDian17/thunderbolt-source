"""The parts every building is assembled from: wall panels, windows, doors and pitched roofs."""
import pytest

from thunderbolt.render import building_parts as bp
from thunderbolt.render import palette as P
from thunderbolt.render.mesh import dot, prism_x, prism_z

OUTWARD = {bp.FRONT: (0.0, 0.0, -1.0), bp.BACK: (0.0, 0.0, 1.0), bp.LEFT: (-1.0, 0.0, 0.0), bp.RIGHT: (1.0, 0.0, 0.0)}


def _depth(vertex, side):
    """How far a point stands out along a wall's outward direction."""
    return dot(vertex, OUTWARD[side])


def _faces(mesh, colour):
    return [f for f in mesh.faces if f.colour == colour]


def _depths(mesh, colour, side):
    return [_depth(mesh.vertices[i], side) for f in _faces(mesh, colour) for i in f.indices]


@pytest.mark.parametrize("side", [bp.FRONT, bp.BACK, bp.LEFT, bp.RIGHT])
def test_panel_faces_out_of_its_wall_and_stands_proud_of_it(side):
    wall = bp.Wall(side, at=5.0 if side in (bp.BACK, bp.RIGHT) else -5.0)

    mesh = bp.panel(wall, -1.0, 0.5, 1.0, 2.5, P.WINDOW, proud=0.1)

    assert mesh.face_count == 1
    assert dot(mesh.normals[0], OUTWARD[side]) == pytest.approx(1.0)
    assert all(_depth(v, side) == pytest.approx(5.1) for v in mesh.vertices)
    assert {round(v[1], 6) for v in mesh.vertices} == {0.5, 2.5}


def test_wall_rejects_an_unknown_side():
    with pytest.raises(ValueError, match="side"):
        bp.Wall("upstairs", at=0.0)


@pytest.mark.parametrize("rect", [(1.0, 0.0, 1.0, 2.0), (0.0, 2.0, 1.0, 2.0), (2.0, 0.0, 1.0, 1.0)])
def test_panel_rejects_an_empty_rectangle(rect):
    with pytest.raises(ValueError, match="panel"):
        bp.panel(bp.Wall(bp.FRONT, at=0.0), *rect, P.WINDOW)


def test_slab_stands_out_from_the_wall_by_its_depth():
    wall = bp.Wall(bp.RIGHT, at=4.0)

    mesh = bp.slab(wall, -1.0, 0.0, 1.0, 0.3, 0.6, P.CONCRETE)

    assert mesh.face_count == 6
    assert min(v[0] for v in mesh.vertices) == pytest.approx(4.0)
    assert max(v[0] for v in mesh.vertices) == pytest.approx(4.6)
    assert (min(v[2] for v in mesh.vertices), max(v[2] for v in mesh.vertices)) == pytest.approx((-1.0, 1.0))


def test_window_glass_is_darker_than_its_frame_and_stands_in_front_of_it():
    wall = bp.Wall(bp.FRONT, at=-5.0)

    mesh = bp.window(wall, centre=0.0, sill_y=1.2, width=1.2, height=1.6, sill=False)

    glass, frame = _depths(mesh, P.WINDOW, bp.FRONT), _depths(mesh, P.WINDOW_FRAME, bp.FRONT)
    assert sum(P.WINDOW) < sum(P.WINDOW_FRAME)
    assert min(glass) > max(frame) > 5.0
    xs = [mesh.vertices[i][0] for f in _faces(mesh, P.WINDOW_FRAME) for i in f.indices]
    assert min(xs) < -0.6 and max(xs) > 0.6


def test_window_sill_juts_out_below_the_glass():
    wall = bp.Wall(bp.FRONT, at=-5.0)

    plain = bp.window(wall, 0.0, 1.2, 1.2, 1.6, sill=False)
    silled = bp.window(wall, 0.0, 1.2, 1.2, 1.6, sill=True)

    extra = silled.vertices[len(plain.vertices):]
    assert silled.face_count > plain.face_count
    assert max(v[1] for v in extra) <= 1.2 + 1e-9
    assert max(_depth(v, bp.FRONT) for v in extra) > max(_depth(v, bp.FRONT) for v in plain.vertices)


def test_shutters_hang_either_side_of_the_window():
    wall = bp.Wall(bp.BACK, at=3.0)

    mesh = bp.window(wall, 0.0, 1.0, 1.0, 1.4, sill=False, shutters=P.SHUTTER_GREEN)

    shutters = _faces(mesh, P.SHUTTER_GREEN)
    centres = sorted(sum(mesh.vertices[i][0] for i in f.indices) / len(f.indices) for f in shutters)
    assert len(shutters) == 2
    assert centres[0] < -0.5 and centres[1] > 0.5


def test_door_leaf_sits_inside_its_frame_above_a_step_on_the_ground():
    wall = bp.Wall(bp.FRONT, at=-5.0)

    mesh = bp.door(wall, centre=1.0, width=1.2, height=2.2, floor_y=0.4, colour=P.TIMBER)

    leaf = [mesh.vertices[i] for f in _faces(mesh, P.TIMBER) for i in f.indices]
    assert (min(v[0] for v in leaf), max(v[0] for v in leaf)) == pytest.approx((0.4, 1.6))
    assert (min(v[1] for v in leaf), max(v[1] for v in leaf)) == pytest.approx((0.4, 2.6))
    assert min(v[1] for v in mesh.vertices) == pytest.approx(0.0)
    assert min(_depths(mesh, P.TIMBER, bp.FRONT)) > min(_depths(mesh, P.WINDOW_FRAME, bp.FRONT))


def test_spaced_centres_are_even_and_keep_clear_of_the_corners():
    centres = bp.spaced(-6.0, 6.0, 4)

    gaps = [b - a for a, b in zip(centres, centres[1:])]
    assert len(centres) == 4
    assert all(gap == pytest.approx(gaps[0]) for gap in gaps)
    assert centres[0] - -6.0 == pytest.approx(gaps[0] / 2)
    assert centres[0] == pytest.approx(-centres[-1])


def test_spaced_rejects_a_count_below_one():
    with pytest.raises(ValueError, match="count"):
        bp.spaced(0.0, 1.0, 0)


def test_gable_roof_peaks_at_the_ridge_and_overhangs_the_walls():
    roof = bp.gable_roof(-5.0, -3.0, 5.0, 3.0, eave_y=3.0, ridge_y=5.5, colour=P.ROOF, gable=P.PLASTER, overhang=0.5)

    tiles = [roof.vertices[i] for f in _faces(roof, P.ROOF) for i in f.indices]
    assert max(v[1] for v in tiles) == pytest.approx(5.5 + bp.ROOF_THICKNESS_M)
    assert min(v[2] for v in tiles) == pytest.approx(-3.5) and max(v[2] for v in tiles) == pytest.approx(3.5)
    assert min(v[0] for v in tiles) == pytest.approx(-5.5) and max(v[0] for v in tiles) == pytest.approx(5.5)
    assert min(v[1] for v in tiles) < 3.0


def test_gable_ends_are_wall_coloured_triangles():
    roof = bp.gable_roof(-5.0, -3.0, 5.0, 3.0, eave_y=3.0, ridge_y=5.5, colour=P.ROOF, gable=P.PLASTER)

    ends = [(f, n) for f, n in zip(roof.faces, roof.normals) if f.colour == P.PLASTER and abs(n[0]) > 0.99]
    assert len(ends) == 2
    assert all(len(f.indices) == 3 for f, _ in ends)
    assert {round(n[0]) for _, n in ends} == {-1, 1}


def test_gable_roof_can_run_its_ridge_along_z():
    roof = bp.gable_roof(-3.0, -5.0, 3.0, 5.0, eave_y=2.0, ridge_y=4.0, colour=P.ROOF, gable=P.PLASTER,
                         overhang=0.4, ridge=bp.ALONG_Z)

    tiles = [roof.vertices[i] for f in _faces(roof, P.ROOF) for i in f.indices]
    top = [v for v in tiles if v[1] > 4.0]
    assert all(v[0] == pytest.approx(0.0) for v in top)
    assert min(v[2] for v in tiles) == pytest.approx(-5.4) and max(v[2] for v in tiles) == pytest.approx(5.4)
    assert min(v[0] for v in tiles) == pytest.approx(-3.4)


def test_gable_roof_rejects_a_ridge_below_the_eaves():
    with pytest.raises(ValueError, match="ridge"):
        bp.gable_roof(-1.0, -1.0, 1.0, 1.0, eave_y=3.0, ridge_y=3.0, colour=P.ROOF, gable=P.PLASTER)


def test_lean_to_roof_slopes_down_and_away_from_the_wall():
    roof = bp.lean_to_roof(bp.Wall(bp.RIGHT, at=7.0), -3.0, 3.0, high_y=3.2, low_y=2.4, reach=2.5, colour=P.ROOF_SLATE)

    at_wall = [v for v in roof.vertices if v[0] == pytest.approx(7.0)]
    far = [v for v in roof.vertices if v[0] > 9.0]
    assert at_wall and far
    assert min(v[1] for v in at_wall) == pytest.approx(3.2)
    assert min(v[1] for v in far) == pytest.approx(2.4)
    assert max(v[0] for v in roof.vertices) == pytest.approx(9.5)


@pytest.mark.parametrize("reach, low_y", [(0.0, 2.4), (-1.0, 2.4), (2.5, 3.2)])
def test_lean_to_roof_rejects_a_slope_that_does_not_fall_away(reach, low_y):
    with pytest.raises(ValueError, match="lean-to"):
        bp.lean_to_roof(bp.Wall(bp.RIGHT, at=7.0), -3.0, 3.0, high_y=3.2, low_y=low_y, reach=reach, colour=P.ROOF_SLATE)


@pytest.mark.parametrize("prism, axis", [(prism_x, 0), (prism_z, 2)])
def test_prism_extrudes_an_outline_with_every_face_pointing_out(prism, axis):
    triangle = [(0.0, 0.0), (2.0, 0.0), (0.0, 1.0)]

    mesh = prism(triangle, -1.0, 3.0, P.CONCRETE)

    centre = tuple(sum(v[k] for v in mesh.vertices) / len(mesh.vertices) for k in range(3))
    assert mesh.face_count == 5
    assert (min(v[axis] for v in mesh.vertices), max(v[axis] for v in mesh.vertices)) == (-1.0, 3.0)
    for face, normal in zip(mesh.faces, mesh.normals):
        middle = tuple(sum(mesh.vertices[i][k] for i in face.indices) / len(face.indices) for k in range(3))
        assert dot(normal, tuple(m - c for m, c in zip(middle, centre))) > 0
