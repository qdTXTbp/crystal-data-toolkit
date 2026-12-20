"""Compare public JASCO spectra against their original Spectra Manager CSV exports."""
import csv
from hashlib import sha256
import io
import json
import math
import os
from pathlib import Path
import sys
import tempfile
from zipfile import ZipFile

# JASCOFiles.jl a4083de88aae576099f67ef8d0e864a0501b59bc, test/runtests.jl:598-632.
# The reference CSVs must be original Git blobs, without text conversion.
DIGESTS = {
    "legacy_raman.jws": "b31926194360921703ed8e55489087b985f5a22a9d7fedd2cb00ba70eb3f6777",
    "legacy_raman_pair.csv": "5f639ea3e31809a3ba904889fa7b8a9dd8be79afe597c265abc9f5eb86dc3f5f",
    "legacy_trans_512.jws": "224bc4875e355764fff3ec525447b9666216a9ffe7e4a1e4a552d133f852f45d",
    "legacy_trans_512_pair.csv": "d123e9618e88a086d8fc37a2a29a8076af189f70680f109e6bbf0a93fd2c5642",
}


def reference(raw, kind, signal, points):
    """Extract the vendor's ASCII numeric table without invoking any project reader."""
    lines = raw.splitlines()
    start = lines.index(b"XYDATA")
    fields = {key: value.strip() for key, sep, value in (r.partition(b",") for r in lines[:start])
              if sep and key in (b"XUNITS", b"YUNITS", b"DATA TYPE", b"NPOINTS")}
    assert fields[b"XUNITS"] == b"1/CM" and fields[b"YUNITS"] == signal.encode("ascii")
    assert fields[b"DATA TYPE"] == (b"RAMAN SPECTRUM" if kind == "raman" else b"INFRARED SPECTRUM")
    assert int(fields[b"NPOINTS"]) == points
    rows = [row.split(b",") for row in lines[start + 1:start + 1 + points]]
    assert len(rows) == points
    return [float(x) for x, _ in rows], [float(y) for _, y in rows]


def check_axis(label, kind):
    name = label.upper().replace(" ", "").replace("_", "")
    shift = "RAMANSHIFT" in name or "拉曼位移" in name
    wavenumber = any(u in name for u in ("1/CM", "CM-1", "CM⁻¹", "CM^-1", "WAVENUMBER", "波数"))
    assert shift if kind == "raman" else (wavenumber and not shift), (kind, label)


def compare(kind, x, y, ref_x, ref_y):
    x_tol, y_tol = (1e-3, 1e-2) if kind == "raman" else (5e-3, 1e-6)
    dx = max(abs(a - b) for a, b in zip(x, ref_x, strict=True))
    dy = max(abs(a - b) for a, b in zip(y, ref_y, strict=True))
    print(f"{kind}: {len(x)} points, max |dx|={dx:.10g}, max |dy|={dy:.10g}")
    assert dx < x_tol, (kind, "x", dx, x_tol)
    for i, (a, b) in enumerate(zip(y, ref_y, strict=True)):
        assert math.isclose(a, b, abs_tol=y_tol, rel_tol=1e-4), (kind, "y", i + 1, a, b)


def check_exchange(path, analysis, kind, signal, digest, x, y):
    with ZipFile(path) as archive:
        assert sorted(archive.namelist()) == ["channel_1.jdx", "points.csv", "signals.json"]
        manifest = json.loads(archive.read("signals.json"))
        assert manifest["source"]["sha256"] == digest
        assert manifest["points"] == len(x) and manifest["order"] == "native"
        check_axis(manifest["axis"], kind)
        assert [item["signal"] for item in manifest["channels"]] == [signal]
        for name in ("points.csv", "channel_1.jdx"):
            assert sha256(archive.read(name)).hexdigest() == manifest["sha256"][name]
        rows = csv.DictReader(io.StringIO(archive.read("points.csv").decode("utf-8-sig")))
        for i, (row, a, b) in enumerate(zip(rows, x, y, strict=True), 1):
            assert int(row["point_index"]) == i
            assert float(row["x"]) == a and float(row["channel_1"]) == b, (kind, i)
        jdx = archive.read("channel_1.jdx")
        if kind == "raman":
            assert b"##XYPOINTS=(XY..XY)" in jdx
        asset = dict(kind=kind, suffix=".jdx", content=jdx)
        _, restored_x, ((_, restored_y),) = analysis.read_series(asset)
        assert analysis.instrument_signal(asset, 0) == signal
        assert max(abs(a - b) for a, b in zip(restored_x, x, strict=True)) < 1e-9
        assert restored_y == y


def verify(folder, root):
    files = {name: (folder / name).read_bytes() for name in DIGESTS}
    for name, raw in files.items():
        assert sha256(raw).hexdigest() == DIGESTS[name], f"Reference SHA-256 mismatch: {name}"
    os.environ.update(CRYSTAL_DATA_ROOT=str(root), CRYSTAL_PROJECT_DB=str(root / "check.sqlite3"))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from server import routes_desktop as api
    from workbench import analysis

    db = api.store()
    project = db.create("JASCO paired reference spectra")["id"]
    for stem, kind, signal, points in (
        ("legacy_raman", "raman", "INTENSITY", 1024),
        ("legacy_trans_512", "ir", "TRANSMITTANCE", 7573),
    ):
        binary, paired = stem + ".jws", stem + "_pair.csv"
        ref_x, ref_y = reference(files[paired], kind, signal, points)
        added = api.project_add(dict(project=project, kind=kind, paths=[str(folder / binary)]))
        assert not added["errors"] and len(added["added"]) == 1, added["errors"]
        key = added["added"][0]["id"]
        asset = db.asset(project, key)
        assert asset["content"] == files[binary]
        axis, x, ((_, y),) = analysis.read_series(asset)
        compare(kind, x, y, ref_x, ref_y)
        check_axis(axis, kind)
        meta = json.loads(asset["metadata"])
        check_axis(meta["source_axis"], kind)
        assert analysis.instrument_signal(asset, 0) == signal
        assert meta["jws"]["signals"][0]["signal"] == signal
        output = api.project_jws_export(dict(project=project, asset=key))
        assert output["points"] == points and output["channels"] == 1
        assert Path(output["path"]).resolve().is_relative_to(root)
        check_exchange(output["path"], analysis, kind, signal, DIGESTS[binary], x, y)
        print(stem, signal, "project + CSV + JCAMP-DX verified")
    assert all((folder / name).read_bytes() == raw for name, raw in files.items())


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 2:
        raise SystemExit("Run without -O: python3.15 -B tests/verify_jws_reference.py <sample folder>")
    with tempfile.TemporaryDirectory(dir="flutter_ui/build") as tmp:
        verify(Path(sys.argv[1]).resolve(), Path(tmp).resolve())
