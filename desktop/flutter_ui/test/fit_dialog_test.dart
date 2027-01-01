import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/fit_dialog.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:crystal_ui/ui/peak_review.dart' show FitSourcePlot;
import 'package:flutter_test/flutter_test.dart';

class FitApi extends Api {
  FitApi() : super('http://localhost');
  final saved = <Map>[];
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (path.endsWith('fit-source')) {
      final c = body['channel'] as int;
      return {
        'axis': '2θ (°)',
        'channel': c,
        'samples': List.generate(6001, (i) => i / 100),
        'series': [
          {
            'x': [0, 30, 60],
            'y': [0, c + 1, 0]
          }
        ]
      };
    }
    saved.add(body);
    if (saved.length == 1) throw Exception('峰数不足');
    return <String, dynamic>{'id': 'new'};
  }
}

void main() {
  testWidgets('分峰范围预览按 Esc 不触发计算，释放提交一次，双击恢复', (t) async {
    final selections = <(double,double)>[];
    await t.pumpWidget(MaterialApp(home:Scaffold(body:FitSourcePlot(
      source:const {'series':[{'x':[1,2,3,4],'y':[2,5,1,2],'label':'UV'}],'axis':'nm'},
      window:const (2.0,3.0), select:(a,b)=>selections.add((a,b)),
    ))));
    final f = find.byKey(const Key('fit-range-plot'));
    final g = await t.startGesture(t.getCenter(f));
    await g.moveBy(const Offset(50,0));
    await t.pump();
    expect(selections,isEmpty);
    await t.sendKeyEvent(LogicalKeyboardKey.escape);
    await g.up();
    await t.pumpAndSettle();
    expect(selections,isEmpty);
    await t.drag(f,const Offset(-100,0));
    await t.pumpAndSettle();
    expect(selections,hasLength(1));
    await t.tap(f);
    await t.pump(const Duration(milliseconds:80));
    await t.tap(f);
    await t.pumpAndSettle();
    expect(selections.last,(1.0,4.0));
  });
  testWidgets('manual seed and fixed center reach fit request', (tester) async {
    await tester.binding.setSurfaceSize(const Size(1200, 1120));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    final api = FitApi();
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: FitDialog(api: api, project: 'p', asset: const {
      'id': 'a',
      'kind': 'raman',
      'metadata': {
        'channels': ['A'],
        'range': [0, 40]
      }
    }))));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.text('添加初始峰'));
    await tester.tap(find.text('添加初始峰'));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.text('固定峰位'));
    await tester.tap(find.byType(Checkbox).last);
    await tester.enterText(find.byType(TextFormField).first, '13.5');
    await tester.pumpAndSettle();
    await tester.tap(find.text('分析并保存'));
    await tester.pumpAndSettle();
    final seed = api.saved.single['options']['initial_peaks'].single;
    expect(seed['center'], 13.5);
    expect(seed['fixed'], true);
    await tester.ensureVisible(find.byTooltip('删除初始峰'));
    await tester.tap(find.byTooltip('删除初始峰'));
    await tester.pumpAndSettle();
    expect(find.text('固定峰位'), findsNothing);
  });

  testWidgets(
      'new fit includes both endpoints and leaves default distance to engine',
      (tester) async {
    await tester.binding.setSurfaceSize(const Size(1000, 920));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    final api = FitApi();
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: FitDialog(api: api, project: 'p', asset: const {
      'id': 'a',
      'kind': 'raman',
      'metadata': {
        'channels': ['A'],
        'range': [0, 60]
      }
    }))));
    await tester.pumpAndSettle();
    await tester.tap(find.text('常数背景'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('指数衰减背景').last);
    await tester.pumpAndSettle();
    expect(find.textContaining('最小采样坐标'), findsOneWidget);
    await tester.enterText(find.byType(TextField).at(1), '0.08');
    await tester.pumpAndSettle();
    expect(tester.widget<FilledButton>(find.byType(FilledButton)).onPressed,
        isNull);
    await tester.enterText(find.byType(TextField).at(1), '0.09');
    await tester.pumpAndSettle();
    expect(find.text('区间内 10 / 6001 点'), findsOneWidget);
    await tester.tap(find.text('分析并保存'));
    await tester.pumpAndSettle();
    expect(api.saved.single.containsKey('parent'), isFalse);
    expect(api.saved.single['options']['background'], 'exponential');
    expect(api.saved.single['options'].containsKey('distance'), isFalse);
  });
  testWidgets('fit interval uses original points and preserves failed draft',
      (tester) async {
    await tester.binding.setSurfaceSize(const Size(1000, 920));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    final api = FitApi();
    Map? result;
    await tester.pumpWidget(MaterialApp(
        home: Builder(
            builder: (ctx) => Scaffold(
                body: TextButton(
                    child: const Text('edit'),
                    onPressed: () async {
                      result = await showDialog<Map>(
                          context: ctx,
                          builder: (_) =>
                              FitDialog(api: api, project: 'p', asset: const {
                                'id': 'a',
                                'kind': 'xrd',
                                'metadata': {
                                  'channels': ['A', 'B'],
                                  'range': [0, 60]
                                }
                              }, parent: const {
                                'id': 'old',
                                'data': {'summary': 'old fit'},
                                'params': {
                                  'lo': 10,
                                  'hi': 20,
                                  'distance': 0.15,
                                  'threshold': 7,
                                  'channel': 0,
                                  'shape': 'gaussian',
                                  'background': 'linear',
                                  'max_peaks': 3
                                }
                              }));
                    })))));
    await tester.tap(find.text('edit'));
    await tester.pumpAndSettle();
    expect(find.text('区间内 1001 / 6001 点'), findsOneWidget);
    expect(find.textContaining('待重算'), findsNothing);
    await tester.tap(find.text('全谱'));
    await tester.pumpAndSettle();
    expect(find.textContaining('待重算'), findsOneWidget);
    expect(tester.widget<FilledButton>(find.byType(FilledButton)).onPressed,
        isNull);
    await tester.tap(find.text('恢复原区间'));
    await tester.pumpAndSettle();
    expect(find.textContaining('待重算'), findsNothing);
    await tester.tap(find.byType(DropdownButton<int>));
    await tester.pumpAndSettle();
    await tester.tap(find.text('B').last);
    await tester.pumpAndSettle();
    final rect = tester.getRect(find.byKey(const Key('fit-range-plot')));
    final dx = rect.width - 89;
    await tester.dragFrom(
        Offset(rect.left + 65 + dx * .75, rect.center.dy), Offset(-dx * .5, 0));
    await tester.pumpAndSettle();
    expect(find.text('区间内 3001 / 6001 点'), findsOneWidget);
    await tester.tap(find.text('重算并保存新版本'));
    await tester.pumpAndSettle();
    expect(find.textContaining('峰数不足'), findsOneWidget);
    expect(api.saved.single['parent'], 'old');
    expect(api.saved.single['options'], {
      'lo': 15,
      'hi': 45,
      'distance': 0.15,
      'threshold': 7,
      'channel': 1,
      'shape': 'gaussian',
      'background': 'linear',
      'max_peaks': 3
    });
    await tester.tap(find.text('重算并保存新版本'));
    await tester.pumpAndSettle();
    expect(result?['id'], 'new');
  });
}
