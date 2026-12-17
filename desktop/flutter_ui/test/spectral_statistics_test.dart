import 'package:crystal_ui/ui/comparison.dart';
import 'package:crystal_ui/ui/spectral_options.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'spectral_comparison_test.dart' show SpectralApi;

void main() {
  testWidgets(
      'PCA anchors at current sample and keeps the selected processed version',
      (t) async {
    final api = SpectralApi();
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: ComparisonDialog(api: api, project: 'p1', items: [
      for (int i = 0; i < 2; i++)
        <String, dynamic>{
          'sample': 'S$i',
          'project': 'p$i',
          'id': 'c$i',
          'name': '$i.csv',
          'kind': 'raman',
          'channels': ['Y'],
          'conditions': {},
          'observation': {},
          if (i == 1)
            'prepared': [
              {
                'id': 'r1',
                'channel': 0,
                'version': 1,
                'smooth': 'sg',
                'baseline': 'asls'
              }
            ]
        }
    ]))));
    Future<void> pick(String label) async {
      final f = find.text(label).last;
      await t.ensureVisible(f);
      await t.tap(f);
      await t.pumpAndSettle();
    }

    for (final label in ['S0 · 0.csv', 'S1 · 1.csv', '光谱统计', 'PCA 与聚类']) {
      await pick(label);
    }
    await t.ensureVisible(find.text('原谱').first);
    await t.tap(find.text('原谱').first);
    await t.pumpAndSettle();
    await pick('处理谱 v1 · sg / asls');
    await pick('计算并归档');
    expect(api.sent?['operation'], 'spectral_stats');
    expect(api.sent?['project'], 'p1');
    final options = api.sent!['options'];
    expect(options['items'][0]['result'], 'r1');
    expect(options['mode'], 'pca');
    expect(options.containsKey('lo'), false);
    expect(t.takeException(), isNull);
  });
  testWidgets('wide scan switches back to long columns with edited range',
      (t) async {
    Map? saved;
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: Builder(
                builder: (ctx) => TextButton(
                    onPressed: () async {
                      saved = await showDialog<Map>(
                          context: ctx,
                          builder: (_) =>
                              const ScanDialog(asset: {}, previous: {
                                'layout': 'wide',
                                'columns': [],
                                'lo': 100,
                                'hi': 200,
                                'unit': 'counts',
                                'metric': 'area'
                              }));
                    },
                    child: const Text('scan'))))));
    await t.tap(find.text('scan'));
    await t.pumpAndSettle();
    await t.tap(find.byKey(const ValueKey('layout')));
    await t.pumpAndSettle();
    await t.tap(find.text('长表 · 每行一个读数').last);
    await t.pumpAndSettle();
    await t.enterText(find.byKey(const ValueKey('积分窗-lo')), '110');
    await t.tap(find.text('生成面扫描图'));
    await t.pumpAndSettle();
    expect(saved?['columns'], [1, 2, 3, 4]);
    expect(saved?['metric'], 'area');
    expect(saved?['lo'], 110);
    expect(t.takeException(), isNull);
  });
}
