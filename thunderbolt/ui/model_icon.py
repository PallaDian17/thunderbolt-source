"""A flat picture of a 3D model seen from the side, for menus: the real mesh, so it always matches the game."""
from __future__ import annotations

from dataclasses import dataclass

import pygame

from thunderbolt.render.mesh import Colour, Mesh, centroid, dot, normalize

LIGHT = normalize((-0.55, 0.75, 0.35))     # from the viewer's side, above and a little ahead
AMBIENT = 0.45
SUPERSAMPLE = 3                            # drawn this many times too big, then smoothed down
MARGIN_PX = 3


@dataclass(frozen=True)
class Polygon:
    points: tuple[tuple[float, float], ...]    # model units: (along the nose, up)
    colour: Colour
    depth: float                               # how far from the viewer; the far ones are painted first


def _lit(colour: Colour, normal: tuple[float, float, float]) -> Colour:
    k = AMBIENT + (1.0 - AMBIENT) * max(0.0, dot(normal, LIGHT))
    return tuple(min(255, int(c * k)) for c in colour)


def side_polygons(mesh: Mesh) -> tuple[Polygon, ...]:
    """The faces turned toward a viewer standing off the model's left side, far ones first."""
    seen = [Polygon(tuple((mesh.vertices[i][2], mesh.vertices[i][1]) for i in face.indices), _lit(face.colour, n),
                    centroid(mesh.vertices, face.indices)[0])
            for face, n in zip(mesh.faces, mesh.normals) if n[0] < 0.0]
    return tuple(sorted(seen, key=lambda p: p.depth, reverse=True))


def side_view(mesh: Mesh, size: tuple[int, int]) -> pygame.Surface:
    """The model from the side, nose to the right, scaled to fill a transparent surface of `size`."""
    width, height = size
    if width <= 2 * MARGIN_PX or height <= 2 * MARGIN_PX:
        raise ValueError(f"cannot draw a model picture {width} x {height}")
    polygons = side_polygons(mesh)
    big = pygame.Surface((width * SUPERSAMPLE, height * SUPERSAMPLE), pygame.SRCALPHA)
    if not polygons:
        return pygame.transform.smoothscale(big, size)
    along = [p[0] for poly in polygons for p in poly.points]
    up = [p[1] for poly in polygons for p in poly.points]
    span = max(max(along) - min(along), 1e-6), max(max(up) - min(up), 1e-6)
    scale = SUPERSAMPLE * min((width - 2 * MARGIN_PX) / span[0], (height - 2 * MARGIN_PX) / span[1])
    mid = (max(along) + min(along)) / 2.0, (max(up) + min(up)) / 2.0
    centre = big.get_width() / 2.0, big.get_height() / 2.0
    for poly in polygons:
        points = [(centre[0] + (a - mid[0]) * scale, centre[1] - (u - mid[1]) * scale) for a, u in poly.points]
        pygame.draw.polygon(big, poly.colour, points)
    return pygame.transform.smoothscale(big, size)
