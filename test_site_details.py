# -*- coding: utf-8 -*-
"""TK-7Q4M-R5 polish: stair/lift accessibility detailing, night lighting, L4 sublayers."""
import pytest

from liushang_core import GroundElementsModel, SiteParameters, WEST_LIFT
from pump_room import MANHOLE_FRAME, MANHOLE_LID
import site_details as sd

G = GroundElementsModel(SiteParameters())


def _overlap2(a, b):
    return a[0] < b[1] - 1e-9 and b[0] < a[1] - 1e-9 and a[2] < b[3] - 1e-9 and b[2] < a[3] - 1e-9


def test_every_tread_and_the_landing_has_a_contrasting_nosing():
    landing, flight = G.build_west_stair_segments()
    steps = G.build_west_stair_steps()
    nos = sd.stair_nosings(G)
    assert len(nos) == len(steps) + 1
    for (name, kind, (x0, x1, y0, y1, z0, z1)), tread in zip(nos, [landing] + steps):
        assert kind == "nosing"
        assert y1 == pytest.approx(tread.ymax) and y1 - y0 == pytest.approx(sd.NOSING_DEPTH)
        assert z0 == pytest.approx(tread.zmax) and z1 - z0 == pytest.approx(sd.NOSING_PROUD)   # sits on the tread
        assert flight.xmin < x0 < x1 < flight.xmax


def test_tactile_strips_at_stair_top_bottom_and_lift_doors():
    landing, flight = G.build_west_stair_segments()
    t = {n: b for n, _, b in sd.tactile_strips(G)}
    top, bot = t["Tactile_WestStair_Top"], t["Tactile_WestStair_Bottom"]
    assert landing.ymax - top[3] == pytest.approx(sd.TACTILE_SETBACK)
    assert top[4] == pytest.approx(0.0) and bot[4] == pytest.approx(-1.0)
    # R6 踏宽 0.30 后楼梯脚到一级池岸压顶 0.35 m：盲道放满 0.30（R5 只有 0.25）
    assert bot[3] - bot[2] == pytest.approx(sd.TACTILE_DEPTH)
    assert G.p.pool_south_y - 0.15 - flight.ymax >= sd.TACTILE_DEPTH
    assert t["Tactile_WestLift_EastDoor"][4] == pytest.approx(-0.5)
    assert t["Tactile_WestLift_NorthDoor"][4] == pytest.approx(-1.0)


def test_lift_east_door_lands_wholly_on_tier2_floor():
    door = [q for q in G.build_west_lift_parts() if q.kind == "lift_door" and q.zmin == pytest.approx(-0.5)][0]
    y_coping = G.p.pool_south_y - G.p.step_width_south - 0.15
    assert door.ymax <= y_coping + 1e-9 and door.ymax - door.ymin == pytest.approx(WEST_LIFT["door_w"])


def test_riser_leds_one_per_riser_on_the_riser_face():
    d = G.west_stair_design()
    leds = sd.riser_leds(G)
    assert len(leds) == d["risers"]
    for k, (_, kind, (x0, x1, y0, y1, z0, z1)) in enumerate(leds, start=1):
        y_face = d["flight_y0"] + (k - 1) * d["tread_m"]
        assert kind == "light" and y0 == pytest.approx(y_face)
        assert -k * d["riser_m"] < z0 < z1 < -(k - 1) * d["riser_m"]          # between the two treads


def test_lectern_reading_lights_sit_on_back_panels():
    lights = sd.lectern_lights(G)
    lect = G.build_lecterns()
    assert len(lights) == len(lect) == 3
    for (_, _, box), spec in zip(lights, lect):
        assert box[4] == pytest.approx(spec.zmax)
        assert spec.xmin <= box[0] < box[1] <= spec.xmax and spec.ymin <= box[2] < box[3] <= spec.ymax


def test_uplights_avoid_manhole_and_pool_led_stops_at_east_coping():
    ups = sd.pavilion_uplights(G, [MANHOLE_FRAME, MANHOLE_LID])
    assert 12 <= len(ups) <= 16
    assert not any(_overlap2(b, k) for _, _, b in ups for k in (MANHOLE_FRAME, MANHOLE_LID))
    (_, _, pool), = sd.pool_edge_led(G)
    assert pool[1] <= 24.45 + 1e-9 and pool[2] == pytest.approx(6.65)


