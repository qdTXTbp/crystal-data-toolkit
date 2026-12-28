"""Additive desktop routes for saved projects and local compatibility tools."""

from pathlib import Path
import hashlib
import os
import sys
import tempfile
from threading import Lock

from core.output import save_version
from core import settings, curve_import
from workbench import analysis, outputs, updates, first_run
from workbench.app import LABELS, csv_result, result_report, verify_calibration
from workbench.store import Projects, pack
from .core import STATE, reload_session, list_files, save_session
from .routes_files import post_add
from .export_destination import delivery, export_target, selected_file

ROOT = Path(settings.app_dir())
PROJECT_LOCK = Lock()
MAX_ASSET = 32 * 1024 * 1024
SUFFIXES = {".csv", ".txt", ".dat", ".asc", ".xy", ".tsv", ".dpt", ".jws", ".jrs", ".jdx", ".dx",
            ".spc", ".cif", ".cif2", ".xlsx", ".xlsm", ".ins", ".res", ".vasp", ".pdb",
            ".cube", ".xsf", ".sdf", ".mol"} | analysis.gsas_std.SUFFIXES


def project_path():
    path = os.environ.get("CRYSTAL_PROJECT_DB")
    if path:
        return Path(path)
    if (not getattr(sys, "frozen", False) and not os.environ.get("CRYSTAL_DATA_ROOT")
            and not settings.configured_data_dir()):
        return ROOT / "data" / "projects.sqlite3"
    return Path(settings.data_root()) / "项目" / "projects.sqlite3"


def store():
    return Projects(project_path())


def project_protection(body):
    from workbench.protection import handle
    root=Path(settings.data_root())
    if body.get("action") == "export" and selected_file():
        with export_target(root / "项目包", "科研项目.crystalproject") as (temp, final):
            result = handle(project_path(), root, body, target=temp)
        return {**result, "path": str(final)}
    result=handle(project_path(),root,body)
    if body.get("action")=="catalog":
        example=first_run.example_path(root)
        if example.is_file() and not example.is_symlink() and example.resolve().is_relative_to(root.resolve()):
            result["example"]=str(example)
    return result


def projects(_):
    return {"projects": store().list()}


def project_get(q):
    from workbench.tutorial import progress
    db = store()
    item = db.overview(q.get("id", [""])[0])
    for asset in item["assets"]:
        if asset["suffix"] == ".jws" and asset["kind"] in analysis.AXIS:
            asset["review_jws"] = analysis.jws_metadata.needs_review(asset["metadata"])
    from workbench.documents import read
    item["documents"] = read(db,item)
    from workbench.sheet_revisions import pending
    item["sheetRecalculations"] = pending(item)
    guide = progress(db,item["id"])
    if guide:
        item["tutorial"] = guide
    return item


def fit_catalog(body):
    from workbench.joint_fit import catalog
    return catalog(store(),body["project"],body["asset"])


def vendor_comparison(body):
    from workbench.vendor_comparison import handle
    return handle(store(), body)


def instrument_profiles(body):
    if body.get("action") == "capabilities":
        from workbench.instrument_capabilities import handle
        return handle(store(), body)
    from workbench.instrument_profiles import handle
    return handle(body)


def instrument_inbox(body):
    from workbench.instrument_inbox import handle
    return handle(store(), body)


def instrument_method(body):
    from workbench.instrument_methods import handle
    return handle(store(), body)


def instrument_linear(body):
    from workbench.method_reconstruction import recipe
    return recipe(store(), body)


def instrument_history(body):
    from workbench.instrument_methods import history
    return history(store(), body)


def instrument_export(body):
    from workbench.instrument_methods import export
    return export(store(), body)


def pls_reconstruct(body):
    from workbench import pls_transfer
    db = store()
    anchor = db.asset(body["project"], body["asset"])
    return pls_transfer.prepare(db, anchor, body.get("transfer"))


def pls_preview(body):
    from workbench import pls
    db = store()
    anchor = db.asset(body["project"], body["asset"])
    params, data, inputs = pls.calculate(db, anchor, body.get("options"))
    return dict(data, review_sha256=pls.review_digest(anchor, params, data, inputs))


def calibration_drift(body):
    from workbench import calibration_drift as drift
    db = store()
    project, result = body["project"], body["result"]
    report = drift.history(db, project, result)
    if body.get("export") is True:
        return drift.export(db, project, result, report, Path(settings.data_root()) / "分析结果",
                            body.get("history_sha256"))
    return report


def quantitation_preview(body):
    from workbench import quantitation
    db = store()
    anchor = db.asset(body["project"], body["asset"])
    params, data, inputs = quantitation.calculate(db, anchor, body.get("options"))
    return dict(data, review_sha256=quantitation.review_digest(anchor, params, data, inputs))


def spectrum_workspace(body):
    from workbench.spectrum_workspace import request
    # Admit under the same lock used by data-root changes. Computation and
    # cancellation run outside it, with a fixed store and output root.
    with PROJECT_LOCK:
        task = request(store(), Path(settings.data_root()), body)
    return task()


def spectrum_preview(body):
    import base64
    from workbench import preprocessing,publication
    asset=store().asset(body["project"],body["asset"])
    params,data=preprocessing.calculate(asset,body.get("options",{}))
    image=publication.render(data,[],[],publication.style({"width":180}),preview=True)["figure.png"]
    hits=data["preprocessing"]["spikes"]
    return dict(options=params,summary=data["summary"],warnings=data["warnings"],
                candidates=hits[:100],count=len(hits),image=base64.b64encode(image).decode("ascii"))


def paper_sources(body):
    from workbench.paper_sources import catalog
    return catalog(store(),body)


def paper_preview(body):
    from workbench.paper_tables import compose
    from workbench.store import input_record
    db=store()
    project=body["project"]
    asset=db.asset(project,body["asset"])
    return compose(db,project,asset,body,[input_record(asset)],preview=True)


