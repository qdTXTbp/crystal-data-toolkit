"""Bounded, read-only text spectra. Display indices never feed analysis or export."""
from collections import OrderedDict
import hashlib
import io
from itertools import count
import json
import math
import os
import re
import threading
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from core import curve_import
from . import analysis

LIMIT = 1_000_000
CHUNK = 1024 * 1024
_lock = threading.Lock()
# One decoded matrix per side of a split view, keyed by content and column mapping.
_recent = OrderedDict()


@dataclass(frozen=True)
class Spectrum:
    curve: curve_import.Curve
    kind: str
    digest: str

    def metadata(self, mapping):
        label, xs, channels = self.curve.values()
        extra = {}
        if info := self.curve.instrument_text:
            label = info["axis"]
            extra.update(instrument_text=info, warnings=info["warnings"])
        return dict(large=True, quality=self.curve.metadata(), mapping=mapping,
                    source_axis=label, axis=analysis.AXIS[self.kind], **extra,
                    range=[float(min(xs[0], xs[-1])), float(max(xs[0], xs[-1]))],
                    points=len(xs), channels=[name for name, _ in channels])

    def select(self, channel):
        _, xs, channels = self.curve.values()
        if type(channel) is not int or not 0 <= channel < len(channels):
            raise ValueError("请选择一个已归档的强度通道。")
        label, ys = channels[channel]
        return (xs[::-1], ys[::-1], label) if xs[0] > xs[-1] else (xs, ys, label)


def candidate(content):
    return len(content) >= 4 * analysis.MAX_POINTS - 1 and content.count(b"\n") >= analysis.MAX_POINTS


def read(content, kind, mapping=None):
    """Return None for ordinary inputs so the original parser retains its semantics."""
    if not candidate(content):
        return None
    config = mapping or {}
    if (config.get("error_columns") or config.get("note_columns")
            or config.get("missing_policy", "reject") != "reject"):
        return None
    sha = hashlib.sha256(content).hexdigest()
    key = (sha, kind, json.dumps(config, ensure_ascii=False, sort_keys=True))
    with _lock:
        if key in _recent:
            _recent.move_to_end(key)
            return _recent[key]
        parsed = _parse(content, kind, config, sha)
        if parsed is not None:
            _recent[key] = parsed
            while len(_recent)>2:
                _recent.popitem(last=False)
        return parsed


