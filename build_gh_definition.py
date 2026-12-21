#! python3
# -*- coding: utf-8 -*-
"""build_gh_definition.py - 在 Rhino 8 内生成「流觞曲水」原生电池组 Grasshopper 定义。

运行方式（Rhino 8 命令行）：
    _-RunPythonScript "<本目录>\\build_gh_definition.py"
或由 run_gh_build.ps1 无人值守启动。脚本会：
1. 用原生电池（Number Slider / Panel / Series / Range / Graph Mapper / Loft / Extrude /
   Divide Curve / Area / Evaluate Length / Rectangle / Ruled Surface / Brep|Plane …）连线表达
   L1 台阶、L2 曲水与三堰、L3 XZ 闭环轨道与展柜、L4 东桥 / 踏步 / 西楼梯与升降平台 / 亭 / 竹简阅读台（S1；boards 方案为诗牌）、L6 剖切；
2. 两个 Python 3 电池：L5 调用 liushang_core 做水力、运动学、账本与冲突校验；
   L4b 调用 pavilion_detail 生成西南亭簇的双曲隆起屋盖与构造细部（Brep 优先，失败退回 Mesh），
   亭数由 L1b 原生联动的实际亭数驱动；L4 原模板盒保留为隐藏占位，供人流联动校验；
3. 求解后比对原生电池结果与 liushang_core（单一真源），执行 3 组参数扫掠并截图；
4. 保存 liushang_qushui_v2_native.gh / .ghx 与 gh_build_report.json。

滑杆默认值与场地基准全部在生成时从 SiteParameters 读取。
"""

import json
import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import System  # noqa: E402
import System.Drawing as SD  # noqa: E402
import Rhino  # noqa: E402

GH_PLUGIN = Rhino.RhinoApp.GetPlugInObject("Grasshopper")
GH_PLUGIN.RunHeadless()
import Grasshopper  # noqa: E402
from Grasshopper.Kernel import GH_Document, GH_DocumentIO, GH_ParameterSide  # noqa: E402
from Grasshopper.Kernel.Special import GH_Group, GH_NumberSlider, GH_Panel, GH_Scribble  # noqa: E402
from Grasshopper.Kernel import Types as GT  # noqa: E402

from Grasshopper.Kernel.Data import GH_Path  # noqa: E402
import GH_IO  # noqa: E402

import liushang_core as lc  # noqa: E402
import pavilion_detail as pdet  # noqa: E402

OUT_GH = os.path.join(HERE, "liushang_qushui_v2_native.gh")
OUT_GHX = os.path.join(HERE, "liushang_qushui_v2_native.ghx")
OUT_REPORT = os.path.join(HERE, "gh_build_report.json")
SHOT_DIR = os.path.join(HERE, "gh_captures")
# GH 图片导出不认中文路径，先写到 ASCII 临时目录，再由 run_gh_build.ps1 拷回 gh_captures/
CAPTURE_TMP = os.path.join(os.environ.get("LOCALAPPDATA", HERE), "Temp", "opencode", "gh_build", "captures")
LOG = []

G = {
    "slider": "57da07bd-ecab-415d-9d86-af36d7073abc",
    "panel": "59e0b89a-e487-49f8-bab8-b5bab16be14c",
    "series": "e64c5fb1-845c-4ab1-8911-5f338516ba67",
    "range": "9445ca40-cc73-4861-a455-146308676855",
    "graph": "bc984576-7aa6-491f-a91d-e444c33675a7",
    "loft": "a7a41d0a-2188-4f7a-82cc-1a2c4e4ec850",
    "extrude": "962034e9-cc27-4394-afc4-5c16e3447cf9",
    "divide": "2162e72e-72fc-4bf8-9459-d4d82fa8aa14",
    "area": "86b28a7e-94d9-4791-8306-e13e10d5f8d5",
    "evallen": "6b021f56-b194-4210-b9a1-6cef3b7d0848",
    "pt": "3581f42a-9592-4549-bd6b-1c0fc39d067b",
    "pline": "71b5b089-500a-4ea6-81c5-2f960441a0e8",
    "line": "4c4e56eb-2f04-43f9-95a3-cc46a14f495a",
    "rect": "d93100b6-d50b-40b2-831a-814659dc38e3",
    "rect2pt": "575660b1-8c79-4b8d-9222-7ab4a6ddb359",
    "boundary": "d51e9b65-aa4e-4fd6-976c-cef35d421d05",
    "ruled": "6e5de495-ba76-42d0-9985-a5c265e9aeca",
    "offset": "1a38d325-98de-455c-93f1-bca431bc1243",
    "add": "a0d62394-a118-422d-abb3-6af115c75b25",
    "sub": "9c007a04-d0d9-48e4-9da3-9ba142bc4d46",
    "mul": "ce46b74e-00c9-43c4-805a-193b69ea4a11",
    "div": "9c85271f-89fa-4e9f-9f4a-d75802120ccc",
    "neg": "a3371040-e552-4bc8-b0ff-10a840258e88",
    "round": "a50c4a3b-0177-4c91-8556-db95de6c56c8",
    "mod": "431bc610-8ae1-4090-b217-1a9d9c519fe2",
    "larger": "30d58600-1aab-42db-80a3-f1ea6c4269a0",
    "smaller": "ae840986-cade-4e5a-96b0-570f007d4fc0",
    "massadd": "5b850221-b527-4bd6-8c62-e94168cd6efa",
    "remap": "2fcc2743-8339-4cdf-a046-a1f17439191d",
    "bounds": "f44b92b0-3b5b-493a-86f4-fd7408c3daf3",
    "domain": "d1a28e95-cf96-4936-bf34-8bf142d731bf",
    "unitx": "79f9fbb3-8f1d-4d9a-88a9-f7961b1012cd",
    "unity": "d3d195ea-2d59-4ffa-90b1-8b7ff3369f69",
    "unitz": "9103c240-a6a9-4223-9b42-dbd19bf38e2b",
    "move": "e9eb1dcf-92f6-4d4d-84ae-96222d60f56b",
    "plane": "bc3e379e-7206-4e7b-b63a-ff61f4b38a3e",
    "cbox": "28061aae-04fb-4cb5-ac45-16f3b66bc0a4",
    "dbox": "79aa7f47-397c-4d3f-9761-aaf421bb7f5f",
    "decpt": "9abae6b7-fa1d-448c-9209-4a8155345841",
    "dispatch": "d8332545-21b2-4716-96e3-8559a9876e17",
    "preview": "537b0419-bbc2-4ff4-bf08-afe526367b2c",
    "section": "4fe828e8-fa95-4cc5-9a8c-c33856ecc783",
    "cull": "501aecbb-c191-4d13-83d6-7ee32445ac50",
    "shift": "4fdfe351-6c07-47ce-9fb9-be027fb62186",
    "item": "59daf374-bc21-4a5e-8282-5504fb7ae9ae",
    "merge": "3cadddef-1e2b-4c09-9390-0e8f78f7609f",
    "length": "c75b62fa-0a33-4da7-a5bd-03fd0068fd93",
    "swatch": "9c53bac0-ba66-40bd-8154-ce9829b9db1a",
    "py3": "719467e6-7cf5-4848-99b0-c5dd57e5442c",
    "arcsed": "9d2583dd-6cf5-497c-8c40-c9a290598396",
    "join": "8073a420-6bec-49e3-9b18-367f6fd76ac3",
    "listlen": "1817fd29-20ae-4503-b542-f0fb651e67d7",
    "gate_and": "040f195d-0b4e-4fe0-901f-fedb2fd3db15",
    "vec": "56b92eab-d121-43f7-94d3-6cd8f0ddead8",
    "interp": "2b2a4145-3dff-41d4-a8de-1ea9d29eef33",
    "ccp": "2dc44b22-b1dd-460a-a704-6462d6e91096",
    "seam": "42ad8dc1-b0c0-40df-91f5-2c46e589e6c2",
    "max": "0d1e2027-f153-460d-84c0-f9af431b08cb",
    "min": "57308b30-772d-4919-ac67-e86c18f3a996",
    "pi": "0d2ccfb3-9d41-4759-9452-da6a522c3eaa",
    "p_curve": "d5967b9f-e8ee-436b-a8ad-29fdcecf32d5",
    "p_brep": "919e146f-30ae-4aae-be34-4d72f555e7da",
    "p_geom": "ac2bc2cb-70fb-4dd5-9c78-7e1ea97fe278",
    "p_text": "3ede854e-c753-40eb-84cb-b48008f14fd4",
    "p_num": "3e8ca6be-fda8-4aaf-b5c0-3c54c8bb7312",
}


def impl(obj):
    """Python.NET 返回接口类型时取出具体实现（PersistentData 等成员只在实现类上）。"""
    return getattr(obj, "__implementation__", obj)


class Builder:
    """在 GH_Document 上放电池、连线、分组的最小工具集。"""

    def __init__(self):
        self.doc = GH_Document()
        self.server = Grasshopper.Instances.ComponentServer
        self.objects = []
        self.wires = 0
        self.row_x = {}
        if "min" not in G:
            for proxy in self.server.ObjectProxies:
                desc = proxy.Desc
                if (not getattr(proxy, "Obsolete", False)
                        and desc.Name == "Minimum"
                        and "math" in str(desc.Category).lower()):
                    G["min"] = str(proxy.Guid)
                    LOG.append("Resolved Minimum GUID: %s" % G["min"])
                    break

    def next_x(self, pad=220.0):
        """下一组的起始 x = 已有电池最右端 + pad（组按 L1→L6 自左向右排开）。"""
        if not self.objects:
            return 0.0
        return max(o.Attributes.Pivot.X for o in self.objects) + 230.0 + pad

    def emit(self, key, nick=None, x=0.0, y=0.0):
        obj = impl(self.server.EmitObject(System.Guid(G[key])))
        if obj is None:
            raise RuntimeError("无法创建电池 " + key)
        obj.CreateAttributes()
        if nick:
            obj.NickName = nick
        obj.Attributes.Pivot = SD.PointF(float(x), float(y))
        self.doc.AddObject(obj, False)
        self.objects.append(obj)
        return obj

    def slider(self, nick, lo, hi, val, decimals=2, x=0.0, y=0.0, locked=False):
        s = GH_NumberSlider()
        s.CreateAttributes()
        s.NickName = nick
        s.Name = nick
        s.Slider.Minimum = System.Decimal(lo)
        s.Slider.Maximum = System.Decimal(hi)
        s.Slider.DecimalPlaces = decimals
        if decimals == 0:
            s.Slider.Type = Grasshopper.GUI.Base.GH_SliderAccuracy.Integer
        s.SetSliderValue(System.Decimal(val))
        s.Attributes.Pivot = SD.PointF(float(x), float(y))
        # 锁定对象在 GH 中不参与求解，基准滑杆只用分组底色与说明面板标示“勿改”
        self.doc.AddObject(s, False)
        self.objects.append(s)
        return s

    def panel(self, text, nick="", x=0.0, y=0.0, w=160.0, h=40.0, multiline=False, colour=None):
        p = GH_Panel()
        p.CreateAttributes()
        p.NickName = nick
        p.UserText = text
        p.Properties.Multiline = multiline
        if colour is not None:
            p.Properties.Colour = colour
        p.Attributes.Bounds = SD.RectangleF(float(x), float(y), float(w), float(h))
        p.Attributes.Pivot = SD.PointF(float(x), float(y))
        self.doc.AddObject(p, False)
        self.objects.append(p)
        return p

    def scribble(self, text, x, y, size=30.0):
        s = GH_Scribble()
        s.CreateAttributes()
        s.Text = text
        s.Font = SD.Font("Microsoft YaHei", float(size), SD.FontStyle.Bold)
        s.Attributes.Pivot = SD.PointF(float(x), float(y))
        self.doc.AddObject(s, False)
        self.objects.append(s)
        return s

    @staticmethod
    def _find(params, key):
        if isinstance(key, int):
            return impl(params[key])
        for p in params:
            if p.NickName == key or p.Name == key:
                return impl(p)
        for p in params:
            if p.NickName.lower() == key.lower() or p.Name.lower() == key.lower():
                return impl(p)
        raise KeyError("找不到端口 %s，可用：%s" % (key, [q.NickName for q in params]))

    def out(self, obj, key=0):
        if hasattr(obj, "Params"):
            return self._find(obj.Params.Output, key)
        return obj

    def inp(self, obj, key=0):
        if hasattr(obj, "Params"):
            return self._find(obj.Params.Input, key)
        return obj

    def wire(self, src, dst, src_key=0, dst_key=0, graft=False):
        s = src if not hasattr(src, "Params") else self.out(src, src_key)
        d = dst if not hasattr(dst, "Params") else self.inp(dst, dst_key)
        d.AddSource(s)
        if graft:
            d.DataMapping = Grasshopper.Kernel.GH_DataMapping.Graft
        self.wires += 1
        return d

    def const(self, obj, key, values):
        param = self.inp(obj, key)
        param.PersistentData.Clear()
        tname = param.TypeName.lower()
        for v in values if isinstance(values, (list, tuple)) else [values]:
            if "integer" in tname:
                param.PersistentData.Append(GT.GH_Integer(int(v)))
            elif "boolean" in tname:
                param.PersistentData.Append(GT.GH_Boolean(bool(v)))
            elif "domain" in tname or "interval" in tname:
                param.PersistentData.Append(GT.GH_Interval(Rhino.Geometry.Interval(0.0, float(v))))
            else:
                param.PersistentData.Append(GT.GH_Number(float(v)))
        return param

    def flat_inputs(self, comp):
        for prm in comp.Params.Input:
            impl(prm).DataMapping = Grasshopper.Kernel.GH_DataMapping.Flatten

    def add_inputs(self, comp, n_total):
        while comp.Params.Input.Count < n_total:
            idx = comp.Params.Input.Count
            p = impl(comp.CreateParameter(GH_ParameterSide.Input, idx))
            comp.Params.RegisterInputParam(p, idx)
        comp.VariableParameterMaintenance()
        comp.Params.OnParametersChanged()
        self.flat_inputs(comp)

    def group(self, title, members, argb):
        g = GH_Group()
        g.CreateAttributes()
        g.NickName = title
        g.Colour = SD.Color.FromArgb(*argb)
        self.doc.AddObject(g, False)
        for m in members:
            g.AddObject(m.InstanceGuid)
        g.ExpireCaches()
        return g

    def feed(self, comp, inkey, src):
        if src is None:
            return
        if isinstance(src, (int, float)) or (isinstance(src, list) and src and isinstance(src[0], (int, float))):
            self.const(comp, inkey, src)
        elif isinstance(src, tuple):
            self.wire(src[0], comp, src[1], inkey)
        else:
            self.wire(src, comp, 0, inkey)

    def c(self, key, nick, pos, graft=(), flatten=(), **ins):
        comp = self.emit(key, nick, pos[0], pos[1])
        for k, v in ins.items():
            self.feed(comp, k, v)
        for k in graft:
            self.inp(comp, k).DataMapping = Grasshopper.Kernel.GH_DataMapping.Graft
        for k in flatten:
            self.inp(comp, k).DataMapping = Grasshopper.Kernel.GH_DataMapping.Flatten
        return comp

    def terminal(self, key, nick, src, pos, flatten=False):
        prm = self.emit(key, nick, pos[0], pos[1])
        prm.Name = nick
        for s in src if isinstance(src, list) else [src]:
            self.feed(prm, 0, s)
        if flatten:
            prm.DataMapping = Grasshopper.Kernel.GH_DataMapping.Flatten
        return prm


