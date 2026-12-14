import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../theme.dart';
import 'mol3d.dart';

/// 可交互的分子三维视图：拖拽旋转 / 滚轮缩放 / 点原子测量。
///
/// 对照 chemistry.ink/mol：那边用 WebGL，这里用本地渲染层，
/// 坐标来自 /api/molecule/geometry（RDKit ETKDG 三维构象）。
class Molecule3dDialog extends StatefulWidget {
  const Molecule3dDialog({
    super.key,
    required this.geometry,
    required this.title,
    required this.tok,
  });

  final StructGeometry geometry;
  final String title;
  final Tok tok;

  @override
  State<Molecule3dDialog> createState() => _Molecule3dDialogState();
}

class _Molecule3dDialogState extends State<Molecule3dDialog> {
  final Camera3 _cam = Camera3();
  final List<int> _picked = <int>[];

  void _pick(int i) {
    setState(() {
      if (_picked.contains(i)) {
        _picked.remove(i);
      } else {
        if (_picked.length >= 4) _picked.clear();
        _picked.add(i);
      }
    });
  }

  List<double> _pos(int i) {
    final a = widget.geometry.atoms[i];
    return [a.x, a.y, a.z];
  }

  static double _dist(List<double> a, List<double> b) {
    final dx = a[0] - b[0], dy = a[1] - b[1], dz = a[2] - b[2];
    return math.sqrt(dx * dx + dy * dy + dz * dz);
  }

  static double _angle(List<double> a, List<double> b, List<double> c) {
    final v1 = [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
    final v2 = [c[0] - b[0], c[1] - b[1], c[2] - b[2]];
    final n1 = math.sqrt(v1[0] * v1[0] + v1[1] * v1[1] + v1[2] * v1[2]);
    final n2 = math.sqrt(v2[0] * v2[0] + v2[1] * v2[1] + v2[2] * v2[2]);
    if (n1 < 1e-9 || n2 < 1e-9) return 0;
    var cos = (v1[0] * v2[0] + v1[1] * v2[1] + v1[2] * v2[2]) / (n1 * n2);
    cos = cos.clamp(-1.0, 1.0);
    return math.acos(cos) * 180 / math.pi;
  }

  static double _torsion(List<double> p1, List<double> p2, List<double> p3,
      List<double> p4) {
    List<double> sub(List<double> a, List<double> b) =>
        [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
    List<double> cross(List<double> a, List<double> b) => [
          a[1] * b[2] - a[2] * b[1],
          a[2] * b[0] - a[0] * b[2],
          a[0] * b[1] - a[1] * b[0],
        ];
    double dot(List<double> a, List<double> b) =>
        a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
    final b1 = sub(p2, p1), b2 = sub(p3, p2), b3 = sub(p4, p3);
    final n1 = cross(b1, b2), n2 = cross(b2, b3);
    final nb2 = math.sqrt(dot(b2, b2));
    if (nb2 < 1e-9) return 0;
    final m1 = cross(n1, [b2[0] / nb2, b2[1] / nb2, b2[2] / nb2]);
    return math.atan2(dot(m1, n2), dot(n1, n2)) * 180 / math.pi;
  }

  String _measurement() {
    if (_picked.length < 2) {
      return '点两个原子测键长，三个测键角，四个测扭转角';
    }
    final p = _picked.map(_pos).toList();
    final names = _picked
        .map((i) => widget.geometry.atoms[i].element + (i + 1).toString())
        .join(' – ');
    if (_picked.length == 2) {
      return names + '  ' + _dist(p[0], p[1]).toStringAsFixed(3) + ' Å';
    }
    if (_picked.length == 3) {
      return names +
          '  ' +
          _dist(p[0], p[1]).toStringAsFixed(3) +
          ' Å  ' +
          _angle(p[0], p[1], p[2]).toStringAsFixed(1) +
          '°';
    }
    return names +
        '  扭转 ' +
        _torsion(p[0], p[1], p[2], p[3]).toStringAsFixed(1) +
        '°';
  }

  @override
  Widget build(BuildContext context) {
    final tok = widget.tok;
    return Dialog(
      backgroundColor: tok.panel,
      child: SizedBox(
        width: 720,
        height: 560,
        child: Column(
          children: [
            Container(
              height: 34,
              padding: const EdgeInsets.symmetric(horizontal: 10),
              alignment: Alignment.centerLeft,
              child: Row(children: [
                Text('三维分子',
                    style: TextStyle(
                        fontSize: 12.5,
                        fontWeight: FontWeight.w600,
                        color: tok.text)),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(widget.title,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(fontSize: 10.5, color: tok.dim2)),
                ),
                Text('拖拽旋转 · 滚轮缩放 · 点原子测量',
                    style: TextStyle(fontSize: 9.5, color: tok.dim2)),
              ]),
            ),
            Divider(height: 1, color: tok.line),
            Expanded(
              child: Padding(
                padding: const EdgeInsets.all(6),
                child: Struct3View(
                  geometry: widget.geometry,
                  camera: _cam,
                  selected: _picked.toSet(),
                  style: StructStyle.ballStick,
                  onPick: _pick,
                  onDrag: (dx, dy) => setState(() => _cam.drag(dx, dy)),
                  onWheel: (dy) => setState(() => _cam.wheel(dy)),
                  onReset: () => setState(() => _cam.reset()),
                ),
              ),
            ),
            Container(
              height: 30,
              padding: const EdgeInsets.symmetric(horizontal: 10),
              decoration: BoxDecoration(
                color: tok.panel2,
                border: Border(top: BorderSide(color: tok.line)),
              ),
              child: Row(children: [
                Expanded(
                  child: Text(_measurement(),
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(fontSize: 10, color: tok.dim)),
                ),
                InkWell(
                  onTap: () => setState(_picked.clear),
                  child: Text('清空选择',
                      style: TextStyle(fontSize: 10, color: tok.accent)),
                ),
                const SizedBox(width: 12),
                InkWell(
                  onTap: () => Navigator.pop(context),
                  child: Text('关闭',
                      style: TextStyle(fontSize: 10, color: tok.accent)),
                ),
              ]),
            ),
          ],
        ),
      ),
    );
  }
}
