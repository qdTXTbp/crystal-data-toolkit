"""Local-first reference desk. No Internet calls except confirmed single-provider actions."""
from __future__ import annotations

from contextlib import closing
import csv
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import re
import secrets
import sqlite3
from threading import Lock
import time

from . import reference_feed523 as feed, reference_online523 as online
from .reference_cache523 import MemoryReads, key as read_key
from .reference_directory523 import DIRECTORY, OPTIMADE, official_url, reader_url
from .store import now, pack

_KINDS = {"source","online","mineral","peak","gem","cif","lesson","guide","package"}
_FORMATS = {"csv","json","yml","cif"}
_CACHE = {}
_LOCK = Lock()
_SEARCH = MemoryReads()
# Coalesce simultaneous previews. Only _CACHE retains the five approved files.
_PREVIEWS = MemoryReads(size=0)


def _word(value, size, label, empty=False):
    if (not isinstance(value,str) or len(value)>size or (not empty and not value.strip())
            or any(ord(c)<32 or 0xD800<=ord(c)<=0xDFFF for c in value)):
        raise ValueError(f"请核对{label}，最多 {size} 个字符。")
    return value.strip()


def _query(value):
    result=_word(value,160,"检索词",True)
    return result


def _outgoing(value):
    q=_query(value)
    if ("://" in q or "\\" in q or "@" in q or q.startswith("/") or
            re.search(r"(?:^|[\s(=,;])(?:[a-zA-Z]:/|\.\.?/|/[^/])",q)):
        raise ValueError("请只填写检索词、化学式或编号，不要发送路径、网址或账号信息。")
    return q


def _choice(body, name, choices):
    value=body.get(name)
    if not isinstance(value,str) or value not in choices:
        raise ValueError("无效的检索来源或操作选项。")
    return value


def _public_request(body):
    if type(body.get("refresh", False)) is not bool:
        raise ValueError("无效的刷新选项。")
    if body.get("confirm") is not True:
        raise ValueError("请先核对来源和发送范围，再确认联网。")


def _page(body):
    limit,offset=body.get("limit",14),body.get("offset",0)
    if type(limit) is not int or type(offset) is not int or not 1<=limit<=30 or not 0<=offset<=1_000_000:
        raise ValueError("分页参数无效。")
    return offset,limit


def _edition(fields, source):
    digest = fields.get("catalogDigest")
    if digest is not None and (source != "refractiveindex" or not isinstance(digest, str)
                               or not re.fullmatch("[0-9a-f]{64}", digest)):
        raise ValueError("无效的光学目录摘要。")
    return digest


def _clean(item):
    """Bookmark text snapshots have no execution privileges or arbitrary URL."""
    if not isinstance(item,dict):
        raise ValueError("请选择要收藏的记录。")
    kind=_choice(item,"kind",_KINDS)
    if kind in ("lesson","source","online"):
        source=_choice(item,"source",DIRECTORY)
    else:
        source="rruff" if kind=="package" else kind
        if item.get("source")!=source:
            raise ValueError("来源与记录类型不符。")
    fields=item.get("fields")
    if not isinstance(fields,dict) or len(fields)>64 or len(pack(item))>32768:
        raise ValueError("收藏内容过大，请减少字段。")
    out=feed.card(kind,source,_word(item.get("id"),180,"编号"),_word(item.get("title"),512,"标题"),
                  _word(item.get("summary"),4096,"简介",True),
                  {_word(k,150,"字段名"):_word(v,8192,"字段",True) for k,v in fields.items()})
    if kind=="online":
        if not official_url(source,item.get("url")):
            raise ValueError("只允许收藏已登记的官方来源。")
        out.update(url=item["url"],format=_choice(item,"format",_FORMATS|{""}))
        if (edition := _edition(item, source)) is not None:
            out["catalogDigest"] = edition
    if "bands" in item:
        data=item["bands"]
        if (not isinstance(data,list) or len(data)>160 or
                any(type(x) not in (float,int) or abs(x)>1e12 or not math.isfinite(x) for x in data)):
            raise ValueError("参考峰数据格式不正确。")
        out.update(bands=data,unit=_choice(item,"unit",{"cm⁻¹","nm"}))
    return out


def _shelf(store, create=False):
    # Personal reading choices are local, per data directory and outside
    # scientific project archives. Merely browsing does not create a shelf.
    path=Path(store.path).with_suffix(".reading.sqlite3")
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError("无法安全打开收藏夹。")
    if not create and not path.exists():
        return None
    db=sqlite3.connect(path,timeout=4)
    db.row_factory=sqlite3.Row
    try:
        db.execute("PRAGMA trusted_schema=OFF")
        if create:
            db.execute("""CREATE TABLE IF NOT EXISTS saved(
                key TEXT PRIMARY KEY, created TEXT NOT NULL, snapshot TEXT NOT NULL, digest TEXT NOT NULL)""")
    except Exception:
        db.close()
        raise
    return db