class Lay:
    """组内电池自动排布：自上而下，满 rows 行换列。"""

    def __init__(self, x0, y0, rows=9, dx=270.0, dy=70.0):
        self.x0, self.y0, self.rows, self.dx, self.dy = x0, y0, rows, dx, dy
        self.i = 0

    def __call__(self):
        col, row = divmod(self.i, self.rows)
        self.i += 1
        return (self.x0 + col * self.dx, self.y0 + row * self.dy)

    def newcol(self):
        self.i = (self.i // self.rows + (1 if self.i % self.rows else 0)) * self.rows


def default_params():
    for name, params in lc.build_default_comparison_schemes():
        if name.startswith("V2-A"):
            return params
    raise RuntimeError("缺少 V2-A 参数")


COL = {
    "master": (255, 255, 212, 148),
    "input": (255, 255, 236, 170),
    "base": (200, 226, 232, 240),
    "L1": (190, 214, 214, 214),
    "L1b": (180, 255, 224, 178),
    "L2": (170, 186, 222, 252),
    "L3": (170, 254, 230, 180),
    "L4": (170, 214, 236, 200),
    "L4b": (170, 236, 222, 196),
    "L5": (150, 255, 200, 200),
    "L6": (150, 220, 210, 245),
    "out": (200, 240, 240, 240),
}


def build(b):
    """在 Builder b 上搭建完整定义，返回 (输出端字典, 校验面板字典, 滑杆字典)。"""
    p = default_params()
    groups = []
    S = {}

    # ---------------- 0a. 主控人流输入（第一版全局联动） ----------------
    S["PeakFlow10Min"] = b.slider("PeakFlow10Min", 60, 600, p.peak_flow_10min, 0, 0, -220)
    master_note = b.panel(
        "主控滑杆：课间 10 分钟高峰到访人数（基准 165 人，范围 60..600）。\n"
        "拖动此滑杆同步驱动石桥宽度与跌水避让位置、西端踏步宽度、第三级干踏面（有效渠宽）与西南亭数。\n"
        "场景假设（可在 SiteParameters 校准）：东入口分流 %.0f%%｜驻足 %.0f%%｜停留 %.0fs｜峰值×%.1f｜\n"
        "桥通行 %.0f 人/min/m + %.2fm 退让（上限 %.2fm）｜舒适观展 %.2f m²/人｜亭遮蔽 %.0f%%×%.2f m²/人。"
        % (p.east_entry_share * 100.0, p.dwell_share * 100.0, p.peak_dwell_sec, p.peak_burst_factor,
           p.bridge_unit_flow_pmm, p.bridge_edge_buffer_m, p.bridge_max_width_m,
           p.target_viewing_m2_per_person, p.pavilion_shelter_share * 100.0, p.pavilion_area_per_person_m2),
        "场景假设（可查可校）", 0, -165, w=410, h=96, multiline=True,
    )
    groups.append(("0a 主控人流输入（第一版全局联动 · 拖此滑杆联动全图）", [S["PeakFlow10Min"], master_note], COL["master"]))

    # ---------------- 0. 可调输入（AGENTS.md 规定端口名） ----------------
    lay = Lay(0, 0, rows=14, dy=46)
    spec = [
        ("ChannelWidth", 0.8, 2.0, p.channel_width_b, 2),
        ("ChannelDepth", 0.08, 0.25, p.channel_depth_h, 2),
        ("PumpFlowM3H", 100, 300, p.pump_flow_m3s * 3600.0, 0),
        ("RailLength", 18.0, 23.5, p.rail_length_m, 2),
        ("HeightUp", 0.4, 0.8, p.height_up_m, 2),
        ("DepthDown", 0.4, 0.8, p.depth_down_m, 2),
        ("ArmLength", 0.3, 3.7, p.arm_length_m, 2),
        ("ShowcaseSpacing", 1.5, 3.0, p.showcase_spacing_m, 2),
        ("ShowcaseSpeed", 0.03, 0.10, p.showcase_speed_mps, 3),
        ("BridgeCenterX", 29.0, 32.0, p.bridge_center_x, 2),
        ("BridgeCenterY", 6.0, 8.6, p.bridge_center_y, 2),
        ("BridgeDeckZ", 0.0, 0.6, p.bridge_deck_z, 2),
        ("PavilionCount", 3, 5, p.pavilion_count, 0),
        ("CurvedBanks", 0, 1, int(p.curved_banks), 0),
        ("BankProjection", 0.0, 1.0, p.bank_projection_m, 2),
        ("EnvironmentNoise", 45., 75., p.environment_noise_dba, 1),
        ("ToothPlate", 0, 1, int(p.tooth_plate_enabled), 0),
        ("TimeSec", 0, 1200, 0, 0),
    ]
    # L4b 亭簇深化：pavilion_detail.ShellRoofParameters 的默认值与取值范围
    sp = pdet.ShellRoofParameters()
    spec += [
        ("ShellCrownRatio", 0.0, 0.20, sp.crown_ratio, 2),
        ("ShellPeakU", 0.30, 0.70, sp.peak_u, 2),
        ("ShellPeakV", 0.30, 0.70, sp.peak_v, 2),
        ("ShellRibSpacingM", 0.15, 0.40, sp.rib_spacing_m, 2),
        ("ShellSkylightPattern", 0, 2, sp.skylight_pattern, 0),
        ("ShellSkylightLength", 0.20, 0.60, sp.skylight_length_ratio, 2),
    ]
    for nick, lo, hi, val, dec in spec:
        S[nick] = b.slider(nick, lo, hi, val, dec, *lay())
    groups.append(("0 可调参数（滑杆 = GH 端口名）", [S[k] for k, *_ in spec], COL["input"]))

    # ---------------- 0b. 场地基准（锁定，生成时读自 SiteParameters） ----------------
    lay = Lay(0, 700, rows=12, dy=46)
    base = [
        ("SiteLength", p.site_length_x), ("SiteDepth", p.site_depth_y), ("ColonnadeY", p.colonnade_face_y),
        ("SouthMargin", p.south_margin), ("StepWidthS", p.step_width_south), ("StepWidthE", p.step_width_east),
        ("PoolLength", p.pool_length_x), ("PoolSouthY", p.pool_south_y), ("TotalDrop", p.total_drop_m),
        ("PoolWaterZ", p.pool_water_z), ("PoolBottomZ", p.pool_bottom_z), ("TrenchDepth", p.pool_trench_depth_m),
        ("CascadeY", p.cascade_center_y), ("WeirWidth", p.weir_width_bw), ("BridgeSpan", p.bridge_span_x_m),
        ("BridgeWidth", p.bridge_width_m), ("BridgeThick", p.bridge_thickness_m), ("CaseW", p.showcase_width_x),
        ("CaseD", p.showcase_depth_y), ("CaseH", p.showcase_height_z),
    ]
    B = {}
    for nick, val in base:
        lo, hi = min(val, 0.0) - 1.0, max(val, 0.0) + 1.0
        B[nick] = b.slider(nick, lo, hi, val, 2, *lay(), locked=True)
    # 曲水点位 ③④⑤ 与暗道折点在 liushang_core 中为点位图标定值，这里同样锁定读取
    wps = lc.WaterLoopModel(p, lc.SiteGeometryBuilder(p)).get_waypoints()
    hid = lc.WaterLoopModel(p, lc.SiteGeometryBuilder(p)).get_hidden_return_polyline()
    extra = [("P3_Y", wps["P3"].y), ("P4_Y", wps["P4"].y), ("P5_X", wps["P5"].x), ("P5_Y", wps["P5"].y),
             ("RailWallY", p.rail_wall_y), ("BoardH", p.board_height_m), ("BoardL", p.board_length_m),
             ("NEBasinY", p.ne_basin_south_y),
             # R11/R12：L 型支架垂距——导轨 / 链轮 / 滑车环路比展柜环路整体低 bracket_drop_m
             ("BracketDrop", p.bracket_drop_m)]
    for nick, val in extra:
        lo, hi = min(val, 0.0) - 1.0, max(val, 0.0) + 1.0
        B[nick] = b.slider(nick, lo, hi, val, 2, *lay(), locked=True)
    B["_hidden"] = [(q.x, q.y, q.z) for q in hid[1:-1]]
    B["_pav"] = lc.GroundElementsModel(lc.SiteParameters(pavilion_count=5)).build_pavilions()
    _gm_ws = lc.GroundElementsModel(p)
    B["_wstair"] = _gm_ws.build_west_stair_segments()          # 顶平台 + 梯段包络（占地扣除）
    B["_wstair_solids"] = [B["_wstair"][0]] + _gm_ws.build_west_stair_steps()  # 出图实体
    B["_wstair_design"] = _gm_ws.west_stair_design()
    B["_wstair_guards"] = _gm_ws.build_west_stair_guards()
    _sb0 = lc.SiteGeometryBuilder(p)
    _gm0 = lc.GroundElementsModel(p)
    _vz0 = [z for z in _sb0.build_zones() if z.category == "viewing"]
    _basin0 = [_gm0.build_ne_mirror_basin()] if p.ne_basin_enabled else []
    # R5：固定占地 = 西楼梯 + 升降平台井道 + 竹简阅读台（与 liushang_core.fixed_viewing_occupiers 同源）
    B["_fixed_viewing_occ"] = _sb0._occupied_zone_area(_vz0, _gm0.fixed_viewing_occupiers() + _basin0)
    B["_lift"] = _gm0.build_west_lift()
    B["_lift_parts"] = _gm0.build_west_lift_parts()
    B["_lectern_mode"] = p.lectern_scheme in ("S1", "S2")
    B["_pav_cum"] = [
        sum((pv.xmax - pv.xmin) * (pv.ymax - pv.ymin) for pv in B["_pav"][:cnt])
        for cnt in (3, 4, 5)
    ]
    B["_corridor_max_w"] = max(
        p.bridge_width_m,
        min(p.bridge_max_width_m, p.bridge_north_limit_y - p.bridge_south_limit_y),
    )
    B["_ref_auto_pav"] = p.resolve_crowd_flow().auto_pavilion_count
    note = b.panel("锁定基准：固定标高 0.00/-0.50/-1.00、水面 -1.35、池底 -1.50；"
                   "原点=场地西南角=DWG(3059395,1467738)mm。改这些值须同步 SiteParameters 并重跑测试。",
                   x=0, y=650, w=380, h=42, multiline=True)
    members = [v for k, v in B.items() if not k.startswith("_")] + [note]
    groups.append(("0b 场地基准（锁定 · SiteParameters）", members, COL["base"]))
    return p, S, B, groups


def n2(b, lay, op, nick, A, B_):
    return b.c(op, nick, lay(), A=A, B=B_)


def build_l1_l2(b, S, B, groups):
    """L1 台阶基底与八区面积账本；L2 曲水、三堰与隐藏回水。返回后续层要用的句柄。"""
    H = {}
    lay = Lay(b.next_x(), 0, rows=11)
    m = []
    k = b.c("series", "k=0..3 (E3→E0)", lay(), S=0, N=1, C=4); m.append(k)
    drop3 = n2(b, lay, "div", "每级落差 Δz", B["TotalDrop"], 3.0); m.append(drop3)
    ky = n2(b, lay, "mul", "k·tw 西端 x", k, B["StepWidthS"]); m.append(ky)
    y_e = n2(b, lay, "sub", "南向边线 y", B["PoolSouthY"], ky); m.append(y_e)
    kx = n2(b, lay, "mul", "k·twx", k, B["StepWidthE"]); m.append(kx)
    x_e = n2(b, lay, "add", "东折点 x", B["PoolLength"], kx); m.append(x_e)
    pa = b.c("pt", "西端点", lay(), X=ky, Y=y_e); m.append(pa)
    pb = b.c("pt", "东折点 B", lay(), X=x_e, Y=y_e); m.append(pb)
    pc = b.c("pt", "北端点", lay(), X=x_e, Y=B["ColonnadeY"]); m.append(pc)
    mg = b.emit("merge", "按 k 分支合并", *lay()); b.add_inputs(mg, 3); m.append(mg)
    for i, src in enumerate((pa, pb, pc)):
        b.wire(src, mg, 0, i)
        mg.Params.Input[i].DataMapping = Grasshopper.Kernel.GH_DataMapping.Graft
    pl = b.c("pline", "E3..E0 L 形折线", lay(), V=mg); m.append(pl)
    lay.newcol()
    e3e1 = b.c("cull", "取 E3,E2,E1", lay(), flatten=("L",), L=pl, I=3); m.append(e3e1)
    e2e0 = b.c("shift", "取 E2,E1,E0", lay(), flatten=("L",), L=pl, S=1, W=0); m.append(e2e0)
    b.const(e2e0, "W", [0])
    ruled = b.c("ruled", "相邻边线放样=三级踏面", lay(), A=e3e1, B=e2e0); m.append(ruled)
    zs0 = n2(b, lay, "mul", "-2Δz", drop3, -2.0); m.append(zs0)
    zs = b.c("series", "踏面标高 -1.00/-0.50/0.00", lay(), S=zs0, N=drop3, C=3); m.append(zs)
    uz = b.c("unitz", "Z 向量", lay(), F=zs); m.append(uz)
    tiers = b.c("move", "踏面落到标高", lay(), G=ruled, T=uz); m.append(tiers)
    edges = b.c("move", "边线落到标高", lay(), G=e3e1, T=uz); m.append(edges)
    negd = b.c("neg", "-Δz", lay(), x=drop3); m.append(negd)
    uzd = b.c("unitz", "立面方向", lay(), F=negd); m.append(uzd)
    risers = b.c("extrude", "Extrude 台阶立面", lay(), B=edges, D=uzd); m.append(risers)
    lay.newcol()
    origin = b.emit("pt", "原点", *lay()); m.append(origin)
    p_pool_a = b.c("pt", "水池 SW", lay(), Y=B["PoolSouthY"]); m.append(p_pool_a)
    p_pool_b = b.c("pt", "水池 NE", lay(), X=B["PoolLength"], Y=B["ColonnadeY"]); m.append(p_pool_b)
    p_col_a = b.c("pt", "檐廊 SW", lay(), Y=B["ColonnadeY"]); m.append(p_col_a)
    p_col_b = b.c("pt", "檐廊 NE", lay(), X=B["SiteLength"], Y=B["SiteDepth"]); m.append(p_col_b)
    p_se_b = b.c("pt", "南边缘 NE", lay(), X=B["SiteLength"], Y=B["SouthMargin"]); m.append(p_se_b)
    e0x = b.c("item", "E0 东折点 x", lay(), L=x_e, i=3); m.append(e0x)
    p_ee_a = b.c("pt", "东边缘 SW", lay(), X=e0x, Y=B["SouthMargin"]); m.append(p_ee_a)
    p_ee_b = b.c("pt", "东边缘 NE", lay(), X=B["SiteLength"], Y=B["ColonnadeY"]); m.append(p_ee_b)
    rects = []
    for nick, a_, b_ in (("水池 100.86", p_pool_a, p_pool_b), ("檐廊", p_col_a, p_col_b),
                         ("南边缘带", origin, p_se_b), ("东边缘带", p_ee_a, p_ee_b)):
        r = b.c("rect2pt", nick, lay(), A=a_, B=b_); rects.append(r); m.append(r)
    lay.newcol()
    sw0 = b.c("pt", "SW 三角 南点", lay(), Y=B["SouthMargin"]); m.append(sw0)
    swe0 = b.c("item", "E0 西端", lay(), L=pa, i=3); m.append(swe0)
    swe3 = b.c("item", "E3 西端", lay(), L=pa, i=0); m.append(swe3)
    swm = b.emit("merge", "三角顶点", *lay()); b.add_inputs(swm, 3); m.append(swm)
    for i, src in enumerate((sw0, swe0, swe3)):
        b.wire(src, swm, 0, i)
    tri = b.c("pline", "西南角三角（亭簇+泵房）", lay(), V=swm, C=[1]); m.append(tri)
    b.const(tri, "C", [True])
    a_t = b.c("area", "Area 三级踏面", lay(), G=ruled); m.append(a_t)
    am = b.emit("merge", "八区面积", *lay()); b.add_inputs(am, 6); m.append(am)
    b.wire(a_t, am, 0, 0)
    for i, src in enumerate(rects + [tri]):
        ar = b.c("area", "Area", lay(), G=src); m.append(ar)
        b.wire(ar, am, 0, i + 1)
    tot = b.c("massadd", "Σ 八区", lay(), flatten=("I",), I=am); m.append(tot)
    gross = n2(b, lay, "mul", "33.6×12.7", B["SiteLength"], B["SiteDepth"]); m.append(gross)
    err = n2(b, lay, "sub", "账本误差", tot, gross); m.append(err)
    pan = b.panel("", "原生账本 Σ/误差", *lay(), w=170, h=60); m.append(pan)
    b.wire(tot, pan, 0); b.wire(err, pan, 0)
    surf = b.c("boundary", "Boundary 分区面", lay(), flatten=("E",), E=rects[1]); m.append(surf)
    for r in [rects[2], rects[3], tri]:
        b.wire(r, surf, 0, 0)
    pool_s = b.c("boundary", "水池面", lay(), E=rects[0]); m.append(pool_s)
    uzw = b.c("unitz", "水面", lay(), F=B["PoolWaterZ"]); m.append(uzw)
    pool_w = b.c("move", "水池落到 -1.35", lay(), G=pool_s, T=uzw); m.append(pool_w)
    groups.append(("L1 台阶基底：Series→E3..E0→Ruled/Extrude→Area 八区账本", m, COL["L1"]))
    H.update(k=k, drop3=drop3, ky=ky, y_e=y_e, x_e=x_e, pa=pa, pb=pb, pl=pl, zs=zs, tiers=tiers,
             tier_areas=a_t, risers=risers, zone_surf=surf, pool_w=pool_w, ledger_total=tot,
             ledger_err=err, ledger_panel=pan)
    return H


def build_crowd_coupling(b, p, S, B, H, groups):
    """L1b 人流全局联动（全原生电池）：PeakFlow10Min → 桥宽/避让Y、踏步级数与宽度、第三级干踏面(有效渠宽)、亭数。"""
    lay = Lay(b.next_x(), 0, rows=12)
    m = []

    # 列 1：同时停留需求 + 东入口石桥所需宽/实际宽/缺口
    dwell_factor = p.dwell_share * (p.peak_dwell_sec / 600.0) * p.peak_burst_factor
    dwell_raw = n2(b, lay, "mul", "同时停留需求(实数)", S["PeakFlow10Min"], dwell_factor); m.append(dwell_raw)
    dwell_rnd = b.c("round", "同时停留需求(人)", lay(), x=dwell_raw); m.append(dwell_rnd)
    dwell_p = n2(b, lay, "max", "停留需求 ≥ 1", (dwell_rnd, 0), 1.0); m.append(dwell_p)

    br_coeff = (p.east_entry_share * p.peak_burst_factor) / (10.0 * p.bridge_unit_flow_pmm)
    br_dyn = n2(b, lay, "mul", "东入口动态桥宽", S["PeakFlow10Min"], br_coeff); m.append(br_dyn)
    req_br_w = n2(b, lay, "add", "所需桥宽 W_req", br_dyn, p.bridge_edge_buffer_m); m.append(req_br_w)
    br_w_lo = n2(b, lay, "max", "桥宽 ≥ 基准", req_br_w, B["BridgeWidth"]); m.append(br_w_lo)
    eff_br_w = n2(b, lay, "min", "实际桥宽 W_eff", br_w_lo, B["_corridor_max_w"]); m.append(eff_br_w)
    br_def0 = n2(b, lay, "sub", "桥宽差", req_br_w, eff_br_w); m.append(br_def0)
    br_def = n2(b, lay, "max", "桥宽缺口 (m)", br_def0, 0.0); m.append(br_def)
    eff_bhy = n2(b, lay, "div", "实际桥半宽", eff_br_w, 2.0); m.append(eff_bhy)

    # 列 2：石桥加宽时自动南/北避让（不压 y>7.45 跌水，不侵东诗牌北侧 y<5.65）
    lay.newcol()
    dw = n2(b, lay, "sub", "桥宽增量 ΔW", eff_br_w, B["BridgeWidth"]); m.append(dw)
    hdw0 = n2(b, lay, "mul", "ΔW / 2", dw, 0.5); m.append(hdw0)
    hdw = n2(b, lay, "max", "允许避让半径", hdw0, 0.0); m.append(hdw)
    raw_ny = n2(b, lay, "add", "加宽后北缘", S["BridgeCenterY"], eff_bhy); m.append(raw_ny)
    over_n = n2(b, lay, "sub", "超跌水界", raw_ny, p.bridge_north_limit_y); m.append(over_n)
    sh_s0 = n2(b, lay, "min", "南移上限", hdw, over_n); m.append(sh_s0)
    sh_s = n2(b, lay, "max", "南移量", sh_s0, 0.0); m.append(sh_s)
    y_mid = n2(b, lay, "sub", "南移后中心 Y", S["BridgeCenterY"], sh_s); m.append(y_mid)
    mid_sy = n2(b, lay, "sub", "南移后南缘", y_mid, eff_bhy); m.append(mid_sy)
    over_s = n2(b, lay, "sub", "超东诗牌界", p.bridge_south_limit_y, mid_sy); m.append(over_s)
    sh_n0 = n2(b, lay, "min", "北移上限", hdw, over_s); m.append(sh_n0)
    sh_n = n2(b, lay, "max", "北移量", sh_n0, 0.0); m.append(sh_n)
    eff_br_y = n2(b, lay, "add", "实际桥中心 Y", y_mid, sh_n); m.append(eff_br_y)

    # 列 3：西踏步级数与占地 → 池边基础净观赏面积
    lay.newcol()
    t2 = b.c("neg", "二级标高", lay(), x=H["drop3"]); m.append(t2)
    drop = n2(b, lay, "sub", "桥面→二级 落差", S["BridgeDeckZ"], t2); m.append(drop)
    nr0 = n2(b, lay, "div", "落差/0.175", drop, 0.175); m.append(nr0)
    nr = b.c("round", "踏步级数 (Ceiling)", lay(), x=nr0); m.append(nr)
    nr_safe = n2(b, lay, "max", "踏步级数 ≥ 1", (nr, 2), 1.0); m.append(nr_safe)
    st_len = n2(b, lay, "mul", "踏步总进深", nr_safe, 0.28); m.append(st_len)
    st_area = n2(b, lay, "mul", "西踏步占地", st_len, eff_br_w); m.append(st_area)
    a_t1 = b.c("item", "一级观赏面", lay(), L=(H["tier_areas"], 0), i=0); m.append(a_t1)
    a_t2 = b.c("item", "二级观赏面", lay(), L=(H["tier_areas"], 0), i=1); m.append(a_t2)
    a_t12 = n2(b, lay, "add", "一二级总面积", a_t1, a_t2); m.append(a_t12)
    occ_all = n2(b, lay, "add", "西楼梯+升降台+阅读台+镜池+踏步占地", st_area, B["_fixed_viewing_occ"]); m.append(occ_all)
    base_net = n2(b, lay, "sub", "基础净观赏面积", a_t12, occ_all); m.append(base_net)

    # 列 4：停留需求 → 第三级干踏面宽 & 有效渠宽 & 净站立容量(0.5m²/人)
    lay.newcol()
    req_view = n2(b, lay, "mul", "舒适观赏需求 m²", dwell_raw, p.target_viewing_m2_per_person); m.append(req_view)
    ext_v0 = n2(b, lay, "sub", "需补干踏面 m²", req_view, base_net); m.append(ext_v0)
    ext_v = n2(b, lay, "max", "干踏面增量 ≥0", ext_v0, 0.0); m.append(ext_v)
    dry_need = n2(b, lay, "div", "所需干踏边宽", ext_v, 35.0); m.append(dry_need)
    ch_dem0 = n2(b, lay, "sub", "人流需求渠宽", B["StepWidthS"], dry_need); m.append(ch_dem0)
    ch_dem = n2(b, lay, "max", "渠宽 ≥ 0.80", ch_dem0, p.min_channel_width_b); m.append(ch_dem)
    eff_ch_w = n2(b, lay, "min", "实际渠宽 b_eff", S["ChannelWidth"], ch_dem); m.append(eff_ch_w)
    dry_w0 = n2(b, lay, "sub", "实际干踏边宽", B["StepWidthS"], eff_ch_w); m.append(dry_w0)
    dry_w = n2(b, lay, "max", "干踏边宽 ≥0", dry_w0, 0.0); m.append(dry_w)
    dry_a = n2(b, lay, "mul", "干踏边面积", dry_w, 35.0); m.append(dry_a)
    net_view = n2(b, lay, "add", "净站立观赏面积", base_net, dry_a); m.append(net_view)
    cap05_raw = n2(b, lay, "div", "净容量(0.5m²/人)", net_view, 0.5); m.append(cap05_raw)

    # 列 5：净容量缺口 + 亭遮蔽需求 → 实际亭数(3..5)与亭下容量 + 看板面板
    lay.newcol()
    cap05 = b.c("round", "净站立容量(Floor)", lay(), x=cap05_raw); m.append(cap05)
    view_def0 = n2(b, lay, "sub", "停留容量差", dwell_p, (cap05, 1)); m.append(view_def0)
    view_def = n2(b, lay, "max", "观赏容量缺口(人)", view_def0, 0.0); m.append(view_def)

    pav_coeff = p.pavilion_shelter_share * p.pavilion_area_per_person_m2
    req_pav_a = n2(b, lay, "mul", "亭遮蔽需求 m²", dwell_raw, pav_coeff); m.append(req_pav_a)
    gt3 = b.c("larger", "需求 > 3亭", lay(), A=req_pav_a, B=B["_pav_cum"][0] + 1e-9); m.append(gt3)
    gt4 = b.c("larger", "需求 > 4亭", lay(), A=req_pav_a, B=B["_pav_cum"][1] + 1e-9); m.append(gt4)
    auto_add = n2(b, lay, "add", "增亭数(0..2)", (gt3, 0), (gt4, 0)); m.append(auto_add)
    auto_pav = n2(b, lay, "add", "自动亭数(3..5)", auto_add, 3.0); m.append(auto_pav)
    pav_delta = n2(b, lay, "sub", "相对基准增减", auto_pav, float(B["_ref_auto_pav"])); m.append(pav_delta)
    pav_sum = n2(b, lay, "add", "叠加手动亭数", S["PavilionCount"], pav_delta); m.append(pav_sum)
    pav_lo = n2(b, lay, "max", "亭数 ≥ 3", pav_sum, 3.0); m.append(pav_lo)
    eff_pav = n2(b, lay, "min", "实际亭数(3..5)", pav_lo, 5.0); m.append(eff_pav)

    lay.newcol()
    pav_idx = n2(b, lay, "sub", "亭表索引(0..2)", eff_pav, 3.0); m.append(pav_idx)
    pav_area = b.c("item", "实际亭面积", lay(), L=B["_pav_cum"], i=pav_idx); m.append(pav_area)
    pav_cap0 = n2(b, lay, "div", "亭下容量(实数)", pav_area, p.pavilion_area_per_person_m2); m.append(pav_cap0)
    pav_cap = b.c("round", "亭下可容纳(人)", lay(), x=pav_cap0); m.append(pav_cap)
    pav_def0 = n2(b, lay, "sub", "亭面积差", req_pav_a, pav_area); m.append(pav_def0)
    pav_def = n2(b, lay, "max", "亭遮蔽缺口 m²", pav_def0, 0.0); m.append(pav_def)

    pan_br = b.panel("", "人流联动·石桥(需宽/实宽/缺口/Y)", *lay(), w=210, h=96); m.append(pan_br)
    for src in (req_br_w, eff_br_w, br_def, eff_br_y):
        b.wire(src, pan_br, 0)
    pan_st = b.panel("", "人流联动·停留与亭(需求/净容/缺口/渠宽/亭数/亭容)", *lay(), w=210, h=130); m.append(pan_st)
    b.wire(dwell_p, pan_st, 0)
    b.wire(cap05, pan_st, 1)
    b.wire(view_def, pan_st, 0)
    b.wire(eff_ch_w, pan_st, 0)
    b.wire(eff_pav, pan_st, 0)
    b.wire(pav_cap, pan_st, 1)

    groups.append(("L1b 人流全局联动：PeakFlow10Min → 石桥宽/位 · 西踏步 · 第三级干踏面 · 亭簇", m, COL["L1b"]))
    H.update(
        dwell_p=dwell_p, req_bridge_w=req_br_w, eff_bridge_w=eff_br_w, bridge_w_deficit=br_def,
        eff_bhy=eff_bhy, eff_bridge_y=eff_br_y, t2=t2, drop=drop, nr=nr_safe,
        eff_channel_w=eff_ch_w, dry_strip_w=dry_w, net_view_area=net_view,
        net_view_cap05=cap05, view_deficit=view_def,
        eff_pav_count=eff_pav, pav_cap=pav_cap, pav_deficit=pav_def,
    )
    return H


def native_bank_samples(p):
    """Unit vectors for the three native polylines. Keep the inside corner simple.

    At b=2 the last south headland passes x=31. Copying its unused samples
    to the north edge would make that edge double back from 31 to 31.05.
    """
    from dataclasses import replace
    import channel_banks

    unit = replace(p, curved_banks=True, bank_projection_m=1.)
    middle, south, north = [], [], []
    for x, low, high, index in channel_banks.sections(unit, 2.):
        if index < 0:
            continue
        a, b = low - p.south_margin, high - (p.south_margin + 2.)
        middle.append((x, .5 * (a + b)))
        if index % 2:
            north.append((x, b))
        else:
            south.append((x, a))
    return middle, south, north[::-1]

def build_l2(b, S, B, H, groups):
    lay = Lay(b.next_x(), 0, rows=11)
    m = []
    p1 = b.c("item", "① 渠首=E0 西端", lay(), L=H["pa"], i=3); m.append(p1)
    p2 = b.c("item", "② 东南角=E0 折点", lay(), L=H["pb"], i=3); m.append(p2)
    x0 = b.c("decpt", "② 坐标", lay(), P=p2); m.append(x0)
    p3 = b.c("pt", "③ 东臂北端", lay(), X=(x0, 0), Y=B["P3_Y"]); m.append(p3)
    p4 = b.c("pt", "④ 跌水入池", lay(), X=B["PoolLength"], Y=B["P4_Y"]); m.append(p4)
    p5 = b.c("pt", "⑤ 渠尾", lay(), X=B["P5_X"], Y=B["P5_Y"]); m.append(p5)
    vm = b.emit("merge", "①→⑤", *lay()); b.add_inputs(vm, 5); m.append(vm)
    for i, src in enumerate((p1, p2, p3, p4, p5)):
        b.wire(src, vm, 0, i)
    plan = b.c("pline", "可见水线（平面）", lay(), V=vm); m.append(plan)
    base_len = b.c("length", "①→⑤ 原桩号", lay(), C=plan); m.append(base_len)
    # 边界桩号保持不变，原生点列复用 core 的余弦取样。振幅和渠宽实时限幅。
    mid_samples, south_samples, north_samples = native_bank_samples(default_params())
    sx = [x for x, _ in mid_samples]

    def calc(op, nick, a, d):
        part = n2(b, lay, op, nick, a, d)
        m.append(part)
        return part

    def merge(nick, *srcs):
        comp = b.emit("merge", nick, *lay())
        b.add_inputs(comp, len(srcs))
        m.append(comp)
        for i, src in enumerate(srcs):
            b.wire(src, comp, 0, i)
        return comp

    def points(nick, xs, y):
        part = b.c("pt", nick, lay(), flatten=("X", "Y"), X=xs, Y=y)
        m.append(part)
        return part

    spare = calc("sub", "b−1", H["eff_channel_w"], 1.)
    limit = calc("max", "最少余宽 1 m", spare, 0.)
    reach = calc("min", "石矶限幅", limit, S["BankProjection"])
    reach = calc("mul", "曲岸开关", reach, S["CurvedBanks"])
    throat = calc("sub", "R10 石矶最窄净宽", H["eff_channel_w"], reach)
    half_w = calc("div", "渠半宽", H["eff_channel_w"], 2.)
    mid_y = calc("add", "渠心基线", B["SouthMargin"], half_w)
    dx = calc("sub", "东臂中心 x", (x0, 0), half_w)
    offset = calc("mul", "渠心偏移", reach, [y for _, y in mid_samples])
    mid = points("7 矶 175 断面", sx, calc("add", "S 形中心 y", mid_y, offset))
    curved = b.c("pline", "R10 渠心曲线", lay(), flatten=("V",), V=mid); m.append(curved)
    length = b.c("length", "曲线实长", lay(), C=curved); m.append(length)
    extra = calc("sub", "曲线增程", length, sx[-1]-sx[0])
    vis_len = calc("add", "可见桩长 + 曲线增程", base_len, extra)
    # 显示用三维水线：④⑤ 落到水面
    uzw = b.c("unitz", "水面向量", lay(), F=B["PoolWaterZ"]); m.append(uzw)
    p45 = b.emit("merge", "④⑤", *lay()); b.flat_inputs(p45); m.append(p45)
    b.wire(p4, p45, 0, 0); b.wire(p5, p45, 0, 1)
    p45z = b.c("move", "④⑤ 落到 -1.35", lay(), G=p45, T=uzw); m.append(p45z)
    lay.newcol()
    ex = b.c("decpt", "① 坐标", lay(), P=p1); m.append(ex)
    first = points("渠首中心", (ex, 0), mid_y)
    corner = points("东南转角", dx, mid_y)
    end = points("首池入口", dx, B["CascadeY"])
    vm3 = merge("三维 ①→⑤", first, mid, corner, end, p45z)
    vis3d = b.c("pline", "L2 可见水线", lay(), flatten=("V",), V=vm3); m.append(vis3d)
    hid_pts = []
    for i, (hx, hy, hz) in enumerate(B["_hidden"]):
        hid_pts.append(b.c("pt", "暗道折点%d" % (i + 1), lay(), X=hx, Y=hy, Z=hz)); m.append(hid_pts[-1])
    p5z = b.c("cull", "剔除④ 留⑤", lay(), L=p45z, I=0); m.append(p5z)
    hm = b.emit("merge", "⑤→泵房→①", *lay()); b.add_inputs(hm, 2 + len(hid_pts)); m.append(hm)
    for i, src in enumerate([p5z] + hid_pts + [p1]):
        b.wire(src, hm, 0, i)
    hidden = b.c("pline", "L2 隐藏回水", lay(), V=hm); m.append(hidden)
    hid_len = b.c("length", "Length 隐藏段", lay(), C=hidden); m.append(hid_len)
    lay.newcol()
    # 净水面按实际 L 形轮廓，另列含两臂外侧余带的第三级面积账本。
    yin = calc("add", "内缘 y = 边缘+b", B["SouthMargin"], H["eff_channel_w"])
    xin = calc("sub", "内缘 x = ②x−b", (x0, 0), H["eff_channel_w"])
    q1 = points("内缘西端", (ex, 0), yin)
    q2 = points("内缘折点", xin, yin)
    q3 = points("内缘北端", xin, B["P3_Y"])
    sy = calc("add", "南岸 y", B["SouthMargin"], calc("mul", "南岸石矶", reach, [a for _, a in south_samples]))
    ny = calc("add", "北岸 y", yin, calc("mul", "北岸石矶", reach, [a for _, a in north_samples]))
    south = points("南岸", [x for x, _ in south_samples], sy)
    north = points("北岸", [x for x, _ in north_samples], ny)
    outline = merge("过水边界", p1, south, p2, p3, q3, q2, north, q1)
    contour = b.c("pline", "渠内曲岸", lay(), flatten=("V",), V=outline, C=[1]); m.append(contour)
    ch = b.c("boundary", "R10 明渠净水面", lay(), E=contour); m.append(ch)
    ch_a = b.c("area", "Area 明渠水面", lay(), G=ch); m.append(ch_a)
    # 三道堰：x 取 E3/E2/E1 东折点，标高取对应踏面
    wx = b.c("cull", "堰 x = 24.6/27.4/30.2", lay(), L=H["x_e"], I=3); m.append(wx)
    halfc = b.c("div", "堰净半宽", lay(), A=B["WeirWidth"], B=2.0); m.append(halfc)
    y0 = n2(b, lay, "sub", "堰南端 y", B["CascadeY"], halfc); m.append(y0)
    y1 = n2(b, lay, "add", "堰北端 y", B["CascadeY"], halfc); m.append(y1)
    wa = b.c("pt", "堰南点", lay(), X=wx, Y=y0, Z=H["zs"]); m.append(wa)
    lay.newcol()
    wb = b.c("pt", "堰北点", lay(), X=wx, Y=y1, Z=H["zs"]); m.append(wb)
    weirs = b.c("line", "L2 三道堰", lay(), A=wa, B=wb); m.append(weirs)
    pump_q = b.c("div", "Q m³/s", lay(), A=S["PumpFlowM3H"], B=3600.0); m.append(pump_q)
    ach = n2(b, lay, "mul", "断面 b·h", H["eff_channel_w"], S["ChannelDepth"]); m.append(ach)
    vch = n2(b, lay, "div", "渠流速 v=Q/A", pump_q, ach); m.append(vch)
    tot = n2(b, lay, "add", "回路总长", vis_len, hid_len); m.append(tot)
    ratio = n2(b, lay, "div", "可见比", vis_len, tot); m.append(ratio)
    pan = b.panel("", "原生水线 可见/隐藏/v", *lay(), w=170, h=70); m.append(pan)
    for src in (vis_len, hid_len, vch):
        b.wire(src, pan, 0)
    groups.append(("L2 曲水：①→⑤ PolyLine · CurvedBanks→Boundary 水面 · 三堰 = 台阶东折点", m, COL["L2"]))
    H.update(p1=p1, throat=throat, vis3d=vis3d, hidden=hidden, weirs=weirs, channel=ch, channel_area=ch_a, vis_len=vis_len,
             hid_len=hid_len, v_channel=vch, visible_ratio=ratio, p2x=x0)
    return H


def build_l3(b, S, B, H, groups):
    lay = Lay(b.next_x(), 0, rows=11)
    m = []
    rsum = n2(b, lay, "add", "h_up+h_dn", S["HeightUp"], S["DepthDown"]); m.append(rsum)
    r = n2(b, lay, "div", "转弯半径 r", rsum, 2.0); m.append(r)
    xc = n2(b, lay, "div", "池中 x", B["PoolLength"], 2.0); m.append(xc)
    hl = n2(b, lay, "div", "Lrail/2", S["RailLength"], 2.0); m.append(hl)
    x0 = n2(b, lay, "sub", "轨西端 x", xc, hl); m.append(x0)
    z0 = n2(b, lay, "sub", "下轨 z", B["PoolWaterZ"], S["DepthDown"]); m.append(z0)
    org = b.c("pt", "轨道框原点", lay(), X=x0, Y=B["RailWallY"], Z=z0); m.append(org)
    ux = b.emit("unitx", "X", *lay()); m.append(ux)
    uz = b.emit("unitz", "Z", *lay()); m.append(uz)
    pln = b.c("plane", "XZ 竖向平面 (y=北墙)", lay(), O=org, X=ux, Y=uz); m.append(pln)
    rail0 = b.c("rect", "Rectangle+Radius=XZ 展柜环路", lay(), P=pln, X=S["RailLength"], Y=rsum, R=r); m.append(rail0)
    lay.newcol()
    # 弧长起点放在上轨东端（与 liushang_core.sample_pose_at_s 的 s=0 一致），平面内逆时针=上轨东→西
    xe = n2(b, lay, "add", "上轨东端 x", x0, S["RailLength"]); m.append(xe)
    xs0 = n2(b, lay, "sub", "", xe, r); m.append(xs0)
    zt = n2(b, lay, "add", "上轨 z", z0, rsum); m.append(zt)
    sp0 = b.c("pt", "s=0 点", lay(), X=xs0, Y=B["RailWallY"], Z=zt); m.append(sp0)
    ccp = b.c("ccp", "Curve Closest Point", lay(), P=sp0, C=rail0); m.append(ccp)
    loop = b.c("seam", "Seam 调起点（展柜环路）", lay(), C=rail0, t=(ccp, 1)); m.append(loop)
    # R11/R12 L 型支架：真实导轨环路 = 展柜环路整体下移 BracketDrop（全部在常水位下）
    neg_drop = b.c("neg", "-BracketDrop", lay(), x=B["BracketDrop"]); m.append(neg_drop)
    uzd = b.c("unitz", "支架下沉向量", lay(), F=neg_drop); m.append(uzd)
    rail = b.c("move", "L3 水下导轨环路 (−BracketDrop)", lay(), G=loop, T=uzd); m.append(rail)
    # 轨道腹板：水下导轨环路向南平移 0.08 m（316L 导轨厚度示意）后 Loft 成带状面
    uyr = b.c("unity", "导轨厚 -0.08", lay(), F=-0.08); m.append(uyr)
    rail_in = b.c("move", "导轨内侧线", lay(), G=rail, T=uyr); m.append(rail_in)
    rm = b.emit("merge", "两条轨线", *lay()); b.flat_inputs(rm); m.append(rm)
    b.wire(rail, rm, 0, 0); b.wire(rail_in, rm, 0, 1)
    rail_web = b.c("loft", "Loft 导轨腹板", lay(), C=rm); m.append(rail_web)
    perim = b.c("length", "环长", lay(), C=loop); m.append(perim)
    nraw = n2(b, lay, "div", "环长/间距", perim, S["ShowcaseSpacing"]); m.append(nraw)
    n = b.c("round", "展柜数 N", lay(), x=nraw); m.append(n)
    step = b.c("div", "实际间距", lay(), A=perim, B=(n, 0)); m.append(step)
    shift = n2(b, lay, "mul", "位移 v·t", S["ShowcaseSpeed"], S["TimeSec"]); m.append(shift)
    ser = b.c("series", "Series 柜位弧长", lay(), S=shift, N=step, C=(n, 0)); m.append(ser)
    smod = n2(b, lay, "mod", "mod 环长", ser, perim); m.append(smod)
    on = b.c("evallen", "Evaluate Length 展柜环路点", lay(), C=loop, L=smod, N=0); m.append(on)
    b.const(on, "N", [False])
    neg_arm = b.c("neg", "-L_arm", lay(), x=S["ArmLength"]); m.append(neg_arm)
    uy = b.c("unity", "悬臂向南", lay(), F=neg_arm); m.append(uy)
    ctr = b.c("move", "展柜中心", lay(), G=(on, 0), T=uy); m.append(ctr)
    lay.newcol()
    car = b.c("move", "滑车点（水下导轨）", lay(), G=(on, 0), T=uzd); m.append(car)
    elbow = b.c("move", "L 型支架肘点", lay(), G=(ctr, 0), T=uzd); m.append(elbow)
    arms = b.c("line", "L3 L型支架水平臂（水下）", lay(), A=(car, 0), B=(elbow, 0)); m.append(arms)
    posts = b.c("line", "L3 L型支架立臂（穿水）", lay(), A=(elbow, 0), B=(ctr, 0)); m.append(posts)
    slot = b.c("series", "展柜序号", lay(), S=0., N=1., C=(n, 0)); m.append(slot)
    grade = n2(b, lay, "mod", "MSML 循环", slot, 4.); m.append(grade)
    track = lc.ShowcaseTrackModel(default_params())
    specs = [track.case_size(g) for g in "MSML"]
    widths = b.c("item", "R10 柜宽 MSML", lay(), L=[s[0] for s in specs], i=grade); m.append(widths)
    heights = b.c("item", "R10 柜高 MSML", lay(), L=[s[2] for s in specs], i=grade); m.append(heights)
    hw = n2(b, lay, "div", "半宽", widths, 2.0); m.append(hw)
    hd = n2(b, lay, "div", "半深", B["CaseD"], 2.0); m.append(hd)
    hh = n2(b, lay, "div", "半高", heights, 2.0); m.append(hh)
    box = b.c("cbox", "Center Box 展柜", lay(), B=(ctr, 0), X=hw, Y=hd, Z=hh); m.append(box)
    dz = b.c("decpt", "柜心 z", lay(), P=(ctr, 0)); m.append(dz)
    top = b.c("add", "柜顶 z", lay(), A=(dz, 2), B=hh); m.append(top)
    vis = b.c("larger", "柜顶 > 水面 ?", lay(), A=top, B=B["PoolWaterZ"]); m.append(vis)
    disp = b.c("dispatch", "Dispatch 上轨可见/水下", lay(), L=box, P=(vis, 0)); m.append(disp)
    nvis = b.c("listlen", "可见柜数", lay(), L=(disp, 0)); m.append(nvis)
    lay.newcol()
    cyc = n2(b, lay, "div", "周期 s", perim, S["ShowcaseSpeed"]); m.append(cyc)
    cycm = n2(b, lay, "div", "周期 min", cyc, 60.0); m.append(cycm)
    dwell = b.c("div", "3m 视窗停留 s", lay(), A=3.0, B=S["ShowcaseSpeed"]); m.append(dwell)
    emerge = n2(b, lay, "add", "东端浮出 x", xc, hl); m.append(emerge)
    pan = b.panel("", "原生轨道 环长/N/可见/周期", *lay(), w=170, h=80); m.append(pan)
    for src in (perim, n, nvis, cycm):
        b.wire(src, pan, 0)
    groups.append(("L3 XZ 闭环轨道：Rectangle(R)→Move(−BracketDrop) 水下导轨环路｜Evaluate Length(v·t)→Move(L_arm)→Center Box + L 型支架",
                   m, COL["L3"]))
    H.update(rail=rail, case_loop=loop, rail_web=rail_web, perim=perim, n_case=n, n_vis=nvis, cases=box, widths=widths, heights=heights,
             cases_vis=disp, arms=arms, posts=posts,
             cycle_min=cycm, dwell=dwell, emerge=emerge)
    return H


def _dbox(b, lay, nick, e):
    """Domain Box：X/Y/Z 三个 Construct Domain 来自 GroundElementsModel 的包络。"""
    made = []
    doms = {}
    for key, lo, hi in (("X", e.xmin, e.xmax), ("Y", e.ymin, e.ymax), ("Z", e.zmin, e.zmax)):
        doms[key] = b.c("domain", nick + " " + key, lay(), A=lo, B=hi)
        made.append(doms[key])
    box = b.c("dbox", nick, lay(), X=doms["X"], Y=doms["Y"], Z=doms["Z"])
    made.append(box)
    return made, box


def build_l4(b, S, B, H, groups):
    lay = Lay(b.next_x(), 0, rows=12)
    m = []
    # 东入口石桥：由 L1b 人流联动后的实际桥宽与避让中心 Y 驱动，西端踏步同步同宽同位
    bhx = n2(b, lay, "div", "半跨", B["BridgeSpan"], 2.0); m.append(bhx)
    bhz = n2(b, lay, "div", "半厚", B["BridgeThick"], 2.0); m.append(bhz)
    bz = n2(b, lay, "sub", "桥板中心 z", S["BridgeDeckZ"], bhz); m.append(bz)
    bc = b.c("pt", "桥中心", lay(), X=S["BridgeCenterX"], Y=H["eff_bridge_y"], Z=bz); m.append(bc)
    bridge = b.c("cbox", "石桥 3.80×W_eff×0.20", lay(), B=bc, X=bhx, Y=H["eff_bhy"], Z=bhz); m.append(bridge)
    sh = b.c("div", "踏步高", lay(), A=H["drop"], B=H["nr"]); m.append(sh)
    lay.newcol()
    bxmin = n2(b, lay, "sub", "桥西端 x", S["BridgeCenterX"], bhx); m.append(bxmin)
    sx0 = n2(b, lay, "sub", "首级中心 x", bxmin, 0.14); m.append(sx0)
    sxs = b.c("series", "踏步中心 x (−0.28)", lay(), S=sx0, N=-0.28, C=H["nr"]); m.append(sxs)
    ztop0 = n2(b, lay, "sub", "首级顶 z", S["BridgeDeckZ"], sh); m.append(ztop0)
    nsh = b.c("neg", "-踏步高", lay(), x=sh); m.append(nsh)
    ztops = b.c("series", "各级顶 z", lay(), S=ztop0, N=nsh, C=H["nr"]); m.append(ztops)
    zmid = b.c("add", "级中 z", lay(), A=ztops, B=H["t2"]); m.append(zmid)
    zmid2 = n2(b, lay, "div", "", zmid, 2.0); m.append(zmid2)
    zh = b.c("sub", "级半高", lay(), A=ztops, B=zmid2); m.append(zh)
    spt = b.c("pt", "踏步中心", lay(), X=sxs, Y=H["eff_bridge_y"], Z=zmid2); m.append(spt)
    stairs = b.c("cbox", "西端踏步", lay(), B=spt, X=0.14, Y=H["eff_bhy"], Z=zh); m.append(stairs)
    lay.newcol()
    # 冲突校验（原生）：错距 ≥3.0、净空 ≥0.20、桥北缘 ≤7.45
    clear = n2(b, lay, "sub", "桥—浮出端 错距", bxmin, H["emerge"]); m.append(clear)
    ok1 = b.c("larger", "错距 ≥ 3.0", lay(), A=clear, B=3.0); m.append(ok1)
    soff = n2(b, lay, "sub", "桥底 z", S["BridgeDeckZ"], B["BridgeThick"]); m.append(soff)
    ok2 = b.c("larger", "净空 ≥ 0.20", lay(), A=soff, B=0.1999); m.append(ok2)
    bny = n2(b, lay, "add", "桥北缘 y", H["eff_bridge_y"], H["eff_bhy"]); m.append(bny)
    ok3 = b.c("smaller", "北缘 ≤ 7.45 不压跌水", lay(), A=bny, B=7.4501); m.append(ok3)
    g1 = b.c("gate_and", "AND", lay(), A=(ok1, 1), B=(ok2, 1)); m.append(g1)
    g2 = b.c("gate_and", "桥无冲突", lay(), A=g1, B=(ok3, 0)); m.append(g2)
    pan = b.panel("", "原生桥校验 错距/净空/通过", *lay(), w=170, h=70); m.append(pan)
    for src in (clear, soff, g2):
        b.wire(src, pan, 0)
    lay.newcol()
    # 诗牌：Divide Curve 等分南臂内缘，掐头去尾
    # R5 竹简阅读台（S1）：中心离台阶内缘 0.14 + 进深/2；诗牌模式时为 0
    lect_off = (0.14 + 0.5 * lc.LECTERN["depth"]) if B["_lectern_mode"] else 0.0
    tw2 = n2(b, lay, "mul", "2·tw", B["StepWidthS"], 2.0); m.append(tw2)
    yb0 = n2(b, lay, "sub", "南臂内缘 y (E1)", B["PoolSouthY"], tw2); m.append(yb0)
    yb = n2(b, lay, "add", "南臂阅读台中心 y", yb0, lect_off); m.append(yb)
    twx2 = n2(b, lay, "mul", "2·twx", B["StepWidthE"], 2.0); m.append(twx2)
    xb0 = n2(b, lay, "add", "东臂内缘 x (E1)", B["PoolLength"], twx2); m.append(xb0)
    xb = n2(b, lay, "sub", "东臂阅读台中心 x", xb0, lect_off); m.append(xb)
    xe1 = n2(b, lay, "add", "诗牌段东端 (E2 折点)", B["PoolLength"], B["StepWidthE"]); m.append(xe1)
    p1d = b.c("decpt", "① 坐标", lay(), P=(H["p1"], 0)); m.append(p1d)
    la = b.c("pt", "段西端", lay(), X=(p1d, 0), Y=yb); m.append(la)
    lb = b.c("pt", "段东端", lay(), X=xe1, Y=yb); m.append(lb)
    seg = b.c("line", "南臂诗牌段", lay(), A=la, B=lb); m.append(seg)
    lay.newcol()
    dv = b.c("divide", "Divide Curve 等分 3", lay(), C=seg, N=3); m.append(dv)
    dvc = b.c("cull", "去掉两端 → 2 块", lay(), L=(dv, 0), I=[0, 3]); m.append(dvc)
    ea = b.c("pt", "东臂段南端", lay(), X=xb, Y=yb); m.append(ea)
    eb = b.c("pt", "东臂段北端", lay(), X=xb, Y=B["PoolSouthY"]); m.append(eb)
    eseg = b.c("line", "东臂诗牌段", lay(), A=ea, B=eb); m.append(eseg)
    emid = b.c("evallen", "中点 → 1 块", lay(), C=eseg, L=0.5, N=0); m.append(emid)
    b.const(emid, "N", [True])
    if B["_lectern_mode"]:
        zb = b.c("div", "阅读台半高", lay(), A=lc.LECTERN["height"], B=2.0); m.append(zb)
    else:
        zb = n2(b, lay, "div", "碑半高", B["BoardH"], 2.0); m.append(zb)
    zc = b.c("sub", "碑中 z", lay(), A=zb, B=(H["drop3"], 0)); m.append(zc)
    uzb = b.c("unitz", "", lay(), F=zc); m.append(uzb)
    sb = b.c("move", "南臂碑心", lay(), G=dvc, T=uzb); m.append(sb)
    eb2 = b.c("move", "东臂碑心", lay(), G=(emid, 0), T=uzb); m.append(eb2)
    lay.newcol()
    if B["_lectern_mode"]:
        bl = b.c("div", "阅读台半宽", lay(), A=lc.LECTERN["width"], B=2.0); m.append(bl)
        hd = 0.5 * lc.LECTERN["depth"]
        bs = b.c("cbox", "南臂竹简阅读台 ×2（读者面南）", lay(), B=sb, X=bl, Y=hd, Z=zb); m.append(bs)
        be = b.c("cbox", "东臂竹简阅读台 ×1（读者面东）", lay(), B=eb2, X=hd, Y=bl, Z=zb); m.append(be)
    else:
        bl = n2(b, lay, "div", "碑半长", B["BoardL"], 2.0); m.append(bl)
        bs = b.c("cbox", "南臂诗牌 ×2（面北）", lay(), B=sb, X=bl, Y=0.10, Z=zb); m.append(bs)
        be = b.c("cbox", "东臂诗牌 ×1（面西）", lay(), B=eb2, X=0.10, Y=bl, Z=zb); m.append(be)
    # 亭簇：模板盒 + PavilionCount 截取；西楼梯：顶平台 + 逐级 Domain Box
    pav_boxes = []
    for i, pv in enumerate(B["_pav"]):
        mm, box = _dbox(b, lay, "亭%d H%.1f" % (i + 1, pv.zmax), pv)
        m.extend(mm); pav_boxes.append(box)
    pm = b.emit("merge", "亭模板(5)", *lay()); b.add_inputs(pm, len(pav_boxes)); m.append(pm)
    for i, bx in enumerate(pav_boxes):
        b.wire(bx, pm, 0, i)
    lay.newcol()
    pavs = b.c("item", "取前实际亭数座", lay(), L=pm); m.append(pavs)
    cnt = b.c("series", "0..n-1", lay(), S=0, N=1, C=H["eff_pav_count"]); m.append(cnt)
    b.inp(pavs, "i").RemoveAllSources(); b.wire(cnt, pavs, 0, "i")
    # 模板盒只作人流联动校验的占位（snapshot 的 pavilions 包络），不再出图：
    # 预览隐藏，L4_ElementBreps 改接 L4b 的 PavilionBreps。
    for obj in pav_boxes + [pavs]:
        try:
            obj.Hidden = True
        except Exception as exc:  # noqa: BLE001
            LOG.append("隐藏亭模板盒失败 %s：%s" % (obj.NickName, exc))
    lay.newcol()
    west_stair = []
    for seg_ in B["_wstair_solids"]:
        mm, box = _dbox(b, lay, seg_.label[:10], seg_)
        m.extend(mm); west_stair.append(box)
    # 西楼梯扶手 / 立柱 / 顶平台东缘护栏（Vera TK-V7R2：原生定义原先只有平台和踏步盒）
    lay.newcol()
    for seg_ in B["_wstair_guards"]:
        mm, box = _dbox(b, lay, seg_.label, seg_)
        m.extend(mm); west_stair.append(box)
    # 西楼梯原生校验（R7，Vera TK-V7R2-R3：与核心 west_stair_step_rules_ok 同口径）：
    # 级数 n = Ceiling(2·Δz / 0.15) 原生现算（不再写死建图时的级数），踏高 h = 2·Δz / n ∈ [0.10, 0.15]，
    # 级数 3 ≤ n ≤ 18，踏宽 b ≥ 0.30；2h + b ∈ [0.60, 0.63] 为经验舒适区，单列（GB 50352 6.7.1 待核实）
    wsd = B["_wstair_design"]
    R_ = lc.WEST_STAIR_RULES
    lay.newcol()
    wdrop = n2(b, lay, "mul", "西楼梯总高 = 2·Δz", (H["drop3"], 0), 2.0); m.append(wdrop)
    wn0 = n2(b, lay, "div", "总高 / %.2f" % R_["riser_max_m"], wdrop, R_["riser_max_m"]); m.append(wn0)
    wn1 = n2(b, lay, "sub", "−1e-9（同核心取整）", wn0, 1e-9); m.append(wn1)
    wn = b.c("round", "级数 n (Ceiling)", lay(), x=wn1); m.append(wn)
    wrise = n2(b, lay, "div", "踏高 h = 总高 / n", wdrop, (wn, 2)); m.append(wrise)
    wh_hi = b.c("smaller", "h ≤ %.2f" % R_["riser_max_m"], lay(), A=wrise, B=R_["riser_max_m"] + 1e-6); m.append(wh_hi)
    wh_lo = b.c("larger", "h ≥ %.2f" % R_["riser_min_m"], lay(), A=wrise, B=R_["riser_min_m"] - 1e-6); m.append(wh_lo)
    wn_lo = b.c("larger", "n ≥ %d" % R_["risers_min"], lay(), A=(wn, 2), B=R_["risers_min"] - 1e-6); m.append(wn_lo)
    wn_hi = b.c("smaller", "n ≤ %d" % R_["risers_max"], lay(), A=(wn, 2), B=R_["risers_max"] + 1e-6); m.append(wn_hi)
    w2h = n2(b, lay, "mul", "2h", wrise, 2.0); m.append(w2h)
    wbl = n2(b, lay, "add", "2h + b (b=%.2f)" % wsd["tread_m"], w2h, wsd["tread_m"]); m.append(wbl)
    wbl_lo = b.c("larger", "2h+b ≥ 0.60", lay(), A=wbl, B=0.60 - 1e-6); m.append(wbl_lo)
    wbl_hi = b.c("smaller", "2h+b ≤ 0.63", lay(), A=wbl, B=0.63 + 1e-6); m.append(wbl_hi)
    wg1 = b.c("gate_and", "AND 踏高", lay(), A=(wh_hi, 1), B=(wh_lo, 1)); m.append(wg1)
    wgn = b.c("gate_and", "AND 级数", lay(), A=(wn_lo, 1), B=(wn_hi, 1)); m.append(wgn)
    wg3 = b.c("gate_and", "AND 踏高·级数", lay(), A=wg1, B=wgn); m.append(wg3)
    wtr = b.c("larger", "踏宽 b ≥ %.2f" % R_["tread_min_m"], lay(), A=wsd["tread_m"], B=R_["tread_min_m"] - 1e-6); m.append(wtr)
    wok = b.c("gate_and", "西楼梯踏步合规", lay(), A=wg3, B=(wtr, 1)); m.append(wok)
    # 2h+b 舒适区（经验值）单列，不计入合规：R6 踏宽 0.30 时为 0.586（< 0.60）
    wg2 = b.c("gate_and", "2h+b 舒适区(经验)", lay(), A=(wbl_lo, 1), B=(wbl_hi, 1)); m.append(wg2)
    # 西侧三站升降平台：逐构件 Domain Box（R6，Vera R2：不再输出占满井道的整块外包盒）——
    # 井道基础、底坑板、台面（停底站）、导轨立柱、玻璃围护、三站门槛与层门；台地在 L4b ShaftCutTiers 中挖空
    lift_box = []
    if B["_lift"] is not None:
        lay.newcol()
        for part in B["_lift_parts"]:
            mm, box = _dbox(b, lay, part.label, part)
            m.extend(mm); lift_box.append(box)
        m.append(b.panel("三站：0.00 西门接楼梯顶平台 / -0.50 东门接二级 / -1.00 北门接一级；底坑 0.10 m，围护高出顶站 1.10 m",
                         "升降平台说明", *lay(), w=260, h=44, multiline=True))
    groups.append(("L4 东桥/踏步/竹简阅读台/亭簇/西楼梯与升降平台：Center Box · Divide Curve · 原生冲突校验", m, COL["L4"]))
    H.update(bridge=bridge, stairs=stairs, bridge_ok=g2, bridge_clear=clear, boards=[bs, be],
             pavilions=pavs, west_stair=west_stair + lift_box, stair_ok=wok, stair_riser=wrise)
    return H


L5_INPUTS = ["PeakFlow10Min", "ChannelWidth", "ChannelDepth", "PumpFlowM3H", "RailLength", "HeightUp", "DepthDown",
             "ArmLength", "ShowcaseSpacing", "ShowcaseSpeed", "BridgeCenterX", "BridgeCenterY", "BridgeDeckZ",
             "PavilionCount", "TimeSec", "EnvironmentNoise", "ToothPlate", "CurvedBanks", "BankProjection"]
L5_OUTPUTS = ["L5_MetricsReport", "LedgerError", "VisibleRatio", "ShowcaseCount", "CycleMin", "DwellSec",
              "SpeedRatio", "ChannelVelocity", "ViewingCapacity", "BridgeOK", "SubmergeOK", "StairOK", "Score",
              "AllChecksOK", "EffBridgeWidth", "EffBridgeCenterY", "EffChannelWidth", "EffPavilionCount",
              "PeakDwellDemand", "BridgeWidthDeficit", "ViewingDeficitPersons", "PavilionCapacity",
              "CrowdCapacityOK", "PumpGear", "OperatingFlow", "WaterDBA", "PlateActive",
              "MarginReading", "MarginTier2", "MarginBridge", "MarginTier1", "ChannelClear",
              "HeadRiseMM", "FreeboardMM", "SubmergeMarginMM"]

# 两个 Python 电池共用的路径前导：运行时优先用 GH 文档所在目录（拷到别的机器也能找到
# liushang_core 等模块），拿不到或该目录没有模块时回退到生成时目录。不得含百分号。
SCRIPT_PRELUDE = r'''import os, sys
def _liushang_dirs():
    dirs = []
    try:
        _doc = ghenv.Component.OnPingDocument()
        _path = _doc.FilePath if _doc is not None else None
        if _path:
            dirs.append(os.path.dirname(str(_path)))
    except Exception:
        pass
    dirs.append(r"%(here)s")
    found = [d for d in dirs if os.path.isfile(os.path.join(d, "liushang_core.py"))]
    return found or dirs[-1:]
_DIRS = _liushang_dirs()
HERE = _DIRS[0]
for _d in reversed(_DIRS):
    if _d in sys.path:
        sys.path.remove(_d)
    sys.path.insert(0, _d)
'''


def script_prelude(here=None):
    return SCRIPT_PRELUDE % {"here": HERE if here is None else here}


L5_SCRIPT = r'''#! python3
"""L5 指标层：原生电池算不了的水力、运动学、账本、人流容量与冲突校验，全部调用 liushang_core。"""
%(prelude)s
import importlib
import channel_banks, noise_control
importlib.reload(channel_banks)
importlib.reload(noise_control)
import liushang_core as lc
importlib.reload(lc)

base = [p for n, p in lc.build_default_comparison_schemes() if n.startswith("V2-A")][0]
p = lc.SiteParameters(
    peak_flow_10min=int(round(float(PeakFlow10Min))),
    channel_width_b=float(ChannelWidth), channel_depth_h=float(ChannelDepth),
    pump_flow_m3s=float(PumpFlowM3H) / 3600.0, rail_length_m=float(RailLength),
    height_up_m=float(HeightUp), depth_down_m=float(DepthDown), arm_length_m=float(ArmLength),
    showcase_spacing_m=float(ShowcaseSpacing), showcase_speed_mps=float(ShowcaseSpeed),
    bridge_center_x=float(BridgeCenterX), bridge_center_y=float(BridgeCenterY),
    bridge_deck_z=float(BridgeDeckZ), pavilion_count=int(round(float(PavilionCount))),
    pool_trench_depth_m=base.pool_trench_depth_m,
    environment_noise_dba=float(EnvironmentNoise), tooth_plate_enabled=bool(round(float(ToothPlate))),
    curved_banks=bool(round(float(CurvedBanks))), bank_projection_m=float(BankProjection),
)
r = lc.DualPeriodEvaluator(p).evaluate_all("GH")
led, hyd, kin, el, dp, cf = r["ledger"], r["hydraulics"], r["kinematics"], r["elements"], r["dual_period"], r["crowd_flow"]
cb, cs, cp = cf["bridge"], cf["stairs_and_steps"], cf["pavilions"]
LedgerError = led["ledger_error_m2"]
VisibleRatio = hyd["visible_ratio_pct"]
ShowcaseCount = kin["showcase_count"]
CycleMin = kin["cycle_time_min"]
DwellSec = kin["reading_dwell_sec"]
SpeedRatio = kin["speed_ratio_vs_pool_water"]
ChannelVelocity = hyd["v_channel_mps"]
ViewingCapacity = led["standing_capacity_normal_05"]
BridgeOK = bool(el["bridge_conflict_free"])
SubmergeOK = bool(kin["submergence_feasible"])
StairOK = bool(el["west_stair_compliant"])
Score = r["composite_score"]
AllChecksOK = bool(LedgerError == 0.0 and BridgeOK and SubmergeOK and StairOK and el["cascade_unobstructed"])
EffBridgeWidth = cb["actual_width_m"]
EffBridgeCenterY = cb["effective_center_y_m"]
EffChannelWidth = cs["effective_channel_width_b"]
EffPavilionCount = cp["actual_count"]
PeakDwellDemand = cs["peak_dwell_demand_persons"]
BridgeWidthDeficit = cb["width_deficit_m"]
ViewingDeficitPersons = cs["viewing_deficit_persons"]
PavilionCapacity = cp["capacity_persons"]
CrowdCapacityOK = bool(cf["all_capacity_ok"])
op, banks = r["operation"], hyd["banks"]
PumpGear, OperatingFlow, WaterDBA = op["gear"], op["flow_m3h"], op["water_dba"]
PlateActive = int(op["teeth"])
MarginReading, MarginTier2, MarginBridge, MarginTier1 = [
    op["listeners"][key]["margin_db"] for key in ("reading", "tier2", "bridge", "tier1")]
ChannelClear, HeadRiseMM = banks["min_width_m"], banks["head_rise_m"]*1000
FreeboardMM = banks["curb_freeboard_m"]*1000
SubmergeMarginMM = kin["submergence_margin_m"]*1000
AllChecksOK = bool(AllChecksOK and ChannelClear >= 1 and FreeboardMM >= 20 and SubmergeMarginMM >= 20)
L5_MetricsReport = [
    "运行假设 N=%%.1f → %%d档 %%d m³/h  齿板 %%d  一级 W=%%.2f dB(A)" %% (p.environment_noise_dba, PumpGear, OperatingFlow, PlateActive, WaterDBA),
    "W−N+3 dB 阅读台 %%+.2f / 二级 %%+.2f / 桥 %%+.2f / 一级 %%+.2f（0~3 达标）" %% (MarginReading, MarginTier2, MarginBridge, MarginTier1),
    "设计流量 %%d m³/h 净宽 %%.2f m 抬水 %%.1f mm 余高 %%.1f mm 潜余 %%.0f mm" %% (round(hyd["flow_m3h"]), ChannelClear, HeadRiseMM, FreeboardMM, SubmergeMarginMM),
    "八区合计 %%.2f m²  误差 %%.6f" %% (led["sum_of_8_zones_m2"], LedgerError),
    "观赏面积 %%.2f m² (净 %%.2f m²)  站立 %%d / 净 %%d 人(0.5)" %% (led["total_viewing_area_m2"], led["net_walkable_viewing_m2"], ViewingCapacity, cs["viewing_capacity_05_persons"]),
    "人流 %%d 人/10m  停留需求 %%d 人 / 净容量 %%d 人 (缺口 %%d 人, %%.2f m²/人)" %% (cf["peak_flow_10min"], PeakDwellDemand, cs["viewing_capacity_05_persons"], ViewingDeficitPersons, dp["peak_net_space_per_person_m2"]),
    "石桥 需 %%.2f m → 实 %%.2f m (缺口 %%.2f m)  Y=%%.2f m  西踏步 %%d 级×%%.0f mm" %% (cb["required_width_m"], EffBridgeWidth, BridgeWidthDeficit, EffBridgeCenterY, cs["bridge_stair_risers"], cs["bridge_stair_riser_mm"]),
    "第三级干踏面 %%.2f m (有效渠宽 %%.2f m)  亭 %%d 座 (%%.2f m², 亭容 %%d 人, 缺口 %%.2f m²)" %% (cs["tier3_dry_strip_width_m"], EffChannelWidth, EffPavilionCount, cp["actual_area_m2"], PavilionCapacity, cp["shelter_deficit_m2"]),
    "可见水线 %%.2f m (%%.2f%%%%)  隐藏 %%.2f m" %% (hyd["visible_length_m"], VisibleRatio, hyd["hidden_length_m"]),
    "渠流速 %%.3f m/s  堰上水头 %%.1f mm  泵 %%.3f kW" %% (ChannelVelocity, hyd["weir_nappe_head_mm"], hyd["pump_power_kw"]),
    "展柜 %%d 柜  周期 %%.1f min  停留 %%.1f s  速度比 %%.3f" %% (ShowcaseCount, CycleMin, DwellSec, SpeedRatio),
    "桥错距 %%.2f m  净空 %%.2f m  跨水 %%d 道" %% (el["bridge_emergence_clearance_m"], el["bridge_soffit_clearance_m"], el["bridge_channels_crossed"]),
    "校验：桥 %%s  下潜 %%s  西楼梯 %%s  跌水无遮挡 %%s  容量满足 %%s" %% (BridgeOK, SubmergeOK, StairOK, el["cascade_unobstructed"], CrowdCapacityOK),
    "综合评分 %%.2f   几何校验全部通过 %%s" %% (Score, AllChecksOK),
]
'''


L4B_INPUTS = ["EffPavilionCount", "ShellCrownRatio", "ShellPeakU", "ShellPeakV", "ShellRibSpacingM",
              "ShellSkylightPattern", "ShellSkylightLength"]
L4B_OUTPUTS = ["PavilionBreps", "PavilionMeshes", "PartNames", "DetailPavilionCount", "PartCount",
               "MeshFallbackCount", "FailedPartCount", "L4b_Report", "ShaftCutTiers", "ShaftCutFailures"]

L4B_SCRIPT = r'''#! python3
"""L4b 亭簇深化：pavilion_detail 双曲隆起屋盖 + 天沟/圈梁/龙骨/托座/落水/柱脚（Brep 优先，失败退回 Mesh）。

亭数 = L1b 原生联动的实际亭数（PavilionCount + 人流），几何与离线 3dm / clash_check 同源。"""
%(prelude)s
import importlib
import pavilion_roof
import pump_room
import pavilion_detail
import site_details
for _m in (pavilion_roof, pump_room, pavilion_detail, site_details):
    importlib.reload(_m)
import Rhino.Geometry as rg


def _num(value, default):
    return default if value is None else float(value)


_d = pavilion_detail.ShellRoofParameters()
_params = pavilion_detail.ShellRoofParameters(
    crown_ratio=_num(ShellCrownRatio, _d.crown_ratio),
    peak_u=_num(ShellPeakU, _d.peak_u),
    peak_v=_num(ShellPeakV, _d.peak_v),
    rib_spacing_m=_num(ShellRibSpacingM, _d.rib_spacing_m),
    skylight_pattern=int(round(_num(ShellSkylightPattern, _d.skylight_pattern))),
    skylight_length_ratio=_num(ShellSkylightLength, _d.skylight_length_ratio),
)
_res = pavilion_detail.cluster_geometry(int(round(_num(EffPavilionCount, 0.0))), _params, rg)
PavilionBreps = _res["breps"]
PavilionMeshes = _res["meshes"]
PartNames = _res["brep_names"] + _res["mesh_names"]
DetailPavilionCount = len(_res["parts_per_pavilion"])
PartCount = sum(_res["parts_per_pavilion"])
MeshFallbackCount = len(_res["meshes"])
FailedPartCount = len(_res["failures"])
# R6（Vera R2）：一/二级踏面与台阶立面在升降平台井道处挖空，供 L1_ZoneBreps 输出
_cut = []
ShaftCutFailures = 0
for _n, _z, _poly in site_details.shaft_cut_tier_pieces():
    try:
        _pts = [rg.Point3d(x, y, _z) for x, y in _poly] + [rg.Point3d(_poly[0][0], _poly[0][1], _z)]
        _bs = rg.Brep.CreatePlanarBreps(rg.PolylineCurve(_pts), 0.001)
        if _bs:
            _cut.extend(list(_bs))
        else:
            ShaftCutFailures += 1
    except Exception:
        ShaftCutFailures += 1
for _n, _c in site_details.shaft_cut_risers():
    try:
        _p = [rg.Point3d(*q) for q in _c]
        _bf = rg.Brep.CreateFromCornerPoints(_p[0], _p[1], _p[2], _p[3], 0.001)
        if _bf is not None:
            _cut.append(_bf)
        else:
            ShaftCutFailures += 1
    except Exception:
        ShaftCutFailures += 1
ShaftCutTiers = _cut
L4b_Report = [
    "亭 {} 座  构件 {} 件（每座 {}）".format(DetailPavilionCount, PartCount, _res["parts_per_pavilion"]),
    "Brep {} 件  退回 Mesh {} 件  失败 {} 件".format(len(PavilionBreps), MeshFallbackCount, FailedPartCount),
    "隆起比 {:.2f}  峰位 u={:.2f} v={:.2f}  龙骨间距 {:.2f} m  采光孔 模式{} 长度比 {:.2f}".format(
        _params.crown_ratio, _params.peak_u, _params.peak_v, _params.rib_spacing_m,
        _params.skylight_pattern, _params.skylight_length_ratio),
    "模块目录 {}".format(HERE),
] + ["Mesh 回退: " + n for n in _res["mesh_names"][:12]] + ["失败: {} ({})".format(n, e) for n, e in _res["failures"][:12]]
'''


def set_script(comp, text, title="L5_Metrics"):
    """经 GH_IO 归档往返写入 Python 3 电池源码（Script.Text 为 base64）。"""
    import base64
    arch = GH_IO.Serialization.GH_Archive()
    arch.AppendObject(comp, "Obj")
    root = impl(arch.GetRootNode.FindChunk("Obj"))

    def find(ch, name):
        for c in ch.Chunks:
            c = impl(c)
            if c.Name == name:
                return c
            hit = find(c, name)
            if hit is not None:
                return hit
        return None

    sc = find(root, "Script")
    if sc is None:
        raise RuntimeError("Python 3 电池归档中找不到 Script 块")
    for name, value in (("Text", base64.b64encode(text.encode("utf-8")).decode("ascii")), ("Title", title)):
        if sc.ItemExists(name):
            sc.RemoveItem(name)
        sc.SetString(name, value)
    comp.Read(root)


def script_component(b, nick, inputs, outputs, text, title, pos):
    """放一个 Python 3 电池：按名注册输入/输出端口（保留默认 out），写入源码。"""
    py = b.emit("py3", nick, *pos)
    while py.Params.Input.Count:
        py.Params.UnregisterInputParameter(py.Params.Input[0])
    while py.Params.Output.Count > 1:
        py.Params.UnregisterOutputParameter(py.Params.Output[py.Params.Output.Count - 1])
    for i, name in enumerate(inputs):
        prm = impl(py.CreateParameter(GH_ParameterSide.Input, i))
        prm.Name = prm.NickName = name
        py.Params.RegisterInputParam(prm, i)
    for name in outputs:
        idx = py.Params.Output.Count
        prm = impl(py.CreateParameter(GH_ParameterSide.Output, idx))
        prm.Name = prm.NickName = name
        py.Params.RegisterOutputParam(prm, idx)
    py.VariableParameterMaintenance()
    py.Params.OnParametersChanged()
    set_script(py, text, title)
    return py


def build_l4b(b, S, H, groups):
    """L4b 亭簇深化：第二个 Python 3 电池，亭数接 L1b「实际亭数(3..5)」，曲面参数接 Shell* 滑杆。"""
    lay = Lay(b.next_x(), 0, rows=12)
    py = script_component(b, "L4b 亭簇深化 (pavilion_detail)", L4B_INPUTS, L4B_OUTPUTS,
                          L4B_SCRIPT % {"prelude": script_prelude()}, "L4b_Pavilions", lay())
    b.wire(H["eff_pav_count"], py, 0, "EffPavilionCount")
    for nick in L4B_INPUTS[1:]:
        b.wire(S[nick], py, 0, nick)
    lay.newcol()
    rep = b.panel("", "L4b_Report", *lay(), w=360, h=150, multiline=True)
    b.wire(py, rep, "L4b_Report", 0)
    note = b.panel("亭簇几何与离线导出 / clash_check 同源（pavilion_detail.py）。RhinoCommon 由网格建 Brep；"
                   "失败的构件改出 PavilionMeshes，数量见 MeshFallbackCount。L4 模板盒仅作隐藏占位。",
                   "说明", rep.Attributes.Pivot.X, rep.Attributes.Pivot.Y + 170, w=360, h=60, multiline=True)
    groups.append(("L4b 亭簇深化：pavilion_detail 双曲屋盖 + 构造细部（Python 3 · Brep 优先 / Mesh 回退）",
                   [py, rep, note], COL["L4b"]))
    H.update(l4b=py, l4b_report=rep)
    return H


def build_l5(b, S, H, groups):
    lay = Lay(b.next_x(), 0, rows=12)
    py = script_component(b, "L5 指标/校验 (liushang_core)", L5_INPUTS, L5_OUTPUTS,
                          L5_SCRIPT % {"prelude": script_prelude()}, "L5_Metrics", lay())
    for nick in L5_INPUTS:
        b.wire(S[nick], py, 0, nick)
    lay.newcol()
    rep = b.panel("", "L5_MetricsReport", *lay(), w=530, h=350, multiline=True)
    b.wire(py, rep, "L5_MetricsReport", 0)
    chk = b.panel("", "AllChecksOK", rep.Attributes.Pivot.X, rep.Attributes.Pivot.Y + 370, w=160, h=30)
    b.wire(py, chk, "AllChecksOK", 0)
    note = b.panel("指标 Python 电池：水力（堰流/管损/泵功率）、运动学（可见柜/速度比）、"
                   "八区互斥账本、人流容量核对与冲突校验调用 liushang_core；原生电池组 L1b 同步驱动几何。"
                   "运行稳态独立于最大流量。一级 (26,7,0.5) 额定 58.2 dB(A)，齿板 +1 dB 为设计假设，待样板与实测。",
                   "说明", rep.Attributes.Pivot.X, rep.Attributes.Pivot.Y + 420, w=530, h=86, multiline=True)
    groups.append(("L5 指标层：Python 3 电池（水力·运动学·账本·冲突校验）", [py, rep, chk, note], COL["L5"]))
    H.update(py=py, report=rep)
    return H


def build_l6_and_outputs(b, S, B, H, groups):
    lay = Lay(b.next_x(), 0, rows=12)
    m = []
    o = b.c("pt", "A-A 剖切点 x=12.30", lay(), X=lc.SECTION_AA_X); m.append(o)
    uy = b.emit("unity", "Y", *lay()); m.append(uy)
    uz = b.emit("unitz", "Z", *lay()); m.append(uz)
    pl = b.c("plane", "A-A 剖切平面", lay(), O=o, X=uy, Y=uz); m.append(pl)
    sec = b.c("section", "Brep | Plane 踏面/立面", lay(), flatten=("B",), B=H["tiers"], P=pl); m.append(sec)
    b.wire(H["risers"], sec, 0, "B"); b.wire(H["pool_w"], sec, 0, "B")
    # 水舌：Range→Graph Mapper（抛物线）→每道堰的跌落曲线
    rng = b.c("range", "Range 0..1 (8 段)", lay(), D=1.0, N=8); m.append(rng)
    # 原生 Parabola 的 O=(.5,0), P=(.75,.25)，完整区间呈 U 形。
    # 水舌只沿右支下落。将归一时间 t 映射至 (.5+.5t)，输出恰为 t²。
    half = n2(b, lay, "mul", "半程 0.5t", rng, .5); m.append(half)
    branch = n2(b, lay, "add", "抛物线右支 0.5+0.5t", half, .5); m.append(branch)
    gm = b.emit("graph", "Graph Mapper 水舌抛物线", *lay()); m.append(gm)
    try:
        gm.Container = Grasshopper.Kernel.Graphs.GH_GraphContainer(Grasshopper.Kernel.Graphs.GH_ParabolaGraph())
    except Exception as exc:  # noqa: BLE001
        LOG.append("Graph Mapper 抛物线设置失败：%s" % exc)
    b.wire(branch, gm)
    lay.newcol()
    # L1 Series 按西→东排列。桥位与运行噪声均不改变额定堰口。
    p = default_params()
    jets = lc.WaterLoopModel(p, lc.SiteGeometryBuilder(p)).evaluate_hydraulics()["nappes"][::-1]
    offsets = [x-j["lip_x"] for x, j in zip(lc.SiteGeometryBuilder(p).get_weir_x_positions()[::-1], jets)]
    wx = b.c("cull", "堰 x", lay(), L=H["x_e"], I=3); m.append(wx)
    lip = b.c("sub", "唇端 x（末堰内收）", lay(), A=wx, B=offsets); m.append(lip)
    throw = b.c("mul", "额定水舌水平抛距", lay(), graft=("A",),
                A=[j["throw_m"] for j in jets], B=rng); m.append(throw)
    xs = b.c("sub", "水舌 x (向西)", lay(), graft=("A",), A=lip, B=throw); m.append(xs)
    lay.newcol()
    top = b.c("add", "出口水舌上缘", lay(), A=H["zs"], B=jets[-1]["lip_top_z"]); m.append(top)
    dz = b.c("mul", "各堰落差 × g(t)", lay(), graft=("A",),
             A=[j["lip_top_z"]-j["tail_z"] for j in jets], B=gm); m.append(dz)
    zz = b.c("sub", "水舌 z（唇端−跌落）", lay(), graft=("A",), A=top, B=dz); m.append(zz)
    npt = b.c("pt", "水舌点", lay(), X=xs, Y=B["CascadeY"], Z=zz); m.append(npt)
    nap = b.c("interp", "Interpolate 水舌曲线", lay(), V=npt); m.append(nap)
    groups.append(("L6 出图层：A-A 剖切 Brep|Plane · Range→Graph Mapper 水舌", m, COL["L6"]))

    lay = Lay(b.next_x(), 0, rows=12, dy=56)
    outs = {}
    spec = [
        ("L1_StepPolylines", "p_curve", [H["pl"]]),
        # R6：一/二级踏面与立面改接 L4b 挖空井道后的 ShaftCutTiers（原生 tiers 仍供账本面积与 L6 剖切）
        ("L1_ZoneBreps", "p_geom", [(H["l4b"], "ShaftCutTiers"), H["zone_surf"], H["pool_w"]]),
        ("L2_VisibleWaterPath", "p_geom", [H["vis3d"], H["channel"]]),
        ("L2_HiddenReturnPipe", "p_curve", [H["hidden"]]),
        ("L2_WeirLines", "p_curve", [H["weirs"], nap]),
        ("L3_RailCurve", "p_curve", [H["rail"]]),
        ("L3_ShowcaseBreps", "p_brep", [H["cases"], H["rail_web"]]),
        ("L3_SupportArms", "p_curve", [H["arms"], H["posts"]]),
        ("L4_ElementBreps", "p_brep",
         [H["bridge"], H["stairs"]] + H["boards"] + [(H["l4b"], "PavilionBreps")] + H["west_stair"]),
        ("L5_MetricsReport", "p_text", [(H["py"], "L5_MetricsReport")]),
        ("L6_SectionLines", "p_curve", [sec]),
    ]
    for nick, key, srcs in spec:
        outs[nick] = b.terminal(key, nick, srcs, lay(), flatten=True)
    for nick in L5_OUTPUTS[L5_OUTPUTS.index("PumpGear"):]:
        outs[nick] = b.terminal("p_num", nick, (H["py"], nick), lay())
    groups.append(("输出端口（AGENTS.md 规定名称）", list(outs.values()), COL["out"]))
    H.update(outputs=outs, nappes=nap, nappe_points=npt, sections=sec)
    return H


def _values(param):
    vals = []
    for goo in param.VolatileData.AllData(True):
        v = goo.ScriptVariable() if hasattr(goo, "ScriptVariable") else goo
        vals.append(v)
    return vals


def _num(param):
    out = []
    for v in _values(param):
        try:
            out.append(float(v))
        except Exception:  # noqa: BLE001
            out.append(str(v))
    return out


def _out(b, comp, key=0):
    return b.out(comp, key) if hasattr(comp, "Params") else comp


def solve(b):
    b.doc.Enabled = True
    b.doc.NewSolution(True, Grasshopper.Kernel.GH_SolutionMode.Silent)


def snapshot(b, H):
    """读取原生电池与 L5 输出，返回可 JSON 化的指标与几何摘要。"""
    py = H["py"]
    l5 = {}
    for prm in py.Params.Output:
        if prm.NickName in ("out", "L5_MetricsReport"):
            continue
        vals = _values(prm)
        l5[prm.NickName] = vals[0] if vals else None
    native = {
        "ledger_total_m2": _num(_out(b, H["ledger_total"]))[0],
        "ledger_error_m2": _num(_out(b, H["ledger_err"]))[0],
        "visible_length_m": _num(_out(b, H["vis_len"]))[0],
        "hidden_length_m": _num(_out(b, H["hid_len"]))[0],
        "throat_m": _num(_out(b, H["throat"]))[0],
        "case_widths": _num(_out(b, H["widths"])),
        "case_heights": _num(_out(b, H["heights"])),
        "channel_water_area_m2": _num(_out(b, H["channel_area"]))[0],
        "channel_velocity_mps": _num(_out(b, H["v_channel"]))[0],
        "rail_perimeter_m": _num(_out(b, H["perim"]))[0],
        "showcase_count": _num(_out(b, H["n_case"]))[0],
        "visible_showcase_count": _num(_out(b, H["n_vis"]))[0],
        "cycle_time_min": _num(_out(b, H["cycle_min"]))[0],
        "reading_dwell_sec": _num(_out(b, H["dwell"]))[0],
        "bridge_emergence_clearance_m": _num(_out(b, H["bridge_clear"]))[0],
        "bridge_conflict_free": bool(_values(_out(b, H["bridge_ok"]))[0]),
        "stair_ok": bool(_values(_out(b, H["stair_ok"]))[0]),
        "west_stair_riser_m": _num(_out(b, H["stair_riser"]))[0],
        "peak_dwell_demand": _num(_out(b, H["dwell_p"]))[0],
        "req_bridge_width_m": _num(_out(b, H["req_bridge_w"]))[0],
        "eff_bridge_width_m": _num(_out(b, H["eff_bridge_w"]))[0],
        "bridge_width_deficit_m": _num(_out(b, H["bridge_w_deficit"]))[0],
        "eff_bridge_center_y_m": _num(_out(b, H["eff_bridge_y"]))[0],
        "eff_channel_width_b": _num(_out(b, H["eff_channel_w"]))[0],
        "dry_strip_width_m": _num(_out(b, H["dry_strip_w"]))[0],
        "net_viewing_area_m2": _num(_out(b, H["net_view_area"]))[0],
        "net_viewing_cap_05": _num(_out(b, H["net_view_cap05"], 1))[0],
        "viewing_deficit_persons": _num(_out(b, H["view_deficit"]))[0],
        "eff_pavilion_count": _num(_out(b, H["eff_pav_count"]))[0],
        "pavilion_capacity_persons": _num(_out(b, H["pav_cap"], 1))[0],
        "pavilion_shelter_deficit_m2": _num(_out(b, H["pav_deficit"]))[0],
    }
    geo = {"channel": [], "case_dimensions": [], "cases": [], "bridge": [], "stairs": [], "pavilions": [], "weirs": [], "rail": []}
    for brep in _values(_out(b, H["channel"])):
        for e in brep.Edges:
            dom = e.Domain
            geo["channel"].append([[e.PointAt(dom.ParameterAt(i / 40.0)).X, e.PointAt(dom.ParameterAt(i / 40.0)).Y]
                                   for i in range(41)])
    for bx in _values(_out(b, H["cases"])):
        c = bx.Center
        geo["cases"].append([c.X, c.Y, c.Z])
        geo["case_dimensions"].append([abs(bx.X.Length), abs(bx.Y.Length), abs(bx.Z.Length)])
    for key in ("bridge", "stairs", "pavilions"):
        for bx in _values(_out(b, H[key])):
            bb = bx.BoundingBox
            geo[key].append([bb.Min.X, bb.Min.Y, bb.Min.Z, bb.Max.X, bb.Max.Y, bb.Max.Z])
    for ln in _values(_out(b, H["weirs"])):
        geo["weirs"].append([[ln.From.X, ln.From.Y, ln.From.Z], [ln.To.X, ln.To.Y, ln.To.Z]])
    geo["nappe_points"] = [[pt.X, pt.Y, pt.Z] for pt in _values(_out(b, H["nappe_points"]))]
    geo["nappe_count"] = len(_values(_out(b, H["nappes"])))
    for crv in _values(_out(b, H["rail"])):
        geo["rail"] = [[pt.X, pt.Z] for pt in [crv.PointAt(t) for t in
                                              [crv.Domain.ParameterAt(i / 80.0) for i in range(81)]]]
    report = [str(v) for v in _values(H["report"])]
    l4b = {}
    if H.get("l4b") is not None:
        for nick in ("DetailPavilionCount", "PartCount", "MeshFallbackCount", "FailedPartCount", "ShaftCutFailures"):
            vals = _values(b.out(H["l4b"], nick))
            l4b[nick] = vals[0] if vals else None
        l4b["brep_count"] = len(_values(b.out(H["l4b"], "PavilionBreps")))
        l4b["report"] = [str(v) for v in _values(b.out(H["l4b"], "L4b_Report"))]
    return {"native": native, "l5": l5, "geometry": geo, "report": report, "l4b": l4b}


def check_rated_nappes(geometry):
    """核对 L6 原生图形映射、树分支与落点。额定水舌每道九点，自西向东。"""
    import math

    p = default_params()
    jets = lc.WaterLoopModel(p, lc.SiteGeometryBuilder(p)).evaluate_hydraulics()["nappes"][::-1]
    expected = []
    for jet in jets:
        for i in range(9):
            t = i / 8.
            expected.append((jet["lip_x"] - t*jet["throw_m"], p.cascade_center_y,
                             jet["lip_top_z"] - t*t*(jet["lip_top_z"]-jet["tail_z"])))
    pts = geometry["nappe_points"]
    curves = geometry["nappe_count"]
    error = max(math.dist(a, b) for a, b in zip(pts, expected)) if len(pts) == len(expected) else None
    return {"count": curves, "point_count": len(pts), "max_error_m": error,
            "ok": curves == len(jets) and error is not None and error < .001}


def compare_with_core(snap):
    """原生电池结果与 liushang_core（单一真源）逐项比对。"""
    r = lc.DualPeriodEvaluator(default_params()).evaluate_all("V2-A")
    nat, l5 = snap["native"], snap["l5"]
    op, banks = r["operation"], r["hydraulics"]["banks"]
    p = default_params()
    w = r["crowd_flow"]["stairs_and_steps"]["effective_channel_width_b"]
    # 平面实体渠面积按两臂并集，区别于第三级含余带的分区账本。
    channel_area = (27. + 8. - w)*w - banks["stone_area_m2"]
    sizes = lc.ShowcaseTrackModel(p)
    pairs = [
        ("channel_water_area_m2", nat["channel_water_area_m2"], channel_area, .001),
        ("throat_m", nat["throat_m"], banks["min_width_m"], .001),
        ("l5_PumpGear", l5.get("PumpGear"), op["gear"], 0),
        ("l5_OperatingFlow", l5.get("OperatingFlow"), op["flow_m3h"], 0),
        ("l5_WaterDBA", l5.get("WaterDBA"), op["water_dba"], .001),
        ("l5_PlateActive", l5.get("PlateActive"), int(op["teeth"]), 0),
        ("l5_ChannelClear", l5.get("ChannelClear"), banks["min_width_m"], .001),
        ("l5_HeadRiseMM", l5.get("HeadRiseMM"), banks["head_rise_m"]*1000, .001),
        ("l5_FreeboardMM", l5.get("FreeboardMM"), banks["curb_freeboard_m"]*1000, .001),
        ("l5_SubmergeMarginMM", l5.get("SubmergeMarginMM"), r["kinematics"]["submergence_margin_m"]*1000, .001),
        ("ledger_total_m2", nat["ledger_total_m2"], r["ledger"]["sum_of_8_zones_m2"], 0.01),
        ("ledger_error_m2", nat["ledger_error_m2"], r["ledger"]["ledger_error_m2"], 1e-6),
        ("visible_length_m", nat["visible_length_m"], r["hydraulics"]["visible_length_m"], 0.01),
        ("hidden_length_m", nat["hidden_length_m"], r["hydraulics"]["hidden_length_m"], 0.01),
        ("channel_velocity_mps", nat["channel_velocity_mps"], r["hydraulics"]["v_channel_mps"], 1e-3),
        ("rail_perimeter_m", nat["rail_perimeter_m"], r["kinematics"]["rail_perimeter_m"], 0.01),
        # R12：原生 L3_RailCurve 为水下导轨环路（展柜环路 − BracketDrop），上下程标高与 core 一致
        ("rail_z_up_m", max(z for _, z in snap["geometry"]["rail"]) if snap["geometry"]["rail"] else None,
         sizes.rail_z_up, 1e-3),
        ("rail_z_down_m", min(z for _, z in snap["geometry"]["rail"]) if snap["geometry"]["rail"] else None,
         sizes.rail_z_down, 1e-3),
        ("showcase_count", nat["showcase_count"], r["kinematics"]["showcase_count"], 0),
        ("visible_showcase_count", nat["visible_showcase_count"], r["kinematics"]["visible_showcase_count"], 0),
        ("cycle_time_min", nat["cycle_time_min"], r["kinematics"]["cycle_time_min"], 0.01),
        ("reading_dwell_sec", nat["reading_dwell_sec"], r["kinematics"]["reading_dwell_sec"], 0.05),
        ("bridge_emergence_clearance_m", nat["bridge_emergence_clearance_m"],
         r["elements"]["bridge_emergence_clearance_m"], 0.01),
        ("bridge_conflict_free", nat["bridge_conflict_free"], r["elements"]["bridge_conflict_free"], 0),
        ("stair_ok", nat["stair_ok"], r["elements"]["west_stair_step_rules_ok"], 0),   # 同口径：踏高 + 踏宽 + 级数
        ("west_stair_riser_m", nat["west_stair_riser_m"], r["elements"]["west_stair_riser_m"], 1e-3),
        ("eff_bridge_width_m", nat["eff_bridge_width_m"], r["crowd_flow"]["bridge"]["actual_width_m"], 1e-3),
        ("eff_bridge_center_y_m", nat["eff_bridge_center_y_m"], r["crowd_flow"]["bridge"]["effective_center_y_m"], 1e-3),
        ("eff_channel_width_b", nat["eff_channel_width_b"], r["crowd_flow"]["stairs_and_steps"]["effective_channel_width_b"], 1e-3),
        ("eff_pavilion_count", nat["eff_pavilion_count"], r["crowd_flow"]["pavilions"]["actual_count"], 0),
        ("peak_dwell_demand", nat["peak_dwell_demand"], r["crowd_flow"]["stairs_and_steps"]["peak_dwell_demand_persons"], 0),
        ("net_viewing_cap_05", nat["net_viewing_cap_05"], r["crowd_flow"]["stairs_and_steps"]["viewing_capacity_05_persons"], 0),
        ("pavilion_capacity_persons", nat["pavilion_capacity_persons"], r["crowd_flow"]["pavilions"]["capacity_persons"], 0),
        ("l5_ledger_error", snap["l5"].get("LedgerError"), r["ledger"]["ledger_error_m2"], 1e-9),
        ("l4b_pavilion_count", snap["l4b"].get("DetailPavilionCount"), r["crowd_flow"]["pavilions"]["actual_count"], 0),
        ("l4b_failed_parts", snap["l4b"].get("FailedPartCount"), 0, 0),
        ("l4b_shaft_cut_failures", snap["l4b"].get("ShaftCutFailures"), 0, 0),
        ("l5_score", snap["l5"].get("Score"), r["composite_score"], 1e-6),
    ]
    for nick, key in zip(("MarginReading", "MarginTier2", "MarginBridge", "MarginTier1"),
                         ("reading", "tier2", "bridge", "tier1")):
        pairs.append(("l5_"+nick, l5.get(nick), op["listeners"][key]["margin_db"], .001))
    for g in "SML":
        x, y, z = sizes.case_size(g)
        # Check the actual Center Box spans as well as the nominal list.
        count = sum(max(abs(a-x), abs(b-z), abs(dx-x), abs(dy-y), abs(dz-z)) < 1e-5
                    for a, b, (dx, dy, dz) in zip(nat["case_widths"], nat["case_heights"],
                                                   snap["geometry"]["case_dimensions"]))
        pairs.append(("cases_"+g, count, r["kinematics"]["grade_counts"][g], 0))
    rows = []
    for name, got, want, tol in pairs:
        if isinstance(want, bool):
            ok = got is not None and bool(got) == want
        else:
            try:
                ok = abs(float(got) - float(want)) <= tol + 1e-9
            except Exception:  # noqa: BLE001
                ok = False
        rows.append({"item": name, "gh": got, "core": want, "ok": ok})
    return rows


SWEEPS = [
    ("ChannelWidth", [0.8, 1.2, 1.6, 2.0]),
    ("ShowcaseSpeed", [0.03, 0.04, 0.06, 0.08, 0.10]),
    ("BridgeCenterY", [6.0, 6.7, 7.4, 8.0]),
]


CROWD_SWEEP_VALUES = [100, 165, 200, 240, 300, 550]


def run_sweeps(b, S, H):
    out = {}
    for nick, values in SWEEPS:
        slider = S[nick]
        default = float(str(slider.CurrentValue))
        rows = []
        for v in values:
            slider.SetSliderValue(System.Decimal(v))
            solve(b)
            snap = snapshot(b, H)
            snap["value"] = v
            rows.append(snap)
        slider.SetSliderValue(System.Decimal(default))
        out[nick] = rows
    solve(b)
    return out


def run_r10_sweep(b, S, H):
    import noise_control
    from dataclasses import replace
    rows = []
    keys = ["EnvironmentNoise", "ToothPlate", "CurvedBanks"]
    defaults = [float(str(S[k].CurrentValue)) for k in keys]
    try:
        for args in [(54, 1, 1), (59, 1, 1), (61, 1, 1), (63, 0, 1), (63, 1, 1), (59, 1, 0)]:
            for k, v in zip(keys, args):
                S[k].SetSliderValue(System.Decimal(v))
            solve(b)
            snap = snapshot(b, H)
            p = replace(default_params(), environment_noise_dba=args[0], tooth_plate_enabled=bool(args[1]),
                        curved_banks=bool(args[2]))
            op = noise_control.steady(p)
            hyd = lc.WaterLoopModel(p, lc.SiteGeometryBuilder(p)).evaluate_hydraulics()
            ok = (snap["l5"]["PumpGear"] == op["gear"] and snap["l5"]["OperatingFlow"] == op["flow_m3h"]
                  and snap["l5"]["PlateActive"] == int(op["teeth"])
                  and abs(snap["l5"]["WaterDBA"] - op["water_dba"]) < .001
                  and abs(snap["native"]["visible_length_m"] - hyd["visible_length_m"]) < .01
                  and abs(snap["native"]["throat_m"] - hyd["banks"]["min_width_m"]) < .001)
            rows.append(dict(inputs=dict(zip(keys, args)), l5=snap["l5"], native=snap["native"], ok=ok))
    finally:
        for k, v in zip(keys, defaults):
            S[k].SetSliderValue(System.Decimal(v))
        solve(b)
    return rows


def run_crowd_flow_sweep(b, S, H):
    slider = S["PeakFlow10Min"]
    default = int(round(float(str(slider.CurrentValue))))
    base_p = default_params()
    rows = []
    checks = []
    for q in CROWD_SWEEP_VALUES:
        slider.SetSliderValue(System.Decimal(q))
        solve(b)
        snap = snapshot(b, H)
        snap["value"] = q
        rows.append(snap)

        qp = lc.SiteParameters(
            peak_flow_10min=q,
            channel_width_b=base_p.channel_width_b,
            showcase_speed_mps=base_p.showcase_speed_mps,
            bridge_center_x=base_p.bridge_center_x,
            bridge_center_y=base_p.bridge_center_y,
            bridge_deck_z=base_p.bridge_deck_z,
            pool_trench_depth_m=base_p.pool_trench_depth_m,
        )
        core = lc.DualPeriodEvaluator(qp).evaluate_all("Crowd-%d" % q)
        cf, nat, geo = core["crowd_flow"], snap["native"], snap["geometry"]
        br_bb = geo["bridge"][0]
        st_bb = geo["stairs"][0]
        pairs = [
            ("eff_bridge_width_m", nat["eff_bridge_width_m"], cf["bridge"]["actual_width_m"], 1e-3),
            ("bridge_bbox_width_m", br_bb[4] - br_bb[1], cf["bridge"]["actual_width_m"], 1e-3),
            ("stair_bbox_width_m", st_bb[4] - st_bb[1], cf["stairs_and_steps"]["bridge_stair_width_m"], 1e-3),
            ("eff_bridge_center_y_m", nat["eff_bridge_center_y_m"], cf["bridge"]["effective_center_y_m"], 1e-3),
            ("bridge_bbox_center_y_m", 0.5 * (br_bb[1] + br_bb[4]), cf["bridge"]["effective_center_y_m"], 1e-3),
            ("bridge_width_deficit_m", nat["bridge_width_deficit_m"], cf["bridge"]["width_deficit_m"], 1e-3),
            ("eff_channel_width_b", nat["eff_channel_width_b"], cf["stairs_and_steps"]["effective_channel_width_b"], 1e-3),
            ("channel_velocity_mps", nat["channel_velocity_mps"], core["hydraulics"]["v_channel_mps"], 2e-3),
            ("peak_dwell_demand", nat["peak_dwell_demand"], cf["stairs_and_steps"]["peak_dwell_demand_persons"], 0),
            ("net_viewing_cap_05", nat["net_viewing_cap_05"], cf["stairs_and_steps"]["viewing_capacity_05_persons"], 0),
            ("viewing_deficit_persons", nat["viewing_deficit_persons"], cf["stairs_and_steps"]["viewing_deficit_persons"], 0),
            ("eff_pavilion_count", nat["eff_pavilion_count"], cf["pavilions"]["actual_count"], 0),
            ("pavilion_geom_count", len(geo["pavilions"]), cf["pavilions"]["actual_count"], 0),
            ("l4b_pavilion_count", snap["l4b"].get("DetailPavilionCount"), cf["pavilions"]["actual_count"], 0),
            ("pavilion_capacity_persons", nat["pavilion_capacity_persons"], cf["pavilions"]["capacity_persons"], 0),
            ("pavilion_shelter_deficit_m2", nat["pavilion_shelter_deficit_m2"], cf["pavilions"]["shelter_deficit_m2"], 1e-2),
            ("bridge_conflict_free", nat["bridge_conflict_free"], core["elements"]["bridge_conflict_free"], 0),
        ]
        for item, got, want, tol in pairs:
            ok = (bool(got) == want) if isinstance(want, bool) else (abs(float(got) - float(want)) <= tol + 1e-9)
            checks.append({"flow": q, "item": item, "gh": got, "core": want, "ok": ok})
    slider.SetSliderValue(System.Decimal(default))
    solve(b)
    return rows, checks


STAIR_GATE_DROPS = [0.45, 0.60, 1.50, 2.40]   # 滑杆范围 -1.0~2.5；0.45：Vera TK-V7R2-R3 的分歧例（2 级 × 0.15）


def run_stair_gate_sweep(b, B, H):
    """R7：总高差扫掠，逐值比对 GH 原生「西楼梯踏步合规」/ 踏高 与核心 west_stair_step_rules_ok / 踏高。"""
    slider = B["TotalDrop"]
    default = float(str(slider.CurrentValue))
    rows = []
    for v in STAIR_GATE_DROPS:
        row = {"total_drop_m": v}
        try:
            slider.SetSliderValue(System.Decimal(v))
            solve(b)
            gm = lc.GroundElementsModel(lc.SiteParameters(total_drop_m=v))
            row["gh_ok"] = bool(_values(_out(b, H["stair_ok"]))[0])
            row["gh_riser_m"] = _num(_out(b, H["stair_riser"]))[0]
            row["core_ok"] = gm.west_stair_step_rules_ok()
            row["core_riser_m"] = gm.west_stair_design()["riser_m"]
            row["ok"] = row["gh_ok"] == row["core_ok"] and abs(row["gh_riser_m"] - row["core_riser_m"]) <= 1e-6
        except Exception:  # noqa: BLE001
            row["error"], row["ok"] = traceback.format_exc(), False
        rows.append(row)
    slider.SetSliderValue(System.Decimal(default))
    solve(b)
    return rows


def faint_base_wires(b, base_sliders):
    """基准滑杆连出的线设为淡显，画布只突出可调参数链。"""
    ids = set(str(sl.InstanceGuid) for sl in base_sliders)
    for obj in b.objects:
        params = list(obj.Params.Input) if hasattr(obj, "Params") else ([obj] if hasattr(obj, "Sources") else [])
        for prm in params:
            prm = impl(prm)
            if any(str(src.InstanceGuid) in ids for src in prm.Sources):
                prm.WireDisplay = Grasshopper.Kernel.GH_ParamWireDisplay.faint


def style_cross_group_wires(b, groups):
    """跨组连线（滑杆→各层、层间互连）设为淡显，组内链路保持实线；只改 WireDisplay，不改拓扑。"""
    owner = {}
    for gi, (_title, members, _argb) in enumerate(groups):
        for m in members:
            owner[str(m.InstanceGuid)] = gi
            if hasattr(m, "Params"):
                for prm in list(m.Params.Input) + list(m.Params.Output):
                    owner[str(impl(prm).InstanceGuid)] = gi
    n = 0
    for obj in b.objects:
        params = list(obj.Params.Input) if hasattr(obj, "Params") else ([obj] if hasattr(obj, "Sources") else [])
        for prm in params:
            prm = impl(prm)
            gi = owner.get(str(prm.InstanceGuid))
            if gi is None:
                continue
            for src in prm.Sources:
                sg = owner.get(str(src.InstanceGuid))
                if sg is not None and sg != gi:
                    prm.WireDisplay = Grasshopper.Kernel.GH_ParamWireDisplay.faint
                    n += 1
                    break
    return n


def restack_columns(b, gap=30.0):
    """按实际电池高度重排每一列，避免长端口电池互相压住；面板与滑杆同样参与。"""
    cols = {}
    for obj in b.objects:
        if isinstance(obj, GH_Scribble):
            continue
        att = obj.Attributes
        att.PerformLayout()
        cols.setdefault(int(round(att.Pivot.X)), []).append(obj)
    for x, objs in cols.items():
        objs.sort(key=lambda o: o.Attributes.Pivot.Y)
        y = objs[0].Attributes.Pivot.Y
        for o in objs:
            att = o.Attributes
            dy = att.Pivot.Y - att.Bounds.Y
            att.Pivot = SD.PointF(float(x), float(y + dy))
            att.ExpireLayout()
            att.PerformLayout()
            y = att.Bounds.Bottom + gap


def finish_groups(b, groups):
    gs = []
    for title, members, argb in groups:
        gs.append(b.group(title, members, argb))
    return gs


def verify_roundtrip(path):
    """用 GH_IO 读回文件，统计电池数、连线数与关键端口名。"""
    arch = GH_IO.Serialization.GH_Archive()
    ok = arch.ReadFromFile(path)
    root = impl(arch.GetRootNode)
    defn = impl(root.FindChunk("Definition"))
    objs = impl(defn.FindChunk("DefinitionObjects"))
    count = objs.GetInt32("ObjectCount")
    names, nicks, wires, py = {}, set(), 0, 0
    for i in range(count):
        ch = impl(objs.FindChunk("Object", i))
        name = ch.GetString("Name")
        if str(ch.GetGuid("GUID")) == G["slider"]:
            name = "Number Slider"
        names[name] = names.get(name, 0) + 1
        if name == "Python 3 Script":
            py += 1
        cont = ch.FindChunk("Container")
        cont = impl(cont) if cont is not None else None
        if cont is None:
            continue
        if cont.ItemExists("NickName"):
            nicks.add(cont.GetString("NickName"))

        def walk(c):
            n = 0
            for it in c.Items:
                if it.Name == "Source":
                    n += 1
            for sub in c.Chunks:
                sub = impl(sub)
                if sub.Name in ("param_input", "InputParam", "param_output", "OutputParam"):
                    if sub.ItemExists("NickName"):
                        nicks.add(sub.GetString("NickName"))
                n += walk(sub)
            return n

        wires += walk(cont)
    return {"read_ok": bool(ok), "object_count": count, "wire_count": wires, "python_components": py,
            "by_type": names, "nicknames": sorted(nicks)}


GROUP_KEYS = (
    ("0a", "0a_crowd_master"), ("0b", "0b_base"), ("0 ", "0_params"), ("L1b", "1b_crowd_coupling"),
    ("L1", "1_L1_step"), ("L2", "2_L2_water"),
    ("L3", "3_L3_rail"), ("L4b", "4b_L4b_pavilions"), ("L4", "4_L4_elements"), ("L5", "5_L5_metrics"),
    ("L6", "6_L6_section"),
    ("输出", "7_out_ports"),
)


def group_key(title, i):
    """由 GH_Group 标题得到序号+英文短名（用于 group_<key>.png）。"""
    for pre, key in GROUP_KEYS:
        if title.startswith(pre):
            return key
    return "x%d_group" % i


def capture_groups(canvas, doc, folder, groups, pad=30):
    """对每个 GH_Group 按其 Bounds（外扩 pad px）各导出一张 zoom=1.0 的图。"""
    GH_ImageSettings = Grasshopper.GUI.Canvas.GH_Canvas.GH_ImageSettings
    if not groups:
        groups = [o for o in doc.Objects if o.GetType().Name == "GH_Group"]
    out = []
    for i, g in enumerate(groups):
        g = impl(g)
        title = str(g.NickName)
        key = group_key(title, i)
        entry = {"index": i, "key": key, "title": title, "files": []}
        try:
            att = g.Attributes
            att.ExpireLayout()
            att.PerformLayout()
            r = att.Bounds
            rect = SD.Rectangle(int(r.X) - pad, int(r.Y) - pad, int(r.Width) + 2 * pad, int(r.Height) + 2 * pad)
            entry["bounds"] = [rect.X, rect.Y, rect.Width, rect.Height]
            sub = os.path.join(folder, "g_" + key)
            if not os.path.isdir(sub):
                os.makedirs(sub)
            st = GH_ImageSettings(sub, "grp_" + key, "png")
            for prop, val in (("Zoom", 1.0), ("BackColour", SD.Color.White)):
                setattr(st, prop, val)
            ret = canvas.GenerateHiResImage(rect, st)
            files = ret[0] if isinstance(ret, tuple) else ret
            entry["files"] = [str(f) for f in files] if files is not None else []
        except Exception as exc:  # noqa: BLE001
            entry["error"] = "%s: %s" % (type(exc).__name__, exc)
        out.append(entry)
    return out


def capture_canvas(doc, folder, groups=None):
    """打开 GH 编辑器，把整张画布按 1:1 与 0.5 缩放导出高清 PNG（需要图形界面）。"""
    try:
        GH_ImageSettings = Grasshopper.GUI.Canvas.GH_Canvas.GH_ImageSettings
        GH_PLUGIN.ShowEditor()
        Grasshopper.Instances.DocumentServer.AddDocument(doc)
        canvas = Grasshopper.Instances.ActiveCanvas
        canvas.Document = doc
        doc.Enabled = True
        doc.NewSolution(True)
        canvas.Refresh()
        if not os.path.isdir(folder):
            os.makedirs(folder)
        bb = doc.BoundingBox(False)
        rect = SD.Rectangle(int(bb.X) - 60, int(bb.Y) - 60, int(bb.Width) + 120, int(bb.Height) + 120)
        results = {}
        for label, zoom in (("full", 1.0), ("half", 0.5)):
            st = GH_ImageSettings(folder, "gh_canvas_" + label, "png")
            for prop, val in (("Zoom", zoom), ("BackColour", SD.Color.White), ("TileSize", SD.Size(4000, 4000))):
                try:
                    setattr(st, prop, val)
                except Exception as exc:  # noqa: BLE001
                    LOG.append("GH_ImageSettings.%s 只读：%s" % (prop, exc))
            ret = canvas.GenerateHiResImage(rect, st)
            files = ret[0] if isinstance(ret, tuple) else ret
            results[label] = [str(f) for f in files] if files is not None else []
        grp = capture_groups(canvas, doc, folder, groups)
        return {"ok": any(results.values()), "files": results, "groups": grp}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "reason": "%s: %s" % (type(exc).__name__, exc)}


