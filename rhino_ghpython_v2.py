"""
rhino_ghpython_v2.py - Rhino 8 Grasshopper (Python 3 / CPython) 6 层联动组件源码
对应 C楼下沉广场第二版设计「流觞曲水」（含东北静水镜池、石桥护栏立柱/索线、西侧南北直跑楼梯与亭簇曲面屋盖构件）。

使用方法：
1. 在 Rhino 8 Grasshopper 画布中添加 Python 3 Script 组件；
2. 添加以下输入端子 (Inputs, Access: Item)：
   - PeakFlow10Min (int, 默认 165): 课间 10 分钟高峰到访人数（主控联动：驱动石桥宽/位、西踏步、第三级干踏面与亭数）
   - ChannelWidth (float, 默认 2.00): 曲水明渠宽 b (m), 0.6~2.0
   - ChannelDepth (float, 默认 0.15): 明渠水深 h (m)
   - PumpFlowM3H (float, 默认 216.0): 泵流量 Q (m3/h)
   - RailLength (float, 默认 22.80): 展柜环路水平长度 Lrail (m)
   - HeightUp (float, 默认 0.55): 上轨露头高度 h_up (m)
   - DepthDown (float, 默认 0.50): 下轨沉水深度 h_dn (m)
   - ArmLength (float, 默认 2.55): 水平支撑臂长 L_arm (m, 2.55 => y = 8.15)
   - ShowcaseSpacing (float, 默认 2.50): 展柜间距 sp (m)
   - ShowcaseSpeed (float, 默认 0.04): 展柜运行线速度 v (m/s)
   - BridgeCenterX (float, 默认 31.60): 东入口石桥中心 X (m, 净跨 2.8m)
   - BridgeCenterY (float, 默认 6.70): 东入口石桥中心 Y (m, 位于跌水 y>=7.55 南侧)
   - BridgeDeckZ (float, 默认 0.40): 东入口石桥面标高 (m)
   - PavilionCount (int, 默认 4): 西南角遮挡亭数量 (3~5)
   - TimeSec (float, 默认 0.0): 动态仿真时刻 t (s)
   可选亭顶输入（不添加端口时使用默认值，柱位与原 8° 柱顶高度保持）：
   - RoofSlopeDeg (float, 默认 8.0): 亭顶坡度 (°)
   - RoofOverhangM (float, 默认 0.035): 亭顶出挑 (m)
   - RoofCellSizeM (float, 默认 0.44): 格构单元尺寸 (m)
   - RoofOpeningMin (float, 默认 0.50): 最小开口比例
   - RoofOpeningMax (float, 默认 0.76): 最大开口比例
   - RoofFoldHeightM (float, 默认 0.018): 折板高度 (m)
   可选曲面屋盖输入（pavilion_detail.py；RoofStyle="shell" 时生效，其余同上为可选端口）：
   - RoofStyle (str, 默认 "shell"): "shell"=双曲隆起屋盖+构造细部(含柱/柱脚/基础, 亭1 东北柱按
     CLUSTER_ADJUSTMENTS 西移以避开亭4), "grid"=原单坡玻璃+折板格栅
   - ShellCrownRatio (float, 默认 0.14): 隆起高度/屋盖短边, 0~0.20
   - ShellPeakU / ShellPeakV (float, 默认 0.50 / 0.50): 隆起峰值位置 (西->东 / 南->北 比例), 0.30~0.70
   - ShellEdgeThickM (float, 默认 0.045): 檐口处屋盖厚度 (m)
   - ShellCrownThickM (float, 默认 0.10): 峰值处屋盖厚度 (m)
   - ShellRibSpacingM (float, 默认 0.22): N-S 曲面龙骨间距 (m)
   - ShellSkylightPattern (int, 默认 2): 肋间条形采光孔 0=关 1=每跨 2=隔跨(对称)
   - ShellSkylightLength (float, 默认 0.45): 采光孔长度 / 屋盖进深
3. 添加以下输出端子 (Outputs)：
   - L1_StepPolylines, L1_ZoneBreps, L2_VisibleWaterPath, L2_HiddenReturnPipe,
     L2_WeirLines, L3_RailCurve, L3_ShowcaseBreps, L3_SupportArms,
     L4_ElementBreps, L5_MetricsReport, L6_SectionLines
"""

