import 'dart:math' as math;
import 'package:flutter/gestures.dart' show DragStartBehavior;
import 'package:flutter/material.dart';

import 'peak_review.dart';
import 'drag_guard.dart';

typedef SeedRow = Map<String, dynamic>;

/// An isolated local edit. Moving a seed replaces its centre only. No fit is
/// requested until the outer dialog is explicitly submitted.
class FitSeedEditor extends StatefulWidget {
  const FitSeedEditor({
    super.key,
    required this.source,
    required this.initial,
    required this.limit,
    required this.shareWidth,
    required this.noBackground,
  });

  final Map source;
  final List<SeedRow> initial;
  final int limit;
  final bool shareWidth, noBackground;

  @override
  State<FitSeedEditor> createState() => _FitSeedEditorState();
}

class _FitSeedEditorState extends State<FitSeedEditor> {
  late final Map series = widget.source['series'].single;
  late final xs = (series['x'] as List).cast<num>();
  late final ys = (series['y'] as List).cast<num>();
  late final minY = ys.reduce(math.min);
  late final maxY = ys.reduce(math.max);
  late List<SeedRow> rows = [
    for (final r in widget.initial) {...r}
  ];
  final history = <List<SeedRow>>[];
  final redo = <List<SeedRow>>[];
  final guard = DragGuard();
  @override
  void dispose() {
    guard.end();
    super.dispose();
  }

  void rewind(bool back) {
    final src = back ? history : redo, dst = back ? redo : history;
    if (src.isEmpty || guard.active) return;
    setState(() {
      dst.add(rows);
      rows = src.removeLast();
      active = sample = null;
      warning = null;
    });
  }
  int? active, drag, sample;
  String? warning;
  bool get linked => rows.any((r) => r['area_ratio'] != null);

  void commit(List<SeedRow> draft, int? selected) {
    if (history.length == 32) history.removeAt(0);
    history.add(rows);
    redo.clear();
    rows = draft;
    active = selected;
    warning = null;
  }

  int nearest(double x) {
    var low = 0, high = xs.length - 1;
    while (low < high) {
      final mid = (low + high) ~/ 2;
      if (xs[mid] < x) {
        low = mid + 1;
      } else {
        high = mid;
      }
    }
    return low > 0 && x - xs[low - 1] <= xs[low] - x ? low - 1 : low;
  }

  String? problem(int? index, num center) {
    if (index != null) {
      final row = rows[index];
      if (row['fixed'] == true) return '峰位已固定。请先在参数表中取消固定。';
      final bounds = row['bounds']?['center'];
      if (bounds != null && (center < bounds[0] || center > bounds[1])) {
        return '峰位须在约束范围 ${bounds[0]}–${bounds[1]} 内。';
      }
    } else if (rows.length >= widget.limit) {
      return '已达最大峰数。请先删除初始峰或在参数表中提高上限。';
    }
    for (final (i, row) in rows.indexed) {
      if (i != index && row['center'] == center) return '该采样点已有初始峰。';
    }
    if (linked) {
      final ref = rows.reduce((a, b) => a['center'] < b['center'] ? a : b);
      if ((index == null || rows[index] != ref) && center < ref['center'] ||
          index != null &&
              rows[index] == ref &&
              rows.any((r) => r != ref && r['center'] < center)) {
        return '不能改变面积比的基准峰。请先在参数表中解除面积比。';
      }
    }
    return null;
  }

  void add(int at) {
    sample = at;
    warning = problem(null, xs[at]);
    if (warning != null) return;
    final height = ys[at] - (widget.noBackground ? 0 : minY);
    if (height <= 0 || !height.isFinite) {
      warning = '此处估算峰高不为正。请选择峰顶附近，或在参数表手动添加。';
      return;
    }
    final width = widget.shareWidth && rows.isNotEmpty
        ? rows.first['fwhm']
        : (xs.last - xs.first) / 10;
    commit([
      ...rows,
      {'center': xs[at], 'height': height, 'fwhm': width, 'fixed': false}
    ], rows.length);
  }

