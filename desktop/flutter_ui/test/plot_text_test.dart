import 'package:crystal_ui/ui/sheet_plot.dart';
import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets(
      'right click maps both ordinates, double click prefers a note over a curve',
      (tester) async {
    int? edited;
    Map<String, String>? defaults;
    String? Function(Map)? validate;
    final curves = <int>[];
    Future<void> draw(List marks) async {
      await tester.pumpWidget(MaterialApp(
          home: Scaffold(
              body: SizedBox(
                  width: 700,
                  height: 350,
                  child: SheetPlot(
                      rows: const [
                        ['1', '-5', '1'],
                        ['10', '0', '10'],
                        ['100', '5', '100']
                      ],
                      columns: [
                        {
                          'role': 'X',
                          'axes': {
                            'xReverse': true,
                            'xLog': true,
                            'y2Log': true,
                            'y2Reverse': true
                          },
                          'marks': marks
                        },
                        {'role': 'Y'},
                        {'role': '右Y'}
                      ],
                      header: false,
                      selected: 0,
                      pick: (_) {},
                      edit: curves.add,
                      editMark: (i, d, v) {
                        edited = i;
                        defaults = d;
                        validate = v;
                      })))));
    }

    final note = {
      'kind': 'text',
      'x': 10,
      'y': 10,
      'label': 'Note',
      'side': 'right'
    };
    await draw([note]);
    final plot = tester.getRect(find
        .byWidgetPredicate(
            (w) => w is RepaintBoundary && w.child is CustomPaint)
        .last);
    final area = Rect.fromLTRB(
        plot.left + 68, plot.top + 10, plot.right - 72, plot.bottom - 24);
    Future<void> secondary(Offset point) async {
      final gesture = await tester.startGesture(point,
          kind: PointerDeviceKind.mouse, buttons: kSecondaryMouseButton);
      await gesture.up();
      await tester.pumpAndSettle();
    }

    await secondary(area.center);
    expect(defaults!['kind'], 'text');
    expect(double.parse(defaults!['x']!), closeTo(10, 1e-8));
    expect(double.parse(defaults!['y']!), closeTo(0, 1e-8));
    expect(double.parse(defaults!['rightY']!), closeTo(10, 1e-8));
    expect(validate!(note), isNull);
    expect(validate!({...note, 'y': 0}), contains('对数轴'));
    expect(validate!({...note, 'side': 'left'}), contains('左 Y'));
    await tester.tapAt(area.center);
    await tester.pump(const Duration(milliseconds: 100));
    await tester.tapAt(area.center);
    await tester.pumpAndSettle();
    expect(edited, 0);
    expect(curves, isEmpty);
    defaults = null;
    await draw([
      {'kind': 'break', 'x': 2, 'end': 50}
    ]);
    await secondary(area.center);
    expect(defaults, isNull);
    await draw([
      {...note, 'y': 500}
    ]);
    expect(find.textContaining('右 Y 轴数据范围'), findsOneWidget);
  });

  testWidgets('double click edits line, band, arrow and inset labels',
      (tester) async {
    final edited = <int>[];
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: SizedBox(
                width: 700,
                height: 350,
                child: SheetPlot(
                    rows: const [
                      ['0', '0'],
                      ['1', '1'],
                      ['2', '2'],
                      ['4', '4']
                    ],
                    columns: [
                      {
                        'role': 'X',
                        'marks': [
                          {'kind': 'line', 'x': 1, 'label': 'Line'},
                          {'kind': 'band', 'x': 3, 'end': 4, 'label': 'Band'},
                          {'kind': 'arrow', 'x': 2, 'y': 2, 'label': 'Arrow'},
                          {
                            'kind': 'inset',
                            'x': 0,
                            'end': 1,
                            'y': 0,
                            'top': 1,
                            'label': 'Inset'
                          }
                        ]
                      },
                      {'role': 'Y'}
                    ],
                    header: false,
                    selected: 0,
                    pick: (_) {},
                    editMark: (i, d, v) => edited.add(i!))))));
    final plot = tester.getRect(find
        .byWidgetPredicate(
            (w) => w is RepaintBoundary && w.child is CustomPaint)
        .last);
    final area = Rect.fromLTRB(
        plot.left + 68, plot.top + 10, plot.right - 36, plot.bottom - 24);
    for (final point in [
      area.topLeft + Offset(area.width * .25, 6),
      area.topLeft + Offset(area.width * .75, 6),
      area.center + const Offset(-23, -20),
      area.topLeft + Offset(area.width * .755, area.height * .08 + 6)
    ]) {
      await tester.tapAt(point);
      await tester.pump(const Duration(milliseconds: 100));
      await tester.tapAt(point);
      await tester.pump(const Duration(milliseconds: 400));
    }
    expect(edited, [0, 1, 2, 3]);
  });

  testWidgets('direct dialog validates, switches units, edits copy and deletes',
      (tester) async {
    List marks = [];
    List? saved;
    int? index;
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: Builder(
                builder: (ctx) => TextButton(
                    onPressed: () async {
                      saved = await showDialog<List>(
                          context: ctx,
                          builder: (_) => PlotMarksDialog(
                              initial: marks,
                              hasRight: true,
                              editing: index,
                              defaults: const {
                                'kind': 'text',
                                'x': '2',
                                'y': '-1',
                                'rightY': '100',
                                'anchor': 'right'
                              },
                              validateText: (m) =>
                                  m['y'] > 200 ? '超出范围' : null));
                    },
                    child: const Text('open'))))));
    Future<void> tap(String label) async {
      await tester.tap(find.text(label).last);
      await tester.pumpAndSettle();
    }

    final y = find.byKey(const ValueKey('mark-y'));
    final label = find.byKey(const ValueKey('mark-label'));
    await tap('open');
    await tap('应用文字');
    expect(find.textContaining('可打印'), findsOneWidget);
    await tester.enterText(label, '峰位');
    await tap('左 Y 轴');
    await tap('右 Y 轴');
    expect(tester.widget<TextField>(y).controller!.text, '100');
    await tester.enterText(y, '201');
    await tap('应用文字');
    expect(find.text('超出范围'), findsOneWidget);
    await tester.enterText(y, '101');
    await tester.tap(find.byTooltip('文字颜色 5'));
    await tap('应用文字');
    expect(saved!.single, {
      'kind': 'text',
      'x': 2,
      'y': 101,
      'label': '峰位',
      'side': 'right',
      'anchor': 'right',
      'size': 9,
      'color': 4
    });
    marks = saved!;
    index = 0;
    await tap('open');
    await tester.enterText(label, '改');
    await tap('取消');
    expect(saved, isNull);
    expect(marks.single['label'], '峰位');
    await tap('open');
    await tester.enterText(label, '复核');
    await tap('应用文字');
    expect(saved!.single['label'], '复核');
    expect(marks.single['label'], '峰位');
    await tap('open');
    await tap('删除标注');
    expect(saved, isEmpty);
    expect(marks, hasLength(1));
  });
}
