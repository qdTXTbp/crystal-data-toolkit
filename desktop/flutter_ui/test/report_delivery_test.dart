import 'dart:convert';
import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/print_proof.dart';
import 'package:crystal_ui/ui/report_dialog.dart';
import 'package:crystal_ui/ui/report_exchange.dart';
import 'package:crystal_ui/ui/workflow_groups.dart';
import 'workflow_groups_test.dart' show GroupApi;
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

const _revision =
    '0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef';
const _project = '研究样品-01', _job = 'job-记录-07';
const _sourceLabel = 'A-蓝色-741.csv', _title = '原始报告 甲';
const _output = [
  {
    'op': 'statistics',
    'from': 'peaks',
    'options': {
      'group_by': 'temperature_c',
      'window': [420, 490]
    }
  },
  {
    'op': 'layout',
    'from': 'statistics',
    'options': {'width': 90, 'dpi': 300}
  },
  {
    'op': 'report',
    'from': 'layout',
    'options': {'kind': 'comparison'}
  },
  {
    'op': 'export',
    'from': 'report',
    'options': {
      'formats': ['html', 'pdf']
    }
  }
];
Map<String, dynamic> _spec(String op, {bool grouped = false}) => {
      'kind': 'raman',
      'channel': 0,
      'nodes': [
        {'op': 'quality'},
        {'op': op}
      ],
      if (grouped) 'output': _output,
    };
Map _run(String op, {bool grouped = false}) => {
      'id': '任务-二',
      'project': _project,
      'items': [
        {
          'axis': 'Raman cm⁻¹',
          'name': _sourceLabel,
          'status': 'done',
          'sample': _project
        }
      ],
      'flow': {'spec': _spec(op, grouped: grouped)}
    };

class _Api extends Api {
  _Api() : super('http://localhost');
  final calls = <Map>[];
  bool disconnect = false, stale = false, waiting = false, cancelled = false;
  List<String> get actions => [for (final m in calls) m['action']];
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    calls.add(jsonDecode(jsonEncode(body)) as Map);
    final action = body['action'];
    if (path == reportTemplatePath) {
      expect(action, 'preview');
      return {
        'kind': 'raman',
        'channel': 0,
        'text': body['text'],
        'sha256': _revision,
        'output': _output,
        'summary': '原件数据保持中文'
      };
    }
    if (action == 'validate') return {'spec': body['spec']};
    expect(body['project'], _project);
    if (path == proofPath) {
      expect(body['revision'], _revision);
      switch (action) {
        case 'choose':
          return {
            'ticket': '票据',
            'path': 'X:/示例/研究结果.zip',
            'revision': stale ? 'old' : _revision
          };
        case 'discard':
          expect(body['ticket'], '票据');
          return {};
        case 'save':
          expect(body['ticket'], '票据');
          return {
            'job': _job,
            'status': 'queued',
            'message': '正在排队',
            'completed': 0,
            'total': 2
          };
      }
    }
    expect(path, reportPath);
    switch (action) {
      case 'statistics':
      case 'summary':
        return {
          'measure': '峰位',
          'completed': 1,
          'n': 1,
          'statistics_token': 'stat-1',
          'groups': [
            {'分组': '炉温 16', 'n': 1}
          ],
          'rows': [
            {'原件': _sourceLabel, '版本': 2, '编号': 'ID-123'}
          ],
          if (action == 'summary') ...{
            'token': _revision,
            'report_title': _title,
            'delivery_review': {
              'kind': 'workflow',
              'project': _project,
              'name': '样品-甲',
              'samples': 1,
              'assets': 1,
              'results': [
                {
                  'id': 'record-A12',
                  'file': _sourceLabel,
                  'method': 'peaks',
                  'name': '峰表',
                  'version': 2,
                  'warnings': ['复核温度'],
                  'range': [420, 490],
                  'x': 'cm⁻¹',
                  'points': 71
                }
              ],
              'revision': _revision,
              'formats': ['HTML', 'PDF'],
              'options': {'width': 90, 'dpi': 300},
              'skipped': 0
            }
          }
        };
      case 'export_cancel':
        expect(body['job'], _job);
        cancelled = true;
        return {'status': 'cancelling'};
      case 'export_status':
        expect(body['job'], _job);
        if (disconnect) {
          disconnect = false;
          throw StateError('服务未连接');
        }
        if (cancelled)
          return {'job': _job, 'status': 'cancelled', 'message': '服务已取消'};
        if (waiting)
          return {
            'job': _job,
            'status': 'running',
            'message': '正在写入图表',
            'completed': 1,
            'total': 2
          };
        return {
          'job': _job,
          'status': 'done',
          'result': {
            'exported': 1,
            'skipped': 0,
            'reused': 1,
            'path': 'X:/示例/研究结果.zip'
          }
        };
      default:
        throw StateError('Unexpected report action $action');
    }
  }
}

