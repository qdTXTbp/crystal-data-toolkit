import 'dart:math' as math;
import 'package:flutter/material.dart';
import '../theme.dart' show Dim;
import 'package:flutter/gestures.dart';
import 'package:flutter/services.dart';

import '../api.dart';
import 'drag_guard.dart';
import 'sheet_transfer.dart';
import 'sheet_frame.dart';
import 'sheet_offset.dart';

part 'plot_marks.dart';
part 'plot_drag.dart';
part 'sheet_compare.dart';

const traceColors = [
  Color(0xff3182bd),
  Color(0xffe37819),
  Color(0xff009973),
  Color(0xffb45a99),
  Color(0xff9060ce),
  Color(0xff8c8035)
];

class _Trace {
  _Trace(this.column, this.label, this.color, this.width, this.markers,
      this.dash, this.marker, this.yOffset);
  final double yOffset;
  final String dash, marker;
  final int column;
  final String label;
  final Color color;
  final double width;
  final bool markers;
  final points = <int, Offset>{};
  final errors = <int, (double, double)>{};
}

class _Axis {
  const _Axis(this.log, this.reverse);
  final bool log, reverse;
  double position(double value) =>
      (reverse ? -1 : 1) * (log ? math.log(value) / math.ln10 : value);
  double original(double value) {
    final v = reverse ? -value : value;
    return log ? math.pow(10, v).toDouble() : v;
  }
}

// Keep both ordinates in their own (possibly log/reversed) axis coordinates.
// Only the painter uses the common viewport, so zoom and pick stay linked.
class _Extent {
  double lo = double.infinity, hi = double.negativeInfinity;
  void include(double a, double b) {
    lo = math.min(lo, math.min(a, b));
    hi = math.max(hi, math.max(a, b));
  }

  double get span => hi - lo;
  void pad() {
    final d = lo == hi ? math.max(1.0, hi.abs() * .05) : span * .05;
    lo -= d;
    hi += d;
  }

  void apply(_Axis axis, List? bounds) {
    if (bounds == null) {
      pad();
    } else {
      final a = axis.position((bounds.first as num).toDouble());
      final b = axis.position((bounds.last as num).toDouble());
      lo = math.min(a, b);
      hi = math.max(a, b);
    }
  }

  double project(double v, _Extent dest) =>
      dest.lo + (v - lo) / span * dest.span;
}

class SheetPlot extends StatefulWidget {
  const SheetPlot(
      {super.key,
      required this.rows,
      required this.columns,
      required this.header,
      required this.selected,
      required this.pick,
      this.selectedColumn,
      this.selectRows,
      this.highlight,
      this.rowPositions,
      this.rowBounds,
      this.onFrame,
      this.pickColumn,
      this.editMark,
      this.moveMarks,
      this.editAxes,
      this.capture,
      this.edit});
  final VoidCallback? editAxes;
  final ValueChanged<List>? moveMarks;
  final ValueChanged<Map<String, List<double>>>? capture;
  final void Function(int? index, Map<String, String> defaults,
      String? Function(Map) validate)? editMark;
  final List<List<String>> rows;
  final List<Map<String, dynamic>> columns;
  final bool header;
  final int selected;
  final int? selectedColumn;
  final ValueChanged<Set<int>>? selectRows;
  final Set<int>? highlight;
  /// Original row ID -> display index. A filtered row has index -1.
  final List<int>? rowPositions;
  final (int,int)? rowBounds;
  // Comparison mode owns both viewports. Gesture values are in axis space.
  final void Function(Rect frame, bool reset)? onFrame;
  final ValueChanged<int>? pickColumn, edit;
  final ValueChanged<int> pick;
  @override
  State<SheetPlot> createState() => _SheetPlotState();
}

class _SheetPlotState extends State<SheetPlot> {
  var traces = <_Trace>[];
  late _Axis xAxis, yAxis;
  late _Marks marks;
  double Function(double)? rightValue;
  _Trace? get selectedTrace {
    final j = widget.selectedColumn;
    if (j == null) return traces.firstOrNull;
    if (j < 0 || j >= widget.columns.length) return null;
    final role = widget.columns[j]['role'];
    if (role == 'X') {
      return traces
              .where((t) => t.points.containsKey(widget.selected))
              .firstOrNull ??
          traces.firstOrNull;
    }
    // Error columns always follow their parent series, including right Y.
    final target = role == '误差' ? j - 1 : j;
    return traces.where((t) => t.column == target).firstOrNull;
  }

  bool includes(Rect rect, Offset point) =>
      point.dx >= rect.left &&
      point.dx <= rect.right &&
      point.dy >= rect.top &&
      point.dy <= rect.bottom;

  String reading(_Trace? trace) {
    final i = widget.selected, j = widget.selectedColumn!;
    final cell = 'R${i + 1}C${j + 1}';
    if (i < 0 || i >= widget.rows.length) return '请选择数据行';
    if (widget.header && i == 0) return '$cell · 表头';
    if (trace == null) return '$cell · 请选择 X、Y、右Y 或误差列';
    final x = widget.columns.indexWhere((v) => v['role'] == 'X');
    final y = trace.column;
    final row = widget.rows[i];
    String value(int col) {
      final v = row[col].trim(), unit = widget.columns[col]['unit'] ?? '';
      return v.isEmpty ? '缺失' : '$v $unit'.trimRight();
    }

    final side = marks.left.contains(y) ? '左 Y' : '右 Y';
    final extra = y + 1 < row.length && widget.columns[y + 1]['role'] == '误差'
        ? ' · 误差 ${value(y + 1)}'
        : '';
    final p = trace.points[i];
    String status = '';
    if (p == null) {
      final raw = double.tryParse(row[x]);
      status = raw != null &&
              raw.isFinite &&
              marks.gap?.hidden(xAxis.position(raw)) == true
          ? '断轴隐藏'
          : '无有效点';
    } else if (!includes(full!, p)) {
      status = '固定出图范围外';
    } else if (!includes(view!, p)) {
      status = '当前视野外';
    }
    var ordinate = value(y);
    if (trace.yOffset != 0) {
      final raw = double.tryParse(row[y]);
      final unit = widget.columns[y]['unit'] ?? '';
      final shown = raw == null || !raw.isFinite
          ? '缺失'
          : '${seriesNumber(raw + trace.yOffset)} $unit'.trimRight();
      ordinate = '原值 $ordinate · 显示 $shown';
    }
    return '$cell · ${status.isEmpty ? "" : "$status · "}X ${value(x)} · $side C${y + 1} $ordinate$extra';
  }

