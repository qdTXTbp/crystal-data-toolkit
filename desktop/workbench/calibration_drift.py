"""Trace independent control observations within one experimental calibration."""
import csv
from hashlib import sha256
from io import StringIO
import json
import math

from . import outputs
from .store import pack


def _verified(record):
    data = record["data"]
    trace = record["params"]["provenance"]
    if sha256(pack(data).encode()).hexdigest() != trace["output_sha256"]:
        raise ValueError("定量结果校验失败，请检查样品库或备份。")
    return data, trace


def _events(store, project, operation, digest):
    # SQLite row order disambiguates saves that share a timestamp. A repeated
    # calculation of an old QC file cannot count as another instrument check.
    with store.connect() as db:
        cursor = db.execute("""SELECT id,created,data,params FROM results
                            WHERE project=? AND operation=? AND json_extract(data,?)=?
                            ORDER BY rowid""", (project, operation, f"$.{operation}.model_sha256", digest))
        for record in cursor:
            data, trace = _verified(dict(data=json.loads(record["data"]), params=json.loads(record["params"])))
            method = data[operation]
            sources = {s["id"]: s for s in trace["inputs"]}
            readings = method["readings"]
            if len(readings) != len(data["rows"]):
                raise ValueError("定量记录缺少逐谱来源。")
            for row, reading in zip(data["rows"], readings):
                if row["role"] != "qc":
                    continue
                source = sources[reading["asset"]]
                source_sha = (source.get("derivation") or {}).get("source_sha256") or source["sha256"]
                block = source.get("opus", {}).get("id")
                yield dict(result=record["id"], created=record["created"], version=trace["version"],
                           name=row["name"], reference=row["reference"], predicted=row["predicted"],
                           recovery_pct=row["recovery_pct"], tolerance_pct=method["tolerance_pct"],
                           status=row["status"], source_sha256=source_sha, block=block)


def history(store, project, result):
    record = store.result(project, result)
    op = record["operation"]
    if op not in ("quantitation", "pls"):
        raise ValueError("请选择已保存的光谱定量或 PLS 结果。")
    data, _ = _verified(record)
    method = data[op]
    digest = method["model_sha256"]
    rows, seen, first = [], {}, {}
    reused = conflicts = alarms = 0
    for row in _events(store, project, op, digest):
        key = row["source_sha256"], row["block"]
        ref = row["reference"]
        if key in seen:
            reused += 1
            conflicts += int(seen[key] != ref)
            continue
        seen[key] = ref
        recovery = row["recovery_pct"]
        row["delta_pct"] = None
        if recovery is not None and math.isfinite(recovery):
            if ref in first:
                row["delta_pct"] = recovery - first[ref]
            else:
                first[ref] = recovery
        if row["status"] != "质控通过":
            alarms += 1
        rows.append(row)
    warnings = ["沿用每次保存时的容差。时间为结果保存时间，回收率变化不等同于仪器故障。"]
    if reused:
        warnings.append(f"同一质控原谱重复使用 {reused} 次，仅展示首次记录。")
    if conflicts:
        warnings.append("旧质控原谱曾以不同参考浓度复用，请核对标样记录。")
    if alarms:
        warnings.append(f"{alarms} 次质控未通过，请核查原谱、测量条件和参考浓度。")
    if not any(r["delta_pct"] is not None for r in rows):
        warnings.append("尚无同一浓度的两次有效回收率，无法比较变化。")
    payload = dict(model_sha256=digest, operation=op, unit=method["unit"], analyte=method["analyte"],
                   summary=f"{method['analyte']} · {len(rows)} 份独立质控记录 · 浓度 {method['unit']} · "
                           "变化按同一参考浓度首次可计算的回收率计（百分点）",
                   rows=rows, warnings=warnings)
    return dict(**payload, history_sha256=sha256(pack(payload).encode()).hexdigest())


def export(store, project, result, report, folder, expected):
    if not report["rows"] or report["history_sha256"] != expected:
        raise ValueError("质控记录为空或已变化，请重新打开趋势后导出。")
    out = StringIO(newline="")
    columns = [*report["rows"][0], "analyte", "unit", "operation", "model_sha256", "history_sha256"]
    writer = csv.DictWriter(out, fieldnames=columns)
    writer.writeheader()
    links = {result: None}
    for row in report["rows"]:
        links[row["result"]] = None
        values = {k: row[k] if k in row else report[k] for k in columns}
        writer.writerow({k: "'" + v if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@"))
                         else v for k, v in values.items()})
    folder.mkdir(parents=True, exist_ok=True)
    target, key = outputs.save_registered(store, project, "csv", folder / "光谱定量-质控趋势.csv",
                                          list(links.items()), out.getvalue().encode("utf-8-sig"))
    return dict(path=str(target), output=key)
