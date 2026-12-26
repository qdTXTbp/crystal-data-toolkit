import 'dart:convert';
import 'dart:io';

import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/workflows.dart';
import 'package:crystal_ui/ui/workflow_groups.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

Map<String, dynamic> _node(String op, String parent, [Map? options]) => {
      'op': op,
      'from': parent,
      'options': options ?? {},
    };
Map<String, dynamic> get _asset => {
      'id': 'a',
      'name': 'A.csv',
      'sha256': 'a' * 64,
      'kind': 'uvvis',
      'metadata': {
        'axis': 'nm',
        'range': [300, 800],
        'points': 501,
        'channels': ['A', 'B'],
        'conditions': {'intensity_unit': 'counts'}
      },
    };
Map<String, dynamic> get _result => {
      'project': 'p',
      'asset': 'a',
      'id': 'result',
      'operation': 'fit',
      'params': {
        'provenance': {'output_sha256': 'c' * 64, 'version': 3}
      },
    };
Map<String, dynamic> _spec({bool fromTemplate = false}) => {
      'schema': 1,
      'kind': 'uvvis',
      'channel': 0,
      'basis': {
        'origin': fromTemplate ? 'template' : 'result',
        'version': 3,
        'result_sha256': 'c' * 64,
        'source_sha256': 'a' * 64,
        'operation': 'fit',
        'engine': 'test',
        'mapping_sha256': 'b' * 64,
        'limits': [300, 800],
        'kind': 'uvvis',
        'channel': 0
      },
      'nodes': [
        _node('quality', 'source'),
        _node('preprocess', 'quality', {'smooth': 'sg', 'window': 9}),
        _node('fit', 'preprocess', {'lo': 420, 'hi': 490, 'max_peaks': 1}),
      ],
    };
Map<String, dynamic> _flow() =>
    {'spec': _spec(), 'id': 'flow', 'title': 'Test fit', 'version': 1};
Map<String, dynamic> _run(String id, {bool failed = false}) => {
      'id': id,
      'project': 'p',
      'asset': 'a',
      'template': 'flow',
      'revision': 4,
      'updated': '2026-02-11',
      'flow': _flow(),
      'state': {
        'sha256': 'a' * 64,
        'done': {
          'quality': {'summary': 'QC passed', 'warnings': []},
          'preprocess': {'id': 'prep', 'summary': 'processed', 'warnings': []},
          if (!failed) 'fit': {'id': 'f1', 'summary': 'fit', 'warnings': []},
        },
        if (failed) 'error': {'op': 'fit', 'message': 'review width'},
      }
    };

