import 'dart:math' as math;

/// 分子编辑器的数据模型（纯数据 + 纯函数，便于单测）。
///
/// 界面只负责"点哪、拖哪"，几何与拓扑都在这里：
/// 原子带元素与平面坐标，键带两端与级数。导出 MOL 块交给后端换成 SMILES，
/// 这样我们不用在 Dart 里重写一遍价键规则。
class MolAtom {
  MolAtom(this.element, this.x, this.y);
  String element;
  double x;
  double y;
}

class MolBond {
  MolBond(this.a, this.b, [this.order = 1, this.stereo = 0]);
  int a;
  int b;
  int order;

  /// MOL 的键立体标记：0 普通、1 楔形、6 虚线。
  int stereo;

  bool touches(int i) => a == i || b == i;
}

class MolGraph {
  final List<MolAtom> atoms = <MolAtom>[];
  final List<MolBond> bonds = <MolBond>[];

  int get atomCount => atoms.length;
  int get bondCount => bonds.length;
  bool get isEmpty => atoms.isEmpty;

  int addAtom(String element, double x, double y) {
    atoms.add(MolAtom(element, x, y));
    return atoms.length - 1;
  }

  void moveAtom(int i, double x, double y) {
    if (i < 0 || i >= atoms.length) return;
    atoms[i]
      ..x = x
      ..y = y;
  }

  /// 加键；自连、越界、重复连接都会被拒绝（返回 false）。
  bool addBond(int i, int j, [int order = 1, int stereo = 0]) {
    if (i == j) return false;
    if (i < 0 || j < 0) return false;
    if (i >= atoms.length || j >= atoms.length) return false;
    for (final b in bonds) {
      if ((b.a == i && b.b == j) || (b.a == j && b.b == i)) return false;
    }
    bonds.add(MolBond(i, j, order, stereo));
    return true;
  }

  /// 删原子：连同它的键一起删，并把后面的原子下标前移。
  void removeAtom(int i) {
    if (i < 0 || i >= atoms.length) return;
    atoms.removeAt(i);
    bonds.removeWhere((b) => b.touches(i));
    for (final b in bonds) {
      if (b.a > i) b.a -= 1;
      if (b.b > i) b.b -= 1;
    }
  }

  void clear() {
    atoms.clear();
    bonds.clear();
  }

  /// 屏幕坐标 → MOL 坐标。MOL 里 1 单位约合 1 Å，屏幕上原子间距约 46 px，
  /// 所以除 46 正好落在 C–C 的 1.54 Å 量级。
  static const double pxPerAngstrom = 46.0;

  /// 生成 V2000 MOL 块。后端 RDKit 直接吃这个格式。
  String toMolBlock({String title = 'drawn'}) {
    final sb = StringBuffer();
    sb.writeln(title);
    sb.writeln('  crystal-ui');
    sb.writeln('');
    sb.writeln(
        '${atoms.length.toString().padLeft(3)}'
        '${bonds.length.toString().padLeft(3)}'
        '  0  0  0  0  0  0  0  0999 V2000');

    for (final a in atoms) {
      final x = (a.x / pxPerAngstrom).toStringAsFixed(4).padLeft(10);
      final y = (-a.y / pxPerAngstrom).toStringAsFixed(4).padLeft(10);
      final z = '    0.0000';
      final el = a.element.padRight(3);
      sb.writeln('$x$y$z $el 0  0  0  0  0  0  0  0  0  0  0  0');
    }
    for (final b in bonds) {
      sb.writeln('${(b.a + 1).toString().padLeft(3)}'
          '${(b.b + 1).toString().padLeft(3)}'
          '${b.order.toString().padLeft(3)}'
          '${b.stereo.toString().padLeft(3)}  0  0  0');
    }
    sb.writeln('M  END');
    return sb.toString();
  }

  /// 两点距离，界面判断"该不该连键"用。
  static double distance(double x1, double y1, double x2, double y2) {
    final dx = x1 - x2, dy = y1 - y2;
    return math.sqrt(dx * dx + dy * dy);
  }

  /// 找最近的原子（点选用）。
  int? hitAtom(double x, double y, {double radius = 16}) {
    int? best;
    var bestD = double.infinity;
    for (var i = 0; i < atoms.length; i++) {
      final d = distance(x, y, atoms[i].x, atoms[i].y);
      if (d < bestD && d <= radius) {
        bestD = d;
        best = i;
      }
    }
    return best;
  }
  // ---------------- 撤销栈 ----------------
  //
  // 存的是"整张图的快照"而不是操作日志：分子编辑的每一步都很小，
  // 快照实现简单且不会出现"重放顺序错了一步全乱"的问题。
  final List<String> _undo = <String>[];
  final List<String> _redo = <String>[];

  bool get canUndo => _undo.isNotEmpty;
  bool get canRedo => _redo.isNotEmpty;

