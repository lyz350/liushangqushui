# -*- coding: utf-8 -*-
"""TK-7Q4M-R8: eye-level renders (Blender Cycles) of the v6 model and its option variants.

    .venv/bin/python render_r8_v6.py [--samples 96] [--only NAME ...]

Pipeline: the scene is rebuilt from the same primitives detailed_3d_model writes
into the .3dm (clash_check recorder for breps; meshes read back from the .3dm),
grouped by the .3dm material, written to a JSON scene file and rendered by
`blender -b --python` with the camera list MODEL_VIEWS (also stored as named
views in the .3dm).  Render-only context (not in the .3dm): ground planes at
0.00 around the site boundary and a plain massing for C building above the
colonnade roof, so the eye-level views have a horizon.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import subprocess
import tempfile

import numpy as np
import rhino3dm

import clash_check as cc
import detailed_3d_model as dm
import display_boards
from liushang_core import build_default_comparison_schemes

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "_out")
BLENDER = os.environ.get("BLENDER", "blender")


def default_params(**kw):
    _, p = build_default_comparison_schemes()[0]
    return dataclasses.replace(p, **kw)


def scene_groups(params):
    """[(object name, material name, triangles)] for the whole model with these parameters."""
    solids, prims = cc.detailed_site_solids(exclude_prefix="\x00", with_primitives=True, params=params)
    with tempfile.TemporaryDirectory() as tmp:
        path = dm.export_detailed_3dm(out_path=os.path.join(tmp, "s.3dm"), params=params)
        model = rhino3dm.File3dm.Read(path)
        mats = [model.Materials[i].Name for i in range(len(model.Materials))]
        breps, meshes = [], []
        for o in model.Objects:
            g = o.Geometry
            name = o.Attributes.Name or ""
            mi = o.Attributes.MaterialIndex
            mname = mats[mi] if 0 <= mi < len(mats) else "Granite_LightGray"
            if isinstance(g, rhino3dm.Brep):
                breps.append((name, mname))
            elif isinstance(g, rhino3dm.Mesh):
                v = np.array([(g.Vertices[i].X, g.Vertices[i].Y, g.Vertices[i].Z) for i in range(len(g.Vertices))])
                tris = []
                for k in range(len(g.Faces)):
                    f = g.Faces[k]
                    tris.append((v[f[0]], v[f[1]], v[f[2]]))
                    if f[2] != f[3]:
                        tris.append((v[f[0]], v[f[2]], v[f[3]]))
                meshes.append((name, mname, np.array(tris)))
    assert [n for n, _ in breps] == [n for n, _ in prims], "brep order mismatch"
    by_name = {}
    brep_solids = [s for s in solids if s.kind != "site"][:len(prims)]
    out = []
    for (name, mname), s in zip(breps, brep_solids):
        out.append((name, mname, s.tris))
    out += meshes
    del by_name
    return out


def write_scene(params, path, faces=True):
    groups = scene_groups(params)
    merged, single = {}, []
    for name, mname, tris in groups:
        if mname in ("Water_Clear_Pool", "Water_Still_Mirror"):
            # render water as its free surface only (a refracting sheet), not as a closed volume
            z = tris[:, :, 2]
            top = np.all(np.abs(z - z.max()) < 1e-6, axis=1)
            tris = tris[top]
            if len(tris) == 0:
                continue
            # wind every triangle counter-clockwise seen from above (normal +z) for the refracting sheet
            n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
            flip = n[:, 2] < 0
            tris = tris.copy()
            tris[flip] = tris[flip][:, [0, 2, 1]]
            # R10: solid voids and clipped footprints already separate materials.
            # Keep connected water sheets at the same true elevation.
            single.append({"name": name, "mat": mname, "tris": np.round(tris, 5).reshape(-1).tolist(), "keep_normals": True})
            continue
        if mname in ("UltraClear_Glass", "Water_Cascade_Nappe"):
            single.append({"name": name, "mat": mname, "tris": np.round(tris, 5).reshape(-1).tolist()})
            continue
        if name.startswith("Bamboo_") and "_Board_" in name:
            single.append({"name": name, "mat": mname, "tris": np.round(tris, 5).reshape(-1).tolist(), "tone": True})
        elif name.endswith("_Face") and name.startswith("DisplayBoard_"):
            continue                       # replaced by the textured graphic plane
        else:
            merged.setdefault(mname, []).append(tris)
    objs = single + [{"name": "M_" + m, "mat": m, "tris": np.round(np.concatenate(t), 5).reshape(-1).tolist()}
                     for m, t in merged.items()]
    graphics = []
    if faces:
        for bd in display_boards.boards(params):
            img = os.path.join(OUT, "r8_%s_board_face_v6.png" % bd.key)
            q = bd.face_quad()
            # 0.5 mm proud of the 2 mm face film's position
            graphics.append({"name": "Graphic_" + bd.key, "quad": [list(map(float, c)) for c in q], "image": img,
                             "normal": [bd.n[0], bd.n[1], 0.0]})
    with open(path, "w") as fh:
        json.dump({"objects": objs, "graphics": graphics}, fh)
    return path


BLENDER_SCRIPT = r'''
import bpy, json, math, sys, mathutils, random
argv = sys.argv[sys.argv.index("--") + 1:]
scene_path, jobs_path = argv[0], argv[1]
S = json.load(open(scene_path))
JOBS = json.load(open(jobs_path))

def lin(c):
    return tuple(((x / 255.0) / 12.92 if x / 255.0 <= 0.04045 else (((x / 255.0) + 0.055) / 1.055) ** 2.4) for x in c)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.unit_settings.system = "METRIC"

def principled(name, rgb, rough=0.6, metal=0.0, trans=0.0, ior=1.45, spec=0.5, noise=0.0, grain=False, alpha=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = lin(rgb) + (1.0,)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["IOR"].default_value = ior
    if "Transmission Weight" in b.inputs:
        b.inputs["Transmission Weight"].default_value = trans
    elif "Transmission" in b.inputs:
        b.inputs["Transmission"].default_value = trans
    if noise > 0 or grain:
        tex = nt.nodes.new("ShaderNodeTexNoise")
        tex.inputs["Scale"].default_value = 60.0 if not grain else 9.0
        tex.inputs["Detail"].default_value = 6.0
        if grain:
            mp = nt.nodes.new("ShaderNodeMapping")
            tc = nt.nodes.new("ShaderNodeTexCoord")
            mp.inputs["Scale"].default_value = (0.25, 9.0, 9.0)
            nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
            nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        c0 = lin(rgb)
        k = 0.82 if grain else (1.0 - noise)
        ramp.color_ramp.elements[0].color = tuple(v * k for v in c0) + (1,)
        ramp.color_ramp.elements[1].color = tuple(min(1.0, v * (2 - k)) for v in c0) + (1,)
        nt.links.new(tex.outputs["Fac"], ramp.inputs["Fac"])
        if grain:
            ci = nt.nodes.new("ShaderNodeObjectInfo")
            mix = nt.nodes.new("ShaderNodeMixRGB")
            mix.blend_type = "MULTIPLY"
            mix.inputs["Fac"].default_value = 0.35
            hue = nt.nodes.new("ShaderNodeValToRGB")
            hue.color_ramp.elements[0].color = (0.80, 0.80, 0.80, 1)
            hue.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1)
            nt.links.new(ci.outputs["Random"], hue.inputs["Fac"])
            nt.links.new(ramp.outputs["Color"], mix.inputs[1])
            nt.links.new(hue.outputs["Color"], mix.inputs[2])
            nt.links.new(mix.outputs["Color"], b.inputs["Base Color"])
        else:
            nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    return m

MAT = {
    "Architectural_Concrete": dict(rgb=(196, 196, 190), rough=0.8, noise=0.08),
    "Granite_LightGray": dict(rgb=(166, 166, 162), rough=0.7, noise=0.10),
    "Bluestone_Coping": dict(rgb=(84, 90, 96), rough=0.65, noise=0.10),
    "InkStone_Obsidian": dict(rgb=(26, 28, 30), rough=0.25),
    "Water_Clear_Pool": dict(rgb=(170, 214, 224), rough=0.02, trans=0.96, ior=1.33),
    "Water_Still_Mirror": dict(rgb=(14, 30, 38), rough=0.02, spec=0.8),
    "Water_Cascade_Nappe": dict(rgb=(225, 240, 245), rough=0.08, trans=0.6, ior=1.33),
    "Dark_Anodized_Steel": dict(rgb=(52, 56, 62), rough=0.4, metal=0.6),
    "Brushed_Stainless_316L": dict(rgb=(196, 200, 204), rough=0.32, metal=1.0),
    "UltraClear_Glass": dict(rgb=(235, 245, 248), rough=0.0, trans=1.0, ior=1.5),
    "Carbonized_Bamboo_Wood": dict(rgb=(140, 96, 56), rough=0.55, grain=True),
    "Showcase_Model_Massing": dict(rgb=(206, 168, 112), rough=0.45, metal=0.3),
    "Etched_Aluminum_Plaque": dict(rgb=(214, 218, 222), rough=0.35, metal=0.8),
    "Return_Pipe_DN250": dict(rgb=(96, 118, 136), rough=0.5),
    "Pavilion_Shell_GRC_Warm": dict(rgb=(218, 206, 186), rough=0.75, noise=0.05),
    "Bamboo_Slip_Light": dict(rgb=(214, 190, 140), rough=0.5),
    "Cast_Bronze_Slip_Patina": dict(rgb=(150, 112, 64), rough=0.35, metal=0.8),
    "AntiSlip_Nosing_Dark": dict(rgb=(52, 56, 60), rough=0.8),
    "Tactile_Paving_Yellow": dict(rgb=(222, 180, 46), rough=0.7),
    "LED_Warm_3000K": dict(rgb=(120, 124, 128), rough=0.35, metal=0.7),   # daytime: stainless fitting face
    "Aluminium_Deck_Keel": dict(rgb=(150, 154, 158), rough=0.4, metal=0.8),
    "Granite_Jinshan_Warm": dict(rgb=(170, 160, 144), rough=0.72, noise=0.12),
    "Enamel_Panel_Back_Graphite": dict(rgb=(58, 62, 66), rough=0.45),
    "Enamel_Graphic_Face": dict(rgb=(236, 232, 222), rough=0.4),
    "Context_Ground": dict(rgb=(170, 168, 160), rough=0.85, noise=0.08),
    "Context_Massing": dict(rgb=(214, 214, 210), rough=0.9),
}
mats = {k: principled(k, **v) for k, v in MAT.items()}

def add_tris(name, flat, mat, keep_normals=False):
    n = len(flat) // 9
    verts = [(flat[9*i+3*j], flat[9*i+3*j+1], flat[9*i+3*j+2]) for i in range(n) for j in range(3)]
    faces = [(3*i, 3*i+1, 3*i+2) for i in range(n)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    ob = bpy.data.objects.new(name, me)
    sc.collection.objects.link(ob)
    ob.data.materials.append(mats.get(mat, mats["Granite_LightGray"]))
    if keep_normals:
        return ob
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.remove_doubles(threshold=1e-5)
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    ob.select_set(False)
    return ob

for o in S["objects"]:
    add_tris(o["name"], o["tris"], o["mat"], o.get("keep_normals", False))

def quad(name, pts, mat):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(p) for p in pts], [], [(0, 1, 2, 3)])
    me.update()
    ob = bpy.data.objects.new(name, me)
    sc.collection.objects.link(ob)
    ob.data.materials.append(mat)
    return ob

# render-only context: ground around the site, C building massing above the colonnade roof
G = mats["Context_Ground"]
for nm, (x0, x1, y0, y1) in {"G_S": (-40, 74, -40, 0), "G_W": (-40, 0, 0, 13.0), "G_E": (33.6, 74, 0, 11.3)}.items():
    quad(nm, [(x0, y0, -0.001), (x1, y0, -0.001), (x1, y1, -0.001), (x0, y1, -0.001)], G)
bpy.ops.mesh.primitive_cube_add(size=1)
mass = bpy.context.active_object
mass.scale = (60.0, 14.0, 16.0)
mass.location = (16.8, 12.9 + 7.0, 3.85 + 8.0)
mass.data.materials.append(mats["Context_Massing"])

# board graphics
for g in S["graphics"]:
    m = bpy.data.materials.new(g["name"])
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = 0.45
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(g["image"])
    nt.links.new(tex.outputs["Color"], b.inputs["Base Color"])
    n = g["normal"]
    pts = [(p[0] + 0.0006 * n[0], p[1] + 0.0006 * n[1], p[2]) for p in g["quad"]]
    ob = quad(g["name"], pts, m)
    uv = ob.data.uv_layers.new()
    for li, (u, v) in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
        uv.data[li].uv = (u, v)

# light: sky + sun (SSW, 40 deg)
world = bpy.data.worlds.new("W")
sc.world = world
world.use_nodes = True
bg = world.node_tree.nodes["Background"]
sky = world.node_tree.nodes.new("ShaderNodeTexSky")
sky.sky_type = "NISHITA"
sky.sun_elevation = math.radians(38.0)
sky.sun_rotation = math.radians(200.0)
sky.sun_intensity = 0.42
sky.air_density = 1.2
world.node_tree.links.new(sky.outputs["Color"], bg.inputs["Color"])
bg.inputs["Strength"].default_value = 0.22

sc.render.engine = "CYCLES"
sc.cycles.device = "CPU"
sc.cycles.use_denoising = False          # this Blender build has no OpenImageDenoise: use more samples
sc.cycles.use_adaptive_sampling = True
sc.cycles.adaptive_threshold = 0.02
sc.cycles.sample_clamp_indirect = 3.0
sc.view_settings.view_transform = "Filmic" if "Filmic" in [i.identifier for i in sc.view_settings.bl_rna.properties["view_transform"].enum_items] else "AgX"
sc.view_settings.look = "None"
sc.view_settings.exposure = -0.9
sc.cycles.max_bounces = 6

cam_data = bpy.data.cameras.new("Cam")
cam = bpy.data.objects.new("Cam", cam_data)
sc.collection.objects.link(cam)
sc.camera = cam
cam_data.sensor_width = 36.0
cam_data.clip_start = 0.02
cam_data.clip_end = 300.0

for job in JOBS:
    loc, tgt = mathutils.Vector(job["loc"]), mathutils.Vector(job["tgt"])
    cam.location = loc
    cam.rotation_euler = (tgt - loc).to_track_quat("-Z", "Y").to_euler()
    cam_data.lens = job["lens"]
    sc.render.resolution_x, sc.render.resolution_y = job.get("res", (1920, 1080))
    sc.cycles.samples = job.get("samples", 96)
    sc.render.filepath = job["out"]
    bpy.ops.render.render(write_still=True)
    print("RENDERED", job["out"])
'''


def render(params, jobs, tag, samples=96):
    os.makedirs(OUT, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        scene = write_scene(params, os.path.join(tmp, "scene.json"))
        for j in jobs:
            j.setdefault("samples", samples)
        jp = os.path.join(tmp, "jobs.json")
        with open(jp, "w") as fh:
            json.dump(jobs, fh)
        sp = os.path.join(tmp, "render.py")
        with open(sp, "w") as fh:
            fh.write(BLENDER_SCRIPT)
        r = subprocess.run([BLENDER, "-b", "--python", sp, "--", scene, jp], capture_output=True, text=True)
        done = [ln for ln in r.stdout.splitlines() if ln.startswith("RENDERED")]
        if r.returncode != 0 or len(done) != len(jobs):
            raise RuntimeError("blender failed (%s):\n%s\n%s" % (tag, r.stdout[-3000:], r.stderr[-3000:]))
    return [j["out"] for j in jobs]


# R12 校验机位（不进 .3dm 命名视图）：二级观赏台西南上空俯看主池中段，
# 同框浮柜队列与北檐廊柱列，查水池序列的协调度（R13 起已无独立主展柜）。
EXTRA_VIEWS = {
    "R12_Pool_MidAerial": ((7.20, 2.60, 3.60), (13.40, 8.90, -1.05), 24.),
}


def views():
    return {**{n: (loc, tgt, lens) for n, loc, tgt, lens in dm.MODEL_VIEWS}, **EXTRA_VIEWS}


def job(name, out, **kw):
    loc, tgt, lens = views()[name]
    d = {"view": name, "loc": list(loc), "tgt": list(tgt), "lens": lens, "out": os.path.join(OUT, out)}
    d.update(kw)
    return d


# extra cameras for the option comparisons (not named views in the main .3dm)
AERIAL_SOUTH_ARM = {"loc": [16.0, 8.2, 4.2], "tgt": [5.0, 2.2, -0.3], "lens": 24.0}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", type=int, default=160)
    ap.add_argument("--only", nargs="*", default=None)
    ap.add_argument("--views", nargs="+", help="Only jobs from these named cameras within --only groups")
    a = ap.parse_args()
    plan = {
        "main": (default_params(), [
            job("R8_1_Entry_GuideBoard", "r8_view1_entry_guide_board_v6.png"),
            job("R8_2_Pavilion1_BambooStone", "r8_view2_pavilion_bamboo_stone_v6.png"),
            job("R8_3_Tier1_StoneBridge", "r8_view3_tier1_stone_bridge_v6.png"),
            job(dm.V4_VIEW[0], "r10b_view4_tier1_cascade.png"),
            job(dm.BRIDGE_RAIL_COMPARE_VIEW[0], "_r10b_cmp_bridge_full.png"),
            job("R8_5_ThemeBoard_Reader", "r8_view5_theme_board_look_up_v6.png"),
            job("R8_6_Tier2_BridgeSide", "r8_view6_tier2_bridge_side_v6.png"),
            job("R8_7_Tier2_LecternS1", "_r8_cmp_lectern_front_stone.png"),
        ]),
        "r10": (default_params(), [
            # 视图 / 文件名 R10_1_Zun / r10_view1_zun.png 仅为接口兼容保留：R13 起画面是主池中段与浮柜队列。
            job("R10_1_Zun", "r10_view1_zun.png"),
            job("R12_Pool_MidAerial", "r13_pool_mid_aerial.png"),
            job("R10_2_CurvedChannel", "r10_view2_curved.png")]),
        "straight": (default_params(curved_banks=False), [
            job("R10_2_CurvedChannel", "_r10_cmp_straight.png")]),
        # R10: full-height guards on both stairs and the deck
        "beam": (default_params(east_bridge_style="beam"), [
            job("R8_6_Tier2_BridgeSide", "_r8_cmp_bridge_side_beam.png"),
            job("R8_3_Tier1_StoneBridge", "_r8_cmp_tier1_bridge_beam.png")]),
        "double": (default_params(bamboo_paving_sites=("pavilion_1", "lectern_south_1")), [
            job("R8_7_Tier2_LecternS1", "_r8_cmp_lectern_front_bamboo.png")]),
        "low_span": (default_params(east_bridge_rail="low_span"), [
            job(dm.BRIDGE_RAIL_COMPARE_VIEW[0], "_r10b_cmp_bridge_low_span.png")]),
    }
    if a.views and (unknown := set(a.views) - set(views())):
        ap.error("Unknown named views: " + ", ".join(sorted(unknown)))
    for tag, (params, jobs) in plan.items():
        if a.only and tag not in a.only:
            continue
        if a.views:
            jobs = [j for j in jobs if j["view"] in a.views]
        if jobs:
            print(tag, render(params, jobs, tag, a.samples))


if __name__ == "__main__":
    main()
