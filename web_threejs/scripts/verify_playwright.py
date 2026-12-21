#!/usr/bin/env python
"""Automated browser acceptance for the 流觞曲水 V2 three.js app (pipeline E).

Usage: python scripts/verify_playwright.py [--url http://127.0.0.1:4173/] [--out _verify]
                                           [--headed] [--browser chromium|msedge] [--gpu]
Does not start a server. Exit code 0 only if no console errors / pageerrors and all hard checks pass.
"""
import argparse
import json
import os
import sys
import time
import traceback
from pathlib import Path

os.environ["NO_PROXY"] = "127.0.0.1,localhost"
os.environ["no_proxy"] = "127.0.0.1,localhost"

from PIL import Image, ImageChops, ImageStat  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
VIEWPORT = {"width": 1600, "height": 900}

R = {"checks": {}, "metrics": {}, "warnings": [], "console_errors": [], "page_errors": [],
     "failed_requests": [], "screenshots": []}


def check(name, ok, detail=""):
    R["checks"][name] = {"pass": bool(ok), "detail": str(detail)}
    print(("  PASS " if ok else "  FAIL ") + name + (f"  [{detail}]" if detail else ""))
    return ok


def warn(msg):
    R["warnings"].append(msg)
    print("  WARN " + msg)


def step(name):
    """decorator: run a check group, record exceptions as a failure of that group"""
    def deco(fn):
        def run(*a, **k):
            print(f"[{name}]")
            t0 = time.time()
            try:
                return fn(*a, **k)
            except Exception as e:  # noqa: BLE001
                check(name + ".exception", False, f"{type(e).__name__}: {e}")
                R.setdefault("tracebacks", {})[name] = traceback.format_exc()
            finally:
                R["metrics"].setdefault("step_seconds", {})[name] = round(time.time() - t0, 1)
        return run
    return deco


class Ctx:
    page = None
    out = None


C = Ctx()


def js(expr, arg=None):
    return C.page.evaluate(expr, arg)


def app_set(patch):
    js("p => window.__app.set(p)", patch)


def advance(s):
    js("s => window.__app.advance(s)", s)


def fly(view):
    js("v => window.__app.app.api.flyTo(v, 0)", view)


def tele():
    return js("() => window.__app.telemetry()")


def state():
    return js("() => JSON.parse(JSON.stringify(window.__app.app.state))")


def shot(name):
    path = C.out / name
    # let CSS transitions of the HUD (active-button highlight) settle after a blocking advance()
    C.page.wait_for_timeout(450)
    C.page.screenshot(path=str(path), timeout=120000)
    im = Image.open(path).convert("RGB")
    R["screenshots"].append({"file": name, "size": list(im.size), "bytes": path.stat().st_size})
    return im


def mean_abs_diff(a, b):
    if a.size != b.size:
        b = b.resize(a.size)
    return sum(ImageStat.Stat(ImageChops.difference(a, b)).mean) / 3.0


def luminance(im):
    return ImageStat.Stat(im.convert("L")).mean[0]


def blank_metrics(im):
    st = ImageStat.Stat(im)
    std = list(st.stddev)
    small = im.resize((400, 225))
    colors = small.getcolors(maxcolors=400 * 225) or []
    n = 400 * 225
    top = max((c for c, _ in colors), default=0) / n
    return std, len(colors) / n, top


def set_cam(pos, target):
    js("""([p, t]) => { const a = window.__app.app; a.camera.position.set(...p);
        a.controls.target.set(...t); a.controls.update(); }""", [pos, target])
    advance(0.0)


def view_shot(view, fname, patch=None, adv=0.0):
    if patch:
        app_set(patch)
    fly(view)
    advance(adv)
    return shot(fname)


def click(testid, timeout=5000):
    """click a HUD testid; fall back is handled by caller. Returns True if clicked."""
    loc = C.page.locator(f'[data-testid="{testid}"]')
    try:
        if loc.count() == 0:
            warn(f"missing testid: {testid}")
            return False
        loc.first.click(timeout=timeout)
        return True
    except Exception as e:  # noqa: BLE001
        warn(f"click {testid} failed: " + " | ".join(str(e).splitlines()[:8]))
        return False


