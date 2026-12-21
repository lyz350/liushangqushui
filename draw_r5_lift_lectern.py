# -*- coding: utf-8 -*-
"""TK-7Q4M-R5 deliverables: v4 site 3dm + previews of the west lift and the lecterns.

    .venv/bin/python draw_r5_lift_lectern.py        # writes into _out/

PNG text is ASCII (the sandbox has no CJK font); 3dm names stay bilingual.
"""

from __future__ import annotations

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrow, Patch, Polygon, Rectangle  # noqa: E402

from export_pavilion_detail import KIND_LAYERS, _axes3d, _faces3d, build_cluster, west_stair_parts  # noqa: E402
from lectern_detail import lectern_parts_for_spec  # noqa: E402
from liushang_core import (  # noqa: E402
    DualPeriodEvaluator, GroundElementsModel, SiteGeometryBuilder, SiteParameters,
)
from pavilion_detail import _box  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "_out")
SCHEMES = (("S1", "S1 in place: back to tier-2 step, reader faces the channel (recommended)"),
           ("S2", "S2 poolside: tier-1 pool edge, reader faces pool + showcases"),
           ("S3", "S3 supplement: keep 3 poetry boards + 1 lectern under pavilion 1"))
ZONE_COL = {"pool": "#9fd3ea", "tier3_channel": "#c9e6f0", "tier2_view": "#f1ead8", "tier1_view": "#e6dcc2",
            "colonnade": "#dddddd", "south_edge": "#eeeeee", "east_edge": "#eeeeee", "sw_corner": "#e9e9e9"}
COLORS = {"lectern_frame": (135, 92, 54), "lectern_top": (34, 38, 42), "lectern_slip": (150, 112, 64),
          "lift_base": (150, 156, 162), "lift_pit": (166, 172, 178), "lift_platform": (72, 78, 86), "lift_mast": (48, 54, 62),
          "lift_glass": (200, 232, 242), "lift_door": (195, 202, 210), "lift_sill": (170, 176, 184)}


def scheme_metrics(scheme, flow=165):
    p = SiteParameters(lectern_scheme=scheme, peak_flow_10min=flow, pool_trench_depth_m=0.65)
    r = DualPeriodEvaluator(p).evaluate_all(scheme)
    led, el, cf = r["ledger"], r["elements"], r["crowd_flow"]
    return {
        "lecterns": el["lectern_count"], "occupied_m2": led["lectern_occupied_viewing_m2"],
        "net_m2": led["net_walkable_viewing_m2"], "net_cap": led["net_standing_capacity_05"],
        "viewing_capacity": led["standing_capacity_normal_05"], "crowd_ok": cf["all_capacity_ok"],
        "sightline_ok": el["south_sightline_clear"], "sightline_m": el["south_sightline_clearance_m"],
        "score": r["composite_score"],
    }


def lift_parts():
    g = GroundElementsModel(SiteParameters())
    return [_box(p_.label, p_.kind, p_.xmin, p_.xmax, p_.ymin, p_.ymax, p_.zmin, p_.zmax)
            for p_ in g.build_west_lift_parts()]


def _faces(parts):
    polys, cols = [], []
    for part in parts:
        rgb = KIND_LAYERS.get(part.kind, (None, COLORS.get(part.kind, (150, 150, 150))))[1]
        for f in part.faces:
            polys.append([part.vertices[i] for i in f])
            cols.append(tuple(c / 255.0 for c in rgb))
    return polys, cols


