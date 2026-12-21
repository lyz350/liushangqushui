"""export_cad_dxf.py - 「流觞曲水」V2 CAD 图纸导出（DXF R2018，单位 mm）。

输出（cad/ 目录）：
- V2_01_总平面_1to100.dxf       分区、台阶 E0..E3、①–⑤ 水线、三堰、展柜、竹简阅读台（S1）、亭、桥、西楼梯与升降平台、尺寸链与标高
- V2_02_剖面AA_1to50.dxf        南北向 x=15.0（竹简阅读台投影）
- V2_03_剖面BB_1to50.dxf        东西向 y=cascade_center_y（三道跌水）
- V2_04_剖面CC_1to50.dxf        东西向 y=bridge_center_y（东入口石桥与 6 级踏步）
- V2_05_北墙轨道展开立面_1to100.dxf  XZ 闭环轨道与展柜相位
每个 DXF 同时用 ezdxf 的 matplotlib 后端渲染一张 PNG 预览，便于排版与核对。

全部几何来自 liushang_core.SiteParameters（经 cad_dxf_common.Model）。
"""

import math
import os
from typing import List

from ezdxf.enums import TextEntityAlignment

from r9_details import profile, north_projection, clearance
from liushang_core import STONE_BRIDGE
import display_boards
import bamboo_paving
from cad_dxf_common import MM, WORLD_ORIGIN_MM, Model, Sheet, m, mp, recommended_params, section_profile
from r10_graphics import south_lectern_cut

_HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(_HERE, "cad")
from liushang_core import SECTION_AA_X  # 池心 x 12.30，与 liushang_simulation.py 的 A-A 同站（R12 起不随主展柜心）
ZONE_COLORS = {
    "pool": 151, "tier3_channel": 131, "tier2_view": 41, "tier1_view": 51,
    "colonnade": 254, "south_edge": 253, "east_edge": 253, "sw_corner": 211,
}
ML = TextEntityAlignment.MIDDLE_LEFT


def _box(sh: Sheet, e, layer="A-ELEM"):
    sh.rect(m(e.xmin), m(e.ymin), m(e.xmax), m(e.ymax), layer)


