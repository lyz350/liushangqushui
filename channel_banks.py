# -*- coding: utf-8 -*-
"""渠内曲岸 A。与 GH 共用等距采样，几何和水力使用同一组横断面。

沿用 ①②③ 边界桩号 27+8 m，直段由中心线增量替换。暗色石带
画在过水断面中点，水量账按宽度积分，不能把弯道增程乘回槽宽。
"""
import math

FIRST_X = 8.55
PITCH_M = 3.50
COUNT = 7
HALF_M = 1.50
SUBDIVISIONS = 24
STRIP_M = .16
# 距堰位控制线向西的唇端。第 3 道收进 160 mm，给出水端 L 柜留出抛距。
LIP_OFFSETS_M = (.20, .20, .04)
FINGER_RADIUS_M = .120
POCKET_M = .175


def nappes(p, heads, xs, head):
    """理想水平初速按水头上限估，几何取上缘抛距，未计风、挂壁及翻齿散射。"""
    speed = math.sqrt(2*9.81*head)
    thick = p.pump_flow_m3s/(p.weir_width_bw*speed)
    dz = p.total_drop_m/3
    sheets = []
    for k, (x, offset) in enumerate(zip(xs, LIP_OFFSETS_M)):
        crest = -k*dz + heads["weir_crest_z"]
        lip_z = crest + .002 + thick
        tail = -(k+1)*dz + heads["weir_level_z"] if k < 2 else p.pool_water_z
        flight_s = math.sqrt(2*max(0., lip_z-tail)/9.81)
        sheets.append({"lip_x": x-offset, "lip_top_z": lip_z, "tail_z": tail,
                       "speed_mps": speed, "thickness_m": thick,
                       "throw_m": speed*flight_s, "foot_x": x-offset-speed*flight_s})
    return sheets


def projection(p, width):
    """窄渠扫掠保持最少 1 m。原宽已小于 1 m 的对比项不再加矶。"""
    return max(0., min(p.bank_projection_m, width - 1.)) if p.curved_banks else 0.


def sections(p, width):
    """x, y_south, y_north, index. Cosine lobes join the two banks tangentially."""
    a = projection(p, width)
    y0 = p.south_margin
    yield 6., y0, y0 + width, -1
    if a:
        for i in range(COUNT):
            for j in range(SUBDIVISIONS + 1):
                u = j / SUBDIVISIONS
                x = FIRST_X + i * PITCH_M + HALF_M * (2*u - 1)
                d = .5 * a * (1 - math.cos(math.tau*u))
                yield x, y0 + (d if i % 2 == 0 else 0), y0 + width - (d if i % 2 else 0), i
    yield 33. - width / 2, y0, y0 + width, -1


def profiles(p, width):
    """凸矶实边，扣除矶体后的单一过水轮廓，中心线。"""
    travel = list(sections(p, width))
    stones = []
    for i in range(COUNT):
        side = [(x, (lo if i % 2 == 0 else hi)) for x, lo, hi, k in travel if k == i]
        if side:
            stones.append(side[::-1] if i % 2 == 0 else side)
    south = [(x, lo) for x, lo, hi, k in travel if k >= 0 and k % 2 == 0]
    north = [(x, hi) for x, lo, hi, k in travel if k >= 0 and k % 2]
    y = p.south_margin
    wetted = [(6., y)] + south + [(33., y), (33., y+width)] + north[::-1] + [(6., y+width)]
    axis = [(x, (lo+hi)/2) for x, lo, hi, _ in travel]
    return stones, wetted, axis


def survey(p, width):
    a = projection(p, width)
    asec = list(sections(p, width))
    area = extra = 0.
    for (x0, y0, z0, _), (x1, y1, z1, _) in zip(asec, asec[1:]):
        dx = x1 - x0
        area += dx * (width - ((z0-y0) + (z1-y1))/2)
        extra += math.hypot(dx, ((y1+z1) - (y0+z0))/2) - dx
    return {"projection_m": a, "count": COUNT if a else 0, "min_width_m": width - a,
            "stone_area_m2": max(0., area), "extra_m": extra,
            "approach_m": 7.55 - (p.south_margin + width)}


def open_channel(p, width, q, weir_head):
    """方案估算。低档仍沿用同一堰顶，以堰前水深作保守流速上界。

    Manning n=0.014；每矶按速度头计圆顺转弯及收缩，扩散按突扩估算。
    平面直角转向另计。对泵扬程另计水面抬高，不重复加入堰上水头。
    """
    geo = survey(p, width)
    g = 9.81
    coeff = (2/3) * .62 * math.sqrt(2*g) * p.weir_width_bw
    crest = -(.06 / coeff)**(2/3)
    level = crest + weir_head
    h = p.channel_depth_h + level
    if h <= 0:
        raise ValueError("干渠，堰前水深非正")
    v0 = q / (h * width)
    wmin = geo["min_width_m"]
    vn = q / (h * wmin)
    n, a = geo["count"], geo["projection_m"]

    def friction(b):
        return (.014 * q / (h*b))**2 / (h*b/(b + 2*h))**(4/3)

    # 桩号恒长部分和变宽段分别积分。端部 ①→② 及 ②→③ 保持旧标距。
    loss = (35 - 2*HALF_M*n) * friction(width)
    sec = list(sections(p, width))
    for (x, lo, hi, i), (u, l2, h2, j) in zip(sec, sec[1:]):
        if i >= 0 and i == j:
            loss += math.hypot(u-x, .5*(l2+h2-lo-hi)) * friction(.5*(hi-lo+h2-l2))
    # 局部阻力系数均为待水工复核的方案假设，随扰动幅度减至 0。
    bends = n * .10 * (a/.82)**2 * vn**2/(2*g) + .6 * v0**2/(2*g)
    transitions = n * (.12*a/width + (a/width)**2) * vn**2/(2*g)
    rise = loss + bends + transitions
    head = level + rise
    # 封闭西口及东内岸缺段；裸露铺装若无返边会溢流。全程以渠首上界校核。
    edges = {"south_out": .05, "south_in": .05, "east_out": .05, "east_in": .05,
             "west_return": .05, "east_shelf": .05, "basin_cheeks": .12}
    return {
        **{k: round(v, 5) for k, v in geo.items()},
        "weir_crest_z": round(crest, 5), "weir_level_z": round(level, 5),
        "flow_depth_m": round(h, 5), "throat_velocity_mps": round(vn, 4),
        "channel_velocity_mps": round(v0, 4), "froude": round(vn/math.sqrt(g*h), 3),
        "bend_loss_m": round(bends, 6), "transition_loss_m": round(transitions, 6),
        "friction_m": round(loss, 6), "head_rise_m": round(rise, 6),
        "head_z": round(head, 6), "curb_freeboard_m": round(.05-head, 6),
        "edge_clearance_m": {k: round(z-head, 6) for k, z in edges.items()},
        "bare_paving_behind_return_m": round(-head, 6),
        "no_spill": all(z > head for z in edges.values()),
        "south_time_s": round((27*width - geo["stone_area_m2"])*h/q, 3),
        "east_time_s": round(8*width*h/q, 3),
    }
