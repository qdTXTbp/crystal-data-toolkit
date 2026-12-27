"""Read-only checks of crystal and powder exports from either 5.2.2 UI walk.

Example (desktop): python3.15.exe -B tests/verify_crystal_papers522.py cell <walk/chosen>
The files must already exist. No project database, generator or renderer is used.
"""
import csv
from hashlib import sha256
from io import BytesIO, StringIO
import json
import math
from pathlib import Path
import re
from xml.etree import ElementTree
from zipfile import ZipFile

import numpy as np
from openpyxl import load_workbook
from PIL import Image

CASES = {"coordination", "cell", "sites", "sites_narrow", "sites_wide", "simulate", "xrd"}
_SITES = [(0, 0, 0), (0, .5, .5), (.5, 0, .5), (.5, .5, 0),
          (.25, .25, .25), (.25, .75, .75), (.75, .25, .75), (.75, .75, .25)]


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _close(x, y):
    return math.isclose(float(x), float(y), rel_tol=1e-10, abs_tol=1e-10)


def _same(a, b):
    if a in (None, "") or b in (None, ""):
        return a in (None, "") and b in (None, "")
    try:
        return _close(a, b)
    except (ValueError, TypeError):
        return a == b


def _csv(bundle, name):
    return list(csv.reader(StringIO(bundle.read(name).decode("utf-8-sig"))))


def _coordination(path):
    with Image.open(path) as image:
        _require(image.format == "PNG" and image.size == (1600, 800), "Expected a 1600 × 800 PNG")
        rgb = np.asarray(image.convert("RGB"), dtype=np.int16)
    # Count scanlines showing opposite white strokes bounded by red on BOTH
    # sides, excluding the legends, captions and axes. This is evidence of
    # visible periodic markers, not an estimate of the number of ligands.
    evidence = []
    for start, radius, diameter_range in [(0, 7, range(54, 86)), (800, 1, range(7, 13))]:
        r, g, b = rgb[60:587, start + 48:start + 752].transpose(2, 0, 1)
        red = (r > 92) & (r > g + 45) & (r > b + 35)
        blue = (b > 130) & (b > r + 48) & (g > r + 30)
        white = (g > 180) & (b > 180) & (r > 185)
        k = radius
        stroke = white[:, k:-k] & red[:, :-2*k] & red[:, 2*k:]
        rows = np.logical_or.reduce([(stroke[:, :-d] & stroke[:, d:]).any(axis=1)
                                      for d in diameter_range])
        _require(red.sum() > 5000 and blue.sum() > 15000, "Missing ligands or polyhedra")
        _require(rows.sum() >= 10, "No clear white periodic rings on both panels")
        evidence.append({"ring_scanlines": int(rows.sum()), "blue_pixels": int(blue.sum())})
    _require(evidence[0]["blue_pixels"] > 1.5 * evidence[1]["blue_pixels"],
             "Expected the enlarged local environment at left and full structure at right")
    return {"pixels": [1600, 800], "panels": evidence, "verified_files": 1,
            "sha256": sha256(path.read_bytes()).hexdigest()}


def _tables(bundle, rows):
    raw = _csv(bundle, "table.csv")
    book = load_workbook(BytesIO(bundle.read("table.xlsx")), read_only=True, data_only=True)
    try:
        sheet = list(book.worksheets[0].values)
    finally:
        book.close()
    _require(len(raw) == len(rows) + 1 == len(sheet), "Table length mismatch")
    # An unmatched measured peak has no calculated reference fields.
    # Its row is sparse in the archive and uses blank cells in both tables.
    headers = raw[0]
    _require(len(headers) == len(set(headers)) and
             set(headers) == {key for row in rows for key in row}, "Wrong table columns")
    for n, (row, values, excel) in enumerate(zip(rows, raw[1:], sheet[1:], strict=True), 1):
        _require(len(headers) == len(values) == len(excel), f"Column count mismatch in row {n}")
        _require(all(_same(row.get(key), b) and _same(row.get(key), c)
                     for key, b, c in zip(headers, values, excel, strict=True)),
                 f"CSV / Excel values differ from the record in row {n}")


