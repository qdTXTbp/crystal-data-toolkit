"""Read-only adapters for public metadata and single, explicitly chosen records.

No app URL, local file, sample ID, proxy settings or cookies are forwarded.
"""
from __future__ import annotations

import html
import http.client
import json
import math
import re
import socket
import ssl
import time
import zlib
from threading import Lock, BoundedSemaphore
from urllib.parse import urlsplit, quote, urlencode

from .reference_cache523 import NetworkUnavailable
from .reference_directory523 import DIRECTORY, JOURNALS, OPTIMADE, official_url

MAX_RECORD = 8 * 1024 * 1024
_NETWORK = BoundedSemaphore(4)
_GATE = Lock()
_LAST = {}
_PUG = "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/"
_PROPERTIES = "MolecularFormula,MolecularWeight,IUPACName,InChIKey"
_CROSSREF = "https://api.crossref.org/"
_CID = re.compile(r"[1-9][0-9]{0,11}")
_DOI = re.compile(r"10\.\d{4,9}/[A-Za-z0-9.:_()/-]{1,150}")


class NoHit(ValueError):
    """Known identifier not found."""


class VerificationRequired(ValueError):
    """The user must complete the provider's own access check."""

    def __init__(self, message="此来源需要验证。", *, target="", status=0):
        super().__init__(message)
        self.target = target
        self.status = status


class PageNeeded(ValueError):
    """The authorized site can offer interactive navigation or a large transfer."""


class LinkUnavailable(ValueError):
    """An endpoint or attachment disappeared, not a missing scientific record."""


class ProviderBusy(ValueError):
    """Rate limiting must never trigger a change of transport."""

    def __init__(self, after=None):
        from email.utils import parsedate_to_datetime
        try:
            seconds = int(after) if str(after).isdigit() else math.ceil(
                parsedate_to_datetime(after).timestamp() - time.time())
        except (ValueError, TypeError, AttributeError, OverflowError):
            seconds = 60
        self.retry_after = max(1, seconds)
        super().__init__(f"数据源暂时限流，请在 {self.retry_after} 秒后重试。")


def _lookup_path(path):
    # Only record-level endpoints can report an empty hit by HTTP status.
    # A missing index/collection must not erase a previously successful search.
    return bool(path.startswith("/rest/pug/compound/")
            or re.search(r"/v1/structures/[^/]+$", path)
            or re.fullmatch(r"/api/v1/materials/[^/]+(?:/cif)?", path)
            or re.fullmatch(r"/cod/[0-9]{7}\.cif", path)
            or "/database/data/" in path and path.endswith(".yml"))


def _read_response(response, op):
    """Cap both the wire stream and its decoded contents before parsing."""
    coding = response.getheader("Content-Encoding", "identity").strip().lower()
    if coding not in {"identity", "gzip"}:
        raise ValueError("来源返回了不支持的压缩格式。")
    limit = min(op.left, MAX_RECORD)
    length = response.length
    if length is not None and not 0 <= length <= limit:
        if length > limit:
            raise PageNeeded("单条数据过大，请缩小范围或前往官方页面。")
        raise ValueError("来源返回了无效的数据长度。")
    decoder = zlib.decompressobj(16 + zlib.MAX_WBITS) if coding == "gzip" else None
    body = bytearray()
    wire = 0
    try:
        while wire <= limit and len(body) <= limit and time.monotonic() < op.deadline:
            chunk = response.read1(min(65536, limit + 1 - wire))
            if not chunk:
                break
            wire += len(chunk)
            if decoder is None:
                body.extend(chunk)
            else:
                body.extend(decoder.decompress(chunk, limit + 1 - len(body)))
                if decoder.unused_data or decoder.unconsumed_tail:
                    raise ValueError("压缩内容包含多余数据或超出上限。")
        if time.monotonic() >= op.deadline:
            raise NetworkUnavailable("本次检索已超时，请稍后再试。")
        if (not body or max(wire, len(body)) > limit or (decoder and not decoder.eof)
                or (length is not None and wire != length)):
            raise ValueError("公开记录超限或不完整，未写入文件。")
        return bytes(body)
    except zlib.error:
        raise ValueError("公开记录的压缩校验失败，请重试。") from None
    finally:
        op.left -= max(wire, len(body))


