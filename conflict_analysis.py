"""conflict_analysis.py - 5 条设计矛盾的量化复核（只做分析，不改 SiteParameters / 账本 / 校验阈值）。

数值全部由 liushang_core（V2-A）派生；本文件里出现的常量只有两类：
- 规范取值（注明条文）；
- 设计假设（ASSUMPTIONS 字典，注明理由，需专业复核）。
输出 conflict_metrics.json，供 CONFLICTS_AND_OPTIONS_V2.md、4 联图与测试引用。
"""

import json
import math
import os

from liushang_core import (
    DualPeriodEvaluator,
    GroundElementsModel,
    ShowcaseTrackModel,
    SiteGeometryBuilder,
    WaterLoopModel,
    build_default_comparison_schemes,
)

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_JSON = os.path.join(HERE, "conflict_metrics.json")
G = 9.81
RHO = 1000.0

# ---- 规范取值 -------------------------------------------------------------
CODE = {
    "outdoor_passage_min_m": 1.50,        # GB 50763-2012 第 3.5.1 条：室外通道不宜小于 1.50 m
    "single_file_min_m": 0.90,            # 单人通行常用下限（检修/单向窄道的判别线）
    "step_riser_max_m": 0.150,            # GB 50763-2012 第 3.6.2 条：踏步高不宜大于 150 mm
    "step_riser_min_m": 0.100,            # 同上：不应小于 100 mm
    "step_tread_min_m": 0.300,            # 同上：踏步宽不宜小于 300 mm
    "ramp_slope_max": 1.0 / 12.0,         # GB 50763-2012 第 3.4.4 条：轮椅坡道最大坡度 1:12
    "nearshore_band_m": 2.0,              # GB 51192-2016 第 5.3.3 条：无防护驳岸近岸 2.0 m 内
    "nearshore_depth_max_m": 0.70,        # 同上：常水位水深不得大于 0.7 m（公园规范，作参照）
    "storm_return_period_low": 30,        # GB 50014-2021 表 4.1.3：超大城市下沉式广场 30~50 年
    "storm_return_period_high": 50,
    "makeup_outdoor_pct_of_flow": (3.0, 5.0),  # GB 50015-2019 第 3.12.2 条：室外水景补水 3%~5% 循环流量
    "sand_filter_rate_mph": (15.0, 25.0),      # CJJ 122-2017 表 5.4.2-1：石英砂滤速 15~25 m/h
    "sand_backwash_loss_m": (3.0, 5.0),        # 石英砂滤料水头损失达 3~5 m 时反冲洗
    "manual_lift_ref_kg": 25.0,                # ISO 11228-1 人工搬举参考质量 25 kg
}

# ---- 设计假设（需专业复核） ----------------------------------------------
ASSUMPTIONS = {
    "east_strip_x": (33.60, 37.46),       # ABCD楼.dwg：场地东界外有一条由 0.2 m 墙线围合的带状场地，用途与标高未标注
    "east_strip_y": (0.20, 11.10),
    "east_strip_z": 0.00,                 # 假设与东边缘带同标高，需现场核实
    "landing_width_m": 1.50,
    "equipment_water_m3": 1.0,            # 砂缸、泵房管路内存水
    "evaporation_mm_d": 5.0,              # 上海夏季开敞水面蒸发量级 4~6 mm/d
    "leak_splash_pct_v_d": 0.5,           # 渗漏与跌水飞溅，按水量 0.5%/d
    "overflow_above_water_m": 0.10,       # 主池常规溢流口高出常水位
    "emergency_spill_below_tier1_m": 0.10,  # 应急溢流高程比一级台阶低 0.10 m
    "pipe_n": 0.013,                      # 溢流管 Manning 糙率
    "pipe_slope": 0.01,                   # 溢流管坡度 1%
    "runoff_hard": 0.90,                  # 硬质铺装径流系数
    "colonnade_roof_to_basin_m2": None,   # C 楼南檐口落管接入镜池的屋面面积，默认取檐廊面积（见 compute）
    "basin_normal_depth_m": 0.06,         # TECTONICS 1.4：常水位 60 mm，暴雨涨至 80 mm
    "basin_max_depth_m": 0.08,
    "strainer_loss_m": (0.3, 1.0),        # 毛发收集器 清洁/堵塞
    "sand_loss_clean_m": 1.5,
    "uv_loss_m": (0.3, 0.5),
    "valve_k_extra": 4.6,                 # 2 个蝶阀 0.3 + 止回阀 2.0 + 2 个三通 1.0
    "room_pipe_extra_m": 8.0,             # 泵房内增加的 DN250 管长
    "eta_main": 0.70,                     # 216 m³/h 混流泵效率
    "eta_small": 0.55,                    # 小流量过滤泵效率
    "eta_half": 0.65,                     # 108 m³/h 泵效率
    "motor_margin": 1.15,
    "filter_flow_m3h": 25.0,              # 旁路过滤流量（周转约 2.7 h）
    "filter_pipe_d_m": 0.10,
    "filter_pipe_len_m": 20.0,
    "filter_k_sum": 10.0,
    "return_jet_loss_m": 0.5,
    "backwash_rate_lps_m2": 15.0,
    "backwash_min": 5.0,
    "backwash_per_week": 1.0,
    "glass_kg_per_m2_mm": 2.5,
    "case_frame_kg": 8.0,
    "exhibit_kg": 3.0,
    "platform_x": (22.40, 24.00),         # 东检修位挑台（距堰 3 x=24.6 留 0.60 m）
    "platform_gap_to_trench_m": 0.15,
    "davit_setback_m": 0.20,
}