def test_detailed_model_sublayers_and_lighting_layer(tmp_path):
    rhino3dm = pytest.importorskip("rhino3dm")
    from collections import Counter

    from detailed_3d_model import L4_SUBLAYERS, export_detailed_3dm

    path = export_detailed_3dm(out_path=str(tmp_path / "d.3dm"))
    m = rhino3dm.File3dm.Read(path)
    names = [layer.Name for layer in m.Layers]
    by_layer = Counter(names[o.Attributes.LayerIndex] for o in m.Objects)
    assert by_layer["L4_Architectural_Elements"] == 0                      # everything routed to sublayers
    parent = [layer for layer in m.Layers if layer.Name == "L4_Architectural_Elements"][0]
    for sub_name, _, _ in L4_SUBLAYERS:
        sub = [layer for layer in m.Layers if layer.Name == sub_name][0]
        assert sub.ParentLayerId == parent.Id and by_layer[sub_name] > 0, sub_name
    lights = [n for n, k, _ in sd.all_details(G, [MANHOLE_FRAME, MANHOLE_LID]) if k == "light"]
    assert by_layer["L5_Night_Lighting"] == len(lights)


def _cylinder_axis(brep):
    """(start, end, radius) of a capped cylinder brep, from its two closed cap edges."""
    import numpy as np
    caps = []
    for i in range(len(brep.Edges)):
        e = brep.Edges[i]
        dom = e.Domain
        pts = np.array([[e.PointAt(dom.T0 + (dom.T1 - dom.T0) * k / 12).X,
                         e.PointAt(dom.T0 + (dom.T1 - dom.T0) * k / 12).Y,
                         e.PointAt(dom.T0 + (dom.T1 - dom.T0) * k / 12).Z] for k in range(13)])
        if np.linalg.norm(pts[0] - pts[-1]) < 1e-9 and np.ptp(pts, 0).max() > 1e-6:   # closed circle
            c = pts[:12].mean(0)
            caps.append((c, float(np.linalg.norm(pts[:12] - c, axis=1).mean())))
    assert len(caps) == 2
    return caps[0][0], caps[1][0], caps[0][1]


def test_delivered_stair_geometry_measured_from_3dm(tmp_path):
    """Vera TK-V7R2 / -R1: measure the exported stair itself -- no fixed first/last levels,
    every step, the whole handrail chain, posts and the landing guard."""
    rhino3dm = pytest.importorskip("rhino3dm")
    import numpy as np

    from detailed_3d_model import export_detailed_3dm

    m = rhino3dm.File3dm.Read(export_detailed_3dm(out_path=str(tmp_path / "s.3dm")))
    objs = [((o.Attributes.Name or ""), o.Geometry) for o in m.Objects]

    def verts(g):
        return np.array([(v.Location.X, v.Location.Y, v.Location.Z) for v in g.Vertices])

    landing = verts(next(g for n, g in objs if n.startswith("西楼梯顶平台(")))
    steps = sorted((verts(g) for n, g in objs if n.startswith("西楼梯第") and n.endswith("级踏步")),
                   key=lambda v: v[:, 1].min())
    assert len(steps) >= 3
    foot = (0.5 * (landing[:, 0].min() + landing[:, 0].max()), steps[-1][:, 1].max() + 0.10)
    floor = [verts(g) for n, g in objs if n.startswith("Zone_tier1_view")
             and verts(g)[:, 0].min() <= foot[0] <= verts(g)[:, 0].max()
             and verts(g)[:, 1].min() <= foot[1] <= verts(g)[:, 1].max()]
    assert floor, "no tier-1 floor found at the stair foot"
    levels = [landing[:, 2].max()] + [s_[:, 2].max() for s_ in steps] + [floor[0][:, 2].max()]
    risers = -np.diff(levels)
    assert np.all(risers >= 0.10 - 1e-9) and np.all(risers <= 0.15 + 1e-9), risers
    assert np.ptp(risers) < 1e-6                                           # equal risers, every step
    treads = [s_[:, 1].max() - s_[:, 1].min() for s_ in steps]
    assert all(t >= 0.30 - 1e-9 for t in treads) and np.ptp(treads) < 1e-9
    widths = [s_[:, 0].max() - s_[:, 0].min() for s_ in steps] + [landing[:, 0].max() - landing[:, 0].min()]
    assert np.ptp(widths) < 1e-9
    ys = [landing[:, 1].max()] + [s_[:, 1].max() for s_ in steps]
    for s_, y_prev in zip(steps, ys):                                       # contiguous flight
        assert s_[:, 1].min() == pytest.approx(y_prev)
    nosings = [(s_[:, 1].max(), s_[:, 2].max()) for s_ in steps[:-1]] + [(landing[:, 1].max(), landing[:, 2].max())]

    clear = []
    for side in ("West", "East"):
        segs = [_cylinder_axis(g) for n, g in objs if n.startswith("WestStair_Handrail_%s_" % side)]
        segs = [(a, b, r) if a[1] <= b[1] else (b, a, r) for a, b, r in segs]
        segs.sort(key=lambda t: t[0][1])
        for (a0, b0, _), (a1, b1, _) in zip(segs, segs[1:]):
            assert np.linalg.norm(b0 - a1) < 1e-3                          # unbroken chain
        assert segs[0][0][1] <= ys[0] - 0.29 and segs[-1][1][1] >= steps[-1][:, 1].max() + 0.29   # 0.3 m extensions
        for yn, zn in nosings:                                              # 0.90 above every nosing
            for a, b, r in segs:
                if a[1] - 1e-9 <= yn <= b[1] + 1e-9 and b[1] > a[1]:
                    z = a[2] + (b[2] - a[2]) * (yn - a[1]) / (b[1] - a[1])
                    assert z - zn == pytest.approx(0.90, abs=0.005)
                    break
            else:
                pytest.fail("no handrail over nosing at y=%.3f" % yn)
        clear.append((np.mean([0.5 * (a[0] + b[0]) for a, b, _ in segs]), segs[0][2]))
        posts = [_cylinder_axis(g) for n, g in objs if n.startswith("WestStair_Stanchion_%s_" % side)]
        post_y = sorted(0.5 * (a[1] + b[1]) for a, b, _ in posts)
        assert post_y[0] == pytest.approx(ys[0], abs=0.01) and post_y[-1] == pytest.approx(steps[-1][:, 1].max(), abs=0.01)
    (wx, wr), (ex, er) = clear
    assert (ex - er) - (wx + wr) == pytest.approx(1.10, abs=2e-3)          # clear width between inner faces
    a, b, r = _cylinder_axis(next(g for n, g in objs if n == "WestStair_Landing_EastGuardRail"))
    assert min(a[1], b[1]) <= landing[:, 1].min() + 0.05                    # guard from the landing's south end
    assert a[2] == pytest.approx(landing[:, 2].max() + 0.90, abs=1e-6)


