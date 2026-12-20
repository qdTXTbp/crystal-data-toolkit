"""Experimental, group-aware PLS1 calibration of archived Raman, IR and UV–Vis spectra."""
from bisect import bisect_left, bisect_right
from hashlib import sha256
import json
import unicodedata

import numpy as np

from . import analysis, gem_windows, pls_model, quantitation as linear
from .gemology import absorbance
from .store import name

_VERSION = "spectral-pls1-1"
_METHOD = ("analyte", "unit", "signal", "channel", "lo", "hi", "points", "transform", "scale",
           "components", "folds")


def _key(value):
    return unicodedata.normalize("NFKC", value).strip().casefold()


def _sample_list(records):
    if not isinstance(records, list):
        raise ValueError("请逐件指定样品角色和实物分组。")
    groups, ids, samples = {}, set(), []
    for item in records:
        if not isinstance(item, dict) or not isinstance(item.get("asset"), str) or not item["asset"]:
            raise ValueError("PLS 样品原件记录不完整。")
        role, asset = item.get("role"), item["asset"]
        if asset in ids or role not in ("standard", "test", "qc", "unknown"):
            raise ValueError("同一原件不能重复选择，请核对样品角色。")
        ids.add(asset)
        if not isinstance(item.get("group"), str):
            raise ValueError("请按同一实物的重复测量分组。")
        group = name(item["group"], "实物组名", 80)
        key = _key(group)
        if not key or any(unicodedata.category(c).startswith("C") for c in key):
            raise ValueError("组名不能含不可见控制字符。")
        record = dict(asset=asset, role=role, group=group)
        ref = None
        if role != "unknown":
            ref = linear._number(item.get("concentration"), "参考浓度")
            if ref < 0 or (role == "qc" and ref == 0):
                raise ValueError("参考浓度必须非负，质控浓度必须为正。")
            record["concentration"] = ref
        if set(record) != set(item):
            raise ValueError("未知样不应填写参考浓度，请核对字段。")
        if groups.setdefault(key, (role, ref)) != (role, ref):
            raise ValueError(f"组 {group} 跨越不同用途或浓度，请按实物重新分组。")
        samples.append(record)
    return samples


def _settings(options, anchor):
    if not isinstance(options, dict) or options.get("confirmed") is not True:
        raise ValueError("请核对测量条件、光程、信号单位与独立样品分组。")
    if set(options) - {"source_result"} != {*_METHOD, "samples", "max_rmsep", "tolerance_pct", "confirmed"}:
        raise ValueError("PLS 方法参数不完整或含未知字段。")
    if (options["signal"] not in tuple(linear._SIGNALS) or type(options["scale"]) is not bool
            or options["transform"] not in ("none", "linear", "snv")):
        raise ValueError("请指定支持的信号、预处理和变量缩放方式。")
    result = dict(scale=options["scale"], signal=options["signal"], transform=options["transform"],
                  confirmed=True)
    for field, label, length in (("unit", "浓度单位", 32), ("analyte", "待测组分", 80)):
        if not isinstance(options[field], str):
            raise ValueError(f"请填写{label}。")
        result[field] = name(options[field], label, length)
    for field, low, high, label in (("channel", 0, analysis.MAX_CHANNELS - 1, "通道序号"),
                                    ("folds", 2, 10, "折数"), ("points", 5, 4096, "公共网格点数"),
                                    ("components", 1, 12, "PLS 成分数")):
        value = options[field]
        if type(value) is not int or not low <= value <= high:
            raise ValueError(f"{label}应为 {low}–{high} 的整数。")
        result[field] = value
    for key in ("lo", "hi", "max_rmsep", "tolerance_pct"):
        result[key] = linear._number(options[key], key)
    if not result["lo"] < result["hi"] or not 0 < result["tolerance_pct"] <= 100 or result["max_rmsep"] <= 0:
        raise ValueError("请核对区间、正的 RMSEP 上限和 (0,100] 的回收率容差。")
    if not isinstance(options["samples"], list) or not 4 <= len(options["samples"]) <= 100:
        raise ValueError("请选择 4–100 份同技术光谱。")
    samples = _sample_list(options["samples"])
    standards = [s for s in samples if s["role"] == "standard"]
    if (anchor not in {s["asset"] for s in samples}
            or len({_key(s["group"]) for s in standards}) < max(4, result["folds"])
            or len({s["concentration"] for s in standards}) < 3):
        raise ValueError("须包含当前原件。标准样至少三个浓度、四个独立组，组数不能少于折数。")
    result["samples"] = samples
    if "source_result" in options:
        if not isinstance(options["source_result"], str) or not options["source_result"].strip():
            raise ValueError("请指定已保存的模型版本。")
        result["source_result"] = options["source_result"]
    return result


