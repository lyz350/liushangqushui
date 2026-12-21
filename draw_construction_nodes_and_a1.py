"""
draw_construction_nodes_and_a1.py - 生成 V2-A「流觞曲水」200 DPI 八节点构造大样图与双 A1 竖版展板版式导览图

输出文件：
1. v2_tectonic_nodes_1to20.png  - 4x2 八面板 1:10 / 1:20 建筑构造节点剖面详图
2. v2_a1_boards_layout_preview.png - 双 A1 竖版 (594x841 mm) 网格排版与叙事流向导览图
"""

import os
import sys
import math
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
from matplotlib.patches import (
    Circle,
    FancyArrowPatch,
    FancyBboxPatch,
    Polygon as MplPolygon,
    Rectangle as MplRect,
)
import numpy as np

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)

import draw_r9_nodes as r9
import draw_r10_nodes as r10
import channel_banks
from liushang_core import DualPeriodEvaluator, build_default_comparison_schemes

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Arial Unicode MS", "Noto Sans CJK SC", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

COLOR_BG = "#F8FAFC"
COLOR_INK = "#0F172A"
COLOR_MUTED = "#475569"
COLOR_CONCRETE = "#CBD5E1"
COLOR_CONCRETE_EDGE = "#334155"
COLOR_LEAN = "#E2E8F0"
COLOR_STONE_DARK = "#334155"
COLOR_STONE_LIGHT = "#94A3B8"
COLOR_WATER = "#BAE6FD"
COLOR_WATER_DEEP = "#7DD3FC"
COLOR_WATER_EDGE = "#0284C7"
COLOR_WATERPROOF = "#E11D48"
COLOR_STEEL = "#475569"
COLOR_STAINLESS = "#94A3B8"
COLOR_BAMBOO = "#9A6B42"
COLOR_GLASS = "#E0F2FE"
COLOR_GLOW = "#F59E0B"
COLOR_DIM = "#1E293B"
COLOR_CALLOUT_BG = "#FFFFFF"


_SUMMARY = {}


def summary():
    """R11：标题栏 / 版式图数字随模型更新（槽底、可见率、功率、四方案得分）。"""
    if not _SUMMARY:
        rows = [(n, DualPeriodEvaluator(p).evaluate_all(n)) for n, p in build_default_comparison_schemes()]
        rec = rows[0][1]
        p = build_default_comparison_schemes()[0][1]
        _SUMMARY.update(
            trench=p.pool_bottom_z - p.pool_trench_depth_m,
            visible=rec["hydraulics"]["visible_ratio_pct"], kw=rec["hydraulics"]["pump_power_kw"],
            score=rec["composite_score"], scores=[r["composite_score"] for _, r in rows],
        )
    return _SUMMARY


def draw_elevation_tag(
    axes,
    coord_x: float,
    coord_y: float,
    label: str,
    align_right: bool = False,
    scale: float = 1.0,
    invert_down: bool = False,
) -> None:
    tri_h = 0.085 * scale
    tri_w = 0.085 * scale
    vert_sign = -1.0 if invert_down else 1.0
    triangle = MplPolygon(
        [
            (coord_x, coord_y),
            (coord_x - tri_w, coord_y + vert_sign * tri_h),
            (coord_x + tri_w, coord_y + vert_sign * tri_h),
        ],
        closed=True,
        facecolor=COLOR_INK,
        edgecolor=COLOR_INK,
        linewidth=0.8,
        zorder=12,
    )
    axes.add_patch(triangle)
    line_dir = -1.0 if align_right else 1.0
    bar_y = coord_y + vert_sign * tri_h
    axes.plot(
        [coord_x, coord_x + line_dir * 0.45 * scale],
        [bar_y, bar_y],
        color=COLOR_INK,
        linewidth=0.85,
        zorder=12,
    )
    text_align = "right" if align_right else "left"
    va_mode = "top" if invert_down else "bottom"
    axes.text(
        coord_x + line_dir * 0.11 * scale,
        bar_y + vert_sign * 0.025 * scale,
        label,
        fontsize=7.2,
        fontweight="bold",
        color=COLOR_INK,
        ha=text_align,
        va=va_mode,
        bbox=dict(boxstyle="round,pad=0.08", facecolor="#FFFFFF", edgecolor="none", alpha=0.82),
        zorder=13,
    )


def draw_dim_line(
    axes,
    start_pt,
    end_pt,
    label: str,
    text_offset=(0.0, 0.0),
    fontsize: float = 7.1,
    color: str = COLOR_DIM,
) -> None:
    axes.annotate(
        "",
        xy=end_pt,
        xytext=start_pt,
        arrowprops=dict(arrowstyle="<->", color=color, lw=0.85, shrinkA=0, shrinkB=0),
        zorder=11,
    )
    mid_x = 0.5 * (start_pt[0] + end_pt[0]) + text_offset[0]
    mid_y = 0.5 * (start_pt[1] + end_pt[1]) + text_offset[1]
    axes.text(
        mid_x,
        mid_y,
        label,
        fontsize=fontsize,
        color=color,
        fontweight="bold",
        ha="center",
        va="center",
        bbox=dict(boxstyle="round,pad=0.14", facecolor="#FFFFFF", edgecolor="none", alpha=0.92),
        zorder=13,
    )


def draw_callout(
    axes,
    target_pt,
    text_pt,
    text: str,
    ha: str = "left",
    fontsize: float = 7.1,
    edge_color: str = "#64748B",
) -> None:
    axes.annotate(
        text,
        xy=target_pt,
        xytext=text_pt,
        fontsize=fontsize,
        color=COLOR_INK,
        ha=ha,
        va="center",
        bbox=dict(
            boxstyle="round,pad=0.24",
            facecolor=COLOR_CALLOUT_BG,
            edgecolor=edge_color,
            linewidth=0.75,
            alpha=0.96,
        ),
        arrowprops=dict(
            arrowstyle="-|>",
            color=edge_color,
            lw=0.85,
            mutation_scale=7,
            connectionstyle="arc3,rad=0.0",
        ),
        zorder=14,
    )


NODE1_YLIM = (-3.30, 0.40)   # 3.70 m tall window (R11: trench floor -2.76)


