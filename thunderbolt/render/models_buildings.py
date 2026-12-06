"""The buildings the player attacks and the villages are made of.

Footprints are centred on the origin with the floor at y = 0. The front (-z) is the side the
missile comes in over, so that is where the doors, the yard and the busiest detail go.
"""
from __future__ import annotations

from thunderbolt.render import palette as P
from thunderbolt.render.building_parts import (ALONG_Z, BACK, FRONT, LEFT, RIGHT, Wall, door, gable_roof, lean_to_roof,
                                               panel, slab, spaced, window, windows)
from thunderbolt.render.mesh import Colour, Mesh, box, cylinder, extrude, merge, prism_x, prism_z, pyramid, tube_x, tube_z

DRUM_RADIUS_M, DRUM_HEIGHT_M, DRUM_SIDES = 0.3, 0.9, 6


def _drums(spots: tuple[tuple[float, float, float], ...], colours: tuple[Colour, ...]) -> Mesh:
    """Oil drums standing at (x, y, z), cycling through the colours."""
    return merge(*[cylinder(x, y, z, DRUM_RADIUS_M, DRUM_HEIGHT_M, colours[i % len(colours)], DRUM_SIDES)
                   for i, (x, y, z) in enumerate(spots)])


def _sandbags_x(x0: float, x1: float, z: float, height: float = 1.1) -> Mesh:
    """A sandbag wall running along x, centred on z."""
    return prism_x([(z - 0.6, 0.0), (z + 0.6, 0.0), (z + 0.3, height), (z - 0.3, height)], x0, x1, P.SANDBAG)


def _sandbags_z(z0: float, z1: float, x: float, height: float = 1.1) -> Mesh:
    return prism_z([(x - 0.6, 0.0), (x + 0.6, 0.0), (x + 0.3, height), (x - 0.3, height)], z0, z1, P.SANDBAG)


# --- supply depot -----------------------------------------------------------------------------
DEPOT_FLOOR_M = 0.9          # the shed floor and the loading dock stand at lorry-bed height


def _depot_shed(roof: Colour) -> Mesh:
    front, back, left, right = Wall(FRONT, -5.0), Wall(BACK, 5.0), Wall(LEFT, -7.0), Wall(RIGHT, 7.0)
    shell = merge(box(-7.15, 0.0, -5.15, 7.15, DEPOT_FLOOR_M, 5.15, P.CONCRETE_DARK),
                  box(-7.0, DEPOT_FLOOR_M, -5.0, 7.0, 4.6, 5.0, P.PLANKS),
                  gable_roof(-7.0, -5.0, 7.0, 5.0, 4.6, 7.0, roof, P.PLANKS_DARK, overhang=0.6),
                  box(-4.0, 6.9, -0.5, 4.0, 7.45, 0.5, P.PLANKS_DARK, top=roof))
    doors = merge(panel(front, -5.0, DEPOT_FLOOR_M, -2.0, 4.0, P.DARK),             # one bay standing open
                  panel(front, -3.2, DEPOT_FLOOR_M, -0.2, 4.0, P.TIMBER, proud=0.22),
                  panel(front, 2.0, DEPOT_FLOOR_M, 5.0, 4.0, P.TIMBER, proud=0.22),
                  slab(front, -5.4, 4.0, 5.4, 4.16, 0.3, P.DARK),                   # the rail the doors slide on
                  *[panel(front, x0, 2.3, x0 + 3.0, 2.5, P.PLANKS_DARK, proud=0.3) for x0 in (-3.2, 2.0)])
    battens = [panel(wall, a - 0.07, DEPOT_FLOOR_M, a + 0.07, 4.6, P.PLANKS_DARK, proud=0.05)
               for wall, bays in ((front, (-6.2, 1.0, 1.5, 5.6, 6.3)), (left, spaced(-5.0, 5.0, 5)), (right, spaced(-5.0, 5.0, 5)))
               for a in bays]
    lights = merge(windows(left, spaced(-5.0, 5.0, 2), 2.5, 1.5, 1.0), windows(right, (-3.9,), 3.3, 1.2, 0.8),
                   windows(back, spaced(-7.0, 7.0, 3), 2.5, 1.5, 1.0))
    return merge(shell, doors, lights, *battens)


