"""Immutable low-poly meshes and the primitives that build them. Pure Python, no pygame.

Coordinate system: x right, y up, z forward (away from the camera). Every face is a convex
polygon whose vertices wind so that its normal points outward; the primitive builders enforce
that, so model authors never have to think about winding.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

Vec3 = tuple[float, float, float]
Colour = tuple[int, int, int]


@dataclass(frozen=True)
class Face:
    indices: tuple[int, ...]
    colour: Colour


@dataclass(frozen=True)
class Mesh:
    vertices: tuple[Vec3, ...]
    faces: tuple[Face, ...]
    normals: tuple[Vec3, ...]      # one unit normal per face, in model space
    radius: float                  # bounding-sphere radius about the model origin

    @staticmethod
    def create(vertices: tuple[Vec3, ...] | list[Vec3], faces: tuple[Face, ...] | list[Face]) -> "Mesh":
        verts = tuple(vertices)
        fcs = tuple(faces)
        normals = tuple(face_normal(verts, f.indices) for f in fcs)
        radius = max((math.sqrt(x * x + y * y + z * z) for x, y, z in verts), default=0.0)
        return Mesh(verts, fcs, normals, radius)

    @property
    def face_count(self) -> int:
        return len(self.faces)


EMPTY = Mesh((), (), (), 0.0)


# --- vector helpers ------------------------------------------------------------------------
def sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def cross(a: Vec3, b: Vec3) -> Vec3:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def normalize(v: Vec3) -> Vec3:
    n = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    if n < 1e-9:
        return (0.0, 1.0, 0.0)
    return (v[0] / n, v[1] / n, v[2] / n)


def face_normal(verts: tuple[Vec3, ...], indices: tuple[int, ...]) -> Vec3:
    """Newell's method: robust for any convex polygon, including ones with a degenerate first corner."""
    nx = ny = nz = 0.0
    count = len(indices)
    for i in range(count):
        ax, ay, az = verts[indices[i]]
        bx, by, bz = verts[indices[(i + 1) % count]]
        nx += (ay - by) * (az + bz)
        ny += (az - bz) * (ax + bx)
        nz += (ax - bx) * (ay + by)
    return normalize((nx, ny, nz))


def centroid(verts: tuple[Vec3, ...], indices: tuple[int, ...]) -> Vec3:
    n = len(indices)
    return (sum(verts[i][0] for i in indices) / n, sum(verts[i][1] for i in indices) / n,
            sum(verts[i][2] for i in indices) / n)


def _outward(verts: list[Vec3], faces: list[Face], centre: Vec3) -> list[Face]:
    """Flip any face whose normal points toward `centre` (used for convex primitives)."""
    out = []
    tv = tuple(verts)
    for f in faces:
        n = face_normal(tv, f.indices)
        c = centroid(tv, f.indices)
        if dot(n, sub(c, centre)) < 0:
            out.append(Face(tuple(reversed(f.indices)), f.colour))
        else:
            out.append(f)
    return out


# --- transforms -----------------------------------------------------------------------------
Matrix = tuple[float, float, float, float, float, float, float, float, float]
IDENTITY: Matrix = (1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0)


def rotation_matrix(yaw_deg: float = 0.0, pitch_deg: float = 0.0, roll_deg: float = 0.0) -> Matrix:
    """Row-major 3x3: roll about z, then pitch about x, then yaw about y."""
    cy, sy = math.cos(math.radians(yaw_deg)), math.sin(math.radians(yaw_deg))
    cp, sp = math.cos(math.radians(pitch_deg)), math.sin(math.radians(pitch_deg))
    cr, sr = math.cos(math.radians(roll_deg)), math.sin(math.radians(roll_deg))
    # R = Ry * Rx * Rz
    return (
        cy * cr + sy * sp * sr, -cy * sr + sy * sp * cr, sy * cp,
        cp * sr, cp * cr, -sp,
        -sy * cr + cy * sp * sr, sy * sr + cy * sp * cr, cy * cp,
    )


def apply_matrix(m: Matrix, v: Vec3) -> Vec3:
    x, y, z = v
    return (m[0] * x + m[1] * y + m[2] * z, m[3] * x + m[4] * y + m[5] * z, m[6] * x + m[7] * y + m[8] * z)


