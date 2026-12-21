"""R10 · 360 × 160 mm 详图。节点按设计几何，活动件和防水层待打样。"""
import math

import numpy as np
from matplotlib.patches import Circle, Polygon, FancyArrowPatch

from draw_r9_nodes import sheet, note, leader, dimension, box, INK, MUTED, RUST, BLUE, STONE, LIGHT
from r8_metrics import default_params
from noise_control import operating_points

WATER = "#d6edf2"
BRONZE = "#cd9962"


def annotate_lines(ax, x, z, items, step=.11):
    for i, text in enumerate(items):
        head = text.startswith("※")
        note(ax, x, z-i*step, text.lstrip("※"), RUST if head else INK, 10.5 if head else 10, "left",
             weight="bold" if head else "normal")


def draw_weir(ax):
    sheet(ax, -1.7, -.96, 10, "02    跌水  /  首堰过流与池底分离", "剖面 · 视向北 · 东高西低")
    row = operating_points(default_params())[-1]
    crest = row["weir_crest_z"]
    t = row["sheet_mm"]/1000
    box(ax, -1.53, -.80, 1.45, .15, STONE, hatch="///")
    box(ax, .12, -.30, 1.64, .15, STONE, hatch="///")
    box(ax, -.08, -.80, .20, .80+crest-.006, LIGHT, hatch="..")
    box(ax, -.20, crest-.006, .32, .006, INK)
    box(ax, .12, -.15, 1.64, .15, WATER)
    box(ax, -.20, crest+.002, .32, -crest-.002, WATER)
    box(ax, -1.53, -.65, 1.45, .15, WATER)
    ax.plot([-.20, 1.76], [0., 0.], c=BLUE, lw=1.5)
    ax.plot([-1.53, -.08], [-.50, -.50], c=BLUE, lw=1.4)
    ax.plot([1.76, .12, .12, -.08, -.08, -1.53], [-.149, -.149, crest-.014, crest-.014, -.649, -.649],
            color=RUST, lw=1.6)
    u = np.linspace(0, 1, 48)
    zs = crest+.002+t - (.50+crest+.002+t)*u*u
    ax.fill_between(-.20-row["nappes"][0]["throw_m"]*u, zs-t*(1-.65*u), zs, color="#5ab2c9", ec=BLUE, lw=.7)
    ax.add_patch(Circle((-.132, crest-.025), .012, fc=BRONZE, ec=INK, zorder=6))
    box(ax, -.135, crest-.145, .006, .108, RUST)
    note(ax, .75, .345, "上池常水位  ±0.000   /   底 −0.150", BLUE, 11)
    note(ax, .92, .20, "←  216 m³/h    ·    堰净宽 2000    ·    堰前水深 150", BLUE)
    leader(ax, (-.18, crest), (-.71, .24), "316L 唇板 6 厚，出挑 120\n顶标高 −0.0645   /   堰上水头 64.5", RUST)
    leader(ax, (-.423, -.23), (-.885, -.11), "自由水舌  26.7  厚（起始估算）\n第 1、2、3 道落差 500 / 500 / 350", BLUE)
    leader(ax, (-.132, crest-.106), (.62, -.447), "翻齿组件收拢，详 08", RUST)
    leader(ax, (.055, -.64), (.83, -.69), "拟用 200 厚抗渗堰墙，防水层沿水侧上翻")
    note(ax, -1.04, -.44, "二池水面 −0.500", BLUE)
    note(ax, -.92, -.724, "底 −0.650", INK, bbox=dict(fc="white", ec="none", pad=1))
    note(ax, .1, -.883, "二、三池底板顶 −0.650 / −1.150。第三道唇端 x=24.56，回收 160，额定水舌落点 x≈24.275。", MUTED, 10)


def draw_teeth(ax):
    sheet(ax, 0., -.84, 10, "08    碎水齿板  /  分档运行与检修", "正立面 · 3 道同构 · 画收拢位")
    x, z = .165, .256
    box(ax, x-.09, z-.17, .09, .27, STONE)
    box(ax, x+2., z-.17, .09, .27, STONE)
    box(ax, x+.01, z-.065, 1.98, .053, STONE)
    for i in range(20):
        box(ax, x+.025+.10*i, z-.120, .05, .055, BRONZE)
    box(ax, x+.01, z-.012, 2.01, .024, MUTED)
    box(ax, x+2.02, z, .05, .2095, LIGHT)
    box(ax, x+2.015, z+.2095, .080, .080, RUST)
    dimension(ax, x, x+2., z+.19, "净宽 2000  /  20 齿，宽 50 × 深 55，节距 100")
    note(ax, 1.13, .069, "316L 可拆板 6 厚   ·   有效板宽 1980   ·   两边各让 10", INK)
    # Enlarged mechanism schematic, x positive east. 1:10 × 5 = 1:2.
    cx, cz, mag = 2.975, .24, 5.
    box(ax, cx-.068*mag, cz+.019*mag, .86, .006*mag, INK)
    box(ax, cx+.052*mag, cz-.45, .26, .45+.019*mag, STONE)
    for deg, color in ((0, MUTED), (100, RUST)):
        th = math.radians(deg)
        def point(u, v):
            return cx+mag*(u*math.cos(th)+v*math.sin(th)), cz+mag*(-u*math.sin(th)+v*math.cos(th))
        ax.add_patch(Polygon([point(a, b) for a, b in ((-.003,-.012),(.003,-.012),(.003,-.12),(-.003,-.12))],
                             fc=color, ec=color, lw=.8))
    ax.add_patch(Circle((cx, cz), .012*mag, fc=BRONZE, ec=INK, lw=.8))
    ax.add_patch(FancyArrowPatch((cx, cz-.39), (cx-.385, cz+.064), arrowstyle="-|>",
                                 connectionstyle="arc3,rad=-.45", color=RUST, mutation_scale=12))
    note(ax, 2.94, .468, "轴端剖面局部  1:2", MUTED, 11)
    note(ax, 2.742, -.102, "100°", RUST, 10)
    note(ax, 2.93, -.434, "Ø24 轴  ·  红线为工作位", RUST)
    annotate_lines(ax, .10, -.072, [
        "※01    三级泵档仍有 W < N−3 且允许翻齿时启用",
        "额定无齿 W = 58.2 dB(A)，一级参考点距第二水舌中点 2.22 m。意在增强 500–2000 Hz。",
        "三道同步，增益 +1 dB 为设计假设，待样板试验。低档、信号故障或断电时复位。",
        "※02    北颊干侧 24 V 减速执行器，密封传动盒，回位弹簧及双限位",
        "轴心位于唇端内 68、唇面下 25，转 100° 伸出约 50。末堰唇端回收 160，留深 175 翻板槽。",
        "※03    检修前切断执行器和主泵，机械锁止，分池排水，拆北驱动盒，整套上提清藻。",
        "查齿口毛刺、轴封、绝缘和限位，再低档试水。防夹、扭矩、耐蚀与有效增益待复核。",
    ], .107)
