import 'dart:math' as math;

import 'package:flutter/material.dart';
import '../theme.dart' show Dim;

import 'mol_graph.dart';
import 'periodic_table.dart';

/// 2D 分子编辑器的画布（点一下放原子、拖拽移动、选中两个原子连键）。
///
/// 只做"画"这件事：化学正确性交给后端（MOL 块 → RDKit → SMILES）。
/// 这样不用在 Dart 里重写价键规则，也不会因为规则不全而给出错的 SMILES。
class MolEditor extends StatefulWidget {
  const MolEditor({super.key, this.initialElement = 'C'});

  final String initialElement;

  @override
  State<MolEditor> createState() => MolEditorState();
}

class MolEditorState extends State<MolEditor> {
  final MolGraph graph = MolGraph();
  String element = 'C';
  int bondOrder = 1;
  int bondStereo = 0; // 0 普通 / 1 楔形 / 6 虚线
  int? selected;
  int? bondSel; // 选中的键在 bonds 里的下标
  final Set<int> multiSel = <int>{}; // 框选出来的多个原子
  double? marqueeX0, marqueeY0, marqueeX1, marqueeY1;
  int? dragging;
  String hint = '点空白处放原子 · 拖原子移动 · 依次点两个原子连键';

  void setElement(String e) => setState(() => element = e);
  void setBondOrder(int o) => setState(() => bondOrder = o);
  void setBondStereo(int st) => setState(() => bondStereo = st);

  void addAt(double x, double y) {
    setState(() {
      graph.snapshot();
      graph.addAtom(element, x, y);
      hint = '已放 ' + graph.atomCount.toString() + ' 个原子';
    });
  }

  void tapAt(double x, double y) {
    lastX = x;
    lastY = y;
    // 先看是不是点在键上（键比原子细，优先级低才不会被抢）
    final bHit = graph.hitBond(x, y);
    if (bHit != null && graph.hitAtom(x, y) == null) {
      setState(() {
        bondSel = bHit;
        selected = null;
        final b = graph.bonds[bHit];
        hint = '已选键 ' +
            (b.a + 1).toString() +
            '-' +
            (b.b + 1).toString() +
            '（可改键级 / 删键）';
      });
      return;
    }
    final hit = graph.hitAtom(x, y);
    if (hit == null) {
      addAt(x, y);
      return;
    }
    bondSel = null;
    setState(() {
      if (selected == null) {
        selected = hit;
        hint = '已选原子 ' + (hit + 1).toString() + '，再点一个原子连键';
      } else if (selected == hit) {
        selected = null;
        hint = '取消选择';
      } else {
        graph.snapshot();
        final ok = graph.addBond(selected!, hit, bondOrder, bondStereo);
        hint = ok
            ? '连键 ' + (selected! + 1).toString() + '–' + (hit + 1).toString()
            : '这两个原子已经连过了';
        selected = null;
      }
    });
  }


  /// 把选中的键改成指定键级。
  void changeBondOrder(int order) {
    final i = bondSel;
    if (i == null) {
      setState(() => hint = '先点一根键再改键级');
      return;
    }
    setState(() {
      graph.snapshot();
      final b = graph.bonds[i];
      graph.setBondOrder(b.a, b.b, order);
      hint = '键级已改成 ' + order.toString();
    });
  }

  /// 删掉选中的键。
  void deleteBond() {
    final i = bondSel;
    if (i == null) {
      setState(() => hint = '先点一根键再删除');
      return;
    }
    setState(() {
      graph.snapshot();
      final b = graph.bonds[i];
      graph.removeBond(b.a, b.b);
      bondSel = null;
      hint = '已删键';
    });
  }

  /// 开始拖拽：点在空白处就起框选，点在原子上就准备移动。
  void dragStart(double x, double y) {
    final hit = graph.hitAtom(x, y);
    if (hit == null) {
      marqueeX0 = x;
      marqueeY0 = y;
      marqueeX1 = x;
      marqueeY1 = y;
      return;
    }
    dragging = hit;
    if (!multiSel.contains(hit)) {
      multiSel
        ..clear()
        ..add(hit);
    }
  }

  /// 拖动中：框选只更新矩形；拖原子则整组移动。
  void dragUpdate(double x, double y, double dx, double dy) {
    if (marqueeX0 != null) {
      setState(() {
        marqueeX1 = x;
        marqueeY1 = y;
      });
      return;
    }
    final drag = dragging;
    if (drag == null) return;
    setState(() {
      final moving = multiSel.contains(drag) ? multiSel.toList() : [drag];
      for (final i in moving) {
        graph.moveAtom(i, graph.atoms[i].x + dx, graph.atoms[i].y + dy);
      }
    });
  }