  void selectPoint(int row, int column) {
    widget.pickColumn?.call(column);
    widget.pick(row);
  }

  Rect? full, view;
  Offset? cursor, start, drag;
  String message = '';
  bool dragMode = false;
  _MarkDrag? moving;
  final _guard = DragGuard();
  Rect? _beforePan;
  void _resetDrag() {
    if (_beforePan != null) view = _beforePan;
    _beforePan = null;
    start = drag = null;
    moving = null;
  }
  @override
  void dispose() {
    _guard.end();
    super.dispose();
  }
  String markHint = '';
  List? movedList;
  @override
  void initState() {
    super.initState();
    read();
  }

  @override
  void didUpdateWidget(SheetPlot old) {
    super.didUpdateWidget(old);
    if (_guard.active &&
        (old.rows != widget.rows || old.columns != widget.columns ||
         old.header != widget.header || old.rowPositions != widget.rowPositions ||
         (old.selectRows == null) != (widget.selectRows == null) ||
         old.selected != widget.selected || old.selectedColumn != widget.selectedColumn)) {
      _guard.end();
      _resetDrag();
    }
    if (old.rows != widget.rows ||
        old.columns != widget.columns ||
        old.header != widget.header) {
      final last = view, prior = full;
      final moved = movedList;
      movedList = null;
      moving = null;
      markHint = '';
      read();
      if (moved != null &&
          full == prior &&
          widget.columns.any((col) => identical(col['marks'], moved)))
        view = last;
      if (!canMove) dragMode = false;
    }
    if (widget.onFrame == null &&
        (old.selected != widget.selected ||
            old.selectedColumn != widget.selectedColumn) &&
        view != null) {
      final p = selectedTrace?.points[widget.selected];
      if (p != null && includes(full!, p) && !includes(view!, p)) {
        // Follow the active cell without discarding a temporary magnification.
        final bounds = full!, current = view!;
        double center(double v, double lo, double hi, double span) =>
            span >= hi - lo
                ? lo + (hi - lo - span) / 2
                : (v - span / 2).clamp(lo, hi - span).toDouble();
        view = Rect.fromLTWH(
            center(p.dx, bounds.left, bounds.right, current.width),
            center(p.dy, bounds.top, bounds.bottom, current.height),
            current.width,
            current.height);
      }
    }
  }

  bool get canMove =>
      view != null &&
      widget.moveMarks != null &&
      marks.items.any((m) => m['kind'] != 'break');

