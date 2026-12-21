"""
test_liushang_v2.py - C楼下沉广场第二版设计「流觞曲水」自动化回归测试套件
"""

import math
import os
import pytest
import rhino3dm

from liushang_core import (
    DualPeriodEvaluator,
    RAIL_TRENCH_DEPTH_M,
    GroundElementsModel,
    ShowcaseTrackModel,
    SiteGeometryBuilder,
    SiteParameters,
    WaterLoopModel,
    build_default_comparison_schemes,
)
from export_rhino_3dm import export_liushang_3dm


def test_eight_zone_mutually_exclusive_ledger_conservation():
    params = SiteParameters()
    builder = SiteGeometryBuilder(params)
    zones = builder.build_zones()
    assert len(zones) == 8

    area_by_key = {z.key: z.area_m2 for z in zones}
    assert area_by_key["pool"] == pytest.approx(100.86, abs=1e-4)
    assert area_by_key["tier3_channel"] == pytest.approx(78.68, abs=1e-4)
    assert area_by_key["tier2_view"] == pytest.approx(71.48, abs=1e-4)
    assert area_by_key["tier1_view"] == pytest.approx(64.28, abs=1e-4)
    assert area_by_key["colonnade"] == pytest.approx(67.20, abs=1e-4)
    assert area_by_key["south_edge"] == pytest.approx(20.16, abs=1e-4)
    assert area_by_key["east_edge"] == pytest.approx(6.06, abs=1e-4)
    assert area_by_key["sw_corner"] == pytest.approx(18.00, abs=1e-4)

    ledger = builder.compute_space_ledger()
    assert ledger["gross_site_area_m2"] == pytest.approx(426.72, abs=1e-4)
    assert ledger["sum_of_8_zones_m2"] == pytest.approx(426.72, abs=1e-4)
    assert ledger["ledger_error_m2"] == pytest.approx(0.0, abs=1e-6)
    assert ledger["total_viewing_area_m2"] == pytest.approx(135.76, abs=1e-4)
    assert ledger["standing_capacity_normal_05"] == 271

    # 采样网格核对：场地内任意点最多归属 1 个分区（边界除外）
    for x in [0.3, 1.5, 3.0, 5.0, 12.0, 26.0, 29.0, 31.5, 33.3]:
        for y in [0.3, 1.6, 3.6, 5.6, 8.5, 11.7]:
            hits = [z.key for z in zones if z.contains_xy(x, y)]
            assert len(hits) == 1, f"Point ({x}, {y}) matched zones {hits}"


def test_step_polylines_and_automatic_weir_derivation():
    params = SiteParameters()
    builder = SiteGeometryBuilder(params)
    lines = builder.get_step_polylines()

    expected = {
        "E3": (0.0, 6.6, 24.6, 6.6, 24.6, 10.7),
        "E2": (2.0, 4.6, 27.4, 4.6, 27.4, 10.7),
        "E1": (4.0, 2.6, 30.2, 2.6, 30.2, 10.7),
        "E0": (6.0, 0.6, 33.0, 0.6, 33.0, 10.7),
    }
    for key, exp in expected.items():
        flat = [v for pt in lines[key] for v in pt]
        assert flat == pytest.approx(list(exp))

    # 三道堰由 E1/E2/E3 东臂自动生成
    assert builder.get_weir_x_positions() == pytest.approx([30.2, 27.4, 24.6])

    # 改级宽后三道堰联动更新
    shifted = SiteParameters(step_width_east=2.5)
    assert SiteGeometryBuilder(shifted).get_weir_x_positions() == pytest.approx([29.6, 27.1, 24.6])


def test_water_loop_hydraulics_and_visibility():
    params = SiteParameters()
    builder = SiteGeometryBuilder(params)
    water = WaterLoopModel(params, builder)
    hyd = water.evaluate_hydraulics()

    assert hyd["seg_12_south_m"] == pytest.approx(27.93)
    assert hyd["seg_23_east_m"] == pytest.approx(8.0)
    assert hyd["seg_34_cascade_m"] == pytest.approx(8.4, abs=0.05)
    assert hyd["seg_45_pool_m"] == pytest.approx(24.22, abs=0.05)
    assert hyd["visible_length_m"] == pytest.approx(68.55, abs=.01)
    assert 10.0 <= hyd["hidden_length_m"] <= 15.0
    assert hyd["visible_ratio_pct"] > 80.0
    assert hyd["v_channel_mps"] == pytest.approx(0.20, abs=0.01)
    assert 1.2 <= hyd["pump_power_kw"] <= 2.2
    assert hyd["weir_nappe_head_mm"] > 20.0


def test_showcase_track_kinematics_and_submergence_detection():
    base_params = SiteParameters(pool_trench_depth_m=0.0)
    track = ShowcaseTrackModel(base_params)

    # L_arm = 2.55m => 展柜中心 y = 10.70 - 2.55 = 8.15m（更贴近南侧观众）
    assert track.showcase_y == pytest.approx(8.15)
    kin_base = track.evaluate_kinematics(v_pool_water_mps=0.098)
    assert kin_base["submergence_feasible"] is False
    assert kin_base["submergence_depth_deficit_m"] > 0.50

    # R11：L 型支架使导轨 / 滑车整圈下移 0.72 m，R10b 的 0.65 m 槽已容不下下程滑车
    old_trench = ShowcaseTrackModel(SiteParameters(pool_trench_depth_m=0.65)).evaluate_kinematics(0.098)
    assert old_trench["submergence_feasible"] is False
    assert old_trench["margin_by_grade_m"]["L"] == pytest.approx(0.03)  # 展柜本身仍可下潜

    # 池底重做时加设 1.26m 北墙轨槽后满足下潜净空（滑车 / 罩底 -2.65，槽底 -2.76）
    resolved_params = SiteParameters(pool_trench_depth_m=RAIL_TRENCH_DEPTH_M)
    track_res = ShowcaseTrackModel(resolved_params)
    kin_res = track_res.evaluate_kinematics(v_pool_water_mps=0.098)
    assert kin_res["submergence_feasible"] is True
    assert 10.0 <= kin_res["cycle_time_min"] <= 25.0

    # 验证时刻 t=0 与 t=25s 展柜沿上轨东->西运动
    poses_t0 = track_res.get_all_poses(0.0)
    poses_t25 = track_res.get_all_poses(25.0)
    upper_idx = next(p.index for p in poses_t0 if p.phase == "upper_drift" and p.center.x > 5.0)
    assert poses_t25[upper_idx].center.x == pytest.approx(poses_t0[upper_idx].center.x - 1.0, abs=1e-4)


