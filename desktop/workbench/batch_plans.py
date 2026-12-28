"""Explicit, read-only preflight and checked execution for sample batches.

Reviewed retries create a separate job. Completed results and the original
error records therefore survive cancellation, comparisons and backup restores.
"""
from hashlib import sha256
import json
import shutil
from uuid import uuid4

from .store import input_record, now

PROTOCOL = 1
INTENTS = ("new", "retry", "copy", "resume")


def _digest(value):
    wire = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(wire.encode("utf8")).hexdigest()


def _ids(values):
    if (not isinstance(values, list) or not values or
            any(not isinstance(v, str) or not v for v in values) or len(set(values)) != len(values)):
        raise ValueError("请勾选一份或多份不重复的原件。")
    return values


def _source_job(store, db, project, previous, template, intent, ids):
    if intent not in INTENTS:
        raise ValueError("批量执行方式无效。")
    if intent == "new":
        if previous is not None:
            raise ValueError("新任务不能隐含旧批次，请明确选择复用或重试。")
        return {}
    if not isinstance(previous, str) or not previous:
        raise ValueError("请重新选择来源批次。")
    job = store.require(db.execute("""SELECT id, template FROM analysis_jobs
        WHERE project=? AND id=?""", (project, previous)).fetchone(), "来源批次")
    if job["template"] != template:
        raise ValueError("来源任务的模板版本已变化，请重新核对。")
    rows = {r["asset"]: dict(r) for r in db.execute("""SELECT asset, status, error, result
            FROM analysis_items WHERE job=? ORDER BY rowid""", (previous,))}
    if any(key not in rows for key in ids):
        raise ValueError("当前勾选的原件不在来源批次中。")
    if intent == "retry" and any(rows[key]["status"] not in ("cancelled", "failed") for key in ids):
        raise ValueError("重试仅能选择失败或已取消的项。已成功项可通过复用任务另行计算。")
    if intent == "resume" and [k for k, r in rows.items() if r["status"] == "pending"] != ids:
        raise ValueError("剩余任务已改变，请刷新批次，重新核对待处理项。")
    return {key: rows[key] for key in ids}


def _method(store, db, key):
    from .batches import load_spec
    record = store.require(db.execute("""SELECT id, title, version, source FROM method_templates
        WHERE id=?""", (key,)).fetchone(), "模板")
    spec = load_spec(store, db, key)
    return record, spec, _digest([record, spec])


def _item(store, db, project, key, spec, method_sha256):
    from .batches import mismatch
    row = store.require(db.execute("SELECT * FROM assets WHERE project=? AND id=?",
                                   (project, key)).fetchone(), "批量原件")
    meta = json.loads(row["metadata"])
    row["mapping"] = meta.get("mapping")
    name = row["name"]
    reason = mismatch(spec, row["kind"], meta)
    if reason:
        raise ValueError(f"{name} · 不兼容 · {reason}")
    if row["kind"]=="table":
        from .research import check_table_spec
        check_table_spec(row,spec)
    options = spec["options"]
    channel = options.get("channel", 0)
    channels = meta.get("channels")
    if channels and (type(channel) is not int or not 0 <= channel < len(channels)):
        raise ValueError(f"{name} · 通道无效。")
    source_range = meta.get("range")
    selected = source_range
    preparation = None
    x_unit = meta.get("axis")
    y_unit = meta.get("conditions", {}).get("intensity_unit")
    warnings = []
    if "workspace_method" in spec:
        from .spectrum_workspace_methods import check_target
        from .spectrum_workspace_source import read_scan
        method = spec["workspace_method"]
        try:
            scan = read_scan(store, row, method["channel"])
            warnings = check_target(scan, method)
        except (LookupError, ValueError) as exc:
            raise ValueError(f"{name} · {exc}") from exc
        channel = method["channel"]
        x_unit, y_unit = method["x_unit"], method["y_unit"]
        source_range = [scan.x[0], scan.x[-1]]
        selected = method["range"]
        preparation = (method.get("preparation") or {}).get("range")
    else:
        input_record(row)
        if options.get("lo") is not None and options.get("hi") is not None:
            selected = [options["lo"], options["hi"]]
        if spec["operation"] == "simulate":
            x_unit, y_unit = "2θ (°)", "%"
        if row["kind"] not in ("structure","table") and not y_unit:
            warnings.append("未注明信号单位，请对照原件与模板。")
    proof = _digest([project, key, row["sha256"], name, meta, method_sha256])
    from .research import approval_terms
    terms = approval_terms(spec["operation"], options)
    review = (dict(terms=terms, sha256=_digest([proof, terms])) if terms else None)
    return dict(id=key, name=name, kind=row["kind"], sha256=row["sha256"], bytes=row["size"],
                points=meta.get("points"), channel=channel if channels else None,
                channel_name=channels[channel] if channels else None, x_unit=x_unit, y_unit=y_unit,
                source_range=source_range, range=selected, preparation_range=preparation,
                conditions=meta.get("conditions", {}), warnings=warnings, proof_sha256=proof,
                **({"condition_review": review} if review else {}))


