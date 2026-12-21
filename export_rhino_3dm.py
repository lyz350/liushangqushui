"""
export_rhino_3dm.py - 使用 rhino3dm 无头导出分层可编辑的 Rhino 8 (.3dm) 实体三维模型

第二版 Step 1 升级：
- L1 台地全部做成自基准标高 -1.65/-2.30 m 起算的真实实体阶梯（含踢面墙体）与 0.15 m 深曲水明渠槽底；
- 水池池底做成阶梯形：南侧浅水区 -1.50 m、北墙轨槽区 -2.76 m（R11：1.26 m 深不锈钢防水轨槽，容下程 L 型支架与滑车）；
- L2 曲水明渠、跌水梯级池、主水池生成实体水体，并设三道带侧挡水墙的实体堰口；
- L4 东入口石桥东西向横跨东臂水渠 (x 29.7~33.5, y 6.0~7.4) 并带 6 级西踏步落到二级观赏区；
- L4 西侧南北直跑楼梯（7 级，取代原双跑坡道）：顶平台 + 逐级踏步实体，严格避开水池与南臂明渠。
"""

import os
import sys
import rhino3dm
import water_detail

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from liushang_core import (
    GroundElementsModel,
    ShowcaseTrackModel,
    SiteGeometryBuilder,
    SiteParameters,
    WaterLoopModel,
    build_default_comparison_schemes,
)


def _add_layer(model: rhino3dm.File3dm, name: str, r: int, g: int, b: int) -> int:
    layer = rhino3dm.Layer()
    layer.Name = name
    layer.Color = (r, g, b, 255)
    return model.Layers.Add(layer)


def _make_box_brep(xmin: float, xmax: float, ymin: float, ymax: float, zmin: float, zmax: float) -> rhino3dm.Brep:
    bbox = rhino3dm.BoundingBox(
        rhino3dm.Point3d(xmin, ymin, zmin),
        rhino3dm.Point3d(xmax, ymax, zmax),
    )
    return rhino3dm.Brep.CreateFromBox(rhino3dm.Box(bbox))


def _make_polygon_prism(vertices_xy, z_bottom: float, z_top: float):
    if sum(vertices_xy[i-1][0]*y-x*vertices_xy[i-1][1] for i, (x, y) in enumerate(vertices_xy)) < 0:
        vertices_xy = list(reversed(vertices_xy))
    pts = [rhino3dm.Point3d(x, y, z_bottom) for x, y in vertices_xy]
    pts.append(pts[0])
    crv = rhino3dm.PolylineCurve(pts)
    return rhino3dm.Extrusion.Create(crv, z_top - z_bottom, True)


