"""Shared inputs and deterministic previews for the publication methods.

Only the Python registry controls execution. Method and column names are data,
never expressions or module paths. Method options can travel in older archives.
"""
from __future__ import annotations

import base64
import csv
import json
from dataclasses import dataclass
from hashlib import sha256
import math
from typing import Callable

from . import analysis
from .store import input_record, pack

MISSING = frozenset(("", "—", "…", "na", "n/a", "null", "nan", ".", "?", "缺失", "未测", "未测定"))


def missing(value):
    return value is None or str(value).strip().casefold() in MISSING


def numeric(value, name, *, optional=False, low=None, high=None):
    if optional and missing(value):
        return None
    try:
        if isinstance(value, bool):
            raise ValueError()
        out = float(value)
        if not math.isfinite(out):
            raise ValueError()
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError(f"{name}需为有限数值，请检查缺失值、单位和检出限。") from exc
    if (low is not None and out < low) or (high is not None and out > high):
        raise ValueError(f"{name}超出范围（{low if low is not None else '−∞'} 至 {high if high is not None else '∞'}）。")
    return out


def string(value, name, limit=140):
    if not isinstance(value, str) or not value.strip() or len(value) > limit or any(ord(c) < 32 for c in value):
        raise ValueError(f"{name}应为 1 至 {limit} 个可见字符。")
    return value.strip()


def table(asset, *, headings_only=False):
    if asset.get("kind") != "table":
        raise ValueError("请选择数据表。首行需要唯一的列名和明确的单位。")
    try:
        meta = json.loads(asset.get("metadata") or "{}")
        if "sheet" in meta:
            from .tables import original
            if asset.get("suffix") == ".xlsx":
                source = iter(original(asset, meta))
            else:
                from io import BytesIO, TextIOWrapper
                source = csv.reader(TextIOWrapper(BytesIO(asset["content"]), encoding="utf-8-sig",
                                                  newline=""), strict=True)
            if meta["sheet"]["header"]:
                raw = next(source, [])
            else:
                raw = [f"C{i+1}" for i in range(len(meta["sheet"]["columns"]))]
        else:
            source = iter(analysis.table_rows(asset))
            raw = next(source, [])
        if not raw or len(raw) > 4096:
            raise ValueError("首行应包含 1 至 4096 个字段。")
        headers = [string(str(x) if x is not None else "", f"第 {i+1} 列名称") for i, x in enumerate(raw)]
        if len(set(headers)) != len(headers):
            raise ValueError("列名重复，请先在数据表内区分同名列，保存派生版本后重试。")
        if headings_only:
            return headers, []
        rows = []
        for i, values in enumerate(source, 2):
            if len(values) != len(headers):
                raise ValueError(f"第 {i} 行有 {len(values)} 列，表头有 {len(headers)} 列。请检查分隔符和缺失字段。")
            if len(rows) >= 500000 or (len(rows)+1)*len(headers) > 4500000:
                raise ValueError("数据表超过 50 万行或 450 万个单元格，请按实验分组或使用体数据输入。")
            rows.append(dict(zip(headers, values)))
        if not rows:
            raise ValueError("数据表中只有表头，请添加观测记录。")
        return headers, rows
    except csv.Error as exc:
        raise ValueError("数据表文本格式有误，请核对分隔符和引号。") from exc


def field(key, title, kind="column", default=None, *, choices=None, optional=False, low=None, high=None,
          aliases=(), help="", group="输入", unique=True):
    result = dict(key=key, title=title, type=kind, optional=optional, group=group, unique=unique)
    if default is not None:
        result["default"] = default
    if choices is not None:
        result["choices"] = choices
    if low is not None:
        result["low"] = low
    if high is not None:
        result["high"] = high
    if aliases:
        result["aliases"] = aliases
    if help:
        result["help"] = help
    return result


