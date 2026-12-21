"""
liushang_core.py - 同济大学 CAUP C楼南侧下沉广场第二版设计「流觞曲水」核心参数化引擎

依据 `命题二任务书、模型及图纸/C楼下沉广场_方案整合.md` 构建，彻底取代第一版（跨/浮/退+倒影视域）原型。
局部坐标系：原点 (0, 0, 0) 为设计范围西南角（对应 ABCD楼.dwg 世界坐标 3059395, 1467738 mm），
+X 向东 (33.6m)，+Y 向北 (12.7m)，+Z 向上 (m)。
"""

from dataclasses import dataclass

import channel_banks
import math
from typing import Dict, List, Tuple, Optional


Point2D = Tuple[float, float]


@dataclass(frozen=True)
class Point3D:
    x: float
    y: float
    z: float

    def to_array(self):
        import numpy as np  # 延迟导入：Rhino 8 自带 CPython 默认无 numpy，几何计算本身不依赖它

        return np.array([self.x, self.y, self.z], dtype=float)

    def distance_to(self, other: "Point3D") -> float:
        return math.dist((self.x, self.y, self.z), (other.x, other.y, other.z))


@dataclass(frozen=True)
class ZonePolygon:
    """互不重叠的场地分区多边形（含平面范围、基准标高、功能类别）。"""
    key: str
    name: str
    category: str  # "circulation" | "viewing" | "water_display" | "edge_facility"
    vertices_xy: Tuple[Point2D, ...]
    elevation_z: float
    description: str = ""

    @property
    def area_m2(self) -> float:
        pts = self.vertices_xy
        n = len(pts)
        if n < 3:
            return 0.0
        acc = 0.0
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            acc += x1 * y2 - x2 * y1
        return 0.5 * abs(acc)

    @property
    def centroid_xy(self) -> Point2D:
        pts = self.vertices_xy
        n = len(pts)
        if n == 0:
            return (0.0, 0.0)
        return (sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n)

    def contains_xy(self, x: float, y: float) -> bool:
        """射线法判断点 (x, y) 是否在多边形内部。"""
        inside = False
        pts = self.vertices_xy
        n = len(pts)
        j = n - 1
        for i in range(n):
            xi, yi = pts[i]
            xj, yj = pts[j]
            if ((yi > y) != (yj > y)) and (
                x < (xj - xi) * (y - yi) / ((yj - yi) + 1e-18) + xi
            ):
                inside = not inside
            j = i
        return inside


# 西侧南北走向直跑楼梯（TK-7Q4M-R4，取代西侧双跑折返坡道；品丞决定）。
# 位于亭3 与亭4 之间的东侧：梯段 x 2.15..3.35（西离检修井东壁 x=2.10 留 0.05），
# 顶平台 z 0.00 在 y 3.10..4.30（南离亭4 屋盖外缘 y=3.035；平台垫层底 -0.30 正落在泵房顶板面上），
# 梯段在泵房北墙 y=4.00 以北起跑，第 2 级踢面正落在二级观赏区北缘 y=4.60，
# 向北下到一级观赏区 -1.00（止于 y=6.10），不压水池 (y<6.60)、不压南臂明渠 (y>2.60)。
# R6：品丞定踏宽 0.32 → 0.30（梯段 1.92 → 1.80 m），楼梯脚到池岸压顶 0.25 → 0.35 m、到池边 0.40 → 0.50 m；
# 顶平台北延 0.02 m 使第 2 级踢面仍落在 y=4.60。
WEST_STAIR_X: Tuple[float, float] = (2.15, 3.35)
WEST_STAIR_TOP_LANDING_Y: Tuple[float, float] = (3.10, 4.30)
WEST_STAIR_TREAD_M = 0.30
# 扶手：圆管 Ø40，中心距梯段边 0.03 m，高 0.90 m（踏步前缘连线以上）。
# 梯体宽 1.20 m；梯段净宽按两侧扶手内缘计 = 1.20 - 2 × (0.03 + 0.02) = 1.10 m（Vera TK-V7R2 指出口径）。
WEST_STAIR_HANDRAIL = {"inset_m": 0.03, "radius_m": 0.020, "height_m": 0.90, "post_radius_m": 0.016,
                       # R6（Vera R2）：扶手/立柱中心须在梯段边 0.10 m 带内；立柱间距 ≤ 1.20 m（按经验，待核实）
                       "edge_band_m": 0.10, "post_spacing_max_m": 1.20}
WEST_STAIR_LANDING_SLAB_M = 0.30
# 室外台阶取值：GB 50352-2019《民用建筑设计统一标准》6.7.1 条（据记忆，请核对原文）：
#   踏步宽度不宜小于 0.30 m，踏步高度不宜大于 0.15 m 且不宜小于 0.10 m，台阶总高超过 0.70 m 时临空面设防护；
# 每梯段级数 3..18 参照同标准楼梯条文；2h+b ∈ [0.60, 0.63] m 按经验取值（舒适性，单列为
# west_stair_blondel_ok，不计入合规）：R6 踏宽 0.30 时 2h+b = 0.586 < 0.60——品丞 12-08 确认接受
# 这一偏差，换取梯脚距池边 0.50 m；
# 梯脚缓冲：梯段末级到一级池岸压顶须 ≥ 提示盲道宽 0.30 m（west_stair_foot_runout_ok，参数化校核）；
# 梯段净宽（扶手内缘间）≥ 1.10 m 按「两股人流 2 × 0.55」取，条文号待核实。
WEST_STAIR_RULES = {"riser_min_m": 0.10, "riser_max_m": 0.15, "tread_min_m": 0.30,
                    "blondel_min_m": 0.60, "blondel_max_m": 0.63, "risers_min": 3, "risers_max": 18,
                    "width_min_m": 1.10, "guard_height_trigger_m": 0.70}

# 西侧三站垂直升降平台（TK-7Q4M-R5，品丞决定增设）：紧贴西楼梯顶平台东侧。
# 井道 x 3.35..4.65 × y 3.20..4.80（外包，含 0.02 m 夹胶玻璃围护）；轿厢台面净 1.10 × 1.40
# （R7，Vera TK-V7R2-R3：井道由 y 3.30..4.90 南移 0.10 m——导轨立柱在南墙、台面贴北墙，原位时台面
#  y 3.47..4.87 与顶平台 y ..4.30 的公共段仅 0.83 m，0.90 m 西门有 110 mm 门槛对着空处；南移后公共段 0.93 m）
# （GB 50763-2012 3.7.3：垂直升降平台深度 ≥1.20、宽度 ≥0.90，据记忆待核）。
# 三站：0.00 西门接楼梯顶平台 / -0.50 东门接二级观赏区 / -1.00 北门接一级观赏区；
# 底坑 0.10 m；顶站以上围护高 1.10 m（临空防护）；行程 1.00 m。
WEST_LIFT = {
    "x": (3.35, 4.65), "y": (3.20, 4.80),
    "stops": ((0.0, "W"), (-0.5, "E"), (-1.0, "N")),
    "pit_m": 0.10, "pit_slab_m": 0.20, "guard_m": 1.10, "glass_m": 0.02,
    "platform_clear": (1.10, 1.40), "door_w": 0.90,
    # R6：门口落地面与停站标高的允许差（门槛高差，GB 50763 据记忆 ≤ 15 mm，待核实）
    "sill_tol_m": 0.015, "base_z": -1.65,
    # R6（Vera R2）：各站层门处设门槛过渡板（顶面 = 停站标高），与轿厢台面之间只留运行间隙；
    # 间隙上限 20 mm 按经验取值（垂直升降平台常用 ≤ 20 mm，条文待核实）
    "sill_t_m": 0.02, "running_gap_m": 0.010, "running_gap_max_m": 0.020,
}

# 竹简阅读台（TK-7Q4M-R5，据 _ref/lectern_reference.3dm 重建）：局部原点 = 地面中点，读者站 -y 侧。
# 1.72 × 0.72 × 1.044；台面 40 mm 厚、30° 后仰（前沿 0.60~0.635，后沿 0.95~0.985），
# 竹简 0.05 × 0.62 × 0.01、间距 88 mm 平铺；前挡条 0.053 × 0.04；两侧梯形围板与背板 30 mm。
LECTERN = {"width": 1.72, "depth": 0.722, "height": 1.044}
# 摆放方案：S1 原位替换诗牌（背靠台阶、面向曲水，推荐）/ S2 临池（一级观赏区池边、面向水池）/
# S3 补充（保留诗牌 + 亭1 下 1 座避雨阅读台）/ boards 仅诗牌（R4 及以前）。
LECTERN_SCHEMES = ("S1", "S2", "S3", "boards")

# ---------------------------------------------------------------------------
# R8（TK-7Q4M-R8，品丞）：局部竹铺装 / 东桥中式石桥 / 场地竖向展板
# 几何细部分别在 bamboo_paving.py / stone_bridge.py / display_boards.py；这里只放共享尺寸与开关。
# ---------------------------------------------------------------------------
# 竹铺装可选位置：亭1 下停留区（首选）/ 南臂阅读台 1 前停读区（对比项，是否同铺由品丞定）。
BAMBOO_PAVING_SITES = ("pavilion_1", "lectern_south_1")
# 户外重组竹地板：板厚 20 + 铝龙骨 30 = 50 mm 构造层，落在石材面下凹 50 mm 的托盘（承台）上，板面与石面齐平（0 高差）。
# 板缝 6 mm（排水、伸缩）；板端 / 板边与石材留 3 mm 收口缝；板宽按区内整块排布反算（目标 140 mm）。
BAMBOO = {"board_t_m": 0.020, "keel_t_m": 0.030, "keel_w_m": 0.040, "keel_spacing_max_m": 0.40,
          "seam_m": 0.006, "edge_gap_m": 0.003, "board_w_target_m": 0.140,
          # 托盘向南 1% 找坡到南边缘带排水沟（构造说明；模型托盘面按平面画）
          "tray_fall": 0.01}
# 东桥形式：arch = 浅石拱（R8 定案；桥面纵断面不变时拱脚压低，净空不足 0.20）/ beam = 中式石梁桥（对照项，桥底 +0.20 平直，净空达标）。
EAST_BRIDGE_STYLES = ("beam", "arch")
# 石栏（望柱 + 华板 + 净瓶 + 寻杖）与桥体尺寸。桥面纵断面（+0.40、西 6 级、东 3 级）沿用 core 的桥 / 踏步规格。
# R10b：两侧自桥面或踏步前缘线竖量至寻杖顶 1.10 m，满足本落差下三项高度数值。
# GB 50352-2019 §6.7.3 ≥1.05 m，GB 55031-2022 §6.6.1 ≥1.10 m，
# GB 55014-2021 §3.5.2 >1.05 m。用地归类与防攀构造待报审核定。
# 华板顶 0.50 > 0.45 且厚 0.08 < 0.22。
STONE_BRIDGE = {
    "rail_h_m": 1.10, "panel_top_m": 0.50, "xunzhang_h_m": 0.12, "xunzhang_t_m": 0.10,
    # low_span 仅作对照，水面段与东桥头 0.65（华板 0.30），西侧高栏段同主桥。
    "rail_low_h_m": 0.65, "panel_top_low_m": 0.30,
    "panel_t_m": 0.08, "post_w_m": 0.14, "post_head_m": 0.20, "post_spacing_max_m": 1.25,
    "baluster_w_m": 0.10, "baluster_t_m": 0.06, "balusters_per_bay": 1,  # low_span
    "full_baluster_w_m": .08, "max_opening_m": .10,
    # 南侧石栏外挑在 0.13 m 宽的边石 / 垂带上（南侧到东诗牌界 5.65 有余量）；北侧受跌水堰南颊墙 y=7.43 限制，
    # 石栏压在桥面内侧。y 为栏杆中轴。
    "south_axis_y_off_m": -0.07, "north_axis_y_off_m": -0.04, "cheek_w_m": 0.14,
    "north_limit_y": 7.43,
    # 石梁：3 根并列花岗岩条石，厚 0.20（桥底 = 桥面 - 0.20）；缝 10 mm
    "beam_count": 3, "beam_joint_m": 0.010,
    # 浅石拱：拱脚落在明渠内外缘石顶 +0.05（x 30.20 / 33.00），拱圈厚 0.10，桥面条石 0.06
    "arch_spring_z": 0.05, "arch_ring_m": 0.10, "arch_deck_t_m": 0.06, "arch_voussoirs": 11,
    # 浮觞（漂浮物）过桥所需水面以上净空（沿用 bridge_soffit_clearance_m >= 0.20 判据）
    "clearance_min_m": 0.20,
}
# 竖向展板（R8 新增 2 块，保留 3 座 S1 斜面阅读台）。center = 板中心 (x, y)；face_deg = 板面法向方位角（读者站在法向
# 一侧；0 = 读者在北、90 = 读者在东）；floor_z = 读者站立面；base_z = 石座底；其余高度均自 floor_z 起算。
# 导览板：立在东北静水镜池里（石座落镜池底，高出水面 0.10），正对檐廊第 12–13 柱间——读者从檐廊贯通带侧身退入柱间
# 阅读，不占通行带；板面平面与真实场地同向（读者面南，图上方 = 南）。
# 主题板：r8_theme_board_search.py 在 4 处候选停留空间 × 0.15 m 网格 × 10° 转角中推演（结果
# _out/r8_theme_board_search_v6.json）。二级南臂两段放下板 + 读者后余宽 < 0.90，二级东南转角得分最高但正压桥下
# 来人南转的转角流线，均弃用；定在一级东南袋状空间（池东端 × 第三道跌水池之间）：读者背靠二级挡墙面北，
# 抬头越过 1.30 m 板顶即见东端浮觞出水与第二道跌水落入第三池（站姿）。
DISPLAY_BOARDS = {
    "guide": {"label": "入口导览板", "center": (30.125, 10.385), "face_deg": 0.0, "floor_z": 0.0, "base_z": -0.08,
              "panel_w": 1.20, "panel_z": (0.45, 2.05), "top_z": 2.20, "plinth_top": 0.10},
    "theme": {"label": "南臂主题板", "center": (25.55, 5.567), "face_deg": 180.0, "floor_z": -1.0, "base_z": -1.0,
              "panel_w": 1.00, "panel_z": (0.55, 1.25), "top_z": 1.30, "plinth_top": 0.10},
}
# 读者站位：板面前 reader_d 起、深 reader_depth、宽 reader_w；眼位取站位中心；站姿 / 坐姿（轮椅）眼高
DISPLAY_BOARD_RULES = {"reader_d_m": 0.30, "reader_depth_m": 0.60, "reader_w_m": 1.20,
                       "eye_stand_m": 1.60, "eye_seat_m": 1.20, "passage_min_m": 0.90}

