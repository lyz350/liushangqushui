# -*- coding: utf-8 -*-
"""按最新模型（R14：悬臂 2.55 m、展柜中线 y=8.15、轨槽南界 y=7.78）直接修改 V2_01/V2_02 DXF 的几何：
   - V2_01 总平面：展柜框/字 −0.5 m；轨槽轮廓 8280→7780；展柜→墙连线 8870→8370；悬臂尺寸 2050→2550（块+实体）
   - V2_02 剖面AA：展柜/轨槽剖面 x −0.5 m；导轨线 8650→8150；尺寸 1680→1180、2420→2920；
                   视线注释角度 15.5°/25.8° → 16.4°/30.3°
"""
import io, os, shutil, math

BASE = r'D:\智慧空间项目2\v2_liushang_qushui\cad'


class Doc:
    def __init__(self, path):
        self.path = path
        self.bak = path + '.bak_before_armfix'
        if not os.path.exists(self.bak):
            shutil.copy2(path, self.bak)
        txt = io.open(path, encoding='utf-8', newline='').read()
        self.nl = '\r\n' if '\r\n' in txt else '\n'
        lines = txt.splitlines()
        assert len(lines) % 2 == 0, len(lines)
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

    def ents(self, start, end):
        """yield (start_idx, end_idx) for each entity in [start,end)"""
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

    def set(self, a, b, code, new, nth=0):
        cur, i = self.get(a, b, code, nth)
        if i >= 0:
            self.vals[i] = new

    def shift(self, a, b, codes, delta, approx=None):
        for i in range(a, b):
            if self.codes[i].strip() in [str(c) for c in codes]:
                try:
                    v = float(self.vals[i])
                except ValueError:
                    continue
                if approx is None or any(abs(v - q) < 0.5 for q in approx):
                    nv = v + delta
                    self.vals[i] = ('%.1f' % nv) if abs(nv - round(nv)) < 1e-6 else repr(nv)

    def replace_value(self, a, b, code, old, new, approx=0.5):
        for i in range(a, b):
            if self.codes[i].strip() == str(code):
                try:
                    v = float(self.vals[i])
                except ValueError:
                    continue
                if abs(v - old) < approx:
                    self.vals[i] = new

    def save(self):
        out = []
        for i in range(len(self.codes)):
            out.append(self.codes[i])
            out.append(self.vals[i])
        io.open(self.path, 'w', encoding='utf-8', newline='').write(self.nl.join(out) + self.nl)
        print('saved', self.path)


def fmt(x):
    return ('%.1f' % x) if abs(x - round(x)) < 1e-6 else repr(x)


# ============================================================ V2_01 总平面
p1 = os.path.join(BASE, 'V2_01_总平面_1to100.dxf')
d = Doc(p1)
es, ee = d.sec('ENTITIES')
for a, b in d.ents(es, ee):
    typ = d.vals[a]
    layer, _ = d.get(a, b, 8)
    if layer == 'A-SHOWCASE':
        d.shift(a, b, (20, 21), -500.0)          # 展柜框 & S/M/L 字 & 说明
    elif layer == 'A-RAIL':
        if typ == 'LINE':
            d.shift(a, b, (20, 21), -500.0, approx=[8870.0])
        elif typ == 'LWPOLYLINE':
            d.replace_value(a, b, 20, 8280.0, '7780.0')   # 轨槽南界
    elif typ == 'DIMENSION':
        blk, _ = d.get(a, b, 2)
        if blk == '*D22':
            d.replace_value(a, b, 20, 8650.0, '8150.0')
            d.replace_value(a, b, 21, 9675.0, '9425.0')
            d.replace_value(a, b, 23, 8650.0, '8150.0')

bs, be = d.sec('BLOCKS')
k = bs
while k < be:
    if d.codes[k].strip() == '0' and d.vals[k] == 'BLOCK':
        j = k + 1
        name = None
        while j < be and d.codes[j].strip() != '0':
            if d.codes[j].strip() == '2':
                name = d.vals[j]
            j += 1
        if name == '*D22':
            endb = j
            while not (d.codes[endb].strip() == '0' and d.vals[endb] == 'ENDBLK'):
                endb += 1
            for a, b in d.ents(j, endb):
                h, _ = d.get(a, b, 5)
                if h in ('295', '29B'):
                    d.replace_value(a, b, 20, 8650.0, '8150.0')
                    if h == '295':
                        d.replace_value(a, b, 21, 8650.0, '8150.0')
                elif h in ('297', '29D', '29E'):
                    d.replace_value(a, b, 20, 8650.0, '8150.0')
                elif h == '29C':
                    d.replace_value(a, b, 20, 9675.0, '9425.0')
                    cur, i = d.get(a, b, 1)
                    if i >= 0:
                        d.vals[i] = '2550'
            k = endb
            continue
        k = j
    else:
        k += 1
