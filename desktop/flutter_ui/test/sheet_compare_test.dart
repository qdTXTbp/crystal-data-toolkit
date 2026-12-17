import 'dart:async';
import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/sheet_editor.dart';
import 'package:crystal_ui/ui/sheet_plot.dart';
import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

const primary = {
  'id': 'a',
  'kind': 'table',
  'name': 'test.csv',
  'sha256': 'hash-a'
};
const fixed = {
  'id': 'b',
  'kind': 'table',
  'name': 'test.csv',
  'sha256': 'hash-b'
};
const alternate = {
  'id': 'c',
  'kind': 'table',
  'name': 'test.csv',
  'sha256': 'hash-c'
};
const tables = [alternate, fixed];

class CompareApi extends Api {
  CompareApi({this.issue = '', this.axes = const {}})
      : super('http://localhost');
  final String issue;
  final Map axes;
  final actions = <String>[];
  final gate = Completer<void>();
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    expect(path, '/api/desktop/tables');
    expect(body['project'], 'p');
    expect(body['action'], 'open');
    expect(body['paged'], true);
    final id = body['asset'];
    actions.add(id);
    final ref = id == 'b';
    final problem = ref ? issue : '';
    if (problem == 'slow') await gate.future;
    final rows = [
      [
        problem == 'quantity'
            ? '波数'
            : problem == 'generic'
                ? 'X'
                : ref
                    ? 'Raman shift (cm⁻¹)'
                    : '拉曼位移',
        'Y'
      ],
      if (!ref)
        for (int i = 1; i <= 11; i++) ['$i', '$i']
      else
        for (final i in [10, 8, 6.2, 4, 2])
          ['${problem == "disjoint" ? i + 20 : i}', '${i * 100}']
    ];
    if (problem == 'sparse') {
      for (final row in rows) row.add(row[1]);
      rows[1][1] = '';
      rows.last[1] = '';
    }
    final sheet = {
      'header': true,
      'columns': [
        {
          'role': 'X',
          'unit': problem == 'unit'
              ? 'm⁻¹'
              : problem == 'blank'
                  ? ''
                  : ref
                      ? 'cm⁻¹'
                      : 'cm-1',
          'axes': problem == 'direction' ? {'xReverse': true} : axes,
          if (problem == 'break')
            'marks': [
              {'kind': 'break', 'x': 4, 'end': 8}
            ]
        },
        {'role': 'Y', 'unit': ref ? 'K' : 'mV'},
        if (problem == 'sparse') {'role': 'Y', 'unit': 'K'}
      ]
    };
    return <String, dynamic>{
      'rows': rows,
      'sheet': sheet,
      'sha256': problem == 'hash' ? 'wrong' : 'hash-$id',
      if (problem == 'pending' || problem == 'draft')
        'draft': <String, dynamic>{
          ...sheet,
          'rows': rows,
          if (problem == 'pending') 'issues': {'1': 'error'}
        }
    };
  }
}

Future<void> open(WidgetTester t, CompareApi api) async {
  t.view.physicalSize = const Size(1340, 880);
  t.view.devicePixelRatio = 1;
  addTearDown(t.view.resetPhysicalSize);
  addTearDown(t.view.resetDevicePixelRatio);
  await t.pumpWidget(MaterialApp(
      home: Scaffold(
          body: SheetEditor(
              api: api,
              project: 'p',
              asset: primary,
              references: tables,
              pinnedSource: 'b'))));
  await t.pumpAndSettle();
  await t.tap(find.text('跨表对照'));
  if (api.issue == 'slow') {
    await t.pump();
    await t.pump(const Duration(milliseconds: 400));
  } else {
    await t.pumpAndSettle();
  }
  expect(api.actions, ['a', 'b']);
}

Finder within(Finder matching) =>
    find.descendant(of: find.byType(SheetCompareDialog), matching: matching);
Rect box(WidgetTester t, int side) => t.getRect(within(find.byWidgetPredicate(
    (w) => w is RepaintBoundary && w.child is CustomPaint)).at(side));
String line(WidgetTester t, int side, {bool reading = false}) => t
    .widget<Text>(within(find.byKey(
            Key(reading ? 'sheet-point-reading' : 'sheet-compare-window')))
        .at(side))
    .data!;
String x(WidgetTester t, int side) => line(t, side).split(' · ')[0];
String y(WidgetTester t, int side) => line(t, side).split(' · ')[1];
Future<void> toggle(WidgetTester t) async {
  await t.tap(find.text('同步 X'));
  await t.pumpAndSettle();
}

Future<void> zoom(WidgetTester t, int side) async {
  await t.sendEventToBinding(PointerScrollEvent(
      position: box(t, side).center, scrollDelta: const Offset(0, -120)));
  await t.pumpAndSettle();
}

Future<void> chooseAlternate(WidgetTester t) async {
  await t.tap(find.byType(DropdownButton<String>));
  await t.pump();
  await t.pump(const Duration(milliseconds: 400));
  await t.tap(find.text('test.csv · c').last);
  await t.pumpAndSettle();
}