  void read() {
    full = view = null;
    cursor = start = drag = null;
    traces = <_Trace>[];
    List<int> ids(String role) => [
          for (int i = 0; i < widget.columns.length; i++)
            if (widget.columns[i]['role'] == role) i
        ];
    final xs = ids('X'), left = ids('Y'), right = ids('右Y');
    final ys = [...left, ...right]..sort();
    rightValue = null;
    final offsets = <double>[];
    for (final column in widget.columns) {
      try {
        offsets.add(seriesOffset(column));
      } on FormatException catch (e) {
        message = 'C${offsets.length + 1} ${e.message}';
        return;
      }
    }
    if (xs.length != 1 || left.isEmpty) {
      message = '请指定一列 X 和至少一列 Y。';
      return;
    }
    String unit(int j) => (widget.columns[j]['unit'] ?? '').toString().trim();
    if ([left, right].any((side) => side.map(unit).toSet().length > 1)) {
      message = '同轴 Y 列单位不一致，请将第二种单位的列设为右Y。';
      return;
    }
    if (ids('误差').any((i) =>
        !ys.contains(i - 1) ||
        (unit(i).isNotEmpty && unit(i) != unit(i - 1)))) {
      message = '误差列须紧跟对应的 Y 列，单位须与该 Y 列一致。';
      return;
    }
    final x = xs.single;
    final xCol = widget.columns[x];
    final axes = xCol['axes'] ?? {};
    final limits = xCol['limits'] as Map? ?? {};
    final issue = frameIssue(limits, axes, xCol['marks'] ?? [],
        xCol['ticks'] ?? {}, right.isNotEmpty);
    if (issue != null) {
      message = issue;
      return;
    }
    xAxis = _Axis(axes['xLog'] == true, axes['xReverse'] == true);
    yAxis = _Axis(axes['yLog'] == true, axes['yReverse'] == true);
    final rightAxis = _Axis(axes['y2Log'] == true, axes['y2Reverse'] == true);
    final primary = _Extent(), secondary = _Extent();
    double l = double.infinity, r = -l;
    int skipped = 0, missingErrors = 0;
    String col(int i) => 'C${i + 1} ${unit(i)}';
    for (final y in ys) {
      final def = widget.columns[y];
      final isRight = right.contains(y);
      final axis = isRight ? rightAxis : yAxis;
      final extent = isRight ? secondary : primary;
      final prefix = right.isEmpty ? '' : (isRight ? '右 · ' : '左 · ');
      double minX = double.infinity, maxX = double.negativeInfinity;
      final offset = offsets[y];
      final alias = def['legendName']?.toString().trim() ?? '';
      final label = alias.isNotEmpty
          ? alias
          : (widget.header ? 'C${y + 1} ${widget.rows.first[y]}' : col(y)).trimRight();
      final series = _Trace(
          y,
          prefix + label + offsetLegend(offset),
          traceColors[def['color'] ?? (traces.length % traceColors.length)]
              .withAlpha(((def['opacity'] ?? 1) * 255).round()),
          (def['line'] ?? 1.35).toDouble(),
          def['markers'] == true,
          def['dash'] ?? 'solid',
          def['marker'] ?? 'circle', offset);
      final error = ids('误差').contains(y + 1);
      for (int i = widget.header ? 1 : 0; i < widget.rows.length; i++) {
        final a = double.tryParse(widget.rows[i][x]),
            rawY = double.tryParse(widget.rows[i][y]);
        final v = rawY == null || !rawY.isFinite ? null : rawY + offset;
        if ((xAxis.log && a != null && a.isFinite && a <= 0) ||
            (offset == 0 && axis.log && v != null && v <= 0)) {
          message = '第 ${i + 1} 行含非正数，不能使用对数轴。';
          return;
        }
        var e = 0.0;
        if (error) {
          final raw = widget.rows[i][y + 1].trim();
          final parsed = double.tryParse(raw);
          if (raw.isEmpty) {
            missingErrors++;
          } else if (parsed == null || !parsed.isFinite || parsed < 0) {
            message = '第 ${i + 1} 行 C${y + 2} 误差需要非负有限数。';
            return;
          } else {
            e = parsed;
          }
        }
        if (v != null) {
          final problem = shiftedPointIssue(v, e, axis.log);
          if (problem != null) {
            message = '第 ${i + 1} 行 C${y + 1} $problem';
            return;
          }
        }
        if (a == null || v == null || !a.isFinite) {
          skipped++;
          continue;
        }
        final px = xAxis.position(a);
        minX = math.min(px, minX);
        maxX = math.max(px, maxX);
        final low = axis.position(v - e), high = axis.position(v + e);
        if (error && widget.rows[i][y + 1].trim().isNotEmpty) {
          series.errors[i] = (low, high);
        }
        extent.include(low, high);
        series.points[i] = Offset(px, axis.position(v));
      }
      if (minX >= maxX) {
        message = 'C${y + 1} 至少需要两个不同的有效横坐标。';
        return;
      }
      l = math.min(l, minX);
      r = math.max(r, maxX);
      traces.add(series);
    }
    marks = _Marks(
        widget.columns[x]['marks'] ?? const [], xAxis, yAxis, left, rightAxis);
    final problem = marks.prepare(l, r, traces, limits['x']);
    if (problem != null) {
      message = problem;
      return;
    }
    if (limits['x'] case final List pair) {
      final a = xAxis.position((pair.first as num).toDouble());
      final b = xAxis.position((pair.last as num).toDouble());
      l = math.min(a, b);
      r = math.max(a, b);
    }
    if (marks.gap != null) r = marks.gap!.project(r);
    if (marks.gap != null) {
      primary.lo = secondary.lo = double.infinity;
      primary.hi = secondary.hi = double.negativeInfinity;
      for (final trace in traces) {
        final extent = right.contains(trace.column) ? secondary : primary;
        trace.points.forEach((i, p) {
          final e = trace.errors[i];
          extent.include(e?.$1 ?? p.dy, e?.$2 ?? p.dy);
        });
      }
    }
    marks.ticks = widget.columns[x]['ticks'] ?? {};
    marks.rightPosition =
        (v) => secondary.project(rightAxis.position(v), primary);
    primary.apply(yAxis, limits['y']);
    if (right.isNotEmpty) secondary.apply(rightAxis, limits['y2']);
    bool bad(_Extent extent, _Axis axis) =>
        !(extent.span > 0 && extent.span.isFinite) ||
        axis.log &&
            [
              extent.lo,
              extent.hi
            ].any((v) => !axis.original(v).isFinite || axis.original(v) <= 0);
    if (!(r - l).isFinite ||
        r <= l ||
        bad(primary, yAxis) ||
        (right.isNotEmpty && bad(secondary, rightAxis))) {
      message = '坐标范围过大，请调整单位。';
      return;
    }
    if (right.isNotEmpty) {
      double toView(double v) => secondary.project(v, primary);
      rightValue = (v) => rightAxis.original(primary.project(v, secondary));
      for (final trace in traces.where((t) => right.contains(t.column))) {
        trace.points.updateAll((i, p) => Offset(p.dx, toView(p.dy)));
        trace.errors.updateAll((i, e) => (toView(e.$1), toView(e.$2)));
      }
    }
    final rect = Rect.fromLTRB(l, primary.lo, r, primary.hi);
    if (limits.isNotEmpty) {
      bool before = false, after = false;
      for (final trace in traces) {
        bool visible = false;
        for (final p in trace.points.values) {
          if (p.dx < l || p.dx > r || p.dy < primary.lo || p.dy > primary.hi)
            continue;
          visible = true;
          if (marks.gap != null) {
            before |= p.dx <= marks.gap!.a;
            after |= p.dx >= marks.gap!.end;
          }
        }
        if (!visible) {
          message = '${trace.label} 在出图范围内没有实测点，请扩大范围。';
          return;
        }
      }
      if (marks.gap != null && !(before && after)) {
        message = '断轴两侧均需保留实测点。';
        return;
      }
    }
    for (final k in marks.ticks.keys) {
      if (k == 'y2' && right.isEmpty) continue;
      if (!(marks.ticks[k] as List).any((tick) {
        final v = (tick as num).toDouble();
        if (k == 'x') {
          final p = marks.x(v);
          return marks.gap?.hidden(xAxis.position(v)) != true &&
              l <= p &&
              p <= r;
        }
        final range = k == 'y' ? primary : secondary;
        final p = (k == 'y' ? yAxis : rightAxis).position(v);
        return range.lo <= p && p <= range.hi;
      })) {
        message = '${frameNames[k]} 轴范围内没有可见的自定义刻度。';
        return;
      }
    }
    full = view = rect;
    final units = right.isEmpty
        ? unit(left.first)
        : '${unit(left.first)}   右 Y · ${unit(right.first)}';
    message =
        '${limits.isEmpty ? "" : "固定范围 · "}${marks.gap == null ? '' : '断轴 · '}${marks.inset != null && right.isNotEmpty ? '放大左轴 · ' : ''}X · ${col(x)}   Y · $units · 跳过 $skipped ${ys.length == 1 ? "行" : "个无效点"}${missingErrors > 0 ? " · $missingErrors 处未给误差" : ""}';
  }

