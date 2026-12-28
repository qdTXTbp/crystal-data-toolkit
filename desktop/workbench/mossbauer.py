"""Thin-absorber 57Fe transmission model: equal-area Lorentzian doublets."""
from __future__ import annotations

import csv
from io import StringIO
import math
import re
import numpy as np

from . import bounded_fit
from .fit_profiles import profile
from .research_plot import colors, wrap

_UNITS = {"counts": "透射计数", "percent": "透射率 (%)", "fraction": "透射率 (0–1)"}
_WEIGHTS = {"equal": "等权", "poisson": "计数方差近似", "sigma": "已知标准不确定度加权"}


def _read(ctx, p):
    from .research import missing, numeric, string
    if p.get("calibrated") is not True or missing(p.get("reference")):
        raise ValueError("请先核实速度标定、位移参照物和透射条件。")
    string(p["reference"], "位移参照物及温度", 140)
    if p.get("unit") not in _UNITS or p.get("weight") not in _WEIGHTS:
        raise ValueError("请指定透射单位和加权方式。")
    if p.get("background") not in ("constant", "linear"):
        raise ValueError("请选择常数或线性基线。")
    if p.get("weight") == "sigma" and not p.get("sigma"):
        raise ValueError("请为已知误差加权选择同单位的标准不确定度列。")
    if p.get("weight") != "sigma" and p.get("sigma"):
        raise ValueError("已选择标准不确定度列，请将加权方式改为已知误差或取消该列。")
    if p["weight"] == "poisson" and p["unit"] != "counts":
        raise ValueError("计数方差仅适用于独立原始透射计数。")
    if p["signal"] == p["velocity"] or p.get("sigma") in (p["signal"], p["velocity"]):
        raise ValueError("速度、透射信号和标准不确定度请选择不同列。")
    if re.search(r"吸光度|吸收强度|absorbance|optical density", p["signal"], re.I):
        raise ValueError("请选择透射谱，吸光度和吸收强度不能按透射凹峰直接拟合。")
    for key in ("signal", "sigma"):
        if key not in p:
            continue
        label = p[key]
        if (p["unit"] != "percent" and re.search(r"%|％|百分", label)
                or p["unit"] != "counts" and re.search(r"counts?|计数", label, re.I)):
            raise ValueError(f"“{label}”与所选透射单位不一致。")
    if not 24 <= len(ctx.rows) <= 65536:
        raise ValueError("请提供 24–65,536 个已折叠到单一速度轴上的采样点。")
    factor = numeric(p["factor"], "速度系数", low=-1e4, high=1e4)
    zero = numeric(p["zero"], "零速度位置", low=-1e8, high=1e8)
    if factor == 0:
        raise ValueError("速度标定系数不能为零。")
    x = np.array([numeric(row[p["velocity"]], f"第 {i} 行速度或通道", low=-1e8, high=1e8)
                  for i, row in enumerate(ctx.rows, 2)])
    v = (x - zero) * factor
    if max(abs(v)) > 1000 or np.ptp(v) < 1e-4:
        raise ValueError("速度范围异常，请核对 mm/s、零点和线性标定系数。")
    if np.all(np.diff(v) < 0):
        order = slice(None, None, -1)
    elif np.all(np.diff(v) > 0):
        order = slice(None)
    else:
        raise ValueError("速度轴须严格单调。请完成正反扫折叠并处理重复通道。")
    y = np.array([numeric(row[p["signal"]], f"第 {i} 行透射值", low=0, high=1e15)
                  for i, row in enumerate(ctx.rows, 2)])
    if float(np.ptp(y)) <= max(1e-12, 1e-10 * float(np.max(y))):
        raise ValueError("没有可辨识的透射吸收信号。")
    if p["unit"] == "fraction" and y.max() > 1.5 or p["unit"] == "percent" and y.max() > 150:
        raise ValueError("透射信号超过所选量纲的通常范围，请核对计数、百分数和小数。")
    sigma = None
    if p["weight"] == "sigma":
        sigma = np.array([numeric(row[p["sigma"]], f"第 {i} 行标准不确定度", low=1e-15, high=1e15)
                          for i, row in enumerate(ctx.rows, 2)])
    elif p["weight"] == "poisson":
        if np.any(y <= 0) or np.any(y != np.floor(y)):
            raise ValueError("采用计数方差时每点必须是正整数计数。低计数谱建议另行评估。")
        sigma = np.sqrt(y)
    return x[order], v[order], y[order], None if sigma is None else sigma[order]


