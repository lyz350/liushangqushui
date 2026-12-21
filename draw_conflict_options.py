"""draw_conflict_options.py - 5 条设计矛盾的选项图（4 联），输出 boards/v2_conflict_options.png。

① 东入口：现状阻断 + 选项 A/B/B+/C 平面；② 水量与调蓄（矛盾 2、5 合并）：池剖面标高 + 水量/暴雨柱；
③ 泵扬程叠加：API / 全流量过滤 / 推荐分离式；④ 展柜检修挑台：平面 + 剖面，联动可潜校验。
全部数值读自 conflict_analysis.compute()（liushang_core V2-A 派生 + 注明的假设）。
"""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, Polygon, Rectangle  # noqa: E402

from conflict_analysis import compute, recommended  # noqa: E402
from liushang_core import GroundElementsModel, ShowcaseTrackModel, SiteGeometryBuilder  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "boards", "v2_conflict_options.png")
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC"]
plt.rcParams["axes.unicode_minus"] = False
INK, MUTED, WATER, AMBER, RED, GREEN, VIOLET = "#0f172a", "#475569", "#0284c7", "#d97706", "#dc2626", "#16a34a", "#7c3aed"
ZC = {"pool": "#bae6fd", "tier3_channel": "#7dd3fc", "tier2_view": "#fef3c7", "tier1_view": "#fde68a",
      "colonnade": "#e2e8f0", "south_edge": "#e5e7eb", "east_edge": "#cbd5e1", "sw_corner": "#ddd6fe"}


def _rect(ax, b, **kw):
    x0, x1, y0, y1 = b[:4]
    ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, **kw))


def _title(ax, code, text, sub):
    ax.set_title("%s  %s" % (code, text), loc="left", fontsize=15, fontweight="bold", color=INK, pad=24)
    ax.text(0.0, 1.015, sub, transform=ax.transAxes, fontsize=10, color=MUTED, va="bottom")