def draw_scheme_plans(path):
    fig, axes = plt.subplots(3, 1, figsize=(15, 13.5), dpi=120)
    zones = SiteGeometryBuilder(SiteParameters()).build_zones()
    for ax, (scheme, title) in zip(axes, SCHEMES):
        p = SiteParameters(lectern_scheme=scheme)
        g = GroundElementsModel(p)
        for z in zones:
            ax.add_patch(Polygon(z.vertices_xy, closed=True, fc=ZONE_COL.get(z.key, "#eee"), ec="#999", lw=0.5))
        for pv in g.build_pavilions():
            ax.add_patch(Rectangle((pv.xmin, pv.ymin), pv.xmax - pv.xmin, pv.ymax - pv.ymin, fc="#5d6d7e", alpha=0.35, ec="#2c3e50"))
        for s_ in [g.build_west_stair_segments()[0]] + g.build_west_stair_steps():
            ax.add_patch(Rectangle((s_.xmin, s_.ymin), s_.xmax - s_.xmin, s_.ymax - s_.ymin, fc="#ecd696", ec="#7d6608", lw=0.4))
        lift = g.build_west_lift()
        ax.add_patch(Rectangle((lift.xmin, lift.ymin), lift.xmax - lift.xmin, lift.ymax - lift.ymin, fc="#bfe3ef", ec="#1f6f8b", lw=1.0))
        br = g.build_east_bridge()
        ax.add_patch(Rectangle((br.xmin, br.ymin), br.xmax - br.xmin, br.ymax - br.ymin, fc="#a1887f", ec="#4e342e"))
        for d in g.build_boards():
            if d.kind == "board":
                ax.add_patch(Rectangle((d.xmin, d.ymin), d.xmax - d.xmin, d.ymax - d.ymin, fc="#222", ec="#222"))
                continue
            ax.add_patch(Rectangle((d.xmin, d.ymin), d.xmax - d.xmin, d.ymax - d.ymin, fc="#87603a", ec="#3e2a14", lw=1.0))
            cx, cy = 0.5 * (d.xmin + d.xmax), 0.5 * (d.ymin + d.ymax)
            dx, dy = {"N": (0, -1), "S": (0, 1), "E": (-1, 0), "W": (1, 0)}[d.facing]   # reader looks this way
            ox, oy = {"N": (0, 1), "S": (0, -1), "E": (1, 0), "W": (-1, 0)}[d.facing]
            ax.add_patch(FancyArrow(cx + ox * 0.9, cy + oy * 0.9, dx * 0.6, dy * 0.6, width=0.08, head_width=0.35,
                                    head_length=0.25, color="#c0392b", zorder=5))
        m = scheme_metrics(scheme)
        m550 = scheme_metrics(scheme, 550)
        ax.text(0.3, 11.9, "%s\nlecterns %d | lectern area %.2f m2 | net viewing %.2f m2 | net cap %d (0.5 m2/p) | "
                "CrowdOK %s | south sightline %s (%+.3f m) | @550: net cap %d, CrowdOK %s"
                % (title, m["lecterns"], m["occupied_m2"], m["net_m2"], m["net_cap"], m["crowd_ok"],
                   "clear" if m["sightline_ok"] else "BLOCKED", m["sightline_m"], m550["net_cap"], m550["crowd_ok"]),
                fontsize=9, va="top", ha="left")
        ax.set_xlim(-0.5, 34.1)
        ax.set_ylim(-0.3, 12.9)
        ax.set_aspect("equal")
        ax.set_xticks(range(0, 35, 2))
        ax.tick_params(labelsize=7)
    handles = [Patch(fc="#87603a", label="lectern (red arrow = reader's view)"), Patch(fc="#222", label="poetry board"),
               Patch(fc="#bfe3ef", ec="#1f6f8b", label="3-stop lift"), Patch(fc="#ecd696", label="west stair"),
               Patch(fc=ZONE_COL["tier2_view"], label="tier 2 (-0.50)"), Patch(fc=ZONE_COL["tier1_view"], label="tier 1 (-1.00)"),
               Patch(fc=ZONE_COL["pool"], label="pool"), Patch(fc=ZONE_COL["tier3_channel"], label="channel tier (0.00)")]
    fig.legend(handles=handles, loc="lower center", ncol=8, fontsize=8, frameon=False)
    fig.suptitle("Lectern placement schemes (plan, lift on; metrics from liushang_core at 165 persons/10 min)", fontsize=12)
    fig.tight_layout(rect=(0, 0.03, 1, 0.97))
    fig.savefig(path)
    plt.close(fig)


