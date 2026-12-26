import 'dart:math' as math;
import 'dart:typed_data' show Float32List;
import 'dart:ui' show PointMode;

import 'package:flutter/foundation.dart' show listEquals, setEquals;
import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';

import '../theme.dart' show Dim;

part 'crystal_overlay.dart';

/// 结构的三维几何（一次从后端取回，之后旋转/缩放全在本地算）。
///
/// 为什么要搬到前端：原来每拖动一下都要请后端重画一张 PNG（1440×1120），
/// 服务端渲染 + base64 回传 + 客户端解码，加起来每步 100 ms 以上，手感发涩。
/// 现在拖动只改相机 → 直接重绘 Canvas，两帧之间没有网络。
class Atom3 {
  const Atom3(this.element, this.x, this.y, this.z, this.radius, this.color);
  final String element;
  final double x, y, z;
  final double radius;
  final int color; // 0xAARRGGBB

  static Atom3 fromJson(Map<String, dynamic> j) {
    final hex = (j['color'] ?? '#c8c8c8').toString().replaceFirst('#', '');
    final rgb = int.tryParse(hex, radix: 16) ?? 0xC8C8C8;
    return Atom3(
      (j['element'] ?? '?').toString(),
      (j['x'] as num?)?.toDouble() ?? 0,
      (j['y'] as num?)?.toDouble() ?? 0,
      (j['z'] as num?)?.toDouble() ?? 0,
      (j['r'] as num?)?.toDouble() ?? 0.4,
      0xFF000000 | rgb,
    );
  }
}

class Bond3 {
  const Bond3(this.i, this.j);
  final int i, j;
}

/// 一个配位多面体：中心原子 + 一组三角面（每个面 3 个顶点）
class MolPoly {
  MolPoly(this.element, this.centre, this.color, this.faces);
  final String element;
  final int centre;
  final int color;
  final List<List<List<double>>> faces;
}

class StructGeometry {
  StructGeometry(this.atoms, this.bonds,
      [this.polys = const [], this.cell, this.viewId]);
  final CrystalCell? cell;
  final String? viewId;

  String get viewQuery =>
      viewId == null ? '' : '&view=${Uri.encodeQueryComponent(viewId!)}';
  final List<Atom3> atoms;
  final List<Bond3> bonds;
  final List<MolPoly> polys;

  bool get isEmpty => atoms.isEmpty;

  static StructGeometry fromJson(Map<String, dynamic> j) {
    // The indices are shared by the inspector, edits and the measuring API.
    // Dropping a malformed row would silently reassign all subsequent picks.
    final atoms = <Atom3>[];
    for (final row in (j['atoms'] as List?) ?? const []) {
      if (row is! Map ||
          (row['index'] != null && row['index'] != atoms.length)) {
        throw const FormatException('原子索引与当前模型不匹配');
      }
      final a = Atom3.fromJson(row.cast<String, dynamic>());
      if (![a.x, a.y, a.z, a.radius].every((v) => v.isFinite) ||
          a.radius <= 0) {
        throw const FormatException('原子坐标或半径无效');
      }
      atoms.add(a);
    }
    final bonds = ((j['bonds'] as List?) ?? <dynamic>[])
        .whereType<Map>()
        .map((m) => Bond3((m['i'] as num).toInt(), (m['j'] as num).toInt()))
        .where((b) =>
            b.i >= 0 && b.j >= 0 && b.i < atoms.length && b.j < atoms.length)
        .toList();
    final polys = <MolPoly>[];
    for (final raw in ((j['polys'] as List?) ?? <dynamic>[])) {
      if (raw is! Map) continue;
      final m = raw.cast<String, dynamic>();
      final faces = <List<List<double>>>[];
      for (final f in ((m['faces'] as List?) ?? <dynamic>[])) {
        if (f is! List || f.length < 3) continue;
        faces.add([
          for (final v in f.take(3))
            [
              ((v as List)[0] as num).toDouble(),
              (v[1] as num).toDouble(),
              (v[2] as num).toDouble(),
            ]
        ]);
      }
      if (faces.isEmpty) continue;
      polys.add(MolPoly(
        (m['element'] ?? '?').toString(),
        (m['centre'] as num?)?.toInt() ?? -1,
        _parseColor((m['color'] ?? '#888888').toString()),
        faces,
      ));
    }
    return StructGeometry(
        atoms, bonds, polys, CrystalCell.fromJson(j), j['view_id'] as String?);
  }
}