def panel_entrance(ax, p, R):
    c = R["c1"]
    site = SiteGeometryBuilder(p)
    for z in site.build_zones():
        ax.add_patch(Polygon(z.vertices_xy, closed=True, fc=ZC[z.key], ec="#94a3b8", lw=0.5))
    g = GroundElementsModel(p)
    _rect(ax, c["basin"], fc="#0e7490", ec="none", alpha=0.75)
    ax.text(28.0, 10.17, "东北镜池 0.08 m 薄水", color="white", fontsize=8.5, ha="center", va="center")
    br = c["bridge"]
    _rect(ax, br, fc="#a8a29e", ec=INK, lw=1.0)
    for st in g.build_east_bridge_stairs():
        _rect(ax, (st.xmin, st.xmax, st.ymin, st.ymax), fc="#d6d3d1", ec=INK, lw=0.4)
    ax.text(31.6, 6.7, "石桥 +0.40", fontsize=9, ha="center", va="center", fontweight="bold")
    y0, y1 = c["cascade_y"]
    _rect(ax, (p.pool_length_x, c["east_edge_x"][0], y0, y1), fc="none", ec=WATER, lw=1.2, ls="--")
    ax.text(27.0, 9.1, "三道跌水（不得遮挡）", color=WATER, fontsize=8.5)
    # 现状阻断
    ax.add_patch(Rectangle((c["east_edge_x"][0], c["basin"][2]), c["east_edge_width_m"], c["basin"][3] - c["basin"][2],
                           fc="none", ec=RED, lw=2.2, hatch="xx"))
    ax.annotate("阻断①：镜池占东边缘带 %.2f m²" % c["basin_on_east_edge_m2"], (33.3, 10.1), (25.2, 12.15),
                color=RED, fontsize=9.5, fontweight="bold", arrowprops=dict(arrowstyle="->", color=RED))
    ax.annotate("阻断②：桥面 +0.40 / 边缘带 0.00\n无踏步；边缘带净宽仅 %.2f m" % c["east_edge_width_m"],
                (33.5, 7.3), (24.8, 4.6), color=RED, fontsize=9.5, fontweight="bold",
                arrowprops=dict(arrowstyle="->", color=RED))
    # 场地外条带（DWG）
    sx0, sx1 = R["assumptions"]["east_strip_x"]
    sy0, sy1 = R["assumptions"]["east_strip_y"]
    _rect(ax, (sx0, sx1, sy0, sy1), fc="#f8fafc", ec="#64748b", lw=0.8, ls=":")
    ax.text(0.5 * (sx0 + sx1), 0.8, "场地外条带\n(DWG 墙线围合，\n用途/标高待核)", fontsize=7.8, ha="center", color=MUTED)
    # 推荐 B：平台 + 3 级踏步 + 北向通道；B+ 无障碍升级用虚线
    b = c["B"]
    for nm, bb in c["Bplus"]["segments"].items():
        if "跑" in nm or "中间" in nm:
            _rect(ax, bb, fc="#f0fdf4", ec="#15803d", lw=0.9, ls="--")
    _rect(ax, b["platform"], fc="#86efac", ec="#14532d", lw=1.0)
    _rect(ax, b["stair"], fc=GREEN, ec="#14532d", lw=1.0, hatch="--")
    _rect(ax, b["path"], fc="#bbf7d0", ec="#14532d", lw=1.0)
    ax.text(34.35, 6.7, "平台\n+0.40", fontsize=8, ha="center", va="center", color="#14532d", fontweight="bold")
    ax.text(34.35, 7.75, "%d×%.0f" % (b["risers"], b["riser_mm"]), fontsize=7.5, ha="center", va="center", color="white")
    ax.add_patch(FancyArrowPatch((34.35, 11.9), (34.35, 8.3), arrowstyle="-|>", mutation_scale=16, lw=2.0, color="#14532d"))
    ax.text(36.0, 4.0, "B+\n1:12\n双跑", fontsize=7.8, color="#15803d", ha="center", va="center")
    ax.text(36.0, 11.95, "推荐 B：场地外平台\n+3 级 + %.2f m 通道" % b["clear_width_m"], fontsize=9, color="#14532d",
            fontweight="bold", va="bottom", ha="center")
    d = c["D"]
    _rect(ax, d["deck"], fc="none", ec=VIOLET, lw=1.6, ls="-.")
    ax.text(d["deck"][0] - 0.1, 8.7, "D", color=VIOLET, fontsize=12, fontweight="bold", ha="right")
    # 选项 A（东边缘带内 3 级踏步）
    ax_ = c["A"]
    _rect(ax, (ax_["stair_x"][0], ax_["stair_x"][1], ax_["stair_y"][0], ax_["stair_y"][1]), fc="none", ec=AMBER, lw=1.6)
    ax.text(32.2, 8.05, "A", color=AMBER, fontsize=12, fontweight="bold")
    ax.text(14.0, 1.6, ("A  边缘带内 %d 级×%.0f mm + 镜池截至 x=%.1f：净宽 %.2f m < 0.90 → 不可行\n"
                       "B  场地外平台 + 3 级 + %.2f m 通道：账本 0 变化，场地外 %.1f m² → 推荐\n"
                       "B+ 再加 1:12 双跑（每跑 %.1f m）：场地外共 %.1f m²，无障碍直达\n"
                       "C  东端封闭作观景台：0 改动，东侧到达改绕西入口约 %.0f m\n"
                       "D  最小让步（场地内）：东臂明渠加 %.2f m 甲板，盖水 %.2f m²、跌水 %.2f m²")
            % (c["risers"], c["riser_mm"], ax_["basin_trim_to_x"], ax_["clear_width_m"], b["clear_width_m"],
               b["offsite_area_m2"], c["Bplus"]["run_len_m"], c["Bplus"]["offsite_area_m2"], c["C"]["detour_m"],
               d["deck_width_m"], d["channel_cover_m2"], d["cascade_cover_m2"]),
            fontsize=8.6, color=INK, va="bottom", bbox=dict(fc="white", ec="#cbd5e1", lw=0.6))
    ax.set_xlim(13.5, 38.6)
    ax.set_ylim(0.0, 13.6)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    _title(ax, "①", "东入口：檐廊 → 石桥东端", "矛盾 1 · 平面示意（局部坐标 m）· 红叉 = 现状阻断，绿 = 推荐 B，紫点划 = 场地内最小让步 D")


