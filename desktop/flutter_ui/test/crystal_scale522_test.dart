// flutter test --no-pub --dart-define=CAPTURE_ZH522=true test/crystal_scale522_test.dart
// Captures are opt-in. All measurements below come from taps on a real canvas.
import 'dart:io';
import 'dart:math' as math;
import 'dart:ui' as ui;

import 'package:crystal_ui/main.dart' show HomePage;
import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/crystal_measure.dart';
import 'package:crystal_ui/ui/crystal_studio_session.dart';
import 'package:crystal_ui/ui/crystal_studio_view.dart';
import 'package:crystal_ui/ui/crystal_viewer.dart';
import 'package:crystal_ui/ui/mol3d.dart';
import 'package:crystal_ui/ui/molecule3d_view.dart';
import 'package:crystal_ui/ui/studio_controls.dart'
    show StudioAction, StudioDock;
import 'package:crystal_ui/ui/tool_session.dart'
    show ToolWindowKey, measureSnapshot;
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

import 'research_home_test.dart' show BootApi;

typedef _Json = Map<String, dynamic>;
const _capture = bool.fromEnvironment('CAPTURE_ZH522');
const _screen = Key('crystal-scale-screen');
const _desktop = Size(1440, 900);
const _file = '合成晶体-120.cif';
final _id = '2' * 64;
final _owner = {'project': 'p', 'asset': 'a', 'sha256': '1' * 64};

// BA·BC = -1, |BA| = |BC| = √2. The two unit plane normals have
// dot product 1/3. In the application's B→C convention the sign is positive.
// Site 4 lies exactly behind B from +c, despite occurring later in the array.
const _xyz = <List<double>>[
  [-1, 1, 0],
  [0, 0, 0],
  [1, 0, 1],
  [1, 1, 0],
  [0, 0, -1],
];
final _torsion = math.acos(1 / 3) * 180 / math.pi;
final _data = <String, dynamic>{
  'name': _file,
  'view_id': _id,
  'cell': [4, 4, 4, 90, 90, 90],
  'cell_corners': [
    for (final x in [-2, 2])
      for (final y in [-2, 2])
        for (final z in [-2, 2]) [x, y, z],
  ],
  'atoms': [
    for (final (i, p) in _xyz.indexed)
      <String, dynamic>{
        'index': i,
        'label': 'ABCDE'[i],
        'element': i == 1 ? 'Si' : 'O',
        'color': i == 1 ? '#DD9755' : '#D34342',
        'x': p[0],
        'y': p[1],
        'z': p[2],
        'r': i == 1 ? .24 : .18,
        'depth': p[2],
        'shift': [0, 0, 0],
        'symmetry_op': 1,
        'source_site': i + 1,
        'occupancy': 1,
        'frac': [for (final x in p) .5 + x / 4],
        'source_values': [for (final x in p) .5 + x / 4, 1],
      },
  ],
  'bonds': [
    for (var i = 0; i < 3; i++) {'i': i, 'j': i + 1, 'd': math.sqrt2}
  ],
  'polys': [],
  'summary': {
    'space_group': 'P 1',
    'it_number': 1,
    'symmetry': {'sg': 'P 1', 'it': 1},
    'cell': {'volume': 64},
    'cell_volume': 64,
    'd_spacing': 4,
    'independent': 5,
    'positions': 5,
    'mixed': 0,
    'counts': {'O': 4, 'Si': 1},
    'operations': ['x,y,z'],
    'issues': [],
    'axes': [
      [1, 0, 0],
      [0, 1, 0],
      [0, 0, 1]
    ],
  }
};
final _model = StructGeometry.fromJson(_data);
final _sites = (_data['atoms'] as List).cast<_Json>();

/// Substitute transport only. Use the production Cartesian measurement
/// routine on the indices actually requested, never a canned angle response.
class _Synthetic extends BootApi {
  _Synthetic(super.directory);
  final queries = <String>[];
  final edits = <_Json>[];
  bool includePolyhedra = false;

