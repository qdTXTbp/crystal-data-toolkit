import 'dart:math' as math;
import 'package:flutter/material.dart';
import 'package:flutter/gestures.dart';

/// Coordinates are logical pixels in the scene, independent of window and DPI.
/// The viewport is transient. Only deliberate moves enter the saved template.
class WorkflowCanvas extends StatefulWidget {
  const WorkflowCanvas(
      {super.key,
      required this.operations,
      required this.parents,
      required this.positions,
      required this.onMove,
      required this.tile,
      required this.names});
  final List<String> operations;
  final Map<String, String> parents;
  final Map<String, List<int>> positions;
  final void Function(String, List<int>) onMove;
  final Widget Function(String) tile;
  final Map<String, String> names;

  @override
  State<WorkflowCanvas> createState() => _CanvasState();
}

const _width = 144.0, _height = 134.0;
const _scene = Size(1360, 950);
const _center = Offset(_width / 2, _height / 2);

class _CanvasState extends State<WorkflowCanvas> {
  final view = TransformationController();
  String? moving;
  Offset? start, pending;
  bool focusAll = true;

  @override
  void dispose() {
    view.dispose();
    super.dispose();
  }

  Map<String, Offset> get locations {
    final points = <String, Offset>{};
    for (final (index, op) in widget.operations.indexed) {
      final xy = widget.positions[op];
      points[op] = xy == null
          ? Offset(14 + 170.0 * (index % 5), 18 + 163.0 * (index ~/ 5))
          : Offset(xy[0].toDouble(), xy[1].toDouble());
    }
    return points;
  }

  void fit(Size window, Map<String, Offset> points) {
    final box = points.values
        .map((p) => p & const Size(_width, _height))
        .reduce((a, b) => a.expandToInclude(b))
        .inflate(10);
    final s = math.min(
        1.0, math.min(window.width / box.width, window.height / box.height));
    final origin = window.center(Offset.zero) - box.center * s;
    view.value = Matrix4.identity()
      ..setEntry(0, 0, s)
      ..setEntry(1, 1, s)
      ..setEntry(2, 2, s)
      ..setTranslationRaw(origin.dx, origin.dy, 0);
  }

  void commit(String op) {
    final here = pending;
    setState(() {
      moving = null;
      pending = null;
      start = null;
    });
    if (here == null) return;
    final xy = [here.dx.round(), here.dy.round()];
    final next = Offset(xy[0].toDouble(), xy[1].toDouble());
    final all = locations;
    if (next == all[op]) return;
    if (all.entries.any((e) =>
        e.key != op &&
        (e.value & const Size(_width, _height))
            .overlaps(next & const Size(_width, _height)))) {
      ScaffoldMessenger.of(context)
          .showSnackBar(const SnackBar(content: Text('节点位置重叠，已还原。请拖到空白位置。')));
      return;
    }
    widget.onMove(op, xy);
  }

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    final points = locations;
    if (pending != null) points[moving!] = pending!;
    final order = [...widget.operations];
    if (moving != null) {
      order.remove(moving);
      order.add(moving!);
    }
    return SizedBox(
        height: 340,
        child: LayoutBuilder(builder: (context, c) {
          if (focusAll) {
            focusAll = false;
            WidgetsBinding.instance.addPostFrameCallback((_) {
              if (mounted) fit(c.biggest, locations);
            });
          }
          return DecoratedBox(
              decoration: BoxDecoration(
                  color: colors.surfaceContainerLow,
                  border: Border.all(color: colors.outlineVariant),
                  borderRadius: BorderRadius.circular(12)),
              child: ClipRRect(
                  borderRadius: BorderRadius.circular(12),
                  child: Stack(children: [
                    Positioned.fill(
                        child: InteractiveViewer(
                            transformationController: view,
                            constrained: false,
                            minScale: 0.12,
                            maxScale: 2.5,
                            boundaryMargin:
                                const EdgeInsets.all(double.infinity),
                            child: SizedBox.fromSize(
                                size: _scene,
                                child: CustomPaint(
                                    painter: _Connections(
                                        points,
                                        widget.parents,
                                        colors.primary,
                                        colors.outlineVariant),
                                    child: Stack(children: [
                                      for (final op in order)
                                        Positioned(
                                            key: ValueKey('workflow-node-$op'),
                                            left: points[op]!.dx,
                                            top: points[op]!.dy,
                                            width: _width,
                                            height: _height,
                                            child: Material(
                                                elevation: moving == op ? 5 : 0,
                                                color: colors.surface,
                                                shape: RoundedRectangleBorder(
                                                    borderRadius:
                                                        BorderRadius.circular(
                                                            12),
                                                    side: BorderSide(
                                                        color: colors
                                                            .outlineVariant)),
                                                child: Column(children: [
                                                  Tooltip(
                                                      message:
                                                          '拖动调整位置 · ${widget.names[op]}',
                                                      child: MouseRegion(
                                                          cursor:
                                                              SystemMouseCursors
                                                                  .move,
                                                          child:
                                                              GestureDetector(
                                                                  key: ValueKey(
                                                                      'workflow-move-$op'),
                                                                  behavior:
                                                                      HitTestBehavior
                                                                          .opaque,
                                                                  dragStartBehavior:
                                                                      DragStartBehavior
                                                                          .down,
                                                                  onPanStart:
                                                                      (d) {
                                                                    setState(
                                                                        () {
                                                                      moving =
                                                                          op;
                                                                      start = d
                                                                          .globalPosition;
                                                                      pending =
                                                                          points[
                                                                              op];
                                                                    });
                                                                  },
                                                                  onPanUpdate:
                                                                      (d) {
                                                                    if (moving !=
                                                                        op)
                                                                      return;
                                                                    final point = locations[
                                                                            op]! +
                                                                        (d.globalPosition -
                                                                                start!) /
                                                                            view.value.entry(0,
                                                                                0);
                                                                    setState(() => pending = Offset(
                                                                        point.dx.clamp(
                                                                            0,
                                                                            1200),
                                                                        point.dy.clamp(
                                                                            0,
                                                                            800)));
                                                                  },
                                                                  onPanEnd: (_) =>
                                                                      commit(
                                                                          op),
                                                                  onPanCancel: () =>
                                                                      setState(
                                                                          () {
                                                                        moving =
                                                                            null;
                                                                        pending =
                                                                            null;
                                                                        start =
                                                                            null;
                                                                      }),
                                                                  child: SizedBox(
                                                                      width:
                                                                          _width,
                                                                      height:
                                                                          28,
                                                                      child: Icon(
                                                                          Icons
                                                                              .drag_handle,
                                                                          size:
                                                                              22,
                                                                          color:
                                                                              colors.primary))))),
                                                  Expanded(
                                                      child: FittedBox(
                                                          fit: BoxFit.scaleDown,
                                                          child:
                                                              widget.tile(op))),
                                                ])))
                                    ]))))),
                    Positioned(
                        right: 4,
                        bottom: 4,
                        child: Material(
                            color: colors.surface,
                            elevation: 1,
                            borderRadius: BorderRadius.circular(24),
                            child: IconButton(
                                tooltip: '显示所有节点',
                                icon: const Icon(Icons.fit_screen_outlined),
                                onPressed: () => fit(c.biggest, points)))),
                  ])));
        }));
  }
}

