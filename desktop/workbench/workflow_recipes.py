"""Read-only workflow preparation, source constraints and checkpoint evidence."""
from hashlib import sha256
import json
import math
import shutil

from . import analysis, batches
from .store import input_record, now, pack


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def _hash(value):
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def _identity(record, signature):
    # Geometry and column mappings are not inferred from filenames. Include
    # signed instrument mappings in the identity without exporting raw headers.
    return _digest([signature, record["unit"]])


def validate_basis(basis, spec):
    if (not isinstance(basis, dict) or set(basis) != {
            "origin", "version", "result_sha256", "source_sha256", "operation",
            "kind", "channel", "mapping_sha256", "limits", "engine"} or
            basis["kind"] != spec["kind"] or basis["channel"] != spec["channel"] or
            type(basis["channel"]) is not int or basis["origin"] not in ("template", "result") or
            not isinstance(basis["operation"], str) or basis["operation"] not in batches.SUPPORTED or
            not isinstance(basis["engine"], str) or not 0 < len(basis["engine"]) < 100 or
            type(basis["version"]) is not int or basis["version"] < 1 or
            any(not _hash(basis[k]) for k in ("source_sha256", "result_sha256", "mapping_sha256"))):
        raise ValueError("方法来源、版本或通道不一致，请重新从归档记录导入。")
    bounds = basis["limits"]
    if (bounds is not None and
            (not isinstance(bounds, list) or len(bounds) != 2 or
             not all(type(x) in (float, int) and math.isfinite(x) for x in bounds) or bounds[0] >= bounds[1])):
        raise ValueError("复用方法的输入区间无效。")
    return basis


def incompatibility(basis, record, signature, asset):
    if basis["engine"] != analysis.legacy._MANUAL_VERSION:
        return "计算引擎版本已变更，请重新复核方法。"
    if _identity(record, signature) != basis["mapping_sha256"]:
        return "原件通道、信号单位、横轴或映射已变化，请从对应版本重新导入方法。"
    if basis["limits"] is not None and record["limits"] != basis["limits"]:
        return "全谱处理范围与方法来源不同，不能自动扩大或裁切。"
    if (asset["kind"] in analysis.AXIS and not record["unit"] and
            basis["source_sha256"] != asset["sha256"]):
        return "强度单位未知，请逐份核对原件后再复用方法。"
    return ""


def _target(store, body):
    asset = store.asset(body.get("project"), body.get("asset"))
    if body.get("asset_sha256") != input_record(asset)["sha256"]:
        raise ValueError("目标原件摘要与当前选择不同，请刷新后重试。")
    return asset


def describe(store, asset, spec):
    from .workflow_groups import describe as describe_source, metadata

    with store.connect() as db:
        row = metadata(db, asset["project"], asset["id"])
    info, signature = describe_source(row, {"spec": spec})
    if info["reason"]:
        raise ValueError(info["reason"])
    meta = json.loads(asset["metadata"])
    shape = dict(project=asset["project"], asset=asset["id"], sha256=asset["sha256"],
                 name=asset["name"], sample=info["sample"], kind=asset["kind"],
                 channel=spec["channel"], channel_name=info["channel"], axis=info["axis"],
                 unit=info["unit"], limits=info["limits"], points=meta.get("points"),
                 conditions=info["conditions"], mapping_sha256=_identity(info, signature))
    return shape


def _grid(xs, options):
    import numpy as np
    from .preprocessing import grid_for
    return grid_for(np.asarray(xs, dtype=float), options.get("step", 0)).tolist()


def _check_size(xs, op, opts):
    if op == "fit":
        _, _, a, b = analysis.fit_window(xs, opts)
        return b - a
    if op == "preprocess":
        if any(opts.get(k, "none") in ("sg", "mean", "median") for k in ("smooth", "compare")):
            if len(xs) < opts.get("window", 7):
                raise ValueError("平滑窗口超过当前网格点数，请调小窗口或重新选择来源。")
    return len(xs)


