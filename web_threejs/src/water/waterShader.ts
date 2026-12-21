// GLSL + material factories for pipeline B (water surfaces, nappes, splash, ripples, pipe particles).
// World frame is Z-up, metres.  All materials support section clipping (clipping: true) and fog.
import * as THREE from "three";

export interface WaterShared {
  uTime: { value: number };
  uNight: { value: number };
  uXray: { value: number };
  uSunDir: { value: THREE.Vector3 };
  uSunCol: { value: THREE.Vector3 };
  uSkyTop: { value: THREE.Vector3 };
  uSkyHor: { value: THREE.Vector3 };
  uLightPos: { value: THREE.Vector3[] };
  uLightCol: { value: THREE.Vector3[] };
  uPxScale: { value: number };
}

export const MAX_LIGHTS = 8;

export function makeShared(): WaterShared {
  return {
    uTime: { value: 0 },
    uNight: { value: 0 },
    uXray: { value: 0 },
    uSunDir: { value: new THREE.Vector3(0.4, -0.5, 0.77).normalize() },
    uSunCol: { value: new THREE.Vector3(1, 0.95, 0.85) },
    uSkyTop: { value: new THREE.Vector3(0.2, 0.4, 0.8) },
    uSkyHor: { value: new THREE.Vector3(0.7, 0.8, 0.9) },
    uLightPos: { value: Array.from({ length: MAX_LIGHTS }, () => new THREE.Vector3()) },
    uLightCol: { value: Array.from({ length: MAX_LIGHTS }, () => new THREE.Vector3()) },
    uPxScale: { value: 600 },
  };
}

function mat(
  shared: WaterShared,
  own: Record<string, THREE.IUniform>,
  vertexShader: string,
  fragmentShader: string,
  extra: THREE.ShaderMaterialParameters = {},
): THREE.ShaderMaterial {
  const uniforms = THREE.UniformsUtils.clone(THREE.UniformsLib.fog) as Record<string, THREE.IUniform>;
  Object.assign(uniforms, shared, own);
  return new THREE.ShaderMaterial({
    uniforms,
    vertexShader,
    fragmentShader,
    clipping: true,
    fog: true,
    transparent: true,
    depthWrite: false,
    ...extra,
  });
}

const NOISE = /* glsl */ `
float hash21(vec2 p){ p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float vnoise(vec2 p){
  vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash21(i), hash21(i + vec2(1.0, 0.0)), f.x),
             mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), f.x), f.y);
}
`;

// ---------------------------------------------------------------- water surface
const WATER_VS = /* glsl */ `
varying vec3 vWorld;
#include <common>
#include <fog_pars_vertex>
#include <clipping_planes_pars_vertex>
void main(){
  vec4 wp = modelMatrix * vec4(position, 1.0);
  vWorld = wp.xyz;
  vec4 mvPosition = viewMatrix * wp;
  gl_Position = projectionMatrix * mvPosition;
  #include <clipping_planes_vertex>
  #include <fog_vertex>
}
`;

