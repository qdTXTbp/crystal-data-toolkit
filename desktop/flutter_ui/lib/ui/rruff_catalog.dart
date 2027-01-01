// Display hints from public attachment names. Only the downloaded original can
// establish identity, units, processing history or eligibility for comparison.
final _sample = RegExp(
  r'(?<![a-z0-9])([rx]\d{6}(?:[.-]\d+)?)(?![a-z0-9-]|\.\d)',
  caseSensitive: false,
);
final _code = RegExp(
  r'(?:(?<![a-z0-9])|(?<=amcsd))(\d{7})(?![a-z0-9])',
  caseSensitive: false,
);
final _angle = RegExp(
  r'(?:^|[ _])(\d{1,3}-\d{3})(?:[ _-]+(c?cw))?(?=[ _.]|$)',
  caseSensitive: false,
);
final _separators = RegExp(r'[ _.-]+');
final _wave = RegExp(r'^(\d{2,4}(?:\.\d+)?)\s*(?:nm)?$', caseSensitive: false);
final _explicitWave =
    RegExp(r'(?<![a-z0-9.])(\d{2,4}(?:\.\d+)?)\s*nm(?![a-z0-9])');
final _labelledCode = RegExp(r'(?<![a-z0-9])amcsd\d{7}(?![a-z0-9])');
final _unitTable = RegExp(r'^[rx]\d{6}(?:[.-]\d+)?_(nm|um)\.csv$');
final _idTerm = RegExp(r'^[rx]\d{6}(?:[.-]\d+)?$', caseSensitive: false);

/// Public page IDs may use a dot for the subrecord. Only normalize a complete
/// RRUFF sample ID, never a wavelength, AMCSD code or embedded number.
String rruffCatalogSampleId(String value) {
  final token = value.trim();
  return _idTerm.hasMatch(token)
      ? token.toUpperCase().replaceFirst('.', '-')
      : '';
}

const _kinds = {
  'raman': ('拉曼', 'Raman'),
  'broad': ('宽范围拉曼', 'Broad-scan Raman'),
  'infrared': ('红外光谱', 'Infrared'),
  'nvir': ('可见近红外', 'NVIR'),
  'xrd': ('粉末衍射', 'Powder XRD'),
  'chemistry': ('化学成分', 'Chemistry'),
  'photo': ('照片', 'Photo'),
  'structure': ('晶体结构', 'Crystal structure'),
  'document': ('文档', 'Document'),
  'archive': ('压缩包', 'Archive'),
  'other': ('其他', 'Other'),
};

const _details = {
  'xy_raw': ('XY 实验谱', 'XY experimental pattern'),
  'xy_processed': ('XY 计算谱', 'XY calculated pattern'),
  'refinement_output': ('晶胞精修输出', 'Cell refinement report'),
  'refinement_data': ('晶胞精修反射数据', 'Cell refinement reflections'),
  'peaks': ('DIF 实验峰表', 'DIF experimental peak list'),
  'dif': ('DIF 表', 'DIF table'),
  'microprobe': ('电子探针', 'Microprobe'),
  'nm': ('文件名 _nm', 'Filename _nm'),
  'um': ('文件名 _um', 'Filename _um'),
  'cif': ('CIF', 'CIF'),
  'amc': ('AMC', 'AMC'),
};

String rruffCatalogKind(String id, bool english) {
  final pair = _kinds[id] ?? _kinds['other']!;
  return english ? pair.$2 : pair.$1;
}

