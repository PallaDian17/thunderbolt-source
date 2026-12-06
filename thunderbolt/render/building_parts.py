"""Parts every building is assembled from: wall panels, windows, doors and pitched roofs.

A wall faces one of four ways. Openings are flat panels standing a few centimetres proud of the
wall, cheap enough to put on every side, and anything with depth (a sill, a step, a buttress) is a
slab standing out from it. Positions along a wall are x for a front or back wall and z for a side.
"""
from __future__ import annotations

from dataclasses import dataclass

from thunderbolt.render import palette as P
from thunderbolt.render.mesh import Colour, Mesh, Vec3, box, dot, merge, prism_x, prism_z, quad, wedge_x, wedge_z

FRONT, BACK, LEFT, RIGHT = "front", "back", "left", "right"     # -z (towards the approach), +z, -x, +x
OUTWARD: dict[str, Vec3] = {FRONT: (0.0, 0.0, -1.0), BACK: (0.0, 0.0, 1.0), LEFT: (-1.0, 0.0, 0.0),
                            RIGHT: (1.0, 0.0, 0.0)}
ALONG_X, ALONG_Z = "x", "z"         # the way a roof ridge runs

PANEL_PROUD_M = 0.08                # far enough apart that layers do not flicker at a distance
FRAME_PROUD_M = 0.08
GLASS_PROUD_M = 0.16
SHUTTER_PROUD_M = 0.12
FRAME_WIDTH_M = 0.14
SHUTTER_SHARE = 0.45                # of the window's width, each
SILL_DEPTH_M, SILL_HEIGHT_M, SILL_SPREAD_M = 0.26, 0.12, 0.18
STEP_DEPTH_M, STEP_SPREAD_M = 0.7, 0.3
ROOF_THICKNESS_M = 0.22
ROOF_OVERHANG_M = 0.5


@dataclass(frozen=True)
class Wall:
    """A wall face: the way it looks out, and the z (front, back) or x (left, right) it stands at."""
    side: str
    at: float

    def __post_init__(self) -> None:
        if self.side not in OUTWARD:
            raise ValueError(f"wall side must be one of {sorted(OUTWARD)}, got {self.side!r}")

    @property
    def sign(self) -> float:
        return -1.0 if self.side in (FRONT, LEFT) else 1.0

    def point(self, along: float, y: float, proud: float = 0.0) -> Vec3:
        depth = self.at + self.sign * proud
        return (along, y, depth) if self.side in (FRONT, BACK) else (depth, y, along)


def panel(wall: Wall, a0: float, y0: float, a1: float, y1: float, colour: Colour,
          proud: float = PANEL_PROUD_M) -> Mesh:
    """A flat rectangle standing `proud` of the wall and facing out of it."""
    if a1 <= a0 or y1 <= y0:
        raise ValueError(f"panel must have a positive size, got {a0}..{a1} by {y0}..{y1}")
    corners = [wall.point(a, y, proud) for a, y in ((a0, y0), (a1, y0), (a1, y1), (a0, y1))]
    mesh = quad(*corners, colour)
    if dot(mesh.normals[0], OUTWARD[wall.side]) > 0:
        return mesh
    return quad(*reversed(corners), colour)


def slab(wall: Wall, a0: float, y0: float, a1: float, y1: float, depth: float, colour: Colour,
         top: Colour | None = None) -> Mesh:
    """A block standing `depth` out from the wall: a sill, a step, a porch floor, a buttress."""
    near, far = sorted((wall.at, wall.at + wall.sign * depth))
    if wall.side in (FRONT, BACK):
        return box(a0, y0, near, a1, y1, far, colour, top=top)
    return box(near, y0, a0, far, y1, a1, colour, top=top)


def window(wall: Wall, centre: float, sill_y: float, width: float, height: float, sill: bool = True,
           shutters: Colour | None = None, frame: Colour = P.WINDOW_FRAME, glass: Colour = P.WINDOW) -> Mesh:
    """Dark glass in a pale frame, with an optional stone sill and a pair of open shutters."""
    a0, a1 = centre - width / 2, centre + width / 2
    parts = [panel(wall, a0 - FRAME_WIDTH_M, sill_y - FRAME_WIDTH_M, a1 + FRAME_WIDTH_M, sill_y + height + FRAME_WIDTH_M,
                   frame, FRAME_PROUD_M),
             panel(wall, a0, sill_y, a1, sill_y + height, glass, GLASS_PROUD_M)]
    if shutters is not None:
        leaf = width * SHUTTER_SHARE
        parts += [panel(wall, a0 - FRAME_WIDTH_M - leaf, sill_y, a0 - FRAME_WIDTH_M, sill_y + height, shutters,
                        SHUTTER_PROUD_M),
                  panel(wall, a1 + FRAME_WIDTH_M, sill_y, a1 + FRAME_WIDTH_M + leaf, sill_y + height, shutters,
                        SHUTTER_PROUD_M)]
    if sill:
        parts.append(slab(wall, a0 - SILL_SPREAD_M, sill_y - FRAME_WIDTH_M - SILL_HEIGHT_M, a1 + SILL_SPREAD_M,
                          sill_y - FRAME_WIDTH_M, SILL_DEPTH_M, frame))
    return merge(*parts)


