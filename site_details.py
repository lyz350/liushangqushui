# -*- coding: utf-8 -*-
"""TK-7Q4M-R5 polish: stair/lift accessibility detailing and night-lighting points.

Pure Python boxes (name, kind, (x0, x1, y0, y1, z0, z1)) derived from
liushang_core, drawn by detailed_3d_model.py and checked by clash_check.py.
Every item sits on (touches) an existing surface; nothing is buried.

Values marked "经验" are working assumptions, not checked against code text.
"""

from __future__ import annotations

from typing import List, Tuple

from liushang_core import GroundElementsModel, LECTERN, WEST_LIFT

Box = Tuple[float, float, float, float, float, float]
Item = Tuple[str, str, Box]

NOSING_DEPTH = 0.05        # 防滑条进深（踏步前缘，深色对比）
NOSING_PROUD = 0.003
NOSING_SIDE_CLEAR = 0.05   # 让开扶手立柱
TACTILE_DEPTH = 0.30       # 提示盲道宽 0.30（GB 50763 3.2.2 据记忆：距踏步 0.25~0.50 m，宽 0.30~0.60）
TACTILE_SETBACK = 0.30
TACTILE_PROUD = 0.004
RISER_LED = (0.02, 0.01)   # 踢面灯带：高 20 mm、凸出 10 mm，位于上一级踏面下 20 mm
UPLIGHT = 0.10             # 亭柱埋地上照灯 100 方，距柱心 0.20（向亭内对角）
POOL_LED = (0.02, 0.01)    # 一级池岸压顶临水面灯带：高 20 mm、凸出 10 mm


def stair_nosings(g: GroundElementsModel) -> List[Item]:
    landing, flight = g.build_west_stair_segments()
    x0, x1 = flight.xmin + NOSING_SIDE_CLEAR, flight.xmax - NOSING_SIDE_CLEAR
    out = [("Nosing_WestStair_00", "nosing",
            (x0, x1, landing.ymax - NOSING_DEPTH, landing.ymax, landing.zmax, landing.zmax + NOSING_PROUD))]
    for k, st in enumerate(g.build_west_stair_steps(), start=1):
        out.append(("Nosing_WestStair_%02d" % k, "nosing",
                    (x0, x1, st.ymax - NOSING_DEPTH, st.ymax, st.zmax, st.zmax + NOSING_PROUD)))
    return out


def tactile_strips(g: GroundElementsModel) -> List[Item]:
    """提示盲道：楼梯顶（平台上，退后 0.30）、楼梯底（一级，受池岸限制只有 0.25 m）、升降平台东门 / 北门外。"""
    landing, flight = g.build_west_stair_segments()
    p = g.p
    pool_coping_y = p.pool_south_y - 0.15      # Tier1_Coping_South 起于 6.45
    out = [
        ("Tactile_WestStair_Top", "tactile",
         (flight.xmin, flight.xmax, landing.ymax - TACTILE_SETBACK - TACTILE_DEPTH, landing.ymax - TACTILE_SETBACK,
          landing.zmax, landing.zmax + TACTILE_PROUD)),
        ("Tactile_WestStair_Bottom", "tactile",
         (flight.xmin, flight.xmax, flight.ymax, min(flight.ymax + TACTILE_DEPTH, pool_coping_y),
          flight.zmin, flight.zmin + TACTILE_PROUD)),
    ]
    lift = g.build_west_lift()
    if lift is not None:
        dw = 0.5 * WEST_LIFT["door_w"]
        cx = 0.5 * (lift.xmin + lift.xmax)
        door_e = [q for q in g.build_west_lift_parts() if q.kind == "lift_door" and q.xmin >= lift.xmax - 0.05][0]
        out.append(("Tactile_WestLift_EastDoor", "tactile",
                    (lift.xmax, lift.xmax + TACTILE_DEPTH, door_e.ymin, door_e.ymax, -0.5, -0.5 + TACTILE_PROUD)))
        out.append(("Tactile_WestLift_NorthDoor", "tactile",
                    (cx - dw, cx + dw, lift.ymax, lift.ymax + TACTILE_DEPTH, -1.0, -1.0 + TACTILE_PROUD)))
    return out


