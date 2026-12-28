"""Observed counts and progressive trace-element screening. No origin inference."""
from collections import Counter


def methods():
    from .research import Method, field
    return {
        "phosphorescence": Method(
            "分类频数与钻石磷光", (5,), (
                field("group", "分组列（如体色）", optional=True, aliases=("体色", "body color", "body colour"),
                      help="留空时以全体有效观测为分母。"),
                field("category", "分类列（如磷光）", aliases=("磷光", "磷光类别", "phosphorescence", "内部结构", "结构类别")),
                field("normalize", "纵轴", "choice", "percent",
                      choices={"percent": "组内有效百分比", "count": "样品频数"}, group="显示"),
                field("extra_missing", "另一个未测标记", "text", optional=True, group="缺失值",
                      help="空、未测、NA、? 等自动排除。无磷光是有效观测。"),
            ), frequency, draw_frequency,
            "每行代表一条独立观察。可按体色分组或汇总珍珠内部结构。未测单列，不计入百分比分母。",
            height=lambda data, width: max(72, .72*width, 40+len(data["frequency"]["categories"])*6)),
        "element_screen": Method(
            "微量元素逐级筛选", (2,), (
                field("sample", "样品编号", aliases=("编号", "样品编号", "sample", "id")),
                field("group", "参考群与未知样", aliases=("群", "组别", "group", "分组")),
                field("x", "横轴元素", aliases=("Fe_ppm", "Fe", "Fe_ppma"), unique=False),
                field("y", "纵轴元素", aliases=("Ga_ppm", "Ga", "Ga_ppma"), unique=False),
                field("unit", "元素含量单位", "choice", choices={
                    "ppma": "ppma · 原子百万分数", "ppmw": "ppmw · 质量百万分数",
                    "wt%": "wt% · 质量分数百分比"}),
                field("filters", "元素区间（含两端）", "filters", [], group="逐级筛选",
                      help="按顺序叠加区间。未测值不参与相应区间的判断。"),
            ), screening, draw_screen,
            "请确认各元素计量基准一致。筛选只描述元素范围，不判定样品产地。", template=False),
    }


def frequency(ctx, params):
    from .research import missing, string
    groups, categories = {}, {}
    extra = params.get("extra_missing")
    lost = Counter()
    group_label = params.get("group") or "全体"
    category_label = params["category"]
    # Keep arbitrary spreadsheet names out of result keys and reserve the
    # original body-colour column labels for existing diamond observations.
    diamond = group_label == "体色" and category_label in ("磷光", "磷光类别")
    g_field,c_field = ("体色","磷光") if diamond else ("分组","观测类别")
    for n, row in enumerate(ctx.rows, 2):
        g = row[params["group"]] if "group" in params else "全体"
        c = row[category_label]
        if missing(g):
            raise ValueError(f"第 {n} 行分组缺失。请明确组别后再统计。")
        group = string(str(g), f"第 {n} 行分组", 32)
        count = groups.setdefault(group, Counter())
        if missing(c) or str(c).strip() == extra:
            lost[group] += 1
            continue
        category = string(str(c), f"第 {n} 行观测类别", 32)
        count[category] += 1
        categories[category] = True
    if len(groups) > 32 or len(categories) > 20:
        raise ValueError("分组超过 32 组或观测类别超过 20 种，请先核对是否选成了编号列。")
    rows, notes, totals = [], [], []
    for group, count in groups.items():
        valid = sum(count.values())
        totals.append(valid)
        if not valid:
            notes.append(f"“{group}”组全部未测，无有效分母。")
        for category in (categories if valid else [""]):
            n = count[category]
            rows.append({g_field: group, c_field: category or "未测", "频数": n,
                         "有效总数": valid, "未测数": lost[group],
                         "组内百分比 (%)": 100*n/valid if valid else None})
    n_missing = sum(lost.values())
    return dict(rows=rows, summary=f"{len(groups)} 组 · {sum(totals)} 条有效观测 · {n_missing} 条未测",
                warnings=notes, axis=f"分组为{group_label}，观测类别为{category_label}。组内百分比按有效观测总数计算，未测数按组列示。",
                frequency=dict(fields=[g_field,c_field], group_label=group_label, category_label=category_label, groups=list(groups), categories=list(categories), totals=totals,
                               missing=[lost[x] for x in groups], normalize=params["normalize"]))


