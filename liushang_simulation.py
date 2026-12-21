"""
liushang_simulation.py - 同济 C 楼南侧下沉广场第二版「流觞曲水」参数化出图与对比分析引擎

生成两套 200 DPI 高清分析图纸（直接服务 A1 展板）：
1. v2_masterplan_and_sections.png:
   - 面板 1: 八分区互不重叠平面图 + ①-⑤ 曲水回路 + 循环展柜 + 阅读台/亭簇/东移石桥
   - 面板 2: 沿环展开水力学与展柜循环纵剖图 (①→②→③→④→⑤→①)
   - 面板 3: 控制性大剖面 A-A (南北向 X=12.3m) 与剖面 B-B (东西跌水与石桥 Y=8.55m)
   - 面板 4: 四方案「比较—修改」多目标评价矩阵 (V2-A / V2-B / V2-C / V2-0)
2. v2_ledger_and_kinematics.png:
   - 左面板: 426.72 m2 严格互斥面积账本与双时段行为承载力对比
   - 右面板: 双独立驱动速度比参数曲线 (展柜速度 v vs 阅读停留时长 & 舒适度得分)
"""

import os
import sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon as MplPolygon, Rectangle as MplRect, FancyArrowPatch
import matplotlib.gridspec as gridspec
import numpy as np

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import display_boards
import r10_graphics as r10
from r9_details import profile, north_projection
import math
from liushang_core import (
    SECTION_AA_X,
    DualPeriodEvaluator,
    GroundElementsModel,
    ShowcaseTrackModel,
    SiteGeometryBuilder,
    SiteParameters,
    WaterLoopModel,
    build_default_comparison_schemes,
)

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Arial Unicode MS", "Noto Sans CJK SC", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