def desktop_tables(body):
    from workbench.tables import handle
    return handle(store(),body)


def desktop_documents(body):
    from workbench.documents import layout
    db = store()
    return layout(db,db.overview(body["project"]),body.get("state"))


def project_create(body):
    return store().create(body.get("name"))


def project_log(q):
    db = store()
    if "compare" in q:
        from workbench.result_diff import compare
        return compare(db,q.get("id",[""])[0],q.get("result",[""])[0],q["compare"][0])
    record = db.result(q.get("id", [""])[0], q.get("result", [""])[0])
    from workbench.instrument_methods import view
    from workbench.beam_records import view as beam_view
    from workbench.spectrum_output import desktop_view
    return {**desktop_view(beam_view(view(record))), "label": LABELS.get(record["operation"], record["operation"])}


def _read_asset(path):
    with path.open("rb") as file:
        content = file.read(MAX_ASSET + 1)
    if not content or len(content) > MAX_ASSET:
        raise ValueError("单个文件需非空且不超过 32 MiB。")
    return content


def _validate_axis(kind, curve):
    analysis.validate_axis(kind,curve.header[curve.x],curve.x+1)


def reference_desk(body):
    from workbench.reference_desk523 import handle
    return handle(store(), body)


def learning_center(body):
    if body.get("action")=="export":
        from workbench.learning_docs import html
        with export_target(Path(settings.data_root())/"学习资料", "使用说明书与实操课程.html") as (temp, final):
            temp.write_bytes(html())
        return dict(path=str(final))
    from workbench.learning import handle
    return handle(store(),body,Path(settings.data_root()) / "分析结果" if body.get("lesson") in ("report","protect") else None)


def project_tutorial(body):
    from workbench.tutorial import handle
    return handle(store(),body)


def project_presets(body):
    import json
    from uuid import uuid4
    domain=body["domain"]
    if domain not in ("instrument","publication","panels","xrd"):
        raise ValueError("未知预设类型。")
    folder=Path(settings.data_root())/"个人预设"/domain
    folder.mkdir(parents=True,exist_ok=True)
    if body.get("title"):
        title=str(body["title"]).strip()[:80]
        value=body["value"]
        if domain=="xrd":
            from workbench.xrd_phases import instrument
            value=instrument(value)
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


def inspect_document(body):
    from workbench import intake
    path = Path(body.get("path") or "")
    if body.get("mode") == "identify" or (body.get("mode") == "text" and path.suffix.lower() in curve_import.TEXT):
        from workbench import import_advisor
        if not import_advisor.allowed(path.suffix.lower()):
            raise ValueError("暂不支持此扩展名。请导出带列名和单位的表格。")
        return import_advisor.inspect_file(path, _read_asset(path))
    if path.suffix.lower() not in curve_import.TEXT:
        raise ValueError("请选择本地分隔文本。")
    return intake.inspect(path, _read_asset(path), body.get("mode"))


def project_check(body):
    """Read-only preflight. Return editable column choices even for invalid curves."""
    from workbench import large_spectrum
    path = Path(body["path"])
    kind = body["kind"]
    if kind not in analysis.AXIS or path.suffix.lower() not in curve_import.TEXT:
        raise ValueError("请选择文本曲线文件。")
    content = _read_asset(path)
    if body.get("background") is True and large_spectrum.candidate(content):
        from workbench import spectrum_jobs
        with PROJECT_LOCK:
            return spectrum_jobs.check(store(), settings.data_root(), body, path.name, content)
    return large_spectrum.check_text(path.name, kind, content, body.get("mapping"))


def series_trend(body):
    from workbench.series_trend import handle
    return handle(store(), body)


def beam_correction(body):
    from workbench.beam_records import handle
    return handle(store(), body)


def spectrum_window(body):
    if body.get("action") in ("job_status", "job_cancel"):
        from workbench import spectrum_jobs
        with PROJECT_LOCK:
            return spectrum_jobs.status(project_path(), settings.data_root(), body)
    if body.get("background") is True:
        from workbench import spectrum_jobs
        with PROJECT_LOCK:
            root = settings.data_root()
            if body.get("action") == "export" and (send := delivery(root)):
                return spectrum_jobs.window(store(), root, body, deliver=send)
            return spectrum_jobs.window(store(), root, body)
    from workbench.large_spectrum import handle
    return handle(store(), settings.data_root(), body)


def project_issues(body):
    from workbench.import_issues import export
    check = project_check(body)
    if check["sha256"] != body.get("sha256"):
        raise ValueError("文件已变化，请重新预览后导出。")
    with export_target(Path(settings.data_root())/"导入检查", "导入质检.csv") as (temp, final):
        result = export(check, temp.parent)
        Path(result["path"]).rename(temp)
    return {**result, "path": str(final)}


def workspace_file(raw):
    from .core import cif_path
    if not isinstance(raw, str) or not raw or (raw not in STATE["files"] and raw != cif_path()):
        raise ValueError("该文件已不在工作区，请重新打开。")
    return Path(raw)


def project_identity(body):
    path = workspace_file(body.get("path"))
    suffix = path.suffix.lower()
    if not analysis.opus.is_opus(suffix) and suffix not in (
            analysis.TEXT | analysis.SPECTRUM | analysis.STRUCTURE | analysis.gsas_std.SUFFIXES):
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


def project_spc(body):
    path = Path(body.get("path") or "")
    if path.suffix.lower() != ".spc":
        raise ValueError("请选择 SPC 光谱文件。")
    raw = _read_asset(path)
    analysis.spc.check_kind(raw, body.get("kind"))
    return dict(name=path.name, **analysis.spc.Reader(raw).preview())


def project_spc_export(body):
    from workbench.spc_export import export_series
    folder = Path(settings.data_root()) / "分析结果"
    return export_series(store(), body["project"], body["asset"], folder)


