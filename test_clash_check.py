# -*- coding: utf-8 -*-
"""Acceptance for TK-7Q4M-R2 item 1 (R6 wording): zero alarms from clash_check under its current rules
(common volume thicker than 3 mm, allowed embedment only within geometric limits) -- not a proof of no intersection."""
import numpy as np
import pytest

rhino3dm = pytest.importorskip("rhino3dm")

import clash_check as cc  # noqa: E402
from pavilion_detail import ShellFrame, ShellRoofParameters, _box  # noqa: E402
from pump_room import MANHOLE_HOIST_CLEARANCE_M, MANHOLE_LID  # noqa: E402


@pytest.fixture(scope="module")
def report():
    return cc.full_report()


def _fmt(rows):
    return ["{} x {} ~{:.3f} m".format(c.a, c.b, c.depth_m) for c in rows]


def test_no_clash_between_pavilions(report):
    assert not report["inter"], _fmt(report["inter"])


def test_no_clash_inside_any_pavilion(report):
    assert not report["intra"], _fmt(report["intra"])


def test_no_clash_with_detailed_site(report):
    assert not report["context"], _fmt(report["context"])
    # R13：已删去独立主展柜，浅水池中不再有任何允许的嵌入。
    assert all(("Footing" in c.a and "SW_Terrace_" in c.b) or (c.a.startswith("WestLift_") and c.b.startswith("Zone_tier"))
               for c in report["allowed"])


def test_no_clash_between_stair_lift_lecterns_and_site(report):
    assert not report["new_site"], _fmt(report["new_site"])
    assert report["counts"][2] >= 7 + 16 + 75   # stair, lift parts, 3 lecterns x 25
    assert report["counts"][1] >= 30  # pump room, terraces, channel, ramp ... are really checked


def test_no_clash_in_kinetic_layer(report):
    # R11: cases, L brackets, carriages, rails and sprockets vs the dry site and each other (t=0);
    # carriage / arm riding the rail is the only allowed embedment, limited to the rail centreline.
    assert not report["track"], _fmt(report["track"])
    riding = report["track_allowed"]
    assert all(c.a.startswith(("GuideRail_", "Sprocket_")) or c.b.startswith(("GuideRail_", "Sprocket_"))
               for c in riding)
    assert riding and all(n.endswith(("_WallCarriage", "_LBracket_Arm_36x60"))
                          for c in riding for n in (c.a, c.b) if n.startswith("Showcase_"))


def test_checker_finds_the_baseline_clash():
    """The 12-03 baseline drove pav 1's NE post through pav 4's glass roof."""
    rep = cc.full_report(baseline=True)
    hits = {(c.a, c.b) for c in rep["inter"]}
    assert ("Pavilion_1_Post_NE", "Pavilion_4_RainGlass") in hits
    # R6 depth = common-volume thickness: the post through the 12 mm glass roof -> ~12 mm
    # (the old plane-distance estimate said 138 mm).  R7 chord depth: the same post also cuts
    # the edge bar of the framed panel R01_C01 (~17.6 mm, the old erosion under-read it as <= 14).
    depth = {(c.a, c.b): c.depth_m for c in rep["inter"]}
    assert depth[("Pavilion_1_Post_NE", "Pavilion_4_RainGlass")] == pytest.approx(0.012, abs=0.002)
    assert max(depth.values()) < 0.03


def test_checker_ignores_touching_and_flags_overlap():
    a = cc.solid_from_part(_box("A", "t", 0, 1, 0, 1, 0, 1), "g1")
    touching = cc.solid_from_part(_box("B", "t", 1, 2, 0, 1, 0, 1), "g2")
    poking = cc.solid_from_part(_box("C", "t", 0.95, 2, 0.2, 0.8, 0.2, 0.8), "g2")
    inside = cc.solid_from_part(_box("D", "t", 0.2, 0.4, 0.2, 0.4, 0.2, 0.4), "g2")
    assert cc.clash(a, touching) is None
    assert cc.clash(a, poking).depth_m == pytest.approx(0.05, abs=0.002)
    assert cc.clash(a, inside).mode == "volume overlap"


