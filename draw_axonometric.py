# -*- coding: utf-8 -*-
'''draw_axonometric.py -- V2-A 参数化系统轴测分解图 (东南向, 四层沿 Z 拉开)
所有场地几何均由 liushang_core.SiteParameters 及其派生模型取得;
本脚本只含绘图常量(层间距/颜色/字号/偏移), 不含任何硬编码场地坐标.
'''
import os
import sys
import math
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.colors import to_rgb, to_rgba
from matplotlib.patches import Polygon, Patch, Circle
from matplotlib.lines import Line2D

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from liushang_core import (SiteGeometryBuilder, WaterLoopModel, ShowcaseTrackModel,
                           GroundElementsModel, DualPeriodEvaluator,
                           build_default_comparison_schemes)

# ---------------- 绘图常量 (非场地坐标) ----------------
OUT_PNG = os.path.join(HERE, 'v2_axonometric_exploded.png')
FONT_REG = 'C:/Windows/Fonts/msyh.ttc'
FONT_BOLD = 'C:/Windows/Fonts/msyhbd.ttc'
DPI = 200
FIG_W_IN = 18.0
VIEW_AZ_DEG = 30.0      # 视点方位: 由正南向东偏 30 度 (东南向)
VIEW_EL_DEG = 30.0      # 俯角
LAYER_GAP = 3.5         # 层间抬高(绘图单位, m)
LABEL_W = 10.5
TITLE_H = 4.0
LEGEND_H = 6.0
RIGHT_PAD = 1.5

for _f in (FONT_REG, FONT_BOLD):
    if os.path.exists(_f):
        font_manager.fontManager.addfont(_f)
FONT_NAME = font_manager.FontProperties(fname=FONT_REG).get_name()
plt.rcParams['font.family'] = [FONT_NAME]
plt.rcParams['axes.unicode_minus'] = False

ZONE_COL = {'pool': '#8FB8CC', 'tier3_channel': '#9CCBEA', 'tier2_view': '#F3DDB0',
            'tier1_view': '#E8BE7C', 'colonnade': '#DDD6C8', 'south_edge': '#BDBDBD',
            'east_edge': '#BDBDBD', 'sw_corner': '#B5C4A5'}
TRENCH_COL = '#2C3E50'
WATER_COL = '#1E78C8'
HIDDEN_COL = '#8E44AD'
AMBER = '#E0A030'
GREY_SUB = '#8A8F96'
KIND_COL = {'board': '#C0504D', 'pavilion': '#8FA05A', 'bridge': '#A59986',
            'bridge_stair': '#C4B8A2', 'mirror_basin': '#5DADE2'}
STAIR_COL = '#7FAF98'

# ---------------- 参数与模型 (全部来自 liushang_core) ----------------
SCHEME_NAME, p = next((n, sp) for n, sp in build_default_comparison_schemes() if n.startswith('V2-A'))
SCHEME_TAG = SCHEME_NAME.split()[0]
site = SiteGeometryBuilder(p)
water = WaterLoopModel(p, site)
track = ShowcaseTrackModel(p)
ground = GroundElementsModel(p)
ev = DualPeriodEvaluator(p).evaluate_all(SCHEME_NAME)
zones = site.build_zones()
SITE_RECT = [(0.0, 0.0), (p.site_length_x, 0.0), (p.site_length_x, p.site_depth_y), (0.0, p.site_depth_y)]

# ---------------- 轴测投影 ----------------
_az = math.radians(VIEW_AZ_DEG)
_el = math.radians(VIEW_EL_DEG)
C = np.array([math.cos(_el) * math.sin(_az), -math.cos(_el) * math.cos(_az), math.sin(_el)])  # 指向观察者
_f = -C
_r = np.cross(_f, np.array([0.0, 0.0, 1.0]))
R = _r / np.linalg.norm(_r)
U = np.cross(R, _f)


def proj(x, y, z):
    P = np.array([x, y, z], dtype=float)
    return float(P @ R), float(P @ U)


def depth(x, y, z):
    return float(np.array([x, y, z], dtype=float) @ C)


def shade(color, f):
    r, g, b = to_rgb(color)
    return (min(1.0, r * f), min(1.0, g * f), min(1.0, b * f))