int _parseColor(String s) {
  var t = s.trim();
  if (t.startsWith('#')) t = t.substring(1);
  if (t.length == 6) t = 'FF$t';
  return int.tryParse(t, radix: 16) ?? 0xFF888888;
}

/// 相机：绕 y 轴偏航、绕 x 轴俯仰、整体缩放。
class Camera3 {
  Camera3({this.yaw = 0.6, this.pitch = 0.35, this.zoom = 1.0,
      this.panX = 0, this.panY = 0});
  double yaw, pitch, zoom;
  // Fractions of the current viewport. A pan moves every layer and pick target.
  double panX, panY;

  static const double maxPitch = 1.5533; // 89°

  void drag(double dx, double dy) {
    yaw += dx * 0.010;
    pitch = (pitch + dy * 0.010).clamp(-maxPitch, maxPitch);
  }

  void wheel(double deltaY) {
    final step = deltaY > 0 ? -1 : 1;
    zoom = (zoom * math.pow(1.12, step).toDouble()).clamp(0.25, 6.0);
  }

  /// Look along a direct lattice vector (not the normal to a Miller plane).
  void along(List<double> vector) {
    final horizontal = math.sqrt(vector[0] * vector[0] + vector[2] * vector[2]);
    yaw = horizontal < 1e-12 ? 0 : math.atan2(-vector[0], vector[2]);
    pitch = math.atan2(vector[1], horizontal);
    zoom = 1;
    panX = panY = 0;
  }

  void reset() {
    yaw = 0.6;
    pitch = 0.35;
    zoom = 1.0;
    panX = panY = 0;
  }
}

/// 投影结果：屏幕坐标 + 半径 + 深度（越大越近）。
class Projected {
  const Projected(this.index, this.x, this.y, this.r, this.depth);
  final int index;
  final double x, y, r, depth;
}

/// A single orthographic transform for all layers. The server translates the
/// atoms, polyhedra and eight corners by the SAME centroid, not the cell centre.
class Projection3 {
  Projection3(StructGeometry g, Camera3 camera, double width, double height,
      {double padding = 24, double radiusScale = 1})
      : cy = math.cos(camera.yaw),
        sy = math.sin(camera.yaw),
        cp = math.cos(camera.pitch),
        sp = math.sin(camera.pitch) {
    var loX = double.infinity, hiX = double.negativeInfinity;
    var loY = double.infinity, hiY = double.negativeInfinity;
    void include(double x, double y, double z, double r) {
      final u = cy * x + sy * z;
      final v = cp * y - sp * (-sy * x + cy * z);
      loX = math.min(loX, u - r);
      hiX = math.max(hiX, u + r);
      loY = math.min(loY, v - r);
      hiY = math.max(hiY, v + r);
    }

    final corners = g.cell?.corners ?? const <List<double>>[];
    for (final a in g.atoms) {
      include(a.x, a.y, a.z,
          a.radius * (corners.isEmpty ? 1 : math.max(1, radiusScale)));
    }
    for (final p in corners) {
      include(p[0], p[1], p[2], 0);
    }
    final fitX = math.max(1.0, width - 2 * padding);
    final fitY = math.max(1.0, height - 2 * padding);
    if (corners.isEmpty) {
      // Molecules and older servers keep their origin-based framing.
      final extent =
          math.max(1e-9, math.max(math.max(-loX, hiX), math.max(-loY, hiY)));
      scale = math.min(fitX, fitY) * camera.zoom / (2 * extent);
      ox = width * (.5 + camera.panX);
      oy = height * (.5 + camera.panY);
    } else {
      scale = math.min(fitX / math.max(1e-9, hiX - loX),
              fitY / math.max(1e-9, hiY - loY)) *
          camera.zoom;
      ox = (width - (hiX + loX) * scale) / 2 + width * camera.panX;
      oy = (height + (hiY + loY) * scale) / 2 + height * camera.panY;
    }
  }
  final double cy, sy, cp, sp;
  late final double scale, ox, oy;

  List<double> rotate(List<double> p) {
    final z = -sy * p[0] + cy * p[2];
    return [cy * p[0] + sy * p[2], cp * p[1] - sp * z, sp * p[1] + cp * z];
  }

