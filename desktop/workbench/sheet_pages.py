"""Short-lived page transfers. Only a validated final request can modify a draft."""
from collections import OrderedDict
import json
from threading import Lock
from time import monotonic
from uuid import uuid4

PAGE = 2048
_LIMIT = 192*1024*1024
_cache = OrderedDict()
_lock = Lock()


def _key(db, body):
    return (str(db.path.resolve()),body["project"],body["asset"],body["sha256"])


def _clean():
    now = monotonic()
    while _cache and (len(_cache)>64 or sum(v["size"] for v in _cache.values())>_LIMIT
                      or next(iter(_cache.values()))["expires"]<now):
        _cache.popitem(last=False)


def _put(key, mode, pages, length):
    ticket = uuid4().hex
    _cache[ticket] = dict(key=key,mode=mode,pages=pages,expires=monotonic()+600,
                          size=length)
    _clean()
    if ticket not in _cache:
        raise ValueError("表格传输超出临时缓存容量。")
    return ticket


def _get(db, body, mode):
    _clean()
    ticket = body.get("ticket")
    item = _cache.get(ticket) if isinstance(ticket,str) else None
    if not item or item["mode"]!=mode or item["key"]!=_key(db,body):
        raise ValueError("表格传输已过期或不属于当前原件，请重试。")
    item["expires"] = monotonic()+600
    _cache.move_to_end(ticket)
    return item


def _encode(rows):
    return json.dumps(rows,ensure_ascii=False,separators=(",",":")).encode()


def split(db, body, data, field):
    values = data[field]
    if len(values)<=PAGE:
        return
    pages = {i:_encode(values[i:i+PAGE]) for i in range(PAGE,len(values),PAGE)}
    with _lock:
        data["ticket"] = _put(_key(db,body),"read",pages,sum(map(len,pages.values())))
    data["count"] = len(values)
    data[field] = values[:PAGE]


def exchange(db, body, validate):
    offset = body.get("offset")
    if type(offset) is not int or not 0<=offset<150001 or offset%PAGE:
        raise ValueError("无效的分块起点。")
    if body["action"]=="page":
        with _lock:
            item = _get(db,body,"read")
            payload = item["pages"].get(offset)
            if payload is None:
                raise ValueError("请求的表格分块不存在。")
            if body.get("release") is True:
                del _cache[body["ticket"]]
        return {"offset":offset,"rows":json.loads(payload)}
    rows = body.get("rows")
    validate(rows)
    if len(rows)>PAGE:
        raise ValueError("分块行数超出限制。")
    payload = _encode(rows)
    with _lock:
        ticket = body.get("ticket")
        if ticket is None:
            ticket = _put(_key(db,body),"write",{},0)
        item = _get(db,dict(body,ticket=ticket),"write")
        if offset in item["pages"]:
            raise ValueError("重复上传表格分块。")
        if item["size"]+len(payload)>96*1024*1024:
            raise ValueError("分块总量超出限制。")
        item["pages"][offset] = payload
        item["size"] += len(payload)
        _clean()
    return {"ticket":ticket,"offset":offset}


def merge(db,body,base):
    count = body.get("count")
    changes = body.get("changes")
    if (type(count) is not int or not 1<=count<=150001 or not isinstance(changes,list)
            or len(changes)>74 or any(type(i) is not int for i in changes)):
        raise ValueError("无效的分块清单。")
    pages = {}
    if body.get("ticket") is not None:
        with _lock:
            pages = _get(db,body,"write")["pages"]
            del _cache[body["ticket"]]
    if sorted(pages)!=sorted(changes) or any(i>=count for i in changes):
        raise ValueError("分块缺失或清单与上传不一致，草稿未更改。")
    rows = []
    for i in range(0,count,PAGE):
        length = min(PAGE,count-i)
        part = json.loads(pages[i]) if i in pages else base[i:i+length]
        if len(part)!=length:
            raise ValueError("分块行数与清单不符，草稿未更改。")
        rows.extend(part)
    return rows
