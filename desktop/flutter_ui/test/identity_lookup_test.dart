import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/command_registry.dart';
import 'package:crystal_ui/ui/spectrum_document.dart';
import 'package:crystal_ui/ui/spectrum_sessions.dart';
import 'package:crystal_ui/ui/studio_hub.dart';
import 'package:crystal_ui/ui/studio_sources.dart';
import 'package:crystal_ui/ui/studio_tasks.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

const _methods = {'peaks': '找峰', 'preprocess': '光谱预处理'};
const _samples = {'p-a': '红宝石', 'p-b': 'Blue agate'};

Map<String, dynamic> _result(int version,
        {String project = 'p-b', String op = 'peaks'}) =>
    {
      'id': 'entry-$version',
      'project': project,
      'asset': 'source-b',
      'operation': op,
      'params': {
        'provenance': {'version': version}
      },
    };

class _Api extends Api {
  _Api() : super('http://localhost');
  final reads = <String>[];
  String sample = 'p-b';
  List<Map> archives = [_result(1), _result(2)];

  @override
  Future<dynamic> getJson(String path) async {
    reads.add(path);
    return {'id': sample, 'results': archives};
  }

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> payload) async {
    expect(payload, {'action': 'list', 'project': 'p-b'});
    return {'project': 'p-b', 'jobs': [], 'runs': []};
  }
}

StudioHub _hub(BuildContext context, bool en) {
  final hub = StudioHub(
      execute: (_) async {},
      current: () => const CommandContext(sample: true),
      report: (_) {},
      isEnglish: () => en,
      context: () => context);
  addTearDown(hub.dispose);
  return hub;
}

SpectrumActivity _job(String id) => SpectrumActivity('preview', 'demo.csv',
    'req-$id', 'p-$id', 'source-$id', 'peaks', (410, 490), 'cm⁻¹', 0, {})
  ..state = 'done'
  ..message = 'review $id'
  ..finished = DateTime.now();

Future<void> _tap(WidgetTester t, Finder f) async {
  await t.ensureVisible(f);
  await t.pumpAndSettle();
  await t.tap(f);
  await t.pumpAndSettle();
}

Future<void> _filter(WidgetTester t, String term) async {
  await t.enterText(find.byType(TextField), term);
  await t.pumpAndSettle();
}

Future<void> _showTasks(
    WidgetTester t, _Api api, bool en, ValueChanged<Object?> onClose,
    {List<SpectrumActivity> jobs = const []}) async {
  final sessions = SpectrumSessions(api, () => null, (_) {})
    ..activity.addAll(jobs);
  addTearDown(sessions.dispose);
  await t.pumpWidget(MaterialApp(home: Builder(builder: (ctx) {
    final hub = _hub(ctx, en);
    return Scaffold(
        body: TextButton(
            onPressed: () async => onClose(await showDialog<Object>(
                context: ctx,
                builder: (_) => StudioTasks(
                    hub: hub,
                    sessions: sessions,
                    names: _methods,
                    project: 'p-b',
                    sampleNames: _samples,
                    messages: const [],
                    history: [_result(1)]))),
            child: const Text('Open tasks')));
  })));
  await _tap(t, find.text('Open tasks'));
}

