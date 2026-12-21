// Cascade: curved nappe sheets, foot splash + ripple rings, night cascade lights.
import * as THREE from "three";
import type { App, FrameContext } from "../app";
import {
  makeNappeMaterial,
  makeRingMaterial,
  makeSplashMaterial,
  type WaterShared,
} from "./waterShader";

const SPLASH_PER_WEIR = 70;

/** Thin projectile-shaped sheet: x(u) = x0 - R u, z(u) = z0 - H u^2, thickness from model, tapering with fall. */
function buildNappe(x0: number, z0: number, zEnd: number, cy: number, width: number, thickness: number, reach: number): THREE.BufferGeometry {
  const NU = 28;
  const NV = 14;
  const H = z0 - zEnd;
  const pos: number[] = [];
  const uv: number[] = [];
  const idx: number[] = [];
  for (let s = 0; s < 2; s++) {
    const side = s === 0 ? 1 : -1;
    for (let i = 0; i <= NU; i++) {
      const u = i / NU;
      const cx = x0 - reach * u;
      const cz = z0 - H * u * u;
      let tx = -reach;
      let tz = -2 * H * u;
      const tl = Math.hypot(tx, tz);
      tx /= tl;
      tz /= tl;
      const nx = tz; // outer (up/west) face normal
      const nz = -tx;
      const th = (thickness * (1 - 0.7 * u)) * 0.5 * side;
      for (let j = 0; j <= NV; j++) {
        const v = j / NV;
        pos.push(cx + nx * th, cy + (v - 0.5) * width * (1 - 0.06 * u), cz + nz * th);
        uv.push(v, u);
      }
    }
  }
  const per = (NU + 1) * (NV + 1);
  for (let s = 0; s < 2; s++) {
    for (let i = 0; i < NU; i++) {
      for (let j = 0; j < NV; j++) {
        const a = s * per + i * (NV + 1) + j;
        const b = a + 1;
        const c = a + NV + 1;
        const d = c + 1;
        idx.push(a, c, b, b, c, d);
      }
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx);
  g.computeVertexNormals();
  return g;
}

export interface Cascade {
  update(f: FrameContext): void;
  /** world positions/colours of the cascade lights for water glints */
  lights: THREE.PointLight[];
}

export function createCascade(app: App, shared: WaterShared): Cascade {
  const w = app.data.water;
  const root = app.roots.water;
  const cy = 8.55;
  const cool = new THREE.Color(0xcfe2ff);
  const warm = new THREE.Color(0xffc27a);
  const zEnds = [w.weir_z[1], w.weir_z[2], app.data.levels.pool_water];

  const lights: THREE.PointLight[] = [];
  const bases: number[] = [];
  const seeds: number[] = [];
  let k = 1;
  const rnd = () => {
    // deterministic LCG so the splash looks the same every load
    k = (k * 1664525 + 1013904223) >>> 0;
    return k / 4294967296;
  };

  w.weir_x.forEach((_wx, i) => {
    const [footX, lipX, , , , lipZ, thickness] = w.nappes[i].args;
    const reach = lipX - footX;
    const zEnd = zEnds[i];
    const glowCol = i === 1 ? warm : cool;

    const mesh = new THREE.Mesh(
      buildNappe(lipX, lipZ - thickness / 2, zEnd, cy, w.weir_width_m, thickness, reach),
      makeNappeMaterial(shared, glowCol),
    );
    mesh.name = `Nappe_${i + 1}`;
    mesh.renderOrder = 3;
    mesh.frustumCulled = false;
    root.add(mesh);

    const ring = new THREE.Mesh(new THREE.PlaneGeometry(1.4, 2.8), makeRingMaterial(shared, lipX - 0.02, i / 3));
    ring.position.set(footX, cy, zEnd + 0.006);
    ring.renderOrder = 2;
    ring.name = `NappeRipples_${i + 1}`;
    root.add(ring);

    for (let n = 0; n < SPLASH_PER_WEIR; n++) {
      bases.push(footX, cy, zEnd);
      seeds.push(rnd(), rnd(), rnd(), rnd());
    }

    const light = new THREE.PointLight(glowCol, 0, 4.5, 2);
    light.position.set(lipX - 0.08, cy, lipZ - 0.11);
    light.name = `CascadeLight_${i + 1}`;
    root.add(light);
    lights.push(light);
  });

  const sg = new THREE.BufferGeometry();
  sg.setAttribute("position", new THREE.Float32BufferAttribute(new Float32Array(bases.length), 3));
  sg.setAttribute("aBase", new THREE.Float32BufferAttribute(bases, 3));
  sg.setAttribute("aSeed", new THREE.Float32BufferAttribute(seeds, 4));
  const splash = new THREE.Points(sg, makeSplashMaterial(shared));
  splash.frustumCulled = false;
  splash.renderOrder = 4;
  splash.name = "NappeSplash";
  root.add(splash);

  return {
    lights,
    update(f) {
      for (const l of lights) l.intensity = f.night * 2.2;
    },
  };
}