# R12（TK-7Q4M-R12，品丞 12-19：不再保留老师三足樽形态）主展柜 / 主礼器方庭。
# 平面以 C 楼柱廊柱跨为轴：台基东西长 = 一个柱跨 2.60 m，两端正落第 5、6 根柱轴 x 10.40 / 13.00，
# 柜心 x = 11.70（柱跨中线，SiteParameters.zun_x）。y 居南池缘 6.60 与北墙轨槽南缘 8.28 之间（zun_y = 7.45）。
# 竖向：玄武岩（砚石）水下台基顶 = 水面 -0.05；青石台座顶 = 水面 +0.10（与东北镜池导览板石座同为出水 0.10）；
# 暗钢底框 0.05 + 超白玻璃 0.51 + 顶框 0.03，柜顶 -0.66（与浮柜上程柜顶 -0.61 同一层次、略低）。
# 字段为相对值（m）；绝对坐标由 zun_display.main_showcase_parts() 生成。
MAIN_SHOWCASE = {
    "base_l": 2.60, "base_d": 1.00, "base_top_below_water": 0.05,
    "dais_l": 2.20, "dais_d": 0.76, "dais_top_above_water": 0.10,
    "case_l": 1.80, "case_d": 0.60, "frame_base_h": 0.05, "glass_h": 0.51, "frame_top_h": 0.03,
    "frame_w": 0.030, "glass_t": 0.010, "glass_inset": 0.006,
    "podium_l": 0.72, "podium_d": 0.30, "podium_h": 0.08,
    # 方尊抽象体（铸青铜）：自内台面起 (高, 半宽) 方截面，足-腰-腹-颈-口
    "vessel": ((0.00, .095), (.045, .080), (.070, .068), (.150, .104), (.215, .084), (.250, .064), (.340, .118)),
}
# A-A 南北剖切站：池心 = 轨道环路对称轴 x 12.30。R12 起与主展柜心（11.70）脱钩，仍切过主展柜与南臂阅读台 1。
SECTION_AA_X = 12.30

PAVILION_TEMPLATES: Tuple[Tuple[float, float, float, float, float, float], ...] = (
    (0.4, 2.4, 0.8, 2.6, 0.0, 2.8),
    (2.5, 4.3, 0.8, 2.1, 0.0, 2.5),
    (0.4, 1.8, 2.7, 4.3, 0.0, 3.1),
    (2.2, 3.4, 2.2, 3.0, 0.0, 2.4),
    (0.4, 1.4, 4.4, 5.1, 0.0, 2.6),
)


@dataclass(frozen=True)
class CrowdFlowPlan:
    """第一版宏观人流全局联动求解结果：由课间 10 分钟高峰人数联动推导桥、梯、台阶干踏面与亭簇。"""
    enabled: bool
    peak_flow_10min: int
    peak_dwell_demand_raw: float
    peak_dwell_demand_persons: int
    offpeak_dwell_persons: int
    east_bridge_peak_flow_pm: float
    required_bridge_width_m: float
    effective_bridge_width_m: float
    bridge_width_deficit_m: float
    effective_bridge_center_y: float
    bridge_shift_y_m: float
    bridge_capacity_ok: bool
    bridge_stair_risers: int
    base_net_viewing_m2: float
    required_viewing_area_m2: float
    demand_channel_width_b: float
    effective_channel_width_b: float
    tier3_dry_strip_width_m: float
    pavilion_shelter_demand_persons: float
    required_shelter_area_m2: float
    auto_pavilion_count: int
    effective_pavilion_count: int
    actual_pavilion_area_m2: float
    pavilion_capacity_persons: int
    pavilion_shelter_deficit_m2: float
    pavilion_capacity_ok: bool


@dataclass
class SiteParameters:
    """
    从 ABCD楼.dwg 与方案整合书提取的基准几何与可调参数（滑杆对应）。
    所有边界线 E0..E3 与派生要素均从此基准参数同步生成。
    """
    # L1 场地与台阶基准 (ABCD楼.dwg)
    site_length_x: float = 33.60
    site_depth_y: float = 12.70
    colonnade_face_y: float = 10.70
    colonnade_width: float = 2.00
    colonnade_columns: int = 14
    column_spacing: float = 2.60
    south_margin: float = 0.60
    east_margin: float = 0.60
    step_width_south: float = 2.00     # tw
    step_width_east: float = 2.80      # twx
    pool_length_x: float = 24.60       # x3
    pool_south_y: float = 6.60
    total_drop_m: float = 1.50         # 设计标高：三级共降 1.50m (每级 0.50m)，场地平整改造后按此施工
    pool_water_z: float = -1.35
    pool_bottom_z: float = -1.50

    # L2 曲水参数
    channel_width_b: float = 2.00      # 2.0m 为整级踏面即水面；0.6~1.2m 为窄渠+干踏面
    channel_depth_h: float = 0.15
    weir_width_bw: float = 2.00  # R10 两颊净宽，堰顶在 216 m³/h 反算
    curved_banks: bool = True
    bank_projection_m: float = .82
    pump_flow_m3s: float = 0.06        # 约 216 m3/h
    pump_efficiency: float = 0.65
    cascade_center_y: float = 8.55

    # R10 运行控制，设计假设，待现场 Leq 和样板标定。额定断面仍用 pump_flow_m3s。
    environment_noise_dba: float = 59.0
    tooth_plate_enabled: bool = True
    tooth_gain_db: float = 1.0
    water_ref_dba: float = 58.2
    mic_energy_k: float = 1.0
    pump_hysteresis_db: float = .6
    min_dwell_min: int = 10
    switches_per_hour: int = 6

    # L3 循环展柜参数
    rail_length_m: float = 22.80       # 水池内水平轨道段（避开两端进出水口）
    rail_wall_y: float = 10.70         # 贴北墙安装
    height_up_m: float = 0.55          # 上轨展柜中心离水面高度
    depth_down_m: float = 0.50         # 下轨沉入水面以下深度
    arm_length_m: float = 2.05         # 水平支撑臂长 (2.05 => y = 8.65 居中)
    showcase_spacing_m: float = 2.50   # sp
    showcase_speed_mps: float = 0.04   # v (m/s)
    showcase_width_x: float = 0.80
    showcase_depth_y: float = 0.44
    showcase_height_z: float = 0.34
    showcase_small: Tuple[float, float] = (.60, .26)
    showcase_large: Tuple[float, float] = (1.04, .38)
    # R12 主展柜心（字段名沿用 zun_* 以兼容既有接口；已不是三足樽，见 MAIN_SHOWCASE）
    zun_x: float = 11.70
    zun_y: float = 7.45
    pool_trench_depth_m: float = 0.00  # 池底平整重做时沿北墙下轨投影加设的轨槽深度
    # R11 L 型支架：滑车/导轨/链轮罩中心相对展柜中心整体下移的垂距（展柜轨迹不变）
    bracket_drop_m: float = 0.72

    # L4 地面要素参数
    boards_south_count: int = 2
    boards_east_count: int = 1
    board_length_m: float = 1.60
    board_height_m: float = 1.25
    pavilion_count: int = 4
    bridge_center_x: float = 31.60     # 东跨桥中心 X (净跨 2.8m + 两端各搭 0.5m => x 29.7~33.5)
    bridge_center_y: float = 6.70      # 位于跌水 (y>=7.55) 南侧，东西向跨越东臂水渠落入二级观赏区
    bridge_span_x_m: float = 3.80      # 东西总跨度 (2.8m 净跨 + 2×0.5m 搭接)
    bridge_width_m: float = 1.40       # 南北桥宽
    bridge_thickness_m: float = 0.20
    bridge_deck_z: float = 0.40        # +0.40m 微拱跨桥保证底面离 0.00 水面 >= 0.20m；若设为 0.00 则触发净空告警

    items_per_showcase: int = 1
    ne_basin_enabled: bool = True
    ne_basin_south_y: float = 9.65
    ne_basin_bottom_z: float = -0.08
    ne_basin_water_z: float = 0.00

    # L0 宏观人流主控与场景假设（第一版全局联动：165 人/10min 时与 V2-A 基线完全重合）
    peak_flow_10min: int = 165
    crowd_coupling_enabled: bool = True
    east_entry_share: float = 0.45
    dwell_share: float = 0.72
    peak_dwell_sec: float = 240.0
    peak_burst_factor: float = 2.0
    bridge_unit_flow_pmm: float = 20.0
    bridge_edge_buffer_m: float = 0.60
    bridge_max_width_m: float = 1.80
    bridge_north_limit_y: float = 7.45
    bridge_south_limit_y: float = 5.65
    target_viewing_m2_per_person: float = 1.00
    min_channel_width_b: float = 0.80
    pavilion_shelter_share: float = 0.12
    pavilion_area_per_person_m2: float = 0.75
    # R5：西侧三站升降平台开关；展示元素方案（见 LECTERN_SCHEMES）
    west_lift_enabled: bool = True
    lectern_scheme: str = "S1"
    # R8：竹铺装位置（BAMBOO_PAVING_SITES 子集）/ 东桥形式（EAST_BRIDGE_STYLES）/ 竖向展板开关
    bamboo_paving_sites: Tuple[str, ...] = ("pavilion_1",)
    # R10b 定案（12-14）：浅石拱 + 全长 1.10 石栏。桥面 +0.40 锁定，拱脚落 +0.05 压顶，东岸侧水面净空
    # 实测最低 0.062 m（低于 0.20 m 基准，属品丞取舍后现状）；beam / low_span 保留为回溯对照项。
    east_bridge_style: str = "arch"
    east_bridge_rail: str = "full"  # low_span 为 R8 回溯对比，规范适用性待报审核定
    display_boards_enabled: bool = True

    def validate(self) -> None:
        if self.site_length_x <= 0 or self.site_depth_y <= 0:
            raise ValueError("Site dimensions must be positive.")
        if not (0.4 <= self.channel_width_b <= self.step_width_south):
            raise ValueError("channel_width_b must stay within [0.4, step_width_south].")
        if not math.isfinite(self.environment_noise_dba) or not (0 < self.mic_energy_k <= 10):
            raise ValueError("Invalid acoustic input")
        if min(self.min_dwell_min, self.switches_per_hour) < 1 or self.pump_hysteresis_db < 0:
            raise ValueError("Invalid pump timer / dead band")
        if not 0 <= self.bank_projection_m <= 1.:
            raise ValueError("Bank projection must be in [0, 1] m.")
        if self.showcase_speed_mps <= 0 or self.showcase_spacing_m <= 0:
            raise ValueError("Showcase speed and spacing must be positive.")
        if not (0.0 <= self.bracket_drop_m <= 1.5):
            raise ValueError("bracket_drop_m must be in [0, 1.5] m.")
        if self.peak_flow_10min <= 0:
            raise ValueError("peak_flow_10min must be positive.")
        if not (0.0 < self.east_entry_share <= 1.0):
            raise ValueError("east_entry_share must be in (0, 1].")
        if not (0.0 < self.dwell_share <= 1.0):
            raise ValueError("dwell_share must be in (0, 1].")
        if self.lectern_scheme not in LECTERN_SCHEMES:
            raise ValueError("lectern_scheme must be one of %s." % (LECTERN_SCHEMES,))
        if any(s not in BAMBOO_PAVING_SITES for s in self.bamboo_paving_sites):
            raise ValueError("bamboo_paving_sites must be a subset of %s." % (BAMBOO_PAVING_SITES,))
        if self.east_bridge_rail not in ("full", "low_span"):
            raise ValueError("east_bridge_rail must be 'full' or 'low_span'.")
        if self.east_bridge_style not in EAST_BRIDGE_STYLES:
            raise ValueError("east_bridge_style must be one of %s." % (EAST_BRIDGE_STYLES,))
        if self.peak_dwell_sec <= 0 or self.peak_burst_factor <= 0:
            raise ValueError("peak_dwell_sec and peak_burst_factor must be positive.")
        if self.bridge_unit_flow_pmm <= 0 or self.target_viewing_m2_per_person <= 0:
            raise ValueError("bridge_unit_flow_pmm and target_viewing_m2_per_person must be positive.")
        if not (0.4 <= self.min_channel_width_b <= self.step_width_south):
            raise ValueError("min_channel_width_b must stay within [0.4, step_width_south].")
        if self.pavilion_area_per_person_m2 <= 0 or not (0.0 < self.pavilion_shelter_share <= 1.0):
            raise ValueError("pavilion shelter parameters must be valid.")

    def resolve_crowd_flow(self) -> CrowdFlowPlan:
        return resolve_crowd_flow(self)