class Layer:
    '''一层: 收集图元, 按画家算法(由远到近)绘制.'''

    def __init__(self, ax, dz, bounds):
        self.ax = ax
        self.dz = dz
        self.bounds = bounds
        self.items = []

    def _lift(self, pts):
        return [(x, y, z + self.dz) for x, y, z in pts]

    def _uv(self, pts):
        uv = [proj(*q) for q in pts]
        self.bounds.extend(uv)
        return uv

    def poly(self, pts, fc, ec='#555555', lw=0.5, alpha=1.0, bias=0.0, ls='-'):
        P = self._lift(pts)
        key = float(np.mean([depth(*q) for q in P])) + bias
        uv = self._uv(P)
        face = to_rgba(fc, alpha)

        def draw(zo, uv=uv, face=face, ec=ec, lw=lw, ls=ls):
            self.ax.add_patch(Polygon(uv, closed=True, fc=face, ec=ec, lw=lw, ls=ls,
                                      zorder=zo, joinstyle='round'))
        self.items.append((key, draw))

    def line(self, pts, color, lw=1.0, ls='-', bias=0.0, marker=None, ms=4):
        P = self._lift(pts)
        key = float(np.mean([depth(*q) for q in P])) + bias
        uv = self._uv(P)
        us = [a for a, _ in uv]
        vs = [b for _, b in uv]

        def draw(zo, us=us, vs=vs):
            self.ax.plot(us, vs, color=color, lw=lw, ls=ls, marker=marker, ms=ms,
                         zorder=zo, solid_capstyle='round')
        self.items.append((key, draw))

    def text(self, x, y, z, s, size=10, color='#222222', dx=0, dy=0, ha='center', va='center',
             bias=1000.0, weight='normal'):
        P = self._lift([(x, y, z)])[0]
        key = depth(*P) + bias
        uv = self._uv([P])[0]

        def draw(zo, uv=uv):
            self.ax.annotate(s, uv, xytext=(dx, dy), textcoords='offset points', fontsize=size,
                             color=color, ha=ha, va=va, fontweight=weight, zorder=zo,
                             bbox=dict(boxstyle='round,pad=0.15', fc='white', ec='none', alpha=0.78))
        self.items.append((key, draw))

    def box(self, x0, x1, y0, y1, z0, z1, color, alpha=1.0, bias=0.0, ec='#3B3B3B', lw=0.5):
        z0 = z0 + self.dz
        z1 = z1 + self.dz
        faces = [((0, 0, 1), 1.10, [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]),
                 ((1, 0, 0), 0.86, [(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)]),
                 ((-1, 0, 0), 0.70, [(x0, y0, z0), (x0, y1, z0), (x0, y1, z1), (x0, y0, z1)]),
                 ((0, -1, 0), 0.72, [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)]),
                 ((0, 1, 0), 0.62, [(x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)])]
        vis = []
        for n, sh, f in faces:
            if float(np.dot(n, C)) > 1e-9:
                vis.append((depth(*np.mean(f, axis=0)), sh, f))
        vis.sort(key=lambda t: t[0])
        key = depth(0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)) + bias
        drawn = []
        for _, sh, f in vis:
            uv = [proj(*q) for q in f]
            self.bounds.extend(uv)
            drawn.append((uv, to_rgba(shade(color, sh), alpha)))

        def draw(zo, drawn=drawn):
            for i, (uv, face) in enumerate(drawn):
                self.ax.add_patch(Polygon(uv, closed=True, fc=face, ec=ec, lw=lw,
                                          zorder=zo + i * 0.01, joinstyle='round'))
        self.items.append((key, draw))

    def flush(self, zc):
        for key, draw in sorted(self.items, key=lambda t: t[0]):
            zc[0] += 1
            draw(zc[0])


# ---------------- L1 台阶基底 ----------------
def zdraw_of(z):
    return p.pool_bottom_z if z.key == 'pool' else z.elevation_z


