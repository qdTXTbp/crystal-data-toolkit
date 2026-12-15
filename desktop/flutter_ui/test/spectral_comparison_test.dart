import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/comparison.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class SpectralApi extends Api {
  SpectralApi() : super('http://localhost');
  Map? sent;
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> payload) async {
    expect(path, '/api/desktop/project/analyze');
    sent = payload;
    return <String, dynamic>{'id': 'r'};
  }
}

void main() {
  testWidgets('spectral comparison persists monochrome and point facets',
      (tester) async {
    final api = SpectralApi();
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: ComparisonDialog(api: api, project: 'p1', items: [
      for (int i = 0; i < 2; i++)
        <String, dynamic>{
          'sample': 'S$i',
          'project': 'p$i',
          'id': 'c$i',
          'name': '$i.csv',
          'channels': ['Y'],
          'conditions': {'point': 'P1', 'polarization': i == 0 ? 'VH' : 'VV'},
          'observation': {},
          'kind': 'raman'
        }
    ]))));
    await tester.tap(find.text('按样品'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('按测点').last);
    await tester.pumpAndSettle();
    for (final label in ['按组分面', '黑白线型', 'S0 · 0.csv', 'S1 · 1.csv']) {
      await tester.ensureVisible(find.text(label));
      await tester.tap(find.text(label));
      await tester.pumpAndSettle();
    }
    await tester.tap(find.text('保存对照 · 2 / 32'));
    await tester.pumpAndSettle();
    expect(api.sent?['options']['palette'], 'mono');
    expect(api.sent?['options']['facets'], true);
    expect(api.sent?['options']['group'], 'point');
    expect(tester.takeException(), isNull);
  });
}
