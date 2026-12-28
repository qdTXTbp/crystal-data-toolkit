"""Conservative, local-only import advice. The regular readers still validate every byte.

Only advise_headers() is shared with the optional MCP process. It accepts field
names, never a path or data rows. No network, database or dynamic dispatch.
"""
from __future__ import annotations

from hashlib import sha256
from itertools import islice
import math
import re
import unicodedata

TEXT_KINDS = ("table", "raman", "ir", "uvvis", "xrd")
SPECTRA = ("raman", "ir", "uvvis")
PHOTOS = (".png", ".jpg", ".jpeg")


def _key(name):
    text = unicodedata.normalize("NFKC", name).casefold().replace("−", "-")
    return re.sub(r"[\s_\[\](){}^]+", "", text).replace("μ", "µ")


def _advice(kind, reason, *, options=TEXT_KINDS, charts=(), header=False):
    return dict(kind=kind, reason=reason, options=list(options), charts=list(charts), header=header)


def _table_charts(names):
    """Match combinations. Multiple plausible methods are shown without choosing one."""
    keys = set(names)

    def has(pattern):
        return any(re.fullmatch(pattern, key) for key in keys)

    def multiple(pattern, n=3):
        return sum(bool(re.fullmatch(pattern, key)) for key in keys) >= n

    def all_of(*patterns):
        return all(has(pattern) for pattern in patterns)

    if has("地物|feature") and has("序号|sequence") and has("经度|longitude"):
        return []  # Background geometry, not sample observations.
    suggestions = []
    if all_of("体色|bodycolou?r", "磷光|磷光颜色|phosphorescence") or has("内部结构|结构类别"):
        suggestions.append("phosphorescence")
    if has("生长位置|growthsite") and has("样品编号|编号|id|sampleid|珍珠编号"):
        suggestions.append("pearl_images")
    if all_of("仪器l[*]?|instrumentl[*]?", "视觉l[*]?|visionl[*]?"):
        suggestions.append("lab_pairs")
    if all_of("fe(?:ppm|mg/kg|µg/g)?", "ga(?:ppm|mg/kg|µg/g)?"):
        suggestions.append("element_screen")
    if all_of(*(oxide + "(?:wt%|%)?" for oxide in ("sio2", "na2o", "k2o"))):
        suggestions.append("tas")
    if all_of("h", "k", "l", "i|强度|散射强度|intensity|counts"):
        suggestions.append("reciprocal_volume")
    if all_of("em|easting.*|东坐标.*", "nm|northing.*|北坐标.*", "层位|layer|stratum|深度.*"):
        suggestions.append("kriging")
    if all_of("经度.*|longitude.*|lon", "纬度.*|latitude.*|lat"):
        suggestions.append("sample_map")
    if all_of(".*(?:u238|238u).*", ".*(?:207pb|pb207).*"):
        suggestions.append("tw_concordia")
    if all_of(".*(?:lu176|176lu).*", ".*(?:176hf|hf176).*"):
        suggestions.append("luhf_isochron")
    if all_of("速度.*|velocity.*", "透射.*|transmission.*"):
        suggestions.append("mossbauer")
    if all_of("pgpa|压力.*|pressuregpa", "va3|vå3|体积.*|volume.*"):
        suggestions.append("eos_fit")
    if all_of("a[åa]", "b[åa]", "c[åa]", "tk|温度.*|pgpa|压力.*"):
        suggestions.append("strain_tensor")
    bands = multiple(r"\d+(?:\.\d+)?(?:nm)?")
    if all_of(*(axis + "(?:nm|mm|µm|um)?" for axis in "xyz")) and (
            bands or all_of("波长.*|wavelength.*", "强度.*|intensity.*")):
        suggestions.append("spectral_volume")
    if all_of("波长nm|wavelengthnm|nm", ".*发光.*|.*发射.*|.*emission.*|pl|plintensity.*"):
        suggestions.append("emission_cie")
    if has("组别|分组|group") and bands:
        suggestions.append("libs_pca")
    return suggestions


