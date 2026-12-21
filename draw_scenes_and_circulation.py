# -*- coding: utf-8 -*-
"""
draw_scenes_and_circulation.py
同济建筑系大二设计作业「流觞曲水」第二版 —— 场景剖透视 + 到达流线图

输出（200 DPI，与本脚本同目录）：
  1. v2_scene1_peak_cascade.png      场景一：课间 10 分钟 · 东石桥北栏与跌水视线（沿 y = bridge_center_y 东西向剖透视）
  2. v2_scene2_offpeak_reading.png   场景二：上课平峰 · 一级临池看主展与浮觞（沿 x = 12.3 南北向剖透视）
  3. v2_circulation_and_widths.png   到达方向、连续通行带与净宽（平面）

所有场地几何/标高/数值均从 liushang_core 的 API 与 SiteParameters 读取（推荐方案 = build_default_comparison_schemes()
中名称以 "V2-A" 开头的一组）；只有人体尺寸、配色、剖切位置 x = 15.0、栏杆高度等绘图常量写在本文件内。
运行：C:/Users/abc/anaconda3/python.exe draw_scenes_and_circulation.py
"""
import math
import os
import sys

import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Circle, Patch, Polygon, Rectangle

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import liushang_core as lc  # noqa: E402

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "DejaVu Sans"]
plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["axes.unicode_minus"] = False

DPI = 200
INCH_M = 0.0254

# ------------------------------------------------------------------ 绘图常量（非场地坐标）
SECTION_X = lc.SECTION_AA_X   # 与 A-A 同站（池心 12.30，R12 起不随主展柜心）
SHOULDER_W = 0.45           # 人体肩宽 (m)
EYE_BELOW_TOP = 0.15        # 眼点低于头顶 (m)：站姿 1.70 m 时眼高 1.55 m
EYE_H_STAND = 1.55
EYE_H_WHEELCHAIR = 1.15
from r9_details import clearance, profile, north_projection
import display_boards
COL_TOP = 3.05              # 檐廊柱顶 / 檐口高度（示意）
WALL_TOP_S2 = 4.00          # C 楼外墙示意高度

C_WATER = "#8ec5ea"
C_WATER_DK = "#4a90c2"
C_POCHE = "#7d8084"
C_POCHE_HATCH = "#aeb2b6"
C_WALL = "#ece8e1"
C_COL = "#d3ccbd"
C_BRIDGE = "#8a6f5e"
C_SHOW = "#e0a93b"
C_RED = "#c62828"

PEOPLE = ["#2c3e50", "#3b4f63", "#4b5d6e", "#34495e", "#445566", "#2f3f50"]


# ------------------------------------------------------------------ 通用工具
def recommended_params():
    for name, prm in lc.build_default_comparison_schemes():
        if name.startswith("V2-A"):
            return name, prm
    raise RuntimeError("build_default_comparison_schemes() 中找不到以 V2-A 开头的推荐方案")


def _ellipse(cx, cy, rx, ry, n=30):
    t = np.linspace(0.0, 2.0 * np.pi, n, endpoint=False)
    return [(cx + rx * math.cos(a), cy + ry * math.sin(a)) for a in t]


def _poly(ax, pts, fc, z, ec=None, lw=0.0, **kw):
    ax.add_patch(Polygon(np.asarray(pts, float), closed=True, fc=fc, ec=ec or fc, lw=lw,
                         zorder=z, joinstyle="round", **kw))


def _limb(p0, p1, w):
    """两点之间宽 w 的四边形（手臂）。"""
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    n = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / n * w / 2.0, dx / n * w / 2.0
    return [(p0[0] + nx, p0[1] + ny), (p1[0] + nx, p1[1] + ny), (p1[0] - nx, p1[1] - ny), (p0[0] - nx, p0[1] - ny)]


def person_front(ax, x, z0, H=1.70, color="#2c3e50", backpack=False, lean_deg=0.0, rest_z=None, z=30):
    """正/背视人体剪影（肩宽 0.45 m，按真实尺寸）。返回眼点 (x, z)。"""
    hw = SHOULDER_W / 2.0
    cs = math.cos(math.radians(lean_deg))
    pivot = 0.5 * H

    def T(u, v):
        vv = v if v <= pivot else pivot + (v - pivot) * cs
        return (x + u, z0 + vv)

    def poly(pts, col=color, zz=z):
        _poly(ax, [T(u, v) for u, v in pts], col, zz)

    f = lambda a: a * H  # noqa: E731
    poly([(-0.185, f(.50)), (-0.010, f(.50)), (-0.030, 0.0), (-0.150, 0.0)])
    poly([(0.185, f(.50)), (0.010, f(.50)), (0.030, 0.0), (0.150, 0.0)])
    poly([(-hw, f(.815)), (hw, f(.815)), (hw - 0.035, f(.53)), (0.19, f(.49)), (-0.19, f(.49)), (-hw + 0.035, f(.53))])
    poly([(-0.045, f(.80)), (0.045, f(.80)), (0.040, f(.865)), (-0.040, f(.865))])
    poly(_ellipse(0.0, f(.935), 0.080, f(.065)))
    for sgn in (-1, 1):
        sh = T(sgn * (hw - 0.01), f(.795))
        if rest_z is not None:
            hand = (x + sgn * 0.17, rest_z)
        else:
            hand = T(sgn * (hw + 0.05), f(.46))
        _poly(ax, _limb(sh, hand, 0.075), color, z)
    if backpack:
        dark = "#8d3b2f"
        poly([(-0.17, f(.79)), (0.17, f(.79)), (0.185, f(.52)), (-0.185, f(.52))], dark, z + 1)
        poly([(-0.17, f(.79)), (-0.12, f(.79)), (-0.10, f(.50)), (-0.15, f(.50))], "#5f2a22", z + 1)
        poly([(0.12, f(.79)), (0.17, f(.79)), (0.15, f(.50)), (0.10, f(.50))], "#5f2a22", z + 1)
    return T(0.0, H - EYE_BELOW_TOP)


def person_side(ax, y, z0, H=1.70, facing=1, color="#2c3e50", book=False, z=30):
    """侧视人体剪影，facing=+1 朝右。返回眼点。"""
    s = facing

    def T(u, v):
        return (y + s * u, z0 + v)

    def poly(pts, col=color, zz=z):
        _poly(ax, [T(u, v) for u, v in pts], col, zz)

    f = lambda a: a * H  # noqa: E731
    poly([(-0.070, 0.075), (0.075, 0.075), (0.085, f(.50)), (-0.095, f(.50))])
    poly([(-0.070, 0.0), (0.190, 0.0), (0.190, 0.05), (0.070, 0.080), (-0.070, 0.080)])
    poly([(-0.115, f(.49)), (0.105, f(.49)), (0.125, f(.80)), (0.070, f(.83)), (-0.090, f(.82))])
    poly([(-0.020, f(.80)), (0.060, f(.80)), (0.055, f(.87)), (-0.015, f(.87))])
    poly(_ellipse(0.025, f(.935), 0.095, f(.065)))
    if book:
        poly(_limb((0.02, f(.79)), (0.27, f(.62)), 0.075))
        poly([(0.23, f(.64)), (0.37, f(.60)), (0.38, f(.67)), (0.25, f(.70))], "#e8d8a8")
    else:
        poly(_limb((0.0, f(.79)), (0.03, f(.47)), 0.075))
    return T(0.07, H - EYE_BELOW_TOP)


