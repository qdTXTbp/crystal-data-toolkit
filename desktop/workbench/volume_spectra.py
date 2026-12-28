"""Per-voxel PL band integrals or three-reference non-negative spectral unmixing."""
from __future__ import annotations

import csv
from itertools import combinations
import numpy as np

from .volume_grid import _rows, check_cancel

CHANNELS = "rgb"
NAMES = ("红", "绿", "蓝")


def _point_weights(axis, position):
    i = np.clip(np.searchsorted(axis, position)-1, 0, len(axis)-2)
    weight = (position-axis[i])/(axis[i+1]-axis[i])
    result = np.zeros_like(axis, dtype=float)
    result[i:i+2] = (1.-weight, weight)
    return result


def integral_weights(axis, lo, hi, linear=False):
    """Exact integrals of the piecewise-linear, potentially irregular samples."""
    if not axis[0] <= lo < hi <= axis[-1]:
        raise ValueError(f"积分区间 {lo:g}–{hi:g} nm 须递增且在实测 {axis[0]:g}–{axis[-1]:g} nm 内。")
    if np.count_nonzero((axis >= lo) & (axis <= hi)) < (3 if linear else 2):
        raise ValueError(f"{lo:g}–{hi:g} nm 内实测点不足，不能可靠积分。")
    step = np.diff(axis)
    left = np.clip((lo-axis[:-1])/step, 0., 1.)
    right = np.clip((hi-axis[:-1])/step, 0., 1.)
    b = .5 * step * (right*right-left*left)
    weights = np.r_[step*(right-left)-b, 0.] + np.r_[0., b]
    if linear:
        weights -= .5*(hi-lo)*(_point_weights(axis, lo)+_point_weights(axis, hi))
    return weights