def test_ground_elements_and_scheme_comparison_conflict_detection():
    schemes = dict(build_default_comparison_schemes())
    ev_rec = DualPeriodEvaluator(schemes["V2-A 全踏慢漂(推荐)"]).evaluate_all("V2-A")
    ev_narrow = DualPeriodEvaluator(schemes["V2-B 窄渠干湿并置"]).evaluate_all("V2-B")
    ev_fast = DualPeriodEvaluator(schemes["V2-C 快漂同速对比"]).evaluate_all("V2-C")
    ev_pre = DualPeriodEvaluator(schemes["V2-0 改前冲突基线"]).evaluate_all("V2-0")

    # V2-A 与 V2-0 对比：东石桥改为东西向横跨东臂水渠 (y=6.70)，且位于跌水南侧
    assert ev_rec["elements"]["bridge_conflict_free"] is True
    assert ev_rec["elements"]["bridge_is_ew_span"] is True
    assert ev_rec["elements"]["bridge_emergence_clearance_m"] >= 6.0
    assert ev_rec["elements"]["bridge_soffit_clearance_m"] >= 0.20
    assert ev_rec["elements"]["bridge_exit_risers"] == 6
    assert ev_rec["elements"]["bridge_riser_height_mm"] == pytest.approx(150.0)
    assert ev_rec["elements"]["cascade_unobstructed"] is True
    assert ev_rec["elements"]["west_stair_compliant"] is True

    br_a = GroundElementsModel(schemes["V2-A 全踏慢漂(推荐)"]).build_east_bridge()
    assert (br_a.xmax - br_a.xmin) == pytest.approx(3.80)
    assert (br_a.ymax - br_a.ymin) == pytest.approx(1.40)
    assert br_a.ymax < 7.55  # 位于 ③->④ 跌水南侧

    assert ev_pre["elements"]["bridge_conflict_free"] is False
    assert ev_pre["elements"]["bridge_channels_crossed"] == 3
    assert ev_pre["elements"]["bridge_emergence_clearance_m"] < 3.0

    # 若东移石桥仍采用 0.00m 平齐桥面，将直接碰触 0.00m 水面（底面净空为负）
    flat_east = DualPeriodEvaluator(SiteParameters(bridge_center_x=31.6, bridge_center_y=6.70, bridge_deck_z=0.0, pool_trench_depth_m=0.65)).evaluate_all("flat")
    assert flat_east["elements"]["bridge_soffit_clearance_m"] == pytest.approx(-0.20)
    assert flat_east["elements"]["bridge_conflict_free"] is False

    # 西南遮挡亭簇严格位于西南三角区 (x + y <= 6.6) 内
    pavs = GroundElementsModel(schemes["V2-A 全踏慢漂(推荐)"]).build_pavilions()
    for pv in pavs:
        assert pv.xmax + pv.ymax <= 6.6

    # 比较-修改定量排序：推荐定案高于其余对照方案
    assert ev_rec["composite_score"] > ev_narrow["composite_score"]
    assert ev_rec["composite_score"] > ev_fast["composite_score"]
    assert ev_rec["composite_score"] > ev_pre["composite_score"]




def test_west_stair_avoids_pool_channel_pavilions_and_pump_room():
    """TK-7Q4M-R4：西侧双跑坡道改为南北直跑楼梯（品丞决定）。"""
    from pavilion_detail import ShellFrame, ShellRoofParameters, default_specs
    from pump_room import MANHOLE_FRAME, PUMP_ROOM_BOXES

    params = SiteParameters(pool_trench_depth_m=0.65)
    ground = GroundElementsModel(params)
    landing, flight = ground.build_west_stair_segments()
    steps = ground.build_west_stair_steps()
    d = ground.west_stair_design()

    # 南北走向、0.00 -> -1.00、7 级不设中间平台
    assert (landing.xmin, landing.xmax) == (flight.xmin, flight.xmax)
    assert (flight.ymax - flight.ymin) > 0 and landing.ymax == pytest.approx(flight.ymin)
    assert landing.zmax == pytest.approx(0.0) and flight.zmin == pytest.approx(-1.00)
    assert d["risers"] == 7 and len(steps) == d["risers"] - 1 and d["mid_landing"] is False
    assert [st.zmax for st in steps] == pytest.approx([-k / 7.0 for k in range(1, 7)])
    # 第 2 级踢面落在二级观赏区北缘 y=4.60；其北各级落到一级观赏区
    y_e2 = params.pool_south_y - params.step_width_south
    assert any(abs(st.ymin - y_e2) < 1e-9 for st in steps)
    assert all(st.zmin == pytest.approx(-0.5 if st.ymax <= y_e2 + 1e-9 else -1.0) for st in steps)

    # 不压水池 (y >= 6.60) / 南臂明渠 (y <= 2.60)
    for seg in (landing, flight):
        assert seg.ymax < params.pool_south_y
        assert seg.ymin > (params.pool_south_y - 2.0 * params.step_width_south)

    # 不与任何亭（含 5 座时的亭5）屋盖外轮廓重叠
    for spec in default_specs(5):
        ox0, ox1, oy0, oy1 = ShellFrame(spec, ShellRoofParameters()).outer
        for seg in (landing, flight):
            assert not (min(seg.xmax, ox1) - max(seg.xmin, ox0) > 1e-6
                        and min(seg.ymax, oy1) - max(seg.ymin, oy0) > 1e-6), spec

    # 泵房与检修井：顶平台垫层底恰在顶板面 -0.30，梯段在泵房北墙以北；不进检修井框
    def overlap3(a, b):
        return all(min(a[2 * i + 1], b[2 * i + 1]) - max(a[2 * i], b[2 * i]) > 1e-9 for i in range(3))
    solids = [(s_.xmin, s_.xmax, s_.ymin, s_.ymax, s_.zmin, s_.zmax) for s_ in [landing] + steps]
    for _, box in PUMP_ROOM_BOXES:
        assert not any(overlap3(sb, box) for sb in solids), box
    assert not any(overlap3(sb, MANHOLE_FRAME) for sb in solids)