  void setComparedFrame(Rect frame) {
    setState(() => view = frame);
  }

  void captureFrame() {
    final current = view!;
    final gap = marks.gap;
    if (gap != null && !(current.left < gap.a && current.right > gap.end)) {
      ScaffoldMessenger.of(context)
          .showSnackBar(const SnackBar(content: Text('请保留断轴两侧后再固定视野。')));
      return;
    }
    widget.capture!(currentFrame());
  }

  Map<String, List<double>> currentFrame() {
    final current = view!, gap = marks.gap;
    List<double> range(double a, double b) {
      // Suppress round-off from the inverse log and secondary-axis transforms.
      double clean(double v) => double.parse(v.toStringAsPrecision(15));
      return [clean(math.min(a, b)), clean(math.max(a, b))];
    }

    double originalX(double v) => xAxis.original(gap?.restore(v) ?? v);
    return {
      'x': range(originalX(current.left), originalX(current.right)),
      'y': range(yAxis.original(current.top), yAxis.original(current.bottom)),
      if (rightValue != null)
        'y2': range(rightValue!(current.top), rightValue!(current.bottom))
    };
  }

  @override
  Widget build(BuildContext context) {
    if (view == null) return Text(message);
    final trace = selectedTrace;
    final selected = trace?.points[widget.selected];
    final detail = widget.selectedColumn == null ? null : reading(trace);
    final interval = widget.onFrame == null
        ? null
        : currentFrame()
            .entries
            .map((entry) =>
                '${frameNames[entry.key]} ${entry.value.map((v) => double.parse(v.toStringAsPrecision(7))).join(" – ")}')
            .join(' · ');
    final help = widget.selectRows!=null
        ? widget.rowPositions == null
            ? '拖动框选图点，表格同步定位原始行。未命中及缺失值不会加入选区。'
            : '曲线按原始行绘制，框选仅包含当前可见行。Esc 取消。'
        : dragMode
        ? moving?.description ??
            (markHint.isEmpty
                ? '拖动文字、箭头、参考线、阴影区或其边缘。放大图可移到四角。退出后恢复平移。'
                : markHint)
        : '${interval == null ? "" : "$interval · "}$message · 滚轮缩放，拖动平移，Shift 拖动框选，${widget.onFrame == null ? "右键添加文字，双击文字、曲线或轴编辑，" : ""}双击空白复位';
    return Column(children: [
      Tooltip(
          message: help,
          child: Text(help,
              style: dragMode &&
                      ((moving?.error ?? '').isNotEmpty || markHint.isNotEmpty)
                  ? TextStyle(color: Theme.of(context).colorScheme.error)
                  : null,
              key: interval == null ? null : const Key('sheet-compare-window'),
              maxLines: detail == null ? 2 : 1,
              overflow: TextOverflow.ellipsis)),
      if (detail != null)
        Tooltip(
            message: detail,
            child: Text(detail,
                key: const Key('sheet-point-reading'),
                maxLines: 1,
                overflow: TextOverflow.ellipsis)),
      SizedBox(
          height: 28,
          child: ListView(scrollDirection: Axis.horizontal, children: [
            if (canMove)
              TextButton.icon(
                  onPressed: () => setState(() {
                        dragMode = !dragMode;
                        moving = null;
                        markHint = '';
                      }),
                  icon: Icon(dragMode ? Icons.done : Icons.open_with, size: 16),
                  label: Text(dragMode ? '退出拖动' : '拖动标注')),
            if (widget.capture != null)
              TextButton.icon(
                  onPressed: captureFrame,
                  icon: const Icon(Icons.crop_free, size: 16),
                  label: const Text('固定当前视野')),
            for (final t in traces)
              Tooltip(
                  message: widget.edit == null ? '单击切换曲线' : '单击定位当前行，双击修改图例显示名、样式与纵向偏移',
                  child: GestureDetector(
                      key: ValueKey('sheet-legend-${t.column}'),
                      onTap: widget.pickColumn == null
                          ? null
                          : () => selectPoint(widget.selected, t.column),
                      onDoubleTap: widget.edit == null
                          ? null
                          : () => widget.edit!(t.column),
                      child: Padding(
                          padding: const EdgeInsets.symmetric(horizontal: 8),
                          child: Text(
                              '${const {
                                'solid': '━',
                                'dash': '┅',
                                'dot': '┈',
                                'dashdot': '┄'
                              }[t.dash]} ${t.label}',
                              style: TextStyle(
                                  color: t.color,
                                  fontWeight: FontWeight.bold))))),
          ])),
      Expanded(child: LayoutBuilder(builder: (context, box) {
        if (box.maxWidth < 180 || box.maxHeight < 65)
          return const SizedBox.shrink();
        final area = Rect.fromLTRB(68, 10,
            box.maxWidth - (rightValue == null ? 36 : 72), box.maxHeight - 24);
        final chart = _Chart(area, view!, traces, Theme.of(context).colorScheme,
            selected, xAxis, yAxis, rightValue, moving?.preview ?? marks,
            selectedLeft: trace != null && marks.left.contains(trace.column),
            highlight:widget.highlight,rowBounds:widget.rowBounds,
            rowPositions:widget.rowPositions);
        final cross = cursor ?? chart.selectionCursor;
        void update(Rect next, {bool reset = false}) {
          if (widget.onFrame != null) {
            widget.onFrame!(next, reset);
          } else {
            view = next;
          }
        }

        void zoom(Rect next) {
          if (next.width >= full!.width * 1e-8 &&
              next.height >= full!.height * 1e-8 &&
              next.width <= full!.width * 4 &&
              next.height <= full!.height * 4) update(next);
        }

        return MouseRegion(
            cursor:
                dragMode ? SystemMouseCursors.move : SystemMouseCursors.precise,
            onHover: (e) => setState(() => cursor = e.localPosition),
            onExit: (_) => setState(() => cursor = null),
            child: Listener(
                // An accepted pan can end with onPanEnd even on pointer cancel.
                // Discard its candidate before the recognizer finishes.
                onPointerCancel: (_) => _guard.cancel(),
                onPointerSignal: (event) {
                  if (event is PointerScrollEvent &&
                      !_guard.active &&
                      area.contains(event.localPosition)) {
                    GestureBinding.instance.pointerSignalResolver
                        .register(event, (_) {
                      final p = chart.value(event.localPosition);
                      final k = event.scrollDelta.dy > 0 ? 1.25 : .8;
                      setState(() => zoom(Rect.fromPoints(
                          p + (chart.view.topLeft - p) * k,
                          p + (chart.view.bottomRight - p) * k)));
                    });
                  }
                },
                child: GestureDetector(
                    behavior: HitTestBehavior.opaque,
                    dragStartBehavior: DragStartBehavior.down,
                    onSecondaryTapUp: widget.editMark == null
                        ? null
                        : (d) {
                            final p = d.localPosition;
                            if (!area.contains(p) ||
                                chart.blank(p) ||
                                chart.at(p) != chart) return;
                            final v = chart.original(p);
                            widget.editMark!(
                                null,
                                {
                                  'kind': 'text',
                                  'x': v.dx.toString(),
                                  'y': v.dy.toString(),
                                  if (chart.rightValue != null)
                                    'rightY': chart.rightValue!
                                            (chart.value(p).dy)
                                        .toString(),
                                  'anchor':
                                      p.dx > area.center.dx ? 'right' : 'left'
                                },
                                marks.validateText);
                          },
                    onDoubleTapDown: (d) {
                      final i = chart.hitMark(d.localPosition);
                      if (i != null && widget.editMark != null) {
                        widget.editMark!(i, {}, marks.validateText);
                        return;
                      }
                      if (!area.contains(d.localPosition) &&
                          widget.editAxes != null) {
                        widget.editAxes!();
                      } else {
                        final index =
                            chart.at(d.localPosition).hitCurve(d.localPosition);
                        if (index != null && widget.edit != null) {
                          widget.edit!(index);
                        } else {
                          setState(() => update(full!, reset: true));
                        }
                      }
                    },
                    onDoubleTap: () {},
                    onTapUp: (d) {
                      final target = chart.at(d.localPosition);
                      if (!target.area.inflate(1).contains(d.localPosition) ||
                          target.blank(d.localPosition)) return;
                      double best = double.infinity;
                      int? index, column;
                      for (final t in target.traces)
                        for (final e in t.points.entries) {
                          final px = target.pixel(e.value);
                          if (!target.area.inflate(1).contains(px)) continue;
                          if (marks.gap?.crosses(
                                  target.value(d.localPosition).dx,
                                  e.value.dx) ==
                              true) continue;
                          final score = (px - d.localPosition).distanceSquared;
                          if (score < best - 1e-7 ||
                              (score - best).abs() < 1e-7 && t == trace) {
                            best = score;
                            index = e.key;
                            column = t.column;
                          }
                        }
                      if (index != null) {
                        selectPoint(index, column!);
                      }
                    },
                    onPanStart: (d) {
                      _guard.begin(context, () {
                        if (mounted) setState(_resetDrag);
                      });
                      if (widget.selectRows!=null||HardwareKeyboard.instance.isShiftPressed) {
                        start = d.localPosition;
                      } else if (dragMode) {
                        moving = _MarkDrag.hit(chart, d.localPosition);
                        markHint = moving == null ? '未选中标注。请从标注上开始拖动。' : '';
                      } else {
                        _beforePan = view;
                      }
                    },
                    onPanUpdate: (d) => setState(() {
                          if (!_guard.active) return;
                          cursor = d.localPosition;
                          if (start != null) {
                            drag = d.localPosition;
                          } else if (dragMode) {
                            moving?.move(
                                d.localPosition,
                                widget.columns
                                    .firstWhere((c) => c['role'] == 'X'));
                          } else {
                            view = view!.shift(Offset(
                                -d.delta.dx * view!.width / area.width,
                                d.delta.dy * view!.height / area.height));
                          }
                        }),
                    onPanCancel: _guard.cancel,
                    onPanEnd: (_) {
                      if (!_guard.active) return;
                      _guard.end();
                      if (_beforePan != null) {
                        final nextView = view!;
                        if (widget.onFrame != null) view = _beforePan;
                        _beforePan = null;
                        update(nextView);
                      }
                      final next = moving?.preview?.items;
                      setState(() {
                        if (start != null && drag != null) {
                          if(widget.selectRows!=null){
                            final target=chart.at(start!);
                            final box=Rect.fromPoints(start!,drag!).intersect(target.area);
                            final result=<int>{};
                            final inner=chart.inset;
                            final hitArea=box.inflate(.0001);
                            for(final line in target.traces){
                              for(final p in line.points.entries){
                                if ((widget.rowPositions?[p.key] ?? p.key) < 0) continue;
                                final pt=target.pixel(p.value);
                                if(!box.isEmpty && hitArea.contains(pt) && !target.blank(pt) &&
                                    (target.zoomed || inner?.area.contains(pt)!=true)){
                                  result.add(p.key);
                                }
                              }
                            }
                            widget.selectRows!(result);
                          }else{
                            zoom(Rect.fromPoints(chart.value(start!), chart.value(drag!)));
                          }
                        }
                        start = drag = null;
                        if (moving != null) markHint = moving!.error;
                        moving = null;
                      });
                      if (next != null) {
                        movedList = next;
                        widget.moveMarks?.call(next);
                      }
                    },
                    child: CustomPaint(
                        size: box.biggest,
                        child: RepaintBoundary(
                            child:
                                CustomPaint(size: box.biggest, painter: chart)),
                        foregroundPainter: _Cross(
                            chart,
                            cross,
                            start != null && drag != null
                                ? Rect.fromPoints(start!, drag!)
                                : null)))));
      }))
    ]);
  }
}

