"""Read only the synthetic libraries and files produced by observe52.py.

The observation run surfaces differences, including known 5.1.0 defects. Use
--strict to fail on recorded range/rendering issues as well as bad artifacts.
"""
from collections import Counter
from contextlib import closing
import csv
import hashlib
import json
from math import dist, isclose
import sqlite3
from xml.etree import ElementTree
from zipfile import ZipFile

from observe52_cases import CSV, JDX
from observe52_native import inspect_peaks


def check(ok, why):
    if not ok:
        raise AssertionError(why)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def csv_points(raw):
    rows = csv.reader(raw.decode("utf-8-sig").splitlines())
    check(next(rows) == ["Raman shift", "Intensity"], "Wrong CSV columns")
    return [(float(x), float(y)) for x, y in rows]


def svg_points(raw, full, selected):
    """Check both coordinates, including intensity. The teaching plot is linear."""
    tree = ElementTree.fromstring(raw)
    line, = tree.findall(".//{*}polyline")
    points = [tuple(map(float, pair.split(","))) for pair in line.attrib["points"].split()]
    source = full if len(points) == len(full) else selected
    check(len(points) == len(source), "SVG point count differs from full and selected curves")
    residuals = []
    # Fit the two scales independently, since direct/workbench margins differ.
    for axis in (0, 1):
        xs = [pair[axis] for pair in source]
        ys = [pair[axis] for pair in points]
        x0, y0 = sum(xs) / len(xs), sum(ys) / len(ys)
        slope = sum((x - x0) * (y - y0) for x, y in zip(xs, ys)) / sum((x - x0)**2 for x in xs)
        error = max(abs((x - x0) * slope + y0 - y) for x, y in zip(xs, ys))
        check((slope > 0 if axis == 0 else slope < 0) and error < .011, "Unexpected SVG geometry")
        residuals.append(round(error, 6))
    return dict(points=len(points), data_limits=[source[0][0], source[-1][0]],
                max_svg_errors=residuals, sha256=sha(raw))


def export_rows(folder, events, full, selected, limits):
    files = {}
    for event in events:
        if "exported" not in event:
            continue
        path, = (folder / "store").rglob(event["exported"])
        raw = path.read_bytes()
        key = ("studio_" if event["api"] == "/api/chart/export" else "direct_") + event["fmt"]
        if event["fmt"] == "csv":
            check(csv_points(raw) == selected, "CSV differs from selected original rows")
            facts = dict(sha256=sha(raw), points=len(selected))
        else:
            facts = svg_points(raw, full, selected)
        window = [float(event[k]) for k in ("xmin", "xmax")] if "xmin" in event else None
        facts.update(request=window, selection_matches=window == limits and facts["points"] == len(selected))
        files[key] = facts
    check(set(files) == {"direct_csv", "direct_svg", "studio_svg"}, "Missing exported files")
    return files


def publication(db, folder, events, rows):
    row = rows["fit"]
    params, data = json.loads(row["params"]), json.loads(row["data"])
    x = data["series"][0]["x"]
    check(len(x) == 96 and x == [437.5 + i * .5 for i in range(96)] and
          [x[0], x[-1]] == [params["lo"], params["hi"]], "Fit range changed")
    center = data["rows"][0]["center"]
    check(len(data["rows"]) == 1 and abs(center - 464) < .2, "Unexpected fitted peak")
    out, = db.execute("SELECT outputs.* FROM outputs JOIN output_results "
                      "ON outputs.id=output_results.output WHERE output_results.result=?", (row["id"],))
    zip_path, = (folder / "store").rglob(out["filename"])
    check(sha(zip_path.read_bytes()) == out["sha256"], "Publication hash mismatch")
    with ZipFile(zip_path) as bundle:
        manifest = json.loads(bundle.read("manifest.json"))
        record = json.loads(bundle.read("record.json"))
        check(record["id"] == row["id"] == manifest["result"] and
              record["params"] == params and record["data"] == data and
              manifest["inputs"] == params["provenance"]["inputs"] and
              manifest["version"] == params["provenance"]["version"], "Publication lineage")
        members = manifest["sha256"]
        check(set(members) == set(bundle.namelist()) - {"manifest.json"} and
              all(sha(bundle.read(k)) == v for k, v in members.items()), "Bad publication members")
        csv_row, = csv.DictReader(bundle.read("table.csv").decode("utf-8-sig").splitlines())
        check(isclose(float(csv_row["center"]), center), "Exported peak differs")
    check(any(e.get("status") == "verified" and e.get("output") == out["id"] and
              e.get("result") == row["id"] for e in events), "Wrong output verified")
    opened = [e for e in events if e.get("api") == "/api/desktop/project/result"][-1]
    check(opened["result"] == opened["returned"] == row["id"], "History opened a different fit")
    return dict(result=row["id"], source=row["asset"], parent=manifest["parent"],
                version=manifest["version"], limits=[x[0], x[-1]], points=len(x), center=center,
                output=out["id"], sha256=out["sha256"], verified_members=len(members),
                reopened=opened["returned"])


