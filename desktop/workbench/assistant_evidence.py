"""Local-only provenance for archived instrument and quantitative research notes."""
from base64 import b64decode
from hashlib import sha256

from . import instrument_methods as archive
from .app import verify_calibration
from .store import input_record
from .vendor_comparison import _source


def _attachment(data, expected):
    encoded = data.get(archive._ATTACHMENT)
    if not isinstance(encoded, str) or len(encoded) > 4*((archive._MAX+2)//3):
        raise ValueError("仪器附件缺失或过大，不能生成草稿。")
    raw = b64decode(encoded, validate=True)
    if not 0 < len(raw) <= archive._MAX or sha256(raw).hexdigest() != expected:
        raise ValueError("仪器附件与保存的摘要不一致。")


def _instrument(store, project, key, kind):
    record, technique = archive._verified(store, project, key)
    data, params = record["data"], record["params"]
    method, proof = data["method"], params["provenance"]
    if (kind != technique or proof["inputs"] != [input_record(store.asset(project, record["asset"]))]
            or any(params.get(k) != v for k, v in method.items() if k != "fields")):
        raise ValueError("仪器方法与归档条件或原谱不符。")
    if method["mode"] == "embedded":
        if method["sha256"] != proof["inputs"][0]["sha256"]:
            raise ValueError("内嵌方法摘要与原谱不符。")
    else:
        _attachment(data, method["sha256"])
    return dict(id=key, version=proof["version"], title=method["title"], sha256=method["sha256"],
                output_sha256=proof["output_sha256"])


def _pls_chain(store, record):
    """Check successive immutable copies without fitting or making predictions."""
    seen = {record["id"]}
    while True:
        params = record["params"]
        model = record["data"]["pls"]
        source = model.get("source", {})
        if source.get("result") != params.get("source_result"):
            raise ValueError("PLS1 与归档来源不符。")
        if not source:
            return
        key = source["result"]
        if key in seen:
            raise ValueError("PLS1 模型来源存在循环。")
        seen.add(key)
        parent, prior, _ = _source(store, record["project"], key)
        proof = parent["params"]["provenance"]
        if (parent["operation"] != "pls" or source["output_sha256"] != proof["output_sha256"]
                or source["version"] != proof["version"]
                or source["origin"] != prior.get("source", {}).get("origin", key)
                or any(model[k] != prior[k] for k in ("model", "model_sha256", "max_rmsep", "tolerance_pct"))):
            raise ValueError("PLS1 来源版本、系数或验收限值不一致。")
        record = parent


def verify(store, record, kind):
    project, params, data = record["project"], record["params"], record["data"]
    op = record["operation"]
    proof = params["provenance"]
    if op == "instrument_method":
        current = _instrument(store, project, record["id"], kind)
        if current["output_sha256"] != proof["output_sha256"]:
            raise ValueError("仪器方法已变化，请重新打开。")
        if params.get("reference"):
            previous = _instrument(store, project, params["reference"], kind)
            if (previous["output_sha256"] != params["reference_sha256"]
                    or previous["title"] != params["reference_title"]):
                raise ValueError("对照方法版本与归档不一致。")
        return {}
    if op == "pls":
        source, model, _ = _source(store, project, record["id"])
        if source["params"] != params:
            raise ValueError("PLS1 来源已变化，请重新打开。")
        _pls_chain(store, source)
        return {}
    comparison = data["vendor_comparison"]
    _attachment(data, comparison["sha256"])
    source, model, _ = _source(store, project, comparison["source_result"])
    verify_calibration(store, source)
    origin = source["params"]["provenance"]
    if (any(params.get(k) != v for k, v in comparison.items())
            or proof.get("parent") != source["id"] or source["asset"] != record["asset"]
            or source["operation"] != comparison["operation"] or proof["inputs"] != origin["inputs"]
            or comparison["source_sha256"] != origin["output_sha256"]
            or comparison["source_version"] != origin["version"]
            or any(model[k] != comparison[k] for k in ("model_sha256", "analyte", "unit"))):
        raise ValueError("厂商对照与原定量版本、模型或输入记录不一致。")
    if source["operation"] == "pls":
        _pls_chain(store, source)
    method = comparison.get("method_record")
    if method and method != _instrument(store, project, method["id"], kind):
        raise ValueError("厂商对照引用的仪器方法不一致。")
    return {k:model[k] for k in ("qc_status", "test_status", "gates", "reconstruction", "source") if k in model}


def method_text(record):
    data = record["data"]
    if record["operation"] == "pls":
        from .pls_plot import method
        return " ".join(method(data, figure=False))
    if record["operation"] == "vendor_comparison":
        from .vendor_plot import method
        text = " ".join(method(data, figure=False))
        if blocked(record.get("local_checks", {})):
            text += " 本地定量的复核条件未通过，配对结果只作诊断。"
        return text
    params = record["params"]
    method = data["method"]
    mode = {"embedded":"原谱内嵌参数", "opaque":"专有方法附件，仅归档",
            "exchange":"公开参数交换表"}[method["mode"]]
    identity = " · ".join(filter(None, (method["vendor"], method["model"], method["software"], method["firmware"])))
    lines = [f"{method['title']} · {identity}。{mode}，可读参数 {len(method['fields'])} 项。",
             "未执行厂商方法，未判定方法等效。"]
    if params.get("reference"):
        if any(r["parameter"] == "SHA-256" and r["change"].startswith("摘要") for r in data["rows"]):
            detail = data["rows"][0]["change"] + "，无法据此判断参数是否相同"
        else:
            changes = sum(row["change"] != "未变化" for row in data["rows"])
            detail = f"按分区和参数名核对，文字或单位有差异、增加或移除共 {changes} 项"
        lines.append(f"与「{params['reference_title']}」对照，{detail}。")
    return "".join(lines)


def blocked(model):
    return (model.get("qc_status") != "pass" or model.get("test_status", "pass") != "pass"
            or bool(model.get("gates")) or model.get("reconstruction", {}).get("status", "pass") != "pass")


def local_trace(record):
    data, op = record["data"], record["operation"]
    if op == "pls":
        model = data["pls"]
        return {k:model[k] for k in ("model_sha256", "source", "components", "folds", "max_rmsep",
                                    "tolerance_pct", "gates", "qc_status", "test_status") if k in model}
    if op == "vendor_comparison":
        ref = data[op]
        return dict({k:ref[k] for k in ("sha256", "source_result", "source_version", "source_sha256",
                                       "model_sha256", "method_record", "absolute", "relative_pct") if k in ref},
                    local_checks=record.get("local_checks", {}))
    params = record["params"]
    return {k:params[k] for k in ("mode", "format", "sha256", "reference", "reference_sha256",
                                  "profile_id", "profile_revision") if k in params}
