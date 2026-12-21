// Shape of public/scene_data.json (written by scripts/export_scene.py).
// World frame = Rhino frame: metres, X east (0..33.60), Y north (0..12.70), Z UP.
// The Three.js scene keeps Z-up (camera.up = (0,0,1)); never swap axes.

export type Vec3 = [number, number, number];

export interface MaterialInfo {
  name: string;
  diffuse: [number, number, number]; // 0..255
  transparency: number; // 0..1 (Rhino: 1 = fully transparent)
  shine: number; // 0..1
  reflectivity: number; // 0..1
}

/** Merged non-indexed triangles; tris = [x0,y0,z0, x1,y1,z1, x2,y2,z2, ...] */
export interface Batch {
  group: BatchGroup;
  material: string; // key of SceneData.materials, or "none"
  color: [number, number, number];
  objects: number;
  tris: number[];
}

export type BatchGroup =
  | "context" // L0 CAUP C building: 14 columns, bases, tie beams, roof slab, curtain wall glass/mullions, entry steps
  | "terrain" // L1 terraces, pool bottom, trench, curbs, copings, bamboo trays
  | "weirs" // L2 weir bodies, stainless lips, cheeks, mirror-pool bed/rims/overflow lip
  | "hidden" // L2 hidden DN250 return pipes, pump room boxes, pumps, stilling basin, nozzle
  | "rails" // L3 guide rails (upper/lower), sprocket housings + wheels
  | "pavilions" // L4 4 SW light pavilions + pump-room manhole
  | "bamboo" // L4 bamboo boards + keels under pavilion 1
  | "bridge" // L4 east stone arch bridge (voussoirs, keystone, spandrels, steps, posts, panels, rails, drums)
  | "boards" // L4 display board plinth/posts/panel/cap (face is in SceneData.boards as textured quad)
  | "lecterns" // L4 3 S1 bamboo-slip lecterns
  | "stair" // L4 west straight stair (landing, 7 steps, handrails, nosings, tactile)
  | "lift" // L4 west lift static parts (base, pit, mast, glass, doors, sills)
  | "lights" // L5 night lighting fixtures (small boxes)
  | "details";

export interface WaterBody {
  name: string; // Water_Channel_South_Arm | Water_Channel_East_Arm | Water_Cascade_Basin_1..3 | Water_Main_Pool_Shallow | Water_Main_Pool_Trench | NE_MirrorPool_StillWater_k
  poly: [number, number][]; // plan polygon (CCW not guaranteed)
  z_bottom: number;
  z_top: number; // water surface elevation
}

export interface Nappe {
  name: string; // Cascade_Water_Nappe_1..3
  /** sloped_y args: x_start, x_end, y_start, y_end, z_at_x_start, z_at_x_end, thickness */
  args: [number, number, number, number, number, number, number];
  tris: number[];
}

export interface CupPathPoint {
  tag: string;
  p: Vec3;
  v_mps: number; // design flow speed on the segment that STARTS here
}

export interface ShowcaseTemplatePart {
  name: string; // e.g. Frame_TopCap, Glass_South, InnerPlinth, ModelMass_A, WallCarriage, LBracket_Arm_36x60, LBracket_Post_36x80
  material: string;
  color: [number, number, number];
  tris: number[]; // LOCAL coordinates relative to the showcase centre (pure translation along the loop)
}

export interface PoseSample {
  i: number;
  s: number;
  c: Vec3;
  phase: "upper_drift" | "west_descent" | "submerged_return" | "east_ascent";
  visible: boolean;
}

