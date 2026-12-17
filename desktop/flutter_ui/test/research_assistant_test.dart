import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/research_assistant.dart';
import 'package:crystal_ui/ui/workflows.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class QueryApi extends Api {
  QueryApi() : super('http://localhost');
  final calls = <Map>[];
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    calls.add(body);
    if (path == workflowPath && body['action'] == 'list')
      return {'runs': [], 'templates': []};
    expect(path, '/api/desktop/assistant');
    switch (body['action']) {
      case 'search':
        return {
          'terms': [
            {'title': 'RMSE', 'text': '残差说明'}
          ],
          'hits': []
        };
      case 'draft':
        return {
          'spec': {
            'kind': 'raman',
            'schema': 1,
            'channel': 0,
            'nodes': [
              {'op': 'quality', 'from': 'source', 'options': {}},
              {
                'op': 'peaks',
                'from': 'quality',
                'options': {'threshold': 9}
              }
            ]
          }
        };
      case 'discard':
        return {'discarded': true};
      case 'preview':
        return {
          'ticket': 'one',
          'digest': 'abc',
          'model': 'deepseek-flash',
          'payload': 'body preview',
          'endpoint': 'https://api.deepseek.com/chat/completions'
        };
      case 'note':
      case 'send':
        return {
          'text': '检出两个峰',
          'title': '方法',
          'warnings': ['缺少激发波长'],
          'notice': '需核对',
          'trace': {'version': 2},
          'created': 'time',
          if (body['action'] == 'send') ...{
            'checks': ['核对原件'],
            'review': {'model': 'deepseek-flash'}
          }
        };
      default:
        throw StateError('unexpected action');
    }
  }
}

const asset = {'id': 'a', 'kind': 'raman', 'name': '合成谱'};
Future<void> tap(WidgetTester t, String s) async {
  final f = find.text(s).last;
  await t.ensureVisible(f);
  await t.pumpAndSettle();
  await t.tap(f);
  await t.pumpAndSettle();
}

void main() {
  testWidgets('lookup needs no project or model', (t) async {
    final api = QueryApi();
    await t.pumpWidget(
        MaterialApp(home: Scaffold(body: ResearchAssistant(api: api))));
    await tap(t, 'RMSE 是什么？');
    expect(find.text('残差说明'), findsOneWidget);
    expect(api.calls.single, {'action': 'search', 'query': 'RMSE 是什么？'});
  });
  testWidgets('draft opens editable workflow without saving or starting',
      (t) async {
    await t.binding.setSurfaceSize(const Size(1180, 900));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = QueryApi();
    await t.pumpWidget(MaterialApp(
        theme: buildTheme(Tok.light, Brightness.light),
        home: Scaffold(
            body: Builder(
                builder: (context) => TextButton(
                    onPressed: () async {
                      final spec = await showDialog<Map>(
                          context: context,
                          builder: (_) => ResearchAssistant(
                              api: api,
                              project: 'p',
                              asset: asset,
                              practice: true));
                      if (spec != null && context.mounted)
                        await showDialog<String>(
                            context: context,
                            builder: (_) => WorkflowDialog(
                                api: api,
                                project: 'p',
                                assets: const [asset],
                                active: 'a',
                                initialSpec: spec));
                    },
                    child: const Text('open'))))));
    await tap(t, 'open');
    await tap(t, '生成流程草稿');
    expect(api.calls.single['asset'], 'a');
    await tap(t, '在工作流中编辑');
    expect(
        t
            .widget<WorkflowDialog>(find.byType(WorkflowDialog))
            .initialSpec!['nodes'][1]['options']['threshold'],
        9);
    expect(api.calls.map((v) => v['action']), ['draft', 'list']);
  });
  testWidgets('offline by default then explicit approval of every send',
      (t) async {
    await t.binding.setSurfaceSize(const Size(960, 810));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = QueryApi();
    await t.pumpWidget(MaterialApp(
        theme: buildTheme(Tok.light, Brightness.light),
        home: Scaffold(
            body: ResearchAssistant(
                api: api, project: 'p', asset: asset, result: 'r'))));
    await tap(t, '生成离线草稿');
    expect(api.calls.single,
        {'action': 'note', 'project': 'p', 'result': 'r', 'intent': 'method'});
    expect(find.textContaining('缺少激发波长'), findsOneWidget);
    await tap(t, '离线 · 关闭模型');
    await tap(t, 'DeepSeek Flash（联网）');
    await tap(t, '本次附加白名单参数和摘要指标');
    await tap(t, '预览发送内容');
    expect(api.calls.last['include_metrics'], isTrue);
    expect(find.textContaining('本次附加白名单参数和摘要指标。'), findsOneWidget);
    expect(find.text('body preview'), findsOneWidget);
    await tap(t, '取消');
    expect(api.calls.map((v) => v['action']), ['note', 'preview', 'discard']);
    await tap(t, '预览发送内容');
    expect(api.calls.last['include_metrics'], isFalse);
    expect(find.textContaining('本次不附加参数和摘要指标。'), findsOneWidget);
    await tap(t, '确认并发送一次');
    expect(api.calls.last, {
      'project': 'p',
      'result': 'r',
      'action': 'send',
      'intent': 'method',
      'provider': 'deepseek',
      'confirmed': true,
      'ticket': 'one',
      'digest': 'abc',
      'include_metrics': false
    });
    expect(find.textContaining('核对原件'), findsOneWidget);
  });
}
