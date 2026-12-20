"""Two synthetic detector channels for the guided sample/reference exercise."""
from hashlib import sha256
import math
import struct

NAMES = ("JASCO-合成样品.jws", "JASCO-合成参考.jrs")
POINTS = 41


def spectra():
    """Generate 700 to 500 nm. Minimum theoretical T is 0.5 at 600 nm."""
    ref = [1000 + i * 20 for i in range(POINTS)]
    sample = [r * (50 + abs(i - 20)) / 100 for i, r in enumerate(ref)]
    for name, tag, mode, data in zip(NAMES, (b"SPECMAN", b"SPECIRM"), (10, 9), (sample, ref), strict=True):
        buf = bytearray(0x740 + 4*POINTS)
        buf[:4] = b"L~S "
        struct.pack_into("<16s", buf, 8, tag)
        struct.pack_into("<16s", buf, 32, b"R2.0.0")
        struct.pack_into("<I3dII", buf, 132, POINTS, 700, 500, -5, 0x10000103, mode)
        struct.pack_into("<I", buf, 200, 4*POINTS)
        struct.pack_into("<32s", buf, 320, b"V-730")
        struct.pack_into("<64s", buf, 384, b"SYNTHETIC PRACTICE ONLY")
        struct.pack_into(f"<{POINTS}f", buf, 0x740, *data)
        yield name, bytes(buf)


def create(store, project):
    ids = [store.import_file(project, name, "uvvis", blob, conditions={
        "instrument": "V-730 合成练习", "intensity_unit": "a.u.", "path_mm": 1,
    })["id"] for name, blob in spectra()]
    return ids[0]


def sources(store, project):
    with store.connect() as db:
        rows = [db.execute("SELECT id FROM assets WHERE project=? AND name=? AND kind='uvvis' AND sha256=?",
                           (project, name, sha256(blob).hexdigest())).fetchone()
                for name, blob in spectra()]
    if not all(rows):
        raise ValueError("缺少本课的合成样品或参考束，请检查教学项目备份。")
    return [r["id"] for r in rows]


def verify(store, context, record):
    from .beam_records import _verified
    if record["operation"] != "beam_correction" or record["asset"] != context["asset"]:
        return False
    params = record["params"]
    sample, reference = context["jasco_assets"]
    expected = dict(mode="fraction", align="exact", confirmed=True, channel=0,
                    reference=dict(asset=reference, channel=0))
    if ({k: v for k, v in params.items() if k != "provenance"} != expected
            or sample != record["asset"]):
        return False
    result = _verified(store, context["project"], record["id"])
    points = result["data"]["beam_points"]
    if (len(points["value"]) != POINTS or any(points["reason"]) or any(points["interpolated"])
            or points["x"] != list(range(500, 701, 5)) or points["dark"] is not None):
        return False
    for i, x in enumerate(points["x"]):
        ref = 1000 + (700 - x) * 4
        ratio = (50 + abs(x - 600) / 5) / 100
        if (points["reference"][i] != ref or not math.isclose(points["sample"][i], ref*ratio, abs_tol=1e-4)
                or not math.isclose(points["value"][i], ratio, abs_tol=1e-7)):
            return False
    return True
