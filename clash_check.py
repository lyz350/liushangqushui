# -*- coding: utf-8 -*-
"""Mesh-level clash (interpenetration) self-check for the SW pavilion cluster.

    .venv/bin/python clash_check.py              # cluster vs cluster + cluster vs detailed site
    .venv/bin/python clash_check.py --baseline   # same, with the old (pre-TK-7Q4M) pavilions

Method (R7, after Vera TK-V7R2 / -R1 / -R2 / -R3)
  1. broad phase: axis-aligned boxes; overlaps thinner than the contact tolerance
     are dropped;
  2. surface crossing: triangle/triangle (Moeller interval) -- each triangle must
     have vertices on both sides of the other's plane by more than ``tol``;
  3. volume sampling: a box grid over the common bounding box plus seeds on both
     solids' own faces pushed inside by a ladder of depths (1.55 mm x 1.4^k, up to
     each solid's thickness 2V/A), so coplanar faces, identical cross-sections,
     slender/thin members and full containment are caught.  For every seed inside
     both solids the chord of the common volume is measured along the axes and the
     local face normals with exact ray/triangle exit distances (no sampled probe
     positions, no bisection); the seed's thickness is its smallest chord.
  Target criterion: a clash is (a) a common volume thicker than 3 mm, or (b) surfaces
  that mutually pierce by more than 3 mm even if the common volume is thinner (a thin
  plate cut through a solid).  Touching and overlaps up to 3 mm are contact.
  Detection and depth are HEURISTIC APPROXIMATIONS of that target: depth is the
  smallest chord among the probe directions (exact for slabs whose normal is a probe
  direction, otherwise up to 1/cos of the angle too large); for (b) seeds at 0.5 mm
  resolution; the plane-distance figure only as a labelled last resort.  Overlaps
  narrower than the face seed spacing (20 mm) along a face, or falling between the
  seed depths / probe directions sampled locally, can still be missed.
  Allowed embedment only via rules with geometric limits.  Also: 3/4/5 pavilion
  counts, stair/lift/lectern vs site, lift platform travel envelope.
  Result wording: "this model, self-checked with the current detection implementation,
  produced zero alarms" -- not a proof of no intersection.

Context solids are rebuilt exactly from the primitives detailed_3d_model.py
passes to its brep factories (rhino3dm cannot mesh Breps offline).
"""

from __future__ import annotations

import argparse
import inspect
import math
import os
import tempfile
from collections import namedtuple

import numpy as np

CONTACT_TOL_M = 0.003
Solid = namedtuple("Solid", "name group kind tris bbox")
Clash = namedtuple("Clash", "a b depth_m overlap_m mode")

# Embedment that is construction, not a clash: pad footings cast into the
# paved terrace build-up (SW_Terrace_* is the 0.30 m paving/fill mass).
def _within_xy(bbox, zone, tol):
    """bbox = Solid.bbox (xmin, ymin, zmin, xmax, ymax, zmax); zone = (x0, x1, y0, y1)."""
    return (bbox[0] >= zone[0] - tol and bbox[3] <= zone[1] + tol
            and bbox[1] >= zone[2] - tol and bbox[4] <= zone[3] + tol)


FOOTING_SCAN_M = 0.01   # scan-line spacing of the footing support check


def _line_intervals(X, axis, c1, c2, z):
    """Inside intervals of solid X along the horizontal line parallel to `axis` (0 = x,
    1 = y) through the other plan coordinate c1 at height z: exact line/triangle hits,
    paired by parity.  c2 is a tiny skew so the line misses mesh edges."""
    o = 1 - axis
    T = X.tris
    a, b, c = T[:, 0], T[:, 1], T[:, 2]
    # barycentric test of (c1, z) in the triangle projected on the (other, z) plane
    pa, pb, pc = a[:, [o, 2]], b[:, [o, 2]], c[:, [o, 2]]
    q = np.array([c1 + c2, z + 0.37 * c2])
    v0, v1, v2 = pb - pa, pc - pa, q - pa
    den = v0[:, 0] * v1[:, 1] - v1[:, 0] * v0[:, 1]
    ok = np.abs(den) > 1e-14
    den = np.where(ok, den, 1.0)
    u = (v2[:, 0] * v1[:, 1] - v1[:, 0] * v2[:, 1]) / den
    v = (v0[:, 0] * v2[:, 1] - v2[:, 0] * v0[:, 1]) / den
    hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1)
    t = np.sort((a[:, axis] + u * (b[:, axis] - a[:, axis]) + v * (c[:, axis] - a[:, axis]))[hit])
    return [(t[k], t[k + 1]) for k in range(0, len(t) - 1, 2)]


def _uncovered(span, intervals, tol=1e-4):
    """First point of [span] not covered by the union of intervals (None if covered)."""
    lo, hi = span
    for a, b in sorted(intervals):
        if a > lo + tol:
            break
        lo = max(lo, b)
        if lo >= hi - tol:
            return None
    return lo if lo < hi - tol else None


def _footing_rule(A, B, tol, hosts=()):
    """Pad footing cast into the paved SW terrace fill: must stay under the paving
    top (>= 10 mm), not reach below the fill mass, and lie wholly within the fill in
    plan.  Support = the union of all terrace pieces, checked by scan lines every 10 mm
    in both plan directions with exact covered intervals along each line, so a gap of
    any width crossing the footing is found (Vera R1: 50 mm beyond the edge; R2: a 200 mm
    gap between pieces; R3: a 1 m footing over a 120 mm gap passed the 5 x 5 grid)."""
    zmid = 0.5 * (A.bbox[2] + A.bbox[5])
    hosts = list(hosts or (B,))
    x0, y0, x1, y1 = A.bbox[0], A.bbox[1], A.bbox[3], A.bbox[4]
    for axis, (s0, s1), (c0, c1) in ((0, (x0, x1), (y0, y1)), (1, (y0, y1), (x0, x1))):
        n = max(2, int(math.ceil((c1 - c0) / FOOTING_SCAN_M)) + 1)
        for c in np.linspace(c0 + 0.001, c1 - 0.001, n):
            iv = []
            for h in hosts:
                z = min(max(zmid, h.bbox[2] + 1e-4), h.bbox[5] - 1e-4)
                iv += _line_intervals(h, axis, c, 1.3e-7, z)
            gap = _uncovered((s0 + 0.001, s1 - 0.001), iv)
            if gap is not None:
                pt = (gap, c) if axis == 0 else (c, gap)
                return "footing plan point (%.3f, %.3f) outside the terrace fill" % pt
    if A.bbox[5] > B.bbox[5] - 0.01 + 1e-9:
        return "footing top %.3f not >= 10 mm below terrace top %.3f" % (A.bbox[5], B.bbox[5])
    if A.bbox[2] < B.bbox[2] - tol:
        return "footing bottom %.3f below terrace bottom %.3f" % (A.bbox[2], B.bbox[2])
    return None


