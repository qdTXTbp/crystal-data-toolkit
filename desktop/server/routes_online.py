# -*- coding: utf-8 -*-
"""/api/rod —— 在线谱库（ROD）检索与下载。

**直接复用原工具（jws2csv）的实现**：rod_search / rod_meta / db_download，
不在这里重写网络与解析逻辑。这样两个版本行为一致，也省一份维护。
本机网络若到不了 ROD，会把原工具的错误原样返回（"网络请求失败（重试 3 次）…"）。
"""
__all__ = ["rod_search", "rod_meta", "rod_download", "ROUTES"]

import jws2csv as J


def _net(fn, *args, **kwargs):
    """把网络层的各种异常翻成人话：超时/断网/服务端 5xx 分别说清楚。"""
    import socket
    import urllib.error
    try:
        return fn(*args, **kwargs)
    except socket.timeout:
        raise ValueError("联网超时：ROD 服务器没在 8 秒内响应。检查网络或改用本地 RRUFF 数据包。")
    except urllib.error.URLError as exc:
        reason = getattr(exc, "reason", exc)
        raise ValueError("连不上外网（ROD 需要联网）：%s" % reason)
    except Exception as exc:      # noqa: BLE001
        msg = str(exc)
        if "timed out" in msg.lower() or "timeout" in msg.lower():
            raise ValueError("联网超时：%s" % msg)
        raise

def _rows(raw):
    """把 rod_search 的返回整理成前端能直接显示的形状。"""
    out = []
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        out.append({
            "id": item.get("id") or item.get("rod_id") or "",
            "name": item.get("mineral") or item.get("name") or "",
            "wavelength": item.get("wavelength") or "",
            "type": item.get("type") or "",
            "url": item.get("url") or "",
        })
    return out


def rod_search(q):
    query = str(q.get("q", [""])[0]).strip()
    if not query:
        raise ValueError("先给一个矿物名或编号")
    rows = _rows(_net(J.rod_search, query, timeout=10))
    return {"query": query, "count": len(rows), "rows": rows}


def rod_meta(q):
    rid = str(q.get("id", [""])[0]).strip()
    if not rid:
        raise ValueError("先给一个 ROD 编号，例如 R060022")
    return {"id": rid, "meta": _net(J.rod_meta, rid, timeout=12)}


def rod_download(body):
    body = body or {}
    rid = str(body.get("id") or "").strip()
    if not rid:
        raise ValueError("先给一个 ROD 编号")
    name = str(body.get("name") or "").strip()
    saved = _net(J.db_download, rid, mineral=name or None, timeout=30)
    return {"id": rid, "saved": saved}


ROUTES = {
    ("GET", "/api/rod/search"): rod_search,
    ("GET", "/api/rod/meta"): rod_meta,
    ("POST", "/api/rod/download"): rod_download,
}
