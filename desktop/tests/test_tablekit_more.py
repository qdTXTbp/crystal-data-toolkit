# -*- coding: utf-8 -*-
"""M8 表格补全：多级表头、数值格式化、透视表、长宽表转换、表格转图。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tablekit as T   # noqa: E402

ok = [0, 0]


def check(label, cond, extra=""):
    if cond:
        ok[0] += 1
        print("  [OK] %s %s" % (label, extra))
    else:
        ok[1] += 1
        print("  [FAIL] %s %s" % (label, extra))


print("=== 数值格式化 ===")
check("整数不补零", T.format_number(12) == "12", T.format_number(12))
check("四位有效数字", T.format_number(1.234567, 4) == "1.235", T.format_number(1.234567, 4))
check("括号不确定度", T.format_number(1.2341, sigma=0.005) == "1.234(5)",
      T.format_number(1.2341, sigma=0.005))
# 不用 1.25 这种正好卡在中间的值：%.1f 是银行家舍入，1.25 会得到 1.2
# 这里验的是格式，不是舍入规则
check("不确定度到 0.1 位", T.format_number(1.26, sigma=0.1) == "1.3(1)",
      T.format_number(1.26, sigma=0.1))
check("整数位不确定度", T.format_number(1234.4, sigma=3) == "1234(3)",
      T.format_number(1234.4, sigma=3))
check("百分比", T.format_number(0.873, style="percent") == "87.3%")
check("非数字原样返回", T.format_number("n/a") == "n/a")

print("=== 显著性标记 ===")
check("LaTeX 上标", T.sig_mark("12.3", "a") == "12.3$^{a}$", T.sig_mark("12.3", "a"))
check("HTML 上标", T.sig_mark("12.3", "ab", style="html") == "12.3<sup>ab</sup>")
check("纯文本直接拼", T.sig_mark("12.3", "a", style="txt") == "12.3a")
check("空标记不动", T.sig_mark("12.3", "") == "12.3")

print("=== 透视表（求和要对）===")
rows = [
    {"相": "A", "样品": "s1", "强度": 10},
    {"相": "A", "样品": "s1", "强度": 20},
    {"相": "A", "样品": "s2", "强度": 5},
    {"相": "B", "样品": "s1", "强度": 7},
]
piv = T.pivot(rows, "相", "样品", "强度", how="sum")
check("行键 2 个", len(piv["index"]) == 2, piv["index"])
check("列键 2 个", len(piv["columns"]) == 2, piv["columns"])
check("A×s1 = 30", abs(piv["cells"][("A", "s1")] - 30) < 1e-9, piv["cells"][("A", "s1")])
check("B×s2 缺失", ("B", "s2") not in piv["cells"])
piv_mean = T.pivot(rows, "相", "样品", "强度", how="mean")
check("均值 A×s1 = 15", abs(piv_mean["cells"][("A", "s1")] - 15) < 1e-9)
check("计数 B×s1 = 1", abs(T.pivot(rows, "相", "样品", "强度", how="count")["cells"][("B", "s1")] - 1) < 1e-9)

tbl = T.pivot_to_table(piv, "相", "强度")
check("透视表转表格：列数 = 1 + 列键数", len(tbl.headers) == 3, tbl.headers)
check("缺失格子留空而不是 0", "" in tbl.rows[1], tbl.rows[1])

print("=== 长宽表转换 ===")
long_rows = [
    {"样品": "s1", "指标": "峰位", "值": 520},
    {"样品": "s1", "指标": "强度", "值": 100},
    {"样品": "s2", "指标": "峰位", "值": 523},
    {"样品": "s2", "指标": "强度", "值": 88},
]
wide, vars_ = T.long_to_wide(long_rows, "样品", "指标", "值")
check("宽表 2 行", len(wide) == 2)
check("拆出 2 个变量列", sorted(vars_) == ["峰位", "强度"], vars_)
check("s1 峰位 = 520", wide[0]["峰位"] == 520, wide[0])
back = T.wide_to_long(wide, "样品")
check("转回长表 4 行", len(back) == 4, len(back))
check("往返后数值一致",
      sorted((r["样品"], r["variable"], r["value"]) for r in back) ==
      sorted((r["样品"], r["指标"], r["值"]) for r in long_rows))

print("=== 表格转图 ===")
tb = T.Table(["x", "y1", "y2"], [["1", "2.5", "3"], ["2", "5", "6"], ["3", "7.5", "9"]])
series = T.table_to_series(tb, x_col=0)
check("得到两条曲线", len(series) == 2, len(series))
check("第一条 x 正确", series[0][1] == [1.0, 2.0, 3.0], series[0][1])
check("第一条 y 正确", series[0][2] == [2.5, 5.0, 7.5])
_bad = False
try:
    T.table_to_series(T.Table(["a", "b"], [["x", "1"]]), x_col=0)
except ValueError:
    _bad = True
check("非数值列报错", _bad)

print("=== 多级表头 ===")
g = T.GroupedTable([("温度", 2), ("结果", 2)],
                  ["T", "单位", "强度", "误差"],
                  [["25", "C", "1.2", "0.1"]], caption="分组表")
tex = g.to_latex()
check("有 multicolumn", "multicolumn{2}{c}{温度}" in tex, tex.splitlines()[:6])
check("子表头都在", all(k in tex for k in ("T", "单位", "强度", "误差")))
_bad2 = False
try:
    T.GroupedTable([("A", 3)], ["x", "y"], [["1", "2"]])
except ValueError:
    _bad2 = True
check("跨列数与列数不符报错", _bad2)

print("\n表格补全自测：通过 %d 项，失败 %d 项" % (ok[0], ok[1]))
sys.exit(1 if ok[1] else 0)