def preview(store, asset, spec):
    """Validate scope and metadata only. Do not run a fit, publish or write."""
    from .workflows import validate

    spec = validate(spec)
    target = describe(store, asset, spec)
    nodes = []
    grids = {}
    if asset["kind"] in analysis.AXIS:
        grids["source"] = analysis.selected_series(asset, spec)[0]
    for node in spec["nodes"]:
        op, parent, opts = node["op"], node["from"], node["options"]
        xs = grids.get(parent)
        row = dict(op=op, parent=parent)
        if xs is not None and op != "series_trend":
            if op == "preprocess":
                xs = _grid(xs, opts)
            row["points"] = _check_size(xs, op, opts)
            row["limits"] = [opts.get("lo", xs[0]), opts.get("hi", xs[-1])]
            grids[op] = xs
        nodes.append(row)
    try:
        free = shutil.disk_usage(store.path.parent).free
    except OSError:
        free = None
    return dict(target=target, spec=spec, nodes=nodes, free_bytes=free,
                planned_results=len(nodes) - 1,
                formats=spec.get("output", [{}])[-1].get("options", {}).get("formats", []))


def catalog(store, body):
    asset = _target(store, body)
    with store.connect() as db:
        items = [dict(row) for row in db.execute("""
            SELECT id,title,version,created,json_extract(spec,'$.kind') kind,
                   json_extract(spec,'$.operation') operation
              FROM method_templates
             WHERE json_extract(spec,'$.kind')=? ORDER BY rowid DESC""", (asset["kind"],))]
    return dict(project=asset["project"], asset=asset["id"], sha256=asset["sha256"], methods=items)


def _node(op, parent, options):
    from .workflows import FIELDS
    extra = sorted(set(options) - set(FIELDS.get(op, ())))
    if extra:
        raise ValueError(f"{op} 的参数无法完整转换：{'、'.join(extra)}。请在原工具中复用方法。")
    return dict(op=op, **{"from": parent}, options=options)


def _spectrum_nodes(store, origin, record, target):
    from .spectrum_workspace_methods import check_target, recipe
    from .spectrum_workspace_source import read_scan
    from .spectrum_workspace_engine import OPTIONS

    method = recipe(store, origin, batch=True)
    scan = read_scan(store, target, method["channel"])
    warnings = check_target(scan, method)
    op = method["operation"]
    params = record["params"]
    extra = set(params) - OPTIONS[op] - {"channel", "workspace", "preparation", "provenance"}
    if op == "fit":
        extra -= {"lo", "hi"}
    if extra:
        raise ValueError(f"来源含未知参数 {'、'.join(sorted(extra))}，不能转换为工作流。")
    if ("preparation" in method) != bool(params.get("preparation")):
        raise ValueError("预处理参数与归档来源不匹配，请复核父版本。")
    nodes, parent = [], "quality"
    xs = scan.x
    steps = [method]
    if "preparation" in method:
        nested = params["preparation"]
        if set(nested) - OPTIONS["preprocess"] - {"channel", "workspace"}:
            raise ValueError("无法准确还原上游预处理方法。")
        if ({k: nested[k] for k in nested if k in OPTIONS["preprocess"]} != method["preparation"]["options"]
                or nested.get("channel") != method["channel"]):
            raise ValueError("预处理参数与归档父版本不匹配。")
        steps.insert(0, method["preparation"])
    for item in steps:
        op = item.get("operation", "preprocess")
        settings = dict(item["options"])
        if op == "fit":
            settings["lo"], settings["hi"] = item["range"]
        elif item["range"] != [xs[0], xs[-1]]:
            raise ValueError("当前工作流的预处理和寻峰使用完整输入，不能扩大或改变选区。"
                             "请使用光谱工作区的复用方法或保留选区的批量模板。")
        nodes.append(_node(op, parent, settings))
        if op == "preprocess":
            parent = op
            xs = _grid(xs, settings)
    return nodes, warnings