class _Chart extends CustomPainter {
  _Chart(this.area, this.view, this.traces, this.colors, this.selected,
      this.xAxis, this.yAxis, this.rightValue, this.marks,
      {this.zoomed = false, this.selectedLeft = false,this.highlight,this.rowBounds,
       this.rowPositions});
  final List<int>? rowPositions;
  final Set<int>? highlight;
  final (int,int)? rowBounds;
  final bool selectedLeft;
  Offset? get selectionCursor {
    final point = selected;
    if (point == null) return null;
    final main = pixel(point);
    final child = inset;
    if (child == null || !child.area.contains(main)) return main;
    if (!selectedLeft) return null;
    final inner = child.pixel(point);
    return child.area.contains(inner) ? inner : null;
  }

  final _Marks marks;
  final bool zoomed;
  bool blank(Offset p) => marks.gap?.blank(value(p).dx) ?? false;
  _Chart? get inset {
    final m = marks.inset;
    if (m == null || zoomed) return null;
    final corner = m['corner'] ?? 'tr';
    final inner = Rect.fromLTWH(
        area.left + area.width * (corner[1] == 'l' ? .12 : .56),
        area.top + area.height * (corner[0] == 't' ? .08 : .48),
        area.width * .39,
        area.height * .36);
    return _Chart(
        inner,
        Rect.fromPoints(Offset(marks.x(m['x']), marks.y(m['y'])),
            Offset(marks.x(m['end']), marks.y(m['top']))),
        traces.where((t) => marks.left.contains(t.column)).toList(),
        colors,
        selectedLeft ? selected : null,
        xAxis,
        yAxis,
        null,
        marks,
        zoomed: true,highlight:highlight,rowBounds:rowBounds,rowPositions:rowPositions);
  }

