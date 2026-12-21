"""
detailed_3d_model.py - 同济大学 CAUP C楼南侧下沉广场「流觞曲水」V2 1:50 精细三维建模与双透视导出脚本

局部坐标系：原点 (0, 0, 0) 为设计范围西南角，对应 ABCD楼.dwg 世界坐标 (3059395, 1467738) mm，
总范围 33.60 x 12.70 m。独立运行且通过 getattr 安全兼容 liushang_core.SiteParameters。
"""

import math
import os
import sys
from typing import Dict, List, Optional, Sequence, Tuple

import rhino3dm
import water_detail
import channel_banks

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
    WEST_LIFT,
    WEST_STAIR_HANDRAIL,
    WEST_STAIR_TOP_LANDING_Y,
    WEST_STAIR_X,
)
from lectern_detail import lectern_parts_for_spec
from site_details import polygon_minus_rect, _poly_area  # noqa: F401  (pure helpers, shared with GH L4b)
from pavilion_detail import part_mesh, pavilion_detail_parts
from pump_room import MANHOLE_FRAME, MANHOLE_LID, PUMP_ROOM_BOXES, frame_parts
import bamboo_paving
import display_boards
import stone_bridge


R10_NAMED_VIEWS = (
    # R12：视图名沿用 R10_1_Zun（Web / 渲染接口兼容），内容为主展柜；一级台阶（眼高 +0.60）
    # 站在柱跨中线 x 11.70 上正对望北：构图左右对称，身后第 5、6 根柱透过柜体落在两端框内，浮柜队列在中景横过。
    ("R10_1_Zun", (11.70, 4.75, .60), (11.70, 8.40, -.70), 24.),
    ("R10_2_CurvedChannel", (6.35, .26, 1.60), (12.30, 1.82, -.06), 28.),
)


def _add_layer(model: rhino3dm.File3dm, name: str, red: int, green: int, blue: int) -> int:
    layer = rhino3dm.Layer()
    layer.Name = name
    layer.Color = (red, green, blue, 255)
    return model.Layers.Add(layer)


def _add_material(
    model: rhino3dm.File3dm,
    name: str,
    rgb: Tuple[int, int, int],
    transparency: float = 0.0,
    shine: float = 0.25,
    reflectivity: float = 0.0,
) -> int:
    mat = rhino3dm.Material()
    mat.Name = name
    mat.DiffuseColor = (rgb[0], rgb[1], rgb[2], 255)
    mat.Transparency = transparency
    mat.Shine = shine
    mat.Reflectivity = reflectivity
    return model.Materials.Add(mat)


# R5 图层整理：L4 下按要素分子图层。_make_attrs 在目标为 L4 父图层时按对象名前缀改投子图层，
# 各构建函数无需改动；表由 export_detailed_3dm 填入（父图层索引 + [(前缀, 子图层索引)]）。
_L4_ROUTE: Dict[str, object] = {"parent": None, "rules": []}
L4_SUBLAYERS = (
    ("L4_SW_Pavilions", (124, 58, 237), ("Pavilion_", "PumpRoom_Manhole")),
    ("L4_West_Stair", (13, 148, 136), ("西楼梯", "WestStair_", "Nosing_WestStair", "Tactile_WestStair")),
    ("L4_West_Lift", (31, 111, 139), ("WestLift_", "Tactile_WestLift")),
    ("L4_Lecterns", (135, 92, 54), ("Lectern_", "PoetryStele_")),
    ("L4_East_Stone_Bridge", (120, 113, 108), ("EastBridge_",)),
    # R8（TK-7Q4M-R8）
    ("L4_Bamboo_Paving", (176, 124, 64), ("Bamboo_",)),
    ("L4_Display_Boards", (190, 110, 40), ("DisplayBoard_",)),
)


def _route_layer(layer_idx: int, name: str) -> int:
    if _L4_ROUTE["parent"] is None or layer_idx != _L4_ROUTE["parent"]:
        return layer_idx
    for prefix, idx in _L4_ROUTE["rules"]:
        if name.startswith(prefix):
            return idx
    return layer_idx


def _make_attrs(
    layer_idx: int,
    name: str,
    mat_idx: Optional[int] = None,
    color_rgb: Optional[Tuple[int, int, int]] = None,
) -> rhino3dm.ObjectAttributes:
    attrs = rhino3dm.ObjectAttributes()
    attrs.LayerIndex = _route_layer(layer_idx, name)
    attrs.Name = name
    if mat_idx is not None:
        attrs.MaterialSource = rhino3dm.ObjectMaterialSource.MaterialFromObject
        attrs.MaterialIndex = mat_idx
    if color_rgb is not None:
        attrs.ColorSource = rhino3dm.ObjectColorSource.ColorFromObject
        attrs.ObjectColor = (color_rgb[0], color_rgb[1], color_rgb[2], 255)
    return attrs


def _make_box_brep(
    xmin: float,
    xmax: float,
    ymin: float,
    ymax: float,
    zmin: float,
    zmax: float,
) -> rhino3dm.Brep:
    low_x, high_x = (xmin, xmax) if xmin <= xmax else (xmax, xmin)
    low_y, high_y = (ymin, ymax) if ymin <= ymax else (ymax, ymin)
    low_z, high_z = (zmin, zmax) if zmin <= zmax else (zmax, zmin)
    bbox = rhino3dm.BoundingBox(
        rhino3dm.Point3d(low_x, low_y, low_z),
        rhino3dm.Point3d(high_x, high_y, high_z),
    )
    return rhino3dm.Brep.CreateFromBox(rhino3dm.Box(bbox))


def _make_polygon_brep(
    vertices_xy: Sequence[Tuple[float, float]],
    z_bottom: float,
    z_top: float,
) -> Optional[rhino3dm.Brep]:
    height = z_top - z_bottom
    if abs(height) < 1e-6 or len(vertices_xy) < 3:
        return None
    verts = list(vertices_xy)
    # R8: Extrusion.Create follows the loop orientation -- a clockwise loop would extrude downward
    if sum(verts[i - 1][0] * verts[i][1] - verts[i][0] * verts[i - 1][1] for i in range(len(verts))) < 0:
        verts.reverse()
    pts = [rhino3dm.Point3d(vx, vy, z_bottom) for vx, vy in verts]
    pts.append(pts[0])
    crv = rhino3dm.PolylineCurve(pts)
    ext = rhino3dm.Extrusion.Create(crv, height, True)
    if ext is None:
        return None
    return ext.ToBrep(True)


def _make_sloped_y_extrusion_brep(
    x_start: float,
    x_end: float,
    y_start: float,
    y_end: float,
    z_at_x_start: float,
    z_at_x_end: float,
    thickness: float,
) -> Optional[rhino3dm.Brep]:
    pts = [
        rhino3dm.Point3d(x_start, y_start, z_at_x_start),
        rhino3dm.Point3d(x_end, y_start, z_at_x_end),
        rhino3dm.Point3d(x_end, y_start, z_at_x_end - thickness),
        rhino3dm.Point3d(x_start, y_start, z_at_x_start - thickness),
        rhino3dm.Point3d(x_start, y_start, z_at_x_start),
    ]
    crv = rhino3dm.PolylineCurve(pts)
    ext = rhino3dm.Extrusion.Create(crv, y_end - y_start, True)
    if ext is None:
        return None
    return ext.ToBrep(True)


def _make_xz_prism_brep(
    profile_xz: Sequence[Tuple[float, float]],
    y0: float,
    y1: float,
) -> Optional[rhino3dm.Brep]:
    """R8：(x, z) 平面闭合轮廓沿 +y 从 y0 挤出到 y1（石桥拱券石 / 石栏 / 抱鼓石）。"""
    if len(profile_xz) < 3 or y1 - y0 < 1e-9:
        return None
    pts = [rhino3dm.Point3d(x, y0, z) for x, z in profile_xz]
    pts.append(pts[0])
    crv = rhino3dm.PolylineCurve(pts)
    ext = rhino3dm.Extrusion.Create(crv, y1 - y0, True)
    if ext is None:
        return None
    brep = ext.ToBrep(True)
    y_min = min(v.Location.Y for v in brep.Vertices)
    if abs(y_min - y0) > 1e-9:             # extrusion direction follows the loop orientation: move it onto y0..y1
        brep.Transform(rhino3dm.Transform.Translation(0.0, y0 - y_min, 0.0))
    return brep


def _make_cylinder_between(
    pt_start: Tuple[float, float, float],
    pt_end: Tuple[float, float, float],
    radius: float,
) -> Optional[rhino3dm.Brep]:
    dx = pt_end[0] - pt_start[0]
    dy = pt_end[1] - pt_start[1]
    dz = pt_end[2] - pt_start[2]
    length = math.sqrt(dx * dx + dy * dy + dz * dz)
    if length < 1e-6 or radius <= 0.0:
        return None

    circle = rhino3dm.Circle(rhino3dm.Point3d(0.0, 0.0, 0.0), radius)
    cyl = rhino3dm.Cylinder(circle, length)
    brep = rhino3dm.Brep.CreateFromCylinder(cyl, True, True)
    if brep is None:
        return None

    dir_vec = rhino3dm.Vector3d(dx / length, dy / length, dz / length)
    z_axis = rhino3dm.Vector3d(0.0, 0.0, 1.0)
    origin = rhino3dm.Point3d(0.0, 0.0, 0.0)
    if abs(dir_vec.X) < 1e-9 and abs(dir_vec.Y) < 1e-9 and dir_vec.Z < 0.0:
        rot_xf = rhino3dm.Transform.Rotation(math.pi, rhino3dm.Vector3d(1.0, 0.0, 0.0), origin)
        brep.Transform(rot_xf)
    elif abs(dir_vec.X) > 1e-9 or abs(dir_vec.Y) > 1e-9:
        rot_xf = rhino3dm.Transform.Rotation(z_axis, dir_vec, origin)
        brep.Transform(rot_xf)

    trans_xf = rhino3dm.Transform.Translation(pt_start[0], pt_start[1], pt_start[2])
    brep.Transform(trans_xf)
    return brep