def _seeds(raw, v):
    from .research import missing, numeric, string
    if not isinstance(raw, list) or not 1 <= len(raw) <= 5:
        raise ValueError("请指定 1–5 组四极双峰初值。")
    spacing = float(np.median(np.diff(v)))
    labels, seeds = [], []
    for i, row in enumerate(raw, 1):
        if not isinstance(row, dict) or set(row) != {"label", "shift", "split", "fwhm"}:
            raise ValueError(f"请核对第 {i} 组的名称、中心位移、四极分裂和半高全宽。")
        label = string(row["label"], f"第 {i} 组名称", 24)
        if missing(label) or label in labels:
            raise ValueError("各组双峰需要唯一且可识别的名称。")
        if any(type(row[key]) not in (int, float) for key in ("shift", "split", "fwhm")):
            raise ValueError(f"第 {i} 组双峰初值必须为有限数值。")
        shift = numeric(row["shift"], f"{label} 中心位移", low=v[0], high=v[-1])
        split = numeric(row["split"], f"{label} 四极分裂绝对值", low=spacing, high=np.ptp(v))
        width = numeric(row["fwhm"], f"{label} 半高全宽", low=spacing, high=np.ptp(v)/2)
        if shift - split/2 <= v[0] or shift + split/2 >= v[-1]:
            raise ValueError(f"{label} 初始双峰超出速度范围，请核对中心位移与分裂。")
        if (shift, split, width) in seeds:
            raise ValueError("存在完全重合的初始双峰，无法辨识。请合并组分或提供不同初值。")
        labels.append(label)
        seeds.append((shift, split, width))
    if len(v) < 4 * len(seeds) + 8:
        raise ValueError("采样点不足以稳定拟合这些双峰，请减少组分。")
    return labels, seeds


def _doublet(x, shift, split, width, amplitude):
    pk = dict(shape="lorentzian", center=shift - split / 2, fwhm=width, height=amplitude)
    first = profile(x, pk)
    pk["center"] += split
    return first + profile(x, pk)


