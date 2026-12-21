# -*- coding: utf-8 -*-
"""TK-7Q4M-R10: export the R10 detailed site model to web_threejs/public/scene_data.json.

Read-only use of the repository modules.  Geometry comes from re-running
``detailed_3d_model.export_detailed_3dm`` with recording factories (the same
technique as ``clash_check.detailed_site_solids``), so every brep / mesh that
goes into ``liushang_qushui_v2_detailed.3dm`` is captured with its layer,
material and object colour -- nothing is re-modelled here.

Coordinates stay in the Rhino frame (metres, X east 0..33.60, Y north 0..12.70,
Z up).  The Three.js scene uses Z-up too (camera.up = (0, 0, 1)), so there is
no axis swap anywhere and nothing can be mirrored.

Run from anywhere:  python web_threejs/scripts/export_scene.py
"""

from __future__ import annotations

import dataclasses
import inspect
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from collections import OrderedDict

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.dirname(HERE)
REPO = os.path.dirname(WEB)
if REPO not in sys.path:
    sys.path.insert(0, REPO)

import clash_check as cc  # noqa: E402
import detailed_3d_model as dm  # noqa: E402
import display_boards  # noqa: E402
import r8_metrics  # noqa: E402
import stone_bridge as sb  # noqa: E402
from liushang_core import (  # noqa: E402
    WEST_LIFT,
    GroundElementsModel,
    ShowcaseTrackModel,
    SiteGeometryBuilder,
    WaterLoopModel,
    build_default_comparison_schemes,
)
from pavilion_detail import pavilion_detail_parts  # noqa: E402

OUT_JSON = os.path.join(WEB, "public", "scene_data.json")
TEX_DIR = os.path.join(WEB, "public", "textures")
TEXTURES = {
    "guide": os.path.join(REPO, "_out", "r8_guide_board_face_v6.png"),
    "theme": os.path.join(REPO, "_out", "r8_theme_board_face_v6.png"),
}
ROUND = 4  # 0.1 mm


# ---------------------------------------------------------------------------
# recording run of detailed_3d_model
# ---------------------------------------------------------------------------

def _rgb(c):
    return [int(c[0]), int(c[1]), int(c[2])]


