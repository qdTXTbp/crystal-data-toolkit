"""Reproducible print proof for one figure, a plate or an edited sample report.

The client chooses IDs and style, never data. Resolve them from the project on
both preview and export and compare the complete model before rendering again.
"""

import base64
from dataclasses import dataclass
from hashlib import sha256
from html import escape
import json

from . import artwork, figures, publication, spectrum_output
from .app import LABELS, report_has_figure, result_report, verify_calibration
from .store import pack


def _hash(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False,
                             separators=(",", ":")).encode()).hexdigest()


def _valid_text(value, name):
    if not isinstance(value, str) or not value or len(value) > 128:
        raise ValueError(f"请从工作台选择有效的{name}。")
    return value


def _input(row):
    return {k: row[k] for k in ("id", "name", "kind", "sha256", "conditions") if k in row}


def _figure_axes(data):
    """Axes on the actual figure, which may differ from the measured spectrum.

    Keep data.axis as a separate source declaration for provenance and for
    workflows that need the original integration window.
    """
    def labelled(name, unit):
        return f"{name} ({unit})" if unit else name
    if q := data.get("quantitation"):
        return labelled("参考浓度", q.get("unit")), labelled("响应与残差", q.get("response_unit"))
    if q := data.get("pls"):
        return labelled("参考浓度", q.get("unit")), labelled("预测浓度与残差", q.get("unit"))
    if q := data.get("vendor_comparison"):
        return labelled("厂商读数", q.get("unit")), labelled("本地预测与差值", q.get("unit"))
    if q := data.get("series_trend"):
        return q.get("coordinate_label"), q.get("metric_label")
    if data.get("colorimetry"):
        return "CIE x, y", "波长 (nm) · T (%)"
    if data.get("cell_refinement"):
        return "实测 2θ (°)", "实测 − 计算 (°)"
    if data.get("section"):
        return "X (Å)", "Y (Å)"
    if q := data.get("line_width"):
        if q.get("mode") == "standard":
            return "2θ (°)", "FWHM 与残差 (°)"
        if q.get("mode") == "sample":
            wh_x, wh_y = ("(4 sin θ)²", "(β cos θ)²") if q.get("power") == 2 else ("4 sin θ", "β cos θ")
            return f"2θ (°) / {wh_x}", f"Scherrer D (nm) / {wh_y}"
    if q := data.get("spectral_stats"):
        if q.get("mode") == "polar":
            from .spectral_statistics import METRICS
            metric = q.get("metric") or ""
            unit = q.get("unit") or ""
            if metric == "area" and unit and data.get("axis"):
                unit += "·nm" if "nm" in data["axis"] else "·cm⁻¹"
            label = METRICS.get(metric, "光谱响应")
            if not metric.endswith("ratio") and unit:
                label += f" ({unit})"
            return "偏振角 (°)", label
        if q.get("mode") == "pca":
            axis = data.get("axis") or "光谱横轴"
            return f"PC1 / {axis} / 记录号", ("PC2 / " if len(q.get("explained") or []) > 1 else "") + "载荷 / 记录号"
        if q.get("mode") == "bands":
            unit = ("nm" if "nm" in data["axis"] else "cm⁻¹") if data.get("axis") else None
            return "记录号", labelled("峰位漂移与半高全宽", unit)
    workspace = data.get("workspace") or {}
    return (workspace.get("source", {}).get("x_unit") or data.get("axis"),
            workspace.get("output_unit") or data.get("ylabel"))