  /// 在改动之前调用；界面所有会改模型的操作都要先调它。
  void snapshot() {
    _undo.add(_serialize());
    if (_undo.length > 100) _undo.removeAt(0);
    _redo.clear();
  }

  bool undo() {
    if (_undo.isEmpty) return false;
    _redo.add(_serialize());
    _restore(_undo.removeLast());
    return true;
  }

  bool redo() {
    if (_redo.isEmpty) return false;
    _undo.add(_serialize());
    _restore(_redo.removeLast());
    return true;
  }

  String _serialize() {
    final sb = StringBuffer();
    for (final a in atoms) {
      sb.writeln('${a.element}|${a.x}|${a.y}');
    }
    sb.writeln('--');
    for (final b in bonds) {
      sb.writeln('${b.a}|${b.b}|${b.order}|${b.stereo}');
    }
    return sb.toString();
  }

  void _restore(String s) {
    atoms.clear();
    bonds.clear();
    final parts = s.split('--');
    for (final line in parts.first.split('\n')) {
      if (line.trim().isEmpty) continue;
      final f = line.split('|');
      if (f.length < 3) continue;
      atoms.add(MolAtom(f[0], double.parse(f[1]), double.parse(f[2])));
    }
    if (parts.length > 1) {
      for (final line in parts[1].split('\n')) {
        if (line.trim().isEmpty) continue;
        final f = line.split('|');
        if (f.length < 3) continue;
        bonds.add(MolBond(int.parse(f[0]), int.parse(f[1]), int.parse(f[2]),
            f.length > 3 ? int.parse(f[3]) : 0));
      }
    }
  }


  // ---------------- 键编辑 ----------------
  //
  // 画错了不用删原子重画：点到键上就能改键级、改立体标记、删掉它。
  // 判定用"点到线段距离"，阈值 7 px —— 比原子半径小，两者不会抢。

  /// 找离 (x,y) 最近的键，返回它在 bonds 里的下标。
  int? hitBond(double x, double y, {double tol = 7}) {
    int? best;
    var bestD = double.infinity;
    for (var i = 0; i < bonds.length; i++) {
      final b = bonds[i];
      if (b.a >= atoms.length || b.b >= atoms.length) continue;
      final ax = atoms[b.a].x, ay = atoms[b.a].y;
      final bx = atoms[b.b].x, by = atoms[b.b].y;
      final d = _pointSegmentDistance(x, y, ax, ay, bx, by);
      if (d < bestD && d <= tol) {
        bestD = d;
        best = i;
      }
    }
    return best;
  }

  /// 点到线段的距离。
  static double _pointSegmentDistance(
      double px, double py, double ax, double ay, double bx, double by) {
    final dx = bx - ax, dy = by - ay;
    final len2 = dx * dx + dy * dy;
    if (len2 < 1e-9) return distance(px, py, ax, ay);
    var t = ((px - ax) * dx + (py - ay) * dy) / len2;
    if (t < 0) t = 0;
    if (t > 1) t = 1;
    return distance(px, py, ax + dx * t, ay + dy * t);
  }

  /// 改键级（1 单键 / 2 双键 / 3 三键）。返回是否改到了。
  bool setBondOrder(int a, int b, int order) {
    for (final bd in bonds) {
      if (bd.touches(a) && bd.touches(b)) {
        bd.order = order;
        return true;
      }
    }
    return false;
  }

  /// 改立体标记（0 普通 / 1 楔形 / 6 虚线）。
  bool setBondStereo(int a, int b, int stereo) {
    for (final bd in bonds) {
      if (bd.touches(a) && bd.touches(b)) {
        bd.stereo = stereo;
        return true;
      }
    }
    return false;
  }

  /// 删键（不动原子）。
  bool removeBond(int a, int b) {
    final before = bonds.length;
    bonds.removeWhere((bd) => bd.touches(a) && bd.touches(b));
    return bonds.length != before;
  }

  // ---------------- 环模板 ----------------
  //
  // 画环时不用手点六个原子：给圆心和半径，按正多边形摆好再连起来。
  // aromatic=true 时键级按 1/2 交替（苯环的画法）。
  List<int> addRing({
    int count = 6,
    required double cx,
    required double cy,
    double radius = 46,
    String element = 'C',
    bool aromatic = false,
  }) {
    final ids = <int>[];
    for (var i = 0; i < count; i++) {
      final ang = -math.pi / 2 + 2 * math.pi * i / count;
      ids.add(addAtom(element, cx + radius * math.cos(ang),
          cy + radius * math.sin(ang)));
    }
    for (var i = 0; i < count; i++) {
      final a = ids[i];
      final b = ids[(i + 1) % count];
      final order = aromatic && i.isOdd ? 2 : 1;
      addBond(a, b, order);
    }
    return ids;
  }
}