  @override
  Future<dynamic> getJson(String path) async {
    if (path == '/api/state')
      return <String, dynamic>{
        'files': [],
        'theme': 'light',
        'version': '5.2.2'
      };
    if (path == '/api/pick?kind=cif')
      return <String, dynamic>{
        'paths': ['synthetic/$_file']
      };
    if (path == '/api/structure/geometry') {
      if (!includePolyhedra) return _data;
      return <String, dynamic>{
        ..._data,
        'polys': [
          {
            'centre': 1,
            'element': 'Si',
            'color': '#DD9755',
            'faces': [
              for (final triangle in const [
                [0, 2, 3],
                [0, 3, 4],
                [0, 4, 2],
                [2, 4, 3]
              ])
                [for (final i in triangle) _xyz[i]],
            ],
          },
        ],
      };
    }
    final uri = Uri.parse(path);
    if (uri.path == '/api/structure/pick')
      return _sites[int.parse(uri.queryParameters['index']!)];
    if (uri.path == '/api/structure/measure') {
      queries.add(uri.query);
      return measureSnapshot(_model, path);
    }
    return super.getJson(path);
  }

  @override
  Future<dynamic> postJson(String path, _Json body) async {
    if (path == '/api/cif') return <String, dynamic>{'name': _file};
    if (path == '/api/structure/edit') {
      edits.add({...body});
      return <String, dynamic>{};
    }
    if (path.endsWith('/identity')) return <String, dynamic>{};
    if (path != CrystalDocument.endpoint) return super.postJson(path, body);
    final packet = {..._owner, 'view_id': _id};
    if (body['action'] == 'measure') {
      final picks = (body['picks'] as List).cast<int>();
      final query = [
        for (final (i, site) in picks.indexed) '${"ijkl"[i]}=$site'
      ].join('&');
      final result = measureSnapshot(_model, '?$query');
      return {
        ...packet,
        'metrics': {
          'A–B (Å)': result['d12'],
          if (result.containsKey('angle')) 'A–B–C (°)': result['angle'],
          if (result.containsKey('torsion')) 'A–B–C–D (°)': result['torsion'],
        },
      };
    }
    if (body['action'] != 'read') throw StateError('Unexpected action');
    return {
      ...packet,
      'options': {
        'hkl': [0, 0, 1],
        'reps': [1, 1, 1],
        'offset': 0
      },
      'state': {
        'camera': {
          'yaw': .6,
          'pitch': .35,
          'zoom': 1,
          'pan_x': 0,
          'pan_y': 0,
          'perspective': true,
        },
        'mode': 'space',
        'tool': 'select',
        'style': 'ballStick',
        'cell': true,
        'axes': true,
        'bonds': true,
        'picks': [],
        'paths': [],
      },
      'metrics': <String, dynamic>{},
      'saved_metrics': [],
      'geometry': _data,
    };
  }
}

Future<void> _loadFonts() async {
  for (final face in {
    Dim.font: [
      'CrystalSansSC-Regular.ttf',
      'CrystalSansSC-SemiBold.ttf',
      'CrystalSansSC-Bold.ttf'
    ],
    'Crystal Science': ['CrystalScience.ttf'],
    'MaterialIcons': ['MaterialIcons-Regular.otf'],
  }.entries) {
    final loader = FontLoader(face.key);
    final base = face.key == 'MaterialIcons' ? 'fonts' : 'assets/fonts';
    for (final file in face.value) {
      loader.addFont(rootBundle.load('$base/$file'));
    }
    await loader.load();
  }
}