Future<void> _open(WidgetTester t, Widget dialog,
    {Size size = const Size(1366, 768),
    double dpi = 2,
    double textScale = 1.2,
    bool dark = true,
    ValueChanged<Object?>? done}) async {
  t.view.devicePixelRatio = dpi;
  t.view.physicalSize = size;
  addTearDown(t.view.resetDevicePixelRatio);
  addTearDown(t.view.resetPhysicalSize);
  await t.pumpWidget(MaterialApp(
      theme: buildTheme(dark ? Tok.dark : Tok.light,
          dark ? Brightness.dark : Brightness.light),
      builder: (context, child) => MediaQuery(
          data: MediaQuery.of(context)
              .copyWith(textScaler: TextScaler.linear(textScale)),
          child: child!),
      home: Scaffold(
          body: Builder(
              builder: (context) => TextButton(
                  onPressed: () async {
                    final result = await showDialog<Object?>(
                        context: context,
                        barrierDismissible: false,
                        builder: (_) => dialog);
                    done?.call(result);
                  },
                  child: const Text('Launch'))))));
  await t.tap(find.text('Launch'));
  await t.pumpAndSettle();
  expect(t.takeException(), isNull);
}

Finder _key(String name) => find.byKey(ValueKey(name));
bool _enabled(WidgetTester t, String name) =>
    t.widget<ButtonStyleButton>(_key(name)).onPressed != null;
Future<void> _tap(WidgetTester t, Finder f) async {
  await t.ensureVisible(f);
  await t.pumpAndSettle();
  expect(f.hitTestable(), findsOneWidget);
  await t.tap(f);
  await t.pumpAndSettle();
  expect(t.takeException(), isNull);
}

Future<void> _fill(WidgetTester t, Finder f, String value) async {
  await t.ensureVisible(f);
  await t.pumpAndSettle();
  await t.enterText(f, value);
  await t.pumpAndSettle();
}