  int? hitCurve(Offset p) {
    if (blank(p) || !area.contains(p)) return null;
    double best = 7 * 7;
    int? result;
    for (final trace in traces) {
      Offset? previous;
      int? row;
      for (final entry in trace.points.entries) {
        final q = pixel(entry.value);
        double dist = (p - q).distanceSquared;
        if (previous != null &&
            row != null &&
            entry.key == row + 1 &&
            marks.gap?.crosses(trace.points[row]!.dx, entry.value.dx) != true) {
          final delta = q - previous;
          final v = p - previous;
          final square = delta.distanceSquared;
          if (square > 0) {
            final t = ((v.dx * delta.dx + v.dy * delta.dy) / square)
                .clamp(0.0, 1.0)
                .toDouble();
            dist = (v - delta * t).distanceSquared;
          }
        }
        if (dist < best) {
          best = dist;
          result = trace.column;
        }
        previous = q;
        row = entry.key;
      }
    }
    return result;
  }

  _Chart at(Offset p) {
    final child = inset;
    return child != null && child.area.contains(p) ? child : this;
  }

  final double Function(double)? rightValue;
  final _Axis xAxis, yAxis;
  Offset original(Offset p) {
    final v = value(p);
    return Offset(
        xAxis.original(marks.gap?.restore(v.dx) ?? v.dx), yAxis.original(v.dy));
  }

  final Rect area, view;
  final List<_Trace> traces;
  final ColorScheme colors;
  final Offset? selected;
  Offset pixel(Offset v) => Offset(
      area.left + (v.dx - view.left) / view.width * area.width,
      area.bottom - (v.dy - view.top) / view.height * area.height);
  Offset value(Offset p) => Offset(
      view.left + (p.dx - area.left) / area.width * view.width,
      view.top + (area.bottom - p.dy) / area.height * view.height);
  void text(Canvas canvas, String text, Offset offset) {
    final tp = TextPainter(
        text: TextSpan(
            text: text,
            style: TextStyle(fontFamily: Dim.font, fontFamilyFallback: Dim.fallback, fontSize: 11, color: colors.onSurface)),
        textDirection: TextDirection.ltr)
      ..layout();
    tp.paint(canvas, offset);
    tp.dispose();
  }

