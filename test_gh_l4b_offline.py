# -*- coding: utf-8 -*-
"""Offline checks for the GH Python batteries written by build_gh_definition.py.

build_gh_definition.py needs Rhino to import, so the script templates are
read from its source with ``ast`` and executed in a subprocess with a stub
``ghenv`` and rhino3dm standing in for Rhino.Geometry (its mesh->Brep is
always invalid, which exercises the Mesh fallback path).  The subprocess
keeps the scripts' importlib.reload calls away from the test process.
"""

import ast
import json
import os
import subprocess
import sys
import textwrap

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
BUILDER = os.path.join(HERE, "build_gh_definition.py")


def _constants():
    tree = ast.parse(open(BUILDER, encoding="utf-8").read())
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant):
            out[node.targets[0].id] = node.value.value
        elif isinstance(node, ast.Assign) and isinstance(node.value, ast.List):
            try:
                out[node.targets[0].id] = ast.literal_eval(node.value)
            except ValueError:
                pass
    return out


C = _constants()


def _script(name, here=HERE):
    return C[name] % {"prelude": C["SCRIPT_PRELUDE"] % {"here": here}}


RUNNER = textwrap.dedent(r'''
    import json, sys, types
    cfg = json.load(open(sys.argv[1], encoding="utf-8"))
    sys.path[:] = [p for p in sys.path if p not in ("", ".")]
    import rhino3dm
    rhino = types.ModuleType("Rhino")
    rhino.Geometry = rhino3dm
    sys.modules["Rhino"] = rhino
    sys.modules["Rhino.Geometry"] = rhino3dm

    class Doc:
        FilePath = cfg["doc_path"]

    class Comp:
        def OnPingDocument(self):
            if cfg["doc_path"] == "RAISE":
                raise RuntimeError("no document")
            return None if cfg["doc_path"] is None else Doc()

    ns = {"ghenv": types.SimpleNamespace(Component=Comp())}
    ns.update(cfg["inputs"])
    exec(compile(open(cfg["script"], encoding="utf-8").read(), "battery", "exec"), ns)
    out = {}
    for k in cfg["outputs"]:
        v = ns.get(k)
        if isinstance(v, list) and v and not isinstance(v[0], (str, int, float, bool)):
            v = {"len": len(v), "types": sorted({type(x).__name__ for x in v})}
        out[k] = v
    out["HERE"] = ns.get("HERE")
    print(json.dumps(out, ensure_ascii=True, default=str))
''')


