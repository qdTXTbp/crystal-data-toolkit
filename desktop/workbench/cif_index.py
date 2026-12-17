"""Rebuildable local search index over the immutable CIF assets of all projects."""
import json
import re
from collections import Counter
from functools import reduce
from math import gcd

import structurelib as sl

from .analysis import read_structure
from .lattice import numeric
from .store import input_record,pack

REVISION=1
PARAMETERS=("a","b","c","alpha","beta","gamma","volume")


def describe(asset):
    input_record(asset)
    st=read_structure(asset)
    formula=st.get("formula_sum","")
    if formula in (".","?"):
        formula=""
    elements=sorted({a["element"] for a in st["sites"]})
    origin="CIF" if formula else ""
    if not formula and not st["warnings"] and all(a["occ"]==1 for a in st["sites"]):
        counts=Counter(a["element"] for a in sl.expand(st,merge_disorder=False))
        factor=reduce(gcd,counts.values())
        formula="".join(k+(str(n//factor) if n>factor else "") for k,n in counts.items())
        origin="展开计数约简"
    return dict(formula=formula,origin=origin,elements=elements,group=st["sg_name"],
                number=st["it_number"],cell=st["cell"],volume=sl.cell_volume(st["cell"]),
                warnings=st["warnings"])


def index(store, body):
    # A short step bounds user-visible latency. Reparse only absent or stale entries.
    pending="""FROM assets a LEFT JOIN cif_index i ON i.asset=a.id
               WHERE a.kind='structure' AND (i.asset IS NULL OR i.digest!=a.sha256 OR i.revision!=?)"""
    with store.connect() as db:
        if body.get("rebuild") is True:
            db.execute("DELETE FROM cif_index")
        assets=db.execute("SELECT a.id,a.project "+pending+" ORDER BY a.rowid LIMIT 16",(REVISION,)).fetchall()
    records=[]
    for row in assets:
        asset=store.asset(row["project"],row["id"])
        try:
            info=describe(asset)
        except (ValueError, OSError, sl.StructureError) as exc:
            info={"error":str(exc)[:240]}
        records.append((asset["id"],asset["sha256"],REVISION,pack(info)))
    with store.connect() as db:
        db.executemany("INSERT OR REPLACE INTO cif_index(asset,digest,revision,info) VALUES(?,?,?,?)",records)
        remaining=db.execute("SELECT count(*) "+pending,(REVISION,)).fetchone()[0]
        total=db.execute("SELECT count(*) FROM assets WHERE kind='structure'").fetchone()[0]
    return dict(total=total,remaining=remaining,processed=len(records))


def compact(text):
    return "".join(str(text or "").split()).replace("−","-")


def search(store, body):
    term=str(body.get("query") or "").strip().casefold()
    group=compact(body.get("group")).casefold()
    formula=compact(body.get("formula"))
    elements={k.capitalize() for k in re.split(r"[，,\s]+",str(body.get("elements") or "")) if k}
    if any(not re.fullmatch("[A-Z][a-z]?",k) for k in elements):
        raise ValueError("请用空格分隔元素，例如 Si O。")
    bounds=body.get("ranges",{})
    if not isinstance(bounds,dict):
        raise ValueError("晶胞筛选范围格式错误。")
    for k,v in bounds.items():
        if k not in PARAMETERS or not isinstance(v,list) or len(v)!=2:
            raise ValueError("请用两个端点设置晶胞范围。")
        for value in v:
            if value is not None:
                numeric(value,k)
        if None not in v and v[1]<v[0]:
            raise ValueError("范围上限不能小于下限。")
    offset=body.get("offset",0)
    if type(offset) is not int or offset<0:
        raise ValueError("起始位置无效。")
    hits=0
    items=[]
    failures=[]
    with store.connect() as db:
        for row in db.execute("""SELECT a.id,a.project,a.name,p.name AS sample,i.info
                      FROM cif_index i JOIN assets a ON i.asset=a.id AND i.digest=a.sha256
                      JOIN projects p ON p.id=a.project WHERE i.revision=? ORDER BY a.rowid DESC""",(REVISION,)):
            meta=json.loads(row["info"])
            if "error" in meta:
                failures.append(row["name"]+" · "+meta["error"])
                continue
            if term and term not in (row["name"]+" "+row["sample"]).casefold():
                continue
            if group and group not in (str(meta["number"] or ""),compact(meta["group"]).casefold()):
                continue
            if formula and formula!=compact(meta["formula"]):
                continue
            if not elements.issubset(meta["elements"]):
                continue
            cell=dict(zip(PARAMETERS,[*meta["cell"],meta["volume"]]))
            if any((lo is not None and cell[k]<lo) or (hi is not None and cell[k]>hi)
                   for k,(lo,hi) in bounds.items()):
                continue
            if offset<=hits<offset+50:
                items.append(dict(id=row["id"],project=row["project"],name=row["name"],sample=row["sample"],**meta))
            hits+=1
    return dict(items=items,total=hits,failed=len(failures),errors=failures[:30])


def handle(store,body):
    if body.get("action")=="index":
        return index(store,body)
    if body.get("action")=="search":
        return search(store,body)
    raise ValueError("请选择索引或检索操作。")
