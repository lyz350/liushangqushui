# -*- coding: utf-8 -*-
"""TK-7Q4M-R8: measured figures for the bamboo paving, the stone bridge and the display boards.

    .venv/bin/python r8_metrics.py          # -> _out/r8_metrics_v6.json (+ printed summary)

Main model = SiteParameters defaults (品丞's R10b decision: shallow stone arch + 1.10 full-length rail);
bridge_opt_beam / bridge_opt_low_span swap one switch each for trace-back.
Everything is measured on the delivered solids (clash_check rebuild of the 3dm
primitives) or on the part lists the 3dm is drawn from -- not on the constants.
"""

from __future__ import annotations

import dataclasses
import json
import math
import os
from typing import Dict, Optional

import numpy as np

import bamboo_paving
import clash_check as cc
import display_boards as dbm
import sightlines as sl
import stone_bridge as sb
from liushang_core import (DISPLAY_BOARD_RULES, DISPLAY_BOARDS, GroundElementsModel, SiteParameters, STONE_BRIDGE,
                           build_default_comparison_schemes)

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "_out", "r8_metrics_v6.json")


def default_params(**kw) -> SiteParameters:
    _, p = build_default_comparison_schemes()[0]
    return dataclasses.replace(p, **kw)


# ---------------------------------------------------------------------------
# bridge
# ---------------------------------------------------------------------------

def bridge_clearance(params: Optional[SiteParameters] = None, solids=None) -> Dict[str, float]:
    """Clear height from the channel water surface (0.00) up to the first bridge solid, sampled
    every 0.05 m in x over the water under the bridge and every 0.10 m in y across it."""
    params = params or default_params()
    solids = solids if solids is not None else cc.detailed_site_solids(params=params)
    tris = sl.stack(s for s in solids if s.name.startswith("EastBridge_"))
    f = sb.BridgeFrame(params)
    x_water = (33.0 - params.channel_width_b, 33.0)
    xs = np.arange(x_water[0] + 0.005, x_water[1] - 0.004, 0.05)
    ys = np.arange(f.y_lo + 0.01, f.y_hi - 0.009, 0.10)
    pts = np.array([(x, y, 0.0) for x in xs for y in ys])
    h = sl.first_hit_up(tris, pts, z_max=1.0)
    hx = h.reshape(len(xs), len(ys)).min(1)
    worst = int(np.argmin(hx))
    need = STONE_BRIDGE["clearance_min_m"]
    short = xs[hx < need - 1e-9]
    return {"style": params.east_bridge_style, "water_x": x_water, "min_clearance_m": round(float(hx.min()), 3),
            "sampling_step_m": 0.05, "theoretical_bank_min_m": 0.05,
            "at_x": round(float(xs[worst]), 3), "max_clearance_m": round(float(hx.max()), 3),
            "mean_clearance_m": round(float(hx.mean()), 3), "required_m": need,
            "share_of_water_width_below_required": round(float(len(short) / len(xs)), 3),
            "x_below_required": [round(float(short.min()), 3), round(float(short.max()), 3)] if len(short) else None,
            "ok": bool(hx.min() >= need - 1e-9)}


def bridge_views(params: Optional[SiteParameters] = None, solids=None) -> Dict[str, Dict[str, float]]:
    """From the bridge (walkway centre, standing 1.60 / seated 1.20 / child 1.10 eye) toward the cascade
    and the surfacing showcases: share of target rays not blocked (stone rail included)."""
    params = params or default_params()
    solids = solids if solids is not None else cc.detailed_site_solids(params=params)
    tris = sl.site_tris(exclude_prefixes=("Showcase_",), solids=solids)
    rail = sl.stack(s for s in solids if s.name.startswith(("EastBridge_Post", "EastBridge_Panel", "EastBridge_Xunzhang",
                                                              "EastBridge_Baluster", "EastBridge_Drum")))
    T = sl.water_targets(params)
    f = sb.BridgeFrame(params)
    yc = 0.5 * (f.walk_y[0] + f.walk_y[1])
    out = {}
    for tag, (x, y) in {"centre": (31.6, yc), "north_rail": (31.6, f.axis_n - 0.45), "west_head": (30.2, yc)}.items():
        for pose, h in (("stand", 1.60), ("seat", 1.20), ("child", 1.10)):
            eye = (x, y, f.deck_z + h)
            row = {}
            for k in ("basin_1", "lip_1", "basin_2", "lip_2", "basin_3", "lip_3", "emergence"):
                row[k] = round(sl.visible_fraction(tris, eye, T[k]), 2)
                row[k + "_rail_only_blocked"] = round(1.0 - sl.visible_fraction(rail, eye, T[k]), 2)
            out["%s_%s" % (tag, pose)] = row
    return out