  void delete() {
    final index = active!;
    final row = rows[index];
    if (row['fixed'] == true) {
      warning = '峰位已固定。请先在参数表中取消固定。';
      return;
    }
    if (linked && !rows.any((r) => r['center'] < row['center'])) {
      warning = '不能删除面积基准峰。请先在参数表中解除面积比。';
      return;
    }
    commit([...rows]..removeAt(index), null);
    sample = null;
  }

  void finish() {
    final i = drag;
    drag = null;
    if (i == null || sample == null || warning != null) return;
    final target = xs[sample!];
    if (rows[i]['center'] == target) return;
    commit([...rows]..[i] = {...rows[i], 'center': target}, i);
  }

  Widget plot(BuildContext context, BoxConstraints box) {
    const left = FitSourcePlot.left,
        top = FitSourcePlot.top,
        bottom = FitSourcePlot.bottom;
    final w = box.maxWidth - left - FitSourcePlot.right;
    if (w < 50) return const Text('请加宽窗口。');
    final colors = Theme.of(context).colorScheme;
    double px(num x) => left + (x - xs.first) / (xs.last - xs.first) * w;
    int hit(double dx) =>
        nearest(xs.first + (dx - left) / w * (xs.last - xs.first));
    bool inside(Offset p) =>
        p.dx >= left && p.dx <= left + w && p.dy >= top && p.dy <= bottom;
    int? marker(Offset p) {
      if (p.dy < 0 || p.dy > bottom) return null;
      int? best;
      double gap = 11;
      for (final (i, row) in rows.indexed) {
        final distance = (px(row['center']) - p.dx).abs();
        if (distance < gap || distance == gap && i == active) {
          gap = distance;
          best = i;
        }
      }
      return best;
    }

    void track(Offset position) {
      if (drag == null) return;
      sample = hit(position.dx);
      warning = problem(drag, xs[sample!]);
    }

    final dots = <Widget>[];
    for (final (i, row) in rows.indexed) {
      final pos =
          i == drag && sample != null ? xs[sample!] : row['center'] as num;
      final x = px(pos).clamp(left, left + w).toDouble();
      final color = i == drag && warning != null
          ? colors.error
          : i == active
              ? colors.primary
              : colors.onSurfaceVariant;
      final viewY = ys[nearest(pos.toDouble())];
      final y = maxY == minY
          ? (top + bottom) / 2
          : bottom - (viewY - minY) / (maxY - minY) * (bottom - top);
      dots.addAll([
        Positioned(
            left: x - 0.75,
            top: top,
            bottom: 204 - bottom,
            child: ColoredBox(color: color, child: const SizedBox(width: 1.5))),
        Positioned(
            left: x - 5,
            top: y - 5,
            child: DecoratedBox(
                decoration: BoxDecoration(
                    shape: BoxShape.circle,
                    color: color,
                    border: Border.all(color: colors.surface)),
                child: const SizedBox.square(dimension: 10))),
        Positioned(
            left: x - 10,
            top: top + 22 * (i % 3).toDouble(),
            child: CircleAvatar(
                radius: 10,
                backgroundColor: color,
                foregroundColor: colors.surface,
                child: Text('${i + 1}', style: const TextStyle(fontSize: 11)))),
      ]);
    }
    return MouseRegion(
        cursor: SystemMouseCursors.precise,
        onHover: (e) {
          final next = inside(e.localPosition) ? hit(e.localPosition.dx) : null;
          if (drag == null && sample != next) setState(() => sample = next);
        },
        child: GestureDetector(
          key: const Key('seed-plot'),
          behavior: HitTestBehavior.opaque,
          dragStartBehavior: DragStartBehavior.down,
          onTapUp: (d) => setState(() {
            final i = marker(d.localPosition);
            if (i != null) {
              active = i;
              sample = nearest(rows[i]['center'].toDouble());
              warning = null;
            } else if (inside(d.localPosition)) {
              add(hit(d.localPosition.dx));
            }
          }),
          onHorizontalDragStart: (d) {
            final previous = (active,sample,warning);
            guard.begin(context, () => setState(() {
              drag = null;
              active = previous.$1;
              sample = previous.$2;
              warning = previous.$3;
            }));
            setState(() {
              drag = marker(d.localPosition);
              if (drag != null) active = drag;
              warning = drag == null ? '请从带编号的竖线开始拖动。' : null;
            });
          },
          onHorizontalDragUpdate: (d) {
            if (guard.active) setState(() => track(d.localPosition));
          },
          onHorizontalDragCancel: guard.cancel,
          onHorizontalDragEnd: (_) {
            if (!guard.active) return;
            guard.end();
            setState(finish);
          },
          child: IgnorePointer(
              child: Stack(children: [
            FitSourcePlot(
                source: widget.source, window: null, select: (_, __) {}),
            ...dots
          ])),
        ));
  }

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    return EditHistoryKeys(onHistory: rewind, child: AlertDialog(
      title: Text('图上选峰 · ${rows.length} / ${widget.limit}'),
      content: SizedBox(
          width: 740,
          child: SingleChildScrollView(
              child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  mainAxisSize: MainAxisSize.min,
                  children: [
                Text(
                    '${series['label']} · 区间内全部 ${xs.length} 点 · 点击曲线附近添加，拖动编号竖线移动峰位。'),
                LayoutBuilder(builder: plot),
                Text(
                    sample == null
                        ? '移动指针读取采样坐标'
                        : 'X  ${xs[sample!]}     Y  ${ys[sample!]}',
                    key: const Key('seed-readout')),
                Wrap(spacing: 8, children: [
                  for (final (i, row) in rows.indexed)
                    ChoiceChip(
                        key: ValueKey('seed-$i'),
                        selected: active == i,
                        avatar: row['fixed'] == true
                            ? const Icon(Icons.lock_outline, size: 16)
                            : null,
                        label: Text('${i + 1} · ${row['center']}'),
                        onSelected: (_) => setState(() {
                              active = i;
                              warning = null;
                              sample = nearest(row['center'].toDouble());
                            })),
                ]),
                if (warning != null)
                  Text(warning!, style: TextStyle(color: colors.error)),
                if (rows.isEmpty) const Text('不选峰时将使用自动寻峰。'),
                Text(
                    '峰位吸附到采样点。新增峰高取${widget.noBackground ? "当前位置的强度" : "当前位置强度减去区间最低强度"}，初始半高全宽取采样跨度的 1/10 或沿用共享值。拖动只改峰位，请在参数表复核。',
                    style: Theme.of(context).textTheme.bodySmall),
              ]))),
      actions: [
        TextButton.icon(
            onPressed: history.isEmpty ? null : () => rewind(true),
            icon: const Icon(Icons.undo),
            label: const Text('撤销选峰')),
        TextButton.icon(
            onPressed: active == null ? null : () => setState(delete),
            icon: const Icon(Icons.delete_outline),
            label: const Text('删除所选峰')),
        TextButton(
            onPressed: () => Navigator.pop(context), child: const Text('放弃修改')),
        FilledButton(
            onPressed: () => Navigator.pop(context, rows),
            child: const Text('应用初始峰')),
      ],
    ));
  }
}

Future<List<SeedRow>?> editFitSeeds(
  BuildContext context, {
  required Future<Map> Function() fetch,
  required List<SeedRow> initial,
  required int limit,
  required bool shareWidth,
  required bool noBackground,
}) {
  final request = fetch();
  return showDialog<List<SeedRow>>(
      context: context,
      builder: (ctx) => FutureBuilder<Map>(
          future: request,
          builder: (context, state) {
            if (!state.hasData) {
              return AlertDialog(
                  title: const Text('图上选峰'),
                  content: state.hasError
                      ? Text(state.error.toString())
                      : const LinearProgressIndicator(),
                  actions: [
                    TextButton(
                        onPressed: () => Navigator.pop(ctx),
                        child: const Text('返回参数表'))
                  ]);
            }
            return FitSeedEditor(
                source: state.requireData,
                initial: initial,
                limit: limit,
                shareWidth: shareWidth,
                noBackground: noBackground);
          }));
}