def main():
    report = {"success": False, "log": LOG}
    try:
        b = Builder()
        p, S, B, groups = build(b)
        H = build_l1_l2(b, S, B, groups)  # noqa: N806
        H = build_crowd_coupling(b, p, S, B, H, groups)
        H = build_l2(b, S, B, H, groups)
        H = build_l3(b, S, B, H, groups)
        H = build_l4(b, S, B, H, groups)
        H = build_l4b(b, S, H, groups)
        H = build_l5(b, S, H, groups)
        H = build_l6_and_outputs(b, S, B, H, groups)
        title = b.scribble("流觞曲水 V2 · 原生电池参数化定义（主控人流全局联动 + L1→L6）", 0, -430, 40)
        sub = b.scribble("PeakFlow10Min 主控人流→L1b 原生联动(桥宽/避让Y·西踏步·干踏面·亭簇)→L1..L6 几何、L4b 亭簇深化与 Python 指标层",
                         0, -360, 16)
        b.objects.extend([])
        faint_base_wires(b, [v for k, v in B.items() if not k.startswith("_")])
        report["faint_cross_group_params"] = style_cross_group_wires(b, groups)
        restack_columns(b)
        gh_groups = finish_groups(b, groups)
        solve(b)
        msgs = []
        for obj in b.objects:
            if hasattr(obj, "RuntimeMessageLevel"):
                lvl = str(obj.RuntimeMessageLevel)
                if lvl in ("Error", "Warning"):
                    msgs.append({"nick": obj.NickName, "level": lvl,
                                 "msg": [str(x) for x in obj.RuntimeMessages(obj.RuntimeMessageLevel)]})
        report["runtime_messages"] = msgs
        base = snapshot(b, H)
        report["default"] = base
        report["compare_with_core"] = compare_with_core(base)
        report["r10_jet_check"] = check_rated_nappes(base["geometry"])
        report["sweeps"] = run_sweeps(b, S, H)
        report["r10_sweep"] = run_r10_sweep(b, S, H)
        crowd_rows, crowd_checks = run_crowd_flow_sweep(b, S, H)
        report["crowd_flow_sweep"] = crowd_rows
        report["crowd_flow_compare"] = crowd_checks
        report["stair_gate_sweep"] = run_stair_gate_sweep(b, B, H)
        io = GH_DocumentIO(b.doc)
        report["saved_gh"] = bool(io.SaveQuiet(OUT_GH))
        report["saved_ghx"] = bool(io.SaveQuiet(OUT_GHX))
        report["roundtrip_gh"] = verify_roundtrip(OUT_GH)
        report["roundtrip_ghx"] = verify_roundtrip(OUT_GHX)
        report["builder_objects"] = len(b.objects)
        report["builder_wires"] = b.wires
        report["canvas_capture"] = capture_canvas(b.doc, CAPTURE_TMP, gh_groups) \
            if os.environ.get("GH_CAPTURE") == "1" else {"ok": False, "reason": "未请求"}
        report["success"] = (report["saved_gh"] and report["roundtrip_gh"]["read_ok"]
                             and all(row["ok"] for row in report["compare_with_core"])
                             and report["r10_jet_check"]["ok"]
                             and all(row["ok"] for row in report["r10_sweep"])
                             and all(row["ok"] for row in report["crowd_flow_compare"])
                             and all(row["ok"] for row in report["stair_gate_sweep"])
                             and not [mm for mm in msgs if mm["level"] == "Error"])
    except Exception:  # noqa: BLE001
        report["error"] = traceback.format_exc()
    with open(OUT_REPORT, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=1, default=str)
    return report


if __name__ == "__main__":
    main()


# <<PART3>>
