// Synthetic models only. Camera-space coordinates here come from a separate
// rotation matrix and a ray from the eye to the plane through the cell centre.
import 'dart:math' as math;
import 'dart:typed_data';
import 'dart:ui' as ui;

import 'package:crystal_ui/ui/mol3d.dart';
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter_test/flutter_test.dart';

typedef _Point = List<double>;

const _red = 0xffff0000, _green = 0xff00ff00, _blue = 0xff0000ff;
const _zero = <double>[0, 0, 0];
const _pivot = <double>[2.5, -3.25, 1.75];
const _side = 400.0;
const _size = Size.square(_side);
const _surface = Key('perspective-test-surface');
const _tolerance = 1e-8;

class _Reference {
  _Reference(Camera3 camera, Size size, double radius,
      {this.origin = _zero, double padding = 24}) {
    final matrix = Matrix4.identity()
      ..rotateZ(camera.roll)
      ..rotateX(camera.pitch)
      ..rotateY(camera.yaw);
    rotation = matrix.storage;
    final halfWidth = camera.perspective ? 4 * radius / math.sqrt(15) : radius;
    eyeZ = camera.perspective ? 4 * radius : null;
    scale = camera.zoom * (size.shortestSide / 2 - padding) / halfWidth;
    centre = size.center(Offset.zero) +
        Offset(size.width * camera.panX, size.height * camera.panY);
  }

  final _Point origin;
  late final Float64List rotation;
  late final double? eyeZ;
  late final double scale;
  late final Offset centre;

  ({Offset at, double depth, double pixels}) project(_Point v) {
    double axis(int i) =>
        rotation[i] * (v[0] - origin[0]) +
        rotation[i + 4] * (v[1] - origin[1]) +
        rotation[i + 8] * (v[2] - origin[2]);
    final z = axis(2), eye = eyeZ;
    final fraction = eye == null ? 1.0 : -eye / (z - eye);
    return (
      at: centre + Offset(axis(0), -axis(1)) * (fraction * scale),
      depth: z * fraction,
      pixels: fraction * scale
    );
  }
}

// a=(6,0,0), b=(2,4,0), c=(1,1,4). The longest diagonal has length √122.
// Every corner is also an atom. Three of them form a polyhedron face.
StructGeometry _skewCell() {
  double degrees(double cosine) => math.acos(cosine) * 180 / math.pi;
  final corners = [
    for (final a in [-.5, .5])
      for (final b in [-.5, .5])
        for (final c in [-.5, .5])
          [
            _pivot[0] + 6 * a + 2 * b + c,
            _pivot[1] + 4 * b + c,
            _pivot[2] + 4 * c
          ],
  ];
  final cell = CrystalCell.fromJson({
    'cell': [
      6,
      math.sqrt(20),
      math.sqrt(18),
      degrees(6 / math.sqrt(360)),
      degrees(1 / math.sqrt(18)),
      degrees(2 / math.sqrt(20))
    ],
    'cell_corners': corners,
  })!;
  return StructGeometry([
    for (final p in corners) Atom3('O', p[0], p[1], p[2], .25, _red)
  ], const [], [
    MolPoly('Si', 0, _green, [
      [corners[0], corners[4], corners[3]]
    ])
  ], cell);
}

CrystalCell _cube() => CrystalCell.fromJson({
      'cell': [4, 4, 4, 90, 90, 90],
      'cell_corners': [
        for (final x in [-2, 2])
          for (final y in [-2, 2])
            for (final z in [-2, 2]) [x, y, z],
      ],
    })!;