def draw_plan(M: Model) -> Sheet:
    p, sh = M.p, Sheet(100)
    zones = M.site.build_zones()
    for z in zones:
        pts = [mp(v) for v in z.vertices_xy]
        sh.hatch(pts, "A-ZONE", ZONE_COLORS.get(z.key, 8), transparency=0.55)
        sh.poly(pts, "A-ZONE", closed=True)
        cx, cy = z.centroid_xy
        if z.key == "sw_corner":
            sh.text(f"{z.name} {z.area_m2:.2f}m2", m(-0.3), m(0.3 * p.site_depth_y), 2.4,
                    align=TextEntityAlignment.MIDDLE_RIGHT)
            continue
        elif z.key in ("tier3_channel", "tier2_view", "tier1_view"):
            cy = min(v[1] for v in z.vertices_xy) + 0.45 * p.step_width_south
            cx = 16.7
            if z.key == "tier2_view":
                cx, cy = 15.9, 3.99
            if z.key == "tier3_channel":
                continue  # 石矶及渠内带另作说明
        elif z.key == "pool":
            cx, cy = 16.7, 9.96
        elif z.key == "colonnade":
            cx = 15.0
        elif z.key in ("south_edge", "east_edge"):
            continue
        lab = f"{z.name}  {z.area_m2:.2f}m2"
        sh.text(lab, m(cx), m(cy), 2.6)
    sh.rect(0, 0, m(p.site_length_x), m(p.site_depth_y), "A-SITE", lineweight=70)

    for name, pts in M.site.get_step_polylines().items():
        sh.poly([mp(v) for v in pts], "A-STEP")
        sh.text(name, m(pts[0][0]) - sh.h(3.5), m(pts[0][1]), 2.8, "A-STEP")

    # 檐廊柱（与 export_rhino_3dm.py 一致：0.45 m 方柱，柱距 column_spacing）
    for i in range(p.colonnade_columns):
        cx = min(p.site_length_x - 0.5, i * p.column_spacing)
        sh.rect(m(cx), m(p.colonnade_face_y), m(cx + 0.45), m(p.colonnade_face_y + 0.45), "A-COL")
        sh.hatch([(m(cx), m(p.colonnade_face_y)), (m(cx + 0.45), m(p.colonnade_face_y)),
                  (m(cx + 0.45), m(p.colonnade_face_y + 0.45)), (m(cx), m(p.colonnade_face_y + 0.45))],
                 "A-COL", 8)

    # 曲水：可见 ①→⑤ 与隐藏 ⑤→①
    wps = M.water.get_waypoints()
    keys = ["P1", "P2", "P3", "P4", "P5"]
    from water_detail import bank_polygons, curbs
    for name, _, outline, _, _ in bank_polygons(p):
        pts = [mp(v) for v in outline]
        sh.poly(pts, "A-ELEM", closed=True)
        sh.hatch(pts, "A-ELEM", 35 if name.startswith("Bank_Rock") else 156)
    for _, (xa, xb, ya, yb, *_) in curbs(p):
        sh.rect(m(xa), m(ya), m(xb), m(yb), "A-PROJ")
    sh.poly([mp((q.x, q.y)) for q in M.water.plan_axis()], "A-WATER", lineweight=50)
    sh.text("三级区 78.68 m2 / 七矶 +0.05 / 最窄 1180 / 深色带 160", m(14.5), m(.28), 2.1, "A-WATER", ML)
    sh.poly([mp((q.x, q.y)) for q in M.water.get_hidden_return_polyline()], "A-HIDDEN")
    for i, k in enumerate(keys):
        q = wps[k]
        sh.msp.add_circle(mp((q.x, q.y)), sh.h(1.6), dxfattribs={"layer": "A-SYMB"})
        sh.text("①②③④⑤"[i], m(q.x), m(q.y) + sh.h(3.6), 3.2, "A-SYMB")
    y0, y1 = M.cascade_band_y
    for i, wx in enumerate(M.site.get_weir_x_positions()):
        x1 = wx + p.step_width_east - (.08 if i else 0.)
        sh.hatch([mp(pt) for pt in ((wx+.12, y0), (x1, y0), (x1, y1), (wx+.12, y1))],
                 "A-WATER-HATCH", 151, transparency=.4)
        sh.msp.add_line((m(wx), m(y0)), (m(wx), m(y1)), dxfattribs={"layer": "A-WATER", "lineweight": 70})
        sh.text(f"堰{i + 1} x={wx:.1f}", m(wx + 1.4), m(y1 - .36), 2.2, "A-WATER")
    sh.rect(m(p.pool_length_x), m(y0), m(p.site_length_x - p.east_margin), m(y1), "A-WATER")
    sh.text(f"三堰净宽各 {p.weir_width_bw:.2f}m / 末堰唇端 x=24.56", m(27.0), m(11.72), 2.4, "A-WATER")

    # 北墙轨槽与展柜（t=0 相位）
    ty = M.track.trench_south_y
    sh.rect(0, m(ty), m(p.pool_length_x), m(p.rail_wall_y), "A-RAIL")
    sh.text(f"北墙轨槽 槽底{M.trench_floor_z:+.2f}", m(3.5), m(9.92), 2.3, "A-RAIL", ML)
    for pose in M.track.get_all_poses(0.0):
        if not pose.is_visible:
            continue
        c = pose.center
        hw, hd = 0.5 * pose.size[0], 0.5 * pose.size[1]
        sh.rect(m(c.x - hw), m(c.y - hd), m(c.x + hw), m(c.y + hd), "A-SHOWCASE")
        sh.text(pose.grade, m(c.x), m(c.y), 2.1, "A-SHOWCASE")
        sh.msp.add_line((m(c.x), m(c.y + hd)), (m(c.x), m(p.rail_wall_y)), dxfattribs={"layer": "A-RAIL"})
    kin = M.metrics["kinematics"]
    from zun_display import plan_rects
    for key, (x0, x1, y0, y1) in plan_rects(p):
        sh.rect(m(x0), m(y0), m(x1), m(y1), "A-CUT" if key in ("base", "dais") else "A-SHOWCASE")
    sh.text("主展柜 台基2600x1000(柱跨10.40~13.00) / 柜1800x600", m(13.12), m(p.zun_y), 2.2, "A-SHOWCASE", ML)
    counts = kin["grade_counts"]
    sh.text(f"循环 {kin['showcase_count']}柜  {counts['S']}S / {counts['M']}M / {counts['L']}L"
            f"  悬臂 {p.arm_length_m:.2f}m  中线 y={M.track.showcase_y:.2f}",
            m(3.12), m(7.91), 2.2, "A-SHOWCASE", ML)

    # 地面要素
    g = M.ground
    for board in display_boards.boards(p):
        sh.poly([mp(q) for q in board.footprint()], "A-ELEM", closed=True)
    for field in bamboo_paving.fields(p):
        x0, x1, y0, y1 = field.rect
        sh.rect(m(x0), m(y0), m(x1), m(y1), "A-ELEM")
    if p.west_lift_enabled:
        _box(sh, g.build_west_lift())
    for b in g.build_boards():
        _box(sh, b)
    for pv in g.build_pavilions():
        _box(sh, pv)
        sh.text(f"H{pv.zmax:.1f}", m(0.5 * (pv.xmin + pv.xmax)), m(0.5 * (pv.ymin + pv.ymax)), 1.6)
    from pump_room import MANHOLE_FRAME, MANHOLE_LID
    for a, b, c, d, *_ in (MANHOLE_FRAME, MANHOLE_LID):
        sh.rect(m(a), m(c), m(b), m(d), "A-ELEM")
    sh.text("井框 1360 / 净口 1300", m(-.30), m(3.11), 2.4,
            align=TextEntityAlignment.MIDDLE_RIGHT)
    sh.poly([mp((-.22, 3.11)), mp((MANHOLE_FRAME[0], 3.11))], "A-TEXT")
    from detailed_3d_model import V4_VIEW
    _, eye, aim, _ = V4_VIEW
    ex, ey = eye[:2]
    dx, dy = (aim[0]-ex)*.20, (aim[1]-ey)*.20
    sh.msp.add_circle(mp((ex, ey)), sh.h(.75), dxfattribs={"layer": "A-SYMB"})
    sh.poly([mp((ex, ey)), mp((ex+dx, ey+dy))], "A-SYMB")
    sh.poly([mp((ex+.82*dx-s*.08*dy, ey+.82*dy+s*.08*dx)) for s in (-1, 1)] +
            [mp((ex+dx, ey+dy))], "A-SYMB", closed=True)
    sh.text("V4 · 一级看三跌", m(ex), m(ey-.52), 2.2, "A-SYMB")
    br = g.build_east_bridge()
    _box(sh, br)
    sh.text(f"浅石拱 {br.zmax:+.2f} 全栏{STONE_BRIDGE['rail_h_m']*1000:.0f}", m(br.xmin), m(br.ymin) - sh.h(3.0), 2.4, "A-ELEM",
            TextEntityAlignment.MIDDLE_LEFT)
    for st in g.build_east_bridge_stairs():
        _box(sh, st)
    # 西侧南北直跑楼梯：顶平台 + 逐级踏步线
    for seg in [g.build_west_stair_segments()[0]] + g.build_west_stair_steps():
        _box(sh, seg)
    wd = g.west_stair_design()
    sh.text(f"西楼梯 {wd['risers']}级 {wd['riser_m'] * 1000:.0f}x{wd['tread_m'] * 1000:.0f} 梯体{wd['width_m']:.2f}m 净宽{wd['clear_width_m']:.2f}m 下",
            m(wd["x1"] + 1.4), m(0.5 * (wd["flight_y0"] + wd["flight_y1"])), 2.3, "A-ELEM", ML)
    if p.ne_basin_enabled:
        nb = g.build_ne_mirror_basin()
        _box(sh, nb, "A-WATER")
        sh.text("东北镜池 9.45m2", m(nb.xmin + 2.22), m(0.5 * (nb.ymin + nb.ymax)), 2.2, "A-WATER")

    # 设计矛盾提示（不改方案，只标注）
    eb = p.site_length_x - p.east_margin
    sh.poly([mp((eb - 0.3, br.ymax + 0.2)), mp((p.site_length_x + 0.3, br.ymax + 0.2)),
             mp((p.site_length_x + 0.3, p.colonnade_face_y + 0.3)), mp((eb - 0.3, p.colonnade_face_y + 0.3))],
            "A-NOTE", closed=True)
    sh.text("待定：檐廊→石桥东端衔接（镜池占东边缘带北端；东端踏步越界）",
            m(p.pool_length_x), m(p.site_depth_y + 1.6), 2.3, "A-NOTE", ML)

    _plan_dims(sh, M)
    _plan_elevs(sh, M)
    sh.section_mark(mp((SECTION_AA_X, -1.2)), mp((SECTION_AA_X, p.site_depth_y + 1.2)), "A", (-1.0, 0.0))
    sh.section_mark(mp((p.pool_length_x - 6.0, p.cascade_center_y)), mp((p.site_length_x + 1.2, p.cascade_center_y)),
                    "B", (0.0, 1.0))
    sh.section_mark(mp((p.pool_length_x - 2.0, p.bridge_center_y)), mp((p.site_length_x + 1.2, p.bridge_center_y)),
                    "C", (0.0, -1.0))
    sh.north_arrow(m(p.site_length_x + 3.5), m(p.site_depth_y + 2.5))
    sh.scale_bar(0, m(-6.8), 5)
    sh.title(0, m(-5.2), "V2-A 总平面图（流觞曲水）")
    sh.text(f"局部原点(0,0)=场地西南角=ABCD楼.dwg ({WORLD_ORIGIN_MM[0]:.0f}, {WORLD_ORIGIN_MM[1]:.0f}) mm；"
            "尺寸单位 mm，标高单位 m（±0.000 = 第三级明渠水面）", m(12.0), m(-6.6), 2.2,
            align=ML)
    return sh


