"""Archivable volumetric results. All scientific values use every input row."""
from __future__ import annotations

import csv
from io import BytesIO
import json

import numpy as np

from . import volume_grid as grids
from . import volume_spectra as pl
from . import volume_surface as surface
from .volume_rays import basis

_UNITS = {"counts": "计数", "cps": "s⁻¹", "relative": "相对强度"}
_POSITION = {"um": "μm", "mm": "mm", "nm": "nm"}
PLANES = ((0, 1, 2), (0, 2, 1), (1, 2, 0))


class _Csv:
    """Keep one UTF-8 buffer even for a million-row section."""
    def __init__(self):
        self.buffer = BytesIO()
        self.buffer.write(b"\xef\xbb\xbf")

    def write(self, text):
        self.buffer.write(text.encode("utf-8"))

    def bytes(self):
        grids.check_cancel()
        return self.buffer.getvalue()


def _view(grid, p, pick, values, spectral):
    view = dict(axes=[axis.tolist() for axis in grid.axes], axis_names="XYZ" if spectral else "hkl",
                position_unit=_POSITION[p["position_unit"]] if spectral else "r.l.u.",
                signal_unit=_UNITS[p["unit"]], files=grid.files, pick=list(pick),
                view=[p["azimuth"], p["elevation"]], values=grids.encode(np.ma.getdata(values)))
    return grids.add_mask(view, grid.mask)


def arrays(data):
    grids.check_cancel()
    view = data["volume"]
    axes = [np.asarray(x, dtype=float) for x in view["axes"]]
    if (len(axes) != 3 or any(not 2 <= len(x) <= grids.MAX_AXIS or x.ndim != 1
                               or not np.all(np.isfinite(x)) or np.any(np.diff(x) <= 0.) for x in axes)):
        raise ValueError("归档体数据坐标无效，请重新计算。")
    shape = [len(x) for x in axes]
    spectral = "pl_volume" in data
    maximum = grids.MAX_SPECTRA*3 if spectral else grids.MAX_CELLS
    values = grids.decode(view["values"], shape+([3] if spectral else []), maximum)
    pick = view["pick"]
    if len(pick) != 3 or any(type(i) is not int or not 0 <= i < n for i, n in zip(pick, shape)):
        raise ValueError("归档体素选点无效，请重新计算。")
    mask = grids.mask_array(view, shape)
    if mask is not None:
        if mask[tuple(pick)] or np.any(values[mask] != 0.):
            raise ValueError("归档掩码与选点或强度不一致，请重新计算。")
        values = np.ma.array(values, mask=np.broadcast_to(mask[..., None], values.shape) if spectral else mask)
    return axes, values


def coordinates(axes, index):
    return [float(v[i]) for v, i in zip(axes, index, strict=True)]


def _size(shape):
    return " × ".join(map(str, shape))


def _angles(p):
    angles = [[p["azimuth"], p["elevation"]]]
    for candidate in ([-90., 90.], [-90., 0.], [0., 0.]):
        if all(abs(basis(*candidate)[2] @ basis(*a)[2]) < .985 for a in angles):
            angles.append(candidate)
        if len(angles) == 3:
            break
    return angles


def _shape_notes(grid, names, unit):
    spans = [np.ptp(grids.edges(axis)) for axis in grid.axes]
    if min(spans)*4 < max(spans):
        limits = "、".join(f"{key} [{float(axis[0])}, {float(axis[-1])}]" for key, axis in zip(names, grid.axes))
        grid.warnings.append(f"网格坐标范围（{unit}）为 {limits}。细长切片按真实比例显示，短轴只标出选点刻度，"
                             "标题给出范围或跨度 Δ。可在切片位置输入坐标。")
    return spans


def _nearest_valid(grid, ref):
    """Closest measured point in displayed coordinates, never snap to a hole."""
    near = tuple(int(np.argmin(abs(v-h))) for v, h in zip(grid.axes, ref, strict=True))
    if grid.mask is None or not grid.mask[near]:
        return near
    dist = [(axis-center)**2 for axis, center in zip(grid.axes, ref, strict=True)]
    best = np.inf
    for start in range(0, grid.mask.size, 65536):
        grids.check_cancel()
        ids = np.arange(start, min(grid.mask.size, start+65536))
        ijk = np.unravel_index(ids, grid.mask.shape)
        delta = sum(d[k] for d, k in zip(dist, ijk, strict=True))
        delta[grid.mask[ijk]] = np.inf
        loc = np.argmin(delta)
        if delta[loc] < best:
            best = delta[loc]
            near = tuple(int(k[loc]) for k in ijk)
    grid.warnings.append("目标反射的最近网格点已屏蔽，改用最近的有效测点。")
    return near


