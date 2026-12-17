part of 'large_spectrum.dart';

// All panels share an X range. Y coordinates and downsampled extrema belong
// to their individual channels. Only a probe response can supply a pinned Y.
class _LinkedPlots extends StatefulWidget {
  const _LinkedPlots(
      {required this.view,
      required this.point,
      required this.busy,
      required this.reset,
      required this.inspect,
      required this.range});
  final Map view;
  final Map? point;
  final bool busy;
  final VoidCallback reset;
  final void Function(double, int) inspect;
  final void Function(double, double) range;

  @override
  State<_LinkedPlots> createState() => _LinkedPlotsState();
}

class _LinkedPlotsState extends State<_LinkedPlots> {
  double? anchor, tip, cursor;
  bool panning = false;
  final focus = FocusNode();

  @override
  void dispose() {
    focus.dispose();
    super.dispose();
  }

  @override
  void didUpdateWidget(_LinkedPlots oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.busy || widget.view != oldWidget.view)
      anchor = tip = cursor = null;
  }

  double get lo => widget.view['lo'];
  double get hi => widget.view['hi'];

  // Preserve the requested span while panning up against an endpoint.
  void change(double start, double span) {
    final double low = widget.view['low'], high = widget.view['high'];
    if (!span.isFinite || span <= 0) return;
    final width = math.min(span, high - low);
    final a = start.clamp(low, math.max(low, high - width)).toDouble();
    final b = math.min(a + width, high);
    if (b > a && (a != lo || b != hi)) widget.range(a, b);
  }

  @override
  Widget build(BuildContext context) {
    final v = widget.view, point = widget.point;
    final traces = <Map>[v, ...?v['comparisons']];
    final colors = Theme.of(context).colorScheme;
    return Focus(
        focusNode: focus,
        onKeyEvent: (_, e) {
          if (widget.busy || e is KeyUpEvent || point == null)
            return KeyEventResult.ignored;
          final step = e.logicalKey == LogicalKeyboardKey.arrowLeft
              ? -1
              : e.logicalKey == LogicalKeyboardKey.arrowRight
                  ? 1
                  : 0;
          if (step == 0) return KeyEventResult.ignored;
          if (point[step < 0 ? 'hasLower' : 'hasHigher'] == true)
            widget.inspect(point['x'], step);
          return KeyEventResult.handled;
        },
        child: LayoutBuilder(builder: (context, box) {
          final width = box.maxWidth;
          if (width <= 0) return const SizedBox.shrink();
          double bounded(double px) => px.clamp(0.0, width).toDouble();
          double value(double x) =>
              (lo + (hi - lo) * (bounded(x) / width)).clamp(lo, hi).toDouble();
          Widget graph(int index, Map trace) {
            final marker = point == null
                ? null
                : Offset(point['x'], point['values'][index]['y']);
            return MouseRegion(
                cursor: SystemMouseCursors.precise,
                onExit: (_) => setState(() => cursor = null),
                onHover: widget.busy
                    ? null
                    : (e) =>
                        setState(() => cursor = bounded(e.localPosition.dx)),
                child: Listener(
                    onPointerSignal: (event) {
                      if (widget.busy ||
                          event is! PointerScrollEvent ||
                          event.scrollDelta.dy == 0 ||
                          !HardwareKeyboard.instance.isControlPressed) return;
                      GestureBinding.instance.pointerSignalResolver
                          .register(event, (_) {
                        final pivot = value(event.localPosition.dx);
                        final ratio = event.scrollDelta.dy > 0 ? 1.25 : .8;
                        change(pivot - (pivot - lo) * ratio, (hi - lo) * ratio);
                      });
                    },
                    child: GestureDetector(
                        key: index == 0
                            ? const Key('large-plot')
                            : ValueKey('large-plot-${trace["channel"]}'),
                        onDoubleTap: widget.busy ? null : widget.reset,
                        onTapUp: widget.busy
                            ? null
                            : (details) {
                                focus.requestFocus();
                                widget.inspect(
                                    value(details.localPosition.dx), 0);
                              },
                        onHorizontalDragDown: widget.busy
                            ? null
                            : (e) => setState(() {
                                  anchor = tip = bounded(e.localPosition.dx);
                                  panning =
                                      HardwareKeyboard.instance.isShiftPressed;
                                }),
                        onHorizontalDragCancel: () =>
                            setState(() => anchor = tip = null),
                        onHorizontalDragUpdate: widget.busy
                            ? null
                            : (e) => setState(
                                () => tip = bounded(e.localPosition.dx)),
                        onHorizontalDragEnd: widget.busy
                            ? null
                            : (_) {
                                final a = anchor, b = tip;
                                setState(() => anchor = tip = null);
                                if (a == null || b == null || (a - b).abs() < 5)
                                  return;
                                if (panning) {
                                  change(lo + (a - b) / width * (hi - lo),
                                      hi - lo);
                                } else {
                                  final start = value(math.min(a, b)),
                                      end = value(math.max(a, b));
                                  if (start < end) widget.range(start, end);
                                }
                              },
                        child: CustomPaint(
                            size: Size(width, traces.length == 1 ? 182 : 138),
                            painter: _Envelope(
                                v,
                                trace,
                                colors,
                                panning ? null : anchor,
                                panning ? null : tip,
                                cursor,
                                marker)))));
          }

          String fmt(num value) => value.toStringAsPrecision(7);
          return Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                for (final (index, trace) in traces.indexed) ...[
                  if (traces.length > 1)
                    Padding(
                        padding: const EdgeInsets.only(top: 8, bottom: 4),
                        child: Text(
                            '${trace["channel"] + 1} · ${v["channels"][trace["channel"]]}'
                            '   Y ${fmt(trace["stats"]["minimum"])} ～ ${fmt(trace["stats"]["maximum"])}'
                            '   显示 ${trace["x"].length} 点',
                            style: Theme.of(context)
                                .textTheme
                                .labelLarge
                                ?.copyWith(color: colors.primary))),
                  graph(index, trace)
                ],
                Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Flexible(child: Text(fmt(lo))),
                      if (cursor != null)
                        Flexible(child: Text('X ≈ ${fmt(value(cursor!))}')),
                      Flexible(child: Text(fmt(hi)))
                    ]),
              ]);
        }));
  }
}
