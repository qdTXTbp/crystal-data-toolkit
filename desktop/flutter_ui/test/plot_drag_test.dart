import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/sheet_plot.dart';
import 'package:crystal_ui/ui/sheet_editor.dart';
import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

Rect area(WidgetTester t, {bool right = false}) {
  final box = t.getRect(find
      .descendant(
          of: find.byType(SheetPlot),
          matching: find.byWidgetPredicate(
              (w) => w is RepaintBoundary && w.child is CustomPaint))
      .last);
  return Rect.fromLTRB(box.left + 68, box.top + 10,
      box.right - (right ? 72 : 36), box.bottom - 24);
}

Future<Rect> chart(WidgetTester t, List marks, List<List> results,
    {bool reverse = false,
    bool right = false,
    bool enabled = true,
    Map limits = const {},
    ValueChanged<Map>? capture}) async {
  await t.pumpWidget(MaterialApp(
      home: Scaffold(
          body: SheetPlot(
              rows: right
                  ? const [
                      ['1', '0', '1'],
                      ['10', '5', '10'],
                      ['100', '10', '100']
                    ]
                  : [
                      for (int i = 0; i <= 10; i++) ['$i', '$i']
                    ],
              columns: [
                {
                  'role': 'X',
                  'marks': marks,
                  'limits': limits,
                  'axes': {
                    'xReverse': reverse,
                    'xLog': right,
                    'y2Log': right,
                    'y2Reverse': right
                  }
                },
                {'role': 'Y'},
                if (right) {'role': '右Y'}
              ],
              header: false,
              selected: 0,
              pick: (_) {},
              moveMarks: enabled ? results.add : null,
              capture: capture))));
  if (enabled) {
    await t.tap(find.text('拖动标注'));
    await t.pumpAndSettle();
  }
  return area(t, right: right);
}

Future<void> move(WidgetTester t, Offset point, Offset by) async {
  final gesture = await t.startGesture(point, kind: PointerDeviceKind.mouse);
  await gesture.moveBy(by);
  await t.pump();
  await gesture.up();
  await t.pumpAndSettle();
}

class MarkApi extends Api {
  MarkApi() : super('http://localhost');
  final actions = <String>[];
  Map? draft;
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    actions.add(body['action']);
    switch (body['action']) {
      case 'open':
        return <String, dynamic>{
          'sha256': 'hash',
          'rows': [
            for (int i = 0; i <= 10; i++) ['$i', '$i']
          ],
          'sheet': {
            'header': false,
            'columns': [
              {
                'role': 'X',
                'marks': [
                  {'kind': 'line', 'x': 5, 'label': 'L'}
                ]
              },
              {'role': 'Y'}
            ]
          }
        };
      case 'draft':
        draft = body;
        return {'updates': {}};
      case 'discard':
        draft = null;
        return {};
      default:
        throw StateError('unexpected request');
    }
  }
}

