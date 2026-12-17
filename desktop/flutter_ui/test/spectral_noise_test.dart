import 'package:crystal_ui/ui/spectral_stats.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'spectral_comparison_test.dart' show SpectralApi;

void main() {
  const items = [
    {'project': 'p', 'id': 'a', 'channel': 0},
    {'project': 'p', 'id': 'b', 'channel': 0},
  ];
  final catalog = [
    for (var i in items)
      <String, dynamic>{
        'id': i['id'],
        'sample': 'Example',
        'name': i['id'],
        'conditions': {'point': 'Q', 'laser_nm': 532, 'power_mw': 3}
      }
  ];
  Future<SpectralApi> show(WidgetTester t, {Map? previous}) async {
    await t.binding.setSurfaceSize(const Size(1040, 920));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = SpectralApi();
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: SpectralStatsDialog(
                api: api,
                items: items,
                catalog: catalog,
                kind: 'raman',
                group: 'temperature_c',
                previous: previous))));
    await t.pumpAndSettle();
    return api;
  }

  testWidgets('manual noise window and minimum are sent with bands', (t) async {
    final api = await show(t);
    expect(find.textContaining('532 nm'), findsWidgets);
    await t.enterText(find.byKey(const ValueKey('积分窗-lo')), '450');
    await t.enterText(find.byKey(const ValueKey('积分窗-hi')), '480');
    await t.tap(find.text('用原谱信噪比筛查'));
    await t.pumpAndSettle();
    await t.tap(find.text('计算并归档'));
    await t.pumpAndSettle();
    expect(api.sent, isNull);
    expect(find.textContaining('无峰窗起点。'), findsOneWidget);
    for (final entry in {'lo': '490', 'hi': '520', 'minimum': '7.5'}.entries) {
      final finder = find.byKey(ValueKey('noise-${entry.key}'));
      await t.ensureVisible(finder);
      await t.pumpAndSettle();
      await t.enterText(finder, entry.value);
    }
    await t.tap(find.text('计算并归档'));
    await t.pumpAndSettle();
    expect(api.sent?['options']['noise_window'],
        {'lo': 490, 'hi': 520, 'minimum': 7.5});
    expect(api.sent?['options']['group'], 'temperature_c');
    expect(t.takeException(), isNull);
  });

  testWidgets('editing retains prior noise settings but PCA omits them',
      (t) async {
    final api = await show(t, previous: const {
      'id': 'prior',
      'params': {
        'mode': 'bands',
        'lo': 450,
        'hi': 480,
        'noise_window': {'lo': 520, 'hi': 560, 'minimum': 9}
      }
    });
    expect(find.text('520'), findsOneWidget);
    await t.tap(find.text('PCA 与聚类'));
    await t.pumpAndSettle();
    expect(find.text('用原谱信噪比筛查'), findsNothing);
    await t.tap(find.text('计算并归档'));
    await t.pumpAndSettle();
    expect(api.sent?['parent'], 'prior');
    expect(api.sent?['options'].containsKey('noise_window'), isFalse);
    expect(t.takeException(), isNull);
  });
}
