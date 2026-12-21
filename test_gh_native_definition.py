"""原生 Grasshopper 定义（.ghx）离线校验：不依赖 Rhino，直接解析 XML。

由 build_gh_definition.py 在 Rhino 8 内生成；本测试保证：
- 只有 2 个 Python 3 电池（L5 指标、L4b 亭簇深化），其余为原生电池；
- L4b 的亭数接 L1b 原生「实际亭数(3..5)」，Shell* 滑杆接入，PavilionBreps 进入 L4_ElementBreps；
- 两个 Python 电池运行时从 GH 文档目录找模块（不再只认生成时绝对路径）；
- 关键原生电池都在（Series / Range / Graph Mapper / Loft / Extrude / Divide Curve / Area / Evaluate Length …）；
- AGENTS.md 规定的 14 个输入滑杆与 11 个输出端口名齐全；
- 每条连线的 Source 都指向文件内真实存在的输出端；
- 滑杆默认值与 V2-A SiteParameters 一致；
- gh_build_report.json 中原生结果与 liushang_core 逐项吻合。
"""

import json
import os
import xml.etree.ElementTree as ET

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
GHX = os.path.join(HERE, "liushang_qushui_v2_native.ghx")
REPORT = os.path.join(HERE, "gh_build_report.json")
SLIDER = "57da07bd-ecab-415d-9d86-af36d7073abc"
PY3 = "719467e6-7cf5-4848-99b0-c5dd57e5442c"
INPUTS = ["ChannelWidth", "ChannelDepth", "PumpFlowM3H", "RailLength", "HeightUp", "DepthDown", "ArmLength",
          "ShowcaseSpacing", "ShowcaseSpeed", "BridgeCenterX", "BridgeCenterY", "BridgeDeckZ", "PavilionCount",
          "TimeSec"]
SHELL_SLIDERS = ["ShellCrownRatio", "ShellPeakU", "ShellPeakV", "ShellRibSpacingM",
                 "ShellSkylightPattern", "ShellSkylightLength"]
OUTPUTS = ["L1_StepPolylines", "L1_ZoneBreps", "L2_VisibleWaterPath", "L2_HiddenReturnPipe", "L2_WeirLines",
           "L3_RailCurve", "L3_ShowcaseBreps", "L3_SupportArms", "L4_ElementBreps", "L5_MetricsReport",
           "L6_SectionLines"]
REQUIRED_NATIVE = ["Series", "Range", "Graph Mapper", "Loft", "Extrude", "Divide Curve", "Area", "Evaluate Length",
                   "Rectangle", "Ruled Surface", "Brep | Plane", "Center Box", "Domain Box", "Panel", "Group",
                   "Mass Addition", "Dispatch"]

pytestmark = pytest.mark.skipif(not os.path.exists(GHX), reason="先在 Rhino 8 运行 run_gh_build.ps1 生成 .ghx")


def _item(chunk, name):
    items = chunk.find("items")
    if items is None:
        return None
    for it in items.findall("item"):
        if it.get("name") == name:
            return it.text
    return None


def _chunk(chunk, name):
    chunks = chunk.find("chunks")
    if chunks is None:
        return None
    for ch in chunks.findall("chunk"):
        if ch.get("name") == name:
            return ch
    return None


@pytest.fixture(scope="module")
def ghx():
    root = ET.parse(GHX).getroot()
    defobjs = next(ch for ch in root.iter("chunk") if ch.get("name") == "DefinitionObjects")
    objects = [ch for ch in defobjs.find("chunks").findall("chunk") if ch.get("name") == "Object"]
    parsed = []
    for obj in objects:
        cont = _chunk(obj, "Container")
        parsed.append({
            "guid": _item(obj, "GUID"),
            "name": _item(obj, "Name"),
            "nick": _item(cont, "NickName") if cont is not None else None,
            "node": cont,
        })
    instance_ids = set()
    sources = []
    for ch in root.iter("chunk"):
        iid = _item(ch, "InstanceGuid")
        if iid:
            instance_ids.add(iid)
        items = ch.find("items")
        if items is not None:
            sources += [it.text for it in items.findall("item") if it.get("name") == "Source"]
    return {"objects": parsed, "ids": instance_ids, "sources": sources,
            "count": int(_item(defobjs, "ObjectCount"))}


def test_object_count_matches_header(ghx):
    assert ghx["count"] == len(ghx["objects"])
    assert ghx["count"] >= 250


