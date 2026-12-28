import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/workflows.dart';
import 'package:crystal_ui/ui/workflow_groups.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'workflows_test.dart' show FlowApi;
import 'workflow_groups_test.dart' show GroupApi;

const _recipe={
  'schema':1,'kind':'table','channel':0,'nodes':[
    {'op':'quality','from':'source','options':{}},
    {'op':'emission_cie','from':'quality','options':{
      'wavelength':'nm','spectra':['Y'],'quantity':'power','observer':'2','corrected':true}}
  ]
};

Map _pending(int index)=> {
  'source_sha256':'b'*64,
  'token':'sample-$index',
  'node_id':'emission_cie',
  'terms':['已校正仪器响应','观察者 CIE 1931 · 2°'],
  'columns':['波长 → nm','辐射功率 → Y'],
};

class _Single extends FlowApi {
  @override
  Future<dynamic> postJson(String path,Map<String,dynamic> body) async {
    if(body['action']=='step'&&done.containsKey('quality')&&body['research_confirmation']==null){
      calls.add(body);
      if(calls.length>24) throw StateError('Approval did not stop the workflow');
      return {'id':'run','revision':calls.length,
        'state':{'done':done,'reviewed':true,'research_review':_pending(0)}};
    }
    return super.postJson(path,body);
  }
}

class _Group extends GroupApi {
  @override
  Future<dynamic> postJson(String path,Map<String,dynamic> body) async {
    final response=await super.postJson(path,body);
    if(body['action']=='start') return {
      ...response as Map,'flow':{...flow,'spec':_recipe},
      'items':[for(int i=0;i<2;i++){
        ...row(i,step:1,review:true),'sha256':'b'*64,'research_review':_pending(i)
      }]
    };
    if(body['action']=='step')return {...response as Map,'sha256':'b'*64};
    return response;
  }
}

Future<void> _launch(WidgetTester t, Widget child) async {
  await t.binding.setSurfaceSize(const Size(1280,1040));
  addTearDown(()=>t.binding.setSurfaceSize(null));
  await t.pumpWidget(MaterialApp(theme:buildTheme(Tok.light,Brightness.light),
    home:Scaffold(body:child)));
  await t.pumpAndSettle();
}

final check=find.byKey(const ValueKey('workflow-research-check'));
final approve=find.byKey(const ValueKey('workflow-research-confirm'));

Future<void> _tap(WidgetTester t,Finder finder) async {
  final target=finder.first;
  await t.ensureVisible(target);
  await t.pumpAndSettle();
  await t.tap(target);
  await t.pumpAndSettle();
}

void main(){
  testWidgets('single run stops, cancel leaves data unchanged, explicit review does not enter the template',(t)async{
    final api=_Single();
    addTearDown(api.close);
    await _launch(t, WorkflowDialog(api:api,project:'P',assets:[
      {'id':'a','name':'emission.csv','kind':'table','sha256':'b'*64,'metadata':{}}
    ],initialSpec:_recipe));
    await t.enterText(find.byType(TextField).first,'发射');
    await _tap(t,find.text('保存模板'));
    await _tap(t,find.text('运行全部'));
    await _tap(t,find.text('确认复核并继续'));
    expect(api.done.keys,['quality']);
    final count=api.calls.length;
    await _tap(t,find.text('复核当前样品'));
    expect(find.text('P · emission.csv'),findsOneWidget);
    expect(find.text('波长 → nm'),findsOneWidget);
    expect(t.widget<FilledButton>(approve).onPressed,isNull);
    await _tap(t,check);
    await _tap(t,find.text('暂不计算'));
    expect(api.calls.length,count);
    await _tap(t,find.text('复核条件并单步'));
    expect(t.widget<FilledButton>(approve).onPressed,isNull);
    await _tap(t,check);
    await _tap(t,approve);
    expect(api.calls.last['node'],'emission_cie');
    expect(api.calls.last['research_confirmation'],{'confirmed':true,'token':'sample-0'});
    expect(api.done.keys,['quality','emission_cie']);
    expect(api.flow!['spec'],_recipe);
    expect(t.takeException(),isNull);
  });

  testWidgets('group rows for the same bytes require independent checks',(t)async{
    final api=_Group();
    addTearDown(api.close);
    await _launch(t,WorkflowGroupsDialog(api:api,project:'p0',anchor:'a0',flow:{...api.flow,'spec':_recipe}));
    await _tap(t,find.text('选中可用项'));
    await _tap(t,find.text('建立任务'));
    for(int k=0;k<2;k++){
      await _tap(t,find.textContaining('复核样品条件'));
      expect(find.text('S$k · p$k.csv'),findsOneWidget);
      expect(t.widget<FilledButton>(approve).onPressed,isNull);
      await _tap(t,check);
      await _tap(t,approve);
      expect(api.calls.last['run'],'r$k');
      expect(api.calls.last['research_confirmation'],{'confirmed':true,'token':'sample-$k'});
    }
    expect(t.takeException(),isNull);
  });
}
