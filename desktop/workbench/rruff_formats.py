"""Read-only previews for files offered by the RRUFF Project.

A display trace is a min/max envelope of original points in source order.
Saving always uses the bytes received, never the display representation.
"""
from __future__ import annotations

import base64
import csv
from decimal import Decimal
import io
import math
from pathlib import Path
import re
import struct
from urllib.parse import unquote, urlsplit
from zipfile import ZipFile, BadZipFile

from .rruff_site import SAMPLE, STRUCTURE, TYPES, filter_terms

MIB = 1024 * 1024
MAX_FILE = 64 * MIB
MAX_ZIP = 8 * 1024 * MIB
MAX_EXPANDED = 16 * 1024 * MIB
_EXT = re.compile(r"(?i)\.(txt|csv|dat|xy|asc|tsv|amc|dif|cif|jdx|dx)$")
_WEB = re.compile(rb"(?i)<!doctype\s+html|<html\b|<body\b|<script\b|<form\b|confirm you are human|access denied")
_ID = re.compile(r"(?im)^\s*_database_code_amcsd\s+['\"]?([0-9]{1,7})(?![0-9])")
_AMCSD = re.compile(r"(?im)^\s*#*\s*AMCSD(?:\s+(?:code|ID|number))?\s*[:=#]?\s*(\d{5,7})(?!\d)")
_OFFICIAL_XY = re.compile(r"(?:^|[ _.-])xy[_ -]+(raw|processed)(?=[ _.-]|$)",re.I)
_NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eEdD][-+]?\d+)?"
_PAIR = re.compile(r"^\s*("+_NUMBER+r")(?:[ ]+|[ ]*[,;\t][ ]*)("+_NUMBER+r")\s*[,;]?\s*$")
_ANGLE = re.compile(r"(?:^|[ _])(\d{1,3}-\d{3})(?:[ _-]+(cw|ccw))?(?=[ _]|\.|$)", re.I)


def _short(value, size=320):
    return " ".join(str(value).replace("\x00", "").split())[:size]


def decode(raw):
    if not raw or _WEB.search(raw[:16384]) or raw.startswith((b"MZ", b"\x7fELF")):
        raise ValueError("返回了网页、验证提示或无效内容，未当作科研数据。")
    try:
        if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
            text = raw.decode("utf-16")
        else:
            text = raw.decode("utf-8-sig")
    except UnicodeError:
        try:
            text = raw.decode("cp1252")
        except UnicodeError:
            raise ValueError("无法识别此文本的编码。") from None
    if ("\0" in text or _WEB.search(text[:12000].encode()) or
            not text.strip() or text.lstrip().startswith(("{", "[{"))):
        raise ValueError("文件缺少可核对的数据或包含网页内容。")
    return text


def spectrum_rows(text, offset=0):
    """Page original lexemes in acquisition order, never the display envelope."""
    if type(offset) is not int or not 0 <= offset < 1_500_000:
        raise ValueError("请选择有效的数据页。")
    rows=[]
    count=0
    for line in io.StringIO(text,newline=None):
        if match:=_PAIR.fullmatch(line):
            if count>=offset:
                if len(rows)==100:
                    return dict(rows=rows,offset=offset,next=count)
                rows.append(list(match.groups()))
            count+=1
    if not rows:
        raise ValueError("当前数据页没有测点。")
    return dict(rows=rows,offset=offset,next=None)


def _wavelength_a(s):
    m=re.fullmatch(r"(?i)(\d{1,8}(?:\.\d{1,15})?)\s*(nm|å|a|angstroms?)",s.strip())
    if m and Decimal(m[1])>0:
        return Decimal(m[1]) * (10 if m[2].casefold()=="nm" else 1)