# Construction embedment, not clashes -- each with geometric limits; a pair that
# matches a pattern but breaks its limit is reported as a clash.
def _wet_plinth(plinth, pool, tol, hosts):
    # R12 main showcase: only the basalt base / bluestone dais stand in the shallow pool,
    # wholly over the shallow floor, seated on it, rising at most 0.10 m above the water.
    if not _within_xy(plinth.bbox, pool.bbox[[0, 3, 1, 4]], tol) or plinth.bbox[2] < pool.bbox[2] - tol:
        return "plinth not over shallow floor"
    if plinth.bbox[5] > pool.bbox[5] + .10 + tol:
        return "plinth more than 0.10 m out of the water"


def _riding(part, host, tol, hosts):
    """R11: the wall carriage wraps the C-channel and engages the sprocket; on the
    turns carriage and horizontal arm pass the south slot of the housing.  Allowed
    only when the part's rail point lies on the rail centreline (1 mm)."""
    from liushang_core import ShowcaseTrackModel
    from r8_metrics import default_params
    tr = ShowcaseTrackModel(default_params())
    x, z = .5 * (part.bbox[0] + part.bbox[3]), .5 * (part.bbox[2] + part.bbox[5])
    half = .5 * tr.straight_span_m
    if host.name.startswith("GuideRail_"):
        on = (abs(x - tr.x_center) <= half + 1e-6
              and min(abs(z - tr.rail_z_up), abs(z - tr.rail_z_down)) <= 1e-3)
    else:
        ex = tr.x_center + (half if host.name.endswith("_East") else -half)
        on = abs(math.hypot(x - ex, z - tr.rail_z_center) - tr.turn_radius_m) <= 1e-3
    if not on:
        return "rail point (%.3f, %.3f) off the rail centreline" % (x, z)
    if part.bbox[4] > tr.wall_back_y + tol:
        return "part behind the rail back plate"


# (name, test for the embedded solid, test for the host, limit check)
ALLOWED_RULES = (
    ("carriage / L-bracket arm riding the rail", lambda s: s.name.endswith(("_WallCarriage", "_LBracket_Arm_36x60")),
     lambda s: s.name.startswith(("GuideRail_", "Sprocket_")), _riding),
    ("main showcase plinth in shallow water", lambda s: s.name.startswith("MainShowcase_Plinth_"),
     lambda s: s.name == "Water_Main_Pool_Shallow", _wet_plinth),
    ("footing in SW terrace fill", lambda s: s.kind == "footing", lambda s: s.name.startswith("SW_Terrace_"),
     _footing_rule),
    # R6: no lift rule any more -- the tier terraces are cut around the shaft, so any lift
    # part inside a terrace is a real clash (Vera TK-V7R2-R1: the old rule passed a box
    # filling the whole platform travel).
)
# Elements added in R4/R5 that are checked against every other site solid.
NEW_SITE_PREFIXES = ("西楼梯", "WestStair_", "WestLift_", "Lectern_", "Nosing_", "Tactile_", "Light_",
                     # R8: bamboo paving, stone bridge, vertical display boards
                     "Bamboo_", "EastBridge_", "DisplayBoard_", "MainShowcase_", "ToothPlate_")
# R11: the kinetic showcase layer (cases, L brackets, carriages, rails, sprockets) at t=0.
# Each showcase is one assembly; different assemblies and the static site may only touch.
TRACK_PREFIXES = ("Showcase_", "GuideRail_", "Sprocket_")
# R8 elements whose own parts are also checked against each other (they may only touch)
INTRA_CHECKED_PREFIXES = ("Bamboo_", "EastBridge_", "DisplayBoard_", "MainShowcase_", "ToothPlate_")


# ---------------------------------------------------------------------------
# solids
# ---------------------------------------------------------------------------

CYLINDER_EXCESS_M = 0.001


def cylinder_sides(r, excess=CYLINDER_EXCESS_M, minimum=24):
    """Fewest polygon sides (>= minimum) whose circumscribed radial excess is <= excess."""
    if r <= 0:
        return minimum
    n = math.ceil(math.pi / math.acos(1.0 / (1.0 + excess / r)))
    return max(minimum, int(n))


def cylinder_excess(r, n=None):
    n = cylinder_sides(r) if n is None else n
    return r * (1.0 / math.cos(math.pi / n) - 1.0)


def _solid(name, group, kind, tris):
    tris = np.asarray(tris, dtype=float).reshape(-1, 3, 3)
    flat = tris.reshape(-1, 3)
    return Solid(name, group, kind, tris, np.concatenate([flat.min(0), flat.max(0)]))


def solid_from_part(part, group, prefix=""):
    tris = []
    for f in part.faces:
        v = [part.vertices[i] for i in f]
        tris.append((v[0], v[1], v[2]))
        if len(v) == 4:
            tris.append((v[0], v[2], v[3]))
    return _solid(prefix + part.name, group, part.kind, tris)


def _ear_clip(poly):
    """Triangulate a simple 2D polygon; returns index triples."""
    pts = [tuple(p) for p in poly]
    area = sum(pts[i][0] * pts[i - 1][1] - pts[i - 1][0] * pts[i][1] for i in range(len(pts)))
    idx = list(range(len(pts)))
    if area > 0:  # make CCW (the sum above is -2A for CCW)
        idx.reverse()

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    out = []
    guard = 0
    while len(idx) > 3 and guard < 10000:
        guard += 1
        for k in range(len(idx)):
            i0, i1, i2 = idx[k - 1], idx[k], idx[(k + 1) % len(idx)]
            a, b, c = pts[i0], pts[i1], pts[i2]
            if cross(a, b, c) <= 1e-12:
                continue
            if any(cross(a, b, pts[j]) >= 0 and cross(b, c, pts[j]) >= 0 and cross(c, a, pts[j]) >= 0
                   for j in idx if j not in (i0, i1, i2)):
                continue
            out.append((i0, i1, i2))
            idx.pop(k)
            break
        else:  # degenerate (collinear) leftovers
            idx.pop(0)
    if len(idx) == 3:
        out.append(tuple(idx))
    return out


