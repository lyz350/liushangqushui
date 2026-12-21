# -*- coding: utf-8 -*-
"""Doubly-curved shell roof and tectonic details for the south-west pavilions.

Pure Python (2/3) quad-mesh parts, consumed by ``pavilion_roof.roof_brep``
(rhino3dm) and the Grasshopper script (RhinoCommon) alike.

Form language follows the reference roof in ``_ref/``: a shell whose eave
line is a straight, tilted plane and whose crown is a separable
``sin(pi*u) * sin(pi*v)`` bulge that vanishes on all four edges.  Here the
eave plane is laid on the existing post tops (8 deg falling to the north),
so post positions and heights are unchanged.

Load path, outside in (lateral distance from the footprint edge):
  +overhang  gutter outer face = existing ``roof_bounds`` (no plan growth)
  +overhang-gutter_w  gutter inner face = shell edge = ring-beam outer face
  posts 0..-0.08 (unchanged tops) -> cap plate -> flared bracket -> ring beam
  -> N-S curved ribs -> shell.  Rain: shell -> perimeter gutter (falls north
  with the eave plane) -> corner leaders -> hollow north posts -> foot spouts.
"""

from __future__ import division

import bisect
import math
from collections import namedtuple

from pavilion_roof import (
    PAVILION_LAYOUT, POST_SIZE_M, SUPPORT_SLOPE_DEG, RoofPart, _bounded,
)
from pump_room import footing_keepouts


class ShellRoofParameters(object):
    """Defaults are scaled from the reference (rise/span 0.28/2.0, t=0.10).

    peak_u / peak_v place the bulge's own peak (fractions W->E, S->N); as in
    the reference, the eave tilt then shifts the absolute high point towards
    the high (here: south) eave.
    """

    def __init__(self, crown_ratio=0.14, peak_u=0.50, peak_v=0.50,
                 edge_thickness_m=0.045, crown_thickness_m=0.10,
                 overhang_m=0.035, grid_step_m=0.10, rib_spacing_m=0.22,
                 gutter_width_m=0.06, gutter_depth_m=0.07,
                 include_footing=True, skylight_pattern=2, skylight_length_ratio=0.45):
        self.crown_ratio = _bounded(crown_ratio, 0.0, 0.20, "crown_ratio")
        self.peak_u = _bounded(peak_u, 0.30, 0.70, "peak_u")
        self.peak_v = _bounded(peak_v, 0.30, 0.70, "peak_v")
        self.edge_thickness_m = _bounded(edge_thickness_m, 0.02, 0.08, "edge_thickness_m")
        self.crown_thickness_m = _bounded(crown_thickness_m, self.edge_thickness_m, 0.14,
                                          "crown_thickness_m")
        # Same ceiling as RoofParameters: neighbouring footprints are 0.10 m apart.
        self.overhang_m = _bounded(overhang_m, 0.0, 0.045, "overhang_m")
        self.grid_step_m = _bounded(grid_step_m, 0.04, 0.25, "grid_step_m")
        self.rib_spacing_m = _bounded(rib_spacing_m, 0.15, 0.40, "rib_spacing_m")
        self.gutter_width_m = _bounded(gutter_width_m, 0.04, 0.08, "gutter_width_m")
        self.gutter_depth_m = _bounded(gutter_depth_m, self.edge_thickness_m, 0.10,
                                       "gutter_depth_m")
        self.include_footing = bool(include_footing)
        # Rooflights: N-S slots in the bays between ribs, centred on the crown.
        # 0 = none, 1 = every interior rib bay, 2 = alternate bays (mirror-symmetric).
        pattern = float(skylight_pattern)
        if pattern not in (0.0, 1.0, 2.0):
            raise ValueError("skylight_pattern must be 0, 1 or 2")
        self.skylight_pattern = int(pattern)
        self.skylight_length_ratio = _bounded(skylight_length_ratio, 0.20, 0.60, "skylight_length_ratio")
        self.skylight_margin = 0.03      # clear from rib faces / ring-beam faces
        self.skylight_min_width = 0.06
        self.skylight_kerb_t = 0.012     # metal kerb lining the opening (收边)
        self.skylight_upstand = 0.03     # kerb top above the shell top, all round
        self.skylight_glass_t = 0.010
        self.skylight_drip = 0.010       # kerb bottom below the soffit edge
        # Fixed member sizes (m); kept out of the GH ports on purpose.
        self.gutter_wall_m = 0.005
        self.gutter_lip_drop_m = 0.008
        self.ring_beam_w = 0.06
        self.ring_beam_d = 0.08
        self.rib_w = 0.03
        self.rib_d = 0.05
        self.cap_plate = 0.12
        self.cap_plate_t = 0.012
        self.bracket_base = 0.10
        self.bracket_top = 0.14
        self.bracket_min_h = 0.06
        self.leader = 0.03
        self.spout = 0.03
        self.base_plate = 0.15
        self.base_plate_t = 0.015
        self.footing = 0.22   # 0.24 would touch pav 4's SW pad under pav 1's NE corner
        self.footing_top_drop = 0.05   # under the paving build-up
        self.footing_depth = 0.25


