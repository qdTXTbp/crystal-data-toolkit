import 'dart:convert';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:crystal_ui/ui/batch_dialog.dart';
import 'package:crystal_ui/ui/workflows.dart';
import 'package:crystal_ui/ui/workflow_groups.dart';
import 'workflows_test.dart' show FlowApi;
import 'workflow_statistics_test.dart' show recipe;

class _Api extends FlowApi {
  int catalogs = 0, batches = 0;
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (path == groupPath) {
      if (body['action'] == 'list') return {'groups': []};
      expect(body['action'], 'catalog');
      catalogs++;
      return {'items': []};
    }
    if (path == batchPath) {
      batches++;
      expect(body['action'], 'list');
      return {'templates': [], 'jobs': []};
    }
    return super.postJson(path, body);
  }
}

Directory _draftFolder() {
  final dir = Directory.current.createTempSync('workflow-draft-test-');
  addTearDown(() {
    for (final f in dir.listSync(followLinks: false).whereType<File>()) {
      f.deleteSync();
    }
    dir.deleteSync();
  });
  return dir;
}

Future<void> _tap(WidgetTester t, String text) async {
  final button = find.text(text).last;
  await t.ensureVisible(button);
  await t.pumpAndSettle();
  await t.tap(button);
  await t.pumpAndSettle();
}

Future<void> _open(WidgetTester t, _Api api, Directory directory,
    {Map? spec, String hash = 'demo'}) async {
  await t.binding.setSurfaceSize(const Size(1400, 1200));
  addTearDown(() => t.binding.setSurfaceSize(null));
  await t.pumpWidget(MaterialApp(
    key: UniqueKey(),
    home: Scaffold(
        body: Builder(
            builder: (ctx) => TextButton(
                  onPressed: () => showDialog<String>(
                      context: ctx,
                      barrierDismissible: false,
                      builder: (_) => WorkflowDialog(
                          api: api,
                          project: 'P',
                          assets: [
                            {
                              'id': 'a',
                              'kind': 'raman',
                              'name': 'demo.csv',
                              'sha256': hash,
                              'metadata': {
                                'channels': ['A', 'B']
                              }
                            }
                          ],
                          draftDirectory: directory,
                          initialSpec: spec)),
                  child: const Text('open'),
                ))),
  ));
  await _tap(t, 'open');
}

void main() {
  testWidgets(
      'workflow keeps output, channel and positions for the same original only',
      (t) async {
    final api = _Api();
    final dir = _draftFolder();
    final spec = {
      'schema': 2,
      'kind': 'raman',
      'channel': 1,
      'nodes': [
        {'op': 'quality', 'from': 'source', 'options': {}},
        {
          'op': 'peaks',
          'from': 'quality',
          'options': {'threshold': 5}
        }
      ],
      'positions': {
        'quality': [170, 120]
      },
      'output': recipe['output']
    };
    await _open(t, api, dir, spec: spec);
    await t.enterText(find.byType(TextField).first, '拉曼草稿');
    await _tap(t, '关闭');
    await _tap(t, '继续编辑');
    expect(find.text('拉曼草稿'), findsOneWidget);
    await _tap(t, '关闭');
    await _tap(t, '保留草稿');
    expect(find.byType(WorkflowDialog), findsNothing);
    final draft = dir
        .listSync()
        .whereType<File>()
        .singleWhere((f) => f.path.endsWith('.json'));
    expect(jsonDecode(draft.readAsStringSync())['state']['spec'], spec);
    await _open(t, api, dir, hash: 'another');
    expect(find.text('恢复草稿'), findsNothing);
    await _tap(t, '关闭');
    await _open(t, api, dir);
    await _tap(t, '恢复草稿');
    expect(find.text('拉曼草稿'), findsOneWidget);
    expect(find.byKey(const ValueKey('workflow-move-quality')), findsOneWidget);
    await _tap(t, '保存模板');
    expect(api.flow!['spec'], spec);
    expect(draft.existsSync(), isFalse);
    expect(api.calls.where((c) => c['action'] == 'start'), isEmpty);
  });

  testWidgets('new workflow and back navigation both protect pending edits',
      (t) async {
    final api = _Api();
    final dir = _draftFolder();
    await _open(t, api, dir);
    await t.enterText(find.byType(TextField).first, '未保存');
    await _tap(t, '新建');
    await _tap(t, '继续编辑');
    expect(find.text('未保存'), findsOneWidget);
    await t.binding.handlePopRoute();
    await t.pumpAndSettle();
    await _tap(t, '放弃更改');
    expect(find.byType(WorkflowDialog), findsNothing);
    expect(dir.listSync(), isEmpty);
  });

  testWidgets(
      'no group template leads back to configuration then batch selection',
      (t) async {
    final api = _Api();
    await _open(t, api, _draftFolder());
    await _tap(t, '多样品工作流');
    await _tap(t, '返回科研工作流设置模板');
    await t.enterText(find.byType(TextField).first, '多样品方案');
    await _tap(t, '保存模板并返回多样品工作流');
    expect(api.flow!['title'], '多样品方案');
    expect(api.catalogs, 1);
    expect(find.byType(WorkflowGroupsDialog), findsOneWidget);
    expect(find.text('选中可用项'), findsOneWidget);
  });

  testWidgets('batch keeps its own template list after workflow returns',
      (t) async {
    int visits = 0;
    final api = _Api();
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: BatchDialog(
                api: api,
                project: 'P',
                openWorkflow: () async {
                  visits++;
                }))));
    await t.pumpAndSettle();
    await _tap(t, '前往科研工作流');
    expect(visits, 1);
    expect(api.batches, 2);
    expect(find.text('还没有批量分析模板'), findsOneWidget);
  });
}
