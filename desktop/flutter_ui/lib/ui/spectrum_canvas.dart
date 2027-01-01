import 'dart:math' as math;
import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import '../theme.dart' show Dim;
import 'spectrum_document.dart';
import 'scientific_labels.dart';
import 'drag_guard.dart';

/// Lines are grouped by physical unit. Differences, residuals and transformed
/// ordinates get separate panels, always sharing the measured abscissa.
class PlotLine {
  const PlotLine(this.data, this.id, this.label, this.color, this.lane);
  final SpectrumTrace data;
  final String id, label;
  final Color color;
  final int lane;
}

List<PlotLine> plotLines(SpectrumDocument doc, bool english, ColorScheme c) {
  final previous = doc.lastPlot;
  final main = previous ?? doc.displayed!;
  String t(String zh, String en) => english ? en : zh;
  final original = doc.input;
  final colors = c.brightness == Brightness.dark
      ? [
          c.primary,
          const Color(0xff52d2ac),
          const Color(0xffffb565),
          const Color(0xffc4a6fd),
          const Color(0xffff92a2)
        ]
      : [
          c.primary,
          const Color(0xff00836c),
          const Color(0xffb95506),
          const Color(0xff724abb),
          const Color(0xffbd3651)
        ];
  final result = <PlotLine>[
    PlotLine(
        original,
        'input',
        doc.preparation == null && doc.original!.source['parent'] == null
            ? t('输入谱', 'Input')
            : t('处理谱', 'Prepared'),
        colors.first,
        0),
    if (doc.reference != null)
      PlotLine(doc.reference!, 'reference', doc.referenceName!, colors[3], 0)
  ];
  if (doc.preparation != null && doc.original!.input != original) {
    final raw = doc.original!.input;
    result.add(PlotLine(raw, 'raw', t('原谱', 'Raw'), c.onSurfaceVariant,
        raw.unit == original.unit ? 0 : 1));
  }
  int count = 0;
  for (final trace in main.traces) {
    if (trace.role == 'input') continue;
    if (trace.role == 'component') count++;
    final (label, color) = switch (trace.role) {
      'baseline' => (t('基线', 'Baseline'), colors[2]),
      'difference' => (t('差值', 'Difference'), colors[3]),
      'residual' => (t('残差', 'Residual'), colors[4]),
      'component' => (
          '${t('分量', 'Peak')} $count',
          Color.lerp(colors[2], colors[3], (count % 7) / 7)!
        ),
      'fit' => (t('总拟合', 'Total fit'), colors[1]),
      'processed' => (t('处理后', 'Processed'), colors[1]),
      _ => (trace.name, colors[1])
    };
    final lane = const {'difference', 'residual'}.contains(trace.role)
        ? 2
        : trace.unit == original.unit
            ? 0
            : 1;
    result.add(PlotLine(
        trace,
        trace.role == 'component' ? 'component$count' : trace.role,
        previous == null ? label : t('上次预览 · $label','Previous · $label'),
        previous == null ? color : color.withValues(alpha: .58),
        lane));
  }
  return result;
}

class _Scale {
  _Scale(this.viewport, this.lo, this.hi, this.reverse);
  final Rect viewport;
  final double lo, hi;
  final bool reverse;
  double map(num x) =>
      viewport.left +
      (reverse ? (hi - x) : (x - lo)) / (hi - lo) * viewport.width;
  double value(double px) {
    final f = ((px - viewport.left) / viewport.width).clamp(0.0, 1.0);
    return reverse ? hi - f * (hi - lo) : lo + f * (hi - lo);
  }
}

