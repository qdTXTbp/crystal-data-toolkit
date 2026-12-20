"""Versioned, univariate external-standard calibration on archived spectral windows."""
from bisect import bisect_left, bisect_right
from hashlib import sha256
import json
import math
import re
from statistics import fmean

import speclib
from . import analysis, gem_windows, optical_units, spectral_bands
from .gemology import absorbance
from .store import input_record, name

OP = "quantitation"
_SIGNALS = {"absorbance": "A", "fraction": "A", "percent": "A", "counts": "counts", "intensity": "a.u."}
_METHOD = ("analyte", "unit", "signal", "channel", "lo", "hi", "feature", "baseline")
_CONDITIONS = {"instrument": "仪器", "path_mm": "光程", "integration_s": "积分时间",
               "laser_nm": "激光波长", "power_mw": "激光功率", "polarization": "偏振条件"}
_WRONG_SIGNAL = re.compile(
    r"(?<![a-z])(?:abs(?:orbance)?|od|transmi(?:ttance|ssion)|reflect(?:ance|ion)|"
    r"volts?|voltage|ht|cd|interferogram|single[ -]beam|t|r|kubelka[ -]munk)(?![a-z])"
    r"|%|透过|反射|吸光|电压|圆二色|干涉图|单通道")


def _number(value, label):
    if type(value) not in (int, float) or not -1e100 < value < 1e100:
        raise ValueError(f"{label}应为有限的有效数值。")
    return float(value)


def _settings(options):
    params = {}
    for key, label in (("analyte", "待测组分"), ("unit", "浓度单位")):
        if not isinstance(options.get(key), str):
            raise ValueError(f"请填写{label}。")
        params[key] = name(options[key], label, 80 if key == "analyte" else 32)
    for key, choices in (("feature", ("area", "height")), ("baseline", ("none", "linear")),
                         ("signal", tuple(_SIGNALS))):
        if options.get(key) not in choices:
            raise ValueError("请选择信号、定量特征和基线方式。")
        params[key] = options[key]
    channel = options.get("channel")
    if type(channel) is not int or not 0 <= channel < analysis.MAX_CHANNELS:
        raise ValueError("请选择有效的原谱通道。")
    params["channel"] = channel
    for key, label in (("lo", "区间起点"), ("hi", "区间终点"), ("tolerance_pct", "回收率容差")):
        params[key] = _number(options.get(key), label)
    if params["lo"] >= params["hi"] or not 0 < params["tolerance_pct"] <= 100:
        raise ValueError("区间起点须小于终点，回收率容差须大于 0 且不超过 100%。")
    return params


def _inputs(options, anchor):
    if not isinstance(options, dict) or options.get("confirmed") is not True:
        raise ValueError("请先确认所有光谱的信号、仪器设置、光程和测量条件可比。")
    if set(options) - {*_METHOD, "confirmed", "tolerance_pct", "samples", "source_result", "method_result"}:
        raise ValueError("定量参数含未识别字段，请重新核对方法。")
    if "method_result" in options and "source_result" in options:
        raise ValueError("重建交换方法与沿用已存模型不能同时选择。")
    params = {"confirmed": True}
    for key in ("source_result", "method_result"):
        if key in options:
            source = options[key]
            if not isinstance(source, str) or not source.strip():
                raise ValueError("请指定同一项目内保存的线性外标结果或仪器方法。")
            params[key] = source
    params.update(_settings(options))
    samples = options.get("samples")
    if not isinstance(samples, list) or not 3 <= len(samples) <= 100:
        raise ValueError("同项目一次需要 3–100 份光谱。")
    params["samples"] = []
    ids, levels = set(), set()
    for item in samples:
        if not isinstance(item, dict) or not isinstance(item.get("asset"), str):
            raise ValueError("样品记录不完整。")
        key, role = item["asset"], item.get("role")
        if key in ids or not key or role not in ("blank", "standard", "qc", "unknown"):
            raise ValueError("样品重复或用途无效，请逐件核对。")
        ids.add(key)
        record = dict(asset=key, role=role)
        if role in ("standard", "qc"):
            x = _number(item.get("concentration"), "参考浓度")
            if x < 0 or (role == "qc" and x == 0):
                raise ValueError("标准浓度须非负，质控浓度须大于零。")
            record["concentration"] = x
            if role == "standard":
                levels.add(x)
        if set(item) != set(record):
            raise ValueError("仅标准和质控样需要填写参考浓度。")
        params["samples"].append(record)
    if anchor not in ids or len(levels) < 3:
        raise ValueError("请包含当前原件，并提供至少 3 个不同浓度的标准样。")
    return params