def bridge_report(params: Optional[SiteParameters] = None, solids=None) -> Dict[str, object]:
    params = params or default_params()
    f = sb.BridgeFrame(params)
    rep = {"style": params.east_bridge_style, "walk_profile": {
        "deck_z": f.deck_z, "west_risers": len(f.stairs), "west_riser_mm": round(f.w_riser * 1000, 1),
        "west_tread_mm": round(f.w_tread * 1000, 1), "east_risers": f.e_count + 1, "east_riser_mm": round(f.e_riser * 1000, 1),
        "east_tread_mm": round(f.e_tread * 1000, 1)},
        "landing": {"west": "6 级落二级观赏区 -0.50（x %.2f）；桥台底 = 二级台面" % f.w_foot_x,
                    "east": "东桥台落东边缘带 0.00；东侧 3 级 + 垂带伸出场地东界到 x %.2f（场地外标高按 0.00 假定，"
                            "待冲突①B 方案确认）" % f.e_foot_x},
        "clear_width": sb.clear_widths(params), "rail": sb.rail_report(params), "falls": sb.fall_report(params),
        "clearance": bridge_clearance(params, solids)}
    if params.east_bridge_style == "arch":
        rep["arch"] = {k: round(v, 4) for k, v in sb.arch_geometry(f).items()}
    rep["showcase_emergence_offset_m"] = round(f.x0 - (23.70), 2)
    return rep


# ---------------------------------------------------------------------------
# boards
# ---------------------------------------------------------------------------

def _seg_rect_dist(poly, rect):
    """Plan distance between a convex polygon and an axis-aligned rectangle (0 if they overlap)."""
    x0, x1, y0, y1 = rect
    best = float("inf")
    for (ax, ay) in poly:
        dx = max(x0 - ax, 0.0, ax - x1)
        dy = max(y0 - ay, 0.0, ay - y1)
        best = min(best, math.hypot(dx, dy))
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    xs, ys = [q[0] for q in poly], [q[1] for q in poly]
    for cx, cy in corners:
        dx = max(min(xs) - cx, 0.0, cx - max(xs))
        dy = max(min(ys) - cy, 0.0, cy - max(ys))
        best = min(best, math.hypot(dx, dy))
    return best