class SiteGeometryBuilder:
    """L1 场地几何与互不重叠八分区账本生成器。"""

    def __init__(self, params: SiteParameters):
        self.p = params
        self.p.validate()

    def get_step_polylines(self) -> Dict[str, Tuple[Point2D, Point2D, Point2D]]:
        """
        生成三级台阶 L 形折线 E3..E0（每条为 西端南点 -> 东折点B -> 东端北点）。
        完全由基准参数派生，保持参数化联动。
        """
        p = self.p
        y_col = p.colonnade_face_y
        tw = p.step_width_south
        twx = p.step_width_east
        x3 = p.pool_length_x
        y3 = p.pool_south_y

        e3 = ((0.0, y3), (x3, y3), (x3, y_col))
        e2 = ((tw, y3 - tw), (x3 + twx, y3 - tw), (x3 + twx, y_col))
        e1 = ((2.0 * tw, y3 - 2.0 * tw), (x3 + 2.0 * twx, y3 - 2.0 * tw), (x3 + 2.0 * twx, y_col))
        e0 = ((3.0 * tw, y3 - 3.0 * tw), (x3 + 3.0 * twx, y3 - 3.0 * tw), (x3 + 3.0 * twx, y_col))
        return {"E3": e3, "E2": e2, "E1": e1, "E0": e0}

    def get_weir_x_positions(self) -> List[float]:
        """三道堰位置由 E1/E2/E3 东臂 X 坐标自动生成 (30.2, 27.4, 24.6)。"""
        lines = self.get_step_polylines()
        return [lines["E1"][1][0], lines["E2"][1][0], lines["E3"][1][0]]

    def build_zones(self) -> List[ZonePolygon]:
        """构建八大互不重叠分区，精确覆盖 33.6 x 12.7 = 426.72 m2。"""
        p = self.p
        lines = self.get_step_polylines()
        e3, e2, e1, e0 = lines["E3"], lines["E2"], lines["E1"], lines["E0"]

        step_drop = p.total_drop_m / 3.0
        z_t3 = 0.0
        z_t2 = -step_drop
        z_t1 = -2.0 * step_drop

        return [
            ZonePolygon(
                key="pool",
                name="水池展示区",
                category="water_display",
                vertices_xy=(
                    (0.0, e3[0][1]),
                    (e3[1][0], e3[1][1]),
                    (e3[2][0], e3[2][1]),
                    (0.0, p.colonnade_face_y),
                ),
                elevation_z=p.pool_water_z,
                description="既有水池及循环展柜展陈区",
            ),
            ZonePolygon(
                key="tier3_channel",
                name="第三级台阶（曲水明渠）",
                category="water_display",
                vertices_xy=(e0[0], e0[1], e0[2], e1[2], e1[1], e1[0]),
                elevation_z=z_t3,
                description="整级踏面改造为曲水明渠 (b < tw 时包含内侧干踏边)",
            ),
            ZonePolygon(
                key="tier2_view",
                name="第二级台阶（观赏区）",
                category="viewing",
                vertices_xy=(e1[0], e1[1], e1[2], e2[2], e2[1], e2[0]),
                elevation_z=z_t2,
                description="站立观展区（不设固定座椅）",
            ),
            ZonePolygon(
                key="tier1_view",
                name="第一级台阶（观赏区）",
                category="viewing",
                vertices_xy=(e2[0], e2[1], e2[2], e3[2], e3[1], e3[0]),
                elevation_z=z_t1,
                description="临池站立观展区（近水与跌水观赏面）",
            ),
            ZonePolygon(
                key="colonnade",
                name="北侧檐廊",
                category="circulation",
                vertices_xy=(
                    (0.0, p.colonnade_face_y),
                    (p.site_length_x, p.colonnade_face_y),
                    (p.site_length_x, p.site_depth_y),
                    (0.0, p.site_depth_y),
                ),
                elevation_z=0.0,
                description="C楼南侧檐廊主通行与到达带 (14根柱, 柱距2.6m)",
            ),
            ZonePolygon(
                key="south_edge",
                name="南边缘带",
                category="edge_facility",
                vertices_xy=(
                    (0.0, 0.0),
                    (p.site_length_x, 0.0),
                    (p.site_length_x, p.south_margin),
                    (0.0, p.south_margin),
                ),
                elevation_z=0.0,
                description="南侧排水沟与临边安全收边带",
            ),
            ZonePolygon(
                key="east_edge",
                name="东边缘带",
                category="edge_facility",
                vertices_xy=(
                    (e0[2][0], p.south_margin),
                    (p.site_length_x, p.south_margin),
                    (p.site_length_x, p.colonnade_face_y),
                    (e0[2][0], p.colonnade_face_y),
                ),
                elevation_z=0.0,
                description="东侧排水与石桥东端搭接边缘带",
            ),
            ZonePolygon(
                key="sw_corner",
                name="西南角台阶端部（亭簇与泵房）",
                category="edge_facility",
                vertices_xy=((0.0, p.south_margin), e0[0], e3[0]),
                elevation_z=0.0,
                description="遮挡亭簇、西侧直跑楼梯顶平台与地下回水泵房检修区",
            ),
        ]

    def compute_space_ledger(self) -> Dict[str, float]:
        """计算任务书要求的严格互斥面积账本，并校验总面积守恒与无重叠。"""
        zones = self.build_zones()
        p = self.p
        area_map = {z.key: round(z.area_m2, 4) for z in zones}
        total_zones = sum(z.area_m2 for z in zones)
        gross_box = p.site_length_x * p.site_depth_y

        plan = p.resolve_crowd_flow()
        eff_channel_width = plan.effective_channel_width_b
        channel_visible_run = 27.0 + 8.0
        if eff_channel_width < p.step_width_south:
            dry_strip_area = max(0.0, (p.step_width_south - eff_channel_width) * channel_visible_run)
            dry_strip_area = min(dry_strip_area, area_map["tier3_channel"] * 0.85)
            channel_water_area = area_map["tier3_channel"] - dry_strip_area
        else:
            dry_strip_area = 0.0
            channel_water_area = area_map["tier3_channel"]

        banks = channel_banks.survey(p, eff_channel_width)
        channel_water_area -= banks["stone_area_m2"]
        viewing_area = area_map["tier1_view"] + area_map["tier2_view"] + dry_strip_area
        circulation_area = area_map["colonnade"]
        water_display_area = area_map["pool"] + channel_water_area + banks["stone_area_m2"]
        fixed_facility_area = area_map["south_edge"] + area_map["east_edge"] + area_map["sw_corner"]

        ground = GroundElementsModel(p)
        viewing_zones = [zone for zone in zones if zone.category == "viewing"]
        west_stair = ground.build_west_stair_segments()
        fixed = ground.fixed_viewing_occupiers()
        lift = ground.build_west_lift()
        lecterns = ground.build_lecterns()
        stairs = ground.build_east_bridge_stairs()
        basin = ground.build_ne_mirror_basin()
        basin_elements = [basin] if p.ne_basin_enabled else []
        occupied_viewing = self._occupied_zone_area(viewing_zones, fixed + stairs + basin_elements)
        net_viewing = round(viewing_area - occupied_viewing, 2)

        return {
            "west_stair_occupied_viewing_m2": round(self._occupied_zone_area(viewing_zones, west_stair), 2),
            "west_lift_occupied_viewing_m2": round(self._occupied_zone_area(viewing_zones, [lift] if lift else []), 2),
            "lectern_occupied_viewing_m2": round(self._occupied_zone_area(viewing_zones, lecterns), 2),
            "bridge_stair_occupied_m2": round(self._occupied_zone_area(
                [zone for zone in viewing_zones if zone.key == "tier2_view"], stairs), 2),
            "ne_basin_area_m2": round((basin.xmax - basin.xmin) * (basin.ymax - basin.ymin), 2) if p.ne_basin_enabled else 0.0,
            "ne_basin_occupied_viewing_m2": round(self._occupied_zone_area(viewing_zones, basin_elements), 2),
            "net_walkable_viewing_m2": net_viewing,
            "net_standing_capacity_05": int(net_viewing / 0.5),
            "gross_site_area_m2": round(gross_box, 2),
            "sum_of_8_zones_m2": round(total_zones, 2),
            "ledger_error_m2": round(abs(gross_box - total_zones), 6),
            "pool_area_m2": round(area_map["pool"], 2),
            "tier3_total_m2": round(area_map["tier3_channel"], 2),
            "channel_water_area_m2": round(channel_water_area, 2),
            "tier3_dry_edge_m2": round(dry_strip_area, 2),
            "tier2_view_m2": round(area_map["tier2_view"], 2),
            "tier1_view_m2": round(area_map["tier1_view"], 2),
            "colonnade_circulation_m2": round(circulation_area, 2),
            "south_edge_m2": round(area_map["south_edge"], 2),
            "east_edge_m2": round(area_map["east_edge"], 2),
            "sw_corner_m2": round(area_map["sw_corner"], 2),
            "total_viewing_area_m2": round(viewing_area, 2),
            "total_water_display_area_m2": round(water_display_area, 2),
            "total_fixed_edge_area_m2": round(fixed_facility_area, 2),
            "standing_capacity_dense_04": int(viewing_area / 0.4),
            "standing_capacity_normal_05": int(viewing_area / 0.5),
            "standing_capacity_comfort_07": int(viewing_area / 0.7),
            "channel_visible_run_m": round(channel_visible_run + banks["extra_m"], 3),
            "stone_area_m2": round(banks["stone_area_m2"], 3),
            "effective_channel_width_b": round(eff_channel_width, 3),
            "tier3_dry_strip_width_m": round(plan.tier3_dry_strip_width_m, 3),
        }


    @staticmethod
    def _occupied_zone_area(zones: List[ZonePolygon], elements: List["GroundElementSpec"]) -> float:
        """将投影并集分成互斥矩形，再裁剪八区多边形，避免包络或重叠重复扣除。"""
        if not elements:
            return 0.0
        x_edges = sorted({edge for element in elements for edge in (element.xmin, element.xmax)})
        y_edges = sorted({edge for element in elements for edge in (element.ymin, element.ymax)})
        occupied_area = 0.0
        for xmin, xmax in zip(x_edges, x_edges[1:]):
            for ymin, ymax in zip(y_edges, y_edges[1:]):
                center_x, center_y = (xmin + xmax) / 2.0, (ymin + ymax) / 2.0
                if not any(element.xmin <= center_x <= element.xmax and
                           element.ymin <= center_y <= element.ymax for element in elements):
                    continue
                for zone in zones:
                    vertices = list(zone.vertices_xy)
                    for axis, boundary, keep_above in ((0, xmin, True), (0, xmax, False),
                                                       (1, ymin, True), (1, ymax, False)):
                        clipped = []
                        for start, end in zip(vertices, vertices[1:] + vertices[:1]):
                            start_inside = start[axis] >= boundary if keep_above else start[axis] <= boundary
                            end_inside = end[axis] >= boundary if keep_above else end[axis] <= boundary
                            if start_inside != end_inside:
                                fraction = (boundary - start[axis]) / (end[axis] - start[axis])
                                clipped.append(tuple(start[index] + fraction * (end[index] - start[index])
                                                     for index in range(2)))
                            if end_inside:
                                clipped.append(end)
                        vertices = clipped
                    occupied_area += ZonePolygon("clip", "clip", zone.category, tuple(vertices), 0.0).area_m2
        return occupied_area


class WaterLoopModel:
    """L2 曲水回路水力学与路径分段模型 (①→②→③→④→⑤→①)。"""

    def __init__(self, params: SiteParameters, site_builder: SiteGeometryBuilder):
        self.p = params
        self.site = site_builder

    def get_waypoints(self) -> Dict[str, Point3D]:
        p = self.p
        return {
            "P1": Point3D(6.0, 0.6, 0.0),
            "P2": Point3D(33.0, 0.6, 0.0),
            "P3": Point3D(33.0, 8.6, 0.0),
            "P4": Point3D(p.pool_length_x, 8.5, p.pool_water_z),
            "P5": Point3D(0.4, 9.5, p.pool_water_z),
        }

    def get_hidden_return_polyline(self) -> List[Point3D]:
        """⑤→① 隐藏暗道与地下泵房折线路径（穿西南角亭簇之下）。"""
        pts = self.get_waypoints()
        p5 = pts["P5"]
        p1 = pts["P1"]
        pump_room = Point3D(1.8, 3.2, self.p.pool_bottom_z - 0.35)
        riser_shaft = Point3D(4.6, 1.2, -0.45)
        # 原斜管横切西弯；⑤垂直下引，过轨槽后再接泵房，DN250 含外半径校核。
        trench_floor = self.p.pool_bottom_z - self.p.pool_trench_depth_m
        z_under = trench_floor - .50
        if self.p.pool_trench_depth_m > 0:
            # R11：槽深 1.26 m 时斜管上坡更陡，在轨槽南沿处管顶会抬进 0.15 m 垫层。
            # 取二者较低者，使管顶在整个轨槽投影内低于垫层底 >= 0.05 m（R10 的 0.65 m 槽仍由 -0.50 控制）。
            y_edge = ShowcaseTrackModel(self.p).trench_south_y
            f = (p5.y - y_edge) / (p5.y - pump_room.y)
            crown_limit = trench_floor - .15 - .05 - .125
            z_under = min(z_under, (crown_limit - f * pump_room.z) / (1. - f))
        under_trench = Point3D(p5.x, p5.y, z_under)
        return [p5, under_trench, pump_room, riser_shaft, p1]

    def plan_axis(self):
        """沿过水断面中心标示真实路径，区别于边界控制桩。"""
        p = self.p
        b = p.resolve_crowd_flow().effective_channel_width_b
        axis = channel_banks.profiles(p, b)[2]
        return [Point3D(x, y, 0.) for x, y in axis] + [
            Point3D(33.-b/2, p.cascade_center_y, 0.),
            self.get_waypoints()["P4"], self.get_waypoints()["P5"]]

    def _geometry_check(self, b, banks, pipe_length, weir_head):
        """按平面净水域核对。与历轮沿边桩号、跌水等效深度预算分列，避免转角重计。

        忽略建模退缝、渠底暗带和渠首消能小件。用堰前深与全程最高水位
        给出流经时间区间。未计波浪、降雨、阀门瞬态或堰后局部回水。
        """
        p = self.p
        axis = self.plan_axis()
        centreline = sum(math.hypot(t.x-s.x, t.y-s.y) for s, t in zip(axis, axis[1:]))
        reach_area = (27. + banks["approach_m"])*b - banks["stone_area_m2"]
        # 三池从唇座上游 120 mm 到前一座的下游 80 mm；第 1 池东端贴外岸。
        count = len(self.site.get_weir_x_positions())
        basin_area = (count*(p.step_width_east-.12)-(count-1)*.08)*p.weir_width_bw
        film_area = sum(.12 + dx for dx in channel_banks.LIP_OFFSETS_M)*p.weir_width_bw
        low = reach_area*banks["flow_depth_m"]
        high = low + reach_area*banks["head_rise_m"]
        basin = basin_area*banks["flow_depth_m"] + film_area*weir_head
        # 不利情形包含全段抬水、挑唇水膜及整条 DN250 暗管回空。
        conservative = ((reach_area+basin_area+film_area)*weir_head
                        + high-low + math.pi*.125**2*pipe_length)
        return {
            "plan_axis_m": round(centreline, 3),
            "plan_visible_pct": round(100*centreline/(centreline+pipe_length), 3),
            "channel_m2": round(reach_area, 3),
            "basins_m2": round(basin_area, 3),
            "lip_films_m2": round(film_area, 3),
            "channel_m3_range": [round(v, 3) for v in (low, high)],
            "basins_with_films_m3": round(basin, 3),
            "channel_s_range": [round(v/p.pump_flow_m3s, 2) for v in (low, high)],
            "drainback_upper_m3": round(conservative, 3),
        }

    def evaluate_hydraulics(self) -> Dict[str, object]:
        p = self.p
        pts = self.get_waypoints()
        g = 9.81
        rho = 1000.0

        l_12 = pts["P1"].distance_to(pts["P2"])
        l_23 = pts["P2"].distance_to(pts["P3"])
        l_34 = math.hypot(pts["P4"].x - pts["P3"].x, pts["P4"].y - pts["P3"].y)
        l_45 = math.hypot(pts["P5"].x - pts["P4"].x, pts["P5"].y - pts["P4"].y)

        ret_poly = self.get_hidden_return_polyline()
        l_51 = sum(ret_poly[i].distance_to(ret_poly[i + 1]) for i in range(len(ret_poly) - 1))

        plan = p.resolve_crowd_flow()
        b = plan.effective_channel_width_b

        cd = 0.62
        weir_coeff = (2.0 / 3.0) * cd * math.sqrt(2.0 * g) * p.weir_width_bw
        weir_head_m = (p.pump_flow_m3s / max(1e-6, weir_coeff)) ** (2.0 / 3.0)
        banks = channel_banks.open_channel(p, b, p.pump_flow_m3s, weir_head_m)
        l_12 += banks["extra_m"]
        v_channel = banks["channel_velocity_mps"]
        v_cascade = max(v_channel, math.sqrt(2.0 * g * 0.15) * 0.45)

        pool_width_y = p.colonnade_face_y - p.pool_south_y
        pool_water_depth = max(0.05, p.pool_water_z - p.pool_bottom_z)
        area_pool = pool_width_y * pool_water_depth
        v_pool = p.pump_flow_m3s / max(1e-6, area_pool)

        pipe_d = 0.25
        area_pipe = math.pi * (pipe_d * 0.5) ** 2
        v_pipe = p.pump_flow_m3s / area_pipe

        t_12 = banks["south_time_s"]
        t_23 = banks["east_time_s"]
        t_34 = l_34 / v_cascade
        t_45 = l_45 / v_pool
        t_51 = l_51 / v_pipe
        t_visible = t_12 + t_23 + t_34 + t_45

        f_friction = 0.022
        head_loss_m = (f_friction * (l_51 / pipe_d) + 2.5) * (v_pipe ** 2) / (2.0 * g)
        static_lift_m = abs(p.pool_water_z)
        total_head_m = static_lift_m + head_loss_m + banks["head_z"]
        pump_power_kw = (rho * g * p.pump_flow_m3s * total_head_m) / (1000.0 * p.pump_efficiency)

        vol_channel = (t_12 + t_23) * p.pump_flow_m3s
        # 旧账本按 0.22 m 等效深度包络设备用水。净池水深见 geometry_check。
        vol_cascade_basins = l_34 * p.weir_width_bw * 0.22
        vol_pool = (p.pool_length_x * pool_width_y) * pool_water_depth
        vol_pipe = l_51 * area_pipe
        total_water_vol = vol_channel + vol_cascade_basins + vol_pool + vol_pipe

        visible_len = l_12 + l_23 + l_34 + l_45
        total_len = visible_len + l_51
        cascade_slope_pct = (abs(p.pool_water_z) / max(1e-6, l_34)) * 100.0

        return {
            "banks": banks,
            "nappes": channel_banks.nappes(p, banks, self.site.get_weir_x_positions(), weir_head_m),
            "geometry_check": self._geometry_check(b, banks, l_51, weir_head_m),
            "channel_time_s": round(t_12 + t_23, 2),
            "channel_volume_m3": round(vol_channel, 3),
            "seg_12_south_m": round(l_12, 2),
            "seg_23_east_m": round(l_23, 2),
            "seg_34_cascade_m": round(l_34, 2),
            "seg_45_pool_m": round(l_45, 2),
            "visible_length_m": round(visible_len, 2),
            "hidden_length_m": round(l_51, 2),
            "total_loop_length_m": round(total_len, 2),
            "visible_ratio_pct": round((visible_len / total_len) * 100.0, 2),
            "hidden_ratio_pct": round((l_51 / total_len) * 100.0, 2),
            "cascade_slope_pct": round(cascade_slope_pct, 2),
            "weir_nappe_head_mm": round(weir_head_m * 1000.0, 1),
            "v_channel_mps": round(v_channel, 3),
            "v_pool_mps": round(v_pool, 3),
            "v_pipe_mps": round(v_pipe, 3),
            "visible_cycle_min": round(t_visible / 60.0, 2),
            "total_cycle_min": round((t_visible + t_51) / 60.0, 2),
            "flow_m3h": round(p.pump_flow_m3s * 3600.0, 1),
            "total_head_m": round(total_head_m, 3),
            "pump_power_kw": round(pump_power_kw, 3),
            "system_water_volume_m3": round(total_water_vol, 2),
        }


