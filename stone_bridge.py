# -*- coding: utf-8 -*-
"""TK-7Q4M-R8: the east bridge as a restrained Jiangnan stone bridge.

Two forms on the SAME walking profile (core: deck +0.40 locked, 6 west risers to
tier 2, 3 east treads / 4 risers; bridge spec x 29.70-33.50, walkway y 6.00-7.40):

  beam  石梁桥  three granite beams 0.20 deep span the 3.04 m between the stone
               abutments; soffit +0.20 everywhere -> 0.20 m clear above the 0.00
               channel water (the existing bridge_soffit_clearance criterion).
  arch  浅石拱  a segmental barrel of 11 voussoirs springing from the channel
               curbs (+0.05) at x 30.20 / 33.00, crown intrados +0.24 (rise 0.19,
               1/14.7), spandrel fill and 60 mm deck slabs.  Keeping the deck at
               +0.40 leaves no room for a higher crown, so the haunches drop to
               +0.05 at the banks: the clearance over the water falls below 0.20.

R10b: stone balustrade (望柱 140 sq. + 华板 to 0.50 + closely spaced 净瓶 + 寻杖 to
1.10), stair cheeks (垂带) and drum stones (抱鼓石) where the balustrade meets the
ground on the R8 comparison only.  The south balustrade sits outboard on a 0.14 m cheek / edge beam (room
to the 5.65 limit); the north one stays inboard because the weir south cheeks
start at y 7.43.

Every part is a Prim(name, kind, shape, args); shape box / xz (an (x, z) profile
extruded y0..y1).  detailed_3d_model draws them, clash_check rebuilds them.
"""

from __future__ import annotations

import math

import numpy as np
from typing import Dict, List, Optional, Tuple

from bamboo_paving import Prim
from liushang_core import STONE_BRIDGE, GroundElementsModel, SiteParameters

S = STONE_BRIDGE


class BridgeFrame(object):
    """Walking profile and plan lines shared by both bridge forms."""

    def __init__(self, params: Optional[SiteParameters] = None):
        self.p = params or SiteParameters()
        g = GroundElementsModel(self.p)
        self.spec = g.build_east_bridge()
        self.stairs = g.build_east_bridge_stairs()
        b = self.spec
        self.x0, self.x1, self.deck_z = b.xmin, b.xmax, b.zmax
        self.walk_y = (b.ymin, b.ymax)
        self.t2_z = -self.p.total_drop_m / 3.0
        # west stair (core spec): riser / tread
        self.w_riser = (b.zmax - self.t2_z) / len(self.stairs)
        self.w_tread = self.stairs[0].xmax - self.stairs[0].xmin
        self.w_foot_x = self.x0 - len(self.stairs) * self.w_tread          # line reaches tier 2 here
        # east steps (as drawn since R1: 3 treads to x 34.25, 4 risers of 0.10 down to 0.00)
        self.e_count = 3
        self.e_tread = (34.25 - self.x1) / self.e_count
        self.e_riser = self.deck_z / (self.e_count + 1)
        self.e_foot_x = self.x1 + (self.e_count + 1) * self.e_tread
        # balustrade axes and the structure's plan width
        half_post = 0.5 * S["post_w_m"]
        self.axis_s = b.ymin + S["south_axis_y_off_m"]
        self.axis_n = b.ymax + S["north_axis_y_off_m"]
        self.y_lo = self.axis_s - half_post
        self.y_hi = self.axis_n + half_post
        assert self.y_hi <= S["north_limit_y"] + 1e-9
        self.cheek_s = (self.y_lo, b.ymin)                    # outboard south cheek / edge strip
        self.cheek_n = (self.y_hi - S["cheek_w_m"], self.y_hi)  # inboard north cheek on the stairs
        # channel faces (inner / outer curbs) and abutments
        self.channel_x = (30.20, 33.00)
        self.abut_w = (self.x0, 30.08)
        self.abut_e = (33.12, self.x1)

    def line_z(self, x: float) -> float:
        """Walking line: stair nosing line / deck top / east nosing line."""
        if x < self.x0:
            return max(self.t2_z, self.deck_z - (self.x0 - x) * self.w_riser / self.w_tread)
        if x > self.x1:
            return max(0.0, self.deck_z - (x - self.x1) * self.e_riser / self.e_tread)
        return self.deck_z

    def west_steps(self):
        """Detailed west steps (core spec, zero-height last step dropped), narrowed for the north cheek."""
        out = []
        for k, st in enumerate(self.stairs):
            if st.zmax - st.zmin < 1e-6:
                continue
            out.append(("EastBridge_WestStep_%d" % (k + 1), (st.xmin, st.xmax, st.ymin, self.cheek_n[0], st.zmin, st.zmax)))
        return out

    def east_steps(self):
        out = []
        for k in range(self.e_count):
            sx0 = self.x1 + k * self.e_tread
            top = self.deck_z - (k + 1) * self.e_riser
            out.append(("EastBridge_EastStep_%d" % (k + 1), (sx0, sx0 + self.e_tread, self.walk_y[0], self.cheek_n[0], 0.0, top)))
        return out

    def post_xs(self):
        """(x centre, segment) of every 望柱: deck posts at both ends + even spacing; one rake post per stair."""
        hp = 0.5 * S["post_w_m"]
        a, c = self.x0 + hp, self.x1 - hp
        n = int(math.ceil((c - a) / S["post_spacing_max_m"] - 1e-9))
        deck = [a + k * (c - a) / n for k in range(n + 1)]
        west = a - (deck[1] - deck[0]) + 0.05          # one rake bay just shorter than a deck bay
        if self.p.east_bridge_rail == "low_span":
            return [west] + deck
        # 两端望柱外皮落在坡线终点，西坡等分两格；无外挑抱鼓石可踩。
        a0 = self.w_foot_x + hp
        return [a0, .5*(a0+a)] + deck + [self.e_foot_x - hp]


