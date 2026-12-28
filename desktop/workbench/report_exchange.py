"""Exchange a workflow output branch without data, local paths or analysis settings."""
from hashlib import sha256
import json
import re

from . import method_fields, report_nodes, workflows

_SCHEMA = "crystal.report/1"
_REQUIRED = {"schema", "technique", "channel", "operation", "kind", "formats", "width", "dpi", "mono"}
_OPTIONAL = {"group_by", "field", "lo", "hi"}


def _public_table(text):
    suffix = ".xml" if text.startswith("<") else ".tsv" if "\t" in text.splitlines()[0] else ".csv"
    rows = method_fields.exchange(text.encode(), suffix)
    if any(f["section"] != "report" or f["unit"] for f in rows):
        raise ValueError("报告参数请使用 report 分区，单位列留空。")
    values = {f["parameter"]: f["value"] for f in rows}
    if (not _REQUIRED <= values.keys() or values.keys() - _REQUIRED - _OPTIONAL
            or values["schema"] != _SCHEMA or values["mono"] not in ("true", "false")
            or any(not re.fullmatch("[1-9][0-9]*", values[k]) for k in ("width", "dpi", "channel"))):
        raise ValueError("请核对 crystal.report/1 参数表。通道从 1 开始，宽度和 dpi 为整数，mono 为 true 或 false。")
    src = values["operation"]
    style = dict(width=int(values["width"]), dpi=int(values["dpi"]), mono=values["mono"] == "true")
    options = {}
    if "lo" in values or "hi" in values:
        if not all(re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?",
                                values.get(k, "")) for k in ("lo", "hi")):
            raise ValueError("请同时填写有效的峰位窗口起点和终点。")
        options["window"] = [float(values[k]) for k in ("lo", "hi")]
    if "field" in values:
        options["field"] = values["field"]
    output = []
    if "group_by" in values:
        output.append(dict(op="statistics", **{"from": src}, options=dict(group_by=values["group_by"], **options)))
        src, options = "statistics", {}
    output.extend([
        {"op": "layout", "from": src, "options": style},
        {"op": "report", "from": "layout", "options": dict(kind=values["kind"], **options)},
        {"op": "export", "from": "report", "options": {"formats": values["formats"].split("|")}},
    ])
    return dict(schema=_SCHEMA, kind=values["technique"], channel=int(values["channel"])-1, output=output)


def _parse(text):
    if not isinstance(text, str) or len(text.encode()) > 65536:
        raise ValueError("请粘贴不超过 64 KiB 的报告模板。")
    text = text.lstrip("\ufeff").strip()
    if not text:
        raise ValueError("报告模板内容为空。")
    if not text.startswith("{"):
        return _public_table(text)
    try:
        doc = json.loads(text, object_pairs_hook=method_fields._unique)
    except (json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("报告模板 JSON 格式错误。") from exc
    if (not isinstance(doc, dict) or set(doc) != {"schema", "kind", "channel", "output"}
            or doc["schema"] != _SCHEMA or type(doc["channel"]) is not int):
        raise ValueError("仅接受 crystal.report/1 报告模板，不能含项目数据或授权。")
    return doc


def handle(body):
    if not isinstance(body, dict) or body.get("action") not in ("export", "preview"):
        raise ValueError("请选择导出或预览报告模板。")
    preview = body["action"] == "preview"
    if set(body) != ({"spec", "action", "text"} if preview else {"spec", "action"}):
        raise ValueError("报告模板交换参数不完整或含额外字段。")
    spec = workflows.validate(body["spec"])
    if preview:
        doc = _parse(body["text"])
        if doc["kind"] != spec["kind"] or doc["channel"] != spec["channel"]:
            raise ValueError("报告模板的原件类型或通道与当前工作流不同。")
        # Validate references and layout against the destination's actual graph.
        spec = workflows.validate(dict(spec, schema=3 if spec["schema"]==3 else 2, output=doc["output"]))
    if "output" not in spec:
        raise ValueError("请先连接并应用报告输出节点。")
    output = spec["output"]
    layout, report, export = output[-3:]
    style = layout["options"]
    removed = style.pop("footnote", None) is not None
    public = dict(schema=_SCHEMA, kind=spec["kind"], channel=spec["channel"], output=output)
    text = json.dumps(public, ensure_ascii=False, allow_nan=False, sort_keys=True, indent=2)
    description = [report_nodes.TYPES[report["options"]["kind"]], output[0]["from"],
                   f"{style['width']} mm", f"{style['dpi']} dpi", "黑白" if style["mono"] else "彩色",
                   " / ".join(export["options"]["formats"])]
    if "plate" in style:
        description.append(f"{len(style['plate']['panels'])} 张子图")
    options = output[0]["options"] if len(output) == 4 else report["options"]
    if "group_by" in options:
        from .workflow_statistics import GROUPS
        description.append("按" + GROUPS[options["group_by"]] + "分组")
    if "window" in options:
        unit = {"xrd": "° 2θ", "uvvis": "nm"}.get(spec["kind"], "cm⁻¹")
        description.append(f"{options['window'][0]}–{options['window'][1]} {unit}")
    if "field" in options:
        description.append(options["field"])
    return dict(text=text, sha256=sha256(text.encode()).hexdigest(), output=output,
                kind=spec["kind"], channel=spec["channel"], summary=" · ".join(description),
                removed_footnote=removed)
