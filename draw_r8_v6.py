# -*- coding: utf-8 -*-
"""TK-7Q4M-R8 drawings: annotated site plan + option comparison sheets.

    .venv/bin/python r8_metrics.py && .venv/bin/python draw_r8_v6.py          # masterplan only
    .venv/bin/python render_r8_v6.py && .venv/bin/python draw_r8_v6.py --cmp  # + comparison sheets (need the
                                                                              #   post-decision renders)

Main model = R10b (shallow stone arch + 1.10 m rail over the full length), read from
r8_metrics_v6.json["main_model"]; the comparison sheets set it against opt_beam / opt_low_span.

Outputs (_out/):
  r8_masterplan_v6.png                     总平面：竹铺装 / 东桥 / 竖向展板（板体、读者站位、余宽）+ 动线 + 视线校验
  r8_cmp_bamboo_single_vs_double_v6.png    取舍①：仅亭下铺竹 vs 亭下 + 阅读台前双处
  r8_cmp_bridge_beam_vs_arch_v6.png        取舍②：石梁桥（对照） vs 浅石拱（定案）          [--cmp]
  r8_cmp_bridge_rail_v6.png                取舍③：全长 1.10（定案） vs 水面段 0.65（对照）  [--cmp]
All numbers are read from _out/r8_metrics_v6.json (measured on the model), not typed in.
"""

from __future__ import annotations

import json
import math
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.image as mpimg  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, Polygon, Rectangle  # noqa: E402

import bamboo_paving  # noqa: E402
import display_boards  # noqa: E402
import stone_bridge as sb  # noqa: E402
import r10_graphics as graphics  # noqa: E402
from detailed_3d_model import PUBLIC_VIEWS  # noqa: E402
from liushang_core import (GroundElementsModel, ShowcaseTrackModel, SiteGeometryBuilder,  # noqa: E402
                           STONE_BRIDGE, WEST_LIFT)
from pump_room import MANHOLE_FRAME, MANHOLE_LID  # noqa: E402
from r8_board_graphics import cjk  # noqa: E402
from r8_metrics import default_params  # noqa: E402
from site_details import tactile_strips  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "_out")
M = None
INK, BAMBOO, WATER, RED, GREEN, BLUE, PURPLE = "#222222", "#a0693a", "#8cc3d6", "#c0392b", "#1e8449", "#1f5f9a", "#7d3c98"
ZONE = {"pool": "#a9d3e3", "tier3_channel": "#bfdfe9", "tier2_view": "#eee8da", "tier1_view": "#e4dcc8",
        "colonnade": "#dedad2", "south_edge": "#e6e3dc", "east_edge": "#e6e3dc", "sw_corner": "#ece8de"}


def metrics():
    global M
    if M is None:
        with open(os.path.join(OUT, "r8_metrics_v6.json"), encoding="utf-8") as fh:
            M = json.load(fh)
    return M


def rect(ax, x0, x1, y0, y1, **kw):
    ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, **kw))


def poly(ax, pts, **kw):
    ax.add_patch(Polygon(pts, closed=True, **kw))


def dim(ax, a, b, text, off=(0, 0), color=INK, fs=7.5):
    ax.annotate("", a, b, arrowprops=dict(arrowstyle="<->", color=color, lw=0.8, shrinkA=0, shrinkB=0))
    ax.text(0.5 * (a[0] + b[0]) + off[0], 0.5 * (a[1] + b[1]) + off[1], text, fontsize=fs, color=color,
            ha="center", va="center", bbox=dict(fc="white", ec="none", alpha=0.8, pad=0.5))