def _plan_dims(sh: Sheet, M: Model) -> None:
    p = M.p
    lines = M.site.get_step_polylines()
    xs = sorted({0.0, p.site_length_x} | {pts[1][0] for pts in lines.values()})
    sh.dim_chain([m(v) for v in xs], 0.0, -m(1.6), horizontal=True)
    sh.dim((0, 0), (m(p.site_length_x), 0), (0, -m(3.0)))
    ys = sorted({0.0, p.site_depth_y, p.colonnade_face_y} | {pts[0][1] for pts in lines.values()})
    sh.dim_chain([m(v) for v in ys], m(p.site_length_x), m(1.6), horizontal=False)
    sh.dim((m(p.site_length_x), 0), (m(p.site_length_x), m(p.site_depth_y)), (m(p.site_length_x + 3.0), 0), angle=90)
    # 檐廊柱距（前 3 跨示意）
    cs = [i * p.column_spacing for i in range(4)]
    sh.dim_chain([m(v) for v in cs], m(p.site_depth_y), m(0.9), horizontal=True)
    br = M.ground.build_east_bridge()
    sh.dim((m(br.xmin), m(br.ymax)), (m(br.xmax), m(br.ymax)), (m(br.xmin), m(br.ymax + 0.8)))
    sh.dim((m(br.xmin), m(br.ymin)), (m(br.xmin), m(br.ymax)), (m(br.xmin - 0.9), m(br.ymin)), angle=90)
    em_x = M.metrics["kinematics"]["emergence_x_m"]
    sh.dim((m(em_x), m(br.ymin)), (m(br.xmin), m(br.ymin)), (m(em_x), m(br.ymin - 1.0)))
    wl, wf = M.ground.build_west_stair_segments()
    sh.dim((m(wf.xmin), m(wf.ymax)), (m(wf.xmax), m(wf.ymax)), (m(wf.xmin), m(wf.ymax + 0.25)))
    sh.dim((m(wf.xmax), m(wl.ymin)), (m(wf.xmax), m(wf.ymax)), (m(wf.xmax + 0.9), m(wl.ymin)), angle=90)
    sh.dim((m(2.0), m(M.track.showcase_y)), (m(2.0), m(p.rail_wall_y)), (m(2.6), m(M.track.showcase_y)), angle=90)