def _plan(store, db, body):
    project = body["project"]
    template = body.get("template")
    if not isinstance(project, str) or not project or not isinstance(template, str) or not template:
        raise ValueError("请选择样品和批量模板。")
    sample = store.require(db.execute("SELECT name FROM projects WHERE id=?", (project,)).fetchone(), "样品")
    ids = _ids(body.get("assets"))
    intent = body.get("intent", "new")
    source = body.get("from_job")
    prior = _source_job(store, db, project, source, template, intent, ids)
    method, spec, stamp = _method(store, db, template)
    items = []
    for key in ids:
        item = _item(store, db, project, key, spec, stamp)
        if key in prior:
            item["previous"] = prior[key]
        items.append(item)
    count = 2 if (spec.get("workspace_method") or {}).get("preparation") is not None else 1
    result = dict(protocol=PROTOCOL, project=project, sample=sample["name"], intent=intent, from_job=source,
                  template=template, title=method["title"], version=method["version"], origin=method["source"],
                  method_sha256=stamp, operation=spec["operation"], options=spec["options"],
                  publication=spec["publication"], items=items, records_per_item=count,
                  expected_records=count*len(ids), source_bytes=sum(v["bytes"] for v in items))
    result["review_sha256"] = _digest(result)
    return result


def review(store, body):
    with store.connect() as db:
        db.execute("BEGIN")
        result = _plan(store, db, body)
    # Free space is informative, fluctuates constantly, and is excluded from the
    # immutable method and selection digest.
    try:
        result["free_bytes"] = shutil.disk_usage(store.path.parent).free
    except OSError:
        result["free_bytes"] = None
    return result


def submit(store, body):
    from .batches import status
    with store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        plan = _plan(store, db, body)
        if plan["review_sha256"] != body.get("review_sha256"):
            raise ValueError("样品、原件、勾选次序、条件、模板或来源任务发生变化，请重新预检。")
        required = {row["id"]:row["condition_review"]["sha256"] for row in plan["items"]
                    if "condition_review" in row}
        if required and required != body.get("condition_reviews"):
            raise ValueError("请为当前批次的每份原件核对测量条件与筛选规则。")
        if plan["intent"] == "resume":
            key = plan["from_job"]
        else:
            key = uuid4().hex
            db.execute("INSERT INTO analysis_jobs VALUES(?,?,?,?)",
                       (key, plan["project"], plan["template"], now()))
            db.executemany("INSERT INTO analysis_items(job,asset,status) VALUES(?,?,'pending')",
                           [(key, row["id"]) for row in plan["items"]])
    return status(store, plan["project"], key)


def validate_step(store, db, info, item, body, spec):
    """Check the exact item and method just before execution, including resumed jobs."""
    if not isinstance(body.get("reviewed_item"), dict):
        raise ValueError("缺少核对过的批次原件。")
    checked = body["reviewed_item"]
    if checked.get("id") != item["asset"]:
        raise ValueError("待处理文件次序已变化，请刷新任务。")
    method = store.require(db.execute("SELECT id,title,version,source FROM method_templates WHERE id=?",
                                     (info["template"],)).fetchone(), "模板")
    method_sha256 = _digest([method, spec])
    current = _item(store, db, info["project"], item["asset"], spec, method_sha256)
    if current["proof_sha256"] != checked.get("proof_sha256"):
        raise ValueError("原件、条件或模板与提交前的核对结果不同，已停止计算此项。")
    evidence = dict(method_sha256=method_sha256, proof_sha256=current["proof_sha256"])
    if condition := current.get("condition_review"):
        if condition["sha256"] != checked.get("condition_sha256"):
            raise ValueError("此原件的测量条件尚未确认，请重新预检。")
        evidence["condition_review"] = condition
    intent = body.get("intent", "new")
    if intent not in INTENTS:
        raise ValueError("批量执行方式无效。")
    if intent in ("copy", "retry"):
        previous = body.get("from_job")
        if previous == info["id"]:
            raise ValueError("不能把本批次设为自己的来源。")
        origin = _source_job(store, db, info["project"], previous, info["template"], intent, [item["asset"]])
        evidence["source"] = dict(job=previous, action=intent, **origin[item["asset"]])
    return evidence



def check_write(store, db, asset, batch):
    """Executed inside the result transaction. A changed proof aborts every insert."""
    live = db.execute("SELECT * FROM assets WHERE project=? AND id=?",
                      (asset["project"], asset["id"])).fetchone()
    if not live or any(live[key] != asset[key] for key in live.keys()):
        raise ValueError("计算期间原件或条件变化，此项未保存。")
    if not db.execute("""SELECT 1 FROM analysis_jobs j JOIN analysis_items i ON j.id=i.job
            WHERE j.project=? AND j.id=? AND j.template=? AND i.asset=? AND i.status='pending'""",
            (asset["project"], batch["job"], batch["template"], asset["id"])).fetchone():
        raise ValueError("批次已变化、已取消或此项已完成。")
    _, _, stamp = _method(store, db, batch["template"])
    proof = _digest([asset["project"], asset["id"], asset["sha256"], asset["name"],
                     json.loads(asset["metadata"]), stamp])
    if stamp != batch["method_sha256"] or proof != batch["proof_sha256"]:
        raise ValueError("保存前原件或模板核对不一致，此项未归档。")