def draw_node_1_rail_trench(axes) -> None:
    """R11 · 北墙水下轨槽：导轨 / 链轮罩 / 滑车整圈在常水位下，316L L 型支架托柜。

    全部标高取自 ShowcaseTrackModel，不再手写 -2.15 / 刀臂。剖切位置：直线段，向西看。
    """
    from liushang_core import ShowcaseTrackModel
    from r8_metrics import default_params

    p = default_params()
    tr = ShowcaseTrackModel(p)
    kin = tr.evaluate_kinematics(0.098)
    wz, fz, tf = p.pool_water_z, p.pool_bottom_z, tr.trench_floor_z
    ty, yw, yb = tr.trench_south_y, p.rail_wall_y, tr.wall_back_y
    yc, hd = tr.showcase_y, .5 * p.showcase_depth_y
    sw_l, _, sh_l = tr.case_size("L")
    z_up, z_dn = tr.z_center + tr.turn_radius_m, tr.z_center - tr.turn_radius_m
    zr_up, zr_dn = tr.rail_z_up, tr.rail_z_down
    slab, lean, grav = tf - .15, tf - .25, tf - .41

    axes.set_facecolor("#FFFFFF")
    axes.set_title(
        "节点 1 · 北墙水下 %.2fm 轨槽、水下双导轨与 316L L 型支架穿水构造（比例 1:20）" % tf,
        fontsize=10.2, fontweight="bold", color=COLOR_INK, pad=8,
    )
    axes.add_patch(MplRect((6.95, grav), 4.65, .16, facecolor="#F1F5F9", edgecolor="none", hatch="..", zorder=1))
    axes.add_patch(MplRect((7.10, lean), 4.35, .10, facecolor=COLOR_LEAN, edgecolor=COLOR_CONCRETE_EDGE,
                           linewidth=0.8, hatch="...", zorder=2))
    rc_poly = [(7.10, slab), (11.45, slab), (11.45, 0.00), (yw, 0.00), (yw, tf), (ty, tf), (ty, fz), (7.10, fz)]
    axes.add_patch(MplPolygon(rc_poly, closed=True, facecolor=COLOR_CONCRETE, edgecolor=COLOR_CONCRETE_EDGE,
                              linewidth=1.1, hatch="///", zorder=3))
    axes.add_patch(MplRect((7.10, fz), ty - 7.10, wz - fz, facecolor=COLOR_WATER, edgecolor="none", alpha=0.72, zorder=4))
    axes.add_patch(MplRect((ty, tf), yw - ty, wz - tf, facecolor=COLOR_WATER_DEEP, edgecolor="none", alpha=0.58, zorder=4))
    axes.plot([7.10, yw], [wz, wz], color=COLOR_WATER_EDGE, linewidth=1.6, zorder=8)
    for ripple_x in np.linspace(7.35, 10.45, 8):
        axes.plot([ripple_x - 0.10, ripple_x + 0.10], [wz - .05] * 2, color=COLOR_WATER_EDGE, lw=0.65, alpha=0.7, zorder=8)

    axes.plot([7.10, ty - .02, ty - .02, yw - .02, yw - .02], [fz + .02, fz + .02, tf + .02, tf + .02, -1.00],
              color=COLOR_WATERPROOF, linewidth=2.2, zorder=7)
    axes.plot([yw - .05, yw + .01], [-1.00, -1.00], color=COLOR_INK, linewidth=2.0, zorder=9)
    axes.add_patch(MplRect((7.10, fz), ty - 7.10, 0.035, facecolor=COLOR_STONE_DARK, edgecolor=COLOR_INK, lw=0.6, zorder=6))
    # 3 mm 316L 内衬：顶收到常水位下 10 mm
    axes.plot([ty + .02, ty + .02, yb, yb], [fz + .01, tf + .03, tf + .03, wz - .01], color="#334155",
              linewidth=1.7, zorder=8)
    axes.add_patch(MplRect((yw, 0.00), 0.75, 0.05, facecolor=COLOR_STONE_LIGHT, edgecolor=COLOR_INK, lw=0.8, zorder=6))

    # 链轮转向罩（转向端，投影虚线）与导轨背板
    axes.add_patch(MplRect((yb - tr.HOUSING_DEPTH_Y, tr.rail_hardware_bottom_z), tr.HOUSING_DEPTH_Y,
                           tr.rail_hardware_top_z - tr.rail_hardware_bottom_z, facecolor="none",
                           edgecolor="#64748B", lw=0.8, ls=(0, (4, 2)), zorder=9))
    axes.add_patch(MplRect((yb - .02, zr_dn - tr.RAIL_HALF_H), .02, zr_up - zr_dn + 2 * tr.RAIL_HALF_H,
                           facecolor=COLOR_STEEL, edgecolor=COLOR_INK, lw=0.8, zorder=9))
    for zr in (zr_up, zr_dn):
        for z0 in (zr + tr.RAIL_HALF_H - .02, zr - tr.RAIL_HALF_H):
            axes.add_patch(MplRect((yb - .10, z0), .08, .02, facecolor="#64748B", edgecolor=COLOR_INK, lw=0.6, zorder=10))
        cy0 = yb - tr.CARRIAGE_Y[0]
        axes.add_patch(MplRect((cy0, zr - tr.CARRIAGE_HALF_H), tr.CARRIAGE_Y[0] - tr.CARRIAGE_Y[1],
                               2 * tr.CARRIAGE_HALF_H, facecolor="#475569", edgecolor=COLOR_INK, lw=0.9,
                               alpha=0.85, zorder=11))
        axes.add_patch(Circle((yb - .05, zr), .022, facecolor="#F8FAFC", edgecolor=COLOR_INK, lw=0.7, zorder=12))
    axes.plot([yb - .05] * 2, [zr_dn, zr_up], color="#B45309", linewidth=1.1, linestyle="--", zorder=9)

    # 展柜与 L 型支架（上程 / 回程）
    for zc, face, edge, ls, alpha in ((z_up, COLOR_GLASS, COLOR_INK, "-", 1.0),
                                      (z_dn, "#94A3B8", "#334155", "--", .55)):
        z0 = zc - .5 * sh_l
        axes.add_patch(MplRect((yc - hd, z0), 2 * hd, sh_l, facecolor=face, edgecolor=edge, lw=1.6 if alpha == 1 else 1.2,
                               linestyle=ls, alpha=alpha, zorder=11))
        zr = zc - tr.bracket_drop_m
        arm = [(yc - tr.POST_HALF_Y, zr - tr.ARM_HALF_H), (yb - tr.CARRIAGE_Y[0], zr - tr.ARM_HALF_H),
               (yb - tr.CARRIAGE_Y[0], zr + tr.ARM_HALF_H), (yc + tr.POST_HALF_Y, zr + tr.ARM_HALF_H),
               (yc + tr.POST_HALF_Y, z0), (yc - tr.POST_HALF_Y, z0)]
        axes.add_patch(MplPolygon(arm, closed=True, facecolor=COLOR_STAINLESS, edgecolor=COLOR_INK, linewidth=0.9,
                                  alpha=1.0 if alpha == 1 else .7, zorder=12))
    cz0 = z_up - .5 * sh_l
    axes.add_patch(MplRect((yc - hd + .025, cz0 + .025), 2 * hd - .05, sh_l - .05, facecolor="#FFFFFF",
                           edgecolor="#38BDF8", lw=0.7, alpha=0.85, zorder=11))
    axes.add_patch(MplRect((yc - hd + .06, cz0 + sh_l - .045), 2 * hd - .12, .02, facecolor=COLOR_GLOW, edgecolor="none", zorder=12))
    axes.add_patch(MplRect((yc - .11, cz0 + .07), .22, .12, facecolor="#B45309", edgecolor=COLOR_INK, lw=0.6, alpha=0.85, zorder=12))
    axes.text(yc - .23, z_dn, "回程熄灯隐没", fontsize=6.4, color="#1E293B", ha="center", va="center",
              rotation=90, zorder=13)

    # 标高（左列水位/池底，右列机械件）
    draw_elevation_tag(axes, 7.25, wz, "%.3f 常水位" % wz, scale=0.88)
    draw_elevation_tag(axes, 7.25, fz, "%.3f 浅池底" % fz, scale=0.88, invert_down=True)
    draw_elevation_tag(axes, 9.10, tf, "%.3f 轨槽底" % tf, scale=0.88, invert_down=True)
    draw_elevation_tag(axes, 11.00, 0.05, "0.000 北檐廊", scale=0.88)

    # 尺寸链
    draw_dim_line(axes, (yc, -0.40), (yw, -0.40), "悬臂 L_arm = %d mm" % round(p.arm_length_m * 1000), (0.0, 0.09))
    axes.plot([6.82, 7.10], [fz, fz], color="#64748B", lw=0.6, linestyle=":")
    axes.plot([6.82, ty], [tf, tf], color="#64748B", lw=0.6, linestyle=":")
    draw_dim_line(axes, (6.82, tf), (6.82, fz), "槽深 %d" % round(p.pool_trench_depth_m * 1000), (-0.36, 0.0))
    xd = 10.30
    draw_dim_line(axes, (xd, zr_dn), (xd, zr_up), "轨距 %d" % round((zr_up - zr_dn) * 1000), (-0.36, -0.10))
    draw_dim_line(axes, (xd, zr_up), (xd, z_up), "下沉 %d" % round(tr.bracket_drop_m * 1000), (-0.36, 0.08))
    draw_dim_line(axes, (9.62, tr.rail_hardware_top_z), (9.62, wz), "水封 %d" % round(kin["rail_hardware_below_water_m"] * 1000),
                  (0.38, 0.0), fontsize=6.6)
    draw_dim_line(axes, (9.25, wz), (9.25, cz0), "立臂露水 %d" % round((cz0 - wz) * 1000), (0.0, 0.0), fontsize=6.6)
    lo_top = z_dn + .5 * sh_l
    draw_dim_line(axes, (8.98, lo_top), (8.98, zr_up - tr.ARM_HALF_H),
                  "错车 %d" % round(kin["upper_arm_over_lower_case_m"] * 1000), (0.34, 0.0), fontsize=6.6)
    draw_dim_line(axes, (9.85, tf), (9.85, tr.rail_hardware_bottom_z),
                  "底隙 %d" % round(kin["trench_floor_clear_m"] * 1000), (-0.36, -0.02), fontsize=6.6)

    draw_callout(axes, (yc, z_up + .5 * sh_l), (7.85, 0.16),
                 "L 柜 1040×440×380 · 中心环路不变\n8+1.52PVB+8 超白夹胶玻\n25mm 深灰铝框 + EPDM双密封\n顶藏 IP68 3000K 洗光条",
                 ha="right", edge_color="#D97706")
    draw_callout(axes, (yc + tr.POST_HALF_Y, -1.20), (9.55, 0.20),
                 "316L L 型支架：立臂 36×80 穿水托底板\n水平臂 36×60 全程水下（顶 %.2f）\n内穿 24V 线 · 只贴不嵌" % (zr_up + tr.ARM_HALF_H),
                 ha="center", edge_color="#475569")
    draw_callout(axes, (yw - .02, -1.00), (11.68, -0.52), "双道 4+4mm 防水卷材\n上翻至-1.00m 压条收头",
                 ha="left", edge_color=COLOR_WATERPROOF)
    draw_callout(axes, (yb - .05, zr_up), (11.68, -1.42),
                 "316L 双排导轨 + 墙面滑车 + 链轮组\n整圈在常水位下（导轨 %.2f / %.2f）\n转向罩顶 %.2f · 驱动电机置水上干柜" % (zr_up, zr_dn, tr.rail_hardware_top_z),
                 ha="left", edge_color="#334155")
    draw_callout(axes, (10.20, tf + .03), (11.68, -2.62),
                 "3mm 316L 内衬（顶 %.2f）\n+ 150mm C35 P8 抗渗底板\n+ 100mm C15 垫层(%.2fm)" % (wz - .01, lean),
                 ha="left", edge_color="#0284C7")

    axes.set_xlim(6.05, 13.40)
    axes.set_ylim(*NODE1_YLIM)
    axes.set_aspect("equal")
    axes.set_xlabel("南北向坐标 Y (m)  [左: 南侧水池 → 右: 北侧柱廊墙 y=10.70m]", fontsize=8.2, color=COLOR_MUTED)
    axes.set_ylabel("标高 Z (m)", fontsize=8.2, color=COLOR_MUTED)
    axes.grid(True, linestyle=":", linewidth=0.5, color="#CBD5E1", alpha=0.7)
    axes.tick_params(labelsize=7.5)


