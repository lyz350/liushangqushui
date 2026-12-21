"""TK-7Q4M-R10. Recompute design limits and read back actual model and Web faces."""
from dataclasses import replace
import json
import math
from pathlib import Path

import numpy as np
import pytest
import rhino3dm
from shapely.geometry import LineString, Point, Polygon, box

import channel_banks as banks
import clash_check
import liushang_core as core
import noise_control as noise
import r10_checks
from r8_metrics import default_params
import stone_bridge as bridge
import water_detail
import zfight_check


P = default_params()
WEB = "web_threejs/public/scene_data.json"


@pytest.fixture(scope="module")
def solids():
    return clash_check.detailed_site_solids(params=P)


def test_three_grades_and_actual_submergence():
    tr = core.ShowcaseTrackModel(P)
    poses = tr.get_all_poses()
    assert "".join(q.grade for q in poses) == "MSML"*4+"MSM"
    assert tr.perimeter_m/len(poses) == pytest.approx(2.46309, abs=1e-5)
    report = core.DualPeriodEvaluator(P).evaluate_all("test")["kinematics"]
    # R11: the case loop is unchanged; the 1.26 m trench is sized by the lowered rail hardware,
    # so each case now clears the floor by 0.61 m more than in R10b (S .09/M .05/L .03 at 0.65 m).
    for grade, width, height, margin in [("S", .60, .26, .70), ("M", .80, .34, .66), ("L", 1.04, .38, .64)]:
        assert tr.case_size(grade) == (width, .44, height)
        assert 1.41 - P.depth_down_m - height/2 - .08 == pytest.approx(margin)
        assert report["margin_by_grade_m"][grade] == pytest.approx(margin)
    assert report["reading_dwell_sec"] == 75 and report["submergence_margin_m"] == .03
    assert report["case_required_depth_m"] == .77
    # 下程滑车 / 链轮罩底 -2.65 + 0.08 余量 -> 水面下 1.38 m，槽底 -2.76 留 0.03。
    assert report["required_submergence_depth_m"] == report["hardware_required_depth_m"] == 1.38
    assert report["grade_counts"] == {"S": 5, "M": 10, "L": 4}


def test_whole_lap_clearance_including_turns(solids):
    # Pairwise minima include all 171 pairs, both semicircles and the period wrap.
    # R11: every showcase is case + wall carriage + L bracket (arm + post), all 171 pairs.
    report = r10_checks.survey_track(P, solids)
    assert report["samples"] >= 4680
    assert report["assembly_parts"] == ["Case", "WallCarriage", "LBracket_Arm_36x60", "LBracket_Post_36x80"]
    assert report["case_adjacent_m"] >= .30 and report["case_pair_min_m"] >= .30
    # Binding pair: upper-run arm underside -1.55 over the lower-run L case top -1.66.
    assert report["pair_min_by_parts_m"]["Case vs LBracket_Arm_36x60"] == pytest.approx(.11)
    assert report["pair_min_m"] == pytest.approx(.11)
    assert report["continuous_pair_lower_bound_m"] >= .10
    parts = report["static_by_part_m"]
    assert parts["Case"] >= .050 and parts["LBracket_Arm_36x60"] >= .050
    # R12: carriage moved 20 mm south (still 80 mm deep); north face to the north liner is a
    # 30 mm running / service gap (R11: 10 mm), >= 25 mm even after the half-stride sampling bound.
    # Rail / sprocket riding is excluded by design.
    assert core.ShowcaseTrackModel.CARRIAGE_Y == (.11, .03)
    assert parts["WallCarriage"] == pytest.approx(.03)
    assert report["static_m"]["Trench_Liner_NorthWall"] == pytest.approx(.03)
    assert report["continuous_static_lower_bound_m"] >= .025 - 1e-9
    assert report["static_m"]["Cascade_Water_Nappe_3"] == pytest.approx(.0553, abs=.0001)
    tr = core.ShowcaseTrackModel(P)
    floor = "Pool_North_Rail_Trench_%.2fm" % tr.trench_floor_z
    assert report["static_m"][floor] == pytest.approx(.11)
    for key in ("ServiceDeck", "DN250", "Trench_Liner_WestWall", "Trench_Liner_EastWall",
                "Trench_Liner_SouthStep", "Cascade_Water_Nappe_3", "ToothPlate_3_Axle",
                floor, "Cascade_Weir_StainlessLip_3"):
        assert report["static_m"][key] >= .0199, key
    # Measured hardware tops: rails, sprockets, carriages and arms >= 50 mm under the water line.
    tops = report["hardware_top_z"]
    for key in ("GuideRail", "Sprocket", "WallCarriage", "LBracket_Arm_36x60"):
        assert tops[key] <= P.pool_water_z - .05 + 1e-9, key
    assert tops["Sprocket"] == tops["WallCarriage"] == pytest.approx(-1.44)
    assert min(report["hardware_bottom_z"].values()) == pytest.approx(-2.65)
    # DN250: clear of liners / rails / sprockets; sloped run stays under the 0.15 m trench slab.
    assert min(report["dn250_static_m"].values()) >= .05
    assert report["dn250_crown_below_trench_slab_m"] >= .05 - .002
    assert report["sweep_box_m"] == pytest.approx([.38, 8.43, -2.04, 24.22, 8.87, -.61])
    assert report["assembly_sweep_box_m"] == pytest.approx([.38, 8.43, -2.65, 24.22, 10.63, -.61])