void _orbit(bool perspective) {
  final g = _skewCell();
  const padding = 17.5;
  var maxForeshortening = 0.0;
  for (var i = 0; i < 144; i++) {
    final c = Camera3(
        yaw: .29 + i * math.pi / 72,
        pitch: 1.5 * math.sin(i * .113),
        roll: .35 * math.cos(i * .26),
        perspective: perspective,
        panX: .18 * math.sin(i * .21),
        panY: -.13 * math.cos(i * .14),
        zoom: [.5, 1.0, 1.8, 4.3][i % 4]);
    final size = i.isEven ? const Size(703, 421) : const Size(421, 703);
    final marker = [.55, 1.0, 1.55][i % 3];
    final radius = math.sqrt(122) / 2 + .25 * math.max(1.0, marker);
    final reference =
        _Reference(c, size, radius, origin: _pivot, padding: padding);
    final frame = Projection3(g, c, size.width, size.height,
        padding: padding, radiusScale: marker);
    final sites = projectGeometry(g, c, size.width, size.height,
        padding: padding, radiusScale: marker);
    final face =
        projectPolyFaces(g, c, size.width, size.height, projection: frame)
            .single;
    expect(frame.scale, closeTo(reference.scale, _tolerance));
    expect((frame.screen(frame.rotate(_pivot)) - reference.centre).distance,
        lessThan(_tolerance),
        reason: 'Orbit centre at view $i');
    for (final p in sites) {
      final vertex = g.cell!.corners[p.index];
      final ref = reference.project(vertex);
      final pos = Offset(p.x, p.y);
      final rotated = frame.rotate(vertex);
      final why = 'View $i, site ${p.index}';
      expect((pos - ref.at).distance, lessThan(_tolerance), reason: why);
      expect(p.depth, closeTo(ref.depth, _tolerance), reason: why);
      expect(p.r, closeTo(math.max(1.6, .25 * marker * ref.pixels), _tolerance),
          reason: why);
      expect((frame.screen(rotated) - pos).distance, lessThan(_tolerance),
          reason: why);
      final j = const [0, 4, 3].indexOf(p.index);
      if (j >= 0) {
        expect((face.pts[j] - pos).distance, lessThan(_tolerance), reason: why);
        expect(face.z[j], closeTo(reference.scale * ref.depth, _tolerance),
            reason: why);
      }
    }

    // A fixed fraction along the direct a axis has a different screen-space
    // fraction under perspective. Depth for clipping is affine in the latter.
    const t = .37;
    final a = g.cell!.corners[0], b = g.cell!.corners[4];
    final point = [for (var k = 0; k < 3; k++) a[k] + (b[k] - a[k]) * t];
    final xy = reference.project(point).at;
    final delta = face.pts[1] - face.pts[0];
    final u = (xy - face.pts[0]).distance / delta.distance;
    maxForeshortening = math.max(maxForeshortening, (u - t).abs());
    expect((face.pts[0] + delta * u - xy).distance, lessThan(_tolerance));
    expect(frame.pixelDepth(frame.rotate(point)),
        closeTo((1 - u) * face.z[0] + u * face.z[1], _tolerance),
        reason: 'Projected edge depth at view $i');
  }
  expect(
      maxForeshortening, perspective ? greaterThan(.03) : lessThan(_tolerance));
}

