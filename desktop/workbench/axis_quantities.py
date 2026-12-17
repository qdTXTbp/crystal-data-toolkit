"""Compare axes of archived table plots without changing measurement values."""
import re
import unicodedata

# Keep these aliases in sync with sheet_compare.dart. Case folds apply only to
# these names, never to units or to user-defined quantities such as ΔE and Δe.
_NAMES = {
    'raman shift': '拉曼位移', 'wavenumber': '波数', 'ir wavenumber': '波数',
    '红外波数': '波数', 'wavelength': '波长', '2theta': '2θ', '2θ': '2θ',
    'temperature': '温度', 'intensity': '强度', 'absorbance': '吸光度',
    'transmittance': '透过率', 'reflectance': '反射率',
}
_GENERIC = re.compile(r'(?:[xy]轴?|axis|col(?:umn)?\s*\d+|c\d+|横坐标|纵坐标|数据|数值|列\d+)', re.I)
_SUFFIX = re.compile(r'(?:\(([^()]*)\)|（([^（）]*)）|\[([^\[\]]*)\])$')


def normalize(value):
    if not isinstance(value, str) or any(
            unicodedata.category(c) in ("Cc", "Cf", "Cs", "Zl", "Zp") for c in value):
        raise ValueError('请检查普通表的物理量和单位，不能包含换行或控制字符。')
    return value.strip().replace('µ', 'μ').replace('⁻¹', '-1').replace('−', '-')


def physical_name(title, unit):
    text = normalize(title)
    suffix = _SUFFIX.search(text)
    if suffix:
        tail = next(s for s in suffix.groups() if s is not None)
        if tail.strip() != unit:
            raise ValueError('表头或物理量的单位后缀与列单位不一致，请核对原件并单独设置列物理量。')
        text = text[:suffix.start()].strip()
    if not text or text == unit or _GENERIC.fullmatch(text):
        return ''
    try:
        float(text)
    except ValueError:
        return _NAMES.get(text.lower(), text)
    return ''


def _legacy_title(data, index, unit):
    # Pre-v5.0.24 sheet plots stored the original headings only in the generated
    # row labels: "C2 Heading (unit)". Avoid inferring them from styled legends.
    prefix = f'C{index}'
    labels = next(iter(data.get('rows') or []), {})
    for key in labels:
        if key == prefix or key.startswith(prefix + ' '):
            label = key[len(prefix):].strip()
            suffix = f'({unit})'
            if unit and label.endswith(suffix):
                label = label[:-len(suffix)].strip()
            return label
    return ''


def sheet_axis(record, name):
    """Return comparable physical identity and the evidence used in the caption."""
    role = name.upper()
    data, params = record['data'], record['params']
    columns = [(i, c) for i, c in enumerate(params.get('columns', []), 1) if c.get('role') == role]
    if not columns or (name == 'x' and len(columns) != 1):
        raise ValueError(f'无法确认 {role} 轴对应的原始列，请重新保存联动图。')
    saved = data.get('axis_columns', {}).get(name)
    if saved is not None and (not isinstance(saved, list) or len(saved) != len(columns)):
        raise ValueError(f'{role} 轴列记录不完整，请重新保存联动图。')
    unit = normalize(data.get(name+'unit', columns[0][1].get('unit', '')))
    if not unit:
        raise ValueError(f'共享 {role} 轴前，请给数据表相应列填写单位。')
    names, evidence = set(), set()
    for n, (i, column) in enumerate(columns):
        original_unit = column.get('unit', '').strip()
        if normalize(original_unit) != unit:
            raise ValueError(f'{role} 轴各列单位不一致。')
        explicit = normalize(column.get('quantity', ''))
        if saved is not None:
            item = saved[n]
            if (not isinstance(item, dict) or item.get('column') != i or
                    normalize(item.get('unit')) != unit or normalize(item.get('quantity')) != explicit):
                raise ValueError(f'{role} 轴 C{i} 与归档列信息不一致，请重新保存联动图。')
            title = item.get('title', '')
        else:
            title = _legacy_title(data, i, original_unit)
        quantity = physical_name(explicit or title, unit)
        if explicit and not quantity:
            raise ValueError(f'{role} 轴 C{i} 的物理量不能是列号、通用轴名、数字或单位。')
        names.add(quantity)
        evidence.add('explicit' if explicit else 'header')
    if len(names) != 1:
        raise ValueError(f'{role} 轴多列的物理量不一致，请给各列明确设置同一种物理量。')
    quantity = names.pop()
    if quantity:
        return ('sheet', unit, quantity), dict(quantity=quantity, unit=unit,
                                                basis=next(iter(evidence)) if len(evidence)==1 else 'mixed')
    # A second plot of the very same columns and data is still a useful
    # comparison. Neither equal units nor a generic "X" suffice across samples.
    inputs = params.get('provenance', {}).get('inputs', [])
    digest = inputs[0].get('sha256') if inputs else None
    parent = params.get('source_asset')
    if not parent or not record.get('project') or not re.fullmatch(r'[0-9a-f]{64}', digest or ''):
        raise ValueError(f'缺少 {role} 轴物理量，请设置列物理量或使用明确的表头。')
    identity = (record['project'], parent, digest, tuple(i for i, _ in columns))
    return ('sheet', unit, identity), dict(quantity='', unit=unit, basis='same_columns')