def export_liushang_3dm(
    out_path: str = os.path.join(_HERE, "liushang_qushui_v2.3dm"),
    params: SiteParameters | None = None,
    time_sec: float = 0.0,
) -> str:
    if params is None:
        _, params = build_default_comparison_schemes()[0]

    site = SiteGeometryBuilder(params)
    water = WaterLoopModel(params, site)
    track = ShowcaseTrackModel(params)
    ground = GroundElementsModel(params)

    model = rhino3dm.File3dm()
    model.Settings.ModelUnitSystem = rhino3dm.UnitSystem.Meters

    layers = {
        "L1_Site_Zones": _add_layer(model, "L1_Site_Zones", 100, 116, 139),
        "L1_Step_Lines_E0_E3": _add_layer(model, "L1_Step_Lines_E0_E3", 30, 41, 59),
        "L2_Visible_Water_Loop": _add_layer(model, "L2_Visible_Water_Loop", 2, 132, 199),
        "L2_Cascade_Weirs": _add_layer(model, "L2_Cascade_Weirs", 14, 165, 233),
        "L2_Hidden_Pump_Pipe": _add_layer(model, "L2_Hidden_Pump_Pipe", 148, 163, 184),
        "L3_Showcase_Rail": _add_layer(model, "L3_Showcase_Rail", 180, 83, 9),
        "L3_Showcases_Upper": _add_layer(model, "L3_Showcases_Upper", 217, 119, 6),
        "L3_Showcases_Submerged": _add_layer(model, "L3_Showcases_Submerged", 120, 113, 108),
        "L3_Support_Arms": _add_layer(model, "L3_Support_Arms", 71, 85, 105),
        "L4_Poetry_Boards": _add_layer(model, "L4_Poetry_Boards", 22, 163, 74),
        "L4_SW_Pavilions": _add_layer(model, "L4_SW_Pavilions", 124, 58, 237),
        "L4_East_Stone_Bridge": _add_layer(model, "L4_East_Stone_Bridge", 220, 38, 38),
        "L4_West_Stair": _add_layer(model, "L4_West_Stair", 13, 148, 136),
        "L6_Control_Sections": _add_layer(model, "L6_Control_Sections", 225, 29, 72),
    }

    # L1: E0..E3 边界线与真实阶梯实体
    for name, pts in site.get_step_polylines().items():
        attr = rhino3dm.ObjectAttributes()
        attr.LayerIndex = layers["L1_Step_Lines_E0_E3"]
        attr.Name = name
        pl = rhino3dm.Polyline([rhino3dm.Point3d(x, y, 0.0) for x, y in pts])
        model.Objects.AddPolyline(pl, attr)

    datum_bottom = params.pool_bottom_z - params.pool_trench_depth_m - 0.15  # -2.91 m 结构垫层底（R11）
    trench_y0 = track.trench_south_y

    for zone in site.build_zones():
        attr = rhino3dm.ObjectAttributes()
        attr.LayerIndex = layers["L1_Site_Zones"]
        attr.Name = f"{zone.key}_{zone.name}"
        if zone.key == "pool":
            # 水池拆分为南侧浅水池底 (-1.50m) 与北墙下轨槽 (槽底 track.trench_floor_z)
            south_slab = _make_box_brep(0.0, params.pool_length_x, params.pool_south_y, trench_y0, datum_bottom, params.pool_bottom_z)
            attr.Name = "pool_south_slab_-1.50m"
            model.Objects.AddBrep(south_slab, attr)

            attr_trench = rhino3dm.ObjectAttributes()
            attr_trench.LayerIndex = layers["L1_Site_Zones"]
            attr_trench.Name = "pool_north_rail_trench_%.2fm" % track.trench_floor_z
            trench_slab = _make_box_brep(0.0, params.pool_length_x, trench_y0, params.colonnade_face_y, datum_bottom, params.pool_bottom_z - params.pool_trench_depth_m)
            model.Objects.AddBrep(trench_slab, attr_trench)
        elif zone.key == "tier3_channel":
            # 第三级明渠实体槽底 (-0.15m) 与外/内侧挡水石埂
            for name, box in water_detail.beds(params, site):
                attr.Name = name
                model.Objects.AddBrep(_make_box_brep(*box), attr)
            for suffix, box in water_detail.curbs(params):
                attr.Name = "channel_curb_" + suffix
                model.Objects.AddBrep(_make_box_brep(*box), attr)
            for name, mat, verts, zb, zt in water_detail.bank_polygons(params):
                attr.Name = name
                model.Objects.AddExtrusion(_make_polygon_prism(verts, zb, zt), attr)
        if zone.key == "pool":
            continue
        z_bot = datum_bottom if zone.key == "colonnade" else -1.65
        z_top = -params.channel_depth_h if zone.key == "tier3_channel" else zone.elevation_z
        for i, pc in enumerate(water_detail.zone_pieces(zone, params)):
            attr.Name = f"{zone.key}_{zone.name}" + (f"_{i+1}" if i else "")
            ext = _make_polygon_prism(pc, z_bot, z_top)
            if ext is not None:
                model.Objects.AddExtrusion(ext, attr)

    # 檐廊 14 根结构柱
    col_xs = [min(params.site_length_x - 0.5, i * params.column_spacing) for i in range(params.colonnade_columns)]
    for idx, cx in enumerate(col_xs):
        attr = rhino3dm.ObjectAttributes()
        attr.LayerIndex = layers["L1_Site_Zones"]
        attr.Name = f"Colonnade_Col_{idx + 1}"
        brep = _make_box_brep(cx, cx + 0.45, params.colonnade_face_y, params.colonnade_face_y + 0.45, 0.0, 3.6)
        model.Objects.AddBrep(brep, attr)

    # L2: 实体水体（明渠南臂/东臂、跌水梯级水池、主水池）+ 流线 + 三道带挡墙堰口 + 隐藏暗道
    wps = water.get_waypoints()
    attr_vis = rhino3dm.ObjectAttributes()
    attr_vis.LayerIndex = layers["L2_Visible_Water_Loop"]
    attr_vis.Name = "Water_Loop_Visible_P1_to_P5"
    model.Objects.AddPolyline(
        rhino3dm.Polyline([rhino3dm.Point3d(q.x, q.y, q.z) for q in water.plan_axis()]),
        attr_vis,
    )

    eff_channel_width = params.resolve_crowd_flow().effective_channel_width_b
    attr = rhino3dm.ObjectAttributes()
    attr.LayerIndex = layers["L2_Visible_Water_Loop"]
    attr.Name = "Water_Channel_South_Arm"
    model.Objects.AddExtrusion(_make_polygon_prism(*water_detail.south_water(params)), attr)
    water_solids = water_detail.wet_boxes(params, site, track)
    for wlbl, (x0, x1, y0, y1, z0, z1) in water_solids:
        attr_ws = rhino3dm.ObjectAttributes()
        attr_ws.LayerIndex = layers["L2_Visible_Water_Loop"]
        attr_ws.Name = wlbl
        model.Objects.AddBrep(_make_box_brep(x0, x1, y0, y1, z0, z1), attr_ws)

    attr_hid = rhino3dm.ObjectAttributes()
    attr_hid.LayerIndex = layers["L2_Hidden_Pump_Pipe"]
    attr_hid.Name = "Water_Loop_Hidden_P5_to_P1"
    model.Objects.AddPolyline(
        rhino3dm.Polyline([rhino3dm.Point3d(pt.x, pt.y, pt.z) for pt in water.get_hidden_return_polyline()]),
        attr_hid,
    )

    for idx, wx in enumerate(site.get_weir_x_positions()):
        wz = -idx * (params.total_drop_m / 3.0)
        attr_w = rhino3dm.ObjectAttributes()
        attr_w.LayerIndex = layers["L2_Cascade_Weirs"]
        attr_w.Name = f"Cascade_Weir_{idx + 1}"
        crest = wz + water.evaluate_hydraulics()["banks"]["weir_crest_z"]
        for label, dims in water_detail.weir_supports(idx, wx, wz, crest):
            attr_w.Name = f"Cascade_Weir_{idx+1}" + ("" if label == "Body" else "_"+label)
            model.Objects.AddBrep(_make_box_brep(*dims), attr_w)
        for cheek_lbl, cy0, cy1 in [("SouthCheek", 7.43, 7.55), ("NorthCheek", 9.55, 9.65)]:
            attr_ck = rhino3dm.ObjectAttributes()
            attr_ck.LayerIndex = layers["L2_Cascade_Weirs"]
            attr_ck.Name = f"Cascade_Weir_{idx + 1}_{cheek_lbl}"
            end_x = 33.-eff_channel_width if idx == 0 and cheek_lbl == "SouthCheek" else wx + params.step_width_east
            model.Objects.AddBrep(_make_box_brep(wx, end_x, cy0, cy1, wz - .50, wz + .12), attr_ck)

    # L3: 贴北墙水下闭环导轨中心线（R11 比展柜环路低 bracket_drop_m）、L 型支架与循环展柜
    attr_rail = rhino3dm.ObjectAttributes()
    attr_rail.LayerIndex = layers["L3_Showcase_Rail"]
    attr_rail.Name = "Showcase_XZ_Track_Loop"
    model.Objects.AddPolyline(
        rhino3dm.Polyline([rhino3dm.Point3d(pt.x, pt.y, pt.z) for pt in track.get_track_polyline()]),
        attr_rail,
    )

    for pose in track.get_all_poses(time_sec):
        sw, sd, sh = pose.size
        c = pose.center
        attr_box = rhino3dm.ObjectAttributes()
        attr_box.LayerIndex = layers["L3_Showcases_Upper"] if pose.is_visible else layers["L3_Showcases_Submerged"]
        attr_box.Name = f"Showcase_{pose.index + 1}_{pose.phase}"
        brep = _make_box_brep(
            c.x - 0.5 * sw,
            c.x + 0.5 * sw,
            c.y - 0.5 * sd,
            c.y + 0.5 * sd,
            c.z - 0.5 * sh,
            c.z + 0.5 * sh,
        )
        model.Objects.AddBrep(brep, attr_box)

        # L 型支架中心线：滑车（水下导轨）-> 水平臂 -> 立臂 -> 展柜底板
        attr_arm = rhino3dm.ObjectAttributes()
        attr_arm.LayerIndex = layers["L3_Support_Arms"]
        attr_arm.Name = f"Support_LBracket_{pose.index + 1}"
        rail = track.rail_point(c)
        model.Objects.AddPolyline(
            rhino3dm.Polyline([
                rhino3dm.Point3d(c.x, params.rail_wall_y, rail.z),
                rhino3dm.Point3d(c.x, c.y, rail.z),
                rhino3dm.Point3d(c.x, c.y, c.z - 0.5 * sh),
            ]),
            attr_arm,
        )

    # R12 主展柜（MainShowcase_*；zun_parts 为兼容旧入口名，已不是三足樽）
    from pavilion_detail import part_mesh
    from zun_display import zun_parts
    for part in zun_parts(params):
        attr = rhino3dm.ObjectAttributes()
        attr.Name = part.name
        attr.LayerIndex = layers["L3_Showcases_Upper"]
        model.Objects.AddMesh(part_mesh(part, rhino3dm), attr)

    # L4: 诗牌、西南亭簇、东西向东入口石桥及其西端 6 级踏步
    layer_lookup = {
        "board": layers["L4_Poetry_Boards"],
        "lectern": layers["L4_Poetry_Boards"],
        "pavilion": layers["L4_SW_Pavilions"],
        "bridge": layers["L4_East_Stone_Bridge"],
        "bridge_stair": layers["L4_East_Stone_Bridge"],
        "mirror_basin": layers["L2_Visible_Water_Loop"],
    }
    elements = (
        ground.build_boards()
        + ground.build_pavilions()
        + [ground.build_east_bridge()]
        + ground.build_east_bridge_stairs()
        + ([ground.build_ne_mirror_basin()] if params.ne_basin_enabled else [])
    )
    for item in elements:
        attr_el = rhino3dm.ObjectAttributes()
        attr_el.LayerIndex = layer_lookup[item.kind]
        attr_el.Name = item.label
        brep = _make_box_brep(item.xmin, item.xmax, item.ymin, item.ymax, item.zmin, item.zmax)
        model.Objects.AddBrep(brep, attr_el)

    # L4: 西侧南北直跑楼梯（顶平台 + 逐级踏步实体）
    lift = ground.build_west_lift()
    for seg in [ground.build_west_stair_segments()[0]] + ground.build_west_stair_steps() + ([lift] if lift else []):
        attr_r = rhino3dm.ObjectAttributes()
        attr_r.LayerIndex = layers["L4_West_Stair"]
        attr_r.Name = seg.label
        model.Objects.AddBrep(_make_box_brep(seg.xmin, seg.xmax, seg.ymin, seg.ymax, seg.zmin, seg.zmax), attr_r)

    # L6: 控制性剖面参照线
    sec_aa = rhino3dm.ObjectAttributes()
    sec_aa.LayerIndex = layers["L6_Control_Sections"]
    sec_aa.Name = "Section_AA_NorthSouth_X12.3"
    model.Objects.AddLine(rhino3dm.Point3d(12.3, -0.5, 0.0), rhino3dm.Point3d(12.3, 13.2, 0.0), sec_aa)

    sec_bb = rhino3dm.ObjectAttributes()
    sec_bb.LayerIndex = layers["L6_Control_Sections"]
    sec_bb.Name = "Section_BB_EastWest_Y8.55"
    model.Objects.AddLine(rhino3dm.Point3d(-0.5, 8.55, 0.0), rhino3dm.Point3d(34.2, 8.55, 0.0), sec_bb)

    model.Write(out_path, 8)
    return out_path


if __name__ == "__main__":
    saved = export_liushang_3dm()
    print(f"[Done] Exported Rhino 8 model: {saved}")
