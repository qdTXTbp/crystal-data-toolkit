"""Additive desktop routes for saved projects and local compatibility tools."""

from pathlib import Path
import hashlib
import os
import subprocess
import sys
import tempfile
from threading import Lock

from core.output import save_version
from core import settings, curve_import
from workbench import analysis, outputs
from workbench.app import LABELS, csv_result, result_report
from workbench.store import Projects, pack
from .core import STATE, _load_session, list_files, save_session
from .routes_files import post_add

ROOT = Path(settings.app_dir())
PROJECT_LOCK = Lock()
MAX_ASSET = 32 * 1024 * 1024
SUFFIXES = {".csv", ".txt", ".dat", ".asc", ".xy", ".tsv", ".jws", ".jdx", ".dx",
            ".spc", ".cif", ".cif2", ".xlsx", ".xlsm", ".ins", ".res", ".vasp", ".pdb",
            ".cube", ".xsf", ".sdf", ".mol"}


def store():
    path = os.environ.get("CRYSTAL_PROJECT_DB")
    if path:
        return Projects(Path(path))
    if (not getattr(sys, "frozen", False) and not os.environ.get("CRYSTAL_DATA_ROOT")
            and not settings._load_settings().get("data_dir")):
        return Projects(ROOT / "data" / "projects.sqlite3")
    return Projects(Path(settings.data_root()) / "项目" / "projects.sqlite3")


def projects(_):
    return {"projects": store().list()}


def project_get(q):
    from workbench.tutorial import progress
    db = store()
    item = db.overview(q.get("id", [""])[0])
    guide = progress(db,item["id"])
    if guide:
        item["tutorial"] = guide
    return item


def project_create(body):
    return store().create(body.get("name"))


def project_log(q):
    db = store()
    record = db.result(q.get("id", [""])[0], q.get("result", [""])[0])
    return {**record, "label": LABELS.get(record["operation"], record["operation"])}


def _read_asset(path):
    with path.open("rb") as file:
        content = file.read(MAX_ASSET + 1)
    if not content or len(content) > MAX_ASSET:
        raise ValueError("单个文件需非空且不超过 32 MiB。")
    return content


def _validate_axis(kind, curve):
    label = curve.header[curve.x].casefold()
    angle = any(word in label for word in ("2θ", "2theta", "2-theta", "2 theta", "°"))
    wave = any(word in label for word in ("cm-1", "cm⁻¹", "cm^-1", "拉曼", "raman", "波数"))
    if (("nm" in label and kind != "uvvis") or (kind in ("xrd","uvvis") and wave) or (kind != "xrd" and angle)
            or (kind == "ir" and ("raman" in label or "拉曼" in label))):
        raise curve_import.CurveError("unit", 1, curve.x+1,
                                      "表头与所选物理量冲突，请检查数据类型和单位。")


def project_tutorial(body):
    from workbench.tutorial import handle
    return handle(store(),body)


def project_presets(body):
    import json
    from uuid import uuid4
    domain=body["domain"]
    if domain not in ("instrument","publication"):
        raise ValueError("未知预设类型。")
    folder=Path(settings.data_root())/"个人预设"/domain
    folder.mkdir(parents=True,exist_ok=True)
    if body.get("title"):
        title=str(body["title"]).strip()[:80]
        value=body["value"]
        if not isinstance(value,dict) or len(pack(value))>32768:
            raise ValueError("预设内容无效。")
        save_version(folder/(uuid4().hex+".json"),pack({"title":title,"value":value}).encode())
    items=[]
    for path in sorted(folder.glob("*.json"),key=lambda p:p.stat().st_mtime,reverse=True):
        try:
            obj=json.loads(path.read_bytes())
            if isinstance(obj.get("value"),dict) and obj.get("title"):
                items.append(obj)
        except (ValueError,OSError,AttributeError):
            continue
    return {"items":items}


