"""Read-only checks of publication packages saved by the 5.2.2 UI walks."""
import csv
import hashlib
from io import BytesIO, StringIO
import json
import math
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from PIL import Image
from openpyxl import load_workbook


CASES = {"heatmap", "contour", "surface", "surface_view", "surface_wide", "table", "mapping", "micro"}


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _csv(bundle, name):
    return list(csv.reader(StringIO(bundle.read(name).decode("utf-8-sig"))))


def _xlsx(bundle):
    book = load_workbook(BytesIO(bundle.read("table.xlsx")), read_only=True, data_only=True)
    try:
        return [list(row) for row in book.worksheets[0].values]
    finally:
        book.close()


def _figure(bundle, style):
    with Image.open(BytesIO(bundle.read("figure.png"))) as im:
        width, height = im.size
        _require(abs(width - style["width"] * style["dpi"] / 25.4) < 2, "PNG width changed")
        x0, y0, x1, y1 = im.convert("L").point(lambda v: 255 if v < 244 else 0).getbbox()
        margins = [x0, y0, width - x1, height - y1]
        _require(min(margins) > 3, f"PNG ink reaches an edge: {margins}")
    svg = bundle.read("figure.svg").decode("utf-8")
    _, _, w, h = map(float, ET.fromstring(svg).attrib["viewBox"].split())
    _require(abs(w * 25.4 / 72 - style["width"]) < .01, "SVG width changed")
    _require(bundle.read("figure.pdf").startswith(b"%PDF-"), "PDF missing")
    for x, y in re.findall(r'<!-- [^\n]*? -->\s*<g transform="translate\(([-.\d]+) ([-.\d]+)\)', svg):
        _require(0 <= float(x) < w and 0 <= float(y) < h, f"Off-page SVG text at {x}, {y}")
    return re.findall(r"<!-- (.*?) -->", svg), {
        "width_mm": style["width"], "pixels": [width, height], "margins_ltrb_px": margins,
    }