def record_model(params):
    """Return [(name, layer, material dict, rgb, primitive|None, part|None)] in 3dm insertion order."""
    registry, added, originals = {}, [], {}

    def wrap(fn_name, kind, pack):
        fn = getattr(dm, fn_name)
        originals[fn_name] = fn
        sig = inspect.signature(fn)

        def inner(*args, **kwargs):
            brep = fn(*args, **kwargs)
            if brep is not None:
                bound = sig.bind(*args, **kwargs)
                bound.apply_defaults()
                registry[id(brep)] = (brep, (kind, pack(*bound.arguments.values())))
            return brep
        setattr(dm, fn_name, inner)

    wrap("_make_box_brep", "box", lambda *a: tuple(a[:6]))
    wrap("_make_polygon_brep", "polygon", lambda v, zb, zt: ([tuple(p) for p in v], zb, zt))
    wrap("_make_sloped_y_extrusion_brep", "sloped_y", lambda *a: tuple(a[:7]))
    wrap("_make_cylinder_between", "cylinder", lambda pa, pb, r: (tuple(pa), tuple(pb), r))
    wrap("_make_xz_prism_brep", "xz_prism", lambda prof, y0, y1: ([tuple(q) for q in prof], y0, y1))
    wrap("_make_semicircle_housing_brep", "housing",
         lambda cx, yb, cz, ri, ro, d, fw, steps=18: (cx, yb, cz, ri, ro, d, fw, steps))

    def describe(model, attrs):
        layer = model.Layers[attrs.LayerIndex].Name
        mi = attrs.MaterialIndex
        mat = None
        if mi is not None and 0 <= mi < len(model.Materials):
            m = model.Materials[mi]
            mat = {"name": m.Name, "diffuse": _rgb(m.DiffuseColor), "transparency": round(m.Transparency, 3),
                   "shine": round(m.Shine, 3), "reflectivity": round(m.Reflectivity, 3)}
        return layer, mat, _rgb(attrs.ObjectColor)

    add_orig = dm._add_brep_safe
    originals["_add_brep_safe"] = add_orig

    def add(model, brep, attrs):
        if brep is not None and brep.IsValid:
            entry = registry.get(id(brep))
            layer, mat, rgb = describe(model, attrs)
            added.append((attrs.Name, layer, mat, rgb, entry[1] if entry else None, None))
        add_orig(model, brep, attrs)
    dm._add_brep_safe = add

    mesh_orig = dm._add_part_mesh
    originals["_add_part_mesh"] = mesh_orig

    def add_mesh(model, part, attrs):
        layer, mat, rgb = describe(model, attrs)
        added.append((attrs.Name, layer, mat, rgb, None, part))
        mesh_orig(model, part, attrs)
    dm._add_part_mesh = add_mesh

    # pavilions are written with model.Objects.AddMesh directly: record the call and rebuild
    # the same parts with pavilion_detail_parts (exactly what _build_single_pavilion does)
    pav_orig = dm._build_single_pavilion
    originals["_build_single_pavilion"] = pav_orig

    def pav(model, layer_idx, pav_idx, xmin, xmax, ymin, ymax, h_south, mats):
        pav_orig(model, layer_idx, pav_idx, xmin, xmax, ymin, ymax, h_south, mats)
        spec = (xmin, xmax, ymin, ymax, 0.0, h_south)
        layer = model.Layers[dm._route_layer(layer_idx, "Pavilion_")].Name
        for part in pavilion_detail_parts(spec):
            mat_key, rgb = dm._PAVILION_KIND_STYLE[part.kind]
            m = model.Materials[mats[mat_key]]
            mat = {"name": m.Name, "diffuse": _rgb(m.DiffuseColor), "transparency": round(m.Transparency, 3),
                   "shine": round(m.Shine, 3), "reflectivity": round(m.Reflectivity, 3)}
            added.append(("Pavilion_{}_{}".format(pav_idx, part.name), layer, mat, list(rgb), None, part))
    dm._build_single_pavilion = pav

    try:
        with tempfile.TemporaryDirectory() as tmp:
            dm.export_detailed_3dm(out_path=os.path.join(tmp, "site.3dm"), params=params)
    finally:
        for name, fn in originals.items():
            setattr(dm, name, fn)
    unknown = [n for n, _, _, _, prim, part in added if prim is None and part is None]
    if unknown:
        raise RuntimeError("unrecorded breps: {}".format(unknown[:5]))
    return added


# ---------------------------------------------------------------------------
# triangles
# ---------------------------------------------------------------------------

def solid_of(name, prim, part):
    return cc.solid_from_primitive(name, prim) if prim is not None else cc.solid_from_part(part, "site", "")


def oriented_tris(solid, prim):
    """Orient a whole prism ring together, including re-entrant banks and arches."""
    T = np.asarray(solid.tris, float).copy()
    if len(T) == 0:
        return T
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    if prim is not None:
        # clash_check._prism emits two ruled triangles per edge, then the caps.
        # Direction follows the signed volume swept by the loop, not a centroid
        # visibility test which reverses the returns inside a concave polygon.
        kind, args = prim
        count = {"box": 4, "sloped_y": 4}.get(kind)
        if kind in ("polygon", "xz_prism"):
            count = len(args[0])
        elif kind == "housing":
            count = 2 * (int(args[-1]) + 1)
        elif kind == "cylinder":
            count = len(T)//4
        side = 2 * count
        edge = T[:side:2]
        axis = edge[0, 2] - edge[0, 1]
        loop_area = np.cross(edge[:, 0], edge[:, 1]).sum(axis=0)
        if loop_area @ axis < 0:
            T[:side] = T[:side, ::-1]
        flip = np.einsum("ij,ij->i", n[side:], T[side:].mean(1) - T.mean((0, 1))) < 0
        T[side:][flip] = T[side:][flip, ::-1]
    T = T[np.linalg.norm(n, axis=1) > 1e-12]
    return T


# ---------------------------------------------------------------------------
# semantic groups (= HUD layer toggles)
# ---------------------------------------------------------------------------

