'''build_report_ppt.py - 汇报 PPT（16:9，21 页主讲 + 5 页节点放大）。
方案评分取自 liushang_core，GH 状态取自 gh_build_report.json，深化尺寸见 R12 模型（R10b 评图 + R11 L 型支架 + R12 主展柜）和八张节点图。
'''

import json
import os
from io import BytesIO

from lxml import etree
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_LINE
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Pt

from liushang_core import DualPeriodEvaluator, build_default_comparison_schemes

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'boards', '流觞曲水_V2_汇报.pptx')
W, H = Emu(12192000), Emu(6858000)

INK = RGBColor(0x0F, 0x17, 0x2A)
MUTED = RGBColor(0x47, 0x55, 0x69)
WATER = RGBColor(0x02, 0x84, 0xC7)
AMBER = RGBColor(0xD9, 0x77, 0x06)
RED = RGBColor(0xDC, 0x26, 0x26)
WHITE = RGBColor(255, 255, 255)
LIGHT = RGBColor(0xF1, 0xF5, 0xF9)
LINE = RGBColor(0xCB, 0xD5, 0xE1)
WATER_T = RGBColor(0xE0, 0xF2, 0xFE)
SKY = RGBColor(0x7D, 0xD3, 0xFC)
FONT = 'Microsoft YaHei'

L, T, FW = 400000, 950000, 11392000


def _font(run, size, color, bold):
    f = run.font
    f.size = Pt(size)
    f.bold = bold
    f.color.rgb = color
    f.name = FONT
    rpr = run._r.get_or_add_rPr()
    latin = rpr.find(qn('a:latin'))
    ea = etree.SubElement(rpr, qn('a:ea'))
    ea.set('typeface', FONT)
    if latin is not None:
        latin.addnext(ea)


def _rich(slide, x, y, w, h, paras, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP):
    '''paras: [(runs, space_after_pt)]，runs: [(text, size, color, bold)]'''
    box = slide.shapes.add_textbox(x, y, w, h)
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    for i, (runs, after) in enumerate(paras):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.alignment = align
        para.space_after = Pt(after)
        for text, size, color, bold in runs:
            r = para.add_run()
            r.text = text
            _font(r, size, color, bold)
    return box


def _text(slide, x, y, w, h, lines, size=20, color=INK, bold=False, align=PP_ALIGN.LEFT,
          anchor=MSO_ANCHOR.TOP, after=6):
    if isinstance(lines, str):
        lines = [lines]
    return _rich(slide, x, y, w, h, [([(t, size, color, bold)], after) for t in lines], align, anchor)


def _bullets(slide, x, y, w, h, items, size=20, gap=10, mark=AMBER):
    box = slide.shapes.add_textbox(x, y, w, h)
    tf = box.text_frame
    tf.word_wrap = True
    for i, it in enumerate(items):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.space_after = Pt(gap)
        head, body = it if isinstance(it, tuple) else (None, it)
        r = para.add_run()
        r.text = '■ '
        _font(r, size - 6, mark, True)
        if head:
            r = para.add_run()
            r.text = head + '  '
            _font(r, size, WATER, True)
        r = para.add_run()
        r.text = body
        _font(r, size, INK, False)
    return box


def _rect(slide, x, y, w, h, fill=None, line=None, lw=1.5, dash=False):
    s = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, x, y, w, h)
    s.shadow.inherit = False
    if fill is None:
        s.fill.background()
    else:
        s.fill.solid()
        s.fill.fore_color.rgb = fill
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line
        s.line.width = Pt(lw)
        if dash:
            s.line.dash_style = MSO_LINE.DASH
    return s


def _card(slide, x, y, w, h, color, fill=LIGHT):
    _rect(slide, x, y, w, h, fill)
    _rect(slide, x, y, 70000, h, color)


def _stat(slide, x, y, w, h, big, label, color=WATER, big_size=32):
    _card(slide, x, y, w, h, color)
    _rich(slide, x + 170000, y + 30000, w - 230000, h - 60000,
          [([(big, big_size, color, True)], 2), ([(label, 18, INK, False)], 0)], anchor=MSO_ANCHOR.MIDDLE)


def _image(slide, rel, x, y, w=None, h=None, crop=None, border=True, mat=0):
    path = os.path.join(HERE, rel)
    if not os.path.exists(path):
        _text(slide, x, y, w or 4000000, h or 800000, '缺图：' + rel, 18, RED)
        return None
    im = Image.open(path).convert('RGB')
    if crop:
        iw0, ih0 = im.size
        im = im.crop((int(crop[0] * iw0), int(crop[1] * ih0), int(crop[2] * iw0), int(crop[3] * ih0)))
    if max(im.size) > 2600:
        k = 2600.0 / max(im.size)
        im = im.resize((int(im.width * k), int(im.height * k)), Image.LANCZOS)
    tmp = BytesIO()
    im.save(tmp, format="PNG")
    tmp.seek(0)
    iw, ih = im.size
    if w is None:
        w = int(h * iw / ih)
    if h is None:
        h = int(w * ih / iw)
    scale = min(w / iw, h / ih)
    pw, ph = int(iw * scale), int(ih * scale)
    px, py = x + (w - pw) // 2, y + (h - ph) // 2
    if mat:
        _rect(slide, px - mat, py - mat, pw + 2 * mat, ph + 2 * mat, WHITE)
    pic = slide.shapes.add_picture(tmp, px, py, pw, ph)
    if border:
        pic.line.color.rgb = LINE
        pic.line.width = Pt(0.75)
    return pic


def _row(slide, items, x, y, h, gap=200000):
    for rel, crop in items:
        pic = _image(slide, rel, x, y, h=h, crop=crop)
        if pic is not None:
            x = pic.left + pic.width + gap


def _table(slide, x, y, col_w, rows, size=18, row_h=600000, hl_row=None):
    nr, nc = len(rows), len(rows[0])
    gs = slide.shapes.add_table(nr, nc, x, y, sum(col_w), row_h * nr)
    tbl = gs.table
    for j, cw in enumerate(col_w):
        tbl.columns[j].width = Emu(cw)
    for i, row in enumerate(rows):
        tbl.rows[i].height = Emu(row_h)
        for j, val in enumerate(row):
            color = INK
            if isinstance(val, tuple):
                val, color = val
            c = tbl.cell(i, j)
            c.vertical_anchor = MSO_ANCHOR.MIDDLE
            c.fill.solid()
            c.fill.fore_color.rgb = INK if i == 0 else (WATER_T if i == hl_row else (WHITE if i % 2 else LIGHT))
            para = c.text_frame.paragraphs[0]
            para.alignment = PP_ALIGN.LEFT if j == 0 else PP_ALIGN.CENTER
            r = para.add_run()
            r.text = str(val)
            _font(r, size, WHITE if i == 0 else color, i == 0 or i == hl_row)
    return tbl