def _prism(name, group, poly_lo, poly_hi):
    """Prism between two congruent 3D loops (same vertex order); caps via ear clipping."""
    n = len(poly_lo)
    tris = []
    for i in range(n):
        j = (i + 1) % n
        tris += [(poly_lo[i], poly_lo[j], poly_hi[j]), (poly_lo[i], poly_hi[j], poly_hi[i])]
    return tris


def _cap(loop3d, plane_xy):
    return [(loop3d[a], loop3d[b], loop3d[c]) for a, b, c in _ear_clip(plane_xy)]


def solid_from_primitive(name, prim):
    kind, args = prim
    if kind == "box":
        x0, x1, y0, y1, z0, z1 = args
        x0, x1 = sorted((x0, x1))
        y0, y1 = sorted((y0, y1))
        z0, z1 = sorted((z0, z1))
        lo = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)]
        hi = [(x, y, z1) for x, y, _ in lo]
        tris = _prism(name, "site", lo, hi) + _cap(lo, [p[:2] for p in lo]) + _cap(hi, [p[:2] for p in hi])
    elif kind == "polygon":
        verts, zb, zt = args
        lo = [(x, y, zb) for x, y in verts]
        hi = [(x, y, zt) for x, y in verts]
        tris = _prism(name, "site", lo, hi) + _cap(lo, verts) + _cap(hi, verts)
    elif kind == "sloped_y":
        xs, xe, ys, ye, za, zb, t = args
        prof = [(xs, za), (xe, zb), (xe, zb - t), (xs, za - t)]
        lo = [(x, ys, z) for x, z in prof]
        hi = [(x, ye, z) for x, z in prof]
        tris = _prism(name, "site", lo, hi) + _cap(lo, prof) + _cap(hi, prof)
    elif kind == "xz_prism":
        # R8: an (x, z) profile extruded along +y from y0 to y1 (stone bridge voussoirs, balustrade, drum stones)
        prof, y0, y1 = args
        lo = [(x, y0, z) for x, z in prof]
        hi = [(x, y1, z) for x, z in prof]
        tris = _prism(name, "site", lo, hi) + _cap(lo, prof) + _cap(hi, prof)
    elif kind == "housing":
        cx, y_back, cz, r_in, r_out, depth, face_west, steps = args
        start = 0.5 * math.pi if face_west else -0.5 * math.pi
        angs = [start + math.pi * s / steps for s in range(steps + 1)]
        prof = ([(r_out * math.cos(a), r_out * math.sin(a)) for a in angs]
                + [(r_in * math.cos(a), r_in * math.sin(a)) for a in reversed(angs)])
        # local profile (x, y) extruded along local z, then rotated +90deg about X
        lo = [(cx + x, y_back, cz + y) for x, y in prof]
        hi = [(cx + x, y_back - depth, cz + y) for x, y in prof]
        tris = _prism(name, "site", lo, hi) + _cap(lo, prof) + _cap(hi, prof)
    elif kind == "cylinder":
        pa, pb, r = args
        pa, pb = np.array(pa, float), np.array(pb, float)
        axis = pb - pa
        axis /= np.linalg.norm(axis)
        helper = np.array([1.0, 0, 0]) if abs(axis[0]) < 0.9 else np.array([0, 1.0, 0])
        u = np.cross(axis, helper)
        u /= np.linalg.norm(u)
        w = np.cross(axis, u)
        n = cylinder_sides(r)
        # Circumscribed polygon (apothem = r): the prism contains the true cylinder, so the
        # approximation can only over-report, never hide a penetration.  Sides adapt to the
        # radius so the radial excess r(1/cos(pi/n) - 1) stays <= CYLINDER_EXCESS_M (1 mm, a third
        # of the contact tolerance): 24 sides up to r = 0.115 m, 48 for the 446 mm sprocket.
        rc = r / math.cos(math.pi / n)
        ring = [math.cos(2 * math.pi * k / n) * u * rc + math.sin(2 * math.pi * k / n) * w * rc for k in range(n)]
        lo = [tuple(pa + d) for d in ring]
        hi = [tuple(pb + d) for d in ring]
        tris = _prism(name, "site", lo, hi)
        tris += [(tuple(pa), lo[(k + 1) % n], lo[k]) for k in range(n)]
        tris += [(tuple(pb), hi[k], hi[(k + 1) % n]) for k in range(n)]
    else:
        raise ValueError(kind)
    return _solid(name, "site", kind, tris)


# ---------------------------------------------------------------------------
# geometry tests
# ---------------------------------------------------------------------------

def _bbox_overlap(a, b, tol):
    return bool(np.all(a[:3] < b[3:] - tol) and np.all(b[:3] < a[3:] - tol))


