part of 'mol3d.dart';

enum _SphereClip { clear, clipped, hidden }

/// Screen x/y and depth all in logical pixels. Increasing z points at the
/// viewer. Only visit atoms whose projected disks touch the current primitive.
class _CrystalDepth {
  _CrystalDepth(this.points, this.scale, this.size, int pointCount)
      : byId = List<Projected?>.filled(pointCount, null),
        seen = List<int>.filled(pointCount, 0),
        // A 48 px square can contain dozens of projected sites in a supercell.
        // Cap the grid itself at 161 x 161 even for large off-screen renders.
        binSize = math.max(size.longestSide / 160,
            (size.shortestSide / math.sqrt(math.max(points.length, 1)))
                .clamp(12.0, 48.0)) {
    columns = _bin(size.width) + 1;
    final rows = _bin(size.height) + 1;
    bins = List<List<Projected>?>.filled(columns * rows, null);
    for (final p in points) {
      byId[p.index] = p;
      if (!_visible(p)) continue;
      final x0 = _bin(math.max(0.0, p.x - p.r));
      final x1 = _bin(math.min(size.width, p.x + p.r));
      final y0 = _bin(math.max(0.0, p.y - p.r));
      final y1 = _bin(math.min(size.height, p.y + p.r));
      if ((x1 - x0 + 1) * (y1 - y0 + 1) > 100) {
        large.add(p);
        continue;
      }
      for (var y = y0; y <= y1; y++) {
        for (var x = x0; x <= x1; x++) {
          (bins[y * columns + x] ??= []).add(p);
        }
      }
    }
  }
  final List<Projected> points;
  final double scale;
  final Size size;
  final double binSize;
  late final int columns;
  late final List<List<Projected>?> bins;
  final large = <Projected>[];
  // In ball-and-stick mode a measured periodic image may be the only visible
  // image. Its original point index can be much larger than points.length.
  final List<Projected?> byId;
  final List<int> seen;
  var visit = 0;
  int _bin(double x) => (x / binSize).floor();
  bool _visible(Projected p) =>
      p.x + p.r >= 0 &&
      p.y + p.r >= 0 &&
      p.x - p.r <= size.width &&
      p.y - p.r <= size.height;

  List<Projected> near(Rect rect) {
    final b = rect.intersect(Offset.zero & size);
    if (b.width < 0 || b.height < 0) return const [];
    final hits = <Projected>[];
    final id = ++visit;
    final x0 = _bin(b.left), x1 = _bin(b.right), y1 = _bin(b.bottom);
    for (var y = _bin(b.top); y <= y1; y++) {
      for (var x = x0; x <= x1; x++) {
        final group = bins[y * columns + x];
        if (group == null) continue;
        for (final p in group) {
          if (seen[p.index] == id) continue;
          seen[p.index] = id;
          // Broad phase only. The exact sphere/segment tests below still
          // decide occlusion, including tangencies and partial clipping.
          if (p.x + p.r < rect.left || p.y + p.r < rect.top ||
              p.x - p.r > rect.right || p.y - p.r > rect.bottom) continue;
          hits.add(p);
        }
      }
    }
    if (large.isNotEmpty) hits.addAll(large);
    return hits;
  }

  // Kept in logical pixels, just like the projected atom disks. Reserve
  // label and compass space across passes, not only within one layer.
  final annotations = <(Offset, double)>[];

