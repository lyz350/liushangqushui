'''compose_a1_boards.py - 排版 2 张 A1 竖版展板（594x841 mm），输出 PDF（矢量文字 + 嵌图）与 PNG 预览。

叙事：A1-01 场地问题 -> 方案生成与比较（含参数化流程）；A1-02 空间方案 -> 构造 -> 使用场景与效果校核。
所有数字从 liushang_core.DualPeriodEvaluator 与 gh_build_report.json 读取；图片均为本目录脚本生成的成果图。
缺图（如现场照片、人流实测）以红色虚线占位框标出，由品丞补充，不生成虚假照片。

用法：python compose_a1_boards.py v1      -> boards/_iter/v1_A1-01.png, v1_A1-02.png, v1.pdf
      python compose_a1_boards.py final   -> 覆盖 boards/ 下 3 个正式文件
'''

import json
import os
import sys
import re
import unicodedata

import numpy as np
from PIL import Image, ImageOps

import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Rectangle  # noqa: E402

from liushang_core import DualPeriodEvaluator, build_default_comparison_schemes  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
NL = chr(10)

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, 'boards')
ITER_DIR = os.path.join(OUT_DIR, '_iter')
W_MM, H_MM = 594.0, 841.0
MARGIN = 20.0
GUT = 6.0
CW = (W_MM - 2 * MARGIN - 11 * GUT) / 12.0
FULL = W_MM - 2 * MARGIN
TOP = 86.0
BOTTOM = H_MM - MARGIN - 14 - 6
PNG_DPI = 200
INK, MUTED, WATER, AMBER, RED, LINE = '#0f172a', '#475569', '#0284c7', '#d97706', '#dc2626', '#cbd5e1'
GREEN, VIOLET, BG = '#16a34a', '#7c3aed', '#f8fafc'
NOLEAD = '，。、；：！？）》」”,.;:)!?'
plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'Noto Sans CJK SC']
plt.rcParams['axes.unicode_minus'] = False
plt.rcParams['pdf.fonttype'] = 42


def span(n):
    return n * CW + (n - 1) * GUT


def cx(i):
    return MARGIN + i * (CW + GUT)


def metrics():
    rows = []
    for name, p in build_default_comparison_schemes():
        rows.append((name, p, DualPeriodEvaluator(p).evaluate_all(name)))
    rec = next(r for r in rows if r[0].startswith('V2-A'))
    gh_path = os.path.join(HERE, 'gh_build_report.json')
    gh = json.load(open(gh_path, encoding='utf-8')) if os.path.exists(gh_path) else None
    return rows, rec, gh


def wrap(s, w_mm, size):
    '''按字宽手动换行（CJK=1em，其余约0.58em），避免文字溢出模块。'''
    em = size * 0.3528
    out = []
    for para in s.split(NL):
        line, cur = '', 0.0
        for tok in re.findall(r"[A-Za-z0-9_.%+=<>/:\-≥≤²³°×~]+|.", para):
            c = sum(em if unicodedata.east_asian_width(ch) in ('W', 'F') else em * 0.62 for ch in tok)
            if line and cur + c > w_mm and tok[0] not in NOLEAD and tok != ' ':
                out.append(line.rstrip())
                line, cur = '', 0.0
            line += tok
            cur += c
        out.append(line.rstrip())
    return NL.join(out)


def load_img(path, crop=None, auto=False, pad=0.008, max_side=3600):
    full = os.path.join(HERE, path)
    if not os.path.exists(full):
        return None
    im = Image.open(full).convert('RGB')
    W, H = im.size
    box = (0, 0, W, H)
    if auto:
        g = np.asarray(im.convert('L').reduce(8))
        ys, xs = np.where(g < 248)
        if len(xs):
            l, r, t, b = xs.min() * 8, (xs.max() + 1) * 8, ys.min() * 8, (ys.max() + 1) * 8
            pw, ph = int(pad * W), int(pad * H)
            box = (max(0, l - pw), max(0, t - ph), min(W, r + pw), min(H, b + ph))
    elif crop:
        l, t, r, b = crop
        box = (int(l * W), int(t * H), int(r * W), int(b * H))
    im = im.crop(box)
    if max(im.size) > max_side:
        s = max_side / float(max(im.size))
        im = im.resize((int(im.width * s), int(im.height * s)), Image.LANCZOS)
    return np.asarray(im)


def load_photo_cover(path, target_ratio, anchor_x=0.5, anchor_y=0.5, max_side=2400):
    '''读取实拍照片并按 target_ratio (w/h) 等比居中裁切铺满，不拉伸不变形。'''
    full = os.path.join(HERE, path)
    if not os.path.exists(full):
        return None
    im = ImageOps.exif_transpose(Image.open(full)).convert('RGB')
    w, h = im.size
    cur_ratio = w / float(h)
    if cur_ratio > target_ratio:
        nw = int(round(h * target_ratio))
        x0 = int(round((w - nw) * max(0.0, min(1.0, anchor_x))))
        box = (x0, 0, x0 + nw, h)
    else:
        nh = int(round(w / target_ratio))
        y0 = int(round((h - nh) * max(0.0, min(1.0, anchor_y))))
        box = (0, y0, w, y0 + nh)
    im = im.crop(box)
    if max(im.size) > max_side:
        s = max_side / float(max(im.size))
        im = im.resize((int(im.width * s), int(im.height * s)), Image.LANCZOS)
    return np.asarray(im)


def img_aspect(path):
    full = os.path.join(HERE, path)
    if not os.path.exists(full):
        return 1.4
    with Image.open(full) as im:
        return im.width / float(im.height)


