# -*- coding: utf-8 -*-
# draw_gh_chain_schematic.py - 画 GH 原生电池链路简化流程图 v2_gh_chain_schematic.png (3600x2000, 200 DPI)
# 滑杆->层、层->层、层->输出端口 的连线全部由 liushang_qushui_v2_native.ghx 的 Source 项解析得到；
# 对象数/连线数/Python 电池数/比对项数读自 gh_build_report.json；配色取自 build_gh_definition.py 的 COL。
# 用法: python draw_gh_chain_schematic.py [a|b]   (两版都会画到 gh_captures/_iter/，参数指定哪一版作为最终图)
import ast
import collections
import colorsys
import json
import os
import shutil
import sys
import xml.etree.ElementTree as ET

import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch, PathPatch  # noqa: E402
from matplotlib.path import Path  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
GHX = os.path.join(HERE, 'liushang_qushui_v2_native.ghx')
REPORT = os.path.join(HERE, 'gh_build_report.json')
FINAL = os.path.join(HERE, 'v2_gh_chain_schematic.png')
ITER = os.path.join(HERE, 'gh_captures', '_iter')
SLIDER = '57da07bd-ecab-415d-9d86-af36d7073abc'

plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False

LAYERS = ['L1', 'L2', 'L3', 'L4', 'L5', 'L6']
LAYER_NAME = {'L1': '台阶基底', 'L2': '曲水|三堰', 'L3': 'XZ 闭环|轨道', 'L4': '东桥 · 踏步|阅读台 · 亭 · 梯',
              'L5': '指标层', 'L6': '出图层'}
INPUTS = ['ChannelWidth', 'ChannelDepth', 'PumpFlowM3H', 'RailLength', 'HeightUp', 'DepthDown', 'ArmLength',
          'ShowcaseSpacing', 'ShowcaseSpeed', 'BridgeCenterX', 'BridgeCenterY', 'BridgeDeckZ', 'PavilionCount',
          'TimeSec']
OUTPUTS = ['L1_StepPolylines', 'L1_ZoneBreps', 'L2_VisibleWaterPath', 'L2_HiddenReturnPipe', 'L2_WeirLines',
           'L3_RailCurve', 'L3_ShowcaseBreps', 'L3_SupportArms', 'L4_ElementBreps', 'L5_MetricsReport',
           'L6_SectionLines']
OUT_TYPE = {'L1_StepPolylines': 'Curve', 'L1_ZoneBreps': 'Geometry', 'L2_VisibleWaterPath': 'Geometry',
            'L2_HiddenReturnPipe': 'Curve', 'L2_WeirLines': 'Curve', 'L3_RailCurve': 'Curve',
            'L3_ShowcaseBreps': 'Brep', 'L3_SupportArms': 'Curve', 'L4_ElementBreps': 'Brep',
            'L5_MetricsReport': 'Text', 'L6_SectionLines': 'Curve'}

# 每层关键原生电池链：(文字 '|' 分行, 是否关键(B 版保留), 与前一框是否有数据流箭头)
CHAINS = {
    'L1': [('Series|k = 0..3|(E3 → E0)', 1, 0), ('Point ×3|西端 · 折点|北端', 0, 1),
           ('Merge + PolyLine|E3..E0 折线', 1, 1), ('Ruled Surface|三级踏面', 1, 1),
           ('Move + Extrude|踏面 · 立面', 0, 1), ('Rectangle 2Pt|×4 + Area ×8', 1, 0),
           ('Mass Addition|Σ八区 − 总面积|= 账本误差', 1, 1)],
    'L2': [('Item · Point|①–⑤ 点位', 0, 0), ('Merge + PolyLine|可见水线 ①→⑤', 1, 1),
           ('Merge + PolyLine|隐藏回水|⑤→泵房→①', 1, 0), ('Ruled Surface|明渠水面|(ChannelWidth)', 1, 0),
           ('Line|三道堰|= E3/E2/E1 折点', 1, 0), ('Length · Area|v = Q / (b·h)', 0, 0)],
    'L3': [('Rectangle|(R = r)|XZ 闭环轨道', 1, 0), ('Curve|Closest Point', 1, 1), ('Seam|调起点 s = 0', 1, 1),
           ('Evaluate|Length (v·t)', 1, 1), ('Move|(−L_arm)|悬臂向南', 1, 1), ('Center Box|展柜', 1, 1),
           ('Dispatch|上轨 / 水下', 1, 1)],
    'L4': [('Center Box|石桥 3.8×1.4', 1, 0), ('Round + Series|踏步级数', 0, 1), ('Center Box|西端踏步', 1, 1),
           ('Center Box|竹简阅读台 ×3', 1, 0), ('Domain Box|亭簇 ×5|取前 N 座', 1, 0),
           ('Domain Box|西楼梯 平台+6 级', 0, 0), ('Larger · Smaller|AND|桥 / 梯校验', 1, 0)],
    'L5': [('Python 3 电池|L5 指标（另有 L4b 亭簇）|liushang_core', 1, 0), ('水力 · 运动学|八区账本|冲突校验', 0, 1),
           ('Panel|L5_MetricsReport|AllChecksOK', 1, 1)],
    'L6': [('Brep | Plane|A-A 剖切|x = 15.0 m', 1, 0), ('Range|0..1 × 8 段', 0, 0),
           ('Graph Mapper|水舌抛物线', 1, 1), ('Interpolate|水舌曲线', 1, 1)],
}


