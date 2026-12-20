"""Compare a frozen PLS1 or external-standard result with a measured export."""
from base64 import b64encode
from collections import Counter, defaultdict
from decimal import Decimal
import math
import re

from . import instrument_methods as archive, vendor_exchange
from .method_fields import EXCHANGE
from .store import name, input_record

OP = "vendor_comparison"
_ROLES = ("unknown", "qc", "test")
_VALID_FLAGS = {"pass", "ok", "valid", "accepted", "通过", "正常", "有效", "合格"}
_NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]{1,3})?")


def _source(db, project, key):
    record = db.result(project, key)
    if record["operation"] not in ("pls", "quantitation"):
        raise ValueError("请从已保存的光谱定量或 PLS1 结果发起对照。")
    params, data = record["params"], record["data"]
    method = data[record["operation"]]
    if record["operation"] == "quantitation" and (
            method.get("source") or "reconstruction" in method or "method_result" in params):
        from .linear_model import verify_source
        verify_source(db, record)
    trace = params["provenance"]
    if (trace.get("method") != record["operation"] or archive._digest(data) != trace["output_sha256"]
            or any(params[k] != method[k] for k in ("unit", "analyte"))):
        raise ValueError("本地定量记录与标定信息不一致。")
    inputs = trace["inputs"]
    sources = {item["id"]: item for item in inputs}
    if not inputs or inputs[0]["id"] != record["asset"] or len(inputs) != len(sources):
        raise ValueError("该结果缺少独立的来源。")
    samples = {}
    # The trace stores the anchor first. The method's readings retain the row order.
    for row, reading, item in zip(data["rows"], method["readings"], params["samples"], strict=True):
        asset = reading["asset"]
        proof = sources.get(asset)
        if (not proof or asset in samples or item["asset"] != asset or row["role"] != item["role"]
                or proof["name"] != row["name"] or input_record(db.asset(project, asset)) != proof):
            raise ValueError("原件、条件或样品身份与历史定量结果有差异。")
        samples[asset] = dict(id=asset, name=row["name"], sha256=proof["sha256"],
                              role=row["role"], predicted=row["predicted"], status=row["status"])
    if sources.keys() != samples.keys():
        raise ValueError("来源与定量样品不完全对应。")
    if record["operation"] == "pls":
        from .pls import _digest
    else:
        from .quantitation import _digest
    ordered = [sources[r["asset"]] for r in method["readings"]]
    if _digest(params, ordered, method["readings"]) != method["model_sha256"]:
        raise ValueError("模型校准样或参数摘要不一致。")
    return record, method, samples


def _number(text):
    if not _NUMBER.fullmatch(text) or len(text) > 80:
        return None
    d = Decimal(text)
    if d and not -100 <= d.adjusted() <= 100:
        return None
    return float(d)


def _tolerance(body, key):
    number = body.get(key)
    if type(number) not in (float, int) or not 0 <= number <= 1e100:
        raise ValueError("请填写有限非负容差。")
    return float(number)


def _resolve(rows, samples, analyte):
    aliases = defaultdict(set)
    for sample in samples.values():
        for text in ("id", "name", "sha256"):
            aliases[sample[text]].add(sample["id"])
    linked = []
    counts = Counter()
    for item in rows:
        label = item["sample"]
        candidates = aliases.get(label, set())
        digest = item.get("sha256", "").lower()
        error = ""
        if not candidates:
            error = "未匹配样品"
        elif "sha256" in item:
            if not re.fullmatch("[a-f0-9]{64}", digest):
                error = "原件摘要缺失或格式错误"
            else:
                candidates = {i for i in candidates if samples[i]["sha256"] == digest}
                if not candidates:
                    error = "原件摘要不符"
        if len(candidates) > 1 and not error:
            error = "样品名或摘要对应多个原件，请使用原件 ID"
        key = next(iter(candidates)) if not error else None
        if key and item["analyte"] == analyte:
            counts[key] += 1
        linked.append((item, key, error))
    return linked, counts