def _comparison_axis(fields, info, origin):
    """Permit a shared X axis only for explicit and compatible measurements.

    Keep the original axes and values. Only the comparison key canonicalizes
    the excitation wavelength, to Å, without assuming a radiation source.
    """
    technique=info["technique"]
    x=(fields.get("XUNITS") or fields.get("X UNITS") or "").casefold()
    x=re.sub(r"[\s()]+", "", x.replace("θ","theta").replace("⁻¹","-1").replace("−","-"))
    if technique=="XRD" and origin in {"experimental", "calculated"}:
        if re.fullmatch(r"2theta/?(?:°|deg(?:rees?)?)", x):
            axis="2theta-deg"
        elif re.fullmatch(r"d(?:-?spacing)?/?(?:å|angstroms?)", x):
            axis="d-angstrom"
        else:
            return
        allowed=("XRAY WAVELENGTH","X-RAY WAVELENGTH","WAVELENGTH","WAVELENGTH (NM)")
    elif technique=="Raman" and x in ("cm-1","cm^-1","1/cm","ramanshift/cm-1"):
        axis="raman-cm-1"
        allowed=("RAMAN WAVELENGTH","WAVELENGTH","WAVELENGTH (NM)")
    else:
        return
    values=set()
    for k in allowed:
        if not fields.get(k):
            continue
        s=fields[k].strip()
        if k=="WAVELENGTH (NM)" and re.fullmatch(r"\d+(?:\.\d+)?",s):
            s+=" nm"
        values.add(s)
    # RRUFF Raman filenames encode excitation in nanometres.
    if not values and technique=="Raman":
        values.add(info["wavelength"])
    wavelengths=set()
    for s in values:
        value = _wavelength_a(s)
        if value is None:
            return
        wavelengths.add(value)
    if len(wavelengths)==1:
        return dict(axis=axis,wavelengthA=format(wavelengths.pop().normalize(),"f"))


def _spectrum(text, meta, technique):
    points = []
    # Encoded or scaled JCAMP data require the dedicated importer. Never
    # display their stored tokens as an already decoded physical signal.
    if (any(k in meta for k in ("DATATABLE","NTUPLES"))
            or "XYDATA" in meta and re.sub(r"\s+","",meta["XYDATA"]).upper()!="(XY..XY)"
            or any(k in meta and not re.fullmatch(r"\+?1(?:\.0+)?",meta[k])
                   for k in ("XFACTOR","YFACTOR"))):
        return None
    ended=False
    for line in io.StringIO(text,newline=None):
        stripped=line.strip()
        if not stripped:
            continue
        if re.fullmatch(r"(?i)##END\s*=?",stripped):
            ended=True
            continue
        if stripped.startswith("##") and points:
            return None
        if stripped.startswith(("#", ";", "//")):
            continue
        if ended:
            return None
        m = _PAIR.fullmatch(line)
        if m:
            pair = [float(v.lower().replace("d", "e")) for v in m.groups()]
            if not all(math.isfinite(v) and abs(v) < 1e100 for v in pair):
                raise ValueError("谱图中存在无效坐标。")
            if len(points) >= 1_500_000:
                raise ValueError("该谱图超过单次预览点数上限。")
            points.append(pair)
        elif points or re.match(r"^\s*[+-]?(?:\d+\.?\d*|\.\d+|nan|inf)[\s,;]", line, re.I):
            return None  # Preserve extra columns or missing values as a table.
    if declared := meta.get("NPOINTS"):
        if declared.strip().isdigit() and int(declared) != len(points):
            raise ValueError("文件声明点数与实际数据不符。")
    if len(points) < 2:
        return None
    # Preserve both extrema in every display bucket, including narrow Raman peaks.
    n = len(points)
    shown = points
    if n > 2400:
        width = math.ceil((n-2)/1199)
        shown = [points[0]]
        for start in range(1, n-1, width):
            rng = range(start, min(start+width, n-1))
            key = lambda idx: points[idx][1]
            for j in sorted({min(rng, key=key), max(rng, key=key)}):
                shown.append(points[j])
        shown.append(points[-1])
    x, y = meta.get("XUNITS") or meta.get("X UNITS"), meta.get("YUNITS") or meta.get("Y UNITS")
    return dict(kind="spectrum", points=shown, count=n, rawRows=spectrum_rows(text),
                x=_short(x or "X · 未标单位"), y=_short(y or "Y · 未标单位"),
                bounds=[min(p[i] for p in points) for i in (0,1)] +
                       [max(p[i] for p in points) for i in (0,1)])


