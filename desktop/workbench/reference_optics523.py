"""RefractiveIndex.INFO nk catalog (CC0-1.0), with no general YAML loader.

https://github.com/polyanskiy/refractiveindex.info-database/tree/main/database
https://refractiveindex.info/about
The parent supplies an allow-listed, bounded fetch. Queries never become URLs.
Only exact tabulations become CSV. Do not sample formulas or interpolate grids.
"""
import csv
import json
from hashlib import sha256
from decimal import Decimal, InvalidOperation
from html import unescape
from io import StringIO
import math
import re
import unicodedata
from urllib.parse import quote, urlencode, urlsplit

from .reference_cache523 import MemoryReads, NetworkUnavailable, key


HOSTS = {"refractiveindex": ("raw.githubusercontent.com", "refractiveindex.info")}
_SITE = "https://refractiveindex.info/database/"
_REPO = "https://raw.githubusercontent.com/polyanskiy/refractiveindex.info-database/main/database/"
_INDEX = MemoryReads(entries=4, size=8*1024**2, fresh=180, retain=180)
_MAX = 8 * 1024 * 1024
_NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
_BAD = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ud800-\udfff\u2028-\u202e\u2066-\u2069]")
# Search the catalog's material names, not inferred gem varieties or treatments.
_NAMES = {
    "石英": "quartz", "二氧化硅": "SiO2", "熔融石英": "fused silica",
    "金刚石": "diamond", "钻石": "diamond", "石墨": "graphite",
    "方解石": "calcite", "白云石": "dolomite", "碳酸钙": "CaCO3",
    "刚玉": "Al2O3", "蓝宝石": "sapphire", "氧化铝": "Al2O3",
    "金红石": "rutile", "二氧化钛": "TiO2", "萤石": "CaF2",
    "尖晶石": "spinel", "锆石": "zircon", "氧化锆": "ZrO2",
    "硅": "Si", "银": "Ag", "金": "Au", "水": "H2O", "玻璃": "glass",
    "普通光": "(o)", "非寻常光": "(e)", "寻常光": "(o)",
}


def _check(valid, message="光学数据格式不完整，请核对官方记录。"):
    if not valid:
        raise ValueError(message)


def _read(fetch, url):
    raw = fetch(url)
    _check(isinstance(raw, bytes) and 0 < len(raw) <= _MAX,
           "光学记录为空或超过 8 MiB。")
    try:
        text = raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeError:
        raise ValueError("光学记录不是有效的 UTF-8 文件。") from None
    _check(not _BAD.search(text) and text.count("\n") <= 260000)
    return raw, text


def _scalar(s):
    s = s.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'":
        s = s[1:-1]
    return s


def _plain(text):
    # Retain article URLs and DOIs as inert text. Do not treat <100> as HTML.
    text = re.sub(r"""<a\b[^<>]{0,512}?\bhref=['"](https?://[^'"\s<>]+)['"][^<>]{0,512}>""",
                  r"\1 ", text, flags=re.I)
    text = re.sub(r"<br\s*/?>", " ", text, flags=re.I)
    text = re.sub(r"</?[A-Za-z][^<>]{0,1024}>", "", text)
    return " ".join(_BAD.sub("", unescape(text)).split())


def _fold(text):
    text = unicodedata.normalize("NFKD", text).casefold()
    text = "".join(c for c in text if not unicodedata.combining(c))
    return text.replace("μm", "um").replace("–", "-").replace("−", "-")


def _safe(part):
    # No URL escapes, dot segments, drive prefixes, fragments or controls.
    part = unicodedata.normalize("NFKC", part)
    return (0 < len(part) <= 160 and part == part.strip() and part not in {".", ".."}
            and not re.search(r"""[%\\/:?#<>"\x00-\x1f]""", part)
            and not any(unicodedata.category(c).startswith("C") for c in part))


def _path(path):
    parts = path.split("/")
    # Manufacturer specifications such as specs/schott/optical/N-BK7.yml
    # are listed in catalog-nk but do not have a separate nk directory.
    return (4 <= len(parts) <= 10 and (parts[-2] == "nk" or
            (parts[0] == "specs" and "n2" not in parts)) and parts[-1].endswith(".yml")
            and len(parts[-1]) > 4 and all(_safe(p) for p in parts))


def _catalog(fetch, base):
    """Bind a validated catalog to its origin, data directory and short lifetime."""
    def load():
        _, text = _read(fetch, base + "catalog-nk.yml")
        data = _parse(text)
        return json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()

    scope = getattr(fetch, "scope", None)
    if not isinstance(scope, bytes):
        return _parse(_read(fetch, base + "catalog-nk.yml")[1])
    data, _, _ = _INDEX.read(key(scope, base), load, refresh=fetch.refresh, fallback=False)
    fetch.transport = urlsplit(base).hostname
    return json.loads(data)


