import 'package:crystal_ui/main.dart' show HomePage;
import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/command_icons.dart';
import 'package:crystal_ui/ui/crystal_measure.dart';
import 'package:crystal_ui/ui/crystal_viewer.dart';
import 'package:crystal_ui/ui/mol3d.dart';
import 'package:crystal_ui/ui/molecule3d_view.dart';
import 'package:crystal_ui/ui/tool_drafts.dart';
import 'package:crystal_ui/ui/tool_session.dart' show measureSnapshot;
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

import 'workspace_structure_test.dart' as quick show start;

const _atoms = [
  Atom3('Si', -1, 1, -1, .22, 0xffff0000),
  Atom3('O', -1, -1, -1, .22, 0xff00ff00),
  Atom3('O', 1, -1, -1, .22, 0xff0000ff),
  Atom3('O', 1, 1, 1, .22, 0xffff0000),
];

Struct3View _view(WidgetTester t) =>
    t.widget<Struct3View>(find.byType(Struct3View));
Future<void> _press(WidgetTester t, Finder f) async {
  expect(f, findsOneWidget);
  await t.ensureVisible(f);
  await t.pumpAndSettle();
  await t.tap(f);
  await t.pumpAndSettle();
}

Future<void> _pick(WidgetTester t, int index) async {
  final finder = find.byType(Struct3View);
  final view = _view(t);
  final size = t.getSize(finder);
  final site = projectGeometry(
          view.geometry, view.camera, size.width, size.height,
          radiusScale: view.style.radiusScale)
      .singleWhere((p) => p.index == index);
  await t.tapAt(t.getTopLeft(finder) + Offset(site.x, site.y));
  await t.pumpAndSettle();
  expect(_view(t).order.last, index);
}

InteractiveCamera3 _camera(WidgetTester t) =>
    _view(t).camera as InteractiveCamera3;

void _expectCentered(WidgetTester t, {bool perspective = true}) {
  final camera = _camera(t);
  expect(camera.panMode, isFalse);
  expect([camera.panX, camera.panY], [0, 0]);
  expect(camera.perspective, perspective);
  expect(camera.zoom, 1);
}

Future<void> _pan(WidgetTester t, String scope) async {
  final button = find.byKey(Key('$scope-pan'));
  expect(
      find.descendant(
          of: button, matching: find.byIcon(Icons.pan_tool_outlined)),
      findsOneWidget);
  await _press(t, button);
  final camera = _camera(t);
  expect(camera.panMode, isTrue);
  final size = t.getSize(find.byType(Struct3View));
  final angles = (camera.yaw, camera.pitch);
  final shell = t.widget(find.byType(Scaffold).first);
  final start = t.getCenter(find.byType(Struct3View));
  final drag = await t.startGesture(start);
  await drag.moveBy(const Offset(36, 0));
  await t.pump();
  await drag.moveTo(start + Offset(size.width * .05, -size.height * .04));
  await drag.up();
  await t.pumpAndSettle();
  expect(t.widget(find.byType(Scaffold).first), same(shell));
  expect(camera.panX, closeTo(.05, 1e-10));
  expect(camera.panY, closeTo(-.04, 1e-10));
  expect((camera.yaw, camera.pitch), angles);
}

Future<void> _shiftPan(WidgetTester t) async {
  final camera = _camera(t);
  final canvas = find.byType(Struct3View);
  final size = t.getSize(canvas);
  final angles = (camera.yaw, camera.pitch);
  expect(camera.panMode, isFalse);
  await t.sendKeyDownEvent(LogicalKeyboardKey.shiftLeft);
  try {
    final drag = await t.startGesture(t.getCenter(canvas));
    await drag.moveBy(const Offset(56, 0)); // Cross the drag threshold.
    await t.pump();
    final x = camera.panX, y = camera.panY;
    await drag.moveBy(const Offset(9, -7));
    await drag.up();
    await t.pumpAndSettle();
    expect(camera.panX - x, closeTo(9 / size.width, 1e-9));
    expect(camera.panY - y, closeTo(-7 / size.height, 1e-9));
    expect((camera.yaw, camera.pitch), angles);
    expect(camera.panMode, isFalse);
  } finally {
    await t.sendKeyUpEvent(LogicalKeyboardKey.shiftLeft);
  }
  final offsets = (camera.panX, camera.panY);
  _view(t).onDrag!(12, 0);
  await t.pumpAndSettle();
  expect(camera.yaw, isNot(angles.$1));
  expect((camera.panX, camera.panY), offsets);
}