def test_l_bracket_parts_touch_and_follow_case_height(solids):
    tr = core.ShowcaseTrackModel(P)
    by = {s.name: s for s in solids}
    for pose in tr.get_all_poses():
        tag = "Showcase_%d_%s_" % (pose.index + 1, pose.phase)
        car, arm, post = (by[tag + k].bbox for k in ("WallCarriage", "LBracket_Arm_36x60", "LBracket_Post_36x80"))
        base = by[tag + "Frame_BotBase"].bbox
        assert post[5] == pytest.approx(base[2]) == pytest.approx(pose.center.z - pose.size[2] / 2)
        assert post[2] == pytest.approx(arm[5]) and arm[4] == pytest.approx(car[1])
        assert .5 * (car[2] + car[5]) == pytest.approx(pose.center.z - P.bracket_drop_m)
        assert "%s%s" % (tag, "KnifeArm_80x30mm") not in by
    off = by["Showcase_1_upper_drift_WallCarriage"]
    shifted = off._replace(bbox=off.bbox + np.array([0, 0, .05, 0, 0, .05]))
    rail = by["GuideRail_Upper_Web"]
    assert clash_check._riding(off, rail, .003, ()) is None
    assert "off the rail" in clash_check._riding(shifted, rail, .003, ())


def test_hidden_return_passes_under_the_deeper_trench():
    pipe = core.WaterLoopModel(P, core.SiteGeometryBuilder(P)).get_hidden_return_polyline()
    tr = core.ShowcaseTrackModel(P)
    slab = tr.trench_floor_z - .15
    a, b = pipe[1], pipe[2]
    t = (a.y - tr.trench_south_y) / (a.y - b.y)
    crown = a.z + t * (b.z - a.z) + .125
    assert crown <= slab - .05 + 1e-9
    # R10b 0.65 m trench keeps its original -0.50 node (unchanged hydraulics there).
    old = replace(P, pool_trench_depth_m=.65)
    assert core.WaterLoopModel(old, core.SiteGeometryBuilder(old)).get_hidden_return_polyline()[1].z == pytest.approx(-2.65)


