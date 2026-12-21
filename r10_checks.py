# -*- coding: utf-8 -*-
"""R10 repeatable measurements. Run after exporting the detailed model."""
import json
import math
from pathlib import Path

import numpy as np

import clash_check as cc
from liushang_core import ShowcaseTrackModel, WaterLoopModel, SiteGeometryBuilder
from r8_metrics import default_params


# 骑轨 / 穿罩槽：滑车包住导轨翼缘、转弯时滑车与水平臂穿过链轮罩南侧开槽，属构造关系，
# 由轨道中心线恒等（z_rail = z_case - bracket_drop）保证，不计入静态净空。
RIDING_PARTS = ("WallCarriage", "LBracket_Arm_36x60")
RIDING_HOSTS = ("GuideRail_", "Sprocket_")
HARDWARE_PREFIXES = ("GuideRail_", "Sprocket_")


def assembly_offsets(tr, pose):
    """展柜外盒 + 墙面滑车 + L 型支架两段，相对展柜中心的 (lo, hi)。整组刚性平移。"""
    c = np.array([pose.center.x, pose.center.y, pose.center.z])
    half = .5 * np.array(pose.size)
    parts = {"Case": (-half, half)}
    for name, (x0, x1, y0, y1, z0, z1) in tr.bracket_boxes(pose).items():
        parts[name] = (np.array([x0, y0, z0]) - c, np.array([x1, y1, z1]) - c)
    return parts


def _box_gap(alo, ahi, blo, bhi):
    return np.linalg.norm(np.maximum(0., np.maximum(alo - bhi, blo - ahi)), axis=-1)


