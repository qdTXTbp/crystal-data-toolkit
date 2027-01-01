// Pixel parity with the pre-optimization renderer, using only synthetic CIF
// coordinates. No screenshots, identifiers or test data leave memory.
import 'dart:async';
import 'dart:convert';
import 'dart:math' as math;
import 'dart:typed_data';
import 'dart:ui' as ui;

import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/crystal_sync.dart';
import 'package:flutter/foundation.dart' show listEquals;
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart' show LogicalKeyboardKey;
import 'package:flutter_test/flutter_test.dart';

Map<String, dynamic> _data({bool markers = false}) {
  const shapes = 'os^DvP<X>ph*';
  return {
    'projection': {
      'direction': '001',
      'span': 25.0,
      'camera': const CrystalPose().json,
      'legend': {
        'O': ['#4477aa', 'o'],
        'Si': ['#ee6677', 's'],
        if (markers)
          for (int i = 2; i < shapes.length; i++)
            'E$i': [i.isOdd ? '#339988' : '#aa3377', shapes[i]]
      },
      'panels': [
        {
          'atoms': [
            for (int i = 0; i < 1000; i++)
              [
                (i % 10 - 5) * 2.0,
                (i ~/ 10 % 10 - 5) * 2.0,
                (i ~/ 100 - 5) * 2.0,
                (i % 10 + i ~/ 10 % 10 + i ~/ 100).isEven ? 'Si' : 'O'
              ],
            if (markers) ...[
              // Exact depth ties, partially visible markers on each edge,
              // and fully off-screen sites. Keep the ties in the sort.
              for (int i = 2; i < shapes.length; i++) ...[
                [i * 1.8 - 12, 3.3, 12.0, 'E$i'],
                [i * 1.8 - 12, 12.52, 12.0, 'E$i'],
                [i * 1.8 - 12, -12.51, 12.0, 'E$i'],
                [12.54, i * 1.8 - 12, 12.0, 'E$i'],
                [-12.51, i * 1.8 - 12, 12.0, 'E$i'],
                [99.0, 99.0, 12.0, 'E$i'],
              ],
              [2.6, 3.3, 12.0, 'O'],
              [2.6, 3.3, 12.0, 'Si'],
            ]
          ],
          'corners': [
            for (int k = 0; k < 8; k++)
              [
                for (final bit in [1, 2, 4])
                  if ((k & bit) != 0) 10.0 else -10.0
              ]
          ]
        }
      ]
    },
    'rows': [
      {'样品': 'Synthetic', '文件': 'cell.cif'}
    ]
  };
}

Finder get _panel => find.byKey(const ValueKey('orbit-0'));
Finder get _canvas =>
    find.descendant(of: _panel, matching: find.byType(CustomPaint));
RenderCustomPaint _surface(WidgetTester t) =>
    t.renderObject<RenderCustomPaint>(_canvas);
CrystalPose _pose(WidgetTester t) =>
    (_surface(t).painter as dynamic).pose as CrystalPose;

Future<Uint8List> _pixels(ui.Image image) async {
  try {
    final bytes = (await image.toByteData(format: ui.ImageByteFormat.rawRgba))!;
    return bytes.buffer.asUint8List(bytes.offsetInBytes, bytes.lengthInBytes);
  } finally {
    image.dispose();
  }
}

Future<Uint8List> _render(
    CustomPainter painter, Size size, double dpr, Offset shift) async {
  final recorder = ui.PictureRecorder();
  final canvas = Canvas(recorder)
    ..scale(dpr)
    ..translate(shift.dx, shift.dy);
  canvas.save();
  painter.paint(canvas, size);
  canvas.restore();
  final picture = recorder.endRecording();
  try {
    return await _pixels(await picture.toImage(
        (size.width * dpr).ceil(), (size.height * dpr).ceil()));
  } finally {
    picture.dispose();
  }
}