def riser_leds(g: GroundElementsModel) -> List[Item]:
    """踢面灯带：每级踢面顶部（上一级踏面下 20 mm），照亮下一级踏面。"""
    flight = g.build_west_stair_segments()[1]
    d = g.west_stair_design()
    h, b = d["riser_m"], d["tread_m"]
    x0, x1 = flight.xmin + NOSING_SIDE_CLEAR, flight.xmax - NOSING_SIDE_CLEAR
    out = []
    for k in range(1, d["risers"] + 1):
        y_face = d["flight_y0"] + (k - 1) * b
        z_upper = -(k - 1) * h
        out.append(("Light_WestStair_Riser_%02d" % k, "light",
                    (x0, x1, y_face, y_face + RISER_LED[1], z_upper - 0.02 - RISER_LED[0], z_upper - 0.02)))
    return out


def lectern_lights(g: GroundElementsModel) -> List[Item]:
    """阅读台背板顶的条形阅读灯（压在背板顶面上，朝竹简打光）。"""
    from lectern_detail import BACK_Y, HEIGHT, INNER, _placer

    out = []
    for spec in g.build_lecterns():
        cx, cy = 0.5 * (spec.xmin + spec.xmax), 0.5 * (spec.ymin + spec.ymax)
        w = _placer(cx, cy, spec.zmin, spec.facing)
        pts = [w(x, y, 0.0) for x in (-INNER + 0.03, INNER - 0.03) for y in BACK_Y]
        xs, ys = [q[0] for q in pts], [q[1] for q in pts]
        out.append(("Light_" + spec.label.replace("竹简阅读台", "Lectern"), "light",
                    (min(xs), max(xs), min(ys), max(ys), spec.zmin + HEIGHT, spec.zmin + HEIGHT + 0.02)))
    return out


def pavilion_uplights(g: GroundElementsModel, keepouts=()) -> List[Item]:
    """亭柱埋地上照灯：每柱一盏，距柱心 0.20 向亭内对角；与检修井框等重叠者略去。"""
    from pavilion_detail import ShellFrame, ShellRoofParameters
    from pavilion_roof import pavilion_specs

    out = []
    for i, spec in enumerate(pavilion_specs(g), start=1):
        frame = ShellFrame(spec, ShellRoofParameters())
        x0, x1, y0, y1 = spec[:4]
        mx, my = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
        for label, px, py, _ in frame.posts:
            sx = 1.0 if mx > px else -1.0
            sy = 1.0 if my > py else -1.0
            cx, cy = px + sx * 0.20, py + sy * 0.20
            box = (cx - 0.5 * UPLIGHT, cx + 0.5 * UPLIGHT, cy - 0.5 * UPLIGHT, cy + 0.5 * UPLIGHT, frame.base, frame.base + 0.01)
            if any(box[0] < k[1] and k[0] < box[1] and box[2] < k[3] and k[2] < box[3] for k in keepouts):
                continue
            out.append(("Light_Pavilion_%d_Uplight_%s" % (i, label), "light", box))
    return out


def pool_edge_led(g: GroundElementsModel) -> List[Item]:
    """一级观赏区池岸压顶临水面线形灯（照水面，兼作夜间池岸警示）。"""
    p = g.p
    y = p.pool_south_y + 0.05          # Tier1_Coping_South 北面 y = 6.65
    x1 = p.pool_length_x - 0.15        # 止于东侧压顶回折 Tier1_Coping_East (x >= 24.45)
    return [("Light_Pool_Edge_Tier1", "light", (0.0, x1, y, y + POOL_LED[1], -1.03, -1.03 + POOL_LED[0]))]


def all_details(g: GroundElementsModel, keepouts=()) -> List[Item]:
    return (stair_nosings(g) + tactile_strips(g) + riser_leds(g) + lectern_lights(g)
            + pavilion_uplights(g, keepouts) + pool_edge_led(g))


# ---------------------------------------------------------------------------
# R6: lift shaft cut-outs shared by detailed_3d_model and the GH L4b battery
# ---------------------------------------------------------------------------

