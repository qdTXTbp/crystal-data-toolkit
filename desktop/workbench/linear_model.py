"""Use an archived external-standard line without fitting it to the new batch."""
import json
import math
from statistics import fmean

from . import quantitation as linear, method_reconstruction as rebuild
from .calibration_drift import _verified

_TRAIN = {"standard", "blank"}
_LOCK = (*linear._METHOD, "tolerance_pct")
_STATS = ("slope", "intercept", "slope_err", "intercept_err", "r2", "s", "n")


def _archive(record):
    if record["operation"] != linear.OP:
        raise ValueError("请选择同一项目的线性外标结果。")
    data, trace = _verified(record)
    params, q = record["params"], data[linear.OP]
    proofs = {p["id"]: p for p in trace["inputs"]}
    if (trace.get("method") != linear.OP or q.get("algorithm") != "spectral-ols-1"
            or len(proofs) != len(trace["inputs"]) or len(proofs) != len(params["samples"])
            or any(q[k] != params[k] for k in _LOCK)
            or params.get("source_result") != q.get("source", {}).get("result")):
        raise ValueError("原模型的版本、方法或来源不一致。")
    saved = {}
    for item, row, read in zip(params["samples"], data["rows"], q["readings"], strict=True):
        key = read["asset"]
        if (key not in proofs or key in saved or item["asset"] != key or item["role"] != row["role"]
                or item.get("concentration") != row["reference"] or row["name"] != proofs[key]["name"]
                or row["response"] != read["raw_response"] - q["blank_mean"]):
            raise ValueError("归档响应、浓度与样品用途不一致。")
        saved[key] = (item, proofs[key], read)
    if linear._digest(params, [proofs[k] for k in saved], q["readings"]) != q["model_sha256"]:
        raise ValueError("标定原件或方法与模型摘要不符。")
    return q, trace, saved


def _link(record, q, trace):
    return dict(result=record["id"], version=trace["version"], output_sha256=trace["output_sha256"],
                origin=q.get("source", {}).get("origin", record["id"]))


def verify_source(store, record):
    """Walk every link, including predictions anchored on a different standard."""
    seen = {record["id"]}
    q, _, current = _archive(record)
    from .store import input_record
    for key, (_, proof, _) in current.items():
        if input_record(store.asset(record["project"], key)) != proof:
            raise ValueError("沿用外标的原谱或实验条件已发生变化，请核对归档记录。")
    training = {k: v for k, v in current.items() if v[0]["role"] in _TRAIN}
    while "source" in q:
        link = q["source"]
        if link["result"] in seen:
            raise ValueError("外标模型来源存在循环。")
        seen.add(link["result"])
        parent = store.result(record["project"], link["result"])
        base, trace, previous = _archive(parent)
        if (link != _link(parent, base, trace)
                or "method_result" in record["params"] or not rebuild.reusable(base)
                or q.get("reconstruction") != base.get("reconstruction")
                or training != {k: v for k, v in previous.items() if v[0]["role"] in _TRAIN}
                or any(q[k] != base[k] for k in (*_LOCK, "model_sha256", "range", "blank_mean"))
                or record["data"]["metrics"] != parent["data"]["metrics"]):
            raise ValueError("沿用模型与来源的版本、摘要或系数不符。")
        record, q = parent, base
    rebuild.verify(store, record)


def _material(proof):
    # Blocks or derivative CSVs from one raw acquisition cannot serve as a fresh control.
    return (proof.get("derivation") or {}).get("source_sha256") or proof["sha256"]


def check_history(db, project, digest, params, inputs):
    """Also called within the result write transaction to serialize concurrent confirmations."""
    current = {s["asset"]: s["role"] for s in params["samples"]}
    pending = {_material(p): current[p["id"]] for p in inputs}
    if len(pending) != len(inputs):
        raise ValueError("同一原始采集的不同谱块或派生文件不能作为独立样品。")
    cursor = db.execute("""SELECT id,params,data FROM results WHERE project=? AND operation=?
        AND json_extract(data,'$.quantitation.model_sha256')=?""", (project, linear.OP, digest))
    found = "source_result" not in params
    for row in cursor:
        prior = json.loads(row["params"])
        data, trace = _verified(dict(params=prior, data=json.loads(row["data"])))
        found |= row["id"] == params.get("source_result")
        old = {proof["id"]: _material(proof) for proof in trace["inputs"]}
        for sample, reading in zip(data["rows"], data[linear.OP]["readings"], strict=True):
            role = pending.get(old[reading["asset"]])
            if role and role != sample["role"]:
                raise ValueError("同一模型下的原谱不能跨批次更换标准、空白、质控或未知样用途。")
            if role == "qc":
                raise ValueError("该模型已使用过这份质控原谱。请加入本批独立测量的质控样。")
    if not found:
        raise ValueError("当前项目找不到已核对的标定来源。")


def inverse_stats(standards):
    # Older spectral-ols-1 archives kept all training pairs, but omitted these two moments.
    n = len(standards)
    center = sum(x for x, _ in standards) / n
    stats = dict(mean_y=sum(y for _, y in standards) / n,
                 sxx=sum((x-center)**2 for x, _ in standards))
    if not all(math.isfinite(v) for v in stats.values()) or stats["sxx"] <= 0:
        raise ValueError("标定反算所需的离差平方和或平均响应无效。")
    return stats


def load(store, anchor, params, inputs, readings):
    source = store.result(anchor["project"], params["source_result"])
    q, trace, archived = _archive(source)
    if "source" in q or "reconstruction" in q or "method_result" in source["params"]:
        verify_source(store, source)
    if not rebuild.reusable(q):
        raise ValueError("原交换方法重建偏差或独立质控未通过，不能沿用此结果。")
    if any(params[k] != q[k] for k in _LOCK):
        raise ValueError("沿用外标模型时不能改变方法、单位或质控容差。请另行标定。")
    training = {k: v for k, v in archived.items() if v[0]["role"] in _TRAIN}
    selected = {s["asset"]: (s, p, r) for s, p, r in zip(params["samples"], inputs, readings, strict=True)
                if s["role"] in _TRAIN}
    if training != selected or linear._digest(params, inputs, readings) != q["model_sha256"]:
        raise ValueError("标准、空白、参考浓度、测量条件或响应已变化，请恢复原标定组或重新标定。")
    if len(selected) == len(inputs):
        raise ValueError("请添加本批独立质控或未知样。")
    with store.connect() as db:
        check_history(db, anchor["project"], q["model_sha256"], params, inputs)
    metrics = {k: source["data"]["metrics"][k] for k in _STATS}
    standards = sorted((r["reference"], r["response"]) for r in source["data"]["rows"]
                       if r["role"] == "standard")
    stats = inverse_stats(standards)
    blanks = [v[2]["raw_response"] for v in training.values() if v[0]["role"] == "blank"]
    if (len(standards) != metrics["n"] or q["range"] != [standards[0][0], standards[-1][0]]
            or q["blank_count"] != len(blanks) or q["blank_mean"] != (fmean(blanks) if blanks else 0.)
            or stats != q.get("inverse_stats", stats)):
        raise ValueError("原标定范围、反算信息或空白不一致。")
    return dict(cal={**metrics, **stats}, blank=q["blank_mean"], source=_link(source, q, trace),
                reconstruction=q.get("reconstruction"))