def test_main_showcase_geometry_clearances_and_rays(solids):
    """R12: the tripod zun is replaced by a column-bay main showcase (MainShowcase_*)."""
    from zun_display import levels
    assert not any(s.name.startswith("Zun_") for s in solids)
    parts = {s.name[len("MainShowcase_"):]: s for s in solids if s.name.startswith("MainShowcase_")}
    assert len(parts) == 19
    lv = levels(P)
    # Plinth spans exactly one colonnade bay, between column axes 10.40 and 13.00.
    base, dais = parts["Plinth_Basalt"].bbox, parts["Plinth_Dais"].bbox
    cols = [i * P.column_spacing for i in range(P.colonnade_columns)]
    assert base[0] == pytest.approx(cols[4]) and base[3] == pytest.approx(cols[5])
    assert P.zun_x == pytest.approx(.5 * (cols[4] + cols[5]))
    assert base[2] == pytest.approx(P.pool_bottom_z) and base[5] == pytest.approx(P.pool_water_z - .05)
    assert dais[2] == pytest.approx(base[5]) and dais[5] == pytest.approx(P.pool_water_z + .10)
    top = max(q.bbox[5] for q in parts.values())
    assert top == pytest.approx(lv["top"]) == pytest.approx(-.66)
    case = parts["Frame_Base"].bbox
    assert (case[3] - case[0], case[4] - case[1]) == pytest.approx((1.80, .60))
    # Every part sits within the plinth footprint and nothing but the plinth is below the water line.
    for name, q in parts.items():
        assert base[0] - 1e-9 <= q.bbox[0] and q.bbox[3] <= base[3] + 1e-9, name
        assert base[1] - 1e-9 <= q.bbox[1] and q.bbox[4] <= base[4] + 1e-9, name
        if not name.startswith("Plinth_"):
            assert q.bbox[2] >= P.pool_water_z + .10 - 1e-9, name
    tr = core.ShowcaseTrackModel(P)
    assert base[1] - P.pool_south_y == pytest.approx(.35)
    assert tr.trench_south_y - base[4] == pytest.approx(.33)
    assert tr.showcase_y - P.showcase_depth_y / 2 - base[4] == pytest.approx(.48)
    result = r10_checks.survey_zun(P, solids)
    selected, pool_axis = result["candidates"]
    assert selected["tag"] == "column_bay" and pool_axis["x"] == pytest.approx(tr.x_center)
    assert selected["cascade_clear"] and selected["bridge_no_loss"]
    assert selected["bridge_groups"] == 3*3*7
    assert selected["bridge"] == result["no_main_showcase"] == dict(stand=.140, seat=.114, child=.114)
    # Top -0.66 stays under the sightlines to the upper run: no part (glass included) occludes it.
    assert all(v == 0 for v in selected["upper_run_occluded_span_m"].values())
    assert selected["road"]["rays_clear_pct"] == 100.
    # From tier 1 (1.70 m off) the 30 mm south top rail crosses the middle row of the 3 x 3 points.
    assert selected["tier1"]["rays_clear_pct"] == pytest.approx(66.7)
    assert selected["tier1"]["angle_deg"] == pytest.approx(42.4)

def test_banks_and_physical_plan_parity():
    stones, wet, axis = banks.profiles(P, 2.)
    assert len(stones) == 7
    assert all(7.0 <= x <= 31.05+1e-8 and .6-1e-9 <= y <= 2.6 for shape in stones for x, y in shape)
    # The final south-bank nose shares x with the bridge, but not y.
    envelope = box(28.02, 5.86, 34.50, 7.43)
    assert min(Polygon(shape).distance(envelope) for shape in stones) > 3.
    assert all(min(abs(y-.6) for x, y in shape) < 1e-6 if not i%2
               else min(abs(y-2.6) for x, y in shape) < 1e-6 for i, shape in enumerate(stones))
    assert min(hi-lo for _, lo, hi, _ in banks.sections(P, 2.)) == pytest.approx(1.18)
    assert Polygon(wet).is_valid and Polygon(wet).area == pytest.approx(54.-8.61)
    assert Polygon(wet).covers(LineString(axis))
    assert all(Polygon(wet).intersection(Polygon(s)).area < 1e-8 for s in stones)
    assert banks.survey(P, 2.)["approach_m"] == pytest.approx(4.95)
    for w in (1., 1.05, 1.20, 1.60, 2.):
        assert banks.survey(P, w)["min_width_m"] >= 1.-1e-9
    on = core.DualPeriodEvaluator(P).evaluate_all("on")
    off = core.DualPeriodEvaluator(replace(P, curved_banks=False)).evaluate_all("off")
    for row in (on, off):
        assert row["ledger"]["sum_of_8_zones_m2"] == 426.72
        assert row["ledger"]["ledger_error_m2"] == 0.
        assert row["ledger"]["net_walkable_viewing_m2"] == 119.02
        assert row["elements"]["cascade_unobstructed"]
    assert on["ledger"]["channel_water_area_m2"] == 70.07
    assert on["composite_score"] < off["composite_score"]
    assert on["hydraulics"]["visible_length_m"] == 68.55
    assert off["hydraulics"]["visible_length_m"] == 67.62
    # R11: DN250 now drops under the 1.26 m trench slab (hidden 13.11 -> 13.97 m), 83.95 -> 83.07.
    assert on["hydraulics"]["visible_ratio_pct"] == 83.07