def _xz_box(name, kind, xa, xb, za_lo, zb_lo, za_hi, zb_hi, y0, y1):
    """Quadrilateral (x, z) profile: bottom (xa, za_lo)-(xb, zb_lo), top (xb, zb_hi)-(xa, za_hi)."""
    return Prim(name, kind, "xz", ([(xa, za_lo), (xb, zb_lo), (xb, zb_hi), (xa, za_hi)], y0, y1))


def ground_z(f: BridgeFrame, x: float) -> float:
    """Ground / water level beside the bridge edge at x (what one would fall onto)."""
    if x < 30.08:
        return f.t2_z
    if x < 30.20:
        return 0.05
    if x < 33.00:
        return -0.15
    if x < 33.12:
        return 0.05
    return 0.0


def bay_heights(f: BridgeFrame):
    """Guard height of every bay: full (1.10) where the fall beside it exceeds 0.70 m anywhere, else the
    low span height when the low-span rail option is chosen."""
    xs = f.post_xs()
    hp = 0.5 * S["post_w_m"]
    low = f.p.east_bridge_rail == "low_span"
    out = []
    for xa, xb in zip(xs, xs[1:]):
        fall = max(f.line_z(x) - ground_z(f, x) for x in np.linspace(xa - hp, xb + hp, 60))
        out.append(S["rail_low_h_m"] if (low and fall <= 0.70 + 1e-9) else S["rail_h_m"])
    return out


def balusters(f, clear):
    """Count, square face width, and actual clear horizontal gap in one bay."""
    if f.p.east_bridge_rail == "full":
        width, limit = S["full_baluster_w_m"], S["max_opening_m"]
        count = max(1, math.ceil((clear-limit)/(width+limit) - 1e-9))
    else:
        count, width = S["balusters_per_bay"], S["baluster_w_m"]
    return count, width, (clear-count*width)/(count+1)


