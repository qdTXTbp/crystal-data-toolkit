"""Single-use continuation of approved public database GETs after website access.

The desktop never supplies an endpoint, a session value or a path. The verified
request is reconstructed from its original adapter and bound to one library.
"""
from __future__ import annotations

import base64
from collections import OrderedDict
from pathlib import Path
import re
import secrets
import tempfile
from threading import Lock
import time
from urllib.parse import urlsplit

from . import reference_online523 as online
from .reference_cache523 import key
from .reference_directory523 import DIRECTORY,ACCESS

_pending = OrderedDict()
_lock = Lock()


def _expire():
    while _pending and next(iter(_pending.values()))[0] <= time.monotonic():
        _pending.popitem(last=False)


def _issue(store,params,url):
    ticket=secrets.token_hex(24)
    with _lock:
        _expire()
        if len(_pending)>=16:
            raise ValueError("等待确认的访问过多，请先完成或取消其他请求。")
        _pending[ticket]=(time.monotonic()+600,key(str(store.path)),params,url,None)
    return ticket


def prepare_website(store,body):
    """Only an explicit, user-approved file offer, never an arbitrary URL."""
    from .reference_desk523 import _choice,_word,_public_request,_LOCK,_CACHE
    from server.export_prompt import _reserved
    source=_choice(body,"source",ACCESS)
    if body.get("discard") is True:
        handle=_word(body.get("handle"),32,"预览编号")
        with _LOCK:
            entry=_CACHE.get(handle)
            if entry and entry[1:3]==(str(store.path),source) and entry[5].get("website"):
                _CACHE.pop(handle)
        return dict(discarded=True)
    _public_request(body)
    host=_choice(body,"host",DIRECTORY[source]["hosts"])
    name=_word(body.get("name"),180,"官网文件名")
    stem,_,fmt=name.rpartition(".")
    if (not stem.strip(". ") or name!=body["name"] or _reserved(name) or
            re.search(r'[\\/<>:"?*|\x7f\u202a-\u202e\u2066-\u2069]',name) or
            fmt.lower() not in {"cif","csv","ris"}):
        raise ValueError("请在官网选择可导出的 CIF、CSV 或 RIS 文件。")
    params=dict(source=source,action="website",name=name,host=host,confirm=True)
    ticket=_issue(store,params,None)
    slot=resume(store,dict(action="resume",operation="website",source=source,
                           ticket=ticket,reserve=True,confirm=True))
    return dict(slot,ticket=ticket)


def require_access(store, body, exc):
    if body.get("interactive") is not True or not exc.target:
        raise exc
    source, action, url = body["source"], body["action"], exc.target
    _, hosts = online._adapter(source)
    uri = urlsplit(url)
    if (uri.scheme != "https" or uri.netloc not in hosts or not uri.path.startswith("/")
            or uri.fragment or len(url)>5000 or re.search(r"[\x00-\x20\\\x7f]",url)):
        raise ValueError("授权来源与原检索目标不符。")
    # Neither the login target nor any Location header can supply a new GET.
    params = {k:body[k] for k in ("source","action","query","limit","id","catalogDigest","confirm","refresh")
              if k in body}
    ticket = _issue(store,params,url)
    return dict(source=source,gate=dict(ticket=ticket,url=url,host=uri.hostname,
               operation=action,source=source,status=exc.status))


class _Answer:
    """Only the response to this pending operation; no network fallback."""
    def __init__(self, root, target, data):
        self.target, self.raw = target, data
        self.scope, self.refresh = key(root, secrets.token_hex(16)), True
        self.transport = urlsplit(target).hostname

    def __call__(self, url):
        if self.target != url or not self.raw:
            raise ValueError("当前授权仅适用于原请求。多步骤查询请按明确的记录编号重试。")
        data,self.raw = self.raw,None
        return data


def resume(store, body):
    from .reference_desk523 import _search, _preview, _query, _page
    token=body.get("ticket")
    root=str(store.path)
    with _lock:
        _expire()
        pending=_pending.get(token) if isinstance(token,str) else None
        if (not pending or pending[1]!=key(root) or pending[2]["source"]!=body.get("source")
                or pending[2]["action"]!=body.get("operation")):
            raise ValueError("验证请求已失效或资料库、来源已切换，请重新选择。")
        expiry,root_key,params,target,stage=pending
        if body.get("reserve") is True:
            if stage or body.get("confirm") is not True:
                raise ValueError("附件传输已经开始或未确认。")
            folder=tempfile.TemporaryDirectory(prefix="crystal-reference-",ignore_cleanup_errors=True)
            handle=secrets.token_hex(16)
            path=Path(folder.name)/("payload-"+handle+".part")
            _pending[token]=(expiry,root_key,params,target,(folder,path))
            return dict(handle=handle,stage=str(path),maximum=online.MAX_RECORD)
        _pending.pop(token)
    if body.get("cancel") is True:
        if stage:
            stage[0].cleanup()
        return dict(cancelled=True)
    encoded=body.get("data")
    if body.get("confirm") is not True or params["confirm"] is not True:
        raise ValueError("请先完成官网验证，再读取所选资料。")
    if stage:
        from .rruff_library import normal
        folder,path=stage
        try:
            stat=normal(path)
            if (encoded is not None or type(body.get("size")) is not int
                    or not 0<stat.st_size<=online.MAX_RECORD or stat.st_size!=body["size"]):
                raise ValueError("附件长度不一致，未保存资料。")
            with path.open('rb') as stream:
                data=stream.read(online.MAX_RECORD+1)
            if len(data)!=stat.st_size:
                raise ValueError("附件传输不完整。")
        finally:
            folder.cleanup()
    else:
        if not isinstance(encoded,str) or len(encoded)>4*((online.MAX_RECORD+2)//3):
            raise ValueError("官网返回数据过长或不完整。")
        try:
            data=base64.b64decode(encoded, validate=True)
        except (ValueError,UnicodeError):
            raise ValueError("官网响应无效，未保存资料。") from None
    if (not data or len(data)>online.MAX_RECORD or b"\x00" in data
            or data.removeprefix(b"\xef\xbb\xbf").lstrip().startswith(b"<")):
        raise ValueError("返回内容仍为网页或不支持的格式，未保存资料。")
    if params["action"]=="website":
        if not stage:
            raise ValueError("官网没有提供可核对的附件。")
        from .reference_file530 import preview
        return preview(root,params,data)
    fetch=_Answer(root,target,data)
    if params["action"]=="preview":
        result=_preview(store,params,resumed=fetch)
    else:
        result=_search(store,params["source"],_query(params["query"]),_page(params)[1],
                       params.get("refresh",False),resumed=fetch)
    if fetch.raw is not None:
        raise ValueError("未核对原请求的响应，请重试。")
    return result
