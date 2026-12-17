"""Single-specimen evidence report. Never combine unlike axes or infer identity."""
import csv
from bisect import bisect_left
from io import StringIO
import json
from . import analysis, gem_library, gem_windows
from .store import input_record, pack

TECH = {"gem": "宝石观察", "raman": "拉曼", "ir": "红外", "uvvis": "UV–Vis–NIR"}
DIM = {"point": "测点", "direction": "测量方向", "treatment": "处理状态"}
METRICS = {"折射率下限": "ri", "折射率上限": "ri", "双折射实测值": "biref", "相对密度": "density"}
SECTIONS = {"observations": "宝石学观察", "conditions": "实验条件", "deltas": "配对差值",
            "checks": "参考区间核对", "reference_notes": "参考来源与描述",
            "bands": "特征窗口读数", "band_shifts": "同技术配对位移"}


def method(field):
    return "密度测法" if field == "相对密度" else "折射率测量条件"


def compare_reference(data, ref, confirmed):
    entry = ref["entry"]
    data["reference_notes"] = [{"项目": key, "内容": value} for key, value in [
        ("条目", entry["title"]), ("版本", ref["version"]), ("来源", entry["citation"]),
        ("适用条件", entry["conditions"]), ("已人工核对条件", "是" if confirmed else "否"),
        *((k, entry[k]) for k in gem_library.TEXT if k in entry)]]
    for field, code in METRICS.items():
        pair = entry["ranges"].get(code)
        if not pair:
            continue
        for obs in data["observations"]:
            value = obs[field]
            if value is None:
                status = "未测"
            elif not obs[method(field)]:
                status = "缺测量条件"
            elif not confirmed:
                status = "待核对条件"
            else:
                status = {"in": "区间内", "out": "区间外"}[gem_library.classify(pair, value)]
            data["checks"].append({"编号": obs["编号"], "指标": field, "实测": value,
                                   "下限": pair[0], "上限": pair[1], "核对": status})


def compare_pairs(data, mode, levels):
    obs = data["observations"]
    if len(obs) != 2 or obs[0][DIM[mode]] == obs[1][DIM[mode]]:
        if obs:
            data["warnings"].append("每组需恰好一份观察才能计算差值，不自动汇总或挑选重复测次。")
        return
    a, b = sorted(obs, key=lambda row: levels.index(row[DIM[mode]]))
    for field in METRICS:
        key = method(field)
        valid = a[field] is not None and b[field] is not None
        reason = "缺实测值" if not valid else (
            "条件缺失或不同" if not a[key] or a[key] != b[key] else "")
        data["deltas"].append({"指标": field, "A": a[field], "B": b[field],
                               "B − A": None if reason else b[field] - a[field],
                               "依据": reason or a[key]})
    data["summary"] += f" · A={levels[0]} / B={levels[1]}"


def calculate(store, primary, options, previous=None):
    if not isinstance(options, dict):
        raise ValueError("缺少联合对照选项。")
    items = options.get("items")
    mode = options.get("mode", "overview")
    if mode not in ("overview", *DIM) or not isinstance(items, list) or not 2 <= len(items) <= 12:
        raise ValueError("请选择对照方式及同一样品的 2–12 份记录。")
    ref = gem_library.resolve(store, options.get("reference"), previous)
    confirmed = options.get("confirmed", False)
    if type(confirmed) is not bool or (confirmed and not ref):
        raise ValueError("请先选择参考条目并核实适用条件。")
    project = primary["project"]
    inputs, selected, traces, contexts = [], [], [], []
    seen = set()
    data = {k: [] for k in SECTIONS if k not in ("bands", "band_shifts")}
    data.update(rows=[], summary="宝石联合对照 · "+DIM.get(mode, "综合浏览"),
                warnings=["仅并列实测证据，不据此判定品种、产地、天然性或处理方式。"])
    levels = []
    total = 0
    for i, item in enumerate(items, 1):
        key = item.get("id") if isinstance(item, dict) else None
        if (not isinstance(key, str) or key in seen or item.get("project", project) != project
                or (i == 1 and key != primary["id"])):
            raise ValueError("请检查首份原件、重复项及样品归属。")
        seen.add(key)
        try:
            asset = primary if i == 1 else store.asset(project, key)
        except LookupError:
            raise ValueError("所选记录不在当前样品内，请刷新后重新选择。") from None
        kind = asset["kind"]
        if kind not in TECH:
            raise ValueError("请选择宝石观察、拉曼、红外或 UV–Vis–NIR 原件。")
        proof = input_record(asset)
        inputs.append(proof)
        cond = proof["conditions"]
        selection = {"id": key, "project": project}
        selected.append(selection)
        channel = unit = None
        if kind == "gem":
            fields = json.loads(asset["content"])["fields"]
            context = {k: fields.get(v) for k, v in DIM.items()}
            from .gemology import FIELDS
            data["observations"].append({"编号": i, **{k: fields.get(k) for k in FIELDS}})
            for k in ("折射率测量条件", "密度测法", "荧光条件", "显微条件"):
                data["conditions"].append({"编号": i, "条件": k, "记录": fields.get(k)})
        else:
            if options.get("windows"):
                gem_windows.check_axis(asset)
            xs, ys, channel, selection["channel"] = gem_windows.series(asset, item)
            total += len(xs)
            if total > 3000000:
                raise ValueError("本次超过 300 万个光谱点，请分组出具报告。")
            unit = cond.get("intensity_unit")
            context = {k: cond.get(k) for k in DIM}
            for k in ("instrument", "temperature_c", "run", "polarization", "integration_s",
                      *(("laser_nm", "power_mw") if kind == "raman" else ("path_mm",))):
                data["conditions"].append({"编号": i, "条件": k, "记录": cond.get(k)})
            if not unit:
                data["warnings"].append(f"#{i} 未记录纵轴单位，仅供形状对照。")
            if min(ys) == max(ys):
                data["warnings"].append(f"#{i} 为恒定读数，图示为水平线。")
            traces.append(dict(index=i, kind=kind, x=xs, y=ys))
        contexts.append(context)
        missing = [label for k, label in DIM.items() if not context[k]]
        if missing:
            data["warnings"].append(f"#{i} 未记录{'、'.join(missing)}。")
        data["rows"].append({"编号": i, "原件": asset["name"], "技术": TECH[kind],
                             **{v: context[k] for k, v in DIM.items()}, "通道": channel, "纵轴单位": unit})
    if mode in DIM:
        levels = list(dict.fromkeys(c[mode] for c in contexts))
        if (any(not all(c.values()) for c in contexts) or len(levels) != 2 or
                any(len({c[k] for c in contexts}) != 1 for k in DIM if k != mode)):
            raise ValueError("配对需测点、测量方向及处理状态齐全，仅所选维度可不同，且须有两组。")
        compare_pairs(data, mode, levels)
        if not data["deltas"]:
            data["summary"] += f" · A={levels[0]} / B={levels[1]}"
    if ref:
        if not data["observations"]:
            raise ValueError("引用宝石参考库时请至少选一份宝石观察。")
        compare_reference(data, ref, confirmed)
    data["gem_report"] = {"traces": traces}
    params = dict(items=selected, mode=mode, reference=ref, confirmed=confirmed)
    gem_windows.calculate(data, params, traces, inputs, levels, DIM.get(mode), TECH, options)
    return params, data, inputs


