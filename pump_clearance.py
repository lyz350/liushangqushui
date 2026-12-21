"""Equipment lift clearance over the open hatch in the delivered pavilion mesh."""
from export_pavilion_detail import build_cluster
from pump_room import MANHOLE_LID, MANHOLE_HOIST_CLEARANCE_M, PUMP_ROOM_BOXES


def _clip(poly, axis, bound, sign):
    """Clip a 3D face against one vertical half-plane, interpolating Z."""
    result = []
    for a, b in zip(poly[-1:] + poly, poly):
        da, db = sign * (a[axis] - bound), sign * (b[axis] - bound)
        if (da < 0) != (db < 0):
            result.append(tuple(u + (v-u)*da/(da-db) for u, v in zip(a, b)))
        if db >= 0:
            result.append(b)
    return result


def lift_report():
    x0, x1, y0, y1, _, sill = MANHOLE_LID
    planes = ((0, x0, 1), (0, x1, -1), (1, y0, 1), (1, y1, -1))
    hits = []
    for i, _, parts in build_cluster():
        for part in parts:
            if part.kind == "footing":
                continue
            for face in part.faces:
                # Same diagonal as clash_check.solid_from_part.
                for j in range(1, len(face)-1):
                    poly = [part.vertices[face[k]] for k in (0, j, j+1)]
                    for plane in planes:
                        poly = _clip(poly, *plane)
                        if not poly:
                            break
                    hits.extend((z, i, part.name, x, y) for x, y, z in poly)
    z, pavilion, part, x, y = min(hits)
    floor = dict(PUMP_ROOM_BOXES)["PumpRoom_Floor_Slab"][-1]
    return dict(member=f"Pavilion_{pavilion}_{part}", xyz=(x, y, z),
                clear=z-sill, required=MANHOLE_HOIST_CLEARANCE_M,
                lift=sill-floor, point=sill+MANHOLE_HOIST_CLEARANCE_M,
                margin=z-sill-MANHOLE_HOIST_CLEARANCE_M)


if __name__ == "__main__":
    print(lift_report())