def _pinned(store,items):
    for item in items:
        item["key"]=feed.reference_key(item)
        item["saved"]=False
    db=_shelf(store) if items else None
    if db is not None:
        with closing(db):
            keys={r[0] for r in db.execute("SELECT key FROM saved")}
        for item in items:
            item["saved"]=item["key"] in keys
    return items


def _mark(store,body):
    key=body.get("key")
    if not isinstance(key,str) or not re.fullmatch(r"[a-f0-9]{64}",key):
        raise ValueError("无效的收藏编号。")
    saved=body.get("saved")
    if type(saved) is not bool:
        raise ValueError("请确认收藏状态。")
    if saved:
        item=_clean(body.get("item"))
        if feed.reference_key(item)!=key:
            raise ValueError("记录已变化，请刷新后再收藏。")
        snapshot=pack(item)
    with closing(_shelf(store,True)) as db,db:
        if saved:
            if (db.execute("SELECT count(*) FROM saved").fetchone()[0]>=2000 and
                    not db.execute("SELECT 1 FROM saved WHERE key=?",(key,)).fetchone()):
                raise ValueError("收藏已达 2000 条，请先整理收藏夹。")
            db.execute("INSERT OR REPLACE INTO saved VALUES(?,?,?,?)",
                       (key,now(),snapshot,sha256(snapshot.encode()).hexdigest()))
        else:
            db.execute("DELETE FROM saved WHERE key=?",(key,))
    return dict(key=key,saved=saved)


def _saved(store,q,offset,limit):
    db=_shelf(store)
    if db is None:
        return [],None
    out=[]
    with closing(db):
        count=0
        for row in db.execute("SELECT * FROM saved ORDER BY rowid DESC"):
            raw=row["snapshot"]
            if not isinstance(raw,str) or sha256(raw.encode()).hexdigest()!=row["digest"]:
                raise ValueError("收藏内容校验失败，请保留原文件并检查数据目录。")
            item=_clean(json.loads(raw))
            if feed.reference_key(item)!=row["key"]:
                raise ValueError("收藏记录与编号不一致。")
            if not feed._matches(q,(item["title"],item["summary"],item["source"],item["id"],
                                    *item["fields"].values())):
                continue
            if count>=offset:
                if len(out)>=limit:
                    return out,count
                out.append(dict(item,key=row["key"],saved=True,savedAt=row["created"]))
            count+=1
    return out,None


def _packages(q,offset,limit,*,extended=False):
    from server.routes_rruff import rruff
    if not q:
        raise ValueError("请填写本机 RRUFF 的矿物名称或记录编号。")
    payload=rruff({"q":[q], **({"_files":True, "_through":offset+limit+1} if extended else {})})
    rows=payload["rows"]
    out=[]
    seen={}
    for position,row in enumerate(rows[:offset+limit]):
        values={k:str(row[col] or "") for k,col in (("编号","id"),("数据包","package"),
                ("激光波长","wavelength"),("记录类型","type"))}
        member=row.get("member_sha256","")
        marker=sha256(pack([row["name"],values,member]).encode()).hexdigest()
        seen[marker]=seen.get(marker,0)+1
        if position<offset:
            continue
        unique=row.get("entry") or marker+"-"+str(seen[marker])
        values["记录标识"]=marker[:10]+("-"+str(seen[marker]) if seen[marker]>1 else "")
        if row.get("direction"):
            values["方向"]=row["direction"]
        out.append(feed.card("package","rruff",unique,row["name"] or row["id"],
                              " · ".join(v for v in values.values() if v),values))
    upcoming=offset+len(out)
    return out,upcoming if upcoming<len(rows) else None,payload.get("unindexed",0),payload["count"]


def _local_files(store, q, offset, limit):
    """Project-local originals first, then the existing shared reference packages.

    Bookmarks and exports receive an opaque ID and public fields only. Never
    include file-system paths, transient URLs, download handles or credentials.
    """
    from . import rruff_library
    page = rruff_library.browse(store,q,offset,limit,cursor=True)
    cards = []
    for item in page["items"]:
        wave = "激光波长" if item.get("technique")=="Raman" else "波长"
        fields = {"编号":item.get("record",""), "数据集":item["dataset"],
                  "AMCSD":item.get("amcsd",""),
                  "技术":item.get("technique",""), "方向":item.get("direction",""),
                  wave:item.get("wavelength",""), "处理":item.get("processing",""),
                  "原件":item["name"], "保存时间":item["savedAt"], "SHA-256":item["sha256"]}
        fields = {k:v for k,v in fields.items() if v}
        summary = " · ".join(fields[k] for k in ("编号","技术",wave,"方向","处理") if k in fields)
        cards.append(feed.card("package","rruff","download-"+item["key"],
                               item.get("mineral") or item["name"],summary or item["name"],fields))
    if page["more"]:
        return cards, offset+len(cards), 0
    if not q:
        return cards, None, 0
    older, nxt, unindexed, _ = _packages(q,page["remaining"],limit-len(cards),extended=True)
    cards.extend(older)
    return cards, offset+len(cards) if nxt is not None else None, unindexed


