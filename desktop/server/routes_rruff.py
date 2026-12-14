# -*- coding: utf-8 -*-
"""/api/rruff —— 本地 RRUFF 数据包检索 + 导出到参考谱库。

数据包 zip 与索引 CSV 都在 工具数据/RRUFF数据包，所以完全离线。
以前只有 Tkinter 版能用，Flutter 版没有入口。
"""

__all__ = ["rruff", "ROUTES"]

import os

import jws2csv as J


def _packages():
    out = []
    for pkg in J.all_packages():
        key = pkg.get("key")
        have = os.path.exists(J.rruff_zip_path(key))
        idx = os.path.exists(J.rruff_index_path(key))
        out.append({"key": key, "label": pkg.get("label") or key,
                    "kind": pkg.get("kind") or "拉曼",
                    "downloaded": have, "indexed": idx})
    return out


def _pack_rows():
    """数据包清单：是否下载、是否已索引、体积。"""
    rows = []
    for pkg in J.all_packages():
        key = pkg.get("key")
        zip_path = J.rruff_zip_path(key)
        idx_path = J.rruff_index_path(key)
        have = os.path.exists(zip_path)
        rows.append({
            "key": key,
            "label": pkg.get("label") or key,
            "kind": pkg.get("kind") or "拉曼",
            "downloaded": have,
            "indexed": os.path.exists(idx_path),
            "zip_mb": round(os.path.getsize(zip_path) / 1048576.0, 1) if have else 0.0,
        })
    return rows


def rruff_packs(q):
    """数据包管理：list / rebuild / delete / download。

    全部复用 jws2csv 的现成实现（rruff_index / rruff_download），
    这里只负责把结果翻译成 JSON。删除必须显式 confirm=1。
    """
    op = str(q.get("op", ["list"])[0]).lower()

    if op == "list":
        return {"op": "list", "count": len(_pack_rows()), "packages": _pack_rows()}

    if op == "rebuild":
        keys = J.rruff_available_keys()
        if not keys:
            raise ValueError("还没有下载任何 RRUFF 数据包")
        done = []
        for key in keys:
            try:
                J.rruff_index(key, rebuild=True)
                done.append(key)
            except Exception as exc:      # noqa: BLE001
                done.append("%s(失败：%s)" % (key, exc))
        return {"op": "rebuild", "count": len(done), "packages": done}

    if op in ("delete", "download"):
        key = str(q.get("key", [""])[0]).strip()
        if not key:
            raise ValueError("要给一个数据包 key")
        if key not in [p["key"] for p in J.all_packages()]:
            raise ValueError("不认识的数据包：%s" % key)

        if op == "delete":
            if str(q.get("confirm", ["0"])[0]) not in ("1", "true", "yes"):
                raise ValueError("删除数据包要带 confirm=1")
            removed = []
            for path in (J.rruff_zip_path(key), J.rruff_index_path(key)):
                if os.path.exists(path):
                    os.remove(path)
                    removed.append(os.path.basename(path))
            return {"op": "delete", "key": key, "removed": removed}

        path = J.rruff_download(key)
        return {"op": "download", "key": key, "saved": path}

    raise ValueError("不认识的操作：%s" % op)


def rruff(q):
    """q=矿物名 → 命中的 RRUFF 谱条目（名称 / 编号 / 波长 / 类型）。

    export=1 时把命中的谱导入 参考谱库，返回导入后的路径。
    """
    if not (q.get("packages") is None and q.get("q") is None):
        pass
    query = str(q.get("q", [""])[0]).strip()
    if not query:
        # 不带查询时给"数据包清单"，让界面先显示有哪些包
        pkgs = _packages()
        return {"query": "", "packages": pkgs, "count": 0, "rows": []}

    keys = J.rruff_available_keys()
    if not keys:
        raise ValueError("还没有下载任何 RRUFF 数据包（工具数据/RRUFF数据包）")

    rows = J.rruff_search(query, keys)
    out = [{"package": r[0], "name": r[1], "id": r[2],
            "wavelength": r[3], "type": r[4]} for r in rows[:200]]

    result = {"query": query, "count": len(rows), "rows": out,
              "packages": _packages()}

    if str(q.get("export", ["0"])[0]) in ("1", "true", "yes"):
        saved, matched = J.rruff_export_matches(query, keys)
        result["exported"] = saved
        result["exported_count"] = len(saved)
        result["matched"] = matched

    return result


ROUTES = {
    ("GET", "/api/rruff"): rruff,
    ("GET", "/api/rruff/packs"): rruff_packs,
}