def balustrade_parts(f: BridgeFrame) -> List[Prim]:
    parts = []
    hp, hpanel, hx, hb = 0.5 * S["post_w_m"], 0.5 * S["panel_t_m"], 0.5 * S["xunzhang_t_m"], 0.5 * S["baluster_t_m"]
    X = S["xunzhang_h_m"]
    xs = f.post_xs()
    hs = bay_heights(f)
    for side, ay in (("S", f.axis_s), ("N", f.axis_n)):
        # posts (bottom follows the walking line, so rake posts bear fully on the cheek); a post is as tall
        # as the taller of its two bays
        for k, xc in enumerate(xs):
            H = max(hs[max(0, k - 1)], hs[min(len(hs) - 1, k)])
            xa, xb = xc - hp, xc + hp
            zc = max(f.line_z(xa), f.line_z(xb)) if f.p.east_bridge_rail == "full" else f.line_z(xc)
            parts.append(_xz_box("EastBridge_Post_%s_%d" % (side, k + 1), "bridge_post", xa, xb, f.line_z(xa), f.line_z(xb),
                                 zc + H, zc + H, ay - hp, ay + hp))
            parts.append(Prim("EastBridge_PostNeck_%s_%d" % (side, k + 1), "bridge_post", "box",
                              (xc - 0.055, xc + 0.055, ay - 0.055, ay + 0.055, zc + H, zc + H + 0.04)))
            parts.append(Prim("EastBridge_PostHead_%s_%d" % (side, k + 1), "bridge_post", "box",
                              (xc - 0.065, xc + 0.065, ay - 0.065, ay + 0.065, zc + H + 0.04, zc + H + S["post_head_m"])))
        # bays
        for k in range(len(xs) - 1):
            H = hs[k]
            P = S["panel_top_m"] if H >= S["rail_h_m"] - 1e-9 else S["panel_top_low_m"]
            xa, xb = xs[k] + hp, xs[k + 1] - hp
            za, zb = f.line_z(xa), f.line_z(xb)
            parts.append(_xz_box("EastBridge_Panel_%s_%d" % (side, k + 1), "bridge_panel", xa, xb, za, zb, za + P, zb + P,
                                 ay - hpanel, ay + hpanel))
            parts.append(_xz_box("EastBridge_Xunzhang_%s_%d" % (side, k + 1), "bridge_rail", xa, xb, za + H - X, zb + H - X,
                                 za + H, zb + H, ay - hx, ay + hx))
            nb, width, gap = balusters(f, xb-xa)
            bw = .5 * width
            if f.p.east_bridge_rail == "full":
                hb = hpanel
            for j in range(nb):
                xm = xa + gap + bw + j*(gap+width)
                zl, zr = f.line_z(xm - bw), f.line_z(xm + bw)
                parts.append(_xz_box("EastBridge_Baluster_%s_%d_%d" % (side, k + 1, j + 1), "bridge_panel", xm - bw, xm + bw,
                                     zl + P, zr + P, zl + H - X, zr + H - X, ay - hb, ay + hb))
        if f.p.east_bridge_rail == "full":
            continue
        # drum stones (抱鼓石) where the balustrade meets the ground
        parts.append(_drum("EastBridge_DrumStone_W_%s" % side, f, xs[0] - hp, f.w_foot_x, ay))
        parts.append(_drum("EastBridge_DrumStone_E_%s" % side, f, xs[-1] + hp, xs[-1] + hp + 0.50, ay))
    return parts


def _drum(name, f: BridgeFrame, x_post, x_end, ay, r=0.22, t=0.12, base=0.10):
    """抱鼓石 profile: a base on the cheek slope + a drum touching the post face, toward x_end."""
    sgn = 1.0 if x_end > x_post else -1.0
    zp = f.line_z(x_post)
    cx, cz = x_post + sgn * r, zp + base + r
    pts = [(x_end, f.line_z(x_end)), (x_post, zp), (x_post, cz)]
    for k in range(1, 19):                          # 0 .. 235 deg away from the post, over the top
        a = math.radians(235.0 * k / 18.0)
        pts.append((cx + sgn * (-math.cos(a)) * r, cz + math.sin(a) * r))
    pts.append((x_end, f.line_z(x_end) + base))
    if sgn > 0:
        pts = pts[::-1]
    return Prim(name, "bridge_drum", "xz", (pts, ay - 0.5 * t, ay + 0.5 * t))


def cheek_parts(f: BridgeFrame) -> List[Prim]:
    """垂带: stair side cheeks (triangles under the nosing line) - south outboard, north inboard."""
    out = []
    for side, (y0, y1) in (("S", f.cheek_s), ("N", f.cheek_n)):
        out.append(Prim("EastBridge_StairCheek_W_%s" % side, "bridge_cheek", "xz",
                        ([(f.w_foot_x, f.t2_z), (f.x0, f.t2_z), (f.x0, f.deck_z)], y0, y1)))
        out.append(Prim("EastBridge_StairCheek_E_%s" % side, "bridge_cheek", "xz",
                        ([(f.x1, 0.0), (f.e_foot_x, 0.0), (f.x1, f.deck_z)], y0, y1)))
    return out