class _Lane {
  _Lane(this.box, this.lines, this.axis, {int peaks = 0}) {
    double? a, b;
    for (final line in lines) {
      final trace = line.data;
      final (start, end) = spectrumRows(trace.x, axis.lo, axis.hi);
      if (start < end) {
        final (low, high) = trace.extrema(start, end);
        final minY = trace.y[low].toDouble(), maxY = trace.y[high].toDouble();
        a = a == null ? minY : math.min(a, minY);
        b = b == null ? maxY : math.max(b, maxY);
      }
    }
    lo = a ?? 0.0;
    hi = b ?? 1.0;
    if (hi <= lo) {
      final pad = math.max(lo.abs() * .05, 1e-6);
      lo -= pad;
      hi += pad;
    }
    final extra = (hi - lo) * .09;
    lo -= extra;
    // A percentage alone left only 7 px above the tallest peak when the
    // residual lane and data grid were open. Reserve screen space for text.
    final room = math.min(peaks > 2 ? 39.0 : 24.0, box.height * .36);
    hi += peaks == 0 || box.height <= room
        ? extra
        : math.max(extra, (hi - lo) * room / (box.height - room));
  }
  final paths = <String, Path>{};
  final Rect box;
  final _Scale axis;
  final List<PlotLine> lines;
  late double lo, hi;
  double map(num y) => box.bottom - (y - lo) / (hi - lo) * box.height;
  double value(double py) =>
      lo + ((box.bottom - py) / box.height).clamp(0.0, 1.0) * (hi - lo);
}

class _Grid {
  _Grid(Size size, AxisRange span, List<PlotLine> lines, bool reverse, int peaks) {
    final groups = <int, List<PlotLine>>{};
    for (final line in lines) {
      (groups[line.lane] ??= []).add(line);
    }
    final order = groups.keys.toList()..sort();
    final available =
        math.max(36.0, size.height - 54 - (order.length - 1) * 22);
    final major = order.length == 1
        ? available
        : order.length == 2
            ? available * .71
            : available * .51;
    final left = size.width < 440 ? 59.0 : 78.0;
    axis = _Scale(
        Rect.fromLTWH(left, 18, math.max(32.0, size.width - left - 22),
            math.max(40.0, size.height - 54)),
        span.$1,
        span.$2,
        reverse);
    var y = axis.viewport.top;
    for (final group in order) {
      final height = group == order.first
          ? major
          : (available - major) / (order.length - 1);
      lanes.add(_Lane(Rect.fromLTWH(left, y, axis.viewport.width, height),
          groups[group]!, axis, peaks: group == order.first ? peaks : 0));
      y += height + 22;
    }
  }
  late final _Scale axis;
  final lanes = <_Lane>[];
}

class SpectrumCanvas extends StatefulWidget {
  const SpectrumCanvas(
      {super.key,
      required this.doc,
      required this.english,
      required this.lines,
      required this.axisTitle,
      required this.onContextMenu});
  final SpectrumDocument doc;
  final bool english;
  final List<PlotLine> lines;
  final String axisTitle;
  final ValueChanged<Offset> onContextMenu;
  @override
  State<SpectrumCanvas> createState() => _SpectrumCanvasState();
}

class _SpectrumCanvasState extends State<SpectrumCanvas> {
  SpectrumDocument get doc => widget.doc;
  Offset? start, drag, hover;
  final guard = DragGuard();
  Offset? _tapped;
  Duration? _tapTime;
  Duration _downTime = Duration.zero;
  Object? _owner;
  Object get _target => (doc, doc.mode, doc.editVersion, doc.input, doc.operation,
      doc.options, doc.range, doc.frozen, doc.controlsLocked);
  void _clearGesture() {
    guard.end();
    start = drag = null;
    handle = null;
    _owner = null;
  }

  void _abort() {
    if (!mounted || start == null) return;
    final pan = _owner == _target && doc.mode == 'pan';
    setState(_clearGesture);
    if (pan) {
      doc.zoom = before == doc.full ? null : before;
      doc.update();
    }
  }

