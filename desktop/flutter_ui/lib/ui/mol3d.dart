import 'dart:math' as math;
import 'dart:typed_data';

import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';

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
  StructGeometry(this.atoms, this.bonds, [this.polys = const []]);
  final List<Atom3> atoms;
  final List<Bond3> bonds;
  final List<MolPoly> polys;

  bool get isEmpty => atoms.isEmpty;

  static StructGeometry fromJson(Map<String, dynamic> j) {
    final atoms = ((j['atoms'] as List?) ?? <dynamic>[])
        .whereType<Map>()
        .map((m) => Atom3.fromJson(m.cast<String, dynamic>()))
        .toList();
    final bonds = ((j['bonds'] as List?) ?? <dynamic>[])
        .whereType<Map>()
        .map((m) => Bond3(
            (m['i'] as num).toInt(), (m['j'] as num).toInt()))
        .where((b) => b.i < atoms.length && b.j < atoms.length)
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
    return StructGeometry(atoms, bonds, polys);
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
  Camera3({this.yaw = 0.6, this.pitch = 0.35, this.zoom = 1.0});
  double yaw, pitch, zoom;

  static const double maxPitch = 1.5533; // 89°

  void drag(double dx, double dy) {
    yaw += dx * 0.010;
    pitch = (pitch + dy * 0.010).clamp(-maxPitch, maxPitch);
  }

  void wheel(double deltaY) {
    final step = deltaY > 0 ? -1 : 1;
    zoom = (zoom * math.pow(1.12, step).toDouble()).clamp(0.25, 6.0);
  }

  void reset() {
    yaw = 0.6;
    pitch = 0.35;
    zoom = 1.0;
  }
}

/// 投影结果：屏幕坐标 + 半径 + 深度（越大越近）。
class Projected {
  const Projected(this.index, this.x, this.y, this.r, this.depth);
  final int index;
  final double x, y, r, depth;
}

/// 把三维模型投到二维画布。
///
/// 正交投影 + 按深度排序（先画远的）：结构图里原子半径差异很大，
/// 不做深度排序会出现"后面的原子压在前面原子的上面"。
List<Projected> projectGeometry(
  StructGeometry g,
  Camera3 cam,
  double width,
  double height, {
  double padding = 24,
  double radiusScale = 1.0,
}) {
  if (g.isEmpty) return const [];
  final cosY = math.cos(cam.yaw), sinY = math.sin(cam.yaw);
  final cosP = math.cos(cam.pitch), sinP = math.sin(cam.pitch);

  // 先求屏幕空间范围，再统一缩放到画布
  final tmp = Float64List(3 * g.atoms.length);
  var cursor = 0;
  var maxExt = 1e-9;
  for (final a in g.atoms) {
    final x1 = a.x * cosY + a.z * sinY;
    final z1 = -a.x * sinY + a.z * cosY;
    final y2 = a.y * cosP - z1 * sinP;
    final z2 = a.y * sinP + z1 * cosP;
    tmp[cursor++] = x1;
    tmp[cursor++] = y2;
    tmp[cursor++] = z2;
    final ext = math.max(x1.abs(), y2.abs()) + a.radius;
    if (ext > maxExt) maxExt = ext;
  }

  final scale = (math.min(width, height) / 2 - padding) / maxExt * cam.zoom;
  final cx = width / 2, cy = height / 2;
  final out = List<Projected>.generate(g.atoms.length, (i) {
    final j = 3 * i;
    return Projected(i, cx + tmp[j] * scale, cy - tmp[j+1] * scale,
        math.max(1.6, g.atoms[i].radius * scale * radiusScale), tmp[j+2]);
  }, growable: false);
  out.sort((a, b) => a.depth.compareTo(b.depth)); // 远→近
  return out;
}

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
}) {
  if (g.isEmpty || g.polys.isEmpty) return const [];
  final cosY = math.cos(cam.yaw), sinY = math.sin(cam.yaw);
  final cosP = math.cos(cam.pitch), sinP = math.sin(cam.pitch);

  var maxExt = 1e-9;
  for (final a in g.atoms) {
    final x1 = a.x * cosY + a.z * sinY;
    final z1 = -a.x * sinY + a.z * cosY;
    final y2 = a.y * cosP - z1 * sinP;
    final ext = math.max(x1.abs(), y2.abs()) + a.radius;
    if (ext > maxExt) maxExt = ext;
  }
  final scale = (math.min(width, height) / 2 - padding) / maxExt * cam.zoom;
  final cx = width / 2, cy = height / 2;

  List<double> rot(List<double> p) {
    final x1 = p[0] * cosY + p[2] * sinY;
    final z1 = -p[0] * sinY + p[2] * cosY;
    return [x1, p[1] * cosP - z1 * sinP, p[1] * sinP + z1 * cosP];
  }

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
        (r0[2] + r1[2] + r2[2]) / 3.0,
        [
          Offset(cx + r0[0] * scale, cy - r0[1] * scale),
          Offset(cx + r1[0] * scale, cy - r1[1] * scale),
          Offset(cx + r2[0] * scale, cy - r2[1] * scale),
        ],
        nz / nlen,
        poly.color,
      ));
    }
  }
  out.sort((a, b) => a.depth.compareTo(b.depth));
  return out;
}

