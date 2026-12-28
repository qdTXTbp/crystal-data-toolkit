part of 'mol3d.dart';

/// Corners have already been shifted to the atom centroid by view_geometry.
/// The server enumerates product((0,1), repeat=3), so a/b/c flip bits 4/2/1.
class CrystalCell {
  CrystalCell._(this.parameters, this.corners, this.summary);

  final List<double> parameters;
  final List<List<double>> corners;
  final Map<String, dynamic> summary;
  static const axisBits = [4, 2, 1];
  static const labels = ['a', 'b', 'c'];
  static const colors = [
    Color(0xFFCE374F),
    Color(0xFF008267),
    Color(0xFF185ED0)
  ];

  List<double> vector(int i) =>
      [for (var k = 0; k < 3; k++) corners[axisBits[i]][k] - corners.first[k]];
  static CrystalCell? fromJson(Map<String, dynamic> j) {
    List<double>? vectorOf(Object? row, int n) {
      if (row is! List ||
          row.length != n ||
          !row.every((v) => v is num && v.isFinite)) return null;
      return row.cast<num>().map((x) => x.toDouble()).toList(growable: false);
    }

    final cell = vectorOf(j['cell'], 6);
    if (cell == null ||
        cell.take(3).any((v) => v <= 0) ||
        cell.skip(3).any((v) => v <= 0 || v >= 180)) return null;
    final rows = j['cell_corners'];
    final corners = <List<double>>[];
    if (rows is List && rows.length == 8) {
      for (final row in rows) {
        final v = vectorOf(row, 3);
        if (v == null) {
          corners.clear();
          break;
        }
        corners.add(v);
      }
    }
    return CrystalCell._(cell, corners,
        (j['summary'] as Map?)?.cast<String, dynamic>() ?? const {});
  }
}

void _arrow(
    Canvas canvas, Offset start, Offset end, Color color, double width) {
  final v = end - start;
  final n = v.distance;
  if (n < 1) return;
  final dir = v / n;
  final perp = Offset(-dir.dy, dir.dx);
  final length = math.min(7.0, n * .35);
  final base = end - dir * length;
  final paint = Paint()
    ..color = color
    ..strokeCap = StrokeCap.round
    ..strokeWidth = width;
  canvas.drawLine(start, base, paint);
  final left = base + perp * length * .46, right = base - perp * length * .46;
  canvas.drawPath(
      Path()
        ..moveTo(end.dx, end.dy)
        ..lineTo(left.dx, left.dy)
        ..lineTo(right.dx, right.dy)
        ..close(),
      paint);
}

void _dotLabel(Canvas canvas, Offset at, String text, Color ink, Color paper,
    {double radius = 9}) {
  canvas.drawCircle(at, radius, Paint()..color = paper);
  final painter = TextPainter(
      text: TextSpan(
          text: text,
          style: TextStyle(
              fontFamily: Dim.font, fontFamilyFallback: Dim.fallback,
              fontSize: radius * 1.45,
              fontWeight: FontWeight.w800,
              color: ink,
              height: 1)),
      textDirection: TextDirection.ltr)
    ..layout();
  painter.paint(canvas, at - Offset(painter.width / 2, painter.height / 2));
  painter.dispose();
}

void _drawCell(Canvas canvas, Projection3 frame, CrystalCell cell, bool axes,
    _CrystalDepth depth, List<FaceProj> faces,
    {bool behind = false}) {
  if (cell.corners.isEmpty) return;
  final corners = cell.corners.map(frame.rotate).toList();
  final points = corners.map(frame.screen).toList();
  final pen = Paint();
  for (var i = 0; i < 8; i++) {
    for (var axis = 0; axis < 3; axis++) {
      final bit = CrystalCell.axisBits[axis];
      if ((i & bit) != 0) continue;
      final j = i | bit;
      final colored = axes && i == 0;
      final color =
          colored ? CrystalCell.colors[axis] : const Color(0xB07D95AF);
      pen
        ..color = color
        ..strokeWidth = colored ? 2.3 : 1.25;
      depth.cellEdge(faces, behind, points[i], frame.pixelDepth(corners[i]),
          points[j], frame.pixelDepth(corners[j]), (a, b) {
        if (colored && (b - points[j]).distance < .01 && (b - a).distance > 8) {
          _arrow(canvas, a, b, color, 2.3);
        } else {
          canvas.drawLine(a, b, pen);
        }
      });
    }
  }
}

void _drawAxisLabels(
    Canvas canvas, Projection3 frame, CrystalCell cell, _CrystalDepth depth) {
  if (cell.corners.isEmpty) return;
  final origin = frame.screen(frame.rotate(cell.corners.first));
  final used = <Offset>[];
  for (var i = 0; i < 3; i++) {
    final end = frame.rotate(cell.corners[CrystalCell.axisBits[i]]);
    final tip = frame.screen(end);
    final axis = tip - origin;
    if (axis.distance < 20 || !(Offset.zero & depth.size).contains(tip))
      continue;
    final color = CrystalCell.colors[i];
    final dir = axis / axis.distance;
    final side = Offset(-dir.dy, dir.dx);
    // Stay close to the endpoint. If all options are obscured, the
    // orientation inset still identifies the axis without masking a site.
    search:
    for (final distance in [12.0, 24.0, 39.0, 56.0, 76.0]) {
      for (final angle in [0.0, .65, -.65, 1.35, -1.35, 2.0, -2.0]) {
        final delta =
            (dir * math.cos(angle) + side * math.sin(angle)) * distance;
        final at = tip + delta;
        if (!depth.clear(at, 11) || used.any((p) => (p - at).distance < 21))
          continue;
        if (distance > 12) {
          final leader = Paint()
            ..color = color.withValues(alpha: .65)
            ..strokeWidth = 1;
          depth.line(tip, frame.pixelDepth(end), at, frame.pixelDepth(end),
              (a, b) => canvas.drawLine(a, b, leader));
        }
        used.add(at);
        depth.annotations.add((at, 10));
        _dotLabel(canvas, at, CrystalCell.labels[i], color, Colors.white);
        break search;
      }
    }
  }
}