class Deck:
    def __init__(self):
        self.prs = Presentation()
        self.prs.slide_width, self.prs.slide_height = W, H
        self.blank = self.prs.slide_layouts[6]

    def cover(self):
        s = self.prs.slides.add_slide(self.blank)
        _rect(s, 0, 0, W, H, INK)
        return s

    def slide(self, title, chapter):
        s = self.prs.slides.add_slide(self.blank)
        _rect(s, 0, 0, W, 720000, INK)
        _rect(s, 0, 720000, W, 36000, AMBER)
        _text(s, L, 100000, 8700000, 540000, title, 28, WHITE, True, anchor=MSO_ANCHOR.MIDDLE, after=0)
        _text(s, 8900000, 190000, 2900000, 360000, chapter, 16, SKY, align=PP_ALIGN.RIGHT, after=0)
        return s

    def notes(self, s, text):
        s.notes_slide.notes_text_frame.text = text

    def save(self):
        total = len(self.prs.slides)
        for i, s in enumerate(self.prs.slides, 1):
            if i == 1:
                continue
            _text(s, L, 6480000, 6000000, 300000, '流觞曲水 · V2-A', 12, MUTED, after=0)
            _text(s, 10300000, 6480000, 1500000, 300000, '%d / %d' % (i, total), 12, MUTED,
                  align=PP_ALIGN.RIGHT, after=0)
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        self.prs.save(OUT)
        return total