def test_west_stair_step_rules():
    """室外台阶：GB 50352-2019 第 6.7.1 条（踏宽 ≥0.30、踏高 0.10~0.15、总高 >0.70 m 临空设防护）；
    2h+b ∈ [0.60, 0.63] 与净宽 ≥1.10 m 按经验取值。"""
    from liushang_core import WEST_STAIR_RULES

    el = GroundElementsModel(SiteParameters(pool_trench_depth_m=0.65)).evaluate_elements(22.0)
    assert el["west_stair_risers"] == 7
    assert 0.10 <= el["west_stair_riser_m"] <= 0.15
    assert el["west_stair_tread_m"] >= 0.30
    # R6 品丞定踏宽 0.30：2h+b = 0.586，低于经验舒适区 0.60~0.63——单列为 False，不计入合规
    assert el["west_stair_tread_m"] == pytest.approx(0.30)
    assert el["west_stair_blondel_m"] == pytest.approx(2 / 7.0 + 0.30, abs=1e-4)
    assert el["west_stair_blondel_ok"] is False
    assert el["west_stair_width_m"] == pytest.approx(1.20)                     # 梯体
    assert el["west_stair_clear_width_m"] == pytest.approx(1.10)               # 扶手内缘净宽（Vera TK-V7R2）
    assert el["west_stair_clear_width_m"] >= WEST_STAIR_RULES["width_min_m"]
    assert el["west_stair_guards_modelled"] is True
    assert el["west_stair_guard_required"] is True       # 1.00 m > 0.70 m：两侧扶手/护栏已建模
    assert el["west_stair_compliant"] is True
    # R4 取消坡道后没有无台阶路线；R5 西侧三站升降平台（默认开启）补上，可关闭
    assert el["step_free_route_to_lower_tiers"] is True
    no_lift = GroundElementsModel(SiteParameters(west_lift_enabled=False, pool_trench_depth_m=0.65)).evaluate_elements(22.0)
    assert no_lift["step_free_route_to_lower_tiers"] is False


def test_stepped_pool_trench_bounds():
    params = SiteParameters(pool_trench_depth_m=0.65)
    track = ShowcaseTrackModel(params)
    assert params.pool_south_y < track.trench_south_y < track.showcase_y < params.colonnade_face_y


def test_rhino_3dm_export(tmp_path):
    out_file = str(tmp_path / "test_liushang.3dm")
    saved = export_liushang_3dm(out_path=out_file)
    assert os.path.exists(saved)
    model = rhino3dm.File3dm.Read(saved)
    assert len(model.Layers) == 14
    assert len(model.Objects) >= 100
    # R13: no stand-alone main showcase; the fresh export matches the committed model object for object.
    names = sorted(o.Attributes.Name or "" for o in model.Objects)
    assert not any(n.startswith(("MainShowcase_", "Zun_")) for n in names)
    committed = rhino3dm.File3dm.Read(os.path.join(os.path.dirname(os.path.abspath(__file__)), "liushang_qushui_v2.3dm"))
    assert len(model.Objects) == len(committed.Objects) == 139
    assert names == sorted(o.Attributes.Name or "" for o in committed.Objects)


def test_ghpython_v2_headless_execution():
    import rhino_ghpython_v2 as gh
    assert "流觞曲水" in gh.L5_MetricsReport
    assert "426.72 m2" in gh.L5_MetricsReport
    assert "无冲突: True" in gh.L5_MetricsReport


def test_aesthetic_showcase_dimensions_and_submergence_margin():
    params = SiteParameters(pool_trench_depth_m=RAIL_TRENCH_DEPTH_M)
    assert (params.showcase_width_x, params.showcase_depth_y, params.showcase_height_z) == pytest.approx((0.80, 0.44, 0.34))
    assert params.items_per_showcase == 1
    metrics = ShowcaseTrackModel(params).evaluate_kinematics(0.098)
    # R11：展柜要求仍为 0.77；控制项变为下程滑车 / 链轮罩底 -2.65 + 0.08 = 水面下 1.38
    assert metrics["case_required_depth_m"] == pytest.approx(0.77)
    assert metrics["required_submergence_depth_m"] == pytest.approx(1.38)
    assert metrics["effective_pool_depth_m"] - metrics["required_submergence_depth_m"] == pytest.approx(0.03)
    assert metrics["submergence_feasible"] is True


def test_board_top_and_south_sightline_clearance():
    # R5：默认展示元素改为竹简阅读台（S1），原诗牌断言在 boards 方案下保留
    ground = GroundElementsModel(SiteParameters(lectern_scheme="boards"))
    for board in ground.build_boards():
        assert board.zmin == pytest.approx(-0.50)
        assert board.zmax == pytest.approx(0.75)
        assert max(board.xmax - board.xmin, board.ymax - board.ymin) == pytest.approx(1.60)
    metrics = ground.evaluate_elements(22.0)
    assert metrics["south_sightline_clear"] is True
    assert metrics["south_sightline_at_board_z_m"] == pytest.approx(1.60 - 2.40 * 2.60 / 8.15, abs=1e-4)
    assert metrics["south_sightline_clearance_m"] > 0.12
    tall_boards = GroundElementsModel(SiteParameters(board_height_m=1.90, lectern_scheme="boards"))
    assert tall_boards.evaluate_elements(22.0)["south_sightline_clear"] is False