void main() {
  for (final perspective in [false, true]) {
    final kind = perspective ? 'Perspective' : 'Orthographic';
    test('$kind registers crystal vertices, faces and depths over 144 views',
        () => _orbit(perspective));

    test('$kind keeps a molecule without a cell at a fixed orbit scale', () {
      final g = StructGeometry(const [
        Atom3('C', -4, 0, 0, .4, _red),
        Atom3('C', 4, 0, 0, .4, _green),
      ], const []);
      final c = Camera3(perspective: perspective, panX: -.12, panY: .07);
      final radius = 4.0 + .4 * StructStyle.spaceFill.radiusScale;
      final base = _Reference(c, _size, radius).scale;
      for (var i = 0; i < 128; i++) {
        c.yaw = i * math.pi / 64;
        c.pitch = math.sin(c.yaw);
        final marker =
            StructStyle.values[i % StructStyle.values.length].radiusScale;
        final frame = Projection3(g, c, _side, _side, radiusScale: marker);
        expect(frame.scale, closeTo(base, _tolerance));
        final ref = _Reference(c, _size, radius).project(const [4, 0, 0]);
        final point = frame.atoms(g, marker).singleWhere((a) => a.index == 1);
        expect(
            (Offset(point.x, point.y) - ref.at).distance, lessThan(_tolerance));
        expect(point.r, closeTo(.4 * marker * ref.pixels, _tolerance));
      }
    });

    test('$kind resolves depth ties and bounds the picking margin', () {
      final c = Camera3(yaw: 0, pitch: 0, perspective: perspective, zoom: 2);
      final g = StructGeometry(const [
        Atom3('O', 0, 0, 1, .3, _red),
        Atom3('C', 0, 0, -1, .6, _green),
        Atom3('Si', 0, 0, 1, .3, _blue),
      ], const [], const [], _cube());
      final pts = projectGeometry(g, c, _side, _side);
      expect(pts.map((p) => p.index), [1, 0, 2]);
      expect(pickProjected(pts, 200, 200), 2);
      // The front atom's margin must not steal the rear atom's exposed rim.
      expect(pickProjected(pts, 200 + pts.last.r + 1, 200), 1);
      expect(pickProjected(pts, 200 + pts.first.r + 2, 200), 1);
      expect(pickProjected(pts, 200 + pts.first.r + 4, 200), isNull);
    });
  }

  test('Picking near the rim cannot select a hidden or offscreen site', () {
    const pts = [Projected(0, 102, 100, 1.6, 0), Projected(1, 100, 100, 4, 1)];
    expect(pickProjected(pts,104.5,100), 1);
    expect(pickProjected(pts,105.5,100), isNull);
    const viewport = Size(200,200);
    const edge = [Projected(0, -2, 100, 1.6, 0), Projected(1, 8, 100, 4, 1)];
    expect(pickProjected(edge, .5, 100, viewport: viewport), isNull);
    expect(pickProjected(edge, 3, 100, viewport: viewport), 1);
    expect(pickProjected(edge, 8, 100, viewport: viewport), 1);
    expect(pickProjected(edge, -2, 100, viewport: viewport), isNull);
    expect(pickProjected(const [Projected(0,-1,100,2,0)],.5,100, viewport:viewport), 0);
  });

  test('A face parallel to the optical axis can be seen off axis', () {
    const face = <_Point>[
      [1, -1, -2],
      [1, 1, -2],
      [1, 0, 2]
    ];
    final g = StructGeometry(const [
      Atom3('Si', 0, 0, 0, .2, _red)
    ], const [], [
      MolPoly('Si', 0, _green, [face])
    ]);
    final c = Camera3(yaw: 0, pitch: 0);
    expect(projectPolyFaces(g, c, _side, _side), isEmpty);
    c.perspective = true;
    final projected = projectPolyFaces(g, c, _side, _side).single;
    // Normal +X, observed from x=0. Mirroring the plane to -X swaps
    // front and rear even though the world normal is unchanged.
    expect(projected.facesViewer, isFalse);
    final other = StructGeometry(g.atoms, const [], [
      MolPoly('Si',0,_green, [[for(final p in face) [-p[0],p[1],p[2]]]])
    ]);
    expect(projectPolyFaces(other, c, _side, _side).single.facesViewer, isTrue);
    final reference = _Reference(c, _size, math.sqrt(6));
    for (final (i, v) in face.indexed) {
      expect((projected.pts[i] - reference.project(v).at).distance,
          lessThan(_tolerance));
    }
    // The last vertex is on +Z, closer to the observer. Its equal positive
    // lateral offset is therefore magnified more than both rear vertices.
    expect(projected.pts.last.dx, greaterThan(projected.pts.first.dx));
  });

  test('Published +a, +b, +c views: same up, front site, and handedness', () {
    final g = _skewCell();
    final cell = g.cell!;
    final c = Camera3();
    for (final axis in [0, 1, 2]) {
      c.alignAxis(cell, axis);
      final frame = Projection3(g, c, _side, _side);
      final up = frame.rotate(cell.vector(axis == 2 ? 1 : 2));
      expect(up[0], closeTo(0, 1e-9));
      expect(up[1], greaterThan(0));
      final vector = cell.vector(axis);
      final front = frame.rotate(vector);
      expect(front[2], greaterThan(0));
      final near = CrystalCell.axisBits[axis];
      final p = frame.screen(frame.rotate(cell.corners.first));
      final pts = projectGeometry(g, c, _side, _side);
      expect(pickProjected(pts, p.dx, p.dy), near,
          reason: 'Looking from positive axis $axis, not through origin');
      final basis = List.generate(3, (i) => frame.rotate(cell.vector(i)));
      final a = basis[0], b = basis[1], z = basis[2];
      final volume = a[0]*(b[1]*z[2]-b[2]*z[1]) +
          a[1]*(b[2]*z[0]-b[0]*z[2]) + a[2]*(b[0]*z[1]-b[1]*z[0]);
      expect(volume, closeTo(96, 1e-8), reason: 'Rigid right-handed rotation');
    }
    c.reset();
    expect(c.roll, 0);
  });

  test('Axis alignment and reset restore orthographic framing', () {
    final g = _skewCell();
    final c = Camera3();
    for (final axis in [0, 1, 2]) {
      c
        ..perspective = true
        ..panX = .25
        ..panY = -.2
        ..zoom = 3;
      c.alignAxis(g.cell!, axis);
      expect(c.perspective, isFalse);
      expect([c.panX, c.panY, c.zoom], [0, 0, 1]);
      final frame = Projection3(g, c, _side, _side);
      final first = frame.screen(frame.rotate(g.cell!.corners.first));
      final last = frame
          .screen(frame.rotate(g.cell!.corners[CrystalCell.axisBits[axis]]));
      expect((first - last).distance, lessThan(_tolerance));
    }
    c
      ..perspective = true
      ..panX = -.125
      ..zoom = 4
      ..reset();
    expect(c.perspective, isFalse);
    expect([c.yaw, c.pitch, c.panX, c.panY, c.zoom], [.6, .35, 0, 0, 1]);
  });

  test(
      'Malformed coordinates, radii and triangle vertices fail before projection',
      () {
    const first = {'index': 0, 'x': 1, 'y': 2, 'z': 3};
    for (final bad in <Map<String, dynamic>>[
      {'y': 2, 'z': 3},
      {'x': 1, 'z': 3},
      {'x': 1, 'y': 2},
      {'x': 1, 'y': '2', 'z': 3},
      {'x': double.nan, 'y': 2, 'z': 3},
      {'x': 1, 'y': double.negativeInfinity, 'z': 3},
      for (final radius in [0, -1, double.infinity])
        {'x': 1, 'y': 2, 'z': 3, 'r': radius},
    ]) {
      expect(
          () => StructGeometry.fromJson({
                'atoms': [first, bad]
              }),
          throwsFormatException,
          reason: '$bad');
    }
    for (final bad in [
      [
        [1, 2, 3],
        [4, 5, 6]
      ],
      [
        [1, 2, 3],
        [4, 5],
        [7, 8, 9]
      ],
      [
        [1, 2, 3],
        [4, 5, 6],
        [7, 8, double.infinity]
      ],
    ]) {
      expect(
          () => StructGeometry.fromJson({
                'atoms': [first],
                'polys': [
                  {
                    'faces': [bad]
                  }
                ]
              }),
          throwsFormatException);
    }
  });

  testWidgets(
      'Changing only projection moves both the painted marker and its hit target',
      (t) async {
    const point = <double>[1.8, .9, 2];
    final g = StructGeometry(
        const [Atom3('O', 1.8, .9, 2, .18, _red)], const [], const [], _cube());
    final c = Camera3(yaw: 0, pitch: 0);
    final picks = <int>[];
    Offset position() => _Reference(c, _size, math.sqrt(12)).project(point).at;
    final parallel = position();
    await _mount(t, g, c, picks: picks);
    expect(_rgb(await _pixels(t), parallel), [255, 0, 0]);

    // Retain the same scene and mutable camera to exercise repaint invalidation.
    c.perspective = true;
    final pinhole = position();
    expect((parallel - pinhole).distance, greaterThan(12));
    await _mount(t, g, c, picks: picks);
    final pixels = await _pixels(t);
    expect(_rgb(pixels, parallel), [255, 255, 255]);
    expect(_rgb(pixels, pinhole), [255, 0, 0]);
    final origin = t.getTopLeft(find.byType(Struct3View));
    await t.tapAt(origin + parallel);
    await t.pump();
    expect(picks, isEmpty);
    await t.tapAt(origin + pinhole);
    await t.pump();
    expect(picks, [0]);
  });

  testWidgets('A tilted perspective bond crosses in front of a rear site only',
      (t) async {
    // The physical midpoint of this diagonal projects to the image centre.
    // Interpolating unprojected Z values there would put the bond behind
    // the atom instead of in front of it.
    final g = StructGeometry(const [
      Atom3('O', 0, 0, -.16, .2, _red),
      Atom3('Si', -2, 0, -2, .15, _green),
      Atom3('Si', 2, 0, 2, .15, _green),
    ], const [
      Bond3(1, 2)
    ], const [], _cube());
    final c =
        Camera3(yaw: 0, pitch: 0, perspective: true, panX: .125, panY: -.1);
    await _mount(t, g, c, style: StructStyle.wireframe);
    const at = Offset(250, 160);
    final front = _rgb(await _pixels(t), at);
    expect(front[1], greaterThan(100));
    c.yaw = math.pi;
    await _mount(t, g, c, style: StructStyle.wireframe);
    final behind = _rgb(await _pixels(t), at);
    expect(behind, [255, 0, 0]);
  });

  testWidgets(
      'Perspective face shades the rear site and leaves the near site visible',
      (t) async {
    const tri = <_Point>[
      [-2, -1.5, 0],
      [0, 2, 0],
      [2, -1.5, 0]
    ];
    final g = StructGeometry(const [
      Atom3('O', -.6, 0, -.85, .4, _red),
      Atom3('O', .6, 0, .85, .4, _red),
    ], const [], [
      MolPoly('Si', 0, _green, [tri])
    ], _cube());
    for (final turn in [false, true]) {
      final c = Camera3(
          yaw: turn ? math.pi : 0,
          pitch: 0,
          perspective: true,
          panX: -.125,
          panY: .075,
          zoom: 1.4);
      await _mount(t, g, c);
      final data = await _pixels(t);
      final reference = _Reference(c, _size, math.sqrt(12));
      for (final (i, atom) in g.atoms.indexed) {
        final at = reference.project([atom.x, atom.y, atom.z]).at;
        final pixel = _rgb(data, at);
        if (i == (turn ? 0 : 1)) {
          expect(pixel, [255, 0, 0]);
        } else {
          expect(pixel[1], greaterThan(20));
          expect(pixel[0], lessThan(235));
        }
      }
    }
  });

  testWidgets(
      'Perspective picks follow the painted front site, including after rotation and view recovery',
      (t) async {
    final g = StructGeometry(const [
      Atom3('O', 0, 0, .9, .32, _red),
      Atom3('Si', 0, 0, -.9, .32, _blue),
      Atom3('O', -1.25, 1.1, .85, .24, _green),
      Atom3('O', 1.25, -1.1, -.85, .24, _green),
    ], const [], const [], _cube());
    final c =
        Camera3(yaw: 0, pitch: 0, perspective: true, panX: .125, panY: -.1);
    final picks = <int>[];
    final canvas = find.byType(Struct3View);
    final reset = find.byKey(const Key('restore-structure-view'));
    await _mount(t, g, c, picks: picks);
    final origin = t.getTopLeft(canvas);
    const middle = Offset(250, 160);
    expect(_rgb(await _pixels(t), middle), [255, 0, 0]);

    Future<void> pick(int index) async {
      final a = g.atoms[index];
      final at =
          _Reference(c, _size, math.sqrt(12)).project([a.x, a.y, a.z]).at;
      await t.tapAt(origin + at);
      await t.pump();
      expect(picks.last, index);
    }

    await pick(2);
    await pick(0);
    c.yaw = math.pi;
    await _mount(t, g, c, picks: picks);
    // The measured path is painted through the centre. Sample inside the
    // new foreground disk, away from its horizontal and diagonal overlays.
    expect(_rgb(await _pixels(t), middle + const Offset(0, 5)), [0, 0, 255]);
    await pick(3);
    await pick(1);
    expect(t.widget<Struct3View>(canvas).order, [2, 0, 3, 1]);
    c.panX = 1;
    await _mount(t, g, c, picks: picks);
    expect(reset, findsOneWidget);
    await t.tap(reset);
    await t.pumpAndSettle();
    expect(reset, findsNothing);
    expect(c.perspective, isFalse);
    expect(c.panX, 0);
    expect(t.widget<Struct3View>(canvas).order, [2, 0, 3, 1]);
    expect(t.takeException(), isNull);
  });
}

