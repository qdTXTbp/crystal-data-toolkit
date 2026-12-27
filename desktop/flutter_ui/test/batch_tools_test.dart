import 'dart:io';
import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/batch_tools.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class FolderApi extends Api {
  FolderApi() : super('http://localhost');
  final calls = <Map>[];
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> payload) async {
    expect(path, '/api/desktop/project/import');
    calls.add(payload);
    return {
      'errors': [],
      'added': [
        for (final p in payload['paths']) {'id': p}
      ]
    };
  }
}

void main() {
  test('folder selection honors extensions and ignores nested files', () async {
    final dir = await Directory('test').createTemp('selection');
    addTearDown(() => dir.delete(recursive: true));
    final child = await Directory('${dir.path}/nested').create();
    await File('${child.path}/omit.csv').create();
    await File('${dir.path}/omit.jpg').create();
    await File('${dir.path}/sample.CSV').create();
    final paths = await batchPaths(dir.path, ['.csv']);
    expect(paths.single, endsWith('sample.CSV'));
  });
  testWidgets('folder requires explicit unit confirmation and chunks imports',
      (t) async {
    final api = FolderApi();
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: BatchFolder(
                api: api,
                paths: [for (int i = 0; i < 11; i++) 's$i.csv'],
                project: 'p',
                spec: const {
                  'kind': 'raman',
                  'unit': 'counts',
                  'mapping': {
                    'x_column': 1,
                    'y_columns': [2]
                  }
                }))));
    await t.tap(find.text('导入所选文件'));
    expect(api.calls, isEmpty);
    await t.tap(find.text('确认所选文件均适用以下模板条件'));
    await t.pumpAndSettle();
    await t.tap(find.text('导入所选文件'));
    await t.pumpAndSettle();
    expect(api.calls.map((p) => p['paths'].length), [10, 1]);
    expect(api.calls.first['conditions'], {'intensity_unit': 'counts'});
    expect(find.text('核对批次文件'), findsOneWidget);
    expect(t.takeException(), isNull);
  });
  testWidgets('window is applied only after valid refresh', (t) async {
    final data = {
      'operation': 'peaks',
      'axis': 'nm',
      'rows': [
        {'文件': 'sample.csv', '状态': '完成', '半高宽': 3.5}
      ]
    };
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: BatchSummary(
                initial: data,
                read: (w) async {
                  expect(w, [10, 25]);
                  return {...data, 'window': w, 'n': 1, 'mean': 18};
                }))));
    await t.enterText(find.byType(TextField).first, '10');
    await t.tap(find.text('更新统计'));
    await t.pumpAndSettle();
    expect(find.textContaining('递增'), findsOneWidget);
    await t.enterText(find.byType(TextField).last, '25');
    await t.tap(find.text('更新统计'));
    await t.pumpAndSettle();
    expect(find.textContaining('峰位均值 18'), findsOneWidget);
    expect(
      find.byWidgetPredicate(
          (w) => w is SelectableText && w.data == '半高全宽 3.5'),
      findsOneWidget,
    );
    expect(t.takeException(), isNull);
  });
}
