"""Public RRUFF lookups. No browser credentials or user-provided URLs cross the API."""
from __future__ import annotations

from functools import lru_cache
from html.parser import HTMLParser
import re
import time
from threading import Lock
from urllib.parse import parse_qsl, quote, unquote, urljoin, urlsplit

from . import reference_online523 as network
from .reference_directory523 import DIRECTORY, official_url

ORIGIN = "https://www.rruff.net"
PAGES = {
    "samples": "/odr/rruff_sample",
    "amcsd": "/odr/amcsd",
    "ima": "/ima-mineral-list/",
    "cells": "/odr/rruff_cellparams",
    "references": "/odr/rruff_reference",
    "packs": "/about/download-data/",
}
TYPES = frozenset("txt csv tsv xy dat asc jdx dx dif amc cif xls xlsx jpeg jpg png pdf zip".split())
SAMPLE = re.compile(r"(?<![A-Za-z0-9])([RX][0-9]{6}(?:-[0-9]+)?)(?![A-Za-z0-9-])", re.I)
# Attachment digests often contain long runs of digits. Only match a whole
# seven-digit identifier or a labelled AMCSD code, never part of a hash.
_CODE_START = r"(?:(?<![a-z0-9])|(?<=amcsd))"
STRUCTURE = re.compile(_CODE_START+r"(\d{7})(?![a-z0-9])", re.I)
_EMPTY = re.compile(r"(?i)^(?:no (?:matching )?(?:records?|results?|samples?|minerals?)"
                    r"(?: (?:were )?found)?|0 (?:records?|results?|matches))\s*[.!]?$")
_safe_name = re.compile(r"[a-zA-Z][a-zA-Z0-9 -]{0,85}")
_lock = Lock()
_limited_until = 0.0


@lru_cache(maxsize=1)
def names():
    import jws2csv as J
    pairs = [("堇青石", "Cordierite"), ("菫青石", "Cordierite"), ("堇青石（宝石）", "Cordierite"),
             ("铁堇青石", "Sekaninaite"), ("石英", "Quartz"), ("刚玉", "Corundum"),
             ("蓝宝石", "Corundum"), ("红宝石", "Corundum"), ("黄玉", "Topaz"),
             ("钠长石", "Albite"), ("钙长石", "Anorthite"), ("绿柱石", "Beryl"),
             ("祖母绿", "Beryl"), ("海蓝宝石", "Beryl"), ("电气石", "Tourmaline"),
             ("碧玺", "Tourmaline"), ("锆石", "Zircon"), ("尖晶石", "Spinel")]
    pairs.extend((v["cn"], v["en"]) for v in J._MINERAL_DB)
    return tuple(dict.fromkeys(pairs))


def aliases(term):
    return list(dict.fromkeys(en for cn, en in names() if term.casefold() == cn.casefold()))


def same_record(term, record):
    term, record = term.upper(), record.upper()
    return term == record or (bool(SAMPLE.fullmatch(term)) and "-" not in term
                              and record.startswith(term+"-") and bool(SAMPLE.fullmatch(record)))


def filter_terms(query):
    """Keep suffixes, direction and wavelength as whole tokens in compound filters."""
    parts = []
    normalized=re.sub(r"(?<=\d)\s*nm\b","",query.strip().casefold())
    for word in normalized.split():
        if SAMPLE.fullmatch(word):
            pattern = re.escape(word) + (r"(?:-[0-9]+)?" if "-" not in word else "")
            parts.append(re.compile(r"(?<![a-z0-9])"+pattern+r"(?![a-z0-9-])"))
        elif STRUCTURE.fullmatch(word):
            parts.append(re.compile(_CODE_START+word+r"(?![a-z0-9])", re.I))
        elif re.fullmatch(r"\d+(?:\.\d+)?",word):
            token=re.escape(word)+(r"(?:\.0+)?" if "." not in word else "")
            parts.append(re.compile(r"(?<![a-z0-9])(?<!\d\.)"+token+r"(?![a-z0-9]|\.\d)"))
        elif re.fullmatch(r"[0-9]{1,3}-[0-9]{3}|c?cw", word):
            parts.append(re.compile(r"(?<![a-z0-9])"+re.escape(word)+r"(?![a-z0-9])"))
        else:
            names_en = aliases(word) if not word.isascii() else []
            parts.append(re.compile("|".join(re.escape(v.casefold()) for v in [word, *names_en])))
    return lambda value: all(p.search(value) for p in parts)


