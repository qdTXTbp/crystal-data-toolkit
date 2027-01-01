import 'dart:convert';
import 'package:flutter/gestures.dart' show kSecondaryMouseButton, PointerDeviceKind;
import 'package:crystal_ui/ui/sheet_editor.dart';
import 'package:crystal_ui/ui/sheet_grid.dart';
import 'package:crystal_ui/ui/sheet_plot.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'studio_workflow_test.dart' show start, click, StudioApi, asset;

class _Sheets extends StudioApi {
  _Sheets() {
    files[0] = asset('a', 'table')..['name'] = '拉曼坐标.csv';
    files[1] = asset('b', 'table')..['name'] = '拉曼坐标.csv';
  }
  final drafts = <String, Map>{};
  final saved = <String, List<List<String>>>{};
  bool fail = false;
  int dataChecks = 0;
  @override
  Future<dynamic> getJson(String path) async {
    if (path == '/api/desktop/data') dataChecks++;
    return super.getJson(path);
  }

  List<List<String>> example(String key) => [
        ['波数', '强度'],
        for (int i = 0; i <= 16; i++)
          ['${400 + i * 10}', i == 6 ? '' : '${key == "a" ? i % 6 : i + 200}']
      ];
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> data) async {
    if (path != '/api/desktop/tables') return super.postJson(path, data);
    final key = data['asset'] as String;
    final rev = drafts.containsKey(key) ? 'r' * 64 : '';
    if (data['action'] != 'open') expect(data['revision'], rev);
    switch (data['action']) {
      case 'open':
        return <String, dynamic>{
          'sha256': key * 64,
          'revision': rev,
          'rows': saved[key] ?? example(key),
          'draft': drafts[key] == null ? null : {...drafts[key]!},
          'sheet': {
            'header': true,
            'columns': [
              {'role': 'X', 'unit': 'cm⁻¹'},
              {'role': 'Y', 'unit': 'a.u.'}
            ]
          }
        };
      case 'draft':
        if (fail) throw const FormatException('保存中断');
        drafts[key] = jsonDecode(jsonEncode(data));
        return {'revision': 'r' * 64};
      case 'discard':
        drafts.remove(key);
        return {'discarded': true};
      case 'save':
        expect(data['sha256'], key * 64);
        drafts.remove(key);
        final derived = asset('d', 'table')..['name'] = '派生-1.csv';
        derived['metadata']['sheet'] = {
          'parent': key, 'columns': data['columns'], 'header': data['header']
        };
        files.add(derived);
        saved['d'] = [for (final row in data['rows']) List<String>.from(row)];
        return {'id': 'd'};
    }
    throw StateError('unexpected ${data['action']}');
  }
}

Future<void> _fill(WidgetTester t, String text) async {
  await click(t, 'cell-2-1');
  await click(t, 'sheet-action-编辑 / 填充');
  await t.enterText(find.byType(TextFormField).last, text);
  await t.testTextInput.receiveAction(TextInputAction.done);
  await t.pumpAndSettle();
}