Future<void> _compare(WidgetTester t, Map data, double dpr, String label,
    {Offset shift = Offset.zero}) async {
  final target = _surface(t);
  final size = target.size;
  final pose = _pose(t);
  final view = data['projection'] as Map;
  final cs = Theme.of(t.element(_canvas)).colorScheme;
  final baseline = _OriginalOrbit(view['panels'][0], view['legend'],
      25.0 / pose.zoom, pose, cs.onSurface, cs.surfaceContainerLow);
  final layer = t
      .element(_canvas)
      .findAncestorRenderObjectOfType<RenderRepaintBoundary>()!;
  expect(layer.size, size);
  expect(t.getSize(_panel), size);
  final side = size.shortestSide;
  expect(layer.paintBounds.contains(size.center(Offset.zero)), isTrue);
  expect(layer.paintBounds.longestSide, lessThanOrEqualTo(side + 2.00001));
  expect(layer.paintBounds.shortestSide, closeTo(side, 1e-9));
  final result = await t.runAsync(() async {
    // Read the real repaint layer, including its origin and clip. The second
    // path additionally exercises a fractional parent translation.
    final current = shift == Offset.zero
        ? await _pixels(await layer.toImage(pixelRatio: dpr))
        : await _render(target.painter!, size, dpr, shift);
    final expected = await _render(baseline, size, dpr, shift);
    if (!listEquals(expected, current)) {
      int first = 0;
      while (first < math.min(expected.length, current.length) &&
          expected[first] == current[first]) {
        first++;
      }
      throw StateError(
          '$label differs at RGBA byte $first of ${expected.length}, actual ${current.length}');
    }
    return expected.length ~/ 4;
  });
  expect(result, (size.width * dpr).ceil() * (size.height * dpr).ceil());
  debugPrint('Orbit $label DPR $dpr · $size · $result pixels · 0 changed');
}