def _plan_elevs(sh: Sheet, M: Model) -> None:
    p = M.p
    d = p.total_drop_m / 3.0
    sh.elev_tag(m(22.4), m(1.65), 0.0, note="明渠水面")
    sh.elev_tag(m(20.0), m(3.6), -d)
    sh.elev_tag(m(20.0), m(5.6), -2 * d)
    sh.elev_tag(m(3.4), m(6.85), p.pool_water_z, note="水面")
    sh.elev_tag(m(8.3), m(7.47), p.pool_bottom_z, note="池底", flip=True)
    sh.elev_tag(m(18.0), m(11.6), 0.0, note="檐廊")
    br = M.ground.build_east_bridge()
    sh.elev_tag(m(br.xmin + 1.4), m(br.ymin + 0.4), br.zmax, note="桥面")


def _cut_ground(sh: Sheet, M: Model, segs, datum_z: float) -> List[float]:
    """画剖切地坪粗线、剖切实体填充、水体填充与各段标高。返回边界 t 列表。"""
    pts = []
    for a, b, floor, water, key in segs:
        pts += [(m(a), m(floor)), (m(b), m(floor))]
    sh.poly(pts, "A-CUT")
    solid = pts + [(pts[-1][0], m(datum_z)), (pts[0][0], m(datum_z))]
    sh.hatch(solid, "A-CUT-HATCH", 252)
    for a, b, floor, water, key in segs:
        if water is not None:
            wpts = [(m(a), m(floor)), (m(b), m(floor)), (m(b), m(water)), (m(a), m(water))]
            sh.hatch(wpts, "A-WATER-HATCH", 151, transparency=0.4)
            sh.msp.add_line((m(a), m(water)), (m(b), m(water)), dxfattribs={"layer": "A-WATER", "lineweight": 35})
    for (a, b, f0, w0, k0), (_, _, f1, _, _) in zip(segs[:-1], segs[1:]):
        if abs(f0 - f1) > 1e-6:
            sh.msp.add_line((m(b), m(f0)), (m(b), m(f1)), dxfattribs={"layer": "A-CUT"})
    return [s[0] for s in segs] + [segs[-1][1]]


