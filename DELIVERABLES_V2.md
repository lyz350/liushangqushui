# 流觞曲水 V2 · 成果清单与任务书对照

> 对照 `命题二任务书、模型及图纸/微观空间_感知-生成与创造命题二任务书.pdf` 第三节（共同设计要求）与第六节（成果要求）。
> 所有图纸由本目录脚本从 `liushang_core.SiteParameters`（V2-A）派生；修改记录见 `git log`。

## 1. 差距表（补齐后）

| 任务书要求 | 状态 | 证据文件 |
|---|---|---|
| 实测平面、关键尺寸、标高 | 部分 | 平面尺寸取自 `ABCD楼.dwg`；标高按整合书设计值（石子与灌木覆盖，无法实测，见 AGENTS.md） |
| 现场照片 | **待品丞补** | 展板 B1-02、PPT 场地页留有占位框 |
| 两个时段的通行与停留记录 | **待品丞补** | 现用模型假设值（课间 165 / 95 人、平峰 24 人），图上均已注明「待实测替换」 |
| 一项环境或行为分析 | 待实测 | [三档声景](v2_noise_control.png)、四听点与日模拟，阅读停留与速度比见 `v2_ledger_and_kinematics.png` |
| 到达方向、连续通行带、出入口 | 已有 | `v2_site_context.png`、`v2_circulation_and_widths.png` |
| 面积分配与容量（互斥账本） | 已有 | `v2_ledger_and_kinematics.png`、CAD 总平面分区面积标注 |
| 方案比较与取舍依据 | 已有 | V2-A/B/C/0 四方案（`v2_masterplan_and_sections.png` 面板 4、展板 B1-05） |
| 数据驱动的生成、比较与修改 | 沿用 R10 原生定义 | `build_gh_definition.py`、`v2_gh_parametric_flow.png`。规格盒不含石栏，见 §6 |
| 草图或模型过程 | **待品丞补** | 手绘草图 / 工作模型照片 |
| 场地关系图 | 已有 | `v2_site_context.png`（DWG 对位底图） |
| 主要平面（尺寸、标高、功能） | 已有 | `cad/V2_01_总平面_1to100.dxf` |
| 必要立面 | 已有 | `cad/V2_05_北墙轨道展开立面_1to100.dxf`、沿环展开立面 |
| ≥2 个关键剖面 | 已有 | `cad/V2_02_剖面AA_1to50.dxf`、`V2_03_剖面BB`、`V2_04_剖面CC` |
| 轴测或分解图 | 已有 | `v2_axonometric_exploded.png` |
| 材料、连接、构造节点 | 已有 | `v2_tectonic_nodes_1to20.png`、`TECTONICS_AND_A1_BOARDS_V2.md` |
| 照明、排水、临边、撤展后日常使用 | 已有 | `TECTONICS_AND_A1_BOARDS_V2.md` 追问 2/5、`MAINTENANCE_V2_检修与水质.md` |
| 2 个人体尺度使用场景 | 已有 | `v2_scene1_peak_cascade.png`、`v2_scene2_offpeak_reading.png` |
| ≥2 张 A1 竖版展板（含电子版） | 已有 | `boards/流觞曲水_V2_A1展板x2.pdf` + 两张 PNG |
| 完整数字模型 | 已有 | `liushang_qushui_v2.3dm`、`liushang_qushui_v2_detailed.3dm` |
| CAD | 已有 | `cad/*.dxf`（mm，局部原点 = DWG (3059395, 1467738)） |
| 汇报 PPT | 已有 | `boards/流觞曲水_V2_汇报.pptx` |
| 源文件 | 见 §6 | 全部 `*.py`、Three.js 源码，原生 `.gh/.ghx` 沿用已重建的 R10 版 |
| 保留阶段反馈与修改记录 | 已有 | §6、汇报「评图反馈与修改」及已合入阶段的 `git log` |
| 小组分工 | **待品丞补** | — |
| 整合书 §10-8 水下轨道、泵检修与水质 | 已有 | `MAINTENANCE_V2_检修与水质.md`、`v2_maintenance_and_water_quality.png` |
| 设计矛盾与解决选项（答辩补充） | 已有 | `CONFLICTS_AND_OPTIONS_V2.md`、`boards/v2_conflict_options.png`；展板 A1-02 附录 B2-12 |

