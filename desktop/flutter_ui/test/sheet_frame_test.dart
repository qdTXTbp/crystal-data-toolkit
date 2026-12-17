import 'dart:convert';
import 'dart:io';
import 'package:crystal_ui/ui/sheet_plot.dart';
import 'package:crystal_ui/ui/sheet_frame.dart';
import 'package:flutter/material.dart';
import 'package:flutter/gestures.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('singletons and segment boundaries use original row indices', () {
    final cases =
        jsonDecode(File('../tests/sheet_segment_cases.json').readAsStringSync())
            as List;
    expect(cases.length, 12);
    for (final c in cases) {
      final points = <int, Offset>{};
      final cut = c['gap'] != null;
      for (var i = 0; i < c['x'].length; i++) {
        final x = c['x'][i], y = c['y'][i];
        if (x == null || y == null || cut && x > 5 && x < 10) continue;
        points[i] = Offset(x.toDouble(), y.toDouble());
      }
      bool link(int i, int j) => sheetLinked(points, i, j, cut ? 5.0 : null);
      expect([
        for (final i in points.keys)
          if (link(i, i + 1)) [i, i + 1]
      ], c['links']);
      expect([
        for (final i in points.keys)
          if (!link(i, i + 1) && !link(i, i - 1)) i
      ], c['singles']);
    }
  });
  testWidgets(
      'save zoom captures two independent axis transforms including caps',
      (t) async {
    Map? captured;
    Future<void> draw(Map x, {String err = '5'}) async {
      await t.pumpWidget(MaterialApp(
          home: Scaffold(
              body: SheetPlot(
                  columns: [
            {
              'role': 'X',
              'axes': {
                'xLog': true,
                'xReverse': true,
                'y2Log': true,
                'y2Reverse': true
              },
              ...x
            },
            {'role': 'Y'},
            {'role': '误差'},
            {'role': '右Y'},
            {'role': '误差'}
          ],
                  rows: [
            ['1', '1', '0.5', '10', err],
            ['2', '2', '', '20', ''],
            ['3', '3', '0.5', '30', '5'],
            ['5', '99', '0.5', '990', '1'],
            ['10', '4', '1', '40', '10'],
            ['20', '5', '', '50', '']
          ],
                  header: false,
                  selected: 0,
                  pick: (_) {},
                  capture: (f) => captured = f))));
      await t.pumpAndSettle();
    }

    final marks = [
      {'kind': 'break', 'x': 3, 'end': 10}
    ];
    Future<void> save() async {
      await t.tap(find.text('固定当前视野'));
      await t.pumpAndSettle();
    }

    await draw({'marks': marks});
    await save();
    expect(captured!['x'], [1, 20]);
    expect(captured!['y'], [.275, 5.225]);
    expect(captured!['y2'][0], closeTo(4.45625469, 1e-7));
    expect(captured!['y2'][1], closeTo(56.1009227, 1e-6));
    final fixed = {
      'x': [.5, 15],
      'y': [0, 6],
      'y2': [1, 100]
    };
    await draw({'limits': fixed, 'marks': marks});
    await save();
    expect(captured, fixed);
    final box = t.getRect(find
        .byWidgetPredicate(
            (w) => w is RepaintBoundary && w.child is CustomPaint)
        .last);
    await t.sendEventToBinding(PointerScrollEvent(
        position: box.center, scrollDelta: const Offset(0, -120)));
    await t.pumpAndSettle();
    await save();
    expect(captured!['x'][0], greaterThan(.5));
    expect(captured!['x'][1], lessThan(15));
    expect(captured!['y2'][0], greaterThan(1));
    expect(captured!['y2'][1], lessThan(100));
    await draw({
      'marks': marks,
      'ticks': {
        'x': [5]
      }
    });
    expect(find.textContaining('没有可见'), findsOneWidget);
    await draw({
      'limits': {
        'y2': [100, 120]
      }
    });
    expect(find.textContaining('没有实测点'), findsOneWidget);
    await draw({}, err: '-1');
    expect(find.textContaining('误差需要'), findsOneWidget);
  });
  testWidgets('physical ranges validate and reset', (t) async {
    Map? saved;
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: Builder(
                builder: (c) => TextButton(
                    onPressed: () async {
                      saved = await editSheetFrame(
                          c,
                          {
                            'axes': {'xLog': true}
                          },
                          false,
                          {
                            'x': [1.0, 5.0]
                          });
                    },
                    child: const Text('edit'))))));
    Future<void> tap(String v) async {
      await t.tap(find.text(v));
      await t.pumpAndSettle();
    }

    await tap('edit');
    final f = find.byKey(const ValueKey('frame-x'));
    await t.enterText(f, '0,20');
    await tap('应用范围');
    expect(find.textContaining('对数轴须为正'), findsOneWidget);
    await t.enterText(f, '2，12');
    await tap('应用范围');
    expect(saved, {
      'x': [2, 12]
    });
    await tap('edit');
    await tap('全部自动');
    expect(saved, isEmpty);
  });
}