def test_lectern_schemes_and_sightline():
    """R5 竹简阅读台：S1 原位替换（推荐，默认）/ S2 临池 / S3 亭下补充。"""
    from liushang_core import LECTERN

    s1 = GroundElementsModel(SiteParameters())
    lect = s1.build_boards()
    assert [d.kind for d in lect] == ["lectern"] * 3          # 诗牌被替换
    for d in lect:
        assert d.zmin == pytest.approx(-0.50) and d.zmax == pytest.approx(-0.50 + LECTERN["height"])
        assert sorted((d.xmax - d.xmin, d.ymax - d.ymin)) == pytest.approx(sorted((LECTERN["width"], LECTERN["depth"])))
    south = [d for d in lect if d.facing == "N"]
    assert len(south) == 2 and all(d.ymin > 2.72 for d in south)          # 背板离南臂明渠内缘石 (y ≤ 2.72)
    east = [d for d in lect if d.facing == "W"]
    assert len(east) == 1 and east[0].xmax < 30.08                         # 离东臂内缘石 (x ≥ 30.08)
    el = s1.evaluate_elements(22.0)
    assert el["south_sightline_clear"] is True and el["south_sightline_clearance_m"] > 0.09
    assert el["cascade_unobstructed"] is True and el["lectern_count"] == 3

    s2 = GroundElementsModel(SiteParameters(lectern_scheme="S2")).evaluate_elements(22.0)
    assert s2["south_sightline_clear"] is False                            # 临池阅读台挡住看展柜的视线
    s3 = GroundElementsModel(SiteParameters(lectern_scheme="S3"))
    kinds = [d.kind for d in s3.build_boards()]
    assert kinds.count("board") == 3 and kinds.count("lectern") == 1
    with pytest.raises(ValueError):
        SiteParameters(lectern_scheme="S9").validate()


def test_west_lift_three_stops_clear_of_stair_pavilions_pump_room():
    from liushang_core import WEST_LIFT
    from pavilion_detail import ShellFrame, ShellRoofParameters, default_specs
    from pump_room import MANHOLE_FRAME, PUMP_ROOM_BOXES

    g = GroundElementsModel(SiteParameters())
    lift = g.build_west_lift()
    landing, flight = g.build_west_stair_segments()
    assert [z for z, _ in WEST_LIFT["stops"]] == [0.0, -0.5, -1.0]
    assert lift.xmin == pytest.approx(landing.xmax)                       # 紧贴楼梯顶平台东侧
    assert lift.ymin >= landing.ymin and lift.ymin < landing.ymax          # 顶站西门对着平台
    assert lift.ymin < 4.6 < lift.ymax                                     # 跨二级 / 一级观赏区：东门 -0.50、北门 -1.00
    assert lift.zmin == pytest.approx(-1.0 - WEST_LIFT["pit_m"]) and lift.zmax == pytest.approx(WEST_LIFT["guard_m"])
    pw, pd = WEST_LIFT["platform_clear"]
    assert pw >= 0.90 and pd >= 1.20                                       # GB 50763 3.7.3（据记忆）
    for spec in default_specs(5):
        ox0, ox1, oy0, oy1 = ShellFrame(spec, ShellRoofParameters()).outer
        assert not (min(lift.xmax, ox1) - max(lift.xmin, ox0) > 1e-6 and min(lift.ymax, oy1) - max(lift.ymin, oy0) > 1e-6)
    for box in [b for _, b in PUMP_ROOM_BOXES] + [MANHOLE_FRAME]:
        assert not (min(lift.xmax, box[1]) - max(lift.xmin, box[0]) > 1e-6 and min(lift.ymax, box[3]) - max(lift.ymin, box[2]) > 1e-6)
    doors = [p for p in g.build_west_lift_parts() if p.kind == "lift_door"]
    assert sorted(round(d.zmin, 2) for d in doors) == [-1.0, -0.5, 0.0]
    assert GroundElementsModel(SiteParameters(west_lift_enabled=False)).build_west_lift_parts() == []


def test_ne_mirror_basin_geometry_and_disabled_ledger():
    params = SiteParameters()
    ground = GroundElementsModel(params)
    basin = ground.build_ne_mirror_basin()
    assert basin.kind == "mirror_basin"
    assert basin.label == "东北静水镜池"
    assert (basin.xmin, basin.xmax, basin.ymin, basin.ymax, basin.zmin, basin.zmax) == pytest.approx((24.60, 33.60, 9.65, 10.70, -0.08, 0.00))
    assert basin.ymin > 9.55
    assert ground.evaluate_elements(22.0)["ne_basin_area_m2"] == pytest.approx(9.45)
    enabled = SiteGeometryBuilder(params).compute_space_ledger()
    disabled = SiteGeometryBuilder(SiteParameters(ne_basin_enabled=False)).compute_space_ledger()
    assert enabled["ne_basin_area_m2"] == pytest.approx(9.45)
    assert enabled["ne_basin_occupied_viewing_m2"] == pytest.approx(5.88)
    assert disabled["ne_basin_area_m2"] == 0.0
    assert GroundElementsModel(SiteParameters(ne_basin_enabled=False)).evaluate_elements(22.0)["ne_basin_area_m2"] == 0.0
    assert disabled["net_walkable_viewing_m2"] - enabled["net_walkable_viewing_m2"] == pytest.approx(5.88)


def test_fixed_facility_net_viewing_area_is_clipped_and_deduplicated():
    builder = SiteGeometryBuilder(SiteParameters())
    ledger = builder.compute_space_ledger()
    assert ledger["ledger_error_m2"] == 0.0
    assert ledger["total_viewing_area_m2"] == pytest.approx(135.76)
    # 西侧直跑楼梯取代双跑坡道（R4）：坡道曾占 20.85 m²，楼梯只占 2.82 m²
    assert ledger["west_stair_occupied_viewing_m2"] == pytest.approx(2.70)       # R6 踏宽 0.30（R5 2.82）
    assert ledger["west_lift_occupied_viewing_m2"] == pytest.approx(2.08)      # R5 升降平台井道
    assert ledger["lectern_occupied_viewing_m2"] == pytest.approx(3.73)        # R5 3 座阅读台投影
    assert ledger["bridge_stair_occupied_m2"] == pytest.approx(2.352, abs=0.005)
    assert ledger["net_walkable_viewing_m2"] == pytest.approx(119.02)   # R6（R5 118.90 = R4 124.71 - 2.08 - 3.73）
    assert ledger["net_walkable_viewing_m2"] < ledger["total_viewing_area_m2"]
    assert ledger["net_standing_capacity_05"] == 238
    ground = GroundElementsModel(SiteParameters())
    viewing_zones = [zone for zone in builder.build_zones() if zone.category == "viewing"]
    west_stair = ground.build_west_stair_segments()
    # 顶平台只在西南角斜边以东的一小块压二级观赏区；梯段压二级+一级
    assert [builder._occupied_zone_area(viewing_zones, [segment]) for segment in west_stair] == pytest.approx([0.55, 2.15], abs=0.005)
    tier1_zone = [zone for zone in viewing_zones if zone.key == "tier1_view"]
    assert builder._occupied_zone_area(tier1_zone, [ground.build_ne_mirror_basin()]) == pytest.approx(2.94)
    assert builder._occupied_zone_area(viewing_zones, west_stair + west_stair) == pytest.approx(2.70, abs=0.005)
    assert builder._occupied_zone_area(viewing_zones, west_stair + west_stair) == pytest.approx(builder._occupied_zone_area(viewing_zones, west_stair))


