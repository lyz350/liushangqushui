# -*- coding: utf-8 -*-
"""Bamboo-slip reading lectern (竹简阅读台), rebuilt from _ref/lectern_reference.3dm.

Pure Python 2/3 closed quad meshes (pavilion_roof.RoofPart), shared by
detailed_3d_model.py and the previews.  Local frame = the reference: origin at
the floor centre, reader on the -y side, desk rising 30 deg towards +y.

Read from the reference (m): envelope 1.72 x 0.72 x 1.044; 30 mm side panels
(trapezoid, 0.64 high at the front, 1.044 at the back, y -0.299..0.361);
30 mm back panel; 40 mm desk slab (front edge 0.60..0.635 at y -0.339/-0.319,
back edge 0.95..0.985 at y 0.287/0.267) oversailing the sides by 40 mm at the
front; front lip 53 x 40 mm; 20 slips 0.05 x 0.62 x 0.01 lying on the desk.
In the reference the desk, the lip and the end slips run 30 mm into the side
panels; here they stop at the panels' inner faces (x = +-0.83) and the 20 slips
are re-spaced over that width.

R6 final scheme (笺's choice, see the R6 report): S1 placement; no canopy; cast-bronze
slips with raised inscription (weatherproof, tactile), honed black granite desk,
outdoor reconstituted-bamboo panels; front lip split by 10 mm weep gaps.
"""

from __future__ import division

import math

from pavilion_detail import _loft

HALF_W = 0.86
PANEL_T = 0.03
INNER = HALF_W - PANEL_T          # 0.83
SIDE_PROFILE = ((-0.299, 0.0), (0.361, 0.0), (0.361, 1.044), (-0.299, 0.64))
BACK_Y = (0.331, 0.361)
HEIGHT = 1.044
DESK_PROFILE = ((-0.319, 0.600), (0.287, 0.950), (0.267, 0.985), (-0.339, 0.635))
LIP_PROFILE = ((-0.339, 0.635), (-0.308, 0.652), (-0.331, 0.691), (-0.361, 0.674))
# Slips lie on the desk; their front ends stop ~1 cm short of the lip (the reference's
# slips run 5 mm into it).  Desk top line: z = 0.635 + (y + 0.339) * tan(30 deg).
SLIP_PROFILE = ((-0.300, 0.6575), (0.224, 0.960), (0.218, 0.970), (-0.306, 0.6675))
SLIP_W = 0.05
SLIP_COUNT = 20
DESK_TILT_DEG = math.degrees(math.atan2(0.985 - 0.635, 0.267 + 0.339))

# facing = side the reader stands on (front lip points that way) -> rotation of local -y
_ROT = {"S": 0.0, "N": math.pi, "E": 0.5 * math.pi, "W": -0.5 * math.pi}


def _placer(cx, cy, z0, facing):
    a = _ROT[facing]
    ca, sa = math.cos(a), math.sin(a)

    def world(x, y, z):
        return (cx + ca * x - sa * y, cy + sa * x + ca * y, z0 + z)
    return world


def _prism(name, kind, world, xa, xb, profile):
    """Closed prism: a (y, z) profile extruded along local x from xa to xb."""
    return _loft(name, kind, [[world(xa, y, z) for y, z in profile],
                              [world(xb, y, z) for y, z in profile]])


LIP_GAP = 0.010
LIP_GAP_EVERY = 4          # a weep gap after every 4th slip -> 4 gaps, 5 lip segments


def lip_gap_centres():
    xs = slip_positions()
    return [0.5 * (xs[k] + SLIP_W + xs[k + 1]) for k in range(LIP_GAP_EVERY - 1, len(xs) - 1, LIP_GAP_EVERY)]


def slip_positions(count=SLIP_COUNT):
    pitch = (2.0 * INNER - SLIP_W) / (count - 1)
    return [-INNER + k * pitch for k in range(count)]


def lectern_parts(prefix, cx, cy, z0, facing):
    """All closed parts of one lectern placed at (cx, cy, z0), reader on `facing` side."""
    w = _placer(cx, cy, z0, facing)
    yield _prism(prefix + "_Side_A", "lectern_frame", w, -HALF_W, -INNER, SIDE_PROFILE)
    yield _prism(prefix + "_Side_B", "lectern_frame", w, INNER, HALF_W, SIDE_PROFILE)
    yield _prism(prefix + "_Back", "lectern_frame", w, -INNER, INNER,
                 ((BACK_Y[0], 0.0), (BACK_Y[1], 0.0), (BACK_Y[1], HEIGHT), (BACK_Y[0], HEIGHT)))
    yield _prism(prefix + "_Desk", "lectern_top", w, -INNER, INNER, DESK_PROFILE)
    # R6: the 30 deg desk drains to its front edge -- the lip is split by 10 mm weep gaps
    # between slip groups so rain does not pond against it (slips are fixed bronze).
    xs = [-INNER] + [g for c in lip_gap_centres() for g in (c - 0.5 * LIP_GAP, c + 0.5 * LIP_GAP)] + [INNER]
    for k in range(0, len(xs), 2):
        yield _prism("{}_Lip_{}".format(prefix, k // 2 + 1), "lectern_frame", w, xs[k], xs[k + 1], LIP_PROFILE)
    for k, x in enumerate(slip_positions()):
        yield _prism("{}_Slip_{:02d}".format(prefix, k + 1), "lectern_slip", w, x, x + SLIP_W, SLIP_PROFILE)


def lectern_parts_for_spec(spec):
    """Parts for a liushang_core GroundElementSpec of kind 'lectern'."""
    cx, cy = 0.5 * (spec.xmin + spec.xmax), 0.5 * (spec.ymin + spec.ymax)
    return list(lectern_parts("Lectern_" + spec.label.split("_", 1)[-1], cx, cy, spec.zmin, spec.facing))
