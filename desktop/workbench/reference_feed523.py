"""Searchable cards shared by the desktop reader and the paired desktop API."""
from __future__ import annotations

import hashlib
from itertools import zip_longest
import json
import re
import unicodedata

from .reference_directory523 import DIRECTORY, LESSONS
from .store import pack


def folded(s):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", str(s))).casefold()


def _matches(q, record):
    text = folded(" ".join(str(x) for x in record))
    return all(folded(term) in text for term in q.split())


def _valid_numbers(filters):
    allowed = {"ri", "biref", "density", "peak", "tolerance"}
    if (not isinstance(filters,dict) or filters.keys() - allowed or
            any(type(v) not in (float,int) or not 0 <= v < 1e8 for v in filters.values()) or
            any(filters.get(key) == 0 for key in ("ri","density")) or
            "tolerance" in filters and "peak" not in filters):
        raise ValueError("请检查折射率、双折射率、相对密度、峰位和容差。")
    if "peak" in filters and filters.keys() - {"peak","tolerance"}:
        raise ValueError("请将宝石学范围检索与峰位检索分开。")


def _match_peak(filters, peaks):
    return "peak" not in filters or any(abs(p-filters["peak"]) <= filters.get("tolerance",5)
                                         for p in peaks)


def reference_key(item):
    return hashlib.sha256(pack([item[key] for key in ("kind","source","id")]).encode()).hexdigest()


def card(kind, source, code, title, summary, fields, *, bands=(), unit=""):
    item = dict(kind=kind,source=source,id=code,title=title,summary=summary,fields=fields)
    if bands:
        item.update(bands=list(bands)[:160],unit=unit)
    return item


def _minerals(q, filters):
    import jws2csv as J
    elements = re.fullmatch(r"(?:元素|element)\s*[:：]\s*(.+)",q,re.IGNORECASE)
    rows = J.mineral_search(elements[1],"element") if elements else J._MINERAL_DB
    for item in rows:
        title = item["cn"]+" · "+item["en"]
        formula, system = item["formula"], item["system"]
        bands = item.get("bands") or []
        if not elements and not _matches(q,(title,formula,system,*(note for x,note in bands))):
            continue
        peaks = [float(x) for x,note in bands]
        if not _match_peak(filters,peaks):
            continue
        fields = {"化学式":formula,"晶系":system,
                  **{f"{x:g} cm⁻¹":str(note) for x,note in bands},
                  "用途":"本机内置参考峰位。等高标线不表示实测强度，峰位相近不能单独确定矿物种。"}
        yield card("mineral","mineral",item["en"],title,f"{formula} · {system}",fields,
                   bands=peaks,unit="cm⁻¹")


def _guides(q):
    from .handbook import CHAPTERS
    for chapter in CHAPTERS:
        for pos,topic in enumerate(chapter["topics"]):
            if _matches(q,(chapter["title"],topic["title"],topic["text"],chapter["entry"])):
                yield card("guide","guide",chapter["key"]+"-"+str(pos),topic["title"],topic["text"],
                           {"章节":chapter["title"],"操作入口":chapter["entry"]})


def _lessons(q, sources=False, group=""):
    for key,source in DIRECTORY.items():
        if group and source["group"] != group:
            continue
        question,answer,exercise = LESSONS[key]
        if not _matches(q, (key, source["title"],source["terms"],question,answer,exercise)):
            continue
        if sources:
            yield card("source",key,key,source["title"],source["terms"],{"学习提示":question})
        else:
            yield card("lesson",key,key,question,answer,{"试一试":exercise,"延伸检索":source["title"]})


