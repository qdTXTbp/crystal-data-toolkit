"""Single-response PLS with grouped cross-validation and an explicit spectral domain.

Rows are scans. Each standard group contributes exactly one mean spectrum to
fitting, and one equal share to the scan-level error metrics. Never refit on
the independent test or QC set.
"""
from dataclasses import dataclass
from hashlib import sha256

import numpy as np


def _rms(a):
    return np.sqrt(np.mean(a * a, axis=1))


@dataclass
class Model:
    center: np.ndarray
    scale: np.ndarray
    response_mean: float
    weights: np.ndarray
    loadings: np.ndarray
    coefficients: np.ndarray

    def predict(self, x):
        z = (x - self.center) / self.scale
        values = self.response_mean + (x - self.center) @ self.coefficients
        for weight, loading in zip(self.weights, self.loadings):
            z -= np.outer(z @ weight, loading)
        # Back to original feature units for comparisons across differently scaled folds.
        return values, _rms(z * self.scale)

    def export(self, grid, domain):
        return dict(grid=grid.tolist(), center=self.center.tolist(), scale=self.scale.tolist(),
                    weights=self.weights.tolist(), loadings=self.loadings.tolist(),
                    coefficients=self.coefficients.tolist(), response_mean=self.response_mean,
                    intercept=float(self.response_mean - self.center @ self.coefficients),
                    distance_limit=float(domain))


def fit(x, y, components, scale):
    if components >= len(x) or components > x.shape[1]:
        raise ValueError("成分数必须小于每折训练组数，且不能超过谱点数。")
    if len(np.unique(y)) < 2:
        raise ValueError("训练折的参考浓度没有变化，请调整分组或折数。")
    center = x.mean(axis=0)
    z = x - center
    std = z.std(axis=0, ddof=1) if scale else np.ones_like(center)
    eps = np.finfo(float).eps
    std[std <= 32 * eps * np.max(np.abs(x), axis=0)] = 1.
    z /= std
    y0 = float(y.mean())
    f = y - y0
    weights, loads, slopes = [], [], []
    # PLS1: deflate both X and y using each X score. The predictor is then
    # expressed in the original (after per-spectrum preprocessing) feature units.
    floor = max(z.shape) * eps * np.linalg.norm(z)
    signal_floor = floor * np.linalg.norm(f)
    for index in range(components):
        weight = z.T @ f
        norm = np.linalg.norm(weight)
        if norm <= signal_floor:
            raise ValueError(f"第 {index + 1} 个成分缺少独立协方差，请减少成分数或核对标准样。")
        weight /= norm
        score = z @ weight
        ss = score @ score
        if ss <= floor ** 2:
            raise ValueError("标准谱的有效秩不足，请减少成分数。")
        loading = (z.T @ score) / ss
        slope = (score @ f) / ss
        z -= np.outer(score, loading)
        f -= slope * score
        weights.append(weight)
        loads.append(loading)
        slopes.append(slope)
    w, p = np.asarray(weights), np.asarray(loads)
    coefficients = (w.T @ np.linalg.solve(p @ w.T, slopes)) / std
    return Model(center, std, y0, w, p, coefficients)


def _groups(labels):
    index = {}
    for i, label in enumerate(labels):
        index.setdefault(label, []).append(i)
    return [index[label] for label in sorted(index)]


def errors(ref, pred, labels):
    groups = _groups(labels)
    weights = np.empty(len(ref))
    for group in groups:
        weights[group] = 1 / (len(groups) * len(group))
    residual = pred - ref
    mse = float(weights @ (residual ** 2))
    variance = float(weights @ ((ref - weights @ ref) ** 2))
    return (mse ** .5, float(weights @ residual), 1 - mse / variance if variance > 0 else None)


def train(x, y, labels, settings, grid):
    groups = _groups(labels)
    n_folds = settings["folds"]
    if len(groups) < 4 or n_folds > len(groups):
        raise ValueError("至少四个独立标准组，折数不能超过标准组数。")
    # Deterministic, insensitive to file order. No use of test data or concentrations.
    groups.sort(key=lambda g: sha256(labels[g[0]].encode()).digest())
    fold_id = np.empty(len(y), dtype=int)
    for i, g in enumerate(groups):
        fold_id[g] = 1 + i % n_folds
    mean_x = np.array([x[g].mean(axis=0) for g in groups])
    mean_y = np.array([y[g[0]] for g in groups])
    group_folds = np.array([fold_id[g[0]] for g in groups])
    cv = np.empty(len(y))
    distance = np.empty(len(y))
    diagnostics = []
    components, scale = settings["components"], settings["scale"]
    for fold in range(1, n_folds + 1):
        train_index = group_folds != fold
        validation = fold_id == fold
        try:
            model = fit(mean_x[train_index], mean_y[train_index], components, scale)
        except ValueError as exc:
            raise ValueError(f"交叉验证第 {fold} 折 · {exc}") from exc
        cv[validation], distance[validation] = model.predict(x[validation])
        fold_labels = [labels[i] for i in np.flatnonzero(validation)]
        rmse, bias, _ = errors(y[validation], cv[validation], fold_labels)
        diagnostics.append(dict(fold=fold, train_groups=int(train_index.sum()),
                                held_out=sorted(set(fold_labels)), rmse=rmse, bias=bias))
    final = fit(mean_x, mean_y, components, scale)
    fitted, _ = final.predict(x)
    rmsec, _, r2 = errors(y, fitted, labels)
    rmsecv, _, q2 = errors(y, cv, labels)
    limit = max(float(distance.max()), 64 * np.finfo(float).eps * float(np.max(np.abs(x))))
    if not limit > 0:
        raise ValueError("无法从标准谱估计重构误差范围。")
    metrics = dict(n=len(y), groups=len(groups), components=components, folds=n_folds,
                   rmsec=rmsec, rmsecv=rmsecv, r2=r2, q2=q2, rmsep=None, bias=None)
    return final, final.export(grid, limit), metrics, cv, fold_id, diagnostics