def boards_report(params: Optional[SiteParameters] = None, solids=None) -> Dict[str, object]:
    params = params or default_params()
    solids = solids if solids is not None else cc.detailed_site_solids(params=params)
    tris = sl.site_tris(exclude_prefixes=("Showcase_", "DisplayBoard_"), solids=solids)
    T = sl.water_targets()
    g = GroundElementsModel(params)
    out = {"display_count": {"lecterns_kept": len(g.build_lecterns()), "vertical_boards_new": len(dbm.boards(params))}}
    for bd in dbm.boards(params):
        btris = sl.stack(sl.prim_solid(q) for q in bd.parts())
        fp, rz = bd.footprint(), bd.reader_zone()
        row = {"label": bd.label, "center": [round(bd.cx, 3), round(bd.cy, 3)], "face_deg": bd.cfg["face_deg"],
               "floor_z": bd.floor, "panel_w": bd.w, "panel_z_above_floor": bd.cfg["panel_z"], "top_above_floor": bd.cfg["top_z"],
               "footprint": [[round(a, 3), round(b, 3)] for a, b in fp],
               "reader_zone": [[round(a, 3), round(b, 3)] for a, b in rz],
               "reading_distance_m": round(bd.reading_distance(), 3)}
        # what the reader sees when looking up (standing / seated)
        if bd.key == "theme":
            groups = {"emergence": T["emergence"], "nappe_2+basin_3": np.concatenate([T["nappe_2"], T["basin_3"]])}
        else:
            groups = {"mirror+cascade_basin_1": np.concatenate([T["mirror_pool"], T["basin_1"], T["nappe_1"]])}
        allt = np.concatenate([tris, btris])
        for pose in ("stand", "seat"):
            eye = bd.eye(pose == "seat")
            for gk, pts in groups.items():
                ang = np.array([dbm.angle_off_reading(bd, t) for t in pts])
                vis = ~sl.segment_hits(allt, np.repeat([eye], len(pts), 0), pts)
                row["look_up_%s_%s" % (pose, gk)] = {"visible": round(float(vis.mean()), 2),
                                                     "angle_deg": [round(float(ang.min()), 1), round(float(ang.max()), 1)]}
        # top of board vs the standing reader's sightline to the subject centre
        out[bd.key] = row
    # theme: passage and others' views
    th = [b for b in dbm.boards(params) if b.key == "theme"]
    if th:
        bd = th[0]
        fp, rz = bd.footprint(), bd.reader_zone()
        ys = [q[1] for q in fp + rz]
        xs = [q[0] for q in fp + rz]
        out["theme"]["passage"] = {
            "north_of_board_to_cascade_cheek_m": round(7.43 - max(ys), 3),
            "east_of_board_to_tier2_coping_m": round(27.25 - max(xs), 3),
            "tier1_strip_west_open": "一级南带向西连通（x < 24.65 无边界），东西向通行在板北侧",
            "note": "读者站位南缘贴二级挡墙 (y 4.65)，袋状空间为尽端，通行绕板北侧"}
        out["theme"]["others_views"] = others_blocked(bd, tris)
        out["theme"]["keepouts_m"] = theme_keepouts(bd, g)
    gd = [b for b in dbm.boards(params) if b.key == "guide"]
    if gd:
        bd = gd[0]
        rz = bd.reader_zone()
        out["guide"]["passage"] = {
            "colonnade_clear_glass_to_column_face_m": round(12.64 - 11.18, 3),
            "reader_zone_y": [round(min(q[1] for q in rz), 3), round(max(q[1] for q in rz), 3)],
            "colonnade_left_beside_reader_m": round(12.64 - max(q[1] for q in rz), 3),
            "bay_between_columns_x": [29.05, 31.20],
            "board_x": [round(min(q[0] for q in bd.footprint()), 3), round(max(q[0] for q in bd.footprint()), 3)]}
        out["guide"]["colonnade_view_blocked"] = colonnade_view_blocked(bd, tris)
        out["guide"]["seen_from_east_arrival"] = arrival_visibility(bd, tris)
    return out


def others_blocked(bd, tris) -> Dict[str, float]:
    """Share of viewpoint->water rays the theme board blocks (beyond what the site already blocks)."""
    T = sl.water_targets()
    tgt = np.concatenate([T["showcase_run"][::2], T["emergence"][::2], T["nappe_2"], T["basin_3"], T["basin_2"]])
    btris = sl.stack(sl.prim_solid(q) for q in bd.parts())
    res = {}
    for pose, h in (("stand", 1.60), ("seat", 1.20)):
        vps = []
        for x in np.arange(15.0, 27.2, 0.6):
            for y, z in ((5.2, -1.0), (6.1, -1.0), (3.6, -0.5), (4.2, -0.5)):
                vps.append((x, y, z + h))
        for x in np.arange(24.9, 27.2, 0.6):
            for y in np.arange(6.6, 7.4, 0.4):
                vps.append((x, y, -1.0 + h))
        vps = np.array(vps)
        # the reader's own zone is not an "other" viewpoint
        rz = bd.reader_zone()
        rx, ry = [q[0] for q in rz], [q[1] for q in rz]
        keep = ~((vps[:, 0] >= min(rx)) & (vps[:, 0] <= max(rx)) & (vps[:, 1] >= min(ry)) & (vps[:, 1] <= max(ry)))
        vps = vps[keep]
        S = np.repeat(vps, len(tgt), 0)
        E = np.tile(tgt, (len(vps), 1))
        base = sl.segment_hits(tris, S, E)
        newly = sl.segment_hits(btris, S, E) & ~base
        per_vp = newly.reshape(len(vps), len(tgt)).mean(1)
        res[pose] = {"viewpoints": int(len(vps)), "rays": int(len(S)), "blocked_share": round(float(newly.mean()), 4),
                     "worst_viewpoint_share": round(float(per_vp.max()), 3),
                     "worst_viewpoint": [round(float(v), 2) for v in vps[int(np.argmax(per_vp))]],
                     "viewpoints_with_any_block": int((per_vp > 0).sum())}
    return res


