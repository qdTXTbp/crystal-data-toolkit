"""Delimited, single-scan instrument exports. Never hunt for an arbitrary numeric run."""
import csv
import io
import math
import re
import unicodedata

from .curve_import import CurveError

_MARK = re.compile(r'^[ \t]*"?XYDATA"?[ \t,;]*$', re.I)
_KEYS = {"TITLE", "DATATYPE", "ORIGIN", "XUNITS", "YUNITS", "NPOINTS", "FIRSTX", "LASTX",
         "DELTAX", "XFACTOR", "YFACTOR", "SPECTROMETER/DATASYSTEM"}
# Deliberately exclude free text, sample identifiers, timestamps, paths, serials and operators.
_SETTINGS = set("""
RESOLUTION BANDWIDTH SPECTRALBANDWIDTH SPECTRALRESOLUTION SLITWIDTH SCANSPEED
SCANNINGSPEED SCANMODE SCANS SCANCOUNT NUMBEROFSCANS NUMBEROFACCUMULATIONS ACCUMULATION
ACCUMULATIONS INTEGRATIONTIME ACCUMULATIONTIME EXPOSURETIME RESPONSETIME RESPONSE
DATAPITCH DATAINTERVAL INTERVAL SAMPLINGINTERVAL WAVENUMBERINTERVAL
LASERWAVELENGTH EXCITATIONWAVELENGTH LASERPOWER POWER OBJECTIVE DETECTOR
APODIZATION ZEROFILLING PHASECORRECTION BEAMSPLITTER LIGHTSOURCE ACCESSORY
TEMPERATURE PATHTHICKNESS PATHLENGTH CELLLENGTH POLARIZATION GRATING MODE
MEASUREMENTMODE MEASUREMENTTYPE INSTRUMENTMODEL SPECTROMETER MODEL MODELNAME PHOTOMETRICMODE
分辨率 扫描速度 扫描次数 光程 积分时间 激发波长 温度 带宽 波长间隔 狭缝宽度
分解能 積算回数 測定モード データ間隔 走査速度 バンド幅 レスポンス 検出器 光源 測光モード 機種名
""".split())
_SEP = {",": "comma", "\t": "tab", ";": "semicolon"}


def _key(text):
    return re.sub(r"[\s_-]+", "", unicodedata.normalize("NFKC", text)).upper().rstrip(":")


def candidate(content):
    # Scout only the prefix. No full text decode or copy on ordinary CSV imports.
    prefix = content[:131072].replace(b"\x00", b"").upper()
    return b"XYDATA" in prefix and any(k in prefix for k in (b"XUNITS", b"YUNITS", b"NPOINTS", b"DATA TYPE", b"X UNITS"))


def _fail(n, message, code="instrument", column=1):
    raise CurveError(code, n, column, message)


def _cells(line, sep, n):
    if len(line) > 32768:
        _fail(n, "仪器文本单行过长，请分通道导出。")
    try:
        row = next(csv.reader([line], delimiter=sep, strict=True, skipinitialspace=True))
    except csv.Error:
        _fail(n, "仪器文本引号不完整，请检查分隔符。", "quoting")
    if len(row) > 128:
        _fail(n, "仪器文本列数超过 128，请分通道导出。", "width")
    return [v.strip() for v in row]


def _number(text, line):
    try:
        num = float(text)
    except ValueError:
        _fail(line, "仪器声明或横坐标应为数值，请检查小数点与分隔符。", "numeric")
    if not math.isfinite(num):
        _fail(line, "仪器声明或横坐标须为有限值。", "finite")
    return num


def _unit(text):
    return "" if text.casefold() in ("", "?", "unknown", "n/a") else text


def identify(text):
    """Require a marker and instrument keys before it. Ordinary named columns stay ordinary."""
    seen = {}
    for n, raw in enumerate(io.StringIO(text[:131072], newline=None), 1):
        if n > 512:
            break
        line = raw.rstrip("\r\n")
        if _MARK.fullmatch(line):
            for sep, keys in seen.items():
                if keys.intersection({"XUNITS", "YUNITS"}) and len(keys) >= 2:
                    return n, sep
            return None
        match = re.match(r'^\s*"?([^,;\t"]{1,64})"? *([,;\t])', line)
        if match and (key := _key(match[1])) in _KEYS:
            seen.setdefault(match[2], set()).add(key)
    return None


