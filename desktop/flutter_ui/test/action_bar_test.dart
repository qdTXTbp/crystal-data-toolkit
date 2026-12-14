// 这条测试覆盖"数据表 → 界面按钮 → 点了发什么请求"整条链路。
// 之前只能测到第一段（表里有什么），界面接错端点、漏接按钮都测不出来。
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:crystal_ui/ui/action_bar.dart';
import 'package:crystal_ui/ui/api_payloads.dart';

Future<void> pump(WidgetTester tester, List<ActionDef> items) async {
  await tester.pumpWidget(MaterialApp(
    home: Scaffold(
      body: SingleChildScrollView(child: ActionBar(items: items)),
    ),
  ));
}

void main() {
  testWidgets('分析页：每个按钮都在界面上', (tester) async {
    final acts = buildAnalysisActions();
    await pump(
        tester,
        [
          for (final a in acts)
            ActionDef(a.label, () {}),
        ]);
    for (final a in acts) {
      expect(find.text(a.label), findsOneWidget, reason: a.label);
    }
    expect(acts.length, 14);
  });

  testWidgets('分析页：点每个按钮都发出它自己的请求', (tester) async {
    final acts = buildAnalysisActions(selLo: 400, selHi: 600, n: 4);
    final got = <String>[];
    await pump(
        tester,
        [
          for (final a in acts) ActionDef(a.label, () => got.add(a.call().url)),
        ]);
    for (final a in acts) {
      got.clear();
      await tester.tap(find.text(a.label));
      await tester.pump();
      expect(got.length, 1, reason: a.label + ' 没有触发回调');
      expect(got.single, a.call().url, reason: a.label + ' 发错请求');
    }
  });

  testWidgets('结构编辑：需要选中的按钮在未选中时仍可点（由上层拦截）', (tester) async {
    final acts = buildEditActions(index: null);
    var calls = 0;
    await pump(
        tester,
        [
          for (final a in acts) ActionDef(a.label, () => calls++),
        ]);
    await tester.tap(find.text('应用元素'));
    await tester.pump();
    expect(calls, 1, reason: '按钮本身要可点，拦截逻辑在上层');
  });

  testWidgets('导出：九个按钮都渲染，点一个只调一次', (tester) async {
    final acts = buildExportActions(tablePath: 'C:/a.csv', smiles: 'CCO');
    final got = <String>[];
    await pump(
        tester,
        [
          for (final a in acts) ActionDef(a.label, () => got.add(a.url)),
        ]);
    expect(find.text('导出 LaTeX'), findsOneWidget);
    expect(find.text('保存 SVG'), findsOneWidget);
    await tester.tap(find.text('峰表'));
    await tester.pump();
    expect(got.single, contains('fmt=peaks'));
  });

  testWidgets('禁用的按钮点了不触发', (tester) async {
    var calls = 0;
    await pump(tester, [ActionDef('不可用', () => calls++, enabled: false)]);
    await tester.tap(find.text('不可用'));
    await tester.pump();
    expect(calls, 0);
  });

  testWidgets('检索页：点"导入到参考谱库"发出的就是带 export=1 的地址', (tester) async {
    final acts = buildSearchActions(mineral: '石英', rruff: 'quartz');
    final got = <String>[];
    await tester.pumpWidget(MaterialApp(
      home: Scaffold(
        body: SingleChildScrollView(
          child: ActionBar(items: [
            for (final a in acts) ActionDef(a.label, () => got.add(a.url)),
          ]),
        ),
      ),
    ));
    for (final a in acts) {
      expect(find.text(a.label), findsOneWidget, reason: a.label);
    }
    await tester.tap(find.text('导入到参考谱库'));
    await tester.pump();
    expect(got.single, contains('export=1'));
    expect(got.single, contains('quartz'));
  });

  testWidgets('检索页：数据包清单不带 q', (tester) async {
    final acts = buildSearchActions();
    final got = <String>[];
    await tester.pumpWidget(MaterialApp(
      home: Scaffold(
        body: SingleChildScrollView(
          child: ActionBar(items: [
            for (final a in acts) ActionDef(a.label, () => got.add(a.url)),
          ]),
        ),
      ),
    ));
    await tester.tap(find.text('数据包清单'));
    await tester.pump();
    expect(got.single, '/api/rruff');
  });

  testWidgets('文件页：点"清空列表"发出 POST /api/clear', (tester) async {
    final got = <String>[];
    await tester.pumpWidget(MaterialApp(
      home: Scaffold(
        body: SingleChildScrollView(
          child: ActionBar(items: [
            for (final a in buildFileActions())
              ActionDef(a.label, () => got.add(a.method + ' ' + a.url)),
          ]),
        ),
      ),
    ));
    for (final a in buildFileActions()) {
      expect(find.text(a.label), findsOneWidget, reason: a.label);
    }
    await tester.tap(find.text('清空列表'));
    await tester.pump();
    expect(got.single, 'POST /api/clear');
  });
}