def theme_keepouts(bd, g) -> Dict[str, float]:
    fp = bd.footprint() + bd.reader_zone()
    landing, flight = g.build_west_stair_segments()
    lift = g.build_west_lift()
    return {"to_west_stair_foot_m": round(_seg_rect_dist(fp, (flight.xmin, flight.xmax, flight.ymax, flight.ymax + 0.30)), 2),
            "to_lift_north_door_m": round(_seg_rect_dist(fp, (lift.xmin, lift.xmax, lift.ymax, lift.ymax + 1.5)), 2),
            "to_lift_east_door_m": round(_seg_rect_dist(fp, (lift.xmax, lift.xmax + 1.5, lift.ymin, lift.ymax)), 2),
            "to_bridge_west_foot_m": round(_seg_rect_dist(fp, (27.45, 28.02, 5.86, 7.43)), 2),
            "to_nearest_lectern_m": round(min(_seg_rect_dist(fp, (l.xmin, l.xmax, l.ymin, l.ymax)) for l in g.build_lecterns()), 2)}


def colonnade_view_blocked(bd, tris) -> Dict[str, float]:
    """From colonnade walkers (y 11.6 / 12.2, x 24.6..33.6, standing / seated) to the mirror pool + cascade + bridge."""
    T = sl.water_targets()
    tgt = np.concatenate([T["basin_1"], T["basin_2"], T["nappe_1"], np.array([(x, 9.9, 0.005) for x in np.linspace(25.0, 33.0, 9)]),
                          np.array([(x, 6.7, 1.0) for x in np.linspace(29.8, 33.4, 5)])])
    btris = sl.stack(sl.prim_solid(q) for q in bd.parts())
    res = {}
    for pose, h in (("stand", 1.60), ("seat", 1.20)):
        vps = np.array([(x, y, h) for x in np.arange(24.8, 33.5, 0.4) for y in (11.6, 12.2)])
        S = np.repeat(vps, len(tgt), 0)
        E = np.tile(tgt, (len(vps), 1))
        base = sl.segment_hits(tris, S, E)
        newly = sl.segment_hits(btris, S, E) & ~base
        res[pose] = {"blocked_share": round(float(newly.mean()), 4),
                     "worst_viewpoint_share": round(float(newly.reshape(len(vps), len(tgt)).mean(1).max()), 3)}
    return res


def arrival_visibility(bd, tris) -> Dict[str, object]:
    """Can people arriving along the colonnade from the east entry see the board face?"""
    q = bd.face_quad()
    c = np.mean(np.array(q), 0)
    hdr = np.array([(q[3][0] + q[2][0]) / 2, (q[3][1] + q[2][1]) / 2, q[2][2] - 0.15])     # header band centre
    out = {}
    for d in (2.0, 4.0, 6.0):
        eye = np.array([bd.cx + d, 11.9, 1.60])
        v = hdr - eye
        n = np.array([bd.n[0], bd.n[1], 0.0])
        inc = math.degrees(math.acos(abs(float(np.dot(-v, n)) / float(np.linalg.norm(v)))))
        blocked = bool(sl.segment_hits(tris, eye[None], hdr[None])[0])
        out["%.0fm_east" % d] = {"view_angle_to_face_normal_deg": round(inc, 1), "header_blocked": blocked}
    out["face_centre"] = [round(float(v), 3) for v in c]
    return out