def _structure(raw, name, text):
    from .analysis import read_structure
    if not all(re.search(r"(?im)^\s*_cell_length_"+v+r"\s", text) for v in "abc"):
        raise ValueError("此 CIF 缺少晶胞边长，无法核对结构。")
    try:
        st = read_structure(dict(kind="structure", suffix=".cif", content=raw))
    except ValueError as error:
        if "_atom_site_" not in text.lower():
            return dict(kind="text", text=text[:24000], warning="缺少原子坐标，仅显示 CIF 原文。")
        raise ValueError("CIF 位点或晶胞无法解析，请核对原记录。") from error
    import structurelib
    from server.structure_display import view_geometry
    from .crystal_workspace import preview_issues
    if not all(math.isfinite(float(x)) for x in st["cell"]):
        raise ValueError("CIF 晶胞参数无效。")
    sites=st["sites"]
    if not all(math.isfinite(float(site[k])) for site in sites for k in ("fx","fy","fz","occ")):
        raise ValueError("CIF 位点或占位率含非有限值。")
    result = dict(kind="structure", cell=st["cell"], formula=st.get("formula_sum") or "",
                  cellRaw=st.get("cell_raw"), issues=preview_issues(st),
                  readerNotes=[_short(s) for s in st.get("warnings", ())[:100]],
                  group=st.get("sg_name") or "", sites=len(st["sites"]),
                  siteRows=[[site["label"],site["element"],*[
                      value if value is not None else "—" for value in site["source_values"]]]
                      for site in sites[:500]],
                  text=text[:24000])
    if len(st["sites"]) * max(1, len(st.get("ops", ()))) <= 1200:
        model = structurelib.build_model(st)
        if model["atoms"]:
            result["geometry"] = view_geometry(model, name)
    if "geometry" not in result:
        result["warning"] = "结构超出交互预览范围，已保留晶胞参数和原文。"
    if len(sites)>500:
        result["limitedSites"] = True
    return result


def _cif_id(text):
    """An example quoted in a CIF note is not the identity of the block."""
    if "_database_code_amcsd" not in text.lower():
        return ""
    quoted = False
    values = set()
    pending = False
    for line in io.StringIO(text,newline=None):
        if line.startswith(";"):
            quoted = not quoted
            pending = False
            continue
        if quoted or not line.strip() or line.lstrip().startswith("#"):
            continue
        check = "_database_code_amcsd " + line if pending else line
        pending = line.split("#",1)[0].strip().lower()=="_database_code_amcsd"
        if m := _ID.match(check):
            values.add(m[1].zfill(7))
    if len(values)>1:
        raise ValueError("同一晶体数据块中有多个 AMCSD 编号，请核对来源。")
    return next(iter(values),"")