# --------------------------------------------------------------------------
# mesh helpers
# --------------------------------------------------------------------------

def _loft(name, kind, loops, closed=False):
    """Quad-strip solid through equal-length point loops (caps need 4-gons)."""
    k = len(loops[0])
    vertices = tuple(pt for loop in loops for pt in loop)
    n = len(loops)
    faces = []
    for i in range(n if closed else n - 1):
        a, b = k * i, k * ((i + 1) % n)
        for p in range(k):
            q = (p + 1) % k
            faces.append((a + p, a + q, b + q, b + p))
    if not closed:
        if k != 4:
            raise ValueError("open lofts need quad end caps: " + name)
        last = k * (n - 1)
        faces.append((3, 2, 1, 0))
        faces.append((last, last + 1, last + 2, last + 3))
    return _outward(RoofPart(name, kind, vertices, tuple(faces)))


def _box(name, kind, x0, x1, y0, y1, z0, z1):
    return _loft(name, kind, [
        [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)],
        [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
    ])


def signed_volume(part):
    v = part.vertices
    total = 0.0
    for face in part.faces:
        for tri in ((face[0], face[1], face[2]), (face[0], face[2], face[3])):
            (ax, ay, az), (bx, by, bz), (cx, cy, cz) = (v[i] for i in tri)
            total += (ax * (by * cz - bz * cy) - ay * (bx * cz - bz * cx)
                      + az * (bx * cy - by * cx))
    return total / 6.0


def is_closed_manifold(part):
    """Every directed edge is matched by exactly one opposite edge."""
    edges = {}
    for face in part.faces:
        for i in range(len(face)):
            key = (face[i], face[(i + 1) % len(face)])
            edges[key] = edges.get(key, 0) + 1
    return all(c == 1 and edges.get((b, a)) == 1 for (a, b), c in edges.items())


def part_mesh(part, geometry):
    """Closed Mesh for rhino3dm or RhinoCommon.

    rhino3dm 8.35's Brep.CreateFromMesh leaves edge tolerances unset
    (IsValid == False), so offline exports store meshes; inside Rhino use
    ``pavilion_roof.roof_brep`` for Breps.
    """
    mesh = geometry.Mesh()
    for point in part.vertices:
        mesh.Vertices.Add(*point)
    for face in part.faces:
        mesh.Faces.AddFace(*face)
    mesh.Normals.ComputeNormals()
    if not mesh.IsValid or not mesh.IsClosed:
        raise ValueError("Invalid closed mesh: " + part.name)
    return mesh


def part_geometry(part, geometry):
    """(geometry, is_brep): a valid closed Brep if the host can make one from
    the part's mesh, otherwise the closed Mesh itself.  Raises only if even
    the mesh is invalid.  Used by the GH L4b battery (RhinoCommon) and
    tested offline with rhino3dm, whose mesh->Brep is always invalid."""
    mesh = part_mesh(part, geometry)
    brep = None
    try:
        brep = geometry.Brep.CreateFromMesh(mesh, True)
    except Exception:  # noqa: BLE001 - any host failure means "use the mesh"
        brep = None
    if brep is not None and brep.IsValid:
        dispose = getattr(mesh, "Dispose", None)
        if dispose is not None:
            dispose()
        return brep, True
    return mesh, False


def cluster_geometry(count, params, geometry, specs=None):
    """Host geometry for the first ``count`` layout pavilions.

    Returns a dict with breps / meshes / names (parallel to their lists), the
    per-pavilion part counts and the failures (name, error) that produced
    neither a Brep nor a Mesh."""
    count = max(0, min(len(PAVILION_LAYOUT), int(count)))
    specs = default_specs(count) if specs is None else specs[:count]
    out = {"breps": [], "brep_names": [], "meshes": [], "mesh_names": [],
           "parts_per_pavilion": [], "failures": []}
    for index, spec in enumerate(specs):
        n = 0
        for part in pavilion_detail_parts(spec, params):
            n += 1
            name = "Pavilion_{}_{}".format(index + 1, part.name)
            try:
                geom, is_brep = part_geometry(part, geometry)
            except Exception as exc:  # noqa: BLE001
                out["failures"].append((name, str(exc)))
                continue
            if is_brep:
                out["breps"].append(geom)
                out["brep_names"].append(name)
            else:
                out["meshes"].append(geom)
                out["mesh_names"].append(name)
        out["parts_per_pavilion"].append(n)
    return out


