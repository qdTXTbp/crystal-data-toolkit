"""OPUS series version 0. Keep measured frame order separate from run numbers."""
from hashlib import sha256
import math
from struct import pack, unpack_from

import numpy as np


def _layout(raw, start, size):
    if size < 24:
        raise ValueError("OPUS 序列头不完整。")
    version, declared, offset, data, info, ranges = unpack_from("<6i", raw, start)
    if (version != 0 or not 1 <= declared <= 2147483647 or not 0 <= ranges <= 4096
            or not 24 + 8 * ranges <= offset < size or data < 12 or data % 4 or info < 152):
        raise ValueError("OPUS 序列版本、偏移或帧长度无效。")
    count, spare = divmod(size - offset, data + info)
    # Some assembled files end with one zero word beyond the last complete frame.
    if spare == 4 and raw[start + size - 4:start + size] == bytes(4):
        spare = 0
    if spare or not 1 <= count <= min(declared, 4096):
        raise ValueError("OPUS 序列帧不完整或实际存谱数超出 1–4096。")
    table = []
    runs = []
    for i in range(ranges):
        a, b = unpack_from("<ii", raw, start + 24 + 8*i)
        if a < 0 or b < a or (table and a <= table[-1][1]) or b - a + 1 > count - len(runs):
            raise ValueError("OPUS 存谱区间重复、逆序或超过实际帧数。")
        table.append([a, b])
        runs.extend(range(a, b + 1))
    if (ranges and len(runs) != count) or (count != declared and not ranges):
        raise ValueError("OPUS 声明帧数、存谱区间与实际长度无法对应。")
    if count != declared and table[-1][1] - table[0][0] + 1 > declared:
        raise ValueError("OPUS 存谱区间超过声明的采集范围。")
    return declared, start + offset, data, info, table, runs or [None] * count


class Series:
    """Index a single matched series block. No inferred or interpolated frames."""
    def __init__(self, raw, block, size, kind):
        self.raw = raw
        self.block = block
        self.declared, self.start, self.data, info, self.table, runs = _layout(raw, block["offset"], size)
        self.stride = self.data + info
        p = block["parameters"]
        self.dtype = "<f4" if p["DPF"] == 1 else "<i4"
        self.traces = []
        self.warnings = []
        if len(runs) != self.declared or len(self.table) > 1:
            self.warnings.append("仅展示实际存储的帧。请按原始测次和起止时间核对采集间隔。")
        if not self.table:
            self.warnings.append("没有存谱区间表，原始测次留空。")
        if block["unit"] in ("TRANSMITTANCE", "REFLECTANCE"):
            self.warnings.append("请核实透过率或反射率使用百分数还是比例。")
        for i, run in enumerate(runs):
            pos = self.start + self.stride*i + self.data
            sample, reference, nsn, n = unpack_from("<4i", raw, pos)
            first, last, minimum, maximum, scale = unpack_from("<5d", raw, pos+72)
            srt, ert = unpack_from("<2d", raw, pos+136)
            if (not 3 <= n <= min(150000, self.data // 4)
                    or not all(map(math.isfinite, (first, last, scale, srt, ert)))
                    or min(first, last) < 0 or (kind == "uvvis" and min(first, last) <= 0)
                    or first == last or scale <= 0 or ert < srt):
                raise ValueError(f"OPUS 第 {i+1} 帧点数、横轴、强度比例或时间无效。")
            # The coordinate vector is defined by these endpoints and NPT, irrespective of direction.
            grid = sha256(pack("<Idd", n, min(first, last), max(first, last))).hexdigest()
            trace = dict(index=i, run=run, points=n, first=first, last=last, grid=grid,
                         scans=reference if (block["tag"] >> 2 & 3) == 2 else sample,
                         nss=sample, nsr=reference, nsn=nsn, srt=srt, ert=ert, csf=scale,
                         z=ert, z_unit="s", w=None, w_unit="",
                         encoding="float32" if self.dtype == "<f4" else "int32")
            self.traces.append(trace)
            y = self._values(trace)
            if not np.isfinite(y).all():
                raise ValueError(f"OPUS 第 {i+1} 帧强度含非有限数值。")
            if scale != 1 and not (math.isclose(float(y.min()), minimum, rel_tol=1e-5, abs_tol=1e-9)
                                   and math.isclose(float(y.max()), maximum, rel_tol=1e-5, abs_tol=1e-9)):
                raise ValueError(f"OPUS 第 {i+1} 帧的比例与记录的极值不符，请从原软件导出。")
        if any(t["csf"] != 1 for t in self.traces):
            self.warnings.append("本序列按帧 CSF 换算且与记录的强度极值相符。定量前请对照原厂逐点导出。")
        if len({t["grid"] for t in self.traces}) > 1:
            self.warnings.append("各帧横轴有差异，请分网格选择。")
        if any((t["points"], t["first"], t["last"], t["csf"]) !=
               (p["NPT"], p["FXV"], p["LXV"], p["CSF"]) for t in self.traces):
            self.warnings.append("帧参数与总状态块存在差异。按逐帧点数、端点和比例解码。")
        if any(b["ert"] <= a["ert"] for a, b in zip(self.traces, self.traces[1:])):
            self.warnings.append("结束时间未严格递增，保留存储顺序，请勿假定连续等间隔采集。")

    def _values(self, trace):
        offset = self.start + trace["index"] * self.stride
        y = np.frombuffer(self.raw, self.dtype, trace["points"], offset).astype(float)
        with np.errstate(over="ignore", invalid="ignore"):
            y *= trace["csf"]
        return y

    def xy(self, index):
        t = self.traces[index]
        lo, hi = sorted((t["first"], t["last"]))
        x = np.linspace(lo, hi, t["points"])
        if t["first"] > t["last"]:
            x = x[::-1]
        return x, self._values(t)

    def preview(self):
        return dict(count=len(self.traces), declared=self.declared, store_table=self.table,
                    warnings=self.warnings, traces=self.traces, axis=self.block["axis"],
                    signal=self.block["unit"])

    def select(self, indices):
        if (not isinstance(indices, list) or not 1 <= len(indices) <= 32
                or any(type(i) is not int or not 0 <= i < len(self.traces) for i in indices)
                or len(set(indices)) != len(indices)):
            raise ValueError("请明确选择 1–32 个不重复的 OPUS 序列帧。")
        selected = [self.traces[i] for i in indices]
        if len({t["grid"] for t in selected}) != 1:
            raise ValueError("OPUS 帧横轴不同，请按网格分批导入。")
        summary = self.preview()
        del summary["traces"]
        self.block.update(series=dict(summary, selected=selected),
                          points=selected[0]["points"], start=selected[0]["first"], end=selected[0]["last"])

    def channels(self):
        result = []
        for t in self.block["series"]["selected"]:
            x, y = self.xy(t["index"])
            if x[0] > x[-1]:
                x, y = x[::-1], y[::-1]
            name = f"{self.block['label']} #{t['index'] + 1} · ERT {t['ert']:.9g} s"
            result.append((name, y.tolist()))
        return self.block["axis"], x.tolist(), result


def signature(meta):
    block = meta.get("opus", {})
    series = block.get("series")
    if not series:
        return None
    return dict(tag=block["tag"], unit=block["unit"], axis=block["axis"],
                traces=[[t[k] for k in ("index", "run", "grid", "srt", "ert")]
                        for t in series["selected"]])
