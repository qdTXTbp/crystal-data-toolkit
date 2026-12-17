part of 'sheet_plot.dart';

// Keep the source immutable while the pointer moves. Project the original
// anchors, not the pointer position: labels may be clamped to an edge.
class _MarkDrag {
  _MarkDrag(this.chart, this.down, this.index, [this.edge]);
  final _Chart chart;
  final Offset down;
  final int index;
  final String? edge;
  Map get original => chart.marks.items[index];
  _Marks? preview;
  String error = '';
  String get description {
    if (error.isNotEmpty) return error;
    final m = preview?.items[index] ?? original;
    if (m['kind'] == 'inset') return '局部放大图 · 拖到目标角落后松开';
    String coordinate(String key) => (m[key] as num).toStringAsPrecision(7);
    return [
      _markNames[m['kind']]!,
      'X ${coordinate("x")}',
      if (m.containsKey('end')) '至 ${coordinate("end")}',
      if (m.containsKey('y'))
        '${m["side"] == "right" ? "右 Y" : "Y"} ${coordinate("y")}'
    ].join(' · ');
  }

  static _MarkDrag? hit(_Chart chart, Offset p) {
    final items = chart.marks.items;
    if (!chart.area.inflate(1).contains(p)) return null;
    if (chart.at(p) != chart)
      return _MarkDrag(chart, p, items.indexOf(chart.marks.inset));
    final label = chart.hitMark(p);
    if (label != null) return _MarkDrag(chart, p, label);
    int? inside;
    double x(num value) => chart.pixel(Offset(chart.marks.x(value), 0)).dx;
    for (int i = items.length - 1; i >= 0; i--) {
      final m = items[i];
      if (m['kind'] == 'arrow') {
        final tip =
            chart.pixel(Offset(chart.marks.x(m['x']), chart.marks.y(m['y'])));
        if ((p - tip).distance <= 8) return _MarkDrag(chart, p, i);
      }
      if (m['kind'] == 'line' && (x(m['x']) - p.dx).abs() <= 6)
        return _MarkDrag(chart, p, i);
      if (m['kind'] == 'band') {
        final a = x(m['x']) - p.dx, b = x(m['end']) - p.dx;
        if (math.min(a.abs(), b.abs()) <= 6)
          return _MarkDrag(chart, p, i, a.abs() < b.abs() ? 'x' : 'end');
        if (a * b < 0) inside ??= i;
      }
    }
    return inside == null ? null : _MarkDrag(chart, p, inside);
  }

  void move(Offset p, Map column) {
    preview = null;
    error = '';
    try {
      final marks = chart.marks;
      final item = Map<String, dynamic>.from(original);
      if (!chart.area.inflate(.001).contains(p))
        throw const FormatException('已超出绘图区，松开将取消。');
      if (item['kind'] == 'inset') {
        final center = chart.area.center;
        item['corner'] =
            '${p.dy < center.dy ? "t" : "b"}${p.dx < center.dx ? "l" : "r"}';
      } else {
        if (chart.at(p) != chart) throw const FormatException('标注不能投放到局部放大图内。');
        final delta = p - down;
        if (delta.dx != 0) {
          for (final key in ['x', 'end']) {
            if (!item.containsKey(key) || edge != null && edge != key) continue;
            final x = marks.x(original[key]) +
                delta.dx / chart.area.width * chart.view.width;
            if (marks.gap?.blank(x) == true)
              throw const FormatException('标注不能落入断轴隐藏区间。');
            item[key] = chart.xAxis.original(marks.gap?.restore(x) ?? x);
          }
        }
        if (item['end'] != null && item['x'] >= item['end'])
          throw const FormatException('阴影区域边界不能交叉或重合。');
        if (item['y'] != null && delta.dy != 0) {
          final right = item['side'] == 'right';
          final y = right
              ? marks.rightPosition((original['y'] as num).toDouble())
              : marks.y(original['y']);
          final value = y - delta.dy / chart.area.height * chart.view.height;
          item['y'] =
              right ? chart.rightValue!(value) : chart.yAxis.original(value);
        }
        for (final key in ['x', 'end', 'y']) {
          final v = item[key] as num?;
          if (v != null && (!v.isFinite || v.abs() > 1e300))
            throw const FormatException('标注坐标超出有限范围。');
        }
        final issue = marks.validatePosition(item) ??
            frameIssue(column['limits'] ?? {}, column['axes'] ?? {}, [item], {},
                chart.rightValue != null);
        if (issue != null) throw FormatException(issue);
      }
      if (item.entries.every((entry) => original[entry.key] == entry.value))
        return;
      final next = List.of(marks.items)..[index] = item;
      preview =
          _Marks(next, marks.xAxis, marks.yAxis, marks.left, marks.rightAxis)
            ..inset = item['kind'] == 'inset' ? item : marks.inset
            ..gap = marks.gap
            ..ticks = marks.ticks
            ..rightPosition = marks.rightPosition;
    } on FormatException catch (e) {
      error = e.message;
    }
  }
}