def draw_node_2_cascade_weir(axes) -> None:
    r10.draw_weir(axes)


def draw_node_4_pavilion_and_hatch(ax):
    from pump_room import MANHOLE_FRAME, MANHOLE_LID, PUMP_ROOM_BOXES, frame_parts
    from pump_clearance import lift_report
    from bamboo_paving import fields, _footings
    from matplotlib.patches import Circle

    r9.sheet(ax, 0, -2.76, 20, "04    泵房  /  整缸检修", "左剖右平 · 沿井心向北看")
    x0, x1, y0, y1 = MANHOLE_FRAME[:4]
    cut = (y0 + y1) / 2
    cx = (x0 + x1) / 2
    lift = lift_report()
    for name, (a, b, c, d, z, top) in PUMP_ROOM_BOXES + frame_parts():
        if c <= cut <= d:
            r9.box(ax, a, z, b-a, top-z, r9.STONE, hatch="//")
    a, b, c, d, z, top = MANHOLE_LID
    r9.box(ax, a, z, b-a, top-z, r9.BAMBOO)
    r9.box(ax, cx-.60, -2.40, 1.20, 1.55, r9.LIGHT, ls="--")
    r9.note(ax, cx, -1.44, "Ø1200 × 1550")
    r9.note(ax, cx, -1.68, "整缸吊运包络", r9.MUTED)
    ax.annotate("", (cx, -.12), (cx, -.85), arrowprops=dict(arrowstyle="->", color=r9.BLUE))
    r9.note(ax, 2.47, -.68, "顶板 −0.30")
    r9.note(ax, 2.47, -1.24, "梁底 +%.3f" % lift["xyz"][2])
    r9.note(ax, 2.47, -1.51, "吊点 +%.3f" % lift["point"])
    r9.note(ax, 2.47, -1.78, "余 %.0f" % (lift["margin"]*1000), r9.BLUE)
    r9.note(ax, .30, -.10, "±0.00")
    r9.note(ax, .30, -2.40, "−2.40")
    dx, dy = 3.32, -4.43
    u, v, _, north = fields()[0].rect
    r9.box(ax, dx+u, -2.60, v-u, dy+north+2.60, r9.BAMBOO)
    r9.box(ax, dx+x0, dy+y0, x1-x0, y1-y0, r9.STONE)
    r9.box(ax, dx+a, dy+c, b-a, d-c, r9.LIGHT)
    ax.add_patch(Circle((dx+cx, dy+cut), .60, fill=False, ec=r9.BLUE, ls="--"))
    for i, label, (l, r, s, n) in _footings(None):
        if i == 3:
            r9.box(ax, dx+l, dy+s, r-l, n-s, r9.STONE, hatch="//")
    r9.note(ax, dx+cx, dy+cut+.10, "净口 1300 方")
    r9.note(ax, dx+cx, dy+cut-.14, "单侧余 50", r9.BLUE)
    r9.note(ax, dx+1.38, -2.31, "亭 1 竹面（局部）")
    r9.note(ax, 6.33, -.38, "北 ↑   井框 1360 方")
    r9.note(ax, 6.33, -.73, "盖、井、板洞同轴")
    r9.note(ax, 6.33, -1.08, "斜线为亭 3 柱础")
    r9.leader(ax, (5.29, dy+(north+y0)/2), (6.33, -1.60), f"净隔 {(y0-north)*1000:.0f}")
    r9.note(ax, 6.33, -2.10, "先移 2 号泵", r9.RUST)
    r9.note(ax, 6.33, -2.37, "及井下回水管段", r9.RUST)


