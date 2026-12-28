import 'dart:io';

import 'package:crystal_ui/main.dart' show HomePage;
import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/mol3d.dart';
import 'package:crystal_ui/ui/studio_controls.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

import 'crystal_panel_fixture.dart';
import 'research_home_test.dart' show BootApi;

typedef _Json = Map<String, dynamic>;
const _name = '铁 + 镁 & 配位 #7.cif';
const _source = 'synthetic/$_name';
final _initial = 'a' * 64;
final _edited = 'b' * 64;

class _StructureApi extends BootApi {
  _StructureApi(super.directory, this.hasPolys);
  final bool hasPolys;
  bool changed = false, redo = false;
  int reads = 0;
  final exports = <Uri>[];
  final previews = <Uri>[];
  final mutations = <(String, _Json)>[];
  String get view => changed ? _edited : _initial;

  // Positions 2 and 7 are Mg and Fe. Return the polyhedra in reverse order
  // so a list offset cannot double as a zero-based atom index.
  _Json get geometry {
    final xyz = <List<double>>[
      for (final x in [-2.0, 2.0]) ...[
        [x - .8, -.8, .5],
        [x == 2 && changed ? 2.25 : x, 0, 0],
        [x + .8, -.8, -.5],
        [x - .8, .8, -.5],
        [x + .8, .8, .5],
      ],
    ];
    final atoms = <_Json>[
      for (final (i, p) in xyz.indexed)
        {
          'index': i,
          'element': switch (i) { 1 => 'Mg', 6 => 'Fe', _ => 'O' },
          'label': switch (i) { 1 => 'M-alpha', 6 => 'F-beta', _ => 'O$i' },
          'x': p[0],
          'y': p[1],
          'z': p[2],
          'r': .2,
          'frac': [for (final v in p) .5 + v / 8],
          'occupancy': 1,
          'source_site': i + 1,
          'symmetry_op': 1,
        },
    ];
    return {
      'name': _name,
      'source_path': _source,
      'view_id': view,
      'can_undo': changed,
      'can_redo': redo,
      'cell': [8, 8, 8, 90, 90, 90],
      'cell_corners': [
        for (final x in [-4, 4])
          for (final y in [-4, 4])
            for (final z in [-4, 4]) [x, y, z],
      ],
      'atoms': atoms,
      'bonds': [
        if (hasPolys)
          for (final c in [1, 6])
            for (final shift in [-1, 1, 2, 3]) {'i': c, 'j': c + shift},
      ],
      'polys': [
        if (hasPolys)
          for (final c in [6, 1])
            {
              'element': atoms[c]['element'],
              'centre': c,
              'faces': [
                for (final offsets in const [
                  [-1, 1, 2],
                  [-1, 2, 3],
                  [-1, 3, 1],
                  [1, 3, 2]
                ])
                  [for (final offset in offsets) xyz[c + offset]],
              ],
            },
      ],
    };
  }

  @override
  Future<dynamic> getJson(String path) async {
    final uri = Uri.parse(path);
    switch (uri.path) {
      case '/api/cif':
        return <String, dynamic>{
          'selected': false,
          'name': 'first-default.cif',
          'path': 'defaults/first-default.cif',
        };
      case '/api/pick':
        if (uri.queryParameters['kind'] == 'cif') {
          return <String, dynamic>{
            'paths': [_source]
          };
        }
      case '/api/structure/geometry':
        reads++;
        return geometry;
      case '/api/structure/pick':
        return geometry['atoms'][int.parse(uri.queryParameters['index']!)];
      case '/api/structure/panels':
        if (uri.queryParameters['preview'] == '1') {
          previews.add(uri);
        } else {
          expect(uri.queryParameters['review_sha256'], reviewHash);
          exports.add(uri);
        }
        return panelReply(uri);
      case '/api/structure/figure':
      case '/api/structure/anim':
      case '/api/structure/export':
        exports.add(uri);
        return <String, dynamic>{
          'path': 'synthetic-result',
          'saved': 'synthetic-result'
        };
    }
    return super.getJson(path);
  }