d.save()

# ============================================================ V2_02 剖面AA
p2 = os.path.join(BASE, 'V2_02_剖面AA_1to50.dxf')
d = Doc(p2)
es, ee = d.sec('ENTITIES')
for a, b in d.ents(es, ee):
    typ = d.vals[a]
    layer, _ = d.get(a, b, 8)
    h, _ = d.get(a, b, 5)
    if layer in ('A-SHOWCASE', 'A-HIDDEN'):
        d.shift(a, b, (10, 11), -500.0)
    elif layer == 'A-RAIL' and typ == 'LWPOLYLINE':
        d.replace_value(a, b, 10, 8650.0, '8150.0')
    elif layer == 'A-ELEV' and h in ('B9', 'BA', 'BB', 'BF', 'C0', 'C1'):
        d.shift(a, b, (10, 11), -500.0)
    elif layer == 'A-WATER' and typ == 'LINE':
        d.shift(a, b, (10, 11), -500.0, approx=[8280.0])
    elif layer == 'A-CUT':
        if typ == 'LINE':
            d.shift(a, b, (10, 11), -500.0, approx=[8280.0])
        elif typ == 'LWPOLYLINE':
            d.replace_value(a, b, 10, 8280.0, '7780.0')
    elif layer == 'A-CUT-HATCH':
        d.replace_value(a, b, 10, 8280.0, '7780.0')
    elif layer == 'A-NOTE':
        if typ == 'LINE':
            d.replace_value(a, b, 11, 8650.0, '8150.0')
        elif typ == 'TEXT':
            cur, i = d.get(a, b, 1)
            if i >= 0:
                d.vals[i] = d.vals[i].replace('15.5°', '16.4°').replace('25.8°', '30.3°')
    elif typ == 'DIMENSION':
        blk, _ = d.get(a, b, 2)
        if blk == '*D6':
            d.replace_value(a, b, 11, 7440.0, '7190.0')
            d.replace_value(a, b, 14, 8280.0, '7780.0')
        elif blk == '*D7':
            d.replace_value(a, b, 10, 8280.0, '7780.0')
            d.replace_value(a, b, 11, 9490.0, '9240.0')
            d.replace_value(a, b, 13, 8280.0, '7780.0')

bs, be = d.sec('BLOCKS')
k = bs
while k < be:
    if d.codes[k].strip() == '0' and d.vals[k] == 'BLOCK':
        j = k + 1
        name = None
        while j < be and d.codes[j].strip() != '0':
            if d.codes[j].strip() == '2':
                name = d.vals[j]
            j += 1
        if name in ('*D6', '*D7'):
            endb = j
            while not (d.codes[endb].strip() == '0' and d.vals[endb] == 'ENDBLK'):
                endb += 1
            for a, b in d.ents(j, endb):
                h, _ = d.get(a, b, 5)
                t = d.vals[a]
                if name == '*D6':
                    if h in ('131', '134', '13A'):
                        d.replace_value(a, b, 10, 8280.0, '7780.0')
                    elif h == '136':
                        d.replace_value(a, b, 11, 8280.0, '7780.0')
                    elif h == '137':
                        d.replace_value(a, b, 10, 7440.0, '7190.0')
                        cur, i = d.get(a, b, 1)
                        if i >= 0:
                            d.vals[i] = '1180'
                else:
                    if h in ('13F', '141', '145', '147', '148'):
                        d.replace_value(a, b, 10, 8280.0, '7780.0')
                    elif h == '146':
                        d.replace_value(a, b, 10, 9490.0, '9240.0')
                        cur, i = d.get(a, b, 1)
                        if i >= 0:
                            d.vals[i] = '2920'
            k = endb
            continue
        k = j
    else:
        k += 1
d.save()
print('done')