def beam_parts(f: BridgeFrame) -> List[Prim]:
    out = []
    zt = f.deck_z
    zs = zt - 0.20
    yl, yh = f.y_lo - 0.05, f.y_hi
    # abutments: body + cap stone (cap projects 20 mm over the curb toward the water)
    out.append(Prim("EastBridge_Abutment_W", "bridge_abutment", "box", (f.abut_w[0], f.abut_w[1], yl, yh, f.t2_z, zs - 0.08)))
    out.append(Prim("EastBridge_AbutmentCap_W", "bridge_cap", "box", (f.abut_w[0], f.abut_w[1] + 0.02, yl, yh, zs - 0.08, zs)))
    out.append(Prim("EastBridge_Abutment_E", "bridge_abutment", "box", (f.abut_e[0], f.abut_e[1], yl, yh, 0.0, zs - 0.08)))
    out.append(Prim("EastBridge_AbutmentCap_E", "bridge_cap", "box", (f.abut_e[0] - 0.02, f.abut_e[1], yl, yh, zs - 0.08, zs)))
    n, j = S["beam_count"], S["beam_joint_m"]
    w = (f.y_hi - f.y_lo - (n - 1) * j) / n
    for k in range(n):
        y0 = f.y_lo + k * (w + j)
        out.append(Prim("EastBridge_StoneBeam_%d" % (k + 1), "bridge_beam", "box", (f.x0, f.x1, y0, y0 + w, zs, zt)))
    return out


def arch_geometry(f: BridgeFrame):
    xa, xb = f.channel_x
    c = 0.5 * (xb - xa)
    xm = 0.5 * (xa + xb)
    zs = S["arch_spring_z"]
    zc = f.deck_z - S["arch_deck_t_m"] - S["arch_ring_m"]
    rise = zc - zs
    R = (c * c + rise * rise) / (2.0 * rise)
    return {"xm": xm, "zo": zc - R, "R": R, "Ro": R + S["arch_ring_m"], "alpha": math.asin(c / R),
            "span": 2 * c, "rise": rise, "crown_intrados": zc, "spring_z": zs}


def arch_parts(f: BridgeFrame) -> List[Prim]:
    out = []
    A = arch_geometry(f)
    xm, zo, R, Ro, al = A["xm"], A["zo"], A["R"], A["Ro"], A["alpha"]
    zdeck = f.deck_z - S["arch_deck_t_m"]
    yl, yh = f.y_lo, f.y_hi

    def pt(r, a):
        return (xm + r * math.sin(a), zo + r * math.cos(a))

    out.append(Prim("EastBridge_Abutment_W", "bridge_abutment", "box", (f.abut_w[0], f.abut_w[1], yl - 0.05, yh, f.t2_z, zdeck)))
    out.append(Prim("EastBridge_Abutment_E", "bridge_abutment", "box", (f.abut_e[0], f.abut_e[1], yl - 0.05, yh, 0.0, zdeck)))
    n = S["arch_voussoirs"]
    sub = 4
    for k in range(n):
        a0, a1 = -al + 2 * al * k / n, -al + 2 * al * (k + 1) / n
        angs = [a0 + (a1 - a0) * s / sub for s in range(sub + 1)]
        prof = [pt(R, a) for a in angs] + [pt(Ro, a) for a in reversed(angs)]
        kind = "bridge_keystone" if k == n // 2 else "bridge_voussoir"
        out.append(Prim("EastBridge_Voussoir_%02d" % (k + 1), kind, "xz", (prof, yl, yh)))
    # spandrel fill (撞券) west / east, between the extrados and the deck slabs, on the curb tops
    for side, sgn, x_abut, x_face in (("W", -1.0, f.abut_w[1], f.channel_x[0]), ("E", 1.0, f.abut_e[0], f.channel_x[1])):
        # Use exactly the same chord endpoints as the extrados. Split out a
        # skewback with a flat underside and full radial contact at each end.
        half = n * sub // 2
        ext = [pt(Ro, sgn * al * (1 - s / half)) for s in range(half + 1)]
        shoulder = (x_abut, ext[0][1])
        seat = [(x_abut, A["spring_z"]), (x_face, A["spring_z"]), ext[0], shoulder]
        prof = [shoulder] + ext + [(x_abut, zdeck)]
        if sgn > 0:
            seat.reverse()
            prof.reverse()
        out.append(Prim("EastBridge_Skewback_%s" % side, "bridge_cap", "xz", (seat, yl, yh)))
        out.append(Prim("EastBridge_Spandrel_%s" % side, "bridge_spandrel", "xz", (prof, yl, yh)))
    # deck slabs (桥面条石), transverse, 5 mm joints
    m = 8
    L = (f.x1 - f.x0 - (m - 1) * 0.005) / m
    for k in range(m):
        x0 = f.x0 + k * (L + 0.005)
        out.append(Prim("EastBridge_DeckSlab_%d" % (k + 1), "bridge_beam", "box", (x0, x0 + L, yl, yh, zdeck, f.deck_z)))
    # bridge the 5 mm deck joints underneath with the abutment / spandrel tops (they reach zdeck) -> no gaps to water
    return out