def _identity(name, text, group, *, archive=""):
    import jws2csv as J
    meta = J._parse_rruff_headers(text[:32768]) if text else {}
    info = {k:_short(v) for k,v in list(meta.items())[:42] if len(k)<90 and v}
    match = SAMPLE.search(name)
    rid = match[1].upper() if match else ""
    declared = SAMPLE.search(meta.get("RRUFFID", ""))
    ids={m[1].upper() for line in re.findall(r"(?im)^##\s*RRUFFID\s*=\s*([^\r\n]+)",text)
         if (m:=SAMPLE.search(line))}
    if len(ids)>1:
        raise ValueError("原件中出现多个 RRUFF 编号，请分别核对。")
    if declared:
        v = declared[1].upper()
        if rid and rid != v and not (rid.startswith(v+"-") or v.startswith(rid+"-")):
            raise ValueError("文件名和表头中的 RRUFF 编号不一致。")
        rid = max((v, rid), key=len)
    aid = ""
    if group == "amcsd" or name.lower().endswith((".amc", ".cif", ".dif")):
        val = STRUCTURE.search(name)
        if val:
            aid = val[1]
    official = _cif_id(text)
    if not official and (group=="amcsd" or name.lower().endswith((".dif",".amc"))) and not name.lower().endswith(".cif"):
        if am := _AMCSD.search(text[:32768]):
            official = am[1].zfill(7)
    if official:
        if aid and aid != official:
            raise ValueError("文件名与原文的 AMCSD 编号不符。")
        aid = official
    fields = name.split("__")
    mineral = _short(meta.get("NAMES") or (fields[0] if len(fields)>1 else ""),120)
    descriptor = (name+" "+str(meta.get("FILETYPE",""))).lower()
    technique = ""
    if "raman" in descriptor:
        technique = "Raman"
    elif "infrared" in descriptor or "ftir" in descriptor:
        technique = "IR"
    elif (re.search(r"powder|x[-_ ]?ray|xrd",descriptor)
          or _OFFICIAL_XY.search(name) or _OFFICIAL_XY.search(archive)):
        technique = "XRD"
    elif "mossbauer" in descriptor or "mössbauer" in descriptor:
        technique = "Mössbauer"
    elif "nvir" in descriptor or "reflectance" in descriptor:
        technique = "NVIR"
    wavelength = _short(J._rruff_wavelength(meta))
    if technique == "Raman" and len(fields)>3 and re.fullmatch(r"\d{2,4}(?:\.\d+)?",fields[3]):
        explicit = re.fullmatch(r"(\d{2,4}(?:\.\d+)?)\s*(?:nm)?",wavelength,re.I)
        for key in ("RAMAN WAVELENGTH","WAVELENGTH","WAVELENGTH (NM)"):
            value=meta.get(key, "").strip()
            if re.fullmatch(r"\d{2,4}(?:\.\d+)?",value):
                value += " nm"
            stated = _wavelength_a(value)
            if stated is not None and abs(stated-Decimal(fields[3])*10)>=10:
                raise ValueError("原件的激光波长与文件名不符，请核对记录。")
        if not wavelength:
            wavelength = fields[3]+" nm"
        elif explicit:
            wavelength = explicit[1]+" nm"
    angle = _ANGLE.search(name)
    orientation = " ".join(filter(None, angle.groups())).lower() if angle else ""
    for key in ("ORIENTATION","RAMAN ORIENTATION","DIRECTION"):
        if direction := _ANGLE.search(meta.get(key,"")):
            stated = " ".join(filter(None,direction.groups())).lower()
            if angle and (direction[1]!=angle[1] or direction[2] and angle[2] and stated!=orientation):
                raise ValueError("原件方向与所选附件不符，请核对记录。")
            if len(stated)>len(orientation):
                orientation=stated
    declared_state = " ".join([descriptor, *(meta.get(key,"").lower() for key in
                                ("PROCESSING","PROCESSING STATE","DATA TYPE","DATATYPE"))])
    processed = bool(re.search(r"(?<![a-z])processed(?![a-z])", declared_state))
    raw = bool(re.search(r"(?<![a-z])(?:raw|unprocessed)(?![a-z])", declared_state))
    if processed and raw and technique in ("Raman","IR","NVIR","Mössbauer"):
        raise ValueError("原件同时标有原始与处理状态，请核对文件名与表头。")
    state = "processed" if processed and not raw else "raw" if raw and not processed else ""
    if aid and not mineral:
        named=re.search(r"(?im)^\s*_chemical_name_mineral\s+(.+?)\s*$",text)
        if named:
            mineral=_short(named[1].strip("'\""),120)
    if not state and (xy:=_OFFICIAL_XY.search(archive)):
        state=xy[1].lower()
    return dict(record=rid or aid, amcsd=aid, mineral=mineral, technique=technique,
                wavelength=wavelength, direction=orientation, processing=state,
                metadata=info)


def _xrd_source(name, archive, fields):
    """Do not infer an experimental or calculated trace from 'processed' alone."""
    marks=set()
    hints=[name,archive]
    hints.extend(fields.get(k,"") for k in ("FILETYPE","DATA TYPE","DATATYPE","DATA SOURCE",
                                             "XY DATA","PATTERN TYPE","XRD TYPE","TITLE"))
    for value in hints:
        for m in _OFFICIAL_XY.finditer(value):
            marks.add("experimental" if m[1].lower()=="raw" else "calculated")
        if re.search(r"(?i)(?<![a-z])(?:measured|experimental|observed)(?![a-z])",value):
            marks.add("experimental")
        if re.search(r"(?i)(?<![a-z])(?:calculated|simulated|theoretical)(?![a-z])",value):
            marks.add("calculated")
    if len(marks)>1:
        return dict(origin="conflict",label="粉末衍射 · 来源冲突",
                    warning="实验谱与计算谱标识冲突，仅供核对原文，请勿直接用于对照。")
    if "experimental" in marks:
        return dict(origin="experimental",label="粉末衍射 · 实验谱")
    if "calculated" in marks:
        return dict(origin="calculated",label="粉末衍射 · 计算谱")
    return dict(origin="unknown",label="粉末衍射 · 未标明实验或计算")