def test_headwater_and_continuous_edges():
    # Test the actual extruded curb footprints, separately from the tabulated freeboard.
    from shapely import union_all
    rims = {k: box(xa, ya, xb, yb) for k, (xa, xb, ya, yb, zb, zt) in water_detail.curbs(P)
            if zb <= -.15 and zt >= .05}
    rim = union_all(list(rims.values())).buffer(1e-7)
    for a, b in [((6., .6), (6., 2.6)), ((6., .6), (33., .6)), ((6., 2.6), (31., 2.6)),
                 ((33., .6), (33., 7.55)), ((31., 2.6), (31., 7.43))]:
        assert rim.covers(LineString([a, b]))
    rows = noise.operating_points(P)
    for row in rows:
        assert row["no_spill"] and min(row["edge_clearance_m"].values()) >= .02
        assert row["curb_freeboard_m"] == pytest.approx(.05-row["head_z"])
        assert row["head_rise_m"] == pytest.approx(sum(row[k] for k in (
            "bend_loss_m", "transition_loss_m", "friction_m")), abs=2e-6)
        assert 0 < row["channel_velocity_mps"] < row["throat_velocity_mps"]
        assert row["froude"] < 1 and row["assumed_continuous"] and row["sheet_mm"] < row["head_mm"]
        assert row["channel_time_s"] == pytest.approx(row["south_time_s"]+row["east_time_s"], abs=.01)
    for row in rows:
        geo = row["geometry_check"]
        assert geo["channel_m2"] == pytest.approx(27*2 + 4.95*2 - 8.61)
        assert geo["basins_m2"] == pytest.approx(2*(2.68+2*2.60))
        assert geo["plan_axis_m"] == pytest.approx(65.502, abs=.001)
        assert geo["channel_s_range"][0] < geo["channel_s_range"][1]
    assert rows[-1]["geometry_check"]["drainback_upper_m3"] < 9.8
    assert rows[-1]["bare_paving_behind_return_m"] < 0
    assert rows[-1]["head_rise_m"] == pytest.approx(.020742)
    assert rows[-1]["curb_freeboard_m"] == pytest.approx(.029258)


def test_full_rail_as_built():
    frame = bridge.BridgeFrame(P)
    assert P.east_bridge_rail == "full"
    # Front edge of each tread, not the mean stair height.
    for side, steps in (("W", frame.west_steps()), ("E", frame.east_steps())):
        for _, args in steps:
            assert frame.line_z(args[0 if side == "W" else 1]) == pytest.approx(args[-1])
    parts = bridge.balustrade_parts(frame)
    for side in ("S", "N"):
        posts, short = [], []
        for part in parts:
            if part.shape != "xz" or "_"+side+"_" not in part.name:
                continue
            poly, y0, y1 = part.args
            xa, xb = poly[0][0], poly[1][0]
            if "_Post_" in part.name or "_Baluster_" in part.name:
                (posts if "_Post_" in part.name else short).append((xa, xb))
            if "_Post_" in part.name or "_Xunzhang_" in part.name:
                assert min(z-frame.line_z(x) for x, z in poly[2:]) >= 1.10-1e-8
            if "_Panel_" in part.name or "_Post_" in part.name:
                assert max(abs(z-frame.line_z(x)) for x, z in poly[:2]) < 1e-8
            if "_Baluster_" in part.name:
                assert y1-y0 == pytest.approx(.08)
                assert min(z-frame.line_z(x) for x, z in poly) == pytest.approx(.50)
                assert max(z-frame.line_z(x) for x, z in poly) == pytest.approx(.98)
        pieces = sorted(posts+short)
        assert (pieces[0][0], pieces[-1][1]) == pytest.approx((28.02, 34.50))
        assert len(posts) == 7 and len(short) == 31
        assert max(b[0]-a[1] for a, b in zip(pieces, pieces[1:])) < .11
    assert min(bridge.bay_heights(bridge.BridgeFrame(replace(P, east_bridge_rail="low_span")))) == .65
    assert not any("Drum" in part.name for part in parts)
    measured = bridge.guard_measurements(frame)
    assert set(measured) == {"N", "S"}
    for values in measured.values():
        assert values["min_guard_m"] == pytest.approx(1.10)
        assert values["max_opening_m"] == pytest.approx(.085714, abs=1e-6)
        assert values["max_bottom_gap_m"] == values["max_base_break_m"] == 0.
        assert values["min_solid_panel_top_m"] > .45
        assert values["max_guard_or_cheek_width_m"] < .22