def _solve(v, y, sigma, seeds, linear):
    # Stable intensity and velocity scales. The physical parameters are recovered
    # before projecting the covariance onto areas or area fractions.
    ymax, span = float(y.max()), float(np.ptp(v))
    mid = float((v[0] + v[-1]) / 2)
    u = (v - mid) / span
    measured = y / ymax
    scale = sigma / ymax if sigma is not None else np.ones_like(y)
    base = 2 if linear else 1
    columns = [np.ones_like(v)] + ([u] if linear else [])
    columns += [-_doublet(v, *seed, 1.) for seed in seeds]
    initial = np.linalg.lstsq(np.column_stack(columns) / scale[:, None], measured / scale, rcond=1e-11)[0]
    values = [float(np.clip(initial[0], .6, 1.25))]
    low, high, typical = [0.], [2.], [1.]
    physical, names = [ymax], ["baseline"]
    if linear:
        values.append(float(np.clip(initial[1], -.5, .5)))
        low.append(-2.)
        high.append(2.)
        typical.append(.1)
        physical.append(ymax / span)
        names.append("slope")
    spacing = float(np.median(np.diff(v)))
    for j, (shift, split, width) in enumerate(seeds):
        values.extend((shift, split, width, float(np.clip(initial[base+j], np.ptp(measured)/100, 1.))))
        low.extend((v[0], spacing * .5, spacing * .5, 0.))
        high.extend((v[-1], span, span/2, 2.))
        typical.extend((width, split, width, max(.001, values[-1])))
        physical.extend((1., 1., 1., ymax))
        names.extend(f"D{j+1}_{key}" for key in ("shift", "split", "fwhm", "depth"))

    def residual(params):
        expected = np.full_like(v, params[0])
        if linear:
            expected += params[1] * u
        for a in params[base:].reshape((-1, 4)):
            expected -= _doublet(v, *a)
        return (expected - measured) / scale

    params, r, _, status, steps, hits = bounded_fit.minimize(residual, values, low, high, typical)
    if status not in {"stationary", "step_tolerance", "relative_cost"} and max(abs(r)) > 1e-9:
        raise ValueError("双峰拟合未收敛，请核对速度标定、双峰初值和基线。")
    if len(hits):
        hit = "、".join(names[i] for i in hits)
        raise ValueError(f"拟合触及参数边界（{hit}），组分可能不可辨识。请调整初值或减少双峰数。")
    jac = bounded_fit.jacobian(residual, params, np.asarray(low), np.asarray(high), np.asarray(typical))
    norm = np.linalg.norm(jac, axis=0)
    if not np.all(np.isfinite(norm)) or np.any(norm == 0):
        raise ValueError("双峰参数不可辨识，请减少重叠组分。")
    _, s, right = np.linalg.svd(jac / norm, full_matrices=False)
    if s[-1] <= 1e-9 * s[0]:
        raise ValueError("双峰模型秩不足，无法分离各参数。请核对是否存在重合双峰。")
    inv = (right.T / s) / norm[:, None]
    covariance = inv @ inv.T
    rss, degrees = float(r @ r), int(len(r) - len(params))
    if sigma is None:
        covariance *= rss / degrees
    physical = np.asarray(physical)
    covariance *= np.outer(physical, physical)
    params = params * physical
    std = np.sqrt(np.maximum(np.diag(covariance), 0))
    if not np.all(np.isfinite(covariance)):
        raise ValueError("协方差无法可靠估计，请检查误差单位和参数可辨识性。")
    cross = np.outer(std, std)
    corr = np.divide(covariance, cross, out=np.zeros_like(covariance), where=cross > 0)
    np.fill_diagonal(corr, 0.)
    return dict(params=params, base=base, mid=mid, names=names, std=std, covariance=covariance,
                status=status, steps=steps, degrees=degrees, chi2=rss if sigma is not None else None,
                condition=float(s[0]/s[-1]), correlation=float(np.max(abs(corr))))


def _standard(gradient, covariance):
    return math.sqrt(max(0., float(gradient @ covariance @ gradient)))