def _crossings(A, B, tol, chunk=400):
    """Max two-sided penetration over crossing triangle pairs (0.0 if none)."""
    lo = np.maximum(A.bbox[:3], B.bbox[:3]) - tol
    hi = np.minimum(A.bbox[3:], B.bbox[3:]) + tol

    def near(tris):
        tmin, tmax = tris.min(1), tris.max(1)
        keep = np.all(tmax >= lo, 1) & np.all(tmin <= hi, 1)
        return tris[keep]

    ta, tb = near(A.tris), near(B.tris)
    if not len(ta) or not len(tb):
        return 0.0
    nb = np.cross(tb[:, 1] - tb[:, 0], tb[:, 2] - tb[:, 0])
    nb_len = np.linalg.norm(nb, axis=1)
    okb = nb_len > 1e-12
    tb, nb = tb[okb], nb[okb] / nb_len[okb, None]
    bmin, bmax = tb.min(1), tb.max(1)
    best = 0.0
    for s in range(0, len(ta), chunk):
        a = ta[s:s + chunk]
        na = np.cross(a[:, 1] - a[:, 0], a[:, 2] - a[:, 0])
        na_len = np.linalg.norm(na, axis=1)
        oka = na_len > 1e-12
        a, na = a[oka], na[oka] / na_len[oka, None]
        if not len(a):
            continue
        amin, amax = a.min(1), a.max(1)
        cand = (np.all(amin[:, None, :] < bmax[None, :, :] - tol, 2)
                & np.all(bmin[None, :, :] < amax[:, None, :] - tol, 2))
        ia, ib = np.nonzero(cand)
        if not len(ia):
            continue
        TA, TB, NA, NB = a[ia], tb[ib], na[ia], nb[ib]
        dA = np.einsum("kij,kj->ki", TA - TB[:, None, 0], NB)  # A verts vs B plane
        dB = np.einsum("kij,kj->ki", TB - TA[:, None, 0], NA)
        span = ((dA.max(1) > tol) & (dA.min(1) < -tol) & (dB.max(1) > tol) & (dB.min(1) < -tol))
        if not span.any():
            continue
        TA, TB, NA, NB, dA, dB = TA[span], TB[span], NA[span], NB[span], dA[span], dB[span]
        D = np.cross(NA, NB)
        D_len = np.linalg.norm(D, axis=1)
        par = D_len > 1e-9
        TA, TB, dA, dB, D = TA[par], TB[par], dA[par], dB[par], D[par] / D_len[par, None]
        ia_lo, ia_hi = _interval(TA, dA, D)
        ib_lo, ib_hi = _interval(TB, dB, D)
        overlap = np.minimum(ia_hi, ib_hi) - np.maximum(ia_lo, ib_lo)
        hit = overlap > tol
        if hit.any():
            depth = np.minimum(np.minimum(dA.max(1), -dA.min(1)), np.minimum(dB.max(1), -dB.min(1)))
            best = max(best, float(depth[hit].max()))
    return best


def _interval(T, d, D):
    p = np.einsum("kij,kj->ki", T, D)
    lo = np.full(len(T), np.inf)
    hi = np.full(len(T), -np.inf)
    for i, j in ((0, 1), (1, 2), (2, 0)):
        cross = d[:, i] * d[:, j] < 0
        t = np.where(cross, p[:, i] + (p[:, j] - p[:, i]) * d[:, i] / np.where(cross, d[:, i] - d[:, j], 1.0), 0.0)
        lo = np.where(cross, np.minimum(lo, t), lo)
        hi = np.where(cross, np.maximum(hi, t), hi)
    return lo, hi


def points_inside(solid, pts, chunk=256):
    """Ray-parity inside test for many points at once (skewed ray avoids edges);
    points outside the solid's bounding box are rejected first, the rest chunked."""
    P = np.asarray(pts, float).reshape(-1, 3)
    out = np.zeros(len(P), bool)
    cand = np.nonzero(np.all(P >= solid.bbox[:3] - 1e-12, 1) & np.all(P <= solid.bbox[3:] + 1e-12, 1))[0]
    for k in range(0, len(cand), chunk):
        idx = cand[k:k + chunk]
        out[idx] = _points_inside_raw(solid, P[idx])
    return out


def _points_inside_raw(solid, P):
    d = np.array([0.0137, 0.0071, 1.0])
    d /= np.linalg.norm(d)
    v0, v1, v2 = solid.tris[:, 0], solid.tris[:, 1], solid.tris[:, 2]
    e1, e2 = v1 - v0, v2 - v0
    h = np.cross(d, e2)                                  # (T,3)
    det = np.einsum("ij,ij->i", e1, h)
    ok = np.abs(det) > 1e-14
    inv = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
    s_ = P[:, None, :] - v0[None, :, :]                  # (P,T,3)
    u = inv[None, :] * np.einsum("ptj,tj->pt", s_, h)
    q = np.cross(s_, e1[None, :, :])
    v = inv[None, :] * np.einsum("j,ptj->pt", d, q)
    t = inv[None, :] * np.einsum("tj,ptj->pt", e2, q)
    hits = ok[None, :] & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-9)
    return hits.sum(1) % 2 == 1


def point_inside(solid, pt):
    return bool(points_inside(solid, [pt])[0])


_AXES = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]], float)



def _probe_dirs(A, B, lo, hi, limit=12):
    """Axes plus the distinct face normals of both solids near the overlap box (so a
    slanted plate is probed across its true thickness, not along a tilted axis)."""
    dirs = [np.array(v, float) for v in ((1, 0, 0), (0, 1, 0), (0, 0, 1))]
    counts = {}
    for X in (A, B):
        tmin, tmax = X.tris.min(1), X.tris.max(1)
        near = X.tris[np.all(tmax >= lo, 1) & np.all(tmin <= hi, 1)]
        if not len(near):
            continue
        n = np.cross(near[:, 1] - near[:, 0], near[:, 2] - near[:, 0])
        ln = np.linalg.norm(n, axis=1)
        n = n[ln > 1e-12] / ln[ln > 1e-12, None]
        for v in n:
            k = int(np.argmax(np.abs(v)))
            v = v if v[k] > 0 else -v                      # canonical sign
            key = tuple(np.round(v, 3))
            counts[key] = counts.get(key, 0) + 1
    for key, _ in sorted(counts.items(), key=lambda kv: -kv[1]):
        v = np.array(key, float)
        v /= np.linalg.norm(v)
        if all(abs(np.dot(v, d)) < 0.999 for d in dirs):
            dirs.append(v)
        if len(dirs) >= 3 + limit:
            break
    return np.array(dirs)


def _near_tris(X, lo, hi, pad=1e-6):
    tmin, tmax = X.tris.min(1), X.tris.max(1)
    return X.tris[np.all(tmax >= lo - pad, 1) & np.all(tmin <= hi + pad, 1)]