def _make_semicircle_housing_brep(
    center_x: float,
    y_back: float,
    center_z: float,
    inner_r: float,
    outer_r: float,
    depth_y: float,
    face_west: bool,
    arc_steps: int = 18,
) -> Optional[rhino3dm.Brep]:
    """在 XZ 平面生成半圆转向链轮罩，沿 -Y 方向挤压 depth_y。"""
    pts: List[rhino3dm.Point3d] = []
    if face_west:
        angles = [0.5 * math.pi + math.pi * (step / arc_steps) for step in range(arc_steps + 1)]
    else:
        angles = [-0.5 * math.pi + math.pi * (step / arc_steps) for step in range(arc_steps + 1)]

    for ang in angles:
        pts.append(rhino3dm.Point3d(outer_r * math.cos(ang), outer_r * math.sin(ang), 0.0))
    for ang in reversed(angles):
        pts.append(rhino3dm.Point3d(inner_r * math.cos(ang), inner_r * math.sin(ang), 0.0))
    pts.append(pts[0])

    crv = rhino3dm.PolylineCurve(pts)
    ext = rhino3dm.Extrusion.Create(crv, depth_y, True)
    if ext is None:
        return None
    brep = ext.ToBrep(True)
    rot_xf = rhino3dm.Transform.Rotation(
        0.5 * math.pi,
        rhino3dm.Vector3d(1.0, 0.0, 0.0),
        rhino3dm.Point3d(0.0, 0.0, 0.0),
    )
    brep.Transform(rot_xf)
    trans_xf = rhino3dm.Transform.Translation(center_x, y_back, center_z)
    brep.Transform(trans_xf)
    return brep


def _add_part_mesh(model: rhino3dm.File3dm, part, attrs: rhino3dm.ObjectAttributes) -> None:
    """Closed quad-mesh part (pavilion_detail / lectern_detail) -> Mesh object (clash_check records these)."""
    model.Objects.AddMesh(part_mesh(part, rhino3dm), attrs)


def _add_brep_safe(
    model: rhino3dm.File3dm,
    brep: Optional[rhino3dm.Brep],
    attrs: rhino3dm.ObjectAttributes,
) -> None:
    if brep is not None and brep.IsValid:
        model.Objects.AddBrep(brep, attrs)


def _add_named_perspective_view(
    model: rhino3dm.File3dm,
    name: str,
    location: Tuple[float, float, float],
    target: Tuple[float, float, float],
    lens_mm: float = 28.0,
) -> None:
    loc = rhino3dm.Point3d(location[0], location[1], location[2])
    tgt = rhino3dm.Point3d(target[0], target[1], target[2])
    dx = tgt.X - loc.X
    dy = tgt.Y - loc.Y
    dz = tgt.Z - loc.Z
    dist = math.sqrt(dx * dx + dy * dy + dz * dz)
    dir_norm = rhino3dm.Vector3d(dx / dist, dy / dist, dz / dist)
    world_up = rhino3dm.Vector3d(0.0, 0.0, 1.0)
    dot_val = dir_norm.X * world_up.X + dir_norm.Y * world_up.Y + dir_norm.Z * world_up.Z
    cam_up = rhino3dm.Vector3d(
        world_up.X - dot_val * dir_norm.X,
        world_up.Y - dot_val * dir_norm.Y,
        world_up.Z - dot_val * dir_norm.Z,
    )

    vp = rhino3dm.ViewportInfo()
    vp.SetScreenPort((0, 0, 1920, 1080))
    vp.SetCameraLocation(loc)
    vp.SetCameraDirection(rhino3dm.Vector3d(dx, dy, dz))
    vp.SetCameraUp(cam_up)
    vp.TargetPoint = tgt
    vp.ChangeToPerspectiveProjection(dist, True, lens_mm)
    if name in (V4_VIEW[0], BRIDGE_RAIL_COMPARE_VIEW[0]):
        # SetScreenPort alone leaves a square frustum. Use Web's 24 mm
        # vertical gate at 16:9 while preserving Rhino's equivalent focal length.
        fr = vp.GetFrustum()
        half_h = fr["near"] * 12 / lens_mm
        half_w = half_h * 16 / 9
        if not vp.SetFrustum(-half_w, half_w, -half_h, half_h, fr["near"], fr["far"]):
            raise ValueError("Cannot set camera gate for " + name)
    vp.SetCameraLocation(loc)
    vp.SetCameraDirection(rhino3dm.Vector3d(dx, dy, dz))
    vp.SetCameraUp(cam_up)
    vp.TargetPoint = tgt

    view_info = rhino3dm.ViewInfo()
    view_info.Name = name
    view_info.Viewport = vp
    model.NamedViews.Add(view_info)
def _build_context_layer(
    model: rhino3dm.File3dm,
    layer_idx: int,
    params: SiteParameters,
    mats: Dict[str, int],
) -> None:
    """L0_Context_CAUP_C: C楼首层玻璃幕墙、檐廊顶板、14柱、东西台阶与(0,0,0)基准。"""
    y_col = params.colonnade_face_y
    y_wall = params.site_depth_y
    site_len = params.site_length_x

    col_xs = [min(site_len - 0.50, idx * params.column_spacing) for idx in range(params.colonnade_columns)]
    for idx, col_x in enumerate(col_xs):
        col_brep = _make_box_brep(col_x, col_x + .45, y_col, y_col + .45, .06, 3.60)
        _add_brep_safe(
            model,
            col_brep,
            _make_attrs(layer_idx, f"CAUP_C_Col_{idx + 1}", mats["concrete"], (202, 206, 210)),
        )
        collar_brep = _make_box_brep(col_x - 0.03, col_x + 0.48, y_col - 0.03, y_col + 0.48, 0.0, 0.06)
        _add_brep_safe(
            model,
            collar_brep,
            _make_attrs(layer_idx, f"CAUP_C_ColBase_{idx + 1}", mats["steel_dark"], (56, 62, 70)),
        )
        tie_beam = _make_box_brep(col_x + 0.05, col_x + 0.40, y_col, y_wall, 3.45, 3.60)
        _add_brep_safe(
            model,
            tie_beam,
            _make_attrs(layer_idx, f"CAUP_C_TieBeam_{idx + 1}", mats["concrete"], (190, 194, 198)),
        )

    roof_slab = _make_box_brep(-0.20, site_len + 0.20, y_col, 12.90, 3.60, 3.85)
    _add_brep_safe(
        model,
        roof_slab,
        _make_attrs(layer_idx, "CAUP_C_Colonnade_Roof_Slab", mats["concrete"], (208, 211, 215)),
    )
    fascia_beam = _make_box_brep(-0.20, site_len + 0.20, y_col, y_col + 0.35, 3.45, 3.60)
    _add_brep_safe(
        model,
        fascia_beam,
        _make_attrs(layer_idx, "CAUP_C_Colonnade_South_Beam", mats["concrete"], (190, 194, 198)),
    )

    mullion_xs = [min(site_len, idx * 1.30) for idx in range(int(round(site_len / 1.30)) + 1)]
    if mullion_xs[-1] < site_len - 1e-4:
        mullion_xs.append(site_len)
    for idx, mx in enumerate(mullion_xs):
        mullion = _make_box_brep(mx - 0.03, mx + 0.03, y_wall - 0.06, y_wall + 0.08, 0.0, 4.20)
        _add_brep_safe(
            model,
            mullion,
            _make_attrs(layer_idx, f"CAUP_C_Curtain_Mullion_{idx + 1}", mats["steel_dark"], (52, 58, 66)),
        )

    for tidx, (tz0, tz1) in enumerate([(0.0, 0.05), (2.38, 2.46), (3.28, 3.35), (4.13, 4.20)]):
        transom = _make_box_brep(0.0, site_len, y_wall - 0.05, y_wall + 0.07, tz0, tz1)
        _add_brep_safe(
            model,
            transom,
            _make_attrs(layer_idx, f"CAUP_C_Curtain_Transom_{tidx + 1}", mats["steel_dark"], (52, 58, 66)),
        )

    for bidx in range(len(mullion_xs) - 1):
        pane_x0 = mullion_xs[bidx] + 0.035
        pane_x1 = mullion_xs[bidx + 1] - 0.035
        if pane_x1 > pane_x0 + 0.05:
            glass = _make_box_brep(pane_x0, pane_x1, y_wall, y_wall + 0.02, 0.06, 4.12)
            _add_brep_safe(
                model,
                glass,
                _make_attrs(layer_idx, f"CAUP_C_Curtain_Glass_{bidx + 1}", mats["glass"], (185, 224, 238)),
            )

    east_step_count = 4
    east_step_dx = (37.20 - 33.60) / east_step_count
    for sidx in range(east_step_count):
        sx0 = 33.60 + sidx * east_step_dx
        sx1 = sx0 + east_step_dx
        sz1 = (sidx + 1) * 0.15
        step_brep = _make_box_brep(sx0, sx1, 11.30, 13.70, -0.30, sz1)
        _add_brep_safe(
            model,
            step_brep,
            _make_attrs(layer_idx, f"Context_East_Entry_Step_{sidx + 1}", mats["granite_light"], (175, 178, 182)),
        )

    west_step_count = 4
    west_step_dx = (-2.80 - (-6.20)) / west_step_count
    for sidx in range(west_step_count):
        sx1 = -2.80 - sidx * west_step_dx
        sx0 = sx1 - west_step_dx
        sz1 = (sidx + 1) * 0.15
        step_brep = _make_box_brep(sx0, sx1, 10.60, 13.40, -0.30, sz1)
        _add_brep_safe(
            model,
            step_brep,
            _make_attrs(layer_idx, f"Context_West_Entry_Step_{sidx + 1}", mats["granite_light"], (175, 178, 182)),
        )

    cross_x = rhino3dm.LineCurve(rhino3dm.Point3d(-1.5, 0.0, 0.02), rhino3dm.Point3d(1.5, 0.0, 0.02))
    cross_y = rhino3dm.LineCurve(rhino3dm.Point3d(0.0, -1.5, 0.02), rhino3dm.Point3d(0.0, 1.5, 0.02))
    model.Objects.AddCurve(
        cross_x,
        _make_attrs(layer_idx, "Origin_0_0_0_CrossX_DWG_3059395_1467738mm", color_rgb=(220, 38, 38)),
    )
    model.Objects.AddCurve(
        cross_y,
        _make_attrs(layer_idx, "Origin_0_0_0_CrossY_DWG_3059395_1467738mm", color_rgb=(220, 38, 38)),
    )
    boundary_pl = rhino3dm.Polyline(
        [
            rhino3dm.Point3d(0.0, 0.0, 0.01),
            rhino3dm.Point3d(site_len, 0.0, 0.01),
            rhino3dm.Point3d(site_len, y_wall, 0.01),
            rhino3dm.Point3d(0.0, y_wall, 0.01),
            rhino3dm.Point3d(0.0, 0.0, 0.01),
        ]
    )
    model.Objects.AddPolyline(
        boundary_pl,
        _make_attrs(layer_idx, "Site_Boundary_33.60x12.70m", color_rgb=(220, 38, 38)),
    )
    model.Objects.AddTextDot(
        "(0,0,0) = DWG (3059395, 1467738) mm",
        rhino3dm.Point3d(0.0, 0.0, 0.06),
        _make_attrs(layer_idx, "Origin_Annotation_DWG_3059395_1467738mm", color_rgb=(220, 38, 38)),
    )