def draw_node_7_retired(ax) -> None:
    """节点 7 原为 R12 主展柜（v2_node07_zun.pdf）。R13 删去独立主展柜后撤销，编号保留不复用。"""
    ax.set_axis_off()
    ax.add_patch(MplRect((0.02, 0.06), 0.96, 0.88, transform=ax.transAxes, facecolor="#F8FAFC",
                         edgecolor="#94A3B8", lw=1.0, linestyle="--"))
    ax.text(0.5, 0.60, "07    节点已撤", transform=ax.transAxes, ha="center", va="center",
            fontsize=20, fontweight="bold", color="#64748B")
    ax.text(0.5, 0.40, "R13 删去独立主展柜（原 MainShowcase_* 19 件），主池只留 19 只环流浮展柜。\n"
            "编号保留不复用；浮柜构造见节点 01。", transform=ax.transAxes, ha="center", va="center",
            fontsize=11, color="#64748B", linespacing=1.6)


def generate_tectonic_nodes_figure(out_path: str) -> str:
    fig = plt.figure(figsize=(25.6, 25.5), dpi=200)
    fig.patch.set_facecolor(COLOR_BG)
    grid = gridspec.GridSpec(4, 2, figure=fig, hspace=0.20, wspace=0.08, left=0.045, right=0.985, top=0.915, bottom=0.055)

    draw_node_1_rail_trench(fig.add_subplot(grid[0, 0]))
    draw_node_2_cascade_weir(fig.add_subplot(grid[0, 1]))
    # 7.35 × 3.70 m drawing window set at exactly 1:20 on a 420 × 240 mm sheet (R11: deeper trench).
    detail = plt.figure(figsize=(420/25.4, 240/25.4))
    draw_node_1_rail_trench(detail.add_axes([32/420, 30/240, 367.5/420, 185/240]))
    detail.savefig(os.path.join(CURRENT_DIR, "v2_node01_track.pdf"))
    plt.close(detail)
    r9.print_detail(r10.draw_weir, os.path.join(CURRENT_DIR, "v2_node02_weir.pdf"))
    draw_node_7_retired(fig.add_subplot(grid[3, 0]))
    r10.draw_teeth(fig.add_subplot(grid[3, 1]))
    r9.print_detail(r10.draw_teeth, os.path.join(CURRENT_DIR, "v2_node08_teeth.pdf"))
    r9.draw_bridge(fig.add_subplot(grid[1, 0]))
    r9.print_detail(r9.draw_bridge, os.path.join(CURRENT_DIR, "v2_node03_arch.pdf"))
    draw_node_4_pavilion_and_hatch(fig.add_subplot(grid[1, 1]))
    r9.print_detail(draw_node_4_pavilion_and_hatch, os.path.join(CURRENT_DIR, "v2_node04_hatch.pdf"))

    r9.draw_paving(fig.add_subplot(grid[2, 0]))
    r9.draw_boards(fig.add_subplot(grid[2, 1]))
    r9.print_detail(r9.draw_paving, os.path.join(CURRENT_DIR, "v2_node05_paving.pdf"))
    r9.print_detail(r9.draw_boards, os.path.join(CURRENT_DIR, "v2_node06_boards.pdf"))

    fig.suptitle(
        "同济大学 CAUP C楼南侧下沉广场「流觞曲水」(V2-A) · 七个关键构造节点剖面详图 (1:10 / 1:20)",
        fontsize=14.5,
        fontweight="bold",
        color=COLOR_INK,
        y=0.972,
    )
    fig.text(
        0.5,
        0.942,
        "统一材料谱系：福鼎黑/芝麻灰花岗岩 · RAL 7016 深灰钢铝 · 316L 拉丝不锈钢 · 炭化重竹格栅 · 8+1.52PVB+8 超白夹胶玻 · 24V DC IP68 暗藏光效",
        fontsize=9.2,
        color=COLOR_MUTED,
        ha="center",
    )
    fig.text(
        0.5,
        0.014,
        "设计标高基准：三级踏面 0.00 / -0.50 / -1.00 m ｜ 水面 -1.35 m ｜ 池底 -1.50 m ｜ 北墙轨槽 %.2f m ｜ 东跨石桥 +0.40 m ｜ 流量 Q = 216 m³/h (简算 %.3f kW) ｜ 19 柜循环 (19.5 min)"
        % (summary()["trench"], summary()["kw"]),
        fontsize=8.6,
        color=COLOR_MUTED,
        ha="center",
    )

    fig.savefig(out_path, dpi=200)
    plt.close(fig)
    return out_path


