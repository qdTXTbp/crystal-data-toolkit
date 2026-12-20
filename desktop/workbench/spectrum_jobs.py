"""Cancellable desktop spectrum operations. Only the server can commit a result."""
import atexit
from contextlib import contextmanager
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from threading import Lock, RLock, Thread, Timer, current_thread
from time import monotonic
from uuid import uuid4

from core.output import discard_created
from . import large_spectrum as large, outputs
from .spectrum_worker import MAX_BLOCK, MAX_HEADER, MAX_OUTPUT, MAX_SOURCE
from .store import Projects, pack

TIMEOUT = 120
IDLE = 60
RETENTION = 300
_FINISHED = ("cancelled", "failed", "done")
_lock = RLock()
_slot = Lock()
_jobs = {}
_worker = None
_retire = None


class Stopped(Exception):
    pass


def _stop(process):
    if process is not None and process.poll() is None:
        try:
            process.kill()
        except ProcessLookupError:
            pass


def _close(process):
    if process is not None:
        _stop(process)
        process.wait(timeout=5)
        for pipe in (process.stdin, process.stdout):
            try:
                pipe.close()
            except OSError:
                pass


def _idle(process):
    global _worker
    with _lock:
        if _worker is process and not _slot.locked():
            _worker = None
            _close(process)


def shutdown():
    global _worker
    with _lock:
        pending = [job for job in _jobs.values() if job.state not in _FINISHED]
        for job in pending:
            job.cancel()
        if _retire:
            _retire.cancel()
        _stop(_worker)
        if not _slot.locked():
            _close(_worker)
            _worker = None
    # Allow transaction rollback and temporary export cleanup before exit.
    deadline = monotonic() + 5
    for job in pending:
        if job.thread is not current_thread():
            job.thread.join(max(0, deadline - monotonic()))


atexit.register(shutdown)