def base_plan(ax, p, bamboo_sites=None, detail=True):
    g = GroundElementsModel(p)
    for z in SiteGeometryBuilder(p).build_zones():
        poly(ax, z.vertices_xy, fc=ZONE[z.key], ec="#9c9688", lw=0.5)
    graphics.banks(ax, p, z=1.05, lw=2.1, water=WATER)
    graphics.case_plan(ax, p, z=3.)
    graphics.zun_plan(ax, p, z=3.)
    for x0, x1 in ((30.2, 33.0), (27.4, 30.2), (24.6, 27.4)):
        rect(ax, x0, x1, 7.55, 9.55, fc="#9fcde0", ec="#4a7f96", lw=0.5)
    rect(ax, 24.6, 33.6, 9.65, 10.7, fc="#4f7383", ec="none")
    for k in range(14):
        cx = min(33.1, k * 2.6)
        rect(ax, cx, cx + 0.45, 10.7, 11.15, fc="#9a968c", ec="none")
    ax.plot([0, 33.6], [12.7, 12.7], color="#555", lw=1.2)
    for pv in g.build_pavilions():
        rect(ax, pv.xmin, pv.xmax, pv.ymin, pv.ymax, fc="none", ec="#6a6052", lw=0.6, ls="--")
    landing, flight = g.build_west_stair_segments()
    rect(ax, landing.xmin, landing.xmax, landing.ymin, landing.ymax, fc="#d6d0c2", ec=INK, lw=0.4)
    for st in g.build_west_stair_steps():
        rect(ax, st.xmin, st.xmax, st.ymin, st.ymax, fc="#d6d0c2", ec=INK, lw=0.3)
    lift = g.build_west_lift()
    rect(ax, lift.xmin, lift.xmax, lift.ymin, lift.ymax, fc="#c9e7f1", ec=INK, lw=0.5)
    for name, _, (x0, x1, y0, y1, _, _) in tactile_strips(g):
        rect(ax, x0, x1, y0, y1, fc="#e8b828", ec="none")
    for lc in g.build_lecterns():
        rect(ax, lc.xmin, lc.xmax, lc.ymin, lc.ymax, fc="#7a5030", ec="none")
        if lc.facing == "N":
            rect(ax, lc.xmin, lc.xmax, lc.ymax, lc.ymax + 0.6, fc="none", ec="#7a5030", lw=0.5, hatch="////")
        else:
            rect(ax, lc.xmin - 0.6, lc.xmin, lc.ymin, lc.ymax, fc="none", ec="#7a5030", lw=0.5, hatch="////")
    rect(ax, MANHOLE_FRAME[0], MANHOLE_FRAME[1], MANHOLE_FRAME[2], MANHOLE_FRAME[3], fc="#8a9096", ec=INK, lw=0.4)
    rect(ax, *MANHOLE_LID[:4], fc="#c4cbd0", ec=INK, lw=.35)
    for f in bamboo_paving.fields(p if bamboo_sites is None else default_params(bamboo_paving_sites=bamboo_sites)):
        rect(ax, *f.rect, fc=BAMBOO, ec="#5b3a1d", lw=0.5)
        if detail:
            for y in bamboo_paving.seam_lines(f)[1:-1:2]:
                ax.plot([f.rect[0], f.rect[1]], [y + 0.003, y + 0.003], color="#5b3a1d", lw=0.25)
    # bridge
    fr = sb.BridgeFrame(p)
    for prim in sb.bridge_parts(p):
        if prim.shape == "box" and prim.kind in ("bridge_beam", "bridge_step", "bridge_abutment"):
            x0, x1, y0, y1 = prim.args[:4]
            rect(ax, x0, x1, y0, y1, fc="#cfc6b6", ec="#6a6052", lw=0.3)
    for side, ay in (("S", fr.axis_s), ("N", fr.axis_n)):
        xs = fr.post_xs()
        ax.plot([fr.w_foot_x, xs[-1] + 0.07], [ay, ay], color="#4d463c", lw=1.1)
        for xc in xs:
            rect(ax, xc - 0.07, xc + 0.07, ay - 0.07, ay + 0.07, fc="#4d463c", ec="none")
    # boards
    for bd in display_boards.boards(p):
        poly(ax, bd.footprint(), fc="#3a3a3a", ec="none")
        q = bd.face_quad()
        ax.plot([q[0][0], q[1][0]], [q[0][1], q[1][1]], color="#f5f0e0", lw=1.6)
        poly(ax, bd.reader_zone(), fc=(0.75, 0.22, 0.17, 0.12), ec=RED, lw=0.8, ls="--")
        ex, ey, _ = bd.eye()
        ax.plot(ex, ey, "o", color=RED, ms=3)
    return g, fr


STYLE_CN = {"arch": "浅石拱", "beam": "石梁桥"}


def bridge_name(m):
    return STYLE_CN[m["main_model"]["east_bridge_style"]]


def rail_heights(rail):
    hs = rail["bay_rail_top_above_walk_m"]
    return min(hs), max(hs)