def test_python_components_are_l5_and_l4b(ghx):
    py = [o for o in ghx["objects"] if o["guid"] == PY3]
    assert len(py) == 2
    assert sorted(o["nick"].split()[0] for o in py) == ["L4b", "L5"]
    natives = [o for o in ghx["objects"] if o["guid"] != PY3 and o["name"] not in ("Group", "Scribble", "Panel")]
    assert len(natives) >= 40 * len(py)


def test_required_native_components_present(ghx):
    names = {o["name"] for o in ghx["objects"]}
    missing = [n for n in REQUIRED_NATIVE if n not in names]
    assert not missing, missing


def test_agents_port_names(ghx):
    sliders = {o["nick"] for o in ghx["objects"] if o["guid"] == SLIDER}
    assert set(INPUTS) <= sliders
    assert set(SHELL_SLIDERS) <= sliders
    nicks = {o["nick"] for o in ghx["objects"]}
    assert set(OUTPUTS) <= nicks


def test_every_wire_has_a_real_source(ghx):
    assert len(ghx["sources"]) >= 300
    dangling = [s for s in ghx["sources"] if s not in ghx["ids"]]
    assert not dangling


def test_slider_defaults_match_site_parameters(ghx):
    from liushang_core import build_default_comparison_schemes
    p = dict(build_default_comparison_schemes())[next(n for n, _ in build_default_comparison_schemes()
                                                      if n.startswith("V2-A"))]
    want = {"ChannelWidth": p.channel_width_b, "ShowcaseSpeed": p.showcase_speed_mps,
            "BridgeCenterX": p.bridge_center_x, "BridgeCenterY": p.bridge_center_y,
            "BridgeDeckZ": p.bridge_deck_z, "ArmLength": p.arm_length_m, "PoolWaterZ": p.pool_water_z,
            "PoolBottomZ": p.pool_bottom_z, "TotalDrop": p.total_drop_m}
    got = {}
    for o in ghx["objects"]:
        if o["guid"] == SLIDER and o["nick"] in want:
            sl = _chunk(o["node"], "Slider")
            got[o["nick"]] = float(_item(sl, "Value"))
    for k, v in want.items():
        assert got[k] == pytest.approx(v, abs=1e-6), k


def _slider_values(ghx):
    out = {}
    for o in ghx["objects"]:
        if o["guid"] == SLIDER:
            out[o["nick"]] = float(_item(_chunk(o["node"], "Slider"), "Value"))
    return out


def test_shell_slider_defaults_match_pavilion_detail(ghx):
    from pavilion_detail import ShellRoofParameters
    d = ShellRoofParameters()
    got = _slider_values(ghx)
    want = {"ShellCrownRatio": d.crown_ratio, "ShellPeakU": d.peak_u, "ShellPeakV": d.peak_v,
            "ShellRibSpacingM": d.rib_spacing_m, "ShellSkylightPattern": d.skylight_pattern,
            "ShellSkylightLength": d.skylight_length_ratio}
    for k, v in want.items():
        assert got[k] == pytest.approx(v, abs=1e-6), k


def _params(node, kinds):
    """{nickname: (instance_guid, [sources])} for parameter chunks under a component."""
    out = {}
    for ch in node.iter("chunk"):
        if ch.get("name") in kinds:
            items = ch.find("items")
            srcs = [it.text for it in items.findall("item") if it.get("name") == "Source"] if items is not None else []
            out[_item(ch, "NickName")] = (_item(ch, "InstanceGuid"), srcs)
    return out


def _by_nick(ghx, nick):
    hits = [o for o in ghx["objects"] if o["nick"] == nick]
    assert len(hits) == 1, (nick, len(hits))
    return hits[0]


def _l4b(ghx):
    return next(o for o in ghx["objects"] if o["guid"] == PY3 and o["nick"].startswith("L4b"))


def test_l4b_inputs_follow_crowd_coupled_count_and_shell_sliders(ghx):
    l4b = _l4b(ghx)
    ins = _params(l4b["node"], ("InputParam", "param_input"))
    assert list(ins)[:7] == ["EffPavilionCount"] + SHELL_SLIDERS
    eff = _params(_by_nick(ghx, "实际亭数(3..5)")["node"], ("param_output", "OutputParam"))
    assert ins["EffPavilionCount"][1] == [eff["R"][0]]
    slider_ids = {o["nick"]: _item(o["node"], "InstanceGuid") for o in ghx["objects"] if o["guid"] == SLIDER}
    for nick in SHELL_SLIDERS:
        assert ins[nick][1] == [slider_ids[nick]], nick


