"""Local, content-addressed recovery points and project-package operations."""
from contextlib import closing,contextmanager
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory, TemporaryFile
from threading import Lock
from uuid import uuid4
from zipfile import ZipFile,ZIP_STORED
import zlib

from . import project_package as package
from .outputs import valid_filename
from .project_package import require
from .store import now,pack,Projects,_schema_lock

_busy=Lock()
KEEP=12


@contextmanager
def vault(root):
    folder=root/"备份"/"增量"
    folder.mkdir(exist_ok=True,parents=True)
    with closing(sqlite3.connect(folder/"recovery.sqlite3",timeout=15)) as db,db:
        db.row_factory=sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript("""
          CREATE TABLE IF NOT EXISTS preferences(key TEXT PRIMARY KEY,value TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS blocks(hash TEXT PRIMARY KEY, size INTEGER NOT NULL, compressed BLOB NOT NULL);
          CREATE TABLE IF NOT EXISTS points(id TEXT PRIMARY KEY, created TEXT NOT NULL, automatic INTEGER NOT NULL,
              summary TEXT NOT NULL, fingerprint TEXT NOT NULL, checksum TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS entries(point TEXT NOT NULL REFERENCES points(id) ON DELETE CASCADE,
              name TEXT NOT NULL, ordinal INTEGER NOT NULL, hash TEXT REFERENCES blocks(hash),
              PRIMARY KEY(point,name,ordinal));
          CREATE INDEX IF NOT EXISTS by_hash ON entries(hash);
        """)
        yield db


def enabled(db):
    return not db.execute("SELECT 1 FROM preferences WHERE key='automatic' AND value='off'").fetchone()


def unpack_block(row):
    require(row and type(row["size"]) is int and 0<row["size"]<=package.CHUNK
            and isinstance(row["compressed"],bytes),"快照数据块缺失。")
    inflater=zlib.decompressobj()
    raw=inflater.decompress(row["compressed"],row["size"]+1)
    require(inflater.eof and not inflater.unused_data and len(raw)==row["size"]
            and sha256(raw).hexdigest()==row["hash"],"快照数据块已损坏。")
    return raw


def mark(h,name,number,key):
    h.update(pack([name,number,key]).encode())


class Incremental:
    """Each SQL row starts on a block boundary so insertions leave other records reusable."""
    def __init__(self,db,point):
        self.db=db
        self.id=point
        self.digest=sha256()
        self.added=self.shared=self.logical=0

    @contextmanager
    def open(self,name,mode,force_zip64=True):
        self.name=name
        self.count=0
        self.entry(None)  # Empty tables also have a file in the portable format.
        yield self

    def entry(self,key):
        self.db.execute("INSERT INTO entries VALUES(?,?,?,?)",(self.id,self.name,self.count,key))
        mark(self.digest,self.name,self.count,key)
        self.count+=1

    def write(self,raw):
        self.logical+=len(raw)
        for start in range(0,len(raw),package.CHUNK):
            chunk=raw[start:start+package.CHUNK]
            key=sha256(chunk).hexdigest()
            row=self.db.execute("SELECT * FROM blocks WHERE hash=?",(key,)).fetchone()
            if row:
                unpack_block(row)
                self.shared+=len(chunk)
            else:
                self.db.execute("INSERT INTO blocks VALUES(?,?,?)",(key,len(chunk),zlib.compress(chunk,3)))
                self.added+=len(chunk)
            self.entry(key)


def current_hint(path):
    """Read only IDs and counts. A damaged live DB must not block recovery from the vault."""
    info=dict(drafts=0,recent=None,unreadable=False)
    if not path.is_file():
        return info
    try:
        # A new SQLite file exists between connect() and the schema commit.
        # Wait for that transaction before declaring the project damaged.
        with _schema_lock, closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True,timeout=2)) as db:
            db.execute("SELECT id FROM projects LIMIT 1").fetchone()
            for alias,suffix,table in (("layouts",".layout","layouts"),("drafts",".drafts","sheets")):
                aux=Path(str(path)+suffix)
                if not aux.is_file():
                    continue
                db.execute("ATTACH DATABASE ? AS "+alias,(aux.resolve().as_uri()+"?mode=ro",))
                sql=f" FROM {alias}.{table} t JOIN projects p ON p.id=t.project "
                if alias=="drafts":
                    info["drafts"]=db.execute("SELECT count(*)"+sql).fetchone()[0]
                fields="p.id,p.name,t.asset" if alias=="drafts" else "p.id,p.name,NULL"
                row=db.execute("SELECT "+fields+sql+" ORDER BY t.rowid DESC LIMIT 1").fetchone()
                if row:
                    info["recent"]=dict(id=row[0],name=row[1],draft=row[2])
    except sqlite3.Error:
        info["unreadable"]=True
    return info


