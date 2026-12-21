# -*- coding: utf-8 -*-
"""TK-7Q4M-R8: two free-standing vertical display boards (竖向展板) + their reader zones.

Display set after R8 = 3 S1 bamboo-slip lecterns (低头细读, kept) + 2 vertical boards:
  guide  入口导览板  2.20 m tall, read standing at the colonnade edge (远看识别 + 站读)
  theme  南臂主题板  1.30 m tall, read standing; its top stays under the reader's line
                     of sight to the thing it explains, so looking up from the text
                     shows the object (抬头见物)

Each board: bluestone plinth, two carbonised-bamboo posts, a 30 mm panel core
with a 2 mm enamelled face (the graphic), bamboo top cap.  Plan geometry is a
rotated rectangle -> vertical prisms (Prim shape "poly").
Board local axes: u along the face (to the reader's right), n = face normal
toward the reader (bearing face_deg), z up.
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

from bamboo_paving import Prim
from liushang_core import DISPLAY_BOARD_RULES, DISPLAY_BOARDS, SiteParameters

R = DISPLAY_BOARD_RULES
POST_U, POST_N = 0.07, 0.09
CORE_T, FACE_T = 0.03, 0.002
PLINTH_N = 0.30
CAP_N, CAP_H = 0.11, 0.05


# Visible stainless saddles, rear retaining strips and recessed light lens.
SHOE_H, SHOE_T, SHOE_N = .08, .006, .16
STRIP_W, STRIP_T = .04, .006
LIGHT_N, LIGHT_H, LIGHT_SETBACK = .02, .012, .06


class Board(object):
    def __init__(self, key: str, cfg: Optional[dict] = None):
        self.key = key
        c = dict(DISPLAY_BOARDS[key] if cfg is None else cfg)
        self.cfg = c
        self.label = c["label"]
        self.cx, self.cy = c["center"]
        self.phi = math.radians(c["face_deg"])
        self.n = (math.sin(self.phi), math.cos(self.phi))       # toward the reader
        self.u = (-self.n[1], self.n[0])                          # reader's right when facing the board (facing -n)
        self.floor = c["floor_z"]
        self.base = c["base_z"]
        self.w = c["panel_w"]
        self.tag = {"guide": "Guide", "theme": "Theme"}[key]

    def world(self, u: float, v: float) -> Tuple[float, float]:
        return (self.cx + u * self.u[0] + v * self.n[0], self.cy + u * self.u[1] + v * self.n[1])

    def rect(self, u0, u1, v0, v1):
        return [self.world(u0, v0), self.world(u1, v0), self.world(u1, v1), self.world(u0, v1)]

    # -- geometry ---------------------------------------------------------
    def parts(self) -> List[Prim]:
        c, f = self.cfg, self.floor
        hw = 0.5 * self.w
        pre = "DisplayBoard_%s_" % self.tag
        zp = f + c["plinth_top"]
        p0, p1 = c["panel_z"]
        top = f + c["top_z"]
        out = [
            Prim(pre + "Plinth", "board_plinth", "poly", (self.rect(-hw - POST_U - 0.03, hw + POST_U + 0.03,
                                                                   -0.5 * PLINTH_N, 0.5 * PLINTH_N), self.base, zp)),
            Prim(pre + "Post_L", "board_frame", "poly", (self.rect(-hw - POST_U, -hw, -0.5 * POST_N, 0.5 * POST_N), zp, top - CAP_H)),
            Prim(pre + "Post_R", "board_frame", "poly", (self.rect(hw, hw + POST_U, -0.5 * POST_N, 0.5 * POST_N), zp, top - CAP_H)),
            Prim(pre + "Panel", "board_panel", "poly", (self.rect(-hw, hw, -0.5 * CORE_T, 0.5 * CORE_T), f + p0, f + p1)),
            Prim(pre + "Face", "board_face", "poly", (self.rect(-hw, hw, 0.5 * CORE_T, 0.5 * CORE_T + FACE_T), f + p0, f + p1)),
            Prim(pre + "Cap", "board_frame", "poly", (self.rect(-hw - POST_U - 0.01, hw + POST_U + 0.01,
                                                             -0.5 * CAP_N, 0.5 * CAP_N), top - CAP_H, top)),
        ]
        # lower rail between the posts (keeps the space under the panel open but braced)
        out.append(Prim(pre + "LowRail", "board_frame", "poly", (self.rect(-hw, hw, -0.025, 0.025), zp + 0.12, zp + 0.17)))
        for side, sign in (("L", -1), ("R", 1)):
            u = sign * (hw + POST_U / 2)
            for face, v in (("Front", POST_N / 2), ("Back", -SHOE_N / 2)):
                out.append(Prim(pre + "Shoe_" + side + face, "board_fitting", "poly",
                                (self.rect(u - POST_U / 2, u + POST_U / 2, v,
                                           v + (SHOE_N - POST_N) / 2), zp, zp + SHOE_T)))
                low = POST_N / 2 if face == "Front" else -POST_N / 2 - SHOE_T
                out.append(Prim(pre + "Cheek_" + side + face, "board_fitting", "poly",
                                (self.rect(u - POST_U / 2, u + POST_U / 2, low, low + SHOE_T),
                                 zp + SHOE_T, zp + SHOE_H)))
            # The strip bears on the panel back and returns to the post edge.
            x = hw - STRIP_W if sign > 0 else -hw
            out.append(Prim(pre + "Retainer_" + side, "board_fitting", "poly",
                            (self.rect(x, x + STRIP_W, -CORE_T / 2 - STRIP_T, -CORE_T / 2),
                             f + p0, f + p1)))
        v = CAP_N / 2 - .01
        out.append(Prim(pre + "Downlight", "board_light", "poly",
                        (self.rect(-hw + LIGHT_SETBACK, hw - LIGHT_SETBACK, v - LIGHT_N, v),
                         top - CAP_H - LIGHT_H, top - CAP_H)))
        return out

    def face_quad(self):
        """3D corners of the graphic (bottom-left, bottom-right, top-right, top-left as the reader sees it)."""
        c, f = self.cfg, self.floor
        hw, v = 0.5 * self.w, 0.5 * CORE_T + FACE_T
        p0, p1 = c["panel_z"]
        bl, br = self.world(-hw, v), self.world(hw, v)
        return [(bl[0], bl[1], f + p0), (br[0], br[1], f + p0), (br[0], br[1], f + p1), (bl[0], bl[1], f + p1)]

    def footprint(self):
        hw = 0.5 * self.w + POST_U + 0.03
        return self.rect(-hw, hw, -0.5 * PLINTH_N, 0.5 * PLINTH_N)

    # -- reader ------------------------------------------------------------
    def reader_zone(self):
        v0 = 0.5 * CORE_T + FACE_T + R["reader_d_m"]
        return self.rect(-0.5 * R["reader_w_m"], 0.5 * R["reader_w_m"], v0, v0 + R["reader_depth_m"])

    def eye(self, seated: bool = False):
        v = 0.5 * CORE_T + FACE_T + R["reader_d_m"] + 0.5 * R["reader_depth_m"]
        x, y = self.world(0.0, v)
        return (x, y, self.floor + (R["eye_seat_m"] if seated else R["eye_stand_m"]))

    def reading_distance(self):
        return R["reader_d_m"] + 0.5 * R["reader_depth_m"]


def boards(params: Optional[SiteParameters] = None) -> List[Board]:
    params = params or SiteParameters()
    if not params.display_boards_enabled:
        return []
    return [Board("guide"), Board("theme")]


def all_parts(params: Optional[SiteParameters] = None) -> List[Prim]:
    return [p for b in boards(params) for p in b.parts()]


def _poly_extent(poly, axis):
    vals = [q[axis] for q in poly]
    return min(vals), max(vals)


def bearing_deg(dx: float, dy: float) -> float:
    return math.degrees(math.atan2(dx, dy)) % 360.0


def angle_off_reading(board: Board, target) -> float:
    """Horizontal angle between the reader's line of view (toward the board) and the target."""
    ex, ey, _ = board.eye()
    look = bearing_deg(-board.n[0], -board.n[1])
    to = bearing_deg(target[0] - ex, target[1] - ey)
    d = abs((to - look + 180.0) % 360.0 - 180.0)
    return d
