# -*- coding: utf-8 -*-
"""TK-7Q4M-R8 regressions: local bamboo paving, Chinese stone bridge, vertical display boards.

Measured on the parts / the rebuilt 3dm solids, not on the constants.
"""

import math

import numpy as np
import pytest

rhino3dm = pytest.importorskip("rhino3dm")

import bamboo_paving as bp  # noqa: E402
import clash_check as cc  # noqa: E402
import display_boards as dbm  # noqa: E402
import sightlines as sl  # noqa: E402
import stone_bridge as sb  # noqa: E402
from liushang_core import (BAMBOO, DISPLAY_BOARDS, GroundElementsModel, STONE_BRIDGE, SiteParameters,  # noqa: E402
                           WEST_LIFT)
from pump_room import MANHOLE_FRAME  # noqa: E402
from r8_metrics import (boards_report, bridge_clearance, default_params)  # noqa: E402
from site_details import polygon_minus_rect, _poly_area, tactile_strips  # noqa: E402

DOUBLE = ("pavilion_1", "lectern_south_1")


def _overlap(a, b, tol=1e-9):
    return min(a[1], b[1]) - max(a[0], b[0]) > tol and min(a[3], b[3]) - max(a[2], b[2]) > tol


@pytest.fixture(scope="module")
def site():
    return cc.detailed_site_solids(params=default_params())


# ---------------------------------------------------------------------------
# bamboo paving
# ---------------------------------------------------------------------------

def test_pavilion_field_is_bounded_by_footing_edges_and_keeps_posts_in_stone():
    f = bp.fields(default_params())[0]
    x0, x1, y0, y1 = f.rect
    feet = bp._footings(default_params())
    own = {n: r for pav, n, r in feet if pav == 1}
    assert x0 == pytest.approx(max(own["Footing_SW"][1], own["Footing_NW"][1]))
    assert y0 == pytest.approx(max(own["Footing_SW"][3], own["Footing_SE"][3]))
    assert y1 == pytest.approx(min(own["Footing_NW"][2], own["Footing_NE"][2]))
    # east edge = the nearer of pavilion 1's SE footing and pavilion 4's SW footing
    p4 = [r for pav, n, r in feet if pav == 4 and n == "Footing_SW"][0]
    assert x1 == pytest.approx(min(own["Footing_SE"][0], p4[0]))
    from export_pavilion_detail import build_cluster
    for pav, _, parts in build_cluster():
        for p in parts:
            if p.kind in ("post", "base_plate", "footing"):
                xs, ys = [v[0] for v in p.vertices], [v[1] for v in p.vertices]
                assert not _overlap(f.rect, (min(xs), max(xs), min(ys), max(ys))), (pav, p.name)


def test_boards_flush_seams_and_edges():
    for f in bp.fields(default_params(bamboo_paving_sites=DOUBLE)):
        boards = [p for p in bp.field_parts(f) if p.kind == "bamboo_board"]
        assert len(boards) == f.n_boards
        for b in boards:
            assert b.args[5] == pytest.approx(f.z_top)                   # flush with the stone / terrace top
            assert b.args[5] - b.args[4] == pytest.approx(BAMBOO["board_t_m"])
            assert b.args[1] - b.args[0] > b.args[3] - b.args[2]          # long side E-W
        ys = sorted((b.args[2], b.args[3]) for b in boards)
        assert ys[0][0] - f.rect[2] == pytest.approx(BAMBOO["edge_gap_m"])
        assert f.rect[3] - ys[-1][1] == pytest.approx(BAMBOO["edge_gap_m"])
        for a, c in zip(ys, ys[1:]):
            assert c[0] - a[1] == pytest.approx(BAMBOO["seam_m"])
        assert 0.12 <= f.board_w <= 0.16
        keels = [p for p in bp.field_parts(f) if p.kind == "bamboo_keel"]
        xs = sorted(0.5 * (k.args[0] + k.args[1]) for k in keels)
        assert max(b - a for a, b in zip(xs, xs[1:])) <= BAMBOO["keel_spacing_max_m"] + 1e-9
        assert all(k.args[4] == pytest.approx(bp.tray_z(f)) for k in keels)


