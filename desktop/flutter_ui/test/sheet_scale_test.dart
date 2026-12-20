import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/sheet_editor.dart';
import 'package:crystal_ui/ui/sheet_plot.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'sheet_link_test.dart' show LinkApi, readout;
import 'sheet_navigation_test.dart' show TableApi;

class _ScaleApi extends TableApi {
  Map? saved;
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (body['action'] == 'open') {
      final result = await LinkApi(false).postJson(path, body);
      return <String, dynamic>{...result, 'revision': revision};
    }
    if (body['action'] == 'save') {
      saved = body;
      return <String, dynamic>{'id': 'derived'};
    }
    return super.postJson(path, body);
  }
}

Future<void> _open(WidgetTester t, double scale, _ScaleApi api) async {
  t.view.devicePixelRatio = scale;
  t.view.physicalSize = const Size(1366, 768);
  addTearDown(t.view.resetDevicePixelRatio);
  addTearDown(t.view.resetPhysicalSize);
  await t.pumpWidget(MaterialApp(
      theme: buildTheme(Tok.light, Brightness.light),
      home: Scaffold(
          body: Builder(
              builder: (ctx) => TextButton(
                  onPressed: () => showDialog<void>(
                      context: ctx,
                      builder: (_) => SheetEditor(
                          api: api,
                          references: const [
                            {'id': 'other'}
                          ],
                          project: 'p',
                          asset: const {
                            'id': 'a',
                            'name': '透射率与温度.csv',
                            'sha256': 'hash'
                          })),
                  child: const Text('open'))))));
  await t.tap(find.text('open'));
  await t.pumpAndSettle();
}

Future<void> _submit(WidgetTester t, String value) async {
  await t.pump();
  await t.pump(const Duration(milliseconds: 450));
  await t.enterText(find.byType(TextFormField), value);
  await t.tap(find.text('确定'));
  await t.pumpAndSettle();
  await t.pump(const Duration(milliseconds: 500));
}

Finder _chart() => find.descendant(
    of: find.byType(SheetPlot),
    matching: find.byWidgetPredicate(
        (w) => w is RepaintBoundary && w.child is CustomPaint));

void main() {
  testWidgets('缩放切换保留末行与读数，紧凑工具栏可撤销重做并保存', (t) async {
    final api = _ScaleApi();
    await _open(t, 1, api);
    await t.tap(find.text('定位'));
    await _submit(t, 'D101');
    await t.tap(find.text('联动图'));
    await t.pumpAndSettle();
    t.view.devicePixelRatio = 2;
    t.view.physicalSize = const Size(1326, 636);
    await t.pumpAndSettle();
    final last = find.byKey(const ValueKey('cell-100-3'));
    expect(last.hitTestable(), findsOneWidget);
    expect(_chart().hitTestable(), findsWidgets);
    expect(find.text('跨表对照').hitTestable(), findsOneWidget);
    expect(readout(t), contains('R101C4'));
    await t.tap(last);
    await t.pump(const Duration(milliseconds: 400));
    await t.sendKeyEvent(LogicalKeyboardKey.f2);
    await _submit(t, '9999');
    expect(readout(t), contains('9999 K'));
    for (final action in ['撤销', '重做']) {
      await t.tap(find.text('更多 ▾'));
      await t.pumpAndSettle();
      await t.tap(find.text(action));
      await t.pumpAndSettle();
      expect(readout(t), contains(action == '撤销' ? '10000 K' : '9999 K'));
    }
    await t.tap(find.text('保存派生版本'));
    await t.pumpAndSettle();
    expect(api.saved!['rows'][100][3], '9999');
    expect(find.byType(SheetEditor), findsNothing);
    expect(t.takeException(), isNull);
  });

  for (final scale in [1.0, 1.25, 1.5, 1.75, 2.0]) {
    testWidgets('1366×768 · ${scale * 100}% · 编辑、定位和双轴联动图', (t) async {
      final api = _ScaleApi();
      await _open(t, scale, api);
      final first = find.byKey(const ValueKey('cell-1-1'));
      final last = find.byKey(const ValueKey('cell-100-3'));
      expect(first.hitTestable(), findsOneWidget);
      await t.tap(first);
      await t.pump(const Duration(milliseconds: 400));
      await t.pumpAndSettle();
      await t.sendKeyEvent(LogicalKeyboardKey.f2);
      await _submit(t, '11');
      expect(api.draft!['rows'][1][1], '11');
      await t.tap(find.text('定位'));
      await _submit(t, 'D101');
      expect(last.hitTestable(), findsOneWidget);
      await t.tap(find.text('联动图'));
      await t.pumpAndSettle();
      expect(_chart().hitTestable(), findsWidgets);
      expect(readout(t), contains('R101C4 · X 100 nm · 右 Y C4 10000 K'));
      expect(last.hitTestable(), findsOneWidget);
      await t.tap(find.text('联动图'));
      await t.pumpAndSettle();
      expect(find.byType(SheetPlot), findsNothing);
      expect(last.hitTestable(), findsOneWidget);
      expect(find.text('保存派生版本').hitTestable(), findsOneWidget);
      await t.tap(find.textContaining('保留草稿关闭'));
      await t.pumpAndSettle();
      expect(find.byType(SheetEditor), findsNothing);
      expect(t.takeException(), isNull);
    });
  }
}