def project_check(body):
    """Read-only preflight. Return editable column choices even for invalid curves."""
    from itertools import islice
    path = Path(body["path"])
    kind = body["kind"]
    if kind not in analysis.AXIS or path.suffix.lower() not in curve_import.TEXT:
        raise ValueError("请选择文本曲线文件。")
    content = _read_asset(path)
    from workbench.import_issues import diagnose
    try:
        sample = list(islice(curve_import.records(content), 21))
    except curve_import.CurveError as exc:
        return dict(name=path.name, axis=analysis.AXIS[kind], rows=[],
                    sha256=hashlib.sha256(content).hexdigest(), error=str(exc), issue=diagnose(content,exc))
    if not sample or len(sample[0][1]) > 128:
        exc = curve_import.CurveError("width", sample[0][0] if sample else 1, 129 if sample else 1,
                                      "预览需要 1–128 列非空数据。")
        return dict(name=path.name, axis=analysis.AXIS[kind], rows=[],
                    sha256=hashlib.sha256(content).hexdigest(), error=str(exc), issue=diagnose(content,exc))
    first = sample[0][1]
    mapping = body.get("mapping") or {}
    x = mapping.get("x_column", 1)
    if type(x) is not int or not 1 <= x <= len(first):
        raise ValueError("横坐标列超出范围。")
    try:
        float(first[x-1])
        header = [""] * len(first)
    except ValueError:
        header = [v.strip() for v in first]
        sample = sample[1:]
    selected = mapping.get("y_columns", [i+1 for i, v in enumerate(header)
                           if i+1 != x and v.casefold() not in curve_import.NOTES])
    choice = {"header": header, "x_column": x, "y_columns": selected}
    for key in ("error_columns", "note_columns"):
        if key in mapping:
            choice[key] = mapping[key]
    if mapping.get("missing_policy","reject")!="reject":
        choice["missing_policy"]=mapping["missing_policy"]
    result = {"name": path.name, "axis": analysis.AXIS[kind], "mapping": choice,
              "sha256": hashlib.sha256(content).hexdigest(),
              "rows": [[n, [value[:100] for value in row[:128]]] for n, row in sample[:20]]}
    try:
        curve = analysis.parse_curve(content, choice)
        _validate_axis(kind, curve)
        analysis.read_series({"kind": kind, "suffix": path.suffix.lower()}, curve)
        result["quality"] = curve.metadata()
    except ValueError as exc:
        result["error"] = str(exc)
        result["issue"] = diagnose(content,exc)
    return result


def project_issues(body):
    from workbench.import_issues import export
    check = project_check(body)
    if check["sha256"] != body.get("sha256"):
        raise ValueError("文件已变化，请重新预览后导出。")
    return export(check,Path(settings.data_root())/"导入检查")


def workspace_file(raw):
    from .core import cif_path
    if not isinstance(raw, str) or not raw or (raw not in STATE["files"] and raw != cif_path()):
        raise ValueError("该文件已不在工作区，请重新打开。")
    return Path(raw)


def project_identity(body):
    path = workspace_file(body.get("path"))
    suffix = path.suffix.lower()
    if suffix not in (analysis.TEXT | analysis.SPECTRUM | analysis.STRUCTURE):
        raise ValueError("当前格式不支持直接归档。")
    checksum = hashlib.sha256(_read_asset(path)).hexdigest()
    db = store()
    with db.connect() as conn:
        links = [dict(row) for row in conn.execute("""
            SELECT a.id,a.project,a.name,a.kind,p.name AS sample
            FROM assets a JOIN projects p ON a.project=p.id
            WHERE a.sha256=? AND a.suffix=? ORDER BY a.rowid DESC
        """, (checksum,suffix))]
    # A materialized sample has an unambiguous origin even when bytes are shared.
    root = Path(settings.data_root()) / "项目"
    origin = next((a["id"] for a in links if path.parent == root/a["project"]/a["id"]), None)
    return dict(path=body["path"],name=path.name,sha256=checksum,links=links,origin=origin,
                structure=suffix in analysis.STRUCTURE, text=suffix in analysis.TEXT)


