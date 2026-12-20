"""Review the same archived calibrations for individual and workflow predictions."""
import json

from . import linear_model, pls, quantitation
from .calibration_drift import _verified

_RETAIN = {"quantitation": {"blank", "standard"}, "pls": {"standard", "test"}}
METHOD_KEYS = {"quantitation": (*quantitation._METHOD, "tolerance_pct"),
         "pls": (*pls._METHOD, "tolerance_pct", "max_rmsep")}


def locked(record):
    """Take settings and reference roles only from the archived result."""
    op = record["operation"]
    if op not in _RETAIN:
        raise ValueError("请选择本项目已保存的线性外标或 PLS1 模型。")
    data, trace = _verified(record)
    method = data[op]
    params = record["params"]
    if (trace["method"] != op or any(method[k] != params[k] for k in METHOD_KEYS[op])
            or method.get("source", {}).get("result") != params.get("source_result")):
        raise ValueError("模型输出与存档设置不一致。")
    fixed = []
    proofs = {p["id"]: p for p in trace["inputs"]}
    if len(proofs) != len(params["samples"]) or len(proofs) != len(trace["inputs"]):
        raise ValueError("缺少定量样品来源。")
    for sample, row, reading in zip(params["samples"], data["rows"], method["readings"], strict=True):
        key = sample["asset"]
        if (key not in proofs or key != reading["asset"] or sample["role"] != row["role"]
                or sample.get("concentration") != row["reference"] or proofs[key]["name"] != row["name"]
                or op == "pls" and sample["group"] != row["group"]):
            raise ValueError("归档样品、用途、组别或浓度与定量读数不一致。")
        if sample["role"] in _RETAIN[op]:
            fixed.append(dict(sample))
    if not any(s["role"] == "standard" for s in fixed):
        raise ValueError("原模型缺少标准样。")
    return method, trace, fixed


def check_batch(db, project, operation, params, data, inputs):
    """A refit with identical training data must not clear an old QC for new unknowns.

    Preserve the ability to recalculate the original measurements. A saved
    model prediction or a PLS transfer is always a new batch, even when the
    requested rows happen to match a previous one.
    """
    method = data[operation]
    digest = method["model_sha256"]
    if "source_result" not in params and not (operation == "pls" and "reconstruction" in method):
        selected = {s["asset"]: s for s in params["samples"]}
        if not {"qc", "unknown"} <= {s["role"] for s in selected.values()}:
            return
        existing = False
        for row in db.execute("""SELECT params, data FROM results WHERE project=? AND operation=?
                                  AND json_extract(data,?)=?""",
                              (project, operation, f"$.{operation}.model_sha256", digest)):
            existing = True
            previous = json.loads(row["params"])
            if selected != {s["asset"]: s for s in previous["samples"]}:
                continue
            _, trace, _ = locked(dict(operation=operation, params=previous, data=json.loads(row["data"])))
            if {p["id"]: p for p in inputs} == {p["id"]: p for p in trace["inputs"]}:
                return
        if not existing:
            return
    if operation == "pls":
        check_pls_history(db, project, params, data, inputs)
    else:
        linear_model.check_history(db, project, digest, params, inputs)


def check_pls_history(db, project, params, data, inputs):
    """Called at preview and under BEGIN IMMEDIATE just before archiving a prediction."""
    samples = {s["asset"]: s for s in params["samples"]}
    roles = {linear_model._material(p): samples[p["id"]] for p in inputs}
    if len(roles) != len(samples):
        raise ValueError("同一原始采集的不同谱块或派生文件不能作为独立样品。")
    # Re-exporting the same measured channel can change the container and byte hash.
    # Match the unscaled interpolated response only for this exact calibration.
    signals = {}
    for reading in data["pls"]["readings"]:
        item = samples[reading["asset"]]
        if signals.setdefault(reading["feature_sha256"], item) is not item and item["role"] == "qc":
            raise ValueError("本批质控响应完全重复，请核对是否为独立测量。")
    groups = {pls._key(s["group"]): (s["role"], s.get("concentration")) for s in samples.values()}
    source = params.get("source_result")
    found = False
    for row in db.execute("""SELECT id,params,data FROM results WHERE project=? AND operation='pls'
                              AND json_extract(data,'$.pls.model_sha256')=?""",
                          (project, data["pls"]["model_sha256"])):
        prior = dict(params=json.loads(row["params"]), data=json.loads(row["data"]), operation="pls")
        model, trace, _ = locked(prior)
        if row["id"] == source:
            link = data["pls"]["source"]
            if (link["result"] != source or link["version"] != trace["version"]
                    or link["output_sha256"] != trace["output_sha256"] or model["model"] != data["pls"]["model"]):
                raise ValueError("模型来源或系数变化，请重新预览。")
            found = True
        old = {p["id"]: linear_model._material(p) for p in trace["inputs"]}
        for sample, reading in zip(prior["params"]["samples"], model["readings"], strict=True):
            group = pls._key(sample["group"])
            if group in groups and groups[group] != (sample["role"], sample.get("concentration")):
                raise ValueError("同一 PLS1 实物组不能跨批更换用途或浓度。")
            for current in (roles.get(old[sample["asset"]]), signals.get(reading["feature_sha256"])):
                if current is None:
                    continue
                if current["role"] == "qc":
                    raise ValueError("该模型已使用过这份质控原谱或相同响应，请选择本批独立测量。")
                if current["role"] != sample["role"] or pls._key(current["group"]) != group:
                    raise ValueError("同一原始采集不能跨批更换用途或实物组。")
    if source is not None and not found:
        raise ValueError("未找到对应的 PLS1 标定来源。")