## 2. 重新生成

在目标工作树根目录用 cmd、指定 Python 3.14 和现有依赖。平面交叠与扫掠离线检查使用 Shapely 2.x，原生 GH 运行无需该库。不要设置 PYTHONIOENCODING。先记测试基线，出图后再全测。DWG 对位图依赖本地 `_dwg_cache/ABCD_aligned_*.3dm`，缺失时沿用已对位的场地底图。没有新 GH 截图时只用 `stitch_gh_canvas.montage` 重拼现有组图。R10b 沿用已重建的 R10 原生定义。Cycles 重渲后再排最终版，清单见 §6.1。

```bat
set "PYTHONUTF8=1"
if not exist .pytest_cache mkdir .pytest_cache
python -m pytest -q --basetemp=.pytest_cache/basetemp
python liushang_simulation.py
python export_rhino_3dm.py && python export_r8_v6.py
python r8_metrics.py && python r9_details.py && python r10_checks.py
python draw_construction_nodes_and_a1.py
python export_cad_dxf.py && python export_r9_cad.py
python draw_axonometric.py && python draw_scenes_and_circulation.py && python draw_site_context.py
python conflict_analysis.py && python draw_maintenance.py && python draw_noise_control.py
python r8_theme_board_search.py && python r8_board_graphics.py
python draw_v4_sightlines.py
python draw_r8_v6.py --cmp
rem 仅在 Rhino 8 环境重建。取得新截图后运行下一行的拼图脚本
rem powershell -File run_gh_build.ps1 -Capture
rem python stitch_gh_canvas.py
python draw_gh_sweeps.py && python draw_conflict_options.py
python web_threejs/scripts/export_scene.py
pushd web_threejs
npm test && npm run build
popd
python clash_check.py
python zfight_check.py liushang_qushui_v2.3dm liushang_qushui_v2_detailed.3dm web_threejs/public/scene_data.json
python compose_a1_boards.py final && python build_report_ppt.py
python -m pytest -q -rs --basetemp=.pytest_cache/basetemp
```

## 3. 已发现的设计矛盾与推荐选项

见 [方案比选](CONFLICTS_AND_OPTIONS_V2.md)、[四联图](boards/v2_conflict_options.png) 和 `conflict_metrics.json`。八区合计 426.72 m²、误差 0，曲岸减少 8.61 m² 计分水面，V2-A 从 96.34 调整为 95.22。

| # | 矛盾 | 关键量化 | 推荐 |
|---|---|---|---|
| 1 | 檐廊到桥东端 | 边带净宽 0.60 m，原镜池投影占 0.63 m² | 现行东端 3 踏面、4 踢面，场外接驳待核。两侧全长 1.10 m 石栏及 V4 见 §6 |
| 2 | 系统水量漏计北墙轨槽 | 28.68 → 67.29 m³，周转 8.0 → 18.7 min | 旁路过滤 25 m³/h，8.9 次/天。补水约 2.05 m³/d |
| 3 | 泵扬程未计过滤 | 全流量过滤 4.15–8.55 m、轴功率 3.76–7.74 kW，砂缸 8.64 m² 放不进泵房 | 主循环 3.0 kW 变频一用一备 + 旁路过滤泵 1.1 kW，脏堵工况须清污 |
| 4 | 池沿够不到柜 | 池沿到柜面 1.83 m，L 约 65.3 kg | 西检修挑台 1.60 × 1.53 m（面 −1.00）+ 可拆栏杆与移载托架，按 L 可潜余量 +0.03 m |
| 5 | 镜池容量有限 | 满容 0.756 m³，只占 30 年 1 h 雨量 33.6 m³ 的 2.25% | 镜池作溢流口。主池 −1.25 / −1.10 两级溢流，停泵后估 20.17 m³，不利约 18.02 m³，配 DN200 |

原泵房东北角与二级台阶区的 0.079 m² 问题留待专业核定，R9b 井口和凹位不动。−1.35 是运行水位，误作停泵水位将令最高柜可潜校验差 20 mm。