  // Painter's order alone fails for intersecting spheres, e.g. space fill.
  // Previously painted Q has a centre no closer than P. On the front of
  // P, u = point - P, |u| = r, Q hides precisely the cap
  //     u·(P-Q) < (R² - r² - |P-Q|²)/2.
  // Project the visible cap as the union of a half-plane and an ellipse.
  // Disjoint spheres do not need a clip, even when their disks overlap.
  _SphereClip clipSphere(Canvas canvas, Projected p) {
    var clipped = false;
    final c = Offset(p.x, p.y), r = p.r;
    for (final q in near(Rect.fromCircle(center: c, radius: r))) {
      if (q.depth > p.depth || q.depth == p.depth && q.index >= p.index) continue;
      final dz = (p.depth - q.depth) * scale;
      if (dz >= q.r) continue;
      final dx = p.x - q.x, dy = p.y - q.y;
      final xy2 = dx * dx + dy * dy, d2 = xy2 + dz * dz;
      if (d2 >= (r + q.r) * (r + q.r)) continue;
      final plane = (q.r * q.r - r * r - d2) * .5;
      final span = math.sqrt(xy2);
      if (plane <= -r * span) continue;
      final distance = math.sqrt(d2);
      if (plane >= r * distance) {
        if (clipped) canvas.restore();
        return _SphereClip.hidden;
      }
      if (!clipped) {
        canvas.save();
        clipped = true;
      }
      final mask = Path();
      if (span > 0 && plane < r * span) {
        mask.addRect(Rect.fromLTRB(plane / span, -r - 1, r + 1, r + 1));
      }
      if (dz > 0) {
        final b = math.sqrt(math.max(0.0, r * r - plane * plane / d2));
        mask.addOval(Rect.fromCenter(center: Offset(span * plane / d2, 0),
            width: 2 * b * dz / distance, height: 2 * b));
      }
      final m = Matrix4.translationValues(p.x, p.y, 0)
        ..rotateZ(math.atan2(dy, dx));
      canvas.clipPath(mask.transform(m.storage));
    }
    return clipped ? _SphereClip.clipped : _SphereClip.clear;
  }

  bool centreVisible(Projected p) {
    final front = p.depth * scale + p.r;
    for (final q in near(Rect.fromCircle(center: Offset(p.x, p.y), radius: 1))) {
      if (q.index == p.index) continue;
      final z = q.surface(p.x, p.y);
      if (z != null && (z > front || z == front &&
          (q.depth > p.depth || q.depth == p.depth && q.index > p.index))) return false;
    }
    return true;
  }
  bool clear(Offset at, double radius) {
    if (!(Offset.zero & size).deflate(radius).contains(at)) return false;
    for (final (center, r) in annotations) {
      if ((center - at).distanceSquared < (radius + r) * (radius + r)) return false;
    }
    for (final p in near(Rect.fromCircle(center: at, radius: radius))) {
      final dx = at.dx - p.x, dy = at.dy - p.y, r = p.r + radius;
      if (dx * dx + dy * dy < r * r) return false;
    }
    return true;
  }

  // A line is hidden where it projects inside a disk AND is either
  // behind the centre plane or inside the sphere. Solve both intervals
  // analytically, including lines that cross from front to back.
  void line(Offset a, double za, Offset b, double zb,
      void Function(Offset, Offset) draw) {
    final v = b - a, dz = zb - za;
    final l2 = v.distanceSquared;
    if (l2 < 1e-9) return;
    final cuts = <(double, double)>[];
    for (final p in near(Rect.fromPoints(a, b).inflate(1))) {
      final x = a.dx - p.x, y = a.dy - p.y, z = za - p.depth * scale;
      final r = p.r;
      if (math.min(z, z + dz) >= r) continue;
      final dot = x * v.dx + y * v.dy;
      final cross = x * v.dy - y * v.dx;
      final disc = r * r * l2 - cross * cross;
      if (disc <= 0) continue;
      final extent = math.sqrt(disc);
      final lo = math.max(0.0, (-dot - extent) / l2);
      final hi = math.min(1.0, (-dot + extent) / l2);
      if (lo >= hi) continue;
      final behindLo = z + dz * lo <= 0, behindHi = z + dz * hi <= 0;
      if (behindLo && behindHi) {
        if (lo == 0 && hi == 1) return;
        cuts.add((lo, hi));
        continue;
      }
      final len = l2 + dz * dz, inner = dot + z * dz;
      final gap = inner * inner - len * (x * x + y * y + z * z - r * r);
      if (gap <= 0) continue;
      final s = math.sqrt(gap);
      final from = behindLo ? lo : math.max(lo, (-inner - s) / len);
      final to = behindHi ? hi : math.min(hi, (-inner + s) / len);
      if (from < to) cuts.add((from, to));
    }
    if (cuts.isEmpty) {
      draw(a, b);
      return;
    }
    if (cuts.length > 1) cuts.sort((a, b) => a.$1.compareTo(b.$1));
    var start = 0.0;
    for (final cut in cuts) {
      if (start < cut.$1) draw(a + v * start, a + v * cut.$1);
      start = math.max(start, cut.$2);
      if (start >= 1) return;
    }
    draw(a + v * start, b);
  }

