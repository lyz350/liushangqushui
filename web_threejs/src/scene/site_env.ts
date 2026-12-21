// Environment: sky dome, fog, surrounding ground + CAUP C massing, IBL, and the day/dusk/night lighting rig.
import * as THREE from "three";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import type { App, FrameContext } from "../app";

const SITE_X = 33.6;
const SITE_Y = 12.7;
const CENTER = new THREE.Vector3(SITE_X / 2, SITE_Y / 2, -0.5);

// ---- keyframe helpers: n = 0 day, 0.5 dusk, 1 night -----------------------------------
const clamp01 = (x: number) => Math.min(1, Math.max(0, x));
function kf(n: number, a: number, b: number, c: number): number {
  return n < 0.5 ? a + (b - a) * (n * 2) : b + (c - b) * ((n - 0.5) * 2);
}
function kfc(out: THREE.Color, n: number, a: THREE.Color, b: THREE.Color, c: THREE.Color): THREE.Color {
  return n < 0.5 ? out.lerpColors(a, b, n * 2) : out.lerpColors(b, c, (n - 0.5) * 2);
}
const C = (hex: number) => new THREE.Color(hex);
/** unit vector pointing from the site towards the light: compass azimuth (0 = north, 90 = east) + altitude, degrees */
function dirFromAzAlt(out: THREE.Vector3, azDeg: number, altDeg: number): THREE.Vector3 {
  const az = THREE.MathUtils.degToRad(azDeg);
  const alt = THREE.MathUtils.degToRad(altDeg);
  return out.set(Math.sin(az) * Math.cos(alt), Math.cos(az) * Math.cos(alt), Math.sin(alt));
}

// ---- sky -------------------------------------------------------------------------------
function createSky(): { mesh: THREE.Mesh; uniforms: Record<string, THREE.IUniform> } {
  const uniforms: Record<string, THREE.IUniform> = {
    uZenith: { value: new THREE.Color() },
    uHorizon: { value: new THREE.Color() },
    uSunDir: { value: new THREE.Vector3(0, -1, 0.5) },
    uSunColor: { value: new THREE.Color() },
    uSunAmount: { value: 1 },
    uStars: { value: 0 },
  };
  // ShaderMaterial without the clipping chunks: the global section planes never cut the sky.
  const mat = new THREE.ShaderMaterial({
    uniforms,
    side: THREE.BackSide,
    depthWrite: false,
    depthTest: false,
    fog: false,
    vertexShader: /* glsl */ `
      varying vec3 vDir;
      void main(){ vDir = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
    fragmentShader: /* glsl */ `
      uniform vec3 uZenith, uHorizon, uSunDir, uSunColor; uniform float uSunAmount, uStars;
      varying vec3 vDir;
      float h(vec3 p){ p = fract(p * 0.1031); p += dot(p, p.zyx + 31.32); return fract((p.x + p.y) * p.z); }
      void main(){
        vec3 d = normalize(vDir);
        float t = clamp(d.z, 0.0, 1.0);
        vec3 col = mix(uHorizon, uZenith, pow(t, 0.55));
        col = mix(col, uHorizon * 0.9, smoothstep(0.0, -0.25, d.z)); // below horizon
        float s = max(dot(d, normalize(uSunDir)), 0.0);
        col += uSunColor * (pow(s, 6.0) * 0.28 + pow(s, 120.0) * 0.9 + step(0.9996, s) * 4.0) * uSunAmount;
        float star = step(0.9985, h(floor(d * 260.0))) * smoothstep(0.05, 0.4, d.z);
        col += vec3(star) * uStars * 0.8;
        gl_FragColor = vec4(col, 1.0);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
  });
  const mesh = new THREE.Mesh(new THREE.SphereGeometry(300, 32, 16), mat);
  mesh.name = "sky_dome";
  mesh.renderOrder = -1000;
  mesh.frustumCulled = false;
  return { mesh, uniforms };
}

// ---- ground + C building massing --------------------------------------------------------
function windowTexture(): THREE.CanvasTexture {
  const c = document.createElement("canvas");
  c.width = c.height = 128;
  const g = c.getContext("2d")!;
  g.fillStyle = "#c4c8cc";
  g.fillRect(0, 0, 128, 128);
  g.fillStyle = "#5f7482";
  g.fillRect(14, 22, 100, 70);
  g.fillStyle = "#e4e8ea";
  g.fillRect(62, 22, 4, 70); // mullion
  g.fillRect(14, 55, 100, 3);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.anisotropy = 8;
  return t;
}

function buildSurroundings(root: THREE.Group): void {
  const paving = new THREE.MeshStandardMaterial({ color: 0xb4b7ba, roughness: 0.92, metalness: 0 });
  paving.polygonOffset = true;
  paving.polygonOffsetFactor = 2;
  paving.polygonOffsetUnits = 2;
  const R = 260;
  // four rectangles around the site, leaving a hole of exactly SITE_X x SITE_Y (z = 0)
  const rects: [number, number, number, number][] = [
    [-R, 0, -R, R], // west  : x -R..0
    [SITE_X, R, -R, R], // east  : x 33.6..R
    [0, SITE_X, -R, 0], // south
    [0, SITE_X, SITE_Y, R], // north
  ];
  for (const [x0, x1, y0, y1] of rects) {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(x1 - x0, y1 - y0), paving);
    m.position.set((x0 + x1) / 2, (y0 + y1) / 2, -0.02);
    m.receiveShadow = true;
    m.name = "ground_paving";
    root.add(m);
  }
  // CAUP C building massing, north of the curtain wall
  const bx0 = -8, bx1 = 42, by0 = 14.2, by1 = 36, bz1 = 16;
  const body = new THREE.Mesh(
    new THREE.BoxGeometry(bx1 - bx0, by1 - by0, bz1 + 0.5),
    new THREE.MeshStandardMaterial({ color: 0xc9ccd0, roughness: 0.9, metalness: 0 }),
  );
  body.position.set((bx0 + bx1) / 2, (by0 + by1) / 2, (bz1 - 0.5) / 2);
  body.name = "C_building_massing";
  body.receiveShadow = true;
  body.castShadow = false; // sits north of the site; keeps the sun shadow frustum tight
  root.add(body);
  const tex = windowTexture();
  tex.repeat.set((bx1 - bx0) / 3.6, bz1 / 3.3);
  const facade = new THREE.Mesh(
    new THREE.PlaneGeometry(bx1 - bx0, bz1).rotateX(Math.PI / 2), // normal -> -Y (south)
    new THREE.MeshStandardMaterial({ map: tex, roughness: 0.7, metalness: 0.05 }),
  );
  facade.position.set((bx0 + bx1) / 2, by0 - 0.03, bz1 / 2);
  facade.name = "C_building_facade";
  facade.receiveShadow = true;
  root.add(facade);
}