@dataclass(frozen=True)
class ShowcasePose:
    index: int
    s_m: float
    center: Point3D
    phase: str  # "upper_drift" | "east_ascent" | "west_descent" | "submerged_return"
    is_visible: bool
    grade: str
    size: Tuple[float, float, float]


class ShowcaseTrackModel:
    """
    L3 循环展柜轨道模型：XZ 平面贴北墙 (y=10.7) 闭合跑道形环路 + 316L L 型支架。
    展柜中心环路（z_center ± turn_radius）不变：上程贴近水面东→西漂移（与曲水同向），
    下程水下隐藏西→东回程。R11 起导轨、链轮转向罩与墙面滑车整圈下移 bracket_drop_m，
    展柜全程水平平移，故滑车中心恒为 z_rail(s) = z_case(s) - bracket_drop_m，
    由水下水平臂 + 穿水立臂组成的 L 型支架托住展柜底板。
    """

    # 构件断面（m），detailed_3d_model / 校核 / 出图共用。
    RAIL_HALF_H = 0.06          # 槽钢导轨半高（翼缘外皮）
    CARRIAGE_HALF_X = 0.14      # 墙面滑车半长
    CARRIAGE_HALF_H = 0.08      # 墙面滑车半高
    # R12：滑车整体南移 20 mm（厚 80 mm 不变），北面到北衬板内皮留 30 mm 运行 / 检修净空（R11 为 10 mm）
    CARRIAGE_Y = (0.11, 0.03)   # 滑车南/北面距导轨背板 wall_back_y 的距离
    HOUSING_PAD = 0.08          # 链轮罩外缘超出轨道半径
    HOUSING_INSET = 0.06        # 链轮罩内缘缩进轨道半径
    HOUSING_DEPTH_Y = 0.14
    ARM_HALF_W = 0.018          # L 型支架断面宽 36 mm（x）
    ARM_HALF_H = 0.03           # 水平臂断面高 60 mm（z）
    POST_HALF_Y = 0.04          # 立臂断面 80 mm（y），居中于展柜中心
    CASE_FLOOR_ALLOWANCE = 0.08  # 槽底淤积 / 施工偏差预留（沿用 R8 展柜口径）

    def __init__(self, params: SiteParameters):
        self.p = params

    @property
    def turn_radius_m(self) -> float:
        return 0.5 * (self.p.height_up_m + self.p.depth_down_m)

    @property
    def straight_span_m(self) -> float:
        return max(1.0, self.p.rail_length_m - 2.0 * self.turn_radius_m)

    @property
    def x_center(self) -> float:
        return 0.5 * self.p.pool_length_x

    @property
    def z_center(self) -> float:
        return self.p.pool_water_z + 0.5 * (self.p.height_up_m - self.p.depth_down_m)

    @property
    def bracket_drop_m(self) -> float:
        return self.p.bracket_drop_m

    @property
    def rail_z_center(self) -> float:
        """导轨环路中心高程 = 展柜环路中心 - 支架垂距（-2.045 m）。"""
        return self.z_center - self.bracket_drop_m

    @property
    def rail_z_up(self) -> float:
        return self.rail_z_center + self.turn_radius_m

    @property
    def rail_z_down(self) -> float:
        return self.rail_z_center - self.turn_radius_m

    @property
    def wall_back_y(self) -> float:
        """导轨背板止于轨槽北衬板内皮。"""
        return self.p.rail_wall_y - 0.04

    @property
    def trench_floor_z(self) -> float:
        return self.p.pool_bottom_z - self.p.pool_trench_depth_m

    @property
    def rail_hardware_top_z(self) -> float:
        """导轨翼缘、上程滑车、链轮罩外缘与水平臂的最高点（-1.44 m）。"""
        r = self.turn_radius_m
        return max(self.rail_z_up + self.RAIL_HALF_H, self.rail_z_up + self.CARRIAGE_HALF_H,
                   self.rail_z_center + r + self.HOUSING_PAD, self.rail_z_up + self.ARM_HALF_H)

    @property
    def rail_hardware_bottom_z(self) -> float:
        """下程滑车、链轮罩外缘与水平臂的最低点（-2.65 m）。"""
        r = self.turn_radius_m
        return min(self.rail_z_down - self.RAIL_HALF_H, self.rail_z_down - self.CARRIAGE_HALF_H,
                   self.rail_z_center - r - self.HOUSING_PAD, self.rail_z_down - self.ARM_HALF_H)

    def rail_point(self, case_center: Point3D) -> Point3D:
        """展柜中心 -> 对应滑车（导轨中心线）点。"""
        return Point3D(case_center.x, self.p.rail_wall_y, case_center.z - self.bracket_drop_m)

    def bracket_boxes(self, pose: "ShowcasePose") -> Dict[str, Tuple[float, float, float, float, float, float]]:
        """单座展柜的墙面滑车与 L 型支架（水平臂 + 立臂），(x0, x1, y0, y1, z0, z1)。

        三件只相贴不相嵌：水平臂北端贴滑车南面，立臂下端贴水平臂顶面，
        上端止于该柜底板下表面 z0 = ctr.z - sh/2（S/M/L 自适应）。
        """
        ctr = pose.center
        zr = ctr.z - self.bracket_drop_m
        yw = self.wall_back_y
        y_car = yw - self.CARRIAGE_Y[0]
        z_case_bot = ctr.z - 0.5 * pose.size[2]
        return {
            "WallCarriage": (ctr.x - self.CARRIAGE_HALF_X, ctr.x + self.CARRIAGE_HALF_X,
                             y_car, yw - self.CARRIAGE_Y[1],
                             zr - self.CARRIAGE_HALF_H, zr + self.CARRIAGE_HALF_H),
            "LBracket_Arm_36x60": (ctr.x - self.ARM_HALF_W, ctr.x + self.ARM_HALF_W,
                                   ctr.y - self.POST_HALF_Y, y_car,
                                   zr - self.ARM_HALF_H, zr + self.ARM_HALF_H),
            "LBracket_Post_36x80": (ctr.x - self.ARM_HALF_W, ctr.x + self.ARM_HALF_W,
                                    ctr.y - self.POST_HALF_Y, ctr.y + self.POST_HALF_Y,
                                    zr + self.ARM_HALF_H, z_case_bot),
        }

    @property
    def showcase_y(self) -> float:
        return self.p.rail_wall_y - self.p.arm_length_m

    @property
    def trench_south_y(self) -> float:
        """北墙水下轨槽南边界 Y（留出半柜深与施工余量，约 8.28 m）。"""
        return round(self.showcase_y - 0.5 * self.p.showcase_depth_y - 0.15, 3)

    @property
    def perimeter_m(self) -> float:
        return 2.0 * self.straight_span_m + 2.0 * math.pi * self.turn_radius_m

    def get_showcase_count(self) -> int:
        return max(1, int(round(self.perimeter_m / self.p.showcase_spacing_m)))

    def case_size(self, grade):
        """同深、始终水平。保留旧宽高字段作为 M 柜规格。"""
        p = self.p
        w, h = {"S": p.showcase_small, "M": (p.showcase_width_x, p.showcase_height_z),
                "L": p.showcase_large}[grade]
        return w, p.showcase_depth_y, h

    def sample_pose_at_s(self, s_m: float) -> Tuple[Point3D, str]:
        """沿闭合环路弧长 s 求三维中心坐标（上轨东→西，西弧下潜，下轨西→东，东弧上浮）。"""
        perim = self.perimeter_m
        s = s_m % perim
        half_l = 0.5 * self.straight_span_m
        r = self.turn_radius_m
        yc = self.showcase_y
        xc = self.x_center
        zc = self.z_center

        s1 = self.straight_span_m
        s2 = s1 + math.pi * r
        s3 = s2 + self.straight_span_m

        if s < s1:
            x = (xc + half_l) - s
            z = zc + r
            return Point3D(x, yc, z), "upper_drift"
        if s < s2:
            theta = 0.5 * math.pi + (s - s1) / max(1e-9, r)
            x = (xc - half_l) + r * math.cos(theta)
            z = zc + r * math.sin(theta)
            return Point3D(x, yc, z), "west_descent"
        if s < s3:
            x = (xc - half_l) + (s - s2)
            z = zc - r
            return Point3D(x, yc, z), "submerged_return"
        theta = -0.5 * math.pi + (s - s3) / max(1e-9, r)
        x = (xc + half_l) + r * math.cos(theta)
        z = zc + r * math.sin(theta)
        return Point3D(x, yc, z), "east_ascent"

    def get_all_poses(self, time_sec: float = 0.0) -> List[ShowcasePose]:
        n = self.get_showcase_count()
        perim = self.perimeter_m
        step_s = perim / n
        shift = self.p.showcase_speed_mps * time_sec
        poses: List[ShowcasePose] = []
        for idx in range(n):
            s = (idx * step_s + shift) % perim
            pt, phase = self.sample_pose_at_s(s)
            grade = "MSML"[idx % 4]
            size = self.case_size(grade)
            is_vis = pt.z + .5 * size[2] > self.p.pool_water_z
            poses.append(ShowcasePose(idx, s, pt, phase, is_vis, grade, size))
        return poses

    def get_track_polyline(self, arc_segments: int = 16) -> List[Point3D]:
        """贴北墙 y = rail_wall_y 的水下导轨中心线闭合采样点（含回到起点的闭合点）。

        R11 起为真实导轨 / 滑车中心线（rail_z_center ± r），不再是展柜中心环路；
        展柜中心环路用 get_case_polyline()。
        """
        return self._loop_polyline(self.rail_z_center, self.p.rail_wall_y, arc_segments)

    def get_case_polyline(self, arc_segments: int = 16) -> List[Point3D]:
        """展柜中心环路（y = showcase_y），用于图示展柜轨迹。"""
        return self._loop_polyline(self.z_center, self.showcase_y, arc_segments)

    def _loop_polyline(self, zc: float, yw: float, arc_segments: int) -> List[Point3D]:
        half_l = 0.5 * self.straight_span_m
        r = self.turn_radius_m
        xc = self.x_center
        pts: List[Point3D] = [
            Point3D(xc + half_l, yw, zc + r),
            Point3D(xc - half_l, yw, zc + r),
        ]
        for k in range(1, arc_segments):
            theta = 0.5 * math.pi + math.pi * (k / arc_segments)
            pts.append(Point3D((xc - half_l) + r * math.cos(theta), yw, zc + r * math.sin(theta)))
        pts.append(Point3D(xc - half_l, yw, zc - r))
        pts.append(Point3D(xc + half_l, yw, zc - r))
        for k in range(1, arc_segments):
            theta = -0.5 * math.pi + math.pi * (k / arc_segments)
            pts.append(Point3D((xc + half_l) + r * math.cos(theta), yw, zc + r * math.sin(theta)))
        pts.append(pts[0])
        return pts

    def evaluate_kinematics(self, v_pool_water_mps: float) -> Dict[str, float]:
        p = self.p
        perim = self.perimeter_m
        n = self.get_showcase_count()
        actual_sp = perim / n
        cycle_s = perim / p.showcase_speed_mps
        poses = self.get_all_poses(0.0)
        visible_count = sum(1 for item in poses if item.is_visible)

        reading_window_m = 3.0
        dwell_time_s = reading_window_m / p.showcase_speed_mps

        nominal_pool_depth = max(0.0, p.pool_water_z - p.pool_bottom_z)
        effective_depth = nominal_pool_depth + p.pool_trench_depth_m
        allowance = self.CASE_FLOOR_ALLOWANCE
        case_required = p.depth_down_m + .5 * max(q.size[2] for q in poses) + allowance
        # R11：下程滑车 / 链轮罩 / 水平臂低于展柜，槽深由二者中较深者控制。
        hardware_required = p.pool_water_z - self.rail_hardware_bottom_z + allowance
        required_depth = max(case_required, hardware_required)
        counts = {g: sum(q.grade == g for q in poses) for g in "SML"}
        margins = {g: round(effective_depth - p.depth_down_m - self.case_size(g)[2]/2 - allowance, 4)
                   for g in "SML"}
        depth_deficit = max(0.0, required_depth - effective_depth)
        hmax = max(self.case_size(g)[2] for g in "SML")
        # 上程水平臂底 vs 同 X 下方回程最高柜顶（上下错车垂向净空）
        pass_clear = (self.rail_z_up - self.ARM_HALF_H) - (self.z_center - self.turn_radius_m + .5 * hmax)
        hw_top = self.rail_hardware_top_z

        emergence_x = self.x_center + 0.5 * self.straight_span_m + self.turn_radius_m

        return {
            "rail_perimeter_m": round(perim, 2),
            "showcase_count": n, "grade_counts": counts, "margin_by_grade_m": margins,
            "submergence_margin_m": round(effective_depth - required_depth, 4),
            "visible_showcase_count": visible_count,
            "submerged_showcase_count": n - visible_count,
            "actual_spacing_m": round(actual_sp, 2),
            "showcase_y_m": round(self.showcase_y, 2),
            "pool_center_y_m": round(0.5 * (p.pool_south_y + p.colonnade_face_y), 2),
            "cycle_time_min": round(cycle_s / 60.0, 2),
            "reading_dwell_sec": round(dwell_time_s, 1),
            "speed_ratio_vs_pool_water": round(p.showcase_speed_mps / max(1e-6, v_pool_water_mps), 3),
            "emergence_x_m": round(emergence_x, 2),
            "nominal_pool_depth_m": round(nominal_pool_depth, 2),
            "effective_pool_depth_m": round(effective_depth, 2),
            "required_submergence_depth_m": round(required_depth, 2),
            "submergence_depth_deficit_m": round(depth_deficit, 2),
            "submergence_feasible": effective_depth - required_depth >= .02 - 1e-9,
            "bracket_drop_m": round(self.bracket_drop_m, 3),
            "rail_z_up_m": round(self.rail_z_up, 3),
            "rail_z_down_m": round(self.rail_z_down, 3),
            "rail_z_center_m": round(self.rail_z_center, 3),
            "rail_hardware_top_z_m": round(hw_top, 3),
            "rail_hardware_bottom_z_m": round(self.rail_hardware_bottom_z, 3),
            "rail_hardware_below_water_m": round(p.pool_water_z - hw_top, 3),
            "rail_hardware_submerged": p.pool_water_z - hw_top >= .05 - 1e-9,
            "trench_floor_z_m": round(self.trench_floor_z, 3),
            "trench_floor_clear_m": round(self.rail_hardware_bottom_z - self.trench_floor_z, 3),
            "case_required_depth_m": round(case_required, 3),
            "hardware_required_depth_m": round(hardware_required, 3),
            "upper_arm_over_lower_case_m": round(pass_clear, 3),
        }


