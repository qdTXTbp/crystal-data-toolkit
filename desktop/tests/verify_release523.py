"""Read-only source and acceptance checks. Never infer EXE use from a widget test.

--source checks the source/fixtures/paper crosswalk and publication receipts.
--inventory writes a blank UTF-8 CSV for a human walkthrough under flutter_ui/build.
--evidence checks one local folder with manifest-bound JSONL and actual exports.
See docs/候选验收-5.2.3.md for the record format. No network or device control.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from hashlib import file_digest, sha256
from io import BytesIO
import json
from pathlib import Path, PureWindowsPath
import re
import sys
from zipfile import ZipFile

from research_catalog523 import DOCS, ROOT, documents, registry
from workbench import gemology, research
from workbench.store import pack

BUILD = ROOT / 'flutter_ui' / 'build'
VERSION = "5.2.3"
HEX = re.compile("[a-f0-9]{64}")
# These are independent paths. Finding a tool with Ctrl+K cannot verify menus,
# keyboard focus, dialogs, object identity or non-command controls.
EXTRA = {
    "import.auto": "自动识别 › 表头、单位、谱块核对 › 图表预览与更正 › 保存",
    "import.mixed": "混合测量技术及内容变化 › 拒绝套用首份规则 › 分批重试",
    "reference.feed": "参考库 › 数据库与学习 › 连续浏览、检索、筛选和收藏 › 关闭重开",
    "reference.reader": "33 个来源 › 工具内官方页与失效提示 › 回到阅读位置",
    "reference.acquire": "直查 › 来源确认 › 单条预览 › 本机另存 › 导入与摘要核对",
    "reference.rruff": "参考库 › 导入 ZIP › 错包提示、取消、同名保护、索引、离线检索和修复",
    "mcp.catalog": "未连接 › 工具检索、参数与识别 › 拒绝操作和越权读取",
    "mcp.access": "设置 › 配对与授权 › 主窗、专业子窗、菜单及本机计算 › 复核发送与撤销",
    "first.language": "空库首次启动 › 语言 › 引导 › 选择练习 › 重启记忆",
    "library.old": "旧库副本 › 归档结果、表达式、模板与备份 › 换目录恢复",
    "mode.standard": "标准模式 › 示例 › 当前样品 › 原件 › 结果 › 重开",
    "mode.expert": "专家模式 › 导入 › 同名测点切换 › 来源和版本",
    "keys.search": "Ctrl+K › 中文、英文与旧名称 › 上下键与回车 › Esc 返回",
    "keys.import": "Ctrl+O › 原生选文件 › 取消后重试",
    "pin": "目录 › 固定、收藏、最近 › 更换样品后重新判定",
    "context.asset": "样品树 › 同名原件右键 › 快速工作区 › 返回后身份",
    "context.result": "样品树 › 结果右键 › 修订／出版 › 验证当前版本",
    "drop": "从资源管理器拖入多个公开示例 › 预览 › 导入与冲突",
    "navigation": "八个常驻栏目 › 展开／折叠 › 二级菜单 › 功能与标题对应",
    "settings": "设置 › 各分页独立定位 › 更改外观、语言与默认工具",
    "crystal.main": "新模型默认透视 › 平移、旋转、切片 › abc、遮挡、正交与测量 › 重开旧视角",
    "crystal.child": "三维独立窗 › 原子表、周期像、二面角 › 切换样品后复查",
    "crystal.panels": "主窗与独立窗 › 正交配位对照预览 › 取消保存与重试",
    "crystal.table": "硅晶体 › 分数坐标表 › 85 mm 数据列与 x、y、z 表头",
    "crystal.png": "当前视角截图 › 无原子时拦截 › 复位与系统选址 › 同名拒绝与取消",
    "fit.child": "分峰独立窗 › 选峰、初值、约束、残差 › 草稿与归档",
    "micro.child": "显微独立窗 › 标尺、长度、角度和面积 › 保存测量重开",
    "sheet.actions": "表格 › 区域复制、公式、筛选、撤销、重做与派生版本",
    "flow.repeat": "工作流 › 重复方法、改接、断点恢复、重试和报告引用",
    "batch.conditions": "批量 › 逐件复核条件 › 中断 › 更换参数后重新复核",
    "batch.classic": "经典批处理 › 新目录 › 当前文件完成后停止 › 再开始",
    "save.cancel": "图表、报告和批量 › 系统文件／目录选择器取消 › 无新文件",
    "save.collision": "同名文件 › 拒绝覆盖或保存副本 › 原件与已有文件摘要不变",
    "gsas.install": "专业组件 › 未安装 › 确认来源和许可 › 下载配置与自检",
    "gsas.stop": "安装 › 中途取消 › 状态与临时目录清理 › 重试",
    "gsas.rollback": "专业组件 › 安装或自检失败 › 旧关联复验与回退",
    "gsas.unlink": "解除关联 › 外部程序仍在 › 重开精修档案并重新导出",
    "gsas.execute": "实测谱、两个 CIF 与仪器条件 › 运行、复核、归档和复查",
    "gsas.isolation": "运行时切换样品 › 取消、失败和重试 › 核对结果归属",
    "volume.stop": "体数据 › 取消与重试 › 选点与遮罩 › 出版预览与保存",
    "update.old": "5.2.2 及长期兼容入口 › 版本识别、附件与更新摘要",
    "distribution.portable": "绿色包 › 隔离解压、首次启动、断网重开",
    "distribution.setup": "安装包 › 隔离安装、启动及卸载 › 用户数据仍在",
    "help.offline": "断网 › 说明书、课程、示例、算法与命令跳转",
}
for _scale in (100, 125, 150, 200):
    for _window, _label in (("main", "主窗口"), ("child", "专业子窗口")):
        EXTRA[f"scale.{_scale}.{_window}"] = f"{_label} {_scale}% › 窄窗和宽窗 › 遮挡、裁切、滚动及键盘焦点"
for _locale in ("zh", "en"):
    for _mode in ("light", "dark"):
        EXTRA[f"theme.{_locale}.{_mode}"] = f"{_locale} / {_mode} › 长名称、量纲与专业符号、对比度、悬停提示"


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(data):
    return sha256(data).hexdigest()


def hashfile(file):
    with file.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def source():
    from build_mcp_catalog523 import TARGET, FLUTTER, frozen, route_file
    commands = frozen()
    check(TARGET.read_text("utf8") == commands and FLUTTER.read_text("utf8") == route_file(commands),
          "MCP 目录与可执行路径不一致")
    top, steps = registry()
    check(len(top) == 222 and len(steps) == 212 and not top.keys() & steps.keys(), "命令或步骤数量不符")
    for name, content in documents().items():
        check((DOCS / name).read_text("utf8") == content, f"{name} 与来源不一致")
    rows = json.loads((DOCS / "论文图表对照-v5.2.3.json").read_text("utf8"))
    papers = {row["id"]: row for row in rows}
    check(set(papers) == set(range(1, 178)) and len(rows) == 177, "论文编号缺失或重复")
    new = {i: row for i, row in papers.items() if row["baseline"]["level"] == "gap"}
    check(len(new) == 25 and len(research.METHODS) == 22, "新增方法清单有变")
    proof = json.loads((DOCS / "科研出版核查-5.2.3.json").read_text("utf8"))
    check(proof["issues"] == 0 and proof["layouts"] == 200 and proof["papers"] == 25
          and proof["methods"] == 22 and proof["widths_mm"] == [70, 85, 180, 220]
          and proof["dpi"] == [300, 600] and 0 <= proof["max_vector_error_mm"] <= .5
          and 0 <= proof["max_pixel_error_px"] <= 1 and proof["min_font_pt"] >= 6
          and .7 <= proof["min_preview_correlation"] <= 1,
          "出版物尺寸、版式或内容检查未通过")
    check(set(map(str, new)) == proof["papers_by_id"].keys(), "出版编号清单不完整")
    for i, case in new.items():
        entry = proof["papers_by_id"][str(i)]
        op = case["operation"]
        item = DOCS / case["sample"]
        check(hashfile(item) == case["sample_sha256"], f"#{i} 练习输入有变")
        # In the archive a photograph is a snapshot of the observation and image.
        expected = case["sample_sha256"]
        if research.METHODS[op].kind == "gem":
            packet = gemology.snapshot({"测点":"A"}, item)
            check(json.loads(packet)["photo_sha256"] == expected, f"#{i} 照片不符")
            expected = digest(packet)
        check(entry["method"] == op and entry["source"] == expected and entry["rows"] > 0
              and set(entry["layouts"]) == {"70", "85", "180", "220"}
              and all(HEX.fullmatch(entry[k]) for k in ("review", "record_sha256", "bundles_sha256")),
              f"#{i} 方法、原件或出版核查有变")
        for width, (height, direction, low, high, font, corr) in entry["layouts"].items():
            orientation = "横" if int(width)>height+.01 else "纵" if int(width)<height-.01 else "方"
            check(font >= 6 and 0 < height < 5000 and .7 <= corr <= 1 and direction==orientation,
                  f"#{i} 版面方向、尺寸或预览异常")
            for dpi, px in ((300, low), (600, high)):
                check(len(px) == 2 and all(abs(round(mm*dpi/25.4) - actual) <= 1
                      for mm, actual in zip((int(width), height), px)), f"#{i} {width}/{dpi} 尺寸异常")
    items = {f"command:{key}": (item["path"], "") for key, item in top.items()}
    items.update({f"editor:{key}": (item["path"], item["parent"]) for key, item in steps.items()})
    items.update({f"path:{key}": (value, "") for key, value in EXTRA.items()})
    for i, row in papers.items():
        items[f"paper:{i}"] = (row["route"], row["family"] + " · " + row.get("expected", row["need"]))
    return items, new


def inventory(items, output):
    output = output.resolve()
    check(output.is_relative_to(BUILD.resolve()) and output.suffix == ".csv", "核验表仅存入本次测试目录")
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", newline="", encoding="utf-8-sig") as stream:
        writer = csv.writer(stream)
        writer.writerow(["项目", "实际入口", "对象及核对重点", "状态", "证据记录"])
        for key, (path, focus) in items.items():
            writer.writerow([key, path, focus, "待实操", ""])


def artifact(root, name):
    check(isinstance(name, str) and name and not PureWindowsPath(name).drive and ":" not in name
          and not name.startswith(("/", "\\")) and ".." not in PureWindowsPath(name).parts,
          "证据路径须相对本次目录")
    f = (root / name).resolve(strict=True)
    check(f.is_relative_to(root) and f.is_file() and 0 < f.stat().st_size <= 2**31,
          "证据路径不合规")
    return f


def png(file):
    from PIL import Image
    with Image.open(file) as im:
        check(im.format == "PNG" and im.width > 0 and im.height > 0, "截图须为 PNG")
        im.verify()


def publication(zipfile, case, receipt):
    from PIL import Image
    from verify_study_paths523 import CORE, EXTRAS, csv_rows
    from workbench.app import _csv_literal
    with ZipFile(zipfile) as z:
        names = z.namelist()
        expected_files = CORE | {"manifest.json"} | set(EXTRAS.get(case["operation"], "").split())
        check(len(names) == len(set(n.casefold() for n in names)) <= 48 and expected_files <= set(names)
              and all(0 < i.file_size <= 256*1024**2 and ":" not in i.filename
                      and PureWindowsPath(i.filename).name == i.filename for i in z.infolist())
              and sum(i.file_size for i in z.infolist()) <= 512*1024**2, "交付包清单不完整")
        meta = json.loads(z.read("manifest.json"))
        check(set(meta["sha256"]) == set(names) - {"manifest.json"}, "交付包文件摘要不全")
        for name, expected in meta["sha256"].items():
            check(digest(z.read(name)) == expected, f"交付包内容有变化 {name}")
        width, dpi = meta["style"]["width"], meta["style"]["dpi"]
        check(70 <= width <= 220 and dpi in (300, 600), "出版版宽或分辨率无效")
        with Image.open(BytesIO(z.read("figure.png"))) as im:
            check(im.format == "PNG" and list(im.size) == meta["rendering"]["png_pixels"]
                  and abs(im.width - round(width * dpi / 25.4)) <= 1, "PNG 版宽或像素与设置不一致")
            height = im.height
            im.verify()
        svg = re.search(rb'<svg\b[^>]*width="([\d.]+)pt"[^>]*height="([\d.]+)pt"', z.read("figure.svg"))
        pdf = re.search(rb"/MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)\s*\]", z.read("figure.pdf"))
        for box in (svg, pdf):
            check(box and abs(float(box[1]) * 25.4 / 72 - width) <= .5
                  and abs(round(float(box[2]) * dpi / 72) - height) <= 1, "矢量版宽、高度与位图不一致")
        record = json.loads(z.read("record.json"))
        trace = record["params"]["provenance"]
        info = record["data"]["research"]
        rows = record["data"]["rows"]
        check(rows and all(isinstance(r, dict) and list(r)==list(rows[0]) for r in rows), "科研表列不完整")
        table = [[_csv_literal(k) for k in rows[0]]] + [
            ["" if v is None else str(_csv_literal(v)) for v in r.values()] for r in rows]
        check(csv_rows(z.read("table.csv")) == table, "归档表格与 CSV 内容不同")
        check(record["operation"] == meta["method"] == case["operation"] == info["operation"] == trace["method"]
              and meta["engine"] == record["engine"] == VERSION and case["id"] in info["papers"]
              and info["revision"] == 1 and trace["revision"] == "desktop-2"
              and meta["parent"] == trace["parent"]
              and trace["inputs"] and trace["inputs"][0]["id"] == record["asset"]
              and len({x["id"] for x in trace["inputs"]}) == len(trace["inputs"])
              and record["project"] == meta["project"] and record["id"] == meta["result"]
              and trace["inputs"] == meta["inputs"] and trace["version"] == meta["version"]
              and digest(pack(record["data"]).encode()) == trace["output_sha256"], "版本、数据或方法不匹配")
        # Recompute the bound receipt independently, using the archived fields.
        params = record["params"].copy()
        params.pop("provenance")
        metadata = trace.copy()
        expected = metadata.pop("record_sha256")
        identity = [record[key] for key in ("id","project","asset","operation","engine","created")]
        check(digest(pack([identity, params, metadata]).encode()) == expected, "结果版本摘要不符")
        check(trace["inputs"][0]["sha256"] == receipt["asset_sha256"], "重开数据与导出结果的来源不一致")
        check(receipt["reopened"] == record["id"], "重开结果编号与交付不符")
        return record


def nonempty(row, key):
    value = row.get(key)
    check(isinstance(value, str) and value.strip() and value.strip().lower() not in
          ("todo", "pending", "待核", "待实操", "-", "待定"), "缺少记录 " + key)
    return value


def evidence(root, items, new, manifest, *, partial=False):
    root = root.resolve(strict=True)
    check(root.is_relative_to(BUILD.resolve()), "证据须在本机测试目录")
    log = artifact(root, "walkthrough.jsonl")
    records = {}
    for n, line in enumerate(log.read_text("utf-8-sig").splitlines(),1):
        if not line.strip():
            continue
        row = json.loads(line)
        key = row["key"]
        check(key in items and row["version"] == VERSION and row["manifest"] == manifest,
              f"第 {n} 行不是当前版本或清单内的操作")
        check(row["status"] in ("pass", "blocked", "failed", "documented"), f"第 {n} 行状态未知")
        if key in records:
            check(row.get("replaces") == records[key][0], f"第 {n} 行重复，请写明替代的行号")
        records[key] = (n, row)
    remaining = []
    bundles = set()
    proof_files = set()
    for key in items:
        if key not in records:
            remaining.append(key)
            continue
        n, entry = records[key]
        prefix, name = key.split(":",1)
        case = new.get(int(name)) if prefix == "paper" else None
        verdict = entry["status"]
        for field in ("actual", "expected"):
            nonempty(entry, field)
        if verdict in ("failed", "blocked"):
            remaining.append(key)
            continue
        if verdict == "documented":
            check(prefix == "paper" and not case, f"第 {n} 行不能用文献分析替代实操")
            nonempty(entry, "reference")
            continue
        check(entry.get("origin") == "windows-exe", f"第 {n} 行缺少候选程序操作")
        check(isinstance(entry.get("steps"), list) and entry["steps"] and
              all(nonempty({"step":s},"step") for s in entry["steps"]), f"第 {n} 行缺少实操步骤")
        nonempty(entry, "window")
        shots = entry.get("screenshots")
        check(isinstance(shots,list) and shots, f"第 {n} 行缺少截图")
        for picture in shots:
            screen = artifact(root, picture)
            if screen not in proof_files:
                png(screen)
                proof_files.add(screen)
        if case:
            for field in ("reference", "boundary", "correction", "readback", "difference"):
                nonempty(entry, field)
            check(entry.get("picker") == "native" and entry.get("cancel_clean") is True,
                  f"第 {n} 行缺少真实选址和取消核验")
            check(HEX.fullmatch(entry["raw_sha256"]) and entry["raw_sha256"] == entry["raw_after"]
                  and HEX.fullmatch(entry["asset_sha256"]), f"第 {n} 行原件核验失败")
            if research.METHODS[case["operation"]].kind != "gem":
                check(entry["asset_sha256"] == entry["raw_sha256"], "单表或 CIF 归档摘要与原件不符")
            path = artifact(root, entry["file"])
            actual = hashfile(path)
            check(actual not in bundles and actual == entry["file_sha256"], "重复或变化的导出物")
            bundles.add(actual)
            publication(path, case, entry)
    print(f"本候选包已核 {len(items)-len(remaining)}/{len(items)} 项，实操交付包 {len(bundles)}/25")
    if remaining:
        print("尚待核验", dict(Counter(k.split(':',1)[0] for k in remaining)))
        if not partial:
            raise ValueError("验收记录仍有待核、失败或受阻项")
    return remaining


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", action="store_true", help="Verify sources, catalog and publication checks")
    parser.add_argument("--inventory", type=Path, help="Create a blank CSV, never overwriting an existing file")
    parser.add_argument("--evidence", type=Path)
    parser.add_argument("--candidate", type=Path)
    parser.add_argument("--manifest", help="SHA-256 recorded at build time")
    parser.add_argument("--partial", action="store_true", help="Show intermediate counts without release approval")
    args = parser.parse_args()
    if not (args.source or args.inventory or args.evidence):
        parser.error("Specify --source, --inventory or --evidence")
    if bool(args.candidate or args.manifest or args.partial) != bool(args.evidence):
        parser.error("--evidence requires --candidate and --manifest")
    items, new = source()
    print(f"源码对应 222 个主命令、212 个局部操作、{len(EXTRA)} 条补充路径、177 项文献需求及 200 个版式。")
    print("源码检查不代表 EXE 实操通过。")
    if args.inventory:
        inventory(items, args.inventory)
    if args.evidence:
        if not (args.candidate and args.manifest and HEX.fullmatch(args.manifest)):
            parser.error("Provide the candidate directory and the trusted manifest digest")
        sys.path.insert(0, str(ROOT / "packaging"))
        from verify_candidate import candidate_folder, verify_manifest
        folder = candidate_folder(args.candidate)
        _, _, manifest = verify_manifest(folder, with_digest=True)
        check(manifest == args.manifest, "候选包与构建记录不一致")
        evidence(args.evidence, items, new, manifest, partial=args.partial)


if __name__ == "__main__":
    main()