def main():
    rows = [(n, p, DualPeriodEvaluator(p).evaluate_all(n)) for n, p in build_default_comparison_schemes()]
    byk = {n.split()[0]: (n, p, r) for n, p, r in rows}
    name, p, r = next(x for x in rows if x[0].startswith('V2-A'))
    led, hyd, kin, el, dp = r['ledger'], r['hydraulics'], r['kinematics'], r['elements'], r['dual_period']
    gh = json.load(open(os.path.join(HERE, 'gh_build_report.json'), encoding='utf-8'))
    rt, sw = gh['roundtrip_gh'], gh['sweeps']
    cmp_ok = all(x['ok'] for x in gh['compare_with_core'])
    stage = 'R10 求解' if gh.get('success') and gh.get('r10_sweep') else '原版存档，R10 待重建'
    with open(os.path.join(HERE, 'r10_checks.json'), encoding='utf-8') as src:
        survey = json.load(src)
    from draw_v4_sightlines import PROJECTION, RENDER
    ready_v4 = os.path.isfile(os.path.join(HERE, RENDER))
    with open(os.path.join(HERE, '_out/r8_metrics_v6.json'), encoding='utf-8') as src:
        measured = json.load(src)
    bridge_view = measured['bridge_view_summary']['main_arch_full_1.10']

    tier = p.total_drop_m / 3.0
    trench_z = p.pool_bottom_z - p.pool_trench_depth_m
    weirs = [p.site_length_x - p.east_margin - k * p.step_width_east for k in (1, 2, 3)]
    weir_txt = ' / '.join('%.1f' % x for x in weirs)
    stair_n, stair_mm = el['west_stair_risers'], el['west_stair_riser_m'] * 1000.0
    ground_z = p.pool_bottom_z + p.total_drop_m  # 第三级踏面 = 东边缘带标高

    cw, ss, by = sw['ChannelWidth'], sw['ShowcaseSpeed'], sw['BridgeCenterY']
    best = max(ss, key=lambda e: e['l5']['Score'])
    fast = ss[-1]
    by_ok = [e for e in by if e['l5']['AllChecksOK']]
    by_bad = [e for e in by if not e['l5']['AllChecksOK']]
    last_ok, first_bad = by_ok[-1], by_bad[0]

    from r9_details import clearance, bridge_report
    clr = clearance()
    post_gap = bridge_report()["widths"]["between_posts_m"]
    checks = [
        ('面积账本误差 (m²)', '%.6f' % led['ledger_error_m2'], led['ledger_error_m2'] == 0.0),
        ('桥—柜浮出端错距', '%.1f m' % el['bridge_emergence_clearance_m'], el['bridge_conflict_free']),
        ('浅拱 50 mm 采样', '%.3f m' % clr['min_clearance_m'], clr['ok']),
        ('跌水区平面', '无占用', el['cascade_unobstructed']),
        ('展柜下潜水深', '%.2f m' % kin['effective_pool_depth_m'], kin['submergence_feasible']),
        ('西侧直跑楼梯', '%d 级 × %.0f mm · 不压水' % (stair_n, stair_mm), el['west_stair_compliant']),
        ('南侧望池心越过竹简阅读台', '+%.2f m' % el['south_sightline_clearance_m'], el['south_sightline_clear']),
    ]
    checks.append(('望柱间净宽', '%.2f m' % post_gap, None))

    d = Deck()

    # 1 封面 --------------------------------------------------------------
    s = d.cover()
    _rect(s, L, 1700000, 900000, 50000, AMBER)
    _text(s, L, 1850000, 5000000, 1000000, '流觞曲水', 60, WHITE, True)
    _text(s, L, 3050000, 4900000, 1400000, ['同济 CAUP · 大二设计课', 'C 楼南侧下沉广场 · 命题二', 'V2   /   R12 主展柜与收口'], 20, LINE)
    _text(s, L, 4600000, 4900000, 1200000, ['把最外一级台阶交给水，', '让展品像「觞」一样流走又回来。'], 22, SKY, True)
    _image(s, 'v2_axonometric_exploded.png', 5500000, 900000, 6300000, 4900000,
           crop=(0.21, 0.14, 0.98, 0.83), border=False, mat=90000)
    d.notes(s, '各位老师好，我们的方案叫「流觞曲水」。场地是 C 楼南侧的下沉广场，我们把最外一级台阶整级改成曲水明渠，'
               '水池里贴着北墙放一圈竖向循环的展柜。接下来大约九分钟，按概念、场地、空间、比较、生成、图纸、构造和校核的顺序汇报。')

    s = d.slide('评图反馈与修改', 'R10b    /    12 月 14 日')
    revisions = [
        ['老师的意见', '改前', '修改后'],
        ['展品尺度', '19 个同尺寸展柜', '19 个 S / M / L 轨道柜，另设 1 座柱跨主展柜'],
        ['曲水形态', 'L 形直渠', '七矶交错，收窄至 1.18 m，渠底嵌深色曲带'],
        ['跌水闪烁', '台面与水面共面', '台地挖空，补池底板，水体退至衬板内侧'],
        ['石桥防护', '水面段栏高 0.65 m', '两侧全长 1.10 m，密排短柱，封闭栏底'],
        ['噪声响应', '额定 216 m³/h 恒流', '双麦克风控制三档流量，高档仍不足再翻齿'],
    ]
    _table(s, L, T, [1850000, 3150000, FW-5000000], revisions, size=17, row_h=760000, hl_row=4)
    _text(s, L, 5760000, FW, 580000, '老师建议全长防护。品丞 12 月 14 日确认栏高 1.10 m，V4 移至一级台阶。', 18,
          WATER, True, PP_ALIGN.CENTER, after=0)
    d.notes(s, '这一轮保留池渠边界、桥位与台阶。在原渠里增加交错的石矶。展品按体量分四类，主展品固定在一级台阶前。'
               'R12 品丞审图后把三足樽改成玄武岩台基上的暗框超白主展柜，台基正好一个柱跨。'
               '两处跌水池改为板下承水，桥栏加密。水泵按噪声分档，设备与水力仍按额定流量校核。')

    # 2 概念
    s = d.slide('概念：把最外一级台阶交给水', '概念')
    cwid = 5000000
    _card(s, L, T, cwid, 2200000, WATER)
    _rich(s, L + 170000, T + 30000, cwid - 230000, 2140000, [
        ([('曲水', 24, WATER, True), ('   重力 + 水泵', 18, MUTED, False)], 2),
        ([('%.0f%%' % hyd['visible_ratio_pct'], 40, WATER, True), ('  水线可见', 20, INK, False)], 2),
        ([('一圈 %.1f min · 渠速 %.2f m/s' % (hyd['total_cycle_min'], hyd['v_channel_mps']), 20, INK, False)], 0)],
        anchor=MSO_ANCHOR.MIDDLE)
    _card(s, L, T + 2350000, cwid, 2200000, AMBER)
    _rich(s, L + 170000, T + 2380000, cwid - 230000, 2140000, [
        ([('浮觞', 24, AMBER, True), ('   电机 + XZ 闭环轨道', 18, MUTED, False)], 2),
        ([('%d 柜' % kin['showcase_count'], 40, AMBER, True), ('  水上 %d · 水下 %d' % (
            kin['visible_showcase_count'], kin['submerged_showcase_count']), 20, INK, False)], 2),
        ([('一圈 %.1f min · 柜速 %.2f m/s' % (kin['cycle_time_min'], p.showcase_speed_mps), 20, INK, False)], 0)],
        anchor=MSO_ANCHOR.MIDDLE)
    _image(s, 'v2_masterplan_and_sections.png', 5700000, T, 6090000, 4550000, crop=(0.5, 0.0, 1.0, 0.5))
    _rect(s, L, 5650000, FW, 700000, INK)
    _text(s, L, 5650000, FW, 700000, '柜速 / 浅层池速 = %.3f    |    单柜 3 m 视窗停留 %.0f s' % (
        kin['speed_ratio_vs_pool_water'], kin['reading_dwell_sec']), 22, WHITE, True,
        PP_ALIGN.CENTER, MSO_ANCHOR.MIDDLE, 0)
    d.notes(s, '概念就是水流和展柜分别驱动。水靠重力和水泵走一圈，一圈 %.1f 分钟；展柜靠电机在北墙的 XZ 竖向闭环轨道上走，一圈 %.1f 分钟。'
               '直渠流速 %.2f 米每秒，展柜速度 %.2f 米每秒。相对主池浅层流速的比值为 %.3f。观众在一个视窗前能看单个展柜 %.0f 秒，刚好读完。' % (
                   hyd['total_cycle_min'], kin['cycle_time_min'], hyd['v_channel_mps'], p.showcase_speed_mps,
                   kin['speed_ratio_vs_pool_water'], kin['reading_dwell_sec']))

    # 3 场地 --------------------------------------------------------------
    s = d.slide('场地：C 楼南侧下沉广场', '场地与问题')
    _image(s, 'v2_site_context.png', L, T, 6700000, 4400000, crop=(0.22, 0.28, 0.76, 0.70))
    _text(s, L, 5400000, 6700000, 300000, '场地关系图（底图 ABCD楼.dwg，红框为设计范围）', 18, MUTED, after=0)
    _bullets(s, 7400000, T + 50000, 4400000, 4600000, [
        ('范围', '%.1f × %.1f m = %.2f m²' % (p.site_length_x, p.site_depth_y, led['gross_site_area_m2'])),
        ('北', 'C 楼檐廊，课间人流到达'),
        ('西', '南北直跑楼梯入口（日常）'),
        ('东', '既有台阶 → 石桥（接驳待核）'),
        ('南', '校内道路：视线与噪声源'),
    ], 20, 12)
    d.notes(s, '场地在 C 楼南侧，设计范围 %.1f 乘 %.1f 米，一共 %.2f 平方米，底图用的是 ABCD 楼 dwg。'
               '北面是檐廊，课间人流从这里下来；西入口走南北直跑楼梯，东入口利用既有台阶和石桥；南面是校内道路，既是视线，也是噪声来源。' % (
                   p.site_length_x, p.site_depth_y, led['gross_site_area_m2']))

    # 4 现状与问题 --------------------------------------------------------
    s = d.slide('现状与问题', '场地与问题')
    pw_, gap_ = 3650000, 221000
    labels = ['① 水池现状（石子铺满）', '② 三级台阶（灌木种满）', '③ 檐廊课间人流']
    for i, lab in enumerate(labels):
        x = L + i * (pw_ + gap_)
        _rect(s, x, T, pw_, 2300000, LIGHT, AMBER, 2, True)
        _text(s, x, T, pw_, 2300000, ['待补现场照片', lab], 20, AMBER, True, PP_ALIGN.CENTER, MSO_ANCHOR.MIDDLE, 4)
    probs = [('台阶与水池“失活”', '石子与灌木覆盖，可用空间待核'),
             ('人流无处驻足', '课间停留位置与人数待实测'),
             ('作品缺少展示界面', '学院作品缺少日常展示的公共界面')]
    for i, (h1, b1) in enumerate(probs):
        x = L + i * (pw_ + gap_)
        _card(s, x, 3500000, pw_, 2150000, RED)
        _rich(s, x + 170000, 3530000, pw_ - 230000, 2090000, [
            ([('问题 %d' % (i + 1), 18, RED, True)], 2), ([(h1, 22, INK, True)], 4), ([(b1, 18, MUTED, False)], 0)],
            anchor=MSO_ANCHOR.MIDDLE)
    _text(s, L, 5800000, FW, 450000, '【待补】现场照片 3 张 + 课间 / 平峰两时段人流记录（待实测替换）', 18, RED, True, after=0)
    d.notes(s, '现状是水池铺满石子，三级台阶种满灌木，停留情况仍要到现场核实。我们归纳出三个问题：台阶和水池“失活”，檐廊课间人流无处驻足，学院作品缺少日常展示界面。'
               '这一页的现场照片还没有拿到，先留占位框，后面会补，人流记录也一样。')

    # 5 空间组织：八区账本 ------------------------------------------------
    s = d.slide('空间组织：八区面积账本', '空间组织与容量')
    _image(s, 'v2_ledger_and_kinematics.png', L, T, 6500000, 4300000, crop=(0.0, 0.0, 0.49, 0.86))
    _text(s, L, 5350000, 6500000, 350000, '八区互斥：分区面积之和 = 总面积，没有重复计入', 18, MUTED, after=0)
    sx, sw_, sh_ = 7200000, 4590000, 1500000
    _stat(s, sx, T, sw_, sh_, '%.2f m²' % led['sum_of_8_zones_m2'], '八区合计 · 误差 %.6f' % led['ledger_error_m2'], INK)
    _stat(s, sx, T + 1650000, sw_, sh_, '%.2f m²' % led['total_water_display_area_m2'],
          '水体展陈：水池 %.2f + 明渠 %.2f' % (led['pool_area_m2'], led['channel_water_area_m2']), WATER)
    _stat(s, sx, T + 3300000, sw_, sh_, '%.2f m²' % led['total_viewing_area_m2'], '观赏区：一级 + 二级站立台阶', AMBER)
    d.notes(s, '空间上我们做了一个互斥的八区面积账本，八区加起来正好 %.2f 平方米，误差 %.6f，没有重复计入。'
               '水池展示区加曲水明渠一共 %.2f 平方米，是水体展陈；观赏区 %.2f 平方米；北侧檐廊 %.2f 平方米是通行带。' % (
                   led['sum_of_8_zones_m2'], led['ledger_error_m2'], led['total_water_display_area_m2'],
                   led['total_viewing_area_m2'], led['colonnade_circulation_m2']))

    # 6 容量与通行 --------------------------------------------------------
    s = d.slide('容量与通行', '空间组织与容量')
    _image(s, 'v2_circulation_and_widths.png', L, T, 6900000, 2900000, crop=(0.0, 0.0, 1.0, 0.82))
    _text(s, L, 3950000, 6900000, 350000, '通行净宽', 18, MUTED, True, after=0)
    for i, (big, lab) in enumerate([('%.2f m' % p.colonnade_width, '檐廊'), ('%.2f m' % p.east_margin, '东边缘带'),
                                    ('%.2f m' % post_gap, '石桥望柱间')]):
        _stat(s, L + i * 2350000, 4350000, 2200000, 1450000, big, lab, WATER, 28)
    rx, rw = 7650000, 4140000
    _stat(s, rx, T, rw, 1550000, '%d 人' % led['standing_capacity_normal_05'], '观赏区站立（0.5 m²/人）', AMBER)
    _stat(s, rx, T + 1700000, rw, 1550000, '%d 人' % led['net_standing_capacity_05'], '扣固定设施后净站立', AMBER)
    _stat(s, rx, T + 3400000, rw, 1450000, '%d 级' % stair_n, '西侧南北直跑楼梯', WATER)
    d.notes(s, '容量按每人半个平方米算，观赏区能站 %d 人。扣除楼梯、井道、阅读台、踏步及镜池占用后，净面积 %.2f 平方米，净站立 %d 人。'
               '通行上，檐廊净宽 %.2f 米，东边缘带 %.2f 米，石桥 %.2f 米；西侧是 %d 级直跑楼梯，每级 %.0f 毫米。'
               '西侧设三站升降平台，无坡道。' % (
                   led['standing_capacity_normal_05'], led['net_walkable_viewing_m2'], led['net_standing_capacity_05'],
                   p.colonnade_width, p.east_margin, post_gap, stair_n, stair_mm))

    # 7 方案比较 ----------------------------------------------------------
    s = d.slide('方案比较：四案选一', '方案比较')
    trs = [['方案', '评分', '渠速 m/s', '停留 s', '站立 人', '错距 m', '可下潜']]
    hl = 1
    for i, (n, pp, rr) in enumerate(rows, 1):
        if n.startswith('V2-A'):
            hl = i
        ok = rr['kinematics']['submergence_feasible']
        trs.append([n, '%.2f' % rr['composite_score'], '%.2f' % rr['hydraulics']['v_channel_mps'],
                    '%.0f' % rr['kinematics']['reading_dwell_sec'], '%d' % rr['ledger']['standing_capacity_normal_05'],
                    '%.1f' % rr['elements']['bridge_emergence_clearance_m'], ('是', INK) if ok else ('否', RED)])
    _table(s, L, T, [3200000] + [1365000] * 6, trs, 18, 600000, hl)
    vb, vc, v0 = byk['V2-B'], byk['V2-C'], byk['V2-0']
    _bullets(s, L, 4250000, FW, 1800000, [
        ('V2-B', '窄渠容量 %d 人，但渠速 %.2f m/s，水流不稳' % (
            vb[2]['ledger']['standing_capacity_normal_05'], vb[2]['hydraulics']['v_channel_mps'])),
        ('V2-C', '快漂，单柜停留只有 %.0f s，读不完' % vc[2]['kinematics']['reading_dwell_sec']),
        ('V2-0', '桥与浮出端仅错开 %.1f m，展柜沉不下去' % v0[2]['elements']['bridge_emergence_clearance_m']),
    ], 20, 8)
    _text(s, L, 5750000, FW, 500000, '→ 选 V2-A：评分最高（%.2f），浅拱净空与望柱净宽见第 17 页' % r['composite_score'], 22, AMBER, True, after=0)
    d.notes(s, '我们做了四个方案做“比较—修改”。V2-A 综合评分 %.2f，最高。V2-B 窄渠容量大，但渠速到 %.2f，水流不稳；V2-C 展柜快漂，停留只有 %.0f 秒，读不完；'
               '改前的 V2-0 桥和展柜浮出端只错开 %.1f 米，展柜还沉不下去。所以我们选 V2-A。' % (
                   r['composite_score'], vb[2]['hydraulics']['v_channel_mps'], vc[2]['kinematics']['reading_dwell_sec'],
                   v0[2]['elements']['bridge_emergence_clearance_m']))

    # 8 参数化生成：GH 电池组 --------------------------------------------
    s = d.slide('原生 Grasshopper 电池组', stage)
    montage = 'gh_captures/gh_groups_montage.png'
    if not os.path.exists(os.path.join(HERE, montage)):
        montage = 'gh_captures/gh_canvas_half.png'
    schem = next((f for f in ('gh_captures/v2_gh_chain_schematic.png', 'v2_gh_chain_schematic.png')
                  if os.path.exists(os.path.join(HERE, f))), None)
    if not schem:
        _image(s, montage, L, T, 6700000, 5300000)
    items8 = [
        ('规模', '%d 个对象 · %d 条连线' % (rt['object_count'], rt['wire_count'])),
        ('Python', '%d 个电池：L5 指标与校验 + L4b 亭簇深化几何' % rt['python_components']),
        ('分组', 'L1 账本 · L2 曲水 · L3 轨道 · L4 桥台亭梯'),
        ('核对', '与同版 core 比对 %d 项，%s' % (len(gh['compare_with_core']), '全部一致' if cmp_ok else '存在差异')),
    ]
    if schem:
        _image(s, schem, L, T, 7000000, 5300000)
        _image(s, montage, 7600000, T, 4200000, 2750000)
        _text(s, 7600000, 3750000, 4200000, 350000, '分组画布（L1–L4）', 18, MUTED, after=0)
        _bullets(s, 7600000, 4250000, 4200000, 2100000, [items8[1], items8[3]], 18, 8)
    else:
        _bullets(s, 7300000, T + 50000, 4500000, 4600000, items8, 20, 12)
    d.notes(s, stage + '。本页取自同版求解报告。原生 Grasshopper 电池组一共 %d 个对象、%d 条连线，其中 %d 个 Python 电池：L5 做指标和校验，L4b 生成亭簇的曲面屋盖和构造细部。'
               '拼图按分组展示：八区账本、曲水三堰、XZ 轨道展柜、桥踏步、竹简阅读台、亭与西楼梯升降平台。原生结果和我们的 Python 核算模型比对 %d 项，%s。' % (
                   rt['object_count'], rt['wire_count'], rt['python_components'], len(gh['compare_with_core']),
                   '全部一致' if cmp_ok else '有差异，需要复核'))

    # 9 参数扫掠 ----------------------------------------------------------
    s = d.slide('参数扫掠与形态联动', stage)
    _image(s, 'v2_gh_parametric_flow.png', L, T, FW, 4000000, crop=(0.0, 0.41, 1.0, 0.985))
    chips = [
        (WATER, ['渠宽 %.1f → %.1f m' % (cw[0]['value'], cw[-1]['value']),
                 '渠速 %.2f → %.2f m/s' % (cw[0]['l5']['ChannelVelocity'], cw[-1]['l5']['ChannelVelocity']),
                 '容量 %d → %d 人' % (cw[0]['l5']['ViewingCapacity'], cw[-1]['l5']['ViewingCapacity'])]),
        (AMBER, ['柜速 %.2f m/s 评分最高' % best['value'], '评分 %.2f' % best['l5']['Score'],
                 '快漂 %.2f m/s 降到 %.2f' % (fast['value'], fast['l5']['Score'])]),
        (RED, ['桥心 y = %.1f m 通过' % last_ok['value'], 'y = %.1f m 起压跌水' % first_bad['value'],
               '评分降到 %.2f' % first_bad['l5']['Score']]),
    ]
    cwid9 = 3650000
    for i, (col, lines) in enumerate(chips):
        x = L + i * (cwid9 + 221000)
        _card(s, x, 5050000, cwid9, 1350000, col)
        _text(s, x + 170000, 5060000, cwid9 - 230000, 1330000, lines, 18, INK, False, anchor=MSO_ANCHOR.MIDDLE, after=1)
    d.notes(s, stage + '。本页数字仅对应同版定义。渠宽从 %.1f 放到 %.1f 米，渠速从 %.2f 降到 %.2f，容量从 %d 降到 %d 人。'
               '展柜速度 %.2f 时评分最高，到 %.2f 就降到 %.2f。石桥中心 y 到 %.1f 米还能通过，到 %.1f 米就压住跌水，校验失败。' % (
                   cw[0]['value'], cw[-1]['value'], cw[0]['l5']['ChannelVelocity'], cw[-1]['l5']['ChannelVelocity'],
                   cw[0]['l5']['ViewingCapacity'], cw[-1]['l5']['ViewingCapacity'], best['value'], fast['value'],
                   fast['l5']['Score'], last_ok['value'], first_bad['value']))

    # 10 总平面 -----------------------------------------------------------
    s = d.slide('总平面：曲水一圈，展柜一圈', '图纸')
    _image(s, 'cad/V2_01_总平面_1to100.png', L, T, FW, 4650000, crop=(0.03, 0.03, 0.97, 0.93))
    _text(s, L, 5700000, FW, 600000, '总平面 1:100 · 曲水回路 %.2f m（可见 %.2f m） · 北墙轨道周长 %.2f m' % (
        hyd['total_loop_length_m'], hyd['visible_length_m'], kin['rail_perimeter_m']), 20, INK, True,
        PP_ALIGN.CENTER, after=0)
    d.notes(s, '这是总平面，比例 1 比 100。曲水从西南角出发，走南臂、东臂再折回，三道堰在 x 等于 %s 米；北墙是展柜的循环轨道，西南角是亭簇和泵房。'
               '曲水回路一共 %.2f 米，展柜轨道周长 %.2f 米。' % (weir_txt, hyd['total_loop_length_m'], kin['rail_perimeter_m']))

    s = d.slide('展柜按展品分级，主展柜坐在柱跨中线上', '策展与观看')
    views = [
        ('_out/r10_view1_zun.png', '_out/r8_view3_tier1_stone_bridge_v6.png', '一级看主展柜', '一级看桥'),
        ('_out/r10_view2_curved.png', '_out/_r8_cmp_lectern_front_stone.png', '南臂看曲岸' + ('' if ready_v4 else ' · 远景石栏待换图'), '阅读台前'),
    ]
    for i, (new, old, title, alt) in enumerate(views):
        x = L+i*5780000
        ready = os.path.isfile(os.path.join(HERE, new))
        _image(s, new if ready else old, x, T, 5612000, 2950000)
        _text(s, x, 3970000, 5612000, 380000, title if ready else alt+' · 旧渲染占位，待新机位',
              14, MUTED, align=PP_ALIGN.CENTER, after=0)
    for i, (title, subtitle, detail) in enumerate([
        ('S  ·  5 柜', '双面微缩图纸', '0.60 × 0.44 × 0.26 m'),
        ('M  ·  10 柜', '单体建筑模型', '0.80 × 0.44 × 0.34 m'),
        ('L  ·  4 柜', '群体或场地模型', '1.04 × 0.44 × 0.38 m'),
        ('主展柜  ·  1 座', '当期主展品', '1.80 × 0.60 m，台基一柱跨 2.60 m'),
    ]):
        x = L+i*2870000
        _card(s, x, 4460000, 2750000, 1780000, AMBER if i==3 else WATER)
        _rich(s, x+160000, 4500000, 2540000, 1650000, [
            ([(title, 20, INK, True)], 5), ([(subtitle, 16, INK, False)], 4),
            ([(detail, 14, MUTED, False)], 0)], anchor=MSO_ANCHOR.MIDDLE)
    d.notes(s, '等中心距 2.463 米，阅读仍有 75 秒。转弯段也计入，相邻柜外包盒净距最小 %.3f 米。'
               '最高柜下潜余量 30 毫米。主展柜立在柱跨中线 x 11.70，展品中心离一级观众约 2.30 米，柜顶 -0.66 低于看浮柜的视线，不挡后面的队列。'
               'L 柜约 65 千克，静弯矩比 M 柜增加约 0.34 千牛米，待结构复核。' % survey['track']['adjacent_m'])

    # 11 轴测
    s = d.slide('轴测分解：四层逻辑', '图纸')
    _image(s, 'v2_axonometric_exploded.png', L, T, 7400000, 5000000, crop=(0.21, 0.14, 0.98, 0.83))
    blocks = [
        ('L4 地面要素', '竹简阅读台 %d · 亭 %d · 镜池 %.2f m²' % (el['lectern_count'], el['pavilion_count'], el['ne_basin_area_m2']), RED),
        ('L3 轨道展柜', '%d 柜（水上 %d）· 一圈 %.1f min' % (kin['showcase_count'], kin['visible_showcase_count'],
                                                    kin['cycle_time_min']), AMBER),
        ('L2 曲水回路', '可见 %.0f%% · 一圈 %.1f min' % (hyd['visible_ratio_pct'], hyd['total_cycle_min']), WATER),
        ('L1 台阶基底', '观赏 %.2f m² · 站立 %d 人' % (led['total_viewing_area_m2'], led['standing_capacity_normal_05']), INK),
    ]
    for i, (h1, b1, col) in enumerate(blocks):
        y = T + i * 1260000
        _card(s, 8100000, y, 3690000, 1150000, col)
        _rich(s, 8270000, y + 20000, 3480000, 1110000,
              [([(h1, 20, col, True)], 2), ([(b1, 18, INK, False)], 0)], anchor=MSO_ANCHOR.MIDDLE)
    d.notes(s, '轴测分解图把四层逻辑拆开：最下面是台阶基底，往上是曲水回路、轨道展柜，最上面是地面要素。看这张图可以一眼分清哪些是水、哪些是展柜、哪些是地面要素，后面的平面和剖面都按这四层去读。'
               '可见水线占 %.0f%%，剩下 %.2f 米走地下暗回到泵房；展柜一共 %d 个，水上 %d 个、水下 %d 个。' % (
                   hyd['visible_ratio_pct'], hyd['hidden_length_m'], kin['showcase_count'],
                   kin['visible_showcase_count'], kin['submerged_showcase_count']))

    # 12 剖面 -------------------------------------------------------------
    s = d.slide('关键剖面与轨道立面', '图纸')
    _row(s, [('cad/V2_02_剖面AA_1to50.png', None), ('cad/V2_03_剖面BB_1to50.png', None)], L, T, 2850000)
    _row(s, [('cad/V2_04_剖面CC_1to50.png', None), ('cad/V2_05_北墙轨道展开立面_1to100.png', None)],
         L, T + 3000000, 2100000)
    d.notes(s, '剖面 A-A 切过竹简阅读台的斜侧板和主展中心。从南路望主展，净空约 0.16 米。另按原有望池心判据，阅读台处余 %.2f 米。'
               'B-B 看东西向的三道跌水，C-C 切在石桥处；右下角是北墙轨道展开立面，上轨在水上、下轨在水下。看剖面时请留意标高关系：三级踏面逐级落到水池，北墙轨槽再往下挖一截。' % (
                   el['south_sightline_clearance_m']))

    # 13 材料 -------------------------------------------------------------
    s = d.slide('设计说明：材料与构造', '构造与检修')
    mats = [
        (INK, '福鼎黑青石', '三级阶梯明渠压顶，细荔枝面防滑'),
        (RGBColor(0x94, 0xA3, 0xB8), '316L 不锈钢', '水下 XZ 导轨、L 型支架（臂长 %.2f m，下沉 %.2f m）、溢流堰唇' % (p.arm_length_m, p.bracket_drop_m)),
        (AMBER, '炭化竹木格栅轻亭', '西南 %d 座，覆盖西南角 %.1f%%，遮泵房检修井' % (el['pavilion_count'], el['pavilion_coverage_pct'])),
        (SKY, '透光展柜与主展柜', '轨道柜与主展柜同用暗钢细框 + 超白夹胶玻璃，主展柜坐玄武岩台基，顶玻向南吊运'),
    ]
    cw13, ch13 = 5550000, 2350000
    for i, (col, h1, b1) in enumerate(mats):
        x, y = L + (i % 2) * (cw13 + 292000), T + (i // 2) * (ch13 + 150000)
        _rect(s, x, y, cw13, ch13, LIGHT)
        _rect(s, x, y, 330000, ch13, col)
        _rich(s, x + 500000, y + 30000, cw13 - 560000, ch13 - 60000,
              [([(h1, 24, INK, True)], 6), ([(b1, 18, MUTED, False)], 0)], anchor=MSO_ANCHOR.MIDDLE)
    _text(s, L, 5850000, FW, 450000, '冷灰石材 · 理性金属 · 温润竹木 · 高透玻璃 · 动静双态的水', 20, WATER, True, PP_ALIGN.CENTER, after=0)
    d.notes(s, '材料上我们尽量克制：福鼎黑青石做踏面和压顶，316L 不锈钢做水下导轨、L 型支架和堰唇，炭化竹木格栅做西南的 %d 座轻亭，'
               '展柜用 8 加 1.52 PVB 加 8 的超白夹胶玻璃。其中 M 柜 %.2f 乘 %.2f 乘 %.2f 米，贴着水面飘过去。' % (
                   el['pavilion_count'], p.showcase_width_x, p.showcase_depth_y, p.showcase_height_z))

    # 14 构造节点 ---------------------------------------------------------
    s = d.slide('构造节点    /    八个关键做法', '构造与检修')
    _image(s, 'v2_tectonic_nodes_1to20.png', L, T, 7100000, 5300000)
    nodes = [
        ('01  北墙轨槽', '槽底 %.2f m，水下导轨 + L 型支架' % trench_z),
        ('02  堰口', '堰上水头 %.1f mm，水舌约 27 mm' % hyd['weir_nappe_head_mm']),
        ('03  浅石拱', '11 块拱石，全长 1.10 m 密排短柱'),
        ('04  井框 1360 方 · 距竹面 405 mm', '盖与井净口 1300 方，单侧余 50 mm'),
        ('05  亭 1 竹面', '板宽 137，缝 6，收口 3 mm'),
        ('06  单面竖板', '柱靴、背压条与帽下洗光灯'),
        ('07  主展柜', '玄武岩台基一柱跨，出水 0.10 m 台座'),
        ('08  碎水齿板', '三档仍不足再翻转，驱动可拆检修'),
    ]
    for i, (h1, b1) in enumerate(nodes):
        y = T + i * 678000
        _card(s, 7750000, y, 4040000, 637000, WATER)
        _rich(s, 7920000, y, 3830000, 637000,
              [([(h1, 16, WATER, True)], 1), ([(b1, 14, INK, False)], 0)], anchor=MSO_ANCHOR.MIDDLE)
    d.notes(s, '浅拱拱脚斜座落在 +0.05 压顶，台背承推待复核。桥面及踏步前缘线到寻杖顶竖量 1.10 米，最大净缝约 85.7 毫米，底部封实。高度数值满足 GB 50352、GB 55031 和 GB 55014 对应条文，用地归类和防攀构造待报审核定。'
               '竹板与石面齐平，板缝向下排水。导览板单面，主题板高 1.30 米，站姿可越顶看浮觞，坐姿视线受限。')

    # 15 检修与水质 -------------------------------------------------------
    s = d.slide('检修与水质维护', '构造与检修')
    _image(s, 'v2_maintenance_and_water_quality.png', L, T, 7600000, 5300000)
    maint = [
        ('砂缸整吊 · Ø1.20 m', '需 2.75 m，净高 2.936 m'),
        ('水量', '未含轨槽 %.2f m³ · 行程 %.2f min' % (hyd['system_water_volume_m3'], hyd['total_cycle_min'])),
        ('展柜', 'L 柜机械移载，主展柜顶玻从南侧吊出'),
        ('水质', '清扫矶后回水区与齿缝，轨槽按季清淤'),
    ]
    for i, (h1, b1) in enumerate(maint):
        y = T + i * 1330000
        _card(s, 8250000, y, 3540000, 1230000, AMBER)
        _rich(s, 8420000, y + 20000, 3330000, 1190000,
              [([(h1, 20, AMBER, True)], 2), ([(b1, 18, INK, False)], 0)], anchor=MSO_ANCHOR.MIDDLE)
    d.notes(s, '检修方面，泵房在西南亭簇下面，流量 %.0f 立方米每小时，轴功率 %.2f 千瓦，未含轨槽水量 %.2f 立方米，含轨槽按 67.29 立方米估算；整缸检修先移开井下 2 号泵和回水管段。以盖顶为基准，吊点至少 +2.772 米，亭 3 东圈梁底 +2.958 米。'
               '展柜顶盖做成可开启的检修面，带双道密封；北墙轨槽口盖格栅，每季度清淤一次。' % (
                   hyd['flow_m3h'], hyd['pump_power_kw'], hyd['system_water_volume_m3']))

    # 16 使用场景 ---------------------------------------------------------
    s = d.slide('使用场景 · 课间与平峰（模型假设，待实测替换）', '使用场景')
    _image(s, 'v2_scene1_peak_cascade.png', L, T, 6900000, 2550000, crop=(0.0, 0.0, 1.0, 0.8))
    _rich(s, 7500000, T, 4300000, 2550000, [
        ([('场景一 · 课间高峰', 22, WATER, True)], 4),
        ([('%d 人 / 10 min 经过' % dp['peak_10min_passers'], 20, INK, False)], 2),
        ([('同时驻留 %d 人 · 人均 %.2f m²' % (dp['peak_simultaneous_dwell'], dp['peak_space_per_person_m2']), 20, INK, False)], 2),
        ([('北栏挡住部分跌水视线', 20, INK, False)], 0)], anchor=MSO_ANCHOR.MIDDLE)
    _rich(s, L, 3700000, 5000000, 2550000, [
        ([('场景二 · 平峰慢读', 22, AMBER, True)], 4),
        ([('同时驻留 %d 人' % dp['offpeak_simultaneous_dwell'], 20, INK, False)], 2),
        ([('6 min 可读 %d 件展品' % dp['exhibits_viewed_per_6min_visit'], 20, INK, False)], 2),
        ([('一级台阶看主展与浮觞', 20, INK, False)], 0)], anchor=MSO_ANCHOR.MIDDLE)
    _image(s, 'v2_scene2_offpeak_reading.png', 5500000, 3700000, 6290000, 2550000, crop=(0.0, 0.0, 1.0, 0.82))
    d.notes(s, '两个使用场景。课间十分钟大约 %d 人经过，同时驻留 %d 人，人均 %.2f 平方米，桥中站姿看三池、三堰口和浮觞出水点的等权可见率为 %.1f%%。图中观景者望第二道堰时，视线被北侧短柱挡住。'
               '平峰时同时驻留只有 %d 人，在一级台阶边慢慢读浮觞，六分钟能看 %d 件展品。这些人流是模型假设，后面要用实测替换。' % (
                   dp['peak_10min_passers'], dp['peak_simultaneous_dwell'], dp['peak_space_per_person_m2'],
                   100*bridge_view['stand'], dp['offpeak_simultaneous_dwell'], dp['exhibits_viewed_per_6min_visit']))

    s = d.slide('V4  从一级台阶看三道跌水', '观看与防护    /    R10b')
    v4 = measured['v4']
    sample = v4['samples']
    _image(s, RENDER if ready_v4 else PROJECTION, L, T, 7232000, 4068000, border=False)
    _text(s, L, 5100000, 7232000, 350000,
          ('V4 人视图' if ready_v4 else 'V4 实体投影 · 待替换正式渲染') + '    /    台阶 −1.00 m，站姿眼高 1.60 m，26 mm',
          15, MUTED, after=0)
    rx = 7860000
    _text(s, rx, T, 3932000, 430000, 'V4 可见点数 / 采样点数', 20, WATER, True, after=0)
    table = [['目标', '第一道', '第二道', '第三道']]
    for label, prefix in [('池面', 'basin_'), ('堰口', 'lip_'), ('水舌', 'sheet_3dm_')]:
        counts = [sample[prefix+str(i)] for i in (1, 2, 3)]
        table.append([label] + ['%d/%d' % (c['visible'], c['total']) for c in counts])
    _table(s, rx, 1510000, [810000, 1040000, 1040000, 1040000], table, size=14, row_h=543000, hl_row=3)
    _text(s, rx, 3840000, 3932000, 1220000,
          ['左前的浮觞在 x = %.2f m 处出水。' % v4['crossing_xyz_m'][0],
           '射线保留石栏、堰侧墙与展柜。',
           '采样比例不代表画面面积。'], 15, INK, after=5)
    _card(s, L, 5560000, FW, 780000, WATER)
    _text(s, L+180000, 5600000, FW-300000, 675000, [
        '桥中站姿看三池、三堰口和浮出点，七组等权可见率由 18.6%% 降至 %.1f%%，坐姿和儿童均为 %.1f%%。' %
        (100*bridge_view['stand'], 100*bridge_view['seat']),
        '北侧仍用全长石栏。移到一级台阶后，三道水舌能同时入画。'], 15, INK, anchor=MSO_ANCHOR.MIDDLE, after=0)
    d.notes(s, '原桥上机位保留作同角度栏高对照，北栏遮住三道水舌。新机位由一级台阶朝东北看，'
               '眼点 (21.50, 5.75, 0.60)，目标 (26.00, 9.15, −0.90)。三片水舌各取 27 × 13 个内部节点。'
               '三池与堰口各取五点。另验东转弯中心过水线的实际交点，视线通达。桥中统计不含水舌。')

    s = d.slide('噪声驱动流量，水声主要覆盖跌水近旁', '运行模拟    /    待实测')
    _image(s, 'v2_noise_control.png', L, 820000, FW, 5580000, border=False)
    d.notes(s, '先将两只麦克风的声能相减，以低于背景三分贝到持平为偏好区间。设计标定点在一级台阶，距第二道水舌半落差点 2.22 米。'
               '当背景为 59 dB(A)，二档 173 立方米每小时给出 57.24 dB(A)。南臂阅读台仍差约 14.4 分贝。'
               '三档只有 2.2 分贝调幅，齿板再增 1 分贝是待样板验证的假设。按假设课表，一级听点全天入带 %.2f%%，主泵切换 %d 次。'
               '与全天开三档相比，估算主泵省电约 38%%，不含旁路。堵塞时先清污，不能指望超频补足。'
               % (survey['day']['in_band_pct']['tier1'], survey['day']['switches']))

    # 17 校核
    s = d.slide('效果校核', '校核与待定')
    cw17, ch17, g17 = 2730000, 2200000, 157333
    NOTE = {'展柜下潜水深': '（需 ≥ %.2f m）' % kin['required_submergence_depth_m']}
    for i, (lab, val, ok) in enumerate(checks):
        x, y = L + (i % 4) * (cw17 + g17), T + (i // 4) * (ch17 + 150000)
        col = AMBER if ok is None else WATER if ok else RED
        _rect(s, x, y, cw17, ch17, LIGHT)
        _rect(s, x, y, cw17, 70000, col)
        _rich(s, x + 130000, y + 100000, cw17 - 200000, ch17 - 130000, [
            ([(lab, 18, MUTED, False)], 4), ([(val, 24, INK, True)], 4),
            ([(('已接受取舍' if ok is None else '通过' if ok else '未通过') + NOTE.get(lab, ''), 18, col, True)], 0)], anchor=MSO_ANCHOR.MIDDLE)
    _text(s, L, 5600000, FW, 700000, ['浅拱东岸约 0.050 m，基准 0.20 m。望柱间 1.29 m，需求 1.3425 m，属品丞已接受的取舍（2026-12-12）。'], 18, MUTED, after=0)
    d.notes(s, '校核结果：%d 项里通过 %d 项，综合评分 %.2f。桥与展柜浮出端错距 %.1f 米，浅拱 50 毫米采样最低 %.3f 米，跌水区在平面上未被占用，展柜能完全下潜，西侧楼梯 %d 级、每级 %.0f 毫米。'
               '其中望柱间净宽为品丞已接受的取舍，不计入通过项。以上为模型校核，待实测替换。' % (
                   len(checks), sum(1 for c in checks if c[2]), r['composite_score'],
                   el['bridge_emergence_clearance_m'], clr['min_clearance_m'], stair_n, stair_mm))

    # 18 总结 -------------------------------------------------------------
    s = d.slide('总结与下一步', '总结')
    _rect(s, L, T, 5500000, 5300000, INK)
    _rich(s, L + 250000, T + 100000, 5000000, 5100000, [
        ([('一句话', 20, AMBER, True)], 8),
        ([('把最外一级台阶交给水，', 30, WHITE, True)], 2),
        ([('让展品像「觞」一样', 30, WHITE, True)], 2),
        ([('流走又回来。', 30, WHITE, True)], 14),
        ([('V2-A 综合评分 %.2f' % r['composite_score'], 20, SKY, False)], 2),
        ([('校核 %d / %d 项通过，1 项已接受' % (sum(1 for c in checks if c[2]), len(checks)), 20, SKY, False)], 0)],
        anchor=MSO_ANCHOR.MIDDLE)
    _text(s, 6200000, T, 5600000, 400000, '请老师指导', 22, RED, True, after=0)
    _bullets(s, 6200000, T + 450000, 5600000, 2200000, [
        '东北镜池占用东边缘带北端，檐廊 → 石桥东端路线被挡',
        '东端踏步从 %+.2f 到 %.2f m，越界接驳待核' % (p.bridge_deck_z, ground_z)], 20, 8, RED)
    _text(s, 6200000, 3650000, 5600000, 400000, '下一步', 22, WATER, True, after=0)
    _bullets(s, 6200000, 4100000, 5600000, 2300000, [
        '实测人流，替换假设的 %d / %d 人' % (dp['peak_simultaneous_dwell'], dp['offpeak_simultaneous_dwell']),
        '报审用地归类与防攀构造，开挖后复核标高',
        '测南路背景声，试验堰口与齿板增声'], 20, 8, WATER)
    d.notes(s, '总结一句话：把最外一级台阶交给水，让展品像觞一样流走又回来。目前有两处矛盾请老师指导：东北镜池占了东边缘带北端，檐廊到石桥的路线被挡；'
               '石桥东端 %+.2f 米和东边缘带 %.2f 米之间的踏步越界，接驳待核。下一步补现场照片和实测人流，替换模型假设的 %d 和 %d 人，开挖后复核标高。谢谢各位老师。' % (
                   p.bridge_deck_z, ground_z, dp['peak_simultaneous_dwell'], dp['offpeak_simultaneous_dwell']))

    # Appendix crops from the same eight-panel sheet, independent of PDF readers.
    full = bridge_report()["cases"]["full"]
    for title, crop, caption in [
        ("浅石拱 · 推力如何传入桥台", (.052, .300, .493, .505),
         "单端水平推力 %.2f kN，斜座平均正压 %.3f MPa。估算，非结构计算书，待结构专业复核" %
         (full["H_kn"], full["mean_normal_mpa"])),
        ("亭 1 · 齐平收边与排水", (.052, .525, .493, .733),
         "板缝通向托盘，龙骨间向南排水。暗沟出口、垫片和竹材湿胀余量待核。"),
        ("导览与主题 · 两种阅读高度", (.538, .525, .980, .733),
         "主题板前站姿可越顶看浮觞，坐姿视线受阻。两处预埋抗拔、止水与眩光待核。"),
        ("主展柜 · 固定主展品", (.052, .748, .493, .950),
         "台基南距池缘 0.35 m、北距轨槽 0.33 m、距浮柜扫掠 0.48 m。检修先停轨，顶玻从南侧吊运。"),
        ("堰口 · 可翻转的碎水齿板", (.538, .748, .980, .950),
         "三档仍低于偏好区间才启用。增声 1 dB 为设计假设，待样板试验。"),
    ]:
        s = d.slide(title, "附录 · 节点放大")
        _image(s, "v2_tectonic_nodes_1to20.png", L, T, FW, 4650000, crop=crop)
        _text(s, L, 5700000, FW, 570000, caption, 16, INK, True, PP_ALIGN.CENTER, after=0)
        d.notes(s, caption + " 原比例详图请使用独立 PDF。")

    total = d.save()
    print('wrote', OUT, total, 'slides; weirs', weir_txt, 'trench', trench_z)


if __name__ == '__main__':
    main()
