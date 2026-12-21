"""把 GH GenerateHiResImage 输出的 "列;行.png" 瓦片拼成整图，写入 gh_captures/。

输出：
- gh_canvas_full.png / gh_canvas_half.png            整张画布
- group_<序号>_<英文短名>.png                         每个 GH_Group 一张（zoom=1.0，外扩 30 px）
- gh_groups_montage.png                               精选 4 组 2×2 拼图（每格带中文组名标题条）
"""

import glob
import json
import os
import re
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "gh_captures")
FONT_CANDIDATES = (r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf")
# 各组底色 (A,R,G,B)，与 build_gh_definition.COL 一致，用于把分组图裁到组范围
TINT = {
    "0_params": (255, 255, 236, 170), "0b_base": (200, 226, 232, 240), "1_L1_step": (190, 214, 214, 214),
    "2_L2_water": (170, 186, 222, 252), "3_L3_rail": (170, 254, 230, 180), "4_L4_elements": (170, 214, 236, 200),
    "5_L5_metrics": (150, 255, 200, 200), "6_L6_section": (150, 220, 210, 245), "7_out_ports": (200, 240, 240, 240),
}
# 精选拼图：L1 / L2 / L3 / L4，每格的中文短标题
MONTAGE = (
    ("1_L1_step", "L1  台阶基底 · 八区面积账本"),
    ("2_L2_water", "L2  曲水 · 三堰 · 隐藏回水"),
    ("3_L3_rail", "L3  XZ 闭环轨道 · 展柜"),
    ("4_L4_elements", "L4  东桥 · 踏步 · 阅读台 · 亭簇 · 西梯与升降平台"),
)


def stitch(files, out_path):
    tiles = {}
    for f in files:
        m = re.search(r"(\d+);(\d+)\.png$", f)
        if m and os.path.exists(f):
            tiles[(int(m.group(1)), int(m.group(2)))] = Image.open(f).convert("RGB")
    if not tiles:
        return None
    cols = max(c for c, _ in tiles) + 1
    rows = max(r for _, r in tiles) + 1
    widths = [tiles[(c, 0)].width for c in range(cols)]
    heights = [tiles[(0, r)].height for r in range(rows)]
    canvas = Image.new("RGB", (sum(widths), sum(heights)), "white")
    for (c, r), im in tiles.items():
        canvas.paste(im, (sum(widths[:c]), sum(heights[:r])))
    canvas.save(out_path, optimize=True)
    return canvas.size


def crop_to_group(path, key, argb=None, pad=(40, 70, 40, 40), tol=4):
    """GH 瓦片按 1000 px 取整并带出邻组：按组底色找出组框，再外扩 pad=(左,上,右,下) 裁切。
    底色未登记的组（如 0a / 1b / 4b）不裁切，保留拼好的整块。"""
    tint = argb or TINT.get(key)
    if tint is None:
        return Image.open(path).size
    a, r, g, b = tint
    target = np.array([round(c * a / 255.0 + 255 * (1 - a / 255.0)) for c in (r, g, b)])
    im = Image.open(path).convert("RGB")
    mask = (np.abs(np.asarray(im).astype(int) - target).max(axis=2) <= tol)
    m = Image.fromarray((mask * 255).astype("uint8")).filter(ImageFilter.MinFilter(15))
    box = m.getbbox()
    if box is None:
        return im.size
    x0, y0, x1, y1 = box[0] - 7 - pad[0], box[1] - 7 - pad[1], box[2] + 7 + pad[2], box[3] + 7 + pad[3]
    im.crop((max(0, x0), max(0, y0), min(im.width, x1), min(im.height, y1))).save(path, optimize=True)
    return Image.open(path).size


def _font(size):
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def montage(paths, out_path, cell=(1600, 1400), bar=72):
    """paths: [(png 路径, 标题)]，2 列 N 行；每格先缩放进 cell，上方加标题条。"""
    cols = 2
    rows = (len(paths) + cols - 1) // cols
    gap = 16
    W = cols * cell[0] + (cols + 1) * gap
    H = rows * (cell[1] + bar) + (rows + 1) * gap
    sheet = Image.new("RGB", (W, H), (245, 245, 245))
    dr = ImageDraw.Draw(sheet)
    f = _font(40)
    for i, (path, title) in enumerate(paths):
        r, c = divmod(i, cols)
        x0 = gap + c * (cell[0] + gap)
        y0 = gap + r * (cell[1] + bar + gap)
        dr.rectangle([x0, y0, x0 + cell[0], y0 + bar], fill=(40, 52, 64))
        dr.text((x0 + 22, y0 + bar // 2), title, fill=(255, 255, 255), font=f, anchor="lm")
        im = Image.open(path).convert("RGB")
        k = min(cell[0] / im.width, cell[1] / im.height)
        im = im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))), Image.LANCZOS)
        dr.rectangle([x0, y0 + bar, x0 + cell[0], y0 + bar + cell[1]], fill=(255, 255, 255))
        sheet.paste(im, (x0 + (cell[0] - im.width) // 2, y0 + bar + (cell[1] - im.height) // 2))
    sheet.save(out_path, optimize=True)
    return sheet.size


def main(report_path=os.path.join(HERE, "gh_build_report.json")):
    rep = json.load(open(report_path, encoding="utf-8"))
    cap = rep.get("canvas_capture", {})
    if not cap.get("ok"):
        print("no capture:", cap.get("reason"))
        return 1
    os.makedirs(OUT_DIR, exist_ok=True)
    for label, files in cap["files"].items():
        out = os.path.join(OUT_DIR, "gh_canvas_%s.png" % label)
        print(label, stitch(files, out), out)
    # 分组图：先清掉旧的，避免改名后残留
    for old in glob.glob(os.path.join(OUT_DIR, "group_*.png")):
        os.remove(old)
    made = {}
    for g in cap.get("groups", []):
        out = os.path.join(OUT_DIR, "group_%s.png" % g["key"])
        size = stitch(g.get("files", []), out)
        if size:
            size = crop_to_group(out, g["key"], g.get("argb"))
        print("group", g["key"], size, g.get("error", ""))
        if size:
            made[g["key"]] = out
    picks = [(made[k], t) for k, t in MONTAGE if k in made]
    if len(picks) >= 2:
        out = os.path.join(OUT_DIR, "gh_groups_montage.png")
        print("montage", montage(picks, out), out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