def _cell(bundle, data, tags):
    view = data["projection"]
    p, = view["panels"]
    camera = view["camera"]
    _require(view["direction"] == "001" and len(p["corners"]) == 8 and
             view["bar"] == 2 and "2 Å" in tags and "Si" in tags, "Cell scale or orientation changed")
    _require(all(_close(camera[k], angle) for k, angle in
                 [("yaw", 35.75), ("pitch", -25.3), ("roll", 0)]), "Cell drag did not persist")
    cy, sy = [f(math.radians(camera["yaw"])) for f in (math.cos, math.sin)]
    cp, sp = [f(math.radians(camera["pitch"])) for f in (math.cos, math.sin)]
    rows = _csv(bundle, "projected-sites.csv")[1:]
    _require(len(p["atoms"]) == len(rows) == 8, "Missing projected sites")
    positions = set()
    for i, ((x, y, z, element), row) in enumerate(zip(p["atoms"], rows, strict=True), 1):
        positions.add(tuple(round(v / 5.431 + .5, 8) for v in (x, y, z)))
        vz = -sy*x + cy*z
        coords = (cy*x + sy*z, cp*y - sp*vz, sp*y + cp*vz)
        _require(row[:3] == ["1", str(i), "Si"] and element == "Si" and row[-1] == "是" and
                 all(_close(a, b) for a, b in zip(coords, row[3:6], strict=True)) and
                 max(map(abs, coords[:2])) <= view["span"] / 2, f"Cell projection mismatch at {i}")
    _require(positions == set(_SITES), "Wrong silicon coordinates")
    return {"sites": len(rows), "rotation_yx_deg": [35.75, -25.3], "scale_angstrom": view["bar"]}


def _site_geometry(bundle, style, rendering):
    # Inspect the exported pixels, not just the presence of "x" in the
    # SVG metadata. The bad one-line layout also contained all three names.
    def spans(mask, gap=1):
        where = np.flatnonzero(mask)
        return [(int(run[0]), int(run[-1])) for run in
                np.split(where, np.flatnonzero(np.diff(where) > gap)+1) if run.size]

    dpi = style["dpi"]
    with Image.open(BytesIO(bundle.read("figure.png"))) as png:
        px = np.array(png.convert("L")) < 156
        if "figure.tiff" in bundle.namelist():
            with Image.open(BytesIO(bundle.read("figure.tiff"))) as tif:
                _require(tif.convert("RGB").tobytes() == png.convert("RGB").tobytes(),
                         "Site TIFF differs from the previewed PNG geometry")
    all_rows = spans(px.any(axis=1))
    rules = spans(px.sum(axis=1) > px.shape[1]*.75)
    _require(len(rules) == 3, "Missing table rules")
    inside = [r for r in all_rows if r[0] > rules[0][1] and r[1] < rules[1][0]]
    body = [r for r in all_rows if r[0] > rules[1][1] and r[1] < rules[2][0]]
    _require(len(inside) >= 2 and len(body) == 8, "Colliding header or missing site")
    def columns(band):
        return spans(px[band[0]:band[1]+1].any(axis=0), round(.63*dpi/25.4))
    axes, first_row = columns(inside[-1]), columns(body[0])
    _require(len(axes) == 3 and len(first_row) >= 7, "Fractional axes not individually visible")
    for axis, col in zip(axes, first_row[3:6], strict=True):
        _require(abs(sum(axis)-sum(col))/2 <= .2*dpi/25.4 and col[0] < axis[0] < axis[1] < col[1],
                 "Fractional axis not centered on its data column")
    layout = rendering["table_layout"]
    _require(layout["columns"] == 7 and layout["shown"] == 8 and layout["coordinate_group"] == 3,
             "Incomplete fractional coordinate table")
    markup = bundle.read("report.html").decode("utf8")
    tex = bundle.read("table.tex").decode("utf8")
    _require('colspan="3">分数坐标' in markup and 'multicolumn{3}{c}{分数坐标}' in tex and
             'x & y & z' in tex and 'cmidrule(lr){4-6}' in tex, "Missing spanned heading")
    if style["width"] == 70:
        _require(layout["font"] == 6 and style["font"] == 10 and
                 {"table.docx", "figure.tiff", "figure.eps"} <= set(bundle.namelist()),
                 "Expected the compact table and Office/print attachments")
        with ZipFile(BytesIO(bundle.read("table.docx"))) as doc:
            xml = doc.read("word/document.xml").decode("utf8")
            _require('w:gridSpan w:val="3"' in xml and "分数坐标" in xml and
                     all(">"+axis+"</w:t>" in xml for axis in "xyz"), "Invalid Word heading")
    return {"axis_centers_px": [sum(v)/2 for v in axes], "actual_font_pt": layout["font"]}


def _sites(data, tags, digits):
    _require(tags[:8] == ["位点号","标签","元素","分数坐标","x","y","z","占位率"],
             "Missing coordinates or stale one-line header")
    rows = data["rows"]
    _require(len(rows) == 8, "Missing silicon sites")
    expected = []
    for i, (row, xyz) in enumerate(zip(rows, _SITES, strict=True), 1):
        _require(row["site_id"] == i and row["label"] == f"Si{i}" and row["element"] == "Si"
                 and row["occupancy"] == "1 (默认)" and tuple(float(row[k]) for k in "xyz") == xyz,
                 f"Site or default occupancy changed at {i}")
        expected.extend([str(i), f"Si{i}", "Si", *(f"{v:.{digits}f}" for v in xyz), row["occupancy"]])
    _require(tags[-len(expected):] == expected, "Incorrect precision of SVG table or occupancy")
    return {"sites": len(rows), "default_occupancies": len(rows), "fraction_digits": digits}