def _check_signal(db, asset, meta, channel, label, unit):
    declared = meta.get("conditions", {}).get("intensity_unit")
    signal = analysis.instrument_signal(asset, channel)
    if unit in ("absorbance", "percent", "fraction"):
        if asset["kind"] == "raman" or signal == "RAMAN":
            raise ValueError("请使用拉曼计数或强度，不能作为透过率或吸光度。")
        optical_units.check_measurement(asset, channel, label, unit, db)
        # Text headings may carry a detector identifier absent in the sample record.
        if re.search(r"(?i)fluorescence|fluorimetry|voltage|荧光|电压|干涉图|圆二色|single[ -]beam", label):
            raise ValueError("该列不是透射或吸光度信号。")
    else:
        gem_windows.check_axis(asset)
        for raw in (label, declared, signal):
            text = optical_units.normalize(raw)
            if _WRONG_SIGNAL.search(text) or (raw and raw != label and text == "a"):
                raise ValueError("所选信号不能作为一般强度或计数，请核对通道及单位。")
            if unit == "intensity" and re.search(r"(?<![a-z])(?:counts?|cps)(?![a-z])|计数", text):
                raise ValueError("原件标记为计数，请使用计数单位。")
            if unit == "counts" and re.search(r"\ba\.?u\.?\b|任意单位|相对强度", text):
                raise ValueError("相对强度不得标作计数。")
    return signal


def _window(db, asset, params, meta):
    xs, ys, label, channel = gem_windows.series(asset, params)
    signal = _check_signal(db, asset, meta, channel, label, params["signal"])
    lo, hi = params["lo"], params["hi"]
    if lo < xs[0] or hi > xs[-1]:
        raise ValueError("所选标定区间超出实测范围。")
    # Keep measured neighbours only where needed to interpolate an exact boundary.
    left, right = bisect_right(xs, lo) - 1, bisect_left(xs, hi)
    if gem_windows.affected(meta.get("quality"), channel, xs[left], xs[right]):
        raise ValueError("定量窗口或插值端点含掩蔽或补值记录，请改用原始测量。")
    x, y = xs[left:right+1], ys[left:right+1]
    if params["signal"] in ("fraction", "percent"):
        y = absorbance(y, params["signal"])
    band = spectral_bands.measure(x, y, lo, hi, params["baseline"], "positive")
    value = band[params["feature"]]
    note = band["note"]
    if value is None:
        # A flat blank or zero standard has zero height above its local baseline.
        if (max(y) == min(y) and (params["baseline"] == "linear" or y[0] == 0)):
            value = 0.
        else:
            raise ValueError("未见可测量的正峰，不能将缺峰作为零响应。请核对窗口或选择积分面积。")
    if params["feature"] == "height" and band["position"] is None and value:
        raise ValueError("峰顶不唯一或落在窗口边界，请重新核对窗口。")
    return dict(raw_response=_number(value, "光谱响应"), channel_label=label, signal=signal,
                count=band["count"], position=band["position"], note=note)


def _instrument(proof):
    """Only stable registered identity, never an observation, belongs in model provenance."""
    origin = proof.get("derivation") or {}
    p = proof.get("instrument_source", {}).get("profile") or origin.get("profile")
    context = {}
    if p:
        context["profile"] = {k: p[k] for k in ("id", "revision", "vendor", "manufacturer",
                                               "model", "firmware", "software")}
    receipt = proof.get("instrument_source", {}).get("acquisition") or origin.get("acquisition")
    if receipt and receipt.get("method_sha256"):
        context["acquisition_method_sha256"] = receipt["method_sha256"]
    if origin.get("method") == "beam_correction":
        context["beam_sha256"] = origin["output_sha256"]
    return context


