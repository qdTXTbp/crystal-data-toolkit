"""Versioned comparison ranges supplied by the operator, never identifiers."""
from . import reference_store
from .store import name

RANGES = {"ri": "折射率", "biref": "双折射实测值", "density": "相对密度"}
TEXT = ("多色性", "长波荧光", "短波荧光", "包裹体类别", "备注")


def validate(raw):
    if not isinstance(raw, dict):
        raise ValueError("需要提供参考条目。")
    entry = {}
    for key, label in (("title", "条目名"), ("citation", "文献或内部来源"), ("conditions", "适用条件")):
        if not isinstance(raw.get(key), str):
            raise ValueError(f"请填写{label}。")
        entry[key] = name(raw[key], label, 120 if key == "title" else 500)
    ranges = raw.get("ranges", {})
    if not isinstance(ranges, dict) or ranges.keys() - RANGES.keys():
        raise ValueError("参考区间格式错误。")
    entry["ranges"] = {}
    for key, label in RANGES.items():
        if key not in ranges:
            continue
        pair = ranges[key]
        if (not isinstance(pair, list) or len(pair) != 2 or
                any(type(x) not in (float, int) or not 0 <= x < float("inf") for x in pair)
                or pair[0] > pair[1] or (key != "biref" and pair[0] == 0)):
            raise ValueError(f"{label}需要有效的闭区间，请检查正值和上下限。")
        entry["ranges"][key] = list(map(float, pair))
    for key in TEXT:
        if raw.get(key) not in (None, ""):
            if not isinstance(raw[key], str):
                raise ValueError(f"{key}应为文字。")
            entry[key] = name(raw[key], key, 500)
    if not ranges and not any(key in entry for key in TEXT[:-1]):
        raise ValueError("至少填写一组参考区间或一项定性观察。")
    return entry


def handle(store, body):
    return reference_store.handle(store, body, gem=True)


def resolve(store, ref, previous):
    if ref is None:
        return None
    if (not isinstance(ref, dict) or not isinstance(ref.get("id"), str)
            or type(ref.get("version")) is not int or not 1 <= ref["version"] < 2**63):
        raise ValueError("参考条目版本无效。")
    prior = previous["params"].get("reference") if previous else None
    with store.connect() as db:
        if prior and all(prior[k] == ref.get(k) for k in ("id", "version", "digest")):
            row = db.execute("SELECT * FROM gem_library WHERE id=? AND version=?",
                             (ref["id"], ref["version"])).fetchone()
            if not row:
                raise ValueError("未找到历史参考版本。")
            item = reference_store.unpack(row, gem=True)
        else:
            item = reference_store.latest(db, ref["id"], gem=True)
    if item["retired"] or item["version"] != ref["version"] or item["digest"] != ref.get("digest"):
        raise ValueError("参考条目已变更或已停用，请重新选择。")
    return item


def classify(pair, value):
    if value is None:
        return "missing"
    return "in" if pair[0] <= value <= pair[1] else "out"