def draw_west_axon(path):
    cluster = build_cluster()
    parts = [p_ for _, _, ps in cluster for p_ in ps if p_.kind != "footing"] + west_stair_parts() + lift_parts()
    polys, cols = _faces(parts)
    fig = plt.figure(figsize=(11, 8.5), dpi=130)
    ax = fig.add_subplot(111, projection="3d")
    _axes3d(ax, polys, cols, elev=26, azim=-38)
    ax.set_title("West corner v4: N-S stair + 3-stop platform lift (0.00 W door / -0.50 E door / -1.00 N door)")
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def draw_lectern_closeup(path):
    g = GroundElementsModel(SiteParameters())
    spec = g.build_lecterns()[0]
    parts = lectern_parts_for_spec(spec)
    ctx = [_box("tier2", "lift_pit", spec.xmin - 0.6, spec.xmax + 0.6, spec.ymin - 0.14, spec.ymax + 1.2, -0.60, -0.50),
           _box("step", "lift_pit", spec.xmin - 0.6, spec.xmax + 0.6, spec.ymin - 0.40, spec.ymin - 0.14, -0.60, 0.0)]
    fig = plt.figure(figsize=(14, 6.5), dpi=130)
    ax = fig.add_subplot(121, projection="3d")
    polys, cols = _faces(ctx + [p_ for p_ in parts if p_.kind != "lectern_slip"])
    _axes3d(ax, polys, cols, elev=30, azim=62)   # camera on the reader's (north-east) side
    # slips lie 1 cm above the desk: draw them last, or the painter's sort hides half of them
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    ax.computed_zorder = False
    sp, sc = _faces([p_ for p_ in parts if p_.kind == "lectern_slip"])
    ax.add_collection3d(Poly3DCollection(sp, facecolors=sc, edgecolors=(0, 0, 0, 0.2), linewidths=0.2, zorder=10))
    ax.set_title("Final lectern (S1): cast-bronze slips on black granite, bamboo panels, lip with 10 mm weep gaps")
    ax2 = fig.add_subplot(122)
    from export_pavilion_detail import _section_segments
    from matplotlib.collections import LineCollection
    xc = 0.5 * (spec.xmin + spec.xmax) + 0.03
    for part in parts:
        segs = _section_segments(part, xc)
        if segs:
            ax2.add_collection(LineCollection(segs, colors=[tuple(c / 255.0 for c in COLORS[part.kind])], linewidths=1.2))
    ax2.plot([spec.ymin - 0.4, spec.ymin - 0.14, spec.ymin - 0.14, spec.ymax + 1.2], [0.0, 0.0, -0.5, -0.5], color="#555")
    ax2.annotate("channel tier 0.00 (water -0.15)", (spec.ymin - 0.4, 0.04), fontsize=7)
    ax2.annotate("reader, eye ~ +1.10", (spec.ymax + 0.35, 1.10), fontsize=7)
    ax2.plot([spec.ymax + 0.45], [1.10], "o", color="#c0392b")
    ax2.set_aspect("equal")
    ax2.set_xlim(spec.ymin - 0.5, spec.ymax + 1.3)
    ax2.set_ylim(-0.7, 1.3)
    ax2.set_xlabel("Y (m, south -> north)")
    ax2.set_ylabel("Z (m)")
    ax2.set_title("Section through the lectern: reader on tier 2 looks south over the slips to the channel")
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    from detailed_3d_model import export_detailed_3dm, verify_3dm_model

    site = export_detailed_3dm(out_path=os.path.join(OUT_DIR, "liushang_qushui_v2_detailed_jian_v4.3dm"))
    rep = verify_3dm_model(site)
    print("[site]", site, "{}/{} valid".format(rep["valid_object_count"], rep["object_count"]))
    for name, fn in (("lectern_schemes_plan_v4.png", draw_scheme_plans), ("west_lift_stair_axon_v4.png", draw_west_axon),
                     ("lectern_s1_closeup_v4.png", draw_lectern_closeup)):
        path = os.path.join(OUT_DIR, name)
        fn(path)
        print("[png]", path)




# ---------------------------------------------------------------------------
# R6 previews (v5): lift shaft sections, stair after tread 0.30, final lectern
# ---------------------------------------------------------------------------