def test_v4_from_tier1_sees_each_sheet_lip_basin_and_emergence(solids):
    import detailed_3d_model as dm
    import sightlines as sl
    name, eye, target, lens = dm.V4_VIEW
    assert dm.PUBLIC_VIEWS[3] == dm.V4_VIEW
    assert dm.BRIDGE_RAIL_COMPARE_VIEW not in dm.PUBLIC_VIEWS
    tier = next(z for z in core.SiteGeometryBuilder(P).build_zones() if z.key == "tier1_view")
    assert tier.contains_xy(*eye[:2]) and eye[2] == pytest.approx(tier.elevation_z + 1.60)
    report = sl.cascade_view(dm.V4_VIEW, P, solids)
    samples = report["samples"]
    for i in range(1, 4):
        for key in ("basin_", "lip_", "nappe_", "sheet_3dm_", "sheet_web_"):
            counts = samples[key + str(i)]
            assert counts["in_frame"] == counts["total"]
            assert counts["visible"] > counts["total"]/2
    assert samples["waterline"]["visible"] == 1 and samples["emergence"]["visible"] > 0
    assert report["crossing_xyz_m"] == pytest.approx((23.6994044, 8.65, -1.35))
    assert report["samples"] == json.loads(Path("_out/r8_metrics_v6.json").read_text("utf8"))["v4"]["samples"]
    scene = json.loads(Path(WEB).read_text("utf8"))
    assert scene["views"][3] == dict(name=name, eye=list(eye), target=list(target), lens_mm=lens)
    assert scene["bridge"]["rail_report"]["as_built"] == bridge.guard_measurements(bridge.BridgeFrame(P))
    assert f'source: "{name}"' in Path("web_threejs/src/camera/views.ts").read_text("utf8")
    doc = rhino3dm.File3dm.Read("liushang_qushui_v2_detailed.3dm")
    view = next(v for v in doc.NamedViews if v.Name == name)
    assert view.Viewport.CameraLocation.DistanceTo(rhino3dm.Point3d(*eye)) < 1e-6
    assert view.Viewport.TargetPoint.DistanceTo(rhino3dm.Point3d(*target)) < 1e-6
    assert view.Viewport.Camera35mmLensLength == pytest.approx(lens)
    frustum = view.Viewport.GetFrustum()
    assert frustum["right"]/frustum["top"] == pytest.approx(16/9)
    assert dm.BRIDGE_RAIL_COMPARE_VIEW[0] in {v.Name for v in doc.NamedViews}


def _mics(n, water, k=1.):
    return 10*math.log10(10**(n/10)+k*10**(water/10)), water


