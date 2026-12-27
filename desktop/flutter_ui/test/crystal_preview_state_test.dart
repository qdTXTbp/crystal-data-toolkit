import 'dart:io';

import 'package:crystal_ui/main.dart' show HomePage;
import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/crystal_measure.dart';
import 'package:crystal_ui/ui/crystal_viewer.dart';
import 'package:crystal_ui/ui/mol3d.dart';
import 'package:crystal_ui/ui/tool_drafts.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'active_crystal_test.dart' show geometry;
import 'research_home_test.dart' show BootApi;

const _png =
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=';
const _source = 'test/sample.cif';
final _retry = find.byKey(const Key('quick-retry-3d'));
final _preview = find.byKey(const Key('quick-png-preview'));
final _import = find.byKey(const Key('quick-import-cif'));

class _PreviewApi extends BootApi {
  _PreviewApi(super.directory);

  bool cancel = false, live = false, wrongFile = false;
  int requests = 0, previews = 0, picks = 0;

  @override
  Future<dynamic> getJson(String path) async {
    if (path == '/api/pick?kind=cif') {
      return <String, dynamic>{
        'paths': <String>[if (!cancel) _source]
      };
    }
    final uri = Uri.parse(path);
    if (uri.path == '/api/structure/geometry') {
      requests++;
      if (!live) throw StateError('geometry unavailable');
      return <String, dynamic>{
        ...geometry(),
        'source_path': wrongFile ? 'other/sample.cif' : _source,
      };
    }
    if (uri.path == '/api/structure') {
      previews++;
      // Even if the renderer provides legacy hit boxes, a preview cannot
      // identify which of two overlapping sites faces the viewer.
      return <String, dynamic>{
        'png': _png,
        'source_path': _source,
        'name': 'sample.cif',
        'geom': <String, dynamic>{
          'width': 100,
          'height': 100,
          'atoms': [
            for (var i = 0; i < 2; i++) {'i': i, 'x': 50, 'y': 50, 'r': 20},
          ],
        },
      };
    }
    if (uri.path == '/api/structure/pick' ||
        uri.path == '/api/structure/measure') {
      picks++;
      return <String, dynamic>{};
    }
    return super.getJson(path);
  }

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (path == '/api/cif')
      return <String, dynamic>{'name': 'sample.cif', 'path': _source};
    if (path.endsWith('/identity')) return <String, dynamic>{};
    return super.postJson(path, body);
  }
}

Future<_PreviewApi> _start(WidgetTester t) async {
  await t.binding.setSurfaceSize(const Size(1366, 768));
  addTearDown(() => t.binding.setSurfaceSize(null));
  final folder = Directory('build').createTempSync('crystal-preview-');
  addTearDown(() {
    for (final name in ['desktop.lock', 'session.state']) {
      final file = File('${folder.path}/$name');
      if (file.existsSync()) file.deleteSync();
    }
    folder.deleteSync();
  });
  final api = _PreviewApi(folder.path);
  await t.pumpWidget(MaterialApp(
    theme: buildTheme(Tok.light, Brightness.light),
    home: HomePage(tok: Tok.light, onSetTheme: (_) {}, service: api),
  ));
  await t.pumpAndSettle();
  return api;
}

void _noEditor() {
  expect(find.byType(Struct3View), findsNothing);
  expect(find.byType(CrystalMeasureBar), findsNothing);
  expect(find.byKey(const Key('quick-frac-x')), findsNothing);
  expect(find.byKey(const Key('quick-perspective')), findsNothing);
  expect(find.text('编辑原子'), findsNothing);
  expect(find.text('显示样式'), findsNothing);
  expect(find.text('启用交互 3D'), findsNothing);
}

void main() {
  testWidgets(
      'Empty structure and cancelled import never request an implicit model',
      (t) async {
    final api = await _start(t);
    final dynamic home = t.state(find.byType(HomePage));
    home.openPalette();
    await t.pumpAndSettle();
    await t.enterText(find.byKey(const Key('directory-search')), '结构页');
    await t.pumpAndSettle();
    await t.tap(find.byKey(const Key('cmd-structure')));
    await t.pumpAndSettle();
    expect(_import, findsOneWidget);
    expect(find.text('导入 CIF…'), findsNothing);
    expect(_retry, findsNothing);
    api.cancel = true;
    await t.tap(_import);
    await t.pumpAndSettle();
    expect(_import, findsOneWidget);
    expect(api.requests, 0);
    expect(api.previews, 0);
    _noEditor();
    await t.pumpWidget(const SizedBox());
    expect(t.takeException(), isNull);
  });

  testWidgets('PNG is read-only and one retry restores measurement and editing',
      (t) async {
    final api = await _start(t);
    final dynamic home = t.state(find.byType(HomePage));
    await home.importCif();
    await t.pumpAndSettle();
    expect(api.requests, 1);
    expect(api.previews, 1);
    expect(_preview, findsOneWidget);
    expect(find.textContaining('仅预览'), findsOneWidget);
    expect(_retry, findsOneWidget);
    _noEditor();
    await t.tap(_preview);
    await t.pump(const Duration(milliseconds: 400));
    await t.pumpAndSettle();
    expect(api.picks, 0);
    expect(home.pickedAtomIdx, isEmpty);
    api.live = true;
    await t.tap(_retry);
    await t.pumpAndSettle();
    expect(api.requests, 2);
    expect(api.previews, 1);
    expect(_preview, findsNothing);
    expect(_retry, findsNothing);
    expect(find.byType(Struct3View), findsOneWidget);
    expect(find.byType(CrystalMeasureBar), findsOneWidget);
    expect(find.byKey(const Key('quick-frac-x')), findsOneWidget);
    await t.pumpWidget(const SizedBox());
    expect(t.takeException(), isNull);
  });

  testWidgets('A mismatched source cannot trigger a PNG for another file',
      (t) async {
    final api = await _start(t);
    api.live = true;
    api.wrongFile = true;
    final dynamic home = t.state(find.byType(HomePage));
    await home.importCif();
    await t.pumpAndSettle();
    expect(api.requests, 1);
    expect(api.previews, 0);
    expect(_preview, findsNothing);
    expect(_retry, findsOneWidget);
    _noEditor();
    await t.pumpWidget(const SizedBox());
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'Standalone viewer leaves close to its host and inline viewer keeps its own',
      (t) async {
    await t.binding.setSurfaceSize(const Size(1160, 820));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final ruler = CrystalMeasure((_) async => <String, dynamic>{});
    addTearDown(ruler.dispose);
    final raw = geometry();
    final viewer = CrystalViewer(
      tok: Tok.light,
      name: 'sample.cif',
      model: StructGeometry.fromJson(raw),
      sites: (raw['atoms'] as List).cast<Map<String, dynamic>>(),
      measure: ruler,
      onPick: (_) {},
      onClear: ruler.reset,
      exeDir: '',
    );
    await t.pumpWidget(MaterialApp(home: Scaffold(body: viewer)));
    await t.pumpAndSettle();
    expect(find.byTooltip('关闭'), findsOneWidget);
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: ToolDraftScope(
      initial: const {},
      onChanged: (_) {},
      onClose: () {},
      child: viewer,
    ))));
    await t.pumpAndSettle();
    expect(find.byTooltip('关闭'), findsNothing);
    expect(find.byIcon(Icons.close), findsNothing);
    await t.pumpWidget(const SizedBox());
    expect(t.takeException(), isNull);
  });
}