def _pick(grid, default, p):
    index = grids.select(grid.axes, default, p)
    if grid.mask is not None and grid.mask[index]:
        raise ValueError("所选测点已被掩码排除，请改选有效位置。")
    return index


def reciprocal(ctx, p):
    with grids.open_grid(ctx, p, spectral=False) as grid:
        return _reciprocal(grid, p)


def _reciprocal(grid, p):
    source = grid.values if grid.mask is None else np.ma.array(grid.values, mask=grid.mask)
    ref = [p[k+"0"] for k in "hkl"]
    if p["frame"] == "offset":
        grid.axes = [v+h for v, h in zip(grid.axes, ref, strict=True)]
    elif any(p[k].strip().startswith(("Δ", "δ")) for k in "xyz"):
        raise ValueError("坐标列标注了增量，请确认后选相对目标反射坐标。")
    if any(v[0] > h or v[-1] < h or np.any(np.diff(v) <= 0.) for v, h in zip(grid.axes, ref, strict=True)):
        raise ValueError("目标反射必须在测量范围内。请核对 h、k、l 及绝对或相对坐标。")
    _shape_notes(grid, "hkl", "r.l.u.")
    near = _nearest_valid(grid, ref)
    pick = _pick(grid, near, p)
    if grid.mask is not None and grid.mask.any():
        grid.warnings.append("仅在八个顶点均有效的网格单元内提取等值面，未跨越掩码插值。")
    if not all(np.any(np.isclose(axis, value, atol=1e-12, rtol=0.)) for axis, value in zip(grid.axes, ref)):
        grid.warnings.append("理论反射位置不在实测网格上，表中给出最近测点。")
    vmin, vmax = float(source.min()), float(source.max())
    target = p["level"]
    if p["level_type"] == "range":
        if not 0. < target < 100.:
            raise ValueError("百分比阈值须大于 0 且小于 100。")
        target = vmin + (vmax-vmin)*target/100
    vertices, faces = surface.mesh(grid.axes, source, target)
    opened, junctions = surface.boundary_counts(faces)
    if np.any(np.ptp(vertices, axis=0) == 0.):
        grid.warnings.append("等值面落在同一坐标平面。侧视无可见面时按实际投影显示边线。")
    if opened:
        grid.warnings.append("等值面存在开放边界，可能超出实测范围。未补零或封口。")
    if junctions:
        grid.warnings.append("阈值处存在非流形交界，建议微调阈值并核查等强度平台。")
    maximum = tuple(map(int, np.unravel_index(np.argmax(source), source.shape)))
    locations = {}
    for role, ijk in (("选点", pick), ("目标反射最近点", near), ("实测最大值", maximum)):
        locations.setdefault(ijk, []).append(role)
    unit = _UNITS[p["unit"]]
    rows = []
    for ijk, labels in locations.items():
        h, k, l = coordinates(grid.axes, ijk)
        rows.append({"位置": " · ".join(labels), "h (r.l.u.)": h, "k (r.l.u.)": k, "l (r.l.u.)": l,
                     "Δh": h-ref[0], "Δk": k-ref[1], "Δl": l-ref[2], f"强度 ({unit})": float(source[ijk])})
    label = "["+" ".join(map(str, ref))+"]*"
    descriptor = dict(reference=ref, label=label, level=target, minimum=vmin, maximum=vmax,
                      vertices=len(vertices), triangles=len(faces), open_edges=opened,
                      nonmanifold=junctions, angles=_angles(p))
    return dict(volume=_view(grid, p, pick, source, False), scattering=descriptor, rows=rows,
                summary=f"{label} · {_size(source.shape)} · I = {target:.6g} {unit} · {len(faces)} 个三角面",
                warnings=grid.warnings, axis=f"{len(grid.files)} 份测量表。{label} 附近 I = {target:.8g} {unit}。"
                "按实际坐标作六四面体分割、边上线性插值及正交投影。"
                "(a) 标注方位角和仰角。(a)–(c) 十字为目标反射投影，(d)–(f) 十字为实测选点。"
                "h、k、l 以 r.l.u. 作正交坐标显示，未换算非正交晶系的倒易度量。")


