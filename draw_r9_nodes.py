"""R9 architectural details. Plot in metres on a 360 × 160 mm sheet."""
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Polygon

from r9_details import BRIDGE, bridge_report, profile, north_projection
import stone_bridge as sb

INK, MUTED, RUST, BLUE = "#172d3e", "#465e70", "#ae4927", "#127799"
STONE, LIGHT, BAMBOO = "#bcc9d1", "#e3eaed", "#c89056"


def box(ax, x, z, w, h, fc=LIGHT, **kw):
    ax.add_patch(Rectangle((x, z), w, h, facecolor=fc, edgecolor=INK, lw=.72, **kw))


def note(ax, x, z, label, color=INK, size=10, align="center", **kw):
    ax.text(x, z, label, color=color, fontsize=size, ha=align, va="center", **kw)


def leader(ax, xy, text_at, label, color=INK):
    ax.annotate(label, xy, text_at, ha="center", va="center", fontsize=10, color=color,
                arrowprops=dict(arrowstyle="-", color=color, lw=.8, shrinkA=2, shrinkB=0,
                                connectionstyle="angle,angleA=0,angleB=90,rad=1"))


def dimension(ax, x0, x1, z, label):
    ax.plot([x0, x1], [z, z], color=MUTED, lw=.75, marker="|", ms=8)
    note(ax, (x0 + x1) / 2, z, label, MUTED, 10, bbox=dict(fc="white", ec="none", pad=1))


def sheet(ax, x, z, scale, title, sub):
    w, h = .360 * scale, .160 * scale
    ax.set(xlim=(x, x + w), ylim=(z, z + h), aspect="equal")
    ax.axis("off")
    box(ax, x, z, w, h, "white", zorder=-9)
    note(ax, x + .02*w, z + .94*h, title, INK, 14, "left", weight="bold")
    note(ax, x + .98*w, z + .94*h, f"{sub}    /    1:{scale}    /    mm · 标高 m", MUTED, 10, "right")
    ax.plot([x + .02*w, x + .98*w], [z + .885*h]*2, lw=1, color=INK)


def draw_bridge(ax):
    sheet(ax, 27.65, -1.08, 20, "03    东桥  /  浅石拱与两侧全长石栏", "向北投影 · 桥面及踏步前缘线竖量")
    f = sb.BridgeFrame()
    data = bridge_report()
    a, b = f.channel_x
    base, t, w = (BRIDGE[k] for k in ("footing_top_z", "footing_t_m", "footing_width_m"))
    for x, z in [(f.x0, f.t2_z), (b, 0)]:
        box(ax, x, base - t, w, t, hatch="//", ls="--")
        box(ax, x if x < a else f.abut_e[0], base, f.abut_w[1] - f.x0, z - base, ls="--")
    for x, z in [(f.abut_w[1], f.t2_z), (b, 0)]:
        box(ax, x, base, a - f.abut_w[1], -.15 - base, ls="--")
        box(ax, x, -.15, a - f.abut_w[1], data["arch"]["spring_z"] + .15, STONE)
    box(ax, a, -.15, b - a, .15, "#b7e5ee")
    ax.plot([a, b], [0, 0], color=BLUE, lw=1.3)
    colors = {"bridge_keystone": "#e79959", "bridge_cap": RUST, "bridge_spandrel": LIGHT,
              "bridge_abutment": "#8398a5", "bridge_post": "#d4dee2"}
    for p in north_projection():
        ax.add_patch(Polygon(profile(p), fc=colors.get(p.kind, STONE), ec=INK, lw=.75))
    ax.plot([28, f.x0], [f.t2_z]*2, color=INK, lw=1)
    ax.plot([f.x1, 34.5], [0, 0], color=INK, lw=1)
    for x in (f.w_foot_x + 2*f.w_tread, f.x1 + 2*f.e_tread):
        nose = f.line_z(x)
        h = data["bay_heights_m"][0]
        ax.annotate("", (x, nose+h), (x, nose), arrowprops=dict(
            arrowstyle="<->", color=RUST, lw=.95, shrinkA=0, shrinkB=0), zorder=8)
        note(ax, x, nose + h/2, f"{h*1000:.0f}", RUST, 9,
             bbox=dict(fc="white", ec="none", pad=1.4), zorder=9)
    note(ax, 28.57, 1.53, f"寻杖顶高  {data['bay_heights_m'][0]*1000:.0f}", RUST)
    note(ax, 31.61, 1.62, "寻杖 120", RUST, 9)
    note(ax, 30.38, .67, "华板 500 封底", size=9)
    note(ax, 31.6, .66, "短柱 80 方", size=9)
    note(ax, 32.82, .65, "净缝 ≤86", size=9)
    note(ax, 34.14, 1.58, "望柱 140 方", size=9)
    note(ax, 30.38, .49, "桥面 +0.40", RUST, size=8)
    note(ax, 28.79, -.68, "西 6 级  150 × 280", size=9)
    note(ax, 34.01, -.17, "东侧 3 踏面 · 4 踢面", size=9)
    leader(ax, (31.6, .27), (31.15, -.34), "06 拱心石 · 圈厚 100", RUST)
    leader(ax, (32.94, 0), (32.53, -.34), "渠面 ±0.00", BLUE)
    dimension(ax, a, b, -.61, "净跨 2800   /   矢高 190   /   11 块等角分券")
    leader(ax, (30.13, .074), (30.97, -.84), "斜座底 +0.05", RUST)
    note(ax, 33.59, -.78, "拟设 RC 条基 500 × 250", MUTED, align="left", size=9)
    thrust = data["cases"]["full"]["H_kn"]
    note(ax, 31.25, -.986, f"条石 60 / 缝 5    ·    净空采样 0.062 m，岸边约 0.050 m    ·    满载单端推力估 {thrust:.2f} kN，待结构复核    ·    归类和防攀待报审核定", RUST, size=9)