def transform(mesh: Mesh, matrix: Matrix = IDENTITY, offset: Vec3 = (0.0, 0.0, 0.0),
              scale: float | Vec3 = 1.0) -> Mesh:
    """Scale, rotate, then translate every vertex. Returns a new mesh."""
    sx, sy, sz = (scale, scale, scale) if isinstance(scale, (int, float)) else scale
    verts = []
    for x, y, z in mesh.vertices:
        rx, ry, rz = apply_matrix(matrix, (x * sx, y * sy, z * sz))
        verts.append((rx + offset[0], ry + offset[1], rz + offset[2]))
    faces = mesh.faces
    if sx * sy * sz < 0:   # mirror flips winding
        faces = tuple(Face(tuple(reversed(f.indices)), f.colour) for f in faces)
    return Mesh.create(verts, faces)


def translate(mesh: Mesh, dx: float, dy: float, dz: float) -> Mesh:
    return transform(mesh, offset=(dx, dy, dz))


def rotate(mesh: Mesh, yaw: float = 0.0, pitch: float = 0.0, roll: float = 0.0) -> Mesh:
    return transform(mesh, rotation_matrix(yaw, pitch, roll))


def mirror_x(mesh: Mesh) -> Mesh:
    return transform(mesh, scale=(-1.0, 1.0, 1.0))


def recolour(mesh: Mesh, colour: Colour) -> Mesh:
    return Mesh(mesh.vertices, tuple(Face(f.indices, colour) for f in mesh.faces), mesh.normals, mesh.radius)


def merge(*meshes: Mesh) -> Mesh:
    verts: list[Vec3] = []
    faces: list[Face] = []
    normals: list[Vec3] = []
    for m in meshes:
        base = len(verts)
        verts.extend(m.vertices)
        faces.extend(Face(tuple(i + base for i in f.indices), f.colour) for f in m.faces)
        normals.extend(m.normals)
    radius = max((math.sqrt(x * x + y * y + z * z) for x, y, z in verts), default=0.0)
    return Mesh(tuple(verts), tuple(faces), tuple(normals), radius)


# --- primitives ---------------------------------------------------------------------------
def box(x0: float, y0: float, z0: float, x1: float, y1: float, z1: float, colour: Colour,
        top: Colour | None = None) -> Mesh:
    """Axis-aligned box between two corners. `top` colours the +y face separately."""
    verts = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
             (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    faces = [Face((0, 1, 2, 3), colour), Face((4, 5, 6, 7), colour), Face((0, 1, 5, 4), colour),
             Face((3, 2, 6, 7), top or colour), Face((0, 3, 7, 4), colour), Face((1, 2, 6, 5), colour)]
    centre = ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)
    return Mesh.create(verts, _outward(verts, faces, centre))


def frustum(cx: float, y0: float, cz: float, r0: float, r1: float, height: float, colour: Colour,
            segments: int = 8, cap: bool = True, top: Colour | None = None) -> Mesh:
    """Vertical tapered cylinder (r1 = 0 gives a cone, r0 = r1 a cylinder), base at y0."""
    verts: list[Vec3] = []
    for ring_r, y in ((r0, y0), (r1, y0 + height)):
        if ring_r <= 1e-6:
            verts.append((cx, y, cz))
        else:
            for i in range(segments):
                a = 2 * math.pi * i / segments
                verts.append((cx + math.cos(a) * ring_r, y, cz + math.sin(a) * ring_r))
    n0 = 1 if r0 <= 1e-6 else segments
    faces: list[Face] = []
    for i in range(segments):
        j = (i + 1) % segments
        if n0 == 1:
            faces.append(Face((0, 1 + i, 1 + j), colour))
        elif r1 <= 1e-6:
            faces.append(Face((i, j, segments), colour))
        else:
            faces.append(Face((i, j, segments + j, segments + i), colour))
    if cap:
        if n0 > 1:
            faces.append(Face(tuple(range(segments)), colour))
        if r1 > 1e-6:
            faces.append(Face(tuple(n0 + i for i in range(segments)), top or colour))
    centre = (cx, y0 + height / 2, cz)
    return Mesh.create(verts, _outward(verts, faces, centre))


def cylinder(cx: float, y0: float, cz: float, radius: float, height: float, colour: Colour,
             segments: int = 8, top: Colour | None = None) -> Mesh:
    return frustum(cx, y0, cz, radius, radius, height, colour, segments, top=top)


