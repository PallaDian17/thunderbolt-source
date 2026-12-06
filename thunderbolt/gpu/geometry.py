"""Turns render.mesh meshes into GPU vertex arrays (smooth across soft edges) and packs them into one atlas."""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from thunderbolt.render.mesh import Mesh, Vec3, dot, normalize

VERTEX_FLOATS = 12   # pos3, normal3, colour3, specular, emissive, pad
VERTEX_STRIDE = VERTEX_FLOATS * 4
CREASE_COS = math.cos(math.radians(50.0))   # edges sharper than this stay hard


def _corner_normals(mesh: Mesh) -> list[dict[int, Vec3]]:
    """For every face, the shading normal at each of its vertices.

    Faces that meet at a vertex at less than the crease angle share an averaged normal there, so
    hulls, crowns and barrels shade as curves. Sharper edges (a roof ridge, a box corner) stay crisp.
    """
    faces_at: dict[int, list[int]] = {}
    for f, face in enumerate(mesh.faces):
        for i in face.indices:
            faces_at.setdefault(i, []).append(f)
    out: list[dict[int, Vec3]] = []
    for f, face in enumerate(mesh.faces):
        own = mesh.normals[f]
        corners: dict[int, Vec3] = {}
        for i in face.indices:
            near = [mesh.normals[g] for g in faces_at[i] if dot(own, mesh.normals[g]) >= CREASE_COS]
            corners[i] = normalize((sum(n[0] for n in near), sum(n[1] for n in near), sum(n[2] for n in near)))
        out.append(corners)
    return out


def flatten(mesh: Mesh, specular: float = 0.25, emissive: float = 0.0) -> np.ndarray:
    """Fan-triangulate every face with crease-smoothed normals. Returns (n*3, VERTEX_FLOATS) float32."""
    rows: list[list[float]] = []
    for face, corners in zip(mesh.faces, _corner_normals(mesh)):
        idx = face.indices
        r, g, b = (c / 255.0 for c in face.colour)
        for k in range(1, len(idx) - 1):
            for i in (idx[0], idx[k], idx[k + 1]):
                x, y, z = mesh.vertices[i]
                nx, ny, nz = corners[i]
                rows.append([x, y, z, nx, ny, nz, r, g, b, specular, emissive, 0.0])
    if not rows:
        return np.zeros((0, VERTEX_FLOATS), dtype=np.float32)
    return np.asarray(rows, dtype=np.float32)


@dataclass(frozen=True)
class AtlasRange:
    first_vertex: int
    vertex_count: int
    radius: float


@dataclass(frozen=True)
class MeshAtlas:
    vertices: np.ndarray                 # (N, VERTEX_FLOATS) float32
    ranges: dict[str, AtlasRange]

    @staticmethod
    def build(meshes: dict[str, Mesh], materials: dict[str, tuple[float, float]] | None = None) -> "MeshAtlas":
        parts = []
        ranges: dict[str, AtlasRange] = {}
        first = 0
        for key, mesh in meshes.items():
            spec, emis = (materials or {}).get(key, (0.25, 0.0))
            arr = flatten(mesh, spec, emis)
            ranges[key] = AtlasRange(first, len(arr), mesh.radius)
            parts.append(arr)
            first += len(arr)
        verts = np.concatenate(parts) if parts else np.zeros((0, VERTEX_FLOATS), dtype=np.float32)
        return MeshAtlas(verts, ranges)

    @property
    def nbytes(self) -> int:
        return int(self.vertices.nbytes)
