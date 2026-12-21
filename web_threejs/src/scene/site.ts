// Site pipeline: batch meshes + PBR materials, board faces, environment/lighting, X-ray.
import * as THREE from "three";
import type { App, FrameContext, LayerKey, SceneModule } from "../app";
import type { BatchGroup } from "../types";
import { createSiteMaterial } from "./site_materials";
import { createEnvironment } from "./site_env";

const GROUP_ROOT: Record<BatchGroup, LayerKey> = {
  context: "colonnade",
  terrain: "terrain",
  details: "terrain",
  weirs: "water",
  hidden: "hidden",
  rails: "showcases",
  pavilions: "pavilions",
  bamboo: "bamboo",
  bridge: "bridge",
  boards: "boards",
  lecterns: "boards",
  stair: "stair_lift",
  lift: "stair_lift",
  lights: "lighting",
};

/** batch groups that fade to a ghost in X-ray mode */
const XRAY_FADE = new Set<BatchGroup>(["terrain", "details", "context", "pavilions", "stair", "lift", "weirs"]);
const XRAY_OPACITY = 0.15;
const XRAY_HINT = new THREE.Color(0x14d6c8);

interface Entry {
  mesh: THREE.Mesh;
  mat: THREE.MeshStandardMaterial;
  fade: boolean;
  hint: boolean;
  glow?: [number, number];
  // cached original state, restored exactly when X-ray reaches 0
  transparent: boolean;
  opacity: number;
  depthWrite: boolean;
  castShadow: boolean;
  emissive: THREE.Color;
  emissiveIntensity: number;
}

function buildBoardFace(item: App["data"]["boards"][number], maxAniso: number): THREE.Mesh {
  const q = item.quad.map((p) => new THREE.Vector3(...p));
  const n = new THREE.Vector3(...item.normal).normalize();
  q.forEach((p) => p.addScaledVector(n, 0.001)); // 1 mm offset against z-fighting
  const pos = new Float32Array(q.flatMap((p) => [p.x, p.y, p.z]));
  const uv = new Float32Array([0, 0, 1, 0, 1, 1, 0, 1]);
  // winding: front face (counter-clockwise) must look along +normal, otherwise FrontSide would show the back
  const cross = new THREE.Vector3().subVectors(q[1], q[0]).cross(new THREE.Vector3().subVectors(q[2], q[0]));
  const index = cross.dot(n) >= 0 ? [0, 1, 2, 0, 2, 3] : [0, 2, 1, 0, 3, 2];
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  geo.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
  geo.setIndex(index);
  geo.computeVertexNormals();
  const tex = new THREE.TextureLoader().load(item.texture);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = maxAniso;
  const mat = new THREE.MeshStandardMaterial({
    map: tex, roughness: 0.55, metalness: 0, side: THREE.FrontSide,
    emissive: new THREE.Color(0xffffff), emissiveMap: tex, emissiveIntensity: 0.04,
  });
  const mesh = new THREE.Mesh(geo, mat);
  mesh.name = `board_face:${item.key}`;
  mesh.receiveShadow = true;
  return mesh;
}

export function createSite(app: App): SceneModule {
  const entries: Entry[] = [];
  const boardMats: THREE.MeshStandardMaterial[] = [];

  // --- batch meshes -------------------------------------------------------------------------
  for (const b of app.data.batches) {
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(b.tris), 3));
    geo.computeVertexNormals(); // non-indexed -> flat normals
    const { mat, glow, isGlass } = createSiteMaterial(b.material, app.data.materials[b.material], b.color);
    const mesh = new THREE.Mesh(geo, mat);
    mesh.name = `${b.group}:${b.material}`;
    if (isGlass) mesh.renderOrder = 10;
    else {
      mesh.castShadow = true;
      mesh.receiveShadow = true;
    }
    app.roots[GROUP_ROOT[b.group]].add(mesh);
    entries.push({
      mesh, mat, glow,
      fade: XRAY_FADE.has(b.group),
      hint: b.group === "hidden",
      transparent: mat.transparent, opacity: mat.opacity, depthWrite: mat.depthWrite,
      castShadow: mesh.castShadow, emissive: mat.emissive.clone(), emissiveIntensity: mat.emissiveIntensity,
    });
  }

  // --- board faces --------------------------------------------------------------------------
  const aniso = app.renderer.capabilities.getMaxAnisotropy();
  for (const item of app.data.boards) {
    const m = buildBoardFace(item, aniso);
    app.roots.boards.add(m);
    boardMats.push(m.material as THREE.MeshStandardMaterial);
  }

  const env = createEnvironment(app);
  let lastXray = -1;

  return {
    // f.night / f.xray are already smoothed by main; nothing to record in the setters.
    setTimeOfDay() {},
    setXray() {},
    update(f: FrameContext) {
      env.update(f);
      const night = Math.min(1, Math.max(0, f.night));
      const prac = env.practical();

      for (const e of entries) {
        if (e.glow) e.mat.emissiveIntensity = e.glow[0] + (e.glow[1] - e.glow[0]) * night;
      }
      for (const m of boardMats) m.emissiveIntensity = 0.04 + 0.1 * prac;

      if (f.xray === lastXray) return;
      lastXray = f.xray;
      const x = f.xray;
      const on = x > 0.01;
      for (const e of entries) {
        if (e.fade) {
          if (on) {
            const target = Math.min(e.opacity, XRAY_OPACITY);
            e.mat.transparent = true;
            e.mat.depthWrite = false;
            e.mat.opacity = e.opacity + (target - e.opacity) * x;
            e.mesh.castShadow = false; // ghosted ground must not shade what lies beneath
          } else {
            e.mat.transparent = e.transparent;
            e.mat.depthWrite = e.depthWrite;
            e.mat.opacity = e.opacity;
            e.mesh.castShadow = e.castShadow;
          }
        }
        if (e.hint) {
          if (on) {
            e.mat.emissive.copy(e.emissive).lerp(XRAY_HINT, x);
            e.mat.emissiveIntensity = e.emissiveIntensity + 0.6 * x;
          } else {
            e.mat.emissive.copy(e.emissive);
            e.mat.emissiveIntensity = e.emissiveIntensity;
          }
        }
      }
    },
  };
}