def test_energy_difference_input_guard_and_noise_target():
    for k in (.1, .5, 1., 2.):
        assert noise.differential(*_mics(59., 58., k), k) == pytest.approx(59)
    for a, b in ((None, 50), (51., float("nan")), (56, 56.1), (56, 55.8), (56, 56)):
        assert noise.differential(a, b) is None
    assert noise.target(59) == (56., 59.)
    sampled = [noise.steady(P, n) for n in np.arange(45, 75.01, .1)]
    for k in ("gear", "flow_m3h", "water_dba", "teeth"):
        assert [r[k] for r in sampled] == sorted(r[k] for r in sampled)
    for n in (54., 59., 61., 61.2, 61.3, 70.):
        r = noise.steady(P, n)
        assert r["teeth"] == (n > 61.2 and r["gear"] == 3)
        for v in r["listeners"].values():
            assert v["in_band"] == (0 <= v["margin_db"] <= 3.)
    assert not noise.steady(replace(P, tooth_plate_enabled=False), 70)["teeth"]
    assert noise.water_level(P, 216) == pytest.approx(58.2)
    assert noise.water_level(P, 216)-noise.water_level(P, 130) == pytest.approx(10*math.log10(216/130))
    assert noise.water_level(P, 130, True) == noise.water_level(P, 130)


def test_switch_hysteresis_dwell_and_rolling_cap():
    assert noise.request(P, 58.1, 1) == 1 and noise.request(P, 58.1, 2) == 2
    assert noise.request(P, 59.2, 2) == 2 and noise.request(P, 59.2, 3) == 3
    ctrl = noise.Controller(P)
    assert ctrl.tick(0, *_mics(55, 55)) == (1, False, False)
    for m in range(1, 10):
        assert ctrl.tick(m, *_mics(65, 55)) == (1, False, False)
    assert ctrl.tick(10, *_mics(65, 55)) == (3, True, False)
    assert ctrl.tick(11, *_mics(61, 55)) == (3, False, False)
    assert ctrl.tick(12, *_mics(65, 55)) == (3, False, False)  # re-arm delay
    assert ctrl.tick(20, *_mics(65, 55)) == (3, True, False)
    capped = noise.Controller(replace(P, min_dwell_min=1))
    events = []
    for m in range(151):
        old = capped.gear
        gear, _, failed = capped.tick(m, *_mics(65 if m % 2 else 55, 55))
        assert not failed
        if old and gear != old:
            events.append(m)
        assert sum(m-60 < t <= m for t in events) <= 6
    assert events[:7] == [1, 2, 3, 4, 5, 6, 61]


def test_failed_mic_and_persistent_bias_latch_schedule_only():
    c = noise.Controller(P)
    assert c.tick(0, None, 55.) == (noise.feedforward(0), False, True)
    assert c.tick(500, *_mics(69, 55)) == (noise.feedforward(500), False, True)
    c = noise.Controller(P)
    for m in range(29):
        assert c.tick(m, *_mics(65, 56), 5.01) == (3, True, False)
    assert c.tick(29, *_mics(65, 56), -5.01) == (1, False, True)
    c = noise.Controller(P)
    for m in range(40):
        assert not c.tick(m, *_mics(65, 56), 5 if m == 20 else 6)[2]


def test_daily_operation_and_assumed_pump_intersection():
    rows = noise.operating_points(P)
    assert [r["flow_m3h"] for r in rows] == [130, 173, 216]
    for r in rows:
        assert r["clean_ok"] and r["shutoff_m"] > 1.35
        fitted = 4*(r["frequency_hz"]/50)**2 - 1.4*(r["flow_m3h"]/216)**2
        assert fitted == pytest.approx(r["total_head_m"], abs=.002)
        assert 0 < r["shaft_kw"] < r["electric_kw"] < 3.
    assert [r["dirty_ok"] for r in rows] == [True, True, False]
    day = noise.daily_simulation(P, trace=True)
    assert len(day["trace"]) == sum(day["minutes"]) == 1440
    assert day["switches"] == 20 and day["plate_cycles"] == 9
    assert sum(r[3] for r in day["trace"]) == day["plate_minutes"]
    assert all(not failed and (not plate or gear == 3 and n > 61.2)
               for minute, n, gear, plate, level, failed in day["trace"])
    assert day["kwh"] == round(sum(r["electric_kw"]*m/60 for r, m in zip(rows, day["minutes"])), 2)
    assert day["kwh"] < day["fixed_kwh"] == 56.86  # R11 longer DN250 drop (R10b 56.71)
    assert day["in_band_pct"]["tier1"] > day["fixed_in_band_pct"]["tier1"]
    assert day["in_band_pct"]["reading"] == day["in_band_pct"]["tier2"] == 0