def point_info(row):
    # The summary is not used to recover data. Isolate a bad summary so that
    # independent blocks and other recovery points remain available.
    info=dict(id=row["id"],created=row["created"],automatic=bool(row["automatic"]))
    try:
        summary=json.loads(row["summary"])
        keys=("logical","added","shared","unavailable")
        counts=summary["counts"]
        numbers=[summary[k] for k in keys]+[counts[k] for k in ("projects","assets","results","outputs","drafts")]
        if "presets" in counts:
            numbers.append(counts["presets"])
        if not all(type(n) is int and n>=0 for n in numbers):
            raise ValueError
        return dict(info,counts=counts,**{k:summary[k] for k in keys})
    except (ValueError,TypeError,KeyError,RecursionError):
        return dict(info,summary_unreadable=True)


def catalog(root,path):
    hint=current_hint(path)
    state=dict(retention=KEEP,folder=str(root/"备份"/"增量"),**hint)
    try:
        with vault(root) as db:
            points=[point_info(r) for r in db.execute("SELECT * FROM points ORDER BY rowid DESC")]
            total=db.execute("SELECT coalesce(sum(length(compressed)),0) FROM blocks").fetchone()[0]
            return dict(state,points=points,automatic=enabled(db),compressed=total)
    except (sqlite3.Error,OSError):
        # Let the desktop offer an independent .crystalproject even when the
        # incremental database is inaccessible. Never recreate or rename it.
        return dict(state,points=[],automatic=False,compressed=0,vault_unreadable=True,
                    live_unreadable=hint["unreadable"],unreadable=True)


def fingerprint(path,root):
    h=sha256()
    h.update(str(path.resolve()).encode())
    for ext in ("","-wal",".drafts",".drafts-wal",".layout",".layout-wal"):
        file=Path(str(path)+ext)
        if file.is_file():
            st=file.stat()
            h.update(pack([ext,st.st_size,st.st_mtime_ns]).encode())
    folder=root/"分析结果"
    if folder.is_dir():
        for file in sorted(folder.iterdir()):
            if valid_filename(file.name):
                st=file.lstat()
                h.update(pack([file.name,st.st_size,st.st_mtime_ns]).encode())
    for domain,file in package.preset_files(root):
        st=file.stat()
        h.update(pack([domain,file.name,st.st_size,st.st_mtime_ns]).encode())
    return h.hexdigest()


def snapshot(root,path,automatic):
    with vault(root) as db:
        db.execute("BEGIN IMMEDIATE")
        if automatic:
            if not enabled(db) or not path.is_file():
                return dict(skipped=True)
            previous=db.execute("SELECT fingerprint FROM points ORDER BY rowid DESC LIMIT 1").fetchone()
            if previous and previous[0]==fingerprint(path,root):
                return dict(skipped=True)
        store=Projects(path)
        stamp=fingerprint(path,root)
        point=uuid4().hex
        db.execute("INSERT INTO points VALUES(?,?,?,?,?,?)",(point,now(),int(automatic),"{}",stamp,""))
        sink=Incremental(db,point)
        desc=package.build(store,root,sink,automatic=True)
        summary=dict(counts=desc["counts"],unavailable=desc["unavailable"],
                     logical=sink.logical,added=sink.added,shared=sink.shared)
        if automatic and not desc["projects"] and not any(desc["counts"].values()):
            db.rollback()
            return dict(skipped=True)
        db.execute("UPDATE points SET summary=?,checksum=? WHERE id=?",
                   (pack(summary),sink.digest.hexdigest(),point))
        if automatic:
            db.execute("""DELETE FROM points WHERE id IN
                       (SELECT id FROM points WHERE automatic=1 ORDER BY rowid DESC LIMIT -1 OFFSET ?)""",(KEEP,))
            db.execute("DELETE FROM blocks WHERE NOT EXISTS (SELECT 1 FROM entries WHERE hash=blocks.hash)")
    return dict(id=point,**summary)