void main() {
  testWidgets('Linked views roll back cancelled drags without overwriting a newer pose',
      (t) async {
    final data = _data();
    final sent = <Map>[];
    Widget app([Map? camera]) => MaterialApp(
        home: Scaffold(
            body: CrystalSync(
                data: data, remoteCamera: camera, onMotion: sent.add)));
    await t.pumpWidget(app());
    await t.pumpAndSettle();
    final start = _pose(t);
    for (final escape in [true, false]) {
      final g = await t.startGesture(t.getCenter(_panel));
      await g.moveBy(const Offset(50, 24));
      await t.pump();
      expect(_pose(t).yaw, isNot(start.yaw));
      if (escape) {
        await t.sendKeyEvent(LogicalKeyboardKey.escape);
        await g.moveBy(const Offset(50, 0));
        await g.up();
      } else {
        await g.cancel();
      }
      await t.pumpAndSettle();
      expect(_pose(t).json, start.json);
      expect(sent.last, start.json);
    }
    final g = await t.startGesture(t.getCenter(_panel));
    await g.moveBy(const Offset(36, 11));
    await t.pump();
    final count = sent.length;
    final fresh = const CrystalPose(yaw: 140, pitch: -12, zoom: 1.2).json;
    await t.pumpWidget(app(fresh));
    await g.moveBy(const Offset(12, 0));
    await g.cancel();
    await t.pumpAndSettle();
    expect(_pose(t).json, fresh);
    expect(sent.length, count);
  });

  testWidgets('A late view save cannot close a replacement crystal', (t) async {
    final saved = Completer<Map<String, dynamic>>();
    final first = _data(), next = _data();
    next['projection']['camera'] = const CrystalPose(yaw: 60).json;
    final current = ValueNotifier(first);
    addTearDown(current.dispose);
    await t.pumpWidget(MaterialApp(home: Builder(builder: (context) {
      return TextButton(
          onPressed: () => showDialog<void>(
              context: context,
              builder: (_) => ValueListenableBuilder(
                  valueListenable: current,
                  builder: (_, data, __) =>
                      CrystalSync(data: data, save: (_) => saved.future))),
          child: const Text('Show'));
    })));
    await t.tap(find.text('Show'));
    await t.pumpAndSettle();
    await t.tap(find.text('保存视角版本'));
    await t.pump();
    expect(find.byType(LinearProgressIndicator), findsOneWidget);
    current.value = next;
    await t.pump();
    saved.complete({'id': 'old-result'});
    await t.pumpAndSettle();
    expect(find.byType(LinearProgressIndicator), findsNothing);
    expect(_pose(t).yaw, 60);
  });

  testWidgets('New panel index order preserves the last marker on exact depth ties', (t) async {
    final data = _data(markers: true);
    data['projection']['depth_order'] = 'panel-index';
    await t.pumpWidget(MaterialApp(home: Scaffold(body: CrystalSync(data: data))));
    await t.pumpAndSettle();
    final painter = _surface(t).painter!;
    final pixels = await t.runAsync(() => _render(painter,
        const Size.square(800), 1, Offset.zero));
    final x = (400 + 2.6 * 32).floor(), y = (400 - 3.3 * 32).floor();
    final index = (800 * y + x) * 4;
    // Both O and Si occupy this site at depth 12.0. The last original
    // marker is Si, RGB ee6677, the same as the stable export order.
    expect(pixels!.sublist(index, index+3), [238,102,119]);
  });

  for (final spec in [
    (2.5, const Size(3168, 1812), Brightness.light, false),
    (1.25, const Size(612, 1206), Brightness.dark, true)
  ]) {
    final (dpr, physical, brightness, markers) = spec;
    testWidgets('Full gesture area and exact orbit pixels at $dpr', (t) async {
      t.view.physicalSize = physical;
      t.view.devicePixelRatio = dpr;
      addTearDown(t.view.resetPhysicalSize);
      addTearDown(t.view.resetDevicePixelRatio);
      final data = _data(markers: markers);
      final snapshot = jsonEncode(data);
      Map? saved;
      bool? published;
      await t.pumpWidget(MaterialApp(
          theme: buildTheme(
              brightness == Brightness.light ? Tok.light : Tok.dark,
              brightness),
          home: Scaffold(
              body: Builder(
                  builder: (ctx) => TextButton(
                      onPressed: () async {
                        final result =
                            await showDialog<(Map<String, dynamic>, bool)>(
                                context: ctx,
                                builder: (_) => CrystalSync(
                                    data: data,
                                    save: (request) async {
                                      saved = request;
                                      return {'id': 'output'};
                                    }));
                        published = result?.$2;
                      },
                      child: const Text('Open'))))));
      await t.tap(find.text('Open'));
      await t.pumpAndSettle();
      final slider = t.widget<Slider>(find.byType(Slider));
      final reset = t.widget<TextButton>(find.widgetWithText(TextButton, '复位'));
      final rect = t.getRect(_panel);
      final wide = rect.width > rect.height;
      expect(wide, !markers);
      expect(rect.longestSide, greaterThan(1.45 * rect.shortestSide));
      await _compare(t, data, dpr, 'grid');
      // Even the empty margins must accept mouse drag. Hover and a simple
      // tap do not change the pose, intercept elements or emit a selection.
      final from = wide
          ? rect.centerLeft + const Offset(12, 0)
          : rect.topCenter + const Offset(0, 12);
      final before = _pose(t);
      final mouse = await t.createGesture(kind: ui.PointerDeviceKind.mouse);
      await mouse.addPointer(location: from);
      await mouse.moveTo(from + const Offset(1, 1));
      await t.pump();
      await t.tapAt(from);
      await t.pumpAndSettle();
      expect(_pose(t), same(before));
      await mouse.down(from);
      await mouse.moveBy(const Offset(40, 18));
      await t.pump();
      await mouse.moveBy(const Offset(20, -8));
      await t.pump();
      await mouse.up();
      await mouse.removePointer();
      await t.pumpAndSettle();
      final moved = _pose(t);
      expect(moved.yaw, closeTo(33, 1e-9));
      expect(moved.pitch, closeTo(5.5, 1e-9));
      expect(t.widget<Slider>(find.byType(Slider)), same(slider));
      expect(t.widget<TextButton>(find.widgetWithText(TextButton, '复位')),
          same(reset));
      await _compare(t, data, dpr, 'rotate');
      slider.onChanged!(2.8);
      await t.pumpAndSettle();
      expect(_pose(t).zoom, 2.8);
      expect(t.widget<Slider>(find.byType(Slider)).value, 2.8);
      expect(find.textContaining('晶胞有裁切'), findsOneWidget);
      await _compare(t, data, dpr, 'cropped');
      await _compare(t, data, dpr, 'translated',
          shift: const Offset(-3.35, 1.65));
      final request = _pose(t).json;
      await t.ensureVisible(find.text('保存并出版'));
      await t.tap(find.text('保存并出版'));
      await t.pumpAndSettle();
      expect(saved?['camera'], request);
      expect(saved?['direction'], '001');
      expect(saved?['palette'], 'accessible');
      expect(published, isTrue);
      expect(jsonEncode(data), snapshot);
      expect(t.takeException(), isNull);
    }, variant: TargetPlatformVariant.only(TargetPlatform.windows));
  }
}

// Frozen reference: the previous local symbol, clipping, projection and drawing
// operations. Keep this independent of the production cache and culling logic.
Color _color(String hex) =>
    Color(0xff000000 | int.parse(hex.substring(1), radix: 16));

