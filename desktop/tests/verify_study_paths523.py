"""Read-only evidence audit for observe522_papers.py --study.

The evidence is from flutter_tester with a simulated system file chooser.
This never runs computation methods and does not certify a Windows executable,
real instruments, or the scientific validity of measurements on real samples.
"""
from __future__ import annotations

import argparse
import base64
from collections import Counter
from contextlib import closing
import csv
from hashlib import file_digest, sha256
from io import BytesIO, StringIO
import json
import math
from pathlib import Path, PureWindowsPath
import re
import sqlite3
import stat
import sys
import zlib
from zipfile import BadZipFile, ZipFile

from PIL import Image, ImageChops

TESTS = Path(__file__).resolve().parent
EXAMPLES = TESTS.parent / "docs/示例工程/科研制图"
SCRIPTS = TESTS / "paper_paths523"
CASES = TESTS / "fixtures523/paper_cases.json"
METHODS = {
    2: ("element_screen", 20), 5: ("phosphorescence", 5), 8: ("pearl_images", 2),
    15: ("sample_map", 24), 27: ("lab_pairs", 8), 45: ("adp_ellipsoids", 7),
    48: ("coordination_ivton", 1), 61: ("eos_fit", 3), 62: ("eos_fit", 3),
    65: ("strain_tensor", 9), 74: ("reciprocal_volume", 2), 78: ("adp_ellipsoids", 13),
    82: ("tilt_modes", 76), 84: ("tilt_modes", 76), 91: ("adp_table", 13),
    92: ("habit_sketch", 4), 96: ("micro_insets", 5), 116: ("kriging", 24),
    123: ("emission_cie", 4), 133: ("libs_pca", 24), 151: ("mossbauer", 2),
    160: ("tw_concordia", 1), 161: ("luhf_isochron", 1),
    164: ("spectral_volume", 3), 174: ("tas", 16),
}
CORE = {"figure.png", "figure.svg", "figure.pdf", "report.html", "caption.txt",
        "record.json", "table.csv", "table.tex", "tables.tex", "table.xlsx"}
EXTRAS = {
    "eos_fit": "eos-observations.csv eos-curves.csv eos-fit.json eos-covariance.csv eos-ellipses.csv",
    "strain_tensor": "strain-input-fit.csv strain-tensors.csv strain-axes.csv strain-series.json",
    "reciprocal_volume": "reciprocal-surface.json reciprocal-slices.csv",
    "tilt_modes": "mode-amplitudes.csv octahedron-rotations.csv mode-components.json",
    "habit_sketch": "annotation-layers.json", "micro_insets": "annotation-layers.json",
    "kriging": "kriging-grid.csv", "emission_cie": "emission-integration.csv",
    "libs_pca": "libs-loadings.csv libs-variance.csv",
    "mossbauer": "mossbauer-points.csv mossbauer-parameters.csv mossbauer-covariance.csv",
    "luhf_isochron": "isotope-fit.json isotope-spots.csv isotope-ellipses.csv isotope-line.csv",
    "spectral_volume": "spectral-voxels.csv spectral-selected.csv", "tas": "tas-fields.json",
}
EXTRAS["tw_concordia"] = EXTRAS["luhf_isochron"] + " tw-concordia.csv"


class EvidenceError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise EvidenceError(message)


def digest(raw):
    return sha256(raw).hexdigest()


def packed(value):
    return digest(json.dumps(value, ensure_ascii=False, allow_nan=False).encode())


def load(path):
    return json.loads(path.read_text(encoding="utf8"))


def plain(path, *, folder=False):
    info = path.lstat()
    require(not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            and (stat.S_ISDIR(info.st_mode) if folder else stat.S_ISREG(info.st_mode) and info.st_nlink == 1),
            "证据含有链接或特殊文件")
    return path


def checked_file(root, relative):
    name = PureWindowsPath(relative)
    require(not name.anchor and ":" not in str(name) and ".." not in name.parts and name.parts,
            "证据文件路径越界")
    path = root / relative
    require(path.is_relative_to(root) and path.resolve() == path, "缺少文件或路径越界 " + name.name)
    return plain(path)


def source_files(root, suffix, *, recurse=False):
    require(root.resolve() == root, "来源目录发生重定向")
    for path in plain(root, folder=True).iterdir():
        if path.suffix.lower() == suffix:
            yield plain(path)
        elif recurse and path.name != "__pycache__" and path.is_dir():
            yield from source_files(path, suffix, recurse=True)