  /// 松手：结算框选范围。
  void dragEnd() {
    if (marqueeX0 != null) {
      final x0 = marqueeX0!, y0 = marqueeY0!;
      final x1 = marqueeX1 ?? x0, y1 = marqueeY1 ?? y0;
      final left = x0 < x1 ? x0 : x1, right = x0 < x1 ? x1 : x0;
      final top = y0 < y1 ? y0 : y1, bottom = y0 < y1 ? y1 : y0;
      setState(() {
        multiSel.clear();
        for (var i = 0; i < graph.atomCount; i++) {
          final a = graph.atoms[i];
          if (a.x >= left && a.x <= right && a.y >= top && a.y <= bottom) {
            multiSel.add(i);
          }
        }
        marqueeX0 = marqueeY0 = marqueeX1 = marqueeY1 = null;
        hint = '已选 ' + multiSel.length.toString() + ' 个原子';
      });
    }
    dragging = null;
  }

  void deleteSelected() {
    final i = selected;
    if (i == null) {
      setState(() => hint = '先点一个原子再删除');
      return;
    }
    setState(() {
      graph.snapshot();
      graph.removeAtom(i);
      selected = null;
      hint = '已删原子';
    });
  }


  /// 删掉所有框选的原子。
  void deleteSelection() {
    if (multiSel.isEmpty) {
      setState(() => hint = '先在空白处拖一个框选中若干原子');
      return;
    }
    setState(() {
      graph.snapshot();
      final idx = multiSel.toList()..sort((a, b) => b.compareTo(a));
      for (final i in idx) {
        graph.removeAtom(i);
      }
      multiSel.clear();
      selected = null;
      hint = '已删 ' + idx.length.toString() + ' 个原子';
    });
  }

  /// 全选所有原子。
  void selectAll() {
    setState(() {
      multiSel
        ..clear()
        ..addAll(List<int>.generate(graph.atomCount, (i) => i));
      hint = '已选 ' + multiSel.length.toString() + ' 个原子';
    });
  }

  void addRingTemplate(int n, {bool aromatic = false}) {
    setState(() {
      graph.snapshot();
      graph.addRing(
          count: n,
          cx: lastX ?? 220,
          cy: lastY ?? 180,
          radius: n == 6 ? 52 : 44,
          element: element,
          aromatic: aromatic);
      hint = '已插入 ' + (aromatic ? '苯环' : n.toString() + ' 元环');
    });
  }

  void undoEdit() {
    setState(() {
      hint = graph.undo() ? '已撤销' : '没有可撤销的操作';
      selected = null;
    });
  }

  void redoEdit() {
    setState(() {
      hint = graph.redo() ? '已重做' : '没有可重做的操作';
      selected = null;
    });
  }

  /// 记住最后一次点击位置，环模板就插在那儿附近。
  double? lastX;
  double? lastY;

  void clearAll() {
    setState(() {
      graph.snapshot();
      graph.clear();
      selected = null;
      hint = '已清空';
    });
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.all(6),
          child: Wrap(spacing: 4, runSpacing: 4, children: [
            for (final e in const ['C', 'N', 'O', 'S', 'P', 'F', 'Cl', 'Br'])
              _chip(e, element == e, () => setElement(e)),
            const SizedBox(width: 8),
            _chip('单键', bondOrder == 1, () => setBondOrder(1)),
            _chip('双键', bondOrder == 2, () => setBondOrder(2)),
            _chip('楔形键', bondStereo == 1, () => setBondStereo(1)),
            _chip('虚线键', bondStereo == 6, () => setBondStereo(6)),
            _chip('普通键', bondStereo == 0, () => setBondStereo(0)),
            const SizedBox(width: 8),
            _chip('苯环', false, () => addRingTemplate(6, aromatic: true)),
            _chip('六元环', false, () => addRingTemplate(6)),
            _chip('五元环', false, () => addRingTemplate(5)),
            const SizedBox(width: 8),
            _chip('撤销', false, undoEdit),
            _chip('重做', false, redoEdit),
            _chip('更多元素…', false, () async {
              final sym = await showElementPicker(context);
              if (sym != null) setElement(sym);
            }),
            _chip('键→单', false, () => changeBondOrder(1)),
            _chip('键→双', false, () => changeBondOrder(2)),
            _chip('键→三', false, () => changeBondOrder(3)),
            _chip('删键', false, deleteBond),
            _chip('全选', false, selectAll),
            _chip('删除选中', false, deleteSelection),
            _chip('删除原子', false, deleteSelected),
            _chip('清空', false, clearAll),
          ]),
        ),
        Expanded(
          child: GestureDetector(
            onTapUp: (d) => tapAt(d.localPosition.dx, d.localPosition.dy),
            onPanStart: (d) => dragStart(
                d.localPosition.dx, d.localPosition.dy),
            onPanUpdate: (d) => dragUpdate(
                d.localPosition.dx, d.localPosition.dy, d.delta.dx, d.delta.dy),
            onPanEnd: (_) => dragEnd(),
            child: CustomPaint(
              painter: _MolPainter(graph, selected, multiSel, marqueeX0,
                  marqueeY0, marqueeX1, marqueeY1),
              child: const SizedBox.expand(),
            ),
          ),
        ),
        Padding(
          padding: const EdgeInsets.all(6),
          child: Align(
            alignment: Alignment.centerLeft,
            child: Text(hint, style: const TextStyle(fontSize: 10.5)),
          ),
        ),
      ],
    );
  }

  Widget _chip(String label, bool on, VoidCallback onTap) {
    final colors = Theme.of(context).colorScheme;
    return GestureDetector(
      onTap: onTap,
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
        decoration: BoxDecoration(
          color: on ? colors.primary : colors.surfaceContainer,
          border: Border.all(color: colors.outlineVariant),
          borderRadius: BorderRadius.circular(4),
        ),
        child: Text(label,
            style: TextStyle(
                fontSize: 11,
                color: on ? colors.onPrimary : colors.onSurface)),
      ),
    );
  }
}

