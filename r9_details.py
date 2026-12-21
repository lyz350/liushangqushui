"""R9 · metres, kN. Review quantities for the default scheme only."""
import json
import math
from pathlib import Path

import bamboo_paving as bp
import display_boards as db
import stone_bridge as sb
from liushang_core import BAMBOO, STONE_BRIDGE as S

DISCLAIMER = "估算，非结构计算书，待结构专业复核"
# Proposed details outside the R8 envelope, all subject to specialist review.
BRIDGE = dict(stone_kn_m3=26.0, crowd_kn_m2=5.0, footing_t_m=0.25,
              footing_width_m=0.50, footing_top_z=-0.65, joint_invert_fall=0.01)


def profile(part):
    """Longitudinal XZ outline, including projected railing."""
    if part.shape == "xz":
        return part.args[0]
    x0, x1, _, _, z0, z1 = part.args
    return [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]


def north_projection(params=None):
    """Deck cut with northern balustrade beyond. Exclude stair side cheeks."""
    return [p for p in sb.bridge_parts(params)
            if "_S_" not in p.name and not p.name.endswith("_S") and p.kind != "bridge_cheek"]


def clearance():
    """Use the checked ray samples, not the GH rectangular envelope."""
    path = Path(__file__).parent / "_out" / "r8_metrics_v6.json"
    return json.loads(path.read_text(encoding="utf-8"))["bridge_main"]["clearance"]


def volume_in_span(part, limits):
    """Clip a prism at both water edges before using the shoelace formula."""
    pts = profile(part)
    for bound, sign in zip(limits, (1, -1)):
        clipped = []
        for (x, z), (u, v) in zip(pts, pts[1:] + pts[:1]):
            inside = (x - bound) * sign >= 0
            if inside:
                clipped.append((x, z))
            if inside != ((u - bound) * sign >= 0):
                clipped.append((bound, z + (v - z) * (bound - x) / (u - x)))
        pts = clipped
    lo, hi = sb._yr(part)
    return (hi - lo) * abs(sum(x * v - z * u for (x, z), (u, v)
                               in zip(pts, pts[1:] + pts[:1]))) / 2


def reactions(w, span, rise, alpha, area):
    """Symmetric three-hinge proxy. alpha is the end tangent angle."""
    if min(span, rise, area) <= 0 or w < 0:
        raise ValueError("invalid geometry or load")
    h, v = w * span**2 / (8 * rise), w * span / 2
    n = h * math.cos(alpha) + v * math.sin(alpha)
    return dict(w_kn_m=w, H_kn=h, V_kn=v, R_kn=math.hypot(h, v), N_kn=n,
                shear_kn=v * math.cos(alpha) - h * math.sin(alpha),
                mean_normal_mpa=n / area / 1000)


def bridge_report():
    frame = sb.BridgeFrame()
    arch = sb.arch_geometry(frame)
    width = frame.y_hi - frame.y_lo
    area = width * S["arch_ring_m"]
    span = arch["span"]
    parts = sb.arch_parts(frame)
    volumes = {key: sum(volume_in_span(p, frame.channel_x) for p in group)
               for key, group in [("body", parts), ("rails", sb.balustrade_parts(frame))]}
    dead = sum(volumes.values()) * BRIDGE["stone_kn_m3"] / span
    live = (frame.walk_y[1] - frame.walk_y[0]) * BRIDGE["crowd_kn_m2"]
    hs = sb.bay_heights(frame)
    transition = [x for x, a, b in zip(frame.post_xs()[1:], hs, hs[1:]) if a != b]
    slabs = [p for p in parts if p.kind == "bridge_beam"]
    return dict(assumed=BRIDGE, arch=arch, ring_width_m=width, end_area_m2=area,
                ring_t_m=S["arch_ring_m"], blocks=S["arch_voussoirs"],
                key_index=1 + S["arch_voussoirs"] // 2, deck_slabs=len(slabs),
                slab_length_m=slabs[0].args[1] - slabs[0].args[0],
                joint_m=slabs[1].args[0] - slabs[0].args[1],
                west_abutment_x=frame.abut_w, east_abutment_x=frame.abut_e,
                transition_x_m=transition, bay_heights_m=hs, widths=sb.clear_widths(),
                in_span_m3=volumes, dead_kn_m=dead, live_kn_m=live,
                cases={name: reactions(w, span, arch["rise"], arch["alpha"], area)
                       for name, w in [("dead", dead), ("full", dead + live)]})


def paving_report():
    field = bp.fields()[0]
    data = bp.summary()[field.key]
    data.update(keel_mm=[1000 * BAMBOO[k] for k in ("keel_w_m", "keel_t_m")],
                clip_mm=[1000 * x for x in (bp.CLIP_W, bp.CLIP_N, bp.CLIP_H)],
                clips=sum(p.kind == "bamboo_clip" for p in bp.field_parts(field)),
                fall=BAMBOO["tray_fall"],
                fall_mm=round(1000 * (field.rect[3] - field.rect[2]) * BAMBOO["tray_fall"], 2))
    return data


def board_report(b):
    q = {p.name.split("_", 2)[2]: p for p in b.parts()}
    return dict(**b.cfg, plinth_m=[math.dist(*b.footprint()[:2]), db.PLINTH_N,
                                   q["Plinth"].args[2] - b.base],
                post_m=[db.POST_U, db.POST_N], cap_m=[db.CAP_N, db.CAP_H],
                shoe_m=[db.SHOE_N, db.SHOE_H, db.SHOE_T], retainer_m=[db.STRIP_W, db.STRIP_T],
                core_face_m=[db.CORE_T, db.FACE_T], lamp_m=[b.w - 2 * db.LIGHT_SETBACK,
                                                           db.LIGHT_N, db.LIGHT_H],
                light_k=3000, distance_m=b.reading_distance(),
                eye_above_floor_m=[b.eye(seated)[2] - b.floor for seated in (False, True)])


def report():
    return dict(status=DISCLAIMER, bridge=bridge_report(), paving=paving_report(),
                boards={b.key: board_report(b) for b in db.boards()})


if __name__ == "__main__":
    Path("r9_details.json").write_text(json.dumps(report(), indent=2, ensure_ascii=False) + "\n",
                                      encoding="utf-8", newline="\n")