class Board:
    '''mm 坐标、原点在左上角的版面；ov 为最上层的全版覆盖坐标轴（文字、表格、占位框）。'''

    def __init__(self):
        self.fig = plt.figure(figsize=(W_MM / 25.4, H_MM / 25.4), facecolor=BG)
        self.ov = self.fig.add_axes([0, 0, 1, 1])
        self.ov.set_xlim(0, W_MM)
        self.ov.set_ylim(H_MM, 0)
        self.ov.set_axis_off()
        self.ov.set_zorder(10)

    def _ax(self, x, y, w, h):
        return self.fig.add_axes([x / W_MM, 1 - (y + h) / H_MM, w / W_MM, h / H_MM])

    def module(self, x, y, w, h, code, title, accent=WATER, scale=None):
        ax = self._ax(x, y, w, h)
        ax.set_xlim(0, w)
        ax.set_ylim(h, 0)
        ax.set_axis_off()
        ax.add_patch(Rectangle((0, 0), w, h, fc='white', ec=LINE, lw=0.6))
        ax.add_patch(Rectangle((0, 0), 2.2, 9.0, fc=accent, ec='none'))
        ax.text(4.5, 5.2, '%s  %s' % (code, title), fontsize=11.5, fontweight='bold', color=INK, va='center')
        if scale:
            ax.text(w - 3, 5.2, scale, fontsize=8.5, color=accent, ha='right', va='center')

    def image(self, path, x, y, w, h, crop=None, auto=False):
        arr = load_img(path, crop, auto)
        if arr is None:
            self.placeholder(x, y, w, h, '缺图：' + path)
            return
        ax = self._ax(x, y, w, h)
        ax.set_axis_off()
        ax.imshow(arr, interpolation='lanczos')
        ax.set_anchor('C')

    def photo(self, path, x, y, w, h, anchor_x=0.5, anchor_y=0.5):
        arr = load_photo_cover(path, w / float(h), anchor_x=anchor_x, anchor_y=anchor_y)
        if arr is None:
            self.placeholder(x, y, w, h, '缺图：' + path)
            return
        ax = self._ax(x, y, w, h)
        ax.set_axis_off()
        ax.imshow(arr, interpolation='lanczos')
        ax.set_aspect('auto')
        self.ov.add_patch(Rectangle((x, y), w, h, fill=False, ec=LINE, lw=0.5))

    def placeholder(self, x, y, w, h, text, size=8.4):
        self.ov.add_patch(Rectangle((x, y), w, h, fill=False, ec=RED, lw=0.9, ls=(0, (4, 3))))
        self.ov.text(x + w / 2, y + h / 2, text, ha='center', va='center', fontsize=size, color=RED, linespacing=1.4)

    def text(self, x, y, s, size=8.4, color=INK, weight='normal', w=None, ha='left'):
        if w:
            s = wrap(s, w, size)
        self.ov.text(x, y, s, fontsize=size, color=color, fontweight=weight, va='top', ha=ha, linespacing=1.4)
        return y + (s.count(NL) + 1) * size * 0.3528 * 1.6

    def table(self, x, y, colw, head, rows, rh=7.0, size=8.4, hl=None, dashed=False):
        ov = self.ov
        tw = float(sum(colw))
        ov.add_patch(Rectangle((x, y), tw, rh, fc='#e2e8f0', ec='none'))
        xx = x
        for w, t in zip(colw, head):
            ov.text(xx + 1.8, y + rh / 2, t, fontsize=size, fontweight='bold', color=MUTED, va='center')
            xx += w
        for i, row in enumerate(rows):
            yy = y + rh * (i + 1)
            ov.plot([x, x + tw], [yy, yy], color=LINE, lw=0.5)
            xx = x
            for w, t in zip(colw, row):
                ov.text(xx + 1.8, yy + rh / 2, t, fontsize=size, va='center',
                        color=AMBER if hl == i else INK, fontweight='bold' if hl == i else 'normal')
                xx += w
        ec = RED if dashed else LINE
        ov.add_patch(Rectangle((x, y), tw, rh * (len(rows) + 1), fill=False, ec=ec, lw=0.9 if dashed else 0.6,
                               ls=(0, (4, 3)) if dashed else '-'))
        if dashed:
            xx = x
            for w in colw[:-1]:
                xx += w
                ov.plot([xx, xx], [y, y + rh * (len(rows) + 1)], color=RED, lw=0.4, ls=(0, (2, 3)))
        return y + rh * (len(rows) + 1)

    def header(self, title, subtitle, kpis):
        ax = self._ax(MARGIN, MARGIN, FULL, 58)
        ax.set_xlim(0, FULL)
        ax.set_ylim(58, 0)
        ax.set_axis_off()
        ax.add_patch(Rectangle((0, 0), FULL, 58, fc=INK, ec='none'))
        ax.text(8, 17, title, fontsize=34, fontweight='bold', color='white', va='center')
        ax.text(8, 33, subtitle, fontsize=11.5, color='#cbd5e1', va='center')
        kw = (FULL - 16) / len(kpis)
        for i, (val, lab) in enumerate(kpis):
            x0 = 8 + i * kw
            ax.add_patch(FancyBboxPatch((x0, 40), kw - 4, 14, boxstyle='round,pad=0,rounding_size=1.5',
                                        fc='#1e293b', ec='none'))
            ax.text(x0 + 3, 47, val, fontsize=13, fontweight='bold', color='#7dd3fc', va='center')
            ax.text(x0 + kw - 7, 47, lab, fontsize=8.5, color='#cbd5e1', va='center', ha='right')

    def footer(self, text):
        ax = self._ax(MARGIN, H_MM - MARGIN - 14, FULL, 14)
        ax.set_xlim(0, 1)
        ax.set_ylim(1, 0)
        ax.set_axis_off()
        ax.add_patch(Rectangle((0, 0), 1, 1, fc=INK, ec='none'))
        ax.text(0.012, 0.5, text, fontsize=9.5, color='white', va='center')

    def save(self, pdf, png_path):
        pdf.savefig(self.fig, facecolor=self.fig.get_facecolor())
        self.fig.savefig(png_path, dpi=PNG_DPI, facecolor=self.fig.get_facecolor())
        plt.close(self.fig)


