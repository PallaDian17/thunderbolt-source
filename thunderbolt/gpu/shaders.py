"""Loads WGSL sources from disk, prefixing each with the shared frame uniforms."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

SHADER_DIR = Path(__file__).parent / "shaders"


class ShaderError(RuntimeError):
    pass


STANDALONE = frozenset({"shadow"})      # shaders with their own bindings, not the shared frame block


@lru_cache(maxsize=None)
def source(name: str) -> str:
    paths = [SHADER_DIR / f"{name}.wgsl"] if name in STANDALONE else [SHADER_DIR / "common.wgsl", SHADER_DIR / f"{name}.wgsl"]
    try:
        return "\n".join(path.read_text(encoding="utf-8") for path in paths)
    except OSError as exc:
        raise ShaderError(f"cannot read shader '{name}': {exc}") from exc
