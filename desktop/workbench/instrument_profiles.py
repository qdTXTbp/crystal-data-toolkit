"""Machine-specific instrument registrations, separate from portable projects."""
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import json
import sqlite3
from uuid import uuid4

from . import instrument_status, visa_status_worker
from .first_run import preferences_path
from .store import now, pack

_PERMISSIONS = {"status", "acquire", "method", "quantify", "report"}
_TEXT = ("label", "model", "software", "firmware", "manufacturer", "resource", "evidence")
_SETTINGS = {*_TEXT, "enabled", "vendor", "adapter", "permissions"}


@contextmanager
def _registry():
    path = preferences_path().with_name("instruments.sqlite3")
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=5)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript("""
            CREATE TABLE IF NOT EXISTS profiles(
              id TEXT PRIMARY KEY, kind TEXT NOT NULL, label TEXT NOT NULL, revision INTEGER NOT NULL,
              UNIQUE(kind,label));
            CREATE TABLE IF NOT EXISTS versions(
              profile TEXT NOT NULL REFERENCES profiles(id), revision INTEGER NOT NULL,
              config TEXT NOT NULL, PRIMARY KEY(profile,revision));
            CREATE TABLE IF NOT EXISTS events(
              id TEXT PRIMARY KEY, profile TEXT NOT NULL, revision INTEGER NOT NULL, payload TEXT NOT NULL,
              FOREIGN KEY(profile,revision) REFERENCES versions(profile,revision));
            CREATE INDEX IF NOT EXISTS profile_events ON events(profile,revision);
            CREATE TABLE IF NOT EXISTS holds(
              resource TEXT PRIMARY KEY, profile TEXT NOT NULL UNIQUE REFERENCES profiles(id),
              event TEXT NOT NULL UNIQUE REFERENCES events(id));
        """)
        db.execute("BEGIN IMMEDIATE")
        yield db


def _text(raw, key, required=False):
    value = raw.get(key, "")
    limit = 160 if key in ("resource", "evidence") else 100
    if (not isinstance(value, str) or len(value) > limit or not value.isprintable()
            or required and not value.strip()):
        raise ValueError(f"请填写有效的 {key} 字段，最长 {limit} 个字符。")
    return value.strip()


def _config(raw):
    if not isinstance(raw, dict) or set(raw) - _SETTINGS - {"id", "revision"}:
        raise ValueError("档案包含不支持的字段。")
    vendor, adapter = raw.get("vendor"), raw.get("adapter")
    permissions = raw.get("permissions", [])
    if (type(raw.get("enabled")) is not bool or vendor not in ("jasco", "bruker", "other")
            or adapter not in ("files", "snapshot", "visa") or not isinstance(permissions, list)
            or any(not isinstance(p, str) or p not in _PERMISSIONS for p in permissions)
            or len(permissions) != len(set(permissions))):
        raise ValueError("请核对仪器厂商、接口和授权类别。")
    required = {"label", "model", "software"}
    if adapter == "visa":
        required.update(("manufacturer", "firmware", "resource"))
    if permissions:
        required.add("evidence")
    cfg = {k: _text(raw, k, k in required) for k in _TEXT}
    if adapter == "visa":
        cfg["resource"] = visa_status_worker.canonical(cfg["resource"])
        if any(not cfg[k].isascii() or "," in cfg[k] for k in ("manufacturer", "model", "firmware")):
            raise ValueError("VISA 身份字段请使用与 *IDN? 一致的 ASCII 文本，不含逗号。")
    else:
        cfg["resource"] = ""
    if not permissions:
        cfg["evidence"] = ""
    cfg.update(enabled=raw["enabled"], vendor=vendor, adapter=adapter, permissions=sorted(permissions))
    return cfg


def _row(db, kind, ref):
    if not isinstance(ref, dict) or not isinstance(ref.get("id"), str) or type(ref.get("revision")) is not int:
        raise ValueError("请重新选择仪器档案。")
    row = db.execute("""SELECT v.config FROM profiles p JOIN versions v
        ON p.id=v.profile AND p.revision=v.revision WHERE p.id=? AND p.kind=?""",
        (ref["id"], kind)).fetchone()
    if not row:
        raise ValueError("本机没有对应技术的档案。")
    profile = json.loads(row[0])
    if profile["revision"] != ref["revision"]:
        raise ValueError("仪器档案已变更，请刷新并重新选择版本。")
    return profile


def _details(db, profile):
    latest = db.execute("""SELECT payload FROM events WHERE profile=? AND revision=?
                         ORDER BY rowid DESC LIMIT 1""", (profile["id"], profile["revision"])).fetchone()
    blocked = db.execute("SELECT 1 FROM holds WHERE profile=?", (profile["id"],)).fetchone()
    return dict(profile, blocked=bool(blocked), latest=json.loads(latest[0]) if latest else None)


