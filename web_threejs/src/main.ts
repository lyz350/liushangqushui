// Integrator: loads scene_data.json, owns renderer / camera / state / clock, wires modules.
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import type { App, AppState, FrameContext, LayerKey, SceneModule } from "./app";
import type { SceneData } from "./types";
import { createSite } from "./scene/site";
import { createWater } from "./water/water";
import { createShowcases } from "./kinetics/showcases";
import { createLift } from "./kinetics/lift";
import { createCameraRig } from "./camera/rig";
import { createHud } from "./ui/hud";
import "./ui/hud.css";

const LAYER_KEYS: LayerKey[] = [
  "colonnade", "water", "showcases", "bridge", "bamboo", "boards", "cups",
  "terrain", "pavilions", "stair_lift", "hidden", "lighting",
];

async function boot(): Promise<void> {
  const res = await fetch(new URL("scene_data.json", document.baseURI).href);
  if (!res.ok) throw new Error(`scene_data.json: HTTP ${res.status}`);
  const data = (await res.json()) as SceneData;

  const canvas = document.getElementById("viewport") as HTMLCanvasElement;
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.setSize(window.innerWidth, window.innerHeight, false);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.0;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  renderer.localClippingEnabled = true;

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(50, window.innerWidth / window.innerHeight, 0.05, 400);
  camera.up.set(0, 0, 1); // Z-up world (Rhino frame), set BEFORE OrbitControls
  camera.position.set(9.5, -13.5, 17.5);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.dampingFactor = 0.08;
  controls.target.set(17.2, 6.6, -1.0);
  controls.maxDistance = 120;
  controls.minDistance = 0.3;
  controls.update();

  const roots = {} as Record<LayerKey, THREE.Group>;
  for (const k of LAYER_KEYS) {
    const g = new THREE.Group();
    g.name = `root_${k}`;
    scene.add(g);
    roots[k] = g;
  }

  const state: AppState = {
    simTime: 0,
    speed: 16,
    playing: true,
    timeOfDay: "day",
    xray: false,
    section: { mode: "none", value: 12.3, flip: false },
    layers: Object.fromEntries(LAYER_KEYS.map((k) => [k, true])) as Record<LayerKey, boolean>,
    liftEnabled: true,
    autoTour: false,
    presence: false,
    viewLabel: "鸟瞰全景",
  };

  const listeners = new Map<string, ((s: AppState) => void)[]>();
  const clipPlanes: THREE.Plane[] = [];
  const app: App = {
    data, scene, renderer, camera, controls, state, roots, clipPlanes,
    api: {},
    telemetry: { visibleShowcases: 0, submergedShowcases: 0, litShowcases: 0, liftZ: 0, cupsActive: 0, fps: 0 },
    on(key, cb) {
      const arr = listeners.get(key) ?? [];
      arr.push(cb);
      listeners.set(key, arr);
    },
    emit(key) {
      for (const cb of listeners.get(key) ?? []) cb(state);
      for (const cb of listeners.get("*") ?? []) cb(state);
    },
  };

  // --- section planes (A-A: X = value, B-B: Y = value) -------------------
  const sectionPlane = new THREE.Plane();
  const applySection = () => {
    const s = state.section;
    clipPlanes.length = 0;
    if (s.mode !== "none") {
      const sign = s.flip ? -1 : 1;
      // A-A keeps the east part (x >= value) by default -> section seen from the west;
      // B-B keeps the south part (y <= value) by default -> section seen from the north (colonnade)
      if (s.mode === "A-A") sectionPlane.set(new THREE.Vector3(sign, 0, 0), -sign * s.value);
      else sectionPlane.set(new THREE.Vector3(0, -sign, 0), sign * s.value);
      clipPlanes.push(sectionPlane);
    }
    renderer.clippingPlanes = clipPlanes.length ? [sectionPlane] : [];
  };
  app.on("section", applySection);
  app.on("layers", () => {
    for (const k of LAYER_KEYS) roots[k].visible = state.layers[k];
  });

  const modules: SceneModule[] = [];
  const add = (name: string, make: () => SceneModule) => {
    try {
      modules.push(make());
    } catch (err) {
      console.error(`[module ${name}] init failed`, err);
      throw err;
    }
  };
  add("site", () => createSite(app));
  add("water", () => createWater(app));
  add("showcases", () => createShowcases(app));
  add("lift", () => createLift(app));
  add("camera", () => createCameraRig(app));
  add("hud", () => createHud(app));

  app.on("timeOfDay", (s) => modules.forEach((m) => m.setTimeOfDay?.(s.timeOfDay)));
  app.on("xray", (s) => modules.forEach((m) => m.setXray?.(s.xray)));
  modules.forEach((m) => m.setTimeOfDay?.(state.timeOfDay));

  const onResize = () => {
    renderer.setSize(window.innerWidth, window.innerHeight, false);
    camera.aspect = window.innerWidth / window.innerHeight;
    camera.updateProjectionMatrix();
  };
  window.addEventListener("resize", onResize);
  onResize();

  // --- clock ------------------------------------------------------------
  const cycle = data.showcases.cycle_s;
  const nightTarget = { day: 0, dusk: 0.5, night: 1 } as const;
  const f: FrameContext = { simTime: 0, simDt: 0, realTime: 0, realDt: 0, night: 0, xray: 0, state, camera };
  let last = performance.now();
  let fpsAcc = 0;
  let fpsFrames = 0;
  let frameCount = 0;

  const step = (realDt: number) => {
    const simDt = state.playing ? realDt * state.speed : 0;
    state.simTime = (((state.simTime + simDt) % cycle) + cycle) % cycle;
    f.simTime = state.simTime;
    f.simDt = simDt;
    f.realDt = realDt;
    f.realTime += realDt;
    const k = 1 - Math.exp(-realDt * 2.5);
    f.night += (nightTarget[state.timeOfDay] - f.night) * k;
    f.xray += ((state.xray ? 1 : 0) - f.xray) * k;
    if (Math.abs(f.night - nightTarget[state.timeOfDay]) < 1e-3) f.night = nightTarget[state.timeOfDay];
    if (Math.abs(f.xray - (state.xray ? 1 : 0)) < 1e-3) f.xray = state.xray ? 1 : 0;
    for (const m of modules) m.update(f);
    controls.update();
    renderer.render(scene, camera);
  };

  const loop = (now: number) => {
    const realDt = Math.min(0.1, (now - last) / 1000);
    last = now;
    fpsAcc += realDt;
    fpsFrames++;
    if (fpsAcc > 0.5) {
      app.telemetry.fps = fpsFrames / fpsAcc;
      fpsAcc = 0;
      fpsFrames = 0;
    }
    step(realDt);
    frameCount++;
    if (frameCount === 3) (window as unknown as Record<string, unknown>).__ready = true;
    requestAnimationFrame(loop);
  };
  requestAnimationFrame(loop);

  // --- test / automation hook (Playwright) -----------------------------
  (window as unknown as Record<string, unknown>).__app = {
    app,
    set(patch: Partial<AppState>) {
      for (const [key, v] of Object.entries(patch)) {
        (state as unknown as Record<string, unknown>)[key] = v;
        app.emit(key as keyof AppState);
      }
    },
    /** advance simulation deterministically and settle blends (night / xray) */
    advance(simSeconds: number) {
      state.simTime = (((state.simTime + simSeconds) % cycle) + cycle) % cycle;
      const playing = state.playing;
      state.playing = false;
      for (let i = 0; i < 90; i++) step(1 / 30);
      state.playing = playing;
    },
    telemetry: () => ({ ...app.telemetry, simTime: state.simTime, viewLabel: state.viewLabel }),
  };
}

boot().catch((err) => {
  console.error(err);
  const el = document.getElementById("boot-error");
  if (el) {
    el.textContent = `加载失败：${String(err)}`;
    el.style.display = "block";
  }
});