def build_riser_walls(zd):
    '''台阶竖向立面: 相邻分区共享边且标高不同处生成竖墙, 仅保留朝向观察者的面.'''
    def kq(pt):
        return (round(pt[0], 6), round(pt[1], 6))
    verts = sorted({kq(v) for z in zones for v in z.vertices_xy})
    seg_map = {}
    for z in zones:
        pts = [kq(v) for v in z.vertices_xy]
        n = len(pts)
        for i in range(n):
            a = pts[i]
            b = pts[(i + 1) % n]
            l2 = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2
            if l2 < 1e-12:
                continue
            on = [(0.0, a), (l2, b)]
            for v in verts:
                if v == a or v == b:
                    continue
                cr = (b[0] - a[0]) * (v[1] - a[1]) - (b[1] - a[1]) * (v[0] - a[0])
                dt = (v[0] - a[0]) * (b[0] - a[0]) + (v[1] - a[1]) * (b[1] - a[1])
                if abs(cr) < 1e-6 and 1e-9 < dt < l2 - 1e-9:
                    on.append((dt, v))
            on.sort()
            for (_, s), (_, e) in zip(on, on[1:]):
                seg_map.setdefault(frozenset((s, e)), []).append((z, s, e))
    walls = []
    for lst in seg_map.values():
        if len(lst) < 2:
            continue
        lst = sorted(lst, key=lambda t: zd[t[0].key])
        low, high = lst[0][0], lst[-1][0]
        zlo, zhi = zd[low.key], zd[high.key]
        if abs(zhi - zlo) < 1e-9:
            continue
        a, b = lst[0][1], lst[0][2]
        tx, ty = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(tx, ty)
        nx, ny = -ty / ln, tx / ln
        mx, my = 0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1])
        if not low.contains_xy(mx + nx * 1e-3, my + ny * 1e-3):
            nx, ny = -nx, -ny
        if nx * C[0] + ny * C[1] > 1e-9:
            walls.append((a, b, zlo, zhi, high.key))
    return walls


def build_L1(L):
    zd = {z.key: zdraw_of(z) for z in zones}
    trench_on = p.pool_trench_depth_m > 0
    x0, x1 = 0.0, p.pool_length_x
    z_tr = p.pool_bottom_z - p.pool_trench_depth_m
    ts = track.trench_south_y
    yn = p.rail_wall_y
    for z in zones:
        if z.key == 'pool' and trench_on:
            y_min = min(v[1] for v in z.vertices_xy)
            pts = [(x0, y_min, zd['pool']), (x1, y_min, zd['pool']),
                   (x1, ts, zd['pool']), (x0, ts, zd['pool'])]
        else:
            pts = [(x, y, zd[z.key]) for x, y in z.vertices_xy]
        L.poly(pts, ZONE_COL[z.key], ec='#FFFFFF', lw=0.8)
    if trench_on:
        L.poly([(x0, ts, z_tr), (x1, ts, z_tr), (x1, yn, z_tr), (x0, yn, z_tr)],
               TRENCH_COL, ec='#111111', lw=0.8)
        L.poly([(x0, yn, z_tr), (x1, yn, z_tr), (x1, yn, zd['pool']), (x0, yn, zd['pool'])],
               shade(TRENCH_COL, 1.35), ec='#111111', lw=0.8)
    for a, b, zlo, zhi, hk in build_riser_walls(zd):
        L.poly([(a[0], a[1], zlo), (b[0], b[1], zlo), (b[0], b[1], zhi), (a[0], a[1], zhi)],
               shade(ZONE_COL[hk], 0.72), ec='#6A6A6A', lw=0.5)


# ---------------- L2 曲水 ----------------
def build_L2(L):
    L.poly([(x, y, 0.0) for x, y in SITE_RECT], 'none', ec='#C8C8C8', lw=0.8, ls='--', bias=-5000)
    for z in zones:
        if z.key == 'tier3_channel':
            L.poly([(x, y, z.elevation_z) for x, y in z.vertices_xy], WATER_COL,
                   ec=WATER_COL, lw=0.6, alpha=0.35, bias=-100)
        if z.key == 'pool':
            L.poly([(x, y, p.pool_water_z) for x, y in z.vertices_xy], WATER_COL,
                   ec=WATER_COL, lw=0.6, alpha=0.35, bias=-100)
    wp = water.get_waypoints()
    names = sorted(wp)
    from water_detail import bank_polygons
    for name, material, poly, z0, z1 in bank_polygons(p):
        L.poly([(x, y, z1) for x, y in poly], '#a29077' if material == 'bluestone' else '#175a78',
               ec='#4a6476', lw=.45, bias=350)
    L.line([(q.x, q.y, q.z) for q in water.plan_axis()], WATER_COL, lw=1.9, bias=500)
    hid = [(q.x, q.y, q.z) for q in water.get_hidden_return_polyline()]
    L.line(hid, HIDDEN_COL, lw=2.2, ls=(0, (5, 3)), bias=500, marker='s', ms=4)
    L.text(hid[2][0], hid[2][1], hid[2][2], '地下泵房', size=10, color=HIDDEN_COL, dy=-14, bias=2000)
    for k in names:
        L.text(wp[k].x, wp[k].y, wp[k].z, k, size=12, color='#0B3D75', dx=10, dy=10,
               bias=2000, weight='bold')
    step_drop = p.total_drop_m / 3.0
    y_lo = p.cascade_center_y - 0.5 * p.weir_width_bw
    y_hi = p.cascade_center_y + 0.5 * p.weir_width_bw
    for i, wx in enumerate(site.get_weir_x_positions()):
        zc = -i * step_drop
        L.line([(wx, y_lo, zc), (wx, y_hi, zc)], '#0A3A78', lw=3.0, bias=800)
        L.text(wx, y_lo, zc, '堰 x=%.1f' % wx, size=9.5, dy=-12, bias=2000)


