import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:crystal_ui/main.dart' show HomePage;
import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/api_payloads.dart';
import 'package:crystal_ui/ui/workbench.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'research_home_test.dart' show BootApi;

const _png =
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==';
const _a = r'C:\synthetic\A 450.csv';
const _b = r'C:\synthetic\B 720.csv';
const _c = r'C:\synthetic\C 800.csv';

class _AnalysisApi extends BootApi {
  _AnalysisApi(super.directory);

  final sent = <Uri>[];
  final tables = <Completer<Map<String, dynamic>>>[];
  final batches = <Map<String, dynamic>>[];
  Map<String, dynamic>? batchReply;
  int batchStops = 0;
  final searches = <Completer<Map<String, dynamic>>>[];

  @override
  Future<dynamic> getJson(String url) async {
    final uri = Uri.parse(url);
    sent.add(uri);
    switch (uri.path) {
      case '/api/batch/status':
        return batchReply!;
      case '/api/table':
        final slot = Completer<Map<String, dynamic>>();
        tables.add(slot);
        return slot.future;
      case '/api/peaks':
        return <String, dynamic>{
          'x_unit': 'nm',
          'xlabel': '波长 (nm)',
          'peaks': [
            <String, dynamic>{'x': 450.0, 'rel': 100.0}
          ],
        };
      case '/api/preview':
        return <String, dynamic>{
          'png': _png,
          'geom': <String, dynamic>{
            'xmin': 200.0,
            'xmax': 800.0,
            'width': 800,
            'height': 500,
            'ml': 50,
            'mt': 10,
            'pw': 700,
            'ph': 450,
          },
        };
      case '/api/fit':
        return <String, dynamic>{
          'png': _png,
          'r2': .999,
          'dof': 10,
          'background': <String, dynamic>{'c0': 1.0},
          'range': [420.0, 490.0],
          'peaks': [
            <String, dynamic>{'center': 450.0, 'height': 12.0, 'fwhm': 20.0}
          ],
        };
      case '/api/tool':
        return <String, dynamic>{
          'png_b64': _png,
          'rows': 1,
          'cols': 2,
          'count': 2,
          'missing': 0
        };
      case '/api/curve/summary':
        return {
          'window': [400.0, 600.0],
          'x_unit': 'nm',
          'counts': [101],
          'sources': [
            {'name': leafName(_a), 'sha256': 'a' * 64},
          ],
          'confirmation': 'f' * 64,
        };
      case '/api/export':
      case '/api/report':
        return <String, dynamic>{'path': 'synthetic-output', 'peaks': 1};
      case '/api/mineral':
        final response = Completer<Map<String, dynamic>>();
        searches.add(response);
        return response.future;
      case '/api/rruff/packs':
        return <String, dynamic>{
          'op': 'delete',
          'removed': ['example.zip']
        };
    }
    return super.getJson(url);
  }

  @override
  Future<dynamic> postJson(String url, Map<String, dynamic> body) async {
    if (url == '/api/active') return {'active': body['path']};
    if (url.endsWith('/identity')) return {'links': []};
    if (url == '/api/batch/cancel') {
      batchStops++;
      return batchReply = {...batchReply!, 'cancel': true};
    }
    if (url == '/api/batch/start') {
      batches.add(body);
      if (batchReply != null) return batchReply;
      return <String, dynamic>{
        'running': false,
        'total': 2,
        'done': 2,
        'failed': 0
      };
    }
    return super.postJson(url, body);
  }
}

Future<(_AnalysisApi, dynamic)> _open(WidgetTester t) async {
  await t.binding.setSurfaceSize(const Size(1500, 960));
  addTearDown(() => t.binding.setSurfaceSize(null));
  final dir = Directory.systemTemp.createTempSync('analysis-context-');
  addTearDown(() => dir.deleteSync(recursive: true));
  final api = _AnalysisApi(dir.path);
  addTearDown(api.close);
  await t.pumpWidget(MaterialApp(
    theme: buildTheme(Tok.light, Brightness.light),
    home: HomePage(tok: Tok.light, onSetTheme: (_) {}, service: api),
  ));
  await t.pumpAndSettle();
  final dynamic home = t.state(find.byType(HomePage));
  await home.loadState(snapshot: <String, dynamic>{
    'active': _a,
    'files': [
      for (final path in [_a, _b, _c])
        <String, dynamic>{'path': path, 'name': leafName(path), 'kind': 'CSV'}
    ],
  });
  await t.pumpAndSettle();
  return (api, home);
}