def group_of(name, layer):
    if layer == "L0_Context_CAUP_C":
        return "context"
    if layer == "L1_Site_Terraces_and_Trench":
        return "terrain"
    if layer == "L2_Water_and_Weirs":
        if name.startswith("Water_") or name.startswith("NE_MirrorPool_StillWater"):
            return "water_body"
        if name.startswith("Cascade_Water_Nappe_"):
            return "nappe"
        return "weirs"
    if layer == "L2_Hidden_Pump_Pipe":
        return "hidden"
    if layer == "L3_Kinetic_Showcases":
        return "showcase" if name.startswith("Showcase_") else "rails"
    if layer == "L5_Night_Lighting":
        return "lights"
    if layer == "L4_SW_Pavilions":
        return "pavilions"
    if layer == "L4_Bamboo_Paving":
        return "bamboo"
    if layer == "L4_East_Stone_Bridge":
        return "bridge"
    if layer == "L4_Display_Boards":
        return "board_face" if name.endswith("_Face") else "boards"
    if layer == "L4_Lecterns":
        return "lecterns"
    if layer == "L4_West_Stair":
        return "stair"
    if layer == "L4_West_Lift":
        if name.startswith("WestLift_升降平台台面"):
            return "lift_platform"
        return "lift"
    return "details"


def flat(T):
    return [round(float(v), ROUND) for v in np.asarray(T).reshape(-1)]


def bbox_of(T):
    P = np.asarray(T).reshape(-1, 3)
    return [round(float(v), ROUND) for v in np.concatenate([P.min(0), P.max(0)])]


# ---------------------------------------------------------------------------
# main export
# ---------------------------------------------------------------------------

def git_head():
    """Last commit touching the model sources, i.e. anything outside web_threejs/.  Commits that only
    change the viewer do not change the exported geometry, so they must not change source_commit
    (the HUD shows it as the master commit the data came from)."""
    try:
        return subprocess.check_output(["git", "-C", REPO, "log", "-1", "--format=%h", "--", ".",
                                        ":(exclude)web_threejs"], text=True).strip()
    except Exception:  # noqa: BLE001
        return "unknown"


def cup_path(params, site, water, hyd):
    """Floating-cup route along the visible water (①→②→③→④→⑤).  Corner points follow the
    channel / basin / pool centre lines of the recorded water solids; the routing between the
    WaterLoopModel waypoints is a visualisation assumption (design intent: 顺流漂移)."""
    b = params.channel_width_b
    xc_e = 33.0 - 0.5 * b                  # east-arm centre line
    ycas = params.cascade_center_y         # 8.55
    drop = params.total_drop_m / 3.0
    weirs = site.get_weir_x_positions()    # 30.2 / 27.4 / 24.6
    vch, vpool = hyd["v_channel_mps"], hyd["v_pool_mps"]
    vcas = max(vch, math.sqrt(2 * 9.81 * 0.15) * 0.45)
    pw = params.pool_water_z
    import channel_banks
    path = list(channel_banks.sections(params, b))
    pts = []
    for i, (x, lo, hi, _) in enumerate(path):
        label = "P1" if i == 0 else "SE" if i == len(path)-1 else "bank_%d" % i
        pts.append((label, (x, (lo+hi)/2., 0.), vch*b/(hi-lo)))
    pts.append(("P3", (xc_e, ycas, 0.), vcas))
    for k, wx in enumerate(weirs):
        z_hi = -k * drop
        z_lo = pw if k == 2 else -(k + 1) * drop
        jet = hyd["nappes"][k]
        pts.append(("Weir%d_lip" % (k + 1), (jet["lip_x"], ycas, jet["lip_top_z"]), jet["speed_mps"]))
        pts.append(("Weir%d_foot" % (k + 1), (jet["foot_x"], ycas, z_lo), vcas))
    pts += [
        # R13: no main showcase any more -- the cup drifts straight west through the main pool.
        ("P4", (params.pool_length_x - 0.8, 7.45, pw), vpool),
        ("Pool_W", (2., 7.5, pw), vpool),
        ("P5", (0.4 + 0.6, 9.5, pw), vpool),
    ]
    return [{"tag": t, "p": [round(v, 4) for v in p], "v_mps": round(v, 4)} for t, p, v in pts]