  @override
  void didUpdateWidget(SpectrumCanvas oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.doc != doc) {
      _tapped = hover = null;
      _clearGesture();
    } else if (start != null && _owner != _target) {
      _clearGesture();
    }
  }

  @override
  void dispose() {
    guard.end();
    super.dispose();
  }
  int? handle;
  AxisRange? before;
  bool get editing =>
      !doc.frozen &&
      !doc.controlsLocked &&
      doc.recovery == null &&
      (doc.mode == 'anchors' || doc.mode == 'initial');
  String get option => doc.mode == 'anchors' ? 'anchors' : 'initial_peaks';
  List get points => doc.options[option] ?? [];
  List<Offset> handles(_Grid grid) => !editing
      ? []
      : [
          for (final p in points)
            Offset(
                grid.axis.map(p is List ? p[0] : p['center']),
                grid.lanes.first.map(p is List
                    ? p[1]
                    : doc.input
                        .y[doc.input.nearest((p['center'] as num).toDouble())]))
        ];
  void _addOrMove(Offset p, _Grid grid, {bool remove = false}) {
    if (!editing) return;
    final x = grid.axis.value(p.dx);
    final index = doc.input.nearest(x);
    final exact = doc.input.x[index].toDouble();
    if (exact < doc.range.$1 || exact > doc.range.$2) {
      doc.error = widget.english
          ? 'Choose a point inside the active range.'
          : '请在当前选区内标记。';
      doc.update();
      return;
    }
    final changed = [...points];
    if (handle != null && handle! >= changed.length) return;
    if (doc.mode == 'initial') {
      if (handle != null && changed[handle!]['fixed'] == true) {
        doc.notice = widget.english
            ? 'Uncheck Fix center before moving or removing this peak.'
            : '该峰的峰位已固定。如需移动或删除，请先取消「固定峰位」。';
        doc.update();
        return;
      }
      final limit = ((doc.options['max_peaks'] as num?)?.toInt() ?? 4).clamp(1, 8);
      if (!remove && handle == null && changed.length >= limit) {
        doc.notice = widget.english
            ? 'Peak limit reached ($limit). Remove a seed or change the limit.'
            : '已达到峰数上限（$limit）。请先删除初始峰或调整峰数上限。';
        doc.update();
        return;
      }
    }
    if (remove) {
      if (handle == null ||
          doc.mode == 'anchors' &&
              (handle == 0 || handle == changed.length - 1)) return;
      changed.removeAt(handle!);
    } else if (doc.mode == 'anchors') {
      if (changed.length < 2 || handle == null && changed.length >= 128) return;
      final fixed = handle == 0 || handle == changed.length - 1;
      final x0 = fixed ? changed[handle!][0] : exact;
      if (changed
          .asMap()
          .entries
          .any((e) => e.key != handle && e.value[0] == x0)) return;
      final pair = [x0, grid.lanes.first.value(p.dy)];
      if (handle == null) {
        changed.add(pair);
      } else {
        changed[handle!] = pair;
      }
      changed.sort((a, b) => (a[0] as num).compareTo(b[0]));
    } else {
      if (changed
          .asMap()
          .entries
          .any((e) => e.key != handle && e.value['center'] == exact)) return;
      final width = (doc.range.$2 - doc.range.$1) / 20;
      final peak = <String, dynamic>{
        'fwhm': width,
        'fixed': false,
        'height': math.max(.0000001, doc.input.y[index].toDouble()),
        // Moving a seed edits its centre only. Preserve explicitly adjusted
        // height, FWHM and any other constraints on this seed.
        if (handle != null) ...Map<String, dynamic>.from(changed[handle!]),
        'center': exact,
      };
      if (handle == null) {
        changed.add(peak);
      } else {
        changed[handle!] = peak;
      }
      changed.sort((a, b) => (a['center'] as num).compareTo(b['center']));
    }
    doc.configure({option: changed.isEmpty ? null : changed},
        resetControls: true);
  }

  int? _hit(Offset p, _Grid grid) {
    final dots = handles(grid);
    int? match;
    var best = 15.0;
    for (final (i, dot) in dots.indexed) {
      final delta = (dot - p).distance;
      if (delta <= best) {
        match = i;
        best = delta;
      }
    }
    return match;
  }

  void _setZoom(double a, double b) {
    final (lo, hi) = doc.full;
    final span = math.min((a - b).abs(), hi - lo);
    if (span <= 0 || span < (hi - lo) * 1e-8) return;
    final left = math.min(a, b).clamp(lo, math.max(lo, hi - span)).toDouble();
    final at = spectrumRows(doc.input.x, left, left + span);
    if (at.$2 - at.$1 < 2) return;
    doc.zoom = span == hi - lo ? null : (left, left + span);
    doc.update();
  }

  _Grid? cached;
  Object? identity;
  List<PlotLine> _previousLines = const [];
  bool _sameLines(List<PlotLine> lines) {
    if (_previousLines.length != lines.length) return false;
    for (int i=0; i<lines.length; i++) {
      final a = _previousLines[i], b = lines[i];
      if (a.data != b.data || a.id != b.id || a.lane != b.lane ||
          a.label != b.label || a.color != b.color) return false;
    }
    return true;
  }
  @override
  Widget build(BuildContext context) => LayoutBuilder(builder: (context, box) {
        final colors = Theme.of(context).colorScheme;
        final reverse = doc.kind == 'ir' &&
            doc.original!.source['direction'] == 'descending';
        final rows = doc.displayed!.rows;
        final peaks = rows.isNotEmpty &&
            (rows.first['center'] is num || rows.first['x'] is num) ? rows.length : 0;
        final stamp =
            (box.biggest, doc.zoom ?? doc.full, reverse, peaks);
        if (identity != stamp || !_sameLines(widget.lines)) {
          _previousLines = List.unmodifiable(widget.lines);
          identity = stamp;
          cached =
              _Grid(box.biggest, doc.zoom ?? doc.full, widget.lines, reverse, peaks);
        }
        final grid = cached!;
        final axis = grid.axis;
        final cursor = doc.mode == 'pan'
            ? SystemMouseCursors.grab
            : SystemMouseCursors.precise;
        return Semantics(
            label:
                '${widget.axisTitle} · ${doc.selectedCount} ${widget.english ? 'points' : '点'}',
            child: MouseRegion(
                cursor: cursor,
                onHover: (e) => setState(() => hover = e.localPosition),
                onExit: (_) {
                  if (mounted) setState(() => hover = null);
                },
                child: Listener(
                    onPointerDown: (e) => _downTime = e.timeStamp,
                    onPointerSignal: (event) {
                      if (start == null && event is PointerScrollEvent &&
                          axis.viewport.contains(event.localPosition)) {
                        GestureBinding.instance.pointerSignalResolver
                            .register(event, (e) {
                          final x = axis.value(event.localPosition.dx);
                          final f = event.scrollDelta.dy > 0 ? 1.25 : .8;
                          _setZoom(
                              x - (x - axis.lo) * f, x + (axis.hi - x) * f);
                        });
                      }
                    },
                    child: GestureDetector(
                      key: const Key('studio-spectrum-canvas'),
                      behavior: HitTestBehavior.opaque,
                      onSecondaryTapUp: (e) {
                        if (guard.active) {
                          guard.cancel();
                          return;
                        }
                        handle = _hit(e.localPosition, grid);
                        if (handle != null && editing) {
                          _addOrMove(e.localPosition, grid, remove: true);
                          handle = null;
                        } else {
                          widget.onContextMenu(e.globalPosition);
                        }
                      },
                      onTapUp: (e) {
                        if (!axis.viewport.contains(e.localPosition)) return;
                        // Recognise a double-click without delaying single
                        // selections or swallowing two consecutive peak edits.
                        final now = _downTime;
                        if (!editing && doc.zoom != null && _tapped != null && _tapTime != null &&
                            now - _tapTime! <= kDoubleTapTimeout &&
                            (e.globalPosition - _tapped!).distance <= 7) {
                          _tapped = null;
                          doc.zoom = null;
                          doc.update();
                          return;
                        }
                        _tapped = editing ? null : e.globalPosition;
                        _tapTime = now;
                        if (editing) {
                          handle = _hit(e.localPosition, grid);
                          _addOrMove(e.localPosition, grid);
                          handle = null;
                        } else {
                          doc.tableTab = 'input';
                          // Opening a hidden table immediately would shift the
                          // plot under the second click. A zoomed view keeps
                          // its layout and still updates the active row.
                          doc.focusRow(doc.input
                              .nearest(axis.value(e.localPosition.dx)),
                              showTable: doc.zoom == null || doc.tableOpen);
                        }
                      },
                      onPanStart: (e) {
                        if (!axis.viewport.contains(e.localPosition)) return;
                        if ((doc.mode == 'initial' || doc.mode == 'anchors') && !editing) return;
                        guard.begin(context, _abort);
                        setState(() {
                          _tapped = null;
                          _owner = _target;
                          start = drag = e.localPosition;
                          before = doc.zoom ?? doc.full;
                          handle = _hit(start!, grid);
                        });
                      },
                      dragStartBehavior: DragStartBehavior.down,
                      onPanUpdate: (e) {
                        if (start == null) return;
                        if (doc.mode == 'pan') {
                          final dx = (start!.dx - e.localPosition.dx) *
                              (before!.$2 - before!.$1) /
                              axis.viewport.width *
                              (reverse ? -1 : 1);
                          _setZoom(before!.$1 + dx, before!.$2 + dx);
                        } else {
                          setState(() => drag = e.localPosition);
                        }
                      },
                      onPanCancel: guard.cancel,
                      onPanEnd: (_) {
                        if (!guard.active || start == null || drag == null) return;
                        if (_owner != _target) {
                          guard.cancel();
                          return;
                        }
                        guard.end();
                        if (editing) {
                          _addOrMove(drag!, grid);
                        } else if (doc.mode != 'pan' &&
                            (start!.dx - drag!.dx).abs() > 3) {
                          final a = axis.value(start!.dx),
                              b = axis.value(drag!.dx);
                          if (doc.mode == 'zoom' || doc.frozen) {
                            _setZoom(a, b);
                          } else {
                            doc.setRange(a, b);
                          }
                        }
                        if (mounted) setState(_clearGesture);
                      },
                      child: RepaintBoundary(
                          child: CustomPaint(
                              painter: _PlotPainter(
                                  grid,
                                  doc,
                                  colors,
                                  widget.axisTitle,
                                  hover,
                                  start,
                                  drag,
                                  handles(grid),
                                  handle,
                                  widget.english),
                              size: Size.infinite)),
                    ))));
      });
}

