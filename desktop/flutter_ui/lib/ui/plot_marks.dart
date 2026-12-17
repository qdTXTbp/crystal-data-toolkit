part of 'sheet_plot.dart';

const _markNames = {
  'text': '文字',
  'line': '参考线',
  'band': '阴影区域',
  'arrow': '箭头',
  'inset': '局部放大',
  'break': 'X 断轴'
};
const _fields = {
  'text': ['x', 'y'],
  'line': ['x'],
  'band': ['x', 'end'],
  'arrow': ['x', 'y'],
  'inset': ['x', 'end', 'y', 'top'],
  'break': ['x', 'end']
};

class PlotMarksDialog extends StatefulWidget {
  const PlotMarksDialog(
      {super.key,
      required this.initial,
      required this.defaults,
      this.editing,
      this.hasRight = false,
      this.validateText});
  final int? editing;
  final bool hasRight;
  final String? Function(Map)? validateText;
  final List initial;
  final Map<String, String> defaults;
  @override
  State<PlotMarksDialog> createState() => _PlotMarksDialogState();
}

class _PlotMarksDialogState extends State<PlotMarksDialog> {
  late final marks = [
    for (final m in widget.initial) Map<String, dynamic>.from(m)
  ];
  String kind = 'line', corner = 'tr', error = '';
  int? index;
  String side = 'left', anchor = 'center';
  int size = 9, color = 0;
  bool get direct =>
      widget.editing != null || widget.defaults['kind'] == 'text';
  final fields = {
    for (final k in ['x', 'end', 'y', 'top', 'label'])
      k: TextEditingController()
  };
  @override
  void initState() {
    super.initState();
    load(widget.editing);
  }

  @override
  void dispose() {
    for (final c in fields.values) c.dispose();
    super.dispose();
  }

  void load(int? i) {
    index = i;
    error = '';
    final entry = i == null ? widget.defaults : marks[i];
    kind = entry['kind'] ?? 'line';
    corner = entry['corner'] ?? 'tr';
    side = entry['side'] ?? 'left';
    anchor = entry['anchor'] ?? 'center';
    size = entry['size'] ?? 9;
    color = entry['color'] ?? 0;
    fields.forEach((k, c) => c.text = entry[k]?.toString() ?? '');
  }

  void add() {
    if (index == null && marks.length >= 12) {
      error = '每张图最多 12 个标注。';
      return;
    }
    if (['inset', 'break'].contains(kind) &&
        marks.indexed.any((e) => e.$1 != index && e.$2['kind'] == kind)) {
      error = '每张图只能有一个${_markNames[kind]}。';
      return;
    }
    final mark = <String, dynamic>{
      'kind': kind,
      if (kind == 'inset') 'corner': corner,
      if (kind != 'break') 'label': fields['label']!.text.trim()
    };
    if (kind == 'text') {
      final label = mark['label'] as String;
      if (label.isEmpty ||
          label.runes.length > 40 ||
          RegExp(r'[\p{C}\p{Z}]', unicode: true)
              .hasMatch(label.replaceAll(' ', ''))) {
        error = '请填写 1–40 个可打印的单行字符。';
        return;
      }
      if (side == 'right' && !widget.hasRight) {
        error = '请指定右 Y 曲线或改用左 Y 轴。';
        return;
      }
      mark.addAll(
          {'side': side, 'anchor': anchor, 'size': size, 'color': color});
    }
    for (final k in _fields[kind]!) {
      final v = double.tryParse(fields[k]!.text.trim());
      if (v == null || !v.isFinite || v.abs() > 1e300) {
        error = '请输入有效坐标。';
        return;
      }
      mark[k] = v;
    }
    if (mark.containsKey('end') && mark['x'] >= mark['end'] ||
        mark.containsKey('top') && mark['y'] >= mark['top']) {
      error = '区间按原始数值从小到大填写。';
      return;
    }
    if (kind == 'text') {
      error = widget.validateText?.call(mark) ?? '';
      if (error.isNotEmpty) return;
    }
    if (index == null) {
      marks.add(mark);
    } else {
      marks[index!] = mark;
    }
    if (!direct) load(null);
  }

  void apply() {
    setState(() {
      error = '';
      add();
    });
    if (error.isEmpty) Navigator.pop(context, marks);
  }

