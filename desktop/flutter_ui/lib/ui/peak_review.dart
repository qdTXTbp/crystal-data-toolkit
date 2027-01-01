import 'dart:math' as math;
import 'package:flutter/material.dart';
import '../theme.dart' show Dim;
import 'package:flutter/services.dart';
import 'package:flutter/gestures.dart' show DragStartBehavior;
import 'drag_guard.dart';

const _colors = [
  Color(0xff2676c9),
  Color(0xffdb682c),
  Color(0xff118579),
  Color(0xff8b61b3),
  Color(0xffae4871),
  Color(0xff807329)
];
const _names = {
  'two_theta': '2θ (°)',
  'd': 'd (Å)',
  'rel': '相对强度',
  'sim': '模拟 2θ (°)',
  'pred': '校正 2θ (°)',
  'obs': '观测 2θ (°)',
  'delta': 'Δ2θ (°)',
  'status': '匹配',
  'peak_id': '峰号',
  'seed_id': '初始峰序号',
  'shape':'峰型',
  'left_hwhm':'左侧半高半宽',
  'right_hwhm':'右侧半高半宽',
  'asymmetry':'不对称系数',
  'lorentz_fraction':'洛伦兹宽度占比',
  'sigma':'高斯 σ',
  'gamma':'洛伦兹半高半宽',
  'x': '峰位',
  'center': '峰位',
  'raw_y': '原始强度',
  'raw_y_error': '原始强度误差',
  'normalized_y': '归一化强度',
  'y': '处理强度',
  'height': '峰高',
  'fwhm': '半高全宽',
  'area': '积分面积',
  'eta': 'η',
  'prominence': '突出度',
  'center_err': '峰位 σ',
  'height_err': '峰高 σ',
  'fwhm_err': '半高全宽 σ',
  'area_err': '面积 σ'
};

double _position(Map row) =>
    ((row['center'] ?? row['x'] ?? row['pred'] ?? row['two_theta']) as num)
        .toDouble();
String _fmt(dynamic v) => v == null
    ? '—'
    : v is double
        ? v.toStringAsPrecision(6)
        : v.toString();

class PeakReview extends StatefulWidget {
  const PeakReview({super.key, required this.data});
  final Map<String, dynamic> data;
  @override
  State<PeakReview> createState() => _PeakReviewState();
}

class _PeakReviewState extends State<PeakReview> {
  final _focus = FocusNode();
  final _scroll = ScrollController();
  int selected = 0;
  static const rowHeight = 36.0;
  List get rows => widget.data['rows'] as List;
  @override
  void dispose() {
    _focus.dispose();
    _scroll.dispose();
    super.dispose();
  }

  void select(int index) {
    if (rows.isEmpty) return;
    _focus.requestFocus();
    setState(() => selected = index.clamp(0, rows.length - 1));
    if (_scroll.hasClients) {
      final offset = (selected - 1) * rowHeight;
      _scroll.jumpTo(offset.clamp(0.0, _scroll.position.maxScrollExtent));
    }
  }

