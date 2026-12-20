"""Offline calibration exercise. No measured data or vendor software needed."""
from hashlib import sha256

from .store import input_record

# Distinct standards, control, blank and unknown. All six measurements are synthetic.
_SAMPLES = (
    ("空白", "blank", None, 4),
    ("标准1", "standard", 1, 9),
    ("标准3", "standard", 3, 15),
    ("标准6", "standard", 6, 24),
    ("质控4", "qc", 4, 18),
    ("未知", "unknown", None, 21),
)


def _csv(height):
    values = ["Raman shift (cm-1),counts"]
    for i in range(9):
        response = 10 + i / 2 + height * (1 - abs(i - 4) / 4)
        values.append(f"{460 + i},{response:g}")
    return "\n".join(values).encode()


def _filename(title):
    return "定量练习-" + title + ".csv"


def create(store, project):
    for title, _, _, height in _SAMPLES:
        item = store.import_file(project, _filename(title), "raman", _csv(height),
                                 conditions=dict(laser_nm=532, integration_s=1, instrument="合成教学",
                                                 intensity_unit="counts", power_mw=1))
        if title == "未知":
            return item["id"]


def sources(store, project):
    expected = {(_filename(title), sha256(_csv(h)).hexdigest()): role for title, role, _, h in _SAMPLES}
    with store.connect() as db:
        records = db.execute("SELECT id,name,sha256 FROM assets WHERE kind='raman' AND project=?",
                             (project,)).fetchall()
    index = {(row["name"], row["sha256"]): row["id"] for row in records}
    if not expected.keys() <= index.keys():
        raise ValueError("教学光谱不完整，请检查练习项目。")
    return [index[pair] for pair in expected]


def verify(store, context, record):
    params, data = record["params"], record["data"]
    method = dict(analyte="X", unit="mg/L", feature="height", signal="counts", lo=460, hi=468,
                  baseline="linear", channel=0, tolerance_pct=10, confirmed=True)
    if any(params.get(key) != v for key, v in method.items()):
        return False
    ids = context["quantitation_assets"]
    items = {sample["asset"]: sample for sample in params["samples"]}
    if set(items) != set(ids) or len(params["samples"]) != len(ids):
        return False
    proof = {item["id"]: item for item in params["provenance"]["inputs"]}
    for key, (_, role, ref, _) in zip(ids, _SAMPLES):
        if items[key]["role"] != role or items[key].get("concentration") != ref:
            return False
        if input_record(store.asset(context["project"], key)) != proof.get(key):
            return False
    unknown = next(row for row in data["rows"] if row["role"] == "unknown")
    qc = next(row for row in data["rows"] if row["role"] == "qc")
    return (data["quantitation"]["qc_status"] == "pass" and data["metrics"]["n"] == 3
            and abs(data["metrics"]["slope"] - 3) < 1e-8
            and abs(data["quantitation"]["blank_mean"] - 4) < 1e-8
            and abs(qc["recovery_pct"] - 100) < 1e-8 and abs(unknown["predicted"] - 5) < 1e-8)