def _clip_halfplane(poly, axis, value, keep_greater):
    """Sutherland-Hodgman clip of a polygon against x (axis 0) or y (axis 1) = value."""
    def inside(p_):
        return p_[axis] >= value - 1e-12 if keep_greater else p_[axis] <= value + 1e-12

    out = []
    for i, cur in enumerate(poly):
        prev = poly[i - 1]
        if inside(cur):
            if not inside(prev):
                t = (value - prev[axis]) / (cur[axis] - prev[axis])
                out.append((prev[0] + t * (cur[0] - prev[0]), prev[1] + t * (cur[1] - prev[1])))
            out.append(tuple(cur))
        elif inside(prev):
            t = (value - prev[axis]) / (cur[axis] - prev[axis])
            out.append((prev[0] + t * (cur[0] - prev[0]), prev[1] + t * (cur[1] - prev[1])))
    return out


def _poly_area(poly):
    return 0.5 * abs(sum(poly[i - 1][0] * poly[i][1] - poly[i][0] * poly[i - 1][1] for i in range(len(poly))))


def polygon_minus_rect(poly, rect):
    """Polygon minus an axis-aligned rectangle (x0, x1, y0, y1) as up to four pieces:
    west of x0, east of x1, and the south / north parts of the x0..x1 band."""
    x0, x1, y0, y1 = rect
    inter = _clip_halfplane(_clip_halfplane(_clip_halfplane(_clip_halfplane(list(poly), 0, x0, True), 0, x1, False), 1, y0, True), 1, y1, False)
    if len(inter) < 3 or _poly_area(inter) <= 1e-9:
        return [list(poly)]                    # rectangle does not touch the polygon: keep it whole
    pieces = [
        _clip_halfplane(poly, 0, x0, False),
        _clip_halfplane(poly, 0, x1, True),
        _clip_halfplane(_clip_halfplane(_clip_halfplane(poly, 0, x0, True), 0, x1, False), 1, y0, False),
        _clip_halfplane(_clip_halfplane(_clip_halfplane(poly, 0, x0, True), 0, x1, False), 1, y1, True),
    ]
    return [pc for pc in pieces if len(pc) >= 3 and _poly_area(pc) > 1e-9]



def shaft_cut_tier_pieces(params=None):
    """Tier walking surfaces with the lift shaft cut out: [(name, z, polygon)].  The
    viewing tiers (and any other zone the shaft footprint touches) are split into
    pieces around the shaft rectangle; the others are returned whole."""
    from liushang_core import SiteGeometryBuilder, SiteParameters

    p = params or SiteParameters()
    out = []
    rect = WEST_LIFT["x"] + WEST_LIFT["y"]
    for z in SiteGeometryBuilder(p).build_zones():
        if z.key not in ("tier1_view", "tier2_view", "tier3_channel"):
            continue
        top = -p.channel_depth_h if z.key == "tier3_channel" else z.elevation_z
        pieces = polygon_minus_rect(z.vertices_xy, rect) if p.west_lift_enabled else [list(z.vertices_xy)]
        for k, poly in enumerate(pieces):
            out.append(("Zone_%s_%d" % (z.key, k + 1), top, [tuple(q) for q in poly]))
    return out


def shaft_cut_risers(params=None):
    """Vertical step faces along E1/E2/E3 (from each tier edge down one drop), split
    where they cross the lift shaft: [(name, [4 corner points])]."""
    from liushang_core import SiteGeometryBuilder, SiteParameters

    p = params or SiteParameters()
    d = p.total_drop_m / 3.0
    lines = SiteGeometryBuilder(p).get_step_polylines()
    x0, x1, y0, y1 = WEST_LIFT["x"] + WEST_LIFT["y"]
    out = []
    for k, key in enumerate(("E1", "E2", "E3")):
        ztop = -k * d
        pts = lines[key]
        for i, (a, b) in enumerate(zip(pts, pts[1:])):
            segs = [(a, b)]
            if p.west_lift_enabled and abs(a[1] - b[1]) < 1e-12 and y0 < a[1] < y1:   # E-W segment through the shaft
                lo, hi = sorted((a[0], b[0]))
                segs = [s_ for s_ in (((lo, a[1]), (min(hi, x0), a[1])), ((max(lo, x1), a[1]), (hi, a[1])))
                        if s_[1][0] - s_[0][0] > 1e-9]
            for j, (u, v) in enumerate(segs):
                out.append(("Riser_%s_%d_%d" % (key, i + 1, j + 1),
                            [(u[0], u[1], ztop), (v[0], v[1], ztop), (v[0], v[1], ztop - d), (u[0], u[1], ztop - d)]))
    return out
