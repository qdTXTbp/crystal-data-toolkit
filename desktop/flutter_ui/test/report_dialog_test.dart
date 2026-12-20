import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/workflows.dart';
import 'package:crystal_ui/ui/report_dialog.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class ReportsApi extends Api {
  ReportsApi() : super('http://localhost');
  final calls = <Map>[];
  bool cancelled = false, interrupted = false, cancelLocation = false;
  Map? flow;
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    calls.add(body);
    switch (body['action']) {
      case 'list':
        return {'runs': [], 'templates': []};
      case 'validate':
        return {'spec': body['spec']};
      case 'save':
        return flow = {
          'id': 'F',
          'version': 1,
          'title': body['title'],
          'spec': body['spec']
        };
      case 'summary':
        return {
          'rows': [
            {'原件': 'A'}
          ],
          'completed': 1,
          'token': 'demo',
          if (interrupted) 'resume_candidates': 1,
          if (body['style']?['plate'] != null)
            'plate_caption': '图 1　多子图对照。拼版显示范围　共享 X 轴 [400, 700]。',
          'report_title': '归档复核'
        };
      case 'export_start':
        if (cancelLocation) throw const ExportCancelled();
        return {
          'status': 'queued',
          'job': 'J',
          'message': '等待导出',
          'completed': 0,
          'total': 0
        };
      case 'export_cancel':
        cancelled = true;
        return {'status': 'cancelling'};
      case 'export_status':
        if (interrupted) {
          return {
            'status':'done',
            'job':'J',
            'result':{'exported':1,'skipped':0,'reused':1,'path':'synthetic.zip'}
          };
        }
        return {
          'status': cancelled ? 'cancelled' : 'running',
          'job': 'J',
          'message': cancelled ? '已取消' : '写入第 1 份图表',
          'completed': 1,
          'total': 3
        };
      default:
        throw StateError('unknown');
    }
  }
}