import math
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from liushang_core import (
    DualPeriodEvaluator,
    GroundElementsModel,
    ShowcaseTrackModel,
    SiteGeometryBuilder,
    SiteParameters,
    WaterLoopModel,
)
from pavilion_roof import roof_parts, RoofParameters, pavilion_specs
from pavilion_detail import ShellRoofParameters, pavilion_detail_parts
from pump_room import frame_parts, MANHOLE_LID


def _get_port(name, default):
    val = globals().get(name, None)
    return default if val is None else val


params = SiteParameters(
    peak_flow_10min=int(round(float(_get_port("PeakFlow10Min", 165)))),
    channel_width_b=float(_get_port("ChannelWidth", 2.00)),
    channel_depth_h=float(_get_port("ChannelDepth", 0.15)),
    pump_flow_m3s=float(_get_port("PumpFlowM3H", 216.0)) / 3600.0,
    rail_length_m=float(_get_port("RailLength", 22.80)),
    height_up_m=float(_get_port("HeightUp", 0.55)),
    depth_down_m=float(_get_port("DepthDown", 0.50)),
    arm_length_m=float(_get_port("ArmLength", 2.55)),
    showcase_spacing_m=float(_get_port("ShowcaseSpacing", 2.50)),
    showcase_speed_mps=float(_get_port("ShowcaseSpeed", 0.04)),
    bridge_center_x=float(_get_port("BridgeCenterX", 31.60)),
    bridge_center_y=float(_get_port("BridgeCenterY", 6.70)),
    bridge_deck_z=float(_get_port("BridgeDeckZ", 0.40)),
    pavilion_count=int(_get_port("PavilionCount", 4)),
    pool_trench_depth_m=1.26,  # R11 L 型支架下程最低 -2.65 m，槽底 -2.76 m
    # R12：与原生 .gh 的 BracketDrop 同名，导轨环路 = 展柜环路 - bracket_drop_m
    bracket_drop_m=float(_get_port("BracketDrop", 0.72)),
)
time_sec = float(_get_port("TimeSec", 0.0))
roof_params = RoofParameters(
    slope_deg=float(_get_port("RoofSlopeDeg", 8.0)),
    overhang_m=float(_get_port("RoofOverhangM", 0.035)),
    cell_size_m=float(_get_port("RoofCellSizeM", 0.44)),
    opening_min=float(_get_port("RoofOpeningMin", 0.50)),
    opening_max=float(_get_port("RoofOpeningMax", 0.76)),
    fold_height_m=float(_get_port("RoofFoldHeightM", 0.018)),
)
roof_style = str(_get_port("RoofStyle", "shell")).strip().lower()
shell_params = ShellRoofParameters(
    crown_ratio=float(_get_port("ShellCrownRatio", 0.14)),
    peak_u=float(_get_port("ShellPeakU", 0.50)),
    peak_v=float(_get_port("ShellPeakV", 0.50)),
    edge_thickness_m=float(_get_port("ShellEdgeThickM", 0.045)),
    crown_thickness_m=float(_get_port("ShellCrownThickM", 0.10)),
    overhang_m=float(_get_port("RoofOverhangM", 0.035)),
    rib_spacing_m=float(_get_port("ShellRibSpacingM", 0.22)),
    skylight_pattern=int(round(float(_get_port("ShellSkylightPattern", 2)))),
    skylight_length_ratio=float(_get_port("ShellSkylightLength", 0.45)),
)

site_builder = SiteGeometryBuilder(params)
water_model = WaterLoopModel(params, site_builder)
track_model = ShowcaseTrackModel(params)
ground_model = GroundElementsModel(params)
eval_res = DualPeriodEvaluator(params).evaluate_all("GH-Live")

