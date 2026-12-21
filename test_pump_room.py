"""R9b: permanent clear path after removing lid and service equipment."""
from pathlib import Path

import pytest
import bamboo_paving
from liushang_core import WEST_STAIR_X
from pump_clearance import lift_report
from pump_room import (MANHOLE_FRAME, MANHOLE_LID, PUMP_ROOM_BOXES,
                       SAND_FILTER_DIAMETER_M, footing_keepouts, frame_parts)


def overlaps(a, b):
    return all(min(a[i+1], b[i+1]) > max(a[i], b[i])+1e-8 for i in (0, 2, 4))


def test_floor_to_lid_clear_square():
    room = dict(PUMP_ROOM_BOXES)
    x, X, y, Y = MANHOLE_LID[:4]
    assert SAND_FILTER_DIAMETER_M == 1.20
    assert min(X-x, Y-y) >= SAND_FILTER_DIAMETER_M + 2*.05 - 1e-9
    assert (room["PumpRoom_Shaft_West"][1], room["PumpRoom_Shaft_East"][0],
            room["PumpRoom_Shaft_South"][3], room["PumpRoom_Shaft_North"][2]) == (x, X, y, Y)
    path = (x, X, y, Y, -2.40, 0.022)
    for name, box in PUMP_ROOM_BOXES + frame_parts():
        assert not overlaps(path, box), name


def test_all_pads_retained_and_separated():
    pads = bamboo_paving._footings(None)
    assert len(pads) == 16
    for i, name, rect in pads:
        assert not any(overlaps(rect+(-.30, -.05), b) for b in footing_keepouts()), (i, name)
    assert MANHOLE_FRAME[2]-bamboo_paving.fields()[0].rect[3] == pytest.approx(.405)
    assert WEST_STAIR_X[0]-MANHOLE_FRAME[1] == pytest.approx(.06)


def test_whole_opening_below_roof():
    report = lift_report()
    assert report["member"] == "Pavilion_3_RingBeam_E"
    assert report["lift"] == pytest.approx(2.422)
    assert report["point"] == pytest.approx(2.772)
    assert report["clear"] == pytest.approx(2.936, abs=.001)
    assert report["margin"] > .18


def test_written_frame_lid_and_terrace():
    rhino = pytest.importorskip("rhino3dm")
    path = Path(__file__).with_name("liushang_qushui_v2_detailed.3dm")
    model = rhino.File3dm.Read(str(path))
    boxes = {}
    for obj in model.Objects:
        name = obj.Attributes.Name or ""
        if not name.startswith(("PumpRoom_Manhole_", "SW_Terrace_", "PumpRoom_Shaft_")):
            continue
        coords = [v.Location for v in obj.Geometry.Vertices]
        bounds = tuple(op(getattr(p, axis) for p in coords) for axis in "XYZ" for op in (min, max))
        boxes[name] = bounds
        if "StoneInfillLid" not in name:
            assert not overlaps(bounds, MANHOLE_LID[:4]+(-.30, .022)), name
    ring = [b for n, b in boxes.items() if "StainlessFrame_1.36x1.36m_" in n]
    assert len(ring) == 4
    assert tuple(op(b[i] for b in ring) for i, op in enumerate((min, max)*3)) == pytest.approx(MANHOLE_FRAME)
    assert boxes["PumpRoom_Manhole_StoneInfillLid_1.30x1.30m"] == pytest.approx(MANHOLE_LID)
    for name, box in PUMP_ROOM_BOXES:
        if "Shaft_" in name:
            assert boxes[name] == pytest.approx(box)