def project_opus_history(body):
    from workbench.store import input_record
    asset = store().asset(body["project"], body["asset"])
    if not analysis.opus.is_opus(asset["suffix"]) or not input_record(asset).get("opus"):
        raise ValueError("请选择归档的 OPUS 原件。")
    return dict(sha256=asset["sha256"], history=analysis.opus.file_history(asset["content"]))


def project_opus_export(body):
    from workbench.spc_export import export_opus
    folder = Path(settings.data_root()) / "分析结果"
    return export_opus(store(), body["project"], body["asset"], folder)


def project_jws_reread(body):
    from workbench.jws_exchange import reread
    return reread(store(), body)


def project_jws_export(body):
    from workbench import jws_exchange
    folder = Path(settings.data_root()) / "分析结果"
    return jws_exchange.export(store(), body["project"], body["asset"], folder)


def project_text_export(body):
    from workbench import text_exchange
    folder = Path(settings.data_root()) / "分析结果"
    return text_exchange.export(store(), body["project"], body["asset"], folder)


def project_jcamp_export(body):
    folder = Path(settings.data_root()) / "分析结果"
    return analysis.jcamp.export_block(store(), body["project"], body["asset"], folder)


def project_xlsx(body):
    from workbench import excel_tables
    path = Path(body.get("path") or "")
    if path.suffix.lower() != ".xlsx":
        raise ValueError("请选择 .xlsx 工作簿。")
    return dict(name=path.name, **excel_tables.preview(_read_asset(path)))


def project_jcamp(body):
    path = Path(body.get("path") or "")
    if path.suffix.lower() not in analysis.jcamp.SUFFIXES:
        raise ValueError("请选择 .jdx 或 .dx 光谱文件。")
    return dict(name=path.name, **analysis.jcamp.preview(_read_asset(path), body.get("kind")))


def project_opus(body):
    path = Path(body.get("path") or "")
    if not analysis.opus.is_opus(path.suffix):
        raise ValueError("请选择 OPUS 文件（.opus 或 1–6 位数字扩展名）。")
    return dict(name=path.name, **analysis.opus.preview(_read_asset(path), body.get("kind")))


def project_add(body, *, _job=None, _store=None):
    db = _store or store()
    project = body.get("project")
    db.overview(project)
    entries = body.get("paths", [])
    if not isinstance(entries, list) or not 1 <= len(entries) <= 500:
        raise ValueError("请为样品选择 1–500 个文件。")
    reviewed = body.get("reviewed_files", {})
    if not isinstance(reviewed, dict) or any(k not in entries for k in reviewed):
        raise ValueError("预览与确认的文件集合不一致。")
    layouts = body.get("table_selections")
    if layouts is not None and (body.get("kind") != "table" or not isinstance(layouts, dict)
                               or set(layouts) != {s for s in entries if Path(s).suffix.lower() in curve_import.TEXT}):
        raise ValueError("请逐文件确认表格列与表头。")
    if "workspace_sha256" in body:
        if len(entries) != 1:
            raise ValueError("一次只能归档一个工作区文件。")
        workspace_file(entries[0])
    if _job is None and body.get("background") is True and body.get("kind") in analysis.AXIS:
        from workbench import spectrum_jobs
        for value in entries:
            path = Path(value)
            try:
                large_text = path.suffix.lower() in curve_import.TEXT and path.stat().st_size >= 4 * analysis.MAX_POINTS - 1
            except OSError:
                continue  # The normal importer records inaccessible files by name.
            if large_text:
                with PROJECT_LOCK:
                    if project_path().resolve() != db.path.resolve():
                        raise ValueError("数据目录已经切换，请重新选择样品。")
                    return spectrum_jobs.import_files(db, settings.data_root(), body,
                        lambda task: project_add(body, _job=task, _store=db))
    added, errors = [], []
    for index, raw in enumerate(entries, 1):
        path = Path(raw)
        try:
            if _job:
                _job.next_file(index, len(entries))
            content = _read_asset(path)
            if raw in reviewed and hashlib.sha256(content).hexdigest() != reviewed[raw]:
                raise ValueError("拖入文件已发生变化，请重新检查。")
            if "workspace_sha256" in body and hashlib.sha256(content).hexdigest() != body["workspace_sha256"]:
                raise ValueError("工作区文件已变更，请退出后重新核对归档来源。")
            mapping = body.get("mapping")
            if raw == body.get("checked_path") and hashlib.sha256(content).hexdigest() != body.get("sha256"):
                raise ValueError("预览后文件已变更，请重新检查。")
            if body.get("kind") == "table" and path.suffix.lower() == ".xlsx":
                from workbench import excel_tables
                choices = body.get("xlsx_selections")
                choice = choices.get(raw) if isinstance(choices, dict) else None
                for title in excel_tables.selections(content, choice):
                    try:
                        added.append(db.import_file(project, path.name, "table", content,
                                                    {"xlsx_sheet": title}, body.get("conditions")))
                    except (ValueError, LookupError) as exc:
                        errors.append(f"{path.name} · {title}：{exc}")
                continue
            if body.get("kind") in analysis.AXIS and path.suffix.lower() in curve_import.TEXT:
                from workbench.large_spectrum import read, candidate
                if _job and candidate(content):
                    from workbench.spectrum_jobs import import_text
                    added.append(import_text(_job, db, body, path, content))
                    continue
                if read(content, body["kind"], mapping) is None:
                    curve = analysis.parse_curve(content, mapping)
                    _validate_axis(body["kind"], curve)
            elif body.get("kind") == "table" and layouts is not None and raw in layouts:
                from workbench import intake
                mapping = intake.mapping(content, layouts[raw])
            elif path.suffix.lower() == ".spc":
                choices = body.get("spc_selections")
                choice = choices.get(raw) if isinstance(choices, dict) else None
                mapping = analysis.spc.selection(content, choice)
            elif path.suffix.lower() in analysis.jcamp.SUFFIXES:
                choices = body.get("jcamp_selections")
                if choices is not None and (not isinstance(choices, dict) or raw not in choices):
                    raise ValueError("请重新预览并选择当前 JCAMP-DX 文件。")
                mapping = analysis.jcamp.mapping_for(content, choices[raw] if choices is not None else None)
            elif analysis.opus.is_opus(path.suffix):
                choices = body.get("opus_selections")
                choice = choices.get(raw) if isinstance(choices, dict) else None
                if not isinstance(choice, dict) or not isinstance(choice.get("block"), str):
                    raise ValueError("请先预览并选择 OPUS 谱块。")
                if hashlib.sha256(content).hexdigest() != choice.get("sha256"):
                    raise ValueError("OPUS 预览后原件已更改，请重新选择谱块。")
                mapping = analysis.opus.mapping_for(choice)
            else:
                mapping = None
            if _job:
                _job.committing()
            added.append(db.import_file(project, path.name, body.get("kind"), content, mapping, body.get("conditions")))
        except (OSError, ValueError, LookupError) as exc:
            if _job and _job.stopped:
                return dict(added=added, errors=errors, cancelled=True)
            if _job and _job.timed_out:
                errors.append(f"{path.name}：{exc}")
                errors.extend(f"{Path(rest).name}：前一任务超时，未导入。" for rest in entries[index:])
                break
            errors.append(f"{path.name}：{exc}")
        except Exception as exc:
            if _job and _job.stopped:
                return dict(added=added, errors=errors, cancelled=True)
            errors.append(f"{path.name}：{type(exc).__name__}: {exc}")
    if _job and not _job.finish_batch():
        return dict(added=added, errors=errors, cancelled=True)
    result = {"added": added, "errors": errors}
    if errors:
        try:
            folder = (_job.root if _job else Path(settings.data_root())) / "导入检查"
            folder.mkdir(parents=True, exist_ok=True)
            result["issues"] = str(save_version(folder / "导入问题.txt", "\n".join(errors).encode("utf-8-sig")))
        except (OSError, ValueError):
            errors.append("问题清单未能写入磁盘。已归档的原件保留，请根据以上记录核对。")
    return result