class ApprovedFetch:
    """One bounded operation. Only adapters create URLs, redirects are not followed."""
    def __init__(self, hosts):
        self.hosts = tuple(hosts)
        self.deadline = time.monotonic() + 32
        self.requests = 0
        self.left = MAX_RECORD * 2
        self.context = None
        self.transport = ""
        self.scope = None
        self.refresh = False

    def __call__(self, url):
        try:
            url.encode("ascii")
            parsed = urlsplit(url)
            if (len(url) > 5000 or parsed.scheme != "https" or parsed.hostname not in self.hosts
                    or parsed.netloc != parsed.hostname or parsed.fragment or not parsed.path.startswith("/")
                    or re.search(r"[\x00-\x20\\\x7f]", url)):
                raise ValueError()
        except (ValueError, UnicodeError, AttributeError, TypeError):
            raise ValueError("该地址不属于所选数据源。") from None
        self.requests += 1
        if self.requests > 8 or self.left <= 0 or self.deadline < time.monotonic():
            raise ValueError("已达到本次检索上限，请缩小范围。")
        if not _NETWORK.acquire(timeout=1):
            raise ValueError("正在查询其他来源，请稍后重试。")
        try:
            host = parsed.hostname
            with _GATE:
                pause = max(0, _LAST.get(host, 0) + 0.30 - time.monotonic())
                _LAST[host] = time.monotonic() + pause
            if pause:
                time.sleep(pause)
            path = parsed.path + ("?" + parsed.query if parsed.query else "")
            if self.context is None:
                self.context = ssl.create_default_context()
            remaining = self.deadline - time.monotonic()
            if remaining <= 0:
                raise ValueError("本次检索已超时，请稍后再试。")
            conn = http.client.HTTPSConnection(host, timeout=min(remaining, 10), context=self.context)
            response = None
            try:
                conn.request("GET", path, headers={
                    "User-Agent": "CrystalDataToolkit/5.3.0 (desktop research reference lookup)",
                    "Accept-Encoding": "gzip, identity", "Connection": "close"})
                response = conn.getresponse()
                if response.status == 404:
                    if _lookup_path(parsed.path):
                        raise NoHit("未找到匹配的公开记录，请核对编号或更换关键词。")
                    raise LinkUnavailable("此来源的检索接口不可用（HTTP 404），请改用官方页面或更换来源。")
                if response.status == 410:
                    raise LinkUnavailable("来源链接已失效（HTTP 410）。请重新检索。")
                if response.status in (301, 302, 303, 307, 308):
                    # No redirect is followed here. Reopen the approved original
                    # page, never a Location target supplied by the response.
                    raise PageNeeded("来源暂时无法直查，请使用内置阅读器核对官网。")
                if response.status == 501:
                    raise ValueError("此来源暂不支持本次查询（HTTP 501），请更换来源或查本机库。")
                retry_hint = response.getheader("Retry-After")
                if response.status == 429 or (
                        response.status == 503 and retry_hint is not None):
                    # Do not change transport while the host asks us to wait.
                    raise ProviderBusy(retry_hint)
                if response.status in (401, 403):
                    raise VerificationRequired("来源要求授权或验证，请在工具内打开官方页面。",
                                               target=url,status=response.status)
                if response.status == 457:
                    raise ValueError("该来源在当前网络区域不可用，可切换数据源或继续查本机库。")
                if response.status in (408, 500, 502, 503, 504):
                    raise NetworkUnavailable("来源响应超时或暂不可用，请稍后重试。")
                if response.status != 200:
                    raise ValueError("来源暂时无法直查，请使用内置阅读器核对官网。")
                data = _read_response(response, self)
                if (data[:4096].lstrip().lower().startswith((b"<!doctype html",b"<html"))
                        and re.search(rb"(?i)just a moment|verify (?:that )?you are (?:a )?human|"
                                      rb"captcha challenge|verification required|type\s*=\s*['\"]?password\b",
                                      data[:16384])):
                    raise VerificationRequired("来源要求授权或验证，请在工具内打开官方页面。",
                                               target=url,status=200)
                self.transport = host
                return data
            finally:
                try:
                    if response is not None:
                        response.close()
                finally:
                    conn.close()
        except ssl.SSLCertVerificationError:
            raise ValueError("无法核验数据源证书。请检查系统时间和网络环境。") from None
        except ssl.SSLError:
            raise ValueError("未能与数据源建立安全连接，请检查系统时间和网络环境。") from None
        except socket.gaierror:
            raise NetworkUnavailable("无法解析数据源域名，请检查网络或改查本机库。") from None
        except TimeoutError:
            raise NetworkUnavailable("连接或读取数据源超时，请稍后重试或更换来源。") from None
        except (http.client.HTTPException, OSError, UnicodeError):
            raise NetworkUnavailable("未能连接数据源，请检查网络，或继续浏览本机资料。") from None
        finally:
            _NETWORK.release()


