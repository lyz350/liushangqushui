# -*- coding: utf-8 -*-
"""把你对 V2_01 DWG 的改动（删指北针/待定文字/石矶轮廓/曲水轴线、材料标注改标题并右移 1.56 m）
   同步到 V2_01 DXF，并把同样的“删指北针”应用到 V2_06/V2_07 两张详图。"""
import io
import os
import shutil

BASE = r'D:\智慧空间项目2\v2_liushang_qushui\cad'


class Doc:
    def __init__(self, path, backup=True):
        self.path = path
        if backup:
            bak = path + '.bak_before_sync'
            if not os.path.exists(bak):
                shutil.copy2(path, bak)
        txt = io.open(path, encoding='utf-8', newline='').read()
        self.nl = '\r\n' if '\r\n' in txt else '\n'
        lines = txt.splitlines()
        assert len(lines) % 2 == 0, (path, len(lines))
        self.codes = [lines[2 * i] for i in range(len(lines) // 2)]
        self.vals = [lines[2 * i + 1] for i in range(len(lines) // 2)]

    def sec(self, name):
        n = len(self.codes)
        for i in range(n - 1):
            if self.codes[i].strip() == '0' and self.vals[i] == 'SECTION' and self.vals[i + 1] == name:
                j = i + 2
                while j < n and not (self.codes[j].strip() == '0' and self.vals[j] == 'ENDSEC'):
                    j += 1
                return i + 2, j
        return None

    def entities(self, start, end):
        starts = [k for k in range(start, end) if self.codes[k].strip() == '0']
        for a, b in zip(starts, starts[1:] + [end]):
            yield a, b

    def get(self, a, b, code, nth=0):
        k = 0
        for i in range(a, b):
            if self.codes[i].strip() == str(code):
                if k == nth:
                    return self.vals[i], i
                k += 1
        return None, -1

    def save(self):
        out = []
        for i in range(len(self.codes)):
            out.append(self.codes[i])
            out.append(self.vals[i])
        io.open(self.path, 'w', encoding='utf-8', newline='').write(self.nl.join(out) + self.nl)
        print('saved', self.path)


def num(s):
    try:
        return float(s)
    except Exception:
        return None


def xs(g):
    return [float(v) for c, v in g if c == 10]


def ys(g):
    return [float(v) for c, v in g if c == 20]


def gd(g, code, d=None):
    for c, v in g:
        if c == code:
            return v
    return d


# ===================================================== V2_01: 同步用户的 DWG 改动
p = os.path.join(BASE, 'V2_01_总平面_1to100.dxf')
d = Doc(p)
es, ee = d.sec('ENTITIES')
drop = []
for a, b in d.entities(es, ee):
    t = d.vals[a]
    g = list(zip([int(c) for c in d.codes[a:b]], d.vals[a:b]))
    L = gd(g, 8, '0')
    x, y = xs(g), ys(g)
    hit = False
    reason = ''
    if L == 'A-ELEM' and t == 'LWPOLYLINE' and len(x) >= 300:
        hit, reason = True, '石矶轮廓 LWPOLYLINE'
    if L == 'A-ELEM' and t == 'HATCH' and len(x) >= 300:
        hit, reason = True, '石矶 HATCH'
    if L == 'A-WATER' and t == 'LWPOLYLINE' and len(x) >= 150 and (max(x) - min(x)) > 5000:
        hit, reason = True, '曲水轴线 LWPOLYLINE'
    if L == 'A-NOTE' and t == 'TEXT' and (gd(g, 1, '') or '').startswith('待定'):
        hit, reason = True, '待定 文字'
    if L == 'A-SYMB':
        if t == 'CIRCLE' and x and abs(x[0] - 37100) < 1 and y and abs(y[0] - 15200) < 1:
            hit, reason = True, '指北针圆'
        if t == 'HATCH' and len(x) == 4 and x and abs(max(x) - 37100) < 1:
            hit, reason = True, '指北针填充'
        if t == 'LWPOLYLINE' and len(x) == 3 and x and abs(min(x) - 37100) < 1:
            hit, reason = True, '指北针箭头'
        if t == 'TEXT' and (gd(g, 1, '') or '').strip() == 'N' and x and abs(x[0] - 37100) < 1:
            hit, reason = True, '指北针 N'
    if hit:
        drop.append((a, b, t, L, reason))
        continue
    # 材料标注块：右移 1560；标题去掉（MATERIALS）
    if t == 'TEXT' and L == 'A-TEXT':
        s = gd(g, 1, '') or ''
        if s == '主要材料与做法（MATERIALS）':
            for i in range(a, b):
                if d.codes[i].strip() == '1':
                    d.vals[i] = '主要材料与做法'
                    break
        X, i10 = d.get(a, b, 10)
        if i10 >= 0 and X is not None and abs(float(X) - 36200.0) < 0.5:
            for code in ('10', '11'):
                v, i = d.get(a, b, code)
                if i >= 0:
                    d.vals[i] = '%.1f' % (float(v) + 1560.0)

print('V2_01 drop:')
for a, b, t, L, reason in drop:
    print('  ', t, L, reason)
# 重建（跳过 drop 范围）
keep = []
for i in range(len(d.codes)):
    keep.append(i)
drop_ids = set()
for a, b, *_ in drop:
    drop_ids.update(range(a, b))
d.codes = [d.codes[i] for i in keep if i not in drop_ids]
d.vals = [d.vals[i] for i in keep if i not in drop_ids]
d.save()

# ===================================================== V2_06 / V2_07: 删指北针
for fn, gx in (('V2_06_东桥_1to20.dxf', 28500.0), ('V2_07_亭1竹面_1to10.dxf', 410.0)):
    p = os.path.join(BASE, fn)
    d = Doc(p)
    es, ee = d.sec('ENTITIES')
    drop = []
    for a, b in d.entities(es, ee):
        t = d.vals[a]
        g = list(zip([int(c) for c in d.codes[a:b]], d.vals[a:b]))
        L = gd(g, 8, '0')
        if L != 'A-SYMB':
            continue
        x, y = xs(g), ys(g)
        hit = False
        if t == 'CIRCLE' and x and abs(x[0] - gx) < 1:
            hit = True
        if t == 'HATCH' and len(x) == 4 and x and abs(max(x) - gx) < 1 and max(y) < 12000:
            hit = True
        if t == 'LWPOLYLINE' and len(x) == 3 and x and abs(min(x) - gx) < 1:
            hit = True
        if t == 'TEXT' and (gd(g, 1, '') or '').strip() == 'N' and x and abs(x[0] - gx) < 1:
            hit = True
        if hit:
            drop.append((a, b, t, '指北针'))
    print(fn, 'drop:', [(t, r) for _, _, t, r in drop])
    drop_ids = set()
    for a, b, *_ in drop:
        drop_ids.update(range(a, b))
    d.codes = [d.codes[i] for i in range(len(d.codes)) if i not in drop_ids]
    d.vals = [d.vals[i] for i in range(len(d.vals)) if i not in drop_ids]
    d.save()
print('done')
