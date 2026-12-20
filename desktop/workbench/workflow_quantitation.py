"""One reviewed, model-locked prediction per completed group, using native spectra."""
from hashlib import sha256
import json

from . import linear_model, pls, quantitation, workflows as wf, workflow_groups as groups
from .method_reconstruction import reusable
from .calibration_drift import _verified
from .store import input_record, pack

_RETAIN = {"quantitation": {"blank", "standard"}, "pls": {"standard", "test"}}
_KEYS = {"quantitation": (*quantitation._METHOD, "tolerance_pct"),
         "pls": (*pls._METHOD, "tolerance_pct", "max_rmsep")}


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def _capture(db, group):
    spec = group["flow"]["spec"]
    if group.get("single") or spec["kind"] not in wf.SPECTRA or group.get("cancelled"):
        raise ValueError("请使用未取消的多样品光谱任务。")
    members = []
    for item in group["items"]:
        if item["project"] != group["project"] or item["status"] != "done":
            raise ValueError("整批定量要求同一项目的所有成员已完成分析及必要复核。")
        run = groups.member(db, group, item["run"])
        wf.verify_state(db, run, restoring=True)
        if run["revision"] != item["revision"] or run["asset"] != item["asset"]:
            raise ValueError("成员进度已发生变化，请重新预览。")
        members.append({k: item[k] for k in ("asset", "run", "revision", "sha256", "results")})
    return dict(group=group["id"], template=group["template"], template_version=group["flow"]["version"],
                spec_sha256=_digest(spec), kind=spec["kind"], channel=spec["channel"],
                members=members, input_stage="original")


def _locked(record):
    """Take settings and reference roles only from the archived result."""
    op = record["operation"]
    if op not in _RETAIN:
        raise ValueError("请选择本项目已保存的线性外标或 PLS1 模型。")
    data, trace = _verified(record)
    method = data[op]
    params = record["params"]
    if (trace["method"] != op or any(method[k] != params[k] for k in _KEYS[op])
            or method.get("source", {}).get("result") != params.get("source_result")):
        raise ValueError("模型输出与存档设置不一致。")
    fixed = []
    proofs = {p["id"]: p for p in trace["inputs"]}
    if len(proofs) != len(params["samples"]) or len(proofs) != len(trace["inputs"]):
        raise ValueError("缺少定量样品来源。")
    for sample, row, reading in zip(params["samples"], data["rows"], method["readings"], strict=True):
        key = sample["asset"]
        if (key not in proofs or key != reading["asset"] or sample["role"] != row["role"]
                or sample.get("concentration") != row["reference"] or proofs[key]["name"] != row["name"]
                or op == "pls" and sample["group"] != row["group"]):
            raise ValueError("归档样品、用途、组别或浓度与定量读数不一致。")
        if sample["role"] in _RETAIN[op]:
            fixed.append(dict(sample))
    if not any(s["role"] == "standard" for s in fixed):
        raise ValueError("原模型缺少标准样。")
    return method, trace, fixed


def _catalog(db, project, snapshot):
    models = []
    for record in db.execute("""SELECT r.id,r.operation,r.params,r.data FROM results r
            JOIN assets a ON r.asset=a.id AND r.project=a.project
            WHERE r.project=? AND a.kind=? AND r.operation IN ('quantitation','pls')
            ORDER BY r.rowid DESC""", (project, snapshot["kind"])):
        entry = dict(record)
        entry.update(params=json.loads(entry["params"]), data=json.loads(entry["data"]))
        method, trace, fixed = _locked(entry)
        if (not reusable(method) or method["channel"] != snapshot["channel"]
                or len(fixed)+len(snapshot["members"]) > 100):
            continue
        models.append(dict(id=entry["id"], version=trace["version"], operation=entry["operation"],
                           retained=len(fixed), **{k:method[k] for k in (*_KEYS[entry["operation"]],
                           "range", "model_sha256")}))
    return models


def _options(source, snapshot, body):
    method, trace, fixed = _locked(source)
    op = source["operation"]
    if (method["channel"] != snapshot["channel"]
            or any(i["kind"] != snapshot["kind"] for i in trace["inputs"])):
        raise ValueError("本组技术或通道与定量模型不一致。")
    samples = body.get("samples")
    if body.get("confirmed") is not True or not isinstance(samples, list) or len(samples) != len(snapshot["members"]):
        raise ValueError("请核对信号与测量条件，并为整组每个成员分配用途。")
    by_asset = {}
    for item in samples:
        if (not isinstance(item, dict) or not isinstance(item.get("asset"), str)
                or item["asset"] in by_asset or item.get("role") not in ("qc", "unknown")):
            raise ValueError("每个任务成员只能作为一份质控或未知样。")
        by_asset[item["asset"]] = item
    if {s["role"] for s in samples} != {"qc", "unknown"}:
        raise ValueError("至少需要一份本批独立质控和一份未知样。")
    if set(by_asset) != {m["asset"] for m in snapshot["members"]}:
        raise ValueError("用途清单与归档任务成员不符。")
    current = [by_asset[m["asset"]] for m in snapshot["members"]]
    options = dict(confirmed=True, source_result=source["id"], samples=fixed+current,
                   **{key:method[key] for key in _KEYS[op]})
    anchor = next(s["asset"] for s in fixed if s["role"] == "standard")
    if any(s["asset"] == source["asset"] and s["role"] == "standard" for s in fixed):
        anchor = source["asset"]
    return options, anchor