def calculate(ctx, p):
    raw, x, y, sigma = _read(ctx, p)
    labels, seeds = _seeds(p["doublets"], x)
    try:
        fit = _solve(x, y, sigma, seeds, p["background"] == "linear")
    except np.linalg.LinAlgError:
        raise ValueError("数值求解不稳定，请核对分量数、初值和误差量级。") from None
    base, params, std, covariance = (fit[key] for key in ("base", "params", "std", "covariance"))
    doublets = params[base:].reshape((-1, 4))
    baseline = np.full_like(x, params[0])
    if base == 2:
        baseline += params[1] * (x - fit["mid"])
    absorption = np.asarray([_doublet(x, *row) for row in doublets])
    predicted = baseline - absorption.sum(axis=0)
    if np.any(predicted < 0) or np.min(baseline) <= 0:
        raise ValueError("拟合得到负透射量或无效基线，请检查透射单位与模型。")
    residual = y - predicted
    rmse = float(np.sqrt(np.mean(residual ** 2)))
    # Lorentzian area for two equal-height, equal-width lines over (-∞, ∞).
    area = math.pi * doublets[:, 2] * doublets[:, 3]
    total = float(area.sum())
    gradients = np.zeros((len(labels), len(params)))
    for j, (_, _, width, height) in enumerate(doublets):
        gradients[j, base + 4*j + 2:base + 4*j + 4] = (math.pi * height, math.pi * width)
    sum_gradient = gradients.sum(axis=0)
    warnings = ["实验性薄吸收体模型，组内两线等宽、等面积。组分名称仅为用户标记，谱面积占比不等于铁价态丰度。"]
    if p["weight"] == "poisson" and y.min() < 20:
        warnings.append("包含低计数点，以观测计数近似方差时结果可能偏移。")
    if fit["condition"] > 1e5 or fit["correlation"] >= .99:
        warnings.append("拟合参数高度相关，个别组分可能不可辨识，请对照残差并尝试简化模型。")
    if fit["chi2"] is not None and fit["chi2"] / fit["degrees"] > 3:
        warnings.append("约化 χ² 偏大，请检查标准不确定度、谱线模型、样品厚度及织构。")
    if sigma is None and rmse <= np.finfo(float).eps * 64 * y.max():
        warnings.append("残差近似为零，等权估计的误差仅反映数值残差，不表征实际测量精度。")
    rows = []
    unit = {"counts": "计数", "percent": "%", "fraction": "1"}[p["unit"]]
    for j, (label, parameters) in enumerate(zip(labels, doublets, strict=True)):
        shift, split, width, depth = map(float, parameters)
        ds, dq, dw, dh = map(float, std[base + 4*j:base + 4*j + 4])
        peaks = (shift - split/2, shift + split/2)
        if peaks[0] <= x[0] or peaks[1] >= x[-1]:
            raise ValueError(f"“{label}”的拟合峰越出实测范围，无法约束该组双峰。")
        if min(peaks[0] - x[0], x[-1] - peaks[1]) < width:
            warnings.append(f"“{label}”靠近速度边界，积分面积含较大的模型外推。")
        if split < width or any(np.sum(abs(x - center) <= width/2) < 3 for center in peaks):
            warnings.append(f"“{label}”双峰重叠或采样不足，请复核分裂和峰宽。")
        if depth < 3 * dh or split < 3 * dq or width < 3 * dw:
            warnings.append(f"“{label}”的部分参数小于三倍标准不确定度，不能可靠区分。")
        part = float(area[j] / total)
        pct_gradient = 100 * (gradients[j] - part * sum_gradient) / total
        rows.append({"组分": label, "δ (mm/s)": shift, "u(δ)": ds, "|ΔEQ| (mm/s)": split, "u(ΔEQ)": dq,
                     "Γ (mm/s)": width, "u(Γ)": dw, f"单线深度 ({unit})": depth, "u(深度)": dh,
                     f"面积 ({unit}·mm/s)": float(area[j]), "u(面积)": _standard(gradients[j], covariance),
                     "面积占比 (%)": 100 * part, "u(占比) (百分点)": _standard(pct_gradient, covariance)})
    info = {key: value.tolist() if isinstance(value, np.ndarray) else value for key, value in fit.items()}
    info.update(raw=raw.tolist(), velocity=x.tolist(), measurement=y.tolist(), predicted=predicted.tolist(),
                baseline=baseline.tolist(), absorption=absorption.tolist(), residual=residual.tolist(),
                sigma=sigma.tolist() if sigma is not None else None, labels=labels, unit=p["unit"],
                weight=p["weight"], reference=p["reference"], rmse=rmse)
    quality = f"RMSE {rmse:.5g}"
    if fit["chi2"] is not None:
        quality += f" · χ²/ν {fit['chi2']/fit['degrees']:.4g}"
    return dict(summary=f"⁵⁷Fe 透射谱 · {len(rows)} 组双峰 · {quality}",
                rows=rows, warnings=warnings, mossbauer=info,
                axis=f"位移相对 {p['reference']}。速度 = (输入值 − {p['zero']:g}) × {p['factor']:g} mm/s。"
                     f"{_WEIGHTS[p['weight']]}，洛伦兹双峰。Γ 为半高全宽，u 为局部线性化标准不确定度。"
                     "残差为实测减拟合。积分面积采用全线模型，未作无反冲分数校正。")