## 4. R8（TK-7Q4M-R8）局部竹铺装 / 东桥中式石桥 / 竖向展板

**现行定案。** ① 仅亭 1 下竹铺装。② 东桥浅石拱。③ **R10b 定案**，按老师意见加强防护，品丞 12 月 14 日确认两侧全长 1.10 m 石栏，V4 改从一级台阶看三跌。④ 主题板高 1.30 m。⑤ 导览板单面。每个对照模型只换一个开关。

浅石拱的代价与未核项如实记录：桥面 +0.40 锁定，拱脚落 +0.05 压顶，**水面净空（50 mm 网格采样）最低 0.062 m（x ≈ 32.96，东岸水边理论最小约 0.050 m；约 37.5–37.7% 水面宽低于 0.20 m 基准，属品丞取舍后现状）**，拱顶 0.24 m；0.10 m 浅石拱拱圈承载力与拱脚水平推力已作方案估算，待结构专业复核。

重生成（沙盒，均为 Python；Rhino 8 `.ghx` 重建另跑）：

```bash
python export_r8_v6.py            # 根目录详细模型与 _out/…_jian_v6.3dm + 4 个对比项
python r8_theme_board_search.py   # 主题板选位推演 -> _out/r8_theme_board_search_v6.json
python r8_metrics.py              # 模型采样：净空 / 净宽 / 石栏 / 余宽 / 视线 -> _out/r8_metrics_v6.json
python r8_board_graphics.py       # 两块竖板板面试排稿
python draw_v4_sightlines.py      # 详细实体深度投影 -> _out/r10b_v4_visibility.png
# WSL 另行出人视图。R10b 仅更新受影响的机位，见 §6。
python draw_r8_v6.py              # 定案总平面 r8_masterplan_v6.png
python draw_r8_v6.py --cmp        # + 三张取舍对照图（需先有定案后的人视图与对照渲染）
```

| 构件 | 模块 / 开关（`SiteParameters`） | 主模型（定案） | 对比项（回溯） |
|---|---|---|---|
| 竹铺装 | `bamboo_paving.py` / `bamboo_paving_sites = ("pavilion_1",)` | 亭1 下 2.26 m²（边界 = 柱础内缘，板宽 137 / 缝 6 / 收口 3 mm，板面与石面齐平，托盘 -0.050） | `…_opt_bamboo_double.3dm`：+ 南臂阅读台1 前 |
| 东桥 | `stone_bridge.py` / `east_bridge_style="arch"`、`east_bridge_rail="full"` | 跨 2.80、矢高 0.19、拱脚 +0.05。全长 1.10 石栏。栏板间 1.35，望柱间 1.29 m，低于需求 1.3425 m，属品丞 12 月 12 日接受的取舍 | `…_opt_beam.3dm` 石梁、`…_opt_low_span.3dm` 低栏 |
| 竖向展板 | `display_boards.py` / `display_boards_enabled = True`，位置 `DISPLAY_BOARDS` | 单面导览板（镜池内对檐廊 12–13 柱间，檐廊余宽 1.34）+ 主题板顶 1.30（一级东南袋状空间，北余 1.71 / 东余 1.10）；保留 3 座 S1 阅读台 | — |

桥中三池、三堰口与东浮出段七组等权，站 / 坐 / 儿童的可见率从 1.05 m 全栏的 18.6 / 11.4 / 11.4% 变为 1.10 m 全栏的 14.0 / 11.4 / 11.4%。低栏对照保留 0.65 m 低段，西侧高栏同步升至 1.10 m，结果为 33.1 / 26.4 / 15.0%。加三足樽前后在相同全栏条件下保持不变。桥中统计不含水舌。

core 的桥规格（3.80 × 1.40、中心 y 6.70、桥面 +0.40、西 6 级）、分区账本与净观赏面积 119.02 m² 均未改。core 账本里的「桥底净空 0.20」是规格盒值，不代表浅石拱主模型。GH 定义里的桥仍是规格盒，竹铺装与竖板未进 GH。
同机位石栏比较使用 `Compare_Bridge_Rail`。两张正式输入为 `_out/_r10b_cmp_bridge_full.png` 和 `_out/_r10b_cmp_bridge_low_span.png`。缺图时明确标出 R10 旧高栏占位。新 V4 独立输出，见 §6。
新图层：`L4_Bamboo_Paving`、`L4_Display_Boards`（石桥沿用 `L4_East_Stone_Bridge`）；`clash_check.py` 把三类前缀纳入新构件检查，并检查各自内部零件互不穿插。


