"""Portable sample-library backups with an explicit data-only format."""
from contextlib import contextmanager, suppress
from hashlib import sha256
from pathlib import Path
from uuid import uuid4
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED
import json
import os
import re
import sqlite3
import stat
import sys

from .store import Projects,pack,now
from core.output import discard_created, save_version

BASE_TABLES=("projects","assets","results","method_templates","analysis_jobs","analysis_items")
V2_TABLES=BASE_TABLES+("outputs","output_results")
V3_TABLES=V2_TABLES+("tutorials",)
V4_TABLES=V3_TABLES+("peak_library",)
V5_TABLES=V4_TABLES+("learning",)
V6_TABLES=V5_TABLES+("gem_library",)
V7_TABLES=V6_TABLES+("workflow_templates","workflow_runs")
TABLES=V7_TABLES+("workflow_groups",)


def encode_row(table,row):
    item=dict(row)
    if table=="assets":
        import base64
        raw=item.pop("content")
        if len(raw)!=item["size"] or sha256(raw).hexdigest()!=item["sha256"]:
            raise ValueError("样品原件校验失败，已取消备份。")
        item["content"]=base64.b64encode(raw).decode()
    return (pack(item)+"\n").encode()


@contextmanager
def new_bundle(path):
    """Publish a new ZIP without adopting a pre-existing partial or final file."""
    if path.exists() or path.is_symlink():
        raise FileExistsError(path)
    pending=path.with_suffix(".partial")
    owner=None
    complete=False
    try:
        with pending.open("xb") as stream:
            owner=os.fstat(stream.fileno())
            with ZipFile(stream,"w",ZIP_DEFLATED) as bundle:
                yield bundle
            stream.flush()
            size=os.fstat(stream.fileno()).st_size
        current=pending.lstat()
        if not stat.S_ISREG(current.st_mode) or not os.path.samestat(owner,current) or current.st_size!=size:
            owner=None
            raise OSError("备份临时文件已变化，已停止发布。")
        owner=current
        complete=True
        if os.name=="nt":
            pending.rename(path)  # Windows rejects an existing destination atomically.
            owner=None
        else:
            os.link(pending,path,follow_symlinks=False)
    finally:
        discard_created(pending,owner,complete=complete)


def backup(store, root, *, target=None):
    path = target or root/"备份"/f"样品库-{uuid4().hex[:12]}.crystalbackup"
    path.parent.mkdir(parents=True, exist_ok=True)
    counts={}
    with new_bundle(path) as archive:
        with store.connect() as db:
            db.execute("BEGIN")
            for table in TABLES:
                count=0
                digest=sha256()
                with archive.open(table+".jsonl","w",force_zip64=True) as stream:
                    for row in db.execute(f"SELECT * FROM {table} ORDER BY rowid"):
                        line=encode_row(table,row)
                        stream.write(line)
                        digest.update(line)
                        count+=1
                counts[table]={"count":count,"sha256":digest.hexdigest()}
            archive.writestr("manifest.json",pack({"schema":8,"created":now(),"tables":counts}))
    return {"path":str(path),"counts":counts}


def restore(path, root):
    if path.suffix.lower()!=".crystalbackup":
        raise ValueError("请选择样品库备份文件。")
    target=root/"恢复副本"/uuid4().hex[:12]
    target.mkdir(parents=True)
    try:
        with ZipFile(path) as archive:
            return restore_data(archive,target)
    except (BadZipFile,KeyError,TypeError,sqlite3.IntegrityError) as exc:
        raise ValueError("样品库备份内容缺失、损坏或关联无效，请重新选择备份。") from exc
    finally:
        # Only remove empty directories reserved for this attempt.
        for folder in (target/"项目",target):
            with suppress(OSError):
                folder.rmdir()