def test_l4_element_breps_take_l4b_not_template_boxes(ghx):
    outs = _params(_l4b(ghx)["node"], ("OutputParam", "param_output"))
    for nick in ("PavilionBreps", "PavilionMeshes", "MeshFallbackCount", "FailedPartCount", "L4b_Report"):
        assert nick in outs, nick
    term = _by_nick(ghx, "L4_ElementBreps")["node"]
    srcs = [it.text for it in term.find("items").findall("item") if it.get("name") == "Source"]
    assert outs["PavilionBreps"][0] in srcs
    templ = _params(_by_nick(ghx, "取前实际亭数座")["node"], ("param_output", "OutputParam"))
    assert not {gid for gid, _ in templ.values()} & set(srcs)


def test_python_batteries_resolve_modules_from_document_folder(ghx):
    import base64
    for o in ghx["objects"]:
        if o["guid"] != PY3:
            continue
        script = next(ch for ch in o["node"].iter("chunk") if ch.get("name") == "Script")
        text = base64.b64decode(_item(script, "Text")).decode("utf-8")
        assert "OnPingDocument" in text, o["nick"]
        assert text.index("OnPingDocument") < text.index("import liushang_core" if "L5" in o["nick"]
                                                         else "import pavilion_detail")


def test_build_report_native_equals_core():
    rep = json.load(open(REPORT, encoding="utf-8"))
    assert rep["success"] is True
    assert not [m for m in rep["runtime_messages"] if m["level"] == "Error"]
    bad = [row for row in rep["compare_with_core"] if not row["ok"]]
    assert not bad, bad
    assert rep["roundtrip_gh"]["object_count"] == rep["roundtrip_ghx"]["object_count"]
    assert rep["roundtrip_gh"]["wire_count"] == rep["roundtrip_ghx"]["wire_count"]


def test_sweeps_cover_three_parameters():
    rep = json.load(open(REPORT, encoding="utf-8"))
    assert set(rep["sweeps"]) == {"ChannelWidth", "ShowcaseSpeed", "BridgeCenterY"}
    cw = rep["sweeps"]["ChannelWidth"]
    areas = [s["native"]["channel_water_area_m2"] for s in cw]
    assert areas == sorted(areas)
    by = {s["value"]: s["l5"]["BridgeOK"] for s in rep["sweeps"]["BridgeCenterY"]}
    assert by[6.7] is True and by[8.0] is False


def test_crowd_flow_master_slider_and_sweep_parity(ghx):
    sliders = {}
    for o in ghx["objects"]:
        if o["guid"] == SLIDER and o["nick"] == "PeakFlow10Min":
            sl = _chunk(o["node"], "Slider")
            sliders["PeakFlow10Min"] = float(_item(sl, "Value"))
    assert sliders.get("PeakFlow10Min") == pytest.approx(165.0)

    rep = json.load(open(REPORT, encoding="utf-8"))
    checks = rep.get("crowd_flow_compare", [])
    assert len(checks) >= 6 * 10
    bad = [row for row in checks if not row["ok"]]
    assert not bad, bad

    by_flow = {row["value"]: row for row in rep["crowd_flow_sweep"]}
    assert set(by_flow) >= {100, 165, 200, 240, 300, 550}
    assert len(by_flow[100]["geometry"]["pavilions"]) == 3
    assert len(by_flow[165]["geometry"]["pavilions"]) == 4
    assert len(by_flow[240]["geometry"]["pavilions"]) == 5

    def _box_w(bb):
        return bb[4] - bb[1]

    def _box_cy(bb):
        return 0.5 * (bb[1] + bb[4])

    assert _box_w(by_flow[165]["geometry"]["bridge"][0]) == pytest.approx(1.40, abs=1e-3)
    assert _box_w(by_flow[240]["geometry"]["bridge"][0]) == pytest.approx(1.68, abs=1e-3)
    assert _box_w(by_flow[240]["geometry"]["stairs"][0]) == pytest.approx(1.68, abs=1e-3)
    assert _box_cy(by_flow[240]["geometry"]["bridge"][0]) == pytest.approx(6.61, abs=1e-3)
    assert _box_w(by_flow[300]["geometry"]["bridge"][0]) == pytest.approx(1.80, abs=1e-3)
    assert by_flow[300]["native"]["bridge_width_deficit_m"] == pytest.approx(0.15, abs=1e-3)
    assert by_flow[240]["native"]["channel_water_area_m2"] < by_flow[165]["native"]["channel_water_area_m2"]
    assert by_flow[550]["native"]["peak_dwell_demand"] == pytest.approx(317.0)
    assert by_flow[550]["native"]["viewing_deficit_persons"] == pytest.approx(0.0)  # R4 楼梯取代坡道（原 21）
    for flow, n in ((100, 3), (165, 4), (240, 5)):
        assert by_flow[flow]["l4b"]["DetailPavilionCount"] == n


