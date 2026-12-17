import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/workflow_groups.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class GroupApi extends Api {
  GroupApi() : super('http://localhost');
  final calls = <Map>[];
  final flow = {
    'id': 'flow',
    'title': '实验',
    'version': 1,
    'spec': {
      'nodes': [
        {'op': 'quality'},
        {'op': 'peaks'}
      ]
    }
  };
  Map row(int i, {int step = 0, bool review = false}) => {
        'asset': 'a$i',
        'project': 'p$i',
        'name': 'p$i.csv',
        'sample': 'S$i',
        'reason': i == 2 ? '强度单位不一致' : '',
        'run': 'r$i',
        'revision': 1 + step,
        'warnings': [if (review) '低信噪比'],
        'replaced': [],
        'status': review
            ? 'review'
            : step == 2
                ? 'done'
                : 'pending',
        'steps': step,
        'axis': 'Raman',
        'limits': [0, 20],
        'unit': 'counts'
      };
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    expect(path, groupPath);
    calls.add(body);
    switch (body['action']) {
      case 'list':
        return {'groups': []};
      case 'catalog':
        return {
          'items': [row(0), row(1), row(2)]
        };
      case 'start':
      case 'cancel':
      case 'resume':
        return {
          'cancelled': body['action']=='cancel',
          'id': 'g',
          'flow': flow,
          'project': 'p0',
          'items': [row(0), row(1)]
        };
      case 'step':
        final i = body['run'] == 'r0' ? 0 : 1;
        return row(i,
            step: body['revision'], review: i == 0 && body['revision'] == 1);
      case 'review':
        return row(0, step: 1);
      case 'summary':
        return {
          'completed': 2,
          'rows': [
            {'原件': 'p0.csv'},
            {'原件': 'p1.csv'}
          ],
          'token': 'snap',
          'n': 2,
          'mean': 11.0,
          'sd': 0.5
        };
      case 'export_start':
        return {
          'job': 'job',
          'status': 'done',
          'result': {'path': 'demo.zip', 'exported': 2, 'skipped': 0}
        };
      default:
        throw StateError('unknown');
    }
  }
}

void main() {
  testWidgets(
      'batch workflow excludes mismatched input and suspends only flagged sample',
      (t) async {
    await t.binding.setSurfaceSize(const Size(1150, 930));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = GroupApi();
    await t.pumpWidget(MaterialApp(
        theme: buildTheme(Tok.light, Brightness.light),
        home: Scaffold(
            body: WorkflowGroupsDialog(
                api: api, project: 'p0', anchor: 'a0', flow: api.flow))));
    await t.pumpAndSettle();
    Future<void> tap(String label) async {
      final f = find.text(label);
      await t.ensureVisible(f);
      await t.pumpAndSettle();
      await t.tap(f);
      await t.pumpAndSettle();
    }

    expect(find.textContaining('强度单位不一致'), findsOneWidget);
    await tap('选中可用项');
    await tap('建立任务');
    expect(api.calls.singleWhere((c) => c['action'] == 'start')['items'], [
      {'project': 'p0', 'asset': 'a0'},
      {'project': 'p1', 'asset': 'a1'}
    ]);
    await tap('取消任务');
    expect(api.calls.last['members'], [
      {'run':'r0','revision':1},
      {'run':'r1','revision':1},
    ]);
    expect(find.text('运行待处理项'),findsNothing);
    expect(find.text('执行下一步'),findsNothing);
    await tap('恢复已取消任务');
    expect(api.calls.last['action'],'resume');
    await tap('运行待处理项');
    expect(api.calls.where((c) => c['action'] == 'step').map((v) => v['run']),
        ['r0', 'r1', 'r1']);
    expect(find.textContaining('低信噪比'), findsOneWidget);
    await tap('已核对此样品，允许继续');
    await tap('运行待处理项');
    expect(api.calls.last['run'], 'r0');
    await tap('对照统计与出版');
    expect(
        t
            .widget<FilledButton>(find.widgetWithText(FilledButton, '导出对照包'))
            .onPressed,
        isNull);
    await t.enterText(find.byType(TextFormField).first, '10');
    await t.enterText(find.byType(TextFormField).last, '12');
    await t.pumpAndSettle();
    await tap('已核对样品分组、单位与测量条件，计算描述统计');
    await tap('预览汇总');
    expect(api.calls.last['window'], [10, 12]);
    expect(api.calls.last['confirmed'], true);
    await tap('黑白打印');
    expect(
        t
            .widget<FilledButton>(find.widgetWithText(FilledButton, '导出对照包'))
            .onPressed,
        isNull);
    await tap('预览汇总');
    await tap('导出对照包');
    expect(api.calls.last['token'], 'snap');
    expect(api.calls.last['style']['mono'], true);
    expect(find.textContaining('demo.zip'), findsOneWidget);
  });
}