def _materialize(db, project, item):
    asset = db.asset(project, item["id"])
    suffix = asset["suffix"]
    if suffix not in SUFFIXES and not analysis.opus.is_opus(suffix):
        suffix = ".bin"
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
    if body["action"] in ("backup", "diagnostics") and selected_file():
        backup = body["action"] == "backup"
        action = archive.backup if backup else archive.diagnostics
        with export_target(root, "样品库.crystalbackup" if backup else "诊断.json") as (temp, final):
            result = action(store(), root, target=temp)
        return {**result, "path": str(final)}
    if body["action"]=="backup":
        return archive.backup(store(),root)
    if body["action"]=="diagnostics":
        return archive.diagnostics(store(),root)
    raise ValueError("未知归档操作。")


def cif_search(body):
    from workbench.cif_index import handle
    return handle(store(),body)


def crystal_view_preview(body):
    from workbench.crystal_views import compare
    from workbench.store import input_record
    db = store()
    asset = db.asset(body.get("project"),body.get("asset"))
    options = body.get("options",{})
    if not isinstance(options,dict) or asset["kind"]!="structure":
        raise ValueError("请选择 CIF 结构并检查视角参数。")
    params, data = compare(db,asset,options,[input_record(asset)],input_record,
                           single="items" not in options)
    return dict(params=params, data=data)


def crystal_workspace(body):
    from workbench.crystal_workspace import handle
    # Pin the library at admission without serialising geometry and camera work.
    with PROJECT_LOCK:
        db = store()
    return handle(db, body)


def section_preview(body):
    from workbench.crystal_section import calculate
    from workbench.store import input_record
    asset=store().asset(body.get("project"),body.get("asset"))
    input_record(asset)
    if asset["kind"]!="structure":
        raise ValueError("请选择 CIF 结构。")
    params,data=calculate(asset,body.get("options") or {})
    return dict(summary=data["summary"],atoms=[
        [r[k] for k in ("序号","标签","元素","平移","占位","投影 X (Å)","投影 Y (Å)","法向深度 (Å)")]
        for r in data["rows"]],axes=data["section"]["axes"])


def workflow_groups(body):
    from workbench.workflow_groups import handle
    root = Path(settings.data_root())
    if body.get("action") == "export_start" and (send := delivery(root)):
        return handle(store(),body,root / "分析结果",deliver=send)
    return handle(store(),body,root / "分析结果")


def extensions(body):
    from workbench.extensions import handle
    return handle(store(),body,Path(settings.data_root()) / "分析结果")


def assistant(body):
    from workbench.assistant import handle
    return handle(store(), body)


def report_template(body):
    from workbench.report_exchange import handle
    return handle(body)


def workflows(body):
    from workbench.workflows import handle
    return handle(store(), body)


def gem_reference(body):
    from workbench.gem_library import handle
    return handle(store(), body)


def gem_report_preview(body):
    import base64
    from workbench import gem_report, publication
    db = store()
    asset = db.asset(body["project"], body["asset"])
    previous = db.result(body["project"], body["parent"]) if body.get("parent") else None
    if previous and (previous["operation"] != "gem_report" or previous["asset"] != asset["id"]):
        raise ValueError("请核对联合对照的父结果。")
    params, data, _ = gem_report.calculate(db, asset, body.get("options"), previous)
    image = publication.render(data, [], [], publication.style({"width":128}), preview=True)["figure.png"]
    del data["gem_report"]
    return dict(params=params, data=data, plot=base64.b64encode(image).decode("ascii"))


def colorimetry_preview(body):
    import base64
    from workbench import colorimetry, publication
    db=store()
    asset=db.asset(body["project"],body["asset"])
    params,data=colorimetry.calculate(asset,body.get("options"),db=db)
    image=publication.render(data,[],[],publication.style({"width":128}),preview=True)["figure.png"]
    del data["colorimetry"]
    return dict(params=params,data=data,plot=base64.b64encode(image).decode("ascii"))


