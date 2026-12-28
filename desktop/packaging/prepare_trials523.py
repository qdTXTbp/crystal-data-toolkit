"""Make the offline 5.2.3 lesson pack from the shipped teaching allowlist."""
import argparse
import io
import json
from pathlib import Path
import re
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
sys.path.insert(0, str(ROOT))
from workbench.practice_files import FILES


NAME = "Crystal-v5.2.3-trial"
GUIDE = """Crystal 5.2.3 · 离线练习

1. 完整解压，打开「说明书与实操课程.html」。从合成数据开始，请把导出文件另存到自己的练习目录。
2. 打开「论文图表对照-v5.2.3.html」，检索感兴趣的图表。点击练习链接可找到对应文件。
3. 第一次练习可先新建样品，导入「示例工程/科研制图/钻石磷光.csv」。
   选「普通表格」，勾选首条记录是表头。按此定义导入后，进入「制图与制表 → 科研图表 → 分类频数与钻石磷光」。
   分组列选体色，分类列选磷光。无色组实测 4 条、未测 1 条。检查蓝色占比是否为 75%。
4. 切换图和表查看结果，归档后打开「出版排版」，按需要选择版宽、格式和保存位置。
5. 晶胞练习可以从首页「CIF 与实测 XRD 比对」开始。选距离后依次点两个原子，再沿轴观察。
   新视图默认透视，沿轴使用正交。复位后核对测量值。

本包仅含公开参考数据及教学材料。COD 1527410 的出处见 CIF。练习结果不能用于样品鉴定。
本机离线阅读不需要联网。论文原文、外部软件与源码测试链接需要联网。
"""
NOTES = (
    "说明书与实操课程.html", "科研算法说明.html", "论文图表对照-v5.2.3.html",
    "论文图表对照-v5.2.3.json", "科研制图验收-v5.2.3.md",
    "论文图表对照-v5.2.2.html", "论文制图实操-v5.2.2.md",
    "观察-v5.2.2/位点表-出版预览.png", "观察-v5.2.2/分数坐标-85mm.png",
    "观察-v5.2.2/堇青石-周期像.png", "观察-v5.2.2/报告-PCA.png", "观察-v5.2.2/制图核验.json",
    *(f"{topic}-5.2.3.md" for topic in (
        "专业组件", "GSAS精修", "晶体视图", "工作流节点", "位移与配位", "倾转与位移",
        "高压与应变", "体数据制图", "专业谱学", "宝石制图", "地学制图", "同位素年代学",
        "迁移与回退", "参考库与学习", "MCP接入")),
)


def package():
    names = [*NOTES, *("示例工程/" + item for item in FILES)]
    if len(set(n.casefold() for n in names)) != len(names) or len(FILES) != 118:
        raise ValueError("Check lesson file list")
    files = {"先读我.txt": GUIDE.encode("utf-8-sig")}
    for name in names:
        p = DOCS / name
        if p.resolve() != p or not p.is_relative_to(DOCS) or not p.is_file():
            raise ValueError("Unexpected lesson path")
        content = p.read_bytes()
        if name.endswith(".md"):
            def linked(m):
                target = m.group(1)
                if target.startswith("../tests/"):
                    return "](https://github.com/qdTXTbp/crystal-data-toolkit/blob/v5.2.3/desktop/" + target[3:] + ")"
                return m.group(0)
            content = re.sub(r"\]\(([^)\n]+)\)", linked, content.decode("utf-8")).encode("utf-8")
        files[name] = content
    cases = json.loads(files["论文图表对照-v5.2.3.json"])
    lessons = [item for item in cases if item["baseline"]["level"] == "gap"]
    if len(cases) != 177 or len(lessons) != 25 or any(item["sample"] not in files for item in lessons):
        raise ValueError("Missing research lesson inputs")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        for name, data in files.items():
            info = zipfile.ZipInfo(f"{NAME}/{name}", (2026, 12, 28, 0, 0, 0))
            info.create_system = 0
            info.external_attr = 32
            archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(buf) as check:
        if check.testzip() or len(check.namelist()) != len(files):
            raise ValueError("Invalid practice package")
        for name, data in files.items():
            if check.read(f"{NAME}/{name}") != data:
                raise ValueError(name)
    return buf.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    out = parser.parse_args().output
    raw = package()
    if out:
        if out.name != NAME + ".zip" or out.resolve() != out.absolute():
            raise ValueError("Use the versioned output filename without links")
        with out.open("xb") as stream:
            stream.write(raw)
    print(NAME, len(FILES), "example files,", len(raw), "bytes")