def _ray_exit(T, P, d, chunk_elems=400000):
    """Distance from each point of P along direction d to the first crossing of a triangle
    in T (Moller-Trumbore, exact up to round-off); inf where there is none."""
    out = np.full(len(P), np.inf)
    if not len(T) or not len(P):
        return out
    v0 = T[:, 0]
    e1, e2 = T[:, 1] - v0, T[:, 2] - v0
    h = np.cross(d, e2)
    det = np.einsum("ij,ij->i", e1, h)
    ok = np.abs(det) > 1e-15
    if not ok.any():
        return out
    v0, e1, e2, h, det = v0[ok], e1[ok], e2[ok], h[ok], det[ok]
    inv = 1.0 / det
    step = max(1, chunk_elems // len(v0))
    for k in range(0, len(P), step):
        s_ = P[k:k + step, None, :] - v0[None, :, :]
        u = inv[None, :] * np.einsum("ptj,tj->pt", s_, h)
        q = np.cross(s_, e1[None, :, :])
        v = inv[None, :] * np.einsum("j,ptj->pt", d, q)
        t = inv[None, :] * np.einsum("tj,ptj->pt", e2, q)
        hit = (u >= -1e-12) & (v >= -1e-12) & (u + v <= 1 + 1e-12) & (t > 0.0)
        out[k:k + step] = np.where(hit, t, np.inf).min(1)
    return out


def _box_exit(P, d, lo, hi):
    with np.errstate(divide="ignore", invalid="ignore"):
        t = np.where(d > 0, (hi - P) / np.where(d > 0, d, 1.0), np.where(d < 0, (lo - P) / np.where(d < 0, d, 1.0), np.inf))
    return np.maximum(t.min(1), 0.0)


def _exits(A, B, pts, dirs):
    """(n, 2m) distances from each point (inside both A and B) to the boundary of the
    common volume along +d and -d for every probe direction d: the nearer of the exits
    from A, from B and from the common bounding box (common volume is inside it, so only
    triangles touching that box can be hit first).  Continuous segments, not sampled
    positions -- monotonic in r by construction (Vera TK-V7R2-R3)."""
    lo = np.maximum(A.bbox[:3], B.bbox[:3])
    hi = np.minimum(A.bbox[3:], B.bbox[3:])
    TA, TB = _near_tris(A, lo, hi), _near_tris(B, lo, hi)
    cols = []
    for d in dirs:
        for s_ in (1.0, -1.0):
            dd = s_ * np.asarray(d, float)
            cols.append(np.minimum(np.minimum(_ray_exit(TA, pts, dd), _ray_exit(TB, pts, dd)), _box_exit(pts, dd, lo, hi)))
    return np.stack(cols, 1)


def _inside_both(A, B, pts):
    if not len(pts):
        return pts
    pts = pts[points_inside(B, pts)]
    return pts[points_inside(A, pts)] if len(pts) else pts


def _inside_both_eroded(A, B, pts, r, dirs=None):
    """Points inside both solids whose whole probe segments of length r (both senses of
    every probe direction) stay inside the common volume: the exact exit distance along
    each segment is >= r.  Monotonic in r by construction (Vera R2/R3: discrete probe
    positions passed at 8 mm, failed at 16, passed at 80 next to a hole)."""
    pts = _inside_both(A, B, np.asarray(pts, float).reshape(-1, 3))
    if not len(pts):
        return pts
    D = _AXES[::2] if dirs is None else dirs
    return pts[_exits(A, B, pts, D).min(1) >= r]


_THICK_CACHE = {}


def _thickness_estimate(X):
    """2 V / A: the thickness of a plate-like solid (an upper bound for its thinnest part)."""
    key = id(X.tris)
    if key not in _THICK_CACHE:
        a, b, c = X.tris[:, 0], X.tris[:, 1], X.tris[:, 2]
        area = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1).sum()
        vol = abs(np.einsum("ij,ij->i", a, np.cross(b, c)).sum()) / 6.0
        _THICK_CACHE[key] = (X.tris, 2.0 * vol / max(area, 1e-12))   # keep tris alive: id stays unique
    return _THICK_CACHE[key][1]


def _grid_seeds(lo, hi, max_per_axis=9):
    axes = []
    for k in range(3):
        n = int(min(max_per_axis, max(3, math.ceil((hi[k] - lo[k]) / 0.02) + 1)))
        n += (n + 1) % 2                      # odd: the mid-plane is always sampled
        axes.append(np.linspace(lo[k], hi[k], n)[1:-1])
    return np.stack(np.meshgrid(*axes, indexing="ij"), -1).reshape(-1, 3)


def _surface_seeds(X, lo, hi, offset, spacing=0.02, max_points=6000):
    """Points on X's own faces inside the box [lo, hi], pushed `offset` to both sides
    of each face (one side is inside X).  Seeds sit on the members themselves, so
    thin or slender overlaps (20 mm legs, 4 mm plates) are not skipped by a coarse
    box grid (Vera TK-V7R2-R1)."""
    tmin, tmax = X.tris.min(1), X.tris.max(1)
    keep = np.all(tmax >= lo, 1) & np.all(tmin <= hi, 1)
    pts = []
    for tri in X.tris[keep]:
        a, b, c = tri
        n = np.cross(b - a, c - a)
        nl = np.linalg.norm(n)
        if nl < 1e-12:
            continue
        n /= nl
        edge = max(np.linalg.norm(b - a), np.linalg.norm(c - b), np.linalg.norm(a - c))
        m = int(min(40, max(2, math.ceil(edge / spacing))))
        for i in range(1, m):
            for j in range(1, m - i):
                q = a + (b - a) * (i / m) + (c - a) * (j / m)
                pts.append(q + offset * n)
                pts.append(q - offset * n)
    if not pts:
        return np.zeros((0, 3))
    P = np.array(pts)
    P = P[np.all(P >= lo, 1) & np.all(P <= hi, 1)]
    if len(P) > max_points:
        P = P[np.linspace(0, len(P) - 1, max_points).astype(int)]
    return P