def absorption_bands(body):
    import base64
    from workbench import absorption_bands as bands, publication
    db=store()
    asset=db.asset(body["project"],body["asset"])
    parent=db.result(body["project"],body["parent"])
    params,data=bands.calculate(db,asset,parent,body.get("options"))
    image=publication.render(data,[],[],publication.style({"width":150}),preview=True)["figure.png"]
    data["windows"]=data.pop("absorption_bands")["windows"]
    return dict(params=params,data=data,plot=base64.b64encode(image).decode("ascii"))


def microscopy(body):
    from workbench import microscopy as micro
    if body.get("action") == "inspect":
        return micro.inspect_photo(body["photo"])
    db=store()
    asset=db.asset(body["project"],body["asset"])
    if body.get("action") == "document":
        return micro.document(asset, body.get("asset_sha256"))
    if body.get("action")=="image":
        return dict(micro.photo(asset,full=True), asset_sha256=asset["sha256"])
    if body.get("action")!="preview":
        raise ValueError("请选择加载显微图或预览测量。")
    params,data=micro.calculate(asset,body.get("options"))
    del data["microscopy"]
    return dict(params=params,data=data)


def gsas_exchange(body):
    from workbench import gsas_exchange as adapter, publication
    from workbench.store import input_record
    import base64
    db=store()
    asset=db.asset(body["project"],body["asset"])
    options=body.get("options")
    if body.get("action")=="export":
        payload,n=adapter.export_xye(asset,options)
        folder=Path(settings.data_root())/"分析结果"
        folder.mkdir(parents=True,exist_ok=True)
        path,key=outputs.save_registered(db,asset["project"],"gsas_xye",
                                         folder/f"GSAS_{asset['sha256'][:16]}.xye",[],payload)
        return dict(path=str(path),points=n,output=key,sha256=hashlib.sha256(payload).hexdigest())
    if body.get("action")!="preview":
        raise ValueError("请选择导出或预览。")
    params,data=adapter.calculate(db,asset,options,[input_record(asset)])
    image=publication.render(data,[],[],publication.style({"width":145}),preview=True)["figure.png"]
    return dict(params=params,summary=data["summary"],warnings=data["warnings"],
                gsas_phases=data.get("gsas_phases", []), gsas_sites=data.get("gsas_sites", [])[:100],
                gsas_site_count=len(data.get("gsas_sites", [])),
                plot=base64.b64encode(image).decode("ascii"))


def line_width_preview(body):
    from workbench import line_width, publication
    from workbench.store import input_record
    import base64
    db=store()
    if body.get("action")=="standards":
        return line_width.standards(db)
    operation=body.get("operation")
    asset=db.asset(body["project"],body["asset"])
    parent=db.result(body["project"],body["parent"]) if body.get("parent") else None
    if parent and (parent["asset"]!=asset["id"] or
                   not (parent["operation"]==operation or operation=="crystallite" and parent["operation"]=="fit")):
        raise ValueError("父版本与当前分析不一致。")
    params,data=line_width.calculate(db,asset,parent,body.get("options"),[input_record(asset)],operation)
    image=publication.render(data,[],[],publication.style({"width":145}),preview=True)["figure.png"]
    return dict(params=params,data=data,plot=base64.b64encode(image).decode("ascii"))


def refinement_preview(body):
    from workbench.cell_refinement import calculate
    from workbench.store import input_record
    db=store()
    asset=db.asset(body["project"],body["asset"])
    parent=db.result(body["project"],body["parent"]) if body.get("parent") else None
    if parent and (parent["asset"]!=asset["id"] or parent["operation"] not in ("multiphase","cell_refine")):
        raise ValueError("父版本与当前反射数据不一致。")
    params,data=calculate(db,asset,parent,body.get("options"),[input_record(asset)])
    return dict(params=params,data=data)


def lattice_preview(body):
    from workbench.lattice import calculate
    from workbench.store import input_record
    asset=None
    if "asset" in body:
        asset=store().asset(body.get("project"),body["asset"])
        input_record(asset)
        if asset["kind"]!="structure":
            raise ValueError("请选择 CIF 结构。")
    params,data=calculate(body,asset)
    return dict(params=params,data=data)


def spectral_library(body):
    from workbench.peak_library import handle
    return handle(store(), body)


def project_reference(body):
    from workbench.reference import evidence
    return evidence(store(), body)


def project_batch(body):
    from workbench.batches import handle, export_completed
    if body["action"] == "export":
        return export_completed(store(), body["project"], body["job"],
                                Path(settings.data_root()) / "分析结果", body.get("window"))
    return handle(store(),body)


def project_catalog(q):
    from workbench.comparison import catalog
    return catalog(store())


def project_observe(body):
    from workbench.gemology import related_sources, snapshot
    from uuid import uuid4
    db = store()
    project = body["project"]
    db.overview(project)
    related = related_sources(db, project, body.get("related", []))
    content = snapshot(body["fields"], body.get("photo"), related=related)
    if "photo_sha256" in body:
        import json
        if not body["photo_sha256"] or body["photo_sha256"] != json.loads(content).get("photo_sha256"):
            raise ValueError("照片在预览后已变更，请重新选择并查看。")
    item = db.import_file(project, f"观察-{uuid4().hex[:12]}.json", "gem",content)
    return db.calculate(project,item["id"],"gem",{})