def test_build_report_l4b_geometry():
    """L4b in Rhino: part count equals the offline module; Brep conversion expected to succeed."""
    from pavilion_detail import ShellRoofParameters, default_specs, pavilion_detail_parts
    rep = json.load(open(REPORT, encoding="utf-8"))
    l4b = rep["default"]["l4b"]
    # Expected from the design, not from pavilion_detail_parts (Vera TK-V7R2): per pavilion
    # shell 1 + gutter 1 + ring beams 4 + ribs n + cap plates 4 + brackets 4 + leaders 2 + spouts 2
    # + base plates 4 + footings 4 + posts 4 + 2 per rooflight (kerb + glass):
    # pav 1: 7 ribs, 4 lights -> 45; pav 2: 6, 3 -> 42; pav 3: 5, 2 -> 39; pav 4: 4, 2 -> 38
    want = 45 + 42 + 39 + 38
    assert l4b["DetailPavilionCount"] == 4
    assert l4b["PartCount"] == want
    assert l4b["FailedPartCount"] == 0
    assert l4b["MeshFallbackCount"] == 0, l4b["report"]  # if not 0: which parts are in the report
    assert l4b["brep_count"] == want
    rows = {r["item"]: r for r in rep["compare_with_core"]}
    assert rows["l4b_pavilion_count"]["ok"] and rows["l4b_failed_parts"]["ok"]



def test_west_stair_replaces_ramp_in_l4_and_l5(ghx):
    """TK-7Q4M-R4：L4 坡道四段 Domain Box -> 西楼梯顶平台 + 6 级；1:12 校验 -> 踏步规范校验；L5 RampOK -> StairOK。"""
    nicks = {o["nick"] for o in ghx["objects"]}
    assert "西楼梯踏步合规" in nicks and "≤ 1:12" not in nicks
    stair_boxes = [o for o in ghx["objects"] if o["name"] == "Domain Box"
                   and (o["nick"] or "").startswith(("西楼梯第", "西楼梯顶平台("))]
    assert len(stair_boxes) == 7
    l5 = next(o for o in ghx["objects"] if o["guid"] == PY3 and o["nick"].startswith("L5"))
    outs = _params(l5["node"], ("OutputParam", "param_output"))
    assert "StairOK" in outs and "RampOK" not in outs
    term = _by_nick(ghx, "L4_ElementBreps")["node"]
    srcs = {it.text for it in term.find("items").findall("item") if it.get("name") == "Source"}
    for box in stair_boxes:
        out_ids = {gid for gid, _ in _params(box["node"], ("param_output", "OutputParam")).values()}
        assert out_ids & srcs, box["nick"]


def test_build_report_west_stair_checks():
    rep = json.load(open(REPORT, encoding="utf-8"))
    rows = {r["item"]: r for r in rep["compare_with_core"]}
    assert rows["stair_ok"]["ok"] and rows["west_stair_riser_m"]["ok"]
    assert rep["default"]["native"]["stair_ok"] is True
    assert rep["default"]["native"]["net_viewing_area_m2"] == pytest.approx(119.02, abs=0.01)  # R6 踏宽 0.30（R5 118.90）


def test_lecterns_and_lift_in_l4(ghx):
    """TK-7Q4M-R5/R6：诗牌 Center Box -> 竹简阅读台外包；升降平台逐构件 Domain Box（R6 不再有整块井道盒）。"""
    from liushang_core import GroundElementsModel, SiteParameters
    nicks = {o["nick"] for o in ghx["objects"]}
    assert "南臂竹简阅读台 ×2（读者面南）" in nicks and "东臂竹简阅读台 ×1（读者面东）" in nicks
    assert "南臂诗牌 ×2（面北）" not in nicks
    assert not [o for o in ghx["objects"] if o["name"] == "Domain Box" and o["nick"] == "西侧升降平台"]
    want = {p.label for p in GroundElementsModel(SiteParameters()).build_west_lift_parts()}
    boxes = [o for o in ghx["objects"] if o["name"] == "Domain Box" and o["nick"] in want]
    assert {o["nick"] for o in boxes} == want                      # incl. the three sills
    term = _by_nick(ghx, "L4_ElementBreps")["node"]
    srcs = {it.text for it in term.find("items").findall("item") if it.get("name") == "Source"}
    for box in boxes:
        out_ids = {gid for gid, _ in _params(box["node"], ("param_output", "OutputParam")).values()}
        assert out_ids & srcs, box["nick"]
    assert "西楼梯+升降台+阅读台+镜池+踏步占地" in nicks