def collect(db, anchor, params, warnings, measure):
    """Check source lineage and comparable instrument conditions for either calibration."""
    inputs, readings = [], []
    seen, conditions, signals = set(), {}, set()
    kind = anchor["kind"]
    if kind not in ("raman", "ir", "uvvis"):
        raise ValueError("定量只适用于红外、拉曼或 UV–Vis–NIR 样品。")
    missing = set()
    for item in params["samples"]:
        asset = anchor if item["asset"] == anchor["id"] else db.asset(anchor["project"], item["asset"])
        if asset["kind"] != kind:
            raise ValueError("一次标定仅能使用相同测量技术的光谱。")
        meta = json.loads(asset["metadata"])
        proof = input_record(asset)
        origin = meta.get("derivation") or {}
        if origin.get("method") == "beam_correction":
            if params["signal"] not in ("fraction", "percent", "absorbance"):
                from .beam_records import verify_asset
                verify_asset(db, asset, channel=params["channel"])
                if origin["mode"] != "subtract":
                    raise ValueError("透射校正派生谱不能作为普通强度使用。")
            recipe = (origin["mode"], origin["align"], len(origin["sources"]))
            if conditions.setdefault("beam_recipe", recipe) != recipe:
                raise ValueError("校正模式、暗信号使用或网格策略不同，请分别标定。")
        identity = (origin.get("source_sha256") or proof["sha256"], meta.get("opus", {}).get("id"))
        if identity in seen:
            raise ValueError("同一原谱不能重复计入标定、质控或预测，请使用独立测量。")
        seen.add(identity)
        for key, label in _CONDITIONS.items():
            value = proof["conditions"].get(key)
            if value is None:
                if key in ("instrument", "laser_nm" if kind == "raman" else "path_mm"):
                    missing.add(label)
            elif conditions.setdefault(key, value) != value:
                raise ValueError(f"{asset['name']} 的{label}与已选数据不一致。")
        try:
            reading = measure(db, asset, params, meta)
        except ValueError as exc:
            raise ValueError(f"{asset['name']} · {exc}") from exc
        if meta.get("jws"):
            entry = meta["jws"]["signals"][params["channel"]]
            if entry["code"] is None:
                raise ValueError("该 JWS 通道没有可核对的信号代码，请按通道导出带单位的文本。")
            signals.add(("jws", meta["jws"]["axis_code"], entry["code"]))
        elif reading["signal"]:
            signals.add(optical_units.normalize(reading["signal"]))
        if reading["note"] and item["role"] != "blank":
            warnings.append(f"{asset['name']} · {reading['note']}。")
        readings.append(dict(asset=asset["id"], **reading))
        inputs.append(proof)
    if len({s for s in signals if isinstance(s, tuple)}) > 1:
        raise ValueError("JWS 原件之间的横轴或所选通道信号代码不一致。")
    if len(signals) > 1 and params["signal"] in ("intensity", "counts"):
        raise ValueError("原件信号类型不同，请分别建立标定。")
    if "beam_recipe" in conditions and any(
            (p.get("derivation") or {}).get("method") != "beam_correction" for p in inputs):
        raise ValueError("请勿混用参考校正派生谱和未经同一流程校正的原件。")
    identities = [_instrument(proof) for proof in inputs]
    methods = {identity.get("acquisition_method_sha256") for identity in identities}
    if len(methods - {None}) > 1:
        raise ValueError("采集回执中的方法摘要不一致，请核对原厂采集参数后分别标定。")
    if len(methods) > 1:
        missing.add("采集方法摘要")
    profiles = [identity.get("profile") for identity in identities]
    known = [p for p in profiles if p]
    if known:
        if any(any(p[k] != known[0][k] for k in ("id", "vendor", "manufacturer", "model", "firmware", "software"))
               for p in known):
            raise ValueError("已登记的仪器档案、型号、固件或软件版本不同，请分别标定。")
        if len(known) != len(profiles):
            missing.add("仪器档案")
        if len({p["revision"] for p in known}) > 1:
            warnings.append("同一仪器使用多个档案版本，请核对测次与仪器设置。")
    if missing:
        warnings.append("部分原件缺少" + "、".join(sorted(missing)) + "记录，使用本次人工可比性确认。")
    return inputs, readings


