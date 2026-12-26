"""Validated native grids and version identities for the desktop spectroscopy workspace."""
from bisect import bisect_left, bisect_right
from dataclasses import dataclass, replace
from hashlib import sha256
import json
import math
import re

from . import analysis, gem_windows, large_spectrum, preprocessing
from .store import input_record, pack

ALGORITHM = "spectrum-workspace-1"
UNITS = dict(gem_windows.UNITS, xrd="°")
METHODS = ("preprocess", "peaks", "fit")


def digest(value):
    """Structured identity independent of client object key ordering."""
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                             separators=(",", ":")).encode("utf-8")).hexdigest()


def output_digest(data):
    # Matches the store, including insertion order and separators for pre-5.2 archives.
    return sha256(pack(data).encode("utf-8")).hexdigest()


def window(xs, limits, minimum=1, *, domain=None):
    if (not isinstance(limits, list) or len(limits) != 2 or
            any(type(v) not in (int, float) or not math.isfinite(v) for v in limits)):
        raise ValueError("选区需要完整的有限数值上下限。")
    lo, hi = limits
    start, end = domain or (xs[0], xs[-1])
    if not start <= lo < hi <= end or not math.isfinite(hi - lo):
        raise ValueError("选区必须递增且在当前来源的有效范围内，不能外推。")
    left, right = bisect_left(xs, lo), bisect_right(xs, hi)
    if right - left < minimum:
        raise ValueError(f"选区只有 {right-left} 个采样点，至少需要 {minimum} 个。")
    return left, right


def processed_unit(source, params):
    unit, x_unit = source["y_unit"], source["x_unit"]
    norm = params.get("normalize")
    if norm in ("max", "l2"):
        unit = "1"
    elif norm == "area":
        unit = f"1/({x_unit})"
    if unit and params.get("derivative"):
        unit += f"/({x_unit})^{params['derivative']}"
    return unit


def _signal_unit(asset, channel, label, metadata):
    """Use explicit evidence only; do not infer intensity units from amplitudes."""
    declared = (metadata.get("conditions") or {}).get("intensity_unit") or ""
    signal = analysis.instrument_signal(asset, channel) or ""
    suffix = re.search(r"(?:\(([^()]+)\)|\[([^\[\]]+)\]|（([^（）]+)）)\s*$", label)
    suffix = next((p.strip() for p in suffix.groups() if p), "") if suffix else ""
    identifiable = r"(?i)counts?|cps|a\.?\s*u\.?|%[TR]?|abs(?:orbance)?|吸光度|计数|百分比|m?v"
    explicit = next((v for v in (suffix, label.strip()) if re.fullmatch(identifiable, v)), "")
    evidence = [s for s in (signal, declared, explicit) if s]
    aliases = {"counts": "count", "计数": "count", "absorbance": "abs", "吸光度": "abs",
               "%t": "%", "%r": "%", "百分比": "%"}
    known = set()
    for item in evidence:
        if re.fullmatch(identifiable, item):
            value = item.casefold().replace(".", "").replace(" ", "")
            known.add(aliases.get(value, value))
    if len(known) > 1:
        raise ValueError("通道表头、仪器声明或测量条件的信号单位冲突，请核对原件。")
    generic = {"", "intensity", "unknown", "arbitrary", "强度", "transmittance", "reflectance", "透过率", "反射率"}
    unit = next((value for value in (declared, explicit, signal) if value.strip().casefold() not in generic), "")
    return unit, signal


