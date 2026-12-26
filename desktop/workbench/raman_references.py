"""Read selected local RRUFF Raman spectra without modifying the reference library.

Use the text files themselves for matching. An old .peaks.csv lacks grid bounds,
axis labels, citations and precision and may outlive a replacement archive.
"""
from hashlib import sha256
import math
from pathlib import Path
import re
from zipfile import BadZipFile, ZipFile

from .analysis import legacy


_MAX_BYTES = 8 * 1024 * 1024
_MAX_TOTAL = 64 * 1024 * 1024
_MAX_REFERENCES = 100
_MAX_HEADER = 8192


def _field(meta, *fields):
    return next((meta[k].strip()[:500] for k in fields if meta.get(k, "").strip()), "")


def _phase(label):
    states = []
    for state, pattern in (("processed", r"processed|corrected|smoothed|normalized"),
                           ("raw", r"raw|unprocessed|original")):
        if re.search(r"(?<![a-z])(?:" + pattern + r")(?![a-z])", label, re.I):
            states.append(state)
    return states[0] if len(states) == 1 else "unknown"


_FOREIGN = re.compile(
    r"infra[\s_-]*red|x[\s_-]*ray|diffraction|fluorescence|ultraviolet|"
    r"(?<![a-z])(?:ft[\s_-]*ir|nir|mir|ftir|ir|xrd|xrf|uv(?:[\s_-]*vis)?)(?![a-z])", re.I)
_TYPE_KEYS = {"FILETYPE", "DATATYPE", "SPECTRUMTYPE", "TECHNIQUE", "SPECTROSCOPY", "METHOD"}
_UNIT_KEYS = {"XUNITS", "XUNIT", "XLABEL", "XAXIS"}


def _check_headers(text, filename_type):
    """Check every declaration, including conflicting aliases and duplicates.

    A Raman package is a fallback only where metadata is absent. Reading a
    generic wavenumber axis does not distinguish IR from a Raman shift.
    """
    declared = []
    units = []
    phases = []
    counts = []
    ids = set()
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") and not line.startswith("##"):
            continue
        if not line.startswith("##"):
            break
        key, _, value = line[2:].partition("=")
        norm = re.sub(r"[\s_\-]", "", key.strip().upper())
        value = value.strip()
        if not value:
            continue
        if norm in _TYPE_KEYS:
            declared.append(value)
        if norm in ("PROCESSING", "DATAPROCESSING", "PROCESSED"):
            phases.append(value)
        if "WAVELENGTH" in norm and _FOREIGN.search(key):
            raise ValueError("参考文件含非拉曼波长标记")
        if norm in _UNIT_KEYS:
            units.append(value)
        if norm in {"XFACTOR", "YFACTOR"} and value not in ("1", "1.0"):
            raise ValueError("不支持带缩放的参考谱")
        if norm == "NPOINTS":
            if not re.fullmatch(r"[0-9]{1,8}", value):
                raise ValueError("采样点数声明无效")
            counts.append(int(value))
        if norm == "RRUFFID":
            ids.add(value)
    if len(ids)>1:
        raise ValueError("参考样品编号不唯一")
    if any(_FOREIGN.search(s) for s in [*declared, filename_type]):
        raise ValueError("参考不是拉曼位移谱")
    for unit in units:
        x = re.sub(r"[\s()^{}]", "", unit.lower().replace("−", "-").replace("⁻¹", "-1"))
        if not re.fullmatch(r"(?:raman(?:shift)?|wavenumber|shift)?(?:cm-1|1/cm)", x):
            raise ValueError("横轴单位与拉曼位移 cm⁻¹ 不符或不明确")
    info = " · ".join(dict.fromkeys(declared)) or filename_type
    return info[:500], bool(units), _phase(" ".join([*phases, info])), counts


