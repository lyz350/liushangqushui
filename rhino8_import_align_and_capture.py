# -*- coding: utf-8 -*-
r"""
rhino8_import_align_and_capture.py - Rhino 8 内置 Python 一键对位 DWG 底图、赋材质与双透视出图脚本

运行方式（在 D:\Rhino 8\System\Rhino.exe 中）：
1. 打开 Rhino 8，在命令行输入 `_RunPythonScript`；
2. 选择本文件 `Z:\workspace\命题二任务书、模型及图纸\v2_liushang_qushui\rhino8_import_align_and_capture.py`；
3. 脚本会自动：
   - 向米制文档并入精细模型，保留当前文档内容；重复运行时复用已载入的模型；
   - 导入原始 `ABCD楼.dwg`，将其从世界坐标 (3059395, 1467738) mm 平移至原点并按 0.001 缩放到米制；
   - 按「墨石澄水·竹木轻亭」审美体系为各图层绑定建筑渲染材质（芝麻黑烧面花岗岩、澄澈水体、超白玻璃、炭化竹木、拉丝不锈钢）；
   - 自动切换两个代表性人视透视相机并导出高清透视底图。
"""

from __future__ import print_function, unicode_literals

import os
import hashlib
import json

_HERE = os.path.dirname(os.path.abspath(__file__))
_DETAILED_3DM = os.path.join(_HERE, "liushang_qushui_v2_detailed.3dm")
_FALLBACK_3DM = os.path.join(_HERE, "liushang_qushui_v2.3dm")
_DWG_PATH = os.path.abspath(os.path.join(_HERE, "..", "命题二任务书、模型及图纸", "ABCD楼.dwg"))

DWG_ORIGIN_MM = (3059395.0, 1467738.0, 0.0)
MM_TO_M_SCALE = 0.001

LAYER_MATERIAL_PALETTE = {
    "L0_Context_CAUP_C": ("CAUP_Concrete_Colonnade", (214, 217, 222), 0.15, 0.0),
    "L1_Site_Terraces_and_Trench": ("Dark_Sesame_Granite", (72, 78, 86), 0.25, 0.0),
    "L1_Site_Zones": ("Dark_Sesame_Granite", (72, 78, 86), 0.25, 0.0),
    "L2_Water_and_Weirs": ("Courtyard_Clear_Water", (38, 128, 178), 0.85, 0.38),
    "L2_Visible_Water_Loop": ("Courtyard_Clear_Water", (38, 128, 178), 0.85, 0.38),
    "L2_Cascade_Weirs": ("Brushed_316L_Stainless", (176, 184, 192), 0.78, 0.0),
    "L3_Kinetic_Showcases": ("UltraClear_Showcase_Glass", (226, 240, 248), 0.92, 0.65),
    "L3_Showcases_Upper": ("UltraClear_Showcase_Glass", (226, 240, 248), 0.92, 0.65),
    "L4_Architectural_Elements": ("Carbonized_Bamboo_Timber", (138, 98, 64), 0.32, 0.0),
    "L4_SW_Pavilions": ("Carbonized_Bamboo_Timber", (138, 98, 64), 0.32, 0.0),
    "L4_Poetry_Boards": ("Etched_Ink_Stone_Stele", (45, 52, 58), 0.35, 0.0),
    "L4_East_Stone_Bridge": ("BushHammered_Granite_Bridge", (156, 152, 146), 0.20, 0.0),
    "L4_West_Stair": ("AntiSlip_Granite_Stair", (128, 134, 138), 0.20, 0.0),
    "L4_West_Lift": ("Laminated_Glass_Lift_Enclosure", (200, 232, 242), 0.70, 0.30),
    "L4_Lecterns": ("Carbonized_Bamboo_Timber", (138, 98, 64), 0.32, 0.0),
    "L5_Night_Lighting": ("LED_Warm_3000K", (255, 214, 150), 0.90, 0.10),
}


def _document_objects(document, rhino):
    """Include hidden reference layers when importing or detecting prior runs."""
    settings = rhino.DocObjects.ObjectEnumeratorSettings()
    settings.NormalObjects = True
    settings.LockedObjects = True
    settings.HiddenObjects = True
    settings.IdefObjects = False
    settings.DeletedObjects = False
    return document.Objects.GetObjectList(settings)


def _read_unscaled(document, file_path, rhino):
    """Import metre-based 3DM geometry into the explicitly supplied document."""
    before_ids = set(obj.Id for obj in _document_objects(document, rhino))
    if not document.Import(file_path):
        raise RuntimeError("Rhino could not import model: {0}".format(file_path))
    imported = [obj for obj in _document_objects(document, rhino) if obj.Id not in before_ids]
    if not imported:
        raise RuntimeError("Import produced no objects: {0}".format(file_path))
    return imported