def _table_records(text, query):
    """Use the same delimiter, quoted fields and filtering for preview and export."""
    if not isinstance(query,str) or len(query)>160:
        raise ValueError("无效的数据表筛选条件。")
    source=io.StringIO(text,newline="")
    first=source.readline()
    delimiter=max(("\t",",",";"),key=first.count)
    if not first.count(delimiter):
        raise ValueError("缺少表头或分隔符。")
    source.seek(0)
    reader=csv.reader(source,delimiter=delimiter,strict=True)
    matches=filter_terms(query)
    try:
        header=next(reader)
        if not header or len(header)>4096:
            raise ValueError("请核对数据表的列数和表头。")
        yield header
        total=0
        for record in reader:
            if not record:
                continue
            total+=1
            if total>1_500_000:
                raise ValueError("数据表记录数超过预览上限。")
            yield record if not query or matches(" ".join(record).casefold()) else None
    except (csv.Error,StopIteration):
        raise ValueError("数据表格式不完整，无法可靠地分列。") from None


def table_rows(text, *, query="", offset=0):
    """Page source records including quoted multiline fields. No formula evaluation."""
    if type(offset) is not int or not 0<=offset<=1_500_000:
        raise ValueError("无效的数据表页码。")
    records=_table_records(text,query)
    header=next(records)
    clipped=len(header)>36 or any(len(x)>300 for x in header)
    rows=[[v[:300] for v in header[:36]]]
    count=total=0
    for record in records:
        total+=1
        if record is None:
            continue
        if offset<=count<offset+99:
            rows.append([v[:300] for v in record[:36]])
            clipped |= len(record)>36 or any(len(x)>300 for x in record)
        count+=1
    result=dict(kind="table",rows=rows,label="数据表",count=count,total=total,
                columns=[v[:300] for v in header],
                offset=offset,query=query,pageSize=99,next=offset+99 if offset+99<count else None)
    if clipped:
        result["warning"]="仅显示前 36 列及每格前 300 个字符，下载保留原文。"
    return result


def _csv_value(value):
    # Keep signed measurements, precision, missing values and detection limits.
    # Excel may evaluate formula prefixes even after whitespace or a hidden BOM.
    bare=re.sub(r"^[\s\ufeff\u200b-\u200f\u2060]+","",value)
    if (bare.startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠"))
            and bare not in {"-","+"} and not re.fullmatch(_NUMBER+r"(?:\(\d+\))?\s*",bare)):
        return "'"+value
    return value


def export_columns(text, name, query, columns):
    """Return a derivative CSV. Never write or substitute the selected original."""
    if not isinstance(name,str) or not name.lower().endswith((".csv",".tsv",".txt")):
        raise ValueError("只支持从 IMA 文本表导出所选列。")
    records=_table_records(text,query)
    header=next(records)
    if (not isinstance(columns,list) or not 1<=len(columns)<=len(header)
            or not all(type(i) is int and 0<=i<len(header) for i in columns)
            or len(set(columns))!=len(columns)):
        raise ValueError("请核对要导出的列，不能重复或超出原表范围。")
    stream=io.BytesIO()
    with io.TextIOWrapper(stream,encoding="utf-8-sig",newline="") as target:
        writer=csv.writer(target)
        writer.writerow([_csv_value(header[i]) for i in columns])
        count=0
        for record in records:
            if record is None:
                continue
            if len(record)>len(header):
                raise ValueError("原表中存在多余字段，请核对后再导出。")
            writer.writerow([_csv_value(record[i]) if i<len(record) else "" for i in columns])
            count+=1
            if stream.tell()>MAX_FILE:
                raise ValueError("导出数据过大，请缩小列或记录范围。")
        target.flush()
        if not count or stream.tell()>MAX_FILE:
            raise ValueError("没有符合筛选的记录或超过导出范围。")
        return stream.getvalue()


