import 'dart:convert';
import 'dart:io';
import 'package:crystal_ui/ui/sheet_editor.dart';
import 'package:crystal_ui/ui/sheet_plot.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'sheet_compare_test.dart' as compare;

class _Api extends compare.CompareApi {
  _Api(
      {this.header = true,
      this.referenceHeader = true,
      this.mainQuantity,
      this.refQuantity,
      this.referenceUnit = 'cm⁻¹',
      this.refHeading = 'Raman shift (cm⁻¹)',
      this.refDraft = false});
  final bool header, referenceHeader, refDraft;
  final String? mainQuantity, refQuantity;
  final String referenceUnit, refHeading;
  Map<String, dynamic>? draft;
  Map<String, dynamic>? saved;

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    switch (body['action']) {
      case 'draft':
        draft = body;
        return {};
      case 'discard':
        draft = null;
        return {};
      case 'save':
        saved = body;
        return {'id': 'derived'};
    }
    final result = await super.postJson(path, body);
    final reference = body['asset'] == 'b';
    final headings = reference ? referenceHeader : header;
    final rows = result['rows'] as List;
    if (reference) rows[0][0] = refHeading;
    if (!headings) rows.removeAt(0);
    final quantity = reference ? refQuantity : mainQuantity;
    final sheet = result['sheet'] as Map;
    sheet['header'] = headings;
    final col = sheet['columns'][0];
    if (reference) col['unit'] = referenceUnit;
    if (quantity != null) col['quantity'] = quantity;
    if (reference && refDraft) {
      result['draft'] = <String, dynamic>{...sheet, 'rows': rows};
      result['sheet'] = {
        'columns': [
          {'role': 'X', 'quantity': '波数', 'unit': 'cm-1'},
          {'role': 'Y'}
        ],
        'header': headings
      };
    }
    if (!reference && draft != null) result['draft'] = {...draft!};
    return result;
  }
}

Future<void> _tap(WidgetTester t, Finder button) async {
  await t.tap(button);
  await t.pump();
  await t.pump(const Duration(milliseconds: 400));
  await t.pump(const Duration(milliseconds: 200));
}

Future<void> _editor(WidgetTester t, _Api api) async {
  await t.pumpWidget(MaterialApp(
      home: Scaffold(
          body: Builder(
              builder: (ctx) => TextButton(
                  onPressed: () => showDialog<String>(
                      context: ctx,
                      builder: (_) => SheetEditor(
                          api: api, project: 'p', asset: compare.primary)),
                  child: const Text('打开'))))));
  await _tap(t, find.text('打开'));
}