def load_col():
    src = open(os.path.join(HERE, 'build_gh_definition.py'), encoding='utf-8').read()
    for node in ast.parse(src).body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], 'id', '') == 'COL':
            return ast.literal_eval(node.value)
    raise RuntimeError('找不到 COL')


def blend(argb):
    a, r, g, b = argb
    f = a / 255.0
    return tuple((c * f + 255 * (1 - f)) / 255.0 for c in (r, g, b))


def strong(argb):
    r, g, b = blend(argb)
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    if s > 0.04:
        return colorsys.hsv_to_rgb(h, min(1.0, s * 2.6 + 0.15), 0.50)
    return (0.38, 0.38, 0.40)


def items(ch):
    it = ch.find('items')
    return [] if it is None else [(i.get('name'), i.text) for i in it.findall('item')]


def chunks(ch):
    c = ch.find('chunks')
    return [] if c is None else c.findall('chunk')


def get(ch, name):
    for k, v in items(ch):
        if k == name:
            return v
    return None


def gkey(title):
    if title.startswith('0b'):
        return '0b'
    if title.startswith('0 '):
        return '0'
    if title.startswith('输出'):
        return 'OUT'
    return title[:2]


def parse_ghx():
    root = ET.parse(GHX).getroot()
    defobjs = next(c for c in root.iter('chunk') if c.get('name') == 'DefinitionObjects')
    objs = [c for c in defobjs.find('chunks').findall('chunk') if c.get('name') == 'Object']
    obj_info, param_owner, edges, groups = {}, {}, [], []

    def walk(ch, owner):
        pid = get(ch, 'InstanceGuid')
        if pid:
            param_owner[pid] = owner
        for k, v in items(ch):
            if k == 'Source':
                edges.append((v, owner))
        for sub in chunks(ch):
            walk(sub, owner)

    for o in objs:
        cont = [c for c in chunks(o) if c.get('name') == 'Container'][0]
        iid = get(cont, 'InstanceGuid')
        nick = get(cont, 'NickName')
        if get(o, 'Name') == 'Group':
            groups.append((nick, [v for k, v in items(cont) if k == 'ID']))
            continue
        obj_info[iid] = {'nick': nick, 'guid': get(o, 'GUID')}
        walk(cont, iid)
    grp_of = {}
    for title, mem in groups:
        for m in mem:
            grp_of[m] = gkey(title)
    slider_id = {v['nick']: g for g, v in obj_info.items() if v['guid'] == SLIDER and v['nick'] in INPUTS}
    slider_layers = {n: collections.Counter() for n in INPUTS}
    layer_links, base_links = collections.Counter(), collections.Counter()
    out_id = {v['nick']: g for g, v in obj_info.items() if grp_of.get(g) == 'OUT' and v['nick'] in OUTPUTS}
    out_layers = {n: collections.Counter() for n in OUTPUTS}
    id_to_slider = {g: n for n, g in slider_id.items()}
    id_to_out = {g: n for n, g in out_id.items()}
    for src, owner in edges:
        so = param_owner.get(src)
        sg, dg = grp_of.get(so), grp_of.get(owner)
        if so in id_to_slider and dg in LAYERS:
            slider_layers[id_to_slider[so]][dg] += 1
        if sg in LAYERS and dg in LAYERS and sg != dg:
            layer_links[(sg, dg)] += 1
        if sg == '0b' and dg in LAYERS:
            base_links[dg] += 1
        if owner in id_to_out and sg in LAYERS:
            out_layers[id_to_out[owner]][sg] += 1
    n_base_sliders = len([1 for g, v in obj_info.items() if v['guid'] == SLIDER and v['nick'] not in INPUTS])
    return {'edges': len(edges), 'slider_layers': slider_layers, 'layer_links': layer_links,
            'base_links': base_links, 'out_layers': out_layers, 'n_base_sliders': n_base_sliders}