def test_bamboo_keeps_manhole_tactile_drain_and_pool_edge():
    p = default_params(bamboo_paving_sites=DOUBLE)
    g = GroundElementsModel(p)
    reach = 0.20
    mh = (MANHOLE_FRAME[0] - reach, MANHOLE_FRAME[1] + reach, MANHOLE_FRAME[2] - reach, MANHOLE_FRAME[3] + reach)
    for f in bp.fields(p):
        assert not _overlap(f.rect, mh)                                        # lid opening range
        for name, _, box in tactile_strips(g):
            assert not _overlap(f.rect, box[:4]), name                         # stair / lift warning strips
        assert f.rect[2] >= p.south_margin + 0.2                               # south edge drain band untouched
        assert f.rect[3] <= p.pool_south_y - p.step_width_south - 0.15 + 1e-9  # stops at the tier-2 coping / pool edge
        from lectern_detail import lectern_parts_for_spec
        for lc in g.build_lecterns():
            # nothing of the lectern that stands on the floor may sit on the boards (the desk lip may overhang)
            for part in lectern_parts_for_spec(lc):
                foot = [v for v in part.vertices if v[2] <= lc.zmin + 1e-6]
                if len(foot) >= 3:
                    xs, ys = [v[0] for v in foot], [v[1] for v in foot]
                    assert not _overlap(f.rect, (min(xs), max(xs), min(ys), max(ys))), part.name


def test_terrace_is_recessed_only_under_the_field(tmp_path):
    import detailed_3d_model as dm

    p = default_params(bamboo_paving_sites=DOUBLE)
    m = rhino3dm.File3dm.Read(dm.export_detailed_3dm(out_path=str(tmp_path / "b.3dm"), params=p))
    names = [o.Attributes.Name for o in m.Objects]
    assert "SW_Terrace_South_BambooTray_Pav1" in names
    assert "Zone_tier2_view_BambooTray_LecternS1" in names
    sw = ((0.0, 0.60), (6.00, 0.60), (3.78, 2.82), (0.0, 2.82))
    f = bp.fields(p)[0]
    pieces = polygon_minus_rect(sw, f.rect)
    area = sum(_poly_area(pc) for pc in pieces) + (f.rect[1] - f.rect[0]) * (f.rect[3] - f.rect[2])
    assert area == pytest.approx(_poly_area(sw))                               # paving + tray = original panel


# ---------------------------------------------------------------------------
# stone bridge
# ---------------------------------------------------------------------------

def test_defaults_are_the_r10_decision():
    # 品丞拍板（TK-7Q4M-R10b）：仅亭下竹铺装 / 浅石拱 / 全长 1.10 石栏 / 主题板 1.30 / 导览板单面
    for p in (SiteParameters(), default_params()):
        assert p.bamboo_paving_sites == ("pavilion_1",)
        assert p.east_bridge_style == "arch"
        assert p.east_bridge_rail == "full"
        assert p.display_boards_enabled is True
    assert DISPLAY_BOARDS["theme"]["top_z"] == pytest.approx(1.30)
    for bd in dbm.boards(default_params()):
        assert len([q for q in bd.parts() if q.kind == "board_face"]) == 1, bd.key     # single-sided
    kinds = {q.kind for q in sb.bridge_parts(default_params())}
    assert "bridge_voussoir" in kinds and "bridge_keystone" in kinds
    assert not any(q.name.startswith("EastBridge_StoneBeam_") for q in sb.bridge_parts(default_params()))


def test_beam_bridge_keeps_clearance_and_arch_does_not():
    beam = bridge_clearance(default_params(east_bridge_style="beam"))
    arch = bridge_clearance(default_params(east_bridge_style="arch"))
    assert beam["ok"] and beam["min_clearance_m"] >= STONE_BRIDGE["clearance_min_m"] - 1e-6
    # the accepted trade-off: deck +0.40 locked -> the arch's haunches sit on the +0.05 curbs, so the east-bank
    # side of the water has less than the 0.20 benchmark (measured 0.062 m, about 38 % of the water width)
    assert not arch["ok"] and arch["min_clearance_m"] == pytest.approx(0.062, abs=0.002)
    assert arch["share_of_water_width_below_required"] == pytest.approx(0.38, abs=0.02)
    assert arch["max_clearance_m"] == pytest.approx(0.24, abs=0.01)
    # the main model is the arch: its measured clearance is the arch's, not the beam's
    assert bridge_clearance(default_params())["min_clearance_m"] == arch["min_clearance_m"]