@dataclass(frozen=True)
class GroundElementSpec:
    kind: str  # "board" | "pavilion" | "bridge" | "bridge_stair" | "stair_landing" | "stair_flight" | "stair_step" | ...
    label: str
    xmin: float
    xmax: float
    ymin: float
    ymax: float
    zmin: float
    zmax: float
    facing: str = ""


class GroundElementsModel:
    """L4 地面要素模型：诗牌展板、西南遮挡亭簇（盖泵房）、东入口石桥与西侧南北直跑楼梯。"""

    def __init__(self, params: SiteParameters):
        self.p = params

    def _build_poetry_boards(self) -> List[GroundElementSpec]:
        """（R4 及以前的诗牌立板）展板布置于 ①→② (南臂内缘 y=2.6 朝北) 与 ②→③ (东臂内缘 x=30.2 朝西)，避开 ③→④ 跌水区。"""
        p = self.p
        boards: List[GroundElementSpec] = []
        y_south_inner = p.pool_south_y - 2.0 * p.step_width_south
        for i in range(p.boards_south_count):
            t = (i + 1) / (p.boards_south_count + 1)
            cx = 6.0 + t * (p.pool_length_x + p.step_width_east - 6.0)
            half_l = 0.5 * p.board_length_m
            boards.append(
                GroundElementSpec(
                    kind="board",
                    label=f"南臂诗牌_{i + 1}",
                    xmin=cx - half_l,
                    xmax=cx + half_l,
                    ymin=y_south_inner - 0.12,
                    ymax=y_south_inner + 0.08,
                    zmin=-0.50,
                    zmax=-0.50 + p.board_height_m,
                    facing="N",
                )
            )

        x_east_inner = p.pool_length_x + 2.0 * p.step_width_east
        for j in range(p.boards_east_count):
            t = (j + 1) / (p.boards_east_count + 1)
            cy = 2.6 + t * (6.6 - 2.6)
            half_l = 0.5 * p.board_length_m
            boards.append(
                GroundElementSpec(
                    kind="board",
                    label=f"东臂诗牌_{j + 1}",
                    xmin=x_east_inner - 0.08,
                    xmax=x_east_inner + 0.12,
                    ymin=cy - half_l,
                    ymax=cy + half_l,
                    zmin=-0.50,
                    zmax=-0.50 + p.board_height_m,
                    facing="W",
                )
            )
        return boards

    def lectern_layout(self, scheme: Optional[str] = None) -> List[Tuple[str, float, float, str, float]]:
        """竹简阅读台摆放 (label, cx, cy, facing, z0)；facing = 前挡条朝向（读者站在该侧）。"""
        p = self.p
        scheme = p.lectern_scheme if scheme is None else scheme
        hd = 0.5 * LECTERN["depth"]
        t2_z = -p.total_drop_m / 3.0
        t1_z = -2.0 * p.total_drop_m / 3.0
        y_e1 = p.pool_south_y - 2.0 * p.step_width_south
        x_e1 = p.pool_length_x + 2.0 * p.step_width_east
        out = []
        if scheme == "S1":
            # 原诗牌位：南臂 2 座背靠二级南缘台阶（离明渠内缘石 0.02 m），读者面南看曲水；东臂 1 座背靠东缘面东
            for i in range(p.boards_south_count):
                t = (i + 1) / (p.boards_south_count + 1)
                cx = 6.0 + t * (p.pool_length_x + p.step_width_east - 6.0)
                out.append(("竹简阅读台_南臂_%d" % (i + 1), cx, y_e1 + 0.14 + hd, "N", t2_z))
            for j in range(p.boards_east_count):
                t = (j + 1) / (p.boards_east_count + 1)
                out.append(("竹简阅读台_东臂_%d" % (j + 1), x_e1 - 0.14 - hd, 2.6 + t * 4.0, "W", t2_z))
        elif scheme == "S2":
            # 一级观赏区池边一字排开，背板贴池岸压顶内侧，读者面北看水池与流觞展柜
            x0 = WEST_LIFT["x"][1]
            for k in range(3):
                cx = x0 + (k + 1) / 4.0 * (p.pool_length_x - x0)
                out.append(("竹简阅读台_临池_%d" % (k + 1), cx, p.pool_south_y - 0.17 - hd, "S", t1_z))
        elif scheme == "S3":
            # 保留诗牌；亭1 四柱之间加 1 座避雨阅读台（西南角，0.00）
            out.append(("竹简阅读台_亭下_1", 1.40, 1.76, "S", 0.0))
        return out

    def build_lecterns(self, scheme: Optional[str] = None) -> List[GroundElementSpec]:
        hw, hd, h = 0.5 * LECTERN["width"], 0.5 * LECTERN["depth"], LECTERN["height"]
        specs = []
        for label, cx, cy, facing, z0 in self.lectern_layout(scheme):
            ex, ey = (hw, hd) if facing in ("N", "S") else (hd, hw)
            specs.append(GroundElementSpec("lectern", label, cx - ex, cx + ex, cy - ey, cy + ey, z0, z0 + h, facing))
        return specs

    def build_boards(self) -> List[GroundElementSpec]:
        """展示元素（随 lectern_scheme）：S1/S2 为竹简阅读台；S3 为诗牌 + 亭下阅读台；boards 为原诗牌。"""
        scheme = self.p.lectern_scheme
        boards = self._build_poetry_boards() if scheme in ("S3", "boards") else []
        return boards + self.build_lecterns(scheme)

    def build_west_lift(self) -> Optional[GroundElementSpec]:
        """西侧三站垂直升降平台井道外包（关闭时返回 None）。"""
        if not self.p.west_lift_enabled:
            return None
        L = WEST_LIFT
        return GroundElementSpec("lift", "西侧三站升降平台(0.00/-0.50/-1.00)", L["x"][0], L["x"][1], L["y"][0], L["y"][1],
                                 L["stops"][-1][0] - L["pit_m"], L["stops"][0][0] + L["guard_m"], "W")

    def build_west_lift_parts(self) -> List[GroundElementSpec]:
        """升降平台构件（盒体）：井道基础、底坑板、轿厢台面（停底站）、导轨立柱、四面夹胶玻璃围护
        （门洞处为门扇），以及三站门槛过渡板（R6：补上井道内面到台面边约 80 mm 的空当）。"""
        lift = self.build_west_lift()
        if lift is None:
            return []
        L = WEST_LIFT
        x0, x1, y0, y1 = lift.xmin, lift.xmax, lift.ymin, lift.ymax
        g, zb, zt = L["glass_m"], lift.zmin, lift.zmax
        cx = 0.5 * (x0 + x1)
        pw, pd = L["platform_clear"]
        dw = 0.5 * L["door_w"]
        c, st = L["running_gap_m"], L["sill_t_m"]
        px0, px1 = cx - 0.5 * pw, cx + 0.5 * pw
        py1 = y1 - g - c                       # 台面北缘离北墙内面一个运行间隙
        py0 = py1 - pd
        parts = [
            # R6：井道处台地已挖空，底坑板下用基础回填补到台地底标高
            GroundElementSpec("lift_base", "升降平台井道基础", x0, x1, y0, y1, L["base_z"], zb - L["pit_slab_m"]),
            GroundElementSpec("lift_pit", "升降平台底坑板", x0, x1, y0, y1, zb - L["pit_slab_m"], zb),
            GroundElementSpec("lift_platform", "升降平台台面(停一级 -1.00)", px0, px1, py0, py1,
                              L["stops"][-1][0] - 0.06, L["stops"][-1][0]),
            GroundElementSpec("lift_mast", "升降平台导轨立柱", cx - 0.10, cx + 0.10, y0 + g, py0 - c, zb, zt),
            GroundElementSpec("lift_glass", "升降平台围护_南", x0, x1, y0, y0 + g, zb, zt),
        ]
        door_z = {face: z for z, face in L["stops"]}
        land_y0, land_y1 = WEST_STAIR_TOP_LANDING_Y
        # (面, 墙体 x0,x1,y0,y1, 门洞沿墙的中心坐标, 门槛板从墙外皮伸到台面边 - 运行间隙)
        walls = {
            # R7：西门居中于「台面 y 区间 ∩ 楼梯顶平台 y 区间」，门槛全幅落在台面投影内
            "W": ((x0, x0 + g, y0 + g, y1 - g), "y", 0.5 * (max(py0, land_y0) + min(py1, land_y1)), (x0, px0 - c)),
            # 东门整段落在二级观赏区地面上：门洞北端止于二级北缘压顶 (y_E2 - 0.15) 之南
            "E": ((x1 - g, x1, y0 + g, y1 - g), "y",
                  min(0.5 * (y0 + g + y1 - g), self.p.pool_south_y - self.p.step_width_south - 0.15 - dw), (px1 + c, x1)),
            "N": ((x0, x1, y1 - g, y1), "x", cx, (py1 + c, y1)),
        }
        for face, ((wx0, wx1, wy0, wy1), axis, cc_, (s0, s1)) in walls.items():
            zs = door_z[face]
            lo, hi = (wy0, wy1) if axis == "y" else (wx0, wx1)
            for tag, a, b_ in (("左", lo, cc_ - dw), ("右", cc_ + dw, hi)):
                bx = (wx0, wx1, a, b_) if axis == "y" else (a, b_, wy0, wy1)
                parts.append(GroundElementSpec("lift_glass", "升降平台围护_%s%s" % (face, tag), bx[0], bx[1], bx[2], bx[3], zb, zt))
            dx = (wx0, wx1, cc_ - dw, cc_ + dw) if axis == "y" else (cc_ - dw, cc_ + dw, wy0, wy1)
            parts.append(GroundElementSpec("lift_glass", "升降平台围护_%s门下" % face, dx[0], dx[1], dx[2], dx[3], zb, zs - st))
            sill = (s0, s1, cc_ - dw, cc_ + dw) if axis == "y" else (cc_ - dw, cc_ + dw, s0, s1)
            parts.append(GroundElementSpec("lift_sill", "升降平台门槛_%s(%+.2f)" % (face, zs), sill[0], sill[1], sill[2], sill[3],
                                           zs - st, zs, face))
            parts.append(GroundElementSpec("lift_door", "升降平台层门_%s(%+.2f)" % (face, zs), dx[0], dx[1], dx[2], dx[3], zs, zt))
        return parts

    def _walk_level(self, x: float, y: float) -> Optional[float]:
        """站立面标高：西楼梯顶平台 / 各分区多边形（点在多边形内取其标高），都不在则 None。"""
        landing = self.build_west_stair_segments()[0]
        if landing.xmin <= x <= landing.xmax and landing.ymin <= y <= landing.ymax:
            return landing.zmax
        for z in SiteGeometryBuilder(self.p).build_zones():
            pts, inside = z.vertices_xy, False
            for (xa, ya), (xb, yb) in zip(pts, pts[1:] + pts[:1]):
                if (ya > y) != (yb > y) and x < xa + (y - ya) * (xb - xa) / (yb - ya):
                    inside = not inside
            if inside:
                return z.elevation_z
        return None

    def west_lift_access_report(self) -> Dict[str, object]:
        """量几何的无障碍判定（Vera TK-V7R2-R1）：每站门外 0.10 m 处站立面标高与该站标高差 ≤ sill_tol，
        井道平面不压楼梯 / 顶平台 / 阅读台，停站覆盖 0.00 与两级观赏区标高。"""
        lift = self.build_west_lift()
        if lift is None:
            return {"enabled": False, "doors": {}, "footprint_clear": False, "levels_served": False, "ok": False}
        L = WEST_LIFT
        doors = {}
        parts = self.build_west_lift_parts()
        plat = [q for q in parts if q.kind == "lift_platform"][0]
        sills = {q.facing: q for q in parts if q.kind == "lift_sill"}
        for part in parts:
            if part.kind != "lift_door":
                continue
            face = part.label.split("_")[1][0]
            cx, cy = 0.5 * (part.xmin + part.xmax), 0.5 * (part.ymin + part.ymax)
            px, py = {"W": (lift.xmin - 0.10, cy), "E": (lift.xmax + 0.10, cy), "N": (cx, lift.ymax + 0.10),
                      "S": (cx, lift.ymin - 0.10)}[face]
            level = self._walk_level(px, py)
            # R7（Vera TK-V7R2-R3）：门外落地面沿整幅门宽量（两端各收 5 mm + 中点），不只量中点
            along = (part.ymin, part.ymax) if face in ("W", "E") else (part.xmin, part.xmax)
            ends_ok = True
            for t in (along[0] + 0.005, along[1] - 0.005):
                q = (px, t) if face in ("W", "E") else (t, py)
                lv = self._walk_level(*q)
                ends_ok = ends_ok and lv is not None and level is not None and abs(lv - level) <= 1e-9
            sill = sills.get(face)
            # 台面边到门槛板内缘的水平运行间隙（台面停在该站时）；门槛板须盖到墙外皮、顶面 = 停站标高
            if sill is None:
                gap, sill_ok = None, False
            else:
                gap = {"W": plat.xmin - sill.xmax, "E": sill.xmin - plat.xmax, "N": sill.ymin - plat.ymax}[face]
                reach = {"W": abs(sill.xmin - lift.xmin), "E": abs(sill.xmax - lift.xmax), "N": abs(sill.ymax - lift.ymax)}[face]
                sill_ok = (abs(sill.zmax - part.zmin) < 1e-9 and reach < 1e-9
                           and sill.xmin <= part.xmin + 1e-9 and sill.xmax >= part.xmax - 1e-9
                           and sill.ymin <= part.ymin + 1e-9 and sill.ymax >= part.ymax - 1e-9 if face == "N" else
                           abs(sill.zmax - part.zmin) < 1e-9 and reach < 1e-9
                           and sill.ymin <= part.ymin + 1e-9 and sill.ymax >= part.ymax - 1e-9)
            # R7：门洞 / 门槛沿门宽方向须 100% 落在台面投影区间内（门宽局部悬空 = 轮椅前轮对着井道空处）
            if sill is None:
                overhang = None
            else:
                (sa, sb), (pa, pb) = (((sill.ymin, sill.ymax), (plat.ymin, plat.ymax)) if face in ("W", "E")
                                      else ((sill.xmin, sill.xmax), (plat.xmin, plat.xmax)))
                (da, db) = along
                overhang = max(0.0, pa - min(sa, da)) + max(0.0, max(sb, db) - pb)
            doors[face] = {"stop_z": part.zmin, "floor_z": level, "running_gap_m": gap, "overhang_m": overhang,
                           "ok": (level is not None and abs(level - part.zmin) <= L["sill_tol_m"] + 1e-9 and ends_ok
                                  and sill_ok and gap is not None and -1e-9 <= gap <= L["running_gap_max_m"] + 1e-9
                                  and overhang is not None and overhang <= 1e-9)}
        others = self.build_west_stair_segments() + self.build_lecterns()
        clear = not any(min(lift.xmax, e.xmax) - max(lift.xmin, e.xmin) > 1e-6
                        and min(lift.ymax, e.ymax) - max(lift.ymin, e.ymin) > 1e-6 for e in others)
        p = self.p
        need = {0.0, round(-p.total_drop_m / 3.0, 6), round(-2.0 * p.total_drop_m / 3.0, 6)}
        served = {round(d["floor_z"], 6) for d in doors.values() if d["ok"] and d["floor_z"] is not None}
        rep = {"enabled": True, "doors": doors, "footprint_clear": clear, "levels_served": need <= served}
        rep["ok"] = all(d["ok"] for d in doors.values()) and clear and rep["levels_served"]
        return rep

    def fixed_viewing_occupiers(self) -> List[GroundElementSpec]:
        """扣除观赏面积的固定设施投影：西楼梯 + 升降平台井道 + 竹简阅读台（不含联动的桥西踏步与镜池）。
        原诗牌为 8 cm 薄立板，历来不扣；阅读台 1.72×0.72 占去可站立地面，按投影扣除（读者站位不扣）。"""
        lift = self.build_west_lift()
        return self.build_west_stair_segments() + ([lift] if lift is not None else []) + self.build_lecterns()

    def build_ne_mirror_basin(self) -> GroundElementSpec:
        return GroundElementSpec(
            kind="mirror_basin",
            label="东北静水镜池",
            xmin=self.p.pool_length_x,
            xmax=self.p.site_length_x,
            ymin=self.p.ne_basin_south_y,
            ymax=self.p.colonnade_face_y,
            zmin=self.p.ne_basin_bottom_z,
            zmax=self.p.ne_basin_water_z,
        )

    @staticmethod
    def _build_bridge_spec(p: SiteParameters, width_m: float, center_y: float) -> GroundElementSpec:
        half_span = 0.5 * p.bridge_span_x_m
        half_w = 0.5 * width_m
        return GroundElementSpec(
            kind="bridge",
            label="东入口石桥",
            xmin=p.bridge_center_x - half_span,
            xmax=p.bridge_center_x + half_span,
            ymin=center_y - half_w,
            ymax=center_y + half_w,
            zmin=p.bridge_deck_z - p.bridge_thickness_m,
            zmax=p.bridge_deck_z,
            facing="W",
        )

    @staticmethod
    def _build_bridge_stairs_for(p: SiteParameters, bridge: GroundElementSpec) -> List[GroundElementSpec]:
        tier2_z = -p.total_drop_m / 3.0
        drop = bridge.zmax - tier2_z
        n_risers = max(1, math.ceil(drop / 0.175))
        step_h = drop / n_risers
        step_run = 0.28
        stairs: List[GroundElementSpec] = []
        for idx in range(n_risers):
            top_z = bridge.zmax - (idx + 1) * step_h
            x_right = bridge.xmin - idx * step_run
            x_left = x_right - step_run
            stairs.append(
                GroundElementSpec(
                    kind="bridge_stair",
                    label=f"石桥西踏步_{idx + 1}",
                    xmin=x_left,
                    xmax=x_right,
                    ymin=bridge.ymin,
                    ymax=bridge.ymax,
                    zmin=tier2_z,
                    zmax=top_z,
                    facing="W",
                )
            )
        return stairs

    def build_pavilions(self) -> List[GroundElementSpec]:
        """西南角台阶端部 (x 0~6, y 0.6~6.6 三角区) 错位亭簇，遮挡地下泵房检修口。"""
        plan = self.p.resolve_crowd_flow()
        n = max(3, min(5, plan.effective_pavilion_count))
        return [
            GroundElementSpec(
                kind="pavilion",
                label=f"遮挡亭_{idx + 1}",
                xmin=t[0],
                xmax=t[1],
                ymin=t[2],
                ymax=t[3],
                zmin=t[4],
                zmax=t[5],
                facing="SW",
            )
            for idx, t in enumerate(PAVILION_TEMPLATES[:n])
        ]

    def build_east_bridge(self) -> GroundElementSpec:
        """
        东入口石桥（东西向横跨东臂水渠）：默认总长 3.8m、宽 1.4m、中心 y=6.70，
        启用人流联动后随东入口人流加宽并同步避让 y>7.45 跌水区。
        """
        plan = self.p.resolve_crowd_flow()
        return self._build_bridge_spec(self.p, plan.effective_bridge_width_m, plan.effective_bridge_center_y)

    def build_east_bridge_stairs(self) -> List[GroundElementSpec]:
        """石桥西端踏步跟随桥宽与桥中心 Y 联动，按高差自动决定级数落至二级观赏区。"""
        return self._build_bridge_stairs_for(self.p, self.build_east_bridge())

    def west_stair_design(self) -> Dict[str, float]:
        """西侧直跑楼梯：0.00 -> 一级观赏区 (-2/3·总落差)，按 ≤0.15 m 踏高取最少级数，不设中间平台（≤18 级）。"""
        p = self.p
        drop = 2.0 * p.total_drop_m / 3.0
        risers = int(math.ceil(drop / WEST_STAIR_RULES["riser_max_m"] - 1e-9))
        riser = drop / risers
        tread = WEST_STAIR_TREAD_M
        x0, x1 = WEST_STAIR_X
        ly0, ly1 = WEST_STAIR_TOP_LANDING_Y
        flight_len = (risers - 1) * tread
        return {
            "drop_m": drop, "risers": risers, "riser_m": riser, "tread_m": tread,
            "blondel_m": 2.0 * riser + tread, "width_m": x1 - x0,
            "clear_width_m": (x1 - x0) - 2.0 * (WEST_STAIR_HANDRAIL["inset_m"] + WEST_STAIR_HANDRAIL["radius_m"]),
            "x0": x0, "x1": x1, "landing_y0": ly0, "landing_y1": ly1,
            "flight_y0": ly1, "flight_y1": ly1 + flight_len, "flight_len_m": flight_len,
            "top_z": 0.0, "bottom_z": -drop, "mid_landing": False,
        }

    def build_west_stair_segments(self) -> List[GroundElementSpec]:
        """顶平台 + 梯段两段包络（用于观赏区占地扣除、合规检查与各出图脚本）。"""
        d = self.west_stair_design()
        return [
            GroundElementSpec("stair_landing", "西楼梯顶平台(0.00)", d["x0"], d["x1"], d["landing_y0"],
                              d["landing_y1"], -WEST_STAIR_LANDING_SLAB_M, 0.0, "N"),
            GroundElementSpec("stair_flight", "西侧南北直跑楼梯(0.00->%.2f, %d级)" % (d["bottom_z"], d["risers"]),
                              d["x0"], d["x1"], d["flight_y0"], d["flight_y1"], d["bottom_z"], 0.0, "N"),
        ]

    def build_west_stair_steps(self) -> List[GroundElementSpec]:
        """梯段逐级实体：第 k 级踏面 z = -k·h；位于二级观赏区北缘 (y_E2) 以南的踏步落在二级标高，
        其余落到一级观赏区标高；最后一级踢面直接落在一级观赏区上。"""
        d = self.west_stair_design()
        p = self.p
        y_e2 = p.pool_south_y - p.step_width_south
        t2_z = -p.total_drop_m / 3.0
        steps = []
        for k in range(1, d["risers"]):
            y0 = d["flight_y0"] + (k - 1) * d["tread_m"]
            y1 = d["flight_y0"] + k * d["tread_m"]
            support = t2_z if y1 <= y_e2 + 1e-9 else d["bottom_z"]
            steps.append(GroundElementSpec("stair_step", "西楼梯第%d级踏步" % k, d["x0"], d["x1"],
                                           y0, y1, support, -k * d["riser_m"], "N"))
        return steps

    def west_stair_rail_z(self, y: float) -> float:
        """扶手顶面高度：踏步前缘连线 z(y) + 0.90（前缘连线自顶平台前缘 0.00 起，每踏宽降一级踏高）。"""
        d = self.west_stair_design()
        t = min(max(y - d["flight_y0"], 0.0), d["flight_len_m"])
        return -t / d["tread_m"] * d["riser_m"] + WEST_STAIR_HANDRAIL["height_m"]

    def west_stair_step_rules_ok(self) -> bool:
        """踏步合规门（与 GH 原生「西楼梯踏步合规」同口径）：踏高 0.10~0.15、踏宽 ≥ 0.30、级数 3~18。
        2h+b 舒适区单列，不在此门内（品丞 12-08 接受 0.586）。"""
        d, R = self.west_stair_design(), WEST_STAIR_RULES
        return (R["riser_min_m"] - 1e-9 <= d["riser_m"] <= R["riser_max_m"] + 1e-9
                and d["tread_m"] >= R["tread_min_m"] - 1e-9
                and R["risers_min"] <= d["risers"] <= R["risers_max"])

    def west_stair_surface_z(self, y: float) -> float:
        """梯段站立面标高：顶平台 0.00 / 第 k 级踏面 -k·h（分界处取较高一级，末级前缘仍属末级踏面）/ 梯脚以外落地面。"""
        d = self.west_stair_design()
        if y <= d["flight_y0"] + 1e-9:
            return d["top_z"]
        if y > d["flight_y1"] + 1e-9:
            return d["bottom_z"]
        k = max(1, int(math.ceil((y - d["flight_y0"]) / d["tread_m"] - 1e-9)))
        return -min(k, d["risers"] - 1) * d["riser_m"]          # 末级踏面前缘 y = flight_y1 仍是第 n-1 级

    def build_west_stair_guards(self) -> List[GroundElementSpec]:
        """两侧扶手（逐级分段的盒体近似，供 GH Domain Box；每段 z 覆盖该段两端的扶手高度，
        相邻段在分界处 z 重叠 2r，连续无断口）、扶手立柱（梯段两端 + 中点），以及顶平台东缘临空护栏
        （升降平台开启时只剩井道以南一段）。详细模型用同一组常量画连续圆管。"""
        d = self.west_stair_design()
        H = WEST_STAIR_HANDRAIL
        landing, flight = self.build_west_stair_segments()
        r, pr, hh = H["radius_m"], H["post_radius_m"], H["height_m"]
        out = []
        for side, rx in (("西", d["x0"] + H["inset_m"]), ("东", d["x1"] - H["inset_m"])):
            for k in range(d["risers"] - 1):
                y0 = d["flight_y0"] + k * d["tread_m"]
                y1 = y0 + d["tread_m"]
                z0, z1 = self.west_stair_rail_z(y0), self.west_stair_rail_z(y1)
                out.append(GroundElementSpec("stair_handrail", "西楼梯扶手_%s_%d" % (side, k + 1), rx - r, rx + r,
                                             y0, y1, min(z0, z1) - r, max(z0, z1) + r, "N"))
            for j, py in enumerate((flight.ymin, 0.5 * (flight.ymin + flight.ymax), flight.ymax)):
                pz = self.west_stair_rail_z(py) - hh
                out.append(GroundElementSpec("stair_post", "西楼梯扶手立柱_%s_%d" % (side, j + 1), rx - pr, rx + pr,
                                             py - pr, py + pr, pz, pz + hh, "N"))
        gx = landing.xmax - H["inset_m"]
        gy1 = WEST_LIFT["y"][0] if self.p.west_lift_enabled else landing.ymax
        out.append(GroundElementSpec("stair_guard", "西楼梯顶平台东缘护栏", gx - r, gx + r, landing.ymin + H["inset_m"], gy1,
                                     hh - r, hh + r, "E"))
        return out

    def west_stair_guard_report(self, guards: Optional[List[GroundElementSpec]] = None) -> Dict[str, bool]:
        """量护栏几何：每侧扶手段首尾相接覆盖整段梯段、相邻段 z 有重叠（无断口）、每侧立柱 ≥2 且含两端、
        顶平台东缘护栏覆盖临空段（至井道南缘或平台北缘）。删掉任一项应失败。"""
        guards = self.build_west_stair_guards() if guards is None else guards
        d = self.west_stair_design()
        landing, flight = self.build_west_stair_segments()
        tol = 1e-6
        rep = {}
        H = WEST_STAIR_HANDRAIL
        band = H["edge_band_m"]
        edges = {"西": (d["x0"], d["x0"] + band), "东": (d["x1"] - band, d["x1"])}

        def in_band(g_, side):
            cx = 0.5 * (g_.xmin + g_.xmax)
            return edges[side][0] - tol <= cx <= edges[side][1] + tol

        for side in ("西", "东"):
            rails = sorted((g_ for g_ in guards if g_.kind == "stair_handrail" and g_.label.startswith("西楼梯扶手_" + side)),
                           key=lambda g_: g_.ymin)
            ok = bool(rails) and abs(rails[0].ymin - flight.ymin) < 1e-3 and abs(rails[-1].ymax - flight.ymax) < 1e-3
            for a_, b_ in zip(rails, rails[1:]):
                ok = ok and abs(a_.ymax - b_.ymin) < 1e-3 and min(a_.zmax, b_.zmax) - max(a_.zmin, b_.zmin) > tol
            for g_ in rails:
                ok = ok and in_band(g_, side)                                  # 不得横移离开梯段边
                ok = ok and g_.zmin - tol <= self.west_stair_rail_z(0.5 * (g_.ymin + g_.ymax)) <= g_.zmax + tol
            posts = sorted((g_ for g_ in guards if g_.kind == "stair_post" and g_.label.startswith("西楼梯扶手立柱_" + side)),
                           key=lambda g_: g_.ymin)
            py = [0.5 * (g_.ymin + g_.ymax) for g_ in posts]
            ends = bool(py) and abs(py[0] - flight.ymin) < 0.05 and abs(py[-1] - flight.ymax) < 0.05
            spacing = all(b_ - a_ <= H["post_spacing_max_m"] + 1e-9 for a_, b_ in zip(py, py[1:]))
            rep["rails_" + side] = ok
            # R7（Vera TK-V7R2-R3）：立柱须立在站立面上（柱底 = 柱心处踏面 / 平台标高 ±5 mm）、柱顶到扶手
            # （扶手中心线 ±r 内）；整体抬高 1 m 悬空应失败
            def standing(g_):
                yc = 0.5 * (g_.ymin + g_.ymax)
                return (abs(g_.zmin - self.west_stair_surface_z(yc)) <= 0.005
                        and abs(g_.zmax - self.west_stair_rail_z(yc)) <= H["radius_m"] + 1e-9)
            rep["posts_" + side] = (len(posts) >= 2 and ends and spacing and all(in_band(g_, side) for g_ in posts)
                                    and all(standing(g_) for g_ in posts))
        gy1 = WEST_LIFT["y"][0] if self.p.west_lift_enabled else landing.ymax
        lg = [g_ for g_ in guards if g_.kind == "stair_guard"]
        rep["landing_guard"] = (not (landing.ymax > landing.ymin)) or any(
            g_.ymin <= landing.ymin + 0.05 and g_.ymax >= gy1 - 0.05
            and landing.xmax - band - tol <= 0.5 * (g_.xmin + g_.xmax) <= landing.xmax + tol for g_ in lg)
        rep["all"] = all(rep.values())
        return rep

    def build_west_stair(self) -> GroundElementSpec:
        """总体包络（顶平台 + 梯段），严格不压水池与南臂明渠。"""
        d = self.west_stair_design()
        return GroundElementSpec("west_stair", "西侧南北直跑楼梯", d["x0"], d["x1"], d["landing_y0"],
                                 d["flight_y1"], d["bottom_z"], 0.0, "N")

    def evaluate_elements(self, emergence_x: float) -> Dict[str, float]:
        p = self.p
        plan = p.resolve_crowd_flow()
        boards = self.build_boards()
        pavilions = self.build_pavilions()
        bridge = self.build_east_bridge()
        stairs = self.build_east_bridge_stairs()
        stair_segs = self.build_west_stair_segments()
        stair = self.west_stair_design()

        pavilion_area = sum((pv.xmax - pv.xmin) * (pv.ymax - pv.ymin) for pv in pavilions)
        sw_triangle_area = 0.5 * (3.0 * p.step_width_south) ** 2
        pavilion_coverage_pct = min(100.0, (pavilion_area / max(1e-6, sw_triangle_area)) * 100.0)

        bridge_emergence_clearance = bridge.xmin - emergence_x
        bridge_is_ew = (bridge.xmax - bridge.xmin) > (bridge.ymax - bridge.ymin)
        bridge_hits_cascade = bridge.ymax > p.bridge_north_limit_y + 1e-6

        x_e1 = p.pool_length_x + 2.0 * p.step_width_east
        x_e2 = p.pool_length_x + p.step_width_east
        if bridge.xmin >= x_e1 - 0.60:
            water_under_bridge_z = 0.0
            channels_crossed = 1
        elif bridge.xmin >= x_e2 - 0.60:
            water_under_bridge_z = -p.total_drop_m / 3.0
            channels_crossed = 2
        else:
            water_under_bridge_z = -2.0 * p.total_drop_m / 3.0
            channels_crossed = 3

        soffit_clearance_m = bridge.zmin - water_under_bridge_z
        bridge_to_t2_drop = bridge.zmax - (-p.total_drop_m / 3.0)
        risers_needed = max(1, math.ceil(bridge_to_t2_drop / 0.175))
        riser_height_mm = (bridge_to_t2_drop / risers_needed) * 1000.0

        cascade_blocked = any(b.ymax > 7.4 and b.xmax > p.pool_length_x for b in boards)
        cascade_blocked |= (p.zun_x + .5 * MAIN_SHOWCASE["base_l"] > p.pool_length_x
                            and p.zun_y + .5 * MAIN_SHOWCASE["base_d"] > 7.55)

        # 西侧直跑楼梯检查：不得侵入水池 (y >= 6.60) 或明渠 (y <= 2.60)；踏步按 WEST_STAIR_RULES
        rules = WEST_STAIR_RULES
        stair_clear_of_pool = all(seg.ymax < p.pool_south_y for seg in stair_segs)
        stair_clear_of_channel = all(seg.ymin > (p.pool_south_y - 2.0 * p.step_width_south) for seg in stair_segs)
        stair_riser_ok = rules["riser_min_m"] - 1e-9 <= stair["riser_m"] <= rules["riser_max_m"] + 1e-9
        stair_tread_ok = stair["tread_m"] >= rules["tread_min_m"] - 1e-9
        stair_blondel_ok = rules["blondel_min_m"] - 1e-9 <= stair["blondel_m"] <= rules["blondel_max_m"] + 1e-9
        stair_count_ok = rules["risers_min"] <= stair["risers"] <= rules["risers_max"]
        stair_width_ok = stair["clear_width_m"] >= rules["width_min_m"] - 1e-9
        stair_runout_m = (p.pool_south_y - 0.15) - max(seg.ymax for seg in stair_segs)   # 到一级池岸压顶
        stair_runout_ok = stair_runout_m >= 0.30 - 1e-9
        guard_report = self.west_stair_guard_report()
        stair_guard_ok = (stair["drop_m"] <= rules["guard_height_trigger_m"]) or guard_report["all"]

        sightline_board_y = p.pool_south_y - 2.0 * p.step_width_south
        showcase_y = ShowcaseTrackModel(p).showcase_y
        showcase_z = p.pool_water_z + p.height_up_m
        sightline_z = 1.60 + (showcase_z - 1.60) * sightline_board_y / showcase_y
        south_boards = [board for board in boards if board.facing == "N" and board.kind == "board"]
        # 阅读台进深 0.72 m：在其北缘处取视线高度比较其顶高；只计观赏区内的阅读台（亭下那座在西南角亭簇之下）
        view_zones = [z for z in SiteGeometryBuilder(p).build_zones() if z.category == "viewing"]
        # 南→北看池中展柜的视线只扫过水池 x 范围内的元素（东臂那座在池东侧之外，与原诗牌检查一致）
        view_lecterns = [lc_ for lc_ in self.build_lecterns()
                         if SiteGeometryBuilder._occupied_zone_area(view_zones, [lc_]) > 1e-6
                         and lc_.xmin < p.pool_length_x]

        def _sight_at(y):
            return 1.60 + (showcase_z - 1.60) * y / showcase_y

        sight_clear = [sightline_z - board.zmax for board in south_boards]
        sight_clear += [_sight_at(lc_.ymax) - lc_.zmax for lc_ in view_lecterns]
        lift = self.build_west_lift()
        lift_stops = [z for z, _ in WEST_LIFT["stops"]] if lift is not None else []
        basin = self.build_ne_mirror_basin()

        stairs_xmin = min(st.xmin for st in stairs)
        y_e1 = p.pool_south_y - 2.0 * p.step_width_south
        bridge_south_clear = bridge.ymin >= p.bridge_south_limit_y - 1e-6
        bridge_west_landing_ok = (
            (stairs_xmin >= x_e2 - 1e-6)
            and (bridge.ymin >= y_e1 - 1e-6)
            and (bridge.ymax <= p.colonnade_face_y + 1e-6)
        )
        bridge_east_landing_ok = (
            (bridge.xmax <= p.site_length_x + 1e-6)
            and ((not p.ne_basin_enabled) or (bridge.ymax <= p.ne_basin_south_y + 1e-6))
        )

        return {
            "south_sightline_clear": all(c > 0 for c in sight_clear),
            "south_sightline_at_board_z_m": round(sightline_z, 4),
            "south_sightline_clearance_m": round(min(sight_clear, default=sightline_z), 4),
            "display_scheme": p.lectern_scheme,
            "lectern_count": len(self.build_lecterns()),
            "west_lift_enabled": lift is not None,
            "west_lift_stops": lift_stops,
            "west_lift_clear_of_pool": lift is None or lift.ymax < p.pool_south_y,
            "west_lift_clear_of_channel": lift is None or lift.ymin > p.pool_south_y - 2.0 * p.step_width_south,
            "ne_basin_area_m2": round((basin.xmax - basin.xmin) * (basin.ymax - basin.ymin), 2) if p.ne_basin_enabled else 0.0,
            "board_count": len(boards),
            "cascade_unobstructed": (not cascade_blocked) and (not bridge_hits_cascade),
            "pavilion_count": len(pavilions),
            "pavilion_footprint_m2": round(pavilion_area, 2),
            "pavilion_coverage_pct": round(pavilion_coverage_pct, 1),
            "pavilion_capacity_persons": plan.pavilion_capacity_persons,
            "pavilion_shelter_deficit_m2": round(plan.pavilion_shelter_deficit_m2, 2),
            "pavilion_capacity_ok": plan.pavilion_capacity_ok,
            "bridge_center_x_m": round(p.bridge_center_x, 2),
            "bridge_center_y_m": round(plan.effective_bridge_center_y, 3),
            "bridge_width_m": round(plan.effective_bridge_width_m, 3),
            "bridge_required_width_m": round(plan.required_bridge_width_m, 3),
            "bridge_width_deficit_m": round(plan.bridge_width_deficit_m, 3),
            "bridge_shift_y_m": round(plan.bridge_shift_y_m, 3),
            "bridge_is_ew_span": bridge_is_ew,
            "bridge_emergence_clearance_m": round(bridge_emergence_clearance, 2),
            "bridge_soffit_clearance_m": round(soffit_clearance_m, 2),
            "bridge_channels_crossed": channels_crossed,
            "bridge_exit_risers": risers_needed,
            "bridge_riser_height_mm": round(riser_height_mm, 1),
            "bridge_south_clear": bridge_south_clear,
            "bridge_west_landing_ok": bridge_west_landing_ok,
            "bridge_east_landing_ok": bridge_east_landing_ok,
            "bridge_capacity_ok": plan.bridge_capacity_ok,
            "bridge_conflict_free": (
                bridge_is_ew
                and (not bridge_hits_cascade)
                and (bridge_emergence_clearance >= 3.0)
                and (soffit_clearance_m >= 0.20)
                and (channels_crossed == 1)
            ),
            "west_stair_risers": stair["risers"],
            "west_stair_riser_m": round(stair["riser_m"], 4),
            "west_stair_tread_m": round(stair["tread_m"], 3),
            "west_stair_blondel_m": round(stair["blondel_m"], 4),
            "west_stair_width_m": round(stair["width_m"], 3),             # 梯体宽
            "west_stair_clear_width_m": round(stair["clear_width_m"], 3), # 扶手内缘净宽
            "west_stair_guards_modelled": stair_guard_ok,
            "west_stair_blondel_ok": stair_blondel_ok,                    # 舒适性经验区间，单列（品丞 12-08 接受 0.586）
            "west_stair_step_rules_ok": self.west_stair_step_rules_ok(),   # 与 GH 原生踏步门同口径（踏高 + 踏宽 + 级数）
            "west_stair_foot_runout_m": round(stair_runout_m, 3),
            "west_stair_foot_runout_ok": stair_runout_ok,
            "west_stair_clear_of_pool": stair_clear_of_pool,
            "west_stair_clear_of_channel": stair_clear_of_channel,
            "west_stair_guard_required": stair["drop_m"] > rules["guard_height_trigger_m"],
            "west_stair_compliant": (stair_clear_of_pool and stair_clear_of_channel and stair_riser_ok
                                     and stair_tread_ok and stair_count_ok and stair_width_ok and stair_guard_ok
                                     and stair_runout_ok),
            # R4 取消坡道后两侧均为台阶；R5 西侧三站升降平台开启时，0.00 / -0.50 / -1.00 均可无台阶到达。
            "step_free_route_to_lower_tiers": bool(self.west_lift_access_report()["ok"]),
        }


