"""cad_dxf_common.py - 「流觞曲水」V2 CAD 出图公共工具（ezdxf）。

所有几何从 liushang_core.SiteParameters 派生；本模块只提供：
- 图层 / 文字样式 / 标注样式初始化（按出图比例缩放字高）；
- 标高符号、图名、剖切符号、指北针等制图符号；
- 由八分区多边形派生的剖面地坪轮廓（任意 x 或 y 剖切）。

DXF 单位为毫米，局部原点 (0,0) 为场地西南角，对应 ABCD楼.dwg 世界坐标
(3059395, 1467738) mm；需与底图对位时整体平移该向量即可。
"""

import math
from dataclasses import dataclass
from typing import List, Optional, Tuple

import ezdxf
from ezdxf.enums import TextEntityAlignment

from liushang_core import (
    DualPeriodEvaluator,
    GroundElementsModel,
    ShowcaseTrackModel,
    SiteGeometryBuilder,
    SiteParameters,
    WaterLoopModel,
    build_default_comparison_schemes,
)

MM = 1000.0
WORLD_ORIGIN_MM = (3059395.0, 1467738.0)
# 跌水池两侧各留 0.10 m 侧墙净距：与 export_rhino_3dm.py 的 7.55~9.55 跌水池一致
CASCADE_SIDE_CLEAR_M = 0.0  # R10 堰净宽已含原两侧各 100 mm，颊墙另计

LAYERS = {
    "A-SITE": (8, "CONTINUOUS", 25),
    "A-ZONE": (9, "CONTINUOUS", 13),
    "A-STEP": (7, "CONTINUOUS", 50),
    "A-WATER": (5, "CONTINUOUS", 25),
    "A-WATER-HATCH": (151, "CONTINUOUS", 9),
    "A-HIDDEN": (6, "DASHED", 25),
    "A-RAIL": (30, "DASHDOT", 25),
    "A-SHOWCASE": (40, "CONTINUOUS", 25),
    "A-ELEM": (1, "CONTINUOUS", 35),
    "A-COL": (7, "CONTINUOUS", 35),
    "A-CUT": (7, "CONTINUOUS", 70),
    "A-CUT-HATCH": (8, "CONTINUOUS", 9),
    "A-PROJ": (8, "CONTINUOUS", 13),
    "A-DIM": (3, "CONTINUOUS", 13),
    "A-ELEV": (7, "CONTINUOUS", 13),
    "A-TEXT": (7, "CONTINUOUS", 18),
    "A-SYMB": (1, "CONTINUOUS", 25),
    "A-NOTE": (1, "DASHED", 25),
}


def recommended_params() -> SiteParameters:
    for name, params in build_default_comparison_schemes():
        if name.startswith("V2-A"):
            return params
    raise RuntimeError("未找到 V2-A 推荐方案参数")


@dataclass
class Model:
    p: SiteParameters
    site: SiteGeometryBuilder
    water: WaterLoopModel
    track: ShowcaseTrackModel
    ground: GroundElementsModel
    metrics: dict

    @classmethod
    def build(cls, p: Optional[SiteParameters] = None) -> "Model":
        p = p or recommended_params()
        site = SiteGeometryBuilder(p)
        return cls(
            p=p,
            site=site,
            water=WaterLoopModel(p, site),
            track=ShowcaseTrackModel(p),
            ground=GroundElementsModel(p),
            metrics=DualPeriodEvaluator(p).evaluate_all("V2-A"),
        )

    @property
    def cascade_band_y(self) -> Tuple[float, float]:
        half = 0.5 * self.p.weir_width_bw + CASCADE_SIDE_CLEAR_M
        return (self.p.cascade_center_y - half, self.p.cascade_center_y + half)

    @property
    def trench_floor_z(self) -> float:
        return self.p.pool_bottom_z - self.p.pool_trench_depth_m

    def zone_at(self, x: float, y: float):
        for zone in self.site.build_zones():
            if zone.contains_xy(x, y):
                return zone
        return None

    def surface_at(self, x: float, y: float) -> Tuple[float, Optional[float], str]:
        """返回 (地坪/池底标高, 水面标高或 None, 分区键)。"""
        p = self.p
        zone = self.zone_at(x, y)
        if zone is None:
            return 0.0, None, "outside"
        if zone.key == "pool":
            floor = self.trench_floor_z if y >= self.track.trench_south_y else p.pool_bottom_z
            return floor, p.pool_water_z, zone.key
        if zone.key == "tier3_channel":
            if p.south_margin <= y <= p.south_margin + p.channel_width_b and 6 <= x <= 33:
                import channel_banks
                rows = list(channel_banks.sections(p, p.channel_width_b))
                for a, b in zip(rows, rows[1:]):
                    if a[0] <= x <= b[0]:
                        u = (x-a[0])/(b[0]-a[0])
                        if y < a[1]*(1-u)+b[1]*u or y > a[2]*(1-u)+b[2]*u:
                            return .05, None, "bank_rock"
                        break
            elif x < 33-p.channel_width_b and y < self.cascade_band_y[0]:
                return .05, None, "east_shelf"
            return zone.elevation_z - p.channel_depth_h, zone.elevation_z, zone.key
        y0, y1 = self.cascade_band_y
        if zone.key in ("tier1_view", "tier2_view") and x > p.pool_length_x and y0 <= y <= y1:
            return zone.elevation_z - p.channel_depth_h, zone.elevation_z, zone.key + "_cascade"
        return zone.elevation_z, None, zone.key


