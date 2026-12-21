"""流觞曲水 R10 图解符号。平面和节点都使用模型几何，单位 m。"""
from matplotlib.patches import Circle, Polygon, Rectangle

import channel_banks
from liushang_core import ShowcaseTrackModel
import zun_display as main_case


def banks(ax, p, z=4, lw=1.5, water="#89c9db"):
    width = p.resolve_crowd_flow().effective_channel_width_b
    stones, outline, axis = channel_banks.profiles(p, width)
    ax.add_patch(Polygon(outline, fc=water, ec="#367b90", lw=.5, zorder=z))
    for shape in stones:
        ax.add_patch(Polygon(shape, fc="#958973", ec="#574f43", lw=.6, zorder=z+.1))
    ax.plot(*zip(*axis), color="#224658", lw=lw, solid_capstyle="round", zorder=z+.2)
    for x in (10.28, 17.28, 24.28, 29.75):
        ax.plot(x, p.south_margin+width/2, ">", color="#17445d", ms=2.6*lw, zorder=z+.3)


def zun_plan(ax, p, z=8, label=True):
    """R12 主展柜平面（函数名沿用 zun_plan 兼容旧调用）：台基对齐柱跨 10.40–13.00。"""
    for k, (key, (x0, x1, y0, y1)) in enumerate(main_case.plan_rects(p)):
        fc, ec = main_case.STYLE[key]
        ax.add_patch(Rectangle((x0, y0), x1-x0, y1-y0, fc=fc, ec=ec, lw=.6, zorder=z+.01*k))
    if label:
        ax.text(p.zun_x+1.42, p.zun_y, "主展柜  台基 2.60×1.00（一柱跨）", ha="left", va="center",
                fontsize=7.5, color="#383628", zorder=z+.2)


def case_plan(ax, p, z=7):
    for q in sorted(ShowcaseTrackModel(p).get_all_poses(), key=lambda q: q.is_visible):
        x, y = q.center.x, q.center.y
        w, d, _ = q.size
        face = {"L": "#ae582f", "M": "#d28d48", "S": "#baa378"}[q.grade] if q.is_visible else "none"
        ax.add_patch(Rectangle((x-w/2, y-d/2), w, d, fc=face, ec="#78442c" if q.is_visible else "#456e83",
                               lw=.65, ls="-" if q.is_visible else ":", zorder=z))
        if q.is_visible:
            ax.text(x, y, q.grade, fontsize=6.4, weight="bold", ha="center", va="center",
                    color="white", zorder=z+.1)


def zun_section(ax, y, z, layer=10, p=None):
    """R12 主展柜南北剖面，柜心置于 y、池底置于 z（函数名沿用 zun_section 兼容旧调用）。"""
    from dataclasses import replace
    from liushang_core import SiteParameters
    p = replace(p or SiteParameters(), zun_y=y)
    dz = z - p.pool_bottom_z
    for k, (key, loop) in enumerate(main_case.section_yz(p)):
        fc, ec = main_case.STYLE[key]
        ax.add_patch(Polygon([(a, b + dz) for a, b in loop], fc=fc, ec=ec, lw=.6,
                             alpha=.55 if key == "glass" else 1., zorder=layer+.01*k))


def south_lectern_cut(spec, cut_x):
    """True YZ outline where A-A cuts the southern desk's west side plate."""
    from lectern_detail import lectern_parts_for_spec
    if spec.kind != "lectern":
        return [[(spec.ymin, spec.zmin), (spec.ymax, spec.zmin),
                 (spec.ymax, spec.zmax), (spec.ymin, spec.zmax)]]
    loops = []
    for part in lectern_parts_for_spec(spec):
        xs = [v[0] for v in part.vertices]
        if min(xs) <= cut_x <= max(xs):
            loops.append([(y, z) for _, y, z in part.vertices[:len(xs)//2]])
    return loops