def _save(db, kind, raw):
    config = _config(raw)
    if "id" in raw or "revision" in raw:
        current = _details(db, _row(db, kind, raw))
        if current["blocked"]:
            raise ValueError("请先在原厂软件中核对本次查询并确认，再修改仪器档案。")
        key, revision = current["id"], current["revision"] + 1
    else:
        key, revision = uuid4().hex, 1
    label = config["label"].casefold()
    if db.execute("SELECT 1 FROM profiles WHERE kind=? AND label=? AND id<>?", (kind, label, key)).fetchone():
        raise ValueError("同一技术下的仪器名称不能重复。")
    profile = dict(config, id=key, revision=revision, kind=kind, created=now())
    db.execute("""INSERT INTO profiles VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET
                  label=excluded.label,revision=excluded.revision""", (key, kind, label, revision))
    db.execute("INSERT INTO versions VALUES(?,?,?)", (key, revision, pack(profile)))
    return _details(db, profile)


def _log(db, p, event):
    entry = dict(event, id=uuid4().hex, revision=p["revision"])
    db.execute("INSERT INTO events VALUES(?,?,?,?)", (entry["id"], p["id"], p["revision"], pack(entry)))
    return entry


def _release(db, p, key):
    changed = db.execute("DELETE FROM holds WHERE profile=? AND event=?", (p["id"], key))
    if changed.rowcount != 1:
        raise ValueError("待核对事件已变化，请刷新历史。")


def _acknowledge(db, p, body):
    latest = p["latest"]
    if not p["blocked"] or not latest or latest["id"] != body.get("event"):
        raise ValueError("待核对事件不一致，请刷新。")
    if latest["status"] == "pending":
        delta = datetime.now(timezone.utc) - datetime.fromisoformat(latest["checked"])
        if delta.total_seconds() < 60:
            raise ValueError("查询可能仍在运行。中断超过 60 秒后，方可在原厂端复核解除。")
    _release(db, p, latest["id"])
    _log(db, p, instrument_status.event("acknowledged", "已人工确认核对原厂端，未重发查询，也未判断设备就绪。")
         | {"acknowledges": latest["id"]})
    return _details(db, p)


def _begin(db, p):
    if not visa_status_worker.library_path():
        raise ValueError("未检测到匹配的系统 VISA 运行库。可继续使用文件交换。")
    if db.execute("SELECT 1 FROM holds WHERE resource=?", (p["resource"].casefold(),)).fetchone():
        raise ValueError("同一资源已有待处理的查询，请核对原档案。")
    pending = _log(db, p, instrument_status.event("pending", "查询待确认，请勿重复请求。"))
    db.execute("INSERT INTO holds VALUES(?,?,?)", (p["resource"].casefold(), p["id"], pending["id"]))
    return pending


def _finish(kind, profile, pending):
    # The pending event is durable before the child starts. Crashes never queue a retry.
    outcome = instrument_status.visa(profile)
    with _registry() as db:
        p = _row(db, kind, profile)
        if not db.execute("SELECT 1 FROM holds WHERE profile=? AND event=?",
                          (p["id"], pending["id"])).fetchone():
            raise ValueError("事件已由其他窗口处理，请查看历史。")
        outcome.update(id=pending["id"], revision=p["revision"], started=pending["checked"])
        db.execute("UPDATE events SET payload=? WHERE id=?", (pack(outcome), pending["id"]))
        if outcome["status"] == "responded":
            _release(db, p, pending["id"])
        return _details(db, p)


def handle(body):
    kind, action = body.get("kind"), body.get("action")
    if kind not in ("raman", "ir", "uvvis"):
        raise ValueError("请选择光谱技术。")
    with _registry() as db:
        if action == "list":
            configs = db.execute("""SELECT v.config FROM profiles p JOIN versions v
                ON p.id=v.profile AND p.revision=v.revision WHERE p.kind=? ORDER BY v.rowid DESC""", (kind,))
            return dict(items=[_details(db, json.loads(row[0])) for row in configs],
                        visa_available=bool(visa_status_worker.library_path()))
        if action == "save":
            return _save(db, kind, body.get("profile"))
        p = _details(db, _row(db, kind, body))
        if action == "history":
            versions = db.execute("SELECT config FROM versions WHERE profile=? ORDER BY revision DESC",
                                  (p["id"],))
            events = db.execute("SELECT payload FROM events WHERE profile=? ORDER BY rowid DESC", (p["id"],))
            return dict(versions=[json.loads(v[0]) for v in versions], events=[json.loads(e[0]) for e in events])
        if body.get("confirmed") is not True:
            raise ValueError("请逐次确认本机操作。")
        if action == "acknowledge":
            return _acknowledge(db, p, body)
        if (action != "probe" or p["blocked"] or not p["enabled"] or "status" not in p["permissions"]
                or p["adapter"] not in ("visa", "snapshot")):
            raise ValueError("当前档案不允许该操作，请核对启用状态、查询授权和待核对事件。")
        if "previous" not in body or body["previous"] != (p["latest"] or {}).get("id"):
            raise ValueError("此档案已有新的查询记录，请刷新核对，不要重复发送。")
        if p["adapter"] == "snapshot":
            status = instrument_status.snapshot(p, body.get("path"))
            _log(db, p, status)
            return _details(db, p)
        pending = _begin(db, p)
    return _finish(kind, p, pending)


def reference(kind, ref):
    """Store an inert project snapshot. Never transfer a VISA address or permission."""
    with _registry() as db:
        p = _details(db, _row(db, kind, ref))
        if not p["enabled"]:
            raise ValueError("所选仪器档案已停用，请重新选择。")
        return {k: p[k] for k in ("id", "revision", "label", "vendor", "model", "firmware",
                                  "software", "manufacturer", "adapter", "latest")}