const WATER_FS = /* glsl */ `
varying vec3 vWorld;
uniform float uTime, uNight, uXray, uSpeed, uAmp, uBaseAlpha, uBand;
uniform vec2 uFlow;
uniform vec3 uSunDir, uSunCol, uSkyTop, uSkyHor, uBody;
uniform vec3 uLightPos[${MAX_LIGHTS}];
uniform vec3 uLightCol[${MAX_LIGHTS}];
#include <common>
#include <fog_pars_fragment>
#include <clipping_planes_pars_fragment>
${NOISE}
float hfield(vec2 p){ return vnoise(p) * 0.65 + vnoise(p * 2.13 + 7.3) * 0.35; }
vec2 hgrad(vec2 p){
  float e = 0.06; float h0 = hfield(p);
  return vec2(hfield(p + vec2(e, 0.0)) - h0, hfield(p + vec2(0.0, e)) - h0) / e;
}
// flow-map layer: two phase-offset copies of the same advected pattern, cross-faded by a triangle weight
vec2 flowLayer(vec2 xy, float scale, vec2 dir, float sp){
  const float T = 3.0;
  vec2 g = vec2(0.0);
  for (int k = 0; k < 2; k++){
    float off = 0.5 * float(k);
    float ph = fract(uTime / T + off);
    float w = 1.0 - abs(2.0 * ph - 1.0);
    vec2 q = (xy - dir * sp * ph * T) * scale + off * 17.0;
    g += hgrad(q) * w;
  }
  return g * scale;
}
void main(){
  #include <clipping_planes_fragment>
  vec2 d1 = normalize(uFlow);
  vec2 d2 = vec2(d1.x * 0.9 - d1.y * 0.3, d1.y * 0.9 + d1.x * 0.3);
  vec2 g = flowLayer(vWorld.xy, 2.2, d1, uSpeed) + 0.6 * flowLayer(vWorld.xy + 3.7, 5.3, d2, uSpeed * 1.15);
  vec3 n = normalize(vec3(-g.x * uAmp, -g.y * uAmp, 1.0));
  vec3 V = normalize(cameraPosition - vWorld);
  float cosT = clamp(dot(n, V), 0.0, 1.0);
  float F = clamp(0.03 + 0.97 * pow(1.0 - cosT, 5.0), 0.0, 1.0);
  vec3 r = reflect(-V, n);
  vec3 sky = mix(uSkyHor, uSkyTop, pow(clamp(r.z, 0.0, 1.0), 0.6));
  vec3 col = mix(uBody, sky, F);
  float spec = pow(max(dot(r, normalize(uSunDir)), 0.0), 420.0);
  vec3 add = uSunCol * spec * 2.2;
  float glow = spec;
  for (int i = 0; i < ${MAX_LIGHTS}; i++){
    vec3 Lv = uLightPos[i] - vWorld;
    float dist = length(Lv);
    float s = pow(max(dot(r, Lv / max(dist, 0.01)), 0.0), 60.0) * 1.6 / (1.0 + 0.6 * dist * dist);
    add += uLightCol[i] * s;
    glow = max(glow, s * length(uLightCol[i]) * 0.6);
  }
  if (uBand > 0.5){
    float bm = smoothstep(1.4, 2.4, vWorld.x) * (1.0 - smoothstep(22.2, 23.2, vWorld.x));
    float by = exp(-pow((vWorld.y - 8.65 - n.y * 0.6) / 0.34, 2.0));
    float rip = 0.8 + 0.4 * vnoise(vWorld.xy * vec2(0.9, 2.5) + uTime * 0.15);
    float b = by * bm * rip * uNight;
    add += vec3(1.0, 0.62, 0.28) * b * 0.45;
    glow = max(glow, b * 0.7);
  }
  col += add;
  float alpha = uBaseAlpha + (1.0 - uBaseAlpha) * F * 0.85;
  alpha = max(alpha, clamp(glow, 0.0, 1.0));
  alpha = mix(alpha, 0.25, uXray);
  gl_FragColor = vec4(col, alpha);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
  #include <fog_fragment>
}
`;

export interface WaterBodyOpts {
  flow: [number, number];
  speed: number;
  amp: number;
  baseAlpha: number;
  band?: boolean;
}

export function makeWaterMaterial(shared: WaterShared, o: WaterBodyOpts): THREE.ShaderMaterial {
  return mat(
    shared,
    {
      uFlow: { value: new THREE.Vector2(o.flow[0], o.flow[1]) },
      uSpeed: { value: o.speed },
      uAmp: { value: o.amp },
      uBaseAlpha: { value: o.baseAlpha },
      uBand: { value: o.band ? 1 : 0 },
      uBody: { value: new THREE.Vector3(0.05, 0.2, 0.24) },
    },
    WATER_VS,
    WATER_FS,
    { side: THREE.DoubleSide },
  );
}

// ---------------------------------------------------------------- nappe sheet
const NAPPE_VS = /* glsl */ `
varying vec2 vUv;
varying vec3 vWorld;
varying vec3 vNrm;
#include <common>
#include <fog_pars_vertex>
#include <clipping_planes_pars_vertex>
void main(){
  vUv = uv;
  vec4 wp = modelMatrix * vec4(position, 1.0);
  vWorld = wp.xyz;
  vNrm = mat3(modelMatrix) * normal;
  vec4 mvPosition = viewMatrix * wp;
  gl_Position = projectionMatrix * mvPosition;
  #include <clipping_planes_vertex>
  #include <fog_vertex>
}
`;