@dataclass(frozen=True)
class Method:
    label: str
    papers: tuple
    fields: tuple
    run: Callable
    draw: Callable | None
    hint: str
    kind: str = "table"
    template: bool = True
    height: Callable | None = None
    attachments: Callable | None = None
    extra: Callable | None = None
    manual: bool = False
    stream: bool = False


@dataclass
class Context:
    store: object
    project: str
    asset: dict
    headers: list
    rows: list
    inputs: list

    def source(self, key, kind):
        if key == self.asset["id"]:
            raise ValueError("请选择不同的来源文件。")
        linked = self.store.asset(self.project, string(key, "来源编号", 64))
        if linked["kind"] != kind:
            raise ValueError("关联文件类型与本次要求不符。")
        if all(x["id"] != key for x in self.inputs):
            self.inputs.append(input_record(linked))
        return linked


def _registry():
    from . import research_gem, research_crystal, research_images, research_pressure, research_spectra, research_modes, research_geo, research_isotopes, research_volume
    methods = {}
    for module in (research_gem, research_crystal, research_images, research_pressure, research_spectra, research_modes, research_geo, research_isotopes, research_volume):
        for op, spec in module.methods().items():
            if op in methods:
                raise RuntimeError(f"Duplicate operation {op}")
            methods[op] = spec
    return methods


def options_for(op, values, headers=None):
    spec = METHODS[op]
    if not isinstance(values, dict) or set(values) - {f["key"] for f in spec.fields}:
        raise ValueError("参数与分析方法不匹配，请重新打开参数面板。")
    output = {}
    used = set()
    for f in spec.fields:
        key, label, kind = f["key"], f["title"], f["type"]
        v = values.get(key, f.get("default"))
        if v is None or v == "":
            if f["optional"]:
                continue
            raise ValueError(f"请指定{label}。")
        if kind in ("number", "integer"):
            v = numeric(v, label, low=f.get("low"), high=f.get("high"))
            if kind == "integer":
                if not v.is_integer():
                    raise ValueError(f"{label}必须为整数。")
                v = int(v)
        elif kind == "bool":
            if type(v) is not bool:
                raise ValueError(f"{label}选项无效。")
        elif kind == "choice":
            if not isinstance(v, str) or v not in f["choices"]:
                raise ValueError(f"请重新选择{label}。")
        elif kind in ("columns", "column"):
            seq = [v] if kind == "column" else v
            if not isinstance(seq, list) or not seq or len(seq) > 4096:
                raise ValueError(f"请选择{label}。")
            for item in seq:
                string(item, label)
                if headers is not None and item not in headers:
                    raise ValueError(f"未找到列“{item}”，请核对表头。")
                if f["unique"]:
                    if item in used:
                        raise ValueError(f"请为{label}指定不同的列。")
                    used.add(item)
        elif kind == "text" or kind == "source":
            v = string(v, label, 320)
        elif kind == "sources":
            if (not isinstance(v, list) or len(v) > 32 or any(not isinstance(key, str) or
                    not 1 <= len(key) <= 64 for key in v) or len(set(v)) != len(v)):
                raise ValueError(f"{label}最多选 32 份，不能重复。")
        elif kind in ("shapes", "images", "filters", "samples", "doublets"):
            if not isinstance(v, list):
                raise ValueError(f"{label}格式有误。")
        else:
            raise ValueError(f"{label}字段类型无效。")
        output[key] = v
    return output


