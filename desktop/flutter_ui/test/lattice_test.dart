import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/lattice.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class LatticeApi extends Api {
  LatticeApi() : super('http://localhost');
  Map? args;
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    args = body;
    return <String, dynamic>{
      'data': {'summary': 'result', 'rows': [], 'warnings': []}
    };
  }
}

void main() {
  testWidgets('hexagonal constraints and negative Miller indices', (t) async {
    final api = LatticeApi();
    await t
        .pumpWidget(MaterialApp(home: Scaffold(body: LatticeDialog(api: api))));
    await t.tap(find.text('立方'));
    await t.pumpAndSettle();
    await t.tap(find.text('六方').last);
    await t.pumpAndSettle();
    await t.enterText(find.byType(TextFormField).first, '3.2');
    await t.enterText(find.byKey(const ValueKey('hkl')), '1 −1 0');
    await t.tap(find.text('计算'));
    await t.pumpAndSettle();
    expect(api.args?['cell'], [3.2, 3.2, 5, 90, 90, 120]);
    expect(api.args?['hkl'], [1, -1, 0]);
    expect(find.text('result'), findsOneWidget);
    await t.enterText(find.byKey(const ValueKey('uvw')), '0 0 1');
    await t.pumpAndSettle();
    expect(find.text('result'), findsNothing);
    expect(t.takeException(), isNull);
  });

  testWidgets('source is locked in archive mode', (t) async {
    final api = LatticeApi();
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: LatticeDialog(api: api, project: 'p', asset: const {
      'name': 'demo',
      'id': 'c',
      'metadata': {
        'cell': [4, 5, 6, 90, 105, 90]
      }
    }))));
    expect(t.widget<TextField>(find.byType(TextField).first).readOnly, isTrue);
    await t.tap(find.text('计算'));
    await t.pumpAndSettle();
    expect(api.args?['asset'], 'c');
    expect(api.args?['cell'], [4, 5, 6, 90, 105, 90]);
    await t.tap(find.textContaining('使用 CIF'));
    await t.pumpAndSettle();
    expect(find.text('按原晶胞计算并归档'), findsNothing);
  });
}
