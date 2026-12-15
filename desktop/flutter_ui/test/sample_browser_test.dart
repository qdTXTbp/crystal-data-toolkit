import 'dart:async';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/projects.dart';

class SampleApi extends Api {
  SampleApi() : super('http://localhost');
  final slow = Completer<Map>();
  String? exported;
  Map<String, dynamic> source(String a) => {
        'project': 'p',
        'asset': a,
        'note': 'raw',
        'more': false,
        'rows': [
          [
            1,
            ['source-$a']
          ]
        ]
      };
  Map<String, dynamic> record(String a) => {
        'id': 'r$a',
        'project': 'p',
        'asset': a,
        'operation': 'peaks',
        'created': 'today',
        'params': {
          'channel': 0,
          'provenance': {
            'version': 1,
            'inputs': [
              {'name': 'same.csv'}
            ]
          }
        },
        'data': {
          'summary': 'result-$a',
          'rows': [
            {'x': 42}
          ]
        }
      };
  @override
  Future<dynamic> getJson(String path) async {
    if (path.endsWith('projects'))
      return <String, dynamic>{
        'projects': [
          {'id': 'p', 'name': 'demo'}
        ]
      };
    if (path.contains('/result?'))
      return record(path.endsWith('a') ? 'a' : 'b');
    if (path.contains('/csv?')) {
      exported = path;
      return <String, dynamic>{'path': 'table.csv'};
    }
    return <String, dynamic>{
      'id': 'p',
      'name': 'demo',
      'assets': [
        for (final a in ['a', 'b'])
          <String, dynamic>{
            'name': 'same.csv',
            'id': a,
            'kind': 'raman',
            'sha256': a * 64,
            'metadata': {
              'conditions': {'point': a, 'run': '01'},
              'axis': 'cm⁻¹',
              'channels': ['Y']
            }
          }
      ],
      'results': [record('a'), record('b')]
    };
  }

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (body['asset'] == 'a' && !slow.isCompleted) return slow.future;
    return source(body['asset']);
  }
}

void main() {
  testWidgets(
      'late raw response cannot change active sample, version or export',
      (tester) async {
    final api = SampleApi();
    await tester.binding.setSurfaceSize(const Size(1400, 960));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    await tester.pumpWidget(
        MaterialApp(home: Scaffold(body: ProjectsDialog(api: api))));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 300));
    await tester.tap(find.text('测点 · b'));
    await tester.pump(const Duration(milliseconds: 300));
    await tester.pump(const Duration(milliseconds: 300));
    await tester.tap(find.byKey(const ValueKey('b')));
    await tester.pumpAndSettle();
    api.slow.complete(api.source('a'));
    await tester.pumpAndSettle();
    expect(find.text('source-b'), findsOneWidget);
    expect(find.text('source-a'), findsNothing);
    await tester.tap(find.byKey(const ValueKey('rb')));
    await tester.pumpAndSettle();
    expect(find.text('result-b'), findsOneWidget);
    expect(tester.widget<Text>(find.byKey(const Key('sample-context'))).data,
        contains('测点 b'));
    await tester.ensureVisible(find.text('导出结果 CSV'));
    await tester.tap(find.text('导出结果 CSV'));
    await tester.pumpAndSettle();
    expect(api.exported, endsWith('id=p&result=rb'));
  });
}
