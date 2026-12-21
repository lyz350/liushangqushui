# -*- coding: utf-8 -*-
"""Shared metre-based pavilion roof geometry for Rhino and Grasshopper."""

from __future__ import division

import math
from collections import namedtuple


SUPPORT_SLOPE_DEG = 8.0
POST_SIZE_M = 0.08
# xmin, xmax, ymin, ymax, base, ledger reference height, existing south post top
PAVILION_LAYOUT = (
    (0.40, 2.40, 0.80, 2.60, 0.0, 2.80, 2.94),
    (2.50, 4.30, 0.80, 2.10, 0.0, 2.50, 2.66),
    (0.40, 1.80, 2.70, 4.30, 0.0, 3.10, 3.08),
    (2.20, 3.40, 2.20, 3.00, 0.0, 2.40, 2.58),
    (0.40, 1.40, 4.40, 5.10, 0.0, 2.60, 2.60),
)

RoofPart = namedtuple("RoofPart", "name kind vertices faces")
RoofPanel = namedtuple("RoofPanel", "row col outline opening")


class RoofParameters(object):
    def __init__(self, slope_deg=8.0, overhang_m=0.035, cell_size_m=0.44,
                 opening_min=0.50, opening_max=0.76, fold_height_m=0.018):
        self.slope_deg = _bounded(slope_deg, 4.0, 12.0, "slope_deg")
        self.overhang_m = _bounded(overhang_m, 0.0, 0.045, "overhang_m")
        self.cell_size_m = _bounded(cell_size_m, 0.32, 0.65, "cell_size_m")
        self.opening_min = _bounded(opening_min, 0.36, 0.62, "opening_min")
        self.opening_max = _bounded(opening_max, 0.62, 0.82, "opening_max")
        self.fold_height_m = _bounded(fold_height_m, 0.0, 0.025, "fold_height_m")


def _bounded(value, low, high, name):
    value = float(value)
    if not low <= value <= high:
        raise ValueError("{} must be in [{}, {}]".format(name, low, high))
    return value


def pavilion_specs(ground_model=None):
    """Use the ledger footprints and retain the built model's post heights."""
    if ground_model is None:
        return [row[:5] + (row[-1],) for row in PAVILION_LAYOUT[:4]]
    return [
        (p.xmin, p.xmax, p.ymin, p.ymax, p.zmin, row[-1])
        for p, row in zip(ground_model.build_pavilions(), PAVILION_LAYOUT)
    ]


def roof_bounds(spec, params):
    x0, x1, y0, y1 = spec[:4]
    e = params.overhang_m
    return x0 - e, x1 + e, y0 - e, y1 + e


def _rect(x0, x1, y0, y1):
    return ((x0, y0), (x1, y0), (x1, y1), (x0, y1))


def _roof_grid(spec, params):
    x0, x1, y0, y1 = roof_bounds(spec, params)
    rim = POST_SIZE_M + params.overhang_m
    axes = []
    for low, high in ((x0 + rim, x1 - rim), (y0 + rim, y1 - rim)):
        span = high - low
        count = max(1, int(math.ceil(span / params.cell_size_m)))
        axes.append(tuple(low + span * i / count for i in range(count + 1)))
    return axes


def roof_panels(spec, params):
    """Divide along both roof axes and inset a graded quadrilateral in each cell."""
    xs, ys = _roof_grid(spec, params)
    gap_half = 0.008
    for row, (y0, y1) in enumerate(zip(ys, ys[1:])):
        y0, y1 = y0 + gap_half, y1 - gap_half
        for col, (x0, x1) in enumerate(zip(xs, xs[1:])):
            x0, x1 = x0 + gap_half, x1 - gap_half
            width, depth = x1 - x0, y1 - y0
            t = 0.72 * col / max(1, len(xs) - 2) + 0.28 * row / max(1, len(ys) - 2)
            fraction = params.opening_min + t * (params.opening_max - params.opening_min)
            hole_w = min(width * fraction, width - 0.046)
            hole_d = min(depth * fraction, depth - 0.046)
            cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
            shear = (1 if row % 2 == 0 else -1) * min(0.018, (width - hole_w) / 2.0 - 0.020)
            aperture = (
                (cx - hole_w / 2.0 - shear, cy - hole_d / 2.0),
                (cx + hole_w / 2.0 - shear, cy - hole_d / 2.0),
                (cx + hole_w / 2.0 + shear, cy + hole_d / 2.0),
                (cx - hole_w / 2.0 + shear, cy + hole_d / 2.0),
            )
            yield RoofPanel(row + 1, col + 1, _rect(x0, x1, y0, y1), aperture)


def _vertices(loop, elevation, offset):
    return tuple((x, y, elevation(y) + offset) for x, y in loop)