void main() {
  for (final en in [false, true]) {
    final lang = en ? 'en' : 'zh';
    testWidgets(
        'source tree searches translated titles, operation IDs and versions · $lang',
        (t) async {
      String? result;
      await t.pumpWidget(MaterialApp(
          home: Builder(
              builder: (ctx) => Scaffold(
                  body: SizedBox(
                      width: 340,
                      child: StudioSources(
                        hub: _hub(ctx, en),
                        samples: const [
                          {'id': 'p-b', 'name': 'Blue agate'}
                        ],
                        selected: 'p-b',
                        active: 'source-b',
                        record: null,
                        assets: const [
                          {
                            'id': 'source-b',
                            'kind': 'raman',
                            'name': 'demo.csv',
                            'metadata': {}
                          }
                        ],
                        records: [
                          _result(1),
                          _result(2),
                          _result(3, op: 'preprocess')
                        ],
                        checked: const {},
                        busy: false,
                        operationNames: _methods,
                        pickProject: (_) {},
                        pickSource: (_) {},
                        pickResult: (id) => result = id,
                        check: (_) {},
                        pinned: null,
                        popMenu: (_, __) {},
                        reviewChecks: () {},
                      ))))));
      final peaks = en ? 'Peaks' : '找峰';
      final process = en ? 'Preprocessing' : '光谱预处理';
      expect(find.text('$peaks  v1'), findsOneWidget);
      await _tap(t, find.byTooltip(en ? 'Collapse versions' : '折叠版本'));
      expect(find.text('$peaks  v1'), findsNothing);
      await _filter(t, 'PEAKS');
      expect(find.text('$peaks  v1'), findsOneWidget);
      expect(find.text('$peaks  v2'), findsOneWidget);
      expect(find.text('$process  v3'), findsNothing);
      for (final term in ['光谱预处理', 'preprocess', 'PREPROCESSING v3']) {
        await _filter(t, term);
        expect(find.text('$process  v3'), findsOneWidget);
        expect(find.text('$peaks  v1'), findsNothing);
      }
      for (final term in ['找峰 v2', 'peaks v2', 'entry-2']) {
        await _filter(t, term);
        expect(find.text('$peaks  v1'), findsNothing);
        expect(find.text('$peaks  v2'), findsOneWidget);
      }
      await _tap(t, find.text('$peaks  v2'));
      expect(result, 'entry-2');
    });

    testWidgets('same file in two samples needs a confirmed switch · $lang',
        (t) async {
      t.view.physicalSize = const Size(683, 384);
      t.view.devicePixelRatio = 1;
      addTearDown(t.view.reset);
      final api = _Api();
      addTearDown(api.close);
      final other = _job('a'), current = _job('b');
      final choices = <Object?>[];
      await _showTasks(t, api, en, choices.add, jobs: [other, current]);
      expect(find.textContaining('demo.csv'), findsNWidgets(2));
      expect(find.textContaining('红宝石 · p-a'), findsOneWidget);
      expect(find.textContaining('Blue agate · p-b'), findsOneWidget);
      await _filter(t, '红宝石');
      expect(find.textContaining('Blue agate'), findsNothing);
      await _tap(t, find.textContaining('demo.csv'));
      final copy = find.text(en ? 'Copy into draft' : '复制方法到草稿');
      final locate = find.text(en ? 'Locate' : '定位来源');
      for (final action in [locate, copy]) {
        await _tap(t, action);
        expect(find.byType(AlertDialog), findsOneWidget);
        final note = find.descendant(
            of: find.byType(AlertDialog),
            matching: find.textContaining('demo.csv'));
        expect(note, findsOneWidget);
        final body = t.widget<Text>(note).data!;
        expect(body, contains('Blue agate · p-b'));
        expect(body, contains('红宝石 · p-a'));
        expect(body, contains('source-a'));
        await _tap(t, find.text(en ? 'Cancel' : '取消'));
        expect(find.byType(StudioTasks), findsOneWidget);
        expect(choices, isEmpty);
        expect(api.reads, isEmpty);
      }
      await _tap(t, copy);
      await _tap(t, find.text(en ? 'Switch and copy' : '切换并复制'));
      expect(choices, [('copy', other)]);
    });

    testWidgets('same-sample locate remains direct · $lang', (t) async {
      final api = _Api();
      addTearDown(api.close);
      final current = _job('b');
      final choices = <Object?>[];
      await _showTasks(t, api, en, choices.add, jobs: [_job('a'), current]);
      await _filter(t, 'blue AGATE');
      await _tap(t, find.textContaining('demo.csv'));
      await _tap(t, find.text(en ? 'Locate' : '定位来源'));
      expect(find.byType(AlertDialog), findsNothing);
      expect(choices, [current]);
    });

    testWidgets(
        'refresh includes new archives but rejects an unrelated project or row · $lang',
        (t) async {
      final api = _Api();
      addTearDown(api.close);
      final choices = <Object?>[];
      await _showTasks(t, api, en, choices.add);
      final label = en ? 'Peaks' : '找峰';
      expect(find.text('$label  v2'), findsNothing);
      expect(api.reads, isEmpty);
      final refresh = find.byTooltip(en ? 'Refresh jobs' : '刷新任务');
      await _tap(t, refresh);
      expect(api.reads.single, '/api/desktop/project?id=p-b');
      expect(find.text('$label  v2'), findsOneWidget);
      api.archives = [_result(3, project: 'p-a')];
      for (final owner in ['p-a', 'p-b']) {
        api.sample = owner;
        await _tap(t, refresh);
        expect(find.textContaining(en ? 'Archive source mismatch' : '归档来源不符'),
            findsOneWidget);
        expect(find.text('$label  v2'), findsOneWidget);
        expect(find.text('$label  v3'), findsNothing);
      }
      api.archives = [_result(1), _result(2), _result(3)];
      await _tap(t, refresh);
      await _filter(t, en ? '找峰 v3' : 'peaks v3');
      expect(find.text('$label  v2'), findsNothing);
      await _tap(t, find.text('$label  v3'));
      expect(choices, [('record', 'entry-3')]);
    });
  }
}