@dataclass
class Scan:
    asset: dict
    proof: dict
    source: dict
    channels: list
    x: list
    y: list
    warnings: list
    curve: object = None
    parent: dict | None = None

    def check(self, source):
        if not isinstance(source, dict) or digest(source) != digest(self.source):
            raise ValueError("原件、通道、单位、父版本或算法已变化，请重新读取当前光谱。")

    def with_parent(self, parent):
        params, data = parent["params"], parent["data"]
        if (parent["operation"] != "preprocess" or params.get("channel") != self.source["channel"]
                or parent["asset"] != self.asset["id"] or parent["project"] != self.asset["project"]):
            raise ValueError("预处理父版本与样品、原件或通道不一致。")
        trace = params["provenance"]
        saved = params.get("workspace")
        if saved:
            prior = saved["source"]
            if any(prior.get(k) != self.source[k] for k in (
                    "project", "asset", "sha256", "kind", "channel", "axis", "x_unit", "raw_unit",
                    "direction", "metadata_sha256")):
                raise ValueError("预处理版本的原件、通道或单位与当前记录不符。")
            unit = saved["output_unit"]
        else:
            unit = processed_unit(self.source, params)
        rows = data.get("rows") or []
        xs, ys = [v["x"] for v in rows], [v["processed"] for v in rows]
        if (not 3 <= len(xs) <= analysis.MAX_POINTS or
                any(type(v) not in (int, float) or not math.isfinite(v) for col in (xs, ys) for v in col)
                or not self.x[0] <= xs[0] < xs[-1] <= self.x[-1] or
                any(a >= b for a, b in zip(xs, xs[1:]))):
            raise ValueError("预处理版本缺少可核实的完整坐标或信号。")
        identity = dict(self.source, parent=parent["id"], parent_sha256=trace["output_sha256"],
                        parent_version=trace["version"], parent_params_sha256=digest(params),
                        derivative=params.get("derivative", 0), y_unit=unit)
        return replace(self, source=identity, x=xs, y=ys, parent=parent, curve=None,
                       warnings=list(dict.fromkeys([*self.warnings, *data.get("warnings", [])])))

    def annotate_peaks(self, data):
        """Map each detected X back to the actual source line, also for descending grids."""
        curve = self.curve
        if not curve or not curve.auxiliary:
            return
        column = curve.ys[self.source["channel"]] + 1
        error = curve.error_columns.get(str(column))
        for row in data["rows"]:
            i = bisect_left(self.x, row["x"])
            if i == len(self.x) or self.x[i] != row["x"]:
                raise ValueError("峰位与实测采样点不一致。")
            if self.source["direction"] == "descending":
                i = len(self.x) - 1 - i
            if error:
                row["raw_y_error"] = curve.auxiliary[error][i]
            for col in curve.note_columns:
                row[f"备注列{col}"] = curve.auxiliary[col][i]


def _read_channels(asset, metadata, curve):
    """Series readers align traces for analysis. Keep each selected trace's original direction."""
    suffix = asset["suffix"]
    if analysis.opus.is_opus(suffix):
        block, arrays = analysis.opus.inspect_selection(asset)
        selected = (block.get("series") or {}).get("selected")
        archived = metadata.get("opus", {}).get("series", {}).get("selected")
    elif suffix == ".spc" and metadata.get("spc"):
        analysis.spc.check_kind(asset["content"], asset["kind"])
        arrays, selected = analysis.spc.Reader(asset["content"]).series(asset.get("mapping"))
        archived = metadata["spc"].get("selected")
    else:
        return analysis.instruments.reader(suffix)(asset, curve), None
    if selected or archived:
        def signature(items):
            return [[t.get(k) for k in ("index", "run", "points", "first", "last")] for t in items or []]
        if signature(selected) != signature(archived):
            raise ValueError("序列帧编号、采集方向或采样位置与原始文件不符。")
    return arrays, selected


