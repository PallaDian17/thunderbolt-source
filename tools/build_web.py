"""Builds the web version: a folder a browser can play the game from.

    .venv/bin/python -m tools.build_web            # writes dist/web/
    .venv/bin/python -m http.server -d dist/web    # then open http://localhost:8000

dist/web holds the page (web/index.html, web/boot.js) and thunderbolt.zip: the game's Python source,
its shaders and its assets, which the page unpacks inside the browser. The same three files are also
zipped for a host that takes an upload: thunderbolt-web.zip, written beside the output folder (so
dist/thunderbolt-web.zip) unless --zip says where. Nothing here needs more than the standard library.
"""
from __future__ import annotations

import argparse
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGE_DIR = ROOT / "web"
PAGE_FILES = ("index.html", "boot.js")
GAME_BUNDLE = "thunderbolt.zip"
UPLOAD_ZIP = "thunderbolt-web.zip"
BUNDLED_DIRS = ("thunderbolt", "assets")
SKIPPED_DIRS = frozenset({"__pycache__"})
SKIPPED_SUFFIXES = frozenset({".pyc", ".pyo"})
SKIPPED_NAMES = frozenset({".DS_Store"})


class BuildError(RuntimeError):
    pass


def bundled_files(root: Path) -> list[Path]:
    """Every file the game needs at run time, relative to `root`, in a stable order."""
    found: list[Path] = []
    for name in BUNDLED_DIRS:
        top = root / name
        if not top.is_dir():
            raise BuildError(f"missing directory: {top}")
        found.extend(path.relative_to(root) for path in sorted(top.rglob("*")) if _is_bundled(path, root))
    return found


def _is_bundled(path: Path, root: Path) -> bool:
    relative = path.relative_to(root)
    if (not path.is_file() or path.suffix in SKIPPED_SUFFIXES or path.name in SKIPPED_NAMES
            or SKIPPED_DIRS.intersection(relative.parts)):
        return False
    if not path.resolve().is_relative_to(root.resolve()):
        raise BuildError(f"{relative} is a link to a file outside the project; it will not be published")
    return True


def write_zip(target: Path, root: Path, files: list[Path]) -> None:
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for relative in files:
            archive.write(root / relative, relative.as_posix())


def default_upload_zip(out_dir: Path) -> Path:
    return out_dir.parent / UPLOAD_ZIP


def build(out_dir: Path, upload_zip: Path | None = None, root: Path = ROOT, page_dir: Path = PAGE_DIR) -> Path:
    """Write the web folder to `out_dir` and the upload zip to `upload_zip` (by default beside
    `out_dir`, not in it, so the zip is not itself served). Returns out_dir.

    In `out_dir` only the three files a build makes are written or replaced; anything else there is
    left alone and kept out of the upload zip.
    """
    missing = [name for name in PAGE_FILES if not (page_dir / name).is_file()]
    if missing:
        raise BuildError(f"missing page files in {page_dir}: {', '.join(missing)}")
    for name in BUNDLED_DIRS:
        if out_dir.resolve().is_relative_to((root / name).resolve()):
            raise BuildError(f"{out_dir} is inside {name}/, which the build bundles; choose another folder")
    files = bundled_files(root)
    upload_zip = upload_zip or default_upload_zip(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    upload_zip.parent.mkdir(parents=True, exist_ok=True)
    for name in PAGE_FILES:
        shutil.copyfile(page_dir / name, out_dir / name)
    write_zip(out_dir / GAME_BUNDLE, root, files)
    write_zip(upload_zip, out_dir, [Path(name) for name in (*PAGE_FILES, GAME_BUNDLE)])
    return out_dir


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Build the web version of THUNDERBOLT")
    parser.add_argument("--out", type=Path, default=ROOT / "dist" / "web", help="folder to write the build into")
    parser.add_argument("--zip", type=Path, default=None,
                        help=f"where to write the upload zip (default: {UPLOAD_ZIP} beside the output folder)")
    args = parser.parse_args(argv)
    upload_zip = args.zip or default_upload_zip(args.out)
    try:
        out = build(args.out, upload_zip)
    except (BuildError, OSError) as exc:
        print(f"build failed: {exc}", file=sys.stderr)
        return 1
    size_kb = (out / GAME_BUNDLE).stat().st_size / 1024
    print(f"web build in {out} ({GAME_BUNDLE}: {size_kb:.0f} kB); upload zip: {upload_zip}")
    print(f"play it: {sys.executable} -m http.server -d {out}   then open http://localhost:8000")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