def bamboo_covisibility(solids_double=None) -> Dict[str, object]:
    """Would the two bamboo fields read as scattered patches?  Share of standing viewpoints (all walkable
    tops, 0.5 m grid, eye 1.60) from which BOTH fields are visible (any of 9 sample points each)."""
    import bamboo_paving as bp
    from liushang_core import SiteGeometryBuilder

    p = default_params(bamboo_paving_sites=("pavilion_1", "lectern_south_1"))
    solids = solids_double if solids_double is not None else cc.detailed_site_solids(params=p)
    tris = sl.site_tris(exclude_prefixes=("Bamboo_",), solids=solids)
    # pavilion roofs / posts are meshes not in the site solids: add them
    tris = np.concatenate([tris, sl.stack(cc.cluster_solids())])
    flds = bp.fields(p)
    samples = []
    for f in flds:
        x0, x1, y0, y1 = f.rect
        samples.append(np.array([(x, y, f.z_top + 0.005) for x in np.linspace(x0 + 0.1, x1 - 0.1, 3)
                                 for y in np.linspace(y0 + 0.1, y1 - 0.1, 3)]))
    zones = {z.key: z for z in SiteGeometryBuilder(p).build_zones()}
    vps = []
    for key in ("colonnade", "tier2_view", "tier1_view", "sw_corner"):
        z = zones[key]
        xs = [q[0] for q in z.vertices_xy]
        ys = [q[1] for q in z.vertices_xy]
        for x in np.arange(min(xs) + 0.25, max(xs), 0.5):
            for y in np.arange(min(ys) + 0.25, max(ys), 0.5):
                if z.contains_xy(x, y):
                    vps.append((x, y, z.elevation_z + 1.60))
    vps = np.array(vps)
    seen, near = [], []
    for smp in samples:
        S = np.repeat(vps, len(smp), 0)
        E = np.tile(smp, (len(vps), 1))
        vis = ~sl.segment_hits(tris, S, E)
        seen.append(vis.reshape(len(vps), len(smp)).any(1))
        # "perceivable": visible AND within 10 m AND looked at >= 8 deg below the horizon (a floor patch seen
        # at a grazing angle from far away reads as a line, not as a material change)
        c = smp.mean(0)
        d = np.hypot(vps[:, 0] - c[0], vps[:, 1] - c[1])
        dep = np.degrees(np.arctan2(vps[:, 2] - c[2], d))
        near.append(seen[-1] & (d <= 10.0) & (dep >= 8.0))
    both = seen[0] & seen[1]
    both_p = near[0] & near[1]
    return {"viewpoints": int(len(vps)), "see_pavilion_field": round(float(seen[0].mean()), 3),
            "see_lectern_field": round(float(seen[1].mean()), 3), "see_both": round(float(both.mean()), 3),
            "perceive_pavilion_field": round(float(near[0].mean()), 3),
            "perceive_lectern_field": round(float(near[1].mean()), 3),
            "perceive_both": round(float(both_p.mean()), 3),
            "perceive_both_from": sorted({k for k, z in zones.items() for v in vps[both_p] if z.contains_xy(v[0], v[1])}),
            "both_from": sorted({k for k, z in zones.items() for v in vps[both] if z.contains_xy(v[0], v[1])}),
            "fields_distance_m": round(float(np.hypot(np.mean(flds[1].rect[:2]) - np.mean(flds[0].rect[:2]),
                                                      np.mean(flds[1].rect[2:]) - np.mean(flds[0].rect[2:]))), 2)}


# ---------------------------------------------------------------------------

def _view_summary(views) -> Dict[str, float]:
    """Bridge-centre share of visible water targets (3 basins + 3 weir lips + emergence), per pose."""
    return {pose: round(float(np.mean([v for kk, v in views["centre_" + pose].items()
                                       if not kk.endswith("_rail_only_blocked") and kk.startswith(("basin", "lip", "emergence"))])), 3)
            for pose in ("stand", "seat", "child")}