def _depot_yard(roof: Colour) -> Mesh:
    dock = merge(box(-7.0, 0.0, -7.3, 7.0, DEPOT_FLOOR_M, -5.15, P.CONCRETE),         # up to the shed's footing
                 prism_z([(-7.0, 0.0), (-7.0, DEPOT_FLOOR_M), (-10.0, 0.0)], -7.3, -5.3, P.CONCRETE))
    goods = merge(box(5.0, DEPOT_FLOOR_M, -6.9, 6.4, 2.0, -5.6, P.WOOD), box(3.4, DEPOT_FLOOR_M, -6.8, 4.7, 1.7, -5.7, P.WOOD),
                  box(5.2, 2.0, -6.7, 6.2, 2.8, -5.8, P.PLANKS_DARK),
                  _drums(((0.6, DEPOT_FLOOR_M, -6.6), (1.3, DEPOT_FLOOR_M, -6.5), (0.95, DEPOT_FLOOR_M, -5.9)),
                         (P.OLIVE_DARK, P.RUST, P.OLIVE_DARK)))
    lean_to = merge(box(7.0, 0.0, -2.5, 9.4, 2.6, 3.5, P.PLANKS_DARK),
                    lean_to_roof(Wall(RIGHT, 7.0), -2.8, 3.8, 3.4, 2.6, 2.8, roof),
                    panel(Wall(FRONT, -2.5), 7.6, 0.0, 8.8, 2.1, P.DARK))
    stacks = merge(box(-10.0, 0.0, 0.2, -8.0, 1.6, 2.4, P.WOOD), box(-9.8, 1.6, 0.4, -8.4, 2.6, 2.0, P.WOOD),
                   box(-10.2, 0.0, 2.9, -7.9, 1.9, 4.6, P.TARP))
    return merge(dock, goods, lean_to, stacks)


def depot(snow: bool = False) -> Mesh:
    """Plank warehouse on a concrete footing, sliding doors onto a loading dock, stores in the yard."""
    roof = P.SNOW if snow else P.ROOF_SLATE
    return merge(_depot_shed(roof), _depot_yard(roof))


# --- tent -------------------------------------------------------------------------------------
def tent() -> Mesh:
    """Ridge tent with low side walls, its door flaps tied back, and the camp around it."""
    front = Wall(FRONT, -3.5)
    canvas = merge(box(-3.0, 0.0, -3.5, 3.0, 1.0, 3.5, P.TENT_SHADE),
                   gable_roof(-3.0, -3.5, 3.0, 3.5, 1.0, 3.0, P.TENT_CANVAS, P.TENT_SHADE, overhang=0.3, ridge=ALONG_Z))
    doorway = merge(panel(front, -0.75, 0.0, 0.75, 1.9, P.DARK),
                    panel(front, -1.15, 0.0, -0.75, 1.9, P.TENT_CANVAS, proud=0.2),
                    panel(front, 0.75, 0.0, 1.15, 1.9, P.TENT_CANVAS, proud=0.2))
    poles = merge(box(-0.06, 0.0, -3.66, 0.06, 3.5, -3.54, P.WOOD), box(-0.06, 0.0, 3.54, 0.06, 3.5, 3.66, P.WOOD),
                  cylinder(1.4, 1.9, 1.4, 0.12, 1.7, P.DARK, DRUM_SIDES))
    camp = merge(box(3.7, 0.0, -2.7, 4.9, 0.8, -1.5, P.WOOD), box(3.9, 0.8, -2.5, 4.7, 1.4, -1.7, P.PLANKS_DARK),
                 box(-5.4, 0.7, -3.0, -3.8, 0.8, -2.0, P.WOOD),                                    # trestle table
                 box(-5.2, 0.0, -2.6, -5.05, 0.7, -2.4, P.TIMBER), box(-4.15, 0.0, -2.6, -4.0, 0.7, -2.4, P.TIMBER),
                 prism_z([(-6.0, 0.0), (-4.0, 0.0), (-5.0, 1.3)], 0.6, 3.4, P.TENT_CANVAS, ends=P.TENT_SHADE))
    return merge(canvas, doorway, poles, camp)