def _table(bundle, record, labels):
    params = record["params"]
    _require(record["operation"] == "paper_table" and params["mode"] == "bracket"
             and params["digits"] == 2, "Wrong table or uncertainty format")
    sources = json.loads(bundle.read("sources.json"))
    _require(len(sources) == len({s["project"] for s in sources}) == 2, "Expected two samples")
    _require([s["result"] for s in sources] == params["sources"], "Source order changed")
    rows = [["样品", "测点坐标", "信号"],
            ["样品乙", "420.0", "2.2340(50)"], ["样品乙", "520.0", "3.318(12)"],
            ["样品甲", "420.0", "1.2340(50)"], ["样品甲", "520.0", "2.318(12)"]]
    _require(_csv(bundle, "table.csv") == rows == _xlsx(bundle), "CSV or Excel precision changed")
    raw = _csv(bundle, "source_rows.csv")[1:]
    expected = [[row[0], params["sources"][i // 2], str(i % 2 + 1), row[1], value, error]
                for i, (row, value, error) in enumerate(zip(
                    rows[1:], ["2.234", "3.318", "1.234", "2.318"],
                    ["0.005", "0.012"] * 2, strict=True))]
    _require(raw == expected, "Raw source values or uncertainty changed")
    cells = [v for row in rows for v in row]
    _require(labels[1:1 + len(cells)] == cells, "SVG table cells changed")
    with ZipFile(BytesIO(bundle.read("table.docx"))) as doc:
        root = ET.fromstring(doc.read("word/document.xml"))
        table = root.find(".//{*}tbl")
        _require([c.text for c in table.findall(".//{*}t")] == cells, "Word table cells changed")
        edges = {b.tag.split("}")[-1] for b in table.findall(".//{*}tblBorders/*")}
        _require(edges == {"top", "bottom"} and
                 len(table.find("{*}tr").findall(".//{*}tcBorders/{*}bottom")) == 3,
                 "Word table rules changed")
    for name in ("table.tex", "tables.tex", "report.html"):
        text = bundle.read(name).decode("utf-8-sig")
        _require(all(row[-1] in text for row in rows[1:]), f"Uncertainty missing in {name}")
        if name.endswith(".tex"):
            _require(all(rule in text for rule in (r"\toprule", r"\midrule", r"\bottomrule")),
                     f"Table rules missing in {name}")
    return {"samples": 2, "rows": 4, "signals": [r[-1] for r in rows[1:]],
            "source_rows_verified": True, "word_rules": 3}


def _grid(bundle, record, labels, case, style):
    grid = record["data"]["grid_plot"]
    mode = "heatmap" if case == "mapping" else case.split("_")[0]
    _require(grid["mode"] == mode and all(label in labels for label in grid["labels"]),
             "Missing grid mode or axis label")
    _require(style["width"] == (180 if case == "surface_wide" else 85), "Wrong grid width")
    if case == "mapping":
        _require(record["operation"] == "spectral_map" and grid["x"] == [0, 1, 2]
                 and grid["y"] == [0, 1] and grid["missing"] == 1
                 and grid["matrix"] == [[8, 12, 16], [12, None, 20]], "Sparse map changed")
        _require(labels[:7] == ["0", "1", "2", grid["labels"][0], "0", "1", grid["labels"][1]]
                 and "× 缺测点" in labels, "Map ticks or missing point marker changed")
    else:
        _require(record["operation"] == "sheet_grid" and grid["x"] == list(range(17))
                 and grid["y"] == list(range(13)) and grid["missing"] == 0, "Grid axes changed")
        points = [[x, y, round(math.exp(-((x-8)**2 + (y-6)**2) / 19), 6)]
                  for x in range(17) for y in range(13)]
        _require(all(grid["matrix"][y][x] == z for x, y, z in points), "Grid matrix changed")
        for rows in (_csv(bundle, "table.csv"), _xlsx(bundle)):
            _require(rows[0] == grid["labels"] and [list(map(float, r)) for r in rows[1:]] == points,
                     "Grid coordinates or readings changed")
    facts = {"mode": mode, "grid": [len(grid["x"]), len(grid["y"])],
             "missing": grid["missing"], "labels": grid["labels"]}
    if mode == "surface":
        changed = case == "surface_view"
        _require(grid["xReverse"] == changed and (grid["azimuth"] != -60) == changed
                 and (grid["elevation"] != 30) == changed, "Camera or X direction unchanged")
        facts.update(azimuth=grid["azimuth"], elevation=grid["elevation"], reverse_x=grid["xReverse"])
    return facts


def _micro_reading(kind, points, scale):
    """Recompute from original image coordinates, independent of the app."""
    if kind == "length":
        pixels = math.dist(*points)
        return pixels * scale, pixels, "px"
    if kind == "angle":
        (x, y), (cx, cy), (u, v) = points
        x, y, u, v = x - cx, y - cy, u - cx, v - cy
        return math.degrees(math.atan2(abs(x*v - y*u), x*u + y*v)), None, None
    pairs = zip(points, points[1:] + points[:1])
    pixels = abs(sum(x*b - y*a for (x, y), (a, b) in pairs)) / 2
    return pixels * scale**2, pixels, "px²"


def _micro_annotations(bundle, count, angles):
    """Compare SVG annotation bounds, independent of PNG display scaling."""
    root = ET.fromstring(bundle.read("figure.svg"))

    def box(gid):
        path = root.find(f".//*[@id='{gid}']/.//{{*}}path")
        _require(path is not None, f"Missing SVG {gid}")
        xy = [float(n) for n in re.findall(r"-?\d+(?:\.\d+)?", path.attrib["d"])]
        x, y = xy[::2], xy[1::2]
        return min(x), min(y), max(x), max(y)

    def separate(a, b):
        return a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]

    labels = [box(f"micro-label-{i}") for i in range(count + 1)]
    for i, label in enumerate(labels):
        _require(all(separate(label, b) for b in labels[:i]), "SVG measurement numbers overlap")
    arcs = [box(f"micro-angle-{i}") for i in angles]
    _require(all(separate(arc, b) for b in labels for arc in arcs), "SVG number obscures angle")
    # The upper right vertex is the upper right of the quarter arc bounding box.
    x, y = arcs[0][2], arcs[0][1]
    l, t, r, b = labels[3]
    _require(math.hypot(max(l-x, x-r, 0), max(t-y, y-b, 0)) < b-t,
             "Angle number is not adjacent to the actual vertex")


def _micro(bundle, record, labels, manifest):
    params, data = record["params"], record["data"]
    photo = json.loads(bundle.read("microscopy.json"))
    _require(record["operation"] == "microscopy" and params["confirmed"]
             and (photo["width"], photo["height"]) == (800, 500), "Wrong calibrated photo")
    _require(photo == {k: v for k, v in data["microscopy"].items() if k != "image"}
             and all(photo[k] == params[k] for k in ("photo_sha256", "calibration", "items"))
             and params["asset_sha256"] == manifest["inputs"][0]["sha256"],
             "Photo, scale or measurement provenance changed")
    bar = photo["calibration"]
    _require(bar["length"] == 100 and bar["unit"] == "μm", "Scale unit or length changed")
    scale = 100 / math.dist(*bar["points"])
    _require(math.isclose(photo["scale"], scale, rel_tol=1e-12), "Wrong scale factor")
    # At 1366 × 768 the 800 × 500 original occupies 584 × 365 logical pixels.
    # Allow one screen pixel per coordinate, but only rounding in the arithmetic.
    pixel_step = 800 / 584
    expected = [
        ("length", "长边", "长度", "μm", [(200, 100), (600, 100)]),
        ("length", "短边", "长度", "μm", [(600, 300), (600, 100)]),
        ("angle", "右上角", "夹角", "°", [(400, 100), (600, 100), (600, 200)]),
        ("area", "矩形", "投影面积", "μm²", [(200, 300), (200, 100), (600, 100), (600, 300)]),
    ]
    def check_points(actual, targets):
        _require(len(actual) == len(targets) and all(len(p) == 2 for p in actual),
                 "Missing measurement vertices")
        error = max(abs(x - y) for p, t in zip(actual, targets) for x, y in zip(p, t))
        _require(error <= pixel_step + 1e-9, f"Point missed target by {error} source pixels")
        return error

    errors = [check_points(bar["points"], [(100, 400), (300, 400)])]
    _require(len(photo["items"]) == len(data["rows"]) == 4, "Missing measurements")
    raw, sheet = _csv(bundle, "table.csv"), _xlsx(bundle)
    columns = ["编号", "对象", "测量", "数值", "单位", "像素读数", "像素单位"]
    _require(len(raw) == len(sheet) == 5 and raw[0] == sheet[0] == columns,
             "Microscopy table columns or row count changed")
    with ZipFile(BytesIO(bundle.read("table.docx"))) as doc:
        table = ET.fromstring(doc.read("word/document.xml")).find(".//{*}tbl")
        word = "".join(table.itertext())
    html, tex, full = [bundle.read(name).decode("utf-8").replace(r"\allowbreak{}", "")
                       for name in ("report.html", "table.tex", "tables.tex")]
    _require(all(token in text for text in (tex, full) for token in (r"\mu", r"\circ", "{}^{2}")),
             "Missing TeX measurement units")
    values = {}
    for i, (kind, label, metric, unit, targets) in enumerate(expected, 1):
        item, row = photo["items"][i-1], data["rows"][i-1]
        _require(item["kind"] == kind and item["label"] == label, "Measurement type changed")
        errors.append(check_points(item["points"], targets))
        value, pixels, pixel_unit = _micro_reading(kind, item["points"], scale)
        wanted = [i, label, metric, value, unit, pixels, pixel_unit]
        for cells in ([row[c] for c in columns], raw[i], sheet[i]):
            for cell, ref in zip(cells, wanted, strict=True):
                if isinstance(ref, (float, int)):
                    _require(math.isclose(float(cell), ref, rel_tol=1e-12), f"{label} changed: {cell}")
                else:
                    _require(cell == ref or (ref is None and cell == ""), f"{label} lost {ref}")
        _require(all(label in text and f"{value:.4f}" in text for text in (word, html, tex, full))
                 and unit in word and unit in html, f"Publication table lost {label} or units")
        values[label] = {"value": value, "unit": unit}
    _micro_annotations(bundle, 4, [3])
    style = manifest["style"]
    _require(labels[:5] == ["100 μm", "1", "2", "3", "4"] and style["footnote"] in labels
             and all(label in style["footnote"] for label in values)
             and bundle.read("figure.svg").count(b"<image") == 1,
             "Missing SVG photo, scale, object numbers or legend")
    _require(style["width"] == 85 and style["dpi"] == 300 and bundle.read("figure.eps").startswith(b"%!PS-")
             and manifest["rendering"]["pdf_font_embedded"], "Wrong physical size or publication format")
    with Image.open(BytesIO(bundle.read("figure.png"))) as png, Image.open(BytesIO(bundle.read("figure.tiff"))) as tif:
        _require(png.size == tif.size and png.convert("RGB").tobytes() == tif.convert("RGB").tobytes(),
                 "PNG and TIFF drawings differ")
    return {"scale_um_per_px": scale, "max_coordinate_error_px": max(errors), "measurements": values}


def verify(case, chosen):
    """Check the single real package created by this isolated GUI walk."""
    _require(case in CASES, f"Unknown publication case: {case}")
    packages = list(Path(chosen).glob("*.zip"))
    _require(len(packages) == 1, f"Expected one publication package, got {len(packages)}")
    with ZipFile(packages[0]) as bundle:
        manifest = json.loads(bundle.read("manifest.json"))
        _require(set(manifest["sha256"]) == set(bundle.namelist()) - {"manifest.json"},
                 "Publication manifest incomplete")
        for name, digest in manifest["sha256"].items():
            _require(hashlib.sha256(bundle.read(name)).hexdigest() == digest, f"Changed {name}")
        record = json.loads(bundle.read("record.json"))
        _require(record["id"] == manifest["result"], "Wrong publication source")
        labels, facts = _figure(bundle, manifest["style"])
        if case == "micro":
            details = _micro(bundle, record, labels, manifest)
        elif case == "table":
            details = _table(bundle, record, labels)
        else:
            details = _grid(bundle, record, labels, case, manifest["style"])
        return {**facts, **details, "verified_files": len(manifest["sha256"])}
