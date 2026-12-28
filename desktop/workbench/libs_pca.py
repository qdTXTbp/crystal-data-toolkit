"""LIBS spectrum rows and a full, deterministic three-component scores view."""
from __future__ import annotations

import math
import numpy as np

from .research_plot import colors, wrap

_MARKERS = ("o", "^", "s", "D", "v", "P", "X", "<", ">", "h", "*", "p")


def _pca(matrix, normalize, scale):
    """Use all selected lines; match the spectral statistics orientation convention."""
    if normalize == "total":
        if np.any(matrix < 0):
            raise ValueError("总强度归一化要求非负光谱。扣背景后含负值时可改用 L² 范数。")
        divisor = matrix.sum(axis=1)
    elif normalize == "l2":
        divisor = np.linalg.norm(matrix, axis=1)
    elif normalize == "none":
        divisor = np.ones(len(matrix))
    else:
        raise ValueError("请选择 LIBS 逐谱归一化方法。")
    if np.any(divisor <= 0) or not np.all(np.isfinite(divisor)) or np.any(np.max(abs(matrix), axis=1) == 0):
        raise ValueError("含零信号样品或无效归一化除数，请检查样品编号和强度列。")
    values = matrix / divisor[:, None]
    mean = values.mean(axis=0)
    centered = values - mean
    # Suppress round-off from row normalization and repeated constant channels.
    active = np.ptp(values, axis=0) > np.max(abs(values), axis=0) * np.finfo(float).eps * 32
    if np.count_nonzero(active) < 3:
        raise ValueError("少于三条有变异的谱线，无法形成三个可辨识的主成分。")
    std = values.std(axis=0, ddof=1)
    if scale == "center":
        factors = np.ones(len(mean))
    elif scale == "zscore":
        factors = np.where(active, std, 1.)
    else:
        raise ValueError("请选择均值中心化或标准化。")
    centered[:, ~active] = 0.
    if np.any(factors <= 0) or not np.all(np.isfinite(factors)):
        raise ValueError("强度量级超出可辨识范围，请检查强度单位。")
    try:
        left, singular, vectors = np.linalg.svd(centered / factors, full_matrices=False)
    except np.linalg.LinAlgError:
        raise ValueError("主成分分解未收敛，请检查异常强度和谱线范围。") from None
    total = float(singular @ singular)
    # Same effective-rank threshold on variance as spectral_statistics.pca.
    rank = int(np.count_nonzero(singular > singular[0] * 1e-6))
    if rank < 3 or not math.isfinite(total) or total <= 0:
        raise ValueError(f"有效秩为 {rank}，不足以绘制 PC3。请补充独立样品或调整变量和预处理。")
    loadings = vectors[:3]
    scores = left[:, :3] * singular[:3]
    for i in range(3):
        if loadings[i, np.argmax(abs(loadings[i]))] < 0:
            scores[:, i] *= -1
            loadings[i] *= -1
    tied = bool(np.any(abs(np.diff(singular[:4])) <= 1e-6 * singular[0]))
    analysis = dict(rank=rank, explained=(100 * singular[:3] ** 2 / total).tolist(),
                    eigenvalues=(singular[:3] ** 2 / (len(matrix) - 1)).tolist(),
                    mean=mean.tolist(), std=std.tolist(), factors=factors.tolist(),
                    active=active.tolist(), loadings=loadings.tolist(), tied=tied)
    return analysis, scores, divisor


def calculate(ctx, p):
    from .research import missing, numeric, string
    names = p["features"]
    if len(ctx.rows) < 4 or len(names) < 3:
        raise ValueError("三维 PCA 需要至少 4 条独立光谱和 3 个变化的谱线通道。")
    if p.get("unit") not in ("counts", "relative"):
        raise ValueError("请明确选择计数或相对强度。")
    columns = [p["sample"], p["group"], *names]
    if len(set(columns)) != len(columns):
        raise ValueError("请从谱线中排除编号列、组别列和重复列。")
    samples, groups, seen, labels = [], [], set(), {}
    matrix = np.empty((len(ctx.rows), len(names)))
    for n, row in enumerate(ctx.rows, 2):
        sample = string(str(row[p["sample"]]), f"第 {n} 行样品编号", 80)
        group = string(str(row[p["group"]]), f"第 {n} 行组别", 40)
        if missing(sample) or missing(group) or sample in seen:
            raise ValueError(f"第 {n} 行编号重复或组别缺失。请为多次测量指定不同的测点编号。")
        seen.add(sample)
        labels[group] = True
        samples.append(sample)
        groups.append(group)
        for i, feature in enumerate(names):
            matrix[n - 2, i] = numeric(row[feature], f"第 {n} 行 {feature} 强度",
                                        low=0 if p["unit"] == "counts" else -1e100, high=1e100)
    if len(labels) > len(_MARKERS):
        raise ValueError("LIBS 组别超过 12 个，请核对组别列或分批比较。")
    result, scores, divisor = _pca(matrix, p["normalize"], p["scale"])
    warnings = ["组别仅用于标记，未参与主成分计算。聚集趋势不能作为宝石鉴定或产地结论。"]
    ignored = len(names) - sum(result["active"])
    if ignored:
        warnings.append(f"{ignored} 个恒定通道对方差无贡献，载荷按零列示。")
    if result["tied"]:
        warnings.append("存在近简并的主成分。轴向可能随舍入变化，应比较对应的子空间。")
    if len(labels) == 1:
        warnings.append("所有光谱属于同一组。若需分组对比，请检查组别列。")
    if len(np.unique(scores, axis=0)) < len(scores):
        warnings.append("多条光谱的三维得分完全重合。图中按原坐标绘制，编号请查附表。")
    # Warn when an orthographic view can hide nearby points. Do not move points,
    # alter scores or choose a view based on sample group separation.
    a, e = np.radians([p["azimuth"], p["elevation"]])
    plane = np.array([[-np.sin(a), np.cos(a), 0.],
                      [-np.cos(a)*np.sin(e), -np.sin(a)*np.sin(e), np.cos(e)]])
    projected = ((scores - scores.mean(axis=0)) / np.ptp(scores, axis=0)) @ plane.T
    if len(np.unique(np.floor(projected / .045), axis=0)) < len(scores):
        warnings.append("当前视角下部分点投影接近，单栏图可能重叠。可调整方位角或仰角，并核对得分表。")
    result.update(features=names, groups=list(labels), azimuth=p["azimuth"], elevation=p["elevation"],
                  normalize=p["normalize"], scale=p["scale"], unit=p["unit"])
    rows = [{"样品编号": sample, "组别": group, "PC1": float(s[0]), "PC2": float(s[1]),
             "PC3": float(s[2]), "归一化除数": float(norm)}
            for sample, group, s, norm in zip(samples, groups, scores, divisor, strict=True)]
    norm = {"none": "不作逐谱归一化", "total": "逐谱总强度归一化", "l2": "逐谱 L² 范数归一化"}[p["normalize"]]
    center = "按谱线减均值并除以样本标准差" if p["scale"] == "zscore" else "按谱线减均值"
    unit = "计数" if p["unit"] == "counts" else "相对强度"
    cumulative = sum(result["explained"])
    return dict(summary=f"{len(rows)} 条光谱 · {len(labels)} 组 · PC1–PC3 累计 {cumulative:.2f}%",
                warnings=warnings, rows=rows, libs_pca=result,
                axis=f"LIBS {unit}，{norm}，{center}，全矩阵奇异值分解。"
                     "正交投影，坐标轴分别标注方差贡献率。载荷与通道预处理见附表。")