def _build_terraces_and_trench_layer(
    model: rhino3dm.File3dm,
    layer_idx: int,
    params: SiteParameters,
    site: SiteGeometryBuilder,
    track: ShowcaseTrackModel,
    mats: Dict[str, int],
) -> None:
    """L1_Site_Terraces_and_Trench: 实心三级台地、明渠凹槽与压顶石埂、阶梯池底与北墙轨槽。"""
    trench_depth = getattr(params, "pool_trench_depth_m", 0.65)
    datum_bottom = params.pool_bottom_z - trench_depth - 0.15
    trench_floor = params.pool_bottom_z - trench_depth
    # R11：衬板顶收到常水位下 10 mm，水面以上不露不锈钢边。
    liner_top = params.pool_water_z - 0.01
    trench_y0 = track.trench_south_y
    mirror_x0 = getattr(params, "mirror_pool_xmin", params.pool_length_x)
    mirror_x1 = getattr(params, "mirror_pool_xmax", params.site_length_x)
    mirror_y0 = getattr(params, "mirror_pool_ymin", 9.65)
    mirror_y1 = getattr(params, "mirror_pool_ymax", params.colonnade_face_y)
    mirror_bed_z = getattr(params, "mirror_pool_bed_z", -0.12)

    step_elevs = {"E0": 0.0, "E1": 0.0, "E2": -params.total_drop_m / 3.0, "E3": -2.0 * params.total_drop_m / 3.0}
    for step_name, pts in site.get_step_polylines().items():
        elev = step_elevs.get(step_name, 0.0)
        pl = rhino3dm.Polyline([rhino3dm.Point3d(pt[0], pt[1], elev) for pt in pts])
        model.Objects.AddPolyline(
            pl,
            _make_attrs(layer_idx, f"Step_Polyline_{step_name}", color_rgb=(30, 41, 59)),
        )

    for zone in site.build_zones():
        if zone.key == "pool":
            south_slab = _make_box_brep(
                0.0,
                params.pool_length_x,
                params.pool_south_y,
                trench_y0,
                datum_bottom,
                params.pool_bottom_z,
            )
            _add_brep_safe(
                model,
                south_slab,
                _make_attrs(layer_idx, "Pool_Bottom_Shallow_-1.50m", mats["granite_light"], (164, 170, 178)),
            )

            trench_slab = _make_box_brep(
                0.0,
                params.pool_length_x,
                trench_y0,
                params.colonnade_face_y,
                datum_bottom,
                params.pool_bottom_z - trench_depth,
            )
            _add_brep_safe(
                model,
                trench_slab,
                _make_attrs(layer_idx, "Pool_North_Rail_Trench_%.2fm" % trench_floor, mats["stainless"], (185, 194, 202)),
            )

            liner_parts = [
                ("Trench_Liner_SouthStep", (0.0, params.pool_length_x, trench_y0, trench_y0 + 0.04, trench_floor, params.pool_bottom_z)),
                ("Trench_Liner_NorthWall", (0.0, params.pool_length_x, params.colonnade_face_y - 0.04, params.colonnade_face_y, trench_floor, liner_top)),
                ("Trench_Liner_WestWall", (0.0, 0.04, trench_y0, params.colonnade_face_y, trench_floor, liner_top)),
                ("Trench_Liner_EastWall", (params.pool_length_x - 0.04, params.pool_length_x, trench_y0, params.colonnade_face_y, trench_floor, liner_top)),
            ]
            for lbl, (x0, x1, y0, y1, z0, z1) in liner_parts:
                _add_brep_safe(
                    model,
                    _make_box_brep(x0, x1, y0, y1, z0, z1),
                    _make_attrs(layer_idx, lbl, mats["stainless"], (195, 202, 210)),
                )

        elif zone.key == "tier3_channel":
            for k, poly in enumerate(water_detail.zone_pieces(zone, params)):
                ch_brep = _make_polygon_brep(poly, -1.65, -params.channel_depth_h)
                _add_brep_safe(model, ch_brep, _make_attrs(
                    layer_idx, f"Tier3_Channel_Bed_{k+1}", mats["granite_light"], (160, 166, 174)))
            for name, box in water_detail.beds(params, site):
                _add_brep_safe(model, _make_box_brep(*box),
                               _make_attrs(layer_idx, name, mats["granite_light"], (160, 166, 174)))
            for name, mat, pts, z0, z1 in water_detail.bank_polygons(params):
                _add_brep_safe(model, _make_polygon_brep(pts, z0, z1),
                               _make_attrs(layer_idx, name, mats[mat],
                                           (82, 90, 98) if mat == "bluestone" else (26, 42, 43)))
            for suffix, (x0, x1, y0, y1, z0, z1) in water_detail.curbs(params):
                lbl = "Channel_Bluestone_Curb_" + suffix
                _add_brep_safe(
                    model,
                    _make_box_brep(x0, x1, y0, y1, z0, z1),
                    _make_attrs(layer_idx, lbl, mats["bluestone"], (82, 90, 98)),
                )

        elif zone.key == "sw_corner":
            # 西南角铺装回填（-0.30..0.00）在西侧直跑楼梯处让开：楼梯顶平台与梯段自成实体。
            sx0, sx1 = WEST_STAIR_X
            sly0 = WEST_STAIR_TOP_LANDING_Y[0]
            diag = 6.60  # 西南角三角斜边 x + y = 6.60
            a, b, c, d = MANHOLE_FRAME[:4]
            sw_panels = [
                ("SW_Terrace_South", ((0.0, 0.60), (6.00, 0.60), (diag-c, c), (0.0, c))),
                ("SW_Terrace_WestStrip", ((0.0, c), (a, c), (a, d), (0.0, d))),
                ("SW_Terrace_EastTri", ((b, c), (diag-c, c), (diag-sly0, sly0), (b, sly0))),
                ("SW_Terrace_EastTri_WestStrip", ((b, sly0), (sx0, sly0), (sx0, d), (b, d))),
                ("SW_Terrace_NorthTri", ((0.0, d), (sx0, d), (sx0, diag-sx0), (0.0, diag))),
            ]
            # R8：竹铺装区内石材铺装层下凹 50 mm 成托盘（托盘顶 = 板面 - 板厚 - 龙骨），区外整块不变
            cuts = {f.host: f for f in bamboo_paving.fields(params)}
            for lbl, poly in sw_panels:
                fld = cuts.get(lbl)
                pieces = [poly] if fld is None else polygon_minus_rect(poly, fld.rect)
                pieces = [v for pc in pieces for v in polygon_minus_rect(pc, (5.88, 6., .6, 2.6))]
                for k, pc in enumerate(pieces):
                    _add_brep_safe(
                        model,
                        _make_polygon_brep(pc, -0.30, 0.0),
                        _make_attrs(layer_idx, lbl + ("" if len(pieces) == 1 else f"_{k + 1}"),
                                    mats["granite_light"], (178, 182, 186)),
                    )
                if fld is not None:
                    x0, x1, y0, y1 = fld.rect
                    _add_brep_safe(
                        model,
                        _make_box_brep(x0, x1, y0, y1, -0.30, bamboo_paving.tray_z(fld)),
                        _make_attrs(layer_idx, lbl + "_BambooTray_" + fld.tag, mats["concrete"], (170, 172, 172)),
                    )
        else:
            z_bot = datum_bottom if zone.key == "colonnade" else -1.65
            # R6（Vera TK-V7R2-R1）：升降平台开启时，台地实体在井道处真正留空（多边形减矩形，分块挤出）
            pieces = [zone.vertices_xy]
            if params.west_lift_enabled and zone.category == "viewing":
                pieces = polygon_minus_rect(zone.vertices_xy, WEST_LIFT["x"] + WEST_LIFT["y"])
            pieces = water_detail.zone_pieces(zone, params, pieces)
            # R8：阅读台前竹铺装（对比项）在二级台地面下凹成托盘
            trays = [f for f in bamboo_paving.fields(params) if f.host == f"Zone_{zone.key}"]
            for fld in trays:
                pieces = [q for pc in pieces for q in polygon_minus_rect(pc, fld.rect)]
            for k, poly in enumerate(pieces):
                top_z = zone.elevation_z
                # 竹铺装对照中，托盘北侧的 150 mm 窄条完全在二级压顶下，留 40 mm 石材槽。
                if trays and zone.key == "tier2_view" and all(
                        4.45-1e-8 <= y <= 4.65 and x <= 27.40 for x, y in poly):
                    top_z = -.54
                _add_brep_safe(
                    model,
                    _make_polygon_brep(poly, z_bot, top_z),
                    _make_attrs(layer_idx, f"Zone_{zone.key}" + ("" if len(pieces) == 1 else f"_{k + 1}"),
                                mats["granite_light"], (178, 182, 186)),
                )
            for fld in trays:
                x0, x1, y0, y1 = fld.rect
                _add_brep_safe(
                    model,
                    _make_box_brep(x0, x1, y0, y1, z_bot, bamboo_paving.tray_z(fld)),
                    _make_attrs(layer_idx, f"Zone_{zone.key}_BambooTray_{fld.tag}", mats["concrete"], (170, 172, 172)),
                )

    step_nosings = [
        ("Tier2_Coping_South_West", (2.00, WEST_STAIR_X[0], 4.45, 4.65, -0.54, -0.49)),
        ("Tier2_Coping_South", (WEST_LIFT["x"][1] if params.west_lift_enabled else WEST_STAIR_X[1], 27.40, 4.45, 4.65, -0.54, -0.49)),
        ("Tier2_Coping_East", (27.25, 27.45, 4.65, 7.55, -0.54, -0.49)),
        ("Tier1_Coping_South", (0.00, 24.60, 6.45, 6.65, -1.04, -0.99)),
        ("Tier1_Coping_East", (24.45, 24.65, 6.65, 7.55, -1.04, -0.99)),
    ]
    for lbl, (x0, x1, y0, y1, z0, z1) in step_nosings:
        _add_brep_safe(
            model,
            _make_box_brep(x0, x1, y0, y1, z0, z1),
            _make_attrs(layer_idx, lbl, mats["bluestone"], (88, 96, 104)),
        )

    mirror_substructure = _make_box_brep(mirror_x0, mirror_x1, mirror_y0, mirror_y1, -1.65, mirror_bed_z)
    _add_brep_safe(
        model,
        mirror_substructure,
        _make_attrs(layer_idx, "NE_MirrorPool_Substructure", mats["concrete"], (192, 196, 200)),
    )