# --- fuel dump --------------------------------------------------------------------------------
TANK_RADIUS_M, TANK_AXIS_Y_M, TANK_SIDES = 1.25, 1.55, 10
TANK_ROWS_Z = (-3.2, 0.0, 3.2)


def _fuel_tank(z: float, colour: Colour) -> Mesh:
    """A horizontal tank with a hoop round its middle and a filler hatch on top."""
    return merge(tube_x(-4.6, 4.6, TANK_AXIS_Y_M, z, TANK_RADIUS_M, colour, TANK_SIDES),
                 tube_x(-0.1, 0.1, TANK_AXIS_Y_M, z, TANK_RADIUS_M + 0.07, P.DARK, TANK_SIDES),
                 cylinder(2.2, TANK_AXIS_Y_M + TANK_RADIUS_M - 0.1, z, 0.34, 0.4, P.DARK, DRUM_SIDES))


def _fuel_plumbing() -> Mesh:
    """Header pipe along the tank ends, feeding a pump hut by the gate."""
    stubs = [box(4.6, 0.45, z - 0.13, 5.2, 0.75, z + 0.13, P.STEEL) for z in TANK_ROWS_Z]
    hut_front = Wall(FRONT, -6.8)
    hut = merge(box(5.6, 0.0, -6.8, 8.0, 2.3, -4.4, P.PLANKS),
                lean_to_roof(Wall(FRONT, -4.2), 5.4, 8.2, 3.0, 2.3, 2.8, P.ROOF_SLATE),
                panel(hut_front, 6.3, 0.0, 7.3, 1.9, P.DARK), panel(Wall(RIGHT, 8.0), -6.1, 1.0, -5.2, 1.8, P.WINDOW))
    return merge(tube_z(-5.4, 3.3, 5.2, 0.6, 0.14, P.STEEL, DRUM_SIDES), *stubs, hut)


def _fuel_yard() -> Mesh:
    banks = merge(_sandbags_x(-7.0, 7.3, 6.2, 1.3), _sandbags_z(-3.6, 6.2, -6.4, 1.3), _sandbags_z(-3.6, 6.2, 6.7, 1.3))
    drums = _drums(((-6.6, 0.0, -6.0), (-5.9, 0.0, -6.0), (-5.2, 0.0, -6.0), (-6.6, 0.0, -5.3), (-5.9, 0.0, -5.3),
                    (-5.2, 0.0, -5.3), (-6.25, DRUM_HEIGHT_M, -5.65), (-5.55, DRUM_HEIGHT_M, -5.65)),
                   (P.OLIVE_DARK, P.OLIVE_DARK, P.RUST))
    barrier = merge(box(-2.1, 0.0, -6.5, -1.9, 1.15, -6.3, P.WHITE), box(2.9, 0.0, -6.5, 3.1, 1.15, -6.3, P.WHITE),
                    box(-2.4, 0.95, -6.46, 3.0, 1.09, -6.34, P.RED))
    return merge(banks, drums, barrier)


def fuel_dump() -> Mesh:
    """Three tanks on concrete saddles behind sandbag banks, with a pump hut, drums and a gate barrier."""
    saddles = [box(x - 0.45, 0.0, -4.7, x + 0.45, 0.8, 4.7, P.CONCRETE) for x in (-3.2, 3.2)]
    tanks = [_fuel_tank(z, colour) for z, colour in zip(TANK_ROWS_Z, (P.PANZER_GREY, P.PANZER_GREY, P.RUST))]
    return merge(*saddles, *tanks, _fuel_plumbing(), _fuel_yard())