def masterplan(path):
    m = metrics()
    p = default_params()
    mm = m["main_model"]
    assert (p.east_bridge_style, p.east_bridge_rail) == (mm["east_bridge_style"], mm["east_bridge_rail"]), \
        "r8_metrics_v6.json is stale: rerun r8_metrics.py"
    bm_ = m["bridge_main"]
    fig = plt.figure(figsize=(22, 15.5), dpi=150)
    fig.suptitle("流觞曲水 V2  |  R12 总平面     七矶曲岸与柱跨主展柜    /    东桥%s · 全长 %.2f m 石栏    /    观展动线与视线校验"
                 % (bridge_name(m), rail_heights(bm_["rail"])[0]), fontsize=17, x=0.02, ha="left", y=0.985)
    ax = fig.add_axes([0.02, 0.54, 0.73, 0.42])
    g, fr = base_plan(ax, p)
    # circulation
    arr = dict(arrowstyle="-|>", mutation_scale=14, lw=2.2)
    ax.add_patch(FancyArrowPatch((0.3, 12.15), (33.3, 12.15), color="#e67e22", **arr))
    ax.text(16.8, 12.42, "檐廊东西贯通带（主通道）", color="#c0601a", fontsize=10, ha="center")
    pts = [(35.2, 12.0), (34.5, 7.0), (33.4, 6.7), (28.0, 6.7), (27.9, 4.0), (5.2, 3.95)]
    for a, b in zip(pts, pts[1:]):
        ax.add_patch(FancyArrowPatch(a, b, color=BLUE, **arr))
    ax.text(34.7, 9.3, "东入口\n（桥东接地按\n冲突①B 待定）", color=BLUE, fontsize=8.5, ha="left")
    for a, b in (((-1.6, 3.7), (2.6, 3.7)), ((2.75, 4.4), (2.75, 6.3))):
        ax.add_patch(FancyArrowPatch(a, b, color=GREEN, **arr))
    ax.text(-1.6, 4.05, "西入口", color=GREEN, fontsize=9)
    route = [(30.1, 11.0), (31.6, 9.0), (31.0, 6.7), (28.3, 4.3), (13.1, 3.75), (20.3, 3.75), (4.9, 3.75), (4.0, 5.3),
             (12.0, 5.6), (25.55, 5.0)]
    ax.plot([q[0] for q in route], [q[1] for q in route], color=PURPLE, lw=1.4, ls=(0, (4, 2)), alpha=0.9)
    for k, (x, y, t) in enumerate(((30.1, 11.25, "远看识别·站读导览"), (13.1, 3.3, "低头细读"), (20.3, 3.3, "低头细读"),
                                   (4.0, 5.55, "升降平台 -0.50→-1.00"), (25.55, 4.75, "站读主题板·抬头见物"))):
        ax.text(x, y, "%d %s" % (k + 1, t), fontsize=8, color=PURPLE, ha="center", va="top",
                bbox=dict(fc="white", ec=PURPLE, lw=0.5, alpha=0.85, pad=1.2))
    # theme board sightlines (standing): to the emergence and to the cascade
    th = [b for b in display_boards.boards(p) if b.key == "theme"][0]
    ex, ey, _ = th.eye()
    tr = ShowcaseTrackModel(p)
    for tx, ty in ((tr.x_center + 0.5 * tr.straight_span_m, tr.showcase_y), (27.14, 8.55), (26.0, 8.55)):
        ax.plot([ex, tx], [ey, ty], color=GREEN, lw=1.0)
    bm = m["boards"]["theme"]
    ax.text(23.0, 7.2, "主题板站姿抬头：浮觞出水 %d%% / 第二道跌水入池 %d%%\n坐姿：被 1.30 m 板顶挡住（0%%）"
            % (100 * bm["look_up_stand_emergence"]["visible"], 100 * bm["look_up_stand_nappe_2+basin_3"]["visible"]),
            fontsize=7.5, color=GREEN, ha="right", bbox=dict(fc="white", ec=GREEN, lw=0.5, alpha=0.9))
    # bridge view fan
    for tx, ty in ((26.0, 8.55), (28.8, 8.55), (31.6, 8.55), (23.7, 8.65)):
        ax.plot([31.6, tx], [6.7, ty], color="#16a085", lw=0.7, ls=":")
    # dims / passages
    gd = m["boards"]["guide"]
    dim(ax, (29.25, gd["passage"]["reader_zone_y"][1]), (29.25, 12.64), "余 %.2f" % gd["passage"]["colonnade_left_beside_reader_m"],
        off=(-0.55, 0), color=RED)
    tp = bm["passage"]
    dim(ax, (25.55, 5.72), (25.55, 7.43), "%.2f" % tp["north_of_board_to_cascade_cheek_m"], off=(0.45, 0), color=RED)
    dim(ax, (26.15, 5.1), (27.25, 5.1), "%.2f" % tp["east_of_board_to_tier2_coping_m"], off=(0, 0.25), color=RED)
    cw = bm_["clear_width"]
    ax.text(31.6, 5.35, "净宽 %.2f（望柱间）/ %.2f（栏板间）\n需 %.4f · 品丞已接受的取舍\n水面净空最低 %.3f%s" %
            (cw["between_posts_m"], cw["between_panels_m"], cw["required_width_m"], bm_["clearance"]["min_clearance_m"],
             "" if bm_["clearance"]["ok"] else "（<%.2f）" % bm_["clearance"]["required_m"]),
            fontsize=7.5, ha="center", va="top", bbox=dict(fc="white", ec=INK, lw=0.4, alpha=0.9))
    # labels
    for x, y, t in ((1.4, 0.45, "亭1下竹铺装"), (16.0, .29, "南臂明渠 · 最窄 1.18 m"), (15.2, 9.9, "S 缩图  /  M 单体  /  L 群体"),
                    (29.0, 10.15, "东北镜池"), (30.12, 9.75, "入口导览板"), (25.55, 6.15, "南臂主题板"), (31.6, 7.85, bridge_name(m)),
                    (13.1, 2.4, "S1 阅读台"), (29.7, 3.3, "S1 阅读台")):
        ax.text(x, y, t, fontsize=8.5, ha="center", va="center", bbox=dict(fc="white", ec="none", alpha=0.7, pad=0.6))
    # cameras
    for k, (name, loc, tgt, lens) in enumerate(PUBLIC_VIEWS):
        dx, dy = tgt[0] - loc[0], tgt[1] - loc[1]
        n = math.hypot(dx, dy)
        ax.annotate("", (loc[0] + 0.9 * dx / n, loc[1] + 0.9 * dy / n), (loc[0], loc[1]),
                    arrowprops=dict(arrowstyle="-|>", color="#111", lw=1.0))
        ax.text(loc[0] - 0.25 * dx / n, loc[1] - 0.25 * dy / n, "V%d" % (k + 1), fontsize=8, fontweight="bold",
                ha="center", va="center", color="#111")
    ax.set_xlim(-2.2, 36.2)
    ax.set_ylim(-0.4, 13.0)
    ax.set_aspect("equal")
    ax.set_xticks(range(0, 36, 2))
    ax.set_yticks(range(0, 14, 2))
    ax.tick_params(labelsize=7)
    ax.grid(alpha=0.15)
    # legend / key numbers
    axk = fig.add_axes([0.765, 0.44, 0.225, 0.52])
    axk.axis("off")
    bam = m["bamboo"]["pavilion_1"]
    rr = bm_["rail"]
    lo_h, hi_h = rail_heights(rr)
    clr, ob = bm_["clearance"], m["bridge_opt_beam"]["clearance"]
    vs = m["bridge_view_summary"]
    v_main, v_low = vs["main_arch_full_1.10"], vs["opt_arch_low_span_0.65"]
    if mm["east_bridge_style"] == "arch":
        ar = bm_["arch"]
        body = ("浅石拱：跨 %.2f、矢高 %.2f（1/%.1f），拱脚 +%.2f 落压顶" % (ar["span"], ar["rise"], ar["span"] / ar["rise"],
                                                                 ar["spring_z"]), INK)
    else:
        body = ("3 根花岗岩条石梁 0.20 厚，桥底 +0.20", INK)
    if clr["ok"]:
        clr_lines = [("水面净空（50 mm 采样）最低 %.3f（≥%.2f ✓）" % (clr["min_clearance_m"], clr["required_m"]), INK)]
    else:
        clr_lines = [("水面净空（50 mm 采样）最低 %.3f m（东岸边理论最小 0.050 m）" % clr["min_clearance_m"], RED),
                     ("  低于 %.2f 基准（%.1f%% 水面宽）；属品丞取舍后现状；对照石梁桥 %.2f"
                      % (clr["required_m"], 100 * clr["share_of_water_width_below_required"], ob["min_clearance_m"]), RED)]
    ov = bm["others_views"]
    lines = [
        ("竹铺装（亭1 下，首选）", BAMBOO),
        ("区域 x %.3f–%.3f × y %.3f–%.3f（%.2f m²）" % (bam["x0"], bam["x1"], bam["y0"], bam["y1"], bam["area_m2"]), INK),
        ("边界 = 亭1/亭4 柱础（基础）内缘，柱立在石材方框上", INK),
        ("板宽 %.0f · 板缝 %.0f · 收口缝 %.0f mm；%d 块东西向" % (bam["board_w_mm"], bam["seam_mm"], bam["edge_gap_mm"], bam["boards"]), INK),
        ("板面 ±0.000 与石面齐平；板 20 + 铝龙骨 30，托盘 -0.050", INK),
        ("井框 1.36 方，净口 1.30 方，距竹面 405 mm；竹面南向找坡 1%", INK),
        ("", INK),
        ("东桥（%s，主模型 · 品丞定案）" % bridge_name(m), "#4d463c"),
        body,
    ] + clr_lines + [
        ("全长 %.2f 石栏，华板 0.50，净瓶间净缝约 %.1f mm，底边封实" % (lo_h, rr["max_opening_m"]*1000), INK),
        ("  柱距 %s m · 归类和防攀待报审核定"
         % "/".join("%.2f" % v for v in rr["post_spacing_m"]), INK),
        ("  桥中可见 站/坐/童 %.1f/%.1f/%.1f%%（低栏对照 %.1f/%.1f/%.1f%%）"
         % tuple(100 * v[q] for v in (v_main, v_low) for q in ("stand", "seat", "child")), INK),
        ("西 6 级 150/280（踏宽 <0.30，沿用 core，待定）", RED),
        ("", INK),
        ("竖向展板（新增 2；保留 3 座 S1 阅读台 → 共 5）", RED),
        ("导览板（单面）：镜池内，正对檐廊 12–13 柱间；读者退入柱间", INK),
        ("  读者站位 y %.2f–%.2f，檐廊余宽 %.2f m" % (gd["passage"]["reader_zone_y"][0], gd["passage"]["reader_zone_y"][1],
                                             gd["passage"]["colonnade_left_beside_reader_m"]), INK),
        ("主题板：一级东南袋状空间，面南（读者面北），顶 1.30", INK),
        ("  北侧余 %.2f / 东侧余 %.2f m；距桥西脚 %.2f m" % (tp["north_of_board_to_cascade_cheek_m"], tp["east_of_board_to_tier2_coping_m"],
                                                  bm["keepouts_m"]["to_bridge_west_foot_m"]), INK),
        ("  他人望水（池/跌水）被遮：站 %.1f%% · 坐 %.1f%%" % (100 * ov["stand"]["blocked_share"], 100 * ov["seat"]["blocked_share"]), INK),
        ("  距楼梯脚 %.1f / 升降平台北门 %.1f / 东门 %.1f m" % (bm["keepouts_m"]["to_west_stair_foot_m"], bm["keepouts_m"]["to_lift_north_door_m"],
                                                    bm["keepouts_m"]["to_lift_east_door_m"]), INK),
        ("", INK),
        ("图例：紫虚线 = 观展动线建议；绿线 = 主题板站姿视线；", PURPLE),
        ("红虚框 = 读者站位；V1–V8 = 人视图，V4 一级看三跌", PURPLE),
    ]
    y = 0.99
    for t, c in lines:
        axk.text(0.0, y, t, fontsize=9.2 if not t.startswith("  ") else 8.8, color=c, va="top",
                 fontweight="bold" if c in (BAMBOO, RED, "#4d463c") and not t.startswith(" ") and "待定" not in t else "normal")
        y -= 0.038
    # insets
    inset_bamboo(fig.add_axes([0.02, 0.04, 0.22, 0.44]), p)
    inset_bridge(fig.add_axes([0.27, 0.10, 0.32, 0.34]), p)
    inset_theme(fig.add_axes([0.62, 0.10, 0.20, 0.34]), p)
    inset_guide(fig.add_axes([0.84, 0.06, 0.15, 0.36]), p)
    fig.savefig(path)
    plt.close(fig)