def _parse(content, kind, config, sha):
    from core.instrument_text import candidate
    if candidate(content):
        # Parse the complete envelope once. A truncated prefix would violate NPOINTS,
        # and the numeric-only fast path must not discard the instrument footer.
        curve = curve_import.parse(content, mapping=config, max_points=LIMIT,
                                   max_channels=analysis.MAX_CHANNELS)
        if len(curve.xs) <= analysis.MAX_POINTS:
            return None
        if curve.instrument_text:
            analysis.validate_instrument(curve.instrument_text, kind)
        else:
            analysis.validate_axis(kind, curve.header[curve.x], curve.x+1)
        lo, hi = sorted((curve.xs[0], curve.xs[-1]))
        if kind == "uvvis" and lo <= 0 or kind == "xrd" and not 0 <= lo < hi <= 180:
            raise ValueError("请检查仪器横轴的单位和取值范围。")
        curve.xs = np.asarray(curve.xs, dtype=np.float64)
        curve.columns = [np.asarray(c, dtype=np.float64) for c in curve.columns]
        for values in (curve.xs, *curve.columns):
            values.setflags(write=False)
        return Spectrum(curve, kind, sha)
    start = 3 if content.startswith(b"\xef\xbb\xbf") else 0
    end = content.find(b"\n", start, start+65536)
    if end < 0:
        return None
    first = content[start:end].rstrip(b"\r")
    if not first.strip() or first.lstrip().startswith((b"#", b"//")) or b'"' in first:
        return None
    delimiter = re.search(rb"[,;\t]", first)
    sep = delimiter.group().decode() if delimiter else None
    sample = next(curve_import.records(first), None)
    if not sample or not 2 <= len(sample[1]) <= 8:
        return None
    width = len(sample[1])
    xcol = config.get("x_column", 1)
    if type(xcol) is not int or not 1 <= xcol <= width:
        return None
    try:
        float(sample[1][xcol-1])
    except ValueError:
        start = end + 1
    # Use the standard parser for header, column mapping and the first rows.
    cut = start
    for _ in range(5):
        cut = content.find(b"\n", cut, cut+65536) + 1
        if not cut:
            return None
    curve = curve_import.parse(content[:cut], mapping=config, max_channels=analysis.MAX_CHANNELS)
    analysis.validate_axis(kind, curve.header[curve.x], curve.x+1)
    blocks = []
    count = 0
    while start < len(content):
        last = min(start+CHUNK, len(content))
        if last < len(content):
            last = content.rfind(b"\n", start, last)+1
            if last <= start:
                return None
        buf = content[start:last]
        if re.search(rb"[^0-9eE+.,;\t \r\n\-]", buf) or b"\r" in buf.replace(b"\r\n", b""):
            return None
        if buf.strip():
            try:
                matrix = np.loadtxt(io.BytesIO(buf), delimiter=sep, comments=None,
                                    dtype=np.float64, ndmin=2, encoding="ascii")
            except (ValueError, UnicodeError):
                return None
            if matrix.shape[1] != width or not np.isfinite(matrix).all():
                return None
            count += len(matrix)
            if count > LIMIT:
                raise ValueError("大谱图最多支持 1,000,000 个采样点。")
            blocks.append(matrix)
        start = last
    if count <= analysis.MAX_POINTS:
        return None
    matrix = np.concatenate(blocks)
    matrix.setflags(write=False)
    xs = matrix[:, curve.x]
    ascending = xs[0] < xs[-1]
    good = xs[1:] > xs[:-1] if ascending else xs[1:] < xs[:-1]
    if not np.all(good):
        raise ValueError("大谱图横轴必须严格单调且不重复，请检查采样点 " + str(int(np.argmin(good))+2) + " 附近。")
    lo, hi = min(xs[0], xs[-1]), max(xs[0], xs[-1])
    if kind == "uvvis" and lo <= 0:
        raise ValueError("光谱波长应大于零。")
    if kind == "xrd" and not 0 <= lo < hi <= 180:
        raise ValueError("粉末 XRD 的 2θ 必须在 0–180° 内。")
    curve.xs = xs
    curve.columns = [matrix[:, i] for i in curve.ys]
    return Spectrum(curve, kind, sha)


def check_text(filename, kind, content, mapping=None):
    """Read-only column preflight for both synchronous and worker transports."""
    from itertools import islice
    from workbench.import_issues import diagnose
    try:
        sample = list(islice(curve_import.records(content), 21))
    except curve_import.CurveError as exc:
        return dict(name=filename, axis=analysis.AXIS[kind], rows=[],
                    sha256=hashlib.sha256(content).hexdigest(), error=str(exc), issue=diagnose(content,exc))
    if not sample or len(sample[0][1]) > 128:
        exc = curve_import.CurveError("width", sample[0][0] if sample else 1, 129 if sample else 1,
                                      "预览需要 1–128 列非空数据。")
        return dict(name=filename, axis=analysis.AXIS[kind], rows=[],
                    sha256=hashlib.sha256(content).hexdigest(), error=str(exc), issue=diagnose(content,exc))
    first = sample[0][1]
    mapping = mapping or {}
    x = mapping.get("x_column", 1)
    if type(x) is not int or not 1 <= x <= len(first):
        raise ValueError("横坐标列超出范围。")
    try:
        float(first[x-1])
        header = [""] * len(first)
    except ValueError:
        header = [v.strip() for v in first]
        sample = sample[1:]
    selected = mapping.get("y_columns", [i+1 for i, v in enumerate(header)
                           if i+1 != x and v.casefold() not in curve_import.NOTES])
    choice = {"header": header, "x_column": x, "y_columns": selected}
    for key in ("error_columns", "note_columns"):
        if key in mapping:
            choice[key] = mapping[key]
    if mapping.get("missing_policy","reject")!="reject":
        choice["missing_policy"]=mapping["missing_policy"]
    from .intake import text_snapshot
    result = {**text_snapshot(content), "name": filename, "axis": analysis.AXIS[kind], "mapping": choice,
              "sha256": hashlib.sha256(content).hexdigest(),
              "rows": [[n, [value[:100] for value in row[:128]]] for n, row in sample[:20]]}
    try:
        large = read(content, kind, choice)
        if large:
            result.update(large=True, quality=large.curve.metadata())
            if large.curve.instrument_text:
                result["instrument_text"] = large.curve.instrument_text
            return result
        curve = analysis.parse_curve(content, choice)
        if curve.instrument_text:
            result["instrument_text"] = curve.instrument_text
        analysis.validate_axis(kind, curve.header[curve.x], curve.x+1)
        analysis.read_series({"kind": kind, "suffix": Path(filename).suffix.lower()}, curve)
        result["quality"] = curve.metadata()
    except ValueError as exc:
        result["error"] = str(exc)
        result["issue"] = diagnose(content,exc)
    return result


