import 'dart:math' as math;
import 'package:flutter/material.dart';
import 'package:flutter/gestures.dart';
import 'drag_guard.dart';

/// Coordinates are logical pixels in the scene, independent of window and DPI.
/// The viewport is transient. Only deliberate moves enter the saved template.
class WorkflowCanvas extends StatefulWidget {
  const WorkflowCanvas(
      {super.key,
      required this.operations,
      required this.parents,
      required this.positions,
      required this.onMove,
      this.dragStart,
      required this.tile,
      required this.names,this.english=false,this.stale=const {},this.failed,this.extended=false});
  final bool english;
  final bool extended;
  final Set<String> stale;
  final String? failed;
  final List<String> operations;
  final Map<String, String> parents;
  final Map<String, List<int>> positions;
  final void Function(String, List<int>) onMove;
  final Offset? Function(String op)? dragStart;
  final Widget Function(String) tile;
  final Map<String, String> names;

  @override
  State<WorkflowCanvas> createState() => _CanvasState();
}

const _width = 144.0, _height = 134.0;
const _center = Offset(_width / 2, _height / 2);

// The surrounding page can scroll on small windows. A default pan waits for
// twice the movement of a vertical drag, so the page would take the gesture.
// Only the dedicated handle starts earlier. Background pan and zoom are intact.
class _GripPan extends PanGestureRecognizer {
  @override
  bool hasSufficientGlobalDistanceToAccept(PointerDeviceKind kind, double? deviceTouchSlop) =>
      globalDistanceMoved.abs() > computeHitSlop(kind, gestureSettings) / 2;
}

class _CanvasState extends State<WorkflowCanvas> {
  final guard = DragGuard();
  final view = TransformationController();
  String? moving;
  Offset? start, pending;
  bool focusAll = true;

  @override
  void dispose() {
    guard.end();
    view.dispose();
    super.dispose();
  }

  Map<String, Offset> get locations {
    final points = <String, Offset>{};
    // Reserve explicit positions before placing defaults. A new instance can
    // change the index of a later method, but must not hide a moved card.
    Offset slot(int i) => Offset(14 + 170.0 * (i % 5), 18 + 163.0 * (i ~/ 5));
    const size = Size(_width, _height);
    bool blocked(Offset p) =>
        points.values.any((q) => (q & size).overlaps(p & size));
    for (final op in widget.operations) {
      final xy = widget.positions[op];
      if (xy == null) continue;
      final p = Offset(xy[0].toDouble(), xy[1].toDouble());
      if (!blocked(p)) points[op] = p;
    }
    final displaced = <String>[];
    for (final (index, op) in widget.operations.indexed) {
      if (points.containsKey(op)) continue;
      final p = slot(index);
      if (blocked(p)) {
        displaced.add(op);
      } else {
        points[op] = p;
      }
    }
    var free = 0;
    for (final op in displaced) {
      while (blocked(slot(free))) { free++; }
      points[op] = slot(free++);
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

  void resetMove() {
    moving = null;
    pending = null;
    start = null;
  }

  void dropOnCanvas(DragTargetDetails<String> d) {
    final origin = widget.dragStart?.call(d.data), last = locations[d.data];
    if (origin == null || last == null || moving != null) return;
    final point = last + (d.offset - origin) / view.value.entry(0, 0);
    pending = Offset(point.dx.clamp(0, 1200),
        point.dy.clamp(0, widget.extended ? 5000 : 800));
    commit(d.data);
  }

  void commit(String op) {
    guard.end();
    final here = pending;
    setState(resetMove);
    if (here == null || !widget.operations.contains(op)) return;
    final xy = [here.dx.round(), here.dy.round()];
    final next = Offset(xy[0].toDouble(), xy[1].toDouble());
    final all = locations;
    if (next == all[op]) return;
    if (all.entries.any((e) =>
        e.key != op &&
        (e.value & const Size(_width, _height))
            .overlaps(next & const Size(_width, _height)))) {
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text(widget.english?
            'That position overlaps another node. Drag to an empty area.':'节点位置重叠，已还原。请拖到空白位置。')));
      return;
    }
    widget.onMove(op, xy);
  }

  Widget _grip(String op, Color color) {
    final settings = MediaQuery.gestureSettingsOf(context);
    return Tooltip(
      message: widget.english?'Drag to move · ${widget.names[op]}':'拖动调整位置 · ${widget.names[op]}',
      child: MouseRegion(
        cursor: SystemMouseCursors.move,
        child: RawGestureDetector(
          key: ValueKey('workflow-move-$op'),
          behavior: HitTestBehavior.opaque,
          gestures: {
            _GripPan: GestureRecognizerFactoryWithHandlers<_GripPan>(
              _GripPan.new,
              (gesture) {
                gesture
                  ..gestureSettings = settings
                  ..dragStartBehavior = DragStartBehavior.down
                  ..onStart = (d) {
                    guard.begin(context, () => setState(resetMove));
                    setState(() {
                      moving = op;
                      start = d.globalPosition;
                      pending = locations[op];
                    });
                  }
                  ..onUpdate = (d) {
                    if (moving != op || !widget.operations.contains(op)) return;
                    final point = locations[op]! +
                        (d.globalPosition - start!) / view.value.entry(0, 0);
                    setState(() => pending = Offset(
                        point.dx.clamp(0, 1200), point.dy.clamp(0, widget.extended ? 5000 : 800)));
                  }
                  ..onEnd = (_) { if (moving == op) commit(op); }
                  ..onCancel = () {
                    if (moving == op) guard.cancel();
                  };
              },
            ),
          },
          child: SizedBox(width: _width, height: 28,
              child: Icon(Icons.drag_handle, size: 22, color: color)),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    final points = locations;
    if (pending != null) points[moving!] = pending!;
    final height = points.values.fold(950.0, (h,p) =>
        math.max(h,p.dy + _height + 16));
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
                            minScale: math.min(0.12, c.maxHeight / (height + 20)),
                            maxScale: 2.5,
                            boundaryMargin:
                                const EdgeInsets.all(double.infinity),
                            child: SizedBox.fromSize(
                                size: Size(1360, height),
                                child: CustomPaint(
                                    painter: _Connections(
                                        points,
                                        widget.parents,
                                        colors.primary,
                                        colors.outlineVariant,widget.stale,widget.failed,colors.error),
                                    child: Stack(children: [
                                      if (widget.dragStart != null)
                                        Positioned.fill(child: DragTarget<String>(
                                          onWillAcceptWithDetails: (d) =>
                                              widget.dragStart!(d.data) != null,
                                          onAcceptWithDetails: dropOnCanvas,
                                          builder: (_, candidates, rejected) =>
                                              const SizedBox.expand(),
                                        )),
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
                                                  _grip(op, colors.primary),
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
                                tooltip: widget.english?'Fit all nodes':'显示所有节点',
                                icon: const Icon(Icons.fit_screen_outlined),
                                onPressed: () => fit(c.biggest, points)))),
                  ])));
        }));
  }
}

class _Connections extends CustomPainter {
  _Connections(this.points, this.parents, this.color, this.grid,this.stale,this.failed,this.error);
  final Set<String> stale;
  final String? failed;
  final Color error;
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
      pen.color=entry.key==failed?error:stale.contains(entry.key)?error.withValues(alpha:.64):color;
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
          Paint()..color = pen.color);
    }
  }

  @override
  bool shouldRepaint(_Connections oldDelegate) => true;
}
