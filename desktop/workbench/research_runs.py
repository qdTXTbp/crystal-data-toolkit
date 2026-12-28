"""One-shot cancellation handles for interactive volume operations.

A handle lives only in this service. Cancellation is acknowledged separately
from completion and cannot race past the SQLite or file-delivery boundary.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path
import threading
import time
from uuid import uuid4

VOLUMES = frozenset(("reciprocal_volume", "spectral_volume"))
_GUARD = threading.Lock()
_RUNS = {}
_CURRENT = ContextVar("research_run", default=None)


@dataclass
class _Run:
    key: tuple
    intent: str
    result: str | None
    started: float = field(default_factory=time.monotonic)
    event: threading.Event = field(default_factory=threading.Event)
    claimed: bool = False
    sealed: bool = False


def _key(path, body):
    project, asset, operation = (body.get(k) for k in ("project", "asset", "operation"))
    if not all(isinstance(x, str) and 0 < len(x) <= 128 for x in (project, asset, operation)) or operation not in VOLUMES:
        raise ValueError("请选择当前样品的体数据。")
    return Path(path).resolve(), project, asset, operation


def control(path, body):
    key = _key(path, body)
    now = time.monotonic()
    with _GUARD:
        for token, run in list(_RUNS.items()):
            if not run.claimed and now - run.started >= 90:
                del _RUNS[token]
        if body["action"] == "cancel":
            token = body.get("run_id")
            if not isinstance(token, str) or len(token) != 32:
                raise ValueError("体数据任务编号无效。")
            run = _RUNS.get(token)
            if run is None:
                return {"status": "finished"}
            if run.key != key:
                raise ValueError("任务与当前样品或原件不符。")
            if run.sealed:
                return {"status": "finishing"}
            run.event.set()
            if not run.claimed:
                _RUNS.pop(token)
                return {"status": "cancelled"}
            return {"status": "cancelling"}
        intent = body.get("intent")
        result = body.get("result")
        if (body["action"] != "reserve" or intent not in ("preview", "archive", "proof", "export")
                or ((not isinstance(result, str) or not 0 < len(result) <= 128)
                    if intent in ("proof", "export") else result is not None)):
            raise ValueError("请选择体数据任务类型。")
        if len(_RUNS) >= 48:
            raise ValueError("待处理的体数据任务过多，请稍后重试。")
        token = uuid4().hex
        _RUNS[token] = _Run(key, intent, result)
        return {"run_id": token}


def checkpoint():
    run = _CURRENT.get()
    if run is not None and run.event.is_set():
        from .volume_grid import VolumeCancelled
        raise VolumeCancelled("体数据任务已取消。")


def seal():
    """Accept no more cancellations once an irreversible operation can start."""
    run = _CURRENT.get()
    if run is not None:
        with _GUARD:
            checkpoint()
            run.sealed = True


@contextmanager
def active(db, body, intent):
    if "run_id" not in body:
        yield
        return
    token = body.get("run_id")
    if not isinstance(token, str) or len(token) != 32:
        raise ValueError("体数据任务编号无效。")
    if intent in ("proof", "export"):
        ids = body.get("results")
        if (body.get("kind") != "publication" or not isinstance(ids, list) or len(ids) != 1
                or not isinstance(ids[0], str) or not isinstance(body.get("project"), str)):
            raise ValueError("请核对体数据归档版本。")
        with db.connect() as con:
            row = con.execute("SELECT asset, operation FROM results WHERE id=? AND project=?",
                              (ids[0], body["project"])).fetchone()
        if not row:
            raise ValueError("未找到体数据归档版本。")
        key = _key(db.path, dict(project=body["project"], asset=row[0], operation=row[1]))
        result = ids[0]
    else:
        key = _key(db.path, body)
        result = None
    with _GUARD:
        run = _RUNS.get(token)
        if (run is None or run.claimed or run.intent != intent or run.result != result
                or run.key != key or time.monotonic() - run.started >= 90):
            raise ValueError("体数据任务已结束或与当前对象不符，请重试。")
        run.claimed = True
    ctx = _CURRENT.set(run)
    try:
        from .volume_grid import cancellable
        with cancellable(run.event):
            checkpoint()
            yield
            seal()
    finally:
        _CURRENT.reset(ctx)
        with _GUARD:
            _RUNS.pop(token, None)
