"""draw_gh_sweeps.py - 「参数化生成流程」展板图：电池组总图 + 三组参数扫掠（形态 + 指标）。

数据全部来自 gh_build_report.json（由 Rhino 8 内的原生 GH 定义求解得到）：
- 形态：原生电池输出的明渠水面边、展柜中心、石桥/踏步包络、XZ 轨道采样点；
- 指标：L5 Python 电池（liushang_core）输出。
电池组截图 gh_captures/gh_canvas_half.png 由 run_gh_build.ps1 -Capture + stitch_gh_canvas.py 生成；
缺图时退回到按报告统计的电池类型条形图。
"""

import json
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import gridspec  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

from liushang_core import SiteGeometryBuilder, build_default_comparison_schemes  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
REPORT = os.path.join(HERE, "gh_build_report.json")
CANVAS = os.path.join(HERE, "gh_captures", "gh_canvas_half.png")
OUT = os.path.join(HERE, "v2_gh_parametric_flow.png")

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC"]
plt.rcParams["axes.unicode_minus"] = False
INK, WATER, AMBER, RED, GREEN = "#0f172a", "#0284c7", "#d97706", "#dc2626", "#16a34a"


def _params():
    return next(p for n, p in build_default_comparison_schemes() if n.startswith("V2-A"))


def _site_outline(ax, p, lw=0.6):
    for pts in SiteGeometryBuilder(p).get_step_polylines().values():
        ax.plot([q[0] for q in pts], [q[1] for q in pts], color="#94a3b8", lw=lw)
    ax.add_patch(Rectangle((0, 0), p.site_length_x, p.site_depth_y, fill=False, ec="#64748b", lw=lw))


def _panel_canvas(ax, rep):
    ax.set_axis_off()
    rt = rep["roundtrip_gh"]
    if os.path.exists(CANVAS):
        img = plt.imread(CANVAS)
        h, w = img.shape[:2]
        top = int(h * 0.02)
        bottom = int(h * 0.58)
        ax.imshow(img[top:bottom, :], interpolation="lanczos")
    else:
        bt = sorted(((v, k) for k, v in rt["by_type"].items()), reverse=True)[:18]
        ax.barh([k for _, k in bt], [v for v, _ in bt], color=WATER)
        ax.set_axis_on()
    natives = rt["object_count"] - rt["python_components"]
    ax.set_title(
        "① 原生电池组总图（Rhino 8 Grasshopper 实际求解截图）  电池/对象 %d 个 · 连线 %d 条 · Python 电池 %d 个（L5 指标 + L4b 亭簇）"
        % (rt["object_count"], rt["wire_count"], rt["python_components"]),
        loc="left", fontsize=12, fontweight="bold", color=INK)
    lanes = ["0 滑杆(AGENTS 端口名)", "0b 场地基准", "L1 Series→Ruled→Area 账本", "L2 曲水/三堰",
             "L3 Rectangle(R)→Evaluate Length", "L4 桥/台/亭/梯/升降", "L5 Python 指标", "L6 剖切/水舌", "输出端口"]
    ax.text(0.0, -0.06, "  →  ".join(lanes), transform=ax.transAxes, fontsize=8.6, color="#334155")
    ax.text(0.0, -0.12, "原生 %d 个对象，与同版 liushang_core 比对 %d 项（结果见 gh_build_report.json）"
            % (natives, len(rep["compare_with_core"])), transform=ax.transAxes, fontsize=8.6, color=GREEN)


def _form_channel(ax, p, rows):
    _site_outline(ax, p)
    cmap = plt.get_cmap("Blues")
    for i, s in enumerate(rows):
        col = cmap(0.35 + 0.6 * i / max(1, len(rows) - 1))
        for edge in s["geometry"]["channel"]:
            ax.plot([q[0] for q in edge], [q[1] for q in edge], color=col, lw=1.6)
        ax.text(12.0 + 4.0 * i, 3.4, "b=%.1f m" % s["value"], color=col, fontsize=8)
    ax.set_xlim(-0.5, p.site_length_x + 0.5)
    ax.set_ylim(-0.5, 5.2)
    ax.set_aspect("equal")
    ax.set_title("② ChannelWidth 0.8→2.0：明渠内缘后退，干踏边消失", loc="left", fontsize=10.5, fontweight="bold")
    ax.tick_params(labelsize=7)


