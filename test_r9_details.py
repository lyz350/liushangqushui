"""Geometry, statics and review outputs for TK-7Q4M-R9."""
import json
from pathlib import Path

import pytest

import r9_details as d
import stone_bridge as sb


def test_skewbacks_meet_each_full_radial_joint_and_curb():
    parts = {p.name.removeprefix("EastBridge_"): p for p in sb.arch_parts(sb.BridgeFrame())}
    for side, key, lo, hi in [("W", "01", 30.08, 30.20), ("E", "11", 33.00, 33.12)]:
        seat, y0, y1 = parts["Skewback_" + side].args
        ring, a, b = parts["Voussoir_" + key].args
        assert (y0, y1) == (a, b)
        assert sorted(x for x, z in seat if abs(z - .05) < 1e-8) == pytest.approx([lo, hi])
        assert min(z for _, z in seat) == pytest.approx(.05)
        ends = [point for point in seat if any(point == pytest.approx(p) for p in ring)]
        assert len(ends) == 2
        assert d.math.dist(*ends) == pytest.approx(.100)
        assert all(lo - 1e-9 <= x <= hi + 1e-9 for x, _ in seat)


def test_deck_and_transition():
    rep = d.bridge_report()
    assert rep["transition_x_m"] == []
    assert rep["bay_heights_m"] == [1.10] * 6
    assert rep["deck_slabs"] * rep["slab_length_m"] + 7 * rep["joint_m"] == pytest.approx(3.80)
    parts = {p.name: p for p in sb.bridge_parts()}
    assert parts["EastBridge_Voussoir_06"].kind == "bridge_keystone"
    for side in ("S", "N"):
        column = parts[f"EastBridge_Post_{side}_3"]
        assert max(z for _, z in d.profile(column)) == pytest.approx(1.50)


def test_uniform_proxy_equilibrium_and_units():
    b = d.bridge_report()
    assert b["in_span_m3"] == pytest.approx({"body": .9776654, "rails": .447088}, abs=1e-6)
    r = b["cases"]["full"]
    assert 2 * r["V_kn"] == pytest.approx(26 * (.9776654 + .447088) + 5 * 1.4 * 2.8)
    assert r["H_kn"] * .19 == pytest.approx(r["V_kn"] * .70)
    assert r["mean_normal_mpa"] == pytest.approx(.68865, abs=.00001)
    assert r["N_kn"]**2 + r["shear_kn"]**2 == pytest.approx(r["R_kn"]**2)
    assert r["H_kn"] > b["cases"]["dead"]["H_kn"]
    with pytest.raises(ValueError):
        d.reactions(1, 2.8, 0, 0, .157)


def test_review_data_reproducible():
    assert json.loads(Path("r9_details.json").read_text(encoding="utf-8")) == json.loads(json.dumps(d.report()))


def test_clip_spines_on_keels_inside_open_seams():
    field = d.bp.fields()[0]
    parts = d.bp.field_parts(field)
    clips = [p.args for p in parts if p.kind == "bamboo_clip"]
    boards = [p.args for p in parts if p.kind == "bamboo_board"]
    keels = [p.args for p in parts if p.kind == "bamboo_keel"]
    assert len(clips) == 45
    for x, u, y, v, z, top in clips:
        assert any(k[0] < x < u < k[1] and z == k[5] for k in keels)
        assert any(a[3] < y < v < b[2] for a, b in zip(boards, boards[1:]))
        assert top == pytest.approx(-.012)
    assert d.paving_report()["fall_mm"] == pytest.approx(14.3)


@pytest.mark.parametrize("key", ["guide", "theme"])
def test_shoes_and_light_fit_board(key):
    board = d.db.Board(key)
    parts = {p.name.split("_", 2)[2]: p.args for p in board.parts()}
    assert len([k for k in parts if k.startswith("Shoe_")]) == 4
    for name, (pts, lo, hi) in parts.items():
        if name.startswith("Shoe_"):
            assert lo == parts["Plinth"][2]
            assert all(abs((x-board.cx)*board.n[0]+(y-board.cy)*board.n[1]) <= .081 for x, y in pts)
        if name.startswith("Retainer_"):
            assert (lo, hi) == parts["Panel"][1:]
    pts, lo, hi = parts["Downlight"]
    assert hi == parts["Cap"][1]
    assert min((x-board.cx)*board.n[0]+(y-board.cy)*board.n[1] for x, y in pts) > .017
    assert board.reading_distance() == pytest.approx(.60)
    assert board.eye()[2] - board.floor == pytest.approx(1.60)


@pytest.mark.parametrize("number, lengths", [("06", [3800, 2800, 1400, 1290]), ("07", [1580, 1430, 365, 50])])
def test_local_sheets_in_mm(number, lengths):
    import ezdxf
    doc = ezdxf.readfile(next(Path("cad").glob(f"V2_{number}_*.dxf")))
    assert doc.header["$INSUNITS"] == 4 and not doc.audit().has_errors
    dims = {round(e.get_measurement(), 3) for e in doc.modelspace().query("DIMENSION")}
    assert set(lengths) <= dims


def test_checked_clearance_and_rail_conflicts_are_disclosed():
    import pptx
    clr = d.clearance()
    assert (clr["sampling_step_m"], clr["min_clearance_m"], clr["ok"]) == (.05, .062, False)
    deck = pptx.Presentation(next(Path("boards").glob("*汇报.pptx")))
    texts = [" ".join(s.text for s in slide.shapes if s.has_text_frame) for slide in deck.slides]
    assert any("0.062" in t and "1.29" in t and "1.3425" in t for t in texts)
    assert any("柱靴" in t and "浅石拱" in t and "竹面" in t for t in texts)
    assert not any("诗牌" in t or "桥底净空 0.20" in t for t in texts)