def _box_section(ax, specs, axis, cut, colours, lw=0.6):
    """Draw GroundElementSpec boxes cut by the plane x = cut (axis 'x') or y = cut ('y')."""
    for sp in specs:
        lo, hi = (sp.xmin, sp.xmax) if axis == "x" else (sp.ymin, sp.ymax)
        if not (lo - 1e-9 <= cut <= hi + 1e-9):
            continue
        a0, a1 = (sp.ymin, sp.ymax) if axis == "x" else (sp.xmin, sp.xmax)
        rgb = tuple(c / 255.0 for c in colours.get(sp.kind, (160, 160, 160)))
        ax.add_patch(Rectangle((a0, sp.zmin), a1 - a0, sp.zmax - sp.zmin, fc=rgb, ec="#333", lw=lw))


def _tier_section(ax, axis, cut, span):
    """Terrace walking surfaces (shaft cut out) along the cut line, drawn as thick lines."""
    import site_details as sd
    for name, z, poly in sd.shaft_cut_tier_pieces():
        if not name.startswith(("Zone_tier1", "Zone_tier2")):
            continue
        k = 0 if axis == "x" else 1
        other = 1 - k
        hits = []
        for (p0, p1) in zip(poly, poly[1:] + poly[:1]):
            if (p0[k] - cut) * (p1[k] - cut) < 0 or abs(p0[k] - cut) < 1e-12:
                if abs(p1[k] - p0[k]) < 1e-12:
                    continue
                t = (cut - p0[k]) / (p1[k] - p0[k])
                hits.append(p0[other] + t * (p1[other] - p0[other]))
        hits = sorted(set(round(h, 6) for h in hits))
        for a, b in zip(hits[::2], hits[1::2]):
            a, b = max(a, span[0]), min(b, span[1])
            if b > a:
                ax.fill_between([a, b], [z - 0.12, z - 0.12], [z, z], color="#d9d2c0", lw=0)
                ax.plot([a, b], [z, z], color="#555", lw=1.6)


