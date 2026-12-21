// Shared runtime contract between modules.  Owned by the integrator (main.ts).
// Every module receives the same App object; modules never import each other directly,
// they talk through app.state (read), app.api (registered functions) and app.telemetry (write).
import type * as THREE from "three";
import type { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import type { SceneData, ViewDef } from "./types";

export type TimeOfDay = "day" | "dusk" | "night";

/** HUD layer toggles (brief §4) + always-on infrastructure roots. */
export type LayerKey =
  | "colonnade" // C楼柱廊 (L0 context)
  | "water" // 水体与跌水 (water surfaces, nappes, splash)
  | "showcases" // 浮移展柜与悬臂 (cases, arms, rails)
  | "bridge" // 东石拱桥
  | "bamboo" // 亭1竹铺装
  | "boards" // 竖向展板与阅读台
  | "cups" // 流觞粒子 (floating cups + hidden-return particles)
  | "terrain" // terraces / pool / trench (always on)
  | "pavilions" // SW pavilions (always on)
  | "stair_lift" // west stair + lift (always on)
  | "hidden" // pump room + return pipes (always on; visible mostly in X-ray)
  | "lighting"; // light fixtures (always on)

export const TOGGLE_LAYERS: { key: LayerKey; label: string }[] = [
  { key: "colonnade", label: "C楼柱廊" },
  { key: "water", label: "水体与跌水" },
  { key: "showcases", label: "浮移展柜与悬臂" },
  { key: "bridge", label: "东石拱桥" },
  { key: "bamboo", label: "亭1竹铺装" },
  { key: "boards", label: "竖向展板与阅读台" },
  { key: "cups", label: "流觞粒子" },
];

export type SectionMode = "none" | "A-A" | "B-B";

export interface AppState {
  /** simulation time in seconds, wraps to [0, data.showcases.cycle_s) (19.5 min) */
  simTime: number;
  /** playback multiplier: 0 (paused) | 1 | 5 | 15 | 40 ; default 15 */
  speed: number;
  playing: boolean;
  timeOfDay: TimeOfDay;
  xray: boolean;
  section: { mode: SectionMode; value: number; flip: boolean };
  layers: Record<LayerKey, boolean>;
  liftEnabled: boolean;
  autoTour: boolean;
  /** 有人靠近：展柜运动放慢到 35% */
  presence: boolean;
  /** current camera description shown in telemetry */
  viewLabel: string;
}

/** Per-frame context handed to every module's update(). */
export interface FrameContext {
  simTime: number; // s
  simDt: number; // s of simulated time advanced this frame (realDt * speed, 0 when paused)
  realTime: number; // s since start (wall clock, for idle wave animation even when paused)
  realDt: number; // s
  /** 0 = day, 0.5 = dusk, 1 = night, smoothly interpolated by main (~1.5 s blend) */
  night: number;
  /** 0 or 1, smoothly interpolated X-ray amount */
  xray: number;
  state: AppState;
  camera: THREE.PerspectiveCamera;
}

export interface SceneModule {
  update(f: FrameContext): void;
  /** called once when the target time-of-day changes (f.night animates afterwards) */
  setTimeOfDay?(mode: TimeOfDay): void;
  setXray?(on: boolean): void;
}

export interface ShowcasePoseOut {
  phase: "upper_drift" | "west_descent" | "submerged_return" | "east_ascent";
  visible: boolean;
  s: number;
}

/** Functions modules register for each other (all optional until registered). */
export interface AppApi {
  /** world centre of showcase i (0..18) at the current simTime; written into out */
  showcasePose?: (i: number, out: THREE.Vector3) => ShowcasePoseOut;
  /** fly the camera to a named view or ad-hoc eye/target */
  flyTo?: (view: ViewDef | string, seconds?: number) => void;
  setFollowShowcase?: (on: boolean, index?: number) => void;
  /** 环境噪声 → 流速系数（水泵档位），由 HUD 的噪声滑杆调用 */
  setFlowFactor?: (k: number) => void;
  resetView?: () => void;
}

export interface Telemetry {
  visibleShowcases: number;
  submergedShowcases: number;
  litShowcases: number;
  liftZ: number;
  cupsActive: number;
  fps: number;
}

export interface App {
  data: SceneData;
  scene: THREE.Scene;
  renderer: THREE.WebGLRenderer;
  camera: THREE.PerspectiveCamera;
  controls: OrbitControls;
  state: AppState;
  /** one Group per layer, already added to the scene; main toggles .visible */
  roots: Record<LayerKey, THREE.Group>;
  api: AppApi;
  telemetry: Telemetry;
  /** active section clipping planes (main updates in place; empty array = no section).
   *  Assigned to renderer.clippingPlanes, so every material with clipping support is cut.
   *  Custom ShaderMaterials MUST set `clipping: true` and include the three clipping chunks. */
  clipPlanes: THREE.Plane[];
  /** subscribe to state changes made by the UI (key = AppState field name) */
  on(key: keyof AppState | "*", cb: (state: AppState) => void): void;
  /** UI calls this after mutating app.state */
  emit(key: keyof AppState): void;
}