def wheelchair_user(ax, y, z0, facing=1, color="#2c3e50", z=30):
    """侧视轮椅使用者（坐姿眼高 1.15 m）。返回眼点。"""
    s = facing

    def T(u, v):
        return (y + s * u, z0 + v)

    def poly(pts, col=color, zz=z):
        _poly(ax, [T(u, v) for u, v in pts], col, zz)

    poly([(-0.22, 0.48), (-0.04, 0.50), (0.03, 0.96), (-0.16, 0.98)])           # 躯干
    poly([(-0.09, 0.95), (-0.01, 0.95), (0.0, 1.0), (-0.08, 1.0)])               # 颈
    poly(_ellipse(-0.045, 1.08, 0.090, 0.115))                                    # 头
    poly([(-0.20, 0.47), (0.30, 0.47), (0.30, 0.58), (-0.15, 0.60)])             # 大腿
    poly([(0.24, 0.52), (0.36, 0.52), (0.40, 0.14), (0.29, 0.14)])               # 小腿
    poly([(0.29, 0.14), (0.52, 0.14), (0.52, 0.21), (0.29, 0.21)])               # 脚
    poly(_limb((-0.06, 0.92), (0.10, 0.60), 0.07))                                # 手臂
    cx, cz = T(-0.05, 0.30)
    ax.add_patch(Circle((cx, cz), 0.30, fill=False, ec="#1b1b1b", lw=1.5, zorder=z + 1))
    ax.add_patch(Circle((cx, cz), 0.03, fc="#1b1b1b", ec="#1b1b1b", zorder=z + 1))
    kx, kz = T(0.46, 0.075)
    ax.add_patch(Circle((kx, kz), 0.075, fc="#1b1b1b", ec="#1b1b1b", zorder=z + 1))
    segs = [((-0.24, 0.46), (0.34, 0.46)), ((-0.24, 0.46), (-0.30, 0.98)), ((-0.30, 0.98), (-0.42, 0.98)),
            ((0.34, 0.46), (0.40, 0.14)), ((0.40, 0.14), (0.52, 0.14))]
    for (u0, v0), (u1, v1) in segs:
        p0, p1 = T(u0, v0), T(u1, v1)
        ax.plot([p0[0], p1[0]], [p0[1], p1[1]], color="#1b1b1b", lw=1.4, zorder=z + 1, solid_capstyle="round")
    return T(0.02, EYE_H_WHEELCHAIR)


def level_flag(ax, x_tri, z_val, text, color="#222222", size=8.5, z=60):
    """标高符号（向下三角 + 文字）。"""
    _poly(ax, [(x_tri - 0.14, z_val + 0.22), (x_tri + 0.14, z_val + 0.22), (x_tri, z_val)], "white", z, ec=color, lw=0.8)
    ax.plot([x_tri - 0.2, x_tri + 0.2], [z_val, z_val], color=color, lw=0.8, zorder=z)
    ax.text(x_tri + 0.30, z_val + 0.02, text, fontsize=size, color=color, va="center", ha="left", zorder=z)


def datum_line(ax, x0, x1, z_val, z=3):
    ax.plot([x0, x1], [z_val, z_val], color="#8a8a8a", lw=0.6, ls=(0, (1, 3)), alpha=0.8, zorder=z)


def scale_bar(ax, x0, z0, scale, length_m, seg_m, text_size=8, z=70, bg=True):
    n = int(round(length_m / seg_m))
    if bg:
        ax.add_patch(Rectangle((x0 - 0.35, z0 - 0.30), length_m + 1.25, 0.95, fc="white", ec="none", alpha=0.85, zorder=z - 1))
    for i in range(n):
        ax.add_patch(Rectangle((x0 + i * seg_m, z0), seg_m, 0.14, fc="black" if i % 2 == 0 else "white",
                               ec="black", lw=0.7, zorder=z))
        ax.text(x0 + i * seg_m, z0 - 0.08, f"{i * seg_m:g}", fontsize=text_size, ha="center", va="top", zorder=z)
    ax.text(x0 + n * seg_m, z0 - 0.08, f"{length_m:g} m", fontsize=text_size, ha="center", va="top", zorder=z)
    ax.text(x0, z0 + 0.22, f"比例尺 {scale}", fontsize=text_size + 1, ha="left", va="bottom", fontweight="bold", zorder=z)


def nappe(ax, jet, z=6):
    """以额定冲出上缘为基准，水舌随下落加速而收薄。"""
    t = np.linspace(0.0, 1.0, 24)
    xw, throw = jet["lip_x"], jet["throw_m"]
    z_up, z_dn = jet["lip_top_z"], jet["tail_z"]
    xs = xw - throw * t
    slope = 2 * (z_up - z_dn) * t / throw
    zs = z_up - (z_up - z_dn) * t ** 2
    top = list(zip(xs, zs))
    dz = jet["thickness_m"] / (1 + slope*slope)
    low = list(zip((xs + dz*slope)[::-1], (zs - dz)[::-1]))
    _poly(ax, top + low, "#b9defa", z, ec=C_WATER_DK, lw=0.7, alpha=0.95)
    sx = xw - throw
    ax.add_patch(Circle((sx - 0.02, z_dn + 0.04), 0.07, fc="white", ec="none", alpha=0.9, zorder=z + 1))
    ax.add_patch(Circle((sx - 0.14, z_dn + 0.03), 0.05, fc="white", ec="none", alpha=0.9, zorder=z + 1))


def fig_header(fig, title, subtitle, fig_w, fig_h):
    fig.text(0.5, 1 - 0.28 / fig_h, title, fontsize=19, fontweight="bold", ha="center", va="center")
    fig.text(0.5, 1 - 0.62 / fig_h, subtitle, fontsize=10.5, color="#444444", ha="center", va="center")


def info_box(fig, x_frac, y_frac, lines, fontsize=10.5):
    fig.text(x_frac, y_frac, "\n".join(lines), fontsize=fontsize, ha="left", va="bottom", linespacing=1.55,
             bbox=dict(boxstyle="round,pad=0.7", fc="#f7f7f2", ec="#555555", lw=0.9))


