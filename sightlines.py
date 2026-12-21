# -*- coding: utf-8 -*-
"""TK-7Q4M-R8: ray casting against the delivered solids (sightlines, clearance under the bridge).

Solids are the same triangle meshes clash_check rebuilds from the primitives that
detailed_3d_model passes to its brep factories (cylinders as circumscribed
polygons, so a sightline grazing a rail can only be reported blocked, never
falsely clear).  Exact Moeller-Trumbore ray/triangle tests, vectorised.
"""

from __future__ import annotations

from typing import Iterable, List, Sequence

import numpy as np

import clash_check as cc


def prim_solid(prim):
    """bamboo_paving / stone_bridge / display_boards Prim -> clash_check Solid."""
    if prim.shape == "box":
        return cc.solid_from_primitive(prim.name, ("box", tuple(prim.args)))
    if prim.shape == "poly":
        verts, z0, z1 = prim.args
        return cc.solid_from_primitive(prim.name, ("polygon", ([tuple(v) for v in verts], z0, z1)))
    if prim.shape == "xz":
        prof, y0, y1 = prim.args
        return cc.solid_from_primitive(prim.name, ("xz_prism", ([tuple(q) for q in prof], y0, y1)))
    if prim.shape == "cyl":
        return cc.solid_from_primitive(prim.name, ("cylinder", tuple(prim.args)))
    raise ValueError(prim.shape)


def stack(solids: Iterable) -> np.ndarray:
    tris = [s.tris for s in solids]
    return np.concatenate(tris, 0) if tris else np.zeros((0, 3, 3))


def segment_hits(tris: np.ndarray, starts: np.ndarray, ends: np.ndarray, eps: float = 1e-6,
                 chunk: int = 2_000_000) -> np.ndarray:
    """Boolean per segment: does start->end cross any triangle (strictly between the ends)?"""
    starts = np.atleast_2d(np.asarray(starts, float))
    ends = np.atleast_2d(np.asarray(ends, float))
    n = len(starts)
    out = np.zeros(n, bool)
    if len(tris) == 0 or n == 0:
        return out
    a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
    e1, e2 = b - a, c - a
    # cull triangles by the bounding box of all segments
    lo = np.minimum(starts.min(0), ends.min(0)) - 1e-6
    hi = np.maximum(starts.max(0), ends.max(0)) + 1e-6
    tmin, tmax = tris.min(1), tris.max(1)
    keep = np.all(tmax >= lo, 1) & np.all(tmin <= hi, 1)
    a, e1, e2 = a[keep], e1[keep], e2[keep]
    tmin, tmax = tmin[keep], tmax[keep]
    if len(a) == 0:
        return out
    step = max(1, chunk // max(1, len(a)))
    for i in range(0, n, step):
        o = starts[i:i + step][:, None, :]
        d = (ends[i:i + step] - starts[i:i + step])[:, None, :]
        slo = np.minimum(starts[i:i + step], ends[i:i + step])[:, None, :] - 1e-6
        shi = np.maximum(starts[i:i + step], ends[i:i + step])[:, None, :] + 1e-6
        near = np.all(tmax[None] >= slo, 2) & np.all(tmin[None] <= shi, 2)
        p = np.cross(d, e2[None])
        det = np.einsum("rtk,tk->rt", p, e1)
        ok = np.abs(det) > 1e-14
        inv = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
        s = o - a[None]
        u = np.einsum("rtk,rtk->rt", s, p) * inv
        q = np.cross(s, e1[None])
        v = np.einsum("rk,rtk->rt", d[:, 0, :], q) * inv
        t = np.einsum("tk,rtk->rt", e2, q) * inv
        hit = near & ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > eps) & (t < 1 - eps)
        out[i:i + step] = hit.any(1)
    return out


def first_rail_hit(params, eye, target):
    """First obstruction on one projected sightline, in world XYZ, for section drawings."""
    from stone_bridge import BridgeFrame, balustrade_parts
    tris = stack(prim_solid(part) for part in balustrade_parts(BridgeFrame(params)))
    origin = np.asarray(eye, dtype=float)
    ray = np.asarray(target, dtype=float) - origin
    if not segment_hits(tris, origin, target)[0]:
        return None
    lo, hi = 0., 1.
    for _ in range(20):
        mid = (lo + hi) / 2
        if segment_hits(tris, origin, origin + ray*mid)[0]:
            hi = mid
        else:
            lo = mid
    return origin + hi*ray


