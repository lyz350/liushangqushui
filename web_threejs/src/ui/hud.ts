// HUD: plain-DOM control panels, telemetry card and keyboard shortcuts.
// State rule: after mutating app.state.X always app.emit('X').
import type { App, AppState, FrameContext, SceneModule, SectionMode, TimeOfDay } from "../app";
import { TOGGLE_LAYERS } from "../app";
import { VIEW_PRESETS } from "../camera/views";

type Attrs = Record<string, string>;

function el<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  cls?: string,
  attrs?: Attrs,
  text?: string,
): HTMLElementTagNameMap[K] {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (attrs) for (const k of Object.keys(attrs)) e.setAttribute(k, attrs[k]);
  if (text !== undefined) e.textContent = text;
  return e;
}

function mmss(t: number): string {
  const s = Math.max(0, Math.floor(t));
  return `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}

const TODS: { id: TimeOfDay; label: string }[] = [
  { id: "day", label: "日景" },
  { id: "dusk", label: "黄昏" },
  { id: "night", label: "夜景" },
];
const SEC_DEFAULT: Record<Exclude<SectionMode, "none">, { value: number; max: number }> = {
  "A-A": { value: 12.3, max: 33.6 },
  "B-B": { value: 8.55, max: 12.7 },
};

export function createHud(app: App): SceneModule {
  const root = document.getElementById("hud-root");
  if (!root) return { update() {} };
  const st = app.state;
  const data = app.data;
  const cycle = data.showcases.cycle_s;
  const total = data.showcases.count;

  const stop = (e: Event) => e.stopPropagation();
  const shield = (e: HTMLElement) => {
    for (const ev of ["pointerdown", "pointermove", "pointerup", "wheel", "mousedown", "touchstart", "contextmenu"])
      e.addEventListener(ev, stop, { passive: true } as AddEventListenerOptions);
  };
  const button = (label: string, testid: string, onClick: () => void, title?: string, cls = "hud-btn") => {
    const b = el("button", cls, { type: "button", "data-testid": testid }, label);
    if (title) b.title = title;
    b.addEventListener("click", () => {
      onClick();
      b.blur();
    });
    return b;
  };
  const section = (title: string, parent: HTMLElement) => {
    const s = el("section", "hud-sec");
    s.appendChild(el("h3", "hud-h", undefined, title));
    parent.appendChild(s);
    return s;
  };

  // ---------- global collapse ----------
  const wrap = el("div", "hud");
  root.appendChild(wrap);
  let collapsed = false;
  const collapseBtn = el("button", "hud-collapse", { type: "button", "data-testid": "hud-collapse", title: "显示/隐藏界面 (H)" }, "隐藏界面");
  const setCollapsed = (c: boolean) => {
    collapsed = c;
    wrap.classList.toggle("collapsed", c);
    collapseBtn.textContent = c ? "显示界面" : "隐藏界面";
  };
  collapseBtn.addEventListener("click", () => {
    setCollapsed(!collapsed);
    collapseBtn.blur();
  });
  root.appendChild(collapseBtn);
  shield(collapseBtn);

  // ---------- top-left: title + telemetry ----------
  const left = el("div", "hud-left");
  wrap.appendChild(left);
  const title = el("div", "hud-title");
  title.appendChild(el("div", "hud-title-main", undefined, "流觞曲水 V2·R12"));
  title.appendChild(el("div", "hud-title-sub", undefined, "CAUP C 楼南侧下沉广场 · 三维交互动画"));
  left.appendChild(title);

  const tele = el("div", "hud-panel hud-tele");
  left.appendChild(tele);
  shield(tele);
  const row = (label: string, testid: string, parent: HTMLElement = tele) => {
    const r = el("div", "tele-row");
    r.appendChild(el("span", "tele-k", undefined, label));
    const v = el("span", "tele-v", { "data-testid": testid });
    r.appendChild(v);
    parent.appendChild(r);
    return v;
  };
  const tTime = row("仿真时间", "tele-time");
  const tVisible = row("水上可见展柜", "tele-visible");
  const tSub = row("潜行展柜", "tele-submerged");
  const tRatio = row("流速比", "tele-ratio");
  const tClear = row("东拱净空", "tele-clearance");
  tele.appendChild(
    el("div", "tele-note", undefined, "设计取舍：低于 0.20 m 基准，品丞定案"),
  );
  const tLift = row("升降平台", "tele-lift");
  const tView = row("当前视角", "tele-view");
  const tFps = row("帧率", "tele-fps");
  tele.appendChild(
    el("div", "tele-foot", undefined, `R12 · 源码基线 ${String(data.meta.source_commit)} · 坐标 X东 Y北 Z上 (m)`),
  );

  // ---------- bottom-left: playback ----------
  const bar = el("div", "hud-panel hud-play");
  wrap.appendChild(bar);
  shield(bar);
  const btnPlay = button("暂停", "btn-play", () => {
    if (st.playing) st.playing = false;
    else {
      st.playing = true;
      if (st.speed === 0) {
        st.speed = 1;
        app.emit("speed");
      }
    }
    app.emit("playing");
  });
  btnPlay.classList.add("hud-btn-main");
  let demoMul = 15;      // 演示倍速（观看用）
  let physK = 1;         // 物理流速系数（噪声驱动，±15%）
  const speedLbl = el("span", "play-time", undefined, "×15");
  const speedSlider = el("input", "hud-range play-speed", {
    type: "range",
    min: "1",
    max: "40",
    step: "1",
    value: "15",
    "data-testid": "speed-slider",
    "aria-label": "演示倍速",
  });
  const applySpeed = () => {
    demoMul = Number(speedSlider.value);
    st.speed = demoMul * physK;
    speedLbl.textContent = `×${demoMul.toFixed(0)}`;
    app.emit("speed");
  };
  speedSlider.addEventListener("input", applySpeed);
  const btnReset = button("复位视角", "btn-reset-view", () => app.api.resetView?.(), "回到鸟瞰全景");
  const r1 = el("div", "play-row");
  r1.append(btnPlay, speedSlider, speedLbl, btnReset);
  const timeline = el("input", "hud-range play-timeline", {
    type: "range",
    min: "0",
    max: String(cycle),
    step: "0.5",
    value: "0",
    "data-testid": "timeline",
    "aria-label": "时间轴",
  });
  const timeLbl = el("span", "play-time", undefined, `00:00 / ${mmss(cycle)}`);
  let dragging = false;
  timeline.addEventListener("pointerdown", () => (dragging = true));
  window.addEventListener("pointerup", () => (dragging = false));
  timeline.addEventListener("change", () => (dragging = false));
  timeline.addEventListener("input", () => {
    st.simTime = Number(timeline.value);
    timeLbl.textContent = `${mmss(st.simTime)} / ${mmss(cycle)}`;
    app.emit("simTime");
  });
  const r2 = el("div", "play-row");
  r2.append(timeline, timeLbl);
  // 环境噪声（dB）→ 目标水声 → 泵档 → 流速系数
  const noiseLbl = el("span", "play-time", undefined, "噪声 65 dB");
  const noiseSlider = el("input", "hud-range play-noise", {
    type: "range",
    min: "40",
    max: "75",
    step: "1",
    value: "65",
    "data-testid": "noise-slider",
    "aria-label": "环境噪声 dB",
  });
  const noiseInfo = el("span", "play-noise-info", undefined, "");
  const applyNoise = () => {
    const N = Number(noiseSlider.value);
    // 物理流速系数：0.85 ~ 1.15（窄区间，展柜速度只在这里面变，变化幅度 ±15%）
    physK = Math.round((0.85 + ((N - 40) / 35) * 0.30) * 100) / 100;
    st.speed = demoMul * physK;
    st.playing = true;
    app.api.setFlowFactor?.(physK);
    noiseLbl.textContent = `环境噪声 ${N} dB`;
    const Lw = 55.7 + 10 * Math.log10(physK);
    const vp = data.hydraulics.v_pool_mps * physK;
    noiseInfo.textContent =
      `→ 水声 ${Lw.toFixed(1)} dB · 泵 ${Math.round(216 * physK)} m³/h · 池水 ${vp.toFixed(3)} m/s · 流速 ×${physK.toFixed(2)}`;
    app.emit("speed");
  };
  noiseSlider.addEventListener("input", applyNoise);
  const r3 = el("div", "play-row");
  r3.append(noiseLbl, noiseSlider, noiseInfo);
  bar.append(r1, r2, r3);
  applyNoise();
  applySpeed();

  // ---------- right column ----------
  const right = el("div", "hud-right");
  wrap.appendChild(right);
  shield(right);
  let rightOpen = true;
  const rightToggle = el("button", "hud-right-toggle", { type: "button", "data-testid": "hud-right-toggle" }, "控制面板 ▾");
  rightToggle.addEventListener("click", () => {
    rightOpen = !rightOpen;
    right.classList.toggle("closed", !rightOpen);
    rightToggle.textContent = rightOpen ? "控制面板 ▾" : "控制面板 ▸";
    rightToggle.blur();
  });
  right.appendChild(rightToggle);
  const rbody = el("div", "hud-panel hud-rbody");
  right.appendChild(rbody);

  // scene modes
  const secMode = section("场景模式", rbody);
  const todBtns = new Map<TimeOfDay, HTMLButtonElement>();
  const todSeg = el("div", "hud-seg hud-seg-3");
  for (const t of TODS) {
    const b = button(t.label, `tod-${t.id}`, () => {
      st.timeOfDay = t.id;
      app.emit("timeOfDay");
    }, undefined);
    todBtns.set(t.id, b);
    todSeg.appendChild(b);
  }
  secMode.appendChild(todSeg);
  const btnTour = button("游客视角漫游", "toggle-tour", () => {
    st.autoTour = !st.autoTour;
    app.emit("autoTour");
  }, "游客视角漫游环线 (T)", "hud-btn hud-wide");
  const btnXray = button("结构 X-Ray 透视", "toggle-xray", () => {
    st.xray = !st.xray;
    app.emit("xray");
  }, "结构透视 (X)", "hud-btn hud-wide");
  const btnPresence = button("有人靠近 · 放慢展柜", "toggle-presence", () => {
    st.presence = !st.presence;
    app.emit("presence");
  }, "有人靠近时展柜减速到 35%，留出观看时间 (P)", "hud-btn hud-wide");
  secMode.append(btnTour, btnXray, btnPresence);

  // section
  const secCut = section("剖切", rbody);
  const secBtns = new Map<SectionMode, HTMLButtonElement>();
  const secDefs: [SectionMode, string, string][] = [
    ["none", "section-none", "无剖切"],
    ["A-A", "section-AA", "A-A 南北剖 X=12.30"],
    ["B-B", "section-BB", "B-B 东西剖 Y=8.55"],
  ];
  const secList = el("div", "hud-list");
  for (const [mode, tid, label] of secDefs) {
    const b = button(label, tid, () => {
      st.section.mode = mode;
      if (mode !== "none") st.section.value = SEC_DEFAULT[mode].value;
      syncSection();
      app.emit("section");
    }, undefined, "hud-btn hud-wide");
    secBtns.set(mode, b);
    secList.appendChild(b);
  }
  secCut.appendChild(secList);
  const secSlider = el("input", "hud-range", {
    type: "range",
    min: "0",
    max: "33.6",
    step: "0.05",
    value: "12.3",
    "data-testid": "section-slider",
    "aria-label": "剖切位置",
  });
  const secVal = el("span", "sec-val", undefined, "—");
  const secRow = el("div", "play-row");
  secRow.append(secSlider, secVal);
  secSlider.addEventListener("input", () => {
    st.section.value = Number(secSlider.value);
    secVal.textContent = `${st.section.value.toFixed(2)} m`;
    app.emit("section");
  });
  const flipLbl = el("label", "hud-check");
  const flipBox = el("input", undefined, { type: "checkbox", "data-testid": "section-flip" });
  flipBox.addEventListener("change", () => {
    st.section.flip = flipBox.checked;
    app.emit("section");
  });
  flipLbl.append(flipBox, el("span", undefined, undefined, "翻转保留侧"));
  secCut.append(secRow, flipLbl);

  // views
  const secViews = section("视角", rbody);
  const viewGrid = el("div", "hud-list");
  const viewBtns: { label: string; b: HTMLButtonElement }[] = [];
  for (const p of VIEW_PRESETS) {
    const b = button(p.label, `view-${p.id}`, () => app.api.flyTo?.(p.id), p.caption, "hud-btn hud-wide hud-left-align");
    viewBtns.push({ label: p.label, b });
    viewGrid.appendChild(b);
  }
  secViews.appendChild(viewGrid);

  // layers
  const secLayers = section("图层", rbody);
  const layerBoxes = new Map<string, HTMLInputElement>();
  const mkCheck = (label: string, testid: string, checked: boolean, on: (v: boolean) => void) => {
    const l = el("label", "hud-check");
    const c = el("input", undefined, { type: "checkbox", "data-testid": testid });
    c.checked = checked;
    c.addEventListener("change", () => on(c.checked));
    l.append(c, el("span", undefined, undefined, label));
    secLayers.appendChild(l);
    return c;
  };
  for (const L of TOGGLE_LAYERS) {
    layerBoxes.set(
      L.key,
      mkCheck(L.label, `layer-${L.key}`, st.layers[L.key], (v) => {
        st.layers[L.key] = v;
        app.emit("layers");
      }),
    );
  }
  const liftBox = mkCheck("西侧升降平台运行", "toggle-lift", st.liftEnabled, (v) => {
    st.liftEnabled = v;
    app.emit("liftEnabled");
  });

  // ---------- state -> DOM sync ----------
  const setActive = (b: HTMLElement, on: boolean) => {
    b.classList.toggle("active", on);
    b.setAttribute("aria-pressed", String(on));
  };
  function syncPlayback() {
    btnPlay.textContent = st.playing ? "暂停" : "播放";
    if (document.activeElement !== speedSlider) speedSlider.value = String(demoMul);
    speedLbl.textContent = `×${demoMul.toFixed(0)}`;
  }
  function syncTod() {
    for (const [id, b] of todBtns) setActive(b, st.timeOfDay === id);
  }
  function syncSection() {
    const m = st.section.mode;
    for (const [id, b] of secBtns) setActive(b, m === id);
    secSlider.disabled = m === "none";
    if (m !== "none") secSlider.max = String(SEC_DEFAULT[m].max);
    secSlider.value = String(st.section.value);
    secVal.textContent = m === "none" ? "—" : `${st.section.value.toFixed(2)} m`;
    flipBox.checked = st.section.flip;
    flipBox.disabled = m === "none";
  }
  function syncViews() {
    for (const v of viewBtns) setActive(v.b, v.label === st.viewLabel);
  }
  function syncAll() {
    syncPlayback();
    syncTod();
    syncSection();
    syncViews();
    setActive(btnTour, st.autoTour);
    setActive(btnXray, st.xray);
    setActive(btnPresence, st.presence);
    for (const [k, c] of layerBoxes) c.checked = st.layers[k as keyof AppState["layers"]];
    liftBox.checked = st.liftEnabled;
  }
  app.on("speed", syncPlayback);
  app.on("playing", syncPlayback);
  app.on("timeOfDay", syncTod);
  app.on("section", syncSection);
  app.on("viewLabel", syncViews);
  app.on("autoTour", () => setActive(btnTour, st.autoTour));
  app.on("xray", () => setActive(btnXray, st.xray));
  app.on("presence", () => setActive(btnPresence, st.presence));
  app.on("layers", () => {
    for (const [k, c] of layerBoxes) c.checked = st.layers[k as keyof AppState["layers"]];
  });
  app.on("liftEnabled", () => (liftBox.checked = st.liftEnabled));
  syncAll();

  // ---------- keyboard ----------
  window.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const t = e.target as HTMLElement | null;
    if (t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.tagName === "SELECT" || t.isContentEditable)) return;
    const k = e.key.toLowerCase();
    if (e.key === " ") btnPlay.click();
    else if (k === "1") todBtns.get("day")?.click();
    else if (k === "2") todBtns.get("dusk")?.click();
    else if (k === "3") todBtns.get("night")?.click();
    else if (k === "x") btnXray.click();
    else if (k === "t") btnTour.click();
    else if (k === "p") btnPresence.click();
    else if (k === "h") collapseBtn.click();
    else return;
    e.preventDefault();
  });

  // ---------- telemetry ----------
  const cl = data.bridge.clearance.min_clearance_m;
  const ratioText = () => {
    const k = physK;
    const vs = data.showcases.speed_mps * k;
    const vp = data.hydraulics.v_pool_mps * k;
    const gamma = data.kinematics.speed_ratio_vs_pool_water;
    return `展柜 ${vs.toFixed(3)} m/s ÷ 池水 ${vp.toFixed(3)} m/s ⇒ γ = ${Number(gamma).toFixed(3)}` +
      `（渠道 ${(data.hydraulics.v_channel_mps * k).toFixed(3)} m/s）`;
  };
  const ratioEl = tRatio;
  const clearText = `东拱最低采样净空 ${cl.toFixed(3)} m`;
  tClear.textContent = clearText;
  let acc = 1;
  const last: Record<string, string> = {};
  const put = (e: HTMLElement, key: string, s: string) => {
    if (last[key] !== s) {
      last[key] = s;
      e.textContent = s;
    }
  };

  return {
    update(f: FrameContext) {
      // timeline follows simTime every frame (cheap, only writes on change)
      if (!dragging && document.activeElement !== timeline) {
        const v = String(Math.round(f.simTime * 2) / 2);
        if (timeline.value !== v) timeline.value = v;
      }
      acc += f.realDt;
      if (acc < 0.2) return;
      acc = 0;
      const t = f.simTime;
      const tl = app.telemetry;
      if (!dragging) put(timeLbl, "tl", `${mmss(t)} / ${mmss(cycle)}`);
      put(tTime, "time", `t = ${t.toFixed(1)} s（${mmss(t)} / ${mmss(cycle)}）`);
      put(tVisible, "vis", `${tl.visibleShowcases} / ${total}　亮灯 ${tl.litShowcases}`);
      put(tSub, "sub", `${tl.submergedShowcases}`);
      put(ratioEl, "ratio", `${ratioText()}，流速 ×${st.speed.toFixed(2)}`);
      put(tLift, "lift", `z = ${tl.liftZ >= 0 ? "+" : "−"}${Math.abs(tl.liftZ).toFixed(2)} m`);
      put(tView, "view", st.viewLabel);
      put(tFps, "fps", `${Math.round(tl.fps)}`);
    },
    setTimeOfDay() {
      syncTod();
    },
    setXray(on: boolean) {
      setActive(btnXray, on);
    },
  };
}