  // Clip a projected cell edge against the triangle's three sides and
  // its depth plane. Draw the obscured intervals before the transparent
  // surfaces and the rest afterwards, never redrawing the entire edge.
  void cellEdge(List<FaceProj> faces, bool behind, Offset a, double za,
      Offset b, double zb, void Function(Offset, Offset) draw) {
    if (faces.isEmpty) {
      if (!behind) line(a, za, b, zb, draw);
      return;
    }
    final v = b - a, dz = zb - za;
    final cuts = <(double, double)>[];
    final bounds = Rect.fromPoints(a, b).inflate(.1);
    double cross(Offset x, Offset y) => x.dx * y.dy - x.dy * y.dx;
    for (final f in faces) {
      if (!bounds.overlaps(f.bounds)) continue;
      final x = f.pts[0], u = f.pts[1] - x, w = f.pts[2] - x;
      final det = cross(u, w);
      if (det.abs() < 1e-6) continue;
      final s = cross(a - x, w) / det, t = cross(u, a - x) / det;
      final ds = cross(v, w) / det, dt = cross(u, v) / det;
      var lo = 0.0, hi = 1.0;
      bool inside(double value, double slope) {
        if (slope.abs() < 1e-10) return value >= 0;
        if (slope > 0) {
          lo = math.max(lo, -value / slope);
        } else {
          hi = math.min(hi, -value / slope);
        }
        return lo < hi;
      }

      final d1 = f.z[1] - f.z[0], d2 = f.z[2] - f.z[0];
      if (inside(s, ds) &&
          inside(t, dt) &&
          inside(1 - s - t, -ds - dt) &&
          inside(
              f.z[0] + s * d1 + t * d2 - za - 1e-6, ds * d1 + dt * d2 - dz)) {
        cuts.add((lo, hi));
      }
    }
    cuts.sort((a, b) => a.$1.compareTo(b.$1));
    void segment(double start, double end) {
      if (end > start)
        line(a + v * start, za + dz * start, a + v * end, za + dz * end, draw);
    }

    var first = 0.0;
    for (final cut in cuts) {
      if (behind) {
        segment(math.max(first, cut.$1), cut.$2);
      } else {
        segment(first, cut.$1);
      }
      first = math.max(first, cut.$2);
    }
    if (!behind) segment(first, 1);
  }

  // Consider only clipped, visible spans. At a crossing choose the bond
  // nearest the eye at the pointer, even in a perspective projection.
  int? pickBond(List<Bond3> edges, Offset at) {
    const tolerance = 4.0;
    var nearest = double.infinity, front = double.negativeInfinity;
    int? hit;
    for (final (index, edge) in edges.indexed) {
      if (edge.i < 0 || edge.j < 0 ||
          edge.i >= byId.length || edge.j >= byId.length) continue;
      final a = byId[edge.i], b = byId[edge.j];
      if (a == null || b == null) continue;
      final start = Offset(a.x, a.y), end = Offset(b.x, b.y);
      if (!Rect.fromPoints(start, end).inflate(tolerance).contains(at)) continue;
      final axis = end - start;
      if (axis.distanceSquared < 1e-9) continue;
      line(start, a.depth * scale, end, b.depth * scale, (p, q) {
        final v = q - p, delta = at - p;
        if (v.distanceSquared < 1e-9) return;
        final t = ((v.dx * delta.dx + v.dy * delta.dy) / v.distanceSquared)
            .clamp(0.0, 1.0);
        final foot = p + v * t;
        final dist = (foot - at).distanceSquared;
        if (dist > tolerance * tolerance || dist > nearest + 1e-6) return;
        final along = foot - start;
        final f = (axis.dx * along.dx + axis.dy * along.dy) / axis.distanceSquared;
        final depth = a.depth + f * (b.depth - a.depth);
        if (dist < nearest - 1e-6 || depth > front) {
          nearest = dist;
          front = depth;
          hit = index;
        }
      });
    }
    return hit;
  }