def draft(store, body):
    """Translate a verified method without saving a template, trial or job."""
    target = _target(store, body)
    origin = {key for key in ("template", "result") if key in body}
    if len(origin) != 1:
        raise ValueError("请选择一个已归档结果或方法模板。")
    source = origin.pop()
    if not isinstance(body[source], str) or not body[source]:
        raise ValueError("请指定有效的来源版本。")
    method = None
    if source == "template":
        with store.connect() as db:
            row = store.require(db.execute("""
                SELECT m.title,m.version,m.source,r.project
                  FROM method_templates m JOIN results r ON r.id=m.source
                 WHERE m.id=?""", (body[source],)).fetchone(), "来源模板")
            method = batches.load_spec(store, db, body[source])
            reason = batches.mismatch(method, target["kind"], json.loads(target["metadata"]))
            if reason:
                raise ValueError(reason)
        origin = dict(project=row["project"], result=row["source"])
    else:
        origin = dict(project=target["project"], result=body[source])
    record = store.result(origin["project"], origin["result"])
    asset = store.asset(record["project"], record["asset"])
    params, op = record["params"], record["operation"]
    proof = params.get("provenance", {})
    if (op not in batches.SUPPORTED or asset["kind"] != target["kind"] or proof.get("method") != op or
            proof.get("inputs") != [input_record(asset)] or
            sha256(pack(record["data"]).encode()).hexdigest() != proof.get("output_sha256")):
        raise ValueError("该记录不是可核验的单文件分析，无法完整转换为工作流。")
    if record["engine"] != analysis.legacy._MANUAL_VERSION:
        raise ValueError("来源与当前计算引擎版本不同，请重新核对原件与方法。")
    if source == "result":
        if (record["asset"] != target["id"] or proof.get("output_sha256") != body.get("result_sha256")
                or type(body.get("version")) is not int or proof.get("version") != body["version"]):
            raise ValueError("归档结果、版本或当前原件不一致，请重新选择。")
    elif (method["operation"] != op or "workspace_method" not in method and
          method["options"] != {k: v for k, v in params.items() if k != "provenance"}):
        raise ValueError("方法模板与归档版本参数不符，不能自动复用。")

    nodes = [_node("quality", "source", {})]
    warnings = []
    if op in ("preprocess", "peaks", "fit"):
        stages, warnings = _spectrum_nodes(store, origin, record, target)
        nodes.extend(stages)
    else:
        nodes.append(_node(op, "quality", {k: v for k, v in params.items() if k not in ("channel", "provenance")}))
    spec = dict(schema=1, kind=target["kind"], channel=params.get("channel", 0), nodes=nodes)
    info = describe(store, asset, spec)
    full = any(n["op"] in ("preprocess", "peaks", "absorption") for n in nodes)
    spec["basis"] = dict(origin=source, operation=op, source_sha256=asset["sha256"],
                         result_sha256=proof["output_sha256"], version=proof["version"],
                         kind=spec["kind"], channel=spec["channel"], mapping_sha256=info["mapping_sha256"],
                         limits=info["limits"] if full else None, engine=record["engine"])
    outcome = preview(store, target, spec)
    outcome.update(warnings=warnings, title=row["title"] if method else "",
                   method_version=row["version"] if method else None)
    return outcome


def remember_failure(run, *, legacy=False):
    state = run["state"]
    error = state.get("error")
    if (not isinstance(error, dict) or not isinstance(error.get("op"), str)
            or not isinstance(error.get("message"), str)
            or any(not isinstance(value, dict) for value in state["done"].values())):
        raise ValueError("工作流失败记录格式无效。")
    # New failures are logged before commit increments the revision. The
    # pre-5.2 checkpoint has already been committed when we first see it.
    revision = run["revision"] - int(legacy)
    failures = state.setdefault("failures", [])
    if failures and failures[-1]["revision"] >= revision:
        return
    failures.append(dict(revision=revision, template=run["template"], updated=run["updated"] if legacy else now(),
                         op=error["op"], message=error["message"],
                         upstream={op: item["id"] for op, item in state["done"].items() if "id" in item}))


def verify_failures(db, run, *, restoring=False):
    from .workflows import spec_for, affected
    failures = run["state"].get("failures", [])
    if not isinstance(failures, list):
        raise ValueError("工作流失败记录格式无效。")
    previous = 0
    current = run["flow"]["spec"]
    proofs = {}
    templates = {}

    def historical(key):
        if not isinstance(key, str):
            raise ValueError("工作流失败记录引用的模板无效。")
        if key not in templates:
            templates[key] = spec_for(db, key)["spec"]
        return templates[key]

    for item in failures:
        if (not isinstance(item, dict) or not isinstance(item.get("op"), str) or
                not isinstance(item.get("template"), str) or not isinstance(item.get("message"), str) or
                not isinstance(item.get("updated"), str) or not isinstance(item.get("upstream"), dict) or
                type(item.get("revision")) is not int or not previous < item["revision"] < run["revision"]):
            raise ValueError("工作流失败记录修订号或来源无效。")
        previous = item["revision"]
        spec = historical(item["template"])
        parents = {n["op"]: n["from"] for n in spec["nodes"]}
        if (item["op"] not in parents or item["op"] in item["upstream"] or
                set(item["upstream"]) - (parents.keys() - {"quality"}) or
                any(spec.get(k) != current.get(k) for k in ("kind", "channel", "basis"))):
            raise ValueError("工作流失败节点与当时的模板不一致。")
        # A task runs the first unfinished node. Later, unrelated branches
        # may also be present if an earlier branch was revised.
        order = list(parents)
        required = set(order[:order.index(item["op"])]) - {"quality"}
        if not required.issubset(item["upstream"]):
            raise ValueError("失败节点缺少当时已归档的上游版本。")
        for op, key in item["upstream"].items():
            if not isinstance(key, str):
                raise ValueError("工作流上游版本标识无效。")
            if (op, key) not in proofs:
                row = db.execute("SELECT params FROM results WHERE id=? AND project=? AND asset=? AND operation=?",
                                 (key, run["project"], run["asset"], op)).fetchone()
                if not row:
                    raise ValueError("失败节点的上游归档版本不存在。")
                proof = json.loads(row["params"])["provenance"]
                # verify_state also checks every currently active result.
                active = run["state"]["done"].get(op)
                if restoring and (not isinstance(active, dict) or active.get("id") != key):
                    raw = db.execute("SELECT data FROM results WHERE id=?", (key,)).fetchone()[0]
                    if sha256(raw.encode()).hexdigest() != proof.get("output_sha256"):
                        raise ValueError("失败节点的上游归档内容已改变。")
                proofs[op, key] = proof
            proof = proofs[op, key]
            origin = proof.get("workflow", {})
            if (origin.get("run") != run["id"] or origin.get("node") != op or
                    proof.get("parent") != item["upstream"].get(parents[op]) or
                    proof["inputs"][0]["sha256"] != run["state"]["sha256"] or
                    op in affected(historical(origin.get("template")), spec)):
                raise ValueError("失败节点与当时的上游结果不一致。")


