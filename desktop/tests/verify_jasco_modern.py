"""Offline checks of public JASCO SPECMAN and SPECIRM measurements. No network or hardware."""
import csv
from hashlib import sha256
import io
import json
import math
import os
from pathlib import Path
import struct
import sys
import tempfile
from zipfile import ZipFile

# Pinned JASCOFiles.jl Git blobs, a4083de88aae576099f67ef8d0e864a0501b59bc/test/data.
DIGESTS = {
    "ftir_test.jws": "801f033427ffef874f665740ae826f75dda71a9fe6c4484349ec55c540115339",
    "uvvis_abs.jrs": "40068e6596c0d5187cb3755505b2371429e2eb76d2b0681f39ca9a3fadba43df",
    "uvvis_abs.jws": "10d06c17157057b7759eddbb752c13016e91681fc639a622e64b5545734f35bc",
    "uvvis_abs.txt": "5a13d45a1c0d373eba541430713cd38ae23e9f2f3e0c969ead761c92bada7dad",
    "uvvis_refl.jws": "9d27ef7acd1436532fdd1de95fd76ad69a8c4187c9a9b600afee9ac88407555c",
    "uvvis_sb_ref.jws": "a03a6b15c45c91f189bb388572abe024eb9d61efa3823f941536db27d57ce3aa",
    "uvvis_sb_sample.jws": "b13979f027785db4a575ff843ff398f329da34e79d0862e4f8cd7ca931ae899f",
    "uvvis_trans.jws": "1a57e1bc5a789535253e679b1e274b97351f8c579b67eb13185d76076fbb6cbf",
}
CASES = {
    "ftir_test.jws": (12447, 3, "ABSORBANCE"),
    "uvvis_abs.jws": (61, 3, "ABSORBANCE"),
    "uvvis_abs.jrs": (61, 3, "ABSORBANCE"),
    "uvvis_trans.jws": (61, 0, "TRANSMITTANCE"),
    "uvvis_sb_ref.jws": (21, 9, "INTENSITY"),
    "uvvis_sb_sample.jws": (21, 10, "INTENSITY"),
}


def native(raw, name, n, code, text):
    """Independent expectations for these fixed blobs. Do not infer labels from the application."""
    assert raw[:4] == b"L~S " and struct.unpack_from("<I", raw, 0xC8)[0] == n * 4
    count, first, last, step, xcode, ycode = struct.unpack_from("<I3dII", raw, 0x84)
    assert (count, ycode) == (n, code)
    y = list(struct.unpack_from(f"<{n}f", raw, len(raw) - 4 * n))
    if name == "ftir_test.jws":
        assert xcode == 0x10000100
        assert round(first, 4) == 999.9101 and round(last, 3) == 7000.335
        assert float(format(y[0], ".3g")) == .0188
    else:
        assert xcode == 0x10000103
        assert (first, last, step) == (700, 600 if n == 21 else 400, -5)
        if code == 0:
            assert min(y) > 90
    x = [first + (last - first) * i / (n - 1) for i in range(n)]
    if name.startswith("uvvis_abs."):
        assert float(format(y[0], ".4g")) == -6.388e-5
        # JASCOFiles.jl test/runtests.jl:436-463 pairs both containers to this text.
        lines = text.splitlines()
        assert b"XUNITS\tNANOMETERS" in lines and b"YUNITS\tABSORBANCE" in lines
        assert b"NPOINTS\t61" in lines
        start = lines.index(b"XYDATA") + 1
        pairs = [line.split(b"\t") for line in lines[start:start+n]]
        dx = max(abs(a - float(r[0])) for a, r in zip(x, pairs, strict=True))
        dy = max(abs(b - float(r[1])) for b, r in zip(y, pairs, strict=True))
        assert dx == 0
        assert all(math.isclose(b, float(r[1]), abs_tol=1e-6, rel_tol=1e-4)
                   for b, r in zip(y, pairs, strict=True))
        print(name, f"paired TXT max |dy| = {dy:.10g}")
    return x, y


def same_grid(xs, expected):
    assert max(abs(x - a) for x, a in zip(xs, expected, strict=True)) < 1e-9


