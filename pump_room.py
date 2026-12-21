# -*- coding: utf-8 -*-
"""Pump room and removable cover, metres (Python 2/3).
The original room stays at x .80..3, y 1.80..4. Only the NW extraction
bay projects beyond it. The upper edges of all walls carry the roof slab.
"""
SAND_FILTER_DIAMETER_M = 1.20
SAND_FILTER_HEIGHT_M = 1.55
# Reuse the allowance behind the original 1 m pump / 2.20 m lift.
MANHOLE_HOIST_CLEARANCE_M = SAND_FILTER_HEIGHT_M + 1.20
MANHOLE_FRAME = (0.73, 2.09, 2.82, 4.18, -0.04, 0.015)
MANHOLE_LID = (0.76, 2.06, 2.85, 4.15, -0.02, 0.022)
BAY_ENVELOPE = (0.61, 2.21, 2.70, 4.30)


def frame_parts():
    """Open steel ring, without a solid plate under the removable lid."""
    a, b, c, d, z, top = MANHOLE_FRAME
    x, X, y, Y = MANHOLE_LID[:4]
    prefix = "PumpRoom_Manhole_StainlessFrame_%.2fx%.2fm_" % (b-a, d-c)
    return ((prefix + "West", (a, x, c, d, z, top)),
            (prefix + "East", (X, b, c, d, z, top)),
            (prefix + "South", (x, X, c, y, z, top)),
            (prefix + "North", (x, X, Y, d, z, top)))


# The wall returns and slab strips partition the union of the two footprints.
PUMP_ROOM_BOXES = (
    ("PumpRoom_Floor_Slab", (0.80, 3.00, 1.80, 4.00, -2.55, -2.40)),
    ("PumpRoom_Floor_West", (0.61, 0.80, 2.70, 4.00, -2.55, -2.40)),
    ("PumpRoom_Floor_North", (0.61, 2.21, 4.00, 4.30, -2.55, -2.40)),
    ("PumpRoom_Wall_South", (0.80, 3.00, 1.80, 1.95, -2.40, -0.45)),
    ("PumpRoom_Wall_East", (2.85, 3.00, 1.95, 3.85, -2.40, -0.45)),
    ("PumpRoom_Wall_North", (2.21, 3.00, 3.85, 4.00, -2.40, -0.45)),
    ("PumpRoom_Wall_West", (0.80, 0.95, 1.95, 2.70, -2.40, -0.45)),
    ("PumpRoom_Wall_BaySouth", (0.61, 0.95, 2.70, 2.85, -2.40, -0.45)),
    ("PumpRoom_Wall_BayWest", (0.61, 0.76, 2.85, 4.15, -2.40, -0.45)),
    ("PumpRoom_Wall_BayNorth", (0.61, 2.21, 4.15, 4.30, -2.40, -0.45)),
    ("PumpRoom_Wall_BayEast", (2.06, 2.21, 3.85, 4.15, -2.40, -0.45)),
    ("PumpRoom_Roof_South", (0.80, 3.00, 1.80, 2.70, -0.45, -0.30)),
    ("PumpRoom_Roof_BaySouth", (0.61, 3.00, 2.70, 2.85, -0.45, -0.30)),
    ("PumpRoom_Roof_West", (0.61, 0.76, 2.85, 4.15, -0.45, -0.30)),
    ("PumpRoom_Roof_East", (2.06, 3.00, 2.85, 4.00, -0.45, -0.30)),
    ("PumpRoom_Roof_Return", (2.06, 2.21, 4.00, 4.15, -0.45, -0.30)),
    ("PumpRoom_Roof_North", (0.61, 2.21, 4.15, 4.30, -0.45, -0.30)),
    # Steel upstand at the slab opening, 30 mm envelope including finishes.
    ("PumpRoom_Shaft_West", (0.73, 0.76, 2.82, 4.18, -0.30, -0.04)),
    ("PumpRoom_Shaft_East", (2.06, 2.09, 2.82, 4.18, -0.30, -0.04)),
    ("PumpRoom_Shaft_South", (0.76, 2.06, 2.82, 2.85, -0.30, -0.04)),
    ("PumpRoom_Shaft_North", (0.76, 2.06, 4.15, 4.18, -0.30, -0.04)),
)


def footing_keepouts():
    """The whole opening, including the void, must stay clear of pads."""
    return tuple(box for _, box in PUMP_ROOM_BOXES) + (MANHOLE_FRAME[:4] + (-0.30, 0.015),)