  @override
  Future<dynamic> postJson(String path, _Json body) async {
    if (path == '/api/cif') {
      return <String, dynamic>{'name': _name, 'path': _source};
    }
    if (path.endsWith('/identity')) return <String, dynamic>{};
    if (const {
      '/api/structure/edit',
      '/api/structure/undo',
      '/api/structure/redo'
    }.contains(path)) {
      mutations.add((path, {...body}));
      redo = path.endsWith('/undo');
      changed = !redo;
      return <String, dynamic>{'view_id': view};
    }
    return super.postJson(path, body);
  }
}

final _canvas = find.byType(Struct3View);
final _figure = find.byKey(const Key('quick-bar-quick.figure'));
final _cif = find.byKey(const Key('quick-bar-quick.export.cif'));
final _dialog = find.byType(AlertDialog);
final _query = find.descendant(of: _dialog, matching: find.byType(TextField));
Finder _action(String caption) =>
    find.byWidgetPredicate((w) => w is StudioAction && w.caption == caption,
        description: caption);
final _panels = _action('配位对照 A/B');
final _confirm = find.byKey(const Key('coordination-save'));
final _cancel = find.byKey(const Key('coordination-cancel'));
final _animation = _action('旋转图');

Future<void> _tap(WidgetTester t, Finder button) async {
  expect(button, findsOneWidget);
  await t.ensureVisible(button);
  await t.pumpAndSettle();
  await t.tap(button);
  await t.pumpAndSettle();
  expect(t.takeException(), isNull);
}

Future<void> _directoryCommand(WidgetTester t, String query, String id) async {
  await t.sendKeyDownEvent(LogicalKeyboardKey.controlLeft);
  await t.sendKeyEvent(LogicalKeyboardKey.keyK);
  await t.sendKeyUpEvent(LogicalKeyboardKey.controlLeft);
  await t.pumpAndSettle();
  await t.enterText(find.byKey(const Key('directory-search')), query);
  await t.pumpAndSettle();
  await _tap(t, find.byKey(Key('cmd-$id')));
}

Future<_StructureApi> _open(WidgetTester t,
    {bool hasPolys = true, bool throughDirectory = false}) async {
  await t.binding.setSurfaceSize(const Size(1520, 930));
  addTearDown(() => t.binding.setSurfaceSize(null));
  final folder = Directory('build').createTempSync('quick-export-');
  addTearDown(() {
    for (final name in ['desktop.lock', 'session.state']) {
      final file = File('${folder.path}/$name');
      if (file.existsSync()) file.deleteSync();
    }
    folder.deleteSync();
  });
  final api = _StructureApi(folder.path, hasPolys);
  await t.pumpWidget(MaterialApp(
    theme: buildTheme(Tok.light, Brightness.light),
    home: HomePage(tok: Tok.light, onSetTheme: (_) {}, service: api),
  ));
  await t.pumpAndSettle();
  final dynamic home = t.state(find.byType(HomePage));
  if (throughDirectory) {
    await _directoryCommand(t, '结构页', 'structure');
    expect(api.reads, 0);
    expect(find.textContaining('first-default.cif'), findsNothing);
    expect(find.text('未导入 CIF'), findsOneWidget);
    expect(_canvas, findsNothing);
    expect(_panels, findsNothing);
    expect(t.widget<StudioAction>(_figure).onPressed, isNull);
    await _tap(t, find.byKey(const Key('quick-import-cif')));
  } else {
    await home.importCif();
    await t.pumpAndSettle();
  }
  expect(api.reads, 1);
  expect(t.widget<Struct3View>(_canvas).geometry.viewId, _initial);
  return api;
}

