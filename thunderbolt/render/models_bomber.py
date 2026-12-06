"""The bomber the missile is dropped from: a twin-engined medium bomber with a rack under its belly.

Its nose points along +z and its origin is the middle of the fuselage. The missile hangs RACK_DROP_M
below that, under the rack. The propellers are a model of their own so they can turn.
"""
from __future__ import annotations

from thunderbolt.render import palette as P
from thunderbolt.render.mesh import (Colour, Mesh, box, cone, ellipsoid, extrude, frustum, merge, mirror_x, prism_x,
                                     prism_z, rotate, rotation_matrix, sphere, transform, tube_z)

TOP = P.OLIVE
TOP_DARK = P.OLIVE_DARK
BELLY: Colour = (150, 164, 172)            # the pale underside
ALONG_Z = rotation_matrix(pitch_deg=90.0)  # turns a part built upright to lie nose-forward

FUSELAGE_RADIUS_M = 1.3
NOSE_Z, TAIL_Z = 6.0, -11.5                # where the glazed nose starts and the fuselage ends
WAIST_Z = -3.0                             # aft of this the fuselage tapers to the tail
TAIL_RADIUS_M = 0.5
RACK_DROP_M = 2.0                          # the missile's centreline hangs this far below the bomber's
RACK_BOTTOM_Y = -1.7
REAR_BRACE_Z, FRONT_BRACE_Z = -0.7, 0.35     # where the two cross braces sit along the missile

WING_ROOT_X, WING_TIP_X = 1.0, 14.0
WING_ROOT_Z = (-1.6, 3.0)                  # trailing and leading edge at the root
WING_TIP_Z = (0.3, 2.3)
WING_Y = (0.05, 0.45)                      # underside and top of the wing
WING_DIHEDRAL_DEG = 4.0
STRIPES: tuple[tuple[float, float, Colour], ...] = ((6.9, 7.5, P.WHITE), (7.5, 8.1, P.DARK), (8.1, 8.7, P.WHITE))
STRIPE_PROUD_M = 0.02

ENGINE_X, ENGINE_Y = 4.6, 0.2
COWL_FRONT_Z = 4.3
PROPELLER_HUBS: tuple[tuple[float, float, float], ...] = ((-ENGINE_X, ENGINE_Y, COWL_FRONT_Z),
                                                         (ENGINE_X, ENGINE_Y, COWL_FRONT_Z))
BLADE_COUNT = 3
BLADE_LENGTH_M = 1.95
BLADE_CHORD_M = 0.3


def _lying(part: Mesh, x: float, y: float, z: float) -> Mesh:
    return transform(part, ALONG_Z, (x, y, z))


def wing_chord(x: float) -> float:
    """How deep the wing is, front to back, at a distance x out from the centreline."""
    trailing, leading = _wing_edges(x)
    return leading - trailing


def _wing_edges(x: float) -> tuple[float, float]:
    if not WING_ROOT_X <= x <= WING_TIP_X:
        raise ValueError(f"the wing runs from {WING_ROOT_X} to {WING_TIP_X} m out, not {x}")
    t = (x - WING_ROOT_X) / (WING_TIP_X - WING_ROOT_X)
    return (WING_ROOT_Z[0] + (WING_TIP_Z[0] - WING_ROOT_Z[0]) * t, WING_ROOT_Z[1] + (WING_TIP_Z[1] - WING_ROOT_Z[1]) * t)


def _wing_strip(x0: float, x1: float, colour: Colour, top: Colour, proud: float = 0.0) -> Mesh:
    """The piece of the right wing between two distances out, following its taper."""
    (t0, l0), (t1, l1) = _wing_edges(x0), _wing_edges(x1)
    outline = [(x0, t0 - proud), (x0, l0 + proud), (x1, l1 + proud), (x1, t1 - proud)]
    return extrude(outline, WING_Y[0] - proud, WING_Y[1] + proud, colour, top=top)


def _wing() -> Mesh:
    stripes = [_wing_strip(x0, x1, colour, colour, STRIPE_PROUD_M) for x0, x1, colour in STRIPES]
    return rotate(merge(_wing_strip(WING_ROOT_X, WING_TIP_X, BELLY, TOP), *stripes), roll=WING_DIHEDRAL_DEG)