def _build_water_and_weirs_layers(
    model: rhino3dm.File3dm,
    layer_water: int,
    layer_hidden: int,
    params: SiteParameters,
    site: SiteGeometryBuilder,
    water: WaterLoopModel,
    track: ShowcaseTrackModel,
    mats: Dict[str, int],
) -> None:
    """L2_Water_and_Weirs 与 L2_Hidden_Pump_Pipe: 曲水明渠、跌水、主水池、东北静水镜池、精细堰体与暗管泵房。"""
    trench_depth = getattr(params, "pool_trench_depth_m", 0.65)
    trench_y0 = track.trench_south_y
    wps = water.get_waypoints()

    vis_pl = rhino3dm.Polyline([rhino3dm.Point3d(q.x, q.y, q.z) for q in water.plan_axis()])
    model.Objects.AddPolyline(
        vis_pl,
        _make_attrs(layer_water, "Water_Loop_Visible_P1_to_P5", color_rgb=(2, 132, 199)),
    )

    _add_brep_safe(model, _make_polygon_brep(*water_detail.south_water(params)),
                   _make_attrs(layer_water, "Water_Channel_South_Arm", mats["water_pool"], (35, 145, 200)))
    water_solids = water_detail.wet_boxes(params, site, track)
    for lbl, (x0, x1, y0, y1, z0, z1) in water_solids:
        _add_brep_safe(
            model,
            _make_box_brep(x0, x1, y0, y1, z0, z1),
            _make_attrs(layer_water, lbl, mats["water_pool"], (35, 145, 200)),
        )

    for idx, wx in enumerate(site.get_weir_x_positions()):
        wz = -idx * (params.total_drop_m / 3.0)
        hyd = water.evaluate_hydraulics()
        jet = hyd["nappes"][idx]
        crest = wz + hyd["banks"]["weir_crest_z"]
        for label, dims in water_detail.weir_supports(idx, wx, wz, crest):
            metal = label != "Body"
            _add_brep_safe(model, _make_box_brep(*dims),
                           _make_attrs(layer_water, f"Cascade_Weir_{label}_{idx+1}",
                                       mats["stainless" if metal else "bluestone"],
                                       (205, 212, 218) if metal else (76, 84, 92)))
        if params.tooth_plate_enabled:
            # 额定模型画收拢位。下游挑唇下方为 316L 模块，背板和齿分开。
            shaft_x = jet["lip_x"] + .068
            drive_y = 9.55 if idx == 2 else 9.57
            shaft_z = crest - .025
            tag = "ToothPlate_%d_" % (idx + 1)
            _add_brep_safe(model, _make_cylinder_between(
                (shaft_x, 7.56, shaft_z), (shaft_x, drive_y, shaft_z), .012),
                _make_attrs(layer_water, tag + "Axle", mats["stainless"], (182, 194, 200)))
            plate = _make_box_brep(shaft_x-.003, shaft_x+.003, 7.56, 9.54, shaft_z-.065, shaft_z-.012)
            _add_brep_safe(model, plate, _make_attrs(layer_water, tag+"Blade", mats["stainless"], (195, 202, 210)))
            for k in range(20):
                y = 7.60 + .10*k
                finger = _make_box_brep(shaft_x-.003, shaft_x+.003, y-.025, y+.025,
                                        shaft_z-channel_banks.FINGER_RADIUS_M, shaft_z-.065)
                _add_brep_safe(model, finger, _make_attrs(
                    layer_water, tag+"Finger_%02d" % (k+1), mats["stainless"], (195, 202, 210)))
            # 北端密封传动盒沿颊外缘上引至检修侧，轴端及执行器贴合。
            _add_brep_safe(model, _make_box_brep(shaft_x-.022, shaft_x+.010, drive_y, 9.65 if idx == 2 else 9.62,
                                                 shaft_z-.012, wz+.12),
                           _make_attrs(layer_water, tag+"Drive", mats["steel_dark"], (65, 77, 85)))
            _add_brep_safe(model, _make_box_brep(shaft_x-.08, shaft_x+.08, 9.565, 9.645,
                                                 wz+.12, wz+.20),
                           _make_attrs(layer_water, tag+"Actuator", mats["steel_dark"], (65, 77, 85)))
        for cheek_name, cy0, cy1 in [("SouthCheek", 7.43, 7.55), ("NorthCheek", 9.55, 9.65)]:
            # 东臂入首池需开通 2 m，原南颊墙横封了来水口。
            end_x = wx + params.step_width_east
            if idx == 0 and cheek_name == "SouthCheek":
                end_x = 33. - params.resolve_crowd_flow().effective_channel_width_b
            start_x = wx - .12
            if idx == 2 and cheek_name == "NorthCheek" and params.tooth_plate_enabled:
                # 北颊留 32 mm 贯通槽，传动盒在干侧垂直提取，底部仍封水。
                for side, dims in (("West", (start_x, shaft_x-.022, cy0, cy1, wz-.50, wz+.12)),
                                   ("Sill", (shaft_x-.022, shaft_x+.010, cy0, cy1, wz-.50, shaft_z-.012))):
                    _add_brep_safe(model, _make_box_brep(*dims),
                                   _make_attrs(layer_water, f"Cascade_Weir_3_NorthCheek_{side}",
                                               mats["bluestone"], (82, 90, 98)))
                start_x = shaft_x+.010
            cheek_brep = _make_box_brep(start_x, end_x, cy0, cy1, wz - .50, wz + .12)
            _add_brep_safe(
                model,
                cheek_brep,
                _make_attrs(layer_water, f"Cascade_Weir_{idx + 1}_{cheek_name}", mats["bluestone"], (82, 90, 98)),
            )
        # The free sheet begins at the lip; separate the flow depth from the weir head.
        nappe = _make_sloped_y_extrusion_brep(
            jet["foot_x"], jet["lip_x"], 7.55, 9.55,
            jet["tail_z"], jet["lip_top_z"], jet["thickness_m"],
        )
        _add_brep_safe(
            model,
            nappe,
            _make_attrs(layer_water, f"Cascade_Water_Nappe_{idx + 1}", mats["water_nappe"], (155, 220, 245)),
        )

    mirror_x0 = getattr(params, "mirror_pool_xmin", params.pool_length_x)
    mirror_x1 = getattr(params, "mirror_pool_xmax", params.site_length_x)
    mirror_y0 = getattr(params, "mirror_pool_ymin", 9.65)
    mirror_y1 = getattr(params, "mirror_pool_ymax", params.colonnade_face_y)
    mirror_w0 = getattr(params, "mirror_pool_water_zmin", -0.08)
    mirror_w1 = getattr(params, "mirror_pool_water_zmax", 0.00)

    obsidian_bed = _make_box_brep(mirror_x0, mirror_x1, mirror_y0, mirror_y1, mirror_w0 - 0.04, mirror_w0)
    _add_brep_safe(
        model,
        obsidian_bed,
        _make_attrs(layer_water, "NE_MirrorPool_Obsidian_Bed", mats["inkstone"], (32, 36, 40)),
    )
    mirror_rims = [
        ("NE_MirrorPool_Rim_South", (mirror_x0, mirror_x1, mirror_y0, mirror_y0 + 0.05, mirror_w0, mirror_w1 + 0.015)),
        ("NE_MirrorPool_Rim_North", (mirror_x0, mirror_x1, mirror_y1 - 0.05, mirror_y1, mirror_w0, mirror_w1 + 0.015)),
        ("NE_MirrorPool_Rim_East", (mirror_x1 - 0.05, mirror_x1, mirror_y0 + 0.05, mirror_y1 - 0.05, mirror_w0, mirror_w1 + 0.015)),
        ("NE_MirrorPool_Rim_WestSouth", (mirror_x0, mirror_x0 + 0.05, mirror_y0 + 0.05, 9.90, mirror_w0, mirror_w1 + 0.015)),
        ("NE_MirrorPool_Rim_WestNorth", (mirror_x0, mirror_x0 + 0.05, 10.40, mirror_y1 - 0.05, mirror_w0, mirror_w1 + 0.015)),
    ]
    for lbl, (x0, x1, y0, y1, z0, z1) in mirror_rims:
        _add_brep_safe(
            model,
            _make_box_brep(x0, x1, y0, y1, z0, z1),
            _make_attrs(layer_water, lbl, mats["inkstone"], (40, 44, 48)),
        )

    # R8：入口导览板石座立在镜池里，静水实体在石座外包矩形处让开
    wx0, wx1, wy0, wy1 = mirror_x0 + 0.05, mirror_x1 - 0.05, mirror_y0 + 0.05, mirror_y1 - 0.05
    water_pieces = [[(wx0, wy0), (wx1, wy0), (wx1, wy1), (wx0, wy1)]]
    for bd in display_boards.boards(params):
        fp = bd.footprint()
        r = (min(q[0] for q in fp), max(q[0] for q in fp), min(q[1] for q in fp), max(q[1] for q in fp))
        if r[0] < wx1 and r[1] > wx0 and r[2] < wy1 and r[3] > wy0 and bd.base < mirror_w1:
            water_pieces = [q for pc in water_pieces for q in polygon_minus_rect(pc, r)]
    for k, pc in enumerate(water_pieces):
        _add_brep_safe(
            model,
            _make_polygon_brep(pc, mirror_w0, mirror_w1),
            _make_attrs(layer_water, "NE_MirrorPool_StillWater" + ("" if len(water_pieces) == 1 else f"_{k + 1}"),
                        mats["water_mirror"], (18, 65, 92)),
        )
    overflow_lip = _make_box_brep(mirror_x0 - 0.10, mirror_x0 + 0.06, 9.90, 10.40, mirror_w0 + 0.03, mirror_w1 - 0.01)
    _add_brep_safe(
        model,
        overflow_lip,
        _make_attrs(layer_water, "NE_MirrorPool_Overflow_Lip", mats["stainless"], (200, 206, 212)),
    )

    ret_pts = water.get_hidden_return_polyline()
    ret_pl = rhino3dm.Polyline([rhino3dm.Point3d(pt.x, pt.y, pt.z) for pt in ret_pts])
    model.Objects.AddPolyline(
        ret_pl,
        _make_attrs(layer_hidden, "Water_Loop_Hidden_P5_to_P1", color_rgb=(148, 163, 184)),
    )
    for seg_idx in range(len(ret_pts) - 1):
        p_a = ret_pts[seg_idx]
        p_b = ret_pts[seg_idx + 1]
        # ⑤ 为水面控制点，实际吸入口沉入 150 mm，避免实心管端封盖与水面共面。
        inlet_drop = .15 if seg_idx == 0 else 0.
        pipe_brep = _make_cylinder_between((p_a.x, p_a.y, p_a.z-inlet_drop), (p_b.x, p_b.y, p_b.z), 0.125)
        _add_brep_safe(
            model,
            pipe_brep,
            _make_attrs(layer_hidden, f"Hidden_Return_DN250_Pipe_{seg_idx + 1}", mats["pipe_pvc"], (96, 118, 136)),
        )

    # Shared with pavilion_detail's footing keep-outs (pump_room.py).
    for lbl, (x0, x1, y0, y1, z0, z1) in PUMP_ROOM_BOXES:
        shaft = lbl.startswith("PumpRoom_Shaft_")
        _add_brep_safe(
            model,
            _make_box_brep(x0, x1, y0, y1, z0, z1),
            _make_attrs(layer_hidden, lbl, mats["stainless" if shaft else "concrete"],
                        (190, 196, 204) if shaft else (140, 148, 156)),
        )

    for pidx, py in enumerate([2.35, 3.25]):
        pump_unit = _make_cylinder_between((1.35, py, -2.10), (2.35, py, -2.10), 0.22)
        _add_brep_safe(
            model,
            pump_unit,
            _make_attrs(layer_hidden, f"PumpRoom_SubmersiblePump_{pidx + 1}", mats["steel_dark"], (56, 64, 72)),
        )

    stilling_parts = [
        ("ChannelHead_Stilling_Bed", (5.40, 6.60, 0.62, 2.58, -0.55, -0.45)),
        ("ChannelHead_Stilling_WestWall", (5.40, 5.55, 0.62, 2.58, -0.45, -0.16)),
        ("ChannelHead_Stilling_Baffle", (6.35, 6.40, 0.68, 2.52, -0.45, -0.06)),
    ]
    for lbl, (x0, x1, y0, y1, z0, z1) in stilling_parts:
        _add_brep_safe(
            model,
            _make_box_brep(x0, x1, y0, y1, z0, z1),
            _make_attrs(layer_hidden, lbl, mats["stainless"], (165, 174, 182)),
        )
    nozzle = _make_cylinder_between((5.92, 1.60, -0.48), (5.92, 1.60, -0.08), 0.11)
    _add_brep_safe(
        model,
        nozzle,
        _make_attrs(layer_hidden, "ChannelHead_Spring_Nozzle", mats["stainless"], (195, 202, 210)),
    )