# ---------------- L3 轨道与展柜 ----------------
def build_L3(L):
    L.poly([(x, y, 0.0) for x, y in SITE_RECT], 'none', ec='#C8C8C8', lw=0.8, ls='--', bias=-5000)
    pool = next(z for z in zones if z.key == 'pool')
    L.poly([(x, y, p.pool_water_z) for x, y in pool.vertices_xy], WATER_COL,
           ec=WATER_COL, lw=0.6, alpha=0.22, bias=-500)
    L.line([(q.x, q.y, q.z) for q in track.get_track_polyline()], '#37474F', lw=2.2, bias=-300)
    # R12 主展柜（MainShowcase_*；zun_parts 为兼容入口名）
    from zun_display import zun_parts, levels as main_levels
    main_col = {'glass': '#b6dfeb', 'inkstone': '#2b3036', 'steel_dark': '#30363e',
                'granite_bridge': '#b0aaa0', 'bronze_slip': '#8a6a3e', 'led': '#ffd696'}
    for part in zun_parts(p):
        for face in part.faces:
            L.poly([part.vertices[i] for i in face], main_col.get(part.kind, '#ae7644'),
                   alpha=.30 if part.kind == 'glass' else 1., ec='none', lw=0., bias=510)
    L.text(p.zun_x, p.zun_y, main_levels(p)['top'], '主展柜', size=9.5, dy=-18, bias=2000)
    for ps in track.get_all_poses(0):
        hw, hd, hh = (v*.5 for v in ps.size)
        c = ps.center
        bias = 400.0 if ps.is_visible else -1000.0
        zr = c.z - track.bracket_drop_m  # R11 L 型支架：水下水平臂 + 立臂
        L.line([(c.x, p.rail_wall_y, zr), (c.x, c.y, zr), (c.x, c.y, c.z - hh)], '#555555', lw=1.0, bias=bias)
        L.box(c.x - hw, c.x + hw, c.y - hd, c.y + hd, c.z - hh, c.z + hh,
              AMBER if ps.is_visible else GREY_SUB, bias=bias)


