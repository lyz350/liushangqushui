// 19 floating showcases (pipeline C). Pure translation along the loop, one InstancedMesh per material.
import * as THREE from "three";
import type { App, SceneModule } from "../app";
import type { ShowcaseTemplatePart } from "../types";
import { caseS, isVisible, litFactor, samplePoseAtS } from "./track";

const MAX_LIGHTS = 6;
const LED_COLOR = new THREE.Color(1.0, 0.71, 0.42); // ~3000K warm
const XRAY_CYAN = new THREE.Color(0.1, 0.85, 1.0);
const XRAY_AMBER = new THREE.Color(1.0, 0.62, 0.15);

function mergeParts(parts: ShowcaseTemplatePart[]): THREE.BufferGeometry {
  const n = parts.reduce((a, p) => a + p.tris.length, 0);
  const arr = new Float32Array(n);
  let o = 0;
  for (const p of parts) {
    arr.set(p.tris, o);
    o += p.tris.length;
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.BufferAttribute(arr, 3));
  g.computeVertexNormals();
  return g;
}

function materialFor(name: string, rgb: [number, number, number]): THREE.Material {
  const color = new THREE.Color().setRGB(rgb[0] / 255, rgb[1] / 255, rgb[2] / 255, THREE.SRGBColorSpace);
  switch (name) {
    case "UltraClear_Glass":
      return new THREE.MeshPhysicalMaterial({
        color, transparent: true, opacity: 0.22, roughness: 0.04, metalness: 0,
        transmission: 0, clearcoat: 1, depthWrite: false, side: THREE.DoubleSide,
      });
    case "Dark_Anodized_Steel":
      return new THREE.MeshStandardMaterial({ color, roughness: 0.45, metalness: 0.8 });
    case "Brushed_Stainless_316L":
      return new THREE.MeshStandardMaterial({ color, roughness: 0.35, metalness: 0.95 });
    case "Showcase_Model_Massing":
      return new THREE.MeshStandardMaterial({ color, roughness: 0.4, metalness: 0.7 });
    default: // Granite_LightGray
      return new THREE.MeshStandardMaterial({ color, roughness: 0.7, metalness: 0.05 });
  }
}

