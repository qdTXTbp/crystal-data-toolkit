import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/crystal_atom_table.dart';
import 'package:crystal_ui/ui/crystal_studio_session.dart';
import 'package:crystal_ui/ui/crystal_studio_view.dart';
import 'package:crystal_ui/ui/crystal_sync.dart';
import 'package:crystal_ui/ui/mol3d.dart';
import 'package:crystal_ui/ui/projects.dart';
import 'package:crystal_ui/ui/studio_hub.dart';
import 'package:crystal_ui/ui/tool_session.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'crystal_camera_test.dart' show sample;

typedef Json = Map<String, dynamic>;

Json _asset([String id = 'a']) => {
      'id': id,
      'kind': 'structure',
      'name': '$id.cif',
      'sha256': id * 64,
      'suffix': '.cif',
      'metadata': {
        'sites': 4,
        'warnings': [],
        'cell': [4, 4, 4, 90, 90, 90],
        'space_group': 'P 1',
        'conditions': {}
      }
    };
const _options = {
  'reps': [1, 1, 1],
  'offset': 0.0,
  'thickness': null,
  'hkl': [0, 0, 1]
};
const _state = {
  'camera': {'yaw': .6, 'pitch': .35, 'zoom': 1.0, 'pan_x': 0.0, 'pan_y': 0.0},
  'mode': 'space',
  'tool': 'select',
  'picks': [],
  'paths': [],
  'style': 'ballStick',
  'cell': true,
  'axes': true,
  'bonds': true
};
const _points = [
  [1, 3, 1],
  [1, 1, 1],
  [3, 1, 1],
  [3, 3, 3]
];
Json _geometry(String view, int reps) => {
      'view_id': view,
      'cell': [4, 4, 4, 90, 90, 90],
      'cell_corners': [
        for (final a in [0, reps])
          for (final b in [0, 1])
            for (final c in [0, 1]) [a * 4, b * 4, c * 4],
      ],
      'atoms': [
        for (var i = 0; i < reps; i++)
          for (final (j, v) in _points.indexed)
            {
              'index': i * 4 + j,
              'element': j == 0 ? 'Si' : 'O',
              'label': j == 0 ? 'Si1' : 'O$j',
              'source_site': j + 1,
              'symmetry_op': 1,
              'shift': [i, 0, 0],
              'x': v[0] + 4 * i,
              'y': v[1],
              'z': v[2],
              'depth': v[2] - 2,
              'frac': [v[0] / 4 + i, v[1] / 4, v[2] / 4],
              'source_values': [for (final n in v) n / 4, 1],
              'occupancy': 1,
              'r': .33,
              'color': j == 0 ? '#829AB2' : '#C74443',
            }
      ],
      'bonds': [
        {'i': 0, 'j': 1, 'd': 2},
        {'i': 1, 'j': 2, 'd': 2}
      ],
      'polys': [
        {
          'centre': 0,
          'neighbours': [1, 2, 3],
          'cn': 3,
          'element': 'Si',
          'faces': [_points.skip(1).toList()]
        }
      ],
      'summary': {
        'space_group': 'P 1',
        'it_number': 1,
        'independent': 4,
        'cell_volume': 64,
        'operations': ['x, y, z'],
        'cell_raw': ['4', '4', '4', '90', '90', '90'],
        'warnings': [],
        'issues': ['partial'],
        'missing': 0,
        'invalid': 0,
        'mixed': 0,
        'partial': 1,
        'positions': 4 * reps,
        'counts': {'Si': reps, 'O': 3 * reps},
        'chemistry': {'Si': reps, 'O': 3 * reps},
        'max_occupancy': 1,
        'd_spacing': 4,
        'axes': [
          [1, 0, 0],
          [0, 1, 0],
          [0, 0, 1]
        ]
      }
    };

Json _metrics(List picks) => {
      if (picks.length > 1) 'A–B (Å)': 2.0,
      if (picks.length > 2) ...{'B–C (Å)': 2.0, 'A–B–C (°)': 90.0},
      if (picks.length > 3) 'A–B–C–D (°)': -45.0,
    };

class _Api extends Api {
  _Api() : super('http://localhost');
  final calls = <Json>[], records = <Json>[];
  final files = [_asset(), _asset('b')];
  bool wrong = false, fail = false;
  Json? readState;
  final previews = <Uri>[];
  @override
  Future<Uint8List> getBytes(String path) async {
    previews.add(Uri.parse(path));
    return base64Decode(
        'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=');
  }
  Completer<void>? delay;
  @override
  Future<dynamic> getJson(String path) async {
    if (path.endsWith('/projects'))
      return {
        'projects': [
          {'id': 'p', 'name': 'Minerals'}
        ]
      };
    if (path.contains('/result?'))
      return records.firstWhere(
          (r) => r['id'] == Uri.parse(path).queryParameters['result']);
    return <String, dynamic>{
      'id': 'p',
      'name': 'Minerals',
      'assets': files,
      'results': records
    };
  }