def _features(db, asset, params, meta, grid):
    xs, ys, label, channel = gem_windows.series(asset, params)
    signal = linear._check_signal(db, asset, meta, channel, label, params["signal"])
    lo, hi = params["lo"], params["hi"]
    if lo < xs[0] or hi > xs[-1]:
        raise ValueError("实测范围未覆盖所选区间，不能外推。")
    count = bisect_right(xs, hi) - bisect_left(xs, lo)
    if count < len(grid):
        raise ValueError(f"此区间仅有 {count} 个实测点，请降低公共点数或扩大范围。")
    a, b = bisect_right(xs, lo) - 1, bisect_left(xs, hi)
    if gem_windows.affected(meta.get("quality"), channel, xs[a], xs[b]):
        raise ValueError("所选区间含掩蔽或补值记录，不能用于 PLS。")
    values = ys[a:b+1]
    if params["signal"] in ("percent", "fraction"):
        values = absorbance(values, params["signal"])
    y = np.interp(grid, xs[a:b+1], values)
    if not np.isfinite(y).all() or np.max(np.abs(y)) >= 1e100:
        raise ValueError("谱强度超出可计算范围。")
    fingerprint = sha256(y.astype("<f8").tobytes()).hexdigest()
    if params["transform"] == "linear":
        y -= np.linspace(y[0], y[-1], len(y))
    elif params["transform"] == "snv":
        std = y.std(ddof=1)
        if std <= np.finfo(float).eps * 32 * np.max(np.abs(y)):
            raise ValueError("谱带变化不足，不能使用 SNV。")
        y = (y - y.mean()) / std
    return dict(features=y, feature_sha256=fingerprint, channel_label=label, count=count,
                signal=signal, note="")


def _digest(params, proofs, readings):
    training = []
    for sample, proof, reading in zip(params["samples"], proofs, readings):
        if sample["role"] == "standard":
            training.append(dict(sha256=proof["sha256"], conditions=proof["conditions"],
                                 group=_key(sample["group"]), concentration=sample["concentration"],
                                 block=proof.get("opus", {}).get("id"), feature=reading["feature_sha256"],
                                 **linear._instrument(proof)))
    training.sort(key=lambda s: (s["sha256"], s["feature"]))
    payload = dict(method={k: params[k] for k in _METHOD}, kind=proofs[0]["kind"],
                   algorithm=_VERSION, training=training)
    return sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()).hexdigest()