def collect() -> Dict[str, object]:
    # main model = 品丞's R10b decision (SiteParameters defaults): shallow stone arch + 1.10 full-length rail,
    # bamboo under pavilion 1 only, theme board 1.30, single-sided guide board.  Each option swaps one switch.
    p_main = default_params()
    solids = cc.detailed_site_solids(params=p_main)
    clr = bridge_clearance(p_main, solids)
    from detailed_3d_model import V4_VIEW
    rep = {"anchor": "TK-7Q4M-R10b",
           "v4": sl.cascade_view(V4_VIEW, p_main, solids),
           "main_model": {"east_bridge_style": p_main.east_bridge_style, "east_bridge_rail": p_main.east_bridge_rail,
                          "bamboo_paving_sites": list(p_main.bamboo_paving_sites),
                          "display_boards_enabled": p_main.display_boards_enabled,
                          "theme_board_top_m": DISPLAY_BOARDS["theme"]["top_z"], "guide_board_faces": 1,
                          "clearance_note": "网格采样（50 mm 步长）最低 %.3f m（东岸水边理论最小 0.050 m；均低于 %.2f m 基准，%.1f%% 水面宽不足；属品丞取舍后现状）"
                                            % (clr["min_clearance_m"], clr["required_m"],
                                               100 * clr["share_of_water_width_below_required"]),
                          "decision": "品丞拍板：仅亭下竹铺装 / 浅石拱 / 全长 1.10 石栏（品丞 12-14 定案，用地归类和防攀构造待报审核定）/ 主题板 1.30 / 导览板单面"},
           "bamboo": bamboo_paving.summary(p_main),
           "bamboo_option_double": bamboo_paving.summary(default_params(bamboo_paving_sites=("pavilion_1", "lectern_south_1"))),
           "bridge_main": bridge_report(p_main, solids), "bridge_main_views": bridge_views(p_main, solids),
           "boards": boards_report(p_main, solids)}
    p_beam = default_params(east_bridge_style="beam")
    s_beam = cc.detailed_site_solids(params=p_beam)
    rep["bridge_opt_beam"] = bridge_report(p_beam, s_beam)
    rep["bridge_opt_beam_views"] = bridge_views(p_beam, s_beam)
    p_low = default_params(east_bridge_rail="low_span")
    s_low = cc.detailed_site_solids(params=p_low)
    rep["bridge_opt_low_span"] = {"style": p_low.east_bridge_style, "rail": sb.rail_report(p_low), "falls": sb.fall_report(p_low)}
    rep["bridge_opt_low_span_views"] = bridge_views(p_low, s_low)
    rep["bridge_view_summary"] = {
        "main_arch_full_1.10": _view_summary(rep["bridge_main_views"]),
        "opt_arch_low_span_0.65": _view_summary(rep["bridge_opt_low_span_views"]),
        "opt_beam_full_1.10": _view_summary(rep["bridge_opt_beam_views"])}
    rep["bamboo_covisibility"] = bamboo_covisibility()
    led = GroundElementsModel(p_main)
    from liushang_core import DualPeriodEvaluator
    ev = DualPeriodEvaluator(p_main).evaluate_all("V2-A")
    rep["ledger_unchanged"] = {"net_walkable_viewing_m2": ev["ledger"]["net_walkable_viewing_m2"],
                               "south_sightline_clear": ev["elements"]["south_sightline_clear"],
                               "bridge_soffit_clearance_m (core spec)": ev["elements"]["bridge_soffit_clearance_m"],
                               "note": "竖向展板按诗牌先例为薄立板不扣观赏面积；竹铺装不改分区。core 的桥底净空是规格盒值"
                                       "（桥面 +0.40 − 0.20），不代表主模型；主模型浅石拱采样见 bridge_main.clearance："
                                       + rep["main_model"]["clearance_note"]}
    del led
    return rep


def main():
    rep = collect()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(rep, fh, ensure_ascii=False, indent=1, default=float)
    print(json.dumps(rep, ensure_ascii=False, indent=1, default=float))


if __name__ == "__main__":
    main()