# ---------------- L4 地面要素 ----------------
def build_L4(L):
    L.poly([(x, y, 0.0) for x, y in SITE_RECT], '#F4F4F4', ec='#B0B0B0', lw=0.8, alpha=0.6, bias=-5000)
    for _, (a, b, c) in site.get_step_polylines().items():
        L.line([(a[0], a[1], 0.0), (b[0], b[1], 0.0), (c[0], c[1], 0.0)], '#B8B8B8', lw=0.9,
               ls=':', bias=-4000)
    boards = ground.build_boards()
    pavs = ground.build_pavilions()
    bridge = ground.build_east_bridge()
    stairs = ground.build_east_bridge_stairs()
    west_stair = [ground.build_west_stair_segments()[0]] + ground.build_west_stair_steps()
    basin = ground.build_ne_mirror_basin()
    import display_boards
    import stone_bridge
    from r9_details import profile
    for part in stone_bridge.bridge_parts(p):
        if part.shape == "box":
            L.box(*part.args, KIND_COL['bridge'], lw=.3)
        else:
            outline = profile(part)
            lo, hi = part.args[1:]
            L.poly([(x, lo, z) for x, z in outline], KIND_COL['bridge'], lw=.3)
            for (a, z), (b, t) in zip(outline, outline[1:] + outline[:1]):
                if a > b:
                    L.poly([(a, lo, z), (b, lo, t), (b, hi, t), (a, hi, z)], '#cbbda5', lw=.25)
    for board in display_boards.boards(p):
        for part in board.parts():
            pts, z, t = part.args
            xs, ys = zip(*pts)
            L.box(min(xs), max(xs), min(ys), max(ys), z, t, '#c57746', lw=.25)
    specs = boards + pavs + [ground.build_west_lift()] + west_stair
    for s in specs:
        L.box(s.xmin, s.xmax, s.ymin, s.ymax, s.zmin, s.zmax, KIND_COL.get(s.kind, STAIR_COL))
    if p.ne_basin_enabled:
        L.box(basin.xmin, basin.xmax, basin.ymin, basin.ymax, basin.zmin, basin.zmax,
              KIND_COL['mirror_basin'], alpha=0.85, bias=-2000)
        L.text(0.5 * (basin.xmin + basin.xmax), 0.5 * (basin.ymin + basin.ymax), basin.zmax,
               basin.label, size=10, dy=-4, bias=3000)
    L.text(0.5 * (bridge.xmin + bridge.xmax), 0.5 * (bridge.ymin + bridge.ymax), bridge.zmax,
           '东桥浅石拱', size=10, dy=-16, bias=3000)
    if pavs:
        L.text(sum(0.5 * (s.xmin + s.xmax) for s in pavs) / len(pavs),
               sum(0.5 * (s.ymin + s.ymax) for s in pavs) / len(pavs),
               max(s.zmax for s in pavs), '遮挡亭簇', size=10, dy=12, bias=3000)
    wst = ground.build_west_stair()
    L.text(0.5 * (wst.xmin + wst.xmax), 0.5 * (wst.ymin + wst.ymax), wst.zmax,
           wst.label, size=10, dy=-14, bias=3000)
    if boards:
        b0 = boards[0]
        L.text(0.5 * (b0.xmin + b0.xmax), 0.5 * (b0.ymin + b0.ymax), b0.zmax, '竹简阅读台' if b0.kind == 'lectern' else '诗牌展板', size=10,
               dy=12, bias=3000)


