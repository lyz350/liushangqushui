# -*- coding: utf-8 -*-
import io
p = r'D:\智慧空间项目2\v2_liushang_qushui\cad\V2_01_总平面_1to100.dxf'
raw = io.open(p, encoding='utf-8', newline='').read().splitlines()
i = [k for k, l in enumerate(raw) if '循环 19柜' in l][0]
for k in range(i - 30, i + 12):
    if raw[k].strip() in ('20', '21') and raw[k + 1].strip() == '7410.0':
        raw[k + 1] = '7600.0'
io.open(p, 'w', encoding='utf-8', newline='').write('\n'.join(raw) + '\n')
print('label moved to y=7600')