def section_profile(model: Model, axis: str, cut: float, t0: float, t1: float):
    """沿剖切线采样分区边界，返回区段列表 [(t_start, t_end, floor_z, water_z, key)]。

    axis="x" 表示剖切线为 x=cut（南北向剖面，t 为 y）；axis="y" 表示 y=cut（东西向，t 为 x）。
    """
    breaks = {t0, t1}
    for zone in model.site.build_zones():
        for vx, vy in zone.vertices_xy:
            t = vy if axis == "x" else vx
            if t0 < t < t1:
                breaks.add(round(t, 6))
    if axis == "x":
        import channel_banks
        extra = [model.track.trench_south_y, *model.cascade_band_y]
        rows = list(channel_banks.sections(model.p, model.p.channel_width_b))
        for a, b in zip(rows, rows[1:]):
            if a[0] <= cut <= b[0]:
                u = (cut-a[0])/(b[0]-a[0])
                extra.extend(a[i]*(1-u)+b[i]*u for i in (1, 2))
                break
    else:
        extra = [33.-model.p.channel_width_b]
    for t in extra:
        if t0 < t < t1:
            breaks.add(round(t, 6))
    ts = sorted(breaks)
    segs = []
    for a, b in zip(ts[:-1], ts[1:]):
        mid = 0.5 * (a + b)
        x, y = (cut, mid) if axis == "x" else (mid, cut)
        floor, water, key = model.surface_at(x, y)
        if segs and segs[-1][2] == floor and segs[-1][3] == water and segs[-1][4] == key:
            segs[-1] = (segs[-1][0], b, floor, water, key)
        else:
            segs.append((a, b, floor, water, key))
    return segs