def _common_thickness(A, B, tol, seeds, dirs=None, max_seeds=4000):
    """Common-volume thickness estimate: for each seed inside both solids, the chord of the
    common volume through it along every probe direction (axes + local face normals) is
    exit(+d) + exit(-d), from exact ray/triangle distances; the seed's thickness is the
    smallest chord, the pair's is the largest over the seeds.  0.0 unless > tol.
    For a slab whose normal is a probe direction the chord is its thickness wherever the
    seed sits inside it (Vera R3: a 3.03 mm ring overlap was missed when the seed had to
    sit >= 1.5 mm from both faces); otherwise an over-estimate up to 1/cos(angle).
    No bisection, so no monotonicity assumption.  A heuristic still: seeds must land
    inside the common volume."""
    D = _AXES[::2] if dirs is None else dirs
    pts = _inside_both(A, B, np.asarray(seeds, float).reshape(-1, 3))
    if len(pts) > max_seeds:
        pts = pts[np.linspace(0, len(pts) - 1, max_seeds).astype(int)]
    if not len(pts):
        return 0.0
    lo = np.maximum(A.bbox[:3], B.bbox[:3])
    hi = np.minimum(A.bbox[3:], B.bbox[3:])
    TA, TB = _near_tris(A, lo, hi), _near_tris(B, lo, hi)
    chord = np.full(len(pts), np.inf)
    for d in D:
        d = np.asarray(d, float)
        f = np.minimum(np.minimum(_ray_exit(TA, pts, d), _ray_exit(TB, pts, d)), _box_exit(pts, d, lo, hi))
        b = np.minimum(np.minimum(_ray_exit(TA, pts, -d), _ray_exit(TB, pts, -d)), _box_exit(pts, -d, lo, hi))
        chord = np.minimum(chord, f + b)
        keep = chord > tol                       # a seed at or under tol cannot reach > tol any more
        pts, chord = pts[keep], chord[keep]
        if not len(pts):
            return 0.0
    return float(chord.max())


def _volume_overlap(A, B, tol):
    """Penetration by sampling (box grid + surface seeds of both solids).  Seeds are pushed
    inside each face by a ladder of depths 1.55 mm x 1.4^k, so for any common slab thicker
    than tol some seed sits >= tol/2 from both its faces (Vera R2: a 4.4 mm overlap of two
    square rings was missed when only the tol offset was tried first)."""
    lo = np.maximum(A.bbox[:3], B.bbox[:3])
    hi = np.minimum(A.bbox[3:], B.bbox[3:])
    if np.any(hi - lo <= tol):
        return 0.0
    dirs = _probe_dirs(A, B, lo, hi)
    seeds = [_grid_seeds(lo, hi)]
    for X in (A, B):
        # a seed pushed deeper than X is thick lies outside X: stop the ladder at X's
        # thickness estimate 2V/A (speed; R6 full run 4m42s -> see CLI timing)
        cap = min(0.12, 0.5 * float(np.max(hi - lo)), _thickness_estimate(X))
        off = 0.5 * tol * 1.0334
        while off < cap:
            seeds.append(_surface_seeds(X, lo, hi, off, max_points=600))
            off *= 1.4
    seeds = np.vstack([s_ for s_ in seeds if len(s_)])
    return _common_thickness(A, B, tol, seeds, dirs)


THIN_RESOLUTION_M = 0.0005


def _thin_thickness(A, B):
    """Common-volume thickness of a thin piercing member (thinner than the contact
    tolerance), measured with the same segment probes at 0.5 mm resolution."""
    lo = np.maximum(A.bbox[:3], B.bbox[:3])
    hi = np.minimum(A.bbox[3:], B.bbox[3:])
    dirs = _probe_dirs(A, B, lo, hi)
    ladder, off = [], 0.5 * THIN_RESOLUTION_M * 1.05
    while off < 0.5 * CONTACT_TOL_M + 1e-12:
        ladder.append(off)
        off *= 1.4
    seeds = [_surface_seeds(X, lo, hi, o, max_points=1500) for X in (A, B) for o in ladder]
    seeds = [s_ for s_ in seeds if len(s_)]
    if not seeds:
        return 0.0
    return _common_thickness(A, B, THIN_RESOLUTION_M, np.vstack(seeds), dirs)


def clash(A, B, tol=CONTACT_TOL_M):
    """A clash is either
      (a) a common volume thicker than `tol` (3 mm), found by surface crossing or by
          volume sampling, or
      (b) surfaces that mutually pierce each other by more than `tol` (crossing test),
          even if the common volume is thinner -- a thin plate cut through a solid.
    Touching faces and overlaps up to `tol` are contact, not clashes.  Depth = the
    common-volume thickness from segment probes (axes + local face normals); for (b)
    measured at 0.5 mm resolution; the plane-distance figure only as a last resort,
    labelled.  All depth figures are estimates, not exact distances."""
    if not _bbox_overlap(A.bbox, B.bbox, tol):
        return None
    overlap = np.minimum(A.bbox[3:], B.bbox[3:]) - np.maximum(A.bbox[:3], B.bbox[:3])
    crossing = _crossings(A, B, tol)
    depth = _volume_overlap(A, B, tol)
    if depth > 0.0:
        mode = "surfaces cross" if crossing > 0.0 else "volume overlap"
        return Clash(A.name, B.name, depth, tuple(np.round(overlap, 3)), mode)
    if crossing > 0.0:
        thin = _thin_thickness(A, B)
        if thin > 0.0:
            return Clash(A.name, B.name, thin, tuple(np.round(overlap, 3)),
                         "surfaces cross (thin member, common volume thinner than tol)")
        return Clash(A.name, B.name, min(crossing, float(overlap.min())), tuple(np.round(overlap, 3)),
                     "surfaces cross (depth from plane distances, estimate)")
    return None


def _allowed(A, B, tol=CONTACT_TOL_M, pool=()):
    """(allowed, note): allowed only if a rule matches AND its limits hold.  `pool` = all
    solids under test, so a rule can see every host piece (e.g. all terrace parts)."""
    for name, is_a, is_b, check in ALLOWED_RULES:
        for X, Y in ((A, B), (B, A)):
            if is_a(X) and is_b(Y):
                why = check(X, Y, tol, [h for h in pool if is_b(h)])
                return (why is None), (name if why is None else "%s: %s" % (name, why))
    return False, ""


def find_clashes(group_a, group_b=None, tol=CONTACT_TOL_M, same_owner_ok=False):
    """Clashes between solids (within one list when group_b is None)."""
    found, allowed = [], []
    pool = list(group_a) + (list(group_b) if group_b is not None else [])
    pairs = ((group_a[i], group_a[j]) for i in range(len(group_a)) for j in range(i + 1, len(group_a))) \
        if group_b is None else ((a, b) for a in group_a for b in group_b)
    for A, B in pairs:
        if same_owner_ok and A.group == B.group:
            continue
        c = clash(A, B, tol)
        if c is not None:
            ok, note = _allowed(A, B, tol, pool)
            if note and not ok:
                c = c._replace(mode=c.mode + " | embedment beyond limit (" + note + ")")
            (allowed if ok else found).append(c)
    return found, allowed


