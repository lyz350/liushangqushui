# -*- coding: utf-8 -*-
"""Offline rhino3dm export + matplotlib previews of the detailed SW pavilion cluster.

    .venv/bin/python export_pavilion_detail.py            # 3dm + 2 PNG in _out/ (+ full detailed site)
    .venv/bin/python export_pavilion_detail.py --no-png
"""

from __future__ import annotations

import argparse
import os
from collections import Counter

import rhino3dm

from liushang_core import GroundElementsModel, SiteParameters
from pavilion_detail import ShellFrame, ShellRoofParameters, part_mesh, pavilion_detail_parts
from pavilion_roof import pavilion_specs

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "_out")

# kind -> (sub-layer, RGB)
KIND_LAYERS = {
    "shell": ("Shell_曲面屋盖", (214, 200, 178)),
    "skylight_kerb": ("SkylightKerb_采光孔收边", (150, 156, 164)),
    "skylight_glass": ("SkylightGlass_采光玻璃", (200, 232, 242)),
    "gutter": ("Gutter_天沟檐口", (150, 156, 164)),
    "ring_beam": ("RingBeam_圈梁", (48, 54, 62)),
    "rib": ("Rib_曲面龙骨", (135, 92, 54)),
    "cap_plate": ("PostHead_柱头板托座", (72, 78, 86)),
    "bracket": ("PostHead_柱头板托座", (72, 78, 86)),
    "leader": ("Drainage_落水", (120, 150, 170)),
    "spout": ("Drainage_落水", (120, 150, 170)),
    "post": ("Post_钢柱", (48, 54, 62)),
    "base_plate": ("PostFoot_柱脚板", (110, 112, 116)),
    "footing": ("Footing_基础_地坪下", (170, 170, 165)),
    "west_stair": ("WestStair_西侧直跑楼梯", (236, 214, 150)),
}


def cluster_specs():
    """Same specs the GH script uses for the default (165 persons/10 min) scheme."""
    return pavilion_specs(GroundElementsModel(SiteParameters()))


def build_cluster(params=None):
    params = params or ShellRoofParameters()
    return [(i + 1, spec, list(pavilion_detail_parts(spec, params)))
            for i, spec in enumerate(cluster_specs())]


def export_3dm(path, params=None):
    cluster = build_cluster(params)
    model = rhino3dm.File3dm()
    model.Settings.ModelUnitSystem = rhino3dm.UnitSystem.Meters
    parent = rhino3dm.Layer()
    parent.Name = "L4_SW_Pavilions"
    parent.Color = (124, 58, 237, 255)
    parent_idx = model.Layers.Add(parent)
    parent_id = model.Layers[parent_idx].Id
    layer_idx = {}
    for name, rgb in sorted(set(KIND_LAYERS.values())):
        layer = rhino3dm.Layer()
        layer.Name = name
        layer.Color = rgb + (255,)
        layer.ParentLayerId = parent_id
        layer_idx[name] = model.Layers.Add(layer)
    counts = Counter()
    for pav, _, parts in cluster + [("Site", None, west_stair_parts())]:
        for part in parts:
            attrs = rhino3dm.ObjectAttributes()
            attrs.LayerIndex = layer_idx[KIND_LAYERS[part.kind][0]]
            attrs.Name = "Pavilion_{}_{}".format(pav, part.name)
            model.Objects.AddMesh(part_mesh(part, rhino3dm), attrs)
            counts[part.kind] += 1
    model.Write(path, 8)
    return counts


def _faces3d(parts, kinds=None):
    polys, colors = [], []
    for part in parts:
        if kinds and part.kind not in kinds:
            continue
        rgb = tuple(c / 255.0 for c in KIND_LAYERS[part.kind][1])
        for face in part.faces:
            polys.append([part.vertices[i] for i in face])
            colors.append(rgb)
    return polys, colors


def _axes3d(ax, polys, colors, elev, azim, alpha=1.0):
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection

    coll = Poly3DCollection(polys, facecolors=colors, edgecolors=(0, 0, 0, 0.12),
                            linewidths=0.15, alpha=alpha)
    ax.add_collection3d(coll)
    pts = [p for poly in polys for p in poly]
    lo = [min(p[k] for p in pts) for k in range(3)]
    hi = [max(p[k] for p in pts) for k in range(3)]
    ax.set_xlim(lo[0], hi[0])
    ax.set_ylim(lo[1], hi[1])
    ax.set_zlim(lo[2], hi[2])
    ax.set_box_aspect([hi[k] - lo[k] for k in range(3)])
    ax.view_init(elev=elev, azim=azim)
    ax.set_xlabel("X (m)")
    ax.set_ylabel("Y (m)")


SECTION_X = 2.75   # N-S cut through the west stair, pav 4 / pav 2 and the pump room


def west_stair_parts():
    """West stair (TK-7Q4M-R4) as closed boxes, for the cluster 3dm and the previews."""
    from pavilion_detail import _box

    ground = GroundElementsModel(SiteParameters())
    specs = [ground.build_west_stair_segments()[0]] + ground.build_west_stair_steps()
    return [_box("WestStair_{:02d}".format(i), "west_stair", e.xmin, e.xmax, e.ymin, e.ymax, e.zmin, e.zmax)
            for i, e in enumerate(specs)]


def _section_segments(part, x_cut):
    """(y, z) segments where a closed quad mesh crosses the plane x = x_cut."""
    segs = []
    for face in part.faces:
        pts = [part.vertices[i] for i in face]
        for tri in ((pts[0], pts[1], pts[2]), (pts[0], pts[2], pts[3])):
            hits = []
            for (ax_, ay, az), (bx, by, bz) in ((tri[0], tri[1]), (tri[1], tri[2]), (tri[2], tri[0])):
                if (ax_ - x_cut) * (bx - x_cut) < 0:
                    t = (x_cut - ax_) / (bx - ax_)
                    hits.append((ay + t * (by - ay), az + t * (bz - az)))
            if len(hits) == 2:
                segs.append(hits)
    return segs


