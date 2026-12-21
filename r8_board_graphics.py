# -*- coding: utf-8 -*-
"""TK-7Q4M-R8: first-pass face graphics for the two vertical boards (板面试排).

    .venv/bin/python r8_board_graphics.py   # -> _out/r8_guide_board_face_v6.png, _out/r8_theme_board_face_v6.png

The guide board shows a simplified site plan turned to the reader's view (the
reader at the colonnade faces south, so south is up and east is on the left).
Texts are working copy for layout only; final curatorial text is 品丞's / the
curators' (as for the lectern slips).
"""

from __future__ import annotations

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.patches import FancyArrowPatch, Polygon, Rectangle  # noqa: E402

import bamboo_paving  # noqa: E402
import display_boards  # noqa: E402
from liushang_core import GroundElementsModel, SiteGeometryBuilder, SiteParameters  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "_out")
INK, PAPER, WATER, STONE, BAMBOO, RED = "#2b2b2b", "#efe9dc", "#7fb3c8", "#cfc8b8", "#9b6a3c", "#b03a2e"


def cjk():
    """Register a Simplified-Chinese font for matplotlib: an installed SC family (Windows: Microsoft YaHei /
    SimHei), else the SC face of a Noto CJK collection (.ttc) extracted to a temp .otf (matplotlib only
    reads the first face of a collection, which is the JP one)."""
    import glob
    import tempfile

    names = {f.name for f in font_manager.fontManager.ttflist}
    for name in ("Noto Sans CJK SC", "Microsoft YaHei", "SimHei", "Source Han Sans SC", "PingFang SC"):
        if name in names:
            plt.rcParams["font.family"] = [name]
            plt.rcParams["axes.unicode_minus"] = False
            return name
    from fontTools.ttLib import TTCollection

    for ttc in sorted(glob.glob("/usr/share/fonts/**/NotoSansCJK-*.ttc", recursive=True)):
        for face in TTCollection(ttc).fonts:
            fam = face["name"].getDebugName(1) or ""
            if fam.endswith("CJK SC") and "Mono" not in fam:
                out = os.path.join(tempfile.gettempdir(), "r8_" + os.path.basename(ttc).replace(".ttc", "_SC.otf"))
                if not os.path.exists(out):
                    face.save(out)
                font_manager.fontManager.addfont(out)
    if "Noto Sans CJK SC" in {f.name for f in font_manager.fontManager.ttflist}:
        plt.rcParams["font.family"] = ["Noto Sans CJK SC"]
        plt.rcParams["axes.unicode_minus"] = False
        return "Noto Sans CJK SC"
    raise RuntimeError("no Simplified-Chinese font found")