def _build_kinetic_showcases_layer(
    model: rhino3dm.File3dm,
    layer_idx: int,
    params: SiteParameters,
    track: ShowcaseTrackModel,
    time_sec: float,
    mats: Dict[str, int],
) -> None:
    """L3_Kinetic_Showcases: 贴北墙水下双导轨槽钢、半圆链轮罩、铝框+双面超白玻+内展台+316L L 型支架。

    R11：导轨、链轮、转向罩与墙面滑车整圈比展柜环路低 bracket_drop_m，全部在常水位下；
    展柜由水下水平臂 + 穿水立臂托住（见 ShowcaseTrackModel.bracket_boxes）。
    """
    y_wall = track.wall_back_y  # 导轨背面止于衬板内皮
    half_l = 0.5 * track.straight_span_m
    turn_r = track.turn_radius_m
    xc = track.x_center
    zc = track.rail_z_center
    x_left = xc - half_l
    x_right = xc + half_l
    z_up = track.rail_z_up
    z_dn = track.rail_z_down
    rh = track.RAIL_HALF_H

    rail_pl = rhino3dm.Polyline([rhino3dm.Point3d(pt.x, pt.y, pt.z) for pt in track.get_track_polyline()])
    model.Objects.AddPolyline(
        rail_pl,
        _make_attrs(layer_idx, "Showcase_XZ_Track_Loop", color_rgb=(180, 83, 9)),
    )

    for rail_lbl, zr in [("Upper", z_up), ("Lower", z_dn)]:
        web = _make_box_brep(x_left, x_right, y_wall - 0.02, y_wall, zr - rh, zr + rh)
        flange_top = _make_box_brep(x_left, x_right, y_wall - 0.10, y_wall - 0.02, zr + rh - 0.02, zr + rh)
        flange_bot = _make_box_brep(x_left, x_right, y_wall - 0.10, y_wall - 0.02, zr - rh, zr - rh + 0.02)
        for part_lbl, part_brep in [("Web", web), ("TopFlange", flange_top), ("BotFlange", flange_bot)]:
            _add_brep_safe(
                model,
                part_brep,
                _make_attrs(layer_idx, f"GuideRail_{rail_lbl}_{part_lbl}", mats["steel_dark"], (64, 70, 78)),
            )

    for end_lbl, ex, face_west in [("West", x_left, True), ("East", x_right, False)]:
        housing = _make_semicircle_housing_brep(
            center_x=ex,
            y_back=y_wall,
            center_z=zc,
            inner_r=max(0.15, turn_r - track.HOUSING_INSET),
            outer_r=turn_r + track.HOUSING_PAD,
            depth_y=track.HOUSING_DEPTH_Y,
            face_west=face_west,
        )
        _add_brep_safe(
            model,
            housing,
            _make_attrs(layer_idx, f"Sprocket_Turnaround_Housing_{end_lbl}", mats["steel_dark"], (54, 60, 68)),
        )
        wheel = _make_cylinder_between((ex, y_wall - 0.10, zc), (ex, y_wall - 0.02, zc), turn_r * 0.85)
        _add_brep_safe(
            model,
            wheel,
            _make_attrs(layer_idx, f"Sprocket_Wheel_{end_lbl}", mats["stainless"], (185, 192, 200)),
        )

    # R12 主展柜（取代三足樽；入口名 zun_parts 仅为兼容，部件名为 MainShowcase_*）。
    from zun_display import zun_parts
    main_rgb = {"glass": (200, 232, 242), "inkstone": (34, 38, 42), "bluestone": (82, 90, 98),
                "steel_dark": (46, 52, 58), "granite_bridge": (176, 170, 160), "bronze_slip": (150, 112, 64),
                "led": (255, 214, 150)}
    for part in zun_parts(params):
        _add_part_mesh(model, part, _make_attrs(layer_idx, part.name, mats[part.kind],
                                               main_rgb.get(part.kind, (168, 143, 103))))

    frame_t = 0.025
    glass_t = 0.010

    for pose in track.get_all_poses(time_sec):
        sw, sd, sh = pose.size
        ctr = pose.center
        tag = f"Showcase_{pose.index + 1}_{pose.phase}"
        x0, x1 = ctr.x - 0.5 * sw, ctr.x + 0.5 * sw
        y0, y1 = ctr.y - 0.5 * sd, ctr.y + 0.5 * sd
        z0, z1 = ctr.z - 0.5 * sh, ctr.z + 0.5 * sh

        frame_boxes = [
            ("TopCap", (x0, x1, y0, y1, z1 - frame_t, z1)),
            ("BotBase", (x0, x1, y0, y1, z0, z0 + frame_t)),
            ("Post_SW", (x0, x0 + frame_t, y0, y0 + frame_t, z0 + frame_t, z1 - frame_t)),
            ("Post_SE", (x1 - frame_t, x1, y0, y0 + frame_t, z0 + frame_t, z1 - frame_t)),
            ("Post_NW", (x0, x0 + frame_t, y1 - frame_t, y1, z0 + frame_t, z1 - frame_t)),
            ("Post_NE", (x1 - frame_t, x1, y1 - frame_t, y1, z0 + frame_t, z1 - frame_t)),
        ]
        for flbl, (bx0, bx1, by0, by1, bz0, bz1) in frame_boxes:
            _add_brep_safe(
                model,
                _make_box_brep(bx0, bx1, by0, by1, bz0, bz1),
                _make_attrs(layer_idx, f"{tag}_Frame_{flbl}", mats["steel_dark"], (46, 52, 58)),
            )

        glass_boxes = [
            ("Glass_South", (x0 + frame_t, x1 - frame_t, y0 + 0.006, y0 + 0.006 + glass_t, z0 + frame_t, z1 - frame_t)),
            ("Glass_North", (x0 + frame_t, x1 - frame_t, y1 - 0.006 - glass_t, y1 - 0.006, z0 + frame_t, z1 - frame_t)),
            ("Glass_West", (x0 + 0.006, x0 + 0.006 + glass_t, y0 + frame_t, y1 - frame_t, z0 + frame_t, z1 - frame_t)),
            ("Glass_East", (x1 - 0.006 - glass_t, x1 - 0.006, y0 + frame_t, y1 - frame_t, z0 + frame_t, z1 - frame_t)),
        ]
        for glbl, (bx0, bx1, by0, by1, bz0, bz1) in glass_boxes:
            _add_brep_safe(
                model,
                _make_box_brep(bx0, bx1, by0, by1, bz0, bz1),
                _make_attrs(layer_idx, f"{tag}_{glbl}", mats["glass"], (200, 232, 242)),
            )

        plinth = _make_box_brep(x0 + 0.06, x1 - 0.06, y0 + 0.06, y1 - 0.06, z0 + frame_t, z0 + frame_t + 0.035)
        _add_brep_safe(
            model,
            plinth,
            _make_attrs(layer_idx, f"{tag}_InnerPlinth", mats["granite_light"], (220, 222, 224)),
        )
        variant = pose.index % 3
        mass_h_a = 0.09 + 0.025 * variant
        mass_h_b = 0.14 - 0.02 * variant
        base = z0 + frame_t + .035
        if pose.grade == "S":  # 立式双面缩图，细底脚
            mass_a = _make_box_brep(ctr.x-.20, ctr.x+.20, ctr.y-.008, ctr.y+.008, base+.012, base+.148)
            mass_b = _make_box_brep(ctr.x-.21, ctr.x+.21, ctr.y-.042, ctr.y+.042, base, base+.012)
        else:
            span = .39 if pose.grade == "L" else .24
            mass_a = _make_box_brep(ctr.x-span, ctr.x-.03, ctr.y-.09, ctr.y+.09, base, base+mass_h_a)
            mass_b = _make_box_brep(ctr.x+.02, ctr.x+span-.02, ctr.y-.07, ctr.y+.08, base, base+mass_h_b)
        _add_brep_safe(
            model,
            mass_a,
            _make_attrs(layer_idx, f"{tag}_ModelMass_A", mats["copper_model"], (206, 168, 112)),
        )
        _add_brep_safe(
            model,
            mass_b,
            _make_attrs(layer_idx, f"{tag}_ModelMass_B", mats["copper_model"], (192, 152, 98)),
        )

        # 316L L 型支架：水下水平臂（贴滑车南面）+ 立臂（贴水平臂顶面，止于底板下表面）。
        for part_lbl, box in track.bracket_boxes(pose).items():
            carriage = part_lbl == "WallCarriage"
            _add_brep_safe(
                model,
                _make_box_brep(*box),
                _make_attrs(layer_idx, f"{tag}_{part_lbl}", mats["steel_dark" if carriage else "stainless"],
                            (72, 78, 86) if carriage else (195, 202, 210)),
            )


