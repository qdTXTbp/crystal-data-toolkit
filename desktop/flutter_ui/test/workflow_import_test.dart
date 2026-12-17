import 'package:crystal_ui/ui/projects.dart';
import 'package:crystal_ui/ui/workflows.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'sample_browser_test.dart' show SampleApi;
import 'workflows_test.dart' show FlowApi;

class ImportApi extends SampleApi {
  final work = FlowApi();
  final files = <Map<String, dynamic>>[];
  final pickers = <String>[];
  final requests = <Map>[];
  bool reject = false;
  @override
  Future<dynamic> getJson(String path) async {
    if (path.startsWith('/api/pick')) {
      pickers.add(path);
      return <String, dynamic>{
        'paths': path.endsWith('cif') ? ['结构.cif'] : ['拉曼.csv', '坏文件.csv']
      };
    }
    if (path.endsWith('/project?id=p')) {
      return <String, dynamic>{
        'id': 'p',
        'name': '空项目',
        'assets': List.of(files),
        'results': []
      };
    }
    return super.getJson(path);
  }

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (path == workflowPath) return work.postJson(path, body);
    if (path.endsWith('/project/check')) {
      return <String, dynamic>{
        'mapping': {
          'header': ['x', 'y'],
          'x_column': 1,
          'y_columns': [2]
        },
        'name': '拉曼.csv',
        'sha256': 'abc',
        'axis': '位移 (cm⁻¹)',
        'rows': [
          [
            2,
            ['300', '7']
          ],
          [
            3,
            ['301', '9']
          ]
        ],
        'quality': {'points': 2, 'direction': 'ascending'}
      };
    }
    if (path.endsWith('/project/import')) {
      requests.add(body);
      if (reject)
        return <String, dynamic>{
          'added': [],
          'errors': ['文件内容异常']
        };
      final curve = body['kind'] == 'raman';
      final asset = <String, dynamic>{
        'id': 'data-${files.length}',
        'name': body['paths'].first,
        'kind': body['kind'],
        'sha256': 'a' * 64,
        'metadata': <String, dynamic>{
          if (curve) ...{
            'axis': 'cm⁻¹',
            'channels': ['Y']
          }
        }
      };
      files.add(asset);
      return <String, dynamic>{
        'added': [asset],
        'errors': [if (curve) '跳过坏文件']
      };
    }
    return super.postJson(path, body);
  }
}

Future<void> tap(WidgetTester t, String label) async {
  await t.pump();
  final f = find.text(label).last;
  await t.ensureVisible(f);
  await t.tap(f);
  // The project progress bar remains animated behind the workflow dialog.
  await t.pump();
  await t.pump(const Duration(milliseconds: 400));
  await t.pump(const Duration(milliseconds: 400));
}

Future<ImportApi> start(WidgetTester t) async {
  await t.binding.setSurfaceSize(const Size(1600, 1200));
  addTearDown(() => t.binding.setSurfaceSize(null));
  final api = ImportApi();
  await t
      .pumpWidget(MaterialApp(home: Scaffold(body: ProjectsDialog(api: api))));
  await t.pumpAndSettle();
  await tap(t, '科研工作流');
  await tap(t, '导入原件');
  return api;
}

void main() {
  testWidgets('空项目从文件检查到首个成功归档，只执行质检并等待人工复核', (t) async {
    final api = await start(t);
    await tap(t, '拉曼 · cm⁻¹');
    expect(find.text('导入检查 · 空项目'), findsOneWidget);
    expect(api.requests, isEmpty);
    await tap(t, '确认单位并导入');
    expect(api.requests.single, containsPair('project', 'p'));
    expect(api.requests.single, containsPair('sha256', 'abc'));
    expect(api.requests.single, containsPair('checked_path', '拉曼.csv'));
    expect(api.requests.single['mapping']['y_columns'], [2]);
    expect(
        find.descendant(
            of: find.byType(WorkflowDialog),
            matching: find.textContaining('跳过坏文件')),
        findsOneWidget);
    expect(find.textContaining('已选中 · 拉曼.csv'), findsOneWidget);
    expect(api.work.calls.map((e) => e['action']), ['list']);
    await t.enterText(
        find
            .descendant(
                of: find.byType(WorkflowDialog),
                matching: find.byType(TextField))
            .first,
        '拉曼质检');
    await tap(t, '保存模板并质检');
    final calls = api.work.calls;
    expect(calls.firstWhere((e) => e['action'] == 'start')['asset'], 'data-0');
    expect(calls.where((e) => e['action'] == 'step').length, 1);
    expect(api.work.done.keys, ['quality']);
    expect(find.text('请复核 · 噪声提示'), findsOneWidget);
    await tap(t, '关闭');
    await t.pumpAndSettle();
    expect(find.byType(WorkflowDialog), findsNothing);
    expect(find.text('source-data-0'), findsOneWidget);
    expect(t.takeException(), isNull);
  });
  testWidgets('全失败可以重试，CIF 走专用选择器，预览取消保留草稿，成功切换使用新原件', (t) async {
    final api = await start(t);
    api.reject = true;
    await tap(t, '晶体结构 · CIF');
    expect(
        find.descendant(
            of: find.byType(WorkflowDialog),
            matching: find.textContaining('文件内容异常')),
        findsOneWidget);
    expect(api.work.calls, isEmpty);
    api.reject = false;
    await tap(t, '导入原件');
    await tap(t, '晶体结构 · CIF');
    expect(api.pickers.last, '/api/pick?kind=cif');
    expect(find.textContaining('已选中 · 结构.cif'), findsOneWidget);
    await t.enterText(
        find
            .descendant(
                of: find.byType(WorkflowDialog),
                matching: find.byType(TextField))
            .first,
        '不丢失');
    await tap(t, '导入原件');
    await tap(t, '返回编辑');
    expect(api.pickers.length, 2);
    await tap(t, '导入原件');
    await tap(t, '继续导入');
    await tap(t, '拉曼 · cm⁻¹');
    await tap(t, '取消');
    expect(find.text('不丢失'), findsOneWidget);
    expect(api.requests.length, 2);
    await tap(t, '导入原件');
    await tap(t, '继续导入');
    await tap(t, '拉曼 · cm⁻¹');
    await tap(t, '确认单位并导入');
    expect(find.textContaining('已选中 · 拉曼.csv'), findsOneWidget);
    expect(find.text('不丢失'), findsNothing);
    await t.enterText(
        find
            .descendant(
                of: find.byType(WorkflowDialog),
                matching: find.byType(TextField))
            .first,
        '第二轮');
    await tap(t, '保存模板并质检');
    expect(api.work.calls.firstWhere((e) => e['action'] == 'start')['asset'],
        'data-1');
    expect(t.takeException(), isNull);
  });
}
