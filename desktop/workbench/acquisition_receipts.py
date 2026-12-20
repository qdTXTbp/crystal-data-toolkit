"""Verify a vendor-side acquisition receipt. No command is sent to a device."""
from datetime import datetime, timezone
from hashlib import sha256
import json
import re

_SUFFIX = ".acq.json"
_MAX = 16 * 1024
_IDENTITY = ("label", "vendor", "model", "software", "firmware")
_REQUIRED = {"schema", "run", "started", "observed", "kind", "filename", "status", *_IDENTITY}
_DIGEST = re.compile("[0-9a-f]{64}")
_STOP = {"running": "外部采集仍在进行，请等待完成回执。",
         "timeout": "采集超时，请在原厂端核实本次测量，切勿重复启动。",
         "cancelled": "原厂端已取消采集，不接收该文件。",
         "failed": "原厂端报告采集失败，请在原厂端核实。"}
_LINK = {"method_title", "method_result", "method_output_sha256"}


def _unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("采集回执有重复字段。")
    return dict(pairs)


def _instant(text):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
                        r"(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-5][0-9])", text):
        raise ValueError("采集回执的时间应带秒数与时区。")
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(timezone.utc)
    except (ValueError, OverflowError) as exc:
        raise ValueError("采集回执中的日期、时间或时区无效。") from exc


def _parse(raw, kind, profile, filename, digest, *, live=True):
    if not 0 < len(raw) <= _MAX:
        raise ValueError("采集回执应为非空 UTF-8 JSON，最多 16 KiB。")
    try:
        fields = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("采集回执不是有效的 UTF-8 JSON。") from exc
    if (not isinstance(fields, dict) or not _REQUIRED <= fields.keys()
            or fields.keys() - _REQUIRED - {"source_sha256", "method_sha256"}
            or not all(isinstance(v, str) and v.isprintable() and len(v) <= 200 for v in fields.values())
            or fields["schema"] != "crystal.acquisition/1"
            or not re.fullmatch("[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", fields["run"])
            or fields["status"] not in {"completed", *_STOP}):
        raise ValueError("请核对 crystal.acquisition/1 回执字段、测次编号及状态。")
    if fields["kind"] != kind or fields["filename"] != filename:
        raise ValueError("采集回执的测量技术或原件文件名不匹配。")
    if not profile or any(profile.get(k) != fields[k] for k in _IDENTITY):
        raise ValueError("请选择与回执名称、厂商、机型、软件及固件一致的仪器档案。")
    started, observed = _instant(fields["started"]), _instant(fields["observed"])
    if observed < started or (live and observed > datetime.now(timezone.utc)):
        raise ValueError("采集时间顺序无效或晚于本机时钟。")
    completed = fields["status"] == "completed"
    if completed != ("source_sha256" in fields) or completed and (
            not _DIGEST.fullmatch(fields["source_sha256"]) or digest is not None and fields["source_sha256"] != digest):
        raise ValueError("只有完成回执应填写原谱 SHA-256，并须与文件内容一致。")
    receipt = {k: fields[k] for k in ("run", "started", "observed", "status")}
    if "method_sha256" in fields:
        if not _DIGEST.fullmatch(fields["method_sha256"]):
            raise ValueError("方法附件 SHA-256 应为 64 位小写十六进制。")
        receipt["method_sha256"] = fields["method_sha256"]
    return dict(receipt, sha256=sha256(raw).hexdigest())


def _method(db, project, kind, profile, digest):
    """A digest match alone is not evidence of method execution or equivalence."""
    from .instrument_methods import _verified
    with db.connect() as conn:
        rows = conn.execute("""SELECT r.id FROM results r JOIN assets a
            ON r.project=a.project AND r.asset=a.id
            WHERE r.project=? AND a.kind=? AND r.operation='instrument_method'
            AND json_extract(r.params,'$.sha256')=?
            AND json_extract(r.params,'$.mode') IN ('exchange','opaque')
            AND json_extract(r.params,'$.vendor')=? AND json_extract(r.params,'$.model')=?
            AND json_extract(r.params,'$.software')=? AND json_extract(r.params,'$.firmware')=?
            AND (json_extract(r.params,'$.profile_id') IS NULL OR json_extract(r.params,'$.profile_id')=?)
            LIMIT 2""", (project, kind, digest, profile["vendor"], profile["model"],
                         profile["software"], profile["firmware"], profile["id"])).fetchall()
    if len(rows) != 1:
        return {}
    rec, tech = _verified(db, project, rows[0][0])
    method = rec["data"]["method"]
    if (tech != kind or method["sha256"] != digest or method["mode"] not in ("opaque", "exchange")
            or any(method[k] != profile[k] for k in ("vendor", "model", "software", "firmware"))):
        raise ValueError("方法归档信息与回执不一致。")
    return dict(method_result=rec["id"], method_title=method["title"],
                method_output_sha256=rec["params"]["provenance"]["output_sha256"])