void main() {
  testWidgets('Open the group report from a 200% window after reviewing inputs',
      (t) async {
    final api = GroupApi();
    await _open(
        t,
        WorkflowGroupsDialog(
            api: api,
            project: 'p0',
            anchor: 'a0',
            flow: api.flow,
            english: true));
    await _tap(t, find.text('Select eligible'));
    await _tap(t, find.text('Create task'));
    await _tap(t, find.text('Run pending items'));
    await _tap(t, find.text('Confirm this sample'));
    await _tap(t, find.text('Run pending items'));
    await _tap(t, find.text('Statistics and publication'));
    expect(find.byType(ReportDialog), findsOneWidget);
    expect(find.text('Peak finding'), findsOneWidget);
    await _tap(t, _key('report-preview'));
    expect(find.text('Completed 2/2'), findsOneWidget);
    expect(api.calls.last['group'], 'g');
    expect(api.calls.last['action'], 'summary');
  });

  testWidgets(
      'English setup on a 200% display validates before changing a template',
      (t) async {
    final api = _Api();
    Object? saved;
    await _open(
        t,
        ReportDialog(_run('peaks'), api,
            english: true, setup: true, single: true, newStatistics: true),
        done: (value) => saved = value);
    expect(_key('report-apply').hitTestable(), findsOneWidget);
    await _tap(t, _key('report-apply'));
    expect(find.textContaining('Enter a peak window').hitTestable(),
        findsOneWidget);
    expect(api.calls, isEmpty);
    final fields = find.byType(TextFormField);
    await _fill(t, fields.first, '490');
    await _fill(t, fields.last, '420');
    await _tap(t, _key('report-apply'));
    expect(find.textContaining('in increasing order').hitTestable(),
        findsOneWidget);
    expect(api.calls, isEmpty);
    await _fill(t, fields.first, '420');
    await _fill(t, fields.last, '490');
    await _tap(t, find.text('Temperature (°C)'));
    await _tap(t, find.text('Supplementary table'));
    await _tap(t, find.text('PDF'));
    await _tap(t, find.text('Monochrome'));
    await _tap(t, _key('report-apply'));
    final out = saved as List;
    expect(api.actions, ['validate']);
    expect(out[0]['options'], {
      'group_by': 'temperature_c',
      'window': [420, 490]
    });
    expect(out[1]['options']['mono'], true);
    expect(out[2]['options'], {'kind': 'supplement'});
    expect(out[3]['options']['formats'], ['html', 'pdf']);
  });

  testWidgets(
      'English gem controls keep the exact data field and invalidate stale previews',
      (t) async {
    final api = _Api();
    await _open(t, ReportDialog(_run('gem'), api, english: true),
        dark: false, size: const Size(1920, 1080), dpi: 1.5);
    expect(find.text('Gem observation'), findsOneWidget);
    await _tap(t, _key('report-preview'));
    expect(api.calls.single['field'], '相对密度');
    expect(api.calls.single['review_delivery'], true);
    expect(_enabled(t, 'report-export'), isTrue);
    expect(find.text(_sourceLabel), findsOneWidget);
    expect(find.text(_title), findsOneWidget);
    await _tap(t, _key('report-gem-field'));
    await t.tap(find.text('Measured birefringence').last);
    await t.pumpAndSettle();
    expect(_enabled(t, 'report-export'), isFalse);
    expect(find.text(_title), findsNothing);
    await _tap(t, find.byType(Checkbox));
    await _tap(t, _key('report-preview'));
    expect(api.calls.last['field'], '双折射实测值');
    expect(api.calls.last['confirmed'], true);
    await _tap(t, find.text('Word'));
    expect(_enabled(t, 'report-export'), isFalse);
    expect(api.actions, ['summary', 'summary']);
  });

  testWidgets(
      '200% group review verifies output and destination before save, then reconnects to the same job',
      (t) async {
    final api = _Api()..disconnect = true;
    await _open(
        t, ReportDialog(_run('peaks', grouped: true), api, english: true));
    for (final action in [
      'report-statistics',
      'report-preview',
      'report-export'
    ]) {
      expect(_key(action).hitTestable(), findsOneWidget);
    }
    expect(_enabled(t, 'report-preview'), isFalse);
    expect(_enabled(t, 'report-export'), isFalse);
    await _tap(t, find.byType(Checkbox));
    await _tap(t, _key('report-statistics'));
    expect(find.text('炉温 16'), findsOneWidget);
    expect(_enabled(t, 'report-preview'), isTrue);
    expect(_enabled(t, 'report-export'), isFalse);
    await _tap(t, _key('report-preview'));
    expect(api.calls.last['statistics_token'], 'stat-1');
    expect(api.calls.last['group'], '任务-二');
    expect(api.calls.last['confirmed'], isTrue);
    expect(api.calls.last.containsKey('style'), isFalse);
    await _tap(t, _key('report-export'));
    expect(find.text('Review export'), findsOneWidget);
    expect(find.text('X:/示例/研究结果.zip'), findsOneWidget);
    expect(api.actions, ['statistics', 'summary', 'choose']);
    await _tap(t, _key('proof-cancel'));
    expect(api.actions.last, 'discard');
    expect(_enabled(t, 'report-export'), isTrue);
    await _tap(t, _key('report-export'));
    await _tap(t, _key('proof-confirm'));
    expect(api.actions, [
      'statistics',
      'summary',
      'choose',
      'discard',
      'choose',
      'save',
      'export_status'
    ]);
    final config =
        api.calls.singleWhere((c) => c['action'] == 'save')['options'];
    expect(config['statistics_token'], 'stat-1');
    expect(config['confirmed'], true);
    expect(config['group'], '任务-二');
    expect(config.containsKey('token'), isFalse);
    expect(find.textContaining('服务未连接'), findsOneWidget);
    expect(_key('report-export'), findsNothing);
    await _tap(t, _key('report-reconnect'));
    expect(find.textContaining('Verified and reused 1'), findsOneWidget);
    expect(find.textContaining('研究结果.zip'), findsOneWidget);
    expect(api.actions.where((a) => a == 'save'), hasLength(1));
    expect(api.actions.where((a) => a == 'export_status'), hasLength(2));
    expect(_enabled(t, 'report-export'), isFalse);
  });

  testWidgets(
      'A stale save destination requires a new preview and never starts an export',
      (t) async {
    final api = _Api()..stale = true;
    await _open(
        t, ReportDialog(_run('preprocess'), api, english: true, single: true));
    await _tap(t, _key('report-preview'));
    expect(api.calls.single['single'], '任务-二');
    await _tap(t, _key('report-export'));
    expect(find.textContaining('destination does not match').hitTestable(),
        findsOneWidget);
    expect(api.actions, ['summary', 'choose']);
    expect(_enabled(t, 'report-export'), isFalse);
  });

  testWidgets(
      'A running export keeps its cancel button and server messages on a low window',
      (t) async {
    final api = _Api()..waiting = true;
    await _open(
        t, ReportDialog(_run('preprocess'), api, english: true, single: true));
    await _tap(t, _key('report-preview'));
    await _tap(t, _key('report-export'));
    await t.tap(_key('proof-confirm'));
    await t.pump();
    await t.pump(const Duration(milliseconds: 350));
    await t.pump(const Duration(milliseconds: 350));
    expect(find.textContaining('正在写入图表'), findsOneWidget);
    expect(_key('report-cancel-job').hitTestable(), findsOneWidget);
    await t.tap(_key('report-cancel-job'));
    await t.pump();
    await t.pump(const Duration(milliseconds: 350));
    await t.pumpAndSettle();
    expect(find.text('服务已取消'), findsOneWidget);
    expect(api.actions.where((a) => a == 'export_cancel'), hasLength(1));
    expect(api.actions.where((a) => a == 'save'), hasLength(1));
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'Template exchange keeps source fields and requires explicit review at 200%',
      (t) async {
    final api = _Api();
    Object? applied;
    await _open(
        t, ReportExchangeDialog(api: api, spec: _spec('peaks'), english: true),
        done: (result) => applied = result);
    final preview = _key('report-template-preview');
    await _tap(t, preview);
    expect(find.text('Paste a report template first.').hitTestable(),
        findsOneWidget);
    expect(api.calls, isEmpty);
    const raw = '{"id":"审核-01","kind":"raman","channel":0}';
    await _fill(t, _key('report-template-text'), raw);
    await _tap(t, preview);
    expect(find.text('原件数据保持中文'), findsOneWidget);
    expect(api.calls.single['text'], raw);
    expect(_enabled(t, 'report-template-apply'), isFalse);
    await _tap(t, find.byType(Checkbox));
    expect(_enabled(t, 'report-template-apply'), isTrue);
    await _fill(t, _key('report-template-text'), '$raw ');
    expect(_enabled(t, 'report-template-apply'), isFalse);
    await _tap(t, preview);
    await _tap(t, find.byType(Checkbox));
    await _tap(t, _key('report-template-apply'));
    expect(applied, _output);
    expect(api.actions, ['preview', 'preview']);
  });
}