def window(xs, lo, hi):
    if (not all(type(v) in (float, int) and math.isfinite(v) for v in (lo, hi))
            or not xs[0] <= lo < hi <= xs[-1]):
        raise ValueError("起止坐标须在原谱范围内且从小到大。")
    a = int(np.searchsorted(xs, lo))
    b = int(np.searchsorted(xs, hi, side="right"))
    if b-a < 2:
        raise ValueError("所选范围至少需要两个原始采样点。")
    return slice(a, b)


def statistics(x, y):
    with np.errstate(over="raise", invalid="raise"):
        try:
            area = np.sum((y[:-1]*.5 + y[1:]*.5) * np.diff(x))
            result = dict(minimum=float(y.min()), maximum=float(y.max()), mean=float(y.mean()),
                          peak_x=float(x[y.argmax()]), area=float(area))
            if not all(map(math.isfinite, result.values())):
                raise FloatingPointError
            return result
        except FloatingPointError:
            raise ValueError("数值超出积分或统计范围，请检查单位。") from None


def envelope(y, budget):
    """Power-of-two bins preserve both extrema, both endpoints and acquisition order on X."""
    n = len(y)
    if n <= budget:
        return np.arange(n), 1
    bins = (budget-2)//2
    width = 1 << ((n-1)//bins).bit_length()
    stop = (n//width)*width
    blocks = y[:stop].reshape(-1, width)
    starts = np.arange(0, stop, width)
    indices = [0, n-1]
    if stop < n:
        indices.extend((stop+y[stop:].argmin(), stop+y[stop:].argmax()))
    return np.unique(np.concatenate((indices, starts+blocks.argmin(1), starts+blocks.argmax(1)))), width


def selected_channels(spectrum, channel, compare):
    """The primary channel stays first, even when the source columns were remapped."""
    if not isinstance(compare, list) or len(compare) >= len(spectrum.curve.ys):
        raise ValueError("对照通道须为已有通道组成的列表。")
    selected = [channel, *compare]
    for key in selected:
        spectrum.select(key)
    if len(set(selected)) != len(selected):
        raise ValueError("请选择不重复的通道。")
    return selected


def probe(spectrum, channel, lo, hi, target, shift=0, *, compare=None):
    """Snap to an observed X, breaking ties toward smaller X, then step in ascending X."""
    selected = selected_channels(spectrum, channel, [] if compare is None else compare)
    xs, _, _ = spectrum.select(channel)
    span = window(xs, lo, hi)
    if type(shift) is not int or shift not in (-1, 0, 1):
        raise ValueError("步进必须是 −1、0 或 1。")
    if type(target) not in (int, float) or not lo <= target <= hi:
        raise ValueError("定位坐标必须在当前区间内。")
    pos = int(np.searchsorted(xs[span], target)) + span.start
    pos = min(max(pos, span.start), span.stop-1)
    if pos > span.start and float(xs[pos])-target >= target-float(xs[pos-1]):
        pos -= 1
    pos += shift
    if not span.start <= pos < span.stop:
        raise ValueError("已到当前区间的端点。")
    descending = spectrum.curve.xs[0] > spectrum.curve.xs[-1]
    values = []
    for key in selected:
        _, ys, label = spectrum.select(key)
        values.append(dict(channel=key, label=label, y=float(ys[pos]),
                           column=spectrum.curve.ys[key]+1))
    return dict(x=float(xs[pos]), sample=len(xs)-pos if descending else pos+1,
                hasLower=pos>span.start, hasHigher=pos<span.stop-1,
                sha256=spectrum.digest, values=values)


def preview(spectrum, channel, lo=None, hi=None, budget=2048, *, compare=None):
    if type(budget) is not int or not 64 <= budget <= 4096:
        raise ValueError("显示点预算应为 64–4096。")
    selected = selected_channels(spectrum, channel, [] if compare is None else compare)
    xs, _, _ = spectrum.select(channel)
    lo = float(xs[0]) if lo is None else lo
    hi = float(xs[-1]) if hi is None else hi
    span = window(xs, lo, hi)
    x = xs[span]
    traces = []
    for key in selected:
        _, ys, label = spectrum.select(key)
        y = ys[span]
        ids, step = envelope(y, budget)
        traces.append(dict(channel=key, label=label, stats=statistics(x, y), step=step,
                           x=x[ids].tolist(), y=y[ids].tolist()))
    view = dict(**traces[0], axis=analysis.AXIS[spectrum.kind],
                channels=[name for name, _ in spectrum.curve.values()[2]],
                sha256=spectrum.digest, total=len(xs), low=float(xs[0]), high=float(xs[-1]),
                lo=float(x[0]), hi=float(x[-1]), count=len(x))
    if len(traces)>1:
        view["comparisons"] = traces[1:]
    return view


def archived(asset):
    if asset["kind"] not in analysis.AXIS or asset["suffix"] not in curve_import.TEXT:
        raise ValueError("请选择已归档的数值文本大谱图。")
    spectrum = read(asset["content"], asset["kind"], asset.get("mapping"))
    if not spectrum or spectrum.digest != asset["sha256"]:
        raise ValueError("大谱图原件或校验值无效。")
    return spectrum


def calculate(asset, options):
    spectrum = archived(asset)
    compare = options.get("compare", [])
    if not isinstance(compare, list):
        raise ValueError("对照通道须为已有通道组成的列表。")
    view = preview(spectrum, options.get("channel", 0), options.get("lo"), options.get("hi"),
                   compare=compare)
    params = {k: view[k] for k in ("channel", "lo", "hi")}
    extra = view.get("comparisons", [])
    if extra:
        params["compare"] = [t["channel"] for t in extra]
    rows = []
    for trace in [view, *extra]:
        stats = trace["stats"]
        row = {"通道": trace["label"], "起点": view["lo"], "终点": view["hi"], "点数": view["count"],
               "最小值": stats["minimum"], "最大值": stats["maximum"], "最大值位置": stats["peak_x"],
               "均值": stats["mean"], "有符号积分": stats["area"]}
        if extra:
            row["通道序号"] = trace["channel"]+1
            row["原始列号"] = spectrum.curve.ys[trace["channel"]]+1
        rows.append(row)
    summary = f"原谱区间 · {view['count']} 个实测点"
    if extra:
        summary += f" · {len(rows)} 通道"
    return params, dict(rows=rows, axis=view["axis"], summary=summary,
                        method="横轴升序，闭区间内全部实测点，梯形积分，不插值、不扣底。")


def stream_csv(stream, spectrum, params):
    selected = selected_channels(spectrum, params["channel"], params.get("compare", []))
    xs, _, _ = spectrum.select(params["channel"])
    columns = [xs, *(spectrum.select(key)[1] for key in selected)]
    span = window(xs, params["lo"], params["hi"])
    # Never put arbitrary instrument strings (including spreadsheet formulae) in headers.
    names = ["Intensity"] if len(selected)==1 else [f"Intensity_CH{k+1}" for k in selected]
    stream.write(",".join([analysis.AXIS[spectrum.kind], *names])+"\r\n")
    for start in range(span.start, span.stop, 8192):
        stop = min(span.stop, start+8192)
        rows = zip(*(col[start:stop].tolist() for col in columns), strict=True)
        stream.writelines(",".join(map(str,row))+"\r\n" for row in rows)


def write_csv(folder, spectrum, params, *, with_identity=False):
    from core.output import discard_created
    folder.mkdir(parents=True, exist_ok=True)
    keys = [params["channel"], *params.get("compare", [])]
    suffix = "-".join(str(k+1) for k in keys)
    for index in count(1):
        path = folder / f"spectrum_{spectrum.digest[:16]}_ch{suffix}_{index}.csv"
        try:
            stream = path.open("x", encoding="utf-8-sig", newline="")
        except FileExistsError:
            continue
        owner = None
        try:
            with stream:
                owner = os.fstat(stream.fileno())
                stream_csv(stream, spectrum, params)
        except Exception:
            discard_created(path, owner)
            raise
        return (path, owner) if with_identity else path


def prepare(asset, body):
    """Validate against original measurements. No paths or database writes."""
    spectrum = archived(asset)
    options = {k: body[k] for k in ("channel", "lo", "hi") if k in body}
    channel = options.get("channel", 0)
    compare = body.get("compare", [])
    selected_channels(spectrum, channel, compare)
    if body.get("action") == "probe":
        if body.get("sha256") != spectrum.digest or len(options) != 3:
            raise ValueError("请先预览并核对通道与实测范围。")
        return None, probe(spectrum, channel, options["lo"], options["hi"], body.get("target"),
                     body.get("shift", 0), compare=compare)
    if body.get("action") == "preview":
        return None, preview(spectrum, budget=body.get("budget", 2048),
                       channel=channel, lo=options.get("lo"), hi=options.get("hi"), compare=compare)
    action = body.get("action")
    if (action not in ("export", "derive") or body.get("sha256") != spectrum.digest
            or len(options) != 3 or any(v is None for v in options.values())):
        raise ValueError("请先预览并核对通道与实测范围。")
    if action == "derive":
        xs, _, _ = spectrum.select(options["channel"])
        span = window(xs, options["lo"], options["hi"])
        if not 3 <= span.stop-span.start <= analysis.MAX_POINTS:
            raise ValueError("派生分析曲线须选择 3–150,000 个实测点，请调整区间。")
    if compare:
        options["compare"] = compare
    return spectrum, options


def derive(db, asset, record, content):
    project, params = asset["project"], record["params"]
    compare = params.get("compare")
    origin = dict(method="spectrum_window", source=asset["id"], source_sha256=asset["sha256"],
                  result=record["id"], output_sha256=params["provenance"]["output_sha256"],
                  channel=params["channel"], lo=params["lo"], hi=params["hi"])
    if compare:
        origin["compare"] = list(compare)
    item = db.import_file(project, f"谱段-{record['id']}.csv", asset["kind"],
                          content,
                          conditions=json.loads(asset["metadata"])["conditions"], derivation=origin)
    return dict(asset=item["id"], record=record)


def handle(db, root, body):
    from . import outputs
    project = body["project"]
    asset = db.asset(project, body["asset"])
    spectrum, options = prepare(asset, body)
    if spectrum is None:
        return options
    action = body["action"]
    # The recorded interval is snapped to original measurements.
    record = db.calculate(project, asset["id"], "spectrum_window", options)
    if action == "derive":
        stream = io.StringIO()
        stream_csv(stream, spectrum, record["params"])
        return derive(db, asset, record, stream.getvalue().encode("utf-8-sig"))
    path, owner = write_csv(Path(root)/"分析结果", spectrum, record["params"], with_identity=True)
    key = outputs.register_created(db, project, "spectrum_csv", path, [(record["id"], None)], owner)
    return dict(path=str(path), output=key, record=record, points=record["data"]["rows"][0]["点数"])
