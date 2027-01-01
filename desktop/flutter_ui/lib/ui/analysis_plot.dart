import 'dart:math' as math;
import 'package:flutter/material.dart';
import '../theme.dart' show Dim;
import 'plot_band.dart';

/// Values shown in the inspector and on the axes. Missing measurements never
/// enter the numerical range or get rendered as zeros.
double? finiteReading(Object? value) =>
    value is num && value.isFinite ? value.toDouble() : null;

String reading(Object? value, {int digits = 5}) {
  final number = finiteReading(value);
  if (number == null) return '—';
  if (number == 0) return '0';
  final parts = number.toStringAsPrecision(digits).split('e');
  if (parts[0].contains('.'))
    parts[0] = parts[0].replaceFirst(RegExp(r'\.?0+$'), '');
  return parts.join('e');
}

/// Place grid lines at readable decimal intervals without changing the plot
/// limits or moving measurements. The bounded loop also handles offsets so
/// large that adding another step no longer changes a floating-point value.
List<double> reviewTicks(double low, double high, int intervals) {
  final span = high - low;
  if (!span.isFinite || span <= 0 || intervals < 1) return const [];
  final target = math.min(intervals, 24);
  final fallback = [low, high];
  if (target == 1) return fallback;
  final raw = span / target;
  if (raw == 0) return fallback;
  final unit = math.pow(10, (math.log(raw) / math.ln10).floor()).toDouble();
  if (unit == 0 || !unit.isFinite) return fallback;
  final fraction = raw / unit;
  final step = unit *
      const [1.0, 2.0, 2.5, 5.0, 10.0]
          .firstWhere((v) => v >= fraction * (1 - 1e-12), orElse: () => 10.0);
  if (!step.isFinite || !(low / step).isFinite) return fallback;
  // Beyond the exact-integer range, construct the few representable values
  // relative to the lower bound instead of rounding a huge grid index.
  if ((low / step).abs() > 4503599627370496) {
    return {
      low,
      for (int i = 1; i < target; i++) low + span * (i / target),
      high
    }.toList();
  }
  final start = (low / step - 1e-12).ceilToDouble();
  final marks = <double>[];
  for (var i = 0; i <= target + 1; i++) {
    final v = (start + i) * step;
    if (!v.isFinite || v > high + step * 1e-12) break;
    if (v < low - step * 1e-12) continue;
    final value = v.clamp(low, high).toDouble();
    if (marks.isEmpty || value > marks.last) marks.add(value);
  }
  return marks.length < 2 ? fallback : marks;
}

String reviewTick(double value, List<double> marks, int digits) {
  for (var n = digits; n <= 16; n++) {
    final text = reading(value, digits: n);
    if (!marks.any((v) => v != value && reading(v, digits: n) == text)) {
      return text;
    }
  }
  return value.toString();
}

Color reviewColor(ColorScheme colors, int i) {
  final dark = colors.brightness == Brightness.dark;
  return Color((dark
      ? const [
          0xff83b7ff,
          0xffffb470,
          0xff49d6bd,
          0xffc4a5ff,
          0xfffd91b0,
          0xffcede84
        ]
      : const [
          0xff1758c6,
          0xffb64e08,
          0xff007565,
          0xff7335b1,
          0xffb02260,
          0xff526810
        ])[i % 6]);
}

class ReviewLine {
  const ReviewLine(this.x, this.y, this.color);
  final List x, y;
  final Color color;

  int get length => math.min(x.length, y.length);
}

/// A point always refers to its originating table row. Predicted values for
/// samples without a known reference are shown only in the table.
class ReviewPoint {
  const ReviewPoint(this.x, this.y, this.index, this.symbol, this.color);
  final double x, y;
  final int index, symbol;
  final Color color;
}

class ReviewStick {
  const ReviewStick(this.x, this.strength, this.lane);
  final double x, strength;
  final int lane;
}

class ReviewLegend extends StatelessWidget {
  const ReviewLegend(this.label, this.color, {super.key, this.symbol});
  final String label;
  final Color color;
  final int? symbol;
  @override
  Widget build(BuildContext context) =>
      Row(mainAxisSize: MainAxisSize.min, children: [
        Icon(
            switch (symbol) {
              0 => Icons.circle,
              1 => Icons.square,
              2 => Icons.change_history,
              3 => Icons.diamond_outlined,
              _ => Icons.horizontal_rule,
            },
            size: symbol == null ? 18 : 12,
            color: color),
        const SizedBox(width: 4),
        Flexible(child: Text(label, style: const TextStyle(fontSize: 12.5))),
      ]);
}