## 5. R9 评图深化（TK-7Q4M-R9）

先看 `v2_tectonic_nodes_1to20.png`。放大原图如下，节点 01 为 420 × 210 mm，02–06、08 为 360 × 160 mm（07 于 R13 撤销），实际大小打印，A1 嵌图和 PPT 为缩印。CAD 仍按西南局部原点，平面与剖面在同一张图中上下排布，模型空间单位 mm。

| 节点 | 原比例 PDF | 局部 CAD 与预览 | 数据 |
|---|---|---|---|
| 03 浅拱与全长石栏 | [1:20](v2_node03_arch.pdf) | `cad/V2_06_东桥_1to20.dxf` 和同名 PNG | `r9_details.json → bridge`、[拱脚简算](R9_ARCH_ESTIMATE.md) |
| 04 井框 1360 方、净口 1300 方 | [1:20](v2_node04_hatch.pdf) | 总平及 `cad/V2_07_亭1竹面_1to10.dxf`、同名 PNG | `pump_room.py`、`python pump_clearance.py` |
| 05 亭 1 铺装 | [1:10](v2_node05_paving.pdf) | `cad/V2_07_亭1竹面_1to10.dxf` 和同名 PNG | `paving`、`bamboo_paving.field_parts` |
| 06 两块竖板 | [1:20](v2_node06_boards.pdf) | 柱脚 1:5 见 PDF | `boards`、`display_boards.Board.parts` |

### 材料表（主模型，单位 mm）

| 位置 | 用材及做法 | 数量或规格 | 图层 / 量取依据 |
|---|---|---|---|
| 拱圈、桥面 | 花岗岩分券，烧面横条石 | 11 块含 06 拱心石，圈厚 100。8 块面石厚 60，缝 5 | `L4_East_Stone_Bridge`，`stone_bridge.arch_parts` |
| 斜座、石栏 | 青石承推斜座，花岗岩望柱、华板、短柱与寻杖 | 两端座底各 120，望柱 140 方，华板厚 80，短柱 80 方，寻杖顶高 1100 | 同层 `Skewback`、`Post`、`Panel`、`Baluster`、`Xunzhang` |
| 亭 1 | 户外重组竹、铝龙骨、316L 暗扣 | 板 1574 × 137 × 20 共 10 块，龙骨 40 × 30 共 5 根，45 个扣脊 | `L4_Bamboo_Paving` |
| 导览 / 主题 | 青石座、炭化竹柱、单面烤瓷板 | 柱 70 × 90，芯厚 30，面厚 2，板宽 1200 / 1000 | `L4_Display_Boards` |
| 两板连接 | 316L 柱靴与背压条、3000 K 灯 | 靴厚 6，压条 40 × 6，灯长 1080 / 880 | 同层 `Shoe`、`Cheek`、`Retainer`、`Downlight` |

- 评图采用 `build_default_comparison_schemes()[0]`，含 0.65 m 深槽。西侧无坡道，直跑楼梯旁另有三站升降平台。基线字段 `step_free_route_to_lower_tiers` 默认 True，关闭升降平台才为 False，表示几何连通，规范适用性待核。
- 现行构造见手册节点 3–6。旧梁桥、单坡亭、旧诗牌和根目录早期 `render_view*.png` 只作历史记录。基础、排水坡、隐蔽锚固为图示假设，设计标高与人流待实测替换。
- R9 的井口与竖向交通保留。R10 另见下节。

## 6. R10 评图反馈

2026-12-14 · TK-7Q4M-R10。面积账本与标高沿用上轮。运行假设、听点、泵与日曲线见[设计说明](DESIGN_V2_流觞曲水.md)，维护顺序见[检修与水质](MAINTENANCE_V2_检修与水质.md)。

