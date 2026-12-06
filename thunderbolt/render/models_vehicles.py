"""Vehicles, aircraft and ships. Long axis along +x (nose +x) for ground/sea units; aircraft nose +z."""
from __future__ import annotations

from thunderbolt.render import palette as P
from thunderbolt.render.mesh import (Mesh, box, cone, cylinder, ellipsoid, extrude, merge, rotate, transform,
                                     translate, tube_x, tube_z, wedge_x, wedge_z, rotation_matrix)


def _wheels(xs: tuple[float, ...], half_track: float, r: float = 0.55, width: float = 0.4) -> Mesh:
    parts = []
    for x in xs:
        for side in (-1, 1):
            z0 = side * half_track - width / 2
            parts.append(tube_z(z0, z0 + width, x, r, r, P.RUBBER, 8))
    return merge(*parts)


def missile() -> Mesh:
    body = tube_z(-1.9, 1.1, 0.0, 0.0, 0.27, P.OLIVE, 10)
    band = tube_z(0.2, 0.5, 0.0, 0.0, 0.285, P.YELLOW, 10)
    nose = transform(cone(0, 0, 0, 0.27, 0.9, P.STEEL, 10), rotation_matrix(pitch_deg=90.0), (0.0, 0.0, 1.1))
    nozzle = tube_z(-2.15, -1.9, 0.0, 0.0, 0.18, P.DARK, 8)
    fins = []
    for yaw in (0, 90, 180, 270):
        fin = box(-0.03, 0.25, -1.85, 0.03, 0.75, -1.1, P.OLIVE_DARK)
        fins.append(rotate(fin, roll=yaw))
    return merge(body, band, nose, nozzle, *fins)


def fighter() -> Mesh:
    fuselage = tube_z(-4.0, 3.2, 0.0, 0.0, 0.65, P.PANZER_GREY, 8)
    nose = transform(cone(0, 0, 0, 0.65, 1.3, P.DARK, 8), rotation_matrix(pitch_deg=90.0), (0.0, 0.0, 3.2))
    wing = box(-5.8, -0.15, -0.8, 5.8, 0.15, 1.4, P.PANZER_GREY)
    canopy = ellipsoid(0.0, 0.7, 0.4, 0.5, 0.45, 1.1, P.GLASS)
    tail = box(-2.0, 0.0, -4.0, 2.0, 0.2, -2.8, P.PANZER_GREY)
    fin = box(-0.12, 0.3, -4.0, 0.12, 1.8, -2.6, P.PANZER_GREY)
    return merge(fuselage, nose, wing, canopy, tail, fin)


def truck() -> Mesh:
    chassis = box(-3.3, 0.55, -1.1, 3.4, 1.0, 1.1, P.DARK)
    cab = box(1.4, 1.0, -1.15, 3.3, 2.7, 1.15, P.OLIVE)
    bonnet = box(3.3, 1.0, -1.0, 4.4, 1.9, 1.0, P.OLIVE)
    bed = box(-3.4, 1.0, -1.25, 1.2, 2.9, 1.25, P.CANVAS)
    return merge(chassis, cab, bonnet, bed, _wheels((-2.2, -1.0, 3.2), 1.2))


def halftrack() -> Mesh:
    chassis = box(-3.4, 0.5, -1.2, 3.4, 1.0, 1.2, P.PANZER_GREY)
    bonnet = box(1.8, 1.0, -1.0, 3.6, 1.9, 1.0, P.PANZER_GREY)
    bed = box(-3.4, 1.0, -1.3, 1.8, 2.3, 1.3, P.PANZER_GREY)
    tracks = merge(box(-3.3, 0.0, -1.6, 1.4, 1.1, -1.1, P.DARK), box(-3.3, 0.0, 1.1, 1.4, 1.1, 1.6, P.DARK))
    gun = tube_x(0.0, 2.0, 2.6, 0.0, 0.08, P.DARK, 6)
    return merge(chassis, bonnet, bed, tracks, gun, _wheels((3.0,), 1.2, 0.5))


