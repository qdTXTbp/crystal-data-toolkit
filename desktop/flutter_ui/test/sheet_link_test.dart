import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/sheet_editor.dart';
import 'package:crystal_ui/ui/sheet_plot.dart';
import 'package:flutter/material.dart';
import 'package:flutter/gestures.dart';
import 'package:flutter_test/flutter_test.dart';

class LinkApi extends Api {
  LinkApi(this.pending) : super('http://localhost');
  final bool pending;
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (body['action'] != 'open') throw StateError('navigation must not write');
    const cols = [
      {'role': 'X', 'unit': 'nm'},
      {'role': 'Y', 'unit': 'mV'},
      {'role': '误差'},
      {'role': '右Y', 'unit': 'K'},
      {'role': '误差'}
    ];
    final rows = [
      ['x', 'a', 'da', 'b', 'db'],
      ['1', '10', '1', '100.123', '0.456'],
      ['2', '20', '2', '200.234', '0.567'],
      ['3', '30', '3', '300.345', '0.678'],
      for (int i = 4; i <= 100; i++)
        ['$i', '${101 - i}', '0', '${100 * i}', '0']
    ];
    const sheet = {'columns': cols, 'header': true};
    return <String, dynamic>{
      'sha256': 'hash',
      'rows': rows,
      'sheet': sheet,
      if (pending)
        'draft': <String, dynamic>{
          ...sheet,
          'rows': rows,
          'issues': {'3': '待重算'}
        }
    };
  }
}

String readout(WidgetTester t) =>
    t.widget<Text>(find.byKey(const Key('sheet-point-reading'))).data!;

Future<void> editor(WidgetTester t, {bool pending = false}) async {
  t.view.physicalSize = const Size(1450, 1000);
  t.view.devicePixelRatio = 1;
  addTearDown(t.view.resetPhysicalSize);
  addTearDown(t.view.resetDevicePixelRatio);
  await t.pumpWidget(MaterialApp(
      home: Scaffold(
          body: SheetEditor(
              api: LinkApi(pending),
              project: 'p',
              asset: const {'id': 'a', 'name': 'test', 'sha256': 'hash'}))));
  await t.pumpAndSettle();
  await t.tap(find.text('联动图'));
  await t.pumpAndSettle();
}

