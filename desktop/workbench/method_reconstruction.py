"""Rebuild an explicitly declared exchange method using local standards only."""
from base64 import b64decode
from hashlib import sha256
from math import fsum, isfinite
import re

from . import instrument_methods as methods, method_fields, quantitation as linear
from .store import input_record

_NUMBERS = ("lo", "hi", "tolerance_pct", "blank_mean", "low", "high", "slope", "intercept", "max_delta")
_FIELDS = {*linear._METHOD, *_NUMBERS, "schema", "axis", "technique", "blank", "equation"}
_DECIMAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


def _parse(fields, kind):
    values = {f["parameter"]: f["value"] for f in fields}
    if (len(fields) != len(values) or set(values) != _FIELDS
            or any(f["section"] != "linear" or f["unit"] for f in fields)
            or values["schema"] != "crystal.linear/1" or values["equation"] != "response=m*c+b"):
        raise ValueError("请使用 crystal.linear/1 完整交换表。仅支持 linear 分区和扣空白后的响应对浓度直线。")
    if values["technique"] != kind or values["axis"] != ("nm" if kind == "uvvis" else "cm-1"):
        raise ValueError("方法的测量技术或横轴单位与原谱不符。")
    for key in _NUMBERS:
        s = values[key]
        if not _DECIMAL.fullmatch(s) or (float(s) == 0 and re.search("[1-9]", s.lower().split("e")[0])):
            raise ValueError(f"方法字段 {key} 应为有效十进制数。")
        values[key] = linear._number(float(s), key)
    if not re.fullmatch("[1-9][0-9]*", values["channel"]):
        raise ValueError("交换表的通道编号从 1 开始。")
    values["channel"] = int(values["channel"]) - 1
    values.update(linear._settings(values))
    if (values["blank"] not in ("none", "mean")
            or values["blank"] == "none" and values["blank_mean"] != 0):
        raise ValueError("空白策略应为 mean 或 none，未扣空白时原扣除量必须为零。")
    if (not 0 <= values["low"] < values["high"] or abs(values["slope"]) < 1e-12
            or values["max_delta"] <= 0):
        raise ValueError("请核对标定范围、非零斜率及正的最大允许浓度差。")
    return values


def recipe(db, body):
    """Reparse the immutable attachment. Never open the original filesystem path."""
    if not isinstance(body, dict) or set(body) != {"project", "result"} or not all(
            isinstance(v, str) and v.strip() for v in body.values()):
        raise ValueError("请指定同一项目中已保存的仪器方法。")
    record, kind = methods._verified(db, body["project"], body["result"])
    method = record["data"]["method"]
    suffix = "." + method["format"].lower()
    if method["mode"] != "exchange" or suffix not in method_fields.EXCHANGE:
        raise ValueError("仅允许从已归档的公开交换表重建，不执行专有方法或内嵌参数。")
    proof = record["params"]["provenance"]
    if (proof["inputs"] != [input_record(db.asset(record["project"], record["asset"]))]
            or any(record["params"].get(k) != v for k, v in method.items() if k != "fields")):
        raise ValueError("仪器方法的关联原谱或方法来源信息不一致。")
    encoded = record["data"].get(methods._ATTACHMENT)
    if not isinstance(encoded, str) or len(encoded) > 4*((methods._MAX+2)//3):
        raise ValueError("方法附件缺失或过大。")
    raw = b64decode(encoded, validate=True)
    if len(raw) > methods._MAX or sha256(raw).hexdigest() != method["sha256"]:
        raise ValueError("仪器方法附件摘要不符。")
    fields = method_fields.exchange(raw, suffix)
    if fields != method["fields"]:
        raise ValueError("仪器方法附件与保存的参数表不一致。")
    return dict(_parse(fields, kind), method_result=record["id"], asset=record["asset"],
                version=proof["version"], output_sha256=proof["output_sha256"],
                **{k: method[k] for k in ("title", "vendor", "sha256", "filename", "model", "software", "firmware")})


def compare(db, anchor, params, inputs, metrics, details):
    from .linear_model import _material
    spec = recipe(db, {"project": anchor["project"], "result": params["method_result"]})
    if anchor["id"] != spec["asset"] or any(params[k] != spec[k] for k in (*linear._METHOD, "tolerance_pct")):
        raise ValueError("重建时请保留方法关联原件、原方法设置和质控容差。")
    if (details["range"] != [spec["low"], spec["high"]]
            or bool(details["blank_count"]) != (spec["blank"] == "mean")):
        raise ValueError("重建所用标准浓度上下限、空白策略须与交换方法相同。")
    if not details["qc_count"] or len({_material(p) for p in inputs}) != len(inputs):
        raise ValueError("重建需要独立质控样，且各样品不得来自同一次原始采集。")
    # Both curves describe raw response when their respective offsets are restored.
    # Their inverse discrepancy is affine. Its absolute maximum is at an endpoint.
    def delta(c):
        return fsum(((metrics["slope"] - spec["slope"]) * c, metrics["intercept"],
                     -spec["intercept"], details["blank_mean"], -spec["blank_mean"])) / spec["slope"]

    lo, hi = map(delta, details["range"])
    if not isfinite(lo) or not isfinite(hi):
        raise ValueError("重建偏差超出有效数值范围。")
    worst = max(abs(lo), abs(hi))
    return dict(spec, delta_low=lo, delta_high=hi, worst_delta=worst,
                status="pass" if worst <= spec["max_delta"] else "fail")


def verify(db, record):
    """Check the first local fit even when reached through a chain of predictions."""
    params, data = record["params"], record["data"]
    method = data[linear.OP]
    if "method_result" not in params and "reconstruction" not in method:
        return
    if "method_result" not in params or "source_result" in params:
        raise ValueError("重建外标缺少原方法来源。")
    expected = compare(db, {"project": record["project"], "id": record["asset"]}, params,
                       params["provenance"]["inputs"], data["metrics"], method)
    if expected != method.get("reconstruction"):
        raise ValueError("重建外标的来源或端点核对结果不一致。")
    if not reusable(method) and any(r["role"] == "unknown" and (
            r["predicted"] is not None or r["uncertainty"] is not None) for r in data["rows"]):
        raise ValueError("未通过重建或质控的记录不应含未知样预测。")


def reusable(method):
    return "reconstruction" not in method or (
        method["reconstruction"]["status"] == "pass" and method["qc_status"] == "pass")