// No redirected directories or overwrites. Flutter's session lock uses a
// fresh temporary directory below build, separate from the proof images.
Directory _folder({required bool images}) {
  final sep = Platform.pathSeparator;
  var real = Directory.current.resolveSymbolicLinksSync();
  if (!real.endsWith('${sep}flutter_ui') ||
      !File('pubspec.yaml').readAsStringSync().startsWith('name: crystal_ui')) {
    throw StateError('Run from flutter_ui.');
  }
  var dir = Directory.current;
  for (final segment in [
    'build',
    if (images) ...['zh522', 'crystal-scaled']
  ]) {
    dir = Directory('${dir.path}$sep$segment');
    real += '$sep$segment';
    if (FileSystemEntity.typeSync(dir.path, followLinks: false) ==
        FileSystemEntityType.notFound) {
      dir.createSync();
    }
    if (FileSystemEntity.typeSync(dir.path, followLinks: false) !=
            FileSystemEntityType.directory ||
        dir.resolveSymbolicLinksSync() != real) {
      throw StateError('Unexpected directory ${dir.path}');
    }
  }
  return dir;
}

Future<void> _save(WidgetTester t, String name, int percent) async {
  if (!_capture) return;
  final layer = t.renderObject<RenderRepaintBoundary>(find.byKey(_screen));
  await t.runAsync(() async {
    final folder = _folder(images: true);
    final image = await layer.toImage(pixelRatio: percent / 100);
    try {
      expect(Size(image.width.toDouble(), image.height.toDouble()),
          t.view.physicalSize);
      final png = (await image.toByteData(format: ui.ImageByteFormat.png))!;
      for (var i = 1; i <= 100; i++) {
        final suffix = i == 1 ? '' : '-$i';
        final file = File('${folder.path}/$name-$percent$suffix.png');
        if (FileSystemEntity.typeSync(file.path, followLinks: false) !=
            FileSystemEntityType.notFound) continue;
        file.createSync(exclusive: true);
        file.writeAsBytesSync(
            png.buffer.asUint8List(png.offsetInBytes, png.lengthInBytes));
        return;
      }
      throw StateError('No unused filename for $name-$percent');
    } finally {
      image.dispose();
    }
  });
  expect(t.takeException(), isNull);
}

final _canvas = find.byType(Struct3View);
Struct3View _view(WidgetTester t) => t.widget<Struct3View>(_canvas);

Future<void> _mount(WidgetTester t, Widget home, {Size size = _desktop}) async {
  final ratio = t.view.devicePixelRatio;
  t.view.physicalSize = size * ratio;
  await t.pumpWidget(RepaintBoundary(
    key: _screen,
    child: MaterialApp(
      key: UniqueKey(),
      debugShowCheckedModeBanner: false,
      locale: DesktopLocale.chinese,
      supportedLocales: DesktopLocale.supported,
      localizationsDelegates: DesktopLocale.delegates,
      theme: buildTheme(Tok.light, Brightness.light),
      home: home,
    ),
  ));
  await t.pumpAndSettle();
  expect(t.takeException(), isNull);
  expect(t.getSize(find.byKey(_screen)), size);
}

Future<void> _press(WidgetTester t, String key) async {
  final button = find.byKey(ValueKey(key));
  await t.ensureVisible(button);
  await t.pumpAndSettle();
  await t.tap(button);
  await t.pumpAndSettle();
  expect(t.takeException(), isNull, reason: key);
}

// Independent pinhole construction for the default camera. With the eye at
// +4R, the tangent cone intersects the centre plane at 4R/√15. Do not use
// projectGeometry or pickProjected to decide where to tap.
Offset _target(WidgetTester t, int index) {
  final box = t.getRect(_canvas);
  final radius =
      _view(t).geometry.cell == null ? math.sqrt2 + .18 * 1.55 : math.sqrt(12);
  final [x, y, z] = _xyz[index];
  final right = math.cos(.6) * x + math.sin(.6) * z;
  final depth = math.cos(.6) * z - math.sin(.6) * x;
  final up = math.cos(.35) * y - math.sin(.35) * depth;
  final near = math.sin(.35) * y + math.cos(.35) * depth;
  final half = (box.shortestSide - 48) / 2;
  final factor = half * math.sqrt(15) / (4 * radius - near);
  return box.center + Offset(right, -up) * factor;
}