def _summary(record):
    data = spectrum_output.desktop_view(record)["data"]
    trace = record["params"].get("provenance", {})
    actual = sha256(pack(record["data"]).encode()).hexdigest()
    saved = trace.get("output_sha256")
    if saved and actual != saved:
        raise ValueError("归档校验值与计算结果不一致，请核对备份或从原件重算。")
    warnings = [*data.get("warnings", []), *trace.get("review", [])]
    if not saved:
        warnings.append("历史结果没有原始输出校验值，本轮仅核对当前副本。")
    workspace = data.get("workspace") or {}
    source = workspace.get("source", {})
    selection = workspace.get("range")
    points = workspace.get("points")
    plot_x, plot_y = _figure_axes(data)
    limits = data.get("plot_limits") if data.get("sheet_plot") else None
    limits = limits or {}
    # The actual plot axes may cover multiple different grids. Never imply
    # that one curve's endpoints describe all of them or the selected data.
    return dict(
        figure=report_has_figure(record, archived=True),
        parameters_sha256=_hash(record["params"]), id=record["id"], project=record["project"], asset=record["asset"],
        method=record["operation"], name=LABELS[record["operation"]], engine=record["engine"],
        version=trace.get("version"), parent=trace.get("parent"), created=record["created"],
        summary=data.get("summary", ""), warnings=list(dict.fromkeys(map(str, warnings))),
        inputs=[_input(s) for s in trace.get("inputs", [])], sha256=actual,
        range=selection, points=points, channel=source.get("channel"),
        x=plot_x, y=plot_y,
        limits=limits, rows=len(data.get("rows", [])), axis=data.get("axis"),
        reverse=data.get("axes", {}).get("xReverse") is True,
    )


def _options(kind, values):
    if not isinstance(values, dict):
        raise ValueError("请提供有效的版面参数。")
    if kind == "panels":
        return figures.layout(values)
    if kind == "report":
        if values.keys() - {"template", "title", "note", "figures"}:
            raise ValueError("未知的报告选项。")
        template = values.get("template", "lab")
        if template not in ("lab", "comparison", "appendix"):
            raise ValueError("请重新选择报告用途。")
        images = values.get("figures", True)
        if type(images) is not bool:
            raise ValueError("报告插图选项无效。")
        return dict(template=template, title=artwork.plain(values.get("title", ""), 80, "报告标题"),
                    note=artwork.plain(values.get("note", ""), 500, "报告说明"), figures=images)
    supported = {"tiff", "eps", "docx", "transparent", "family", "footnote", "legend", "mono",
                 "reverse", "width", "dpi", "decimals", "font", "line", "appearance"}
    if values.keys() - supported or any(type(values[key]) is not bool for key in
                                       values.keys() & {"reverse", "legend", "mono"}):
        raise ValueError("不支持的图表设置，请重新选择版式。")
    for key in values.keys() & {"width", "dpi", "decimals", "font", "line"}:
        if type(values[key]) not in (int, float):
            raise ValueError(f"图表参数 {key} 必须是数值。")
    publication.style(values)
    return values


def _record(db, project, key):
    item = db.result(project, _valid_text(key, "结果"))
    if item["project"] != project or item["id"] != key:
        raise ValueError("项目或结果身份不匹配，请重新打开。")
    verify_calibration(db, item)
    return item


def _format_list(kind, style):
    if kind == "report":
        return ["HTML", *(["PNG · 150 dpi"] if style["figures"] else [])]
    names = ["PNG", "SVG", "PDF", "CSV", "XLSX", "JSON"]
    if kind == "publication":
        names += ["LaTeX", "HTML"]
    return names + [k.upper() for k in ("eps", "tiff", "docx") if style.get(k)]


