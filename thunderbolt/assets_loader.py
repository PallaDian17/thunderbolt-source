"""Loads sprites listed in assets/MANIFEST.json, falling back to procedural placeholders.
Scaled copies are cached by (key, width) so billboards do not rescale every frame."""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import pygame

from thunderbolt.render.sprites import build_placeholder

log = logging.getLogger(__name__)

ASSET_DIR = Path(__file__).resolve().parents[1] / "assets"
MANIFEST_PATH = ASSET_DIR / "MANIFEST.json"
SPRITE_DIR = ASSET_DIR / "sprites"
MIN_SCALED_WIDTH = 2
SCALE_BUCKET_PX = 2  # widths are rounded to this to keep the cache small


def load_manifest(path: Path = MANIFEST_PATH) -> dict[str, dict[str, Any]]:
    """Read and validate the manifest. Returns {} (and logs) when unreadable."""
    try:
        with path.open("r", encoding="utf-8") as fh:
            raw = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        log.error("Asset manifest %s unreadable: %s", path, exc)
        return {}
    manifest: dict[str, dict[str, Any]] = {}
    for key, entry in raw.items():
        if key.startswith("_") or not isinstance(entry, dict):
            continue
        size = entry.get("size")
        if not (isinstance(size, list) and len(size) == 2 and all(isinstance(v, int) and v > 0 for v in size)):
            log.warning("Manifest entry %s has an invalid size; skipping", key)
            continue
        manifest[key] = {"file": str(entry.get("file", f"{key}.png")), "size": (size[0], size[1]),
                         "source": str(entry.get("source", "unknown"))}
    return manifest


class AssetLoader:
    def __init__(self, manifest_path: Path = MANIFEST_PATH, sprite_dir: Path = SPRITE_DIR) -> None:
        self.manifest = load_manifest(manifest_path)
        self.sprite_dir = sprite_dir
        self._base: dict[str, pygame.Surface] = {}
        self._scaled: dict[tuple[str, int], pygame.Surface] = {}
        self._warned: set[str] = set()

    def base_size(self, key: str) -> tuple[int, int]:
        entry = self.manifest.get(key)
        return entry["size"] if entry else (64, 64)

    def get(self, key: str) -> pygame.Surface:
        """Full-size sprite for key. Loads the PNG if present, else builds a placeholder."""
        cached = self._base.get(key)
        if cached is not None:
            return cached
        surface = self._load_file(key)
        if surface is None:
            w, h = self.base_size(key)
            surface = build_placeholder(key, w, h)
        self._base[key] = surface
        return surface

    def get_scaled_to_width(self, key: str, width: float) -> pygame.Surface:
        """Sprite scaled so its width is `width` px, preserving aspect. Cached per bucket."""
        bucket = max(MIN_SCALED_WIDTH, int(width) // SCALE_BUCKET_PX * SCALE_BUCKET_PX)
        cache_key = (key, bucket)
        cached = self._scaled.get(cache_key)
        if cached is not None:
            return cached
        base = self.get(key)
        bw, bh = base.get_size()
        height = max(1, int(bh * bucket / bw))
        scaled = pygame.transform.smoothscale(base, (bucket, height)) if bucket > 8 else \
            pygame.transform.scale(base, (bucket, height))
        self._scaled[cache_key] = scaled
        return scaled

    def _load_file(self, key: str) -> pygame.Surface | None:
        entry = self.manifest.get(key)
        if entry is None:
            if key not in self._warned:
                log.warning("Sprite '%s' is not in the manifest; using placeholder", key)
                self._warned.add(key)
            return None
        path = self.sprite_dir / entry["file"]
        if not path.exists():
            return None
        try:
            img = pygame.image.load(str(path))
            return img.convert_alpha() if pygame.display.get_surface() else img
        except pygame.error as exc:
            log.error("Could not load sprite %s: %s", path, exc)
            return None