_PAVILION_KIND_STYLE = {
    # kind -> (material key, display colour); geometry from pavilion_detail.py
    "shell": ("pavilion_shell", (214, 200, 178)),
    "skylight_kerb": ("stainless", (150, 156, 164)),
    "skylight_glass": ("glass", (200, 232, 242)),
    "gutter": ("steel_dark", (150, 156, 164)),
    "ring_beam": ("steel_dark", (48, 54, 62)),
    "rib": ("bamboo", (135, 92, 54)),
    "cap_plate": ("steel_dark", (72, 78, 86)),
    "bracket": ("steel_dark", (72, 78, 86)),
    "leader": ("stainless", (120, 150, 170)),
    "spout": ("stainless", (120, 150, 170)),
    "post": ("steel_dark", (48, 54, 62)),
    "base_plate": ("steel_dark", (110, 112, 116)),
    "footing": ("concrete", (170, 170, 165)),
}


def _build_single_pavilion(
    model: rhino3dm.File3dm,
    layer_idx: int,
    pav_idx: int,
    xmin: float,
    xmax: float,
    ymin: float,
    ymax: float,
    h_south: float,
    mats: Dict[str, int],
) -> None:
    """单座西南轻亭：双曲隆起屋盖 + 周边天沟/檐口 + 圈梁/曲面龙骨 + 柱头板托座 + 落水 + 柱脚基础。

    几何来自 pavilion_detail（与 GH 电池共用；柱位与柱顶高度沿用，亭簇冲突调整见
    pavilion_detail.CLUSTER_ADJUSTMENTS）。rhino3dm 无法离线生成有效的 mesh->Brep，
    故以闭合 Mesh 写入。
    """
    spec = (xmin, xmax, ymin, ymax, 0.0, h_south)
    for part in pavilion_detail_parts(spec):
        mat_key, rgb = _PAVILION_KIND_STYLE[part.kind]
        model.Objects.AddMesh(
            part_mesh(part, rhino3dm),
            _make_attrs(layer_idx, f"Pavilion_{pav_idx}_{part.name}", mats[mat_key], rgb),
        )


