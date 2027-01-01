import 'dart:math' as math;
import 'dart:typed_data' show Float32List;
import 'dart:ui' show PointMode;

import 'package:flutter/foundation.dart' show listEquals, setEquals;
import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';

import '../theme.dart' show Dim;
import 'drag_guard.dart';

part 'crystal_overlay.dart';
part 'crystal_depth.dart';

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
  MolPoly(this.element, this.centre, this.color, this.faces, [this.edgeMasks = const []]);
  final List<int> edgeMasks;
  final String element;
  final int centre;
  final int color;
  final List<List<List<double>>> faces;
}

/// A translated ligand is a display and measurement point, never an editable site.
class PeriodicSite {
  const PeriodicSite(this.source, this.shift, this.fraction, this.atom);
  final int source;
  final List<int> shift;
  final List<double> fraction;
  final Atom3 atom;
  String get label => '${atom.element} #${source + 1} · [${shift.join(" ")}]';
}

class StructGeometry {
  StructGeometry(this.atoms, this.bonds,
      [this.polys = const [], this.cell, this.viewId, this.periodic = const []]);
  final List<PeriodicSite> periodic;
  int get pointCount => atoms.length + periodic.length;
  bool isImage(int i) => i >= atoms.length && i < pointCount;
  PeriodicSite imageAt(int i) => periodic[i-atoms.length];
  Atom3 pointAt(int i) => isImage(i) ? imageAt(i).atom : atoms[i];
  String pointLabel(int i) =>
      isImage(i) ? imageAt(i).label : '${atoms[i].element} #${i + 1}';
  final CrystalCell? cell;
  final String? viewId;

  String get viewQuery =>
      viewId == null ? '' : '&view=${Uri.encodeQueryComponent(viewId!)}';
  final List<Atom3> atoms;
  final List<Bond3> bonds;
  final List<MolPoly> polys;

  bool get isEmpty => atoms.isEmpty;

  // The independent viewer receives triangle vertices, not neighbour IDs.
  // Resolve the original 3D positions, including translated ligands. Several
  // rows may legitimately occupy the same vertex. Never match screen pixels.
  Set<int> polySites(int index) {
    final poly = polys[index];
    final vertices = {
      for (final face in poly.faces)
        for (final v in face) (v[0], v[1], v[2]),
    };
    final ids = <int>{if (poly.centre >= 0 && poly.centre < atoms.length) poly.centre};
    for (var i = 0; i < pointCount; i++) {
      final p = pointAt(i);
      if (vertices.any((v) =>
          (v.$1 - p.x).abs() < 1e-7 &&
          (v.$2 - p.y).abs() < 1e-7 &&
          (v.$3 - p.z).abs() < 1e-7)) {
        ids.add(i);
      }
    }
    return ids;
  }