def inspect(db, project, kind, path, digest, profile, required, cache=None):
    """Include both byte snapshots and the method link in the stability check."""
    from .instrument_inbox import _read
    sidecar = path.with_name(path.name + _SUFFIX)
    try:
        size = sidecar.lstat().st_size
    except FileNotFoundError:
        return None, None, None, ("等待同名 .acq.json 完成回执。" if required else "")
    if size > _MAX:
        raise ValueError("采集回执超过 16 KiB。")
    raw, _, stamp = _read(sidecar)
    receipt = _parse(raw, kind, profile, path.name, digest)
    status = receipt["status"]
    if digest is None and status == "completed":
        return receipt, None, None, "收到完成回执，等待实际光谱，尚未核对原件摘要。"
    if status == "completed" and "method_sha256" in receipt:
        key = receipt["method_sha256"]
        if cache is None:
            cache = {}
        if key not in cache:
            cache[key] = _method(db, project, kind, profile, key)
        receipt.update(cache[key])
    fingerprint = (stamp, receipt["sha256"], profile["id"], profile["revision"],
                   receipt.get("method_result"), receipt.get("method_output_sha256"))
    return receipt, raw.decode("utf-8"), fingerprint, _STOP.get(status, "")


def verify(kind, digest, metadata):
    """Check archived bytes using the captured profile, even on an offline computer."""
    source = metadata.get("instrument_source") or {}
    if "acquisition" not in source and "_receipt_text" not in metadata:
        return
    text = metadata.get("_receipt_text")
    receipt = source.get("acquisition")
    if not isinstance(text, str) or not isinstance(receipt, dict) or source.get("source_sha256") != digest:
        raise ValueError("归档采集回执缺失或与原谱不符。")
    expected = _parse(text.encode("utf8"), kind, source.get("profile"), source.get("filename"),
                      digest, live=False)
    if (expected["status"] != "completed" or {k:v for k,v in receipt.items() if k not in _LINK} != expected
            or receipt.keys() & _LINK and (not _LINK <= receipt.keys() or "method_sha256" not in expected)):
        raise ValueError("归档采集回执及其摘要或方法引用不一致。")


def summary(proof):
    receipt = proof.get("instrument_source", {}).get("acquisition")
    if not receipt:
        return {}
    return {"采集测次": receipt["run"], "采集开始": receipt["started"], "回执观测": receipt["observed"],
            "回执 SHA-256": receipt["sha256"], "采集方法 SHA-256": receipt.get("method_sha256", ""),
            "关联方法结果": receipt.get("method_result", "")}


def _verify_link(conn, project, kind, source):
    receipt = source["acquisition"]
    if "method_result" not in receipt:
        return
    row = conn.execute("""SELECT r.data FROM results r JOIN assets a
            ON r.asset=a.id AND r.project=a.project WHERE r.project=? AND r.id=?
            AND r.operation='instrument_method' AND a.kind=?""",
                       (project, receipt["method_result"], kind)).fetchone()
    if not row or sha256(row[0].encode()).hexdigest() != receipt["method_output_sha256"]:
        raise ValueError("采集回执引用的仪器方法不存在或内容已变化。")
    method = json.loads(row[0])["method"]
    if (method["sha256"] != receipt["method_sha256"] or method["title"] != receipt["method_title"]
            or any(method[k] != source["profile"][k] for k in ("vendor", "model", "software", "firmware"))):
        raise ValueError("采集回执与关联的方法、机型或软件信息不一致。")


def verify_archive(conn):
    """Restore does not consult a live machine registry or the original inbox."""
    seen = {}
    for project, kind, digest, text in conn.execute("""SELECT project,kind,sha256,metadata FROM assets
            WHERE json_type(metadata,'$._receipt_text') IS NOT NULL
               OR json_type(metadata,'$.instrument_source.acquisition') IS NOT NULL"""):
        metadata = json.loads(text)
        verify(kind, digest, metadata)
        source = metadata["instrument_source"]
        _verify_link(conn, project, kind, source)
        profile, receipt = source["profile"], source["acquisition"]
        key = project, kind, profile["id"], receipt["run"]
        stamp = (profile["revision"], digest, receipt["sha256"])
        if seen.setdefault(key, stamp) != stamp:
            raise ValueError("备份中同一测次对应多个原件、回执或档案版本。")


def check_write(conn, project, kind, metadata, digest):
    """Called under BEGIN IMMEDIATE, so two inboxes cannot assign one run twice."""
    source = metadata["instrument_source"]
    receipt = source["acquisition"]
    profile = source["profile"]
    verify(kind, digest, metadata)
    _verify_link(conn, project, kind, source)
    for old_digest, old_json in conn.execute("""SELECT sha256,metadata FROM assets WHERE project=? AND kind=?
            AND json_extract(metadata,'$.instrument_source.profile.id')=?
            AND json_extract(metadata,'$.instrument_source.acquisition.run')=?""",
                                            (project, kind, profile["id"], receipt["run"])):
        previous = json.loads(old_json)["instrument_source"]
        if (digest != old_digest or previous["acquisition"]["sha256"] != receipt["sha256"]
                or previous["profile"]["revision"] != profile["revision"]):
            raise ValueError("本项目该仪器的测次编号已关联其他原件、回执或档案版本，请核实原厂记录。")