def print_detail(draw, name):
    fig = plt.figure(figsize=(360 / 25.4, 160 / 25.4))
    draw(fig.add_axes([0, 0, 1, 1]))
    fig.savefig(name, format="pdf")
    plt.close(fig)


def draw_paving(ax):
    import bamboo_paving as bp
    from r9_details import paving_report
    sheet(ax, 0, 0, 10, "05    亭 1  /  齐平竹铺装", "平面与南北剖面")
    data = paving_report()
    field = bp.fields()[0]
    x0, x1, y0, y1 = field.rect
    # Left: cropped plan with one common origin. Right: through a drainage bay.
    left, bottom, top = .17, .24, 1.23
    w = x1 - x0
    box(ax, left - .05, bottom - .05, w + .10, .97, STONE)
    for p in bp.field_parts(field):
        a, b, c, d, z, t = p.args
        if p.kind == "bamboo_board" and d - y0 < .9:
            box(ax, left + a - x0, bottom + c - y0, b - a, d - c, BAMBOO)
        if p.kind == "bamboo_board":
            box(ax, 3.39 - (d - y0), top + z, d - c, t - z, BAMBOO)
    for kx in field.keels:
        box(ax, left + kx - x0 - .02, bottom, .04, .87, "none", ls="--")
    dimension(ax, left, left + w, 1.29, "1580  /  东西向铺板 · 5 根铝龙骨")
    dimension(ax, left + .06, left + .425, .12, "365")
    note(ax, 1.24, .12, "北 ↑   平面局部 · 虚线为龙骨", MUTED)
    note(ax, .98, .60, "137 × 20   炭化重组竹   /   缝 6", size=10, bbox=dict(fc="#f8dfbc", ec="none", pad=3))
    drop = data["fall_mm"] / 1000
    box(ax, 1.89, 1.07, .07, .16, STONE)
    box(ax, 3.39, 1.07, .07, .16, STONE)
    ax.add_patch(Polygon([(1.96, 1.07), (3.39, 1.07), (3.39, top-.05-drop), (1.96, top-.05)],
                         fc=LIGHT, ec=INK, lw=.7))
    ax.annotate("", (3.41, top-.05-drop), (1.96, top-.05),
                arrowprops=dict(arrowstyle="-|>", color=BLUE, lw=1.4))
    note(ax, 2.67, 1.32, "北  /  ±0.00 齐平   ·   10 块板 + 9 道缝 + 两端收口 3   /  南")
    note(ax, 2.67, .99, "托盘北端 −0.050  ·  拟找坡 1% 向南，落差 14.3", BLUE)
    note(ax, 2.67, .87, "板缝入水 → 龙骨间纵向排水 → 南缘集水沟 → 排水带", BLUE)
    # Enlarged construction joint, clearly separate from the 1:10 section.
    note(ax, 2.16, .79, "板缝放大  1:2", RUST)
    for x in (2.00, 2.315):
        box(ax, x, .47, .285, .10, BAMBOO)
    box(ax, 2, .32, .60, .15, LIGHT)
    box(ax, 2.29, .47, .02, .04, INK)
    leader(ax, (2.30, .49), (3.07, .69), "316L 暗扣脊 24 × 4 × 8")
    note(ax, 3.07, .49, "板侧开槽，扣脚锁入龙骨")
    note(ax, 3.07, .37, "铝龙骨 40 × 30  /  变厚垫片找平")
    note(ax, 2.67, .15, "3dm 为平托盘，找坡、暗沟与排出口待核", RUST)