def check_exchange(analysis, path, name, kind, axis, x, y):
    n, code, signal = CASES[name]
    with ZipFile(path) as archive:
        assert sorted(archive.namelist()) == ["channel_1.jdx", "points.csv", "signals.json"]
        meta = json.loads(archive.read("signals.json"))
        assert meta["source"]["sha256"] == DIGESTS[name] and meta["order"] == "native"
        assert meta["points"] == n and meta["axis"] == axis
        assert [(row["code"], row["signal"]) for row in meta["channels"]] == [(code, signal)]
        for file in ("points.csv", "channel_1.jdx"):
            assert sha256(archive.read(file)).hexdigest() == meta["sha256"][file]
        rows = csv.DictReader(io.StringIO(archive.read("points.csv").decode("utf-8-sig")))
        for i, (row, a, b) in enumerate(zip(rows, x, y, strict=True), 1):
            assert int(row["point_index"]) == i and abs(float(row["x"]) - a) < 1e-9
            assert float(row["channel_1"]) == b, (name, i)
        jdx = dict(kind=kind, suffix=".jdx", content=archive.read("channel_1.jdx"))
        assert analysis.instrument_axis(jdx) == ("1/CM" if kind == "ir" else "NM")
        assert analysis.instrument_signal(jdx, 0) == signal
        _, rx, ((_, ry),) = analysis.read_series(jdx)
        same_grid(rx, x if kind == "ir" else x[::-1])
        assert ry == (y if kind == "ir" else y[::-1])


def verify(folder, root):
    files = {name: (folder / name).read_bytes() for name in DIGESTS}
    for name, raw in files.items():
        assert sha256(raw).hexdigest() == DIGESTS[name], f"Reference SHA-256 mismatch: {name}"
    os.environ.update(CRYSTAL_DATA_ROOT=str(root), CRYSTAL_PROJECT_DB=str(root / "check.sqlite3"))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from server import routes_desktop as api
    from workbench import analysis

    db = api.store()
    project = db.create("JASCO flat file reference")["id"]
    assets, readings = set(), {}
    for name, (n, code, signal) in CASES.items():
        raw = files[name]
        ir = name == "ftir_test.jws"
        kind = "ir" if ir else "uvvis"
        axis = "WAVENUMBER" if ir else "WAVELENGTH"
        container = "SPECIRM" if name.endswith(".jrs") else "SPECMAN"
        x, y = native(raw, name, n, code, files["uvvis_abs.txt"])
        result = api.project_add(dict(project=project, kind=kind, paths=[str(folder / name)]))
        assert not result["errors"] and len(result["added"]) == 1, result["errors"]
        key = result["added"][0]["id"]
        assert key not in assets
        assets.add(key)
        asset = db.asset(project, key)
        assert asset["content"] == raw
        header = json.loads(asset["metadata"])["jws"]
        assert header["container"] == container and header["axis"] == axis
        assert header["instrument"] == ("FT/IR-4600typeA" if ir else "V-730")
        assert [(row["code"], row["signal"]) for row in header["signals"]] == [(code, signal)]
        assert analysis.instrument_signal(asset, 0) == signal
        _, xs, ((_, ys),) = analysis.read_series(asset)
        same_grid(xs, x if ir else x[::-1])
        assert ys == (y if ir else y[::-1])
        readings[name] = xs, ys
        output = api.project_jws_export(dict(project=project, asset=key))
        assert output["points"] == n and output["channels"] == 1
        assert Path(output["path"]).resolve().is_relative_to(root)
        check_exchange(analysis, output["path"], name, kind, axis, x, y)
        print(name, container, signal, n, "project + native CSV + JCAMP-DX verified")
    assert readings["uvvis_abs.jrs"] == readings["uvvis_abs.jws"]

    # The public reflectance file has mutually incompatible N, endpoints and step.
    bad = "uvvis_refl.jws"
    assert struct.unpack_from("<I3d", files[bad], 0x84) == (11, 700, 400, -5)
    result = api.project_add(dict(project=project, kind="uvvis", paths=[str(folder / bad)]))
    assert not result["added"] and len(result["errors"]) == 1
    assert all(term in result["errors"][0] for term in ("步长", "坐标")), result["errors"]
    assert all((folder / name).read_bytes() == raw for name, raw in files.items())
    print(bad, "inconsistent coordinate/step rejected")


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 2:
        raise SystemExit("Run without -O: python3.15 -B tests/verify_jasco_modern.py <sample folder>")
    with tempfile.TemporaryDirectory(dir="flutter_ui/build") as tmp:
        verify(Path(sys.argv[1]).resolve(), Path(tmp).resolve())