  Widget styleControls() {
    return Wrap(
        spacing: 14,
        crossAxisAlignment: WrapCrossAlignment.center,
        children: [
          DropdownButton<String>(
              key: const ValueKey('mark-side'),
              value: side,
              items: [
                const DropdownMenuItem(value: 'left', child: Text('左 Y 轴')),
                if (widget.hasRight || side == 'right')
                  const DropdownMenuItem(value: 'right', child: Text('右 Y 轴')),
              ],
              onChanged: (v) => setState(() {
                    final y = fields['y']!;
                    final defaults = widget.defaults;
                    if (index == null &&
                        defaults['rightY'] != null &&
                        y.text == defaults[side == 'right' ? 'rightY' : 'y']) {
                      y.text = defaults[v == 'right' ? 'rightY' : 'y']!;
                    }
                    side = v!;
                    error = '';
                  })),
          DropdownButton<String>(
              value: anchor,
              items: [
                for (final e in const {
                  'left': '左对齐',
                  'center': '居中',
                  'right': '右对齐'
                }.entries)
                  DropdownMenuItem(value: e.key, child: Text(e.value))
              ],
              onChanged: (v) => setState(() => anchor = v!)),
          DropdownButton<int>(
              value: size,
              items: [
                for (int i = 6; i <= 18; i++)
                  DropdownMenuItem(value: i, child: Text('$i pt'))
              ],
              onChanged: (v) => setState(() => size = v!)),
          for (final (i, ink) in traceColors.indexed)
            IconButton(
                tooltip: '文字颜色 ${i + 1}',
                isSelected: color == i,
                icon: Icon(
                    color == i ? Icons.check_circle : Icons.circle_outlined,
                    color: ink),
                onPressed: () => setState(() => color = i)),
        ]);
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
          title: Text(direct ? (index == null ? '添加文字' : '编辑标注') : '标注与局部放大'),
          content: SizedBox(
              width: 560,
              child: SingleChildScrollView(
                  child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      mainAxisSize: MainAxisSize.min,
                      children: [
                    if (direct)
                      Text(kind == 'text'
                          ? '使用主图原始坐标。文字靠近边界时自动移入图框。'
                          : '${_markNames[kind]} · 请填写原始坐标，箭头与放大图使用左 Y 轴。')
                    else ...[
                      const Text('填写原始坐标。箭头和放大图使用左 Y 轴。断轴仅隐藏开区间，保留原始数据。'),
                      for (final (i, m) in marks.indexed)
                        ListTile(
                            dense: true,
                            selected: index == i,
                            onTap: () => setState(() => load(i)),
                            title: Text(
                                '${_markNames[m['kind']]}  ${m['label'] ?? ''}'),
                            subtitle: Text([
                              for (final k in _fields[m['kind']]!) m[k]
                            ].join(' · ')),
                            trailing: IconButton(
                                tooltip: '删除标注',
                                icon: const Icon(Icons.delete_outline),
                                onPressed: () => setState(() {
                                      marks.removeAt(i);
                                      load(null);
                                    }))),
                      const Divider(),
                      Wrap(spacing: 5, children: [
                        for (final entry in _markNames.entries)
                          ChoiceChip(
                              label: Text(entry.value),
                              selected: kind == entry.key,
                              onSelected: (_) => setState(() {
                                    kind = entry.key;
                                    error = '';
                                  }))
                      ]),
                    ],
                    if (kind == 'text') styleControls(),
                    Wrap(spacing: 8, children: [
                      for (final k in _fields[kind]!)
                        SizedBox(
                            width: 125,
                            child: TextField(
                                key: ValueKey('mark-$k'),
                                controller: fields[k],
                                decoration: InputDecoration(
                                    labelText: k == 'y' &&
                                            kind == 'text' &&
                                            side == 'right'
                                        ? '右 Y'
                                        : const {
                                            'x': 'X',
                                            'end': 'X 终点',
                                            'y': '左 Y',
                                            'top': '左 Y 上限'
                                          }[k]))),
                      if (kind == 'inset')
                        DropdownButton<String>(
                            value: corner,
                            items: [
                              for (final e in const {
                                'tl': '左上',
                                'tr': '右上',
                                'bl': '左下',
                                'br': '右下'
                              }.entries)
                                DropdownMenuItem(
                                    value: e.key, child: Text(e.value))
                            ],
                            onChanged: (v) => setState(() => corner = v!))
                    ]),
                    if (kind != 'break')
                      TextField(
                          key: const ValueKey('mark-label'),
                          autofocus: direct,
                          controller: fields['label'],
                          onChanged: kind == 'text'
                              ? (v) => setState(() {
                                    error = '';
                                  })
                              : null,
                          onSubmitted: direct ? (_) => apply() : null,
                          maxLength: 40,
                          decoration: InputDecoration(
                              labelText:
                                  kind == 'text' ? '标注文字（必填）' : '文字（可选）')),
                    if (error.isNotEmpty)
                      Text(error,
                          style: TextStyle(
                              color: Theme.of(context).colorScheme.error)),
                    if (!direct)
                      Row(children: [
                        FilledButton.tonal(
                            onPressed: () => setState(add),
                            child: Text(index == null ? '加入列表' : '更新标注')),
                        if (index != null)
                          TextButton(
                              onPressed: () => setState(() => load(null)),
                              child: const Text('取消编辑'))
                      ])
                  ]))),
          actions: [
            if (direct && index != null)
              TextButton(
                  onPressed: () =>
                      Navigator.pop(context, marks..removeAt(index!)),
                  child: const Text('删除标注')),
            TextButton(
                onPressed: () => Navigator.pop(context),
                child: const Text('取消')),
            if (direct ||
                kind == 'text' &&
                    (index != null || fields['label']!.text.isNotEmpty))
              FilledButton(
                  onPressed: apply,
                  child: Text(kind == 'text' ? '应用文字' : '应用修改'))
            else
              FilledButton(
                  onPressed: index == null
                      ? () => Navigator.pop(context, marks)
                      : null,
                  child: Text('应用列表（${marks.length}）'))
          ]);
}

