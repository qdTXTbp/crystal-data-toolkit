"""Conservative Quick files hints and a strict three-component CSV reader."""
import csv
import math
from pathlib import Path

from core.curve_import import records

SUFFIXES = (".csv", ".txt", ".dat", ".tsv")
GROUPS = frozenset({"分组", "组别", "组名", "类别", "组", "group", "category", "class"})


def chart_hint(source):
    """Match explicit end members, never infer them from a numeric sum or the file name."""
    if not source or not str(source).lower().endswith(SUFFIXES):
        return {}
    try:
        with Path(source).open("rb") as stream:
            first = stream.read(8192)
        if len(first) == 8192:
            first = first[:max(0, first.rfind(b"\n"))]
        _, row = next(records(first, detect_instrument=False))
    except (OSError, StopIteration, ValueError, csv.Error):
        return {}
    if len(row) not in (3, 4) or (len(row) == 4 and row[3].strip().casefold() not in GROUPS):
        return {}
    names = {s.strip() for s in row[:3]}
    members = {"Ca", "Mg", "Fe", "Mn", "Ni", "Co", "Ti", "Zr", "Zn", "Cr", "Al", "Si", "Na", "K", "Li",
               "FeO", "MnO", "MgO", "CaO", "SiO2", "TiO2", "Al2O3", "Fe2O3", "Na2O", "K2O",
               "Na+K", "K+Na", "空位", "□", "Or", "Ab", "An", "Wo", "En", "Fs", "Py", "Alm", "Grs",
               "Fe+Mg", "Fe²⁺", "Fe³⁺", "Fe2+", "Fe3+", "Mg+Fe"}
    if len(names) == 3 and (names <= members or names == {"组分1", "组分2", "组分3"}
                            or names == {"A", "B", "C"} and len(row) == 4):
        return {"chart_hint": "ternary"}
    return {}


def read_components(path, labels=""):
    if labels:
        labs = tuple(x.strip() for x in labels.split(","))
        if len(labs) != 3 or not all(labs) or len(set(labs)) != 3:
            raise ValueError("请提供三个独立的组分标签。")
    else:
        labs = ("A", "B", "C")

    if not str(path).lower().endswith(SUFFIXES):
        raise ValueError("三元图需要一张三列成分表（CSV、TSV、TXT 或 DAT），请重新选择。")
    path = Path(path)
    if not path.is_file():
        raise ValueError("三元图需要一张三列成分表（CSV/TXT），这个文件不存在：%s"
                         % path.name)

    pts, groups, header = [], None, False
    for line, row in records(path.read_bytes(), detect_instrument=False):
        if len(row) > 4:
            raise ValueError(f"第 {line} 行多于 4 列。请仅保留三列组分和可选的分组列。")
        try:
            nums = [float(v) for v in row[:3]]
        except ValueError:
            if not header and not pts and len(row) >= 3:
                # Only one, fully textual header may be skipped. Mixed values
                # often indicate a missing component in the first sample.
                fields = tuple(v.strip() for v in row[:3])
                def name_only(v):
                    try:
                        float(v)
                    except ValueError:
                        return bool(v)
                    return False
                if all(map(name_only, fields)):
                    header = True
                    if not labels:
                        labs = fields
                    if len({v.casefold() for v in fields}) != 3:
                        raise ValueError("三列组分名称不能重复。")
                    if len(row) == 4:
                        if row[3].strip().casefold() not in GROUPS:
                            raise ValueError("第 4 列仅支持分组。请将表头命名为“分组”，或移除该列。")
                        groups = []
                    continue
            raise ValueError(f"第 {line} 行成分不是有效数值。") from None
        total = sum(nums)
        if len(nums) != 3 or any(v < 0 for v in nums) or not math.isfinite(total) or total <= 0:
            raise ValueError(f"第 {line} 行需要三个非负成分，且总和大于零。")
        if groups is not None:
            if len(row) < 4 or not row[3].strip():
                raise ValueError(f"第 {line} 行缺少分组名称。")
            groups.append(row[3].strip())
        elif len(row) > 3:
            raise ValueError(f"第 {line} 行有第 4 列。需要分组时请添加表头，如 Na+K,Ca,空位,分组。")
        pts.append(tuple(v / total for v in nums))

    if len(pts) < 3:
        raise ValueError("有效成分行不足 3 行（每行需要前三个数是数字）")

    return pts, labs, groups