def resolve_crowd_flow(params: SiteParameters) -> CrowdFlowPlan:
    """
    第一版人流全局联动求解器（无循环依赖）：
    1. 东入口人流 -> 石桥所需宽、实际宽、走廊避让中心 Y、桥宽缺口与西踏步级数；
    2. 同时停留需求 -> 扣除西楼梯/镜池/联动踏步后的净观赏缺口 -> 第三级干踏面宽度与有效渠宽；
    3. 亭下遮蔽需求 -> 按模板累计面积触发 3~5 座亭簇并核算亭下容量与缺口。
    """
    params.validate()
    p = params

    dwell_factor = p.dwell_share * (p.peak_dwell_sec / 600.0) * p.peak_burst_factor
    peak_dwell_raw = p.peak_flow_10min * dwell_factor
    peak_dwell_persons = max(1, int(round(peak_dwell_raw)))
    offpeak_dwell_persons = max(1, int(round(p.peak_flow_10min * (24.0 / 165.0))))

    east_peak_flow_pm = (p.peak_flow_10min / 10.0) * p.east_entry_share * p.peak_burst_factor
    req_bridge_w = p.bridge_edge_buffer_m + east_peak_flow_pm / p.bridge_unit_flow_pmm
    corridor_max_w = max(
        p.bridge_width_m,
        min(p.bridge_max_width_m, p.bridge_north_limit_y - p.bridge_south_limit_y),
    )

    if p.crowd_coupling_enabled:
        eff_bridge_w = min(corridor_max_w, max(p.bridge_width_m, req_bridge_w))
        half_delta_w = max(0.0, 0.5 * (eff_bridge_w - p.bridge_width_m))
        over_north = (p.bridge_center_y + 0.5 * eff_bridge_w) - p.bridge_north_limit_y
        shift_south = max(0.0, min(half_delta_w, over_north))
        y_after_south = p.bridge_center_y - shift_south
        over_south = p.bridge_south_limit_y - (y_after_south - 0.5 * eff_bridge_w)
        shift_north = max(0.0, min(half_delta_w, over_south))
        eff_bridge_y = y_after_south + shift_north
    else:
        eff_bridge_w = p.bridge_width_m
        eff_bridge_y = p.bridge_center_y

    bridge_shift_y = eff_bridge_y - p.bridge_center_y
    bridge_w_deficit = max(0.0, req_bridge_w - eff_bridge_w)
    bridge_capacity_ok = bridge_w_deficit <= 1e-6

    site_builder = SiteGeometryBuilder(p)
    zones = site_builder.build_zones()
    viewing_zones = [zone for zone in zones if zone.category == "viewing"]
    ground_model = GroundElementsModel(p)
    bridge_spec = GroundElementsModel._build_bridge_spec(p, eff_bridge_w, eff_bridge_y)
    stairs = GroundElementsModel._build_bridge_stairs_for(p, bridge_spec)
    fixed = ground_model.fixed_viewing_occupiers()
    basin_elements = [ground_model.build_ne_mirror_basin()] if p.ne_basin_enabled else []
    base_gross_viewing = sum(zone.area_m2 for zone in viewing_zones)
    occupied_viewing = SiteGeometryBuilder._occupied_zone_area(viewing_zones, fixed + stairs + basin_elements)
    base_net_viewing = base_gross_viewing - occupied_viewing

    req_viewing_area = peak_dwell_raw * p.target_viewing_m2_per_person
    channel_visible_run = 27.0 + 8.0
    extra_viewing_needed = max(0.0, req_viewing_area - base_net_viewing)
    dry_width_needed = extra_viewing_needed / channel_visible_run
    demand_channel_width = max(p.min_channel_width_b, p.step_width_south - dry_width_needed)
    eff_channel_width = min(p.channel_width_b, demand_channel_width) if p.crowd_coupling_enabled else p.channel_width_b
    tier3_dry_strip_w = max(0.0, p.step_width_south - eff_channel_width)

    cum_areas = [
        sum((tpl[1] - tpl[0]) * (tpl[3] - tpl[2]) for tpl in PAVILION_TEMPLATES[:cnt])
        for cnt in (3, 4, 5)
    ]
    shelter_demand_persons = peak_dwell_raw * p.pavilion_shelter_share
    req_shelter_area = shelter_demand_persons * p.pavilion_area_per_person_m2
    auto_pav = 3 if req_shelter_area <= cum_areas[0] + 1e-9 else (4 if req_shelter_area <= cum_areas[1] + 1e-9 else 5)
    ref_req_shelter = 165.0 * dwell_factor * p.pavilion_shelter_share * p.pavilion_area_per_person_m2
    ref_auto_pav = 3 if ref_req_shelter <= cum_areas[0] + 1e-9 else (4 if ref_req_shelter <= cum_areas[1] + 1e-9 else 5)

    if p.crowd_coupling_enabled:
        eff_pav_count = max(3, min(5, p.pavilion_count + (auto_pav - ref_auto_pav)))
    else:
        eff_pav_count = max(3, min(5, p.pavilion_count))

    actual_pav_area = cum_areas[eff_pav_count - 3]
    pav_cap_persons = int(actual_pav_area / p.pavilion_area_per_person_m2)
    pav_deficit_m2 = max(0.0, req_shelter_area - actual_pav_area)
    pav_capacity_ok = pav_deficit_m2 <= 1e-6

    return CrowdFlowPlan(
        enabled=p.crowd_coupling_enabled,
        peak_flow_10min=int(p.peak_flow_10min),
        peak_dwell_demand_raw=peak_dwell_raw,
        peak_dwell_demand_persons=peak_dwell_persons,
        offpeak_dwell_persons=offpeak_dwell_persons,
        east_bridge_peak_flow_pm=east_peak_flow_pm,
        required_bridge_width_m=req_bridge_w,
        effective_bridge_width_m=eff_bridge_w,
        bridge_width_deficit_m=bridge_w_deficit,
        effective_bridge_center_y=eff_bridge_y,
        bridge_shift_y_m=bridge_shift_y,
        bridge_capacity_ok=bridge_capacity_ok,
        bridge_stair_risers=len(stairs),
        base_net_viewing_m2=base_net_viewing,
        required_viewing_area_m2=req_viewing_area,
        demand_channel_width_b=demand_channel_width,
        effective_channel_width_b=eff_channel_width,
        tier3_dry_strip_width_m=tier3_dry_strip_w,
        pavilion_shelter_demand_persons=shelter_demand_persons,
        required_shelter_area_m2=req_shelter_area,
        auto_pavilion_count=auto_pav,
        effective_pavilion_count=eff_pav_count,
        actual_pavilion_area_m2=actual_pav_area,
        pavilion_capacity_persons=pav_cap_persons,
        pavilion_shelter_deficit_m2=pav_deficit_m2,
        pavilion_capacity_ok=pav_capacity_ok,
    )