def _legend_grid(count, width):
    """Keep the minimum row count without stretching the first row unnecessarily."""
    rows = math.ceil(count / max(1, int(width / 34)))
    return rows, math.ceil(count / rows)


def height(data, width):
    rows, _ = _legend_grid(len(data["libs_pca"]["groups"]), width)
    return max(85., width * .88) + 6 * rows


def draw(fig, data, cfg):
    from matplotlib.ticker import MaxNLocator
    from .grid_plots import _fit_3d_axes
    summary = data["libs_pca"]
    ax = fig.add_subplot(111, projection="3d", proj_type="ortho")
    ax.view_init(elev=summary["elevation"], azim=summary["azimuth"])
    ax.set_box_aspect((1, 1, 1), zoom=.84)
    pts = np.asarray([[row[k] for k in ("PC1", "PC2", "PC3")] for row in data["rows"]])
    groups = np.asarray([row["组别"] for row in data["rows"]])
    handles = []
    for n, label in enumerate(summary["groups"]):
        values = pts[groups == label]
        handles.append(ax.scatter(*values.T, s=min(24, .158 * cfg["width"]), marker=_MARKERS[n], depthshade=False,
                                  c=[colors(n, cfg)], edgecolors="black" if cfg["mono"] else "#243950",
                                  linewidths=.35))
    font = max(6., cfg["font"] - .7)
    for i, axis in enumerate((ax.xaxis, ax.yaxis, ax.zaxis)):
        axis.set_major_locator(MaxNLocator(3))
        axis.set_label_text(f"PC{i + 1} ({summary['explained'][i]:.2f}%)", fontsize=font)
        axis.labelpad = 1
        axis.pane.set_facecolor((1., 1., 1., 1.))
    ax.tick_params(pad=0, labelsize=font)
    ax.zaxis.set_tick_params(pad=3.)
    ax.zaxis.labelpad = 4.
    if cfg["legend"]:
        # Matplotlib fills columns first. Reorder handles and titles together
        # so the printed reading order still follows the input groups.
        _, columns = _legend_grid(len(handles), cfg["width"])
        order = [i for column in range(columns) for i in range(column, len(handles), columns)]
        # Leave space in each entry for the marker and the inter-column gap.
        chars = max(4, int((cfg["width"] - 5) * 72 / (25.4 * columns * font) - 3))
        titles = [wrap(summary["groups"][i], chars) for i in order]
        legend = ax.legend([handles[i] for i in order], titles, loc="lower center", bbox_to_anchor=(.5, .97),
                           frameon=False, ncol=columns, handlelength=1.,
                           columnspacing=.8, fontsize=font)
        for item in legend.get_texts():
            item.set_parse_math(False)
    _fit_3d_axes(fig, ax, cfg)


def attachments(data):
    from .app import csv_result
    result = data["libs_pca"]
    loadings = []
    for i, name in enumerate(result["features"]):
        loadings.append({"谱线通道": name, "有效": result["active"][i], "预处理均值": result["mean"][i],
                         "样本标准差": result["std"][i], "缩放除数": result["factors"][i],
                         **{f"PC{k+1} 载荷": result["loadings"][k][i] for k in range(3)}})
    variance = [{"主成分": f"PC{k+1}", "样本方差": value, "方差贡献率 (%)": result["explained"][k],
                 "累计贡献率 (%)": sum(result["explained"][:k+1])} for k, value in enumerate(result["eigenvalues"])]
    return {"libs-loadings.csv": csv_result(dict(rows=loadings, research=True)),
            "libs-variance.csv": csv_result(dict(rows=variance, research=True))}
