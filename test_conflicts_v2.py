"""CONFLICTS_AND_OPTIONS_V2.md 的数值回归：分析只读锁定参数，推荐选项不得破坏账本与冲突校验。"""

import os

import pytest

from conflict_analysis import compute

HERE = os.path.dirname(os.path.abspath(__file__))


@pytest.fixture(scope="module")
def r():
    return compute()


def test_locked_metrics_unchanged(r):
    lk = r["ledger_unchanged"]
    assert lk["sum"] == pytest.approx(426.72)
    assert lk["error"] == 0.0
    assert lk["net_viewing"] == pytest.approx(119.02)  # R6 踏宽 0.30（R5 118.90，R4 124.71，原 106.68）
    assert lk["score"] == pytest.approx(95.04)  # R11 1.26 m 轨槽使 DN250 下绕（R10b 95.22）


def test_c1_east_entrance(r):
    c = r["c1"]
    assert c["east_edge_width_m"] == pytest.approx(0.60)
    assert c["basin_on_east_edge_m2"] == pytest.approx(0.63)
    assert c["drop_m"] == pytest.approx(0.40)
    assert c["risers"] == 3 and 100 <= c["riser_mm"] <= 150
    assert not c["A"]["passes_single_file"]
    b = c["B"]
    assert b["passes_outdoor_passage"] and b["fits_strip"] and b["ledger_change_m2"] == 0.0
    assert b["platform"][0] >= 33.6 - 1e-9          # 全部在设计范围之外
    assert c["Bplus"]["slope"] <= 1.0 / 12.0 + 1e-4 and c["Bplus"]["fits_strip"]
    assert c["D"]["cascade_cover_m2"] > 0            # 场地内最小让步必然遮挡跌水


def test_c2_water_volume(r):
    c = r["c2"]
    # R11：轨槽 0.65 -> 1.26 m 容下程 L 型支架与滑车，含槽水量 67.29 -> 103.65 m³
    assert c["trench_m3"] == pytest.approx(24.6 * 2.42 * 1.26, abs=0.01)
    assert c["total_m3"] == pytest.approx(103.65, abs=0.05)
    assert c["turnover_full_min"] > c["turnover_api_min"]
    assert c["overflow_z"] > -1.35 + c["drainback_rise_mm"] / 1000.0
    assert c["spill_z"] < c["tier1_z"]
    assert 15.0 <= c["side_filter_rate_mph"] <= 25.0


def test_c3_pump(r):
    c = r["c3"]
    assert c["api_kw"] == pytest.approx(1.498)  # R11 暗管 13.11 -> 13.97 m（R10b 1.493）
    assert c["full_clean_kw"] > 1.5 and c["full_dirty_kw"] > c["full_clean_kw"]
    assert c["full_filter_area_m2"] > c["pump_room_inner_m2"]
    assert 1.5 < c["main_motor_kw"][0] <= c["main_motor_kw"][1] <= 3.3
    assert c["pump_room_tier2_clash_m2"] > 0


def test_c4_service(r):
    c = r["c4"]
    assert c["edge_to_case_m"] > 1.5
    assert c["platform"][3] < c["trench_south_y"]   # 挑台不进轨槽
    assert c["submergence_after_platform"]
    assert c["check_margin_m"] == pytest.approx(0.03, abs=1e-3)
    assert abs(c["slide_step_m"]) <= 0.05
    assert c["persons_needed"] == 3
    assert c["medium_kg"] == pytest.approx(48.3)
    assert c["case_kg"] == pytest.approx(65.3)
    assert c["delta_kNm"] == pytest.approx(.341, abs=.001)


def test_c5_basin(r):
    c = r["c5"]
    assert c["basin_full_m3"] == pytest.approx(0.756, abs=1e-3)
    s30 = c["storms"]["30"]
    assert s30["basin_share_pct"] < 5
    assert s30["DN200"]["storage_m3"] < c["pool_storage_high_drainback_m3"] < c["pool_storage_total_m3"]
    assert c["normal_reserve_high_drainback_m3"] > 0


def test_figure_exists():
    assert os.path.exists(os.path.join(HERE, "boards", "v2_conflict_options.png"))
