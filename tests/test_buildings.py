"""The buildings the player attacks and flies past: do they carry the detail that makes them read as real?"""
import pytest

from thunderbolt.render import palette as P
from thunderbolt.render.mesh import dot
from thunderbolt.render.models import build_model
from thunderbolt.render.sizes import WIDTH_M

FRONT, BACK, LEFT, RIGHT, UP = (0.0, 0.0, -1.0), (0.0, 0.0, 1.0), (-1.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)
TARGET_HOMES = ("depot", "tent", "fuel_dump", "building", "church", "hospital")
VILLAGE_HOMES = ("house", "barn", "adobe")
# The whole frame must stay cheap: village models are drawn by the hundred, targets a handful at a time.
FACE_BUDGET = {"house": 90, "barn": 80, "adobe": 50, "tent": 110, "building": 270, "church": 240, "hospital": 260,
               "depot": 280, "fuel_dump": 300}
MIN_TARGET_FACES = 60


def _facing(mesh, direction, colour):
    return [f for f, n in zip(mesh.faces, mesh.normals) if f.colour == colour and dot(n, direction) > 0.99]


def _heights(mesh, faces):
    return sorted({round(min(mesh.vertices[i][1] for i in f.indices), 1) for f in faces})


@pytest.mark.parametrize("key", TARGET_HOMES + VILLAGE_HOMES)
def test_building_stays_within_its_face_budget(key):
    assert build_model(key).face_count <= FACE_BUDGET[key]


@pytest.mark.parametrize("key", TARGET_HOMES)
def test_target_building_carries_real_detail(key):
    assert build_model(key).face_count >= MIN_TARGET_FACES


@pytest.mark.parametrize("key", TARGET_HOMES + VILLAGE_HOMES)
def test_nothing_is_built_below_the_floor(key):
    assert min(v[1] for v in build_model(key).vertices) >= -1e-6


@pytest.mark.parametrize("key", ["tent", "fuel_dump", "building", "church", "hospital"])
def test_target_footprint_matches_its_world_width(key):
    mesh = build_model(key)

    span = max(max(v[0] for v in mesh.vertices) - min(v[0] for v in mesh.vertices),
               max(v[2] for v in mesh.vertices) - min(v[2] for v in mesh.vertices))

    assert 0.55 * WIDTH_M[key] <= span <= 1.6 * WIDTH_M[key], f"{key} span {span}"


@pytest.mark.parametrize("key", ["building", "hospital", "house"])
def test_windows_look_out_of_all_four_walls(key):
    mesh = build_model(key)

    for direction in (FRONT, BACK, LEFT, RIGHT):
        assert _facing(mesh, direction, P.WINDOW), f"{key} has no window facing {direction}"


@pytest.mark.parametrize("key", ["depot", "church", "barn", "adobe"])
def test_openings_face_the_approach_and_both_sides(key):
    mesh = build_model(key)

    for direction in (FRONT, LEFT, RIGHT):
        dark = _facing(mesh, direction, P.WINDOW) + _facing(mesh, direction, P.DARK)
        assert dark, f"{key} has no opening facing {direction}"


@pytest.mark.parametrize("key", ["building", "hospital"])
def test_two_storeys_of_windows_face_the_approach(key):
    mesh = build_model(key)

    assert len(_heights(mesh, _facing(mesh, FRONT, P.WINDOW))) >= 2


def test_tent_has_a_dark_doorway_facing_the_approach():
    mesh = build_model("tent")

    assert _facing(mesh, FRONT, P.DARK)


def test_hospital_shows_a_red_cross_from_above_and_from_the_approach():
    mesh = build_model("hospital")

    assert _facing(mesh, UP, P.RED) and _facing(mesh, FRONT, P.RED)


def test_fuel_dump_tanks_lie_clear_of_the_ground_on_their_saddles():
    mesh = build_model("fuel_dump")

    tank_grey = [mesh.vertices[i][1] for f in mesh.faces if f.colour == P.PANZER_GREY for i in f.indices]
    assert tank_grey and min(tank_grey) > 0.1


@pytest.mark.parametrize("key", ["depot", "building", "church", "house", "barn"])
def test_winter_roofs_carry_snow(key):
    def snowy(mesh):
        return [f for f, n in zip(mesh.faces, mesh.normals) if f.colour == P.SNOW and n[1] > 0.3]

    assert snowy(build_model(key, snow=True)) and not snowy(build_model(key, snow=False))


@pytest.mark.parametrize("key", ["depot", "building", "church", "house", "barn", "tent"])
def test_roofs_are_pitched(key):
    mesh = build_model(key)

    sloped = [f for f, n in zip(mesh.faces, mesh.normals) if 0.2 < n[1] < 0.98]
    walls = [f for f, n in zip(mesh.faces, mesh.normals) if abs(n[1]) < 0.01 and len(f.indices) == 4]
    roof_top = max(mesh.vertices[i][1] for f in sloped for i in f.indices)
    wall_top = max(mesh.vertices[i][1] for f in walls for i in f.indices if abs(mesh.vertices[i][0]) < 3.0)
    assert sloped, f"{key} has no pitched roof"
    assert roof_top >= wall_top - 1.0


def _rectangle(mesh, face, normal):
    """An axis-aligned face as (axis, side, plane, lo_u, hi_u, lo_v, hi_v), or None if it is not one.

    Faces that look straight down are left out: nothing in the game sees a building from underneath.
    """
    axis = max(range(3), key=lambda k: abs(normal[k]))
    if abs(normal[axis]) < 0.999 or len(face.indices) != 4 or normal[1] < -0.999:
        return None
    u, v = [k for k in range(3) if k != axis]
    points = [mesh.vertices[i] for i in face.indices]
    return (axis, normal[axis] > 0, round(points[0][axis], 4), min(p[u] for p in points), max(p[u] for p in points),
            min(p[v] for p in points), max(p[v] for p in points))


@pytest.mark.parametrize("key", TARGET_HOMES + VILLAGE_HOMES + ("wreck",))
def test_no_two_differently_coloured_faces_share_a_plane_where_they_would_flicker(key):
    mesh = build_model(key)
    flat = [(rect, face.colour) for face, normal in zip(mesh.faces, mesh.normals)
            if (rect := _rectangle(mesh, face, normal)) is not None]

    clashes = []
    for i, (a, colour_a) in enumerate(flat):
        for b, colour_b in flat[i + 1:]:
            if a[:3] != b[:3] or colour_a == colour_b:
                continue
            overlap = (min(a[4], b[4]) - max(a[3], b[3])) * (min(a[6], b[6]) - max(a[5], b[5]))
            if min(a[4], b[4]) > max(a[3], b[3]) and overlap > 0.01:
                clashes.append((a, colour_a, b, colour_b))

    assert not clashes, f"{key}: {clashes[:2]}"
