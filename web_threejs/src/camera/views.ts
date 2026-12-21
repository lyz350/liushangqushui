// Camera presets (brief §3.4).  V1..V8 are the exact PUBLIC_VIEWS of detailed_3d_model.py
// (read from scene_data.json at runtime by name); Overview is the only ad-hoc one.
import type { SceneData, ViewDef } from "../types";

export interface ViewPreset {
  id: string;
  label: string;
  /** one-line architectural caption (used by the HUD and the auto-tour subtitles) */
  caption: string;
  /** Model named view in scene_data.json, or an explicit ViewDef, or "follow" */
  source: string | ViewDef | "follow";
}

export const OVERVIEW: ViewDef = {
  name: "Overview",
  eye: [9.5, -13.5, 17.5],
  target: [17.2, 6.6, -1.0],
  lens_mm: 24,
};

export const VIEW_PRESETS: ViewPreset[] = [
  {
    id: "overview",
    label: "鸟瞰全景",
    caption: "33.60 × 12.70 m 下沉广场：曲水自西南①起，经南臂、东臂、三道跌水入主池，再由暗管回到①。",
    source: OVERVIEW,
  },
  {
    id: "v1",
    label: "V1 入口导览板",
    caption: "北檐廊 12–13 柱间向南：2.20 m 导览板立于东北静水镜池青石座上，面北迎檐廊来人。",
    source: "R8_1_Entry_GuideBoard",
  },
  {
    id: "v2",
    label: "V2 亭1竹石交界",
    caption: "亭1 下 10 块东西向重组竹地板，6 mm 板缝、3 mm 收口，与芝麻灰花岗岩齐平。",
    source: "R8_2_Pavilion1_BambooStone",
  },
  {
    id: "v3",
    label: "V3 一级望东石拱桥",
    caption: "一级观赏台望东：11 块拱石浅拱跨 2.80 m、矢高 0.19 m，两侧 1.10 m 全长石栏。",
    source: "R8_3_Tier1_StoneBridge",
  },
  {
    id: "v4",
    label: "V4 一级台阶看三跌",
    caption: "从一级台阶（−1.00 m）向东北望，三道水舌逐级入池。近处左侧是浮觞出水点。",
    source: "R8_4_Tier1_Cascade",
  },
  {
    id: "v5",
    label: "V5 南臂主题板抬头见物",
    caption: "一级东南袋状区读完 1.30 m 主题板，抬头越过板顶即见浮觞出水与二级跌水。",
    source: "R8_5_ThemeBoard_Reader",
  },
  {
    id: "v6",
    label: "V6 二级转角看拱腰",
    caption: "二级观赏台东南转角仰看拱腰：拱脚落 +0.05 压顶，东岸侧最低净空 0.062 m（设计取舍）。",
    source: "R8_6_Tier2_BridgeSide",
  },
  {
    // id "zun" / source R10_1_Zun 只为兼容既有接口（HUD 按钮、detailed_3d_model 命名视图、test_kinematics）。
    // R13 起已删去独立主展柜（也不是三足樽）：此机位看主池中段水面与环流浮展队列。
    id: "zun",
    label: "V7 主池中段浮展",
    caption: "一级台阶沿柱跨中线 x 11.70 望北：主池中段水面开阔，19 只环流浮展柜在中景贴水西漂，身后第 5、6 根柱居中。",
    source: "R10_1_Zun",
  },
  {
    id: "follow",
    label: "跟随浮出展柜",
    caption: "跟随一只展柜：东端 x = 23.70 破水而出，0.04 m/s 贴水西漂，西端下潜入 -2.76 m 暗槽回程；导轨与链轮全在水下，仅 L 型立臂穿水。",
    source: "follow",
  },
  {
    id: "banks",
    label: "V8 渠首看曲岸",
    caption: "七处石矶交错伸入南臂，深色石带指向渠心。最窄处仍有 1.18 m。",
    source: "R10_2_CurvedChannel",
  },
];

/** Resolve a preset to a concrete ViewDef (null for "follow"). */
export function resolveView(data: SceneData, p: ViewPreset): ViewDef | null {
  if (p.source === "follow") return null;
  if (typeof p.source !== "string") return p.source;
  const v = data.views.find((x) => x.name === p.source);
  if (!v) throw new Error(`named view ${p.source} missing in scene_data.json`);
  return v;
}

/** 35 mm-equivalent lens -> vertical FOV in degrees (24 mm film height). */
export function lensToFov(lensMm: number): number {
  return (2 * Math.atan(12 / lensMm) * 180) / Math.PI;
}