def cone(cx: float, y0: float, cz: float, radius: float, height: float, colour: Colour,
         segments: int = 8) -> Mesh:
    return frustum(cx, y0, cz, radius, 0.0, height, colour, segments)


def tube_x(x0: float, x1: float, cy: float, cz: float, radius: float, colour: Colour,
           segments: int = 8) -> Mesh:
    """Cylinder lying along the x axis between x0 and x1."""
    m = cylinder(0.0, 0.0, 0.0, radius, x1 - x0, colour, segments)
    return transform(m, rotation_matrix(roll_deg=-90.0), offset=(x0, cy, cz))


def tube_z(z0: float, z1: float, cx: float, cy: float, radius: float, colour: Colour,
           segments: int = 8) -> Mesh:
    """Cylinder lying along the z axis between z0 and z1."""
    m = cylinder(0.0, 0.0, 0.0, radius, z1 - z0, colour, segments)
    return transform(m, rotation_matrix(pitch_deg=90.0), offset=(cx, cy, z0))


def wedge_x(x0: float, y0: float, z0: float, x1: float, y1: float, z1: float, colour: Colour) -> Mesh:
    """Triangular prism with its ridge running along x (a pitched roof seen from the side along z)."""
    zm = (z0 + z1) / 2
    verts = [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1), (x0, y1, zm), (x1, y1, zm)]
    faces = [Face((0, 1, 2, 3), colour), Face((0, 1, 5, 4), colour), Face((3, 2, 5, 4), colour),
             Face((0, 4, 3), colour), Face((1, 2, 5), colour)]
    centre = ((x0 + x1) / 2, (y0 + y1) / 2, zm)
    return Mesh.create(verts, _outward(verts, faces, centre))


def wedge_z(x0: float, y0: float, z0: float, x1: float, y1: float, z1: float, colour: Colour) -> Mesh:
    """Triangular prism with its ridge running along z."""
    xm = (x0 + x1) / 2
    verts = [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1), (xm, y1, z0), (xm, y1, z1)]
    faces = [Face((0, 1, 2, 3), colour), Face((0, 4, 5, 3), colour), Face((1, 4, 5, 2), colour),
             Face((0, 1, 4), colour), Face((3, 2, 5), colour)]
    centre = (xm, (y0 + y1) / 2, (z0 + z1) / 2)
    return Mesh.create(verts, _outward(verts, faces, centre))


def pyramid(x0: float, z0: float, x1: float, z1: float, y0: float, height: float, colour: Colour,
            apex: Vec3 | None = None) -> Mesh:
    ax, az = ((x0 + x1) / 2, (z0 + z1) / 2) if apex is None else (apex[0], apex[2])
    verts = [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1), (ax, y0 + height, az)]
    faces = [Face((0, 1, 2, 3), colour), Face((0, 1, 4), colour), Face((1, 2, 4), colour),
             Face((2, 3, 4), colour), Face((3, 0, 4), colour)]
    centre = ((x0 + x1) / 2, y0 + height / 3, (z0 + z1) / 2)
    return Mesh.create(verts, _outward(verts, faces, centre))


def ellipsoid(cx: float, cy: float, cz: float, rx: float, ry: float, rz: float, colour: Colour) -> Mesh:
    """Octahedron subdivided once (32 faces), stretched to the three radii."""
    base = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)]
    tris = [(0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4), (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5)]
    verts: list[Vec3] = [tuple(float(c) for c in v) for v in base]  # type: ignore[misc]
    index: dict[tuple[int, int], int] = {}

    def midpoint(a: int, b: int) -> int:
        key = (min(a, b), max(a, b))
        if key not in index:
            va, vb = verts[a], verts[b]
            m = normalize(((va[0] + vb[0]) / 2, (va[1] + vb[1]) / 2, (va[2] + vb[2]) / 2))
            verts.append(m)
            index[key] = len(verts) - 1
        return index[key]

    faces: list[Face] = []
    for a, b, c in tris:
        ab, bc, ca = midpoint(a, b), midpoint(b, c), midpoint(c, a)
        faces += [Face((a, ab, ca), colour), Face((ab, b, bc), colour),
                  Face((ca, bc, c), colour), Face((ab, bc, ca), colour)]
    scaled = [(cx + x * rx, cy + y * ry, cz + z * rz) for x, y, z in verts]
    return Mesh.create(scaled, _outward(scaled, faces, (cx, cy, cz)))