def _compare(item, sample, error, duplicate, info, index):
    raw = item["value"]
    value = _number(raw)
    flag = item.get("status", "")
    role = sample.get("role", "")
    local = sample.get("predicted")
    row = dict(sample=item["sample"], name=sample.get("name", ""), role=role, analyte=item["analyte"],
               external=value, unit=item["unit"], local=local, delta=None, relative_pct=None,
               limit=None, status="", source_status=flag, local_status=sample.get("status", ""),
               raw_value=raw, source_row=index, asset=sample.get("id", ""),
               sample_sha256=sample.get("sha256", ""), reported_sha256=item.get("sha256", ""))
    reasons = [error] if error else []
    if item["analyte"] != info["analyte"]:
        reasons.append("组分不一致")
    elif duplicate:
        reasons.append("同一样品和组分重复")
    if item["unit"] != info["unit"]:
        reasons.append("单位不一致")
    if value is None:
        reasons.append("读数空缺、含限定符或数值无效")
    if "status" in item and flag.casefold() not in _VALID_FLAGS:
        reasons.append("厂商状态未确认有效")
    if sample:
        if role not in _ROLES:
            reasons.append("不以标准样或空白作独立对照")
        elif local is None or not math.isfinite(local) or abs(local) > 1e100:
            reasons.append("本地无可用预测")
        elif role == "qc" and sample["status"] != "质控通过":
            reasons.append("本地质控未通过")
        elif role == "test" and sample["status"] != "独立测试":
            reasons.append("独立测试超范围")
    if reasons:
        row["status"] = "、".join(reasons)
        return row
    # Use decimal boundaries for exported concentrations, including zero.
    x = Decimal(raw)
    delta = Decimal(str(local)) - x
    limit = max(Decimal(str(info["absolute"])), abs(x) * Decimal(str(info["relative_pct"])) / 100)
    row.update(delta=float(delta), limit=float(limit),
               relative_pct=float(100 * delta / abs(x)) if x else None,
               status="容差内" if abs(delta) <= limit else "超出容差")
    return row


def _metrics(rows):
    values = [r["delta"] for r in rows if r["delta"] is not None]
    n = len(values)
    return dict(total=len(rows), paired=n, within=sum(r["status"] == "容差内" for r in rows),
                bias=math.fsum(values) / n if n else None,
                rmse=math.sqrt(math.fsum(x*x for x in values) / n) if n else None,
                mae=math.fsum(map(abs, values)) / n if n else None,
                max_abs=max(map(abs, values), default=None))


def _paired(rows, samples, info):
    linked, counts = _resolve(rows, samples, info["analyte"])
    output = [_compare(item, samples.get(key, {}), error, counts[key] > 1, info, i)
              for i, (item, key, error) in enumerate(linked, 1)]
    # Retain missing local predictions as well as surplus vendor rows.
    for key, sample in samples.items():
        if sample["role"] in _ROLES and not counts[key]:
            row = _compare(dict(sample="", value="", unit="", analyte=""), sample, "", False, info, None)
            row["status"] = "厂商表中无对应组分记录"
            output.append(row)
    return output


