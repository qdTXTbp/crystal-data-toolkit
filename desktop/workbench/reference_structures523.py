"""Read-only COD and OPTIMADE v1 reference adapters. The caller owns transport.

Endpoints: https://wiki.crystallography.net/RESTful_API/
https://www.optimade.org/providers-dashboard/ and https://www.optimade.org/specification/latest/
Only the provider's own record URL is constructed here. Never follow an upstream
link or turn a query into a filter expression. Original bytes are not rewritten.
"""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
from itertools import product
import json
import math
import re
from urllib.parse import quote, urlencode, urlsplit

import elements
import structure_db
import structurelib

_COD = "https://www.crystallography.net/cod"
_BASES = {
    "optimade": _COD + "/optimade",
    "materials_project": "https://optimade.materialsproject.org",
    "oqmd": "https://oqmd.org/optimade",
    "nomad": "https://nomad-lab.eu/optimade/app/calculations",
    "aflow": "https://aflow.org/API/optimade",
}
HOSTS = {key: (urlsplit(base).hostname,) for key, base in {"cod": _COD, **_BASES}.items()}
_MAX_BYTES = 4 * 1024 * 1024
_MAX_SITES = 3000
_META = ("chemical_formula_reduced,chemical_formula_descriptive,elements,nsites,"
         "nperiodic_dimensions,structure_features")
_SUBSCRIPTS = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")
_TOKEN = re.compile(r"([A-Z][a-z]?|[()])([1-9][0-9]{0,5})?")


def _check(ok, message="结构库返回的数据不完整或格式无效。"):
    if not ok:
        raise ValueError(message)


def _identifier(source, value):
    _check(isinstance(source, str) and source in HOSTS, "当前来源不支持直接读取结构。")
    if source in {"cod", "optimade"}:
        pattern = r"[0-9]{7}"
    elif source == "aflow":
        pattern = r"(?:aflow:)?[a-zA-Z0-9_-]{1,96}"
    else:
        pattern = r"[a-zA-Z0-9_-]{1,100}"
    _check(isinstance(value, str) and re.fullmatch(pattern, value), "请输入结构库的记录编号。")
    return value


def _label(value, length=160):
    if type(value) not in (str, int, float):
        return ""
    return " ".join("".join(c if c.isprintable() else " " for c in str(value)[:length]).split())


def _read(raw):
    _check(isinstance(raw, bytes) and 0 < len(raw) <= _MAX_BYTES, "记录为空或超过 4 MiB，请缩小范围。")
    return raw.decode("utf-8-sig")


def _json(raw):
    def object_pairs(pairs):
        row = dict(pairs)
        _check(len(row) == len(pairs), "结构记录包含重复字段。")
        return row

    def number(text):
        value = float(text)
        _check(math.isfinite(value))
        return value

    try:
        value = json.loads(_read(raw), object_pairs_hook=object_pairs,
                           parse_float=number, parse_constant=number)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("结构库没有返回有效的 JSON。") from exc
    _check(isinstance(value, (dict, list)))
    _check(not isinstance(value, dict) or not value.get("errors"), "服务端未接受查询，请核对来源与检索条件。")
    return value


def _composition(query):
    """Parse integer stoichiometry, including bounded parenthesized groups."""
    formula = query.replace(" ", "").translate(_SUBSCRIPTS)
    if not structure_db.looks_like_formula(formula):
        return None
    stack = [Counter()]
    pos = 0
    while pos < len(formula):
        token = _TOKEN.match(formula, pos)
        if not token:
            return None
        symbol, n = token.groups()
        pos = token.end()
        if symbol == "(" and not n and len(stack) < 8:
            stack.append(Counter())
        elif symbol == ")" and len(stack) > 1 and stack[-1]:
            for atom, multiplicity in stack.pop().items():
                stack[-1][atom] += multiplicity * int(n or 1)
        elif symbol in elements.BY_SYMBOL:
            stack[-1][symbol] += int(n or 1)
        else:
            return None
    if len(stack) == 1 and stack[0] and sum(stack[0].values()) <= 1000000:
        return stack[0]
    return None