def mod_img(bd, x, y, w, h, code, title, path, accent=WATER, scale=None, crop=None, note=None, auto=False):
    bd.module(x, y, w, h, code, title, accent, scale)
    inner_h = h - 12 - (10 if note else 0)
    bd.image(path, x + 2, y + 10.5, w - 4, inner_h, crop=crop, auto=auto)
    if note:
        bd.text(x + 4, y + h - 9, note, size=8.4, color=MUTED, w=w - 8)


def tile_row(bd, x, y, w, items, gap=4.0, cap=9.0):
    '''一排等高小图：items = [(说明, [图路径...]), ...]，高度按宽高比自动算出以铺满宽度。'''
    asp = [sum(img_aspect(q) for q in ps) + 0.05 * (len(ps) - 1) for _, ps in items]
    h = (w - gap * (len(items) - 1)) / sum(asp)
    xx = x
    for (cap_txt, ps), a in zip(items, asp):
        cw_ = h * a
        ix = xx
        for q in ps:
            iw = h * img_aspect(q)
            bd.image(q, ix, y, iw, h)
            ix += iw + h * 0.05
        bd.ov.add_patch(Rectangle((xx, y), cw_, h, fill=False, ec=LINE, lw=0.4))
        bd.text(xx, y + h + 1.0, cap_txt, size=8.2, color=INK, w=cw_)
        xx += cw_ + gap
    return h + cap


def sweep_rows(gh):
    if not gh or 'sweeps' not in gh:
        return []
    names = [('ChannelWidth', '渠宽 b (m)'), ('ShowcaseSpeed', '展柜速度 v (m/s)'), ('BridgeCenterY', '桥位 y (m)')]
    out = []
    for k, lab in names:
        v = gh['sweeps'].get(k)
        if not v:
            continue
        vals = [e['value'] for e in v]
        sc = [e['l5']['Score'] for e in v]
        bad = [e['value'] for e in v if not e['l5']['AllChecksOK']]
        out.append((lab, '%g → %g' % (vals[0], vals[-1]), '%.1f → %.1f' % (sc[0], sc[-1]), '%.1f' % max(sc),
                    ('未过 ' + ' / '.join('%g' % x for x in bad)) if bad else '全部通过'))
    return out


