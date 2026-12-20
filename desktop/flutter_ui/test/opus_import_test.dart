import 'package:crystal_ui/ui/opus_import.dart';
import 'package:crystal_ui/ui/projects.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'workflow_import_test.dart' show ImportApi, tap;

class _Api extends ImportApi {
  _Api(this.paths);
  final List<String> paths;
  final inspections = <Map>[];
  bool duplicate = false;

  @override
  Future<dynamic> getJson(String path) async {
    if (path == '/api/pick?kind=spectroscopy') {
      pickers.add(path);
      return <String, dynamic>{'paths': paths};
    }
    return super.getJson(path);
  }

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (path != opusPath) return super.postJson(path, body);
    inspections.add(body);
    return {
      'name': body['path'],
      'sha256': (body['path'] == paths.first ? 'a' : 'b') * 64,
      'warnings': ['Inspect axes'],
      'blocks': [
        for (final id in ['AB', 'TR', 'REF'])
          {
            'id': duplicate ? 'AB' : id,
            'label': 'Block $id',
            'points': 100,
            'start': 4000.0,
            'end': 400.0,
            'axis': 'cm⁻¹',
            'unit': id == 'TR' ? '%T' : 'AU',
            'available': id != 'REF',
            'reason': id == 'REF' ? 'Reference only' : '',
          }
      ]
    };
  }
}

Future<_Api> _start(WidgetTester t, List<String> files,
    {bool workflow = false}) async {
  await t.binding.setSurfaceSize(const Size(1600, 1200));
  addTearDown(() => t.binding.setSurfaceSize(null));
  final api = _Api(files);
  addTearDown(api.close);
  final home = GlobalKey<ProjectsState>();
  await t.pumpWidget(
      MaterialApp(home: Scaffold(body: ProjectsDialog(key: home, api: api))));
  await t.pumpAndSettle();
  if (workflow) {
    await tap(t, '科研工作流');
    await tap(t, '导入原件');
    await tap(t, '红外 · cm⁻¹');
  } else {
    home.currentState!.importToSample();
    await t.pump();
    await t.pump(const Duration(milliseconds: 400));
    await tap(t, '拉曼 · cm⁻¹');
  }
  expect(api.pickers, ['/api/pick?kind=spectroscopy']);
  return api;
}

void main() {
  test('OPUS detects only final numeric or opus suffix', () {
    for (final path in ['a.0', 'a.123456', 'a.000010', 'A.oPuS']) {
      expect(isOpusPath(path), isTrue);
    }
    for (final path in [
      'a.1234567',
      'a.0.csv',
      'a.opus.bak',
      'a.raw',
      'a.',
      'a1'
    ]) {
      expect(isOpusPath(path), isFalse);
    }
  });
  testWidgets('混选保留文本预检，并按文件绑定用户选择的数据块', (t) async {
    final api = await _start(t, ['a.0', '拉曼.csv', 'b.OPUS']);
    expect(find.text('Inspect axes'), findsOneWidget);
    expect(find.text('Reference only'), findsOneWidget);
    expect(find.textContaining('4000.0 → 400.0 · 100 点 · %T'), findsOneWidget);
    final submit = find.widgetWithText(FilledButton, '使用此数据块');
    expect(t.widget<FilledButton>(submit).onPressed, isNull);
    expect(
        t
            .widget<ListTile>(find.byKey(const ValueKey('opus-block-REF')))
            .enabled,
        isFalse);
    await tap(t, 'Block TR');
    await tap(t, '使用此数据块');
    expect(t.widget<FilledButton>(submit).onPressed, isNull);
    await tap(t, 'Block AB');
    await tap(t, '使用此数据块');
    expect(api.inspections, [
      {'path': 'a.0', 'kind': 'raman'},
      {'path': 'b.OPUS', 'kind': 'raman'}
    ]);
    expect(api.requests, isEmpty);
    await tap(t, '确认单位并导入');
    final request = api.requests.single;
    expect(request['paths'], api.paths);
    expect(request['checked_path'], '拉曼.csv');
    expect(request['opus_selections'], {
      'a.0': {'sha256': 'a' * 64, 'block': 'TR'},
      'b.OPUS': {'sha256': 'b' * 64, 'block': 'AB'},
    });
    expect(t.takeException(), isNull);
  });
  testWidgets('工作流取消第二个数据块时不提交第一个文件', (t) async {
    final api = await _start(t, ['a.0', 'b.001'], workflow: true);
    await tap(t, 'Block AB');
    await tap(t, '使用此数据块');
    await tap(t, '取消');
    expect(api.inspections.last, {'kind': 'ir', 'path': 'b.001'});
    expect(api.requests, isEmpty);
    expect(find.byType(OpusImportDialog), findsNothing);
    expect(t.takeException(), isNull);
  });
  testWidgets('English dialog blocks ambiguous IDs', (t) async {
    final api = _Api(['A.opus'])..duplicate = true;
    addTearDown(api.close);
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: OpusImportDialog(
                api: api,
                path: 'A.opus',
                kind: 'uvvis',
                english: true,
                index: 1,
                count: 1))));
    await t.pumpAndSettle();
    expect(find.text('Incomplete block list or file digest.'), findsOneWidget);
    expect(
        t
            .widget<FilledButton>(
                find.widgetWithText(FilledButton, 'Use this block'))
            .onPressed,
        isNull);
    expect(api.requests, isEmpty);
  });
}