def draw_frequency(fig, data, cfg):
    from .research_plot import colors, wrap
    info = data["frequency"]
    groups, categories = info["groups"], info["categories"]
    n = len(groups)
    percent = info["normalize"] == "percent"
    key = "组内百分比 (%)" if percent else "频数"
    g_field,c_field = info.get("fields", ("体色","磷光"))
    values = {(r[g_field], r[c_field]): r[key] for r in data["rows"]}
    ax = fig.add_subplot(111)
    span = .82/max(1, len(categories))
    maximum = 100 if percent else max(1, max(r["频数"] for r in data["rows"]))
    if n*max(1, len(categories))*1.45 > cfg["width"]-22:
        raise ValueError("分组柱过密。请增加版宽或按组分批制图。")
    for j, category in enumerate(categories):
        xs = [i-.41+(j+.5)*span for i in range(n)]
        ys = [values.get((group, category)) or 0 for group in groups]
        bars = ax.bar(xs, ys, span*.89, label=wrap(category, 10),
                      color=colors(j, cfg), edgecolor="black" if cfg["mono"] else "white",
                      hatch=("/","\\","x",".","+","-","o","*")[j%8] if cfg["mono"] else None, linewidth=.35)
        if n*len(categories) <= max(3, cfg["width"]/11):
            for bar, y in zip(bars, ys):
                if y > 0:
                    label = f"{y:.1f}".removesuffix(".0") + "%" if percent else str(y)
                    ax.annotate(label, (bar.get_x()+bar.get_width()/2, y), xytext=(0, 2),
                                textcoords="offset points", ha="center", va="bottom", fontsize=cfg["font"]*.84)
    for i, total in enumerate(info["totals"]):
        if not total:
            ax.text(i, maximum*.5, "未测", ha="center", va="center", rotation=90, color="#64748b")
    ax.set(xlim=(-.55, n-.45), ylim=(0, maximum*1.17), ylabel=key, xlabel=wrap(info.get("group_label","体色")+"（n 为有效观测数）", max(16,int(cfg["width"]/4))))
    ax.set_xticks(range(n), [f"{wrap(group, 6)}\nn={v}" + (f"\n未测 {m}" if m else "")
                              for group,v,m in zip(groups,info["totals"],info["missing"])],
                  rotation=90 if n > cfg["width"]/15 else 0)
    if categories and cfg.get("legend", True):
        ax.legend(ncol=max(1, min(len(categories), int(cfg["width"]/42))), frameon=False,
                  loc="lower center", bbox_to_anchor=(.5, 1.01), fontsize=cfg["font"]*.9)
    if not percent:
        from matplotlib.ticker import MaxNLocator
        ax.yaxis.set_major_locator(MaxNLocator(integer=True))


def screening(ctx, params):
    from .research import missing, string, numeric
    if len({params[k] for k in ("x","y","sample","group")}) != 4:
        raise ValueError("编号、参考群、横轴与纵轴请分别选择不同列。")
    checks, columns = [], {params["x"], params["y"]}
    if len(params["filters"]) > 32:
        raise ValueError("请将筛选限制在 32 个区间内。")
    for f in params["filters"]:
        if (not isinstance(f, dict) or set(f) != {"column","low","high"} or f["column"] not in ctx.headers
                or f["column"] in (params["sample"], params["group"])):
            raise ValueError("请为每一步选择有效的元素列及上下限。")
        lo, hi = (numeric(f[k], "筛选界限", low=0) for k in ("low","high"))
        if lo > hi:
            raise ValueError("元素筛选下限不能大于上限。")
        checks.append((f["column"], lo, hi))
        columns.add(f["column"])
    for c in columns:
        for unit in ("ppma","ppmw","wt%"):
            if unit in c.lower() and unit != params["unit"]:
                raise ValueError(f"{c} 与所选单位不符。请先按相同计量基准换算。")
    groups, steps, rows, seen = {}, [0]*len(checks), [], set()
    for i, row in enumerate(ctx.rows, 2):
        label = string(str(row[params["sample"]]), "样品编号", 80)
        group = string(str(row[params["group"]]), "参考群", 48)
        if missing(label) or missing(group) or label in seen:
            raise ValueError(f"第 {i} 行样品编号重复、为空或缺少组别。多测点请使用唯一的样品与测点组合编号。")
        seen.add(label)
        groups[group] = True
        vals = {c:numeric(row[c], f"第 {i} 行 {c}", optional=True, low=0) for c in columns}
        status = "保留"
        for j, (c, lo, hi) in enumerate(checks):
            if vals[c] is None or not lo <= vals[c] <= hi:
                status = f"第 {j+1} 步 · {c}" + (" 未测" if vals[c] is None else " 超界")
                break
            steps[j] += 1
        x,y = (vals[params[k]] for k in ("x","y"))
        if status == "保留" and (x is None or y is None):
            status = "坐标未测"
        rows.append({"样品编号": label, "群":group, "横坐标": x, "纵坐标": y, "状态":status})
    kept = sum(r["状态"]=="保留" for r in rows)
    if not kept:
        raise ValueError("当前条件下没有可绘制的数据。请放宽筛选区间或检查缺失值。")
    if len(groups)>24:
        raise ValueError("组别过多，请确认所选列并分批绘制。")
    return dict(rows=rows, summary=" → ".join([f"共 {len(rows)} 条"]+[str(n) for n in steps]+[f"显示 {kept} 条"]),
                warnings=["区间只用于比较，不能由元素范围单独判定产地。"],
                axis=f"横轴 {params['x']} · 纵轴 {params['y']} · {params['unit']}，筛选含两端。",
                screening_plot=dict(x=params["x"], y=params["y"], unit=params["unit"], steps=steps,
                                    groups=list(groups), filters=checks))


def draw_screen(fig, data, cfg):
    from .research_plot import colors, wrap
    spec = data["screening_plot"]
    ax = fig.add_subplot(111)
    for i, g in enumerate(spec["groups"]):
        selected = [r for r in data["rows"] if r["群"]==g and r["状态"]=="保留"]
        if selected:
            ax.scatter([r["横坐标"] for r in selected], [r["纵坐标"] for r in selected],
                       marker="o^sDvP*X"[i%8], color=colors(i, cfg), label=wrap(g, 10), s=24)
    ax.set(xlabel=wrap(spec["x"]+" ("+spec["unit"]+")", 26), ylabel=wrap(spec["y"]+" ("+spec["unit"]+")", 26))
    if cfg.get("legend", True):
        ax.legend(loc="lower center", bbox_to_anchor=(.5,1.01), ncol=max(1, int(cfg["width"]/45)), frameon=False)