def recover(root,key,*,verify=False):
    require(isinstance(key,str) and package.ID.fullmatch(key),"请选择恢复点。")
    folder=root/"备份"/"增量"
    # Never leave a named, complete project archive after a killed process.
    # Windows deletes TemporaryFile on handle close; POSIX unlinks it on open.
    with vault(root) as db, TemporaryFile(mode="w+b",dir=folder) as stream:
        db.execute("BEGIN")
        row=db.execute("SELECT checksum FROM points WHERE id=?",(key,)).fetchone()
        require(row,"该恢复点已不存在，请刷新。")
        digest=sha256()
        with ZipFile(stream,"w",ZIP_STORED) as bundle:
            for name, in db.execute("SELECT name FROM entries WHERE point=? AND ordinal=0 ORDER BY rowid",(key,)):
                require(name in ("manifest.json","protection.json") or
                        name in {k+".jsonl" for k in (*package.archive.TABLES,*package.EXTRAS)}
                        or name.startswith("outputs/") and package.ID.fullmatch(name[8:]),"快照文件索引无效。")
                mark(digest,name,0,None)
                with bundle.open(name,"w",force_zip64=True) as f:
                    for block in db.execute("""SELECT e.ordinal,b.* FROM entries e LEFT JOIN blocks b ON e.hash=b.hash
                            WHERE e.point=? AND e.name=? AND e.ordinal>0 ORDER BY e.ordinal""",(key,name)):
                        mark(digest,name,block["ordinal"],block["hash"])
                        f.write(unpack_block(block))
        require(digest.hexdigest()==row["checksum"],"快照索引校验失败。")
        stream.seek(0)
        if not verify:
            return package._restore_package(stream,root)
        # Restore using the same parser and all relational checks. The trial
        # copy never enters the user's recovery list and is removed on exit.
        with TemporaryDirectory(dir=folder) as work:
            trial=package._restore_package(stream,Path(work))
        stream.seek(0)
        with ZipFile(stream) as bundle:
            extra=json.loads(bundle.read("protection.json"))["extra"]
        counts={k:v["count"] for k,v in {**trial["counts"],**extra}.items()}
        return dict(id=key,verified=True,counts=counts,unavailable=trial["unavailable"])


def handle(path,root,body,*,target=None):
    action=body.get("action")
    try:
        if action=="catalog":
            return catalog(root,path)
        if action=="automatic":
            require(type(body.get("enabled")) is bool,"请选择是否自动创建快照。")
            with vault(root) as db:
                db.execute("INSERT OR REPLACE INTO preferences VALUES('automatic',?)",("on" if body["enabled"] else "off",))
            return dict(automatic=body["enabled"])
        if action not in ("snapshot","tick","recover","verify","preview","export","import"):
            raise ValueError("未知项目保护操作。")
        if not _busy.acquire(blocking=False):
            if action=="tick":
                return dict(skipped=True)
            raise ValueError("另一个保护任务正在执行，请等待完成后再试。")
        try:
            if action in ("recover","verify"):
                return recover(root,body.get("id"),verify=action=="verify")
            if action=="import":
                require(isinstance(body.get("path"),str),"请选择项目包。")
                return package.restore(Path(body["path"]),root)
            if action=="preview":
                require("project" in body,"请明确选择导出范围。")
                return package.preview(Projects(path),root,body["project"])
            if action=="export":
                return package.export(Projects(path),root,body,target=target)
            return snapshot(root,path,action=="tick")
        finally:
            _busy.release()
    except (sqlite3.Error,zlib.error) as exc:
        raise ValueError("保护任务未完成，请检查数据库、恢复点及可用空间。当前样品库未被替换。") from exc