# --------------------------------------------------------------------------
@step("webgl")
def step_webgl():
    info = js("""() => {
        const a = window.__app.app, c = document.getElementById('viewport');
        const gl = a.renderer.getContext();
        const cap = a.renderer.capabilities, inf = a.renderer.info.render;
        return {cw: c.clientWidth, ch: c.clientHeight, iw: innerWidth, ih: innerHeight,
          webgl2: !!(gl && typeof WebGL2RenderingContext !== 'undefined' && gl instanceof WebGL2RenderingContext),
          calls: inf.calls, triangles: inf.triangles, points: inf.points, lines: inf.lines,
          maxTextures: cap.maxTextures, maxTextureSize: cap.maxTextureSize, precision: cap.precision,
          isWebGL2: cap.isWebGL2, maxAttributes: cap.maxAttributes,
          programs: (a.renderer.info.programs || []).length,
          geometries: a.renderer.info.memory.geometries, textures: a.renderer.info.memory.textures};
    }""")
    R["metrics"]["webgl"] = info
    check("canvas#viewport size ~ viewport",
          abs(info["cw"] - info["iw"]) <= 2 and abs(info["ch"] - info["ih"]) <= 2,
          f'{info["cw"]}x{info["ch"]} vs {info["iw"]}x{info["ih"]}')
    check("webgl2 context", info["webgl2"] and info["isWebGL2"])
    check("draw calls > 0 and triangles > 0", info["calls"] > 0 and info["triangles"] > 0,
          f'calls={info["calls"]} tris={info["triangles"]}')


def nonblank(name, im):
    std, distinct, top = blank_metrics(im)
    R["metrics"].setdefault("nonblank", {})[name] = {"std": [round(x, 2) for x in std],
                                                       "distinct_frac": round(distinct, 4),
                                                       "top_colour_frac": round(top, 4)}
    check(f"non-blank {name}", max(std) >= 8 and top <= 0.97,
          f"std={[round(x, 1) for x in std]} topcolour={top:.3f}")


@step("telemetry")
def step_telemetry():
    app_set({"simTime": 0, "timeOfDay": "day"})
    advance(0)
    t = tele()
    R["metrics"]["telemetry_t0"] = t
    check("visible + submerged == 19", t["visibleShowcases"] + t["submergedShowcases"] == 19,
          f'{t["visibleShowcases"]}+{t["submergedShowcases"]}')
    check("visible == 10 at simTime 0", t["visibleShowcases"] == 10, t["visibleShowcases"])
    txt = C.page.locator('[data-testid="tele-clearance"]')
    if txt.count():
        s = txt.first.inner_text()
        R["metrics"]["tele_clearance_text"] = s
        check("bridge clearance text contains 0.062", "0.062" in s, s)
    else:
        warn("missing testid: tele-clearance")
        check("bridge clearance text contains 0.062 (body fallback)",
              "0.062" in C.page.inner_text("body"))