/// A shared horizontal axis for calibration/residual pairs and XRD profiles.
/// XRD sticks use indexed, independent lanes rather than the signal scale.
class AnalysisPlot extends StatelessWidget {
  const AnalysisPlot(
      {super.key,
      required this.domain,
      required this.xTitle,
      required this.yTitle,
      required this.height,
      this.lines = const [],
      this.points = const [],
      this.sticks = const [],
      this.lanes = 0,
      this.difference,
      this.residuals = const [],
      this.residualTitle = '',
      this.at,
      this.selected,
      this.pickX,
      this.pickStick,
      this.activeLane,
      this.activeStickX,
      this.onRange,
      this.bandIdentity,
      this.excluded = const [],
      this.onReset,
      this.pickPoint});

  final (double, double) domain;
  final String xTitle, yTitle, residualTitle;
  final double height;
  final List<ReviewLine> lines;
  final ReviewLine? difference;
  final List<ReviewPoint> points, residuals;
  final List<ReviewStick> sticks;
  final int lanes;
  final double? at;
  final int? selected;
  final ValueChanged<double>? pickX;
  final ValueChanged<ReviewStick>? pickStick;
  final int? activeLane;
  final double? activeStickX;
  final ValueChanged<PlotInterval>? onRange;
  final List<PlotInterval> excluded;
  final Object? bandIdentity;
  final VoidCallback? onReset;
  final ValueChanged<int>? pickPoint;

  @override
  Widget build(BuildContext context) {
    final c = Theme.of(context).colorScheme;
    if (domain.$1 >= domain.$2 || !(domain.$2 - domain.$1).isFinite) {
      return Center(child: Text('— $xTitle'));
    }
    return LayoutBuilder(builder: (context, box) {
      final width = box.maxWidth;
      final residual = difference != null || residuals.isNotEmpty;
      final top = 26.0;
      final bottom = height - 46;
      final stickSpace = lanes == 0 ? 0.0 : lanes * 13.0 + 6;
      final extra =
          residual ? math.max(61.0, (height - stickSpace) * .21) : 0.0;
      final main = Rect.fromLTRB(math.min(width * .29, 71), top, width - 22,
          bottom - extra - (residual ? 26 : 0) - stickSpace);
      if (main.height < 20 || main.width < 36) return const SizedBox.shrink();
      final pane = Rect.fromLTRB(main.left, bottom - extra, main.right, bottom);
      final painter = _ReviewPainter(this, c, main, pane);
      final plot = Semantics(
          label: '$yTitle · $xTitle · $residualTitle',
          child: MouseRegion(
              cursor: SystemMouseCursors.precise,
              child: GestureDetector(
                  behavior: HitTestBehavior.opaque,
                  onTapUp: (event) {
                    final p = event.localPosition;
                    if (p.dx < main.left || p.dx > main.right) return;
                    final lane = ((p.dy - main.bottom - 5) / 13).floor();
                    if (pickStick != null && lane >= 0 && lane < lanes) {
                      double best = 11;
                      ReviewStick? hit;
                      for (final mark in sticks) {
                        if (mark.lane != lane || !painter.visible(mark.x)) continue;
                        final distance = (painter.mapX(mark.x) - p.dx).abs();
                        if (distance < best) {
                          hit = mark;
                          best = distance;
                        }
                      }
                      if (hit != null) pickStick!(hit);
                      return;
                    }
                    if (pickPoint != null) {
                      final index = painter.nearest(p);
                      if (index != null) pickPoint!(index);
                    } else if (pickX != null) {
                      pickX!(domain.$1 +
                          (domain.$2 - domain.$1) *
                              (p.dx - main.left) /
                              main.width);
                    }
                  },
                  child: RepaintBoundary(
                      child: CustomPaint(
                          size: Size(width, height), painter: painter)))));
      if (onRange == null) return plot;
      return PlotBand(bounds: Rect.fromLTRB(main.left,main.top,main.right,bottom),
          domain:domain, identity:bandIdentity, onCommit:onRange!, onReset:onReset,
          ranges:excluded, child:plot);
    });
  }
}

