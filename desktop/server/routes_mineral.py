# -*- coding: utf-8 -*-
"""/api/mineral —— 内置矿物信息库检索（原版「矿物信息与拉曼峰归属库」）。"""
import jws2csv as J


def mineral(q):
    kw = str(q.get("q", [""])[0]).strip()
    mode = str(q.get("mode", ["name"])[0])
    if not kw:
        raise ValueError("给一个矿物名或元素符号")
    hits = J.mineral_search(kw, mode=mode)
    out = []
    for rec in (hits or [])[:20]:
        # 记录字段是 en / cn / formula / system / bands（不是 name）
        item = {"en": rec.get("en"), "cn": rec.get("cn"),
                "formula": rec.get("formula"), "system": rec.get("system"),
                "bands": [{"x": round(float(x), 1), "note": note}
                          for x, note in (rec.get("bands") or [])]}
        out.append(item)
    return {"q": kw, "mode": mode, "count": len(out), "items": out}


ROUTES = {
    ("GET", "/api/mineral"): mineral,
}