  void bonds(Canvas canvas, List<Bond3> edges) {
    final segments = <double>[];
    void add(Offset a, Offset b) {
      segments
        ..add(a.dx)
        ..add(a.dy)
        ..add(b.dx)
        ..add(b.dy);
    }

    for (final e in edges) {
      if (e.i < 0 || e.j < 0 || e.i >= byId.length || e.j >= byId.length)
        continue;
      final a = byId[e.i], b = byId[e.j];
      if (a == null || b == null) continue;
      line(Offset(a.x, a.y), a.depth * scale, Offset(b.x, b.y), b.depth * scale,
          add);
    }
    if (segments.isNotEmpty) {
      canvas.drawRawPoints(
          PointMode.lines,
          Float32List.fromList(segments),
          Paint()
            ..color = const Color(0xFF8A97A6)
            ..strokeWidth = 2);
    }
  }

  // Clip the face against each nearer sphere. For a sloping plane the
  // silhouette is a circular segment plus the projected section ellipse.
  void face(Canvas canvas, FaceProj f) {
    final a = f.pts[0], u = f.pts[1] - a, v = f.pts[2] - a;
    final det = u.dx * v.dy - u.dy * v.dx;
    if (det.abs() < 1e-6) return;
    final du = f.z[1] - f.z[0], dv = f.z[2] - f.z[0];
    final gx = (du * v.dy - dv * u.dy) / det,
        gy = (dv * u.dx - du * v.dx) / det;
    final slope = math.sqrt(gx * gx + gy * gy),
        norm = math.sqrt(1 + slope * slope);
    final path = Path()..addPolygon(f.pts, true);
    final bounds = path.getBounds().inflate(.6);
    if (!bounds.overlaps(Offset.zero & size)) return;
    final hidden = Path();
    for (final p in near(bounds)) {
      final center = Offset(p.x, p.y);
      final r = p.r;
      if (!bounds.inflate(r).contains(center)) continue;
      final h =
          f.z[0] + gx * (p.x - a.dx) + gy * (p.y - a.dy) - p.depth * scale;
      if (h >= r * norm) continue;
      final circle = Rect.fromCircle(center: center, radius: r);
      final mask = Path();
      if (h <= -slope * r) {
        mask.addOval(circle);
      } else if (slope < 1e-8) {
        mask.addOval(Rect.fromCircle(
            center: center, radius: math.sqrt(math.max(0, r * r - h * h))));
      } else {
        final angle = math.atan2(gy, gx);
        if (h < slope * r) {
          final half = math.acos((h / (slope * r)).clamp(-1.0, 1.0));
          mask
            ..addArc(circle, angle + math.pi - half, 2 * half)
            ..close();
        }
        final rr = math.sqrt(math.max(0.0, r * r - h * h / (norm * norm)));
        final shift = Offset(gx, gy) * (-h / (norm * norm));
        final m = Matrix4.translationValues(
            center.dx + shift.dx, center.dy + shift.dy, 0)
          ..rotateZ(angle);
        mask.addPath(
            Path()
              ..addOval(Rect.fromCenter(
                  center: Offset.zero, width: 2 * rr / norm, height: 2 * rr)),
            Offset.zero,
            matrix4: m.storage);
      }
      hidden.addPath(mask, Offset.zero);
    }
    canvas.save();
    if (!hidden.getBounds().isEmpty) {
      canvas.clipPath(Path.combine(PathOperation.difference,
          Path()..addRect(bounds.inflate(1)), hidden));
    }
    final c = Color(f.color);
    canvas.drawPath(
        path, Paint()..color = c.withValues(alpha: f.facesViewer ? .44 : .13));
    final edges = f.edgeMask == 7 ? path : Path();
    if (f.edgeMask != 7) {
      for (int i = 0; i < 3; i++) {
        if ((f.edgeMask & (1 << i)) == 0) continue;
        final p = f.pts[i], q = f.pts[(i + 1) % 3];
        edges..moveTo(p.dx, p.dy)..lineTo(q.dx, q.dy);
      }
    }
    canvas.drawPath(
        edges,
        Paint()
          ..style = PaintingStyle.stroke
          ..strokeWidth = .9
          ..color = Color.lerp(c, const Color(0xFF000000), .45)!
              .withValues(alpha: .52));
    canvas.restore();
  }
}