def panel_water(ax, ax2, p, R):
    c2, c5 = R["c2"], R["c5"]
    tr = ShowcaseTrackModel(p)
    ty = tr.trench_south_y
    floor = p.pool_bottom_z - p.pool_trench_depth_m
    ax.add_patch(Polygon([(5.6, 0.0), (6.6, 0.0), (6.6, -0.5), (6.6, -1.0), (p.pool_south_y, p.pool_bottom_z),
                          (ty, p.pool_bottom_z), (ty, floor), (p.rail_wall_y, floor), (p.rail_wall_y, 0.0),
                          (p.rail_wall_y + 0.4, 0.0), (p.rail_wall_y + 0.4, -2.45), (5.6, -2.45)],
                         closed=True, fc="#e5e7eb", ec=INK, lw=1.0))
    _rect(ax, (p.pool_south_y, ty, p.pool_bottom_z, p.pool_water_z), fc="#7dd3fc", ec="none")
    _rect(ax, (ty, p.rail_wall_y, floor, p.pool_water_z), fc="#38bdf8", ec="none")
    _rect(ax, (p.pool_south_y, p.rail_wall_y, p.pool_water_z, c2["overflow_z"]), fc="#fde68a", ec="none", alpha=0.9)
    _rect(ax, (p.pool_south_y, p.rail_wall_y, c2["overflow_z"], c2["spill_z"]), fc="#fecaca", ec="none", alpha=0.8)
    for z, lab, col in ((p.pool_water_z, "常水位 %.2f" % p.pool_water_z, WATER),
                        (p.pool_water_z + c2["drainback_rise_mm"] / 1000.0, "停泵回落 +%.0f mm" % c2["drainback_rise_mm"], AMBER),
                        (c2["overflow_z"], "常规溢流 %.2f" % c2["overflow_z"], AMBER),
                        (c2["spill_z"], "应急溢流 %.2f" % c2["spill_z"], RED),
                        (c2["tier1_z"], "一级台阶 %.2f" % c2["tier1_z"], INK),
                        (c5["upper_case_bottom_z"], "上轨柜底 %.2f" % c5["upper_case_bottom_z"], VIOLET)):
        ax.plot([p.pool_south_y - 0.1, p.rail_wall_y], [z, z], color=col, lw=1.0, ls="--")
        nudge = {"上轨": 0.05, "一级": -0.03, "停泵": 0.07, "常规": -0.035, "常水": -0.04, "应急": -0.01}
        dz = next((v for k, v in nudge.items() if lab.startswith(k)), 0.0)
        ax.text(p.rail_wall_y + 0.5, z + dz, lab, color=col, fontsize=8.5, va="center")
    ax.text(7.4, -1.47, "浅区 %.1f m³" % c2["api_parts_m3"]["水池浅区"], fontsize=8.5, va="center")
    ax.text(9.5, -1.85, "北墙轨槽\n%.1f m³\n（API 漏计）" % c2["trench_m3"], fontsize=9, color="white", ha="center",
            va="center", fontweight="bold")
    ax.set_xlim(5.6, 13.6)
    ax.set_ylim(-2.45, 0.15)
    ax.set_yticks([0.0, -0.5, -1.0, -1.5, -2.0])
    ax.set_xticks([])
    ax.tick_params(labelsize=8)
    ax.set_ylabel("标高 m", fontsize=9)
    _title(ax, "②", "水量与调蓄（矛盾 2 + 5）", "南北剖面示意（x 任意，y 6.6–10.7）· 竖向放大")
    # 右：水量与暴雨对比
    cats = ["API 水量", "含轨槽\n总水量", "30 年\n1 h 雨量", "镜池\n满容", "主池调蓄\n(到应急溢流)"]
    vals = [c2["api_total_m3"], c2["total_m3"], c5["storms"]["30"]["volume_60_m3"], c5["basin_full_m3"],
            c5["pool_storage_total_m3"]]
    cols = ["#93c5fd", WATER, "#64748b", "#0e7490", GREEN]
    bars = ax2.bar(range(len(vals)), vals, color=cols, width=0.62)
    for b_, v in zip(bars, vals):
        ax2.text(b_.get_x() + b_.get_width() / 2, v + 0.8, "%.2f" % v if v < 1 else "%.1f" % v, ha="center", fontsize=9,
                 fontweight="bold")
    ax2.set_xticks(range(len(vals)))
    ax2.set_xticklabels(cats, fontsize=8.5)
    ax2.set_ylabel("m³", fontsize=9)
    ax2.tick_params(axis="y", labelsize=8)
    ax2.set_ylim(0, max(vals) * 1.55)
    ax2.grid(axis="y", alpha=0.3, ls=":")
    ax2.text(0.02, 0.97, ("周转：API %.1f min → 含轨槽 %.1f min（全流量）\n旁路 %d m³/h 过滤：%.1f h/次，%.1f 次/天\n"
                          "补水 ≈ %.1f m³/d（%.1f%% 水量/天）\n镜池只占 30 年 1 h 雨量 %.1f%%")
             % (c2["turnover_api_min"], c2["turnover_full_min"], c2["filter_flow_m3h"], c2["turnover_side_h"],
                c2["turnover_side_per_d"], c2["makeup_m3_d"], c2["makeup_pct_v"], c5["storms"]["30"]["basin_share_pct"]),
             transform=ax2.transAxes, fontsize=8.6, va="top", bbox=dict(fc="white", ec="#cbd5e1", lw=0.6))