def _parse(text):
    """Read only SHELF → BOOK → PAGE, name, data and page group headings."""
    records, ambiguous = {}, set()
    shelf = book = page = label = material = group = current = ""
    book_depth = 0
    for raw in text.splitlines():
        _check(len(raw) <= 4096, "光学目录包含异常长的条目。")
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition(":")
        if not sep:
            continue
        value = _scalar(value)
        if key == "- SHELF":
            shelf, book, page, material, label, group = value, "", "", "", "", ""
            current = "shelf"
        elif key == "- BOOK":
            book, page, material, label, group = value, "", "", "", ""
            book_depth = len(raw) - len(raw.lstrip())
            current = "book"
        elif key == "- DIVIDER":
            group = _plain(value) if len(raw) - len(raw.lstrip()) > book_depth else ""
            page = current = ""
        elif key == "- PAGE":
            page, label, current = value, "", "page"
        elif key == "name":
            if current == "book":
                material = _plain(value)
            elif current == "page":
                label = _plain(value)
        elif key == "data" and current == "page":
            ident = f"{shelf}/{book}/{page}"
            if (not all(_safe(p) for p in (shelf, book, page)) or len(ident) > 120
                    or not _path(value) or not material or not label):
                continue
            if ident in records:
                ambiguous.add(ident)
                continue
            records[ident] = (material, label, group, value)
            _check(len(records) <= 30000, "光学目录超出记录上限。")
    for ident in ambiguous:
        records.pop(ident, None)
    _check(records, "未读到有效的光学目录，请在官网核对。")
    return records


def _edition(ident, item):
    # One ID may have different paths or conditions in the two public editions.
    body = json.dumps([ident, *item], ensure_ascii=False, separators=(",",":")).encode()
    return sha256(body).hexdigest()


def _url(ident):
    shelf, book, page = ident.split("/")
    return "https://refractiveindex.info/?" + urlencode(dict(shelf=shelf, book=book, page=page))


def search(source: str, query: str, limit: int, fetch) -> list[dict]:
    _check(source == "refractiveindex" and type(limit) is int and 1 <= limit <= 100,
           "请选择有效的光学数据来源和记录数。")
    _check(isinstance(query, str) and 0 < len(query.strip()) <= 180 and not _BAD.search(query),
           "请输入材料、化学式、作者或实验条件。")
    terms = _fold(" ".join(_NAMES.get(t, t) for t in query.split())).split()
    _check(terms and len(terms) <= 24, "请精简光学检索词。")
    result = []
    try:
        catalog = _catalog(fetch, _SITE)
    except NetworkUnavailable:
        catalog = _catalog(fetch, _REPO)
    for ident, (material, label, group, path) in catalog.items():
        words = ident.split("/")
        haystack = _fold(" ".join((ident, material, label, group, path)))
        if not all(t in haystack for t in terms):
            continue
        # Prefer exact formula or author codes to incidental substrings.
        rank = (0 if _fold(ident) == " ".join(terms) else
                1 if _fold(words[1]) in terms else 2 if _fold(words[2]) in terms else 3)
        title = f"{material} · {label.split(':', 1)[0]}"
        fields = {"材料": material, "记录": label, "波长单位": "μm", "原始格式": "YML",
                  "获取方式": "同网格的 n、k 表直接转为 CSV。公式、混合数据和不同网格保留原始 YML。",
                  "来源": "RefractiveIndex.INFO · CC0 1.0"}
        if group:
            fields["分组"] = group
        result.append((rank, dict(id=ident, title=title, summary=" · ".join(filter(None, (group, label))),
                                  url=_url(ident), fields=fields, format="yml",
                                  catalogDigest=_edition(ident, (material,label,group,path)))))
    result.sort(key=lambda r: r[0])
    return [row for _, row in result[:limit]]


def _numbers(text):
    values = re.split(r"\s#", text, maxsplit=1)[0].split()
    _check(values and len(values) <= 64 and all(
        len(v) <= 60 and _NUMBER.fullmatch(v) and math.isfinite(float(v))
        and (float(v) or not re.search("[1-9]", v.lower().split("e", 1)[0])) for v in values),
        "光学记录含无效数字。")
    return values


def _wavelength(token):
    try:
        wave = Decimal(token)
    except InvalidOperation:
        raise ValueError("请核对光学记录的波长。") from None
    _check(float(token) > 0, "波长必须为正值，单位为 μm。")
    return wave


def _sections(text):
    """Read top-level scalar blocks only. Never load tags, aliases or YAML objects."""
    sections = {}
    key = ""
    for raw in text.splitlines():
        _check(len(raw) <= 65536)
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if raw[0] not in " -":
            key, colon, value = raw.partition(":")
            _check(colon and re.fullmatch(r"[A-Z][A-Z0-9_ ]{0,60}", key) and key not in sections)
            sections[key] = []
            value = value.strip()
            if value and value not in {"|", "|-", "|+", ">", ">-", ">+"}:
                _check(key != "DATA" and not value.startswith(("!", "&", "*")))
                sections[key].append(_scalar(value))
        else:
            _check(key)
            sections[key].append(raw)
    _check(sections.get("DATA") and sections.get("REFERENCES"),
           "记录缺少光学数据或原始文献。")
    return sections