# ================================================================== 场景一
def build_scene1(p, res, out_path):
    site = lc.SiteGeometryBuilder(p)
    ground = lc.GroundElementsModel(p)
    track = lc.ShowcaseTrackModel(p)
    dp, kin, el = res["dual_period"], res["kinematics"], res["elements"]

    lines = site.get_step_polylines()
    xe3, xe2, xe1, xe0 = (lines[k][1][0] for k in ("E3", "E2", "E1", "E0"))
    weirs = site.get_weir_x_positions()                 # [E1, E2, E3] 东臂 x
    d = p.total_drop_m / 3.0
    z3, z2, z1 = 0.0, -d, -2.0 * d
    zw, zb = p.pool_water_z, p.pool_bottom_z
    bridge = ground.build_east_bridge()
    stairs = ground.build_east_bridge_stairs()
    x_site = p.site_length_x
    y_cut = p.bridge_center_y
    deck = bridge.zmax

    SCALE = 50
    FIG_W, FIG_H = 16.0, 7.3
    AX_L, AX_B, AX_W, AX_H = 1.0, 1.8, 13.6, 4.5     # 英寸
    m_per_in = SCALE * INCH_M
    x_hi = x_site + 2.75
    x_lo = x_hi - AX_W * m_per_in
    z_lo = zb - 0.55
    z_hi = z_lo + AX_H * m_per_in

    fig = plt.figure(figsize=(FIG_W, FIG_H), dpi=DPI)
    ax = fig.add_axes([AX_L / FIG_W, AX_B / FIG_H, AX_W / FIG_W, AX_H / FIG_H])
    ax.set_xlim(x_lo, x_hi)
    ax.set_ylim(z_lo, z_hi)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.add_patch(Rectangle((x_lo, z_lo), x_hi - x_lo, z_hi - z_lo, fc="#fbfbf8", ec="#999999", lw=0.8, zorder=0))

    # --- 背景：C 楼檐廊立面（y = colonnade_face_y）
    ax.add_patch(Rectangle((x_lo, zb), x_site - x_lo, COL_TOP + 0.22 - zb, fc=C_WALL, ec="none", zorder=1))
    x_c0 = 0.5 * (x_site - (p.colonnade_columns - 1) * p.column_spacing)
    for i in range(p.colonnade_columns):
        xc = x_c0 + i * p.column_spacing
        if x_lo - 0.3 < xc < x_site + 0.3:
            ax.add_patch(Rectangle((xc - 0.2, 0.0), 0.4, COL_TOP, fc=C_COL, ec="#b3ab9a", lw=0.6, zorder=2))
    ax.add_patch(Rectangle((x_lo, COL_TOP), x_site - x_lo + 0.25, 0.22, fc="#9b9285", ec="#6f685c", lw=0.6, zorder=2))
    ax.text(x_lo + 0.25, COL_TOP + 0.30, "C 楼檐廊立面（柱位示意）", fontsize=7.5, color="#6f685c", va="bottom", zorder=3)

    # --- 标高虚线
    for zv in (deck, z3, z2, z1, zw, zb):
        datum_line(ax, x_lo, x_hi - 2.15, zv)

    # --- 水池水面与池底
    ax.add_patch(Rectangle((x_lo, zb), xe3 - x_lo, zw - zb, fc=C_WATER, ec="none", alpha=0.85, zorder=4))
    ax.plot([x_lo, xe3], [zw, zw], color=C_WATER_DK, lw=1.2, zorder=9)

    # --- 浮出展柜（远处，y = showcase_y）
    shown = 0
    for q in track.get_all_poses(0.0):
        sw, _, sh = q.size
        if q.is_visible and x_lo - 0.4 < q.center.x < xe3 - 0.1:
            ax.add_patch(Rectangle((q.center.x - sw / 2, q.center.z - sh / 2), sw, sh, fc=C_SHOW, ec="#7a5a12", lw=0.8, zorder=7))
            shown += 1
    ax.annotate("", xy=(xe3 - 4.9, zw + 0.95), xytext=(xe3 - 2.0, zw + 0.95),
                arrowprops=dict(arrowstyle="-|>", color="#7a5a12", lw=1.2), zorder=20)
    ax.text(xe3 - 3.45, zw + 1.02, f"展柜浮出后贴水面向西漂移 v = {p.showcase_speed_mps:.2f} m/s",
            fontsize=8, color="#7a5a12", ha="center", va="bottom", zorder=20)
    ax.text(x_lo + 0.3, zw + 0.30, f"水池（水面 {zw:.2f}）· 远处浮出展柜（沿北墙 y = {track.showcase_y:.2f}）",
            fontsize=7.5, color="#2c5d85", ha="left", va="bottom", zorder=20)

    # --- 三道堰跌水（剖面后方 y ≈ cascade_center_y，水舌 + 各级水面）
    levels = [z3, z2, z1, zw]
    jets = res["hydraulics"]["nappes"]
    for jet in jets:
        nappe(ax, jet)
    for (xa, xb), zt in zip(((xe2, xe1), (xe3, xe2)), (z2, z1)):
        ax.add_patch(Rectangle((xa, zt), xb - xa, 0.05, fc=C_WATER, ec=C_WATER_DK, lw=0.5, zorder=5))
    marks = ["①", "②", "③"]
    for k, xw in enumerate(weirs):
        ax.plot([xw, xw], [levels[k], 1.48], color="#5b7c99", lw=0.7, ls=(0, (2, 2)), zorder=6)
        ax.text(xw - (0.55 if k == 0 else 0.06), 1.98 if k == 0 else 1.55, f"堰{marks[k]} x={xw:.1f}", fontsize=7.5, color="#2c5d85", ha="right", va="bottom",
                bbox=dict(fc="white", ec="none", alpha=0.8, pad=1.2), zorder=25)
    ax.text(xe2 - 0.15, 2.45, f"三道跌水位于剖面后方 y ≈ {p.cascade_center_y:.2f}（跌水区 y ≥ 7.55）", fontsize=7.5, color="#2c5d85",
            ha="center", va="bottom", zorder=25)

    # --- 剖切地面（y = bridge_center_y）：poché
    top = [(x_lo, zb), (xe3, zb), (xe3, z1), (xe2, z1), (xe2, z2), (xe1, z2),
           (xe1, z3 - p.channel_depth_h), (xe0, z3 - p.channel_depth_h), (xe0, 0.0), (x_site, 0.0)]
    z_floor = z_lo + 0.12
    ground_poly = [(x_lo, z_floor)] + top + [(x_site, z_floor)]
    ax.add_patch(Polygon(ground_poly, closed=True, fc=C_POCHE, ec="#34383c", lw=1.1, hatch="////", zorder=10))
    ax.add_patch(Polygon(ground_poly, closed=True, fc="none", ec=C_POCHE_HATCH, lw=0, hatch="////", zorder=10))
    # 池底以下混凝土
    ax.add_patch(Rectangle((x_lo, z_floor), xe3 - x_lo, zb - z_floor, fc=C_POCHE, ec="#34383c", lw=0.8, hatch="////", zorder=10))
    # 东臂水面和内岸 800 mm 检修带
    ax.add_patch(Rectangle((xe0-p.channel_width_b, z3 - p.channel_depth_h), p.channel_width_b, p.channel_depth_h, fc=C_WATER, ec=C_WATER_DK, lw=0.8, zorder=11))
    ax.add_patch(Rectangle((xe1, -.15), xe0-p.channel_width_b-xe1, .20, fc=C_POCHE, ec="#34383c", lw=.7, zorder=12))
    ax.plot([xe0-p.channel_width_b, xe0], [z3, z3], color=C_WATER_DK, lw=1.3, zorder=12)
    ax.text(0.5 * (xe1 + xe0) + 0.75, z3 - 0.07, "曲水明渠", fontsize=7.5, color="#1c4f7a", ha="center", va="center", zorder=13)
    # 场地东界
    ax.plot([x_site, x_site], [z_floor, COL_TOP + 0.3], color="#222222", lw=0.9, ls=(0, (6, 3)), zorder=14)
    ax.text(x_site + 0.08, z_lo + 0.28, f"场地东界\nx = {x_site:.1f}", fontsize=7.5, ha="left", va="bottom", zorder=14)

    for part in north_projection(p):
        ax.add_patch(Polygon(profile(part), closed=True, fc="#ce8047" if part.kind == "bridge_keystone"
                             else "#c4c7c2", ec="#34383c", lw=.65, zorder=16))
    for x in (30.08, 33.00):
        ax.add_patch(Rectangle((x, -.15), .12, .20, fc=C_POCHE, ec="#34383c", lw=.7, zorder=15))

    eye = person_front(ax, 30.45, deck, 1.70, PEOPLE[0], z=30)                   # 观景者
    person_front(ax, 31.35, deck, 1.65, PEOPLE[1], backpack=True, z=30)          # 背包学生
    person_front(ax, 32.15, deck, 1.75, PEOPLE[2], z=30)
    person_front(ax, 33.00, deck, 1.68, PEOPLE[3], z=30)   # 倚栏
    person_front(ax, xe2 + 0.23, z2, 1.70, PEOPLE[4], z=30)                      # 二级台阶
    gx = xe3 + 0.40
    person_front(ax, gx, z1, 1.75, PEOPLE[0], z=30)                              # 三人交谈
    person_front(ax, gx + 0.62, z1, 1.62, PEOPLE[5], z=30)
    person_front(ax, gx + 1.24, z1, 1.68, PEOPLE[1], z=30)
    person_front(ax, xe2 - 0.45, z1, 1.66, PEOPLE[2], z=30)                      # 一级台阶观水者
    lab = dict(fontsize=7.5, ha="center", va="bottom", color="#333333", zorder=40)
    ax.text(30.45, deck + 1.75, "观景者", **lab)
    ax.text(31.35, deck + 1.70, "背包学生", **lab)
    ax.text(32.15, deck + 1.80, "过桥者", **lab)
    ax.text(33.00, deck + 1.75, "看水者", **lab)
    ax.text(xe2 + 0.23, z2 + 1.75, "驻足者", **lab)
    ax.text(gx + 0.62, z1 + 1.80, "3 人交谈", **lab)
    ax.text(xe2 - 0.45, z1 + 1.71, "观水者", **lab)

    # 立面投影分实见与受挡两段，不把穿过北栏的目标连线画成无阻视线。
    from sightlines import first_rail_hit
    jet = jets[1]
    target = (jet["lip_x"]-jet["throw_m"]/math.sqrt(2), .5*(jet["lip_top_z"]+jet["tail_z"]))
    stop = first_rail_hit(p, (eye[0], y_cut, eye[1]), (target[0], p.cascade_center_y, target[1]))
    end = target if stop is None else (stop[0], stop[2])
    if stop is not None:
        ax.plot(*zip(end, target), color="#636363", lw=1.1, ls=(0, (3, 3)), zorder=34)
        ax.plot(*end, marker="x", ms=8, color=C_RED, mew=1.6, zorder=36)
    ax.plot(*zip(eye, end), color=C_RED, lw=1.4, zorder=35)
    ax.plot(*eye, marker="o", ms=4.5, color=C_RED, zorder=36)
    note = "望第二堰 · 北栏遮挡" if stop is not None else "望第二堰 · 栏杆未挡"
    ax.text(xe2 + .55, 1.23, note, fontsize=8.5, color=C_RED, ha="left", va="center", zorder=36,
            bbox=dict(fc="white", ec="none", alpha=0.85, pad=1.2))
    # 眼高尺寸线
    ax.annotate("", xy=(30.93, deck + EYE_H_STAND), xytext=(30.93, deck), arrowprops=dict(arrowstyle="<->", color=C_RED, lw=0.9,
                                                                                    shrinkA=0, shrinkB=0), zorder=36)
    ax.text(30.97, deck + 0.78, f"{EYE_H_STAND:.2f}", fontsize=7.5, color=C_RED, ha="left", va="center", rotation=90, zorder=36)

    # --- 标高符号（右侧）
    xt = x_site + 0.55
    level_flag(ax, xt, deck, f"{deck:+.2f}  石桥桥面")
    level_flag(ax, xt, z3, f"{z3:+.2f}  明渠水面 / 东边缘带".replace("+0.00", " 0.00"))
    level_flag(ax, xt, z2, f"{z2:+.2f}  二级台阶")
    level_flag(ax, xt, z1, f"{z1:+.2f}  一级台阶")
    level_flag(ax, xt, zw, f"{zw:+.2f}  池水面（池底 {zb:+.2f}）")
    c = clearance()
    ax.annotate(f"浅拱 50 mm 采样最低 {c['min_clearance_m']:.3f} m",
                xy=(c["at_x"], c["min_clearance_m"]), xytext=(xt+.30, -.27), fontsize=7.5,
                color="#444444", va="center", zorder=40, arrowprops=dict(arrowstyle="-", lw=.6))

    # --- 比例尺 / 剖切说明
    scale_bar(ax, x_lo + 0.5, z_hi - 1.0, "1:50", 5.0, 1.0)

    fig_header(fig, "场景一：课间 10 分钟 · 东石桥北栏与跌水视线",
               f"沿 y = {y_cut:.2f}（石桥中线）东西向剖透视，由南向北看 · 人体剪影按真实尺寸（身高 1.62–1.75 m，肩宽 {SHOULDER_W:.2f} m）· 推荐方案 V2-A", FIG_W, FIG_H)
    info_box(fig, AX_L / FIG_W, 0.30 / FIG_H, [
        "课间 10 分钟（高峰）· 模型数值",
        f"10 分钟过路人流 {dp['peak_10min_passers']} 人    峰值同时驻留 {dp['peak_simultaneous_dwell']} 人    "
        f"人均占面 {dp['peak_space_per_person_m2']:.2f} m²/人    一级参考点额定 {dp['cascade_acoustic_dba']:.1f} dB(A)（设计假设，待测）",
        f"石桥：桥面 {deck:+.2f}，东岸理论约 0.050 m，西端 {el['bridge_exit_risers']} 级 × "
        f"{el['bridge_riser_height_mm']:.0f} mm 踏步落到二级台阶（{z2:.2f}）；三道堰落差 {d:.2f} / {d:.2f} / {abs(z1 - zw):.2f} m",
        "桥栏全长 1.10 m。红线至北栏，灰虚线为被遮挡段。看三道水舌的 V4 机位在一级台阶。人流待实测。",
    ], fontsize=10)
    fig.savefig(out_path, dpi=DPI)
    plt.close(fig)
    return {"showcases_drawn": shown, "people": 9}


