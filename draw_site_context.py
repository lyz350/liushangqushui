"""draw_site_context.py - 场地关系图：ABCD 楼 DWG 底图（已对位缓存）+ 设计范围与主要到达方向。

底图来自 rhino8_import_align_and_capture.py 生成的 _dwg_cache/ABCD_aligned_*.3dm（米制、局部坐标，
原点 = 场地西南角 = DWG (3059395, 1467738) mm）。设计范围、分区与入口位置取自 liushang_core。
"""

import glob
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import rhino3dm  # noqa: E402
from matplotlib.patches import FancyArrowPatch, Polygon, Rectangle  # noqa: E402

from liushang_core import GroundElementsModel, SiteGeometryBuilder, build_default_comparison_schemes  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "v2_site_context.png")
VIEW = (-70.0, 110.0, -60.0, 75.0)  # 局部坐标 m：xmin, xmax, ymin, ymax
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei"]
plt.rcParams["axes.unicode_minus"] = False


def _sample(geom, n=24):
    name = type(geom).__name__
    if name == "LineCurve":
        a, b = geom.PointAtStart, geom.PointAtEnd
        return [(a.X, a.Y), (b.X, b.Y)]
    if name == "PolylineCurve":
        return [(geom.Point(i).X, geom.Point(i).Y) for i in range(geom.PointCount)]
    dom = geom.Domain
    return [(geom.PointAt(dom.T0 + (dom.T1 - dom.T0) * i / n).X, geom.PointAt(dom.T0 + (dom.T1 - dom.T0) * i / n).Y)
            for i in range(n + 1)]


def load_base():
    paths = sorted(glob.glob(os.path.join(HERE, "_dwg_cache", "ABCD_aligned_*.3dm")))
    if not paths:
        return []
    model = rhino3dm.File3dm.Read(paths[-1])
    x0, x1, y0, y1 = VIEW
    lines = []
    for obj in model.Objects:
        g = obj.Geometry
        if not isinstance(g, rhino3dm.Curve):
            continue
        bb = g.GetBoundingBox()
        if bb.Max.X < x0 or bb.Min.X > x1 or bb.Max.Y < y0 or bb.Min.Y > y1:
            continue
        lines.append(_sample(g))
    return lines


def main():
    p = next(par for n, par in build_default_comparison_schemes() if n.startswith("V2-A"))
    site = SiteGeometryBuilder(p)
    base = load_base()
    if not base:
        # An empty DWG background would silently lose the original context.
        if os.path.isfile(OUT):
            print("未找到对位缓存，保留已有场地关系图。R10 细部见总平面。")
            return
        raise FileNotFoundError("_dwg_cache/ABCD_aligned_*.3dm")
    fig, ax = plt.subplots(figsize=(16, 12), facecolor="white")
    for pts in base:
        ax.plot([q[0] for q in pts], [q[1] for q in pts], color="#94a3b8", lw=0.35)
    colors = {"pool": "#7dd3fc", "tier3_channel": "#38bdf8", "tier2_view": "#fde68a", "tier1_view": "#fcd34d",
              "colonnade": "#e2e8f0", "south_edge": "#cbd5e1", "east_edge": "#cbd5e1", "sw_corner": "#c4b5fd"}
    for z in site.build_zones():
        ax.add_patch(Polygon(z.vertices_xy, closed=True, fc=colors[z.key], ec="#0f172a", lw=0.6, alpha=0.9))
    import r10_graphics as graphics
    graphics.banks(ax, p, lw=.9)
    graphics.zun_plan(ax, p, label=False)
    ax.add_patch(Rectangle((0, 0), p.site_length_x, p.site_depth_y, fill=False, ec="#dc2626", lw=2.2))
    ax.text(p.site_length_x + 1.5, -2.5, "设计范围 %.1f × %.1f m = %.2f m²\n原点 = DWG (3059395, 1467738) mm"
            % (p.site_length_x, p.site_depth_y, p.site_length_x * p.site_depth_y), color="#dc2626", fontsize=10)
    br = GroundElementsModel(p).build_east_bridge()
    arrows = [
        ((p.site_length_x + 14.0, p.site_depth_y + 1.0), (p.site_length_x + 0.3, p.site_depth_y - 0.8),
         "东入口（主要/仪式性）\n经既有东台阶落檐廊→石桥", "#1d4ed8"),
        ((-16.0, p.site_depth_y + 1.0), (-0.3, p.site_depth_y - 0.8), "西入口（日常）\n经西南角南北直跑楼梯", "#15803d"),
        ((p.site_length_x * 0.5, p.site_depth_y + 14.0), (p.site_length_x * 0.5, p.site_depth_y + 0.3),
         "C 楼南侧檐廊（课间人流到达）", "#7c3aed"),
    ]
    for start, end, label, col in arrows:
        ax.add_patch(FancyArrowPatch(start, end, arrowstyle="-|>", mutation_scale=22, lw=2.2, color=col))
        ax.text(start[0], start[1] + 1.0, label, color=col, fontsize=10, ha="center", fontweight="bold")
    ax.plot([br.xmin, br.xmax], [br.ymin, br.ymin], color="#b91c1c", lw=2)
    ax.text(p.site_length_x * 0.5, -6.0, "南侧校内道路（视线与噪声来源）", ha="center", fontsize=10, color="#475569")
    ax.set_xlim(VIEW[0], VIEW[1])
    ax.set_ylim(VIEW[2], VIEW[3])
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    for side in ax.spines.values():
        side.set_visible(False)
    # 比例尺与指北
    sx, sy = VIEW[0] + 5, VIEW[2] + 5
    for i in range(4):
        ax.add_patch(Rectangle((sx + i * 5, sy), 5, 0.9, fc="black" if i % 2 == 0 else "white", ec="black", lw=0.6))
    for i in range(5):
        ax.text(sx + i * 5, sy - 2.5, str(i * 5), ha="center", fontsize=8)
    ax.text(sx + 22, sy - 2.5, "m", fontsize=8)
    ax.annotate("N", xy=(VIEW[1] - 8, VIEW[3] - 4), xytext=(VIEW[1] - 8, VIEW[3] - 14), ha="center", fontsize=14,
                fontweight="bold", arrowprops=dict(arrowstyle="-|>", lw=2, color="black"))
    ax.set_title("场地关系图：同济 CAUP A/B/C/D 楼与 C 楼南侧下沉广场（底图 ABCD楼.dwg，比例尺见左下）",
                 fontsize=14, fontweight="bold", loc="left")
    ax.text(VIEW[0] + 5, VIEW[3] - 5, "底图线条 %d 条（_dwg_cache 对位缓存）" % len(base), fontsize=9, color="#64748b")
    fig.savefig(OUT, dpi=200, bbox_inches="tight")
    print("wrote", OUT, len(base))


if __name__ == "__main__":
    main()