class DualPeriodEvaluator:
    """
    对应任务书硬性指标：
    1. 双时段行为流与停留统计（课间 10 分钟高峰 vs 上课平峰）；
    2. 环境/感知专项指标（叠水声景遮蔽、亭簇阴影、阅读节奏对齐度）；
    3. 多方案横向对比评价（「比较—修改」闭环）。
    """

    def __init__(self, params: SiteParameters):
        self.p = params
        self.site = SiteGeometryBuilder(params)
        self.water = WaterLoopModel(params, self.site)
        self.track = ShowcaseTrackModel(params)
        self.ground = GroundElementsModel(params)

    def evaluate_all(self, name: str = "V2") -> Dict[str, object]:
        plan = self.p.resolve_crowd_flow()
        ledger = self.site.compute_space_ledger()
        hyd = self.water.evaluate_hydraulics()
        kin = self.track.evaluate_kinematics(hyd["v_pool_mps"])
        el = self.ground.evaluate_elements(kin["emergence_x_m"])

        cap_gross_05 = ledger["standing_capacity_normal_05"]
        cap_net_05 = ledger["net_standing_capacity_05"]
        peak_passers_10min = plan.peak_flow_10min
        peak_dwell_demand = plan.peak_dwell_demand_persons
        peak_viewing_deficit = max(0, peak_dwell_demand - cap_net_05)
        comfort_viewing_deficit_m2 = max(0.0, plan.required_viewing_area_m2 - ledger["net_walkable_viewing_m2"])
        peak_density_m2_per_person = ledger["total_viewing_area_m2"] / max(1, peak_dwell_demand)
        peak_net_density_m2_per_person = ledger["net_walkable_viewing_m2"] / max(1, peak_dwell_demand)
        viewing_capacity_ok = peak_viewing_deficit == 0

        offpeak_dwell_persons = plan.offpeak_dwell_persons
        visit_duration_s = 360.0
        exhibits_seen_offpeak = min(
            kin["showcase_count"],
            max(1, int(round(visit_duration_s / max(1.0, kin["actual_spacing_m"] / self.p.showcase_speed_mps)))),
        )

        import noise_control
        weir_acoustic_db = noise_control.water_level(self.p, hyd["flow_m3h"])
        reading_comfort_score = 100.0 * math.exp(-((kin["reading_dwell_sec"] - 70.0) / 45.0) ** 2)
        flow_calm_score = 100.0 * math.exp(-((hyd["v_channel_mps"] - 0.20) / 0.22) ** 2)
        water_surface_pct = (ledger["channel_water_area_m2"] / max(1e-6, ledger["tier3_total_m2"])) * 100.0

        score = (
            0.20 * hyd["visible_ratio_pct"]
            + 0.22 * reading_comfort_score
            + 0.16 * (0.5 * flow_calm_score + 0.5 * water_surface_pct)
            + 0.14 * min(100.0, (ledger["total_viewing_area_m2"] / 140.0) * 100.0)
            + 0.14 * (100.0 if el["bridge_conflict_free"] else 30.0)
            + 0.14 * (100.0 if kin["submergence_feasible"] else 55.0)
        )

        crowd_flow = {
            "enabled": plan.enabled,
            "peak_flow_10min": plan.peak_flow_10min,
            "assumptions": {
                "east_entry_share": self.p.east_entry_share,
                "dwell_share": self.p.dwell_share,
                "peak_dwell_sec": self.p.peak_dwell_sec,
                "peak_burst_factor": self.p.peak_burst_factor,
                "bridge_unit_flow_pmm": self.p.bridge_unit_flow_pmm,
                "bridge_edge_buffer_m": self.p.bridge_edge_buffer_m,
                "target_viewing_m2_per_person": self.p.target_viewing_m2_per_person,
                "pavilion_shelter_share": self.p.pavilion_shelter_share,
                "pavilion_area_per_person_m2": self.p.pavilion_area_per_person_m2,
            },
            "bridge": {
                "east_peak_flow_per_min": round(plan.east_bridge_peak_flow_pm, 2),
                "required_width_m": round(plan.required_bridge_width_m, 3),
                "actual_width_m": round(plan.effective_bridge_width_m, 3),
                "width_deficit_m": round(plan.bridge_width_deficit_m, 3),
                "effective_center_y_m": round(plan.effective_bridge_center_y, 3),
                "shift_y_m": round(plan.bridge_shift_y_m, 3),
                "capacity_ok": plan.bridge_capacity_ok,
                "south_clear": el["bridge_south_clear"],
                "west_landing_ok": el["bridge_west_landing_ok"],
                "east_landing_ok": el["bridge_east_landing_ok"],
            },
            "stairs_and_steps": {
                "bridge_stair_width_m": round(plan.effective_bridge_width_m, 3),
                "bridge_stair_risers": el["bridge_exit_risers"],
                "bridge_stair_riser_mm": el["bridge_riser_height_mm"],
                "peak_dwell_demand_persons": peak_dwell_demand,
                "required_viewing_area_m2": round(plan.required_viewing_area_m2, 2),
                "net_walkable_viewing_m2": ledger["net_walkable_viewing_m2"],
                "viewing_capacity_05_persons": cap_net_05,
                "viewing_deficit_persons": peak_viewing_deficit,
                "comfort_viewing_deficit_m2": round(comfort_viewing_deficit_m2, 2),
                "effective_channel_width_b": round(plan.effective_channel_width_b, 3),
                "tier3_dry_strip_width_m": round(plan.tier3_dry_strip_width_m, 3),
                "viewing_capacity_ok": viewing_capacity_ok,
            },
            "pavilions": {
                "shelter_demand_persons": round(plan.pavilion_shelter_demand_persons, 2),
                "required_shelter_area_m2": round(plan.required_shelter_area_m2, 2),
                "actual_count": plan.effective_pavilion_count,
                "actual_area_m2": round(plan.actual_pavilion_area_m2, 2),
                "capacity_persons": plan.pavilion_capacity_persons,
                "shelter_deficit_m2": round(plan.pavilion_shelter_deficit_m2, 2),
                "capacity_ok": plan.pavilion_capacity_ok,
            },
            "all_capacity_ok": bool(
                plan.bridge_capacity_ok and viewing_capacity_ok and plan.pavilion_capacity_ok
            ),
        }

        return {
            "scheme_name": name,
            "ledger": ledger,
            "hydraulics": hyd,
            "kinematics": kin,
            "elements": el,
            "crowd_flow": crowd_flow,
            "dual_period": {
                "peak_10min_passers": peak_passers_10min,
                "peak_simultaneous_dwell": peak_dwell_demand,
                "peak_dwell_demand_persons": peak_dwell_demand,
                "peak_viewing_capacity_05": cap_net_05,
                "peak_viewing_capacity_gross_05": cap_gross_05,
                "peak_viewing_deficit_persons": peak_viewing_deficit,
                "peak_comfort_viewing_deficit_m2": round(comfort_viewing_deficit_m2, 2),
                "peak_space_per_person_m2": round(peak_density_m2_per_person, 2),
                "peak_net_space_per_person_m2": round(peak_net_density_m2_per_person, 2),
                "offpeak_simultaneous_dwell": offpeak_dwell_persons,
                "exhibits_viewed_per_6min_visit": exhibits_seen_offpeak,
                "cascade_acoustic_dba": round(weir_acoustic_db, 1),
                "water_surface_pct": round(water_surface_pct, 3),
                "flow_calm_score": round(flow_calm_score, 1),
                "reading_comfort_score": round(reading_comfort_score, 1),
            },
            "operation": noise_control.steady(self.p),
            "composite_score": round(score, 2),
        }


