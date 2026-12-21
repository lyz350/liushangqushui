# -*- coding: utf-8 -*-
"""R12 | 主展柜（主礼器方庭）。取代 R10 三足樽（品丞 12-19：不再保留老师原形态）。

兼容说明：模块名 zun_display、入口 zun_parts() / clearances()、参数 SiteParameters.zun_x / zun_y
与命名视图 R10_1_Zun、渲染文件 r10_view1_zun.png 都沿用旧名，只为不打断既有接口；
部件名一律改为 MainShowcase_*，图文中不再称“三足樽”。尺寸见 liushang_core.MAIN_SHOWCASE。

构成（自下而上，全部为直线折面，只相贴不相嵌）：
  玄武岩（砚石）水下台基 2.60 × 1.00，落池底 -1.50，顶在水面下 0.05
  玄武岩台座 2.20 × 0.76（内收 0.20 / 0.12），出水 0.10
  暗钢底框 + 30 mm 方立柱 + 顶框，四面与顶面 10 mm 超白玻璃，外包 1.80 × 0.60 × 0.59，柜顶 -0.66
  柜内暖灰金山石内台 0.72 × 0.30 × 0.08，台上铸青铜方尊抽象体（足-腰-腹-颈-口，方截面放样，高 0.34）
  南顶框下 3000 K 线形灯
"""
from liushang_core import MAIN_SHOWCASE as M, ShowcaseTrackModel
from pavilion_detail import _box, _loft

PREFIX = "MainShowcase_"


def levels(p):
    """主要标高（绝对，m）。"""
    w = p.pool_water_z
    dais = w + M["dais_top_above_water"]
    base_top = dais + M["frame_base_h"]
    ring_bot = base_top + M["glass_h"]
    top = ring_bot + M["frame_top_h"]
    podium = base_top + M["podium_h"]
    return {"floor": p.pool_bottom_z, "base_top": w - M["base_top_below_water"], "dais_top": dais,
            "case_floor": base_top, "ring_bottom": ring_bot, "top": top, "podium_top": podium,
            "vessel_top": podium + M["vessel"][-1][0],
            # 主展品视觉中心：方尊腹部
            "exhibit_centre": podium + .5 * M["vessel"][-1][0]}


def footprints(p):
    """平面外包 {名: (x0, x1, y0, y1)}。"""
    x, y = p.zun_x, p.zun_y
    out = {}
    for key in ("base", "dais", "case", "podium"):
        hl, hd = .5 * M[key + "_l"], .5 * M[key + "_d"]
        out[key] = (x - hl, x + hl, y - hd, y + hd)
    return out


def zun_parts(p):
    """主展柜全部部件（RoofPart）。名称保留 zun_parts 以兼容旧调用。"""
    x, y = p.zun_x, p.zun_y
    lv, fp = levels(p), footprints(p)
    yield _box(PREFIX + "Plinth_Basalt", "inkstone", *fp["base"], lv["floor"], lv["base_top"])
    yield _box(PREFIX + "Plinth_Dais", "inkstone", *fp["dais"], lv["base_top"], lv["dais_top"])

    x0, x1, y0, y1 = fp["case"]
    f, t, g = M["frame_w"], M["glass_t"], M["glass_inset"]
    zb, z0, z1, zt = lv["dais_top"], lv["case_floor"], lv["ring_bottom"], lv["top"]
    yield _box(PREFIX + "Frame_Base", "steel_dark", x0, x1, y0, y1, zb, z0)
    for lbl, (a, b), (c, d) in (("SW", (x0, x0 + f), (y0, y0 + f)), ("SE", (x1 - f, x1), (y0, y0 + f)),
                                ("NW", (x0, x0 + f), (y1 - f, y1)), ("NE", (x1 - f, x1), (y1 - f, y1))):
        yield _box(PREFIX + "Frame_Post_" + lbl, "steel_dark", a, b, c, d, z0, z1)
    yield _box(PREFIX + "Frame_Top_South", "steel_dark", x0, x1, y0, y0 + f, z1, zt)
    yield _box(PREFIX + "Frame_Top_North", "steel_dark", x0, x1, y1 - f, y1, z1, zt)
    yield _box(PREFIX + "Frame_Top_West", "steel_dark", x0, x0 + f, y0 + f, y1 - f, z1, zt)
    yield _box(PREFIX + "Frame_Top_East", "steel_dark", x1 - f, x1, y0 + f, y1 - f, z1, zt)
    # 侧玻璃在立柱之间、退外皮 6 mm；顶玻璃嵌在顶框洞口内，面低于框顶 15 mm（防眩、便于擦拭排水）。
    yield _box(PREFIX + "Glass_South", "glass", x0 + f, x1 - f, y0 + g, y0 + g + t, z0, z1)
    yield _box(PREFIX + "Glass_North", "glass", x0 + f, x1 - f, y1 - g - t, y1 - g, z0, z1)
    yield _box(PREFIX + "Glass_West", "glass", x0 + g, x0 + g + t, y0 + f, y1 - f, z0, z1)
    yield _box(PREFIX + "Glass_East", "glass", x1 - g - t, x1 - g, y0 + f, y1 - f, z0, z1)
    yield _box(PREFIX + "Glass_Top", "glass", x0 + f, x1 - f, y0 + f, y1 - f, zt - .015 - t, zt - .015)
    # 线形灯挂在南顶框下、南玻璃内侧，向北斜照展品。
    yield _box(PREFIX + "LED_3000K", "led", x0 + f, x1 - f, y0 + g + t, y0 + f, z1 - .02, z1)

    yield _box(PREFIX + "Inner_Podium", "granite_bridge", *fp["podium"], z0, lv["podium_top"])
    zp = lv["podium_top"]
    loops = [[(x - r, y - r, zp + h), (x + r, y - r, zp + h), (x + r, y + r, zp + h), (x - r, y + r, zp + h)]
             for h, r in M["vessel"]]
    yield _loft(PREFIX + "Bronze_FangZun", "bronze_slip", loops)