# --- command post -----------------------------------------------------------------------------
POST_FLOOR_M, POST_EAVE_M, POST_RIDGE_M = 0.6, 6.6, 9.4
FOOTING_DROP_M = 0.04      # a footing stops just short of the floor, so a doorstep at floor height lies clear of it
POST_GROUND_SILL_M, POST_UPPER_SILL_M = 1.5, 4.3
POST_WINDOW = (1.1, 1.5)     # width, height


def _post_shell(roof: Colour) -> Mesh:
    chimneys = [merge(box(x, 8.0, z, x + 1.0, 10.3, z + 1.0, P.BRICK),
                      box(x - 0.15, 10.3, z - 0.15, x + 1.15, 10.5, z + 1.15, P.DARK, top=roof if roof == P.SNOW else None))
                for x, z in ((-4.4, 0.7), (3.4, -1.7))]
    return merge(box(-7.15, 0.0, -5.15, 7.15, POST_FLOOR_M - FOOTING_DROP_M, 5.15, P.STONE_DARK),
                 box(-7.0, 0.0, -5.0, 7.0, POST_EAVE_M, 5.0, P.STONE),
                 box(-7.07, 3.5, -5.07, 7.07, 3.68, 5.07, P.STONE_DARK),           # string course between the floors
                 gable_roof(-7.0, -5.0, 7.0, 5.0, POST_EAVE_M, POST_RIDGE_M, roof, P.STONE, overhang=0.6), *chimneys)


def _post_openings() -> Mesh:
    front, back = Wall(FRONT, -5.0), Wall(BACK, 5.0)
    rows = [windows(front, (-5.2, -2.9, 2.9, 5.2), POST_GROUND_SILL_M, *POST_WINDOW, sill=True),
            windows(front, spaced(-7.0, 7.0, 5), POST_UPPER_SILL_M, *POST_WINDOW, sill=True),
            windows(back, spaced(-7.0, 7.0, 4), POST_GROUND_SILL_M, *POST_WINDOW),
            windows(back, spaced(-7.0, 7.0, 5), POST_UPPER_SILL_M, *POST_WINDOW)]
    for wall in (Wall(LEFT, -7.0), Wall(RIGHT, 7.0)):
        rows += [windows(wall, spaced(-5.0, 5.0, 2), sill_y, *POST_WINDOW)
                 for sill_y in (POST_GROUND_SILL_M, POST_UPPER_SILL_M)]
    porch = merge(door(front, 0.0, 1.5, 2.4, floor_y=POST_FLOOR_M),
                  slab(front, -1.5, 3.15, 1.5, 3.32, 1.6, P.STONE_DARK),
                  box(-1.4, 0.0, -6.5, -1.25, 3.15, -6.35, P.STONE_DARK), box(1.25, 0.0, -6.5, 1.4, 3.15, -6.35, P.STONE_DARK))
    return merge(*rows, porch)


def _post_fittings(roof: Colour) -> Mesh:
    mast = merge(box(5.0, 9.0, -0.06, 5.12, 14.6, 0.06, P.DARK), box(4.3, 13.5, -0.04, 5.82, 13.6, 0.04, P.DARK))
    annex = merge(box(7.0, 0.0, -3.0, 10.0, 3.0, 3.0, P.STONE),
                  lean_to_roof(Wall(RIGHT, 7.0), -3.3, 3.3, 3.9, 3.0, 3.4, roof),
                  panel(Wall(FRONT, -3.0), 7.9, 0.0, 9.1, 2.1, P.TIMBER), window(Wall(RIGHT, 10.0), 0.0, 1.2, 1.0, 1.1, sill=False))
    return merge(mast, annex, _sandbags_x(-4.4, -2.0, -6.4), _sandbags_x(2.0, 4.4, -6.4))


def building(snow: bool = False) -> Mesh:
    """Two-storey stone command post: rows of windows, a porch, chimneys, a radio mast and a side annex."""
    roof = P.SNOW if snow else P.ROOF
    return merge(_post_shell(roof), _post_openings(), _post_fittings(roof))


# --- church -----------------------------------------------------------------------------------
NAVE_EAVE_M, NAVE_RIDGE_M, TOWER_TOP_M = 6.0, 9.6, 12.0


