"""Import selected 5.2.x package members into the local reference library.

The exact-file preview/save flow stays separate. This adapter creates a
derived numeric file only when all data rows belong to one unscaled trace.
"""
from __future__ import annotations

from collections import Counter
import csv
from hashlib import sha256
import io
from pathlib import Path
import re
from zipfile import BadZipFile, ZipFile

from . import rruff_formats as formats, rruff_site as site
from .rruff_library import normal
from server.export_destination import export_target


def _component(value):
    # A mineral label or header might contain path or shell punctuation.
    return re.sub(r"[^\w.-]+", "_", str(value)).strip("._")[:48]


def _numeric(raw, data, xlabel):
    from .app import _csv_literal
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\n")
    details = data["details"]
    x = details["x"] if "未标单位" not in details["x"] else xlabel
    y = details["y"] if "未标单位" not in details["y"] else "Intensity"
    writer.writerow([_csv_literal(x), _csv_literal(y)])
    count = 0
    for line in io.StringIO(formats.decode(raw), newline=None):
        pair = formats._PAIR.fullmatch(line)
        if pair:
            writer.writerow([part.replace("D","e").replace("d","e") for part in pair.groups()])
            count += 1
    if count != details["count"]:
        raise ValueError("导入点数和文件不一致，未生成参考谱。")
    return out.getvalue().encode("utf-8-sig")


def _publish(folder, filename, payload):
    candidate = folder / filename
    if candidate.exists() and normal(candidate).st_size == len(payload):
        if candidate.read_bytes() == payload:
            return str(candidate)
    with export_target(folder, filename) as (temporary, final):
        with temporary.open("xb") as target:
            target.write(payload)
    return str(final)


def import_members(path, entries, only_processed, xlabel, tag):
    import jws2csv as engine
    from .first_run import _plain
    path = Path(path)
    if not _plain(path.parent,folder=True) or not _plain(path) or normal(path).st_size > formats.MAX_ZIP:
        raise ValueError("请核对本机数据包。")
    folder = Path(engine.db_dir())
    if tag not in ("", "Raman", "拉曼"):
        folder /= _component(tag) or "other"
    saved = []
    chosen = list(dict.fromkeys(entries))
    with ZipFile(path) as archive:
        counts = Counter(member.filename for member in archive.infolist())
        for entry in chosen:
            leaf = entry.replace("\\","/").rsplit("/",1)[-1]
            if counts[entry] != 1 or not site.leaf("",leaf) or leaf.lower().endswith(".zip"):
                raise ValueError("本机包内有同名、无效或不支持的条目。请从数据库与学习中单独预览。")
            item = archive.getinfo(entry)
            if (item.flag_bits & 1 or item.is_dir() or not 0 < item.file_size <= formats.MAX_FILE
                    or item.file_size > max(8*formats.MIB, item.compress_size*1500)):
                raise ValueError("本机包的附件大小异常或已加密。")
            try:
                raw = archive.read(item)
            except (BadZipFile, RuntimeError, EOFError, NotImplementedError) as exc:
                raise ValueError("数据包成员校验失败，请重新获取原件。") from exc
            data = formats.describe(raw, leaf, "samples", archive=path.name)
            if only_processed and data.get("processing") != "processed":
                continue
            # Keep replicate identity even if two independently named entries
            # contain identical bytes. Do not round or reorder source values.
            identity = sha256(entry.encode()+b"\0"+raw).hexdigest()[:16]
            label = "_".join(filter(None, (_component(data.get(k,"")) for k in
                ("mineral","record","wavelength","direction","processing"))))[:136]
            if data["details"]["kind"] == "spectrum" and data["details"]["count"] >= 4:
                saved.append(_publish(folder, f"{label or 'RRUFF'}_{identity}.csv",
                                      _numeric(raw, data, xlabel)))
            else:
                # A peak table, compressed JCAMP, photo or workbook is not a
                # Raman signal. Keep it out of the flat spectrum index.
                saved.append(_publish(folder/"originals", f"{identity}_{leaf[:170]}" if len(leaf)<=170
                                      else f"{identity}_{leaf[:148]}{Path(leaf).suffix}", raw))
    return saved
