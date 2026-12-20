"""Galactic SPC 0x4B. Byte layout and scale factors follow Galactic's SPC.H."""
from hashlib import sha256
import math
from struct import unpack_from

import numpy as np


_UNITS = {1: "cm⁻¹", 2: "μm", 3: "nm", 4: "s", 5: "min", 6: "Hz", 7: "kHz",
          8: "MHz", 9: "m/z", 10: "ppm", 11: "d", 12: "yr", 13: "Raman shift (cm-1)",
          14: "eV", 16: "diode", 17: "channel", 18: "°", 19: "°F", 20: "°C", 21: "K",
          22: "points", 23: "ms", 24: "μs", 25: "ns", 26: "GHz", 27: "cm", 28: "m",
          29: "mm", 30: "h"}
_SIGNALS = {
    1: "INTERFEROGRAM", 2: "ABSORBANCE", 3: "KUBELKA-MUNK", 4: "COUNTS",
    5: "VOLTS", 6: "DEGREES", 7: "mA", 8: "mm", 9: "mV", 10: "LOG(1/R)",
    11: "PERCENT", 12: "INTENSITY", 13: "RELATIVE INTENSITY", 14: "ENERGY",
    16: "dB", 19: "°F", 20: "°C", 21: "K", 22: "N", 23: "K (EXTINCTION)",
    24: "REAL", 25: "IMAGINARY", 26: "COMPLEX",
    128: "TRANSMISSION", 129: "REFLECTANCE", 130: "SINGLE BEAM", 131: "EMISSION",
}


def _labels(raw):
    labels = raw[218:248].split(b"\0") if raw[0] & 32 else []
    return ["".join(c for c in label.decode("utf-8", "replace") if c.isprintable()).strip()
            for label in (labels + [b""] * 3)[:3]]


def signal(raw):
    return _labels(raw)[1] or _SIGNALS.get(raw[29], "")


def _header(raw):
    if len(raw) < 544 or raw[1] != 0x4B:
        raise ValueError("仅支持完整的新版小端 SPC 文件（0x4B）。")
    flags, _, technique, exponent, n, first, last, count = unpack_from("<BBBbIddI", raw)
    if not 1 <= count <= 4096 or (count > 1 and not flags & 4):
        raise ValueError("SPC 子谱数须为 1–4096，且与多谱标志一致。")
    if flags & 24 == 24 or (flags & 64 and not flags & 128):
        raise ValueError("SPC 序列或独立 X 数组标志相互冲突。")
    return flags, technique, exponent, n, first, last, count


def check_kind(raw, kind):
    count = _header(raw)[-1]
    custom = _labels(raw)[0].lower().replace(" ", "")
    code = raw[28]
    if custom:
        axes = {3: ("nm", "nanometers", "nanometres", "wavelength(nm)", "波长(nm)"),
                1: ("cm-1", "cm^-1", "cm⁻¹", "1/cm", "wavenumber(cm-1)", "波数(cm⁻¹)"),
                13: ("ramanshift(cm-1)", "ramanshift(cm⁻¹)", "拉曼位移(cm⁻¹)")}
        recognized = next((key for key, names in axes.items() if custom in names), None)
        if code == 13 and recognized == 1 and custom.startswith(("1/", "cm")):
            recognized = 13
        if recognized is None or code not in (0, recognized):
            raise ValueError("SPC 自定义横轴缺少明确单位或与轴代码冲突，请核对原件。")
        code = recognized
    if code != {"ir": 1, "uvvis": 3, "raman": 13}.get(kind):
        raise ValueError("SPC 横轴与技术不符或单位未知，请使用 nm、波数或拉曼位移谱。")
    return count


def signature(meta):
    series = meta.get("spc")
    if not series:
        return None
    history = series["history"]
    return dict(axis=series["axis"], signal=series["signal"],
                codes=[history[k] for k in ("x_code", "y_code", "fmods", "fprocs")],
                traces=[[t[k] for k in ("index", "grid", "z", "z_unit", "w", "w_unit", "subflags")]
                        for t in series["selected"]])


def selection(raw, choice):
    if choice is None:
        if _header(raw)[-1] == 1:
            return None
        raise ValueError("请先预览 SPC 序列并选择子谱。")
    if not isinstance(choice, dict) or choice.get("sha256") != sha256(raw).hexdigest():
        raise ValueError("SPC 预览后文件已变化，请重新选择子谱。")
    return {"spc_indices": choice.get("indices")}