def _church_nave(roof: Colour) -> Mesh:
    front, back = Wall(FRONT, -5.0), Wall(BACK, 5.0)
    parts = [box(-8.0, 0.0, -5.0, 4.0, NAVE_EAVE_M, 5.0, P.CONCRETE),
             gable_roof(-8.0, -5.0, 4.0, 5.0, NAVE_EAVE_M, NAVE_RIDGE_M, roof, P.CONCRETE, overhang=0.45),
             extrude([(-8.0, -3.0), (-10.2, -1.6), (-10.2, 1.6), (-8.0, 3.0)], 0.0, 5.0, P.CONCRETE),     # the apse
             pyramid(-10.5, -3.3, -8.0, 3.3, 5.0, 2.6, roof, apex=(-8.0, 0.0, 0.0)),
             window(Wall(LEFT, -10.2), 0.0, 1.6, 0.8, 2.4, sill=False, frame=P.CONCRETE_DARK)]
    for wall in (front, back):
        parts += [slab(wall, x - 0.35, 0.0, x + 0.35, 4.6, 0.7, P.CONCRETE_DARK) for x in (-7.6, -4.0, -0.4)]
        parts.append(windows(wall, (-5.8, -2.2, 1.6), 1.8, 0.9, 3.0, frame=P.CONCRETE_DARK))
    return merge(*parts)


def _church_tower(roof: Colour) -> Mesh:
    louvres = [panel(Wall(side, at), -0.6 + centre, 10.1, 0.6 + centre, 11.5, P.DARK)
               for side, at, centre in ((FRONT, -2.6, 6.2), (BACK, 2.6, 6.2), (LEFT, 4.0, 0.0), (RIGHT, 8.4, 0.0))]
    courses = [box(3.93, y, -2.67, 8.47, y + 0.2, 2.67, P.CONCRETE_DARK) for y in (4.4, 9.2)]
    cross = merge(box(6.15, 19.3, -0.05, 6.25, 21.0, 0.05, P.DARK), box(5.75, 20.2, -0.05, 6.65, 20.32, 0.05, P.DARK))
    return merge(box(4.0, 0.0, -2.6, 8.4, TOWER_TOP_M, 2.6, P.CONCRETE), *courses, *louvres,
                 pyramid(3.7, -2.9, 8.7, 2.9, TOWER_TOP_M, 7.5, roof), cross,
                 door(Wall(RIGHT, 8.4), 0.0, 1.6, 2.8, frame=P.CONCRETE_DARK),
                 panel(Wall(FRONT, -2.6), 5.7, 5.6, 6.7, 7.6, P.WINDOW))


def _churchyard(roof: Colour) -> Mesh:
    """Headstones in front of the nave, and a porch over the side door."""
    stones = [box(x, 0.0, z, x + 0.5, 0.9, z + 0.15, P.CONCRETE_DARK)
              for x, z in ((-6.9, -7.6), (-5.2, -7.1), (-3.5, -7.8), (-1.9, -7.2), (-6.0, -8.9), (-2.8, -9.2))]
    front = Wall(FRONT, -5.0)
    porch = merge(slab(front, 2.3, 0.0, 3.9, 2.6, 1.3, P.CONCRETE), panel(Wall(FRONT, -6.3), 2.7, 0.0, 3.5, 2.0, P.DARK),
                  prism_x([(-6.5, 2.6), (-5.0, 3.5), (-5.0, 3.7), (-6.5, 2.8)], 2.1, 4.1, roof))
    return merge(*stones, porch)


def church(snow: bool = False) -> Mesh:
    """Stone church: buttressed nave with lancet windows, an apse, a belfry tower with a spire, a walled yard."""
    roof = P.SNOW if snow else P.ROOF_SLATE
    return merge(_church_nave(roof), _church_tower(roof), _churchyard(roof))