def panel_pump(ax, R):
    c3 = R["c3"]
    order = ["静扬程", "管道沿程+局部(API)", "毛发收集器", "砂缸", "UV", "阀门三通", "泵房管段"]
    cols = ["#334155", "#64748b", "#a3e635", "#f59e0b", "#a78bfa", "#94a3b8", "#cbd5e1"]
    api = {"静扬程": c3["static_m"], "管道沿程+局部(API)": c3["api_loss_m"]}
    main = {"静扬程": c3["static_m"], "管道沿程+局部(API)": c3["api_loss_m"],
            "毛发收集器": R["assumptions"]["strainer_loss_m"][0], "阀门三通": c3["stack_clean"]["阀门三通"]}
    stacks = [("API 原值\n216 m³/h", api, c3["api_kw"]),
              ("全流量过滤\n清洁滤料", c3["stack_clean"], c3["full_clean_kw"]),
              ("全流量过滤\n反冲洗前", c3["stack_dirty"], c3["full_dirty_kw"]),
              ("推荐：主循环泵\n(不过滤，+10%%)", main, c3["main_kw_single"]),
              ("推荐：旁路过滤泵\n%d m³/h 反冲洗前" % R["assumptions"]["filter_flow_m3h"],
               {"毛发收集器": R["assumptions"]["strainer_loss_m"][1], "砂缸": 5.0,
                "UV": R["assumptions"]["uv_loss_m"][1],
                "管道沿程+局部(API)": round(c3["side_dirty_m"] - R["assumptions"]["strainer_loss_m"][1] - 5.0
                                       - R["assumptions"]["uv_loss_m"][1], 2)}, c3["side_kw"])]
    for i, (lab, st, kw) in enumerate(stacks):
        base = 0.0
        for k, col in zip(order, cols):
            v = st.get(k, 0.0)
            if v <= 0:
                continue
            ax.bar(i, v, bottom=base, color=col, width=0.6, edgecolor="white", lw=0.6,
                   label=k if i == 2 else None)
            base += v
        ax.text(i, base + 0.2, "%.2f m\n%.2f kW 轴功率" % (base, kw), ha="center", fontsize=8.8, fontweight="bold",
                color=RED if kw > 1.5 else INK)
    ax.axhline(c3["api_head_m"], color=MUTED, lw=0.8, ls=":")
    ax.set_xticks(range(len(stacks)))
    ax.set_xticklabels([s[0] for s in stacks], fontsize=8.6)
    ax.set_ylabel("扬程 m", fontsize=9)
    ax.set_ylim(0, c3["full_dirty_m"] * 1.32)
    ax.tick_params(axis="y", labelsize=8)
    ax.grid(axis="y", alpha=0.3, ls=":")
    ax.legend(fontsize=8, loc="upper left", ncol=2, frameon=False)
    ax.text(0.99, 0.97, ("1.5 kW 只够 API 原值（未计过滤）\n全流量过滤需砂缸 %.1f m²，泵房内净仅 %.1f m² → 不可行\n"
                         "推荐：主循环与过滤分离\n主泵 216 m³/h × %.2f–%.2f m：单台 %.1f–%.1f kW 电机（一用一备）\n"
                         "或 3 × 1.5 kW 两用一备（各 108 m³/h，轴 %.2f–%.2f kW）\n"
                         "旁路过滤泵 %d m³/h：轴 %.2f kW → 1.1 kW 电机，Ø%.1f m 砂缸")
            % (c3["full_filter_area_m2"], c3["pump_room_inner_m2"], c3["main_head_m"], c3["main_head_dirty_m"],
               c3["main_motor_kw"][0], c3["main_motor_kw"][1], c3["half_kw_range"][0], c3["half_kw_range"][1],
               R["assumptions"]["filter_flow_m3h"], c3["side_kw"], R["c2"]["side_filter_d_m"]),
            transform=ax.transAxes, ha="right", va="top", fontsize=8.8, bbox=dict(fc="white", ec="#cbd5e1", lw=0.6))
    _title(ax, "③", "泵扬程复核（矛盾 3）", "效率：API η=%.2f；主泵 η=%.2f；小泵 η=%.2f（假设）"
           % (c3["api_eta"], R["assumptions"]["eta_main"], R["assumptions"]["eta_small"]))