class _PlotPainter extends CustomPainter {
  _PlotPainter(this.grid, this.doc, this.c, this.title, this.hover, this.start,
      this.drag, this.dots, this.handle, this.english);
  final _Grid grid;
  final SpectrumDocument doc;
  final ColorScheme c;
  final String title;
  final Offset? hover, start, drag;
  final List<Offset> dots;
  final int? handle;
  final bool english;
  @override
  bool shouldRepaint(_PlotPainter old) => true;

  /// Min / max envelope in physical x bins, preserving the temporal order
  /// within each bin. The y values used by the table and API are untouched.
  Path _curve(_Lane lane, SpectrumTrace t) {
    final path = Path();
    final axis = grid.axis;
    final (a, b) = spectrumRows(t.x, axis.lo, axis.hi);
    final offset = math.max(0, a - 1), end = math.min(t.x.length, b + 1);
    bool first = true;
    void point(int i) {
      final x = axis.map(t.x[i]), y = lane.map(t.y[i]);
      if (first) {
        path.moveTo(x, y);
        first = false;
      } else {
        path.lineTo(x, y);
      }
    }

    if (end - offset < axis.viewport.width * 3) {
      for (int i = offset; i < end; i++) point(i);
    } else {
      for (int i = offset; i < end;) {
        final pixel = axis.map(t.x[i]).floor();
        // Coordinates are monotonic, including descending FTIR display.
        // Find the exact half-open pixel interval without scanning every X.
        int step = 1;
        while (i + step < end && axis.map(t.x[i+step]).floor() == pixel) {
          step *= 2;
        }
        int next = i + (step ~/ 2) + 1;
        int right = math.min(end, i + step);
        while (next < right) {
          final mid = (next + right) ~/ 2;
          if (axis.map(t.x[mid]).floor() == pixel) {
            next = mid + 1;
          } else {
            right = mid;
          }
        }
        final (l,h) = t.extrema(i, next);
        point(i);
        if (l < h) {
          point(l);
          point(h);
        } else {
          point(h);
          point(l);
        }
        point(next - 1);
        i = next;
      }
    }
    return path;
  }