@pytest.mark.parametrize("b_box,expect", [
    # Vera TK-V7R2: same cross-section overlapping along one axis -- coplanar side faces
    # cannot cross, centroids lie outside the overlap; formerly returned None.
    ((0.9, 2, 0, 1, 0, 1), 0.100),
    ((0.99, 2, 0, 1, 0, 1), 0.010),
    ((0.996, 2, 0, 1, 0, 1), 0.004),
    # <= contact tolerance (3 mm) is contact by definition, not a clash
    ((0.997, 2, 0, 1, 0, 1), None),
    ((0.998, 2, 0, 1, 0, 1), None),
    # the cases that already worked
    ((0.9, 2, 0.2, 0.8, 0.2, 0.8), 0.100),
    ((0.95, 2, 0.5, 1.5, 0, 1), 0.050),
    ((0, 0.5, 0, 0.5, 0, 0.5), 0.500),          # inside, sharing three faces
    ((0, 1, 0, 1, 0, 1), 1.000),                # identical
])
def test_checker_counterexamples(b_box, expect):
    a = cc.solid_from_part(_box("A", "t", 0, 1, 0, 1, 0, 1), "g1")
    c = cc.clash(a, cc.solid_from_part(_box("B", "t", *b_box), "g2"))
    if expect is None:
        assert c is None
    else:
        assert c is not None and c.depth_m == pytest.approx(expect, abs=0.002)


def test_allowed_embedment_has_geometric_limits():
    terrace = cc.solid_from_part(_box("SW_Terrace_X", "box", 0, 2, 0, 2, -0.30, 0.0), "site")
    ok = cc.solid_from_part(_box("F", "footing", 0.5, 0.7, 0.5, 0.7, -0.30, -0.05), "p")
    proud = cc.solid_from_part(_box("F", "footing", 0.5, 0.7, 0.5, 0.7, -0.30, 0.02), "p")   # pokes through paving
    found, allowed = cc.find_clashes([ok, proud], [terrace])
    assert len(allowed) == 1 and len(found) == 1 and "beyond limit" in found[0].mode
    tier = cc.solid_from_part(_box("Zone_tier2_view", "polygon", 0, 10, 0, 10, -1.65, -0.5), "site")
    stray = cc.solid_from_part(_box("WestLift_x", "box", 6, 7, 6, 7, -1.0, 0.0), "site")     # outside the shaft
    found, allowed = cc.find_clashes([stray], [tier])
    assert not allowed and len(found) == 1



def test_no_main_showcase_and_nothing_else_stands_in_the_pool():
    # R13: the stand-alone main showcase is removed, so the old "plinth in shallow water" rule is gone too:
    # any solid standing in the shallow pool -- including a would-be MainShowcase_Plinth_* -- is a clash.
    assert not any(rule[0].startswith("main showcase") for rule in cc.ALLOWED_RULES)
    assert not any(p.startswith(("MainShowcase_", "Zun_")) for p in cc.NEW_SITE_PREFIXES + cc.INTRA_CHECKED_PREFIXES)
    pool = cc.solid_from_part(_box("Water_Main_Pool_Shallow", "water", 0, 24.6, 6.6, 8.28, -1.5, -1.35), "site")
    plinth = cc.solid_from_part(_box("MainShowcase_Plinth_Basalt", "inkstone", 10.4, 13, 6.95, 7.95, -1.5, -1.4), "s")
    found, allowed = cc.find_clashes([plinth], [pool])
    assert not allowed and [c.a for c in found] == ["MainShowcase_Plinth_Basalt"]


def test_detailed_site_has_no_main_showcase_and_19_clash_free_showcases(report):
    names = [s.name for s in cc.detailed_site_solids()]
    assert not any(n.startswith(("MainShowcase_", "Zun_")) for n in names)
    from liushang_core import ShowcaseTrackModel
    from r8_metrics import default_params
    poses = ShowcaseTrackModel(default_params()).get_all_poses(0)
    assert len(poses) == 19
    assert sorted({n.split("_")[1] for n in names if n.startswith("Showcase_") and n.split("_")[1].isdigit()}, key=int) == [str(i) for i in range(1, 20)]
    assert not report["track"], _fmt(report["track"])

def test_every_pavilion_count_is_checked(report):
    assert sorted(report["by_count"]) == [3, 4, 5]
    for n, row in report["by_count"].items():
        assert row["inter"] == row["intra"] == row["context"] == 0, n