_SELECTION = frozenset({"id","file","file_id","record","record_id","version","kind",
                        "stage","type","processing","direction","wavelength","format","variant"})


def attachment_key(item):
    """Ignore paging and transient query strings. Preserve public identifier fields."""
    parts = urlsplit(item["url"])
    ids = tuple(sorted((k.lower(), v) for k,v in parse_qsl(parts.query)
                       if k.lower() in _SELECTION
                       and re.fullmatch(r"[a-zA-Z0-9_.-]{1,96}", v)))
    return (parts.hostname.removeprefix("www."), unquote(parts.path), ids, item["name"])


def public_variant(item):
    """Do not expose query strings, temporary access keys or arbitrary values."""
    return " · ".join(f"{k}={v}" for k,v in attachment_key(item)[2])[:240]


def plan(body):
    """Resolve names locally so the consent surface can show the exact outbound term."""
    from .reference_desk523 import _outgoing, _choice
    group = _choice(body, "dataset", PAGES)
    original = _outgoing(body.get("query", ""))
    options = aliases(original) if original else []
    chosen = body.get("alias")
    if chosen is not None and chosen not in options:
        raise ValueError("请选择与当前名称相符的英文名。")
    term = chosen or (options[0] if len(options) == 1 else original)
    if group == "samples" and re.fullmatch(r"[RX][0-9]{6}\.[0-9]+",term,re.I):
        term=term.replace(".","-")
    if SAMPLE.fullmatch(term):
        term = term.upper()
    if STRUCTURE.fullmatch(term) and group == "samples":
        group = "amcsd"
    advanced = body.get("advanced", False)
    if type(advanced) is not bool:
        raise ValueError("无效的检索模式。")
    if not advanced and group!="packs" and not term:
        raise ValueError("请输入矿物名称或编号。")
    # RRUFF documents /<mineral> and /<RRUFF ID>. Never turn paths or
    # arbitrary strings into destinations. Interactive forms own advanced criteria.
    slug = not advanced and group == "samples" and (
        SAMPLE.fullmatch(term) or _safe_name.fullmatch(term) and
        term.lower().strip() not in {"odr", "admin", "login", "logout", "about", "help"})
    entry = ORIGIN + PAGES[group]
    # ODR exposes measurement variants inside their parent sample. Keep the
    # complete variant for matching filenames and validating received content.
    target = term.partition("-")[0] if SAMPLE.fullmatch(term) else term
    url = ORIGIN + "/" + quote(target, safe="-") if slug else entry
    return dict(dataset=group, query=original, term=term, aliases=options,
                ambiguous=len(options) > 1 and not chosen, advanced=advanced,
                url=url, form=entry, direct=bool(slug), host="www.rruff.net")


def public_link(url):
    if not official_url("rruff", url):
        return False
    try:
        parts = urlsplit(url)
        path = unquote(parts.path, errors="strict")
        return (not parts.fragment and not re.search(r"[\x00-\x1f\\]", path)
                and not any(seg in (".", "..") for seg in path.split("/")))
    except (ValueError, UnicodeError):
        return False


def leaf(url, hint=""):
    for value in [hint, unquote(urlsplit(url).path.rsplit("/", 1)[-1])]:
        if (isinstance(value, str) and value and len(value) <= 240
                and not re.fullmatch(r"(?i)(?:con|prn|aux|nul|com[0-9]|lpt[0-9])\..+",value)
                and not re.search(r'[\x00-\x1f<>:"/\\|?*\u202a-\u202e\u2066-\u2069]', value)
                and value.rpartition(".")[2].lower() in TYPES and value.rpartition(".")[0]):
            return value
    return ""