def approval_terms(operation, options):
    """Acquisition facts and exclusions must be confirmed for each new run."""
    if operation not in {"emission_cie", "mossbauer", "tw_concordia", "luhf_isochron"}:
        return []
    def value(key):
        spec = next(f for f in METHODS[operation].fields if f["key"] == key)
        v = options.get(key, spec.get("default"))
        return spec.get("choices", {}).get(v, v) if v is not None else "未指定"
    if operation == "emission_cie":
        terms = [f"已扣暗信号、校正光谱响应，谱量为{value('quantity')}。",
                 f"观察者为 {value('observer')}，积分范围为 {value('band')}。"]
        if options.get("excitation_nm") is not None:
            terms.append(f"激发波长为 {value('excitation_nm')} nm。")
        return terms
    if operation == "mossbauer":
        return [f"速度轴已校准，参照物和温度为 {value('reference')}。",
                f"原轴零速度位置为 {value('zero')}，速度系数为 {value('factor')} mm/s 每原轴单位。"]
    terms = [f"输入不确定度为{value('uncertainty')}，{value('correlation')}。",
             f"校正方式为{value('correction')}。"]
    if options.get("correction") == "common":
        terms.append(f"普通铅初始比值 {value('common_pb')} ± {value('sigma_common')}（1σ）。")
    for key, text in [("correction_note","校正说明"),("select_group","仅拟合组"),
                      ("include","按此列选择测点"),("exclude_ids","另排除测点"),
                      ("exclude_note","排除依据"),("constants_note","常数说明")]:
        if options.get(key):
            terms.append(f"{text}　{value(key)}")
    return terms


def check_table_spec(asset, spec):
    """Validate roles by heading even for CSVs with no saved sheet mapping."""
    op=spec["operation"]
    if op not in TEMPLATES or METHODS[op].kind!="table":
        raise ValueError("当前方法不能复用为数据表模板。")
    headers,_=table(asset,headings_only=True)
    options_for(op,spec["options"],headers)


def prepare(db, project, asset, op, values, inputs):
    spec = METHODS[op]
    if asset["kind"] != spec.kind:
        raise ValueError(f"请先打开{analysis.KINDS[spec.kind]}原件。")
    headers, rows = table(asset, headings_only=spec.stream) if spec.kind == "table" else ([], [])
    params = options_for(op, values, headers)
    context = Context(db, project, asset, headers, rows, inputs)
    data = spec.run(context, params)
    if not data.get("rows") or not data.get("summary"):
        raise ValueError("计算没有可保存的结果，请调整数据或参数。")
    data["research"] = dict(operation=op, revision=1, papers=list(spec.papers),
                            label=spec.label, figure=spec.draw is not None)
    data.setdefault("warnings", [])
    data.setdefault("series", [])
    return params, data


def digest(op, inputs, params, data):
    return sha256(pack([op, inputs, params, data]).encode("utf-8")).hexdigest()


def route(db, body):
    from .publication import render, style
    from .result_tables import matrix
    op = body.get("operation")
    if not isinstance(op, str) or op not in METHODS:
        raise ValueError("请选择已登记的科研方法。")
    spec = METHODS[op]
    pid = body.get("project")
    asset = db.asset(pid, body["asset"])
    if asset["kind"] != spec.kind:
        raise ValueError(f"请先选择{analysis.KINDS[spec.kind]}。")
    if body.get("action") == "fields":
        head = table(asset, headings_only=True)[0] if spec.kind == "table" else []
        extra = spec.extra(db, asset) if spec.extra else {}
        return dict(title=spec.label, columns=head, fields=spec.fields, hint=spec.hint,
                    source=asset["name"], sha256=asset["sha256"], manual=spec.manual, **extra)
    if body.get("action") != "preview":
        raise ValueError("请先选择参数或预览。")
    inputs = [input_record(asset)]
    options, data = prepare(db, pid, asset, op, body.get("options", {}), inputs)
    token = digest(op, inputs, options, data)
    data["_interactive_preview"] = True
    head, rows = matrix(data)
    preview = render(data, head, rows, style({"width": 165}), True)["figure.png"]
    return dict(options=options, summary=data["summary"], warnings=data["warnings"],
                headers=head, rows=rows[:200], count=len(rows), review_sha256=token,
                figure=base64.b64encode(preview).decode("ascii"), inputs=inputs,
                interaction=data.get("interaction"))


METHODS = _registry()
LABELS = {key: value.label for key, value in METHODS.items()}
TEMPLATES = frozenset(key for key, value in METHODS.items() if value.template)