Path _symbol(String marker, double r) {
  if (marker == 'o')
    return Path()..addOval(Rect.fromCircle(center: Offset.zero, radius: r));
  if (marker == 's')
    return Path()
      ..addRect(Rect.fromCenter(
          center: Offset.zero, width: r * 1.8, height: r * 1.8));
  final n = const {
        '^': 3,
        'v': 3,
        '<': 3,
        '>': 3,
        'D': 4,
        'p': 5,
        'h': 6,
        'P': 12,
        'X': 12,
        '*': 10
      }[marker] ??
      4;
  final angle = math.pi *
      (const {'v': 1.0, '<': -.5, '>': .5, 'P': .25, 'X': .5}[marker] ?? 0.0);
  final vertices = <Offset>[];
  for (int i = 0; i < n; i++) {
    final a = angle + i * 2 * math.pi / n;
    final radius = r *
        (n == 10 && i.isOdd
            ? .45
            : n == 12 && i % 3 == 0
                ? .5
                : 1.0);
    vertices.add(Offset(math.sin(a) * radius, -math.cos(a) * radius));
  }
  return Path()..addPolygon(vertices, true);
}

class _OriginalOrbit extends CustomPainter {
  _OriginalOrbit(
      this.panel, this.legend, this.span, this.pose, this.ink, this.background);
  final Map panel, legend;
  final double span;
  final CrystalPose pose;
  final Color ink, background;
  @override
  void paint(Canvas canvas, Size size) {
    final side = size.shortestSide;
    if (side < 1) return;
    final rect = Rect.fromCenter(
        center: size.center(Offset.zero), width: side, height: side);
    canvas.clipRect(rect);
    final scale = side / span;
    final rotate = pose.transform();
    (Offset, double) project(List v) {
      final p = rotate(v);
      return (rect.center + Offset(p.$1 * scale, -p.$2 * scale), p.$3);
    }

    final paint = Paint()..color = background;
    canvas.drawRect(rect, paint);
    paint.color = ink.withValues(alpha: .6);
    final pts = [for (final p in panel['corners']) project(p).$1];
    for (int i = 0; i < pts.length; i++) {
      for (final bit in [1, 2, 4]) {
        if ((i & bit) == 0) canvas.drawLine(pts[i], pts[i | bit], paint);
      }
    }
    final radius = (scale * .14).clamp(2.0, 10.0);
    final styles = {
      for (final e in legend.entries)
        e.key: (_color(e.value[0]), e.value[1], _symbol(e.value[1], radius))
    };
    final atoms = [for (final p in panel['atoms']) (project(p), styles[p[3]]!)]
      ..sort((a, b) => a.$1.$2.compareTo(b.$1.$2));
    final edge = Paint()
      ..color = ink
      ..style = PaintingStyle.stroke
      ..strokeWidth = .65;
    for (final atom in atoms) {
      // Reuse one path per element and preserve the back-to-front draw order.
      final point = atom.$1.$1;
      paint.color = atom.$2.$1;
      switch (atom.$2.$2) {
        case 'o':
          canvas.drawCircle(point, radius, paint);
          canvas.drawCircle(point, radius, edge);
        case 's':
          final box = Rect.fromCenter(
              center: point, width: radius * 1.8, height: radius * 1.8);
          canvas.drawRect(box, paint);
          canvas.drawRect(box, edge);
        default:
          canvas.save();
          canvas.translate(point.dx, point.dy);
          canvas.drawPath(atom.$2.$3, paint);
          canvas.drawPath(atom.$2.$3, edge);
          canvas.restore();
      }
    }
    final step =
        math.pow(10, (math.log(span / 4) / math.ln10).floor()).toDouble();
    final bar = [1, 2, 5]
        .map((n) => step * n)
        .lastWhere((v) => v <= span / 4, orElse: () => step);
    final start =
        rect.bottomLeft + Offset(.04 * side, -math.max(12.0, .04 * side));
    final end = start + Offset(bar * scale, 0);
    canvas.drawLine(
        start,
        end,
        paint
          ..color = ink
          ..strokeWidth = 2);
    final title = TextPainter(
        text: TextSpan(
            text: '${double.parse(bar.toStringAsPrecision(5))} Å',
            style: TextStyle(
                fontSize: 12, color: ink, backgroundColor: background)),
        textDirection: TextDirection.ltr)
      ..layout();
    title.paint(canvas, end + Offset(5, -title.height / 2));
    title.dispose();
  }

  @override
  bool shouldRepaint(_OriginalOrbit old) =>
      old.panel != panel ||
      old.pose != pose ||
      old.span != span ||
      old.ink != ink ||
      old.background != background ||
      old.legend != legend;
}