class _Links(HTMLParser):
    """Only inspect published anchors. No inferred private endpoints, JS or forms."""
    def __init__(self, url, accepts=None):
        super().__init__()
        self.url = url
        self.links = {}
        self.accepts = accepts
        self.overflow = False
        self.page = ""
        self.empty = False
        self._anchor = None
        self._skip = []
        self._body = 0

    def handle_starttag(self, tag, attrs):
        attrs=dict(attrs)
        if (self._skip or tag in {"script","style","template","noscript"} or "hidden" in attrs
                or (attrs.get("aria-hidden") or "").lower()=="true"
                or re.search(r"(?i)display\s*:\s*none|visibility\s*:\s*hidden",attrs.get("style") or "")):
            if tag not in {"area","base","br","col","embed","hr","img","input","link","meta",
                           "param","source","track","wbr"}:
                self._skip.append(tag)
            return
        if not self._skip and tag == "body":
            self._body += 1
        if not self._skip and tag == "link":
            self._next(dict(attrs))
        if self._skip or tag != "a":
            return
        self._anchor = (dict(attrs), [])

    def handle_data(self, data):
        if self._anchor is not None and not self._skip:
            self._anchor[1].append(data)
        elif self._body and not self._skip and _EMPTY.fullmatch(" ".join(data.split())):
            self.empty = True

    def _next(self, attrs):
        if "next" not in (attrs.get("rel") or "").lower().split() or not attrs.get("href"):
            return False
        try:
            target = urljoin(self.url, attrs["href"])
        except ValueError:
            return False
        if public_link(target) and target != self.url:
            self.page = target
        return True

    def handle_endtag(self, tag):
        if self._skip:
            if self._skip[-1]==tag:
                self._skip.pop()
            return
        if tag == "body":
            self._body = max(0, self._body - 1)
        if tag != "a" or self._anchor is None:
            return
        a, buf = self._anchor
        self._anchor = None
        try:
            link = urljoin(self.url, a.get("href") or "")
        except ValueError:
            return
        if not a.get("href") or not public_link(link):
            return
        if self._next(a):
            return
        hint = a.get("download") or " ".join("".join(buf).split())
        name = leaf(link) or leaf("", hint)
        if name and (not self.accepts or self.accepts(name)):
            item = dict(url=link, name=name)
            identity = attachment_key(item)
            if len(self.links)>=10000 and identity not in self.links:
                self.overflow = True
                return
            self.links.setdefault(identity, item)


def available():
    with _lock:
        remaining = _limited_until - time.monotonic()
    if remaining > 0:
        raise network.ProviderBusy(str(int(remaining) + 1))


def get(url):
    global _limited_until
    available()
    if not public_link(url):
        raise ValueError("只允许访问 RRUFF 官方地址。")
    try:
        return network.ApprovedFetch(DIRECTORY["rruff"]["hosts"])(url)
    except network.ProviderBusy as exc:
        with _lock:
            _limited_until = max(_limited_until, time.monotonic() + exc.retry_after)
        raise


def search(options, url=None):
    """Return actual downloadable anchors, otherwise keep the live form in the app."""
    available()
    if options["ambiguous"]:
        raise ValueError("此名称对应多种矿物，请先选择英文名。")
    group = options["dataset"]
    if not url and not options["direct"] and (options["advanced"] or group not in {"packs", "amcsd"}):
        return [], "", "form"
    try:
        url = url or options["url"]
        html = get(url).decode("utf-8", errors="replace")
    except network.ProviderBusy:
        raise
    except network.VerificationRequired:
        return [], "", "verification"
    except network.NetworkUnavailable:
        return [], "", "network"
    except network.LinkUnavailable:
        if url != options["url"] or options["url"] == options["form"]:
            raise
        return [], "", "lookup"
    except network.PageNeeded:
        return [], "", "form"
    if re.search(r"(?i)confirm you are human|captcha challenge|verify you are (?:a )?human|"
                 r"verification required|<title[^>]*>\s*just a moment", html):
        return [], "", "verification"
    term = options["term"]
    def accepts(filename):
        if group == "packs":
            return filename.lower().endswith(".zip")
        if SAMPLE.fullmatch(term):
            found = SAMPLE.search(filename)
            return bool(found and same_record(term, found[1]))
        if STRUCTURE.fullmatch(term):
            found = STRUCTURE.search(filename)
            return bool(found and found[1]==term)
        return bool(re.match(re.escape(term)+r"(?:[ _]|\.)",filename,re.I))
    parser = _Links(url, accepts)
    parser.feed(html)
    if parser.overflow:
        return [], "", "form"
    rows = list(parser.links.values())
    if not rows and not parser.page and parser.empty and options["direct"]:
        return [], "", "empty"
    # A landing page, JS shell, or a login page cannot prove an empty search.
    return rows, parser.page, "direct" if rows or parser.page and options["direct"] else "form"
