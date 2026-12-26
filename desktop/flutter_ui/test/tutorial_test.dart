import 'dart:convert';
import 'dart:typed_data';
import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/projects.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class DemoApi extends Api {
  DemoApi() : super('http://localhost');
  int step = 1, exports = 0;
  Map layout = {};
  Map<String, dynamic> get guide => {
        'project': 'p',
        'kind': 'raman',
        'step': step,
        'asset': 'a',
        'result': 'r',
        'exported': exports > 0
      };
  final record = <String, dynamic>{
    'id': 'r',
    'project': 'p',
    'asset': 'a',
    'operation': 'peaks',
    'params': <String, dynamic>{},
    'data': <String, dynamic>{'summary': 'demo peaks', 'rows': []}
  };
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (path.endsWith('/source')) return {...body, 'note': 'demo', 'rows': []};
    if (path.endsWith('/documents')) {
      layout = body['state'];
      return layout;
    }
    if (path.endsWith('/figures/proof')) {
      if (body['action']=='preview') {
        expect(body['results'],['r']);
        return {
          'project':'p','kind':'publication','revision':'d'*64,'name':'demo',
          'samples':1,'assets':1,'formats':['SVG','PNG','PDF'],'options':body['options'],
          'results':[{'id':'r','project':'p','asset':'a','name':'找峰','method':'peaks',
            'version':1,'summary':'demo peaks','file':'demo.csv','warnings':[]}],
          'layers':[],'image':base64Encode(await getBytes('/preview?result=r'))
        };
      }
      if(body['action']=='choose')return {'revision':'d'*64,'ticket':'one','path':'demo.zip'};
      if(body['action']=='discard')return {'discarded':true};
      expect(body['action'],'save');
      expect(body['ticket'],'one');
      expect(body['revision'],'d'*64);
      exports++;
      return {'path':'demo.zip','revision':'d'*64,'bytes':300,'output':'one','sha256':'f'*64};
    }
    expect(path, endsWith('/tutorial'));
    if (body['action'] == 'step') {
      step = body['step'];
    } else {
      expect(body['action'], 'start');
    }
    return guide;
  }

  @override
  Future<dynamic> getJson(String path) async {
    if (path.endsWith('/projects'))
      return {
        'projects': [
          {'id': 'p', 'name': 'demo'}
        ]
      };
    if (path.contains('/result?')) return record;
    if (path.contains('/publication?')) {
      exports++;
      return {'path': 'demo.zip'};
    }
    return <String, dynamic>{
      'id': 'p',
      'name': 'demo',
      'tutorial': guide,
      'documents': layout,
      'assets': [
        <String, dynamic>{
          'id': 'a',
          'kind': 'raman',
          'name': 'demo.csv',
          'sha256': 'a' * 64,
          'metadata': <String, dynamic>{}
        }
      ],
      'results': [record]
    };
  }

  @override
  Future<Uint8List> getBytes(String path) async {
    expect(Uri.parse(path).queryParameters['result'], 'r');
    return base64Decode(
        'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=');
  }
}

void main() {
  testWidgets(
      'tutorial resumes across reopen and does not export on preview cancellation',
      (tester) async {
    await tester.binding.setSurfaceSize(const Size(1440, 1000));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    final api = DemoApi();
    Future<void> open() async {
      await tester.pumpWidget(MaterialApp(
          home: Scaffold(
              body: ProjectsDialog(
                  key: UniqueKey(), api: api, tutorialKind: 'raman'))));
      await tester.pumpAndSettle();
    }

    Future<void> click(String label) async {
      await tester.tap(find.text(label).last);
      if (label == '预览教学图表包') {
        // The parent dialog keeps an indeterminate progress bar until preview closes.
        await tester.pump();
        await tester.pump(const Duration(milliseconds: 400));
        return;
      }
      await tester.pumpAndSettle();
    }

    await open();
    await click('下一步 · 复核结果');
    expect(api.layout['active'], 'r');
    expect(api.layout['tabs'], hasLength(2));
    await tester.tap(find.byTooltip('固定当前文档作对照'));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('document-a')));
    await tester.pumpAndSettle();
    expect(api.layout['active'], 'a');
    expect(find.textContaining('固定对照 · '), findsOneWidget);
    await tester.tap(find.byTooltip('取消固定'));
    await tester.pumpAndSettle();
    await click('继续引导');
    await click('科研术语卡');
    expect(find.textContaining('匹配分数 · 怎样复核候选'), findsOneWidget);
    await click('返回');
    expect(api.step, 2);
    await click('退出引导');
    await click('继续引导');
    await click('下一步 · 出版图表');
    await open();
    expect(api.step, 3);
    await click('上一步');
    expect(api.step, 2);
    await click('下一步 · 出版图表');
    await click('预览教学图表包');
    await tester.tap(find.byKey(const Key('print-close')));
    await tester.pumpAndSettle();
    expect(api.exports, 0);
    await click('预览教学图表包');
    await tester.tap(find.byKey(const Key('print-save')));
    await tester.pump();
    await tester.pump(const Duration(milliseconds:400));
    expect(find.text('demo.zip'),findsOneWidget);
    expect(api.exports, 0);
    await tester.tap(find.byKey(const Key('proof-confirm')));
    await tester.pumpAndSettle();
    expect(api.exports, 1);
    expect(find.textContaining('已有导出记录'), findsOneWidget);
  });
}