  Offset screen(List<double> rotated) =>
      Offset(ox + rotated[0] * scale, oy - rotated[1] * scale);

  List<Projected> atoms(StructGeometry g, double radiusScale) {
    final out = List<Projected>.generate(g.atoms.length, (i) {
      final a = g.atoms[i];
      final z = -sy * a.x + cy * a.z;
      // Match the exported view: negative camera Z faces the viewer.
      return Projected(
          i,
          ox + (cy * a.x + sy * a.z) * scale,
          oy - (cp * a.y - sp * z) * scale,
          math.max(1.6, a.radius * scale * radiusScale),
          -(sp * a.y + cp * z));
    }, growable: false);
    out.sort((a, b) => a.depth.compareTo(b.depth));
    return out;
  }
}

List<Projected> projectGeometry(
  StructGeometry g,
  Camera3 cam,
  double width,
  double height, {
  double padding = 24,
  double radiusScale = 1.0,
}) =>
    Projection3(g, cam, width, height,
            padding: padding, radiusScale: radiusScale)
        .atoms(g, radiusScale);

/// 投影后的一个多面体三角面（供画家算法使用）
class FaceProj {
  FaceProj(this.depth, this.pts, this.nz, this.color);
  final double depth;
  final List<Offset> pts;
  final double nz;
  final int color;
}

/// 把多面体的三角面投到屏幕（与 projectGeometry 用同一套相机数学）。
List<FaceProj> projectPolyFaces(
  StructGeometry g,
  Camera3 cam,
  double width,
  double height, {
  double padding = 24,
  Projection3? projection,
}) {
  if (g.isEmpty || g.polys.isEmpty) return const [];
  final frame =
      projection ?? Projection3(g, cam, width, height, padding: padding);
  final rot = frame.rotate;
  final out = <FaceProj>[];
  for (final poly in g.polys) {
    for (final f in poly.faces) {
      final r0 = rot(f[0]), r1 = rot(f[1]), r2 = rot(f[2]);
      final ux = r1[0] - r0[0], uy = r1[1] - r0[1], uz = r1[2] - r0[2];
      final vx = r2[0] - r0[0], vy = r2[1] - r0[1], vz = r2[2] - r0[2];
      final nx = uy * vz - uz * vy;
      final ny = uz * vx - ux * vz;
      final nz = ux * vy - uy * vx;
      final nlen = math.sqrt(nx * nx + ny * ny + nz * nz) + 1e-9;
      out.add(FaceProj(
        -(r0[2] + r1[2] + r2[2]) / 3.0,
        [frame.screen(r0), frame.screen(r1), frame.screen(r2)],
        nz / nlen,
        poly.color,
      ));
    }
  }
  out.sort((a, b) => a.depth.compareTo(b.depth));
  return out;
}

/// Prefer a painted circle over the hit slop of its neighbour. Points are in
/// painter's order, so occluded atoms must not win by being nearer the centre.
int? pickProjected(List<Projected> pts, double x, double y,
    {double slack = 1.3}) {
  int? best;
  var bestD = double.infinity;
  for (final p in pts.reversed) {
    final dx = p.x - x, dy = p.y - y;
    final d2 = dx * dx + dy * dy;
    if (d2 <= p.r * p.r) return p.index;
    final limit = math.max(p.r * slack, 5.0);
    if (d2 < bestD && d2 <= limit * limit) {
      bestD = d2;
      best = p.index;
    }
  }
  return best;
}

/// 画布：用本地投影直接绘制结构（拖动不掉帧）。
class Struct3View extends StatefulWidget {
  const Struct3View({
    super.key,
    required this.geometry,
    required this.camera,
    this.selected = const <int>{},
    this.order = const <int>[],
    this.showCell = true,
    this.showAxes = true,
    this.highlight,
    this.onPick,
    this.onDrag,
    this.onWheel,
    this.onReset,
    this.onPanEnd,
    this.style = StructStyle.ballStick,
  });

  final StructGeometry geometry;
  final Camera3 camera;
  final Set<int> selected;
  final List<int> order;
  final bool showCell, showAxes;
  final Set<int>? highlight;
  final void Function(int index)? onPick;
  final void Function(double dx, double dy)? onDrag;
  final void Function(double deltaY)? onWheel;
  final VoidCallback? onReset;
  final VoidCallback? onPanEnd;
  final StructStyle style;

