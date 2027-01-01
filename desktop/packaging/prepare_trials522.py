"""Build the self-contained 5.2.2 paper exercises from reviewed teaching files."""
from pathlib import Path
import argparse
import io
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from workbench.practice_files import PAPER_INPUTS

NAME = "Crystal-v5.2.2-trial"
DOCS = ROOT / "docs"
GUIDE = """Crystal 5.2.2 · 论文制图练习

请先完整解压，打开「论文图表对照-v5.2.2.html」，展开实操指南。
要跟着工作台做，请打开「示例工程/论文制图」，按指南选择对应文件。
在软件中另选位置保存结果。示例请保留一份原件，方便重复练习。

本包有 33 个练习输入，含公开参考结构 COD 1527410（来源见原始 CIF），
其余为教学或合成数据。练习结果不能用于样品鉴定。
文献索引可离线检索，打开原文需要互联网。
"""


def package():
    files = {"先读我.txt": GUIDE.encode("utf-8-sig")}
    docs = [
        "论文图表对照-v5.2.2.html", "论文图表对照-v5.2.2.json", "论文制图实操-v5.2.2.md",
        "观察-v5.2.2/位点表-出版预览.png", "观察-v5.2.2/分数坐标-85mm.png",
        "观察-v5.2.2/堇青石-周期像.png", "观察-v5.2.2/报告-PCA.png",
        "观察-v5.2.2/制图核验.json",
    ]
    if len(set(PAPER_INPUTS)) != 33 or len(PAPER_INPUTS) != 33:
        raise ValueError("Check the 5.2.2 teaching data list")
    for entry in docs + [f"示例工程/论文制图/{name}" for name in PAPER_INPUTS]:
        path = DOCS / entry
        if not path.resolve().is_relative_to(DOCS) or not path.is_file():
            raise ValueError(entry)
        files[entry] = path.read_bytes()

    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        for name, data in files.items():
            info = zipfile.ZipInfo(f"{NAME}/{name}", (2026, 12, 27, 0, 0, 0))
            info.create_system = 0
            info.external_attr = 32
            archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(stream) as check:
        if check.testzip() or len(check.namelist()) != len(files):
            raise ValueError("Invalid teaching archive")
        for name, data in files.items():
            if check.read(f"{NAME}/{name}") != data:
                raise ValueError(name)
    return stream.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    out = parser.parse_args().directory / (NAME + ".zip")
    contents = package()
    with out.open("xb") as target:
        target.write(contents)
    print(out.name, len(PAPER_INPUTS), "inputs", len(contents), "bytes")
