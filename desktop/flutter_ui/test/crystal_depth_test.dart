import 'dart:math' as math;
import 'dart:typed_data';
import 'dart:ui' as ui;
import 'dart:io';

import 'package:crystal_ui/ui/mol3d.dart';
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter_test/flutter_test.dart';

const red = 0xffff0000;
const green = 0xff00ff00;
CrystalCell cube() => CrystalCell.fromJson({
      'cell': [4, 4, 4, 90, 90, 90],
      'cell_corners': [
        for (final x in [0, 4])
          for (final y in [0, 4])
            for (final z in [0, 4]) [x, y, z]
      ]
    })!;
const vertices = <List<double>>[
  [.5, .5, 2],
  [3.5, .5, 2],
  [2, 3.5, 2]
];

Future<Uint8List> draw(WidgetTester t, StructGeometry g, Camera3 cam,
    {StructStyle style = StructStyle.wireframe,
    bool axes = false,
    String? imageName}) async {
  const key = Key('render');
  await t.pumpWidget(Center(
      child: RepaintBoundary(
          key: key,
          child: SizedBox.square(
              dimension: 400,
              child: ColoredBox(
                  color: Colors.white,
                  child: Struct3View(
                      geometry: g,
                      camera: cam,
                      style: style,
                      showAxes: axes))))));
  final layer = t.renderObject<RenderRepaintBoundary>(find.byKey(key));
  final result = await t.runAsync(() async {
    final img = await layer.toImage();
    try {
      if (imageName != null && const bool.fromEnvironment('CAPTURE_521')) {
        final png = await img.toByteData(format: ui.ImageByteFormat.png);
        await File('build/$imageName.png')
            .writeAsBytes(png!.buffer.asUint8List());
      }
      return (await img.toByteData(format: ui.ImageByteFormat.rawRgba))!
          .buffer
          .asUint8List();
    } finally {
      img.dispose();
    }
  });
  return result!;
}

List<int> rgb(Uint8List data, int x, int y) {
  final n = (400 * y + x) * 4;
  return data.sublist(n, n + 3);
}

