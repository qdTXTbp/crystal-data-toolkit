"""Read-only acceptance checks for five synthetic GUI exports, never a plot generator."""
import hashlib
import json
from math import cos, isclose, radians, sin
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from zipfile import ZipFile

if __package__:
    from . import verify_grid_papers522 as grid
else:
    import verify_grid_papers522 as grid

CASES = {"polar", "pca", "mapping", "calibration", "stack"}
_RAMAN = "拉曼位移 (cm⁻¹)"
_require = grid._require


def _close(left, right, tol=1e-9):
    return isclose(float(left), float(right), rel_tol=tol, abs_tol=tol)


def _same(values, expected, message, tol=1e-9):
    _require(len(values) == len(expected) and all(
        _close(a, b, tol) for a, b in zip(values, expected)), message)


def _table(bundle, case, data):
    """Compare machine CSV and the first worksheet against archived rows, including blanks."""
    header, *csv = grid._csv(bundle, "table.csv")
    titles, *sheet = grid._xlsx(bundle)
    rows = data["rows"]
    keys = list(rows[0])
    _require(len(rows) == len(csv) == len(sheet) and len(titles) == len(keys)
             and header[:len(keys)] == keys, "Table columns or number of samples changed")
    for i, (original, line, cells) in enumerate(zip(rows, csv, sheet), 1):
        _require(len(line) == len(header) and len(cells) == len(keys), f"Malformed row {i}")
        for j, key in enumerate(keys):
            v = original[key]
            if isinstance(v, (float, int)):
                _same([line[j], cells[j]], [v, v], f"CSV/XLSX differs at row {i}, {key}")
            else:
                text = "" if v is None else v
                if case == "calibration" and key == "role":
                    text = {"blank": "空白", "standard": "标准样", "qc": "质控样", "unknown": "未知样"}[v]
                _require(line[j] == ("" if v is None else v) and ("" if cells[j] is None else cells[j]) == text,
                         f"CSV/XLSX differs at row {i}, {key}")
    if case in {"polar", "mapping"}:
        _require("半高全宽 (cm⁻¹)" in titles, "Missing FWHM label or unit")
    if case == "calibration":
        _require("反算浓度 (mg/L)" in titles and "标准样响应残差 (counts)" in titles,
                 "Calibration worksheet has no concentration or response unit")
        for line in csv:
            ctx = dict(zip(header, line))
            _require(ctx["model_sha256"] == data["quantitation"]["model_sha256"]
                     and ctx["qc_status"] == "pass" and ctx["concentration_unit"] == "mg/L"
                     and ctx["response_unit"] == "counts", "CSV lost model or unit provenance")


def _markers(axis, prefix):
    return [(float(p.attrib["x"]), float(p.attrib["y"]))
            for g in axis.findall("./{*}g") if g.get("id", "").startswith(prefix)
            for p in g.findall(".//{*}use")]


def _paths(axis):
    return [[(float(x), float(y)) for x, y in re.findall(
        r"[ML]\s+([-+e.\d]+)\s+([-+e.\d]+)", p.attrib["d"])]
        for p in axis.findall("./{*}g/{*}path") if p.get("clip-path")]


def _spectra(record, inputs, size):
    data, params = record["data"], record["params"]
    _require(data["axis"] == _RAMAN and len(data["rows"]) == len(inputs)
             == len(params["items"]) == size, "Wrong Raman count or shift axis")
    for i, (source, item, row) in enumerate(zip(inputs, params["items"], data["rows"]), 1):
        name = f"angle-{(size-i)*30}.csv"
        _require(source["name"] == row["来源"] == name and source["id"] == item["id"]
                 and source["kind"] == "raman" and source["quality"]["points"] == 101
                 and source["conditions"]["intensity_unit"] == "counts" and not item.get("exclude")
                 and item["channel"] == 0, f"Unexpected Raman source at row {i}")