def windows(wall: Wall, centres: tuple[float, ...], sill_y: float, width: float, height: float,
            sill: bool = False, shutters: Colour | None = None, frame: Colour = P.WINDOW_FRAME) -> Mesh:
    """A row of identical windows."""
    return merge(*[window(wall, c, sill_y, width, height, sill, shutters, frame) for c in centres])


def door(wall: Wall, centre: float, width: float, height: float, floor_y: float = 0.0,
         colour: Colour = P.TIMBER, frame: Colour = P.WINDOW_FRAME, step: Colour = P.CONCRETE_DARK) -> Mesh:
    """A door leaf in a frame. A raised floor gets a step down to the ground."""
    a0, a1 = centre - width / 2, centre + width / 2
    parts = [panel(wall, a0 - FRAME_WIDTH_M, floor_y, a1 + FRAME_WIDTH_M, floor_y + height + FRAME_WIDTH_M, frame,
                   FRAME_PROUD_M),
             panel(wall, a0, floor_y, a1, floor_y + height, colour, GLASS_PROUD_M)]
    if floor_y > 0.0:
        parts.append(slab(wall, a0 - STEP_SPREAD_M, 0.0, a1 + STEP_SPREAD_M, floor_y, STEP_DEPTH_M, step))
    return merge(*parts)


def spaced(a0: float, a1: float, count: int) -> tuple[float, ...]:
    """Centres of `count` equal bays along a wall, half a bay clear of each corner."""
    if count < 1:
        raise ValueError(f"count must be at least 1, got {count}")
    bay = (a1 - a0) / count
    return tuple(a0 + bay * (i + 0.5) for i in range(count))


def _roof_slab(eave: float, middle: float, eave_y: float, ridge_y: float, overhang: float) -> list[tuple[float, float]]:
    """Outline of one roof slope, across the ridge: from below the eave, out past the wall, up to the ridge."""
    outward = -1.0 if eave < middle else 1.0
    drop = overhang * (ridge_y - eave_y) / abs(middle - eave)
    low = (eave + outward * overhang, eave_y - drop)
    return [low, (middle, ridge_y), (middle, ridge_y + ROOF_THICKNESS_M), (low[0], low[1] + ROOF_THICKNESS_M)]


def gable_roof(x0: float, z0: float, x1: float, z1: float, eave_y: float, ridge_y: float, colour: Colour,
               gable: Colour, overhang: float = ROOF_OVERHANG_M, ridge: str = ALONG_X) -> Mesh:
    """A pitched roof over walls x0..x1 by z0..z1: wall-coloured gable ends under two overhanging slopes."""
    if ridge_y <= eave_y:
        raise ValueError(f"ridge must stand above the eaves, got ridge {ridge_y} and eaves {eave_y}")
    if ridge == ALONG_X:
        middle = (z0 + z1) / 2
        slopes = [prism_x(_roof_slab(z, middle, eave_y, ridge_y, overhang), x0 - overhang, x1 + overhang, colour)
                  for z in (z0, z1)]
        return merge(wedge_x(x0, eave_y, z0, x1, ridge_y, z1, gable), *slopes)
    middle = (x0 + x1) / 2
    slopes = [prism_z(_roof_slab(x, middle, eave_y, ridge_y, overhang), z0 - overhang, z1 + overhang, colour)
              for x in (x0, x1)]
    return merge(wedge_z(x0, eave_y, z0, x1, ridge_y, z1, gable), *slopes)


def lean_to_roof(wall: Wall, a0: float, a1: float, high_y: float, low_y: float, reach: float,
                 colour: Colour) -> Mesh:
    """A single slope falling away from the wall, `reach` metres out."""
    if reach <= 0.0 or high_y <= low_y:
        raise ValueError(f"lean-to must reach out and fall away, got reach {reach} from {high_y} down to {low_y}")
    near, far = wall.at, wall.at + wall.sign * reach
    outline = [(near, high_y), (far, low_y), (far, low_y + ROOF_THICKNESS_M), (near, high_y + ROOF_THICKNESS_M)]
    if wall.side in (FRONT, BACK):
        return prism_x(outline, a0, a1, colour)
    return prism_z(outline, a0, a1, colour)
