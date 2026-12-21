// Pure showcase-loop kinematics (no three import). Exact port of
// liushang_core.ShowcaseTrackModel.sample_pose_at_s / get_all_poses.
// Erasable TS syntax only: scripts/test_kinematics.ts runs this under node --experimental-strip-types.
import type { PoseSample, ShowcaseData } from "../types";

export type Phase = PoseSample["phase"];
export interface Pose {
  x: number;
  y: number;
  z: number;
  phase: Phase;
}

/** Loop perimeter from the exported straight span and turn radius (equals sd.perimeter_m). */
export function loopPerimeter(sd: ShowcaseData): number {
  return 2 * sd.straight_span_m + 2 * Math.PI * sd.turn_radius_m;
}

/** Python-style non-negative modulo. */
export function wrapS(sd: ShowcaseData, s: number): number {
  const p = loopPerimeter(sd);
  return ((s % p) + p) % p;
}

export function samplePoseAtS(sd: ShowcaseData, sIn: number): Pose {
  const s = wrapS(sd, sIn);
  const halfL = 0.5 * sd.straight_span_m;
  const r = sd.turn_radius_m;
  const yc = sd.showcase_y;
  const xc = sd.x_center;
  const zc = sd.z_center;
  const s1 = sd.straight_span_m;
  const s2 = s1 + Math.PI * r;
  const s3 = s2 + sd.straight_span_m;

  if (s < s1) return { x: xc + halfL - s, y: yc, z: zc + r, phase: "upper_drift" };
  if (s < s2) {
    const th = 0.5 * Math.PI + (s - s1) / Math.max(1e-9, r);
    return { x: xc - halfL + r * Math.cos(th), y: yc, z: zc + r * Math.sin(th), phase: "west_descent" };
  }
  if (s < s3) return { x: xc - halfL + (s - s2), y: yc, z: zc - r, phase: "submerged_return" };
  const th = -0.5 * Math.PI + (s - s3) / Math.max(1e-9, r);
  return { x: xc + halfL + r * Math.cos(th), y: yc, z: zc + r * Math.sin(th), phase: "east_ascent" };
}

/** Arc-length position of case `index` at simulation time `timeSec`. */
export function caseS(sd: ShowcaseData, index: number, timeSec: number): number {
  const p = loopPerimeter(sd);
  return wrapS(sd, (index * p) / sd.count + sd.speed_mps * timeSec);
}

export function isVisible(sd: ShowcaseData, z: number, index: number): boolean {
  return z + sd.sizes[sd.grades[index]][2] / 2 > sd.pool_water_z;
}

export function poseOfCase(sd: ShowcaseData, index: number, timeSec: number): Pose & { s: number; visible: boolean } {
  const s = caseS(sd, index, timeSec);
  const p = samplePoseAtS(sd, s);
  return { ...p, s, visible: isVisible(sd, p.z, index) };
}

function smooth01(t: number): number {
  const u = t <= 0 ? 0 : t >= 1 ? 1 : t;
  return u * u * (3 - 2 * u);
}

/**
 * LED light-up factor 0..1 along the path. Ramps on over `rampOn` m once the case top clears the
 * water on the east ascent; ramps off over `rampOff` m ending where the west descent puts the top
 * at the water. Submerged return is 0.
 */
export function litFactor(sd: ShowcaseData, sIn: number, index: number, rampOn = 0.25, rampOff = 0.4): number {
  const s = wrapS(sd, sIn);
  const r = sd.turn_radius_m;
  const zc = sd.z_center;
  // centre height at which the top (c.z + half height) is exactly at the water
  const zEdge = sd.pool_water_z - sd.sizes[sd.grades[index]][2] / 2;
  const a = Math.asin(Math.max(-1, Math.min(1, (zEdge - zc) / r))); // < 0 for the lower half
  const s1 = sd.straight_span_m;
  const s3 = 2 * s1 + Math.PI * r;
  const sOn = s3 + r * (a + 0.5 * Math.PI); // east ascent: theta = a
  const sOff = s1 + r * (Math.PI - a - 0.5 * Math.PI); // west descent: theta = pi - a
  if (s >= sOn) return smooth01((s - sOn) / rampOn);
  if (s < sOff - rampOff) return 1;
  if (s < sOff) return 1 - smooth01((s - (sOff - rampOff)) / rampOff);
  return 0;
}