def panel_service(ax, ax2, p, R):
    c4 = R["c4"]
    tr = ShowcaseTrackModel(p)
    _rect(ax, (0, p.pool_length_x, p.pool_south_y, p.rail_wall_y), fc="#bae6fd", ec=INK, lw=0.8)
    _rect(ax, (0, p.pool_length_x, c4["trench_south_y"], p.rail_wall_y), fc="#7dd3fc", ec="none")
    ax.axhline(p.pool_south_y, color=INK, lw=1.0)
    _rect(ax, (0, p.pool_length_x, p.pool_south_y - 2.0, p.pool_south_y), fc="#fde68a", ec="#94a3b8", lw=0.5)
    ax.text(12.3, 5.2, "一级台阶 -1.00（观众）", ha="center", fontsize=9, color=MUTED)
    for ps in tr.get_all_poses(0.0):
        if ps.phase == "upper_drift":
            _rect(ax, (ps.center.x - ps.size[0]/2, ps.center.x + ps.size[0]/2, ps.center.y - 0.22, ps.center.y + 0.22), fc=AMBER, ec="#451a03",
                  lw=0.5)
    from r10_graphics import zun_plan
    zun_plan(ax, p)
    b = c4["platform"]
    _rect(ax, b, fc="#a8a29e", ec=INK, lw=1.0, hatch="//")
    ax.text(0.5 * (b[0] + b[1]), 7.35, "西挑台\n(推荐)", ha="center", va="center", fontsize=8.5, fontweight="bold")
    ax.plot([b[0], b[1]], [b[3], b[3]], color=RED, lw=2.4)
    e = c4["platform_east"]
    _rect(ax, e, fc="none", ec=MUTED, lw=1.0, ls="--")
    ax.text(0.5 * (e[0] + e[1]), 7.35, "东挑台\n(备选)", ha="center", va="center", fontsize=8.5, color=MUTED)
    ax.plot([0, p.pool_length_x], [c4["nearshore_band_y"]] * 2, color=RED, lw=0.8, ls=":")
    ax.text(12.3, c4["nearshore_band_y"] + 0.12, "近岸 2.0 m 线（GB 51192 参照）", color=RED, fontsize=8, ha="center",
            va="bottom")
    ax.plot([0, p.pool_length_x], [c4["trench_south_y"]] * 2, color=WATER, lw=1.0, ls="--")
    ax.text(6.7, c4["trench_south_y"] - 0.25, "轨槽南沿 y=%.2f（槽深 %.2f）" % (c4["trench_south_y"], p.pool_trench_depth_m),
            fontsize=8.5, color=WATER, ha="center")
    for sx in c4["service_x"]:
        ax.plot([sx, sx], [p.pool_south_y, p.rail_wall_y], color=VIOLET, lw=0.8, ls=":")
    ax.text(c4["service_x"][1], p.rail_wall_y + 0.15, "检修位 x=%.2f" % c4["service_x"][1], ha="center", fontsize=8.5,
            color=VIOLET)
    ax.text(c4["service_x"][0], p.rail_wall_y + 0.15, "检修位 x=%.2f" % c4["service_x"][0], ha="center", fontsize=8.5,
            color=VIOLET)
    ax.set_xlim(-0.3, p.pool_length_x + 0.3)
    ax.set_ylim(4.5, p.rail_wall_y + 0.7)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    _title(ax, "④", "展柜检修挑台（矛盾 4）", "上：平面（池内 y 6.6–10.7）· 下：检修位剖面 · 红线 = 可拆栏杆")
    # 剖面
    floor = p.pool_bottom_z - p.pool_trench_depth_m
    ax2.add_patch(Polygon([(5.8, -1.0), (p.pool_south_y, -1.0), (p.pool_south_y, p.pool_bottom_z), (c4["trench_south_y"], p.pool_bottom_z),
                           (c4["trench_south_y"], floor), (p.rail_wall_y, floor), (p.rail_wall_y, 0.0), (11.0, 0.0),
                           (11.0, -2.4), (5.8, -2.4)], closed=True, fc="#e5e7eb", ec=INK, lw=0.9))
    _rect(ax2, (p.pool_south_y, c4["trench_south_y"], p.pool_bottom_z, p.pool_water_z), fc="#7dd3fc", ec="none")
    _rect(ax2, (c4["trench_south_y"], p.rail_wall_y, floor, p.pool_water_z), fc="#38bdf8", ec="none")
    _rect(ax2, (p.pool_south_y, c4["platform"][3], p.pool_bottom_z, c4["platform_deck_z"]), fc="#a8a29e", ec=INK, lw=0.9,
          hatch="//")
    ax2.plot([c4["platform"][3]] * 2, [c4["platform_deck_z"], c4["platform_deck_z"] + 1.05], color=RED, lw=2.2)
    ax2.text(c4["platform"][3] - 0.05, c4["platform_deck_z"] + 1.1, "可拆栏杆 1.05", color=RED, fontsize=8, ha="right")
    zc = c4["service_case_bottom_z"] + 0.5 * tr.case_size("L")[2]
    _rect(ax2, (c4["case_face_y"], c4["case_face_y"] + p.showcase_depth_y, zc - 0.5 * tr.case_size("L")[2],
                zc + 0.5 * tr.case_size("L")[2]), fc=AMBER, ec="#451a03", lw=0.6)
    ax2.plot([c4["case_face_y"] + p.showcase_depth_y, p.rail_wall_y], [zc, zc], color="#57534e", lw=1.6)
    lower = c4["lower_case_top_z"] - tr.case_size("L")[2]
    _rect(ax2, (c4["case_face_y"], c4["case_face_y"] + p.showcase_depth_y, lower, c4["lower_case_top_z"]), fc="#a8a29e",
          ec="#44403c", lw=0.6)
    ax2.annotate("", (c4["case_face_y"], c4["platform_deck_z"] + 0.3), (c4["platform"][3], c4["platform_deck_z"] + 0.3),
                 arrowprops=dict(arrowstyle="<->", color=INK, lw=0.9))
    ax2.text(0.5 * (c4["case_face_y"] + c4["platform"][3]), c4["platform_deck_z"] + 0.37, "%.2f m" % c4["platform_to_case_m"],
             ha="center", fontsize=8.5)
    ax2.text(5.9, -0.2, "挑台面 -1.00 = 一级台阶\n柜底 %.2f，高差 %.0f mm\nL 柜 %.0f kg，机械移载"
             % (c4["service_case_bottom_z"], c4["slide_step_m"] * 1000, c4["case_kg"]), fontsize=8.3, va="top")
    ax2.text(9.55, -1.95, "下轨柜顶 %.2f\n可潜余量 +%.2f m\n（挑台在槽外，不变）" % (c4["lower_case_top_z"], c4["check_margin_m"]),
             fontsize=8.3, color="white", ha="center", va="center")
    ax2.axhline(p.pool_water_z, color=WATER, lw=0.8, ls="--")
    ax2.set_xlim(5.8, 11.0)
    ax2.set_ylim(-2.55, 0.3)
    ax2.set_aspect("equal")
    ax2.set_xticks([])
    ax2.tick_params(axis="y", labelsize=7.5)