def project_open(body):
    db = store()
    project = db.overview(body.get("project"))
    project["assets"] = [a for a in project["assets"] if a["kind"] not in ("gem", "gsas_cif")
                         and not (a["kind"] == "table" and a["suffix"] == ".xlsx")]
    if not project["assets"]:
        raise ValueError("请在样品内查看宝石观察、精修交换 CIF 或 XLSX 工作表。")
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
    from workbench.store import input_record
    db = store()
    asset = db.asset(body["project"], body["asset"])
    source_record = input_record(asset)
    if asset["kind"] not in analysis.AXIS:
        raise ValueError("分峰拟合需要光谱或衍射数据。")
    if body.get("processedResult"):
        from workbench import preprocessing
        source=db.result(body["project"],body["processedResult"])
        if source["asset"]!=asset["id"] or source["operation"]!="preprocess":
            raise ValueError("预处理结果与当前样品不符。")
        evidence = source["params"].get("provenance", {})
        if (evidence.get("inputs") != [source_record] or
                hashlib.sha256(pack(source["data"]).encode()).hexdigest() != evidence.get("output_sha256")):
            raise ValueError("预处理结果或原件校验失败。")
        xs,ys,name,channel=preprocessing.spectrum(source["data"],source["params"])
    elif body.get("preparation") is not None:
        from workbench import preprocessing
        params,data=preprocessing.calculate(asset,body["preparation"])
        xs,ys,name,channel=preprocessing.spectrum(data,params)
    else:
        xs, ys, name, channel = analysis.selected_series(asset, body)
    if "peakWindow" in body:
        window = body["peakWindow"]
        if (not isinstance(window, list) or len(window) != 2 or
                any(type(value) not in (int, float) for value in window)):
            raise ValueError("请指定初始峰编辑区间。")
        if type(body.get("channel", channel)) is not int or body.get("channel", channel) != channel:
            raise ValueError("预处理后请沿用原通道。")
        lo, hi, a, b = analysis.fit_window(xs, dict(lo=window[0], hi=window[1]))
        return dict(axis=analysis.AXIS[asset["kind"]], channel=channel, peakWindow=[lo, hi],
                    series=[dict(label=name, x=xs[a:b], y=ys[a:b])])
    # Only the plot may be reduced. Interval validation uses every measured X.
    return {"axis": analysis.AXIS[asset["kind"]], "channel": channel,
            "samples": xs, "series": [analysis.display_series(xs, ys, name)]}


def _component_manager():
    from workbench.components523 import ComponentManager
    # Machine trust never follows a portable library, project or restored archive.
    base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    root = base / "CrystalDataToolkit" / "Components"
    return ComponentManager(root, allow_lab=os.environ.get("CRYSTAL_VERIFY_GSAS_LAB") == "1")


def professional_components(body):
    from workbench.research_jobs import component
    return component(_component_manager(), body)


def refine_gsas(body):
    from workbench.research_jobs import start
    return start(store(), _component_manager(), body)


def local_research_jobs(body):
    from workbench.research_jobs import handle
    return handle(store(), _component_manager(), body)


def research_preview(body):
    from workbench import research_runs
    from workbench.research import route
    if body.get("action") in ("reserve", "cancel"):
        # Do not initialize SQLite or wait on a writer in the cancellation request.
        return research_runs.control(project_path(), body)
    db = store()
    if "run_id" in body and body.get("action") != "preview":
        raise ValueError("当前步骤无法使用体数据任务编号。")
    with research_runs.active(db, body, "preview"):
        return route(db, body)


def project_analyze(body):
    from workbench import research
    options = body.get("options", {})
    if options is None:
        options = {}
    if not isinstance(options, dict):
        raise ValueError("无效的分析参数。")
    op = body.get("operation")
    if not isinstance(op, str):
        raise ValueError("请选择分析方法。")
    db = store()
    parent = body.get("parent")
    if op in research.METHODS:
        token = body.get("review_sha256")
        if not isinstance(token, str) or len(token) != 64:
            raise ValueError("请先预览并复核科研结果，再保存。")
        from workbench.spectrum_output import desktop_view
        from workbench import research_runs
        with research_runs.active(db, body, "archive"):
            return desktop_view(db.calculate(body["project"], body["asset"], op, options, parent,
                                             review_sha256=token))
    if parent:
        previous = db.result(body["project"], parent)
        if ((not options or (op not in ("section","lattice","peak_match","multiphase","cell_refine","width_standard","crystallite","gsas_profile","microscopy","absorption_bands","colorimetry","gem_report","quantitation","pls"))) and
                not (previous["operation"]=="preprocess" and body.get("operation") in ("peaks","fit"))):
            options = {**previous["params"], **options}
        options.pop("provenance", None)
    if op in ("pls", "quantitation"):
        return db.calculate(body["project"], body["asset"], body["operation"], options, parent,
                            review_sha256=body.get("review_sha256"))
    from workbench.spectrum_output import desktop_view
    return desktop_view(db.calculate(body.get("project"), body.get("asset"), body.get("operation"), options, parent))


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
    if asset["kind"] == "gsas_cif":
        rows = enumerate(analysis.preview(asset, {})["rows"], 1)
        source = "GSAS-II 精修交换 CIF 数据块索引，物相和位点在 XRD 精修谱复核中查看。"
    elif asset["kind"] == "table" and asset["suffix"] == ".xlsx":
        rows = enumerate(analysis.table_rows(asset), 1)
        source = f"XLSX · {asset['mapping']['xlsx_sheet']} · 底层值，保留工作表行号与空格。"
    elif "sheet" in json.loads(asset["metadata"]):
        import csv, io
        rows = enumerate(csv.reader(io.StringIO(asset["content"].decode("utf-8-sig"),newline="")),1)
        source = "派生数据表，原件保持不变。"
    elif asset["suffix"] in curve_import.TEXT:
        info = json.loads(asset["metadata"]).get("instrument_text")
        rows = curve_import.records(asset["content"], detect_instrument=bool(info))
        source = "按原始行号显示，未应用掩蔽或插值。"
        if info:
            next(rows, None)  # XYDATA is the source marker, not a measured point.
            source = "仅显示 XYDATA 原始数据行，测量条件见样品详情。"+source
        origin=json.loads(asset["metadata"]).get("derivation")
        if origin and origin.get("method")=="spectrum_window":
            channels = "、".join(str(k+1) for k in [origin["channel"], *origin.get("compare", [])])
            source=(f"原谱派生区间 {origin['lo']}–{origin['hi']} · 第 {channels} 通道 · "
                    f"全部实测点按横轴升序排列 · 来源结果 {origin['result']}。")
        elif origin and origin.get("method") == "series_trend":
            source = (f"逐帧派生表 · {origin['metric']} · 结果版本 {origin['version']} · "
                      f"来源结果 {origin['result']}。")
        elif origin and origin.get("method") == "beam_correction":
            source = (f"样品与参考校正派生谱 · {origin['unit']} · {origin['lo']}–{origin['hi']} · "
                      f"来源结果 {origin['result']} · 原始输入及逐点记录请查看来源结果。")
        elif origin:
            source=f"扩展派生曲线 · {origin['plugin']} · 来源结果 {origin['result']}。"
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
        from .export_destination import external_status
        root = Path(settings.data_root())
        info = outputs.inspect(db, project, body["output"], root / "分析结果", body.get("result"))
        info["external_status"] = external_status(root, body["output"])
        return info
    raise ValueError("未知导出记录操作。")