def sphere(cx: float, cy: float, cz: float, r: float, colour: Colour) -> Mesh:
    return ellipsoid(cx, cy, cz, r, r, r, colour)


def ring_xy(cx: float, cy: float, cz: float, radius: float, thickness: float, colour: Colour,
            segments: int = 14) -> Mesh:
    """Flat annulus standing in the x-y plane (a hoop you fly through). Double-sided."""
    verts: list[Vec3] = []
    for ring_r in (radius, radius - thickness):
        for i in range(segments):
            a = 2 * math.pi * i / segments
            verts.append((cx + math.cos(a) * ring_r, cy + math.sin(a) * ring_r, cz))
    faces: list[Face] = []
    for i in range(segments):
        j = (i + 1) % segments
        quad = (i, j, segments + j, segments + i)
        faces.append(Face(quad, colour))
        faces.append(Face(tuple(reversed(quad)), colour))
    return Mesh.create(verts, faces)


def disc_xz(cx: float, y: float, cz: float, radius: float, colour: Colour, segments: int = 12) -> Mesh:
    """Flat polygon lying on the ground, facing up."""
    verts = [(cx + math.cos(2 * math.pi * i / segments) * radius, y,
              cz + math.sin(2 * math.pi * i / segments) * radius) for i in range(segments)]
    face = Face(tuple(range(segments)), colour)
    return Mesh.create(verts, _outward(verts, [face], (cx, y - 1.0, cz)))


def quad(a: Vec3, b: Vec3, c: Vec3, d: Vec3, colour: Colour, double_sided: bool = False) -> Mesh:
    faces = [Face((0, 1, 2, 3), colour)]
    if double_sided:
        faces.append(Face((3, 2, 1, 0), colour))
    return Mesh.create([a, b, c, d], faces)


def shade(colour: Colour, k: float) -> Colour:
    return (min(255, int(colour[0] * k)), min(255, int(colour[1] * k)), min(255, int(colour[2] * k)))


def extrude(points_xz: list[tuple[float, float]], y0: float, y1: float, colour: Colour,
            top: Colour | None = None) -> Mesh:
    """Extrude a convex ground polygon (x, z pairs) between two heights."""
    n = len(points_xz)
    verts: list[Vec3] = [(x, y0, z) for x, z in points_xz] + [(x, y1, z) for x, z in points_xz]
    faces = [Face(tuple(range(n)), colour), Face(tuple(n + i for i in range(n)), top or colour)]
    for i in range(n):
        j = (i + 1) % n
        faces.append(Face((i, j, n + j, n + i), colour))
    cx = sum(p[0] for p in points_xz) / n
    cz = sum(p[1] for p in points_xz) / n
    return Mesh.create(verts, _outward(verts, faces, (cx, (y0 + y1) / 2, cz)))


def _prism(points: list[Vec3], count: int, colour: Colour, ends: Colour | None) -> Mesh:
    """Join a convex outline (the first `count` points) to its far copy (the rest) as a solid."""
    cap = ends or colour
    faces = [Face(tuple(range(count)), cap), Face(tuple(count + i for i in range(count)), cap)]
    faces += [Face((i, (i + 1) % count, count + (i + 1) % count, count + i), colour) for i in range(count)]
    centre = (sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points),
              sum(p[2] for p in points) / len(points))
    return Mesh.create(points, _outward(points, faces, centre))


def prism_x(profile_zy: list[tuple[float, float]], x0: float, x1: float, colour: Colour,
            ends: Colour | None = None) -> Mesh:
    """Extrude a convex outline drawn in the z-y plane (z, y pairs) along x: roof slabs, ramps, banks."""
    points = [(x, y, z) for x in (x0, x1) for z, y in profile_zy]
    return _prism(points, len(profile_zy), colour, ends)


def prism_z(profile_xy: list[tuple[float, float]], z0: float, z1: float, colour: Colour,
            ends: Colour | None = None) -> Mesh:
    """Extrude a convex outline drawn in the x-y plane (x, y pairs) along z."""
    points = [(x, y, z) for z in (z0, z1) for x, y in profile_xy]
    return _prism(points, len(profile_xy), colour, ends)


def oriented(vertices: list[Vec3], faces: list[Face], centre: Vec3) -> Mesh:
    """A mesh from hand-laid faces, each turned to point away from `centre`."""
    return Mesh.create(vertices, _outward(vertices, faces, centre))