def _section_tags(sh: Sheet, segs, skip=()):
    seen = set()
    for a, b, floor, water, key in segs:
        mid = 0.5 * (a + b)
        if b - a < 0.5 or key in skip:
            continue
        z_top = water if water is not None else floor
        if (round(z_top, 3), key) in seen:
            continue
        seen.add((round(z_top, 3), key))
        sh.elev_tag(m(mid), m(z_top) + sh.h(0.5), z_top)
        if water is not None:
            sh.elev_tag(m(mid) + sh.h(16.0), m(floor), floor, flip=True)


def draw_section_aa(M: Model) -> Sheet:
    p, sh = M.p, Sheet(50)
    segs = section_profile(M, "x", SECTION_AA_X, 0.0, p.site_depth_y)
    datum = M.trench_floor_z - 0.30
    ts = _cut_ground(sh, M, segs, datum)
    # 檐廊与 C 楼南墙（示意高度 3.6 m，与 export_rhino_3dm.py 柱高一致）
    sh.rect(m(p.colonnade_face_y), 0, m(p.colonnade_face_y + 0.45), m(3.6), "A-PROJ")
    sh.msp.add_line((m(p.site_depth_y), 0), (m(p.site_depth_y), m(3.6)), dxfattribs={"layer": "A-CUT"})
    sh.msp.add_line((m(p.colonnade_face_y), m(3.6)), (m(p.site_depth_y), m(3.6)), dxfattribs={"layer": "A-PROJ"})
    sh.text("C楼檐廊", m(0.5 * (p.colonnade_face_y + p.site_depth_y)), m(2.0), 3.0)
    # 曲岸矶头和 120 mm 渠边均按过水截面出图。
    from water_detail import curbs
    for _, (xa, xb, ya, yb, bottom, top) in curbs(p):
        if xa <= SECTION_AA_X <= xb:
            sh.rect(m(ya), m(bottom), m(yb), m(top), "A-CUT")
    # A-A 切过首台阅读台西侧板，矩形外包盒会伪造一段视线遮挡。
    for b in M.ground.build_boards():
        if b.facing == "N" and b.xmin <= SECTION_AA_X <= b.xmax:
            loops = south_lectern_cut(b, SECTION_AA_X)
            for loop in loops:
                sh.poly([mp(pt) for pt in loop], "A-ELEM", closed=True)
            y, z = max((pt for loop in loops for pt in loop), key=lambda a: a[1])
            sh.poly([(m(y), m(z)), (m(y), m(1.02)), (m(y+.75), m(1.02))], "A-ELEV")
            sh.text(f"{z:+.3f} 阅读台顶", m(y+.62), m(1.17), 2.5, "A-ELEV")
            break
    # 轨道与展柜（上轨可见、下轨水下）
    # R12 主展柜（A-A x=12.30 切过台基与柜体东段）
    from zun_display import section_yz, levels as main_levels
    for key, loop in section_yz(p):
        sh.poly([mp(pt) for pt in loop], "A-CUT" if key in ("base", "dais") else "A-SHOWCASE", closed=True)
    lv = main_levels(p)
    sh.text("主展柜 柜顶%+.3f / 台座%+.3f" % (lv["top"], lv["dais_top"]), m(p.zun_y - .55), m(-.25), 2.4, "A-SHOWCASE")
    yc, hd, hh = M.track.showcase_y, 0.5 * p.showcase_depth_y, M.track.case_size("L")[2]/2
    tr = M.track
    yw = tr.wall_back_y
    for zc, lay in ((p.pool_water_z + p.height_up_m, "A-SHOWCASE"), (p.pool_water_z - p.depth_down_m, "A-HIDDEN")):
        sh.rect(m(yc - hd), m(zc - hh), m(yc + hd), m(zc + hh), lay)
        # R11 L 型支架：水下水平臂（滑车 -> 柜下）+ 立臂（托底板），导轨与滑车在水面下
        zr = zc - tr.bracket_drop_m
        sh.poly([(m(yw - tr.CARRIAGE_Y[0]), m(zr)), (m(yc), m(zr)), (m(yc), m(zc - hh))], "A-RAIL")
        sh.rect(m(yw - tr.CARRIAGE_Y[0]), m(zr - tr.CARRIAGE_HALF_H), m(yw - tr.CARRIAGE_Y[1]),
                m(zr + tr.CARRIAGE_HALF_H), "A-RAIL")
        sh.elev_tag(m(yc+.09), m(zc + hh), zc + hh, note="L柜顶", flip=zc < p.pool_water_z)
    sh.text(f"316L L型支架 悬臂{p.arm_length_m:.2f}m", m(yc+.92), m(.38), 2.4)
    sh.text(f"下沉{tr.bracket_drop_m:.2f}m  导轨/罩顶{tr.rail_hardware_top_z:+.2f}", m(yc+.92), m(.08), 2.4)
    # 南侧校道人眼视线（与 evaluate_elements 中 1.60 m 眼高一致）
    eye = 1.60
    z_ex = lv["exhibit_centre"]
    sh.msp.add_line((0, m(eye)), (m(p.zun_y), m(z_ex)),
                    dxfattribs={"layer": "A-NOTE"})
    tier1 = math.degrees(math.atan2(.60 - z_ex, p.zun_y - 5.75))
    sh.text("南路人眼+1.60 / 望主展中心 %.1f°  一级观赏 %.1f°（设计假设）"
            % (math.degrees(math.atan2(eye - z_ex, p.zun_y)), tier1), m(0.3), m(eye) + sh.h(3.0),
            2.4, "A-NOTE", ML)
    _section_tags(sh, segs, skip=("pool", "tier3_channel", "south_edge", "bank_rock"))
    sh.elev_tag(660., 0., 0., note="渠面")
    sh.text("石矶 +0.050", 2080., 500., 2.4)
    sh.elev_tag(9270., m(p.pool_water_z), p.pool_water_z, note="池面")
    sh.elev_tag(6760., m(p.pool_bottom_z), p.pool_bottom_z, flip=True)   # R12：让开主展柜台基（y ≥ 6.95）
    sh.text("浅底", 7280., -1780., 2.3)
    sh.elev_tag(9170., m(M.trench_floor_z), M.trench_floor_z, note="槽底", flip=True)
    sh.dim_chain([m(t) for t in ts], m(datum), -m(0.6), horizontal=True)
    sh.dim((0, m(datum)), (m(p.site_depth_y), m(datum)), (0, m(datum) - m(1.3)))
    zs = sorted({0.0, -p.total_drop_m / 3.0, -2 * p.total_drop_m / 3.0, p.pool_water_z, p.pool_bottom_z,
                 M.trench_floor_z})
    sh.dim_chain([m(z) for z in zs], m(p.site_depth_y), m(1.2), horizontal=False)
    sh.title(0, m(datum) - m(3.0), f"剖面 A-A（南北向 x={SECTION_AA_X:.1f}m，向西看）")
    sh.scale_bar(m(4.0), m(datum) - m(3.8), 3)
    return sh