def fingerprint(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


# observe52_current.prepare copies only these inputs. The driver then adds a
# picker shim and CIE separately. Never execute anything from the stage.
CIE = {name + ".csv" for name in ("CIE_std_illum_A_1nm", "CIE_std_illum_D50", "CIE_std_illum_D65",
                                 "CIE_xyz_1931_2deg", "CIE_xyz_1964_10deg")}
# The historical origin.json omits the generated observe522_papers.SERVER.
# Pinned independently from its two source templates with LF line endings.
PICKER_SHA = "30558509375fb13f2eb09f10606378287fa1fa9c7db7c812e1c9f1e262efda30"


def source_snapshot(root, *, staged):
    """Reproduce the producer's sorted paths, byte hashes and separators."""
    ui = plain(root / "flutter_ui", folder=True)
    service = plain(root / "python", folder=True) if staged else root
    dart = sorted(source_files(ui / "lib", ".dart", recurse=True))
    tree = sha256()
    for path in dart:
        tree.update(f"{path.relative_to(ui).as_posix()} {fingerprint(path)}\n".encode())
    files = [checked_file(service, "flutter_ui/pubspec.yaml")]
    files.extend(f for f in source_files(service, ".py") if not staged or f.name != "observe_service.py")
    files.extend(source_files(service / "flutter_ui/assets/fonts", ".ttf"))
    for module in ("core", "workbench", "server"):
        files.extend(source_files(service / module, ".py", recurse=True))
    stamp = sha256()
    for path in sorted(files):
        stamp.update(path.relative_to(service).as_posix().encode() + b"\0" + bytes.fromhex(fingerprint(path)))
    cie = {p.name: fingerprint(p) for p in source_files(service / "assets/cie", ".csv")}
    return dict(dart_files=len(dart), tree_sha256=tree.hexdigest(), files=len(files),
                service_tree_sha256=stamp.hexdigest(), cie=cie)


def verify_snapshot(stage, origin):
    ui = origin["ui"]
    driver = checked_file(stage, "flutter_ui/driver.dart")
    require(ui["source"] == "workspace" and fingerprint(driver) == ui["harness_sha256"],
            "回放驱动与来源快照不符")
    shim = checked_file(stage, "python/observe_service.py")
    require(shim.stat().st_size <= 16384 and digest(shim.read_bytes().replace(b"\r\n", b"\n")) == PICKER_SHA,
            "模拟保存选择器脚本与回放版本不符")
    captured = source_snapshot(stage, staged=True)
    require(0 < captured["dart_files"] == ui["dart_files"] and captured["tree_sha256"] == ui["tree_sha256"],
            "回放界面源码与来源快照不符")
    require(captured["files"] == origin["files"] and captured["service_tree_sha256"] == origin["service_tree_sha256"],
            "回放服务源码与来源快照不符")
    require(captured["cie"].keys() == CIE and captured["cie"] == origin["cie"],
            "回放 CIE 表与来源快照不符")
    # Concurrent work on the reference library must not invalidate a historical run.
    try:
        current = source_snapshot(TESTS.parent, staged=False)
    except (EvidenceError, OSError):
        current = None
    groups = {"ui": "tree_sha256", "service": "service_tree_sha256", "cie": "cie"}
    matches = {k: current[v] == captured[v] if current is not None else None for k, v in groups.items()}
    return dict(verified=True, workspace_match=matches, picker_sha256=PICKER_SHA, cie=captured["cie"])


def catalog():
    items = load(CASES)["research"]
    require({int(i) for i in items} == set(METHODS) and len(items) == 25, "25 项清单与核查点不符")
    return {f"p{i:03d}": Path(items[str(i)]["sample"]) for i in sorted(METHODS)}


def verify_steps(folder, plan):
    actual = load(checked_file(folder, "steps.json"))
    live = (folder / f"next-{len(actual)}.json").is_file()
    count = len(plan)
    require(0 < len(actual) <= count and plan[:len(actual)] == actual, "回放脚本与当前版本不符")
    observed_only = []
    if live:
        # A historical single-case probe added an expect after a live tap.
        # The visible caption can still be checked from the saved screen dump.
        for idx in range(len(actual), count):
            row = load(checked_file(folder, f"next-{idx}.json"))
            if "expect" not in row and plan[idx].get("expect"):
                observed_only.append(idx + 1)
                row["expect"] = plan[idx]["expect"]
            actual.append(row)
        require(load(checked_file(folder, f"next-{count}.json"))["action"] == ["end"], "探查未正常结束")
    require(actual == plan and checked_file(folder, "complete").read_text().strip() == str(count),
            "回放不完整或与脚本不符")
    require({p.stem for p in folder.glob("*.done")} == {f"{i:03d}" for i in range(count)}, "步骤数量不符")
    events = [json.loads(line) for line in checked_file(folder, "events.jsonl").read_text("utf8").splitlines()]
    require(not any("failed" in e or "framework_issue" in e for e in events), "存在控件或 Flutter 异常")
    closing_events = [e["close"] for e in events if "close" in e]
    require(live or closing_events in (["exit"], ["cancel"]), "缺少正常退出记录")
    trace = [e for e in events if "id" in e and "action" in e]
    require(len(trace) == count * 2, "步骤事件数不符")
    for event in events:
        if "api" in event:
            step = event["step"]
            require(type(step) is int and 1 <= step <= count and
                    trace[2*step-2]["ms"] <= event["ms"] <= trace[2*step-1]["ms"], "接口事件不在对应手势内")
    previous = -1
    width, height = plan[0]["action"][1:]
    for i, row in enumerate(plan):
        tag = f"{i:03d}"
        status = {"id": tag, "action": row["action"]}
        begin, end = trace[2*i:2*i+2]
        require(load(checked_file(folder, tag + ".done")) == status and
                all(e["step"] == i+1 and all(e[k] == v for k, v in status.items()) for e in (begin, end))
                and begin["fixture"] == row.get("files") and "fixture" not in end, f"第 {i+1} 步操作不符")
        require(previous <= begin["ms"] <= end["ms"], f"第 {i+1} 步事件时间顺序错误")
        previous = end["ms"]
        action = row["action"]
        if action[0] in ("tap", "input", "tip", "contains", "point"):
            hits = [e["tap"] for e in events if e["step"] == i+1 and "tap" in e
                    and begin["ms"] <= e["ms"] <= end["ms"]]
            require(len(hits) == 1 and 0 <= hits[0][0] < width and 0 <= hits[0][1] < height
                    and (action[0] != "point" or hits[0] == action[1:]), f"第 {i+1} 步缺少对应的屏内点击")
        labels = checked_file(folder, tag + ".txt").read_text("utf8")
        require(row.get("expect", "") in labels, f"第 {i+1} 步缺少预期文字")
        with Image.open(checked_file(folder, tag + ".png")) as image:
            require(image.format == "PNG" and list(image.size) == plan[0]["action"][1:], f"第 {i+1} 步截图尺寸异常")
            image.verify()
    return events, {"steps": count, "live_probe": live, "caption_only_steps": observed_only,
                    "close": closing_events or None}


def verify_flow(folder, plan, events, op, nrows):
    archive = [i for i, row in enumerate(plan, 1) if row["action"] == ["tap", "归档"]]
    analyzed = [e for e in events if e.get("api") == "/api/desktop/project/analyze"]
    previews = [e for e in events if e.get("action") == "preview"
                and ("operation" in e or e.get("api") == "/api/desktop/research")]
    require(len(archive) == len(analyzed) == 1 and analyzed[0]["step"] == archive[0]
            and analyzed[0]["operation"] == op and "error" not in analyzed[0] and previews
            and all(e["operation"] == op and 0 < e["step"] < archive[0] for e in previews)
            and "error" not in previews[-1] and previews[-1].get("count") == nrows, "研究预览、归档或行数不符")
    errors = [e for e in events if "error" in e]
    proof = [e for e in events if e.get("kind") == "publication"]
    require(len(proof) >= 4 and all(e["action"] == "preview" and archive[0] < e["step"] for e in proof[:-3])
            and [e["action"] for e in proof[-3:]] == ["choose", "choose", "save"], "缺少排版、取消或重试")
    preview, cancel, retry, save = proof[-4:]
    sequence = [*previews, *analyzed, *proof]
    identity = set(map(id, sequence))
    require([e for e in events if id(e) in identity] == sequence and
            all(a["step"] <= b["step"] for a, b in zip(sequence, sequence[1:])), "预览和归档事件顺序错误")
    require(archive[0] < preview["step"] < cancel["step"] < retry["step"] < save["step"] == len(plan)
            and [i for i, v in enumerate(plan, 1) if v.get("cancelSave")] == [cancel["step"]]
            and cancel.get("error") == "ExportCancelled" and "error" not in retry and "error" not in save,
            "取消与保存顺序不符")
    require(all(e is cancel or (e in previews and e["error"] == "ApiError"
                                and e["step"] < previews[-1]["step"]) for e in errors),
            "有未恢复的请求错误")
    # An ExportCancelled reply historically has no revision or filename. In
    # that case compare both independent chooser prompts with the retry below.
    require(preview["revision"] == retry["revision"] == save["revision"]
            and cancel.get("revision", save["revision"]) == save["revision"]
            and re.fullmatch("[0-9a-f]{64}", save["revision"]), "预览与保存的版本摘要不同")
    dialogs = [json.loads(v) for v in checked_file(folder, "dialogs.jsonl").read_text("utf8").splitlines()]
    require(len(dialogs) == 2 and dialogs[0] == dialogs[1] and dialogs[0]["dialog"] == "save"
            and not dialogs[0]["folder"], "应出现两次相同的模拟文件保存选择")
    chosen = plain(folder / "chosen", folder=True)
    files = list(chosen.iterdir())
    require(len(files) == 1 and files[0].name == retry["leaf"] == dialogs[0]["suggested"]
            and all(e.get("leaf", retry["leaf"]) == retry["leaf"] for e in (cancel, save))
            and files[0].name.endswith("_" + save["revision"][:8] + ".zip"), "保存文件不唯一或与确认版本不符")
    path = checked_file(folder, "chosen/" + files[0].name)
    size = path.stat().st_size
    require(0 < size < 128 * 1024**2 and save.get("bytes", size) == size and fingerprint(path) == save["sha256"],
            "保存的 ZIP 摘要不符")
    return path, save, [e["step"] for e in errors if e is not cancel]


def verify_publication_events(events, d):
    """A revision shared by three events alone cannot bind the ZIP to the preview."""
    trace = d["params"]["provenance"]
    require(trace.get("revision") == "desktop-2", "缺少本版服务使用的归档追溯版本")
    parameters = digest(json.dumps(d["params"], ensure_ascii=False, allow_nan=False, sort_keys=True,
                                   separators=(",", ":")).encode())
    sources = [{k: v[k] for k in ("id", "name", "kind", "sha256", "conditions") if k in v}
               for v in trace["inputs"]]
    expected = dict(id=d["id"], project=d["project"], asset=d["asset"], engine=d["engine"],
                    created=d["created"], method=d["operation"], rows=len(d["data"]["rows"]),
                    version=trace["version"], parent=trace["parent"], inputs=sources,
                    sha256=trace["output_sha256"], parameters_sha256=parameters)
    for event in events:
        if event.get("operation") == d["operation"] and event.get("action") == "preview":
            require(event.get("api") == "/api/desktop/research", "研究预览接口不符")
        if event.get("kind") != "publication":
            continue
        require(event.get("api") == "/api/desktop/figures/proof", "出版预览或保存接口不符")
        if event["action"] == "save":
            require("bytes" in event and "leaf" in event, "保存事件缺少文件名或字节数")
        if event["action"] == "preview":
            results = event["results"]
            require(event["project"] == d["project"] and len(results) == 1 and
                    all(results[0][k] == v for k, v in expected.items()), "出版预览与导出记录不一致")


def verify_images(num, d, raw):
    """Check both the original file identity and the pixels used to render the panels."""
    data = d["data"]
    linked = {}
    if num in (8, 27):
        pairs = d["params"]["pairs"]
        slots = {"xray": "X 射线", "ct": "微米 CT"} if num == 8 else {"photo": "样照"}
        require(len(data["image_pairs"]) == len(data["rows"]), "配对图行数不符")
        for panel, row in zip(data["image_pairs"], data["rows"]):
            key = row["编号与测点"]
            require(panel["id"] == key, "图像编号与测点错配")
            for slot, column in slots.items():
                photo = panel[slot]
                expected = key.replace(" · ", "-") + {"xray": "-XR", "ct": "-CT", "photo": ""}[slot] + ".png"
                require(photo["filename"] == row[column] == expected
                        and photo["photo_sha256"] == row[column + " SHA-256"]
                        and {"asset": photo["asset"], "key": key.split(" · "), "slot": slot} in pairs,
                        "图像、类型或编号不对应")
                linked[photo["asset"]] = photo
    elif num in (92, 96):
        linked[d["asset"]] = data["sketch"]["source"]
    require(linked.keys() == raw.keys(), "缺少底图或出现未选择的图像")
    for asset, photo in linked.items():
        require(photo["photo_sha256"] == digest(raw[asset]), "底图摘要不符")
        with Image.open(BytesIO(base64.b64decode(photo["image"], validate=True))) as im, \
                Image.open(BytesIO(raw[asset])) as src:
            require(im.size == src.size == (photo["width"], photo["height"])
                    and not ImageChops.difference(im.convert("RGB"), src.convert("RGB")).getbbox(),
                    "底图尺寸或像素不符")


def verify_store(folder, names, num, d, save, inputs):
    # Only open the completed, isolated replay store. No migrations or WAL creation.
    dbfile = checked_file(folder, "store/项目/projects.sqlite3")
    with closing(sqlite3.connect(dbfile.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA query_only=ON")
        result = dict(db.execute("SELECT * FROM results WHERE id=?", (d["id"],)).fetchone())
        result.update(data=json.loads(result["data"]), params=json.loads(result["params"]))
        require(result == d, "出版记录与已归档的内容不同")
        outputs = list(db.execute("SELECT * FROM outputs"))
        require(len(outputs) == 1, "取消后产生了多余输出或未登记输出")
        out = outputs[0]
        require(out["project"] == d["project"] and out["kind"] == "publication" and
                out["id"] == save["output"] and out["sha256"] == save["sha256"], "导出历史与保存事件不同")
        # Importing an observation can create gem records before the study
        # result. The output itself must link only to the result we reviewed.
        links = [tuple(r) for r in db.execute("SELECT output,result FROM output_results")]
        require(links == [(out["id"], d["id"])], "导出历史未关联到当前结果")
        cached = checked_file(folder, "store/分析结果/" + out["filename"])
        require(cached.stat().st_size == out["size"] and digest(cached.read_bytes()) == out["sha256"],
                "归档副本摘要与所选文件不同")
        assets = {r["id"]: r for r in db.execute("SELECT * FROM assets")}
    require(len(assets) == len(names), "原件数量不同")
    for source in inputs:
        saved = assets[source["id"]]
        require(all(saved[k] == source[k] for k in ("id", "name", "kind", "sha256")), "输入来源与样品库不符")
    hashes, images = {}, {}
    for uid, asset in assets.items():
        blob, name = asset["content"], asset["name"]
        require(asset["project"] == d["project"] and digest(blob) == asset["sha256"]
                and len(blob) == asset["size"], "原件字节或所属项目不符")
        if asset["kind"] == "gem":
            gem = json.loads(blob)
            name = gem["photo_name"]
            blob = images[uid] = base64.b64decode(gem["photo"], validate=True)
            require(digest(blob) == gem["photo_sha256"], "观察原始照片摘要不同")
        require(name in names and name not in hashes and Path(name).name == name, "原件名称错误或重复")
        source = list(EXAMPLES.rglob(name))
        require(len(source) == 1 and source[0].resolve() == source[0]
                and source[0].read_bytes() == blob == checked_file(folder.parent, "inputs/" + name).read_bytes(),
                "教学样例、输入副本和归档原件的内容不同")
        hashes[name] = digest(blob)
    unused = set(assets) - {s["id"] for s in inputs}
    # #91 first opens a CIF with no ADPs and must leave it out of the successful result.
    require([assets[k]["name"] for k in unused] == (["Al.cif"] if num == 91 else []), "来源漏记或关联了错误原件")
    verify_images(num, d, images)
    return hashes


def verify_record(num, manifest, d):
    op, count = METHODS[num]
    params = d["params"]
    proof, research = params["provenance"], d["data"]["research"]
    inputs = proof["inputs"]
    require(manifest["result"] == d["id"] and manifest["project"] == d["project"]
            and manifest["engine"] == d["engine"] == "5.2.3" and manifest["inputs"] == inputs
            and inputs[0]["id"] == d["asset"] and len({s["id"] for s in inputs}) == len(inputs)
            and manifest["method"] == d["operation"] == research["operation"] == proof["method"] == op
            and manifest["version"] == proof["version"] == 1
            and manifest["parent"] == proof["parent"] is None
            and research["revision"] == 1 and num in research["papers"] and len(d["data"]["rows"]) == count,
            "项目、方法、练习编号、输入或版本不符")
    expected = [d[k] for k in ("id", "project", "asset", "operation", "engine", "created")]
    stamp = packed([expected, {k: v for k, v in params.items() if k != "provenance"},
                    {k: v for k, v in proof.items() if k != "record_sha256"}])
    require(proof["record_sha256"] == stamp and proof["output_sha256"] == packed(d["data"]),
            "归档参数或计算结果摘要无效")
    return inputs


def csv_rows(raw):
    return list(csv.reader(StringIO(raw.decode("utf-8-sig"))))


def verify_package(z, num):
    members = z.infolist()
    names = {s.filename for s in members}
    require(len(names) == len(members) <= 40 and all(s.file_size > 0 and Path(s.filename).name == s.filename
                                                    for s in members)
            and sum(s.file_size for s in members) < 128 * 1024**2, "ZIP 有重复、异常路径或体积异常")
    manifest = json.loads(z.read("manifest.json"))
    checks = manifest["sha256"]
    required = CORE | set(EXTRAS.get(METHODS[num][0], "").split())
    require(required <= set(checks) == names - {"manifest.json"}, "出版清单或配套文件不完整")
    for name, expected in checks.items():
        require(digest(z.read(name)) == expected, "ZIP 成员摘要错误 " + name)
    d = json.loads(z.read("record.json"))
    verify_record(num, manifest, d)
    rows = d["data"]["rows"]
    table = [list(rows[0])] + [["" if item is None else str(item) for item in r.values()] for r in rows]
    require(all(list(r) == table[0] for r in rows) and csv_rows(z.read("table.csv")) == table,
            "导出表格与归档表头、数据或精度不同")
    return manifest, d


def verify_size(z, plan, manifest):
    width, dpi = 85, 300
    for step in plan:
        action = step["action"]
        if action[0] == "tap":
            width = {"单栏 85": 85, "双栏 180": 180, "A4 170": 170}.get(action[1], width)
            if action[1] in ("300 dpi", "600 dpi"):
                dpi = int(action[1].split()[0])
    require(manifest["style"]["width"] == width and manifest["style"]["dpi"] == dpi, "出版设置与手势不符")
    with Image.open(BytesIO(z.read("figure.png"))) as im:
        pixels = list(im.size)
        require(im.format == "PNG" and pixels == manifest["rendering"]["png_pixels"]
                and abs(im.width - round(width * dpi / 25.4)) <= 1, "PNG 版宽或像素不符")
        im.verify()
    svg = re.search(rb'<svg\b[^>]*width="([\d.]+)pt"[^>]*height="([\d.]+)pt"', z.read("figure.svg"))
    pdf = re.search(rb"/MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)\s*\]", z.read("figure.pdf"))
    for box in (svg, pdf):
        require(box and abs(float(box[1]) * 25.4 / 72 - width) <= 0.5
                and abs(round(float(box[2]) * dpi / 72) - pixels[1]) <= 1, "矢量图与 PNG 的物理尺寸不符")
    return dict(width_mm=width, dpi=dpi, pixels=pixels)


def near(actual, ref, tolerance=1e-6):
    return math.isclose(float(actual), ref, rel_tol=0, abs_tol=tolerance)


def verify_annotations(num, z, data, params):
    sketch = data["sketch"]
    a = json.loads(z.read("annotation-layers.json"))
    expected = [(x["label"], len(x["points"])) for x in a["layers"]]
    require(a["scale"] == sketch["scale"] == params["scale"] == 0.45 and
            a["insets"] == sketch["insets"] == (num == 96) and [a["width"], a["height"]] == [1280, 720]
            and a["photo_sha256"] == sketch["source"]["photo_sha256"]
            and a["units"] == "px; origin top-left; x right; y down"
            and a["layers"] == sketch["layers"] == params["layers"]
            and all((row["标注"], row["顶点数"]) == shape and json.loads(row["像素坐标"]) == layer["points"]
                    for row, shape, layer in zip(data["rows"], expected, a["layers"], strict=True)),
            "图层坐标、标注或标定值不符")
    def bounds(layer, target, tolerance):
        xs, ys = zip(*layer["points"])
        actual = min(xs), min(ys), max(xs), max(ys)
        return all(near(x, y, tolerance) for x, y in zip(actual, target))

    if num == 92:
        require([x["type"] for x in a["layers"]] == ["outline", "hole", "plate", "attached"] and
                bounds(a["layers"][0], (164, 102, 1030, 587), 2) and
                bounds(a["layers"][2], (768, 319, 1190, 620), 2) and
                bounds(a["layers"][3], (1008, 287, 1165, 429), 2) and
                expected == [("主晶", 8), ("孔洞", 12), ("薄片", 4), ("附晶", 4)] and
                all(near(math.hypot(x - 428, y - 302), 72, 2) for x, y in a["layers"][1]["points"]),
                "编辑后的主晶轮廓或孔洞偏离教学底图")
    else:
        require(expected == [("孔洞", 2), ("附晶", 2), ("条带", 2), ("c", 2), ("(001)", 2)] and
                [x["type"] for x in a["layers"]] == ["frame", "frame", "band", "axis", "face"] and
                bounds(a["layers"][0], (295, 185, 561, 419), 1) and
                bounds(a["layers"][1], (964, 242, 1210, 474), 1),
                "拖动取景框后的坐标或标注不符")
    return {"layers": expected, "µm/px": a["scale"]}


def checkpoint(num, z, d):
    """Small fixed teaching-data controls, independent of the application code.

    Fitted values are regression checks. Domain validation against independent
    reference instruments remains a separate task.
    """
    data, params = d["data"], d["params"]
    rows = data["rows"]
    first = rows[0]

    def column(name):
        return [r[name] for r in rows]

    def attachment(name):
        return csv_rows(z.read(name))[1:]

    if num == 2:
        keep = [r["样品编号"] for r in rows if r["状态"] == "保留"]
        require(keep == "S01 S02 S03 S06 S11 S12 S17 S18".split(), "Fe、Ga 边界筛选编号不符")
        return {"kept": keep}
    if num == 5:
        colorless = [(r["磷光"], r["频数"], r["组内百分比 (%)"], r["未测数"]) for r in rows if r["体色"] == "无色"]
        require(colorless == [("蓝色", 3, 75, 1), ("橙色", 1, 25, 1)] and rows[-1]["未测数"] == 2
                and rows[-1]["组内百分比 (%)"] is None, "未测或组内百分比错误")
        return {"colorless": colorless}
    if num == 8:
        require(column("编号与测点") == ["P02 · B", "P01 · A"], "X 射线与 CT 的样品顺序不符")
        return {"pairs": column("编号与测点")}
    if num == 15:
        coords = set(zip(column("东坐标 (m)"), column("北坐标 (m)")))
        require(len(coords) == 12 and params["credit"] and near(first["东坐标 (m)"], 11354588.061, .001)
                and near(first["北坐标 (m)"], 2875744.624, .001), "Web Mercator 控制点不符或缺少底图来源")
        return {"sites": len(coords), "T01_m": [first["东坐标 (m)"], first["北坐标 (m)"]]}
    if num == 27:
        for r in rows:
            delta = math.sqrt(sum((r["仪器" + k] - r["视觉" + k])**2 for k in ("L*", "a*", "b*")))
            require(near(r["ΔE*ab"], delta) and near(delta, 3), "配对色差不符")
        return {"ΔE*ab": 3, "photos": len(rows)}
    if num in (45, 78):
        prob, scope, scale = (50, "local", 1.53817225) if num == 45 else (99, "cell", 3.36821418)
        require(params["probability"] == str(prob) and params["scope"] == scope and first["位点"] == "Mg1"
                and all(near(first[k + "半轴 (Å)"], sigma * scale)
                        for k, sigma in zip("短中长", (.10, .15, .20))), "Mg1 位移椭球半轴或概率不符")
        return {"probability_percent": prob, "Mg1_major_A": first["长半轴 (Å)"]}
    if num == 48:
        require(first["配位数"] == 6 and near(first["平均键长 (Å)"], 2)
                and near(first["体积 (Å³)"], 32 / 3) and near(first["体积畸变"], 0), "规则八面体几何量不符")
        return {"coordination": 6, "volume_A3": first["体积 (Å³)"]}
    if num in (61, 62):
        require(params["view"] == ("fit" if num == 61 else "ellipse") and column("点数") == [17, 16, 33]
                and all(near(v, ref, .01) for v, ref in zip(column("K₀ (GPa)"), [134.844, 159.190, 128.375]))
                and all(v > 0 for v in column("u(K₀) (GPa)")), "压力组别、体积模量或误差不符")
        return {"view": params["view"], "K0_GPa": column("K₀ (GPa)")}
    if num == 65:
        for i in (0, 3, 6):
            trio = rows[i:i+3]
            require(near(sum(r["主值"] for r in trio), trio[0]["体积系数"])
                    and all(near(sum(r["方向 " + k]**2 for k in "XYZ"), 1) for r in trio),
                    "主轴模长或张量迹不符")
        require(near(first["体积系数"], 90.16805, .001), "热膨胀系数不符")
        return {"trace": column("体积系数")[::3]}
    if num == 74:
        surface = json.loads(z.read("reciprocal-surface.json"))["surface"]
        require(surface["reference"] == [0, 3, 2] and surface["triangles"] == 728 and
                surface["open_edges"] == surface["nonmanifold"] == 0 and
                near(first["强度 (计数)"], 36.654175) and near(rows[-1]["强度 (计数)"], 194.723647)
                and len(attachment("reciprocal-slices.csv")) == 3 * 17**2, "倒易点或连贯等值面不符")
        return {"triangles": surface["triangles"], "intensities": column("强度 (计数)")}
    if num in (82, 84):
        mode, key, ref = ("triplet", "X₃⁺", 1.14160) if num == 82 else ("m1p", "M₁⁺", .36251)
        amps = {r[0]: float(r[1]) for r in attachment("mode-amplitudes.csv")}
        require(params["mode"] == mode and near(amps[key], ref, .00001)
                and column("编号") == list(range(1, 77)), "模式振幅或母子相配对不符")
        return {"mode": mode, key + "_A": amps[key]}
    if num == 91:
        require(first["位点"] == "Mg1" and [first[k + " (Å²)"] for k in ("U¹¹", "U²²", "U³³")]
                == ["0.0100(2)", "0.0225(3)", "0.0400(4)"], "位移参数或不确定度错误")
        return {"Mg1_U11_A2": first["U¹¹ (Å²)"]}
    if num in (92, 96):
        return verify_annotations(num, z, data, params)
    if num == 116:
        grid = attachment("kriging-grid.csv")
        require(len(grid) == 2 * 51 * 41 and near(grid[0][3], 10) and near(grid[0][4], 0)
                and all(near(r["观测值"] - r["留一预测"], r["观测减预测"]) for r in rows), "克里金网格或交叉验证残差不符")
        return {"grid_rows": len(grid), "T01_prediction": first["留一预测"]}
    if num == 123:
        for r in rows:
            total = sum(r["相对 " + k] for k in "XYZ")
            require(near(r["x 色品坐标"], r["相对 X"] / total) and near(r["y 色品坐标"], r["相对 Y"] / total)
                    and near(r["相对 Y"], 100), "XYZ 至 xy 换算不符")
        require(near(first["x 色品坐标"], .64147943), "发射光谱色品坐标不符")
        return {"sample_A_xy": [first["x 色品坐标"], first["y 色品坐标"]]}
    if num == 133:
        fraction = float(attachment("libs-variance.csv")[2][3])
        require(near(fraction, 96.4936, .001) and len(set(column("组别"))) == 6 and
                all(near(sum(column(pc)), 0, .0001) for pc in ("PC1", "PC2", "PC3")), "PCA 中心化或累计方差错误")
        return {"PC1_to_PC3_percent": fraction}
    if num == 151:
        require(all(near(r["δ (mm/s)"], center, .001) and near(r["|ΔEQ| (mm/s)"], split, .001)
                    and r["u(δ)"] > 0 for r, center, split in zip(rows, (.38, 1.14), (.68, 2.34)))
                and near(sum(column("面积占比 (%)")), 100), "双峰位移、分裂或面积分数不符")
        return {"delta_mm_s": column("δ (mm/s)"), "splitting_mm_s": column("|ΔEQ| (mm/s)")}
    if num in (160, 161):
        spots = attachment("isotope-spots.csv")
        used = sum(int(r[3]) for r in spots)
        target, err, accepted = (35.017, .002, 17) if num == 160 else (1797.29, .02, 52)
        require(near(first["年龄 (Ma)"], target, err) and first["2σ (Ma)"] > 0 and
                used == accepted and .95 < first["MSWD"] < 1.05, "测点筛选、年龄或拟合离散度错误")
        return {"age_Ma": first["年龄 (Ma)"], "accepted": used}
    if num == 164:
        selected = attachment("spectral-selected.csv")
        coords = [first[f"选点 {k} (μm)"] for k in "XYZ"]
        integrals = [sum(float(r[1]) * float(r[j]) for r in selected) for j in (2, 3, 4)]
        require(len(attachment("spectral-voxels.csv")) == 11 * 11 * 9 and len(selected) == 39
                and coords == [24, 48, 50] and all(near(v, ref) and near(val, ref)
                    for v, val, ref in zip(integrals, column("选点带积分 (计数·nm)"), (7390, 2689.6, 4232))),
                "选点原谱、体素数或各波段积分错误")
        return {"xyz_um": coords, "integrals": integrals}
    if num == 174:
        require(Counter(column("位置")) == {"区内": 12, "区界": 2, "图外": 2}
                and first["图区"] == "Pc" and rows[-1]["化学分区"] == "不定名", "TAS 分区或界外点处理不符")
        return {"boundary": 2, "outside": 2}
    raise EvidenceError("缺少科学核查点")


def verify_case(stage, name, sample, *, batch_only=False):
    num = int(name[-3:])
    op, nrows = METHODS[num]
    script = checked_file(SCRIPTS, name + ".json")
    plan = load(script)
    folder = stage / ("walk-" + name)
    if not batch_only and not folder.exists():
        folder = stage / "walk"
    require(folder.exists() and folder.resolve() == folder and checked_file(folder, "private").stat().st_size,
            "缺少隔离回放目录")
    events, trace = verify_steps(folder, plan)
    require(not batch_only or not trace["live_probe"], "整批验收不能混入临时探查记录")
    path, save, recovered = verify_flow(folder, plan, events, op, nrows)
    names = [f for step in plan for f in step.get("files", [])]
    require(sample.name in names and checked_file(EXAMPLES, sample).is_file(), "教学文件与清单不符")
    with ZipFile(path) as z:
        manifest, d = verify_package(z, num)
        verify_publication_events(events, d)
        settings = verify_size(z, plan, manifest)
        sources = verify_store(folder, names, num, d, save, manifest["inputs"])
        control = checkpoint(num, z, d)
    return dict(case=name, status="passed", operation=op, **trace, recovered_preview_errors=recovered,
                script_sha256=digest(script.read_bytes()), original_sha256=sources, result_id=d["id"],
                project_id=d["project"], sources=[{"id": s["id"], "sha256": s["sha256"]}
                                                for s in manifest["inputs"]],
                version=manifest["version"], engine=d["engine"], rows=nrows, **settings,
                record_sha256=d["params"]["provenance"]["record_sha256"], revision=save["revision"],
                zip_sha256=save["sha256"], checkpoint=control)


def audit(stage, names=None):
    stage = plain(stage.absolute(), folder=True)
    require(stage.resolve() == stage, "回放目录发生重定向")
    cases = catalog()
    selected = list(cases) if names is None else names
    require(selected and len(set(selected)) == len(selected)
            and set(selected) <= set(cases) | {"auto005"}, "未知或重复的练习编号")
    origin = load(checked_file(stage, "origin.json"))
    try:
        snapshot = verify_snapshot(stage, origin)
    except (OSError, EvidenceError, KeyError, TypeError) as exc:
        error = str(exc) if isinstance(exc, EvidenceError) else "回放源码快照缺失或无效"
        snapshot = dict(verified=False, error=error)
    results, projects = [], set()
    for name in selected:
        try:
            if not snapshot["verified"]:
                raise EvidenceError(snapshot["error"])
            report = verify_case(stage, name, cases["p" + name[-3:]], batch_only=names is None)
            require(report["project_id"] not in projects, "不同案例重用了同一项目")
            projects.add(report["project_id"])
        except (EvidenceError, OSError, KeyError, ValueError, TypeError, IndexError, sqlite3.Error,
                BadZipFile, EOFError, SyntaxError, ArithmeticError, zlib.error, Image.DecompressionBombError) as exc:
            # Do not copy local paths, image payloads or unvalidated event data into the report.
            problem = str(exc) if isinstance(exc, EvidenceError) else "证据格式或内容异常 " + type(exc).__name__
            report = dict(case=name, status="failed", error=problem)
        results.append(report)
    passed = sum(r["status"] == "passed" for r in results)
    return dict(scope="flutter_tester 可见控件回放，系统文件选择器为模拟。未核验 Windows EXE 或真实仪器。",
                scientific_scope="教学数据核查点与回归比对，独立专业基准另行验证。",
                snapshot=snapshot, utc=origin["utc"], ui_sha256=origin["ui"]["tree_sha256"],
                service_sha256=origin["service_tree_sha256"], harness_sha256=origin["ui"]["harness_sha256"],
                total=len(selected), passed=passed, failed=len(selected)-passed, cases=results)


def main(argv=None):
    parser = argparse.ArgumentParser(description="核查 5.2.3 教学手势回放和对应出版包")
    parser.add_argument("stage", type=Path, help="observe522_papers.py --study 输出根目录")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--all", action="store_true", help="同一批次的全部 25 项，不含附加自动识别路径")
    mode.add_argument("--case", action="append", choices=[*catalog(), "auto005"], help="单条或重复指定多条")
    parser.add_argument("--report", type=Path, help="写入新的 JSON 证据文件，不覆盖旧报告")
    args = parser.parse_args(argv)
    try:
        result = audit(args.stage, args.case)
        if args.report:
            raw = json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
            with args.report.open("x", encoding="utf8") as f:
                f.write(raw)
    except FileExistsError:
        print("指定的报告已存在，请使用新文件名。", file=sys.stderr)
        return 2
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(str(exc) if isinstance(exc, EvidenceError) else "无法读取或写入核查资料 " + type(exc).__name__,
              file=sys.stderr)
        return 2
    snapshot = result["snapshot"]
    if snapshot["verified"]:
        labels = {True: "一致", False: "已变化", None: "无法比较"}
        print("历史源码快照完整。与当前工作树比较", {k: labels[v] for k, v in snapshot["workspace_match"].items()})
    for item in result["cases"]:
        if item["status"] == "failed":
            print(item["case"], "FAIL", item["error"])
        else:
            print(item["case"], "PROBE" if item["live_probe"] else "PASS", item["steps"], "steps",
                  item["rows"], "rows", item["pixels"], item["zip_sha256"][:12])
    print(f"flutter_tester {result['passed']}/{result['total']}，模拟文件选择器")
    return 1 if result["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