# --- hospital ---------------------------------------------------------------------------------
WARD_TOP_M, WARD_FLOOR_M = 7.0, 0.5
WARD_SILLS_M = (1.6, 4.6)
WARD_WINDOW = (1.0, 1.4)
# The three blocks of the U-shaped plan: (x0, z0, x1, z1), the court between the wings facing the approach.
WARD_BLOCKS = ((-9.0, -1.0, 9.0, 6.0), (-9.0, -6.0, -4.5, -1.0), (4.5, -6.0, 9.0, -1.0))


def _ward_shell() -> Mesh:
    parts = []
    for x0, z0, x1, z1 in WARD_BLOCKS:
        parts += [box(x0 - 0.12, 0.0, z0 - 0.12, x1 + 0.12, WARD_FLOOR_M - FOOTING_DROP_M, z1 + 0.12, P.CONCRETE),
                  box(x0, 0.0, z0, x1, WARD_TOP_M, z1, P.WHITE),
                  box(x0 - 0.2, WARD_TOP_M, z0 - 0.2, x1 + 0.2, WARD_TOP_M + 0.35, z1 + 0.2, P.CONCRETE_DARK)]
    roof_y = WARD_TOP_M + 0.35
    cross = merge(box(-3.0, roof_y, 1.6, 3.0, roof_y + 0.12, 3.4, P.RED), box(-0.9, roof_y, -0.5, 0.9, roof_y + 0.12, 5.5, P.RED))
    return merge(*parts, cross, box(5.6, roof_y, 3.2, 7.6, roof_y + 1.5, 5.2, P.CONCRETE))


def _ward_windows() -> Mesh:
    rows = []
    for sill_y in WARD_SILLS_M:
        rows += [windows(Wall(BACK, 6.0), spaced(-9.0, 9.0, 7), sill_y, *WARD_WINDOW),
                 windows(Wall(LEFT, -9.0), spaced(-6.0, 6.0, 4), sill_y, *WARD_WINDOW),
                 windows(Wall(RIGHT, 9.0), spaced(-6.0, 6.0, 4), sill_y, *WARD_WINDOW),
                 windows(Wall(FRONT, -6.0), (-8.25, -5.25, 5.25, 8.25), sill_y, 0.9, WARD_WINDOW[1]),
                 windows(Wall(FRONT, -1.0), (-3.4, -1.9, 1.9, 3.4) if sill_y < 3.0 else spaced(-4.5, 4.5, 5), sill_y,
                         *WARD_WINDOW),
                 window(Wall(RIGHT, -4.5), -3.5, sill_y, *WARD_WINDOW, sill=False),
                 window(Wall(LEFT, 4.5), -3.5, sill_y, *WARD_WINDOW, sill=False)]
    return merge(*rows)


def _ward_entrance() -> Mesh:
    court = Wall(FRONT, -1.0)
    crosses = [merge(panel(Wall(FRONT, -6.0), x - 0.25, 4.5, x + 0.25, 6.1, P.RED, proud=0.2),
                     panel(Wall(FRONT, -6.0), x - 0.7, 5.05, x + 0.7, 5.55, P.RED, proud=0.12)) for x in (-6.75, 6.75)]
    portico = merge(door(court, 0.0, 1.8, 2.5, floor_y=WARD_FLOOR_M, colour=P.TIMBER),
                    box(-2.2, 3.3, -3.6, 2.2, 3.55, -1.0, P.CONCRETE),
                    box(-2.0, 0.0, -3.5, -1.7, 3.3, -3.2, P.WHITE), box(1.7, 0.0, -3.5, 2.0, 3.3, -3.2, P.WHITE))
    return merge(*crosses, portico)


def hospital() -> Mesh:
    """White two-storey hospital round an entrance court, red crosses on the roof and the wing fronts."""
    return merge(_ward_shell(), _ward_windows(), _ward_entrance())