def _draw_cascade_ew(sh: Sheet, M: Model, y_cut: float, t0: float):
    p = M.p
    segs = section_profile(M, "y", y_cut, t0, p.site_length_x)
    datum = M.trench_floor_z - 0.30
    ts = _cut_ground(sh, M, segs, datum)
    _section_tags(sh, segs, skip=("tier2_view", "tier3_channel", "east_edge")
                  if y_cut == p.bridge_center_y else ())
    sh.dim_chain([m(t) for t in ts], m(datum), -m(0.6), horizontal=True)
    return segs, datum


def draw_section_bb(M: Model) -> Sheet:
    p, sh = M.p, Sheet(50)
    t0 = p.pool_length_x - 6.0
    segs, datum = _draw_cascade_ew(sh, M, p.cascade_center_y, t0)
    hyd = M.metrics["hydraulics"]
    for i, wx in enumerate(M.site.get_weir_x_positions()):
        z_lip = -i * p.total_drop_m / 3.0
        crest = z_lip + hyd["banks"]["weir_crest_z"]
        from water_detail import weir_supports
        from channel_banks import FINGER_RADIUS_M
        for _, (xa, xb, _, _, za, zb) in weir_supports(i, wx, z_lip, crest):
            sh.rect(m(xa), m(za), m(xb), m(zb), "A-ELEM")
        jet = hyd["nappes"][i]
        sx = jet["lip_x"] + .068
        sh.msp.add_circle(mp((sx, crest-.025)), 12, dxfattribs={"layer": "A-ELEM"})
        sh.rect(m(sx-.003), m(crest-.025-FINGER_RADIUS_M), m(sx+.003), m(crest-.037), "A-ELEM")
        sh.poly([mp((jet["lip_x"]-u*jet["throw_m"], jet["lip_top_z"]+(jet["tail_z"]-jet["lip_top_z"])*u*u))
                 for u in [j/16 for j in range(17)]], "A-WATER")
        sh.text(f"堰{i + 1} 堰上水头 {hyd['weir_nappe_head_mm']:.1f}mm", m(wx), m(z_lip) + sh.h(9.0), 2.4, "A-WATER")
    poses = [ps for ps in M.track.get_all_poses(0.0) if ps.phase == "east_ascent" or ps.phase == "upper_drift"]
    em_x = M.metrics["kinematics"]["emergence_x_m"]
    for ps in poses:
        if ps.center.x >= t0:
            c = ps.center
            hw, hh = ps.size[0]/2, ps.size[2]/2
            sh.rect(m(c.x - hw), m(c.z - hh), m(c.x + hw), m(c.z + hh), "A-SHOWCASE")
    sh.text(f"展柜东端浮出 x={em_x:.2f}", m(em_x-1.75), m(p.pool_water_z + p.height_up_m) + sh.h(9.0), 2.4, "A-SHOWCASE")
    sh.msp.add_line((m(t0), m(p.colonnade_face_y - p.colonnade_face_y)), (m(t0), m(0)), dxfattribs={"layer": "A-PROJ"})
    zs = [p.pool_bottom_z, p.pool_water_z, -2 * p.total_drop_m / 3.0, -p.total_drop_m / 3.0, 0.0]
    sh.dim_chain([m(z) for z in sorted(set(zs))], m(p.site_length_x), m(1.0), horizontal=False)
    sh.text(f"跌水段坡降 {hyd['cascade_slope_pct']:.2f}%  流量 {hyd['flow_m3h']:.0f} m³/h  落差 0.50 / 0.50 / 0.35 m  翻齿详节点08", m(t0), m(1.2), 2.6, align=ML)
    sh.title(m(t0), m(datum) - m(2.2), f"剖面 B-B（东西向 y={p.cascade_center_y:.2f}m 跌水中线，向北看）")
    sh.scale_bar(m(t0 + 4.0), m(datum) - m(3.0), 3)
    return sh