def _reuse(db, anchor, params, inputs, readings, standard, grid):
    """Recover a saved model from this project. No deserialization of executable objects."""
    from .calibration_reuse import locked
    source = db.result(anchor["project"], params["source_result"])
    # The original anchor may have been the former batch's control or unknown.
    # Re-anchor only to a retained standard, verified against the archive below.
    changed = any(params["samples"][i]["asset"] == anchor["id"] for i in standard)
    if source["operation"] != "pls" or (source["asset"] != anchor["id"] and not changed):
        raise ValueError("请使用当前原件下的 PLS1 结果。")
    saved, trace, _ = locked(source)
    data = source["data"]
    method = (*_METHOD, "tolerance_pct", "max_rmsep")
    if saved["algorithm"] != _VERSION or any(params[k] != saved[k] for k in method):
        raise ValueError("沿用模型时不能改变标定设置或验收限值，请另建模型。")
    if _digest(params, inputs, readings) != saved["model_sha256"]:
        raise ValueError("标定来源或响应与已保存的模型不符。")

    retained = {}
    previous = {}
    old_groups = {}
    for row, reading in zip(data["rows"], saved["readings"], strict=True):
        key = reading["asset"]
        previous[key] = (row, reading)
        old_groups[_key(row["group"])] = (row["role"], row["reference"])
        if row["role"] in ("standard", "test"):
            retained[key] = row
    if set(retained) != {r["asset"] for r in params["samples"] if r["role"] in ("standard", "test")}:
        raise ValueError("已锁定的标准样和独立测试集不能增删。")
    refs = {proof["id"]: proof for proof in trace["inputs"]}
    for item, reading, proof in zip(params["samples"], readings, inputs):
        key = item["asset"]
        group = _key(item["group"])
        identity = (item["role"], item.get("concentration"))
        if group in old_groups and old_groups[group] != identity:
            raise ValueError("同一实物组不能跨版本更换用途或参考浓度。")
        if key in previous:
            row, prior = previous[key]
            if (identity != (row["role"], row["reference"]) or group != _key(row["group"])
                    or refs.get(key) != proof or reading["feature_sha256"] != prior["feature_sha256"]):
                raise ValueError("已使用过的谱不能更换组别、用途、参考浓度或测量记录。")

    stored = saved["model"]
    if not np.array_equal(grid, stored["grid"]):
        raise ValueError("模型的原始谱轴与本次网格不同。")
    model = pls_model.Model(
        np.asarray(stored["center"]), np.asarray(stored["scale"]), stored["response_mean"],
        np.asarray(stored["weights"]), np.asarray(stored["loadings"]), np.asarray(stored["coefficients"]))
    training = [retained[params["samples"][i]["asset"]] for i in standard]
    archived = dict(result=source["id"], version=trace["version"], output_sha256=trace["output_sha256"],
                    origin=saved.get("source", {}).get("origin", source["id"]))
    return ((model, stored, dict(data["metrics"]), [row["cv_predicted"] for row in training],
             [row["fold"] for row in training], saved["validation"]), archived)


def _process(db, anchor, params, inputs, readings, grid, warnings):
    samples = params["samples"]
    x = np.stack([s.pop("features") for s in readings])
    # Also catch copies re-encoded under another name or in another container.
    fingerprints = {}
    for sample, reading in zip(samples, readings):
        key = _key(sample["group"])
        if fingerprints.setdefault(reading["feature_sha256"], key) != key:
            raise ValueError("不同实物组在所选窗口的信号完全相同，请排查重复或信息泄漏。")
    standard = sorted((i for i, r in enumerate(samples) if r["role"] == "standard"),
                      key=lambda i: (_key(samples[i]["group"]), readings[i]["feature_sha256"]))
    levels = np.array([samples[i]["concentration"] for i in standard])
    labels = [_key(samples[i]["group"]) for i in standard]
    source = None
    if params.get("source_result"):
        calibration, source = _reuse(db, anchor, params, inputs, readings, standard, grid)
    else:
        calibration = pls_model.train(x[standard], levels, labels, params, grid)
    fit, model, metrics, cv, folds, diagnostics = calibration
    pred, error = fit.predict(x)
    distances = error / model["distance_limit"]
    if not np.isfinite(distances).all() or not np.isfinite(pred).all():
        raise ValueError("预测不稳定，请核对变量范围和有效成分数。")
    low, high = float(levels.min()), float(levels.max())
    rows = []
    for i, item in enumerate(samples):
        reference = item.get("concentration")
        value = float(pred[i])
        rows.append(dict(name=inputs[i]["name"], group=item["group"], role=item["role"],
                         reference=reference, predicted=value,
                         residual=value-reference if reference is not None else None,
                         cv_predicted=None, fold=None, recovery_pct=None, distance=float(distances[i]),
                         status=""))
    for i, fold, value in zip(standard, folds, cv):
        rows[i].update(fold=int(fold), cv_predicted=float(value), status="标准样 · 分组折外预测")

    test = [i for i, row in enumerate(rows) if row["role"] == "test"]
    controls = [r for r in rows if r["role"] == "qc"]
    if test:
        reference = np.array([rows[i]["reference"] for i in test])
        metrics["rmsep"], metrics["bias"], _ = pls_model.errors(
            reference, pred[test], [_key(samples[i]["group"]) for i in test])
    test_status = "missing" if len({rows[i]["reference"] for i in test}) < 2 else "pass"
    if test_status == "pass" and metrics["rmsep"] > params["max_rmsep"]:
        test_status = "fail"
    for i in test:
        row = rows[i]
        row["status"] = "独立测试"
        if row["distance"] > 1 or not all(linear._within(row[k], low, high)
                                            for k in ("reference", "predicted")):
            row["status"] = "独立测试超出标定范围或谱域"
            test_status = "fail"

    qc_status = "pass" if controls else "missing"
    for row in controls:
        recovery = 100 * row["predicted"] / row["reference"]
        row["recovery_pct"] = recovery
        if row["distance"] > 1 or not all(linear._within(row[k], low, high)
                                          for k in ("reference", "predicted")):
            row["status"] = "质控超出标定范围或谱域"
            qc_status = "fail"
        elif not linear._within(recovery, 100-params["tolerance_pct"], 100+params["tolerance_pct"]):
            row["status"] = "回收率超出容差"
            qc_status = "fail"
        else:
            row["status"] = "质控通过"
    gates = []
    if metrics["q2"] is None or metrics["q2"] <= 0:
        gates.append("分组交叉验证 Q² 未超过 0")
    if test_status != "pass":
        gates.append("独立测试至少需要两个浓度" if test_status == "missing" else "独立测试未通过")
    if qc_status != "pass":
        gates.append("缺少独立质控" if qc_status == "missing" else "质控未通过")
    if gates:
        warnings.append("、".join(gates) + "，不报告未知样浓度。")
    for row in rows:
        if row["role"] != "unknown":
            continue
        problems = list(gates)
        if row["distance"] > 1:
            problems.append("谱域外")
        if not linear._within(row["predicted"], low, high):
            problems.append("超出标定浓度范围")
        if problems:
            row.update(predicted=None, status="、".join(problems))
        else:
            row["status"] = "区间内预测（实验性）"
    outside = sum(r["distance"] > 1 for r in rows)
    if outside:
        warnings.append(f"{outside} 份谱的重构误差超过折外标准谱上限，请检查基质或仪器变化。")
    method = {k: v for k, v in params.items() if k not in ("samples", "confirmed")}
    method.update(model=model, model_sha256=_digest(params, inputs, readings), algorithm=_VERSION,
                  range=[low, high], qc_status=qc_status, test_status=test_status,
                  validation=diagnostics, readings=readings, gates=gates)
    if source:
        method["source"] = source
    accepted = sum(row["role"] == "unknown" and row["predicted"] is not None for row in rows)
    summary = (f"{params['analyte']} · PLS1（实验性） · {len(labels)} 条标准谱 / {metrics['groups']} 组 · "
               f"RMSECV {metrics['rmsecv']:.5g} {params['unit']} · {accepted} 份未知样给出预测")
    return dict(summary=summary, axis=analysis.AXIS[inputs[0]["kind"]], metrics=metrics,
                rows=rows, warnings=warnings, pls=method)


