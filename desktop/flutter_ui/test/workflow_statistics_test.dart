import 'package:crystal_ui/ui/report_dialog.dart';
import 'package:crystal_ui/ui/workflows.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'report_dialog_test.dart' show ReportsApi;

class StatsApi extends ReportsApi {
  bool reject = false;
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    switch (body['action']) {
      case 'statistics':
      case 'summary':
        calls.add(body);
        if (reject) throw StateError('请重新执行统计节点');
        return {
          'completed': 2,
          'measure': '峰位',
          'n': body['confirmed'] ? 2 : 0,
          'statistics_token': 'stats-v2',
          'groups': [
            {'分组': '温度 °C 0', '有效 n': 2, '计入序号': '1,2'}
          ],
          'rows': [
            {'版本': 1, '结果 SHA-256': 'aaa'},
            {'版本': 2, '结果 SHA-256': 'bbb'}
          ],
          if (body['action'] == 'summary') ...{
            'token': 'report-v2',
            'report_title': '统计报告'
          }
        };
      case 'export_start':
        calls.add(body);
        return {
          'status': 'done',
          'result': {'exported': 2, 'skipped': 0, 'path': 'demo.zip'}
        };
    }
    return super.postJson(path, body);
  }
}

const recipe = {
  'nodes': [
    {'op': 'quality'},
    {'op': 'peaks'}
  ],
  'output': [
    {
      'op': 'statistics',
      'from': 'peaks',
      'options': {
        'group_by': 'temperature_c',
        'window': [8, 12]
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
        'formats': ['html']
      }
    }
  ]
};

void main() {
  testWidgets('drag to configure statistics, save and reopen graph', (t) async {
    await t.binding.setSurfaceSize(const Size(1250, 1060));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = StatsApi();
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: WorkflowDialog(api: api, project: 'P', assets: [
      {
        'id': 'a',
        'kind': 'raman',
        'name': 'A',
        'metadata': {
          'channels': ['counts']
        }
      }
    ]))));
    await t.pumpAndSettle();
    await t.enterText(find.byType(TextField).first, '温度组');
    await t.pumpAndSettle();
    final f = find.text('寻峰').first;
    await t.drag(f, t.getCenter(find.text('连接多样品统计')) - t.getCenter(f));
    await t.pumpAndSettle();
    expect(find.text('分组依据'), findsOneWidget);
    await t.tap(find.text('温度 °C'));
    await t.pumpAndSettle();
    await t.tap(find.text('应用输出节点'));
    await t.pumpAndSettle();
    expect(api.calls.where((c) => c['action'] == 'validate'), isEmpty);
    final fields = find.descendant(
        of: find.byType(ReportDialog), matching: find.byType(TextFormField));
    await t.enterText(fields.first, '8');
    await t.enterText(fields.last, '12');
    await t.pumpAndSettle();
    await t.tap(find.text('应用输出节点'));
    await t.pumpAndSettle();
    await t.tap(find.text('保存模板'));
    await t.pumpAndSettle();
    final branch = api.flow!['spec']['output'];
    expect(branch[0], (recipe['output'] as List).first);
    expect(branch[1]['from'], 'statistics');
    expect(branch[2]['options'].keys, ['kind']);
    expect(branch.toString(), isNot(contains('confirmed')));
    await t.tap(find.text('统计　温度 °C'));
    await t.pumpAndSettle();
    expect(find.text('8.0'), findsOneWidget);
    expect(find.text('12.0'), findsOneWidget);
    await t.tap(find.text('多样品统计节点'));
    await t.pumpAndSettle();
    await t.tap(find.text('应用输出节点'));
    await t.pumpAndSettle();
    final restored = api.calls.last['spec']['output'];
    expect(restored.length, 3);
    expect(restored[0]['from'], 'peaks');
    expect(restored[1]['options']['window'], [8, 12]);
  });

  testWidgets(
      'statistics preview and report use separate tokens, changes invalidate both',
      (t) async {
    await t.binding.setSurfaceSize(const Size(1180, 1000));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = StatsApi();
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: ReportDialog({
      'project': 'P',
      'id': 'G',
      'flow': {'spec': recipe}
    }, api))));
    Future<void> tap(String title) async {
      await t.tap(find.text(title));
      await t.pumpAndSettle();
    }

    bool getEnabled(String label) =>
        t
            .widget<ButtonStyleButton>(find
                .ancestor(
                    of: find.text(label),
                    matching: find.bySubtype<ButtonStyleButton>())
                .first)
            .onPressed !=
        null;
    expect(getEnabled('预览汇总'), isFalse);
    await tap('执行统计');
    expect(api.calls.single, {
      'project': 'P',
      'group': 'G',
      'action': 'statistics',
      'confirmed': false
    });
    expect(getEnabled('导出对照包'), isFalse);
    await t.tap(find.byType(Checkbox));
    await t.pumpAndSettle();
    expect(getEnabled('预览汇总'), isFalse);
    await tap('执行统计');
    expect(find.text('温度 °C 0'), findsOneWidget);
    expect(find.text('结果 SHA-256'), findsOneWidget);
    api.reject = true;
    await tap('预览汇总');
    expect(getEnabled('预览汇总'), isFalse);
    expect(getEnabled('导出对照包'), isFalse);
    api.reject = false;
    await tap('执行统计');
    await tap('预览汇总');
    expect(api.calls.last['statistics_token'], 'stats-v2');
    expect(find.text('统计报告'), findsOneWidget);
    await tap('导出对照包');
    expect(api.calls.last, {
      'project': 'P',
      'group': 'G',
      'action': 'export_start',
      'confirmed': true,
      'statistics_token': 'stats-v2',
      'token': 'report-v2'
    });
    expect(find.textContaining('demo.zip'), findsOneWidget);
  });
}