def draw_shaft_sections(path):
    g = GroundElementsModel(SiteParameters())
    parts = g.build_west_lift_parts()
    landing, flight = g.build_west_stair_segments()
    rep = g.west_lift_access_report()
    lift = g.build_west_lift()
    colours = dict(COLORS, west_stair=(236, 214, 150), stair_landing=(236, 214, 150), stair_flight=(236, 214, 150))
    fig, axes = plt.subplots(1, 3, figsize=(21, 6.8), dpi=130, gridspec_kw={"width_ratios": [1.0, 1.25, 1.4]})
    cx = 0.5 * (lift.xmin + lift.xmax)
    # 0. plan (R7, Vera TK-V7R2-R3): platform projection, sills and doors over their full width
    ax = axes[0]
    plat = [p_ for p_ in parts if p_.kind == "lift_platform"][0]
    ax.add_patch(Rectangle((landing.xmin, landing.ymin), landing.xmax - landing.xmin, landing.ymax - landing.ymin,
                           fc="#ecd696", ec="#7d6608", lw=0.6))
    ax.text(0.5 * (landing.xmin + landing.xmax), 0.5 * (landing.ymin + landing.ymax), "stair top\nlanding 0.00", ha="center", va="center", fontsize=7)
    ax.add_patch(Rectangle((lift.xmin, lift.ymin), lift.xmax - lift.xmin, lift.ymax - lift.ymin, fc="none", ec="#1f6f8b", lw=1.2))
    ax.add_patch(Rectangle((plat.xmin, plat.ymin), plat.xmax - plat.xmin, plat.ymax - plat.ymin,
                           fc="#bfe3ef", ec="#1f6f8b", lw=0.8, hatch="//"))
    ax.text(0.5 * (plat.xmin + plat.xmax), 0.5 * (plat.ymin + plat.ymax), "platform\n%.2f x %.2f" % (
        plat.xmax - plat.xmin, plat.ymax - plat.ymin), ha="center", va="center", fontsize=7)
    for p_ in parts:
        if p_.kind in ("lift_glass", "lift_mast"):
            ax.add_patch(Rectangle((p_.xmin, p_.ymin), p_.xmax - p_.xmin, p_.ymax - p_.ymin, fc="#5f7f8f", lw=0))
        elif p_.kind == "lift_sill":
            ax.add_patch(Rectangle((p_.xmin, p_.ymin), p_.xmax - p_.xmin, p_.ymax - p_.ymin, fc="#d9822b", ec="#8a4b12", lw=0.6))
        elif p_.kind == "lift_door":
            ax.add_patch(Rectangle((p_.xmin, p_.ymin), p_.xmax - p_.xmin, p_.ymax - p_.ymin, fc="#e63946", lw=0))
    dw = [p_ for p_ in parts if p_.kind == "lift_door" and "_W" in p_.label][0]
    for yv in (dw.ymin, dw.ymax, plat.ymin, landing.ymax):
        ax.plot([lift.xmin - 0.55, lift.xmin], [yv, yv], color="#444", lw=0.5, ls=":")
    ax.text(lift.xmin - 0.56, dw.ymax + 0.04, "W door N end %.3f <= landing edge %.2f" % (dw.ymax, landing.ymax),
            ha="right", va="bottom", fontsize=6.5)
    ax.text(lift.xmin - 0.56, dw.ymin - 0.04, "W door S end %.3f >= platform %.3f" % (dw.ymin, plat.ymin),
            ha="right", va="top", fontsize=6.5)
    ax.set_xlim(1.2, 5.0)
    ax.set_ylim(lift.ymin - 0.25, lift.ymax + 0.3)
    ax.set_title("Plan: doors + sills (orange) wholly over the platform\noverhang W/E/N = %s mm" % "/".join(
        "%.0f" % (rep["doors"][f]["overhang_m"] * 1000) for f in ("W", "E", "N")))
    ax.set_xlabel("X (m)")
    ax.set_ylabel("Y (m)")
    # 1. N-S section through the shaft centre (x = cx)
    ax = axes[1]
    _tier_section(ax, "x", cx, (2.8, 5.6))
    _box_section(ax, parts, "x", cx, colours)
    ax.set_xlim(2.8, 5.6)
    ax.set_ylim(-1.5, 1.3)
    ax.set_title("N-S section x = %.2f: shaft clear (terraces cut), N door at -1.00" % cx)
    ax.set_xlabel("Y (m)")
    ax.set_ylabel("Z (m)")
    # 2. W-E section through the east door (y = door centre)
    ax = axes[2]
    de = [p_ for p_ in parts if p_.kind == "lift_door" and p_.xmin >= lift.xmax - 0.05][0]
    yc = 0.5 * (de.ymin + de.ymax)
    _tier_section(ax, "y", yc, (2.0, 6.0))
    _box_section(ax, parts + [landing], "y", yc, colours)
    for face, z in (("W", 0.0), ("E", -0.5)):
        gap = rep["doors"][face]["running_gap_m"]
        ax.annotate("%s door, stop %+.2f\nsill + %.0f mm running gap" % (face, z, gap * 1000),
                    (lift.xmin if face == "W" else lift.xmax, z), xytext=(-110 if face == "W" else 15, 30),
                    textcoords="offset points", fontsize=7, arrowprops=dict(arrowstyle="-", lw=0.6))
    ax.set_xlim(2.0, 6.0)
    ax.set_ylim(-1.5, 1.3)
    ax.set_title("W-E section y = %.2f: W stop 0.00 (stair landing), E stop -0.50 (tier 2)" % yc)
    ax.set_xlabel("X (m)")
    for a in axes:
        a.set_aspect("equal")
    fig.text(0.01, 0.01, "geometric step-free check: %s | doors (floor z, running gap mm, overhang mm) %s" % (
        rep["ok"], {k: (round(v["floor_z"], 2), round(v["running_gap_m"] * 1000, 1), round(v["overhang_m"] * 1000, 1))
                    for k, v in rep["doors"].items()}), fontsize=8)
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def draw_stair_v5(path):
    import site_details as sd
    g = GroundElementsModel(SiteParameters())
    landing, flight = g.build_west_stair_segments()
    steps = g.build_west_stair_steps()
    guards = g.build_west_stair_guards()
    d = g.west_stair_design()
    el = g.evaluate_elements(22.0)
    fig, axes = plt.subplots(1, 2, figsize=(15, 7), dpi=130, gridspec_kw={"width_ratios": [1, 1.4]})
    ax = axes[0]
    for s_ in [landing] + steps:
        ax.add_patch(Rectangle((s_.xmin, s_.ymin), s_.xmax - s_.xmin, s_.ymax - s_.ymin, fc="#ecd696", ec="#7d6608", lw=0.6))
    for name, kind, (x0, x1, y0, y1, z0, z1) in sd.stair_nosings(g) + sd.tactile_strips(g):
        ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fc="#343a40" if kind == "nosing" else "#e8ba28", lw=0))
    for gd in guards:
        if gd.kind in ("stair_handrail", "stair_guard", "stair_post"):
            ax.add_patch(Rectangle((gd.xmin, gd.ymin), gd.xmax - gd.xmin, gd.ymax - gd.ymin, fc="#9aa3ab", lw=0))
    lift = g.build_west_lift()
    ax.add_patch(Rectangle((lift.xmin, lift.ymin), lift.xmax - lift.xmin, lift.ymax - lift.ymin, fc="#bfe3ef", ec="#1f6f8b"))
    ax.axhline(g.p.pool_south_y, color="#1f77b4", lw=1.5)
    ax.axhline(g.p.pool_south_y - 0.15, color="#1f77b4", lw=0.8, ls="--")
    ax.annotate("foot -> coping %.2f m, -> pool edge %.2f m" % (el["west_stair_foot_runout_m"], g.p.pool_south_y - flight.ymax),
                (flight.xmax, flight.ymax), xytext=(20, 10), textcoords="offset points", fontsize=8)
    ax.set_xlim(1.8, 5.0)
    ax.set_ylim(2.9, 6.9)
    ax.set_aspect("equal")
    ax.set_title("Plan: tread 0.30, 7 risers, nosings, tactile strips (yellow)")
    ax = axes[1]
    xc = 0.5 * (flight.xmin + flight.xmax)
    for s_ in [landing] + steps:
        ax.add_patch(Rectangle((s_.ymin, s_.zmin), s_.ymax - s_.ymin, s_.zmax - s_.zmin, fc="#ecd696", ec="#7d6608", lw=0.6))
    ys = [flight.ymin - 0.3, flight.ymin, flight.ymax, flight.ymax + 0.3]
    zs = [g.west_stair_rail_z(flight.ymin)] * 2 + [g.west_stair_rail_z(flight.ymax)] * 2
    zs[-1] = flight.zmin + 0.90
    ax.plot(ys, zs, color="#666", lw=2, label="handrail 0.90 above nosings")
    _tier_section(ax, "x", xc, (3.0, 6.6))
    ax.axvline(g.p.pool_south_y, color="#1f77b4", lw=1.5)
    ax.set_xlim(3.0, 6.8)
    ax.set_ylim(-1.3, 1.1)
    ax.set_aspect("equal")
    ax.legend(fontsize=7, loc="upper right")
    ax.set_title("Section x = %.2f: %d x %.1f mm, tread %.2f, 2h+b = %.3f (accepted)" % (
        xc, d["risers"], d["riser_m"] * 1000, d["tread_m"], d["blondel_m"]))
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def main_v5():
    os.makedirs(OUT_DIR, exist_ok=True)
    from detailed_3d_model import export_detailed_3dm, verify_3dm_model

    site = export_detailed_3dm(out_path=os.path.join(OUT_DIR, "liushang_qushui_v2_detailed_jian_v5.3dm"))
    rep = verify_3dm_model(site)
    print("[site]", site, "{}/{} valid".format(rep["valid_object_count"], rep["object_count"]))
    for name, fn in (("lift_shaft_sections_v5.png", draw_shaft_sections), ("west_stair_v5.png", draw_stair_v5),
                     ("lectern_final_v5.png", draw_lectern_closeup)):
        path = os.path.join(OUT_DIR, name)
        fn(path)
        print("[png]", path)


if __name__ == "__main__":
    import sys
    main_v5() if "--v4" not in sys.argv else main()