def _spawn():
    root = Path(__file__).resolve().parents[1]
    command = [sys.executable, "--spectrum-worker"]
    if not getattr(sys, "frozen", False):
        start = "import sys;sys.path.insert(0,sys.argv[1]);from workbench.spectrum_worker import main;sys.exit(main())"
        command = [sys.executable, "-I", "-B", "-c", start, str(root)]
    env = {key: os.environ[key] for key in ("SystemRoot", "WINDIR", "TEMP", "TMP") if key in os.environ}
    env.update(PYINSTALLER_RESET_ENVIRONMENT="1", OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
    return subprocess.Popen(command, cwd=root, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def _exchange(job, process, request, content, sink):
    header = pack(request).encode() + b"\n"
    if len(header) > MAX_HEADER or not 0 < len(content) <= MAX_SOURCE:
        raise ValueError("光谱参数或原件超出限制。")
    process.stdin.write(header)
    process.stdin.write(content)
    process.stdin.flush()
    size = 0
    digest = hashlib.sha256()
    source = process.stdout
    while (tag := source.read(1)) == b"+":
        job.ensure_active()
        count = int.from_bytes(source.read(4), "big")
        size += count
        if not 0 < count <= MAX_BLOCK or size > MAX_OUTPUT or sink is None:
            raise OSError("invalid output frame")
        block = source.read(count)
        if len(block) != count or sink.write(block) != count:
            raise OSError("incomplete spectrum output")
        digest.update(block)
    if tag != b"=":
        raise OSError("missing response")
    line = source.readline(MAX_HEADER + 1)
    if len(line) > MAX_HEADER or not line.endswith(b"\n"):
        raise OSError("invalid response")
    reply = json.loads(line)
    if "error" in reply:
        raise ValueError(reply["error"])
    if (reply["token"] != request["token"] or reply["sha256"] != request["sha256"] or
            reply["size"] != size or reply["digest"] != digest.hexdigest() or
            (sink is not None) != bool(size) or not isinstance(reply["result"], dict)):
        raise OSError("mismatched response")
    return reply


def _compute(job, action, content, kind, suffix, mapping=None, options=None, sink=None):
    """Reuse the worker and its two-spectrum cache, one framed exchange at a time."""
    global _worker, _retire
    request = dict(token=uuid4().hex, action=action, kind=kind, suffix=suffix, mapping=mapping,
                   options=options, size=len(content), sha256=hashlib.sha256(content).hexdigest())
    deadline = monotonic() + TIMEOUT
    while not _slot.acquire(timeout=.1):
        job.ensure_active()
        if monotonic() >= deadline:
            raise ValueError("后台谱图任务排队超时，请稍后重试。")
    try:
        with _lock:
            job.ensure_active()
            if _retire:
                _retire.cancel()
            if _worker is None or _worker.poll() is not None:
                _close(_worker)
                _worker = _spawn()
            process = job.process = _worker
            job.token = request["token"]
            timer = Timer(TIMEOUT, job.timeout, (process, job.token))
            timer.daemon = True
            timer.start()
        ok = False
        try:
            result = _exchange(job, process, request, content, sink)
            ok = True
        finally:
            timer.cancel()
            with _lock:
                job.process = None
                if not ok or job.stopped or job.timed_out:
                    _worker = None
                    _close(process)
                else:
                    _retire = Timer(IDLE, _idle, (process,))
                    _retire.daemon = True
                    _retire.start()
                job.ensure_active()
        return result
    finally:
        _slot.release()


class Job:
    def __init__(self, store, root, project, asset=None):
        self.key = uuid4().hex
        self.root = Path(root).resolve()
        self.scope = (store.path.resolve(), self.root, project, asset)
        self.state, self.message = "running", "正在处理谱图"
        self.result = None
        self.process = None
        self.stopped = False
        self.stop_after_file = False
        self.timed_out = False

    def info(self):
        info = dict(job=self.key, state=self.state, message=self.message)
        if self.state in ("done", "cancelled") and self.result is not None:
            info["result"] = self.result
        return info

    def ensure_active(self):
        if self.timed_out:
            raise ValueError("大谱图计算超时，已停止后台进程。")
        if self.stopped:
            raise Stopped()

    def timeout(self, process, token):
        with _lock:
            if self.process is process and self.token == token and not self.stopped:
                self.timed_out = True
                _stop(process)

    def cancel(self):
        with _lock:
            if self.state == "committing":
                self.stop_after_file = True
            if self.state == "running":
                self.state, self.message = "cancelling", "正在取消并清理"
                self.stopped = True
                _stop(self.process)

    def committing(self):
        # Once this wins the race, cancellation must not claim a rollback.
        with _lock:
            self.ensure_active()
            self.state, self.message = "committing", "正在保存，完成后请核对记录"

    def next_file(self, index, count):
        with _lock:
            if self.stop_after_file:
                self.stopped = True
            self.ensure_active()
            self.state, self.message = "running", f"正在处理第 {index} / {count} 个文件"

    def finish_batch(self):
        # A failed final file or a timeout must not hide earlier commits.
        with _lock:
            if self.stopped:
                return False
            self.state, self.message = "committing", "正在汇总导入记录"
            return True

    def run(self, callback):
        result = None
        try:
            self.ensure_active()
            result = callback(self)
            state, message = "done", "完成"
        except Stopped:
            state, message = "cancelled", "已取消"
        except (ValueError, LookupError) as exc:
            state, message = "failed", str(exc)[:500]
        except Exception:
            state, message = "failed", "大谱图处理未完成，请检查文件、磁盘空间和本机服务。"
        with _lock:
            if self.stopped:
                state, message = "cancelled", "已取消"
                if not result or not result.get("cancelled"):
                    result = None
            self.state, self.message, self.result = state, message, result
            self.cleanup = Timer(RETENTION, _forget, (self.key,))
            self.cleanup.daemon = True
            self.cleanup.start()


def _forget(key):
    with _lock:
        job = _jobs.pop(key, None)
        if job and hasattr(job, "cleanup"):
            job.cleanup.cancel()


def _start(store, root, project, asset, callback):
    if not isinstance(project, str) or not project or (asset is not None and not isinstance(asset, str)):
        raise ValueError("请选择谱图所属项目。")
    with store.connect() as db:
        store.require(db.execute("SELECT id FROM projects WHERE id=?", (project,)).fetchone(), "项目")
    job = Job(store, root, project, asset)
    with _lock:
        if sum(j.state not in _FINISHED for j in _jobs.values()) >= 6:
            raise ValueError("已有多个谱图任务，请稍后重试。")
        if len(_jobs) >= 24:
            _forget(next(k for k, j in _jobs.items() if j.state in _FINISHED))
        _jobs[job.key] = job
        try:
            job.thread = Thread(target=job.run, args=(callback,), name="spectrum", daemon=True)
            job.thread.start()
        except Exception:
            _forget(job.key)
            raise
        return job.info()


def has_pending():
    """The caller serializes job admission with changes of the data directory."""
    with _lock:
        return any(job.state not in _FINISHED for job in _jobs.values())


def status(path, root, body):
    scope = (Path(path).resolve(), Path(root).resolve(), body.get("project"), body.get("asset"))
    with _lock:
        job = _jobs.get(body.get("job"))
        if job is None or scope != job.scope:
            raise ValueError("此项目没有该谱图任务，或任务记录已过期。")
        if body["action"] == "job_cancel":
            job.cancel()
        return job.info()


def check(store, root, body, name, content):
    def run(job):
        reply = _compute(job, "check", content, body["kind"], Path(name).suffix.lower(), body.get("mapping"))
        return dict(reply["result"], name=name)
    return _start(store, root, body["project"], None, run)


class _Prepared(Projects):
    """Bind server-generated worker output to one transaction and one source."""
    def __init__(self, store, db, reply, source=None):
        self.path, self.db, self.reply, self.source = store.path, db, reply, source

    @contextmanager
    def connect(self):
        yield self.db

    def _inspect_asset(self, asset):
        if self.source is None:
            key, metadata = self.reply["sha256"], self.reply["result"]
        else:
            key, metadata = self.reply["digest"], self.reply["result"]["metadata"]
        if asset["sha256"] != key:
            raise ValueError("导入内容与解析结果不匹配。")
        return metadata

    def _window_result(self, asset, options):
        if asset != self.source or self.reply["sha256"] != asset["sha256"]:
            raise ValueError("归档原件已更改，请重新打开。")
        result = self.reply["result"]
        return result["params"], result["data"]


def import_text(job, store, body, path, content):
    reply = _compute(job, "import", content, body["kind"], path.suffix.lower(), body.get("mapping"))
    with store.connect() as db:
        pending = _Prepared(store, db, reply)
        item = pending.import_file(body["project"], path.name, body["kind"], content,
                                   body.get("mapping"), body.get("conditions"))
        job.committing()
    return item


def import_files(store, root, body, callback):
    return _start(store, root, body["project"], None, callback)


def _publish(stage, folder, asset, params, owner):
    from itertools import count
    keys = [params["channel"], *params.get("compare", [])]
    suffix = "-".join(str(k+1) for k in keys)
    current = stage.lstat()
    if not os.path.samestat(owner, current):
        raise OSError("staged file replaced")
    for n in count(1):
        target = folder / f"spectrum_{asset['sha256'][:16]}_ch{suffix}_{n}.csv"
        try:
            if os.name == "nt":
                stage.rename(target)  # Windows rejects an existing destination.
            else:
                os.link(stage, target, follow_symlinks=False)
            return target
        except FileExistsError:
            continue


def _window(job, store, root, body):
    project, asset_id, action = body["project"], body["asset"], body["action"]
    asset = store.asset(project, asset_id)
    if (not json.loads(asset["metadata"]).get("large") or body.get("sha256") != asset["sha256"] or
            asset["sha256"] != hashlib.sha256(asset["content"]).hexdigest()):
        raise ValueError("请重新打开并核对已归档的大谱图。")
    options = {k: body[k] for k in ("lo", "hi", "compare", "channel", "budget", "target", "shift", "sha256")
               if k in body}
    folder = Path(root) / "分析结果"
    stage = target = owner = None
    try:
        if action == "export":
            folder.mkdir(parents=True, exist_ok=True)
            stage = folder / ("." + uuid4().hex + ".partial")
            stream = stage.open("xb")
        else:
            stream = io.BytesIO()
        with stream:
            if stage:
                owner = os.fstat(stream.fileno())
            reply = _compute(job, action, asset["content"], asset["kind"], asset["suffix"],
                             asset["mapping"], options, stream if action in ("derive", "export") else None)
            if action in ("preview", "probe"):
                return reply["result"]
            if stage:
                stream.flush()
                owner = os.fstat(stream.fileno())
            else:
                content = stream.getvalue()
        if stage:
            with stage.open("rb") as staged:
                current = os.fstat(staged.fileno())
                if not os.path.samestat(owner, current) or outputs.digest(staged) != reply["digest"]:
                    raise OSError("staged bytes changed")
                owner = current
        job.ensure_active()
        with store.connect() as db:
            pending = _Prepared(store, db, reply, asset)
            # Projects.calculate reserves the write lock before allocating the
            # version. Re-read under that lock before exposing either artifact.
            record = pending.calculate(project, asset_id, "spectrum_window", options)
            if pending.asset(project, asset_id) != asset:
                raise ValueError("保存期间归档数据发生变化。")
            if action == "derive":
                result = large.derive(pending, asset, record, content)
                job.committing()
            else:
                job.committing()
                target = _publish(stage, folder, asset, record["params"], owner)
                output = outputs.register_created(pending, project, "spectrum_csv", target,
                                                  [(record["id"], None)], owner)
                row = db.execute("SELECT sha256 FROM outputs WHERE id=?", (output,)).fetchone()
                if row["sha256"] != reply["digest"]:
                    raise OSError("published bytes changed")
                result = dict(path=str(target), output=output, record=record, points=record["data"]["rows"][0]["点数"])
        return result
    except Exception:
        if target:
            discard_created(target, owner, complete=True)
        raise
    finally:
        if stage:
            discard_created(stage, owner)


def window(store, root, body, *, deliver=None):
    action = body.get("action")
    if action not in ("preview", "probe", "derive", "export") or not body.get("asset"):
        raise ValueError("请选择大谱图操作。")

    def run(job):
        result = _window(job, store, root, body)
        # Deliver only after the transaction and the staged-file cleanup have
        # finished. Neither the calculation worker nor the rollback sees it.
        if action == "export" and deliver is not None:
            try:
                result = deliver(result)
            except Exception as exc:
                raise ValueError("另存区间数据到所选位置失败。内部副本已保留，可从导出历史查看。") from exc
        return result

    return _start(store, root, body["project"], body["asset"], run)
