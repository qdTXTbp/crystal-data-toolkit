import 'dart:async';
import 'dart:io';

import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/main.dart' show HomePage;
import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/api_payloads.dart';
import 'package:crystal_ui/ui/projects.dart';
import 'package:crystal_ui/ui/periodic_table.dart';
import 'package:crystal_ui/ui/quick_curve_export.dart';
import 'package:crystal_ui/ui/studio_hub.dart';
import 'package:crystal_ui/ui/workbench.dart';
import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

import 'research_home_test.dart' show BootApi;

const _a = r'C:\synthetic\A 石英.csv';
const _b = r'C:\synthetic\B 青金石.csv';
const _selected = [407.84267241379314, 490.4633620689655];
const _view = [200.0, 920.0];
const _png =
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==';

class _CurveApi extends BootApi {
  _CurveApi(super.directory);

  final sent = <Uri>[];
  bool cancelPicker = false, mismatch = false;
  Completer<void>? delayed;
  Iterable<Uri> get exports =>
      sent.where((r) => {'/api/chart/export', '/api/export'}.contains(r.path));
  Map<String, String> last(String path) =>
      sent.lastWhere((r) => r.path == path).queryParameters;

  @override
  Future<dynamic> getJson(String url) async {
    final request = Uri.parse(url);
    sent.add(request);
    final q = request.queryParameters;
    final interval =
        manualWindow(q['xmin'] ?? q['lo'] ?? '', q['xmax'] ?? q['hi'] ?? '');
    final digest = (q['expected'] == _b ? 'b' : 'a') * 64;
    final base = <String, dynamic>{
      'window': interval,
      'x_unit': 'cm⁻¹',
      'source_sha256': digest,
    };
    switch (request.path) {
      case '/api/peaks':
        return {
          ...base,
          'peaks': [
            <String, dynamic>{'x': 449.5, 'rel': 1.0}
          ]
        };
      case '/api/fit':
        return {...base, 'r2': .999, 'peaks': <Map<String, dynamic>>[]};
      case '/api/preview':
        return {
          ...base,
          'png': _png,
          'geom': <String, dynamic>{
            'xmin': interval?.first ?? 100.0,
            'xmax': interval?.last ?? 998.5,
            'width': 800,
            'height': 500,
            'ml': 50,
            'mt': 10,
            'pw': 700,
            'ph': 450,
          }
        };
      case '/api/chart':
        return {...base, 'png': _png, 'chart_preview': 'c' * 64};
      case '/api/curve/summary':
        if (delayed != null) await delayed!.future;
        return {
          ...base,
          'window': mismatch ? null : interval,
          'chart_preview': 'c' * 64,
          'sources': [
            {'name': leafName(q['expected']!), 'sha256': digest},
          ],
          'counts': [interval == null ? 600 : 55],
          'confirmation': 'f' * 64,
        };
      case '/api/export':
      case '/api/chart/export':
        if (cancelPicker) throw const ExportCancelled();
        return {...base, 'path': 'synthetic.${q['fmt']}'};
    }
    return super.getJson(url);
  }

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (path == '/api/active') return {'active': body['path']};
    if (path.endsWith('/identity'))
      return {
        'links': [
          {'id': 'q', 'sample': '石英教学样品'}
        ],
        'origin': 'q',
      };
    return super.postJson(path, body);
  }
}

Future<(_CurveApi, dynamic, StudioHub)> _open(WidgetTester t) async {
  await t.binding.setSurfaceSize(const Size(1500, 960));
  addTearDown(() => t.binding.setSurfaceSize(null));
  final root = Directory.systemTemp.createTempSync('quick-curve-');
  addTearDown(() => root.deleteSync(recursive: true));
  final api = _CurveApi(root.path);
  addTearDown(api.close);
  await t.pumpWidget(MaterialApp(
    theme: buildTheme(Tok.light, Brightness.light),
    home: HomePage(tok: Tok.light, onSetTheme: (_) {}, service: api),
  ));
  await t.pumpAndSettle();
  final hub = t.widget<ProjectsDialog>(find.byType(ProjectsDialog)).studio!;
  final dynamic home = t.state(find.byType(HomePage));
  await home.loadState(snapshot: <String, dynamic>{
    'active': _a,
    'files': [
      for (final path in [_a, _b])
        <String, dynamic>{'path': path, 'name': leafName(path), 'kind': 'CSV'}
    ],
  });
  await hub.execute('files');
  await hub.execute('plot');
  await t.pumpAndSettle();
  return (api, home, hub);
}