class _ReviewPainter extends CustomPainter {
  _ReviewPainter(this.data, this.colors, this.main, this.bottom);
  final AnalysisPlot data;
  final ColorScheme colors;
  final Rect main, bottom;
  final positions = <int, List<Offset>>{};

  int? nearest(Offset at) {
    double limit = 19;
    int? found;
    for (final e in positions.entries) {
      for (final p in e.value) {
        final distance = (p - at).distance;
        if (distance < limit) {
          limit = distance;
          found = e.key;
        }
      }
    }
    return found;
  }

  double mapX(double x) =>
      main.left +
      (x - data.domain.$1) / (data.domain.$2 - data.domain.$1) * main.width;
  bool visible(double x) => x >= data.domain.$1 && x <= data.domain.$2;

  void label(Canvas canvas, String text, Offset origin,
      {double anchor = 0, double max = 180, Color? color}) {
    if (max < 4) return;
    final painter = TextPainter(
        textDirection: TextDirection.ltr,
        maxLines: 1,
        ellipsis: '…',
        text: TextSpan(
            text: text,
            style: TextStyle(fontFamily: Dim.font, fontFamilyFallback: Dim.fallback,
                fontSize: 11.5,
                color: color ?? colors.onSurfaceVariant,
                fontFeatures: const [FontFeature.tabularFigures()])))
      ..layout(maxWidth: max);
    painter.paint(
        canvas,
        Offset(origin.dx - anchor * painter.width,
            origin.dy - painter.height / 2));
    painter.dispose();
  }

  void symbol(Canvas canvas, ReviewPoint dot, Offset p) {
    final fill = Paint()..color = dot.color;
    (positions[dot.index] ??= []).add(p);
    switch (dot.symbol) {
      case 0:
        canvas.drawCircle(p, 3.8, fill);
      case 1:
        canvas.drawRect(Rect.fromCenter(center: p, width: 7, height: 7), fill);
      case 2:
        canvas.drawPath(
            Path()
              ..moveTo(p.dx, p.dy - 5)
              ..lineTo(p.dx - 5, p.dy + 4)
              ..lineTo(p.dx + 5, p.dy + 4)
              ..close(),
            fill);
      default:
        canvas.drawPath(
            Path()
              ..moveTo(p.dx, p.dy - 5)
              ..lineTo(p.dx - 5, p.dy)
              ..lineTo(p.dx, p.dy + 5)
              ..lineTo(p.dx + 5, p.dy)
              ..close(),
            fill
              ..style = PaintingStyle.stroke
              ..strokeWidth = 1.6);
    }
    if (dot.index == data.selected) {
      canvas.drawCircle(
          p,
          7.5,
          Paint()
            ..color = colors.onSurface
            ..style = PaintingStyle.stroke
            ..strokeWidth = 1.7);
    }
  }

