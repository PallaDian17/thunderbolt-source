"""The missiles to choose from (data/missiles.py), each with a shape of its own.

All of them point along +z and end at the same nozzle, so the flame, the smoke and the bomb rack fit
whichever is carried. They are seen from behind for most of a sortie, so what tells them apart is
mostly at the tail: fin count and span, wings, girth and colour.
"""
from __future__ import annotations

from thunderbolt.render import palette as P
from thunderbolt.render.mesh import (Colour, Mesh, box, cone, ellipsoid, extrude, frustum, merge, mirror_x, prism_x,
                                     rotate, rotation_matrix, transform, tube_z)

NOZZLE_END_Z = -2.15           # where the flame starts (play_view.NOZZLE_BEHIND_M)
BODY_TAIL_Z = -1.9
ALONG_Z = rotation_matrix(pitch_deg=90.0)      # turns a part built upright to lie nose-forward


def _nose(radius: float, length: float, z: float, colour: Colour, segments: int = 10) -> Mesh:
    return transform(cone(0, 0, 0, radius, length, colour, segments), ALONG_Z, (0.0, 0.0, z))


def _taper(r_back: float, r_front: float, z: float, length: float, colour: Colour) -> Mesh:
    return transform(frustum(0, 0, 0, r_back, r_front, length, colour, 10), ALONG_Z, (0.0, 0.0, z))


def _nozzle(radius: float) -> Mesh:
    return tube_z(NOZZLE_END_Z, BODY_TAIL_Z, 0.0, 0.0, radius, P.DARK, 8)


def _around(part: Mesh, count: int, start_deg: float = 0.0) -> list[Mesh]:
    """The same part repeated round the body."""
    return [rotate(part, roll=start_deg + i * 360.0 / count) for i in range(count)]


def veteran() -> Mesh:
    """Mk I Bulldog: a stubby iron bomb of a thing with a box tail."""
    body = tube_z(BODY_TAIL_Z, 0.55, 0.0, 0.0, 0.36, P.OLIVE_DARK, 10)
    bands = [tube_z(z, z + 0.12, 0.0, 0.0, 0.375, P.STEEL, 10) for z in (-1.2, -0.2)]
    nose = ellipsoid(0.0, 0.0, 0.55, 0.36, 0.36, 0.45, P.STEEL)
    fins = _around(box(-0.04, 0.3, -1.85, 0.04, 0.62, -0.9, P.OLIVE_DARK), 4)
    box_tail = _around(box(-0.62, 0.58, -1.85, 0.62, 0.62, -1.35, P.PANZER_GREY), 4)
    return merge(body, *bands, nose, _nozzle(0.24), *fins, *box_tail)


def longbow() -> Mesh:
    """Mk III Longbow: long and slim, with glider wings and tanks on the tips."""
    body = tube_z(BODY_TAIL_Z, 1.9, 0.0, 0.0, 0.2, P.NAVY, 10)
    band = tube_z(0.9, 1.1, 0.0, 0.0, 0.212, P.WHITE, 10)
    wing = extrude([(0.18, -0.35), (0.18, 0.5), (1.7, 0.05), (1.7, -0.3)], -0.03, 0.03, P.NAVY_DARK)
    tank = merge(tube_z(-0.45, 0.2, 1.7, 0.0, 0.09, P.SILVER, 8), _shifted_nose(0.09, 0.25, 1.7, 0.2))
    fins = _around(box(-0.025, 0.18, -1.85, 0.025, 0.6, -1.3, P.NAVY_DARK), 4)
    return merge(body, band, _nose(0.2, 1.0, 1.9, P.STEEL), _nozzle(0.14), wing, mirror_x(wing), tank,
                 mirror_x(tank), *fins)


def _shifted_nose(radius: float, length: float, x: float, z: float) -> Mesh:
    return transform(cone(0, 0, 0, radius, length, P.SILVER, 8), ALONG_Z, (x, 0.0, z))


def hammer() -> Mesh:
    """Mk IV Hammer: a thick warhead with a red band on a short body."""
    body = tube_z(BODY_TAIL_Z, -0.15, 0.0, 0.0, 0.3, P.PANZER_GREY, 10)
    shoulder = _taper(0.3, 0.46, -0.15, 0.25, P.DARK)
    warhead = tube_z(0.1, 1.0, 0.0, 0.0, 0.46, P.DARK, 10)
    band = tube_z(0.3, 0.5, 0.0, 0.0, 0.475, P.RED, 10)
    fins = _around(box(-0.05, 0.28, -1.85, 0.05, 0.85, -1.0, P.DARK), 4)
    return merge(body, shoulder, warhead, band, _nose(0.46, 0.6, 1.0, P.STEEL), _nozzle(0.22), *fins)


SWARM_BANDS: tuple[tuple[float, float, Colour], ...] = (
    (BODY_TAIL_Z, -1.3, P.OLIVE), (-1.3, -0.9, P.YELLOW), (-0.9, -0.5, P.DARK), (-0.5, -0.1, P.YELLOW),
    (-0.1, 0.3, P.DARK), (0.3, 0.9, P.OLIVE))


def swarm() -> Mesh:
    """Mk V Swarm: a striped canister that splits along its seams, with eight small fins."""
    canister = [tube_z(z0, z1, 0.0, 0.0, 0.34, colour, 10) for z0, z1, colour in SWARM_BANDS]
    seams = _around(box(-0.02, 0.33, -1.2, 0.02, 0.36, 0.85, P.DARK), 4, start_deg=45.0)
    cap = _taper(0.34, 0.18, 0.9, 0.35, P.STEEL)
    fuze = tube_z(1.25, 1.4, 0.0, 0.0, 0.08, P.DARK, 8)
    fins = _around(box(-0.025, 0.3, -1.85, 0.025, 0.62, -1.25, P.OLIVE_DARK), 8)
    return merge(*canister, *seams, cap, fuze, _nozzle(0.2), *fins)


def arrow() -> Mesh:
    """Mk VI Arrow: a pale needle with swept delta fins set as an X and small canards."""
    body = tube_z(BODY_TAIL_Z, 1.2, 0.0, 0.0, 0.22, P.SILVER, 10)
    stripe = tube_z(0.1, 0.25, 0.0, 0.0, 0.232, P.RED, 10)
    delta = prism_x([(-1.85, 0.2), (-1.85, 0.95), (-0.3, 0.2)], -0.025, 0.025, P.WHITE)
    canard = prism_x([(0.7, 0.2), (0.7, 0.4), (1.1, 0.2)], -0.02, 0.02, P.STEEL)
    return merge(body, stripe, _nose(0.22, 1.5, 1.2, P.DARK), _nozzle(0.16), *_around(delta, 4, start_deg=45.0),
                 *_around(canard, 4))
