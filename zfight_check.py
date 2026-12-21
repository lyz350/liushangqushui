# -*- coding: utf-8 -*-
"""R10 | Audit actual Rhino files and Web geometry, in metres.

Group by oriented support plane, then union each object's coplanar triangles
before testing overlap. Only buried SW footing/fill contacts are exempt. Closed
surface contacts (opposite normals) are not coincident visible skins.
"""
from collections import defaultdict
import json
from pathlib import Path

import numpy as np
import rhino3dm as rh
from shapely import Polygon, STRtree, union_all, make_valid

TOL_AREA = .01


def xyz(q):
    return q.X, q.Y, q.Z


def _rim(face):
    """Planar caps of cylinders are sampled at 96 points. Extrusion caps use
    the actual joined trim, not the loose bounding box of the untrimmed surface.
    All planar Breps generated here have one outer loop and no interior holes.
    """
    edges = list(face.DuplicateFace(False).Edges)
    if len(edges) == 1:
        edge = edges[0]
        return [xyz(edge.PointAt(t)) for t in np.linspace(edge.Domain.T0, edge.Domain.T1, 96, endpoint=False)]
    links = defaultdict(list)
    for e in edges:
        u = tuple(round(v, 7) for v in xyz(e.PointAtStart))
        v = tuple(round(w, 7) for w in xyz(e.PointAtEnd))
        if u != v:
            links[u].append(v)
            links[v].append(u)
    assert links and all(len(v) == 2 for v in links.values()), "non-simple boundary"
    loop = [next(iter(links))]
    last = None
    for _ in range(len(links)-1):
        a, b = links[loop[-1]]
        last, nxt = loop[-1], b if a == last else a
        loop.append(nxt)
    assert len(set(loop)) == len(links)
    return loop


def model_faces(path):
    model = rh.File3dm.Read(str(path))
    assert model
    for obj in model.Objects:
        attr, geom = obj.Attributes, obj.Geometry
        name = attr.Name
        # Base model is layer-coloured. Different categories must be tested even
        # when the file does not contain named render materials.
        mat = (model.Materials[attr.MaterialIndex].Name if attr.MaterialIndex >= 0
               else model.Layers[attr.LayerIndex].Name)
        if isinstance(geom, rh.Extrusion):
            geom = geom.ToBrep(True)
        if isinstance(geom, rh.Brep):
            for face in geom.Faces:
                if face.IsPlanar():
                    n = np.array(xyz(face.NormalAt(0, 0)))
                    yield name, mat, _rim(face), -n if face.OrientationIsReversed else n
        if isinstance(geom, rh.Mesh):
            v = [xyz(p) for p in geom.Vertices]
            for i in range(geom.Faces.Count):
                a, b, c, d = geom.Faces[i]
                yield name, mat, [v[a], v[b], v[c]], None
                if c != d:
                    yield name, mat, [v[a], v[c], v[d]], None


def web_faces(path):
    """Read the generated static batches, t=0 instances, quads, and shader geometry."""
    scene = json.loads(Path(path).read_text(encoding="utf-8"))
    for batch in scene["batches"]:
        triangles = np.asarray(batch["tris"]).reshape(-1, 3, 3)
        first = 0
        for name, count in batch["ranges"]:
            for tri in triangles[first:first+count]:
                yield name, batch["material"], tri, None
            first += count
        assert first == len(triangles)
    lift = scene["lift"]["platform"]
    for tri in np.asarray(lift["tris"]).reshape(-1, 3, 3):
        yield lift["name"], lift["material"], tri, None
    for board in scene["boards"]:
        yield board["key"], "texture", board["quad"], board["normal"]
    cases = scene["showcases"]
    for pose, grade in zip(cases["poses_t0"], cases["grades"], strict=True):
        for part in cases["templates"][grade]:
            name = "Showcase_%d_%s" % (pose["i"]+1, part["name"])
            for tri in np.asarray(part["tris"]).reshape(-1, 3, 3) + np.array(pose["c"]):
                yield name, part["material"], tri, None
    for body in scene["water"]["bodies"]:
        yield body["name"], "water", [(x, y, body["z_top"]) for x, y in body["poly"]], (0, 0, 1)
    # nappe.ts builds 28 ruled strips per side. Each row is straight in y.
    water = scene["water"]
    ends = water["weir_z"][1:] + [scene["levels"]["pool_water"]]
    for item, bottom in zip(water["nappes"], ends, strict=True):
        x_end, x, y0, y1, _, lip, t = item["args"]
        drop = lip - t/2 - bottom
        reach = x - x_end
        for sign in (1., -1.):
            last = None
            for u in np.linspace(0., 1., 29):
                scale = sign * t/2 * (1-.7*u) / np.hypot(reach, 2*drop*u)
                cx, cz = x - reach*u - 2*drop*u*scale, lip - t/2 - drop*u*u + reach*scale
                pair = [(cx, y + side*(y1-y0)*.03*u, cz) for y, side in ((y0, 1), (y1, -1))]
                if last:
                    yield item["name"], "nappe", [last[0], pair[0], pair[1], last[1]], None
                last = pair


def overlaps(faces):
    planes = defaultdict(lambda: defaultdict(list))
    for name, material, vertices, normal in faces:
        xyzs = np.asarray(vertices)
        if normal is None:
            a, b, c = xyzs[:3]
            n = np.cross(b-a, c-a)
            length = np.linalg.norm(n)
            if length < 1e-10:
                continue
            normal = n/length
        axis = int(np.argmax(np.abs(normal)))
        height = np.dot(normal, xyzs[0])
        key = tuple(round(float(k), 5) for k in (*normal, height))
        planes[key][name, material].append(xyzs[:, [(axis+1) % 3, (axis+2) % 3]])
    for key, rows in planes.items():
        if len({m for _, m in rows}) < 2:
            continue
        tags, regions = list(rows), []
        for parts in rows.values():
            polys = [Polygon(v) for v in parts]
            regions.append(union_all([p if p.is_valid else make_valid(p) for p in polys]))
        tree = STRtree(regions)
        for i, (a, m) in enumerate(tags):
            for j in tree.query(regions[i]):
                b, n = tags[j]
                if j <= i or n == m:
                    continue
                common = regions[i].intersection(regions[j])
                if common.is_empty:
                    continue
                if (("Footing" in a and b.startswith("SW_Terrace_"))
                        or ("Footing" in b and a.startswith("SW_Terrace_"))):
                    # 柱基埋入西南铺装填层 -0.30…-0.05，埋置边界由 clash_check 另验。
                    axis = int(np.argmax(np.abs(key[:3])))
                    highest = (key[3]/key[2] if axis == 2 else common.bounds[3 if axis == 0 else 2])
                    if highest <= -.0499:
                        continue
                area = common.area / max(map(abs, key[:3]))
                if area > TOL_AREA + 1e-9:
                    yield round(area, 5), key, a, m, b, n


def scan(path):
    return sorted(overlaps(web_faces(path) if str(path).endswith(".json") else model_faces(path)), reverse=True)


if __name__ == "__main__":
    import sys
    failed = 0
    for file in sys.argv[1:] or ["liushang_qushui_v2.3dm", "liushang_qushui_v2_detailed.3dm",
                                 "web_threejs/public/scene_data.json"]:
        hits = scan(file)
        print(file, "overlaps > 0.01 m²:", len(hits))
        for hit in hits:
            print(hit)
        failed += len(hits)
    raise SystemExit(int(failed > 0))