# ---------------------------------------------------------------------------
# model sources
# ---------------------------------------------------------------------------

def cluster_solids(params=None, count=None):
    """Detailed pavilions; count=None -> the default (crowd-coupled) cluster, else the
    first `count` layout pavilions (3/4/5 are the possible crowd-flow outcomes)."""
    from export_pavilion_detail import build_cluster
    from pavilion_detail import ShellRoofParameters, default_specs, pavilion_detail_parts

    if count is None:
        cluster = build_cluster(params)
    else:
        prm = params or ShellRoofParameters()
        cluster = [(i + 1, s, list(pavilion_detail_parts(s, prm))) for i, s in enumerate(default_specs(count))]
    out = []
    for pav, _, parts in cluster:
        group = "Pavilion_{}".format(pav)
        out += [solid_from_part(p, group, group + "_") for p in parts]
    return out


def baseline_cluster_solids():
    """Old roof_parts + 80 mm posts, for the before/after comparison."""
    from pavilion_detail import NO_ADJUST, ShellFrame, ShellRoofParameters, _box
    from pavilion_roof import RoofParameters, roof_parts
    from export_pavilion_detail import cluster_specs

    out = []
    for i, spec in enumerate(cluster_specs()):
        group = "Pavilion_{}".format(i + 1)
        frame = ShellFrame(spec, ShellRoofParameters(), NO_ADJUST)
        parts = list(roof_parts(spec, RoofParameters()))
        parts += [_box("Post_" + lbl, "post", px - .04, px + .04, py - .04, py + .04, spec[4], t)
                  for lbl, px, py, t in frame.posts]
        out += [solid_from_part(p, group, group + "_") for p in parts]
    return out


def detailed_site_solids(exclude_prefix="Pavilion_", with_primitives=False, params=None):
    """Re-run detailed_3d_model with recording factories; return non-pavilion solids
    (and, with_primitives=True, the ordered (name, primitive) list of recorded breps)."""
    import detailed_3d_model as dm

    registry, added = {}, []
    originals = {}

    def wrap(fn_name, kind, pack):
        fn = getattr(dm, fn_name)
        originals[fn_name] = fn
        sig = inspect.signature(fn)

        def inner(*args, **kwargs):
            brep = fn(*args, **kwargs)
            if brep is not None:
                bound = sig.bind(*args, **kwargs)
                bound.apply_defaults()
                registry[id(brep)] = (brep, (kind, pack(*bound.arguments.values())))
            return brep
        setattr(dm, fn_name, inner)

    wrap("_make_box_brep", "box", lambda *a: tuple(a[:6]))
    wrap("_make_polygon_brep", "polygon", lambda v, zb, zt: ([tuple(p) for p in v], zb, zt))
    wrap("_make_sloped_y_extrusion_brep", "sloped_y", lambda *a: tuple(a[:7]))
    wrap("_make_cylinder_between", "cylinder", lambda pa, pb, r: (tuple(pa), tuple(pb), r))
    wrap("_make_xz_prism_brep", "xz_prism", lambda prof, y0, y1: ([tuple(q) for q in prof], y0, y1))
    wrap("_make_semicircle_housing_brep", "housing",
         lambda cx, yb, cz, ri, ro, d, fw, steps=18: (cx, yb, cz, ri, ro, d, fw, steps))
    add_orig = dm._add_brep_safe
    originals["_add_brep_safe"] = add_orig

    def add(model, brep, attrs):
        if brep is not None and brep.IsValid:
            entry = registry.get(id(brep))
            added.append((attrs.Name, entry[1] if entry else None))
        add_orig(model, brep, attrs)
    dm._add_brep_safe = add
    mesh_orig = dm._add_part_mesh
    originals["_add_part_mesh"] = mesh_orig
    mesh_parts = []

    def add_mesh(model, part, attrs):
        mesh_parts.append((attrs.Name, part))
        mesh_orig(model, part, attrs)
    dm._add_part_mesh = add_mesh
    try:
        with tempfile.TemporaryDirectory() as tmp:
            dm.export_detailed_3dm(out_path=os.path.join(tmp, "site.3dm"), params=params)
    finally:
        for name, fn in originals.items():
            setattr(dm, name, fn)
    solids, unknown = [], []
    for name, prim in added:
        if name.startswith(exclude_prefix):
            continue
        if prim is None:
            unknown.append(name)
            continue
        solids.append(solid_from_primitive(name, prim))
    for name, part in mesh_parts:
        if not name.startswith(exclude_prefix):
            solids.append(solid_from_part(part, "site", ""))
    if unknown:
        raise RuntimeError("unrecorded breps: {}".format(unknown[:5]))
    if with_primitives:
        return solids, [(n, pr) for n, pr in added if not n.startswith(exclude_prefix)]
    return solids


PAVILION_COUNTS = (3, 4, 5)   # every count the crowd coupling can produce


def lift_clear_volume():
    """The platform's travel envelope: its plan footprint, from the pit floor to the
    guard top.  Everything except the platform itself (sills, mast, glass, terraces)
    must stay out of it; sills stop one running gap short of it."""
    from liushang_core import GroundElementsModel, SiteParameters
    from pavilion_detail import _box

    g = GroundElementsModel(SiteParameters())
    lift = g.build_west_lift()
    if lift is None:
        return None
    plat = [q for q in g.build_west_lift_parts() if q.kind == "lift_platform"][0]
    return solid_from_part(_box("LiftShaft_ClearVolume", "clearance", plat.xmin, plat.xmax,
                                plat.ymin, plat.ymax, lift.zmin, lift.zmax), "clear")


def _assembly(name):
    if name.startswith("Showcase_"):
        return "_".join(name.split("_")[:2])
    return name.split("_")[0]


def track_report(site, tol=CONTACT_TOL_M):
    """Kinetic layer at t=0 vs the static site (water excluded) and between assemblies.
    The whole-cycle sweep (4,680 samples) is r10_checks.survey_track."""
    moving = [s for s in site if s.name.startswith(TRACK_PREFIXES)]
    static = [s for s in site if not s.name.startswith(TRACK_PREFIXES + ("Water_", "NE_MirrorPool_StillWater"))]
    found, allowed = find_clashes(moving, static, tol=tol)
    groups = {}
    for s_ in moving:
        groups.setdefault(_assembly(s_.name), []).append(s_)
    keys = sorted(groups)
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            f2, a2 = find_clashes(groups[keys[i]], groups[keys[j]], tol=tol)
            found += f2
            allowed += a2
    return found, allowed