  @override
  Widget build(BuildContext context) {
    final curves = widget.data['series'] as List;
    final residual = widget.data['residual'] as Map?;
    final palette = Theme.of(context).colorScheme;
    final columns = <String>{
      for (final row in rows) ...(row as Map).keys.cast<String>()
    }.toList();
    final axis = widget.data['axis'] as String;
    final warnings = widget.data['warnings'] as List? ?? [];
    final diffraction = rows.isNotEmpty && rows.first['h'] != null;
    final plot = _SpectrumPainter(
        curves,
        residual,
        rows.isEmpty ? null : _position(rows[selected]),
        palette.onSurface,
        palette.outlineVariant,
        axis,
        diffraction ? rows : const []);
    return Focus(
        focusNode: _focus,
        onKeyEvent: (node, event) {
          if (event is KeyUpEvent || rows.isEmpty)
            return KeyEventResult.ignored;
          final k = event.logicalKey;
          if ([LogicalKeyboardKey.arrowLeft, LogicalKeyboardKey.arrowRight]
              .contains(k)) {
            select(selected + (k == LogicalKeyboardKey.arrowLeft ? -1 : 1));
            return KeyEventResult.handled;
          }
          return KeyEventResult.ignored;
        },
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          for (final message in warnings)
            Text('需复核 · $message', style: TextStyle(color: palette.error)),
          Wrap(spacing: 12, runSpacing: 4, children: [
            for (var i = 0; i < curves.length; i++)
              Text('━ ${curves[i]['label']}',
                  style: TextStyle(
                      color: _colors[i % _colors.length],
                      fontSize: 12,
                      fontWeight: FontWeight.w600)),
          ]),
          LayoutBuilder(
              builder: (context, box) => GestureDetector(
                    key: const Key('spectrum-plot'),
                    behavior: HitTestBehavior.opaque,
                    onTapDown: (details) {
                      if (rows.isEmpty) return;
                      final x =
                          plot.toValue(details.localPosition.dx, box.maxWidth);
                      var nearest = 0;
                      for (var i = 1; i < rows.length; i++) {
                        if ((_position(rows[i]) - x).abs() <
                            (_position(rows[nearest]) - x).abs()) nearest = i;
                      }
                      select(nearest);
                    },
                    child: CustomPaint(
                        painter: plot,
                        size: Size(
                            box.maxWidth,
                            residual == null
                                ? (diffraction ? 230 : 205)
                                : 284)),
                  )),
          if (rows.isNotEmpty) ...[
            Wrap(crossAxisAlignment: WrapCrossAlignment.center, children: [
              IconButton(
                  tooltip: '上一峰（←）',
                  onPressed: selected > 0 ? () => select(selected - 1) : null,
                  icon: const Icon(Icons.chevron_left)),
              Text(
                  diffraction
                      ? '(${rows[selected]['h']} ${rows[selected]['k']} ${rows[selected]['l']}) · ${_fmt(_position(rows[selected]))}°'
                      : '峰 ${selected + 1} / ${rows.length}  ·  ${_fmt(_position(rows[selected]))}',
                  key: const Key('peak-position'),
                  style: Theme.of(context).textTheme.titleSmall),
              IconButton(
                  tooltip: '下一峰（→）',
                  onPressed: selected < rows.length - 1
                      ? () => select(selected + 1)
                      : null,
                  icon: const Icon(Icons.chevron_right)),
              const Text('点击谱图或表行定位', style: TextStyle(fontSize: 12)),
            ]),
            SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: SizedBox(
                  width: columns.length * 110.0,
                  child: Column(children: [
                    Row(children: [
                      for (final key in columns)
                        SizedBox(
                            width: 110,
                            child: Text(_names[key] ?? key,
                                style: Theme.of(context).textTheme.labelMedium))
                    ]),
                    SizedBox(
                        height: math.min(5, rows.length) * rowHeight,
                        child: ListView.builder(
                          key: const Key('peak-list'),
                          controller: _scroll,
                          itemExtent: rowHeight,
                          itemCount: rows.length,
                          itemBuilder: (context, i) => Material(
                              color: i == selected
                                  ? palette.secondaryContainer
                                  : Colors.transparent,
                              child: InkWell(
                                  key: ValueKey('peak-row-$i'),
                                  onTap: () => select(i),
                                  child: Row(children: [
                                    for (final key in columns)
                                      SizedBox(
                                          width: 110,
                                          child: Text(_fmt(rows[i][key]),
                                              overflow: TextOverflow.ellipsis,
                                              style: const TextStyle(
                                                  fontSize: 12))),
                                  ]))),
                        )),
                  ]),
                )),
            if (residual != null)
              const Text('峰位、峰高、半高全宽和面积后的 σ 表示线性化标准误，高斯 σ 表示高斯分量的标准差。需复核时不报告标准误，— 表示不可用。',
                  style: TextStyle(fontSize: 12)),
          ],
        ]));
  }
}

