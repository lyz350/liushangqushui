# -*- coding: utf-8 -*-
"""TK-7Q4M-R8: where and at what angle should the south-arm theme board (曲水与浮觞) stand?

    .venv/bin/python r8_theme_board_search.py      # -> _out/r8_theme_board_search_v6.json

Search: reader eye positions on a 0.15 m grid in the candidate stopping places x
look bearings every 10 deg.  The board stands in front of the reader (reading
distance 0.617 m to the face) and faces back at them.  For each candidate:

  * fit      board + reader zone inside the candidate floor, clear of lecterns and
             their reader zones, stair / lift doors (1.50 m turning space), tactile
             strips, the bridge steps and cheeks, the tier edges (copings);
  * subject  the thing the board explains, in two groups: A = where the floating
             showcases surface (east emergence, 浮觞); B = where the channel water
             enters the lowest cascade basin (nappe of weir 2 + basin 3, 曲水入池).
             Weir 3's nappe faces west and cannot be seen from the east side.
             "抬头见物" = target within 40 deg of the reading direction AND the
             sightline from the eye clears the board and the site (showcases are the
             targets themselves and are not counted as blockers); standing (eye 1.60)
             and seated (1.20) separately;
  * others   rays from every standing / seated viewpoint on tier 1 + tier 2 within
             10 m to the pool showcases, the nappes and the cascade basins: share of
             rays that the board blocks (and the site did not already block);
  * passage  free width left beside board + reader zone, toward the open side.

Score = A(stand) + B(stand) + 0.5 [A(seat) + B(seat)] - 3 x others-blocked share.
"""

from __future__ import annotations

import json
import math
import os

import numpy as np

import sightlines as sl
from display_boards import Board, angle_off_reading
from liushang_core import DISPLAY_BOARDS, GroundElementsModel, SiteParameters, WEST_LIFT

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "_out", "r8_theme_board_search_v6.json")

# candidate stopping places (floor z, x0, x1, y0, y1): walkable floor inside the copings / curbs
PLACES = {
    "tier1_SE_pocket": (-1.0, 24.65, 27.25, 4.65, 7.43),     # 一级东南袋状空间：西临池东端 / 北临第三道跌水池
    "tier2_south_E": (-0.5, 21.30, 27.25, 2.72, 4.45),       # 二级南臂东段（阅读台 2 以东）
    "tier2_south_mid": (-0.5, 14.10, 19.30, 2.72, 4.45),     # 二级南臂中段（两座阅读台之间）
    "tier2_SE_square": (-0.5, 27.45, 30.08, 2.72, 5.80),     # 二级东南转角（桥西踏步以南）
}
ANGLE_OK = 40.0


def keepouts(g: GroundElementsModel):
    out = []
    for lc in g.build_lecterns():
        # lectern + its reader zone (0.60 deep on the facing side)
        x0, x1, y0, y1 = lc.xmin, lc.xmax, lc.ymin, lc.ymax
        if lc.facing == "N":
            y1 += 0.60
        elif lc.facing == "W":
            x0 -= 0.60
        out.append((x0, x1, y0, y1))
    lift = g.build_west_lift()
    if lift is not None:
        out.append((lift.xmax, lift.xmax + 1.50, lift.ymin, lift.ymax))       # east door turning space
    st = g.build_east_bridge_stairs()
    out.append((min(s.xmin for s in st) - 0.60, max(s.xmax for s in st), 5.80, 7.45))   # bridge foot + cheeks
    return out


def _inside(poly, box):
    x0, x1, y0, y1 = box
    return all(x0 - 1e-9 <= q[0] <= x1 + 1e-9 and y0 - 1e-9 <= q[1] <= y1 + 1e-9 for q in poly)


def _overlap(poly, box):
    xs, ys = [q[0] for q in poly], [q[1] for q in poly]
    # separating-axis test of a convex quad against an axis-aligned box (box axes + quad axes)
    bx = [(box[0], box[2]), (box[1], box[2]), (box[1], box[3]), (box[0], box[3])]
    for shape in (poly, bx):
        for i in range(4):
            ax = (shape[(i + 1) % 4][1] - shape[i][1], -(shape[(i + 1) % 4][0] - shape[i][0]))
            pa = [q[0] * ax[0] + q[1] * ax[1] for q in poly]
            pb = [q[0] * ax[0] + q[1] * ax[1] for q in bx]
            if max(pa) <= min(pb) + 1e-9 or max(pb) <= min(pa) + 1e-9:
                return False
    return max(xs) > box[0] and min(xs) < box[1] and max(ys) > box[2] and min(ys) < box[3]


