"""Read-only counts of local records linked to the current instrument revisions."""
from collections import defaultdict
from hashlib import sha256
import json
import re

from . import acquisition_receipts, instrument_profiles as registry, visa_status_worker

_IDENTITY = ("id", "revision", "vendor", "model", "firmware", "software", "adapter")
_COUNTS = ("files", "receipts", "methods", "comparisons", "rebuild_pass", "rebuild_fail",
           "reports", "batches", "queries")
_SHA = re.compile("[a-f0-9]{64}")


def _profiles(kind):
    # Never return license references, profile names, resources or event payloads.
    available = bool(visa_status_worker.library_path())
    profiles = {}
    with registry._registry() as db:
        db.execute("PRAGMA query_only=ON")
        holds = {r[0] for r in db.execute("SELECT resource FROM holds")}
        for row in db.execute("""SELECT v.config FROM versions v JOIN profiles p
                ON p.id=v.profile AND p.revision=v.revision
                WHERE p.kind=? ORDER BY v.rowid DESC""", (kind,)):
            p = json.loads(row[0])
            entry = {k: p[k] for k in (*_IDENTITY, "permissions", "enabled")}
            blocked = p["resource"].casefold() in holds
            enabled = p["enabled"]
            via_status = p["adapter"] == "snapshot" or (p["adapter"] == "visa" and available)
            counts = dict.fromkeys(_COUNTS, 0)
            counts["queries"] = db.execute("""SELECT count(*) FROM events
                WHERE profile=? AND revision=? AND json_extract(payload,'$.status')
                IN ('reported','stale','responded')""", (p["id"], p["revision"])).fetchone()[0]
            entry.update(counts=counts, can_control=False, can_receive=enabled, blocked=blocked,
                         can_query=enabled and via_status and not blocked and "status" in p["permissions"])
            profiles[p["id"]] = entry
    return profiles


def _sources(db, kind, profiles):
    by_asset = {}
    files, receipts = defaultdict(set), defaultdict(set)
    for row in db.execute("""SELECT project,id,sha256,metadata
            FROM assets WHERE kind=? AND json_type(metadata,'$.instrument_source')='object'""", (kind,)):
        project, asset, digest, text = row
        metadata = json.loads(text)
        acquisition_receipts.verify(kind, digest, metadata)
        source = metadata["instrument_source"]
        saved = source.get("profile")
        if (not isinstance(saved, dict) or not isinstance(saved.get("id"), str)
                or source.get("source_sha256") != digest or not _SHA.fullmatch(digest)):
            continue
        key = saved["id"]
        if key not in profiles or any(saved.get(k) != profiles[key][k] for k in _IDENTITY):
            continue
        by_asset[project, asset] = (key, digest, source)
        files[key].add(digest)
        receipt = source.get("acquisition")
        if (isinstance(receipt, dict) and receipt.get("status") == "completed"
                and isinstance(receipt.get("sha256"), str) and _SHA.fullmatch(receipt["sha256"])
                and receipt.get("run")):
            receipts[key].add(receipt["sha256"])
    for key, p in profiles.items():
        p["counts"].update(files=len(files[key]), receipts=len(receipts[key]))
    return by_asset


def _linked(inputs, project, sources):
    # An export may refer to results with more than one measured input.
    for proof in inputs:
        saved = sources.get((project, proof["id"]))
        if saved and proof["sha256"] == saved[1] and proof.get("instrument_source") == saved[2]:
            yield saved[0]


def _source_matches(db, project, anchor, key, digest, choices):
    # Only the same project, primary spectrum and immutable source version count.
    row = db.execute("""SELECT operation, json_extract(params,'$.provenance.output_sha256')
            FROM results WHERE project=? AND asset=? AND id=?""", (project, anchor, key)).fetchone()
    return row and row[0] in choices and row[1] == digest


def _results(db, kind, sources, profiles):
    outputs = defaultdict(list)
    for row in db.execute("""SELECT l.result, o.id, o.kind, o.sha256 FROM output_results l
            JOIN outputs o ON o.id=l.output JOIN results r ON r.id=l.result AND r.project=o.project
            JOIN assets a ON a.id=r.asset AND a.project=r.project
            WHERE a.kind=? AND o.kind IN ('report','batch')""", (kind,)):
        if _SHA.fullmatch(row[3]):
            outputs[row[0]].append((row[1], "reports" if row[2] == "report" else "batches"))
    seen = set()
    for row in db.execute("""SELECT r.id,r.project,r.asset,r.operation,
            json_extract(r.params,'$.provenance'),json_extract(r.params,'$.method_result'),
            CASE WHEN r.operation IN ('instrument_method','vendor_comparison','quantitation')
                  THEN r.data END
            FROM results r JOIN assets a ON a.id=r.asset AND a.project=r.project
            WHERE a.kind=? AND (r.operation IN ('instrument_method','vendor_comparison','quantitation')
             OR r.id IN (SELECT l.result FROM output_results l JOIN outputs o ON l.output=o.id
                         WHERE o.kind IN ('report','batch')))""", (kind,)):
        result, project, anchor, operation, trace, origin, raw = row
        if not trace:
            continue
        proof = json.loads(trace)
        if (not proof.get("inputs") or proof.get("method") != operation
                or not _SHA.fullmatch(proof.get("output_sha256") or "")):
            continue
        if raw and sha256(raw.encode()).hexdigest() != proof["output_sha256"]:
            continue
        inputs = proof["inputs"]
        for key in set(_linked(inputs, project, sources)):
            for output, bucket in outputs.get(result, ()):
                if (key, output) not in seen:
                    profiles[key]["counts"][bucket] += 1
                    seen.add((key, output))
        # Attribute a saved determination once, to the primary spectrum. Predictions
        # using its frozen model are not additional independent reconstructions.
        if inputs[0]["id"] != anchor:
            continue
        primary = next(_linked(inputs[:1], project, sources), None)
        if not primary:
            continue
        counts = profiles[primary]["counts"]
        if operation == "instrument_method":
            counts["methods"] += 1
        elif operation == "vendor_comparison":
            ref = json.loads(raw)["vendor_comparison"]
            if ref["source_result"] == proof.get("parent") and _source_matches(
                    db, project, anchor, ref["source_result"], ref["source_sha256"], ("quantitation", "pls")):
                counts["comparisons"] += 1
        elif operation == "quantitation" and origin:
            model = json.loads(raw)["quantitation"]
            source = model.get("reconstruction")
            if (source and source.get("method_result") == origin and source.get("asset") == anchor
                    and not model.get("source") and source.get("status") in ("pass", "fail")
                    and _source_matches(db, project, anchor, origin, source["output_sha256"], ("instrument_method",))):
                ok = source["status"] == "pass" and model["qc_status"] == "pass"
                counts["rebuild_pass" if ok else "rebuild_fail"] += 1


def handle(store, body):
    if (not isinstance(body, dict) or set(body) != {"kind", "action"} or body["action"] != "capabilities"
            or body["kind"] not in ("raman", "ir", "uvvis")):
        raise ValueError("请指定光谱技术后查看本机仪器能力清单。")
    kind = body["kind"]
    profiles = _profiles(kind)
    if profiles:
        with store.connect() as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            sources = _sources(db, kind, profiles)
            if sources:
                _results(db, kind, sources, profiles)
    return dict(kind=kind, items=list(profiles.values()))