@dataclass
class Proof:
    db: object
    kind: str
    overview: dict
    records: list
    style: dict
    links: list
    summary: dict

    @classmethod
    def open(cls, db, body):
        if set(body) - {"kind", "action", "project", "results", "options", "revision", "ticket"}:
            raise ValueError("导出只接受已归档的版本和版面选项，保存位置请在本机窗口选择。")
        kind = body.get("kind")
        if kind not in ("publication", "panels", "report"):
            raise ValueError("请选择图表包、多子图或样品报告。")
        project = _valid_text(body.get("project"), "样品")
        overview = db.overview(project)
        cfg = _options(kind, body.get("options", {}))
        ids = body.get("results")
        if kind == "panels":
            if ids is not None:
                raise ValueError("多子图使用各面板的结果版本。")
            ids = [p["result"] for p in cfg["panels"]]
        if (not isinstance(ids, list) or any(not isinstance(key, str) for key in ids)
                or (kind == "publication" and len(ids) != 1)
                or (kind == "report" and ((not ids and overview["results"]) or len(set(ids)) != len(ids)))):
            raise ValueError("请选择已归档的结果，每个报告版本仅勾选一次。")
        if not set(ids) <= {r["id"] for r in overview["results"]}:
            raise ValueError("有结果不属于当前样品，请刷新列表。")
        records = []
        summary = []
        revisions = {}
        links = dict.fromkeys(ids)
        source_ids = set() if ids else {a["id"] for a in overview["assets"]}
        samples = {project}
        local = {a["id"]:a for a in overview["assets"]}
        for key in ids:
            item = _record(db, project, key)
            row = _summary(item)
            revisions[key] = _hash([item["params"], row])
            if kind != "report":
                records.append(item)
            source_ids.add(item["asset"])
            for ref in row["inputs"]:
                if ref.get("id") in local:
                    source_ids.add(ref["id"])
                    if ref.get("sha256") and ref["sha256"] != local[ref["id"]]["sha256"]:
                        raise ValueError("结果的来源指纹与原件不一致，请从备份恢复后核对。")
            for ref in item["data"].get("paper_table", {}).get("sources", []):
                samples.add(ref.get("project") or project)
                if ref.get("project", project) == project:
                    links[ref["result"]] = None
            summary.append(row)
        if body.get("action") == "save":
            # Compare actual bytes, not just the metadata used for the preview.
            for source_id in source_ids:
                asset = db.asset(project, source_id)
                if sha256(asset["content"]).hexdigest() != local[source_id]["sha256"]:
                    raise ValueError("原件校验失败，请先检查备份。")
        layers = []
        if kind == "publication":
            data = spectrum_output.publication_data(records[0])
            layers = artwork.layers(data)
            batch = records[0]["params"].get("provenance", {}).get("batch", {})
            defaults = {**batch.get("publication", {}), **cfg}
            defaults.setdefault("reverse", data.get("axes", {}).get("xReverse", False))
            if data.get("spectral_view"):
                defaults.setdefault("mono", data["spectral_view"]["palette"] == "mono")
            if data.get("paper_table"):
                defaults.setdefault("docx", len(data["paper_table"]["headings"]) <= 63)
            # Preserve explicit negative options even when the record has a
            # different batch default. The same mapping goes to both renders.
            cfg = {**defaults, "appearance": artwork.validate(data, cfg.get("appearance", {}))}
        rows = {r["id"]: r for r in overview["results"]}
        overview = dict(overview, results=[rows[key] for key in reversed(ids)],
                        assets=[a for a in overview["assets"] if a["id"] in source_ids])
        for row in summary:
            row["file"] = local[row["asset"]]["name"]
        model = ["proof-1", kind, project, overview["name"], ids, cfg, revisions, overview["assets"]]
        revision = _hash(model)
        if body.get("action") != "preview" and body.get("revision") != revision:
            raise ValueError("来源、选区或版面与上次预览不一致，请重新预览。")
        desc = dict(kind=kind, project=project, name=overview["name"], revision=revision,
                    samples=len(samples),
                    assets=len(overview["assets"]), results=summary, layers=layers, options=cfg,
                    formats=_format_list(kind, cfg))
        return cls(db, kind, overview, records, cfg, list(links.items()), desc)

    def render(self, preview):
        if self.kind == "report":
            if not preview:
                return result_report(self.db, self.overview["id"], self.overview, proof=self.summary)
            return self.summary
        ranges = {}
        if self.kind == "panels":
            data = figures.package(self.style, self.records, self.overview["id"],
                                   [self.overview["name"]] * len(self.records), preview, ranges)
        else:
            table_info, objects = {}, {}
            data = publication.build(self.records[0], self.overview["name"], self.style, preview,
                                     table_info=table_info, objects=objects if preview else None)
            if objects:
                self.summary["objects"] = objects
            if preview and table_info:
                self.summary["table_layout"] = table_info
        if not preview:
            return data
        return dict(self.summary, image=base64.b64encode(data).decode("ascii"), ranges=ranges)