def _text(value, size=180):
    if not isinstance(value, (str, int, float)) or isinstance(value, bool):
        return ""
    return " ".join(str(value).split())[:size]


def _object(raw):
    try:
        out = json.loads(raw)
        if isinstance(out, dict):
            return out
    except (ValueError, UnicodeError, RecursionError):
        pass
    raise ValueError("来源未返回可读取的记录，可能需要网页验证。")


def _compounds(raw):
    table = _object(raw).get("PropertyTable")
    rows = table.get("Properties") if isinstance(table, dict) else None
    if not isinstance(rows, list):
        raise ValueError("PubChem 物性表格式有变化，未解析。")
    result = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        cid = _text(row.get("CID"))
        if not _CID.fullmatch(cid):
            continue
        fields = {label: _text(row[key], 800) for label,key in (
            ("分子式","MolecularFormula"),("相对分子质量","MolecularWeight"),
            ("IUPAC 名称","IUPACName"),("InChIKey","InChIKey")) if _text(row.get(key))}
        if not fields:
            continue
        result.append(dict(id=cid, title=_text(row.get("IUPACName"),140) or fields.get("分子式") or "CID "+cid,
                           summary=" · ".join(filter(None, ("CID "+cid, fields.get("分子式"),
                                                           fields.get("InChIKey")))),
                           fields=fields, url="https://pubchem.ncbi.nlm.nih.gov/compound/"+cid,format="json"))
    if rows and not result:
        raise ValueError("PubChem 记录缺少有效编号或物性，未采用。")
    return result


def _prop_url(path):
    return _PUG + path + "/property/" + _PROPERTIES + "/JSON"


def _pubchem(query, limit, fetch):
    # Formula and name have different semantics. Never silently merge salt,
    # tautomer and stereoisomer records sharing a formula.
    marker, _, payload = query.partition(":")
    if marker.casefold() in {"formula", "分子式"} and _:
        value = payload.strip()
        if not re.fullmatch(r"(?:[A-Z][a-z]?[0-9]{0,4}){1,40}", value):
            raise ValueError("示例为 formula:SiO2，请核对分子式的大小写和下标。")
        match = _object(fetch(_PUG+"fastformula/"+value+"/cids/JSON?MaxRecords="+str(limit)))
        listing = match.get("IdentifierList")
        ids = listing.get("CID") if isinstance(listing,dict) else None
        if not isinstance(ids,list):
            raise ValueError("未收到物质编号，请稍后按分子式重试。")
        ids = [str(v) for v in ids[:limit] if _CID.fullmatch(str(v))]
        if not ids:
            return []
        rows = _compounds(fetch(_prop_url("cid/"+",".join(ids))))
        if any(row["id"] not in ids for row in rows):
            raise ValueError("物性记录与查询的 CID 不一致。")
        return rows[:limit]
    cid = re.fullmatch(r"(?:cid[: ]*)?([1-9][0-9]{0,11})", query, re.I)
    if cid:
        rows = _compounds(fetch(_prop_url("cid/"+cid[1])))
        if any(row["id"] != cid[1] for row in rows):
            raise ValueError("物性记录与查询的 CID 不一致。")
    else:
        if query in {".",".."}:
            raise ValueError("请填写化合物名称或 CID。")
        rows = _compounds(fetch(_prop_url("name/"+quote(query,safe=""))))
    return rows[:limit]