void main() {
  testWidgets(
      'selection follows the last cell, legend selects a column or opens style',
      (t) async {
    await editor(t);
    await t.tap(find.text('定位'));
    await t.pump();
    await t.pump(const Duration(milliseconds: 400));
    await t.enterText(find.byType(TextFormField), 'B2:E3');
    await t.tap(find.text('确定'));
    await t.pumpAndSettle();
    expect(readout(t), 'R3C5 · X 2 nm · 右 Y C4 200.234 K · 误差 0.567');
    await t.tap(find.byKey(const ValueKey('sheet-legend-1')));
    await t.pump(const Duration(milliseconds: 400));
    await t.pumpAndSettle();
    expect(readout(t), 'R3C2 · X 2 nm · 左 Y C2 20 mV · 误差 2');
    final right = find.byKey(const ValueKey('sheet-legend-3'));
    await t.tap(right);
    await t.pump(const Duration(milliseconds: 80));
    await t.tap(right);
    await t.pump();
    await t.pump(const Duration(milliseconds: 400));
    expect(find.text('C4 曲线属性'), findsOneWidget);
  });

  testWidgets('clicking an original point reveals its offscreen grid row',
      (t) async {
    await editor(t);
    final cell = find.byKey(const ValueKey('cell-100-3'));
    expect(cell, findsNothing);
    final box = t.getRect(find
        .descendant(
            of: find.byType(SheetPlot),
            matching: find.byWidgetPredicate(
                (w) => w is RepaintBoundary && w.child is CustomPaint))
        .last);
    await t.tapAt(
        Offset(box.right - 72, box.top + 10 + (box.height - 34) * .05 / 1.1));
    await t.pump(const Duration(milliseconds: 400));
    await t.pumpAndSettle();
    expect(readout(t), contains('R101C4 · X 100 nm · 右 Y C4 10000 K'));
    expect(cell.hitTestable(), findsOneWidget);
  });

  testWidgets('a pending plotted column never exposes a stale point',
      (t) async {
    await editor(t, pending: true);
    expect(find.text('坐标或误差列待重算，联动图暂不可用。'), findsOneWidget);
    expect(find.byType(SheetPlot), findsNothing);
  });

  testWidgets('hidden and absent points are distinct on a reversed log axis',
      (t) async {
    Future<String> draw(int i, int j) async {
      await t.pumpWidget(MaterialApp(
          home: Scaffold(
              body: SheetPlot(columns: const [
        {
          'role': 'X',
          'unit': 'nm',
          'axes': {'xLog': true, 'xReverse': true, 'y2Log': true},
          'marks': [
            {'kind': 'break', 'x': 3, 'end': 10}
          ],
          'limits': {
            'x': [1, 15],
            'y': [0, 10],
            'y2': [1, 200]
          }
        },
        {'role': 'Y'},
        {'role': '右Y', 'unit': 'K'},
        {'role': '误差'},
        {'role': '备注'}
      ], rows: const [
        ['x', 'a', 'b', 'db', 'label'],
        ['1', '1', '100.500', '0.04', ''],
        ['2', '2', '', '', ''],
        ['3', '3', '30', '', ''],
        ['5', '4', '40', '', ''],
        ['10', '5', '50', '', ''],
        ['20', '6', '60', '', '']
      ], header: true, selected: i, selectedColumn: j, pick: (_) {}))));
      return readout(t);
    }

    expect(await draw(1, 3), 'R2C4 · X 1 nm · 右 Y C3 100.500 K · 误差 0.04');
    expect(await draw(0, 1), contains('表头'));
    expect(await draw(2, 2), contains('无有效点'));
    expect(await draw(4, 1), contains('断轴隐藏'));
    expect(await draw(6, 1), contains('固定出图范围外'));
    expect(await draw(3, 4), contains('请选择 X'));
  });

  testWidgets(
      'zoom follows a new cell and overlapping points favor the selected series',
      (t) async {
    Map? captured;
    int? picked, column;
    final rows = [
      for (int i = 1; i <= 10; i++) ['$i', '$i', '${i * 10}', '0']
    ];
    Future<void> draw(int i) async {
      await t.pumpWidget(MaterialApp(
          home: Scaffold(
              body: SheetPlot(
                  rows: rows,
                  columns: const [
                    {'role': 'X'},
                    {'role': 'Y'},
                    {'role': '右Y'},
                    {'role': '误差'}
                  ],
                  header: false,
                  selected: i,
                  selectedColumn: 3,
                  pick: (v) => picked = v,
                  pickColumn: (v) => column = v,
                  capture: (v) => captured = v))));
      await t.pumpAndSettle();
    }

    Future<List> save() async {
      await t.tap(find.text('固定当前视野'));
      await t.pumpAndSettle();
      return captured!['x'];
    }

    await draw(4);
    final box = t.getRect(find
        .byWidgetPredicate(
            (w) => w is RepaintBoundary && w.child is CustomPaint)
        .last);
    await t.sendEventToBinding(PointerScrollEvent(
        position: box.center, scrollDelta: const Offset(0, -120)));
    await t.pumpAndSettle();
    final before = await save();
    expect(before[1], lessThan(10));
    await draw(9);
    final after = await save();
    expect(after[1], closeTo(10, 1e-7));
    expect(after[1] - after[0], closeTo(before[1] - before[0], 1e-7));
    expect(readout(t), isNot(contains('视野外')));
    await t.tapAt(Offset(box.right - 73, box.top + 11));
    await t.pump(const Duration(milliseconds: 400));
    expect([picked, column], [9, 2]);
  });
}
