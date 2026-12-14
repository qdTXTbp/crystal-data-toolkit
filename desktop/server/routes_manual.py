# -*- coding: utf-8 -*-
"""/api/manual —— 说明书全文（原版「帮助 → 使用说明」）。"""
import jws2csv as J


def manual(q):
    try:
        text = J.manual_text()
    except Exception as exc:      # noqa: BLE001
        raise RuntimeError("说明书取不到：%s" % exc)
    return {"chars": len(text), "text": text}


ROUTES = {
    ("GET", "/api/manual"): manual,
}