def first_hit_up(tris: np.ndarray, pts: np.ndarray, z_max: float = 10.0) -> np.ndarray:
    """Distance from each point straight up to the first triangle (inf if none)."""
    pts = np.atleast_2d(np.asarray(pts, float))
    out = np.full(len(pts), np.inf)
    a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
    for i, q in enumerate(pts):
        # 2D point-in-triangle in plan, then the plane height at q
        v0, v1 = b[:, :2] - a[:, :2], c[:, :2] - a[:, :2]
        v2 = q[:2] - a[:, :2]
        den = v0[:, 0] * v1[:, 1] - v1[:, 0] * v0[:, 1]
        ok = np.abs(den) > 1e-14
        den = np.where(ok, den, 1.0)
        u = (v2[:, 0] * v1[:, 1] - v1[:, 0] * v2[:, 1]) / den
        v = (v0[:, 0] * v2[:, 1] - v2[:, 0] * v0[:, 1]) / den
        inside = ok & (u >= -1e-12) & (v >= -1e-12) & (u + v <= 1 + 1e-12)
        z = a[:, 2] + u * (b[:, 2] - a[:, 2]) + v * (c[:, 2] - a[:, 2])
        z = z[inside & (z > q[2] + 1e-9) & (z < z_max)]
        if len(z):
            out[i] = z.min() - q[2]
    return out


def visible_fraction(tris: np.ndarray, eye: Sequence[float], targets: np.ndarray) -> float:
    targets = np.atleast_2d(np.asarray(targets, float))
    blocked = segment_hits(tris, np.repeat(np.atleast_2d(eye), len(targets), 0), targets)
    return float(1.0 - blocked.mean()) if len(targets) else 0.0


WATER_PREFIXES = ("Water_", "Cascade_Water_Nappe", "NE_MirrorPool_StillWater")


def site_tris(exclude_prefixes: Sequence[str] = (), solids=None) -> np.ndarray:
    """Opaque site triangles (water excluded: sightline targets sit on / in front of water surfaces)."""
    solids = cc.detailed_site_solids() if solids is None else solids
    skip = tuple(exclude_prefixes) + WATER_PREFIXES
    return stack(s for s in solids if not s.name.startswith(skip))


def water_targets(params=None) -> dict:
    """Named target point sets for the sightline checks (centre lines of the visible water features)."""
    from liushang_core import ShowcaseTrackModel, SiteGeometryBuilder, SiteParameters

    p = params or SiteParameters()
    tr = ShowcaseTrackModel(p)
    zc_up = p.pool_water_z + p.height_up_m
    ys = np.linspace(7.70, 9.40, 5)
    out = {}
    from liushang_core import WaterLoopModel
    site = SiteGeometryBuilder(p)
    jets = WaterLoopModel(p, site).evaluate_hydraulics()["nappes"]
    for k, wx in enumerate(site.get_weir_x_positions()):
        wz = -k * (p.total_drop_m / 3.0)
        jet = jets[k]
        # Sample the free upper edge at release and halfway down the fall.
        x_mid = jet["lip_x"] - jet["throw_m"] / np.sqrt(2)
        z_mid = .5*(jet["lip_top_z"] + jet["tail_z"])
        out["nappe_%d" % (k + 1)] = np.array([(x_mid, y, z_mid) for y in ys])
        out["lip_%d" % (k + 1)] = np.array([(jet["lip_x"], y, jet["lip_top_z"]) for y in ys])
        # basin k lies east of weir k; 5 mm above its water surface
        out["basin_%d" % (k + 1)] = np.array([(wx + 1.40, y, wz + 0.005) for y in ys])
    # surfaced showcases: east emergence and the visible upper run
    out["emergence"] = np.array([(tr.x_center + 0.5 * tr.straight_span_m - dx, tr.showcase_y + dy, zc_up + dz)
                                 for dx in (0.0, 0.4) for dy in (-0.15, 0.15) for dz in (0.0, 0.15)])
    out["showcase_run"] = np.array([(x, tr.showcase_y, zc_up + 0.10) for x in np.linspace(2.5, 23.0, 12)])
    out["pool_surface"] = np.array([(x, y, p.pool_water_z + 0.005) for x in np.linspace(2.0, 23.0, 8) for y in (7.2, 8.0)])
    out["south_channel"] = np.array([(x, 1.6, 0.005) for x in np.linspace(7.0, 29.5, 16)])
    out["mirror_pool"] = np.array([
        (x, y, p.ne_basin_water_z + 0.005)
        for x in np.linspace(p.pool_length_x + 0.30, p.site_length_x - 0.30, 17)
        for y in (9.80, 10.15, 10.50)
        if not (29.35 <= x <= 30.90 and y >= 10.15)
    ])
    return out