def _user_library(store,q,filters,gem):
    from . import reference_store
    table = "gem_library" if gem else "peak_library"
    ranges = {"ri":"折射率","biref":"双折射率","density":"相对密度"}
    with store.connect() as db:
        for row in db.execute(f"""SELECT * FROM {table} p WHERE retired=0 AND
                version=(SELECT MAX(version) FROM {table} WHERE id=p.id) ORDER BY rowid DESC"""):
            entry=reference_store.unpack(row,gem)["entry"]
            if not _matches(q,entry.values()):
                continue
            fields={"来源":entry["citation"],"实验条件":entry["conditions"],"版本":str(row["version"])}
            key=row["id"]+"-"+str(row["version"])
            if gem:
                values=entry["ranges"]
                if any(k not in values or not values[k][0] <= v <= values[k][1]
                       for k,v in filters.items()):
                    continue
                limits={ranges[k]:f"{lo:g}–{hi:g}" for k,(lo,hi) in values.items()}
                fields.update(limits)
                fields.update({k:v for k,v in entry.items() if k not in {"ranges","title","citation","conditions"}})
                summary=" · ".join(k+" "+v for k,v in limits.items()) or entry["conditions"]
                yield card("gem","gem",key,entry["title"],summary,fields)
            else:
                kind,peaks=entry["kind"],entry["positions"]
                technique,unit={"raman":("拉曼","cm⁻¹"),"ir":("红外","cm⁻¹"),"uvvis":("UV–Vis–NIR","nm")}[kind]
                # A wavenumber query must never match a wavelength or mix IR and Raman.
                if "peak" in filters and (kind!="raman" or not _match_peak(filters,peaks)):
                    continue
                fields["峰位 / "+unit]="、".join(f"{x:g}" for x in peaks)
                yield card("peak","peak",key,entry["title"],f"{technique} · {len(peaks)} 个参考峰",
                           fields,bands=peaks,unit=unit)


def _structures(store,q):
    from .cif_index import REVISION
    with store.connect() as db:
        for row in db.execute("""SELECT a.id,a.name,p.name AS sample,i.info
                FROM cif_index i JOIN assets a ON i.asset=a.id AND i.digest=a.sha256
                JOIN projects p ON p.id=a.project WHERE i.revision=? ORDER BY a.rowid DESC""",(REVISION,)):
            info=json.loads(row["info"])
            labels=[info.get("formula"),info.get("group"),info.get("number")]
            if "error" in info or not _matches(q,(row["name"],row["sample"],*labels,*info["elements"])):
                continue
            fields={"样品":row["sample"],"化学式":str(info["formula"] or "未提供"),
                    "空间群":str(info["group"] or "未提供"), "来源":info["origin"] or "样品 CIF",
                    "晶胞 / Å":" · ".join(f"{x:g}" for x in info["cell"][:3]),
                    "α、β、γ / °":" · ".join(f"{x:g}" for x in info["cell"][3:]),
                    "体积 / Å³":f"{info['volume']:.6g}"}
            if info["warnings"]:
                fields["提示"]="；".join(info["warnings"][:4])
            yield card("cif","cif",row["id"],row["name"]," · ".join(str(x) for x in labels if x),fields)


def browse(store,q,scope,filters,offset,limit,group=""):
    _valid_numbers(filters)
    if scope not in {"discover","mineral","learn","sources","gem","peak","cif"}:
        raise ValueError("未知的检索范围。")
    if group not in {"","gem","chem","crystal"} or group and scope not in {"sources","learn"}:
        raise ValueError("请选择合适的学科分组。")
    if filters:
        if "peak" in filters and scope not in {"mineral","peak","discover"}:
            raise ValueError("峰位筛选仅适用于拉曼参考库。")
        if "peak" not in filters and scope != "gem":
            raise ValueError("物性范围筛选仅适用于本机宝石参考库。")
    if scope=="discover":
        sections=[_minerals(q,filters)]
        if not filters:
            sections.extend([_lessons(q),_guides(q)])
        if q or filters:
            sections.append(_user_library(store,q,filters,False))
            if not filters:
                sections.extend([_structures(store,q),_user_library(store,q,{},True)])
    elif scope=="learn":
        sections=[_lessons(q,group=group)]
        if not group:
            sections.append(_guides(q))
    else:
        sections=[{"mineral":_minerals(q,filters),"sources":_lessons(q,True,group),
                   "gem":_user_library(store,q,filters,True),"peak":_user_library(store,q,filters,False),
                   "cif":_structures(store,q)}[scope]]
    # Round robin across sections. Do not put hundreds of manual paragraphs
    # before the user's first mineral or matching crystal record.
    page=[]
    rank=0
    try:
        for group_rows in zip_longest(*sections):
            for item in group_rows:
                if item is None:
                    continue
                if rank>=offset:
                    if len(page)>=limit:
                        return page,rank
                    page.append(item)
                rank+=1
    finally:
        for section in sections:
            section.close()
    return page,None