def test_rebuilt_site_solids_match_the_3dm(tmp_path):
    """Every recorded site brep is compared with the brep actually written, in file order
    (nothing skipped by name).  Boxes/prisms: extents of the edges' degree-1 control points.  Cylinders (rebuilt as a
    circumscribed 24-gon): every seam vertex of the real brep lies at radius r on one
    end cap of the recorded axis, and inside the rebuilt prism's bounding box."""
    import detailed_3d_model as dm

    path = str(tmp_path / "site.3dm")
    dm.export_detailed_3dm(out_path=path)
    model = rhino3dm.File3dm.Read(path)
    written = [(o.Attributes.Name, o.Geometry) for o in model.Objects
               if isinstance(o.Geometry, rhino3dm.Brep) and not (o.Attributes.Name or "").startswith("Pavilion_")]
    solids, prims = cc.detailed_site_solids(with_primitives=True)
    assert [n for n, _ in written] == [n for n, _ in prims]
    by_order = [s_ for s_ in solids if s_.kind != "site"][:len(prims)]
    n_cyl = 0
    for (name, brep), (pname, prim), solid in zip(written, prims, by_order):
        pts = np.array([(v.Location.X, v.Location.Y, v.Location.Z) for v in brep.Vertices])
        if prim[0] == "cylinder":
            pa, pb, r = (np.array(prim[1][0]), np.array(prim[1][1]), prim[1][2])
            axis = (pb - pa) / np.linalg.norm(pb - pa)
            for q in pts:
                on_cap = min(abs(np.dot(q - pa, axis)), abs(np.dot(q - pb, axis))) < 1e-6
                radial = np.linalg.norm((q - pa) - np.dot(q - pa, axis) * axis)
                assert on_cap and radial == pytest.approx(r, abs=1e-6), name
                assert np.all(q >= solid.bbox[:3] - 1e-6) and np.all(q <= solid.bbox[3:] + 1e-6), name
            n_cyl += 1
        else:
            # degree-1 edges: their control points are the exact polyline corners (a multi-point arc edge of an
            # xz prism keeps its interior points as control points, not as brep vertices)
            eps = []
            for k in range(len(brep.Edges)):
                c = brep.Edges[k].ToNurbsCurve()
                assert c.Degree == 1, name
                eps += [(c.Points[j].X, c.Points[j].Y, c.Points[j].Z) for j in range(len(c.Points))]
            pts = np.array(eps)
            assert np.allclose(solid.bbox, np.concatenate([pts.min(0), pts.max(0)]), atol=1e-6), name
    # R8: the east bridge's steel cable rails (cylinders) became a stone balustrade (xz prisms)
    n_xz = sum(1 for _, pr in prims if pr[0] == "xz_prism")
    assert len(prims) > 400 and n_cyl > 20 and n_xz > 40


def test_pavilion_1_roof_passes_over_pavilion_4_with_clearance():
    from export_pavilion_detail import build_cluster

    cluster = build_cluster()
    params = ShellRoofParameters()
    f1, f4 = ShellFrame(cluster[0][1], params), ShellFrame(cluster[3][1], params)
    x0, x1 = max(f1.outer[0], f4.outer[0]), min(f1.outer[1], f4.outer[1])
    y0, y1 = max(f1.outer[2], f4.outer[2]), min(f1.outer[3], f4.outer[3])
    assert x1 > x0 and y1 > y0  # the layout overlap is still there
    high4 = max(f4.top(x, y) for x in np.linspace(x0, x1, 25) for y in np.linspace(y0, y1, 25))
    low1 = min(v[2] for p in cluster[0][2] if p.kind not in ("post", "base_plate", "footing", "spout")
               for v in p.vertices if x0 <= v[0] <= x1 and y0 <= v[1] <= y1)
    assert low1 - high4 > 0.05


def test_manhole_lid_keeps_hoist_headroom_and_side_clearance():
    from export_pavilion_detail import build_cluster

    x0, x1, y0, y1, _, z_lid = MANHOLE_LID
    for _, _, parts in build_cluster():
        for p in parts:
            for x, y, z in p.vertices:
                if x0 < x < x1 and y0 < y < y1:
                    assert z - z_lid >= MANHOLE_HOIST_CLEARANCE_M or z < 0.0, p.name


# ---------------------------------------------------------------------------
# R6: Vera TK-V7R2-R1 counterexamples
# ---------------------------------------------------------------------------