def _grid(x):
    if not np.isfinite(x).all() or not (np.all(x[1:] > x[:-1]) or np.all(x[1:] < x[:-1])):
        raise ValueError("SPC 横轴须为有限、无重复且严格单调的数列。")
    return sha256((x if x[0] < x[-1] else x[::-1]).astype("<f8", copy=False).tobytes()).hexdigest()


class Reader:
    """Index the original bytes once. Read only one Y array at a time."""
    def __init__(self, raw):
        flags, technique, exponent, n, first, last, self.count = _header(raw)
        self.raw = raw
        x_label, _, z_label = _labels(raw)
        self.axis = x_label or _UNITS.get(raw[28], "X")
        self.signal = signal(raw)
        self.warnings = []
        log, mods, proc, level, injection, factor = unpack_from("<IIBBHf", raw, 248)
        dz, planes, dw, wtype = unpack_from("<fIfB", raw, 312)
        if planes and (self.count % planes or not math.isfinite(dw)):
            raise ValueError("SPC 的 W 平面数或平面间距无效。")
        self.history = dict(version="0x4B", flags=flags, technique=technique,
                            x_code=raw[28], y_code=raw[29], z_code=raw[30], w_code=wtype,
                            fmods=mods, fprocs=proc, flevel=level, fsampin=injection,
                            ffactor=factor if math.isfinite(factor) else None,
                            fwplanes=planes, fwinc=dw if planes else None,
                            fzinc=dz if math.isfinite(dz) else None)
        if mods or proc:
            self.warnings.append("文件带有处理标记，请核对方法记录，避免重复预处理。")
        if not self.signal:
            self.warnings.append("未声明可识别的信号单位，请核对仪器记录。")
        if raw[29] in (128, 129):
            self.warnings.append("请核对透过率或反射率使用比例还是百分数，导入保留原值。")
        if flags & 32:
            self.warnings.append("文件包含自定义轴标签，请核对单位。")
        if log:
            if not 512 <= log <= len(raw) - 64:
                raise ValueError("SPC 日志位置超出原件。")
            size, _, text, binary, disk = unpack_from("<5I", raw, log)
            if not (64 + binary + disk <= text <= size <= len(raw) - log):
                raise ValueError("SPC 日志范围无效。")
            # Never store or execute free text, method paths or instrument commands.
            self.history.update(log_bytes=size, log_sha256=sha256(memoryview(raw)[log:log+size]).hexdigest())

        own = bool(flags & 64)
        directory = n if own else 0
        cursor = 512
        end = log or len(raw)
        if directory and not 512 <= directory <= end - 12 * self.count:
            raise ValueError("SPC 独立子谱目录位置无效。")
        self.shared = None
        if not own:
            self._points(n)
            if flags & 128:
                cursor += 4 * n
                if cursor > end:
                    raise ValueError("SPC 共享横轴不完整。")
                self.shared = np.frombuffer(raw, "<f4", n, 512).astype(float)
            else:
                if not all(map(math.isfinite, (first, last, last - first))):
                    raise ValueError("SPC 等距横轴端点无效。")
                self.shared = np.linspace(min(first, last), max(first, last), n)
                if first > last:
                    self.shared = self.shared[::-1]
            shared_grid = _grid(self.shared)
        self.blocks = {}
        ranges = [(directory, directory + 12 * self.count)] if directory else []
        for i in range(self.count):
            if directory:
                cursor, size, _ = unpack_from("<IIf", raw, directory + 12 * i)
            if not 512 <= cursor <= end - 32:
                raise ValueError("SPC 子谱头不完整。")
            subflags, exp, idx, time, nxt, _, points, scans, w = unpack_from("<BbHfffIIf", raw, cursor)
            if idx >= self.count or idx in self.blocks:
                raise ValueError("SPC 子谱编号重复或越界。")
            points = points if own else n
            self._points(points)
            exp = exp if flags & 4 else exponent
            dtype = "<f4" if exp == -128 else "<i2" if flags & 1 else "<i4"
            xoff = cursor + 32
            yoff = xoff + (4 * points if own else 0)
            stop = yoff + np.dtype(dtype).itemsize * points
            if stop > end or (directory and stop - cursor != size):
                raise ValueError("SPC 子谱长度与文件或目录记录不符。")
            ranges.append((cursor, stop))
            self.blocks[idx] = (points, xoff, yoff, dtype, exp, time, nxt, scans, w, subflags)
            cursor = stop
        ranges.sort()
        if any(b[0] < a[1] for a, b in zip(ranges, ranges[1:])):
            raise ValueError("SPC 文件中的子谱或目录区间重叠。")

        self.traces = []
        width = self.count // (planes or 1)
        explicit = flags & 24 and flags & 4
        for i in range(self.count):
            points, _, _, dtype, exp, time, _, scans, _, subflags = self.blocks[i]
            base = i - i % width
            start, nxt = self.blocks[base][5:7]
            step = dz or nxt - start
            z = w_value = None
            if explicit:
                z = time
            elif width > 1 and step:
                z = start + step * (i % width)
            elif raw[30] or z_label:
                z = start if i == base else None
            if planes:
                w_value = self.blocks[0][8] + (i // width) * dw if dw else self.blocks[base][8]
            if any(coord is not None and not math.isfinite(coord) for coord in (z, w_value)):
                raise ValueError("SPC 序列坐标无效。")
            x, y = self.xy(i)
            if not np.isfinite(y).all():
                raise ValueError(f"SPC 子谱 {i+1} 包含无效强度。")
            self.traces.append(dict(index=i, points=points, first=float(x[0]), last=float(x[-1]),
                                    grid=_grid(x) if own else shared_grid, scans=scans,
                                    z=z, z_unit=z_label or _UNITS.get(raw[30], ""),
                                    w=w_value, w_unit=_UNITS.get(wtype, "") if planes else "",
                                    plane=i // width if planes else None, subflags=subflags,
                                    exponent=exp, encoding={"<f4": "float32", "<i2": "16 位定点",
                                                            "<i4": "32 位定点"}[dtype]))
        if width > 1 and any(t["z"] is None for t in self.traces):
            self.warnings.append("序列间距未声明，缺失的 Z 坐标留空，编号不代表时间。")
        if len({t["grid"] for t in self.traces}) > 1:
            self.warnings.append("子谱的采样坐标不同，请按网格分别选取，不自动插值。")

    @staticmethod
    def _points(n):
        if not 3 <= n <= 150000:
            raise ValueError("SPC 每条谱须有 3–150,000 点。")

    def xy(self, index):
        n, xoff, yoff, dtype, exp = self.blocks[index][:5]
        x = self.shared if self.shared is not None else np.frombuffer(self.raw, "<f4", n, xoff).astype(float)
        y = np.frombuffer(self.raw, dtype, n, yoff).astype(float)
        if exp != -128:
            y *= math.ldexp(1.0, exp - 8 * np.dtype(dtype).itemsize)
        return x, y

    def preview(self):
        return dict(axis=self.axis, signal=self.signal, count=self.count, history=self.history,
                    sha256=sha256(self.raw).hexdigest(), warnings=self.warnings, traces=self.traces)

    def name(self, index):
        t = self.traces[index]
        label = f"SPC[{t['encoding']}]"
        if self.count > 1:
            label += f" #{index+1}"
            for k in ("z", "w"):
                if t[k] is not None:
                    label += f" {k.upper()}={t[k]:.8g}{t[k+'_unit']}"
        return label

    def series(self, mapping):
        if mapping is None and self.count == 1:
            indices = [0]
        elif isinstance(mapping, dict) and set(mapping) == {"spc_indices"}:
            indices = mapping["spc_indices"]
        else:
            raise ValueError("请先选择 SPC 子谱。")
        if (not isinstance(indices, list) or not 1 <= len(indices) <= 32
                or any(type(i) is not int or not 0 <= i < self.count for i in indices)
                or len(set(indices)) != len(indices)):
            raise ValueError("请选择 1–32 条不同的有效 SPC 子谱。")
        selected = [self.traces[i] for i in indices]
        if len({t["grid"] for t in selected}) != 1:
            raise ValueError("只能将相同横轴的 SPC 子谱作为一组通道，请按网格分别导入。")
        channels = []
        for i in indices:
            x, y = self.xy(i)
            if x[0] > x[-1]:
                x, y = x[::-1], y[::-1]
            channels.append((self.name(i), y.tolist()))
        return (self.axis, x.tolist(), channels), selected


def read(asset, curve=None):
    check_kind(asset["content"], asset["kind"])
    reader = Reader(asset["content"])
    mapping = asset.get("mapping")
    if reader.count > 1 and mapping is None and asset.get("metadata"):
        # Only pre-selection archives used the physically first subfile.
        import json
        meta = json.loads(asset["metadata"])
        if "spc" not in meta and len(meta.get("channels", [])) == 1:
            mapping = {"spc_indices": [next(iter(reader.blocks))]}
    return reader.series(mapping)[0]