@pytest.mark.parametrize("path", ["liushang_qushui_v2.3dm", "liushang_qushui_v2_detailed.3dm", WEB,
                                  "_out/liushang_qushui_v2_detailed_jian_v6_opt_bamboo_double.3dm"])
def test_coplanar_visible_faces_in_exports(path):
    assert not zfight_check.scan(path)


def test_plane_checker_area_orientation_and_union():
    def face(name, mat, w, sign=1, z=-.50):
        return name, mat, [(0, 0, z), (w, 0, z), (w, 1, z), (0, 1, z)], (0, 0, sign)
    top = face("Basin", "water", 1)
    for other in (face("Bed", "stone", .01), face("Floor", "stone", 1, -1),
                  face("Plate", "metal", 1, z=-.51), face("Pool", "water", 1)):
        assert not list(zfight_check.overlaps([top, other]))
    assert len(list(zfight_check.overlaps([top, face("Zone", "granite", .0101)]))) == 1
    a, b, c, d = face("test", "metal", .015)[2]
    mesh = [("Mesh", "metal", t, None) for t in [(a, b, c), (a, c, d)]]
    assert list(zfight_check.overlaps([top]+mesh))[0][0] == .015
    # vertical and oblique coplanar faces use their real 3D area
    for normal in ((1, 0, 0), (1/math.sqrt(2), 0, 1/math.sqrt(2))):
        tri = [(0, 0, 0), (0, 1, 0), (-normal[2], 0, normal[0])]
        assert list(zfight_check.overlaps([("A", "a", tri, None), ("B", "b", tri, normal)]))[0][0] == .5


def test_models_and_web_export_content():
    model = rhino3dm.File3dm.Read("liushang_qushui_v2_detailed.3dm")
    objects = {o.Attributes.Name: o for o in model.Objects}
    assert all(isinstance(objects["MainShowcase_"+n].Geometry, rhino3dm.Mesh)
               for n in ("Plinth_Basalt", "Plinth_Dais", "Frame_Base", "Glass_Top", "Bronze_FangZun"))
    assert not any(name.startswith("Zun_") for name in objects)
    for i, z in enumerate((-.15, -.65, -1.15), 1):
        assert objects["Cascade_Bed_%d" % i].Geometry.GetBoundingBox().Max.Z == pytest.approx(z)
    scene = json.loads(Path(WEB).read_text(encoding="utf-8"))
    assert scene["bridge"]["rail"] == "full"
    names = [name for batch in scene["batches"] for name, count in batch["ranges"]]
    assert "MainShowcase_Bronze_FangZun" in names and "Bank_Flow_Inlay" in names and "ToothPlate_3_Axle" in names
    assert sum(n.startswith("Bank_Rock_") for n in names) == 7
    assert sum(n.startswith("EastBridge_Baluster_") for n in names) == 62
    cups = LineString([r["p"][:2] for r in scene["water"]["cup_path"]])
    from zun_display import footprints
    assert cups.distance(box(*[footprints(P)["base"][i] for i in (0, 2, 1, 3)])) > .10
    assert set(scene["showcases"]["templates"]) == set("SML")
    # R11: KnifeArm replaced by the two-part L bracket (15 -> 16 parts per template).
    assert all(len(parts) == 16 for parts in scene["showcases"]["templates"].values())
    for parts in scene["showcases"]["templates"].values():
        names = {p["name"] for p in parts}
        assert {"WallCarriage", "LBracket_Arm_36x60", "LBracket_Post_36x80"} <= names
        assert not any(n.startswith("KnifeArm") for n in names)
    assert all(q[2] <= scene["showcases"]["rail_z_up"] + 1e-9 for q in scene["showcases"]["track_polyline"])
    assert scene["levels"]["trench_bottom"] == -2.76


