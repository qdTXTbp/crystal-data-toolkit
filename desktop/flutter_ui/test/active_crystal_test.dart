import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:math' as math;
import 'dart:ui' as ui;

import 'package:crystal_ui/main.dart' show HomePage;
import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/crystal_viewer.dart';
import 'package:crystal_ui/ui/crystal_measure.dart';
import 'package:crystal_ui/ui/crystalwalk_view.dart';
import 'package:crystal_ui/ui/mol3d.dart';
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

import 'research_home_test.dart' show BootApi;

const triple = [0, 1, 2];
Map<String, dynamic> geometry() => {
      'view_id': 'test-model',
      'name': 'sample.cif',
      'cell': [6, 6, 6, 90, 90, 120],
      'cell_corners': [
        for (final a in [-.5, .5])
          for (final b in [-.5, .5])
            for (final c in [-.5, .5])
              [6 * a - 3 * b, 3 * math.sqrt(3) * b, 6 * c]
      ],
      'atoms': [
        for (var i = 0; i < 3; i++)
          <String, dynamic>{
            'index': i,
            'element': i == 1 ? 'Si' : 'O',
            'x': i == 0 ? -2 : 0,
            'y': i == 2 ? 2 : 0,
            'z': 0,
            'frac': [.5, .5, .5],
            'color': i == 1 ? '#E7B992' : '#DC2842',
            'label': 'site${i + 1}',
            'occupancy': 1,
          },
      ],
      'bonds': [
        {'i': 0, 'j': 1},
        {'i': 1, 'j': 2}
      ],
      'summary': {
        'cell': {'volume': 187.061},
        'symmetry': {'sg': 'P 1', 'it': 1}
      },
    };

class _CifApi extends BootApi {
  _CifApi(super.directory);
  int geometries = 0;

  @override
  Future<dynamic> getJson(String path) async {
    if (path == '/api/pick?kind=cif')
      return <String, dynamic>{
        'paths': ['test/sample.cif']
      };
    if (path == '/api/structure/geometry') {
      geometries++;
      return geometry();
    }
    if (path.startsWith('/api/structure/pick?')) {
      final index = int.parse(Uri.parse(path).queryParameters['index']!);
      return geometry()['atoms'][index];
    }
    if (path.startsWith('/api/structure/measure?')) {
      calls.add(path);
      return <String, dynamic>{
        'atoms': ['O', 'Si', 'O'],
        'd12': 2,
        'd23': 2,
        if (path.contains('&k=2')) 'angle': 90
      };
    }
    return super.getJson(path);
  }

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (path == '/api/cif') return <String, dynamic>{'name': 'sample.cif'};
    if (path.endsWith('/identity')) return <String, dynamic>{};
    return super.postJson(path, body);
  }
}

Future<void> tapAtom(WidgetTester t, int index) async {
  final canvas = find.byKey(const Key('current-crystal-canvas'));
  final view = t.widget<Struct3View>(canvas);
  final size = t.getSize(canvas);
  final points = projectGeometry(
      view.geometry, view.camera, size.width, size.height,
      radiusScale: view.style.radiusScale);
  final atom = points.firstWhere((p) => p.index == index);
  await t.tapAt(t.getTopLeft(canvas) + Offset(atom.x, atom.y));
  await t.pump();
}

Future<void> sizeTest(WidgetTester t, Size size) async {
  await t.binding.setSurfaceSize(size);
  addTearDown(() => t.binding.setSurfaceSize(null));
}