class FitSourcePlot extends StatefulWidget {
  static const left = 65.0, right = 24.0;
  static const top = 12.0, bottom = 156.0;
  const FitSourcePlot(
      {super.key,
      required this.source,
      required this.window,
      required this.select});
  final Map source;
  final (double, double)? window;
  final void Function(double, double) select;
  @override
  State<FitSourcePlot> createState() => _FitSourcePlotState();
}

class _FitSourcePlotState extends State<FitSourcePlot> {
  double anchor = 0;
  final guard = DragGuard();
  (double, double)? pending;
  @override
  void didUpdateWidget(FitSourcePlot oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.source != oldWidget.source || widget.window != oldWidget.window) {
      guard.end();
      pending = null;
    }
  }

  @override
  void dispose() {
    guard.end();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    final plot = _SpectrumPainter(
        widget.source['series'],
        null,
        null,
        colors.onSurface,
        colors.outlineVariant,
        widget.source['axis'],
        const [],
        pending ?? widget.window);
    return LayoutBuilder(builder: (ctx, box) {
      double x(double dx) =>
          plot.toValue(dx, box.maxWidth).clamp(plot.lo, plot.hi).toDouble();
      return GestureDetector(
          key: const Key('fit-range-plot'),
          behavior: HitTestBehavior.opaque,
          dragStartBehavior: DragStartBehavior.down,
          onDoubleTap: () {
            if (!guard.active && plot.lo < plot.hi) widget.select(plot.lo, plot.hi);
          },
          onHorizontalDragStart: (d) {
            if (box.maxWidth < 130 || plot.lo >= plot.hi) return;
            anchor = x(d.localPosition.dx);
            guard.begin(context, () => setState(() => pending = null));
          },
          onHorizontalDragUpdate: (d) {
            if (!guard.active) return;
            final end = x(d.localPosition.dx);
            setState(() => pending = (math.min(anchor, end), math.max(anchor, end)));
          },
          onHorizontalDragCancel: guard.cancel,
          onHorizontalDragEnd: (_) {
            if (!guard.active) return;
            guard.end();
            final window = pending;
            setState(() => pending = null);
            if (window != null && window.$1 < window.$2 && window != widget.window) {
              widget.select(window.$1, window.$2);
            }
          },
          child: CustomPaint(painter: plot, size: Size(box.maxWidth, 204)));
    });
  }
}

