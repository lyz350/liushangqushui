# -*- coding: utf-8 -*-
"""预览渲染（含尺寸块）：V2_01 总平面 DXF -> PNG（仅用于核对，非最终出图）。"""
import io
import sys
from PIL import Image, ImageDraw, ImageFont

SRC = sys.argv[1] if len(sys.argv) > 1 else r'D:\智慧空间项目2\v2_liushang_qushui\cad\V2_01_总平面_1to100.dxf'
OUT = sys.argv[2] if len(sys.argv) > 2 else r'D:\智慧空间项目2\v2_liushang_qushui\cad\V2_01_总平面_1to100.png'

raw = io.open(SRC, encoding='utf-8', errors='replace').read().splitlines()
pairs = []
for i in range(0, len(raw) - 1, 2):
    try:
        pairs.append((int(raw[i].strip()), raw[i + 1].rstrip()))
    except ValueError:
        pass


def gd(g, code, default=None):
    for c, v in g:
        if c == code:
            return v
    return default


def collect_entities(start, end):
    out = []
    cur = None
    for i in range(start, end):
        c, v = pairs[i]
        if c == 0:
            if cur:
                out.append(cur)
            cur = {'type': v, 'g': []}
        elif cur is not None:
            cur['g'].append((c, v))
    if cur:
        out.append(cur)
    return out


# section ranges
sec = {}
for i, (c, v) in enumerate(pairs):
    if c == 0 and v == 'SECTION':
        name = pairs[i + 1][1]
        j = i + 2
        while not (pairs[j][0] == 0 and pairs[j][1] == 'ENDSEC'):
            j += 1
        sec[name] = (i + 2, j)

ents = collect_entities(*sec['ENTITIES'])

# blocks
blocks = {}
b0, b1 = sec['BLOCKS']
cur_name = None
cur_start = None
i = b0
while i < b1:
    c, v = pairs[i]
    if c == 0 and v == 'BLOCK':
        j = i + 1
        cur_name = None
        while j < b1 and pairs[j][0] != 0:
            if pairs[j][0] == 2:
                cur_name = pairs[j][1]
            j += 1
        cur_start = j
    elif c == 0 and v == 'ENDBLK' and cur_name is not None:
        blocks[cur_name] = collect_entities(cur_start, i)
        cur_name = None
    i += 1

# collect coords for extents (entities + dim blocks)
xs, ys = [], []


def add_pts(t, g, tx=0.0, ty=0.0, k=1.0, depth=0):
    if t == 'LINE':
        for (cx, cy) in ((10, 20), (11, 21)):
            xs.append(tx + k * float(gd(g, cx, 0))); ys.append(ty + k * float(gd(g, cy, 0)))
    elif t == 'LWPOLYLINE':
        gx = [k * float(v) + tx for c, v in g if c == 10]
        gy = [k * float(v) + ty for c, v in g if c == 20]
        xs.extend(gx); ys.extend(gy)
    elif t == 'CIRCLE':
        cx = tx + k * float(gd(g, 10, 0)); cy = ty + k * float(gd(g, 20, 0)); r = k * float(gd(g, 40, 1))
        xs.extend([cx - r, cx + r]); ys.extend([cy - r, cy + r])
    elif t == 'TEXT':
        _x = tx + k * float(gd(g, 10, 0)); _y = ty + k * float(gd(g, 20, 0))
        _h = k * float(gd(g, 40, 2)); _s = gd(g, 1, '')
        xs.extend([_x, _x + len(_s) * _h * 0.95]); ys.append(_y)
    elif t == 'MTEXT':
        _x = tx + k * float(gd(g, 10, 0)); _y = ty + k * float(gd(g, 20, 0))
        _h = k * float(gd(g, 40, 2)); _s = gd(g, 1, '')
        xs.extend([_x, _x + len(_s) * _h * 0.95]); ys.append(_y)
    elif t == 'INSERT' and depth < 3:
        name = gd(g, 2, '')
        ix = tx + k * float(gd(g, 10, 0)); iy = ty + k * float(gd(g, 20, 0))
        s = k * float(gd(g, 41, 1))
        for e2 in blocks.get(name, []):
            add_pts(e2['type'], e2['g'], ix, iy, s, depth + 1)