void main() {
  test('同期使用后端拼版的中英文物理量向量', () {
    final cases =
        jsonDecode(File('../tests/axis_quantity_cases.json').readAsStringSync())
            as List;
    expect(cases.length, 8);
    for (final row in cases) {
      (String, String) axis(List pair) => (
            sheetQuantity({'role': 'X', 'unit': pair.last}, pair.first),
            sheetAxisUnit(pair.last),
          );
      final a = axis(row['a']), b = axis(row['b']);
      expect(a.$1.isNotEmpty && a.$2.isNotEmpty && a == b, row['ok'],
          reason: row.toString());
    }
  });
  test('单位后缀、别名、未知量大小写以及无效通用列名', () {
    String normalize(String? title, {String? explicit, String unit = 'cm-1'}) =>
        sheetQuantity({
          'role': 'X',
          'unit': unit,
          if (explicit != null) 'quantity': explicit
        }, title);
    for (final pair in {
      'RAMAN SHIFT [cm⁻¹]': '拉曼位移',
      '红外波数': '波数',
      'IR WAVENUMBER（cm−1）': '波数',
      'wavenumber': '波数',
      'Wavelength': '波长',
      '2Theta': '2θ',
      '2Θ': '2θ',
      'temperature': '温度',
      'INTENSITY': '强度',
      'Absorbance': '吸光度',
      'Transmittance': '透过率',
      'Reflectance': '反射率',
      'CustomK': 'CustomK',
      'customk': 'customk'
    }.entries) {
      expect(normalize(pair.key), pair.value, reason: pair.key);
    }
    for (final name in [
      '',
      'X',
      'Y',
      'x轴',
      'Y轴',
      '横坐标',
      '纵坐标',
      'column 1',
      'C1',
      '列1',
      'cm⁻¹',
      '2e5',
      '波数 (m⁻¹)'
    ]) {
      expect(normalize(name), '', reason: name);
      expect(normalize('波数', explicit: name.isEmpty ? 'X' : name), '',
          reason: name);
    }
    expect(normalize('波长 [µm]', unit: 'μm'), '波长');
    expect(normalize('吸光度 (mV)', unit: 'MV'), '');
    expect(normalize('波数 (m⁻¹)', explicit: '拉曼位移'), '拉曼位移');
    expect(normalize('波数', explicit: '   '), '波数');
    expect(normalize(null), '');
    expect(sheetQuantity({'role': '普通', 'quantity': '温度'}, '数据'), '');
    for (final bad in [
      '\n',
      '\u0000',
      '\u0085',
      '\u200B',
      '\u2028',
      '\u2029',
      '\uD800'
    ]) {
      expect(sheetQuantityIssue('A${bad}B'), isNotNull);
    }
  });

  testWidgets('两个无表头的 X 列通过明确量联动，参考表采用草稿定义', (t) async {
    final api = _Api(
        header: false,
        referenceHeader: false,
        mainQuantity: '拉曼位移',
        refQuantity: 'RAMAN shift',
        refDraft: true);
    await compare.open(t, api);
    expect(find.textContaining('草稿快照'), findsOneWidget);
    await compare.toggle(t);
    expect(compare.x(t, 0), compare.x(t, 1));
    expect(compare.y(t, 0), isNot(compare.y(t, 1)));
  });
  testWidgets('明确量覆盖冲突表头，另一表回退表头', (t) async {
    await compare.open(t,
        _Api(mainQuantity: '  ', refQuantity: '拉曼位移', refHeading: '波数（m⁻¹）'));
    await compare.toggle(t);
    expect(compare.x(t, 0), compare.x(t, 1));
  });
  for (final item in <String, _Api Function()>{
    '同单位不同明确量': () => _Api(refQuantity: '波数'),
    '同单位无表头无明确量': () => _Api(referenceHeader: false),
    '表头单位冲突': () => _Api(refHeading: 'Raman shift [m⁻¹]'),
    '单位字母大小写不同': () => _Api(referenceUnit: 'Cm-1', refQuantity: '拉曼位移'),
    '明确通用名不回退': () => _Api(refQuantity: 'X'),
  }.entries) {
    testWidgets('拒绝同步 · ${item.key}', (t) async {
      await compare.open(t, item.value());
      expect(
          t
              .widget<FilterChip>(compare.within(find.byType(FilterChip)))
              .onSelected,
          isNull);
    });
  }

  testWidgets('列物理量验证与草稿恢复、别名撤销重做、换角色保留，原行未改', (t) async {
    t.view.physicalSize = const Size(1400, 950);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.resetPhysicalSize);
    addTearDown(t.view.resetDevicePixelRatio);
    final api = _Api();
    await _editor(t, api);
    final entry = find.byKey(const Key('edit-sheet-quantity'));
    expect(find.textContaining('拉曼位移（表头）'), findsOneWidget);
    Future<void> fill(String text) async {
      await t.enterText(find.byType(TextFormField), text);
      await _tap(t, find.text('确定'));
    }

    await _tap(t, entry);
    await fill('A\u0085B');
    expect(find.textContaining('控制字符'), findsOneWidget);
    await fill('🟦' * 49);
    expect(find.textContaining('最多 48 个字符。'), findsOneWidget);
    expect(api.draft, isNull);
    final name = '🟦' * 48;
    await fill(' $name ');
    expect(api.draft!['columns'][0]['quantity'], name);
    await _tap(t, find.text('撤销'));
    expect(api.draft, isNull);
    await _tap(t, find.text('重做'));
    expect(api.draft!['columns'][0]['quantity'], name);
    await _tap(t, find.textContaining('保留草稿关闭'));
    await _tap(t, find.text('打开'));
    expect(find.textContaining(name), findsOneWidget);
    for (final role in ['普通', '右Y', 'Y', 'X']) {
      await _tap(t, find.text('列角色 ▾'));
      await _tap(t, find.text(role).last);
      expect(entry, role == '普通' ? findsNothing : findsOneWidget);
      expect(api.draft!['columns'][0]['quantity'], name);
    }
    await _tap(t, entry);
    await fill('   ');
    expect(api.draft!['columns'][0].containsKey('quantity'), false);
    await _tap(t, entry);
    await fill('拉曼位移');
    await _tap(t, find.text('保存派生版本'));
    expect(api.saved!['columns'][0]['quantity'], '拉曼位移');
    expect(api.saved!['columns'][0]['unit'], 'cm-1');
    expect(api.saved!['rows'][0], ['拉曼位移', 'Y']);
    expect(api.saved!['rows'][1], ['1', '1']);
  });
}