def _stack(bundle, record, manifest, labels, svg, axes):
    p, data = record["params"], record["data"]
    _spectra(record, manifest["inputs"], 6)
    view, offsets = data["spectral_view"], data["display_offsets"]
    _require(record["operation"] == "contrast" and p["normalize"] is True
             and p["stack"] == {"step": 1.1, "order": list(range(1, 7))}
             and view["stack"] == {"step": 1.1, "unit": "无量纲", "normalized": True}
             and view["panels"] == [list(range(6))] and offsets == manifest["display_offsets"],
             "Stack order, normalization or provenance changed")
    _require(_RAMAN in labels and "归一化强度 · 堆叠步长 +1.1" in labels and len(axes) == 1,
             "Curves must share one Raman shift axis and a labeled offset")
    lines = _paths(axes[0])
    _require(len(lines) == len(offsets) == len(data["series"]) == 6, "Missing stack curve")
    # Map the actual vector paths back to the archived axis limits.
    rect, = svg.findall(".//{*}clipPath/{*}rect")
    left, top, width, height = (float(rect.get(k)) for k in ("x", "y", "width", "height"))
    x0, x1 = view["xlim"]
    y0, y1 = view["ylim"]
    for i, (offset, curve, path) in enumerate(zip(offsets, data["series"], lines), 1):
        delta = 1.1 * (i-1)
        _require(i == offset["position"] == offset["number"] == curve["number"]
                 and offset["unit"] == "无量纲" and _close(offset["offset"], delta)
                 and f"{i} · angle-{(6-i)*30} ΔY{delta:+.5g}" in labels,
                 f"Missing source name or wrong offset on curve {i}")
        _require(curve["x"] == list(range(420, 521)) and max(curve["y"]) == 1
                 and len(path) == len(curve["y"]) == 101, "Unshifted Raman samples changed")
        for (px, py), x, y in zip(path, curve["x"], curve["y"]):
            _require(abs(x0+(px-left)/width*(x1-x0)-x) < 1e-5
                     and abs(y1-(py-top)/height*(y1-y0)-y-delta) < 1e-5,
                     f"Wrong plotted coordinates at curve {i}, shift {x}")
    _same([row["原始峰顶强度"] for row in data["rows"]], [12, 6.40000056, 5.80000023, 6, 12, 15],
          "Offsets leaked into raw intensities")
    stats = data["statistics"][0]
    _require(stats["有效 n"] == 6 and _close(stats["均值"], 9.533333465),
             "Offsets leaked into peak statistics")
    _require("ΔY=+3.3，" in bundle.read("caption.txt").decode("utf-8-sig"),
             "Caption offset precision changed")
    return {"curves": 6, "points_per_curve": 101, "offsets": [round(e["offset"], 1) for e in offsets],
            "raw_peak_mean": stats["均值"], "axis": data["axis"]}


def _polar(bundle, record, manifest, labels, svg, axes):
    data, p = record["data"], record["params"]
    _spectra(record, manifest["inputs"], 12)
    stats = data["spectral_stats"]
    _require(record["operation"] == "spectral_stats" and p["mode"] == stats["mode"] == "polar"
             and (p["lo"], p["hi"], p["baseline"], p["polarity"]) == (445, 482, "linear", "positive")
             and stats["metric"] == p["metric"] == "height" and stats["unit"] == "counts",
             "Wrong polar window, baseline or metric")
    points = stats["points"]
    _require(len(axes) == 1 and "峰高 · counts" in labels and len(points) == 12
             and all(f"{a}°" in labels for a in range(0, 360, 45)), "Wrong polar axes or units")
    _same([v for _, v, _ in points], [13.976551, 10.981227, 4.990747, 1.995422, 4.990410, 10.980553,
                                     13.975540, 10.980216, 4.989736, 1.994411, 4.989399, 10.979542],
          "Peak heights changed", 1e-6)
    markers = _markers(axes[0], "PathCollection_")
    _require(len(markers) == 12, "Missing polar marker")
    # The 90° point has the center's x, the 0° point has the center's y.
    cx, cy = markers[3][0], markers[0][1]
    scale = (markers[0][0]-cx)/points[0][1]
    _require(scale > 0, "Polar zero direction changed")
    for i, ((angle, value, number), (px, py)) in enumerate(zip(points, markers)):
        row = data["rows"][number-1]
        _require(angle == i*30 == row["偏振角 (°)"] == p["items"][number-1]["angle"]
                 and number == 12-i == row["记录号"] and value == row["峰高"]
                 and row["实测点数"] == 38 and row["峰位"] == 465, "Polar assignment mismatch")
        _same([px-cx, cy-py], [scale*value*cos(radians(angle)), scale*value*sin(radians(angle))],
              "Plotted polar radius or direction changed", 1e-5)
    return {"directions": len(points), "step_deg": 30, "window_cm-1": [p["lo"], p["hi"]],
            "metric": stats["metric"], "unit": stats["unit"]}


