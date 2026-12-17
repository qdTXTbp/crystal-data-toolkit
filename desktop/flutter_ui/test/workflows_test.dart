import 'dart:convert';
import 'dart:io';
import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/workflows.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class FlowApi extends Api {
  FlowApi() : super('http://localhost');
  final calls = <Map>[];
  Map? flow;
  final done = <String, dynamic>{};
  bool reviewed = false, cancelled = false;
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    expect(path, workflowPath);
    calls.add(body);
    final act = body['action'];
    if (act == 'list') return {'runs': [], 'templates': []};
    if (act == 'save')
      return flow = jsonDecode(jsonEncode({
        'id': 'flow',
        'title': body['title'],
        'spec': body['spec'],
        'version': 1
      }));
    if (act == 'review') reviewed = true;
    if (act == 'cancel') cancelled = true;
    if (act == 'resume') cancelled = false;
    if (act == 'step') {
      final op = flow!['spec']['nodes'][done.length]['op'];
      done[op] = {
        'summary': '$op 归档',
        'warnings': op == 'quality' ? ['噪声提示'] : [],
        if (op != 'quality') 'id': 'result'
      };
    }
    return {
      'id': 'run',
      'revision': calls.length,
      'state': {'done': done, 'reviewed': reviewed,
        if (cancelled) ...{'paused': true, 'cancelled': true}}
    };
  }
}

