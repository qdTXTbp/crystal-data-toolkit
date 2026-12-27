# -*- coding: utf-8 -*-
"""反向守卫：这些功能入口必须能在界面源码里找到。

正面守卫（test_ui_endpoints.py）保证"界面调用的端点后端都有"；
这条保证"后端有的能力，界面上确实有入口" —— 用户对 Tkinter 版提过
"所有功能都要有入口和UI"，同样的标准适用于 Flutter 版。

做法：维护一张必需入口清单，在 flutter_ui/lib 全量源码里找这些中文标签。
标签可以出现在动作表（api_payloads.dart）或界面（main.dart）里，都算数。
"""
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB = os.path.join(ROOT, "flutter_ui", "lib")

# 功能域 → 必需的界面入口（文案须与实际按钮一致）
REQUIRED = {
    "文件": [
        "添加文件", "批处理", "导出报告", "最近打开", "数据文件夹",
        "说明书", "清空列表", "报告文件夹",
    ],
    "检索": [
        "矿物检索", "RRUFF 检索", "数据包清单", "导入到参考谱库",
        "ROD 检索", "下载 ROD 谱",
        "数据包清单", "重建索引", "下载数据包", "删除数据包",
    ],
    "结构": [
        "导入 CIF", "XRD 模拟", "CrystalWalk 三维",
        "应用元素", "删除", "移动", "加原子", "重建键", "超胞", "重置编辑",
        "撤销", "重做", "导出 CIF", "导出 3D HTML", "重建结构索引",
    ],
    "绘图": [
        "折线", "峰棒", "散点", "峰强柱", "分段箱线", "瀑布", "镜像",
        "极坐标", "衍射图", "强度热图", "三元图",
        "画分子", "生成 2D", "生成 3D", "保存 PNG", "保存 SVG",
        "导出图像", "导出 LaTeX", "导出 Markdown", "导出 HTML",
        "打开工作台", "绘图工作台", "长→宽", "宽→长", "多级表头",
    ],
    "分析": [
        "分峰拟合", "对选区拟合", "峰位表", "聚类 + 主成分", "二维成像热图",
        "多数据图叠加", "拼版 A/B/C", "定性鉴定", "配对比较", "定量标定",
        "峰位检索", "交互相减", "谱段替换", "图注清单", "BibTeX",
    ],
}

fails = []


def load_sources():
    parts = []
    for base, _dirs, files in os.walk(LIB):
        for name in files:
            if name.endswith(".dart"):
                parts.append(
                    io.open(os.path.join(base, name), encoding="utf-8",
                            errors="replace").read())
    return "\n".join(parts)


def has_entry(src, label):
    if label != "导出图像":
        return label in src
    # The short section title alone would match unrelated export menus.
    section = re.search(r"_section\('导出',\s*\[(.*?)\n\s*\]\),", src, re.S)
    if not section:
        return False
    buttons = section[1]
    loop = re.search(r"for \(final f in const \[([^\]]+)\]\)", buttons)
    return bool(loop and {"png", "svg", "pdf"} <= set(re.findall(r"'([a-z]+)'", loop[1]))
                and "_actionBtn(f.toUpperCase(), () => doExport(f))" in buttons)


def main():
    src = load_sources()
    if len(src) < 50000:
        print("[FAIL] 界面源码读不到（长度 %d）" % len(src))
        return 1

    total = 0
    for domain, labels in REQUIRED.items():
        for lb in labels:
            total += 1
            if has_entry(src, lb):
                print("[OK]   " + domain + " · " + lb)
            else:
                print("[FAIL] " + domain + " · " + lb + "（界面源码里找不到这个入口）")
                fails.append(domain + "/" + lb)

    print()
    print("检查 %d 个入口，缺失 %d 个" % (total, len(fails)))
    if fails:
        print("缺失清单: " + ", ".join(fails))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