class Sheet:
    """一张图（或一组同比例图）的 DXF 文档与制图符号工具。"""

    def __init__(self, scale: int):
        self.scale = scale
        self.doc = ezdxf.new("R2018", setup=True)
        self.doc.header["$INSUNITS"] = 4  # mm
        self.doc.header["$LTSCALE"] = 10.0 * scale / 100.0
        self.msp = self.doc.modelspace()
        for name, (color, ltype, lw) in LAYERS.items():
            self.doc.layers.add(name, color=color, linetype=ltype, lineweight=lw)
        self.doc.styles.add("CN", font="simhei.ttf")
        self.dimstyle = f"V2_1TO{scale}"
        self.doc.dimstyles.new(self.dimstyle, dxfattribs={
            "dimtxsty": "CN", "dimtxt": 2.5, "dimscale": float(scale), "dimtsz": 1.0,
            "dimasz": 1.5, "dimexe": 1.25, "dimexo": 1.0, "dimgap": 0.8, "dimdec": 0,
            "dimlunit": 2, "dimclrd": 3, "dimclre": 3, "dimclrt": 7, "dimtad": 1,
            "dimtih": 0, "dimtoh": 0,
        })

    def h(self, paper_mm: float) -> float:
        """纸面字高（mm）→ 模型字高（mm）。"""
        return paper_mm * self.scale

    def text(self, s, x, y, paper_h=3.0, layer="A-TEXT", align=TextEntityAlignment.MIDDLE_CENTER,
             rot=0.0, color=None):
        s = str(s).replace("²", "2").replace("³", "3")
        attrs = {"layer": layer, "height": self.h(paper_h), "style": "CN", "rotation": rot}
        if color is not None:
            attrs["color"] = color
        self.msp.add_text(str(s), dxfattribs=attrs).set_placement((x, y), align=align)

    def poly(self, pts, layer, closed=False, **attrs):
        return self.msp.add_lwpolyline(pts, close=closed, dxfattribs={"layer": layer, **attrs})

    def rect(self, x0, y0, x1, y1, layer, **attrs):
        return self.poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], layer, closed=True, **attrs)

    def hatch(self, pts, layer, color, pattern=None, pscale=1.0, transparency=None):
        hatch = self.msp.add_hatch(color=color, dxfattribs={"layer": layer})
        if pattern:
            hatch.set_pattern_fill(pattern, scale=pscale * self.scale / 50.0)
        if transparency is not None:
            hatch.transparency = transparency
        hatch.paths.add_polyline_path(pts, is_closed=True)
        return hatch

    def dim(self, p1, p2, base, angle=0.0):
        d = self.msp.add_linear_dim(base=base, p1=p1, p2=p2, angle=angle, dimstyle=self.dimstyle,
                                    dxfattribs={"layer": "A-DIM"})
        d.render()

    def dim_chain(self, pts: List[float], fixed: float, offset: float, horizontal=True):
        for a, b in zip(pts[:-1], pts[1:]):
            if horizontal:
                self.dim((a, fixed), (b, fixed), (a, fixed + offset))
            else:
                self.dim((fixed, a), (fixed, b), (fixed + offset, a), angle=90)

    def elev_tag(self, x, y, z_m: float, flip=False, note=""):
        """建筑标高符号：倒三角 + 引线 + 三位小数标高（m）。"""
        s = self.h(3.0)
        sign = -1 if flip else 1
        tri = [(x, y), (x - 0.6 * s, y + sign * s), (x + 0.6 * s, y + sign * s)]
        self.poly(tri, "A-ELEV", closed=True)
        self.msp.add_line((x + 0.6 * s, y + sign * s), (x + 4.2 * s, y + sign * s),
                          dxfattribs={"layer": "A-ELEV"})
        label = "±0.000" if abs(z_m) < 5e-4 else f"{z_m:+.3f}"
        if note:
            label = f"{label} {note}"
        self.text(label, x + 0.8 * s, y + sign * s + 0.25 * s, 2.5, "A-ELEV",
                  TextEntityAlignment.BOTTOM_LEFT)

    def title(self, x, y, name, scale_label=None):
        self.text(name, x, y, 6.0, align=TextEntityAlignment.BOTTOM_LEFT)
        width = sum(1.0 if ord(ch) > 0x2E80 else 0.62 for ch in name) * self.h(6.0)
        self.msp.add_line((x, y - self.h(1.5)), (x + width, y - self.h(1.5)),
                          dxfattribs={"layer": "A-TEXT", "lineweight": 50})
        self.text("比例 " + (scale_label or f"1:{self.scale}"), x, y - self.h(3.0), 3.5,
                  align=TextEntityAlignment.TOP_LEFT)

    def scale_bar(self, x, y, meters=5):
        seg = MM
        for i in range(meters):
            x0 = x + i * seg
            pts = [(x0, y), (x0 + seg, y), (x0 + seg, y + self.h(1.5)), (x0, y + self.h(1.5))]
            if i % 2 == 0:
                self.hatch(pts, "A-SYMB", 7)
            self.poly(pts, "A-SYMB", closed=True)
        for i in range(0, meters + 1):
            self.text(str(i), x + i * seg, y - self.h(2.5), 2.2, "A-SYMB")
        self.text("m", x + meters * seg + self.h(3.0), y - self.h(2.5), 2.2, "A-SYMB")

    def north_arrow(self, x, y):
        r = self.h(7.0)
        self.msp.add_circle((x, y), r, dxfattribs={"layer": "A-SYMB"})
        arrow = [(x, y + r), (x - 0.35 * r, y - r), (x, y - 0.55 * r)]
        self.hatch(arrow, "A-SYMB", 7)
        self.poly([(x, y + r), (x + 0.35 * r, y - r), (x, y - 0.55 * r)], "A-SYMB", closed=True)
        self.text("N", x, y + r + self.h(3.0), 4.0, "A-SYMB")

    def section_mark(self, a, b, label, look=(0.0, 1.0)):
        """剖切符号：两端粗短线 + 看向箭头 + 编号。look 为看向的单位向量。"""
        L = self.h(6.0)
        for (px, py), sgn in ((a, 1), (b, -1)):
            dx, dy = b[0] - a[0], b[1] - a[1]
            n = math.hypot(dx, dy)
            ux, uy = dx / n * sgn, dy / n * sgn
            self.msp.add_line((px, py), (px + ux * L, py + uy * L),
                              dxfattribs={"layer": "A-SYMB", "lineweight": 70})
            lx, ly = look
            self.msp.add_line((px, py), (px + lx * 0.6 * L, py + ly * 0.6 * L),
                              dxfattribs={"layer": "A-SYMB", "lineweight": 35})
            self.text(label, px + lx * 1.2 * L - ux * 0.3 * L, py + ly * 1.2 * L - uy * 0.3 * L,
                      4.5, "A-SYMB")
        self.msp.add_line(a, b, dxfattribs={"layer": "A-SYMB", "linetype": "DASHDOT",
                                            "lineweight": 13})

    def save(self, path: str) -> str:
        # Strip padding in ezdxf's sample linetype descriptions before LF export.
        for style in self.doc.linetypes:
            style.dxf.description = style.dxf.description.rstrip()
        with open(path, "w", encoding="utf-8", newline="\n") as stream:
            self.doc.write(stream)
        return path


def m(v: float) -> float:
    return v * MM


def mp(pt) -> Tuple[float, float]:
    return (pt[0] * MM, pt[1] * MM)
