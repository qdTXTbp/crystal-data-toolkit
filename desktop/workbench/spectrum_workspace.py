"""One desktop path for source reads, cancellable trials and reviewed spectrum results."""
from collections import OrderedDict
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from threading import Event, current_thread
from uuid import uuid4

from . import analysis, preprocessing, spectrum_jobs as jobs
from .spectrum_workspace_engine import checked_options
from .spectrum_workspace_source import ALGORITHM, Scan, digest, frozen, output_digest, processed_unit, read_scan, window
from .spectrum_workspace_view import options_for, raw_view, restore, view
from .store import now, pack

_ACTIONS = {
    "read": {"channel", "parent"},
    "method": {"source", "origin"},
    "preview": {"source", "operation", "range", "options", "preparation", "origin", "method_sha256"},
    "archive": {"source", "operation", "range", "options", "preparation", "review_sha256",
                "method", "submission_id"},
    "restore": {"result"},
    "export": {"source", "range", "format", "result"},
    "status": {"target_id"}, "cancel": {"target_id"},
}
# Bytes prevent an HTTP response or an archive operation from mutating another
# request's trial. Bound memory by bytes as well as count and separate data roots.
_trials = OrderedDict()
_computing = {}
_CACHE_LIMIT = 96 << 20


def _id(value, label):
    if not isinstance(value, str) or not 1 <= len(value) <= 160 or not value.isprintable() or value != value.strip():
        raise ValueError(f"{label}无效。")
    return value


def _review(value):
    if not isinstance(value, str) or not re.fullmatch("[0-9a-f]{64}", value):
        raise ValueError("请先预览并确认当前选区、信号和参数。")
    return value