def _outward(part):
    if signed_volume(part) < 0.0:
        part = RoofPart(part.name, part.kind, part.vertices,
                        tuple(tuple(reversed(f)) for f in part.faces))
    return part


# --------------------------------------------------------------------------
# cluster adjustments (layout conflicts resolved inside the pavilion geometry)
# --------------------------------------------------------------------------

PavilionAdjust = namedtuple("PavilionAdjust", "post_shift head_extra_m note")
NO_ADJUST = PavilionAdjust({}, 0.0, "")

# Keyed by footprint (x0, x1, y0, y1).  PAVILION_LAYOUT puts pavilion 1's NE
# corner over pavilion 4 (plan overlap x 2.20-2.40, y 2.20-2.60); the
# 12-03 baseline already drove pav 1's NE post through pav 4's roof.
CLUSTER_ADJUSTMENTS = {
    (0.40, 2.40, 0.80, 2.60): PavilionAdjust(
        {"NE": (-0.27, 0.0)}, 0.10,
        "NE post 0.27 m west, clear of pav 4's roof outline (x >= 2.165); "
        "post heads +0.10 m so pav 1's beams/gutter pass over pav 4's shell"),
}


def adjustment_for(spec):
    return CLUSTER_ADJUSTMENTS.get(tuple(round(v, 3) for v in spec[:4]), NO_ADJUST)


# --------------------------------------------------------------------------
# shell frame
# --------------------------------------------------------------------------

def _warp_exponent(peak):
    return math.log(0.5) / math.log(peak)


def _grid(lo, hi, step, extra=()):
    """Uniform grid plus forced lines (skylight edges); uniform lines too close
    to a forced one are dropped so no sliver cells appear."""
    n = max(8, int(math.ceil((hi - lo) / step)))
    base = [lo + (hi - lo) * i / n for i in range(n + 1)]
    gap = 0.35 * (hi - lo) / n
    keep = [g for k, g in enumerate(base)
            if k in (0, n) or all(abs(g - e) > gap for e in extra)]
    return sorted(set(keep) | set(e for e in extra if lo < e < hi))


def _cell(grid, v):
    return min(len(grid) - 2, max(0, bisect.bisect_right(grid, v) - 1))


def skylight_rects(frame):
    """Plan rectangles (x0, x1, y0, y1) of the rooflight slots."""
    p = frame.params
    if p.skylight_pattern == 0:
        return ()
    sx0, sx1, sy0, sy1 = frame.shell
    ribs = rib_x_positions(frame)
    bays = len(ribs) - 1
    depth = sy1 - sy0
    cy = sy0 + p.peak_v * depth
    half = 0.5 * p.skylight_length_ratio * depth
    lo = sy0 + p.ring_beam_w + p.skylight_margin
    hi = sy1 - p.ring_beam_w - p.skylight_margin
    y0, y1 = max(lo, cy - half), min(hi, cy + half)
    out = []
    for k in range(bays):
        if p.skylight_pattern == 2 and min(k, bays - 1 - k) % 2:
            continue
        x0 = ribs[k] + p.rib_w / 2.0 + p.skylight_margin
        x1 = ribs[k + 1] - p.rib_w / 2.0 - p.skylight_margin
        if x1 - x0 >= p.skylight_min_width and y1 - y0 >= 2 * p.skylight_min_width:
            out.append((x0, x1, y0, y1))
    return tuple(out)


