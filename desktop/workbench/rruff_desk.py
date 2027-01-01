"""RRUFF transport and preview leases for the authenticated desktop session.

Interactive verification stays in WebView2. It may write only to an
unpredictable, per-offer staging pathname reserved by this process.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
import os
import re
import secrets
import sqlite3
import tempfile
from threading import Lock, RLock
import time
from urllib.parse import urlsplit

from . import rruff_formats as formats, rruff_library as library, rruff_site as site
from . import reference_online523 as network
from .store import now


@dataclass
class _Lease:
    root: str
    options: dict
    key: str = field(default_factory=lambda:secrets.token_hex(16))
    expiry: float = 0
    links: dict = field(default_factory=dict)
    pages: dict = field(default_factory=dict)
    attachments: set = field(default_factory=set)
    name: str = ""
    path: Path | None = None
    staging: object = None
    info: dict = field(default_factory=dict)
    receipt: Path | None = None
    registered: bool = False
    discarded: bool = False
    mutex: object = field(default_factory=RLock)

    def release(self):
        if self.staging is not None:
            self.staging.cleanup()
            self.staging=None


_lock=Lock()
_leases={}
# Serialize publication of the same immutable file across independent preview
# windows. Other files and libraries must remain responsive during large copies.
_writers = tuple(Lock() for _ in range(64))


def _scope(store):
    return str(Path(store.path).resolve())


def _issue(store,options):
    slot=_Lease(_scope(store),options)
    with _lock:
        t=time.monotonic()
        for key,old in list(_leases.items()):
            if old.expiry<t and old.mutex.acquire(False):
                try:
                    old.discarded = True
                    old.release()
                    _leases.pop(key,None)
                finally:
                    old.mutex.release()
        if len(_leases)>=128:
            raise ValueError("待处理的附件过多，请先关闭不再使用的预览。")
        slot.expiry=t+3600
        _leases[slot.key]=slot
    return slot


def _get(store,body,field="handle"):
    key=body.get(field)
    with _lock:
        slot=_leases.get(key) if isinstance(key,str) else None
        if slot is None or slot.root!=_scope(store) or slot.expiry<time.monotonic():
            raise ValueError("预览已过期或参考库已切换，请重新选择。")
        if field == "session" and slot.name:
            raise ValueError("请重新选择本次检索的记录。")
        slot.expiry=time.monotonic()+3600
    return slot


def _discard(slot):
    with _lock:
        slot.discarded = True
        _leases.pop(slot.key,None)
    if not slot.name:
        return
    with slot.mutex:
        slot.release()


def _result(session, url=None):
    # A cancelled page request may finish after the user returns. Replaying the
    # cursor must return its original rows, without a second network request.
    address=url or session.options["url"]
    with session.mutex:
        if address in session.pages:
            return session.pages[address]
        if len(session.pages)>=100 or len(session.attachments)>=10000:
            raise ValueError("本次检索已达到分页上限。请缩小范围或打开官网。")
        entries,after,method=site.search(session.options,url)
        if session.discarded:
            raise ValueError("当前检索已经取消。")
        results=[]
        for item in entries:
            identity=site.attachment_key(item)
            if identity in session.attachments:
                continue
            session.attachments.add(identity)
            key=secrets.token_hex(12)
            session.links[key]=dict(item, source_page=address)
            info=formats._identity(item["name"],"",session.options["dataset"])
            info.pop("metadata",None)
            results.append(dict(id=key,name=item["name"],variant=site.public_variant(item),**info))
        cursor=None
        if after and after!=address and after not in session.pages:
            cursor=secrets.token_hex(12)
            session.links[cursor]=dict(url=after,page=True)
        result=dict(session=session.key,**session.options,items=results,next=cursor,
                    access=method,checkedAt=now())
        result["url"]=session.options["form"] if method=="lookup" else address
        if method=="lookup":
            result["direct"]=False
        if method in {"direct","empty"}:
            session.pages[address]=result
        return result


def _selected(store,body,*,page=False):
    session=_get(store,body,"session")
    key=body.get("id")
    with session.mutex:
        item=session.links.get(key) if isinstance(key,str) and not session.discarded else None
    if not item or bool(item.get("page"))!=page:
        raise ValueError("请选择本次检索返回的记录。")
    return session,item


def _reserve(store,options,name,origin,member=""):
    if not site.leaf("",name) or not site.public_link(origin):
        raise ValueError("附件地址或文件名称无效，未开始传输。")
    slot=_stage(store,options,name)
    parts=urlsplit(origin)
    slot.info=dict(source=f"https://{parts.netloc}{parts.path}", dataset=options["dataset"],
                   name=name,member=member,checkedAt=now())
    public_ids=site.attachment_key(dict(name=name,url=origin))[2]
    if public_ids:
        slot.info["locator"]=sha256(repr(public_ids).encode()).hexdigest()
        slot.info["variant"]=site.public_variant(dict(name=name,url=origin))
    return slot,formats.MAX_ZIP if name.lower().endswith(".zip") else formats.MAX_FILE


def _stage(store,options,name):
    if not site.leaf("",name):
        raise ValueError("文件名称或格式无效。")
    slot=_issue(store,options)
    slot.name=name
    try:
        slot.staging=tempfile.TemporaryDirectory(prefix="crystal-rruff-",ignore_cleanup_errors=True)
        slot.path=Path(slot.staging.name)/("payload-"+slot.key+".part")
    except Exception:
        _discard(slot)
        raise
    return slot


def _verify_info(term,record,amcsd=""):
    if site.SAMPLE.fullmatch(term) or site.STRUCTURE.fullmatch(term):
        target = amcsd if amcsd and site.STRUCTURE.fullmatch(term) else record
        if target and not site.same_record(term,target):
            raise ValueError("返回的附件编号与已选记录不一致。请核对完整编号后重新检索。")

def _read_bytes(slot):
    with slot.path.open("rb") as f:
        raw=f.read(formats.MAX_FILE+1)
    if len(raw)>formats.MAX_FILE or sha256(raw).hexdigest()!=slot.info["sha256"]:
        raise ValueError("文件内容在预览期间发生变化。")
    return raw


def _load(slot, *, sheet=0, check=False):
    if not slot.path:
        raise ValueError("尚未收到文件。")
    archive=slot.name.lower().endswith(".zip")
    if check:
        fingerprint=library.fingerprint(slot.path,formats.MAX_ZIP if archive else formats.MAX_FILE)
        if fingerprint!=(slot.info.get("sha256"),slot.info.get("size")):
            raise ValueError("原件发生变化，请核对文件版本。")
    if archive:
        details=formats.zip_listing(slot.path,verify=not check)
        return dict(details=details,record="",mineral="",technique="ZIP")
    raw=_read_bytes(slot)
    archive_name = slot.info.get("archive_name") or (
        slot.info.get("source", "") if slot.info.get("member") else "")
    return formats.describe(raw,slot.name,slot.info["dataset"],sheet=sheet,archive=archive_name)


def _finish(store,slot,expected=None):
    with slot.mutex:
        if slot.info.get("sha256") or not slot.staging:
            raise ValueError("此下载已结束，请选择对应预览。")
        return _receive(store,slot,expected)


def _receive(store,slot,expected):
    try:
        with slot.mutex:
            if slot.info.get("sha256") or not slot.staging:
                raise ValueError("此下载已结束，请选择对应预览。")
            maximum=formats.MAX_ZIP if slot.name.lower().endswith(".zip") else formats.MAX_FILE
            digest,size=library.fingerprint(slot.path,maximum)
            if expected is not None and (type(expected) is not int or expected!=size):
                raise ValueError("附件长度与来源不符，下载可能已中断。")
            slot.info.update(size=size,sha256=digest)
            data=_load(slot)
            details=data.pop("details")
            if details["kind"]=="collection" and site.STRUCTURE.fullmatch(slot.options["term"]):
                details=formats.segments(_read_bytes(slot),slot.name,query=slot.options["term"])
                if not details["count"]:
                    raise ValueError("合并记录中没有对应的 AMCSD 编号。")
            if not slot.info["member"]:
                _verify_info(slot.options["term"],data.get("record",""),data.get("amcsd",""))
                if ((site.SAMPLE.fullmatch(slot.options["term"]) and details["kind"]=="spectrum"
                     or details["kind"]!="collection" and site.STRUCTURE.fullmatch(slot.options["term"]) and
                     (details["kind"]=="structure" or slot.name.lower().endswith((".cif",".dif",".amc"))))
                        and not data.get("record")):
                    raise ValueError("原件未提供可核对的记录编号，请从官网核实对应关系。")
            slot.kind=details["kind"]
            slot.info.update(data)
            if slot.name.lower().endswith(".pdf"):
                details["previewPath"]=str(slot.path)
            try:
                existing=library.previously_saved(store,slot.info)
            except (sqlite3.Error,OSError,ValueError):
                existing=None
            return dict(slot.info,handle=slot.key,details=details,existing=existing)
    except Exception:
        _discard(slot)
        raise


def _offline(store,key):
    if isinstance(key,str) and key.startswith("pack-"):
        from server.routes_rruff import reference_member
        package,archive,row,name,raw=reference_member(key)
        slot=_stage(store,dict(dataset="samples",term=row[1] or ""),name)
        slot.info=dict(source="local-rruff:"+package,dataset="samples",name=name,
                       member=sha256(row[4].encode()).hexdigest(),
                       archive_name=archive,checkedAt=now())
        try:
            slot.path.write_bytes(raw)
            value=_finish(store,slot,len(raw))
            _verify_info(slot.options["term"],value.get("record",""),value.get("amcsd",""))
            return dict(value,key=key)
        except Exception:
            _discard(slot)
            raise
    item=library.find(store,key)
    slot=_issue(store,dict(dataset=item["dataset"],term=""))
    slot.path=Path(item["path"])
    slot.name=item["name"]
    slot.info=item
    try:
        data=_load(slot,check=True)
        slot.kind=data["details"]["kind"]
        if data["details"]["kind"]=="pdf":
            data["details"]["previewPath"]=str(slot.path)
        return dict(item,handle=slot.key,details=data["details"],existing=item,offline=True)
    except (OSError,ValueError):
        _discard(slot)
        raise ValueError("原件缺失、已修改或无法预览。请重新定位原件并核对版本。") from None


def _bundle(store,slot,body):
    if body["op"] in ("segments","segment"):
        if getattr(slot,"kind",None)!="collection":
            raise ValueError("请选择合并记录。")
        raw=_read_bytes(slot)
        if body["op"]=="segments":
            return formats.segments(raw,slot.name,query=body.get("query",""),offset=body.get("offset",0))
        if type(body.get("index")) is not int:
            raise ValueError("请选择记录。")
        name,part=formats.segments(raw,slot.name,index=body["index"])
        return _extract(store,slot,body["index"],name,part)
    if not slot.name.lower().endswith(".zip"):
        raise ValueError("请先选择 RRUFF 压缩包。")
    if library.fingerprint(slot.path,formats.MAX_ZIP)!=(slot.info["sha256"],slot.info["size"]):
        raise ValueError("数据包内容已经改变。")
    if body["op"]=="members":
        return formats.zip_listing(slot.path,query=body.get("query",""),offset=body.get("offset",0))
    if type(body.get("index")) is not int:
        raise ValueError("请指定包内文件。")
    name,raw=formats.zip_listing(slot.path,index=body["index"])
    return _extract(store,slot,body["index"],name,raw)


def _extract(store,slot,index,name,raw):
    member,_=_reserve(store,slot.options,name,slot.info["source"],
                      f'{slot.info["sha256"]}:{index}')
    if slot.name.lower().endswith(".zip"):
        member.info["archive_name"] = slot.name
    if "locator" in slot.info:
        member.info["locator"] = slot.info["locator"]
    try:
        member.path.write_bytes(raw)
    except Exception:
        _discard(member)
        raise
    return _finish(store,member,len(raw))

def _commit(store,slot):
    try:
        item=library.register(store,slot.receipt,slot.info)
    except (sqlite3.Error, OSError, ValueError):
        return dict(path=str(slot.receipt),sha256=slot.info["sha256"],
                    handle=slot.key,registered=False)
    # Keep the user's chosen original. All subsequent reads recheck it.
    with slot.mutex:
        slot.path=slot.receipt
        slot.registered=True
        slot.release()
    return dict(item=item,path=str(slot.receipt),sha256=slot.info["sha256"],
                handle=slot.key,registered=True)


def _save(store,slot,body,folder):
    from server.export_destination import export_target, selected_file, selected_folder
    digest = slot.info.get("sha256")
    if not digest:
        raise ValueError("请先完成预览。")
    with slot.mutex, _writers[hash((slot.root, digest)) % len(_writers)]:
        if (slot.discarded or digest!=body.get("sha256") or
                body.get("name", slot.name) != slot.name):
            raise ValueError("预览已变化，请重新核对。")
        if slot.registered:
            known=library.previously_saved(store,slot.info)
            if known is None:
                raise ValueError("原件已变更或关联被移除，请重新选择。")
            return dict(registered=True,existing=True,path=known["path"],item=known,
                        handle=slot.key,sha256=digest)
        if slot.receipt:
            return _commit(store,slot)
        if not slot.staging:
            raise ValueError("该记录已在本机参考库中。")
        if body.get("op")=="retry":
            raise ValueError("尚未保存原件。")
        base=selected_folder() if folder else selected_file()
        if base is None:
            raise ValueError("请先选择保存位置。")
        try:
            known=library.previously_saved(store,slot.info)
        except (sqlite3.Error,OSError,ValueError):
            known=None
        if known:
            slot.registered=True
            slot.receipt=slot.path=Path(known["path"])
            slot.release()
            return dict(registered=True,existing=True,path=known["path"],item=known,
                        handle=slot.key,sha256=slot.info["sha256"])
        hash_check=sha256()
        size=slot.info["size"]
        if library.normal(slot.path).st_size!=size:
            raise ValueError("文件长度已变化，请重新预览。")
        with export_target(base if folder else base.parent,slot.name) as (tmp,final):
            with slot.path.open("rb") as src,tmp.open("xb") as out:
                for block in iter(lambda:src.read(1024*1024),b""):
                    if slot.discarded or out.tell() + len(block) > size:
                        raise ValueError("已取消或原件已变化，未保存文件。")
                    hash_check.update(block)
                    out.write(block)
                if out.tell()!=size or hash_check.hexdigest()!=slot.info["sha256"]:
                    raise ValueError("预览内容已变化，未保存文件。")
            if slot.discarded:
                raise ValueError("已取消保存。")
        slot.receipt=final
        return _commit(store,slot)


def _columns(slot, body):
    """Export an explicit IMA projection without re-registering a derivative as a source."""
    from server.export_destination import export_target, selected_file
    target = selected_file()
    if target is None:
        raise ValueError("请先选择保存位置。")
    source = slot.info.get("sha256")
    if (not source or body.get("sha256") != source or slot.discarded or
            slot.info.get("dataset") != "ima" or getattr(slot, "kind", None) != "table" or
            not slot.name.lower().endswith((".csv", ".tsv", ".txt"))):
        raise ValueError("请先核对当前 IMA 文本表格及原件版本。")
    data = formats.export_columns(formats.decode(_read_bytes(slot)), slot.name,
                                  body.get("query", ""), body.get("columns"))
    if not isinstance(data, bytes) or not data:
        raise ValueError("未生成有效选列文件。")
    with export_target(target.parent, "IMA-选列.csv") as (tmp, final):
        with tmp.open("xb") as out:
            out.write(data)
        if slot.discarded:
            raise ValueError("已取消导出。")
    return dict(path=str(final), sha256=sha256(data).hexdigest(), size=len(data),
                source_sha256=source)


def handle(store,body):
    from .reference_desk523 import _page, _public_request, _query
    op=body.get("op")
    if op=="plan":
        return site.plan(body)
    if op=="list":
        offset,limit=_page(body)
        return library.browse(store,_query(body.get("query","")),offset,limit)
    if op=="quick":
        from .reference_desk523 import _local_files
        query=_query(body.get("query",""))
        if not query:
            raise ValueError("请填写本机 RRUFF 的矿物名称或记录编号。")
        cards, after, pending=_local_files(store,query,0,200)
        rows=[]
        for card in cards:
            fields=card["fields"]
            code=card["id"]
            rows.append(dict(name=card["title"],id=fields.get("编号",""),
                wavelength=fields.get("激光波长") or fields.get("波长",""),
                type=" · ".join(filter(None,(fields.get("记录类型") or fields.get("技术"),
                                             fields.get("方向"),fields.get("处理")))),
                dataset=fields.get("数据集","samples"),key=code.removeprefix("download-")))
        return dict(rows=rows,more=after is not None,unindexed=pending)
    if op=="open":
        return _offline(store,body.get("key"))
    if op=="locate":
        return library.locate(store,body.get("key"))
    if op=="remove":
        return library.remove(store,body.get("key"),body.get("sha256"))
    if op in ("search","page","fetch","offer"):
        _public_request(body)
        if op=="search":
            options=site.plan(body)
            if options["term"]!=body.get("term"):
                raise ValueError("检索词已变化，请重新确认联网范围。")
            session=_issue(store,options)
            try:
                return _result(session)
            except Exception:
                _discard(session)
                raise
        if op=="page":
            session,link=_selected(store,body,page=True)
            return _result(session,link["url"])
        if op=="fetch":
            session,link=_selected(store,body)
            def in_app(reason):
                return dict(access="browser", reason=reason, name=link["name"],
                            page=link["source_page"])
            if link["name"].lower().endswith(".zip"):
                # Keep bulk data out of the bounded small-object fetcher.
                # The native transfer presents size and cancellation first.
                site.available()
                return in_app("transfer")
            try:
                content=site.get(link["url"])
            except network.LinkUnavailable:
                raise ValueError("附件链接已失效，请重新检索当前编号，再选择相同方向的文件。") from None
            except network.VerificationRequired:
                return in_app("verification")
            except network.NetworkUnavailable:
                return in_app("network")
            except network.PageNeeded:
                return in_app("transfer")
            if session.discarded:
                raise ValueError("检索已取消，请重新选择附件。")
            if formats._WEB.search(content[:1024]):
                return in_app("page")
            slot,_=_reserve(store,session.options,link["name"],link["url"])
            try:
                slot.path.write_bytes(content)
            except Exception:
                _discard(slot)
                raise
            return _finish(store,slot,len(content))
        site.available()
        session=_get(store,body,"session")
        # Only the native download observer supplies the final source. It
        # cannot instruct the backend to issue a request or open a user path.
        url=body.get("origin")
        if not site.public_link(url):
            raise ValueError("只允许接收来源可核实的 RRUFF 官网文件。")
        name=site.leaf("",body.get("filename"))
        if not name:
            raise ValueError("附件的文件名或格式无效。")
        if "id" in body:
            # Fallback from a particular result must not silently become
            # another file with a similar name or different orientation.
            session, selected = _selected(store, body)
            actual = site.attachment_key({"url": url, "name": name})
            if actual != site.attachment_key(selected):
                raise ValueError("官网附件与原选择不一致或无法核对版本，请取消后从官网另选。")
        origin_name=site.leaf(url)
        if origin_name and origin_name!=name:
            declared=formats._identity(origin_name,"",session.options["dataset"])
            offered=formats._identity(name,"",session.options["dataset"])
            if any(declared.get(k) and offered.get(k)!=declared[k] for k in
                   ("record","direction","wavelength","processing","technique")):
                raise ValueError("来源地址与选定的附件不一致，请核对编号和方向。")
        options=session.options
        if 'officialFile' in body or 'officialKind' in body:
            kind,number=body.get('officialKind'),body.get('officialFile')
            route='downloadfile' if kind=='odr' else 'downloadimage' if kind=='image' else ''
            if (not route or not isinstance(number,str) or not re.fullmatch(r"[1-9][0-9]{0,12}",number)
                    or urlsplit(url).path!=f"/odr/view/{route}/{number}"):
                raise ValueError("官网文件编号与所选附件不符。请刷新记录后重试。")
        if 'selectedRecord' in body:
            selected_record=body['selectedRecord']
            if (options['dataset']!='samples' or not isinstance(selected_record,str)
                    or not site.SAMPLE.fullmatch(selected_record)
                    or formats._identity(name,"","samples")["record"]!=selected_record):
                raise ValueError("附件文件名与所选样品编号不符。")
            _verify_info(options['term'],selected_record)
            # Bind just this file, never retarget the parent search or its siblings.
            options=dict(options,term=selected_record)
        slot,maximum=_reserve(store,options,name,url)
        return dict(handle=slot.key,stage=str(slot.path),name=name,maximum=maximum)
    if op=="saveMany":
        refs=body.get("items")
        if not isinstance(refs,list) or not 1<=len(refs)<=32 or not all(isinstance(r,dict) for r in refs):
            raise ValueError("一次可以另存 1–32 份已预览文件。")
        results=[]
        for ref in refs:
            try:
                results.append(_save(store,_get(store,ref),ref,True))
            except (ValueError, OSError) as exc:
                results.append(dict(error=str(exc),handle=ref.get("handle")))
        return dict(items=results)
    slot=_get(store,body)
    if op=="discard":
        _discard(slot)
        return {"discarded":True}
    if op=="finish":
        return _finish(store,slot,body.get("size"))
    if op in ("save","retry"):
        return _save(store,slot,body,False)
    if not slot.info.get("sha256"):
        raise ValueError("请先完成下载。")
    if op=="columns":
        with slot.mutex:
            return _columns(slot,body)
    if op=="sheet":
        with slot.mutex:
            return _load(slot,sheet=body.get("sheet"),check=True)["details"]
    if op=="rows":
        with slot.mutex:
            if getattr(slot,"kind",None)!="spectrum":
                raise ValueError("请选择谱图。")
            return formats.spectrum_rows(formats.decode(_read_bytes(slot)),body.get("offset",0))
    if op=="table":
        with slot.mutex:
            if getattr(slot,"kind",None)!="table" or not slot.name.lower().endswith((".csv",".tsv",".txt")):
                raise ValueError("请选择文本数据表。")
            return formats.table_rows(formats.decode(_read_bytes(slot)),
                                      query=body.get("query",""),offset=body.get("offset",0))
    if op in ("members","member","segments","segment"):
        with slot.mutex:
            return _bundle(store,slot,body)
    raise ValueError("无效的 RRUFF 操作。")