| 反馈 | 现行做法与验收 | 对应产物 |
|---|---|---|
| 展品尺度 | 19 座等中心距轨道柜，5 S 图纸、10 M 单体、4 L 群体。R10–R12 曾另加一座定点主展品（R10 三足樽、R12 柱跨主展柜），R13 已删去，见 §8。最高柜余 30 mm，3 m 窗口仍停留 75 s | [轨道](v2_node01_track.pdf)、A-A、`r10_checks.json` |
| 曲岸 A | 七矶交错伸出 0.82 m，净宽 1.18 m，深色曲带宽 160 mm。额定渠首抬 20.74 mm，缘石余 29.26 mm。桩号可见 68.55 m，占 83.95%。关 `curved_banks` 得直渠 | `channel_banks.py`、`water_detail.py`、`_out/…_opt_straight.3dm`、[总平](v2_masterplan_and_sections.png) |
| 水面闪烁 | 实挖三池、单设池底，镜池和衬板边界退让，导轨避开衬板。基础和详细 3dm、四个对照及 Web 回读核同向异材质可见共面面积 >0.01 m² | `zfight_check.py`、[堰与池底](v2_node02_weir.pdf) |
| 护栏 | 桥面与踏步前缘线至寻杖顶竖量 1.10 m，栏底 100 mm 连续封实，最大净缝约 85.7 mm。按本处落差满足三项高度数值，**用地归类和防攀构造待报审核定** | [节点 03](v2_node03_arch.pdf)、[条文核对](TECTONICS_AND_A1_BOARDS_V2.md#石栏逐条核对)、`_out/r8_metrics_v6.json` |
| 噪声驱动 | 额定校核 216 m³/h。运行 130/173/216 m³/h，光滑堰假设 56.0/57.2/58.2 dB(A)。只在最高档仍不足时翻齿，假设增 1 dB(A)，待样板试验。南臂不能达到目标 | [声景分析](v2_noise_control.png)、[齿板节点](v2_node08_teeth.pdf)、B1-04、汇报 |

### 模型与复核

- 基础和详细模型、`_out/…_jian_v6.3dm` 以及四个对照见 §2、§4。保留历史文件后缀 v6。详细模型新增 R10_1_Zun、R10_2_CurvedChannel 两个命名视图。Three.js 数据由 `web_threejs/scripts/export_scene.py` 生成，按每座柜的档位和外包尺寸运动。
- GH 保留两个 Python 3 组件。环境噪声 59 dB(A)、允许翻齿 1、曲岸 1、伸出 0.82 m。R10 已在 Rhino 8 重建，见 `gh_build_report.json` 中的 43 项 `compare_with_core`、6 组 `r10_sweep` 和 `r10_jet_check`。GH 东桥为规格盒，R10b 栏高和命名相机均不进入定义。
- 交付图含八节点原比例 PDF、七份 DXF 及预览、两张 A1 和 27 页汇报。实地照片、观察记录与噪声数据待实测。

### 6.1 R10b · 东桥和 V4

2026-12-14 · TK-7Q4M-R10b。堰口净宽保留 2.00 m。双侧全栏的分段几何量测见 `bridge_main.rail.as_built`，各方案分姿态数据见 `bridge_view_summary`。跨内双栏体积 0.447088 m³，满载单端水平推力约 104.34 kN，待结构复核。节点 03、CAD 01 / 04 / 06 和[简算](R9_ARCH_ESTIMATE.md)同版。

- 详细 3dm 的 `R8_4_Tier1_Cascade` 与 Web 按钮 V4 共用站姿眼点 (21.50, 5.75, +0.60)、目标 (26.00, 9.15, −0.90) 和 26 mm 镜头。两侧石栏保持原材质。`_out/r8_metrics_v6.json` 的 `v4.samples` 记录池面、堰口、出水点与每道 351 点水舌的可见检查。三道斜片依次可见 297 / 351 / 346 点。
- A1-02 的 B2-02 与汇报第 19 页优先用 `_out/r10b_view4_tier1_cascade.png`。正式渲染到位前用[同视点实体投影](_out/r10b_v4_visibility.png)。B2-08 单独呈现北栏遮挡剖面。旧桥上机位仅供栏高比较。
- WSL 按 `render_r8_v6.py --only` 分组并用 `--views` 限定机位。主组 V1、V3、V4、V6、桥面比较，石梁组 V3、V6，低栏组桥面比较，曲岸与直渠两组各 V8。十张全部完成后依次执行 `python draw_r8_v6.py --cmp`、`python compose_a1_boards.py final`、`python build_report_ppt.py`。Windows GPU 日景截图名随视角改为 `06_v4_tier1_cascade.png`。

## 7. R12 主展柜与 R11 收口

> **R13 注**：本节主展柜相关条目（主展柜、视线、新校验渲染、接口兼容）已被 §8 取代，仅作历史记录；`zun_display.py`、`v2_node07_zun.pdf`、`r10_checks.json → zun` 均已删除。滑车北净距与原生 GH 两项仍有效。

2026-12-19 · TK-7Q4M-R12。品丞审图后认为三足樽与全场直线折面、R11 暗框方盒语言割裂，明确可不保留老师原形态。设计见[设计说明 §3.1](DESIGN_V2_流觞曲水.md)，构造原见节点 07（R13 已撤）。

| 项 | 现行做法与验收 | 对应产物 |
|---|---|---|
| 主展柜 | 柜心 (11.70, 7.45)。玄武岩水下台基 2.60 × 1.00（一柱跨，x 10.40–13.00，顶 −1.40）、玄武岩台座出水 0.10（−1.25）、30 mm 暗钢框超白柜 1.80 × 0.60（顶 −0.66）、暖灰金山石内台与铸青铜方尊。台基南距池缘 0.35、北距轨槽 0.33、距浮柜扫掠 0.48 m；到全圈运动件三维最小 0.506 m | `zun_display.py`、`liushang_core.MAIN_SHOWCASE`、`r10_checks.json` → `zun` |
| 视线 | 桥中 63 组可见率不降（14.0 / 11.4 / 11.4%）；南路 / 一级站 / 一级坐看上轨，主展柜（含玻璃）遮挡长度 0；展品 3×3 点南路 9/9，一级 6/9（中排被 30 mm 南顶框压线） | 同上 |
| 滑车北净距 | `CARRIAGE_Y` (0.09, 0.01) → (0.11, 0.03)：滑车南移 20 mm，北面到北衬板 10 → 30 mm，半步长下界 0.025 m。导轨 / 链轮罩 / 滑车顶 −1.44、水平臂顶 −1.49、最低 −2.65、槽底 −2.76、DN250 与轨槽构件净距、相邻柜 0.11 m 均不变；评分 95.04、可见率 83.07%、水量、槽深不变 | `liushang_core.ShowcaseTrackModel`、`r10_checks.json` → `track` |
| 原生 GH | L3「XZ 闭环轨道」输出 = 展柜环路 Move(−BracketDrop) 的水下导轨环路；滑车点、L 型水平臂与立臂分开输出；`compare_with_core` 增 `rail_z_up_m / rail_z_down_m` | `build_gh_definition.py`；`.gh/.ghx` 待 Rhino 8 重建 |
| 版本标识 | Web HUD 与标题 `V2·R12`，`scene_data.json` 的 `meta.task = TK-7Q4M-R12`、`source_commit` 指向 R12 源码提交 | `web_threejs/` |
| 新校验渲染 | `R12_Pool_MidAerial`（仅渲染机位）：二级西南上空俯看主池中段，主展柜、浮柜队列与柱廊同框 | `_out/r12_pool_mid_aerial_main_showcase.png` |

- 接口兼容：`zun_display.zun_parts()`、`SiteParameters.zun_x / zun_y`、命名视图 `R10_1_Zun`、`r10_view1_zun.png`、`v2_node07_zun.pdf` 沿用旧名，内容均为主展柜；部件统一为 `MainShowcase_*`。
- 沙盒条件：无真 Shapely，`r10_checks.py`、`zfight_check.py` 与 pytest 用 `~/work/_jian_tools/shim` 凸片替身运行，已知替身缺 `buffer / covers` 的用例记为失败而非通过。`draw_axonometric.py` 依赖 Windows 字体、`run_gh_build.ps1` 依赖 Rhino 8、GPU Playwright 依赖 Windows，均待宿主机补跑。

## 8. R13 删去独立主展柜（同步）

2026-12-21 · TK-7Q4M-R13-SYNC。队友在 GitHub 仓库 `fb02d2d` 直接从 `liushang_qushui_v2.3dm`（158 → 139）、`liushang_qushui_v2_detailed.3dm`（1247 → 1228）与 `web_threejs/public/scene_data.json`（`batches` 88 → 82，`object_counts.rails` 29 → 10）删去了全部 19 个 `MainShowcase_*` 部件，并把 Web 左下角改为「演示倍速」`speed-slider`（1×–40×，默认 15×）与「环境噪声」`noise-slider`（40–75 dB，默认 65 dB，`physK` 0.85–1.15 联动水声、泵流量、池水 / 渠道流速、水面 `uSpeed` 与展柜速度）。本轮把源码、出图、测试与文档同步过来。

| 项 | 现行做法与验收 | 对应产物 |
|---|---|---|
| 模型 | 不再生成 `MainShowcase_*` / `Zun_*`；源码重出基础模型 139、深化模型 1228 个对象，与队友删减版对象名、顺序、包围盒、图层与命名视图逐项一致 | `export_rhino_3dm.py`、`detailed_3d_model.py`、两份 `.3dm` |
| 接口 | 删 `zun_display.py`、`liushang_core.MAIN_SHOWCASE`、`SiteParameters.zun_x / zun_y`（`.gh` / `.ghx` / GH 生成器无引用）；保留命名视图 `R10_1_Zun` 与 `r10_view1_zun.png` 旧名，仅为 Web / 渲染接口兼容，画面为主池中段与浮柜队列 | `liushang_core.py`、`render_r8_v6.py` |
| 碰撞 | 撤「主展柜台座入浅水」允许规则，任何立在浅水池里的固定件都按碰撞计；`python clash_check.py` 0 报警 | `clash_check.py`、`test_clash_check.py` |
| 校核 | `r10_checks.json` 撤 `zun` 段与 `track.static_m` 中两项台座净距，其余数值不变 | `r10_checks.py`、`r10_checks.json` |
| 视线 | A-A 与场景二改望上程浮柜中心 (y 8.15, z −0.80)：阅读台斜顶上方净空 0.249 m；南路 15.5°、一级 25.8°；场景二轮椅 19.5°、站姿 20.6° | `cad/V2_02_剖面AA_1to50.*`、`v2_scene2_offpeak_reading.png` |
| 节点 | 节点 07 撤销，删 `v2_node07_zun.pdf`；总图第 7 格为「已撤」说明，编号不复用（是否重排编号待品丞定） | `v2_tectonic_nodes_1to20.png` |
| Web | `export_scene.py` 去 cup_path 的 `Main_E / Main_W` 绕行点，`meta.task = TK-7Q4M-R13-SYNC`，`_out/` 贴图缺失而 `public/textures/` 已有时跳过拷贝；V7 改称「主池中段浮展」（保留 `id: "zun"` / `R10_1_Zun`）；`npm test` 改验主展柜 0 件、rails 仅导轨链轮 10 件、19 浮柜与直行 cup_path；`verify_playwright.py` 的 HUD 步骤改为拖动两条滑杆并核 `speed = 倍速 × physK` 与 `uSpeed` 联动 | `web_threejs/` |
| 校验渲染 | `R12_Pool_MidAerial` 机位不变，输出改名 `_out/r13_pool_mid_aerial.png` | `render_r8_v6.py` |

- 队友的 `hud.ts`、`hud.css`、`app.ts`、`water.ts`、`main.ts`、`rig.ts` 未改动。HUD 标题仍为 `V2·R12`（在 `hud.ts` 内，按约定不动）。
- 沙盒内轴测图 `v2_axonometric_exploded.png` 用 Noto Sans CJK 重出（脚本写死 Windows 雅黑路径，沙盒用仓库外包装脚本替换字体）；雅黑版、`run_gh_build.ps1`、真 Shapely 全量 pytest、`zfight_check.py` 与 Playwright `--gpu` 待 Windows 补跑。