def advise_headers(headers):
    """Header-only public contract. Never infer an axis from its numeric span."""
    if (not isinstance(headers, (list, tuple)) or not 1 <= len(headers) <= 4096 or
            any(not isinstance(x, str) or len(x) > 256 for x in headers)):
        raise ValueError("请提供 1–4096 个列名，每个不超过 256 个字符。")
    names = [_key(x) for x in headers]
    if len(names) < 2 or not all(names) or len(set(names)) != len(names):
        return _advice(None, "unknown")
    # Never allow a bare list of wavelengths or the first pair of measurements
    # to turn into column labels just because a technique is available.
    if all(_number(x) for x in names):
        return _advice(None, "no_header")
    charts = _table_charts(names)
    if charts:
        return _advice("table", "scientific_table", charts=charts, header=True)
    axis_names = names[:1] if names[0] not in {"序号", "id", "index", "no.", "no", "编号"} else names[1:2]
    x = axis_names[0]
    y = names[2:] if x != names[0] else names[1:]
    inv_cm = bool(re.fullmatch(r"(?:raman(?:shift)?|拉曼(?:位移)?|wavenumbers?|波数|"
                               r"(?:(?:红外|ft-?ir|ft/ir|infrared|ir)(?:波数|wavenumbers?)?))?"
                               r"/?(?:cm-1|1/cm)", x))
    nano = bool(re.fullmatch("nm|(?:波长|wavelength|λ|lambda|wl|x)(?:nm|纳米|nanomet(?:er|re)s?)", x))
    shift = "raman" in x or "拉曼" in x
    infrared = any(label in x for label in ("红外", "ft-ir", "ftir", "infrared", "ft/ir")) or x.startswith("ir")
    degree = bool(re.fullmatch(r"(?:2θ|2-?theta|twotheta)(?:deg(?:ree)?s?\.?|°|度)?", x))
    optical = any(re.fullmatch(r"(?:吸光度|透过率|透射率|反射率|abs|absorbance|transmittance|reflectance|%t|%r)(?:%|au|a\.u\.?)?", k) for k in y)
    if (shift and infrared or (shift or infrared or inv_cm) and ("nm" in x or "µm" in x or "°" in x)
            or not inv_cm and ("cm-1" in x or "1/cm" in x)):
        return _advice(None, "conflict")
    if degree:
        return _advice("xrd", "angle", header=True)
    if inv_cm and shift:
        return _advice("raman", "raman", header=True)
    if inv_cm and infrared:
        return _advice("ir", "infrared", header=True)
    if inv_cm:
        return _advice(None, "inverse_cm", options=("raman", "ir", "table"), header=True)
    if nano:
        if optical:
            return _advice("uvvis", "optical", header=True)
        return _advice(None, "wavelength", options=("uvvis", "table"),
                       charts=("emission_cie",), header=True)
    if x in {"wavelengthµm", "wavelengthum", "波长µm"} and any(k in {"n","k"} for k in y):
        return _advice("table","optics",options=("table",),header=True)
    if (x.startswith(("波长", "wavelength", "2θ", "2theta", "raman", "拉曼", "波数", "wavenumber"))
            or "µm" in x or "ev" == x):
        return _advice(None, "unit")
    if ({"地物", "序号", "经度", "纬度"} <= set(names) or
            {"feature", "sequence", "longitude", "latitude"} <= set(names)):
        return _advice("table", "base", header=True)
    if len(names) > 1 and names[0] in {"编号", "样品编号", "样品号", "样品", "id", "sampleid", "sample"}:
        return _advice("table", "table", header=True)
    return _advice(None, "unknown")


def _number(value):
    try:
        return math.isfinite(float(value))
    except (ValueError, TypeError, OverflowError):
        return False


def _instrument(info):
    from .analysis import validate_instrument
    matches = []
    for kind in (*SPECTRA, "xrd"):
        try:
            validate_instrument(info, kind)
        except ValueError:
            continue
        matches.append(kind)
    return matches


def _formats(kinds):
    if not kinds:
        raise ValueError("没有匹配的测量技术，请核对仪器类型、数据块与横轴单位。")
    return _advice(kinds[0] if len(kinds) == 1 else None,
                   "instrument" if len(kinds) == 1 else "blocks", options=kinds)


def _text(headers, rows, info):
    if info.get("format"):
        if not info.get("axis"):
            return _advice(None, "unit")
        return _formats(_instrument(info))
    if len(headers) > 4096 or any(len(s) > 256 for s in headers):
        return _advice(None, "unknown")
    advice = advise_headers(headers)
    if not rows or any(len(row) != len(headers) for row in rows):
        return _advice(None, "irregular")
    kind = advice["kind"]
    if kind and kind != "table":
        # Only promote a named axis if its sampled coordinates are finite and
        # monotonic. The complete curve is checked by the import preview.
        column = int(_key(headers[0]) in {"序号", "id", "index", "no.", "no", "编号"})
        if len(rows) < 3 or not all(_number(row[column]) for row in rows):
            return _advice(None, "irregular")
        xs = [float(row[column]) for row in rows]
        if not (all(a < b for a, b in zip(xs, xs[1:])) or all(a > b for a, b in zip(xs, xs[1:]))):
            return _advice(None, "irregular")
        if (kind == "xrd" and not 0 <= min(xs) < max(xs) <= 180 or
                kind == "uvvis" and min(xs) <= 0 or
                not any(all(_number(row[i]) for row in rows)
                        for i in range(column+1, len(headers)))):
            return _advice(None, "irregular")
    return advice