def project_add(body):
    db = store()
    project = body.get("project")
    db.overview(project)
    entries = body.get("paths", [])
    if not isinstance(entries, list) or not 1 <= len(entries) <= 500:
        raise ValueError("请为样品选择 1–500 个文件。")
    if "workspace_sha256" in body:
        if len(entries) != 1:
            raise ValueError("一次只能归档一个工作区文件。")
        workspace_file(entries[0])
    added, errors = [], []
    for raw in entries:
        path = Path(raw)
        try:
            content = _read_asset(path)
            if "workspace_sha256" in body and hashlib.sha256(content).hexdigest() != body["workspace_sha256"]:
                raise ValueError("工作区文件已变更，请退出后重新核对归档来源。")
            mapping = body.get("mapping")
            if raw == body.get("checked_path") and hashlib.sha256(content).hexdigest() != body.get("sha256"):
                raise ValueError("预览后文件已变更，请重新检查。")
            if body.get("kind") in analysis.AXIS and path.suffix.lower() in curve_import.TEXT:
                curve = analysis.parse_curve(content, mapping)
                _validate_axis(body["kind"], curve)
            else:
                mapping = None
            added.append(db.import_file(project, path.name, body.get("kind"), content, mapping, body.get("conditions")))
        except (OSError, ValueError, LookupError) as exc:
            errors.append(f"{path.name}：{exc}")
        except Exception as exc:
            errors.append(f"{path.name}：{type(exc).__name__}: {exc}")
    result={"added":added,"errors":errors}
    if errors:
        folder=Path(settings.data_root())/"导入检查"
        folder.mkdir(parents=True,exist_ok=True)
        result["issues"]=str(save_version(folder/"导入问题.txt",("\n".join(errors)).encode("utf-8-sig")))
    return result


def _materialize(db, project, item):
    asset = db.asset(project, item["id"])
    suffix = asset["suffix"] if asset["suffix"] in SUFFIXES else ".bin"
    folder = Path(settings.data_root()) / "项目" / project / asset["id"]
    folder.mkdir(parents=True, exist_ok=True)
    name = Path(asset["name"]).name
    if Path(name).suffix.lower() != suffix or ":" in name or "\\" in name or "/" in name:
        name = "原始数据" + suffix
    file = folder / name
    if file.is_file() and hashlib.sha256(file.read_bytes()).hexdigest() == asset["sha256"]:
        return str(file)
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as handle:
        handle.write(asset["content"])
        temp = Path(handle.name)
    try:
        temp.replace(file)
    finally:
        temp.unlink(missing_ok=True)
    return str(file)


def project_archive(body):
    from workbench import archive
    root=Path(settings.data_root())
    if body["action"]=="restore":
        return archive.restore(Path(body["path"]),root)
    if body["action"]=="backup":
        return archive.backup(store(),root)
    if body["action"]=="diagnostics":
        return archive.diagnostics(store(),root)
    raise ValueError("未知归档操作。")


def project_reference(body):
    from workbench.reference import evidence
    return evidence(store(), body)


def project_batch(body):
    from workbench.batches import handle, export_completed
    if body["action"] == "export":
        return export_completed(store(), body["project"], body["job"],
                                Path(settings.data_root()) / "分析结果")
    return handle(store(),body)


def project_catalog(q):
    from workbench.comparison import catalog
    return catalog(store())


def project_observe(body):
    from workbench.gemology import snapshot
    from uuid import uuid4
    db = store()
    project = body["project"]
    db.overview(project)
    content = snapshot(body["fields"],body.get("photo"))
    item = db.import_file(project, f"观察-{uuid4().hex[:12]}.json", "gem",content)
    return db.calculate(project,item["id"],"gem",{})


def project_open(body):
    db = store()
    project = db.overview(body.get("project"))
    project["assets"] = [a for a in project["assets"] if a["kind"] != "gem"]
    if not project["assets"]:
        raise ValueError("请从分析记录查看宝石观察表。")
    with PROJECT_LOCK:
        paths = [_materialize(db, project["id"], item) for item in project["assets"]]
        eligible = [(item["id"], path) for item, path in zip(project["assets"], paths)]
        if body.get("asset"):
            active = next((path for item_id, path in eligible if item_id == body["asset"]), None)
            if active is None:
                raise ValueError("所选文件不在这个样品内。")
        else:
            active = next((path for item, path in zip(project["assets"], paths)
                           if item["kind"] in {"raman", "ir", "xrd", "structure"}), paths[0] if paths else None)
        post_add({"paths": paths})
        if active:
            STATE["active"] = active
            save_session()
    return {"name": project["name"], "files": list_files(), "active": active}