  @override
  void paint(Canvas canvas, Size size) {
    final pen = Paint()
      ..color = colors.outlineVariant
      ..style = PaintingStyle.stroke;
    if (zoomed) {
      canvas.drawRect(area, Paint()..color = colors.surface);
      canvas.drawRect(area, pen..color = colors.outline);
    }
    for (int i = 0; i <= 4; i++) {
      if (zoomed && i != 0 && i != 4) continue;
      final p = Offset(
          area.left + i * area.width / 4, area.bottom - i * area.height / 4);
      if (zoomed) {
        text(canvas, original(p).dy.toStringAsPrecision(4),
            Offset(area.left + 2, p.dy - (i == 0 ? 16 : 0)));
        text(canvas, original(p).dx.toStringAsPrecision(4),
            Offset(p.dx - 14, area.bottom + 1));
        continue;
      }
      if (marks.ticks["x"] == null && !blank(p)) {
        canvas.drawLine(Offset(p.dx, area.top), Offset(p.dx, area.bottom), pen);
        if (area.width > 340 || i.isEven)
          text(canvas, original(p).dx.toStringAsPrecision(4),
              Offset(p.dx - 20, area.bottom + 3));
      }
      if (marks.ticks['y'] == null) {
        canvas.drawLine(Offset(area.left, p.dy), Offset(area.right, p.dy), pen);
        text(
            canvas, original(p).dy.toStringAsPrecision(4), Offset(1, p.dy - 8));
      }
      if (rightValue != null && marks.ticks['y2'] == null)
        text(canvas, rightValue!(value(p).dy).toStringAsPrecision(4),
            Offset(area.right + 4, p.dy - 8));
    }
    if (!zoomed) {
      for (final key in ['x', 'y', 'y2']) {
        if (key == 'y2' && rightValue == null) continue;
        for (final num tick in marks.ticks[key] ?? const []) {
          final number = tick.toDouble();
          final label =
              number == number.truncateToDouble() && number.abs() < 1e12
                  ? number.toInt().toString()
                  : number.toString();
          if (key == 'x') {
            if (marks.gap?.hidden(xAxis.position(number)) == true) continue;
            final dx = pixel(Offset(marks.x(number), 0)).dx;
            if (dx < area.left - 1 || dx > area.right + 1) continue;
            canvas.drawLine(Offset(dx, area.top), Offset(dx, area.bottom), pen);
            text(canvas, label, Offset(dx - label.length * 3, area.bottom + 3));
          } else {
            final dy = pixel(Offset(0,
                    key == 'y' ? marks.y(number) : marks.rightPosition(number)))
                .dy;
            if (dy < area.top - 1 || dy > area.bottom + 1) continue;
            if (key == 'y')
              canvas.drawLine(
                  Offset(area.left, dy), Offset(area.right, dy), pen);
            text(
                canvas, label, Offset(key == 'y' ? 1 : area.right + 4, dy - 8));
          }
        }
      }
    }
    canvas.save();
    canvas.clipRect(area.inflate(1));
    if (!zoomed) drawMarks(canvas, true);
    final focus=Paint()..color=colors.primary.withValues(alpha:.27);
    final hi=rowBounds;
    final bins=<int>{};
    for (final trace in traces) {
      final path = Path();
      int? last;
      final stroke = _Stroke(path, area, trace.dash);
      final bar = Paint()
        ..color = trace.color
        ..strokeWidth = .9;
      for (final entry in trace.points.entries) {
        final p = pixel(entry.value);
        final row = rowPositions?[entry.key] ?? entry.key;
        if((highlight?.contains(entry.key)==true||
            hi!=null&&row>=hi.$1&&row<=hi.$2) && area.contains(p)){
          // Compress only the translucent paint. The chosen row indices
          // always come from the full, unsampled traces.
          final bin=(p.dx/3).floor()*1000000+(p.dy/3).floor();
          if (bins.add(bin))canvas.drawCircle(p,4,focus);
        }
        final error = trace.errors[entry.key];
        if (error != null) {
          final low = (entry.value.dy - error.$1) / view.height * area.height;
          final high = (entry.value.dy - error.$2) / view.height * area.height;
          canvas.drawLine(p.translate(0, low), p.translate(0, high), bar);
          for (final dy in [low, high])
            canvas.drawLine(p.translate(-3, dy), p.translate(3, dy), bar);
        }
        bool linked(int index) =>
            sheetLinked(trace.points, entry.key, index, marks.gap?.a);
        if (trace.markers || !linked(entry.key - 1) && !linked(entry.key + 1))
          drawSymbol(canvas, p, trace.marker, bar);
        if (last == null || !linked(last)) {
          stroke.move(p);
        } else {
          stroke.line(p);
        }
        last = entry.key;
      }
      canvas.drawPath(
          path,
          pen
            ..color = trace.color
            ..strokeWidth = trace.width);
    }
    if (selected != null)
      canvas.drawCircle(pixel(selected!), 4, Paint()..color = colors.error);
    if (!zoomed) {
      drawMarks(canvas, false);
      for (final m in marks.items) {
        if (m['kind'] == 'text') noteRect(m, canvas);
      }
    }
    canvas.restore();
    final child = inset;
    if (child != null) {
      child.paint(canvas, size);
      canvas.save();
      canvas.clipRect(child.area);
      noteRect(marks.inset!, canvas);
      canvas.restore();
    }
  }

