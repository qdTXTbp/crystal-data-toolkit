"""Descriptive statistics over audited workflow members, never over display curves."""
from hashlib import sha256
from math import isfinite
from statistics import fmean, median, stdev

from .store import pack

GROUPS = {"all": "全部原件", "project": "样品", "point": "测点", "temperature_c": "温度 °C",
          "direction": "方向", "treatment": "处理状态"}
OBSERVATION = {"point": "测点", "direction": "测量方向", "treatment": "处理状态"}
COLUMNS = ["分组", "有效 n", "未计入", "均值", "样本标准差", "中位数", "最小值", "最大值"]


def options(op, raw):
    from .report_nodes import GEM_FIELDS, window
    allowed = {"project", "all"}
    opts = {"group_by": raw.get("group_by")}
    if op in ("peaks", "fit"):
        allowed.update(OBSERVATION)
        allowed.add("temperature_c")
        opts["window"] = window(op, raw.get("window"))
        if not opts["window"]:
            raise ValueError("多样品峰位统计须指定窗口。")
    elif op == "gem":
        allowed.update(OBSERVATION)
        opts["field"] = raw.get("field")
        if opts["field"] not in GEM_FIELDS:
            raise ValueError("多样品统计须指定有效的宝石读数。")
    elif op == "series_trend":
        raise ValueError("序列帧不是独立样品，请将趋势节点直接连接排版，逐件报告。")
    elif op != "cell":
        raise ValueError("多样品统计只能连接寻峰、拟合、晶胞或宝石观察。")
    if set(opts) != set(raw) or not isinstance(opts["group_by"], str) or opts["group_by"] not in allowed:
        raise ValueError("多样品统计的分组或参数无效，不可在模板中确认可比条件。")
    return opts


def group_value(key, item, meta):
    if key == "all":
        return "全部原件"
    if key == "project":
        return item["project"]
    if key == "point":
        return item["point"]
    if key == "temperature_c":
        value = meta.get("conditions", {}).get(key)
        return value if type(value) in (float, int) and isfinite(value) else None
    return (meta.get("conditions", {}).get(key)
            or (meta.get("observation") or {}).get(OBSERVATION[key]))


def compute(group, config, rows, completed):
    key = config["group_by"]
    measure = config["measure"]
    buckets = {}
    for item, row in zip(group["items"], rows, strict=True):
        value = item["group_value"]
        if isinstance(value, str):
            value = value.strip() or None
        bucket = buckets.setdefault(value, [])
        bucket.append(row)
        if value is None:
            label = "（未记录分组）"
        elif key == "project":
            # A display name may repeat, so identify each project by its first source ordinal.
            label = f'{item["sample"]} · 首项 {bucket[0]["序号"]}'
        else:
            label = f"{GROUPS[key]} {value}" if key != "all" else value
        row["分组"] = label
        if row.get("统计") != "计入":
            continue
        x = row.get(measure)
        if value is None:
            row["统计"] = "缺分组条件"
        elif type(x) not in (int, float) or not isfinite(x):
            row["统计"] = "读数无效"
        elif not config["confirmed"]:
            row["统计"] = "未确认可比"

    groups = []
    for members in buckets.values():
        eligible = [row for row in members if row["统计"] == "计入"]
        methods = {row["测法或条件"] for row in eligible if "测法或条件" in row}
        if len(methods) > 1:
            for row in eligible:
                row["统计"] = "组内测法不一致"
            eligible = []
        xs = [row[measure] for row in eligible]
        n = len(xs)
        groups.append({"分组": members[0]["分组"], "有效 n": n, "未计入": len(members) - n,
                       "均值": fmean(xs) if n else None, "样本标准差": stdev(xs) if n > 1 else None,
                       "中位数": median(xs) if n else None, "最小值": min(xs, default=None),
                       "最大值": max(xs, default=None),
                       "来源序号": ",".join(str(row["序号"]) for row in members),
                       "计入序号": ",".join(str(row["序号"]) for row in eligible)})
    result = dict(rows=rows, completed=completed, operation=config["operation"],
                  measure=measure, window=config["window"], axis=group["items"][0]["axis"],
                  groups=groups, group_by=key, group_label=GROUPS[key], confirmed=config["confirmed"],
                  n=sum(r["有效 n"] for r in groups),
                  mean=groups[0]["均值"] if key == "all" else None,
                  sd=groups[0]["样本标准差"] if key == "all" else None)
    result["statistics_token"] = sha256(pack(["statistics", group, config, result]).encode()).hexdigest()
    return result


def write_csv(archive, group, summary):
    from .app import csv_result
    rows = []
    for record in summary["groups"]:
        row = {"指标": summary["measure"], "横轴": summary["axis"], "分组依据": summary["group_label"],
               **record}
        # Prevent user-assigned sample names from being interpreted as spreadsheet formulas.
        rows.append({k: "'" + v if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")) else v
                     for k, v in row.items()})
    payload = csv_result({"rows": rows})
    archive.writestr("workflow-statistics.csv", payload)
    group["statistics_csv_sha256"] = sha256(payload).hexdigest()