def project_fit_source(body):
    asset = store().asset(body["project"], body["asset"])
    if asset["kind"] not in analysis.AXIS:
        raise ValueError("分峰拟合需要光谱或衍射数据。")
    xs, ys, name, channel = analysis.selected_series(asset, body)
    # Only the plot may be reduced. Interval validation uses every measured X.
    return {"axis": analysis.AXIS[asset["kind"]], "channel": channel,
            "samples": xs, "series": [analysis.display_series(xs, ys, name)]}


def project_analyze(body):
    options = body.get("options") or {}
    if not isinstance(options, dict):
        raise ValueError("无效的分析参数。")
    db = store()
    parent = body.get("parent")
    if parent:
        previous = db.result(body["project"], parent)
        options = {**previous["params"], **options}
        options.pop("provenance", None)
    return db.calculate(body.get("project"), body.get("asset"), body.get("operation"), options, parent)


def project_source(body):
    """Read the archived bytes, without reordering or applying missing-value policies."""
    from itertools import islice
    import json
    asset = store().asset(body["project"], body["asset"])
    if hashlib.sha256(asset["content"]).hexdigest() != asset["sha256"]:
        raise ValueError("原件校验失败，请检查样品库备份。")
    offset = body.get("offset", 0)
    if type(offset) is not int or not 0 <= offset <= 10000000:
        raise ValueError("原始数据起始位置无效。")
    reply = dict(asset=asset["id"], project=asset["project"], sha256=asset["sha256"])
    if asset["kind"] == "structure":
        structure = analysis.read_structure(asset)
        return dict(reply, cell=analysis.crystal_table(asset,"cell",structure)[1]["rows"][0],
                    sites=analysis.crystal_table(asset,"sites",structure)[1]["rows"])
    if asset["kind"] == "gem":
        return dict(reply, fields=json.loads(asset["metadata"])["observation"])
    if asset["suffix"] in curve_import.TEXT:
        rows = curve_import.records(asset["content"])
        source = "按原始行号显示，未应用掩蔽或插值。"
    else:
        _, xs, series = analysis.read_series(asset)
        rows = enumerate(zip(xs, *(v for _,v in series)), 1)
        source = "仪器文件解析值，按横轴升序显示。"
    page = list(islice(rows, offset, offset + 51))
    return dict(reply, rows=[[n, [str(v)[:512] for v in row[:128]]] for n,row in page[:50]],
                more=len(page)>50, note=source + " 每页 50 行，最多显示 128 列，每格预览 512 字符。")


def project_outputs(body):
    db = store()
    project = body["project"]
    if body["action"] == "list":
        return outputs.history(db, project)
    if body["action"] == "verify":
        return outputs.inspect(db, project, body["output"], Path(settings.data_root()) / "分析结果",
                               body.get("result"))
    raise ValueError("未知导出记录操作。")


def project_publication(q):
    from workbench.publication import build
    project = q["id"][0]
    db = store()
    record = db.result(project, q["result"][0])
    preview = q.get("preview", ["0"])[0] == "1"
    options = {k:values[0] for k,values in q.items() if k in ("width","font","line","dpi","decimals","footnote","family")}
    options.update({k:q[k][0] == "1" for k in ("legend","mono","reverse") if k in q})
    payload = build(record, db.overview(project)["name"], options, preview)
    if preview:
        return payload
    folder = Path(settings.data_root()) / "分析结果"
    folder.mkdir(parents=True, exist_ok=True)
    output = save_version(folder / f"图表_{record['operation']}_{record['id']}.zip", payload)
    key = outputs.register(db, project, "publication", output, [(record["id"], None)], payload)
    return {"path": str(output), "bytes": len(payload), "result": record["id"], "output": key}


def project_report(q):
    project = q.get("id", [""])[0]
    folder = Path(settings.data_root()) / "分析结果"
    folder.mkdir(parents=True, exist_ok=True)
    db = store()
    overview = db.overview(project)
    payload = result_report(db, project, overview)
    report = save_version(folder / f"样品_{overview['id']}_分析报告.html", payload)
    links = [(row["id"], None) for row in overview["results"]]
    key = outputs.register(db, project, "report", report, links, payload)
    return {"path": str(report), "output": key}


