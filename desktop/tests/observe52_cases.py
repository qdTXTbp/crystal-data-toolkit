"""Bundled teaching workflows. Each group begins in its own fresh library."""


def action(task, frame, event, expect=None, **extra):
    if isinstance(event, str):
        event = ["tap", event]
    return dict(task=task, frame=frame, action=event, expect=expect, **extra)


def raman(frame, event, expect=None, **options):
    return action("拉曼", frame, event, expect, **options)


def crystal(frame, event, expect=None, **options):
    return action("晶体", frame, event, expect, **options)


def micro(frame, event, expect=None, **options):
    return action("显微", frame, event, expect, **options)


def curve(frame, event, expect=None, **options):
    return action("光谱", frame, event, expect, **options)


RAMAN = "教学示例 · 拉曼峰表"
CELL = "教学示例 · 晶胞与衍射"
CSV = "示例数据/demo.csv"
JDX = "docs/示例工程/JCAMP-三谱块.jdx"

CASES = {
    "empty": [
        raman("home", ["home"], "从一份样品开始"),
        raman("practice", "拉曼光谱", "合成拉曼.csv"),
        raman("prepare", "预处理", "光谱预处理"),
        raman("background", "不扣背景"),
        raman("linear", "端点连线"),
        raman("preview", "预览处理", "801 → 801", pumps=15),
        raman("prepared", "保存为新结果", "光谱预处理", pumps=12),
        raman("peaks", "找峰", "分析并保存"),
        raman("result", "分析并保存", "检出 2 个峰", pumps=12),
        raman("table", "结果表", "1–2 / 2"),
    ],
    "raman": [
        raman("home", ["home"], "合成观察-1.json"),
        raman("samples", ["point", 206, 492], RAMAN),
        raman("source", RAMAN, "合成拉曼.csv"),
        raman("prepare", "预处理", "光谱预处理"),
        raman("background", "不扣背景"),
        raman("linear", "端点连线"),
        raman("preview", "预览处理", "801 → 801", pumps=15),
        raman("prepared", "保存为新结果", "光谱预处理 v2", pumps=12),
        raman("peaks", "找峰", "分析并保存"),
        raman("result", "分析并保存", "检出 2 个峰", pumps=12),
        raman("table", "结果表", "1–2 / 2"),
        raman("fit", "分峰拟合", "区间内 801"),
        raman("interval", ["drag", 611, 233, 70, 1], "区间内 96"),
        raman("fitted", "分析并保存", "拟合 1 个峰", pumps=15),
        raman("fit-table", "结果表", "center"),
        raman("graph", "图与分析"),
        raman("report", "报告", "出版排版"),
        raman("publisher", "出版排版", "导出图表包", pumps=12),
        raman("published", "导出图表包", "图表包已保存到", pumps=22),
        raman("history", "导出历史", "导出历史与来源"),
        raman("origin", ["point", 1008, 188], "分峰拟合 · v2"),
        raman("verified", "核验并看原图", "文件校验一致", pumps=14),
        raman("return", "关闭", "查看分析结果"),
        raman("record", ["point", 617, 320], "分峰拟合 v2"),
        raman("record-table", "结果表", "center"),
    ],
    "crystal": [
        crystal("home", ["home"], "合成观察-1.json"),
        crystal("samples", ["point", 206, 492], CELL),
        crystal("cif", CELL, "教学晶胞.cif"),
        crystal("model", "三维测量", "依次点选原子", pumps=12),
        crystal("one", ["point", 452, 603]),
        crystal("distance", ["point", 558, 539], "2.352"),
        crystal("angle", ["point", 642, 438], "144.74°"),
        crystal("dihedral", ["point", 680, 360], "二面角"),
        crystal("workspace", "科研工作台"),
        crystal("wrong-source", "多相 XRD", "请先选择实测 XRD"),
        crystal("files", ["drag", 149, 636, 0, -375]),
        crystal("measured", "合成偏移谱.csv", "粉末 XRD"),
        crystal("phases", "多相 XRD", "XRD 多相对照"),
        crystal("reference", ["point", 1022, 528]),
        crystal("archived", "计算并归档", "XRD 多相对照 v1", pumps=24),
        crystal("table", "结果表", "1–6 / 6"),
        crystal("history", "导出历史", "导出历史与来源"),
        crystal("source", ["point", 1008, 188], "查看分析结果"),
        crystal("verify", "核验并看原图", "文件校验一致", pumps=14),
    ],
    "micro": [
        micro("home", ["home"], "合成观察-1.json"),
        micro("missing-photo", "显微测量", "请打开带照片"),
        micro("lessons", "学习中心", "搜索任务或知识点"),
        micro("search", ["input", "搜索任务或知识点", "显微"]),
        micro("lesson", "在显微图上量出真实长度"),
        micro("instructions", ["drag", 926, 620, 0, -300]),
        micro("practice", "进入实操", "显微照片测量", pumps=12),
        micro("photo", "显微照片测量", "设为标尺", pumps=12),
        micro("bar-start", ["point", 261, 604]),
        micro("bar-end", ["point", 496, 604]),
        micro("scale", "设为标尺"),
        micro("length", ["input", "标尺实际长度", "100"]),
        micro("source", ["input", "标尺来源和成像条件", "合成图内标尺"]),
        micro("confirmed", ["point", 1294, 375], "199.58"),
        micro("a", ["point", 320, 356]),
        micro("b", ["point", 602, 356]),
        micro("segment", "添加测量"),
        micro("area", "面积"),
        micro("vertex-a", ["point", 320, 356]),
        micro("vertex-b", ["point", 602, 356]),
        micro("vertex-c", ["point", 602, 497]),
        micro("vertex-d", ["point", 320, 497]),
        micro("polygon", "添加测量"),
        micro("review", "计算并复核", "7200.00", pumps=12),
        micro("archived", "归档测量", "实操已通过", pumps=15),
        micro("table", "结果表"),
    ],
    "spectra": [
        curve("home", ["home"], "合成观察-1.json"),
        curve("samples", ["point", 206, 492], RAMAN),
        curve("source", RAMAN, "合成拉曼.csv"),
        curve("intake", "导入数据", "导入到 ·"),
        curve("check", "拉曼 · cm⁻¹", "600 点", fixture=CSV, pumps=16),
        curve("imported", "确认单位并导入", "demo.csv", pumps=16),
        curve("open", "在工作区打开", "2 个峰", pumps=20),
        curve("range", ["drag", 481, 377, 64, 0], "1 个峰", pumps=10),
        curve("chart-stage", "制图"),
        curve("chart", "绘图", "绘图工作台"),
        curve("csv", ["point", 1230, 392], "已导出", pumps=10),
        curve("direct-svg", ["point", 1135, 392], "已导出", pumps=10),
        curve("studio", "绘图工作台", "预览和导出使用相同", pumps=12),
        curve("studio-svg", ["point", 1071, 364], "已导出 SVG", pumps=12),
        curve("closed", "关闭"),
        curve("back", "科研工作台"),
        curve("history", "导出历史", "导出历史与来源"),
        curve("close-history", "关闭"),
        curve("ir", "导入数据", "导入到 ·"),
        curve("jcamp", "红外 · cm⁻¹", "可用 2 / 3 块", fixture=JDX),
        curve("b2", ["point", 383, 427], "使用数据块 b2"),
        curve("ir-saved", "使用数据块 b2", "JCAMP b2"),
        curve("name", ["input", "新样品名称", "合成样品 B"]),
        curve("create", "新建样品", "合成样品 B"),
        curve("second-intake", "导入数据", "导入到 ·"),
        curve("second-check", "拉曼 · cm⁻¹", "600 点", fixture=CSV, pumps=16),
        curve("second-saved", "确认单位并导入", "demo.csv", pumps=16),
        curve("analyze", "分析", "样品对照"),
        curve("three", "样品对照", "样品对照与统计"),
        curve("first", "合成样品 B · demo.csv"),
        curve("two", "教学示例 · 拉曼峰表 · 合成拉曼.csv", "保存对照 · 2 / 32"),
        curve("compare", "保存对照 · 2 / 32", "2 条记录", pumps=15),
        curve("overlay", ["drag", 894, 583, 0, -338]),
        curve("workflow", "科研工作流", "自由画布"),
        curve("close", "关闭"),
        curve("palette", ["palette"], "输入命令"),
    ],
}

# Keep the same first selection in all three checks. The selection-fit case
# runs separately since entering the fit viewer disables raw figure export.
CASES["range"] = CASES["spectra"][:8] + [
    curve("fit-window", "拟合选区", "拟合完成", pumps=20),
]
CASES["display"] = CASES["spectra"][:8] + [
    curve(f"{width}-{scale}", ["size", width * 100 // scale, height * 100 // scale])
    for width, height in [(2560, 1440), (1920, 1080), (1366, 768)]
    for scale in [100, 125, 150, 200]
]
