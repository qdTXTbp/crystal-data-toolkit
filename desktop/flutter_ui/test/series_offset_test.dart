import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/sheet_editor.dart';
import 'package:crystal_ui/ui/sheet_plot.dart';
import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

const rows = [
  ['nm', 'A', 'err', 'B'],
  ['1', '10.00', '1', '9'],
  ['2', '20', '2', '7'],
  ['3', '30', '3', '8'],
];
const columns = [
  {'role': 'X'},
  {'role': 'Y', 'unit': 'mV', 'yOffset': 12.5},
  {'role': '误差'},
  {'role': '右Y', 'unit': 'K', 'yOffset': -2.0},
];

class _Api extends Api {
  _Api() : super('http://localhost');
  final drafts = <Map>[];
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (body['action'] == 'open')
      return <String, dynamic>{
        'sha256': 'hash',
        'rows': rows,
        'sheet': {'header': true, 'columns': columns}
      };
    if (body['action'] == 'draft') drafts.add(body);
    return <String, dynamic>{};
  }
}

Future<void> edit(WidgetTester t, String value) async {
  final target = find.byKey(const Key('sheet-legend-1'));
  await t.tap(target);
  await t.pump(const Duration(milliseconds: 80));
  await t.tap(target);
  await t.pump();
  await t.pump(const Duration(milliseconds: 450));
  await t.enterText(find.byKey(const Key('series-y-offset')), value);
  await t.tap(find.text('应用'));
  await t.pump();
  await t.pump(const Duration(milliseconds: 450));
}