def _canonical(value):
    # Dart/JSON may re-emit a whole-valued slider as either 7 or 7.0.
    if isinstance(value, dict):
        return {k: _canonical(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_canonical(v) for v in value]
    return int(value) if type(value) is float and value.is_integer() else value


@contextmanager
def _cached(job, identity):
    """Two windows can request the same trial. Waiters remain separately cancellable."""
    claim = job.scope, identity
    while True:
        with jobs._lock:
            job.ensure_active()
            hit = next(((k, raw) for k, (scope, aliases, raw) in _trials.items()
                        if scope == job.scope and identity in aliases), None)
            if hit:
                _trials.move_to_end(hit[0])
                break
            pending = _computing.get(claim)
            if pending is None:
                _computing[claim] = Event()
                break
            job.message = "正在等待同参数试算"
        pending.wait(.1)
    if hit:
        yield hit[1]
        return
    try:
        yield None
    finally:
        with jobs._lock:
            _computing.pop(claim).set()


def _compute(job, scan, operation, limits, options, xs, ys, prep_review):
    """Cache aliases for both submitted and fully expanded options after validation."""
    def key(settings):
        return digest(_canonical([scan.source, operation, limits, settings, prep_review]))

    identity = key(options)
    with _cached(job, identity) as payload:
        if payload is not None:
            return json.loads(payload)
        job.message = {"preprocess": "正在处理选区", "peaks": "正在查找选区内的峰", "fit": "正在拟合并检查残差"}[operation]
        spec = dict(operation=operation, options=options, range=limits, name=scan.source["channel_name"],
                    source_sha256=scan.asset["sha256"], warnings=scan.warnings)
        result = BytesIO()
        try:
            reply = jobs._compute(job, "workspace", pack([xs, ys]).encode(), scan.asset["kind"], ".csv",
                                  options=spec, sink=result)
        except OSError as exc:
            raise ValueError("光谱计算进程意外停止，请核对选区后重试。") from exc
        if reply["result"].get("operation") != operation:
            raise ValueError("计算结果与请求的方法不一致。")
        payload = result.getvalue()
        params, data = json.loads(payload)
        aliases = {identity, key(dict(options_for(operation, params), channel=options["channel"]))}
        with jobs._lock:
            job.ensure_active()
            _trials[job.key, identity] = job.scope, aliases, payload
            while len(_trials) > 12 or sum(len(item[2]) for item in _trials.values()) > _CACHE_LIMIT:
                _trials.popitem(last=False)
        return params, data


@dataclass
class Trial:
    scan: Scan
    operation: str
    limits: list
    params: dict
    data: dict
    unit: str
    review: str
    prep: "Trial | None" = None
    method: dict | None = None

    def response(self):
        result = view(self.scan, self.operation, self.limits, self.params, self.data, input_unit=self.unit)
        result["review_sha256"] = self.review
        if self.method:
            result["method"] = {k: self.method[k] for k in ("project", "result", "method_sha256")}
        if self.prep:
            result["preparation"] = dict(range=self.prep.limits, options=options_for("preprocess", self.prep.params),
                                         review_sha256=self.prep.review)
        return result


def _trial(job, scan, operation, limits, supplied, preparation=None):
    prep, stamp = None, None
    if isinstance(preparation, Trial):
        prep, stamp = preparation, preparation.review
    elif preparation is not None:
        if (scan.parent or operation not in ("peaks", "fit") or not isinstance(preparation, dict)
                or set(preparation) != {"range", "options", "review_sha256"}):
            raise ValueError("仅从原件找峰或拟合时可附带一份完整的预处理草稿。")
        stamp = _review(preparation["review_sha256"])
        prep = _trial(job, scan, "preprocess", preparation["range"], preparation["options"])
        if prep.review != stamp:
            raise ValueError("预处理草稿与原件、选区、方法或预览不符，请重新应用处理。")
    prior = prep.data if prep else scan.parent["data"] if scan.parent else None
    if scan.source["derivative"]:
        raise ValueError("导数极值并非原谱峰位，请选择未求导的版本。")
    if prep:
        xs, ys, _, _ = preprocessing.spectrum(prep.data, prep.params)
        input_unit = processed_unit(scan.source, prep.params)
    else:
        xs, ys, input_unit = scan.x, scan.y, scan.source["y_unit"]
    minimum = 10 if operation == "fit" else 11 if operation == "peaks" else 3
    a, b = window(xs, limits, minimum)
    limits = [float(v) for v in limits]
    if b - a > (5000 if operation == "fit" else analysis.MAX_POINTS):
        raise ValueError("请将拟合选区缩小至 5,000 点以内。" if operation == "fit" else
                         "请将分析选区缩小至 150,000 点以内，完整实测点仍可导出。")
    settings = checked_options(operation, supplied, scan.source["channel"], scan.asset["kind"], limits, bool(prior))
    # A restarted trial must produce the same digest after JSON number coercion.
    settings = _canonical(settings)
    if operation == "fit":
        # The shared solver checks bounds against its full input before clipping.
        # Include only the two bracketing points when a typed endpoint is off-grid.
        a -= int(limits[0] < xs[a])
        b += int(limits[1] > xs[b - 1])
    job.ensure_active()
    params, data = _compute(job, scan, operation, limits, settings, xs[a:b], ys[a:b], stamp)
    if operation == "peaks" and not prior:
        scan.annotate_peaks(data)
    if prior:
        if operation in ("peaks", "fit"):
            data.update(prepared_signal=True, prepared_range=[xs[0], xs[-1]],
                        ylabel=prior["ylabel"], screening=prior.get("screening", {}))
            data["series"][0]["label"] = "预处理谱"
            for row in data["rows"]:
                row.pop("raw_y", None)
            if operation == "fit":
                data["residual"]["label"] = "预处理谱 − 拟合"
        data["summary"] = "预处理谱 · " + data["summary"]
    data["warnings"] = list(dict.fromkeys([*scan.warnings, *(prior or {}).get("warnings", []),
                                           *data.get("warnings", [])]))
    if operation != "preprocess":
        data["ylabel"] = f"信号 ({input_unit})" if input_unit else "信号（单位未注明）"
    if operation == "peaks":
        data["prepared_range"] = limits
    review = digest([scan.source, operation, limits, params, stamp, output_digest(data)])
    return Trial(scan, operation, limits, params, data, input_unit, review, prep)


def _apply_method(job, scan, method):
    prep = method.get("preparation")
    if prep:
        prep = _trial(job, scan, "preprocess", prep["range"], prep["options"])
    trial = _trial(job, scan, method["operation"], method["range"], method["options"], prep)
    trial.method = dict(method["origin"], method_sha256=method["method_sha256"],
                        output_sha256=method["origin_sha256"])
    return trial


def _checked_method(job, db, scan, origin, token):
    from .spectrum_workspace_methods import describe
    method = describe(db, scan, origin)
    if _review(token) != method["method_sha256"]:
        raise ValueError("来源版本、目标样品或方法已变化，请重新确认。")
    return _apply_method(job, scan, method)


def _insert(store, conn, trial, request_id, batch=None, submission_id=None):
    """Freeze the same canonical arrays and settings used for the preview."""
    scan, op = trial.scan, trial.operation
    parent, source = scan.parent, scan.source
    params = dict(trial.params)
    if parent and op in ("peaks", "fit"):
        params["preparation"] = {k: v for k, v in parent["params"].items() if k != "provenance"}
    out = processed_unit(source, params) if op == "preprocess" else source["y_unit"]
    series = trial.data["series"][0]
    points = len(trial.data["rows"]) if op == "preprocess" else series.get("native_points", len(series["x"]))
    scope = dict(source=source, range=trial.limits, points=points, output_unit=out,
                 params_sha256=digest(params), review_sha256=trial.review)
    if trial.method:
        scope["method"] = trial.method
    params["workspace"] = scope
    data = dict(trial.data, workspace=scope)
    packed = pack(data)
    trace = dict(inputs=[scan.proof], method=op, parent=source["parent"], revision=ALGORITHM,
                 reference_library=None, request_id=request_id,
                 output_sha256=sha256(packed.encode("utf-8")).hexdigest())
    if submission_id is not None:
        trace["submission_id"] = submission_id
    if parent:
        trace.update(parent_method="preprocess", parent_version=source["parent_version"],
                     parent_sha256=source["parent_sha256"])
        old = parent["params"]
        trace["changes"] = {k: [old.get(k), params.get(k)] for k in
                            sorted((old.keys() | params.keys()) - {"provenance", "preparation", "workspace"})
                            if old.get(k) != params.get(k)}
    if batch:
        trace.update(batch=batch, review=data["warnings"])
    params["provenance"] = trace
    record = dict(id=uuid4().hex, project=source["project"], asset=source["asset"], operation=op,
                  data=packed, engine=source["engine"], created=now())
    store.insert_result(conn, record, params)
    return dict(record, params=params, data=data)


def _archive(job, store, trial, request_id, batch=None, *, submission_id=None):
    original = trial.scan
    asset = original.asset
    job.message = "正在校验版本和原件"
    with store.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        job.ensure_active()
        current = conn.execute("SELECT * FROM assets WHERE project=? AND id=?",
                               (asset["project"], asset["id"])).fetchone()
        if not current or any(asset[k] != current[k] for k in current.keys()):
            raise ValueError("保存期间原件发生变化，请重新读取后预览。")
        if batch and batch.get("proof_sha256"):
            from .batch_plans import check_write as check_batch_write
            check_batch_write(store, conn, asset, batch)
        if original.parent:
            old = original.parent
            current = conn.execute("SELECT * FROM results WHERE project=? AND id=?",
                                   (asset["project"], old["id"])).fetchone()
            if (not current or current["asset"] != asset["id"] or current["operation"] != "preprocess" or
                    json.loads(current["params"]) != old["params"] or
                    sha256(current["data"].encode()).hexdigest() != original.source["parent_sha256"]):
                raise ValueError("保存期间预处理父版本发生变化，请重新预览。")
        if submission_id is not None:
            # The same applied draft can be retried after a lost response.
            # Never reuse a receipt for a different input, sample or method.
            prior = conn.execute("""SELECT id,asset,params FROM results WHERE project=?
                   AND json_extract(params,'$.provenance.submission_id')=? LIMIT 2""",
                                 (asset["project"], submission_id)).fetchall()
            if prior:
                receipt = prior[0]
                scope = json.loads(receipt["params"]).get("workspace", {})
                if (len(prior) != 1 or receipt["asset"] != asset["id"]
                        or scope.get("review_sha256") != trial.review
                        or scope.get("method") != trial.method):
                    raise ValueError("此提交标识已有不同的原件或方法，请重新预览。")
                record = store.result(asset["project"],receipt["id"])
                response = restore(store,asset,record)
                response.update(review_sha256=trial.review, reused=True)
                job.ensure_active()
                return response
        if conn.execute("""SELECT 1 FROM results WHERE project=? AND asset=?
                       AND json_extract(params,'$.provenance.request_id')=? LIMIT 1""",
                        (asset["project"], asset["id"], request_id)).fetchone():
            raise ValueError("此请求已经归档，请在历史中核对版本，勿重复提交。")
        if trial.method:
            ref = trial.method
            stored = conn.execute("SELECT data FROM results WHERE project=? AND id=?",
                                  (ref["project"], ref["result"])).fetchone()
            if not stored or sha256(stored[0].encode()).hexdigest() != ref["output_sha256"]:
                raise ValueError("方法来源发生变化，请重新确认。")
        if trial.prep:
            parent = _insert(store, conn, trial.prep, request_id)
            trial.scan = original.with_parent(parent)
            trial.prep = None
        record = _insert(store, conn, trial, request_id, batch, submission_id)
        if batch:
            updated = conn.execute("""UPDATE analysis_items SET status='done',result=?,error=NULL
                WHERE job=? AND asset=? AND status='pending' AND EXISTS (
                    SELECT 1 FROM analysis_jobs WHERE id=? AND template=? AND project=?)""",
                (record["id"], batch["job"], asset["id"], batch["job"], batch["template"], asset["project"]))
            if updated.rowcount != 1:
                raise ValueError("批次已取消或此项已处理。")
        response = {} if batch else trial.response()
        trace = record["params"]["provenance"]
        if not batch:
            response.update(params_sha256=record["params"]["workspace"]["params_sha256"],
                            options_sha256=digest(response["options"]))
        response.update(result=record["id"], version=trace["version"], output_sha256=trace["output_sha256"],
                        legacy=False, read_only=False, exportable=True)
        # A cancellation before this point rolls back both inserts.
        job.committing()
    return response


def _run(job, db, body, batch=None):
    job.message = "正在核对原件与坐标"
    project, action = body["project"], body["action"]
    asset = db.asset(project, body["asset"])
    if batch:
        from .spectrum_workspace_methods import check_target
        method, receipt = batch
        scan = read_scan(db, asset, method["channel"])
        issues = check_target(scan, method)
        plan = dict(method, method_sha256=digest([scan.source, method]), origin_sha256=method["output_sha256"])
        trial = _apply_method(job, scan, plan)
        trial.data["warnings"] = list(dict.fromkeys(trial.data["warnings"] + issues))
        return _archive(job, db, trial, body["request_id"], receipt)
    if action in ("restore", "export") and body.get("result") is not None:
        key = _id(body["result"], "结果标识")
        result = restore(db, asset, db.result(project, key))
        if action == "restore":
            return result
        if not result["exportable"] or digest(result["source"]) != digest(body.get("source")):
            raise ValueError("归档结果与当前来源不符或缺少完整采样点，请先恢复目标版本。")
    else:
        if action == "restore":
            raise ValueError("请选择需要恢复的结果版本。")
        source = body if action == "read" else body.get("source")
        if not isinstance(source, dict):
            raise ValueError("缺少原件身份，请重新读取光谱。")
        channel = source.get("channel", 0)
        parent = source.get("parent")
        if parent is not None and action == "read" and "channel" not in body:
            channel = db.result(project, _id(parent, "父版本"))["params"].get("channel")
        scan = read_scan(db, asset, channel)
        job.ensure_active()
        if parent is not None:
            scan = frozen(db, scan, _id(parent, "父版本"))
        if action == "read":
            return raw_view(scan)
        scan.check(source)
        if action == "method":
            from .spectrum_workspace_methods import describe
            return describe(db, scan, body.get("origin"))
        if action == "preview" and ("origin" in body or "method_sha256" in body):
            if any(k in body for k in ("range", "operation", "options", "preparation")):
                raise ValueError("复用方法确认时不可覆盖原参数，需调整时请新建试算。")
            trial = _checked_method(job, db, scan, body.get("origin"), body.get("method_sha256"))
            result = trial.response()
            if trial.prep:
                result["preparation_preview"] = trial.prep.response()
            return result
        if action in ("preview", "archive"):
            review = _review(body.get("review_sha256")) if action == "archive" else None
            trial = _trial(job, scan, body.get("operation"), body.get("range"),
                           body.get("options", {}), body.get("preparation"))
            if action == "preview":
                return trial.response()
            if trial.review != review:
                raise ValueError("来源、选区、参数或计算结果与预览不符，请重新预览。")
            if "method" in body:
                ref = body["method"]
                if not isinstance(ref, dict) or set(ref) != {"project", "result", "method_sha256"}:
                    raise ValueError("复用方法来源字段不完整。")
                matched = _checked_method(job, db, scan, {k: ref[k] for k in ("project", "result")},
                                          ref["method_sha256"])
                if matched.review != trial.review:
                    raise ValueError("试算参数与来源方法不符，请核对后另存新的方法。")
                trial.method = matched.method
            submission = _id(body["submission_id"], "提交标识") if "submission_id" in body else None
            return _archive(job, db, trial, body["request_id"], submission_id=submission)
        result = raw_view(scan)
    from .spectrum_workspace_export import export
    return export(db, job, result, body)


def batch_item(store, project, asset, method, receipt):
    """Only called by the checked, existing per-item batch dispatcher."""
    body = dict(project=project, asset=asset, action="archive", request_id=uuid4().hex)
    result = request(store, store.path.parent, body, batch=(method, receipt))()
    if result.get("cancelled"):
        raise ValueError("已取消光谱批次项。")


def request(store, root, body, *, batch=None):
    """Register before releasing the server's data-root lock. No UI selection is global."""
    if not isinstance(body, dict):
        raise ValueError("光谱工作区请求格式无效。")
    action = body.get("action")
    if (not isinstance(action, str) or action not in _ACTIONS or
            body.keys() - _ACTIONS[action] - {"action", "project", "asset", "request_id"}):
        raise ValueError("光谱工作区操作或字段无效，请重新检查请求。")
    owner = dict(project=_id(body.get("project"), "样品标识"), asset=_id(body.get("asset"), "原件标识"),
                 request_id=_id(body.get("request_id"), "请求标识"))
    job = jobs.Job(store, Path(root), owner["project"], owner["asset"])
    target = _id(body.get("target_id"), "任务标识") if action in ("cancel", "status") else owner["request_id"]
    job.thread = current_thread()
    job.workspace_id = owner["request_id"]
    with jobs._lock:
        active = next((item for item in jobs._jobs.values() if item.scope == job.scope
                       and getattr(item, "workspace_id", None) == target), None)
        if action in ("cancel", "status"):
            if active and action == "cancel":
                active.cancel()
            response = dict(owner, target_id=target, state=active.state if active else "finished",
                            message=active.message if active else "任务已结束或不属于当前样品。",
                            cancelled=bool(active and active.stopped))
            return lambda: response
        if active:
            raise ValueError("该请求正在处理中，请勿重复提交。")
        if sum(item.state not in jobs._FINISHED for item in jobs._jobs.values()) >= 6:
            raise ValueError("已有多个谱图任务，请稍后重试。")
        jobs._jobs[job.key] = job

    def run():
        try:
            job.ensure_active()
            result = _run(job, store, body, batch)
            with jobs._lock:
                job.ensure_active()
                job.state = "done"
            return dict(result, **owner)
        except jobs.Stopped:
            return dict(owner, cancelled=True, state="cancelled")
        finally:
            with jobs._lock:
                jobs._jobs.pop(job.key, None)

    return run