def export(params=None):
    if params is None:
        _, params = build_default_comparison_schemes()[0]
    site = SiteGeometryBuilder(params)
    water = WaterLoopModel(params, site)
    track = ShowcaseTrackModel(params)
    ground = GroundElementsModel(params)
    hyd = water.evaluate_hydraulics()
    kin = track.evaluate_kinematics(hyd["v_pool_mps"])

    recorded = record_model(params)
    solids_for_metrics = []
    batches = OrderedDict()
    water_bodies, nappes, board_faces = [], [], []
    templates = {}
    examples = {}
    lift_platform = None
    counts = {}
    names_by_group = {}
    poses0 = {p.index + 1: p for p in track.get_all_poses(0.0)}

    for name, layer, mat, rgb, prim, part in recorded:
        g = group_of(name, layer)
        counts[g] = counts.get(g, 0) + 1
        names_by_group.setdefault(g, []).append(name)
        solid = solid_of(name, prim, part)
        if not name.startswith("Pavilion_"):
            solids_for_metrics.append(solid)
        T = oriented_tris(solid, prim)
        if g == "water_body":
            kind, args = prim
            if kind == "box":
                x0, x1, y0, y1, z0, z1 = args
                poly = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
            else:
                verts, z0, z1 = args
                poly = [list(v) for v in verts]
            water_bodies.append({"name": name, "poly": [[round(a, 4), round(b, 4)] for a, b in poly],
                                 "z_bottom": round(min(z0, z1), 4), "z_top": round(max(z0, z1), 4)})
            continue
        if g == "nappe":
            nappes.append({"name": name, "args": [round(v, 4) for v in prim[1]], "tris": flat(T)})
            continue
        if g == "board_face":
            continue  # replaced by the textured quads below (same plane, same size)
        if g == "showcase":
            idx = int(name.split("_")[1])
            pose = poses0[idx]
            if examples.setdefault(pose.grade, idx) != idx:
                continue
            showcase_parts = templates.setdefault(pose.grade, [])
            c = pose.center
            Tl = T - np.array([c.x, c.y, c.z])
            part_tag = name.split("_" + pose.phase + "_", 1)[-1]
            showcase_parts.append({"name": part_tag, "material": mat["name"], "color": rgb,
                                   "tris": flat(Tl)})
            continue
        if g == "lift_platform":
            lift_platform = {"name": name, "material": mat["name"], "color": rgb, "tris": flat(T), "bbox": bbox_of(T)}
            continue
        key = (g, mat["name"] if mat else "none", tuple(rgb))
        b = batches.get(key)
        if b is None:
            b = batches[key] = {"group": g, "material": mat["name"] if mat else "none", "color": rgb,
                                "objects": 0, "tris": [], "ranges": []}
        b["ranges"].append([name, len(T)])
        b["objects"] += 1
        b["tris"].extend(flat(T))

    materials = {}
    for _, _, mat, _, _, _ in recorded:
        if mat:
            materials[mat["name"]] = mat

    for bd in display_boards.boards(params):
        board_faces.append({"key": bd.key, "label": bd.label, "texture": "textures/%s" % os.path.basename(TEXTURES[bd.key]),
                            "quad": [[round(v, 4) for v in q] for q in bd.face_quad()],
                            "normal": [round(bd.n[0], 6), round(bd.n[1], 6), 0.0],
                            "center": [bd.cx, bd.cy], "face_deg": bd.cfg["face_deg"],
                            "top_z": bd.floor + bd.cfg["top_z"], "floor_z": bd.floor,
                            "eye_stand": [round(v, 4) for v in bd.eye()]})

    lecterns = [{"label": s.label, "bbox": [s.xmin, s.xmax, s.ymin, s.ymax, s.zmin, s.zmax], "facing": s.facing}
                for s in ground.build_lecterns()]

    # metrics from the repository's own evaluators
    clearance = r8_metrics.bridge_clearance(params, solids_for_metrics)
    frame = sb.BridgeFrame(params)
    arch = {k: round(v, 4) for k, v in sb.arch_geometry(frame).items()}
    rail = sb.rail_report(params)
    voussoirs = [n for n in names_by_group.get("bridge", []) if "Voussoir" in n or "Keystone" in n]

    wps = water.get_waypoints()
    plat_spec = [q for q in ground.build_west_lift_parts() if q.kind == "lift_platform"][0]
    data = OrderedDict()
    data["meta"] = {
        "task": "TK-7Q4M-R13-SYNC",
        "source_commit": git_head(),
        "generator": "web_threejs/scripts/export_scene.py (read-only import of repo modules)",
        "frame": "Rhino world, metres, X east, Y north, Z up; origin = SW site corner = DWG (3059395, 1467738) mm",
        "three_frame": "Z-up kept as is (camera.up = (0,0,1)); no axis swap",
        "site": [params.site_length_x, params.site_depth_y],
        "triangle_winding": "prism signed area and source mesh orientation",
    }
    data["params"] = {k: v for k, v in dataclasses.asdict(params).items()
                      if isinstance(v, (int, float, str, bool))}
    data["levels"] = {"edge_band_mirror": 0.0, "tier2": -0.5, "tier1": -1.0, "pool_water": params.pool_water_z,
                      "pool_bottom": params.pool_bottom_z, "trench_bottom": round(params.pool_bottom_z - params.pool_trench_depth_m, 3)}
    data["hydraulics"] = hyd
    data["kinematics"] = kin
    data["materials"] = materials
    data["batches"] = list(batches.values())
    data["object_counts"] = counts
    data["water"] = {
        "bodies": water_bodies,
        "nappes": nappes,
        "weir_x": [round(x, 4) for x in site.get_weir_x_positions()],
        "weir_z": [round(-k * params.total_drop_m / 3.0, 4) for k in range(3)],
        "weir_width_m": params.weir_width_bw,
        "weir_head_mm": hyd["weir_nappe_head_mm"],
        "waypoints": {k: [v.x, v.y, v.z] for k, v in wps.items()},
        "hidden_return": [[p.x, p.y, p.z] for p in water.get_hidden_return_polyline()],
        "cup_path": cup_path(params, site, water, hyd),
    }
    data["showcases"] = {
        "count": track.get_showcase_count(),
        "perimeter_m": track.perimeter_m,
        "straight_span_m": track.straight_span_m,
        "turn_radius_m": track.turn_radius_m,
        "x_center": track.x_center,
        "z_center": track.z_center,
        "showcase_y": track.showcase_y,
        "rail_wall_y": params.rail_wall_y,
        "arm_length_m": params.arm_length_m,
        "speed_mps": params.showcase_speed_mps,
        "grades": [pose.grade for pose in poses0.values()],
        "sizes": {g: list(track.case_size(g)) for g in templates},
        "pool_water_z": params.pool_water_z,
        "cycle_s": track.perimeter_m / params.showcase_speed_mps,
        "templates": templates,
        # R11: rail / carriage centreline, bracket_drop_m below the case-centre loop (fully submerged)
        "track_polyline": [[p.x, p.y, p.z] for p in track.get_track_polyline(24)],
        "bracket_drop_m": track.bracket_drop_m,
        "rail_z_up": round(track.rail_z_up, 4),
        "rail_z_down": round(track.rail_z_down, 4),
        "rail_hardware_top_z": round(track.rail_hardware_top_z, 4),
        "rail_hardware_bottom_z": round(track.rail_hardware_bottom_z, 4),
        "poses_t0": [{"i": p.index, "s": round(p.s_m, 4), "c": [round(p.center.x, 4), round(p.center.y, 4), round(p.center.z, 4)],
                      "phase": p.phase, "visible": p.is_visible} for p in track.get_all_poses(0.0)],
        "poses_t600": [{"i": p.index, "s": round(p.s_m, 4), "c": [round(p.center.x, 4), round(p.center.y, 4), round(p.center.z, 4)],
                        "phase": p.phase, "visible": p.is_visible} for p in track.get_all_poses(600.0)],
    }
    data["lift"] = {
        "x": list(WEST_LIFT["x"]), "y": list(WEST_LIFT["y"]),
        "stops": [{"z": z, "door": d} for z, d in WEST_LIFT["stops"]],
        "platform": lift_platform,
        "platform_rest_z": plat_spec.zmax,
        "travel_m": WEST_LIFT["stops"][0][0] - WEST_LIFT["stops"][-1][0],
    }
    data["boards"] = board_faces
    data["lecterns"] = lecterns
    data["bridge"] = {
        "style": params.east_bridge_style, "rail": params.east_bridge_rail,
        "x0": frame.x0, "x1": frame.x1, "deck_z": frame.deck_z, "y_lo": frame.y_lo, "y_hi": frame.y_hi,
        "west_risers": len(frame.stairs), "east_risers": frame.e_count + 1,
        "arch": arch, "voussoir_count": len(voussoirs), "voussoir_names": voussoirs,
        "clearance": clearance, "rail_report": rail,
    }
    data["views"] = [{"name": n, "eye": list(e), "target": list(t), "lens_mm": l} for n, e, t, l in dm.MODEL_VIEWS]
    data["views"] += [
        {"name": "Perspective_1_EastBridge_Cascade", "eye": [31.6, 6.7, 2.0], "target": [22.0, 8.6, -1.0], "lens_mm": 26.0},
        {"name": "Perspective_2_Tier1_FloatingShowcases", "eye": [10.5, 5.8, 0.6], "target": [18.0, 9.2, -0.5], "lens_mm": 28.0},
    ]
    data["sections"] = [
        {"name": "A-A", "axis": "x", "value": 12.30, "label": "A-A  X = 12.30 m 南北剖面"},
        {"name": "B-B", "axis": "y", "value": 8.55, "label": "B-B  Y = 8.55 m 东西剖面"},
    ]
    data["columns"] = sorted({n for n in names_by_group.get("context", []) if n.startswith("CAUP_C_Col_")},
                             key=lambda s: int(s.rsplit("_", 1)[1]))
    data["pavilion_count"] = len({n.split("_")[1] for n in names_by_group.get("pavilions", []) if n.startswith("Pavilion_")})
    data["bamboo_boards"] = sorted(n for n in names_by_group.get("bamboo", []) if "Board" in n)
    return data