def _L_plan(name, z0, z1, tilt_deg=0.0, leg=2.0, t=0.02):
    """Closed L in plan (two 2 m legs, 20 mm wide), extruded z0..z1, optionally tilted."""
    import math
    prof = [(0, 0), (leg, 0), (leg, t), (t, t), (t, leg), (0, leg)]
    s = cc.solid_from_primitive(name, ("polygon", (prof, z0, z1)))
    a = math.radians(tilt_deg)
    R = np.array([[math.cos(a), 0, -math.sin(a)], [0, 1, 0], [math.sin(a), 0, math.cos(a)]])
    return cc._solid(name, "g", "t", s.tris @ R.T)


@pytest.mark.parametrize("tilt", [0.0, 20.0])
def test_slender_l_members_overlapping_100mm_are_reported(tilt):
    import math
    c = cc.clash(_L_plan("A", 0, 0.3, tilt), _L_plan("B", 0.2, 0.5, tilt))
    assert c is not None
    # depth = common-volume thickness = leg width 20 mm (in the tilted case 20 mm / cos)
    assert c.depth_m == pytest.approx(0.02 / math.cos(math.radians(tilt)), abs=0.0025)


def test_slender_l_members_touching_or_2mm_are_contact():
    assert cc.clash(_L_plan("A", 0, 0.3), _L_plan("B", 0.3, 0.6)) is None
    assert cc.clash(_L_plan("A", 0, 0.3), _L_plan("B", 0.298, 0.6)) is None


def test_depth_is_one_measure_thin_slanted_plate():
    """Vera: a 4 mm plate through a box used to report ~282 mm (plane distances)."""
    import math
    plate = cc.solid_from_part(_box("P", "t", -0.5, 0.5, -0.5, 0.5, -0.002, 0.002), "g")
    a = math.radians(30)
    R = np.array([[math.cos(a), 0, -math.sin(a)], [0, 1, 0], [math.sin(a), 0, math.cos(a)]])
    plate = cc._solid("P", "g", "t", plate.tris @ R.T)
    box = cc.solid_from_part(_box("B", "t", -0.2, 0.2, -0.2, 0.2, -0.2, 0.2), "g2")
    c = cc.clash(plate, box)
    assert c is not None and c.depth_m < 0.008


def test_footing_beyond_terrace_edge_is_not_allowed():
    terrace = cc.solid_from_part(_box("SW_Terrace_X", "box", 0, 2, 0, 2, -0.30, 0.0), "site")
    inside = cc.solid_from_part(_box("F1", "footing", 0.5, 0.7, 0.5, 0.7, -0.30, -0.05), "p")
    over = cc.solid_from_part(_box("F2", "footing", 1.85, 2.05, 0.5, 0.7, -0.30, -0.05), "p")   # 50 mm out
    found, allowed = cc.find_clashes([inside, over], [terrace])
    assert [c.a for c in allowed] == ["F1"]
    assert [c.a for c in found] == ["F2"] and "outside the terrace fill" in found[0].mode


def test_footing_bridging_a_gap_between_terrace_pieces_is_not_allowed():
    """Vera R2: two terrace pieces with a 200 mm gap; a footing spanning it has all four
    corners supported but its middle over nothing."""
    t1 = cc.solid_from_part(_box("SW_Terrace_A", "box", 0, 1.0, 0, 2, -0.30, 0.0), "site")
    t2 = cc.solid_from_part(_box("SW_Terrace_B", "box", 1.2, 2.2, 0, 2, -0.30, 0.0), "site")
    span = cc.solid_from_part(_box("F", "footing", 0.9, 1.3, 0.5, 0.8, -0.30, -0.05), "p")
    found, allowed = cc.find_clashes([span], [t1, t2])
    assert not allowed and found and all("outside the terrace fill" in c.mode for c in found)


def test_lift_box_through_the_platform_travel_is_a_clash():
    """Vera: a box filling the platform projection through the travel, 700 mm into
    tier 2, used to pass the lift rule.  There is no lift rule any more."""
    from liushang_core import WEST_LIFT
    x0, x1 = WEST_LIFT["x"]
    y0, y1 = WEST_LIFT["y"]
    tier2 = cc.solid_from_primitive("Zone_tier2_view", ("box", (x0 - 1, x1 + 1, y0 - 1, 4.6, -1.65, -0.5)))
    fill = cc.solid_from_part(_box("WestLift_test_fill", "box", x0 + 0.1, x1 - 0.1, y0 + 0.1, y1 - 0.1, -1.2, 1.1), "site")
    found, allowed = cc.find_clashes([fill], [tier2])
    assert not allowed and len(found) == 1 and found[0].depth_m > 0.6


