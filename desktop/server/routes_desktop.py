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
from workbench import analysis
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
    if not getattr(sys, "frozen", False):
        return Projects(ROOT / "data" / "projects.sqlite3")
    return Projects(Path(settings.data_root()) / "项目" / "projects.sqlite3")


def projects(_):
    return {"projects": store().list()}


def project_get(q):
    return store().overview(q.get("id", [""])[0])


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


def project_check(body):
    """Read-only preflight. Return editable column choices even for invalid curves."""
    from itertools import islice
    path = Path(body["path"])
    kind = body["kind"]
    if kind not in analysis.AXIS or path.suffix.lower() not in curve_import.TEXT:
        raise ValueError("请选择文本曲线文件。")
    content = _read_asset(path)
    sample = list(islice(curve_import.records(content), 21))
    if not sample or len(sample[0][1]) > 128:
        raise ValueError("预览需要 1–128 列非空数据。")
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
    return result


def project_add(body):
    db = store()
    project = body.get("project")
    db.overview(project)
    entries = body.get("paths", [])
    if not isinstance(entries, list) or not 1 <= len(entries) <= 500:
        raise ValueError("请为样品选择 1–500 个文件。")
    added, errors = [], []
    for raw in entries:
        path = Path(raw)
        try:
            content = _read_asset(path)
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
    return {"added": added, "errors": errors}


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


def project_publication(q):
    from workbench.publication import build
    project = q["id"][0]
    db = store()
    record = db.result(project, q["result"][0])
    preview = q.get("preview", ["0"])[0] == "1"
    options = {k:values[0] for k,values in q.items() if k in ("width","font","line","dpi","decimals")}
    options.update({k:q[k][0] == "1" for k in ("legend","mono","reverse") if k in q})
    payload = build(record, db.overview(project)["name"], options, preview)
    if preview:
        return payload
    folder = Path(settings.data_root()) / "分析结果"
    folder.mkdir(parents=True, exist_ok=True)
    output = save_version(folder / f"图表_{record['operation']}_{record['id']}.zip", payload)
    return {"path": str(output), "bytes": len(payload), "result": record["id"]}


def project_report(q):
    project = q.get("id", [""])[0]
    folder = Path(settings.data_root()) / "分析结果"
    folder.mkdir(parents=True, exist_ok=True)
    report = folder / f"样品_{store().overview(project)['id']}_分析报告.html"
    report = save_version(report, result_report(store(), project))
    return {"path": str(report)}


def project_csv(q):
    db = store()
    record = db.result(q.get("id", [""])[0], q.get("result", [""])[0])
    folder = Path(settings.data_root()) / "分析结果"
    folder.mkdir(parents=True, exist_ok=True)
    output = folder / f"样品_{record['operation']}_{record['id']}.csv"
    output = save_version(output, csv_result(record["data"]))
    return {"path": str(output)}


def project_json(q):
    record = store().result(q.get("id", [""])[0], q.get("result", [""])[0])
    folder = Path(settings.data_root()) / "分析结果"
    folder.mkdir(parents=True, exist_ok=True)
    output = folder / f"样品_{record['operation']}_{record['id']}.json"
    output = save_version(output, pack(record).encode("utf-8"))
    return {"path": str(output)}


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
    ("POST", "/api/desktop/project/observe"): project_observe,
    ("POST", "/api/desktop/project/check"): project_check,
    ("POST", "/api/desktop/project/import"): project_add,
    ("POST", "/api/desktop/project/open"): project_open,
    ("GET", "/api/desktop/project/result"): project_log,
    ("POST", "/api/desktop/project/analyze"): project_analyze,
    ("GET", "/api/desktop/project/publication"): project_publication,
    ("GET", "/api/desktop/project/report"): project_report,
    ("GET", "/api/desktop/project/csv"): project_csv,
    ("GET", "/api/desktop/project/json"): project_json,
    ("POST", "/api/desktop/legacy"): legacy,
    ("GET", "/api/desktop/data"): data_root,
    ("POST", "/api/desktop/data"): set_data_root,
}
