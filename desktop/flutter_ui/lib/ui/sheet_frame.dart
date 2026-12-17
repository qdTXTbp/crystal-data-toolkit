import 'package:flutter/material.dart';

const frameNames = {'x': 'X', 'y': 'Y', 'y2': '右 Y'};

bool sheetLinked(
    Map<int, Offset> points, int index, int neighbor, double? edge) {
  final a = points[index], b = points[neighbor];
  return a != null &&
      b != null &&
      (neighbor - index).abs() == 1 &&
      (edge == null || (a.dx <= edge) == (b.dx <= edge));
}

/// Both typed and captured endpoints are physical values in ascending order.
String? frameIssue(Map limits, Map axes, List marks, Map ticks, bool right) {
  if (!right && limits.containsKey('y2')) return '请清除右 Y 出图范围，或设置右 Y 列。';
  final gap = marks.where((m) => m['kind'] == 'break').firstOrNull;
  for (final entry in limits.entries) {
    final k = entry.key, bounds = entry.value;
    if (bounds is! List ||
        bounds.length != 2 ||
        bounds.any((v) => v is! num || !v.isFinite || v.abs() > 1e300) ||
        bounds.first >= bounds.last ||
        axes['${k}Log'] == true && bounds.first <= 0) {
      return '${frameNames[k]} 需填写两个递增的有限数，对数轴须为正。';
    }
    final lo = bounds.first, hi = bounds.last;
    if (k == 'x' && gap != null && !(lo < gap['x'] && hi > gap['end'])) {
      return '固定范围须保留断轴两侧，请调整范围或移除断轴。';
    }
    if (ticks[k] != null &&
        !(ticks[k] as List).any((v) =>
            lo <= v &&
            v <= hi &&
            !(k == 'x' && gap != null && gap['x'] < v && v < gap['end']))) {
      return '${frameNames[k]} 轴范围内没有可见的自定义刻度。';
    }
    for (final m in marks) {
      if (m['kind'] == 'break') continue;
      final side = m['side'] == 'right' ? 'y2' : 'y';
      if (k == 'x' && (m['x'] < lo || (m['end'] ?? m['x']) > hi) ||
          k == side &&
              const ['text', 'arrow'].contains(m['kind']) &&
              (m['y'] < lo || m['y'] > hi)) {
        return '出图范围会隐藏标注，请扩大范围或先调整标注。';
      }
    }
  }
  return null;
}

Future<Map<String, List<double>>?> editSheetFrame(BuildContext context,
    Map column, bool right, Map<String, List<double>>? capture) {
  final raw = <String, String>{
    for (final k in frameNames.keys)
      if (k != 'y2' || right || column['limits']?[k] != null)
        k: ((capture ?? column['limits'])?[k] as List?)?.join(', ') ?? ''
  };
  String? error;
  return showDialog<Map<String, List<double>>>(
      context: context,
      builder: (ctx) => StatefulBuilder(builder: (context, refresh) {
            void apply() {
              final next = <String, List<double>>{};
              for (final e in raw.entries) {
                if (e.value.trim().isEmpty) continue;
                next[e.key] = e.value
                    .trim()
                    .split(RegExp(r'[,，\s]+'))
                    .map((s) => double.tryParse(s) ?? double.nan)
                    .toList();
              }
              final issue = frameIssue(next, column['axes'] ?? {},
                  column['marks'] ?? [], column['ticks'] ?? {}, right);
              if (issue != null) {
                refresh(() => error = issue);
                return;
              }
              Navigator.pop(ctx, next);
            }

            return AlertDialog(
                scrollable: true,
                title: const Text('出图范围'),
                content: SizedBox(
                    width: 440,
                    child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          if (capture != null)
                            Text('已读取当前主图视野',
                                style: TextStyle(
                                    color:
                                        Theme.of(context).colorScheme.primary)),
                          const Text('按原始单位填写最小值和最大值，用逗号分隔。反向轴也从小到大填写，留空自动。'),
                          for (final k in raw.keys)
                            TextFormField(
                                key: ValueKey('frame-$k'),
                                initialValue: raw[k],
                                decoration: InputDecoration(
                                    labelText: '${frameNames[k]} 出图范围'),
                                onChanged: (s) => raw[k] = s),
                          const SizedBox(height: 10),
                          const Text(
                              '只改变显示范围。保存派生版本后，联动图和出版图将按此范围出图，表格保留全部数据。'),
                          if (error != null)
                            Text(error!,
                                style: TextStyle(
                                    color: Theme.of(context).colorScheme.error))
                        ])),
                actions: [
                  TextButton(
                      onPressed: () =>
                          Navigator.pop(ctx, <String, List<double>>{}),
                      child: const Text('全部自动')),
                  TextButton(
                      onPressed: () => Navigator.pop(ctx),
                      child: const Text('取消')),
                  FilledButton(onPressed: apply, child: const Text('应用范围'))
                ]);
          }));
}
