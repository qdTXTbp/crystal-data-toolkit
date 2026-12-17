import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/cif_index.dart';
import 'package:crystal_ui/ui/crystal_sync.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class IndexApi extends Api {
  IndexApi() : super('http://localhost');
  int count = 0;
  Map? last;
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> payload) async {
    if (payload['action'] == 'index') {
      count++;
      return {'total': 2, 'remaining': 2 - count};
    }
    last = payload;
    return {
      'items': [
        {
          'id': 'a',
          'project': 'p',
          'sample': 'demo',
          'name': 'demo.cif',
          'formula': 'SiO',
          'origin': 'CIF',
          'group': 'P 1',
          'number': 1,
          'elements': ['Si', 'O'],
          'cell': [4, 5, 6, 90, 90, 90],
          'volume': 120.0,
          'warnings': []
        }
      ],
      'total': 1,
      'errors': [],
      'failed': 0
    };
  }
}

void main() {
  testWidgets('index iterates pending rows and sends the range', (t) async {
    final api = IndexApi();
    await t.pumpWidget(MaterialApp(home: Scaffold(body: CifIndex(api: api))));
    await t.pumpAndSettle();
    expect(api.count, 2);
    expect(find.textContaining('demo.cif'), findsOneWidget);
    await t.tap(find.textContaining('晶胞参数范围'));
    await t.pumpAndSettle();
    await t.enterText(find.byKey(const ValueKey('a-min')), '3');
    await t.scrollUntilVisible(find.text('检索'), 180,
        scrollable: find.byType(Scrollable).first);
    await t.pumpAndSettle();
    await t.ensureVisible(find.text('检索'));
    await t.pumpAndSettle();
    await t.tap(find.text('检索'));
    await t.pumpAndSettle();
    expect(api.last?['ranges']['a'], [3, null]);
    expect(t.takeException(), isNull);
  });
  testWidgets('orbit leaves the original projection unchanged', (t) async {
    final panel = {
      'atoms': [
        [1.0, 1.0, 1.0, 'Si']
      ],
      'corners': [
        for (int i = 0; i < 8; i++) [i & 1, (i >> 1) & 1, (i >> 2) & 1]
      ]
    };
    final source = panel.toString();
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: CrystalSync(data: {
      'projection': {
        'direction': '001',
        'panels': [panel, panel],
        'span': 8.0,
        'legend': {
          'Si': ['#0072B2', 'o']
        }
      },
      'rows': [
        for (int i = 0; i < 2; i++) {'样品': 's$i', '文件': 'demo.cif'}
      ]
    }))));
    await t.dragFrom(const Offset(220, 300), const Offset(50, 50));
    await t.pumpAndSettle();
    await t.tap(find.text('复位'));
    await t.pumpAndSettle();
    expect(panel.toString(), source);
    expect(t.takeException(), isNull);
  });
}