def draw_mini_visual(axes, mod_id: str, box_x: float, box_y: float, box_w: float, box_h: float) -> None:
    pad_x = 14.0
    pad_top = 34.0
    pad_bot = 20.0
    ix = box_x + pad_x
    iy = box_y + pad_top
    iw = box_w - 2.0 * pad_x
    ih = max(14.0, box_h - pad_top - pad_bot)

    if mod_id == "B1-01":
        labels_prep = [
            ("1. 现状清障", "清池底石子与踏步灌木", "#94A3B8"),
            ("2. 标高找平", "锁 0/-0.5/-1.0/-1.5/%.2fm" % summary()["trench"], "#64748B"),
            ("3. 防水嵌槽", "双道卷材 + 316L 北墙轨槽", "#0284C7"),
        ]
        row_step = ih / 3.1
        for idx_step, (step_t, step_d, col_hex) in enumerate(labels_prep):
            sy = iy + idx_step * row_step
            axes.add_patch(
                MplRect((ix, sy), iw * 0.34, row_step * 0.72, facecolor=col_hex, alpha=0.22, edgecolor=col_hex, lw=0.85, zorder=8)
            )
            axes.text(ix + iw * 0.17, sy + row_step * 0.36, step_t, fontsize=6.0, fontweight="bold", color=COLOR_INK, ha="center", va="center", zorder=9)
            axes.text(ix + iw * 0.38, sy + row_step * 0.36, step_d, fontsize=5.8, color=COLOR_MUTED, ha="left", va="center", zorder=9)
    elif mod_id == "B1-02":
        axes.add_patch(
            FancyBboxPatch((ix + 4, iy + 8), iw * 0.43, ih - 16, boxstyle="round,pad=2", facecolor="#E0F2FE", edgecolor="#0284C7", lw=1.0, zorder=8)
        )
        axes.add_patch(
            FancyBboxPatch((ix + iw * 0.53, iy + 8), iw * 0.43, ih - 16, boxstyle="round,pad=2", facecolor="#FEF3C7", edgecolor="#D97706", lw=1.0, zorder=8)
        )
        axes.text(ix + iw * 0.255, iy + ih * 0.5, "驱动一 · 曲水回路\n重力 + 地下泵回\n216 m³/h · 简算 %.3f kW\n可见 %.2f%%" % (summary()["kw"], summary()["visible"]), fontsize=5.9, ha="center", va="center", color="#0369A1", fontweight="bold", zorder=9)
        axes.text(ix + iw * 0.745, iy + ih * 0.5, "驱动二 · 循环展柜\n贴北墙 XZ 闭环轨\n19 柜 19.5 min\n速度比 γ = 0.408", fontsize=5.9, ha="center", va="center", color="#B45309", fontweight="bold", zorder=9)
    elif mod_id == "B1-03":
        ratios = [0.236, 0.184, 0.168, 0.151, 0.157, 0.104]
        colors = ["#0284C7", "#38BDF8", "#F59E0B", "#FBBF24", "#64748B", "#7C3AED"]
        short_lbls = ["池", "渠", "二", "一", "廊", "边"]
        cur_x = ix
        for ratio, bar_col, s_lbl in zip(ratios, colors, short_lbls):
            seg_w = iw * ratio
            axes.add_patch(MplRect((cur_x, iy + ih * 0.12), seg_w, ih * 0.28, facecolor=bar_col, edgecolor="#FFFFFF", lw=0.7, zorder=8))
            axes.text(cur_x + seg_w * 0.5, iy + ih * 0.26, s_lbl, fontsize=5.7, color="#FFFFFF", fontweight="bold", ha="center", va="center", zorder=9)
            cur_x += seg_w
        axes.text(
            ix + iw * 0.5,
            iy + ih * 0.68,
            "8 区严格互斥合计 = 426.72 m² (校验误差 0.00 m²)\n观赏区(一+二级) 135.76 m² → 193 / 271 / 339 人站立\n池渠分区 179.54 m²（含矶） · 檐廊通行 67.20 m²",
            fontsize=5.8,
            ha="center",
            va="center",
            color=COLOR_MUTED,
            zorder=9,
        )
    elif mod_id == "B1-04":
        axes.add_patch(MplRect((ix + 6, iy + ih * 0.14), iw * 0.42, ih * 0.68, facecolor="#DBEAFE", edgecolor="#0284C7", lw=0.85, zorder=8))
        axes.add_patch(MplRect((ix + iw * 0.54, iy + ih * 0.26), iw * 0.42, ih * 0.56, facecolor="#FEF3C7", edgecolor="#D97706", lw=0.85, zorder=8))
        axes.text(ix + 6 + iw * 0.21, iy + ih * 0.48, "课间 10min 高峰\n通行 165 人\n峰值停留 95 人\n1.43 m²/人（假设）", fontsize=5.8, ha="center", va="center", color="#0369A1", fontweight="bold", zorder=9)
        axes.text(ix + iw * 0.75, iy + ih * 0.54, "N=59 假设 · 2 档\n173 m³/h · 57.2 dBA\n一级入带 · 南臂不足\n翻齿增益待试验", fontsize=5.8, ha="center", va="center", color="#B45309", fontweight="bold", zorder=9)
    elif mod_id == "B1-05":
        scheme_vals = [
            ("V2-A 推荐", summary()["scores"][0], "#0284C7"),
            ("V2-B 窄渠", summary()["scores"][1], "#64748B"),
            ("V2-C 快漂", summary()["scores"][2], "#94A3B8"),
            ("V2-0 基线", summary()["scores"][3], "#DC2626"),
        ]
        row_h = (ih * 0.72) / 4.2
        for row_idx, (s_lbl, s_val, s_col) in enumerate(scheme_vals):
            ry = iy + 6 + row_idx * (row_h * 1.12)
            bar_w = (s_val / 100.0) * (iw * 0.54)
            axes.add_patch(MplRect((ix + iw * 0.30, ry), bar_w, row_h * 0.78, facecolor=s_col, alpha=0.88, edgecolor="none", zorder=8))
            axes.text(ix, ry + row_h * 0.39, s_lbl, fontsize=5.9, va="center", ha="left", color=COLOR_INK, fontweight="bold", zorder=9)
            axes.text(ix + iw * 0.32 + bar_w, ry + row_h * 0.39, f"{s_val:.2f}", fontsize=5.8, va="center", ha="left", fontweight="bold", color=s_col, zorder=9)
        axes.text(ix + iw * 0.5, iy + ih * 0.88, "冲突闭环：桥错距 1.6→6.0m · 轨槽 0→0.65m", fontsize=5.7, ha="center", va="center", color="#DC2626", fontweight="bold", zorder=9)
    elif mod_id == "B1-06":
        axes.plot([ix + 10, ix + iw - 8], [iy + ih * 0.82, iy + ih * 0.82], color="#94A3B8", lw=0.8, zorder=8)
        axes.plot([ix + 10, ix + 10], [iy + ih * 0.14, iy + ih * 0.82], color="#94A3B8", lw=0.8, zorder=8)
        xs_c = np.linspace(ix + 12, ix + iw - 12, 40)
        norm_t = np.linspace(0.0, 1.0, 40)
        ys_c = iy + ih * 0.80 - ih * 0.62 * np.exp(-((norm_t - 0.25) / 0.30) ** 2)
        axes.plot(xs_c, ys_c, color="#D97706", lw=1.8, zorder=8)
        opt_x = ix + 12 + 0.25 * (iw - 24)
        opt_y = iy + ih * 0.18
        axes.plot([opt_x, opt_x], [opt_y, iy + ih * 0.82], color="#DC2626", lw=1.0, linestyle="--", zorder=8)
        axes.add_patch(Circle((opt_x, opt_y), 4.0, facecolor="#DC2626", edgecolor="#FFFFFF", lw=0.8, zorder=9))
        axes.text(opt_x + 42, opt_y + 2, "最优点 V2-A\nv = 0.04 m/s\nγ = 0.408\n停留 75.0 s", fontsize=5.8, color="#DC2626", ha="left", va="top", fontweight="bold", zorder=9)
        axes.text(ix + iw * 0.5, iy + ih * 0.93, "展柜运行速度 v (0.03 ~ 0.10 m/s) 寻优", fontsize=5.6, color=COLOR_MUTED, ha="center", va="center", zorder=9)
    elif mod_id == "B2-01":
        px0, py0, pw, ph = ix + 6, iy + 6, iw - 12, ih - 12
        axes.add_patch(MplRect((px0, py0), pw, ph, facecolor="#F1F5F9", edgecolor="#64748B", lw=0.85, zorder=8))
        axes.add_patch(MplRect((px0, py0), pw, ph * 0.16, facecolor="#E2E8F0", edgecolor="#94A3B8", lw=0.5, zorder=8))
        axes.add_patch(MplRect((px0, py0 + ph * 0.16), pw * 0.72, ph * 0.34, facecolor="#BAE6FD", edgecolor="#0284C7", lw=0.85, zorder=8))
        axes.add_patch(MplRect((px0 + pw * 0.73, py0 + ph * 0.12), pw * 0.25, ph * 0.09, facecolor="#1E293B", edgecolor="#0F172A", lw=0.6, zorder=9))
        axes.add_patch(MplRect((px0 + pw * 0.14, py0 + ph * 0.50), pw * 0.72, ph * 0.28, facecolor="#FEF3C7", edgecolor="#D97706", lw=0.6, zorder=8))
        axes.add_patch(MplRect((px0 + pw * 0.18, py0 + ph * 0.78), pw * 0.80, ph * 0.16, facecolor="#7DD3FC", edgecolor="#0284C7", lw=0.7, zorder=8))
        axes.add_patch(MplRect((px0 + pw * 0.88, py0 + ph * 0.22), pw * 0.10, ph * 0.72, facecolor="#7DD3FC", edgecolor="#0284C7", lw=0.7, zorder=8))
        p = build_default_comparison_schemes()[0][1]
        width = p.resolve_crowd_flow().effective_channel_width_b
        stones, _, axis = channel_banks.profiles(p, width)

        def display_xy(x, y):
            return (px0 + pw * (.18 + .80 * (x-6.)/27.),
                    py0 + ph * (.94 - .16 * (y-p.south_margin)/width))

        for rock in stones:
            axes.add_patch(MplPolygon([display_xy(*pt) for pt in rock], facecolor="#958973",
                                      edgecolor="#574f43", lw=.35, zorder=8))
        axes.plot(*zip(*(display_xy(*pt) for pt in axis)), color="#224658", lw=.9, zorder=8)
        axes.add_patch(MplRect((px0 + pw * 0.84, py0 + ph * 0.42), pw * 0.15, ph * 0.11, facecolor="#DC2626", edgecolor="#FFFFFF", lw=0.8, zorder=9))
        axes.add_patch(MplRect((px0 + 4, py0 + ph * 0.64), pw * 0.13, ph * 0.30, facecolor="#DDD6FE", edgecolor="#7C3AED", lw=0.8, zorder=9))
        axes.plot([px0 + pw * 0.37, px0 + pw * 0.37], [py0 - 3, py0 + ph + 3], color="#E11D48", lw=0.9, linestyle="--", zorder=9)
        axes.plot([px0 - 3, px0 + pw + 3], [py0 + ph * 0.33, py0 + ph * 0.33], color="#E11D48", lw=0.9, linestyle="--", zorder=9)
        axes.text(px0 + pw * 0.36, py0 + ph * 0.33, "19 只环流浮展柜", fontsize=5.8, color="#0369A1", fontweight="bold", ha="center", va="center", zorder=9)
        axes.text(px0 + pw * 0.52, py0 + ph * 0.64, "观赏区 135.76m² · 净 119.02m²", fontsize=5.6, color="#B45309", fontweight="bold", ha="center", va="center", zorder=9)
    elif mod_id == "B2-02":
        layer_cols = [
            ("#DDD6FE", "#7C3AED", "L4 亭/台/桥/梯"),
            ("#FEF3C7", "#D97706", "L3 三档环流浮展柜"),
            ("#BAE6FD", "#0284C7", "L2 曲水+三堰"),
            ("#E2E8F0", "#475569", "L1 台阶基底"),
        ]
        for layer_idx, (f_col, e_col, l_txt) in enumerate(layer_cols):
            cy = iy + 18 + layer_idx * (ih / 4.2)
            cx = ix + iw * 0.30
            diamond = MplPolygon(
                [(cx, cy - 10), (cx + 34, cy), (cx, cy + 10), (cx - 34, cy)],
                closed=True,
                facecolor=f_col,
                edgecolor=e_col,
                lw=0.9,
                zorder=8,
            )
            axes.add_patch(diamond)
            axes.text(cx + 40, cy, l_txt, fontsize=5.9, va="center", ha="left", color=e_col, fontweight="bold", zorder=9)
    elif mod_id == "B2-03":
        pts_u = [
            (ix + 10, iy + ih * 0.26),
            (ix + iw * 0.42, iy + ih * 0.26),
            (ix + iw * 0.55, iy + ih * 0.72),
            (ix + iw * 0.85, iy + ih * 0.72),
            (ix + iw - 10, iy + ih * 0.26),
        ]
        axes.plot([pt[0] for pt in pts_u[:4]], [pt[1] for pt in pts_u[:4]], color="#0284C7", lw=2.2, zorder=8)
        axes.plot([pts_u[3][0], pts_u[4][0]], [pts_u[3][1], pts_u[4][1]], color="#64748B", lw=1.4, linestyle="--", zorder=8)
        for marker_x in np.linspace(ix + iw * 0.57, ix + iw * 0.83, 7):
            axes.add_patch(MplRect((marker_x - 4, iy + ih * 0.44), 8, 9, facecolor="#F59E0B", edgecolor="#0F172A", lw=0.6, zorder=9))
        axes.text(ix + iw * 0.22, iy + ih * 0.56, "曲岸明渠 35.93 m", fontsize=5.8, color="#0369A1", ha="center", zorder=9)
        axes.text(ix + iw * 0.48, iy + ih * 0.88, "三道跌水", fontsize=5.6, color="#0284C7", ha="center", zorder=9)
        axes.text(ix + iw * 0.70, iy + ih * 0.20, "主池浮移展柜 (-1.35m)", fontsize=5.8, color="#B45309", ha="center", zorder=9)
        axes.text(ix + iw * 0.91, iy + ih * 0.84, "暗回 16.05%", fontsize=5.5, color="#475569", ha="center", zorder=9)
    elif mod_id == "B2-04":
        mid_x = ix + iw * 0.50
        axes.plot([mid_x, mid_x], [iy, iy + ih], color="#CBD5E1", lw=0.9, linestyle="--", zorder=8)
        axes.plot(
            [ix + 8, ix + iw * 0.13, ix + iw * 0.13, ix + iw * 0.23, ix + iw * 0.23, ix + iw * 0.33, ix + iw * 0.33, ix + iw * 0.46],
            [iy + ih * 0.32, iy + ih * 0.32, iy + ih * 0.48, iy + ih * 0.48, iy + ih * 0.64, iy + ih * 0.64, iy + ih * 0.84, iy + ih * 0.84],
            color="#334155",
            lw=1.4,
            zorder=8,
        )
        axes.text(ix + iw * 0.24, iy + ih * 0.15, "A-A 南北剖 (X=12.3m · 轨槽 %.2fm 与浮柜)" % summary()["trench"], fontsize=5.6, ha="center", color="#E11D48", fontweight="bold", zorder=9)
        axes.plot(
            [mid_x + 12, mid_x + iw * 0.26, mid_x + iw * 0.32, mid_x + iw * 0.38, mid_x + iw * 0.46],
            [iy + ih * 0.80, iy + ih * 0.80, iy + ih * 0.58, iy + ih * 0.42, iy + ih * 0.28],
            color="#0284C7",
            lw=1.5,
            zorder=8,
        )
        axes.add_patch(MplRect((mid_x + iw * 0.36, iy + ih * 0.16), 34, 8, facecolor="#DC2626", edgecolor="none", zorder=9))
        axes.text(mid_x + iw * 0.25, iy + ih * 0.15, "B-B 东西剖 (Y=8.55m · 三道堰口与翻齿)", fontsize=5.6, ha="center", color="#E11D48", fontweight="bold", zorder=9)
    elif mod_id == "B2-05":
        node_labels = [
            ("节点 1 (1:20)", "北墙 %.2fm 水下轨槽\n316L 导轨与 L 型支架" % summary()["trench"], "#0284C7"),
            ("节点 2 (1:10)", "堰上水头64.5mm\n堰唇与翻齿", "#0369A1"),
            ("节点 3 (1:20)", "浅石拱斜座\n全长密排栏杆", "#DC2626"),
            ("节点 4 (1:20)", "泵房与井口\n避开竹面", "#7C3AED"),
            ("节点 5 (1:10)", "竹铺装与排水", "#956236"),
            ("节点 6 (1:20)", "竖板与柱靴", "#0369A1"),
            ("节点 7", "已撤\n(R13 删主展柜)", "#94A3B8"),
            ("节点 8 (1:10)", "碎水齿板\n轴与限位", "#0369A1"),
        ]
        tile_w = (iw - 8 * (len(node_labels) - 1)) / len(node_labels)
        for n_idx, (n_head, n_body, n_col) in enumerate(node_labels):
            tx = ix + n_idx * (tile_w + 8)
            axes.add_patch(MplRect((tx, iy + 2), tile_w, ih - 4, facecolor="#F8FAFC", edgecolor=n_col, lw=0.9, zorder=8))
            axes.text(tx + tile_w * 0.5, iy + ih * 0.28, n_head, fontsize=5.8, fontweight="bold", ha="center", va="center", color=n_col, zorder=9)
            axes.text(tx + tile_w * 0.5, iy + ih * 0.65, n_body, fontsize=5.5, ha="center", va="center", color="#334155", zorder=9)
    elif mod_id == "B2-06":
        half_w = (iw - 12) * 0.5
        axes.add_patch(MplRect((ix, iy + 2), half_w, ih - 4, facecolor="#DBEAFE", edgecolor="#0284C7", lw=1.0, zorder=8))
        axes.add_patch(MplRect((ix + half_w + 12, iy + 2), half_w, ih - 4, facecolor="#1E293B", edgecolor="#D97706", lw=1.0, zorder=8))
        axes.text(ix + half_w * 0.5, iy + ih * 0.5, "R10_1_Zun  ·  30 mm\n一级台阶看主池中段与浮柜、柱跨", fontsize=6.1, ha="center", va="center", color="#0F172A", fontweight="bold", zorder=9)
        axes.text(ix + half_w * 1.5 + 12, iy + ih * 0.5, "R10_2_CurvedChannel  ·  28 mm\n渠首平视交错石矶与深色底带", fontsize=6.1, ha="center", va="center", color="#FEF3C7", fontweight="bold", zorder=9)


