// Pipeline B: water surfaces, cascade nappes + splash, 流觞 cups, hidden-return particles.
import * as THREE from "three";
import type { App, SceneModule, TimeOfDay } from "../app";
import { createCascade } from "./nappe";
import { createCups } from "./cups";
import { makeShared, makeWaterMaterial, type WaterBodyOpts } from "./waterShader";

const V = (r: number, g: number, b: number) => new THREE.Vector3(r, g, b);
// sky palettes (linear), day -> dusk -> night
const SKY = {
  top: [V(0.1, 0.28, 0.75), V(0.12, 0.14, 0.34), V(0.004, 0.01, 0.04)],
  hor: [V(0.55, 0.7, 0.88), V(0.85, 0.36, 0.2), V(0.02, 0.035, 0.08)],
  body: [V(0.04, 0.2, 0.23), V(0.03, 0.12, 0.15), V(0.004, 0.015, 0.025)],
};
function pick(list: THREE.Vector3[], night: number, out: THREE.Vector3): THREE.Vector3 {
  return night < 0.5 ? out.lerpVectors(list[0], list[1], night / 0.5) : out.lerpVectors(list[1], list[2], (night - 0.5) / 0.5);
}

function bodyOpts(name: string): WaterBodyOpts {
  if (name.includes("South_Arm")) return { flow: [1, 0], speed: 0.2, amp: 0.05, baseAlpha: 0.75 };
  if (name.includes("East_Arm")) return { flow: [0, 1], speed: 0.2, amp: 0.05, baseAlpha: 0.75 };
  if (name.includes("Cascade_Basin") || name.includes("Weir_Film")) return { flow: [-1, 0], speed: 0.55, amp: 0.08, baseAlpha: 0.72 };
  if (name.includes("MirrorPool")) return { flow: [-1, 0], speed: 0.01, amp: 0.012, baseAlpha: 0.8 };
  return { flow: [-1, 0], speed: 0.098, amp: 0.05, baseAlpha: 0.6, band: true }; // main pool
}

export function createWater(app: App): SceneModule {
  const data = app.data;
  const root = app.roots.water;
  const shared = makeShared();
  const mats: THREE.ShaderMaterial[] = [];

  const addPoly = (name: string, poly: [number, number][], z: number, opts: WaterBodyOpts) => {
    const pts = poly.map(([x, y]) => new THREE.Vector2(x, y));
    const faces = THREE.ShapeUtils.triangulateShape(pts, []);
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(pts.flatMap((p) => [p.x, p.y, z]), 3));
    g.setIndex(faces.flat());
    const m = makeWaterMaterial(shared, opts);
    mats.push(m);
    const mesh = new THREE.Mesh(g, m);
    mesh.name = name;
    mesh.renderOrder = 2;
    mesh.frustumCulled = false;
    root.add(mesh);
  };

  // Use the cut boundaries supplied by the model, including the recessed liner.
  for (const b of data.water.bodies) addPoly(b.name, b.poly, b.z_top, bodyOpts(b.name));
  // 环境噪声 → 泵档 → 流速系数：保存每个水面的基础流速，系数变化时整体缩放
  const baseSpeeds = mats.map((mm) => Number(mm.uniforms.uSpeed.value));
  app.api.setFlowFactor = (k: number) => {
    mats.forEach((mm, i) => (mm.uniforms.uSpeed.value = baseSpeeds[i] * k));
  };

  const cascade = createCascade(app, shared);
  const cups = createCups(app, shared);

  // light slots for water glints: the 3 cascade lights
  shared.uLightPos.value.forEach((p, i) => {
    if (i < cascade.lights.length) p.copy(cascade.lights[i].position);
  });

  let sunFrame = 0;
  let sunLight: THREE.DirectionalLight | null = null;
  const tmpC = new THREE.Vector3();
  const sunDayCol = V(1, 0.95, 0.85);
  const moonCol = V(0.12, 0.17, 0.3);

  return {
    update(f) {
      const n = f.night;
      shared.uTime.value = f.realTime;
      shared.uNight.value = n;
      shared.uXray.value = f.xray;
      const size = app.renderer.getSize(new THREE.Vector2());
      shared.uPxScale.value = size.y / (2 * Math.tan(THREE.MathUtils.degToRad(f.camera.fov) / 2));
      pick(SKY.top, n, shared.uSkyTop.value);
      pick(SKY.hor, n, shared.uSkyHor.value);
      for (const m of mats) pick(SKY.body, n, m.uniforms.uBody.value as THREE.Vector3);
      shared.uSunCol.value.lerpVectors(sunDayCol, moonCol, Math.min(1, n * 1.4));
      if (sunFrame++ % 60 === 0) {
        sunLight = null;
        app.scene.traverse((o) => {
          if (!sunLight && (o as THREE.DirectionalLight).isDirectionalLight) sunLight = o as THREE.DirectionalLight;
        });
        if (sunLight) {
          const l = sunLight as THREE.DirectionalLight;
          tmpC.copy(l.position).sub(l.target.position);
          if (tmpC.z > 0.05) shared.uSunDir.value.copy(tmpC.normalize());
        }
      }
      for (let i = 0; i < cascade.lights.length; i++) {
        const c = cascade.lights[i].color;
        shared.uLightCol.value[i].set(c.r, c.g, c.b).multiplyScalar(n * 0.9);
      }
      cascade.update(f);
      cups.update(f);
    },
    setTimeOfDay(mode: TimeOfDay) {
      void mode; // blending is driven by f.night
    },
    setXray(on: boolean) {
      void on; // blending is driven by f.xray
    },
  };
}
