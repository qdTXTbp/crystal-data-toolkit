import 'dart:convert';
import 'package:crystal_ui/main.dart' show HomePage;
import 'package:crystal_ui/ui/figure_panels.dart';
import 'package:crystal_ui/ui/tool_drafts.dart';
import 'research_home_test.dart' show BootApi, ResearchLibrary;
import 'package:crystal_ui/ui/projects.dart';
import 'figure_panels_test.dart' show PlateApi;
import 'dart:io';
import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/research_navigation.dart';
import 'package:crystal_ui/ui/studio_hub.dart' show CommandDirectory;
import 'package:crystal_ui/ui/tool_session.dart';
import 'package:crystal_ui/ui/tool_window_view.dart';
import 'package:crystal_ui/ui/mol3d.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

class _Bridge extends ToolBridge {
  final frames = <Map>[];
  bool finished = false, fail = false;
  final completions = <dynamic>[];
  @override
  void send(Map m) {
    frames.add(m);
    if (m['type'] == 'request') {
      accept({'id': m['id'], if (fail) 'error': 'busy', 'value': 42});
    }
  }

  @override
  Future<void> finish(dynamic result) async {
    completions.add(result);
    finished = true;
  }
}

Map<String, dynamic> scene(double d) => {
      'name': 'A.cif',
      'view_id': 'v$d',
      'cell': [6, 6, 6, 90, 90, 90],
      'cell_corners': [
        for (final a in [-3, 3])
          for (final b in [-3, 3])
            for (final c in [-3, 3]) [a, b, c]
      ],
      'atoms': [
        for (final (i, v) in [
          [-d, 0, 0],
          [0, 0, 0],
          [0, d, 0],
          [0, d, d]
        ].indexed)
          {
            'index': i,
            'element': 'Si',
            'x': v[0],
            'y': v[1],
            'z': v[2],
            'frac': [0, 0, 0],
            'occupancy': 1,
            'label': 'Si$i'
          }
      ],
      'bonds': [],
      'summary': {
        'cell': {'volume': 216},
        'symmetry': {'sg': 'P 1', 'it': 1}
      }
    };

class _NoSpectrum extends ResearchLibrary {
  @override
  Future<dynamic> getJson(String path) async {
    if (path.contains('/project?id=')) {
      return <String, dynamic>{
        'id': 'p',
        'name': 'S-02',
        'assets': [],
        'results': []
      };
    }
    return super.getJson(path);
  }
}

