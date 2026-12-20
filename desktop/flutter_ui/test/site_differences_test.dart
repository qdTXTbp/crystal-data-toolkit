import 'package:crystal_ui/ui/comparison.dart';
import 'package:crystal_ui/ui/site_differences.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'crystal_comparison_test.dart' show CrystalApi;

void main() {
  const check = ValueKey('contrast-compare-sites');
  for (final useSites in [false, true]) {
    testWidgets('site comparison requires current CIF selection confirmation ($useSites)', (t) async {
      await t.binding.setSurfaceSize(const Size(1080, 850));
      addTearDown(() => t.binding.setSurfaceSize(null));
      final api = CrystalApi();
      await t.pumpWidget(MaterialApp(home: Scaffold(
        body: ComparisonDialog(api: api, project: 'p1', items: [
          for (int i = 0; i < 4; i++)
            <String, dynamic>{
              'sample': 'S$i',
              'project': i == 3 ? 'p1' : 'p$i',
              'id': 'file$i',
              'name': i == 3 ? 'spectrum.csv' : '$i.cif',
              'channels': [],
              'conditions': {},
              'observation': {},
              'kind': i == 3 ? 'raman' : 'structure',
            },
        ]),
      )));
      final box = find.byKey(check);
      Future<void> tap(Finder finder) async {
        await t.tap(finder);
        await t.pumpAndSettle();
      }
      Future<void> select(int number) => tap(find.text('S$number · $number.cif'));
      bool checked() => t.widget<CheckboxListTile>(box).value == true;
      await select(0);
      expect(box, findsNothing);
      await select(1);
      expect(find.text('比较独立位点 · 基准 S1 · 1.cif'), findsOneWidget);
      expect(checked(), isFalse);
      await tap(box);
      expect(checked(), isTrue);
      await select(2);
      expect(checked(), isFalse);
      await tap(box);
      await select(2);
      expect(checked(), isFalse);
      await tap(box);
      await tap(find.text('晶体结构 · CIF'));
      await tap(find.text('拉曼').last);
      expect(box, findsNothing);
      await tap(find.text('拉曼'));
      await tap(find.text('晶体结构 · CIF').last);
      await select(0);
      await select(1);
      expect(checked(), isFalse);
      if (useSites) await tap(box);
      await tap(find.text('保存对照 · 2 / 6'));
      final options = api.sent!['options'] as Map;
      expect(options.containsKey('compare_sites'), useSites);
      if (useSites) expect(options['compare_sites'], isTrue);
      expect(api.sent!['asset'], 'file1');
    });
  }

  testWidgets('site differences expose scope, archive filename and paged rows', (t) async {
    await t.pumpWidget(MaterialApp(home: Scaffold(
      body: ListView(children: [
        SiteDifferences(english: false, rows: [
          for (int i = 0; i < 31; i++) {'位点': 'O$i', 'Δx': i / 1000},
        ]),
      ]),
    )));
    expect(find.textContaining('不能据此推断真实原子迁移'), findsOneWidget);
    await t.tap(find.text('独立位点差异 · 31 条'));
    await t.pumpAndSettle();
    expect(find.textContaining('site-differences.csv'), findsOneWidget);
    expect(find.text('O30'), findsNothing);
    await t.tap(find.byIcon(Icons.chevron_right));
    await t.pumpAndSettle();
    expect(find.text('O30'), findsOneWidget);
  });
}
