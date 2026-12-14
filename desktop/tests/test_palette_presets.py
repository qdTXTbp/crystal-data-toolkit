# -*- coding: utf-8 -*-
"""色板与版式自测（v3）：色板完整性、未知名回落、默认行为不变、版式物理宽度。

默认行为不变是这次改造的硬约束：不传 palette 时，出图与改造前逐字节一致。
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import jws2csv as J          # noqa: E402
import svgkit                # noqa: E402
import server.core as C      # noqa: E402

ok = [0, 0]


def check(name, cond):
    if cond:
        ok[0] += 1
        print("  ok   " + name)
    else:
        ok[1] += 1
        print("  FAIL " + name)


HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")

print("=== 色板 ===")
check("五套色板齐全", set(svgkit.PALETTES) == {"okabe", "morandi", "npg", "tableau", "mono"})
for name, cols in svgkit.PALETTES.items():
    check(name + " 至少 8 色", len(cols) >= 8)
    check(name + " 都是合法 hex", all(HEX.match(c) for c in cols))
    check(name + " 无重复", len(set(cols)) == len(cols))

print("=== 取名 ===")
check("未知色板回落到 okabe", svgkit.resolve_palette("nope") == svgkit.OKABE_ITO)
check("空名字回落到 okabe", svgkit.resolve_palette(None) == svgkit.OKABE_ITO)
check("按数量循环取色", svgkit.resolve_palette("npg", 12)[10] == svgkit.PALETTES["npg"][0])
check("大小写不敏感", svgkit.resolve_palette("Morandi", 1) == svgkit.PALETTES["morandi"][:1])

print("=== 默认行为不变 ===")
check("overlay_color 默认第 1 色", J.overlay_color(0) == "#1f77b4")
check("overlay_color 默认第 2 色", J.overlay_color(1) == "#d62728")
check("overlay_color 超出仍按黄金角",
      J.overlay_color(9) == J.overlay_color(9, None))
check("传色板时换色", J.overlay_color(0, "morandi") == svgkit.PALETTES["morandi"][0])

print("=== 版式 ===")
for name in ("单栏", "双栏", "全页", "方形", "幻灯片"):
    check("版式 " + name + " 存在", name in svgkit.PRESETS)
check("幻灯片 254mm", svgkit.PRESETS["幻灯片"]["width_mm"] == 254.0)
cfg = svgkit.apply_preset("幻灯片", palette="npg", series=[1, 2, 3])
check("版式带出配色", cfg["colors"][0] == svgkit.PALETTES["npg"][0])
check("版式字号", cfg["font_size"] == 14.0)

print("=== 导出宽度（物理尺寸）===")
for preset, want in (("单栏", "83"), ("双栏", "171"), ("幻灯片", "254")):
    svg, _ = svgkit.plot_svg([("a", [0.0, 1.0, 2.0], [1.0, 2.0, 1.0], "#0072B2")],
                             xlabel="Raman", ylabel="Intensity", preset=preset)
    m = re.search(r'width="([0-9.]+)mm"', svg)
    check(preset + " 宽度 " + want + "mm", bool(m) and m.group(1).startswith(want))

print("=== 参数透传 ===")
q = {"palette": ["mono"], "preset": ["单栏"]}
plot = C.plot_from(q)
check("plot_from 透传 palette", plot.get("palette") == "mono")
check("plot_from 透传 preset", plot.get("preset") == "单栏")
check("plot_from 忽略未知键", "nope" not in C.plot_from({"nope": ["1"]}))

print("\n色板/版式自测：通过 %d 项，失败 %d 项" % (ok[0], ok[1]))
sys.exit(1 if ok[1] else 0)