def traces(folder, events):
    starts = [e for e in events if "start" in e]
    frames = [e for e in events if "frame" in e]
    check([e["start"] for e in starts] == [e["frame"] for e in frames] and
          len(frames) == int((folder / "complete").read_text()) and
          all(e["matched"] for e in frames), "Missing frame or expected label")
    report = dict(frames=len(frames), actions=dict(Counter(e["action"][0] for e in starts)),
                  elapsed_ms=frames[-1]["ms"], alerts=[])
    for e in events:
        if "framework_issue" in e:
            report["alerts"].append(f'{starts[e["step"]-1]["start"]}: {e["framework_issue"]}')
        if "error" in e:
            report["alerts"].append(str(e.get("api")) + ": " + e["error"])
    return report


def inspect(folder, dist_folder):
    events = [json.loads(line) for line in (folder / "events.jsonl").read_text("utf8").splitlines()]
    report = traces(folder, events)
    name = folder.name
    if name == "display":
        report["sizes"] = {e["frame"]: e["hittable"] for e in events if "hittable" in e}
        check(len(report["sizes"]) == 12, "Incomplete display matrix")
        return report

    if name == "empty":
        report["peaks"] = inspect_peaks(folder / "store")
        return report
    path, = (folder / "store/恢复副本").glob("*/项目/projects.sqlite3")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        assets = {r["id"]: r for r in db.execute("SELECT * FROM assets")}
        check(all(sha(a["content"]) == a["sha256"] for a in assets.values()), "Bad source digest")
        report["checked_assets"] = len(assets)
        # The pinned 4-project teaching archive has exactly thirteen existing results.
        rows = {r["operation"]: r for r in db.execute(
            "SELECT * FROM results ORDER BY rowid LIMIT -1 OFFSET 13")}
        for row in rows.values():
            for entry in json.loads(row["params"])["provenance"]["inputs"]:
                check(assets[entry["id"]]["sha256"] == entry["sha256"], "Bad source lineage")
        if name == "raman":
            report["fit"] = publication(db, folder, events, rows)
            peaks = rows["peaks"]
            params = json.loads(peaks["params"])
            xs = [item["x"] for item in json.loads(peaks["data"])["rows"]]
            check(xs == [464, 608] and params["provenance"]["parent"] == rows["preprocess"]["id"]
                  and params["preparation"]["baseline"] == "linear", "Bad preprocessing lineage")
            report["peaks"] = dict(x=xs, parent=rows["preprocess"]["id"], result=peaks["id"])
        elif name == "crystal":
            phase = rows["multiphase"]
            measured = json.loads(phase["data"])["rows"]
            inputs = json.loads(phase["params"])["provenance"]["inputs"]
            names = [v["name"] for v in inputs]
            check(names == ["合成偏移谱.csv", "教学晶胞.cif"] and len(measured) == 6,
                  "Wrong XRD source or reference")
            label, = (s for s in (folder / "08-dihedral.txt").read_text("utf8").splitlines()
                      if "二面角" in s and "距离" in s)
            check("2.352 Å" in label and label.count("144.74°") == 2, "CIF display values differ")
            report["crystal"] = dict(display=label.split(" ", 1)[1], inputs=names,
                                     offsets=[v["实测 − 预测 (°)"] for v in measured])
        elif name == "micro":
            photo = rows["microscopy"]
            params = json.loads(photo["params"])
            calibration = params["calibration"]
            length, area = json.loads(photo["data"])["rows"]
            pixels = dist(*calibration["points"])
            check(calibration["unit"] == "μm" and calibration["length"] == 100 and
                  len(params["items"][1]["points"]) == 4 and length["单位"] == "μm" and
                  area["单位"] == "μm²" and isclose(length["数值"], 120) and
                  isclose(area["数值"], 7200), "Unexpected length, polygon or scale")
            report["microscopy"] = dict(photo_sha256=params["photo_sha256"], pixels=pixels,
                                        length_um=length["数值"], polygon_um2=area["数值"])
        elif name in ("range", "spectra"):
            demo = (dist_folder / CSV).read_bytes()
            full = csv_points(demo)
            event = next(e for e in events if e.get("api") == "/api/peaks" and e.get("window"))
            limits = event["window"]
            selected = [pt for pt in full if limits[0] <= pt[0] <= limits[1]]
            check(len(full) == 600 and len(selected) == 55 and event["centers"] == [449],
                  "Unexpected active series, peak or interval")
            report["selection"] = dict(sha256=sha(demo), window=limits, points=len(selected),
                                       limits=[selected[0][0], selected[-1][0]], x=event["centers"])
            if name == "range":
                fit, = (e for e in events if e.get("api") == "/api/fit")
                check(fit["window"] == limits and fit["points"] == len(selected) and
                      abs(fit["centers"][0] - 450) < .5, "Selected fit differs")
                report["fit"] = fit
                return report
            jcamp, = (a for a in assets.values() if a["kind"] == "ir")
            meta = json.loads(jcamp["metadata"])["jcamp"]
            check(meta["id"] == "b2" and meta["points"] == 13 and
                  jcamp["content"] == (dist_folder / JDX).read_bytes(), "JCAMP source mismatch")
            report["jcamp"] = {k: meta[k] for k in ["id", "title", "points", "first", "last", "sha256"]}
            contrast = rows["contrast"]
            params, data = json.loads(contrast["params"]), json.loads(contrast["data"])
            curves = [a for a in assets.values() if a["kind"] == "raman"]
            items = [assets[item["id"]] for item in params["items"]]
            check(len(curves) == 3 and len(items) == len(data["series"]) == 2
                  and items[0]["project"] != items[1]["project"] and items[0]["content"] == demo
                  and items[1]["name"] == "合成拉曼.csv", "Unexpected 2-of-3 contrast")
            report["contrast"] = dict(included=[item["id"] for item in items],
                                      excluded=[a["id"] for a in curves if a not in items],
                                      peaks=[v["峰顶横坐标"] for v in data["rows"]],
                                      normalize=params["normalize"], warnings=data["warnings"])
            report["exports"] = export_rows(folder, events, full, selected, limits)
            for key, value in report["exports"].items():
                if not value["selection_matches"]:
                    report["alerts"].append(f"{key}: expected {len(selected)}, got {value['points']}")
            report["new_project_outputs"] = db.execute("SELECT count(*) FROM outputs").fetchone()[0] - 3
    return report


