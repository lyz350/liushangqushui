// PBR material factory for the batches in scene_data.json.
// Rhino diffuse/shine values are only a starting point; per-material looks are tuned here.
import * as THREE from "three";
import type { MaterialInfo } from "../types";

interface Look {
  metalness: number;
  roughness: number;
  /** amplitude of the procedural world-space stone noise (0 = none) */
  noise?: number;
  /** emissive intensity [day, night] for light fixtures */
  glow?: [number, number];
}

const LOOKS: Record<string, Look> = {
  Granite_LightGray: { metalness: 0, roughness: 0.55, noise: 0.16 },
  Granite_Jinshan_Warm: { metalness: 0, roughness: 0.6, noise: 0.12 },
  Bluestone_Coping: { metalness: 0, roughness: 0.62, noise: 0.07 },
  InkStone_Obsidian: { metalness: 0.1, roughness: 0.12 },
  Carbonized_Bamboo_Wood: { metalness: 0, roughness: 0.55 },
  Brushed_Stainless_316L: { metalness: 1, roughness: 0.32 },
  Dark_Anodized_Steel: { metalness: 0.7, roughness: 0.42 },
  Architectural_Concrete: { metalness: 0, roughness: 0.88, noise: 0.05 },
  Pavilion_Shell_GRC_Warm: { metalness: 0, roughness: 0.75 },
  Return_Pipe_DN250: { metalness: 0.3, roughness: 0.5 },
  Cast_Bronze_Slip_Patina: { metalness: 0.8, roughness: 0.4 },
  Aluminium_Deck_Keel: { metalness: 0.8, roughness: 0.45 },
  Enamel_Panel_Back_Graphite: { metalness: 0.1, roughness: 0.4 },
  Tactile_Paving_Yellow: { metalness: 0, roughness: 0.8 },
  AntiSlip_Nosing_Dark: { metalness: 0, roughness: 0.9 },
  LED_Warm_3000K: { metalness: 0, roughness: 0.4, glow: [0.7, 5] },
};

const NOISE_VERT = /* glsl */ `
varying vec3 vWPos;
`;
const NOISE_FRAG = /* glsl */ `
varying vec3 vWPos;
float h31(vec3 p){ p = fract(p * 0.1031); p += dot(p, p.zyx + 31.32); return fract((p.x + p.y) * p.z); }
float vnoise(vec3 p){
  vec3 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  float a = mix(mix(h31(i), h31(i + vec3(1,0,0)), f.x), mix(h31(i + vec3(0,1,0)), h31(i + vec3(1,1,0)), f.x), f.y);
  float b = mix(mix(h31(i + vec3(0,0,1)), h31(i + vec3(1,0,1)), f.x), mix(h31(i + vec3(0,1,1)), h31(i + vec3(1,1,1)), f.x), f.y);
  return mix(a, b, f.z);
}
`;

/** World-space value noise + sesame speckles on diffuseColor: needs no UVs. */
function addStoneNoise(mat: THREE.MeshStandardMaterial, amp: number): void {
  mat.onBeforeCompile = (shader) => {
    shader.vertexShader = NOISE_VERT + shader.vertexShader.replace(
      "#include <begin_vertex>",
      "#include <begin_vertex>\n vWPos = (modelMatrix * vec4(transformed, 1.0)).xyz;",
    );
    shader.fragmentShader = NOISE_FRAG + shader.fragmentShader.replace(
      "#include <color_fragment>",
      `#include <color_fragment>
      {
        vec3 p = vWPos;
        float g = (vnoise(p * 2.5) - 0.5) * 0.5 + (vnoise(p * 38.0) - 0.5) * 0.6;
        g -= step(0.9, h31(floor(p * 85.0))) * 0.55;
        diffuseColor.rgb *= 1.0 + g * ${amp.toFixed(3)} * 2.0;
      }`,
    );
  };
  mat.customProgramCacheKey = () => `stone${amp}`;
}

export interface SiteMaterial {
  mat: THREE.MeshStandardMaterial;
  /** emissive intensity [day, night] when the fixture glows, else undefined */
  glow?: [number, number];
  isGlass: boolean;
}

export function createSiteMaterial(name: string, info: MaterialInfo | undefined, color: [number, number, number]): SiteMaterial {
  const col = new THREE.Color().setRGB(color[0] / 255, color[1] / 255, color[2] / 255, THREE.SRGBColorSpace);

  if (name === "UltraClear_Glass") {
    // Plain alpha-blended glass: transmission would fight with section clipping and the water module.
    const m = new THREE.MeshPhysicalMaterial({
      color: col, metalness: 0, roughness: 0.04, transparent: true, opacity: 0.25,
      depthWrite: false, side: THREE.DoubleSide, envMapIntensity: 1.6, clearcoat: 1, clearcoatRoughness: 0.03,
    });
    return { mat: m, isGlass: true };
  }

  const look = LOOKS[name] ?? {
    metalness: 0.05,
    roughness: THREE.MathUtils.clamp(1 - (info?.shine ?? 0.2) * 0.8, 0.3, 0.95),
  };
  const m = new THREE.MeshStandardMaterial({
    color: col, metalness: look.metalness, roughness: look.roughness, side: THREE.DoubleSide,
  });
  if (look.noise) addStoneNoise(m, look.noise);
  if (look.glow) {
    m.emissive = col.clone();
    m.emissiveIntensity = look.glow[0];
  }
  return { mat: m, glow: look.glow, isGlass: false };
}
