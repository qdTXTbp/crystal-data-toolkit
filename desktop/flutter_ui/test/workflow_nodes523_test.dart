import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/workflows.dart';
import 'package:crystal_ui/ui/workflow_nodes.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'workflows_test.dart' show FlowApi;

const _spectrum = {
  'id': 'a', 'kind':'raman', 'name':'demo.csv', 'metadata': {'channels':['counts']}
};
const _raw = {
  'id': 'b', 'kind':'table', 'name':'pressure.csv', 'metadata': {'rows':9}
};

Future<void> _open(WidgetTester t, FlowApi api, Map asset, {Map? spec}) async {
  await t.binding.setSurfaceSize(const Size(1400, 1200));
  addTearDown(() => t.binding.setSurfaceSize(null));
  await t.pumpWidget(MaterialApp(
    key:UniqueKey(),
    theme:buildTheme(Tok.light,Brightness.light),
    home: Scaffold(body:WorkflowDialog(
      api:api, project:'P',assets:[asset],initialSpec:spec))));
  await t.pumpAndSettle();
}

Future<void> _tap(WidgetTester t, Finder item) async {
  final target=item.last;
  await t.ensureVisible(target);
  await t.pumpAndSettle();
  await t.tap(target);
  await t.pumpAndSettle();
}

class _PressureApi extends FlowApi {
  final previews=<Map>[];
  @override
  Future<dynamic> postJson(String path, Map<String,dynamic> body) async {
    if (body['action']=='validate') {
      expect(body['spec']['schema'],3);
      expect(body['spec']['output'][0]['from'],'eos_fit__2');
      return {'spec':body['spec']};
    }
    if (body['action']=='fields') {
      expect(body['operation'],'eos_fit');
      return {
        'title':'模拟压力数据',
        'columns':['P_GPa','V_A3','V_repeat'],
        'fields':[
          for (final key in ['pressure','volume'])
            {'key':key,'group':'输入','title':key,'type':'column',
              'aliases':[key=='pressure'?'P_GPa':'V_A3']}
        ]
      };
    }
    if (body['action']=='preview') {
      previews.add(body);
      return {'warnings':[],'count':1,'headers':['体积'],'rows':[[42]],
        'summary':'已预览','options':body['options'],'review_sha256':'abc',
        'figure':'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII='};
    }
    return super.postJson(path,body);
  }
}