def draw_bridge_profile(sh, model):
    for part in north_projection(model.p):
        points = [mp(q) for q in profile(part)]
        rail = part.kind in ("bridge_panel", "bridge_post", "bridge_drum", "bridge_rail")
        sh.poly(points, "A-PROJ" if rail else "A-CUT", closed=True)
        if part.kind in ("bridge_keystone", "bridge_cap"):
            sh.hatch(points, "A-ELEM", 30)
    for x in (30.08, 33.00):
        sh.rect(m(x), -150, m(x+.12), 50, "A-CUT")


def draw_section_cc(M: Model) -> Sheet:
    p, sh = M.p, Sheet(50)
    t0 = p.pool_length_x - 2.0
    segs, datum = _draw_cascade_ew(sh, M, p.bridge_center_y, t0)
    br = M.ground.build_east_bridge()
    draw_bridge_profile(sh, M)
    st = M.ground.build_east_bridge_stairs()
    a, b = br.xmin, br.xmax
    sh.dim(mp((a, .4)), mp((b, .4)), mp((a, 2.2)))
    sh.dim(mp((st[-1].xmin, .4)), mp((a, .4)), mp((a, 2.2)))
    sh.dim(mp((30.2, .05)), mp((33, .05)), mp((30.2, -.96)))
    sh.dim(mp((b, 0)), mp((b, .4)), mp((34.85, 0)), angle=90)
    sh.dim(mp((b, br.zmax)), mp((b, br.zmax + STONE_BRIDGE["rail_h_m"])), mp((34.85, 0)), angle=90)
    sh.text(f"浅石拱 +0.40  西6级 150×280 / 全栏{STONE_BRIDGE['rail_h_m']*1000:.0f}", m(t0), m(1.65), 2.6, align=ML)
    sh.text(f"水面 0.00，50 mm 采样最低 {clearance()['min_clearance_m']:.3f} m", m(t0), m(1.17), 2.6, align=ML)
    sh.text("东端接驳越界待核", m(35.09), m(.92), 2.4, "A-NOTE", ML)
    sh.title(m(t0), m(datum) - m(2.2), f"剖面 C-C（东西向 y={p.bridge_center_y:.2f}m 东入口石桥，向北看）")
    sh.scale_bar(m(t0 + 4.0), m(datum) - m(3.0), 3)
    return sh