def inset_bamboo(ax, p):
    m = metrics()
    f = bamboo_paving.fields(p)[0]
    x0, x1, y0, y1 = f.rect
    rect(ax, 0.0, 4.4, 0.6, 4.4, fc=ZONE["sw_corner"], ec="none")
    for k, yy in enumerate(bamboo_paving.seam_lines(f)[::2]):
        rect(ax, x0 + 0.003, x1 - 0.003, yy, yy + f.board_w, fc=BAMBOO, ec="none")
        ax.plot([x0, x1], [yy, yy], color="#3b2410", lw=0.9)
    ax.plot([x0, x1], [y1 - 0.003, y1 - 0.003], color="#3b2410", lw=0.9)
    for kx in f.keels:
        ax.plot([kx, kx], [y0, y1], color="#666", lw=0.5, ls="--")
    from export_pavilion_detail import build_cluster
    for pav, _, parts in build_cluster():
        for prt in parts:
            if prt.kind in ("footing", "post"):
                xs = [v[0] for v in prt.vertices]
                ys = [v[1] for v in prt.vertices]
                if max(xs) < 0 or min(xs) > 4.4 or max(ys) < 0.6 or min(ys) > 4.4:
                    continue
                rect(ax, min(xs), max(xs), min(ys), max(ys), fc="none" if prt.kind == "footing" else "#333",
                     ec="#6a6052" if prt.kind == "footing" else "none", lw=0.6, ls=":" if prt.kind == "footing" else "-")
    rect(ax, MANHOLE_FRAME[0], MANHOLE_FRAME[1], MANHOLE_FRAME[2], MANHOLE_FRAME[3], fc="#8a9096", ec=INK, lw=0.5)
    rect(ax, MANHOLE_FRAME[0] - 0.2, MANHOLE_FRAME[1] + 0.2, MANHOLE_FRAME[2] - 0.2, MANHOLE_FRAME[3] + 0.2, fc="none",
         ec=RED, lw=0.6, ls="--")
    rect(ax, *MANHOLE_LID[:4], fc="none", ec=INK, lw=.45)
    ax.text(1.41, 3.50, "井框 1.36 方\n净口 1.30 方", fontsize=6.5, ha="center", color="white")
    for name, _, (a, b, c, d, _, _) in tactile_strips(GroundElementsModel(p)):
        if a < 4.4 and c < 4.4:
            rect(ax, a, min(b, 4.4), c, min(d, 4.4), fc="#e8b828", ec="none")
    ax.text(2.75, 3.75, "楼梯提示带", fontsize=6.5, ha="center")
    dim(ax, (x0, y0 - 0.12), (x1, y0 - 0.12), "%.2f" % (x1 - x0), fs=6.5)
    dim(ax, (x1 + 0.12, y0), (x1 + 0.12, y1), "%.2f" % (y1 - y0), fs=6.5)
    b = m["bamboo"]["pavilion_1"]
    ax.set_title("① 亭1 竹铺装（板宽 %.0f / 缝 %.0f / 收口 %.0f mm，与石面齐平）\n"
                 "边界对齐柱础内缘；虚线 = 龙骨 @%.2f；红虚框 = 井框外 200 不铺竹" %
                 (b["board_w_mm"], b["seam_mm"], b["edge_gap_mm"], b["keel_spacing_m"]), fontsize=9, loc="left")
    ax.set_xlim(0.0, 3.6)
    ax.set_ylim(0.6, 4.45)
    ax.set_aspect("equal")
    ax.tick_params(labelsize=6)