def _properties(raw):
    from .app import _csv_literal
    item,=online._compounds(raw)
    stream=io.StringIO(newline="")
    writer=csv.writer(stream)
    writer.writerow(["CID",*item["fields"].keys(),"来源","原始记录 SHA-256"])
    writer.writerow([item["id"],*map(_csv_literal,item["fields"].values()),item["url"],sha256(raw).hexdigest()])
    return stream.getvalue().encode("utf-8-sig")


def _describe(source,ident,raw,fmt):
    extra={}
    alternatives={}
    if source in OPTIMADE and fmt!="cif":
        from . import reference_structures523 as structures
        full=structures.describe(source,ident,raw)
        extra={k:full[k] for k in ("formula","cell","cell_volume","nsites","warnings")}
        extra["sites"]=full["sites"][:12]
        try:
            alternatives["cif"]=structures.derived_cif(source,ident,raw)
        except ValueError as exc:
            extra["limitation"]=str(exc)
    elif source in ("cod", "heas") or fmt=="cif":
        from .analysis import read_structure
        st=read_structure(dict(kind="structure",suffix=".cif",content=raw))
        extra=dict(cell=st["cell"],formula=st.get("formula_sum") or "",spaceGroup=st["sg_name"],
                   asymmetricSites=len(st["sites"]),warnings=st["warnings"][:8])
    elif source=="pubchem":
        alternatives["csv"]=_properties(raw)
        extra["fields"]=online._compounds(raw)[0]["fields"]
    elif fmt in ("csv","yml"):
        extra["excerpt"]=raw[:2400].decode("utf-8-sig",errors="replace").splitlines()[:12]
    return extra,alternatives


def _prune():
    for key,(expiry,*_) in list(_CACHE.items()):
        if expiry<=time.monotonic():
            _CACHE.pop(key,None)


def _remember(root,source,ident,variants,response):
    with _LOCK:
        _prune()
        while len(_CACHE)>=5:
            _CACHE.pop(next(iter(_CACHE)))
        _CACHE[response["handle"]] = (time.monotonic()+900, root, source, ident, variants, response)


def _search(store, source, query, limit, refresh, *, resumed=None):
    scope = read_key(str(store.path))
    cache_key = read_key(scope, source, query, limit)

    def load():
        fetch = resumed or online.request(source, scope, refresh)
        rows = online.search(source, query, limit, fetch)
        if not rows:
            return b""
        return pack(dict(items=rows, checkedAt=now(), transport=online.transport(fetch))).encode()

    # Never serve a result received in the user's interactive session to a
    # different search, even within this library.
    raw, cached, stale = (load(),False,False) if resumed else _SEARCH.read(cache_key, load, refresh=refresh)
    result = json.loads(raw) if raw else dict(items=[], checkedAt=now(), transport="")
    # Recompute bookmarks for this library after every hit, including concurrent readers.
    return dict(result, source=source, items=_pinned(store, result["items"]), next=None,
                cached=bool(raw) and cached, stale=stale, limit=limit)


def _preview(store, body, *, resumed=None):
    source = _choice(body, "source", DIRECTORY)
    _public_request(body)
    ident = _word(body.get("id"), 180, "记录编号")
    root = str(store.path)
    expected = _edition(body, source)
    scope = read_key(root)
    refresh = body.get("refresh", False)

    def load():
        if not refresh and not resumed:
            with _LOCK:
                _prune()
                for entry in reversed(_CACHE.values()):
                    if (entry[1:4] == (root, source, ident) and not entry[5].get("interactive")
                            and entry[5].get("catalogDigest") == expected):
                        return pack(dict(entry[5], cached=True)).encode()
        fetch = resumed or online.request(source, scope, refresh)
        raw, fmt = online.acquire(source, ident, fetch, expected=expected)
        if not isinstance(raw, bytes) or not raw or len(raw)>online.MAX_RECORD or fmt not in _FORMATS:
            raise ValueError("该记录无法安全预览。")
        details, extra = _describe(source, ident, raw, fmt)
        variants = {fmt: raw, **extra}
        handle = secrets.token_hex(16)
        response = dict(handle=handle, source=source, id=ident, format=fmt, details=details,
                        checkedAt=now(), transport=online.transport(fetch), cached=False,
                        choices=[dict(format=ext, size=len(data), sha256=sha256(data).hexdigest(),
                                      derived=ext!=fmt) for ext, data in variants.items()])
        if resumed:
            response["interactive"]=True
        if expected is not None:
            response["catalogDigest"] = expected
        encoded = pack(response).encode()
        _remember(root,source,ident,variants,response)
        return encoded

    raw, shared, _ = ((load(),False,False) if resumed else
                      _PREVIEWS.read(read_key(scope, source, ident, expected, refresh), load, fallback=False))
    response = json.loads(raw)
    if shared:
        response["cached"] = True
    return response