def restore_data(archive,target):
    import base64
    from .app import LABELS
    from .research import METHODS
    final=target/"项目"/"projects.sqlite3"
    pending=final.with_suffix(".partial")
    names=archive.namelist()
    if (len(set(names))!=len(names) or "manifest.json" not in names or
            archive.getinfo("manifest.json").file_size>65536):
        raise ValueError("备份清单异常。")
    meta=json.loads(archive.read("manifest.json"))
    schemas=(BASE_TABLES,V2_TABLES,V3_TABLES,V4_TABLES,V5_TABLES,V6_TABLES,V7_TABLES,TABLES)
    if (not isinstance(meta,dict) or type(meta.get("schema")) is not int or
            not 1<=meta["schema"]<=len(schemas)):
        raise ValueError("不兼容的备份版本。")
    tables=schemas[meta["schema"]-1]
    if (not isinstance(meta.get("tables"),dict) or
            any(t not in meta["tables"] or t+".jsonl" not in names for t in tables)):
        raise ValueError("样品库备份缺少数据表或校验记录。")
    final.parent.mkdir(parents=True,exist_ok=True)
    if final.exists() or final.is_symlink():
        raise ValueError("恢复目标已有项目库，已停止恢复。")
    pending.touch(exist_ok=False)
    try:
        with Projects(pending).connect() as db:
            db.execute("BEGIN IMMEDIATE")
            for table in tables:
                fields=[row[1] for row in db.execute(f"PRAGMA table_info({table})")]
                sql=f"INSERT INTO {table} VALUES("+",".join(":"+k for k in fields)+")"
                digest=sha256()
                count=0
                with archive.open(table+".jsonl") as stream:
                    while line:=stream.readline(96*1024*1024):
                        if not line.endswith(b"\n"):
                            raise ValueError("备份行不完整或过大。")
                        digest.update(line)
                        item=json.loads(line)
                        if not isinstance(item,dict) or set(item)!=set(fields):
                            raise ValueError("备份字段与当前版本不匹配。")
                        for key in ("id","project","asset","job","template","source","result","output"):
                            if key in item and item[key] is not None and not re.fullmatch("[a-f0-9]{32}",item[key]):
                                raise ValueError("备份标识符无效。")
                        if table=="assets":
                            raw=base64.b64decode(item["content"],validate=True)
                            if len(raw)!=item["size"] or sha256(raw).hexdigest()!=item["sha256"]:
                                raise ValueError("备份中的样品原件校验失败。")
                            item["content"]=raw
                        if table=="learning":
                            from .lessons import BY_KEY
                            lab=BY_KEY.get(item["lesson"])
                            if (not lab or not db.execute("SELECT 1 FROM tutorials WHERE project=? AND kind=?",
                                               (item["project"],lab["kind"])).fetchone() or
                                item["passed"] not in (0,1) or not isinstance(item["updated"],str) or
                                not db.execute("SELECT 1 FROM assets WHERE id=? AND project=?",
                                               (item["asset"],item["project"])).fetchone() or
                                (not item["result"] and item["passed"]) or
                                (item["result"] and not db.execute("SELECT 1 FROM results WHERE id=? AND project=?",
                                               (item["result"],item["project"])).fetchone())):
                                raise ValueError("学习记录与教学项目不一致。")
                        if table in ("peak_library","gem_library"):
                            from .reference_store import check_row
                            check_row(item, gem=table=="gem_library")
                        if table=="results" and item["operation"] not in LABELS:
                            raise ValueError("备份中有未知分析方法。")
                        if table=="results" and item["operation"]=="gsas_refine":
                            from .gsas_refine import verify_archived
                            verify_archived(db,item)
                        if table=="results" and item["operation"] in METHODS:
                            from .research_records import verify_archived as verify_research
                            verify_research(db,item)
                        if table=="workflow_templates":
                            from .workflows import template
                            template(item)
                        if table=="tutorials" and not db.execute(
                                "SELECT 1 FROM results WHERE id=? AND project=?",
                                (item["result"], item["project"])).fetchone():
                            raise ValueError("教学进度与项目不一致。")
                        db.execute(sql,item)
                        if table=="workflow_runs":
                            from .workflows import read, verify_state
                            verify_state(db,read(db,item["project"],item["id"]),restoring=True)
                        count+=1
                if meta["tables"][table]!={"count":count,"sha256":digest.hexdigest()}:
                    raise ValueError(f"备份校验不一致：{table}")
            from .acquisition_receipts import verify_archive as verify_receipts
            verify_receipts(db)
            if meta["schema"]>=8:
                from .workflow_groups import verify_groups
                verify_groups(db)
                from .workflow_quantitation import verify_archive
                verify_archive(db)
            if db.execute("PRAGMA foreign_key_check").fetchone() or db.execute("PRAGMA integrity_check").fetchone()[0]!="ok":
                raise ValueError("样品库关联校验失败。")
        pending.rename(final)
    finally:
        pending.unlink(missing_ok=True)
    return {"path":str(target),"counts":meta["tables"]}


def diagnostics(store,root,*,target=None):
    with store.connect() as db:
        counts={t:db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLES}
        integrity=db.execute("PRAGMA quick_check").fetchone()[0]=="ok"
    report={"runtime":sys.version.split()[0],"sqlite":sqlite3.sqlite_version,"counts":counts,
            "integrity":integrity,"frozen":bool(getattr(sys,"frozen",False)),
            "libraries":{f:(root/f).is_dir() for f in ("RRUFF数据包","参考谱库","晶体结构")}}
    path = target or root/"诊断"/"诊断.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    return {"path":str(save_version(path,pack(report).encode()))}