def _decode(raw, name, key):
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("文本不是可核对的 UTF-8 格式") from exc
    meta = legacy._parse_rruff_headers(text)
    pref, ident, *rest = legacy._parse_rruff_name(name)
    title = _field(meta, "NAMES") or pref
    sample = _field(meta, "RRUFFID") or ident
    if not sample:
        raise ValueError("缺少参考样品编号")
    info, x_axis, phase, counts = _check_headers(text, " ".join(rest))
    # Plain RRUFF XY only. Do not skip malformed rows, silently apply a
    # JCAMP scale, take the first two columns or combine spectra.
    xs, ys = [], []
    ended = False
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") and not line.startswith("##"):
            continue
        if ended:
            raise ValueError("结束标记后仍有数据或其他块")
        if line.startswith("##"):
            if re.fullmatch(r"##END\s*=?", line, re.I):
                if not xs:
                    raise ValueError("结束标记前没有有效数据")
                ended = True
            elif xs:
                raise ValueError("含多块或不支持的中间标记")
            continue
        values = re.split(r"\s*[,;]\s*|\s+", line)
        if len(values) != 2:
            raise ValueError("只支持双列 XY 数据")
        try:
            x, y = map(float, values)
        except ValueError as exc:
            raise ValueError("坐标或强度格式异常") from exc
        if not math.isfinite(x) or not math.isfinite(y):
            raise ValueError("存在非有限坐标或强度")
        if len(xs) == 150000:
            raise ValueError("参考谱超过 150000 个采样点")
        xs.append(x)
        ys.append(y)
    if not 11 <= len(xs) <= 150000:
        raise ValueError("参考谱须含 11–150000 个采样点")
    if any(count != len(xs) for count in counts):
        raise ValueError("采样点数与声明不一致")
    descending = xs[0] > xs[-1]
    if descending:
        xs.reverse()
        ys.reverse()
    if any(a >= b for a, b in zip(xs, xs[1:])):
        raise ValueError("参考谱存在重复或折返坐标")
    if not math.isfinite(xs[-1] - xs[0]) or not math.isfinite(max(ys) - min(ys)):
        raise ValueError("参考谱跨度超出数值范围")
    peaks = legacy.find_peaks(xs, ys, 20., window=9, thresh_pct=7.)
    peaks.sort(key=lambda pk: -pk["prominence"])
    citation = _field(meta, "CITATION", "REFERENCE", "REFERENCES", "DOI", "SOURCE")
    link = _field(meta, "URL")
    orient = _field(meta, "ORIENTATION", "DIRECTION", "CRYSTAL ORIENTATION", "RAMAN ORIENTATION")
    descriptor = _field(meta, "PROCESSING", "DATA PROCESSING", "PROCESSED")
    return dict(package=key, name=title, id=sample, type=info,
                wavelength=legacy._rruff_wavelength(meta)[:120], entry=name,
                phase=phase, treatment=descriptor,
                orientation=orient, polarization=_field(meta, "POLARIZATION", "RAMAN POLARIZATION"),
                collection=(legacy.rruff_package(key) or {}).get("label"),
                sha256=sha256(raw).hexdigest(), technique="Raman", unit="cm⁻¹",
                unit_basis="header" if x_axis else "package",
                y_unit=_field(meta, "YUNITS", "Y UNITS", "YLABEL"),
                citation=citation or f"RRUFF · {sample} · {key} / {name}", url=link,
                grid="descending" if descending else "ascending", points=len(xs),
                range=[xs[0], xs[-1]], peaks=sorted(p["x"] for p in peaks[:legacy._PEAK_INDEX_MAX]))


def _select(z, key, query):
    """Use the existing local name index only as a hint and verify every hit."""
    archive = Path(legacy.rruff_zip_path(key))
    index = Path(legacy.rruff_index_path(key))
    indexed = index.is_file() and index.stat().st_mtime_ns >= archive.stat().st_mtime_ns
    hinted = set()
    if indexed:
        with index.open(encoding="utf-8-sig") as rows:
            for line in rows:
                fields = line.rstrip("\r\n").split(",", 4)
                if len(fields) == 5 and any(query in s.casefold() for s in fields[:2]):
                    hinted.add(fields[4])
    files = [f for f in z.infolist() if f.filename.lower().endswith((".txt", ".jdx", ".dx", ".csv", ".xy", ".dat"))]
    if len(files) != len({f.filename for f in files}):
        raise ValueError("参考库出现同名重复条目，请核对本机 ZIP 文件。")
    for f in files:
        if query in f.filename.casefold() or f.filename in hinted:
            yield f
            continue
        # Small archives without a current index can be used as-is. Avoid
        # parsing a whole large pack on an interactive request.
        if not indexed and len(files) <= 500:
            with z.open(f) as fh:
                meta = legacy._parse_rruff_headers(fh.read(_MAX_HEADER).decode("utf-8-sig", "replace"))
            if any(query in meta.get(k, "").casefold() for k in ("NAMES", "RRUFFID")):
                yield f
    if not indexed and len(files) > 500:
        yield None


def references(query, warnings):
    keys = [k for k in legacy.rruff_available_keys()
            if (legacy.rruff_package(k) or {}).get("kind") == "拉曼"]
    if not keys:
        raise ValueError("缺少本地 RRUFF 拉曼数据包，请先在数据包管理中导入。")
    count = total = failed = 0
    for key in keys:
        try:
            with ZipFile(legacy.rruff_zip_path(key)) as z:
                for f in _select(z, key, query):
                    if f is None:
                        warnings.append(f"{key} 未建索引或索引过期，仅按文件名查找。请离线补建索引。")
                        continue
                    count += 1
                    total += f.file_size
                    if count > _MAX_REFERENCES or total > _MAX_TOTAL:
                        warnings.append("候选文件超过本次检索限制，结果不完整。请用完整 RRUFF 编号缩小范围。")
                        return
                    try:
                        if f.file_size > _MAX_BYTES:
                            raise ValueError("单条参考超过 8 MB")
                        row = _decode(z.read(f), f.filename, key)
                        if any(query in row[k].casefold() for k in ("name", "id")):
                            yield row
                    except (ValueError, RuntimeError, BadZipFile, OverflowError) as exc:
                        failed += 1
                        if failed <= 5:
                            warnings.append(f"跳过 {key}/{f.filename[:180]} · {exc}")
        except (OSError, BadZipFile, UnicodeError, RuntimeError) as exc:
            raise ValueError(f"无法核对本机 RRUFF 数据包 {key}，请检查压缩包与索引。") from exc
    if failed > 5:
        warnings.append(f"另有 {failed - 5} 份参考文件未通过完整性或格式检查。")