class ShellFrame(object):
    """All derived levels for one pavilion; spec = (x0, x1, y0, y1, base, h_south)."""

    def __init__(self, spec, params, adjust=None):
        x0, x1, y0, y1, base, h_s = spec
        p = self.params = params
        self.adjust = adjustment_for(spec) if adjust is None else adjust
        self.spec = spec
        self.base = base
        half = POST_SIZE_M / 2.0
        self.h_s = h_s
        self.h_n = h_s - (y1 - y0) * math.tan(math.radians(SUPPORT_SLOPE_DEG))
        self.post_y_s, self.post_y_n = y0 + half, y1 - half
        self.slope = (self.h_s - self.h_n) / (self.post_y_n - self.post_y_s)
        posts = []
        for label, px, py in (("SW", x0 + half, y0 + half), ("SE", x1 - half, y0 + half),
                              ("NW", x0 + half, y1 - half), ("NE", x1 - half, y1 - half)):
            dx, dy = self.adjust.post_shift.get(label, (0.0, 0.0))
            px, py = px + dx, py + dy
            if not (x0 + half - 1e-9 <= px <= x1 - half + 1e-9 and y0 + half - 1e-9 <= py <= y1 - half + 1e-9):
                raise ValueError("post shift leaves the footprint: " + label)
            # Moved posts stay on the original support plane.
            posts.append((label, px, py, self.h_s - self.slope * (py - self.post_y_s)))
        self.posts = tuple(posts)
        e = p.overhang_m
        self.outer = (x0 - e, x1 + e, y0 - e, y1 + e)
        g = p.gutter_width_m
        self.shell = (x0 - e + g, x1 + e - g, y0 - e + g, y1 + e - g)
        sx0, sx1, sy0, sy1 = self.shell
        self.skylights = skylight_rects(self)
        self.xs = _grid(sx0, sx1, p.grid_step_m, [v for r in self.skylights for v in r[:2]])
        self.ys = _grid(sy0, sy1, p.grid_step_m, [v for r in self.skylights for v in r[2:]])
        self.rise = p.crown_ratio * min(sx1 - sx0, sy1 - sy0)
        self._ku = _warp_exponent(p.peak_u)
        self._kv = _warp_exponent(p.peak_v)
        self._F = [[self._f(x, y) for x in self.xs] for y in self.ys]
        self.z0 = 0.0
        # Lift the eave plane until the shortest bracket reaches bracket_min_h.
        lowest = None
        for _, px, py, top in self.posts:
            plane = bracket_plane(self, px, py)
            for bx, by in _square(px, py, p.bracket_top):
                h = plane(bx, by) - (top + p.cap_plate_t)
                lowest = h if lowest is None else min(lowest, h)
        self.z0 = p.bracket_min_h - lowest + self.adjust.head_extra_m

    def bump(self, x, y):
        sx0, sx1, sy0, sy1 = self.shell
        u = min(1.0, max(0.0, (x - sx0) / (sx1 - sx0)))
        v = min(1.0, max(0.0, (y - sy0) / (sy1 - sy0)))
        return math.sin(math.pi * u ** self._ku) * math.sin(math.pi * v ** self._kv)

    def eave(self, y):
        """Top of shell along its (straight) edge; same tilt as the post tops."""
        return self.h_s + self.z0 - self.slope * (y - self.post_y_s)

    def top(self, x, y):
        return self.eave(y) + self.rise * self.bump(x, y)

    def thickness(self, x, y):
        p = self.params
        return p.edge_thickness_m + (p.crown_thickness_m - p.edge_thickness_m) * self.bump(x, y)

    def under(self, x, y):
        """Exact soffit (used for the shell's own vertices)."""
        return self.top(x, y) - self.thickness(x, y)

    def _f(self, x, y):
        return self.rise * self.bump(x, y) - self.thickness(x, y)

    def under_mesh(self, x, y):
        """Soffit as actually faceted by shell_part (bottom quads split along
        the (i, j+1)-(i+1, j) diagonal); members sit on this, not on the
        exact surface, so they touch the shell instead of nicking it."""
        xs, ys = self.xs, self.ys
        y_eave = y  # the eave plane continues past the shell edge; only f is clamped
        x = min(xs[-1], max(xs[0], x))
        y = min(ys[-1], max(ys[0], y))
        i = _cell(xs, x)
        j = _cell(ys, y)
        a = (x - xs[i]) / (xs[i + 1] - xs[i])
        b = (y - ys[j]) / (ys[j + 1] - ys[j])
        F = self._F
        f00, f10, f01, f11 = F[j][i], F[j][i + 1], F[j + 1][i], F[j + 1][i + 1]
        if a + b <= 1.0:
            f = f00 + a * (f10 - f00) + b * (f01 - f00)
        else:
            f = f11 + (1.0 - a) * (f01 - f11) + (1.0 - b) * (f10 - f11)
        return self.eave(y_eave) + f

    def facet_stations(self, along_x, line, a0, a1):
        """Parameters along an axis-aligned line where the faceted soffit kinks
        (grid lines and quad diagonals)."""
        xs, ys = self.xs, self.ys
        grid, other = (xs, ys) if along_x else (ys, xs)
        out = [g for g in grid]
        j = _cell(other, line)
        frac = (line - other[j]) / (other[j + 1] - other[j])
        frac = min(1.0, max(0.0, frac))
        out += [g + (1.0 - frac) * (g1 - g) for g, g1 in zip(grid, grid[1:])]
        return sorted(t for t in out if a0 + 1e-6 < t < a1 - 1e-6)

    def beam_bottom(self, x, y):
        return self.under_mesh(x, y) - self.params.ring_beam_d


def _square(cx, cy, size):
    h = size / 2.0
    return ((cx - h, cy - h), (cx + h, cy - h), (cx + h, cy + h), (cx - h, cy + h))


# --------------------------------------------------------------------------
# components
# --------------------------------------------------------------------------