void main() {
  testWidgets('intake requires a technique for a sample with no spectrum',
      (t) async {
    await t.binding.setSurfaceSize(const Size(1024, 650));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = _NoSpectrum()..empty = false;
    final home = GlobalKey<ProjectsState>();
    await t.pumpWidget(
        MaterialApp(home: Scaffold(body: ProjectsDialog(key: home, api: api))));
    await t.pumpAndSettle();
    final open = home.currentState!.navigate('inbox');
    await t.pump();
    await t.pump(const Duration(milliseconds: 400));
    expect(find.text('接收样品 · S-02'), findsOneWidget);
    final folder = find.byKey(const Key('intake-folder'));
    expect(t.widget<FilledButton>(folder).onPressed, isNull);
    await t.tap(find.byKey(const ValueKey('intake-technique-ir')));
    await t.pump();
    expect(t.widget<FilledButton>(folder).onPressed, isNotNull);
    await t.tap(find.text('取消'));
    await t.pumpAndSettle();
    await open;
    expect(api.actions, isEmpty);
    expect(t.takeException(), isNull);
  });
  testWidgets(
      'search resolves four professional commands and ignores an unmatched Enter',
      (t) async {
    final dir = Directory('build').createTempSync('search-');
    await t.binding.setSurfaceSize(const Size(1366, 768));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = BootApi(dir.path);
    try {
      await t.pumpWidget(MaterialApp(
          home: HomePage(tok: Tok.light, onSetTheme: (_) {}, service: api)));
      await t.pumpAndSettle();
      await t.tap(find.byTooltip('搜索工具 · Ctrl+K'));
      await t.pumpAndSettle();
      final directory = find.byType(CommandDirectory);
      final search = find.descendant(
          of: directory, matching: find.byKey(const Key('directory-search')));
      expect(search.hitTestable(), findsOneWidget);
      // The command title, owner and availability hint are separate widgets.
      // Look at the first three actual rows, independent of punctuation.
      for (final (term, id) in [
        ('三维测量', 'crystal'),
        ('PLS1', 'pls'),
        ('科研工作流', 'workflow'),
        ('导出历史', 'outputs'),
      ]) {
        await t.enterText(search, term);
        await t.pumpAndSettle();
        final results = find.descendant(
            of: directory,
            matching: find.byWidgetPredicate((w) =>
                w is Material &&
                w.key is ValueKey<String> &&
                (w.key as ValueKey<String>).value.startsWith('cmd-')));
        final keys = t.widgetList<Material>(results).take(3).map((w) => w.key);
        final key = ValueKey('cmd-$id');
        expect(keys, contains(key), reason: term);
        final row = find.descendant(of: directory, matching: find.byKey(key));
        expect(row.hitTestable(), findsOneWidget, reason: term);
        final title = term == 'PLS1' ? 'PLS1 定量' : term;
        expect(
            find.descendant(of: row, matching: find.text(title)).hitTestable(),
            findsOneWidget,
            reason: term);
      }
      await t.enterText(search, 'no matching item 79241');
      await t.pumpAndSettle();
      final calls = api.calls.length;
      await t.testTextInput.receiveAction(TextInputAction.done);
      await t.pumpAndSettle();
      expect(find.textContaining('没有匹配的命令').hitTestable(), findsOneWidget);
      expect(search.hitTestable(), findsOneWidget);
      await t.sendKeyEvent(LogicalKeyboardKey.enter);
      await t.pumpAndSettle();
      expect(directory, findsOneWidget);
      expect(api.calls.length, calls);
      expect(api.actions, isEmpty);
    } finally {
      await t.pumpWidget(const SizedBox.shrink());
      await t.pumpAndSettle();
      dir.deleteSync(recursive: true);
    }
  });
  testWidgets(
      'panel order and selected versions survive a standalone editor restart',
      (t) async {
    await t.binding.setSurfaceSize(const Size(1250, 840));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = PlateApi();
    Map<String, dynamic>? draft;
    Future<void> open() async {
      await t.pumpWidget(MaterialApp(
          key: UniqueKey(),
          home: Scaffold(
              body: ToolDraftScope(
                  initial: draft ?? {},
                  onChanged: (v) => draft = jsonDecode(jsonEncode(v)),
                  onClose: () {},
                  child: FigurePanels(
                      api: api,
                      project: 'p',
                      initial: 'first',
                      records: [
                        for (final id in ['first', 'second'])
                          {'id': id, 'operation': 'peaks', 'asset': 'a'}
                      ],
                      assets: const [
                        {'id': 'a', 'name': 's.csv'}
                      ],
                      methods: const {
                        'peaks': '找峰'
                      })))));
      await t.pumpAndSettle();
    }

    await open();
    await t.tap(find.byKey(const ValueKey('result-second')));
    await t.pumpAndSettle();
    await t.tap(find.byTooltip('前移'));
    await t.pumpAndSettle();
    final state = jsonEncode(draft);
    await open();
    expect(jsonEncode(draft), state);
    await t.tap(find.text('预览排版'));
    await t.pumpAndSettle();
    expect([for (final panel in api.calls.last['panels']) panel['result']],
        ['second', 'first']);
  });

  test('eight identity pairs never alias path separators, versions or tasks',
      () {
    final cases = jsonDecode(
            File('test/fixtures/tool_window_identity.json').readAsStringSync())
        as List;
    expect(cases, hasLength(8));
    ToolWindowKey key(List v) => ToolWindowKey(v[0], v[1], v[2], v[3]);
    for (final row in cases) {
      final a = key(row['a']), b = key(row['b']);
      expect(a == b, row['same']);
      expect(a.filename == b.filename, row['same']);
    }
  });
  test(
      'local draft survives a restart, rejects stale writers, supports discard',
      () {
    final temp = Directory('build').createTempSync('window-test-');
    addTearDown(() => temp.deleteSync(recursive: true));
    const k = ToolWindowKey('fit', 'S1', 'a/../b', 'v1');
    final a = ToolDraftFile(temp, k), b = ToolDraftFile(temp, k);
    expect(a.open(), isEmpty);
    a.update({'lo': 450});
    expect(b.open(), {'lo': 450});
    a.update({'lo': 460});
    expect(() => b.update(null), throwsFormatException);
    expect(b.open(), {'lo': 460});
    b.update(null);
    expect(a.open(), isEmpty);
    b.file.writeAsStringSync('{"identity":"other","revision":1,"state":{}}');
    expect(a.open, throwsFormatException);
    expect(() => a.update({}), throwsFormatException);
  });
  test('Cartesian measurements remain independent of active file', () {
    final a = StructGeometry.fromJson(scene(2)),
        b = StructGeometry.fromJson(scene(8));
    const path = '/api/structure/measure?i=0&j=1&k=2&l=3';
    expect(measureSnapshot(a, path)['d12'], 2);
    expect(measureSnapshot(b, path)['d12'], 8);
    final back = measureSnapshot(a, path);
    expect(back['angle'], closeTo(90, 1e-10));
    expect(back['torsion'], closeTo(-90, 1e-10));
    expect(() => measureSnapshot(a, '?i=0&j=99'), throwsFormatException);
  });
  test('private frame parsing tolerates engine logs and split UTF-8', () async {
    final bytes = [
      ...utf8.encode('log\n'),
      ...toolFrame({'type': 'ready', 'file': '光谱'})
    ];
    final parsed =
        await toolPackets(Stream.fromIterable(bytes.map((b) => [b]))).single;
    expect(parsed['file'], '光谱');
  });
  test('bridge distinguishes a cancelled export from a service error',
      () async {
    final api = ToolBridgeForCancel();
    await expectLater(
        api.getJson('/api/test'), throwsA(isA<ExportCancelled>()));
    expect(api.working, isFalse);
  });
  test('automatic groups never override hidden or pinned preferences', () {
    final p = ResearchPreferences.from({
      'order': [2, 0, 2, 9],
      'pinned': [2, 0],
      'hidden': [0]
    });
    expect(p.order, [2, 0, 1]);
    expect(p.expanded('structure'), [2]);
    expect(p.expanded('raman'), [2, 1]);
    p.automatic = false;
    expect(ResearchPreferences.from(p.json()).expanded('raman'), [2]);
  });
  testWidgets('navigation persists custom order and can reset it', (t) async {
    final dir = Directory('build').createTempSync('navigation-');
    addTearDown(() => dir.deleteSync(recursive: true));
    final file = File.fromUri(dir.uri.resolve('prefs.json'));
    await t.binding.setSurfaceSize(const Size(1024, 650));
    addTearDown(() => t.binding.setSurfaceSize(null));
    String? action;
    Future<void> open() async {
      await t.pumpWidget(MaterialApp(
          key: UniqueKey(),
          home: Scaffold(
              body: ResearchNavigation(
                  tok: Tok.light,
                  stage: 0,
                  kind: 'structure',
                  english: false,
                  changeStage: (_) {},
                  run: (v) => action = v,
                  preferences: file))));
      await t.pumpAndSettle();
    }

    Future<void> click(Finder f) async {
      await t.tap(f);
      await t.pumpAndSettle();
    }

    await open();
    for (final s in stages) {
      expect(find.text(s), findsOneWidget);
    }
    await click(find.text('三维测量'));
    expect(action, 'crystal');
    await click(find.byTooltip('自定义专业入口'));
    await click(find.byTooltip('下移').first);
    await click(find.byTooltip('隐藏或显示').at(1));
    await click(find.text('应用'));
    await open();
    expect(find.byTooltip('晶体与 XRD'), findsNothing);
    await click(find.byTooltip('自定义专业入口'));
    await click(find.text('恢复默认'));
    await click(find.text('应用'));
    expect(find.byTooltip('晶体与 XRD'), findsOneWidget);
    expect(t.takeException(), isNull);
  });
  testWidgets('an editor returns its archived result to the host exactly once',
      (t) async {
    await t.binding.setSurfaceSize(const Size(1120, 700));
    addTearDown(() => t.binding.setSurfaceSize(null));
    const channel = MethodChannel('crystal/workspace');
    final messenger =
        TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
    messenger.setMockMethodCallHandler(channel, (call) async => null);
    addTearDown(() => messenger.setMockMethodCallHandler(channel, null));
    final api = _Bridge();
    await t.pumpWidget(MaterialApp(
        theme: buildTheme(Tok.light, Brightness.light),
        home: ToolHost(api: api, tok: Tok.light, request: {
          'tool': 'crystal',
          'project': 'p',
          'label': 'A',
          'initial': <String, dynamic>{},
          'data': <String, dynamic>{'geometry': scene(2), 'name': 'A.cif'}
        })));
    await t.pumpAndSettle();
    final editor = t.element(find.byKey(const Key('current-crystal-canvas')));
    const result = {'id': 'archived-result', 'asset': 'A'};
    Navigator.of(editor).pop(result);
    await t.pumpAndSettle();
    expect(api.completions, [result]);
    expect(t.takeException(), isNull);
  });
  testWidgets(
      'real editor holds a close decision beyond five seconds and retries draft writes',
      (t) async {
    await t.binding.setSurfaceSize(const Size(1120, 700));
    addTearDown(() => t.binding.setSurfaceSize(null));
    const channel = MethodChannel('crystal/workspace');
    final messenger =
        TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
    messenger.setMockMethodCallHandler(channel, (call) async => null);
    addTearDown(() => messenger.setMockMethodCallHandler(channel, null));
    final api = _Bridge();
    await t.pumpWidget(MaterialApp(
        theme: buildTheme(Tok.light, Brightness.light),
        home: ToolHost(api: api, tok: Tok.light, request: {
          'tool': 'crystal',
          'project': 'p',
          'label': 'A',
          'initial': <String, dynamic>{},
          'data': <String, dynamic>{'geometry': scene(2), 'name': 'A.cif'}
        })));
    await t.pumpAndSettle();
    final canvas =
        t.widget<Struct3View>(find.byKey(const Key('current-crystal-canvas')));
    canvas.onPick!(0);
    canvas.onPick!(1);
    await t.pumpAndSettle();
    await t.tap(find.byTooltip('关闭窗口'));
    await t.pumpAndSettle();
    await t.pump(const Duration(seconds: 6));
    await t.tap(find.text('继续编辑'));
    await t.pumpAndSettle();
    expect(api.finished, isFalse);
    expect(
        api.frames.where((m) => m['method'] == 'draft').last['value']['order'],
        [0, 1]);
    api.fail = true;
    canvas.onPick!(2);
    await t.pump(const Duration(seconds: 1));
    await t.pumpAndSettle();
    await t.tap(find.byTooltip('关闭窗口'));
    await t.pumpAndSettle();
    await t.tap(find.text('保留草稿'));
    await t.pumpAndSettle();
    expect(api.finished, isFalse);
    api.fail = false;
    await t.tap(find.byTooltip('关闭窗口'));
    await t.pumpAndSettle();
    await t.tap(find.text('保留草稿'));
    await t.pumpAndSettle();
    expect(api.finished, isTrue);
  });
}

class ToolBridgeForCancel extends ToolBridge {
  @override
  void send(Map m) {
    accept({'id': m['id'], 'cancelled': true});
  }
}