// A public filename is a hint, never a new download target. Keep the page's
// original name, variant and selection fields intact, including duplicate names.
Map<String, dynamic> rruffCatalogFile(Map<String, dynamic> raw) {
  final name = raw['name'] is String ? raw['name'] as String : '';
  final lower = name.toLowerCase();
  final dot = _idTerm.hasMatch(name) ? -1 : name.lastIndexOf('.');
  final stem = dot < 0 ? name : name.substring(0, dot);
  final ext = dot < 0 ? '' : lower.substring(dot + 1);
  final fields = stem.split('__');
  final id = rruffCatalogSampleId(_sample.firstMatch(stem)?.group(1) ?? '');
  final named = fields.length > 1 &&
      (_sample.hasMatch(fields[1]) || _code.hasMatch(fields[1])) &&
      !_sample.hasMatch(fields.first) &&
      !_code.hasMatch(fields.first);
  final descriptor = (named ? fields.skip(1).join('__') : stem).toLowerCase();
  final words = ' ' + descriptor.replaceAll(_separators, ' ') + ' ';
  bool has(String phrase) => words.contains(' ' + phrase + ' ');
  final structure = ext == 'amc' ||
      ext == 'cif' ||
      has('amc') ||
      has('cif') ||
      has('amcsd') ||
      _labelledCode.hasMatch(descriptor) ||
      raw['dataset'] == 'amcsd';
  final dif = ext == 'dif' || has('dif');
  final aid = structure || dif ? _code.firstMatch(stem)?.group(1) ?? '' : '';
  final unprocessed = has('raw') || has('unprocessed');
  final processed = has('processed');
  final stage = unprocessed == processed
      ? 'unknown'
      : unprocessed
          ? 'raw'
          : 'processed';
  final tableSuffix = _unitTable.firstMatch(lower)?.group(1);
  final xyRaw = has('xy raw'), xyProcessed = has('xy processed');
  String kind = 'other', detail = '';
  if (ext == 'zip') {
    kind = 'archive';
  } else if (ext == 'pdf') {
    kind = 'document';
  } else if (const {'jpeg', 'jpg', 'png'}.contains(ext) || has('photo')) {
    kind = 'photo';
  } else if (structure || (dif && aid.isNotEmpty)) {
    kind = 'structure';
    detail = dif
        ? 'dif'
        : has('cif') || ext == 'cif'
            ? 'cif'
            : has('amc') || ext == 'amc'
                ? 'amc'
                : '';
  } else if (has('powder') ||
      has('xray') ||
      has('x ray') ||
      has('xrd') ||
      xyRaw ||
      xyProcessed ||
      (dif && id.isNotEmpty) ||
      has('cell refinement')) {
    kind = 'xrd';
    // "Processed" without the official XY marker does not specify origin.
    if (dif) {
      detail = 'peaks';
    } else if (has('refinement output')) {
      detail = 'refinement_output';
    } else if (has('refinement data')) {
      detail = 'refinement_data';
    } else if (xyRaw && stage == 'raw') {
      detail = 'xy_raw';
    } else if (xyProcessed && stage == 'processed') {
      detail = 'xy_processed';
    }
  } else if (has('broadscan') ||
      has('broad scan') ||
      has('broad') && has('raman')) {
    kind = 'broad';
  } else if (has('raman')) {
    kind = 'raman';
  } else if (has('nvir') ||
      has('reflectance') ||
      has('vis nir') ||
      tableSuffix != null) {
    kind = 'nvir';
    // This is a filename suffix only. The table header determines actual units.
    detail = tableSuffix ?? '';
  } else if (has('infrared') || has('ftir') || has('ir')) {
    kind = 'infrared';
  } else if (has('chemistry') ||
      has('chemical') ||
      has('microprobe') ||
      has('epma')) {
    kind = 'chemistry';
    if (has('microprobe')) detail = 'microprobe';
  } else if (dif) {
    detail = 'dif';
  }

  num? wavelength;
  final raman = kind == 'raman' || kind == 'broad';
  String polarization = '';
  if (raman) {
    if (has('depolarized') != has('polarized')) {
      polarization = has('depolarized') ? 'depolarized' : 'polarized';
    }
    final position = named ? 3 : 2;
    final positional = fields.length > position && id.isNotEmpty
        ? _wave.firstMatch(fields[position])?.group(1)
        : null;
    final token = positional ?? _explicitWave.firstMatch(descriptor)?.group(1);
    if (token != null) {
      final value = num.tryParse(token);
      if (value != null && value > 0) wavelength = value;
    }
  }
  final angle = _angle.firstMatch(named ? fields.skip(1).join('__') : stem);
  return {
    'record': id.isEmpty ? aid : id,
    'amcsd': aid,
    'mineral': named ? fields.first.trim() : '',
    'technique': kind,
    'stage': stage,
    'wavelength': wavelength,
    'polarization': polarization,
    'direction': angle != null
        ? [angle[1], angle[2]].whereType<String>().join(' ')
        : raman && has('unoriented')
            ? 'unoriented'
            : '',
    'detail': detail,
    ...raw,
  };
}

String rruffCatalogLabel(Map<String, dynamic> item, bool english) {
  final detail = _details[item['detail']];
  final direction = item['direction'];
  final wave = item['wavelength'];
  return [
    rruffCatalogKind(item['technique'] ?? 'other', english),
    if (detail != null) english ? detail.$2 : detail.$1,
    if (item['stage'] == 'raw') english ? 'Raw' : '原始',
    if (item['stage'] == 'processed') english ? 'Processed' : '已处理',
    if (wave is num) wave.toString() + ' nm',
    if (direction is String && direction.isNotEmpty)
      direction == 'unoriented' ? (english ? 'Unoriented' : '非定向') : direction,
    if (item['technique'] == 'raman' || item['technique'] == 'broad')
      switch (item['polarization']) {
        'depolarized' => english ? 'Depolarized' : '去偏振',
        'polarized' => english ? 'Polarized' : '偏振',
        _ => english ? 'Polarization unspecified' : '偏振未注明',
      },
    if (item['amcsd'] is String &&
        item['amcsd'] != '' &&
        item['amcsd'] != item['record'])
      'AMCSD ' + item['amcsd'],
  ].join(' · ');
}

