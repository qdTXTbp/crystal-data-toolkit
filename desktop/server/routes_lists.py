# -*- coding: utf-8 -*-
"""/api/lists —— 图注清单 / BibTeX / 数据自检（listkit 的三个能力）。

listkit 是纯 Python（无 GUI 依赖），所以这层只做参数到函数的翻译。
"""

__all__ = ["lists", "ROUTES"]

try:
    import listkit
except Exception:      # noqa: BLE001
    listkit = None


def _need():
    if listkit is None:
        raise RuntimeError("listkit 不可用")


def lists(body):
    """POST {op, ...}：
      · op=figure  → {prefix, items:[{key,caption}]} → 图注清单文本
      · op=bibtex  → {entries:[{type,key,...}]}      → .bib 文本
      · op=check   → {xs:[...], ys:[...]}            → 自检报告
    """
    _need()
    body = body or {}
    op = str(body.get("op") or "figure").lower()

    if op == "figure":
        reg = listkit.FigureRegistry(prefix=body.get("prefix") or "图")
        for it in body.get("items") or []:
            reg.add(it.get("key") or "", it.get("caption") or "")
        return {"text": reg.to_list(),
                "labels": reg.to_latex_labels(),
                "count": len(reg.items)}

    if op == "bibtex":
        return {"text": listkit.bibtex(body.get("entries") or [])}

    if op == "check":
        rep = listkit.data_check(body.get("xs") or [], body.get("ys") or [])
        return {"ok": rep.ok(), "text": rep.to_text(),
                "issues": rep.issues}

    raise ValueError("不认识的列表操作：%s" % op)


ROUTES = {
    ("POST", "/api/lists"): lists,
}
