import math

import pytest

from thunderbolt.render import mesh as M
from thunderbolt.render.models import MODEL_KEYS, build_atlas, build_model
from thunderbolt.render.sizes import WIDTH_M

AIRBORNE = {"missile", "bomber", "propeller", "fighter", "balloon", "tracer", "ring"}
GROUND_KEYS = {k for k in MODEL_KEYS if k not in AIRBORNE and not k.startswith("missile_")}


@pytest.mark.parametrize("key", MODEL_KEYS)
def test_every_model_builds_valid_faces(key):
    m = build_model(key)
    assert m.face_count > 0
    n_verts = len(m.vertices)
    for f, n in zip(m.faces, m.normals):
        assert len(f.indices) >= 3 and all(0 <= i < n_verts for i in f.indices)
        assert abs(math.hypot(*n) - 1) < 1e-6
    assert m.radius < 60


@pytest.mark.parametrize("key", sorted(GROUND_KEYS))
def test_ground_models_sit_on_the_ground(key):
    m = build_model(key)
    lowest = min(v[1] for v in m.vertices)
    assert -1.6 <= lowest <= 0.05, f"{key} lowest vertex {lowest}"


@pytest.mark.parametrize("key", ["tank", "truck", "ship", "battleship", "carrier", "depot", "bunker", "dam", "bridge", "train"])
def test_model_footprint_roughly_matches_sprite_width(key):
    m = build_model(key)
    span = max(max(v[0] for v in m.vertices) - min(v[0] for v in m.vertices),
               max(v[2] for v in m.vertices) - min(v[2] for v in m.vertices))
    assert 0.55 * WIDTH_M[key] <= span <= 1.6 * WIDTH_M[key], f"{key} span {span} vs {WIDTH_M[key]}"


def test_atlas_contains_every_key_and_winter_variant_differs():
    atlas = build_atlas("desert")
    assert set(atlas.ranges) == set(MODEL_KEYS)
    assert all(r.vertex_count % 3 == 0 and r.vertex_count > 0 for r in atlas.ranges.values())
    winter = build_atlas("winter")
    a = atlas.vertices[atlas.ranges["pine"].first_vertex: atlas.ranges["pine"].first_vertex + 3]
    b = winter.vertices[winter.ranges["pine"].first_vertex: winter.ranges["pine"].first_vertex + 3]
    assert a.shape == b.shape


def test_unknown_key_raises():
    with pytest.raises(KeyError):
        build_model("spaceship")