export interface ShowcaseData {
  count: number; // 19
  perimeter_m: number; // 46.80
  straight_span_m: number; // 21.75
  turn_radius_m: number; // 0.525
  x_center: number; // 12.30
  z_center: number; // -1.325
  showcase_y: number; // 8.15
  rail_wall_y: number; // 10.70
  arm_length_m: number; // 2.55
  speed_mps: number; // 0.04
  grades: ("S" | "M" | "L")[];
  sizes: Record<"S" | "M" | "L", Vec3>;
  pool_water_z: number; // -1.35
  cycle_s: number; // 1170 s = 19.5 min
  templates: Record<"S" | "M" | "L", ShowcaseTemplatePart[]>;
  track_polyline: Vec3[]; // R11: submerged rail / carriage centreline (case loop - bracket_drop_m)
  bracket_drop_m: number; // 0.72
  rail_z_up: number; // -1.52
  rail_z_down: number; // -2.57
  rail_hardware_top_z: number; // -1.44 (rails, carriages, sprocket housings)
  rail_hardware_bottom_z: number; // -2.65
  poses_t0: PoseSample[];
  poses_t600: PoseSample[];
}

export interface BoardFace {
  key: "guide" | "theme";
  label: string;
  texture: string; // relative URL, e.g. textures/r8_guide_board_face_v6.png
  /** bottom-left, bottom-right, top-right, top-left AS THE READER SEES IT -> uv (0,0),(1,0),(1,1),(0,1) */
  quad: [Vec3, Vec3, Vec3, Vec3];
  normal: Vec3; // toward the reader
  center: [number, number];
  face_deg: number;
  top_z: number;
  floor_z: number;
  eye_stand: Vec3;
}

export interface ViewDef {
  name: string;
  eye: Vec3;
  target: Vec3;
  lens_mm: number; // 35 mm-equivalent focal length -> vFov = 2*atan(12/lens) (24 mm film height)
}

export interface SceneData {
  meta: { task: string; source_commit: string; site: [number, number]; frame: string; [k: string]: unknown };
  params: Record<string, number | string | boolean>;
  levels: { edge_band_mirror: number; tier2: number; tier1: number; pool_water: number; pool_bottom: number; trench_bottom: number };
  hydraulics: Record<string, number>; // v_channel_mps 0.2, v_pool_mps 0.098, weir_nappe_head_mm 69.2, ...
  kinematics: Record<string, number | boolean>; // speed_ratio_vs_pool_water 0.408, ...
  materials: Record<string, MaterialInfo>;
  batches: Batch[];
  object_counts: Record<string, number>;
  water: {
    bodies: WaterBody[];
    nappes: Nappe[];
    weir_x: number[]; // [30.2, 27.4, 24.6]
    weir_z: number[]; // [0, -0.5, -1.0] crest level of each weir
    weir_width_m: number;
    weir_head_mm: number;
    waypoints: Record<"P1" | "P2" | "P3" | "P4" | "P5", Vec3>;
    hidden_return: Vec3[]; // P5 -> pump room -> riser -> P1
    cup_path: CupPathPoint[];
  };
  showcases: ShowcaseData;
  lift: {
    x: [number, number];
    y: [number, number];
    stops: { z: number; door: string }[]; // 0.00 W / -0.50 E / -1.00 N
    platform: { name: string; material: string; color: [number, number, number]; tris: number[]; bbox: number[] } | null;
    platform_rest_z: number; // platform top z in the exported model (-1.00)
    travel_m: number;
  };
  boards: BoardFace[];
  lecterns: { label: string; bbox: number[]; facing: string }[];
  bridge: {
    style: string;
    rail: string;
    x0: number;
    x1: number;
    deck_z: number;
    y_lo: number;
    y_hi: number;
    west_risers: number;
    east_risers: number;
    arch: Record<string, number>; // span 2.8, rise 0.19, spring_z 0.05 ...
    voussoir_count: number;
    clearance: { min_clearance_m: number; [k: string]: unknown };
    [k: string]: unknown;
  };
  views: ViewDef[];
  sections: { name: "A-A" | "B-B"; axis: "x" | "y"; value: number; label: string }[];
  columns: string[];
  pavilion_count: number;
  bamboo_boards: string[];
}