def draw_rail_elevation(M: Model) -> Sheet:
    p, sh = M.p, Sheet(100)
    yw = p.rail_wall_y
    # 北墙展开立面：x 为水平，z 为竖向
    sh.rect(0, m(M.trench_floor_z), m(p.pool_length_x), 0, "A-CUT")
    sh.hatch([(0, m(M.trench_floor_z)), (m(p.pool_length_x), m(M.trench_floor_z)),
              (m(p.pool_length_x), m(p.pool_water_z)), (0, m(p.pool_water_z))], "A-WATER-HATCH", 151, transparency=0.5)
    sh.msp.add_line((0, m(p.pool_water_z)), (m(p.pool_length_x), m(p.pool_water_z)),
                    dxfattribs={"layer": "A-WATER", "lineweight": 35})
    # R11：导轨中心线整圈在水下（比展柜环路低 bracket_drop_m），展柜环路以细线示意。
    sh.poly([(m(q.x), m(q.z)) for q in M.track.get_track_polyline()], "A-RAIL", lineweight=50)
    sh.poly([(m(q.x), m(q.z)) for q in M.track.get_case_polyline()], "A-NOTE", lineweight=13)
    for ps in M.track.get_all_poses(0.0):
        c = ps.center
        hw, hh = ps.size[0]/2, ps.size[2]/2
        sh.rect(m(c.x - hw), m(c.z - hh), m(c.x + hw), m(c.z + hh), "A-SHOWCASE" if ps.is_visible else "A-HIDDEN")
        post = M.track.bracket_boxes(ps)["LBracket_Post_36x80"]
        sh.msp.add_line((m(c.x), m(post[4])), (m(c.x), m(post[5])), dxfattribs={"layer": "A-RAIL"})
    kin = M.metrics["kinematics"]
    sh.elev_tag(m(1.0), m(p.pool_water_z), p.pool_water_z, note="水面")
    sh.elev_tag(m(1.0), m(M.trench_floor_z), M.trench_floor_z, note="槽底", flip=True)
    sh.elev_tag(m(1.0), 0, 0.0, note="檐廊")
    sh.dim((m(M.track.x_center - 0.5 * p.rail_length_m), m(M.trench_floor_z)),
           (m(M.track.x_center + 0.5 * p.rail_length_m), m(M.trench_floor_z)),
           (0, m(M.trench_floor_z - 0.8)))
    sh.dim((0, m(M.trench_floor_z)), (m(p.pool_length_x), m(M.trench_floor_z)), (0, m(M.trench_floor_z - 1.6)))
    # R11：右侧竖向尺寸 = 水下轨距 1050 + 支架下沉 720（展柜上程中心）
    zr = [M.track.rail_z_down, M.track.rail_z_up, p.pool_water_z + p.height_up_m]
    sh.dim_chain([m(z) for z in zr], m(p.pool_length_x), m(1.0), horizontal=False)
    sh.text(f"上轨东→西（与水同向）可见 {kin['visible_showcase_count']} 柜；下轨西→东水下回程 "
            f"{kin['submerged_showcase_count']} 柜；环长 {kin['rail_perimeter_m']:.1f}m，"
            f"周期 {kin['cycle_time_min']:.1f}min，v={p.showcase_speed_mps:.2f}m/s", m(0), m(0.9), 2.6, align=ML)
    sh.text(f"MSML 循环 / S 600×440×260  M 800×440×340  L 1040×440×380  / 最小潜余 {kin['submergence_margin_m']*1000:.0f}"
            f" / 导轨 {M.track.rail_z_up:+.3f} / {M.track.rail_z_down:+.3f}，转向罩顶 {M.track.rail_hardware_top_z:+.2f}",
            0, m(.43), 2.5, "A-SHOWCASE", ML)
    sh.title(0, m(M.trench_floor_z - 3.2), f"北墙 y={yw:.2f} 轨道展开立面（向北看，t=0 相位）")
    sh.scale_bar(m(8.0), m(M.trench_floor_z - 4.8), 5)
    return sh


def render_png(dxf_path: str, png_path: str) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from ezdxf import recover
    from ezdxf.addons.drawing import Frontend, RenderContext
    from ezdxf.addons.drawing.config import Configuration, BackgroundPolicy, LineweightPolicy
    from ezdxf.addons.drawing.matplotlib import MatplotlibBackend

    plt.rcParams["font.sans-serif"] = ["SimHei", "Microsoft YaHei", "Noto Sans CJK SC"]
    doc, _ = recover.readfile(dxf_path)
    fig = plt.figure(figsize=(16, 10))
    ax = fig.add_axes([0, 0, 1, 1])
    cfg = Configuration(background_policy=BackgroundPolicy.WHITE, lineweight_policy=LineweightPolicy.RELATIVE,
                        lineweight_scaling=1.2)
    Frontend(RenderContext(doc), MatplotlibBackend(ax), config=cfg).draw_layout(doc.modelspace())
    fig.savefig(png_path, dpi=200, facecolor="white")
    plt.close(fig)


def main() -> List[str]:
    os.makedirs(OUT_DIR, exist_ok=True)
    M = Model.build()
    jobs = [
        ("V2_01_总平面_1to100", draw_plan),
        ("V2_02_剖面AA_1to50", draw_section_aa),
        ("V2_03_剖面BB_1to50", draw_section_bb),
        ("V2_04_剖面CC_1to50", draw_section_cc),
        ("V2_05_北墙轨道展开立面_1to100", draw_rail_elevation),
    ]
    out = []
    for name, fn in jobs:
        dxf = fn(M).save(os.path.join(OUT_DIR, name + ".dxf"))
        render_png(dxf, os.path.join(OUT_DIR, name + ".png"))
        out.append(dxf)
        print("wrote", dxf)
    return out


if __name__ == "__main__":
    main()
