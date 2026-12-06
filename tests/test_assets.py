import pygame

from thunderbolt.assets_loader import AssetLoader, load_manifest
from thunderbolt.render.sprites import BUILDERS, build_placeholder


def test_manifest_loads_and_every_builder_has_an_entry():
    manifest = load_manifest()
    assert manifest
    for key in BUILDERS:
        assert key in manifest, f"{key} missing from MANIFEST.json"


def test_every_placeholder_builds_at_manifest_size():
    pygame.init()
    loader = AssetLoader()
    for key in BUILDERS:
        w, h = loader.base_size(key)
        surf = build_placeholder(key, w, h)
        assert surf.get_size() == (w, h)
        assert surf.get_bounding_rect().width > 0, f"{key} draws nothing"


def test_unknown_key_gives_magenta_box_and_scaling_is_cached():
    pygame.init()
    loader = AssetLoader()
    surf = loader.get("does_not_exist")
    assert surf.get_at((5, 5))[:3] == (200, 40, 200)
    a = loader.get_scaled_to_width("truck", 65)
    b = loader.get_scaled_to_width("truck", 64)
    assert a is b and a.get_width() == 64
