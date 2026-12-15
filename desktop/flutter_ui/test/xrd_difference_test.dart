import 'package:crystal_ui/ui/peak_review.dart';
import 'package:crystal_ui/ui/xrd_difference_dialog.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets('XRD difference dialog returns explicit methods', (tester) async {
    Map<String, dynamic>? result;
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: Builder(
                builder: (context) => ElevatedButton(
                    onPressed: () async {
                      result = await showDialog<Map<String, dynamic>>(
                          context: context,
                          builder: (_) => const XrdDifferenceDialog());
                    },
                    child: const Text('打开'))))));
    await tester.tap(find.text('打开'));
    await tester.pumpAndSettle();
    expect(find.text('生成 XRD 差值图'), findsOneWidget);
    expect(find.textContaining('不是精修'), findsOneWidget);

    await tester.tap(find.byKey(const Key('difference-generate')));
    await tester.pumpAndSettle();
    expect(result, {
      'grid': 'measured',
      'background': 'none',
      'scale_mode': 'least_squares',
    });
  });

  testWidgets('uniform grid, linear background and manual scale are explicit',
      (tester) async {
    Map<String, dynamic>? result;
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: Builder(
                builder: (context) => ElevatedButton(
                    onPressed: () async {
                      result = await showDialog<Map<String, dynamic>>(
                          context: context,
                          builder: (_) => const XrdDifferenceDialog());
                    },
                    child: const Text('打开'))))));
    await tester.tap(find.text('打开'));
    await tester.pumpAndSettle();

    await tester.tap(find.byKey(const Key('difference-grid')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('均匀网格').last);
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('difference-grid-step')), findsOneWidget);
    await tester.enterText(
        find.byKey(const Key('difference-grid-step')), '0.05');

    await tester.tap(find.byKey(const Key('difference-background')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('两端点分别线性扣背景').last);
    await tester.pumpAndSettle();

    await tester.tap(find.byKey(const Key('difference-scale-mode')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('手动比例').last);
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('difference-scale')), findsOneWidget);
    await tester.enterText(find.byKey(const Key('difference-scale')), '1.25');

    await tester.tap(find.byKey(const Key('difference-generate')));
    await tester.pumpAndSettle();
    expect(result, {
      'grid': 'uniform',
      'grid_step': .05,
      'background': 'linear_endpoints',
      'scale_mode': 'manual',
      'intensity_scale': 1.25,
    });
  });

  testWidgets('cancel and invalid spacing do not return a method',
      (tester) async {
    Map<String, dynamic>? result;
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: Builder(
                builder: (context) => ElevatedButton(
                    onPressed: () async {
                      result = await showDialog<Map<String, dynamic>>(
                          context: context,
                          builder: (_) => const XrdDifferenceDialog());
                    },
                    child: const Text('打开'))))));
    await tester.tap(find.text('打开'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('取消'));
    await tester.pumpAndSettle();
    expect(result, isNull);

    await tester.tap(find.text('打开'));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('difference-grid')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('均匀网格').last);
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('difference-grid-step')), '0');
    await tester.tap(find.byKey(const Key('difference-generate')));
    await tester.pumpAndSettle();
    expect(result, isNull);
    expect(find.textContaining('请输入'), findsOneWidget);
    expect(find.text('生成 XRD 差值图'), findsOneWidget);
  });

  testWidgets('difference and hkl ticks share the spectrum plot',
      (tester) async {
    await tester.binding.setSurfaceSize(const Size(430, 900));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    final x = List.generate(21, (i) => i.toDouble());
    final data = <String, dynamic>{
      'axis': '2θ (°)',
      'series': [
        {'label': '实测 · 归一化', 'x': x, 'y': x.map((v) => 10 + v).toList()},
        {'label': '模拟 · 对齐缩放', 'x': x, 'y': x.map((v) => 9 + v).toList()},
      ],
      'residual': {
        'label': '差值 · 实测 − 模拟',
        'axis_label': '差值',
        'x': x,
        'y': List.filled(21, 1.0),
      },
      'rows': [
        {'h': 1, 'k': 0, 'l': 0, 'pred': 5.0, 'status': '命中'},
        {'h': 2, 'k': 0, 'l': 0, 'pred': 10.0, 'status': '未匹配'},
      ],
      'warnings': ['差值仅用于目视比较，不是精修、相含量或定量结果。'],
    };
    await tester
        .pumpWidget(MaterialApp(home: Scaffold(body: PeakReview(data: data))));
    expect(find.textContaining('不是精修'), findsOneWidget);
    expect(find.textContaining('(1 0 0)'), findsOneWidget);
    final plot = find.byKey(const Key('spectrum-plot'));
    expect(plot, findsOneWidget);
    final painter = tester
        .widget<CustomPaint>(
            find.descendant(of: plot, matching: find.byType(CustomPaint)))
        .painter as dynamic;
    expect(painter.reflections.length, 2);
    expect(painter.residual['label'], '差值 · 实测 − 模拟');
    expect(tester.takeException(), isNull);
  });
}
