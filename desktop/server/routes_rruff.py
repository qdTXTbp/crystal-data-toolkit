# -*- coding: utf-8 -*-
"""Local RRUFF search and package management. Only a missing ZIP needs a download."""

__all__ = ["rruff", "ROUTES"]

import os
import json
import re
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock

import jws2csv as J
from workbench import first_run


_pack_changes = Lock()


def _indexed(path):
    if not first_run._plain(path):
        return False
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            J.rruff_index_row(stream.readline(J._RRUFF_INDEX_LIMIT + 1))
        return True
    except (OSError, ValueError):
        return False


def _existing(archive, index, *, rebuild=False):
    """Verify the ZIP first. Only an explicit rebuild may replace the old index."""
    if (not first_run._plain(archive.parent, folder=True) or not first_run._plain(archive)
            or not first_run._plain(index) or not 0 < archive.stat().st_size <= 512 * 1024**2
            or not rebuild and not _indexed(index)):
        raise ValueError("本地数据包或索引无效。请核对 ZIP 并重建索引。")
    def identity(path):
        s = path.lstat()
        return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns
    before = identity(archive), identity(index)
    with TemporaryDirectory(dir=archive.parent) as work:
        check = Path(work) / index.name
        try:
            first_run.Installer().verify(archive, check)
        except Exception as exc:
            raise ValueError("本地 ZIP 校验失败，已保留原文件。请核对数据包。") from exc
        if before != (identity(archive), identity(index)):
            raise ValueError("参考库已更改，请刷新数据包清单。")
        if rebuild:
            check.replace(index)
            return
        with index.open(encoding="utf-8-sig") as old, check.open(encoding="utf-8-sig") as new:
            if any(old.readline() != line for line in new) or old.readline():
                raise ValueError("本地索引与 ZIP 不一致，请重建索引。")


def _install(key):
    """Keep the synchronous API, sharing setup's verified, no-clobber installer."""
    archive = Path(J.rruff_zip_path(key))
    index = Path(J.rruff_index_path(key))
    if not first_run._plain(archive.parent, folder=True):
        raise ValueError("请核对本机 RRUFF 数据包文件夹。")
    have_zip, have_index = os.path.lexists(archive), os.path.lexists(index)
    if have_zip and not first_run._plain(archive):
        raise ValueError("本机 RRUFF 数据包必须是普通 ZIP 文件。")
    if have_index:
        if not have_zip:
            raise ValueError("仅有索引，未找到对应的 ZIP。请先核对数据包，已有文件不会被覆盖。")
        _existing(archive, index)
        outcome = "ready"
    else:
        service = first_run.installer
        # A lone ZIP always takes the offline path. A verification failure
        # must never silently trigger a replacement download.
        request = (dict(action="repair_index", key=key, confirm=True) if have_zip else
                   dict(action="install", keys=[key], online=True, confirm=True))
        with service.lock:
            if archive.parent != Path(first_run.settings.data_root()) / "RRUFF数据包":
                raise ValueError("数据目录已更改，请刷新数据包清单。")
            service.handle(request)
            # Hold references to this job only, and release the lock before
            # waiting: the installer needs it for progress and cancellation.
            worker, task = service.worker, service.task
        worker.join()
        if task["state"] == "cancelled":
            raise ValueError("已取消，未完成数据包安装。")
        if task["state"] != "finished" or key not in task["done"]:
            if have_zip:
                raise ValueError("本地 ZIP 校验或建索引失败，已保留原件，未重新下载。")
            raise ValueError("下载、校验或建索引失败。可在检索面板点「导入 ZIP」，选择原名文件。")
        outcome = "repaired" if have_zip else "installed"
    count = len(J._read_index(key) or ())
    if not count or not first_run._plain(archive) or not _indexed(index):
        raise ValueError("数据包暂不可检索，请刷新清单并核对索引。")
    return dict(op="download", key=key, saved=str(archive), indexed=True, count=count,
                outcome=outcome)


def _pack_rows():
    """数据包清单：是否下载、是否已索引、体积。"""
    rows = []
    for pkg in J.all_packages():
        key = pkg.get("key")
        zip_path = J.rruff_zip_path(key)
        idx_path = J.rruff_index_path(key)
        have = first_run._plain(Path(zip_path))
        rows.append({
            "key": key,
            "label": pkg.get("label") or key,
            "kind": pkg.get("kind") or "拉曼",
            "downloaded": have,
            "indexed": _indexed(Path(idx_path)),
            "zip_mb": round(os.path.getsize(zip_path) / 1048576.0, 1) if have else 0.0,
        })
    return rows


def rruff_packs(q):
    """List locally or request a single package operation."""
    op = str(q.get("op", ["list"])[0]).lower()

    if op == "list":
        rows = _pack_rows()
        return {"op": "list", "count": len(rows), "packages": rows}

    if not _pack_changes.acquire(blocking=False):
        raise ValueError("数据包正在处理，请稍后刷新清单。")
    try:
        if first_run.installer.status()["state"] == "running":
            raise ValueError("可选组件正在安装，请稍后重试。")
        return _change(op, q)
    finally:
        _pack_changes.release()