def _run(tmp_path, script_text, inputs, outputs, doc_path):
    script = tmp_path / "battery.py"
    script.write_text(script_text, encoding="utf-8")
    runner = tmp_path / "runner.py"
    runner.write_text(RUNNER, encoding="utf-8")
    cfg = tmp_path / "cfg.json"
    cfg.write_text(json.dumps({"script": str(script), "inputs": inputs, "outputs": outputs,
                               "doc_path": doc_path}), encoding="utf-8")
    proc = subprocess.run([sys.executable, str(runner), str(cfg)], cwd=str(tmp_path),
                          capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stderr[-2000:]
    return json.loads(proc.stdout.strip().splitlines()[-1])


L4B_DEFAULTS = {"ShellCrownRatio": 0.14, "ShellPeakU": 0.5, "ShellPeakV": 0.5, "ShellRibSpacingM": 0.22,
                "ShellSkylightPattern": 2.0, "ShellSkylightLength": 0.45}


def test_templates_format_and_compile():
    assert "%" not in C["SCRIPT_PRELUDE"].replace("%(here)s", "")
    for name in ("L5_SCRIPT", "L4B_SCRIPT"):
        text = _script(name, here=r"C:\build\time\path")
        compile(text, name, "exec")
        assert "OnPingDocument" in text and r'C:\build\time\path' in text
        assert text.index("OnPingDocument") < text.index("import importlib")


def test_port_lists_match_script_variables():
    text = _script("L4B_SCRIPT")
    for name in C["L4B_INPUTS"]:
        assert name in text
    for name in C["L4B_OUTPUTS"]:
        assert "\n{} = ".format(name) in text, name


@pytest.mark.parametrize("count", [3, 4, 5])
def test_l4b_follows_effective_pavilion_count_and_falls_back_to_meshes(tmp_path, count):
    from pavilion_detail import ShellRoofParameters, default_specs, pavilion_detail_parts

    # design count (see test_gh_native_definition): 45/42/39/38 + pav 5 (3 ribs, 2 lights) 37
    expected = {3: 45 + 42 + 39, 4: 45 + 42 + 39 + 38, 5: 45 + 42 + 39 + 38 + 37}[count]
    inputs = dict(L4B_DEFAULTS, EffPavilionCount=float(count))
    out = _run(tmp_path, _script("L4B_SCRIPT"), inputs, C["L4B_OUTPUTS"],
               doc_path=os.path.join(HERE, "liushang_qushui_v2_native.gh"))
    assert out["DetailPavilionCount"] == count
    assert out["PartCount"] == expected
    assert out["FailedPartCount"] == 0
    # rhino3dm: every mesh->Brep is invalid, so everything comes back as Mesh
    assert out["PavilionBreps"] in ([], None)
    assert out["MeshFallbackCount"] == expected
    assert out["PavilionMeshes"] == {"len": expected, "types": ["Mesh"]}
    assert len(out["PartNames"]) == expected
    # R6 shaft-cut L1 geometry: every piece either built or counted as a failure (rhino3dm
    # offline has no CreatePlanarBreps / CreateFromCornerPoints, so here all 14 are failures;
    # in Rhino 8 the rebuild report should show 0)
    built = out["ShaftCutTiers"]["len"] if isinstance(out["ShaftCutTiers"], dict) else len(out["ShaftCutTiers"] or [])
    assert built + out["ShaftCutFailures"] == 7 + 7
    # per-pavilion, per-type check against the design (not the generator): Vera TK-V7R2-R1
    per_type = {"Shell": 1, "Gutter": 1, "RingBeam": 4, "CapPlate": 4, "Bracket": 4, "Leader": 2, "Spout": 2,
                "BasePlate": 4, "Footing": 4, "Post": 4}
    ribs = {1: 7, 2: 6, 3: 5, 4: 4, 5: 3}
    lights = {1: 4, 2: 3, 3: 2, 4: 2, 5: 2}
    from collections import Counter
    got = Counter()
    for name in out["PartNames"]:
        _, pav, rest = name.split("_", 2)
        kind = rest.split("_")[0]
        if kind == "Skylight":
            kind = "Skylight" + rest.split("_")[-1]          # SkylightKerb / SkylightGlass
        got[(int(pav), kind)] += 1
    want = Counter()
    for pav in range(1, count + 1):
        for kind, n in per_type.items():
            want[(pav, kind)] = n
        want[(pav, "Rib")] = ribs[pav]
        want[(pav, "SkylightKerb")] = want[(pav, "SkylightGlass")] = lights[pav]
    assert got == want
    assert out["L4b_Report"][0].startswith("亭 {} 座".format(count))


def test_l4b_tolerates_unconnected_shell_inputs(tmp_path):
    inputs = {"EffPavilionCount": 4.0, "ShellCrownRatio": None, "ShellPeakU": None,
              "ShellPeakV": None, "ShellRibSpacingM": None, "ShellSkylightPattern": None,
              "ShellSkylightLength": None}
    out = _run(tmp_path, _script("L4B_SCRIPT"), inputs, C["L4B_OUTPUTS"], doc_path=None)
    assert out["DetailPavilionCount"] == 4 and out["FailedPartCount"] == 0


@pytest.mark.parametrize("doc_path,expect", [
    ("SAME_DIR", "doc"),        # saved next to the modules: use the document folder
    ("ELSEWHERE", "build"),     # copied elsewhere without modules: fall back
    (None, "build"),            # unsaved document
    ("RAISE", "build"),         # ghenv unavailable / throws
])
def test_runtime_module_dir_prefers_document_folder(tmp_path, doc_path, expect):
    repo_copy = tmp_path / "moved_project"
    repo_copy.mkdir()
    for name in ("liushang_core.py", "pavilion_roof.py", "pump_room.py", "pavilion_detail.py"):
        repo_copy.joinpath(name).write_bytes(open(os.path.join(HERE, name), "rb").read())
    elsewhere = tmp_path / "no_modules_here"
    elsewhere.mkdir()
    path = {"SAME_DIR": str(repo_copy / "def.gh"), "ELSEWHERE": str(elsewhere / "def.gh")}.get(doc_path, doc_path)
    inputs = dict(L4B_DEFAULTS, EffPavilionCount=3.0)
    out = _run(tmp_path, _script("L4B_SCRIPT", here=HERE), inputs, ["DetailPavilionCount"], doc_path=path)
    want = str(repo_copy) if expect == "doc" else HERE
    assert os.path.normcase(out["HERE"]) == os.path.normcase(want)
    assert out["DetailPavilionCount"] == 3


@pytest.mark.parametrize("ambient,plate,curved,gear", [
    (54, 1, 1, 1), (59, 1, 1, 2), (61, 1, 1, 3), (63, 0, 1, 3),
    (63, 1, 1, 3), (59, 1, 0, 2)])
def test_l5_script_runs_with_runtime_prelude(tmp_path, ambient, plate, curved, gear):
    from liushang_core import build_default_comparison_schemes

    p = [q for n, q in build_default_comparison_schemes() if n.startswith("V2-A")][0]
    inputs = {"PeakFlow10Min": 165, "ChannelWidth": p.channel_width_b, "ChannelDepth": p.channel_depth_h,
              "PumpFlowM3H": p.pump_flow_m3s * 3600.0, "RailLength": p.rail_length_m,
              "HeightUp": p.height_up_m, "DepthDown": p.depth_down_m, "ArmLength": p.arm_length_m,
              "ShowcaseSpacing": p.showcase_spacing_m, "ShowcaseSpeed": p.showcase_speed_mps,
              "BridgeCenterX": p.bridge_center_x, "BridgeCenterY": p.bridge_center_y,
              "BridgeDeckZ": p.bridge_deck_z, "PavilionCount": 4, "TimeSec": 0,
              "EnvironmentNoise": ambient, "ToothPlate": plate, "CurvedBanks": curved, "BankProjection": .82}
    assert set(inputs) == set(C["L5_INPUTS"])
    out = _run(tmp_path, _script("L5_SCRIPT", here=r"Z:\not\this\machine"), inputs,
               C["L5_OUTPUTS"],
               doc_path=os.path.join(HERE, "liushang_qushui_v2_native.gh"))
    assert os.path.normcase(out["HERE"]) == os.path.normcase(HERE)
    assert out["EffPavilionCount"] == 4 and out["LedgerError"] == 0.0
    assert all(out[k] is not None for k in C["L5_OUTPUTS"])
    assert (out["PumpGear"], out["OperatingFlow"]) == (gear, (130, 173, 216)[gear-1])
    assert out["PlateActive"] == int(plate and ambient > 61.2)
    assert out["ChannelClear"] == pytest.approx(1.18 if curved else 2.)
    assert out["SubmergeMarginMM"] == 30
    assert out["HeadRiseMM"] + out["FreeboardMM"] == pytest.approx(50)
    assert out["ChannelVelocity"] == .2
    if ambient == 59 and curved:
        assert [out[k] for k in ("WaterDBA", "MarginReading", "MarginTier2", "MarginBridge", "MarginTier1")] == [
            57.236, -14.437, -12.196, -3.483, 1.236]


def test_part_geometry_prefers_valid_breps():
    """With a host whose mesh->Brep works, nothing falls back."""
    import types

    import rhino3dm
    from pavilion_detail import ShellRoofParameters, cluster_geometry

    class GoodBrep(object):
        IsValid = True

        @staticmethod
        def CreateFromMesh(mesh, trimmed):
            return GoodBrep()

    class FailingBrep(object):
        @staticmethod
        def CreateFromMesh(mesh, trimmed):
            raise RuntimeError("host error")

    good = types.SimpleNamespace(Mesh=rhino3dm.Mesh, Brep=GoodBrep)
    res = cluster_geometry(3, ShellRoofParameters(), good)
    assert res["meshes"] == [] and len(res["breps"]) == sum(res["parts_per_pavilion"])
    bad = types.SimpleNamespace(Mesh=rhino3dm.Mesh, Brep=FailingBrep)
    res = cluster_geometry(3, ShellRoofParameters(), bad)
    assert res["breps"] == [] and len(res["meshes"]) == sum(res["parts_per_pavilion"])
    assert not res["failures"]


def test_builder_wiring_in_source():
    """Static checks on build_gh_definition.py (the live wiring is checked against the
    rebuilt .ghx in test_gh_native_definition.py)."""
    src = open(BUILDER, encoding="utf-8").read()
    assert '(H["l4b"], "PavilionBreps")' in src
    assert '[H["pavilions"]] + H["' not in src  # template boxes left L4_ElementBreps
    assert '[(H["l4b"], "PavilionBreps")] + H["west_stair"]' in src  # R4: stair replaces ramp
    assert 'b.wire(H["eff_pav_count"], py, 0, "EffPavilionCount")' in src
    assert "H = build_l4b(b, S, H, groups)" in src
    for nick in C["L4B_INPUTS"][1:]:
        assert '("{}", '.format(nick) in src  # slider declared in group 0
    assert '%(here)s' not in C["L5_SCRIPT"]  # only the shared prelude knows the build path


def test_native_bank_samples_form_simple_contours_at_all_slider_widths():
    """Replay L2 list arithmetic without Rhino. A positive area alone misses backtracking."""
    import math
    from dataclasses import replace
    from shapely.geometry import Polygon
    import channel_banks
    import liushang_core as lc

    node = next(n for n in ast.parse(open(BUILDER, encoding="utf-8").read()).body
                if isinstance(n, ast.FunctionDef) and n.name == "native_bank_samples")
    scope = {}
    exec(compile(ast.Module(body=[node], type_ignores=[]), BUILDER, "exec"), scope)
    p = lc.build_default_comparison_schemes()[0][1]
    mid, south, north = scope["native_bank_samples"](p)
    assert (len(mid), len(south), len(north)) == (175, 100, 75)
    y = p.south_margin
    p3y = lc.WaterLoopModel(p, lc.SiteGeometryBuilder(p)).get_waypoints()["P3"].y
    for width in (.8, 1., 1.2, 1.6, 1.95, 1.99, 2.):
        for enabled, projection in ((True, .82), (True, 1.), (False, .82)):
            args = replace(p, curved_banks=enabled, bank_projection_m=projection)
            reach = min(max(0., width-1.), projection) * enabled
            ring = [(6., y)] + [(x, y+a*reach) for x, a in south]
            ring += [(33., y), (33., p3y), (33.-width, p3y), (33.-width, y+width)]
            ring += [(x, y+width+a*reach) for x, a in north] + [(6., y+width)]
            wet = Polygon(ring)
            assert wet.is_valid and wet.exterior.is_simple
            geo = channel_banks.survey(args, width)
            assert wet.area == pytest.approx((27 + 8 - width)*width - geo["stone_area_m2"])
            points = [(x, y+width/2+a*reach) for x, a in mid]
            excess = sum(math.dist(a, b) for a, b in zip(points, points[1:])) - mid[-1][0] + mid[0][0]
            assert excess == pytest.approx(geo["extra_m"], abs=1e-8)


def test_gh_rated_nappe_right_branch_and_point_check():
    """Replay the saved Parabola parameters offline. Reject a U-shaped or missing sheet."""
    import liushang_core as lc

    src = open(BUILDER, encoding="utf-8").read()
    module = ast.parse(src)
    suite = [f for f in module.body if isinstance(f, ast.FunctionDef)
             and f.name in ("default_params", "check_rated_nappes")]
    scope = {"lc": lc}
    exec(compile(ast.Module(body=suite, type_ignores=[]), BUILDER, "exec"), scope)
    assert 'b.wire(branch, gm)' in src
    assert '半程 0.5t", rng, .5)' in src
    assert '抛物线右支 0.5+0.5t", half, .5)' in src
    check = scope["check_rated_nappes"]
    p = scope["default_params"]()
    jets = lc.WaterLoopModel(p, lc.SiteGeometryBuilder(p)).evaluate_hydraulics()["nappes"]
    pts = []
    for jet in reversed(jets):
        for i in range(9):
            t = i/8
            x = .5 + .5*t
            y = .25*((x-.5)/(.75-.5))**2
            pts.append([jet["lip_x"]-jet["throw_m"]*t, p.cascade_center_y,
                        jet["lip_top_z"]*(1-y) + jet["tail_z"]*y])
    got = {"nappe_points": pts, "nappe_count": 3}
    assert check(got)["ok"] and check(got)["max_error_m"] < 1.e-8
    assert not check(dict(got, nappe_count=1))["ok"]
    assert not check(dict(got, nappe_points=pts[:-1]))["ok"]
    pts[0][2] = pts[8][2]  # full parabola maps t=0 to the tail instead of the lip
    assert not check(got)["ok"]