def _data(lines):
    blocks = []
    current = None
    data_indent = None
    for raw in lines:
        depth = len(raw) - len(raw.lstrip(" "))
        line = raw.strip()
        if line.startswith("- type:"):
            _check(len(blocks) < 16)
            current = {"type": _scalar(line.partition(":")[2])}
            blocks.append(current)
            data_indent = None
            continue
        _check(current is not None)
        if data_indent is not None and depth > data_indent:
            _check(len(current["data"]) < 200000)
            current["data"].append(_numbers(line))
            continue
        key, colon, value = line.partition(":")
        _check(colon and key in {"data", "wavelength_range", "coefficients"} and key not in current)
        data_indent = None
        if key == "data":
            _check(value.strip() in {"|", "|-", "|+"})
            data_indent = depth
            current["data"] = []
        else:
            current[key] = _numbers(_scalar(value))
    _check(blocks)
    tables = {}
    formula = False
    for block in blocks:
        kind = block["type"]
        if re.fullmatch(r"formula [1-9]", kind):
            _check(set(block) == {"type", "wavelength_range", "coefficients"})
            limits = block["wavelength_range"]
            _check(len(limits) == 2 and _wavelength(limits[0]) < _wavelength(limits[1]))
            formula = True
            continue
        _check(kind in {"tabulated nk", "tabulated n", "tabulated k"}
               and set(block) == {"type", "data"} and block["data"], "光学数据类型或列数不受支持。")
        columns = kind.split()[1]
        _check(columns not in tables)
        previous, direction = None, None
        for row in block["data"]:
            _check(len(row) == len(columns) + 1, "波长、n 或 k 的列数不正确。")
            wave = _wavelength(row[0])
            if previous is not None:
                _check(wave != previous and (direction is None or (wave > previous) == direction),
                       "波长重复或顺序不一致，请核对原记录。")
                direction = wave > previous
            previous = wave
        tables[columns] = block["data"]
    if formula:
        return None
    if len(tables) == 1:
        return next(iter(tables.items()))
    _check(set(tables) == {"n", "k"})
    n, k = tables["n"], tables["k"]
    if len(n) != len(k) or any(Decimal(a[0]) != Decimal(b[0]) for a, b in zip(n, k)):
        return None
    return "nk", [a + b[1:] for a, b in zip(n, k)]


def _csv(ident, sections, table):
    columns, rows = table
    output = StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["Wavelength (μm)", *columns, "Source", "References", "Conditions and notes"])
    # Keep provenance once on the first row. Avoid punctuation that older
    # readers split as a delimiter even inside quotes or mistake for a formula.
    def metadata(text):
        value = re.sub(r"https?://[^\s<>]+", lambda m: m[0].replace(",", "%2C").replace(";", "%3B"),
                       _plain(text)).replace(",", "，").replace(";", "；")
        return "'" + value if value.startswith(("=", "+", "-", "@")) else value
    reference = metadata(" ".join(sections.pop("REFERENCES")))
    comments = metadata(" ".join(f"{key}: {' '.join(values)}" for key, values in sections.items()))
    _check(reference and len(reference) + len(comments) <= 65536, "光学记录的文献或说明无效。")
    for i, row in enumerate(rows):
        writer.writerow([*row, *([_url(ident), reference, comments] if i == 0 else ["", "", ""])])
    raw = output.getvalue().encode("utf-8")
    _check(len(raw) <= _MAX, "转换后的光学数据超过 8 MiB。")
    return raw


def acquire(source: str, ident: str, fetch, *, expected=None) -> tuple[bytes, str]:
    _check(source == "refractiveindex" and isinstance(ident, str) and 0 < len(ident) <= 120
           and ident.count("/") == 2 and all(_safe(p) for p in ident.split("/")),
           "请从检索结果中选择有效的光学记录。")
    # If the transfer breaks, resolve the same ID again in the second
    # publisher catalog. Never attach a primary path to another server.
    selected = expected
    for base in (_SITE, _REPO):
        try:
            item = _catalog(fetch, base).get(ident)
            _check(item is not None, "目录中的光学记录已更改，请重新检索。")
            current = _edition(ident, item)
            if selected is not None:
                _check(current == selected, "光学记录与选定目录不一致，请刷新后再试。")
            selected = current
            raw, text = _read(fetch, base + "data/" + quote(item[-1], safe="/"))
            break
        except NetworkUnavailable:
            if base == _REPO:
                raise
    sections = _sections(text)
    table = _data(sections.pop("DATA"))
    if table is None:
        return raw, "yml"
    return _csv(ident, sections, table), "csv"