def read_scan(db, asset, channel):
    kind = asset["kind"]
    if kind not in UNITS:
        raise ValueError("请选择拉曼、红外、UV–Vis–NIR 或粉末 XRD 实测数据。")
    if type(channel) is not int or not 0 <= channel < analysis.MAX_CHANNELS:
        raise ValueError("请选择有效的光谱通道序号。")
    proof = input_record(asset)
    if (proof.get("derivation") or {}).get("method") == "beam_correction":
        from .beam_records import verify_asset
        verify_asset(db, asset, channel=channel)
    metadata = json.loads(asset["metadata"])
    axis = analysis.AXIS[kind]
    if metadata.get("axis") != axis:
        raise ValueError("原件的轴标记与测量技术不一致，请核对样品记录。")
    gem_windows.check_axis(asset)
    curve = None
    if metadata.get("large"):
        spectrum = large_spectrum.archived(asset)
        curve = spectrum.curve
        xs, ys, name = spectrum.select(channel)
        xs, ys = xs.tolist(), ys.tolist()
        names = [str(label) for label, _ in curve.values()[2]]
        descending = bool(curve.xs[0] > curve.xs[-1])
    else:
        if asset["suffix"] in analysis.TEXT:
            curve = analysis.parse_curve(asset["content"], asset.get("mapping"))
        (label, xs, channels), selected = _read_channels(asset, metadata, curve)
        descending = xs[0] > xs[-1]
        _, xs, channels = analysis.normalize_series(kind, label, xs, channels)
        if channel >= len(channels):
            raise ValueError("所选通道超出原谱范围。")
        names = [str(key) for key, _ in channels]
        if selected:
            trace = selected[channel]
            descending = trace["first"] > trace["last"]
        name, ys = channels[channel]
    direction = "descending" if descending else "ascending"
    quality = metadata.get("quality") or {}
    if (metadata.get("channels") != names or metadata.get("points") != len(xs)
            or (quality.get("direction") and quality["direction"] != direction)
            or (metadata.get("range") and metadata["range"] != [xs[0], xs[-1]])):
        raise ValueError("原件的通道、方向、点数或范围与归档信息不一致，请复核导入设置。")
    if curve:
        analysis.validate_axis(kind, curve.header[curve.x], curve.x + 1)
        if quality and analysis.effective_mapping({"quality": curve.metadata()}) != analysis.effective_mapping(metadata):
            raise ValueError("光谱表头或列映射与归档信息不符。")
    axis_label = (metadata.get("source_axis") or "").strip().casefold()
    if re.search(r"(?<![a-z])(?:seconds?|minutes?|ms|secs?|s|temperature|time|intensity|counts?|cps)(?![a-z])|时间|温度|强度|计数", axis_label):
        raise ValueError("横轴是时间、温度或信号，请重新映射到光谱物理坐标。")
    axis_marks = {"uvvis": r"\bnm\b|纳米|nanomet", "xrd": r"°|\bdeg|2\s*[- ]?\s*(?:theta|θ)"}
    explicit_axis = bool(re.search(axis_marks.get(kind, r"cm\s*(?:\^?\s*[-−]\s*1|⁻¹)|1\s*/\s*cm"), axis_label))
    unit, signal = _signal_unit(asset, channel, str(name), metadata)
    source = dict(project=asset["project"], asset=asset["id"], name=asset["name"], sha256=asset["sha256"],
                  metadata_sha256=digest(metadata), kind=kind, channel=channel, channel_name=str(name),
                  axis=axis, x_unit=UNITS[kind], x_basis="header" if explicit_axis else "import",
                  y_unit=unit, raw_unit=unit, signal=signal, direction=direction,
                  parent=None, parent_version=None, parent_sha256=None, parent_params_sha256=None,
                  derivative=0, algorithm=ALGORITHM, engine=analysis.legacy._MANUAL_VERSION)
    warnings = preprocessing._instrument_warnings(metadata)
    if quality.get("corrections"):
        warnings.append(f"导入时已处理缺值 {len(quality['corrections'])} 处（全文件）。")
    if not unit:
        warnings.append("信号单位未注明，保留原始数值；跨样品比较前请先核实。")
    if not explicit_axis:
        warnings.append("原件未标明横轴单位，本次沿用导入时选择的测量类型，请核对。")
    return Scan(asset, proof, source, names, xs, ys, warnings, curve)


def verify(record, asset, proof):
    params, data = record["params"], record["data"]
    trace = params.get("provenance") or {}
    if (record["project"] != asset["project"] or record["asset"] != asset["id"]
            or record["operation"] not in METHODS or trace.get("method") != record["operation"]
            or type(trace.get("version")) is not int or trace["version"] < 1
            or trace.get("inputs") != [proof] or data.get("axis") != analysis.AXIS[asset["kind"]]
            or output_digest(data) != trace.get("output_sha256")):
        raise ValueError("结果、样品或原件校验失败，请核对归档记录和备份。")
    if "workspace" in params or "workspace" in data or trace.get("revision") == ALGORITHM:
        scope = params.get("workspace")
        if (not isinstance(scope, dict) or scope != data.get("workspace")
                or digest({k: v for k, v in params.items() if k not in ("workspace", "provenance")})
                != scope.get("params_sha256") or scope["source"]["parent"] != trace.get("parent")
                or scope["source"]["parent_version"] != trace.get("parent_version")
                or scope["source"]["parent_sha256"] != trace.get("parent_sha256")
                or trace.get("revision") != scope["source"]["algorithm"]):
            raise ValueError("已存参数、选区或父版本校验失败，请核对归档记录。")
    return record


def frozen(db, scan, key):
    """Check all preprocessing ancestors without replaying any numerical method."""
    seen = set()
    current = key
    first = None
    expected = None
    while current:
        if not isinstance(current, str) or current in seen:
            raise ValueError("预处理来源重复或版本链无效。")
        seen.add(current)
        record = verify(db.result(scan.asset["project"], current), scan.asset, scan.proof)
        if record["operation"] != "preprocess":
            raise ValueError("仅可选择当前原件的预处理父版本。")
        if first is None:
            first = record
        params = record["params"]
        trace = params["provenance"]
        if (params.get("channel") != scan.source["channel"] or
                expected and (expected["parent_sha256"] != trace["output_sha256"]
                              or expected["parent_version"] != trace["version"]
                              or expected["parent_params_sha256"] != digest(params))):
            raise ValueError("已存来源的通道、版本或处理参数已变化。")
        # Pre-5.2 preprocess parent links describe revision history, not another input.
        expected = (params.get("workspace") or {}).get("source")
        current = expected.get("parent") if expected else None
    if first is None:
        raise ValueError("缺少预处理父版本。")
    return scan.with_parent(first)