Future<void> _pick(WidgetTester t, int index) async {
  final view = t.widget<Struct3View>(_canvas);
  final box = t.getRect(_canvas);
  final points = projectGeometry(
      view.geometry, view.camera, box.width, box.height,
      radiusScale: view.style.radiusScale);
  final site = points.singleWhere((a) => a.index == index);
  await t.tapAt(box.topLeft + Offset(site.x, site.y));
  await t.pumpAndSettle();
  expect(t.widget<Struct3View>(_canvas).order, [index]);
}

void _identity(Map<String, dynamic> values, String view) {
  expect(values['expected_cif'], _source);
  expect(values['view'], view);
}

void _checkPanel(Uri request, int index, String element, String view) {
  expect(request.path, '/api/structure/panels');
  final q = request.queryParameters;
  _identity(q, view);
  expect(q['centre'], '$index');
  expect(q['element'], element);
  expect(q['context'], 'cell');
  expect(q['cols'], '2');
  expect(q.containsKey('perspective'), isFalse);
}

void main() {
  testWidgets('Quick atom table and axial views preserve edit identity and leave the source untouched', (t) async {
    final api = await _open(t, throughDirectory: true);
    expect(t.widget<Struct3View>(_canvas).camera.perspective, isTrue);
    await _tap(t, find.byKey(const Key('quick-site-table')));
    await t.enterText(find.byKey(const Key('crystal-row-filter')), 'F-beta');
    await t.pumpAndSettle();
    expect(find.byKey(const Key('crystal-row-1')), findsNothing);
    expect(find.byKey(const Key('crystal-row-6')), findsOneWidget);
    // F-beta is 2 Å from the display centre but 6 Å from the cell origin.
    final row = find.byKey(const Key('crystal-row-6'));
    expect(find.descendant(of: row, matching: find.text('6')), findsOneWidget);
    await _tap(t, find.descendant(of: row, matching: find.text('F-beta')));
    await _tap(t, find.byKey(const Key('crystal-row-close')));
    final toggle = find.byKey(const Key('quick-perspective'));
    await _tap(t, toggle);
    expect(t.widget<Struct3View>(_canvas).camera.perspective, isFalse);
    await _tap(t, toggle);
    for (var i = 0; i < 3; i++) {
      expect(t.widget<Struct3View>(_canvas).camera.perspective, isTrue);
      await _tap(t, find.byKey(Key('quick-axis-$i')));
      final view = t.widget<Struct3View>(_canvas);
      final normal = Projection3(view.geometry, view.camera, 540, 430)
          .rotate(view.geometry.cell!.vector(i));
      expect(normal[0], closeTo(0,1e-8));
      expect(normal[1], closeTo(0,1e-8));
      expect(normal[2], closeTo(8,1e-8));
      expect(view.camera.perspective, isFalse);
      expect(view.order, [6]);
      await _tap(t, find.byKey(const Key('quick-reset')));
      final reset = t.widget<Struct3View>(_canvas);
      expect(reset.camera.perspective, isTrue);
      expect([reset.camera.yaw, reset.camera.pitch, reset.camera.roll], [.6, .35, 0]);
      expect(reset.order, [6]);
    }
    expect(t.widget<TextField>(find.byKey(const Key('quick-element'))).controller!.text, 'Fe');
    expect(api.reads, 1);
    expect(api.mutations, isEmpty);
    expect(api.exports, isEmpty);
    await t.pumpWidget(const SizedBox());
  });

  testWidgets(
      'Quick snapshot blocks an empty viewport before the picker, then saves after reset',
      (t) async {
    final api = await _open(t, throughDirectory: true);
    final file = File.fromUri(Directory(api.directory).absolute.uri.resolve('view.png'));
    const channel = MethodChannel('crystal/workspace');
    final messenger = t.binding.defaultBinaryMessenger;
    var pickers = 0;
    messenger.setMockMethodCallHandler(channel, (call) async {
      if (call.method != 'saveView') return null;
      pickers++;
      return Platform.isWindows ? file.path : null;
    });
    addTearDown(() {
      messenger.setMockMethodCallHandler(channel, null);
      if (file.existsSync()) file.deleteSync();
    });

    await _tap(t, find.byKey(const Key('quick-pan')));
    final box = t.getRect(_canvas);
    await t.dragFrom(box.centerLeft + const Offset(20, 0), Offset(box.width - 40, 0));
    await t.pumpAndSettle();
    final restore = find.byKey(const Key('restore-structure-view'));
    expect(restore.hitTestable(), findsOneWidget);
    await _directoryCommand(t, '另存当前视角', 'quick.snapshot');
    expect(find.textContaining('请先复位或平移，使原子回到画面内。'), findsWidgets);
    expect(restore.hitTestable(), findsOneWidget);
    expect(pickers, 0);
    expect(file.existsSync(), isFalse);

    await _tap(t, restore);
    expect(restore, findsNothing);
    expect(t.widget<Struct3View>(_canvas).camera.perspective, isTrue);
    await _directoryCommand(t, '另存当前视角', 'quick.snapshot');
    // Encoding the actual repaint boundary and writing from an isolate use
    // engine time. Wait for the visible receipt without calling the exporter.
    final receipt = find.textContaining(Platform.isWindows ? '当前视角已保存' : '已取消导出');
    for (var attempt = 0; attempt < 200 && receipt.evaluate().isEmpty; attempt++) {
      await t.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 25)));
      await t.pump();
    }
    await t.pumpAndSettle();
    expect(t.takeException(), isNull);
    expect(pickers, 1);
    expect(receipt, findsWidgets);
    if (Platform.isWindows) {
      final png = ByteData.sublistView(file.readAsBytesSync());
      expect(png.getUint32(0), 0x89504e47);
      expect([png.getUint32(16), png.getUint32(20)], contains(2400));
    } else {
      expect(file.existsSync(), isFalse);
    }
    expect(api.reads, 1);
    expect(api.exports, isEmpty);
    await t.pumpWidget(const SizedBox());
  });

  testWidgets(
      'Ignore unselected default CIF and filter centres by label or displayed number',
      (t) async {
    final api = await _open(t, throughDirectory: true);
    final mg = find.text('Mg #2 · M-alpha');
    final fe = find.text('Fe #7 · F-beta');
    await _tap(t, _panels);
    expect(mg, findsOneWidget);
    expect(fe, findsOneWidget);
    await t.enterText(_query, 'Si');
    await t.pumpAndSettle();
    expect(find.text('未找到配位中心'), findsOneWidget);
    await _tap(t, find.descendant(of: _dialog, matching: find.text('取消')));
    expect(api.exports, isEmpty);
    expect(_dialog, findsNothing);

    await _tap(t, _panels);
    await t.enterText(_query, '  M-ALPHA  ');
    await t.pumpAndSettle();
    expect(fe, findsNothing);
    await _tap(t, mg);
    _checkPanel(api.previews.single, 1, 'Mg', _initial);
    expect(api.exports, isEmpty);
    await _tap(t, _confirm);
    _checkPanel(api.exports.single, 1, 'Mg', _initial);

    await _tap(t, _panels);
    await t.enterText(_query, '#7');
    await t.pumpAndSettle();
    expect(mg, findsNothing);
    expect(fe, findsOneWidget);
    await t.testTextInput.receiveAction(TextInputAction.done);
    await t.pumpAndSettle();
    expect(_dialog, findsNothing);
    _checkPanel(api.previews.last, 6, 'Fe', _initial);
    await _tap(t, _confirm);
    expect(api.exports, hasLength(2));
    _checkPanel(api.exports.last, 6, 'Fe', _initial);
    await t.pumpWidget(const SizedBox());
  });

  testWidgets(
      'One selected centre opens proof, switching to standard pose requires the new review',
      (t) async {
    final api = await _open(t);
    await _pick(t, 6);
    await _tap(t, _panels);
    expect(_dialog, findsNothing);
    _checkPanel(api.previews.single, 6, 'Fe', _initial);
    expect(api.exports, isEmpty);
    await _tap(t, _cancel);
    expect(api.exports, isEmpty);
    await _tap(t, _panels);
    await _tap(t, find.byKey(const Key('coordination-direction')));
    await _tap(t, find.text('预设斜视').last);
    expect(api.previews.last.queryParameters['yaw'], '24');
    expect(api.previews.last.queryParameters['pitch'], '16');
    expect(api.previews.last.queryParameters['roll'], '0');
    await _tap(t, _confirm);
    expect(api.exports.single.queryParameters['yaw'], '24');
    _checkPanel(api.exports.single, 6, 'Fe', _initial);
    await _tap(t, _figure);
    await _tap(t, _animation);
    expect(api.exports.map((u) => u.path), [
      '/api/structure/panels',
      '/api/structure/figure',
      '/api/structure/anim'
    ]);
    for (final request in api.exports) {
      _identity(request.queryParameters, _initial);
    }
    expect(t.widget<Struct3View>(_canvas).order, [6]);
    await t.pumpWidget(const SizedBox());
  });

  testWidgets(
      'No polyhedra disables plot commands with a reason but keeps CIF and HTML available',
      (t) async {
    final api = await _open(t, hasPolys: false);
    for (final button in [_figure, _panels, _animation, _action('多面体')]) {
      final action = t.widget<StudioAction>(button);
      expect(action.onPressed, isNull, reason: action.caption);
      expect(action.tip, contains('没有配位多面体'), reason: action.caption);
    }
    expect(api.exports, isEmpty);
    await _tap(t, _cif);
    await _tap(t, _action('导出 3D HTML'));
    expect(api.exports.map((u) => u.queryParameters['fmt']), ['cif', 'html']);
    for (final request in api.exports) {
      expect(request.path, '/api/structure/export');
      _identity(request.queryParameters, _initial);
    }
    await t.pumpWidget(const SizedBox());
  });

  testWidgets(
      'Move, undo and redo target the visible revision and refresh edit availability',
      (t) async {
    final api = await _open(t);
    final undo = _action('撤销'), redo = _action('重做');
    void check(String view, {required bool canUndo, required bool canRedo}) {
      expect(t.widget<Struct3View>(_canvas).geometry.viewId, view);
      expect(t.widget<StudioAction>(undo).onPressed != null, canUndo);
      expect(t.widget<StudioAction>(redo).onPressed != null, canRedo);
    }

    check(_initial, canUndo: false, canRedo: false);
    await _pick(t, 6);
    final field = find.byKey(const Key('quick-frac-x'));
    await t.ensureVisible(field);
    await t.pumpAndSettle();
    await t.enterText(field, '0.78125');
    await t.pumpAndSettle();
    await _tap(t, find.text('移动'));
    check(_edited, canUndo: true, canRedo: false);
    final move = api.mutations.single.$2;
    expect(move['op'], 'move');
    expect(move['index'], 6);
    expect(move['x'], .78125);
    expect(t.widget<Struct3View>(_canvas).order, isEmpty);
    await _tap(t, undo);
    check(_initial, canUndo: false, canRedo: true);
    await _tap(t, redo);
    check(_edited, canUndo: true, canRedo: false);
    expect(api.reads, 4);
    expect(api.mutations.map((e) => e.$1),
        ['/api/structure/edit', '/api/structure/undo', '/api/structure/redo']);
    for (final (i, mutation) in api.mutations.indexed) {
      _identity(mutation.$2, i == 1 ? _edited : _initial);
      expect(mutation.$2['geometry_only'], isTrue);
    }
    await _pick(t, 6);
    await _tap(t, _panels);
    _checkPanel(api.previews.single, 6, 'Fe', _edited);
    await _tap(t, _confirm);
    _checkPanel(api.exports.single, 6, 'Fe', _edited);
    await t.pumpWidget(const SizedBox());
  });
}