def check_retry(db, run, body):
    """A retry targets exactly one failed node and revalidates its inputs."""
    from .workflows import verify_state
    state = run["state"]
    pending = next((n["op"] for n in run["flow"]["spec"]["nodes"] if n["op"] not in state["done"]), None)
    if (not pending or state.get("error", {}).get("op") != pending or body.get("node") != pending or
            body.get("asset_sha256") != state["sha256"] or body.get("asset") != run["asset"] or
            state.get("paused") or state.get("group")):
        raise ValueError("失败节点、来源或任务状态已变化，请先恢复并核对任务。")
    verify_state(db, run, restoring=True)


def inspect_runs(store, body):
    """Load comparable run snapshots. Never mix old and new result summaries."""
    from .workflow_groups import describe as describe_source, metadata
    from .workflows import read, verify_state, spec_for
    keys = body.get("runs")
    if (not isinstance(keys, list) or not 1 <= len(keys) <= 2 or
            any(not isinstance(k, str) for k in keys) or len(set(keys)) != len(keys)):
        raise ValueError("请选择一至两次不同的任务。")
    records = []
    with store.connect() as db:
        db.execute("BEGIN")
        for key in keys:
            run = read(db, body.get("project"), key)
            state = run["state"]
            if state.get("group"):
                raise ValueError("请在多样品工作流中查看此任务。")
            verify_state(db, run, restoring=True)
            asset = store.asset(run["project"], run["asset"])
            if input_record(asset)["sha256"] != state["sha256"]:
                raise ValueError("任务原件校验失败。")
            meta = json.loads(asset["metadata"])
            versions = {}
            for op, item in state["done"].items():
                if "id" not in item:
                    continue
                row = db.execute("SELECT params FROM results WHERE id=?", (item["id"],)).fetchone()
                p = json.loads(row["params"])["provenance"]
                versions[op] = dict(result=item["id"], version=p["version"], sha256=p["output_sha256"])
            attempts = []
            for failure in state.get("failures", []):
                flow = spec_for(db, failure["template"])
                node = next(n for n in flow["spec"]["nodes"] if n["op"] == failure["op"])
                attempts.append(dict(failure, options=node["options"], title=flow["title"], version=flow["version"]))
            # Reuse the source checks from preflight for channel-specific
            # units. Do not apply today's admission rules to past runs.
            row = metadata(db, run["project"], run["asset"])
            info, _ = describe_source(row, run["flow"], archived=True)
            records.append(dict(run=run, attempts=attempts, versions=versions, name=asset["name"],
                                axis=info["axis"], unit=info["unit"], channel_name=info["channel"],
                                limits=info["limits"], conditions=info["conditions"], points=meta.get("points")))
    return dict(project=body["project"], records=records)


def handle(store, body):
    action = body["action"]
    if action == "inspect_runs":
        return inspect_runs(store, body)
    if action == "method_catalog":
        return catalog(store, body)
    if action == "draft_method":
        return draft(store, body)
    if action == "preflight":
        return preview(store, _target(store, body), body.get("spec"))
    raise ValueError("未知工作流复核操作。")