def _workbook(content):
    from .excel_tables import _open
    with _open(content) as (_, sheets, items):
        if len(items) != 1:
            return _advice("table", "sheets", options=("table",))
        sheet = sheets[0]
        if sheet.max_column and sheet.max_column > 128:
            return _advice("table", "sheets", options=("table",))
        rows = [[str(c) if c is not None else "" for c in row]
                for row in sheet.iter_rows(min_row=1, max_row=9, max_col=sheet.max_column or 128,
                                           values_only=True)]
        while rows and not any(rows[-1]):
            rows.pop()
        if not rows:
            return _advice(None, "unknown")
        return _text(rows[0], rows[1:], {})


def _classify(suffix, content):
    from core import jasco
    from . import analysis, gsas_pdcif
    if suffix == ".xlsx":
        return _workbook(content)
    if suffix in PHOTOS:
        from .gemology import validate_photo
        validate_photo(content, "PNG" if suffix == ".png" else "JPEG")
        return _advice("photo", "image", options=("photo",))
    if suffix in analysis.STRUCTURE:
        # A refinement exchange can contain a valid structure too. Do not
        # silently treat the first data block as the complete experiment.
        is_report = False
        if suffix == ".cif":
            try:
                is_report = bool(gsas_pdcif.preview(content)["blocks"])
            except ValueError:
                pass
        try:
            analysis.read_structure(dict(content=content, suffix=suffix, kind="structure"))
        except (ValueError, LookupError, analysis.structurelib.StructureError) as exc:
            if is_report:
                return _advice("gsas_cif", "refinement", options=("gsas_cif",))
            raise ValueError("未识别出有效的晶体结构，请核对晶胞参数和原子位点。") from exc
        if is_report:
            return _advice(None, "dual_cif", options=("structure", "gsas_cif"))
        return _advice("structure", "crystal", options=("structure",))
    if suffix in analysis.gsas_std.SUFFIXES:
        analysis.gsas_std.decode(dict(kind="xrd", content=content))
        return _advice("xrd", "gsas", options=("xrd",))
    if suffix in analysis.jcamp.SUFFIXES:
        candidates = set()
        for i, node in enumerate(analysis.jcamp._nodes(content)):
            block = analysis.jcamp._summary(node, i)
            if block["format"] != "PEAK TABLE" and block["axis"].strip():
                candidates.update(_instrument(block))
        # A declared X axis does not prove a compressed array can be decoded.
        # Reuse the same point budget and validity checks as block selection.
        verified = []
        for kind in (*SPECTRA, "xrd"):
            if kind in candidates:
                blocks = analysis.jcamp.preview(content, kind)["blocks"]
                if any(b["available"] and b["axis"].strip() for b in blocks):
                    verified.append(kind)
        return _formats(verified)
    if analysis.opus.is_opus(suffix):
        # Use the production block reader without opening a second session.
        return _formats([kind for kind in SPECTRA
                         if any(b["available"] for b, _ in analysis.opus._blocks(content, kind))])
    if suffix in jasco.SUFFIXES or suffix == ".spc":
        if suffix == ".spc":
            analysis.spc.Reader(content)  # validate every trace, including declared sizes
        matches = []
        for kind in SPECTRA:
            try:
                if suffix == ".spc":
                    analysis.spc.check_kind(content, kind)
                else:
                    analysis.jws_metadata.inspect(content, kind, analysis.MAX_CHANNELS,
                                                  analysis.MAX_POINTS, suffix)
            except ValueError:
                continue
            matches.append(kind)
        return _formats(matches)
    raise ValueError("请使用支持的光谱、表格、晶体或照片格式。")


def allowed(suffix):
    from . import analysis
    return (suffix in analysis.SPECTRUM | analysis.STRUCTURE | analysis.TEXT | analysis.gsas_std.SUFFIXES
            or suffix in PHOTOS or analysis.opus.is_opus(suffix))


def inspect_file(path, content):
    """Inspect an approved local file. Read-only MCP suggestions do not access files."""
    from core import curve_import
    from .intake import text_snapshot
    suffix = path.suffix.lower()
    if suffix in curve_import.TEXT:
        origin = {}
        details = text_snapshot(content)
        rows = list(islice(curve_import.records(content, details=origin), 9))
        if not rows:
            raise ValueError("未找到可读取的记录。")
        advice = _text(rows[0][1], [row for _, row in rows[1:]], origin)
        details["rows"] = [[n, [x[:100] for x in row[:16]]] for n, row in rows[:6]]
    else:
        details = {}
        advice = _classify(suffix, content)
    return dict(details, advice=advice, sha256=sha256(content).hexdigest(),
                name=path.name, size=len(content))
