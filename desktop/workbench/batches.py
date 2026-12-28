"""Versioned methods and recoverable, one-item-at-a-time project batches."""
import json
from uuid import uuid4
from . import analysis
from .store import name, now, pack

from .research import TEMPLATES

SUPPORTED=TEMPLATES | {"preprocess","peaks","fit","absorption","simulate","cell","sites"}


def init(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS method_templates(
      id TEXT PRIMARY KEY, title TEXT NOT NULL, version INTEGER NOT NULL,
      created TEXT NOT NULL, source TEXT REFERENCES results(id), spec TEXT NOT NULL,
      UNIQUE(title, version));
    CREATE TABLE IF NOT EXISTS analysis_jobs(
      id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id),
      template TEXT NOT NULL REFERENCES method_templates(id), created TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS analysis_items(
      job TEXT NOT NULL REFERENCES analysis_jobs(id), asset TEXT NOT NULL REFERENCES assets(id),
      status TEXT NOT NULL, error TEXT, result TEXT REFERENCES results(id), PRIMARY KEY(job,asset));
    """)


def text_signature(meta):
    info = meta.get("instrument_text")
    if not info:
        return None
    return dict(format=info["format"], data_type=" ".join(info["data_type"].split()).casefold(),
                axis=info["axis"], signals=info["signals"])


def jcamp_signature(meta):
    """Pin a reviewed LINK position and signal, excluding specimen titles and file hashes."""
    block = meta.get("jcamp")
    mapping = analysis.effective_mapping(meta) or {}
    if not block:
        if "jcamp_block" in mapping:
            raise ValueError("JCAMP-DX 缺少所选谱块的信息。")
        return None
    expected = {"jcamp_block": block["id"]} if block["count"] > 1 else {}
    if mapping != expected:
        raise ValueError("JCAMP-DX 选块与归档的谱块编号不一致。")
    return dict(id=block["id"], count=block["count"], **{
        key: " ".join((block.get(key) or "").split()).casefold()
        for key in ("data_type", "axis", "signal")})


def save(store,body):
    from .publication import template_style
    title=name(body["title"],"模板名称",80)
    result=store.result(body["project"],body["result"])
    if result["operation"] not in SUPPORTED:
        raise ValueError("请从单文件分析结果创建模板。")
    asset=store.asset(body["project"],result["asset"])
    meta=json.loads(asset["metadata"])
    params=result["params"]
    params.pop("provenance",None)
    method = None
    if params.get("workspace") or (params.get("preparation") or {}).get("workspace"):
        from .spectrum_workspace_methods import recipe, display_options
        method = recipe(store, dict(project=body["project"], result=result["id"]), batch=True)
        params = display_options(method)
    if params.get("reviewed_peaks"):
        raise ValueError("复核峰表只适用于当前原件。请使用寻峰后接拟合的工作流并逐样品复核。")
    if params.get("spike_review") or (params.get("preparation") or {}).get("spike_review"):
        raise ValueError("人工尖峰选择仅适用于原谱，无法复用为批量模板。请改用仅标记或自动修复后另存结果。")
    spec=dict(kind=asset["kind"],operation=result["operation"],options=params,
              axis=meta.get("axis"),channels=meta.get("channels"),
              unit=meta.get("conditions",{}).get("intensity_unit"),
              mapping=analysis.effective_mapping(meta),mapping_version=1,
              publication=template_style(body.get("publication", {})))
    if method:
        spec["workspace_method"] = method
    if "series" in meta.get("opus", {}):
        spec["opus_series"] = analysis.opus_series.signature(meta)
    if meta.get("spc"):
        spec["spc_series"] = analysis.spc.signature(meta)
    if meta.get("instrument_text"):
        spec["instrument_text"] = text_signature(meta)
    if meta.get("jcamp"):
        spec["jcamp"] = jcamp_signature(meta)
    if meta.get("jws"):
        spec["jws_types"] = analysis.jws_metadata.channel_types(meta)
    key=uuid4().hex
    with store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        version=db.execute("SELECT COALESCE(MAX(version),0)+1 FROM method_templates WHERE title=?",(title,)).fetchone()[0]
        db.execute("INSERT INTO method_templates VALUES(?,?,?,?,?,?)",
                   (key,title,version,now(),result["id"],pack(spec)))
    return dict(id=key,title=title,version=version)


def load_spec(store, db, template):
    row = store.require(db.execute("SELECT source,spec FROM method_templates WHERE id=?",
                                   (template,)).fetchone(), "模板")
    spec = json.loads(row["spec"])
    if "workspace_method" not in spec and row["source"]:
        # Losing the method block must never reinterpret a scoped template as full-spectrum.
        source = db.execute("SELECT params FROM results WHERE id=?", (row["source"],)).fetchone()
        params = json.loads(source[0]) if source else {}
        if params.get("workspace") or (params.get("preparation") or {}).get("workspace"):
            raise ValueError("模板缺少原记录的选区与方法，请从原结果重新创建模板。")
    if "workspace_method" in spec:
        from .spectrum_workspace_methods import recipe, display_options
        method = spec["workspace_method"]
        if (method["origin"]["result"] != row["source"] or recipe(store, method["origin"], batch=True) != method
                or spec["options"] != display_options(method) or spec["operation"] != method["operation"]):
            raise ValueError("模板中的来源、范围或参数发生变化，请重新保存方法。")
    if "mapping_version" not in spec:
        # Recover automatic selections from the original asset without rewriting history.
        source = db.execute("""SELECT a.metadata FROM results r JOIN assets a ON a.id=r.asset
                               WHERE r.id=?""", (row["source"],)).fetchone()
        if not source:
            raise ValueError("旧模板缺少来源，无法核对列映射，请重新创建模板。")
        spec["mapping"] = analysis.effective_mapping(json.loads(source[0]))
    from .publication import template_style
    spec["publication"] = template_style(spec.get("publication", {}))
    return spec


def mismatch(spec, kind, meta):
    if spec["kind"] != kind or spec["axis"] != meta.get("axis"):
        return "类型或横轴单位不同"
    if spec["unit"] != meta.get("conditions", {}).get("intensity_unit"):
        return "强度单位不一致"
    if spec.get("opus_series") != analysis.opus_series.signature(meta):
        return "OPUS 序列帧、原始测次、采集时间或采样坐标不同"
    if spec.get("spc_series") != analysis.spc.signature(meta):
        return "SPC 子谱、坐标、处理标记或信号不同，或旧记录缺少子谱信息"
    try:
        selected = jcamp_signature(meta)
    except ValueError as exc:
        return str(exc)
    if spec.get("jcamp") != selected:
        return "JCAMP-DX 谱块编号、块数、数据类型或轴与信号单位不同，或旧记录缺少谱块信息"
    if spec.get("instrument_text") != text_signature(meta):
        return "仪器文本格式、测量类型、坐标或信号声明不同，请核对 XYDATA 文件头"
    codes = analysis.jws_metadata.channel_types(meta)
    if spec.get("jws_types") != codes:
        return "JWS 横轴或信号代码不同，或旧记录缺少通道信息"
    expected, actual = spec["mapping"], analysis.effective_mapping(meta)
    if expected and actual and "opus_block" in expected and "opus_block" in actual:
        # Directory offsets vary across files. Match the reviewed signal, not its position.
        if not meta.get("opus") or spec["channels"] != meta.get("channels"):
            return "OPUS 谱块类型不一致"
    elif expected != actual:
        if expected and actual:
            for key, reason in (("header", "原始表头变化"), ("x_column", "横坐标列变化"),
                                ("y_columns", "强度列或顺序变化"), ("error_columns", "强度误差列变化"),
                                ("note_columns", "备注列变化"), ("missing_policy", "缺失值处理策略不同")):
                if expected.get(key) != actual.get(key):
                    return reason
        return "列映射不同或缺少列信息"
    if spec["channels"] != meta.get("channels"):
        return "通道名变化"
    if spec["operation"] == "absorption":
        from .optical_units import check_jasco, check_signal
        channel = spec["options"].get("channel", 0)
        if type(channel) is not int or not 0 <= channel < len(meta["channels"]):
            return "所选通道无效"
        try:
            check_jasco(meta, channel)
            check_signal(meta["channels"][channel], spec["unit"], spec["options"].get("unit"))
            if meta.get("jws"):
                check_signal(None, meta["jws"]["signals"][channel]["signal"], spec["options"].get("unit"))
            if selected:
                check_signal(None, selected["signal"], spec["options"].get("unit"))
        except ValueError as exc:
            return str(exc)
    if spec["operation"] == "fit":
        lo, hi = meta["range"]
        if spec["options"]["lo"] < lo or spec["options"]["hi"] > hi:
            return "拟合区间超出范围"
    return ""


def describe(store, project, template):
    with store.connect() as db:
        spec = load_spec(store, db, template)
    items = [dict(id=item["id"], name=item["name"], sha256=item["sha256"], size=item["size"],
                  axis=item["metadata"].get("axis"), range=item["metadata"].get("range"),
                  unit=item["metadata"].get("conditions", {}).get("intensity_unit"),
                  reason=mismatch(spec, item["kind"], item["metadata"]))
             for item in store.overview(project)["assets"]]
    if spec["operation"] in TEMPLATES and spec["kind"]=="table":
        from .research import check_table_spec
        for item in items:
            if not item["reason"]:
                try:
                    check_table_spec(store.asset(project,item["id"]),spec)
                except (ValueError,LookupError) as error:
                    item["reason"]=str(error)
    if "workspace_method" in spec:
        from .spectrum_workspace_methods import check_target
        from .spectrum_workspace_source import read_scan
        method = spec["workspace_method"]
        for item in items:
            if not item["reason"]:
                try:
                    scan = read_scan(store, store.asset(project, item["id"]), method["channel"])
                    item["warnings"] = check_target(scan, method)
                except (ValueError, LookupError) as exc:
                    item["reason"] = str(exc)
    extensions = analysis.STRUCTURE if spec["kind"]=="structure" else (
        analysis.TEXT if spec["mapping"] else analysis.SPECTRUM)
    if spec["kind"]=="table":
        extensions=analysis.TEXT | {".xlsx"}
    if spec.get("jws_types"):
        extensions = analysis.jasco.SUFFIXES
    if spec.get("spc_series"):
        extensions = {".spc"}
    if spec.get("jcamp"):
        extensions = {".jdx", ".dx"}
    if {"spc_indices", "opus_block", "jcamp_block"}.intersection(spec["mapping"] or {}):
        extensions = set()  # Require per-file preview before applying an archived method.
    if spec["kind"] == "xrd" and not spec["mapping"]:
        extensions = extensions | analysis.gsas_std.SUFFIXES
    return dict(items=items, spec=spec, extensions=sorted(extensions))


def status(store,project,job, *, details=False):
    with store.connect() as db:
        info=store.require(db.execute("""SELECT j.*,t.title,t.version FROM analysis_jobs j
            JOIN method_templates t ON j.template=t.id WHERE j.id=? AND j.project=?""",(job,project)).fetchone(),"任务")
        if details:
            # Inspect the stored version without executing a template, reading
            # raw curves or re-evaluating compatibility against today's files.
            method=store.require(db.execute("SELECT source,spec FROM method_templates WHERE id=?",
                                            (info["template"],)).fetchone(),"模板")
            info["origin"]=method["source"]
            info["spec"]=json.loads(method["spec"])
        rows=db.execute("""SELECT i.*,a.name,a.sha256,a.size,r.params
                          FROM analysis_items i JOIN assets a ON i.asset=a.id AND a.project=?
                          LEFT JOIN results r ON r.id=i.result AND r.asset=i.asset AND r.project=a.project
                          WHERE i.job=? ORDER BY i.rowid""",(project,job))
        info["items"]=[dict(v) for v in rows]
        if len(info["items"]) != db.execute("SELECT count(*) FROM analysis_items WHERE job=?", (job,)).fetchone()[0]:
            raise ValueError("任务中存在不属于当前样品的原件，已停止读取。")
        for item in info["items"]:
            params=json.loads(item.pop("params") or "{}")
            trace=params.get("provenance",{})
            item["review"]=trace.get("review",[])
            item["result_version"]=trace.get("version")
            item["source"]=(trace.get("batch") or {}).get("source")
            if details:
                scope=params.get("workspace") or {}
                src=scope.get("source") or {}
                item["scope"]=dict(range=scope["range"], channel=src.get("channel"),
                    x_unit=src.get("x_unit"), y_unit=src.get("y_unit")) if "range" in scope else None
                item["parent"]=trace.get("parent")
                item["output_sha256"]=trace.get("output_sha256")
                item["method_sha256"]=(trace.get("batch") or {}).get("method_sha256")
    return info


def export_completed(store, project, job, folder, window=None):
    """Write one result package at a time. No re-analysis or overwrite on export."""
    from hashlib import sha256
    from zipfile import ZipFile
    from .publication import build
    info = status(store, project, job)
    if not any(item["status"] == "done" for item in info["items"]):
        raise ValueError("尚无成功项可导出。")
    with store.connect() as db:
        project_name = db.execute("SELECT name FROM projects WHERE id=?", (project,)).fetchone()[0]
        spec = load_spec(store, db, info["template"])
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"批次图表_{uuid4().hex}.zip"
    count = 0
    from core.output import discard_created
    from os import fstat
    owner = None
    try:
        with path.open("xb") as stream, ZipFile(stream, "w") as archive:
            owner = fstat(stream.fileno())
            from .batch_summary import summarize, write_summary
            def export_one(i, item, result):
                nonlocal count
                payload = build(result, project_name, spec["publication"])
                entry = f"{i:04d}.zip"
                archive.writestr(entry, payload)
                item.update(package=entry, sha256=sha256(payload).hexdigest())
                count += 1
            summary = summarize(store, info, spec, window, export_one)
            write_summary(archive, info, summary)
            info.update(publication=spec["publication"], exported=count)
            archive.writestr("batch.json", pack(info).encode("utf8"))
    except Exception:
        discard_created(path, owner)
        raise
    from .outputs import register_created
    links = [(item["result"], item["package"]) for item in info["items"] if "package" in item]
    output = register_created(store, project, "batch", path, links, owner)
    return dict(path=str(path), output=output, exported=count, skipped=len(info["items"])-count)


def handle(store,body):
    action=body["action"]
    project=body["project"]
    if action=="save":
        return save(store,body)
    if action in ("plan", "submit"):
        from .batch_plans import review, submit
        return (review if action == "plan" else submit)(store, body)
    if action=="list":
        from .batch_plans import PROTOCOL
        with store.connect() as db:
            return {"plan_protocol": PROTOCOL, "project": project,
                    "templates":[dict(v) for v in db.execute("SELECT id,title,version FROM method_templates ORDER BY rowid DESC")],
                    "jobs":[dict(v) for v in db.execute("""SELECT j.id,t.title,t.version,j.created,j.template,
                    COUNT(*) AS total,SUM(i.status='done') AS done,SUM(i.status='pending') AS pending,
                    SUM(i.status='failed') AS failed,SUM(i.status='cancelled') AS cancelled,
                    CASE WHEN json_valid(t.spec) THEN json_extract(t.spec,'$.operation') END AS operation
                    FROM analysis_jobs j
                    JOIN method_templates t ON t.id=j.template JOIN analysis_items i ON i.job=j.id
                    WHERE j.project=? GROUP BY j.id ORDER BY j.rowid DESC""",(project,))]}
    if action in ("preview","create"):
        preview=describe(store,project,body["template"])
        if action=="preview":
            return preview
        if preview["spec"]["operation"] in TEMPLATES:
            raise ValueError("科研方法需先预检原件与实验条件，请使用新版批量分析。")
        ids=body["assets"]
        eligible={v["id"] for v in preview["items"] if not v["reason"]}
        if not ids or len(ids)!=len(set(ids)) or not set(ids)<=eligible:
            raise ValueError("批次包含不兼容或重复文件，请重新预览。")
        job=uuid4().hex
        with store.connect() as db:
            db.execute("INSERT INTO analysis_jobs VALUES(?,?,?,?)",(job,project,body["template"],now()))
            db.executemany("INSERT INTO analysis_items(job,asset,status) VALUES(?,?,'pending')",[(job,v) for v in ids])
        return status(store,project,job)
    job=body["job"]
    info=status(store,project,job,details=action=="status" and body.get("details") is True)
    if action=="summary":
        from .batch_summary import summarize
        with store.connect() as db:
            spec = load_spec(store, db, info["template"])
        return summarize(store, info, spec, body.get("window"))
    if action=="status":
        return info
    if action == "cancel":
        with store.connect() as db:
            db.execute("UPDATE analysis_items SET status='cancelled' WHERE job=? AND status='pending'", (job,))
    elif action=="retry":
        with store.connect() as db:
            db.execute("UPDATE analysis_items SET status='pending',error=NULL WHERE job=? AND status='failed'",(job,))
    elif action=="step":
        item=next((v for v in info["items"] if v["status"]=="pending"),None)
        if item is None:
            return info
        evidence = {}
        if "reviewed_item" in body and (not isinstance(body["reviewed_item"], dict) or
                body["reviewed_item"].get("id") != item["asset"]):
            raise ValueError("待处理文件次序已变化，请刷新任务。")
        try:
            with store.connect() as db:
                spec = load_spec(store, db, info["template"])
                if spec["operation"] in TEMPLATES and "reviewed_item" not in body:
                    raise ValueError("科研批次缺少当前原件的预检记录。")
                if "reviewed_item" in body:
                    from .batch_plans import validate_step
                    evidence = validate_step(store, db, info, item, body, spec)
                asset = store.require(db.execute("SELECT kind,metadata FROM assets WHERE id=? AND project=?",
                                                 (item["asset"], project)).fetchone(), "文件")
            reason = mismatch(spec, asset["kind"], json.loads(asset["metadata"]))
            if reason:
                raise ValueError(reason)
            receipt = {"job": job, "template": info["template"], "version": info["version"],
                       "publication": spec["publication"], **evidence}
            if "workspace_method" in spec:
                from .spectrum_workspace import batch_item
                batch_item(store, project, item["asset"], spec["workspace_method"], receipt)
            else:
                store.calculate(project, item["asset"], spec["operation"], spec["options"], batch=receipt)
        except Exception as exc:
            with store.connect() as db:
                db.execute("""UPDATE analysis_items SET status='failed',error=?
                              WHERE job=? AND asset=? AND status='pending'""",(str(exc)[:400],job,item["asset"]))
    else:
        raise ValueError("未知任务操作。")
    return status(store,project,job)