def render_previews(out_dir, params=None):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch

    # PNG text is ASCII: the sandbox has no CJK font (3dm layer names stay bilingual).
    params = params or ShellRoofParameters()
    cluster = build_cluster(params)
    legend = [Patch(color=tuple(c / 255.0 for c in rgb), label=name.split("_")[0])
              for name, rgb in sorted(set(KIND_LAYERS.values()))]

    stair = west_stair_parts()

    # 1. cluster axonometric from the south-west, above: rooflight slots + west stair
    fig = plt.figure(figsize=(11, 8), dpi=130)
    ax = fig.add_subplot(111, projection="3d")
    polys, colors = _faces3d([p for _, _, parts in cluster for p in parts if p.kind != "footing"] + stair)
    _axes3d(ax, polys, colors, elev=34, azim=-118)
    ax.set_title("SW pavilions v3: rib-bay rooflight slots + N-S west stair (7 risers), axon from SW")
    ax.legend(handles=legend, loc="upper left", fontsize=7, frameon=False)
    path1 = os.path.join(out_dir, "pavilion_detail_v3_cluster_axon.png")
    fig.savefig(path1, bbox_inches="tight")
    plt.close(fig)

    # 2. pavilion 1 worm's-eye (rooflight kerbs from below) + exact section at x = SECTION_X
    from matplotlib.collections import LineCollection

    from liushang_core import SiteGeometryBuilder
    from pump_room import MANHOLE_FRAME, MANHOLE_LID, PUMP_ROOM_BOXES

    pav, spec, parts = cluster[0]
    fig = plt.figure(figsize=(15, 6.5), dpi=130)
    ax = fig.add_subplot(121, projection="3d")
    polys, colors = _faces3d(parts, kinds={k for k in KIND_LAYERS if k not in ("footing",)})
    _axes3d(ax, polys, colors, elev=-22, azim=-60)
    ax.set_title("Pavilion {} worm's-eye: ribs, ring beams, rooflight kerbs + glass".format(pav))
    ax2 = fig.add_subplot(122)
    # terrace levels along the cut (zone elevations), pump room + manhole in grey
    zones = [z for z in SiteGeometryBuilder(SiteParameters()).build_zones()]

    def level(y):
        for z in zones:
            pts = z.vertices_xy
            inside = False
            for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
                if (y0 > y) != (y1 > y) and SECTION_X < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
                    inside = not inside
            if inside:
                return z.elevation_z if z.key != "pool" else -1.35
        return 0.0

    ys = [0.6 + 0.01 * i for i in range(600)]
    ax2.plot(ys, [level(y) for y in ys], color="#555555", lw=1.0, drawstyle="steps-mid", label="terrace / pool level")
    for name, (x0, x1, y0, y1, z0, z1) in PUMP_ROOM_BOXES + (("frame", MANHOLE_FRAME), ("lid", MANHOLE_LID)):
        if x0 <= SECTION_X <= x1 and z1 > -0.8:
            ax2.add_patch(plt.Rectangle((y0, z0), y1 - y0, z1 - z0, color="#c9cdd2", lw=0))
    for _, _, pav_parts in cluster:
        for part in pav_parts:
            segs = _section_segments(part, SECTION_X)
            if segs:
                rgb = tuple(c / 255.0 for c in KIND_LAYERS[part.kind][1])
                ax2.add_collection(LineCollection(segs, colors=[rgb], linewidths=1.0))
    for part in stair:
        xs_, ys_, zs_ = zip(*part.vertices)
        ax2.add_patch(plt.Rectangle((min(ys_), min(zs_)), max(ys_) - min(ys_), max(zs_) - min(zs_),
                                    fc=tuple(c / 255.0 for c in KIND_LAYERS["west_stair"][1]), ec="#7d6608", lw=0.6))
    ax2.annotate("west stair 7 x 143 mm, tread 320", (4.3, 0.15), fontsize=7)
    ax2.annotate("pump room (grey)", (2.0, -0.62), fontsize=7)
    ax2.set_xlim(0.6, 6.8)
    ax2.set_ylim(-1.2, 3.5)
    ax2.set_aspect("equal")
    ax2.set_xlabel("Y (m, south -> north)")
    ax2.set_ylabel("Z (m)")
    ax2.set_title("Section x = {:.2f}: pav 2 + pav 4 roofs, west stair, pump room".format(SECTION_X))
    ax2.legend(fontsize=7, loc="upper right")
    path2 = os.path.join(out_dir, "pavilion_detail_v3_section_x{:.0f}cm.png".format(SECTION_X * 100))
    fig.savefig(path2, bbox_inches="tight")
    plt.close(fig)
    return path1, path2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-png", action="store_true")
    parser.add_argument("--no-site", action="store_true", help="skip the full detailed site export")
    args = parser.parse_args()
    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, "pavilion_detail_v3.3dm")
    counts = export_3dm(path)
    print("[3dm]", path, sum(counts.values()), "objects", dict(counts))
    if not args.no_png:
        for png in render_previews(OUT_DIR):
            print("[png]", png)
    if not args.no_site:
        from detailed_3d_model import export_detailed_3dm, verify_3dm_model

        site = export_detailed_3dm(out_path=os.path.join(OUT_DIR, "liushang_qushui_v2_detailed_jian_v3.3dm"))
        rep = verify_3dm_model(site)
        print("[site]", site, "{}/{} valid objects".format(rep["valid_object_count"], rep["object_count"]))


if __name__ == "__main__":
    main()