  @override
  Future<dynamic> postJson(String path, Json body) async {
    if (path != CrystalDocument.endpoint) return <String, dynamic>{};
    final b = jsonDecode(jsonEncode(body)) as Json;
    calls.add(b);
    final owner = {
      for (final key in [
        'project',
        'asset',
        'sha256',
        'result',
        'output_sha256'
      ])
        key: b[key]
    };
    if (wrong) owner['project'] = 'other';
    final previous = records.where((r) => r['id'] == b['result']).firstOrNull;
    final options = b['options'] ?? previous?['options'] ?? _options;
    final n = options['reps'][0];
    final view = (n == 1 ? '1' : '2') * 64;
    if (b['view_id'] != null && b['view_id'] != view)
      throw ApiError('Stale view');
    switch (b['action']) {
      case 'read':
        final state = readState ??
            b['state'] ??
            previous?['data']['section']['studio']['state'] ??
            _state;
        return {
          ...owner,
          'view_id': view,
          'geometry': _geometry(view, n),
          'options': options,
          'state': state,
          'metrics': _metrics(state['picks']),
          'saved_metrics': [for (final path in state['paths']) _metrics(path)]
        };
      case 'measure':
        final hold = delay;
        if (hold != null) {
          delay = null;
          await hold.future;
        }
        if (fail) throw ApiError('Coincident sites');
        return {...owner, 'view_id': view, 'metrics': _metrics(b['picks'])};
      case 'archive':
        final k = records.length + 1;
        final result = <String, dynamic>{
          ...owner,
          'id': 'r$k',
          'operation': 'section',
          'options': options,
          'created': '2026-10-01',
          'params': {
            'studio': b['state'],
            'provenance': {
              'version': k,
              'request_id': b['request_id'],
              'inputs': [
                {'name': 'a.cif', 'id': b['asset']}
              ],
              'output_sha256': 'e' * 64
            }
          },
          'data': {
            'summary': 'saved',
            'rows': [],
            'section': {
              'studio': {'view_id': view, 'source': owner, 'state': b['state']}
            }
          }
        };
        records.add(result);
        return result;
      default:
        throw StateError('Unexpected action');
    }
  }
}

Future<void> _drain() async => Future<void>.delayed(Duration.zero);
Future<void> _tap(WidgetTester t, String key) async {
  final f = find.byKey(ValueKey(key));
  expect(f, findsOneWidget, reason: key);
  await t.ensureVisible(f);
  await t.pumpAndSettle();
  await t.tap(f);
  await t.pumpAndSettle();
}

Future<void> _mount(WidgetTester t, CrystalDocument d, Size size,
    {bool en = false}) async {
  final p = CrystalPanel(d,
      english: en, busy: false, command: (_) {}, archive: () {});
  await t.binding.setSurfaceSize(size);
  await t.pumpWidget(MaterialApp(
      theme: buildTheme(
          en ? Tok.dark : Tok.light, en ? Brightness.dark : Brightness.light),
      home: Scaffold(
          body: Row(children: [
        Expanded(child: CrystalStudioView(p)),
        if (size.width > 800)
          SizedBox(
              width: 295,
              child: SingleChildScrollView(
                  child: CrystalStudioInspector(p, const SizedBox.shrink()))),
      ]))));
  await t.pumpAndSettle();
}

Future<void> _canvasPick(WidgetTester t, CrystalDocument d, int index) async {
  final finder = find.byType(Struct3View);
  final size = t.getSize(finder);
  final atom = projectGeometry(
          d.visible, d.displayCamera, size.width, size.height,
          radiusScale: d.style.radiusScale)
      .singleWhere((a) => a.index == index);
  await t.tapAt(t.getTopLeft(finder) + Offset(atom.x, atom.y));
  await t.pumpAndSettle();
}

