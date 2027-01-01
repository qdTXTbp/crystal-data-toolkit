import 'dart:async';
import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/batch_dialog.dart';
import 'package:crystal_ui/ui/command_registry.dart';
import 'package:crystal_ui/ui/spectrum_sessions.dart';
import 'package:crystal_ui/ui/studio_hub.dart';
import 'package:crystal_ui/ui/studio_tasks.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

class _Api extends Api {
  _Api() : super('http://localhost');
  final log = <Map<String, dynamic>>[];
  bool mismatch = false, failSubmit = false, failList = false;
  Completer<void>? hold;
  final statuses = <String, Map<String, String>>{
    'old': {'a': 'done', 'b': 'failed', 'c': 'cancelled'},
    'pending': {'a': 'done', 'b': 'pending', 'c': 'pending'}
  };
  Map job(String key) => {
        'id': key,
        'project': 'p',
        'template': 'temp',
        'title': '相同条件',
        'version': 3,
        'items': [
          for (final e in statuses[key]!.entries)
            {
              'asset': e.key,
              'name': '${e.key}.csv',
              'status': e.value,
              if (e.value == 'done') 'result': 'r-${e.key}',
              if (e.value == 'failed') 'error': '资料变化'
            }
        ]
      };
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    expect(body['project'], 'p');
    log.add({...body});
    if (path == '/api/desktop/workflows') {
      expect(body['action'], 'list');
      return {
        'runs': [
          {
            'id': 'wf-2',
            'asset': 'b',
            'title': '流程验证',
            'version': 2,
            'updated': '11:35',
            'total': 3,
            'completed': 1,
            'failed': 'fit'
          }
        ]
      };
    }
    expect(path, batchPath);
    final id = body['job'];
    switch (body['action']) {
      case 'list':
        if (failList) throw StateError('batch unavailable');
        return {
          'plan_protocol': 1,
          'project': 'p',
          'templates': [
            {'id': 'temp', 'title': '相同条件', 'version': 3}
          ],
          'jobs': [
            for (final id in statuses.keys)
              {
                'id': id,
                'title': '记录 $id',
                'template': 'temp',
                'version': 3,
                'done': 1,
                'total': 3,
                'created': '11:35',
                'failed': id == 'old' ? 1 : 0,
                'pending': id == 'pending' ? 2 : 0,
                'cancelled': id == 'old' ? 1 : 0,
                'operation': 'peaks'
              }
          ]
        };
      case 'status':
        return {
          ...job(id),
          if (body['details'] == true)
            'spec': {
              'options': {
                'range': id == 'old' ? [400, 480] : [420, 470]
              }
            }
        };
      case 'preview':
        return {
          'spec': {
            'operation': 'peaks',
            'options': {'threshold': 2}
          },
          'items': [
            for (final id in ['a', 'b', 'c', 'other'])
              {
                'id': id,
                'name': '$id.csv',
                'reason': id == 'other' ? '单位不同' : '',
                'axis': 'nm',
                'range': [200, 700],
                'unit': 'counts'
              }
          ]
        };
      case 'plan':
        final ids = body['assets'] as List;
        return {
          ...body,
          'protocol': 1,
          'sample': '选区试验',
          'operation': 'peaks',
          'version': 3,
          'title': '相同条件',
          'source_bytes': 2048,
          'free_bytes': 8192,
          'expected_records': ids.length * 2,
          'review_sha256': 'hash',
          'items': [
            for (final id in ids)
              {
                'id': mismatch ? 'other' : id,
                'name': '$id.csv',
                'kind': 'uvvis',
                'bytes': 128,
                'channel': 0,
                'channel_name': '蓝光',
                'x_unit': 'nm',
                'y_unit': 'counts',
                'range': [410, 456],
                'preparation_range': [390, 650],
                'proof_sha256': 'file-$id',
                if (body['from_job'] != null)
                  'previous': {
                    'status': statuses[body['from_job']]![id],
                    if (id == 'b') 'error': '资料变化'
                  }
              }
          ]
        };
      case 'submit':
        expect(body['review_sha256'], 'hash');
        if (failSubmit) throw StateError('preflight changed');
        if (body['intent'] == 'resume') return job(body['from_job']);
        statuses['new'] = {for (final k in body['assets']) k: 'pending'};
        return job('new');
      case 'step':
        final entry =
            statuses[id]!.entries.firstWhere((e) => e.value == 'pending');
        expect(body['reviewed_item'],
            {'id': entry.key, 'proof_sha256': 'file-${entry.key}'});
        if (hold != null) await hold!.future;
        statuses[id]![entry.key] = 'done';
        return job(id);
      case 'cancel':
        statuses[id]!.updateAll((k, v) => v == 'pending' ? 'cancelled' : v);
        return job(id);
      default:
        throw StateError('Unchecked batch call: $body');
    }
  }
}