# ================================================================== 场景二
def build_scene2(p, res, out_path):
    site = lc.SiteGeometryBuilder(p)
    ground = lc.GroundElementsModel(p)
    track = lc.ShowcaseTrackModel(p)
    dp, kin = res["dual_period"], res["kinematics"]

    lines = site.get_step_polylines()
    y_e0, y_e1, y_e2, y_e3 = (lines[k][0][1] for k in ("E0", "E1", "E2", "E3"))   # 0.6 / 2.6 / 4.6 / 6.6
    d = p.total_drop_m / 3.0
    z3, z2, z1 = 0.0, -d, -2.0 * d
    zw, zb = p.pool_water_z, p.pool_bottom_z
    z_trench = zb - p.pool_trench_depth_m
    y_wall = p.rail_wall_y                      # 北墙（= colonnade_face_y）
    y_sc = track.showcase_y
    z_up = zw + p.height_up_m
    z_dn = zw - p.depth_down_m
    y_ts = track.trench_south_y
    _, sw_d, sw_h = track.case_size("L")
    south_boards = [b for b in ground.build_boards() if b.facing == "N"]
    board = south_boards[0] if south_boards else None

    SCALE = 50
    FIG_W, FIG_H = 15.4, 8.25
    AX_L, AX_B, AX_W, AX_H = 1.0, 1.8, 12.8, 5.5
    m_per_in = SCALE * INCH_M
    y_lo = -0.8
    y_hi = y_lo + AX_W * m_per_in
    z_lo = -2.95
    z_hi = z_lo + AX_H * m_per_in

    fig = plt.figure(figsize=(FIG_W, FIG_H), dpi=DPI)
    ax = fig.add_axes([AX_L / FIG_W, AX_B / FIG_H, AX_W / FIG_W, AX_H / FIG_H])
    ax.set_xlim(y_lo, y_hi)
    ax.set_ylim(z_lo, z_hi)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.add_patch(Rectangle((y_lo, z_lo), y_hi - y_lo, z_hi - z_lo, fc="#fbfbf8", ec="#999999", lw=0.8, zorder=0))

    y_far = p.site_depth_y
    wall_t = 0.40
    z_bot = z_trench - 0.22

    # --- C 楼外墙 + 檐廊顶板 + 柱（示意）
    ax.add_patch(Rectangle((y_far, 0.0), wall_t, WALL_TOP_S2, fc="#d9d3c6", ec="#8d8575", lw=0.9, zorder=2))
    ax.add_patch(Rectangle((y_wall - 0.2, COL_TOP), y_far - y_wall + 0.2, 0.22, fc="#9b9285", ec="#6f685c", lw=0.6, zorder=2))
    ax.add_patch(Rectangle((y_wall + 0.05, 0.0), 0.40, COL_TOP, fc=C_COL, ec="#b3ab9a", lw=0.6, zorder=2, alpha=0.9))
    ax.text(0.5 * (y_wall + y_far), COL_TOP + 0.32, "北侧檐廊（柱·顶板示意）", fontsize=8, color="#6f685c", ha="center", va="bottom")
    ax.text(y_far + wall_t / 2, WALL_TOP_S2 + 0.08, "C 楼外墙", fontsize=8, color="#6f685c", ha="center", va="bottom")

    # --- 标高虚线
    y_lab_col = y_far + wall_t + 0.30
    for zv in (z3, z2, z1, zw, zb, z_trench):
        datum_line(ax, y_lo, y_lab_col - 0.1, zv)

    # A-A 穿过阅读台西侧板。
    if board is not None:
        from r10_graphics import south_lectern_cut
        for loop in south_lectern_cut(board, SECTION_X):
            ax.add_patch(Polygon(loop, closed=True, fc="#d9bf8a", ec="#8a6d2f",
                                 lw=.9, zorder=5, alpha=.9))
        ax.text(board.ymin - 0.12, board.zmax - 0.05, f"{'竹简阅读台' if board.kind == 'lectern' else '诗牌'} H={board.zmax - board.zmin:.2f}\n（中心 x≈{0.5 * (board.xmin + board.xmax):.1f}）",
                fontsize=7.5, color="#6b5320", ha="right", va="top", zorder=6)

    # --- 水体（池 + 轨槽）
    ax.add_patch(Rectangle((p.pool_south_y, zb), y_wall - p.pool_south_y, zw - zb, fc=C_WATER, ec="none", alpha=0.85, zorder=4))
    ax.add_patch(Rectangle((y_ts, z_trench), y_wall - y_ts, zb - z_trench, fc=C_WATER, ec="none", alpha=0.55, zorder=4))
    ax.plot([p.pool_south_y, y_wall], [zw, zw], color=C_WATER_DK, lw=1.3, zorder=9)
    # 明渠
    ax.add_patch(Rectangle((y_e0, z3 - p.channel_depth_h), y_e1 - y_e0, p.channel_depth_h, fc=C_WATER, ec=C_WATER_DK, lw=0.8, zorder=11))
    ax.plot([y_e0, y_e1], [z3, z3], color=C_WATER_DK, lw=1.3, zorder=12)

    # --- 轨槽内展柜与 R11 L 型支架（上轨 / 下轨），y = showcase_y：滑车在水下导轨上，
    # 水平臂在 zc − bracket_drop_m 处伸到柜下，立臂穿水托柜底（不再是柜高处的刀臂）。
    for zc, lbl in ((z_up, "up"), (z_dn, "dn")):
        zr = zc - track.bracket_drop_m
        ax.plot([y_wall - track.CARRIAGE_Y[0], y_sc, y_sc], [zr, zr, zc - sw_h / 2], color="#555555", lw=2.0,
                zorder=8, solid_capstyle="butt")
        ax.add_patch(Rectangle((track.wall_back_y - track.CARRIAGE_Y[0], zr - track.CARRIAGE_HALF_H),
                               track.CARRIAGE_Y[0] - track.CARRIAGE_Y[1], 2 * track.CARRIAGE_HALF_H,
                               fc="#333333", ec="#333333", zorder=8))   # 墙面滑车（水下）
        ax.add_patch(Rectangle((y_sc - sw_d / 2, zc - sw_h / 2), sw_d, sw_h, fc=C_SHOW, ec="#7a5a12", lw=1.0, zorder=8 if lbl == "up" else 7,
                               ls="-" if lbl == "up" else (0, (3, 2))))
    # --- 剖切地面 poché（x = SECTION_X）
    prof = [(y_lo, z_bot), (y_lo, 0.0), (y_e0, 0.0), (y_e0, z3 - p.channel_depth_h), (y_e1, z3 - p.channel_depth_h),
            (y_e1, z2), (y_e2, z2), (y_e2, z1), (p.pool_south_y, z1), (p.pool_south_y, zb), (y_ts, zb), (y_ts, z_trench),
            (y_wall, z_trench), (y_wall, 0.0), (y_far + wall_t, 0.0), (y_far + wall_t, z_bot)]
    ax.add_patch(Polygon(prof, closed=True, fc=C_POCHE, ec="#34383c", lw=1.1, hatch="////", zorder=10))
    from water_detail import curbs
    for _, (xa, xb, ya, yb, bottom, top) in curbs(p):
        if xa <= SECTION_X <= xb:
            ax.add_patch(Rectangle((ya, bottom), yb-ya, top-bottom,
                                   fc="#9a8c75", ec="#534d42", lw=.6, zorder=14))
    from r10_graphics import zun_section
    from channel_banks import sections
    station = np.array(list(sections(p, p.channel_width_b)))
    for a, b in ((y_e0, np.interp(SECTION_X, station[:, 0], station[:, 1])),
                 (np.interp(SECTION_X, station[:, 0], station[:, 2]), y_e1)):
        if b-a > .001:
            ax.add_patch(Rectangle((a, -.15), b-a, .20, fc="#9a8c75", ec="#534d42", lw=.6, zorder=14))
    zun_section(ax, p.zun_y, zb, layer=18)
    ax.text(p.zun_y, -.58, "主展柜", ha="center", va="bottom", fontsize=8, color="#705034", zorder=22)
    # --- 人物（侧视，朝北）
    pw = 5.95
    eye_w = wheelchair_user(ax, pw, z1, 1, PEOPLE[3], z=30)
    eye_r1 = person_side(ax, 4.75, z1, 1.70, 1, PEOPLE[0], book=True, z=30)
    eye_r2 = person_side(ax, 5.20, z1, 1.62, 1, PEOPLE[2], z=30)
    person_side(ax, 3.73, z2, 1.70, -1, PEOPLE[1], book=True, z=30)
    person_side(ax, 4.27, z2, 1.62, 1, PEOPLE[4], z=30)
    lab = dict(fontsize=7.5, ha="center", va="bottom", color="#333333", zorder=40)
    ax.text(4.75, z1 + 1.80, "慢读者", **lab)
    ax.text(3.67, z2 + 1.80, "慢读者", **lab)
    ax.text(4.30, z2 + 1.72, "观展者", **lab)
    ax.text(pw + 0.55, z1 + 1.40, "轮椅使用者\n眼高 1.15 m", **lab)

    # --- 轮椅使用者视线（俯角用 atan 计算）
    from zun_display import levels as main_levels
    tgt = (p.zun_y, main_levels(p)["exhibit_centre"])
    dy, dz = tgt[0] - eye_w[0], eye_w[1] - tgt[1]
    ang_w = math.degrees(math.atan2(dz, dy))
    ax.annotate("", xy=tgt, xytext=eye_w, arrowprops=dict(arrowstyle="-|>", color=C_RED, lw=1.5, ls=(0, (5, 3)), shrinkA=0, shrinkB=0,
                                                         mutation_scale=14), zorder=35)
    ax.plot([eye_w[0], tgt[0]], [eye_w[1], eye_w[1]], color=C_RED, lw=0.8, ls=":", zorder=35)
    # 俯角弧
    r_arc = 1.15
    th = np.linspace(0.0, -math.radians(ang_w), 24)
    ax.plot(eye_w[0] + r_arc * np.cos(th), eye_w[1] + r_arc * np.sin(th), color=C_RED, lw=1.0, zorder=35)
    ax.text(eye_w[0] + 1.45, eye_w[1] + 0.10, f"俯角 {ang_w:.1f}°", fontsize=9.5, color=C_RED, ha="left", va="bottom", fontweight="bold",
            bbox=dict(fc="white", ec="none", alpha=0.9, pad=1.5), zorder=36)
    # 站姿读者视线（对照）
    dy2, dz2 = tgt[0] - eye_r2[0], eye_r2[1] - tgt[1]
    ang_s = math.degrees(math.atan2(dz2, dy2))

    # --- 标注：展柜 / 轨槽
    ax.text(y_sc + 0.38, z_up + 0.10, f"上轨展柜 z = {z_up:.2f}\n（水面 +{p.height_up_m:.2f}）", fontsize=8, color="#7a5a12", ha="left", va="bottom", zorder=40)
    wbox = dict(fc="white", ec="none", alpha=0.9, pad=1.2)
    ax.text(y_ts - 0.15, z_dn, f"下轨展柜 z = {z_dn:.2f}（水面 −{p.depth_down_m:.2f}，水下回程）", fontsize=8, color="#7a5a12", ha="right", va="center", zorder=40, bbox=wbox)
    ax.text(y_ts - 0.15, z_trench + 0.02, f"北墙轨槽（池底重做）槽底 {z_trench:.2f} = 池底 {zb:.2f} − {p.pool_trench_depth_m:.2f}", fontsize=8, color="#222222",
            ha="right", va="center", zorder=40, bbox=wbox)
    ax.text(y_wall - 0.08, 0.35, "北墙 y = %.2f" % y_wall, fontsize=7.5, rotation=90, ha="right", va="bottom", color="#555555", zorder=40)

    # --- 水平尺寸链
    zc_chain = z_lo + 0.28
    pts = [0.0, y_e0, y_e1, y_e2, y_e3, y_wall, y_far]
    names = ["南边缘带", "明渠", "二级台阶", "一级台阶", "水池", "檐廊"]
    for a, b, nm in zip(pts[:-1], pts[1:], names):
        ax.annotate("", xy=(a, zc_chain), xytext=(b, zc_chain), arrowprops=dict(arrowstyle="<->", lw=0.8, color="#333333", shrinkA=0, shrinkB=0), zorder=40)
        ax.plot([a, a], [zc_chain - 0.1, zc_chain + 0.1], color="#333333", lw=0.8, zorder=40)
        ax.text(0.5 * (a + b), zc_chain + 0.07, f"{nm} {b - a:.2f}", fontsize=8, ha="center", va="bottom", zorder=40)
    ax.plot([y_far, y_far], [zc_chain - 0.1, zc_chain + 0.1], color="#333333", lw=0.8, zorder=40)

    # --- 标高符号
    xt = y_lab_col
    for zv, txt in ((z3, " 0.00  明渠水面/檐廊"), (z2, f"{z2:+.2f}  二级台阶"), (z1, f"{z1:+.2f}  一级台阶"),
                    (zw, f"{zw:+.2f}  池水面（池底 {zb:+.2f}）"), (z_trench, f"{z_trench:+.2f}  轨槽底")):
        level_flag(ax, xt, zv, txt, size=8)

    # --- 比例尺 / 剖切说明
    scale_bar(ax, y_lo + 0.6, z_hi - 1.0, "1:50", 5.0, 1.0)

    fig_header(fig, "场景二：上课平峰 · 一级临池看主展与浮觞",
               f"沿 x = {SECTION_X:.1f} 南北向剖透视，由东向西看（左南右北）· y 从 0 到 {p.site_depth_y:.1f} · 轮椅使用者坐姿眼高 {EYE_H_WHEELCHAIR:.2f} m · 推荐方案 V2-A", FIG_W, FIG_H)
    info_box(fig, AX_L / FIG_W, 0.30 / FIG_H, [
        "上课平峰 · 模型数值",
        f"平峰同时驻留 {dp['offpeak_simultaneous_dwell']} 人    单柜阅读停留 {kin['reading_dwell_sec']:.1f} s    "
        f"6 分钟参观可览 {dp['exhibits_viewed_per_6min_visit']} 个展柜    展柜 / 池水流速比 {kin['speed_ratio_vs_pool_water']:.3f}",
        f"轮椅使用者（一级台阶 {z1:.2f}）看主展品，水平距离 {dy:.2f} m，高差 {dz:.2f} m，俯角 = atan({dz:.2f} / {dy:.2f}) = {ang_w:.1f}°（站姿读者 {ang_s:.1f}°）",
        "注：人流数为模型假设值，待现场两时段实测替换。",
    ], fontsize=10)
    fig.savefig(out_path, dpi=DPI)
    plt.close(fig)
    return {"wheelchair_angle_deg": round(ang_w, 1), "standing_angle_deg": round(ang_s, 1), "dy": round(dy, 2), "dz": round(dz, 2)}