Future<void> _tapPixel(WidgetTester t, Offset point, List<int> order) async {
  final ratio = t.view.devicePixelRatio;
  double pixel(double logical) => ((logical * ratio).floor() + .5) / ratio;
  final centre = Offset(pixel(point.dx), pixel(point.dy));
  expect(t.getRect(_canvas).contains(centre), isTrue);
  await t.tapAt(centre);
  await t.pumpAndSettle();
  expect(t.takeException(), isNull);
  expect(_view(t).order, order, reason: '$ratio×, tap $centre');
}

void _checkBar(WidgetTester t) {
  final bar = find.byType(CrystalMeasureBar);
  final paragraphs = t.renderObjectList<RenderParagraph>(
      find.descendant(of: bar, matching: find.byType(RichText)));
  expect(paragraphs, isNotEmpty);
  for (final p in paragraphs) {
    expect(p.didExceedMaxLines, isFalse, reason: p.text.toPlainText());
  }
}

Future<void> _measure(WidgetTester t, int percent, String scope) async {
  final studio = scope == 'crystal';
  final molecule = scope == 'molecule';
  final context = t.element(_canvas);
  expect(MediaQuery.devicePixelRatioOf(context), percent / 100);
  expect(MediaQuery.textScalerOf(context).scale(13), 13);
  expect(Theme.of(context).textTheme.bodyMedium!.fontFamily, Dim.font);
  expect(Localizations.localeOf(context), DesktopLocale.chinese);
  // Hit-test the initial perspective before the user alters any camera setting.
  expect(_view(t).camera.perspective, isTrue);
  if (studio) await _press(t, 'crystal-tool-angle');
  final a = _target(t, 0) - _target(t, 1);
  final c = _target(t, 2) - _target(t, 1);
  final screenAngle =
      math.acos((a.dx * c.dx + a.dy * c.dy) / (a.distance * c.distance)) *
          180 /
          math.pi;
  expect((screenAngle - 120).abs(), greaterThan(15));
  for (final i in [0, 1, 2]) {
    await _tapPixel(t, _target(t, i), [for (var j = 0; j <= i; j++) j]);
    if (i == 1 && !studio) expect(find.textContaining('1.414 Å'), findsWidgets);
  }
  if (studio) {
    expect(find.text('A–B–C (°)   120'), findsWidgets);
    expect(t.widget<Text>(find.byKey(const Key('crystal-camera-status'))).data,
        '透视投影');
  } else {
    expect(find.textContaining('三点夹角'), findsWidgets);
    expect(find.textContaining('120.00°'), findsWidgets);
    if (!molecule) _checkBar(t);
  }
  await _save(t, '$scope-angle', percent);

  if (studio) {
    await _press(t, 'crystal-tool-dihedral');
    expect(_view(t).order, isEmpty);
    for (final i in [0, 1, 2]) {
      await _tapPixel(t, _target(t, i), [for (var j = 0; j <= i; j++) j]);
    }
  }
  await _tapPixel(t, _target(t, 3), [0, 1, 2, 3]);
  final signed = studio ? 'A–B–C–D (°)   70.528779' : '70.53°';
  expect(find.textContaining(signed), findsWidgets);
  if (studio) {
    await _save(t, 'crystal-dihedral', percent);
  } else {
    expect(find.textContaining('有向二面角'), findsWidgets);
    if (!molecule) _checkBar(t);
  }

  // A projection switch must not change the measured 3D path or its value.
  for (final perspective in [false, true, false]) {
    await _press(t, '$scope-perspective');
    expect(_view(t).camera.perspective, perspective);
    expect(_view(t).order, [0, 1, 2, 3]);
    expect(find.textContaining(signed), findsWidgets);
  }
  await _press(t, '$scope-reset');
  expect(_view(t).camera.perspective, isTrue);
  expect(_view(t).order, [0, 1, 2, 3]);
  expect(find.textContaining(signed), findsWidgets);
}