def studio(folder):
    """Follow the real HTTP response from review to archive and both output copies."""
    events = [json.loads(line) for line in (folder / "events.jsonl").read_text("utf8").splitlines()]
    report = traces(folder, events)
    path = folder / "store/项目/projects.sqlite3"
    report["peaks"] = inspect_peaks(folder / "store")
    archive_id, parent = report["peaks"]["peaks"], report["peaks"]["prepared"]
    calls = [e for e in events if e.get("api") == "/api/desktop/spectroscopy/workspace"]
    reviews = {e["operation"]: e["review_sha256"] for e in calls if e["action"] == "preview"}
    saved, = (e for e in calls if e["action"] == "archive")
    exports = {e["format"]: e for e in calls if e["action"] == "export"}
    check(set(exports) == {"csv", "svg"} and saved["result"] == archive_id and
          saved["source"]["parent"] == parent and saved["review_sha256"] == reviews["peaks"] and
          all(e["range"] == [300, 700] and e["points"] == 801 for e in calls),
          "Different result, upstream record, review or sample range")
    check(any(e.get("result") == archive_id and e["action"] == "restore" for e in calls),
          "Archive not restored")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        prep, peak = db.execute("SELECT * FROM results WHERE id IN (?,?) ORDER BY rowid", (parent, archive_id))
        for row in (prep, peak):
            params = json.loads(row["params"])
            check(reviews[row["operation"]] == params["workspace"]["review_sha256"] and
                  sha(row["data"].encode()) == params["provenance"]["output_sha256"],
                  "Review or archived payload digest changed")
        source = json.loads(peak["data"])["series"][0]
        points = list(zip(source["x"], source["y"], strict=True))
        check(len(points) == 801, "Expected entire teaching spectrum")
        output_ids = set()
        report["exports"] = {}
        for fmt, reply in exports.items():
            file = folder / "chosen" / ("Raman." + fmt)
            payload = file.read_bytes()
            out, = db.execute("SELECT * FROM outputs WHERE id=?", (reply["output"],))
            linked = {row["result"] for row in db.execute(
                "SELECT result FROM output_results WHERE output=?", (out["id"],))}
            internal = folder / "store/分析结果" / out["filename"]
            check(sha(payload) == out["sha256"] == reply["sha256"] and internal.read_bytes() == payload and
                  linked == {parent, archive_id} and reply["result"] == archive_id and
                  reply["output_sha256"] == saved["output_sha256"] == params["provenance"]["output_sha256"],
                  "Export bytes or links differ")
            if fmt == "csv":
                table = list(csv.reader(payload.decode("utf-8-sig").splitlines()))
                values = [(float(x), float(y)) for x, y, note in table[1:]]
                meta = csv_meta = json.loads(table[1][-1])
            else:
                tree = ElementTree.fromstring(payload)
                meta = svg_meta = json.loads(tree.find(".//{*}metadata").text)
                line, = tree.findall(".//{*}polyline")
                values = [tuple(map(float, pair.split(","))) for pair in line.attrib["points"].split()]
            check(values == points and meta["source"] == params["workspace"]["source"] and
                  meta["output_sha256"] == saved["output_sha256"] and meta["result"] == archive_id and
                  meta["version"] == 2 and meta["sampled_range"] == [300, 700] and meta["points"] == 801 and
                  meta["peak_positions"] == [464, 608], "Inconsistent metadata or numerical vertices")
            options = {k: params[k] for k in ("baseline", "distance", "threshold")}
            short = sha(json.dumps(options, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode())
            check(meta["params_sha256"] == params["workspace"]["params_sha256"] == reply["params_sha256"]
                  and meta["options_sha256"] == short == reply["options_sha256"],
                  "Export parameter or UI option digest changed")
            output_ids.add(out["id"])
            report["exports"][fmt] = dict(id=out["id"], sha256=sha(payload), points=len(values))
        check(csv_meta == svg_meta, "CSV/SVG metadata differs")
        report["options_sha256"] = csv_meta["options_sha256"]
        report["export_params_sha256"] = csv_meta["params_sha256"]
        report["archive_params_sha256"] = params["workspace"]["params_sha256"]
        report["version"] = saved["version"]
        report["output_sha256"] = saved["output_sha256"]
    check(any(e.get("status") == "verified" and e.get("output") in output_ids for e in events) and
          any(e.get("returned") == archive_id and e["step"] > 16 for e in events), "History trace failed")
    return report
