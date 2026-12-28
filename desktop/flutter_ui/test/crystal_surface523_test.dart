import 'dart:math' as math;
import 'dart:typed_data';
import 'dart:ui' as ui;

import 'package:crystal_ui/ui/mol3d.dart';
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter_test/flutter_test.dart';
import 'crystal_depth_test.dart' show cube, rgb, red, green;

const _canvas = Key('surface-523');

Future<Uint8List> _view(WidgetTester t, StructGeometry geometry, Camera3 camera,
    {List<int> order = const [],
    ValueChanged<int>? onPick,
    bool axes = false}) async {
  await t.pumpWidget(MaterialApp(
      home: Scaffold(
          body: RepaintBoundary(
              key: _canvas,
              child: SizedBox.square(
                  dimension: 400,
                  child: Struct3View(
                      geometry: geometry,
                      camera: camera,
                      order: order,
                      selected: order.toSet(),
                      letteredPicks: true,
                      showCell: false,
                      showAxes: axes,
                      style: StructStyle.polyhedra,
                      onPick: onPick))))));
  final layer = t.renderObject<RenderRepaintBoundary>(find.byKey(_canvas));
  final raw = await t.runAsync(() async {
    final img = await layer.toImage();
    try {
      return (await img.toByteData(format: ui.ImageByteFormat.rawRgba))!
          .buffer
          .asUint8List();
    } finally {
      img.dispose();
    }
  });
  return raw!;
}

void main() {
  testWidgets(
      'Zoomed crystals keep a compass between occupied corners and edge midpoints',
      (t) async {
    final model = StructGeometry([
      for (final x in [.6, 2.0, 3.4])
        for (final y in [.6, 2.0, 3.4])
          if (x != 2 || y != 2) Atom3('O', x, y, 2, .17, red),
    ], [], [], cube());
    final camera = Camera3(yaw: 0, pitch: 0, zoom: 100 * math.sqrt(12) / 176);
    final noAxes = await _view(t, model, camera);
    final axes = await _view(t, model, camera, axes: true);
    final sites = Projection3(model, camera, 400, 400).atoms(model, .55);
    var changed = 0, covered = 0;
    for (var i = 0; i < axes.length; i += 4) {
      if (axes[i] == noAxes[i] &&
          axes[i + 1] == noAxes[i + 1] &&
          axes[i + 2] == noAxes[i + 2] &&
          axes[i + 3] == noAxes[i + 3]) continue;
      changed++;
      final x = (i ~/ 4) % 400, y = i ~/ 1600;
      if (sites.any((p) =>
          math.pow(p.x - x - .5, 2) + math.pow(p.y - y - .5, 2) <
          p.r * p.r)) covered++;
    }
    expect(changed, greaterThan(450));
    expect(covered, 0);
  });

  testWidgets(
      'Actual pixel and click agree where a larger sphere hides a nearer centre',
      (t) async {
    final g = StructGeometry(const [
      Atom3('O', 2, 2, 1.8, 1.6, red),
      Atom3('Si', 2, 2, 2, .3, green),
    ], [], [], cube());
    final c = Camera3(yaw: 0, pitch: 0);
    final picks = <int>[];
    final pixels = await _view(t, g, c, onPick: picks.add);
    expect(rgb(pixels, 200, 200), [255, 0, 0]);
    await t.tapAt(t.getTopLeft(find.byKey(_canvas)) + const Offset(200, 200));
    await t.pump();
    expect(picks, [0]);
    final selected = await _view(t, g, c, order: [1]);
    // A hidden, table-selected site must not decorate the front one.
    expect(selected, orderedEquals(pixels));
  });

  testWidgets(
      'Intersecting marker silhouette follows ray/sphere roots during perspective rotation',
      (t) async {
    final g = StructGeometry(const [
      Atom3('O', 1.74, 2.1, 1.93, 1.55, red),
      Atom3('Si', 2.35, 2, 2.16, 1.11, green),
    ], [], [], cube());
    var tested = 0, hidden = 0;
    for (final perspective in [true, false]) {
      for (var step = 0; step < 6; step++) {
        final c = Camera3(
            yaw: step * .78,
            pitch: -.24 + step * .17,
            roll: -.4 + step * .3,
            perspective: perspective,
            panX: .09,
            panY: -.05,
            zoom: 1.6);
        final pixels = await _view(t, g, c);
        final f = Projection3(g, c, 400, 400, radiusScale: .55);
        final pts = f.atoms(g, .55);
        for (var y = 110; y <= 250; y += 4) {
          for (var x = 164; x <= 310; x += 4) {
            final visible = <(int, double)>[];
            for (final p in pts) {
              final u = x + .5 - p.x, v = y + .5 - p.y;
              if (u * u + v * v > math.pow(p.r - 2.5, 2)) continue;
              final surface =
                  p.depth * f.scale + math.sqrt(p.r * p.r - u * u - v * v);
              visible.add((p.index, surface));
            }
            if (visible.length < 2 || (visible[0].$2 - visible[1].$2).abs() < 3)
              continue;
            final front =
                visible[0].$2 > visible[1].$2 ? visible[0].$1 : visible[1].$1;
            if (front != pts.last.index) hidden++;
            final color = rgb(pixels, x, y);
            expect(color[front], greaterThan(220),
                reason: 'step $step, $x, $y, perspective $perspective');
            expect(pickProjected(pts, x + .5, y + .5), front);
            tested++;
          }
        }
      }
    }
    expect(tested, greaterThan(500));
    expect(hidden, greaterThan(50));
  });

  testWidgets(
      'A–B segment behind an intervening atom is clipped; rotation reveals it',
      (t) async {
    final g = StructGeometry(const [
      Atom3('O', .45, 2, 1.2, .4, red),
      Atom3('O', 3.55, 2, 1.2, .4, red),
      Atom3('Si', 2, 2, 2.8, .9, green),
    ], [], [], cube());
    final c = Camera3(yaw: 0, pitch: 0);
    final behind = await _view(t, g, c, order: [0, 1]);
    expect(rgb(behind, 200, 200), [0, 255, 0]);
    c.yaw = math.pi;
    final front = await _view(t, g, c, order: [0, 1]);
    final color = rgb(front, 200, 200);
    expect(color[2], greaterThan(color[1]));
  });

  testWidgets('A–B segment behind a coordination face receives the face tint',
      (t) async {
    final g = StructGeometry(const [
      Atom3('O', .45, 2, 1.2, .4, red),
      Atom3('O', 3.55, 2, 1.2, .4, red)
    ], [], [
      MolPoly('Si', 0, green, const [
        [
          [.4, .4, 2.7],
          [3.6, .4, 2.7],
          [2, 3.6, 2.7]
        ]
      ])
    ], cube());
    final c = Camera3(yaw: 0, pitch: 0);
    final back = rgb(await _view(t, g, c, order: [0, 1]), 200, 200);
    c.yaw = math.pi;
    final front = rgb(await _view(t, g, c, order: [0, 1]), 200, 200);
    expect(back[1], greaterThan(front[1] + 10));
    expect(back[2], lessThan(front[2]));
  });
}
