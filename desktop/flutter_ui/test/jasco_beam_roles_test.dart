import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/beam_correction.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

Map file(String id, int code, {String model = 'V-730', String container = 'SPECMAN'}) => {
  'id': id,
  'kind': 'uvvis',
  'name': '$id.jws',
  'sha256': 'hash-$id',
  'metadata': {
    'channels': ['INTENSITY'],
    'jws': {
      'instrument': model,
      'version': 'R2.0.0',
      'container': container,
      'signals': [{'code': code}],
    },
  },
};

void main() {
  final sample = file('s', 10);
  final reference = file('r', 9, container: 'SPECIRM');
  final other = file('other', 9, model: 'V-999');

  Future<void> open(WidgetTester tester, Map anchor, {Map? previous}) async {
    final api = Api('http://localhost');
    addTearDown(api.close);
    await tester.pumpWidget(MaterialApp(home: Scaffold(body: BeamCorrectionDialog(
      api: api, project: 'project', asset: anchor, assets: [sample, reference, other],
      english: false, parent: previous,
    ))));
  }

  testWidgets('A reference anchor points the user to a sample instead of allowing inversion', (tester) async {
    await open(tester, reference);
    expect(find.textContaining('当前 V-730 原件是参考光束'), findsOneWidget);
    expect(find.byType(CheckboxListTile), findsNothing);
    expect(find.byType(DropdownButton<String>), findsNothing);
  });

  testWidgets('Reference and dark selectors filter V-730 only, including restored choices', (tester) async {
    await open(tester, sample, previous: {
      'params': {'dark': {'asset': 'r', 'channel': 0}},
    });
    final choices = tester.widgetList<DropdownButton<String>>(find.byType(DropdownButton<String>)).toList();
    expect(choices[0].items!.map((item) => item.value), ['r', 'other']);
    expect(choices[1].items!.map((item) => item.value), ['', 'other']);
    expect(choices[1].value, '');
    expect(find.textContaining('旧来源缺失或与光束角色不符'), findsOneWidget);
  });
}
