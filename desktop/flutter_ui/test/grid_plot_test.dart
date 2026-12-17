import 'package:crystal_ui/ui/grid_plot.dart';
import 'package:crystal_ui/ui/sheet_plot.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets('saved grid view options are editable', (tester) async {
    Map? result;
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: Builder(
                builder: (ctx) => TextButton(
                    onPressed: () async {
                      result = await showDialog<Map<String, dynamic>>(
                          context: ctx,
                          builder: (_) => const GridPlotDialog(previous: {
                                'mode': 'surface',
                                'azimuth': 15,
                                'palette': 'magma'
                              }));
                    },
                    child: const Text('open'))))));
    Future<void> tap(String label) async {
      await tester.tap(find.text(label));
      await tester.pumpAndSettle();
    }

    await tap('open');
    expect(find.textContaining('方位角'), findsOneWidget);
    await tap('三维瀑布图');
    await tap('反向 Y');
    await tap('生成网格图');
    expect(result!['mode'], 'waterfall');
    expect(result!['azimuth'], 15);
    expect(result!['palette'], 'magma');
    expect(result!['yReverse'], true);
  });
  testWidgets('no fabricated value for a missing grid sample', (tester) async {
    await tester.pumpWidget(const MaterialApp(
        home: Scaffold(
            body: GridReadout(grid: {
      'x': [1, 2],
      'y': [1, 3],
      'matrix': [
        [null, 3],
        [2, 4]
      ],
      'labels': ['nm', 'K', 'signal'],
      'mode': 'heatmap',
      'missing': 1,
      'minimum': 2,
      'maximum': 4
    }))));
    await tester.tap(find.textContaining('查看测点'));
    await tester.pumpAndSettle();
    expect(
        find.textContaining('signal = 缺测', findRichText: true), findsOneWidget);
    await tester.tap(find.byIcon(Icons.chevron_right).first);
    await tester.pumpAndSettle();
    expect(
        find.textContaining('signal = 3', findRichText: true), findsOneWidget);
  });
  testWidgets('dash and manual ticks retain point selection and axis editor',
      (tester) async {
    bool edited = false;
    int? picked, curve;
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: SizedBox(
                width: 700,
                height: 320,
                child: SheetPlot(
                    rows: const [
                      ['1', '1'],
                      ['2', '2'],
                      ['3', '3']
                    ],
                    columns: const [
                      {
                        'role': 'X',
                        'ticks': {
                          'x': [1, 2, 3],
                          'y': [1, 3]
                        }
                      },
                      {
                        'role': 'Y',
                        'dash': 'dashdot',
                        'markers': true,
                        'marker': 'triangle',
                        'opacity': .5
                      }
                    ],
                    header: false,
                    selected: 0,
                    pick: (i) => picked = i,
                    edit: (i) => curve = i,
                    editAxes: () => edited = true)))));
    expect(find.textContaining('┄ C2'), findsOneWidget);
    await tester.tapAt(const Offset(366, 170));
    await tester.pump(const Duration(milliseconds: 400));
    expect(picked, 1);
    await tester.tapAt(const Offset(25, 155));
    await tester.pump(const Duration(milliseconds: 65));
    await tester.tapAt(const Offset(25, 155));
    await tester.pumpAndSettle();
    expect(edited, true);
    final plot = tester.getRect(find
        .byWidgetPredicate(
            (w) => w is RepaintBoundary && w.child is CustomPaint)
        .last);
    final center = plot.center + const Offset(16, -7);
    await tester.tapAt(center);
    await tester.pump(const Duration(milliseconds: 65));
    await tester.tapAt(center);
    await tester.pumpAndSettle();
    expect(curve, 1);
  });
}
