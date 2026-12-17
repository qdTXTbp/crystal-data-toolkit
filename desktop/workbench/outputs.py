"""Project-scoped export history. Store basenames and result links, never external paths."""
import base64
import hashlib
import os
from io import BytesIO
import re
from uuid import uuid4
from zipfile import ZipFile

from .store import now


def init(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS outputs(
        id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id),
        kind TEXT NOT NULL, filename TEXT NOT NULL, size INTEGER NOT NULL,
        sha256 TEXT NOT NULL, created TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS outputs_project ON outputs(project);
    CREATE TABLE IF NOT EXISTS output_results(
        output TEXT NOT NULL REFERENCES outputs(id), result TEXT NOT NULL REFERENCES results(id),
        entry TEXT, PRIMARY KEY(output,result));
    """)


def digest(stream):
    h = hashlib.sha256()
    while chunk := stream.read(1024*1024):
        h.update(chunk)
    return h.hexdigest()


def register(store, project, kind, path, links, payload=None):
    key = uuid4().hex
    if payload is None:
        with path.open("rb") as stream:
            checksum = digest(stream)
    else:
        checksum = hashlib.sha256(payload).hexdigest()
    with store.connect() as db:
        db.execute("INSERT INTO outputs VALUES(?,?,?,?,?,?,?)",
                   (key, project, kind, path.name, path.stat().st_size, checksum, now()))
        for result, entry in links:
            cursor = db.execute("""INSERT INTO output_results SELECT ?,id,? FROM results
                                   WHERE id=? AND project=?""", (key, entry, result, project))
            if not cursor.rowcount:
                raise ValueError("导出结果与当前样品不匹配。")
    return key


def register_created(store, project, kind, path, links, owner, payload=None):
    """For an exclusively created file only. Existing-file register() is non-destructive."""
    from core.output import discard_created

    current = path.lstat()
    if not os.path.samestat(owner, current):
        raise OSError("导出文件已被替换，未登记。")
    try:
        return register(store, project, kind, path, links, payload)
    except Exception:
        discard_created(path, current, complete=True)
        raise


def save_registered(store, project, kind, path, links, payload):
    from core.output import save_version

    created, owner = save_version(path, payload, with_identity=True)
    key = register_created(store, project, kind, created, links, owner, payload)
    return created, key


def history(store, project):
    with store.connect() as db:
        rows = db.execute("""SELECT o.*,r.id AS result,r.operation,a.name AS source,
                          json_extract(r.params,'$.provenance.version') AS version,
                          json_extract(r.params,'$.provenance.parent') AS parent
                          FROM outputs o LEFT JOIN output_results l ON l.output=o.id
                          LEFT JOIN results r ON r.id=l.result AND r.project=o.project
                          LEFT JOIN assets a ON a.id=r.asset
                          WHERE o.project=? ORDER BY o.rowid DESC,l.rowid""", (project,))
        items = {}
        for row in rows:
            key = row["id"]
            if key not in items:
                items[key] = {k:row[k] for k in ("id","filename","kind","size","sha256","created")}
                items[key]["results"] = []
            if row["result"]:
                items[key]["results"].append({k:row[k] for k in ("result","operation","version","parent","source")})
    return {"items":list(items.values())}


def valid_filename(filename):
    return (isinstance(filename,str) and bool(re.fullmatch(
            r"[a-zA-Z0-9_一-鿿-]{1,120}\.(?:zip|html|csv|json|jsonl|tsv|xy|xye)",filename,re.I|re.ASCII))
            and not re.fullmatch(r"(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])",filename.split(".")[0],re.I))


def inspect(store, project, key, folder, result=None):
    with store.connect() as db:
        output = store.require(db.execute("SELECT * FROM outputs WHERE project=? AND id=?",
                                          (project,key)).fetchone(), "导出记录")
        if result:
            link = store.require(db.execute("""SELECT entry FROM output_results l JOIN results r
                ON r.id=l.result WHERE l.output=? AND l.result=? AND r.project=?""",
                (key,result,project)).fetchone(), "关联结果")
    filename = output["filename"]
    if not valid_filename(filename):
        raise ValueError("无效的导出文件名。")
    path = folder / filename
    if path.is_symlink() or path.resolve().parent != folder.resolve():
        raise ValueError("导出路径无效。")
    info = dict(path=str(path), status="missing")
    if not path.is_file():
        return info
    with path.open("rb") as stream:
        info["actual"] = digest(stream)
        if info["actual"] != output["sha256"]:
            return dict(info,status="changed")
        info["status"] = "verified"
        if result and output["kind"] in ("publication", "batch", "panels"):
            with ZipFile(stream) as archive:
                if output["kind"] == "batch":
                    entry = link["entry"]
                    if not re.fullmatch(r"\d+\.zip", entry or "") or archive.getinfo(entry).file_size > 128*1024*1024:
                        raise ValueError("子包无效或过大，请在本地查看。")
                    with ZipFile(BytesIO(archive.read(entry))) as nested:
                        info["image"] = preview(nested)
                else:
                    info["image"] = preview(archive)
        return info


def preview(archive):
    if archive.getinfo("figure.png").file_size > 24*1024*1024:
        raise ValueError("图像过大，请在本地查看。")
    return base64.b64encode(archive.read("figure.png")).decode("ascii")