def shell_part(frame):
    xs, ys = frame.xs, frame.ys
    nx, ny = len(xs) - 1, len(ys) - 1
    top = [(x, y, frame.top(x, y)) for y in ys for x in xs]
    bot = [(x, y, frame.under(x, y)) for y in ys for x in xs]
    off = len(top)
    w = nx + 1

    def t(i, j):
        return j * w + i

    def solid(i, j):
        if not (0 <= i < nx and 0 <= j < ny):
            return False
        cx, cy = 0.5 * (xs[i] + xs[i + 1]), 0.5 * (ys[j] + ys[j + 1])
        return not any(x0 < cx < x1 and y0 < cy < y1 for x0, x1, y0, y1 in frame.skylights)

    faces = []
    for j in range(ny):
        for i in range(nx):
            if not solid(i, j):
                continue  # rooflight opening
            faces.append((t(i, j), t(i + 1, j), t(i + 1, j + 1), t(i, j + 1)))
            faces.append((off + t(i, j + 1), off + t(i + 1, j + 1),
                          off + t(i + 1, j), off + t(i, j)))
            # Walls wherever the neighbour is not shell: outer edge and opening reveals.
            for (a, b), (ni, nj) in (((t(i, j), t(i + 1, j)), (i, j - 1)),
                                     ((t(i + 1, j), t(i + 1, j + 1)), (i + 1, j)),
                                     ((t(i + 1, j + 1), t(i, j + 1)), (i, j + 1)),
                                     ((t(i, j + 1), t(i, j)), (i - 1, j))):
                if not solid(ni, nj):
                    faces.append((off + a, off + b, b, a))
    # Grid nodes inside an opening are unused: drop them and reindex.
    verts = top + bot
    used = sorted({v for f in faces for v in f})
    remap = dict((old, new) for new, old in enumerate(used))
    part = RoofPart("Shell", "shell", tuple(verts[k] for k in used),
                    tuple(tuple(remap[v] for v in f) for f in faces))
    if signed_volume(part) <= 0.0:  # under_mesh assumes this face order
        raise ValueError("shell faces inverted")
    return part


def skylight_glass_plane(frame, rect):
    """Rooflight glazing plane z(y): falls north with the eave tilt and clears
    the shell top by skylight_upstand all round the opening."""
    p = frame.params
    x0, x1, y0, y1 = rect
    edge = ([(x, y0) for x in frame.xs if x0 - 1e-9 <= x <= x1 + 1e-9]
            + [(x, y1) for x in frame.xs if x0 - 1e-9 <= x <= x1 + 1e-9]
            + [(x0, y) for y in frame.ys if y0 - 1e-9 <= y <= y1 + 1e-9]
            + [(x1, y) for y in frame.ys if y0 - 1e-9 <= y <= y1 + 1e-9])
    a = max(frame.top(x, y) + p.skylight_upstand + frame.slope * (y - y0) for x, y in edge)
    low = min(frame.under(x, y) for x, y in edge)
    return (lambda y: a - frame.slope * (y - y0)), low


def skylight_kerb_stations(frame, rect):
    """Opening boundary nodes, anticlockwise from the SW corner, with the inward
    inset direction for each (diagonal at corners, normal along edges)."""
    x0, x1, y0, y1 = rect
    xs = [x for x in frame.xs if x0 - 1e-9 <= x <= x1 + 1e-9]
    ys = [y for y in frame.ys if y0 - 1e-9 <= y <= y1 + 1e-9]
    out = [(x0, y0, 1, 1)] + [(x, y0, 0, 1) for x in xs[1:-1]]
    out += [(x1, y0, -1, 1)] + [(x1, y, -1, 0) for y in ys[1:-1]]
    out += [(x1, y1, -1, -1)] + [(x, y1, 0, -1) for x in reversed(xs[1:-1])]
    out += [(x0, y1, 1, -1)] + [(x0, y, 1, 0) for y in reversed(ys[1:-1])]
    return out


def skylight_parts(frame):
    """Kerb (收边) lining each opening + sloped glazing on top of it.

    The kerb has a station at every shell node round the opening, so its outer
    face is exactly the opening reveal and its bottom traces the soffit edge
    with a 10 mm drip -- no raw shell edge shows and nothing hangs down."""
    p = frame.params
    kt = p.skylight_kerb_t
    drip = p.skylight_drip
    for n, rect in enumerate(frame.skylights):
        x0, x1, y0, y1 = rect
        plane, _ = skylight_glass_plane(frame, rect)
        loops = []
        for cx, cy, sx, sy in skylight_kerb_stations(frame, rect):
            ix, iy = cx + sx * kt, cy + sy * kt
            low = frame.under(cx, cy) - drip
            loops.append([(cx, cy, low), (ix, iy, low), (ix, iy, plane(iy)), (cx, cy, plane(cy))])
        yield _loft("Skylight_{:02d}_Kerb".format(n + 1), "skylight_kerb", loops, closed=True)
        corners = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
        yield _loft("Skylight_{:02d}_Glass".format(n + 1), "skylight_glass", [
            [(x, y, plane(y)) for x, y in corners],
            [(x, y, plane(y) + p.skylight_glass_t) for x, y in corners],
        ])


