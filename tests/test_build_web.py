"""The web build tool: what goes into the bundle, what a build writes, and what it leaves alone."""
from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from tools import build_web as bw


def _project(tmp_path: Path) -> tuple[Path, Path]:
    """A tiny stand-in project: the two bundled folders and a page folder."""
    root = tmp_path / "project"
    (root / "thunderbolt" / "gpu" / "__pycache__").mkdir(parents=True)
    (root / "assets" / "sprites").mkdir(parents=True)
    (root / "thunderbolt" / "app.py").write_text("APP = 1\n")
    (root / "thunderbolt" / "gpu" / "sky.wgsl").write_text("// sky\n")
    (root / "thunderbolt" / "gpu" / "__pycache__" / "sky.cpython-313.pyc").write_bytes(b"\x00")
    (root / "thunderbolt" / "stale.pyc").write_bytes(b"\x00")
    (root / "assets" / ".DS_Store").write_bytes(b"\x00")
    (root / "assets" / "sprites" / "truck.png").write_bytes(b"png")
    (root / "tests").mkdir()
    (root / "tests" / "test_app.py").write_text("")
    page = root / "web"
    page.mkdir()
    (page / "index.html").write_text("<!doctype html>")
    (page / "boot.js").write_text("// boot")
    return root, page


def test_the_bundle_holds_the_game_and_its_assets_and_nothing_else(tmp_path):
    # Arrange
    root, _ = _project(tmp_path)

    # Act
    files = [path.as_posix() for path in bw.bundled_files(root)]

    # Assert: source, shaders and assets; no caches, no Finder litter, no tests
    assert files == ["thunderbolt/app.py", "thunderbolt/gpu/sky.wgsl", "assets/sprites/truck.png"]


def test_a_project_without_one_of_the_bundled_folders_is_refused(tmp_path):
    # Arrange
    root, _ = _project(tmp_path)
    (root / "assets" / "sprites" / "truck.png").unlink()
    (root / "assets" / ".DS_Store").unlink()
    (root / "assets" / "sprites").rmdir()
    (root / "assets").rmdir()

    # Act / Assert
    with pytest.raises(bw.BuildError, match="assets"):
        bw.bundled_files(root)


def test_a_build_writes_the_page_the_game_bundle_and_the_upload_zip(tmp_path):
    # Arrange
    root, page = _project(tmp_path)
    out = tmp_path / "dist" / "web"

    # Act
    returned = bw.build(out, root=root, page_dir=page)

    # Assert
    assert returned == out
    assert sorted(path.name for path in out.iterdir()) == ["boot.js", "index.html", bw.GAME_BUNDLE]
    assert (out / "index.html").read_text() == "<!doctype html>"
    with zipfile.ZipFile(out / bw.GAME_BUNDLE) as bundle:
        assert sorted(bundle.namelist()) == ["assets/sprites/truck.png", "thunderbolt/app.py",
                                             "thunderbolt/gpu/sky.wgsl"]
        assert bundle.read("thunderbolt/app.py") == b"APP = 1\n"
    with zipfile.ZipFile(out.parent / bw.UPLOAD_ZIP) as upload:
        assert sorted(upload.namelist()) == ["boot.js", "index.html", bw.GAME_BUNDLE]


def test_a_build_leaves_other_files_in_the_folder_alone_and_out_of_the_upload(tmp_path):
    # Arrange: someone keeps a note in the output folder
    root, page = _project(tmp_path)
    out = tmp_path / "dist" / "web"
    out.mkdir(parents=True)
    (out / "notes.txt").write_text("mine")

    # Act
    bw.build(out, root=root, page_dir=page)

    # Assert
    assert (out / "notes.txt").read_text() == "mine"
    with zipfile.ZipFile(out.parent / bw.UPLOAD_ZIP) as upload:
        assert "notes.txt" not in upload.namelist()


def test_building_twice_replaces_the_earlier_build(tmp_path):
    # Arrange
    root, page = _project(tmp_path)
    out = tmp_path / "dist" / "web"
    bw.build(out, root=root, page_dir=page)
    (root / "thunderbolt" / "app.py").write_text("APP = 2\n")

    # Act
    bw.build(out, root=root, page_dir=page)

    # Assert
    with zipfile.ZipFile(out / bw.GAME_BUNDLE) as bundle:
        assert bundle.read("thunderbolt/app.py") == b"APP = 2\n"


def test_a_missing_page_file_stops_the_build_before_anything_is_written(tmp_path):
    # Arrange
    root, page = _project(tmp_path)
    (page / "boot.js").unlink()
    out = tmp_path / "dist" / "web"

    # Act / Assert
    with pytest.raises(bw.BuildError, match="boot.js"):
        bw.build(out, root=root, page_dir=page)
    assert not out.exists()


def test_the_command_reports_a_failed_build_and_returns_an_error_code(tmp_path, capsys):
    # Arrange: the output folder cannot be made, because a file is in the way
    (tmp_path / "in_the_way").write_text("")

    # Act
    code = bw.main(["--out", str(tmp_path / "in_the_way" / "web")])

    # Assert
    assert code == 1
    assert "build failed" in capsys.readouterr().err


def test_the_command_builds_the_real_game_and_says_where(tmp_path, capsys):
    # Act
    code = bw.main(["--out", str(tmp_path / "web")])

    # Assert: the real project builds, and the bundle carries the browser entry point and the shaders
    assert code == 0
    assert "web build in" in capsys.readouterr().out
    with zipfile.ZipFile(tmp_path / "web" / bw.GAME_BUNDLE) as bundle:
        names = bundle.namelist()
    assert "thunderbolt/web_main.py" in names
    assert any(name.endswith(".wgsl") for name in names)
    assert not any("__pycache__" in name or name.endswith(".pyc") for name in names)


# --- from the review ------------------------------------------------------------------------------
def test_the_upload_zip_goes_where_it_is_told(tmp_path):
    # Arrange
    root, page = _project(tmp_path)
    out = tmp_path / "dist" / "web"
    wanted = tmp_path / "elsewhere" / "game.zip"

    # Act
    bw.build(out, upload_zip=wanted, root=root, page_dir=page)

    # Assert
    assert wanted.is_file()
    assert not (out.parent / bw.UPLOAD_ZIP).exists()


@pytest.mark.parametrize("inside", ["thunderbolt/web", "assets"])
def test_a_build_into_a_folder_it_bundles_is_refused(tmp_path, inside):
    # Arrange: the output would end up inside the next build's own bundle
    root, page = _project(tmp_path)

    # Act / Assert
    with pytest.raises(bw.BuildError, match="inside"):
        bw.build(root / inside, root=root, page_dir=page)
    assert not (root / inside / bw.GAME_BUNDLE).exists()


def test_a_link_that_leads_out_of_the_project_is_not_bundled(tmp_path):
    # Arrange
    root, _ = _project(tmp_path)
    outside = tmp_path / "private.txt"
    outside.write_text("not the game's")
    (root / "assets" / "borrowed.txt").symlink_to(outside)

    # Act / Assert
    with pytest.raises(bw.BuildError, match="outside"):
        bw.bundled_files(root)