# R11：池底 -1.50 下 1.26 m 的北墙水下轨槽，槽底 -2.76 m；R8~R10b 为 0.65 m（槽底 -2.15 m）。
# 由下程墙面滑车 / 链轮罩底 -2.65 m 加 0.08 m 淤积余量反推（ShowcaseTrackModel.evaluate_kinematics）。
RAIL_TRENCH_DEPTH_M = 1.26


def build_default_comparison_schemes() -> List[Tuple[str, SiteParameters]]:
    """
    构建第二版「流觞曲水」4 组对照方案（含改前冲突基线 V2-0，满足任务书“比较—修改”闭环）：
    - V2-A (推荐定案): 全踏面慢漂 + 东移微拱石桥 + 池底重做时设 1.26m 北墙轨槽满足全下潜
      （R11：L 型支架使导轨 / 链轮罩 / 滑车整圈沉到水面下，下程最低 -2.65 m，槽底 -2.76 m）
    - V2-B (窄渠对照): 0.8m 窄渠 + 1.2m 干踏边，提高流速并增加临渠站立边
    - V2-C (快漂共振): 展柜速度提至 0.10 m/s（与水面接近同速），检验阅读时长衰减
    - V2-0 (改前基线): 石桥未东移 (x=26.2) 且桥面齐平 0.00m，暴露冲突与净空不足问题
    """
    trench = RAIL_TRENCH_DEPTH_M
    v2_a = SiteParameters(
        channel_width_b=2.00,
        showcase_speed_mps=0.04,
        bridge_center_x=31.60,
        bridge_center_y=6.70,
        bridge_deck_z=0.40,
        pool_trench_depth_m=trench,
    )
    v2_b = SiteParameters(
        channel_width_b=0.80,
        showcase_speed_mps=0.04,
        bridge_center_x=31.60,
        bridge_center_y=6.70,
        bridge_deck_z=0.40,
        pool_trench_depth_m=trench,
    )
    v2_c = SiteParameters(
        channel_width_b=2.00,
        showcase_speed_mps=0.10,
        bridge_center_x=31.60,
        bridge_center_y=6.70,
        bridge_deck_z=0.40,
        pool_trench_depth_m=trench,
    )
    v2_0 = SiteParameters(
        channel_width_b=2.00,
        showcase_speed_mps=0.04,
        bridge_center_x=27.20,
        bridge_center_y=8.55,
        bridge_deck_z=0.00,
        pool_trench_depth_m=0.00,
    )
    return [
        ("V2-A 全踏慢漂(推荐)", v2_a),
        ("V2-B 窄渠干湿并置", v2_b),
        ("V2-C 快漂同速对比", v2_c),
        ("V2-0 改前冲突基线", v2_0),
    ]
