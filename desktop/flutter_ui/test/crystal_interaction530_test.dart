import 'dart:math' as math;

import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/crystal_atom_table.dart';
import 'package:crystal_ui/ui/crystal_measure.dart';
import 'package:crystal_ui/ui/crystal_viewer.dart';
import 'package:crystal_ui/ui/mol3d.dart';
import 'package:crystal_ui/ui/molecule3d_view.dart';
import 'package:crystal_ui/ui/tool_drafts.dart';
import 'package:crystal_ui/ui/tool_session.dart' show measureSnapshot;
import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

import 'periodic_sites522_test.dart' show geometry;

final _canvas = find.byType(Struct3View);
Struct3View _view(WidgetTester t) => t.widget<Struct3View>(_canvas);

Offset _at(WidgetTester t, int id) {
  final v = _view(t);
  final r = t.getRect(_canvas);
  final f = Projection3(v.geometry, v.camera, r.width, r.height,
      radiusScale: v.style.radiusScale);
  final a = v.geometry.pointAt(id);
  return r.topLeft + f.screen(f.rotate([a.x, a.y, a.z]));
}

Future<void> _press(WidgetTester t, String key) async {
  final finder = find.byKey(Key(key));
  await t.ensureVisible(finder);
  await t.pumpAndSettle();
  await t.tap(finder);
  await t.pumpAndSettle();
}

Future<void> _key(WidgetTester t, LogicalKeyboardKey key) async {
  await t.sendKeyDownEvent(LogicalKeyboardKey.controlLeft);
  await t.sendKeyEvent(key);
  await t.sendKeyUpEvent(LogicalKeyboardKey.controlLeft);
  await t.pumpAndSettle();
}