def survey_track(p, solids=None, step_sec=.25):
    """Sample every carriage over a full cycle. Boxes remain level on both turns.

    R11: each showcase is a rigid assembly of four AABBs -- case, wall carriage,
    submerged horizontal arm and through-water post of the L bracket -- all
    measured pairwise between showcases (171 pairs) and against the site.
    Physical solids use conservative AABBs. A single AABB around a sloped pipe
    spuriously fills the whole trench, so subdivide its axis every <= 40 mm.
    Subtract v*dt or v*dt/2 to bound missed pair/static minima, respectively.
    """
    tr = ShowcaseTrackModel(p)
    solids = cc.detailed_site_solids(params=p) if solids is None else solids
    seconds = tr.perimeter_m / p.showcase_speed_mps
    samples = math.ceil(seconds / step_sec)
    n = tr.get_showcase_count()
    centres = np.array([[(q.center.x, q.center.y, q.center.z)
                         for q in tr.get_all_poses(t * seconds / samples)] for t in range(samples)])
    poses0 = tr.get_all_poses()
    offs = [assembly_offsets(tr, q) for q in poses0]
    names = list(offs[0])
    lo_off = np.array([[o[k][0] for k in names] for o in offs])   # (n, P, 3)
    hi_off = np.array([[o[k][1] for k in names] for o in offs])
    LO = centres[:, :, None, :] + lo_off[None]                     # (samples, n, P, 3)
    HI = centres[:, :, None, :] + hi_off[None]

    pair_min, case_pair = float("inf"), float("inf")
    by_parts = {}
    for offset in range(1, n // 2 + 1):
        rlo, rhi = np.roll(LO, offset, axis=1), np.roll(HI, offset, axis=1)
        gap = _box_gap(LO[:, :, :, None], HI[:, :, :, None], rlo[:, :, None], rhi[:, :, None])
        m = gap.min(axis=(0, 1))                                    # (P, P)
        if offset == 1:
            adjacent, case_adjacent = float(m.min()), float(m[0, 0])
        pair_min, case_pair = min(pair_min, float(m.min())), min(case_pair, float(m[0, 0]))
        for i, a in enumerate(names):
            for j, b in enumerate(names):
                key = " vs ".join(sorted((a, b)))
                by_parts[key] = min(by_parts.get(key, math.inf), float(m[i, j]))

    flat_lo = {k: LO[:, :, i].reshape(-1, 3) for i, k in enumerate(names)}
    flat_hi = {k: HI[:, :, i].reshape(-1, 3) for i, k in enumerate(names)}
    env = {k: (flat_lo[k].min(0), flat_hi[k].max(0)) for k in names}
    gaps, part_gaps = {}, {}

    def measure(name, a, b, parts=names):
        a, b = np.asarray(a), np.asarray(b)
        for k in parts:
            if k in RIDING_PARTS and name.startswith(RIDING_HOSTS):
                continue
            olo, ohi = env[k]
            lower = np.linalg.norm(np.maximum(0., np.maximum(a - ohi, olo - b)))
            if lower > min(.60, gaps.get(name, math.inf)):
                continue
            d = float(_box_gap(flat_lo[k], flat_hi[k], a, b).min())
            gaps[name] = min(gaps.get(name, math.inf), d)
            part_gaps[k] = min(part_gaps.get(k, math.inf), d)

    for s in solids:
        if s.name.startswith(("Water_", "Showcase_", "Hidden_Return_DN250", "NE_MirrorPool_StillWater")):
            continue
        if s.name.startswith(("Zone_", "Tier3_Channel_Bed")):
            # L 形台地的整盒包含整个池子。以顶面三角形并集对整圈平面包络求下界。
            from shapely import box, polygons, union_all
            top = s.tris[np.all(abs(s.tris[:, :, 2] - s.bbox[5]) < 1e-7, axis=1)]
            assert len(top), s.name
            footprint = union_all(polygons(top[:, :, :2]))
            # 只取低于台地顶面的构件平面包络（全部运动件都在台面下方运行）。
            d = min(footprint.distance(box(*env[k][0][:2], *env[k][1][:2])) for k in names)
            if d < .6:
                gaps[s.name] = d
        else:
            measure(s.name, s.bbox[:3], s.bbox[3:])
    # 冲突表 #4 的可拆挑台。用至水底的整盒保守包住支撑。
    x = tr.x_center - tr.straight_span_m / 2
    measure("ServiceDeck", (x - .80, p.pool_south_y, p.pool_bottom_z),
            (x + .80, tr.trench_south_y - .15, .05))
    pipe = WaterLoopModel(p, SiteGeometryBuilder(p)).get_hidden_return_polyline()
    pipe_boxes = []
    for a, b in zip(pipe, pipe[1:]):
        line = np.linspace(a.to_array(), b.to_array(), 1 + math.ceil(a.distance_to(b) / .04))
        for i, j in zip(line, line[1:]):
            pipe_boxes.append((np.minimum(i, j) - .125, np.maximum(i, j) + .125))
            measure("DN250", *pipe_boxes[-1])
    # DN250 vs 静态轨槽构件（衬板、导轨、链轮罩）：沿管轴 10 mm 取点，到盒距离减外半径。
    axis_pts = np.vstack([np.linspace(a.to_array(), b.to_array(), 1 + math.ceil(a.distance_to(b) / .01))
                          for a, b in zip(pipe, pipe[1:])])
    dn250_static = {}
    for s in solids:
        if s.name.startswith(("Trench_Liner_",) + HARDWARE_PREFIXES):
            d = np.linalg.norm(np.maximum(0., np.maximum(s.bbox[:3] - axis_pts, axis_pts - s.bbox[3:])), axis=1)
            dn250_static[s.name] = round(float(d.min()) - .125, 5)
    floor = [s for s in solids if s.name.startswith("Pool_North_Rail_Trench_")]
    # 竖直下引管经套管穿过轨槽底板（设计如此）；其余管段须在底板之下。
    slab = floor[0].bbox if floor else None
    pierce = [q for q in axis_pts if slab is not None and np.all(q[:2] >= slab[:2]) and np.all(q[:2] <= slab[3:5])]
    sloped_below = [q for q in pierce if abs(q[0] - pipe[1].x) > 1e-6 or abs(q[1] - pipe[1].y) > 1e-6]
    hw_static = {}
    for s in solids:
        if s.name.startswith(HARDWARE_PREFIXES):
            key = s.name.split("_")[0]
            hw_static[key] = max(hw_static.get(key, -math.inf), float(s.tris[:, :, 2].max()))
    hw_moving = {k: float(flat_hi[k][:, 2].max()) for k in names if k != "Case"}
    hw_low = {k: float(flat_lo[k][:, 2].min()) for k in names if k != "Case"}
    stride = tr.perimeter_m / samples
    return {
        "samples": samples, "seconds": round(seconds, 3), "max_dt_s": step_sec,
        "assembly_parts": names, "bracket_drop_m": tr.bracket_drop_m,
        "adjacent_m": round(adjacent, 5), "pair_min_m": round(pair_min, 5),
        "case_adjacent_m": round(case_adjacent, 5), "case_pair_min_m": round(case_pair, 5),
        "pair_min_by_parts_m": {k: round(v, 5) for k, v in sorted(by_parts.items())},
        "continuous_pair_lower_bound_m": round(pair_min - stride, 5),
        "continuous_static_lower_bound_m": round(min(gaps.values()) - stride/2, 5),
        "static_m": {k: round(v, 5) for k, v in sorted(gaps.items())},
        "static_by_part_m": {k: round(v, 5) for k, v in sorted(part_gaps.items())},
        "dn250_static_m": dict(sorted(dn250_static.items())),
        "dn250_crown_below_trench_slab_m": (round(float(slab[2] - max(q[2] for q in sloped_below)) - .125, 5)
                                       if sloped_below else None),
        "hardware_top_z": {**{k: round(v, 5) for k, v in sorted(hw_static.items())},
                           **{k: round(v, 5) for k, v in hw_moving.items()}},
        "hardware_bottom_z": {k: round(v, 5) for k, v in hw_low.items()},
        "water_z": p.pool_water_z,
        "sweep_box_m": list(np.round(np.r_[env["Case"][0], env["Case"][1]], 4)),
        "assembly_sweep_box_m": list(np.round(np.r_[np.min([v[0] for v in env.values()], 0),
                                                    np.max([v[1] for v in env.values()], 0)], 4))}


def main():
    from noise_control import daily_simulation, operating_points, steady, weirs, REFERENCE
    p = default_params()
    site = cc.detailed_site_solids(params=p)
    data = {"track": survey_track(p, site),
            "operation": operating_points(p), "day": daily_simulation(p),
            "listening": {"reference": REFERENCE, "jet_sources": weirs(p),
                          "distance_m": [round(math.dist(REFERENCE, s), 3) for s in weirs(p)],
                          "default": steady(p)}}
    Path("r10_checks.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(data, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