def main():
    p = recommended()
    R = compute()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    fig = plt.figure(figsize=(22, 15.5), facecolor="#f8fafc")
    fig.suptitle("流觞曲水 V2 · 5 条设计矛盾的解决选项（方案参数不变，均为待选补充）", x=0.03, ha="left", fontsize=20,
                 fontweight="bold", color=INK)
    gs = fig.add_gridspec(2, 2, left=0.04, right=0.985, top=0.9, bottom=0.05, hspace=0.32, wspace=0.12)
    panel_entrance(fig.add_subplot(gs[0, 0]), p, R)
    sub = gs[0, 1].subgridspec(1, 2, width_ratios=[1.25, 1.0], wspace=0.28)
    panel_water(fig.add_subplot(sub[0, 0]), fig.add_subplot(sub[0, 1]), p, R)
    panel_pump(fig.add_subplot(gs[1, 0]), R)
    sub = gs[1, 1].subgridspec(2, 1, height_ratios=[1.0, 1.05], hspace=0.12)
    panel_service(fig.add_subplot(sub[0, 0]), fig.add_subplot(sub[1, 0]), p, R)
    fig.text(0.03, 0.012, "数据：conflict_analysis.py → conflict_metrics.json（liushang_core V2-A 派生；假设项见 CONFLICTS_AND_OPTIONS_V2.md §0）"
             "。账本 {sum:.2f} m²、误差 {error:g}、净站立 {net_viewing:.2f} m²、评分 {score:.2f} 均未改变。".format(**R["ledger_unchanged"]),
             fontsize=9.5, color=MUTED)
    fig.savefig(OUT, dpi=170, facecolor=fig.get_facecolor())
    print("wrote", OUT)


if __name__ == "__main__":
    main()