def _build_architectural_elements_layer(
    model: rhino3dm.File3dm,
    layer_idx: int,
    params: SiteParameters,
    ground: GroundElementsModel,
    mats: Dict[str, int],
) -> None:
    """L4_Architectural_Elements: 西南4轻亭(曲面屋盖深化)+暗井盖、竹简阅读台（S1；boards/S3 方案为矮碑诗牌）、东西向东石桥及护栏、西侧南北直跑楼梯及扶手。"""
    pav_specs = [
        (0.40, 2.40, 0.80, 2.60, 2.94),
        (2.50, 4.30, 0.80, 2.10, 2.66),
        (0.40, 1.80, 2.70, 4.30, 3.08),
        (2.20, 3.40, 2.20, 3.00, 2.58),
    ]
    pav_count = max(3, min(4, params.pavilion_count))
    for pidx, (px0, px1, py0, py1, ph_s) in enumerate(pav_specs[:pav_count]):
        _build_single_pavilion(model, layer_idx, pidx + 1, px0, px1, py0, py1, ph_s, mats)

    for name, box in frame_parts():
        _add_brep_safe(model, _make_box_brep(*box),
                       _make_attrs(layer_idx, name, mats["stainless"], (190, 196, 204)))
    w = MANHOLE_LID[1] - MANHOLE_LID[0]
    h = MANHOLE_LID[3] - MANHOLE_LID[2]
    _add_brep_safe(
        model,
        _make_box_brep(*MANHOLE_LID),
        _make_attrs(layer_idx, f"PumpRoom_Manhole_StoneInfillLid_{w:.2f}x{h:.2f}m", mats["bluestone"], (88, 94, 102)),
    )

    stele_len = getattr(params, "detailed_board_length_m", 1.60)
    stele_thick = getattr(params, "detailed_board_thickness_m", 0.08)
    stele_h = getattr(params, "detailed_board_height_m", 1.25)
    stele_z0 = -params.total_drop_m / 3.0
    stele_z1 = stele_z0 + stele_h
    y_south_inner = params.pool_south_y - 2.0 * params.step_width_south
    x_east_inner = params.pool_length_x + 2.0 * params.step_width_east

    stele_placements = []
    for idx in range(params.boards_south_count):
        ratio = (idx + 1) / (params.boards_south_count + 1)
        cx = 6.0 + ratio * (params.pool_length_x + params.step_width_east - 6.0)
        stele_placements.append((f"South_{idx + 1}", cx, y_south_inner + 0.24, "N"))
    for idx in range(params.boards_east_count):
        ratio = (idx + 1) / (params.boards_east_count + 1)
        cy = 2.6 + ratio * (6.6 - 2.6)
        stele_placements.append((f"East_{idx + 1}", x_east_inner - 0.24, cy, "W"))

    # R5：诗牌立板只在 boards / S3 方案中保留；竹简阅读台见下
    if params.lectern_scheme not in ("boards", "S3"):
        stele_placements = []
    for slbl, cx, cy, facing in stele_placements:
        if facing == "N":
            base_brep = _make_box_brep(cx - 0.5 * stele_len - 0.06, cx + 0.5 * stele_len + 0.06, cy - 0.11, cy + 0.11, stele_z0, stele_z0 + 0.12)
            slab_brep = _make_box_brep(cx - 0.5 * stele_len, cx + 0.5 * stele_len, cy - 0.5 * stele_thick, cy + 0.5 * stele_thick, stele_z0, stele_z1)
            plaque_brep = _make_box_brep(cx - 0.5 * stele_len + 0.11, cx + 0.5 * stele_len - 0.11, cy + 0.5 * stele_thick, cy + 0.5 * stele_thick + 0.012, stele_z0 + 0.22, stele_z1 - 0.10)
        else:
            base_brep = _make_box_brep(cx - 0.11, cx + 0.11, cy - 0.5 * stele_len - 0.06, cy + 0.5 * stele_len + 0.06, stele_z0, stele_z0 + 0.12)
            slab_brep = _make_box_brep(cx - 0.5 * stele_thick, cx + 0.5 * stele_thick, cy - 0.5 * stele_len, cy + 0.5 * stele_len, stele_z0, stele_z1)
            plaque_brep = _make_box_brep(cx - 0.5 * stele_thick - 0.012, cx - 0.5 * stele_thick, cy - 0.5 * stele_len + 0.11, cy + 0.5 * stele_len - 0.11, stele_z0 + 0.22, stele_z1 - 0.10)
        _add_brep_safe(model, base_brep, _make_attrs(layer_idx, f"PoetryStele_{slbl}_BaseSlot", mats["bluestone"], (72, 78, 84)))
        _add_brep_safe(model, slab_brep, _make_attrs(layer_idx, f"PoetryStele_{slbl}_InkStone", mats["inkstone"], (34, 38, 42)))
        _add_brep_safe(model, plaque_brep, _make_attrs(layer_idx, f"PoetryStele_{slbl}_EtchedAlu", mats["etched_alu"], (214, 218, 222)))

    # R8（TK-7Q4M-R8）：东桥改为中式石桥——石梁桥（对照）/ 浅石拱（默认）（params.east_bridge_style），
    # 石栏（望柱 / 华板 / 净瓶 / 寻杖）+ 垂带 + 抱鼓石；桥面纵断面沿用 core 的桥与踏步规格（stone_bridge.py）
    _add_prims(model, layer_idx, stone_bridge.bridge_parts(params), mats)

    # 西侧南北直跑楼梯（取代双跑坡道）：顶平台 + 逐级踏步 + 两侧扶手 + 顶平台东侧临空护栏
    landing, flight = ground.build_west_stair_segments()
    design = ground.west_stair_design()
    _add_brep_safe(
        model,
        _make_box_brep(landing.xmin, landing.xmax, landing.ymin, landing.ymax, landing.zmin, landing.zmax),
        _make_attrs(layer_idx, landing.label, mats["bluestone"], (96, 104, 112)),
    )
    for step in ground.build_west_stair_steps():
        _add_brep_safe(
            model,
            _make_box_brep(step.xmin, step.xmax, step.ymin, step.ymax, step.zmin, step.zmax),
            _make_attrs(layer_idx, step.label, mats["granite_light"], (178, 182, 186)),
        )
    H = WEST_STAIR_HANDRAIL
    rail_h, rail_r, post_r, inset = H["height_m"], H["radius_m"], H["post_radius_m"], H["inset_m"]
    y_top, y_bot = flight.ymin, flight.ymax
    z_top_nose, z_bot_nose = 0.0, -(design["risers"] - 1) * design["riser_m"]
    for side_lbl, rx in (("West", flight.xmin + inset), ("East", flight.xmax - inset)):
        rail_pts = [
            (rx, y_top - 0.30, z_top_nose + rail_h),
            (rx, y_top, z_top_nose + rail_h),
            (rx, y_bot, z_bot_nose + rail_h),
            (rx, y_bot + 0.30, flight.zmin + rail_h),
        ]
        for r_idx in range(len(rail_pts) - 1):
            _add_brep_safe(
                model,
                _make_cylinder_between(rail_pts[r_idx], rail_pts[r_idx + 1], rail_r),
                _make_attrs(layer_idx, f"WestStair_Handrail_{side_lbl}_{r_idx + 1}", mats["stainless"], (200, 206, 212)),
            )
        for p_idx, (py, pz) in enumerate(((y_top, z_top_nose), (0.5 * (y_top + y_bot), 0.5 * (z_top_nose + z_bot_nose)),
                                          (y_bot, z_bot_nose))):
            _add_brep_safe(
                model,
                _make_cylinder_between((rx, py, pz), (rx, py, pz + rail_h), post_r),
                _make_attrs(layer_idx, f"WestStair_Stanchion_{side_lbl}_{p_idx + 1}", mats["steel_dark"], (64, 70, 78)),
            )
    # 顶平台东缘下临二级观赏区 0.50 m：护栏
    gx = landing.xmax - inset
    guard_y1 = WEST_LIFT["y"][0] if params.west_lift_enabled else landing.ymax  # 升降平台井道封住其余东缘
    _add_brep_safe(
        model,
        _make_cylinder_between((gx, landing.ymin + inset, rail_h), (gx, guard_y1, rail_h), rail_r),
        _make_attrs(layer_idx, "WestStair_Landing_EastGuardRail", mats["stainless"], (200, 206, 212)),
    )
    for p_idx, py in enumerate((landing.ymin + 0.03, 0.5 * (landing.ymin + 0.03 + guard_y1))):
        _add_brep_safe(
            model,
            _make_cylinder_between((gx, py, 0.0), (gx, py, rail_h), post_r),
            _make_attrs(layer_idx, f"WestStair_Landing_EastStanchion_{p_idx + 1}", mats["steel_dark"], (64, 70, 78)),
        )

    # 竹简阅读台（R5，lectern_detail 按参考模型重建）
    lectern_style = {
        "lectern_frame": ("bamboo", (135, 92, 54)),
        "lectern_top": ("inkstone", (34, 38, 42)),
        "lectern_slip": ("bronze_slip", (150, 112, 64)),
    }
    for spec in ground.build_lecterns():
        for part in lectern_parts_for_spec(spec):
            mat_key, rgb = lectern_style[part.kind]
            _add_part_mesh(model, part, _make_attrs(layer_idx, part.name, mats[mat_key], rgb))

    # 西侧三站升降平台（R5）
    lift_style = {
        "lift_base": ("concrete", (150, 156, 162)),
        "lift_pit": ("concrete", (166, 172, 178)),
        "lift_platform": ("steel_dark", (72, 78, 86)),
        "lift_mast": ("steel_dark", (48, 54, 62)),
        "lift_glass": ("glass", (200, 232, 242)),
        "lift_door": ("stainless", (195, 202, 210)),
        "lift_sill": ("stainless", (170, 176, 184)),
    }
    for part in ground.build_west_lift_parts():
        mat_key, rgb = lift_style[part.kind]
        _add_brep_safe(
            model,
            _make_box_brep(part.xmin, part.xmax, part.ymin, part.ymax, part.zmin, part.zmax),
            _make_attrs(layer_idx, "WestLift_" + part.label, mats[mat_key], rgb),
        )

    # R8：局部竹铺装（板 + 龙骨；托盘在 L1 台地内）与两块竖向展板
    _add_prims(model, layer_idx, bamboo_paving.all_parts(params), mats)
    _add_prims(model, layer_idx, display_boards.all_parts(params), mats)


# R8 构件 kind -> (材质键, 显示色)
_PRIM_STYLE = {
    "bamboo_board": ("bamboo", (150, 104, 60)),
    "bamboo_clip": ("stainless", (105, 112, 118)),
    "board_fitting": ("stainless", (128, 140, 145)),
    "board_light": ("led", (255, 214, 150)),
    "bamboo_keel": ("alu_keel", (150, 154, 158)),
    "bridge_beam": ("granite_bridge", (176, 170, 160)),
    "bridge_voussoir": ("granite_bridge", (170, 164, 154)),
    "bridge_keystone": ("granite_bridge", (160, 154, 144)),
    "bridge_spandrel": ("granite_bridge", (182, 176, 166)),
    "bridge_abutment": ("bluestone", (96, 102, 108)),
    "bridge_cap": ("bluestone", (88, 94, 100)),
    "bridge_step": ("granite_bridge", (180, 174, 164)),
    "bridge_cheek": ("granite_bridge", (166, 160, 150)),
    "bridge_post": ("granite_bridge", (186, 180, 170)),
    "bridge_panel": ("granite_bridge", (180, 174, 164)),
    "bridge_rail": ("granite_bridge", (190, 184, 174)),
    "bridge_drum": ("granite_bridge", (176, 170, 160)),
    "board_plinth": ("bluestone", (82, 90, 98)),
    "board_frame": ("bamboo", (135, 92, 54)),
    "board_panel": ("board_back", (62, 66, 70)),
    "board_face": ("board_face", (236, 232, 222)),
}


def _prim_brep(prim):
    if prim.shape == "box":
        return _make_box_brep(*prim.args)
    if prim.shape == "poly":
        verts, z0, z1 = prim.args
        return _make_polygon_brep(verts, z0, z1)
    if prim.shape == "xz":
        prof, y0, y1 = prim.args
        return _make_xz_prism_brep(prof, y0, y1)
    if prim.shape == "cyl":
        return _make_cylinder_between(*prim.args)
    raise ValueError(prim.shape)


def _add_prims(model, layer_idx, prims, mats) -> None:
    for prim in prims:
        mat_key, rgb = _PRIM_STYLE[prim.kind]
        _add_brep_safe(model, _prim_brep(prim), _make_attrs(layer_idx, prim.name, mats[mat_key], rgb))


def _build_r5_details(model, l4_idx, light_idx, ground, mats) -> None:
    """R5 打磨：楼梯防滑条 + 提示盲道（L4 子图层）与夜景照明点位（L5_Night_Lighting）。"""
    from site_details import all_details

    keepouts = [MANHOLE_FRAME, MANHOLE_LID]
    style = {"nosing": ("nosing", (52, 56, 60)), "tactile": ("tactile", (232, 186, 40)), "light": ("led", (255, 214, 150))}
    for name, kind, (x0, x1, y0, y1, z0, z1) in all_details(ground, keepouts):
        mat_key, rgb = style[kind]
        _add_brep_safe(
            model,
            _make_box_brep(x0, x1, y0, y1, z0, z1),
            _make_attrs(light_idx if kind == "light" else l4_idx, name, mats[mat_key], rgb),
        )