def _write(filename,raw):
    from server.export_destination import export_target, selected_file
    chosen=selected_file()
    if chosen is None:
        raise ValueError("请先在工作台选择保存位置。")
    with export_target(chosen.parent,filename) as (temp,final):
        temp.write_bytes(raw)
    return dict(path=str(final),size=len(raw),sha256=sha256(raw).hexdigest())


def _save(store,body):
    key=_word(body.get("handle"),32,"预览编号")
    ext=_choice(body,"format",_FORMATS|{"ris"})
    with _LOCK:
        _prune()
        _,root,source,ident,variants,_=_CACHE.get(key,(None,)*6)
        if root!=str(store.path) or (source,ident)!=(body.get("source"),body.get("id")) or ext not in variants:
            raise ValueError("预览已过期或所选记录已变化，请重新核对。")
        data=variants[ext]
    if sha256(data).hexdigest()!=body.get("sha256"):
        raise ValueError("内容与预览摘要不符。")
    return {**_write("参考记录."+ext,data),"source":source,"id":ident,"format":ext}


def handle(store,body):
    if not isinstance(body,dict):
        raise ValueError("请指定参考库操作。")
    if body.get("action")=="rruff":
        from . import rruff_desk
        return rruff_desk.handle(store,body)
    action=_choice(body,"action",{"catalog","feed","mark","online","reader","preview","save","export","resume","website"})
    if action=="website":
        from .reference_access530 import prepare_website
        return prepare_website(store,body)
    if action=="resume":
        from .reference_access530 import resume
        return resume(store,body)
    if action=="catalog":
        import jws2csv as J
        from .handbook import CHAPTERS
        # Use the same stable identities in the source picker and saved feed.
        marks=_pinned(store,list(feed._lessons("",sources=True)))
        return dict(sources=[dict(DIRECTORY[c["source"]],bookmark=c) for c in marks],
                    mineralCount=len(J._MINERAL_DB),
                    topics=sum(len(ch["topics"]) for ch in CHAPTERS),lessonCount=len(DIRECTORY))
    if action=="reader":
        source=_choice(body,"source",DIRECTORY)
        return dict(url=reader_url(source,_outgoing(body.get("query",""))))
    if action=="mark":
        return _mark(store,body)
    if action=="export":
        items,_=_saved(store,"",0,2000)
        if not items:
            raise ValueError("请先收藏一条记录。")
        return _write("参考库收藏.json",pack({"schema":"crystal.reading.v1","created":now(),"items":items}).encode())
    if action=="preview":
        try:
            return _preview(store,body)
        except online.VerificationRequired as exc:
            from .reference_access530 import require_access
            return require_access(store,body,exc)
    if action=="save":
        return _save(store,body)
    q=_query(body.get("query",""))
    offset,limit=_page(body)
    if action=="online":
        source=_choice(body,"source",DIRECTORY)
        _public_request(body)
        if not _outgoing(q) or offset:
            raise ValueError("请只填写检索词、化学式或编号，不要发送路径、网址或账号信息。")
        try:
            return _search(store,source,q,limit,body.get("refresh",False))
        except online.VerificationRequired as exc:
            from .reference_access530 import require_access
            return require_access(store,body,exc)
    scope=_word(body.get("scope","discover"),32,"检索范围")
    filters=body.get("filters",{})
    if scope in {"saved","rruff"} and filters:
        raise ValueError("收藏和 RRUFF 不支持附加筛选条件。")
    if scope=="saved":
        rows,nxt=_saved(store,q,offset,limit)
        return dict(items=rows,next=nxt)
    info={}
    if scope=="rruff" and body.get("includeFiles") is True:
        rows,nxt,skipped=_local_files(store,q,offset,limit)
        info=dict(unindexed=skipped)
    elif scope=="rruff":
        rows,nxt,skipped,total=_packages(q,offset,limit)
        info=dict(unindexed=skipped,total=total)
    else:
        rows,nxt=feed.browse(store,q,scope,filters,offset,limit,_word(body.get("group",""),20,"分组",True))
    return dict(items=_pinned(store,rows),next=nxt,**info)