def _journals(source, query, limit, fetch):
    issn = JOURNALS[source]
    if query.lower().startswith("doi:"):
        query = query[4:].strip()
    data = _object(fetch(_CROSSREF+"journals/"+issn+"/works?"+urlencode(
        {"query.bibliographic":query,"rows":limit,"select":"DOI,title,author,published,volume,issue,page,ISSN"})))
    message = data.get("message")
    if not isinstance(message,dict) or not isinstance(message.get("items"), list):
        raise ValueError("未收到期刊元数据。可在工具内打开期刊官网。")
    rows = []
    for item in message["items"][:limit]:
        if (not isinstance(item,dict) or not isinstance(item.get("title"),list) or not item["title"]
                or not _DOI.fullmatch(_text(item.get("DOI")))):
            continue
        if "ISSN" in item and (not isinstance(item["ISSN"],list) or issn not in item["ISSN"]):
            continue
        doi = item["DOI"]
        title = re.sub(r"<[^>]{1,120}>","",html.unescape(_text(item["title"][0],500)))
        if not title:
            continue
        names = item.get("author")
        authors = ", ".join((" ".join(_text(a.get(k)) for k in ("given","family","name"))).strip()
                            for a in (names[:8] if isinstance(names,list) else []) if isinstance(a,dict))
        date = item.get("published")
        parts = date.get("date-parts") if isinstance(date,dict) else None
        year = _text(parts[0][0]) if (isinstance(parts,list) and parts and isinstance(parts[0],list)
                                      and parts[0]) else ""
        fields = {"DOI":doi,"作者":authors[:650],"出版年":year,"卷":_text(item.get("volume")),
                  "期":_text(item.get("issue")),"页码":_text(item.get("page")),"ISSN":issn,
                  "来源":"Crossref · 仅书目信息，全文以期刊授权为准"}
        rows.append(dict(id=doi,title=title,summary=" · ".join(filter(None,(year,authors[:110],doi))),
                         url=DIRECTORY[source]["url"],fields={k:v for k,v in fields.items() if v},format=""))
    return rows


def _adapter(source):
    if source in JOURNALS:
        return None, ("api.crossref.org",)
    if source == "pubchem":
        return None, ("pubchem.ncbi.nlm.nih.gov",)
    if source == "cod" or source in OPTIMADE:
        from . import reference_structures523 as adapter
    elif source == "heas":
        from . import reference_heas523 as adapter
    elif source == "refractiveindex":
        from . import reference_optics523 as adapter
    else:
        raise ValueError("该来源需在工具内通过官方页面检索。")
    return adapter, adapter.HOSTS[source]


def request(source, scope, refresh):
    _, hosts = _adapter(source)
    fetch = ApprovedFetch(hosts)
    fetch.scope = scope
    fetch.refresh = refresh
    return fetch


def transport(fetch):
    return fetch.transport if isinstance(getattr(fetch, "transport", None), str) else ""


def record(source, row):
    if not isinstance(row, dict) or not isinstance(row.get("fields"),dict):
        raise ValueError("来源返回了无法识别的记录。")
    key = row.get("id")
    if (not isinstance(key,str) or not 1 <= len(key) <= 180 or not key.strip()
            or any(ord(c)<32 for c in key)):
        raise ValueError("来源记录编号不规范。")
    fields = {_text(k,100):_text(v,1200) for k,v in list(row["fields"].items())[:28] if _text(v,1200)}
    url = row.get("url")
    if not official_url(source,url):
        url = DIRECTORY[source]["url"]
    attributes = {}
    if source == "refractiveindex":
        digest = row.get("catalogDigest")
        if not isinstance(digest, str) or not re.fullmatch("[a-f0-9]{64}", digest):
            raise ValueError("光学记录缺少目录摘要。")
        attributes["catalogDigest"] = digest
    return dict(**attributes,source=source, kind="online", id=key, title=_text(row.get("title"),500) or key,
                summary=_text(row.get("summary"),600), fields=fields, url=url,
                format=row["format"] if row.get("format") in ("yml","csv","cif","json") else "")


def search(source, query, limit=16, fetch=None):
    adapter, hosts = _adapter(source)
    fetch = fetch or ApprovedFetch(hosts)
    try:
        if source in JOURNALS:
            rows = _journals(source, query, limit, fetch)
        elif source == "pubchem":
            rows = _pubchem(query, limit, fetch)
        else:
            rows = adapter.search(source, query, limit, fetch)
    except NoHit:
        return []
    except (KeyError,IndexError,TypeError,ArithmeticError,RecursionError):
        raise ValueError("来源记录不完整，请在官方页面核对。") from None
    distinct = {}
    for row in rows[:limit]:
        item = record(source, row)
        distinct.setdefault(item["id"], item)
    return list(distinct.values())


def acquire(source, ident, fetch=None, *, expected=None):
    adapter, hosts = _adapter(source)
    fetch = fetch or ApprovedFetch(hosts)
    if source == "pubchem":
        if not _CID.fullmatch(ident):
            raise ValueError("请填写有效的 PubChem CID。")
        raw = fetch(_prop_url("cid/"+ident))
        if [row["id"] for row in _compounds(raw)] != [ident]:
            raise ValueError("物性记录与选定 CID 不符，未保存。")
        return raw,"json"
    if adapter is None:
        raise ValueError("此处仅提供书目信息，请从期刊官网核对全文。")
    if source == "refractiveindex":
        return adapter.acquire(source,ident,fetch,expected=expected)
    return adapter.acquire(source,ident,fetch)