def test_detailed_3d_model_export_and_named_views(tmp_path):
    from detailed_3d_model import export_detailed_3dm
    out_3dm = str(tmp_path / "detailed_check.3dm")
    export_detailed_3dm(out_path=out_3dm)
    assert os.path.exists(out_3dm)
    doc = rhino3dm.File3dm.Read(out_3dm)
    assert len(doc.Objects) >= 600
    assert all(obj.Geometry.IsValid for obj in doc.Objects)
    # R13: no stand-alone main showcase; 19 floating showcases only; matches the committed detailed model.
    names = sorted(o.Attributes.Name or "" for o in doc.Objects)
    assert not any(n.startswith(("MainShowcase_", "Zun_")) for n in names)
    assert {n.split("_")[1] for n in names if n.startswith("Showcase_") and n.split("_")[1].isdigit()} == {str(i) for i in range(1, 20)}
    committed = rhino3dm.File3dm.Read(os.path.join(os.path.dirname(os.path.abspath(__file__)), "liushang_qushui_v2_detailed.3dm"))
    assert len(doc.Objects) == len(committed.Objects) == 1228
    assert names == sorted(o.Attributes.Name or "" for o in committed.Objects)
    view_names = {v.Name for v in doc.NamedViews}
    assert "Perspective_1_EastBridge_Cascade" in view_names
    assert "Perspective_2_Tier1_FloatingShowcases" in view_names


def test_crowd_flow_baseline_165_matches_v2_a():
    params = SiteParameters(peak_flow_10min=165, pool_trench_depth_m=RAIL_TRENCH_DEPTH_M)
    ev = DualPeriodEvaluator(params).evaluate_all("V2-A-165")
    cf = ev["crowd_flow"]
    assert cf["peak_flow_10min"] == 165
    assert cf["bridge"]["actual_width_m"] == pytest.approx(1.40)
    assert cf["bridge"]["effective_center_y_m"] == pytest.approx(6.70)
    assert cf["bridge"]["width_deficit_m"] == pytest.approx(0.0)
    assert cf["bridge"]["capacity_ok"] is True
    assert cf["bridge"]["south_clear"] is True
    assert cf["bridge"]["west_landing_ok"] is True
    assert cf["bridge"]["east_landing_ok"] is True
    assert cf["stairs_and_steps"]["bridge_stair_width_m"] == pytest.approx(1.40)
    assert cf["stairs_and_steps"]["bridge_stair_risers"] == 6
    assert cf["stairs_and_steps"]["effective_channel_width_b"] == pytest.approx(2.00)
    assert cf["stairs_and_steps"]["tier3_dry_strip_width_m"] == pytest.approx(0.0)
    assert cf["stairs_and_steps"]["peak_dwell_demand_persons"] == 95
    assert cf["stairs_and_steps"]["viewing_deficit_persons"] == 0
    assert cf["pavilions"]["actual_count"] == 4
    assert cf["pavilions"]["capacity_persons"] == 12
    assert cf["pavilions"]["shelter_deficit_m2"] == pytest.approx(0.0)
    assert cf["all_capacity_ok"] is True
    assert ev["ledger"]["ledger_error_m2"] == 0.0
    assert ev["ledger"]["net_walkable_viewing_m2"] == pytest.approx(119.02)  # R6 踏宽 0.30（R5 118.90，R4 124.71，原 106.68）
    # R11：DN250 绕到 1.26 m 轨槽底板之下，可见率 83.95 -> 83.07，得分 95.22 -> 95.04
    assert ev["composite_score"] == pytest.approx(95.04)


