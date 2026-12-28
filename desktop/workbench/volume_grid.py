"""Bounded readers for complete, rectilinear 3D grids and spectral 4D arrays."""
from __future__ import annotations

from base64 import b64decode, b64encode
import codecs
from contextlib import contextmanager, ExitStack
from contextvars import ContextVar
import csv
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO, TextIOWrapper
from itertools import chain, islice
import json
import math
import mmap
from pathlib import Path
import re
import shutil
from tempfile import TemporaryFile

import numpy as np

from . import volume_units as units

AXES = "xyz"
MAX_CELLS = 2_000_000
MAX_SPECTRA = 120_000
MAX_INTENSITIES = 16_000_000
MAX_AXIS = 4096
MAX_WAVELENGTHS = 16_384
_CHUNK_NUMBERS = 65536
_RAM_LIMIT = 16 * 1024**2
_CANCEL = ContextVar("volume_cancellation", default=())


class VolumeCancelled(ValueError):
    """Abort the whole calculation, never return a partly computed volume."""


def check_cancel():
    for event in _CANCEL.get():
        if event.is_set():
            raise VolumeCancelled("体数据任务已取消。")


@contextmanager
def cancellable(cancel_event):
    """Set a request-local event for reading, calculation, rendering and export."""
    if cancel_event is None:
        yield
        return
    token = _CANCEL.set((*_CANCEL.get(), cancel_event))
    try:
        check_cancel()
        yield
    finally:
        _CANCEL.reset(token)


def _allocate(ctx, shape, resources):
    """Large matrices live only for this attempt, next to the local project database."""
    size = math.prod(shape) * np.dtype(float).itemsize
    store = getattr(ctx.store, "path", None)
    if size <= _RAM_LIMIT or resources is None or not store:
        return np.empty(shape, dtype=float)
    folder = Path(store).parent
    try:
        if shutil.disk_usage(folder).free < size + 4 * 1024**2:
            raise ValueError(f"数据目录剩余空间不足，本次体计算需要约 {math.ceil(size/1024**2)+4} MiB 临时空间。")
        stream = resources.enter_context(TemporaryFile(dir=folder, prefix=".volume-"))
        stream.truncate(size)
        mapping = resources.enter_context(mmap.mmap(stream.fileno(), size, access=mmap.ACCESS_WRITE))
    except OSError:
        raise ValueError("无法创建体数据临时文件，请检查数据目录的可用空间和写入权限。") from None
    return np.ndarray(shape, dtype=float, buffer=mapping)


@contextmanager
def open_grid(ctx, p, *, spectral):
    """Only owned arrays and plain values may escape the workspace lifetime."""
    try:
        with ExitStack() as resources:
            grid = read(ctx, p, spectral=spectral, resources=resources)
            try:
                yield grid
                check_cancel()
            finally:
                grid.values = None
    except MemoryError:
        raise ValueError("可用内存不足，请关闭其他任务或缩小测量范围。") from None


@dataclass
class Grid:
    axes: list
    values: np.ndarray
    wavelengths: np.ndarray | None
    files: list
    warnings: list
    mask: np.ndarray | None = None


def add_mask(view, mask):
    if mask is not None:
        view.update(mask=b64encode(np.packbits(mask, bitorder="little").tobytes()).decode("ascii"),
                    excluded=int(np.count_nonzero(mask)))
    return view