class _Gap {
  _Gap(this.a, this.b, double lo, double hi)
      : end = a + ((a - lo) + (hi - b)) * .06;
  final double a, b, end;
  double project(double x) => x <= a ? x : end + (x - b);
  double restore(double x) => x <= a ? x : b + (x - end);
  bool hidden(double x) => x > a && x < b;
  bool blank(double x) => x > a && x < end;
  bool crosses(double x, double y) => (x <= a) != (y <= a);
}

class _Marks {
  _Marks(this.items, this.xAxis, this.yAxis, this.left, this.rightAxis);
  final List items;
  Map ticks = const {};
  late double Function(double) rightPosition;
  final _Axis xAxis, yAxis, rightAxis;
  final noteRanges = {'left': _Extent(), 'right': _Extent()};
  late double xMin, xMax;
  final arrowRanges = <_Extent>[];

  // Reuse the same bounds for interactive movement and loaded drafts.
  String? validatePosition(Map m) {
    if (m['kind'] == 'text') return validateText(m);
    if (xAxis.log && m['x'] <= 0 || yAxis.log && m['y'] != null && m['y'] <= 0)
      return '对数轴标注必须为正。';
    final a = xAxis.position((m['x'] as num).toDouble()),
        b = xAxis.position(((m['end'] ?? m['x']) as num).toDouble());
    if (math.min(a, b) < xMin || math.max(a, b) > xMax) return '标注横坐标超出有效数据范围。';
    if (gap != null && math.min(a, b) < gap!.b && math.max(a, b) > gap!.a)
      return '标注不能落入或跨越断轴隐藏区间。';
    if (m['kind'] == 'arrow') {
      final v = y(m['y']);
      if (!arrowRanges.any((r) => r.lo <= v && v <= r.hi))
        return '箭头超出可见的左 Y 轴数据范围。';
    }
    return null;
  }

  String? validateText(Map m) {
    final right = m['side'] == 'right';
    final axis = right ? rightAxis : yAxis;
    final range = noteRanges[right ? 'right' : 'left']!;
    if (!range.lo.isFinite) return '文字标注需要对应的 Y 轴曲线。';
    if (xAxis.log && m['x'] <= 0 || axis.log && m['y'] <= 0)
      return '对数轴标注必须为正。';
    final u = xAxis.position((m['x'] as num).toDouble());
    if (u < xMin || u > xMax) return '标注横坐标超出有效数据范围。';
    if (gap?.hidden(u) == true) return '标注不能落入断轴隐藏区间。';
    final v = axis.position((m['y'] as num).toDouble());
    if (v < range.lo || v > range.hi)
      return right ? '文字标注超出可见的右 Y 轴数据范围。' : '文字标注超出可见的左 Y 轴数据范围。';
    return null;
  }

  final List<int> left;
  _Gap? gap;
  Map? inset;
  double x(num raw) {
    final p = xAxis.position(raw.toDouble());
    return gap?.project(p) ?? p;
  }