from pump_room import BAY_ENVELOPE, MANHOLE_LID

PUMP_ROOM = (0.80, 3.00, 1.80, 4.00)  # 主体，另计西北检修凹位（均在三角范围内的新增部分）


def _tri_excess(box, limit):
    """矩形中落在 x + y > limit 一侧（越出西南三角）的面积。"""
    x0, x1, y0, y1 = box
    n, acc = 400, 0.0
    dx, dy = (x1 - x0) / n, (y1 - y0) / n
    for i in range(n):
        for j in range(n):
            if x0 + (i + 0.5) * dx + y0 + (j + 0.5) * dy > limit:
                acc += dx * dy
    return acc


def _clash_zone(site, box, limit):
    x0, x1, y0, y1 = box
    hits = {}
    for i in range(40):
        for j in range(40):
            x, y = x0 + (i + 0.5) * (x1 - x0) / 40, y0 + (j + 0.5) * (y1 - y0) / 40
            if x + y > limit:
                for z in site.build_zones():
                    if z.contains_xy(x, y):
                        hits[z.key] = z.elevation_z
    return hits


def recommended():
    return next(p for n, p in build_default_comparison_schemes() if n.startswith("V2-A"))


def storm_q(P, t_min):
    """上海市暴雨强度公式（DB31/T 1043-2017），q 单位 L/(s·hm²)。"""
    return 1600.0 * (1.0 + 0.846 * math.log10(P)) / (t_min + 7.0) ** 0.656


def manning_full_lps(d, n, s):
    a = math.pi * d * d / 4.0
    r = d / 4.0
    return 1000.0 * a * r ** (2.0 / 3.0) * math.sqrt(s) / n


def required_storage_m3(area_eff_m2, P, q_out_lps, t_max=180):
    """推理公式法：V = max_t [Σψ F · q(t) · t − Q_out · t]。"""
    best, t_best = 0.0, 0
    for t in range(1, t_max + 1):
        inflow = area_eff_m2 / 1e4 * storm_q(P, t) / 1000.0 * t * 60.0
        v = inflow - q_out_lps / 1000.0 * t * 60.0
        if v > best:
            best, t_best = v, t
    return best, t_best