  void drawPanel(Canvas canvas, Rect rect, List<ReviewLine> lines,
      List<ReviewPoint> dots, String name, List<double> ticks,
      {bool residual = false}) {
    double lo = double.infinity, hi = double.negativeInfinity;
    void include(double y) {
      lo = math.min(lo, y);
      hi = math.max(hi, y);
    }

    for (final line in lines) {
      for (int i = 0; i < line.length; i++) {
        final x = finiteReading(line.x[i]), y = finiteReading(line.y[i]);
        if (x != null && y != null && visible(x)) include(y);
      }
    }
    for (final dot in dots) {
      if (visible(dot.x)) include(dot.y);
    }
    if (lo == double.infinity) return;
    if (residual) {
      hi = math.max(hi.abs(), lo.abs());
      lo = -hi;
    }
    final pad = hi == lo ? math.max(.001, hi.abs() * .1) : (hi - lo) * .085;
    lo -= pad;
    hi += pad;
    if (!(hi - lo).isFinite || hi <= lo) return;
    double mapY(double y) => rect.bottom - (y - lo) / (hi - lo) * rect.height;
    final grid = Paint()
      ..strokeWidth = .8
      ..color = colors.outlineVariant;
    label(canvas, name, Offset(rect.left, rect.top - 12), max: rect.width);
    canvas.drawRect(rect, grid..style = PaintingStyle.stroke);
    for (final tick in ticks) {
      final x = mapX(tick);
      canvas.drawLine(Offset(x, rect.top), Offset(x, rect.bottom), grid);
    }
    final n = residual ? 3 : math.max(2, math.min(5, rect.height ~/ 38));
    final levels = reviewTicks(lo, hi, n);
    final labels = residual ? [levels.first, 0.0, levels.last] : levels;
    for (final value in labels) {
      final y = mapY(value);
      canvas.drawLine(Offset(rect.left, y), Offset(rect.right, y),
          residual && value == 0 ? (Paint()..color = colors.outline) : grid);
      label(canvas, reviewTick(value, labels, 4), Offset(rect.left - 5, y),
          anchor: 1, max: rect.left - 6);
    }
    canvas.save();
    canvas.clipRect(rect.inflate(1));
    // Keep native sample coordinates. Gaps in historical curves break the path.
    for (final line in lines) {
      final path = Path();
      bool move = true;
      for (int i = 0; i < line.length; i++) {
        final x = finiteReading(line.x[i]), y = finiteReading(line.y[i]);
        if (x == null || y == null || !visible(x)) {
          move = true;
          continue;
        }
        if (move) {
          path.moveTo(mapX(x), mapY(y));
          move = false;
        } else {
          path.lineTo(mapX(x), mapY(y));
        }
      }
      canvas.drawPath(
          path,
          Paint()
            ..color = line.color
            ..style = PaintingStyle.stroke
            ..strokeWidth = 1.5);
    }
    canvas.restore();
    for (final dot in dots) {
      if (visible(dot.x)) symbol(canvas, dot, Offset(mapX(dot.x), mapY(dot.y)));
    }
  }

  @override
  void paint(Canvas canvas, Size size) {
    positions.clear();
    final n = math.max(1, math.min(8, main.width ~/ 88));
    final ticks = reviewTicks(data.domain.$1, data.domain.$2, n);
    drawPanel(canvas, main, data.lines, data.points, data.yTitle, ticks);
    for (int lane = 0; lane < data.lanes; lane++) {
      final y = main.bottom + 6 + 13.0 * lane;
      label(canvas, '#${lane + 1}', Offset(main.left - 6, y + 5),
          anchor: 1, color: reviewColor(colors, lane + 2));
      canvas.drawLine(Offset(main.left, y + 11), Offset(main.right, y + 11),
          Paint()..color = colors.outlineVariant);
    }
    final pens = [
      for (int i = 0; i < data.lanes; i++)
        Paint()
          ..color = reviewColor(colors, i + 2)
          ..strokeWidth = 1.6
    ];
    for (final tick in data.sticks) {
      if (!visible(tick.x) || tick.lane >= data.lanes) continue;
      final x = mapX(tick.x), y = main.bottom + 17 + 13.0 * tick.lane;
      final length = math.max(2.0, 11.0 * tick.strength.clamp(0, 100) / 100);
      final selected = tick.lane == data.activeLane && data.activeStickX != null &&
          (tick.x - data.activeStickX!).abs() < 0.00001;
      canvas.drawLine(Offset(x, y), Offset(x, y - length),
          selected ? (Paint()..color = colors.onSurface..strokeWidth = 3.2) : pens[tick.lane]);
    }
    if (data.difference != null || data.residuals.isNotEmpty) {
      drawPanel(canvas, bottom, [if (data.difference != null) data.difference!],
          data.residuals, data.residualTitle, ticks,
          residual: true);
    }
    final cursor = data.at;
    if (cursor != null && visible(cursor)) {
      final x = mapX(cursor);
      canvas.drawLine(
          Offset(x, main.top),
          Offset(x, bottom.bottom),
          Paint()
            ..color = colors.onSurface
            ..strokeWidth = 1.1);
    }
    for (final value in ticks) {
      final x = mapX(value);
      final text = reviewTick(value, ticks, 6);
      label(canvas, text, Offset(x, bottom.bottom + 13),
          anchor: x > main.right - 18 ? .76 : .5, max: main.width / n - 5);
    }
    label(canvas, data.xTitle, Offset(main.center.dx, size.height - 10),
        anchor: .5, max: main.width);
  }

  @override
  bool shouldRepaint(_ReviewPainter old) =>
      data != old.data ||
      colors != old.colors ||
      main != old.main ||
      bottom != old.bottom;
}