def board_one(rows, rec, gh, pdf, png):
    name, p, r = rec
    led, hyd, kin, el, dp = r['ledger'], r['hydraulics'], r['kinematics'], r['elements'], r['dual_period']
    bd = Board()
    bd.header('流觞曲水 · LIUSHANG QUSHUI', '同济 CAUP C 楼南侧下沉广场  ·  命题二 校园公共空间设计  ·  A1-01 场地问题 → 方案生成与比较',
              [('%.2f m²' % led['gross_site_area_m2'], '设计范围'), ('%.2f%%' % hyd['visible_ratio_pct'], '可见曲水'),
               ('%d 柜 / %.1f min' % (kin['showcase_count'], kin['cycle_time_min']), '循环展柜'),
               ('%d 人' % led['standing_capacity_normal_05'], '站立容量'), ('%.2f' % r['composite_score'], 'V2-A 评分')])
    w7, w5 = span(7), span(5)
    y = TOP

    # ---- R1: B1-01 场地关系 + B1-02 现状问题目标
    h1 = 156
    mod_img(bd, cx(0), y, w7, h1, 'B1-01', '场地关系与到达方向', 'v2_site_context.png', scale='底图 ABCD楼.dwg',
            crop=(0.08, 0.22, 0.88, 0.66),
            note='红框＝设计范围 %.1f × %.1f m；绿箭头＝西入口（日常，窄楼梯直面停车区）；蓝箭头＝东入口（主要/仪式性）；'
                 '紫箭头＝C 楼檐廊（潜在到达，午间实拍几乎无人）' % (p.site_length_x, p.site_depth_y))
    bx = cx(7)
    bd.module(bx, y, w5, h1, 'B1-02', '场地现状 · 核心问题 · 设计目标', AMBER, '工作日午间实拍')
    pw = (w5 - 8 - 2 * 3) / 3.0
    ph = 44.0
    photos = [
        ('site_photos/01_gravel_pool_and_shrubs.jpg', '① 干涸卵石池与灌木', 0.50, 0.56),
        ('site_photos/02_west_stair_and_parking.jpg', '② 窄楼梯直面停车区', 0.50, 0.42),
        ('site_photos/03_empty_deck_and_colonnade.jpg', '③ 空荡平台与孤立展架', 0.50, 0.68),
    ]
    for i, (pth, cap, ax_, ay_) in enumerate(photos):
        px = bx + 4 + i * (pw + 3)
        bd.photo(pth, px, y + 12.5, pw, ph, anchor_x=ax_, anchor_y=ay_)
        bd.text(px + 0.5, y + 12.5 + ph + 1.0, cap, size=7.6, color=MUTED, w=pw - 1)
    bd.text(bx + 4, y + 62.5, '人流观察与模拟表（实拍几乎无穿行；激活后数值为模拟假设）', size=8.0, color=AMBER, weight='bold')
    ty = y + 68.5
    tb = bd.table(bx + 4, ty, [48, 44, 62, 62], ['时段', '口径', '通过人数', '停留 / 在场'],
                  [['工作日午间', '实拍观察', '≈ 0（无穿行）', '仅 1 人活动*'],
                   ['课间 10 min', '模拟假设', '%d（假设）' % dp['peak_10min_passers'], '%d（同时停留）' % dp['peak_simultaneous_dwell']],
                   ['上课平峰', '模拟假设', '—', '%d（同时停留）' % dp['offpeak_simultaneous_dwell']]],
                  rh=6.6, size=8.0, dashed=False)
    txt = NL.join([
        '现状（工作日午间实拍）：水池干涸铺满卵石并散落空心砖，排水篦子外露；三级台阶被修剪灌木封死；'
        '西楼梯窄陡且顶端直面停放车辆；木平台与室内门厅冷清，几乎无人穿行。',
        '核心问题：① 台阶与水池均“失活”，且被灌木与停车截断；② 场馆界面封闭、缺乏可达性与驻足理由；'
        '③ 学院作品缺少日常展示载体。',
        '服务对象：教学楼师生、展览观众、轮椅使用者与校园漫步者。',
        '设计目标：重塑消极死角——将最外一级台阶交给水（曲水明渠），池内做循环浮展柜（悬臂 %.2f m 更近南侧观展）；'
        '第一/二级台阶恢复为可达观赏区。' % p.arm_length_m,
        '数据口径：人流表为模拟值；*午间抓拍组图内仅见 1 位长者在平台活动（无正脸照未入展板）；'
        '设计标高按整合书取 0.00 / -0.50 / -1.00，水面 %.2f，池底 %.2f。'
        % (p.pool_water_z, p.pool_bottom_z)])
    bd.text(bx + 4, tb + 3.5, txt, size=8.85, w=w5 - 10)
    y += h1 + GUT

    # ---- R2: B1-03 账本 + B1-04 声景分析
    h2 = 150
    bd.module(cx(0), y, w5, h2, 'B1-03', '严格互斥八分区面积账本', AMBER)
    bd.image('v2_ledger_and_kinematics.png', cx(0) + 2, y + 10.5, 166, h2 - 13, crop=(0.0, 0.0, 0.5, 1.0))
    kv = NL.join(['总面积', '%.2f m²' % led['gross_site_area_m2'], '八区合计', '%.2f m²' % led['sum_of_8_zones_m2'],
                  '误差 %.6f' % led['ledger_error_m2'], '观赏面积', '%.2f m²' % led['total_viewing_area_m2'],
                  '净站立 %.2f m²' % led['net_walkable_viewing_m2'], '≈ %d 人' % led['net_standing_capacity_05'],
                  '必要通行 檐廊', '%.2f m²' % led['colonnade_circulation_m2']])
    bd.table(cx(0) + 172, y + 14, [24, 28], ['项目', '数值'], [['总面积', '%.2f m²' % led['gross_site_area_m2']], ['八区合计', '%.2f m²' % led['sum_of_8_zones_m2']], ['误差', '%.6f' % led['ledger_error_m2']], ['观赏面积', '%.2f m²' % led['total_viewing_area_m2']], ['净站立', '%.2f m²' % led['net_walkable_viewing_m2']], ['站立容量', '%d 人' % led['net_standing_capacity_05']], ['檐廊通行', '%.2f m²' % led['colonnade_circulation_m2']]], rh=7.2, size=8.4)
    sub = [('一级观赏（站）', led.get('tier1_view_m2')), ('二级观赏（站）', led.get('tier2_view_m2')),
           ('三级台阶总面积', led.get('tier3_total_m2')), ('其中明渠水面', led.get('channel_water_area_m2')),
           ('其中石矶', led.get('stone_area_m2')), ('其中干边', led.get('tier3_dry_edge_m2'))]
    sub = [[k, '%.2f m²' % v] for k, v in sub if v is not None]
    if sub:
        bd.table(cx(0) + 172, y + 14 + 7.2 * 8 + 6, [24, 28], ['台阶分项', '面积'], sub, rh=7.2, size=8.4)
    mod_img(bd, cx(5), y, w7, h2, 'B1-04', '声景分析    |    双麦克风调节三档流量，近场掩蔽', 'v2_noise_control.png',
            WATER, '运行模拟 · 待实测')
    y += h2 + GUT

    # ---- R3: B1-05 方案比较
    h3 = 122
    bd.module(cx(0), y, FULL, h3, 'B1-05', '方案生成与比较：四方案“比较—修改”矩阵', RED, '数据驱动')
    bd.image('v2_masterplan_and_sections.png', cx(0) + 2, y + 10.5, 146, h3 - 12, crop=(0.52, 0.5, 1.0, 1.0))
    head = ['方案', '核心变量', '渠流速', '柜停留', '站立人数', '错距/盒净空', '可下潜', '评分']
    colw = [22, 136, 36, 36, 42, 56, 36, 38]
    tx = cx(0) + 152
    desc = {'V2-A': 'b=2.0, v=0.04, 东桥+0.40, 槽0.65', 'V2-B': '窄渠 b=0.8 + 干踏边',
            'V2-C': '柜速 v=0.10（≈水速）', 'V2-0': '桥压跌水、零深槽（改前）'}
    trows = []
    hl = 0
    for i, (nm, pp, rr) in enumerate(rows):
        k = nm.split()[0]
        if k == 'V2-A':
            hl = i
        trows.append([k, desc.get(k, ''), '%.2f' % rr['hydraulics']['v_channel_mps'],
                      '%.0f s' % rr['kinematics']['reading_dwell_sec'], '%d' % rr['ledger']['standing_capacity_normal_05'],
                      '%.1f / %.2f' % (rr['elements']['bridge_emergence_clearance_m'], rr['elements']['bridge_soffit_clearance_m']),
                      '是' if rr['kinematics']['submergence_feasible'] else '否', '%.2f' % rr['composite_score']])
    tb = bd.table(tx, y + 13, colw, head, trows, rh=9.5, size=10, hl=hl)
    why = NL.join([
        '取舍依据：',
        '· V2-B 窄渠站立人数多（+%d 人），但渠流速 %.2f m/s 偏急，“把一级台阶交给水”的概念被削弱；'
        % (rows[1][2]['ledger']['standing_capacity_normal_05'] - led['standing_capacity_normal_05'],
           rows[1][2]['hydraulics']['v_channel_mps']),
        '· V2-C 柜速接近水速，单柜阅读停留只剩 %.0f s，看不完；' % rows[2][2]['kinematics']['reading_dwell_sec'],
        '· V2-0 改前方案石桥压在跌水上、池底没有轨槽，展柜沉不下去 —— 两处冲突在 V2-A 中修正：桥东移南移并抬到 +0.40'
        '（错距 %.1f m、规格盒净空 %.2f m），北墙加 %.2f m 轨槽。'
        % (el['bridge_emergence_clearance_m'], el['bridge_soffit_clearance_m'], p.pool_trench_depth_m),
        '选 V2-A。浅拱主模型净空见 B2-10。'])
    bd.text(tx, tb + 4, why, size=10.4, w=FULL - 152 - 10)
    y += h3 + GUT

    # ---- R4: B1-06 参数化流程（占满剩余高度）
    h4 = BOTTOM - y
    stage = 'R10 原生求解' if gh and gh.get('r10_sweep') and gh.get('success') else '原版 GH 存档，R10 待重建'
    bd.module(cx(0), y, FULL, h4, 'B1-06', '参数化生成与通行    |    原生电池组、扫掠与指标', WATER, stage)
    lw = span(7)
    ix, iy = cx(0) + 2, y + 11
    _oa = load_img('gh_captures/gh_canvas_full.png', auto=True)
    ov_h = (lw - 4) * _oa.shape[0] / float(_oa.shape[1])
    bd.image('gh_captures/gh_canvas_full.png', ix, iy, lw - 4, ov_h, auto=True)
    flow = ('R10 滑杆（环境噪声、齿板、曲岸）→ L1 Series/Ruled/Area 账本 → L2 PolyLine/Boundary 曲水与三堰 → '
            'L3 Rectangle(R)/Seam/Evaluate Length 轨道展柜 → L4 Center/Domain Box 桥·台·梯 + L4b Python 电池（亭簇深化）→ '
            'L5 Python 电池（水力/声景/运动/账本）→ L6 Brep|Plane 剖切、Graph Mapper 水舌')
    bd.text(ix + 1, iy + ov_h + 1.5, flow, size=8.2, color=MUTED, w=lw - 6)
    ty0 = iy + ov_h + 11
    g = 'gh_captures/'
    hh = tile_row(bd, ix, ty0, lw - 4, [
        ('L0 滑杆（端口名）+ 0b 场地基准', [g + 'group_0_params.png', g + 'group_0b_base.png']),
        ('L1 台阶基底 Series→Ruled→Area', [g + 'group_1_L1_step.png']),
        ('L2 曲水 PolyLine→Ruled', [g + 'group_2_L2_water.png'])])
    hh2 = tile_row(bd, ix, ty0 + hh + 2, lw - 4, [
        ('L3 轨道展柜 · Evaluate Length', [g + 'group_3_L3_rail.png']),
        ('L4 桥/阅读台/亭/梯', [g + 'group_4_L4_elements.png']),
        ('L5 指标/校验（Python 电池，另有 L4b 亭簇电池）', [g + 'group_5_L5_metrics.png']),
        ('L6 剖切 · 输出端口', [g + 'group_6_L6_section.png', g + 'group_7_out_ports.png'])])
    print('B1-06 tiles end %.1f / limit %.1f' % (ty0 + hh + 2 + hh2, y + h4))
    rx = cx(0) + lw + 6
    rw = FULL - lw - 8
    bd.image('v2_gh_parametric_flow.png', rx, iy, rw, 80, crop=(0.0, 0.41, 1.0, 0.985))
    sr = sweep_rows(gh)
    sy = iy + 84
    if sr:
        bd.text(rx, sy, '三组参数扫掠（数据取自 gh_build_report.json）', size=8.6, weight='bold', color=INK)
        sy = bd.table(rx, sy + 6, [50, 36, 56, 34, 48], ['参数', '扫掠', '评分 首→末', '最高分', '校验'],
                      [list(x) for x in sr], rh=7.0, size=8.2)
    if gh:
        rt = gh['roundtrip_gh']
        passed = sum(bool(row["ok"]) for row in gh['compare_with_core'])
        note = ('%s    %d 个对象 / %d 条连线，含 Python 电池 %d 个。与同版 core 比对通过 %d / %d 项。'
                % (stage, rt['object_count'], rt['wire_count'], rt['python_components'], passed, len(gh['compare_with_core'])))
        sy = bd.text(rx, sy + 4, note, size=8.2, color=GREEN, w=rw - 2)
    pick = ('R10 设计值    渠宽 b=%.1f m（流速 %.2f m/s、站立 %d 人）；展柜速度 v=%.2f m/s（停留 %.0f s、评分最高）；'
            '桥位 y=%.1f m（桥北缘越过跌水区南界即触发冲突）。' % (p.channel_width_b, hyd['v_channel_mps'],
                                                       led['standing_capacity_normal_05'], p.showcase_speed_mps,
                                                       kin['reading_dwell_sec'], p.bridge_center_y))
    sy = bd.text(rx, sy + 2, pick, size=8.6, color=MUTED, w=rw - 2)
    height = y + h4 - sy - 14
    if height > 25:
        bd.image('v2_circulation_and_widths.png', rx, sy + 3, rw, height, crop=(0., 0., 1., .82))
        bd.text(rx, y + h4 - 8, '到达与通行    激活后课间停留 %d 人，平峰 %d 人（模拟假设，午间实拍几乎无人）。' %
                (dp['peak_simultaneous_dwell'], dp['offpeak_simultaneous_dwell']), size=8.2, color=MUTED)
    bd.footer('单一真源 SiteParameters → E0..E3 台阶边线派生曲水、三堰、轨道、展板、亭簇与桥位  →  详见 A1-02 空间方案与效果校核')
    bd.save(pdf, png)