def _geometry_bytes(descriptor, vertices, faces):
    """Stream vertex/index triples without creating nested lists for the whole mesh."""
    def dump(obj):
        return json.dumps(obj, allow_nan=False, separators=(",", ":")).encode()
    stream = BytesIO()
    stream.write(dump(descriptor)[:-1])
    for key, array in (("vertices", vertices), ("triangles", faces)):
        stream.write(b',' + dump(key) + b':[')
        for start in range(0, len(array), 4096):
            grids.check_cancel()
            if start:
                stream.write(b',')
            stream.write(dump(array[start:start+4096].tolist())[1:-1])
        stream.write(b']')
    stream.write(b'}')
    return stream.getvalue()


def reciprocal_files(data):
    axes, values = arrays(data)
    desc = data["scattering"]
    view = data["volume"]
    vertices, faces = surface.mesh(axes, values, desc["level"])
    geometry = dict(schema=1, unit="r.l.u.", signal_unit=view["signal_unit"], surface=desc,
                    coordinates="h,k,l", index_base=0)
    has_mask = np.ma.isMaskedArray(values)
    if has_mask:
        geometry.update(excluded=view["excluded"], mask_rule="all eight cell corners must be valid")
    stream = _Csv()
    writer = csv.writer(stream)
    header = ["截面", "h (r.l.u.)", "k (r.l.u.)", "l (r.l.u.)", f"强度 ({view['signal_unit']})"]
    if has_mask:
        header.append("掩码 (1=排除)")
    writer.writerow(header)
    for a, b, c in PLANES:
        label = "hkl"[a]+"hkl"[b]
        k = list(view["pick"])
        for i in range(len(axes[a])):
            grids.check_cancel()
            k[a] = i
            for j in range(len(axes[b])):
                k[b] = j
                index = tuple(k)
                excluded = has_mask and values.mask[index]
                row = [label, *coordinates(axes, k), "" if excluded else values[index]]
                if has_mask:
                    row.append(int(excluded))
                writer.writerow(row)
    return {"reciprocal-surface.json": _geometry_bytes(geometry, vertices, faces),
            "reciprocal-slices.csv": stream.bytes()}


def spectral(ctx, p):
    with grids.open_grid(ctx, p, spectral=True) as grid:
        return _spectral(ctx, grid, p)


