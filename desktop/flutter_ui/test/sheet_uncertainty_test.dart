import 'dart:convert';
import 'dart:io';
import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/sheet_editor.dart';
import 'package:crystal_ui/ui/sheet_uncertainty.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

class _Api extends Api {
  _Api() : super('http://localhost');
  Map? draft;
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    switch (body['action']) {
      case 'open':
        return {
          'sha256': 'hash',
          'revision': '',
          'rows': [
            ['a', 'u', 'v'],
            ['1.23449999999999999999', '0.012', '0.4'],
            ['2.1200', '', '0.1']
          ],
          'sheet': {
            'header': true,
            'columns': [
              {'role': 'Y', 'unit': 'Å'},
              {'role': '误差', 'unit': 'Å'},
              {'role': '误差', 'unit': 'Å'}
            ]
          }
        };
      case 'draft':
        draft = body;
        return {'revision': 'a' * 64, 'issues': {}};
      case 'discard':
        draft = null;
        return {'discarded': true};
      default:
        throw StateError('unexpected');
    }
  }
}

void main() {
  test(
      'decimal labels agree with publication including carry and negative zero',
      () {
    final cases = jsonDecode(
            File('../tests/sheet_uncertainty_cases.json').readAsStringSync())
        as List;
    expect(cases.length, 14);
    for (final c in cases) {
      for (final mode in ['bracket', 'plusminus']) {
        expect(sheetMeasurement(c['value'], c['sigma'], c['digits'], mode),
            c[mode],
            reason: c.toString());
      }
    }
    expect(sheetMeasurement('1234', '31', 1, 'bracket'), '1.23(3)e3');
    expect(sheetMeasurement('1234', '31', 1, 'plusminus'), '1230 ± 30');
    expect(sheetMeasurement('0', '1.5e-11', 2, 'bracket'), '0.0(15)e-11');
    expect(sheetMeasurement('1.23449999999999999999', '.012', 2, 'bracket'),
        '1.234(12)');
    expect(sheetMeasurement('1.23450000000000000001', '.012', 2, 'bracket'),
        '1.235(12)');
    expect(sheetMeasurement('2.1200', '', 1, 'bracket'), '2.1200');
    expect(sheetMeasurement('', '0.45', 1, 'bracket'), '—');
    expect(sheetMeasurement('3.00', '0', 1, 'bracket'), '3.00 ± 0');
    expect(sheetMeasurement('na', '1', 1, 'bracket'), '估计值无效');
    for (final s in ['-0.12', 'inf', '1e9999', '1e-325', '1_0', '1' * 129]) {
      expect(sheetMeasurement('10', s, 1, 'bracket'), '误差无效');
    }
  });
  testWidgets(
      'explicit column rule previews, copies raw data, supports undo and protects pairing',
      (t) async {
    t.view.devicePixelRatio = 1;
    t.view.physicalSize = const Size(1350, 1050);
    addTearDown(t.view.resetPhysicalSize);
    addTearDown(t.view.resetDevicePixelRatio);
    final api = _Api();
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: SheetEditor(
                api: api,
                project: 'p',
                asset: const {'sha256': 'hash', 'id': 'a', 'name': 'a.csv'}))));
    await t.pumpAndSettle();
    Future<void> tap(String label) async {
      await t.ensureVisible(find.text(label));
      await t.tap(find.text(label));
      // The editor displays an indeterminate progress bar behind modal edits.
      await t.pump();
      await t.pump(const Duration(milliseconds: 450));
      await t.pump(const Duration(milliseconds: 450));
      if (find.text('应用到本列').evaluate().isEmpty) await t.pumpAndSettle();
    }

    await t.tap(find.byKey(const ValueKey('cell-1-0')));
    await t.pumpAndSettle();
    await tap('行列操作 ▾');
    await tap('不确定度显示');
    expect(find.text('1.234(12)'), findsOneWidget);
    await tap('±');
    expect(find.text('1.234 ± 0.012'), findsOneWidget);
    await tap('应用到本列');
    expect(find.text('1.234 ± 0.012'), findsOneWidget);
    expect(find.text('2.1200'), findsOneWidget);
    expect(api.draft!['columns'][0]['uncertainty'],
        {'mode': 'plusminus', 'digits': 2});
    String? clipboard;
    final messenger = t.binding.defaultBinaryMessenger;
    messenger.setMockMethodCallHandler(SystemChannels.platform, (call) async {
      if (call.method == 'Clipboard.setData')
        clipboard = call.arguments['text'];
      return null;
    });
    addTearDown(() =>
        messenger.setMockMethodCallHandler(SystemChannels.platform, null));
    await tap('复制');
    expect(clipboard, '1.23449999999999999999');
    await tap('撤销');
    expect(api.draft, isNull);
    expect(find.text('1.23449999999999999999'), findsOneWidget);
    await tap('重做');
    await tap('行列操作 ▾');
    await tap('插入列');
    expect(find.textContaining('操作会拆开'), findsOneWidget);
    await tap('行列操作 ▾');
    await tap('删除列');
    expect(find.textContaining('操作会拆开'), findsOneWidget);
    await t.tap(find.byKey(const ValueKey('cell-1-1')));
    await t.pumpAndSettle();
    await tap('行列操作 ▾');
    await tap('删除列');
    expect(find.textContaining('操作会拆开'), findsOneWidget);
    await tap('行列操作 ▾');
    await tap('不确定度显示');
    await tap('恢复分列');
    expect(api.draft!['columns'][0].containsKey('uncertainty'), isFalse);
    expect(find.text('1.23449999999999999999'), findsOneWidget);
  });
}
