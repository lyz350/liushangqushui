# -*- coding: utf-8 -*-
"""R10 | B1-04 and presentation. All plots use the simulated Leq minute series."""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, FancyArrowPatch
import numpy as np

from liushang_core import build_default_comparison_schemes
import noise_control as nc

INK = "#143744"
SOFT = "#43636b"
BLUE = "#006e81"
COPPER = "#b34c29"
FILL = "#deecea"
LINE = "#cedcdb"
plt.rcParams.update({"font.sans-serif": ["Microsoft YaHei", "SimHei", "DejaVu Sans"],
                     "axes.unicode_minus": False, "axes.spines.right": False, "axes.spines.top": False,
                     "axes.edgecolor": LINE, "text.color": INK, "xtick.color": SOFT, "ytick.color": SOFT,
                     "font.size": 11})


def step_reference(p):
    x = np.linspace(53, 65, 481)
    pick = [nc.request(p, n) for n in x]
    return x, np.array([nc.water_level(p, nc.FLOWS[k-1], nc.need_plate(p, k, n))
                        for k, n in zip(pick, x)])


def draw(out="v2_noise_control.png"):
    p = build_default_comparison_schemes()[0][1]
    op = nc.steady(p)
    day = nc.daily_simulation(p, trace=True)
    time, noise, gear, teeth, level, _ = np.array(day["trace"]).T
    time /= 60
    modes = nc.operating_points(p)
    fig = plt.figure(figsize=(18, 9), dpi=200, facecolor="white")

    def label(x, y, s, size=11, color=INK, bold=False, ha="left"):
        fig.text(x, y, s, ha=ha, va="center", fontsize=size, color=color,
                 weight="bold" if bold else "normal")

    label(.028, .946, "水声能覆盖多远？", 24, INK, True)
    label(.24, .942, "三档变频与可翻齿板     /     读数为设计假设，待现场实测", 15, SOFT)
    label(.97, .945, "R10    ·    声景分析     /     B1-04", 13, BLUE, True, "right")
    steps = [
        ("01    双麦采集", "A  混合声    B  水声\n同点折算 · Leq 1 min"),
        ("02    能量差分", "线性能量 A 减 kB，k = 1\n余量 < 10% 判无效"),
        ("03    选档与驻留", "瞄准 N − 1.5，迟滞 ±0.3 dB\n驻留 10 min · 每小时最多 6 次"),
        ("04    变频泵   /   一用一备", "130   /   173   /   216 m³/h\n" + "   /   ".join("%.1f" % v["frequency_hz"] for v in modes) + " Hz"),
        ("05    三级堰口", "三档仍低于 N − 3 才翻齿\n500–2000 Hz · 样板待测"),
    ]
    for i, (title, content) in enumerate(steps):
        x = .028 + .194*i
        fig.add_artist(Rectangle((x, .759), .169, .133, fc="#edf4f2", ec="none", transform=fig.transFigure))
        label(x+.009, .865, title, 12, BLUE, True)
        label(x+.009, .804, content, 11.6)
        if i < 4:
            fig.add_artist(FancyArrowPatch((x+.17, .825), (x+.192, .825), arrowstyle="-|>",
                                          color=BLUE, lw=1.7, mutation_scale=14, transform=fig.transFigure))
    label(.032, .724, "故障保护    麦克风失效或校准偏差 > 5 dB 连续 30 min，按时段前馈并收齿，人工复位。", 11.6, COPPER, True)
    label(.97, .724, "偏好带   N − 3 ≤ W ≤ N    /    余量 M = W − N + 3，须在 0–3 dB 内", 11.6, SOFT, False, "right")

    for x, title in ((.032, "A    背景 N 与水声 W"), (.374, "B    假设日曲线与泵档位"), (.744, "C    各听点余量 M")):
        label(x, .663, title, 14.5, INK, True)
    label(.032, .618, "稳态选档    /    蓝绿色带为偏好区间", 11, BLUE)
    label(.374, .618, "校道课间 61.7–62.6，上课约 59，晚间 53–57 dB(A)", 11, SOFT)
    label(.744, .618, "一级 N = %.0f dB(A)    /    %d 档  %d m³/h" % (
        p.environment_noise_dba, op["gear"], op["flow_m3h"]), 11, BLUE)
    ax = fig.add_axes([.055, .30, .278, .275])
    x, w = step_reference(p)
    ax.fill_between(x, x-3, x, color="#cce6df")
    ax.step(x, w, where="post", color=BLUE, lw=2.6)
    ax.plot(x, x-1.5, lw=1, color="#7aa9a5", ls="--")
    for xx, yy, tag in ((55.4, 56.45, "130"), (58.60, 57.72, "173"), (60.18, 58.65, "216"), (63.1, 59.8, "216 + 齿")):
        ax.text(xx, yy, tag, color=BLUE, ha="center", weight="bold")
    ax.set(xlim=(53, 65), ylim=(52, 64), xticks=np.arange(53, 66, 2), xlabel="背景 N  /  dB(A)", ylabel="水声 W  /  dB(A)")
    ax.grid(axis="y", color=LINE, lw=.6)
    label(.032, .20, "三档水声    " + "  /  ".join("%.2f" % v["water_dba"] for v in modes) + "  dB(A)", 11.6, INK, True)
    label(.032, .161, "可调约 2.2 dB，翻齿再加 1.0 dB 为假设，待样板试验。", 10.8, COPPER)

    ax = fig.add_axes([.394, .394, .305, .18])
    ax.fill_between(time, noise-3, noise, color=FILL)
    ax.plot(time, noise, color=SOFT, lw=.95)
    ax.plot(time, level, color=BLUE, lw=1.85)
    ax.set(xlim=(0, 24), ylim=(49, 64), yticks=[50, 54, 58, 62], xticks=[])
    ax.grid(axis="y", color=LINE, lw=.6)
    ax.text(.02, .86, "背景 N", transform=ax.transAxes, color=SOFT)
    ax.text(.02, .54, "水声 W", transform=ax.transAxes, color=BLUE, weight="bold")
    ag = fig.add_axes([.394, .283, .305, .083])
    ag.step(time, gear, where="post", color=BLUE, lw=1.8)
    ag.scatter(time[teeth == 1], gear[teeth == 1], s=5, color=COPPER, zorder=3)
    ag.set(xlim=(0, 24), ylim=(.8, 3.45), yticks=[1, 2, 3], xticks=np.arange(0, 25, 3))
    ag.text(.98, .72, "橙点为翻齿", transform=ag.transAxes, ha="right", color=COPPER, fontsize=10)
    label(.375, .20, "主泵切换 %d 次    /    %.2f 对 %.2f kWh    /    节电 %.1f%%" % (
        day["switches"], day["kwh"], day["fixed_kwh"], day["saving_pct"]), 11.6, INK, True)
    label(.375, .161, "按 24 h 全天 216 常开对照，均不含旁滤与执行器用电。", 10.8, SOFT)

    am = fig.add_axes([.806, .316, .15, .253])
    am.axvspan(0, 3, color="#cce6df")
    am.axvline(0, color=BLUE, ls="--", lw=1)
    for i, v in enumerate(op["listeners"].values()):
        margin = v["margin_db"]
        color = BLUE if v["in_band"] else COPPER
        am.hlines(3-i, min(0, margin), max(0, margin), lw=2.0, color=color)
        am.plot(margin, 3-i, "o", ms=7, color=color)
        am.text(margin, 3-i+.23, "%+.1f" % margin, color=color, ha="center", weight="bold")
    am.set(xlim=(-17, 4), ylim=(-.45, 3.8), yticks=[3, 2, 1, 0], yticklabels=nc.LABELS, xticks=[-15, -10, -5, 0, 3])
    label(.744, .235, "全天落入偏好带    /    %s" % "、".join("%.1f%%" % t for t in day["in_band_pct"].values()), 10.5, SOFT)
    label(.744, .19, "近堰有效，南臂仍以道路声为主。", 12.6, INK, True)

    fig.add_artist(Rectangle((.028, .018), .945, .103, fc="#edf3f2", ec="none", transform=fig.transFigure))
    label(.038, .088, "假设    一级听点 (26, 7, +0.50)，距第二水舌半落差点 %.2f m。216 m³/h 标定 58.2 dB(A)，声功率随流量成正比。校道线源，三堰与石矶点源。"
          % np.linalg.norm(np.subtract(nc.REFERENCE, nc.weirs(p)[1])), 11.3)
    label(.038, .048, "泵曲线假设    H = 4(f/50)² − 1.40(Q/216)² m，泵效率 70%，电机与变频器合计 90%。堵塞工况三档需 54.2 Hz，超限先清网。偏好依据    Jeon 等 2010 · Galbrun 与 Ali 2013", 10.8, SOFT)
    fig.savefig(out)
    plt.close(fig)
    print(Path(out).resolve())


if __name__ == "__main__":
    draw()