def test_walking_profile_follows_core_spec():
    for style in ("beam", "arch"):
        p = default_params(east_bridge_style=style)
        f = sb.BridgeFrame(p)
        g = GroundElementsModel(p)
        assert f.deck_z == pytest.approx(p.bridge_deck_z)
        assert (f.x0, f.x1) == pytest.approx((g.build_east_bridge().xmin, g.build_east_bridge().xmax))
        tops = sorted(b[5] for _, b in f.west_steps())
        assert tops == pytest.approx(sorted(s.zmax for s in g.build_east_bridge_stairs() if s.zmax > s.zmin + 1e-6))
        deck_parts = [q for q in sb.bridge_parts(p) if q.kind == "bridge_beam"]
        assert max(q.args[5] for q in deck_parts) == pytest.approx(p.bridge_deck_z)


def test_guard_height_where_fall_exceeds_070_and_rail_geometry():
    for rail in ("full", "low_span"):
        p = default_params(east_bridge_rail=rail)
        for band in sb.fall_report(p):
            if band["guard_required"]:
                assert band["guard_m"] is not None and band["guard_m"] >= 1.10 - 1e-9, band
        f = sb.BridgeFrame(p)
        xs = f.post_xs()
        assert max(b - a for a, b in zip(xs, xs[1:])) <= STONE_BRIDGE["post_spacing_max_m"] + 1e-9
        for q in sb.balustrade_parts(f):
            if q.shape == "xz" and q.kind in ("bridge_post", "bridge_panel") and "Baluster" not in q.name:
                (xa, za), (xb, zb) = q.args[0][0], q.args[0][1]
                assert za == pytest.approx(f.line_z(xa)) and zb == pytest.approx(f.line_z(xb)), q.name   # bears on deck / cheek
    full = sb.bay_heights(sb.BridgeFrame(default_params(east_bridge_rail="full")))
    assert all(h == pytest.approx(1.10) for h in full)
    # R8 comparison (low_span): bays over the water drop to 0.65, the bridge-head / upper-stair bays keep 1.10
    low = sb.bay_heights(sb.BridgeFrame(default_params(east_bridge_rail="low_span")))
    assert low != full
    assert set(round(h, 2) for h in low) == {0.65, 1.10}
    assert low[0] == pytest.approx(1.10)
    for band in sb.fall_report(default_params(east_bridge_rail="low_span")):
        if band["below"].startswith("channel bed"):
            assert band["guard_m"] == pytest.approx(STONE_BRIDGE["rail_low_h_m"])


def test_bridge_plan_limits_and_clear_width():
    p = default_params()
    for q in sb.bridge_parts(p):
        y0, y1 = sb._yr(q)
        assert y1 <= STONE_BRIDGE["north_limit_y"] + 1e-9, q.name               # weir south cheeks start at 7.43
        assert y0 >= p.bridge_south_limit_y - 1e-9, q.name
    cw = sb.clear_widths(p)
    assert cw["between_posts_m"] == pytest.approx(1.29, abs=1e-3)
    assert cw["between_panels_m"] == pytest.approx(1.35, abs=1e-3)
    # reported honestly: the post pinch is below the crowd-flow width (old cable rail was 1.29 too)
    assert cw["between_posts_m"] < cw["required_width_m"] < cw["walkway_spec_m"]


@pytest.mark.parametrize("kw", [dict(), dict(east_bridge_style="beam"), dict(east_bridge_rail="low_span"),
                                dict(east_bridge_style="beam", east_bridge_rail="low_span"),
                                dict(bamboo_paving_sites=DOUBLE)])
def test_r8_parts_do_not_clash(kw):
    solids = cc.detailed_site_solids(params=default_params(**kw))
    new = [s for s in solids if s.name.startswith(("EastBridge_", "Bamboo_", "DisplayBoard_"))]
    lo = np.min([s.bbox[:3] for s in new], 0) - 0.3
    hi = np.max([s.bbox[3:] for s in new], 0) + 0.3
    rest = [s for s in solids if not s.name.startswith(("EastBridge_", "Bamboo_", "DisplayBoard_"))
            and np.all(s.bbox[:3] < hi) and np.all(s.bbox[3:] > lo)]
    found, _ = cc.find_clashes(new, rest)
    assert not found, [(c.a, c.b, c.depth_m) for c in found[:5]]
    for pre in ("EastBridge_", "Bamboo_", "DisplayBoard_"):
        own = [s for s in new if s.name.startswith(pre)]
        assert not cc.find_clashes(own)[0], pre