@step("shots-day")
def step_day():
    # pause real-time playback so only advance() moves the simulation (deterministic shots)
    app_set({"playing": False, "simTime": 0, "timeOfDay": "day", "xray": False,
             "section": {"mode": "none", "value": 12.3, "flip": False}})
    app_set({"autoTour": False})
    js("() => window.__app.app.api.setFollowShowcase && window.__app.app.api.setFollowShowcase(false)")
    fly("overview")
    advance(0)
    pose = "(i) => { const v = window.__app.app.camera.position.clone(); const r = window.__app.app.api.showcasePose(i, v); return {x: v.x, y: v.y, z: v.z, phase: r.phase, visible: r.visible, s: r.s}; }"
    p0 = js(pose, 0)
    im1 = shot("01_overview_day.png")
    nonblank("01_overview_day", im1)
    advance(120)
    p1 = js(pose, 0)
    im2 = shot("02_overview_day_t+120s.png")
    perim = js("() => window.__app.app.data.showcases.perimeter_m")
    ds = p1["s"] - p0["s"]
    if perim:
        ds = ((ds + perim / 2) % perim) - perim / 2  # shortest signed wrap
    chord = ((p1["x"] - p0["x"]) ** 2 + (p1["y"] - p0["y"]) ** 2 + (p1["z"] - p0["z"]) ** 2) ** 0.5
    R["metrics"]["showcase0_motion"] = {"before": p0, "after": p1, "ds": ds, "chord": chord, "perimeter": perim}
    check("showcase 0 moved 4.8 m +-0.3 along loop", abs(ds - 4.8) <= 0.3, f"ds={ds:.3f} chord={chord:.3f}")
    d = mean_abs_diff(im1, im2)
    R["metrics"]["diff_01_02"] = d
    check("shot 02 differs from 01 (MAD > 0.5)", d > 0.5, f"{d:.2f}")
    for i, (v, fn) in enumerate([("v1", "03_v1_guide_board.png"), ("v2", "04_v2_pavilion_bamboo.png"),
                                  ("v3", "05_v3_stone_bridge.png"), ("v4", "06_v4_tier1_cascade.png"),
                                  ("v5", "07_v5_theme_board.png"), ("v6", "08_v6_arch_haunch.png")]):
        try:
            im = view_shot(v, fn)
            nonblank(fn[:-4], im)
        except Exception as e:  # noqa: BLE001
            check("shot " + fn, False, e)


@step("follow")
def step_follow():
    app_set({"timeOfDay": "day"})
    js("() => window.__app.app.api.setFollowShowcase(true)")
    cam0 = js("() => window.__app.app.camera.position.toArray()")
    advance(30)
    cam1 = js("() => window.__app.app.camera.position.toArray()")
    im = shot("09_follow_showcase.png")
    nonblank("09_follow_showcase", im)
    R["metrics"]["follow"] = {"cam_before": cam0, "cam_after": cam1, "telemetry": tele(), "state": state()}
    moved = sum((a - b) ** 2 for a, b in zip(cam0, cam1)) ** 0.5
    check("follow camera moves over 30 s", moved > 0.5, f"{moved:.2f} m")
    js("() => window.__app.app.api.setFollowShowcase(false)")


@step("night")
def step_night():
    app_set({"timeOfDay": "day", "simTime": 0})
    fly("overview")
    advance(0)
    day = shot("_day_ref.png")
    R["screenshots"] = [s for s in R["screenshots"] if s["file"] != "_day_ref.png"]
    (C.out / "_day_ref.png").unlink(missing_ok=True)
    app_set({"timeOfDay": "night"})
    advance(0)
    night = shot("10_overview_night.png")
    ld, ln = luminance(day), luminance(night)
    d = mean_abs_diff(day, night)
    R["metrics"]["night"] = {"lum_day": ld, "lum_night": ln, "ratio": ln / max(ld, 1e-6), "mad": d}
    check("night darker (ratio < 0.7)", ln / max(ld, 1e-6) < 0.7, f"day={ld:.1f} night={ln:.1f}")
    check("night vs day MAD > 10", d > 10, f"{d:.1f}")
    nonblank("10_overview_night", night)
    im = view_shot("v4", "11_v4_night.png")
    nonblank("11_v4_night", im)
    app_set({"timeOfDay": "dusk"})
    im = view_shot("v3", "12_dusk_v3.png")
    nonblank("12_dusk_v3", im)


@step("xray-section-layers")
def step_xray():
    app_set({"timeOfDay": "day", "xray": True})
    im = view_shot("overview", "13_xray_overview.png")
    nonblank("13_xray_overview", im)
    app_set({"section": {"mode": "A-A", "value": 12.3, "flip": False}})
    advance(0)
    im = shot("14_xray_section_AA.png")
    nonblank("14_xray_section_AA", im)
    app_set({"xray": False, "section": {"mode": "B-B", "value": 8.55, "flip": False}})
    set_cam([38.0, 24.0, 16.0], [17.2, 6.6, 0.0])
    im = shot("15_section_BB.png")
    nonblank("15_section_BB", im)
    app_set({"section": {"mode": "none", "value": 12.3, "flip": False}})
    fly("overview")
    advance(0)
    full = shot("_full_ref.png")
    (C.out / "_full_ref.png").unlink(missing_ok=True)
    R["screenshots"] = [s for s in R["screenshots"] if s["file"] != "_full_ref.png"]
    layers = state()["layers"]
    app_set({"layers": {**layers, "colonnade": False, "water": False}})
    advance(0)
    off = shot("16_layers_off.png")
    d = mean_abs_diff(full, off)
    R["metrics"]["layers_off_mad"] = d
    check("layers off changes image (MAD > 0.5)", d > 0.5, f"{d:.2f}")
    app_set({"layers": layers})
    advance(0)