def draw(variant, path):
    col = load_col()
    info = parse_ghx()
    rep = json.load(open(REPORT, encoding='utf-8'))
    big = variant == 'b'
    nl = chr(10)
    TXT = (0.10, 0.12, 0.16)
    fig = plt.figure(figsize=(18, 10), dpi=200)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 360)
    ax.set_ylim(0, 200)
    ax.axis('off')

    def rbox(x, y, w, h, fc, ec, lw=1.2, z=3, rs=1.4):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle='round,pad=0,rounding_size=%g' % rs,
                                    fc=fc, ec=ec, lw=lw, zorder=z))

    def cen(i):
        return 172.5 - i * 24.8 - 11.4

    def arrow(x0, y0, x1, y1, c, lw=1.2, z=4):
        ax.annotate('', xy=(x1, y1), xytext=(x0, y0), zorder=z,
                    arrowprops=dict(arrowstyle='-|>', color=c, lw=lw, shrinkA=0, shrinkB=0, mutation_scale=9))

    n_obj = rep['roundtrip_ghx']['object_count']
    n_wire = rep['roundtrip_ghx']['wire_count']
    n_py = rep['roundtrip_ghx']['python_components']
    n_builder = rep.get('builder_objects', n_obj)
    cmp_rows = rep['compare_with_core']
    cmp_ok = len([r for r in cmp_rows if r['ok']])
    l5 = rep['default']['l5']

    # ---- 标题 ----
    ax.text(180, 194.4, '流觞曲水 V2 · 原生电池链路：20 个可调滑杆（14 场地 + 6 亭簇）→ L1–L6 → 11 个输出端口', ha='center', va='center',
            fontsize=24, fontweight='bold', color=TXT)
    ax.text(180, 187.6, '连线取自 liushang_qushui_v2_native.ghx 的 Source 项（共 %d 条，与生成报告一致）；'
            '框内为各层关键原生电池，箭头为链内数据流；Python 3 电池为 L5（指标）与 L4b（亭簇深化）' % info['edges'],
            ha='center', va='center', fontsize=12.5, color=(0.3, 0.33, 0.38))
    if info['edges'] != n_wire:
        print('WARNING: ghx 连线 %d != 报告 %d' % (info['edges'], n_wire))

    # ---- 0b 基准条 ----
    bl = info['base_links']
    base_txt = '0b 场地基准 · %d 个锁定滑杆（读自 SiteParameters，连线淡显）  →  ' % info['n_base_sliders'] + '  ·  '.join(
        '%s %d 线' % (k, bl[k]) for k in LAYERS if bl.get(k))
    rbox(70, 175, 200, 10, blend(col['base']), strong(col['base']), lw=1.4)
    ax.text(170, 180, base_txt, ha='center', va='center', fontsize=10.5 if not big else 11.5, color=TXT, zorder=5)

    # ---- 左：滑杆 ----
    ax.text(25, 180.6, '输入 · 14 + 6 个滑杆' + nl + '（滑杆名 = GH 端口名）', ha='center', va='center', fontsize=9.5, linespacing=1.2,
            fontweight='bold', color=TXT)
    sl_y = {}
    for i, nick in enumerate(INPUTS):
        y = 168.5 - i * 10.4
        sl_y[nick] = y
        rbox(4, y - 4.1, 42, 8.2, blend(col['input']), strong(col['input']), lw=1.3)
        ax.text(25, y + 1.3, nick, ha='center', va='center', fontsize=10.5, fontweight='bold', color=TXT, zorder=5)
        tgt = [k for k in LAYERS if info['slider_layers'][nick].get(k)]
        ax.text(25, y - 2.0, '→ ' + ' · '.join(tgt), ha='center', va='center', fontsize=7.5,
                color=(0.35, 0.37, 0.4), zorder=5)

    # ---- 中：六层 ----
    n_in = {L: [n for n in INPUTS if info['slider_layers'][n].get(L)] for L in LAYERS}
    for i, L in enumerate(LAYERS):
        top = 172.5 - i * 24.8
        bot = top - 22.8
        rbox(70, bot, 200, 22.8, blend(col[L]), strong(col[L]), lw=1.6, z=1, rs=1.8)
        rbox(70, bot, 22, 22.8, strong(col[L]), strong(col[L]), lw=1.0, z=2, rs=1.8)
        c = cen(i)
        ax.text(81, c + 6.5, L, ha='center', va='center', fontsize=19, fontweight='bold', color='white', zorder=5)
        ax.text(81, c + 1.0, LAYER_NAME[L].replace('|', nl), ha='center', va='center',
                fontsize=8, color='white', zorder=5, linespacing=1.15)
        ax.text(81, c - 6.2, '滑杆 %d 个%s基准 %d 线' % (len(n_in[L]), nl, bl.get(L, 0)), ha='center', va='center',
                fontsize=7.2, color='white', zorder=5, linespacing=1.15)
        # 链内电池
        boxes = [b for b in CHAINS[L] if (not big) or b[1]]
        n = len(boxes)
        gap = 4.0 if big else 3.4
        wmax = 33.0 if big else 27.0
        w = min(wmax, (174.0 - (n - 1) * gap) / n)
        total = n * w + (n - 1) * gap
        x0 = 94 + (174 - total) / 2.0
        bh = 15.5 if big else 14.5
        prev = None
        for k, (txt, _key, link) in enumerate(boxes):
            x = x0 + k * (w + gap)
            rbox(x, c - bh / 2 + 0.3, w, bh, 'white', strong(col[L]), lw=1.3, z=3)
            ax.text(x + w / 2, c + 0.3, nl.join(txt.split('|')), ha='center', va='center',
                    fontsize=9.6 if big else 8.2, color=TXT, zorder=5, linespacing=1.25)
            if prev is not None and link:
                arrow(prev + 0.3, c + 0.3, x - 0.3, c + 0.3, strong(col[L]), lw=1.4)
            prev = x + w

    # ---- 左：滑杆 -> 层 连线 ----
    for i, L in enumerate(LAYERS):
        names = n_in[L]
        m = len(names)
        if not m:
            continue
        sp = min(1.5, 17.0 / m)
        for k, nick in enumerate(names):
            yt = cen(i) + (m - 1) / 2.0 * sp - k * sp
            ys = sl_y[nick]
            c = strong(col[L])
            fan = L == 'L5'
            verts = [(46.2, ys), (58, ys), (58, yt), (69.6, yt)]
            ax.add_patch(PathPatch(Path(verts, [Path.MOVETO, Path.CURVE4, Path.CURVE4, Path.CURVE4]), fc='none',
                                   ec=c, lw=0.8 if fan else 1.5, alpha=0.5 if fan else 0.95, zorder=2))
            ax.plot([69.6], [yt], marker='>', ms=3.2, color=c, zorder=4, alpha=0.7 if fan else 1.0)

    # ---- 层 -> 层 肘线 ----
    links = sorted(info['layer_links'].items(), key=lambda kv: abs(LAYERS.index(kv[0][1]) - LAYERS.index(kv[0][0])))
    out_n, in_n = collections.Counter(), collections.Counter()
    for k, ((s, d), cnt) in enumerate(links):
        i, j = LAYERS.index(s), LAYERS.index(d)
        ys = cen(i) - 4.5 - 2.0 * out_n[s]
        yd = cen(j) - 10.5 + 2.0 * in_n[d]
        out_n[s] += 1
        in_n[d] += 1
        xv = 273.0 + 4.6 * k
        c = strong(col[s])
        ax.plot([269.6, xv, xv], [ys, ys, yd], color=c, lw=1.4, zorder=2, solid_capstyle='round')
        arrow(xv, yd, 269.8, yd, c, lw=1.4)
        ax.text(xv, (ys + yd) / 2.0, '%s→%s  %d 线' % (s, d, cnt), rotation=90, ha='center', va='center',
                fontsize=7.6, color=c, zorder=6,
                bbox=dict(fc='white', ec='none', pad=0.8))

    # ---- 右：输出端口 ----
    ax.text(334, 182.5, '输出 · 11 个端口', ha='center', va='center', fontsize=11, fontweight='bold', color=TXT)
    anchors = collections.defaultdict(list)
    for nick in OUTPUTS:
        for L in LAYERS:
            if info['out_layers'][nick].get(L):
                anchors[L].append(nick)
    for j, nick in enumerate(OUTPUTS):
        y = 168.0 - j * 13.2
        srcs = [L for L in LAYERS if info['out_layers'][nick].get(L)]
        ec = strong(col[srcs[0]]) if srcs else strong(col['out'])
        rbox(312, y - 5, 44, 10, blend(col['out']), ec, lw=1.8)
        ax.text(334, y + 1.4, nick, ha='center', va='center', fontsize=10 if not big else 11, fontweight='bold',
                color=TXT, zorder=5)
        ax.text(334, y - 2.6, OUT_TYPE[nick] + ' 参数', ha='center', va='center', fontsize=7.6,
                color=(0.35, 0.37, 0.4), zorder=5)
        for L in srcs:
            i = LAYERS.index(L)
            lst = anchors[L]
            ya = cen(i) + 5.0 - lst.index(nick) * 2.6
            c = strong(col[L])
            verts = [(269.6, ya), (292, ya), (292, y), (311.6, y)]
            ax.add_patch(PathPatch(Path(verts, [Path.MOVETO, Path.CURVE4, Path.CURVE4, Path.CURVE4]), fc='none',
                                   ec=c, lw=1.5, zorder=2))
            ax.plot([311.6], [y], marker='>', ms=3.4, color=c, zorder=4)

    # ---- 图例 ----
    n5 = len(n_in['L5'])
    nothing = [L for L in LAYERS if not n_in[L]]
    ax.text(180, 21.0, '线色 = 目标层底色；L5 接收全部 %d 个滑杆；%s 无滑杆直连（由 0b 基准与上游层几何驱动）' % (
        n5, ' / '.join(nothing)), ha='center', va='center', fontsize=10.5, color=(0.3, 0.33, 0.38))

    # ---- 统计 ----
    chips = [('%d' % n_obj, '对象总数（%d 电池/参数/面板 + %d 个分组底框）' % (n_builder, n_obj - n_builder)),
             ('%d' % n_wire, '连线（输入端 Source）'),
             ('%d' % n_py, 'Python 3 电池（L5 指标 + L4b 亭簇；其余全为原生电池）'),
             ('%d / %d' % (cmp_ok, len(cmp_rows)), '原生结果 vs liushang_core 比对项通过'),
             ('%s' % l5.get('Score'), 'L5 综合评分（V2-A 默认，AllChecksOK=%s）' % l5.get('AllChecksOK'))]
    for k, (big_txt, label) in enumerate(chips):
        x = 6 + k * 71
        rbox(x, 3, 64, 13.5, (0.95, 0.96, 0.98), (0.35, 0.4, 0.48), lw=1.3)
        ax.text(x + 32, 11.0, big_txt, ha='center', va='center', fontsize=21, fontweight='bold', color=(0.1, 0.25, 0.45))
        ax.text(x + 32, 5.6, label, ha='center', va='center', fontsize=7.4, color=TXT)

    fig.savefig(path, dpi=200, facecolor='white')
    plt.close(fig)
    return path


def main():
    pick = sys.argv[1] if len(sys.argv) > 1 else 'a'
    os.makedirs(ITER, exist_ok=True)
    made = {}
    for v in ('a', 'b'):
        made[v] = draw(v, os.path.join(ITER, 'schematic_%s.png' % v))
        print(v, made[v])
    shutil.copyfile(made[pick], FINAL)
    from PIL import Image
    print('final', FINAL, Image.open(FINAL).size, 'pick', pick)


if __name__ == '__main__':
    main()