Future<void> _mount(WidgetTester t, StructGeometry geometry, Camera3 camera,
    {StructStyle style = StructStyle.polyhedra, List<int>? picks}) async {
  await t.pumpWidget(MaterialApp(
    home: Scaffold(
      body: Center(
        child: RepaintBoundary(
          key: _surface,
          child: SizedBox.square(
            dimension: _side,
            child: ColoredBox(
              color: Colors.white,
              child: StatefulBuilder(
                  builder: (context, update) => Struct3View(
                        geometry: geometry,
                        camera: camera,
                        style: style,
                        showAxes: false,
                        showCell: false,
                        order: picks == null ? const [] : List<int>.of(picks),
                        selected: picks?.toSet() ?? const <int>{},
                        onPick: picks == null
                            ? null
                            : (index) => update(() => picks.add(index)),
                        onReset: () => update(camera.reset),
                      )),
            ),
          ),
        ),
      ),
    ),
  ));
  await t.pumpAndSettle();
}

// Sample the actual Flutter repaint layer. Keep all raster data in memory.
Future<Uint8List> _pixels(WidgetTester t) async {
  final surface = t.renderObject<RenderRepaintBoundary>(find.byKey(_surface));
  final data = await t.runAsync(() async {
    final image = await surface.toImage();
    try {
      final bytes =
          (await image.toByteData(format: ui.ImageByteFormat.rawRgba))!;
      return bytes.buffer.asUint8List(bytes.offsetInBytes, bytes.lengthInBytes);
    } finally {
      image.dispose();
    }
  });
  return data!;
}

List<int> _rgb(Uint8List data, Offset point) {
  final i = 4 * (_side.toInt() * point.dy.floor() + point.dx.floor());
  return data.sublist(i, i + 3);
}
