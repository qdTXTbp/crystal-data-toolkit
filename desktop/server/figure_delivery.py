"""One-shot native destinations for interactive figure and report proofs."""
from collections import OrderedDict
from hashlib import sha256
from pathlib import Path
from secrets import token_urlsafe
from threading import Lock
from time import monotonic

from .export_destination import delivery, destination, selected_file
from workbench.figure_proof import Proof
from workbench import outputs

_guard = Lock()
_pending = OrderedDict()
_suggestions = OrderedDict()
_LIFETIME = 600
_TYPES = {"workflow": ("工作流报告", ".zip"), "publication": ("出版图表", ".zip"), "panels": ("多子图", ".zip"), "report": ("样品报告", ".html")}


def _key(arg):
    return tuple(str(arg.get(k, "")) for k in ("project", "kind", "revision"))


def suggested_label(arg):
    """Only local, successful previews supply descriptive names for save dialogs."""
    with _guard:
        item = _suggestions.get(_key(arg))
        if item and item[0] > monotonic():
            return item[1]
    return ""


def _remember_preview(proof):
    kind = proof["kind"]
    tag, _ = _TYPES[kind]
    rows = proof.get("results") or []
    if kind == "publication" and len(rows) == 1:
        record = rows[0]
        tag = str(record["name"])[:24] + (f"_v{record['version']}" if record.get("version") else "") + "_" + tag
    label = f"{proof['name'][:40]}_{tag}_{proof['revision'][:8]}"
    with _guard:
        key = _key(proof)
        _suggestions.pop(key, None)
        while len(_suggestions) >= 64:
            _suggestions.popitem(last=False)
        _suggestions[key] = (monotonic() + _LIFETIME, label)


def _reserve(context, kind):
    """The chosen path originates only from export_prompt, not the body."""
    selected = selected_file()
    if selected is None or selected.suffix.lower() != _TYPES[kind][1]:
        raise ValueError("请先在本机窗口选择保存位置。")
    parent = selected.parent.resolve(strict=True)
    target = parent / selected.name
    stamp = parent.stat()
    ticket = token_urlsafe(24)
    with _guard:
        instant = monotonic()
        while _pending and (len(_pending) >= 64 or next(iter(_pending.values()))[0] <= instant):
            _pending.popitem(last=False)
        _pending[ticket] = (instant + _LIFETIME, context, target, (stamp.st_dev, stamp.st_ino))
    return dict(ticket=ticket, path=str(target), revision=context[-1], expires_in=_LIFETIME)


def _consume(context, ticket):
    if not isinstance(ticket, str):
        raise ValueError("请先选择保存位置。")
    with _guard:
        reservation = _pending.pop(ticket, None)
    if not reservation or reservation[0] <= monotonic() or reservation[1] != context:
        raise ValueError("保存位置已失效或预览已变更，请重新选择。")
    target = reservation[2]
    stamp = target.parent.stat()
    if (stamp.st_dev, stamp.st_ino) != reservation[3] or target.parent.resolve(strict=True) != target.parent:
        raise ValueError("保存目录发生变化，请重新选择。")
    return target


def handle(db, root, body):
    kind = body.get("kind")
    if not isinstance(kind, str) or kind not in _TYPES:
        raise ValueError("请选择一种图表或报告。")
    action = body.get("action")
    project = body.get("project")
    root = Path(root).resolve()
    from workbench import research_runs
    if action == "preview":
        with research_runs.active(db, body, "proof"):
            request = dict(body)
            request.pop("run_id", None)
            proof = Proof.open(db, request).render(True)
            research_runs.seal()
            _remember_preview(proof)
            return proof
    revision = body.get("revision")
    if (not isinstance(revision, str) or len(revision) != 64 or not isinstance(project, str)
            or not 1 <= len(project) <= 128):
        raise ValueError("请先核对本样品的预览。")
    context = (root, Path(db.path).resolve(), project, kind, revision)
    if action in ("choose", "discard"):
        if set(body) - {"action", "kind", "project", "revision", "ticket"}:
            raise ValueError("请使用本机对话框选择位置。")
        if action == "choose":
            return _reserve(context, kind)
        _consume(context, body.get("ticket"))
        return {"discarded": True}
    if action != "save":
        raise ValueError("请选择预览、指定位置或保存。")
    target = _consume(context, body.get("ticket"))
    with destination(target):
        if kind == "workflow":
            from workbench.report_jobs import handle as report_job
            args = body.get("options")
            if (not isinstance(args, dict) or args.keys() - {
                    "group", "single", "statistics_token", "confirmed", "operation", "formats",
                    "window", "field", "style", "kind"}):
                raise ValueError("工作流报告设置无效，请从已核对的任务重试。")
            spec = dict(args, project=project, token=revision, action="export_start")
            return report_job(db, spec, root / "分析结果", reviewed=delivery(root, transaction=True))
        with research_runs.active(db, body, "export"):
            request = dict(body)
            request.pop("run_id", None)
            proof = Proof.open(db, request)
            payload = proof.render(False)
            # From here the two copies are committed or rolled back together.
            research_runs.seal()
        title, ext = _TYPES[kind]
        folder = root / "分析结果"
        folder.mkdir(parents=True, exist_ok=True)
        internal = folder / (title + "_" + revision[:12] + ext)
        send = delivery(root, transaction=True)
        # The registration transaction is not committed until both copies
        # exist. A permission or name collision must not show a successful job.
        result = {}

        def deliver(path, key):
            if path.resolve() == target:
                raise ValueError("外部文件与内部副本不能使用同一名称，请另选位置。")
            delivered = send({"path": str(path), "output": key})
            result.update(delivered)
            return getattr(delivered, "rollback", None)

        outputs.save_registered(db, project, kind, internal, proof.links, payload, before_commit=deliver)
        return dict(result, bytes=len(payload), revision=revision, sha256=sha256(payload).hexdigest())