/// 点选：返回最近的原子下标（按屏幕距离与半径判断）。
int? pickProjected(List<Projected> pts, double x, double y, {double slack = 1.3}) {
  int? best;
  var bestD = double.infinity;
  for (final p in pts) {
    final dx = p.x - x, dy = p.y - y;
    final d2 = dx * dx + dy * dy;
    final limit = (p.r * slack) * (p.r * slack);
    if (d2 < bestD && d2 <= limit) {
      bestD = d2;
      best = p.index;
    }
  }
  return best;
}
/// 画布：用本地投影直接绘制结构（拖动不掉帧）。
class Struct3View extends StatelessWidget {
  const Struct3View({
    super.key,
    required this.geometry,
    required this.camera,
    this.selected = const <int>{},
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
  final Set<int>? highlight;
  final void Function(int index)? onPick;
  final void Function(double dx, double dy)? onDrag;
  final void Function(double deltaY)? onWheel;
  final VoidCallback? onReset;
  final VoidCallback? onPanEnd;
  final StructStyle style;

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(builder: (context, cons) {
      final w = cons.maxWidth.isFinite ? cons.maxWidth : 600.0;
      final h = cons.maxHeight.isFinite ? cons.maxHeight : 480.0;
      final pts = projectGeometry(geometry, camera, w, h,
          radiusScale: style.radiusScale);
      return GestureDetector(
        onTapUp: (d) {
          final hit = pickProjected(pts, d.localPosition.dx, d.localPosition.dy);
          if (hit != null) onPick?.call(hit);
        },
        onPanUpdate: (d) => onDrag?.call(d.delta.dx, d.delta.dy),
        onPanEnd: (_) => onPanEnd?.call(),
        onDoubleTap: () => onReset?.call(),
        child: Listener(
          onPointerSignal: (e) {
            if (e is PointerScrollEvent) onWheel?.call(e.scrollDelta.dy);
          },
          child: CustomPaint(
            size: Size(w, h),
            painter: _Struct3Painter(geometry, pts, selected,
                highlight ?? const <int>{}, style, camera),
          ),
        ),
      );
    });
  }
}

class _Struct3Painter extends CustomPainter {
  _Struct3Painter(this.g, this.pts, this.selected, this.highlight, this.style,
      this.cam);
  final Camera3 cam;
  final StructGeometry g;
  final List<Projected> pts;
  final Set<int> selected;
  final Set<int> highlight;
  final StructStyle style;

  @override
  void paint(Canvas canvas, Size size) {
    if (style == StructStyle.polyhedra && g.polys.isNotEmpty) {
      final faces = projectPolyFaces(g, cam, size.width, size.height);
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
    final centres = <int>{
      if (style == StructStyle.polyhedra)
        for (final p in g.polys) p.centre
    };
    final bondPaint = Paint()
      ..color = const Color(0xFF8A97A6)
      ..strokeWidth = 2.0
      ..strokeCap = StrokeCap.round;
    if (style.drawBonds && g.bonds.isNotEmpty) {
      // Dense original indices make the bond lookup independent of depth order.
      final pos = List<Offset>.filled(pts.length, Offset.zero);
      for (final p in pts) {
        pos[p.index] = Offset(p.x, p.y);
      }
      for (final b in g.bonds) {
        if (b.i<0 || b.i>=pos.length || b.j<0 || b.j>=pos.length) continue;
        canvas.drawLine(pos[b.i], pos[b.j], bondPaint);
      }
    }
    final fill = Paint();
    final outline = Paint()
      ..color = const Color(0x33000000)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.0;
    for (final p in pts) {
      final atom = g.atoms[p.index];
      if (centres.contains(p.index) && !selected.contains(p.index)) {
        continue;
      }
      final c = Offset(p.x, p.y);
      canvas.drawCircle(c, p.r, fill..color = Color(atom.color));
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
  }

  @override
  bool shouldRepaint(covariant _Struct3Painter old) => true;
}

/// 结构显示样式。Tkinter 版有球棍 / 空间填充 / 线框三种，这里保持一致。
enum StructStyle {
  ballStick,   // 球棍：半径按元素共价半径，画键
  spaceFill,   // 空间填充：半径放大 1.6 倍，不画键
  wireframe,   // 线框：原子缩成小点，只强调键
  polyhedra,   // 多面体：半透明配位多面体（论文插图那种）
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
