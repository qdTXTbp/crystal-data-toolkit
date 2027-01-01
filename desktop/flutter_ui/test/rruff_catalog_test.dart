// Synthetic public filenames only. No website, credentials or downloaded data.
import 'package:crystal_ui/ui/rruff_catalog.dart';
import 'package:flutter_test/flutter_test.dart';

const _tail = 'a11b0000556cafed000012345678';
const _sample = 'Cordierite__R040081-3__';
const _raman =
    'Cordierite__R040081-3__Raman__514__45-000__ccw__Raman_Data_Processed__SYN.txt';

Map<String, dynamic> _file(String name) => rruffCatalogFile({'name': name});

void main() {
  test('a blank polarization slot is distinct from the depolarized file', () {
    const prefix = _sample + 'Raman__514__0-000__';
    const suffix = '__Raman_Data_Processed__' + _tail + '.txt';
    final blank = _file(prefix + suffix);
    final depolarized = _file(prefix + 'depolarized' + suffix);
    for (final file in [blank, depolarized]) {
      expect(file['direction'], '0-000');
      expect(file['wavelength'], 514);
      expect(rruffCatalogMatches(file, 'R040081.3 514 nm 0-000 已处理'), isTrue);
      expect(rruffCatalogMatches(file, 'polarized'), isFalse);
      expect(rruffCatalogMatches(file, '偏振'), isFalse);
    }
    expect(blank['polarization'], isEmpty);
    expect(rruffCatalogLabel(blank, false), contains('偏振未注明'));
    expect(
        rruffCatalogLabel(blank, true), contains('Polarization unspecified'));
    expect(rruffCatalogMatches(blank, '未注明'), isTrue);
    expect(rruffCatalogMatches(blank, '去偏振'), isFalse);
    expect(depolarized['polarization'], 'depolarized');
    expect(rruffCatalogLabel(depolarized, false), contains('去偏振'));
    expect(rruffCatalogLabel(depolarized, true), contains('Depolarized'));
    expect(rruffCatalogMatches(depolarized, '去偏振'), isTrue);
    expect(rruffCatalogMatches(depolarized, 'DEPOLARIZED'), isTrue);
    expect(rruffCatalogMatches(depolarized, '未注明'), isFalse);
    expect(rruffCatalogMatches(_file(prefix + 'polarized' + suffix), '偏振'),
        isTrue);
  });

  test('a zero placeholder on unoriented broad scans is not an angle', () {
    final broad = _file(_sample +
        'Broad_Scan__532__0__unoriented__Raman_Data_Raw__' +
        _tail +
        '.txt');
    expect(broad['technique'], 'broad');
    expect(broad['direction'], 'unoriented');
    expect(broad['wavelength'], 532);
    expect(rruffCatalogLabel(broad, true), contains('Unoriented'));
    expect(rruffCatalogLabel(broad, false), contains('非定向'));
    expect(rruffCatalogMatches(broad, '宽扫 532 nm 原始 非定向'), isTrue);
    expect(rruffCatalogMatches(broad, 'broad unoriented raw'), isTrue);
    expect(rruffCatalogMatches(broad, '0-000'), isFalse);
    expect(rruffCatalogMatches(broad, '定向'), isFalse);
    expect(rruffCatalogMatches(broad, 'oriented'), isFalse);
  });

  test('only exact nm and um table names have a filename unit hint', () {
    final nm = _file('R040081_nm.csv');
    final um = _file('R040081_um.csv');
    for (final table in [nm, um]) {
      expect(table['record'], 'R040081');
      expect(table['technique'], 'nvir');
      expect(table['wavelength'], isNull);
      expect(table.containsKey('unit'), isFalse);
    }
    expect(rruffCatalogLabel(nm, false), contains('文件名 _nm'));
    expect(rruffCatalogLabel(um, true), contains('Filename _um'));
    expect(rruffCatalogMatches(nm, 'R040081 nm'), isTrue);
    expect(rruffCatalogMatches(um, 'R040081 µm'), isTrue);
    expect(rruffCatalogMatches(um, 'UM 微米'), isTrue);
    expect(rruffCatalogMatches(um, 'nm'), isFalse);
    expect(rruffCatalogMatches(nm, 'um'), isFalse);
    for (final name in [
      'Corundum.csv',
      'R040081_nm.txt',
      'R040081_um_extra.csv',
      'other_R040081_um.csv',
      'R0400810_nm.csv'
    ]) {
      expect(_file(name)['detail'], isEmpty, reason: name);
      expect(rruffCatalogMatches(_file(name), 'um'), isFalse, reason: name);
    }
  });

  test('the public dotted spelling resolves only complete sample IDs', () {
    expect(rruffCatalogSampleId(' r040081.3 '), 'R040081-3');
    expect(rruffCatalogSampleId('X040081-30'), 'X040081-30');
    for (final value in [
      '514.5',
      '040081.3',
      '0000556',
      'R040081.3.1',
      'R040081.3b',
      'R0400810.3',
      'prefixR040081.3'
    ]) {
      expect(rruffCatalogSampleId(value), isEmpty, reason: value);
    }
    final standard = _file(_raman);
    final dotted = _file(_raman.replaceFirst('-3', '.3'));
    final other = _file(_raman.replaceFirst('-3', '.30'));
    expect(dotted['record'], 'R040081-3');
    expect(other['record'], 'R040081-30');
    for (final sample in [standard, dotted]) {
      expect(rruffCatalogMatches(sample, 'R040081.3'), isTrue);
      expect(rruffCatalogMatches(sample, 'r040081-3'), isTrue);
      expect(rruffCatalogMatches(sample, '-3'), isTrue);
      expect(rruffCatalogMatches(sample, 'R040081.30'), isFalse);
      expect(rruffCatalogMatches(sample, '040081.3'), isFalse);
    }
    expect(rruffCatalogMatches(other, 'R040081.3'), isFalse);
    expect(rruffCatalogMatches(other, 'R040081-3'), isFalse);
    expect(rruffCatalogMatches(other, 'R040081'), isTrue);
    expect(_file('R040081.3.1.txt')['record'], isEmpty);
  });

  test(
      'public variants can distinguish duplicate names without inventing metadata',
      () {
    final file = rruffCatalogFile({
      'name': 'download.txt',
      'variant':
          'record=R040081-30 · direction=45-000-CCW · wavelength=514.5 · processing=raw',
    });
    expect(file['wavelength'], isNull);
    expect(file['direction'], isEmpty);
    expect(file['stage'], 'unknown');
    expect(rruffCatalogMatches(file, 'R040081-30 45-000 ccw 514.5 nm raw'),
        isTrue);
    expect(rruffCatalogMatches(file, 'R040081-3'), isFalse);
    expect(rruffCatalogMatches(file, '-3'), isFalse);
    expect(rruffCatalogMatches(file, '-30'), isTrue);
    expect(rruffCatalogMatches(file, 'cw'), isFalse);
    expect(rruffCatalogMatches(file, 'processed'), isFalse);
    expect(rruffCatalogMatches(file, '514 nm'), isFalse);
  });

  test(
      'retains supplied public descriptors and recognizes explicit AMCSD labels',
      () {
    final file = rruffCatalogFile({
      'name': 'AMCSD0000556.txt',
      'mineral': 'Quartz',
    });
    expect(file['mineral'], 'Quartz');
    expect(file['amcsd'], '0000556');
    expect(file['technique'], 'structure');
    expect(rruffCatalogMatches(file, '石英 AMCSD0000556'), isTrue);
    expect(_file('R040081__Raman__532__0-000.txt')['wavelength'], 532);
  });
  test('keeps the exact public choice, including repeated attachment names',
      () {
    const raw = {
      'name': _raman,
      'index': 0,
      'variant': 'file_id=9 · version=2',
      'key': 'selection.1',
      'revision': 14,
      'dataset': 'samples',
    };
    final file = rruffCatalogFile(raw);
    for (final entry in raw.entries) {
      expect(file[entry.key], entry.value);
    }
    expect(raw.containsKey('stage'), isFalse);
    expect(rruffCatalogFile(file), file);
    expect(rruffCatalogMatches(file, 'file_id=9'), isTrue);
    expect(rruffCatalogMatches(file, 'selection.1'), isFalse);
    final second =
        rruffCatalogFile({...raw, 'index': 2, 'variant': 'file_id=10'});
    expect(second['index'], 2);
    expect(rruffCatalogMatches(second, 'file_id=9'), isFalse);
  });

  test('public sample identity and orientation stay distinct in both languages',
      () {
    final file = _file(_raman);
    expect(file['record'], 'R040081-3');
    expect(file['mineral'], 'Cordierite');
    expect(file['technique'], 'raman');
    expect(file['stage'], 'processed');
    expect(file['wavelength'], 514);
    expect(file['direction'], '45-000 ccw');
    expect(file['amcsd'], isEmpty);
    expect(rruffCatalogLabel(file, false),
        '拉曼 · 已处理 · 514 nm · 45-000 ccw · 偏振未注明');
    expect(rruffCatalogLabel(file, true),
        'Raman · Processed · 514 nm · 45-000 ccw · Polarization unspecified');
    expect(rruffCatalogMatches(file, '堇青石 r040081-3 拉曼 514 nm 45-000 CCW'),
        isTrue);
    expect(
        rruffCatalogMatches(file, '  cOrDiErite R040081 514NM 逆时针  '), isTrue);
    expect(rruffCatalogMatches(file, 'R040081-30'), isFalse);
    expect(rruffCatalogMatches(file, 'cw'), isFalse);
    expect(rruffCatalogMatches(file, '5-000'), isFalse);
    expect(rruffCatalogMatches(file, '14 nm'), isFalse);
    expect(rruffCatalogMatches(file, '14'), isFalse);
    expect(rruffCatalogMatches(file, '45 nm'), isFalse);
    expect(rruffCatalogMatches(file, 'raw'), isFalse);
    expect(rruffCatalogMatches(file, '   '), isTrue);
  });

  test('compound filters follow suffix, whole angle, rotation and nm precision',
      () {
    final files = [
      _raman,
      _raman.replaceFirst('-3', '-30'),
      _raman.replaceFirst('45-000', '145-000'),
      _raman.replaceFirst('45-000__ccw', '0-000'),
      _raman.replaceFirst('ccw', 'cw'),
      _raman.replaceFirst('514', '514.50'),
      _raman.replaceFirst('514', '514.0'),
    ].map(_file).toList();
    for (final entry in {
      'R040081': 7,
      'R040081-3': 6,
      '-3': 6,
      '-30': 1,
      'r040081-30': 1,
      'R040081-3 514nm 45-000 ccw': 2,
      '514 nm 0-000': 1,
      '514.5 NM': 1,
      '514': 6,
      '514.5': 1,
      'cw': 1,
      '顺时针': 1,
      'CCW': 5,
      '0-000': 1,
      '45-000': 5,
    }.entries) {
      expect(files.where((e) => rruffCatalogMatches(e, entry.key)),
          hasLength(entry.value),
          reason: entry.key);
    }
  });

  test('only explicit XY designations give an origin hint', () {
    Map<String, dynamic> powder(String part) =>
        _file('Cordierite__R040081-1__Powder__' + part + '__' + _tail + '.txt');
    final raw = powder('Xray_Data_XY_RAW');
    final processed = powder('Xray_Data_XY_Processed');
    expect(raw['record'], 'R040081-1');
    expect(raw['technique'], 'xrd');
    expect(raw['stage'], 'raw');
    expect(processed['stage'], 'processed');
    expect(rruffCatalogLabel(raw, false), contains('实验谱'));
    expect(rruffCatalogLabel(processed, false), contains('计算谱'));
    expect(rruffCatalogMatches(raw, 'XRD 实验谱 原始'), isTrue);
    expect(rruffCatalogMatches(processed, '粉末衍射 计算谱'), isTrue);
    expect(rruffCatalogMatches(processed, 'experimental'), isFalse);
    final generic = _file('R040081__XRD__Processed.xy');
    expect(generic['stage'], 'processed');
    expect(generic['detail'], isEmpty);
    expect(generic['mineral'], isEmpty);
    final conflicting = powder('Xray_Data_XY_Processed_RAW');
    expect(conflicting['stage'], 'unknown');
    expect(conflicting['detail'], isEmpty);
    for (final item in [raw, processed, generic, conflicting]) {
      expect(item.keys, isNot(contains('origin')));
      expect(item['wavelength'], isNull);
      expect(item['amcsd'], isEmpty);
    }
  });

  test('DIF and refinement attachments are not XY curves', () {
    final labels = {
      'Cell_Refinement_Output_Data': '精修输出',
      'Cell_Refinement_Data': '反射数据',
      'DIF_File': 'DIF 实验峰表',
    };
    for (final entry in labels.entries) {
      final file =
          _file(_sample + 'Powder__' + entry.key + '__' + _tail + '.txt');
      expect(file['technique'], 'xrd');
      expect(file['stage'], 'unknown');
      expect(rruffCatalogLabel(file, false), contains(entry.value));
      expect(rruffCatalogMatches(file, 'XY'), isFalse);
    }
    expect(_file('0000556.dif')['technique'], 'structure');
    expect(_file('unknown.dif')['technique'], 'other');
  });

  test('AMCSD codes stay zero-padded and do not leak from hashes', () {
    final structure = _file(_sample + '0000556.cif');
    expect(structure['record'], 'R040081-3');
    expect(structure['amcsd'], '0000556');
    expect(rruffCatalogMatches(structure, '结构 R040081-3 0000556 CIF'), isTrue);
    expect(rruffCatalogLabel(structure, true), contains('AMCSD 0000556'));
    expect(_file('AMCSD0000557.amc')['record'], '0000557');
    expect(_file('0000556.cif')['record'], '0000556');
    final digest = _file(_sample + _tail + '.cif');
    expect(digest['amcsd'], isEmpty);
    expect(rruffCatalogMatches(digest, '0000556'), isFalse);
    expect(rruffCatalogMatches(digest, '1234567'), isFalse);
    expect(_file('badR040081-3.txt')['record'], isEmpty);
    expect(_file('R040081-3b.txt')['record'], isEmpty);
  });

  test('labels and filters cover the other public file families', () {
    for (final entry in {
      'Infrared__Infrared_Data_RAW__SYN.txt': ('infrared', '红外 raw'),
      'Broad_Scan__785__0-000__Raman_Data_RAW.txt': ('broad', '拉曼 785 nm'),
      'NVIR__Reflectance.csv': ('nvir', '可见近红外'),
      'Chemistry__Microprobe_Data.xlsx': ('chemistry', '化学 电子探针'),
      'Sample__Photo__SYN.jpeg': ('photo', '照片'),
      'Reference.pdf': ('document', '文档'),
      'Raman.zip': ('archive', '压缩包'),
      'unknown.txt': ('other', '其他'),
    }.entries) {
      final file = _file(_sample + entry.key);
      final kind = entry.value.$1;
      expect(file['technique'], kind);
      expect(rruffCatalogKind(kind, true), isNotEmpty);
      expect(rruffCatalogKind(kind, false), isNotEmpty);
      expect(rruffCatalogMatches(file, entry.value.$2), isTrue);
    }
    final table = _file('R040081_nm.csv');
    expect(table['record'], 'R040081');
    expect(table['technique'], 'nvir');
    expect(table['mineral'], isEmpty);
    expect(table['wavelength'], isNull);
    expect(_file('Other_nm.csv')['technique'], 'other');
  });

  test('unknown fields stay empty and no processing or unit is inferred', () {
    final row = _file('x040081-20__Raman__Unprocessed__SYN.txt');
    expect(row['record'], 'X040081-20');
    expect(row['stage'], 'raw');
    expect(rruffCatalogMatches(row, 'processed'), isFalse);
    expect(row['mineral'], isEmpty);
    expect(row['direction'], isEmpty);
    expect(row['wavelength'], isNull);
    expect(_file('R040081_Raman_532nm.txt')['wavelength'], 532);
    expect(_file('R040081_Raman_532.txt')['wavelength'], isNull);
    expect(_file('R040081_0532nm.jpg')['wavelength'], isNull);
    final missing = rruffCatalogFile({});
    expect(missing['stage'], 'unknown');
    expect(missing['technique'], 'other');
    expect(missing['record'], isEmpty);
    expect(rruffCatalogLabel(missing, true), 'Other');
  });
}