  double y(num raw) => yAxis.position(raw.toDouble());
  String? prepare(double lo, double hi, List<_Trace> traces, List? bounds) {
    final cut = items.where((m) => m['kind'] == 'break').firstOrNull;
    if (cut != null) {
      if (xAxis.log && cut['x'] <= 0) return '断轴范围必须为正。';
      final a = x(cut['x']), b = x(cut['end']);
      final s = bounds == null ? lo : x(bounds.first),
          t = bounds == null ? hi : x(bounds.last);
      gap =
          _Gap(math.min(a, b), math.max(a, b), math.min(s, t), math.max(s, t));
      if (gap!.a <= lo || gap!.b >= hi || gap!.a >= gap!.end)
        return '断轴两侧均需保留有效范围。';
    }
    xMin = lo;
    xMax = hi;
    for (final trace in traces) {
      final range = _Extent();
      for (final p in trace.points.values) {
        if (gap?.hidden(p.dx) != true) range.include(p.dy, p.dy);
      }
      final isLeft = left.contains(trace.column);
      if (isLeft) arrowRanges.add(range);
      if (range.lo.isFinite)
        noteRanges[isLeft ? 'left' : 'right']!.include(range.lo, range.hi);
    }
    for (final m in items) {
      if (m['kind'] == 'break') continue;
      final problem = validatePosition(m);
      if (problem != null) return problem;
      if (m['kind'] == 'inset') {
        final a = xAxis.position((m['x'] as num).toDouble()),
            b = xAxis.position((m['end'] as num).toDouble());
        inset = m;
        final c = y(m['y']), d = y(m['top']);
        if (!traces.where((t) => left.contains(t.column)).any((t) {
          double? first;
          for (final p in t.points.values) {
            if (p.dx >= math.min(a, b) &&
                p.dx <= math.max(a, b) &&
                p.dy >= math.min(c, d) &&
                p.dy <= math.max(c, d)) {
              first ??= p.dx;
              if (p.dx != first) return true;
            }
          }
          return false;
        })) return '放大图中至少需一条左轴曲线具有两个不同的有效横坐标。';
      }
    }
    if (gap != null) {
      for (final trace in traces) {
        trace.points.removeWhere((i, p) => gap!.hidden(p.dx));
        if (trace.points.isEmpty) return '断轴导致整条曲线不可见，请缩小区间。';
        trace.points.updateAll((i, p) => Offset(gap!.project(p.dx), p.dy));
      }
    }
    return null;
  }
}

void drawSymbol(Canvas canvas, Offset p, String marker, Paint paint) {
  switch (marker) {
    case 'square':
      canvas.drawRect(Rect.fromCenter(center: p, width: 4, height: 4), paint);
    case 'triangle':
      canvas.drawPath(
          Path()
            ..moveTo(p.dx, p.dy - 3)
            ..lineTo(p.dx - 3, p.dy + 2)
            ..lineTo(p.dx + 3, p.dy + 2)
            ..close(),
          paint);
    case 'diamond':
      canvas.drawPath(
          Path()
            ..moveTo(p.dx, p.dy - 3)
            ..lineTo(p.dx + 3, p.dy)
            ..lineTo(p.dx, p.dy + 3)
            ..lineTo(p.dx - 3, p.dy)
            ..close(),
          paint);
    case 'cross':
      canvas.drawLine(p - const Offset(2, 2), p + const Offset(2, 2), paint);
      canvas.drawLine(p - const Offset(2, -2), p + const Offset(2, -2), paint);
    default:
      canvas.drawCircle(p, 2, paint);
  }
}

// Clip before generating dashes. A zoomed-out-of-view segment can span
// millions of pixels, but only its visible part needs path commands.
class _Stroke {
  _Stroke(this.path, this.area, String dash)
      : pattern = const <String, List<double>>{
          'dash': [7, 4],
          'dot': [1.5, 3],
          'dashdot': [7, 3, 1.5, 3]
        }[dash];
  final Path path;
  final Rect area;
  final List<double>? pattern;
  late Offset previous;
  double phase = 0;

  void move(Offset p) {
    previous = p;
    phase = 0;
    path.moveTo(p.dx, p.dy);
  }

  void line(Offset end) {
    final steps = pattern;
    if (steps == null) {
      path.lineTo(end.dx, end.dy);
      return;
    }
    final start = previous;
    previous = end;
    final d = end - start;
    final length = d.distance;
    if (!length.isFinite || length == 0) return;
    final period = steps.reduce((a, b) => a + b);
    final initial = phase;
    phase = (phase + length) % period;
    double lo = 0, hi = 1;
    bool clip(double pos, double shift, double min, double max) {
      if (shift == 0) return pos >= min && pos <= max;
      final a = (min - pos) / shift, b = (max - pos) / shift;
      lo = math.max(lo, math.min(a, b));
      hi = math.min(hi, math.max(a, b));
      return hi > lo;
    }

    if (!clip(start.dx, d.dx, area.left, area.right) ||
        !clip(start.dy, d.dy, area.top, area.bottom)) return;
    final origin = start + d * lo;
    final visible = (hi - lo) * length;
    final unit = d / length;
    var skip = (initial + lo * length) % period;
    int i = 0;
    while (i < steps.length - 1 && skip >= steps[i]) {
      skip -= steps[i++];
    }
    double pos = 0;
    path.moveTo(origin.dx, origin.dy);
    while (pos < visible) {
      pos = math.min(visible, pos + steps[i] - skip);
      skip = 0;
      final q = origin + unit * pos;
      if (i.isEven) {
        path.lineTo(q.dx, q.dy);
      } else {
        path.moveTo(q.dx, q.dy);
      }
      i = (i + 1) % steps.length;
    }
  }
}