def _formula(counts, cod=False):
    # COD requires Hill order separated by spaces. OPTIMADE requires the
    # alphabetically sorted *reduced* formula, e.g. Si2O4 -> O2Si.
    order = sorted(counts)
    if cod and "C" in counts:
        order = [s for s in ("C", "H") if s in counts] + [s for s in order if s not in ("C", "H")]
    factor = 1 if cod else math.gcd(*counts.values())
    return (" " if cod else "").join(
        s + (str(n) if (n := counts[s] // factor) != 1 else "") for s in order)


def _record(source, ident):
    if source == "cod":
        return _COD + "/" + ident + ".html"
    return _BASES[source] + "/v1/structures/" + quote(ident, safe="")


def _row(source, ident, title, fields, suffix):
    fields = {k: cleaned for k, v in fields.items() if (cleaned := _label(v))}
    return dict(id=ident, title=_label(title, 240) or ident, url=_record(source, ident),
                summary=" · ".join(list(fields.values())[:3]), fields=fields, format=suffix)


def _cod_rows(payload, wanted):
    if isinstance(payload, dict):
        payload = next((payload[k] for k in ("data", "results", "records") if k in payload), None)
    _check(isinstance(payload, list))
    accepted = False
    for item in payload:
        if not isinstance(item, dict):
            continue
        file = item.get("file") or item.get("id") or item.get("codid")
        # The classic parser strips non-digits. Do not let that turn a path or
        # a malformed upstream identifier into a different, plausible COD ID.
        match = re.fullmatch(r"([0-9]{7})(?:\.cif)?", str(file))
        if not match or wanted and match[1] != wanted:
            continue
        ident = match[1]
        clean = {k: v for k, v in item.items() if type(v) in (str, int, float)}
        entry = structure_db.parse_cod_json(json.dumps([{**clean, "file": ident}]), limit=1)[0]
        fields = {"化学式": entry["formula"], "空间群": entry["extra"]["spacegroup"],
                  "矿物名": item.get("mineral"), "刊名": item.get("journal"),
                  "年份": item.get("year"), "DOI": item.get("doi")}
        # A COD name or formula can be a synonym or a cell composition.
        # Filter the identifier, not the record's free-text description.
        accepted = True
        yield _row("cod", ident, entry["name"], fields, "cif")
    _check(not payload or accepted, "COD 返回的记录编号无法核对，请检查来源。")


def _entry(source, obj, wanted):
    _check(isinstance(obj, dict) and obj.get("type") == "structures")
    ident = _identifier(source, obj.get("id"))
    _check(not wanted or ident == wanted, "返回的结构记录编号与请求不符。")
    attrs = obj.get("attributes")
    _check(isinstance(attrs, dict) and attrs)
    return ident, attrs


def _matches_formula(attrs, requested):
    """Use the full formula, never a truncated display label or just the element set."""
    matched = False
    for key in ("chemical_formula_reduced", "chemical_formula_hill", "chemical_formula_descriptive"):
        value = attrs.get(key)
        if value in (None, ""):
            continue
        if not isinstance(value, str) or not 0 < len(value) <= 512 or not value.isprintable():
            return False
        counts = _composition(value)
        # Descriptive notation can contain qualifiers outside the formula grammar.
        if not counts and key == "chemical_formula_descriptive":
            continue
        if not counts or _formula(counts) != requested:
            return False
        matched = True
    return matched


def _opt_rows(source, payload, wanted, requested):
    _check(isinstance(payload, dict) and "data" in payload)
    items = payload["data"]
    if wanted:
        items = [items] if items is not None else []
    _check(isinstance(items, list))
    accepted = False
    for obj in items:
        try:
            ident, attrs = _entry(source, obj, wanted)
        except ValueError:
            if wanted:
                raise
            continue
        if requested and not _matches_formula(attrs, requested):
            continue
        formula = requested or _label(attrs.get("chemical_formula_reduced"))
        title = _label(attrs.get("chemical_formula_descriptive")) or formula
        sites = attrs.get("nsites")
        dimensionality = attrs.get("nperiodic_dimensions")
        fmt = "json"
        if (dimensionality is not None and dimensionality != 3 or
                sites is not None and (type(sites) is not int or not 1 <= sites <= _MAX_SITES)):
            fmt = ""
        features = attrs.get("structure_features")
        fields = {"最简化学式": formula, "位点数": sites, "周期维数": dimensionality,
                  "结构特征": ", ".join(_label(s, 36) for s in features[:8]) if isinstance(features, list) else ""}
        if not fmt:
            fields["限制"] = "仅预览，支持含 1–3000 个位点的三维周期结构。"
        accepted = True
        yield _row(source, ident, title, fields, fmt)
    _check(not items or accepted, "结构库返回了记录，但编号或化学式无法核对。")


def search(source: str, query: str, limit: int, fetch) -> list[dict]:
    """Search a single source by formula, id:... or COD keyword, without pagination."""
    _check(isinstance(source, str) and source in HOSTS, "当前来源不支持直接检索。")
    _check(type(limit) is int and 1 <= limit <= 100, "单次检索请选 1–100 条。")
    _check(isinstance(query, str) and query.isprintable() and 1 <= len(query) <= 160,
           "请输入不超过 160 个字符的检索条件。")
    query = query.strip()
    _check(query and not re.search(r"[/\\%?#&@]", query), "请用化学式或编号检索。")
    wanted = None
    if query.lower().startswith("id:"):
        wanted = _identifier(source, query[3:].strip())
    elif (query.isdecimal() or source == "materials_project" and query.startswith("mp-")
          or source == "aflow" and query.startswith("aflow:")):
        wanted = _identifier(source, query)
    counts = None if wanted else _composition(query)
    if source == "cod":
        if wanted:
            params = {"id": wanted}
        elif counts:
            params = {"formula": _formula(counts, cod=True)}
        else:
            _check(":" not in query, "请输入矿物名称、化学式或 COD 编号。")
            params = {"text": query}
        url = _COD + "/result?" + urlencode({**params, "format": "json"}, quote_via=quote)
        rows = _cod_rows(_json(fetch(url)), wanted)
    else:
        form = None
        if wanted:
            url = _record(source, wanted)
        else:
            _check(counts, "请用整数化学式（如 SiO₂）或 id:记录编号 检索。")
            form = _formula(counts)
            params = {"filter": f'chemical_formula_reduced="{form}"', "page_limit": limit,
                      "response_fields": _META}
            url = _BASES[source] + "/v1/structures?" + urlencode(params, quote_via=quote)
        rows = _opt_rows(source, _json(fetch(url)), wanted, form)
    found = {}
    for row in rows:
        found.setdefault(row["id"], row)
        if len(found) == limit:
            break
    return list(found.values())


def _number(value):
    _check(type(value) in (float, int) and abs(value) <= 1e8,
           "结构坐标、晶胞或占位率包含无效数值。")
    return float(value)


def _vector(vector):
    _check(isinstance(vector, list) and len(vector) == 3, "需要三维晶格矢量和三维位点坐标。")
    return [_number(x) for x in vector]


def _dot(a, b):
    return math.fsum(x * y for x, y in zip(a, b))


def _cross(a, b):
    return [a[i] * b[j] - a[j] * b[i] for i, j in ((1, 2), (2, 0), (0, 1))]


def _geometry(attrs, warnings):
    axes = attrs.get("dimension_types")
    dimensions = attrs.get("nperiodic_dimensions")
    if axes is not None:
        _check(axes == [1, 1, 1] and all(type(x) is int for x in axes), "仅支持三维周期结构。")
    if dimensions is not None:
        _check(type(dimensions) is int and dimensions == 3, "仅支持三维周期结构。")
    if axes is None and dimensions is None:
        warnings.append("未给出周期维数，请核对原始晶格的周期性。")
    vectors = attrs.get("lattice_vectors")
    _check(isinstance(vectors, list) and len(vectors) == 3, "缺少三维晶格矢量。")
    lattice = [_vector(row) for row in vectors]
    lengths = [math.hypot(*row) for row in lattice]
    pairs = [(1, 2), (2, 0), (0, 1)]
    normals = [_cross(lattice[i], lattice[j]) for i, j in pairs]
    det = _dot(lattice[0], normals[0])
    _check(min(lengths) > 1e-8 and abs(det) > 1e-10 * math.prod(lengths), "晶胞退化，无法可靠换算坐标。")
    angles = [math.degrees(math.atan2(math.hypot(*normal), _dot(lattice[i], lattice[j])))
              for normal, (i, j) in zip(normals, pairs)]
    return lattice, lengths + angles, normals, det


def _weights(values, count):
    _check(isinstance(values, list) and len(values) == count and count > 0, "组分和分数数量不符。")
    numbers = [_number(v) for v in values]
    _check(all(0 <= v <= 1 for v in numbers) and abs(math.fsum(numbers) - 1) <= 1e-6,
           "组分与空位占位率或无序组概率之和应为 1。")
    return numbers


def _species(attrs, warnings):
    data = attrs.get("species")
    _check(isinstance(data, list) and 0 < len(data) <= _MAX_SITES, "缺少位点物种及占位信息。")
    result = {}
    for item in data:
        _check(isinstance(item, dict))
        name = item.get("name")
        _check(isinstance(name, str) and name and name == _label(name, 80) and name not in result,
               "物种标记为空或重复。")
        symbols = item.get("chemical_symbols")
        _check(isinstance(symbols, list) and len(symbols) <= 120 and all(
            isinstance(s, str) and (s in elements.BY_SYMBOL or s in ("X", "vacancy")) for s in symbols),
            "缺少化学符号或存在不支持的元素。")
        weights = _weights(item.get("concentration"), len(symbols))
        components = [{"element": s, "occupancy": v} for s, v in zip(symbols, weights)]
        if len(symbols) > 1:
            warnings.add("存在混合占位或无序，组分分数按原始记录列出。")
        if "vacancy" in symbols:
            warnings.add("含空位，位点占位率为非空位组分分数之和。")
        if "X" in symbols:
            warnings.add("含未指明元素的 X 位点。")
        if item.get("attached") is not None or item.get("nattached") is not None:
            warnings.add("含附属原子，原件未提供其独立坐标。")
        result[name] = components
    return result


def _assemblies(attrs, count, warnings):
    # Retain correlated groups; independent full occupancies would misrepresent
    # a mutually exclusive set of sites at the same coordinates.
    assemblies = attrs.get("assemblies")
    if assemblies is None:
        return {}
    _check(isinstance(assemblies, list) and len(assemblies) <= count)
    memberships = {}
    for index, entry in enumerate(assemblies):
        _check(isinstance(entry, dict))
        groups = entry.get("sites_in_groups")
        _check(isinstance(groups, list))
        probabilities = _weights(entry.get("group_probabilities"), len(groups))
        for group, (indices, probability) in enumerate(zip(groups, probabilities)):
            _check(isinstance(indices, list))
            for i in indices:
                _check(type(i) is int and 0 <= i < count and i not in memberships,
                       "无序组包含越界或重复位点。")
                memberships[i] = {"assembly": index, "group": group, "probability": probability}
    if assemblies:
        warnings.add("存在关联无序。组分分数为组内条件占位，位点占位率另乘所在组的概率。")
    return memberships


def describe(source: str, ident: str, raw: bytes) -> dict:
    """Describe one OPTIMADE structure. Distances are Å; angles are degrees.

    OPTIMADE uses row lattice vectors. Coordinates retain their original image;
    the preview does not wrap, expand symmetry, merge sites or assign bonds.
    """
    _identifier(source, ident)
    _check(source in _BASES, "仅可解析 OPTIMADE 单条结构 JSON。")
    value = _json(raw)
    _check(isinstance(value, dict))
    _, a = _entry(source, value.get("data"), ident)
    features = a.get("structure_features")
    notes = []
    if features is None:
        notes.append("记录未声明结构特征，请检查无序与隐含原子。")
        features = []
    _check(isinstance(features, list) and len(features) <= 32 and
           all(isinstance(s, str) and re.fullmatch("[a-z0-9_]{1,64}", s) for s in features))
    if features:
        notes.append("原记录结构特征：" + "、".join(features))
    if "implicit_atoms" in features:
        notes.append("含未定位原子，所列位点不能代表完整化学计量。")
    span = a.get("site_coordinate_span")
    # OPTIMADE 1.3 §8.2.18: omission or null defaults to the full unit cell.
    if span not in (None, "unit_cell", "molecular_unit_cell"):
        notes.append("位点范围不是完整晶胞，仅列出原始位点，未作对称展开。")
    lattice, cell, normals, det = _geometry(a, notes)
    count = a.get("nsites")
    _check(type(count) is int and 1 <= count <= _MAX_SITES, "仅支持含 1–3000 个位点的结构。")
    labels, cart, frac = (a.get(k) for k in ("species_at_sites", "cartesian_site_positions",
                                             "fractional_site_positions"))
    _check(isinstance(labels, list) and len(labels) == count and (cart is not None or frac is not None),
           "缺少位点物种或坐标。")
    for positions in (cart, frac):
        _check(positions is None or isinstance(positions, list) and len(positions) == count,
               "坐标数目与位点数不符。")
    warnings = set()
    species = _species(a, warnings)
    memberships = _assemblies(a, count, warnings)
    _check("assemblies" not in features or a.get("assemblies"), "缺少已声明的关联无序分组。")
    sites = []
    for i, name in enumerate(labels):
        _check(isinstance(name, str) and name in species, "位点包含未定义的物种。")
        p = _vector(cart[i]) if cart is not None else None
        f = _vector(frac[i]) if frac is not None else [_dot(p, n) / det for n in normals]
        expected = [_dot(f, row) for row in zip(*lattice)]
        if p is None:
            p = expected
        elif frac is not None:
            _check(math.dist(p, expected) <= 1e-5, "分数坐标与笛卡尔坐标不一致。")
        parts = species[name]
        present = [part for part in parts if part["element"] != "vacancy" and part["occupancy"] > 0]
        element = present[0]["element"] if len(present) == 1 else ""
        membership = memberships.get(i, {})
        occ = math.fsum(c["occupancy"] for c in present) * membership.get("probability", 1)
        sites.append(dict(label=name, species=name, element=element, occupancy=occ, cart=p,
                          frac=f, components=parts, **membership))
    _check(any(site["occupancy"] > 0 for site in sites), "所有位点均为空位。")
    return dict(source=source, id=ident, formula=_label(a.get("chemical_formula_descriptive")) or
                _label(a.get("chemical_formula_reduced")), cell=cell, cell_volume=abs(det),
                nsites=count, lattice_vectors=lattice, structure_features=features,
                sites=sites, warnings=notes + sorted(warnings))


def _cod_structure(ident, raw):
    return checked_cif(raw, cod_id=ident)


def _closed_cif_values(text):
    """The legacy tokenizer also emits the final token on premature EOF."""
    multiline = False
    for line in text.split("\n"):
        if line.startswith(";"):
            multiline = not multiline
            continue
        if multiline or not ("'" in line or '"' in line):
            continue
        quote_char = ""
        for word in line.split():
            if not quote_char:
                if word.startswith("#"):
                    break
                if word[0] not in "'\"":
                    continue
                quote_char, word = word[0], word[1:]
            # A doubled quote is an escaped quote in the display parser.
            if (len(word) - len(word.rstrip(quote_char))) % 2:
                quote_char = ""
        _check(not quote_char, "CIF 中的引号未闭合，请核对原始记录。")
    _check(not multiline, "CIF 多行文本未结束，请核对原始记录。")


def _cif_extent(block):
    """Bound every possible origin setting before parse_cif scores orbits."""
    xyz = {"_space_group_symop_operation_xyz", "_symmetry_equiv_pos_as_xyz"}
    it_tags = {"_symmetry_int_tables_number", "_space_group_it_number"}
    fields, groups = {}, set()
    for tag, value in block["items"]:
        if tag in it_tags and value not in ("", ".", "?"):
            number = structurelib._num(value)
            _check(number is not None and math.isfinite(number) and number.is_integer()
                   and 1 <= number <= 230, "CIF 空间群编号无效。")
            groups.add(int(number))
        if tag.startswith(("_cell_length_", "_cell_angle_", "_space_group_", "_symmetry_", "_atom_site_")):
            _check(tag not in fields or fields[tag] == value, "CIF 中同一结构字段给出了不同的值。")
        fields.setdefault(tag, value)
    _check(len(groups) <= 1, "CIF 中的空间群编号相互矛盾。")
    ops = sum(bool(fields.get(tag)) for tag in xyz)
    count = 0
    for tags, rows in block["loops"]:
        _check(len(set(tags)) == len(tags), "CIF 数据表含重复列名。")
        if "_atom_site_fract_x" in tags:
            count += len(rows)
        # parse_cif collects both aliases and skips empty expressions.
        for tag in xyz.intersection(tags):
            pos = tags.index(tag)
            ops += sum(bool(row[pos]) for row in rows)
    if not ops and groups:
        number, = groups
        ops = max(len(structurelib.symops_for(number, alt=a)) for a in (False, True))
    _check(1 <= count * max(1, ops) <= _MAX_SITES, "CIF 位点缺失或对称展开超过 3000。")


def checked_cif(raw, *, cod_id=None):
    """Validate one complete structural block. Only COD embeds its own entry ID."""
    text = _read(raw)
    _check("\x00" not in text and not re.search(r"<(?:!doctype|html)\b", text, flags=re.I))
    _closed_cif_values(text)
    try:
        tokens = structurelib._tokens(text)
        _check(tokens and tokens[0].lower().startswith("data_"), "缺少 CIF 数据块。")
        blocks = structurelib._blocks(tokens)
        _check(len(blocks) == 1, "仅接受单条 CIF 结构记录。")
        block = blocks[0]
        # The legacy display parser drops partial rows. Do not accept a
        # truncated network response simply because an earlier row was valid.
        used = 1 + 2 * len(block["items"]) + sum(
            1 + len(tags) * (1 + len(rows)) for tags, rows in block["loops"])
        _check(used == len(tokens), "CIF 数据块不完整，请核对原始记录。")
        if cod_id is not None:
            codes = [v for k, v in block["items"] if k == "_cod_database_code"]
            if block["name"].isdigit():
                codes.append(block["name"])
            _check(codes and all(code == cod_id for code in codes), "COD 数据块与请求的编号不符。")
        _cif_extent(block)
        parsed = structurelib.parse_cif(text)
    except (structurelib.StructureError, ArithmeticError, IndexError) as exc:
        raise ValueError("CIF 缺少可读取的晶胞和原子位点。") from exc
    _check(parsed["sites"] and len(parsed["sites"]) * len(parsed["ops"]) <= _MAX_SITES,
           "CIF 位点缺失或对称展开超过 3000。")
    _check(not any("位点坐标" in s or "占位率" in s for s in parsed["diffraction_issues"]),
           "CIF 位点坐标或占位率无效。")


def acquire(source: str, ident: str, fetch) -> tuple[bytes, str]:
    """Validate identity and structure before returning the exact download."""
    _identifier(source, ident)
    if source == "cod":
        url, = structure_db.cif_urls({"source": source, "id": ident}, base=_COD)
        raw = fetch(url)
        _cod_structure(ident, raw)
        return raw, "cif"
    raw = fetch(_record(source, ident))
    describe(source, ident, raw)
    return raw, "json"


def _stoichiometry(attrs, observed, n):
    reported = attrs.get("elements")
    unavailable = "原件元素、化学式或原子分数与显式位点不一致，请保留原始 JSON。"
    if reported is not None:
        _check(isinstance(reported, list) and all(isinstance(s, str) for s in reported)
               and sorted(reported) == sorted(observed), unavailable)
    distinct = attrs.get("nelements")
    _check(distinct is None or type(distinct) is int and distinct == len(observed), unavailable)
    ratios = attrs.get("elements_ratios")
    if ratios is not None:
        _check(reported is not None, unavailable)
        ratios = _weights(ratios, len(reported))
        _check(all(abs(observed[s] / n - r) <= 1e-6 for s, r in zip(reported, ratios)), unavailable)
    for key in ("chemical_formula_reduced", "chemical_formula_hill"):
        formula = attrs.get(key)
        if formula is not None:
            _check(isinstance(formula, str) and 0 < len(formula) <= 512, unavailable)
            counts = _composition(formula)
            _check(counts and _formula(counts) == _formula(observed), unavailable)


def _distinct_sites(coords):
    # Compare periodic neighbours independently of the display engine's
    # rounded keys. At half-decimal boundaries x and x+1 can round differently.
    scale = 10000000
    seen = {}
    for site in coords:
        p = [v % 1 for v in site["frac"]]
        key = tuple(int(t * scale) % scale for t in p)
        for candidate in product(*[((k - 1) % scale, k, (k + 1) % scale) for k in key]):
            prior = seen.get(candidate)
            if prior is not None:
                _check(any(abs(math.remainder(u - v, 1)) > 1 / scale for u, v in zip(p, prior)),
                       "完整晶胞中出现重复或周期等价位点，请保留原始 JSON。")
        seen[key] = p


def derived_cif(source: str, ident: str, raw: bytes) -> bytes:
    """A derived full-cell coordinate representation, never an assigned space group."""
    info = describe(source, ident, raw)
    msg = "无法可靠表达为完整、满占位的 P 1 派生晶胞，请保留原始 JSON。"
    _check(not info["warnings"], msg)
    a, b, c = info["lattice_vectors"]
    # CIF adopts a right-handed Cartesian frame. Reflecting a left-handed
    # original without transforming the sites could invert a chiral crystal.
    _check(_dot(a, _cross(b, c)) > 0, msg)
    coords = info["sites"]
    _distinct_sites(coords)
    _check(all(s["element"] in elements.BY_SYMBOL and s["occupancy"] == 1 and
               len(s["components"]) == 1 for s in coords), msg)
    observed = Counter(s["element"] for s in coords)
    attrs = _json(raw)["data"]["attributes"]
    _check({s["species"] for s in coords} == {sp["name"] for sp in attrs["species"]}, msg)
    _stoichiometry(attrs, observed, len(coords))
    # Identifiers were allow-listed. No untrusted descriptive text, atom
    # labels, species names or provider symmetry assignments enter this CIF.
    lines = [
        "data_derived_optimade",
        "# Derived from OPTIMADE. P 1 represents explicit sites only.",
        "# P 1 is not the original or a determined space group.",
        f"# Source: {source}",
        f"# Record: {ident}",
        f"# Record URL: {_record(source, ident)}",
        f"# SHA-256 (original JSON): {sha256(raw).hexdigest()}",
        "_space_group_name_H-M_alt 'P 1'",
        "_space_group_IT_number 1",
        "_chemical_formula_sum '" + _formula(observed, cod=True) + "'",
    ]
    names = ["length_a", "length_b", "length_c", "angle_alpha", "angle_beta", "angle_gamma"]
    lines.extend(f"_cell_{name} {v:.17g}" for name, v in zip(names, info["cell"]))
    lines.extend(["loop_", "_space_group_symop_operation_xyz", "'x,y,z'",
                  "loop_", "_atom_site_label", "_atom_site_type_symbol",
                  "_atom_site_fract_x", "_atom_site_fract_y", "_atom_site_fract_z", "_atom_site_occupancy"])
    for i, site in enumerate(coords, 1):
        symbol = site["element"]
        xyz = " ".join(f"{x:.17g}" for x in site["frac"])
        lines.append(f"{symbol}{i} {symbol} {xyz} 1")
    text = "\n".join(lines) + "\n"
    try:
        check = structurelib.parse_cif(text)
        expanded = structurelib.expand(check, max_atoms=_MAX_SITES)
    except (structurelib.StructureError, ArithmeticError, IndexError) as exc:
        raise ValueError(msg) from exc
    _check(check["it_number"] == 1 and len(check["ops"]) == 1 and not check["warnings"] and
           len(check["sites"]) == len(coords) and
           all(math.isclose(v, w, rel_tol=1e-12, abs_tol=1e-12)
               for v, w in zip(info["cell"], check["cell"])) and
           math.isclose(structurelib.cell_volume(check["cell"]), info["cell_volume"], rel_tol=1e-9), msg)
    for original, reloaded in zip(coords, check["sites"]):
        xyz = [reloaded[k] for k in ("fx", "fy", "fz")]
        _check(original["element"] == reloaded["element"] and reloaded["occ"] == 1 and
               math.dist(original["frac"], xyz) < 1e-10, msg)
    _check(Counter(site["element"] for site in expanded) == observed,
           "存在重复、周期等价或会被结构引擎合并的位点，请保留原始 JSON。")
    return text.encode("ascii")
