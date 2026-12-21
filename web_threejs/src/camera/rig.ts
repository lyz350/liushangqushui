// Camera rig: preset fly-to, follow-showcase chase camera, auto tour with subtitles.
// World frame: Rhino metres, Z up.  Camera moves in real time (f.realDt), independent of sim speed.
import * as THREE from "three";
import type { App, SceneModule, ShowcasePoseOut, FrameContext } from "../app";
import type { ViewDef } from "../types";
import { VIEW_PRESETS, resolveView, lensToFov, OVERVIEW, type ViewPreset } from "./views";

const MIN_EYE_Z = -1.15; // keep the follow camera above the water (-1.35)
const CAPTION_HOLD_S = 5;
const TOUR_TRAVEL_S = 4;
const TOUR_DWELL_S = 5;
const TOUR_FOLLOW_S = 12;
const FOLLOW_RATE = 2.2; // 1/s exponential damping of the chase offset

const PHASE_ZH: Record<ShowcasePoseOut["phase"], string> = {
  upper_drift: "上轨漂移",
  west_descent: "西端下潜",
  submerged_return: "暗槽回程",
  east_ascent: "东端破水",
};

const ease = (u: number): number => (u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2);

interface Fly {
  t: number;
  dur: number;
  p0: THREE.Vector3;
  p1: THREE.Vector3;
  t0: THREE.Vector3;
  t1: THREE.Vector3;
  fov0: number;
  fov1: number;
  lift: number;
}

interface Tour {
  active: boolean;
  i: number;
  stage: "travel" | "dwell" | "follow";
  t: number;
  eyeCurve: THREE.CatmullRomCurve3 | null;
  tgtCurve: THREE.CatmullRomCurve3 | null;
  eye0: THREE.Vector3;
  tgt0: THREE.Vector3;
  fov0: number;
  view: ViewDef | null;
}