def draw_boards(ax):
    from display_boards import boards
    from r9_details import board_report
    sheet(ax, 0, 0, 20, "06    竖板  /  单面阅读与可拆固定", "正立面与柱脚示意")
    y = .45
    for board, x in zip(boards(), (1.04, 2.95)):
        data = board_report(board)
        for p in board.parts():
            pts, lo, hi = p.args
            us = [(x0 - board.cx)*board.u[0] + (y0 - board.cy)*board.u[1] for x0, y0 in pts]
            color = {"board_frame": BAMBOO, "board_plinth": STONE, "board_light": "#ffb333",
                     "board_fitting": MUTED}.get(p.kind, "#faf6ec")
            if "Back" in p.name or "Retainer" in p.name or p.kind == "board_panel":
                continue
            box(ax, x + min(us), y + lo - board.floor, max(us)-min(us), hi-lo, color)
        p0, p1 = board.cfg["panel_z"]
        note(ax, x, y + (p0+p1)/2, f"{board.label}\n{1000*board.w:.0f} × {1000*(p1-p0):.0f}", INK, 11)
        ax.plot([x-.84, x+.84], [y]*2, color=BLUE if board.key == "guide" else INK)
        note(ax, x, .21, f"地坪 {board.floor:+.2f}  /  相对高 {data['top_z']:.2f} m", MUTED)
    note(ax, 2.95, 2.51, "距板面 600  /  站眼 1600", RUST)
    note(ax, 2.95, 2.31, "坐眼 1200 低于主题板顶", RUST)
    note(ax, 2.95, 2.11, "站姿可越顶看浮觞出水", MUTED)
    note(ax, 5.43, 2.6, "主题板柱脚  1:5   /   锚固为意向", RUST)
    box(ax, 4.25, 1.62, 1.2, .40, STONE)
    box(ax, 4.67, 2.02, .36, .42, BAMBOO)
    for x in (4.53, 5.03):
        box(ax, x, 2.02, .14, .024, MUTED)
        box(ax, x + (.116 if x < 4.8 else 0), 2.044, .024, .296, MUTED)
        ax.plot([x+.07]*2, [2.044, 1.46], ls="--", lw=1.5, color=RUST)
    note(ax, 6.2, 2.30, "竹柱 70 × 90")
    note(ax, 6.2, 2.08, "316L 柱靴厚 6 · 高 80")
    note(ax, 6.2, 1.86, "青石座进深 300")
    note(ax, 6.2, 1.64, "双侧预埋锚固抗倾覆")
    for i, line in enumerate(["顶帽 110 × 50  /  下藏 3000 K 洗光灯",
                              "烤瓷面 2 + 芯板 30  /  背压条 40 × 6",
                              "导览板座落镜池底 −0.08，预埋处止水",
                              "风荷载、抗拔、防水及眩光待核"]):
        note(ax, 5.54, 1.28-i*.30, line, RUST if i == 3 else INK, 11)
