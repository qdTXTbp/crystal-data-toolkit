import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:crystal_ui/ui/projects.dart';
import 'sample_browser_test.dart' show SampleApi;
import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/sheet_editor.dart';
import 'package:crystal_ui/ui/documents.dart';
import 'package:crystal_ui/ui/sheet_plot.dart';

class SheetApi extends Api {
  SheetApi() : super('http://localhost');
  Map? saved;
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (body['action'] == 'draft' || body['action'] == 'discard') return {};
    if (body['action'] == 'save') {
      saved = body;
      return {'id': 'new'};
    }
    return {
      'sha256': 'abc',
      'rows': List.generate(100000, (i) => ['A$i', 'B$i'])
    };
  }
}

class SessionApi extends SampleApi {
  final ids = List.generate(12, (i) => 'a${i.toString().padLeft(2, '0')}');
  late Map session = {
    'tabs': [
      for (final (i, id) in ids.indexed)
        {
          'asset': id,
          'result': i % 3 == 0 ? null : 'r$id',
          'view': ['source', 'plot', 'table'][i % 3],
        }
    ],
    'active': ids.first,
    'pinned': 'r${ids[2]}',
    'hideTree': true,
  };
  @override
  Map<String, dynamic> record(String a) {
    final result = super.record(a);
    result['data']['rows'] = [
      {'point': 'row-$a'}
    ];
    return result;
  }

  @override
  Future<dynamic> getJson(String path) async {
    if (path.contains('/result?')) {
      final result = Uri.parse(path).queryParameters['result']!;
      return record(result.substring(1));
    }
    if (path.contains('/project?id=')) {
      final project = await super.getJson(path);
      project['assets'] = [
        for (final a in ids)
          <String, dynamic>{
            ...project['assets'].first,
            'id': a,
            'metadata': {
              'conditions': {'point': a, 'run': '01'},
              'axis': 'cm⁻¹',
              'channels': ['Y']
            }
          }
      ];
      project['results'] = ids.map(record).toList();
      project['documents'] = session;
      return project;
    }
    return super.getJson(path);
  }

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (path.endsWith('/documents')) {
      session = body['state'];
      return {};
    }
    return super.postJson(path, body);
  }
}

