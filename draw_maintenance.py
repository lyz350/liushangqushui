# -*- coding: utf-8 -*-
"""
draw_maintenance.py - 流觞曲水 V2 检修与水质维护三联图

输出: v2_maintenance_and_water_quality.png (18x12 in @200 DPI = 3600x2400 px)
数据: 泵房标高取自 pump_room，其余场地坐标/标高/水力数值取自 liushang_core (V2-A 推荐方案, DualPeriodEvaluator.evaluate_all)。
绘图排版常量(位置、字号、示意尺寸)写死在本文件; 标注为"假设"的构造尺寸需专业复核。
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Circle, FancyArrowPatch

import liushang_core as lc
from pump_room import PUMP_ROOM_BOXES, MANHOLE_FRAME, MANHOLE_LID, SAND_FILTER_HEIGHT_M
from pump_clearance import lift_report
from bamboo_paving import fields

LIFT = lift_report()

plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "Noto Sans CJK SC"]
plt.rcParams["axes.unicode_minus"] = False

OUT = os.path.join(HERE, "v2_maintenance_and_water_quality.png")

# ----------------------------------------------------------------------------
# 1. 取数 (V2-A)
# ----------------------------------------------------------------------------
SCHEME_NAME, P = next(s for s in lc.build_default_comparison_schemes() if s[0].startswith("V2-A"))
EV = lc.DualPeriodEvaluator(P)
R = EV.evaluate_all(SCHEME_NAME)
H, K, LED = R["hydraulics"], R["kinematics"], R["ledger"]
TRK = EV.track
RET = EV.water.get_hidden_return_polyline()
WP = EV.water.get_waypoints()
PAVS = EV.ground.build_pavilions()
BASIN = EV.ground.build_ne_mirror_basin()

Z_WATER, Z_POOL = P.pool_water_z, P.pool_bottom_z
Z_TRENCH = P.pool_bottom_z - P.pool_trench_depth_m                       # -2.76（R11）
Z_TIER1 = -P.total_drop_m * 2.0 / 3.0                                     # 一级看台 -1.00
PIPE_D = math.sqrt(4.0 * P.pump_flow_m3s / (math.pi * H["v_pipe_mps"]))   # 由 Q 与 v_pipe 反推 ≈0.25 m

# 暗道沿程展开距离 s (⑤ -> 泵房 -> 立管 -> ①)
CUM = [0.0]
for a, b in zip(RET[:-1], RET[1:]):
    CUM.append(CUM[-1] + a.distance_to(b))
S_PUMP, S_RISER, S_END = CUM[2:]
Z_PUMP, Z_RISER = RET[2].z, RET[3].z
ROOM = dict(PUMP_ROOM_BOXES)
Z_ROOM_FLOOR = ROOM['PumpRoom_Floor_Slab'][-1]
Z_ROOM_SOFFIT = ROOM['PumpRoom_Roof_South'][-2]
FRAME_HALF = (MANHOLE_FRAME[1] - MANHOLE_FRAME[0]) / 2


def rect_dist(e, x, y):
    dx = max(e.xmin - x, 0.0, x - e.xmax)
    dy = max(e.ymin - y, 0.0, y - e.ymax)
    return math.hypot(dx, dy)


PAV = min(PAVS, key=lambda e: rect_dist(e, RET[2].x, RET[2].y))

# 水量与周转
Q = H["flow_m3h"]
V_API = H["system_water_volume_m3"]
TRENCH_W = P.rail_wall_y - TRK.trench_south_y
from conflict_analysis import compute
CONFLICTS = compute()
C2 = CONFLICTS["c2"]
V_TRENCH = C2["trench_m3"]
V_FIX = C2["total_m3"]
T_API_MIN = V_API / Q * 60.0
T_FIX_MIN = V_FIX / Q * 60.0
V_BASIN = (BASIN.xmax - BASIN.xmin) * (BASIN.ymax - BASIN.ymin) * (BASIN.zmax - BASIN.zmin)
V_FREEBOARD = LED["pool_area_m2"] * (Z_TIER1 - Z_WATER)

# ----------------------------------------------------------------------------
# 2. 画布
# ----------------------------------------------------------------------------
FIG_W, FIG_H = 18.0, 12.0
fig = plt.figure(figsize=(FIG_W, FIG_H), dpi=200)
fig.patch.set_facecolor("white")

C_EARTH, C_WALL, C_WATER = "#e4dfd3", "#c9c9c9", "#9fcbe8"
C_PIPE, C_DARK, C_ACC = "#1f5f99", "#333333", "#c4511f"

fig.text(0.5, 0.968, "流觞曲水 V2 · 水下轨道/水泵检修与水质维护示意图", ha="center", va="center",
         fontsize=27, fontweight="bold", color=C_DARK)
fig.text(0.5, 0.936, f"推荐方案 {SCHEME_NAME}  |  数值取自 liushang_core.DualPeriodEvaluator.evaluate_all()  |  "
         f"构造尺寸为设计假设，需水专业/设备厂家复核", ha="center", va="center", fontsize=12.5, color="#555555")


def panel_title(x, text, sub):
    fig.text(x, 0.903, text, ha="left", va="center", fontsize=17, fontweight="bold", color=C_ACC)
    fig.text(x, 0.881, sub, ha="left", va="center", fontsize=10.5, color="#555555")


def R_(ax, x0, x1, z0, z1, **kw):
    ax.add_patch(Rectangle((x0, z0), x1 - x0, z1 - z0, **kw))


# ----------------------------------------------------------------------------
# 3. 左联: 泵房剖面示意 (沿暗道展开)
# ----------------------------------------------------------------------------
L_AX = [0.100, 0.470, 0.235, 0.395]
axL = fig.add_axes(L_AX)
XL0, XL1 = -1.5, S_END + 1.6
ZL0, ZL1 = min(-3.0, RET[1].z - 0.35), 4.0
axL.set_xlim(XL0, XL1)
axL.set_ylim(ZL0, ZL1)
ex_left = ((L_AX[3] * FIG_H) / (ZL1 - ZL0)) / ((L_AX[2] * FIG_W) / (XL1 - XL0))
panel_title(0.030, "① 西南角泵房剖面示意",
            f"沿暗道 ⑤→泵房→立管→① 展开 · 标高取自参数 · 竖向放大约 ×{ex_left:.1f} · 非比例示意")

# 土体/结构
R_(axL, XL0, XL1, ZL0, 0.0, fc=C_EARTH, ec="none", hatch="//", lw=0)
# 水池 ⑤ 端 (敞口)
R_(axL, XL0, 0.0, Z_POOL, 0.0, fc="white", ec="none", zorder=2)
R_(axL, XL0, 0.0, Z_POOL, Z_WATER, fc=C_WATER, ec="none", zorder=3)
# 明渠 ① 端
R_(axL, S_END - 0.2, XL1, -P.channel_depth_h, 0.0, fc=C_WATER, ec=C_PIPE, lw=1.0, zorder=3)
# 泵房 (干式)
RW = 2.3  # 图示设备横向展开，不作净宽
R_(axL, S_PUMP - RW, S_PUMP + RW, Z_ROOM_FLOOR, Z_ROOM_SOFFIT, fc="white", ec=C_DARK, lw=1.6, zorder=3)
R_(axL, S_PUMP - .65, S_PUMP + .65, Z_ROOM_SOFFIT, 0.0, fc="white", ec=C_DARK, lw=1.2, zorder=3)
R_(axL, S_PUMP - FRAME_HALF, S_PUMP + FRAME_HALF, MANHOLE_FRAME[-2], MANHOLE_LID[-1], fc=C_ACC, ec=C_DARK, lw=1.2, zorder=6)
# 轻亭 (取距泵房点最近一座)
Z_PAV = LIFT["xyz"][2]
for sx in (S_PUMP - 1.7, S_PUMP + 1.7):
    axL.plot([sx, sx], [0.07, Z_PAV], color="#777777", lw=2.2, zorder=4)
R_(axL, S_PUMP - 2.1, S_PUMP + 2.1, Z_PAV, Z_PAV + 0.12, fc="#8c8c8c", ec=C_DARK, lw=1.0, zorder=5)
axL.text(S_PUMP, Z_PAV + 0.30, f"亭 3 东圈梁底 +{Z_PAV:.3f}", ha="center", va="bottom", fontsize=10)
# 管线
pipe_pts = [(0.0, RET[0].z), (CUM[1], RET[1].z), (S_PUMP - 2.0, Z_PUMP), (S_PUMP + 2.0, Z_PUMP), (S_RISER, Z_RISER), (S_END, RET[4].z)]
axL.plot([p[0] for p in pipe_pts], [p[1] for p in pipe_pts], color=C_PIPE, lw=5.0, zorder=7, solid_capstyle="round")
for (x0, z0), (x1, z1) in [(pipe_pts[0], pipe_pts[1]), (pipe_pts[4], pipe_pts[5])]:
    axL.add_patch(FancyArrowPatch((x0 + 0.45 * (x1 - x0), z0 + 0.45 * (z1 - z0)),
                                  (x0 + 0.60 * (x1 - x0), z0 + 0.60 * (z1 - z0)),
                                  arrowstyle="-|>", mutation_scale=15, color="white", lw=1.5, zorder=8))
# 设备 A-D
EQ = [
    ("A", S_PUMP - 1.90, 0.62, Z_ROOM_FLOOR, Z_ROOM_FLOOR + 0.85, "#f2c94c"),   # 毛发收集器
    ("B", S_PUMP - 1.08, 0.78, Z_ROOM_FLOOR, Z_ROOM_FLOOR + 0.62, "#eb9486"),   # 泵
    ("C", S_PUMP, 1.20, Z_ROOM_FLOOR, Z_ROOM_FLOOR + SAND_FILTER_HEIGHT_M, "#b9d98b"),   # 砂缸
    ("D", S_PUMP + 1.70, 0.70, Z_PUMP - 0.20, Z_PUMP + 0.20, "#c7a6e8"),        # UV-C
]
for lab, cx, w, z0, z1, col in EQ:
    R_(axL, cx - w / 2, cx + w / 2, z0, z1, fc=col, ec=C_DARK, lw=1.2, zorder=6)
    ly = (z1 + 0.18) if lab == "D" else (z0 + 0.22)
    axL.text(cx, ly, lab, ha="center", va="center", fontsize=12, fontweight="bold", zorder=9)
axL.text(S_PUMP, -0.62, "E", ha="center", va="center", fontsize=12, fontweight="bold", color=C_ACC, zorder=9)
axL.annotate("", xy=(S_PUMP, 0.03), xytext=(S_PUMP, -0.48),
             arrowprops=dict(arrowstyle="-", color=C_ACC, lw=1.2), zorder=9)
# 吊装箭头
axL.annotate("", xy=(S_PUMP, LIFT["point"]), xytext=(S_PUMP, .022),
             arrowprops=dict(arrowstyle="<|-|>", color="#444444", lw=1.4), zorder=9)
axL.text(S_PUMP + 2.00, 1.50, f"吊点 +{LIFT['point']:.3f}\n余 {LIFT['margin']*1000:.0f} mm", fontsize=10, ha="left", va="center", zorder=9)
# 文字标注
axL.text(XL0 + 0.1, Z_POOL - 0.75, f"水池 ⑤ 渠尾\n（池底 {Z_POOL:.2f}）", fontsize=9.5, ha="left", va="center", zorder=9)
axL.text(S_END + 0.05, 0.45, "① 渠首\n(明渠 0.00)", fontsize=10, ha="left", va="bottom")
axL.text(1.55, -0.95, f"暗道 DN{PIPE_D * 1000:.0f}\n⑤ 下引至 {RET[1].z:.2f}", fontsize=10, color=C_PIPE, ha="center", va="center", zorder=9,
         bbox=dict(fc=C_EARTH, ec="none", pad=1.0))
axL.text(S_RISER + 0.35, -1.55, "立管\n→ ①", fontsize=10, color=C_PIPE, ha="left", va="center", zorder=9,
         bbox=dict(fc=C_EARTH, ec="none", pad=1.0))
axL.text(S_PUMP, Z_ROOM_FLOOR - 0.28, f"顶板下净高 {Z_ROOM_SOFFIT - Z_ROOM_FLOOR:.2f} m（模型）", fontsize=9.5, ha="center", va="center",
         bbox=dict(fc=C_EARTH, ec="none", pad=0.6), zorder=9)
# 标高刻度
yt = [(0.0, "±0.00 地面/明渠"), (Z_RISER, f"{Z_RISER:.2f} 立管折点"), (Z_WATER, f"{Z_WATER:.2f} 水面/池底{Z_POOL:.2f}"),
      (Z_PUMP, f"{Z_PUMP:.2f} 泵房点"), (Z_ROOM_FLOOR, f"{Z_ROOM_FLOOR:.2f} 泵房底")]
axL.set_yticks([t[0] for t in yt])
axL.set_yticklabels([t[1] for t in yt], fontsize=9.5)
axL.set_xticks([])
axL.axhline(0.0, color=C_DARK, lw=2.0, zorder=5)
for s in axL.spines.values():
    s.set_visible(False)
axL.tick_params(axis="y", length=3)

# 左联下半: 设备清单
axLt = fig.add_axes([0.030, 0.050, 0.330, 0.400])
axLt.axis("off")
axLt.set_xlim(0, 1)
axLt.set_ylim(0, 1)
lines_left = [
    ("设备图例（沿水流方向）", True),
    ("A  毛发收集器：篮筐可抽出清渣，每周查", False),
    (f"B  变频泵 ×2 一用一备：计算轴功率 {H['pump_power_kw']} kW", False),
    (f"     扬程 {H['total_head_m']} m · 流量 {Q:.0f} m³/h（简算，选 3.0 kW）", False),
    ("C  石英砂缸 Ø1.20 × 1.55 m · 旁路 25 m³/h，过滤泵 1.1 kW", False),
    ("D  UV-C 紫外抑藻器（灯管 9000 h 更换）", False),
    (f"E  井框 {2 * FRAME_HALF:.2f} m 方 · 盖与井净口 {MANHOLE_LID[1] - MANHOLE_LID[0]:.2f} m 方", False),
    ("", False),
    ("位置关系（取自 API）", True),
    (f"泵房点 ({RET[2].x:.1f}, {RET[2].y:.1f}, {RET[2].z:.2f})，位于 {PAV.label} 边界"
     f"（x {PAV.xmin:.1f}–{PAV.xmax:.1f}）", False),
    (f"⑤ ({RET[0].x:.1f}, {RET[0].y:.1f}, {RET[0].z:.2f}) → 立管 ({RET[3].x:.1f}, {RET[3].y:.1f}, {RET[3].z:.2f})"
     f" → ① ({RET[4].x:.1f}, {RET[4].y:.1f}, {RET[4].z:.2f})", False),
    (f"暗道展开长 {S_END:.2f} m（API 暗回段 {H['hidden_length_m']} m，占环路 {H['hidden_ratio_pct']}%）", False),
    (f"管径 DN{PIPE_D * 1000:.0f}（由 Q 与 v={H['v_pipe_mps']} m/s 反推）", False),
    ("", False),
    (f"井心 (1.41, 3.50) · 井框距竹面 {(MANHOLE_FRAME[2]-fields()[0].rect[3])*1000:.0f} mm", True),
    ("先移 2 号泵与井下管段，整缸吊出每侧余 50 mm", False),
]
yy = 0.97
for t, bold in lines_left:
    axLt.text(0.0, yy, t, ha="left", va="top", fontsize=11.5 if bold else 10.8,
              fontweight="bold" if bold else "normal", color=C_ACC if bold else C_DARK)
    yy -= 0.058

# ----------------------------------------------------------------------------
# 4. 中联: 北墙轨道检修图 (XZ 展开) + 展柜/L 型支架横剖
# ----------------------------------------------------------------------------
M_AX = [0.395, 0.535, 0.340, 0.340]
axM = fig.add_axes(M_AX)
XM0, XM1 = -5.0, P.pool_length_x + 5.5
ZM0, ZM1 = min(-3.0, Z_TRENCH - 0.62), 1.6
axM.set_xlim(XM0, XM1)
axM.set_ylim(ZM0, ZM1)
ex_mid = ((M_AX[3] * FIG_H) / (ZM1 - ZM0)) / ((M_AX[2] * FIG_W) / (XM1 - XM0))
panel_title(0.385, "② 北墙轨道检修图（XZ 展开立面）",
            f"站在池内向北看 y={P.rail_wall_y:.1f} 墙面 · 竖向放大约 ×{ex_mid:.0f} · 示意")

R_(axM, XM0, XM1, ZM0, ZM1, fc="#f3f3f3", ec="none", zorder=0)
R_(axM, XM0, XM1, Z_TRENCH - 0.4, 1.4, fc=C_WALL, ec="none", alpha=0.55, zorder=1)
tx0 = 0.0
tx1 = P.pool_length_x
R_(axM, 0.0, P.pool_length_x, Z_POOL, Z_WATER, fc=C_WATER, ec="none", zorder=2)                     # 池水
R_(axM, tx0, tx1, Z_TRENCH, Z_POOL, fc="#7fb3d9", ec=C_DARK, lw=1.2, zorder=2)                     # 轨槽
axM.axhline(Z_WATER, xmin=(0 - XM0) / (XM1 - XM0), xmax=(P.pool_length_x - XM0) / (XM1 - XM0),
            color=C_PIPE, lw=1.6, ls="--", zorder=3)
# 轨道：R11 导轨整圈在水下（粗线），展柜中心环路细虚线
TP = TRK.get_track_polyline(24)
axM.plot([p.x for p in TP], [p.z for p in TP], color="#222222", lw=2.4, zorder=5)
CP = TRK.get_case_polyline(24)
axM.plot([p.x for p in CP], [p.z for p in CP], color="#888888", lw=0.9, ls=":", zorder=5)
# 展柜 (t=0) 与 L 型支架立臂
for pose in TRK.get_all_poses(0.0):
    c = pose.center
    col = "#f0a35e" if pose.is_visible else "#7a8fa3"
    post = TRK.bracket_boxes(pose)["LBracket_Post_36x80"]
    axM.plot([c.x, c.x], [post[4] - TRK.ARM_HALF_H, post[5]], color="#555", lw=1.0, zorder=5)
    R_(axM, c.x - pose.size[0] / 2, c.x + pose.size[0] / 2,
       c.z - pose.size[2] / 2, c.z + pose.size[2] / 2, fc=col, ec=C_DARK, lw=0.8, zorder=6)
# 运行方向
xc = TRK.x_center
axM.add_patch(FancyArrowPatch((xc + 4.0, -0.50), (xc - 4.0, -0.50), arrowstyle="-|>", mutation_scale=14, color="#444", lw=1.5, zorder=7))
axM.add_patch(FancyArrowPatch((xc - 4.0, -2.07), (xc + 4.0, -2.07), arrowstyle="-|>", mutation_scale=14, color="#444", lw=1.5, zorder=7))
axM.text(xc, -0.22, f"上程 · 展柜在水面以上 · 东→西（v={P.showcase_speed_mps} m/s，{K['visible_showcase_count']} 座在水上）",
         ha="center", va="center", fontsize=10.2)
axM.text(xc + 1.5, Z_TRENCH - 0.42, f"导轨 {TRK.rail_z_up:.2f} / {TRK.rail_z_down:.2f}、罩顶 {TRK.rail_hardware_top_z:.2f} 全在水下 · "
         f"下程西→东回程（{K['submerged_showcase_count']} 座，熄灯）", ha="center", va="center", fontsize=10.2)
axM.text(xc + 7.5, Z_WATER + 0.06, f"水面 {Z_WATER:.2f}", fontsize=9.5, color=C_PIPE, ha="left", va="bottom", zorder=8)
axM.text(xc - 8.5, Z_TRENCH - 0.06, f"轨槽底 {Z_TRENCH:.2f}", fontsize=9.5, ha="left", va="top", zorder=8, color="#222")
# 检修位（直段两端）
r = TRK.turn_radius_m
x_w = TRK.x_center - 0.5 * TRK.straight_span_m - r
x_e = TRK.x_center + 0.5 * TRK.straight_span_m + r
for x_m, lab, tx, ha in [(x_w + r, "西挑台摘柜", x_w - 1.0, "right"), (x_e - r, "东端巡检", x_e + 1.0, "left")]:
    axM.plot([x_m], [TRK.z_center + r], marker="*", ms=17, color="#e03131", mec=C_DARK, zorder=9)
    axM.annotate(f"{lab}\nx={x_m:.2f}", xy=(x_m, TRK.z_center + r), xytext=(tx, TRK.z_center),
                 ha=ha, va="center", fontsize=10.2, color="#b02020", zorder=9,
                 arrowprops=dict(arrowstyle="-|>", color="#b02020", lw=1.3))
# 水上驱动箱 (假设放在西端)
R_(axM, 0.15, 1.75, 0.20, 1.10, fc="#fff3bf", ec=C_DARK, lw=1.4, ls="--", zorder=6)
axM.plot([x_w + r, x_w + r], [0.20, -0.80 + 0.02], color="#444", lw=1.2, ls=":", zorder=6)
axM.text(2.1, 1.02, "水上驱动箱+变频柜 +0.20（檐廊端头暗柜，西端为假设）", fontsize=9.6, ha="left", va="center")
_yt = [Z_TRENCH, TRK.rail_z_down, TRK.z_center - r, TRK.rail_z_up, Z_WATER, TRK.z_center + r, 0.0]
axM.set_yticks(_yt)
axM.set_yticklabels([f"{v:.2f}" for v in _yt], fontsize=8.2)
axM.set_xticks([0, 6, 12, 18, 24])
axM.set_xticklabels(["x=0", "6", "12", "18", "24 m"], fontsize=9)
for s in ("top", "right"):
    axM.spines[s].set_visible(False)

# --- 展柜/L 型支架 Y-Z 横剖 ---
YZ_AX = [0.385, 0.075, 0.185, 0.385]
axY = fig.add_axes(YZ_AX)
Y0, Y1 = 7.7, 11.1
ZY0, ZY1 = min(-2.55, Z_TRENCH - 0.35), 1.15
axY.set_xlim(Y0, Y1)
axY.set_ylim(ZY0, ZY1)
axY.set_aspect("equal", adjustable="box", anchor="N")
fig.text(0.385, 0.486, "局部横剖 · L 柜 · L 型支架 · 水下轨槽（竖横同比例 · 示意）", fontsize=12, fontweight="bold", ha="left", va="center")
R_(axY, Y0, 8.28, ZY0, Z_POOL, fc=C_EARTH, ec="none", hatch="//")
R_(axY, 8.28, P.rail_wall_y, ZY0, Z_TRENCH, fc=C_EARTH, ec="none", hatch="//")
R_(axY, Y0, 8.28, Z_POOL, Z_WATER, fc=C_WATER, ec="none")
R_(axY, 8.28, P.rail_wall_y, Z_TRENCH, Z_WATER, fc=C_WATER, ec="none")
R_(axY, P.rail_wall_y, Y1, ZY0, ZY1, fc=C_WALL, ec=C_DARK, lw=1.2, hatch="xx")
axY.plot([Y0, P.rail_wall_y], [Z_WATER, Z_WATER], color=C_PIPE, lw=1.4, ls="--")
sy = TRK.showcase_y
for zc_, col, lab in [(TRK.z_center + r, "#f0a35e", "上"), (TRK.z_center - r, "#7a8fa3", "下")]:
    R_(axY, sy - P.showcase_depth_y / 2, sy + P.showcase_depth_y / 2, zc_ - TRK.case_size("L")[2] / 2,
       zc_ + TRK.case_size("L")[2] / 2, fc=col, ec=C_DARK, lw=1.0, zorder=5)
    zr_ = zc_ - TRK.bracket_drop_m
    yb_ = TRK.wall_back_y
    R_(axY, sy - TRK.POST_HALF_Y, yb_ - TRK.CARRIAGE_Y[0], zr_ - TRK.ARM_HALF_H, zr_ + TRK.ARM_HALF_H,
       fc="#444", ec="#444", zorder=5)
    R_(axY, sy - TRK.POST_HALF_Y, sy + TRK.POST_HALF_Y, zr_ + TRK.ARM_HALF_H, zc_ - TRK.case_size("L")[2] / 2,
       fc="#444", ec="#444", zorder=5)
    R_(axY, yb_ - TRK.CARRIAGE_Y[0], yb_ - TRK.CARRIAGE_Y[1], zr_ - TRK.CARRIAGE_HALF_H, zr_ + TRK.CARRIAGE_HALF_H,
       fc="#222", ec="#222", zorder=6)
axY.text(Y0 + 0.05, TRK.z_center + r + 0.42, "上程展柜\n中心 -0.80", fontsize=9.5, ha="left", va="center")
_ztop = TRK.z_center - r + TRK.case_size("L")[2] / 2
axY.text(9.75, -2.20, f"下程展柜 顶 {_ztop:.2f}\n（水面下 {Z_WATER - _ztop:.2f} m）", fontsize=9.2, ha="center", va="center", zorder=9)
axY.text(9.6, Z_TRENCH - 0.22, f"轨槽底 {Z_TRENCH:.2f}（宽 {TRENCH_W:.2f} m）", fontsize=9.2, ha="center", va="center", zorder=9,
         bbox=dict(fc="white", ec="none", pad=1.0))
axY.text(Y0 + 0.05, Z_WATER + 0.10, f"水面 {Z_WATER:.2f}", fontsize=9.2, color=C_PIPE, ha="left", va="bottom", zorder=9)
axY.text(10.9, 0.55, "北墙\ny=10.70", fontsize=9.5, ha="center", va="center", zorder=9, bbox=dict(fc="white", ec="none", pad=1.0))
axY.text(9.70, -0.55, f"316L L 型支架 · 悬臂 {P.arm_length_m:.2f} m\n下沉 {TRK.bracket_drop_m:.2f} m，仅立臂穿水", fontsize=9.2, ha="center", va="center")
axY.text(9.70, -1.12, f"导轨/罩顶 {TRK.rail_hardware_top_z:.2f}（水面下 {Z_WATER - TRK.rail_hardware_top_z:.2f}）",
         fontsize=8.4, ha="center", va="center", zorder=9)
# 快拆端面放大
cx, cz, side = 8.55, 0.50, 0.50
R_(axY, cx - side / 2, cx + side / 2, cz - side / 2, cz + side / 2, fc="#fafafa", ec=C_DARK, lw=1.3, zorder=6)
for dx in (-0.17, 0.17):
    for dz in (-0.17, 0.17):
        axY.add_patch(Circle((cx + dx, cz + dz), 0.04, fc="#e03131", ec=C_DARK, lw=0.8, zorder=7))
R_(axY, cx - 0.05, cx + 0.05, cz - 0.14, cz + 0.14, fc="#888", ec="none", zorder=7)
axY.text(cx, cz + 0.42, "快拆端面（放大）4 点插销", fontsize=9.2, ha="center", va="bottom")
axY.set_xticks([8.0, 9.0, 10.0, 11.0])
axY.set_xticklabels(["y=8", "9", "10", "11 m"], fontsize=8.5)
axY.set_yticks([])
for s in ("top", "right", "left"):
    axY.spines[s].set_visible(False)

# 操作要点文字
axMt = fig.add_axes([0.588, 0.060, 0.165, 0.410])
axMt.axis("off")
axMt.set_xlim(0, 1)
axMt.set_ylim(0, 1)
mt = [
    ("L 柜 65.3 kg · 待结构复核", True),
    ("1 点动至西检修位", False),
    ("2 停机挂牌，断 24 V DC", False),
    ("3 挑台锁定，用吊架摘柜", False),
    ("   先承重，再拔 4 点插销", False),
    ("4 换 EPDM 胶条/干燥盒", False),
    ("5 复位插销，空转一圈", False),
    ("", False),
    ("驱动与电气", True),
    ("电机/变频箱在水线以上", False),
    ("水下仅 316L 链轮导轨", False),
    ("24 V DC SELV · 30 mA RCD", False),
    ("等电位联结 ≤ 1 Ω", False),
    ("隔离变在北檐廊干区", False),
]
yy = 0.98
for t, bold in mt:
    axMt.text(0.0, yy, t, ha="left", va="top", fontsize=11.2 if bold else 10.4,
              fontweight="bold" if bold else "normal", color=C_ACC if bold else C_DARK)
    yy -= 0.068

# ----------------------------------------------------------------------------
# 5. 右联: 水质处理流程框图
# ----------------------------------------------------------------------------
R_X0 = 0.755
axR = fig.add_axes([R_X0, 0.050, 0.235, 0.825])
axR.axis("off")
axR.set_xlim(0, 1)
axR.set_ylim(0, 1)
panel_title(R_X0 - 0.005, "③ 水质处理流程框图", "主泵变频 130 / 173 / 216，旁路独立")


def fbox(cx, cy, w, h, txt, fc, fs=10.6, bold=False):
    axR.add_patch(Rectangle((cx - w / 2, cy - h / 2), w, h, fc=fc, ec=C_DARK, lw=1.4, zorder=3))
    axR.text(cx, cy, txt, ha="center", va="center", fontsize=fs, fontweight="bold" if bold else "normal", zorder=4)


def farrow(p0, p1, color=C_PIPE, ls="-", lw=2.0):
    axR.add_patch(FancyArrowPatch(p0, p1, arrowstyle="-|>", mutation_scale=16, color=color, lw=lw, ls=ls, zorder=2))


MX, SX, MW, BH = .245, .755, .45, .079
YS = [.946, .835, .724, .613, .502]
for x, color, labels in [
    (MX, "#cfe6f7", [f"主循环 {Q:.0f} m³/h\n⑤ 池西端", "A 毛发收集器", "B 变频泵 3.0 kW\n一用一备",
                     "① 渠首 ±0.00", "明渠与跌水 → 主池"]),
    (SX, "#cfe8a8", ["过滤旁路 25 m³/h\n北墙轨槽取水", "旁路泵 1.1 kW", "C 砂缸 50 μm",
                     "D UV-C 抑藻", "回到 ⑤ 附近"]),
]:
    for y, label in zip(YS, labels):
        fbox(x, y, MW, BH, label, color, fs=9.8)
    for start, end in zip(YS, YS[1:]):
        farrow((x, start - BH/2), (x, end + BH/2))
fbox(.50, .38, .96, .103, "镜池满容 %.3f m³，只作溢流口\n主池常规 −1.25 / 应急 −1.10 m\n停泵回落后约 %.2f m³，不利 %.2f m³" % (V_BASIN, CONFLICTS["c5"]["pool_storage_total_m3"], CONFLICTS["c5"]["pool_storage_high_drainback_m3"]), "#ffe3d0", fs=9.8)

# 关键数字
KY0, KY1 = 0.010, 0.300
axR.add_patch(Rectangle((0.0, KY0), 1.0, KY1 - KY0, fc="#f7f7f7", ec=C_DARK, lw=1.2, zorder=1))
kn = [
    ("关键数字（V2-A）", True),
    (f"流量 Q = {Q:.0f} m³/h（{P.pump_flow_m3s:.2f} m³/s）", False),
    (f"系统水量 V = {V_API:.2f} m³（模型值）", False),
    (f"全环路水流时间 {H['total_cycle_min']} min（行程）", False),
    (f"周转 V/Q = {T_API_MIN:.1f} min = {60 / T_API_MIN:.1f} 次/h", False),
    (f"含轨槽 V'= {V_FIX:.2f} m³ → {T_FIX_MIN:.1f} min", False),
    (f"清洁工况轴功率 {CONFLICTS['c3']['main_kw_single']} kW @ {CONFLICTS['c3']['main_head_m']} m", False),
    (f"管速 {H['v_pipe_mps']} m/s · 清扫矶后与齿缝防藻", False),
]
yy = KY1 - 0.025
for t, bold in kn:
    axR.text(0.04, yy, t, ha="left", va="top", fontsize=11 if bold else 9.9,
             fontweight="bold" if bold else "normal", color=C_ACC if bold else C_DARK, zorder=4)
    yy -= 0.034

fig.text(0.5, 0.020, "假设项（泵房布置、驱动箱端位、浊度目标、暴雨强度、过滤旁路比例等）均需水专业 / 设备厂家复核；"
         "本图为方案阶段检修与水质维护示意，不作施工依据。", ha="center", va="center", fontsize=10.5, color="#666666")

fig.savefig(OUT, dpi=200, facecolor="white")
plt.close(fig)

print("saved", OUT)
print(f"scheme={SCHEME_NAME}")
print(f"Q={Q} V_API={V_API} total_cycle_min={H['total_cycle_min']} pump_kw={H['pump_power_kw']} head={H['total_head_m']}")
print(f"T_API_min={T_API_MIN:.2f} turns/h={60 / T_API_MIN:.2f}  trench_w={TRENCH_W:.2f} trench_vol={V_TRENCH:.2f}"
      f" V_fix={V_FIX:.2f} T_fix_min={T_FIX_MIN:.2f} turns/h={60 / T_FIX_MIN:.2f}")
print(f"pipe_d={PIPE_D:.3f} S_PUMP={S_PUMP:.2f} S_RISER={S_RISER:.2f} S_END={S_END:.2f} pav={PAV.label} zmax={PAV.zmax}")
print(f"basin_vol={V_BASIN:.3f} freeboard_vol={V_FREEBOARD:.2f} tier1_z={Z_TIER1:.2f} trench_z={Z_TRENCH:.2f}")
print(f"x_w={x_w:.2f} x_e={x_e:.2f} z_c={TRK.z_center:.3f} ex_left={ex_left:.2f} ex_mid={ex_mid:.2f}")
print(f"water_area={LED['total_water_display_area_m2']} pool_area={LED['pool_area_m2']} gross={LED['gross_site_area_m2']}")