def review_digest(anchor, params, data, inputs):
    payload = [anchor["project"], anchor["id"], params, data, inputs]
    return sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def calculate(db, anchor, options, *, group_prediction=False):
    if isinstance(options, dict) and "transfer" in options:
        from . import pls_transfer
        if group_prediction:
            raise ValueError("请先在本项目复核并保存重建结果，再用于工作流。")
        params, data, inputs = pls_transfer.reconstruct(db, anchor, options)
    else:
        params, data, inputs = _calculate(db, anchor, options)
    from .calibration_reuse import check_batch
    with db.connect() as connection:
        check_batch(connection, anchor["project"], "pls", params, data, inputs)
    return params, data, inputs


def _calculate(db, anchor, options):
    params = _settings(options, anchor["id"])
    grid = np.linspace(params["lo"], params["hi"], params["points"])
    if np.any(np.diff(grid) <= 0):
        raise ValueError("网格不递增，请核对坐标范围与点数。")
    warnings = ["PLS1 实验性模型。折外误差和独立测试需分开解读，请勿按测试集结果反复调参。"]
    try:
        with np.errstate(invalid="raise", divide="raise", over="raise"):
            inputs, readings = linear.collect(db, anchor, params, warnings,
                lambda store, asset, config, meta: _features(store, asset, config, meta, grid))
            data = _process(db, anchor, params, inputs, readings, grid, warnings)
            json.dumps(data, allow_nan=False)
    except (FloatingPointError, OverflowError, ZeroDivisionError, np.linalg.LinAlgError) as exc:
        raise ValueError("PLS 数值不稳定，请核对浓度和光谱量级、成分数及组内重复记录。") from exc
    inputs.sort(key=lambda r: r["id"] != anchor["id"])
    return params, data, inputs