void main() {
  testWidgets(
      'right-side text with reverse logarithmic axes keeps label and style; cancellation never writes',
      (t) async {
    const mark = {
      'kind': 'text',
      'x': 10,
      'y': 10,
      'label': 'Note',
      'side': 'right',
      'anchor': 'center',
      'color': 3,
      'size': 11
    };
    final commits = <List>[];
    final a = await chart(t, [mark], commits, right: true, reverse: true);
    final gesture =
        await t.startGesture(a.center, kind: PointerDeviceKind.mouse);
    final delta = Offset(-a.width * .25, a.height * .25 / 1.1);
    await gesture.moveBy(delta);
    await t.pump();
    expect(find.textContaining('右 Y 31.62278'), findsOneWidget);
    expect(commits, isEmpty);
    await gesture.cancel();
    await t.pumpAndSettle();
    expect(commits, isEmpty);
    await move(t, a.center, delta);
    final moved = commits.single.single;
    expect(moved['x'], closeTo(31.6227766, 1e-5));
    expect(moved['y'], closeTo(31.6227766, 1e-5));
    expect({...moved, 'x': 10, 'y': 10}, mark);
  });
  testWidgets(
      'shade edge adjusts independently and crossing a reversed interval is rejected',
      (t) async {
    final commits = <List>[];
    final a = await chart(
        t,
        [
          {'kind': 'band', 'x': 3, 'end': 7}
        ],
        commits,
        reverse: true);
    await move(t, a.center, Offset(.1 * a.width, 0));
    expect(commits.single.single['x'], closeTo(2, 1e-7));
    expect(commits.single.single['end'], closeTo(6, 1e-7));
    final boundary = a.center + Offset(.2 * a.width, 0);
    await move(t, boundary, Offset(-.1 * a.width, 0));
    expect(commits.last.single['x'], closeTo(4, 1e-7));
    expect(commits.last.single['end'], 7);
    await move(t, boundary, Offset(-.45 * a.width, 0));
    expect(commits.length, 2);
    expect(find.textContaining('不能交叉'), findsOneWidget);
  });
  testWidgets(
      'arrow moves in original coordinates; invalid target rolls back all intermediate edits',
      (t) async {
    final commits = <List>[];
    final a = await chart(
        t,
        [
          {'kind': 'arrow', 'x': 5, 'y': 5, 'label': 'A'}
        ],
        commits);
    await move(t, a.center, Offset(.1 * a.width, -a.height / 11));
    expect(commits.single.single['x'], closeTo(6, 1e-7));
    expect(commits.single.single['y'], closeTo(6, 1e-7));
    final gesture =
        await t.startGesture(a.center, kind: PointerDeviceKind.mouse);
    await gesture.moveBy(Offset(a.width * .2, 0));
    await t.pump();
    await gesture.moveTo(a.topCenter + const Offset(0, 1));
    await t.pump();
    await gesture.up();
    await t.pumpAndSettle();
    expect(commits.length, 1);
    expect(find.textContaining('箭头超出'), findsOneWidget);
  });
  testWidgets('line cannot be moved into a break or outside the plot',
      (t) async {
    final commits = <List>[];
    final a = await chart(
        t,
        [
          {'kind': 'break', 'x': 3, 'end': 7},
          {'kind': 'line', 'x': 2}
        ],
        commits);
    final start = Offset(a.left + a.width * 2 / 6.36, a.center.dy);
    await move(t, start, a.center - start);
    expect(commits, isEmpty);
    expect(find.textContaining('断轴隐藏区间'), findsOneWidget);
    await move(t, start, Offset(-a.width, 0));
    expect(commits, isEmpty);
    await move(t, start, Offset(a.width * (4.36 - 2) / 6.36, 0));
    expect(commits.single.last['x'], closeTo(8, 1e-7));
  });
  testWidgets('inset snaps to another corner without changing its data window',
      (t) async {
    final commits = <List>[];
    const mark = {
      'kind': 'inset',
      'x': 1,
      'end': 3,
      'y': 1,
      'top': 3,
      'corner': 'tr'
    };
    final a = await chart(t, [mark], commits);
    final start = a.center + Offset(a.width * .25, -a.height * .24);
    await move(t, start, Offset(-.5 * a.width, .5 * a.height));
    expect(commits.single.single, {...mark, 'corner': 'bl'});
  });
  testWidgets(
      'panned view cannot bypass publication bounds; exit restores normal panning',
      (t) async {
    final commits = <List>[];
    Map? window;
    final a = await chart(
        t,
        [
          {'kind': 'line', 'x': 5}
        ],
        commits,
        limits: const {
          'x': [3, 7]
        },
        capture: (v) => window = v);
    await t.sendEventToBinding(PointerScrollEvent(
        position: a.center, scrollDelta: const Offset(0, 120)));
    await t.pumpAndSettle();
    await move(t, a.center, Offset(.45 * a.width, 0));
    expect(find.textContaining('出图范围'), findsOneWidget);
    expect(commits, isEmpty);
    await t.tap(find.text('退出拖动'));
    await t.pumpAndSettle();
    await t.dragFrom(a.center, Offset(.18 * a.width, 0));
    await t.pumpAndSettle();
    await t.tap(find.text('固定当前视野'));
    await t.pumpAndSettle();
    expect(window!['x'].first, lessThan(2.5));
    expect(commits, isEmpty);
  });
  testWidgets('read-only displays never expose the drag tool', (t) async {
    final commits = <List>[];
    await chart(
        t,
        [
          {'kind': 'line', 'x': 5}
        ],
        commits,
        enabled: false);
    expect(find.text('拖动标注'), findsNothing);
  });
  testWidgets(
      'one drag creates only one draft; rows stay unchanged and undo/redo restores the mark',
      (t) async {
    final api = MarkApi();
    t.view.physicalSize = const Size(1400, 1000);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.resetPhysicalSize);
    addTearDown(t.view.resetDevicePixelRatio);
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: SheetEditor(api: api, project: 'p', asset: const {
      'sha256': 'hash',
      'name': 'marks.csv',
      'id': 'a'
    }))));
    await t.pumpAndSettle();
    Future<void> tap(String label) async {
      await t.tap(find.text(label));
      await t.pumpAndSettle();
    }

    await tap('联动图');
    await tap('拖动标注');
    final a = area(t);
    await t.sendEventToBinding(PointerScrollEvent(
        position: a.center, scrollDelta: const Offset(0, -120)));
    await t.pumpAndSettle();
    await move(t, a.center, Offset(a.width * .125, 0));
    expect(api.actions, ['open', 'draft']);
    expect(api.draft!['columns'][0]['marks'].single['x'], closeTo(6, 1e-7));
    expect(api.draft!['rows'][5], ['5', '5']);
    await move(
        t, a.center + Offset(a.width * .125, 0), Offset(a.width * .125, 0));
    expect(api.draft!['columns'][0]['marks'].single['x'], closeTo(7, 1e-7));
    await tap('撤销');
    expect(api.draft!['columns'][0]['marks'].single['x'], closeTo(6, 1e-7));
    await tap('重做');
    expect(api.draft!['columns'][0]['marks'].single['x'], closeTo(7, 1e-7));
  });
}