def compute():
    p = recommended()
    A = ASSUMPTIONS
    site = SiteGeometryBuilder(p)
    zones = {z.key: z for z in site.build_zones()}
    water = WaterLoopModel(p, site)
    track = ShowcaseTrackModel(p)
    ground = GroundElementsModel(p)
    ev = DualPeriodEvaluator(p).evaluate_all("V2-A")
    led, hyd, kin, el = ev["ledger"], ev["hydraulics"], ev["kinematics"], ev["elements"]
    out = {"code": CODE, "assumptions": {k: v for k, v in A.items()}}

    # ================= 1 东入口 =================
    br = ground.build_east_bridge()
    basin = ground.build_ne_mirror_basin()
    e0x = site.get_step_polylines()["E0"][1][0]
    edge_w = p.site_length_x - e0x
    drop = br.zmax - zones["east_edge"].elevation_z
    n_r = max(2, math.ceil(drop / CODE["step_riser_max_m"] - 1e-9))
    riser = drop / n_r
    stair_run = (n_r - 1) * CODE["step_tread_min_m"]
    basin_on_edge = max(0.0, min(basin.xmax, p.site_length_x) - e0x) * (basin.ymax - basin.ymin)
    cy0, cy1 = p.cascade_center_y - 0.5 * p.weir_width_bw - 0.10, p.cascade_center_y + 0.5 * p.weir_width_bw + 0.10
    opt_a = {
        "stair_x": (e0x, p.site_length_x), "stair_y": (br.ymax, br.ymax + stair_run),
        "clear_width_m": edge_w, "overlay_east_edge_m2": round(edge_w * stair_run, 3),
        "basin_trim_to_x": e0x, "basin_area_after_m2": round((e0x - basin.xmin) * (basin.ymax - basin.ymin), 3),
        "path_len_to_colonnade_m": round(p.colonnade_face_y - br.ymax, 2),
        "passes_single_file": edge_w >= CODE["single_file_min_m"],
        "passes_outdoor_passage": edge_w >= CODE["outdoor_passage_min_m"],
        "viewing_net_change_m2": 0.0,
    }
    drop_b = br.zmax - A["east_strip_z"]
    n_rb = max(2, math.ceil(abs(drop_b) / CODE["step_riser_max_m"] - 1e-9))
    stair_run_b = (n_rb - 1) * CODE["step_tread_min_m"]
    sx0, sx1 = A["east_strip_x"]
    sy0, sy1 = A["east_strip_y"]
    lw = A["landing_width_m"]
    plat = (p.site_length_x, p.site_length_x + lw, p.bridge_center_y - lw / 2, p.bridge_center_y + lw / 2)
    st_b = (plat[3], plat[3] + stair_run_b)          # 平台北侧向北下 3 级
    path_b = (plat[0], plat[1], st_b[1], sy1)          # 0.00 通道向北到 y=11.10 墙线开口
    opt_b = {
        "platform": plat, "stair": (plat[0], plat[1], st_b[0], st_b[1]), "path": path_b,
        "clear_width_m": lw, "fits_strip": path_b[1] <= sx1 and plat[2] >= sy0,
        "offsite_area_m2": round(lw * lw + lw * stair_run_b + lw * (path_b[3] - path_b[2]), 2),
        "drop_m": round(drop_b, 3), "risers": n_rb, "riser_mm": round(abs(drop_b) / n_rb * 1000, 1),
        "ledger_change_m2": 0.0, "passes_outdoor_passage": lw >= CODE["outdoor_passage_min_m"],
        "openings": ["x=%.2f 墙线 y %.2f–%.2f（桥东支座）" % (p.site_length_x, plat[2], plat[3]),
                     "y=%.2f–11.30 墙线 x %.2f–%.2f（接既有东台阶落脚）" % (sy1, plat[0], plat[1])],
        "path_len_m": round(sy1 - st_b[1], 2),
    }
    run_len = (drop_b / 2.0) / CODE["ramp_slope_max"]
    r1 = (plat[0], plat[1], plat[2] - run_len, plat[2])
    mid = (plat[0], plat[0] + 2 * lw, r1[2] - lw, r1[2])
    r2 = (plat[1], plat[1] + lw, r1[2], plat[2])
    pth = (plat[1], plat[1] + lw, plat[2], sy1)
    segs = {"平台(+0.40)": plat, "第一跑(+0.40→+0.20)": r1, "中间平台(+0.20)": mid,
            "第二跑(+0.20→0.00)": r2, "通道(0.00)": pth}
    opt_bp = {
        "segments": segs, "run_len_m": run_len, "slope": round((drop_b / 2.0) / run_len, 4),
        "width_used_m": 2 * lw, "strip_width_m": sx1 - sx0,
        "fits_strip": (mid[2] >= sy0 and mid[1] <= sx1 and pth[3] <= sy1),
        "offsite_area_m2": round(sum((b[1] - b[0]) * (b[3] - b[2]) for b in segs.values()), 2),
        "handrails": "两跑两侧连续扶手（高差 0.20 m/跑 < 0.30 m，按 GB 50763 第 3.4.3 条可不设，仍建议设）",
    }
    # 西入口竖向通道起点：R4 起为西侧直跑楼梯顶平台（原为双跑坡道第一跑西端）
    wl = ground.build_west_stair_segments()[0]
    col_mid_y = p.colonnade_face_y + 0.5 * p.colonnade_width
    west_start = (wl.xmin, 0.5 * (wl.ymin + wl.ymax))
    west_outside = col_mid_y - west_start[1]
    detour = p.site_length_x + west_outside + west_start[0]
    direct = (p.colonnade_face_y - br.ymax) + (br.xmax - br.xmin) + stair_run
    opt_c = {"detour_m": round(detour, 1), "west_outside_m": round(west_outside, 1), "direct_m": round(direct, 1),
             "geometry_change": "无（仅东端加 1.05 m 栏杆封闭）", "ledger_change_m2": 0.0}
    opt_x1 = {"deck_z": 0.0, "soffit_clear_m": round(0.0 - p.bridge_thickness_m - 0.0, 2),
              "violates": "bridge_soffit_clearance_m >= 0.20 与锁定 bridge_deck_z"}
    need = CODE["outdoor_passage_min_m"] - edge_w
    deck = (e0x - need, e0x, br.ymax, p.colonnade_face_y)
    cover = (deck[1] - deck[0]) * (deck[3] - deck[2])
    cover_cas = (deck[1] - deck[0]) * max(0.0, min(deck[3], cy1) - max(deck[2], cy0))
    opt_d = {"deck": tuple(round(v, 3) for v in deck), "deck_width_m": round(need, 2),
             "clear_width_m": CODE["outdoor_passage_min_m"],
             "channel_cover_m2": round(cover, 2), "cascade_cover_m2": round(cover_cas, 2),
             "channel_water_after_m2": round(led["channel_water_area_m2"] - cover, 2),
             "water_display_after_m2": round(led["total_water_display_area_m2"] - cover, 2),
             "basin_trim_to_x": round(deck[0], 2),
             "basin_area_after_m2": round((deck[0] - basin.xmin) * (basin.ymax - basin.ymin), 2),
             "basin_viewing_overlap_after_m2": None,
             "risers_on_deck": n_r,
             "zone_sum_m2": led["sum_of_8_zones_m2"],
             "violates": "cascade_unobstructed（盖住跌水池 1 东部 %.2f m²）、明渠水面减少" % cover_cas}
    opt_x2 = {"deck_x": (e0x - lw, e0x), "cascade_cover_m2": round(lw * (cy1 - cy0), 2),
             "violates": "cascade_unobstructed（③→④ 不得遮挡）"}
    out["c1"] = {
        "east_edge_width_m": edge_w, "east_edge_x": (e0x, p.site_length_x),
        "bridge": (br.xmin, br.xmax, br.ymin, br.ymax, br.zmin, br.zmax),
        "bridge_east_gap_to_boundary_m": round(p.site_length_x - br.xmax, 2),
        "drop_m": round(drop, 3), "risers": n_r, "riser_mm": round(riser * 1000, 1),
        "stair_run_m": stair_run, "handrail_required": n_r >= 3,
        "ramp_run_1to12_m": round(drop * 12, 2), "ramp_run_1to20_m": round(drop * 20, 2),
        "basin_on_east_edge_m2": round(basin_on_edge, 3), "basin": (basin.xmin, basin.xmax, basin.ymin, basin.ymax),
        "cascade_y": (round(cy0, 2), round(cy1, 2)),
        "A": opt_a, "B": opt_b, "Bplus": opt_bp, "C": opt_c, "D": opt_d, "X1": opt_x1,
    }

    # ================= 2 水量 =================
    pts = water.get_waypoints()
    l12, l23 = pts["P1"].distance_to(pts["P2"]), pts["P2"].distance_to(pts["P3"])
    l34 = math.hypot(pts["P4"].x - pts["P3"].x, pts["P4"].y - pts["P3"].y)
    a_ch = p.channel_width_b * p.channel_depth_h
    pool_w = p.colonnade_face_y - p.pool_south_y
    pool_d = p.pool_water_z - p.pool_bottom_z
    v_ch = hyd["channel_volume_m3"]
    v_cas = l34 * p.weir_width_bw * 0.22
    v_pool = p.pool_length_x * pool_w * pool_d
    v_pipe = hyd["hidden_length_m"] * math.pi * 0.125 ** 2
    trench_w = p.rail_wall_y - track.trench_south_y
    v_trench = p.pool_length_x * trench_w * p.pool_trench_depth_m
    v_cases = sum(math.prod(q.size) for q in track.get_all_poses() if not q.is_visible)
    v_total = hyd["system_water_volume_m3"] + v_trench - v_cases + A["equipment_water_m3"]
    q = p.pump_flow_m3s * 3600.0
    h_w = hyd["weir_nappe_head_mm"] / 1000.0
    a_up = v_ch / p.channel_depth_h + 3 * p.step_width_east * p.weir_width_bw
    v_db = h_w * a_up
    pool_area = led["pool_area_m2"]
    rise_db = v_db / pool_area
    a_water = led["channel_water_area_m2"] + 3 * p.step_width_east * p.weir_width_bw + pool_area + led["ne_basin_area_m2"]
    evap = A["evaporation_mm_d"] / 1000.0 * a_water
    f_area = A["filter_flow_m3h"] / CODE["sand_filter_rate_mph"][1]
    f_d = math.sqrt(4 * f_area / math.pi)
    f_d_sel = math.ceil(f_d * 10) / 10.0
    f_area_sel = math.pi * f_d_sel ** 2 / 4.0
    backwash = f_area_sel * A["backwash_rate_lps_m2"] / 1000.0 * A["backwash_min"] * 60.0
    leak = A["leak_splash_pct_v_d"] / 100.0 * v_total
    makeup_d = evap + backwash * A["backwash_per_week"] / 7.0 + leak
    overflow_z = p.pool_water_z + A["overflow_above_water_m"]
    tier1_z = -2.0 * p.total_drop_m / 3.0
    spill_z = tier1_z - A["emergency_spill_below_tier1_m"]
    stor_ovf = (overflow_z - p.pool_water_z) * pool_area
    stor_emg = (spill_z - overflow_z) * pool_area
    full_filter_area = q / CODE["sand_filter_rate_mph"][1]
    sec_api = pool_w * pool_d
    sec_full = sec_api + trench_w * p.pool_trench_depth_m
    v_pool_full = p.pump_flow_m3s / sec_full
    l45 = hyd["seg_45_pool_m"]
    trip_full = hyd["total_cycle_min"] + (l45 / v_pool_full - l45 / hyd["v_pool_mps"]) / 60.0
    geo = hyd["geometry_check"]
    shared = v_pool + v_trench + v_pipe - v_cases + A["equipment_water_m3"] + geo["basins_with_films_m3"]
    out["c2"] = {
        "geometry_check": geo,
        "geometry_total_m3_range": [round(shared + v, 2) for v in geo["channel_m3_range"]],
        "api_total_m3": hyd["system_water_volume_m3"],
        "api_parts_m3": {"明渠": round(v_ch, 2), "跌水池": round(v_cas, 2), "水池浅区": round(v_pool, 2), "暗管": round(v_pipe, 2)},
        "trench_m3": round(v_trench, 2), "trench_dims": (p.pool_length_x, round(trench_w, 2), p.pool_trench_depth_m),
        "maintenance_md_trench_m3": round(p.rail_length_m * trench_w * p.pool_trench_depth_m, 2),
        "submerged_cases_m3": round(v_cases, 2), "equipment_m3": A["equipment_water_m3"],
        "total_m3": round(v_total, 2), "ratio_vs_api": round(v_total / hyd["system_water_volume_m3"], 2),
        "turnover_full_min": round(v_total / q * 60, 1), "turnover_full_per_h": round(q / v_total, 2),
        "turnover_api_min": round(hyd["system_water_volume_m3"] / q * 60, 1),
        "trip_time_min": hyd["total_cycle_min"],
        "filter_flow_m3h": A["filter_flow_m3h"], "turnover_side_h": round(v_total / A["filter_flow_m3h"], 2),
        "turnover_side_per_d": round(24 * A["filter_flow_m3h"] / v_total, 1),
        "drainback_m3": round(v_db, 2), "drainback_area_m2": round(a_up, 2), "drainback_rise_mm": round(rise_db * 1000, 1),
        "water_surface_m2": round(a_water, 2), "evap_m3_d": round(evap, 2), "backwash_m3_each": round(backwash, 2),
        "leak_m3_d": round(leak, 2), "makeup_m3_d": round(makeup_d, 2), "makeup_pct_v": round(makeup_d / v_total * 100, 1),
        "code_makeup_m3h": tuple(round(q * x / 100.0, 2) for x in CODE["makeup_outdoor_pct_of_flow"]),
        "overflow_z": round(overflow_z, 3), "spill_z": round(spill_z, 3), "tier1_z": round(tier1_z, 3),
        "storage_overflow_m3": round(stor_ovf, 2), "storage_rain_after_drainback_m3": round(stor_ovf - v_db, 2),
        "storage_emergency_m3": round(stor_emg, 2),
        "full_flow_filter_area_m2": round(full_filter_area, 2),
        "pool_section_api_m2": round(sec_api, 3), "pool_section_full_m2": round(sec_full, 3),
        "v_pool_api_mps": hyd["v_pool_mps"], "v_pool_full_mps": round(v_pool_full, 4),
        "gamma_api": kin["speed_ratio_vs_pool_water"], "gamma_full": round(p.showcase_speed_mps / v_pool_full, 2),
        "trip_full_min": round(trip_full, 1),
        "side_filter_d_m": f_d_sel, "side_filter_rate_mph": round(A["filter_flow_m3h"] / f_area_sel, 1),
    }

    # ================= 3 泵扬程 =================
    v_pipe_ms = hyd["v_pipe_mps"]
    hv = v_pipe_ms ** 2 / (2 * G)
    api_h = hyd["total_head_m"]
    static = abs(p.pool_water_z)
    api_loss = api_h - static
    k_extra = A["valve_k_extra"] * hv
    room = 0.022 * A["room_pipe_extra_m"] / 0.25 * hv
    clean = api_h + A["strainer_loss_m"][0] + A["sand_loss_clean_m"] + A["uv_loss_m"][0] + k_extra + room
    dirty = api_h + A["strainer_loss_m"][1] + CODE["sand_backwash_loss_m"][1] + A["uv_loss_m"][1] + k_extra + room

    def shaft_kw(qm3s, h, eta):
        return RHO * G * qm3s * h / (1000.0 * eta)

    main_h = (api_h + A["strainer_loss_m"][0] + k_extra) * 1.10
    main_h_dirty = (api_h + A["strainer_loss_m"][1] + k_extra) * 1.10
    qf = A["filter_flow_m3h"] / 3600.0
    vf = qf / (math.pi * A["filter_pipe_d_m"] ** 2 / 4)
    hvf = vf ** 2 / (2 * G)
    f_fric = 0.025 * A["filter_pipe_len_m"] / A["filter_pipe_d_m"] * hvf + A["filter_k_sum"] * hvf
    side_clean = f_fric + A["strainer_loss_m"][0] + A["sand_loss_clean_m"] + A["uv_loss_m"][0] + A["return_jet_loss_m"]
    side_dirty = f_fric + A["strainer_loss_m"][1] + CODE["sand_backwash_loss_m"][1] + A["uv_loss_m"][1] + A["return_jet_loss_m"]
    out["c3"] = {
        "q_m3h": q, "v_pipe_mps": v_pipe_ms, "static_m": static, "api_head_m": api_h, "api_loss_m": round(api_loss, 3),
        "api_kw": hyd["pump_power_kw"], "api_eta": p.pump_efficiency,
        "full_clean_m": round(clean, 2), "full_dirty_m": round(dirty, 2),
        "full_clean_kw": round(shaft_kw(p.pump_flow_m3s, clean, p.pump_efficiency), 2),
        "full_dirty_kw": round(shaft_kw(p.pump_flow_m3s, dirty, p.pump_efficiency), 2),
        "full_motor_kw": (round(shaft_kw(p.pump_flow_m3s, clean, p.pump_efficiency) * A["motor_margin"], 1),
                          round(shaft_kw(p.pump_flow_m3s, dirty, p.pump_efficiency) * A["motor_margin"], 1)),
        "stack_clean": {"静扬程": static, "管道沿程+局部(API)": round(api_loss, 3), "毛发收集器": A["strainer_loss_m"][0],
                        "砂缸": A["sand_loss_clean_m"], "UV": A["uv_loss_m"][0], "阀门三通": round(k_extra, 3),
                        "泵房管段": round(room, 3)},
        "stack_dirty": {"静扬程": static, "管道沿程+局部(API)": round(api_loss, 3), "毛发收集器": A["strainer_loss_m"][1],
                        "砂缸": CODE["sand_backwash_loss_m"][1], "UV": A["uv_loss_m"][1], "阀门三通": round(k_extra, 3),
                        "泵房管段": round(room, 3)},
        "full_filter_area_m2": round(q / CODE["sand_filter_rate_mph"][1], 2),
        "pump_room_bay": BAY_ENVELOPE,
        "pump_room_inner_m2": round((2.85 - 0.95) * (3.85 - 1.95)
                                   + (0.95 - MANHOLE_LID[0]) * (3.85 - MANHOLE_LID[2])
                                   + (MANHOLE_LID[1] - MANHOLE_LID[0]) * (MANHOLE_LID[3] - 3.85), 2),
        "main_head_m": round(main_h, 2), "main_head_dirty_m": round(main_h_dirty, 2),
        "main_kw_dirty": round(shaft_kw(p.pump_flow_m3s, main_h_dirty, A["eta_main"]), 2),
        "main_motor_kw": (round(shaft_kw(p.pump_flow_m3s, main_h, A["eta_main"]) * A["motor_margin"], 2),
                          round(shaft_kw(p.pump_flow_m3s, main_h_dirty, A["eta_main"]) * A["motor_margin"], 2)),
        "half_flow_head_m": round(main_h, 2),
        "pump_room_box": PUMP_ROOM, "pump_room_tier2_clash_m2": round(_tri_excess(PUMP_ROOM, p.pool_south_y), 3),
        "pump_room_roof_top_z": -0.30,
        "pump_room_clash_zone": _clash_zone(site, PUMP_ROOM, p.pool_south_y),
        "main_kw_half_dirty": round(shaft_kw(p.pump_flow_m3s / 2, main_h_dirty, A["eta_main"]), 2),
        "tier2_z": -p.total_drop_m / 3.0,
        "pump_room_proposed": (0.0, 3.0, p.south_margin, p.south_margin + 3.0),
        "pump_room_proposed_inner_m2": round((3.0 - 0.3) * (3.0 - 0.3), 2),
        "main_kw_single": round(shaft_kw(p.pump_flow_m3s, main_h, A["eta_main"]), 2),
        "main_kw_half": round(shaft_kw(p.pump_flow_m3s / 2, main_h, A["eta_main"]), 2),
        "half_eta": A["eta_half"],
        "half_kw_range": (round(shaft_kw(p.pump_flow_m3s / 2, main_h, A["eta_half"]), 2),
                          round(shaft_kw(p.pump_flow_m3s / 2, main_h_dirty, A["eta_half"]), 2)),
        "half_motor_kw": (round(shaft_kw(p.pump_flow_m3s / 2, main_h, A["eta_half"]) * A["motor_margin"], 2),
                          round(shaft_kw(p.pump_flow_m3s / 2, main_h_dirty, A["eta_half"]) * A["motor_margin"], 2)),
        "side_clean_m": round(side_clean, 2), "side_dirty_m": round(side_dirty, 2),
        "side_v_mps": round(vf, 2), "side_kw": round(shaft_kw(qf, side_dirty, A["eta_small"]), 2),
    }

    # ================= 4 展柜检修 =================
    cy = track.showcase_y
    hd = 0.5 * p.showcase_depth_y
    ty = track.trench_south_y
    shallow_w = ty - p.pool_south_y
    turn_x = (track.x_center - 0.5 * track.straight_span_m - track.turn_radius_m,
              track.x_center + 0.5 * track.straight_span_m + track.turn_radius_m)
    # 沿用 #4 的两立面+一平面等效夹胶折算，L 框重按边长、展品按平面比。
    large_w, _, large_h = track.case_size("L")
    glass_area = large_w * (2 * large_h + p.showcase_depth_y)
    glass_kg = glass_area * A["glass_kg_per_m2_mm"] * 16.0 + glass_area * 1.52 * 1.07
    medium_area = p.showcase_width_x * (2*p.showcase_height_z+p.showcase_depth_y)
    medium_kg = medium_area * (16*A["glass_kg_per_m2_mm"] + 1.52*1.07) + A["case_frame_kg"] + A["exhibit_kg"]
    case_kg = (glass_kg + A["case_frame_kg"] * sum(track.case_size("L")) / sum(track.case_size("M"))
               + A["exhibit_kg"] * large_w / p.showcase_width_x)
    svc_w = track.x_center - 0.5 * track.straight_span_m
    svc_e = track.x_center + 0.5 * track.straight_span_m
    half = 0.5 * (A["platform_x"][1] - A["platform_x"][0])
    py1 = ty - A["platform_gap_to_trench_m"]
    weir3 = site.get_weir_x_positions()[-1]
    px0, px1 = svc_w - half, svc_w + half
    ex0, ex1 = svc_e - half, svc_e + half
    plat_area = (px1 - px0) * (py1 - p.pool_south_y)
    # 西侧竖向通道到达一级观赏区的落脚段：R4 起为西楼梯梯段底（原为坡道底层平台）
    west_exit = ground.build_west_stair_segments()[-1]
    case_turn_top = track.z_center + 0.5 * large_h
    davit_reach = p.rail_wall_y + A["davit_setback_m"] - cy
    arm_needed = p.rail_wall_y - (p.pool_south_y + CODE["nearshore_band_m"] + 0.15 + hd)
    out["c4"] = {
        "case_y": round(cy, 3), "case_face_y": round(cy - hd, 3), "trench_south_y": ty, "pool_edge_y": p.pool_south_y,
        "shallow_band_m": round(shallow_w, 2), "edge_to_case_m": round(cy - hd - p.pool_south_y, 2),
        "trench_edge_to_case_m": round(cy - hd - ty, 2), "turn_x": tuple(round(x, 2) for x in turn_x),
        "intake_p5": (pts["P5"].x, pts["P5"].y), "weir3_x": weir3,
        "medium_kg": round(medium_kg, 1), "mass_delta_kg": round(case_kg-medium_kg, 1),
        "medium_kNm": round(medium_kg*G*p.arm_length_m/1000, 3),
        "large_kNm": round(case_kg*G*p.arm_length_m/1000, 3),
        "delta_kNm": round((case_kg-medium_kg)*G*p.arm_length_m/1000, 3),
        "case_glass_m2": round(glass_area, 3), "case_kg": round(case_kg, 1),
        "persons_needed": math.ceil(case_kg / CODE["manual_lift_ref_kg"]),
        "service_x": (round(svc_w, 3), round(svc_e, 3)),
        "platform": (round(px0, 3), round(px1, 3), p.pool_south_y, round(py1, 3)),
        "platform_east": (round(ex0, 3), round(ex1, 3), p.pool_south_y, round(py1, 3)),
        "nearshore_band_y": round(p.pool_south_y + CODE["nearshore_band_m"], 2),
        "platform_area_m2": round(plat_area, 2),
        "platform_to_case_m": round(cy - hd - py1, 2), "platform_east_to_weir3_m": round(weir3 - ex1, 2),
        "platform_to_intake_m": round(math.hypot(pts["P5"].x - px0, pts["P5"].y - py1), 2),
        "west_exit": (west_exit.xmin, west_exit.xmax, west_exit.ymin, west_exit.ymax, west_exit.zmin),
        "west_exit_to_platform_m": round(max(0.0, px0 - west_exit.xmax, west_exit.xmin - px1), 2),
        "platform_deck_z": -2.0 * p.total_drop_m / 3.0, "case_turn_top_z": round(case_turn_top, 3),
        "service_case_bottom_z": round(track.z_center + track.turn_radius_m - 0.5 * large_h, 3),
        "slide_step_m": round(track.z_center + track.turn_radius_m - 0.5 * large_h - (-2.0 * p.total_drop_m / 3.0), 3),
        "pool_water_after_platform_m2": round(pool_area - plat_area, 2),
        "submergence_after_platform": kin["submergence_feasible"] and py1 < ty,
        "effective_depth_m": kin["effective_pool_depth_m"], "required_depth_m": kin["required_submergence_depth_m"],
        "nearshore_depth_m": round(p.pool_water_z - (p.pool_bottom_z - p.pool_trench_depth_m), 2),
        "nearshore_shortfall_m": round(CODE["nearshore_band_m"] - shallow_w, 2),
        "arm_for_2m_buffer_m": round(arm_needed, 2), "arm_locked_m": p.arm_length_m,
        "davit_reach_m": round(davit_reach, 2),
        "davit_lift_m": round(0.0 - track.z_center, 2),
        "cover_on_drawdown_m": round(p.pool_water_z - rise_db - (track.z_center - track.turn_radius_m + 0.5 * large_h), 3),
        "lower_case_top_z": round(track.z_center - track.turn_radius_m + 0.5 * large_h, 3),
        "floor_clear_m": round(track.z_center - track.turn_radius_m - 0.5 * large_h - (p.pool_bottom_z - p.pool_trench_depth_m), 3),
        "check_margin_m": round(kin["effective_pool_depth_m"] - kin["required_submergence_depth_m"], 3),
        "drawdown_m": round(rise_db, 3),
        "static_level_if_running_1_35": round(p.pool_water_z + rise_db, 3),
        "depth_if_static_1_35_m": round(kin["effective_pool_depth_m"] - rise_db, 3),
        "check_if_static_1_35": kin["effective_pool_depth_m"] - rise_db >= kin["required_submergence_depth_m"] - 1e-4,
        "upper_case_bottom_z": round(track.z_center + track.turn_radius_m - 0.5 * large_h, 3),
    }

    # ================= 5 镜池调蓄 =================
    roof = A["colonnade_roof_to_basin_m2"] or led["colonnade_circulation_m2"]
    open_area = led["gross_site_area_m2"] - led["colonnade_circulation_m2"]
    water_open = led["channel_water_area_m2"] + pool_area + led["ne_basin_area_m2"]
    a_eff = water_open * 1.0 + (open_area - water_open) * A["runoff_hard"] + roof * 1.0
    basin_area = led["ne_basin_area_m2"]
    basin_full = basin_area * A["basin_max_depth_m"]
    basin_live = basin_area * (A["basin_max_depth_m"] - A["basin_normal_depth_m"])
    rows = {}
    for P in (CODE["storm_return_period_low"], CODE["storm_return_period_high"]):
        q5 = storm_q(P, 5)
        d60 = storm_q(P, 60) * 60 * 60 / 1e4
        v60 = d60 / 1000.0 * a_eff
        rows[str(P)] = {
            "q5_lps_ha": round(q5, 1), "peak_lps": round(q5 * a_eff / 1e4, 1), "depth_60_mm": round(d60, 1),
            "volume_60_m3": round(v60, 1), "basin_share_pct": round(basin_full / v60 * 100, 2),
            "basin_live_share_pct": round(basin_live / v60 * 100, 2),
            "basin_fill_s": round(basin_full / (q5 * roof / 1e4 / 1000.0), 0),
            "basin_live_fill_s": round(basin_live / (q5 * roof / 1e4 / 1000.0), 0),
        }
        for dn in (0.15, 0.20, 0.25):
            cap = manning_full_lps(dn, A["pipe_n"], A["pipe_slope"])
            v, t = required_storage_m3(a_eff, P, cap)
            rows[str(P)]["DN%d" % int(dn * 1000)] = {"cap_lps": round(cap, 1), "storage_m3": round(v, 2), "t_min": t}
    # 灵敏度复核。按 98 m² 有效自由水面，预扣衬板、三足及边缘占面。
    free_area = 98.0
    worst = geo["drainback_upper_m3"]
    out["c5"] = {
        "free_area_sensitivity_m2": free_area,
        "drainback_high_m3": worst,
        "pool_storage_high_drainback_m3": round((spill_z-p.pool_water_z)*free_area - worst, 2),
        "normal_reserve_high_drainback_m3": round((overflow_z-p.pool_water_z)*free_area - worst, 2),
        "basin_area_m2": basin_area, "basin_full_m3": round(basin_full, 3), "basin_live_m3": round(basin_live, 3),
        "roof_m2": roof, "open_area_m2": round(open_area, 2), "a_eff_m2": round(a_eff, 1), "storms": rows,
        "pool_storage_overflow_m3": out["c2"]["storage_rain_after_drainback_m3"],
        "pool_storage_emergency_m3": out["c2"]["storage_emergency_m3"],
        "pool_storage_total_m3": round(out["c2"]["storage_rain_after_drainback_m3"] + out["c2"]["storage_emergency_m3"], 2),
        "upper_case_bottom_z": out["c4"]["upper_case_bottom_z"],
    }
    out["ledger_unchanged"] = {"sum": led["sum_of_8_zones_m2"], "error": led["ledger_error_m2"],
                               "net_viewing": led["net_walkable_viewing_m2"], "score": ev["composite_score"]}
    return out


def main():
    res = compute()
    with open(OUT_JSON, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1)
    print(json.dumps({k: res[k] for k in ("c1", "c2", "c3", "c4", "c5")}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