def _solid(name, kind, loop, bottom, top):
    vertices = _vertices(loop, bottom, 0.0) + _vertices(loop, top, 0.0)
    faces = (
        (3, 2, 1, 0), (4, 5, 6, 7),
        (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
    )
    return RoofPart(name, kind, vertices, faces)


def _folded_panel(panel, plane, fold_height):
    outline, opening = panel.outline, panel.opening
    panel_top = -0.039
    panel_bottom = -0.042
    # Cross-section runs up the outside of the folded edge, along the top,
    # down the aperture and back along the soffit. Shared edges stay welded.
    paths = [(outline, panel_bottom)]
    if fold_height > 0.0:
        (x0, y0), _, (x1, y1), _ = outline
        lip = _rect(x0 + 0.003, x1 - 0.003, y0 + 0.003, y1 - 0.003)
        paths.extend(((outline, panel_top + fold_height),
                      (lip, panel_top + fold_height), (lip, panel_top)))
    else:
        paths.append((outline, panel_top))
    paths.extend(((opening, panel_top), (opening, panel_bottom)))
    vertices = tuple(pt for loop, offset in paths for pt in _vertices(loop, plane, offset))
    faces = []
    for index in range(len(paths)):
        a = 4 * index
        b = 4 * ((index + 1) % len(paths))
        for corner in range(4):
            following = (corner + 1) % 4
            faces.append((a + corner, a + following, b + following, b + corner))
    return RoofPart("Panel_R{:02d}_C{:02d}".format(panel.row, panel.col),
                    "panel", vertices, tuple(faces))


def roof_parts(spec, params):
    """Yield closed solids for the rain skin, frame, rails and folded soffit."""
    _, _, post_y0, post_y1, _, post_south = spec
    x0, x1, y0, y1 = roof_bounds(spec, params)
    rx, ry = _roof_grid(spec, params)
    old_tan = math.tan(math.radians(SUPPORT_SLOPE_DEG))
    roof_tan = math.tan(math.radians(params.slope_deg))
    mid_y = (post_y0 + post_y1) / 2.0
    lift = 0.024 + abs(roof_tan - old_tan) * (y1 - y0) / 2.0

    def rain_plane(y):
        return post_south - old_tan * (mid_y - post_y0) + lift - roof_tan * (y - mid_y)

    def beam_bottom(y):
        return post_south - old_tan * (y - post_y0) - 0.075

    yield _solid("RainGlass", "glass", _rect(x0, x1, y0, y1), rain_plane,
                 lambda y: rain_plane(y) + 0.012)
    for name, loop in (
        ("South", _rect(x0, x1, y0, ry[0])),
        ("North", _rect(x0, x1, ry[-1], y1)),
        ("West", _rect(x0, rx[0], ry[0], ry[-1])),
        ("East", _rect(rx[-1], x1, ry[0], ry[-1])),
    ):
        yield _solid("Frame_" + name, "frame", loop, beam_bottom, rain_plane)

    # Rails touch the underside of the perforated modules along their seams.
    for i, x in enumerate(rx):
        left = x if i == 0 else x - 0.012
        right = x if i == len(rx) - 1 else x + 0.012
        yield _solid("Rail_U{:02d}".format(i + 1), "rail", _rect(left, right, ry[0], ry[-1]),
                     lambda y: rain_plane(y) - 0.067, lambda y: rain_plane(y) - 0.042)
    for j, y in enumerate(ry):
        front = y if j == 0 else y - 0.012
        back = y if j == len(ry) - 1 else y + 0.012
        for i, (left, right) in enumerate(zip(rx, rx[1:])):
            yield _solid("Rail_V{:02d}_{:02d}".format(j + 1, i + 1), "rail",
                         _rect(left + 0.012, right - 0.012, front, back),
                         lambda y: rain_plane(y) - 0.067, lambda y: rain_plane(y) - 0.042)

    for panel in roof_panels(spec, params):
        yield _folded_panel(panel, rain_plane, params.fold_height_m)


def roof_brep(part, geometry):
    """Build the same closed Brep with RhinoCommon or rhino3dm."""
    mesh = geometry.Mesh()
    try:
        for point in part.vertices:
            mesh.Vertices.Add(*point)
        for face in part.faces:
            mesh.Faces.AddFace(*face)
        mesh.Normals.ComputeNormals()
        if not mesh.IsValid or not mesh.IsClosed:
            raise ValueError("Invalid closed roof mesh: " + part.name)
        result = geometry.Brep.CreateFromMesh(mesh, True)
        if result is None or not result.IsValid or not result.IsSolid:
            raise ValueError("Invalid roof solid: " + part.name)
        return result
    finally:
        dispose = getattr(mesh, "Dispose", None)
        if dispose is not None:
            dispose()