def _pls_history(db, project, params, data, inputs):
    """A control must be a new acquisition, even when choosing an older model version."""
    samples = {s["asset"]: s for s in params["samples"]}
    roles = {linear_model._material(p): samples[p["id"]] for p in inputs}
    if len(roles) != len(samples):
        raise ValueError("同一原始采集的不同谱块或派生文件不能作为独立样品。")
    groups_by_name = {pls._key(s["group"]): (s["role"], s.get("concentration")) for s in samples.values()}
    found = False
    for row in db.execute("""SELECT id,params,data FROM results WHERE project=? AND operation='pls'
                              AND json_extract(data,'$.pls.model_sha256')=?""",
                          (project, data["pls"]["model_sha256"])):
        prior = dict(params=json.loads(row["params"]), data=json.loads(row["data"]), operation="pls")
        _, trace, _ = _locked(prior)
        found |= row["id"] == params["source_result"]
        old = {p["id"]: linear_model._material(p) for p in trace["inputs"]}
        for sample in prior["params"]["samples"]:
            group = pls._key(sample["group"])
            if group in groups_by_name and groups_by_name[group] != (sample["role"], sample.get("concentration")):
                raise ValueError("同一 PLS1 实物组不能跨批更换用途或浓度。")
            current = roles.get(old[sample["asset"]])
            if current:
                if current["role"] == "qc":
                    raise ValueError("该模型已使用过这份质控原谱，请选择本批独立测量。")
                if current["role"] != sample["role"] or pls._key(current["group"]) != group:
                    raise ValueError("同一原始采集不能跨批更换用途或实物组。")
    if not found:
        raise ValueError("未找到对应的 PLS1 标定来源。")


def _summary(op, params, data):
    method = data[op]
    rows = [dict(row, asset=sample["asset"]) for sample, row in zip(params["samples"], data["rows"], strict=True)
            if sample["role"] in ("qc", "unknown")]
    return dict(operation=op, source_result=params["source_result"], rows=rows,
                summary=data["summary"], warnings=data["warnings"], unit=method["unit"],
                analyte=method["analyte"], qc_status=method["qc_status"], model_sha256=method["model_sha256"],
                test_status=method.get("test_status"), gates=method.get("gates", []))


def _saved(record):
    return dict(id=record["id"], version=record["params"]["provenance"]["version"],
                **_summary(record["operation"], record["params"], record["data"]))


def _validate_link(db, project, snapshot, op, params, data, inputs):
    row = db.execute("SELECT * FROM results WHERE project=? AND id=?",
                     (project, params["source_result"])).fetchone()
    if not row or row["operation"] != op:
        raise ValueError("缺少本批使用的原始定量模型。")
    source = dict(row)
    source.update(params=json.loads(row["params"]), data=json.loads(row["data"]))
    method, trace, fixed = _locked(source)
    current = data[op]
    link = current["source"]
    if (link["result"] != source["id"] or link["output_sha256"] != trace["output_sha256"]
            or link["version"] != trace["version"] or current["model_sha256"] != method["model_sha256"]
            or current["channel"] != snapshot["channel"] or any(current[k] != method[k] for k in _KEYS[op])
            or params["samples"][:len(fixed)] != fixed or data.get("quant_group") != snapshot):
        raise ValueError("批量任务与原始定量模型、参数或来源不一致。")
    if op == "pls" and current["model"] != method["model"]:
        raise ValueError("PLS1 模型系数不符。")
    if op == "quantitation" and (data["metrics"] != source["data"]["metrics"]
            or current.get("reconstruction") != method.get("reconstruction") or not reusable(method)):
        raise ValueError("外标系数或重建来源不符。")
    samples = params["samples"][len(fixed):]
    if ([s["asset"] for s in samples] != [m["asset"] for m in snapshot["members"]]
            or {s["role"] for s in samples} != {"qc", "unknown"}):
        raise ValueError("已保存的定量角色与任务成员不符。")
    proofs = {p["id"]: p for p in inputs}
    if any(proofs[m["asset"]]["sha256"] != m["sha256"] for m in snapshot["members"]):
        raise ValueError("任务成员与定量原件不符。")
    if current["qc_status"] != "pass" or current.get("gates"):
        if any(r["role"] == "unknown" and r["predicted"] is not None for r in data["rows"]):
            raise ValueError("未通过验收的记录含未知样浓度。")


def _current(db, project, group_id):
    return groups.status(db, groups.read(db, project, group_id))


