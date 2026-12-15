import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/comparison.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class CrystalApi extends Api {
  CrystalApi() : super('http://localhost');
  Map? sent;
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> payload) async {
    expect(path, '/api/desktop/project/analyze');
    sent = payload;
    return <String, dynamic>{'id': 'r'};
  }
}

void main() {
  testWidgets('CIF uses shared view settings and current project first',
      (tester) async {
    final api = CrystalApi();
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: ComparisonDialog(api: api, project: 'p1', items: [
      for (int i = 0; i < 2; i++)
        <String, dynamic>{
          'sample': 'S$i',
          'project': 'p$i',
          'id': 'c$i',
          'name': '$i.cif',
          'channels': [],
          'conditions': {},
          'observation': {},
          'kind': 'structure'
        }
    ]))));
    expect(find.text('独立归一化'), findsNothing);
    for (final pair in [
      ['晶向 [001]', '晶向 [110]'],
      ['色觉友好', '黑白标记']
    ]) {
      await tester.tap(find.text(pair.first));
      await tester.pumpAndSettle();
      await tester.tap(find.text(pair.last).last);
      await tester.pumpAndSettle();
    }
    for (int i = 0; i < 2; i++) {
      await tester.tap(find.text('S$i · $i.cif'));
      await tester.pumpAndSettle();
    }
    await tester.tap(find.text('保存对照 · 2 / 6'));
    await tester.pumpAndSettle();
    expect(api.sent?['asset'], 'c1');
    expect(api.sent?['options']['palette'], 'mono');
    expect(api.sent?['options']['direction'], '110');
    expect(api.sent?['options']['items'][1]['id'], 'c0');
    expect(tester.takeException(), isNull);
  });
}
