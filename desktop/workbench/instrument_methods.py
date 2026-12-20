"""Immutable instrument method snapshots attached to one laboratory spectrum."""
from base64 import b64decode, b64encode
from hashlib import sha256
import json
from pathlib import Path

from . import method_fields as fields, outputs
from .instrument_inbox import _folder, _read
from .store import input_record, name, pack

_OPERATION = "instrument_method"
_ATTACHMENT = "_instrument_attachment"
_MAX = 8 * 1024 * 1024


def _digest(value):
    return sha256(pack(value).encode("utf-8")).hexdigest()


def view(record):
    if _ATTACHMENT not in record["data"]:
        return record
    data = dict(record["data"])
    del data[_ATTACHMENT]
    return dict(record, data=data)


def _anchor(db, body):
    asset = db.asset(body.get("project"), body.get("asset"))
    if asset["kind"] not in ("ir", "raman", "uvvis"):
        raise ValueError("请先选择红外、拉曼或 UV–Vis–NIR 光谱。")
    return asset


def history(db, body):
    asset = _anchor(db, body)
    items = []
    with db.connect() as conn:
        rows = conn.execute("""SELECT r.id,r.params,r.created,a.name FROM results r
            JOIN assets a ON r.asset=a.id AND r.project=a.project
            WHERE r.project=? AND a.kind=? AND r.operation=? ORDER BY r.rowid DESC""",
                            (asset["project"], asset["kind"], _OPERATION))
        for row in rows:
            params = json.loads(row["params"])
            items.append(dict(id=row["id"], name=row["name"], created=row["created"],
                              title=params["title"], vendor=params["vendor"],
                              version=params["provenance"]["version"]))
    return dict(items=items)


def _verified(db, project, key):
    record = db.result(project, key)
    if record["operation"] != _OPERATION:
        raise ValueError("请选择仪器方法记录。")
    proof = record["params"]["provenance"]
    if _digest(record["data"]) != proof["output_sha256"]:
        raise ValueError("仪器方法摘要不符，请核对项目备份。")
    anchor = input_record(db.asset(project, record["asset"]))
    if anchor["sha256"] != proof["inputs"][0]["sha256"]:
        raise ValueError("关联谱图与记录不一致。")
    return record, anchor["kind"]


def _source(asset, path):
    if not path:
        meta = json.loads(asset["metadata"])
        original = (meta.get("opus") or meta.get("spc") or {}).get("original_name")
        return dict(mode="embedded", filename=original or asset["name"],
                    sha256=asset["sha256"], format=asset["suffix"][1:].upper(),
                    fields=fields.embedded(asset)), None
    file, raw, digest = read_attachment(path, fields.OPAQUE | fields.EXCHANGE)
    suffix = file.suffix.lower()
    opaque = suffix in fields.OPAQUE
    return dict(mode="opaque" if opaque else "exchange", filename=name(file.name, "方法文件"),
                sha256=digest, format=suffix[1:].upper(),
                fields=[] if opaque else fields.exchange(raw, suffix)), raw


def read_attachment(path, allowed):
    if not isinstance(path, str) or not path:
        raise ValueError("请选择本机附件。")
    file = Path(path)
    suffix = file.suffix.lower()
    if suffix not in allowed or ":" in file.name:
        raise ValueError("不支持该附件格式，请用公开交换文件。")
    folder = _folder(str(file.parent))
    file = folder / file.name
    if file.lstat().st_size > _MAX:
        raise ValueError("方法附件上限 8 MiB。")
    raw, digest, _ = _read(file)
    if len(raw) > _MAX:
        raise ValueError("方法附件上限 8 MiB。")
    return file, raw, digest


def _rows(current, previous):
    if current["mode"] == "opaque" or previous and previous["mode"] == "opaque":
        prior = previous["sha256"] if previous else ""
        change = ("摘要一致" if prior == current["sha256"] else "摘要不同") if prior else ""
        return [dict(section="原件", parameter="SHA-256", value=current["sha256"],
                     unit="", previous=prior, change=change)]
    old = {(f["section"], f["parameter"]): f for f in previous["fields"]} if previous else {}
    rows = []
    for field in current["fields"]:
        before = old.pop((field["section"], field["parameter"]), None)
        if before is None:
            rows.append(dict(field, previous="", change="新增" if previous else ""))
            continue
        changes = [label for key, label in (("value", "值变化"), ("unit", "单位变化"))
                   if field[key] != before[key]]
        rows.append(dict(field, previous=(before["value"] + " " + before["unit"]).strip(),
                         change="、".join(changes) or "未变化"))
    for field in old.values():
        rows.append(dict(field, value="", unit="", change="移除",
                         previous=(field["value"] + " " + field["unit"]).strip()))
    return rows


