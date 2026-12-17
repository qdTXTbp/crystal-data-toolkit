import 'package:crystal_ui/ui/sheet_plot.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets('break skips hidden rows and zoom picks physical samples',
      (tester) async {
    int? row;
    Future<void> draw(List marks) async {
      await tester.pumpWidget(MaterialApp(
          home: Scaffold(
              body: SizedBox(
                  width: 700,
                  height: 350,
                  child: SheetPlot(rows: [
                    for (int i = 1; i <= 9; i++) ['$i', '$i']
                  ], columns: [
                    {
                      'role': 'X',
                      'marks': marks,
                      'axes': {'xReverse': true, 'yReverse': true}
                    },
                    {'role': 'Y'}
                  ], header: false, selected: 0, pick: (i) => row = i)))));
    }

    final cut = {'kind': 'break', 'x': 3, 'end': 7};
    await draw([
      cut,
      {'kind': 'inset', 'x': 1, 'end': 3, 'y': 1, 'top': 3},
      {'kind': 'arrow', 'x': 2, 'y': 2, 'label': 'A'},
      {'kind': 'line', 'x': 8},
      {'kind': 'band', 'x': 1, 'end': 2}
    ]);
    expect(find.textContaining('断轴'), findsOneWidget);
    final plot = tester.getRect(find
        .byWidgetPredicate(
            (w) => w is RepaintBoundary && w.child is CustomPaint)
        .last);
    final area = Rect.fromLTRB(
        plot.left + 68, plot.top + 10, plot.right - 36, plot.bottom - 24);
    await tester.tapAt(area.center);
    await tester.pump(const Duration(milliseconds: 400));
    expect(row, isNull);
    await tester.tapAt(
        Offset(area.left + area.width * .755, area.top + area.height * .26));
    await tester.pump(const Duration(milliseconds: 400));
    expect(row, 1);
    await tester.tapAt(Offset(area.left + 1, area.bottom - 5));
    await tester.pump(const Duration(milliseconds: 400));
    expect(row, 8);
    await draw([
      cut,
      {'kind': 'line', 'x': 4}
    ]);
    expect(find.textContaining('不能落入'), findsOneWidget);
    await draw([
      {'kind': 'inset', 'x': 1, 'end': 4, 'y': 8, 'top': 9}
    ]);
    expect(find.textContaining('两个不同'), findsOneWidget);
  });

  testWidgets('mark list edits a copy and rejects duplicate breaks',
      (tester) async {
    List? result;
    final original = [
      {'kind': 'break', 'x': 3, 'end': 5}
    ];
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: Builder(
                builder: (ctx) => TextButton(
                    onPressed: () async {
                      result = await showDialog<List>(
                          context: ctx,
                          builder: (_) => PlotMarksDialog(
                              initial: original,
                              defaults: const {'x': '1', 'end': '2'}));
                    },
                    child: const Text('open'))))));
    Future<void> tap(String text) async {
      await tester.tap(find.text(text));
      await tester.pumpAndSettle();
    }

    await tap('open');
    await tap('X 断轴');
    await tap('加入列表');
    expect(find.textContaining('只能有一个'), findsOneWidget);
    await tap('阴影区域');
    await tap('加入列表');
    await tap('应用列表（2）');
    expect(result!.last['kind'], 'band');
    expect(original.length, 1);
  });
}