def run_v2_simulation(output_dir: str = _HERE):
    schemes = build_default_comparison_schemes()
    evaluations = []
    for name, params in schemes:
        ev = DualPeriodEvaluator(params).evaluate_all(name)
        evaluations.append((name, params, ev))
        print(f"[{name}] score={ev['composite_score']} | ledger_err={ev['ledger']['ledger_error_m2']} "
              f"| vis={ev['hydraulics']['visible_ratio_pct']}% | dwell={ev['kinematics']['reading_dwell_sec']}s "
              f"| bridge_ok={ev['elements']['bridge_conflict_free']} | subm_ok={ev['kinematics']['submergence_feasible']}")

    _, rec_params, rec_eval = evaluations[0]
    site = SiteGeometryBuilder(rec_params)
    water = WaterLoopModel(rec_params, site)
    track = ShowcaseTrackModel(rec_params)
    ground = GroundElementsModel(rec_params)

    # =========================================================================
    # 图一: 4 面板综合平面 / 展开回路 / 双剖面 / 四方案对比
    # =========================================================================
    fig = plt.figure(figsize=(18, 12.5), dpi=200)
    fig.patch.set_facecolor("#f8fafc")
    outer = gridspec.GridSpec(2, 2, figure=fig, hspace=0.28, wspace=0.20)

    # ---------------- 面板 1: 八分区平面与地面要素 ----------------
    ax1 = fig.add_subplot(outer[0, 0])
    ax1.set_facecolor("#ffffff")
    ax1.set_title("1. V2-A「流觞曲水」八分区平面与要素布局 (33.6×12.7m = 426.72 m²)", fontsize=11.5, fontweight="bold", pad=8)

    zone_colors = {
        "pool": ("#bae6fd", "#0284c7", "水池展示区 (100.86m²)"),
        "tier3_channel": ("#7dd3fc", "#0369a1", "三级台阶=曲水明渠 (78.68m²)"),
        "tier2_view": ("#fef3c7", "#d97706", "二级观赏区-站 (71.48m²)"),
        "tier1_view": ("#fde68a", "#b45309", "一级观赏区-站 (64.28m²)"),
        "colonnade": ("#e2e8f0", "#475569", "北侧檐廊通行带 (67.20m²)"),
        "south_edge": ("#f1f5f9", "#94a3b8", "南/东边缘排水带 (26.22m²)"),
        "east_edge": ("#f1f5f9", "#94a3b8", None),
        "sw_corner": ("#ede9fe", "#7c3aed", "西南亭簇与泵房 (18.00m²)"),
    }
    for zone in site.build_zones():
        fc, ec, lbl = zone_colors[zone.key]
        poly = MplPolygon(zone.vertices_xy, closed=True, facecolor=fc, edgecolor=ec, linewidth=1.2, alpha=0.82, label=lbl)
        ax1.add_patch(poly)

    # E3..E0 折线标注
    for ename, pts in site.get_step_polylines().items():
        xs = [pt[0] for pt in pts]
        ys = [pt[1] for pt in pts]
        ax1.plot(xs, ys, color="#0f172a", linewidth=1.0, alpha=0.55)
        ax1.text(xs[0] + (0.85 if ename == "E0" else 0.15), ys[0] + (-0.45 if ename == "E0" else 0.15), ename, fontsize=7.5, color="#0f172a", fontweight="bold")

    # 檐廊 14 根柱
    for i in range(rec_params.colonnade_columns):
        cx = min(rec_params.site_length_x - 0.45, i * rec_params.column_spacing)
        ax1.add_patch(MplRect((cx, rec_params.colonnade_face_y), 0.42, 0.42, facecolor="#1e293b", zorder=5))

    r10.banks(ax1, rec_params)
    for wx in site.get_weir_x_positions():
        ax1.add_patch(MplRect((wx, 7.55), 2.8, 2., fc="#8ccdde", zorder=4))
    # 三道堰位置
    for idx, wx in enumerate(site.get_weir_x_positions()):
        ax1.plot([wx, wx], [7.55, 9.55], color="#0284c7", linewidth=2.6, zorder=6)
        ax1.text(wx+.73, 7.73, f"堰{idx+1}", fontsize=6.8, color="#155368", ha="center", weight="bold", zorder=8)

    if rec_params.ne_basin_enabled:
        basin = ground.build_ne_mirror_basin()
        ax1.add_patch(MplRect((basin.xmin, basin.ymin), basin.xmax - basin.xmin,
                              basin.ymax - basin.ymin, facecolor="#cffafe", edgecolor="#0891b2",
                              linewidth=0.8, zorder=6))
        ax1.text((basin.xmin + basin.xmax) / 2.0, (basin.ymin + basin.ymax) / 2.0,
                 "东北镜池", fontsize=7, color="#0e7490", ha="center", va="center", zorder=10)

    # 曲水 ①-⑤ 流向与隐藏暗道
    wps = water.get_waypoints()
    vis_order = ["P1", "P2", "P3", "P4", "P5"]
    path = water.plan_axis()
    for a, b in zip(path[-4:], path[-3:]):
        ax1.add_patch(FancyArrowPatch((a.x, a.y), (b.x, b.y), arrowstyle="-|>", mutation_scale=11,
                                      color="#0369a1", linewidth=1.5, zorder=6))
    ret_poly = water.get_hidden_return_polyline()
    ax1.plot([pt.x for pt in ret_poly], [pt.y for pt in ret_poly],
             color="#6b21a8", linewidth=1.6, linestyle="--", zorder=6, label="⑤→① 隐藏暗道与泵")

    for idx, k in enumerate(vis_order, start=1):
        pt = wps[k]
        ax1.plot(pt.x, pt.y, "o", color="#dc2626", markersize=6.5, markeredgecolor="white", zorder=9)
        dx, dy = (-0.5, 0.35) if idx in (1, 3, 5) else (0.35, 0.35)
        ax1.text(pt.x + dx, pt.y + dy, f"({idx})", fontsize=8.5, color="#b91c1c", fontweight="bold", zorder=10)

    # 循环展柜运行轴线 (y=8.65) 与 地上/水下展柜
    ax1.plot([1.0, 23.6], [track.showcase_y, track.showcase_y], color="#d97706", linewidth=1.4, linestyle="-.", zorder=7, label="循环展柜轴线 (y=8.65)")
    r10.case_plan(ax1, rec_params, z=8)
    r10.zun_plan(ax1, rec_params)

    # 地面要素：阅读台、亭簇、石桥、西楼梯
    for b in ground.build_boards():
        ax1.add_patch(MplRect((b.xmin, b.ymin), b.xmax - b.xmin, b.ymax - b.ymin, facecolor="#15803d", edgecolor="#052e16", linewidth=1.0, zorder=9))
    ax1.text(16.65, 2.97, "南臂阅读台 ×2", fontsize=7.5, color="#166534", ha="center", weight="bold")
    ax1.text(29.0, 4.58, "阅读台", fontsize=7.0, color="#166534", ha="right", va="center", weight="bold", rotation=90)

    lift = ground.build_west_lift()
    ax1.add_patch(MplRect((lift.xmin, lift.ymin), lift.xmax-lift.xmin, lift.ymax-lift.ymin,
                          facecolor="#a7e1de", edgecolor="#176666", zorder=9, label="三站升降平台"))
    for bd in display_boards.boards(rec_params):
        ax1.add_patch(MplPolygon(bd.footprint(), facecolor="#9a522c", zorder=10, label=bd.label))

    for pv in ground.build_pavilions():
        ax1.add_patch(MplRect((pv.xmin, pv.ymin), pv.xmax - pv.xmin, pv.ymax - pv.ymin, facecolor="#a78bfa", edgecolor="#4c1d95", linewidth=1.0, alpha=0.8, zorder=8))
    ax1.text(2.42, 2.06, "亭下泵房", fontsize=6.9, color="#3b0764", ha="center", va="center",
             weight="bold", zorder=10, bbox=dict(fc="white", alpha=.85, ec="none", pad=1.4))

    # 北墙轨槽投影线 (y 8.28~10.70, 槽底 track.trench_floor_z，R11 为 -2.76m)
    ax1.add_patch(MplRect((0.0, track.trench_south_y), rec_params.pool_length_x, rec_params.colonnade_face_y - track.trench_south_y,
                          facecolor="none", edgecolor="#0369a1", linestyle=":", linewidth=1.0, zorder=5))

    # 西侧南北直跑楼梯（取代原双跑坡道；顶平台 + 逐级踏步，严禁越过 y=6.60 水池边线）
    _wsd = ground.west_stair_design()
    for idx_r, rseg in enumerate([ground.build_west_stair_segments()[0]] + ground.build_west_stair_steps()):
        ax1.add_patch(MplRect((rseg.xmin, rseg.ymin), rseg.xmax - rseg.xmin, rseg.ymax - rseg.ymin,
                              facecolor="#14b8a6", edgecolor="#0f766e", linewidth=0.9, alpha=0.78, zorder=8,
                              label="西侧南北直跑楼梯 %d 级 (不压水池)" % _wsd["risers"] if idx_r == 0 else None))
    ax1.text(_wsd["x1"] + 0.2, 0.5 * (_wsd["flight_y0"] + _wsd["flight_y1"]), "西楼梯%d级" % _wsd["risers"],
             fontsize=6.8, color="#115e59", ha="left", va="center", fontweight="bold", zorder=9)

    # 东西向东入口石桥及其西端 6 级踏步
    br = ground.build_east_bridge()
    ax1.add_patch(MplRect((br.xmin, br.ymin), br.xmax - br.xmin, br.ymax - br.ymin,
                          facecolor="#ef4444", edgecolor="#7f1d1d", linewidth=1.2, alpha=0.88, zorder=9,
                          label=f"东石桥(东西跨, y={rec_params.bridge_center_y}, 错距{rec_eval['elements']['bridge_emergence_clearance_m']}m)"))
    for st in ground.build_east_bridge_stairs():
        ax1.add_patch(MplRect((st.xmin, st.ymin), st.xmax - st.xmin, st.ymax - st.ymin,
                              facecolor="#fca5a5", edgecolor="#7f1d1d", linewidth=0.6, alpha=0.9, zorder=8))
    ax1.text(br.xmin - 5.1, br.ymin-.46, "西端 6 级踏步 →", fontsize=6.8, color="#991b1b",
             ha="center", va="center", weight="bold", zorder=11,
             bbox=dict(fc="#fff5cb", alpha=.88, ec="none", pad=1.2))

    # R10b · 与详细模型和 Web 共用一级台阶 V4，指向三跌。
    from detailed_3d_model import V4_VIEW
    from liushang_core import STONE_BRIDGE
    _, eye, aim, _ = V4_VIEW
    tip = tuple(a + .24*(b-a) for a, b in zip(eye[:2], aim[:2]))
    ax1.annotate("", tip, eye[:2], arrowprops=dict(arrowstyle="-|>", lw=1.4, color="#234151"), zorder=13)
    ax1.text(eye[0]-.08, eye[1]-.1, "V4  一级看三跌", fontsize=7, color="#234151",
             ha="right", va="center", weight="bold", zorder=13)
    ax1.text(.5*(br.xmin+br.xmax), .5*(br.ymin+br.ymax), f"石栏 {STONE_BRIDGE['rail_h_m']:.2f}",
             fontsize=7.2, weight="bold", color="white", ha="center", va="center", zorder=12)

    ax1.set_xlim(-0.8, rec_params.site_length_x + 0.8)
    ax1.set_ylim(-0.6, rec_params.site_depth_y + 4.3)
    ax1.set_aspect("equal")
    ax1.set_xlabel("东西向 X (m) [西 -> 东]", fontsize=9.5)
    ax1.set_ylabel("南北向 Y (m) [南 -> 北]", fontsize=9.5)
    ax1.legend(loc="upper left", bbox_to_anchor=(0.0, 1.00), fontsize=6.8, ncol=3, framealpha=0.96)
    ax1.grid(True, linestyle=":", alpha=0.35)

    # ---------------- 面板 2: 展开环路水力学 + XZ展柜轨道 ----------------
    ax2 = fig.add_subplot(outer[0, 1])
    ax2.set_facecolor("#ffffff")
    ax2.set_title("2. 沿环展开水线与 XZ 竖向循环展柜侧立面 (①→⑤→①)", fontsize=11.5, fontweight="bold", pad=8)

    hyd = rec_eval["hydraulics"]
    s1 = hyd["seg_12_south_m"]
    s2 = s1 + hyd["seg_23_east_m"]
    s3 = s2 + hyd["seg_34_cascade_m"]
    s4 = s3 + hyd["seg_45_pool_m"]
    s5 = s4 + hyd["hidden_length_m"]

    w_s = [0.0, s1, s2, s2 + 2.8, s2 + 2.8, s2 + 5.6, s2 + 5.6, s3, s3, s4]
    w_z = [hyd["banks"]["head_z"], 0.0, 0.0, 0.0, -0.50, -0.50, -1.00, -1.00, -1.35, -1.35]
    ax2.plot(w_s, w_z, color="#0284c7", linewidth=2.6, label=f"可见曲水 {hyd['visible_length_m']}m ({hyd['visible_ratio_pct']}%)")
    ax2.fill_between(w_s, [z - 0.15 for z in w_z], w_z, color="#bae6fd", alpha=0.65)
    pipe_s = np.cumsum([s4] + [a.distance_to(b) for a, b in zip(ret_poly, ret_poly[1:])])
    ax2.plot(pipe_s, [q.z for q in ret_poly], color="#7c3aed", linewidth=2.0, linestyle="--",
             label=f"暗道与抬水 {hyd['hidden_length_m']}m (扬程 {hyd['total_head_m']}m, {hyd['pump_power_kw']}kW)")

    # 叠合 XZ 竖向循环展柜跑道 (沿 ④→⑤ 段映射到展开坐标 s3..s4)
    case_pts = track.get_case_polyline(arc_segments=14)
    rail_pts = track.get_track_polyline(arc_segments=14)
    # 跑道 x 映射到 s3 + (24.6 - x)
    ax2.plot([s3 + (rec_params.pool_length_x - pt.x) for pt in case_pts], [pt.z for pt in case_pts],
             color="#b45309", linewidth=2.0, label="展柜中心环路 (上程东→西, 下程水下回程)")
    ax2.plot([s3 + (rec_params.pool_length_x - pt.x) for pt in rail_pts], [pt.z for pt in rail_pts],
             color="#475569", linewidth=1.4,
             label=f"水下导轨 (低 {track.bracket_drop_m:.2f}m, 顶 {track.rail_hardware_top_z:+.2f})")
    for pose in track.get_all_poses(0.0):
        showcase_width, _, showcase_height = pose.size
        mx = s3 + (rec_params.pool_length_x - pose.center.x)
        mz = pose.center.z
        col_box = "#f59e0b" if pose.is_visible else "#78716c"
        ax2.add_patch(MplRect((mx - showcase_width / 2.0, mz - showcase_height / 2.0), showcase_width, showcase_height, facecolor=col_box, edgecolor="#451a03", alpha=0.85, zorder=6))

    # 关键区段与水位修饰注释
    ax2.axvspan(s4, s5, color="#ede9fe", alpha=0.45, label="西南遮挡亭簇覆盖区（观众不可见）")
    for sx, lbl in [(0.0, "(1)渠首"), (s1, "(2)东南角"), (s2, "(3)跌水始"), (s3, "(4)入池"), (s4, "(5)入暗道"), (s5, "(1)闭环")]:
        ax2.axvline(sx, color="#cbd5e1", linestyle=":", linewidth=0.9)
        ax2.text(sx, 0.42, lbl, fontsize=7.8, ha="center", color="#334155", fontweight="bold")
    ax2.axhline(track.trench_floor_z, color="#dc2626", linestyle=":", linewidth=1.1,
                label=f"V2-A 北墙轨槽槽底 ({track.trench_floor_z:.2f}m)")

    ax2.set_xlim(-2.2, s5 + 4.8)
    ax2.set_ylim(min(-2.90, min(q.z for q in ret_poly) - 0.25), 0.85)
    ax2.set_xlabel("沿水流回路展开里程 S (m)", fontsize=9.5)
    ax2.set_ylabel("相对标高 Z (m)", fontsize=9.5)
    ax2.legend(loc="lower left", fontsize=7.2, ncol=2, framealpha=0.92)
    ax2.grid(True, linestyle=":", alpha=0.35)

    # ---------------- 面板 3: 双控制性大剖面 (A-A 南北 + B-B 东西跌水石桥) ----------------
    inner_sec = gridspec.GridSpecFromSubplotSpec(2, 1, subplot_spec=outer[1, 0], hspace=0.40)

    ax3a = fig.add_subplot(inner_sec[0, 0])
    ax3a.set_facecolor("#ffffff")
    ax3a.set_title("3A. A-A 南北剖面（X=12.30 m）    曲岸、阅读台、主展柜与 L 柜投影", fontsize=10.5, weight="bold", pad=6)
    ty0 = track.trench_south_y
    sec_y = [-.4, .48, .48, .6, .6, 2.6, 2.6, 2.72, 2.72, 4.6, 4.6, 6.6, 6.6, ty0, ty0, 10.7, 10.7, 12.7, 12.7]
    tz = track.trench_floor_z
    sec_z = [0., 0., .05, .05, -.15, -.15, .05, .05, -.50, -.50, -1., -1., -1.50, -1.50, tz, tz, 0., 0., 3.60]
    ax3a.plot(sec_y, sec_z, color="#1e293b", linewidth=2.0)
    ax3a.fill_between([0.6, 2.6], [-0.15, -0.15], [0.0, 0.0], color="#7dd3fc", alpha=0.85, label="曲水明渠 (0.00m)")
    ax3a.fill_between([6.6, ty0], [-1.50, -1.50], [-1.35, -1.35], color="#bae6fd", alpha=0.75, label=f"水池浅水区 (-1.50m) / 北墙轨槽 ({tz:.2f}m)")
    ax3a.fill_between([ty0, 10.7], [tz, tz], [-1.35, -1.35], color="#93c5fd", alpha=0.85)
    from channel_banks import sections
    station = np.array(list(sections(rec_params, rec_params.channel_width_b)))
    for lo, hi in ((.6, np.interp(SECTION_AA_X, station[:, 0], station[:, 1])),
                   (np.interp(SECTION_AA_X, station[:, 0], station[:, 2]), 2.6)):
        if hi-lo > .001:
            ax3a.add_patch(MplRect((lo, -.15), hi-lo, .20, fc="#958973", ec="#534d42", lw=.5))
    # 阅读台剖面
    south_board = next(board for board in ground.build_boards() if board.facing == "N")
    for loop in r10.south_lectern_cut(south_board, SECTION_AA_X):
        ax3a.add_patch(MplPolygon(loop, closed=True, facecolor="#15803d", edgecolor="#052e16"))
    ax3a.text(2.95, -1.75, f"阅读台高点 +{south_board.zmax:.3f}m", fontsize=7.0, color="#166534", ha="left")
    r10.zun_section(ax3a, rec_params.zun_y, rec_params.pool_bottom_z)
    from zun_display import levels as main_levels
    z_ex = main_levels(rec_params)["exhibit_centre"]
    ax3a.plot([0.0, rec_params.zun_y], [1.60, z_ex], color="#16a34a", linestyle="--", linewidth=1.3, zorder=8)
    ax3a.text(4.5, 0.62, "南路看主展 · 俯角 %.1f°" % math.degrees(math.atan2(1.60 - z_ex, rec_params.zun_y)),
              fontsize=7.5, color="#15803d", ha="center", rotation=-13)
    showcase_width, showcase_depth, showcase_height = track.case_size("L")
    # 檐廊顶板 + 悬臂与上下双轨展柜
    ax3a.plot([10.7, 12.7], [3.60, 3.60], color="#1e293b", linewidth=2.6)
    yc = track.showcase_y
    for zc_case, col, ls, lbl in ((track.z_center + track.turn_radius_m, "#b45309", "-",
                                   f"316L L 型支架 (臂长 {rec_params.arm_length_m:.2f}m, 下沉 {track.bracket_drop_m:.2f}m)"),
                                  (track.z_center - track.turn_radius_m, "#78716c", "--", None)):
        zr = zc_case - track.bracket_drop_m
        ax3a.plot([10.7, yc, yc], [zr, zr, zc_case - showcase_height / 2.0], color=col, linewidth=1.8,
                  linestyle=ls, label=lbl)
    ax3a.add_patch(MplRect((yc - showcase_depth / 2.0, rec_params.pool_water_z + rec_params.height_up_m - showcase_height / 2.0), showcase_depth, showcase_height, facecolor="#f59e0b", edgecolor="#451a03"))
    ax3a.add_patch(MplRect((yc - showcase_depth / 2.0, rec_params.pool_water_z - rec_params.depth_down_m - showcase_height / 2.0), showcase_depth, showcase_height, facecolor="#a8a29e", edgecolor="#44403c", alpha=0.8))
    ax3a.text(3.94, -0.33, "二级(-0.50)", fontsize=6.9, ha="center")
    ax3a.text(5.6, -0.85, "一级(-1.00)", fontsize=7.2, ha="center")
    ax3a.text(11.7, 0.22, "檐廊(0.00)", fontsize=7.2, ha="center")
    ax3a.set_xlim(-0.4, 13.1)
    ax3a.set_ylim(min(-2.45, tz - 0.25), 3.95)
    ax3a.set_xlabel("南北向 Y (m)", fontsize=8.5)
    ax3a.set_ylabel("Z (m)", fontsize=8.5)
    ax3a.legend(loc="upper left", fontsize=6.8, ncol=3)
    ax3a.grid(True, linestyle=":", alpha=0.35)

    ax3b = fig.add_subplot(inner_sec[1, 0])
    ax3b.set_facecolor("#ffffff")
    ax3b.set_title("3B. 控制剖面 B-B：东西向 (Y=8.55m 跌水，叠加 y=6.70 浅石拱投影)", fontsize=10.2, fontweight="bold", pad=6)
    cas_x = [19.5, 24.6, 24.6, 27.4, 27.4, 30.2, 30.2, 33.0, 33.0, 33.6]
    cas_z = [-1.50, -1.50, -1.15, -1.15, -0.65, -0.65, -0.15, -0.15, 0.00, 0.00]
    ax3b.plot(cas_x, cas_z, color="#1e293b", linewidth=2.0)
    ax3b.fill_between([19.5, 24.6], [-1.50, -1.50], [-1.35, -1.35], color="#bae6fd", alpha=0.8)
    for idx, jet in enumerate(rec_eval["hydraulics"]["nappes"]):
        level = -idx*rec_params.total_drop_m/3
        ax3b.plot([jet["lip_x"], 33.-idx*rec_params.step_width_east], [level]*2, c="#0284c7", lw=1.8)
        u = np.linspace(0, 1, 25)
        ax3b.plot(jet["lip_x"]-u*jet["throw_m"], jet["lip_top_z"]+u*u*(jet["tail_z"]-jet["lip_top_z"]),
                  color="#0284c7", linewidth=1.6)
    # 投影显示南侧 (y=6.70) 东西向跨桥及西端 6 级踏步
    br = ground.build_east_bridge()
    for i, part in enumerate(north_projection(rec_params)):
        ax3b.add_patch(MplPolygon(profile(part), facecolor="#efb395", edgecolor="#7f1d1d", lw=.5,
                                  label="浅石拱投影 · 净空见节点 3" if not i else None))
    em_x = rec_eval["kinematics"]["emergence_x_m"]
    ax3b.add_patch(MplRect((em_x - showcase_width / 2.0, track.z_center - showcase_height / 2.0), showcase_width, showcase_height, facecolor="#f59e0b", edgecolor="#451a03", alpha=0.9, label=f"展柜浮出端 (x={em_x}m)"))
    ax3b.annotate("", xy=(br.xmin, 0.28), xytext=(em_x, 0.28), arrowprops=dict(arrowstyle="<->", color="#16a34a", lw=1.6))
    ax3b.text(0.5 * (br.xmin + em_x), 0.35, f"水平错距 {rec_eval['elements']['bridge_emergence_clearance_m']}m", fontsize=7.8, color="#15803d", ha="center", fontweight="bold")
    for idx, wx in enumerate(site.get_weir_x_positions()):
        ax3b.text(wx + 0.15, -0.15 - idx * 0.45, f"堰{idx+1}", fontsize=7.2, color="#0369a1", fontweight="bold")
    ax3b.set_xlim(19.5, 34.65)
    ax3b.set_ylim(-1.75, 1.98)
    ax3b.set_xlabel("东西向 X (m)", fontsize=8.5)
    ax3b.set_ylabel("Z (m)", fontsize=8.5)
    ax3b.legend(loc="upper left", fontsize=6.8)
    ax3b.grid(True, linestyle=":", alpha=0.35)

    # ---------------- 面板 4: 四方案「比较—修改」多目标评价 ----------------
    ax4 = fig.add_subplot(outer[1, 1])
    ax4.set_facecolor("#ffffff")
    ax4.set_title("4. 第二版四方案「比较—修改」数据驱动评价矩阵", fontsize=11.5, fontweight="bold", pad=8)

    metrics = ["可见水线(%)", "阅读舒适", "水流平稳", "容量(人/4)", "规格盒校核", "综合评分"]
    scheme_colors = ["#2563eb", "#059669", "#d97706", "#dc2626"]
    x_idx = np.arange(len(metrics))
    bar_w = 0.19

    for idx, (sname, _, ev) in enumerate(evaluations):
        vals = [
            ev["hydraulics"]["visible_ratio_pct"],
            ev["dual_period"]["reading_comfort_score"],
            ev["dual_period"]["flow_calm_score"],
            ev["ledger"]["standing_capacity_normal_05"] / 4.0,
            100.0 if (ev["elements"]["bridge_conflict_free"] and ev["kinematics"]["submergence_feasible"]) else 25.0,
            ev["composite_score"],
        ]
        bars = ax4.bar(x_idx + (idx - 1.5) * bar_w, vals, bar_w, label=sname, color=scheme_colors[idx], alpha=0.88, edgecolor="#1e293b", linewidth=0.7)
        for bar in bars:
            h = bar.get_height()
            ax4.annotate(f"{h:.1f}", xy=(bar.get_x() + bar.get_width() / 2.0, h),
                         xytext=(0, 4), textcoords="offset points", ha="center", va="bottom", fontsize=6.0, rotation=90, fontweight="bold")

    ax4.set_xticks(x_idx)
    ax4.set_xticklabels(metrics, fontsize=8.8, fontweight="bold")
    ax4.set_ylim(0, 128)
    ax4.set_ylabel("量化得分 / 指标值 (0-100 尺度)", fontsize=9.5)
    ax4.legend(loc="upper right", fontsize=7.6, ncol=2)
    ax4.grid(True, linestyle=":", alpha=0.35)

    print(f"[Aesthetic] south_sightline_clear={rec_eval['elements']['south_sightline_clear']} "
          f"| clearance={rec_eval['elements']['south_sightline_clearance_m']:.4f}m "
          f"| ne_basin={rec_eval['ledger']['ne_basin_area_m2']:.2f}m2 "
          f"| net_viewing={rec_eval['ledger']['net_walkable_viewing_m2']:.2f}m2 "
          f"| net_capacity={rec_eval['ledger']['net_standing_capacity_05']}")
    out1 = os.path.join(output_dir, "v2_masterplan_and_sections.png")
    fig.savefig(out1, dpi=200, bbox_inches="tight")
    plt.close(fig)

    # =========================================================================
    # 图二: 互斥空间面积账本 + 速度比参数敏感性曲线
    # =========================================================================
    fig2, (bx1, bx2) = plt.subplots(1, 2, figsize=(15.5, 6.2), dpi=200)
    fig2.patch.set_facecolor("#f8fafc")

    # 左图: 426.72 m2 严格互斥面积账本
    bx1.set_facecolor("#ffffff")
    bx1.set_title("1. V2-A 严格互斥空间面积账本 (总计 426.72 m², 误差 0.00 m²)", fontsize=11.5, fontweight="bold", pad=10)
    led = rec_eval["ledger"]
    labels = ["水池展示区", "三级渠区(含石矶)", "二级观赏(站)", "一级观赏(站)", "北侧檐廊通行", "南边缘带", "西南亭簇泵房", "东边缘带"]
    areas = [
        led["pool_area_m2"],
        led["tier3_total_m2"],
        led["tier2_view_m2"],
        led["tier1_view_m2"],
        led["colonnade_circulation_m2"],
        led["south_edge_m2"],
        led["sw_corner_m2"],
        led["east_edge_m2"],
    ]
    bar_cols = ["#0284c7", "#38bdf8", "#f59e0b", "#fbbf24", "#64748b", "#94a3b8", "#8b5cf6", "#cbd5e1"]
    y_pos = np.arange(len(labels))
    hbars = bx1.barh(y_pos, areas, color=bar_cols, edgecolor="#1e293b", linewidth=0.8, alpha=0.9)
    for bar, area in zip(hbars, areas):
        bx1.text(area + 1.5, bar.get_y() + bar.get_height() / 2.0,
                 f"{area:.2f} m² ({area / 426.72 * 100:.1f}%)", va="center", fontsize=8.5, fontweight="bold", color="#0f172a")
    bx1.set_yticks(y_pos)
    bx1.set_yticklabels(labels, fontsize=9, fontweight="bold")
    bx1.invert_yaxis()
    bx1.set_xlim(0, 145)
    bx1.set_xlabel("基础分区面积 (m²) —— 八区互不重叠", fontsize=9.5)
    bx1.text(0.0, -0.22,
             f"观赏总面积 {led['total_viewing_area_m2']:.2f} m² → 净站立 {led['net_walkable_viewing_m2']:.2f} m² / {led['net_standing_capacity_05']} 人\n"
             f"扣除 m²：楼梯 {led['west_stair_occupied_viewing_m2']:.2f} / 升降 {led['west_lift_occupied_viewing_m2']:.2f} / 台 {led['lectern_occupied_viewing_m2']:.2f} / 踏步 {led['bridge_stair_occupied_m2']:.2f} / 镜池 {led['ne_basin_occupied_viewing_m2']:.2f} m²\n"
             f"三级渠区含水面 {led['channel_water_area_m2']:.2f} m² + 石矶 8.61 m²，镜池跨区，不另计。",
             transform=bx1.transAxes, fontsize=8.0, va="top", linespacing=1.6, color="#334155")
    bx1.grid(True, axis="x", linestyle=":", alpha=0.4)

    # 右图: 展柜线速度 v vs 阅读停留时长 & 速度比敏感性
    bx2.set_facecolor("#ffffff")
    bx2.set_title("2. 双独立驱动速度比参数优化曲线 (展柜速度 v vs 阅读停留时长)", fontsize=11.5, fontweight="bold", pad=10)
    speeds = np.linspace(0.02, 0.11, 19)
    dwells, comfort_scores, cycle_mins = [], [], []
    v_pool = rec_eval["hydraulics"]["v_pool_mps"]
    for sp_v in speeds:
        p_tmp = SiteParameters(
            channel_width_b=2.00,
            showcase_speed_mps=float(sp_v),
            bridge_center_x=31.60,
            bridge_center_y=6.70,
            bridge_deck_z=0.40,
            pool_trench_depth_m=0.65,
        )
        ev_tmp = DualPeriodEvaluator(p_tmp).evaluate_all("sweep")
        dwells.append(ev_tmp["kinematics"]["reading_dwell_sec"])
        comfort_scores.append(ev_tmp["dual_period"]["reading_comfort_score"])
        cycle_mins.append(ev_tmp["kinematics"]["cycle_time_min"])

    ln1 = bx2.plot(speeds, dwells, "o-", color="#2563eb", linewidth=2.2, label="3m 视窗阅读停留时长 (s)")
    bx2.axvspan(0.032, 0.052, color="#dcfce7", alpha=0.65, label="最佳阅读节奏区间 (60~90s)")
    bx2.axvline(0.04, color="#16a34a", linestyle="--", linewidth=1.6, label="V2-A 推荐柜速 v=0.04 m/s (速度比 γ=0.41)")
    bx2.set_xlabel("展柜运行线速度 v (m/s)", fontsize=9.5)
    bx2.set_ylabel("单件展品阅读时长 (s)", fontsize=9.5, color="#2563eb")
    bx2.grid(True, linestyle=":", alpha=0.4)

    bx2_r = bx2.twinx()
    ln2 = bx2_r.plot(speeds, comfort_scores, "s--", color="#d97706", linewidth=1.9, label="阅读舒适度得分 (0-100)")
    bx2_r.set_ylabel("阅读舒适度得分", fontsize=9.5, color="#d97706")
    bx2_r.set_ylim(0, 110)

    lines_all = ln1 + ln2
    labels_all = [l.get_label() for l in lines_all]
    h_a, l_a = bx2.get_legend_handles_labels()
    bx2.legend(h_a + ln2, l_a + [ln2[0].get_label()], loc="upper right", fontsize=7.8)

    plt.tight_layout()
    out2 = os.path.join(output_dir, "v2_ledger_and_kinematics.png")
    fig2.savefig(out2, dpi=200, bbox_inches="tight")
    plt.close(fig2)

    print(f"[Done] Saved {out1} and {out2}")
    return evaluations


if __name__ == "__main__":
    run_v2_simulation()