def draw(fig, data, cfg):
    traces = data["gem_report"]["traces"]
    if not traces:
        ax = fig.add_subplot()
        ax.axis("off")
        rows = [[v["编号"], *["—" if v[k] is None else str(v[k]) for k in METRICS]]
                for v in data["observations"]]
        table = ax.table(cellText=rows, colLabels=["#", "RI min", "RI max", "Δn", "SG"],
                         cellLoc="center", bbox=[0, .04, 1, .92])
        table.auto_set_font_size(False)
        table.set_fontsize(7 if fig.get_figwidth() < 4 else 9)
        return
    kinds = [k for k in TECH if any(t["kind"] == k for t in traces)]
    axes = fig.subplots(len(kinds), 1, squeeze=False)[:, 0]
    for ax, kind in zip(axes, kinds):
        group = [t for t in traces if t["kind"] == kind]
        window_rows = [row for row in data.get("bands", []) if row["技术"] == TECH[kind]]
        for left, right in dict.fromkeys((row["起点"], row["终点"]) for row in window_rows):
            ax.axvspan(left, right, color="0.89" if cfg["mono"] else "#e3f1ff", zorder=0)
        for j, t in enumerate(group):
            lo, hi = min(t["y"]), max(t["y"])
            offset = len(group)-1-j
            y = [offset+.8*(v-lo)/(hi-lo) for v in t["y"]] if hi > lo else [offset]*len(t["x"])
            color = "black" if cfg["mono"] else "#155CB6"
            ax.plot(t["x"], y, color=color, lw=cfg["line"])
            for row in window_rows:
                if row["编号"] == t["index"] and row["极值位置"] is not None:
                    pos = row["极值位置"]
                    ax.plot(pos, y[bisect_left(t["x"], pos)], marker="o", markersize=4,
                            markerfacecolor="white", markeredgecolor=color, lw=0)
        ax.set_yticks([len(group)-1-j+.4 for j in range(len(group))],
                      [f"#{t['index']}" for t in group])
        ax.set_xlabel(analysis.AXIS[kind], fontsize=8)
        ax.set_title(TECH[kind]+" · 逐条归一化堆叠", fontsize=8)
        ax.tick_params(labelsize=7)
        if cfg["reverse"]:
            ax.invert_xaxis()


def export(data, params, outputs):
    from .publication import csv_result
    for key in SECTIONS:
        if data.get(key):
            outputs["gem-"+key+".csv"] = csv_result({"rows": data[key]})
    if params["reference"]:
        outputs["gem-reference.json"] = pack(params["reference"]).encode("utf8")
    for t in data["gem_report"]["traces"]:
        buf = StringIO(newline="")
        writer = csv.writer(buf)
        writer.writerow([analysis.AXIS[t["kind"]], "Y"])
        writer.writerows(zip(t["x"], t["y"]))
        outputs[f"gem-trace-{t['index']:02}.csv"] = buf.getvalue().encode("utf-8-sig")
    return ("\n各技术分轴，曲线逐条按极差归一化并堆叠，不可比较绝对强度。逐点 CSV 保留原读数。"
            + ("阴影为特征窗，空心圆为扣底后的采样极值位置。差值按同技术 B − A。" if data.get('bands') else '')
            if data["gem_report"]["traces"] else "\nΔn 只列实测值，横线表示未测。")