def test_large_cylinder_proxy_does_not_over_report_beyond_tolerance():
    """Vera: r = 446.25 mm with 24 sides over-reported 3.85 mm; a box 0.5 mm off the true
    surface was reported at 5.9 mm.  Sides now adapt so the excess is <= 1 mm."""
    r = 0.44625
    assert cc.cylinder_sides(r) >= 47 and cc.cylinder_excess(r) <= 0.001 + 1e-9
    cyl = cc.solid_from_primitive("C", ("cylinder", ((0, 0, 0), (0, 0, 0.2), r)))
    box = cc.solid_from_part(_box("B", "t", r + 0.0005, r + 0.3, -0.1, 0.1, 0.0, 0.2), "g")
    assert cc.clash(cyl, box) is None
    deep = cc.solid_from_part(_box("B2", "t", r - 0.02, r + 0.3, -0.1, 0.1, 0.0, 0.2), "g")
    assert cc.clash(cyl, deep) is not None


def test_lift_shaft_clear_volume(report):
    assert report["lift_clearance"] == []


def test_uncut_terraces_would_fill_the_shaft(monkeypatch):
    """Diana / Vera R1: in v4 the tier prisms filled the shaft.  Re-create that state and the
    clearance check must see it."""
    import detailed_3d_model as dm
    monkeypatch.setattr(dm, "polygon_minus_rect", lambda poly, rect: [poly])
    site = cc.detailed_site_solids()
    clear = cc.lift_clear_volume()
    inside_ok = ("WestLift_升降平台台面",)
    found, _ = cc.find_clashes([clear], [s for s in site if not s.name.startswith(inside_ok)])
    assert {c.b.split("_")[0] + "_" + c.b.split("_")[1] for c in found} >= {"Zone_tier2", "Zone_tier1"}


# ---------------------------------------------------------------------------
# R6: Vera TK-V7R2-R2 counterexamples
# ---------------------------------------------------------------------------

def _square_ring(name, z0, z1, side=2.0, w=0.03):
    """One closed square ring (2 m side, 30 mm wall), a single solid."""
    from pavilion_detail import _loft
    loops = []
    for cx, cy, sx, sy in ((0, 0, 1, 1), (side, 0, -1, 1), (side, side, -1, -1), (0, side, 1, -1)):
        loops.append([(cx, cy, z0), (cx + sx * w, cy + sy * w, z0), (cx + sx * w, cy + sy * w, z1), (cx, cy, z1)])
    return cc.solid_from_part(_loft(name, "t", loops, closed=True), "g")


def test_square_rings_overlapping_4p4mm_are_reported():
    """Vera R2: two closed square rings overlapping 4.4 mm vertically were missed (only the
    tol offset was tried before skipping the other seeds)."""
    c = cc.clash(_square_ring("A", 0, 0.1), _square_ring("B", 0.1 - 0.0044, 0.2))
    assert c is not None and c.depth_m == pytest.approx(0.0044, abs=0.0005)
    assert cc.clash(_square_ring("A", 0, 0.1), _square_ring("B", 0.098, 0.2)) is None      # 2 mm: contact


def test_erosion_is_monotonic_on_a_plate_with_a_hole():
    """Vera R2: end-point probes passed at 10 mm, failed at 30, passed at 60 next to a hole."""
    plate = _square_ring("P", 0, 0.05, side=0.30, w=0.10)        # 300 mm plate with a 100 mm hole
    host = cc.solid_from_part(_box("H", "t", -1, 1, -1, 1, -1, 1), "g")
    pt = np.array([[0.05, 0.15, 0.025]])                          # in the plate, 50 mm from the hole edge
    results = [len(cc._inside_both_eroded(plate, host, pt, r)) > 0 for r in (0.01, 0.03, 0.06, 0.12)]
    assert results == sorted(results, reverse=True)               # once False, stays False