def draw_a1_board(axes, board_title: str, modules, flow_edges) -> None:
    axes.set_facecolor("#FFFFFF")
    axes.add_patch(MplRect((0, 0), 594, 841, facecolor="#F8FAFC", edgecolor="#0F172A", linewidth=1.8, zorder=1))

    for col_idx in range(12):
        col_x = 20.0 + col_idx * (488.0 / 12 + 6.0)
        axes.add_patch(MplRect((col_x, 20), 488.0 / 12, 801.0, facecolor="#EFF6FF", edgecolor="none", alpha=0.45, zorder=2))
    axes.add_patch(MplRect((20, 20), 554, 801, facecolor="none", edgecolor="#CBD5E1", lw=0.7, linestyle=":", zorder=3))

    for mod in modules:
        mod_id, title, rect_x, rect_y, rect_w, rect_h, scale_tag, accent_col, is_header = mod
        if is_header:
            axes.add_patch(
                MplRect((rect_x, rect_y), rect_w, rect_h, facecolor=accent_col, edgecolor=COLOR_INK, lw=1.0, zorder=4)
            )
            axes.text(
                rect_x + 14,
                rect_y + rect_h * 0.38,
                title,
                fontsize=9.3 if rect_h > 55 else 8.3,
                fontweight="bold",
                color="#FFFFFF",
                ha="left",
                va="center",
                zorder=6,
            )
            axes.text(
                rect_x + 14,
                rect_y + rect_h * 0.74,
                scale_tag,
                fontsize=6.4,
                color="#CBD5E1",
                ha="left",
                va="center",
                zorder=6,
            )
            continue

        axes.add_patch(
            MplRect((rect_x, rect_y), rect_w, rect_h, facecolor="#FFFFFF", edgecolor=accent_col, lw=1.1, zorder=4)
        )
        axes.add_patch(MplRect((rect_x, rect_y), rect_w, 22, facecolor=accent_col, alpha=0.12, edgecolor="none", zorder=5))
        axes.add_patch(MplRect((rect_x, rect_y), 5.5, 22, facecolor=accent_col, edgecolor="none", zorder=6))
        axes.text(
            rect_x + 11,
            rect_y + 11.5,
            f"{mod_id}  {title}",
            fontsize=6.9,
            fontweight="bold",
            color=COLOR_INK,
            ha="left",
            va="center",
            zorder=7,
        )
        axes.text(
            rect_x + rect_w - 8,
            rect_y + 11.5,
            scale_tag,
            fontsize=6.1,
            fontweight="bold",
            color=accent_col,
            ha="right",
            va="center",
            zorder=7,
        )
        axes.text(
            rect_x + rect_w - 7,
            rect_y + rect_h - 5,
            f"({int(rect_x)}, {int(rect_y)}) {int(rect_w)}×{int(rect_h)} mm",
            fontsize=5.3,
            color="#94A3B8",
            ha="right",
            va="bottom",
            zorder=7,
        )
        draw_mini_visual(axes, mod_id, rect_x, rect_y, rect_w, rect_h)

    for start_xy, end_xy, arrow_col in flow_edges:
        arrow = FancyArrowPatch(
            start_xy,
            end_xy,
            arrowstyle="-|>,head_length=5.0,head_width=3.2",
            color=arrow_col,
            linewidth=1.6,
            connectionstyle="arc3,rad=0.0",
            zorder=12,
        )
        axes.add_patch(arrow)

    axes.set_xlim(-14, 608)
    axes.set_ylim(858, -28)
    axes.set_aspect("equal")
    axes.axis("off")
    axes.text(297, -14, board_title, fontsize=11.0, fontweight="bold", color=COLOR_INK, ha="center", va="center")