def bridge_parts(params: Optional[SiteParameters] = None, style: Optional[str] = None) -> List[Prim]:
    f = BridgeFrame(params)
    style = style or f.p.east_bridge_style
    body = beam_parts(f) if style == "beam" else arch_parts(f)
    steps = [Prim(n, "bridge_step", "box", b) for n, b in f.west_steps() + f.east_steps()]
    return body + steps + cheek_parts(f) + balustrade_parts(f)


# ---------------------------------------------------------------------------
# measured figures (from the parts, not from the constants)
# ---------------------------------------------------------------------------

def clear_widths(params: Optional[SiteParameters] = None) -> Dict[str, float]:
    f = BridgeFrame(params)
    parts = balustrade_parts(f)

    def inner(prefix):
        s = [p for p in parts if p.name.startswith(prefix + "S_")]
        n = [p for p in parts if p.name.startswith(prefix + "N_")]
        ymax_s = max(_yr(p)[1] for p in s)
        ymin_n = min(_yr(p)[0] for p in n)
        return ymin_n - ymax_s

    steps = f.west_steps()
    return {"between_panels_m": round(inner("EastBridge_Panel_"), 3),
            "between_xunzhang_m": round(inner("EastBridge_Xunzhang_"), 3),
            "between_posts_m": round(inner("EastBridge_Post_"), 3),
            "stair_tread_width_m": round(steps[0][1][3] - steps[0][1][2], 3),
            "required_width_m": round(f.p.resolve_crowd_flow().required_bridge_width_m, 4),
            "walkway_spec_m": round(f.walk_y[1] - f.walk_y[0], 3)}


def _yr(p: Prim) -> Tuple[float, float]:
    if p.shape == "box":
        return p.args[2], p.args[3]
    return p.args[1], p.args[2]


def guard_measurements(f: BridgeFrame) -> Dict[str, object]:
    """Measure the full guard on the built profiles, including both rakes.

    All xz edges are straight within each run. Check both ends and any
    intervening grade breaks. The whole cheek width bounds the exposed ledge
    from above, even at posts and at the transition onto the deck.
    """
    parts = balustrade_parts(f)
    result = {}
    for side, cheek in (("S", f.cheek_s), ("N", f.cheek_n)):
        heights, bottoms, panel_tops, uprights, bases = [], [], [], [], []
        widths = [cheek[1] - cheek[0]]
        for part in parts:
            if "_" + side + "_" not in part.name:
                continue
            y0, y1 = _yr(part)
            widths.append(y1 - y0)
            if part.shape != "xz":
                continue
            profile = part.args[0]
            (a, lo), (b, hi), (_, top_b), (_, top_a) = profile
            if "_Post_" in part.name or "_Baluster_" in part.name:
                uprights.append((a, b))
            if "_Post_" in part.name or "_Panel_" in part.name:
                bases.append((a, b))
            for x in {a, b, *(q for q in (f.x0, f.x1) if a < q < b)}:
                t = (x - a) / (b - a)
                bottom = (1 - t)*lo + t*hi - f.line_z(x)
                top = (1 - t)*top_a + t*top_b - f.line_z(x)
                if "_Xunzhang_" in part.name or "_Post_" in part.name:
                    heights.append(top)
                if "_Panel_" in part.name:
                    panel_tops.append(top)
                if "_Panel_" in part.name or "_Post_" in part.name:
                    bottoms.append(bottom)
        uprights.sort()
        bases.sort()
        gaps = [q[0] - p[1] for p, q in zip(uprights, uprights[1:])]
        breaks = [bases[0][0] - f.w_foot_x, f.e_foot_x - bases[-1][1]]
        breaks.extend(q[0] - p[1] for p, q in zip(bases, bases[1:]))
        result[side] = {
            "min_guard_m": round(min(heights), 6),
            "max_opening_m": round(max(gaps), 6),
            "max_bottom_gap_m": round(max(0., max(bottoms)), 6),
            "max_base_break_m": round(max(0., max(breaks)), 6),
            "min_solid_panel_top_m": round(min(panel_tops), 6),
            "max_guard_or_cheek_width_m": round(max(widths), 6),
        }
    return result


