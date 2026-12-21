"""R10b · V4 的 16:9 实体投影。用深度缓冲复核水舌轮廓，供正式渲染前排版。"""
from pathlib import Path

import numpy as np
from PIL import Image

import clash_check as cc
from detailed_3d_model import V4_VIEW
from r8_metrics import default_params
from sightlines import camera_axes


PROJECTION = "_out/r10b_v4_visibility.png"
RENDER = "_out/r10b_view4_tier1_cascade.png"
COLORS = {
    "Cascade_Water_Nappe_": (184, 245, 245),
    "Cascade_": (69, 103, 113),
    "Water_": (61, 144, 159),
    "NE_MirrorPool_Still": (84, 149, 159),
    "EastBridge_": (175, 163, 145),
    "Showcase_": (201, 140, 77),
    "GuideRail_": (67, 77, 84),
    "DisplayBoard_": (68, 94, 81),
    "ToothPlate_": (98, 110, 118),
}


def _clip(tri, near=.02):
    """Clip at the near plane before dividing by depth."""
    polygon = []
    for i, pt in enumerate(tri):
        prev = tri[i-1]
        if (pt[2] > near) != (prev[2] > near):
            polygon.append(prev + (near-prev[2]) / (pt[2]-prev[2]) * (pt-prev))
        if pt[2] > near:
            polygon.append(pt)
    for i in range(2, len(polygon)):
        yield np.array([polygon[0], polygon[i-1], polygon[i]])


def _paint(tri, scale, depth, ids, index):
    """Barycentric interpolation of reciprocal depth at pixel centres."""
    height, width = depth.shape
    inv = 1 / tri[:, 2]
    x = width/2 + scale*tri[:, 0]*inv
    y = height/2 - scale*tri[:, 1]*inv
    a, b = max(0, int(x.min())), min(width, int(x.max())+1)
    c, d = max(0, int(y.min())), min(height, int(y.max())+1)
    det = (y[1]-y[2])*(x[0]-x[2]) + (x[2]-x[1])*(y[0]-y[2])
    if b <= a or d <= c or abs(det) < 1e-8:
        return
    dx = np.arange(a, b)[None, :] + .5 - x[2]
    for start in range(c, d, 96):
        region = np.s_[start:min(start+96, d), a:b]
        dy = np.arange(start, min(start+96, d))[:, None] + .5 - y[2]
        u = ((y[1]-y[2])*dx + (x[2]-x[1])*dy) / det
        v = ((y[2]-y[0])*dx + (x[0]-x[2])*dy) / det
        z = inv[2] + u*(inv[0]-inv[2]) + v*(inv[1]-inv[2])
        hit = (u >= 0) & (v >= 0) & (u+v <= 1) & (z > depth[region])
        depth[region][hit] = z[hit]
        ids[region][hit] = index


def draw(path):
    """Project the detailed model, including the t=0 cases, on a 36 mm horizontal gate."""
    solids = cc.detailed_site_solids(params=default_params(), exclude_prefix="\x00")
    width, height = 1920, 1080
    _, eye, _, lens = V4_VIEW
    axes = camera_axes(V4_VIEW)
    scale = width*lens/36
    ids = np.zeros((height, width), dtype=np.int32)
    depth = np.zeros((height, width))
    palette = [(235, 242, 241)]
    objects = [0]
    sun = np.array([-.42, -.30, .85])
    for index, obj in enumerate(solids, 1):
        tris = obj.tris
        if obj.name.startswith(("Water_", "NE_MirrorPool_Still")):
            tris = tris[np.isclose(tris[:, :, 2], tris[:, :, 2].max()).all(1)]
        camera = (tris-eye) @ axes
        dist = camera[:, :, 2]
        keep = (dist > .02).any(1)
        for i, dim in enumerate((width, height)):
            for sign in (-1, 1):
                keep &= (sign*camera[:, :, i]*scale <= dist*dim/2).any(1)
        base = next((rgb for k, rgb in COLORS.items() if obj.name.startswith(k)), (199, 196, 184))
        for xyz, tri in zip(tris[keep], camera[keep]):
            normal = np.cross(xyz[1]-xyz[0], xyz[2]-xyz[0])
            normal /= max(np.linalg.norm(normal), 1e-12)
            normal *= np.sign(normal @ (eye-xyz[0]))
            palette.append(np.array(base)*(.72 + .32*max(0., normal @ sun)))
            objects.append(index)
            for clipped in _clip(tri):
                _paint(clipped, scale, depth, ids, len(palette)-1)
    image = np.array(palette)[ids]
    owner = np.array(objects)[ids]
    for axis in (0, 1):
        image[np.diff(owner, axis=axis, prepend=0) != 0] *= .67
    for index, obj in enumerate(solids, 1):
        if obj.name.startswith(("Cascade_Water_Nappe_", "Water_Cascade_Basin_")):
            print(obj.name, int((owner == index).sum()), "visible pixels")
    Image.fromarray(image.clip(0, 255).astype("uint8")).save(path)


if __name__ == "__main__":
    draw(Path(__file__).parent / PROJECTION)