def generate_a1_layout_figure(out_path: str) -> str:
    fig = plt.figure(figsize=(16.5, 12.2), dpi=200)
    fig.patch.set_facecolor("#E2E8F0")

    ax_left = fig.add_axes([0.04, 0.135, 0.44, 0.785])
    ax_right = fig.add_axes([0.52, 0.135, 0.44, 0.785])

    a1_01_modules = [
        (
            "B1-00",
            "流觞曲水 · LIQUID PAVILION  [A1-01 研究与寻优]",
            20, 20, 554, 62,
            "同济大学 CAUP 大二微观空间命题二 ｜ 426.72 m² ｜ %.2f%%可见曲水 ｜ 19柜/19.5min ｜ 综合得分 %.2f"
            % (summary()["visible"], summary()["score"]),
            "#0F172A",
            True,
        ),
        ("B1-01", "[01] 场地痛点诊断与整备工序", 20, 92, 270, 175, "1:250 + 剖图", "#475569", False),
        ("B1-02", "[02] 曲水+浮觞双驱动机理", 300, 92, 274, 175, "概念轴测", "#0284C7", False),
        ("B1-03", "[03] 严格互斥八分区面积账本", 20, 277, 270, 215, "误差 0.00 m²", "#0284C7", False),
        ("B1-04", "[04] 双时段行为流与声景分析", 300, 277, 274, 215, "高峰 vs 平峰", "#D97706", False),
        ("B1-05", "[05] 四方案「比较—修改」矩阵", 20, 502, 270, 255, "V2-A/B/C/0", "#DC2626", False),
        ("B1-06", "[06] 双驱动速度比寻优曲线", 300, 502, 274, 255, "v=0.04 · 75s", "#D97706", False),
        (
            "B1-07",
            "参数化单一真源结论：E0..E3 联动水力、展柜与地面冲突消解 → 详见右版 A1-02",
            20, 767, 554, 54,
            "阅读流向：诊断现状 → 锁定面积账本 → 验证双时段与方案优胜 → 进入 A1-02 建成深化",
            "#1E293B",
            True,
        ),
    ]

    a1_01_flows = [
        ((288, 178), (302, 178), "#0284C7"),
        ((155, 265), (155, 279), "#0284C7"),
        ((288, 385), (302, 385), "#D97706"),
        ((155, 490), (155, 504), "#DC2626"),
        ((288, 628), (302, 628), "#D97706"),
    ]

    a1_02_modules = [
        (
            "B2-00",
            "空间建构、构造深化与场景表现  [A1-02 建成与细部]",
            20, 20, 554, 48,
            "N ↑ 指北 ｜ 标高基准：0.00 / -0.50 / -1.00 / -1.35 / -1.50 / %.2f / +0.40 m ｜ 单位：m / mm" % summary()["trench"],
            "#0F172A",
            True,
        ),
        ("B2-01", "[07] 核心总平面图（全要素）", 20, 78, 354, 195, "1:100", "#0284C7", False),
        ("B2-02", "[08] 四层轴测爆炸图", 384, 78, 190, 195, "东北 35°", "#7C3AED", False),
        ("B2-03", "[09] 沿环展开水力与展柜立面图 (0–81.66m)", 20, 283, 554, 102, "1:150", "#0284C7", False),
        ("B2-04", "[10] 控制性大剖面 A-A (X=12.3m) 与 B-B (Y=8.55m)", 20, 395, 554, 118, "1:50", "#DC2626", False),
        ("B2-05", "[11] 七个关键建筑构造节点剖面详图 (含材料层次与毫米标注)", 20, 523, 554, 138, "1:20 / 1:10", "#475569", False),
        ("B2-06", "[12] R10 人视机位 · 一级看浮柜与渠首看曲岸", 20, 671, 554, 150, "待重渲", "#D97706", False),
    ]

    a1_02_flows = [
        ((372, 175), (386, 175), "#7C3AED"),
        ((297, 271), (297, 285), "#0284C7"),
        ((297, 383), (297, 397), "#DC2626"),
        ((297, 511), (297, 525), "#475569"),
        ((297, 659), (297, 673), "#D97706"),
    ]

    draw_a1_board(ax_left, "A1-01 竖版展板（594 × 841 mm）· 研究 / 诊断 / 参数寻优", a1_01_modules, a1_01_flows)
    draw_a1_board(ax_right, "A1-02 竖版展板（594 × 841 mm）· 空间 / 建构 / 人视表现", a1_02_modules, a1_02_flows)

    fig.text(
        0.50,
        0.53,
        "叙事递进\n───→\n数据→建成",
        fontsize=8.2,
        fontweight="bold",
        color="#DC2626",
        ha="center",
        va="center",
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#FFFFFF", edgecolor="#DC2626", lw=1.2),
    )

    fig.suptitle(
        "「流觞曲水」R10 · 双 A1 展板内容草案   |   实际分栏与编号见正式版 PDF",
        fontsize=14.2,
        fontweight="bold",
        color=COLOR_INK,
        y=0.968,
    )

    ax_spec = fig.add_axes([0.04, 0.025, 0.92, 0.088])
    ax_spec.set_facecolor("#FFFFFF")
    for spine in ax_spec.spines.values():
        spine.set_edgecolor("#94A3B8")
        spine.set_linewidth(1.0)
    ax_spec.set_xticks([])
    ax_spec.set_yticks([])
    ax_spec.set_xlim(0, 100)
    ax_spec.set_ylim(0, 10)

    ax_spec.text(
        1.5,
        7.4,
        "A1 竖版 594×841 mm   ｜   四周留白 20 mm   ｜   12 列网格，列宽约 40.67 mm，栏距 6 mm   ｜   B1-04 见独立声景图，八节点另附原幅 PDF",
        fontsize=8.3,
        fontweight="bold",
        color=COLOR_INK,
        va="center",
    )

    swatches = [
        ("#F8FAFC", "#CBD5E1", "版面底色 #F8FAFC"),
        ("#0F172A", "#0F172A", "主标题/结构 #0F172A"),
        ("#0284C7", "#0284C7", "曲水水系 #0284C7"),
        ("#D97706", "#D97706", "浮觞/暖光 #D97706"),
        ("#DC2626", "#DC2626", "剖切/重点 #DC2626"),
        ("#7C3AED", "#7C3AED", "西南轻亭 #7C3AED"),
    ]
    for sw_idx, (sw_fill, sw_edge, sw_lbl) in enumerate(swatches):
        sx = 1.8 + sw_idx * 16.2
        ax_spec.add_patch(MplRect((sx, 1.8), 3.0, 3.0, facecolor=sw_fill, edgecolor=sw_edge, lw=1.0))
        ax_spec.text(sx + 3.8, 3.3, sw_lbl, fontsize=7.6, color=COLOR_MUTED, va="center", fontweight="bold")

    fig.savefig(out_path, dpi=200)
    plt.close(fig)
    return out_path


def main() -> None:
    scheme_name, rec_params = build_default_comparison_schemes()[0]
    eval_res = DualPeriodEvaluator(rec_params).evaluate_all(scheme_name)
    assert eval_res["ledger"]["ledger_error_m2"] == 0.0
    assert eval_res["hydraulics"]["flow_m3h"] == 216.0
    assert eval_res["kinematics"]["showcase_count"] == 19

    nodes_path = os.path.join(CURRENT_DIR, "v2_tectonic_nodes_1to20.png")
    boards_path = os.path.join(CURRENT_DIR, "v2_a1_boards_layout_preview.png")

    generate_tectonic_nodes_figure(nodes_path)
    generate_a1_layout_figure(boards_path)

    print(f"[OK] Generated {nodes_path} ({os.path.getsize(nodes_path)} bytes)")
    print(f"[OK] Generated {boards_path} ({os.path.getsize(boards_path)} bytes)")


if __name__ == "__main__":
    main()