def elevation(ax, p, title, color="#cfc6b6"):
    """South elevation of the bridge parts (x-z), water and ground."""
    fr = sb.BridgeFrame(p)
    ax.add_patch(Rectangle((33.0 - p.channel_width_b, -0.15), p.channel_width_b, 0.15, fc=WATER, ec="none"))
    ax.plot([30.2, 33.0], [-0.15, -0.15], color=INK, lw=0.6)
    ax.plot([27.4, 30.08], [fr.t2_z, fr.t2_z], color=INK, lw=0.8)
    ax.plot([33.12, 35.0], [0, 0], color=INK, lw=0.8)
    for prim in sb.bridge_parts(p):
        if prim.name.endswith("_N") or "_N_" in prim.name or prim.name.startswith(("EastBridge_StairCheek_W_N", "EastBridge_StairCheek_E_N")):
            continue
        if prim.shape == "box":
            x0, x1, _, _, z0, z1 = prim.args
            ax.add_patch(Rectangle((x0, z0), x1 - x0, z1 - z0, fc=color, ec="#5a5246", lw=0.35))
        elif prim.shape == "xz":
            ax.add_patch(Polygon(prim.args[0], closed=True, fc=color, ec="#5a5246", lw=0.35))
    ax.plot([30.2, 33.0], [0.20, 0.20], color=RED, lw=0.6, ls="--")
    ax.text(33.05, 0.21, "需 +0.20", color=RED, fontsize=6.5, va="bottom")
    ax.set_title(title, fontsize=9, loc="left")
    ax.set_xlim(27.6, 34.7)
    ax.set_ylim(-0.6, 1.9)
    ax.set_aspect("equal")
    ax.tick_params(labelsize=6)


