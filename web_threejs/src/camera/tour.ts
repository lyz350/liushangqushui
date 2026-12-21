// Visitor walk-through (R15): the red-line visitor loop drawn on the plan.
// Loop: west end on tier-1 -> east along tier-1 (pool side) -> east step up to tier-2
//       -> stone bridge west stairs, across the deck to the east end and back
//       -> down to tier-2, walk west (lectern line) -> west end step down to tier-1, close.
// Coordinates: Rhino metres, X east, Y north, Z up. z = walking floor elevation (eye = z + eyeHeight).
export interface WalkStop {
  label: string;
  /** where on the route (x, y) the visitor stops; resolved to the nearest route vertex */
  at: [number, number];
  /** what the visitor looks at while standing there (world x, y, z) */
  target: [number, number, number];
  caption: string;
  /** seconds standing at this stop */
  dwell: number;
}

export interface WalkTour {
  caption: string;
  eyeHeight: number;
  /** walking speed, m/s */
  speed: number;
  /** 35 mm-equivalent lens */
  lensMm: number;
  /** while walking, look this far ahead along the route (m) */
  lookAhead: number;
  /** how fast the view turns toward its target (1/s, exponential) */
  lookRate: number;
  /** closed polyline; last point repeats the first one */
  points: [number, number, number][];
  stops: WalkStop[];
}

export const VISITOR_TOUR: WalkTour = {
  caption:
    "游客视角漫游：亭簇出发，下西楼梯 → 沿一级台地贴池东行 → 东端上石桥、到桥头折返 → 二级台地沿竹简阅读台西行 → 回到一级台地。",
  eyeHeight: 1.55,
  speed: 1.2,
  lensMm: 28,
  lookAhead: 3.2,
  lookRate: 4.5,
  points: [
    // —— R16 起点：亭簇（亭1 竹石交界）→ 西楼梯顶平台 → 下西楼梯到一级台地
    [1.3, 3.85, 0.0],
    [2.75, 3.75, 0.0],
    [2.75, 4.3, 0.0],
    [2.75, 6.1, -1.0],
    [3.9, 5.85, -1.0],
    // —— 一级台地（z = −1.00），自西向东，贴池一侧
    [4.9, 5.55, -1.0],
    [10.0, 5.55, -1.0],
    [16.0, 5.55, -1.0],
    [21.5, 5.55, -1.0],
    [24.6, 5.55, -1.0],
    [27.2, 5.55, -1.0],
    // 东端：x = 27.4 处 0.5 m 踏面，上一级到二级台地
    [27.45, 5.55, -0.5],
    [27.9, 6.15, -0.5],
    // 石桥西踏步 6 级：−0.50 → +0.40
    [28.02, 6.65, -0.5],
    [29.7, 6.65, 0.4],
    // 桥面东行，到东头折返
    [31.6, 6.65, 0.4],
    [33.3, 6.65, 0.4],
    [33.45, 6.72, 0.4],
    [33.3, 6.8, 0.4],
    [31.6, 6.8, 0.4],
    [29.7, 6.8, 0.4],
    // 下桥回到二级台地
    [28.02, 6.8, -0.5],
    [28.4, 5.6, -0.5],
    [28.6, 4.05, -0.5],
    // —— 二级台地（z = −0.50），自东向西，竹简阅读台一线
    [24.0, 4.05, -0.5],
    [20.0, 4.05, -0.5],
    [14.0, 4.05, -0.5],
    [9.0, 4.05, -0.5],
    [5.2, 4.05, -0.5],
    // 西端：y = 4.6 处 0.5 m 踏面下回一级台地，闭合
    [4.9, 4.05, -0.5],
    [4.9, 4.55, -0.5],
    [4.9, 4.7, -1.0],
    [4.9, 5.55, -1.0],
  ],
  stops: [
    {
      label: "起点 · 亭簇",
      at: [1.3, 3.85],
      target: [1.4, 1.05, 0.3],
      caption: "V2 亭1 竹石交界：四片双曲屋盖，亭1 下为 10 块东西向重组竹地板；由此下西楼梯进入环线。",
      dwell: 6,
    },
    {
      label: "① 南臂曲水",
      at: [7.0, 5.55],
      target: [12.3, 1.82, -0.06],
      caption: "南臂曲水：七处石矶交错伸入渠心，最窄处仍有 1.18 m。",
      dwell: 6,
    },
    {
      label: "② 主池中段浮展",
      at: [11.7, 5.55],
      target: [11.7, 8.4, -0.7],
      caption: "V7 主池中段浮展：19 只环流浮展柜在 −1.35 m 水面上贴水西漂，南侧浅水带不设定点展品。",
      dwell: 6,
    },
    {
      label: "③ 三跌水",
      at: [21.5, 5.55],
      target: [26.0, 9.15, -0.9],
      caption: "V4 一级阶看三跌：三道水舌逐级入池，近处左侧是浮觞出水点。",
      dwell: 6,
    },
    {
      label: "④ 东石拱桥",
      at: [24.7, 5.55],
      target: [31.0, 6.55, 0.25],
      caption: "V3 一级望东石拱桥：11 块拱石浅拱跨 2.80 m、矢高 0.19 m，两侧 1.10 m 全长石栏。",
      dwell: 6,
    },
    {
      label: "⑤ 主题板",
      at: [25.55, 5.55],
      target: [24.6, 8.6, -0.85],
      caption: "V5 主题板抬头见物：读完 1.30 m 主题板，抬头越过板顶即见浮觞出水与二级跌水。",
      dwell: 6,
    },
    {
      label: "⑥ 石桥上",
      at: [31.6, 6.65],
      target: [22.0, 8.6, -1.0],
      caption: "石桥面 +0.40 m：回望三跌水与 19 只环流浮展柜。",
      dwell: 8,
    },
    {
      label: "⑦ 拱腰",
      at: [28.6, 4.05],
      target: [31.9, 6.2, 0.1],
      caption: "V6 二级转角看拱腰：东岸侧最低净空 0.062 m（设计取舍）。",
      dwell: 6,
    },
    {
      label: "⑧ 竹简阅读台",
      at: [20.3, 4.05],
      target: [20.3, 3.1, 0.1],
      caption: "三座竹简阅读台：斜台铺竹简，一简一行。",
      dwell: 5,
    },
    {
      label: "⑨ 遮挡亭簇",
      at: [6.2, 4.05],
      target: [1.6, 2.2, 0.8],
      caption: "V2 亭1 竹石交界：四片双曲屋盖，亭1 下为 10 块东西向重组竹地板。",
      dwell: 6,
    },
    {
      label: "⑩ 西楼梯",
      at: [4.86, 4.9],
      target: [2.75, 4.9, -0.2],
      caption: "西楼梯 7 级、净宽 1.10 m，旁为三站升降平台，回到起点。",
      dwell: 4,
    },
  ],
};