def _labelled_rows(text):
    """Read only explicit column headings. Never guess an hkl order or units."""
    from itertools import islice
    lines = io.StringIO(text, newline=None)
    for line in islice(lines, 250):
        header = line.strip().lstrip("#;!").strip()
        if not header or len(header)>512:
            continue
        sep = next((c for c in ("\t", ",", ";") if c in header), None)
        columns = [s.strip() for s in header.split(sep)]
        if not 2<=len(columns)<=36 or not all(columns):
            continue
        names = {s.casefold().replace("-","").replace("_","") for s in columns}
        sites = {"x","y","z"}<=names and names & {"atom","site","element","label"}
        indexed = {"h","k","l"}<=names
        peaks = (names & {"2theta","2θ","d","dspacing","d(å)","d(a)"} and
                 names & {"intensity","i","i/imax","i(%)","int","int."})
        if not (sites or indexed or peaks):
            continue
        rows = [columns]
        for sample in islice(lines, 105):
            raw = sample.strip(" \r\n")
            if not raw or re.fullmatch(r"[_\s=-]+",raw):
                if len(rows)>1:
                    break
                continue
            row = [v.strip() for v in raw.split(sep)]
            if (len(row)!=len(columns) or any(len(v)>256 for v in row)
                    or not any(re.search(r"\d",v) for v in row)):
                break
            rows.append(row)
            if len(rows)==101:
                break
        return rows if len(rows)>1 else None
    return None


def _text_preview(raw, name, group, text, info, archive=""):
    import jws2csv as J
    ext = name.lower().rsplit(".",1)[-1]
    key = name.lower()
    source = info["technique"]
    ident = info["record"]
    fields = J._parse_rruff_headers(text[:32768])
    # Branch on source before suffix. An experimental DIF peak list must
    # never become an experimental XY trace or an AMCSD structure.
    if ext == "cif" or re.search(r"(?im)^\s*_cell_length_a\s+",text) and "_atom_site_" in text.lower():
        return _structure(raw,name,text)
    if "refinement_output" in key or "refinement output" in key:
        return dict(kind="text",label="晶胞精修输出",text=text[:32000])
    label = ""
    if (ext == "dif" or re.search(r"(?:^|[ _.-])dif(?:\b|_)", key)
            or archive.casefold()=="dif.zip"):
        label = ("AMCSD · DIF 表" if group=="amcsd" or STRUCTURE.fullmatch(ident)
                 else "粉末衍射 · 实验峰表" if SAMPLE.fullmatch(ident) or source=="XRD" or archive.casefold()=="dif.zip"
                 else "DIF 表 · 来源待核对")
    elif "refinement_data" in key:
        label = "晶胞精修 · 反射数据"
    elif ext == "amc" or re.search(r"(?:^|[ _.-])amc(?:\b|_)",key):
        label = "AMCSD · AMC 晶体数据"
    if label:
        if not re.search(r"\d", text):
            raise ValueError("表格中缺少有效数据。")
        return dict(kind="text",label=label,text=text[:32000],labelledRows=_labelled_rows(text))
    if ext not in {"csv","tsv"} or source:
        if trace := _spectrum(text, fields, source):
            if source=="XRD":
                trace.update(_xrd_source(name,archive,fields))
            key = _comparison_axis(fields, info, trace.get("origin"))
            if key is not None:
                trace["comparison"] = key
            return trace
    from itertools import islice
    lines = list(islice(io.StringIO(text,newline=None),150))
    if not any(l.strip() for l in lines) or len(lines)<2:
        raise ValueError("文件没有可预览的数据。")
    if ((ext in {"csv","tsv"} and any(sep in lines[0] for sep in ",;\t"))
            or ext=="txt" and "\t" in lines[0]):
        return table_rows(text)
    if source and not any(s.strip() and not s.lstrip().startswith(("#",";","//"))
                          for s in io.StringIO(text,newline=None)):
        raise ValueError("文件没有可读取的谱图或实验数据。")
    return dict(kind="text",text=text[:32000],label="原始文本")

def _image(raw):
    from PIL import Image, ImageOps
    try:
        with Image.open(io.BytesIO(raw), formats=("PNG", "JPEG")) as pic:
            w,h = pic.size
            if w*h > 48_000_000:
                raise ValueError("图片过大，请在官网查看。")
            pic.thumbnail((2000,1600))
            stream = io.BytesIO()
            ImageOps.exif_transpose(pic).convert("RGB").save(stream, "JPEG", quality=92)
            return dict(kind="image", width=w,height=h,image=base64.b64encode(stream.getvalue()).decode())
    except (OSError, Image.DecompressionBombError):
        raise ValueError("图片不完整或像素数超限。") from None


