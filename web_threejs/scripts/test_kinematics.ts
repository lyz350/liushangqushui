// Kinematics regression: JS port vs Python-exported poses. Run: npm test
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { samplePoseAtS, poseOfCase, isVisible, litFactor, loopPerimeter } from "../src/kinetics/track.ts";

const file = fileURLToPath(new URL("../public/scene_data.json", import.meta.url));
const data = JSON.parse(readFileSync(file, "utf8"));
const sd = data.showcases;
// scene_data.json stores s and c rounded to 4 decimals (<= 5e-5 m each), so 1e-6 is unreachable; 1e-4 bounds it.
const TOL = 1e-4;

let failed = 0;
let checks = 0;
function check(name: string, ok: boolean, detail = "") {
  checks++;
  if (!ok) failed++;
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? "  (" + detail + ")" : ""}`);
}

for (const key of ["poses_t0", "poses_t600"]) {
  const t = key === "poses_t0" ? 0 : 600;
  const poses = sd[key];
  let maxErr = 0;
  let bad = 0;
  for (const p of poses) {
    const q = samplePoseAtS(sd, poseOfCase(sd, p.i, t).s);
    const err = Math.max(Math.abs(q.x - p.c[0]), Math.abs(q.y - p.c[1]), Math.abs(q.z - p.c[2]));
    maxErr = Math.max(maxErr, err);
    const pc = poseOfCase(sd, p.i, t);
    const sErr = Math.abs(pc.s - p.s);
    maxErr = Math.max(maxErr, sErr);
    if (err > TOL || sErr > TOL || q.phase !== p.phase || isVisible(sd, q.z, p.i) !== p.visible || pc.visible !== p.visible) bad++;
  }
  check(`${key}: ${poses.length} samples match samplePoseAtS/poseOfCase`, bad === 0 && poses.length === 19, `max err ${maxErr.toExponential(2)} m, mismatches ${bad}`);
}

const k = data.kinematics;
const vis0 = sd.poses_t0.filter((p: { visible: boolean }) => p.visible).length;
check("count = 19", sd.count === 19);
check("perimeter 46.80 ± 0.01", Math.abs(sd.perimeter_m - 46.8) <= 0.01 && Math.abs(loopPerimeter(sd) - sd.perimeter_m) < 1e-9, sd.perimeter_m.toFixed(4));
check("cycle 19.5 min", Math.abs(sd.cycle_s / 60 - 19.5) < 0.01, (sd.cycle_s / 60).toFixed(3) + " min");
check("visible at t0 = 10", vis0 === 10 && k.visible_showcase_count === 10, String(vis0));
check("submerged at t0 = 9", 19 - vis0 === 9 && k.submerged_showcase_count === 9);
const ratio = sd.speed_mps / data.hydraulics.v_pool_mps;
check("speed ratio 0.04/0.098 = 0.408", Math.abs(ratio - 0.408) < 0.001 && k.speed_ratio_vs_pool_water === 0.408, ratio.toFixed(4));
check("emergence x = 23.70", Math.abs(sd.x_center + 0.5 * sd.straight_span_m + sd.turn_radius_m - 23.7) < 0.005);

check("MSML rhythm", sd.grades.join("") === "MSML".repeat(4) + "MSM");
for (const [g, w, h] of [["S", .6, .26], ["M", .8, .34], ["L", 1.04, .38]] as const) {
  const i = sd.grades.indexOf(g);
  const parts = sd.templates[g];
  const cap = parts.find((p: {name: string}) => p.name === "Frame_TopCap");
  const xs = cap.tris.filter((_: number, j: number) => j % 3 === 0);
  const zs = cap.tris.filter((_: number, j: number) => j % 3 === 2);
  check(g + " actual cap size", Math.abs(Math.max(...xs)-Math.min(...xs)-w)<1e-5 && Math.abs(Math.max(...zs)-h/2)<1e-5);
  check(g + " water crossing", !isVisible(sd, sd.pool_water_z-h/2-.001, i) && isVisible(sd, sd.pool_water_z-h/2+.001, i));
}
// R11 L brackets: rails, sprocket housings and carriages stay >= 50 mm under the water line
{
  const water = sd.pool_water_z;
  let railTop = -Infinity;
  // Only GuideRail_* / Sprocket_* ranges count here (R13: the "rails" group holds nothing else; see below).
  for (const b of data.batches.filter((x: {group: string}) => x.group === "rails")) {
    let first = 0;
    for (const [name, count] of b.ranges as [string, number][]) {
      if (name.startsWith("GuideRail_") || name.startsWith("Sprocket_")) {
        for (let j = first * 9 + 2; j < (first + count) * 9; j += 3) railTop = Math.max(railTop, b.tris[j]);
      }
      first += count;
    }
  }
  check("R11 rails + sprockets submerged (top <= -1.40)", railTop <= water - .05 + 1e-6 &&
    Math.abs(railTop - sd.rail_hardware_top_z) < 1e-4, railTop.toFixed(4));
  check("R11 track polyline is the submerged rail loop", sd.track_polyline.every((p: number[]) =>
    p[2] <= sd.rail_z_up + 1e-9 && p[2] >= sd.rail_z_down - 1e-9) &&
    Math.abs(sd.z_center - sd.bracket_drop_m + sd.turn_radius_m - sd.rail_z_up) < 1e-4);
  for (const g of ["S", "M", "L"] as const) {
    const parts = sd.templates[g];
    const zOf = (name: string) => {
      const t = parts.find((p: {name: string}) => p.name === name).tris;
      const zs = t.filter((_: number, j: number) => j % 3 === 2);
      return [Math.min(...zs), Math.max(...zs)];
    };
    const h = sd.sizes[g][2];
    const [, postTop] = zOf("LBracket_Post_36x80");
    const [, armTop] = zOf("LBracket_Arm_36x60");
    const [, carTop] = zOf("WallCarriage");
    const upper = sd.z_center + sd.turn_radius_m;
    check(g + " L bracket: post meets case floor, arm + carriage under water on the upper run",
      !parts.some((p: {name: string}) => p.name.startsWith("KnifeArm")) && Math.abs(postTop + h / 2) < 1e-5 &&
      upper + armTop <= sd.pool_water_z - .05 && upper + carTop <= sd.pool_water_z - .05);
  }
}
check("R10b full stone rails, 1.10 m on both sides", data.bridge.rail === "full" &&
  ["N", "S"].every(side => data.bridge.rail_report.as_built[side].min_guard_m === 1.10));
const v4 = data.views.find((v: {name: string}) => v.name === "R8_4_Tier1_Cascade");
check("V4 tier 1, standing, 26 mm", v4?.eye.join(",") === "21.5,5.75,0.6" &&
  v4.target.join(",") === "26,9.15,-0.9" && v4.lens_mm === 26);
check("bridge comparison kept separately", data.views.some((v: {name: string}) => v.name === "Compare_Bridge_Rail"));
check("seven bends", data.water.cup_path.filter((p: {tag:string}) => p.tag.startsWith("bank_")).length === 175);
check("pool-mid view (R10_1_Zun) and banks", ["R10_1_Zun", "R10_2_CurvedChannel"].every(n => data.views.some((v: {name:string}) => v.name === n)));
{
  // R13: the stand-alone main showcase (R12 MainShowcase_*, R10 tripod Zun_*) is removed; only the 19 floating cases remain.
  const names: string[] = data.batches.flatMap((b: {ranges: [string, number][]}) => b.ranges.map(r => r[0]));
  const main = names.filter(n => n.startsWith("MainShowcase_")).length;
  const zun = names.filter(n => n.startsWith("Zun_")).length;
  check("R13 no main showcase (MainShowcase_* = 0, Zun_* = 0)", main === 0 && zun === 0, `MainShowcase_ ${main} / Zun_ ${zun}`);
  const rails = data.batches.filter((b: {group: string}) => b.group === "rails")
    .flatMap((b: {ranges: [string, number][]}) => b.ranges.map(r => r[0]));
  check("R13 rails group = guide rails + sprockets only", rails.length === data.object_counts.rails && rails.length === 10 &&
    rails.every((n: string) => n.startsWith("GuideRail_") || n.startsWith("Sprocket_")), `${rails.length} objects`);
  const grade = (g: string) => sd.grades.filter((x: string) => x === g).length;
  check("R13 19 floating showcases kept (5 S / 10 M / 4 L)", sd.count === 19 && sd.grades.length === 19 &&
    sd.poses_t0.length === 19 && grade("S") === 5 && grade("M") === 10 && grade("L") === 4, `count ${sd.count}`);
  check("R13 cup path runs straight through the pool (no Main_E / Main_W detour)",
    !data.water.cup_path.some((p: {tag: string}) => p.tag.startsWith("Main_")));
  check("R13 scene meta", data.meta.task === "TK-7Q4M-R13-SYNC");
}
{
  // V7 keeps id "zun" / source R10_1_Zun for interface compatibility, but must not advertise a main showcase.
  const { VIEW_PRESETS } = await import("../src/camera/views.ts");
  const v7 = VIEW_PRESETS.find((v: {id: string}) => v.id === "zun");
  check("V7 preset kept on R10_1_Zun without main-showcase wording", v7?.source === "R10_1_Zun" &&
    !/主展柜|三足樽|方尊/.test(v7.label + v7.caption));
  check("follow view listed before V8", VIEW_PRESETS.findIndex((v: {id: string}) => v.id === "follow") <
    VIEW_PRESETS.findIndex((v: {id: string}) => v.id === "banks"));
}
// closed loop + cycle periodicity
const a = poseOfCase(sd, 3, 0);
const b = poseOfCase(sd, 3, sd.cycle_s);
check("pose repeats after one cycle", Math.hypot(a.x - b.x, a.z - b.z) < 1e-6);

// light-up factor: dark when submerged, lit on upper run, ramps stay in [0,1]
let litOk = true;
let litMax = 0;
for (let s = 0; s < sd.perimeter_m; s += 0.01) {
  const p = samplePoseAtS(sd, s);
  const l = litFactor(sd, s, 0);
  litMax = Math.max(litMax, l);
  if (l < 0 || l > 1) litOk = false;
  if (p.phase === "submerged_return" && l !== 0) litOk = false;
  if (p.phase === "upper_drift" && l !== 1) litOk = false;
}
check("litFactor: 0 submerged, 1 on upper run, within [0,1]", litOk && litMax === 1);
const litNow = sd.poses_t0.filter((p: { s: number; i: number }) => litFactor(sd, p.s, p.i) > 0.5).length;
check("lit cases at t0 <= visible cases", litNow <= vis0 && litNow >= vis0 - 2, `${litNow} lit / ${vis0} visible`);

console.log(failed === 0 ? `\nALL PASS (${checks} checks)` : `\n${failed} of ${checks} checks FAILED`);
process.exit(failed === 0 ? 0 : 1);