def test_lectern_lip_has_weep_gaps_and_slips_are_clear_of_it():
    """R6 final lectern: the lip is split by 10 mm weep gaps so the 30 deg desk drains."""
    from lectern_detail import LIP_GAP, lectern_parts_for_spec
    from pavilion_detail import is_closed_manifold
    import clash_check as cc

    spec = G.build_lecterns()[0]
    parts = lectern_parts_for_spec(spec)
    lips = sorted((p for p in parts if "_Lip_" in p.name), key=lambda p: min(v[0] for v in p.vertices))
    assert len(lips) == 5 and all(is_closed_manifold(p) for p in lips)
    spans = [(min(v[0] for v in p.vertices), max(v[0] for v in p.vertices)) for p in lips]
    gaps = [b0 - a1 for (_, a1), (b0, _) in zip(spans, spans[1:])]
    assert all(g == pytest.approx(LIP_GAP, abs=1e-9) for g in gaps)
    sol = [cc.solid_from_part(p, "L") for p in parts]
    assert cc.find_clashes(sol)[0] == []


def test_shaft_cut_tier_pieces_leave_the_shaft_open():
    """R6 (Vera R2): the pieces GH and the detailed model use contain no part of the shaft,
    and together with the shaft they make up the original zones."""
    from liushang_core import SiteGeometryBuilder, SiteParameters
    rect = WEST_LIFT["x"] + WEST_LIFT["y"]
    pieces = sd.shaft_cut_tier_pieces()
    zones = {z.key: z for z in SiteGeometryBuilder(SiteParameters()).build_zones()}
    for key in ("tier1_view", "tier2_view", "tier3_channel"):
        mine = [p for n, _, p in pieces if n.startswith("Zone_%s_" % key)]
        over = sum(sd._poly_area(sd._clip_halfplane(sd._clip_halfplane(sd._clip_halfplane(sd._clip_halfplane(
            p, 0, rect[0], True), 0, rect[1], False), 1, rect[2], True), 1, rect[3], False) or [(0, 0)] * 3) for p in mine)
        assert over < 1e-9, key
        whole = zones[key].area_m2
        cut = sd._poly_area(sd._clip_halfplane(sd._clip_halfplane(sd._clip_halfplane(sd._clip_halfplane(
            list(zones[key].vertices_xy), 0, rect[0], True), 0, rect[1], False), 1, rect[2], True), 1, rect[3], False) or [(0, 0)] * 3)
        assert sum(sd._poly_area(p) for p in mine) + cut == pytest.approx(whole, abs=1e-6)
    risers = sd.shaft_cut_risers()
    for name, pts in risers:                     # no riser face inside the shaft footprint
        xs, ys = [q[0] for q in pts], [q[1] for q in pts]
        inside = rect[0] + 1e-9 < 0.5 * (min(xs) + max(xs)) < rect[1] - 1e-9 and rect[2] < ys[0] < rect[3]
        assert not inside, name
    assert any(n.startswith("Riser_E2_") and n.endswith("_2") for n, _ in risers)   # E2 split around the shaft