void main() {
  test('用户输入范围严格校验，角度和未知值不伪造为拉曼单位或零值', () {
    for (final pair in [
      ['', '400'],
      ['490', '420'],
      ['1', '1'],
      ['1', 'NaN'],
      ['-Infinity', '1']
    ]) {
      expect(() => manualWindow(pair[0], pair[1]), throwsFormatException);
    }
    expect(manualWindow('', ''), isNull);
    for (final unit in ['nm', 'cm⁻¹', '°']) {
      expect(axisUnit({'x_unit': unit}), unit);
    }
    expect(axisUnit({}), '单位未标明');
    expect(measurementText(null, suffix: '°'), '—');
    expect(measurementText(double.nan), '—');
    expect(measurementText(0, suffix: '°'), '0.000°');
    expect(() => PeakSettings.read('101', '.02'), throwsFormatException);
    expect(() => PeakSettings.read('7', '0'), throwsFormatException);
    expect(PeakSettings.read('7', '.02').query['pdist'], '0.02');
  });

  test('选区拟合和多谱参数保留用户顺序、精度和当前源', () {
    final q = fitRequest(
        source: _a,
        lower: '420',
        upper: '490',
        count: 3,
        shared: true,
        band: true);
    expect(q.query, containsPair('expected', _a));
    expect(q.query, containsPair('share', '1'));
    expect(q.query, containsPair('lo', '420.0'));
    expect(q.query, containsPair('hi', '490.0'));
    expect(
        () => fitRequest(
            source: _a,
            lower: '',
            upper: '',
            count: 3,
            shared: true,
            band: true,
            requireRange: true),
        throwsFormatException);
    expect(() => selectedCurves([]), throwsFormatException);
    expect(() => selectedCurves([_a, _a]), throwsFormatException);
    expect(() => selectedCurves([_a, 'B.cif']), throwsFormatException);
    expect(selectedCurves(['A.OPUS', 'B.002']), 'A.OPUS|B.002');
    expect(() => selectedCurves(['A.1234567', 'B.1']), throwsFormatException);
    expect(() => chartParameters(type: 'mirror', source: _a),
        throwsFormatException);
    final channels =
        chartParameters(type: 'mirror', source: _a, currentChannels: true);
    expect(channels['expected'], _a);
    expect(channels.containsKey('paths'), isFalse);
    expect(
        () =>
            chartParameters(type: 'mirror', source: _a, selected: [_a, _b, _c]),
        throwsFormatException);
    expect(
        chartParameters(
            type: 'waterfall', source: _a, selected: [_c, _b])['paths'],
        '$_c|$_b');
  });

  testWidgets('A→B→A 旧请求最后返回也不能盖掉新表', (t) async {
    final (api, home) = await _open(t);
    home.bottomTab = '数据表';
    final old = home.loadTable();
    await home.selectFile(home.files[1]);
    await home.selectFile(home.files[0]);
    expect(
        api.sent
            .where((u) => u.path == '/api/table')
            .map((u) => u.queryParameters['expected']),
        [_a, _b, _a]);
    void finish(int i, String text) => api.tables[i].complete({
          'header': ['sample'],
          'rows': [
            [text]
          ],
        });
    finish(2, 'A-current');
    await t.pump();
    finish(1, 'B-stale');
    finish(0, 'A-stale');
    await old;
    await t.pumpAndSettle();
    expect(home.tableRows, [
      ['A-current']
    ]);
    expect(t.takeException(), isNull);
  });

  testWidgets('批量导出明确新建目录，停止时区分剩余任务和最后一份', (t) async {
    final (api, home) = await _open(t);
    home.pickedPaths = <String>{_a, _b};
    final dismiss = home.startBatch();
    await t.pumpAndSettle();
    expect(find.textContaining('新建批次文件夹，不覆盖已有文件'), findsOneWidget);
    expect(find.textContaining('跳过已有文件'), findsNothing);
    expect(find.textContaining('允许覆盖同名文件'), findsNothing);
    await t.tap(find.descendant(of: find.byType(AlertDialog), matching: find.text('取消')));
    await t.pumpAndSettle();
    await dismiss;
    expect(api.batches, isEmpty);
    for (final last in [false, true]) {
      api.batchReply = {
        'running': true, 'total': 2, 'done': last ? 1 : 0, 'failed': 0,
        'current': last ? 'B 720.csv' : 'A 450.csv',
      };
      final begin = home.startBatch();
      await t.pumpAndSettle();
      await t.tap(find.text('选择保存目录'));
      await t.pumpAndSettle();
      await begin;
      expect(api.batches.last.containsKey('skip_existing'), isFalse);
      final requests = api.batchStops;
      await home.cancelBatch();
      await home.cancelBatch();
      expect(api.batchStops, requests + 1);
      expect(home.status, contains(last ? '正在处理最后一份' : '当前文件完成后停止'));
      api.batchReply = {
        'running': false, 'cancel': !last, 'total': 2, 'done': last ? 2 : 1, 'failed': 0,
      };
      await t.pump(const Duration(milliseconds: 850));
      await t.pumpAndSettle();
      expect(home.batching, isFalse);
      expect(home.status, contains(last ? '批处理完成' : '批处理已停止 · 未处理 1 份'));
    }
    expect(t.takeException(), isNull);
  });

  testWidgets('三条光谱中仅勾选两条，热图可见，批次和报告不扩大范围', (t) async {
    final (api, home) = await _open(t);
    await home.runTool('map');
    expect(api.sent.where((u) => u.path == '/api/tool'), isEmpty);
    home.pickedPaths = <String>{_c, _b};
    await home.runTool('map');
    await t.pumpAndSettle();
    expect(
        api.sent
            .lastWhere((u) => u.path == '/api/tool')
            .queryParameters['paths'],
        '$_c|$_b');
    expect(find.textContaining('2 个点位'), findsWidgets);
    expect(find.byType(InteractiveViewer), findsWidgets);
    expect(find.textContaining('iVBORw0K'), findsNothing);
    final run = home.startBatch();
    await t.pumpAndSettle();
    await t.tap(find.text('选择保存目录'));
    await t.pumpAndSettle();
    await run;
    expect(api.batches.single['paths'], [_c, _b]);
    home.sel = <double>[400, 600];
    final exporting = home.doExport('peaks');
    await t.pumpAndSettle();
    expect(find.text('范围 · 选区优先 · 400.0 – 600.0 nm'), findsOneWidget);
    expect(api.sent.where((u) => u.path == '/api/export'), isEmpty);
    await t.tap(find.text('选择保存位置'));
    await t.pumpAndSettle();
    await exporting;
    final exported = api.sent.singleWhere((u) => u.path == '/api/export');
    expect(exported.queryParameters['confirmation'], 'f' * 64);
    await home.makeReport();
    for (final uri in api.sent
        .where((u) => {'/api/report', '/api/export'}.contains(u.path))) {
      final q = uri.queryParameters;
      expect(q['expected'], _a);
      expect(q['lo'], '400.0');
      expect(q['hi'], '600.0');
      expect(q['pthr'], '7.0');
      expect(q['pdist'], '12.0');
    }
    expect(t.takeException(), isNull);
  });

  testWidgets('绘图工作台预览与 PDF 导出共享图型、范围和标题，未应用时不可导出', (t) async {
    final previews = <Uri>[], exports = <Uri>[];
    await t.pumpWidget(MaterialApp(
        home: WorkbenchDialog(
      source: _a,
      selected: const [_b, _c],
      initialType: 'mirror',
      axisUnit: 'nm',
      loader: (url) async {
        previews.add(Uri.parse(url));
        return base64Decode(_png);
      },
      onExportUrl: (url) async {
        exports.add(Uri.parse(url));
      },
    )));
    await t.pumpAndSettle();
    await t.enterText(find.byType(TextField).at(0), '样品 + 对比');
    await t.enterText(find.byType(TextField).at(1), '400');
    await t.enterText(find.byType(TextField).at(2), '600');
    await t.pumpAndSettle();
    await t.tap(find.text('导出 PNG'));
    expect(exports, isEmpty);
    await t.tap(find.text('应用'));
    await t.pumpAndSettle();
    await t.ensureVisible(find.text('导出 PDF'));
    await t.tap(find.text('导出 PDF'));
    await t.pumpAndSettle();
    final preview = previews.last.queryParameters;
    expect(preview['xmin'], '400.0');
    expect(preview['xmax'], '600.0');
    expect(preview['title'], '样品 + 对比');
    expect(preview['paths'], '$_b|$_c');
    expect(exports.single.queryParameters, {...preview, 'fmt': 'pdf'});
    expect(t.takeException(), isNull);
  });
}