Future<void> open(WidgetTester t, _Api api,
    {Set<String>? selection, String? job, bool en = false}) async {
  await t.pumpWidget(MaterialApp(
      theme: en ? ThemeData.dark() : ThemeData.light(),
      home: Scaffold(
          body: BatchDialog(
              api: api,
              project: 'p',
              initialJob: job,
              english: en,
              initialSelection: selection))));
  await t.pumpAndSettle();
}

Future<void> tap(WidgetTester t, String label) async {
  await t.ensureVisible(find.text(label).last);
  await t.tap(find.text(label).last);
  await t.pumpAndSettle();
}

Future<void> showTasks(WidgetTester t, _Api api, ValueChanged<Object?> onClose,
    {bool en = false}) async {
  final sessions = SpectrumSessions(api, () => null, (_) {});
  addTearDown(sessions.dispose);
  await t.pumpWidget(MaterialApp(home: Builder(builder: (ctx) {
    final hub = StudioHub(
        execute: (_) async {},
        current: () => const CommandContext(),
        report: (_) {},
        isEnglish: () => en,
        context: () => ctx);
    return Scaffold(
        body: TextButton(
            onPressed: () async {
              onClose(await showDialog<Object>(
                  context: ctx,
                  builder: (_) => StudioTasks(
                      hub: hub,
                      sessions: sessions,
                      names: const {'fit': '拟合', 'peaks': '找峰'},
                      project: 'p',
                      messages: const [],
                      history: [
                        for (final i in [1, 2])
                          {
                            'id': 'record-$i',
                            'asset': 'p-1',
                            'operation': 'peaks',
                            'params': {
                              'threshold': i,
                              'workspace': {
                                'range': [405, 476],
                                'source': {'x_unit': 'nm'}
                              },
                              'provenance': {
                                'version': i,
                                'request_id': 'temp-$i'
                              }
                            }
                          },
                      ])));
            },
            child: const Text('Tasks')));
  })));
  await tap(t, 'Tasks');
}

