"""One bounded local export per library. Credentials, filenames and destinations are never options."""
from collections import OrderedDict
from threading import RLock,Thread
from uuid import uuid4

_jobs=OrderedDict()
_lock=RLock()
_TERMINAL=("done","cancelled","failed")


class Cancelled(Exception):
    pass


class Job:
    def __init__(self,store,body):
        self.library=str(store.path.resolve())
        self.project=body["project"]
        self.key=uuid4().hex
        self.info=dict(job=self.key,status="queued",completed=0,total=0,message="等待导出")

    def update(self,message,completed=None,total=None,*,commit=False):
        with _lock:
            if self.info["status"]=="cancelling":
                raise Cancelled()
            self.info.update(status="committing" if commit else "running",message=message)
            if completed is not None:
                self.info["completed"]=completed
            if total is not None:
                self.info["total"]=total

    def run(self,store,body,folder,deliver=None,reviewed=None):
        from .workflow_groups import snapshot,report
        try:
            self.update("核对归档记录")
            group=snapshot(store,body)
            completed = {}
            def publish(path, key):
                delivered = reviewed({"path": str(path), "output": key})
                completed.update(delivered)
                return getattr(delivered, "rollback", None)
            result=report(store,group,{**body,"action":"export"},folder,self.update,
                          **({"before_commit":publish} if reviewed is not None else {}))
            result.update(completed)
            # The archive and its history entry are now committed. A failed
            # external copy cannot undo them or turn into a cancelled export.
            if deliver is not None:
                try:
                    result=deliver(result)
                except Exception as exc:
                    raise ValueError("另存报告到所选位置失败。内部副本已保留，可从导出历史查看。") from exc
            final=dict(status="done",message="已导出",result=result)
        except Cancelled:
            final=dict(status="cancelled",message="已取消，未生成输出")
        except Exception as e:
            final=dict(status="failed",message=str(e) if isinstance(e,(ValueError,LookupError))
                       else "导出失败，请检查磁盘空间、文件权限及本机字体。")
        with _lock:
            self.info.update(final)


def handle(store,body,folder,*,deliver=None,reviewed=None):
    action=body["action"]
    library=str(store.path.resolve())
    with _lock:
        if action=="export_start":
            if not isinstance(body.get("token"),str) or not body["token"]:
                raise ValueError("请先预览当前报告。")
            if any(v.library==library and v.info["status"] not in _TERMINAL for v in _jobs.values()):
                raise ValueError("该样品库已有报告正在导出，请等待完成。")
            completed=[k for k,v in _jobs.items() if v.info["status"] in _TERMINAL]
            for k in completed[:-12]:
                del _jobs[k]
            job=Job(store,body)
            _jobs[job.key]=job
            try:
                args=(store,body,folder) if deliver is None else (store,body,folder,deliver)
                if reviewed is not None:
                    args=(store,body,folder,None,reviewed)
                Thread(target=job.run,args=args,name="report-export",daemon=True).start()
            except Exception:
                del _jobs[job.key]
                raise
        else:
            job=_jobs.get(body.get("job"))
            if not job or job.project!=body["project"] or job.library!=library:
                raise ValueError("当前样品下没有该导出任务，请检查输出历史。")
            if action=="export_cancel" and job.info["status"] in ("running","queued"):
                job.info.update(status="cancelling",message="正在停止，等待当前文件处理完毕")
        return dict(job.info)