void main() {
  test('shared workflow edge fixtures', () {
    final rows =
        jsonDecode(File('../tests/workflow_edges.json').readAsStringSync());
    expect(rows.length, 12);
    for (final row in rows) {
      expect(workflowEdge(row['from'], row['to']), row['ok']);
    }
  });
  testWidgets('UV workflow binds manual bands to explicit raw transmission', (t) async {
    await t.binding.setSurfaceSize(const Size(1280, 1040));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = FlowApi();
    await t.pumpWidget(MaterialApp(
        theme: buildTheme(Tok.light, Brightness.light),
        home: Scaffold(
            body: WorkflowDialog(api: api, project: 'P', assets: const [
          {'id': 'u', 'name': 'sample.csv', 'kind': 'uvvis', 'metadata': {
            'channels':['%T'], 'range':[400,800]
          }}
        ]))));
    await t.pumpAndSettle();
    expect(workflowEdge('absorption','absorption_bands'),isTrue);
    expect(workflowEdge('preprocess','absorption'),isFalse);
    expect(workflowEdge('quality','absorption_bands'),isFalse);
    Future<void> click(String s) async {
      final button = find.text(s).first;
      await t.ensureVisible(button);
      await t.tap(button);
      await t.pumpAndSettle();
    }
    await t.enterText(find.byType(TextField).first,'UV');
    await click('改用吸光度与吸收带流程');
    await click('应用参数');
    expect(find.text('请选择原始纵轴单位。'), findsOneWidget);
    await click('请选择');
    await click('透过率百分数 %T');
    await click('应用参数');
    await click('节点参数');
    await click('自动识别吸收带');
    await click('添加指定窗口');
    final fields = find.descendant(of:find.byType(AlertDialog).last,matching:find.byType(TextFormField));
    expect(fields,findsNWidgets(3));
    for (final entry in ['P1','500','508'].asMap().entries) {
      await t.enterText(fields.at(entry.key),entry.value);
    }
    await click('应用参数');
    await click('保存模板');
    final nodes = api.flow!['spec']['nodes'] as List;
    expect(nodes.map((n) => n['op']), ['quality','absorption','absorption_bands']);
    final input = nodes.firstWhere((n)=>n['op']=='absorption');
    expect(input['options'],{'unit':'percent'});
    expect(input['from'],'quality');
    final bands = nodes.last;
    expect(bands['from'],'absorption');
    expect(bands['options']['auto'],false);
    expect(bands['options']['windows'],[{'label':'P1','lo':500,'hi':508}]);
    expect(t.takeException(),isNull);
  });
  testWidgets('only immutable derived sheets link to paper tables', (t) async {
    await t.binding.setSurfaceSize(const Size(1200, 980));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = FlowApi();
    await t.pumpWidget(MaterialApp(
        theme: buildTheme(Tok.light, Brightness.light),
        home: Scaffold(
            body: WorkflowDialog(api: api, project: 'P', assets: const [
          {'id': 'a', 'name': 'raw.csv', 'kind': 'table', 'metadata': {}},
          {
            'id': 'b',
            'name': 'derived.csv',
            'kind': 'table',
            'metadata': {'sheet': {}}
          }
        ]))));
    await t.pumpAndSettle();
    expect(find.textContaining('raw.csv'), findsNothing);
    expect(workflowEdge('sheet_table', 'paper_table'), isTrue);
    expect(workflowEdge('quality', 'paper_table'), isFalse);
    expect(find.text('网格制图'), findsOneWidget);
    await t.enterText(find.byType(TextField).first, '数据表');
    await t.tap(find.text('论文三线表'));
    await t.pumpAndSettle();
    await t.tap(find.text('保存模板'));
    await t.pumpAndSettle();
    final spec = api.flow!['spec'];
    expect(spec['kind'], 'table');
    expect(spec['nodes'].last['op'], 'paper_table');
    expect(spec['nodes'].last['from'], 'sheet_table');
  });
  testWidgets('advanced fit values survive workflow template edit', (t) async {
    await t.binding.setSurfaceSize(const Size(1200, 980));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = FlowApi();
    await t.pumpWidget(MaterialApp(
        theme: buildTheme(Tok.light, Brightness.light),
        home: Scaffold(
            body: WorkflowDialog(api: api, project: 'P', assets: [
          {
            'id': 'r',
            'name': 'demo.csv',
            'kind': 'raman',
            'metadata': {
              'channels': ['counts']
            }
          }
        ], initialSpec: const {
          'schema': 1,
          'kind': 'raman',
          'channel': 0,
          'nodes': [
            {'op': 'quality', 'from': 'source', 'options': {}},
            {
              'op': 'fit',
              'from': 'quality',
              'options': {
                'background': 'linear',
                'shape': 'voigt',
                'share_width': true,
                'initial_peaks': [
                  {
                    'center': 464,
                    'height': 8,
                    'fwhm': 4,
                    'fixed': true,
                    'shape': 'split_gaussian',
                    'bounds': {
                      'center': [460, 466]
                    }
                  }
                ]
              }
            }
          ]
        }))));
    await t.pumpAndSettle();
    Future<void> tap(String text) async {
      final target = find.text(text).first;
      await t.ensureVisible(target);
      await t.pumpAndSettle();
      await t.tap(target);
      await t.pumpAndSettle();
    }

    await t.enterText(find.byType(TextField).first, '混合峰');
    await tap('峰型拟合');
    await tap('节点参数');
    await tap('添加初始峰');
    for (final e in {'center': '470', 'height': '3', 'fwhm': '4'}.entries) {
      await t.enterText(find.byKey(ValueKey('seed-${e.key}')), e.value);
    }
    await tap('保存初始峰');
    await tap('线性');
    await t.tap(find.text('指数衰减（实验性）').last);
    await t.pumpAndSettle();
    expect(find.textContaining('最小采样坐标'), findsOneWidget);
    await tap('应用参数');
    await tap('保存模板');
    final opts = api.flow!['spec']['nodes'].last['options'];
    expect(opts['initial_peaks'][0]['bounds']['center'], [460, 466]);
    expect(opts['initial_peaks'][0]['fixed'], isTrue);
    expect(opts['initial_peaks'][1]['center'], 470);
    expect(opts['share_width'], isTrue);
    expect(opts['shape'], 'voigt');
    expect(opts['background'], 'exponential');
  });
  testWidgets('drag upstream, save template and stop at quality gate',
      (t) async {
    await t.binding.setSurfaceSize(const Size(1150, 900));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = FlowApi();
    await t.pumpWidget(MaterialApp(
        theme: buildTheme(Tok.light, Brightness.light),
        home: Scaffold(
            body: WorkflowDialog(api: api, project: 'P', assets: [
          {
            'id': 'r',
            'name': 'demo.csv',
            'kind': 'raman',
            'metadata': {
              'channels': ['counts']
            }
          }
        ]))));
    await t.pumpAndSettle();
    await t.enterText(find.byType(TextField).first, '合成流程');
    await t.pumpAndSettle();
    final origin = find.text('质量检查').first;
    await t.drag(origin, t.getCenter(find.text('寻峰')) - t.getCenter(origin));
    await t.pumpAndSettle();
    expect(find.text('接在质量检查后'), findsOneWidget);
    await t.tap(find.text('节点参数'));
    await t.pumpAndSettle();
    await t.enterText(find.byType(TextFormField).first, '12');
    await t.tap(find.text('应用参数'));
    await t.pumpAndSettle();
    await t.tap(find.text('保存模板'));
    await t.pumpAndSettle();
    expect(api.flow!['spec']['nodes'].last['from'], 'quality');
    expect(api.flow!['spec']['nodes'].last['options']['threshold'], 12);
    await t.tap(find.text('运行全部'));
    await t.pumpAndSettle();
    expect(api.done.keys, ['quality']);
    expect(find.textContaining('噪声提示'), findsOneWidget);
    await t.tap(find.text('取消任务'));
    await t.pumpAndSettle();
    expect(api.calls.last['action'], 'cancel');
    expect(find.text('确认复核并继续'), findsNothing);
    expect(find.textContaining('已存结果保留'), findsOneWidget);
    await t.tap(find.text('恢复已取消任务'));
    await t.pumpAndSettle();
    expect(api.calls.last['action'], 'resume');
    expect(api.done.keys, ['quality']);
    expect(api.reviewed, isFalse);
    await t.tap(find.text('确认复核并继续'));
    await t.pumpAndSettle();
    expect(api.reviewed, true);
    expect(api.done.keys, ['quality', 'preprocess', 'peaks']);
    expect(find.text('已完成'), findsOneWidget);
    expect(find.text('打开结果与出版工具'), findsOneWidget);
  });
}