  @override
  void paint(Canvas canvas, Size size) {
    final axis = grid.axis;
    final rect = axis.viewport;
    final rule = Paint()
      ..color = c.outlineVariant
      ..strokeWidth = 1;
    final rim = Paint()
      ..color = c.outline
      ..strokeWidth = 1;
    final selected = Paint()
      ..color = c.primary
      ..strokeWidth = 1.2;
    void text(String value, double x, double y,
        {double align = 0,
        Color? ink,
        double width = 150,
        double font = 11,
        bool bold = false}) {
      final p = TextPainter(
          text: TextSpan(
              text: value,
              style: TextStyle(fontFamily: Dim.font, fontFamilyFallback: Dim.fallback,
                  color: ink ?? c.onSurfaceVariant,
                  fontSize: font,
                  fontWeight: bold ? FontWeight.w600 : FontWeight.w400,

                  fontFeatures: const [FontFeature.tabularFigures()])),
          textDirection: TextDirection.ltr,
          maxLines: 1,
          ellipsis: '…')
        ..layout(maxWidth: math.max(10, width));
      p.paint(
          canvas,
          Offset(
              (x - align * p.width)
                  .clamp(0, math.max(0.0, size.width - p.width))
                  .toDouble(),
              y - p.height * .5));
      p.dispose();
    }

    canvas.save();
    canvas.clipRect(Offset.zero & size);
    canvas.drawRect(Offset.zero & size, Paint()..color = c.surface);
    final nx = (rect.width / 92).floor().clamp(2, 12);
    for (final lane in grid.lanes) {
      final r = lane.box;
      final marks = (r.height / 52).floor().clamp(1, 8);
      for (int i = 0; i <= marks; i++) {
        final y = r.bottom - i * r.height / marks;
        canvas.drawLine(
            Offset(r.left, y), Offset(r.right, y), i == 0 ? rim : rule);
        text(spectrumNumber(lane.lo + (lane.hi - lane.lo) * i / marks, 5),
            r.left - 6, y,
            align: 1, width: r.left - 8);
      }
      for (int i = 0; i <= nx; i++) {
        final px = r.left + i * r.width / nx;
        canvas.drawLine(
            Offset(px, r.top), Offset(px, r.bottom), i == 0 ? rim : rule);
        if (lane == grid.lanes.last) {
          text(spectrumNumber(axis.value(px), 6), px, r.bottom + 10,
              align: .5, width: r.width / nx - 2);
        }
      }
      final base = lane.lines.first;
      final unit = base.data.unit.isEmpty
          ? (english ? 'unit unconfirmed' : '单位待确认')
          : signalUnitLabel(base.data.unit, english);
      text('${base.label}  /  $unit', r.left, r.top - 10,
          ink: c.onSurface, width: r.width, font: 12, bold: true);
      canvas.save();
      canvas.clipRect(r);
      void shade(double a, double b, double alpha) {
        final color = Paint()..color = c.primary.withValues(alpha: alpha);
        canvas.drawRect(
            Rect.fromPoints(Offset(a, r.top), Offset(b, r.bottom)), color);
        for (final px in [a, b])
          canvas.drawLine(Offset(px, r.top), Offset(px, r.bottom), selected);
      }

      if (doc.selection != null)
        shade(axis.map(doc.range.$1), axis.map(doc.range.$2), .07);
      if (start != null &&
          drag != null &&
          const {'zoom', 'range'}.contains(doc.mode))
        shade(start!.dx, drag!.dx, .12);
      if (lane.lo < 0 && lane.hi > 0)
        canvas.drawLine(
            Offset(r.left, lane.map(0)), Offset(r.right, lane.map(0)), rim);
      for (final line in lane.lines) {
        final brush = Paint()
          ..color = line.color
          ..style = PaintingStyle.stroke
          ..strokeJoin = StrokeJoin.round
          ..strokeWidth = line.id.startsWith('component') ? 1.15 : 1.75;
        canvas.drawPath(
            lane.paths.putIfAbsent(line.id, () => _curve(lane, line.data)),
            brush);
      }
      if (lane == grid.lanes.first) {
        final occupied = <Rect>[];
        for (final row in doc.displayed!.rows) {
          final position = row['center'] ?? row['x'];
          if (position is! num ||
              !position.isFinite ||
              position < axis.lo ||
              position > axis.hi) continue;
          final px = axis.map(position);
          final trace = lane.lines.first.data;
          final y = lane.map(trace.y[trace.nearest(position.toDouble())]);
          canvas.drawCircle(Offset(px, y), 3.4, Paint()..color = c.primary);
          if (r.height < 34 || r.width < 76 || occupied.length >= 96) continue;
          final value = spectrumNumber(position, 6);
          final width = math.min(80.0, 6.0 + value.length * 7.5);
          if (width + 2 > r.width) continue;
          final x = px.clamp(r.left + width / 2 + 1, r.right - width / 2 - 1).toDouble();
          final top = math.max(r.top + 9, y - 13);
          for (var level = 0; level < 3; ++level) {
            final cy = top - 18 * level;
            if (cy < r.top + 8 || cy > r.bottom - 8) break;
            final rect = Rect.fromCenter(center: Offset(x,cy), width: width, height: 17);
            if (occupied.any(rect.overlaps)) continue;
            if ((px - x).abs() > 4 || level > 0) {
              canvas.drawLine(Offset(px, y - 3), Offset(x, cy + 7),
                  Paint()..color = c.primary..strokeWidth = .8);
            }
            canvas.drawRRect(RRect.fromRectAndRadius(rect, const Radius.circular(2)),
                Paint()..color = c.surface.withValues(alpha: .94));
            text(value, x, cy, align: .5, ink: c.primary, bold: true, width: width);
            occupied.add(rect);
            break;
          }
        }
        Offset? lastDot;
        for (final (idx, dot) in dots.indexed) {
          final fixed = doc.mode == 'initial' &&
              (doc.options['initial_peaks'] as List)[idx]['fixed'] == true;
          final here = !fixed && handle == idx && drag != null ? drag! : dot;
          if (lastDot != null && doc.mode == 'anchors')
            canvas.drawLine(lastDot, here, selected);
          if (doc.mode == 'initial')
            canvas.drawLine(Offset(here.dx, r.bottom), here, selected);
          if (fixed) {
            canvas.drawRect(Rect.fromCenter(center: here, width: 12, height: 12),
                Paint()..color = c.onSurface);
            canvas.drawRect(Rect.fromCenter(center: here, width: 8, height: 8),
                Paint()..color = c.primaryContainer);
          } else {
            canvas.drawCircle(here, 6, Paint()..color = c.onSurface);
            canvas.drawCircle(here, 4, Paint()..color = c.surface);
          }
          lastDot = here;
        }
      }
      if (doc.cursor != null && doc.cursor! < doc.input.x.length) {
        final px = axis.map(doc.input.x[doc.cursor!]);
        canvas.drawLine(Offset(px, r.bottom), Offset(px, r.top), selected);
        if (lane == grid.lanes.first)
          canvas.drawCircle(
              Offset(px, lane.map(doc.input.y[doc.cursor!])), 4, selected);
      }
      if (hover != null && rect.contains(hover!)) {
        canvas.drawLine(
            Offset(hover!.dx, r.top), Offset(hover!.dx, r.bottom), rim);
        if (r.contains(hover!))
          canvas.drawLine(
              Offset(r.left, hover!.dy), Offset(r.right, hover!.dy), rim);
      }
      canvas.restore();
    }
    text(title, rect.center.dx, rect.bottom + 28,
        align: .5, font: 12, ink: c.onSurface, width: rect.width, bold: true);
    if (hover != null && rect.contains(hover!) && start == null) {
      final lane =
          grid.lanes.where((l) => l.box.contains(hover!)).firstOrNull ??
              grid.lanes.first;
      final t = lane.lines.first.data;
      final x = axis.value(hover!.dx);
      if (x >= t.x.first && x <= t.x.last) {
        final i = t.nearest(x);
        final caption =
            '${spectrumNumber(t.x[i])} ${doc.xUnit}   ·   ${spectrumNumber(t.y[i])} ${signalUnitLabel(t.unit,english)}';
        final w = math.min(rect.width, math.max(135.0, caption.length * 7.4));
        final left = (hover!.dx + 12 + w > rect.right
                ? hover!.dx - 12 - w
                : hover!.dx + 12)
            .clamp(rect.left, rect.right - w + .001)
            .toDouble();
        final top =
            (hover!.dy < rect.top + 44 ? hover!.dy + 7 : hover!.dy - 37);
        canvas.drawRRect(
            RRect.fromRectAndRadius(
                Rect.fromLTWH(left, top, w, 28), const Radius.circular(6)),
            Paint()..color = c.inverseSurface);
        text(caption, left + 8, top + 14,
            ink: c.onInverseSurface, width: w - 15, font: 12);
      }
    }
    canvas.restore();
  }
}
