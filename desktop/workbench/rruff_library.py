"""Local, per-library pointers to user-selected RRUFF originals.

The project store and its backups never contain external paths or research
attachments. Removing an association doesn't change its file on disk.
"""
from __future__ import annotations

from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
import sqlite3
import stat

from .rruff_site import filter_terms, same_record
from .store import now, pack


def normal(path):
    path = Path(path)
    info = path.lstat()
    if (not path.is_absolute() or not stat.S_ISREG(info.st_mode)
            or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise ValueError("请选择原始文件，不能使用链接、目录或设备。")
    return info


def fingerprint(path, maximum):
    before = normal(path)
    if not 0 < before.st_size <= maximum:
        raise ValueError("文件为空或超过允许大小。")
    digest = sha256()
    with Path(path).open("rb") as stream:
        if not os.path.samestat(before,os.fstat(stream.fileno())):
            raise ValueError("文件已变化，请重新选择。")
        for chunk in iter(lambda:stream.read(1024*1024), b""):
            digest.update(chunk)
    after = normal(path)
    if not os.path.samestat(before,after) or (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):
        raise ValueError("读取期间文件已变化。")
    return digest.hexdigest(),before.st_size


_APPLICATION = int.from_bytes(b"CRRF", "big")
_SCHEMA = 1
_LEGACY_FIELDS = {"key", "created", "path", "size", "digest", "identity", "summary"}


def _readonly(path):
    return sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=4)


def _snapshot(path):
    """Copy the last committed index (including WAL) before a schema change.

    The caller holds a RESERVED lock. A separate reader sees the old snapshot,
    while competing writers cannot change the database during this copy.
    """
    from contextlib import closing
    backup = path.with_name(f"{path.name}.v0-{secrets.token_hex(6)}.bak")
    with backup.open("xb"):
        pass
    try:
        with closing(_readonly(path)) as src, closing(sqlite3.connect(backup)) as dst:
            src.backup(dst)
            if dst.execute("PRAGMA quick_check").fetchone() != ("ok",):
                raise ValueError("RRUFF 索引备份校验失败，保留原索引。")
    except Exception:
        backup.unlink(missing_ok=True)
        raise