# ================================================================== 流线图
def _route(ax, pts, color, lw=2.8, ls="-", z=30, head=True):
    xs, ys = zip(*pts)
    n = len(pts)
    ax.plot(xs[:n - 1], ys[:n - 1], color=color, lw=lw, ls=ls, zorder=z, solid_capstyle="round", solid_joinstyle="round")
    ax.annotate("", xy=pts[-1], xytext=pts[-2], arrowprops=dict(arrowstyle="-|>", color=color, lw=lw, mutation_scale=18,
                                                              shrinkA=0, shrinkB=0, ls=ls), zorder=z)


def _hdim(ax, x1, x2, y, text, ty=None, color="#111111", size=8, ha="center", tx=None):
    ax.annotate("", xy=(x1, y), xytext=(x2, y), arrowprops=dict(arrowstyle="<->", lw=0.9, color=color, shrinkA=0, shrinkB=0), zorder=50)
    for xx in (x1, x2):
        ax.plot([xx, xx], [y - 0.18, y + 0.18], color=color, lw=0.9, zorder=50)
    if text:
        ax.text(0.5 * (x1 + x2) if tx is None else tx, y + (0.28 if ty is None else ty), text, fontsize=size, color=color, ha=ha, va="bottom", zorder=51,
                bbox=dict(fc="white", ec="none", alpha=0.85, pad=1.0))