def _site(ax, p, g, flip=True, lw=0.8):
    """Simplified plan. flip=True -> rotated 180 deg (south up, east left)."""
    def T(x, y):
        return (p.site_length_x - x, p.site_depth_y - y) if flip else (x, y)

    def poly(pts, **kw):
        ax.add_patch(Polygon([T(*q) for q in pts], closed=True, **kw))

    def rect(x0, x1, y0, y1, **kw):
        poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], **kw)

    for z in SiteGeometryBuilder(p).build_zones():
        fc = {"pool": WATER, "tier3_channel": "#a9cfdc", "tier2_view": "#e6dfcf", "tier1_view": "#dcd3bf",
              "colonnade": "#d8d2c4", "south_edge": "#d8d2c4", "east_edge": "#d8d2c4", "sw_corner": "#e2dccd"}[z.key]
        poly(z.vertices_xy, fc=fc, ec="#8a8273", lw=0.5)
    rect(24.6, 33.6, 9.65, 10.7, fc="#5d7f8f", ec="none")                   # mirror pool
    for k, (x0, x1) in enumerate(((30.2, 33.0), (27.4, 30.2), (24.6, 27.4))):
        rect(x0, x1, 7.55, 9.55, fc="#93c3d4", ec="#5d7f8f", lw=0.4)
    for pv in g.build_pavilions():
        rect(pv.xmin, pv.xmax, pv.ymin, pv.ymax, fc="#b9ad97", ec="#6f6555", lw=0.5, alpha=0.9)
    for f in bamboo_paving.fields(p):
        rect(*f.rect, fc=BAMBOO, ec="none")
    for lc in g.build_lecterns():
        rect(lc.xmin, lc.xmax, lc.ymin, lc.ymax, fc="#6b4a2b", ec="none")
    b = g.build_east_bridge()
    rect(b.xmin, b.xmax, b.ymin - 0.14, b.ymax + 0.03, fc="#bdb5a5", ec=INK, lw=0.6)
    st = g.build_east_bridge_stairs()
    rect(min(s.xmin for s in st), b.xmin, b.ymin, b.ymax, fc="#cfc8b8", ec=INK, lw=0.4)
    landing, flight = g.build_west_stair_segments()
    rect(landing.xmin, landing.xmax, landing.ymin, flight.ymax, fc="#cfc8b8", ec=INK, lw=0.5)
    lift = g.build_west_lift()
    rect(lift.xmin, lift.xmax, lift.ymin, lift.ymax, fc="#bfe3ef", ec=INK, lw=0.5)
    # water loop arrows 1 -> 5
    import channel_banks
    rocks, _, axis = channel_banks.profiles(p, p.channel_width_b)
    for rock in rocks:
        poly(rock, fc="#978873", ec="#61594a", lw=.45)
    ax.plot(*zip(*(T(x, y) for x, y in axis)), color="#1f5f7a", lw=1.25)
    from liushang_core import MAIN_SHOWCASE as MS   # R12 主展柜台基（一柱跨）
    bl, bd = MS["base_l"] / 2, MS["base_d"] / 2
    poly([(p.zun_x-bl, p.zun_y-bd), (p.zun_x+bl, p.zun_y-bd), (p.zun_x+bl, p.zun_y+bd), (p.zun_x-bl, p.zun_y+bd)],
         fc="#3b4249", ec=INK, lw=.55)
    path = [axis[-1], (31.6, 7.2), (31.6, 8.55), (24.0, 8.55), (12.0, 8.55)]
    for a, c in zip(path, path[1:]):
        ax.add_patch(FancyArrowPatch(T(*a), T(*c), arrowstyle="-|>", mutation_scale=9, color="#1f5f7a", lw=1.2))
    for k, (x, y) in enumerate(((6.2, 1.6), (31.6, 1.6), (31.6, 9.0), (24.0, 9.0), (2.0, 8.6)), start=1):
        ax.text(*T(x, y), "①②③④⑤"[k - 1], ha="center", va="center", fontsize=9, color="#1f5f7a", fontweight="bold")
    return T


def guide_face(path):
    p = SiteParameters()
    g = GroundElementsModel(p)
    fig = plt.figure(figsize=(6.0, 8.0), dpi=200)
    fig.patch.set_facecolor(PAPER)
    fig.text(0.07, 0.945, "流觞曲水", fontsize=34, color=INK, fontweight="bold", va="top")
    fig.text(0.07, 0.868, "C 楼南侧下沉广场 · 导览", fontsize=13, color="#5a5446", va="top")
    fig.text(0.93, 0.945, "你在檐廊\n面向南", fontsize=12, color=RED, ha="right", va="top", fontweight="bold")
    ax = fig.add_axes([0.04, 0.47, 0.92, 0.34])
    ax.set_facecolor(PAPER)
    T = _site(ax, p, g, flip=True)
    gb = [b for b in display_boards.boards(p) if b.key == "guide"][0]
    ex, ey, _ = gb.eye()
    ax.plot(*T(ex, ey), marker="o", ms=11, color=RED, mec="white", mew=1.5, zorder=5)
    ax.annotate("你在这里", T(ex, ey), xytext=(T(ex, ey)[0] + 1.5, T(ex, ey)[1] - 2.6), fontsize=11, color=RED,
                fontweight="bold", arrowprops=dict(arrowstyle="-", color=RED, lw=1.0))
    labels = [((12.5, 8.6), "水池 · 流觞展柜（东浮西沉）"), ((27.5, 6.2), "石桥"), ((2.4, 1.0), "竹下亭"),
              ((15.0, 1.6), "曲水明渠"), ((13.1, 3.1), "竹简阅读台"), ((26.0, 5.6), "主题板"),
              ((4.0, 4.0), "楼梯 / 升降平台"), ((28.8, 9.1), "三道跌水")]
    for (x, y), t in labels:
        ax.text(*T(x, y), t, fontsize=7.5, color=INK, ha="center", va="center",
                bbox=dict(fc=PAPER, ec="none", alpha=0.75, pad=0.6))
    ax.set_xlim(-0.6, p.site_length_x + 0.6)
    ax.set_ylim(-0.6, p.site_depth_y + 0.6)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.text(*T(33.2, 0.2), "南", fontsize=10, color=INK, ha="center")
    rows = [("①→⑤", "水绕七矶向东，折北过石桥，经三道跌水汇入主池"),
            ("觞", "5 小柜展缩图，10 中柜展单体，4 大柜展群体，柱跨主展柜展主件"),
            ("读", "远看此板 · 站读主题板（池东端）· 低头细读竹简阅读台（南臂）"),
            ("无障碍", "西侧升降平台三站：0.00 / −0.50 / −1.00")]
    y = 0.425
    for k, t in rows:
        fig.text(0.07, y, k, fontsize=11, color=RED if k == "无障碍" else "#1f5f7a", fontweight="bold", va="top")
        fig.text(0.24, y, t, fontsize=9.5, color=INK, va="top", wrap=True)
        y -= 0.075
    fig.text(0.07, 0.07, "水急觞缓：水 0.20–0.34 m/s · 觞 0.04 m/s     （板面为试排稿，文字待策展定稿）",
             fontsize=8, color="#7a7262")
    fig.savefig(path, facecolor=PAPER)
    plt.close(fig)