def _excel(raw, ext, index):
    if type(index) is not int or not 0<=index<256:
        raise ValueError("请选择有效工作表。")
    if ext == "xls":
        from .rruff_xls import preview
        return preview(raw,index)
    from .excel_tables import _open
    with _open(raw) as (_,sheets,_):
        if index>=len(sheets):
            raise ValueError("找不到工作表。")
        sheet=sheets[index]
        rows = [[str(v)[:300] if v is not None else "" for v in r] for r in
                sheet.iter_rows(max_row=min(sheet.max_row or 100,100),
                                max_col=min(sheet.max_column or 36,36),values_only=True)]
        return dict(kind="table", rows=rows, sheets=[s.title for s in sheets], sheet=index)


def _parts(raw,name):
    """Use explicit public delimiters only. Never guess records from blank lines."""
    if not name.lower().endswith((".txt",".amc",".dif",".cif")):
        return []
    # CIF data blocks are outside semicolon-delimited fields. Other AMCSD
    # text compilations use a line of underscores or asterisks.
    pos=0
    starts=[]
    delimiters=[]
    quoted=False
    for match in re.finditer(rb"[^\r\n]*(?:\r\n|\n|\r|$)", raw):
        line=match[0]
        check=line.removeprefix(b"\xef\xbb\xbf") if pos==0 else line
        if check.startswith(b";"):
            quoted=not quoted
        elif not quoted:
            check=check.lstrip(b" \t")
            if check[:5].lower()==b"data_" and check[5:].strip():
                starts.append(pos)
            elif re.fullmatch(rb"[ \t]*(?:_{10,}|\*{10,})\s*",line):
                delimiters.append((pos,pos+len(line)))
            if len(starts)+len(delimiters)>150000:
                raise ValueError("文档记录数超过预览上限。")
        pos+=len(line)
    if len(starts)>1:
        return list(zip(starts,starts[1:]+[len(raw)]))
    if delimiters and not starts:
        spans=list(zip([0]+[j for _,j in delimiters],[i for i,_ in delimiters]+[len(raw)]))
        spans=[(a,b) for a,b in spans if raw[a:b].strip()]
        if len(spans)>1 and all(re.search(rb"(?i)(amcsd|_database_code_amcsd)\D{0,25}\d{5,7}(?!\d)",raw[a:min(a+8192,b)]) for a,b in spans):
            return spans
    return []


def segments(raw,name,*,query="",offset=0,index=None):
    if type(offset) is not int or not 0<=offset<=150000 or not isinstance(query,str) or len(query)>160:
        raise ValueError("请核对记录页码和关键词。")
    parts=_parts(raw,name)
    if not parts:
        if index is not None:
            raise ValueError("该文件不含合并记录。")
        return None
    if index is not None and (type(index) is not int or not 0<=index<len(parts)):
        raise ValueError("请选择文档中的有效记录。")
    matches=filter_terms(query)
    count=0
    items=[]
    for i,(start,end) in enumerate(parts):
        if index is not None and index!=i:
            continue
        head=raw[start:min(start+8192,end)].decode("utf-8",errors="replace")
        if head.lstrip("\ufeff \t").lower().startswith("data_"):
            record = _cif_id(raw[start:end].decode("utf-8",errors="replace"))
        else:
            code=_ID.search(head) or _AMCSD.search(head) or re.search(
                r"(?im)(?:_database_code_amcsd|amcsd)\D{0,25}(\d{5,7})(?!\d)",head)
            record = code[1].zfill(7) if code else ""
        label=record or f"Block-{i+1}"
        if index is not None:
            ext="cif" if "_cell_length_a" in head.lower() else name.rsplit(".",1)[-1]
            if ext.lower()=="txt" and (match:=re.search(r"(?i)(?:^|[ _.-])(amc|dif)(?:\b|_)",name)):
                ext=match[1].lower()
            return f"{label}.{ext}",raw[start:end]
        if STRUCTURE.fullmatch(query) and query != record:
            continue
        if not matches((label+" "+head).casefold()):
            continue
        if offset<=count<offset+80:
            items.append(dict(index=i,name=f"{label} · {_short(head.splitlines()[0],88)}",size=end-start))
        count+=1
    return dict(kind="collection",members=items,count=count,query=query,offset=offset,total=len(parts),
                next=offset+len(items) if offset+len(items)<count else None)