def _build(db, body, record, method, samples, table, file, digest):
    vendor = body.get("vendor")
    if vendor not in ("jasco", "bruker", "other"):
        raise ValueError("请核对厂商。")
    trace = record["params"]["provenance"]
    info = dict(vendor=vendor, title=name(body.get("title"), "外部方法名称"),
                software=name(body.get("software"), "软件及版本"), filename=name(file.name, "结果文件"),
                sha256=digest, unit=method["unit"], analyte=method["analyte"],
                absolute=_tolerance(body, "absolute"), relative_pct=_tolerance(body, "relative_pct"),
                source_result=record["id"], source_version=trace["version"],
                source_sha256=trace["output_sha256"], model_sha256=method["model_sha256"],
                operation=record["operation"], mapping=body.get("mapping"))
    if body.get("method"):
        ref, kind = archive._verified(db, record["project"], body["method"])
        origin = ref["data"]["method"]
        if origin["vendor"] != vendor or kind != trace["inputs"][0]["kind"]:
            raise ValueError("请选择同项目、同技术和同厂商的方法记录。")
        info["method_record"] = dict(id=ref["id"], title=origin["title"], sha256=origin["sha256"],
                                     version=ref["params"]["provenance"]["version"],
                                     output_sha256=ref["params"]["provenance"]["output_sha256"])
    mapped = vendor_exchange.mapped(table, info["mapping"])
    rows = _paired(mapped, samples, info)
    metrics = _metrics(rows)
    warnings = ["仅比较已保存的预测和外部读数，未执行厂商算法。差异不代表真值误差或方法等效性。"]
    if "status" not in info["mapping"]:
        warnings.append("未映射厂商状态，请人工确认各行有效性。")
    if "sha256" not in info["mapping"]:
        warnings.append("没有独立的样品摘要列，请确认样品标识对应同一测次。")
    if method["qc_status"] != "pass" or method.get("test_status", "pass") != "pass" or method.get("gates"):
        warnings.append("本地模型验证或质控条件未满足，结果仅供排查。")
    if info.get("method_record"):
        warnings.append("方法由用户关联，尚未证明该文件实际生成了本次厂商结果。")
    if metrics["total"] != metrics["paired"]:
        warnings.append("部分记录无法参与统计，具体原因见逐行状态。")
    if metrics["paired"] != metrics["within"]:
        warnings.append("存在超出容差的有效配对。")
    if metrics["paired"] < 2:
        warnings.append("少于两对有效读数，不能据此判断偏差趋势。")
    if any(r["external"] == 0 and r["delta"] is not None for r in rows):
        warnings.append("厂商读数为零时仅比较绝对差，百分比留空。")
    by_role = {role: _metrics([r for r in rows if r["role"] == role]) for role in _ROLES}
    summary = (f"{method['analyte']} · 厂商结果对照（实验性） · 有效配对 "
               f"{metrics['paired']}/{metrics['total']} 行 · 容差内 {metrics['within']} 对")
    return dict(vendor_comparison=info, summary=summary, metrics=metrics, by_role=by_role,
                rows=rows, warnings=warnings)


def handle(db, body):
    project, result, action = body.get("project"), body.get("result"), body.get("action")
    if action == "original":
        record = db.result(project, result)
        if (record["operation"] != OP or archive._digest(record["data"]) !=
                record["params"]["provenance"]["output_sha256"]):
            raise ValueError("请选择完整的厂商对照结果。")
        return archive.export_record(db, record, "original")
    if action not in ("inspect", "preview", "save"):
        raise ValueError("请选择查看列、预览、保存或导出原件。")
    record, method, samples = _source(db, project, result)
    file, raw, digest = archive.read_attachment(body.get("path"), EXCHANGE)
    if action != "inspect" and body.get("sha256") != digest:
        raise ValueError("厂商结果文件已改变，请重新选择并核对列。")
    table = vendor_exchange.read(raw, file.suffix.lower())
    if action == "inspect":
        columns, rows, mapping = table
        history = archive.history(db, dict(project=project, asset=record["asset"]))
        return dict(sha256=digest, columns=columns, mapping=mapping, preview=rows[:5], count=len(rows),
                    samples=[{k: s[k] for k in ("id", "name", "role", "sha256")} for s in samples.values()],
                    unit=method["unit"], analyte=method["analyte"], methods=history["items"])
    data = _build(db, body, record, method, samples, table, file, digest)
    inputs = record["params"]["provenance"]["inputs"]
    proof = archive._digest([project, result, inputs, data])
    if action == "preview":
        return dict(data, review_sha256=proof)
    if proof != body.get("review_sha256"):
        raise ValueError("来源、映射或容差与预览不同，请重新预览。")
    data[archive._ATTACHMENT] = b64encode(raw).decode("ascii")
    return archive.view(db.calculate(project, record["asset"], OP, {}, parent=result,
                                     instrument_record=(dict(data["vendor_comparison"]), data, inputs)))