def test_crowd_flow_global_coupling_across_regimes():
    low = DualPeriodEvaluator(SiteParameters(peak_flow_10min=100, pool_trench_depth_m=0.65)).evaluate_all("Q100")
    assert low["crowd_flow"]["pavilions"]["actual_count"] == 3
    assert low["crowd_flow"]["bridge"]["actual_width_m"] == pytest.approx(1.40)
    assert low["crowd_flow"]["stairs_and_steps"]["effective_channel_width_b"] == pytest.approx(2.00)

    mid_params = SiteParameters(peak_flow_10min=240, pool_trench_depth_m=0.65)
    mid = DualPeriodEvaluator(mid_params).evaluate_all("Q240")
    mid_ground = GroundElementsModel(mid_params)
    mid_bridge = mid_ground.build_east_bridge()
    mid_stairs = mid_ground.build_east_bridge_stairs()
    assert mid["crowd_flow"]["bridge"]["actual_width_m"] == pytest.approx(1.68)
    assert (mid_bridge.ymax - mid_bridge.ymin) == pytest.approx(1.68)
    assert (mid_stairs[0].ymax - mid_stairs[0].ymin) == pytest.approx(1.68)
    assert mid_bridge.ymax == pytest.approx(7.45)
    assert mid_bridge.ymin >= 5.65 - 1e-6
    assert mid["elements"]["bridge_conflict_free"] is True
    assert mid["elements"]["bridge_south_clear"] is True
    assert mid["elements"]["bridge_west_landing_ok"] is True
    assert mid["elements"]["bridge_east_landing_ok"] is True
    assert mid["crowd_flow"]["pavilions"]["actual_count"] == 5
    # 楼梯少占 18 m² 观赏面，干踏面需求变小：有效渠宽 1.085 -> 1.60 m（仍 < 2.00，联动仍在起作用）
    # R5 升降平台 + 阅读台多占 5.81 m²：有效渠宽 1.60 -> 1.43 m
    assert mid["crowd_flow"]["stairs_and_steps"]["effective_channel_width_b"] == pytest.approx(1.437, abs=0.005)
    assert mid["ledger"]["tier3_dry_edge_m2"] == pytest.approx(19.69, abs=0.05)
    assert mid["ledger"]["ledger_error_m2"] == 0.0

    cap = DualPeriodEvaluator(SiteParameters(peak_flow_10min=300, pool_trench_depth_m=0.65)).evaluate_all("Q300")
    assert cap["crowd_flow"]["bridge"]["actual_width_m"] == pytest.approx(1.80)
    assert cap["crowd_flow"]["bridge"]["effective_center_y_m"] == pytest.approx(6.55)
    assert cap["crowd_flow"]["bridge"]["width_deficit_m"] == pytest.approx(0.15)
    assert cap["crowd_flow"]["bridge"]["capacity_ok"] is False
    assert cap["crowd_flow"]["stairs_and_steps"]["effective_channel_width_b"] == pytest.approx(0.80)
    assert cap["elements"]["bridge_conflict_free"] is True

    surge = DualPeriodEvaluator(SiteParameters(peak_flow_10min=550, pool_trench_depth_m=0.65)).evaluate_all("Q550")
    assert surge["dual_period"]["peak_simultaneous_dwell"] == 317
    # 坡道→楼梯后：净容量 296 -> 332 人，550 人/10 min 也不再缺站位（原缺 21 人）
    assert surge["dual_period"]["peak_viewing_capacity_05"] == 320   # R5（R4 332）
    assert surge["dual_period"]["peak_viewing_deficit_persons"] == 0
    assert surge["dual_period"]["peak_net_space_per_person_m2"] >= 0.50
    assert surge["crowd_flow"]["stairs_and_steps"]["viewing_capacity_ok"] is True
    assert surge["crowd_flow"]["bridge"]["capacity_ok"] is False     # 仍不满足的是石桥宽度
    assert surge["crowd_flow"]["all_capacity_ok"] is False


def test_crowd_flow_disabled_and_manual_overrides():
    uncoupled = SiteParameters(peak_flow_10min=300, crowd_coupling_enabled=False, pool_trench_depth_m=0.65)
    ev = DualPeriodEvaluator(uncoupled).evaluate_all("Uncoupled")
    assert ev["crowd_flow"]["bridge"]["actual_width_m"] == pytest.approx(1.40)
    assert ev["crowd_flow"]["bridge"]["width_deficit_m"] == pytest.approx(0.55)
    assert ev["crowd_flow"]["pavilions"]["actual_count"] == 4
    assert ev["crowd_flow"]["stairs_and_steps"]["effective_channel_width_b"] == pytest.approx(2.00)

    manual_pav = GroundElementsModel(SiteParameters(peak_flow_10min=165, pavilion_count=5)).build_pavilions()
    assert len(manual_pav) == 5
    manual_conflict = DualPeriodEvaluator(
        SiteParameters(peak_flow_10min=165, bridge_center_y=8.0, pool_trench_depth_m=0.65)
    ).evaluate_all("ManualConflict")
    assert manual_conflict["elements"]["bridge_conflict_free"] is False


def test_rhino_3dm_export_reflects_crowd_flow(tmp_path):
    out_file = str(tmp_path / "crowd_240.3dm")
    saved = export_liushang_3dm(params=SiteParameters(peak_flow_10min=240, pool_trench_depth_m=0.65), out_path=out_file)
    model = rhino3dm.File3dm.Read(saved)
    by_name = {obj.Attributes.Name: obj.Geometry.GetBoundingBox() for obj in model.Objects}
    bridge_bb = by_name["东入口石桥"]
    stair_bb = by_name["石桥西踏步_1"]
    south_ch_bb = by_name["Water_Channel_South_Arm"]
    assert (bridge_bb.Max.Y - bridge_bb.Min.Y) == pytest.approx(1.68, abs=1e-3)
    assert (stair_bb.Max.Y - stair_bb.Min.Y) == pytest.approx(1.68, abs=1e-3)
    assert (south_ch_bb.Max.Y - south_ch_bb.Min.Y) == pytest.approx(1.434, abs=0.01)  # R5（R4 1.60，原 1.085）
    assert "遮挡亭_5" in by_name



# ---------------------------------------------------------------------------
# R6: Vera TK-V7R2-R1 -- geometric step-free check, stair guards
# ---------------------------------------------------------------------------

def test_lift_step_free_route_is_measured_from_door_levels():
    g = GroundElementsModel(SiteParameters())
    rep = g.west_lift_access_report()
    assert rep["ok"] and rep["footprint_clear"] and rep["levels_served"]
    for face, z in (("W", 0.0), ("E", -0.5), ("N", -1.0)):
        assert rep["doors"][face]["floor_z"] == pytest.approx(z) and rep["doors"][face]["ok"]
    assert g.evaluate_elements(22.0)["step_free_route_to_lower_tiers"] is True


def test_lift_step_free_fails_when_levels_and_stops_disagree():
    """Vera: total drop 1.65 m puts the tiers at -0.55 / -1.10 while the stops stay at
    -0.50 / -1.00; the old flag still said True."""
    g = GroundElementsModel(SiteParameters(total_drop_m=1.65))
    rep = g.west_lift_access_report()
    assert rep["doors"]["E"]["floor_z"] == pytest.approx(-0.55) and not rep["doors"]["E"]["ok"]
    assert rep["doors"]["N"]["floor_z"] == pytest.approx(-1.10) and not rep["doors"]["N"]["ok"]
    assert g.evaluate_elements(22.0)["step_free_route_to_lower_tiers"] is False
    assert GroundElementsModel(SiteParameters(west_lift_enabled=False)).west_lift_access_report()["ok"] is False