  @override
  State<Struct3View> createState() => _Struct3ViewState();
}

class _Struct3ViewState extends State<Struct3View> {
  Offset? _lastEmpty;
  DateTime? _lastTime;

  @override
  Widget build(BuildContext context) {
    final geometry = widget.geometry,
        camera = widget.camera,
        style = widget.style;
    return LayoutBuilder(builder: (context, cons) {
      final w = cons.maxWidth.isFinite ? cons.maxWidth : 600.0;
      final h = cons.maxHeight.isFinite ? cons.maxHeight : 480.0;
      final frame =
          Projection3(geometry, camera, w, h, radiusScale: style.radiusScale);
      final pts = frame.atoms(geometry, style.radiusScale);
      return GestureDetector(
        behavior: HitTestBehavior.opaque,
        onTapUp: (d) {
          final hit =
              pickProjected(pts, d.localPosition.dx, d.localPosition.dy);
          // Flutter's double tap recognizer also consumes two fast clicks on
          // adjacent sites. Only two clicks on empty canvas should reset.
          if (hit != null) {
            _lastEmpty = null;
            widget.onPick?.call(hit);
          } else {
            final now = DateTime.now();
            if (_lastEmpty != null &&
                (_lastEmpty! - d.localPosition).distance < 14 &&
                now.difference(_lastTime!) < kDoubleTapTimeout) {
              _lastEmpty = null;
              widget.onReset?.call();
            } else {
              _lastEmpty = d.localPosition;
              _lastTime = now;
            }
          }
        },
        onPanUpdate: (d) {
          _lastEmpty = null;
          widget.onDrag?.call(d.delta.dx, d.delta.dy);
        },
        onPanEnd: (_) => widget.onPanEnd?.call(),
        child: Listener(
          onPointerSignal: (e) {
            if (e is PointerScrollEvent) widget.onWheel?.call(e.scrollDelta.dy);
          },
          child: ClipRect(
              child: CustomPaint(
            size: Size(w, h),
            // The unchanged structure may sit behind a rotating dialog.
            isComplex: geometry.atoms.length >= 128,
            painter: _Struct3Painter(
                geometry,
                pts,
                widget.selected.isEmpty ? const <int>{} : Set.unmodifiable(widget.selected),
                widget.highlight?.isNotEmpty == true ? Set.unmodifiable(widget.highlight!) : const <int>{},
                style,
                Camera3(yaw:camera.yaw,pitch:camera.pitch,zoom:camera.zoom,panX:camera.panX,panY:camera.panY),
                frame,
                widget.showCell,
                widget.showAxes,
                widget.order.isEmpty ? const <int>[] : List.unmodifiable(widget.order)),
          )),
        ),
      );
    });
  }
}

class _Struct3Painter extends CustomPainter {
  _Struct3Painter(this.g, this.pts, this.selected, this.highlight, this.style,
      this.cam, this.frame, this.showCell, this.showAxes, this.order);
  final Projection3 frame;
  final bool showCell, showAxes;
  final List<int> order;
  final Camera3 cam;
  final StructGeometry g;
  final List<Projected> pts;
  final Set<int> selected;
  final Set<int> highlight;
  final StructStyle style;

