"""Portable sample-library backups with an explicit data-only format."""
from hashlib import sha256
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile, ZIP_DEFLATED
import json
import re
import sqlite3
import sys

from .store import Projects,pack,now
from core.output import save_version

BASE_TABLES=("projects","assets","results","method_templates","analysis_jobs","analysis_items")
V2_TABLES=BASE_TABLES+("outputs","output_results")
TABLES=V2_TABLES+("tutorials",)


def backup(store, root):
    folder=root/"备份"
    folder.mkdir(parents=True,exist_ok=True)
    path=folder/f"样品库-{uuid4().hex[:12]}.crystalbackup"
    partial=path.with_suffix(".partial")
    counts={}
    try:
        with store.connect() as db, ZipFile(partial,"x",ZIP_DEFLATED) as archive:
            db.execute("BEGIN")
            for table in TABLES:
                count=0
                digest=sha256()
                with archive.open(table+".jsonl","w",force_zip64=True) as stream:
                    for row in db.execute(f"SELECT * FROM {table} ORDER BY rowid"):
                        item=dict(row)
                        if table=="assets":
                            import base64
                            raw=item.pop("content")
                            if sha256(raw).hexdigest()!=item["sha256"]:
                                raise ValueError("样品原件校验失败，已取消备份。")
                            item["content"]=base64.b64encode(raw).decode()
                        line=(pack(item)+"\n").encode()
                        stream.write(line)
                        digest.update(line)
                        count+=1
                counts[table]={"count":count,"sha256":digest.hexdigest()}
            archive.writestr("manifest.json",pack({"schema":3,"created":now(),"tables":counts}))
        partial.rename(path)
    finally:
        partial.unlink(missing_ok=True)
    return {"path":str(path),"counts":counts}


def restore(path, root):
    import base64
    from .app import LABELS
    if path.suffix.lower()!=".crystalbackup":
        raise ValueError("请选择样品库备份文件。")
    target=root/"恢复副本"/uuid4().hex[:12]
    final=target/"项目"/"projects.sqlite3"
    pending=final.with_suffix(".partial")
    with ZipFile(path) as archive:
        if archive.getinfo("manifest.json").file_size>65536:
            raise ValueError("备份清单异常。")
        meta=json.loads(archive.read("manifest.json"))
        if meta.get("schema") not in (1,2,3):
            raise ValueError("不兼容的备份版本。")
        try:
            with Projects(pending).connect() as db:
                db.execute("BEGIN IMMEDIATE")
                for table in {1:BASE_TABLES,2:V2_TABLES,3:TABLES}[meta["schema"]]:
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
                            if set(item)!=set(fields):
                                raise ValueError("备份字段与当前版本不匹配。")
                            for key in ("id","project","asset","job","template","source","result","output"):
                                if key in item and item[key] is not None and not re.fullmatch("[a-f0-9]{32}",item[key]):
                                    raise ValueError("备份标识符无效。")
                            if table=="assets":
                                raw=base64.b64decode(item["content"],validate=True)
                                if len(raw)!=item["size"] or sha256(raw).hexdigest()!=item["sha256"]:
                                    raise ValueError("备份中的样品原件校验失败。")
                                item["content"]=raw
                            if table=="results" and item["operation"] not in LABELS:
                                raise ValueError("备份中有未知分析方法。")
                            if table=="tutorials" and not db.execute(
                                    "SELECT 1 FROM results WHERE id=? AND project=?",
                                    (item["result"], item["project"])).fetchone():
                                raise ValueError("教学进度与项目不一致。")
                            db.execute(sql,item)
                            count+=1
                    if meta["tables"][table]!={"count":count,"sha256":digest.hexdigest()}:
                        raise ValueError(f"备份校验不一致：{table}")
                if db.execute("PRAGMA foreign_key_check").fetchone() or db.execute("PRAGMA integrity_check").fetchone()[0]!="ok":
                    raise ValueError("样品库关联校验失败。")
            pending.rename(final)
        finally:
            pending.unlink(missing_ok=True)
    return {"path":str(target),"counts":meta["tables"]}


def diagnostics(store,root):
    with store.connect() as db:
        counts={t:db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLES}
        integrity=db.execute("PRAGMA quick_check").fetchone()[0]=="ok"
    report={"runtime":sys.version.split()[0],"sqlite":sqlite3.sqlite_version,"counts":counts,
            "integrity":integrity,"frozen":bool(getattr(sys,"frozen",False)),
            "libraries":{f:(root/f).is_dir() for f in ("RRUFF数据包","参考谱库","晶体结构")}}
    folder=root/"诊断"
    folder.mkdir(parents=True,exist_ok=True)
    return {"path":str(save_version(folder/"诊断.json",pack(report).encode()))}
