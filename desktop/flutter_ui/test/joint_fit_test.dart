import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/joint_fit.dart';

class CatalogApi extends Api {
  CatalogApi() : super('http://localhost');
  Map? sent;
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    sent = body;
    throw Exception('共享范围没有交集');
  }
}

void main() {
  testWidgets(
      'joint fit keeps primary source and order after filtering and errors',
      (tester) async {
    final api = CatalogApi();
    await tester.binding.setSurfaceSize(const Size(1100, 920));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: JointFitDialog(api: api, record: const {
      'project': 'P1',
      'asset': 'a',
      'id': '1',
      'operation': 'fit',
      'params': {}
    }, catalog: [
      for (final k in ['2', '1', '3'])
        {
          'project': 'P$k',
          'sample': '样品$k',
          'name': '$k.csv',
          'id': k,
          'lo': 2,
          'hi': 22,
          'version': 1,
          'channel': 0,
          'shape': 'gaussian'
        }
    ]))));
    expect(tester.widget<FilledButton>(find.byType(FilledButton)).onPressed,
        isNull);
    await tester.tap(find.byKey(const ValueKey('3')));
    await tester.pump();
    await tester.enterText(find.byType(TextField), '2.csv');
    await tester.pump();
    expect(find.textContaining('区段 1'), findsOneWidget);
    await tester.tap(find.byType(Checkbox).at(1));
    await tester.tap(find.text('联合拟合并保存'));
    await tester.pumpAndSettle();
    expect(api.sent!['options']['sources'], [
      {'project': 'P1', 'id': '1'},
      {'project': 'P3', 'id': '3'}
    ]);
    expect(api.sent!['options']['link_width'], true);
    expect(find.textContaining('共享范围没有交集'), findsOneWidget);
    expect(find.textContaining('区段 2'), findsOneWidget);
  });
}