L5_MetricsReport = (
    f"=== 同济 C楼下沉广场「流觞曲水」V2 实时参数报告 ===\n"
    f"总范围: {eval_res['ledger']['gross_site_area_m2']} m2 | 8分区守恒误差: {eval_res['ledger']['ledger_error_m2']} m2\n"
    f"观赏区净面积: {eval_res['ledger']['total_viewing_area_m2']} m2 (0.5m2/人容量: {eval_res['ledger']['standing_capacity_normal_05']} 人)\n"
    f"曲水可见/隐藏: {eval_res['hydraulics']['visible_length_m']}m ({eval_res['hydraulics']['visible_ratio_pct']}%) / "
    f"{eval_res['hydraulics']['hidden_length_m']}m | 泵功率: {eval_res['hydraulics']['pump_power_kw']} kW\n"
    f"展柜总数/露头: {eval_res['kinematics']['showcase_count']} / {eval_res['kinematics']['visible_showcase_count']} "
    f"| 周期: {eval_res['kinematics']['cycle_time_min']} min | 阅读停留: {eval_res['kinematics']['reading_dwell_sec']} s\n"
    f"石桥(东西向)错距/净空: {eval_res['elements']['bridge_emergence_clearance_m']}m / {eval_res['elements']['bridge_soffit_clearance_m']}m "
    f"| 西楼梯合规: {eval_res['elements']['west_stair_compliant']} | 无冲突: {eval_res['elements']['bridge_conflict_free']}\n"
    f"综合评价分: {eval_res['composite_score']}\n"
    f"人流全局联动({eval_res['crowd_flow']['peak_flow_10min']}人/10min): "
    f"同时停留需求 {eval_res['crowd_flow']['stairs_and_steps']['peak_dwell_demand_persons']} 人 / "
    f"净站立容量 {eval_res['crowd_flow']['stairs_and_steps']['viewing_capacity_05_persons']} 人 "
    f"(缺口 {eval_res['crowd_flow']['stairs_and_steps']['viewing_deficit_persons']} 人)\n"
    f"石桥/踏步联动: 需宽 {eval_res['crowd_flow']['bridge']['required_width_m']:.2f}m -> "
    f"实宽 {eval_res['crowd_flow']['bridge']['actual_width_m']:.2f}m "
    f"(缺口 {eval_res['crowd_flow']['bridge']['width_deficit_m']:.2f}m) | 中心Y={eval_res['crowd_flow']['bridge']['effective_center_y_m']:.2f}m\n"
    f"台阶干踏面/亭簇联动: 有效渠宽 {eval_res['crowd_flow']['stairs_and_steps']['effective_channel_width_b']:.2f}m "
    f"(干踏边 {eval_res['crowd_flow']['stairs_and_steps']['tier3_dry_strip_width_m']:.2f}m) | "
    f"亭 {eval_res['crowd_flow']['pavilions']['actual_count']} 座 "
    f"(容量 {eval_res['crowd_flow']['pavilions']['capacity_persons']} 人, 缺口 {eval_res['crowd_flow']['pavilions']['shelter_deficit_m2']:.2f} m2)\n"
)

L1_StepPolylines = []
L1_ZoneBreps = []
L2_VisibleWaterPath = None
L2_HiddenReturnPipe = None
L2_WeirLines = []
L3_RailCurve = None
L3_ShowcaseBreps = []
L3_SupportArms = []
L4_ElementBreps = []
L6_SectionLines = []