CHECK_H = 80.0  # B2-10 效果校核 + B2-12 附录行高 (mm)


def conflict_metrics():
    """读取 conflict_analysis.py 生成的矛盾分析结果；缺文件时返回 None（附录只放图）。"""
    path = os.path.join(HERE, 'conflict_metrics.json')
    if not os.path.exists(path):
        return None
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


def board_two(rows, rec, gh, pdf, png):
    name, p, r = rec
    led, hyd, kin, el, dp = r['ledger'], r['hydraulics'], r['kinematics'], r['elements'], r['dual_period']
    bd = Board()
    bd.header('空间 · 建构 · 场景', 'A1-02 主要平面 · 轴测分解 · 关键剖面 · 构造节点 · 使用场景与效果校核',
              [('%.2f/%.2f/%.2f' % (0.0, -p.total_drop_m / 3.0, -2.0 * p.total_drop_m / 3.0), '三级踏面'), ('%.2f / %.2f' % (p.pool_water_z, p.pool_bottom_z), '水面/池底'),
               ('%.1f mm' % hyd['weir_nappe_head_mm'], '额定堰上水头'), ('%.2f kW' % hyd['pump_power_kw'], '简算轴功率'),
               ('%d 级' % el['west_stair_risers'], '西侧楼梯')])
    y = TOP
    cad = 'cad/'

    # ---- R1: 总平面 + 轴测
    h = 205
    mod_img(bd, cx(0), y, span(8), h, 'B2-01', 'V2-A 总平面图（尺寸 · 标高 · 功能）', cad + 'V2_01_总平面_1to100.png',
            scale='1:100（原图）', auto=True)
    ax0 = cx(8)
    aw = span(4)
    bd.module(ax0, y, aw, h, 'B2-02', '轴测分解与 V4 一级台阶视线', AMBER, '东南 30°')
    bd.image('v2_axonometric_exploded.png', ax0 + 2, y + 10.5, aw - 4, 118, crop=(0.06, 0.025, 1.0, 0.99))
    bd.ov.add_patch(Rectangle((ax0 + 2, y + 10.5), aw * 0.62, 7.5, fc='white', ec='none'))
    from draw_v4_sightlines import PROJECTION, RENDER
    ready_v4 = os.path.isfile(os.path.join(HERE, RENDER))
    with open(os.path.join(HERE, '_out/r8_metrics_v6.json'), encoding='utf-8') as src:
        views = json.load(src)
    samples = views['v4']['samples']
    sheets = [samples['sheet_3dm_%d' % i] for i in (1, 2, 3)]
    leg = NL.join([
        'L1  观赏 %.1f m²，站立 %d 人' % (led['total_viewing_area_m2'], led['standing_capacity_normal_05']),
        'L2  可见水线 %.1f%%，堰上水头 %.1f mm' % (hyd['visible_ratio_pct'], hyd['weir_nappe_head_mm']),
        'L3  %d 只环流浮展柜，周期 %.1f min' % (kin['showcase_count'], kin['cycle_time_min']),
        'L4  石桥、阅读台、亭、楼梯与升降平台',
        '',
        '额定 216 m³/h，主泵轴功率约 2.13 kW。',
        '三档见 B1-04。明渠 35.93 m，约 153 s。',
        '东臂收直 4.95 m，三堰各净宽 2.00 m。',
        '均匀性与碎水增声待样板试验。'])
    bd.text(ax0 + 4, y + 134, leg, size=9.4, color=MUTED, w=aw - 101)
    vx = ax0 + aw - 96
    bd.image(RENDER if ready_v4 else PROJECTION, vx, y+131, 92, 51.75)
    bd.text(vx, y+185, 'V4  一级看三跌  ·  眼高 1.60 m' + ('' if ready_v4 else '  ·  实体投影'),
            size=9.1, color=INK, weight='bold')
    bd.text(vx, y+191, 'R13 渲染每道 %d 点可见 %s；R14 悬臂加长后待重渲。' % (
        sheets[0]['total'], '/'.join(str(t['visible']) for t in sheets)), size=7.8, color=MUTED, w=92)
    bd.text(vx, y+196, '左前为浮觞出水点，右侧为东桥。', size=8.7, color=MUTED)
    y += h + GUT

    # ---- R2: 三个剖面
    h = 112
    secs = [('B2-03', '剖面 A-A    浮柜与曲岸', cad + 'V2_02_剖面AA_1to50.png'),
            ('B2-04', '剖面 B-B 三道跌水', cad + 'V2_03_剖面BB_1to50.png'),
            ('B2-05', '剖面 C-C 东入口石桥', cad + 'V2_04_剖面CC_1to50.png')]
    asp3 = [img_aspect(s[2]) for s in secs]
    ih = (FULL - 2 * GUT - 12) / sum(asp3)
    h = ih + 12
    xx = cx(0)
    for (code_, ttl_, pth_), a_ in zip(secs, asp3):
        mod_img(bd, xx, y, ih * a_ + 4, h, code_, ttl_, pth_, RED, '1:50（原图）', auto=True)
        xx += ih * a_ + 4 + GUT
    pass
    pass
    y += h + GUT

    # ---- R3: 构造节点 / 检修 / 设计说明
    _t1 = load_img('v2_scene1_peak_cascade.png', auto=True)
    _t2 = load_img('v2_scene2_offpeak_reading.png', auto=True)
    _hs = (FULL - GUT - 8) / (_t1.shape[1] / float(_t1.shape[0]) + _t2.shape[1] / float(_t2.shape[0])) + 12
    h = BOTTOM - y - GUT - _hs - GUT - CHECK_H
    mod_img(bd, cx(0), y, span(4), h, 'B2-06', '关键构造节点', 'v2_tectonic_nodes_1to20.png', VIOLET, '缩印 · 另附 PDF', auto=True)
    mod_img(bd, cx(4), y, span(5), h, 'B2-07', '检修与水质维护 · 井框 1.36 m 方，净口 1.30 m 方', 'v2_maintenance_and_water_quality.png', VIOLET, '示意', auto=True)
    nx, nw = cx(9), span(3)
    bd.module(nx, y, nw, h, 'B2-11', '设计说明', GREEN)
    cm = conflict_metrics()
    arm_m = p.arm_length_m
    case_kg = cm['c4']['case_kg'] if cm else 65.3
    moment_knm = cm['c4']['large_kNm'] if cm else 1.63
    notes = NL.join([
        '渠内曲岸',
        '七处圆头矶交替伸出 0.82 m，渠底嵌深色石带。净宽至少 1.18 m，额定流速 0.20–0.34 m/s。渠首抬高 20.7 mm，返边余 29.3 mm。',
        '',
        '四种展品（R14 悬臂 %.2f m）' % arm_m,
        'S  双面微缩图纸，5 柜，长 0.60 m',
        'M  单体建筑模型，10 柜，长 0.80 m',
        'L  群体或场地模型，4 柜，长 1.04 m',
        '轨道柜同深 0.44 m，等中心距 2.463 m。最大柜约 %.0f kg，悬臂弯矩 %.2f kN·m（待结构复核）。' % (case_kg, moment_knm),
        '',
        'R10b 石栏    老师建议全长防护，品丞 12 月 14 日定案',
        '两侧全长 1.10 m，净缝 < 86 mm，底封实。三项高度数值满足，用地归类和防攀构造待报审核定。',
        '桥中七组目标可见率（站 / 坐 / 儿童）%s%%。' %
        ' / '.join('%.1f' % (100*views['bridge_view_summary']['main_arch_full_1.10'][k])
                   for k in ('stand', 'seat', 'child'))])
    ny = bd.text(nx + 3, y + 13, notes, size=9.25, w=nw - 8)
    for i, (path, cap, prev) in enumerate((
        ('_out/r10_view1_zun.png', '主池中段 · 一级看浮柜', '_out/r8_view3_tier1_stone_bridge_v6.png'),
        ('_out/r10_view2_curved.png', '七矶 · 西望东' + ('' if ready_v4 else ' · 旧图'), '_out/_r8_cmp_lectern_front_stone.png'),
    )):
        ready = os.path.isfile(os.path.join(HERE, path))
        x = nx + 3 + i*nw/2
        height = y+h-ny-10
        bd.image(path if ready else prev, x, ny+1, nw/2-6, height)
        bd.text(x, y+h-7, cap if ready else ('一级看桥' if i == 0 else '阅读台') + ' · 旧渲染占位',
                size=8.0, color=MUTED)
    y += h + GUT

    # ---- R4: 两个使用场景
    _s1 = load_img('v2_scene1_peak_cascade.png', auto=True)
    _s2 = load_img('v2_scene2_offpeak_reading.png', auto=True)
    a1, a2 = _s1.shape[1] / float(_s1.shape[0]), _s2.shape[1] / float(_s2.shape[0])
    ih = (FULL - GUT - 8) / (a1 + a2)
    h = ih + 12
    w1, w2 = ih * a1 + 4, ih * a2 + 4
    mod_img(bd, cx(0), y, w1, h, 'B2-08', '场景一 · 课间 10 分钟 · 东桥北栏遮挡分析', 'v2_scene1_peak_cascade.png', AMBER, '1:50（原图）',
            auto=True)
    mod_img(bd, cx(0) + w1 + GUT, y, w2, h, 'B2-09', '场景二 · 上课平峰 · 一级台阶看浮觞展柜', 'v2_scene2_offpeak_reading.png', AMBER, '1:50（原图）',
            auto=True)
    y += h + GUT

    # ---- R5: 效果校核（左）+ 附录 B2-12 设计矛盾与推荐选项（右）
    h = BOTTOM - y
    lw_ = span(5)
    bd.module(cx(0), y, lw_, h, 'B2-10', '效果校核', WATER)
    from r9_details import clearance, bridge_report
    widths = bridge_report()["widths"]
    clr = clearance()
    checks = [('面积账本', '误差 %.6f m²' % led['ledger_error_m2'], led['ledger_error_m2'] == 0.0),
              ('桥与展柜错距', '%.1f m ≥ 3.0' % el['bridge_emergence_clearance_m'], el['bridge_emergence_clearance_m'] >= 3.0),
              ('浅拱 50 mm 采样最低', '%.3f m < 0.20，东岸约 0.050 m' % clr['min_clearance_m'], clr['ok']),
              ('望柱间净宽', '%.2f m / 需求 %.4f m' % (widths['between_posts_m'], widths['required_width_m']),
               None),
              ('跌水区平面', '③→④ 无展板', el['cascade_unobstructed']),
              ('L 柜可下潜', '有效水深 %.2f m，余 30 mm' % kin['effective_pool_depth_m'], kin['submergence_feasible']),
              ('西侧楼梯', '%d 级 × %.0f mm，不压水池' % (el['west_stair_risers'], el['west_stair_riser_m'] * 1000.0),
               el['west_stair_compliant']),
              ('南路望池心', '高出竹简阅读台 %.2f m' % el['south_sightline_clearance_m'], el['south_sightline_clear'])]
    cw_ = (lw_ - 8) / 2.0
    for i, (k, v, ok) in enumerate(checks):
        col_, row_ = i % 2, i // 2
        bd.text(cx(0) + 4 + col_ * cw_, y + 13 + row_ * 15, ('[品丞已接受的取舍] ' if ok is None else '[通过] ' if ok else '[未通过] ') + k, size=10.0,
                weight='bold', color=AMBER if ok is None else GREEN if ok else RED)
        bd.text(cx(0) + 4 + col_ * cw_, y + 20 + row_ * 15, v, size=9.0, color=MUTED)
    ax0 = cx(5)
    aw_ = FULL - (ax0 - cx(0))
    bd.module(ax0, y, aw_, h, 'B2-12', '附录 · 设计矛盾与推荐选项（方案参数不变）', RED, 'CONFLICTS_AND_OPTIONS_V2.md')
    cm = conflict_metrics()
    fig_w = 0.43 * aw_
    bd.image('boards/v2_conflict_options.png', ax0 + 2, y + 10.5, fig_w, h - 13)
    if cm:
        c1, c2, c3, c4, c5 = cm['c1'], cm['c2'], cm['c3'], cm['c4'], cm['c5']
        rows_ = [
            ['① 东入口', '边缘带净宽 %.2f m，镜池占 %.2f m²' % (c1['east_edge_width_m'], c1['basin_on_east_edge_m2']),
             '场地外平台 + %d 级 + %.2f m 通道' % (c1['B']['risers'], c1['B']['clear_width_m'])],
            ['② 水量', '%.1f → %.1f m³（漏计轨槽）' % (c2['api_total_m3'], c2['total_m3']),
             '旁路过滤 %d m³/h，%.1f 次/天' % (c2['filter_flow_m3h'], c2['turnover_side_per_d'])],
            ['③ 泵', '全流量过滤 %.1f–%.1f kW 轴功率' % (c3['full_clean_kw'], c3['full_dirty_kw']),
             '主泵 3.0 kW 一用一备 + 过滤 1.1 kW'],
            ['④ 检修', '池沿到柜面 %.2f m，L 柜 %.0f kg' % (c4['edge_to_case_m'], c4['case_kg']),
             '西挑台机械移载，可潜余量 +%.2f m' % c4['check_margin_m']],
            ['⑤ 镜池', '满容 %.2f m³ = 1 h 雨量 %.1f%%' % (c5['basin_full_m3'], c5['storms']['30']['basin_share_pct']),
             '改溢流口；主池调蓄 %.1f m³ + DN200' % c5['pool_storage_total_m3']],
        ]
        tx_ = ax0 + 4 + fig_w
        tw_ = aw_ - fig_w - 6
        ty_ = bd.table(tx_, y + 12, [22, tw_ * 0.47 - 11, tw_ * 0.53 - 11], ['矛盾', '量化', '推荐'], rows_, rh=8.6,
                       size=8.6)
        bd.text(tx_, ty_ + 3, ('现行账本 %.2f m²，误差 0，评分 %.2f。东入口在场地内无解，'
                               '最小让步为 0.90 m 甲板（遮挡跌水 %.2f m²）。') % (cm['ledger_unchanged']['sum'],
                                                                cm['ledger_unchanged']['score'],
                                                                c1['D']['cascade_cover_m2']),
                size=8.6, color=MUTED, w=tw_)
    bd.footer('R16   /   工作日午间实拍已入板 · 人流为模拟假设    ·    7 张构造节点另附 PDF（07 已撤）    ·    用地归类与防攀构造待报审核定，拱脚承推、机械移载与水力待专业复核')
    bd.save(pdf, png)