def theme_face(path):
    p = SiteParameters()
    fig = plt.figure(figsize=(7.0, 4.9), dpi=220)
    fig.patch.set_facecolor(PAPER)
    fig.text(0.05, 0.93, "曲水 · 浮觞", fontsize=26, color=INK, fontweight="bold", va="top")
    fig.text(0.05, 0.78, "水在明渠里走得快，觞在池中走得慢——两者同向而行。", fontsize=10.5, color="#5a5446", va="top")
    ax = fig.add_axes([0.04, 0.17, 0.60, 0.55])
    ax.set_facecolor(PAPER)
    # schematic section, west -> east, of the loop: channel (0.00) -> cascade -> pool (-1.35)
    ax.add_patch(Rectangle((0, -1.5), 24.6, 0.15, fc=WATER, ec="none"))
    ax.plot([0, 24.6], [-1.35, -1.35], color="#1f5f7a", lw=1.2)
    for k, (x0, x1, z) in enumerate(((30.2, 33.0, 0.0), (27.4, 30.2, -0.5), (24.6, 27.4, -1.0))):
        ax.add_patch(Rectangle((x0, z - 0.15), x1 - x0, 0.15, fc=WATER, ec="none"))
        ax.plot([x0, x0], [z, z - 0.5 if k < 2 else -1.35], color="#1f5f7a", lw=1.6)
    from liushang_core import ShowcaseTrackModel
    for pose in ShowcaseTrackModel(p).get_all_poses():
        if pose.is_visible:
            w, _, h = pose.size
            ax.add_patch(Rectangle((pose.center.x-w/2, pose.center.z-h/2), w, h, fc="#d7b77f", ec=INK, lw=.5))
    ax.annotate("", (24.0, -0.80), (24.0, -1.9), arrowprops=dict(arrowstyle="-|>", color=RED, lw=1.4))
    ax.annotate("", (1.0, -1.9), (1.0, -0.8), arrowprops=dict(arrowstyle="-|>", color=RED, lw=1.4))
    ax.text(24.2, -2.1, "东端浮出", color=RED, fontsize=8, ha="center")
    ax.text(1.0, -2.1, "西端沉入", color=RED, fontsize=8, ha="center")
    ax.annotate("", (25.5, -0.45), (32.5, 0.25), arrowprops=dict(arrowstyle="-|>", color="#1f5f7a", lw=1.4,
                                                                 connectionstyle="arc3,rad=0.2"))
    ax.text(31.5, 0.45, "曲水 0.20–0.34 m/s", color="#1f5f7a", fontsize=8.5, ha="center")
    ax.text(12.0, -0.45, "← 觞 0.04 m/s（随水西行）", color="#7a4d22", fontsize=8.5, ha="center")
    ax.set_xlim(-0.5, 34)
    ax.set_ylim(-2.4, 0.9)
    ax.axis("off")
    fig.text(0.68, 0.70, "抬头看", fontsize=15, color=RED, fontweight="bold", va="top")
    fig.text(0.68, 0.60, "左前方：池东端，\n展柜在这里浮出水面", fontsize=10, color=INK, va="top")
    fig.text(0.68, 0.42, "右前方：第二道跌水\n落入最低一池", fontsize=10, color=INK, va="top")
    fig.text(0.68, 0.24, "回身看南臂明渠\n七处石矶之间的曲线", fontsize=10, color=INK, va="top")
    fig.text(0.05, 0.06, "“引以为流觞曲水，列坐其次”  （板面为试排稿，文字待策展定稿）", fontsize=8, color="#7a7262")
    fig.savefig(path, facecolor=PAPER)
    plt.close(fig)


def main():
    cjk()
    os.makedirs(OUT, exist_ok=True)
    guide_face(os.path.join(OUT, "r8_guide_board_face_v6.png"))
    theme_face(os.path.join(OUT, "r8_theme_board_face_v6.png"))


if __name__ == "__main__":
    main()
