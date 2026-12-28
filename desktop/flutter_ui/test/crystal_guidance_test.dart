import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/crystal_measure.dart';
import 'package:crystal_ui/ui/crystal_studio_session.dart';
import 'package:crystal_ui/ui/crystal_studio_view.dart';
import 'package:crystal_ui/ui/studio_controls.dart';
import 'package:crystal_ui/ui/tool_session.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

typedef _Json = Map<String, dynamic>;

class _SceneApi extends Api {
  _SceneApi() : super('http://localhost');
  final owner = {'project': 'p', 'asset': 'a', 'sha256': '1' * 64};
  final view = '2' * 64;
  _Json? restored;
  bool legacyPose = false;
  int requests = 0;

  @override
  Future<dynamic> postJson(String path, _Json body) async {
    final packet = {...owner, 'view_id': view};
    if (body['action'] == 'measure') {
      requests++;
      final n = (body['picks'] as List).length;
      return {
        ...packet,
        'metrics': {
          // Deliberately different from presentation order.
          if (n == 4) 'A–B–C–D (°)': -45.123456,
          if (n >= 3) 'A–B–C (°)': 90,
          'A–B (Å)': 2,
        }
      };
    }
    if (body['action'] != 'read') throw StateError('Unexpected operation');
    return {
      ...packet,
      'options': {
        'hkl': [0, 0, 1],
        'reps': [1, 1, 1],
        'offset': 0
      },
      'state': restored ??
          {
            'camera': {
              'yaw': .6,
              'pitch': .35,
              'zoom': 1,
              'pan_x': 0,
              'pan_y': 0,
              if (!legacyPose) 'perspective': true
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
      'geometry': {
        'view_id': view,
        'cell': [4, 4, 4, 90, 90, 90],
        'cell_corners': [
          for (final x in [0, 4])
            for (final y in [0, 4])
              for (final z in [0, 4]) [x, y, z],
        ],
        'atoms': [
          for (final (i, v) in [
            [1, 3, 1],
            [1, 1, 1],
            [3, 1, 1],
            [3, 3, 3]
          ].indexed)
            {
              'index': i,
              'label': 'O$i',
              'element': 'O',
              'shift': [0, 0, 0],
              'x': v.first,
              'y': v[1],
              'z': v.last,
              'symmetry_op': 1,
              'source_site': i + 1,
              'frac': [for (final x in v) x / 4],
              'source_values': [for (final x in v) x / 4, 1]
            },
        ],
        'bonds': [],
        'polys': [],
        'summary': {
          'issues': ['partial', 'shared'],
          'counts': {'O': 4},
          'operations': ['x,y,z'],
          'axes': [
            [1, 0, 0],
            [0, 1, 0],
            [0, 0, 1]
          ],
        },
      },
    };
  }
}

Future<CrystalDocument> _load(_SceneApi api) async {
  final doc = CrystalDocument(
      api, const ToolWindowKey('crystal', 'p', 'a', 'v'), api.owner, null);
  addTearDown(doc.dispose);
  await doc.open();
  expect(doc.ready, isTrue, reason: doc.error);
  return doc;
}

CrystalPanel _panel(CrystalDocument d, {bool english = false}) =>
    CrystalPanel(d,
        english: english, busy: false, command: (_) {}, archive: () {});

void main() {
  test('Independent viewer names the ordered angle and signed dihedral',
      () async {
    final ruler =
        CrystalMeasure((_) async => {'d12': 2, 'angle': 90, 'torsion': -45});
    addTearDown(ruler.dispose);
    for (final i in [0, 1, 2, 3]) {
      await ruler.pick(i, null);
    }
    expect(ruler.message, contains('三点夹角 1–2–3  90.00°'));
    expect(ruler.message, contains('有向二面角 1–2–3–4  -45.00°'));
    // This viewer's existing undo button reselects the last atom.
    await ruler.pick(3, null);
    expect(ruler.order, [0, 1, 2]);
    expect(ruler.message, isNot(contains('有向二面角')));
  });

  test(
      'Ordered picks reject repeats, pause for navigation and restart on tool change',
      () async {
    final api = _SceneApi();
    addTearDown(api.close);
    final d = await _load(api);
    final p = _panel(d);
    d.chooseTool('angle');
    d.pick(0);
    d.pick(0);
    expect(d.picks, [0]);
    expect(p.guide, contains('A 已选'));
    expect(p.guide, contains('顶点 B'));
    d.pick(1);
    expect(d.canChooseTool('distance'), isFalse);
    await Future<void>.delayed(Duration.zero);
    d.pick(0);
    expect(d.picks, [0, 1]);
    expect(api.requests, 1);
    expect(p.guide, contains('3/3'));
    d.chooseTool('pan');
    d.changeMode('atoms');
    d.changeMode('projection');
    d.chooseTool('angle');
    expect(d.picks, [0, 1]);
    expect(d.repeatedPoint, isNull);
    d.pick(2);
    await Future<void>.delayed(Duration.zero);
    d.chooseTool('distance');
    expect(d.paths.single, [0, 1, 2]);
    expect(d.savedMetrics.single['A–B–C (°)'], 90);
    expect(d.metrics, isEmpty);
    expect(d.picks, isEmpty);
    expect(p.guide, contains('1/2'));
    d.pick(2);
    expect(_panel(d, english: true).guide, contains('endpoint B'));
    d.pick(3);
    await Future<void>.delayed(Duration.zero);
    d.chooseTool('dihedral');
    expect(d.paths.last, [2, 3]);
    expect(p.guide, contains('1/4'));
    d.pick(2);
    expect(p.guide, contains('转轴起点 B'));
    expect(p.guide, isNot(contains('顶点')));
    d.clearPicks();
    expect(d.paths, hasLength(2));
  });

  test(
      'Older drafts default to orthographic. Projection preserves the 3D choice.',
      () async {
    final api = _SceneApi()..legacyPose = true;
    addTearDown(api.close);
    final d = await _load(api);
    expect(d.camera.perspective, isFalse);
    d.setPerspective(true);
    api.restored = d.state;
    final recovered = await _load(api);
    expect(recovered.displayCamera.perspective, isTrue);
    recovered.changeMode('projection');
    expect(recovered.displayCamera.perspective, isFalse);
    recovered.setPerspective(false);
    recovered.changeMode('space');
    expect(recovered.displayCamera.perspective, isTrue);
    recovered.along(0);
    expect(recovered.displayCamera.perspective, isFalse);
    recovered.reset();
    expect(recovered.displayCamera.perspective, isTrue);
    recovered.setPerspective(false);
    recovered.changeMode('projection');
    recovered.reset();
    recovered.changeMode('space');
    expect(recovered.displayCamera.perspective, isFalse);
    expect(api.requests, 0);
  });

  testWidgets(
      'Axes stay together, tools differ, and projection changes preserve signed 3D results',
      (t) async {
    final api = _SceneApi();
    addTearDown(api.close);
    final d = await _load(api);
    final p = _panel(d);
    addTearDown(() => t.binding.setSurfaceSize(null));
    Finder key(String name) => find.byKey(ValueKey('crystal-$name'));
    Future<void> press(String name) async {
      await t.ensureVisible(key(name));
      await t.tap(key(name));
      await t.pumpAndSettle();
    }

    for (final width in [435.0, 800.0]) {
      await t.binding.setSurfaceSize(Size(width, 580));
      await t
          .pumpWidget(MaterialApp(home: Scaffold(body: CrystalStudioView(p))));
      await t.pumpAndSettle();
      final y = t.getCenter(key('axis-0')).dy;
      for (final i in [1, 2]) {
        expect(t.getCenter(key('axis-$i')).dy, closeTo(y, .1));
      }
      expect(find.text('三点夹角'), findsOneWidget);
      expect(find.text('有向二面角'), findsOneWidget);
      final icons = t
          .widgetList<StudioAction>(find.byType(StudioAction))
          .map((w) => w.icon)
          .toList();
      expect(icons.toSet(), hasLength(icons.length));
      expect(t.takeException(), isNull);
    }
    await press('tool-dihedral');
    final before = List<double>.of(d.viewport!);
    for (final i in [0, 1, 2, 3]) {
      d.pick(i);
      await t.pumpAndSettle();
      expect(d.viewport, before, reason: '选取第 ${i + 1} 个原子后视口应保持不变');
    }
    expect(d.perspective, isTrue);
    await press('perspective');
    expect(d.perspective, isFalse);
    await press('perspective');
    expect(d.perspective, isTrue);
    await press('inspect');
    expect(find.text('透视投影'), findsOneWidget);
    expect(find.textContaining('以当前视角归档后，出版图保留透视'), findsOneWidget);
    await t.tap(find.text('关闭'));
    await t.pumpAndSettle();
    await press('perspective');
    expect(d.perspective, isFalse);
    await press('reset');
    expect(d.perspective, isTrue);
    expect(d.picks, [0, 1, 2, 3]);
    expect(find.text('A–B–C–D (°)   -45.123456'), findsOneWidget);
    await press('pin');
    d.pick(1);
    await t.pumpAndSettle();
    await press('clear');
    expect(d.picks, isEmpty);
    expect(d.paths.single, [0, 1, 2, 3]);
    expect(t.takeException(), isNull);
    await t.pumpWidget(const SizedBox.shrink());
  });
}
