import 'dart:convert';
import 'dart:math' as math;
import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/analysis_plot.dart';
import 'package:crystal_ui/ui/diffraction_review.dart';
import 'package:crystal_ui/ui/gsas_exchange.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'scientific_views_test.dart' show render,common,sample;

class _Sample extends Api {
  _Sample():super('http://localhost');
  @override
  Future<dynamic> postJson(String path,Map<String,dynamic> body) async {
    expect(body['action'],'read');
    expect(body['channel'],1);
    return <String,dynamic>{
      ...body,
      'source':{'asset':'file','project':'p','kind':'xrd','x_unit':'°',
        'channel':1,'sha256':'digest'},
      'range':[20,30],
      'series':[{'x':List.generate(101,(i)=>20+i/10),
          'y':List.generate(101,(i)=>i%18),
          'role':'input'}],
    };
  }
}

void main(){
  testWidgets('An hkl click uses the actual lane even for coincident peaks', (t)async {
    final result=jsonDecode(jsonEncode(common)) as Map<String,dynamic>;
    result['data']['multiphase']['phases'][1]['ticks'][0]['x']=21;
    result['data']['rows'][1]['预测 2θ (°)']=21;
    await render(t, DiffractionReview(asset:sample,result:result,english:false,expert:true,run:(_){}));
    final plot=find.byKey(const Key('xrd-profile'));
    final box=t.getRect(plot);
    final chart=t.widget<AnalysisPlot>(plot);
    final main=chart.height-46-32-26-math.max(61.0,(chart.height-32)*.21);
    final x=71+(box.width-71-22)/3;
    await t.tapAt(box.topLeft+Offset(x, main+24));
    await t.pumpAndSettle();
    expect(t.widget<AnalysisPlot>(plot).activeLane,1);
    expect(find.textContaining('#2   ·   hkl 0 2 2'),findsOneWidget);
    final before=t.widget<AnalysisPlot>(plot).domain;
    await t.dragFrom(box.topLeft+Offset(77, 48),Offset(box.width*.54,0));
    await t.pumpAndSettle();
    expect(t.widget<AnalysisPlot>(plot).domain,isNot(before));
    expect(t.widget<AnalysisPlot>(plot).difference!.y,[1,0,-2,8]);
    expect(t.takeException(),isNull);
  });

  testWidgets('GSAS excludes only committed closed intervals and keeps precision', (t)async{
    final api=_Sample();
    addTearDown(api.close);
    String? accepted;
    await t.pumpWidget(MaterialApp(home:Scaffold(body:Builder(builder:(context)=>
      TextButton(onPressed:()async{
        accepted=await chooseGsasIntervals(context,api,'p',{...sample,'sha256':'digest'},1,'20.1,20.6');
      },child:const Text('go'))))));
    await t.tap(find.text('go'));
    await t.pumpAndSettle();
    final plot=find.byKey(const Key('gsas-exclusion-plot'));
    final box=t.getRect(plot);
    final field=find.byKey(const Key('gsas-exclusion-exact'));
    String value()=>t.widget<TextField>(field).controller!.text;
    final a=await t.startGesture(box.center);
    await a.moveBy(const Offset(75,0));
    await t.pump();
    await t.sendKeyEvent(LogicalKeyboardKey.escape);
    await a.up();
    await t.pumpAndSettle();
    expect(value(),'20.1,20.6');
    await t.dragFrom(box.center,const Offset(124,0));
    await t.pumpAndSettle();
    expect(parseGsasExcludedRanges(value()),hasLength(2));
    final use=find.byKey(const Key('gsas-use-exclusions'));
    await t.enterText(field,'22.1,23\n23,24');
    await t.pump();
    expect(t.widget<FilledButton>(use).onPressed,isNull);
    const typed='21.123456789,23.5\n25,25';
    await t.enterText(field,typed);
    await t.pump();
    await t.tap(use);
    await t.pumpAndSettle();
    expect(accepted,typed);
    expect(t.takeException(),isNull);
  });
}
