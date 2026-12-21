# -*- coding: utf-8 -*-
"""R7 (Vera TK-V7R2-R3), offline: the native west-stair gate in build_gh_definition.py must compute
the riser count from the drop (not freeze the build-time count) and check it like the core does.
Source-level check -- the solved definition is verified after the Rhino 8 rebuild
(test_gh_native_definition.py::test_build_report_stair_gate_sweep_matches_core)."""
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = open(os.path.join(HERE, "build_gh_definition.py"), encoding="utf-8").read()
GATE = SRC[SRC.index("# 西楼梯原生校验"):SRC.index("# 2h+b 舒适区（经验值）单列")]


def test_riser_count_is_computed_natively():
    assert re.search(r'b\.c\("round", "级数 n \(Ceiling\)", lay\(\), x=wn1\)', GATE)
    assert re.search(r'n2\(b, lay, "div", "踏高 h = 总高 / n", wdrop, \(wn, 2\)\)', GATE)
    assert 'float(wsd["risers"])' not in GATE


def test_gate_includes_riser_count_bounds_like_the_core():
    from liushang_core import WEST_STAIR_RULES as R
    assert 'R_["risers_min"]' in GATE and 'R_["risers_max"]' in GATE and 'R_ = lc.WEST_STAIR_RULES' in GATE
    assert re.search(r'"gate_and", "AND 踏高·级数", lay\(\), A=wg1, B=wgn\)', GATE)
    assert re.search(r'"gate_and", "西楼梯踏步合规", lay\(\), A=wg3, B=\(wtr, 1\)\)', GATE)
    assert R["risers_min"] == 3 and R["risers_max"] == 18


def test_core_and_gate_formula_agree_on_the_sweep():
    """Emulate the wired chain (n = ceil(2Δz/0.15 - 1e-9), h = 2Δz/n) against the core."""
    import math
    from liushang_core import GroundElementsModel, SiteParameters, WEST_STAIR_RULES as R
    drops = [float(v) for v in re.search(r"STAIR_GATE_DROPS = \[([^\]]*)\]", SRC).group(1).split(",")]
    assert 0.45 in drops
    for drop in drops:
        total = 2.0 * (drop / 3.0)
        n = math.ceil(total / R["riser_max_m"] - 1e-9)
        h = total / n
        gh_ok = (R["riser_min_m"] - 1e-6 <= h <= R["riser_max_m"] + 1e-6 and R["risers_min"] <= n <= R["risers_max"]
                 and 0.30 >= R["tread_min_m"] - 1e-6)
        assert gh_ok == GroundElementsModel(SiteParameters(total_drop_m=drop)).west_stair_step_rules_ok(), drop