void main() {
  test(
      'Column audit excludes text and empty or non-finite values and preserves exact duplicate row IDs',
      () {
    final summary = auditSheetColumn((
      column: 1,
      indices: [1, 4, 8, 9, 12, 14, 15],
      values: ['0', '  ', '1.5', '1.5', 'NaN', 'Inf', '1.50']
    ));
    expect(summary.duplicates, [8, 9]);
    expect(summary.text, [12, 14]);
    expect(summary.missing, [4]);
    expect(summary.count, 4);
    expect(summary.mean, 1.125);
    expect(summary.stddev, .75);
    final empty = auditSheetColumn((column: 0, indices: [1], values: ['']));
    expect(empty.minimum, isNull);
    expect(empty.mean, isNull);
    expect(empty.stddev, isNull);
  });

  testWidgets('Reviewed source can be saved once without changing a cell',
      (t) async {
    final api = _Sheets();
    await start(t, api, size: const Size(1366, 768));
    final save = find.descendant(
        of: find.byKey(const Key('sheet-action-保存派生版本')),
        matching: find.byType(TextButton));
    expect(t.widget<TextButton>(save).onPressed, isNotNull);
    expect(find.text('原件只读 · 可另存派生表'), findsOneWidget);
    await click(t, 'sheet-action-保存派生版本');
    expect(api.saved['d'], api.example('a'));
    expect(api.drafts, isEmpty);
    expect(find.text('派生表只读 · 修改后另存'), findsOneWidget);
    expect(t.widget<TextButton>(save).onPressed, isNull);
    await click(t, 'sheet-menu-制图与制表');
    expect(find.text('设为 X、Y、Z'), findsNothing);
    expect(find.textContaining('各设一列 X、Y、Z'), findsOneWidget);
    expect(find.text('派生三线表'), findsOneWidget);
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'Embedded grid persists draft, does not leak state across tabs and refreshes only the saved revision',
      (t) async {
    final api = _Sheets();
    await start(t, api);
    expect(find.byType(SheetGrid), findsOneWidget);
    await _fill(t, '100.25');
    expect(api.drafts['a']!['rows'][2][1], '100.25');
    await click(t, 'sheet-action-撤销');
    expect(api.drafts, isEmpty);
    await click(t, 'sheet-action-重做');
    expect(api.drafts.containsKey('a'), isTrue);
    await click(t, 'sample-source-b');
    expect(find.text('201'), findsOneWidget);
    expect(find.text('100.25'), findsNothing);
    await click(t, 'sample-source-a');
    expect(find.text('100.25'), findsOneWidget);
    await click(t, 'sheet-action-保存派生版本');
    expect(api.saved['d']![2][1], '100.25');
    expect(api.drafts, isEmpty);
    expect(t.widget<SheetEditor>(find.byType(SheetEditor)).asset['id'], 'd');
    await click(t, 'sample-source-a');
    expect(find.text('100.25'), findsNothing);
    expect(api.example('a')[2][1], '1');
    expect(t.takeException(), isNull);
  });
  testWidgets('Transfer error retains unsaved editor and permits undo',
      (t) async {
    final api = _Sheets()..fail = true;
    await start(t, api);
    await _fill(t, '150');
    expect(find.textContaining('保存中断'), findsWidgets);
    final before = api.dataChecks;
    await t.tap(find.byTooltip('工具与设置'));
    await t.pumpAndSettle();
    await t.tap(find.text('数据目录').last);
    await t.pumpAndSettle();
    expect(api.dataChecks, before);
    expect(find.text('150'), findsOneWidget);
    expect(find.textContaining('重试暂存表格草稿'), findsWidgets);
    await click(t, 'sample-source-b');
    expect(t.widget<SheetEditor>(find.byType(SheetEditor)).asset['id'], 'a');
    await click(t, 'sheet-action-撤销');
    await click(t, 'sample-source-b');
    expect(t.widget<SheetEditor>(find.byType(SheetEditor)).asset['id'], 'b');
  });

  testWidgets(
      'Check highlights, missing values and chart brushing do not edit the source',
      (t) async {
    final api = _Sheets();
    await start(t, api, size: const Size(1500, 960));
    await click(t, 'cell-2-1');
    await click(t, 'sheet-audit');
    await click(t, 'audit-duplicates');
    final grid = find.byType(SheetGrid);
    expect(
        t.widget<SheetGrid>(grid).highlightedRows, containsAll([1, 2, 8, 9]));
    expect(t.widget<SheetGrid>(grid).highlightedRows, isNot(contains(7)));
    await click(t, 'audit-missing');
    expect(t.widget<SheetGrid>(grid).selection.$1, 7);
    await click(t, 'sheet-action-联动图');
    await click(t, 'sheet-brush');
    final plot = find.byType(SheetPlot);
    expect(plot, findsOneWidget);
    final box = t.getRect(plot);
    await t.dragFrom(box.topLeft + const Offset(70, 82),
        Offset(box.width - 110, box.height - 109));
    await t.pumpAndSettle();
    expect(t.widget<SheetGrid>(grid).highlightedRows.length, greaterThan(5));
    expect(t.widget<SheetGrid>(grid).highlightedRows, isNot(contains(7)));
    await t.sendKeyDownEvent(LogicalKeyboardKey.controlLeft);
    await t.sendKeyEvent(LogicalKeyboardKey.keyA);
    await t.sendKeyUpEvent(LogicalKeyboardKey.controlLeft);
    await t.pumpAndSettle();
    expect(t.widget<SheetPlot>(plot).rowBounds, (0, 17));
    expect(api.drafts, isEmpty);
    expect(t.takeException(), isNull);
  });
  testWidgets('Brushing a filtered, reversed trace selects displayed rows only and Escape aborts', (t) async {
    final api = _Sheets();
    await start(t, api, size: const Size(1500, 960));
    Future<void> menu(int col, String label) async {
      await t.tap(find.byKey(ValueKey('sheet-heading-$col')),
          buttons: kSecondaryMouseButton, kind: PointerDeviceKind.mouse);
      await t.pumpAndSettle();
      await t.tap(find.text(label).last);
      await t.pumpAndSettle();
    }
    await menu(0, '降序');
    await menu(1, '筛选显示');
    await t.enterText(find.byType(TextFormField), '2');
    await t.tap(find.text('确定'));
    await t.pumpAndSettle();
    await click(t, 'cell-2-1');
    await click(t, 'sheet-action-联动图');
    await click(t, 'sheet-brush');
    final plot = find.byType(SheetPlot);
    final box = t.getRect(plot);
    final startPoint = box.topLeft + const Offset(70, 82);
    final stopPoint = box.bottomRight - const Offset(40, 27);
    final gesture = await t.startGesture(startPoint);
    await gesture.moveTo(box.center);
    await t.pump();
    await t.sendKeyEvent(LogicalKeyboardKey.escape);
    await gesture.moveTo(stopPoint);
    await gesture.up();
    await t.pumpAndSettle();
    expect(t.widget<SheetPlot>(plot).rowBounds, isNull);
    await t.dragFrom(startPoint, stopPoint - startPoint);
    await t.pumpAndSettle();
    final result = t.widget<SheetPlot>(plot);
    expect(result.rowBounds, (1, 3));
    expect(result.selected, 3);
    expect(result.rowPositions![15], 1);
    expect(result.rowPositions![14], -1);
    expect(result.rowPositions![9], 2);
    expect(result.highlight, isNull);
    expect(api.drafts, isEmpty);
    expect(t.takeException(), isNull);
  });
  for (final en in [false, true]) {
    testWidgets('Sheet layout and toolbar remain reachable at high DPI · $en',
        (t) async {
      final api = _Sheets()..language = en ? 'en' : 'zh';
      await start(t, api, dark: en);
      await click(t, 'sheet-action-联动图');
      for (final size in [
        const Size(1366, 768),
        const Size(1920, 1080),
        const Size(2560, 1440)
      ]) {
        for (final scale in [1.0, 1.25, 1.5, 2.0]) {
          await t.binding.setSurfaceSize(size / scale);
          await t.pumpAndSettle();
          expect(find.byKey(const Key('sheet-action-联动图')).hitTestable(),
              findsOneWidget);
          expect(find.byKey(const Key('sheet-inspect')).hitTestable(),
              findsOneWidget);
          expect(find.byType(SheetPlot), findsOneWidget,
              reason: '$size @ $scale');
          expect(t.takeException(), isNull, reason: '$size @ $scale');
        }
      }
    });
  }
}