def test_tooth_cassette_can_swing_below_lip(solids):
    # In the xz plane, sample the whole sweep in 0.5° steps. The blade's
    # farthest point moves <1.06 mm between samples.
    by_name = {s.name: s for s in solids}
    for k in (1, 2, 3):
        x0, _, z0, x1, _, z1 = by_name["ToothPlate_%d_Axle" % k].bbox
        x, z = (x0+x1)/2, (z0+z1)/2
        blade = by_name["ToothPlate_%d_Blade" % k].bbox
        end = by_name["ToothPlate_%d_Finger_01" % k].bbox
        rects = []
        for suffix in (("StainlessLip", "Body", "Seat") if k == 3 else ("StainlessLip", "Body")):
            a, _, b, c, _, d = by_name["Cascade_Weir_%s_%d" % (suffix, k)].bbox
            rects.append(box(a, b, c, d))
        for angle in np.linspace(0., math.radians(100.), 201):
            def rotate(xp, zp):
                u, v = xp-x, zp-z
                return x+u*math.cos(angle)+v*math.sin(angle), z-u*math.sin(angle)+v*math.cos(angle)
            moving = Polygon([rotate(a, b) for a, b in (
                (blade[0], blade[5]), (blade[3], blade[5]), (end[3], end[2]), (end[0], end[2]))])
            assert min(moving.distance(r) for r in rects) > .003
        assert moving.bounds[0] < rects[0].bounds[0]-.049
        # 100° 工作位须切入按速度头估算的自由下缘，收拢位须在唇内。
        jet = noise.operating_points(P)[-1]["nappes"][k-1]
        tx, tz = rotate(x, end[2])
        travel_time = (jet["lip_x"] - tx) / jet["speed_mps"]
        ztop = jet["lip_top_z"] - 9.81*travel_time**2/2
        assert ztop-jet["thickness_m"] <= tz <= ztop
        assert end[0] > jet["lip_x"]
        if k == 3:
            assert jet["lip_x"] == pytest.approx(24.56)
            for duty in noise.operating_points(P):
                assert duty["nappes"][2]["foot_x"] - 24.22 > .055
        assert sum(n.startswith("ToothPlate_%d_Finger_" % k) for n in by_name) == 20


def test_sound_reference_uses_the_actual_rated_jet_not_the_structural_grid():
    jets = core.WaterLoopModel(P, core.SiteGeometryBuilder(P)).evaluate_hydraulics()["nappes"]
    sources = noise.weirs(P)
    assert len(sources) == len(jets) == 3
    for (x, y, z), j in zip(sources, jets):
        assert j["foot_x"] < x < j["lip_x"]
        assert ((j["lip_x"]-x)/j["throw_m"])**2 == pytest.approx(.5)
        assert z == pytest.approx((j["lip_top_z"]+j["tail_z"])/2)
        assert y == P.cascade_center_y
    distances = [math.dist(noise.REFERENCE, q) for q in sources]
    assert min(distances) == distances[1] == pytest.approx(2.219, abs=.001)
    assert noise.weirs(replace(P, pump_flow_m3s=130/3600)) == sources


def test_scene_sightlines_match_the_section_and_the_actual_north_rail():
    from r10_graphics import south_lectern_cut
    from liushang_core import GroundElementsModel
    from sightlines import first_rail_hit

    jet = noise.weirs(P)[1]
    stop = first_rail_hit(P, (30.45, P.bridge_center_y, 1.95), jet)
    assert stop == pytest.approx((29.27879, 7.32000, 1.03913), abs=1e-4)
    assert first_rail_hit(P, (30.45, P.bridge_center_y, 1.95), (30.45, 8.55, 1.95)) is None
    from zun_display import levels
    board = next(b for b in GroundElementsModel(P).build_boards()
                 if b.facing == "N" and b.xmin <= core.SECTION_AA_X <= b.xmax)
    outlines = south_lectern_cut(board, core.SECTION_AA_X)
    vertices = [pt for loop in outlines for pt in loop]
    # Sightline to the exhibit centre clears the desk's sloping shoulder (A-A stays at x 12.30).
    z_ex = levels(P)["exhibit_centre"]
    clearance = min(1.60 + (z_ex-1.60)*y/P.zun_y - z for y, z in vertices)
    assert .11 < clearance < .13   # R12: exhibit centre -0.95 (R10 zun -0.83: 0.16 m)