def _check(path, db, write):
    application = db.execute("PRAGMA application_id").fetchone()[0]
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if application not in (0, _APPLICATION) or version > _SCHEMA:
        raise ValueError("该文件不属于当前版本的 RRUFF 索引，已保留原文件。")
    if application == _APPLICATION and version == _SCHEMA:
        return
    tables = {r[0] for r in db.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
    if (application or version or tables not in (set(), {"files"})
            or db.execute("SELECT 1 FROM sqlite_master WHERE type IN ('view','trigger')").fetchone()
            or tables and {r[1] for r in db.execute("PRAGMA table_info(files)")} != _LEGACY_FIELDS):
        raise ValueError("无法安全升级该参考库索引，未修改文件。")
    if not write:
        return
    if tables:
        _snapshot(path)
    else:
        db.execute("""CREATE TABLE files(
            key TEXT PRIMARY KEY, created TEXT NOT NULL,
            path TEXT NOT NULL, size INTEGER NOT NULL, digest TEXT NOT NULL,
            identity TEXT NOT NULL, summary TEXT NOT NULL,
            UNIQUE(identity,digest))""")
    db.execute("ALTER TABLE files ADD COLUMN record TEXT NOT NULL DEFAULT ''")
    db.execute("ALTER TABLE files ADD COLUMN base_record TEXT NOT NULL DEFAULT ''")
    for key, summary in db.execute("SELECT key,summary FROM files"):
        record = str(json.loads(summary).get("record", "")).upper()
        db.execute("UPDATE files SET record=?,base_record=? WHERE key=?",
                   (record, record.partition("-")[0], key))
    db.execute("CREATE INDEX by_record ON files(record)")
    db.execute("CREATE INDEX by_base_record ON files(base_record)")
    db.execute("CREATE INDEX by_amcsd ON files(json_extract(summary,'$.amcsd'))")
    db.execute(f"PRAGMA application_id={_APPLICATION}")
    db.execute(f"PRAGMA user_version={_SCHEMA}")


@contextmanager
def _db(store, write=False):
    path = Path(store.path).with_suffix(".rruff.sqlite3")
    if not os.path.lexists(path):
        if not write:
            yield None
            return
        path.parent.mkdir(exist_ok=True, parents=True)
    for suffix in ("", "-wal", "-shm", "-journal"):
        part = path.with_name(path.name + suffix)
        if os.path.lexists(part) and normal(part).st_nlink != 1:
            raise ValueError("参考库索引指向共享链接，未修改文件。")
    db = sqlite3.connect(path, timeout=4) if write else _readonly(path)
    try:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA trusted_schema=OFF")
        with db:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            _check(path, db, write)
            yield db
    finally:
        db.close()


def identity(info, *, legacy=False):
    # Do not use content alone as an ID. Identical bytes can be cited in
    # different contexts. Never discard suffixes or orientation here.
    fields=("source","record","name","direction","processing","wavelength","member")
    if not legacy:
        fields+=("dataset","technique","locator")
    return sha256(pack([info.get(k,"") for k in fields]).encode()).hexdigest()


def _matching(db,info):
    # Recognise a pre-upgrade entry only within its recorded dataset. Relinking
    # it must preserve its key and original save time as well as the file.
    for legacy in (False,True):
        row=db.execute("SELECT * FROM files WHERE identity=? AND digest=?",
                       (identity(info,legacy=legacy),info["sha256"])).fetchone()
        if row and (not legacy or identity(_item(row))==identity(info)):
            return row
    return None


def _item(row):
    return dict(json.loads(row["summary"]),key=row["key"],path=row["path"],
                size=row["size"],sha256=row["digest"],savedAt=row["created"])


def register(store, path, info):
    digest, size = info["sha256"], info["size"]
    if fingerprint(path,size)!=(digest,size):
        raise ValueError("文件内容与预览校验值不符，未关联。")
    ident=identity(info)
    summary=pack({k:v for k,v in info.items() if k not in {
        "path","key","savedAt","details","handle","existing","sha256","size","previewPath"}})
    record = str(info.get("record", "")).upper()
    with _db(store,True) as db:
        previous=_matching(db,info)
        if previous:
            ident=previous["identity"]
        db.execute("""INSERT INTO files(key,created,path,size,digest,identity,summary,record,base_record)
            VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(identity,digest) DO UPDATE SET
            path=excluded.path,summary=excluded.summary,size=excluded.size,
            record=excluded.record,base_record=excluded.base_record""",
            (secrets.token_hex(16),now(),str(path),size,digest,ident,summary,record,
             record.partition("-")[0]))
        return _item(db.execute("SELECT * FROM files WHERE identity=? AND digest=?",(ident,digest)).fetchone())


def previously_saved(store,info):
    with _db(store) as db:
        if db is None:
            return None
        row=_matching(db,info)
        if row:
            try:
                if fingerprint(row["path"],row["size"])==(row["digest"],row["size"]):
                    return _item(row)
            except (OSError,ValueError):
                pass
        return None


def browse(store,query,offset,limit,*,cursor=False):
    from .rruff_site import SAMPLE, STRUCTURE
    term=query.casefold()
    matches=filter_terms(query)
    selected=[]
    with _db(store) as db:
        if db is not None:
            exact = SAMPLE.fullmatch(term) or STRUCTURE.fullmatch(term)
            if exact and db.execute("PRAGMA user_version").fetchone()[0] == _SCHEMA:
                if STRUCTURE.fullmatch(term):
                    candidates = db.execute(
                        "SELECT * FROM files WHERE record=? OR json_extract(summary,'$.amcsd')=? "
                        "ORDER BY rowid DESC", (term,term))
                else:
                    column = "base_record" if "-" not in term else "record"
                    candidates = db.execute(
                        f"SELECT * FROM files WHERE {column}=? ORDER BY rowid DESC", (term.upper(),))
            else:
                candidates = db.execute("SELECT * FROM files ORDER BY rowid DESC")
            for row in candidates:
                info=_item(row)
                if exact:
                    rid=info.get("record","").casefold()
                    if not same_record(term,rid) and term != info.get("amcsd"):
                        continue
                else:
                    hay=" ".join(str(info.get(k,"")) for k in (
                        "mineral","record","amcsd","technique","wavelength","direction","processing",
                        "name","member","metadata","dataset")).casefold()
                    if not matches(hay):
                        continue
                if offset:
                    offset-=1
                    continue
                if len(selected)==limit:
                    return dict(items=selected,more=True)
                selected.append(info)
    if cursor:
        return dict(items=selected,more=False,remaining=offset)
    return dict(items=selected,more=False)


def find(store,key):
    if isinstance(key,str) and len(key)==32:
        with _db(store) as db:
            if db is not None:
                row=db.execute("SELECT * FROM files WHERE key=?",(key,)).fetchone()
                if row:
                    return _item(row)
    raise ValueError("当前参考库中没有这份原件。")


def remove(store,key,digest):
    info=find(store,key)
    if info["sha256"]!=digest:
        raise ValueError("选择的版本已变化。")
    with _db(store,True) as db:
        db.execute("DELETE FROM files WHERE key=? AND digest=?",(key,digest))
    return {"removed":True}


def locate(store,key):
    """The API does not accept a filesystem path. Only the local picker can supply one."""
    from server.export_prompt import _PICKER
    import tkinter as tk
    from tkinter import filedialog
    info=find(store,key)
    with _PICKER:
        window=tk.Tk()
        try:
            window.withdraw()
            window.attributes("-topmost",True)
            path=filedialog.askopenfilename(parent=window,title="重新定位 RRUFF 原件",
                                            initialfile=Path(info["path"]).name)
        finally:
            window.destroy()
    if not path:
        return {"cancelled":True}
    if Path(path).suffix.lower()!=Path(info["name"]).suffix.lower():
        raise ValueError("所选文件的扩展名不符。")
    return dict(item=register(store,Path(path),info))