@step("hud-click-flow")
def step_hud():
    p = C.page
    app_set({"timeOfDay": "day", "xray": False, "playing": True, "simTime": 0, "speed": 1,
             "section": {"mode": "none", "value": 12.3, "flip": False}, "autoTour": False})
    fly("overview")
    advance(0)
    # 1. HUD sliders (teammate R13 HUD: discrete speed buttons -> speed-slider 1x..40x; noise-slider 40..75 dB
    #    -> physK 0.85..1.15 scales sim speed, pump flow / pool velocity text and the water shader uSpeed).
    def set_range(testid, value):
        loc = p.locator(f'[data-testid="{testid}"]')
        if loc.count() == 0:
            warn(f"missing testid: {testid}")
            return False
        loc.first.evaluate("(e, v) => { e.value = String(v); e.dispatchEvent(new Event('input', {bubbles: true})); }", value)
        return True

    def text_of(testid_or_css):
        loc = p.locator(testid_or_css)
        return loc.first.inner_text() if loc.count() else ""

    def water_speeds():
        return js("""() => { const out = []; window.__app.app.scene.traverse(o => {
            const u = o.material && o.material.uniforms; if (u && u.uSpeed) out.push(u.uSpeed.value); }); return out; }""")

    def phys_k(db):   # same formula as hud.ts applyNoise
        return round((0.85 + (db - 40) / 35 * 0.30) * 100) / 100

    has_speed = set_range("speed-slider", 40)
    has_noise = set_range("noise-slider", 65)
    check("speed-slider and noise-slider present", has_speed and has_noise)
    st = state()
    k65 = phys_k(65)
    check("speed-slider 40x @ 65 dB -> speed == 40 * physK", abs(st["speed"] - 40 * k65) < 1e-6, f'{st["speed"]} (physK {k65})')
    R["metrics"]["speed_slider_40_label"] = text_of(".play-speed + .play-time")
    check("speed label shows x40", "40" in R["metrics"]["speed_slider_40_label"], R["metrics"]["speed_slider_40_label"])
    t0, w0 = tele()["simTime"], time.time()
    p.wait_for_timeout(1500)
    t1, w1 = tele()["simTime"], time.time()
    cyc = js("() => window.__app.app.data.showcases.cycle_s")
    dsim = ((t1 - t0) + cyc / 2) % cyc - cyc / 2
    ratio = dsim / (w1 - w0)
    R["metrics"]["speed40_ratio"] = ratio
    tt = p.locator('[data-testid="tele-time"]')
    if tt.count():
        R["metrics"]["tele_time_text"] = tt.first.inner_text()
    else:
        warn("missing testid: tele-time")
    # real-time frames under SwiftShader may be slow (dt clamped to 0.1 s), so only require >= 15x
    check("sim advances >= 15x real time at speed-slider 40", ratio >= 15, f"{ratio:.1f}x")
    # noise sweep: low / high end of the slider at the same demo speed
    w65 = water_speeds()
    rows = {}
    for db in (40, 75):
        set_range("noise-slider", db)
        k = phys_k(db)
        rows[db] = {"speed": state()["speed"], "k": k, "info": text_of(".play-noise-info"),
                    "label": text_of(".play-row:has(.play-noise) .play-time"),
                    "water": water_speeds()}
    R["metrics"]["noise_sweep"] = {str(db): {kk: vv for kk, vv in r.items() if kk != "water"} for db, r in rows.items()}
    check("noise 40 dB -> physK 0.85, speed = 40 * 0.85", abs(rows[40]["speed"] - 40 * .85) < 1e-6, rows[40]["speed"])
    check("noise 75 dB -> physK 1.15, speed = 40 * 1.15", abs(rows[75]["speed"] - 40 * 1.15) < 1e-6, rows[75]["speed"])
    check("noise info text follows physK (pump 184 / 248 m3/h, x0.85 / x1.15)",
          "184" in rows[40]["info"] and "×0.85" in rows[40]["info"] and "248" in rows[75]["info"] and "×1.15" in rows[75]["info"],
          f'{rows[40]["info"]} | {rows[75]["info"]}')
    check("noise label shows dB", "40 dB" in rows[40]["label"] and "75 dB" in rows[75]["label"],
          f'{rows[40]["label"]} | {rows[75]["label"]}')
    ok_w = bool(w65) and len(w65) == len(rows[40]["water"]) == len(rows[75]["water"]) and all(
        abs(a * .85 / k65 - b) < 1e-6 and abs(a * 1.15 / k65 - c) < 1e-6
        for a, b, c in zip(w65, rows[40]["water"], rows[75]["water"]))
    check("setFlowFactor scales every water uSpeed with physK", ok_w, f"{len(w65)} water materials")
    # restore defaults (65 dB) but keep the 40x demo speed for the rest of the flow
    set_range("noise-slider", 65)
    # 2. night
    if not click("tod-night"):
        app_set({"timeOfDay": "night"})
    check("tod-night -> timeOfDay == night", state()["timeOfDay"] == "night", state()["timeOfDay"])
    # 3. xray twice
    x0 = state()["xray"]
    if click("toggle-xray"):
        x1 = state()["xray"]
        click("toggle-xray")
        x2 = state()["xray"]
        check("toggle-xray toggles twice", x1 != x0 and x2 == x0, f"{x0}->{x1}->{x2}")
    else:
        app_set({"xray": not x0}); app_set({"xray": x0})
    # back to day for readable final screenshot
    if not click("tod-day"):
        app_set({"timeOfDay": "day"})
    # 4. view-v3
    if not click("view-v3"):
        fly("v3")
        warn("view-v3 fallback used flyTo; viewLabel check may fail")
    p.wait_for_timeout(3000)
    vl = state()["viewLabel"]
    check("view-v3 -> viewLabel contains V3", "V3" in vl, vl)
    # 5. tour
    c0 = js("() => window.__app.app.camera.position.toArray()")
    if not click("toggle-tour"):
        app_set({"autoTour": True})
    p.wait_for_timeout(4000)
    c1 = js("() => window.__app.app.camera.position.toArray()")
    moved = sum((a - b) ** 2 for a, b in zip(c0, c1)) ** 0.5
    check("auto-tour moves camera", moved > 0.05, f"{moved:.2f} m, autoTour={state()['autoTour']}")
    if state()["autoTour"]:
        click("toggle-tour")
    # 6. pause
    if not click("btn-play"):
        app_set({"playing": False})
    check("btn-play pauses", state()["playing"] is False, state()["playing"])
    a = tele()["simTime"]
    p.wait_for_timeout(1000)
    b = tele()["simTime"]
    check("simTime frozen while paused", abs(b - a) < 1e-6, f"{a:.4f} -> {b:.4f}")
    im = shot("17_hud_click_flow.png")
    nonblank("17_hud_click_flow", im)
    hud = p.locator('[data-testid="tele-fps"]')
    check("HUD visible in final shot", hud.count() > 0 and hud.first.is_visible() if hud.count() else False,
          "tele-fps")