class _Api extends Api {
  _Api() : super('http://localhost');
  final calls = <Map>[];
  bool mismatch = false;
  Map? saved;
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    expect(path, workflowPath);
    calls.add(jsonDecode(jsonEncode(body)));
    final action = body['action'];
    final src = {
      'project': 'p',
      'asset': mismatch ? 'wrong' : 'a',
      'sha256': 'a' * 64
    };
    if (action == 'list')
      return {
        'templates': [_flow()],
        'runs': [
          for (final key in ['r1', 'r2'])
            {
              'id': key,
              'title': 'Test fit',
              'version': 1,
              'asset': 'a',
              'updated': '2026',
              'total': 3,
              'completed': key == 'r1' ? 2 : 3,
              if (key == 'r1') 'failed': 'fit'
            },
        ],
      };
    if (action == 'method_catalog')
      return {
        ...src,
        'methods': [
          {'id': 'm', 'title': 'Template', 'version': 2, 'operation': 'fit'}
        ]
      };
    if (action == 'draft_method' || action == 'preflight') {
      expect(body['asset'], 'a');
      expect(body['asset_sha256'], 'a' * 64);
      return {
        'spec': body['spec'] ?? _spec(fromTemplate: body['template'] != null),
        'target': {
          ...src,
          'name': 'A.csv',
          'sample': 'Quartz',
          'kind': 'uvvis',
          'channel': 0,
          'axis': 'nm',
          'unit': 'counts',
          'channel_name': 'A',
          'limits': [300, 800],
          'points': 501
        },
        'nodes': [
          {
            'op': 'fit',
            'parent': 'preprocess',
            'points': 71,
            'limits': [420, 490]
          }
        ],
        'title': body['template'] != null ? 'Template' : '',
        'warnings': [],
        'free_bytes': 1024,
        'planned_results': 2,
      };
    }
    if (action == 'save') {
      saved = body['spec'];
      final canonical = Map<String, dynamic>.from(saved!);
      if (canonical.containsKey('basis')) {
        final proof = canonical.remove('basis');
        canonical['basis'] = proof;
      }
      return {..._flow(), 'spec': canonical, 'title': body['title']};
    }
    if (action == 'inspect_runs')
      return {
        'project': 'p',
        'records': [
          for (final id in body['runs'])
            {
              'name': 'A.csv',
              'run': _run(id, failed: id == 'r1'),
              'attempts': [
                if (id == 'r1')
                  {
                    'updated': '2026',
                    'title': 'Test fit',
                    'version': 1,
                    'revision': 3,
                    'message': 'review width',
                    'op': 'fit',
                    'options': {'width': 100},
                    'upstream': {'preprocess': 'prep'},
                  }
              ],
              'versions': {
                'preprocess': {
                  'result': 'prep',
                  'version': 3,
                  'sha256': 'b' * 64
                }
              },
            }
        ]
      };
    if (action == 'status') return _run(body['run'], failed: true);
    if (action == 'retry') {
      expect(body['run'], 'r1');
      expect(body['revision'], 4);
      expect(body['node'], 'fit');
      expect(body['asset_sha256'], 'a' * 64);
      return {..._run('r1'), 'revision': 5};
    }
    throw StateError('Unexpected action $action');
  }
}

class _Group extends Api {
  _Group() : super('http://localhost');
  final calls = <Map>[];
  Map<String, dynamic> row(String id) => {
        'project': 'p',
        'asset': id,
        'sha256': id * 64,
        'review': 'review-$id',
        'name': '$id.csv',
        'sample': 'Q',
        'axis': 'nm',
        'channel': 'A',
        'unit': 'counts',
        'limits': [300, 800],
        'reason': '',
        'status': 'pending',
        'run': 'run-$id',
        'revision': 1,
        'steps': 0,
        'warnings': [],
        'replaced': []
      };
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    calls.add(body);
    if (body['action'] == 'list') return {'groups': []};
    if (body['action'] == 'catalog')
      return {
        'review': 'source-v1',
        'template': 'flow',
        'free_bytes': 120000,
        'items': [
          for (final id in ['a', 'b', 'c']) row(id)
        ]
      };
    if (body['action'] == 'start')
      return {
        'id': 'g',
        'project': 'p',
        'flow': _flow(),
        'items': [row('a'), row('b')]
      };
    throw StateError(body['action']);
  }
}

Future<void> _tap(WidgetTester t, Finder f) async {
  await t.ensureVisible(f);
  await t.pumpAndSettle();
  await t.tap(f);
  await t.pumpAndSettle();
}

Future<void> _key(WidgetTester t, String id) =>
    _tap(t, find.byKey(ValueKey(id)));
Future<void> _open(WidgetTester t, _Api api,
    {bool english = false,
    Size size = const Size(1366, 768),
    Directory? drafts,
    String? initialRunId}) async {
  await t.binding.setSurfaceSize(size);
  addTearDown(() => t.binding.setSurfaceSize(null));
  await t.pumpWidget(MaterialApp(
      key: UniqueKey(),
      theme: buildTheme(english ? Tok.dark : Tok.light,
          english ? Brightness.dark : Brightness.light),
      home: Scaffold(
          body: Builder(
              builder: (ctx) => TextButton(
                  onPressed: () => showDialog<String>(
                      context: ctx,
                      builder: (_) => WorkflowDialog(
                          api: api,
                          project: 'p',
                          assets: [_asset],
                          english: english,
                          draftDirectory: drafts,
                          active: 'a',
                          reviewedResult: _result,
                          initialRunId: initialRunId)),
                  child: const Text('open'))))));
  await _tap(t, find.text('open'));
}

