"""V2-A · local plans above sections, model space in millimetres."""
from pathlib import Path

import bamboo_paving as bp
import stone_bridge as sb
from cad_dxf_common import Model, Sheet, m, mp
from export_cad_dxf import draw_bridge_profile, render_png


def bridge(model):
    sh = Sheet(20)
    f = sb.BridgeFrame(model.p)
    for part in sb.bridge_parts(model.p):
        if part.kind not in ("bridge_beam", "bridge_step", "bridge_post", "bridge_rail", "bridge_cheek"):
            continue
        if "Head_" in part.name or "Neck_" in part.name:
            continue
        if part.shape == "box":
            a, b, lo, hi = part.args[:4]
        else:
            pts, lo, hi = part.args
            a, b = min(x for x, _ in pts), max(x for x, _ in pts)
        sh.rect(m(a), m(lo), m(b), m(hi), "A-ELEM" if part.kind in ("bridge_post", "bridge_rail") else "A-PROJ")
    sh.dim_chain([m(x) for x in (f.x0, *f.channel_x, f.x1)], m(f.y_hi), 220)
    sh.dim(mp((f.x0, f.y_hi)), mp((f.x1, f.y_hi)), mp((f.x0, 7.9)))
    sh.dim_chain([m(y) for y in f.walk_y], m(f.e_foot_x), 250, horizontal=False)
    sh.dim_chain([m(f.axis_s+.07), m(f.axis_n-.07)], m(f.x0), -2100, horizontal=False)
    sh.section_mark(mp((27.7, 6.7)), mp((34.95, 6.7)), "C")
    sh.text("平面   望柱净距 1290   /   桥面 +0.40   /   东侧踏步越界待核", 31300, 5530)
    sh.north_arrow(28500, 7900)
    draw_bridge_profile(sh, model)
    sh.rect(m(f.channel_x[0]), -150, m(f.channel_x[1]), 0, "A-WATER")
    sh.dim_chain([m(x) for x in f.channel_x], 50, -900)
    sh.dim_chain([m(z) for z in (0, f.deck_z, f.deck_z + sb.S["rail_h_m"])],
                 m(f.x1), 1350, horizontal=False)
    sh.text(f"C-C   条石厚 60  /  斜座 +0.05  /  两侧全栏 {sb.S['rail_h_m']*1000:.0f}  /  短柱 80 方，净缝 ≤86", 31300, 2200)
    sh.text("桥面及踏步前缘线竖量至寻杖顶  /  华板 500 封底  /  用地归类和防攀构造待报审核定", 31300, 1970, 2.5)
    sh.title(28000, 3870, "06   东桥浅石拱   局部平面与纵剖")
    sh.scale_bar(32300, 3860, 2)
    return sh


def paving(model):
    sh = Sheet(10)
    f = bp.fields(model.p)[0]
    x0, x1, y0, y1 = f.rect
    sh.rect(m(x0), m(y0), m(x1), m(y1), "A-CUT")
    for part in bp.field_parts(f):
        a, b, c, d, lo, hi = part.args
        layer = {"bamboo_clip": "A-ELEM", "bamboo_board": "A-PROJ", "bamboo_keel": "A-HIDDEN"}[part.kind]
        sh.rect(m(a), m(c), m(b), m(d), layer)
        if part.kind == "bamboo_board":
            sh.rect(m(a), m(lo), m(b), m(hi), "A-CUT")
        if part.kind == "bamboo_keel":
            sh.rect(m(a), m(lo), m(b), m(hi), "A-ELEM")
    sh.dim_chain([m(x) for x in f.keels], m(y1), 125)
    sh.dim_chain([m(x0), m(x1)], m(y1), 250)
    sh.dim_chain([m(y0), m(y1)], m(x1), 160, horizontal=False)
    sh.section_mark(mp((.38, 1.63)), mp((2.50, 1.63)), "D")
    from pump_room import MANHOLE_FRAME, MANHOLE_LID
    for a, b, c, d, *_ in (MANHOLE_FRAME, MANHOLE_LID):
        sh.rect(m(a), m(c), m(b), m(d), "A-ELEM")
    sh.dim_chain([m(a), m(b)], m(d), 150)
    sh.dim_chain([m(y1), m(MANHOLE_FRAME[2])], m(x1), 160, horizontal=False)
    sh.text("检修井框 1360 方   /   盖与井净口 1300 方", 1410, 3630)
    sh.text("砂缸直径 1200   /   单侧余 50", 1410, 3500)
    sh.north_arrow(410, 2460)
    sh.text("亭 1   竹板 10 块   /   南向排水   /   虚线为龙骨", 1375, 830)
    sh.rect(m(x0), -160, m(x1), m(bp.tray_z(f)), "A-CUT")
    sh.dim_chain([m(f.keels[0]), m(f.keels[1])], -50, -240)
    sh.dim_chain([-50, 0], m(x1), 130, horizontal=False)
    sh.text("D-D   齐平 ±0.00   /   板厚 20   /   铝龙骨 40×30   /   托盘 -0.050", 1375, 145)
    sh.title(560, 465, "07   亭 1 竹铺装  平面与横剖")
    sh.scale_bar(1300, -300, 1)
    return sh


def main(out_dir="cad"):
    model = Model.build()
    for stem, draw in (("V2_06_东桥_1to20", bridge), ("V2_07_亭1竹面_1to10", paving)):
        path = Path(out_dir) / stem
        draw(model).save(str(path.with_suffix(".dxf")))
        render_png(str(path.with_suffix(".dxf")), str(path.with_suffix(".png")))


if __name__ == "__main__":
    main()
