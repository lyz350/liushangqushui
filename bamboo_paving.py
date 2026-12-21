# -*- coding: utf-8 -*-
"""TK-7Q4M-R8: local bamboo paving (亭下停留区 / 阅读台前停读区).

Pure Python boxes, drawn by detailed_3d_model.py, checked by clash_check.py and
test_r8_bamboo_bridge_boards.py.

Build-up (top down): 20 mm outdoor recombinant-bamboo boards, 6 mm seams, flush
with the stone (0 mm step), on 40 x 30 mm aluminium keels at <= 0.40 m, on a
stone/concrete tray recessed 50 mm below the paving top.  The tray falls 1 % to
the south edge drain (construction note; the tray top is modelled flat).

Field boundaries are taken from existing hard edges, not drawn freehand:
  * pavilion_1: the inner edges of the post footing squares (the stone "plinth"
    squares the posts stand on) of pavilion 1 and, where it reaches into the
    rectangle, pavilion 4's SW footing.  Posts and footings therefore stay in
    stone; the stone frame between field and posts reads as a threshold band.
  * lectern_south_1: the lectern's side panels (x) and, in y, the front foot of
    the side panels to the south face of the tier-2 coping (step edge).
Boards run east-west (seams cross the approach from the north), so stepping
from the stone path onto the field crosses one seam line after another.
"""

from __future__ import annotations

import math
from collections import namedtuple
from typing import Dict, List, Optional

from liushang_core import BAMBOO, GroundElementsModel, SiteParameters

Prim = namedtuple("Prim", "name kind shape args")          # shape: box / poly / xz / cyl
Field = namedtuple("Field", "key tag label rect z_top host board_w n_boards keels")

SITE_TAGS = {"pavilion_1": ("Pav1", "亭1下停留区"), "lectern_south_1": ("LecternS1", "南臂阅读台1前停读区")}


def _footings(params: SiteParameters):
    """[(pavilion index, footing name, (x0, x1, y0, y1))] of the delivered cluster."""
    from export_pavilion_detail import build_cluster
    from pavilion_detail import ShellRoofParameters  # noqa: F401  (build_cluster default)

    out = []
    for pav, _, parts in build_cluster():
        for p in parts:
            if p.kind == "footing":
                xs = [v[0] for v in p.vertices]
                ys = [v[1] for v in p.vertices]
                out.append((pav, p.name, (min(xs), max(xs), min(ys), max(ys))))
    return out


def _pavilion_1_rect(params: SiteParameters):
    """Rectangle inside pavilion 1 bounded by the inner edges of the footing squares."""
    feet = _footings(params)
    own = [(n, r) for pav, n, r in feet if pav == 1]
    south = [r for n, r in own if n.endswith("_SW") or n.endswith("_SE")]
    north = [r for n, r in own if n.endswith("_NW") or n.endswith("_NE")]
    y0 = max(r[3] for r in south)
    y1 = min(r[2] for r in north)
    west = [r for n, r in own if n.endswith("_SW") or n.endswith("_NW")]
    east = [r for n, r in own if n.endswith("_SE")]
    # (pavilion 1's NE post is inset for pavilion 4; its footing lies north of y1 and does not bound x.)
    # any other pavilion's footing reaching into the rectangle shrinks it from the east
    x0 = max(r[1] for r in west)
    x1 = min(r[0] for r in east)
    for pav, n, r in feet:
        if pav != 1 and r[2] < y1 - 1e-9 and r[3] > y0 + 1e-9 and r[0] < x1 and r[1] > x0:
            x1 = min(x1, r[0])
    return (x0, x1, y0, y1)


def _lectern_rect(g: GroundElementsModel):
    from lectern_detail import SIDE_PROFILE

    spec = [s for s in g.build_lecterns() if s.label.endswith("南臂_1")][0]
    assert spec.facing == "N"
    cy = 0.5 * (spec.ymin + spec.ymax)
    y0 = cy - SIDE_PROFILE[0][0]                  # side-panel front foot (local y -0.299 -> world +)
    p = g.p
    y1 = p.pool_south_y - p.step_width_south - 0.15     # south face of Tier2_Coping_South
    return (spec.xmin, spec.xmax, y0, y1), spec.zmin


def board_layout(depth: float):
    """(n, board width) for E-W boards filling `depth` with seams and edge gaps."""
    b = BAMBOO
    usable = depth - 2.0 * b["edge_gap_m"]
    n = max(1, int(round((usable + b["seam_m"]) / (b["board_w_target_m"] + b["seam_m"]))))
    w = (usable - (n - 1) * b["seam_m"]) / n
    return n, w