def _spectral(ctx, grid, p):
    channels, errors, result = pl.decompose(ctx, p, grid)
    extent = _shape_notes(grid, "XYZ", _POSITION[p["position_unit"]])
    if min(np.diff(axis).min() for axis in grid.axes) < np.linalg.norm(extent)/120.:
        grid.warnings.append("部分体素在预览或印刷时可能小于一个像素。若全图采样未命中信号，将复核最亮体素所在像素的中心穿越射线。请结合切片与附表判断。")
    maxima = np.maximum(channels, 0.).sum(axis=3)
    default = np.unravel_index(np.argmax(maxima), maxima.shape)
    pick = _pick(grid, default, p)
    pos = coordinates(grid.axes, pick)
    view = _view(grid, p, pick, channels, True)
    unit = view["signal_unit"]
    plane = basis(p["cut_azimuth"], p["cut_elevation"])[2]
    result.update(raw=grid.values[pick].tolist(), cut_normal=plane.tolist(), density=p["density"],
                  excitation=p.get("excitation_nm"), corrected=p["corrected"])
    if p["density"]*min(extent)/max(extent) < .05:
        grid.warnings.append("体绘制对比度可能偏低，请调整视角或不透明度系数。显示不额外放大实测强度。")
    if not p["corrected"]:
        grid.warnings.append("尚未确认暗信号及仪器光谱响应校正。伪彩色仅供同条件下的定性比较。")
    if result["mode"] == "reference":
        result["rmse"] = grids.encode(errors)
        result["fit"] = (np.asarray(result["basis"]) @ channels[pick]).tolist()
        result["selected_rmse"] = float(errors[np.ravel_multi_index(pick, maxima.shape)])
        method = f"参考谱“{result['reference']}”逐列归一至峰高 1 后以非负最小二乘分解"
        quantity = "拟合系数"
    else:
        unit += "·nm"
        quantity = "带积分"
        method = "按实测波长逐段线性插值和梯形积分"
        if result["background"] == "linear":
            method += "，各波段扣除端点连线"
    result["unit"] = unit
    rows = []
    for k, name in enumerate(pl.NAMES):
        channel = channels[..., k]
        valid = channel if grid.mask is None else channel[~grid.mask]
        row = {"通道": name}
        if result["mode"] == "bands":
            row["起始 (nm)"], row["终止 (nm)"] = result["bands"][k]
        row.update({f"选点 {axis} ({view['position_unit']})": pos[i] for i, axis in enumerate("XYZ")})
        row.update({f"选点{quantity} ({unit})": float(channel[pick]), f"均值 ({unit})": float(valid.mean()),
                    f"最大值 ({unit})": float(valid.max()), f"显示除数 ({unit})": result["scale"][k]})
        rows.append(row)
    xyz = ", ".join(f"{v:.6g}" for v in pos)
    excitation = (f"激发 {result['excitation']:g} nm。" if result["excitation"] is not None
                  else "激发波长未记录。")
    if result["excitation"] is None:
        grid.warnings.append("建议补充激发波长，以便跨批次比较。")
    normal = ", ".join(f"{v:.4g}" for v in plane)
    return dict(volume=view, pl_volume=result, rows=rows, warnings=grid.warnings,
                summary=f"{_size(maxima.shape)} 体素 · {len(grid.wavelengths)} 波长 · ({xyz}) {view['position_unit']}",
                axis=f"{len(grid.files)} 份测量表。{excitation}{method}。{quantity}单位为 {unit}。"
                f"剖面经过选点，移除法向 ({normal}) 所指一侧。体素按穿越长度由前至后合成。"
                "(d)–(f) 十字为实测选点。"
                "伪彩色表示通道强度，不能直接判定缺陷归属或浓度。")


def spectral_files(data):
    axes, channels = arrays(data)
    view = data["volume"]
    info = data["pl_volume"]
    selected = _Csv()
    spectra = csv.writer(selected)
    columns = [info["wavelengths"], info["raw"]]
    names = ["波长 (nm)", f"选点原始强度 ({view['signal_unit']})"]
    reference = info["mode"] == "reference"
    if reference:
        columns.extend((info["fit"], np.subtract(info["raw"], info["fit"])))
        names.extend(("拟合强度", "残差"))
        columns.extend(np.asarray(info["basis"]).T)
        names.extend([f"{label}通道参考谱 (峰高 1)" for label in pl.NAMES])
    else:
        columns.extend(np.asarray(info["weights"]).T)
        names.extend([f"{label}通道积分权重 (nm)" for label in pl.NAMES])
    spectra.writerow(names)
    spectra.writerows(zip(*columns, strict=True))
    stream = _Csv()
    writer = csv.writer(stream)
    header = [f"{k} ({view['position_unit']})" for k in "XYZ"]
    header.extend([f"{label}通道 ({info['unit']})" for label in pl.NAMES])
    errors = None
    if reference:
        errors = grids.decode(info["rmse"], channels.shape[:3], grids.MAX_SPECTRA)
        header.append(f"RMSE ({view['signal_unit']})")
    has_mask = np.ma.isMaskedArray(channels)
    if has_mask:
        header.append("掩码 (1=排除)")
    writer.writerow(header)
    for n, ijk in enumerate(np.ndindex(channels.shape[:3])):
        if n % 1024 == 0:
            grids.check_cancel()
        excluded = has_mask and channels.mask[(*ijk, 0)]
        row = [*coordinates(axes, ijk), *(("", "", "") if excluded else channels[ijk])]
        if errors is not None:
            row.append("" if excluded else errors[ijk])
        if has_mask:
            row.append(int(excluded))
        writer.writerow(row)
    return {"spectral-voxels.csv": stream.bytes(),
            "spectral-selected.csv": selected.bytes()}