def _form_speed(ax, p, rows):
    pts = rows[0]["geometry"]["rail"]
    ax.plot([q[0] for q in pts], [q[1] for q in pts], color="#78716c", lw=1.0)
    ax.axhline(p.pool_water_z, color=WATER, lw=1.0)
    ax.fill_between([0, p.pool_length_x], p.pool_bottom_z - p.pool_trench_depth_m, p.pool_water_z,
                    color="#bae6fd", alpha=0.5)
    for s in rows:
        dwell = s["l5"]["DwellSec"]
        ax.text(0.3, 0.5 - 0.14 * rows.index(s),
                "v=%.2f  周期 %.1f min  停留 %.0f s  速度比 %.2f"
                % (s["value"], s["l5"]["CycleMin"], dwell, s["l5"]["SpeedRatio"]),
                fontsize=7.6, color=AMBER if abs(s["value"] - p.showcase_speed_mps) < 1e-9 else "#475569")
    geo = rows[1]["geometry"]
    sizes = geo.get("case_dimensions", [(p.showcase_width_x, p.showcase_depth_y, p.showcase_height_z)]*len(geo["cases"]))
    for c, (w, _, h) in zip(geo["cases"], sizes):
        vis = c[2] + .5*h > p.pool_water_z
        ax.add_patch(Rectangle((c[0] - .5*w, c[2] - .5*h), w, h,
                               fc=AMBER if vis else "#a8a29e", ec="#451a03", lw=.4))
    ax.set_xlim(-0.5, p.pool_length_x + 0.5)
    ax.set_ylim(p.pool_bottom_z - p.pool_trench_depth_m - 0.1, 0.65)
    ax.set_title("③ ShowcaseSpeed 0.03→0.10：XZ 闭环不变，节奏改变", loc="left", fontsize=10.5, fontweight="bold")
    ax.tick_params(labelsize=7)


def _form_bridge(ax, p, rows):
    _site_outline(ax, p)
    y0 = p.cascade_center_y - 0.5 * p.weir_width_bw - 0.10
    y1 = p.cascade_center_y + 0.5 * p.weir_width_bw + 0.10
    ax.add_patch(Rectangle((p.pool_length_x, y0), p.site_length_x - p.east_margin - p.pool_length_x, y1 - y0,
                           fc="#bae6fd", ec=WATER, lw=0.8))
    ax.text(p.pool_length_x + 0.2, y1 + 0.15, "跌水区（不得遮挡）", fontsize=7.5, color=WATER)
    for s in rows:
        ok = s["l5"]["BridgeOK"]
        for bb in s["geometry"]["bridge"]:
            ax.add_patch(Rectangle((bb[0], bb[1]), bb[3] - bb[0], bb[4] - bb[1], fill=False,
                                   ec=GREEN if ok else RED, lw=1.4, ls="-" if ok else "--"))
        ax.text(p.site_length_x + 0.3, s["value"], "y=%.1f %s" % (s["value"], "通过" if ok else "冲突：压跌水"),
                fontsize=7.6, color=GREEN if ok else RED, va="center")
    ax.set_xlim(p.pool_length_x - 1.0, p.site_length_x + 3.2)
    ax.set_ylim(4.5, p.colonnade_face_y + 0.4)
    ax.set_aspect("equal")
    ax.set_title("④ BridgeCenterY 6.0→8.0：越过 y=7.45 即触发冲突", loc="left", fontsize=10.5, fontweight="bold")
    ax.tick_params(labelsize=7)


