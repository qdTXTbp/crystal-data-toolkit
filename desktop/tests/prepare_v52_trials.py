"""Reproduce an optional, offline, human-review kit using synthetic fixtures only."""
import argparse
import base64
import codecs
import csv
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
DEMO = DOCS / "示例工程"
OUT = ROOT.parent / "_desktop_build"
NAME = "Crystal-v5.2.0-trial.zip"
ASSETS = {
    "合成拉曼.csv": "21a820c429b1548f4682b2db36bfe1ca3630898a46dc2f52795731ecd78a7820",
    "教学晶胞.cif": "fc763990a525b8655d76a2abb786f06f67dfe6d0ddc103c5a2de1b981c273538",
    "合成偏移谱.csv": "2f379787405bf1b86af02e6266d540cb14bc3d84fe0729acd480aca516f9492c",
}


def approved(path):
    if not path.is_file() or path.resolve() != path or path.stat().st_size > 2_000_000:
        raise ValueError(f"Unexpected teaching source {path.name}")
    return path.read_bytes()


def digest(raw):
    return sha256(raw).hexdigest()


def fixture_files():
    from observe52_crystal import CIF
    from workbench.tutorial import scale_target

    packed = approved(DEMO / "科研工作台-合成示例-v50-8.crystalproject")
    if digest(packed) != "d725490bb2ed30abe0139c6dbd523b8d10f9150c3641308f479d945242282341":
        raise ValueError("Changed teaching project")
    with ZipFile(BytesIO(packed)) as z:
        assets = [json.loads(line) for line in z.read("assets.jsonl").splitlines()]
    rows = {x["name"]: base64.b64decode(x["content"], validate=True)
            for x in assets if x["name"] in ASSETS}
    if {name: digest(data) for name, data in rows.items()} != ASSETS:
        raise ValueError("Changed reference assets")
    rows["demo.csv"] = approved(ROOT / "示例数据" / "demo.csv")
    rows["JCAMP-三谱块.jdx"] = approved(DEMO / "JCAMP-三谱块.jdx")
    rows["选点参考.cif"] = CIF
    for name, expected in (
        ("demo.csv", "7b846cb168b582a7bda76e4aea1df7d0d643d645656c0b2c81feb44367df0929"),
        ("JCAMP-三谱块.jdx", "8b4022d718b9621550e197c469914c739ee9abcde57c43b2fd379185b2d53ce3"),
        ("选点参考.cif", "95c7c8ef5b78a3ca2d0a627d4bd8e4caf56fa850ec4297c4b96426e7e2e34c4c"),
    ):
        if digest(rows[name].replace(b"\r\n", b"\n")) != expected and digest(rows[name]) != expected:
            raise ValueError(f"Changed teaching fixture {name}")
    rows["合成标尺.png"] = rows["同图复核.png"] = scale_target()
    return rows


def verify(rows):
    from PIL import Image
    from workbench import jcamp_codec as codec

    def series(key):
        r = csv.reader(rows[key].decode("utf-8-sig").splitlines())
        next(r)
        return [(float(x), float(y)) for x, y in r]

    a, b, c = map(series, ("合成拉曼.csv", "demo.csv", "合成偏移谱.csv"))
    assert len(a) == 801 and max(a, key=lambda p: p[1])[0] == 464
    assert sum(437.5 <= x <= 485 for x, _ in a) == 96
    assert len(b) == 600 and b[0] == (200, 100) and b[-1] == (1098.5, 104.48)
    selected = [(x, y) for x, y in b if 408.5 <= x <= 489.5]
    assert len(selected) == 55 and selected[0] == (408.5, 221.77) and selected[-1] == (489.5, 238.86)
    assert max(selected, key=lambda p: p[1]) == (449, 485.42)
    assert c[0][0] == 5.08 and c[-1][0] == 90.08 and max(c, key=lambda p: p[1])[0] == 28.52
    nodes = codec.blocks(rows["JCAMP-三谱块.jdx"].decode())
    x, y, _, warnings = codec.decode(nodes[1], 150000)
    assert not warnings and x == list(range(1200, 1079, -10)) and (y[0], y[-1]) == (.1, .06)
    with Image.open(BytesIO(rows["合成标尺.png"])) as img:
        assert img.size == (600, 400) and all(img.getpixel((x, 340)) == (255, 255, 255) for x in (100, 300))
        assert all(img.getpixel((x, 130)) == (255, 204, 94) for x in (150, 390))
    assert len(rows) == 8


def package():
    rows = fixture_files()
    verify(rows)
    files = {"数据/" + name: raw for name, raw in rows.items()}
    files["先读我.txt"] = codecs.BOM_UTF8 + approved(DOCS / "试用材料-v5.2.0.md")
    files["试用记录-v5.2.0.html"] = approved(DOCS / "试用记录-v5.2.0.html")
    files["SHA256SUMS.txt"] = "".join(
        f"{digest(raw)}  {name}\n" for name, raw in sorted(files.items())
    ).encode()
    buf = BytesIO()
    with ZipFile(buf, "w") as archive:
        for name, raw in sorted(files.items()):
            info = ZipInfo("Crystal-v5.2.0-trial/" + name, date_time=(2026, 12, 26, 0, 0, 0))
            archive.writestr(info, raw, compress_type=ZIP_DEFLATED, compresslevel=6)
    with ZipFile(buf) as archive:
        assert len(archive.filelist) == len(files) and not archive.testzip()
        for name, raw in files.items():
            assert archive.read("Crystal-v5.2.0-trial/" + name) == raw
    return buf.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Write only to a new standalone review ZIP")
    args = parser.parse_args()
    if Path.cwd().resolve() != ROOT or not __debug__:
        raise RuntimeError("Run without optimization from the desktop source folder")
    sys.path.insert(0, str(ROOT))
    raw = package()
    print("PASS 8 synthetic inputs, 8 tasks and CRC", len(raw), digest(raw))
    if args.write:
        if OUT.resolve() != OUT:
            raise ValueError("Unexpected redirected output folder")
        OUT.mkdir(exist_ok=True)
        with (OUT / NAME).open("xb") as f:
            f.write(raw)
        print(OUT / NAME)