void main() {
  test('asymmetric crystal has fixed orbit, scale and registered face vertices',
      () {
    final g = StructGeometry([
      for (final p in vertices) Atom3('O', p[0], p[1], p[2], .29, red),
      const Atom3('O', 0, .1, .1, .9, red)
    ], [], [
      MolPoly('Si', 0, green, [vertices])
    ], cube());
    final cam = Camera3(panX: .1, panY: -.04, zoom: 1.3);
    final initial = Projection3(g, cam, 640, 400);
    for (var i = 0; i < 150; i++) {
      cam.drag(7, math.sin(i * .1) * 5);
      final frame = Projection3(g, cam, 640, 400);
      expect(frame.scale, closeTo(initial.scale, 1e-10));
      expect(
          (frame.screen(frame.rotate([2, 2, 2])) - const Offset(384, 184))
              .distance,
          lessThan(1e-9));
      final face = projectPolyFaces(g, cam, 640, 400, projection: frame).single;
      final sites = frame.atoms(g, .55);
      for (var j = 0; j < 3; j++) {
        final p = sites.firstWhere((p) => p.index == j);
        expect((Offset(p.x, p.y) - face.pts[j]).distance, lessThan(1e-9));
        expect(p.depth * frame.scale, closeTo(face.z[j], 1e-9));
      }
    }
  });
  testWidgets(
      'front cell edge and bond pass before a site, rear ones stay hidden',
      (t) async {
    final c = Camera3(yaw: 0, pitch: 0);
    final g = StructGeometry(const [
      Atom3('O', 2, 0, 2, .85, red),
      Atom3('O', 2, 2, 2, .85, red),
      Atom3('Si', 0, 2, 1, .2, green),
      Atom3('Si', 4, 2, 1, .2, green)
    ], [
      Bond3(2, 3)
    ], [], cube());
    final f = Projection3(g, c, 400, 400);
    final front = await draw(t, g, c);
    final y = f.screen(f.rotate([2, 0, 2])).dy.floor();
    expect(rgb(front, 200, y)[1], greaterThan(15));
    expect(rgb(front, 200, 200)[1], greaterThan(100));
    c.yaw = math.pi;
    final back = await draw(t, g, c);
    final unbonded = await draw(t, StructGeometry(g.atoms, [], [], g.cell), c);
    // Compare against the lit sphere rather than an unshaded RGB swatch.
    expect(rgb(back, 200, 200), rgb(unbonded, 200, 200));
    expect(rgb(back, 200, y)[1], greaterThan(15));
  });
  testWidgets(
      'translucent face covers rear atom only, even after pan and rotation',
      (t) async {
    final g = StructGeometry(const [
      Atom3('O', 2, 2, 2.6, .5, red)
    ], [], [
      MolPoly('Si', 0, green, [vertices])
    ], cube());
    final c = Camera3(yaw: 0, pitch: 0);
    final first = await draw(t, g, c, style: StructStyle.polyhedra);
    expect(rgb(first, 200, 200)[1], greaterThan(20));
    c.yaw = math.pi;
    c.panX = .125;
    c.panY = -.25;
    final second = await draw(t, g, c, style: StructStyle.polyhedra);
    expect(rgb(second, 250, 100), [255, 0, 0]);
    expect(
        pickProjected(
            projectGeometry(g, c, 400, 400, radiusScale: .55), 250, 100),
        0);
  });
  testWidgets('oblique face intersects a sphere without hiding the near cap',
      (t) async {
    const tri = <List<double>>[
      [.5, .5, .5],
      [3.5, .5, 3.5],
      [2, 3.5, 2]
    ];
    final g = StructGeometry(const [
      Atom3('O', 2, 2, 2, 1, red)
    ], [], [
      MolPoly('Si', 0, green, [tri])
    ], cube());
    final c = Camera3(yaw: 0, pitch: 0);
    final pic = await draw(t, g, c,
        style: StructStyle.polyhedra, imageName: 'poly-521');
    expect(rgb(pic, 177, 200)[1], greaterThan(20));
    expect(rgb(pic, 200, 200), [255, 0, 0]);
    expect(rgb(pic, 223, 200), [255, 0, 0]);
  });
  testWidgets('a b labels and compass leave the occupied corner readable',
      (t) async {
    final g = StructGeometry([
      for (final p in const [
        [0, 0, 0],
        [0, 2, 2],
        [1, 1, 3],
        [1, 3, 1],
        [2, 0, 2],
        [2, 2, 0],
        [3, 1, 1],
        [3, 3, 3]
      ])
        Atom3('Si', p[0].toDouble(), p[1].toDouble(), p[2].toDouble(), .48,
            0xffedc59b)
    ], [], [], cube());
    final c = Camera3(yaw: 1.43, pitch: .10);
    final pic = await draw(t, g, c,
        axes: true, style: StructStyle.ballStick, imageName: 'si-521');
    final p = projectGeometry(g, c, 400, 400).firstWhere((x) => x.index == 2);
    final bare = await draw(t, g, c, style: StructStyle.ballStick);
    var markerPixels = 0;
    for (final atom in projectGeometry(g, c, 400, 400)) {
      for (int y = (atom.y - atom.r).floor(); y <= atom.y + atom.r; y++) {
        for (int x = (atom.x - atom.r).floor(); x <= atom.x + atom.r; x++) {
          if ((Offset(x + .5, y + .5) - Offset(atom.x, atom.y)).distance >
              atom.r - 1) continue;
          final color = rgb(pic, x, y);
          if (color.join(',') != rgb(bare, x, y).join(',') &&
              color.every((n) => n > 249)) markerPixels++;
        }
      }
    }
    expect(markerPixels, 0);
    expect(pickProjected(projectGeometry(g, c, 400, 400), p.x, p.y), p.index);
  });
}
