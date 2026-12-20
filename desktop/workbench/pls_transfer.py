"""Reconstruct native PLS1 calibrations from local originals, never from external weights."""
import base64
from hashlib import sha256
import json
import math
import re

from . import analysis, pls, quantitation
from .store import input_record

_LIMIT = 8 * 1024 * 1024
_LOCKED = ("standard", "test")
_METHOD = (*pls._METHOD, "max_rmsep", "tolerance_pct")


def _distinct(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("PLS1 记录含重复字段。")
    return result


def _equal(actual, expected):
    # Compare only the known shape. Do not turn arbitrary JSON arrays into matrices.
    if type(actual) is dict:
        return (type(expected) is dict and actual.keys() == expected.keys()
                and all(_equal(v, expected[k]) for k, v in actual.items()))
    if type(actual) is list:
        return (type(expected) is list and len(actual) == len(expected)
                and all(_equal(a, b) for a, b in zip(actual, expected)))
    if type(actual) is float:
        return (type(expected) in (int, float) and -1e308 < expected < 1e308
                and math.isclose(actual, expected, rel_tol=1e-8, abs_tol=1e-10))
    return type(actual) is type(expected) and actual == expected


def _identity(proof):
    return {k: v for k, v in proof.items() if k not in ("name", "id", "instrument_source")} | {
        "instrument": quantitation._instrument(proof)}


def _match(db, anchor, proof):
    with db.connect() as conn:
        candidates = conn.execute(
            "SELECT id FROM assets WHERE project=? AND sha256=? AND kind=?",
            (anchor["project"], proof["sha256"], anchor["kind"])).fetchall()
    matches = []
    for candidate in candidates:
        local = db.asset(anchor["project"], candidate[0])
        if _identity(input_record(local)) == _identity(proof):
            matches.append(local["id"])
            if len(matches) > 1:
                break
    if len(matches) != 1:
        raise ValueError("标准样或独立测试谱缺失、匹配不唯一或测量记录不同。请核对原件、选块和条件。")
    return matches[0]


def _parse(db, anchor, transfer):
    if not isinstance(transfer, str) or not 0 < len(transfer) <= ((_LIMIT+2)//3)*4:
        raise ValueError("请选择不超过 8 MiB 的 pls-model.json。")
    raw = base64.b64decode(transfer, validate=True)
    if len(raw) > _LIMIT:
        raise ValueError("模型记录超过 8 MiB。")
    doc = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_distinct)
    # Reject non-finite JSON extensions and unpaired Unicode surrogates.
    json.dumps(doc, ensure_ascii=False, allow_nan=False).encode()
    q = doc["pls"]
    if (doc["method"] != "pls" or doc["algorithm"] != "PLS1" or q["algorithm"] != pls._VERSION
            or doc["vendor_compatible"] is not False or doc["experimental"] is not True
            or doc["axis"] != analysis.AXIS[anchor["kind"]]
            or not re.fullmatch("[0-9a-f]{32}", doc["result"])
            or type(doc["version"]) is not int or not 1 <= doc["version"] <= 2**31-1
            or not re.fullmatch("[0-9a-f]{64}", doc["model_sha256"])
            or q["model_sha256"] != doc["model_sha256"]):
        raise ValueError("仅支持本工具相同算法版本与光谱技术的 PLS1 模型记录。")
    samples = doc["samples"]
    if not isinstance(samples, list) or not 4 <= len(samples) <= 100:
        raise ValueError("PLS1 模型的来源样品数量无效。")
    original = pls._settings({**doc["params"], "samples": samples}, samples[0]["asset"])
    if any(original[k] != q[k] for k in _METHOD):
        raise ValueError("模型记录的方法设置不一致。")
    for records in (doc["inputs"], q["readings"], doc["rows"]):
        if not isinstance(records, list) or len(records) != len(samples):
            raise ValueError("模型缺少完整来源或验证记录。")
    proofs = {p["id"]: p for p in doc["inputs"]}
    if len(proofs) != len(samples):
        raise ValueError("模型来源重复。")
    locked, previous, groups = {}, set(), {}
    for item, reading, row in zip(original["samples"], q["readings"], doc["rows"]):
        proof = proofs[item["asset"]]
        if (proof["kind"] != anchor["kind"] or not re.fullmatch("[0-9a-f]{64}", proof["sha256"])
                or not re.fullmatch("[0-9a-f]{64}", reading["feature_sha256"])
                or item["asset"] != reading["asset"] or item["role"] != row["role"]
                or item["group"] != row["group"] or item.get("concentration") != row["reference"]):
            raise ValueError("来源谱、分组或参考浓度与模型表不一致。")
        groups[pls._key(item["group"])] = (item["role"], item.get("concentration"))
        previous.add(reading["feature_sha256"])
        previous.add(proof["sha256"])
        if item["role"] in _LOCKED:
            key = _match(db, anchor, proof)
            if key in locked:
                raise ValueError("多条来源指向同一本地原件。")
            locked[key] = (dict(item, asset=key), row, reading)
    if len({r[0]["concentration"] for r in locked.values() if r[0]["role"] == "test"}) < 2:
        raise ValueError("跨项目重建需要至少两个浓度的原独立测试集。")
    params = {k: original[k] for k in _METHOD}
    params["samples"] = [v[0] for v in locked.values()]
    info = dict(result=doc["result"], version=doc["version"], model_sha256=doc["model_sha256"],
                sha256=sha256(raw).hexdigest())
    return params, info, doc, locked, previous, groups


def _load(db, anchor, transfer):
    try:
        return _parse(db, anchor, transfer)
    except (KeyError, TypeError, IndexError, AttributeError, RecursionError, OverflowError,
            UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("PLS1 模型文件损坏或格式不受支持。") from exc


def prepare(db, anchor, transfer):
    params, info, *_ = _load(db, anchor, transfer)
    return dict(info, params=params)


def reconstruct(db, anchor, options):
    params, info, doc, locked, previous, groups = _load(db, anchor, options["transfer"])
    selected = pls._settings({k: v for k, v in options.items() if k != "transfer"}, anchor["id"])
    records = selected["samples"]
    if ("source_result" in selected or any(selected[k] != params[k] for k in _METHOD)
            or {s["asset"]: s for s in records if s["role"] in _LOCKED}
            != {key: value[0] for key, value in locked.items()}):
        raise ValueError("重建时不能更换方法、验收限值、标准样或独立测试集。")
    if not any(s["role"] == "qc" for s in records):
        raise ValueError("重建时需加入本批独立质控谱。")
    for s in records:
        key = pls._key(s["group"])
        if key in groups and (s["role"], s.get("concentration")) != groups[key]:
            raise ValueError("原实物组不能改作其他用途或更改参考浓度。")

    # This is a fresh local fit. The imported numbers are comparison targets only.
    canonical, data, proofs = pls.calculate(db, anchor, selected)
    q = data["pls"]
    hashes = {p["id"]: p["sha256"] for p in proofs}
    for row, reading in zip(data["rows"], q["readings"]):
        key = reading["asset"]
        if key in locked:
            _, prior, signal = locked[key]
            if (signal["feature_sha256"] != reading["feature_sha256"]
                    or any(not _equal(row[k], prior.get(k)) for k in ("predicted", "cv_predicted", "fold"))):
                raise ValueError("重算的标准谱或独立测试预测与原记录不同。")
        elif reading["feature_sha256"] in previous or hashes[key] in previous:
            raise ValueError("请使用本批新测的质控谱和未知样，不能重复使用原记录中的响应。")
    try:
        same = (q["model_sha256"] == info["model_sha256"] and _equal(q["model"], doc.get("model"))
                and _equal(data["metrics"], doc.get("metrics")))
    except (OverflowError, RecursionError) as exc:
        raise ValueError("模型系数或评价指标超出可核对范围。") from exc
    if not same:
        raise ValueError("重建的模型摘要、系数或评价指标不一致。不使用附件系数进行预测。")
    q["reconstruction"] = info
    data["warnings"].append("由本地标准谱重建 PLS1，已比对原独立测试预测。附件摘要无法证明作者身份，"
                            "请核对记录来源和本批独立质控。")
    return canonical, data, proofs