void main() {
  test('Pan clamps to the viewport and ignores unusable dimensions or deltas',
      () {
    final camera = InteractiveCamera3()..togglePan();
    camera.dragViewport(Size.zero, 30, 20);
    camera.dragViewport(const Size(240, 180), double.nan, -43);
    expect([camera.panX, camera.panY], [0, 0]);
    camera.dragViewport(const Size(240, 180), -500, 720);
    expect([camera.panX, camera.panY], [-1, 1]);
    camera.dragViewport(const Size(240, 180), 500, -720);
    expect([camera.panX, camera.panY], [1, -1]);
  });

  testWidgets(
      'Quick structure pans locally, preserves picks and resets the view',
      (t) async {
    await quick.start(t);
    final dynamic home = t.state(find.byType(HomePage));
    await home.importCif();
    await t.pumpAndSettle();
    _expectCentered(t);
    final toggle = find.byKey(const Key('quick-perspective'));
    await _press(t, toggle);
    expect(_camera(t).perspective, isFalse);
    await _press(t, toggle);
    await _pan(t, 'quick');
    expect(_camera(t).perspective, isTrue);
    await _pick(t, 1);
    await _press(t, find.byKey(const Key('quick-pan')));
    await _shiftPan(t);
    expect(_view(t).order, [1]);
    await _press(t, toggle);
    expect(_camera(t).perspective, isFalse);
    await _press(t, find.byKey(const Key('quick-reset')));
    _expectCentered(t);
    expect(_view(t).order, [1]);
    expect(t.takeException(), isNull);
    await t.pumpWidget(const SizedBox.shrink());
  });

  testWidgets(
      'Independent crystal restores perspective with measured picks and protects hidden snapshots',
      (t) async {
    await t.binding.setSurfaceSize(const Size(680, 540));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final cell = CrystalCell.fromJson({
      'cell': [4, 4, 4, 90, 90, 90],
      'cell_corners': [
        for (final x in [-2, 2])
          for (final y in [-2, 2])
            for (final z in [-2, 2]) [x, y, z],
      ],
    });
    final model = StructGeometry(_atoms, const [], const [], cell, 'model-a');
    final ruler = CrystalMeasure((path) async => measureSnapshot(model, path));
    addTearDown(ruler.dispose);
    Map<String, dynamic>? last;
    int draftWrites = 0;
    Future<void> open(Map<String, dynamic> draft) async {
      ruler.reset(notify: false);
      await t.pumpWidget(MaterialApp(
          key: UniqueKey(),
          home: Scaffold(
            body: ToolDraftScope(
                initial: draft,
                onChanged: (v) { draftWrites++; last = v; },
                onViewChanged: (view) => last = view,
                onClose: () {},
                child: CrystalViewer(
                    tok: Tok.light,
                    english: true,
                    name: 'demo.cif',
                    model: model,
                    sites: [
                      for (final a in _atoms) {'label': a.element}
                    ],
                    measure: ruler,
                    onPick: (i) => ruler.pick(i, model),
                    onClear: ruler.reset,
                    exeDir: '')),
          )));
      await t.pumpAndSettle();
    }

    final toggle = find.byKey(const Key('viewer-perspective'));
    bool perspective() => t.widget<PerspectiveButton>(toggle).active;
    await open({});
    _expectCentered(t);
    expect(perspective(), isTrue);
    await _press(t, toggle);
    expect(perspective(), isFalse);
    expect(last?['perspective'], isFalse);
    expect(draftWrites, 0, reason: 'A projection toggle must not start a draft');
    await _press(t, toggle);
    expect(perspective(), isTrue);
    for (final i in [0, 1, 2, 3]) {
      await _pick(t, i);
    }
    expect(find.textContaining('Signed dihedral 1–2–3–4  -45.00°'),
        findsOneWidget);
    await _pan(t, 'viewer');
    final frozen = Map<String, dynamic>.of(last!);
    expect(frozen['perspective'], isTrue);
    expect(frozen['panMode'], isTrue);
    expect(frozen['panX'], closeTo(.05, 1e-10));
    expect(frozen['panY'], closeTo(-.04, 1e-10));
    await open(frozen);
    expect(_camera(t).panMode, isTrue);
    expect(_camera(t).panX, frozen['panX']);
    expect(_camera(t).panY, frozen['panY']);
    expect(_view(t).camera.perspective, isTrue);
    expect(perspective(), isTrue);
    expect(_view(t).order, [0, 1, 2, 3]);
    expect(ruler.result?['torsion'], closeTo(-45, 1e-9));
    await _press(t, find.text('Details'));
    expect(find.byIcon(commandIcon('quick.snapshot')), findsNothing);
    expect(find.text('Unit cell'), findsOneWidget);
    await _press(t, find.text('Back to model'));
    expect(find.byIcon(commandIcon('quick.snapshot')), findsOneWidget);
    await _press(t, find.byKey(const Key('viewer-axis-1')));
    expect(perspective(), isFalse);
    _expectCentered(t, perspective: false);
    expect(ruler.result?['torsion'], closeTo(-45, 1e-9));
    await _shiftPan(t);
    expect(_view(t).order, [0, 1, 2, 3]);
    _view(t).onReset!();
    await t.pumpAndSettle();
    expect(perspective(), isTrue);
    expect(last?['perspective'], isTrue);
    expect(ruler.result?['torsion'], closeTo(-45, 1e-9));
    expect(last?['panX'], 0);
    expect(last?['panY'], 0);
    _expectCentered(t);
    expect(_view(t).order, [0, 1, 2, 3]);
    await open({...frozen, 'perspective': false});
    expect(perspective(), isFalse);
    expect(_camera(t).panX, frozen['panX']);
    expect(_view(t).order, [0, 1, 2, 3]);
    await open({...frozen}
      ..remove('perspective')
      ..remove('panX')
      ..remove('panY')
      ..remove('panMode'));
    _expectCentered(t, perspective: false);
    expect(_view(t).order, [0, 1, 2, 3]);
    expect(ruler.result?['torsion'], closeTo(-45, 1e-9));
    for (final invalid in [
      {'perspective': 'yes'},
      {'panMode': 1},
      {'panX': 1.001},
      {'panY': double.nan},
      {'panX': null},
    ]) {
      await open({...frozen, ...invalid});
      expect(_view(t).order, isEmpty);
      _expectCentered(t);
    }
    expect(t.takeException(), isNull);
    await t.pumpWidget(const SizedBox.shrink());
  });

  for (final english in [false, true]) {
    testWidgets(
        'Molecular view keeps signed values and picks across camera changes (English $english)',
        (t) async {
      await t.binding.setSurfaceSize(
          english ? const Size(440, 470) : const Size(760, 600));
      addTearDown(() => t.binding.setSurfaceSize(null));
      await t.pumpWidget(MaterialApp(
          home: Scaffold(
              body: Molecule3dDialog(
                  tok: Tok.light,
                  title: 'Synthetic',
                  english: english,
                  geometry: StructGeometry(_atoms, const [])))));
      await t.pumpAndSettle();
      final toggle = find.byKey(const Key('molecule-perspective'));
      _expectCentered(t);
      await _press(t, toggle);
      expect(_view(t).camera.perspective, isFalse);
      await _press(t, toggle);
      expect(_view(t).camera.perspective, isTrue);
      await _pick(t, 0);
      await _pick(t, 1);
      expect(find.textContaining('2.000 Å'), findsOneWidget);
      await _pick(t, 2);
      expect(find.textContaining('90.00°'), findsOneWidget);
      expect(find.byIcon(scienceAngle), findsOneWidget);
      await _pan(t, 'molecule');
      await _pick(t, 3);
      final result = find.textContaining(
          english ? 'Signed dihedral -45.00°' : '有向二面角 -45.00°');
      expect(result, findsOneWidget);
      expect(find.byIcon(scienceTorsion), findsOneWidget);
      await _press(t, toggle);
      expect(_view(t).camera.perspective, isFalse);
      expect(result, findsOneWidget);
      await _press(t, find.byKey(const Key('molecule-reset')));
      _expectCentered(t);
      await _shiftPan(t);
      expect(_view(t).order, [0, 1, 2, 3]);
      expect(result, findsOneWidget);
      await _press(t, find.byTooltip(english ? 'Undo last pick' : '撤销最后一点'));
      expect(_view(t).order, [0, 1, 2]);
      await _press(t, find.byTooltip(english ? 'Clear picks' : '清空选择'));
      expect(_view(t).order, isEmpty);
      expect(t.takeException(), isNull);
    });
  }
}