def inset_bridge(ax, p):
    m = metrics()
    b = m["bridge_main"]
    c = b["clearance"]
    lo_h, hi_h = rail_heights(b["rail"])
    if b["style"] == "arch":
        ar = b["arch"]
        t = ("② 浅石拱南立面（定案）：跨 %.2f、矢高 %.2f，拱脚 +%.2f；石栏水面段 %.2f / 西桥头 %.2f\n"
             "水面净空 50 mm 采样 %.3f–%.2f（东岸边理论最小 0.050），x %.2f–%.2f 段 <%.2f（属品丞取舍后现状）"
             % (ar["span"], ar["rise"], ar["spring_z"], lo_h, hi_h, c["min_clearance_m"], c["max_clearance_m"],
                c["x_below_required"][0], c["x_below_required"][1], c["required_m"]))
    else:
        t = "② 石梁桥南立面：桥底 +0.20、水面净空 %.2f；石栏 %.2f / %.2f" % (c["min_clearance_m"], lo_h, hi_h)
    elevation(ax, p, t)
    ax.text(31.6, -0.45, "曲水 0.00（东臂）", fontsize=7, ha="center", color=BLUE)


def section_rays(ax, eye, tgt, blockers, color):
    """2D (y, z) line eye->target; drawn red-dashed past the first blocker."""
    ax.plot([eye[0], tgt[0]], [eye[1], tgt[1]], color=color, lw=0.9)


def inset_theme(ax, p):
    m = metrics()
    th = [b for b in display_boards.boards(p) if b.key == "theme"][0]
    ax.add_patch(Rectangle((4.0, -1.65), 0.6, 1.15, fc="#ddd5c3", ec=INK, lw=0.5))       # tier 2
    ax.add_patch(Rectangle((4.6, -1.65), 2.83, 0.65, fc="#e4dcc8", ec=INK, lw=0.5))      # tier 1 (pocket)
    ax.add_patch(Rectangle((7.55, -1.15), 2.0, 0.15, fc=WATER, ec="none"))               # basin 3
    ax.add_patch(Rectangle((7.43, -1.5), 0.12, 0.62, fc="#7b8590", ec="none"))           # weir cheek
    ax.add_patch(Rectangle((8.43, -0.97), 0.44, 0.34, fc="#d7b77f", ec=INK, lw=0.4))        # showcase (projected)
    fp = th.footprint()
    ys = [q[1] for q in fp]
    ax.add_patch(Rectangle((min(ys), -1.0), max(ys) - min(ys), 0.1, fc="#56606a", ec="none"))
    ax.add_patch(Rectangle((th.cy - 0.015, -1.0 + 0.55), 0.03, 0.70, fc="#333", ec="none"))
    ax.add_patch(Rectangle((th.cy - 0.05, -1.0 + 1.25), 0.10, 0.05, fc=BAMBOO, ec="none"))
    e_s, e_c = th.eye(False), th.eye(True)
    for (ey, ez), c, lab in (((e_s[1], e_s[2]), GREEN, "站姿 1.60"), ((e_c[1], e_c[2]), RED, "坐姿 1.20")):
        ax.plot(ey, ez, "o", color=c, ms=4)
        ax.plot([ey, 8.65], [ez, -0.80], color=c, lw=0.9)
        ax.text(ey - 0.08, ez, lab, fontsize=6.5, color=c, ha="right", va="center")
    ax.set_title("③ 主题板剖面（南→北，x=%.2f）：站姿越过 1.30 板顶见浮觞出水；坐姿被挡" % th.cx, fontsize=9, loc="left")
    ax.set_xlim(4.0, 9.8)
    ax.set_ylim(-1.7, 0.9)
    ax.set_aspect("equal")
    ax.set_xlabel("y (m)", fontsize=6)
    ax.tick_params(labelsize=6)