def tank(colour=P.DUNKELGELB) -> Mesh:
    hull = box(-3.4, 0.6, -1.6, 3.4, 1.7, 1.6, colour)
    glacis = wedge_x(3.4, 0.6, -1.6, 4.2, 1.7, 1.6, colour)
    tracks = merge(box(-3.6, 0.0, -2.0, 3.6, 1.2, -1.5, P.DARK), box(-3.6, 0.0, 1.5, 3.6, 1.2, 2.0, P.DARK))
    turret = extrude([(-1.4, -1.2), (1.0, -1.2), (1.5, 0.0), (1.0, 1.2), (-1.4, 1.2)], 1.7, 2.6, colour)
    barrel = tube_x(1.4, 5.4, 2.15, 0.0, 0.13, P.DARK, 6)
    return merge(hull, glacis, tracks, turret, barrel)


def train() -> Mesh:
    loco_frame = box(-16.5, 0.7, -1.4, -6.0, 1.3, 1.4, P.DARK)
    boiler = tube_x(-16.0, -9.0, 2.3, 0.0, 1.15, P.SOOT, 10)
    cab = box(-9.0, 1.3, -1.5, -6.2, 3.8, 1.5, P.SOOT)
    chimney = cylinder(-15.0, 3.2, 0.0, 0.35, 1.2, P.DARK, 8)
    dome = cylinder(-12.0, 3.3, 0.0, 0.5, 0.5, P.SOOT, 8)
    cars = []
    for x0, x1, colour in ((-5.2, 1.6, P.OLIVE_DARK), (2.2, 9.0, P.PANZER_GREY), (9.6, 16.4, P.OLIVE_DARK)):
        cars.append(box(x0, 1.3, -1.4, x1, 3.6, 1.4, colour))
        cars.append(box(x0, 0.7, -1.2, x1, 1.3, 1.2, P.DARK))
    wheels = _wheels((-15.0, -12.5, -10.0, -7.5, -3.5, 0.0, 3.8, 7.4, 11.2, 14.8), 1.3, 0.6, 0.3)
    return merge(loco_frame, boiler, cab, chimney, dome, *cars, wheels)


def _hull(length: float, beam: float, height: float, colour) -> Mesh:
    h = length / 2
    b = beam / 2
    pts = [(-h, -b * 0.7), (-h * 0.85, -b), (h * 0.55, -b), (h, 0.0), (h * 0.55, b), (-h * 0.85, b), (-h, b * 0.7)]
    return extrude(pts, -1.5, height, colour, top=P.DECK)


def ship() -> Mesh:
    hull = _hull(28.0, 7.0, 2.8, P.NAVY_DARK)
    house = box(-8.0, 2.8, -2.6, -1.0, 6.0, 2.6, P.NAVY)
    bridge = box(-6.5, 6.0, -2.0, -2.5, 7.8, 2.0, P.NAVY)
    funnel = cylinder(-4.5, 7.8, 0.0, 0.9, 2.6, P.DARK, 8)
    hatches = merge(box(1.0, 2.8, -1.8, 5.0, 3.4, 1.8, P.DECK_DARK), box(6.5, 2.8, -1.6, 10.0, 3.3, 1.6, P.DECK_DARK))
    mast = cylinder(8.0, 2.8, 0.0, 0.15, 7.0, P.DARK, 6)
    return merge(hull, house, bridge, funnel, hatches, mast)


def _turret(x: float, y: float, barrels: int = 2) -> Mesh:
    base = cylinder(x, y, 0.0, 2.4, 1.6, P.NAVY, 10)
    guns = [tube_x(x + 1.0, x + 8.5, y + 1.1, z, 0.22, P.DARK, 6) for z in ((-0.7, 0.7) if barrels == 2 else (0.0,))]
    return merge(base, *guns)


