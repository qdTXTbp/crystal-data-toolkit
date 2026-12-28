import 'package:crystal_ui/ui/curve_import.dart';
import 'package:crystal_ui/ui/projects.dart';
import 'package:crystal_ui/ui/studio_sources.dart' show sourceIcon;
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'workflow_import_test.dart' show ImportApi, tap;

class _PowderApi extends ImportApi {
  _PowderApi(this.paths);
  final List<String> paths;
  final checks = <String>[];

  @override
  Future<dynamic> getJson(String path) async {
    if (path.startsWith('/api/pick')) {
      pickers.add(path);
      return <String, dynamic>{'paths': paths};
    }
    return super.getJson(path);
  }

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (path.endsWith('/project/check')) {
      checks.add(body['path']);
      return <String, dynamic>{
        'mapping': {
          'header': ['2theta', 'counts'],
          'x_column': 1,
          'y_columns': [2]
        },
        'name': body['path'],
        'sha256': 'text-checksum',
        'axis': '2θ (°)',
        'rows': [
          [
            1,
            ['5.0', '1']
          ],
          [
            2,
            ['5.1', '20']
          ],
          [
            3,
            ['5.2', '2']
          ]
        ],
        'quality': {'points': 3, 'direction': 'ascending'}
      };
    }
    if (path.endsWith('/project/import')) {
      requests.add(body);
      for (final String file in body['paths']) {
        files.add({
          'id': 'data-${files.length}',
          'name': file,
          'kind': body['kind'],
          'sha256': 'a' * 64,
          'metadata': <String, dynamic>{
            'axis': '2θ (°)',
            'source_axis': '2θ (°)',
            'channels': ['counts']
          },
        });
      }
      return <String, dynamic>{'added': List.of(files), 'errors': []};
    }
    return super.postJson(path, body);
  }
}

Future<_PowderApi> openImport(WidgetTester t, List<String> paths,
    {bool workflow = false}) async {
  await t.binding.setSurfaceSize(const Size(1480, 1100));
  addTearDown(() => t.binding.setSurfaceSize(null));
  final api = _PowderApi(paths);
  addTearDown(api.close);
  final home = GlobalKey<ProjectsState>();
  await t.pumpWidget(
      MaterialApp(home: Scaffold(body: ProjectsDialog(key: home, api: api))));
  await t.pumpAndSettle();
  if (workflow) {
    await tap(t, '科研工作流');
    await tap(t, '导入原件');
  } else {
    home.currentState!.importToSample();
    await t.pump();
    await t.pump(const Duration(milliseconds: 400));
  }
  final xrd = find.byKey(const Key('import-kind-xrd'));
  expect(find.descendant(of: xrd, matching: find.byIcon(sourceIcon('xrd'))),
      findsOneWidget);
  expect(find.textContaining('单 BANK'), findsOneWidget);
  expect(find.descendant(of: xrd, matching: find.textContaining('单 BANK')),
      findsOneWidget);
  for (final kind in ['table', 'gsas_cif']) {
    expect(find.byKey(ValueKey('import-kind-$kind')),
        workflow && kind == 'gsas_cif' ? findsNothing : findsOneWidget);
  }
  final formats = find.byKey(const Key('import-format-limits'));
  expect(
      find.descendant(of: formats, matching: find.textContaining('每批最多 32 条')),
      findsOneWidget);
  expect(find.textContaining('CONST STD 定宽整数计数'), findsNothing);
  await tap(t, '格式与限制');
  expect(find.textContaining('CONST STD 定宽整数计数'), findsOneWidget);
  expect(find.textContaining('不支持厂商二进制 RAW'), findsOneWidget);
  expect(
      find.descendant(
          of: formats,
          matching: find.textContaining(workflow ? '科研分析可使用原表' : 'XLSX')),
      findsOneWidget);
  expect(api.pickers, isEmpty);
  await tap(t, '粉末 XRD · 2θ (°)');
  expect(api.pickers, ['/api/pick?kind=xrd']);
  return api;
}

void main() {
  testWidgets('项目归档三种 GSAS 扩展名不走分隔文本预检和映射', (t) async {
    final api = await openImport(t, ['A.RAW', 'B.gsa', 'C.GsAs']);
    await t.pumpAndSettle();
    expect(api.checks, isEmpty);
    expect(find.byType(CurveImportDialog), findsNothing);
    final request = api.requests.single;
    expect(request['kind'], 'xrd');
    expect(request['paths'], api.paths);
    for (final key in ['mapping', 'checked_path', 'sha256']) {
      expect(request, isNot(contains(key)));
    }
    expect(find.text('source-data-0'), findsOneWidget);
    expect(t.takeException(), isNull);
  });

  testWidgets('普通 XRD 仍使用分隔文本预检与列映射', (t) async {
    final api = await openImport(t, ['standard.TXT']);
    expect(api.checks, ['standard.TXT']);
    expect(find.textContaining('按 CONST STD 独立读取'), findsNothing);
    await tap(t, '确认单位并导入');
    await t.pumpAndSettle();
    final request = api.requests.single;
    expect(request['checked_path'], 'standard.TXT');
    expect(request['mapping']['x_column'], 1);
    expect(request['kind'], 'xrd');
    expect(t.takeException(), isNull);
  });

  testWidgets('混选时只核对第一个分隔文本并保留原选择顺序', (t) async {
    final api = await openImport(t, ['A.RAW', 'B.XY', 'C.GsAs', 'D.csv']);
    expect(api.checks, ['B.XY']);
    expect(find.textContaining('2 个 GSAS 文件按 CONST STD 独立读取'), findsOneWidget);
    expect(api.requests, isEmpty);
    await tap(t, '确认单位并导入');
    await t.pumpAndSettle();
    final request = api.requests.single;
    expect(request['paths'], api.paths);
    expect(request['checked_path'], 'B.XY');
    expect(request['sha256'], 'text-checksum');
    expect(request['mapping']['y_columns'], [2]);
    expect(find.text('source-data-0'), findsOneWidget);
    expect(t.takeException(), isNull);
  });

  testWidgets('工作流导入 XRD 也使用专用选择器，取消列复核不导入同批 GSAS 文件', (t) async {
    final api = await openImport(t, ['A.dat', 'B.gsa'], workflow: true);
    expect(api.checks, ['A.dat']);
    await tap(t, '取消');
    expect(api.requests, isEmpty);
    expect(api.work.calls, isEmpty);
    expect(t.takeException(), isNull);
  });
}