def figure_proof(body):
    from .figure_delivery import handle
    return handle(store(), settings.data_root(), body)


def desktop_figures(body):
    import base64
    from workbench.figures import build
    if body.get("action") not in ("preview", "export"):
        raise ValueError("请选择预览或导出。")
    db = store()
    project = body["project"]
    preview = body["action"] == "preview"
    ranges = {}
    payload = build(db, body, preview, ranges)
    if preview:
        return {"image":base64.b64encode(payload).decode("ascii"), "ranges":ranges}
    folder = Path(settings.data_root()) / "分析结果"
    folder.mkdir(parents=True, exist_ok=True)
    ids = dict.fromkeys(p["result"] for p in body["panels"])
    output, key = outputs.save_registered(db, project, "panels", folder / "多子图.zip",
                                          [(r,None) for r in ids], payload)
    return {"path":str(output), "bytes":len(payload), "output":key}


def _export_record(db, project, key):
    record = db.result(project, key)
    verify_calibration(db, record)
    return record


def project_publication(q):
    from workbench.publication import build
    project = q["id"][0]
    db = store()
    record = _export_record(db, project, q["result"][0])
    preview = q.get("preview", ["0"])[0] == "1"
    options = {k:values[0] for k,values in q.items() if k in ("width","font","line","dpi","decimals","footnote","family")}
    options.update({k:q[k][0] == "1" for k in ("legend","mono","reverse","tiff","eps","docx","transparent") if k in q})
    payload = build(record, db.overview(project)["name"], options, preview)
    if preview:
        return payload
    folder = Path(settings.data_root()) / "分析结果"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"图表_{record['operation']}_{record['id']}.zip"
    # Foreign results remain in sources.json and the table's provenance.
    # The local output history only opens results in this project.
    source_links = [(s["result"],None) for s in record["data"].get("paper_table",{}).get("sources",[])
                    if s.get("project", project) == project]
    output, key = outputs.save_registered(db, project, "publication", target,
                                          [(record["id"], None),*source_links], payload)
    return {"path": str(output), "bytes": len(payload), "result": record["id"], "output": key}


def project_report(q):
    project = q.get("id", [""])[0]
    folder = Path(settings.data_root()) / "分析结果"
    folder.mkdir(parents=True, exist_ok=True)
    db = store()
    overview = db.overview(project)
    payload = result_report(db, project, overview)
    target = folder / f"样品_{overview['id']}_分析报告.html"
    links = [(row["id"], None) for row in overview["results"]]
    report, key = outputs.save_registered(db, project, "report", target, links, payload)
    return {"path": str(report), "output": key}


def project_csv(q):
    db = store()
    record = _export_record(db, q.get("id", [""])[0], q.get("result", [""])[0])
    folder = Path(settings.data_root()) / "分析结果"
    folder.mkdir(parents=True, exist_ok=True)
    output = folder / f"样品_{record['operation']}_{record['id']}.csv"
    if record["operation"]=="gsas_profile":
        from workbench.gsas_exchange import profile_csv
        payload=profile_csv(record["data"]["gsas_profile"], record["data"].get("gsas_contributions"))
    else:
        payload = csv_result(record["data"])
    output, key = outputs.save_registered(db, record["project"], "csv", output,
                                          [(record["id"], None)], payload)
    return {"path": str(output), "output": key}


def project_json(q):
    db = store()
    record = _export_record(db, q.get("id", [""])[0], q.get("result", [""])[0])
    folder = Path(settings.data_root()) / "分析结果"
    folder.mkdir(parents=True, exist_ok=True)
    output = folder / f"样品_{record['operation']}_{record['id']}.json"
    from workbench.instrument_methods import view
    payload = pack(view(record)).encode("utf-8")
    output, key = outputs.save_registered(db, record["project"], "json", output,
                                          [(record["id"], None)], payload)
    return {"path": str(output), "output": key}


def legacy(_):
    # 保留旧客户端调用的地址，避免误报本地服务不可用。
    raise ValueError("旧版 Tk 界面已停用，请在新版工作台中打开样品与分析记录。")


def data_root(_):
    return settings.data_status()


def set_data_root(body):
    if os.environ.get("CRYSTAL_DATA_ROOT"):
        raise ValueError("本次运行的数据目录由启动环境指定，请修改启动环境后重开。")
    path = Path(str(body.get("path") or ""))
    if not path.is_absolute() or not path.is_dir():
        raise ValueError("请选择已存在的数据根目录。")
    from workbench import spectrum_jobs
    with PROJECT_LOCK:
        if spectrum_jobs.has_pending():
            raise ValueError("仍有谱图任务，请等待完成或取消任务后再切换数据目录。")
        if not settings.set_data_root(str(path), create=False):
            raise ValueError("无法写入此目录或保存工具设置，原目录未切换。")
        reload_session()
        return {"path": settings.data_root(), "available": True, "override": False, "can_change": True}


