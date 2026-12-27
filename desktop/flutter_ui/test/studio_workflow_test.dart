import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/main.dart' show HomePage;
import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/projects.dart';
import 'package:crystal_ui/ui/spectrum_document.dart';
import 'package:crystal_ui/ui/spectrum_canvas.dart';
import 'package:crystal_ui/ui/spectrum_view.dart';
import 'package:crystal_ui/ui/spectrum_sessions.dart';
import 'package:crystal_ui/ui/studio_hub.dart';
import 'package:crystal_ui/ui/tool_session.dart';

JsonMap asset(String id, [String kind = 'raman']) => {
      'id': id,
      'project': 'p',
      'kind': kind,
      'name': 'signal.csv',
      'sha256': id * 64,
      'metadata': {
        'axis': {
          'raman': 'cm⁻¹',
          'ir': 'cm⁻¹',
          'xrd': '°',
          'uvvis': 'nm'
        }[kind],
        'conditions': {'point': id, 'run': '01', 'intensity_unit': 'counts'},
        'channels': ['counts']
      }
    };

class StudioApi extends Api {
  StudioApi() : super('http://localhost');
  final results = <JsonMap>[];
  final archived = <String, JsonMap>{};
  final calls = <JsonMap>[];
  final files = [asset('a'), asset('b'), asset('c')];
  bool empty = false;
  String? slow;
  final pending = Completer<void>();
  bool wrong = false, cancelled = false;
  String language = 'zh', root = '';
  List<List>? layers;
  @override
  Future<dynamic> getJson(String path) async {
    final url = Uri.parse(path);
    switch (url.path) {
      case '/api/state':
        return <String, dynamic>{
          'files': [],
          'theme': 'light',
          'version': '5.2.0'
        };
      case '/api/cif':
        return <String, dynamic>{};
      case '/api/desktop/projects':
        return {
          'projects': empty
              ? []
              : [
                  {'id': 'p', 'name': 'teaching'}
                ]
        };
      case '/api/desktop/project/result':
        return results
            .firstWhere((r) => r['id'] == url.queryParameters['result']);
      case '/api/desktop/project':
        return <String, dynamic>{
          'id': 'p',
          'name': 'teaching',
          'assets': files,
          'results': [...results]
        };
      case '/api/recent':
        return {'paths': []};
      default:
        return <String, dynamic>{};
    }
  }

  @override
  Future<dynamic> postJson(String path, JsonMap request) async {
    if (path.endsWith('/setup'))
      return {'completed': true, 'language': language};
    if (path.endsWith('/protection')) return {'folder': root};
    if (path.endsWith('/updates')) return {'available': false};
    if (path != SpectrumDocument.path) return <String, dynamic>{};
    final body = jsonDecode(jsonEncode(request)) as JsonMap;
    calls.add(body);
    final id = body['asset'];
    final a = files.firstWhere((f) => f['id'] == id);
    final verb = body['action'];
    final p = body['project'];
    final out = <String, dynamic>{
      'project': p,
      'asset': id,
      'request_id': wrong ? 'bad' : body['request_id']
    };
    if (verb == 'cancel') {
      cancelled = true;
      pending.complete();
      return {...out, 'cancelled': true};
    }
    if (verb == 'restore')
      return <String, dynamic>{...archived[body['result']]!, ...out};
    if (verb == 'preview' && slow == id) {
      await pending.future;
      if (cancelled) return {...out, 'cancelled': true};
    }
    final parent = body['parent'] ?? body['source']?['parent'];
    final layer = layers?[id == 'a' ? 0 : 1];
    final source = <String, dynamic>{
      'project': p,
      'asset': id,
      'sha256': a['sha256'],
      'channel': 0,
      'channel_name': 'counts',
      'kind': layer?[0] ?? a['kind'],
      'axis': a['metadata']['axis'],
      'x_unit': layer?[1] ?? a['metadata']['axis'],
      'y_unit': layer?[2] ?? 'counts',
      'direction': 'ascending',
      'algorithm': 'test',
      'parent': parent,
      if (parent != null) ...{
        'parent_version': 1,
        'parent_sha256': archived[parent]?['output_sha256']
      }
    };
    final limits = body['range'] ??
        archived[parent]?['range'] ??
        (layer == null ? [400, 600] : layer.sublist(3));
    final first = (limits[0] as num).ceil(), last = (limits[1] as num).floor();
    final xs = [for (int i = first; i <= last; i++) i];
    final center = id == 'a' ? 450 : 532;
    final ys = [for (final x in xs) x == center ? 100 : 1];
    if (verb == 'export')
      return {
        ...out,
        'path': 'chosen-by-user.${body['format']}',
        'range': limits,
        'points': xs.length,
        'result': body['result']
      };
    final op = body['operation'];
    final reply = <String, dynamic>{
      ...out,
      'source': source,
      'channels': ['counts'],
      'range': limits,
      'points': xs.length,
      'series': [
        for (final role in [
          'input',
          if (op == 'preprocess') 'processed',
          if (op == 'fit') ...['fit', 'component', 'residual']
        ])
          {
            'x': xs,
            'y': ys,
            'role': role,
            'label': role,
            'unit': source['y_unit']
          }
      ],
      if (op != null) ...{
        'operation': op,
        'options': body['options'],
        'summary': '$id/$op',
        'review_sha256': 'rev-$id-$op',
        'rows': [
          if (op == 'peaks') {'x': center, 'y': 100},
          if (op == 'fit') {'center': center, 'height': 100, 'area': 200}
        ]
      }
    };
    if (verb == 'archive') {
      final version = results.length + 1;
      final key = 'result-$version';
      reply.addAll(
          {'result': key, 'version': version, 'output_sha256': 'f' * 64});
      archived[key] = reply;
      results.add({
        'asset': id,
        'id': key,
        'project': p,
        'operation': op,
        'params': {
          'channel': 0,
          'workspace': {'range': limits},
          'provenance': {
            'version': version,
            'output_sha256': 'f' * 64,
            'inputs': [
              {'name': 'signal.csv'}
            ]
          }
        },
        'data': {'rows': reply['rows'], 'summary': 'saved $id'}
      });
    }
    return reply;
  }
}

