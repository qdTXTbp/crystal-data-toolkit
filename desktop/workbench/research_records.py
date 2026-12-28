"""Bind each research result to its inputs, parameters and saved version."""
from hashlib import sha256
import json

from .store import input_record, pack


def _stamp(row, params):
    trace = {key: value for key, value in params["provenance"].items() if key != "record_sha256"}
    values = {key: value for key, value in params.items() if key != "provenance"}
    identity = [row[key] for key in ("id", "project", "asset", "operation", "engine", "created")]
    return sha256(pack([identity, values, trace]).encode()).hexdigest()


def verify_identity(row, params):
    if params["provenance"].get("record_sha256") != _stamp(row, params):
        raise ValueError("参数或版本记录发生变化，无法确认结果来源。")


def before_insert(db, row, params):
    """Called inside the transaction after assigning a version."""
    trace = params["provenance"]
    for saved in trace["inputs"]:
        source = db.execute("SELECT * FROM assets WHERE id=? AND project=?",
                            (saved["id"], row["project"])).fetchone()
        if not source or input_record(source) != saved:
            raise ValueError("制图原件或测量条件在计算期间发生变化，请重新预览。")
    trace["record_sha256"] = _stamp(row, params)


def _linked_sources(spec, values):
    expected = {}
    for field in spec.fields:
        value = values.get(field["key"])
        if not value:
            continue
        if field["type"] == "source":
            expected[value] = field["kind"]
        elif field["type"] == "sources":
            expected.update((key,field["kind"]) for key in value)
        elif field["type"] == "images":
            expected.update((pair["asset"],"gem") for pair in value)
    return expected


def verify_archived(db, row):
    """Check the saved record without local engines or recomputing old results.

    Conditions are a snapshot. Newly edited acquisition notes are allowed in
    a later backup, but a different specimen, operation or raw hash is not.
    """
    from .research import METHODS, options_for
    try:
        spec = METHODS[row["operation"]]
        params = json.loads(row["params"])
        trace = params["provenance"]
        verify_identity(row, params)
        if trace["output_sha256"] != sha256(row["data"].encode()).hexdigest():
            raise ValueError("结果摘要不符")
        data = json.loads(row["data"])
        method = data["research"]
        if (trace["method"] != row["operation"] or method["operation"] != row["operation"]
                or method["revision"] != 1 or not data["summary"] or not data["rows"]
                or not isinstance(data["rows"], list) or not isinstance(data["warnings"], list)):
            raise ValueError("记录与方法不匹配")
        values = {k:v for k,v in params.items() if k != "provenance"}
        if options_for(row["operation"], values) != values:
            raise ValueError("方法参数不完整")
        expected = _linked_sources(spec, values)
        primary = row["asset"]
        if primary in expected:
            raise ValueError("重复引用主原件")
        expected[primary] = spec.kind
        inputs = trace["inputs"]
        if inputs[0]["id"] != primary or len(inputs) != len(expected):
            raise ValueError("来源清单不完整")
        for proof in inputs:
            key = proof["id"]
            source = db.execute("SELECT sha256,kind FROM assets WHERE id=? AND project=?",
                                (key, row["project"])).fetchone()
            if (not source or source["sha256"] != proof["sha256"]
                    or expected.pop(key) != source["kind"] or proof["kind"] != source["kind"]):
                raise ValueError("关联原件与已存记录不同")
        if trace["parent"] is not None:
            previous = db.execute("SELECT params FROM results WHERE id=? AND project=? AND asset=? AND operation=?",
                                  (trace["parent"], row["project"], primary, row["operation"])).fetchone()
            if not previous or json.loads(previous["params"])["provenance"]["version"] != trace["parent_version"]:
                raise ValueError("历史版本不匹配")
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError) as exc:
        raise ValueError("备份中的科研图表与原件、参数或版本记录不一致，请核对备份。") from exc