  @override
  void paint(Canvas canvas, Size size) {
    final cell = g.cell;
    if (cell != null && showCell) _drawCell(canvas, frame, cell, showAxes);
    if (style == StructStyle.polyhedra && g.polys.isNotEmpty) {
      final faces =
          projectPolyFaces(g, cam, size.width, size.height, projection: frame);
      for (final f in faces) {
        final c = Color(f.color);
        final path = Path()
          ..moveTo(f.pts[0].dx, f.pts[0].dy)
          ..lineTo(f.pts[1].dx, f.pts[1].dy)
          ..lineTo(f.pts[2].dx, f.pts[2].dy)
          ..close();
        canvas.drawPath(
            path, Paint()..color = c.withValues(alpha: f.nz > 0 ? 0.55 : 0.20));
        canvas.drawPath(
            path,
            Paint()
              ..style = PaintingStyle.stroke
              ..strokeWidth = 0.9
              ..color = Color.lerp(c, const Color(0xFF000000), 0.45)!
                  .withValues(alpha: 0.55));
      }
    }
    final bondPaint = Paint()
      ..color = const Color(0xFF8A97A6)
      ..strokeWidth = 2.0
      ..strokeCap = StrokeCap.round;
    if (style.drawBonds && g.bonds.isNotEmpty) {
      // Preserve each segment and its original endpoints. One line batch
      // avoids thousands of display-list operations per drag, while picking
      // and numerical measurements still use the full-precision geometry.
      final pos = List<Projected?>.filled(pts.length, null);
      for (final p in pts) {
        pos[p.index] = p;
      }
      final segments = Float32List(g.bonds.length * 4);
      int cursor = 0;
      for (final b in g.bonds) {
        if (b.i < 0 || b.i >= pos.length || b.j < 0 || b.j >= pos.length)
          continue;
        final a = pos[b.i]!, z = pos[b.j]!;
        segments[cursor++] = a.x;
        segments[cursor++] = a.y;
        segments[cursor++] = z.x;
        segments[cursor++] = z.y;
      }
      if (cursor != 0) {
        canvas.drawRawPoints(PointMode.lines,
            cursor == segments.length ? segments : Float32List.sublistView(segments,0,cursor),
            bondPaint);
      }
    }
    final fill = Paint();
    final outline = Paint()
      ..color = const Color(0x33000000)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.0;
    for (final p in pts) {
      final atom = g.atoms[p.index];
      // Keep small centre markers in polyhedra too, so every hit is visible.
      final c = Offset(p.x, p.y);
      final base = Color(atom.color);
      if (p.r >= 5 && pts.length < 500 && style != StructStyle.polyhedra) {
        fill.shader = RadialGradient(
            center: const Alignment(-0.32, -0.4),
            radius: .72,
            colors: [
              Color.lerp(base, Colors.white, .62)!,
              base,
              Color.lerp(base, const Color(0xFF0E274C), .55)!
            ],
            stops: const [
              0,
              .45,
              1
            ]).createShader(Rect.fromCircle(center: c, radius: p.r));
      } else {
        fill.shader = null;
        fill.color = base;
      }
      canvas.drawCircle(c, p.r, fill);
      canvas.drawCircle(c, p.r, outline);
      if (selected.contains(p.index) || highlight.contains(p.index)) {
        canvas.drawCircle(
            c,
            p.r + 3,
            Paint()
              ..color = selected.contains(p.index)
                  ? const Color(0xFFFFC107)
                  : const Color(0xFF1A5FD0)
              ..style = PaintingStyle.stroke
              ..strokeWidth = 2.0);
      }
    }
    if (cell != null && showAxes) {
      if (showCell) _drawAxisLabels(canvas, frame, cell);
      _drawCompass(canvas, size, frame, cell);
    }
    if (order.isNotEmpty) _drawMeasurement(canvas, pts, order);
  }

  @override
  bool shouldRepaint(covariant _Struct3Painter old) =>
      g != old.g ||
      cam.yaw != old.cam.yaw || cam.pitch != old.cam.pitch ||
      cam.zoom != old.cam.zoom || cam.panX != old.cam.panX || cam.panY != old.cam.panY ||
      style != old.style || showCell != old.showCell || showAxes != old.showAxes ||
      !setEquals(selected, old.selected) || !setEquals(highlight, old.highlight) ||
      !listEquals(order, old.order);
}

/// 结构显示样式。Tkinter 版有球棍 / 空间填充 / 线框三种，这里保持一致。
enum StructStyle {
  ballStick, // 球棍：半径按元素共价半径，画键
  spaceFill, // 空间填充：半径放大 1.6 倍，不画键
  wireframe, // 线框：原子缩成小点，只强调键
  polyhedra, // 多面体：半透明配位多面体（论文插图那种）
}

extension StructStyleX on StructStyle {
  String get label => switch (this) {
        StructStyle.ballStick => '球棍',
        StructStyle.spaceFill => '空间填充',
        StructStyle.wireframe => '线框',
        StructStyle.polyhedra => '多面体',
      };

  bool get drawBonds =>
      this != StructStyle.spaceFill && this != StructStyle.polyhedra;

  /// 半径倍率：空间填充要连成一片才像"堆积模型"。
  double get radiusScale => switch (this) {
        StructStyle.ballStick => 1.0,
        StructStyle.spaceFill => 1.55,
        StructStyle.wireframe => 0.35,
        StructStyle.polyhedra => 0.55,
      };
}