void main() {
  testWidgets('双轴偏移先于误差范围，点读原值与显示值，滚轮缩放不修改行号', (t) async {
    Map? frame;
    int? row, col;
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: SheetPlot(
                rows: rows,
                columns: columns,
                header: true,
                selected: 1,
                selectedColumn: 2,
                pick: (i) => row = i,
                pickColumn: (j) => col = j,
                capture: (v) => frame = v))));
    await t.pump();
    await t.pump(const Duration(milliseconds: 450));
    expect(find.textContaining('A [ΔY=+12.5]'), findsOneWidget);
    expect(find.textContaining('B [ΔY=-2]'), findsOneWidget);
    expect(
        find.textContaining('原值 10.00 mV · 显示 22.5 mV · 误差 1'), findsOneWidget);
    Future<void> save() async {
      await t.tap(find.text('固定当前视野'));
      await t.pump();
      await t.pump(const Duration(milliseconds: 450));
    }

    await save();
    expect(frame!['y'], [20.3, 46.7]);
    expect(frame!['y2'], [4.9, 7.1]);
    final box = t.getRect(find
        .descendant(
            of: find.byType(SheetPlot),
            matching: find.byWidgetPredicate(
                (w) => w is RepaintBoundary && w.child is CustomPaint))
        .last);
    final center = Offset(box.center.dx - 2, box.center.dy - 7);
    await t.sendEventToBinding(PointerScrollEvent(
        position: center, scrollDelta: const Offset(0, -120)));
    await t.pump();
    await t.pump(const Duration(milliseconds: 450));
    await save();
    expect(frame!['y'][0], greaterThan(20.3));
    expect(frame!['y2'][1], lessThan(7.1));
    await t.tapAt(center + Offset(0, (box.height - 34) / 21.12));
    await t.pump(const Duration(milliseconds: 400));
    await t.pump();
    await t.pump(const Duration(milliseconds: 450));
    expect((row, col), (2, 1));
  });
  testWidgets('对数轴用偏移后的中心值与误差下界，拒绝无效值和溢出', (t) async {
    Future<void> plot(Object shift,
        {String raw = '-1', String error = '1'}) async {
      await t.pumpWidget(MaterialApp(
          home: Scaffold(
              body: SheetPlot(rows: [
        ['1', raw, error],
        ['2', '2', '0']
      ], columns: [
        {
          'role': 'X',
          'axes': {'yLog': true}
        },
        {'role': 'Y', 'yOffset': shift},
        {'role': '误差'}
      ], header: false, selected: 0, selectedColumn: 1, pick: (_) {}))));
      await t.pump();
      await t.pump(const Duration(milliseconds: 450));
    }

    await plot(3.0);
    expect(find.textContaining('原值 -1 · 显示 2'), findsOneWidget);
    await plot(2.0);
    expect(find.textContaining('误差下界非正'), findsOneWidget);
    await plot(1.0);
    expect(find.textContaining('含非正数'), findsOneWidget);
    for (final invalid in ['12', double.infinity, double.nan]) {
      await plot(invalid);
      expect(find.textContaining('必须是有限数'), findsOneWidget);
    }
    await plot(1e308, raw: '1e308');
    expect(find.textContaining('超出有限范围'), findsOneWidget);
    await plot(1e308, raw: '1', error: '1e308');
    expect(find.textContaining('误差棒超出有限范围'), findsOneWidget);
  });
  testWidgets('图例显示名独立于表头和偏移，可重做、清空和随角色移除', (t) async {
    t.view.physicalSize = const Size(1450, 1000);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.resetPhysicalSize);
    addTearDown(t.view.resetDevicePixelRatio);
    final api = _Api();
    addTearDown(api.close);
    await t.pumpWidget(MaterialApp(home: Scaffold(body: SheetEditor(
        api: api, project: 'p',
        asset: const {'id': 'a', 'name': 'test', 'sha256': 'hash'}))));
    await t.pumpAndSettle();
    Future<void> tap(String label) async {
      final button = find.text(label).last;
      await t.ensureVisible(button);
      await t.tap(button);
      await t.pump();
      await t.pump(const Duration(milliseconds: 450));
    }

    final input = find.byKey(const Key('series-legend-name'));
    Future<void> openLegend() async {
      final item = find.byKey(const Key('sheet-legend-1'));
      await t.tap(item);
      await t.pump(const Duration(milliseconds: 80));
      await t.tap(item);
      await t.pump();
      await t.pump(const Duration(milliseconds: 450));
    }

    await tap('联动图');
    await openLegend();
    await t.enterText(input, '_hidden');
    await tap('应用');
    expect(find.textContaining('不能以下划线开头'), findsOneWidget);
    expect(api.drafts, isEmpty);
    await t.enterText(input, '  红宝石 A  ');
    await tap('应用');
    expect(api.drafts.last['columns'][1]['legendName'], '红宝石 A');
    expect(find.textContaining('左 · 红宝石 A [ΔY=+12.5]'), findsOneWidget);
    await tap('撤销');
    expect(find.textContaining('左 · C2 A [ΔY=+12.5]'), findsOneWidget);
    await tap('重做');
    await openLegend();
    expect(t.widget<TextFormField>(input).initialValue, '红宝石 A');
    await t.enterText(input, '');
    await tap('应用');
    expect(api.drafts.last['columns'][1].containsKey('legendName'), isFalse);
    await tap('撤销');
    await tap('列角色 ▾');
    await tap('普通');
    expect(api.drafts.last['columns'][1].containsKey('legendName'), isFalse);
    for (final draft in api.drafts) {
      expect(draft['rows'], rows);
      expect(draft['columns'][1]['unit'], 'mV');
    }
  });

  testWidgets('双击图例编辑偏移，拒绝非有限数，零不发送，撤销和更改列角色不改原表', (t) async {
    t.view.physicalSize = const Size(1450, 1000);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.resetPhysicalSize);
    addTearDown(t.view.resetDevicePixelRatio);
    final api = _Api();
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: SheetEditor(
                api: api,
                project: 'p',
                asset: const {'id': 'a', 'name': 'test', 'sha256': 'hash'}))));
    await t.pump();
    await t.pump(const Duration(milliseconds: 450));
    Future<void> tap(String label) async {
      await t.tap(find.text(label).last);
      await t.pump();
      await t.pump(const Duration(milliseconds: 450));
    }

    await tap('联动图');
    await edit(t, '1e999');
    expect(api.drafts, isEmpty);
    expect(find.textContaining('请输入有限数'), findsOneWidget);
    await t.enterText(find.byKey(const Key('series-y-offset')), '-2');
    await tap('应用');
    expect(api.drafts.last['columns'][1]['yOffset'], -2.0);
    await edit(t, '0');
    expect(api.drafts.last['columns'][1].containsKey('yOffset'), false);
    await tap('撤销');
    expect(api.drafts.last['columns'][1]['yOffset'], -2.0);
    await tap('列角色 ▾');
    await tap('普通');
    expect(api.drafts.last['columns'][1].containsKey('yOffset'), false);
    for (final d in api.drafts) {
      expect(d['rows'], rows);
      expect(d['columns'][3]['yOffset'], -2.0);
    }
  });
}