// ---- main ----------------------------------------------------------------------------------
export interface SiteEnv {
  update(f: FrameContext): void;
  /** current night-practical-light factor 0..1 (for emissive fixtures) */
  practical(): number;
}

export function createEnvironment(app: App): SiteEnv {
  const { scene, renderer } = app;

  // surroundings in their own group: always visible, not tied to a HUD layer
  const surroundings = new THREE.Group();
  surroundings.name = "site_surroundings";
  scene.add(surroundings);
  buildSurroundings(surroundings);

  const sky = createSky();
  scene.add(sky.mesh);
  scene.fog = new THREE.Fog(0xbcd6ee, 90, 300);

  const pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
  pmrem.dispose();

  // sun (shadow caster) + moon (fill, no shadow) + hemisphere
  const sun = new THREE.DirectionalLight(0xfff0d8, 3);
  sun.castShadow = true;
  sun.shadow.mapSize.set(4096, 4096);
  const sc = sun.shadow.camera;
  sc.left = -26; sc.right = 26; sc.top = 26; sc.bottom = -26; sc.near = 1; sc.far = 170;
  sun.shadow.bias = -0.0004;
  sun.shadow.normalBias = 0.03;
  sun.target.position.copy(CENTER);
  scene.add(sun, sun.target);
  const moon = new THREE.DirectionalLight(0x8fa6ff, 0);
  moon.target.position.copy(CENTER);
  scene.add(moon, moon.target);
  const hemi = new THREE.HemisphereLight(0xcfe3ff, 0x8c8678, 0.5);
  scene.add(hemi);

  // night practical lights (3000K): all created up-front, only intensities change (no shader recompiles)
  const warm = new THREE.Color().setRGB(1, 0.76, 0.48, THREE.SRGBColorSpace);
  const practicals: { light: THREE.Light; peak: number }[] = [];
  const addSpot = (pos: THREE.Vector3Like, aim: THREE.Vector3Like, peak: number, angle: number, dist: number) => {
    const s = new THREE.SpotLight(warm, 0, dist, angle, 0.8, 2);
    s.position.set(pos.x, pos.y, pos.z);
    s.target.position.set(aim.x, aim.y, aim.z);
    scene.add(s, s.target);
    practicals.push({ light: s, peak });
  };
  // 4 SW pavilions: uplight washing the shell soffits (z 2.6..3.4)
  for (const x of [1.4, 3.3]) for (const y of [1.8, 3.3]) addSpot({ x, y, z: 0.15 }, { x, y, z: 3 }, 22, 0.95, 9);
  // display boards
  for (const b of app.data.boards) {
    const n = new THREE.Vector3(...b.normal);
    const aimZ = (b.quad[0][2] + b.quad[2][2]) / 2;
    const pos = new THREE.Vector3(b.center[0], b.center[1], b.top_z + 1.3).addScaledVector(n, 1.5);
    addSpot(pos, { x: b.center[0], y: b.center[1], z: aimZ }, 40, 0.5, 8);
  }
  // lecterns
  for (const l of app.data.lecterns) {
    const [x0, x1, y0, y1, , z1] = l.bbox;
    const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
    addSpot({ x: cx, y: cy, z: z1 + 2.2 }, { x: cx, y: cy, z: z1 }, 22, 0.55, 6);
  }
  // colonnade soffit downlights under the roof slab
  for (const x of [5.5, 16.8, 28]) {
    const p = new THREE.PointLight(warm, 0, 11, 2);
    p.position.set(x, 11.7, 3.35);
    scene.add(p);
    practicals.push({ light: p, peak: 10 });
  }

  // palettes [day, dusk, night]
  const skyZ = [C(0x3f7fd0), C(0x2c2f6e), C(0x070c26)] as const;
  const skyH = [C(0xbcd6ee), C(0xf2a070), C(0x1d2b55)] as const;
  const sunCol = [C(0xfff0d8), C(0xff9a4d), C(0x000000)] as const;
  const hemiSky = [C(0xcfe3ff), C(0x8c7cb0), C(0x1b2748)] as const;
  const hemiGnd = [C(0x8c8678), C(0x4a3f48), C(0x0d1020)] as const;
  const tmp = new THREE.Color();
  const dir = new THREE.Vector3();
  let prac = 0;

  return {
    practical: () => prac,
    update(f: FrameContext) {
      const n = clamp01(f.night);
      prac = clamp01((n - 0.35) / 0.55);

      // sun: south-south-west and high by day, low in the west at dusk (az 200 -> 265 deg, alt 52 -> 7)
      const az = kf(n, 200, 265, 265);
      const alt = kf(n, 52, 7, 7);
      dirFromAzAlt(dir, az, alt);
      sun.position.copy(CENTER).addScaledVector(dir, 80);
      sun.intensity = kf(n, 3.0, 1.5, 0);
      kfc(sun.color, n, sunCol[0], sunCol[1], sunCol[2]);
      sun.shadow.intensity = 1;

      dirFromAzAlt(dir, 150, 40);
      moon.position.copy(CENTER).addScaledVector(dir, 80);
      moon.intensity = kf(n, 0, 0.05, 0.4);

      hemi.intensity = kf(n, 0.5, 0.3, 0.22);
      kfc(hemi.color, n, hemiSky[0], hemiSky[1], hemiSky[2]);
      kfc(hemi.groundColor, n, hemiGnd[0], hemiGnd[1], hemiGnd[2]);

      for (const p of practicals) p.light.intensity = p.peak * prac;

      scene.environmentIntensity = kf(n, 0.6, 0.3, 0.07);
      renderer.toneMappingExposure = kf(n, 1.0, 0.95, 1.15);

      // sky + fog follow the camera so the dome never clips against far plane
      kfc(sky.uniforms.uZenith.value as THREE.Color, n, skyZ[0], skyZ[1], skyZ[2]);
      kfc(sky.uniforms.uHorizon.value as THREE.Color, n, skyH[0], skyH[1], skyH[2]);
      kfc(sky.uniforms.uSunColor.value as THREE.Color, n, C(0xffe6b0), C(0xff8a3a), C(0x000000));
      dirFromAzAlt(sky.uniforms.uSunDir.value as THREE.Vector3, az, alt);
      sky.uniforms.uSunAmount.value = kf(n, 1, 1, 0);
      sky.uniforms.uStars.value = clamp01((n - 0.6) / 0.4);
      sky.mesh.position.copy(f.camera.position);
      (scene.fog as THREE.Fog).color.copy(tmp.copy(sky.uniforms.uHorizon.value as THREE.Color));
    },
  };
}
