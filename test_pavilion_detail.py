# -*- coding: utf-8 -*-
import math

import pytest

from pavilion_detail import (
    CLUSTER_ADJUSTMENTS,
    NO_ADJUST,
    ShellFrame,
    ShellRoofParameters,
    default_specs,
    is_closed_manifold,
    part_mesh,
    pavilion_detail_parts,
    bracket_plane,
    rib_x_positions,
    signed_volume,
)
from pump_room import footing_keepouts
from pavilion_roof import PAVILION_LAYOUT, RoofParameters, pavilion_specs, roof_bounds

SPECS = default_specs(len(PAVILION_LAYOUT))
PARAM_CASES = [
    ShellRoofParameters(),
    ShellRoofParameters(crown_ratio=0.0, edge_thickness_m=0.03, crown_thickness_m=0.03),
    ShellRoofParameters(crown_ratio=0.20, peak_u=0.30, peak_v=0.70, crown_thickness_m=0.14,
                        overhang_m=0.045, grid_step_m=0.25, rib_spacing_m=0.15,
                        gutter_width_m=0.08, gutter_depth_m=0.10, include_footing=False),
]


def _clip(poly, axis, value, keep_greater):
    out = []
    for i, cur in enumerate(poly):
        prev = poly[i - 1]
        cin = cur[axis] >= value if keep_greater else cur[axis] <= value
        pin = prev[axis] >= value if keep_greater else prev[axis] <= value
        if cin != pin:
            t = (value - prev[axis]) / (cur[axis] - prev[axis])
            out.append((prev[0] + t * (cur[0] - prev[0]), prev[1] + t * (cur[1] - prev[1])))
        if cin:
            out.append(cur)
    return out


def _projected_overlap_area(part, rect):
    """Exact total plan area of the part's faces over the rectangle (x0, x1, y0, y1):
    every triangle's projection clipped to the rectangle (vertical faces add nothing)."""
    x0, x1, y0, y1 = rect
    total = 0.0
    for f in part.faces:
        for tri in ((f[0], f[1], f[2]), (f[0], f[2], f[3])) if len(f) == 4 else (tuple(f),):
            poly = [part.vertices[i][:2] for i in tri]
            for axis, value, keep in ((0, x0, True), (0, x1, False), (1, y0, True), (1, y1, False)):
                poly = _clip(poly, axis, value, keep)
                if not poly:
                    break
            if len(poly) >= 3:
                total += 0.5 * abs(sum(poly[i - 1][0] * poly[i][1] - poly[i][0] * poly[i - 1][1]
                                       for i in range(len(poly))))
    return total


def _parts(spec, params):
    return {p.name: p for p in pavilion_detail_parts(spec, params)}


def _bbox(part):
    xs, ys, zs = zip(*part.vertices)
    return min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)


@pytest.mark.parametrize("params", PARAM_CASES)
@pytest.mark.parametrize("spec", SPECS)
def test_every_part_is_a_closed_outward_solid_inside_the_roof_outline(spec, params):
    outline = roof_bounds(spec, RoofParameters(overhang_m=params.overhang_m))
    parts = list(pavilion_detail_parts(spec, params))
    assert len({p.name for p in parts}) == len(parts)
    for part in parts:
        assert all(len(f) == 4 for f in part.faces), part.name  # GH _roof_brep unpacks quads
        assert is_closed_manifold(part), part.name
        assert signed_volume(part) > 0.0, part.name
        if part.kind == "footing":
            continue  # below grade; may be pushed off the outline by pump-room concrete
        x0, x1, y0, y1, _, _ = _bbox(part)
        assert outline[0] - 1e-9 <= x0 and x1 <= outline[1] + 1e-9, part.name
        assert outline[2] - 1e-9 <= y0 and y1 <= outline[3] + 1e-9, part.name