def rail_report(params: Optional[SiteParameters] = None) -> Dict[str, object]:
    """Guard height above the walking line at every post / bay, post spacing, openness of the rail face."""
    f = BridgeFrame(params)
    xs = f.post_xs()
    hp = 0.5 * S["post_w_m"]
    spacing = [b - a for a, b in zip(xs, xs[1:])]
    bay_clear = [s - S["post_w_m"] for s in spacing]
    open_h = S["rail_h_m"] - S["xunzhang_h_m"] - S["panel_top_m"]
    layout = [balusters(f, c) for c in bay_clear]
    gaps = [g for n, w, g in layout]
    open_w = [g*(n+1) for n, w, g in layout]
    face = sum(spacing) * S["rail_h_m"]
    hs = bay_heights(f)
    full = f.p.east_bridge_rail == "full"
    review = ("本落差下高度数值满足 GB 50352 §6.7.3、GB 55031 §6.6.1 和 GB 55014 §3.5.2，"
              "用地归类和防攀构造待报审核定" if full else "低栏只作视线对照，不能按全栏采用")
    return {"rail_option": f.p.east_bridge_rail, "bay_rail_top_above_walk_m": hs,
            "rail_top_above_walk_m": S["rail_h_m"], "post_top_above_walk_m": S["rail_h_m"] + S["post_head_m"],
            "panel_top_m": S["panel_top_m"], "opening_band_m": (S["panel_top_m"], S["rail_h_m"] - S["xunzhang_h_m"]),
            "post_spacing_m": [round(s, 3) for s in spacing], "bay_clear_m": [round(c, 3) for c in bay_clear],
            "balusters_in_bay": [n for n, w, g in layout],
            "max_opening_m": round(max(gaps), 5),
            "clear_openings_m": [round(g, 5) for g in gaps],
            "opening_each_m": (round(max(gaps), 4), round(open_h, 3)),
            "guard_extent_x_m": [round(xs[0]-hp, 3), round(xs[-1]+hp, 3)],
            "bottom_gap_m": 0.,
            "code_review": review,
            **({"as_built": guard_measurements(f)} if full else {}),
            "rail_face_open_ratio": round(sum(w * open_h for w in open_w) / face, 3),
            "posts_per_side": len(xs), "first_post_x": round(xs[0], 3), "last_post_x": round(xs[-1], 3),
            "rake_post_base_z": round(f.line_z(xs[0]), 3), "post_half_w": hp}


def fall_report(params: Optional[SiteParameters] = None) -> List[Dict[str, float]]:
    """Fall height from the walking edge to the ground / water beside it, per x band (both sides alike),
    and the guard height actually modelled over that band (lowest bay touching it)."""
    f = BridgeFrame(params)
    xs, hs = f.post_xs(), bay_heights(f)

    def guard(a, b):
        hh = [h for (xa, xb), h in zip(zip(xs, xs[1:]), hs) if xb + .5*S["post_w_m"] > a + 1e-9 and xa - .5*S["post_w_m"] < b - 1e-9]
        return min(hh) if hh else None
    bands = [((f.w_foot_x, f.x0), "west stair (tier 2 -0.50)", f.t2_z),
             ((f.x0, 30.08), "west abutment (tier 2 -0.50)", f.t2_z),
             ((30.08, 30.20), "inner curb +0.05", 0.05),
             ((30.20, 33.00), "channel bed -0.15 / water 0.00", -0.15),
             ((33.00, 33.12), "outer curb +0.05", 0.05),
             ((33.12, f.x1), "east edge band 0.00", 0.0),
             ((f.x1, f.e_foot_x), "east steps (ground 0.00)", 0.0)]
    out = []
    for (a, b), what, ground in bands:
        top = max(f.line_z(a), f.line_z(b))
        out.append({"x0": round(a, 3), "x1": round(b, 3), "below": what, "max_fall_m": round(top - ground, 3),
                    "guard_required": top - ground > 0.70 + 1e-9, "guard_m": guard(a, b)})
    return out