Future<void> _frontSite(WidgetTester t, String scope) async {
  await _press(t, '$scope-axis-2');
  expect(_view(t).camera.perspective, isFalse);
  // From +c, B is nearer than site 4 on the same ray. The viewer removes
  // an already-selected B. The studio starts a fresh path at B.
  await _tapPixel(t, t.getCenter(_canvas), scope == 'viewer' ? [0, 2, 3] : [1]);
}

Finder _fraction(WidgetTester t, String axis, String value) {
  final field = find.byKey(Key('quick-frac-$axis'));
  final input = find.descendant(of: field, matching: find.byType(EditableText));
  final edit = t.widget<EditableText>(input);
  expect(edit.controller.text, value);
  expect(t.widget<TextField>(field).decoration!.labelText, axis);
  final width = TextPainter.computeWidth(
      text: TextSpan(style: edit.style, text: value),
      textDirection: TextDirection.ltr,
      textScaler: MediaQuery.textScalerOf(t.element(input)));
  expect(width, lessThanOrEqualTo(t.getSize(input).width),
      reason: 'The $axis field must show all digits of $value');
  return field;
}

Future<void> _tapInspector(WidgetTester t, Finder target) async {
  await t.ensureVisible(target);
  await t.pumpAndSettle();
  await t.tap(target);
  await t.pumpAndSettle();
  expect(t.takeException(), isNull);
}

Future<void> _quickEditor(WidgetTester t, _Synthetic api) async {
  expect(find.text('分数坐标（无量纲）'), findsOneWidget);
  final x = _fraction(t, 'x', '0.75');
  final y = _fraction(t, 'y', '0.75');
  _fraction(t, 'z', '0.5');
  await t.ensureVisible(x);
  await t.pumpAndSettle();
  const precise = '-0.1234567890123456';
  await t.enterText(x, precise);
  await t.pumpAndSettle();
  _fraction(t, 'x', precise);
  expect(t.getRect(x).overlaps(t.getRect(y)), isFalse);
  await _tapInspector(t, find.text('移动'));
  expect(api.edits.single, containsPair('op', 'move'));
  expect(api.edits.single['index'], 3);
  expect(api.edits.single['x'], double.parse(precise));
  expect(api.edits.single['y'], .75);
  expect(api.edits.single['z'], .5);

  // A missing or non-finite coordinate must never be sent as zero.
  for (final bad in ['', 'NaN']) {
    await t.ensureVisible(x);
    await t.pumpAndSettle();
    await t.enterText(x, bad);
    await t.pumpAndSettle();
    await _tapInspector(t, find.text('加原子'));
    expect(api.edits, hasLength(1));
    expect(find.textContaining('请填写有效的 x 分数坐标'), findsWidgets);
    await t.pump(const Duration(seconds: 7));
    await t.pumpAndSettle();
  }
}

void _verify(_Json result) {
  expect(result['d12'], closeTo(math.sqrt2, 1e-10));
  expect(result['angle'], closeTo(120, 1e-10));
  expect(result['torsion'], closeTo(_torsion, 1e-10));
}