def _pca(bundle, record, manifest, labels, svg, axes):
    data, p = record["data"], record["params"]
    _spectra(record, manifest["inputs"], 12)
    stats = data["spectral_stats"]
    _require(record["operation"] == "spectral_stats" and p["mode"] == stats["mode"] == "pca"
             and p["normalize"] is True and stats["grid"] == list(range(420, 521))
             and stats["indices"] == list(range(1, 13)), "Wrong PCA input range or normalization")
    _same(stats["explained"], [74.7918539557, 21.1714043612, 4.0367416831],
          "Explained variance changed", 1e-7)
    _require({_RAMAN, "PC1 (74.8%)", "PC2 (21.2%)", "载荷", "PC1", "PC2", "PC3",
              "Pearson r", "第 1 类", "第 2 类"} <= set(labels) and len(axes) == 4
             and len(_markers(axes[0], "PathCollection_")) == 12
             and [len(line) for line in _paths(axes[1])] == [101]*3, "Incomplete PCA panels")
    leaves = grid._csv(bundle, "cluster-leaves.csv")[1:]
    _require(len(leaves) == len(stats["scores"]) == len(stats["clusters"]) == 12
             and set(stats["clusters"]) == {1, 2}, "PCA scores or clusters missing")
    for i, row in enumerate(data["rows"]):
        _same([row[f"PC{j}"] for j in (1, 2, 3)], stats["scores"][i], "Score table mismatch")
        _same(leaves[i], [i+1, row["记录号"], row["聚类"]], "Leaf assignment changed")
        _require(row["聚类"] == stats["clusters"][i], "Cluster mismatch")
    mergers = grid._csv(bundle, "cluster-merges.csv")[1:]
    _require(len(mergers) == len(stats["merges"]) == 11, "Incomplete tree")
    for i, (row, (a, b, distance, size)) in enumerate(zip(mergers, stats["merges"]), 13):
        _same(row, [i, a+1, b+1, distance, size], "Merge mismatch")
    loadings = grid._csv(bundle, "pca-loadings.csv")[1:]
    _require(len(loadings) == 101, "Incomplete loadings")
    for i, row in enumerate(loadings):
        _same(row, [420+i, stats["mean"][i], *(pc[i] for pc in stats["loadings"])],
              "Loading differs from archived value")
    for name in ("correlation", "cosine"):
        header, *matrix = grid._csv(bundle, name+".csv")
        _require(len(matrix) == 12 and list(map(int, header[1:])) == stats["indices"],
                 f"{name} matrix labels changed")
        for i, row in enumerate(matrix):
            _same(row, [i+1, *stats[name][i]], f"{name} row mismatch")
            _same(row[1:], [r[i+1] for r in matrix], f"{name} is asymmetric")
            _require(_close(row[i+1], 1), f"Invalid {name} diagonal")
    return {"spectra": len(data["rows"]), "grid": len(loadings), "clusters": 2,
            "variance_pct": stats["explained"]}


def _mapping(bundle, record, manifest, labels, svg, axes):
    data, p = record["data"], record["params"]
    scan = data["scan"]
    _require(scan["axis"] == _RAMAN and scan["unit"] == "counts" and scan["space"] == "μm"
             and scan["metric"] == "area" and scan["readings"] == 45
             and (p["lo"], p["hi"], p["baseline"], p["polarity"]) == (100, 108, "linear", "positive")
             and data["grid_plot"]["labels"][2] == "积分面积 (counts · cm⁻¹)", "Wrong scan method")
    areas = {(0, 0): 8, (1, 0): 12, (2, 0): 16, (0, 1): 12, (2, 1): 20}
    rows = data["rows"]
    _require(len(rows) == len(areas) and {(r["X"], r["Y"]): r["积分面积"] for r in rows} == areas
             and all(r["窗内点数"] == 9 for r in rows), "Missing or interpolated area entry")
    return {"readings": scan["readings"], "measured": len(rows), "window_cm-1": [100, 108],
            "areas": [r["积分面积"] for r in rows]}