Future<Directory> start(WidgetTester t, StudioApi api,
    {Size size = const Size(1366, 768), bool dark = false}) async {
  final root = Directory.systemTemp.createTempSync('studio-');
  api.root = root.path;
  addTearDown(() async {
    await t.pumpWidget(const SizedBox.shrink());
    await t.pump();
    api.close();
    if (root.existsSync()) root.deleteSync(recursive: true);
    await t.binding.setSurfaceSize(null);
  });
  await t.binding.setSurfaceSize(size);
  final tok = dark ? Tok.dark : Tok.light;
  await t.pumpWidget(MaterialApp(
      theme: buildTheme(tok, dark ? Brightness.dark : Brightness.light),
      home: HomePage(tok: tok, onSetTheme: (_) {}, service: api)));
  await t.pumpAndSettle();
  return root;
}

Future<void> click(WidgetTester t, String key) async {
  final finder = find.byKey(ValueKey(key));
  expect(finder, findsOneWidget, reason: key);
  await t.ensureVisible(finder);
  await t.pumpAndSettle();
  await t.tap(finder);
  await t.pumpAndSettle();
}

void main() {
  final ranges =
      jsonDecode(File('test/fixtures/spectrum_ranges.json').readAsStringSync())
          as List;
  for (final testCase in ranges) {
    test('Closed interval · ${testCase['id']}', () {
      final rows = spectrumRows((testCase['x'] as List).cast<num>(),
          testCase['from'], testCase['to']);
      expect([for (int i = rows.$1; i < rows.$2; i++) i], testCase['rows']);
    });
  }
  final layers =
      jsonDecode(File('test/fixtures/spectrum_layers.json').readAsStringSync())
          as List;
  for (final row in layers) {
    test('Overlay · ${row['id']}', () async {
      final api = StudioApi()..layers = [row['a'], row['b']];
      api.files[0] = asset('a', row['a'][0]);
      final d = SpectrumDocument(api: api, project: 'p', asset: api.files[0]);
      await d.open();
      await d.overlay('p', api.files[1], 'B');
      expect(d.reference != null, row['allow'], reason: d.error);
      if (row['allow'] == false) {
        final a = row['a'], b = row['b'];
        final reason = a[0] != b[0] ? '测量技术不同'
          : a[2] == '' ? (b[2] == '' ? '两条谱的强度单位未确认' : '当前谱的强度单位未确认')
          : a[2] != b[2] ? '强度单位不一致' : '没有重叠区间';
        expect(d.error, contains(reason));
        expect(d.error, isNot(contains('FormatException')));
        await d.overlay('p', api.files[1], 'B', english: true);
        expect(d.error, isNot(contains('FormatException')));
        expect(d.error, isNot(contains(reason)));
        expect(d.reference, isNull);
      }
      expect(d.key, 'a');
      expect(d.selection, isNull);
      expect(d.hasDraft, isFalse);
      d.dispose();
      api.close();
    });
  }
  test('Reject misrouted response and cancellation without numerical fallback',
      () async {
    final api = StudioApi()..wrong = true;
    final d = SpectrumDocument(api: api, project: 'p', asset: api.files.first);
    await d.open();
    expect(d.original, isNull);
    expect(d.error, isNotNull);
    api.wrong = false;
    api.slow = 'a';
    await d.open();
    final work = d.calculate();
    expect(d.cancellable, isTrue);
    await d.cancel();
    await work;
    expect(d.preview, isNull);
    expect(d.error, isNull);
    expect(d.task!.state, 'cancelled');
    d.dispose();
    api.close();
  });
  test('Recover checked draft, preserve the applied parent and flag changes',
      () async {
    final root = Directory.systemTemp.createTempSync('draft-');
    addTearDown(() => root.deleteSync(recursive: true));
    final api = StudioApi();
    SpectrumDocument load() => SpectrumDocument(
        api: api,
        project: 'p',
        asset: api.files.first,
        draftFile: ToolDraftFile(
            root, SpectrumSessions.identity('p', api.files.first, null)));
    final d = load();
    await d.open();
    d.choose('preprocess');
    d.setRange(415, 575);
    await d.calculate();
    d.apply();
    expect(d.canArchive, isTrue);
    d.choose('fit');
    d.setRange(420, 490);
    await d.calculate();
    d.apply();
    expect(d.preparation, isNotNull);
    d.configure({'threshold': 3.0});
    expect(d.canArchive, isFalse);
    d.history(false);
    expect(d.canArchive, isTrue);
    d.history(true);
    expect(d.pending, isTrue);
    d.flush();
    d.dispose();
    final again = load();
    await again.open();
    expect(again.recovery, isNotNull);
    await again.recover();
    expect(again.error, isNull);
    expect(again.range, (420, 490));
    expect(again.pending, isTrue);
    expect(again.preparation!.range, (415, 575));
    expect(again.options['threshold'], 3);
    await again.calculate();
    again.apply();
    await again.archive();
    expect(api.results, hasLength(1));
    expect(api.calls.last['preparation']['range'], [415, 575]);
    again.dispose();
    api.close();
  });

  testWidgets(
      'Pinned comparisons preserve both ranges and remain usable at 200% DPI',
      (t) async {
    final api = StudioApi();
    await start(t, api);
    final state = t.state<ProjectsState>(find.byType(ProjectsDialog));
    SpectrumDocument doc() =>
        t.widget<SpectrumView>(find.byType(SpectrumView)).doc;
    final first = doc()..setRange(410, 490);
    expect(first.key, 'a');
    await state.runStudio('doc.pin');
    await t.pumpAndSettle();
    expect(state.layout.pinned, isNotNull);
    await click(t, 'sample-source-b');
    expect(doc().key, 'b');
    expect(state.layout.pinned, isNot(state.layout.active));
    final second = doc()..setRange(520, 569);
    for (final size in [
      const Size(1366, 768),
      const Size(683, 384),
      const Size(1024, 576),
      const Size(900, 570),
      const Size(605, 396)
    ]) {
      await t.binding.setSurfaceSize(size);
      await t.pumpAndSettle();
      final plots = find.byType(SpectrumCanvas);
      if (find.byKey(const Key('split-active')).evaluate().isNotEmpty) {
        await click(t, 'split-reference');
        expect(t.widget<SpectrumCanvas>(plots).doc, first);
        await click(t, 'split-active');
        expect(t.widget<SpectrumCanvas>(plots).doc, second);
      } else {
        expect(plots, findsNWidgets(2),
            reason:
                '$size · ${state.layout.pinned} · ${state.layout.active} · ${first.error} · ${second.error}');
        expect(t.getSize(plots.first).height, greaterThan(85), reason: '$size');
        expect(t.getSize(plots.last).height, greaterThan(85), reason: '$size');
      }
      expect(first.range, (410, 490));
      expect(second.range, (520, 569));
      expect(doc(), second);
      expect(t.takeException(), isNull, reason: '$size');
    }
    await state.runStudio('doc.pin');
    await t.pumpAndSettle();
    expect(find.byType(SpectrumCanvas), findsOneWidget);
  });
  testWidgets(
      'Sample workspace keeps twenty same-name switches and late calculation isolated',
      (t) async {
    final api = StudioApi()..slow = 'a';
    await start(t, api);
    SpectrumDocument doc() =>
        t.widget<SpectrumView>(find.byType(SpectrumView)).doc;
    final a = doc();
    a.setRange(420, 490);
    final wait = a.calculate();
    await t.pump();
    final state = t.state<ProjectsState>(find.byType(ProjectsDialog));
    await state.runStudio('doc.tree');
    await t.pump();
    await state.runStudio('doc.tree');
    await t.pump();
    for (int i = 0; i < 20; i++) {
      final key = i % 2 == 0 ? 'b' : 'a';
      final source = find.byKey(ValueKey('sample-source-$key'));
      await t.ensureVisible(source);
      await t.pump();
      await t.tap(source);
      await t.pump();
      await t.pump();
      if (i == 0) {
        doc().setRange(500, 560);
        api.pending.complete();
        await wait;
        await t.pump();
      }
      expect(doc().key, key);
      expect(doc().original!.source['sha256'], key * 64);
      expect(doc().range, key == 'b' ? (500, 560) : (420, 490));
      expect(doc().preview?.rows.first['x'], key == 'b' ? null : 450);
    }
    expect(t.takeException(), isNull);
  });
  test('Late protection binding detects a draft and refuses to overwrite it',
      () async {
    final root = Directory.systemTemp.createTempSync('startup-draft-');
    addTearDown(() => root.deleteSync(recursive: true));
    final api = StudioApi();
    final source = asset('a');
    final key = SpectrumSessions.identity('p', source, null);
    final stored = ToolDraftFile(root, key);
    stored.update({
      'v': 1,
      'edit': {
        'channel': 0,
        'operation': 'peaks',
        'options': {'threshold': 9}
      }
    });
    final d = SpectrumDocument(api: api, project: 'p', asset: source);
    await d.open();
    d.attachDraft(ToolDraftFile(root, key));
    expect(d.recovery?['edit']['options']['threshold'], 9);
    expect(d.setRange(420, 490), isFalse);
    d.flush();
    expect(stored.open()['edit']['options']['threshold'], 9);
    d.skipRecovery();
    expect(stored.open(), isEmpty);
    d.setRange(420, 490, fromText: true);
    d.flush();
    expect(stored.open()['edit']['range'], [420, 490]);
    d.dispose();
    api.close();
  });

  testWidgets(
      'Archived processing remains immutable while a new fit uses its verified parent',
      (t) async {
    final api = StudioApi();
    await start(t, api);
    SpectrumDocument doc() =>
        t.widget<SpectrumView>(find.byType(SpectrumView)).doc;
    await click(t, 'run-preprocess');
    expect(doc().setRange(420, 490, fromText: true), isTrue);
    await t.pumpAndSettle();
    for (final key in ['preview', 'apply', 'archive']) {
      await click(t, 'run-spectrum.$key');
    }
    expect(doc().frozen, isTrue);
    expect(doc().original!.result, 'result-1');
    final frozen = jsonEncode(api.archived['result-1']);
    await click(t, 'run-spectrum.continueFit');
    expect(doc().fromParent, isTrue);
    expect(doc().operation, 'fit');
    expect(doc().input.x, hasLength(71));
    expect(doc().original!.source['parent_sha256'], 'f' * 64);
    for (final key in ['preview', 'apply', 'archive']) {
      await click(t, 'run-spectrum.$key');
    }
    final last = api.calls.lastWhere((b) => b['action'] == 'archive');
    expect(last['source']['parent'], 'result-1');
    expect(last['range'], [420, 490]);
    expect(doc().original!.result, 'result-2');
    expect(jsonEncode(api.archived['result-1']), frozen);
    await click(t, 'run-source');
    expect(doc().fromParent, isFalse);
    expect(doc().hasDraft, isFalse);
    expect(doc().range, (400, 600));
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'Raman preview to frozen output preserves the explicit interval and parameters',
      (t) async {
    final api = StudioApi();
    await start(t, api);
    SpectrumDocument doc() =>
        t.widget<SpectrumView>(find.byType(SpectrumView)).doc;
    await click(t, 'run-preprocess');
    await t.enterText(find.byKey(const Key('scope-low')), '420');
    await t.enterText(find.byKey(const Key('scope-high')), '490');
    await t.testTextInput.receiveAction(TextInputAction.done);
    await t.pumpAndSettle();
    expect(doc().range, (420, 490));
    await click(t, 'run-spectrum.preview');
    expect(api.results, isEmpty);
    await click(t, 'run-spectrum.apply');
    expect(doc().canArchive, isTrue);
    await click(t, 'run-peaks');
    expect(doc().preparation, isNotNull);
    await click(t, 'run-spectrum.preview');
    expect(doc().preview!.rows.first['x'], 450);
    await click(t, 'run-spectrum.apply');
    await click(t, 'run-spectrum.archive');
    expect(doc().frozen, isTrue);
    expect(doc().original!.result, 'result-1');
    await click(t, 'run-spectrum.export');
    await click(t, 'save-svg');
    expect(api.calls.last['format'], 'svg');
    expect(api.calls.last['result'], 'result-1');
    expect(api.calls.last['range'], [420, 490]);
    expect(doc().original!.input.x, hasLength(71));
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'Directory includes old aliases and disabled reasons, new and returning windows stay mounted',
      (t) async {
    final api = StudioApi()..empty = true;
    await start(t, api);
    for (final id in ['open', 'create', 'demo', 'resume'])
      expect(find.byKey(ValueKey('start-$id')), findsOneWidget);
    await click(t, 'area-tools');
    expect(find.byType(CommandDirectory), findsOneWidget);
    await t.enterText(find.byKey(const Key('directory-search')), 'PLS1');
    await t.pumpAndSettle();
    expect(find.byKey(const Key('cmd-pls')), findsOneWidget);
    await click(t, 'cmd-pls');
    expect(find.byType(AlertDialog), findsOneWidget);
    await t.sendKeyEvent(LogicalKeyboardKey.escape);
    await t.pumpAndSettle();
    await t.sendKeyEvent(LogicalKeyboardKey.escape);
    await t.pumpAndSettle();
    await t.sendKeyDownEvent(LogicalKeyboardKey.controlLeft);
    await t.sendKeyEvent(LogicalKeyboardKey.keyK);
    await t.sendKeyUpEvent(LogicalKeyboardKey.controlLeft);
    await t.pumpAndSettle();
    expect(find.byType(CommandDirectory), findsOneWidget);
  });
  for (final lang in ['zh', 'en']) {
    testWidgets('DPI matrix main canvas and controls · $lang', (t) async {
      final api = StudioApi()..language = lang;
      await start(t, api, dark: lang == 'en');
      for (final size in [
        const Size(1366, 768),
        const Size(1920, 1080),
        const Size(2560, 1440)
      ]) {
        for (final scale in [1.0, 1.25, 1.5, 2.0]) {
          await t.binding.setSurfaceSize(size / scale);
          await t.pumpAndSettle();
          final canvas = find.byKey(const Key('studio-spectrum-canvas'));
          expect(t.getSize(canvas).height, greaterThan(100),
              reason: '$size @ $scale');
          expect(t.getSize(canvas).width, greaterThan(340),
              reason: '$size @ $scale');
          expect(find.byKey(const Key('run-spectrum.preview')).hitTestable(),
              findsOneWidget);
          expect(
              find.byKey(const Key('run-fit')).hitTestable(), findsOneWidget);
          expect(find.byKey(const Key('run-spectrum.compare')).hitTestable(),
              findsOneWidget);
          expect(find.byKey(const Key('spectrum-layers')).hitTestable(),
              findsOneWidget);
          if (size.width == 1366 && scale == 2) {
            await click(t, 'spectrum-layers');
            final pan = find.ancestor(
                of: find.text(lang == 'en' ? 'Pan' : '平移'),
                matching: find.byType(CheckedPopupMenuItem<String>));
            await t.ensureVisible(pan);
            await t.tap(pan);
            await t.pumpAndSettle();
            expect(t.widget<SpectrumView>(find.byType(SpectrumView)).doc.mode,
                'pan');
          }
          expect(t.takeException(), isNull, reason: '$size @ $scale');
        }
      }
    });
  }
}