def report_intro(proof):
    cfg = proof["options"]
    mode = cfg["template"]
    label = {"lab": "实验记录", "comparison": "版本对照", "appendix": "论文附表"}[mode]
    title = escape(cfg["title"] or f"{proof['name']} · {label}")
    out = [f"<p>{label}　{escape(proof['name'])} · {proof['assets']} 份本样品原件 · "
           f"{len(proof['results'])} 个归档版本</p>"]
    if cfg["note"]:
        out.append(f"<article><b>作者说明</b><p>{escape(cfg['note'])}</p></article>")
    out.append(f"<aside>引用版本已冻结 · SHA-256 {proof['revision']}。"
               "外部副本交付状态请在原工具的导出历史中核对。</aside>")
    if mode == "comparison":
        out.append("<h2>方法与版本对照</h2><table><thead><tr><th>原件</th><th>方法</th>"
                   "<th>归档版本</th><th>选区</th><th>质控提示</th></tr></thead><tbody>")
    else:
        out.append("<h2>" + ("附表目录" if mode == "appendix" else "实验与结果目录") + "</h2><ol>")
    for i, row in enumerate(proof["results"], 1):
        link = f"<a href='#item-{i}'>{escape(row['name'])}</a>"
        file, version = escape(row["file"]), row["version"] or "未标明"
        if mode == "comparison":
            out.append(f"<tr><td>{file}</td><td>{link}</td><td>{version}</td><td>{_window(row)}</td>"
                       f"<td>{escape(' · '.join(row['warnings'])) or '未记录警告'}</td></tr>")
        else:
            out.append(f"<li>{link} · {file} · 版本 {version}</li>")
    out.append("</tbody></table>" if mode == "comparison" else "</ol>")
    if mode == "appendix":
        out.append("<style>table{border-block:2px solid #172536}th{background:white;"
                   "border-bottom:1px solid #172536}td{border:0}</style>")
    return title, "".join(out)


def _window(row):
    if row["range"]:
        lo, hi = row["range"]
        return escape(f"{lo} – {hi} {row['x'] or '未标明单位'} · {row['points']} 点")
    if row["limits"]:
        return escape("绘图范围 " + pack(row["limits"]))
    return escape(row["axis"] or "见方法及参数")


def report_entry(row):
    parent = escape(row["parent"] or "直接分析")
    return (f"<aside>结果 {escape(row['id'])} · 上游 {parent}<br>输出 SHA-256 {row['sha256']}<br>"
            f"{_window(row)}　{escape(row['y'] or '')}</aside>")

 

def workflow_review(store, group, config, summary, title):
    """Summarize the verified records covered by the existing workflow token."""
    versions = {}
    for item, row in zip(group["items"], summary["rows"], strict=True):
        if item["status"] == "done":
            versions[item["project"], row["结果"]] = item["sample"] + " / " + item["name"]
    for piece in summary.get("plate", []):
        item = group["items"][piece["item"]-1]
        versions[item["project"], piece["result"]] = item["sample"] + " / " + item["name"]
    for measurement in summary.get("quantitations", []):
        versions[group["project"], measurement["result"]] = measurement["label"]
    rows = []
    for (project, result), source in versions.items():
        record = _record(store, project, result)
        row = _summary(record)
        row["file"] = source
        if not row["range"] and row["method"] == "fit":
            values = record["params"]
            if "lo" in values and "hi" in values:
                row["limits"] = {"x": [values["lo"], values["hi"]]}
        rows.append(row)
    return dict(kind="workflow", revision=summary["token"], project=group["project"], name=title,
                results=rows, options=config["style"], formats=[
                    *[fmt.upper() for fmt in config["formats"]], "ZIP · PNG / SVG / PDF / CSV / XLSX"],
                ranges=summary.get("plate_ranges", {}), window=config["window"], axis=summary.get("axis"),
                samples=len({s["project"] for s in group["items"]}), assets=len(group["items"]),
                skipped=len(group["items"]) - summary["completed"])
