import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/reference_dialog.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class TestReferenceApi extends Api {
  TestReferenceApi() : super('http://localhost');
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> payload) async {
    expect(path, '/api/desktop/project/reference');
    expect(payload,
        {'project': 'p', 'result': 'r', 'query': 'Quartz', 'tolerance': 3.0});
    return {
      'conditions': {'laser_nm': 532},
      'warnings': [],
      'window': [100, 300],
      'total': 1,
      'tolerance': 3,
      'candidates': [
        {
          'name': 'Quartz',
          'id': 'R123',
          'condition': '不同',
          'wavelength': '785 nm',
          'reference_count': 1,
          'package': 'demo',
          'entry': 'r.txt',
          'type': 'Processed',
          'pairs': [
            [150, 152]
          ],
          'unmatched': [260]
        }
      ]
    };
  }
}

void main() {
  testWidgets(
      'Raman evidence shows signed differences and clears stale matches',
      (tester) async {
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: ReferenceDialog(
                api: TestReferenceApi(), project: 'p', result: 'r'))));
    await tester.enterText(find.byType(TextField).first, 'Quartz');
    await tester.tap(find.text('检索本地库'));
    await tester.pumpAndSettle();
    expect(find.textContaining('激光波长不同'), findsOneWidget);
    await tester.tap(find.textContaining('命中 1/2'));
    await tester.pumpAndSettle();
    expect(find.textContaining('150.000 → 152.000  (-2.000)'), findsOneWidget);
    expect(find.textContaining('未解释峰 / cm⁻¹  260.000'), findsOneWidget);
    await tester.enterText(find.byType(TextField).last, '0');
    await tester.pumpAndSettle();
    expect(find.textContaining('命中 1/2'), findsNothing);
    await tester.tap(find.text('检索本地库'));
    await tester.pumpAndSettle();
    expect(find.textContaining('容差范围'), findsOneWidget);
  });
}
