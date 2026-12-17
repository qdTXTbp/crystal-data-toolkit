import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/fit_dialog.dart';
import 'package:crystal_ui/ui/fit_seed_editor.dart';
import 'package:crystal_ui/ui/peak_review.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class _Signals extends Api {
  _Signals() : super('http://localhost');
  final calls = <Map>[];
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    calls.add(body);
    if (path.endsWith('analyze')) throw Exception('模拟失败');
    final window = body['peakWindow'];
    final xs = [
      for (int x = 0; x <= 100; x++)
        if (x != 48 && x != 49) x
    ];
    return {
      'channel': body['channel'],
      'axis': 'cm⁻¹',
      'samples': xs,
      if (window != null) 'peakWindow': window,
      'series': [
        {
          'label': 'A',
          'x': window == null ? [0, 100] : xs,
          'y': window == null
              ? [1, 1]
              : [for (final x in xs) x == 50 ? 21 : (x == 88 ? 6 : 1)],
        }
      ]
    };
  }
}

Future<_Signals> open(WidgetTester t, {List<SeedRow>? seeds}) async {
  await t.binding.setSurfaceSize(const Size(1100, 1000));
  addTearDown(() => t.binding.setSurfaceSize(null));
  final api = _Signals();
  addTearDown(api.close);
  await t.pumpWidget(MaterialApp(
      home: Scaffold(
          body: FitDialog(
              api: api,
              project: 'p',
              asset: const {
                'id': 'r',
                'metadata': {
                  'range': [0, 100],
                  'channels': ['A', 'B']
                }
              },
              parent: seeds == null
                  ? null
                  : {
                      'id': 'prev',
                      'data': {'summary': 'original'},
                      'params': {
                        'initial_peaks': seeds,
                        'distance': 3,
                        'lo': 0,
                        'hi': 100,
                        'shape': 'gaussian',
                        'channel': 0,
                        'max_peaks': 4,
                        'threshold': 7,
                        'background': 'const',
                        'share_width': true
                      }
                    }))));
  await t.pumpAndSettle();
  await tap(t, '图上选峰');
  expect(api.calls.last['peakWindow'], [0, 100]);
  expect(find.byType(FitSeedEditor), findsOneWidget);
  return api;
}

Future<void> tap(WidgetTester t, String text) async {
  final f = find.text(text);
  await t.ensureVisible(f);
  await t.tap(f);
  await t.pumpAndSettle();
}

Offset at(WidgetTester t, num x) {
  final rect = t.getRect(find.byKey(const Key('seed-plot')));
  return Offset(
      rect.left +
          FitSourcePlot.left +
          (rect.width - FitSourcePlot.left - FitSourcePlot.right) * x / 100,
      rect.center.dy);
}

Future<void> move(WidgetTester t, num x, num target) async {
  await t.dragFrom(at(t, x), at(t, target) - at(t, x));
  await t.pumpAndSettle();
}

SeedRow seed(num center) =>
    {'center': center, 'height': 2.0, 'fwhm': 4.0, 'fixed': false};

void main() {
  testWidgets('原谱全分辨率吸附、拖动、删除、撤销及保存', (t) async {
    final api = await open(t);
    await t.tapAt(at(t, 49.1));
    await t.pumpAndSettle();
    expect(find.text('1 · 50'), findsOneWidget);
    await move(t, 50, 65);
    expect(find.text('1 · 65'), findsOneWidget);
    await tap(t, '删除所选峰');
    expect(find.text('1 · 65'), findsNothing);
    await tap(t, '撤销选峰');
    await tap(t, '应用初始峰');
    expect(api.calls.length, 2);
    await tap(t, '分析并保存');
    expect(api.calls.last['options']['initial_peaks'], [
      {'center': 65, 'height': 20, 'fwhm': 10, 'fixed': false}
    ]);
    await tap(t, '图上选峰');
    await move(t, 65, 40);
    await tap(t, '放弃修改');
    await tap(t, '分析并保存');
    expect(api.calls.last['options']['initial_peaks'].single['center'], 65);
  });

  testWidgets('不跨越面积基准或边界，不移动固定峰，保留子峰参数', (t) async {
    final original = [
      seed(20),
      {...seed(40), 'fixed': true},
      {
        ...seed(70),
        'shape': 'gaussian',
        'area_ratio': 2,
        'bounds': {
          'center': [55, 80]
        }
      }
    ];
    final api = await open(t, seeds: original);
    await move(t, 40, 44);
    expect(find.textContaining('峰位已固定'), findsOneWidget);
    await move(t, 20, 46);
    expect(find.textContaining('不能改变面积比'), findsOneWidget);
    await move(t, 70, 90);
    expect(find.textContaining('约束范围'), findsOneWidget);
    await move(t, 70, 60);
    await t.tapAt(at(t, 80));
    await t.pumpAndSettle();
    expect(find.textContaining('峰高不为正'), findsOneWidget);
    await t.tapAt(at(t, 88));
    await t.pumpAndSettle();
    await tap(t, '应用初始峰');
    expect(find.textContaining('待重算'), findsOneWidget);
    await tap(t, '重算并保存新版本');
    final rows = api.calls.last['options']['initial_peaks'];
    expect(rows[0], original[0]);
    expect(rows[1], original[1]);
    expect(rows[2], {...original[2], 'center': 60});
    expect(rows[3]['fwhm'], 4);
    expect(original[2]['center'], 70);
    expect(api.calls.last['parent'], 'prev');
  });

  testWidgets('两个通道独立维护手动初值', (t) async {
    final api = await open(t);
    await t.tapAt(at(t, 50));
    await t.pumpAndSettle();
    await tap(t, '应用初始峰');
    for (final label in ['B', 'A']) {
      await t.tap(find.byType(DropdownButton<int>));
      await t.pumpAndSettle();
      await tap(t, label);
      await tap(t, '分析并保存');
      final opts = api.calls.last['options'];
      expect(opts['channel'], label == 'B' ? 1 : 0);
      expect(opts.containsKey('initial_peaks'), label == 'A');
    }
  });
}