def _bragg(d, wavelength):
    return 2 * math.degrees(math.asin(wavelength / (2 * d)))


def _simulate(params, data, tags):
    series, = data["series"]
    x, y = series["native"]["x"], series["native"]["y"]
    _require(series["native_points"] == len(x) == len(y) == 4251 and
             all(_close(v, 5 + .02 * i) for i, v in enumerate(x)) and
             all(math.isfinite(v) and v >= 0 for v in y), "Incomplete native 2θ grid")
    _require(len(series["x"]) <= len(x) and
             set(zip(series["x"], series["y"], strict=True)) <= set(zip(x, y, strict=True)),
             "Preview samples differ from native values")
    _require(params["wavelength"] == 1.5406 and params["fwhm"] == .12 and
             len(data["rows"]) == 206 and _close(max(y), 100) and
             _close(x[y.index(max(y))], 28.44), "Wrong silicon diffraction maximum")
    for row in data["rows"]:
        d = 5.431 / math.sqrt(sum(row[k] ** 2 for k in "hkl"))
        _require(_close(row["d"], d) and _close(row["two_theta"], _bragg(d, params["wavelength"])),
                 "Silicon d spacing or Bragg angle disagrees with the reflection table")
    _require({"2θ (°)", "hkl", "相对强度"} <= set(tags), "Missing simulated axes")
    return {"native_points": len(x), "preview_points": len(series["x"]), "reflections": len(data["rows"]),
            "step_deg": .02, "maximum_2theta_deg": x[y.index(max(y))]}


def _xrd(bundle, params, data, tags, manifest):
    view = data["multiphase"]
    phases = view["phases"]
    instrument = params["instrument"]
    inputs = manifest["inputs"]
    _require([p["name"] for p in phases] == ["phase-4.cif", "phase-5.cif"] and
             [p["id"] for p in params["phases"]] == [item["id"] for item in inputs[1:]] and
             [item["name"] for item in inputs[1:]] == [p["name"] for p in phases] and
             inputs[0]["name"] == "synthetic-xrd.csv", "Wrong reference phase order or source")
    _require(instrument["zero"] == .08 and instrument["wavelength"] == 1.5406 and
             params["background"] == "linear" and data["ylabel"] == "a.u.",
             "Instrument, display unit or background changed")
    ticks = [tick for p in phases for tick in p["ticks"]]
    for tick in ticks:
        _require(_close(tick["x"], _bragg(tick["d"], instrument["wavelength"]) + .08),
                 "Inconsistent zero-shifted Bragg angle")
    labelled = [tick for tick in ticks if tick["id"] in params["labels"]]
    _require(len(labelled) == 2 and view["labels"] == params["labels"] and
             [set(map(tuple, t["hkl"])) for t in labelled] == [{(0, 0, 2), (1, 0, 0)}, {(1, 0, 0)}],
             "Incorrect co-indexed reflection or annotation version")
    note = manifest["style"]["footnote"]
    _require("1 (0 0 2) +1" in tags and "2 (1 0 0)" in tags and "2θ (°)" in tags and
             "差值" in tags and "+1" in note and note in bundle.read("caption.txt").decode("utf8"),
             "Missing hkl multiplicity, units, residual or note")
    unmatched = [row for row in data["rows"] if row["状态"] == "实测未解释"]
    _require(len(unmatched) == 1 and unmatched[0].get("相号") is None and
             unmatched[0].get("hkl") is None and _close(unmatched[0]["实测 2θ (°)"], 13.5),
             "An unexplained peak must not be assigned a phase or hkl")
    peaks = view["peaks"]
    expected = [(13.50, "实测未解释"), (17.80, "候选"), (22.29, "多解"), (25.83, "候选")]
    observed = _csv(bundle, "xrd-observed.csv")[1:]
    _require(len(peaks) == len(observed) == 4, "Four observed peaks expected")
    for i, (p, row, (angle, status)) in enumerate(zip(peaks, observed, expected, strict=True), 1):
        _require(_close(p["x"], angle) and p["status"] == status == row[3] and
                 row[0] == str(i) and _close(row[1], angle) and _close(row[2], p["y"]),
                 "Incorrect candidate or unexplained peak assignment")
    profile = _csv(bundle, "xrd-profile.csv")[1:]
    arrays = [view[k] for k in ("x", "measured", "background", "calculated", "residual")]
    arrays += [p["curve"] for p in phases]
    _require(len(profile) == 3101 and all(len(v) == 3101 for v in arrays), "Incomplete profile")
    for i, (row, values) in enumerate(zip(profile, zip(*arrays, strict=True), strict=True)):
        x, measured, bg, total, diff, phase_a, phase_b = values
        _require(_close(x, 10 + i * .01) and _close(bg, 10 + .05 * x) and
                 _close(total, bg + phase_a + phase_b) and _close(diff, measured - total) and
                 all(_close(a, b) for a, b in zip(row, values, strict=True)),
                 f"Inconsistent measured, component or residual signal at {i}")
    return {"phases": len(phases), "points": len(profile), "peaks": len(peaks),
            "unexplained_deg": 13.5, "ambiguous_deg": 22.29, "zero_shift_deg": .08,
            "labelled_reflections_deg": [round(t["x"], 4) for t in labelled]}