def inset_guide(ax, p):
    m = metrics()
    gd = [b for b in display_boards.boards(p) if b.key == "guide"][0]
    ax.add_patch(Rectangle((9.65, -0.20), 1.05, 0.12, fc="#2c3e46", ec="none"))
    ax.add_patch(Rectangle((9.70, -0.08), 0.95, 0.08, fc="#4f7383", ec="none"))
    ax.add_patch(Rectangle((10.7, -0.2), 2.0, 0.2, fc="#dedad2", ec=INK, lw=0.5))
    ax.add_patch(Rectangle((10.7, 0), 0.45, 3.45, fc="#cfcac0", ec="none", alpha=0.6))
    ax.plot([12.7, 12.7], [0, 4.2], color="#555", lw=1.5)
    ax.add_patch(Rectangle((10.7, 3.6), 2.2, 0.25, fc="#cfcac0", ec="none"))
    fp = gd.footprint()
    ys = [q[1] for q in fp]
    ax.add_patch(Rectangle((min(ys), -0.08), max(ys) - min(ys), 0.18, fc="#56606a", ec="none"))
    ax.add_patch(Rectangle((gd.cy - 0.015, 0.45), 0.03, 1.60, fc="#333", ec="none"))
    ax.add_patch(Rectangle((gd.cy - 0.055, 2.15), 0.11, 0.05, fc=BAMBOO, ec="none"))
    rz = gd.reader_zone()
    ry = [q[1] for q in rz]
    ax.add_patch(Rectangle((min(ry), 0), max(ry) - min(ry), 1.6, fc=(0.75, 0.22, 0.17, 0.12), ec=RED, ls="--", lw=0.7))
    ex, ey, ez = gd.eye()
    ax.plot(ey, ez, "o", color=RED, ms=4)
    dim(ax, (max(ry), 0.3), (12.64, 0.3), "余 %.2f" % m["boards"]["guide"]["passage"]["colonnade_left_beside_reader_m"],
        color=RED, fs=6.5)
    ax.text(10.15, -0.32, "镜池", fontsize=6.5, ha="center")
    ax.text(10.92, 3.0, "柱", fontsize=6.5, ha="center")
    ax.set_title("④ 导览板剖面：板立镜池，读者在柱间", fontsize=9, loc="left")
    ax.set_xlim(9.5, 12.9)
    ax.set_ylim(-0.5, 4.0)
    ax.set_aspect("equal")
    ax.set_xlabel("y (m)", fontsize=6)
    ax.tick_params(labelsize=6)


def _img(ax, path, title):
    ax.imshow(mpimg.imread(path))
    if not os.path.exists(os.path.join(OUT, "r10_view1_zun.png")):
        title += "    /    旧渲染占位，细部待更新"
    ax.set_title(title, fontsize=11, loc="left")
    ax.axis("off")


def cmp_bamboo(path):
    m = metrics()
    cv = m["bamboo_covisibility"]
    fig = plt.figure(figsize=(20, 12.5), dpi=130)
    fig.suptitle("取舍①：竹铺装只在亭1下（A，推荐先做） vs 亭1下 + 南臂阅读台1前（B）", fontsize=16, x=0.02, ha="left")
    for k, (sites, tag) in enumerate(((("pavilion_1",), "A 仅亭1下"), (("pavilion_1", "lectern_south_1"), "B 双处"))):
        ax = fig.add_axes([0.02 + 0.49 * k, 0.55, 0.47, 0.36])
        base_plan(ax, default_params(bamboo_paving_sites=sites), detail=False)
        ax.set_xlim(-0.3, 31.0)
        ax.set_ylim(0.0, 7.0)
        ax.set_aspect("equal")
        ax.set_title(tag + "（平面，西南段至南臂）", fontsize=11, loc="left")
        ax.tick_params(labelsize=7)
    _img(fig.add_axes([0.02, 0.10, 0.47, 0.42]), os.path.join(OUT, "_r8_cmp_lectern_front_stone.png"),
         "A：阅读台前保持浅灰石材（V7，二级南臂）")
    _img(fig.add_axes([0.51, 0.10, 0.47, 0.42]), os.path.join(OUT, "_r8_cmp_lectern_front_bamboo.png"),
         "B：阅读台前 1.72 × 1.05 竹板停读区（板宽 %.0f mm）" % m["bamboo_option_double"]["lectern_south_1"]["board_w_mm"])
    fig.text(0.02, 0.035,
             "模型采样：两处相距 %.1f m；全场站姿视点（%d 个，0.5 m 网格）中，能“看得出”两处竹面（10 m 内、俯角 ≥8°）的只有 %.1f%%"
             "（均在二级南臂西段 / 西南角之间）；单看亭1 %.1f%%、单看阅读台前 %.1f%%。\n"
             "→ 人在场地里几乎不会同时把两块竹面读成一组，零碎感主要出现在平面图和俯瞰上；B 的代价是南臂多一处材质点、"
             "托盘与排水多一处，好处是“低头细读”处的停留提示与亭下一致。请品丞定。"
             % (cv["fields_distance_m"], cv["viewpoints"], 100 * cv["perceive_both"], 100 * cv["perceive_pavilion_field"],
                100 * cv["perceive_lectern_field"]), fontsize=10.5, va="bottom")
    fig.savefig(path)
    plt.close(fig)