ROUTES = {
    ("POST", "/api/desktop/setup"): first_run.installer.handle,
    ("POST", "/api/desktop/updates"): updates.handle,
    ("GET", "/api/desktop/projects"): projects,
    ("GET", "/api/desktop/project"): project_get,
    ("POST", "/api/desktop/project/create"): project_create,
    ("POST", "/api/desktop/learning"): learning_center,
    ("POST", "/api/desktop/references"): reference_desk,
    ("POST", "/api/desktop/project/tutorial"): project_tutorial,
    ("POST", "/api/desktop/project/presets"): project_presets,
    ("POST", "/api/desktop/project/archive"): project_archive,
    ("POST", "/api/desktop/project/protection"): project_protection,
    ("POST", "/api/desktop/crystallography/index"): cif_search,
    ("POST", "/api/desktop/crystallography/view"): crystal_view_preview,
    ("POST", "/api/desktop/crystallography/workspace"): crystal_workspace,
    ("POST", "/api/desktop/crystallography/section"): section_preview,
    ("POST", "/api/desktop/crystallography/width"): line_width_preview,
    ("POST", "/api/desktop/extensions"): extensions,
    ("POST", "/api/desktop/assistant"): assistant,
    ("POST", "/api/desktop/workflows"): workflows,
    ("POST", "/api/desktop/workflows/report-template"): report_template,
    ("POST", "/api/desktop/workflows/groups"): workflow_groups,
    ("POST", "/api/desktop/gemology/references"): gem_reference,
    ("POST", "/api/desktop/gemology/report"): gem_report_preview,
    ("POST", "/api/desktop/gemology/colorimetry"): colorimetry_preview,
    ("POST", "/api/desktop/gemology/bands"): absorption_bands,
    ("POST", "/api/desktop/gemology/microscopy"): microscopy,
    ("POST", "/api/desktop/crystallography/gsas"): gsas_exchange,
    ("POST", "/api/desktop/components"): professional_components,
    ("POST", "/api/desktop/crystallography/gsas/run"): refine_gsas,
    ("POST", "/api/desktop/jobs"): local_research_jobs,
    ("POST", "/api/desktop/crystallography/refine"): refinement_preview,
    ("POST", "/api/desktop/crystallography/lattice"): lattice_preview,
    ("POST", "/api/desktop/spectroscopy/library"): spectral_library,
    ("POST", "/api/desktop/project/reference"): project_reference,
    ("POST", "/api/desktop/project/batch"): project_batch,
    ("GET", "/api/desktop/project/catalog"): project_catalog,
    ("POST", "/api/desktop/project/observe"): project_observe,
    ("POST", "/api/desktop/project/check"): project_check,
    ("POST", "/api/desktop/project/spc"): project_spc,
    ("POST", "/api/desktop/project/spc/export"): project_spc_export,
    ("POST", "/api/desktop/project/jws/reread"): project_jws_reread,
    ("POST", "/api/desktop/project/jws/export"): project_jws_export,
    ("POST", "/api/desktop/project/text/export"): project_text_export,
    ("POST", "/api/desktop/project/jcamp"): project_jcamp,
    ("POST", "/api/desktop/project/jcamp/export"): project_jcamp_export,
    ("POST", "/api/desktop/project/opus"): project_opus,
    ("POST", "/api/desktop/project/opus/history"): project_opus_history,
    ("POST", "/api/desktop/project/opus/export"): project_opus_export,
    ("POST", "/api/desktop/project/issues"): project_issues,
    ("POST", "/api/desktop/project/xlsx"): project_xlsx,
    ("POST", "/api/desktop/documents/inspect"): inspect_document,
    ("POST", "/api/desktop/project/import"): project_add,
    ("POST", "/api/desktop/project/open"): project_open,
    ("GET", "/api/desktop/project/result"): project_log,
    ("POST", "/api/desktop/project/fit-source"): project_fit_source,
    ("POST", "/api/desktop/project/analyze"): project_analyze,
    ("POST", "/api/desktop/research"): research_preview,
    ("POST", "/api/desktop/tables"): desktop_tables,
    ("POST", "/api/desktop/tables/paper"): paper_preview,
    ("POST", "/api/desktop/paper/sources"): paper_sources,
    ("POST", "/api/desktop/spectroscopy/trend"): series_trend,
    ("POST", "/api/desktop/spectroscopy/beam"): beam_correction,
    ("POST", "/api/desktop/spectroscopy/window"): spectrum_window,
    ("POST", "/api/desktop/spectroscopy/preview"): spectrum_preview,
    ("POST", "/api/desktop/spectroscopy/workspace"): spectrum_workspace,
    ("POST", "/api/desktop/spectroscopy/quantitation"): quantitation_preview,
    ("POST", "/api/desktop/instruments/compare"): vendor_comparison,
    ("POST", "/api/desktop/instruments/profiles"): instrument_profiles,
    ("POST", "/api/desktop/instruments/inbox"): instrument_inbox,
    ("POST", "/api/desktop/instruments/method"): instrument_method,
    ("POST", "/api/desktop/instruments/methods"): instrument_history,
    ("POST", "/api/desktop/instruments/linear"): instrument_linear,
    ("POST", "/api/desktop/instruments/method/export"): instrument_export,
    ("POST", "/api/desktop/spectroscopy/pls/reconstruct"): pls_reconstruct,
    ("POST", "/api/desktop/spectroscopy/pls"): pls_preview,
    ("POST", "/api/desktop/spectroscopy/drift"): calibration_drift,
    ("POST", "/api/desktop/spectroscopy/fits"): fit_catalog,
    ("POST", "/api/desktop/documents"): desktop_documents,
    ("POST", "/api/desktop/figures"): desktop_figures,
    ("POST", "/api/desktop/figures/proof"): figure_proof,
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
