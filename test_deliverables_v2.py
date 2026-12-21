"""成果导出回归测试：CAD 剖面轮廓与 DXF 文件必须和 SiteParameters 保持一致。"""

import os

import ezdxf
import pytest

import export_cad_dxf
from cad_dxf_common import Model, section_profile


@pytest.fixture(scope="module")
def model():
    return Model.build()


def test_section_aa_matches_fixed_elevations(model):
    p = model.p
    segs = section_profile(model, "x", export_cad_dxf.SECTION_AA_X, 0.0, p.site_depth_y)
    by_key = {}
    for a, b, floor, water, key in segs:
        by_key.setdefault(key, []).append((a, b, floor, water))
    assert by_key["tier3_channel"][0][3] == pytest.approx(0.0)
    assert by_key["tier2_view"][0][2] == pytest.approx(-0.50)
    assert by_key["tier1_view"][0][2] == pytest.approx(-1.00)
    pool = by_key["pool"]
    assert {round(s[3], 3) for s in pool} == {p.pool_water_z}
    assert min(s[2] for s in pool) == pytest.approx(p.pool_bottom_z - p.pool_trench_depth_m)
    assert sum(b - a for a, b, *_ in segs) == pytest.approx(p.site_depth_y)


def test_section_bb_breaks_on_weirs(model):
    p = model.p
    segs = section_profile(model, "y", p.cascade_center_y, p.pool_length_x - 6.0, p.site_length_x)
    breaks = {round(s[0], 3) for s in segs}
    for wx in model.site.get_weir_x_positions():
        assert round(wx, 3) in breaks
    water_levels = [s[3] for s in segs if s[3] is not None]
    assert water_levels == sorted(water_levels)


def test_dxf_export_has_dimensions(tmp_path, monkeypatch):
    monkeypatch.setattr(export_cad_dxf, "OUT_DIR", str(tmp_path))
    monkeypatch.setattr(export_cad_dxf, "render_png", lambda *a, **k: None)
    paths = export_cad_dxf.main()
    assert len(paths) == 5
    for path in paths:
        doc = ezdxf.readfile(path)
        assert not doc.audit().has_errors
        assert len(doc.modelspace().query("DIMENSION")) >= 4
        assert doc.header["$INSUNITS"] == 4
    plan = ezdxf.readfile(paths[0])
    texts = " ".join(t.dxf.text for t in plan.modelspace().query("TEXT"))
    assert "426.72" not in texts or "m2" in texts
    assert os.path.basename(paths[0]).startswith("V2_01")