@pytest.mark.parametrize("spec", SPECS)
def test_footings_bear_under_their_post_and_avoid_pump_room_concrete(spec):
    params = ShellRoofParameters()
    frame = ShellFrame(spec, params)
    parts = _parts(spec, params)
    for label, px, py, _ in frame.posts:
        fx0, fx1, fy0, fy1, fz0, fz1 = _bbox(parts["Footing_" + label])
        assert fx0 < px + 0.04 and px - 0.04 < fx1 and fy0 < py + 0.04 and py - 0.04 < fy1
        assert fz1 == pytest.approx(frame.base - params.footing_top_drop)
        for k in footing_keepouts():
            assert not (fx0 < k[1] - 1e-9 and k[0] < fx1 - 1e-9 and fy0 < k[3] - 1e-9
                        and k[2] < fy1 - 1e-9 and fz0 < k[5] - 1e-9 and k[4] < fz1 - 1e-9), (label, k)


def test_rhino3dm_meshes_are_valid_and_closed():
    rhino3dm = pytest.importorskip("rhino3dm")
    for spec in SPECS:
        for part in pavilion_detail_parts(spec):
            mesh = part_mesh(part, rhino3dm)
            assert mesh.IsValid and mesh.IsClosed, part.name


def test_posts_keep_existing_positions_and_heights():
    """Tops unchanged everywhere; positions unchanged except the documented
    CLUSTER_ADJUSTMENTS shifts (pav 1 NE only); posts stand on base plates."""
    slope = math.tan(math.radians(8.0))
    params = ShellRoofParameters()
    moved = 0
    for spec in SPECS:
        x0, x1, y0, y1, base, h_s = spec
        h_n = h_s - (y1 - y0) * slope
        expected = {
            "SW": (x0 + 0.04, y0 + 0.04, h_s), "SE": (x1 - 0.04, y0 + 0.04, h_s),
            "NW": (x0 + 0.04, y1 - 0.04, h_n), "NE": (x1 - 0.04, y1 - 0.04, h_n),
        }
        shifts = CLUSTER_ADJUSTMENTS.get(tuple(spec[:4]), NO_ADJUST).post_shift
        parts = _parts(spec, params)
        for label, (cx, cy, top) in expected.items():
            dx, dy = shifts.get(label, (0.0, 0.0))
            moved += (dx, dy) != (0.0, 0.0)
            assert dy == 0.0  # x-only moves keep the original post-top height
            bx = _bbox(parts["Post_" + label])
            assert bx == pytest.approx((cx + dx - 0.04, cx + dx + 0.04, cy - 0.04, cy + 0.04,
                                        base + params.base_plate_t, top))
    assert moved == 1