export function createShowcases(app: App): SceneModule {
  const sd = app.data.showcases;
  const N = sd.count;
  const root = app.roots.showcases;

  // Local geometry for each grade includes the original arms and plinths.
  // A global scale would change arm length and the common frame thickness.
  const xMat = new THREE.MeshBasicMaterial({
    color: 0xffffff, transparent: true, opacity: 0, blending: THREE.AdditiveBlending,
    depthTest: false, depthWrite: false,
  });
  const ledMat = new THREE.MeshBasicMaterial({ color: 0xffffff, toneMapped: false });
  const groups = (["S", "M", "L"] as const).map((grade) => {
    const [w, d, h] = sd.sizes[grade];
    const indices = sd.grades.flatMap((g, i) => g === grade ? [i] : []);
    const instanced: THREE.InstancedMesh[] = [];
    const makeInstanced = (geo: THREE.BufferGeometry, mat: THREE.Material, name: string) => {
      const m = new THREE.InstancedMesh(geo, mat, indices.length);
      m.name = "showcase_" + grade + "_" + name;
      m.frustumCulled = false;
      m.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
      root.add(m);
      instanced.push(m);
      return m;
    };
    const byMat = new Map<string, ShowcaseTemplatePart[]>();
    for (const p of sd.templates[grade]) {
      const parts = byMat.get(p.material) ?? [];
      parts.push(p);
      byMat.set(p.material, parts);
    }
    for (const [mat, parts] of byMat) {
      const m = makeInstanced(mergeParts(parts), materialFor(mat, parts[0].color), mat);
      if (mat === "UltraClear_Glass") m.renderOrder = 5;
      else m.castShadow = true;
    }
    const ledGeo = new THREE.BoxGeometry(w - 0.1, 0.02, 0.01);
    ledGeo.translate(0, -0.14, h / 2 - 0.031);
    const led = makeInstanced(ledGeo, ledMat, "LED_strip");
    const xray = makeInstanced(new THREE.BoxGeometry(w + 0.06, d + 0.06, h + 0.06), xMat, "xray_overlay");
    xray.renderOrder = 999;
    xray.visible = false;
    return { indices, instanced, led, xray };
  });

  // ---- subtle closed track polyline ----------------------------------------------------
  const pts = sd.track_polyline.map((p) => new THREE.Vector3(p[0], p[1], p[2]));
  const line = new THREE.Line(
    new THREE.BufferGeometry().setFromPoints(pts),
    new THREE.LineBasicMaterial({ color: 0x9fb4c4, transparent: true, opacity: 0.35 }),
  );
  line.name = "showcase_track_polyline";
  root.add(line);

  // ---- warm point-light pool -----------------------------------------------------------
  const lights: THREE.PointLight[] = [];
  for (let i = 0; i < MAX_LIGHTS; i++) {
    const l = new THREE.PointLight(0xffb46b, 0, 2.5, 2);
    l.name = `showcase_light_${i}`;
    root.add(l);
    lights.push(l);
  }

  // ---- state ---------------------------------------------------------------------------
  const m4 = new THREE.Matrix4();
  const col = new THREE.Color();
  const cx = new Float64Array(N);
  const cy = new Float64Array(N);
  const cz = new Float64Array(N);
  const lit = new Float64Array(N);
  const order: number[] = Array.from({ length: N }, (_, i) => i);
  const cam = new THREE.Vector3();

  // 展柜自己的时间轴：有人靠近时放慢到 35%，不影响流觞与水面
  const PRESENCE_SLOW = 0.35;
  let caseT = app.state.simTime;
  let prevSim = app.state.simTime;

  app.api.showcasePose = (i, out) => {
    const s = caseS(sd, i, caseT);
    const p = samplePoseAtS(sd, s);
    out.set(p.x, p.y, p.z);
    return { phase: p.phase, visible: isVisible(sd, p.z, i), s };
  };

  return {
    update(f) {
      const dSim = f.simTime - prevSim;
      prevSim = f.simTime;
      if (dSim >= 0 && Math.abs(dSim - f.simDt) < 1e-3) {
        caseT += f.simDt * (f.state.presence ? PRESENCE_SLOW : 1);
      } else {
        caseT = f.simTime;   // 拖动时间轴 / 回绕：直接对齐
      }
      let visible = 0;
      let litCount = 0;
      const night = f.night;
      const xr = f.xray;
      const ledBase = 0.5 + 3.5 * night; // day subtle, night strong (HDR, toneMapped off => clipped by display)
      for (const { indices, instanced, led, xray } of groups) {
        for (let j = 0; j < indices.length; j++) {
          const i = indices[j];
          const s = caseS(sd, i, caseT);
          const p = samplePoseAtS(sd, s);
          cx[i] = p.x; cy[i] = p.y; cz[i] = p.z;
          const vis = isVisible(sd, p.z, i);
          if (vis) visible++;
          const l = litFactor(sd, s, i);
          lit[i] = l;
          if (l > 0.5) litCount++;
          m4.makeTranslation(p.x, p.y, p.z);
          for (const m of instanced) m.setMatrixAt(j, m4);
          led.setColorAt(j, col.copy(LED_COLOR).multiplyScalar(l * ledBase));
          const shade = p.phase === "submerged_return" ? XRAY_CYAN : XRAY_AMBER;
          xray.setColorAt(j, col.copy(shade).multiplyScalar(vis ? 0 : 0.5));
        }
        for (const m of instanced) m.instanceMatrix.needsUpdate = true;
        led.instanceColor!.needsUpdate = true;
        xray.instanceColor!.needsUpdate = true;
        xray.visible = xr > 0.001;
      }
      xMat.opacity = xr;

      // nearest lit cases to the camera get the real lights
      f.camera.getWorldPosition(cam);
      const d2 = (i: number) => (cx[i] - cam.x) ** 2 + (cy[i] - cam.y) ** 2 + (cz[i] - cam.z) ** 2;
      order.sort((a, b) => {
        const la = lit[a] > 0.05 ? 0 : 1;
        const lb = lit[b] > 0.05 ? 0 : 1;
        return la - lb || d2(a) - d2(b);
      });
      for (let j = 0; j < MAX_LIGHTS; j++) {
        const i = order[j];
        const l = lights[j];
        const on = lit[i] > 0.05 ? lit[i] * night : 0;
        l.intensity = on * 3.0;
        l.position.set(cx[i], cy[i] - 0.05, cz[i] + sd.sizes[sd.grades[i]][2] / 2 - 0.07);
      }

      app.telemetry.visibleShowcases = visible;
      app.telemetry.submergedShowcases = N - visible;
      app.telemetry.litShowcases = litCount;
    },
  };
}