def full_report(baseline=False, tol=CONTACT_TOL_M, counts=PAVILION_COUNTS):
    site = detailed_site_solids()
    if baseline:
        counts = (4,)
    by_count = {}
    seen, inter, intra, ctx, allowed = set(), [], [], [], []
    n_cluster = n_near = 0
    for n in counts:
        cluster = baseline_cluster_solids() if baseline else cluster_solids(count=n)
        lo = np.min([s_.bbox[:3] for s_ in cluster], 0) - 0.5
        hi = np.max([s_.bbox[3:] for s_ in cluster], 0) + 0.5
        near = [s_ for s_ in site if np.all(s_.bbox[:3] < hi) and np.all(s_.bbox[3:] > lo)]
        i_n, _ = find_clashes(cluster, tol=tol, same_owner_ok=True)
        a_n = []
        for g in sorted({s_.group for s_ in cluster}):
            a_n += find_clashes([s_ for s_ in cluster if s_.group == g], tol=tol)[0]
        c_n, al_n = find_clashes(cluster, near, tol=tol)
        by_count[n] = {"inter": len(i_n), "intra": len(a_n), "context": len(c_n), "allowed": len(al_n),
                       "solids": len(cluster)}
        for bucket, rows in ((inter, i_n), (intra, a_n), (ctx, c_n), (allowed, al_n)):
            for c in rows:
                if (c.a, c.b) not in seen:
                    seen.add((c.a, c.b))
                    bucket.append(c)
        n_cluster, n_near = max(n_cluster, len(cluster)), max(n_near, len(near))
    new = [s for s in site if s.name.startswith(NEW_SITE_PREFIXES)]
    rest = [s for s in site if not s.name.startswith(NEW_SITE_PREFIXES)]
    new_ctx, new_allowed = find_clashes(new, rest, tol=tol)
    # parts of one new element may touch each other; different new elements may not overlap
    groups = {}
    for s_ in new:
        key = s_.name.split("_")[0] if not s_.name.startswith("Lectern_") else "_".join(s_.name.split("_")[:3])
        groups.setdefault(key, []).append(s_)
    keys = sorted(groups)
    new_pairs = []
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            new_pairs += find_clashes(groups[keys[i]], groups[keys[j]], tol=tol)[0]
    # R8: parts of one new element may touch but not overlap each other either
    for pre in INTRA_CHECKED_PREFIXES:
        own = [s_ for s_ in new if s_.name.startswith(pre)]
        found, sockets = find_clashes(own, tol=tol)
        new_pairs.extend(found)
        new_allowed.extend(sockets)
    # Lift shaft clearance: nothing but the lift's own platform / mast may occupy the clear volume
    clear = lift_clear_volume()
    shaft = []
    if clear is not None:
        inside_ok = ("WestLift_升降平台台面",)
        shaft, _ = find_clashes([clear], [s_ for s_ in site if not s_.name.startswith(inside_ok)], tol=tol)
    track, track_allowed = track_report(site, tol)
    return {"inter": inter, "intra": intra, "context": ctx, "allowed": allowed + new_allowed,
            "new_site": new_ctx + new_pairs, "lift_clearance": shaft, "track": track, "track_allowed": track_allowed,
            "counts": (n_cluster, n_near, len(new)), "by_count": by_count}


def _print(report, title):
    n_cluster, n_near, n_new = report["counts"]
    print("== {}: {} cluster solids, {} nearby site solids, {} stair/lift/lectern/R8 solids, tol {:.0f} mm".format(
        title, n_cluster, n_near, n_new, CONTACT_TOL_M * 1000))
    print("   目标判据 / target: (a) 两实体共同体积厚于 {0:.0f} mm，或 (b) 表面互相穿透超过 {0:.0f} mm（薄件穿过实体）；"
          "≤ {0:.0f} mm 视为接触。".format(CONTACT_TOL_M * 1000))
    print("   检测与深度均为启发式近似：深度取种子点沿各探测方向（三轴 + 局部面法线）共同体积弦长的最小值"
          "（射线精确求出口，无二分），薄件按 0.5 mm 种子分辨率，最后手段为平面距离并标注；"
          "沿面窄于 20 mm 的交叠、或落在局部法向取样深度 / 方向之间的交叠仍可能漏检。"
          "圆柱按外切多边形近似（多报 ≤ {0:.0f} mm）。允许嵌入只限有几何上限的规则。".format(CYLINDER_EXCESS_M * 1000))
    for n, row in sorted(report["by_count"].items()):
        print("   {} pavilions ({} solids): inter {} / intra {} / site {} / allowed {}".format(
            n, row["solids"], row["inter"], row["intra"], row["context"], row["allowed"]))
    for key, label in (("inter", "pavilion vs pavilion"), ("intra", "within one pavilion"),
                       ("context", "pavilion vs site"), ("new_site", "stair/lift/lectern/R8 vs site"),
                       ("lift_clearance", "lift shaft clear volume"),
                       ("track", "kinetic showcases / L brackets / rails vs site + each other"),
                       ("track_allowed", "carriage / arm riding the rail (centreline-limited)"),
                       ("allowed", "allowed embedment")):
        rows = report.get(key, [])
        print("-- {}: {}".format(label, len(rows)))
        if key == "track_allowed":
            continue
        for c in sorted(rows, key=lambda c: -c.depth_m):
            print("   {:<34} x {:<40} depth~{:.3f} m  bbox-overlap {}  ({})".format(
                c.a, c.b, c.depth_m, c.overlap_m, c.mode))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--baseline", action="store_true", help="check the old glass/grid pavilions")
    args = ap.parse_args()
    report = full_report(baseline=args.baseline)
    _print(report, "baseline" if args.baseline else "current")
    bad = (len(report["inter"]) + len(report["intra"]) + len(report["context"]) + len(report["new_site"])
           + len(report["lift_clearance"]) + len(report.get("track", ())))
    print("== 结果 / result: " + ("本版模型用当前检测实现自检，输出零条报警（不等于实体相交已逐件证明）" if not bad
                                 else "本版模型用当前检测实现自检，输出 %d 条报警" % bad))
    raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    main()