def _extract(db, anchor, params, warnings):
    inputs, readings = collect(db, anchor, params, warnings, _window)
    rows = [dict(name=proof["name"], role=item["role"], reference=item.get("concentration"),
                 response=reading["raw_response"], predicted=None, uncertainty=None,
                 recovery_pct=None, residual=None, status="")
            for proof, item, reading in zip(inputs, params["samples"], readings)]
    return rows, inputs, readings


def _digest(method, inputs, readings):
    # Reprediction with different unknowns or controls must not change the calibration ID.
    training = []
    for item, proof, reading in zip(method["samples"], inputs, readings):
        if item["role"] not in ("blank", "standard"):
            continue
        training.append(dict(sample=item, input_sha256=proof["sha256"], conditions=proof["conditions"],
                             block=proof.get("opus", {}).get("id"), raw_response=reading["raw_response"],
                             **_instrument(proof)))
    training.sort(key=lambda r: r["sample"]["asset"])
    payload = dict(version="spectral-ols-1", kind=inputs[0]["kind"],
                   method={k: method[k] for k in _METHOD}, training=training)
    return sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()).hexdigest()


def _within(x, low, high):
    return ((x >= low or math.isclose(x, low, rel_tol=1e-12)) and
            (x <= high or math.isclose(x, high, rel_tol=1e-12)))


def _fit(rows, tolerance, warnings, frozen=None):
    blanks = [row["response"] for row in rows if row["role"] == "blank"]
    offset = frozen["blank"] if frozen else (fmean(blanks) if blanks else 0.)
    if not blanks:
        warnings.append("原标定未加入空白，沿用零扣除量。" if frozen else "未加入空白，使用原始特征响应拟合截距。")
    standards, controls = [], []
    for row in rows:
        row["response"] -= offset
        if row["role"] == "blank":
            row["status"] = "沿用原空白" if frozen else "空白扣除"
        elif row["role"] == "standard":
            standards.append((row["reference"], row["response"]))
            row["status"] = "原标定标准" if frozen else "参与拟合"
        elif row["role"] == "qc":
            controls.append(row)
    standards.sort()
    low, high = standards[0][0], standards[-1][0]
    cal = frozen["cal"] if frozen else speclib.linear_calibration(standards)
    if not math.isfinite(cal["sxx"]) or cal["sxx"] <= 0 or not math.isfinite(cal["mean_y"]):
        raise ValueError("反算统计量超出有效范围。")
    metrics = {k: cal[k] for k in ("slope", "intercept", "slope_err", "intercept_err", "r2", "s", "n")}
    if not all(math.isfinite(v) for v in metrics.values()) or abs(cal["slope"]) < 1e-12:
        raise ValueError("标定曲线斜率过小或数值不稳定，请检查响应与浓度单位。")
    if cal["slope"] < 0:
        warnings.append("标定斜率为负，请复核所选特征与浓度的变化方向。")
    # An exact straight line can still leave several ulps of floating-point residual.
    resolved = cal["s"] > 32 * math.ulp(max(abs(y) for _, y in standards))
    if not resolved:
        warnings.append("拟合残差为零或接近计算精度，不以此估计反算标准误。")
    else:
        warnings.append("反算标准误为单次响应的线性模型估计，未合并配标、空白及仪器系统误差。")
    for row in rows:
        if row["role"] == "standard":
            row["residual"] = row["response"] - (cal["intercept"] + cal["slope"] * row["reference"])
    qc_status = "pass" if controls else "missing"
    for row in controls:
        x = speclib.inverse_predict(row["response"], cal)["x"]
        ref = row["reference"]
        if not _within(ref, low, high) or not _within(x, low, high):
            row["status"] = "质控超出标定范围"
            qc_status = "fail"
            continue
        recovery = 100. * x / ref
        row.update(predicted=x, recovery_pct=recovery)
        if _within(recovery, 100 - tolerance, 100 + tolerance):
            row["status"] = "质控通过"
        else:
            row["status"] = "回收率超出容差"
            qc_status = "fail"
    if qc_status != "pass":
        warnings.append(("缺少独立质控样" if not controls else "存在未通过的质控样") + "，不报告未知样浓度。")
    for row in rows:
        if row["role"] != "unknown":
            continue
        if qc_status != "pass":
            row["status"] = "缺少质控" if not controls else "质控未通过"
            continue
        answer = speclib.inverse_predict(row["response"], cal)
        if not _within(answer["x"], low, high):
            row["status"] = "超出标定范围，不外推"
            warnings.append(f"{row['name']} · 超出标定范围，请调整稀释或标准浓度。")
            continue
        row.update(predicted=answer["x"], uncertainty=answer["x_err"] if resolved else None,
                   status="区间内预测（实验性）")
    return metrics, dict(blank_mean=offset, blank_count=len(blanks), range=[low, high],
                         qc_status=qc_status, qc_count=len(controls), levels=len(set(x for x, _ in standards)),
                         inverse_stats={k: cal[k] for k in ("mean_y", "sxx")})