void main() {
  testWidgets('Camera drag cancels without publishing and commits once on release',
      (t) async {
    final camera = Camera3.interactive();
    final shape = StructGeometry.fromJson(geometry());
    final original = (camera.yaw, camera.pitch);
    var published = 0;
    await t.pumpWidget(MaterialApp(
        home: StatefulBuilder(
            builder: (context, redraw) => Struct3View(
                geometry: shape,
                camera: camera,
                onDrag: (x, y) => redraw(() => camera.drag(x, y)),
                onPanEnd: () => published++))));

    Future<TestGesture> rotate() async {
      final g = await t.startGesture(t.getCenter(_canvas));
      await g.moveBy(const Offset(35, 15));
      await t.pump();
      await g.moveBy(const Offset(28, -3));
      await t.pump();
      expect((camera.yaw, camera.pitch), isNot(original));
      expect(published, 0);
      return g;
    }

    await (await rotate()).cancel();
    await t.pump();
    expect((camera.yaw, camera.pitch), original);
    final interrupted = await rotate();
    await t.sendKeyEvent(LogicalKeyboardKey.escape);
    await interrupted.moveBy(const Offset(9, 24));
    await interrupted.up();
    await t.pump();
    expect((camera.yaw, camera.pitch), original);
    final blur = await rotate();
    t.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    await blur.up();
    t.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    await t.pump();
    expect((camera.yaw, camera.pitch), original);
    await (await rotate()).up();
    await t.pump();
    expect((camera.yaw, camera.pitch), isNot(original));
    expect(published, 1);
    expect(camera.perspective, isTrue);
  });

  testWidgets(
      'Molecule keeps one ruler for bond inspection, rows and camera gestures',
      (t) async {
    final model = StructGeometry(const [
      Atom3('C', -1, 1, -1, .22, 0xff777777),
      Atom3('O', -1, -1, -1, .22, 0xffff0000),
      Atom3('N', 1, -1, -1, .22, 0xff0000ff),
      Atom3('H', 1, 1, 1, .22, 0xffaaaaaa),
    ], const [
      Bond3(0, 1),
      Bond3(1, 2),
      Bond3(2, 3)
    ]);
    var writes = 0;
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: ToolDraftScope(
                initial: const {},
                onChanged: (_) => writes++,
                onClose: () {},
                child: Molecule3dDialog(
                    geometry: model,
                    title: 'local',
                    english: true,
                    tok: Tok.light)))));
    await t.pumpAndSettle();
    final camera = _view(t).camera;
    final before = t.getRect(_canvas);
    expect(camera.perspective, isTrue);
    await t.tapAt((_at(t, 0) + _at(t, 1)) / 2);
    await t.pumpAndSettle();
    expect(_view(t).highlight, {0, 1});
    expect(_view(t).order, isEmpty);
    expect(find.textContaining('Bond · C #1 – O #2 · 2.000 Å'), findsOneWidget);
    await _press(t, 'molecule-site-table');
    final table = t.widget<CrystalAtomTable>(find.byType(CrystalAtomTable));
    expect(table.highlighted, {0, 1});
    expect(find.text('C1 · N3'), findsOneWidget);
    expect(find.text('Fractional coordinates'), findsNothing);
    expect(find.text('X (Å)'), findsOneWidget);
    await _press(t, 'crystal-row-0');
    await _press(t, 'crystal-row-1');
    await _press(t, 'crystal-row-close');
    expect(_view(t).order, [0, 1]);
    expect(t.getRect(_canvas), before);
    expect(_view(t).camera, same(camera));
    await t.sendEventToBinding(PointerScrollEvent(
        position: before.center, scrollDelta: const Offset(0, -120)));
    await t.pumpAndSettle();
    expect(camera.zoom, greaterThan(1));
    final gesture = await t.startGesture(_at(t, 2));
    _view(t).onDrag!(8, -3);
    await t.pump();
    await gesture.up();
    await t.pumpAndSettle();
    expect(_view(t).order, [0, 1], reason: 'View changed during press');
    await t.tapAt(_at(t, 2));
    await t.pumpAndSettle();
    expect(_view(t).order, [0, 1, 2]);
    expect(find.textContaining('90.00°'), findsOneWidget);
    await _press(t, 'molecule-measurement-table');
    await t.enterText(find.byKey(const Key('crystal-row-filter')), 'H4');
    await t.pumpAndSettle();
    expect(find.byKey(const Key('crystal-row-0')), findsNothing);
    await _press(t, 'crystal-row-3');
    await _press(t, 'crystal-row-close');
    expect(_view(t).order, [0, 1, 2, 3]);
    expect(find.textContaining('-45.00°'), findsOneWidget);
    await _key(t, LogicalKeyboardKey.keyZ);
    expect(_view(t).order, [0, 1, 2]);
    await _key(t, LogicalKeyboardKey.keyY);
    expect(_view(t).order, [0, 1, 2, 3]);
    await _press(t, 'molecule-perspective');
    expect(camera.perspective, isFalse);
    await t.tapAt((_at(t, 1) + _at(t, 2)) / 2);
    await t.pumpAndSettle();
    expect(_view(t).highlight, {1, 2});
    expect(_view(t).order, [0, 1, 2, 3]);
    expect(find.textContaining('-45.00°'), findsOneWidget);
    expect(writes, 0);
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'Sparse translated ligands survive style, axis and table navigation',
      (t) async {
    final json = geometry();
    (json['periodic_sites'] as List).add({
      'index': 4,
      'source_index': 2,
      'shift': [0, -1, 0],
      'x': 1,
      'y': -1,
      'z': 1,
      'frac': [.25, -.25, .25],
    });
    json['polys'][0]['faces'][0][1] = [1, -1, 1];
    final model = StructGeometry.fromJson(json);
    final ruler = CrystalMeasure((url) async => measureSnapshot(model, url));
    addTearDown(ruler.dispose);
    var writes = 0;
    await t.binding.setSurfaceSize(const Size(1100, 710));
    addTearDown(() => t.binding.setSurfaceSize(null));
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: ToolDraftScope(
                initial: const {},
                onChanged: (_) => writes++,
                onClose: () {},
                child: CrystalViewer(
                    model: model,
                    sites: (json['atoms'] as List).cast<Map<String, dynamic>>(),
                    measure: ruler,
                    tok: Tok.light,
                    english: true,
                    name: 'local.cif',
                    exeDir: '',
                    onPick: (i) => ruler.pick(i, model),
                    onClear: ruler.reset)))));
    await t.pumpAndSettle();
    await t.tap(find.text('Polyhedra'));
    await t.pumpAndSettle();
    await t.tapAt((_at(t, 3) + _at(t, 4) + _at(t, 1)) / 3);
    await t.pumpAndSettle();
    expect(_view(t).highlight, {0, 1, 3, 4});
    await _press(t, 'viewer-site-table');
    expect(
        t.widget<CrystalAtomTable>(find.byType(CrystalAtomTable)).highlighted,
        {0, 1, 3, 4});
    expect(writes, 0);
    await _press(t, 'crystal-row-4');
    await _press(t, 'crystal-row-0');
    await _press(t, 'crystal-row-close');
    expect(ruler.order, [4, 0]);
    expect(ruler.result?['d12'], 2);
    expect(writes, 2);
    await t.tap(find.text('Ball and stick'));
    await t.pumpAndSettle();
    expect(t.takeException(), isNull);
    expect(find.textContaining('O #3 · [0 -1 0]'), findsWidgets);
    await _press(t, 'viewer-axis-2');
    _view(t).onWheel!(-120);
    _view(t).onDrag!(8, -4);
    await t.pumpAndSettle();
    await _press(t, 'viewer-measurement-table');
    expect(t.widget<CrystalAtomTable>(find.byType(CrystalAtomTable)).order,
        [4, 0]);
    await _press(t, 'crystal-row-close');
    expect(writes, 2);
    expect(ruler.result?['d12'], 2);
    await t.tapAt(_at(t, 4));
    await t.pumpAndSettle();
    expect(ruler.order, [0]);
    expect(t.takeException(), isNull);
  });

  testWidgets('Crossing bonds and faces follow local depth in both projections',
      (t) async {
    final bonds = <int>[], polys = <int>[], sites = <int>[];
    const atoms = [
      Atom3('C', -1, 0, -1, .1, 0xff777777),
      Atom3('C', 1, 0, -1, .1, 0xff777777),
      Atom3('N', 0, -1, 1, .1, 0xff0000ff),
      Atom3('N', 0, 1, 1, .1, 0xff0000ff),
    ];
    final model = StructGeometry(atoms, const [
      Bond3(0, 1),
      Bond3(2, 3)
    ], [
      for (final z in [-1.0, 1.0])
        MolPoly('C', 0, 0xff888888, [
          [
            [-1, -1, z],
            [1, -1, z],
            [0, 1, z]
          ]
        ]),
    ]);
    Future<void> hit(
        StructGeometry g, Camera3 camera, StructStyle style) async {
      await t.pumpWidget(MaterialApp(
          home: Scaffold(
              body: Struct3View(
                  geometry: g,
                  camera: camera,
                  style: style,
                  onPick: sites.add,
                  onBond: bonds.add,
                  onPoly: polys.add))));
      await t.pumpAndSettle();
      final box = t.getRect(_canvas);
      await t.tapAt(box.center +
          Offset(camera.panX * box.width, camera.panY * box.height));
      await t.pumpAndSettle();
    }

    for (final perspective in [true, false]) {
      for (final yaw in [0.0, math.pi]) {
        final cam = Camera3(
            yaw: yaw,
            pitch: 0,
            perspective: perspective,
            zoom: 1.14,
            panX: .06,
            panY: -.05);
        await hit(model, cam, StructStyle.ballStick);
        expect(bonds.last, yaw == 0 ? 1 : 0);
        await hit(model, cam, StructStyle.polyhedra);
        expect(polys.last, yaw == 0 ? 1 : 0);
      }
    }
    final blocked = StructGeometry(const [
      ...atoms,
      Atom3('O', 0, 0, 2, .4, 0xffff0000),
    ], model.bonds, model.polys);
    for (final s in [StructStyle.ballStick, StructStyle.polyhedra]) {
      await hit(blocked, Camera3(yaw: 0, pitch: 0, perspective: true), s);
    }
    expect(sites, [4, 4]);
    expect(bonds, [1, 0, 1, 0]);
    expect(polys, [1, 0, 1, 0]);
    expect(t.takeException(), isNull);
  });
}