def gutter_part(frame):
    """U-channel ring; outer wall doubles as the eave fascia and drip line."""
    p = frame.params
    ox0, ox1, oy0, oy1 = frame.outer
    g, wt, d, lip = p.gutter_width_m, p.gutter_wall_m, p.gutter_depth_m, p.gutter_lip_drop_m
    # (inward offset from the outer face, z relative to the eave plane)
    profile = ((g, -lip), (g - wt, -lip), (g - wt, -d + wt), (wt, -d + wt),
               (wt, -lip), (0.0, -lip), (0.0, -d), (g, -d))
    loops = []
    for cx, cy, sx, sy in ((ox0, oy0, 1, 1), (ox1, oy0, -1, 1),
                           (ox1, oy1, -1, -1), (ox0, oy1, 1, -1)):
        loop = []
        for inset, dz in profile:
            x, y = cx + sx * inset, cy + sy * inset
            loop.append((x, y, frame.eave(y) + dz))
        loops.append(loop)
    return _loft("Gutter_Fascia", "gutter", loops, closed=True)


def _soffit_member(name, kind, frame, start, end, width, depth):
    """Axis-aligned member whose top follows the faceted shell soffit.

    Stations fall on every grid line and quad diagonal its two top edges
    cross, so the top edges lie on the shell's own facets."""
    (ax, ay), (bx, by) = start, end
    along_x = abs(by - ay) < 1e-12
    a0, a1 = (ax, bx) if along_x else (ay, by)
    h = width / 2.0
    line = ay if along_x else ax
    kinks = set(frame.facet_stations(along_x, line - h, a0, a1))
    kinks.update(frame.facet_stations(along_x, line + h, a0, a1))
    stations = [a0]
    for t in sorted(kinks) + [a1]:
        if t - stations[-1] > 1e-4:  # diagonal crossings can coincide with grid lines
            stations.append(t)
    stations[-1] = a1
    loops = []
    for s in stations:
        if along_x:
            left, right = (s, ay + h), (s, ay - h)
        else:
            left, right = (ax - h, s), (ax + h, s)
        zl, zr = frame.under_mesh(*left), frame.under_mesh(*right)
        loops.append([(left[0], left[1], zl - depth), (right[0], right[1], zr - depth),
                      (right[0], right[1], zr), (left[0], left[1], zl)])
    return _loft(name, kind, loops)


def ring_beam_parts(frame):
    p = frame.params
    sx0, sx1, sy0, sy1 = frame.shell
    w = p.ring_beam_w
    c = w / 2.0
    # Outer faces flush with the shell edge, so the gutter hangs clear beside them.
    yield _soffit_member("RingBeam_S", "ring_beam", frame, (sx0, sy0 + c), (sx1, sy0 + c), w, p.ring_beam_d)
    yield _soffit_member("RingBeam_N", "ring_beam", frame, (sx0, sy1 - c), (sx1, sy1 - c), w, p.ring_beam_d)
    yield _soffit_member("RingBeam_W", "ring_beam", frame, (sx0 + c, sy0 + w), (sx0 + c, sy1 - w), w, p.ring_beam_d)
    yield _soffit_member("RingBeam_E", "ring_beam", frame, (sx1 - c, sy0 + w), (sx1 - c, sy1 - w), w, p.ring_beam_d)


def rib_x_positions(frame):
    p = frame.params
    sx0, sx1, _, _ = frame.shell
    lo, hi = sx0 + p.ring_beam_w, sx1 - p.ring_beam_w
    bays = max(2, int(round((hi - lo) / p.rib_spacing_m)))
    return [lo + (hi - lo) * i / bays for i in range(1, bays)]


def rib_parts(frame):
    p = frame.params
    _, _, sy0, sy1 = frame.shell
    for i, x in enumerate(rib_x_positions(frame)):
        # Rib ends butt against the inner faces of the N/S ring beams.
        yield _soffit_member("Rib_{:02d}".format(i + 1), "rib", frame,
                             (x, sy0 + p.ring_beam_w), (x, sy1 - p.ring_beam_w),
                             p.rib_w, p.rib_d)


def post_parts(frame):
    h = POST_SIZE_M / 2.0
    p = frame.params
    for label, px, py, top in frame.posts:
        # Posts stand on their base plates (same top level as before).
        yield _box("Post_" + label, "post", px - h, px + h, py - h, py + h,
                   frame.base + p.base_plate_t, top)