@pytest.mark.parametrize("drop", ["posts", "landing_guard", "rail_segment", "west_rails"])
def test_west_stair_compliance_needs_continuous_guards(monkeypatch, drop):
    g = GroundElementsModel(SiteParameters())
    full = g.build_west_stair_guards()
    assert g.west_stair_guard_report(full)["all"] and g.evaluate_elements(22.0)["west_stair_compliant"]
    if drop == "posts":
        cut = [x for x in full if x.kind != "stair_post"]
    elif drop == "landing_guard":
        cut = [x for x in full if x.kind != "stair_guard"]
    elif drop == "rail_segment":
        cut = [x for x in full if x.label != "西楼梯扶手_东_3"]
    else:
        cut = [x for x in full if not x.label.startswith("西楼梯扶手_西")]
    monkeypatch.setattr(GroundElementsModel, "build_west_stair_guards", lambda self: cut)
    assert g.west_stair_guard_report()["all"] is False
    assert g.evaluate_elements(22.0)["west_stair_compliant"] is False


def test_west_stair_rail_segments_have_no_vertical_gap():
    """Vera: the stepped GH rail boxes had 31.4 mm vertical gaps between segments."""
    g = GroundElementsModel(SiteParameters())
    for side in ("西", "东"):
        rails = sorted((x for x in g.build_west_stair_guards() if x.label.startswith("西楼梯扶手_" + side)),
                       key=lambda x: x.ymin)
        assert len(rails) == 6
        for a, b in zip(rails, rails[1:]):
            assert a.ymax == pytest.approx(b.ymin)
            assert min(a.zmax, b.zmax) - max(a.zmin, b.zmin) > 0.03          # overlap ~2r, no gap


def test_tread_030_moves_the_stair_foot_away_from_the_pool():
    d = GroundElementsModel(SiteParameters()).west_stair_design()
    assert d["tread_m"] == pytest.approx(0.30) and d["risers"] == 7
    assert d["flight_len_m"] == pytest.approx(1.80) and d["flight_y1"] == pytest.approx(6.10)
    assert 6.60 - d["flight_y1"] == pytest.approx(0.50)       # to the pool edge (R5: 0.40)


# ---------------------------------------------------------------------------
# R6: Vera TK-V7R2-R2 -- lift door sills / running gap, stricter guard geometry
# ---------------------------------------------------------------------------

def test_lift_doors_have_sills_and_only_a_running_gap():
    from liushang_core import WEST_LIFT
    g = GroundElementsModel(SiteParameters())
    rep = g.west_lift_access_report()
    for face in ("W", "E", "N"):
        gap = rep["doors"][face]["running_gap_m"]
        assert gap is not None and 0.0 <= gap <= WEST_LIFT["running_gap_max_m"] + 1e-9, face
    sills = {p.facing: p for p in g.build_west_lift_parts() if p.kind == "lift_sill"}
    assert set(sills) == {"W", "E", "N"}
    for face, z in (("W", 0.0), ("E", -0.5), ("N", -1.0)):
        assert sills[face].zmax == pytest.approx(z)


def test_lift_without_sills_is_not_step_free(monkeypatch):
    """Vera R2: an ~80 mm gap from shaft wall to platform edge was judged step-free."""
    full = GroundElementsModel.build_west_lift_parts
    monkeypatch.setattr(GroundElementsModel, "build_west_lift_parts",
                        lambda self: [p for p in full(self) if p.kind != "lift_sill"])
    g = GroundElementsModel(SiteParameters())
    assert g.west_lift_access_report()["ok"] is False
    assert g.evaluate_elements(22.0)["step_free_route_to_lower_tiers"] is False


@pytest.mark.parametrize("change", ["middle_post", "shift_rail_1m", "shift_posts_1m", "move_landing_guard"])
def test_west_stair_guard_geometry_not_just_presence(monkeypatch, change):
    """Vera R2: deleting only the middle post or moving a whole rail 1 m sideways passed."""
    import dataclasses
    g = GroundElementsModel(SiteParameters())
    full = g.build_west_stair_guards()

    def shift(x, dx):
        return dataclasses.replace(x, xmin=x.xmin + dx, xmax=x.xmax + dx)

    if change == "middle_post":
        cut = [x for x in full if x.label != "西楼梯扶手立柱_西_2"]
    elif change == "shift_rail_1m":
        cut = [shift(x, 1.0) if x.label.startswith("西楼梯扶手_东") else x for x in full]
    elif change == "shift_posts_1m":
        cut = [shift(x, -1.0) if x.label.startswith("西楼梯扶手立柱_西") else x for x in full]
    else:
        cut = [shift(x, -0.6) if x.kind == "stair_guard" else x for x in full]
    monkeypatch.setattr(GroundElementsModel, "build_west_stair_guards", lambda self: cut)
    assert g.west_stair_guard_report()["all"] is False
    assert g.evaluate_elements(22.0)["west_stair_compliant"] is False


def test_stair_foot_runout_is_a_parametric_check():
    """Vera R2: 0.50 m to the pool was only a default result; now checked."""
    el = GroundElementsModel(SiteParameters()).evaluate_elements(22.0)
    assert el["west_stair_foot_runout_m"] == pytest.approx(0.35) and el["west_stair_foot_runout_ok"] is True
    assert el["west_stair_step_rules_ok"] is True and el["west_stair_blondel_ok"] is False   # 品丞 12-08 接受


# ---------------------------------------------------------------------------
# R7: Vera TK-V7R2-R3 -- west door over the open shaft, floating posts, riser count
# ---------------------------------------------------------------------------

def test_lift_doors_and_sills_lie_wholly_over_the_platform():
    """Every stop's door and sill, along the full 0.90 m door width, over the platform (0 overhang)."""
    g = GroundElementsModel(SiteParameters())
    rep = g.west_lift_access_report()
    parts = g.build_west_lift_parts()
    plat = next(p for p in parts if p.kind == "lift_platform")
    for face in ("W", "E", "N"):
        assert rep["doors"][face]["ok"] and rep["doors"][face]["overhang_m"] == pytest.approx(0.0), face
        sill = next(p for p in parts if p.kind == "lift_sill" and p.facing == face)
        lo, hi = ((sill.ymin, sill.ymax), (plat.ymin, plat.ymax)) if face != "N" else ((sill.xmin, sill.xmax), (plat.xmin, plat.xmax))
        assert hi[0] <= lo[0] + 1e-9 and lo[1] <= hi[1] + 1e-9, face
        assert lo[1] - lo[0] == pytest.approx(0.90)
    # the west door still faces the stair top landing over its whole width
    from liushang_core import WEST_STAIR_TOP_LANDING_Y
    w = next(p for p in parts if p.kind == "lift_door" and "_W" in p.label)
    assert WEST_STAIR_TOP_LANDING_Y[0] <= w.ymin and w.ymax <= WEST_STAIR_TOP_LANDING_Y[1]