def main():
    label = sys.argv[1] if len(sys.argv) > 1 else 'final'  # 传 vN 则写入 boards/_iter/
    os.makedirs(OUT_DIR, exist_ok=True)
    os.makedirs(ITER_DIR, exist_ok=True)
    rows, rec, gh = metrics()
    if label == 'final':
        pdf_path = os.path.join(OUT_DIR, '流觞曲水_V2_A1展板x2.pdf')
        p1 = os.path.join(OUT_DIR, 'A1-01_场地与方案生成.png')
        p2 = os.path.join(OUT_DIR, 'A1-02_空间建构与场景.png')
    else:
        pdf_path = os.path.join(ITER_DIR, label + '.pdf')
        p1 = os.path.join(ITER_DIR, label + '_A1-01.png')
        p2 = os.path.join(ITER_DIR, label + '_A1-02.png')
    with PdfPages(pdf_path) as pdf:
        board_one(rows, rec, gh, pdf, p1)
        board_two(rows, rec, gh, pdf, p2)
        info = pdf.infodict()
        info['Title'] = '流觞曲水 V2 A1 展板'
        info['Subject'] = '同济 CAUP 命题二 C 楼南侧下沉广场'
    print('wrote', pdf_path, p1, p2)


if __name__ == '__main__':
    main()