try:
    import Rhino.Geometry as rg

    def _rg_box(xmin, xmax, ymin, ymax, zmin, zmax):
        box = rg.Box(
            rg.Plane.WorldXY,
            rg.Interval(min(xmin, xmax), max(xmin, xmax)),
            rg.Interval(min(ymin, ymax), max(ymin, ymax)),
            rg.Interval(min(zmin, zmax), max(zmin, zmax)),
        )
        return box.ToBrep()

    def _rg_cylinder_between(pt_a, pt_b, radius):
        pa = rg.Point3d(pt_a[0], pt_a[1], pt_a[2])
        pb = rg.Point3d(pt_b[0], pt_b[1], pt_b[2])
        vec = pb - pa
        length = vec.Length
        if length < 1e-6:
            return None
        plane = rg.Plane(pa, vec)
        cyl = rg.Cylinder(rg.Circle(plane, radius), length)
        return cyl.ToBrep(True, True)

    def _roof_brep(part):
        """Convert one shared quad-mesh roof part to a validated Rhino Brep."""
        mesh = rg.Mesh()
        try:
            for x, y, z in part.vertices:
                mesh.Vertices.Add(float(x), float(y), float(z))
            for a, b, c, d in part.faces:
                mesh.Faces.AddFace(int(a), int(b), int(c), int(d))
            mesh.Normals.ComputeNormals()
            if not mesh.IsValid:
                raise ValueError("Invalid roof mesh: {} ({})".format(part.name, part.kind))
            brep = rg.Brep.CreateFromMesh(mesh, True)
            if brep is None or not brep.IsValid:
                raise ValueError("Invalid roof Brep: {} ({})".format(part.name, part.kind))
            return brep
        finally:
            mesh.Dispose()

    # L1: E0..E3 与 8 分区实体阶梯 + 阶梯水池底(含北墙轨槽) + 东北静水镜池基底与水面
    for _, pts in site_builder.get_step_polylines().items():
        L1_StepPolylines.append(rg.PolylineCurve([rg.Point3d(pt[0], pt[1], 0.0) for pt in pts]))

    trench_depth = getattr(params, "pool_trench_depth_m", 0.65)
    trench_y0 = track_model.trench_south_y
    datum_bot = params.pool_bottom_z - trench_depth - 0.15
    for zone in site_builder.build_zones():
        if zone.key == "pool":
            L1_ZoneBreps.append(_rg_box(0.0, params.pool_length_x, params.pool_south_y, trench_y0, datum_bot, params.pool_bottom_z))
            L1_ZoneBreps.append(_rg_box(0.0, params.pool_length_x, trench_y0, params.colonnade_face_y, datum_bot, params.pool_bottom_z - trench_depth))
        else:
            top_z = -params.channel_depth_h if zone.key == "tier3_channel" else zone.elevation_z
            bot_z = datum_bot if zone.key == "colonnade" else -1.65
            pts3 = [rg.Point3d(pt[0], pt[1], bot_z) for pt in zone.vertices_xy]
            pts3.append(pts3[0])
            ext = rg.Extrusion.Create(rg.PolylineCurve(pts3), top_z - bot_z, True)
            if ext:
                L1_ZoneBreps.append(ext.ToBrep())

    crowd_plan = params.resolve_crowd_flow()
    if crowd_plan.tier3_dry_strip_width_m > 1e-4:
        eff_b = crowd_plan.effective_channel_width_b
        y_in = params.south_margin + eff_b
        y_e1 = params.pool_south_y - 2.0 * params.step_width_south
        x_e1 = params.pool_length_x + 2.0 * params.step_width_east
        x_in = (params.pool_length_x + 3.0 * params.step_width_east) - eff_b
        L1_ZoneBreps.append(_rg_box(6.0, x_in, y_in, y_e1, -params.channel_depth_h, 0.0))
        L1_ZoneBreps.append(_rg_box(x_e1, x_in, y_e1, 8.60, -params.channel_depth_h, 0.0))

    mirror_x0 = getattr(params, "mirror_pool_xmin", params.pool_length_x)
    mirror_x1 = getattr(params, "mirror_pool_xmax", params.site_length_x)
    mirror_y0 = getattr(params, "mirror_pool_ymin", 9.65)
    mirror_y1 = getattr(params, "mirror_pool_ymax", params.colonnade_face_y)
    mirror_w0 = getattr(params, "mirror_pool_water_zmin", -0.08)
    mirror_w1 = getattr(params, "mirror_pool_water_zmax", 0.00)
    L1_ZoneBreps.append(_rg_box(mirror_x0, mirror_x1, mirror_y0, mirror_y1, -1.65, mirror_w0 - 0.04))
    L1_ZoneBreps.append(_rg_box(mirror_x0, mirror_x1, mirror_y0, mirror_y1, mirror_w0 - 0.04, mirror_w0))
    L1_ZoneBreps.append(_rg_box(mirror_x0 + 0.05, mirror_x1 - 0.05, mirror_y0 + 0.05, mirror_y1 - 0.05, mirror_w0, mirror_w1))
    L1_ZoneBreps.append(_rg_box(mirror_x0 - 0.10, mirror_x0 + 0.06, 9.90, 10.40, mirror_w0 + 0.03, mirror_w1 - 0.01))

    # L2: 曲水可见流线 + 隐藏暗道 + 三道自动堰线
    wps = water_model.get_waypoints()
    vis_pts = [wps[key] for key in ("P1", "P2", "P3", "P4", "P5")]
    L2_VisibleWaterPath = rg.PolylineCurve([rg.Point3d(pt.x, pt.y, pt.z) for pt in vis_pts])
    ret_pts = water_model.get_hidden_return_polyline()
    L2_HiddenReturnPipe = rg.PolylineCurve([rg.Point3d(pt.x, pt.y, pt.z) for pt in ret_pts])
    for idx, wx in enumerate(site_builder.get_weir_x_positions()):
        wz = -idx * (params.total_drop_m / 3.0)
        L2_WeirLines.append(rg.Line(rg.Point3d(wx, 7.55, wz), rg.Point3d(wx, 9.55, wz)))

    # L3: XZ 水下闭合导轨（R11 低于展柜环路 bracket_drop_m）+ 时刻 TimeSec 展柜与 L 型支架
    rail_pts = track_model.get_track_polyline()
    L3_RailCurve = rg.PolylineCurve([rg.Point3d(pt.x, pt.y, pt.z) for pt in rail_pts])
    sw = getattr(params, "detailed_showcase_width_x", 0.80)
    sd = getattr(params, "detailed_showcase_depth_y", 0.44)
    sh = getattr(params, "detailed_showcase_height_z", 0.34)
    for pose in track_model.get_all_poses(time_sec):
        ctr = pose.center
        L3_ShowcaseBreps.append(
            _rg_box(
                ctr.x - 0.5 * sw,
                ctr.x + 0.5 * sw,
                ctr.y - 0.5 * sd,
                ctr.y + 0.5 * sd,
                ctr.z - 0.5 * sh,
                ctr.z + 0.5 * sh,
            )
        )
        z_rail = ctr.z - params.bracket_drop_m
        L3_SupportArms.append(rg.PolylineCurve([
            rg.Point3d(ctr.x, params.rail_wall_y, z_rail),
            rg.Point3d(ctr.x, ctr.y, z_rail),
            rg.Point3d(ctr.x, ctr.y, ctr.z - 0.5 * sh),
        ]))

    # L4: 竹简阅读台/诗牌 + 西南四柱单坡轻亭构件 + 东西向石桥(含护栏立柱/索线) + 西侧南北直跑楼梯(含扶手)
    # 展示元素（R5）：竹简阅读台 / 诗牌按 lectern_scheme 由 liushang_core 给出；阅读台细部见 lectern_detail
    from lectern_detail import lectern_parts_for_spec
    for disp in ground_model.build_boards():
        if disp.kind == "lectern":
            for part in lectern_parts_for_spec(disp):
                L4_ElementBreps.append(_roof_brep(part))
        else:
            L4_ElementBreps.append(_rg_box(disp.xmin, disp.xmax, disp.ymin, disp.ymax, disp.zmin, disp.zmax))
    # 西侧三站升降平台（R5，可关）
    for part in ground_model.build_west_lift_parts():
        L4_ElementBreps.append(_rg_box(part.xmin, part.xmax, part.ymin, part.ymax, part.zmin, part.zmax))

    # Keep the existing column tops independent of the optional roof slope.
    slope_tan = math.tan(math.radians(8.0))
    for spec in pavilion_specs(ground_model):
        px0, px1, py0, py1, pz0, ph_s = spec
        ph_n = ph_s - (py1 - py0) * slope_tan
        if roof_style == "shell":
            # The shell module supplies posts too (on base plates, cluster-adjusted).
            detail = pavilion_detail_parts(spec, shell_params)
        else:
            for cx, cy, ch in [
                (px0 + 0.04, py0 + 0.04, ph_s),
                (px1 - 0.04, py0 + 0.04, ph_s),
                (px0 + 0.04, py1 - 0.04, ph_n),
                (px1 - 0.04, py1 - 0.04, ph_n),
            ]:
                L4_ElementBreps.append(_rg_box(cx - 0.04, cx + 0.04, cy - 0.04, cy + 0.04, pz0, ch))
            detail = roof_parts(spec, roof_params)
        for part in detail:
            L4_ElementBreps.append(_roof_brep(part))
    L4_ElementBreps.extend(_rg_box(*box) for _, box in frame_parts())
    L4_ElementBreps.append(_rg_box(*MANHOLE_LID))

    bridge = ground_model.build_east_bridge()
    L4_ElementBreps.append(_rg_box(bridge.xmin, bridge.xmax, bridge.ymin, bridge.ymax, bridge.zmin, bridge.zmax))
    L4_ElementBreps.append(_rg_box(33.12, bridge.xmax + 0.05, bridge.ymin - 0.05, bridge.ymax + 0.05, 0.0, bridge.zmin))
    L4_ElementBreps.append(_rg_box(bridge.xmin - 0.05, 30.08, bridge.ymin - 0.05, bridge.ymax + 0.05, -0.50, bridge.zmin))
    for sidx in range(3):
        sx0 = bridge.xmax + sidx * 0.25
        L4_ElementBreps.append(_rg_box(sx0, sx0 + 0.25, bridge.ymin, bridge.ymax, 0.0, bridge.zmax * (3 - sidx) / 4.0))
    for st_spec in ground_model.build_east_bridge_stairs():
        wz_min = st_spec.zmin - 0.05 if abs(st_spec.zmax - st_spec.zmin) < 1e-4 else st_spec.zmin
        L4_ElementBreps.append(_rg_box(st_spec.xmin, st_spec.xmax, st_spec.ymin, st_spec.ymax, wz_min, st_spec.zmax))
    bridge_post_pts = [
        (28.08, -0.35),
        (28.90, -0.05),
        (bridge.xmin + 0.06, bridge.zmax),
        (30.95, bridge.zmax),
        (32.25, bridge.zmax),
        (bridge.xmax - 0.06, bridge.zmax),
        (34.20, 0.10),
    ]
    for ry in (bridge.ymin + 0.04, bridge.ymax - 0.04):
        for px, pz_base in bridge_post_pts:
            L4_ElementBreps.append(_rg_box(px - 0.015, px + 0.015, ry - 0.015, ry + 0.015, pz_base, pz_base + 1.05))
        for cidx, cable_dz in enumerate((0.35, 0.70, 1.05)):
            for seg_idx in range(len(bridge_post_pts) - 1):
                pa_x, pa_z = bridge_post_pts[seg_idx]
                pb_x, pb_z = bridge_post_pts[seg_idx + 1]
                cable_brep = _rg_cylinder_between((pa_x, ry, pa_z + cable_dz), (pb_x, ry, pb_z + cable_dz), 0.007 if cidx < 2 else 0.014)
                if cable_brep:
                    L4_ElementBreps.append(cable_brep)

    # 西侧南北直跑楼梯：顶平台 + 逐级踏步 + 两侧扶手（0.90 m）
    _stair_landing, _stair_flight = ground_model.build_west_stair_segments()
    _stair = ground_model.west_stair_design()
    for seg in [_stair_landing] + ground_model.build_west_stair_steps():
        L4_ElementBreps.append(_rg_box(seg.xmin, seg.xmax, seg.ymin, seg.ymax, seg.zmin, seg.zmax))
    _z_nose_bot = -(_stair["risers"] - 1) * _stair["riser_m"]
    for rx in (_stair_flight.xmin + 0.03, _stair_flight.xmax - 0.03):
        rail_brep = _rg_cylinder_between((rx, _stair_flight.ymin, 0.90), (rx, _stair_flight.ymax, _z_nose_bot + 0.90), 0.020)
        if rail_brep:
            L4_ElementBreps.append(rail_brep)
        for py, pz in ((_stair_flight.ymin, 0.0), (_stair_flight.ymax, _z_nose_bot)):
            post_brep = _rg_cylinder_between((rx, py, pz), (rx, py, pz + 0.90), 0.016)
            if post_brep:
                L4_ElementBreps.append(post_brep)

    # L6: 控制剖面参考线
    L6_SectionLines.append(rg.Line(rg.Point3d(12.3, -0.5, 0.0), rg.Point3d(12.3, 13.2, 0.0)))
    L6_SectionLines.append(rg.Line(rg.Point3d(-0.5, 8.55, 0.0), rg.Point3d(34.2, 8.55, 0.0)))
    L6_SectionLines.append(rg.Line(rg.Point3d(1.8, -0.5, 0.0), rg.Point3d(1.8, 13.2, 0.0)))

except ImportError:
    pass