void main() {
  test('skew cell is framed by true lattice vectors at all camera angles', () {
    final g = StructGeometry.fromJson(geometry());
    expect(g.cell!.vector(1)[0], -3);
    for (int n = 0; n < 3; n++) {
      final camera = Camera3()..along(g.cell!.vector(n));
      final frame = Projection3(g, camera, 530, 390);
      final v = frame.rotate(g.cell!.vector(n));
      expect(v[0], closeTo(0, 1e-10));
      expect(v[1], closeTo(0, 1e-10));
      expect(v[2], closeTo(6, 1e-10));
      for (final p in g.cell!.corners) {
        final xy = frame.screen(frame.rotate(p));
        expect(xy.dx, inInclusiveRange(23, 507));
        expect(xy.dy, inInclusiveRange(23, 367));
      }
    }
    final malformed = geometry();
    malformed['atoms'][1]['index'] = 2;
    expect(() => StructGeometry.fromJson(malformed), throwsFormatException);
  });

  test('front surface wins, slop cannot steal an actual hit', () {
    final pts = [Projected(0, 10, 10, 5, -1), Projected(1, 13, 10, 5, 1)];
    expect(pickProjected(pts, 10, 10), 1);
    expect(pickProjected(pts, 7, 10), 0);
    expect(pickProjected(pts, 50, 50), isNull);
  });

  test(
      'clearing or changing order invalidates late values, including undefined angles',
      () async {
    final late = Completer<dynamic>();
    final m = CrystalMeasure((q) =>
        q.contains('k=') ? Future.value({'d12': 0, 'd23': 4}) : late.future);
    await m.pick(0, null);
    final old = m.pick(1, null);
    await m.pick(2, null);
    expect(m.message, contains('未定义'));
    m.reset();
    late.complete({'d12': 99});
    await old;
    expect(m.order, isEmpty);
    expect(m.result, isNull);
    m.dispose();
  });

  testWidgets(
      'workspace and enlarged viewer use the same model and measured indices',
      (t) async {
    await sizeTest(t, const Size(1440, 900));
    final folder = Directory('build').createTempSync('cw-home-');
    addTearDown(() => folder.deleteSync(recursive: true));
    final api = _CifApi(folder.path);
    await t.pumpWidget(MaterialApp(
        theme: buildTheme(Tok.light, Brightness.light),
        home: HomePage(tok: Tok.light, onSetTheme: (_) {}, service: api)));
    await t.pumpAndSettle();
    final dynamic home = t.state(find.byType(HomePage));
    await home.importCif();
    await t.pumpAndSettle();
    final preview = t.widget<Struct3View>(find.byType(Struct3View));
    expect(preview.showAxes && preview.showCell, isTrue);
    final originalYaw = preview.camera.yaw;
    await t.tap(find.text('三维测量'));
    await t.pumpAndSettle();
    final canvas = find.byKey(const Key('current-crystal-canvas'));
    Struct3View view() => t.widget<Struct3View>(canvas);
    expect(find.byType(CrystalWalkView), findsNothing);
    expect(view().geometry, same(preview.geometry));
    expect(
        find.descendant(
            of: find.byType(CrystalViewer), matching: find.text('120.000°')),
        findsOneWidget);
    for (final i in triple) {
      await tapAtom(t, i);
    }
    expect(view().order, triple);
    expect(api.calls,
        contains('/api/structure/measure?i=0&j=1&k=2&view=test-model'));
    expect(find.textContaining('90.00°'), findsWidgets);
    expect(find.textContaining('2.000 Å'), findsWidgets);
    await t.drag(canvas, const Offset(46, 31));
    await t.pumpAndSettle();
    expect(view().camera.yaw, isNot(originalYaw));
    expect(view().order, triple);
    await t.tap(find.descendant(
        of: find.byType(CrystalViewer), matching: find.text('复位')));
    await t.pump();
    expect(view().camera.yaw, originalYaw);
    await t.tap(find.descendant(
        of: find.byType(CrystalViewer), matching: find.byTooltip('撤回最后一个测量点')));
    await t.pump();
    expect(view().order, [0, 1]);
    await t.tap(find.descendant(
        of: find.byType(CrystalViewer), matching: find.text('清空')));
    await t.pump();
    expect(view().order, isEmpty);
    await t.tap(find.descendant(
        of: find.byType(CrystalViewer), matching: find.byTooltip('关闭')));
    await t.pumpAndSettle();
    expect(find.byType(Struct3View), findsOneWidget);
    expect(api.geometries, 1);
    expect(t.takeException(), isNull);
    await t.pumpWidget(const SizedBox());
  });
  testWidgets('no CIF offers import, never a blank lattice by default',
      (t) async {
    await sizeTest(t, const Size(680, 455));
    final m = CrystalMeasure((_) async => {});
    await t.pumpWidget(MaterialApp(
        home: CrystalViewer(
            tok: Tok.light,
            name: null,
            model: null,
            sites: const [],
            measure: m,
            onPick: (_) {},
            onClear: m.reset,
            exeDir: 'none')));
    expect(find.byType(CrystalWalkView), findsNothing);
    expect(find.text('导入 CIF…'), findsOneWidget);
    expect(find.text('空白晶格设计'), findsOneWidget);
    await t.pumpWidget(const SizedBox());
    m.dispose();
  });
  testWidgets(
      'compact window keeps measurement controls, parameters and model reachable',
      (t) async {
    await sizeTest(t, const Size(660, 490));
    final data = geometry(), g = StructGeometry.fromJson(data);
    final m = CrystalMeasure((_) async => {'d12': 2.0});
    await t.pumpWidget(MaterialApp(
        theme: buildTheme(Tok.dark, Brightness.dark),
        home: CrystalViewer(
            tok: Tok.dark,
            name: 'sample.cif',
            model: g,
            sites: (data['atoms'] as List).cast(),
            measure: m,
            onPick: (i) => m.pick(i, g),
            onClear: m.reset,
            exeDir: 'none')));
    await t.tap(find.text('参数'));
    await t.pumpAndSettle();
    expect(find.text('晶胞参数'), findsOneWidget);
    await t.tap(find.text('返回模型'));
    await t.pumpAndSettle();
    await tapAtom(t, 0);
    await tapAtom(t, 1);
    expect(m.order, [0, 1]);
    expect(t.takeException(), isNull);
    await t.pumpWidget(const SizedBox());
    m.dispose();
  });

  // Optional local evidence run, populated from the repository reference CIF.
  final proof = Platform.environment['CRYSTAL_VIEW_PROOF'];
  if (proof != null)
    testWidgets(
        'render the expanded low-cordierite reference and pick an O-Al-O angle',
        (t) async {
      await sizeTest(t, const Size(1182, 812));
      final root = Directory(proof);
      final source =
          jsonDecode(File('${root.path}/current.json').readAsStringSync());
      final data = source['data'] as Map<String, dynamic>;
      final g = StructGeometry.fromJson(data);
      final order = (source['picked'] as List).cast<int>();
      final key = GlobalKey();
      await t.runAsync(() async {
        for (final font in {
          'Microsoft YaHei UI': r'C:\Windows\Fonts\msyh.ttc',
          'Roboto': r'C:\Windows\Fonts\msyh.ttc',
          'MaterialIcons':
              'build/unit_test_assets/fonts/MaterialIcons-Regular.otf',
        }.entries) {
          await (FontLoader(font.key)
                ..addFont(Future.value(
                    ByteData.sublistView(File(font.value).readAsBytesSync()))))
              .load();
        }
      });
      final measure = CrystalMeasure((path) async {
        final q = Uri.parse(path).queryParameters;
        expect(q['view'], g.viewId);
        for (var i = 0; i < (q.containsKey('k') ? 3 : 2); i++) {
          expect(q['ijk'[i]], order[i].toString());
        }
        return source['replies'][q.containsKey('k') ? 1 : 0];
      });
      await t.pumpWidget(RepaintBoundary(
          key: key,
          child: MaterialApp(
              debugShowCheckedModeBanner: false,
              theme: buildTheme(Tok.light, Brightness.light),
              home: Material(
                  child: CrystalViewer(
                      tok: Tok.light,
                      name: data['name'],
                      model: g,
                      sites: (data['atoms'] as List).cast(),
                      measure: measure,
                      onPick: (i) => measure.pick(i, g),
                      onClear: measure.reset,
                      exeDir: '')))));
      await t.pumpAndSettle();
      expect(g.atoms.length, 120);
      for (final i in order) {
        await tapAtom(t, i);
      }
      await t.pumpAndSettle();
      expect(measure.order, order);
      expect(measure.message, contains('95.37°'));
      expect(t.takeException(), isNull);
      final boundary =
          key.currentContext!.findRenderObject() as RenderRepaintBoundary;
      await t.runAsync(() async {
        final image = await boundary.toImage(pixelRatio: 1.5);
        final buffer = await image.toByteData(format: ui.ImageByteFormat.png);
        image.dispose();
        File('${root.path}/current-crystal.png')
            .writeAsBytesSync(buffer!.buffer.asUint8List());
      });
      await t.pumpWidget(const SizedBox());
      measure.dispose();
    });
}