@pytest.mark.parametrize("params", PARAM_CASES)
def test_post_heads_bear_on_posts_and_reach_the_ring_beam(params):
    for spec in SPECS:
        frame = ShellFrame(spec, params)
        parts = _parts(spec, params)
        for label, px, py, top in frame.posts:
            plate = _bbox(parts["CapPlate_" + label])
            assert plate[4] == pytest.approx(top)
            assert ((plate[0] + plate[1]) / 2, (plate[2] + plate[3]) / 2) == pytest.approx((px, py))
            bracket = parts["Bracket_" + label]
            low = [v for v in bracket.vertices if abs(v[2] - plate[5]) < 1e-9]
            high = [v for v in bracket.vertices if v not in low]
            assert len(low) == 4 and len(high) == 4
            plane = bracket_plane(frame, px, py)
            for x, y, z in high:
                assert z == pytest.approx(plane(x, y))
                assert z - plate[5] >= params.bracket_min_h - 1e-9
            # Measured against the delivered ring-beam meshes, not the soffit function:
            # every beam bottom corner above the bracket top lies on or above the plate,
            # at least one bears on it, and no slit exceeds 30 mm.
            h = params.bracket_top / 2
            gaps = []
            for beam in (q for q in parts.values() if q.kind == "ring_beam"):
                v = beam.vertices
                for i in range(len(v) // 4 - 1):          # bottom quads of the delivered beam mesh
                    a0, b0, a1, b1 = v[4 * i], v[4 * i + 1], v[4 * i + 4], v[4 * i + 5]
                    qx = sorted({q[0] for q in (a0, b0, a1, b1)})
                    qy = sorted({q[1] for q in (a0, b0, a1, b1)})
                    zq = {(q[0], q[1]): q[2] for q in (a0, b0, a1, b1)}
                    cx0, cx1 = max(qx[0], px - h), min(qx[-1], px + h)
                    cy0, cy1 = max(qy[0], py - h), min(qy[-1], py + h)
                    if cx0 <= cx1 and cy0 <= cy1:      # face overlaps the plate: test the clipped corners
                        for xc in (cx0, cx1):
                            for yc in (cy0, cy1):
                                uu = (xc - qx[0]) / (qx[-1] - qx[0])
                                tt = (yc - qy[0]) / (qy[-1] - qy[0])
                                zc = ((1 - uu) * (1 - tt) * zq[(qx[0], qy[0])] + uu * (1 - tt) * zq[(qx[-1], qy[0])]
                                      + (1 - uu) * tt * zq[(qx[0], qy[-1])] + uu * tt * zq[(qx[-1], qy[-1])])
                                gaps.append(zc - plane(xc, yc))
                    for u in (0.0, 0.25, 0.5, 0.75, 1.0):
                        for t in (0.0, 0.25, 0.5, 0.75, 1.0):
                            x, y, z = [(1 - u) * ((1 - t) * a0[k] + t * a1[k]) + u * ((1 - t) * b0[k] + t * b1[k])
                                       for k in range(3)]
                            if abs(x - px) <= h and abs(y - py) <= h:
                                gaps.append(z - plane(x, y))
            assert gaps, label
            # plate never above the beam soffit, bears on it (touches at a clipped corner),
            # widest slit under a beam < 30 mm
            assert min(gaps) > -1e-6 and min(gaps) < 1e-5 and max(gaps) < 0.03


def test_shell_edges_are_straight_and_crown_matches_parameters():
    params = ShellRoofParameters()
    for spec in SPECS:
        frame = ShellFrame(spec, params)
        shell = _parts(spec, params)["Shell"]
        sx0, sx1, sy0, sy1 = frame.shell
        rim = [v for v in shell.vertices
               if min(abs(v[0] - sx0), abs(v[0] - sx1), abs(v[1] - sy0), abs(v[1] - sy1)) < 1e-9]
        for x, y, z in rim:
            assert z == pytest.approx(frame.eave(y)) or z == pytest.approx(frame.eave(y) - params.edge_thickness_m)
        crown = frame.top(sx0 + (sx1 - sx0) * params.peak_u, sy0 + (sy1 - sy0) * params.peak_v)
        assert crown - frame.eave(sy0 + (sy1 - sy0) * params.peak_v) == pytest.approx(frame.rise)
        assert frame.rise == pytest.approx(params.crown_ratio * min(sx1 - sx0, sy1 - sy0))
        # The eave plane keeps the post-top fall to the north.
        assert frame.eave(sy1) < frame.eave(sy0)


def test_gutter_ring_is_flush_with_roof_outline_and_falls_north():
    params = ShellRoofParameters()
    for spec in SPECS:
        frame = ShellFrame(spec, params)
        gutter = _parts(spec, params)["Gutter_Fascia"]
        assert _bbox(gutter)[:4] == pytest.approx(frame.outer)
        floor = [v for v in gutter.vertices
                 if abs(v[2] - (frame.eave(v[1]) - params.gutter_depth_m + params.gutter_wall_m)) < 1e-9]
        south = max(v[2] for v in floor if v[1] < frame.post_y_s)
        north = min(v[2] for v in floor if v[1] > frame.post_y_n)
        assert north < south


def test_ribs_sit_between_ring_beams_and_follow_the_soffit():
    params = ShellRoofParameters()
    for spec in SPECS:
        frame = ShellFrame(spec, params)
        parts = _parts(spec, params)
        xs = rib_x_positions(frame)
        ribs = [p for p in parts.values() if p.kind == "rib"]
        assert len(ribs) == len(xs) >= 1
        sx0, sx1, _, _ = frame.shell
        assert sx0 + params.ring_beam_w < min(xs) and max(xs) < sx1 - params.ring_beam_w
        for rib in ribs:
            tops = rib.vertices[2::4] + rib.vertices[3::4]
            for x, y, z in tops:
                assert z == pytest.approx(frame.under_mesh(x, y))
                assert z == pytest.approx(frame.under(x, y), abs=0.006)


def test_drainage_runs_from_gutter_floor_to_bracket_top_at_north_posts():
    params = ShellRoofParameters()
    for spec in SPECS:
        frame = ShellFrame(spec, params)
        parts = _parts(spec, params)
        for label, px, py, top in frame.posts[2:]:
            leader = _bbox(parts["Leader_" + label])
            assert leader[5] == pytest.approx(frame.eave(leader[3]) - params.gutter_depth_m)
            assert (leader[0] + leader[1]) / 2 == pytest.approx(px)
            plane = bracket_plane(frame, px, py)
            assert leader[4] == pytest.approx(max(plane(x, y) for x in leader[:2] for y in leader[2:4]))
            assert leader[4] > top  # lands on the bracket, above the post
            spout = _bbox(parts["Spout_" + label])
            assert spout[2] == pytest.approx(py + 0.04)


def test_parameter_bounds_are_enforced():
    with pytest.raises(ValueError):
        ShellRoofParameters(crown_ratio=0.3)
    with pytest.raises(ValueError):
        ShellRoofParameters(overhang_m=0.06)
    with pytest.raises(ValueError):
        ShellRoofParameters(edge_thickness_m=0.06, crown_thickness_m=0.05)


def test_default_specs_match_gh_specs():
    from liushang_core import GroundElementsModel, SiteParameters

    assert default_specs(4) == pavilion_specs(None)
    live = pavilion_specs(GroundElementsModel(SiteParameters()))
    assert len(live) == 4
    for row, ref in zip(live, default_specs(4)):
        assert row == pytest.approx(ref)


def test_offline_export_writes_cluster(tmp_path):
    rhino3dm = pytest.importorskip("rhino3dm")
    import export_pavilion_detail as exp

    path = str(tmp_path / "p.3dm")
    counts = exp.export_3dm(path)
    model = rhino3dm.File3dm.Read(path)
    assert len(model.Objects) == sum(counts.values())
    assert counts["shell"] == counts["gutter"] == 4 and counts["post"] == 16
    assert all(o.Geometry.IsClosed for o in model.Objects)


# --------------------------------------------------------------------------
# rooflights (TK-7Q4M-R4)
# --------------------------------------------------------------------------

def test_skylights_can_be_switched_off():
    from pavilion_detail import skylight_rects
    off = ShellRoofParameters(skylight_pattern=0)
    for spec in SPECS:
        parts = list(pavilion_detail_parts(spec, off))
        assert not [p for p in parts if p.kind.startswith("skylight")]
        assert skylight_rects(ShellFrame(spec, off)) == ()
    with pytest.raises(ValueError):
        ShellRoofParameters(skylight_pattern=3)
    with pytest.raises(ValueError):
        ShellRoofParameters(skylight_length_ratio=0.8)


@pytest.mark.parametrize("pattern", [1, 2])
@pytest.mark.parametrize("spec", SPECS)
def test_skylights_sit_between_ribs_inside_ring_beams(spec, pattern):
    params = ShellRoofParameters(skylight_pattern=pattern)
    frame = ShellFrame(spec, params)
    assert frame.skylights, "every layout pavilion gets at least one rooflight"
    sx0, sx1, sy0, sy1 = frame.shell
    ribs = rib_x_positions(frame)
    for x0, x1, y0, y1 in frame.skylights:
        for r in ribs:  # never over a rib
            assert x1 <= r - params.rib_w / 2 - params.skylight_margin + 1e-9 or \
                x0 >= r + params.rib_w / 2 + params.skylight_margin - 1e-9
        assert y0 >= sy0 + params.ring_beam_w + params.skylight_margin - 1e-9
        assert y1 <= sy1 - params.ring_beam_w - params.skylight_margin + 1e-9
        assert x0 in frame.xs and x1 in frame.xs and y0 in frame.ys and y1 in frame.ys


def test_alternate_pattern_is_mirror_symmetric():
    params = ShellRoofParameters(skylight_pattern=2)
    for spec in SPECS:
        frame = ShellFrame(spec, params)
        sx0, sx1, _, _ = frame.shell
        mids = sorted(round(0.5 * (r[0] + r[1]) - sx0, 6) for r in frame.skylights)
        mirrored = sorted(round(sx1 - 0.5 * (r[0] + r[1]), 6) for r in frame.skylights)
        assert mids == pytest.approx(mirrored, abs=1e-6)


@pytest.mark.parametrize("spec", SPECS)
def test_skylight_kerb_upstand_and_glass_drain_north(spec):
    from pavilion_detail import skylight_glass_plane
    params = ShellRoofParameters()
    frame = ShellFrame(spec, params)
    parts = _parts(spec, params)
    shell = parts["Shell"]
    for n, rect in enumerate(frame.skylights):
        x0, x1, y0, y1 = rect
        kerb = parts["Skylight_{:02d}_Kerb".format(n + 1)]
        glass = parts["Skylight_{:02d}_Glass".format(n + 1)]
        # kerb lines the opening exactly (outer faces = opening reveals)
        assert _bbox(kerb)[:4] == pytest.approx(rect)
        assert _bbox(glass)[:4] == pytest.approx(rect)
        plane, low = skylight_glass_plane(frame, rect)
        # the opening is a real hole: no shell face covers any part of it in plan -- exact
        # clipped projection area, so no sampling gap (Vera TK-V7R2 / -R1: vertex-only and
        # then ray-grid checks could be passed by faces spanning the opening)
        assert _projected_overlap_area(shell, rect) < 1e-12
        # kerb top clears the shell top by the upstand all round (sampled densely)
        for k in range(21):
            for x, y in ((x0 + (x1 - x0) * k / 20, y0), (x0 + (x1 - x0) * k / 20, y1),
                         (x0, y0 + (y1 - y0) * k / 20), (x1, y0 + (y1 - y0) * k / 20)):
                assert plane(y) - frame.top(x, y) >= params.skylight_upstand - 2e-3
        # kerb bottom traces the soffit edge of the opening with a fixed drip:
        # no raw shell edge shows, nothing hangs down
        from pavilion_detail import skylight_kerb_stations
        for cx, cy, _, _ in skylight_kerb_stations(frame, rect):
            zs = [v[2] for v in kerb.vertices if abs(v[0] - cx) < 1e-9 and abs(v[1] - cy) < 1e-9]
            assert min(zs) == pytest.approx(frame.under(cx, cy) - params.skylight_drip)
            assert max(zs) == pytest.approx(plane(cy))
        # glazing falls north with the eave tilt -> sheds onto the shell, then the gutter
        assert plane(y1) < plane(y0)
        assert (plane(y0) - plane(y1)) / (y1 - y0) == pytest.approx(frame.slope)


@pytest.mark.parametrize("strip", [(0.0, 1.0), (0.4, 0.425), (0.991, 1.0), (0.0, 0.009)])
def test_hole_check_catches_any_face_over_the_opening(strip):
    """Guard for the guard: a full lid, and 25 mm / 9 mm strips spanning the opening at
    any position (Vera R1: a 25 mm strip between two ray columns passed)."""
    from pavilion_roof import RoofPart
    a, b = strip
    lid = RoofPart("lid", "t", ((a, 0, 0), (b, 0, 0), (b, 1, 0), (a, 1, 0)), ((0, 1, 2, 3),))
    assert _projected_overlap_area(lid, (0.0, 1.0, 0.0, 1.0)) == pytest.approx(b - a)
