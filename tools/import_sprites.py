"""Import PNG sprites (for example from Kenney CC0 packs) into the manifest slots.

Usage:
    python tools/import_sprites.py truck ~/Downloads/kenney_tanks/PNG/tank_green.png
    python tools/import_sprites.py --mapping mapping.json

A mapping file is {"manifest_key": "path/to/file.png", ...}. Each image is trimmed to its
opaque bounds, scaled to fit the manifest size (aspect preserved), and written to
assets/sprites/<file from manifest>. The game picks it up on next launch; anything not
imported keeps its procedural placeholder.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pygame  # noqa: E402

from thunderbolt.assets_loader import MANIFEST_PATH, SPRITE_DIR, load_manifest  # noqa: E402


def import_one(manifest: dict, key: str, source: Path) -> Path:
    if key not in manifest:
        raise KeyError(f"'{key}' is not a manifest key; see {MANIFEST_PATH}")
    if not source.is_file():
        raise FileNotFoundError(source)
    image = pygame.image.load(str(source))
    bounds = image.get_bounding_rect()
    if bounds.width == 0 or bounds.height == 0:
        raise ValueError(f"{source} has no opaque pixels")
    image = image.subsurface(bounds).copy()
    target_w, target_h = manifest[key]["size"]
    scale = min(target_w / image.get_width(), target_h / image.get_height())
    size = (max(1, int(image.get_width() * scale)), max(1, int(image.get_height() * scale)))
    scaled = pygame.transform.smoothscale(image, size) if scale < 1 else pygame.transform.scale(image, size)
    canvas = pygame.Surface((target_w, target_h), pygame.SRCALPHA)
    canvas.blit(scaled, scaled.get_rect(midbottom=(target_w // 2, target_h)))
    SPRITE_DIR.mkdir(parents=True, exist_ok=True)
    out = SPRITE_DIR / manifest[key]["file"]
    pygame.image.save(canvas, str(out))
    return out


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("key", nargs="?", help="manifest key, e.g. truck")
    parser.add_argument("source", nargs="?", help="PNG file to import")
    parser.add_argument("--mapping", type=Path, help="JSON file of key -> png path")
    parser.add_argument("--list", action="store_true", help="list manifest keys and sizes")
    args = parser.parse_args(argv)
    pygame.init()
    manifest = load_manifest()
    if args.list:
        for key, entry in manifest.items():
            present = (SPRITE_DIR / entry["file"]).exists()
            print(f"{key:12s} {entry['size'][0]:4d}x{entry['size'][1]:<4d} {'imported' if present else 'placeholder'}")
        return 0
    pairs: list[tuple[str, Path]] = []
    if args.mapping:
        with args.mapping.open("r", encoding="utf-8") as fh:
            pairs = [(k, Path(v).expanduser()) for k, v in json.load(fh).items()]
    elif args.key and args.source:
        pairs = [(args.key, Path(args.source).expanduser())]
    else:
        parser.error("give KEY SOURCE, --mapping FILE, or --list")
    failures = 0
    for key, source in pairs:
        try:
            out = import_one(manifest, key, source)
            print(f"ok   {key:12s} -> {out.relative_to(ROOT)}")
        except (KeyError, FileNotFoundError, ValueError, pygame.error) as exc:
            failures += 1
            print(f"FAIL {key:12s} {exc}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