def draw(fig, data, cfg):
    from matplotlib.ticker import MaxNLocator
    view = data["mossbauer"]
    grid = fig.add_gridspec(2, 1, height_ratios=[3.1, 1.])
    ax = fig.add_subplot(grid[0])
    residual = fig.add_subplot(grid[1], sharex=ax)
    x = view["velocity"]
    baseline = np.asarray(view["baseline"])
    ink = "#151515" if cfg["mono"] else "#34435c"
    ax.plot(x, view["measurement"], ls="none", marker=".", markersize=2.5,
            color=ink, label="实测", zorder=3)
    ax.plot(x, view["predicted"], lw=cfg["line"] * 1.1, color="black" if cfg["mono"] else "#b12934",
            label="总拟合", zorder=4)
    ax.plot(x, baseline, color="#777777", lw=cfg["line"] * .65, ls=":", label="基线")
    for i, (label, line) in enumerate(zip(view["labels"], view["absorption"], strict=True)):
        ax.plot(x, baseline - line, color=colors(i, cfg), lw=cfg["line"] * .9,
                ls=("--", "-.", ":", (0, (3, 1, 1, 1, 1, 1)), (0, (7, 2)))[i],
                label=f"D{i+1}" if label == f"D{i+1}" else f"D{i+1} " + wrap(label, 8))
    if cfg["legend"]:
        legend = ax.legend(loc="lower center", bbox_to_anchor=(.5, 1.005),
                           ncol=max(2, min(5, int(cfg["width"]/34))), frameon=False,
                           fontsize=max(6, cfg["font"] * .9), handlelength=1.6, columnspacing=1.)
        for title in legend.get_texts():
            title.set_parse_math(False)
    ax.set_ylabel(_UNITS[view["unit"]])
    ax.tick_params(labelbottom=False)
    ax.yaxis.set_major_locator(MaxNLocator(5))
    residual.axhline(0., ls="--", lw=.65, color="#707070")
    residual.plot(x, view["residual"], color=ink, lw=.6)
    residual.set(xlabel="速度 (mm/s)", ylabel="残差")
    residual.yaxis.set_major_locator(MaxNLocator(3))
    residual.xaxis.set_major_locator(MaxNLocator(4 if cfg["width"] < 105 else 8))
    residual.set_xlim((x[-1], x[0]) if cfg["reverse"] else (x[0], x[-1]))


def attachments(data):
    from .app import csv_result
    view = data["mossbauer"]
    stream = StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(["原轴值", "速度 (mm/s)", _UNITS[view["unit"]], "标准不确定度", "总拟合",
                     "残差", "基线", *[f"D{i+1} 吸收深度" + ("" if s == f"D{i+1}" else f" · {s}")
                                        for i, s in enumerate(view["labels"])]])
    writer.writerows(zip(view["raw"], view["velocity"], view["measurement"],
                         view["sigma"] or [None] * len(view["raw"]), view["predicted"], view["residual"],
                         view["baseline"], *view["absorption"], strict=True))
    names = view["names"]
    matrix = [{"参数": name, **dict(zip(names, values, strict=True))}
              for name, values in zip(names, view["covariance"], strict=True)]
    summary = [{"参数": name, "拟合值": p, "标准不确定度": sd}
               for name, p, sd in zip(names, view["params"], view["std"], strict=True)]
    return {"mossbauer-points.csv": stream.getvalue().encode("utf-8-sig"),
            "mossbauer-parameters.csv": csv_result(dict(rows=summary, research=True)),
            "mossbauer-covariance.csv": csv_result(dict(rows=matrix, research=True))}