  static StructGeometry fromJson(Map<String, dynamic> j) {
    // The indices are shared by the inspector, edits and the measuring API.
    // Dropping a malformed row would silently reassign all subsequent picks.
    final atoms = <Atom3>[];
    for (final row in (j['atoms'] as List?) ?? const []) {
      if (row is! Map ||
          (row['index'] != null && row['index'] != atoms.length)) {
        throw const FormatException('原子索引与当前模型不匹配');
      }
      if (['x', 'y', 'z'].any((k) => row[k] is! num)) {
        throw const FormatException('缺少有效的原子坐标，请核对结构文件');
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
        if (f is! List || f.length != 3 || f.any((v) =>
            v is! List || v.length != 3 || v.any((x) => x is! num || !x.isFinite))) {
          throw const FormatException('多面体顶点坐标无效，请核对结构文件');
        }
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
      final masks = m['edge_masks'];
      if (masks != null && (masks is! List || masks.length != faces.length ||
          masks.any((v) => v is! int || v < 0 || v > 7))) {
        throw const FormatException('多面体棱线数据无效，请核对结构文件');
      }
      polys.add(MolPoly(
        (m['element'] ?? '?').toString(),
        (m['centre'] as num?)?.toInt() ?? -1,
        _parseColor((m['color'] ?? '#888888').toString()),
        faces,
        masks == null ? const [] : (masks as List).cast<int>(),
      ));
    }
    final cell = CrystalCell.fromJson(j);
    final images = <PeriodicSite>[];
    final keys = <(int, int, int, int)>{};
    for (final data in (j['periodic_sites'] as List? ?? const [])) {
      if (data is! Map || data['index'] != atoms.length + images.length ||
          cell == null || cell.corners.length != 8 || j['view_id'] == null) {
        throw const FormatException('周期像与当前晶胞不匹配');
      }
      final source = data['source_index'], shift = data['shift'], frac = data['frac'];
      if (source is! int || source < 0 || source >= atoms.length ||
          shift is! List || shift.length != 3 || shift.any((v) => v is! int) ||
          shift.every((v) => v == 0) || !keys.add((source, shift[0], shift[1], shift[2])) ||
          frac is! List || frac.length != 3 || frac.any((v) => v is! num || !v.isFinite)) {
        throw const FormatException('周期像来源或平移向量无效');
      }
      final base = atoms[source];
      final xyz = [base.x, base.y, base.z];
      final delta = shift.cast<int>();
      for (var i = 0; i < 3; i++) {
        final axis = cell.vector(i);
        for (var k = 0; k < 3; k++) {
          xyz[k] += delta[i] * axis[k];
        }
      }
      final translated = frac.cast<num>().map((v) => v.toDouble()).toList();
      final before = j['atoms'][source]['frac'];
      for (var i = 0; i < 3; i++) {
        final value = data['xyz'[i]];
        if (value is! num || !value.isFinite || !xyz[i].isFinite ||
            (xyz[i]-value).abs() > 1e-6 || before is! List || before.length != 3 ||
            before[i] is! num || !(before[i] as num).isFinite ||
            (translated[i]-(before[i] as num)-delta[i]).abs() > 1e-6) {
          throw const FormatException('周期像坐标与晶胞平移不一致');
        }
      }
      images.add(PeriodicSite(source, delta, translated,
          Atom3(base.element, xyz[0], xyz[1], xyz[2], base.radius, base.color)));
    }
    return StructGeometry(atoms, bonds, polys, cell, j['view_id'] as String?, images);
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
  Camera3({this.yaw = 0.6, this.pitch = 0.35, this.roll = 0, this.zoom = 1.0,
      this.panX = 0, this.panY = 0, bool? perspective,
      this.defaultPerspective = false}) : perspective = perspective ?? defaultPerspective;
  // Free 3D views start and reset in perspective. A planar or analytical
  // projection retains its own orthographic camera.
  Camera3.interactive() : this(defaultPerspective: true);
  final bool defaultPerspective;
  bool perspective;
  double yaw, pitch, roll, zoom;
  // Fractions of the current viewport. A pan moves every layer and pick target.
  double panX, panY;

  static const double maxPitch = 1.5533; // 89°

  VoidCallback checkpoint() {
    final orientation = (yaw: yaw, pitch: pitch, roll: roll);
    final view = (zoom: zoom, x: panX, y: panY, perspective: perspective);
    return () {
      yaw = orientation.yaw;
      pitch = orientation.pitch;
      roll = orientation.roll;
      zoom = view.zoom;
      panX = view.x;
      panY = view.y;
      perspective = view.perspective;
    };
  }

  void drag(double dx, double dy) {
    if (!dx.isFinite || !dy.isFinite) return;
    // Interpret drag in screen coordinates even after aligning a lattice axis.
    final c = math.cos(roll), s = math.sin(roll);
    yaw += (c * dx - s * dy) * .010;
    pitch = (pitch + (s * dx + c * dy) * .010).clamp(-maxPitch, maxPitch);
  }

  void wheel(double deltaY) {
    if (deltaY == 0 || !deltaY.isFinite) return;
    final step = deltaY > 0 ? -1 : 1;
    zoom = (zoom * math.pow(1.12, step).toDouble()).clamp(0.25, 6.0);
  }

  /// Look along a direct lattice vector (not the normal to a Miller plane).
  void along(List<double> vector) {
    perspective = false;
    roll = 0;
    final horizontal = math.sqrt(vector[0] * vector[0] + vector[2] * vector[2]);
    yaw = horizontal < 1e-12 ? 0 : math.atan2(-vector[0], vector[2]);
    pitch = math.atan2(vector[1], horizontal);
    zoom = 1;
    panX = panY = 0;
  }

  /// The publication camera in workbench/crystal_views.py observes the
  /// centre from +[uvw]. Its up vector is projected c, or b for [001].
  void alignAxis(CrystalCell cell, int axis) {
    along(cell.vector(axis));
    final up = cell.vector(axis == 2 ? 1 : 2);
    final x = math.cos(yaw) * up[0] + math.sin(yaw) * up[2];
    final z = -math.sin(yaw) * up[0] + math.cos(yaw) * up[2];
    final y = math.cos(pitch) * up[1] - math.sin(pitch) * z;
    if (x.abs() + y.abs() > 1e-12) roll = math.atan2(x, y);
  }

  void reset() {
    perspective = defaultPerspective;
    roll = 0;
    yaw = 0.6;
    pitch = 0.35;
    zoom = 1.0;
    panX = panY = 0;
  }
}

/// 投影结果：屏幕坐标 + 半径 + 深度（越大越近）。
class Projected {
  const Projected(this.index, this.x, this.y, this.r, this.depth,
      [this.depthScale = 1.0]);
  final int index;
  final double x, y, r, depth, depthScale;

  // Use the same spherical marker as the cell, face and bond depth clips.
  // A large sphere can cover a nearer centre where the two volumes overlap.
  double? surface(double atX, double atY) {
    final dx = x - atX, dy = y - atY;
    final inside = r * r - dx * dx - dy * dy;
    return inside < 0 ? null : depth * depthScale + math.sqrt(inside);
  }

  bool intersects(Size size) {
    final dx = x - x.clamp(0.0, size.width);
    final dy = y - y.clamp(0.0, size.height);
    return dx * dx + dy * dy < r * r;
  }
}

/// One camera transform for drawing, depth clipping and picking. The server translates the
/// atoms, polyhedra and eight corners by the SAME centroid, not the cell centre.
class Projection3 {
  Projection3(StructGeometry g, Camera3 camera, double width, double height,
      {double padding = 24, double radiusScale = 1})
      : cy = math.cos(camera.yaw),
        sy = math.sin(camera.yaw),
        cp = math.cos(camera.pitch),
        sp = math.sin(camera.pitch),
        cr = math.cos(camera.roll),
        sr = math.sin(camera.roll) {
    final corners = g.cell?.corners ?? const <List<double>>[];
    final available = math.max(1.0, math.min(width, height) - 2 * padding);
    // Use a fixed 3D bounding sphere even without cell metadata. Fitting
    // the projected bounding box on each frame causes a rotating molecule
    // to grow as it turns edge-on. Molecule coordinates are origin-relative.
    final centre = corners.isEmpty ? const [0.0, 0.0, 0.0] : [
      for (var k = 0; k < 3; k++) (corners.first[k] + corners.last[k]) / 2
    ];
    var radius = 1e-9;
    void include(double x, double y, double z, double r) {
      final dx = x - centre[0], dy = y - centre[1], dz = z - centre[2];
      radius = math.max(radius, math.sqrt(dx*dx + dy*dy + dz*dz) + r);
    }
    for (final p in corners) {
      include(p[0], p[1], p[2], 0);
    }
    for (final a in g.atoms) {
      include(a.x, a.y, a.z, a.radius * math.max(
          corners.isEmpty ? StructStyle.spaceFill.radiusScale : 1.0, radiusScale));
    }
    for (final site in g.periodic) {
      final a = site.atom;
      include(a.x, a.y, a.z, a.radius * StructStyle.polyhedra.radiusScale);
    }
    for (final poly in g.polys) {
      for (final face in poly.faces) {
        for (final v in face) {
          include(v[0], v[1], v[2], 0);
        }
      }
    }
    pivot = rotate(centre);
    // The eye is four bounding radii from the pivot; at every rotation all
    // vertices stay in front of the near plane. Fit the tangent cone once so
    // the visible extent never pumps as the molecule turns.
    inverseDistance = camera.perspective ? .25 / radius : 0;
    final fit = camera.perspective ? math.sqrt(15 / 16) : 1.0;
    scale = available * camera.zoom * fit / (2 * radius);
    ox = width * (.5 + camera.panX);
    oy = height * (.5 + camera.panY);
  }
  final double cy, sy, cp, sp, cr, sr;
  late final double scale, ox, oy, inverseDistance;
  late final List<double> pivot;

  List<double> rotate(List<double> p) {
    final z = -sy * p[0] + cy * p[2];
    final x = cy * p[0] + sy * p[2], y = cp * p[1] - sp * z;
    return [cr * x - sr * y, sr * x + cr * y, sp * p[1] + cp * z];
  }

  // Right-handed basis: +X right, +Y up, +Z toward the observer, as in
  // crystal3d.Camera and CrystalPose. Use the same homogeneous divide for
  // screen x, y and depth. Linear interpolation along projected edges and
  // triangle planes is then valid even for foreshortened geometry.
  double _magnification(double z) => 1 / (1 - (z - pivot[2]) * inverseDistance);
  double depth(List<double> rotated) =>
      (rotated[2] - pivot[2]) * _magnification(rotated[2]);
  double pixelDepth(List<double> rotated) => depth(rotated) * scale;

  Offset screen(List<double> rotated) {
    final s = scale * _magnification(rotated[2]);
    return Offset(ox + (rotated[0] - pivot[0]) * s,
                  oy - (rotated[1] - pivot[1]) * s);
  }

  List<Projected> atoms(StructGeometry g, double radiusScale, {bool images = false,
      Iterable<int> measured = const []}) {
    // Keep only explicitly measured periodic neighbours visible after a style
    // change. Their stable indices must not be replaced by the source sites.
    final keep = images || g.periodic.isEmpty ? const <int>[] :
        measured.where(g.isImage).toSet().toList(growable: false);
    final out = List<Projected>.generate(images ? g.pointCount : g.atoms.length + keep.length, (j) {
      final i = images || j < g.atoms.length ? j : keep[j - g.atoms.length];
      final a = g.pointAt(i);
      final rotated = rotate([a.x, a.y, a.z]);
      final at = screen(rotated);
      // Sites remain round markers centred on their actual projected
      // coordinates. No atom radius is used to calculate a measurement.
      final r = a.radius * scale * radiusScale * _magnification(rotated[2]);
      return Projected(i, at.dx, at.dy, math.max(1.6, r), depth(rotated), scale);
    }, growable: false);
    out.sort((a, b) {
      final order = a.depth.compareTo(b.depth);
      return order == 0 ? a.index.compareTo(b.index) : order;
    });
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
  FaceProj(this.depth, this.pts, this.facesViewer, this.color,
      [this.z = const [], this.edgeMask = 7, this.polyIndex = -1]);
  final int polyIndex;
  final int edgeMask;
  final List<double> z;
  late final Rect bounds = Rect.fromPoints(pts[0],pts[1]).expandToInclude(Rect.fromPoints(pts[1],pts[2]));
  final double depth;
  final List<Offset> pts;
  // Outward triangles facing a +Z viewer have a negative signed area in screen space
  // (Y points down). Projected winding also works for off-axis perspective.
  final bool facesViewer;
  final int color;

  // Interpolate the same screen-space depths used by the clipping pass.
  // A triangle's average depth alone is insufficient at a crossing.
  double? depthAt(Offset point) {
    if (!bounds.inflate(1e-6).contains(point) || z.length != 3) return null;
    final a = pts[0], u = pts[1] - a, v = pts[2] - a, d = point - a;
    final det = u.dx * v.dy - u.dy * v.dx;
    if (det.abs() < 1e-6) return null;
    final s = (d.dx * v.dy - d.dy * v.dx) / det;
    final t = (u.dx * d.dy - u.dy * d.dx) / det;
    if (s < -1e-8 || t < -1e-8 || s + t > 1 + 1e-8) return null;
    return z[0] + (z[1] - z[0]) * s + (z[2] - z[0]) * t;
  }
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
  return _projectFaces(g, frame);
}

List<FaceProj> _projectFaces(StructGeometry g, Projection3 frame) {
  final rot = frame.rotate;
  final out = <FaceProj>[];
  for (final (polyIndex, poly) in g.polys.indexed) {
    for (final (index, f) in poly.faces.indexed) {
      final r0 = rot(f[0]), r1 = rot(f[1]), r2 = rot(f[2]);
      // A face parallel to the optical axis can still be visible off-axis.
      final points = [frame.screen(r0), frame.screen(r1), frame.screen(r2)];
      final u = points[1] - points[0], v = points[2] - points[0];
      final det = u.dx * v.dy - u.dy * v.dx;
      if (det.abs() < 1e-6) continue;
      out.add(FaceProj(
        (frame.depth(r0) + frame.depth(r1) + frame.depth(r2)) / 3.0,
        points,
        det < 0,
        poly.color,
        [frame.pixelDepth(r0), frame.pixelDepth(r1), frame.pixelDepth(r2)],
        poly.edgeMasks.isEmpty ? 7 : poly.edgeMasks[index],
        polyIndex,
      ));
    }
  }
  out.sort((a, b) => a.depth.compareTo(b.depth));
  return out;
}

/// Prefer a visible surface over the hit slop of its neighbour. A depth tie
/// retains the last painted atom (stable depth then index ordering).
int? pickProjected(List<Projected> pts, double x, double y,
    {double slack = 1.3, Size? viewport}) {
  if (viewport != null && !(Offset.zero & viewport).contains(Offset(x, y))) return null;
  int? best, surfaceHit;
  var front = double.negativeInfinity;
  var nearest = double.infinity;
  for (final p in pts.reversed) {
    if (viewport != null && !p.intersects(viewport)) continue;
    final dx = p.x - x, dy = p.y - y;
    final d2 = dx * dx + dy * dy;
    if (d2 <= p.r * p.r) {
      final z = p.surface(x, y);
      if (z != null && z > front) {
        surfaceHit = p.index;
        front = z;
      }
      continue;
    }
    if (surfaceHit != null) continue;
    // Compare distances to the disk, not the centre. A fully occluded
    // smaller site must never win, even if it has a larger hit margin.
    if (d2 > (p.r + 5) * (p.r + 5)) continue;
    final gap = math.sqrt(d2) - p.r;
    if (gap >= nearest - 1e-8) continue;
    nearest = gap;
    final limit = math.max(math.min(p.r * slack, p.r + 3), 5.0);
    best = d2 <= limit * limit ? p.index : null;
  }
  return surfaceHit ?? best;
}

/// 画布：用本地投影直接绘制结构（拖动不掉帧）。
class Struct3View extends StatefulWidget {
  const Struct3View({
    super.key,
    required this.geometry,
    required this.camera,
    this.selected = const <int>{},
    this.order = const <int>[],
    this.letteredPicks = false,
    this.showCell = true,
    this.showAxes = true,
    this.highlight,
    this.onPick,
    this.onBond,
    this.onPoly,
    this.onDrag,
    this.onWheel,
    this.onReset,
    this.captureCamera,
    this.onPanEnd,
    this.style = StructStyle.ballStick,
  });

  final StructGeometry geometry;
  final Camera3 camera;
  final Set<int> selected;
  final List<int> order;
  final bool letteredPicks;
  final bool showCell, showAxes;
  final Set<int>? highlight;
  final void Function(int index)? onPick;
  final ValueChanged<int>? onBond, onPoly;
  final void Function(double dx, double dy)? onDrag;
  final void Function(double deltaY)? onWheel;
  final VoidCallback? onReset;
  final VoidCallback Function()? captureCamera;
  final VoidCallback? onPanEnd;
  final StructStyle style;

  @override
  State<Struct3View> createState() => _Struct3ViewState();
}

class _Struct3ViewState extends State<Struct3View> {
  Offset? _lastEmpty;
  DateTime? _lastTime;
  Object? _pressedFrame;
  final _drag = DragGuard();
  VoidCallback? _restore;

  @override
  void didUpdateWidget(Struct3View oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (_drag.active && (widget.geometry.atoms != oldWidget.geometry.atoms ||
        widget.style != oldWidget.style || widget.onDrag == null)) {
      _drag.end();
      _restore?.call();
      _restore = null;
    }
  }

  @override
  void dispose() {
    _drag.end();
    _restore?.call();
    super.dispose();
  }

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
      final pts = frame.atoms(geometry, style.radiusScale,
          images: style == StructStyle.polyhedra, measured: widget.order);
      final size = Size(w, h);
      final inFrame = pts.any((p) => p.intersects(size));
      final english = Localizations.maybeLocaleOf(context)?.languageCode == 'en';
      final pose = (geometry.atoms, geometry.bonds, geometry.polys, style, size,
          camera.yaw, camera.pitch, camera.roll, camera.zoom, camera.panX,
          camera.panY, camera.perspective);
      final painter = _Struct3Painter(
          geometry,
          pts,
          widget.selected.isEmpty ? const <int>{} : Set.unmodifiable(widget.selected),
          widget.highlight?.isNotEmpty == true ? Set.unmodifiable(widget.highlight!) : const <int>{},
          style,
          Camera3(yaw:camera.yaw,pitch:camera.pitch,roll:camera.roll,zoom:camera.zoom,panX:camera.panX,panY:camera.panY,perspective:camera.perspective),
          frame,
          widget.showCell,
          widget.showAxes,
          widget.letteredPicks,
          widget.order.isEmpty ? const <int>[] : List.unmodifiable(widget.order));
      return GestureDetector(
        behavior: HitTestBehavior.opaque,
        onTapUp: (d) {
          // A wheel event or a scene replacement between press and release
          // must not select whatever moved underneath the pointer.
          if (_pressedFrame != pose) return;
          _pressedFrame = null;
          final hit = inFrame
              ? pickProjected(pts, d.localPosition.dx, d.localPosition.dy, viewport: size)
              : null;
          // Flutter's double tap recognizer also consumes two fast clicks on
          // adjacent sites. Only two clicks on empty canvas should reset.
          if (hit != null) {
            _lastEmpty = null;
            widget.onPick?.call(hit);
          } else {
            if (inFrame && painter.pickObject(d.localPosition, size,
                widget.onBond, widget.onPoly)) {
              _lastEmpty = null;
              return;
            }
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
        dragStartBehavior: DragStartBehavior.down,
        onPanStart: (_) {
          if (widget.onDrag == null || _pressedFrame != pose) return;
          _pressedFrame = null;
          _lastEmpty = null;
          _restore = widget.captureCamera?.call() ?? camera.checkpoint();
          _drag.begin(context, () {
            _restore?.call();
            _restore = null;
            if (mounted) setState(() {});
          });
        },
        onPanUpdate: (d) {
          if (!_drag.active) return;
          widget.onDrag?.call(d.delta.dx, d.delta.dy);
        },
        onPanCancel: _drag.cancel,
        onPanEnd: (_) {
          if (!_drag.active) return;
          _drag.end();
          _restore = null;
          widget.onPanEnd?.call();
        },
        child: Listener(
          behavior: HitTestBehavior.opaque,
          onPointerDown: (e) => _pressedFrame = e.buttons == kPrimaryButton ? pose : null,
          onPointerCancel: (_) {
            _pressedFrame = null;
            _drag.cancel();
          },
          onPointerSignal: (e) {
            if (!_drag.active && e is PointerScrollEvent && e.scrollDelta.dy != 0 && widget.onWheel != null) {
              GestureBinding.instance.pointerSignalResolver.register(e, (_) {
                _pressedFrame = null;
                _lastEmpty = null;
                if (mounted) widget.onWheel?.call(e.scrollDelta.dy);
              });
            }
          },
          child: ClipRect(
              child: Stack(fit: StackFit.expand, alignment: Alignment.center, children: [
            CustomPaint(
            size: Size(w, h),
            // The unchanged structure may sit behind a rotating dialog.
            isComplex: geometry.atoms.length >= 128,
            painter: painter,
          ),
          if (!inFrame)
            Center(
              child: Material(
                color: Colors.transparent,
                child: geometry.isEmpty
                    ? Text(english ? 'No atomic sites to display' : '没有可显示的原子位点')
                    : widget.onReset == null
                        ? Text(english ? 'No atoms in view' : '当前视野内没有原子')
                        : FilledButton.icon(
                            key: const Key('restore-structure-view'),
                            onPressed: widget.onReset,
                            icon: const Icon(Icons.center_focus_strong),
                            label: Text(english ? 'Show all atoms' : '复位并显示全部原子')),
              ),
            ),
          ])),
        ),
      );
    });
  }
}

class _Struct3Painter extends CustomPainter {
  _Struct3Painter(this.g, this.pts, this.selected, this.highlight, this.style,
      this.cam, this.frame, this.showCell, this.showAxes, this.letteredPicks, this.order);
  final Projection3 frame;
  final bool showCell, showAxes, letteredPicks;
  final List<int> order;
  final Camera3 cam;
  final StructGeometry g;
  final List<Projected> pts;
  final Set<int> selected;
  final Set<int> highlight;
  final StructStyle style;
  late final faces = style == StructStyle.polyhedra && g.polys.isNotEmpty && !g.isEmpty
      ? _projectFaces(g, frame) : const <FaceProj>[];

  bool pickObject(Offset at, Size size, ValueChanged<int>? onBond,
      ValueChanged<int>? onPoly) {
    if (!(Offset.zero & size).contains(at)) return false;
    if (onBond != null && style.drawBonds && g.bonds.isNotEmpty) {
      final depth = _CrystalDepth(pts, frame.scale, size, g.pointCount);
      final index = depth.pickBond(g.bonds, at);
      if (index != null) {
        onBond(index);
        return true;
      }
    }
    if (onPoly != null && faces.isNotEmpty) {
      var nearest = double.negativeInfinity;
      int? index;
      for (final face in faces) {
        final z = face.depthAt(at);
        if (z != null && z >= nearest) {
          nearest = z;
          index = face.polyIndex;
        }
      }
      if (index != null) {
        onPoly(index);
        return true;
      }
    }
    return false;
  }

  @override
  void paint(Canvas canvas, Size size) {
    final cell = g.cell;
    final fill = Paint();
    final outline = Paint()
      ..color = const Color(0x33000000)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.0;
    final depth = _CrystalDepth(pts, frame.scale, size, g.pointCount);
    final gradients = pts.length < 500 && style != StructStyle.polyhedra;
    for (final p in pts) {
      if (!p.intersects(size)) continue;
      final visibility = depth.clipSphere(canvas, p);
      if (visibility == _SphereClip.hidden) continue;
      final atom = g.pointAt(p.index);
      // Keep small centre markers in polyhedra too, so every hit is visible.
      final c = Offset(p.x, p.y);
      final base = Color(atom.color);
      if (p.r >= 5 && gradients) {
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
        if (gradients) fill.shader = null;
        fill.color = base;
      }
      canvas.drawCircle(c, p.r, fill);
      canvas.drawCircle(c, p.r, outline);
      if (g.isImage(p.index)) {
        canvas.drawCircle(c, p.r * .7, Paint()
          ..style = PaintingStyle.stroke
          ..strokeWidth = math.max(.8, p.r * .13)
          ..color = Colors.white);
      }
      if (selected.contains(p.index) || highlight.contains(p.index)) {
        canvas.drawCircle(
            c,
            p.r * .85,
            Paint()
              ..color = selected.contains(p.index)
                  ? const Color(0xFFEC8900)
                  : const Color(0xFF1A5FD0)
              ..style = PaintingStyle.stroke
              ..strokeWidth = math.min(2.7, p.r * .30));
      }
      if (visibility == _SphereClip.clipped) canvas.restore();
    }
    if (style.drawBonds && g.bonds.isNotEmpty) {
      depth.bonds(canvas, g.bonds);
    }
    if (cell != null && showCell && faces.isNotEmpty) {
      _drawCell(canvas, frame, cell, showAxes, depth, faces, behind: true);
    }
    if (order.isNotEmpty && faces.isNotEmpty) {
      _drawMeasurement(canvas, pts, order, depth, letteredPicks, faces, behind: true);
    }
    for (final f in faces) {
      depth.face(canvas, f);
    }
    if (cell != null && showCell) {
      _drawCell(canvas, frame, cell, showAxes, depth, faces);
    }
    if (cell != null && showAxes) {
      if (showCell) _drawAxisLabels(canvas, frame, cell, depth);
      _drawCompass(canvas, size, frame, cell, depth);
    }
    if (order.isNotEmpty) {
      _drawMeasurement(canvas, pts, order, depth, letteredPicks, faces);
    }
  }

  @override
  bool shouldRepaint(covariant _Struct3Painter old) =>
      g != old.g ||
      cam.yaw != old.cam.yaw || cam.pitch != old.cam.pitch ||
      cam.perspective != old.cam.perspective || cam.roll != old.cam.roll ||
      cam.zoom != old.cam.zoom || cam.panX != old.cam.panX || cam.panY != old.cam.panY ||
      style != old.style || showCell != old.showCell || showAxes != old.showAxes ||
      letteredPicks != old.letteredPicks ||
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