def passage(place, zone_polys):
    """Free width beside the occupied band, measured across the place's short direction."""
    _, x0, x1, y0, y1 = place
    pts = [q for poly in zone_polys for q in poly]
    if (x1 - x0) >= (y1 - y0):            # E-W strip: free width in y
        lo, hi = min(q[1] for q in pts), max(q[1] for q in pts)
        return max(lo - y0, y1 - hi)
    lo, hi = min(q[0] for q in pts), max(q[0] for q in pts)
    return max(lo - x0, x1 - hi)


def main():
    p = SiteParameters()
    g = GroundElementsModel(p)
    keep = keepouts(g)
    # Exclude DisplayBoard_Theme so the installed board does not block baseline rays before candidate placement.
    tris = sl.site_tris(exclude_prefixes=("Showcase_", "DisplayBoard_Theme"))
    T = sl.water_targets()
    groups = {"A": T["emergence"], "B": np.concatenate([T["nappe_2"], T["basin_3"]])}
    view_t = np.concatenate([T["showcase_run"][::2], T["emergence"][::2], T["nappe_3"], T["nappe_2"], T["basin_3"], T["basin_2"]])
    # others' viewpoints (tier 1 south strip + pocket, tier 2 south strip), standing and seated
    vps = []
    for x in np.arange(5.0, 27.2, 0.6):
        for y, z in ((5.2, -1.0), (6.1, -1.0), (3.6, -0.5), (4.2, -0.5)):
            vps += [(x, y, z + 1.60), (x, y, z + 1.20)]
    for x in np.arange(24.9, 27.2, 0.6):
        for y in np.arange(6.6, 7.4, 0.4):
            vps += [(x, y, -1.0 + 1.60), (x, y, -1.0 + 1.20)]
    vps = np.array(vps)
    S = np.repeat(vps, len(view_t), 0)
    E = np.tile(view_t, (len(vps), 1))
    base_blocked = sl.segment_hits(tris, S, E)
    cfg0 = dict(DISPLAY_BOARDS["theme"])
    rows = []
    for name, place in PLACES.items():
        fz, x0, x1, y0, y1 = place
        for ex in np.arange(x0 + 0.3, x1 - 0.29, 0.15):
            for ey in np.arange(y0 + 0.3, y1 - 0.29, 0.15):
                for beta in range(0, 360, 10):
                    b_ = math.radians(beta)
                    d = 0.617
                    cfg = dict(cfg0, center=(ex + d * math.sin(b_), ey + d * math.cos(b_)), face_deg=(beta + 180) % 360,
                               floor_z=fz, base_z=fz)
                    bd = Board("theme", cfg)
                    fp, rz = bd.footprint(), bd.reader_zone()
                    if not (_inside(fp, place[1:]) and _inside(rz, place[1:])):
                        continue
                    if any(_overlap(fp, k) or _overlap(rz, k) for k in keep):
                        continue
                    pas = passage(place, [fp, rz])
                    if pas < 0.90:
                        continue
                    btris = sl.stack(sl.prim_solid(q) for q in bd.parts())
                    allt = np.concatenate([tris, btris])
                    res = {}
                    for seat in (False, True):
                        eye = bd.eye(seat)
                        for gk, pts in groups.items():
                            ok_ang = np.array([angle_off_reading(bd, t) <= ANGLE_OK for t in pts])
                            blk = sl.segment_hits(allt, np.repeat([eye], len(pts), 0), pts)
                            res[gk + ("_seat" if seat else "_stand")] = float(np.mean(ok_ang & ~blk))
                    near = np.linalg.norm(vps[:, :2] - np.array([bd.cx, bd.cy]), axis=1) < 10.0
                    m = np.repeat(near, len(view_t))
                    newly = sl.segment_hits(btris, S[m], E[m]) & ~base_blocked[m]
                    others = float(newly.mean()) if m.any() else 0.0
                    score = (res["A_stand"] + res["B_stand"] + 0.5 * (res["A_seat"] + res["B_seat"]) - 3.0 * others)
                    rows.append({"place": name, "eye": [round(ex, 3), round(ey, 3)], "look_deg": beta,
                                 "center": [round(bd.cx, 3), round(bd.cy, 3)], "face_deg": (beta + 180) % 360,
                                 **{k: round(v, 3) for k, v in res.items()},
                                 "others_blocked": round(others, 4), "passage_m": round(pas, 3), "score": round(score, 4)})
    rows.sort(key=lambda r: -r["score"])
    best_by_place = {}
    for r in rows:
        best_by_place.setdefault(r["place"], r)
    out = {"criteria": __doc__, "candidates_evaluated": len(rows), "best": rows[0], "best_by_place": best_by_place,
           "top10": rows[:10]}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print(json.dumps({"n": len(rows), "best_by_place": best_by_place}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
