import 'package:crystal_ui/ui/jcamp_import.dart';
import 'package:crystal_ui/ui/projects.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'workflow_import_test.dart' show ImportApi, tap;

class _LinkApi extends ImportApi {
  final previewCalls = <Map>[];
  final exportCalls = <Map>[];
  static const path = 'synthetic-LINK.DX';
  final digest = 'a' * 64;
  final block = <String, dynamic>{
    'id': 'b2', 'title': 'Pattern', 'data_type': 'XRD',
    'axis': '2THETA', 'signal': 'COUNTS', 'format': 'XYDATA',
    'encoding': 'AFFN', 'points': 13, 'first': 20, 'last': 26,
    'available': true, 'reason': '', 'warnings': <String>[],
  };

  @override
  Future<dynamic> getJson(String route) async {
    if (route == '/api/pick?kind=xrd') return {'paths': [path]};
    return super.getJson(route);
  }

  @override
  Future<dynamic> postJson(String route, Map<String, dynamic> body) async {
    if (route == '/api/desktop/project/jcamp') {
      previewCalls.add(body);
      return {
        'name': path, 'sha256': digest, 'warnings': ['LINK'],
        'blocks': [
          {...block, 'id': 'b1', 'title': 'IR', 'data_type': 'INFRARED SPECTRUM',
            'available': false, 'axis': '1/CM', 'reason': 'Wrong axis',
            'points': 0, 'first': null, 'last': null},
          block,
        ],
      };
    }
    if (route == '/api/desktop/project/jcamp/export') {
      exportCalls.add(body);
      return {'path': 'b2.zip', 'output': 'zip-1', 'block': 'b2', 'points': 13, 'warnings': <String>[]};
    }
    final reply = await super.postJson(route, body);
    if (route == '/api/desktop/project/import') {
      files.last['metadata'] = {
        'channels': ['JCAMP-DX'], 'axis': '2θ (°)',
        'jcamp': {...block, 'original_name': path, 'sha256': digest, 'count': 2},
      };
    }
    return reply;
  }
}

void main() {
  testWidgets('LINK requires an explicit compatible block and exports only that XRD block', (t) async {
    await t.binding.setSurfaceSize(const Size(1600, 1200));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = _LinkApi();
    addTearDown(api.close);
    final home = GlobalKey<ProjectsState>();
    await t.pumpWidget(MaterialApp(
        home: Scaffold(body: ProjectsDialog(key: home, api: api))));
    await t.pumpAndSettle();
    home.currentState!.importToSample();
    await t.pump();
    await t.pump(const Duration(milliseconds: 400));
    await tap(t, '粉末 XRD · 2θ (°)');
    expect(api.previewCalls.single, {'path': _LinkApi.path, 'kind': 'xrd'});
    expect(find.byType(JcampImportDialog), findsOneWidget);
    expect(find.text('Wrong axis'), findsOneWidget);
    expect(t.widget<ListTile>(find.byKey(const ValueKey('jcamp-block-b1'))).enabled, isFalse);
    expect(t.widget<FilledButton>(find.widgetWithText(FilledButton, '使用此数据块')).onPressed, isNull);
    await tap(t, 'b2 · Pattern');
    expect(api.requests, isEmpty);
    await tap(t, '使用数据块 b2');
    await t.pumpAndSettle();
    expect(api.requests.single['jcamp_selections'], {
      _LinkApi.path: {'block': 'b2', 'sha256': api.digest}
    });
    await tap(t, '导出当前 JCAMP-DX 谱块（ZIP）');
    expect(api.exportCalls.single, {'project': 'p', 'asset': 'data-0'});
    expect(find.textContaining('b2.zip'), findsOneWidget);
    expect(t.takeException(), isNull);
  });
}