# R8 人视图（3dm 命名视图与 render_r8_v6.py 的 Blender 相机共用）：(名称, 相机, 目标, 35 mm 等效焦距)
V4_VIEW = ("R8_4_Tier1_Cascade", (21.50, 5.75, 0.60), (26.00, 9.15, -0.90), 26.0)
BRIDGE_RAIL_COMPARE_VIEW = ("Compare_Bridge_Rail", (31.55, 6.75, 2.00), (24.80, 8.70, -0.95), 26.0)
R8_NAMED_VIEWS = (
    ("R8_1_Entry_GuideBoard", (31.15, 12.45, 1.60), (29.95, 10.00, 0.90), 22.0),
    ("R8_2_Pavilion1_BambooStone", (1.30, 3.85, 1.55), (1.40, 1.05, 0.30), 20.0),
    ("R8_3_Tier1_StoneBridge", (24.75, 4.75, 0.60), (31.00, 6.55, 0.25), 26.0),
    V4_VIEW,
    ("R8_5_ThemeBoard_Reader", (25.55, 4.95, 0.60), (24.60, 8.60, -0.85), 30.0),
    ("R8_6_Tier2_BridgeSide", (29.95, 2.95, 1.10), (31.90, 6.20, 0.10), 24.0),
    ("R8_7_Tier2_LecternS1", (15.60, 3.95, 1.10), (12.60, 3.40, -0.45), 28.0),
)

# V1–V8 与 Web 同序，阅读台近景和桥面站姿仅用于同机位比较。
PUBLIC_VIEWS = R8_NAMED_VIEWS[:6] + R10_NAMED_VIEWS
MODEL_VIEWS = R8_NAMED_VIEWS + R10_NAMED_VIEWS + (BRIDGE_RAIL_COMPARE_VIEW,)


def export_detailed_3dm(
    out_path: str = os.path.join(_HERE, "liushang_qushui_v2_detailed.3dm"),
    params: Optional[SiteParameters] = None,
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
        "L0_Context_CAUP_C": _add_layer(model, "L0_Context_CAUP_C", 148, 163, 184),
        "L1_Site_Terraces_and_Trench": _add_layer(model, "L1_Site_Terraces_and_Trench", 100, 116, 139),
        "L2_Water_and_Weirs": _add_layer(model, "L2_Water_and_Weirs", 2, 132, 199),
        "L2_Hidden_Pump_Pipe": _add_layer(model, "L2_Hidden_Pump_Pipe", 100, 116, 139),
        "L3_Kinetic_Showcases": _add_layer(model, "L3_Kinetic_Showcases", 217, 119, 6),
        "L4_Architectural_Elements": _add_layer(model, "L4_Architectural_Elements", 22, 163, 74),
        "L6_Control_Sections": _add_layer(model, "L6_Control_Sections", 225, 29, 72),
        "L5_Night_Lighting": _add_layer(model, "L5_Night_Lighting", 250, 204, 21),
    }
    # R5：L4 子图层与按名路由
    parent_id = model.Layers[layers["L4_Architectural_Elements"]].Id
    rules = []
    for sub_name, (r_, g_, b_), prefixes in L4_SUBLAYERS:
        sub = rhino3dm.Layer()
        sub.Name = sub_name
        sub.Color = (r_, g_, b_, 255)
        sub.ParentLayerId = parent_id
        layers[sub_name] = model.Layers.Add(sub)
        rules += [(pre, layers[sub_name]) for pre in prefixes]
    _L4_ROUTE["parent"] = layers["L4_Architectural_Elements"]
    _L4_ROUTE["rules"] = rules

    mats = {
        "concrete": _add_material(model, "Architectural_Concrete", (202, 206, 210), 0.0, 0.15),
        "granite_light": _add_material(model, "Granite_LightGray", (178, 182, 186), 0.0, 0.22),
        "bluestone": _add_material(model, "Bluestone_Coping", (82, 90, 98), 0.0, 0.25),
        "inkstone": _add_material(model, "InkStone_Obsidian", (34, 38, 42), 0.0, 0.45, 0.18),
        "water_pool": _add_material(model, "Water_Clear_Pool", (35, 145, 200), 0.55, 0.85, 0.35),
        "water_mirror": _add_material(model, "Water_Still_Mirror", (18, 65, 92), 0.38, 0.95, 0.55),
        "water_nappe": _add_material(model, "Water_Cascade_Nappe", (155, 220, 245), 0.42, 0.70, 0.20),
        "steel_dark": _add_material(model, "Dark_Anodized_Steel", (48, 54, 62), 0.0, 0.55, 0.20),
        "stainless": _add_material(model, "Brushed_Stainless_316L", (195, 202, 210), 0.0, 0.80, 0.45),
        "glass": _add_material(model, "UltraClear_Glass", (200, 232, 242), 0.78, 0.92, 0.25),
        "bamboo": _add_material(model, "Carbonized_Bamboo_Wood", (135, 92, 54), 0.0, 0.20),
        "copper_model": _add_material(model, "Showcase_Model_Massing", (206, 168, 112), 0.0, 0.35),
        "etched_alu": _add_material(model, "Etched_Aluminum_Plaque", (218, 222, 226), 0.0, 0.65, 0.30),
        "pipe_pvc": _add_material(model, "Return_Pipe_DN250", (96, 118, 136), 0.0, 0.30),
        "pavilion_shell": _add_material(model, "Pavilion_Shell_GRC_Warm", (214, 200, 178), 0.0, 0.20),
        "bamboo_slip": _add_material(model, "Bamboo_Slip_Light", (214, 190, 140), 0.0, 0.25),
        # R6 阅读台定稿：铸铜竹简（阳刻、耐候、可触读）、黑色哑光花岗岩台面、户外重组竹围板
        "bronze_slip": _add_material(model, "Cast_Bronze_Slip_Patina", (150, 112, 64), 0.0, 0.55, 0.15),
        "nosing": _add_material(model, "AntiSlip_Nosing_Dark", (52, 56, 60), 0.0, 0.10),
        "tactile": _add_material(model, "Tactile_Paving_Yellow", (232, 186, 40), 0.0, 0.15),
        "led": _add_material(model, "LED_Warm_3000K", (255, 214, 150), 0.10, 0.90, 0.10),
        # R8
        "alu_keel": _add_material(model, "Aluminium_Deck_Keel", (150, 154, 158), 0.0, 0.45),
        "granite_bridge": _add_material(model, "Granite_Jinshan_Warm", (176, 170, 160), 0.0, 0.20),
        "board_back": _add_material(model, "Enamel_Panel_Back_Graphite", (62, 66, 70), 0.0, 0.35),
        "board_face": _add_material(model, "Enamel_Graphic_Face", (236, 232, 222), 0.0, 0.30),
    }

    _build_context_layer(model, layers["L0_Context_CAUP_C"], params, mats)
    _build_terraces_and_trench_layer(model, layers["L1_Site_Terraces_and_Trench"], params, site, track, mats)
    _build_water_and_weirs_layers(
        model,
        layers["L2_Water_and_Weirs"],
        layers["L2_Hidden_Pump_Pipe"],
        params,
        site,
        water,
        track,
        mats,
    )
    _build_kinetic_showcases_layer(model, layers["L3_Kinetic_Showcases"], params, track, time_sec, mats)
    try:
        _build_architectural_elements_layer(model, layers["L4_Architectural_Elements"], params, ground, mats)
        _build_r5_details(model, layers["L4_Architectural_Elements"], layers["L5_Night_Lighting"], ground, mats)
    finally:
        _L4_ROUTE["parent"], _L4_ROUTE["rules"] = None, []

    section_lines = [
        ("Section_AA_NorthSouth_X12.3", (12.30, -0.50, 0.0), (12.30, 13.20, 0.0)),
        ("Section_BB_EastWest_Y8.55", (-0.50, 8.55, 0.0), (34.20, 8.55, 0.0)),
        ("Section_CC_SW_Pavilion_Pump_X1.80", (1.80, -0.50, 0.0), (1.80, 13.20, 0.0)),
    ]
    for slbl, pt_a, pt_b in section_lines:
        crv = rhino3dm.LineCurve(rhino3dm.Point3d(*pt_a), rhino3dm.Point3d(*pt_b))
        model.Objects.AddCurve(
            crv,
            _make_attrs(layers["L6_Control_Sections"], slbl, color_rgb=(225, 29, 72)),
        )

    _add_named_perspective_view(
        model,
        name="Perspective_1_EastBridge_Cascade",
        location=(31.6, 6.7, 2.00),
        target=(22.0, 8.6, -1.00),
        lens_mm=26.0,
    )
    _add_named_perspective_view(
        model,
        name="Perspective_2_Tier1_FloatingShowcases",
        location=(10.5, 5.8, 0.60),
        target=(18.0, 9.2, -0.50),
        lens_mm=28.0,
    )

    for vname, loc, tgt, lens in MODEL_VIEWS:
        _add_named_perspective_view(model, name=vname, location=loc, target=tgt, lens_mm=lens)

    model.Write(out_path, 8)
    return out_path


def verify_3dm_model(file_path: str) -> Dict[str, object]:
    model = rhino3dm.File3dm.Read(file_path)
    invalid_objects: List[str] = []
    for idx in range(len(model.Objects)):
        obj = model.Objects[idx]
        geom = obj.Geometry
        if not geom.IsValid:
            invalid_objects.append(f"{idx}:{obj.Attributes.Name}")
    view_names = [model.NamedViews[idx].Name for idx in range(len(model.NamedViews))]
    return {
        "file_path": file_path,
        "layer_count": len(model.Layers),
        "layer_names": [model.Layers[idx].Name for idx in range(len(model.Layers))],
        "object_count": len(model.Objects),
        "valid_object_count": len(model.Objects) - len(invalid_objects),
        "invalid_objects": invalid_objects,
        "named_view_count": len(model.NamedViews),
        "named_view_names": view_names,
    }


if __name__ == "__main__":
    exported = export_detailed_3dm()
    report = verify_3dm_model(exported)
    print(f"[Done] Exported: {report['file_path']}")
    print(f"Layers ({report['layer_count']}): {report['layer_names']}")
    print(f"Objects: {report['valid_object_count']}/{report['object_count']} valid (invalid={len(report['invalid_objects'])})")
    print(f"NamedViews ({report['named_view_count']}): {report['named_view_names']}")
    if report["invalid_objects"]:
        print("Invalid items:", report["invalid_objects"][:10])