class _SpectrumPainter extends CustomPainter {
  _SpectrumPainter(this.curves, this.residual, this.selected, this.ink,
      this.grid, this.axis, this.reflections,
      [this.window]);
  final (double, double)? window;
  final List reflections;
  final List curves;
  final Map? residual;
  final double? selected;
  final Color ink, grid;
  final String axis;
  static const left = FitSourcePlot.left, right = FitSourcePlot.right;
  double get lo => curves
      .map<double>((v) => (v['x'].first as num).toDouble())
      .reduce(math.min);
  double get hi => curves
      .map<double>((v) => (v['x'].last as num).toDouble())
      .reduce(math.max);
  double toValue(double pixel, double width) =>
      lo + (pixel - left) / (width - left - right) * (hi - lo);
  @override
  void paint(Canvas canvas, Size size) {
    if (size.width < 130 || hi <= lo) return;
    final width = size.width - left - right;
    double px(num x) => left + (x - lo) / (hi - lo) * width;
    void label(String text, double x, double y, {double anchor = 0}) {
      final tp = TextPainter(
          text:
              TextSpan(text: text, style: TextStyle(fontFamily: Dim.font, fontFamilyFallback: Dim.fallback, color: ink, fontSize: 10)),
          textDirection: TextDirection.ltr)
        ..layout();
      tp.paint(
          canvas,
          Offset(
              (x - anchor * tp.width)
                  .clamp(0, math.max(0.0, size.width - tp.width)),
              y));
    }

    void panel(List lines, double top, double bottom, bool diff) {
      var min = double.infinity, max = double.negativeInfinity;
      for (final curve in lines) {
        for (final num y in curve['y']) {
          min = math.min(min, y.toDouble());
          max = math.max(max, y.toDouble());
        }
      }
      if (diff) {
        max = math.max(max.abs(), min.abs());
        min = -max;
      }
      if (max == min) {
        max += 1;
        min -= 1;
      }
      double py(num y) => bottom - (y - min) / (max - min) * (bottom - top);
      final pen = Paint()
        ..color = grid
        ..strokeWidth = 1;
      for (final y in [min, (min + max) / 2, max]) {
        canvas.drawLine(Offset(left, py(y)), Offset(left + width, py(y)), pen);
        label(y.toStringAsPrecision(3), left - 6, py(y) - 6, anchor: 1);
      }
      canvas.save();
      canvas.clipRect(Rect.fromLTRB(left, top - 1, left + width, bottom + 1));
      if (window != null) {
        final (start, end) = window!;
        canvas.drawRect(Rect.fromLTRB(px(start), top, px(end), bottom),
            Paint()..color = const Color(0x332676c9));
        for (final x in [start, end]) {
          canvas.drawLine(
              Offset(px(x), top),
              Offset(px(x), bottom),
              Paint()
                ..color = _colors[0]
                ..strokeWidth = 1.5);
        }
      }
      for (var i = lines.length - 1; i >= 0; i--) {
        final xs = lines[i]['x'] as List, ys = lines[i]['y'] as List;
        final path = Path()..moveTo(px(xs.first), py(ys.first));
        for (var j = 1; j < xs.length; j++) {
          path.lineTo(px(xs[j]), py(ys[j]));
        }
        canvas.drawPath(
            path,
            Paint()
              ..style = PaintingStyle.stroke
              ..strokeWidth = (i < 2 ? 1.5 : 1)
              ..color = _colors[diff ? 2 : i % _colors.length]);
      }
      if (selected != null) {
        canvas.drawLine(
            Offset(px(selected!), top),
            Offset(px(selected!), bottom),
            pen
              ..color = ink
              ..strokeWidth = 1.25);
      }
      canvas.restore();
    }

    panel(curves, FitSourcePlot.top, FitSourcePlot.bottom, false);
    final both = reflections.isNotEmpty && residual != null;
    if (reflections.isNotEmpty) {
      label('hkl', left - 6, both ? 163 : 166, anchor: 1);
      for (final row in reflections) {
        final pos = _position(row);
        if (pos < lo || pos > hi) continue;
        final x = px(pos);
        canvas.drawLine(
            Offset(x, both ? 160 : 163),
            Offset(x, both ? 176 : 180),
            Paint()
              ..color = pos == selected ? ink : _colors[2]
              ..strokeWidth = pos == selected ? 2.5 : 1.0);
      }
    }
    if (residual != null) {
      label((residual!['label'] ?? '残差 · 实测 − 拟合').toString(), left,
          both ? 180 : 162);
      panel([residual], both ? 196 : 184, 235, true);
    }
    final ticks = math.max(1, (width / 90).floor());
    for (var i = 0; i <= ticks; i++) {
      final x = lo + i * (hi - lo) / ticks;
      label(x.toStringAsPrecision(5), px(x), size.height - 40, anchor: .5);
    }
    label(axis, left + width / 2, size.height - 20, anchor: .5);
  }

  @override
  bool shouldRepaint(_SpectrumPainter old) =>
      window != old.window ||
      residual != old.residual ||
      selected != old.selected ||
      curves != old.curves ||
      ink != old.ink ||
      grid != old.grid;
}
