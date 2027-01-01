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
  _CifApi(super.directory, {this.periodic = false});
  final bool periodic;
  int geometries = 0;

  Map<String, dynamic> _scene() {
    final data = geometry();
    if (!periodic) return data;
    // The first site and its +a translation are exactly one lattice period apart.
    data['atoms'][0]['frac'] = [1 / 6, .5, .5];
    data['periodic_sites'] = [
      {
        'index': 3,
        'source_index': 0,
        'shift': [1, 0, 0],
        'frac': [7 / 6, .5, .5],
        'x': 4, 'y': 0, 'z': 0,
      }
    ];
    data['polys'] = [
      {
        'element': 'Si', 'centre': 1,
        'faces': [
          [[-2, 0, 0], [0, 2, 0], [4, 0, 0]]
        ],
      }
    ];
    return data;
  }

  @override
  Future<dynamic> getJson(String path) async {
    if (path == '/api/pick?kind=cif')
      return <String, dynamic>{
        'paths': ['test/sample.cif']
      };
    if (path == '/api/structure/geometry') {
      geometries++;
      return _scene();
    }
    if (path.startsWith('/api/structure/pick?')) {
      final index = int.parse(Uri.parse(path).queryParameters['index']!);
      return _scene()['atoms'][index];
    }
    if (path.startsWith('/api/structure/measure?')) {
      calls.add(path);
      if (periodic && path.contains('&images=1')) {
        return <String, dynamic>{'d12': 6.0};
      }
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
  testWidgets(
      'Closing the inline viewer keeps measured periodic sites visible on the quick canvas',
      (t) async {
    await sizeTest(t, const Size(1440, 900));
    final folder = Directory('build').createTempSync('cw-periodic-');
    addTearDown(() => folder.deleteSync(recursive: true));
    final api = _CifApi(folder.path, periodic: true);
    await t.pumpWidget(MaterialApp(
        theme: buildTheme(Tok.light, Brightness.light),
        home: HomePage(tok: Tok.light, onSetTheme: (_) {}, service: api)));
    await t.pumpAndSettle();
    Future<void> tap(Finder target) async {
      expect(target, findsOneWidget);
      await t.ensureVisible(target);
      await t.pumpAndSettle();
      await t.tap(target);
      await t.pumpAndSettle();
      expect(t.takeException(), isNull);
    }

    await t.sendKeyDownEvent(LogicalKeyboardKey.controlLeft);
    await t.sendKeyEvent(LogicalKeyboardKey.keyK);
    await t.sendKeyUpEvent(LogicalKeyboardKey.controlLeft);
    await t.pumpAndSettle();
    await t.enterText(find.byKey(const Key('directory-search')), '结构页');
    await t.pumpAndSettle();
    await tap(find.byKey(const Key('cmd-structure')));
    await tap(find.byKey(const Key('quick-import-cif')));
    Struct3View quick() => t.widget<Struct3View>(find.byType(Struct3View));
    expect(quick().style, StructStyle.ballStick);
    await tap(find.text('三维测量'));
    final dialog = find.byType(CrystalViewer);
    await tap(find.descendant(of: dialog, matching: find.text('多面体')));
    await tap(find.byKey(const Key('viewer-site-table')));
    for (final i in [0, 3]) {
      await tap(find.descendant(
          of: find.byKey(Key('crystal-row-$i')), matching: find.text('site1')));
    }
    expect(find.textContaining('#1 O  →  #4 O [1 0 0]'), findsOneWidget);
    expect(api.calls, contains('/api/structure/measure?i=0&j=3&view=test-model&images=1'));
    await tap(find.byKey(const Key('crystal-row-close')));
    await tap(find.descendant(of: dialog, matching: find.byTooltip('关闭')));
    expect(dialog, findsNothing);
    final bar = find.byType(CrystalMeasureBar);
    expect(quick().style, StructStyle.polyhedra);
    expect(quick().order, [0, 3]);
    expect(quick().geometry.imageAt(3).shift, [1, 0, 0]);
    expect(find.descendant(of: bar, matching: find.textContaining('6.000 Å'))
        .hitTestable(), findsOneWidget);
    await tap(find.text('球棍'));
    expect(quick().style, StructStyle.ballStick);
    expect(quick().order, [0, 3]);
    expect(find.byKey(const Key('quick-periodic-note')), findsOneWidget);
    await tap(find.byKey(const Key('quick-site-table')));
    expect(find.byKey(const Key('crystal-row-3')), findsOneWidget);
    await tap(find.byKey(const Key('crystal-row-close')));
    expect(quick().order, [0, 3]);
    expect(find.descendant(of: bar, matching: find.textContaining('6.000 Å'))
        .hitTestable(), findsOneWidget);
    await tap(find.descendant(of: bar, matching: find.text('清空')));
    expect(quick().order, isEmpty);
    expect(find.textContaining('6.000 Å'), findsNothing);
    await tap(find.text('球棍'));
    expect(quick().style, StructStyle.ballStick);
    expect(quick().order, isEmpty);
    expect(api.geometries, 1);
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
