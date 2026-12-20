"""Offline reference check for one fixed public OPUS series. See docs/OPUS序列实测验证.md."""
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import zipfile

DIGEST = "9e1a1be39f017185b76336c5be6fa893d2b6b6dd4b84759f3628ac71ae59571e"
BLOCKS = {"b17": ("ABSORBANCE", 532872), "b18": ("SINGLE BEAM", 1158008)}
FRAMES, POINTS = 95, 1607
SELECT = [94, 0, 1, 93]  # Intentionally different from acquisition order.
AXIS = "cm⁻¹"
# SpectroChemPy importOPUS example, displayed to four significant figures.
CORNERS = {
    0: (.009281, .009549, .03194, .05728),
    1: (.009423, .009198, .03941, .04382),
    93: (.008347, .008503, .01711, .007519),
    94: (.009164, .009174, .02331, .02256),
}
END_SECONDS = {0: 1.265, 1: 7.748, 93: 602.3, 94: 608.8}


def native(raw, block, i):
    """Direct byte slices specific to this SHA; independent of all application readers."""
    start = BLOCKS[block][1] + 6580 * i
    y = struct.unpack_from("<1607f", raw, start)
    info = start + 6428
    first, last, _, _, scale = struct.unpack_from("<5d", raw, info + 72)
    assert scale == 1 and first > last
    srt, ert = struct.unpack_from("<2d", raw, info + 136)
    x = [first + (last - first) * k / (POINTS - 1) for k in range(POINTS)]
    return x, y, srt, ert


def corners(values):
    return tuple(float(format(values[k], ".4g")) for k in (0, 1, -2, -1))


def check_zip(path, raw, block):
    signal = BLOCKS[block][0]
    with zipfile.ZipFile(path) as archive:
        assert sorted(archive.namelist()) == ["series.json", "traces.csv"]
        info = json.loads(archive.read("series.json"))
        assert info["source"]["sha256"] == DIGEST and info["opus_block"] == block
        assert info["selected"] == SELECT and info["order"] == "native" and info["index_base"] == 0
        assert info["points"] == FRAMES * POINTS and len(info["traces"]) == FRAMES
        assert info["time_units"] == {"srt": "s", "ert": "s"}
        with archive.open("traces.csv") as member, io.TextIOWrapper(member, encoding="utf-8-sig") as data:
            rows = csv.DictReader(data)
            for i, t in enumerate(info["traces"]):
                x, y, srt, ert = native(raw, block, i)
                ch = SELECT.index(i) if i in SELECT else None
                assert t["index"] == i and t["run"] == i + 1 and t["selected_channel"] == ch
                assert t["points"] == POINTS and (t["srt"], t["ert"]) == (srt, ert)
                channel = "" if ch is None else str(ch)
                for j in range(POINTS):
                    row = next(rows)
                    assert (int(row["trace_index"]), int(row["point_index"])) == (i, j)
                    assert abs(float(row["x"]) - x[j]) < 1e-9 and float(row["y"]) == y[j], (block, i, j)
                    assert row["signal"] == signal and row["axis"] == AXIS
                    assert row["selected_channel"] == channel and int(row["run"]) == i + 1
                    assert (float(row["srt"]), float(row["ert"]), float(row["csf"])) == (srt, ert, 1)
                    assert float(row["z"]) == ert and row["z_unit"] == "s"
            assert next(rows, None) is None


def area(x, y, lo, hi):
    """Integrate each native descending line segment clipped to the requested window."""
    total = 0.
    for k in range(1, len(x)):
        a, b = max(lo, x[k]), min(hi, x[k - 1])
        if a < b:
            slope = (y[k - 1] - y[k]) / (x[k - 1] - x[k])
            total += (b - a) * (y[k] + ((a + b) / 2 - x[k]) * slope)
    return total