def _calibration(bundle, record, manifest, labels, svg, axes):
    p, data = record["params"], record["data"]
    q, rows, metrics = data["quantitation"], data["rows"], data["metrics"]
    model = json.loads(bundle.read("quantitation-model.json"))
    _require(record["operation"] == "quantitation" and model["result"] == record["id"]
             and model["quantitation"] == q and model["metrics"] == metrics and model["rows"] == rows
             and model["samples"] == p["samples"] and model["inputs"] == manifest["inputs"]
             and model["model_sha256"] == q["model_sha256"] == manifest["quantitation"]["model_sha256"]
             and model["output_sha256"] == p["provenance"]["output_sha256"], "Wrong model attachment")
    _require(p["confirmed"] is True and q["response_unit"] == q["signal"] == "counts"
             and q["unit"] == "mg/L" and q["feature"] == "height" and q["baseline"] == "linear"
             and q["lo"] == 500 and q["hi"] == 504 and q["tolerance_pct"] == 10
             and q["blank_count"] == 1 and q["blank_mean"] == 4 and q["range"] == [1, 6]
             and q["levels"] == metrics["n"] == 5 and q["qc_status"] == "pass" and q["qc_count"] == 1,
             "Calibration settings, range, blank or QC changed")
    _require(len(rows) == len(q["readings"]) == len(manifest["inputs"]) == len(p["samples"]) == 8,
             "Wrong number of calibration inputs")
    expected_roles = ["blank"] + ["standard"] * 5 + ["qc", "unknown"]
    refs = [None, 1, 2, 3, 4.5, 6, 4, None]
    _same([v["raw_response"] for v in q["readings"]], [4, 9.1, 11.8, 15.2, 19.25, 24.15, 18, 21],
          "Raw calibration responses changed")
    for i, (source, reading, sample, row) in enumerate(zip(
            manifest["inputs"], q["readings"], p["samples"], rows)):
        _require(source["name"] == row["name"] and source["id"] == reading["asset"] == sample["asset"]
                 and source["kind"] == "uvvis" and source["conditions"]["path_mm"] == 10
                 and source["conditions"]["intensity_unit"] == "counts"
                 and reading["position"] == 502 and reading["count"] == 5
                 and row["role"] == sample["role"] == expected_roles[i]
                 and row["reference"] == sample.get("concentration") == refs[i]
                 and _close(row["response"], reading["raw_response"]-4), f"Wrong assignment at row {i+1}")
    _same([metrics[k] for k in ("slope", "intercept", "r2")],
          [3.00474683544, 1.98433544304, 0.99877721696], "Regression changed")
    qc, unknown = rows[-2:]
    _same([qc["recovery_pct"], qc["predicted"], unknown["predicted"], unknown["uncertainty"]],
          [99.9723538705, 3.9988941548, 4.9973143760, .09440930256], "QC or inverse result changed")
    _require({"参考浓度 (mg/L)", "响应 (counts)", "残差 (counts)", "校准线", "标准", "质控",
              "y = 3.00475 x + 1.98434"} <= set(labels) and any("R² 0.99878" in t for t in labels)
             and len(axes) == 2, "Incomplete calibration chart")
    standards = rows[1:6]
    residuals = [r["response"]-metrics["slope"]*r["reference"]-metrics["intercept"] for r in standards]
    _same([r["residual"] for r in standards], residuals, "Residuals must be observed minus fitted")
    markers = _markers(axes[0], "line2d_")
    errors = _markers(axes[1], "line2d_")
    _require(len(markers) == 6 and len(errors) == 5, "Unexpected unknown or QC in fitted residuals")
    rect = svg.findall(".//{*}clipPath/{*}rect")[1]
    top, height = float(rect.get("y")), float(rect.get("height"))
    zero = top + height/2
    _same([y for _, y in _paths(axes[1])[0]], [zero, zero], "Residual zero line shifted", 1e-6)
    for (x, y), (ref_x, _), residual in zip(errors, markers, residuals):
        _require(_close(x, ref_x, 1e-6) and (zero-y)*residual > 0 and abs(zero-y) < .45*height,
                 "Residual marker is misaligned, inverted, or touches the frame")
    return {"standards": len(standards), "r2": metrics["r2"], "qc_recovery_pct": qc["recovery_pct"],
            "prediction": unknown["predicted"], "estimate_se": unknown["uncertainty"], "unit": q["unit"]}


def verify(case, chosen):
    """Validate only the package saved by the selected GUI case. Return JSON-ready observations."""
    _require(case in CASES, f"Unknown spectral case: {case}")
    packages = list(Path(chosen).glob("*.zip"))
    _require(len(packages) == 1 and not packages[0].is_symlink(), "Expected one exported ZIP")
    facts = grid.verify(case, chosen) if case == "mapping" else {}
    with ZipFile(packages[0]) as bundle:
        manifest = json.loads(bundle.read("manifest.json"))
        digest = manifest["sha256"]
        _require(len(bundle.namelist()) == len(digest)+1
                 and set(digest) == set(bundle.namelist())-{"manifest.json"}, "Incomplete manifest")
        if case != "mapping":
            for name, value in digest.items():
                _require(hashlib.sha256(bundle.read(name)).hexdigest() == value, f"Changed {name}")
        record = json.loads(bundle.read("record.json"))
        source = record["params"]["provenance"]
        _require(record["id"] == manifest["result"] and record["project"] == manifest["project"]
                 and record["operation"] == manifest["method"] == source["method"]
                 and record["asset"] == manifest["inputs"][0]["id"]
                 and source["inputs"] == manifest["inputs"] and source["version"] == manifest["version"],
                 "Publication does not match the reviewed result")
        style = manifest["style"]
        _require(style["width"] == 85 and style["dpi"] == 300 and "合成" in style["footnote"]
                 and style["footnote"] in bundle.read("caption.txt").decode("utf-8-sig"),
                 "Missing teaching caption or wrong physical size")
        labels = []
        if case != "mapping":
            labels, facts = grid._figure(bundle, style)
        svg = ET.fromstring(bundle.read("figure.svg"))
        axes = [g for g in svg.iter() if g.get("id", "").startswith("axes_")]
        _table(bundle, case, record["data"])
        check = {"polar": _polar, "pca": _pca, "stack": _stack,
                 "calibration": _calibration, "mapping": _mapping}[case]
        results = check(bundle, record, manifest, labels, svg, axes)
        return {**facts, **results, "verified_files": len(digest)}