def main():
    data = export()
    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    os.makedirs(TEX_DIR, exist_ok=True)
    for src in TEXTURES.values():
        dst = os.path.join(TEX_DIR, os.path.basename(src))
        if not os.path.isfile(src):
            # _out/ is git-ignored: a fresh clone has no board renders, but the committed copy in
            # public/textures is still valid.  Skip instead of raising FileNotFoundError.
            if os.path.isfile(dst):
                print("  texture            : %s missing, keeping %s" % (os.path.relpath(src, REPO), os.path.relpath(dst, REPO)))
                continue
            raise FileNotFoundError("board texture %s is missing and %s has no copy; run r8_board_graphics first" % (src, dst))
        shutil.copy2(src, dst)
    with open(OUT_JSON, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, separators=(",", ":"))
    tri = sum(len(b["tris"]) // 9 for b in data["batches"])
    print("[export_scene] wrote", OUT_JSON, "%.1f MB" % (os.path.getsize(OUT_JSON) / 1e6))
    print("  source_commit      :", data["meta"]["source_commit"])
    print("  site               :", data["meta"]["site"])
    print("  batches / tris     :", len(data["batches"]), tri)
    print("  object groups      :", data["object_counts"])
    print("  columns            :", len(data["columns"]))
    print("  showcases          :", data["showcases"]["count"], "perimeter %.2f m" % data["showcases"]["perimeter_m"],
          "cycle %.1f min" % (data["showcases"]["cycle_s"] / 60), "template parts", {g: len(t) for g, t in data["showcases"]["templates"].items()})
    print("  kinematics         :", {k: data["kinematics"][k] for k in ("visible_showcase_count", "submerged_showcase_count",
                                                                       "speed_ratio_vs_pool_water", "emergence_x_m")})
    print("  boards / lecterns  :", len(data["boards"]), len(data["lecterns"]))
    print("  bridge             :", data["bridge"]["style"], data["bridge"]["rail"], "span", data["bridge"]["arch"]["span"],
          "rise", data["bridge"]["arch"]["rise"], "voussoirs", data["bridge"]["voussoir_count"],
          "min clearance", data["bridge"]["clearance"]["min_clearance_m"])
    print("  bamboo boards      :", len(data["bamboo_boards"]))
    print("  pavilions          :", data["pavilion_count"])
    print("  water bodies/nappes:", len(data["water"]["bodies"]), len(data["water"]["nappes"]),
          "weir_x", data["water"]["weir_x"], "head", data["water"]["weir_head_mm"], "mm")
    print("  views              :", [v["name"] for v in data["views"]])
    print("  lift stops         :", [s["z"] for s in data["lift"]["stops"]], "platform", data["lift"]["platform"] is not None)


if __name__ == "__main__":
    main()