def mask_array(view, shape):
    if "mask" not in view and "excluded" not in view:
        return None
    count = math.prod(shape)
    size = (count+7)//8
    text = view.get("mask")
    if (not 0 < count <= MAX_CELLS or type(view.get("excluded")) is not int
            or not isinstance(text, str) or len(text) != 4*((size+2)//3)):
        raise ValueError("归档掩码尺寸不正确，请重新计算。")
    try:
        raw = np.frombuffer(b64decode(text, validate=True), dtype=np.uint8)
    except (ValueError, TypeError):
        raise ValueError("归档掩码无法解码，请重新计算。") from None
    bits = np.unpackbits(raw, bitorder="little")
    if (len(raw) != size or bits[count:].any() or int(bits.sum()) != view["excluded"]
            or view["excluded"] >= count):
        raise ValueError("归档掩码与体素数不一致，请重新计算。")
    return bits[:count].view(np.bool_).reshape(shape)


def encode(values):
    """Lossless little-endian binary64 data in the existing JSON result container."""
    check_cancel()
    return b64encode(np.ascontiguousarray(values, dtype="<f8")).decode("ascii")


def decode(text, shape, maximum):
    size = math.prod(shape)
    if (not 0 < size <= maximum or any(n <= 0 for n in shape)
            or not isinstance(text, str) or len(text) != 4 * ((size*8+2)//3)):
        raise ValueError("归档体数据尺寸不正确，请重新计算。")
    try:
        values = np.frombuffer(b64decode(text, validate=True), dtype="<f8").reshape(shape)
    except (TypeError, ValueError):
        raise ValueError("归档体数据无法解码，请重新计算。") from None
    if not np.all(np.isfinite(values)):
        raise ValueError("归档体数据存在无效数值，请重新计算。")
    return values


def _encoding(raw):
    decoder = codecs.getincrementaldecoder("utf-8-sig")()
    try:
        for i in range(0, len(raw), 131072):
            check_cancel()
            decoder.decode(raw[i:i+131072])
        decoder.decode(b"", final=True)
    except UnicodeError:
        return "gb18030"
    return "utf-8-sig"


def _rows(asset, headers):
    """Match research.table headings, without a second list of all CSV strings."""
    from . import analysis
    meta = json.loads(asset.get("metadata") or "{}")
    sheet = meta.get("sheet")
    raw = asset["content"]
    if asset.get("suffix") == ".xlsx" or (not sheet and (asset.get("mapping") or {}).get("table") is not None):
        source = iter(analysis.table_rows(asset))
    elif sheet:
        source = csv.reader(TextIOWrapper(BytesIO(raw), encoding="utf-8-sig", newline=""), strict=True)
    else:
        stream = TextIOWrapper(BytesIO(raw), encoding=_encoding(raw), newline="")
        lines = (line.rstrip("\r\n") for line in stream if line.strip() and not line.lstrip().startswith(("#", "//")))
        first = list(islice(lines, 20))
        if not first:
            raise ValueError("体数据分块为空。")
        if any(c in first[0] for c in ",;\t") or asset.get("suffix") == ".csv":
            try:
                dialect = csv.Sniffer().sniff("\n".join(first), delimiters=",;\t")
            except csv.Error:
                dialect = csv.excel
            source = csv.reader(chain(first, lines), dialect, strict=True)
        else:
            source = (line.split() for line in chain(first, lines))
    if not sheet or sheet.get("header"):
        actual = [str(v).strip() for v in next(source, [])]
    else:
        actual = [f"C{i+1}" for i in range(len(sheet["columns"]))]
    if actual != headers:
        raise ValueError("分块表头与主表不同，请统一各列名称、顺序及单位。")
    yield from source


def _chunks(ctx, p, names, snapshots, mask_index=None):
    from .research import numeric
    idx = [ctx.headers.index(k) for k in names]
    # The parser sees every column, even on the coordinate-only pass.
    chunk_size = min(8192, max(1, _CHUNK_NUMBERS//len(ctx.headers)))
    for key in [None, *p.get("blocks", [])]:
        check_cancel()
        asset = ctx.asset if key is None else ctx.source(key, "table")
        fingerprint = (sha256(asset["content"]).digest(), sha256((asset.get("metadata") or "").encode()).digest())
        if snapshots.setdefault(key, fingerprint) != fingerprint:
            raise ValueError("同一分块在读取期间发生变化，请重新打开数据。")
        current = asset.get("name", "数据表")
        try:
            rows = _rows(asset, ctx.headers)
            line = 2
            while True:
                check_cancel()
                block = []
                for values in islice(rows, chunk_size):
                    if len(values) != len(ctx.headers):
                        raise ValueError(f"第 {line+len(block)} 行列数与表头不符。")
                    if mask_index is not None:
                        flag = numeric(values[idx[mask_index]], f"第 {line+len(block)} 行掩码")
                        if flag not in (0., 1.):
                            raise ValueError(f"第 {line+len(block)} 行掩码只允许 0（保留）或 1（排除）。")
                        if flag:
                            # An excluded value can be missing, nonnumeric or a saturation sentinel.
                            block.append([values[i] for i in idx[:mask_index]] + [1.] + [0.]*(len(idx)-mask_index-1))
                            continue
                    block.append([values[i] for i in idx])
                if not block:
                    break
                try:
                    numbers = np.asarray(block, dtype=float)
                    if not np.all(np.isfinite(numbers)) or np.max(np.abs(numbers)) > 1e100:
                        raise ValueError()
                except (ValueError, OverflowError, TypeError):
                    for i, row in enumerate(block, line):
                        for name, value in zip(names, row, strict=True):
                            numeric(value, f"第 {i} 行 {name}", low=-1e100, high=1e100)
                    raise ValueError("存在无法识别的体数据数值。") from None
                yield current, line, numbers
                line += len(block)
            if line == 2:
                raise ValueError("只有表头，分块中没有测点。")
            del rows, asset
        except VolumeCancelled:
            raise
        except (csv.Error, UnicodeError):
            raise ValueError(f"“{current}”的编码或分隔格式有误。") from None
        except ValueError as exc:
            raise ValueError(f"“{current}”{exc}") from None


def _wavelength(name):
    match = re.fullmatch(r"(?:(?:[λw]|波长)\s*=?\s*)?(\d+(?:\.\d*)?)\s*(?:nm|纳米)?", name, re.I)
    if not match or not 0 < float(match[1]) <= 1e6:
        raise ValueError(f"“{name}”不是可识别的 nm 谱列，请使用 415.2 或 415.2 nm 等列名。")
    return float(match[1])


def _axis_check(axis, label, notes):
    gaps = np.diff(axis)
    if not 2 <= len(axis) <= MAX_AXIS:
        raise ValueError(f"{label} 轴须有 2–{MAX_AXIS} 个不同坐标，请检查是否缺层。")
    if min(gaps) <= 128 * np.finfo(float).eps * max(1., np.max(np.abs(axis))):
        raise ValueError(f"{label} 轴存在近乎重合的坐标，请核实浮点精度或单位。")
    if max(gaps) > min(gaps) * 1.00001:
        notes.append(f"{label} 轴非等间距，按实际坐标计算。请核对大间隔处是否漏测整层。")


def read(ctx, p, *, spectral, resources=None):
    """Discover axes, then fill one dense array with duplicate checks per chunk."""
    check_cancel()
    axes = [p[key] for key in AXES]
    units.axes(axes, spectral, p.get("position_unit"))
    mask_column = p.get("mask")
    units.mask(ctx.headers, mask_column)
    wide = spectral and p["format"] == "wide"
    long = spectral and not wide
    wavelength = None
    if wide:
        if p.get("intensity") or p.get("wavelength") or not p.get("spectra"):
            raise ValueError("宽表请选择光谱列，留空长表的波长列及强度列。")
        pairs = sorted((_wavelength(k), k) for k in p["spectra"])
        wavelength = np.array([v for v, _ in pairs])
        if len(pairs) < 3 or np.any(np.diff(wavelength) <= 0):
            raise ValueError("至少选择 3 个不同波长，不能重复波长。")
        columns = [k for _, k in pairs]
    else:
        if long and (p.get("spectra") or not p.get("wavelength") or not p.get("intensity")):
            raise ValueError("长表请选择波长和强度列，留空宽表的光谱列。")
        if long:
            units.wavelength(p["wavelength"])
        units.intensity(p["intensity"], p["unit"])
        columns = [p["intensity"]]
    keys = [*axes, *([p["wavelength"]] if long else [])]
    inputs = keys + ([mask_column] if mask_column else []) + columns
    if len(set(inputs)) != len(inputs):
        raise ValueError("坐标、波长和强度须取不同列。")
    n_axes = len(keys)
    distinct = [set() for _ in keys]
    files, notes, snapshots = [], [], {}
    count = 0
    for current, line, block in _chunks(ctx, p, keys, snapshots):
        if line == 2:
            files.append(current)
        count += len(block)
        if (count * len(columns) > (MAX_INTENSITIES if spectral else MAX_CELLS)
                or (wide and count > MAX_SPECTRA)):
            raise ValueError("体数据超过单次计算上限，请缩小空间范围或波段。")
        for i in range(n_axes):
            distinct[i].update(np.unique(block[:, i]))
            if len(distinct[i]) > (MAX_WAVELENGTHS if i == 3 else MAX_AXIS):
                raise ValueError(f"“{keys[i]}”不同坐标过多，请检查单位和网格。")
    if p.get("blocks"):
        conditions = [json.loads(ctx.asset.get("metadata") or "{}").get("conditions", {})]
        conditions.extend(item.get("conditions", {}) for item in ctx.inputs if item["id"] in p["blocks"])
        for key, label in (("instrument", "仪器"), ("temperature_c", "温度")):
            if len({c[key] for c in conditions if c.get(key) is not None}) > 1:
                notes.append(f"分块记录的{label}不同，请复核各层实验条件和标定是否可比。")
    grid = [np.array(sorted(v), dtype=float) for v in distinct]
    sizes = [len(v) for v in grid]
    for label, vector in zip(axes, grid[:3], strict=True):
        if np.max(np.abs(vector)) > 1e10:
            raise ValueError(f"{label} 轴超出适用范围，请核对单位。")
        _axis_check(vector, label, notes)
    if p.get("expected_z") and p["expected_z"] != sizes[2]:
        raise ValueError(f"预期 {p['expected_z']} 层，实测 {sizes[2]} 层。请检查漏测或额外的分块。")
    if long:
        wavelength = grid[3]
        if len(wavelength) < 3 or min(wavelength) <= 0 or max(wavelength) > 1e6:
            raise ValueError("每条光谱至少需要 3 个不同的正波长数值，单位 nm。")
    if spectral and (len(wavelength) > MAX_WAVELENGTHS or
                     np.min(np.diff(wavelength)) <= 128*np.finfo(float).eps*max(1., wavelength[-1])):
        raise ValueError("波长数超限或有近乎重合的波长，请检查单位和数值精度。")
    cells = math.prod(sizes[:3])
    if cells > (MAX_SPECTRA if spectral else MAX_CELLS) or math.prod(sizes) * len(columns) > MAX_INTENSITIES:
        raise ValueError("坐标组合超过网格上限，请检查是否为完整直角网格并核对各轴精度。")
    expected = math.prod(sizes)
    if expected != count:
        raise ValueError(f"完整网格应有 {expected} 行，实测 {count} 行。请检查缺点、空层、重复坐标及光谱覆盖。")
    check_cancel()
    values = _allocate(ctx, (expected, len(columns)), resources)
    seen = np.zeros(expected, dtype=bool)
    flags = np.full(cells, -1, dtype=np.int8) if mask_column else None
    measured = np.zeros(sizes[2], dtype=bool)
    nonzero = np.zeros_like(measured)
    for current, line, block in _chunks(ctx, p, inputs, snapshots, n_axes if mask_column else None):
        coords = [np.searchsorted(axis, block[:, i]) for i, axis in enumerate(grid)]
        index = np.ravel_multi_index(coords, sizes)
        if np.any(seen[index]) or np.unique(index).size < len(index):
            raise ValueError(f"“{current}”第 {line}–{line+len(index)-1} 行发现重复坐标，禁止覆盖已有测量值。")
        seen[index] = True
        if mask_column:
            voxel = index // len(wavelength) if long else index
            excluded = block[:, n_axes].astype(np.int8)
            changed = np.any((flags[voxel] != -1) & (flags[voxel] != excluded))
            flags[voxel] = excluded
            if changed or np.any(flags[voxel] != excluded):
                raise ValueError("同一体素各波长的掩码须一致，不能只排除部分波长。")
            measured[coords[2][excluded == 0]] = True
        else:
            measured[coords[2]] = True
        data = block[:, n_axes + int(bool(mask_column)):]
        if p["unit"] in ("counts", "cps") and np.min(data) < 0:
            raise ValueError("原始计数和计数率须非负，若已扣除背景，请核实相对强度单位。")
        nonzero[coords[2][np.any(data, axis=1)]] = True
        values[index] = data
    if not np.all(seen):
        raise ValueError("存在缺失测点，请补全笛卡尔积网格。")
    shape = sizes[:3] + ([len(wavelength)] if spectral else [])
    values = values.reshape(shape)
    mask = None if flags is None else flags.astype(bool).reshape(sizes[:3])
    if mask is not None:
        count = int(mask.sum())
        if count == cells:
            raise ValueError("掩码排除了全部体素，没有可计算的测点。")
        notes.append(f"掩码排除 {count}/{cells} 个体素。灰色空位不参与计算，附表中标记为 1。")
        if not np.all(measured):
            notes.append(f"有 {int((~measured).sum())} 层已全部屏蔽，未作为零强度层处理。")
    if np.any(measured & ~nonzero):
        notes.append("含全零层，按实测零值保留。空白或缺失层须另行补测。")
    check_cancel()
    return Grid(grid[:3], values, wavelength, files, notes, mask)


def edges(axis):
    """Voronoi boundaries for uneven samples, half a local step beyond the ends."""
    half = np.diff(axis) / 2
    return np.r_[axis[0]-half[0], axis[:-1]+half, axis[-1]+half[-1]]


def select(axes, defaults, p):
    selected = []
    for dim, axis, default in zip(AXES, axes, defaults, strict=True):
        coord = p.get("pick_"+dim)
        if coord is None:
            selected.append(int(default))
        else:
            limits = edges(axis)
            if not limits[0] <= coord <= limits[-1]:
                raise ValueError(f"所选 {dim} 坐标越出网格，请在切片中重新选点。")
            selected.append(int(np.argmin(abs(axis-coord))))
    return tuple(selected)
