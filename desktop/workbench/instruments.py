"""Instrument reader interface: (asset, prepared curve) -> axis, coordinates, named channels."""
from io import BytesIO
from zipfile import ZipFile, BadZipFile
import math


def text(asset,curve):
    from .analysis import parse_curve, validate_instrument
    curve = curve or parse_curve(asset["content"], asset.get("mapping"))
    if curve.instrument_text:
        validate_instrument(curve.instrument_text, asset["kind"])
    return curve.values()


def spectrum(asset,curve):
    from . import jcamp
    if asset["suffix"] in jcamp.SUFFIXES:
        return jcamp.read(asset, curve)
    if asset["suffix"] == ".spc":
        from . import spc
        return spc.read(asset, curve)
    from .analysis import with_file, legacy, jasco
    if asset["suffix"] in jasco.SUFFIXES:
        import json
        from .jws_metadata import needs_review
        if "metadata" in asset.keys() and asset["metadata"] and needs_review(json.loads(asset["metadata"])):
            raise ValueError("旧 JWS 的轴或信号标记需复核，请先按原件重读。")
        raw = asset["content"]
        if asset["suffix"] == ".jrs" or raw.startswith(jasco.MODERN_MAGIC):
            header = jasco.modern_header(raw, kind=asset["kind"])
            xs = [header["start"] + i * header["step"] for i in range(header["points"])]
            return header["axis"], xs, [(header["signals"][0]["signal"], jasco.modern_values(raw, header))]
    label,series=with_file(asset,legacy.read_any_series)
    xs=list(series[0][1]) if series else []
    if any(list(x)!=xs for _,x,_ in series):
        raise ValueError("仪器各通道的横轴不同，请分别导入。")
    return label,xs,[(name,list(ys)) for name,_,ys in series]


def workbook(asset,curve):
    """Reject ambiguous worksheets or cached formula values rather than silently dropping points."""
    from openpyxl import load_workbook
    from .analysis import MAX_CHANNELS,MAX_POINTS
    file=BytesIO(asset["content"])
    try:
        with ZipFile(file) as archive:
            entries=archive.infolist()
            if (len(entries)>2048 or sum(m.file_size for m in entries)>96*1024*1024 or
                    any(m.filename.lower().endswith("vbaproject.bin") for m in entries)):
                raise ValueError("工作簿超出限制或含宏，请导出纯数值表。")
        file.seek(0)
        book=load_workbook(file,read_only=True,data_only=False,keep_links=False)
        try:
            if len(book.worksheets)!=1:
                raise ValueError("请将所需的一个工作表单独另存为 XLSX。")
            sheet=book.worksheets[0]
            if (sheet.max_column or 0)>MAX_CHANNELS+1 or (sheet.max_row or 0)>MAX_POINTS+1:
                raise ValueError("工作表范围过大，请检查行列数和空白格式。")
            sheet.reset_dimensions()
            xs=[]
            channels=[]
            for i,row in enumerate(sheet.iter_rows(),1):
                if i>MAX_POINTS+1 or not 2<=len(row)<=MAX_CHANNELS+1:
                    raise ValueError(f"工作表第 {i} 行缺列或超出限制。")
                if any(cell.data_type in ("f","e") for cell in row):
                    raise ValueError(f"第 {i} 行有公式或错误值，请先另存为数值。")
                vals=[cell.value for cell in row]
                if i==1:
                    if not all(isinstance(v,str) and 0<len(v.strip())<=100 for v in vals):
                        raise ValueError("XLSX 首行须为列名，首列为横坐标，其余为强度。")
                    label=vals[0].strip()
                    headers=[v.strip() for v in vals[1:]]
                    if len(set(headers))!=len(headers):
                        raise ValueError("工作表通道名不能重复。")
                    channels=[(title,[]) for title in headers]
                    continue
                if len(vals)!=len(channels)+1 or not all(type(v) in (int,float) and math.isfinite(v) for v in vals):
                    raise ValueError(f"工作表第 {i} 行有缺值、非数值或列数异常。")
                xs.append(vals[0])
                for (_,ys),value in zip(channels,vals[1:]):
                    ys.append(value)
            if not xs:
                raise ValueError("工作表没有曲线数据。")
            return label,xs,channels
        finally:
            book.close()
    except (BadZipFile,KeyError,IndexError,TypeError,OSError) as exc:
        raise ValueError("无法读取 XLSX，请检查工作表和文件格式。") from exc


def reader(suffix):
    from .analysis import PARSERS, opus
    if opus.is_opus(suffix):
        return opus.read
    for _,_,formats,fn in PARSERS:
        if suffix in formats:
            return fn
    raise ValueError("没有匹配的曲线解析器。")