def _solve3(m, v):
    """Cramer's rule for a 3x3 system (pure Python, GH-safe)."""
    def det(a):
        return (a[0][0] * (a[1][1] * a[2][2] - a[1][2] * a[2][1])
                - a[0][1] * (a[1][0] * a[2][2] - a[1][2] * a[2][0])
                + a[0][2] * (a[1][0] * a[2][1] - a[1][1] * a[2][0]))
    d = det(m)
    out = []
    for k in range(3):
        mk = [[v[r] if c == k else m[r][c] for c in range(3)] for r in range(3)]
        out.append(det(mk) / d)
    return out


def beam_bottom_samples(frame, px, py, half):
    """Exact constraint points for a plate under the ring beams over the square
    |x-px|, |y-py| <= half.  Each beam bottom quad is an axis-aligned rectangle in
    plan carrying a bilinear z; z minus any plane is bilinear, so its minimum over
    the rectangle clipped to the square lies at the clipped rectangle's corners."""
    out = []
    for beam in ring_beam_parts(frame):
        v = beam.vertices
        for i in range(len(v) // 4 - 1):
            quad = (v[4 * i], v[4 * i + 1], v[4 * i + 4], v[4 * i + 5])
            xs_ = sorted({round(q[0], 12) for q in quad})
            ys_ = sorted({round(q[1], 12) for q in quad})
            if len(xs_) != 2 or len(ys_) != 2:
                raise ValueError("ring-beam bottom quad is not an axis-aligned rectangle")
            (xa, xb), (ya, yb) = xs_, ys_
            z = {(round(q[0], 12), round(q[1], 12)): q[2] for q in quad}
            cx0, cx1 = max(xa, px - half), min(xb, px + half)
            cy0, cy1 = max(ya, py - half), min(yb, py + half)
            if cx0 > cx1 or cy0 > cy1:
                continue
            for x in (cx0, cx1):
                for y in (cy0, cy1):
                    u, t = (x - xa) / (xb - xa), (y - ya) / (yb - ya)
                    zz = ((1 - u) * (1 - t) * z[(xa, ya)] + u * (1 - t) * z[(xb, ya)]
                          + (1 - u) * t * z[(xa, yb)] + u * t * z[(xb, yb)])
                    out.append((x, y, zz))
    return out


def bracket_plane(frame, px, py):
    """Planar bracket top lying just under the ring-beam soffit it carries.

    Least-squares plane through beam-bottom samples over the bracket top
    (only where a ring beam actually is), lowered to the lowest residual so
    the plate never rises into a beam.  Returns f(x, y) -> z."""
    p = frame.params
    sx0, sx1, sy0, sy1 = frame.shell
    w = p.ring_beam_w
    half = p.bracket_top / 2.0
    n = 8
    samples = []
    for i in range(n + 1):
        for j in range(n + 1):
            x = px - half + p.bracket_top * i / n
            y = py - half + p.bracket_top * j / n
            inside = sx0 - 1e-9 <= x <= sx1 + 1e-9 and sy0 - 1e-9 <= y <= sy1 + 1e-9
            on_beam = (y <= sy0 + w or y >= sy1 - w or x <= sx0 + w or x >= sx1 - w)
            if inside and on_beam:
                samples.append((x - px, y - py, frame.beam_bottom(x, y)))
    if len(samples) < 3:
        z = frame.beam_bottom(px, py)
        return lambda x, y: z
    sxx = sum(a * a for a, _, _ in samples)
    sxy = sum(a * b for a, b, _ in samples)
    syy = sum(b * b for _, b, _ in samples)
    sx_ = sum(a for a, _, _ in samples)
    sy_ = sum(b for _, b, _ in samples)
    sz = sum(z for _, _, z in samples)
    sxz = sum(a * z for a, _, z in samples)
    syz = sum(b * z for _, b, z in samples)
    gx, gy, c = _solve3([[sxx, sxy, sx_], [sxy, syy, sy_], [sx_, sy_, len(samples)]], [sxz, syz, sz])
    # Lower the plane under the ring beams' *delivered* bottom faces over the plate:
    # bilinear samples of every bottom quad, kept where they lie over the plate square
    # (grid samples of the soffit function alone missed ~4 mm on pav 5).
    samples += [(x - px, y - py, z) for x, y, z in beam_bottom_samples(frame, px, py, half)]
    c -= max(c + gx * a + gy * b - z for a, b, z in samples)
    return lambda x, y: c + gx * (x - px) + gy * (y - py)


def post_head_parts(frame):
    p = frame.params
    for label, px, py, top in frame.posts:
        plate_top = top + p.cap_plate_t
        (x0, y0), _, (x1, y1), _ = _square(px, py, p.cap_plate)
        yield _box("CapPlate_" + label, "cap_plate", x0, x1, y0, y1, top, plate_top)
        bottom = [(x, y, plate_top) for x, y in _square(px, py, p.bracket_base)]
        plane = bracket_plane(frame, px, py)
        upper = [(x, y, plane(x, y)) for x, y in _square(px, py, p.bracket_top)]
        yield _loft("Bracket_" + label, "bracket", [bottom, upper])


def drainage_parts(frame):
    """Gutter outlets over the two north posts feed the hollow posts."""
    p = frame.params
    oy1 = frame.outer[3]
    for label, px, py, top in frame.posts[2:]:
        cx, cy = px, oy1 - p.gutter_width_m / 2.0
        (x0, y0), _, (x1, y1), _ = _square(cx, cy, p.leader)
        z_top = min(frame.eave(y) for y in (y0, y1)) - p.gutter_depth_m  # under the gutter soffit
        plane = bracket_plane(frame, px, py)
        z_bot = max(plane(x, y) for x, y in _square(cx, cy, p.leader))  # sits on the bracket
        yield _box("Leader_" + label, "leader", x0, x1, y0, y1, z_bot, z_top)
        face_y = py + POST_SIZE_M / 2.0
        z = frame.base + 0.05
        yield _box("Spout_" + label, "spout", px - p.spout / 2.0, px + p.spout / 2.0,
                   face_y, face_y + p.spout, z, z + p.spout)


def _overlaps(a, b):
    return all(a[2 * k] < b[2 * k + 1] - 1e-9 and b[2 * k] < a[2 * k + 1] - 1e-9 for k in range(3))


def place_footing(frame, px, py, keepouts):
    """Pad centred on the post, kept inside the roof outline where possible and
    pushed (minimum move, still bearing under part of the post) out of any
    keep-out concrete.  Returns (x0, x1, y0, y1, z0, z1) or None."""
    p = frame.params
    s = p.footing
    top = frame.base - p.footing_top_drop
    z0, z1 = top - p.footing_depth, top
    ox0, ox1, oy0, oy1 = frame.outer
    fx = min(max(px - s / 2.0, ox0), ox1 - s)
    fy = min(max(py - s / 2.0, oy0), oy1 - s)
    h = POST_SIZE_M / 2.0
    post = (px - h, px + h, py - h, py + h)

    def box(x, y):
        return (x, x + s, y, y + s, z0, z1)

    def ok(b):
        bears = b[0] < post[1] and post[0] < b[1] and b[2] < post[3] and post[2] < b[3]
        return bears and not any(_overlaps(b, k) for k in keepouts)

    if ok(box(fx, fy)):
        return box(fx, fy)
    options = []
    for k in keepouts:
        if not _overlaps(box(fx, fy), k):
            continue
        for x, y in ((k[0] - s, fy), (k[1], fy), (fx, k[2] - s), (fx, k[3])):
            if ok(box(x, y)):
                options.append((abs(x - fx) + abs(y - fy), x, y))
    if not options:
        return None
    _, x, y = min(options)
    return box(x, y)


def post_foot_parts(frame, keepouts=()):
    p = frame.params
    for label, px, py, _ in frame.posts:
        (a, b), _, (c, d), _ = _square(px, py, p.base_plate)
        yield _box("BasePlate_" + label, "base_plate", a, c, b, d,
                   frame.base, frame.base + p.base_plate_t)
        if p.include_footing:
            pad = place_footing(frame, px, py, keepouts)
            if pad is not None:
                yield _box("Footing_" + label, "footing", *pad)


def pavilion_detail_parts(spec, params=None, include_posts=True, adjust=None, keepouts=None):
    """Yield every closed part of one detailed pavilion.

    adjust: PavilionAdjust (default: CLUSTER_ADJUSTMENTS lookup, NO_ADJUST to disable).
    keepouts: boxes footings must avoid (default: pump room + manhole)."""
    params = params or ShellRoofParameters()
    if keepouts is None:
        keepouts = footing_keepouts()
    frame = ShellFrame(spec, params, adjust)
    yield shell_part(frame)
    for part in skylight_parts(frame):
        yield part
    yield gutter_part(frame)
    for gen in (ring_beam_parts, rib_parts, post_head_parts, drainage_parts):
        for part in gen(frame):
            yield part
    for part in post_foot_parts(frame, keepouts):
        yield part
    if include_posts:
        for part in post_parts(frame):
            yield part


def default_specs(count=4):
    """(x0, x1, y0, y1, base, h_south) for the first ``count`` layout rows."""
    return [row[:5] + (row[-1],) for row in PAVILION_LAYOUT[:count]]