void main() {
  testWidgets('拖动样品行与预检顺序一致，取消和撤销不改勾选、不启动任务', (t) async {
    await t.binding.setSurfaceSize(const Size(1280,1100));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = _Api();
    addTearDown(api.close);
    await open(t, api, selection: {'a','b','c'});
    final a = find.text('a.csv'), b = find.text('b.csv'), c = find.text('c.csv');
    await t.ensureVisible(c);
    await t.pumpAndSettle();
    Future<void> move({bool cancel = false}) async {
      final start = t.getCenter(c), end = t.getCenter(a);
      final g = await t.startGesture(start);
      for (var step=1; step<=10; step++) {
        await g.moveTo(Offset.lerp(start,end,step/10)!);
        await t.pump(const Duration(milliseconds:24));
      }
      await t.pump(const Duration(milliseconds:400));
      if (cancel) await t.sendKeyEvent(LogicalKeyboardKey.escape);
      await g.up();
      await t.pumpAndSettle();
    }
    await move(cancel:true);
    expect(t.getCenter(c).dy, greaterThan(t.getCenter(b).dy));
    await move();
    expect(t.getCenter(c).dy, lessThan(t.getCenter(a).dy));
    await t.sendKeyDownEvent(LogicalKeyboardKey.controlLeft);
    await t.sendKeyEvent(LogicalKeyboardKey.keyZ);
    await t.pumpAndSettle();
    expect(t.getCenter(c).dy, greaterThan(t.getCenter(b).dy));
    await t.sendKeyEvent(LogicalKeyboardKey.keyY);
    await t.sendKeyUpEvent(LogicalKeyboardKey.controlLeft);
    await t.pumpAndSettle();
    await tap(t, '开始批处理');
    expect(api.log.last['action'], 'plan');
    expect(api.log.last['assets'], ['c','a','b']);
    expect(api.log.where((v)=>v['action']=='submit'),isEmpty);
  });
  testWidgets(
      'two batch histories compare stored details without any computation',
      (t) async {
    final api = _Api();
    await showTasks(t, api, (_) {});
    await t.enterText(find.byType(TextField), '记录');
    await t.pumpAndSettle();
    await t.tap(find.byType(Checkbox).first);
    await t.pumpAndSettle();
    await t.tap(find.byType(Checkbox).last);
    await t.pumpAndSettle();
    await tap(t, '比较 (2/2)');
    expect(find.text('b.csv  ·  b › 状态'), findsOneWidget);
    expect(find.text('方法 › 参数 › 范围'), findsOneWidget);
    expect(api.log.where((v) => v['action'] == 'status').map((e) => e['job']),
        ['old', 'pending']);
    expect(
        api.log.every((v) =>
            v['action'] == 'list' ||
            v['action'] == 'status' && v['details'] == true),
        isTrue);
  });

  testWidgets(
      'selected IDs and review order are exact, cancelling review writes nothing',
      (t) async {
    final api = _Api();
    await open(t, api, selection: {'b', 'other'});
    expect(find.textContaining('已选 1 份'), findsOneWidget);
    await tap(t, '开始批处理');
    expect(api.log.last['assets'], ['b']);
    expect(find.textContaining('390 – 650 nm'), findsOneWidget);
    expect(find.textContaining('410 – 456 nm'), findsOneWidget);
    expect(find.textContaining('8.00 KiB'), findsOneWidget);
    await tap(t, '返回核对');
    expect(api.log.last['action'], 'plan');
    await tap(t, '开始批处理');
    await tap(t, '确认运行');
    expect(api.statuses['new'], {'b': 'done'});
    expect(find.textContaining('成功 1'), findsOneWidget);
  });

  testWidgets('new protocol is opt-in even at narrow width in English',
      (t) async {
    t.view.physicalSize = const Size(440, 620);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.resetDevicePixelRatio);
    addTearDown(t.view.resetPhysicalSize);
    final api = _Api();
    await open(t, api, en: true);
    expect(
        t
            .widget<FilledButton>(
                find.widgetWithText(FilledButton, 'Start batch'))
            .onPressed,
        isNull);
    await tap(t, 'Select compatible (3)');
    await tap(t, 'Start batch');
    expect(find.textContaining('Review batch · 3 files'), findsOneWidget);
    await tap(t, 'Confirm and run');
    expect(api.statuses['new'], {'a': 'done', 'b': 'done', 'c': 'done'});
    expect(t.takeException(), isNull);
  });

  testWidgets('stale plans are blocked before stepping', (t) async {
    final api = _Api()..mismatch = true;
    await open(t, api, selection: {'b'});
    await tap(t, '开始批处理');
    expect(find.textContaining('确认清单与选择不一致'), findsOneWidget);
    expect(api.log.last['action'], 'plan');
    api.mismatch = false;
    api.failSubmit = true;
    await tap(t, '开始批处理');
    await tap(t, '确认运行');
    expect(api.log.last['action'], 'submit');
    expect(find.textContaining('preflight changed'), findsOneWidget);
  });

  testWidgets(
      'single retry does not change original failures or successful outputs',
      (t) async {
    final api = _Api();
    await open(t, api, job: 'old');
    await t.tap(find.text('单项重试').first);
    await t.pumpAndSettle();
    expect(api.log.last['intent'], 'retry');
    expect(api.log.last['assets'], ['b']);
    expect(api.log.last['from_job'], 'old');
    await tap(t, '确认运行');
    expect(api.statuses['new'], {'b': 'done'});
    expect(api.statuses['old'], {'a': 'done', 'b': 'failed', 'c': 'cancelled'});
    await tap(t, '复用此集合 (1)');
    expect(api.log.last['intent'], 'copy');
    expect(api.log.last['from_job'], 'new');
    expect(api.log.last['assets'], ['b']);
    await tap(t, '返回核对');
  });

  testWidgets('pause resumes pending files only with fresh review', (t) async {
    final api = _Api()..hold = Completer<void>();
    await open(t, api, job: 'pending');
    await tap(t, '继续未完成项');
    expect(api.log.last['assets'], ['b', 'c']);
    await tap(t, '确认运行');
    await tap(t, '暂停');
    api.hold!.complete();
    await t.pumpAndSettle();
    expect(api.statuses['pending']!['c'], 'pending');
    await tap(t, '继续未完成项');
    expect(api.log.last['assets'], ['c']);
    await tap(t, '确认运行');
    expect(api.statuses['pending']!['c'], 'done');
    expect(api.statuses.containsKey('new'), isFalse);
  });

  testWidgets(
      'finishing current file while cancellation dialog is open waits for consent',
      (t) async {
    final api = _Api()..hold = Completer<void>();
    await open(t, api, job: 'pending');
    await tap(t, '继续未完成项');
    await tap(t, '确认运行');
    await tap(t, '取消剩余项');
    api.hold!.complete();
    await t.pumpAndSettle();
    expect(api.statuses['pending']!['b'], 'done');
    expect(api.statuses['pending']!['c'], 'pending');
    await tap(t, '确认取消');
    expect(api.statuses['pending']!['c'], 'cancelled');
    expect(api.log.where((v) => v['action'] == 'step'), hasLength(1));
  });

  testWidgets('task list opens exact batches and workflow runs read-only',
      (t) async {
    final api = _Api();
    Object? choice;
    await showTasks(t, api, (v) => choice = v);
    await tap(t, '记录 old v3');
    expect(choice, ('batch', 'old'));
    await tap(t, 'Tasks');
    await tap(t, '流程验证 v2');
    expect(choice, ('workflow', 'wf-2'));
    expect(api.log.every((v) => v['action'] == 'list'), isTrue);
  });

  testWidgets(
      'a failed batch endpoint cannot hide workflow or archive comparison',
      (t) async {
    final api = _Api()..failList = true;
    await showTasks(t, api, (_) {});
    expect(find.textContaining('batch unavailable'), findsOneWidget);
    expect(find.text('流程验证 v2'), findsOneWidget);
    await t.enterText(find.byType(TextField), 'record-');
    await t.pumpAndSettle();
    expect(find.text('流程验证 v2'), findsNothing);
    await t.tap(find.byType(Checkbox).first);
    await t.pumpAndSettle();
    await t.tap(find.byType(Checkbox).last);
    await t.pumpAndSettle();
    await tap(t, '比较 (2/2)');
    expect(find.text('阈值'), findsOneWidget);
    expect(find.textContaining('1 处不同'), findsOneWidget);
    expect(find.textContaining('request_id'), findsNothing);
    expect(api.log.every((v) => v['action'] == 'list'), isTrue);
  });
}
