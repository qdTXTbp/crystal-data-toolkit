"""Research editor adapter for I4/mmm Aurivillius mode projections."""
import csv
from io import StringIO
import json

from . import tilt_triplet, tilt_render


def methods():
    from .research import Method, field
    fields = (
        dict(field("parent_asset", "母相结构", "source",
                   help="先打开子相，再选同一样品中的 I4/mmm 母相 CIF。示例为 01。"), kind="structure"),
        field("mode", "模式", "choice", "auto", choices={
            "auto":"自动选择非零模式", "triplet":"三种倾转并排对照",
            "x3p":"X₃⁺ · 面内轴倾转", "x1m":"X₁⁻ · 外层反向转动",
            "x2p":"X₂⁺ · 中层转动", "m1p":"M₁⁺ · 层内位移箭头"}),
        field("setting", "子相基底", "choice", "guo", choices={
            "guo":"论文示例 · Pc 或 P4/mbm", "pc":"Pc 原胞", "p4":"P4/mbm 常规胞", "b":"B 1 a 1 常规胞"},
            group="晶轴与原点", help="其他 CIF 请明确选择晶轴和原点。P 1 需列出该基底的全部位置。"),
        field("origin", "子相原点", "text", optional=True, group="晶轴与原点",
              help="按母相分数坐标填 3 个数。同原点填 0 0 0。留空仅用于论文示例。"),
        field("max_shift", "最大匹配位移 (Å)", "number", 1., low=.01, high=2., group="晶轴与原点"),
        field("center", "八面体中心元素", "text", "Ti", group="三层配位"),
        field("ligand", "配位元素", "text", "O", group="三层配位"),
        field("cutoff", "配位半径 (Å)", "number", 2.6, low=.2, high=5., group="三层配位"),
        field("scale", "图中振幅", "choice", "observed", choices={
            "observed":"实测投影", "As":"模拟 · 子相原胞 Aₛ", "Ap":"模拟 · 母相原胞 Aₚ"}, group="视图"),
        field("amplitude", "模拟振幅 (Å)", "number", .5, low=.001, high=5., group="视图",
              help="仅缩放图中模式。结果表始终保留实测投影。"),
        field("block", "倾转图所在层块", "choice", "auto", group="视图",
              choices={"auto":"优先显示转动最大的层块","0":"母相 z₀ = 0","0.5":"母相 z₀ = ½"}),
        field("all_layers", "俯视全部三层", "bool", False, group="视图",
              help="默认单独显示活动层。包含全部三层时，外层可能遮挡中层。"),
        field("arrow_element", "M₁⁺ 箭头元素", "text", "Bi", group="视图"),
        field("arrow_gain", "M₁⁺ 箭头倍率", "number", 10., low=.1, high=500., group="视图"),
    )
    return {"tilt_modes": Method(
        "八面体倾转与位移模式", (82, 84), fields, run, tilt_render.draw,
        "适用于 I4/mmm 三层铋系层状结构。打开示例 02 看三种倾转，打开 03 看层内 Bi 位移，均选 01 作母相。",
        kind="structure", template=False, height=tilt_render.height, attachments=attachments)}


def run(ctx, p):
    parent = ctx.source(p["parent_asset"], "structure")
    return tilt_triplet.analyze(parent["content"], ctx.asset["content"], p)


def attachments(data):
    amplitudes = StringIO(newline="")
    table = csv.writer(amplitudes)
    table.writerow(("模式", "子相原胞 As (Å)", "母相原胞 Ap (Å)", "星臂 1 As (Å)", "星臂 2 As (Å)"))
    fits = StringIO(newline="")
    rotation = csv.writer(fits)
    rotation.writerow(("模式", "中心编号", "块中心 z₀", "层序", "轴角 x (°)", "轴角 y (°)", "轴角 z (°)", "拟合 RMS (Å)"))
    for mode in data["modes"].values():
        table.writerow([mode["label"], mode["As"], mode["Ap"],
                        *([a["As"] for a in mode["arms"]] if "arms" in mode else ["", ""])])
        for o in mode.get("octahedra", []):
            rotation.writerow([mode["label"], o["center"]+1, o["block"], o["level"],
                               *o["rotation_deg"], o["rms"]])
    details = {k: data[k] for k in ("registration", "mapping", "common_fractional", "vectors", "modes",
                                    "octahedra", "selected", "panels", "warnings")}
    return {"mode-amplitudes.csv": amplitudes.getvalue().encode("utf-8-sig"),
            "octahedron-rotations.csv": fits.getvalue().encode("utf-8-sig"),
            "mode-components.json": json.dumps(details, ensure_ascii=False, allow_nan=False).encode("utf-8")}