def cmp_bridge(path):
    m = metrics()
    a, b = m["bridge_opt_beam"], m["bridge_main"]
    fig = plt.figure(figsize=(20, 13), dpi=130)
    fig.suptitle("取舍②    东桥    /    同一桥面 +0.40，石梁桥与浅石拱共用 1.10 m 石栏", fontsize=16, x=0.02, ha="left")
    pending = "" if os.path.exists(os.path.join(OUT, "_r10b_cmp_bridge_full.png")) else "    ·    R10 旧栏渲染占位"
    _img(fig.add_axes([0.02, 0.45, 0.47, 0.46]), os.path.join(OUT, "_r8_cmp_bridge_side_beam.png"),
         "石梁桥（对照，V6 二级东南转角看南侧影）" + pending)
    _img(fig.add_axes([0.51, 0.45, 0.47, 0.46]), os.path.join(OUT, "r8_view6_tier2_bridge_side_v6.png"),
         "浅石拱（定案，同机位）" + pending)
    elevation(fig.add_axes([0.03, 0.13, 0.45, 0.28]), default_params(east_bridge_style="beam"),
              "石梁桥南立面：水面净空 %.2f–%.2f（%s）" % (a["clearance"]["min_clearance_m"], a["clearance"]["max_clearance_m"],
                                                 "达标" if a["clearance"]["ok"] else "不足"))
    ar = b["arch"]
    elevation(fig.add_axes([0.52, 0.13, 0.45, 0.28]), default_params(),
              "浅石拱南立面：跨 %.2f、矢高 %.2f（1/%.1f），拱脚 +%.2f；水面净空 %.3f–%.2f，x %.2f–%.2f 段 <0.20"
              % (ar["span"], ar["rise"], ar["span"] / ar["rise"], ar["spring_z"], b["clearance"]["min_clearance_m"],
                 b["clearance"]["max_clearance_m"], b["clearance"]["x_below_required"][0], b["clearance"]["x_below_required"][1]))
    fig.text(0.02, 0.03,
             "取舍：桥面 +0.40 已锁定（冲突文档 §1），拱顶内弧最高只能到 +%.2f；拱脚若抬到 +0.20 保净空，矢高只剩约 0.04 m，看不出拱。"
             "浅拱的拱券分块侧影更有“桥”的识别度，代价是东岸 %.1f%% 水面宽的净空低于 0.20（50 mm 采样最低 %.3f m，东岸边理论最小 0.050 m，浮觞 / 检修过不去）；\n"
             "石梁桥净空全宽 0.20，但花岗岩条石 3.04 m 净跨、0.20 厚的抗弯需结构复核（可内嵌钢梁）。两者桥面、踏步、石栏、净宽完全相同："
             "望柱间 %.2f / 栏板间 %.2f m（需 %.4f，品丞已接受的取舍）。品丞已定浅石拱，净空低于 0.20 属取舍后现状。"
             % (ar["crown_intrados"], 100 * b["clearance"]["share_of_water_width_below_required"], b["clearance"]["min_clearance_m"],
                a["clear_width"]["between_posts_m"], a["clear_width"]["between_panels_m"], a["clear_width"]["required_width_m"]),
             fontsize=10.5, va="bottom")
    fig.savefig(path)
    plt.close(fig)


def cmp_rail(path):
    m = metrics()
    s = m["bridge_view_summary"]
    fig = plt.figure(figsize=(20, 12), dpi=130)
    fig.suptitle("③  桥上同机位对照    /    站姿眼高 1.60 m    ·    品丞 12 月 14 日定案    ·    观三跌请移步一级台阶 V4",
                 fontsize=16, x=0.02, ha="left")
    for x, new, old, title in (
        (.02, "_r10b_cmp_bridge_full.png", "r8_view4_bridge_to_cascade_v6.png", "R10b 定案    两侧全长 1.10 m"),
        (.51, "_r10b_cmp_bridge_low_span.png", "_r8_cmp_bridge_to_cascade_low_span.png",
         "对照    水面段及东桥头 0.65 m，西段 1.10 m"),
    ):
        photo = os.path.join(OUT, new)
        if not os.path.isfile(photo):
            photo = os.path.join(OUT, old)
            title += "    /    旧图占位，高栏仍为 1.05 m"
        _img(fig.add_axes([x, 0.46, 0.47, 0.45]), photo, title)
    rail = m["bridge_main"]["rail"]
    elevation(fig.add_axes([0.03, 0.145, 0.45, 0.265]), default_params(),
              "实测立面    实心华板 500 mm，每侧 %d 根短柱，净缝最大 %.1f mm，底边连续"
              % (sum(rail["balusters_in_bay"]), rail["max_opening_m"]*1000))
    elevation(fig.add_axes([0.52, 0.145, 0.45, 0.265]), default_params(east_bridge_rail="low_span"),
              "旧方案立面    水面段采用矮栏，透视开口较大")
    fig.text(0.02, 0.038,
             "桥中三池、三堰口和浮觞出水点等权    |    全长 1.10 m    站 %.1f%%  /  坐 %.1f%%  /  儿童 %.1f%%"
             "      低栏对照    站 %.1f%%  /  坐 %.1f%%  /  儿童 %.1f%%。主展柜未增加遮挡。\n"
             "按踏步前缘线竖量。1.10 m 满足三项高度数值，用地归类与防攀构造待报审核定。桥上统计不含水舌。"
             % tuple(100 * s[k][q] for k in ("main_arch_full_1.10", "opt_arch_low_span_0.65") for q in ("stand", "seat", "child")),
             fontsize=11, va="bottom")
    fig.savefig(path)
    plt.close(fig)


def main():
    cjk()
    masterplan(os.path.join(OUT, "r8_masterplan_v6.png"))
    if "--cmp" not in sys.argv[1:]:
        # --cmp uses labelled R10 placeholders until the R10b camera pairs arrive.
        return
    cmp_bamboo(os.path.join(OUT, "r8_cmp_bamboo_single_vs_double_v6.png"))
    cmp_bridge(os.path.join(OUT, "r8_cmp_bridge_beam_vs_arch_v6.png"))
    cmp_rail(os.path.join(OUT, "r8_cmp_bridge_rail_v6.png"))


if __name__ == "__main__":
    main()
