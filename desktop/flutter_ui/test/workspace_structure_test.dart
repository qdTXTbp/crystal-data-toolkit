import 'dart:async';
import 'dart:io';
import 'package:crystal_ui/main.dart' show HomePage;
import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/mol3d.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'research_home_test.dart' show BootApi;

class _StructureApi extends BootApi {
  _StructureApi(super.directory);
  int imports = 0, geometries = 0, png = 0;
  bool fail = false;
  final response = Completer<Map<String, dynamic>>();
  @override
  Future<dynamic> getJson(String path) async {
    if (path == '/api/pick?kind=cif') {
      return <String, dynamic>{
        'paths': ['folder$imports/reference.cif']
      };
    }
    if (path == '/api/structure/geometry') {
      geometries++;
      if (fail) throw StateError('geometry unavailable');
      return <String, dynamic>{
        'atoms': [
          for (var i = 0; i < 3; i++)
            <String, dynamic>{
              'element': imports == 1 ? 'Si' : 'O',
              'label': 'site$i',
              'frac': [0, 0, 0],
              'x': i.toDouble(),
              'y': 0.0,
              'z': 0.0,
            }
        ]
      };
    }
    if (path.startsWith('/api/structure?')) {
      png++;
      throw StateError('fallback unavailable');
    }
    if (path.startsWith('/api/structure/measure')) return response.future;
    if (path.startsWith('/api/structure/pick')) return <String, dynamic>{};
    return super.getJson(path);
  }

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (path == '/api/cif') {
      imports++;
      return <String, dynamic>{'name': 'reference.cif'};
    }
    if (path.endsWith('/identity')) return <String, dynamic>{};
    return super.postJson(path, body);
  }
}

Future<_StructureApi> start(WidgetTester t) async {
  await t.binding.setSurfaceSize(const Size(1366, 768));
  addTearDown(() => t.binding.setSurfaceSize(null));
  final temp = Directory.systemTemp.createTempSync('isolated-structure-');
  addTearDown(() => temp.deleteSync(recursive: true));
  final api = _StructureApi(temp.path);
  await t.pumpWidget(MaterialApp(
      theme: buildTheme(Tok.light, Brightness.light),
      home: HomePage(tok: Tok.light, onSetTheme: (_) {}, service: api)));
  await t.pumpAndSettle();
  return api;
}

void main() {
  testWidgets('same basename does not reuse geometry or late measurements',
      (t) async {
    final api = await start(t);
    final dynamic home = t.state(find.byType(HomePage));
    await home.importCif();
    await t.pumpAndSettle();
    Struct3View view() => t.widget(find.byType(Struct3View));
    expect(view().geometry.atoms.first.element, 'Si');
    final old = view().camera.yaw;
    final tree = t.widget(find.byType(Scaffold).first);
    await t.drag(find.byType(Struct3View), const Offset(90, 12));
    await t.pumpAndSettle();
    expect(view().camera.yaw, isNot(old));
    expect(t.widget(find.byType(Scaffold).first), same(tree));
    view().onPick!(0);
    view().onPick!(1);
    await t.pump();
    await home.importCif();
    await t.pumpAndSettle();
    api.response.complete({
      'atoms': ['old', 'pair'],
      'd12': -9
    });
    await t.pumpAndSettle();
    expect(home.measureResult, isNull);
    expect(view().selected, isEmpty);
    expect(view().geometry.atoms.first.element, 'O');
    expect(api.geometries, 2);
    expect(api.png, 0);
    await t.pumpWidget(const SizedBox());
  });
  testWidgets('failed geometry and fallback wait for an explicit retry',
      (t) async {
    final api = await start(t);
    api.fail = true;
    final dynamic home = t.state(find.byType(HomePage));
    await home.importCif();
    for (int i = 0; i < 12; i++) {
      await t.pump(const Duration(milliseconds: 100));
    }
    expect(api.geometries, 1);
    expect(api.png, 1);
    api.fail = false;
    await t.tap(find.text('重新载入结构'));
    await t.pumpAndSettle();
    expect(api.geometries, 2);
    expect(find.byType(Struct3View), findsOneWidget);
    await t.pumpWidget(const SizedBox());
  });
}