void main() {
  testWidgets('raw CSV adds a previewed scientific node and edits the copy with different source columns',(t)async{
    final api=_PressureApi();
    addTearDown(api.close);
    await _open(t,api,_raw);
    expect(find.text('派生三线表'),findsNothing);
    expect(find.text('网格制图'),findsNothing);
    await t.enterText(find.byType(TextField).first,'体积对照');
    await _tap(t,find.text('压力–体积状态方程与置信椭圆'));
    await _tap(t,find.text('应用到节点'));
    expect(api.previews.single['options'],{'pressure':'P_GPa','volume':'V_A3'});
    await _tap(t,find.text('复制节点'));
    await _tap(t,find.text('节点参数'));
    await _tap(t,find.text('V_A3'));
    await _tap(t,find.text('V_repeat'));
    await t.pump(const Duration(milliseconds:600));
    await t.pumpAndSettle();
    await _tap(t,find.text('应用到节点'));
    await _tap(t,find.text('连接排版与报告'));
    expect(find.text('压力–体积状态方程与置信椭圆 · 2'),findsWidgets);
    await _tap(t,find.text('应用输出节点'));
    await _tap(t,find.text('保存模板'));
    expect(api.flow!['spec']['output'][0]['from'],'eos_fit__2');
    final nodes=api.flow!['spec']['nodes'] as List;
    expect(nodes.map((n)=>n['id']),['quality','eos_fit','eos_fit__2']);
    expect(nodes[1]['options']['volume'],'V_A3');
    expect(nodes[2]['options']['volume'],'V_repeat');
    expect(t.takeException(),isNull);
  });

  testWidgets('64 nodes, explicit placement and new instances all stay inside the fitted canvas',(t)async{
    final api=FlowApi();
    addTearDown(api.close);
    await _open(t,api,_spectrum,spec:{
      'schema':3,'kind':'raman','channel':0,
      'positions':{'quality':[354,18],'peaks__63':[100,5000]},
      'nodes':[
        {'id':'quality','op':'quality','from':'source','options':{}},
        for(var i=1;i<=63;i++){'id':i==1?'peaks':'peaks__$i','op':'peaks','from':'quality','options':{}}
      ]
    });
    if(find.text('自由画布').evaluate().isNotEmpty) await _tap(t,find.text('自由画布'));
    final frame=t.getRect(find.byType(InteractiveViewer).last);
    final rectangles=<Rect>[];
    for(final id in ['quality','preprocess','peaks',for(var i=2;i<=63;i++)'peaks__$i']) {
      final box=t.getRect(find.byKey(ValueKey('workflow-node-$id')));
      expect(frame.contains(box.center),isTrue,reason:id);
      expect(rectangles.any((r)=>r.overlaps(box)),isFalse,reason:id);
      rectangles.add(box);
    }
    expect(t.takeException(),isNull);
  });
  test('source, QC, method identity and dependency invalidation agree with the server',(){
    expect(workflowEdge('preprocess__2','peaks__7'),isTrue);
    expect(workflowEdge('peaks__7','fit__42'),isTrue);
    expect(workflowEdge('quality__2','fit'),isFalse);
    expect(workflowEdge('source__2','quality'),isFalse);
    expect(workflowEdge('peaks__01','fit'),isFalse);
    expect(workflowNodeLabel('peaks__7',{'peaks':'寻峰'}),'寻峰 · 7');
    final quality={'op':'quality','from':'source','options':{}};
    final peaks={'op':'peaks','from':'quality','options':{}};
    final repeated={...peaks,'id':'peaks__2'};
    final fit={'op':'fit','id':'fit__2','from':'peaks__2','options':{}};
    final before={'nodes':[quality,peaks,repeated,fit]};
    final after={'nodes':[{...quality,'id':'quality'},{...peaks,'id':'peaks'},
      {...repeated,'options':{'threshold':0.1}},fit]};
    expect(workflowAffected(before,after),{'peaks__2','fit__2'});
  });
  testWidgets('duplicate preprocessing, link peaks to copy, save and reopen in free canvas',(t)async{
    final api=FlowApi();
    addTearDown(api.close);
    await _open(t,api,_spectrum);
    await t.enterText(find.byType(TextField).first,'双分支');
    await _tap(t,find.text('预处理'));
    await _tap(t,find.text('复制节点'));
    expect(find.text('预处理 · 2'),findsWidgets);
    await _tap(t,find.text('寻峰'));
    await _tap(t,find.text('接在预处理 · 2后'));
    await _tap(t,find.text('保存模板'));
    final spec=api.flow!['spec'] as Map;
    expect(spec['schema'],3);
    final nodes=spec['nodes'] as List;
    expect(nodes.where((n)=>n['op']=='preprocess').map((n)=>n['id']),['preprocess','preprocess__2']);
    expect(nodes.singleWhere((n)=>n['op']=='peaks')['from'],'preprocess__2');
    await _open(t,api,_spectrum,spec:spec);
    if(find.text('自由画布').evaluate().isNotEmpty) await _tap(t,find.text('自由画布'));
    expect(find.byKey(const ValueKey('workflow-node-preprocess__2')), findsOneWidget);
    expect(find.byKey(const ValueKey('workflow-node-preprocess')), findsOneWidget);
    expect(find.text('← 预处理 · 2'),findsOneWidget);
    expect(t.takeException(),isNull);
  });
}