def rows(text, layout, info):
    """Yield a synthetic column header at the marker and physical data line numbers."""
    marker, sep = layout
    tags, units, fields, warnings = {}, {}, [], []
    extended = blank = False
    count = width = 0
    numbers = {}
    info.update(format="XYDATA", separator=_SEP[sep], fields=fields, warnings=warnings,
                marker_line=marker, origin="", data_type="", axis="", signals=[])

    def remember(label, value, n, section):
        if not value:
            return
        if len(fields) >= 128 or len(label) > 96 or len(value) > 256 or any(
                ord(c) < 32 for c in label+value):
            _fail(n, "仪器条件字段过长、过多或含控制符。")
        fields.append(dict(label=label, value=value, line=n, section=section))

    def declare(i, value, n):
        if not 1 <= i <= 127 or len(value) > 80:
            _fail(n, "信号编号或单位长度超限。")
        if i in units and units[i] != value:
            _fail(n, f"第 {i} 个信号的单位声明冲突。", "unit")
        units[i] = value

    for n, line in enumerate(io.StringIO(text, newline=None), 1):
        line = line.rstrip("\r\n")
        if not line.strip():
            blank = bool(count)
            continue
        if n == marker:
            for key in ("XFACTOR", "YFACTOR", "FIRSTX", "LASTX", "NPOINTS", "DELTAX"):
                if key in tags:
                    value, lineno = tags[key]
                    numbers[key] = val = _number(value, lineno)
                    if key.endswith("FACTOR") and val != 1:
                        _fail(lineno, "带比例因子的编码请按 JCAMP-DX 导入，或先导出物理数值。")
                    if key == "NPOINTS" and (val < 2 or not val.is_integer()):
                        _fail(lineno, "声明的采样点数无效。")
                    if key == "DELTAX" and not val:
                        _fail(lineno, "步长不能为零。")
            for key, name in (("ORIGIN", "origin"), ("DATATYPE", "data_type"), ("XUNITS", "axis")):
                info[name] = tags.get(key, ("",))[0]
            info["axis"] = _unit(info["axis"])
            if info["axis"] and re.fullmatch(r"[+\-.\dEe]+", info["axis"]):
                _fail(tags["XUNITS"][1], "横轴单位不能是坐标数值。", "unit")
            if any(k in _key(info["data_type"]) for k in ("EEM", "EXCITATIONEMISSION", "3DSPECTRUM")):
                _fail(marker, "激发发射矩阵需要按固定激发波长分谱导出。")
            continue
        if n > marker and _MARK.fullmatch(line):
            _fail(n, "原件包含多个 XYDATA 数据段，请按谱分开导出。")
        if line.lstrip().startswith("#"):
            if n > marker and re.match(r"^#{3,}", line.lstrip()):
                extended = True
            elif n > marker and line.lstrip().startswith("##"):
                _fail(n, "检测到另一组数据标签，请分开导出。")
            continue
        row = _cells(line, sep, n)
        label = row[0]
        key = _key(label)
        if n < marker:
            if not label:
                continue
            if key == "XYDATA":
                _fail(n, "不支持二维或带附加坐标的 XYDATA。")
            if re.match(r"^[+\-.\d]", label) or not re.search(r"[^\W\d_]", label):
                _fail(n, "XYDATA 之前出现数值行，不能自动跳过原始读数。")
            if len(row) < 2:
                continue
            values = row[1:]
            while len(values) > 1 and not values[-1]:
                values.pop()
            value = sep.join(values)
            if key == "YUNITS":
                for i, unit in enumerate(values, 1):
                    if unit:
                        declare(i, _unit(unit), n)
            elif m := re.fullmatch(r"Y(?:(\d{1,3})UNITS|UNITS(\d{1,3}))", key):
                declare(int(m[1] or m[2]), _unit(value), n)
            elif key in _KEYS - {"TITLE", "SPECTROMETER/DATASYSTEM"} and value:
                if key in tags and value != tags[key][0]:
                    _fail(n, f"{label} 重复且内容不一致。")
                if len(values) > 1 and key not in ("DATATYPE", "ORIGIN"):
                    _fail(n, f"{label} 应只声明一个值。")
                if len(value) > 160 or any(ord(c) < 32 for c in value):
                    _fail(n, f"{label} 标签过长或含控制符。")
                tags[key] = value, n
            if key in _SETTINGS:
                remember(label, " ".join(values), n, "header")
            continue
        if key in ("XYDATA", "TITLE", "DATATYPE", "NPOINTS", "FIRSTX", "LASTX", "XUNITS", "YUNITS"):
            _fail(n, "数据段后出现额外的谱头，请分谱导出。")
        if blank and re.fullmatch(r"\[[^\[\]]{1,100}\]", label):
            extended = True
        if extended or (blank and (key in _SETTINGS or key in {"OPERATOR", "USERNAME", "SAMPLENAME", "FILENAME", "SERIALNUMBER"})):
            extended = True
            if not any(row):
                continue
            if not label or re.match(r"^[+\-.\d]", label):
                _fail(n, "附加信息中出现疑似数据行，请检查是否含第二段扫描。")
            if key in _SETTINGS:
                remember(label, " ".join(row[1:]).strip(), n, "extended")
            continue
        blank = False
        x = _number(label, n)
        if not count:
            width = len(row)
            if width < 2 or max(units, default=0) >= width:
                _fail(n, "数据列数与声明的信号数不符，请检查分隔符或按通道导出。", "width")
            signals = [units.get(i, "") for i in range(1, width)]
            info.update(signals=signals, first=x, start_line=n)
            if not info["axis"]:
                warnings.append("原件没有声明横轴单位，请核对测量技术与原始单位。")
            if not all(signals):
                warnings.append("部分信号单位缺失，未用相邻通道的单位填补。")
            yield marker, [info["axis"] or "X", *[s or f"通道 {i}" for i, s in enumerate(signals, 1)]]
        if len(row) != width:
            _fail(n, f"数据区应有 {width} 列，实际 {len(row)} 列。", "width", min(width,len(row))+1)
        if "DELTAX" in numbers and count:
            d = numbers["DELTAX"]
            if not math.isclose(x-info["last"], d, rel_tol=1e-3, abs_tol=1e-8):
                _fail(n, "横轴间隔与 DELTAX 不符，请检查缺行、扫描方向或坐标舍入。")
        count += 1
        info.update(last=x, end_line=n, points=count)
        yield n, row
    if not count:
        _fail(marker, "XYDATA 后没有可读取的数据。")
    if "NPOINTS" in numbers and numbers["NPOINTS"] != count:
        _fail(tags["NPOINTS"][1], f"NPOINTS 与实际 {count} 行不符，未截断或补齐。")
    for key, actual in (("FIRSTX", info["first"]), ("LASTX", info["last"])):
        if key in numbers and not math.isclose(actual, numbers[key], rel_tol=1e-6, abs_tol=1e-8):
            _fail(tags[key][1], f"{key} 与实际横轴端点不符。")