def verify(case, chosen):
    """Verify one already-saved GUI artifact and return JSON-safe measurements."""
    _require(case in CASES, f"Unknown crystal case {case!r}")
    extension = "*.png" if case == "coordination" else "*.zip"
    files = list(Path(chosen).glob(extension))
    _require(len(files) == 1, f"Expected exactly one {extension} file, found {len(files)}")
    if case == "coordination":
        return _coordination(files[0])
    with ZipFile(files[0]) as bundle:
        manifest = json.loads(bundle.read("manifest.json"))
        hashes = manifest["sha256"]
        _require(len(bundle.namelist()) == len(hashes) + 1 and
                 set(hashes) == set(bundle.namelist()) - {"manifest.json"}, "Incomplete manifest")
        for name, digest in hashes.items():
            _require(sha256(bundle.read(name)).hexdigest() == digest, f"Changed {name}")
        record = json.loads(bundle.read("record.json"))
        params, data, style = record["params"], record["data"], manifest["style"]
        method = {"cell": "crystal_view", "xrd": "multiphase", "sites_wide": "sites", "sites_narrow": "sites"}.get(case, case)
        _require(record["project"] == manifest["project"] and record["id"] == manifest["result"] and
                 record["asset"] == manifest["inputs"][0]["id"] and
                 record["operation"] == manifest["method"] == params["provenance"]["method"] == method and
                 manifest["version"] == (2 if case == "xrd" else 1) and
                 bool(manifest["parent"]) == (case == "xrd"), "Wrong archive or source")
        if case != "xrd":
            _require(manifest["inputs"][0]["name"] == "silicon.cif", "Wrong silicon fixture")
        width = 180 if case in {"cell", "xrd", "sites_wide"} else 70 if case=="sites_narrow" else 85
        dpi = 600 if case == "sites_wide" else 300
        _require(style["width"] == width and style["dpi"] == dpi, "Wrong page width or resolution")
        with Image.open(BytesIO(bundle.read("figure.png"))) as image:
            size = list(image.size)
            _require(size == manifest["rendering"]["png_pixels"] and abs(size[0] - width*dpi/25.4) <= 1,
                     "Wrong PNG size")
            ink = image.convert("L").point(lambda v: 255 if v < 244 else 0).getbbox()
            _require(ink and min(ink[0], ink[1], size[0] - ink[2], size[1] - ink[3]) > 2,
                     "Blank or clipped figure")
        svg = bundle.read("figure.svg").decode("utf8")
        box = ElementTree.fromstring(svg).attrib["viewBox"].split()
        pdf = bundle.read("figure.pdf")
        media = re.search(rb"/MediaBox\s*\[\s*0\s+0\s+([0-9.]+)", pdf)
        _require(pdf.startswith(b"%PDF-") and media and
                 all(abs(float(w) * 25.4/72 - width) < .02 for w in [box[2], media[1]]),
                 "Wrong vector page dimensions")
        tags = re.findall(r"<!-- (.*?) -->", svg)
        _tables(bundle, data["rows"])
        if case == "cell":
            facts = _cell(bundle, data, tags)
        elif method == "sites":
            facts = _sites(data, tags, 6 if case == "sites_narrow" else 4)
            facts.update(_site_geometry(bundle, style, manifest["rendering"]))
        elif case == "simulate":
            facts = _simulate(params, data, tags)
        else:
            facts = _xrd(bundle, params, data, tags, manifest)
        return {"method": method, "version": manifest["version"], "width_mm": width, "pixels": size,
                "rows": len(data["rows"]), "verified_files": len(hashes), **facts}


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("case", choices=sorted(CASES))
    cli.add_argument("chosen", type=Path)
    args = cli.parse_args()
    print(json.dumps(verify(args.case, args.chosen), ensure_ascii=False, allow_nan=False))