def _ensure_scene(document, rhino):
    scene_layers = set()
    for name in ("L3_Kinetic_Showcases", "L3_Showcase_Rail"):
        layer = document.Layers.FindName(name)
        if layer is not None:
            scene_layers.add(layer.Index)
    if any(obj.Attributes.LayerIndex in scene_layers for obj in _document_objects(document, rhino)):
        return
    target = _DETAILED_3DM if os.path.exists(_DETAILED_3DM) else _FALLBACK_3DM
    if not os.path.exists(target):
        raise RuntimeError("Model file missing: {0}".format(target))
    _read_unscaled(document, target, rhino)


def _prepare_aligned_dwg(file_path, rhino, drawing):
    from System import Guid

    marker = "liushang_dwg_aligned"
    signature = json.dumps({
        "schema": 2,
        "source": os.path.normcase(os.path.abspath(file_path)),
        "size": os.path.getsize(file_path),
        "modified": os.path.getmtime(file_path),
        "origin_mm": DWG_ORIGIN_MM,
        "scale": MM_TO_M_SCALE,
    }, sort_keys=True)
    fingerprint = hashlib.sha256(signature.encode("utf-8")).hexdigest()[:16]
    cache_directory = os.path.join(_HERE, "_dwg_cache")
    if not os.path.isdir(cache_directory):
        os.makedirs(cache_directory)
    cache_path = os.path.join(cache_directory, "ABCD_aligned_{0}.3dm".format(fingerprint))
    if os.path.isfile(cache_path):
        return cache_path
    source = rhino.RhinoDoc.CreateHeadless(None)
    if source is None:
        raise RuntimeError("Could not create the millimetre DWG import document.")
    try:
        source.AdjustModelUnitSystem(rhino.UnitSystem.Millimeters, False)
        options = rhino.FileIO.FileDwgReadOptions()
        options.ModelUnits = rhino.UnitSystem.Millimeters
        options.LayoutUnits = rhino.UnitSystem.Millimeters
        if not rhino.FileIO.FileDwg.Read(file_path, source, options):
            raise RuntimeError("Rhino DWG plug-in could not read: {0}".format(file_path))
        imported = list(_document_objects(source, rhino))
        if not imported:
            raise RuntimeError("DWG import produced no objects: {0}".format(file_path))
        layer = rhino.DocObjects.Layer()
        layer.Name = "L0_DWG_Aligned_ABCD"
        layer.Color = drawing.Color.FromArgb(140, 150, 160)
        layer_index = source.Layers.Add(layer)
        if layer_index < 0:
            raise RuntimeError("Could not create the aligned DWG layer.")
        geometry = rhino.Geometry
        move = geometry.Transform.Translation(
            -DWG_ORIGIN_MM[0], -DWG_ORIGIN_MM[1], -DWG_ORIGIN_MM[2]
        )
        scale = geometry.Transform.Scale(geometry.Point3d.Origin, MM_TO_M_SCALE)
        transform = scale * move
        for obj in imported:
            attributes = obj.Attributes.Duplicate()
            attributes.LayerIndex = layer_index
            attributes.SetUserString(marker, "1")
            transformed_id = source.Objects.Transform(obj.Id, transform, True)
            if transformed_id == Guid.Empty:
                raise RuntimeError("DWG object transform failed.")
            if not source.Objects.ModifyAttributes(transformed_id, attributes, True):
                raise RuntimeError("Could not set attributes on a transformed DWG object.")
        source.AdjustModelUnitSystem(rhino.UnitSystem.Meters, False)
        source.ModelAbsoluteTolerance = 0.001
        layer = source.Layers[layer_index]
        layer.EnsurePrivateCopy()
        layer.IsVisible = False
        if not source.Layers.Modify(layer, layer_index, True):
            raise RuntimeError("Could not hide the aligned DWG reference layer.")
        if not source.SaveAs(cache_path):
            raise RuntimeError("Could not save aligned DWG reference: {0}".format(cache_path))
    finally:
        source.Dispose()
    return cache_path