const NAPPE_FS = /* glsl */ `
varying vec2 vUv;
varying vec3 vWorld;
varying vec3 vNrm;
uniform float uTime, uNight, uXray;
uniform vec3 uGlow, uSkyHor;
#include <common>
#include <fog_pars_fragment>
#include <clipping_planes_pars_fragment>
${NOISE}
void main(){
  #include <clipping_planes_fragment>
  float v = vUv.x, u = vUv.y;
  float l1 = vnoise(vec2(v * 46.0, u * 1.6 - uTime * 3.2));
  float l2 = vnoise(vec2(v * 90.0 + 3.0, u * 2.5 - uTime * 5.0));
  float streak = l1 * 0.6 + l2 * 0.4;
  float foamTop = (1.0 - smoothstep(0.0, 0.16, u)) * (0.6 + 0.4 * vnoise(vec2(v * 60.0, uTime * 4.0)));
  float foamBot = smoothstep(0.80, 1.0, u) * (0.55 + 0.45 * vnoise(vec2(v * 50.0 + 5.0, uTime * 6.0)));
  float foam = clamp(foamTop + foamBot, 0.0, 1.0);
  float edge = smoothstep(0.0, 0.05, v) * smoothstep(1.0, 0.95, v);
  vec3 V = normalize(cameraPosition - vWorld);
  float facing = abs(dot(normalize(vNrm), V));
  vec3 col = mix(vec3(0.50, 0.72, 0.86), vec3(0.96, 0.98, 1.0), streak * 0.6);
  col = mix(col, uSkyHor, (1.0 - facing) * 0.3);
  col = mix(col, vec3(1.0), foam * 0.8);
  col += uGlow * uNight * (0.35 + 0.65 * streak);
  float alpha = (0.45 + 0.35 * streak + foam * 0.4 + (1.0 - facing) * 0.2 + uNight * 0.12) * edge;
  alpha = mix(alpha, alpha * 0.45, uXray);
  gl_FragColor = vec4(col, clamp(alpha, 0.0, 1.0));
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
  #include <fog_fragment>
}
`;

export function makeNappeMaterial(shared: WaterShared, glow: THREE.Color): THREE.ShaderMaterial {
  return mat(
    shared,
    { uGlow: { value: new THREE.Vector3(glow.r, glow.g, glow.b).multiplyScalar(0.9) } },
    NAPPE_VS,
    NAPPE_FS,
    { side: THREE.DoubleSide },
  );
}

// ---------------------------------------------------------------- ripple rings at the nappe foot
const RING_VS = /* glsl */ `
varying vec2 vLocal;
varying vec3 vWorld;
#include <common>
#include <fog_pars_vertex>
#include <clipping_planes_pars_vertex>
void main(){
  vLocal = position.xy;
  vec4 wp = modelMatrix * vec4(position, 1.0);
  vWorld = wp.xyz;
  vec4 mvPosition = viewMatrix * wp;
  gl_Position = projectionMatrix * mvPosition;
  #include <clipping_planes_vertex>
  #include <fog_vertex>
}
`;
const RING_FS = /* glsl */ `
varying vec2 vLocal;
varying vec3 vWorld;
uniform float uTime, uNight, uXray, uMaxX, uPhase;
#include <common>
#include <fog_pars_fragment>
#include <clipping_planes_pars_fragment>
void main(){
  #include <clipping_planes_fragment>
  if (vWorld.x > uMaxX) discard;
  // source is a line across the nappe (|y| <= 0.8), rings expand west
  vec2 p = vec2(vLocal.x, vLocal.y - clamp(vLocal.y, -0.8, 0.8));
  float d = length(p);
  float a = 0.0;
  for (int k = 0; k < 3; k++){
    float ph = fract(uTime * 0.42 + uPhase + float(k) / 3.0);
    float R = ph * 0.62;
    float w = 0.022 + 0.03 * ph;
    a += smoothstep(w, 0.0, abs(d - R)) * (1.0 - ph) * (1.0 - ph);
  }
  a *= 0.75;
  vec3 col = mix(vec3(0.92, 0.97, 1.0), vec3(0.75, 0.88, 1.0), uNight);
  a *= 1.0 - 0.6 * uXray;
  if (a < 0.003) discard;
  gl_FragColor = vec4(col, clamp(a, 0.0, 1.0));
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
  #include <fog_fragment>
}
`;
export function makeRingMaterial(shared: WaterShared, maxX: number, phase: number): THREE.ShaderMaterial {
  return mat(shared, { uMaxX: { value: maxX }, uPhase: { value: phase } }, RING_VS, RING_FS, {
    side: THREE.DoubleSide,
  });
}

