"""HEAS public computed structures, one explicitly selected database per query.

https://heas.labs.gt.ac.cn/cn/document/api
https://heas.labs.gt.ac.cn/cn/document/legal
"""
from __future__ import annotations

import re
from urllib.parse import urlencode

from .reference_structures523 import _SUBSCRIPTS, _json, checked_cif

_HOST = "heas.labs.gt.ac.cn"
HOSTS = {"heas": (_HOST,)}
_BASE = "https://" + _HOST + "/api/v1/"
_NAMES = {"mp": "Materials Project", "alex": "Alexandria"}
_IDS = {"mp": re.compile(r"mp-[1-9][0-9]{0,14}"), "alex": re.compile(r"agm[0-9]{1,15}")}
_QUERY = re.compile(r"[a-zA-Z0-9 (),.-]{1,120}")
_BAD = re.compile(r"[\x00-\x1f\x7f-\x9f\ud800-\udfff\u2028-\u202e\u2066-\u2069]")


def _data(reply, expected):
    if (not isinstance(reply, dict) or reply.get("success") is not True
            or not isinstance(reply.get("data"), expected)):
        raise ValueError("HEAS 未返回完整记录，请检查检索词或稍后重试。")
    return reply["data"]


def _database(ident):
    if isinstance(ident, str):
        for db, pattern in _IDS.items():
            if pattern.fullmatch(ident):
                return db
    raise ValueError("请填写完整的 Materials Project 或 Alexandria 编号。")


def _rows(db, reply):
    rows = {}
    for row in _data(reply, list):
        if not isinstance(row, dict) or _database(row.get("mp_id")) != db:
            raise ValueError("HEAS 记录所属数据库不符。")
        ident, formula = row["mp_id"], row.get("formula")
        if (not isinstance(formula, str) or not formula.strip() or len(formula) > 120
                or _BAD.search(formula) or "<" in formula or ">" in formula):
            raise ValueError("HEAS 化学式无效，请核对来源。")
        formula = formula.strip()
        if ident in rows and rows[ident]["fields"]["化学式"] != formula:
            raise ValueError("同一编号出现不同化学式，请核对来源。")
        fields = {"化学式": formula, "原数据库": _NAMES[db], "记录编号": ident,
                  "结构类型": "计算结构", "获取平台": "HEAS",
                  "引用与许可": "https://" + _HOST + "/cn/document/legal"}
        if db == "mp" and row.get("type") in ("HEA", "TRA", "ELA"):
            fields["集合"] = row["type"]
        rows.setdefault(ident, dict(id=ident, title=f"{formula} · {ident}",
                                    summary=_NAMES[db] + " · 计算结构 · HEAS",
                                    fields=fields, format="cif", url="https://" + _HOST + "/cn/query"))
    return list(rows.values())


def search(source, query, limit, fetch):
    term = query.strip()
    db = "mp"
    if term.lower().startswith(("mp:", "alex:")):
        name, term = term.split(":", 1)
        db, term = name.lower(), term.strip()
    elif _IDS["alex"].fullmatch(term.lower()):
        db = "alex"
    # Only a chemical formula may use typographic subscripts. Identifiers
    # must be validated exactly as supplied, including the leading zeros.
    normalized = term.translate(_SUBSCRIPTS)
    by_id = bool(re.match(r"(?:mp-|agm[0-9])", normalized.lower()))
    if not by_id:
        term = normalized
    if not _QUERY.fullmatch(term) or not re.search("[a-zA-Z]", term):
        raise ValueError("HEAS 请用化学式或编号，例如 SiO2。用 alex:SiO2 查 Alexandria。")
    if by_id:
        ident = term.lower()
        if _database(ident) != db:
            raise ValueError("数据库与编号不一致。")
        entry = _data(_json(fetch(_BASE + "materials/" + ident)), dict)
        summary = entry.get("summary")
        if (entry.get("mp_id" if db == "mp" else "mat_id") != ident or
                not isinstance(summary, dict) or summary.get("mp_id", ident) != ident):
            raise ValueError("HEAS 返回的材料编号与查询不符。")
        row = dict(mp_id=ident, formula=entry.get("formula", summary.get("formula")), type=entry.get("type"))
        if summary.get("formula", row["formula"]) != row["formula"]:
            raise ValueError("HEAS 化学式与详情不一致。")
        reply = dict(success=True, data=[row])
    else:
        path = "search?" + urlencode({"q": term, "db": db, "limit": limit})
        reply = _json(fetch(_BASE + path))
    rows = _rows(db, reply)
    if not by_id:
        # The provider also returns substring matches such as La2CoSiO2.
        # Preserve the provider order within each group, and compare case
        # sensitively so Co and CO are never treated as the same formula.
        def exact(row):
            return row["fields"]["化学式"].translate(_SUBSCRIPTS) == term
        for row in rows:
            row["summary"] = ("化学式相同" if exact(row) else "相关结果") + " · " + row["summary"]
        rows.sort(key=exact, reverse=True)
    return rows[:limit]


def acquire(source, ident, fetch):
    db = _database(ident)
    reply = _json(fetch(_BASE + "materials/" + ident + "/cif"))
    record = _data(reply, dict)
    text = record.get("cif_content")
    if (record.get("mp_id") != ident or not isinstance(text, str)
            or not text.strip() or "\x00" in text):
        raise ValueError("HEAS 返回的 CIF 缺失或编号不符。")
    if db == "alex":
        line = text.lstrip().splitlines()[0]
        refs = re.findall(r"\bagm[0-9]+\b", line, re.I) if line.startswith("#") else []
        if any(code.lower() != ident for code in refs):
            raise ValueError("Alexandria CIF 的来源注释与编号不符。")
    raw = text.encode("utf-8")
    checked_cif(raw)
    return raw, "cif"