final _spaces = RegExp(r'\s+');
final _unit = RegExp(r'(^|\s)(\d+(?:\.\d+)?)\s*(?:nm|纳米)(?=\s|$)');
final _suffixTerm = RegExp(r'^-\d+$');
final _codeTerm = RegExp(r'^(?:amcsd)?(\d{7})$');
final _directionTerm = RegExp(r'^(?:\d{1,3}-\d{3}|c?cw)$');
final _directionDelimiter = RegExp(r'(?<=\d)-(?=c?cw\b)');
final _separatorsWithoutDash = RegExp(r'[^a-z0-9-]+');
final _variantWave =
    RegExp(r'(?:^|\s)wavelength=(\d{2,4}(?:\.\d+)?)(?:nm)?(?=\s|$)');
final _variantStage =
    RegExp(r'(?:^|\s)(?:stage|processing)=(raw|unprocessed|processed)(?=\s|$)');
final _numberTerm = RegExp(r'^\d+(?:\.\d+)?$');
final _numbers =
    RegExp(r'(?<![a-z0-9])(?<!\d\.)\d+(?:\.\d+)?(?![a-z0-9]|\.\d)');
const _aliases = {
  '堇青石': 'cordierite',
  '菫青石': 'cordierite',
  '石英': 'quartz',
  '刚玉': 'corundum',
  '蓝宝石': 'corundum',
  '红宝石': 'corundum',
  '铁堇青石': 'sekaninaite',
  '黄玉': 'topaz',
  '钠长石': 'albite',
  '钙长石': 'anorthite',
  '绿柱石': 'beryl',
  '祖母绿': 'beryl',
  '海蓝宝石': 'beryl',
  '电气石': 'tourmaline',
  '碧玺': 'tourmaline',
  '锆石': 'zircon',
  '尖晶石': 'spinel',
  'ir': 'infrared',
  '拉曼光谱': 'raman',
  '宽谱': 'broad',
  '宽扫': 'broad',
  'x射线衍射': 'xrd',
  '偏振': 'polarized',
  '去偏振': 'depolarized',
  '定向': 'oriented',
  '非定向': 'unoriented',
  '纳米': 'nm',
  '微米': 'um',
  'μm': 'um',
  'µm': 'um',
  '顺时针': 'cw',
  '逆时针': 'ccw',
};

// Match all terms. In particular, a base ID can include its subrecords, but
// selecting a suffix, a rotation or a wavelength must not select its neighbours.
bool rruffCatalogMatches(Map<String, dynamic> item, String query) {
  if (query.trim().isEmpty) return true;
  final terms = query
      .trim()
      .toLowerCase()
      .replaceAllMapped(_unit, (m) => m[1]! + m[2]! + 'nm')
      .split(_spaces);
  final variant = (item['variant'] ?? '').toString().toLowerCase();
  final text = [
    item['name'],
    variant,
    item['record'],
    item['amcsd'],
    item['mineral'],
    item['technique'],
    rruffCatalogLabel(item, true),
    rruffCatalogLabel(item, false),
  ].whereType<String>().join(' ').toLowerCase();
  for (final term in terms) {
    final token = _aliases[term] ?? term;
    if (_idTerm.hasMatch(token)) {
      final wanted = rruffCatalogSampleId(token);
      if (!_sample.allMatches(text).any((m) {
        final id = rruffCatalogSampleId(m[1]!);
        return id == wanted ||
            !wanted.contains('-') && id.startsWith(wanted + '-');
      })) return false;
    } else if (_suffixTerm.hasMatch(token)) {
      if (!_sample
          .allMatches(text)
          .any((m) => rruffCatalogSampleId(m[1]!).endsWith(token)))
        return false;
    } else if (_codeTerm.firstMatch(token) case final match?) {
      if (!_code.allMatches(text).any((m) => m[1] == match[1])) return false;
    } else if (token == 'polarized' || token == 'depolarized') {
      if (item['polarization'] != token) return false;
    } else if (token == 'nm' || token == 'um') {
      if (item['detail'] != token &&
          !(token == 'nm' && item['wavelength'] is num)) return false;
    } else if (_directionTerm.hasMatch(token) ||
        token == 'oriented' ||
        token == 'unoriented') {
      if (!text
          .replaceAll(_directionDelimiter, ' ')
          .split(_separatorsWithoutDash)
          .contains(token)) return false;
    } else if (token.endsWith('nm') &&
        _numberTerm.hasMatch(token.substring(0, token.length - 2))) {
      final wave = item['wavelength'] ??
          num.tryParse(_variantWave.firstMatch(variant)?.group(1) ?? '');
      if (num.tryParse(token.substring(0, token.length - 2)) != wave)
        return false;
    } else if (_numberTerm.hasMatch(token)) {
      final value = num.tryParse(token);
      if (!_numbers.allMatches(text).any((m) => num.tryParse(m[0]!) == value))
        return false;
    } else if (token == 'processed' || token == 'raw') {
      final stage = item['stage'] == 'unknown'
          ? _variantStage.firstMatch(variant)?.group(1)
          : item['stage'];
      if ((stage == 'unprocessed' ? 'raw' : stage) != token) return false;
    } else if (!text.contains(token)) {
      return false;
    }
  }
  return true;
}