/// Unit-length axes remain in view while zoomed in. A dot / cross denotes
/// the positive axis coming out of / receding into the screen.
void _drawCompass(Canvas canvas, Size size, Projection3 frame, CrystalCell cell,
    _CrystalDepth depth) {
  if (cell.corners.isEmpty || size.shortestSide < 84) return;
  // A zoomed lattice often lands on every corner and edge midpoint at
  // once. Prefer the original inset, then clear stretches of the border
  // and a compact inset. Never solve this by covering a pickable site.
  Iterable<(Offset, double)> positions() sync* {
    for (final r in [if (size.shortestSide >= 320) 51.0, 40.0, 35.0]) {
      final g = r + 7;
      if (size.shortestSide < 2 * g) continue;
      final right = size.width - g, bottom = size.height - g;
      yield (Offset(g, bottom), r);
      yield (Offset(right, bottom), r);
      yield (Offset(g, g), r);
      yield (Offset(right, g), r);
      for (final f in [.5, .25, .75, .125, .375, .625, .875]) {
        final x = g + (right - g) * f, y = g + (bottom - g) * f;
        yield (Offset(g, y), r);
        yield (Offset(right, y), r);
        yield (Offset(x, g), r);
        yield (Offset(x, bottom), r);
      }
    }
  }
  final vacant = positions().where((p) => depth.clear(p.$1, p.$2 + 1)).firstOrNull;
  if (vacant == null) return;
  final (origin, r) = vacant;
  depth.annotations.add((origin, r));
  canvas.drawCircle(origin, r, Paint()..color = const Color(0xEFFFFFFF));
  canvas.drawCircle(
      origin,
      r,
      Paint()
        ..style = PaintingStyle.stroke
        ..color = const Color(0xFFD6E1F2));
  final used = <Offset>[];
  for (var i = 0; i < 3; i++) {
    final v = frame.rotate(cell.vector(i));
    final len = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);
    if (len < 1e-10) continue;
    final delta = Offset(v[0], -v[1]) / len;
    final color = CrystalCell.colors[i];
    final end = origin + delta * (r - 18);
    Offset label;
    if (delta.distance < .12) {
      final p = Paint()
        ..color = color
        ..strokeWidth = 1.8
        ..style = PaintingStyle.stroke;
      canvas.drawCircle(origin, 6, p);
      if (v[2] > 0) {
        canvas.drawCircle(origin, 2.5, p..style = PaintingStyle.fill);
      } else {
        for (final d in [const Offset(3, 3), const Offset(3, -3)]) {
          canvas.drawLine(origin - d, origin + d, p);
        }
      }
      label = origin + const Offset(-13, 11);
    } else {
      _arrow(canvas, origin, end, color, 2.25);
      label = origin + delta / delta.distance * (r - 10);
    }
    // Keep all three labels legible when an edge-on projection aligns axes.
    for (var n = 0; n < 6 && used.any((p) => (p - label).distance < 18); n++) {
      label = origin +
          Offset.fromDirection((label - origin).direction + .62, r - 10);
    }
    used.add(label);
    _dotLabel(canvas, label, CrystalCell.labels[i], color, Colors.white);
  }
}

void _drawMeasurement(Canvas canvas, List<Projected> pts, List<int> order,
    _CrystalDepth depth, bool letteredPicks, List<FaceProj> faces,
    {bool behind = false}) {
  final picked = {
    for (final p in pts)
      if (order.contains(p.index)) p.index: p
  };
  final line = Paint()..strokeCap = StrokeCap.round;
  const blue = Color(0xFF104793);
  for (var i = 1; i < order.length; i++) {
    final a = picked[order[i - 1]], b = picked[order[i]];
    if (a == null || b == null) continue;
    final from = Offset(a.x, a.y), to = Offset(b.x, b.y);
    depth.cellEdge(faces, behind, from, a.depth * depth.scale, to, b.depth * depth.scale,
        (start, end) {
      canvas.drawLine(start, end, line
        ..color = Colors.white
        ..strokeWidth = 4.5);
      canvas.drawLine(start, end, line
        ..color = blue
        ..strokeWidth = 2.2);
    });
  }
  if (behind) return;
  for (var n = 0; n < order.length; n++) {
    final p = picked[order[n]];
    if (p == null || !depth.centreVisible(p)) continue;
    final centre = Offset(p.x, p.y);
    // Never paint a pick number over a neighbouring site, an axis or the
    // compass. The ordered readout remains available in a crowded view.
    if (!(Offset.zero & depth.size).inflate(p.r).contains(centre)) continue;
    Offset? at;
    for (var k = 0; k < 16; k++) {
      final candidate = centre + Offset.fromDirection(-.78 - k * math.pi / 8, p.r + 15);
      if (depth.clear(candidate, 11)) {
        at = candidate;
        break;
      }
    }
    if (at == null) continue;
    depth.annotations.add((at, 11));
    canvas.drawCircle(at, 11, Paint()..color = Colors.white);
    _dotLabel(canvas, at, letteredPicks && n < 4 ? 'ABCD'[n] : '${n + 1}',
        Colors.white, blue, radius: 9.5);
  }
}