void _same(Map<String, String> q, List<double> window, {bool axis = true}) {
  expect(q['expected'], _a);
  expect(q[axis ? 'xmin' : 'lo'], '${window.first}');
  expect(q[axis ? 'xmax' : 'hi'], '${window.last}');
  expect(q['pthr'], '7.0');
  expect(q['pdist'], '12.0');
}

Future<void> _accept(WidgetTester t) async {
  await t.tap(find.text('选择保存位置'));
  await t.pumpAndSettle();
}

void main() {
  test('读回范围缺失或不一致时拒绝把选区当全谱', () {
    for (final bad in [
      <String, dynamic>{},
      {'window': null},
      {
        'window': [407.842672, 490.463362]
      },
      {'window': _view}
    ]) {
      expect(() => checkCurveWindow(bad, _selected), throwsFormatException);
    }
    checkCurveWindow({'window': _selected}, _selected);
    checkCurveWindow({'window': null}, null);
  });

  testWidgets('绘图页选区覆盖视野，预览、找峰、拟合和六个导出共用未舍入范围', (t) async {
    final (api, home, hub) = await _open(t);
    home.view = _view;
    t.widget<TextField>(find.byKey(const ValueKey('拟合下限'))).controller!.text =
        '${_selected.first}';
    t.widget<TextField>(find.byKey(const ValueKey('拟合上限'))).controller!.text =
        '${_selected.last}';
    await home.runFit(requireRange: true);
    await t.pumpAndSettle();
    _same(api.last('/api/fit'), _selected, axis: false);
    _same(api.last('/api/peaks'), _selected, axis: false);
    _same(api.last('/api/preview'), _selected);
    expect(api.last('/api/preview')['mode'], 'figure');
    for (final fmt in ['csv', 'svg', 'pdf', 'png', 'xlsx', 'peaks']) {
      final before = api.exports.length;
      final pending = hub.execute('quick.export.$fmt');
      await t.pumpAndSettle();
      expect(api.exports, hasLength(before));
      final preflight = api.last('/api/curve/summary');
      _same(preflight, _selected);
      expect(preflight['source_sha256'], 'a' * 64);
      expect(
          find.textContaining(
              '选区优先 · ${_selected.first} – ${_selected.last} cm⁻¹'),
          findsOneWidget);
      expect(
          find.textContaining('石英教学样品 · 1 个文件 · 1 条谱 · 55 点'), findsOneWidget);
      expect(find.text('A 石英.csv · aaaaaaaaaaaa'), findsOneWidget);
      await _accept(t);
      await pending;
      expect(api.exports, hasLength(before + 1));
      expect(api.last('/api/export'), {...preflight, 'confirmation': 'f' * 64});
      expect(api.last('/api/export')['fmt'], fmt);
      expect(home.status, contains('synthetic.$fmt'));
    }
  });

  testWidgets('拖选立即重绘，滚轮与平移不改锁定区间，清除后恢复原视野', (t) async {
    final (api, home, _) = await _open(t);
    final canvas = find
        .ancestor(
            of: find.textContaining('拖出选区'),
            matching: find.byType(GestureDetector))
        .first;
    final box = t.getRect(canvas);
    final start = box.center - Offset(box.width * .16, 0);
    Future<void> wheel() async {
      await t.sendEventToBinding(PointerScrollEvent(
          position: box.center, scrollDelta: const Offset(0, -120)));
      await t.pumpAndSettle();
    }

    await wheel();
    final zoom = List<double>.from(home.view as List);
    _same(api.last('/api/peaks'), zoom, axis: false);
    _same(api.last('/api/preview'), zoom);
    await t.dragFrom(start, Offset(box.width * .26, 0));
    await t.pumpAndSettle();
    final first = List<double>.from(home.sel as List);
    _same(api.last('/api/preview'), first);
    _same(api.last('/api/peaks'), first, axis: false);
    await wheel();
    await t.sendKeyDownEvent(LogicalKeyboardKey.shiftLeft);
    await t.dragFrom(start, const Offset(60, 0));
    await t.sendKeyUpEvent(LogicalKeyboardKey.shiftLeft);
    await t.pumpAndSettle();
    expect(home.sel, first);
    expect(home.view, zoom);
    await t.dragFrom(start, Offset(box.width * .16, 0));
    await t.pumpAndSettle();
    final nested = List<double>.from(home.sel as List);
    expect(nested.first, greaterThan(first.first));
    expect(nested.last, lessThan(first.last));
    await t.tap(find.text('清除选区'));
    await t.pumpAndSettle();
    expect(home.sel, isNull);
    _same(api.last('/api/preview'), zoom);
    _same(api.last('/api/peaks'), zoom, axis: false);
    final pending = home.doExport('svg');
    await t.pumpAndSettle();
    _same(api.last('/api/curve/summary'), zoom);
    expect(find.textContaining('范围 · 当前视野'), findsOneWidget);
    await _accept(t);
    await pending;
    _same(api.last('/api/export'), zoom);
  });

  testWidgets('工作台以已应用范围为准并保留选择目标文件的取消语义', (t) async {
    final (api, home, hub) = await _open(t);
    home.sel = _selected;
    final workbench = hub.execute('quick.workbench');
    await t.pumpAndSettle();
    final dialog = find.byType(WorkbenchDialog);
    final fields =
        find.descendant(of: dialog, matching: find.byType(TextField));
    await t.enterText(fields.at(1), '421');
    await t.enterText(fields.at(2), '480');
    await t.tap(find.descendant(of: dialog, matching: find.text('应用')));
    await t.pumpAndSettle();
    final export = find.descendant(of: dialog, matching: find.text('导出 SVG'));
    await t.ensureVisible(export);
    await t.tap(export);
    await t.pumpAndSettle();
    expect(
        find.textContaining('工作台已应用范围 · 421.0 – 480.0 cm⁻¹'), findsOneWidget);
    api.cancelPicker = true;
    await _accept(t);
    _same(api.last('/api/chart'), [421, 480]);
    _same(api.last('/api/chart/export'), [421, 480]);
    expect(api.last('/api/chart/export')['chart_preview'], 'c' * 64);
    expect(find.text('已取消导出'), findsOneWidget);
    expect(home.sel, _selected);
    Navigator.of(t.element(dialog)).pop();
    await t.pumpAndSettle();
    await workbench;
  });

  testWidgets('绘图页散点图确认导出绑定最后一次有效预览', (t) async {
    final (api, home, hub) = await _open(t);
    home.sel = _selected;
    await t.ensureVisible(find.text('散点'));
    await t.tap(find.text('散点'));
    await t.pumpAndSettle();
    _same(api.last('/api/chart'), _selected);
    expect(api.last('/api/chart')['meta'], '1');
    final pending = hub.execute('quick.export.png');
    await t.pumpAndSettle();
    expect(api.last('/api/curve/summary')['chart_preview'], 'c' * 64);
    await _accept(t);
    await pending;
    final saved = api.last('/api/chart/export');
    _same(saved, _selected);
    expect(saved['type'], 'scatter');
    expect(saved['chart_preview'], 'c' * 64);
    expect(saved['confirmation'], 'f' * 64);
    expect(saved.containsKey('meta'), isFalse);
  });

  testWidgets('确认前取消、确认中切换范围、后台返回全谱时均不发出写入请求', (t) async {
    final (api, home, _) = await _open(t);
    final first = home.doExport('svg');
    await t.pumpAndSettle();
    expect(find.textContaining('600 点'), findsOneWidget);
    expect(find.text('范围 · 全谱'), findsOneWidget);
    await t.tap(find.descendant(
        of: find.byType(AlertDialog), matching: find.text('取消')));
    await t.pumpAndSettle();
    await first;
    expect(home.status, '已取消导出');
    home.sel = _selected;
    final second = home.doExport('png');
    await t.pumpAndSettle();
    home.sel = _view;
    await _accept(t);
    await second;
    expect(home.status, contains('已更改'));
    api.mismatch = true;
    await home.doExport('csv');
    await t.pumpAndSettle();
    expect(home.status, contains('范围与当前光谱不一致'));
    expect(api.exports, isEmpty);
  });

  testWidgets('绘图页各尺寸均按元素网格的实际九行高度排版', (t) async {
    await _open(t);
    for (final size in [
      const Size(1024, 768),
      const Size(1366, 768),
      const Size(1920, 1080),
      const Size(800, 660)
    ]) {
      await t.binding.setSurfaceSize(size);
      await t.pumpAndSettle();
      if (size.width < 900) {
        t.state<ScaffoldState>(find.byType(Scaffold).first).openEndDrawer();
        await t.pumpAndSettle();
      }
      final grid = find.byType(PeriodicTableGrid);
      final w = t.widget<PeriodicTableGrid>(grid).cellWidth;
      expect(t.getSize(grid).height, closeTo(9 * (w * .86 + 1.5), .01));
      expect(t.takeException(), isNull);
    }
  });

  testWidgets('只读摘要回包迟于 A→B→A 时不可确认先前文件', (t) async {
    final (api, home, _) = await _open(t);
    api.delayed = Completer<void>();
    final pending = home.doExport('pdf');
    await home.selectFile(home.files[1]);
    await home.selectFile(home.files[0]);
    api.delayed!.complete();
    await pending;
    await t.pumpAndSettle();
    expect(find.text('确认导出'), findsNothing);
    expect(api.exports, isEmpty);
    expect(home.active, _a);
  });
}