def battleship() -> Mesh:
    hull = _hull(48.0, 9.0, 3.0, P.NAVY_DARK)
    belt = box(-20.0, 1.0, -4.6, 14.0, 2.2, 4.6, P.NAVY)
    tower = merge(box(-5.0, 3.0, -3.2, 3.0, 8.0, 3.2, P.NAVY), box(-3.5, 8.0, -2.2, 1.5, 12.5, 2.2, P.NAVY),
                  cylinder(-1.0, 12.5, 0.0, 0.5, 5.0, P.DARK, 6))
    funnel = cylinder(-9.0, 3.0, 0.0, 1.3, 5.0, P.DARK, 8)
    turrets = merge(_turret(8.0, 3.0), _turret(15.0, 3.0), transform(_turret(0.0, 3.0), rotation_matrix(yaw_deg=180), (-15.0, 0.0, 0.0)))
    return merge(hull, belt, tower, funnel, turrets)


def carrier() -> Mesh:
    hull = _hull(52.0, 10.0, 4.0, P.NAVY_DARK)
    deck = box(-27.0, 5.0, -6.0, 26.0, 5.9, 6.0, P.DECK_DARK, top=P.DECK)
    struts = merge(box(-24.0, 4.0, -5.5, 24.0, 5.0, -4.0, P.NAVY), box(-24.0, 4.0, 4.0, 24.0, 5.0, 5.5, P.NAVY))
    island = merge(box(2.0, 5.9, 4.2, 9.0, 10.0, 6.3, P.NAVY), box(4.0, 10.0, 4.6, 7.5, 12.0, 6.0, P.NAVY),
                   cylinder(5.0, 10.0, 5.4, 0.7, 4.0, P.DARK, 6))
    planes = [transform(fighter(), rotation_matrix(yaw_deg=90), (x, 5.9, 0.5)) for x in (-16.0, -9.0)]
    return merge(hull, deck, struts, island, *planes)


def balloon() -> Mesh:
    bag = ellipsoid(0.0, 0.0, 0.0, 3.0, 2.6, 4.6, P.BALLOON_GREY)
    fins = []
    for roll in (0, 120, 240):
        fin = wedge_z(-0.05, 1.8, -4.8, 0.05, 3.6, -2.4, P.BALLOON_GREY)
        fins.append(rotate(fin, roll=roll))
    return merge(bag, *fins)


def flak_gun() -> Mesh:
    base = cylinder(0.0, 0.0, 0.0, 2.3, 0.5, P.CONCRETE_DARK, 10)
    mount = box(-1.0, 0.5, -1.0, 1.0, 1.6, 1.0, P.PANZER_GREY)
    cradle = box(-0.5, 1.6, -0.6, 0.5, 2.3, 0.6, P.PANZER_GREY)
    barrel = transform(cylinder(0.0, 0.0, 0.0, 0.14, 5.5, P.DARK, 8), rotation_matrix(pitch_deg=-35.0), (0.0, 2.0, 0.0))
    shield = box(-1.6, 1.0, -0.9, 1.6, 2.6, -0.7, P.PANZER_GREY)
    sandbags = merge(*[translate(ellipsoid(0, 0.3, 0, 0.6, 0.3, 0.45, P.SAND), 2.6 * c, 0.0, 2.6 * s)
                       for c, s in ((1, 0), (0.5, 0.87), (-0.5, 0.87), (-1, 0), (-0.5, -0.87), (0.5, -0.87))])
    return merge(base, mount, cradle, barrel, shield, sandbags)


def searchlight() -> Mesh:
    base = box(-1.4, 0.0, -1.4, 1.4, 0.8, 1.4, P.PANZER_GREY)
    post = cylinder(0.0, 0.8, 0.0, 0.3, 1.2, P.DARK, 6)
    drum = transform(cylinder(0.0, -0.6, 0.0, 1.3, 1.2, P.STEEL, 12, top=P.WHITE), rotation_matrix(pitch_deg=-20.0),
                     (0.0, 2.6, 0.0))
    return merge(base, post, drum)


def tracer() -> Mesh:
    return box(-0.12, -0.12, -3.0, 0.12, 0.12, 3.0, P.TRACER)