def _sheet_grids(solid):
    """Interior nodes of the 3dm upper face and Web outer face (nappe.ts, 28 × 14 cells)."""
    vertices = solid.tris.reshape(-1, 3)
    foot, y0, _ = vertices.min(0)
    lip, y1, top = vertices.max(0)
    tail = vertices[vertices[:, 0] == foot, 2].max()
    half = (top - vertices[vertices[:, 0] == lip, 2].min()) / 2
    u, v = np.mgrid[1:28, 1:14].reshape(2, -1) / np.array([[28.], [14.]])
    reach = lip - foot
    x = lip - reach*u
    flat = np.column_stack((x, y0 + (y1-y0)*v, top + (tail-top)*u))
    # Web 以水舌中面作抛物线，再沿外法线偏移半厚度，随行程变窄变薄。
    h = top - half - tail
    offset = half*(1 - .7*u) / np.hypot(reach, 2*h*u)
    web = np.column_stack((x - 2*h*u*offset, (y0+y1)/2 + (v-.5)*(y1-y0)*(1-.06*u),
                           top - half - h*u**2 + reach*offset))
    return flat, web


def camera_axes(view):
    """World XYZ to camera right, up and forward unit vectors (level horizon)."""
    _, eye, target, _ = view
    fwd = np.subtract(target, eye, dtype=float)
    fwd /= np.linalg.norm(fwd)
    right = np.cross(fwd, (0, 0, 1))
    right /= np.linalg.norm(right)
    return np.array((right, np.cross(right, fwd), fwd)).T


def cascade_view(view, params, solids):
    """Visible AND in frame at 1920×1080, 36 mm horizontal film gate, t=0.

    Water is transparent. Keep both guards, cheeks, actuator boxes and even
    the static glass cases as occluders. Counts are samples, not image areas.
    """
    from liushang_core import ShowcaseTrackModel
    name, eye, target, lens = view
    axes = camera_axes(view)
    tris = site_tris(solids=solids)

    def check(pts):
        screen = (pts - eye) @ axes
        limits = screen[:, 2:] * (18./lens) * np.array([1., 9./16])
        inside = (screen[:, 2] > .02) & np.all(abs(screen[:, :2]) <= limits, axis=1)
        hits = segment_hits(tris, np.tile(eye, (len(pts), 1)), pts, chunk=250_000)
        return dict(visible=int(np.sum(inside & ~hits)), in_frame=int(inside.sum()), total=len(pts))

    targets = water_targets(params)
    checks = {k: check(pts) for k, pts in targets.items()
              if k.startswith(("nappe_", "lip_", "basin_", "emergence"))}
    # R8 emergence = upper run samples. Separately test the centre's actual waterline crossing.
    track = ShowcaseTrackModel(params)
    dx = np.sqrt(track.turn_radius_m**2 - (params.pool_water_z - track.z_center)**2)
    crossing = (float(track.x_center + track.straight_span_m/2 + dx), track.showcase_y, params.pool_water_z)
    checks["waterline"] = check(np.array([crossing]))
    for i in range(1, 4):
        sheet = next(s for s in solids if s.name == "Cascade_Water_Nappe_%d" % i)
        flat, web = _sheet_grids(sheet)
        checks["sheet_3dm_%d" % i] = check(flat)
        checks["sheet_web_%d" % i] = check(web)
    return dict(name=name, eye=eye, target=target, lens_mm=lens, film_width_mm=36, frame_px=(1920, 1080),
                crossing_xyz_m=crossing, samples=checks)