void main() {
  test(
      'object order is immaterial but changed bounds and channel invalidate descendants',
      () {
    final original = _spec(), other = _spec();
    final last = other['nodes'].last;
    last['options'] = {'hi': 490, 'lo': 420.0, 'max_peaks': 1};
    expect(workflowAffected(original, other), isEmpty);
    last['options']['lo'] = 421;
    expect(workflowAffected(original, other), {'fit'});
    other['channel'] = 1;
    expect(workflowAffected(original, other),
        containsAll(['source', 'quality', 'preprocess', 'fit']));
  });

  testWidgets('workflow controls at effective desktop sizes and scales',
      (t) async {
    final api = _Api();
    addTearDown(api.close);
    for (final en in [false, true]) {
      await _open(t, api, english: en);
      for (final physical in const [
        Size(1366, 768),
        Size(1920, 1080),
        Size(2560, 1440)
      ]) {
        for (final scale in [1.0, 1.25, 1.5, 2.0]) {
          await t.binding.setSurfaceSize(physical / scale);
          await t.pumpAndSettle();
          expect(find.byKey(const Key('workflow-check')).hitTestable(),
              findsOneWidget);
          expect(find.byKey(const Key('workflow-history')).hitTestable(),
              findsOneWidget);
          expect(t.takeException(), isNull, reason: '$physical at $scale');
        }
      }
    }
  });

  testWidgets(
      'opening a run from the task center loads its checkpoint without advancing it',
      (t) async {
    final api = _Api();
    addTearDown(api.close);
    await _open(t, api, initialRunId: 'r1');
    expect(api.calls.map((e) => e['action']), ['list', 'status']);
    expect(api.calls.last['run'], 'r1');
    expect(find.byKey(const Key('workflow-failed-node')), findsOneWidget);
    expect(find.text('重试失败步'), findsOneWidget);
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'filtered selection shows the exact reviewed set, cancellation does not submit',
      (t) async {
    final api = _Group();
    addTearDown(api.close);
    await t.binding.setSurfaceSize(const Size(820, 650));
    addTearDown(() => t.binding.setSurfaceSize(null));
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: WorkflowGroupsDialog(
                api: api,
                project: 'p',
                anchor: 'a',
                flow: _flow(),
                english: true))));
    await t.pumpAndSettle();
    await _tap(t, find.text('Q · b.csv'));
    await t.enterText(find.byType(TextField), 'c.csv');
    await t.pumpAndSettle();
    await _tap(t, find.text('Create task'));
    expect(find.byKey(const Key('workflow-selected-b')), findsOneWidget);
    expect(find.byKey(const Key('workflow-selected-c')), findsNothing);
    await _tap(t, find.text('Back to selection'));
    expect(api.calls.where((e) => e['action'] == 'start'), isEmpty);
    await _tap(t, find.text('Create task'));
    await _key(t, 'workflow-confirm-group');
    final request = api.calls.singleWhere((e) => e['action'] == 'start');
    expect(request['review'], 'source-v1');
    expect(request['items'], [
      {'project': 'p', 'asset': 'a', 'review': 'review-a'},
      {'project': 'p', 'asset': 'b', 'review': 'review-b'},
    ]);
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'reviewed result, scoped method draft and read-only preflight on English dark theme',
      (t) async {
    final api = _Api();
    addTearDown(api.close);
    await _open(t, api, english: true, size: const Size(904, 620));
    await _key(t, 'workflow-method');
    await _key(t, 'workflow-from-result');
    expect(api.calls.last['version'], 3);
    expect(api.calls.last['result_sha256'], 'c' * 64);
    expect(find.textContaining('420 – 490 · 71 points'), findsOneWidget);
    await _key(t, 'workflow-apply-method');
    expect(find.text('Peak fit · Workflow'), findsOneWidget);
    expect(api.saved, isNull);
    await _key(t, 'workflow-check');
    expect(api.calls.last['action'], 'preflight');
    await _tap(t, find.text('Back to editor'));
    await _tap(t, find.text('Save template'));
    expect(api.saved!['basis']['result_sha256'], 'c' * 64);
    expect(
        t
            .widget<FilledButton>(find.widgetWithText(FilledButton, 'Run all'))
            .onPressed,
        isNotNull);
    expect(api.saved!['nodes'].last['options']['lo'], 420);
    expect(api.calls.any((e) => e['action'] == 'start'), isFalse);
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'method template, editing, undo and redo retain the source and draft but no old results',
      (t) async {
    final api = _Api();
    addTearDown(api.close);
    final draft = Directory.systemTemp.createTempSync('flow-studio-');
    addTearDown(() => draft.deleteSync(recursive: true));
    await _open(t, api, drafts: draft, size: const Size(1100, 820));
    await _key(t, 'workflow-method');
    await _key(t, 'workflow-method-m');
    expect(api.calls.last['template'], 'm');
    await _key(t, 'workflow-apply-method');
    await _tap(t, find.text('节点参数'));
    await t.enterText(find.widgetWithText(TextFormField, '横轴下限'), '430');
    await _tap(t, find.text('应用参数'));
    await _key(t, 'workflow-undo');
    await _key(t, 'workflow-check');
    expect(api.calls.last['spec']['nodes'].last['options']['lo'], 420);
    await _tap(t, find.text('返回编辑'));
    await _key(t, 'workflow-redo');
    await _tap(t, find.text('关闭'));
    await _tap(t, find.text('保留草稿'));
    await _open(t, api, drafts: draft, size: const Size(1100, 820));
    await _tap(t, find.text('恢复草稿'));
    await _key(t, 'workflow-check');
    final spec = api.calls.last['spec'];
    expect(spec['nodes'].last['options']['lo'], 430);
    expect(spec['basis']['origin'], 'template');
    expect(spec.containsKey('done'), isFalse);
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'compare two runs, copy without results, then retry only the failed step',
      (t) async {
    final api = _Api();
    addTearDown(api.close);
    await _open(t, api, size: const Size(720, 580));
    Future<void> choose({bool pair = false}) async {
      await _key(t, 'workflow-history');
      await _key(t, 'workflow-history-r1');
      if (pair) await _key(t, 'workflow-history-r2');
      await _key(t, 'workflow-history-open');
    }

    await choose(pair: true);
    expect(find.text('任务对照'), findsOneWidget);
    expect(find.text('失败记录与原参数'), findsOneWidget);
    expect(find.byKey(const Key('workflow-resume-run')), findsNothing);
    await _tap(t, find.text('关闭').last);
    await choose();
    await _key(t, 'workflow-copy-run');
    expect(find.text('运行全部'), findsOneWidget);
    expect(find.text('重试失败步'), findsNothing);
    expect(api.calls.any((v) => v['action'] == 'start'), isFalse);
    await choose();
    await _key(t, 'workflow-resume-run');
    await _key(t, 'workflow-failed-node');
    await _tap(t, find.text('重试失败步'));
    expect(api.calls.last['action'], 'retry');
    expect(find.text('已完成'), findsOneWidget);
    expect(t.takeException(), isNull);
  });

  testWidgets('wrong source response cannot create or overwrite a recipe',
      (t) async {
    final api = _Api();
    addTearDown(api.close);
    await _open(t, api, size: const Size(630, 510));
    await t.enterText(find.byType(TextField).first, 'safe template');
    api.mismatch = true;
    await _key(t, 'workflow-method');
    expect(api.calls.last['action'], 'method_catalog');
    expect(find.textContaining('响应来自其他原件'), findsOneWidget);
    expect(find.text('safe template'), findsOneWidget);
    expect(api.saved, isNull);
    expect(t.takeException(), isNull);
  });
}