def keel_positions(x0: float, x1: float):
    b = BAMBOO
    a, c = x0 + 0.06, x1 - 0.06
    n = int(math.ceil((c - a) / b["keel_spacing_max_m"] - 1e-9)) + 1
    return [a + k * (c - a) / (n - 1) for k in range(n)]


def fields(params: Optional[SiteParameters] = None) -> List[Field]:
    params = params or SiteParameters()
    g = GroundElementsModel(params)
    out = []
    for key in params.bamboo_paving_sites:
        tag, label = SITE_TAGS[key]
        if key == "pavilion_1":
            rect, z, host = _pavilion_1_rect(params), 0.0, "SW_Terrace_South"
        else:
            rect, z = _lectern_rect(g)
            host = "Zone_tier2_view"
        n, w = board_layout(rect[3] - rect[2])
        out.append(Field(key, tag, label, rect, z, host, w, n, keel_positions(rect[0], rect[1])))
    return out


def tray_z(field: Field) -> float:
    return field.z_top - BAMBOO["board_t_m"] - BAMBOO["keel_t_m"]


CLIP_W, CLIP_N, CLIP_H = .024, .004, .008


def field_parts(field: Field) -> List[Prim]:
    """Boards + keels of one field (the tray is a terrace piece, see terrace_pieces)."""
    b = BAMBOO
    x0, x1, y0, y1 = field.rect
    zt = field.z_top
    zb = zt - b["board_t_m"]
    zk = tray_z(field)
    parts = []
    y = y0 + b["edge_gap_m"]
    for k in range(field.n_boards):
        parts.append(Prim("Bamboo_%s_Board_%02d" % (field.tag, k + 1), "bamboo_board", "box",
                          (x0 + b["edge_gap_m"], x1 - b["edge_gap_m"], y, y + field.board_w, zb, zt)))
        y += field.board_w + b["seam_m"]
    hw = 0.5 * b["keel_w_m"]
    for k, kx in enumerate(field.keels):
        parts.append(Prim("Bamboo_%s_Keel_%d" % (field.tag, k + 1), "bamboo_keel", "box",
                          (kx - hw, kx + hw, y0 + b["edge_gap_m"], y1 - b["edge_gap_m"], zk, zb)))
        # Visible spine of the concealed edge clips. Tongues in the side
        # grooves and fasteners inside the keel are not separate solids.
        for j in range(1, field.n_boards):
            cy = y0 + b["edge_gap_m"] + j * (field.board_w + b["seam_m"]) - b["seam_m"] / 2
            parts.append(Prim("Bamboo_%s_Clip_%d_%02d" % (field.tag, k + 1, j), "bamboo_clip", "box",
                              (kx - CLIP_W / 2, kx + CLIP_W / 2, cy - CLIP_N / 2, cy + CLIP_N / 2,
                               zb, zb + CLIP_H)))
    return parts


def all_parts(params: Optional[SiteParameters] = None) -> List[Prim]:
    return [p for f in fields(params) for p in field_parts(f)]


def seam_lines(field: Field):
    """y of every board edge (for drawings and the alignment test)."""
    b = BAMBOO
    ys, y = [], field.rect[2] + b["edge_gap_m"]
    for _ in range(field.n_boards):
        ys += [y, y + field.board_w]
        y += field.board_w + b["seam_m"]
    return ys


def summary(params: Optional[SiteParameters] = None) -> Dict[str, Dict[str, float]]:
    b = BAMBOO
    out = {}
    for f in fields(params):
        x0, x1, y0, y1 = f.rect
        out[f.key] = {
            "label": f.label, "x0": round(x0, 4), "x1": round(x1, 4), "y0": round(y0, 4), "y1": round(y1, 4),
            "area_m2": round((x1 - x0) * (y1 - y0), 3), "boards": f.n_boards,
            "board_w_mm": round(f.board_w * 1000, 1), "board_len_m": round(x1 - x0 - 2 * b["edge_gap_m"], 3),
            "board_t_mm": b["board_t_m"] * 1000, "seam_mm": b["seam_m"] * 1000, "edge_gap_mm": b["edge_gap_m"] * 1000,
            "top_z": f.z_top, "tray_z": round(tray_z(f), 3), "keels": len(f.keels),
            "keel_spacing_m": round((f.keels[-1] - f.keels[0]) / (len(f.keels) - 1), 3),
            "direction": "boards E-W (seams perpendicular to the N-S approach)",
        }
    return out