class _Connections extends CustomPainter {
  _Connections(this.points, this.parents, this.color, this.grid);
  final Map<String, Offset> points;
  final Map<String, String> parents;
  final Color color, grid;
  @override
  void paint(Canvas canvas, Size size) {
    final dot = Paint()..color = grid;
    for (double x = 10; x < size.width; x += 20) {
      for (double y = 10; y < size.height; y += 20) {
        canvas.drawCircle(Offset(x, y), 1, dot);
      }
    }
    final pen = Paint()
      ..color = color
      ..strokeWidth = 2
      ..style = PaintingStyle.stroke
      ..strokeJoin = StrokeJoin.round;
    for (final entry in parents.entries) {
      final a = points[entry.value]! + _center,
          b = points[entry.key]! + _center;
      final diff = b - a;
      if (diff.distance < 1) continue;
      // Route long horizontal connections above intervening cards.
      final path = Path();
      if (diff.dx.abs() > 2 * _width && diff.dy.abs() < _height) {
        final rail = math.max(4.0, math.min(a.dy, b.dy) - _center.dy - 12);
        path.moveTo(a.dx, a.dy - _center.dy);
        path.lineTo(a.dx, rail);
        path.lineTo(b.dx, rail);
        path.lineTo(b.dx, b.dy - _center.dy);
      } else {
        final factor = 1 /
            math.max(diff.dx.abs() / _center.dx, diff.dy.abs() / _center.dy);
        if (factor >= 0.5) continue;
        final from = a + diff * factor, to = b - diff * factor;
        path.moveTo(from.dx, from.dy);
        path.lineTo(to.dx, to.dy);
      }
      canvas.drawPath(path, pen);
      final metric = path.computeMetrics().first;
      final tip = metric.getTangentForOffset(metric.length);
      if (tip == null) continue;
      final v = tip.vector, wing = Offset(-v.dy, v.dx) * 4;
      canvas.drawPath(
          Path()
            ..moveTo(tip.position.dx, tip.position.dy)
            ..relativeLineTo(-v.dx * 8 + wing.dx, -v.dy * 8 + wing.dy)
            ..relativeLineTo(-2 * wing.dx, -2 * wing.dy)
            ..close(),
          Paint()..color = color);
    }
  }

  @override
  bool shouldRepaint(_Connections oldDelegate) => true;
}