void main() {
  testWidgets(
      'both plots drive zoom and pan, Y is local, unlink restores independent X',
      (t) async {
    final api = CompareApi();
    await open(t, api);
    await zoom(t, 0);
    final prior = x(t, 0), firstY = y(t, 0), secondY = y(t, 1);
    expect(prior, isNot('X 1.0 – 11.0'));
    expect(x(t, 1), 'X 2.0 – 10.0');
    await toggle(t);
    expect(x(t, 0), 'X 2.0 – 10.0');
    await zoom(t, 1);
    expect(x(t, 0), x(t, 1));
    expect(x(t, 0), isNot('X 2.0 – 10.0'));
    expect(y(t, 0), firstY);
    expect(y(t, 1), isNot(secondY));
    final saved = y(t, 1), before = x(t, 0);
    await t.dragFrom(box(t, 0).center, const Offset(60, -25));
    await t.pumpAndSettle();
    expect(x(t, 0), isNot(before));
    expect(x(t, 0), x(t, 1));
    expect(y(t, 1), saved);
    await toggle(t);
    expect(x(t, 0), prior);
    expect(x(t, 1), 'X 2.0 – 10.0');
    await toggle(t);
    await zoom(t, 0);
    await t.tap(find.text('复位双图'));
    await t.pumpAndSettle();
    expect(x(t, 0), 'X 2.0 – 10.0');
    expect(y(t, 1), secondY);
    expect(api.actions, ['a', 'b']);
  });
  testWidgets(
      'point selection uses raw X rather than row order on a draft and returns to main grid',
      (t) async {
    final api = CompareApi(issue: 'draft');
    await open(t, api);
    expect(find.textContaining('草稿快照'), findsOneWidget);
    await toggle(t);
    final chart = box(t, 0);
    await t.tapAt(chart.center + const Offset(16, -7));
    await t.pump(const Duration(milliseconds: 400));
    await t.pumpAndSettle();
    expect(line(t, 0, reading: true), contains('R7C2 · X 6 '));
    expect(line(t, 1, reading: true), contains('R4C2 · X 6.2 '));
    expect(find.textContaining('ΔX 0.200000'), findsOneWidget);
    final ref = box(t, 1);
    await t.tapAt(Offset(ref.left + 68, ref.bottom - 24));
    await t.pump(const Duration(milliseconds: 400));
    await t.pumpAndSettle();
    expect(line(t, 0, reading: true), contains('R3C2 · X 2 '));
    await t.tap(find.text('定位到主表'));
    await t.pumpAndSettle();
    expect(find.textContaining('R3C2 – R3C2'), findsOneWidget);
    expect(api.actions, ['a', 'b']);
  });
  testWidgets('matching reverse logarithmic axes share original units',
      (t) async {
    await open(t, CompareApi(axes: {'xLog': true, 'xReverse': true}));
    await toggle(t);
    expect(x(t, 0), 'X 2.0 – 10.0');
    await zoom(t, 1);
    expect(x(t, 0), x(t, 1));
    expect(x(t, 0), isNot('X 2.0 – 10.0'));
  });
  testWidgets(
      'no extrapolation into a wider sibling range; switching references releases sync',
      (t) async {
    await open(t, CompareApi(issue: 'sparse'));
    await toggle(t);
    final chart = box(t, 0);
    await t.tapAt(Offset(chart.left + 68, chart.bottom - 24));
    await t.pump(const Duration(milliseconds: 400));
    await t.pumpAndSettle();
    expect(find.textContaining('没有可匹配的实测点'), findsOneWidget);
    expect(line(t, 1, reading: true), '请选择数据行');
    await chooseAlternate(t);
    expect(x(t, 0), 'X 1.0 – 11.0');
    expect(
        t.widget<FilterChip>(within(find.byType(FilterChip))).selected, false);
  });
  testWidgets('stacking charts retains the linked view when a window narrows',
      (t) async {
    await open(t, CompareApi());
    await toggle(t);
    await zoom(t, 1);
    final initial = x(t, 0);
    t.view.physicalSize = const Size(720, 800);
    await t.pumpAndSettle();
    expect(box(t, 0).bottom, lessThan(box(t, 1).top));
    expect(x(t, 1), initial);
    await zoom(t, 0);
    expect(x(t, 0), x(t, 1));
  });
  for (final failure in {
    'quantity': '物理量缺失或不一致',
    'generic': '物理量缺失或不一致',
    'unit': '单位缺失或不一致',
    'blank': '单位缺失或不一致',
    'disjoint': '没有足够的 X 重叠范围',
    'direction': '刻度或方向不同',
    'break': '断轴不参与同步',
    'hash': '原件校验不一致',
    'pending': '坐标或误差待重算'
  }.entries) {
    testWidgets('reject ${failure.key} before linking', (t) async {
      await open(t, CompareApi(issue: failure.key));
      expect(find.textContaining(failure.value), findsOneWidget);
      expect(t.widget<FilterChip>(within(find.byType(FilterChip))).onSelected,
          isNull);
    });
  }
  testWidgets('delayed fixed reference cannot replace subsequent selection',
      (t) async {
    final api = CompareApi(issue: 'slow');
    await open(t, api);
    await chooseAlternate(t);
    expect(x(t, 1), 'X 1.0 – 11.0');
    api.gate.complete();
    await t.pumpAndSettle();
    expect(x(t, 1), 'X 1.0 – 11.0');
    expect(api.actions, ['a', 'b', 'c']);
  });
}
