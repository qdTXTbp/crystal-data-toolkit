"""Self-contained teaching OPUS sequence with two acquisition intervals."""
from hashlib import sha256
from math import isclose
from struct import pack

from . import series_trend, workflows

RUNS = (1, 2, 3, 6, 7, 8)


def sample():
    # Same artificial spectrum as docs/示例工程/OPUS-间隔采集.0. No vendor or user files.
    payload = bytearray(pack("<10i", 0, 8, 40, 60, 152, 2, 1, 3, 6, 8))
    for r in RUNS:
        b = 9 - r
        y = [20, 20, 20, 20+10*r, 20+30*r, 20+60*r, 20+30*r, 20+10*r,
             20+5*b, 20+10*b, 20+20*b, 20+10*b, 20+5*b, 20, 20]
        payload.extend(pack("<15f", *(v/1000 for v in y)))
        payload.extend(pack("<4i56x5d24x2d", 8, 0, r, len(y), 1200, 920, .02, max(y)/1000,
                            1, 4*r-4, 4*r-1))
    status = bytearray()
    for key, kind, value in ((b"DPF", 0, 1), (b"NPT", 0, 15), (b"FXV", 1, 1200),
                             (b"LXV", 1, 920), (b"CSF", 1, 1), (b"DXU", 3, b"WN")):
        raw = pack({0: "<i", 1: "<d", 3: "<4s"}[kind], value)
        status.extend(pack("<4sHH", key, kind, len(raw)//2) + raw)
    status.extend(pack("<4sHH", b"END", 0, 0))
    header = pack("<4sdIII", b"\x0a\x0a\xfe\xfe", 920622, 24, 3, 3)
    directory = pack("<9I", 0x3400, 9, 24, 0x4050100F, len(payload)//4, 60,
                     0x4050101F, len(status)//4, 60+len(payload))
    return header + directory + payload + status


def create(store, project):
    return store.import_file(project, "OPUS-间隔采集.0", "ir", sample(),
                             mapping={"opus_block": "b1", "opus_indices": [3, 0]})["id"]


def spec():
    options = dict(lo=1060, hi=1140, reference=dict(lo=960, hi=1040), polarity="positive",
                   baseline="linear", scope="all", coordinate="z", metric="area_ratio")
    return dict(schema=1, kind="ir", channel=0, nodes=[
        {"op": "quality", "from": "source", "options": {}},
        {"op": series_trend.OP, "from": "quality", "options": options}])


def verify(store, context, record):
    project = context["project"]
    params = record["params"]
    task = params["provenance"].get("workflow", {})
    if (record["asset"] != context["asset"] or record["operation"] != series_trend.OP
            or not task.get("run") or {k: v for k, v in params.items() if k != "provenance"}
            != spec()["nodes"][1]["options"]):
        return False
    series_trend.verified(store, project, record["id"])
    if store.asset(project, context["asset"])["sha256"] != sha256(sample()).hexdigest():
        return False
    with store.connect() as db:
        run = workflows.read(db, project, task["run"])
        workflows.verify_state(db, run)
        if run["state"]["done"].get(series_trend.OP, {}).get("id") != record["id"]:
            return False
    rows = record["data"]["rows"]
    return len(rows) == len(RUNS) and all(
        row["run"] == r and row["coordinate"] == 4*r-1 and row["segment"] == (1 if r <= 3 else 2)
        and row["area_ratio"] is not None and isclose(row["area_ratio"], 3.6*r/(9-r), rel_tol=1e-5)
        for row, r in zip(rows, RUNS))