def _vdim(ax, x, y1, y2, text, tx=None, color="#111111", size=8, ha="left"):
    ax.annotate("", xy=(x, y1), xytext=(x, y2), arrowprops=dict(arrowstyle="<->", lw=0.9, color=color, shrinkA=0, shrinkB=0), zorder=50)
    for yy in (y1, y2):
        ax.plot([x - 0.18, x + 0.18], [yy, yy], color=color, lw=0.9, zorder=50)
    if text:
        ax.text(x + 0.28 if tx is None else tx, 0.5 * (y1 + y2), text, fontsize=size, color=color, ha=ha, va="center", zorder=51,
                bbox=dict(fc="white", ec="none", alpha=0.85, pad=1.0))


def build_circulation(p, res, out_path):
    site = lc.SiteGeometryBuilder(p)
    ground = lc.GroundElementsModel(p)
    el = res["elements"]
    zones = site.build_zones()
    lines = site.get_step_polylines()
    e0, e1, e2, e3 = lines["E0"], lines["E1"], lines["E2"], lines["E3"]
    w_landing, w_flight = ground.build_west_stair_segments()
    w_steps = ground.build_west_stair_steps()
    wsd = ground.west_stair_design()
    stairs = ground.build_east_bridge_stairs()
    bridge = ground.build_east_bridge()
    pavs = ground.build_pavilions()
    boards = ground.build_boards()
    basin = ground.build_ne_mirror_basin()
    weirs = site.get_weir_x_positions()
    x_site, y_site = p.site_length_x, p.site_depth_y

    X0, X1, Y0, Y1 = -4.8, 41.6, -2.2, 15.4
    FIG_W, FIG_H = 17.0, 8.5
    AX_L, AX_W = 0.55, 15.9
    AX_H = AX_W * (Y1 - Y0) / (X1 - X0)
    AX_B = 1.8
    ratio = (X1 - X0) / (AX_W * INCH_M)

    fig = plt.figure(figsize=(FIG_W, FIG_H), dpi=DPI)
    ax = fig.add_axes([AX_L / FIG_W, AX_B / FIG_H, AX_W / FIG_W, AX_H / FIG_H])
    ax.set_xlim(X0, X1)
    ax.set_ylim(Y0, Y1)
    ax.set_aspect("equal")
    ax.axis("off")

    fc = {"pool": "#9ccbea", "tier3_channel": "#b4d9ef", "tier2_view": "#dcefd2", "tier1_view": "#c6e4bb",
          "colonnade": "#f4e1c6", "south_edge": "#e3e3e3", "east_edge": "#e9dcc5", "sw_corner": "#dcdcdc"}
    for zn in zones:
        ax.add_patch(Polygon(zn.vertices_xy, closed=True, fc=fc.get(zn.key, "#eeeeee"), ec="#8a8a8a", lw=0.7, zorder=2))
    ax.add_patch(Rectangle((0, 0), x_site, y_site, fc="none", ec="#222222", lw=1.2, zorder=3))

    import r10_graphics as graphics
    graphics.banks(ax, p)
    graphics.zun_plan(ax, p, label=False)
    graphics.case_plan(ax, p, z=6)
    tx = dict(fontsize=7.5, color="#333333", ha="center", va="center", zorder=8)
    ax.text(19.4, .30, "第三级 · 七矶曲岸  净宽 ≥1.18", **tx)
    ax.text(20.0, 3.6, f"第二级台阶 · 观赏区 {-p.total_drop_m / 3:.2f}", **tx)
    ax.text(20.0, 5.6, f"第一级台阶 · 观赏区 {-2 * p.total_drop_m / 3:.2f}", **tx)
    ax.text(13.0, 9.67, f"三档 19 柜 + 柱跨主展柜（水面 {p.pool_water_z:.2f}）", fontsize=9, color="#1c4f7a", ha="center", va="center", zorder=8)
    ax.text(3.0, 12.45, "北侧檐廊 0.00", fontsize=8, color="#7a5a22", ha="center", va="center", zorder=8)
    ax.text(x_site - 0.3, 3.0, "东边缘带", fontsize=7, color="#555", rotation=90, ha="center", va="center", zorder=8)
    ax.text(0.45, 0.33, "南边缘带", fontsize=6.5, color="#555", ha="left", va="center", zorder=8)

    # 三道堰（跌水区 y 7.55–9.55）
    for k, xw in enumerate(weirs):
        ax.plot([xw, xw], [7.55, 9.55], color="#1565c0", lw=1.6, zorder=9)
    ax.text(0.5 * (weirs[0] + weirs[-1]), 8.55, "三道堰跌水 ①②③", fontsize=7.5, color="#0d47a1", ha="center", va="center", zorder=9,
            bbox=dict(fc="white", ec="none", alpha=0.8, pad=1.0))

    # 地面要素
    for pv in pavs:
        ax.add_patch(Rectangle((pv.xmin, pv.ymin), pv.xmax - pv.xmin, pv.ymax - pv.ymin, fc="#5d6d7e", ec="#2c3e50", lw=0.8, alpha=0.9, zorder=9))
    for bd in boards:
        ax.add_patch(Rectangle((bd.xmin, bd.ymin), bd.xmax - bd.xmin, bd.ymax - bd.ymin, fc="#b9770e", ec="#7e5109", lw=0.8, zorder=9))
    lift = ground.build_west_lift()
    ax.add_patch(Rectangle((lift.xmin, lift.ymin), lift.xmax-lift.xmin, lift.ymax-lift.ymin,
                           fc="#acf0e2", ec="#204c4a", zorder=9))
    for board in display_boards.boards(p):
        ax.add_patch(Polygon(board.footprint(), fc="#9a522c", zorder=10))
    for rp in [w_landing] + w_steps:
        ax.add_patch(Rectangle((rp.xmin, rp.ymin), rp.xmax - rp.xmin, rp.ymax - rp.ymin, fc="#fbeeb4", ec="#9a7d0a", lw=0.8, zorder=9))
    ax.text(w_flight.xmax + 0.25, 0.5 * (w_flight.ymin + w_flight.ymax), "%d级↓" % wsd["risers"], fontsize=7.5, color="#7d6608",
            ha="left", va="center", zorder=10, bbox=dict(fc="white", ec="none", alpha=0.85, pad=0.8))
    for st in stairs:
        ax.add_patch(Rectangle((st.xmin, st.ymin), st.xmax - st.xmin, st.ymax - st.ymin, fc="#cfcfcf", ec="#6b6b6b", lw=0.7, zorder=9))
    ax.add_patch(Rectangle((bridge.xmin, bridge.ymin), bridge.xmax - bridge.xmin, bridge.ymax - bridge.ymin, fc="#a1887f", ec="#4e342e", lw=1.2, zorder=10))
    ax.text(0.5 * (bridge.xmin + bridge.xmax), bridge.ymin - 0.33, f"石桥 {deck_str(bridge.zmax)}", fontsize=7.5, color="#4e342e", ha="center", va="center", zorder=11)
    ax.add_patch(Rectangle((basin.xmin, basin.ymin), basin.xmax - basin.xmin, basin.ymax - basin.ymin, fc="#80deea", ec="#006064", lw=1.0, alpha=0.8, zorder=9))
    ax.text(0.5 * (basin.xmin + basin.xmax) - 2.0, 0.5 * (basin.ymin + basin.ymax), "东北镜池", fontsize=7, color="#004d40", ha="center", va="center", zorder=11)

    # 活动边界：观赏区（二级 + 一级）外轮廓粗线
    outline = [e1[0], e1[1], e1[2], e2[2], e3[2], e3[1], e3[0], e2[0], e1[0]]
    ox, oy = zip(*outline)
    ax.plot(ox, oy, color="#1b5e20", lw=3.2, zorder=20, solid_joinstyle="round")

    # --- 流线
    col_mid = 0.5 * (p.colonnade_face_y + y_site)
    y_through = col_mid + 0.42
    y_route = col_mid - 0.40
    x_band = 0.5 * (e0[2][0] + x_site)
    y_br = p.bridge_center_y
    stair_end = min(st.xmin for st in stairs)
    east_entry = x_site + 3.9
    _route(ax, [(0.35, y_through), (x_site - 0.35, y_through)], "#e65100", lw=3.4, z=28)
    ax.annotate("", xy=(0.35, y_through), xytext=(2.2, y_through), arrowprops=dict(arrowstyle="-|>", color="#e65100", lw=3.4, mutation_scale=18), zorder=28)
    ax.text(19.0, y_through + 0.62, f"檐廊东西贯通带  净宽 {p.colonnade_width:.2f} m", fontsize=8.5, color="#bf360c", ha="center", va="center", zorder=29,
            fontweight="bold", bbox=dict(fc="white", ec="none", alpha=0.85, pad=1.0))
    _route(ax, [(east_entry, y_route), (x_band, y_route), (x_band, y_br), (stair_end - 0.35, y_br)], "#1565c0", lw=3.0, z=30)
    ax.text(east_entry + 0.25, y_route, "东入口", fontsize=10, color="#0d47a1", ha="left", va="center", fontweight="bold", zorder=31)
    w_cx = 0.5 * (w_flight.xmin + w_flight.xmax)
    w_cy = 0.5 * (w_landing.ymin + w_landing.ymax)
    _route(ax, [(-3.6, y_route), (-1.0, y_route), (-1.0, w_cy), (w_cx, w_cy), (w_cx, w_flight.ymax + 0.15)], "#2e7d32", lw=3.0, z=30)
    ax.text(-3.8, y_route + 0.55, "西入口", fontsize=10, color="#1b5e20", ha="left", va="center", fontweight="bold", zorder=31)
    ax.text(-1.35, 8.2, "场地外西侧衔接\n（池占满西端，\n场内无连通，待核）", fontsize=7, color="#2e7d32", ha="right", va="center", zorder=31)
    ax.text(x_band + 0.55, 3.6, "东边缘带→石桥", fontsize=7.5, color="#0d47a1", ha="left", va="center", rotation=90, zorder=31)
    ax.text(0.6, 7.1, "→ 一级观赏区", fontsize=7.5, color="#1b5e20", ha="left", va="center", zorder=31, bbox=dict(fc="white", ec="none", alpha=0.8, pad=0.8))

    # --- 待定冲突：红色虚线圈
    bx0, by0, bx1, by1 = basin.xmin - 0.3, basin.ymin - 0.3, x_site + 0.55, p.colonnade_face_y + 0.25
    ax.add_patch(Rectangle((bx0, by0), bx1 - bx0, by1 - by0, fc="none", ec=C_RED, lw=2.0, ls=(0, (5, 3)), zorder=40))
    kx0, ky0, kx1, ky1 = bridge.xmax - 0.8, bridge.ymin - 0.1, x_site + 0.55, bridge.ymax + 0.2
    ax.add_patch(Rectangle((kx0, ky0), kx1 - kx0, ky1 - ky0, fc="none", ec=C_RED, lw=2.0, ls=(0, (5, 3)), zorder=40))
    ax.annotate("", xy=(kx1, 0.5 * (ky0 + ky1)), xytext=(35.0, 8.0), arrowprops=dict(arrowstyle="-", color=C_RED, lw=1.0), zorder=41)
    ov_w = min(basin.xmax, x_site) - max(basin.xmin, e0[2][0])
    ov_h = min(basin.ymax, p.colonnade_face_y) - max(basin.ymin, p.south_margin)
    ov_a = max(0.0, ov_w) * max(0.0, ov_h)
    dz_bridge = bridge.zmax - 0.0
    ax.annotate("待定：檐廊→石桥东端衔接\n（镜池占用东边缘带北端 %.2f m²，\n桥东端 %+.2f / 0.00 高差 %.2f m 越界接驳待核）" % (ov_a, bridge.zmax, dz_bridge),
                xy=(bx1, 0.5 * (by0 + by1)), xytext=(35.0, 8.0), fontsize=8, color=C_RED, ha="left", va="center", zorder=41,
                arrowprops=dict(arrowstyle="-", color=C_RED, lw=1.0), bbox=dict(fc="white", ec=C_RED, lw=0.8, pad=3))

    # --- 净宽尺寸线
    _vdim(ax, 21.5, p.colonnade_face_y, y_site, f"檐廊 {p.colonnade_width:.2f}")
    _hdim(ax, e0[2][0], x_site, 1.5, "", ty=0.2)
    ax.text(x_site + 0.35, 1.5, f"东边缘带 {x_site - e0[2][0]:.2f}", fontsize=8, ha="left", va="center", zorder=51)
    _vdim(ax, p.bridge_center_x, bridge.ymin, bridge.ymax, "")
    ax.text(p.bridge_center_x, bridge.ymax + 0.62, f"望柱间净宽 1.29", fontsize=8, ha="center", va="center", zorder=51,
            bbox=dict(fc="white", ec="none", alpha=0.85, pad=1.0))
    _hdim(ax, w_flight.xmin, w_flight.xmax, w_flight.ymax + 0.30, f"梯体 {wsd['width_m']:.2f} / 净 {wsd['clear_width_m']:.2f}", ty=w_flight.ymax + 0.62)
    _vdim(ax, 24.0, e1[0][1], e2[0][1], f"二级 {abs(e2[0][1] - e1[0][1]):.2f}", tx=24.3)
    _vdim(ax, 24.0, e2[0][1], e3[0][1], f"一级 {abs(e3[0][1] - e2[0][1]):.2f}", tx=24.3)

    # --- 指北针 / 比例尺
    ax.annotate("", xy=(39.8, 14.6), xytext=(39.8, 12.6), arrowprops=dict(arrowstyle="-|>", lw=2.0, color="#111111", mutation_scale=18), zorder=60)
    ax.text(39.8, 14.85, "N", fontsize=14, fontweight="bold", ha="center", va="bottom", zorder=60)
    sb_x, sb_y = 0.0, -1.35
    for i, (a, b) in enumerate(((0, 2), (2, 5), (5, 10))):
        ax.add_patch(Rectangle((sb_x + a, sb_y), b - a, 0.35, fc="black" if i % 2 == 0 else "white", ec="black", lw=0.8, zorder=60))
    for v in (0, 2, 5, 10):
        ax.text(sb_x + v, sb_y - 0.12, f"{v}", fontsize=8, ha="center", va="top", zorder=60)
    ax.text(sb_x + 10.8, sb_y + 0.1, "m", fontsize=8, ha="left", va="center", zorder=60)
    ax.text(sb_x + 12.5, sb_y + 0.17, f"比例尺（本图约 1:{int(round(ratio))}）", fontsize=8.5, ha="left", va="center", zorder=60)

    fig_header(fig, "到达方向、连续通行带与净宽",
               "平面 · 东入口经石桥到二级（东端接驳待核） · 西侧南北直跑楼梯（%d 级）与三站升降平台 · 推荐方案 V2-A" % wsd["risers"], FIG_W, FIG_H)

    handles = [
        Patch(fc=fc["colonnade"], ec="#8a8a8a", label="檐廊 0.00"), Patch(fc=fc["tier2_view"], ec="#8a8a8a", label="二级观赏区"),
        Patch(fc=fc["tier1_view"], ec="#8a8a8a", label="一级观赏区"), Patch(fc=fc["tier3_channel"], ec="#8a8a8a", label="曲水明渠"),
        Patch(fc=fc["pool"], ec="#8a8a8a", label="水池"), Patch(fc=fc["east_edge"], ec="#8a8a8a", label="东/南边缘带"),
        Patch(fc="#fbeeb4", ec="#9a7d0a", label="西侧直跑楼梯 %d 级" % wsd["risers"]), Patch(fc="#a1887f", ec="#4e342e", label="石桥 + 西端 6 级踏步"),
        Patch(fc="#5d6d7e", ec="#2c3e50", label="遮挡亭簇"), Patch(fc="#80deea", ec="#006064", label="东北镜池"),
        Line2D([0], [0], color="#1b5e20", lw=3.2, label="活动边界（观赏区外轮廓）"), Line2D([0], [0], color="#1565c0", lw=3, label="东入口流线"),
        Line2D([0], [0], color="#2e7d32", lw=3, label="西入口流线"), Line2D([0], [0], color="#e65100", lw=3.4, label="檐廊东西贯通带"),
        Line2D([0], [0], color=C_RED, lw=2, ls=(0, (5, 3)), label="待定冲突"),
    ]
    fig.legend(handles=handles, loc="lower left", bbox_to_anchor=(AX_L / FIG_W, 0.78 / FIG_H), ncol=5, fontsize=8.5, frameon=True, columnspacing=1.6)
    info_box(fig, AX_L / FIG_W, 0.18 / FIG_H, [
        "连续通行带净宽：檐廊名义 %.2f m ｜ 东边缘带 %.2f m ｜ 石桥名义 %.2f m（西端 %d 级 × %.0f mm 踏步）｜ 楼梯净 %.2f m（%d 级 × %.0f mm，踏宽 %.0f mm，无中间平台）｜ 二级 / 一级台阶 %.2f m"
        % (p.colonnade_width, x_site - e0[2][0], p.bridge_width_m, el["bridge_exit_risers"], el["bridge_riser_height_mm"],
           el["west_stair_clear_width_m"], el["west_stair_risers"], el["west_stair_riser_m"] * 1000.0, el["west_stair_tread_m"] * 1000.0,
           p.step_width_south),
    ], fontsize=9.5)
    fig.savefig(out_path, dpi=DPI)
    plt.close(fig)
    return {"overlap_m2": round(ov_a, 2), "bridge_end_drop_m": round(dz_bridge, 2), "scale_ratio": round(ratio)}


def deck_str(z):
    return f"{z:+.2f}"


def main():
    name, p = recommended_params()
    res = lc.DualPeriodEvaluator(p).evaluate_all(name)
    outs = [
        ("v2_scene1_peak_cascade.png", build_scene1),
        ("v2_scene2_offpeak_reading.png", build_scene2),
        ("v2_circulation_and_widths.png", build_circulation),
    ]
    print("方案:", name)
    for fn, builder in outs:
        path = os.path.join(HERE, fn)
        info = builder(p, res, path)
        img = plt.imread(path)
        print(f"{fn}: {img.shape[1]} x {img.shape[0]} px  {info}")


if __name__ == "__main__":
    main()
