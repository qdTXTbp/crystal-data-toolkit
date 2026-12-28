"""Machine-local component work and durable, source-bound GSAS-II review.

Only archived results travel with a backup. Pending jobs contain no executable
paths. Job and result state move atomically at the user's review boundary.
"""
from concurrent.futures import CancelledError
from hashlib import sha256
import base64
import json
import os
import threading
from uuid import uuid4

from . import analysis
from .store import now, pack, input_record

_LIVE = {}
_LOCK = threading.RLock()
_COMPONENTS = {}
_RUNNING = ("queued", "running", "cancelling")
_ONE = threading.BoundedSemaphore(1)


def init(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS local_research_jobs(
      id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
      asset TEXT NOT NULL REFERENCES assets(id) ON DELETE CASCADE,
      created TEXT NOT NULL, updated TEXT NOT NULL, owner INTEGER NOT NULL,
      status TEXT NOT NULL, percent INTEGER NOT NULL, message TEXT NOT NULL,
      spec TEXT NOT NULL, snapshot TEXT NOT NULL, retry_of TEXT,
      payload TEXT, digest TEXT, result TEXT
    );
    CREATE INDEX IF NOT EXISTS local_jobs_asset ON local_research_jobs(project,asset,updated);
    """)


def _spawn(key, task):
    cancel = threading.Event()
    def run():
        try:
            task(cancel)
        finally:
            with _LOCK:
                _LIVE.pop(key, None)
    with _LOCK:
        _LIVE[key] = cancel
        try:
            threading.Thread(target=run, daemon=True, name="crystal-research").start()
        except BaseException:
            _LIVE.pop(key, None)
            raise


def _message(exc):
    if isinstance(exc, (ValueError, LookupError)) and str(exc):
        return str(exc)[:500]
    if isinstance(exc, TimeoutError):
        return "本机计算超过时限，请检查数据规模与精修步骤。"
    if isinstance(exc, OSError):
        return "无法读写本机任务目录。请检查剩余空间和访问权限。"
    return "本机计算未完成，请检查组件及输入后重试。"


def component(manager, body):
    if (body.get("id", "gsas") != "gsas" or
            set(body) - {"id", "action", "candidate", "confirmed", "job"}):
        raise ValueError("仅支持清单内的组件，来源与安装命令由工作台管理。")
    action = body.get("action", "status")
    scope = str(manager.root)
    if action == "status":
        out = manager.status()
        with _LOCK:
            active = _COMPONENTS.get(scope, {})
            if active.get("status") in _RUNNING:
                out["job"] = active.copy()
        return out
    with _LOCK:
        old = _COMPONENTS.get(scope, {})
        if action in ("progress", "cancel"):
            if not old or old["id"] != body.get("job"):
                raise ValueError("未找到本机安装任务，请重新检测组件。")
            if action == "cancel" and old["status"] in _RUNNING:
                _LIVE[old["id"]].set()
                old.update(status="cancelling", message="等待组件安全停止…")
            return old.copy()
        if action not in ("install", "link", "unlink", "rollback", "check", "remove"):
            raise ValueError("未知组件操作。")
        if action != "check" and body.get("confirmed") is not True:
            raise ValueError("请先核对组件来源、许可和操作范围。")
        if old.get("status") in _RUNNING:
            raise ValueError("已有组件任务正在运行。")
        if not _ONE.acquire(False):
            raise ValueError("当前有本机计算正在使用组件，请等待任务结束。")
        slot = dict(id=uuid4().hex, status="queued", percent=0, message="正在准备组件", action=action)
        _COMPONENTS[scope] = slot
        def work(cancel):
            def progress(percent, message):
                with _LOCK:
                    if not cancel.is_set():
                        slot.update(percent=int(percent), message=message, status="running")
            try:
                result = manager.run(action, candidate=body.get("candidate", ""),
                                     confirmed=body.get("confirmed") is True, cancel=cancel, progress=progress)
                default = {"unlink": "组件已解除关联", "remove": "已卸载工作台管理的副本"}.get(action, "组件已通过自检")
                with _LOCK:
                    slot.update(status="done", percent=100, message=(result or {}).get("cleanup_warning") or default)
            except (InterruptedError, CancelledError):
                with _LOCK:
                    slot.update(status="cancelled", message="组件任务已取消")
            except Exception as exc:
                with _LOCK:
                    slot.update(status="failed", message=_message(exc))
            finally:
                _ONE.release()
        try:
            _spawn(slot["id"], work)
        except Exception:
            _ONE.release()
            _COMPONENTS.pop(scope, None)
            raise
        return slot.copy()


def _bound(store, project, asset_id, spec):
    if not isinstance(spec, dict) or not isinstance(spec.get("phases"), list) or not 1 <= len(spec["phases"]) <= 8:
        raise ValueError("请在当前样品内选择 1–8 个物相 CIF。")
    if any(not isinstance(x, str) for x in spec["phases"]) or len(set(spec["phases"])) != len(spec["phases"]):
        raise ValueError("请使用不同的物相文件。")
    source = store.asset(project, asset_id)
    phases = [store.asset(project, x) for x in spec["phases"]]
    if source["kind"] != "xrd" or any(p["kind"] != "structure" for p in phases):
        raise ValueError("需要实测 XRD 谱与结构 CIF。")
    return source, phases, [input_record(x) for x in [source,*phases]]


def _brief(row):
    return {k:row[k] for k in ("id","project","asset","created","updated","status","percent","message","result","retry_of")}


def _owner_alive(pid, started):
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD,wintypes.BOOL,wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    handle = kernel.OpenProcess(0x101000, False, pid)
    if not handle:
        return ctypes.get_last_error() != 87
    try:
        if kernel.WaitForSingleObject(wintypes.HANDLE(handle),0) == 0:
            return False
        # A recycled PID is not the worker that started the old job.
        from datetime import datetime
        times = [ctypes.c_ulonglong() for _ in range(4)]
        if kernel.GetProcessTimes(wintypes.HANDLE(handle), *(ctypes.byref(t) for t in times)):
            created = times[0].value / 1e7 - 11644473600
            if created > datetime.fromisoformat(started).timestamp() + 1:
                return False
        return True
    finally:
        kernel.CloseHandle(wintypes.HANDLE(handle))


def _recover(db, project, asset):
    for row in db.execute("""SELECT id, owner, created FROM local_research_jobs
                             WHERE project=? AND asset=? AND status IN ('queued','running','cancelling')""",(project,asset)):
        if row["id"] in _LIVE or row["owner"] != os.getpid() and _owner_alive(row["owner"],row["created"]):
            continue
        db.execute("""UPDATE local_research_jobs SET status='interrupted',message=?,updated=?
                      WHERE id=? AND status IN ('queued','running','cancelling')""",
                   ("上次计算中断，未归档。请核对参数后重试。", now(), row["id"]))


def _worker(store, manager, job, project, asset, spec, snapshot, cancel):
    from . import gsas_refine
    def update(state, percent, message, payload=None, checksum=None):
        with store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT status FROM local_research_jobs WHERE id=?", (job,)).fetchone()
            if not row or row["status"] not in _RUNNING:
                cancel.set()
                return
            if cancel.is_set() or row["status"] == "cancelling":
                cancel.set()
                if state == "running":
                    return
                state, message, payload, checksum = "cancelled", "精修已停止，未归档。", None, None
            db.execute("""UPDATE local_research_jobs SET status=?,percent=?,message=?,updated=?,payload=?,digest=?
                       WHERE id=?""",(state,int(percent),message,now(),payload,checksum,job))
    try:
        update("running", 0, "正在核对本机精修组件")
        if cancel.is_set():
            raise CancelledError()
        source, phases, inputs = _bound(store, project, asset, spec)
        if inputs != snapshot:
            update("stale", 0, "原件或测量条件已变，请重新选择。")
            return
        with manager.computation() as runtime:
            if cancel.is_set():
                raise CancelledError()
            params, data = gsas_refine.run(source,phases,spec,python=runtime["python"],gsas_root=runtime["root"],
                scratch=manager.root/"scratch",cancel=cancel,progress=lambda p,m:update("running",p,m))
        if cancel.is_set():
            raise CancelledError()
        if _bound(store,project,asset,spec)[2] != snapshot:
            update("stale", 0, "精修过程中原件或条件已变，结果未归档。")
            return
        payload = pack(dict(params=params, data=data))
        digest = sha256((job+pack(snapshot)+payload).encode()).hexdigest()
        update("review",100,"计算完成，请复核再归档。",payload,digest)
    except (InterruptedError, CancelledError):
        update("cancelled",0,"精修已停止，未归档。")
    except Exception as exc:
        update("failed",0,_message(exc))
    finally:
        _ONE.release()


def start(store, manager, body, *, retry_of=None):
    from . import gsas_refine
    if set(body)-{"project","asset","options"}:
        raise ValueError("精修任务只能指定样品、实测原件和受支持的参数。")
    project, asset = body.get("project"),body.get("asset")
    spec = body.get("options")
    if not isinstance(project,str) or not isinstance(asset,str) or not isinstance(spec,dict):
        raise ValueError("请选择当前样品和实测谱，并核对精修选项。")
    if set(spec)-gsas_refine._ALLOWED or len(pack(spec))>100000:
        raise ValueError("精修参数不受支持。不能指定本机程序、路径或脚本。")
    source, phases, inputs = _bound(store, project, asset, spec)
    if not manager.status()["ready"]:
        raise ValueError("请先安装或关联 GSAS-II 并通过自检。")
    job, created = uuid4().hex, now()
    with _LOCK:
        if not _ONE.acquire(False):
            raise ValueError("本机组件正在使用中，请稍后重试。")
        try:
            with store.connect() as db:
                db.execute("BEGIN IMMEDIATE")
                _recover(db,project,asset)
                if db.execute("""SELECT 1 FROM local_research_jobs WHERE project=? AND asset=?
                         AND status IN ('queued','running','cancelling','review')""",(project,asset)).fetchone():
                    raise ValueError("此谱还有待复核或运行中的精修，请先处理已有任务。")
                db.execute("""INSERT INTO local_research_jobs
                     (id,project,asset,created,updated,owner,status,percent,message,spec,snapshot,retry_of)
                     VALUES(?,?,?,?,?,?,'queued',0,?,?,?,?)""",
                     (job,project,asset,created,created,os.getpid(),"准备精修",pack(spec),pack(inputs),retry_of))
                brief = _brief(db.execute("SELECT * FROM local_research_jobs WHERE id=?", (job,)).fetchone())
            _spawn(job, lambda cancel:_worker(store,manager,job,project,asset,spec,inputs,cancel))
        except Exception:
            _ONE.release()
            raise
    return brief


def _review(row):
    if row["status"]!="review" or not row["payload"]:
        raise ValueError("该任务没有待复核的结果。")
    if sha256((row["id"]+row["snapshot"]+row["payload"]).encode()).hexdigest()!=row["digest"]:
        raise ValueError("精修结果校验失败，请放弃此任务并重新计算。")
    return json.loads(row["payload"])


def _archive(store, db, row, digest):
    if row["status"] == "done" and row["result"] and row["digest"] == digest:
        return _brief(row)
    saved = _review(row)
    if not digest or digest != row["digest"]:
        raise ValueError("精修版本与预览不符，请重新核对。")
    inputs = json.loads(row["snapshot"])
    for item in inputs:
        raw = db.execute("SELECT * FROM assets WHERE id=? AND project=?", (item["id"],row["project"])).fetchone()
        if not raw or input_record(dict(raw)) != item:
            db.execute("""UPDATE local_research_jobs SET status='stale',updated=?,message=?,payload=NULL
                          WHERE id=?""",(now(),"原件或测量条件已变，不能归档。",row["id"]))
            return _brief(db.execute("SELECT * FROM local_research_jobs WHERE id=?",(row["id"],)).fetchone())
    params = saved["params"]
    data = pack(saved["data"])
    params["provenance"] = dict(inputs=inputs,parent=None,method="gsas_refine",revision="gsas-local-1",
        reference_library=None,output_sha256=sha256(data.encode()).hexdigest(),
        job=row["id"],retry_of=row["retry_of"],review_sha256=digest)
    result = dict(id=uuid4().hex,project=row["project"],asset=row["asset"],operation="gsas_refine",
                  params=pack(params),data=data,engine=analysis.legacy._MANUAL_VERSION,created=now())
    store.insert_result(db,result,params)
    db.execute("""UPDATE local_research_jobs SET status='done',result=?,message=?,updated=?,payload=NULL
                  WHERE id=?""",(result["id"],"已归档",now(),row["id"]))
    return _brief(db.execute("SELECT * FROM local_research_jobs WHERE id=?",(row["id"],)).fetchone())


def handle(store, manager, body):
    action = body.get("action")
    project, asset = body.get("project"),body.get("asset")
    if (not isinstance(project,str) or not isinstance(asset,str)
            or set(body)-{"action","id","project","asset","review_sha256"}):
        raise ValueError("请在当前样品的实测谱中打开任务。")
    with _LOCK, store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        _recover(db,project,asset)
        if action == "list":
            return {"jobs":[_brief(row) for row in db.execute("""SELECT * FROM local_research_jobs
                WHERE project=? AND asset=? ORDER BY rowid DESC LIMIT 20""",(project,asset))]}
        key = body.get("id")
        if not isinstance(key, str) or len(key)!=32:
            raise ValueError("任务编号无效。")
        row = db.execute("""SELECT * FROM local_research_jobs WHERE id=? AND project=? AND asset=?""",
                         (key,project,asset)).fetchone()
        if not row:
            raise ValueError("此样品和实测谱下没有该任务。")
        if action=="status":
            return _brief(row)
        if action=="cancel":
            if row["status"] in _RUNNING:
                db.execute("UPDATE local_research_jobs SET status='cancelling',message=?,updated=? WHERE id=?",
                           ("正在等待计算进程退出…",now(),key))
                if key in _LIVE:
                    _LIVE[key].set()
            return _brief(db.execute("SELECT * FROM local_research_jobs WHERE id=?",(key,)).fetchone())
        if action=="discard":
            if row["status"]!="review":
                raise ValueError("只能放弃尚未归档的结果。")
            db.execute("""UPDATE local_research_jobs SET status='discarded',message=?,updated=?,payload=NULL
                          WHERE id=?""",("已放弃本次结果",now(),key))
            return _brief(db.execute("SELECT * FROM local_research_jobs WHERE id=?",(key,)).fetchone())
        if action=="archive":
            return _archive(store,db,row,body.get("review_sha256"))
        if action=="retry" and row["status"] not in ("failed","interrupted","cancelled"):
            raise ValueError("仅能重试失败、中断或已取消的任务。")
        spec = json.loads(row["spec"])
    if action=="retry":
        if _bound(store,project,asset,spec)[2] != json.loads(row["snapshot"]):
            raise ValueError("原件已改变，请使用新的输入启动任务。")
        return start(store,manager,dict(project=project,asset=asset,options=spec),retry_of=key)
    if action=="review":
        from .publication import render,style
        from .result_tables import matrix
        saved = _review(row)
        if _bound(store,project,asset,spec)[2] != json.loads(row["snapshot"]):
            with store.connect() as db:
                db.execute("""UPDATE local_research_jobs SET status='stale',updated=?,message=?,payload=NULL
                          WHERE id=? AND status='review'""",(now(),"复核前原件或测量条件已变。",key))
            raise ValueError("精修输入已经改变，请重新计算。")
        data = saved["data"]
        head, values = matrix(data)
        preview = render(data, head, values, style({"width":165}), True)["figure.png"]
        return {**_brief(row), "review_sha256":row["digest"], "figure":base64.b64encode(preview).decode(),
                "summary":data["summary"], "warnings":data["warnings"], "metrics":data["metrics"],
                "refinement":data["refinement"], "params":saved["params"], "rows":data["rows"]}
    raise ValueError("请从任务中心选择支持的操作。")
