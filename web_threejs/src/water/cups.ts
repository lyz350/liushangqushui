// 流觞: floating celadon cups along data.water.cup_path, hidden-return stage, X-ray pipe particles.
import * as THREE from "three";
import type { App, FrameContext } from "../app";
import { makePipeMaterial, type WaterShared } from "./waterShader";

const N_CUPS = 14;
const N_PIPE = 150;

interface Seg {
  a: THREE.Vector3;
  b: THREE.Vector3;
  len: number;
  v: number;
  fall: boolean;
  hidden: boolean;
}
interface CupState {
  seg: number;
  d: number;
  phase: number;
  group: THREE.Group;
  tilt: THREE.Group;
  glow: THREE.Sprite;
}

function glowTexture(): THREE.Texture {
  const c = document.createElement("canvas");
  c.width = c.height = 64;
  const g = c.getContext("2d")!;
  const grd = g.createRadialGradient(32, 32, 0, 32, 32, 32);
  grd.addColorStop(0, "rgba(255,255,255,1)");
  grd.addColorStop(0.35, "rgba(255,255,255,0.35)");
  grd.addColorStop(1, "rgba(255,255,255,0)");
  g.fillStyle = grd;
  g.fillRect(0, 0, 64, 64);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

function cupGeometry(): THREE.BufferGeometry {
  const prof = [
    [0.0, 0.0], [0.018, 0.0], [0.02, 0.004], [0.034, 0.012], [0.043, 0.026], [0.045, 0.038],
    [0.0435, 0.0385], [0.041, 0.026], [0.031, 0.0145], [0.0, 0.009],
  ].map(([r, y]) => new THREE.Vector2(r, y));
  const g = new THREE.LatheGeometry(prof, 28);
  g.rotateX(Math.PI / 2); // lathe axis Y -> world Z (up)
  return g;
}

export interface Cups {
  update(f: FrameContext): void;
}

export function createCups(app: App, shared: WaterShared): Cups {
  const w = app.data.water;
  const root = app.roots.cups;
  const v3 = (p: number[]) => new THREE.Vector3(p[0], p[1], p[2]);
  const vPipe = app.data.hydraulics.v_pipe_mps ?? 1.222;

  // ---- path segments: visible cup_path, then hidden return (P5 -> pump -> riser -> P1) back to the start
  const segs: Seg[] = [];
  const cp = w.cup_path;
  for (let i = 0; i + 1 < cp.length; i++) {
    const a = v3(cp[i].p);
    const b = v3(cp[i + 1].p);
    segs.push({ a, b, len: a.distanceTo(b), v: cp[i].v_mps, fall: cp[i].tag.endsWith("_lip"), hidden: false });
  }
  const hpts = [v3(cp[cp.length - 1].p), ...w.hidden_return.map(v3), v3(cp[0].p)];
  const hidden: THREE.Vector3[] = [];
  for (let i = 0; i + 1 < hpts.length; i++) {
    const len = hpts[i].distanceTo(hpts[i + 1]);
    if (len < 1e-6) continue;
    segs.push({ a: hpts[i], b: hpts[i + 1], len, v: vPipe, fall: false, hidden: true });
  }
  const hSegs = segs.filter((s) => s.hidden);
  const hLen = hSegs.reduce((s, x) => s + x.len, 0);
  void hidden;
  const loopTime = segs.reduce((s, x) => s + x.len / x.v, 0);

  // ---- cups
  const geo = cupGeometry();
  const cupMat = new THREE.MeshPhysicalMaterial({
    color: 0xa7cdbd,
    roughness: 0.28,
    metalness: 0,
    clearcoat: 1,
    clearcoatRoughness: 0.12,
    side: THREE.DoubleSide,
    emissive: new THREE.Color(0xffb35a),
    emissiveIntensity: 0,
  });
  const tex = glowTexture();
  const cups: CupState[] = [];
  const place = (c: CupState, t: number) => {
    let i = 0;
    while (t > segs[i].len / segs[i].v) {
      t -= segs[i].len / segs[i].v;
      i = (i + 1) % segs.length;
    }
    c.seg = i;
    c.d = t * segs[i].v;
  };
  for (let i = 0; i < N_CUPS; i++) {
    const group = new THREE.Group();
    const tilt = new THREE.Group();
    const mesh = new THREE.Mesh(geo, cupMat);
    mesh.castShadow = true;
    tilt.add(mesh);
    group.add(tilt);
    group.name = `LiushangCup_${i + 1}`;
    const glow = new THREE.Sprite(
      new THREE.SpriteMaterial({
        map: tex,
        color: 0xffb060,
        transparent: true,
        opacity: 0.2,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      }),
    );
    glow.renderOrder = 5;
    root.add(group, glow);
    const c: CupState = { seg: 0, d: 0, phase: i * 1.7, group, tilt, glow };
    place(c, ((i + 0.5) / N_CUPS) * loopTime);
    cups.push(c);
  }

  // ---- X-ray pipe particles
  const pipeGeo = new THREE.BufferGeometry();
  const pipePos = new Float32Array(N_PIPE * 3);
  const pipeSize = new Float32Array(N_PIPE);
  for (let i = 0; i < N_PIPE; i++) pipeSize[i] = 0.6 + 0.8 * ((i * 0.618) % 1);
  pipeGeo.setAttribute("position", new THREE.BufferAttribute(pipePos, 3));
  pipeGeo.setAttribute("aSize", new THREE.BufferAttribute(pipeSize, 1));
  const pipeMat = makePipeMaterial(shared);
  const pipe = new THREE.Points(pipeGeo, pipeMat);
  pipe.frustumCulled = false;
  pipe.renderOrder = 10;
  pipe.visible = false;
  pipe.name = "HiddenReturnParticles";
  root.add(pipe);
  let pipePhase = 0;
  const tmp = new THREE.Vector3();
  const atHidden = (dist: number, out: THREE.Vector3) => {
    let d = dist;
    for (const s of hSegs) {
      if (d <= s.len) return out.lerpVectors(s.a, s.b, d / s.len);
      d -= s.len;
    }
    return out.copy(hSegs[hSegs.length - 1].b);
  };

  const p = new THREE.Vector3();
  const WATER_Z_FLOAT = -0.012;
  return {
    update(f) {
      // advance cups by simulated time
      let active = 0;
      const xr = f.xray;
      for (const c of cups) {
        let dt = f.simDt;
        for (let guard = 0; dt > 0 && guard < 200; guard++) {
          const s = segs[c.seg];
          const need = (s.len - c.d) / s.v;
          if (dt >= need) {
            dt -= need;
            c.seg = (c.seg + 1) % segs.length;
            c.d = 0;
          } else {
            c.d += dt * s.v;
            dt = 0;
          }
        }
        const s = segs[c.seg];
        const u = Math.min(c.d / s.len, 1);
        p.lerpVectors(s.a, s.b, u);
        if (s.fall) p.z = s.a.z + (s.b.z - s.a.z) * u * u; // gravity-like easing over the weir
        const rt = f.realTime;
        if (s.hidden) {
          c.group.visible = false;
          const m = c.glow.material as THREE.SpriteMaterial;
          c.glow.visible = xr > 0.01;
          c.glow.position.copy(p);
          c.glow.scale.setScalar(0.28);
          m.color.setRGB(0.3, 1, 1);
          m.opacity = 0.85 * xr;
          m.depthTest = false;
        } else {
          active++;
          const bob = 0.004 * Math.sin(rt * 1.7 + c.phase) * (s.fall ? 0 : 1);
          c.group.visible = true;
          c.group.position.set(p.x, p.y, p.z + WATER_Z_FLOAT + 0.004 + bob);
          c.group.rotation.z = rt * 0.25 + c.phase;
          c.tilt.rotation.x = 0.05 * Math.sin(rt * 1.3 + c.phase) + (s.fall ? 0.5 * u : 0);
          c.tilt.rotation.y = 0.05 * Math.cos(rt * 1.1 + c.phase * 1.3);
          const m = c.glow.material as THREE.SpriteMaterial;
          c.glow.visible = f.night > 0.02;
          c.glow.position.set(p.x, p.y, p.z + 0.03);
          c.glow.scale.setScalar(0.34);
          m.color.setRGB(1, 0.69, 0.38);
          m.opacity = 0.7 * f.night;
          m.depthTest = true;
        }
      }
      cupMat.emissiveIntensity = 0.35 * f.night;
      app.telemetry.cupsActive = active;

      // hidden-return glow particles (only in X-ray); clamp multiplier so it still reads at 40x
      pipe.visible = xr > 0.01;
      if (pipe.visible) {
        const mult = f.state.playing && f.state.speed > 0 ? Math.min(Math.max(f.state.speed, 1), 4) : 0.25;
        pipePhase = (pipePhase + (f.realDt * vPipe * mult) / hLen) % 1;
        for (let i = 0; i < N_PIPE; i++) {
          const q = (i / N_PIPE + pipePhase) % 1;
          atHidden(q * hLen, tmp);
          pipePos[i * 3] = tmp.x;
          pipePos[i * 3 + 1] = tmp.y;
          pipePos[i * 3 + 2] = tmp.z;
        }
        pipeGeo.attributes.position.needsUpdate = true;
        pipeMat.uniforms.uOpacity.value = 0.9 * xr;
      }
    },
  };
}