def review_digest(anchor, params, data, inputs):
    payload = [OP, anchor["project"], anchor["id"], params, data, inputs]
    return sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()).hexdigest()


def calculate(db, anchor, options):
    params = _inputs(options, anchor["id"])
    warnings = ["实验性外标法。回收率仅用于本批质控，不代表独立方法验证。"]
    rows, inputs, readings = _extract(db, anchor, params, warnings)
    try:
        frozen = None
        if "source_result" in params:
            from .linear_model import load
            frozen = load(db, anchor, params, inputs, readings)
            warnings.append("沿用已存模型，原空白和标准仅用于核对来源，不作为本批质控。")
        metrics, details = _fit(rows, params["tolerance_pct"], warnings, frozen)
        if frozen:
            details["source"] = frozen["source"]
            if frozen.get("reconstruction"):
                details["reconstruction"] = frozen["reconstruction"]
        elif "method_result" in params:
            from .method_reconstruction import compare
            details["reconstruction"] = compare(db, anchor, params, inputs, metrics, details)
            if details["reconstruction"]["status"] != "pass":
                warnings.append("重建曲线的浓度偏差超限，不报告未知样浓度，不允许沿用模型。")
                for row in rows:
                    if row["role"] == "unknown":
                        row.update(predicted=None, uncertainty=None, status="重建偏差超限")
        if "reconstruction" in details:
            warnings.append("按公开交换参数在本地重建，端点对照不能证明与厂商方法等效。")
    except (OverflowError, ZeroDivisionError) as exc:
        raise ValueError("标定计算超出有效数值范围，请检查浓度及信号量级。") from exc
    response_unit = _SIGNALS[params["signal"]]
    if params["feature"] == "area":
        response_unit += "·nm" if anchor["kind"] == "uvvis" else "·cm⁻¹"
    method = {key: params[key] for key in (*_METHOD, "tolerance_pct")}
    method.update(details, response_unit=response_unit, model_sha256=_digest(params, inputs, readings),
                  readings=readings, algorithm="spectral-ols-1")
    quality = {"missing": "缺少质控", "fail": "质控未通过", "pass": "质控通过"}[details["qc_status"]]
    predicted = sum(row["role"] == "unknown" and row["predicted"] is not None for row in rows)
    source_text = f"沿用 v{details['source']['version']}（未重拟合） · " if frozen else ""
    if "reconstruction" in details:
        source_text += ("重建偏差限内" if details["reconstruction"]["status"] == "pass" else "重建偏差超限") + " · "
    summary = (f"{params['analyte']} · 线性外标（实验性） · {source_text}{details['levels']} 个标准浓度 · "
               f"R² {metrics['r2']:.6g} · {quality} · {predicted} 份未知样给出预测")
    data = dict(axis=analysis.AXIS[anchor["kind"]], summary=summary, warnings=warnings,
                rows=rows, metrics=metrics, quantitation=method)
    for row in rows:
        if any(isinstance(v, float) and not math.isfinite(v) for v in row.values()):
            raise ValueError("反算结果超出数值范围，请核对标定数据。")
    # Preserve the primary asset first for consumers of the shared provenance contract.
    inputs.sort(key=lambda record: record["id"] != anchor["id"])
    if "source_result" not in params:
        from .calibration_reuse import check_batch
        with db.connect() as connection:
            check_batch(connection, anchor["project"], OP, params, data, inputs)
    return params, data, inputs