# --- village ----------------------------------------------------------------------------------
def house(snow: bool = False) -> Mesh:
    """Village house: plastered walls, shuttered windows, a tiled roof with a chimney, a shed against the side."""
    roof = P.SNOW if snow else P.ROOF
    front, back, left, right = Wall(FRONT, -3.2), Wall(BACK, 3.2), Wall(LEFT, -4.5), Wall(RIGHT, 4.5)
    shell = merge(box(-4.5, 0.0, -3.2, 4.5, 3.4, 3.2, P.PLASTER),
                  gable_roof(-4.5, -3.2, 4.5, 3.2, 3.4, 6.0, roof, P.PLASTER, overhang=0.45),
                  box(2.0, 4.6, -1.0, 2.9, 6.9, -0.1, P.BRICK))
    openings = merge(door(front, 0.0, 1.1, 2.1), windows(front, (-2.8, 2.8), 1.2, 1.0, 1.2, shutters=P.SHUTTER_GREEN),
                     windows(back, (-2.2, 2.2), 1.2, 1.0, 1.2), window(left, 0.0, 1.2, 1.0, 1.2, sill=False),
                     window(left, 0.0, 4.0, 0.8, 0.8, sill=False), window(right, 0.0, 4.0, 0.8, 0.8, sill=False))
    shed = merge(box(4.5, 0.0, -1.6, 6.6, 2.0, 2.4, P.PLANKS), lean_to_roof(right, -1.9, 2.7, 2.8, 2.0, 2.5, roof))
    return merge(shell, openings, shed)


def barn(snow: bool = False) -> Mesh:
    """Timber barn: thatch roof, tall doors with one leaf open, loft hatches in the gables, a byre behind."""
    roof = P.SNOW if snow else P.THATCH
    front = Wall(FRONT, -4.0)
    shell = merge(box(-7.0, 0.0, -4.0, 7.0, 4.0, 4.0, P.TIMBER),
                  gable_roof(-7.0, -4.0, 7.0, 4.0, 4.0, 7.6, roof, P.TIMBER, overhang=0.55))
    doors = merge(panel(front, -2.0, 0.0, 2.0, 3.5, P.PLANKS), panel(front, -1.75, 0.0, 0.1, 3.3, P.DARK, proud=0.16),
                  panel(front, 0.1, 0.0, 1.75, 3.3, P.PLANKS_DARK, proud=0.16),
                  panel(Wall(LEFT, -7.0), -0.6, 4.6, 0.6, 5.8, P.DARK), panel(Wall(RIGHT, 7.0), -0.6, 4.6, 0.6, 5.8, P.DARK))
    byre = merge(box(-5.0, 0.0, 4.0, 5.0, 2.4, 6.4, P.PLANKS_DARK), lean_to_roof(Wall(BACK, 4.0), -5.3, 5.3, 3.3, 2.4, 2.8, roof))
    bales = merge(box(3.6, 0.0, -6.0, 5.2, 0.9, -5.0, P.THATCH), box(5.4, 0.0, -5.8, 6.6, 0.9, -4.8, P.THATCH))
    return merge(shell, doors, byre, bales)


def adobe() -> Mesh:
    """Flat-roofed mud-brick house with a low parapet, a roof-top room and small deep-set openings."""
    front = Wall(FRONT, -3.5)
    body = merge(box(-4.5, 0.0, -3.5, 4.5, 3.2, 3.5, P.ADOBE, top=P.ADOBE_DARK),
                 box(-4.7, 3.2, -3.7, 4.7, 3.7, -3.4, P.ADOBE), box(-4.7, 3.2, 3.4, 4.7, 3.7, 3.7, P.ADOBE),
                 box(-4.5, 3.2, -1.0, -1.0, 5.6, 3.4, P.ADOBE, top=P.ADOBE_DARK))
    openings = merge(panel(front, 0.6, 0.0, 1.8, 2.2, P.DARK), panel(front, -3.2, 1.3, -2.3, 2.2, P.DARK),
                     panel(front, 3.0, 1.3, 3.8, 2.2, P.DARK), panel(Wall(LEFT, -4.5), -0.4, 1.3, 0.4, 2.2, P.DARK),
                     panel(Wall(RIGHT, 4.5), -0.4, 1.3, 0.4, 2.2, P.DARK), panel(Wall(FRONT, -1.0), -3.2, 3.9, -2.3, 4.8, P.DARK))
    return merge(body, openings)