// ---------------------------------------------------------------- splash / spray points
const SPLASH_VS = /* glsl */ `
attribute vec3 aBase;   // foot centre (x, y, z of the receiving water)
attribute vec4 aSeed;
varying float vLife;
uniform float uTime, uPxScale;
#include <common>
#include <fog_pars_vertex>
#include <clipping_planes_pars_vertex>
void main(){
  const float LIFE = 0.75;
  float age = fract(uTime * (0.9 + aSeed.w * 0.5) + aSeed.x);
  float t = age * LIFE;
  float ang = aSeed.y * 6.2831853;
  float sp = 0.25 + 0.6 * aSeed.z;
  float vz = 0.7 + 1.0 * aSeed.w * aSeed.z + 0.4 * aSeed.y;
  vec3 p = aBase;
  p.y += (aSeed.x * 2.0 - 1.0) * 0.85 + cos(ang) * sp * t * 0.4;
  p.x += -0.04 - abs(sin(ang)) * sp * t - 0.1 * aSeed.z;
  p.z += max(vz * t - 4.9 * t * t, 0.0) * 0.35 + 0.012;
  vLife = age;
  vec4 mvPosition = viewMatrix * vec4(p, 1.0);
  gl_Position = projectionMatrix * mvPosition;
  gl_PointSize = clamp((0.035 + 0.03 * aSeed.z) * (1.0 - 0.4 * age) * uPxScale / max(-mvPosition.z, 0.1), 1.0, 24.0);
  #include <clipping_planes_vertex>
  #include <fog_vertex>
}
`;
const SPLASH_FS = /* glsl */ `
varying float vLife;
uniform float uNight, uXray;
#include <common>
#include <fog_pars_fragment>
#include <clipping_planes_pars_fragment>
void main(){
  #include <clipping_planes_fragment>
  vec2 c = gl_PointCoord - 0.5;
  float r = length(c) * 2.0;
  if (r > 1.0) discard;
  float a = (1.0 - r * r) * (1.0 - vLife) * 0.8 * (1.0 - 0.6 * uXray);
  vec3 col = mix(vec3(0.95, 0.98, 1.0), vec3(0.8, 0.9, 1.0), uNight) + vec3(0.25) * uNight;
  gl_FragColor = vec4(col, a);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
  #include <fog_fragment>
}
`;
export function makeSplashMaterial(shared: WaterShared): THREE.ShaderMaterial {
  return mat(shared, {}, SPLASH_VS, SPLASH_FS);
}

// ---------------------------------------------------------------- hidden return glow particles (X-ray)
const PIPE_VS = /* glsl */ `
attribute float aSize;
uniform float uPxScale;
#include <common>
#include <clipping_planes_pars_vertex>
void main(){
  vec4 mvPosition = modelViewMatrix * vec4(position, 1.0);
  gl_Position = projectionMatrix * mvPosition;
  gl_PointSize = clamp(0.11 * aSize * uPxScale / max(-mvPosition.z, 0.1), 2.0, 30.0);
  #include <clipping_planes_vertex>
}
`;
const PIPE_FS = /* glsl */ `
uniform float uOpacity;
#include <common>
#include <clipping_planes_pars_fragment>
void main(){
  #include <clipping_planes_fragment>
  vec2 c = gl_PointCoord - 0.5;
  float r = length(c) * 2.0;
  if (r > 1.0) discard;
  float a = pow(1.0 - r, 1.6) * uOpacity;
  gl_FragColor = vec4(vec3(0.2, 0.95, 1.0) * 1.2, a);
}
`;
export function makePipeMaterial(shared: WaterShared): THREE.ShaderMaterial {
  const m = mat(shared, { uOpacity: { value: 0 } }, PIPE_VS, PIPE_FS, {
    blending: THREE.AdditiveBlending,
    depthTest: false,
    fog: false,
  });
  return m;
}