void main() {
  late final Future<void> fonts = _loadFonts();
  for (final percent in [100, 125, 150, 200]) {
    testWidgets(
        '3D at $percent% DPI · 120° angle and +70.528779° dihedral across four views',
        (t) async {
      await t.runAsync(() => fonts);
      expect(t.takeException(), isNull);
      addTearDown(t.view.resetPhysicalSize);
      addTearDown(t.view.resetDevicePixelRatio);
      t.view.devicePixelRatio = percent / 100;
      final session = _folder(images: false).createTempSync('crystal-dpi-');
      addTearDown(() {
        for (final name in ['desktop.lock', 'session.state']) {
          final file = File('${session.path}/$name');
          if (file.existsSync()) file.deleteSync();
        }
        session.deleteSync();
      });
      final api = _Synthetic(session.path);

      final document = CrystalDocument(
          api, const ToolWindowKey('crystal', 'p', 'a', 'model'), _owner, null);
      addTearDown(document.dispose);
      await document.open();
      expect(document.ready, isTrue, reason: document.error);
      final panel = CrystalPanel(document,
          english: false, busy: false, command: (_) {}, archive: () {});
      await _mount(
          t,
          Scaffold(
              body: StudioDock(
                  inspectorVisible: true,
                  child: Row(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Expanded(child: CrystalStudioView(panel)),
                      const VerticalDivider(width: 1),
                      SizedBox(
                          width: 318,
                          child: SingleChildScrollView(
                            primary: false,
                            padding: const EdgeInsets.all(12),
                            child: CrystalStudioInspector(
                                panel, const SizedBox.shrink()),
                          )),
                    ],
                  ))));
      await _measure(t, percent, 'crystal');
      expect(document.savedMetrics.single['A–B–C (°)'], closeTo(120, 1e-10));
      expect(document.metrics['A–B (Å)'], closeTo(math.sqrt2, 1e-10));
      expect(document.metrics['A–B–C (°)'], closeTo(120, 1e-10));
      expect(document.metrics['A–B–C–D (°)'], closeTo(_torsion, 1e-10));
      await _frontSite(t, 'crystal');

      final ruler = CrystalMeasure((url) async => measureSnapshot(_model, url));
      addTearDown(ruler.dispose);
      await _mount(
          t,
          Scaffold(
              body: CrystalViewer(
            tok: Tok.light,
            name: _file,
            model: _model,
            sites: _sites,
            measure: ruler,
            onPick: (i) => ruler.pick(i, _model),
            onClear: ruler.reset,
            exeDir: '',
          )),
          size: const Size(1200, 820));
      await _measure(t, percent, 'viewer');
      _verify(ruler.result!);
      await _frontSite(t, 'viewer');

      await _mount(
          t,
          Scaffold(
              body: Molecule3dDialog(
            tok: Tok.light,
            title: '合成坐标 A–B–C–D',
            geometry: StructGeometry(_model.atoms, _model.bonds),
          )),
          size: const Size(840, 640));
      await _measure(t, percent, 'molecule');

      await _mount(
          t, HomePage(tok: Tok.light, onSetTheme: (_) {}, service: api));
      final dynamic home = t.state(find.byType(HomePage));
      await home.importCif();
      await t.pumpAndSettle();
      await _measure(t, percent, 'quick');
      _verify(home.measureResult as _Json);
      expect(api.queries, [
        'i=0&j=1&view=$_id',
        'i=0&j=1&k=2&view=$_id',
        'i=0&j=1&k=2&l=3&view=$_id',
      ]);

      final poly = find.widgetWithText(StudioAction, '多面体');
      expect(t.widget<StudioAction>(poly).onPressed, isNull);
      await _quickEditor(t, api);
      api.includePolyhedra = true;
      await home.importCif();
      await t.pumpAndSettle();
      expect(t.widget<StudioAction>(poly).onPressed, isNotNull);
      await _tapInspector(t, poly);
      expect(_view(t).style, StructStyle.polyhedra);
      api.includePolyhedra = false;
      await home.importCif();
      await t.pumpAndSettle();
      expect(_view(t).style, StructStyle.ballStick);
      expect(t.widget<StudioAction>(poly).onPressed, isNull);
      expect(t.widget<StudioAction>(poly).selected, isFalse);
      await t.pumpWidget(const SizedBox.shrink());
      expect(t.takeException(), isNull);
    });
  }
}