def handle(db, body):
    asset = _anchor(db, body)
    source = input_record(asset)
    project = asset["project"]
    vendor = body.get("vendor", "other")
    if vendor not in ("jasco", "bruker", "other"):
        raise ValueError("请选择仪器厂商。")
    method, raw = _source(asset, body.get("path"))
    method.update(vendor=vendor, title=name(body.get("title"), "方法名称"))
    for key in ("model", "software", "firmware"):
        method[key] = name(body[key], "仪器或版本信息") if body.get(key) else ""
    params = {k: v for k, v in method.items() if k != "fields"}
    previous = None
    if body.get("reference"):
        record, kind = _verified(db, project, body["reference"])
        if kind != asset["kind"]:
            raise ValueError("请选择同一光谱技术的历史方法。")
        previous = record["data"]["method"]
        params.update(reference=record["id"], reference_title=previous["title"],
                      reference_sha256=record["params"]["provenance"]["output_sha256"])
    warnings = ["归档只记录和比较参数。符合规范的交换表可另行重建外标，不执行厂商方法，不校验授权或仪器状态。"]
    profile = source.get("instrument_source", {}).get("profile")
    if profile:
        params.update(profile_id=profile["id"], profile_revision=profile["revision"])
        changed = [label for k, label in (("vendor", "厂商"), ("model", "型号"),
                                        ("firmware", "固件"), ("software", "软件"))
                   if method[k] != profile[k]]
        if changed:
            warnings.append("方法与接收档案的" + "、".join(changed) + "不同，请复核方法适用性。")
    rows = _rows(method, previous)
    summary = f"{method['title']} · {method['filename']} · 当前可读参数 {len(method['fields'])} 项"
    if method["mode"] == "opaque" or previous and previous["mode"] == "opaque":
        warnings.append("专有方法仅保存附件和文件摘要，不能据此判断内部参数是否等效。")
        if previous:
            summary += " · " + rows[0]["change"]
    elif previous:
        warnings.append("按分区和参数名精确匹配，值按文本对照，不换算单位。")
        summary += f" · 对照 {previous['title']} · 差异 {sum(r['change'] != '未变化' for r in rows)} 项"
    data = dict(method=method, rows=rows, summary=summary, warnings=warnings)
    digest = _digest([project, source, params, data])
    if body.get("save") is not True:
        return dict(data, review_sha256=digest)
    if digest != body.get("review_sha256"):
        raise ValueError("谱图、方法文件或对照选择已变化，请重新预览。")
    if raw is not None:
        data[_ATTACHMENT] = b64encode(raw).decode("ascii")
    return view(db.calculate(project, asset["id"], _OPERATION, {},
                             instrument_record=(params, data, source)))


def export(db, body):
    record, _ = _verified(db, body.get("project"), body.get("result"))
    return export_record(db, record, body.get("format"))


def export_record(db, record, output_format):
    from core import settings
    project = record["project"]
    comparison = record["operation"] == "vendor_comparison"
    method = record["data"]["vendor_comparison" if comparison else "method"]
    allowed = fields.EXCHANGE if comparison else fields.EXCHANGE | fields.OPAQUE
    if output_format == "original":
        suffix = Path(method["filename"]).suffix.lower()
        if (method.get("mode") == "embedded" or suffix not in allowed
                or _ATTACHMENT not in record["data"]):
            raise ValueError("无可导出的方法附件，请从样品查看原谱。")
        payload = b64decode(record["data"][_ATTACHMENT], validate=True)
        if not 0 < len(payload) <= _MAX or sha256(payload).hexdigest() != method["sha256"]:
            raise ValueError("附件与方法摘要不符。")
        prefix, kind = ("厂商结果原件" if comparison else "方法附件"), "instrument_original"
    elif output_format == "json":
        payload = pack(view(record)).encode("utf-8")
        prefix, suffix, kind = "仪器方法", ".json", "json"
    else:
        raise ValueError("请选择 JSON 记录或原始附件。")
    folder = Path(settings.data_root()) / "分析结果"
    folder.mkdir(parents=True, exist_ok=True)
    key = name(record["id"], "记录编号")
    if len(key) != 32 or any(c not in "0123456789abcdef" for c in key):
        raise ValueError("方法记录编号无效。")
    target = folder / f"{prefix}_{key}{suffix}"
    output, key = outputs.save_registered(db, project, kind, target, [(record["id"], None)], payload)
    return dict(path=str(output), output=key)