export function createCameraRig(app: App): SceneModule {
  const { camera, controls, state } = app;

  // ---- caption --------------------------------------------------------
  let capEl = document.getElementById("tour-caption") as HTMLDivElement | null;
  if (!capEl) {
    capEl = document.createElement("div");
    capEl.id = "tour-caption";
    Object.assign(capEl.style, {
      position: "fixed",
      left: "50%",
      bottom: "64px",
      transform: "translateX(-50%)",
      maxWidth: "880px",
      width: "max-content",
      padding: "10px 20px",
      background: "rgba(10,14,20,0.62)",
      borderRadius: "6px",
      color: "#fff",
      font: '15px/1.6 "Microsoft YaHei", system-ui, sans-serif',
      textAlign: "center",
      opacity: "0",
      transition: "opacity 0.6s ease",
      pointerEvents: "none",
      zIndex: "20",
    } as Partial<CSSStyleDeclaration>);
    document.body.appendChild(capEl);
  }
  let capLeft = 0;
  const showCaption = (text: string, seconds: number) => {
    if (!capEl || !text) return;
    capEl.textContent = text;
    capEl.style.opacity = "1";
    capLeft = seconds;
  };

  // ---- helpers --------------------------------------------------------
  const setLabel = (label: string) => {
    if (state.viewLabel === label) return;
    state.viewLabel = label;
    app.emit("viewLabel");
  };
  const setFov = (fov: number) => {
    if (Math.abs(camera.fov - fov) < 1e-4) return;
    camera.fov = fov;
    camera.updateProjectionMatrix();
  };
  const findPreset = (key: string): ViewPreset | undefined =>
    VIEW_PRESETS.find((p) => p.id === key) ??
    VIEW_PRESETS.find((p) => typeof p.source === "string" && p.source === key) ??
    VIEW_PRESETS.find((p) => typeof p.source !== "string" && p.source.name === key);
  const namedView = (name: string): ViewDef | undefined => app.data.views.find((v) => v.name === name);

  // ---- fly ------------------------------------------------------------
  let fly: Fly | null = null;
  const endFly = () => {
    if (fly) controls.enabled = true;
    fly = null;
  };

  function startFly(view: ViewDef, seconds: number) {
    endFly();
    const p1 = new THREE.Vector3(...view.eye);
    const t1 = new THREE.Vector3(...view.target);
    const fov1 = lensToFov(view.lens_mm);
    if (seconds <= 0) {
      camera.position.copy(p1);
      controls.target.copy(t1);
      setFov(fov1);
      camera.lookAt(t1);
      return;
    }
    const dist = camera.position.distanceTo(p1);
    fly = {
      t: 0,
      dur: seconds,
      p0: camera.position.clone(),
      p1,
      t0: controls.target.clone(),
      t1,
      fov0: camera.fov,
      fov1,
      lift: dist < 6 ? 0 : Math.min(4, dist * 0.12), // arc over the pavilion roofs on long moves
    };
    controls.enabled = false;
  }

  function updateFly(dt: number) {
    if (!fly) return;
    fly.t += dt;
    const u = Math.min(1, fly.t / fly.dur);
    const e = ease(u);
    camera.position.lerpVectors(fly.p0, fly.p1, e);
    camera.position.z += fly.lift * 4 * e * (1 - e);
    controls.target.lerpVectors(fly.t0, fly.t1, e);
    setFov(fly.fov0 + (fly.fov1 - fly.fov0) * e);
    if (u >= 1) endFly();
  }

  // ---- follow ---------------------------------------------------------
  const follow = { on: false, index: 0, ready: false, phase: "" as string };
  const offEye = new THREE.Vector3();
  const offTgt = new THREE.Vector3();
  const c = new THREE.Vector3();
  const dEye = new THREE.Vector3();
  const dTgt = new THREE.Vector3();
  const FOLLOW_FOV = lensToFov(35);

  function pickIndex(): number {
    const pose = app.api.showcasePose;
    if (!pose) return 0;
    const nShow = (app.data as any).showcases?.count ?? 0;
    let ascent = -1;
    let ascentS = Infinity;
    let sub = -1;
    let subS = -Infinity;
    for (let i = 0; i < nShow; i++) {
      const o = pose(i, c);
      if (o.phase === "east_ascent" && o.s < ascentS) {
        ascent = i;
        ascentS = o.s;
      } else if (o.phase === "submerged_return" && o.s > subS) {
        sub = i;
        subS = o.s;
      }
    }
    return ascent >= 0 ? ascent : sub >= 0 ? sub : 0;
  }

  /** desired eye/target for the case at c in the given phase (absolute world coordinates) */
  function framing(phase: ShowcasePoseOut["phase"]) {
    switch (phase) {
      case "upper_drift": // moving west: camera south-east, slightly above the case
        dEye.set(c.x + 1.2, c.y - 3.2, c.z + 0.25);
        dTgt.set(c.x - 0.6, c.y, c.z);
        break;
      case "west_descent":
        dEye.set(c.x + 1.4, c.y - 3.2, -0.5);
        dTgt.set(c.x, c.y, c.z);
        break;
      case "submerged_return": // look down through the surface
        dEye.set(c.x - 0.6, c.y - 2.4, -0.25);
        dTgt.set(c.x + 0.6, c.y, c.z);
        break;
      default: // east_ascent: just above the surface
        dEye.set(c.x - 1.1, c.y - 2.8, -1.05);
        dTgt.set(c.x + 0.3, c.y, c.z + 0.15);
    }
    dEye.z = Math.max(dEye.z, MIN_EYE_Z);
  }

  function startFollow(index: number | undefined, snap: boolean) {
    const pose = app.api.showcasePose;
    if (!pose) return;
    endFly();
    follow.index = index ?? pickIndex();
    follow.on = true;
    follow.phase = "";
    const o = pose(follow.index, c);
    if (snap) {
      framing(o.phase);
      offEye.copy(dEye).sub(c);
      offTgt.copy(dTgt).sub(c);
      setFov(FOLLOW_FOV);
    } else {
      offEye.copy(camera.position).sub(c);
      offTgt.copy(controls.target).sub(c);
    }
    follow.ready = true;
    updateFollow(0);
  }

  function stopFollow() {
    follow.on = false;
  }

  function updateFollow(dt: number) {
    const pose = app.api.showcasePose;
    if (!follow.on || !pose) return;
    const o = pose(follow.index, c);
    framing(o.phase);
    dEye.sub(c);
    dTgt.sub(c);
    const k = 1 - Math.exp(-dt * FOLLOW_RATE);
    offEye.lerp(dEye, k);
    offTgt.lerp(dTgt, k);
    camera.position.copy(c).add(offEye);
    camera.position.z = Math.max(camera.position.z, MIN_EYE_Z);
    controls.target.copy(c).add(offTgt);
    setFov(camera.fov + (FOLLOW_FOV - camera.fov) * k);
    if (o.phase !== follow.phase) {
      follow.phase = o.phase;
      setLabel(`跟随浮出展柜 #${follow.index + 1}（${PHASE_ZH[o.phase]}）`);
    }
  }

  // ---- tour -----------------------------------------------------------
  const tour: Tour = {
    active: false,
    i: 0,
    stage: "travel",
    t: 0,
    eyeCurve: null,
    tgtCurve: null,
    eye0: new THREE.Vector3(),
    tgt0: new THREE.Vector3(),
    fov0: 50,
    view: null,
  };
  const tmpA = new THREE.Vector3();
  const tmpB = new THREE.Vector3();

  function makePath(a: THREE.Vector3, b: THREE.Vector3, lift: number): THREE.CatmullRomCurve3 | null {
    if (a.distanceTo(b) < 0.05) return null;
    const mid = a.clone().lerp(b, 0.5);
    mid.z += lift;
    return new THREE.CatmullRomCurve3([a.clone(), mid, b.clone()], false, "centripetal");
  }

  function beginTourStep() {
    const p = VIEW_PRESETS[tour.i];
    tour.t = 0;
    setLabel(p.label);
    showCaption(p.caption, TOUR_TRAVEL_S + TOUR_DWELL_S - 0.5);
    const view = resolveView(app.data, p);
    if (!view) {
      tour.stage = "follow";
      tour.view = null;
      startFollow(undefined, false);
      showCaption(p.caption, TOUR_FOLLOW_S - 0.5);
      return;
    }
    tour.stage = "travel";
    tour.view = view;
    tour.eye0.copy(camera.position);
    tour.tgt0.copy(controls.target);
    tour.fov0 = camera.fov;
    tmpA.set(...view.eye);
    tmpB.set(...view.target);
    const dist = tour.eye0.distanceTo(tmpA);
    tour.eyeCurve = makePath(tour.eye0, tmpA, Math.min(4, 0.4 + dist * 0.15));
    tour.tgtCurve = makePath(tour.tgt0, tmpB, 0);
  }

  function startTour() {
    if (tour.active) return;
    endFly();
    stopFollow();
    tour.active = true;
    tour.i = 0;
    beginTourStep();
  }

  function stopTour(notify: boolean) {
    if (!tour.active) return;
    tour.active = false;
    stopFollow();
    if (notify && state.autoTour) {
      state.autoTour = false;
      app.emit("autoTour");
    }
  }

  function updateTour(dt: number) {
    if (!tour.active) return;
    tour.t += dt;
    const view = tour.view;
    if (tour.stage === "follow") {
      if (tour.t >= TOUR_FOLLOW_S) {
        stopFollow();
        tour.i = (tour.i + 1) % VIEW_PRESETS.length;
        beginTourStep();
      }
      return;
    }
    if (!view) return;
    const eyeEnd = tmpA.set(...view.eye);
    const tgtEnd = tmpB.set(...view.target);
    const fovEnd = lensToFov(view.lens_mm);
    if (tour.stage === "travel") {
      const u = Math.min(1, tour.t / TOUR_TRAVEL_S);
      const e = ease(u);
      if (tour.eyeCurve) tour.eyeCurve.getPoint(e, camera.position);
      else camera.position.lerpVectors(tour.eye0, eyeEnd, e);
      if (tour.tgtCurve) tour.tgtCurve.getPoint(e, controls.target);
      else controls.target.lerpVectors(tour.tgt0, tgtEnd, e);
      setFov(tour.fov0 + (fovEnd - tour.fov0) * e);
      if (u >= 1) {
        tour.stage = "dwell";
        tour.t = 0;
      }
      return;
    }
    // dwell: slow orbit (~6 deg about the target) plus a 4 % dolly-in
    const u = Math.min(1, tour.t / TOUR_DWELL_S);
    const e = ease(u);
    const ang = 0.105 * e;
    const scale = 1 - 0.04 * e;
    const dx = eyeEnd.x - tgtEnd.x;
    const dy = eyeEnd.y - tgtEnd.y;
    const cs = Math.cos(ang);
    const sn = Math.sin(ang);
    camera.position.set(
      tgtEnd.x + (dx * cs - dy * sn) * scale,
      tgtEnd.y + (dx * sn + dy * cs) * scale,
      tgtEnd.z + (eyeEnd.z - tgtEnd.z) * scale,
    );
    controls.target.copy(tgtEnd);
    setFov(fovEnd);
    if (u >= 1) {
      tour.i = (tour.i + 1) % VIEW_PRESETS.length;
      beginTourStep();
    }
  }

  // ---- public API -----------------------------------------------------
  function flyTo(view: ViewDef | string, seconds = 2.2) {
    stopTour(true);
    stopFollow();
    if (typeof view === "string") {
      const p = findPreset(view);
      if (p) {
        if (p.source === "follow") {
          setLabel(p.label);
          showCaption(p.caption, CAPTION_HOLD_S);
          startFollow(undefined, seconds <= 0);
          if (!follow.on) setLabel(p.label); // showcasePose missing: nothing to follow
          return;
        }
        const v = resolveView(app.data, p);
        if (!v) return;
        setLabel(p.label);
        showCaption(p.caption, CAPTION_HOLD_S);
        startFly(v, seconds);
        return;
      }
      const v = namedView(view);
      if (!v) {
        console.warn(`[camera] unknown view "${view}"`);
        return;
      }
      setLabel(v.name);
      startFly(v, seconds);
      return;
    }
    setLabel(view.name);
    startFly(view, seconds);
  }

  app.api.flyTo = flyTo;
  app.api.resetView = () => flyTo("overview");
  app.api.setFollowShowcase = (on: boolean, index?: number) => {
    stopTour(true);
    if (!on) {
      stopFollow();
      return;
    }
    startFollow(index, false);
  };

  app.on("autoTour", () => {
    if (state.autoTour) startTour();
    else stopTour(false);
  });
  controls.addEventListener("start", () => {
    if (tour.active) stopTour(true);
    if (follow.on) stopFollow();
  });

  // initial state: instantly at overview
  startFly(OVERVIEW, 0);
  if (state.autoTour) startTour();

  return {
    update(f: FrameContext) {
      const dt = f.realDt;
      if (capLeft > 0) {
        capLeft -= dt;
        if (capLeft <= 0 && capEl) capEl.style.opacity = "0";
      }
      updateFly(dt);
      updateTour(dt);
      updateFollow(dt);
    },
  };
}