def _engine() -> Mesh:
    nacelle = tube_z(-1.2, 3.7, ENGINE_X, ENGINE_Y, 0.85, TOP_DARK, 10)
    fairing = _lying(frustum(0, 0, 0, 0.3, 0.85, 2.4, TOP_DARK, 10), ENGINE_X, ENGINE_Y, -3.6)
    cowl = tube_z(3.7, COWL_FRONT_Z, ENGINE_X, ENGINE_Y, 0.92, P.DARK, 10)
    intake = box(ENGINE_X - 0.25, ENGINE_Y + 0.8, 2.2, ENGINE_X + 0.25, ENGINE_Y + 1.05, 3.9, P.DARK)
    return merge(nacelle, fairing, cowl, intake)


def _fuselage() -> Mesh:
    centre = tube_z(WAIST_Z, NOSE_Z, 0.0, 0.0, FUSELAGE_RADIUS_M, TOP, 12)
    tail = _lying(frustum(0, 0, 0, TAIL_RADIUS_M, FUSELAGE_RADIUS_M, WAIST_Z - TAIL_Z, TOP, 12), 0.0, 0.0, TAIL_Z)
    belly = prism_z([(-1.0, -0.95), (1.0, -0.95), (0.62, -1.38), (-0.62, -1.38)], WAIST_Z, NOSE_Z - 0.4, BELLY)
    nose = ellipsoid(0.0, -0.05, NOSE_Z, 1.27, 1.24, 2.4, P.GLASS)
    frame = tube_z(NOSE_Z - 0.1, NOSE_Z + 0.08, 0.0, 0.0, FUSELAGE_RADIUS_M + 0.04, P.DARK, 12)
    cockpit = ellipsoid(0.0, 1.1, 3.6, 0.8, 0.62, 1.8, P.GLASS)
    turret = sphere(0.0, 1.3, -2.2, 0.55, P.GLASS)
    return merge(centre, tail, belly, nose, frame, cockpit, turret)


def _tail() -> Mesh:
    plane = extrude([(-4.4, -11.2), (-4.4, -9.7), (0.0, -8.6), (4.4, -9.7), (4.4, -11.2)], 0.55, 0.75, BELLY, top=TOP)
    fin = prism_x([(-11.5, -0.2), (-11.7, 1.2), (-11.1, 2.3), (-10.1, 2.4), (-9.3, 1.3), (-9.5, -0.2)], 4.3, 4.5, TOP)
    rudder = prism_x([(-11.52, 0.1), (-11.72, 1.2), (-11.3, 1.9), (-11.0, 1.9), (-11.0, 0.1)], 4.28, 4.52, P.RED)
    return merge(plane, fin, rudder, mirror_x(fin), mirror_x(rudder))


def _rack() -> Mesh:
    """What the missile hangs from: a beam under the belly and two cross braces that sit on the missile."""
    beam = box(-0.12, -1.62, -1.2, 0.12, -1.36, 1.0, P.DARK)
    braces = [box(-0.34, RACK_BOTTOM_Y, z, 0.34, -1.6, z + 0.15, P.STEEL) for z in (REAR_BRACE_Z, FRONT_BRACE_Z)]
    return merge(beam, *braces)


def bomber() -> Mesh:
    wing, engine = _wing(), _engine()
    return merge(_fuselage(), wing, mirror_x(wing), engine, mirror_x(engine), _tail(), _rack())


def propeller() -> Mesh:
    """Three blades and a spinner about the origin, turning in the x-y plane; the spinner points along +z."""
    half, tip = BLADE_CHORD_M / 2.0, BLADE_LENGTH_M - 0.22
    blade = merge(box(-half, 0.2, -0.05, half, tip, 0.05, P.DARK),
                  box(-half, tip, -0.05, half, BLADE_LENGTH_M, 0.05, P.YELLOW))
    blades = [rotate(blade, roll=i * 360.0 / BLADE_COUNT) for i in range(BLADE_COUNT)]
    spinner = _lying(cone(0, 0, 0, 0.34, 0.75, P.STEEL, 10), 0.0, 0.0, -0.1)
    return merge(*blades, spinner)
