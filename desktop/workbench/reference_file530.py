"""Summarise a single human-approved export without registering it as public."""
import csv
from hashlib import sha256
import io
import re
import secrets

from .store import now

_HTML=re.compile(rb"(?i)<(?:!doctype\s+html|html|script|form|iframe|body|input|head)(?:[>\s/])")
_CONTROLS=re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u202a-\u202e\u2066-\u2069]")


def _text(data):
    for encoding in ("utf-8-sig","gb18030"):
        try:
            text=data.decode(encoding)
        except UnicodeDecodeError:
            continue
        if _CONTROLS.search(text):
            break
        return text
    raise ValueError("导出文件有不可识别的编码或控制字符。")


def _csv(text):
    excerpt=[]
    width=0
    count=0
    try:
        rows=csv.reader(io.StringIO(text,newline=""),strict=True)
        for row in rows:
            if not row:
                continue
            if count==0:
                width=len(row)
            if len(row)!=width or not 2<=width<=512 or count>=250000:
                raise ValueError("CSV 列数不一致或超出预览范围。")
            for cell in row:
                value=cell.lstrip()
                if value.startswith(("=","@")) or (value.startswith(("-","+")) and
                    not re.fullmatch(r"[+-](?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?",value)):
                    raise ValueError("CSV 含可能被电子表格执行的字段，请在来源导出纯数值或文本。")
            if count<8:
                excerpt.append("  ·  ".join(v[:70] for v in row[:10]))
            count+=1
    except csv.Error:
        raise ValueError("CSV 内容不完整或格式无效。") from None
    if count<2:
        raise ValueError("未收到可预览的 CSV 表格。")
    return dict(fields={"记录行数（含表头）":str(count),"列数":str(width)},excerpt=excerpt)


def _ris(text):
    fields={}
    count=0
    current=None
    for line in text.splitlines():
        if not line.strip():
            continue
        hit=re.fullmatch(r"([A-Z0-9]{2})  -\s*(.*)",line)
        if not hit:
            if current is not None and line.startswith((" ","\t")):
                continue
            raise ValueError("RIS 字段标识无效。")
        tag,value=hit.groups()
        if tag=="TY" and current is None and value:
            current={}
        elif current is None or tag=="TY":
            raise ValueError("RIS 文献起止标识不匹配。")
        elif tag=="ER":
            if not current:
                raise ValueError("RIS 条目缺少可核对的文献信息。")
            if count==0:
                fields=current
            count+=1
            current=None
        elif tag in {"TI","T1","AU","A1","PY","Y1","DO","JO","JF","T2"} and value:
            name={"TI":"题名","T1":"题名","AU":"首位作者","A1":"首位作者","PY":"年份",
                  "Y1":"日期","DO":"DOI","JO":"期刊","JF":"期刊","T2":"来源"}[tag]
            current.setdefault(name,value[:520])
    if not count or current is not None:
        raise ValueError("RIS 文献记录不完整。")
    return dict(fields={"文献数":str(count),**fields})


def preview(root,params,data):
    from .reference_desk523 import _describe,_remember
    if _HTML.search(data):
        raise ValueError("官网返回的是网页内容，未登记为附件。")
    source=params["source"]
    name=params["name"]
    ident,_,fmt=name.rpartition(".")
    fmt=fmt.lower()
    if fmt=="cif":
        details,_=_describe(source,ident,data,fmt)
    elif fmt=="csv":
        details=_csv(_text(data))
    elif fmt=="ris":
        details=_ris(_text(data))
    else:
        raise ValueError("文件类型未登记。")
    response=dict(source=source,id=ident.strip(),website=True,interactive=True,
        checkedAt=now(),format=fmt,filename=name,handle=secrets.token_hex(16),
        transport=params["host"],details=details,cached=False,
        choices=[dict(format=fmt,size=len(data),sha256=sha256(data).hexdigest(),derived=False)])
    _remember(root,source,response["id"],{fmt:data},response)
    return response