def test_l1_zone_breps_use_shaft_cut_tiers(ghx):
    """R6（Vera R2）：L1_ZoneBreps 不再直连未裁切的原生踏面与立面，改接 L4b ShaftCutTiers。"""
    outs = _params(_l4b(ghx)["node"], ("OutputParam", "param_output"))
    assert "ShaftCutTiers" in outs and "ShaftCutFailures" in outs
    term = _by_nick(ghx, "L1_ZoneBreps")["node"]
    srcs = {it.text for it in term.find("items").findall("item") if it.get("name") == "Source"}
    assert outs["ShaftCutTiers"][0] in srcs
    for nick in ("踏面落到标高", "Extrude 台阶立面"):
        native = {gid for gid, _ in _params(_by_nick(ghx, nick)["node"], ("param_output", "OutputParam")).values()}
        assert not native & srcs, nick


def test_west_stair_guards_in_l4(ghx):
    """Vera TK-V7R2：原生定义补上西楼梯扶手（逐级分段）、立柱与顶平台东缘护栏。"""
    guards = [o for o in ghx["objects"] if o["name"] == "Domain Box"
              and (o["nick"] or "").startswith(("西楼梯扶手", "西楼梯顶平台东缘护栏"))]
    assert len(guards) == 2 * 6 + 2 * 3 + 1
    term = _by_nick(ghx, "L4_ElementBreps")["node"]
    srcs = {it.text for it in term.find("items").findall("item") if it.get("name") == "Source"}
    for box in guards:
        out_ids = {gid for gid, _ in _params(box["node"], ("param_output", "OutputParam")).values()}
        assert out_ids & srcs, box["nick"]


def test_west_stair_compliance_gate_is_code_rules_only(ghx):
    """R6：西楼梯原生合规门 = 踏高 0.10~0.15 且踏宽 ≥ 0.30；2h+b 舒适区（经验）单列，不进合规门。"""
    nicks = {o["nick"] for o in ghx["objects"]}
    assert {"踏宽 b ≥ 0.30", "2h+b 舒适区(经验)", "西楼梯踏步合规"} <= nicks


def test_west_stair_gate_counts_risers_natively(ghx):
    """R7（Vera R3）：原生踏步门现算级数 n = Ceiling(总高/0.15) 并校 3 ≤ n ≤ 18（与核心同口径）。"""
    nicks = {o["nick"] for o in ghx["objects"]}
    assert {"级数 n (Ceiling)", "n ≥ 3", "n ≤ 18", "AND 级数", "踏高 h = 总高 / n"} <= nicks
    assert not [n for n in nicks if (n or "").startswith("踏高 h = 总高 / ") and n.endswith(" 级")]


def test_build_report_stair_gate_sweep_matches_core():
    """R7：TotalDrop 扫掠（含 Vera 的 0.45 m 分歧例）逐值 GH 门 = 核心门。"""
    rep = json.load(open(REPORT, encoding="utf-8"))
    rows = {r["total_drop_m"]: r for r in rep["stair_gate_sweep"]}
    assert 0.45 in rows and rows[0.45]["gh_ok"] is False and rows[0.45]["core_ok"] is False
    assert all(r["ok"] for r in rows.values()), rows


def _pre_r10_archive():
    """只认 22213c2 的完整旧档。任一文件发生改变，就必须验证新定义。"""
    import hashlib
    from pathlib import Path
    return all(hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest for path, digest in (
        (REPORT, "3e89a4e5ff72f760929fa12cbd86da07e53b77f84b38914f39ad0e7f195f391e"),
        (GHX, "5dd5d9a7c6c32ee489b076d4093daa20645dff58caa928f60b7274b212e23dcd")))