for e in ents:
    if e['type'] == 'DIMENSION':
        bn = gd(e['g'], 2, '')
        for e2 in blocks.get(bn, []):
            add_pts(e2['type'], e2['g'])
    elif e['type'] in ('INSERT',):
        add_pts(e['type'], e['g'])
    else:
        add_pts(e['type'], e['g'])

x0, x1 = min(xs), max(xs)
y0, y1 = min(ys), max(ys)
W = 2400
scale = W / (x1 - x0)
H = int((y1 - y0) * scale) + 40
img = Image.new('RGB', (W, H), 'white')
dr = ImageDraw.Draw(img)

lay_color = {}
i = 0
while i < len(pairs):
    c, v = pairs[i]
    if c == 0 and v == 'LAYER':
        name = None; col = 7
        j = i + 1
        while j < len(pairs) and pairs[j][0] != 0:
            if pairs[j][0] == 2: name = pairs[j][1]
            elif pairs[j][0] == 62:
                try: col = abs(int(pairs[j][1]))
                except ValueError: pass
            j += 1
        if name: lay_color[name] = col
    i += 1
ACAD = {1: (200, 30, 30), 2: (180, 160, 0), 3: (30, 150, 60), 4: (0, 150, 160), 5: (40, 60, 200),
        6: (160, 0, 160), 7: (40, 40, 40), 8: (110, 110, 110), 9: (150, 150, 150)}
FONT = r'C:\Windows\Fonts\msyh.ttc'


def py(y):
    return 20 + (y1 - y) * scale


def draw_pts(t, g, tx=0.0, ty=0.0, k=1.0, depth=0):
    lay = gd(g, 8, '0')
    col = ACAD.get(lay_color.get(lay, 7), (60, 60, 60))
    if t == 'LINE':
        dr.line([(tx + k * float(gd(g, 10, 0)) - x0) * scale, py(ty + k * float(gd(g, 20, 0))),
                 (tx + k * float(gd(g, 11, 0)) - x0) * scale, py(ty + k * float(gd(g, 21, 0)))], fill=col)
    elif t == 'LWPOLYLINE':
        gx = [k * float(v) + tx for c, v in g if c == 10]
        gy = [k * float(v) + ty for c, v in g if c == 20]
        pts = [((x - x0) * scale, py(y)) for x, y in zip(gx, gy)]
        if len(pts) >= 2:
            dr.line(pts, fill=col)
    elif t == 'CIRCLE':
        cx = tx + k * float(gd(g, 10, 0)); cy = ty + k * float(gd(g, 20, 0)); r = k * float(gd(g, 40, 1))
        dr.ellipse([(cx - r - x0) * scale, py(cy + r), (cx + r - x0) * scale, py(cy - r)], outline=col)
    elif t in ('TEXT', 'MTEXT'):
        x = (tx + k * float(gd(g, 10, 0)) - x0) * scale
        y = py(ty + k * float(gd(g, 20, 0)))
        s = gd(g, 1, '')
        h = k * float(gd(g, 40, 2)) * scale
        f2 = ImageFont.truetype(FONT, max(9, int(h * 1.05)))
        dr.text((x, y - h), s, fill=col, font=f2, anchor='ls')
    elif t == 'INSERT' and depth < 3:
        name = gd(g, 2, '')
        ix = tx + k * float(gd(g, 10, 0)); iy = ty + k * float(gd(g, 20, 0))
        s = k * float(gd(g, 41, 1))
        for e2 in blocks.get(name, []):
            draw_pts(e2['type'], e2['g'], ix, iy, s, depth + 1)


for e in ents:
    if e['type'] == 'DIMENSION':
        bn = gd(e['g'], 2, '')
        for e2 in blocks.get(bn, []):
            draw_pts(e2['type'], e2['g'])
    elif e['type'] in ('INSERT',):
        draw_pts(e['type'], e['g'])
    else:
        draw_pts(e['type'], e['g'])

img.save(OUT)
print('saved', OUT, img.size)