def check_write(db, project, snapshot, op, params, data, inputs):
    # Called inside the result INSERT transaction. A stale review cannot win a race.
    if snapshot != _capture(db, _current(db, project, snapshot["group"])):
        raise ValueError("任务状态或上游记录已改变，请重新预览整批结果。")
    _validate_link(db, project, snapshot, op, params, data, inputs)
    if op == "pls":
        _pls_history(db, project, params, data, inputs)
    # The native OLS writer already serializes its control-history check.


def _read_records(db, group):
    rows = db.execute("""SELECT * FROM results WHERE project=? AND operation IN ('quantitation','pls')
        AND (json_extract(params,'$.provenance.quant_group.group')=?
             OR json_extract(data,'$.quant_group.group')=?) ORDER BY rowid""",
        (group["project"], group["id"], group["id"]))
    snapshot = None
    for row in rows:
        if snapshot is None:
            snapshot = _capture(db, group)
        record = dict(row)
        record.update(params=json.loads(row["params"]), data=json.loads(row["data"]))
        _, trace, _ = _locked(record)
        if trace.get("quant_group") != snapshot:
            raise ValueError("定量版本与原任务的成员、模板或修订不一致。")
        _validate_link(db, group["project"], snapshot, record["operation"], record["params"],
                       record["data"], trace["inputs"])
        yield record


def verify_archive(db):
    """During restore, check both sides of the group link before accepting the library."""
    for project, key in db.execute("""SELECT DISTINCT project,coalesce(
            json_extract(params,'$.provenance.quant_group.group'),json_extract(data,'$.quant_group.group'))
            FROM results WHERE operation IN ('quantitation','pls') AND (
            json_type(params,'$.provenance.quant_group') IS NOT NULL OR json_type(data,'$.quant_group') IS NOT NULL)"""):
        if not key:
            raise ValueError("整批定量缺少任务编号。")
        for _ in _read_records(db, _current(db, project, key)):
            pass


def archived(store, group):
    """Return existing results only. Reading a report never starts a new calculation."""
    if group.get("single"):
        return []
    with store.connect() as db:
        db.execute("BEGIN")
        records = list(_read_records(db, group))
    for record in records:
        for proof in record["params"]["provenance"]["inputs"]:
            if input_record(store.asset(group["project"], proof["id"])) != proof:
                raise ValueError("定量来源原件或测量记录已改变。")
        if record["operation"] == "quantitation":
            linear_model.verify_source(store, record)
    return records


def verify_record(store, record):
    """Also protect a single result opened outside the group report."""
    _, trace = _verified(record)
    key = trace.get("quant_group", {}).get("group")
    if not key:
        raise ValueError("定量结果缺少所属任务。")
    with store.connect() as db:
        db.execute("BEGIN")
        group = _current(db, record["project"], key)
        match = next((r for r in _read_records(db, group) if r["id"] == record["id"]), None)
    if match is None or any(match[k] != record[k] for k in ("operation", "params", "data", "asset")):
        raise ValueError("定量版本与组内记录不一致。")
    for proof in trace["inputs"]:
        if input_record(store.asset(record["project"], proof["id"])) != proof:
            raise ValueError("定量原件或条件已改变。")


def review_key(snapshot, native_review):
    return _digest(["crystal.workflow-quantitation/1", snapshot, native_review])


def handle(store, body):
    project, action = body["project"], body["action"]
    if "single" in body or not isinstance(body.get("group"), str):
        raise ValueError("请选择一个多样品任务。")
    with store.connect() as db:
        db.execute("BEGIN")
        group = _current(db, project, body["group"])
        snapshot = _capture(db, group)
        if action == "quant_catalog":
            models = _catalog(db, project, snapshot)
    if action == "quant_catalog":
        return dict(models=models, saved=[_saved(r) for r in reversed(archived(store, group))])

    allowed = {"action", "project", "group", "source_result", "samples", "confirmed"}
    if action == "quant_save":
        allowed.add("review_sha256")
    if set(body) - allowed or not isinstance(body.get("source_result"), str):
        raise ValueError("整批定量只接受已存模型、任务成员用途和复核信息。")
    source = store.result(project, body["source_result"])
    op = source["operation"]
    options, anchor_id = _options(source, snapshot, body)
    if action == "quant_save":
        token = body.get("review_sha256")
        if not isinstance(token, str) or len(token) != 64:
            raise ValueError("请先预览并确认本批结果。")
        record = store.calculate(project, anchor_id, op, options, review_sha256=token, quant_group=snapshot,
                                 parent=source["id"] if source["asset"] == anchor_id else None)
        return _saved(record)
    anchor = store.asset(project, anchor_id)
    if op == "pls":
        params, data, inputs = pls.calculate(store, anchor, options, group_prediction=True)
        with store.connect() as db:
            _pls_history(db, project, params, data, inputs)
        native = pls.review_digest(anchor, params, data, inputs)
    else:
        params, data, inputs = quantitation.calculate(store, anchor, options)
        native = quantitation.review_digest(anchor, params, data, inputs)
    return dict(review_sha256=review_key(snapshot, native), **_summary(op, params, data))