@pytest.mark.skipif(_pre_r10_archive(), reason="22213c2 旧 GHX，待 Rhino 8 重建 R10 端口")
def test_r10_ghx_native_banks_and_sizes(ghx):
    values = _slider_values(ghx)
    for k, v in dict(CurvedBanks=1, BankProjection=.82, EnvironmentNoise=59., ToothPlate=1, WeirWidth=2.).items():
        assert values[k] == pytest.approx(v)
    nicks = {o["nick"] for o in ghx["objects"]}
    assert {"R10 柜宽 MSML", "R10 柜高 MSML", "抛物线右支 0.5+0.5t", "R10 渠心曲线", "R10 明渠净水面", "PumpGear",
            "OperatingFlow", "PlateActive", "WaterDBA", "MarginReading", "MarginBridge", "MarginTier2",
            "MarginTier1", "ChannelClear", "HeadRiseMM", "FreeboardMM", "SubmergeMarginMM"} <= nicks


@pytest.mark.skipif(_pre_r10_archive(), reason="22213c2 旧报告，待 Rhino 8 执行 R10 扫掠")
def test_r10_report_operating_points():
    rep = json.load(open(REPORT, encoding="utf-8"))
    rows = {r["item"]: r for r in rep["compare_with_core"]}
    assert len(rows) == 45 and all(r["ok"] for r in rows.values())
    assert rows["rail_z_up_m"]["ok"] and rows["rail_z_down_m"]["ok"]
    jets = rep["r10_jet_check"]
    assert (jets["ok"], jets["count"], jets["point_count"]) == (True, 3, 27)
    assert jets["max_error_m"] < .001
    geometry = rep["default"]["geometry"]
    dims = geometry["case_dimensions"]
    assert len(dims) == len(geometry["cases"]) == 19
    sizes = {"S": (.60, .44, .26), "M": (.80, .44, .34), "L": (1.04, .44, .38)}
    for actual, grade in zip(dims, "MSML"*4 + "MSM"):
        assert actual == pytest.approx(sizes[grade], abs=1e-5)
    for k, v in dict(throat_m=1.18, channel_water_area_m2=57.39, cases_S=5, cases_M=10, cases_L=4,
                     l5_PumpGear=2, l5_OperatingFlow=173, l5_WaterDBA=57.236, l5_PlateActive=0,
                     l5_MarginReading=-14.437, l5_MarginTier2=-12.196, l5_MarginBridge=-3.483,
                     l5_MarginTier1=1.236, l5_SubmergeMarginMM=30, l5_ChannelClear=1.18,
                     l5_HeadRiseMM=20.742, l5_FreeboardMM=29.258).items():
        assert rows[k]["ok"] and rows[k]["gh"] == pytest.approx(v, abs=.001)
    sweep = rep["r10_sweep"]
    assert all(s["ok"] for s in sweep)
    assert [s["l5"]["PumpGear"] for s in sweep] == [1, 2, 3, 3, 3, 2]
    assert [s["l5"]["PlateActive"] for s in sweep] == [0, 0, 0, 0, 1, 0]
    assert sweep[-1]["native"]["visible_length_m"] == pytest.approx(67.62, abs=.01)



def test_builder_sinks_native_xz_loop_by_bracket_drop():
    """R12（离线，读生成脚本源码；生成脚本需 Rhino 才能导入）：原生 L3「XZ 闭环轨道」输出水下导轨环路。

    .ghx 需在 Rhino 8 中由 run_gh_build.ps1 重建后才带上这些电池；这里先锁住生成脚本与 core 一致。
    """
    import re
    from liushang_core import SiteParameters
    src = open(os.path.join(HERE, "build_gh_definition.py"), encoding="utf-8").read()
    assert '("BracketDrop", p.bracket_drop_m)' in src
    l3 = src[src.index("def build_l3("):src.index("def _dbox(")]
    assert re.search(r'rail = b\.c\("move", "L3 水下导轨环路 \(−BracketDrop\)", lay\(\), G=loop, T=uzd\)', l3)
    assert 'neg_drop = b.c("neg", "-BracketDrop", lay(), x=B["BracketDrop"])' in l3
    # 展柜仍沿展柜环路取点；导轨腹板、滑车与 L 型支架在下沉环路上
    assert 'C=loop, L=smod' in l3 and 'G=rail, T=uyr' in l3 and '"L3 L型支架立臂（穿水）"' in l3
    assert '"L3_SupportArms", "p_curve", [H["arms"], H["posts"]]' in src
    assert '("rail_z_up_m",' in src and '("rail_z_down_m",' in src
    assert SiteParameters().bracket_drop_m == pytest.approx(.72)