def _change(op, q):

    if op == "rebuild":
        keys = J.rruff_available_keys()
        if not keys:
            raise ValueError("还没有下载任何 RRUFF 数据包")
        done, failed = [], []
        for key in keys:
            try:
                archive, index = Path(J.rruff_zip_path(key)), Path(J.rruff_index_path(key))
                if os.path.lexists(index):
                    _existing(archive, index, rebuild=True)
                else:
                    first_run.Installer().repair_index((archive, index))
                done.append(key)
            except Exception:
                failed.append(key)
        return {"op": "rebuild", "count": len(done), "packages": done, "failed": failed}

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

        return _install(key)

    raise ValueError("不认识的操作：%s" % op)


def _edition(key):
    values=[]
    for path in (Path(J.rruff_zip_path(key)), Path(J.rruff_index_path(key))):
        if not first_run._plain(path) or not first_run._plain(path.parent,folder=True):
            return None
        stat=path.lstat()
        values.append((stat.st_dev,stat.st_ino,stat.st_size,stat.st_mtime_ns))
    return values


def _entry_key(key, edition, pos, row):
    # The client cannot supply a path, filename, package URL, or extraction
    # target. A repaired/replaced index invalidates previous row positions.
    data=json.dumps([key,edition,pos,row],ensure_ascii=False,separators=(",",":"))
    return "pack-{}-{}-{}".format(sha256(key.encode()).hexdigest()[:16],pos,
                                   sha256(data.encode()).hexdigest())


def reference_member(ticket):
    from workbench import rruff_formats
    match=re.fullmatch(r"pack-([a-f0-9]{16})-(\d{1,7})-[a-f0-9]{64}",ticket)
    if not match:
        raise ValueError("请重新选择本机数据包中的记录。")
    pos=int(match[2])
    with _pack_changes:
        for package in _pack_rows():
            key=package["key"]
            if (sha256(key.encode()).hexdigest()[:16]!=match[1]
                    or not package["downloaded"] or not package["indexed"]):
                continue
            edition=_edition(key)
            rows=J._read_index(key)
            if not edition or not rows or pos>=len(rows) or _entry_key(key,edition,pos,rows[pos])!=ticket:
                break
            row=rows[pos]
            path=Path(J.rruff_zip_path(key))
            name,raw=rruff_formats.zip_listing(path, exact_member=row[4])
            if edition!=_edition(key) or list(row)!=J.rruff_archive_row(row[4],raw[:J.RRUFF_HEADER_BYTES]):
                break
            return key,path.name,row,name,raw
    raise ValueError("数据包或索引已变化，请刷新列表或重建索引后重新选择。")


def _reference_page(query, local, through):
    """Internal feed only. Keep the public GET contract and export path intact."""
    from workbench import rruff_site, rruff_formats
    matches = rruff_site.filter_terms(query)
    rows = []
    pending = 0
    for package in local:
        if not package["indexed"]:
            pending += 1
            continue
        key = package["key"]
        try:
            index = J._read_index(key)
        except (OSError, ValueError):
            index = None
        if index is None:
            pending += 1
            continue
        edition=_edition(key)
        for pos, row in enumerate(index):
            name,rid,wave,kind,member=row
            if not matches(" ".join(str(v or "") for v in (name, rid, wave, kind, member)).casefold()):
                continue
            try:
                meta = rruff_formats._identity(Path(member).name, "", "samples")
            except ValueError:
                continue
            precise = meta["record"]
            if precise and rid and not (rruff_site.same_record(rid, precise) or
                                        rruff_site.same_record(precise, rid)):
                # An inconsistent archive row cannot be attributed to a sample.
                continue
            record = max((rid or "", precise), key=len)
            if rruff_site.SAMPLE.fullmatch(query) and not rruff_site.same_record(query, record):
                continue
            rows.append(dict(package=key, name=name, id=record, wavelength=wave or meta["wavelength"],
                             entry=_entry_key(key,edition,pos,row) if edition else None,
                             type=kind, direction=meta["direction"],
                             member_sha256=sha256(member.encode()).hexdigest()))
            if len(rows) >= through:
                return dict(rows=rows, count=len(rows), unindexed=pending)
    return dict(rows=rows, count=len(rows), unindexed=pending)


def rruff(q):
    """q=矿物名 → 命中的 RRUFF 谱条目（名称 / 编号 / 波长 / 类型）。

    export=1 时把命中的谱导入 参考谱库，返回导入后的路径。
    """
    pkgs = _pack_rows()
    query = str(q.get("q", [""])[0]).strip()
    if not query:
        # 不带查询时给"数据包清单"，让界面先显示有哪些包
        return {"query": "", "packages": pkgs, "count": 0, "rows": []}

    local = [p for p in pkgs if p["downloaded"]]
    # JSON/HTTP query values are lists. Only the in-process desktop feed can
    # request enough records to page beyond the original 200-row response.
    if q.get("_files") is True:
        return _reference_page(query, local, q["_through"])
    if not local:
        raise ValueError("本机尚无 RRUFF 数据包。请从「数据包清单」选择下载，或点「导入 ZIP」选择本机文件。")
    keys = [p["key"] for p in local if p["indexed"]]

    rows = J.rruff_search(query, keys)
    out = [{"package": r[0], "name": r[1], "id": r[2],
            "wavelength": r[3], "type": r[4],
            "member_sha256": sha256(str(r[5]).encode()).hexdigest() if len(r)>5 else ""}
           for r in rows[:200]]

    result = {"query": query, "count": len(rows), "rows": out,
              "packages": pkgs, "unindexed": len(local) - len(keys)}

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