  // Use the same geometry for picking and painting, including edge nudges.
  Rect? noteRect(Map m, [Canvas? canvas]) {
    final kind = m['kind'];
    String label = m['label'] ?? '';
    if (kind == 'arrow' && label.isEmpty) label = m['x'].toString();
    if (label.isEmpty || kind == 'break') return null;
    final x = marks.x(m['x']);
    var frame = area;
    var factor = .5;
    var top = false;
    late Offset p;
    if (kind == 'inset') {
      frame = inset!.area;
      p = frame.topCenter + const Offset(0, 2);
      top = true;
    } else if (kind == 'line' || kind == 'band') {
      final u = pixel(Offset(x, 0)).dx;
      if (u < area.left || u > area.right) return null;
      p = Offset(u, area.top + 2);
      top = true;
    } else {
      final y = m['side'] == 'right'
          ? marks.rightPosition((m['y'] as num).toDouble())
          : marks.y(m['y']);
      p = pixel(Offset(x, y));
      if (!area.inflate(.001).contains(p)) return null;
      if (kind == 'arrow') {
        final delta = arrowDelta(p);
        p += delta;
        factor = delta.dx < 0 ? 1 : 0;
      } else {
        factor =
            switch (m['anchor']) { 'left' => 0.0, 'right' => 1.0, _ => .5 };
      }
    }
    final tp = TextPainter(
        text: TextSpan(
            text: label,
            style: kind == 'text'
                ? TextStyle(fontFamily: Dim.font, fontFamilyFallback: Dim.fallback,
                    fontSize: (m['size'] ?? 9) * 96 / 72,
                    color: traceColors[m['color'] ?? 0])
                : TextStyle(fontFamily: Dim.font, fontFamilyFallback: Dim.fallback, fontSize: 11, color: colors.onSurface)),
        textDirection: TextDirection.ltr)
      ..layout();
    final origin = Offset(
        (p.dx - tp.width * factor)
            .clamp(frame.left, math.max(frame.left, frame.right - tp.width)),
        (p.dy - (top ? 0 : tp.height / 2))
            .clamp(frame.top, math.max(frame.top, frame.bottom - tp.height)));
    final rect = (origin & tp.size).inflate(2);
    if (canvas != null) {
      canvas.drawRect(rect, Paint()..color = colors.surface.withAlpha(230));
      tp.paint(canvas, origin);
    }
    tp.dispose();
    return rect;
  }

  int? hitMark(Offset p) {
    if (!area.contains(p)) return null;
    if (at(p) != this) {
      final m = marks.inset!;
      return noteRect(m)?.contains(p) == true ? marks.items.indexOf(m) : null;
    }
    for (int i = marks.items.length - 1; i >= 0; i--) {
      final m = marks.items[i];
      if (m['kind'] == 'text' && noteRect(m)?.contains(p) == true) return i;
    }
    for (int i = marks.items.length - 1; i >= 0; i--) {
      final m = marks.items[i];
      if (['line', 'band', 'arrow'].contains(m['kind']) &&
          noteRect(m)?.contains(p) == true) return i;
    }
    return null;
  }

  Offset arrowDelta(Offset p) => Offset(
      p.dx < area.center.dx ? 16 : -16, p.dy < area.center.dy ? 20 : -20);

  void drawMarks(Canvas canvas, bool background) {
    final pen = Paint()
      ..color = colors.tertiary
      ..strokeWidth = 1.2;
    for (final m in marks.items) {
      final x = pixel(Offset(marks.x(m['x']), 0)).dx;
      final kind = m['kind'];
      if (background) {
        if (kind == 'band') {
          final end = pixel(Offset(marks.x(m['end']), 0)).dx;
          canvas.drawRect(
              Rect.fromPoints(Offset(x, area.top), Offset(end, area.bottom)),
              Paint()..color = colors.tertiary.withAlpha(38));
        }
        if (kind == 'break') {
          final g = marks.gap!;
          final mid = pixel(Offset((g.a + g.end) * .5, 0)).dx;
          for (final dy in [area.top + 5, area.bottom - 5]) {
            for (final offset in [-3.0, 3.0]) {
              canvas.drawLine(Offset(mid + offset - 3, dy + 5),
                  Offset(mid + offset + 3, dy - 5), pen);
            }
          }
        }
        continue;
      }
      if (kind == 'line') {
        for (double y = area.top; y < area.bottom; y += 8)
          canvas.drawLine(Offset(x, y), Offset(x, y + 4), pen);
      }
      if (kind == 'line' || kind == 'band') noteRect(m, canvas);
      if (kind == 'arrow') {
        final p = pixel(Offset(marks.x(m['x']), marks.y(m['y'])));
        final delta = arrowDelta(p);
        canvas.drawLine(p, p + delta, pen);
        canvas.drawLine(p, p + Offset(delta.dx * .35, delta.dy * .1), pen);
        canvas.drawLine(p, p + Offset(delta.dx * .1, delta.dy * .35), pen);
        noteRect(m, canvas);
      }
    }
  }

  @override
  bool shouldRepaint(_Chart old) =>
      old.traces != traces ||
      old.marks != marks ||
      old.view != view ||
      old.area != area ||
      old.selected != selected ||
      old.highlight!=highlight || old.rowBounds!=rowBounds ||
      old.rowPositions != rowPositions ||
      old.selectedLeft != selectedLeft ||
      old.colors != colors;
}

class _Cross extends CustomPainter {
  _Cross(this.chart, this.cursor, this.selection);
  final _Chart chart;
  final Offset? cursor;
  final Rect? selection;
  @override
  void paint(Canvas canvas, Size size) {
    final p = cursor;
    if (p == null) return;
    final active = chart.at(p), area = active.area;
    if (!area.inflate(1).contains(p) || active.blank(p)) return;
    final pen = Paint()..color = chart.colors.outline;
    canvas.drawLine(Offset(p.dx, area.top), Offset(p.dx, area.bottom), pen);
    canvas.drawLine(Offset(area.left, p.dy), Offset(area.right, p.dy), pen);
    if (selection != null)
      canvas.drawRect(selection!, pen..style = PaintingStyle.stroke);
    final v = active.original(p);
    final prefix = active.traces.any((t) => t.yOffset != 0) ? '显示坐标 · ' : '';
    final extra = active.rightValue == null
        ? ''
        : '   右 Y ${active.rightValue!(active.value(p).dy).toStringAsPrecision(6)}';
    active.text(
        canvas,
        '${prefix}X ${v.dx.toStringAsPrecision(6)}   Y ${v.dy.toStringAsPrecision(6)}$extra',
        chart.area.topLeft);
  }

  @override
  bool shouldRepaint(_Cross old) => true;
}