def project_csv(q):
    db = store()
    record = db.result(q.get("id", [""])[0], q.get("result", [""])[0])
    folder = Path(settings.data_root()) / "分析结果"
    folder.mkdir(parents=True, exist_ok=True)
    output = folder / f"样品_{record['operation']}_{record['id']}.csv"
    payload = csv_result(record["data"])
    output = save_version(output, payload)
    key = outputs.register(db, record["project"], "csv", output, [(record["id"], None)], payload)
    return {"path": str(output), "output": key}


def project_json(q):
    db = store()
    record = db.result(q.get("id", [""])[0], q.get("result", [""])[0])
    folder = Path(settings.data_root()) / "分析结果"
    folder.mkdir(parents=True, exist_ok=True)
    output = folder / f"样品_{record['operation']}_{record['id']}.json"
    payload = pack(record).encode("utf-8")
    output = save_version(output, payload)
    key = outputs.register(db, record["project"], "json", output, [(record["id"], None)], payload)
    return {"path": str(output), "output": key}


def legacy(_):
    executable = Path(sys.executable)
    if getattr(sys, "frozen", False):
        program = [str(executable), "--legacy"]
    else:
        program = [str(executable), str(ROOT / "server_main.py"), "--legacy"]
    env = dict(os.environ, CRYSTAL_DATA_ROOT=settings.data_root())
    env.pop("CRYSTAL_DESKTOP_TOKEN", None)
    process = subprocess.Popen(program, cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return {"pid": process.pid}


def data_root(_):
    return {"path": settings.data_root(), "override": bool(os.environ.get("CRYSTAL_DATA_ROOT"))}


def set_data_root(body):
    if os.environ.get("CRYSTAL_DATA_ROOT"):
        raise ValueError("本次运行的数据目录由启动环境指定，请修改启动环境后重开。")
    path = Path(str(body.get("path") or ""))
    if not path.is_absolute() or not path.is_dir():
        raise ValueError("请选择已存在的数据根目录。")
    if not settings._can_write(path):
        raise ValueError("此数据目录不可写。")
    if not settings.set_data_root(str(path)):
        raise OSError("写入工具设置失败。")
    files, active = _load_session()
    STATE.update(files=files, active=active, cif=None, edit_model=None, edit_undo=[], edit_redo=[])
    return {"path": settings.data_root()}


ROUTES = {
    ("GET", "/api/desktop/projects"): projects,
    ("GET", "/api/desktop/project"): project_get,
    ("POST", "/api/desktop/project/create"): project_create,
    ("POST", "/api/desktop/project/tutorial"): project_tutorial,
    ("POST", "/api/desktop/project/presets"): project_presets,
    ("POST", "/api/desktop/project/archive"): project_archive,
    ("POST", "/api/desktop/project/reference"): project_reference,
    ("POST", "/api/desktop/project/batch"): project_batch,
    ("GET", "/api/desktop/project/catalog"): project_catalog,
    ("POST", "/api/desktop/project/observe"): project_observe,
    ("POST", "/api/desktop/project/check"): project_check,
    ("POST", "/api/desktop/project/issues"): project_issues,
    ("POST", "/api/desktop/project/import"): project_add,
    ("POST", "/api/desktop/project/open"): project_open,
    ("GET", "/api/desktop/project/result"): project_log,
    ("POST", "/api/desktop/project/fit-source"): project_fit_source,
    ("POST", "/api/desktop/project/analyze"): project_analyze,
    ("POST", "/api/desktop/project/identity"): project_identity,
    ("POST", "/api/desktop/project/source"): project_source,
    ("POST", "/api/desktop/project/outputs"): project_outputs,
    ("GET", "/api/desktop/project/publication"): project_publication,
    ("GET", "/api/desktop/project/report"): project_report,
    ("GET", "/api/desktop/project/csv"): project_csv,
    ("GET", "/api/desktop/project/json"): project_json,
    ("POST", "/api/desktop/legacy"): legacy,
    ("GET", "/api/desktop/data"): data_root,
    ("POST", "/api/desktop/data"): set_data_root,
}