# --------------------------------------------------------------------------
def launch(pw, args):
    gpu = ["--use-angle=d3d11"] if args.gpu else ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"]
    largs = ["--no-proxy-server", "--ignore-gpu-blocklist"] + gpu
    order = [args.browser] + [b for b in ("chromium", "msedge") if b != args.browser]
    last = None
    for name in order:
        try:
            kw = {"headless": not args.headed, "args": largs}
            if name == "msedge":
                kw["channel"] = "msedge"
            return name, pw.chromium.launch(**kw)
        except Exception as e:  # noqa: BLE001
            last = e
            print(f"launch {name} failed: {str(e).splitlines()[0]}")
    raise RuntimeError(f"no browser could be launched: {last}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:4173/")
    ap.add_argument("--out", default="_verify")
    ap.add_argument("--headed", action="store_true")
    ap.add_argument("--browser", default="chromium", choices=["chromium", "msedge"])
    ap.add_argument("--gpu", action="store_true", help="use d3d11 instead of SwiftShader")
    args = ap.parse_args()
    out = Path(args.out)
    C.out = out if out.is_absolute() else ROOT / out
    C.out.mkdir(parents=True, exist_ok=True)
    R["url"] = args.url
    t_start = time.time()
    browser = None
    with sync_playwright() as pw:
        try:
            bname, browser = launch(pw, args)
            R["browser"] = {"name": bname, "version": browser.version, "gpu": args.gpu}
            print(f"browser: {bname} {browser.version}")
            ctx = browser.new_context(viewport=VIEWPORT, device_scale_factor=1)
            ctx.set_default_timeout(120000)
            page = ctx.new_page()
            C.page = page
            page.on("console", lambda m: R["console_errors"].append(
                {"text": m.text, "location": m.location}) if m.type == "error" else None)
            page.on("pageerror", lambda e: R["page_errors"].append(str(e)))
            page.on("requestfailed", lambda r: R["failed_requests"].append(
                {"url": r.url, "failure": r.failure}))
            page.on("response", lambda r: R["failed_requests"].append(
                {"url": r.url, "status": r.status}) if r.status >= 400 else None)
            page.goto(args.url, wait_until="load", timeout=90000)
            try:
                page.wait_for_function("window.__ready === true", timeout=90000)
                check("window.__ready", True)
            except Exception as e:  # noqa: BLE001
                check("window.__ready", False, str(e).splitlines()[0])
                page.screenshot(path=str(C.out / "00_not_ready.png"))
                raise SystemExit_(1)
            page.wait_for_function("() => window.__app && window.__app.app.api.flyTo", timeout=30000)
            for fn in (step_webgl, step_telemetry, step_day, step_follow, step_night, step_xray, step_hud):
                fn()
        except SystemExit_:
            pass
        except Exception as e:  # noqa: BLE001
            check("harness", False, f"{type(e).__name__}: {e}")
            R["tracebacks_harness"] = traceback.format_exc()
        finally:
            if browser:
                browser.close()
    check("no console errors", not R["console_errors"], f"{len(R['console_errors'])}")
    check("no page errors", not R["page_errors"], f"{len(R['page_errors'])}")
    check("no failed requests / HTTP>=400", not R["failed_requests"], f"{len(R['failed_requests'])}")
    R["elapsed_s"] = round(time.time() - t_start, 1)
    failed = [k for k, v in R["checks"].items() if not v["pass"]]
    R["failed_checks"] = failed
    R["ok"] = not failed
    (C.out / "report.json").write_text(json.dumps(R, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\n===== SUMMARY =====")
    print(f"checks: {len(R['checks']) - len(failed)}/{len(R['checks'])} pass; "
          f"console errors={len(R['console_errors'])} pageerrors={len(R['page_errors'])} "
          f"failed requests={len(R['failed_requests'])} warnings={len(R['warnings'])}; "
          f"screenshots={len(R['screenshots'])}; {R['elapsed_s']} s")
    for k in failed:
        print(f"  FAILED: {k}: {R['checks'][k]['detail']}")
    for e in R["console_errors"][:5]:
        print("  console.error:", e["text"][:200])
    for e in R["page_errors"][:5]:
        print("  pageerror:", e[:200])
    print("report:", C.out / "report.json")
    print("RESULT:", "PASS" if R["ok"] else "FAIL")
    return 0 if R["ok"] else 1


class SystemExit_(Exception):
    pass


if __name__ == "__main__":
    sys.exit(main())