def test_clash_check_sees_a_displaced_baluster():
    p = default_params()
    parts = sb.balustrade_parts(sb.BridgeFrame(p))
    post = [q for q in parts if q.name == "EastBridge_Post_N_3"][0]
    panel = [q for q in parts if q.name == "EastBridge_Panel_N_3"][0]
    prof, y0, y1 = post.args
    moved = post._replace(args=([(x + 0.05, z) for x, z in prof], y0, y1))
    assert not cc.find_clashes([sl.prim_solid(post)], [sl.prim_solid(panel)])[0]
    assert cc.find_clashes([sl.prim_solid(moved)], [sl.prim_solid(panel)])[0]


# ---------------------------------------------------------------------------
# display boards
# ---------------------------------------------------------------------------

def test_display_count_and_positions():
    p = default_params()
    g = GroundElementsModel(p)
    assert len(g.build_lecterns()) == 3 and len(dbm.boards(p)) == 2
    guide, theme = [b for b in dbm.boards(p)]
    # guide: plinth inside the mirror pool water, reader in the colonnade bay between columns 12 and 13
    fp = guide.footprint()
    assert all(24.65 < q[0] < 33.55 and 9.70 < q[1] < 10.65 for q in fp)
    rz = guide.reader_zone()
    assert all(29.05 <= q[0] <= 31.20 for q in rz)
    assert min(q[1] for q in rz) >= 10.70 - 0.01
    assert guide.base == pytest.approx(p.ne_basin_bottom_z)                       # stands on the pool bed
    # theme: in the tier-1 SE pocket, clear of stair foot, lift doors and the bridge foot
    for q in theme.footprint() + theme.reader_zone():
        assert 24.65 <= q[0] <= 27.25 and 4.65 - 1e-6 <= q[1] <= 7.43
    lift = g.build_west_lift()
    assert min(q[0] for q in theme.footprint()) - lift.xmax > 1.5


def test_board_passages_and_sightlines(site):
    rep = boards_report(default_params(), site)
    assert rep["display_count"] == {"lecterns_kept": 3, "vertical_boards_new": 2}
    assert rep["guide"]["passage"]["colonnade_left_beside_reader_m"] >= 1.20
    tp = rep["theme"]["passage"]
    assert tp["north_of_board_to_cascade_cheek_m"] >= 0.90 and tp["east_of_board_to_tier2_coping_m"] >= 0.90
    # 抬头见物 (standing): the surfacing showcases and most of the cascade inflow are seen over the board top
    assert rep["theme"]["look_up_stand_emergence"]["visible"] >= 0.9
    assert rep["theme"]["look_up_stand_nappe_2+basin_3"]["visible"] >= 0.6
    # others' views to the water: the theme board blocks little (standing), reported for seated too
    assert rep["theme"]["others_views"]["stand"]["blocked_share"] <= 0.02
    assert rep["theme"]["others_views"]["seat"]["blocked_share"] <= 0.08


def test_mirror_pool_water_makes_room_for_the_plinth(site):
    plinth = [s for s in site if s.name == "DisplayBoard_Guide_Plinth"][0]
    water = [s for s in site if s.name.startswith("NE_MirrorPool_StillWater")]
    assert len(water) >= 2
    assert not cc.find_clashes([plinth], water)[0]
    bed = [s for s in site if s.name == "NE_MirrorPool_Obsidian_Bed"][0]
    assert plinth.bbox[2] == pytest.approx(bed.bbox[5])


def test_r8_layers_and_named_views(tmp_path):
    import detailed_3d_model as dm

    m = rhino3dm.File3dm.Read(dm.export_detailed_3dm(out_path=str(tmp_path / "v.3dm")))
    layers = {m.Layers[i].Name: i for i in range(len(m.Layers))}
    for name, prefix in (("L4_East_Stone_Bridge", "EastBridge_"), ("L4_Bamboo_Paving", "Bamboo_"),
                         ("L4_Display_Boards", "DisplayBoard_")):
        objs = [o for o in m.Objects if (o.Attributes.Name or "").startswith(prefix)]
        assert objs and all(o.Attributes.LayerIndex == layers[name] for o in objs), name
        assert all(o.Geometry.IsValid for o in objs)
    views = [m.NamedViews[i].Name for i in range(len(m.NamedViews))]
    assert [v for v, *_ in dm.R8_NAMED_VIEWS] == [v for v in views if v.startswith("R8_")]