@pytest.mark.parametrize("thick", [0.0028, 0.004])
def test_slanted_plate_depth_is_its_thickness(thick):
    """Vera R2: a 30 deg 2.8 mm plate read 3.19 mm (axis probes); a thin member that pierces
    a solid is a clash in its own right, with its true thickness."""
    import math
    plate = cc.solid_from_part(_box("P", "t", -0.5, 0.5, -0.5, 0.5, -thick / 2, thick / 2), "g")
    a = math.radians(30)
    R = np.array([[math.cos(a), 0, -math.sin(a)], [0, 1, 0], [math.sin(a), 0, math.cos(a)]])
    plate = cc._solid("P", "g", "t", plate.tris @ R.T)
    box = cc.solid_from_part(_box("B", "t", -0.2, 0.2, -0.2, 0.2, -0.2, 0.2), "g2")
    c = cc.clash(plate, box)
    assert c is not None and c.depth_m == pytest.approx(thick, abs=0.0005)
    if thick < cc.CONTACT_TOL_M:
        assert "thin member" in c.mode


# ---------------------------------------------------------------------------
# R7: Vera TK-V7R2-R3 counterexamples
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("d", [0.00303, 0.0031, 0.0035])
def test_square_rings_overlapping_just_over_3mm_are_reported(d):
    """Vera R3: the same 30 mm-wall rings overlapping 3.03 mm vertically were missed (a seed had
    to sit >= 1.5 mm from both faces).  Depth is now the chord through any seed in the overlap."""
    c = cc.clash(_square_ring("A", 0, 0.1), _square_ring("B", 0.1 - d, 0.2))
    assert c is not None and c.depth_m == pytest.approx(d, abs=0.0002)
    assert cc.clash(_square_ring("A", 0, 0.1), _square_ring("B", 0.1 - 0.0029, 0.2)) is None


def test_probe_is_monotonic_next_to_a_narrow_hole():
    """Vera R3: probes at 4 discrete positions jumped a hole -- pass at 8 mm, fail at 16, pass at
    80.  Exit distances along the whole segment: once False, False for every larger r."""
    plate = _square_ring("P", 0, 0.05, side=0.30, w=0.145)       # 300 mm plate, 10 mm hole at its centre
    host = cc.solid_from_part(_box("H", "t", -1, 1, -1, 1, -1, 1), "g")
    pt = np.array([[0.10, 0.15, 0.025]])                          # 45 mm from the hole along +x
    rs = [0.002 * k for k in range(1, 60)]
    res = [len(cc._inside_both_eroded(plate, host, pt, r)) > 0 for r in rs]
    assert res == sorted(res, reverse=True)
    assert res[rs.index(0.008)] and not any(len(cc._inside_both_eroded(plate, host, pt, r)) for r in (0.05, 0.08))


def test_footing_over_a_120mm_gap_is_not_allowed():
    """Vera R3: a 1 m footing across an unsupported strip x = 0.09-0.21 passed the 5 x 5 grid."""
    t1 = cc.solid_from_part(_box("SW_Terrace_A", "box", -1.0, 0.09, 0, 2, -0.30, 0.0), "site")
    t2 = cc.solid_from_part(_box("SW_Terrace_B", "box", 0.21, 2.0, 0, 2, -0.30, 0.0), "site")
    f = cc.solid_from_part(_box("F", "footing", -0.5, 0.5, 0.5, 1.5, -0.30, -0.05), "p")
    found, allowed = cc.find_clashes([f], [t1, t2])
    assert not allowed and found and all("outside the terrace fill" in c.mode for c in found)
    # abutting pieces (no gap) still carry it
    t3 = cc.solid_from_part(_box("SW_Terrace_C", "box", 0.09, 2.0, 0, 2, -0.30, 0.0), "site")
    found, allowed = cc.find_clashes([f], [t1, t3])
    assert not found and len(allowed) == 2


def test_cli_wording_is_heuristic_and_honest(capsys):
    cc._print({"counts": (0, 0, 0), "by_count": {}, "inter": [], "intra": [], "context": [], "new_site": [],
               "lift_clearance": [], "allowed": []}, "t")
    out = capsys.readouterr().out
    assert "目标判据" in out and "启发式近似" in out and "窄于 20 mm" in out and "法向" in out
    assert "按当前规则自检零报警" not in out