void main() {
  testWidgets('5.3 canvas, object list and results locate the same table rows',
      (t) async {
    final api = _Api();
    final sessions = CrystalStudioSessions(api, () => null);
    addTearDown(api.close);
    addTearDown(sessions.dispose);
    addTearDown(() => t.binding.setSurfaceSize(null));
    final d = sessions.obtain('p', _asset(), null);
    await _mount(t, d, const Size(1410, 740));
    final canvas = find.byType(Struct3View);
    Offset point(int i) {
      final bounds = t.getRect(canvas);
      final frame = Projection3(d.visible, d.displayCamera,
          bounds.width, bounds.height, radiusScale: d.style.radiusScale);
      final a = d.visible.pointAt(i);
      return bounds.topLeft + frame.screen(frame.rotate([a.x, a.y, a.z]));
    }

    await _tap(t, 'crystal-axis-2');
    await t.tapAt((point(0) + point(1)) / 2);
    await t.pumpAndSettle();
    expect(d.objectKind, 'bond');
    expect(d.objectIndex, 0);
    expect(d.highlighted, {0, 1});
    expect(find.byKey(const Key('crystal-bond-0')).hitTestable(), findsOneWidget);
    await _tap(t, 'crystal-mode-atoms');
    expect(t.widget<CrystalAtomTable>(find.byType(CrystalAtomTable)).highlighted,
        {0, 1});
    await _tap(t, 'crystal-mode-space');
    d.chooseStyle(StructStyle.polyhedra);
    await t.pumpAndSettle();
    await t.tapAt((point(1) + point(2) + point(3)) / 3);
    await t.pumpAndSettle();
    expect(d.objectKind, 'poly');
    expect(d.highlighted, {0, 1, 2, 3});
    expect(find.byKey(const Key('crystal-poly-0')).hitTestable(), findsOneWidget);
    expect(d.dirty, isFalse);
    expect(d.picks, isEmpty);
    await _tap(t, 'crystal-tool-distance');
    await _canvasPick(t, d, 0);
    await _canvasPick(t, d, 1);
    final reads = api.calls.length;
    await _tap(t, 'crystal-locate-measurement');
    expect(d.mode, 'atoms');
    expect(d.highlighted, {1});
    await _tap(t, 'crystal-locate-site-0');
    expect(d.highlighted, {0});
    expect(d.picks, [0, 1]);
    expect(d.metrics['A–B (Å)'], 2);
    expect(api.calls, hasLength(reads));
    await _tap(t, 'crystal-mode-projection');
    expect(t.widget<Struct3View>(canvas).order, [0, 1]);
    expect(t.takeException(), isNull);
    await t.pumpWidget(const SizedBox.shrink());
  });

  testWidgets('5.3 long supercell follows the original site number in both lists',
      (t) async {
    final api = _Api();
    final sessions = CrystalStudioSessions(api, () => null);
    addTearDown(api.close);
    addTearDown(sessions.dispose);
    addTearDown(() => t.binding.setSurfaceSize(null));
    final d = sessions.obtain('p', _asset(), null);
    await _mount(t, d, const Size(1410, 740));
    await d.apply({..._options, 'reps': [20, 1, 1]}, nextMode: 'space');
    d.pick(79);
    await t.pumpAndSettle();
    expect(find.byKey(const Key('crystal-site-79')).hitTestable(), findsOneWidget);
    expect(d.imageLabel(79), 'O3 #80 [19 0 0]');
    await _tap(t, 'crystal-mode-atoms');
    expect(find.byKey(const Key('crystal-row-79')).hitTestable(), findsOneWidget);
    await _tap(t, 'crystal-row-77');
    await _tap(t, 'crystal-mode-space');
    expect(find.byKey(const Key('crystal-site-77')).hitTestable(), findsOneWidget);
    expect(t.widget<Struct3View>(find.byType(Struct3View)).selected, {77});
    await _tap(t, 'crystal-category-poly');
    d.drag(3, -1, 450, 290);
    await t.pumpAndSettle();
    expect(find.byKey(const Key('crystal-poly-0')).hitTestable(), findsOneWidget);
    expect(t.takeException(), isNull);
    await t.pumpWidget(const SizedBox.shrink());
  });

  testWidgets('5.3 view navigation and ordinary focus do not create a scientific draft',
      (t) async {
    final api = _Api();
    final root = Directory('build').createTempSync('crystal-view-');
    final sessions = CrystalStudioSessions(api, () => root);
    final d = sessions.obtain('p', _asset(), null);
    final file = ToolDraftFile(root, d.key).file;
    addTearDown(() {
      sessions.dispose();
      api.close();
      for (final f in [file, File('${file.path}.lock')]) {
        if (f.existsSync()) f.deleteSync();
      }
      root.deleteSync();
    });
    addTearDown(() => t.binding.setSurfaceSize(null));
    await _mount(t, d, const Size(1410, 740));
    await _tap(t, 'crystal-mode-atoms');
    await _tap(t, 'crystal-row-0');
    await _tap(t, 'crystal-mode-space');
    await t.drag(find.byType(Struct3View), const Offset(44, 15));
    await _tap(t, 'crystal-axis-1');
    d.setPerspective(true);
    d.zoom(10);
    d.toggleTree();
    d.undoPick();
    expect(d.canRedoPoint, isTrue);
    d.redoPick();
    expect(d.picks,[0]);
    d.undoPick();
    await t.pump(const Duration(seconds: 2));
    sessions.flush();
    expect(d.dirty, isFalse);
    expect(file.existsSync(), isFalse);
    d.chooseTool('distance');
    d.pick(0);
    d.pick(1);
    await t.pumpAndSettle();
    sessions.flush();
    expect(file.existsSync(), isTrue);
    final frozen = file.readAsBytesSync();
    d.changeMode('projection');
    d.changeMode('space');
    d.along(1);
    d.reset();
    await t.pump(const Duration(seconds: 2));
    sessions.flush();
    expect(file.readAsBytesSync(), frozen);
    expect(d.picks,[0,1]);
    d.undoPick();
    d.undoPick();
    await t.pump(const Duration(seconds: 2));
    sessions.flush();
    expect(d.dirty, isFalse);
    expect(file.existsSync(), isFalse);
    d.redoPick();
    d.redoPick();
    await t.pumpAndSettle();
    expect(d.picks, [0, 1]);
    d.pin();
    d.pick(2);
    d.undoPick();
    sessions.flush();
    expect(d.dirty, isTrue, reason: 'A pinned measurement remains');
    expect(file.existsSync(), isTrue);
    expect(d.paths.single, [0, 1]);
    await t.pumpWidget(const SizedBox.shrink());
  });

  testWidgets(
      'drag invalidates only the camera while retaining the exact projection and pick order',
      (t) async {
    final api = _Api();
    final sessions = CrystalStudioSessions(api, () => null);
    addTearDown(api.close);
    addTearDown(sessions.dispose);
    addTearDown(() => t.binding.setSurfaceSize(null));
    final d = sessions.obtain('p', _asset(), null);
    await _mount(t, d, const Size(1200, 720));
    final finder = find.byType(Struct3View);
    final painters =
        find.descendant(of: finder, matching: find.byType(CustomPaint));
    CustomPainter painter() => t.widget<CustomPaint>(painters.first).painter!;
    final start = painter();
    var documents = 0, cameras = 0;
    d.addListener(() => documents++);
    d.motion.addListener(() => cameras++);
    final requests = api.calls.length;
    for (int i = 0; i < 8; i++) {
      d.drag(3, 2, 600, 380);
      await t.pump();
    }
    expect(documents, 1);
    expect(cameras, 8);
    expect(api.calls.length, requests);
    final seen = painter();
    expect(seen.shouldRepaint(start), isTrue);
    final frozen = (seen as dynamic).cam as Camera3;
    expect(frozen.yaw, closeTo(.84, 1e-10));
    expect(frozen.pitch, closeTo(.51, 1e-10));
    d.toggleTree();
    d.toggleTree();
    await t.pumpAndSettle();
    expect(painter().shouldRepaint(seen), isFalse);
    d.zoom(-1);
    await t.pumpAndSettle();
    expect(frozen.zoom, 1);
    expect(painter().shouldRepaint(seen), isTrue);
    await _canvasPick(t, d, 1);
    expect(d.picks, [1]);
    expect(t.takeException(), isNull);
  });

  test(
      'One document per input and version. No camera HTTP and no stale measurements.',
      () async {
    final api = _Api();
    final sessions = CrystalStudioSessions(api, () => null);
    addTearDown(api.close);
    addTearDown(sessions.dispose);
    final a = sessions.obtain('p', _asset(), null),
        b = sessions.obtain('p', _asset('b'), null);
    expect(identical(a, sessions.obtain('p', _asset(), null)), isTrue);
    await _drain();
    expect(a.ready, isTrue, reason: a.error);
    final hold = Completer<void>();
    api.delay = hold;
    a.chooseTool('dihedral');
    a.pick(0);
    a.pick(1);
    a.pick(2);
    await _drain();
    expect(a.metrics['A–B–C (°)'], 90);
    hold.complete();
    await _drain();
    expect(a.picks, [0, 1, 2]);
    expect(a.metrics['A–B–C (°)'], 90);
    expect(b.picks, isEmpty);
    final count = api.calls.length;
    for (var i = 0; i < 80; i++) {
      a.drag(11, 12, 480, 590);
      a.zoom(-1);
    }
    expect(a.camera.yaw.abs(), lessThan(6.29));
    expect(a.camera.zoom, 6);
    a.chooseTool('pan');
    a.drag(25, -40, 250, 200);
    expect(a.camera.panX, closeTo(.1, 1e-6));
    expect(a.camera.panY, closeTo(-.2, 1e-6));
    expect(api.calls.length, count);
    a.along(1);
    expect(a.camera.panX, 0);
    expect(a.camera.zoom, 1);
    a.chooseTool('dihedral');
    api.fail = true;
    a.pick(3);
    await _drain();
    expect(a.canArchive, isFalse);
    expect(a.measureError, isNotNull);
    api.fail = false;
    a.undoPick();
    await _drain();
    expect(a.canArchive, isTrue);
    expect(a.measureError, isNull);
    a.pin();
    expect(a.paths, [
      [0, 1, 2]
    ]);
    a.pick(3);
    a.undoPick();
    expect(a.paths, hasLength(1));
    a.recall(0);
    expect(a.metrics['A–B–C (°)'], 90);
    final saved = await a.archive();
    expect(saved, isNotNull, reason: a.error);
    final history = sessions.obtain('p', _asset(), saved);
    await _drain();
    expect(history.picks, [0, 1, 2]);
    expect(history.canArchive, isFalse);
    history.clearPicks();
    expect(history.canArchive, isTrue);
    expect(a.picks, [0, 1, 2]);
    expect(saved?['params']['studio']['picks'], [0, 1, 2]);
    expect(b.dirty, isFalse);
  });

  test('Paused measurement survives a draft, an archive and resuming the same tool',
      () async {
    final api = _Api();
    addTearDown(api.close);
    final root = Directory('build').createTempSync('crystal-paused-');
    final first = CrystalStudioSessions(api, () => root);
    final a = first.obtain('p', _asset(), null);
    final draft = ToolDraftFile(root, a.key).file;
    addTearDown(() {
      for (final f in [draft, File('${draft.path}.lock')]) {
        if (f.existsSync()) f.deleteSync();
      }
      root.deleteSync();
    });
    await _drain();
    a.chooseTool('dihedral');
    a.pick(0);
    a.pick(1);
    await _drain();
    expect(a.state.containsKey('paused_tool'), isFalse);
    a.chooseTool('pan');
    a.drag(20, 0, 200, 200);
    expect(a.state['paused_tool'], 'dihedral');
    first.dispose();

    final second = CrystalStudioSessions(api, () => root);
    addTearDown(second.dispose);
    final b = second.obtain('p', _asset(), null);
    await _drain();
    expect(b.hasDraft, isTrue);
    await b.recover();
    expect(b.tool, 'pan');
    expect(b.camera.panX, closeTo(.1, 1e-9));
    expect(b.pausedTool, 'dihedral');
    expect(b.startsNewPath('dihedral'), isFalse);
    expect(b.startsNewPath('angle'), isTrue);
    b.chooseTool('dihedral');
    expect(b.picks, [0, 1]);
    expect(b.paths, isEmpty);
    b.pick(2);
    await _drain();
    b.chooseTool('rotate');
    final record = await b.archive();
    expect(record, isNotNull, reason: b.error);
    expect(record!['params']['studio']['paused_tool'], 'dihedral');

    final history = CrystalStudioSessions(api, () => null);
    addTearDown(history.dispose);
    final c = history.obtain('p', _asset(), record);
    await _drain();
    expect(c.tool, 'rotate');
    expect(c.pausedTool, 'dihedral');
    expect(c.picks, [0, 1, 2]);
    c.chooseTool('dihedral');
    c.pick(3);
    await _drain();
    expect(c.metrics['A–B–C–D (°)'], -45);
    expect(c.paths, isEmpty);
    expect(c.state.containsKey('paused_tool'), isFalse);
    c.chooseTool('select');
    expect(c.pausedTool, 'dihedral');
    c.clearPicks();
    expect(c.pausedTool, isNull);
    expect(c.state.containsKey('paused_tool'), isFalse);
  });

  test('Legacy navigation has no inferred measurement and invalid pauses fail closed',
      () async {
    final api = _Api();
    addTearDown(api.close);
    final legacy = <String, dynamic>{..._state, 'tool': 'pan', 'picks': [0, 1]};
    Future<CrystalDocument> restore(Json state) async {
      api.readState = state;
      final sessions = CrystalStudioSessions(api, () => null);
      addTearDown(sessions.dispose);
      final d = sessions.obtain('p', _asset(), null);
      await _drain();
      return d;
    }

    final old = await restore(legacy);
    expect(old.ready, isTrue);
    expect(old.picks, [0, 1]);
    expect(old.pausedTool, isNull);
    expect(old.state.containsKey('paused_tool'), isFalse);
    final resumed = await restore({...legacy, 'paused_tool': 'angle'});
    resumed.chooseTool('angle');
    resumed.pick(2);
    await _drain();
    expect(resumed.metrics['A–B–C (°)'], 90);
    expect(resumed.paths, isEmpty);

    for (final changes in <Json>[
      {'paused_tool': null},
      {'paused_tool': true},
      {'paused_tool': 'rotate'},
      {'paused_tool': 'angle', 'tool': 'distance'},
      {'paused_tool': 'angle', 'picks': []},
      {'paused_tool': 'distance', 'picks': [0, 1, 2]},
      {'paused_tool': 'angle', 'picks': [0, 1, 2, 3]},
    ]) {
      final d = await restore({...legacy, ...changes});
      expect(d.ready, isFalse, reason: '$changes');
      expect(d.error, contains('暂停的测量工具与选点不符'));
      expect(d.picks, isEmpty);
      expect(d.metrics, isEmpty);
    }
  });

  test(
      'Recovery proves identity and view, does not overwrite damaged or conflicting drafts.',
      () async {
    final api = _Api();
    final root = Directory('build').createTempSync('crystal52-');
    addTearDown(api.close);
    addTearDown(() => root.deleteSync(recursive: true));
    CrystalStudioSessions sessions() => CrystalStudioSessions(api, () => root);
    final first = sessions();
    final a = first.obtain('p', _asset(), null);
    await _drain();
    await a.apply({
      ..._options,
      'reps': [2, 1, 1]
    }, nextMode: 'space');
    a.chooseTool('angle');
    a.pick(0);
    a.pick(1);
    a.pick(2);
    await _drain();
    a.pin();
    a.zoom(-1);
    a.drag(20, 0, 300, 400);
    final state = jsonEncode(a.snapshot);
    first.dispose();
    final file = ToolDraftFile(root, a.key);
    expect(jsonEncode(file.open()), state);
    expect(file.file.readAsStringSync(), isNot(contains('geometry')));
    final second = sessions();
    final d = second.obtain('p', _asset(), null);
    final other = second.obtain('p', {..._asset(), 'sha256': 'c' * 64}, null);
    await _drain();
    expect(d.hasDraft, isTrue);
    expect(other.hasDraft, isFalse);
    await d.recover();
    expect(jsonEncode(d.snapshot), state);
    expect(d.paths.single, [0, 1, 2]);
    final old = file.open();
    file.update({...old, 'view_id': 'x' * 64});
    d.reset();
    d.saveDraft();
    expect(d.draftError, isNotNull);
    second.dispose();
    final before = file.file.readAsStringSync();
    final third = sessions();
    final blocked = third.obtain('p', _asset(), null);
    await _drain();
    await blocked.recover();
    expect(blocked.error, contains('Stale view'));
    expect(blocked.canEdit, isFalse);
    third.dispose();
    expect(file.file.readAsStringSync(), before);
    file.file.writeAsStringSync('partial');
    final last = sessions();
    final broken = last.obtain('p', _asset(), null);
    await _drain();
    broken.reset();
    last.dispose();
    expect(broken.draftError, isNotNull);
    expect(file.file.readAsStringSync(), 'partial');
  });

  test('A packet from a different sample never replaces the active model',
      () async {
    final api = _Api()..wrong = true;
    final sessions = CrystalStudioSessions(api, () => null);
    addTearDown(api.close);
    addTearDown(sessions.dispose);
    final d = sessions.obtain('p', _asset(), null);
    await _drain();
    expect(d.ready, isFalse);
    expect(d.error, isNotNull);
    api.wrong = false;
    await d.retry();
    expect(d.ready, isTrue);
    api.wrong = true;
    final before = d.geometry;
    expect(
        await d.apply({
          ..._options,
          'reps': [2, 1, 1]
        }, nextMode: 'space'),
        isFalse);
    expect(identical(before, d.geometry), isTrue);
    expect(d.error, isNotNull);
  });

  testWidgets(
      'Canvas and atom table share A–D selection, pan, undo and projected coordinates.',
      (t) async {
    final api = _Api();
    final sessions = CrystalStudioSessions(api, () => null);
    addTearDown(api.close);
    addTearDown(sessions.dispose);
    addTearDown(() => t.binding.setSurfaceSize(null));
    final d = sessions.obtain('p', _asset(), null);
    await t.pump();
    await _mount(t, d, const Size(1410, 740));
    expect(find.byType(Struct3View), findsOneWidget);
    await _tap(t, 'crystal-element-Si');
    expect(d.highlighted, {0});
    await _tap(t, 'crystal-category-bond');
    await _tap(t, 'crystal-bond-0');
    expect(d.highlighted, {0, 1});
    await _tap(t, 'crystal-category-poly');
    await _tap(t, 'crystal-poly-0');
    expect(d.style, StructStyle.polyhedra);
    d.chooseStyle(StructStyle.ballStick);
    await t.pumpAndSettle();
    await _tap(t, 'crystal-tool-pan');
    await t.drag(find.byType(Struct3View), const Offset(37, 12));
    await t.pumpAndSettle();
    expect(d.camera.panX, greaterThan(0));
    await _tap(t, 'crystal-tool-angle');
    for (final i in [0, 1, 2]) {
      await _canvasPick(t, d, i);
    }
    expect(d.picks, [0, 1, 2]);
    expect(d.metrics['A–B–C (°)'], 90);
    await _tap(t, 'crystal-pin');
    expect(d.paths, [
      [0, 1, 2]
    ]);
    await _tap(t, 'crystal-tool-dihedral');
    await _tap(t, 'crystal-mode-atoms');
    for (final i in [0, 1, 2, 3]) {
      await _tap(t, 'crystal-row-$i');
    }
    expect(d.metrics['A–B–C–D (°)'], -45);
    await _tap(t, 'crystal-mode-projection');
    expect(d.planar, isTrue);
    expect(t.widget<Struct3View>(find.byType(Struct3View)).order, [0, 1, 2, 3]);
    expect(d.visible.atoms[3].z, 3);
    await _tap(t, 'crystal-undo');
    expect(d.picks, [0, 1, 2]);
    expect(d.paths.single, [0, 1, 2]);
    await _tap(t, 'crystal-axis-2');
    expect(d.planar, isFalse);
    expect(d.camera.panX, 0);
    expect(t.takeException(), isNull);
    await t.pumpWidget(const SizedBox.shrink());
  });

  testWidgets(
      'Narrow dark English layout exposes slice, checks, expansion and re-index confirmation.',
      (t) async {
    final api = _Api();
    final sessions = CrystalStudioSessions(api, () => null);
    addTearDown(api.close);
    addTearDown(sessions.dispose);
    addTearDown(() => t.binding.setSurfaceSize(null));
    final d = sessions.obtain('p', _asset(), null);
    await t.pump();
    await _mount(t, d, const Size(435, 565), en: true);
    await _tap(t, 'crystal-notes');
    expect(find.text('Structure notes'), findsOneWidget);
    await t.tap(find.text('Close'));
    await t.pumpAndSettle();
    await _tap(t, 'crystal-mode-slice');
    await t.enterText(find.byKey(const Key('crystal-param-7')), '-1');
    await _tap(t, 'crystal-apply');
    expect(find.textContaining('positive thickness'), findsOneWidget);
    await t.enterText(find.byKey(const Key('crystal-param-7')), '3.25');
    await _tap(t, 'crystal-apply');
    expect(d.mode, 'slice');
    expect(d.options['thickness'], 3.25);
    d.pick(0);
    await t.pumpAndSettle();
    await _tap(t, 'crystal-geometry');
    await t.enterText(find.byKey(const Key('crystal-param-3')), '2');
    await _tap(t, 'crystal-apply');
    expect(find.text('Reset picks'), findsOneWidget);
    await t.tap(find.text('Reset picks'));
    await t.pumpAndSettle();
    expect(d.options['reps'], [2, 1, 1]);
    expect(d.picks, isEmpty);
    expect(d.atoms, hasLength(8));
    await _tap(t, 'crystal-inspect');
    expect(find.text('Measurements & structure'), findsOneWidget);
    await t.tap(find.text('Close'));
    await t.pumpAndSettle();
    expect(t.takeException(), isNull);
    await t.pumpWidget(const SizedBox.shrink());
  });

  testWidgets(
      'Library opens 3D directly and creates a separate result document.',
      (t) async {
    final api = _Api();
    addTearDown(api.close);
    await t.binding.setSurfaceSize(const Size(1450, 910));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final key = GlobalKey<ProjectsState>();
    final hub = StudioHub(
        execute: (id) => key.currentState!.runStudio(id),
        current: () => key.currentState!.commandContext,
        report: (_) {},
        isEnglish: () => false,
        context: () => key.currentContext!);
    addTearDown(hub.dispose);
    await t.pumpWidget(MaterialApp(
        theme: buildTheme(Tok.light, Brightness.light),
        home: Scaffold(body: ProjectsDialog(key: key, api: api, studio: hub))));
    await t.pumpAndSettle();
    final scene = find.byType(CrystalStudioView);
    final original = t.widget<CrystalStudioView>(scene).p.d;
    expect(api.calls.where((e) => e['action'] == 'read'), hasLength(1));
    await _tap(t, 'crystal-tool-dihedral');
    for (final i in [0, 1, 2, 3]) {
      await _canvasPick(t, original, i);
    }
    expect(original.metrics['A–B–C–D (°)'], -45);
    await _tap(t, 'crystal-archive');
    expect(api.records, hasLength(1));
    final archived = t.widget<CrystalStudioView>(scene).p.d;
    final viewport = api.calls.singleWhere((r) => r['action'] == 'archive')['viewport'];
    expect(viewport, hasLength(2));
    expect(viewport[0], greaterThan(100));
    expect(viewport[1], greaterThan(100));
    expect(t.widget<Struct3View>(find.byType(Struct3View)).letteredPicks, isTrue);
    expect(identical(original, archived), isFalse);
    expect(archived.owner['result'], api.records.single['id']);
    expect(archived.picks, [0, 1, 2, 3]);
    expect(archived.canArchive, isFalse);
    expect(t.takeException(), isNull);
    await t.pumpWidget(const SizedBox.shrink());
  });

  testWidgets('Reopen saved [uvw] from the sample tree and edit the stored angles',
      (t) async {
    final api = _Api();
    addTearDown(api.close);
    api.records.add({
      'id': 'saved-pose', 'project': 'p', 'asset': 'a',
      'created': '2026-10-01', 'operation': 'crystal_view',
      'params': {
        'direction': '1 -1 0', 'palette': 'accessible',
        'provenance': {'version': 1, 'inputs': [{'id':'a','name':'a.cif'}], 'output_sha256': 'e'*64},
      },
      'data': {
        ...sample(1, direction: '1 -1 0', camera: {'yaw': 47, 'pitch': 14, 'roll': 25, 'zoom': 1.5}),
        'summary': 'Archived direct-lattice orientation',
      }
    });
    final atoms = api.records.single['data']['projection']['panels'][0]['atoms'] as List;
    for (var i = 0; i < 512; i++) {
      atoms.add([(i % 8 - 3.5) / 2, (i ~/ 8 % 8 - 3.5) / 2,
        (i ~/ 64 - 3.5) / 2, i.isOdd ? 'Si' : 'O']);
    }
    final before = jsonEncode(api.records.single['data']);
    await t.binding.setSurfaceSize(const Size(1450, 910));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final key = GlobalKey<ProjectsState>();
    final hub = StudioHub(
        execute: (id) => key.currentState!.runStudio(id),
        current: () => key.currentState!.commandContext, report: (_) {},
        isEnglish: () => false, context: () => key.currentContext!);
    addTearDown(hub.dispose);
    await t.pumpWidget(MaterialApp(
        theme: buildTheme(Tok.light, Brightness.light),
        home: Scaffold(body: ProjectsDialog(key: key, api: api, studio: hub))));
    await t.pumpAndSettle();
    final result = find.byKey(const ValueKey('sample-result-saved-pose'));
    await t.ensureVisible(result);
    await t.tap(result);
    await t.pumpAndSettle();
    expect(find.byType(CrystalStudioView), findsNothing);
    expect(api.previews.last.queryParameters['result'], 'saved-pose');
    expect(api.previews.last.queryParameters['preview'], '1');
    final edit = find.text('调整晶胞视角');
    await t.ensureVisible(edit);
    await t.tap(edit);
    await t.pumpAndSettle();
    expect(find.byType(CrystalSync), findsOneWidget);
    expect(find.textContaining('[1 -1 0]'), findsOneWidget);
    expect(find.textContaining('Y 47.0°'), findsOneWidget);
    expect(find.textContaining('Z 25.0°'), findsOneWidget);
    expect(find.textContaining('1.50×'), findsOneWidget);
    final backdrop = t.widget<SnapshotWidget>(find.descendant(
        of: find.byType(ProjectsDialog), matching: find.byType(SnapshotWidget)));
    expect(backdrop.controller.allowSnapshotting, isTrue);
    await t.drag(find.byKey(const ValueKey('orbit-0')), const Offset(45, 10));
    await t.pumpAndSettle();
    expect(find.textContaining('Y 47.0°'), findsNothing);
    await t.tap(find.descendant(
        of: find.byType(CrystalSync), matching: find.text('关闭')));
    await t.pumpAndSettle();
    expect(backdrop.controller.allowSnapshotting, isFalse);
    expect(jsonEncode(api.records.single['data']), before);
    expect(result, findsOneWidget);
    expect(t.takeException(), isNull);
    await t.pumpWidget(const SizedBox.shrink());
  });
}