void main() {
  testWidgets('取消保存位置不启动报告任务，保留已核对预览并允许重试', (t) async {
    await t.binding.setSurfaceSize(const Size(1200, 980));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = ReportsApi()..cancelLocation = true;
    await t.pumpWidget(MaterialApp(
      home: Scaffold(body: ReportDialog({
        'project':'P', 'id':'G',
        'flow':{'spec':{'nodes':[{'op':'quality'},{'op':'preprocess'}]}}
      }, api))));
    await t.tap(find.text('预览汇总'));
    await t.pumpAndSettle();
    await t.tap(find.text('导出对照包'));
    await t.pumpAndSettle();
    expect(find.text('已取消导出'), findsOneWidget);
    expect(find.byType(LinearProgressIndicator), findsNothing);
    expect(api.calls.map((c) => c['action']), ['summary', 'export_start']);
    api.cancelLocation = false;
    api.interrupted = true;
    await t.tap(find.text('导出对照包'));
    await t.pump();
    await t.pump(const Duration(milliseconds: 340));
    await t.pumpAndSettle();
    expect(api.calls.map((c) => c['action']),
        ['summary', 'export_start', 'export_start', 'export_status']);
    expect(api.calls[2]['token'], 'demo');
    expect(find.textContaining('synthetic.zip'), findsOneWidget);
    expect(find.text('已取消导出'), findsNothing);
  });

  testWidgets('中断后先预览再校验并复用多样品图表', (t) async {
    await t.binding.setSurfaceSize(const Size(1200, 980));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = ReportsApi()..interrupted = true;
    await t.pumpWidget(MaterialApp(
      home: Scaffold(body: ReportDialog({
        'project':'P',
        'id':'G',
        'flow':{'spec':{'nodes':[{'op':'quality'},{'op':'preprocess'}]}}
      },api))));
    await t.tap(find.text('预览汇总'));
    await t.pumpAndSettle();
    expect(find.textContaining('找到 1 份'), findsOneWidget);
    expect(api.calls.single['action'],'summary');
    await t.tap(find.text('导出对照包'));
    await t.pump();
    await t.pump(const Duration(milliseconds: 340));
    await t.pumpAndSettle();
    expect(api.calls[1]['token'],'demo');
    expect(api.calls[1]['group'],'G');
    expect(find.textContaining('复用 1 份'),findsOneWidget);
  });

  testWidgets('CIE reports list measurements without enabling pooled statistics',
      (t) async {
    await t.binding.setSurfaceSize(const Size(1180, 960));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = ReportsApi();
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: ReportDialog({
      'project': 'P',
      'id': 'R',
      'flow': {
        'spec': {
          'nodes': [
            {'op': 'quality'},
            {'op': 'colorimetry'}
          ]
        }
      }
    }, api, single: true))));
    expect(find.text('CIE 透射色度'), findsOneWidget);
    expect(find.textContaining('截断估算'), findsOneWidget);
    expect(find.byType(CheckboxListTile), findsNothing);
    await t.tap(find.text('预览汇总'));
    await t.pumpAndSettle();
    expect(api.calls.single['operation'], 'colorimetry');
    expect(api.calls.single['confirmed'], isFalse);
    expect(api.calls.single.containsKey('window'), isFalse);
    expect(api.calls.single.containsKey('group_by'), isFalse);
  });

  testWidgets('drag analysis to layout and persist safe output settings',
      (t) async {
    await t.binding.setSurfaceSize(const Size(1150, 900));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = ReportsApi();
    await t.pumpWidget(MaterialApp(
        theme: buildTheme(Tok.light, Brightness.light),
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
    await t.enterText(find.byType(TextField).first, '论文');
    await t.pumpAndSettle();
    final f = find.text('寻峰').first;
    await t.drag(f, t.getCenter(find.text('连接排版与报告')) - t.getCenter(f));
    await t.pumpAndSettle();
    expect(find.text('配置排版、报告与导出'), findsOneWidget);
    await t.tap(find.text('论文附表'));
    await t.pumpAndSettle();
    await t.tap(find.text('PDF'));
    await t.pumpAndSettle();
    await t.tap(find.text('Word'));
    await t.pumpAndSettle();
    await t.tap(find.text('应用输出节点'));
    await t.pumpAndSettle();
    await t.tap(find.text('保存模板'));
    await t.pumpAndSettle();
    final spec = api.flow!['spec'];
    expect(spec['schema'], 2);
    expect(spec['output'][0]['from'], 'peaks');
    expect(spec['output'][1]['options'], {'kind': 'supplement'});
    expect(spec['output'][2]['options']['formats'], ['html', 'pdf', 'docx']);
    expect(api.calls.any((v) => v['action'] == 'export_start'), false);
  });
  testWidgets(
      'custom workflow panels reference task positions, never result IDs',
      (t) async {
    await t.binding.setSurfaceSize(const Size(1180, 960));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = ReportsApi();
    final spec = {
      'nodes': [
        {'op': 'quality'},
        {'op': 'peaks'}
      ]
    };
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: ReportDialog({
      'project': 'P',
      'id': 'G',
      'flow': {'spec': spec},
      'items': [
        for (final i in [1, 2, 3])
          {
            'name': '${i}.csv',
            'sample': 'S$i',
            'axis': 'nm',
            'status': i == 2 ? 'failed' : 'done',
            'results': {'peaks': 'private-result-$i'}
          }
      ]
    }, api))));
    await t.tap(find.text('添加多子图'));
    await t.pumpAndSettle();
    expect(find.byKey(const ValueKey('result-2:peaks')), findsNothing);
    await t.tap(find.byKey(const ValueKey('result-3:peaks')));
    await t.pumpAndSettle();
    await t.tap(find.byTooltip('前移'));
    await t.tap(find.text('共享 X'));
    await t.pumpAndSettle();
    await t.tap(find.text('应用到报告'));
    await t.pumpAndSettle();
    expect(find.text('A · 第 3 项 · 寻峰'), findsOneWidget);
    await t.tap(find.text('编辑多子图'));
    await t.pumpAndSettle();
    expect(find.text('已选 2 / 8'), findsOneWidget);
    await t.tap(find.text('应用到报告'));
    await t.pumpAndSettle();
    await t.tap(find.text('预览汇总'));
    await t.pumpAndSettle();
    final layout = api.calls.single['style']['plate'];
    expect(layout['panels'][0]['item'], 3);
    expect(layout['panels'][1]['item'], 1);
    expect(layout['linked'], {'x': null});
    expect(layout.toString(), isNot(contains('result')));
    expect(find.textContaining('共享 X 轴 [400, 700]'), findsOneWidget);
    await t.ensureVisible(find.text('移除多子图'));
    await t.pumpAndSettle();
    await t.tap(find.text('移除多子图'));
    await t.pumpAndSettle();
    expect(find.text('归档复核'), findsNothing);
    expect(find.textContaining('共享 X 轴 [400, 700]'), findsNothing);
    await t.tap(find.text('预览汇总'));
    await t.pumpAndSettle();
    expect(api.calls.last['style'].containsKey('plate'), false);
  });

  testWidgets('single report uses saved branch and cancels same job',
      (t) async {
    final api = ReportsApi();
    final spec = {
      'nodes': [
        {'op': 'quality'},
        {'op': 'peaks'}
      ],
      'output': [
        {
          'from': 'peaks',
          'options': {'width': 95, 'dpi': 300}
        },
        {
          'options': {
            'kind': 'comparison',
            'window': [460, 470]
          }
        },
        {
          'options': {
            'formats': ['html', 'pdf']
          }
        }
      ]
    };
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: ReportDialog({
      'project': 'P',
      'id': 'R',
      'flow': {'spec': spec}
    }, api, single: true))));
    await t.tap(find.text('预览汇总'));
    await t.pumpAndSettle();
    expect(api.calls.single['confirmed'], false);
    expect(api.calls.single['single'], 'R');
    expect(api.calls.single.containsKey('style'), false);
    await t.tap(find.text('导出对照包'));
    await t.pump();
    await t.pump(const Duration(milliseconds: 320));
    expect(find.textContaining('写入第 1 份图表'), findsOneWidget);
    await t.tap(find.text('取消导出'));
    await t.pump();
    await t.pump(const Duration(milliseconds: 330));
    await t.pumpAndSettle();
    expect(find.text('已取消'), findsOneWidget);
    expect(api.calls.singleWhere((c) => c['action'] == 'export_cancel')['job'],
        'J');
    expect(api.calls.where((c) => c['action'] == 'export_start').length, 1);
  });
}