def _align_dwg(document, rhino, drawing):
    marker = "liushang_dwg_aligned"
    if any(obj.Attributes.GetUserString(marker) == "1" for obj in _document_objects(document, rhino)):
        return
    if not os.path.exists(_DWG_PATH):
        raise RuntimeError("DWG file missing: {0}".format(_DWG_PATH))
    cache_path = _prepare_aligned_dwg(_DWG_PATH, rhino, drawing)
    _read_unscaled(document, cache_path, rhino)
    layer = document.Layers.FindName("L0_DWG_Aligned_ABCD")
    if layer is None:
        raise RuntimeError("The imported DWG reference layer is missing.")
    layer_index = layer.Index
    layer.EnsurePrivateCopy()
    layer.IsVisible = False
    if not document.Layers.Modify(layer, layer_index, True):
        raise RuntimeError("Could not hide the imported DWG reference layer.")


def _apply_layer_materials(document, rhino, drawing):
    """Set layer defaults; keep the detailed model's object-level materials."""
    for layer_name, specification in LAYER_MATERIAL_PALETTE.items():
        mat_name, rgb, shine, transparency = specification
        layer = document.Layers.FindName(layer_name)
        if layer is None:
            continue
        mat_index = next(
            (index for index in range(document.Materials.Count)
             if document.Materials[index].Name == mat_name), None
        )
        mat = rhino.DocObjects.Material()
        mat.Name = mat_name
        mat.DiffuseColor = drawing.Color.FromArgb(*rgb)
        mat.Shine = shine * rhino.DocObjects.Material.MaxShine
        mat.Transparency = transparency
        if mat_index is None:
            mat_index = document.Materials.Add(mat)
        if mat_index < 0:
            raise RuntimeError("Could not add material: {0}".format(mat_name))
        layer_index = layer.Index
        layer.EnsurePrivateCopy()
        layer.RenderMaterialIndex = mat_index
        if not document.Layers.Modify(layer, layer_index, True):
            raise RuntimeError("Could not commit layer material: {0}".format(layer_name))


def _capture_views(document, rhino, drawing):
    geometry = rhino.Geometry
    persp_specs = [
        (
            "render_view1_east_bridge_cascade.png",
            geometry.Point3d(31.6, 6.7, 2.00),
            geometry.Point3d(22.0, 8.6, -1.00),
        ),
        (
            "render_view2_tier1_floating_showcases.png",
            geometry.Point3d(10.5, 5.8, 0.60),
            geometry.Point3d(18.0, 9.2, -0.50),
        ),
    ]
    view = document.Views.ActiveView
    if view is None:
        raise RuntimeError("An active Rhino viewport is required for capture.")
    viewport = view.ActiveViewport
    rendered = rhino.Display.DisplayModeDescription.FindByName("Rendered")
    if rendered is not None:
        viewport.DisplayMode = rendered
    saved = []
    for filename, camera_location, camera_target in persp_specs:
        viewport.ChangeToPerspectiveProjection(True, 28.0)
        viewport.SetCameraLocations(camera_target, camera_location)
        view.Redraw()
        bitmap = view.CaptureToBitmap(drawing.Size(1920, 1080))
        if bitmap is None:
            raise RuntimeError("Viewport capture failed: {0}".format(filename))
        try:
            output_path = os.path.join(_HERE, filename)
            bitmap.Save(output_path, drawing.Imaging.ImageFormat.Png)
            saved.append(output_path)
        finally:
            bitmap.Dispose()
    return saved


def run_in_rhino():
    import Rhino
    import scriptcontext as sc
    import System.Drawing as drawing

    document = sc.doc
    if document.ModelUnitSystem != Rhino.UnitSystem.Meters:
        if any(True for obj in _document_objects(document, Rhino)):
            raise RuntimeError("Open liushang_qushui_v2_detailed.3dm (metres) and run again.")
        document.AdjustModelUnitSystem(Rhino.UnitSystem.Meters, False)
    _ensure_scene(document, Rhino)
    _align_dwg(document, Rhino, drawing)
    _apply_layer_materials(document, Rhino, drawing)
    captures = _capture_views(document, Rhino, drawing)
    document.Views.Redraw()
    print("[Done] DWG aligned; layer materials applied; captured {0} views.".format(len(captures)))
    for output_path in captures:
        print(output_path)
    return captures


if __name__ == "__main__":
    try:
        import Rhino
    except ImportError:
        print(
            "此脚本供 Rhino 8 (`D:\\Rhino 8\\System\\Rhino.exe`) 内置 `_RunPythonScript` 执行。\n"
            "目标模型: {0}\n对位 DWG: {1} -> 平移 {2} mm + 缩放 {3}".format(
                _DETAILED_3DM, _DWG_PATH,
                tuple(-coordinate for coordinate in DWG_ORIGIN_MM), MM_TO_M_SCALE
            )
        )
    else:
        run_in_rhino()