class _MolPainter extends CustomPainter {
  _MolPainter(this.g, this.selected, this.multi, this.mx0, this.my0, this.mx1,
      this.my1);
  final MolGraph g;
  final int? selected;
  final Set<int> multi;
  final double? mx0, my0, mx1, my1;

  @override
  void paint(Canvas canvas, Size size) {
    final bond = Paint()
      ..color = const Color(0xFF3A4A5E)
      ..strokeWidth = 2.0;
    for (final b in g.bonds) {
      if (b.a >= g.atoms.length || b.b >= g.atoms.length) continue;
      final p1 = Offset(g.atoms[b.a].x, g.atoms[b.a].y);
      final p2 = Offset(g.atoms[b.b].x, g.atoms[b.b].y);
      if (b.stereo == 1) {
        // 楔形：从 a 端的窄口张到 b 端
        final dx = p2.dx - p1.dx, dy = p2.dy - p1.dy;
        final len = math.sqrt(dx * dx + dy * dy);
        if (len > 0.01) {
          final nx = -dy / len * 5, ny = dx / len * 5;
          final path = Path()
            ..moveTo(p1.dx, p1.dy)
            ..lineTo(p2.dx + nx, p2.dy + ny)
            ..lineTo(p2.dx - nx, p2.dy - ny)
            ..close();
          canvas.drawPath(
              path, Paint()..color = const Color(0xFF3A4A5E));
        }
      } else if (b.stereo == 6) {
        // 虚线：沿键方向画 5 段短截线
        const segs = 5;
        for (var k = 0; k < segs; k++) {
          final t0 = k / segs, t1 = (k + 0.55) / segs;
          final a0 = Offset(p1.dx + (p2.dx - p1.dx) * t0,
              p1.dy + (p2.dy - p1.dy) * t0);
          final a1 = Offset(p1.dx + (p2.dx - p1.dx) * t1,
              p1.dy + (p2.dy - p1.dy) * t1);
          canvas.drawLine(a0, a1, bond);
        }
      } else {
        canvas.drawLine(p1, p2, bond);
      }
      if (b.order == 2) {
        // 双键：平行画第二条，按法向偏移 3 px
        final dx = p2.dx - p1.dx, dy = p2.dy - p1.dy;
        final len = (dx * dx + dy * dy);
        if (len > 0) {
          final n = 3.0 / (len == 0 ? 1 : (len).toString().length == 0 ? 1 : 1);
          final nx = -dy * 0.02 * n, ny = dx * 0.02 * n;
          canvas.drawLine(Offset(p1.dx + nx, p1.dy + ny),
              Offset(p2.dx + nx, p2.dy + ny), bond);
        }
      }
    }
    if (mx0 != null && my0 != null && mx1 != null && my1 != null) {
      final r = Rect.fromPoints(Offset(mx0!, my0!), Offset(mx1!, my1!));
      canvas.drawRect(
          r,
          Paint()
            ..color = const Color(0x331A5FD0)
            ..style = PaintingStyle.fill);
      canvas.drawRect(
          r,
          Paint()
            ..color = const Color(0xFF1A5FD0)
            ..style = PaintingStyle.stroke
            ..strokeWidth = 1);
    }
    for (var i = 0; i < g.atoms.length; i++) {
      final a = g.atoms[i];
      final c = Offset(a.x, a.y);
      canvas.drawCircle(
          c,
          13,
          Paint()
            ..color = i == selected
                ? const Color(0xFFFFC107)
                : (multi.contains(i)
                    ? const Color(0xFFCFE0FF)
                    : const Color(0xFFFFFFFF))
            ..style = PaintingStyle.fill);
      canvas.drawCircle(
          c,
          13,
          Paint()
            ..color = const Color(0xFF3A4A5E)
            ..style = PaintingStyle.stroke
            ..strokeWidth = 1.4);
      final tp = TextPainter(
        text: TextSpan(
            text: a.element,
            style: const TextStyle(fontFamily: Dim.font, fontFamilyFallback: Dim.fallback, fontSize: 11, color: Color(0xFF17212E))),
        textDirection: TextDirection.ltr,
      )..layout();
      tp.paint(canvas, c - Offset(tp.width / 2, tp.height / 2));
    }
  }

  @override
  bool shouldRepaint(covariant _MolPainter old) => true;
}