def _metric(ax, rows, key, label, color, fmt="%.1f", ref=None, extra=None, dy=6):
    xs = [s["value"] for s in rows]
    ys = [s["l5"][key] for s in rows]
    ax.plot(xs, ys, "-o", color=color, lw=1.8, ms=4)
    for x, y in zip(xs, ys):
        ax.annotate(fmt % y, (x, y), textcoords="offset points", xytext=(0, dy), ha="center", fontsize=7, color=color)
    if ref is not None:
        ax.axvline(ref, color=AMBER, lw=1.0, ls=":")
    ax.set_ylabel(label, fontsize=8)
    ax.tick_params(labelsize=7)
    ax.grid(alpha=0.3, ls=":")
    if extra:
        extra(ax)


def main():
    rep = json.load(open(REPORT, encoding="utf-8"))
    p = _params()
    sw = rep["sweeps"]
    fig = plt.figure(figsize=(20, 15), facecolor="#f8fafc")
    gs = gridspec.GridSpec(3, 3, height_ratios=[1.2, 0.9, 0.8], hspace=0.30, wspace=0.18,
                           left=0.04, right=0.98, top=0.93, bottom=0.05)
    stage = "R10" if rep.get("r10_sweep") and rep["success"] else "原版 GH 存档 · R10 待重建"
    fig.suptitle(stage + "    |    原生 Grasshopper 电池组 → 三组参数扫掠 → 形态与指标联动（V2-A 基准）",
                 fontsize=17, fontweight="bold", color=INK, x=0.04, ha="left")
    _panel_canvas(fig.add_subplot(gs[0, :]), rep)
    _form_channel(fig.add_subplot(gs[1, 0]), p, sw["ChannelWidth"])
    _form_speed(fig.add_subplot(gs[1, 1]), p, sw["ShowcaseSpeed"])
    _form_bridge(fig.add_subplot(gs[1, 2]), p, sw["BridgeCenterY"])

    ax = fig.add_subplot(gs[2, 0])
    _metric(ax, sw["ChannelWidth"], "ChannelVelocity", "渠流速 m/s", WATER, "%.2f", p.channel_width_b)
    ax2 = ax.twinx()
    _metric(ax2, sw["ChannelWidth"], "ViewingCapacity", "站立容量 人", AMBER, "%.0f", dy=-12)
    ax.set_xlabel("ChannelWidth (m)  ·  窄渠流急、容量大；整级宽渠流缓（选 2.0）", fontsize=8)

    ax = fig.add_subplot(gs[2, 1])
    _metric(ax, sw["ShowcaseSpeed"], "DwellSec", "3 m 视窗停留 s", AMBER, "%.0f", p.showcase_speed_mps)
    ax2 = ax.twinx()
    _metric(ax2, sw["ShowcaseSpeed"], "Score", "综合评分", INK, "%.1f", dy=-12)
    ax.set_xlabel("ShowcaseSpeed (m/s)  ·  0.04 时停留 75 s、评分最高（“水急觞缓”）", fontsize=8)

    ax = fig.add_subplot(gs[2, 2])
    _metric(ax, sw["BridgeCenterY"], "Score", "综合评分", INK, "%.1f", p.bridge_center_y)
    ax.axvspan(7.45 - 0.5 * p.bridge_width_m, 8.1, color="#fee2e2", alpha=0.6)
    ax.text(7.0, min(s["l5"]["Score"] for s in sw["BridgeCenterY"]) + 0.5, "BridgeOK=False 区", color=RED,
            fontsize=7.5)
    ax.set_xlabel("BridgeCenterY (m)  ·  冲突校验在 GH 原生电池与 L5 两处同时给出", fontsize=8)

    fig.text(0.04, 0.012, "数据来源：gh_build_report.json（Rhino 8.5 Grasshopper 求解）；形态取原生电池输出几何，"
             "指标取 L5 Python 电池（liushang_core）。滑杆取对应版本 V2-A 默认值。", fontsize=8.5, color="#475569")
    fig.savefig(OUT, dpi=180, facecolor=fig.get_facecolor())
    print("wrote", OUT)


if __name__ == "__main__":
    main()
