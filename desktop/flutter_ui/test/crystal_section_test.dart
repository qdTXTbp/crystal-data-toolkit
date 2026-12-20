import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/crystal_section.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class SectionApi extends Api {
  SectionApi() : super('http://localhost');
  Map? sent;
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (path.endsWith('/analyze')) {
      sent = body;
      return <String, dynamic>{'id': 'r'};
    }
    expect(path, '/api/desktop/crystallography/section');
    return {
      'summary': 'test',
      'atoms': [
        [1, 'Si1', 'Si', '0 0 0', '1', 0.0, 0.0, 0.0],
        [2, 'O1', 'O', '0 0 0', '1', 1.5, 0.0, 0.0]
      ]
    };
  }
}

void main() {
  test(
      'section depth, angle vertex, undo and signed torsion match the archived frame',
      () {
    final rows = [
      [1, 'O1', 'O', '', '1', 0, 0, 0],
      [2, 'Si', 'Si', '', '1', 1, 0, 0],
      [3, 'O2', 'O', '', '1', 1, 1, 0],
      [4, 'H', 'H', '', '1', 1, 1, 2]
    ];
    final line = sectionReadout(rows, [1, 2, 3, 4]);
    expect(line, contains('2.000 Å'));
    expect(line, contains('顶点 B） 90.00°'));
    expect(line, contains('ABCD 90.00°'));
    expect(sectionReadout(rows, [1, 2]), 'A–B 1.000 Å');
  });
  testWidgets(
      'changing the slice clears selection and a new pick preserves image order',
      (t) async {
    final api = SectionApi();
    await t.binding.setSurfaceSize(const Size(1150, 940));
    addTearDown(() => t.binding.setSurfaceSize(null));
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: SectionDialog(
                api: api, project: 'p', asset: const {'id': 'c'}))));
    await t.pumpAndSettle();
    Future<void> pick(String text) async {
      final f = find.textContaining(text);
      await t.ensureVisible(f);
      await t.tap(f);
      await t.pumpAndSettle();
    }

    await pick('Si1');
    expect(find.text('A · #1'), findsOneWidget);
    await t.enterText(find.byKey(const ValueKey('hkl')), '1 0 0');
    await t.pumpAndSettle();
    expect(find.text('A · #1'), findsNothing);
    await pick('更新切片');
    await pick('O1');
    await pick('Si1');
    expect(find.text('A–B 1.500 Å'), findsOneWidget);
    await t.tap(find.byTooltip('撤回最后一点'));
    await t.pumpAndSettle();
    expect(find.text('A · #2'), findsOneWidget);
    await pick('Si1');
    await t.enterText(find.byKey(const ValueKey('radius')), '3');
    await t.tap(find.text('测量并归档'));
    await t.pumpAndSettle();
    expect(api.sent?['operation'], 'section');
    expect(api.sent?['options']['selected'], [2, 1]);
    expect(api.sent?['options']['radius'], 3);
    expect(t.takeException(), isNull);
  });
}
