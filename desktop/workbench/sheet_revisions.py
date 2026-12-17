"""Offer recalculation across immutable sheet versions, without reparenting results."""
from collections import defaultdict
import hashlib
import json

from .grid_plots import options as grid_options
from .store import input_record, pack


def pending(project):
    """Use the closest saved result of each kind on the same branch.

    Project overviews list newest results first. A grid's display choices
    identify its recipe, so a heatmap never clears a pending contour plot.
    """
    assets = {a["id"]: a for a in project["assets"] if a["kind"] == "table"}
    sheets = {k: a["metadata"]["sheet"] for k, a in assets.items() if a["metadata"].get("sheet")}
    if not sheets:
        return []
    children = defaultdict(list)
    roots = []
    for k, sheet in sheets.items():
        parent = sheet.get("parent")
        if parent not in assets or assets[parent]["sha256"] != sheet.get("source_sha256"):
            continue
        if parent in sheets:
            children[parent].append(k)
        else:
            roots.append(k)

    own = defaultdict(dict)
    for result in project["results"]:
        op = result["operation"]
        if result["asset"] not in sheets or op not in ("sheet_table", "sheet_plot", "sheet_grid"):
            continue
        recipe = ()
        if op == "sheet_grid":
            try:
                recipe = tuple(grid_options(result["params"]).items())
            except ValueError:
                continue
        own[result["asset"]].setdefault((op, recipe), result)

    work = [(root, {}) for root in roots]
    tasks = []
    while work:
        key, inherited = work.pop()
        for (op, recipe), result in inherited.items():
            if (op, recipe) in own[key]:
                continue
            src = result["asset"]
            values = assets[src]["sha256"] != assets[key]["sha256"]
            columns = any(sheets[src].get(k) != sheets[key].get(k) for k in ("columns", "header"))
            if values or columns:
                tasks.append(dict(target=key, asset=src, result=result["id"], operation=op,
                                  version=result["params"].get("provenance", {}).get("version"),
                                  values=values, columns=columns, mode=dict(recipe).get("mode")))
        current = {**inherited, **own[key]} if own[key] else inherited
        work.extend((child, current) for child in children[key])
    return tasks


def resolve(db, project, asset, operation, reference):
    if not isinstance(reference, str) or not reference:
        raise ValueError("请指定要沿用的表格结果。")
    task = next((v for v in pending(db.overview(project))
                 if v["result"] == reference and v["target"] == asset["id"]
                 and v["operation"] == operation), None)
    if task is None:
        raise ValueError("来源不匹配或该项已重算，请刷新样品。")
    result = db.result(project, reference)
    trace = result["params"].get("provenance", {})
    digest = hashlib.sha256(pack(result["data"]).encode()).hexdigest()
    if digest != trace.get("output_sha256"):
        raise ValueError("来源结果校验失败。")
    path = []
    current = asset
    seen = {current["id"]}
    while current["id"] != task["asset"]:
        meta = json.loads(current["metadata"]).get("sheet", {})
        parent = meta.get("parent")
        if not parent or parent in seen:
            raise ValueError("派生表来源链无效。")
        seen.add(parent)
        current = db.asset(project, parent)
        info = input_record(current)
        if info["sha256"] != meta.get("source_sha256"):
            raise ValueError("派生表来源摘要不一致。")
        path.append({"id": parent, "sha256": info["sha256"]})
    if not any(v["id"] == task["asset"] and v["sha256"] == current["sha256"]
               for v in trace.get("inputs", [])):
        raise ValueError("来源结果与原表不一致。")
    options = grid_options(result["params"]) if operation == "sheet_grid" else {}
    return options, dict(task, output_sha256=digest, ancestors=path)