def check_trend(api, db, request, raw):
    options = dict(scope="selected", coordinate="z", metric="area", lo=900, hi=1100,
                   baseline="none", polarity="positive")
    selected = api.series_trend(dict(request, action="preview", options=options))
    assert [(r["frame"], r["channel"], r["segment"]) for r in selected["rows"]] == [
        (1, 2, 1), (2, 3, 1), (94, 4, 2), (95, 1, 2)]
    options = dict(options, scope="all")
    preview = api.series_trend(dict(request, action="preview", options=options))
    assert preview["series_trend"]["valid"] == len(preview["rows"]) == FRAMES
    for i, row in enumerate(preview["rows"]):
        x, y, srt, ert = native(raw, "b17", i)
        assert row["frame"] == row["run"] == i + 1 and row["segment"] == 1
        assert row["channel"] == (SELECT.index(i) + 1 if i in SELECT else None)
        assert row["coordinate"] == row["ert"] == ert and row["srt"] == srt
        assert abs(row["area"] - area(x, y, 900, 1100)) < 1e-10, i
    try:
        api.series_trend(dict(request, action="save", options=options, review_sha256=selected["review_sha256"]))
    except ValueError:
        pass
    else:
        raise AssertionError("Accepted a review for a different frame range")
    saved = api.series_trend(dict(request, action="save", options=options, review_sha256=preview["review_sha256"]))
    record = db.result(request["project"], saved["id"])
    assert record["data"]["rows"] == preview["rows"]
    source = record["params"]["provenance"]["inputs"][0]
    assert source["sha256"] == DIGEST and source["opus"]["id"] == "b17"
    table = api.series_trend(dict(request, action="derive", result=saved["id"]))
    content = db.asset(request["project"], table["asset"])["content"]
    rows = csv.DictReader(io.StringIO(content.decode("utf-8-sig")))
    for row, data in zip(rows, preview["rows"], strict=True):
        assert row["block"] == "b17" and int(row["frame"]) == data["frame"]
        assert float(row["area"]) == data["area"] and float(row["coordinate"]) == data["coordinate"]
    print("95 trend rows, endpoints:", preview["rows"][0]["area"], preview["rows"][-1]["area"])


def verify(path, root):
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == DIGEST, "Reference file SHA-256 mismatch"
    os.environ.update(CRYSTAL_DATA_ROOT=str(root), CRYSTAL_PROJECT_DB=str(root / "check.sqlite3"))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from server import routes_desktop as api
    from workbench import analysis

    db = api.store()
    project = db.create("OPUS assembled reference")["id"]
    preview = api.project_opus(dict(path=str(path), kind="ir"))
    assert preview["sha256"] == DIGEST
    series = {b["id"]: b["series"] for b in preview["blocks"] if b["available"] and b.get("series")}
    assert set(series) == set(BLOCKS)
    ids = set()
    for block, (signal, _) in BLOCKS.items():
        info = series[block]
        assert info["axis"] == AXIS and info["signal"] == signal
        assert info["declared"] == info["count"] == len(info["traces"]) == FRAMES
        assert info["store_table"] == [[1, 95]]
        choice = dict(sha256=DIGEST, block=block, indices=SELECT)
        result = api.project_add(dict(project=project, paths=[str(path)], kind="ir",
                                      opus_selections={str(path): choice}))
        assert not result["errors"] and len(result["added"]) == 1, result["errors"]
        key = result["added"][0]["id"]
        assert key not in ids
        ids.add(key)
        asset = db.asset(project, key)
        assert asset["content"] == raw and asset["mapping"] == dict(opus_block=block, opus_indices=SELECT)
        axis, xs, channels = analysis.read_series(asset)
        assert axis == AXIS and len(xs) == POINTS and len(channels) == len(SELECT)
        for channel, i in enumerate(SELECT):
            x, y, _, _ = native(raw, block, i)
            assert all(abs(a - b) < 1e-9 for a, b in zip(xs, reversed(x), strict=True))
            ys = channels[channel][1]
            assert ys == list(reversed(y)) and analysis.instrument_signal(asset, channel) == signal
            if block == "b17":
                assert corners(xs[::-1]) == (3996, 3994, 900.7, 898.8)
                assert corners(ys[::-1]) == CORNERS[i]
                assert float(format(info["traces"][i]["ert"], ".4g")) == END_SECONDS[i]
        request = dict(project=project, asset=key)
        output = api.project_opus_export(request)
        assert output["traces"] == FRAMES and output["points"] == POINTS * FRAMES
        assert Path(output["path"]).resolve().is_relative_to(root)
        check_zip(output["path"], raw, block)
        print(block, signal, output["traces"], "frames", output["points"], "points")
        if block == "b17":
            check_trend(api, db, request, raw)
    assert path.read_bytes() == raw


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 2:
        raise SystemExit("Run without -O: python3.15 -B tests/verify_opus_series.py <OPUS_assembled_file.0>")
    with tempfile.TemporaryDirectory(dir="flutter_ui/build") as tmp:
        verify(Path(sys.argv[1]).resolve(), Path(tmp).resolve())