def test_lift_door_partly_over_the_open_shaft_is_not_step_free(monkeypatch):
    """Vera R3 (default R6 model): west sill y 3.36-4.26 vs platform from 3.47 -- 110 mm of the
    door over the empty shaft, but only the 10 mm running gap was measured and it passed."""
    import dataclasses
    full = GroundElementsModel.build_west_lift_parts

    def r6_state(self):
        out = []
        for p in full(self):
            if p.kind == "lift_platform":
                p = dataclasses.replace(p, ymin=3.47, ymax=4.87)
            elif p.kind in ("lift_sill", "lift_door") and "_W" in p.label:
                p = dataclasses.replace(p, ymin=3.36, ymax=4.26)
            out.append(p)
        return out
    monkeypatch.setattr(GroundElementsModel, "build_west_lift_parts", r6_state)
    g = GroundElementsModel(SiteParameters())
    rep = g.west_lift_access_report()
    assert rep["doors"]["W"]["running_gap_m"] == pytest.approx(0.01)        # the old check alone passes
    assert rep["doors"]["W"]["overhang_m"] == pytest.approx(0.11)
    assert rep["doors"]["W"]["ok"] is False and rep["ok"] is False
    assert g.evaluate_elements(22.0)["step_free_route_to_lower_tiers"] is False


def test_r6_shaft_position_fails_the_full_width_check(monkeypatch):
    """Put the shaft back at y 3.30-4.90: no 0.90 m door fits both the platform and the landing."""
    import liushang_core as lc
    monkeypatch.setitem(lc.WEST_LIFT, "y", (3.30, 4.90))
    assert GroundElementsModel(SiteParameters()).west_lift_access_report()["doors"]["W"]["ok"] is False


def test_west_stair_posts_lifted_1m_are_not_a_guard(monkeypatch):
    """Vera R3: raising every post 1 m (floating) still passed the guard report."""
    import dataclasses
    g = GroundElementsModel(SiteParameters())
    assert g.west_stair_guard_report()["all"] is True
    up = [dataclasses.replace(x, zmin=x.zmin + 1.0, zmax=x.zmax + 1.0) if x.kind == "stair_post" else x
          for x in g.build_west_stair_guards()]
    rep = g.west_stair_guard_report(up)
    assert rep["posts_西"] is False and rep["posts_东"] is False and rep["all"] is False
    monkeypatch.setattr(GroundElementsModel, "build_west_stair_guards", lambda self: up)
    assert g.evaluate_elements(22.0)["west_stair_compliant"] is False


@pytest.mark.parametrize("drop,risers,ok", [(0.45, 2, False), (0.60, 3, True), (1.50, 7, True), (2.40, 11, True)])
def test_west_stair_step_rules_count_risers(drop, risers, ok):
    """Vera R3: total drop 0.45 m -> 2 risers x 0.15 m; riser height alone passes, the count (>= 3) does not."""
    g = GroundElementsModel(SiteParameters(total_drop_m=drop))
    d = g.west_stair_design()
    assert d["risers"] == risers and d["riser_m"] <= 0.15 + 1e-9
    assert g.west_stair_step_rules_ok() is ok


def test_r11_l_bracket_keeps_case_loop_and_sinks_all_rail_hardware():
    """R11 TK-7Q4M-R11：展柜中心环路不变，导轨 / 链轮罩 / 滑车 / 水平臂全部 <= -1.40。"""
    params = SiteParameters(pool_trench_depth_m=RAIL_TRENCH_DEPTH_M)
    tr = ShowcaseTrackModel(params)
    assert params.bracket_drop_m == pytest.approx(0.72)
    assert (tr.z_center + tr.turn_radius_m, tr.z_center - tr.turn_radius_m) == pytest.approx((-0.80, -1.85))
    assert (tr.turn_radius_m, tr.straight_span_m) == pytest.approx((0.525, 21.75))
    assert (tr.rail_z_up, tr.rail_z_center, tr.rail_z_down) == pytest.approx((-1.52, -2.045, -2.57))
    assert tr.rail_hardware_top_z == pytest.approx(-1.44)
    assert tr.rail_hardware_bottom_z == pytest.approx(-2.65)
    assert tr.trench_floor_z == pytest.approx(-2.76)
    assert max(q.z for q in tr.get_track_polyline()) == pytest.approx(-1.52)
    assert max(q.z for q in tr.get_case_polyline()) == pytest.approx(-0.80)
    kin = tr.evaluate_kinematics(0.098)
    assert kin["rail_hardware_submerged"] is True and kin["rail_hardware_below_water_m"] == pytest.approx(0.09)
    assert kin["trench_floor_clear_m"] == pytest.approx(0.11)
    assert kin["upper_arm_over_lower_case_m"] == pytest.approx(0.11)
    for pose in tr.get_all_poses(0.0):
        parts = tr.bracket_boxes(pose)
        assert parts["LBracket_Post_36x80"][5] == pytest.approx(pose.center.z - 0.5 * pose.size[2])
        for name in ("WallCarriage", "LBracket_Arm_36x60"):
            assert parts[name][5] <= params.pool_water_z - 0.05 + 1e-9
    shallow = ShowcaseTrackModel(SiteParameters(pool_trench_depth_m=RAIL_TRENCH_DEPTH_M, bracket_drop_m=0.60))
    assert shallow.evaluate_kinematics(0.098)["rail_hardware_submerged"] is False
    with pytest.raises(ValueError):
        SiteParameters(bracket_drop_m=-0.1).validate()