def nnls3(spectra, basis):
    """Enumerate all active sets of a three-component non-negative fit in blocks."""
    check_cancel()
    singular = np.linalg.svd(basis, compute_uv=False)
    if singular[-1] <= 1e-6 * singular[0]:
        raise ValueError("参考谱线性相关或近乎重合，无法稳定分离三个通道。")
    active = []
    for n in (1, 2, 3):
        for chosen in combinations(range(3), n):
            part = basis[:, list(chosen)]
            active.append((list(chosen), part, np.linalg.pinv(part).T))
    result = np.zeros((len(spectra), 3))
    errors = np.zeros(len(spectra))
    step = max(1, 262144//len(basis))
    for start in range(0, len(spectra), step):
        check_cancel()
        block = spectra[start:start+step]
        selected = result[start:start+step]
        minimum = np.sum(block**2, axis=1)
        for cols, part, inverse in active:
            coefficients = block @ inverse
            valid = np.all(coefficients >= 0., axis=1)
            if not np.any(valid):
                continue
            residual = np.sum((block-coefficients @ part.T)**2, axis=1)
            better = valid & (residual < minimum)
            minimum[better] = residual[better]
            selected[better] = 0.
            selected[np.ix_(better, cols)] = coefficients[better]
        errors[start:start+step] = np.sqrt(minimum/len(basis))
    return result, errors, float(singular[0]/singular[-1])


def _basis(ctx, p, grid):
    from .research import table, numeric
    ref = p.get("reference")
    if not ref or ref in p.get("blocks", []):
        raise ValueError("请另选一张含“波长 (nm)、R、G、B”四列的参考谱数据表。")
    if p["background"] != "none":
        raise ValueError("参考谱分解要求统一预处理，分波段线性基线只用于积分模式。")
    asset = ctx.source(ref, "table")
    check_cancel()
    headers, _ = table(asset, headings_only=True)
    if (len(headers) != 4 or headers[0].casefold() not in ("波长 (nm)", "波长", "nm", "wavelength (nm)")
            or [h.casefold() for h in headers[1:]] != list(CHANNELS)):
        raise ValueError("参考谱表头依次为“波长 (nm)、R、G、B”，每列为一条纯组分参考谱。")
    reference = np.empty((len(grid.wavelengths), 4))
    count = 0
    try:
        for row in _rows(asset, headers):
            if count % 256 == 0:
                check_cancel()
            if count >= len(reference) or len(row) != 4:
                raise ValueError(f"参考谱第 {count+2} 行超出波长网格或列数不正确。")
            reference[count] = [numeric(v, f"参考谱第 {count+2} 行 {h}", low=0., high=1e100)
                                for h, v in zip(headers, row, strict=True)]
            count += 1
    except (csv.Error, UnicodeError):
        raise ValueError("参考谱表编码或分隔格式不正确。") from None
    if count != len(reference):
        raise ValueError("参考谱必须与体数据使用完全相同的波长网格。")
    reference = reference[np.argsort(reference[:, 0])]
    if not np.array_equal(reference[:, 0], grid.wavelengths):
        raise ValueError("参考谱波长与体数据不一致，禁止外推或静默对齐。")
    peaks = np.max(reference[:, 1:], axis=0)
    if np.any(peaks <= 0.):
        raise ValueError("每条参考谱至少需要一个正强度值。")
    return asset["name"], reference[:, 1:]/peaks, peaks


def decompose(ctx, p, grid):
    check_cancel()
    wavelengths = grid.wavelengths
    step = max(1, 262144//len(wavelengths))
    signals = grid.values.reshape((-1, len(wavelengths)))
    info = dict(mode=p["decomposition"], background=p["background"])
    if p["decomposition"] == "bands":
        if p.get("reference"):
            raise ValueError("已选择参考谱，请切换到参考谱分解或清空参考谱。")
        bands = [(p[channel+"_min"], p[channel+"_max"]) for channel in CHANNELS]
        if not bands[2][1] <= bands[1][0] or not bands[1][1] <= bands[0][0]:
            raise ValueError("请按蓝、绿、红的波长顺序选择互不重叠的三个积分区间。")
        columns = []
        for name, (lo, hi) in zip(NAMES, bands, strict=True):
            columns.append(integral_weights(wavelengths, lo, hi, p["background"] == "linear"))
            nodes = np.r_[lo, wavelengths[(wavelengths > lo) & (wavelengths < hi)], hi]
            if np.max(np.diff(nodes)) > (hi-lo)*.26:
                grid.warnings.append(f"{name}通道采样间隔较大，请复核窄峰漏采风险。")
        weights = np.column_stack(columns)
        channels = np.empty((len(signals), 3))
        for start in range(0, len(signals), step):
            check_cancel()
            block = signals[start:start+step]
            part = channels[start:start+step]
            part[:] = block @ weights
            if p["background"] == "linear":
                # A flat or perfectly linear spectrum can leave signed round-off.
                tolerance = np.finfo(float).eps*128 * (np.abs(block) @ np.abs(weights))
                part[np.abs(part) <= tolerance] = 0.
        info.update(bands=[list(band) for band in bands], weights=weights.tolist())
        errors = None
    else:
        name, basis, peaks = _basis(ctx, p, grid)
        try:
            channels, errors, condition = nnls3(signals, basis)
        except np.linalg.LinAlgError:
            raise ValueError("参考谱分解未收敛，请检查波长、谱量和条件数。") from None
        info.update(reference=name, basis=basis.tolist(), reference_peaks=peaks.tolist(),
                    condition=condition, max_rmse=float(np.max(errors)))
        if condition > 1000:
            grid.warnings.append("三条参考谱相似，系数可能对噪声敏感。")
        suspect = 0
        for start in range(0, len(signals), step):
            check_cancel()
            block = signals[start:start+step]
            rms = np.sqrt(np.einsum("ij,ij->i", block, block)/signals.shape[1])
            suspect += int(np.sum(errors[start:start+step] > .1*rms))
        if suspect:
            grid.warnings.append(f"{suspect} 个体素残差均方根超过原谱均方根的 10%，请复核参考谱。")
    check_cancel()
    if np.any(~np.isfinite(channels)) or np.max(channels) <= 0.:
        raise ValueError("三个通道均无有效正信号，请核对积分区间、基线及参考谱。")
    negatives = int(np.count_nonzero(channels < 0.))
    if negatives:
        grid.warnings.append(f"{negatives} 个负积分值保留在附表中，仅以零亮度显示。")
    maximum = np.max(channels, axis=0)
    if np.min(maximum) <= 0.:
        grid.warnings.append("至少一个通道没有正强度，请核对选定的光谱范围和样品条件。")
    scale = (np.where(maximum > 0., maximum, 1.) if p["normalize"] == "channel"
             else np.full(3, np.max(maximum)))
    if p["normalize"] == "channel":
        grid.warnings.append("各通道分别拉伸至最大值，显示亮度不能用于比较通道间强度。")
    info.update(scale=scale.tolist(), wavelengths=wavelengths.tolist(), normalize=p["normalize"])
    return channels.reshape((*grid.values.shape[:3], 3)), errors, info