def main():
    fig = plt.figure()
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_aspect('equal')
    ax.axis('off')
    bounds = []
    layers = [Layer(ax, k * LAYER_GAP, bounds) for k in range(4)]
    build_L1(layers[0])
    build_L2(layers[1])
    build_L3(layers[2])
    build_L4(layers[3])

    # 层间灰色细虚线竖向对位线 (连接场地角点)
    for k in range(3):
        for (x, y) in SITE_RECT:
            a = proj(x, y, k * LAYER_GAP)
            b = proj(x, y, (k + 1) * LAYER_GAP)
            ax.plot([a[0], b[0]], [a[1], b[1]], color='#9A9A9A', lw=0.7, ls=(0, (4, 4)), zorder=1)
            bounds.extend([a, b])

    us = [b[0] for b in bounds]
    vs = [b[1] for b in bounds]
    left = min(us) - LABEL_W
    right = max(us) + RIGHT_PAD
    bottom = min(vs) - LEGEND_H
    top = max(vs) + TITLE_H
    W, H = right - left, top - bottom
    fig.set_size_inches(FIG_W_IN, FIG_W_IN * H / W)
    ax.set_xlim(left, right)
    ax.set_ylim(bottom, top)

    zc = [10]
    for L in layers:
        L.flush(zc)

    # 层标注 (名称 + 关键数值, 数值来自 DualPeriodEvaluator)
    led, hyd, kin, el = ev['ledger'], ev['hydraulics'], ev['kinematics'], ev['elements']
    labels = [
        ('L1  台阶基底', ['观赏面积 %.1f m²' % led['total_viewing_area_m2'],
                        '站立容量 %d 人' % led['standing_capacity_normal_05']]),
        ('L2  曲水回路', ['可见水线占比 %.1f%%' % hyd['visible_ratio_pct'],
                        '循环周期 %.1f min' % hyd['total_cycle_min']]),
        ('L3  轨道与展柜', ['三档 %d 柜 (水上 %d) + 主展柜' % (kin['showcase_count'], kin['visible_showcase_count']),
                          '轨道周期 %.1f min' % kin['cycle_time_min']]),
        ('L4  地面要素', [('%s %d %s · 亭簇 %d 座' % (
            '阅读台' if el.get('display_scheme') in ('S1', 'S2') else '展板',
            el['lectern_count'] if el.get('display_scheme') in ('S1', 'S2') else el['board_count'],
            '座' if el.get('display_scheme') in ('S1', 'S2') else '块',
            el['pavilion_count'])),
                        '东北镜池 %.1f m²' % el['ne_basin_area_m2']]),
    ]
    for k, (title, lines) in enumerate(labels):
        v0 = proj(0.0, 0.0, k * LAYER_GAP)[1]
        ax.text(left + 0.4, v0 + 0.3, title, fontsize=17, fontweight='bold', color='#1F2D3D',
                ha='left', va='bottom', zorder=2000)
        for i, s in enumerate(lines):
            ax.text(left + 0.4, v0 - 0.2 - 0.85 * i, s, fontsize=13, color='#333333',
                    ha='left', va='top', zorder=2000)

    # 指北针 (真实北向 +Y 经投影后的屏幕方向)
    n0 = np.array(proj(0.0, 0.0, 0.0))
    n1 = np.array(proj(0.0, 1.0, 0.0))
    d = (n1 - n0) / np.linalg.norm(n1 - n0)
    rad = 1.6
    cx, cy = right - 3.0, top - 2.6
    ax.add_patch(Circle((cx, cy), rad, fc='white', ec='#444444', lw=1.2, zorder=2000))
    ax.annotate('', xy=(cx + d[0] * rad * 0.85, cy + d[1] * rad * 0.85),
                xytext=(cx - d[0] * rad * 0.7, cy - d[1] * rad * 0.7),
                arrowprops=dict(arrowstyle='-|>', lw=2.2, color='#C0392B'), zorder=2001)
    ax.text(cx + d[0] * (rad + 0.6), cy + d[1] * (rad + 0.6), 'N', fontsize=16, fontweight='bold',
            ha='center', va='center', zorder=2001)

    # 图名 / 注释
    ax.text(left + 0.4, top - 1.4, '参数化系统轴测分解图（东南向 %d°，%s）' % (VIEW_AZ_DEG, SCHEME_TAG),
            fontsize=28, fontweight='bold', color='#111111', ha='left', va='center', zorder=2000)
    ax.text(left + 0.4, bottom + 0.5, '全部几何由 liushang_core.SiteParameters 派生',
            fontsize=13, color='#555555', ha='left', va='bottom', zorder=2000)

    # 图例
    handles = [Patch(fc=ZONE_COL[z.key], ec='#777777', label=z.name) for z in zones]
    handles += [
        Patch(fc=TRENCH_COL, ec='#111111', label='北墙轨槽 (池底再降 %.2f m)' % p.pool_trench_depth_m),
        Line2D([0], [0], color=WATER_COL, lw=3.6, label='可见水线 P1→P5'),
        Line2D([0], [0], color=HIDDEN_COL, lw=2.2, ls='--', label='隐藏回水'),
        Patch(fc=to_rgba(WATER_COL, 0.35), ec=WATER_COL, label='水面'),
        Patch(fc=AMBER, ec='#333333', label='水上展柜'),
        Patch(fc=GREY_SUB, ec='#333333', label='水下展柜'),
        Patch(fc=KIND_COL['board'], ec='#333333',
              label='竹简阅读台' if el.get('display_scheme') in ('S1', 'S2') else '诗牌展板'),
        Patch(fc=KIND_COL['pavilion'], ec='#333333', label='遮挡亭簇'),
        Patch(fc=KIND_COL['bridge'], ec='#333333', label='石桥 / 踏步'),
        Patch(fc=STAIR_COL, ec='#333333', label='西侧直跑楼梯'),
        Patch(fc=KIND_COL['mirror_basin'], ec='#333333', label='东北镜池'),
    ]
    ax.legend(handles=handles, loc='lower center', bbox_to_anchor=(0.5, 1.5 / H), ncol=5,
              fontsize=12, frameon=False, columnspacing=1.6, handlelength=1.8)

    fig.savefig(OUT_PNG, dpi=DPI, facecolor='white')
    plt.close(fig)
    im = plt.imread(OUT_PNG)
    print('saved', OUT_PNG)
    print('pixels (w x h):', im.shape[1], 'x', im.shape[0])


if __name__ == '__main__':
    main()
