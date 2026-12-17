import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/peak_library.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class _PeakApi extends Api {
  _PeakApi() : super('http://localhost');
  Map? saved, compared;
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> payload) async {
    if (path == '/api/desktop/project/analyze') {
      compared = payload;
      return <String, dynamic>{'id': 'result'};
    }
    expect(path, '/api/desktop/spectroscopy/library');
    if (payload['action'] == 'save') {
      saved = payload['entry'];
      return <String, dynamic>{};
    }
    return <String, dynamic>{
      'total': 1,
      'items': [
        {
          'id': 'ref',
          'version': 3,
          'retired': 0,
          'entry': saved ??
              {
                'title': 'sample',
                'citation': 'synthetic',
                'kind': 'raman',
                'conditions': '532 nm',
                'positions': [60, 100]
              }
        }
      ]
    };
  }
}

void main() {
  testWidgets('comparison uses a frozen library version and explicit tolerance',
      (t) async {
    final api = _PeakApi();
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: PeakLibrary(
                api: api,
                kind: 'raman',
                record: const {'id': 'peak', 'project': 'p', 'asset': 'a'}))));
    await t.pumpAndSettle();
    await t.tap(find.text('sample · v3'));
    await t.pumpAndSettle();
    await t.enterText(find.byType(TextField).last, '0');
    await t.tap(find.text('对照并归档'));
    await t.pumpAndSettle();
    expect(api.compared, isNull);
    await t.enterText(find.byType(TextField).last, '1.5');
    await t.ensureVisible(find.text('对照并归档'));
    await t.tap(find.text('对照并归档'));
    await t.pumpAndSettle();
    expect(api.compared?['parent'], 'peak');
    expect(api.compared?['options'],
        {'library_id': 'ref', 'library_version': 3, 'tolerance': 1.5});
    expect(t.takeException(), isNull);
  });
  testWidgets('editor rejects duplicate peaks and keeps the citation',
      (t) async {
    final api = _PeakApi();
    await t
        .pumpWidget(MaterialApp(home: Scaffold(body: PeakLibrary(api: api))));
    await t.pumpAndSettle();
    await t.tap(find.text('新建条目'));
    await t.pumpAndSettle();
    final fields = find.descendant(
        of: find.byType(AlertDialog).last, matching: find.byType(TextField));
    for (final e in ['new', 'cite', 'test', '55 55'].asMap().entries) {
      await t.enterText(fields.at(e.key), e.value);
    }
    await t.tap(find.text('保存条目'));
    await t.pumpAndSettle();
    expect(api.saved, isNull);
    await t.enterText(fields.last, '55，60');
    await t.tap(find.text('保存条目'));
    await t.pumpAndSettle();
    expect(api.saved?['positions'], [55, 60]);
    expect(api.saved?['citation'], 'cite');
    expect(find.text('new · v3'), findsOneWidget);
    expect(t.takeException(), isNull);
  });
}