def clearances(p):
    """主展柜到南池缘、北墙轨槽、浮柜扫掠包络与东端出水的净距（m）。"""
    tr = ShowcaseTrackModel(p)
    fp, lv = footprints(p), levels(p)
    bx0, bx1, by0, by1 = fp["base"]
    cx0, cx1, cy0, cy1 = fp["case"]
    moving_south = tr.showcase_y - .5 * p.showcase_depth_y
    return {
        "base_south_edge_m": round(by0 - p.pool_south_y, 4),
        "case_south_edge_m": round(cy0 - p.pool_south_y, 4),
        "base_to_trench_m": round(tr.trench_south_y - by1, 4),
        "base_to_moving_envelope_m": round(moving_south - by1, 4),
        "case_to_moving_envelope_m": round(moving_south - cy1, 4),
        "base_west_end_x": round(bx0, 4), "base_east_end_x": round(bx1, 4),
        "base_bottom_z": lv["floor"], "top_z": round(lv["top"], 4),
        "dais_above_water_m": round(lv["dais_top"] - p.pool_water_z, 4),
        "cascade_clear": bx1 < p.pool_length_x,
    }


# ---------------------------------------------------------------------------
# 出图共用的二维轮廓（平面 / 南北剖面），供 r10_graphics、export_cad_dxf、节点图使用
# ---------------------------------------------------------------------------
STYLE = {  # 构件 -> (填充色, 边线色)
    "base": ("#2b3036", "#14181c"), "dais": ("#3d444b", "#14181c"), "frame": ("#30363e", "#15191d"),
    "glass": ("#d9eef4", "#3f6f80"), "podium": ("#b0aaa0", "#6b665e"), "vessel": ("#8a6a3e", "#4e3a20"),
}


def plan_rects(p):
    """[(构件, (x0, x1, y0, y1))]，自下而上。"""
    fp = footprints(p)
    r = M["vessel"][-1][1]
    return [("base", fp["base"]), ("dais", fp["dais"]), ("frame", fp["case"]),
            ("glass", tuple(v + s * M["frame_w"] for v, s in zip(fp["case"], (1, -1, 1, -1)))),
            ("podium", fp["podium"]), ("vessel", (p.zun_x - r, p.zun_x + r, p.zun_y - r, p.zun_y + r))]


def section_yz(p):
    """南北剖面（过柜心，沿 y）：[(构件, [(y, z), ...] 闭合)]。"""
    lv, fp = levels(p), footprints(p)

    def rect(key, z0, z1):
        _, _, y0, y1 = fp[key]
        return [(y0, z0), (y1, z0), (y1, z1), (y0, z1)]

    y0, y1 = fp["case"][2], fp["case"][3]
    f = M["frame_w"]
    out = [("base", rect("base", lv["floor"], lv["base_top"])),
           ("dais", rect("dais", lv["base_top"], lv["dais_top"])),
           ("frame", rect("case", lv["dais_top"], lv["case_floor"])),
           ("glass", [(y0 + f, lv["case_floor"]), (y1 - f, lv["case_floor"]),
                      (y1 - f, lv["ring_bottom"]), (y0 + f, lv["ring_bottom"])]),
           ("frame", [(y0, lv["case_floor"]), (y0 + f, lv["case_floor"]), (y0 + f, lv["top"]), (y0, lv["top"])]),
           ("frame", [(y1 - f, lv["case_floor"]), (y1, lv["case_floor"]), (y1, lv["top"]), (y1 - f, lv["top"])]),
           ("glass", [(y0 + f, lv["top"] - .025), (y1 - f, lv["top"] - .025),
                      (y1 - f, lv["top"] - .015), (y0 + f, lv["top"] - .015)]),
           ("podium", rect("podium", lv["case_floor"], lv["podium_top"]))]
    prof = M["vessel"]
    zp, y = lv["podium_top"], p.zun_y
    out.append(("vessel", [(y + r, zp + h) for h, r in prof] + [(y - r, zp + h) for h, r in reversed(prof)]))
    return out