void main() {
  test('spectrum channels cannot mutate queued sessions or neighboring tabs',
      () {
    final state = DocumentLayout();
    final channels = [1];
    final view = {'compare': channels, 'target': 1};
    final a = OpenDocument('same', null, 'source', spectrum: view);
    final b = OpenDocument('same', 'r', 'source', spectrum: view);
    state.open(a);
    state.open(b);
    final queued = state.snapshot();
    channels.add(2);
    a.spectrum = {
      'compare': [3]
    };
    expect(b.spectrum!['compare'], [1]);
    expect(DocumentLayout(queued).tabs.first.spectrum!['compare'], [1]);
  });

  testWidgets(
      '12 identical file names retain source, result, pin and tab order after restart',
      (t) async {
    await t.binding.setSurfaceSize(const Size(1700, 1450));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = SessionApi();
    Future<void> start() async {
      await t.pumpWidget(
          MaterialApp(home: Scaffold(body: ProjectsDialog(api: api))));
      await t.pumpAndSettle();
    }

    Future<void> ctrl(LogicalKeyboardKey key, {bool shift = false}) async {
      await t.sendKeyDownEvent(LogicalKeyboardKey.controlLeft);
      if (shift) await t.sendKeyDownEvent(LogicalKeyboardKey.shiftLeft);
      await t.sendKeyEvent(key);
      if (shift) await t.sendKeyUpEvent(LogicalKeyboardKey.shiftLeft);
      await t.sendKeyUpEvent(LogicalKeyboardKey.controlLeft);
      await t.pumpAndSettle();
    }

    await start();
    final order = DocumentLayout(api.session).tabs.map((d) => d.id).toList();
    for (final (i, id) in api.ids.indexed) {
      if (i > 0) await ctrl(LogicalKeyboardKey.tab);
      final bar = t.widget<DocumentBar>(find.byType(DocumentBar));
      expect(bar.layout.active, order[i]);
      expect(bar.label(bar.layout.tabs[i]),
          startsWith('#${i + 1} · $id · same.csv'));
      expect(t.widget<Text>(find.byKey(const Key('sample-context'))).data,
          contains('测点 $id'));
      final content = ['source-$id', 'result-$id', 'row-$id'][i % 3];
      expect(find.text(content), findsOneWidget, reason: 'document $id');
      expect(
          find.byType(ReferencePane), i == 2 ? findsNothing : findsOneWidget);
      expect(find.text('row-a02'), findsOneWidget);
    }
    for (int i = 0; i < 6; i++) {
      await ctrl(LogicalKeyboardKey.tab, shift: true);
    }
    await ctrl(LogicalKeyboardKey.keyW);
    expect(api.session['closed'].single['closedAt'], 5);
    await t.pumpWidget(const SizedBox());
    await start();
    await ctrl(LogicalKeyboardKey.keyT, shift: true);
    final restored = DocumentLayout(api.session);
    expect(restored.tabs.map((doc) => doc.id), order);
    expect(restored.active, order[5]);
    expect(restored.pinned, order[2]);
    expect(restored.closed, isEmpty);
    expect(find.text('row-a05'), findsOneWidget);
    expect(find.text('row-a02'), findsOneWidget);
    expect(restored.tabs.any((d) => d.closedAt != null), false);
  });
  testWidgets(
      'independent right log axis includes error range and reverse pick',
      (tester) async {
    int? column, row;
    Future<void> draw(String sigma) async {
      await tester.pumpWidget(MaterialApp(
          home: Scaffold(
              body: SizedBox(
                  width: 700,
                  height: 320,
                  child: SheetPlot(
                      rows: [
                        ['400', '-2', '300', '1'],
                        ['410', '0', '310', sigma],
                        ['420', '3', '320', '1']
                      ],
                      columns: const [
                        {
                          'role': 'X',
                          'unit': 'nm',
                          'axes': {'y2Log': true, 'y2Reverse': true}
                        },
                        {'role': 'Y', 'unit': 'mV'},
                        {'role': '右Y', 'unit': 'K'},
                        {'role': '误差', 'unit': 'K'}
                      ],
                      header: false,
                      selected: 0,
                      pick: (i) => row = i,
                      pickColumn: (i) => column = i)))));
    }

    await draw('2');
    expect(find.textContaining('右 Y · K'), findsOneWidget);
    expect(find.textContaining('右 · C3'), findsOneWidget);
    await tester.tapAt(const Offset(68, 90));
    await tester.pump(const Duration(milliseconds: 400));
    expect(column, 2);
    expect(row, 0);
    await draw('310');
    expect(find.textContaining('误差下界非正'), findsOneWidget);
  });
  testWidgets('multiple curves, matching uncertainty and unit validation',
      (tester) async {
    int? picked;
    Future<void> draw(String unit, String error) async {
      await tester.pumpWidget(MaterialApp(
          home: Scaffold(
              body: SizedBox(
                  width: 700,
                  height: 320,
                  child: SheetPlot(
                      rows: [
                        ['1', '10', '1', '0'],
                        ['2', '10', error, '0'],
                        ['3', '10', '1', '0']
                      ],
                      columns: [
                        {'role': 'X'},
                        {'role': 'Y', 'unit': 'mV'},
                        {'role': '误差', 'unit': 'mV'},
                        {'role': 'Y', 'unit': unit}
                      ],
                      header: false,
                      selected: 0,
                      pick: (_) {},
                      pickColumn: (j) => picked = j)))));
    }

    await draw('mV', '1');
    expect(find.textContaining('━ C4'), findsOneWidget);
    await tester.tapAt(const Offset(366, 264));
    await tester.pump(const Duration(milliseconds: 400));
    expect(picked, 3);
    await draw('V', '1');
    expect(find.textContaining('单位不一致'), findsOneWidget);
    await draw('mV', '-1');
    expect(find.textContaining('非负有限数'), findsOneWidget);
  });
  testWidgets('plot maps a point to its original row across a missing value',
      (tester) async {
    int? selected;
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: SizedBox(
                width: 700,
                height: 300,
                child: SheetPlot(rows: const [
                  ['x', 'y'],
                  ['1', '1'],
                  ['2', ''],
                  ['3', '3'],
                  ['5', '5']
                ], columns: const [
                  {'role': 'X', 'unit': 'mm'},
                  {'role': 'Y', 'unit': 'a.u.'}
                ], header: true, selected: 1, pick: (i) => selected = i)))));
    expect(find.textContaining('跳过 1 行'), findsOneWidget);
    await tester.tapAt(const Offset(366, 155));
    await tester.pump(const Duration(milliseconds: 400));
    await tester.pumpAndSettle();
    expect(selected, 3);
  });
  test('ten open documents retain different views and pinned source', () {
    final layout = DocumentLayout();
    for (int i = 0; i < 10; i++) {
      layout.open(OpenDocument('a$i', 'r$i', i.isEven ? 'plot' : 'table'));
    }
    layout.pinned = 'r1';
    final recovered = DocumentLayout(layout.snapshot());
    for (final tab in recovered.tabs) {
      recovered.open(tab);
      expect(recovered.active, tab.id);
      expect(
          tab.view, int.parse(tab.id.substring(1)).isEven ? 'plot' : 'table');
    }
    recovered.close(recovered.tabs.last);
    expect(recovered.active, 'r8');
    recovered.open(recovered.closed.last);
    expect(recovered.active, 'r9');
    expect(recovered.pinned, 'r1');
    expect(recovered.tabs.length, 10);
  });
  testWidgets(
      'reorder and restore after restart, cycle tabs without stealing text input',
      (tester) async {
    var model = DocumentLayout();
    for (int i = 0; i < 10; i++) {
      model.open(OpenDocument('a$i', 'r$i', 'plot'));
    }
    model.close(model.tabs.last);
    model = DocumentLayout(model.snapshot());
    expect(model.closed.single.id, 'r9');
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(body: StatefulBuilder(builder: (context, update) {
      void select(OpenDocument d) => update(() => model.open(d));
      void close(OpenDocument d) => update(() => model.close(d));
      return DocumentShortcuts(
          layout: model,
          busy: false,
          select: select,
          close: close,
          child: Column(children: [
            DocumentBar(
                layout: model,
                label: (d) => d.id,
                busy: false,
                select: select,
                close: close,
                change: update),
            const TextField()
          ]));
    }))));
    await tester.pumpAndSettle();
    Future<void> ctrl(LogicalKeyboardKey key, {bool shift = false}) async {
      await tester.sendKeyDownEvent(LogicalKeyboardKey.controlLeft);
      if (shift) await tester.sendKeyDownEvent(LogicalKeyboardKey.shiftLeft);
      await tester.sendKeyEvent(key);
      if (shift) await tester.sendKeyUpEvent(LogicalKeyboardKey.shiftLeft);
      await tester.sendKeyUpEvent(LogicalKeyboardKey.controlLeft);
      await tester.pumpAndSettle();
    }

    await ctrl(LogicalKeyboardKey.keyT, shift: true);
    expect(model.active, 'r9');
    expect(model.closed, isEmpty);
    expect(find.text('r9').hitTestable(), findsOneWidget);
    await ctrl(LogicalKeyboardKey.tab);
    expect(model.active, 'r0');
    await ctrl(LogicalKeyboardKey.tab, shift: true);
    expect(model.active, 'r9');
    await ctrl(LogicalKeyboardKey.keyW);
    expect(model.closed.single.id, 'r9');
    await ctrl(LogicalKeyboardKey.tab);
    expect(model.active, 'r0');
    final drag = await tester.startGesture(tester.getCenter(find.descendant(
        of: find.byKey(const ValueKey('document-r0')),
        matching: find.byIcon(Icons.drag_indicator))));
    for (int i = 0; i < 10; i++) {
      await drag.moveBy(const Offset(20, 0));
      await tester.pump(const Duration(milliseconds: 40));
    }
    await tester.pump(const Duration(milliseconds: 350));
    await drag.up();
    await tester.pumpAndSettle();
    expect(DocumentLayout(model.snapshot()).tabs[1].id, 'r0');
    await tester.tap(find.byType(TextField));
    await tester.pump();
    await ctrl(LogicalKeyboardKey.keyW);
    expect(model.active, 'r0');
  });
  testWidgets('virtual rows, edit undo redo and save', (tester) async {
    final api = SheetApi();
    await tester.binding.setSurfaceSize(const Size(1400, 960));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    await tester.pumpWidget(MaterialApp(
        home: Builder(
            builder: (ctx) => Scaffold(
                body: TextButton(
                    onPressed: () => showDialog<String>(
                        context: ctx,
                        builder: (_) => SheetEditor(
                                api: api,
                                project: 'p',
                                asset: const {
                                  'id': 'a',
                                  'name': 'sample',
                                  'sha256': 'abc'
                                })),
                    child: const Text('open'))))));
    Future<void> tap(String s) async {
      await tester.tap(find.text(s).last);
      if (s == '编辑 / 填充') {
        await tester.pump();
        await tester.pump(const Duration(milliseconds: 400));
        return;
      }
      await tester.pumpAndSettle();
    }

    await tap('open');
    expect(find.text('A99999'), findsNothing);
    await tester.drag(find.text('A6'), const Offset(0, -320));
    await tester.pumpAndSettle();
    await tap('编辑 / 填充');
    await tester.enterText(find.byType(TextFormField), 'new value');
    await tap('确定');
    await tap('撤销');
    await tap('重做');
    await tap('保存派生版本');
    expect(api.saved!['rows'][0][0], 'new value');
    expect(api.saved!['rows'][99999][1], 'B99999');
  });
}
