# -*- coding: utf-8 -*-
"""共用干湿边界。台面实际扣洞，板顶与水底间留 2 mm 建模缝。"""
import channel_banks
from site_details import polygon_minus_rect

SEAM = .002


def zone_pieces(zone, p, pieces=None):
    """Cut out basins 1–3 and the entire mirror including its portion on the east strip."""
    parts = [zone.vertices_xy] if pieces is None else pieces
    if zone.key in ("tier3_channel", "tier2_view", "tier1_view"):
        cut = (p.pool_length_x, 33., 7.43, 9.65)  # 包含两道颊墙厚度
        parts = [v for poly in parts for v in polygon_minus_rect(poly, cut)]
    if p.ne_basin_enabled and zone.key in ("tier3_channel", "tier2_view", "tier1_view", "east_edge"):
        cut = (p.pool_length_x, p.site_length_x, p.ne_basin_south_y, p.colonnade_face_y)
        parts = [v for poly in parts for v in polygon_minus_rect(poly, cut)]
    if zone.key in ("south_edge", "east_edge"):
        for _, box in curbs(p):
            parts = [v for pc in parts for v in polygon_minus_rect(pc, box[:4])]
    if zone.key == "sw_corner":
        from liushang_core import WEST_STAIR_TOP_LANDING_Y, WEST_STAIR_X
        for rect in ((5.88, 6., .60, 2.60), (WEST_STAIR_X[0], 6.6, WEST_STAIR_TOP_LANDING_Y[0], 6.6)):
            parts = [v for pc in parts for v in polygon_minus_rect(pc, rect)]
    # The half-plane splitter can repeat a vertex when a cut passes a corner.
    return [clean_loop(poly) for poly in parts]


def clean_loop(poly):
    # Rectangle cutting along a concave return can leave a zero-width spur.
    poly = list(poly)
    while True:
        for i, (x, y) in enumerate(poly):
            a, b = poly[i-1]
            c, d = poly[(i+1) % len(poly)]
            if abs((x-a)*(d-y) - (y-b)*(c-x)) < 1e-10:
                poly.pop(i)
                break
        else:
            return poly


def curbs(p):
    b = p.resolve_crowd_flow().effective_channel_width_b
    h = -p.channel_depth_h
    # The west return closes the original 0.00 paving edge. The 800 mm east shelf
    # closes the difference between the 2.80 m terrace and the 2.00 m wet section.
    yield "SouthOuter", (5.88, 33.12, .48, .60, h, .05)
    yield "EastOuter", (33., 33.12, .60, 9.65, h, .05)
    yield "SouthInner", (4., 30.20, 2.60, 2.72, h, .05)
    yield "EastInner", (30.08, 30.20, 2.72, 7.55, h, .05)
    yield "WestReturn", (5.88, 6., .60, 2.60, h, .05)
    yield "EastShelf", (30.20, 33.-b, .60+b, 7.43, h, .05)
    if b < 2. - 1e-6:
        yield "DryStripEdge", (6., 30.2, .60+b, min(2.60, .72+b), h, .05)


def beds(p, site):
    b = p.resolve_crowd_flow().effective_channel_width_b
    yield "Channel_Feed_Bed", (33.-b, 33., 7.43, 7.55, -1.65, -p.channel_depth_h)
    for i, wx in enumerate(site.get_weir_x_positions()):
        z = -i*p.total_drop_m/3 - p.channel_depth_h
        yield "Cascade_Bed_%d" % (i+1), (wx+.12, wx+p.step_width_east-(.08 if i else 0.), 7.55, 9.55, -1.65, z)


def bank_polygons(p):
    """石矶全高，深色底带为 6 mm 厚表层贴面，距渠首和东弯均留直段。"""
    b = p.resolve_crowd_flow().effective_channel_width_b
    rocks, _, axis = channel_banks.profiles(p, b)
    for k, pts in enumerate(rocks):
        yield "Bank_Rock_%02d" % (k+1), "bluestone", pts, -p.channel_depth_h, .05
    if rocks:
        d = channel_banks.STRIP_M/2
        axis = axis[1:-1]
        strip = [(x, y-d) for x, y in axis] + [(x, y+d) for x, y in reversed(axis)]
        yield "Bank_Flow_Inlay", "inkstone", strip, -p.channel_depth_h, -p.channel_depth_h+.006


def south_water(p):
    b = p.resolve_crowd_flow().effective_channel_width_b
    return channel_banks.profiles(p, b)[1], -p.channel_depth_h + SEAM, 0.


def weir_supports(i, x, z, crest):
    """第 3 堰上部留翻板槽，下部 200 厚挡墙不动。唇端至支承均 120。"""
    shoulder = crest - channel_banks.POCKET_M if i == 2 else crest-.006
    yield "Body", (x-.08, x+.12, 7.55, 9.55, z-.50, shoulder)
    if i == 2:
        yield "Seat", (x+.08, x+.12, 7.55, 9.55, shoulder, crest-.006)
    yield "StainlessLip", (x-channel_banks.LIP_OFFSETS_M[i], x+.12, 7.55, 9.55, crest-.006, crest)


def wet_boxes(p, site, track):
    b = p.resolve_crowd_flow().effective_channel_width_b
    d = SEAM
    from liushang_core import WaterLoopModel
    crest = WaterLoopModel(p, site).evaluate_hydraulics()["banks"]["weir_crest_z"]
    yield "Water_Channel_East_Arm", (33.-b, 33., .60+b, 7.55, -p.channel_depth_h+d, 0.)
    for i, wx in enumerate(site.get_weir_x_positions()):
        z = -i*p.total_drop_m/3
        # Core projects 120 mm upstream, 80 mm downstream. Leave coping and cheeks dry.
        x1 = wx + p.step_width_east - (.08 if i else 0.)
        yield "Water_Cascade_Basin_%d" % (i+1), (wx+.12+d, x1-d, 7.55+d, 9.55-d, z-p.channel_depth_h+d, z)
        # 连通池水与挑唇外端的薄层，底面让开金属唇口。
        yield "Water_Weir_Film_%d" % (i+1), (wx-channel_banks.LIP_OFFSETS_M[i], wx+.12+d, 7.55+d, 9.55-d, z+crest+d, z)
    toe = track.trench_south_y + .04 + d
    yield "Water_Main_Pool_Shallow", (d, p.pool_length_x-d, p.pool_south_y+d, toe,
                                      p.pool_bottom_z+d, p.pool_water_z)
    yield "Water_Main_Pool_Trench", (.04+d, p.pool_length_x-.04-d, toe, p.colonnade_face_y-.04-d,
                                     p.pool_bottom_z-p.pool_trench_depth_m+d, p.pool_water_z)