def describe(raw, name, group, *, sheet=0, archive=""):
    if not raw or len(raw)>MAX_FILE:
        raise ValueError("单条预览文件为空或超过 64 MiB。")
    if _WEB.search(raw[:1024]) and not raw.startswith((b"%PDF-", b"\x89PNG",b"\xff\xd8")):
        raise ValueError("收到的是网页或验证提示，未加入参考库。")
    ext = name.rsplit(".",1)[-1].lower()
    if ext not in TYPES:
        raise ValueError("尚不支持这种文件格式。")
    if (group in {"amcsd","packs"} or ext in {"amc","cif","dif"}
            or ext=="txt" and b"_cell_length_a" in raw.lower()):
        if multi:=segments(raw,name):
            return dict(record="",mineral="",technique="AMCSD",details=multi)
    text = decode(raw) if _EXT.search(name) else ""
    archive=unquote(urlsplit(archive or "").path.rsplit("/",1)[-1])
    identity=_identity(name,text,group,archive=archive)
    if ext in {"jpg","jpeg","png"}:
        details=_image(raw)
    elif ext in {"xls","xlsx"}:
        details=_excel(raw, ext, sheet)
    elif ext=="pdf":
        if not raw.startswith(b"%PDF-") or b"%%EOF" not in raw[-4096:]:
            raise ValueError("PDF 文件不完整。")
        details=dict(kind="pdf")
    elif text:
        details=_text_preview(raw,name,group,text,identity,archive)
    else:
        raise ValueError("文件内容与名称不匹配。")
    return dict(**identity,details=details)


def zip_listing(path, *, query="", offset=0, verify=False, index=None, exact_member=None):
    """No ZIP extraction. Look up a member by its position, never by a client path."""
    if type(offset) is not int or not 0<=offset<=500000 or not isinstance(query,str) or len(query)>160:
        raise ValueError("无效的数据包页码或筛选条件。")
    if index is not None and (type(index) is not int or not 0<=index<500000):
        raise ValueError("请选择数据包中的文件。")
    try:
        # Bound central-directory allocation before ZipFile creates Python objects.
        import zipfile
        with Path(path).open("rb") as f:
            end = zipfile._EndRecData(f)
            if not end or end[4]>500_000 or end[5]>128*MIB:
                raise ValueError("压缩包目录超出预览上限。")
        with ZipFile(path) as z:
            entries = z.infolist()
            if not entries or len(entries)>500_000:
                raise ValueError("数据包目录异常。")
            seen=set()
            total=0
            matching=[]
            count=0
            matches=filter_terms(query)
            records=0
            for position,member in enumerate(entries):
                fn=member.filename
                if exact_member is not None and fn==exact_member:
                    index=position
                norm=fn.replace("\\","/").rstrip("/")
                if (fn!=member.orig_filename or norm.casefold() in seen or len(fn)>1024 or
                        any(part in {"",".",".."} or ":" in part for part in norm.split("/")) or
                        (member.external_attr>>16)&0o170000 == 0o120000 or member.flag_bits&1):
                    raise ValueError("数据包含重复、加密、链接或越界条目。")
                seen.add(norm.casefold())
                if member.is_dir():
                    continue
                records+=1
                total+=member.file_size
                if (total>MAX_EXPANDED or member.file_size>MAX_ZIP or
                        member.file_size>max(8*MIB,member.compress_size*1500)):
                    raise ValueError("数据包展开体积异常。")
                if matches(fn.casefold()):
                    if offset<=count<offset+80:
                        matching.append(dict(index=position,name=fn,size=member.file_size))
                    count+=1
            if not total:
                raise ValueError("数据包没有文件。")
            if exact_member is not None and index is None:
                raise ValueError("本机包中找不到该条目，请重建索引后重试。")
            if verify and z.testzip() is not None:
                raise ValueError("数据包完整性校验失败。")
            if index is not None:
                if index>=len(entries) or entries[index].is_dir() or entries[index].file_size>MAX_FILE:
                    raise ValueError("包内文件不存在或超过单件预览上限。")
                member=entries[index]
                name=member.filename.replace("\\","/").rsplit("/",1)[-1]
                if name.lower().endswith(".zip"):
                    raise ValueError("不支持打开嵌套压缩包。")
                return name,z.read(member)
            return dict(kind="archive",members=matching,count=count,offset=offset,query=query,total=records,
                        next=offset+len(matching) if offset+len(matching)<count else None)
    except (BadZipFile, RuntimeError, NotImplementedError, EOFError, struct.error, OSError):
        raise ValueError("无法读取压缩包，请检查完整性。") from None
