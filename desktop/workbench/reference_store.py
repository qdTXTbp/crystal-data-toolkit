"""Versioned local reference catalogs. Table names never come from client input."""
from hashlib import sha256
from uuid import uuid4
import json
import re

from .store import now, pack


def check_row(row, gem=False):
    if gem:
        from .gem_library import validate
    else:
        from .peak_library import validate
    if (not isinstance(row["id"], str) or not re.fullmatch("[a-f0-9]{32}", row["id"])
            or type(row["version"]) is not int or row["version"] < 1 or row["retired"] not in (0, 1)
            or not isinstance(row["created"], str) or not isinstance(row["entry"], str)
            or pack(validate(json.loads(row["entry"]))) != row["entry"]
            or sha256(row["entry"].encode()).hexdigest() != row["digest"]):
        raise ValueError("自建参考库的条目校验失败。")


def unpack(row, gem=False):
    check_row(row, gem)
    item = dict(row)
    return {**item, "entry": json.loads(row["entry"])}


def latest(db, key, gem=False):
    table = "gem_library" if gem else "peak_library"
    if not isinstance(key, str):
        raise ValueError("请指定参考条目。")
    row = db.execute(f"SELECT * FROM {table} WHERE id=? ORDER BY version DESC LIMIT 1",
                     (key,)).fetchone()
    if not row:
        raise ValueError("未找到所选参考条目。")
    return unpack(row, gem)


def handle(store, body, *, gem=False):
    if gem:
        from .gem_library import validate
        table = "gem_library"
    else:
        from .peak_library import validate, KINDS
        table = "peak_library"
    action = body.get("action", "list")
    with store.connect() as db:
        if action == "list":
            term = str(body.get("query") or "").strip().casefold()
            kind = body.get("kind")
            if kind is not None and (gem or kind not in KINDS):
                raise ValueError("未知光谱技术。")
            offset = body.get("offset", 0)
            if type(offset) is not int or offset < 0:
                raise ValueError("无效的分页位置。")
            items = []
            total = 0
            for row in db.execute(f"""SELECT * FROM {table} AS p
                  WHERE p.version=(SELECT MAX(version) FROM {table} WHERE id=p.id)
                  ORDER BY rowid DESC"""):
                if row["retired"] and not body.get("include_retired"):
                    continue
                item = unpack(row, gem)
                entry = item["entry"]
                if kind and kind != entry["kind"]:
                    continue
                search = entry.values() if gem else (entry[k] for k in ("title","citation","conditions"))
                if term and term not in " ".join(str(v) for v in search).casefold():
                    continue
                if offset <= total < offset + 50:
                    items.append(item)
                total += 1
            return {"items": items, "total": total}
        if action == "history":
            latest(db, body.get("id"), gem)
            return {"items": [unpack(r, gem) for r in db.execute(
                f"SELECT * FROM {table} WHERE id=? ORDER BY version DESC", (body["id"],))]}
        if action not in ("save", "retire", "restore"):
            raise ValueError("未知的参考库操作。")
        db.execute("BEGIN IMMEDIATE")
        version = 1
        key = uuid4().hex
        if "id" in body or action != "save":
            old = latest(db, body.get("id"), gem)
            if type(body.get("version")) is not int or old["version"] != body["version"]:
                raise ValueError("条目已更新，请刷新参考库后重试。")
            if bool(old["retired"]) != (action == "restore"):
                raise ValueError("条目的启用状态已变化。")
            version = old["version"] + 1
            key = old["id"]
        if action == "save":
            entry = validate(body.get("entry"))
            if version > 1 and not gem and old["entry"]["kind"] != entry["kind"]:
                raise ValueError("修改光谱技术需新建条目。")
            if version > 1 and old["entry"] == entry:
                return old
        else:
            entry = old["entry"]
        payload = pack(entry)
        db.execute(f"INSERT INTO {table}(id,version,created,retired,entry,digest) VALUES(?,?,?,?,?,?)",
                   (key, version, now(), int(action == "retire"), payload, sha256(payload.encode()).hexdigest()))
        return latest(db, key, gem)
