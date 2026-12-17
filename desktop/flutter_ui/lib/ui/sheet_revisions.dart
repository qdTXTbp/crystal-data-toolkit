import 'package:flutter/material.dart';

/// Suggestions come from the verified project overview, never the editor buffer.
class SheetRevisions extends StatelessWidget {
  const SheetRevisions(
      {super.key,
      required this.project,
      required this.active,
      required this.busy,
      required this.recalculate,
      required this.openResult,
      this.record});
  final Map project;
  final String active;
  final Map? record;
  final bool busy;
  final ValueChanged<Map> recalculate;
  final ValueChanged<String> openResult;

  static const names = {
    'sheet_table': '派生三线表',
    'sheet_plot': '数据表联动图',
    'heatmap': '热力图',
    'contour': '等高线图',
    'surface': '三维曲面',
    'waterfall': '三维瀑布图'
  };

  @override
  Widget build(BuildContext context) {
    final all = project['sheetRecalculations'] as List? ?? const [];
    final related = <String>{
      if (record != null) record!['id'],
      if (record?['operation'] == 'paper_table')
        ...List<String>.from(record?['params']?['sources'] ?? [])
    };
    final tasks = all
        .whereType<Map>()
        .where((item) =>
            item['target'] == active ||
            related.contains(item['result']) ||
            record == null && item['asset'] == active)
        .toList();
    if (tasks.isEmpty) return const SizedBox.shrink();
    final files = {
      for (final entry in project['assets']) entry['id']: entry['name']
    };
    final colors = Theme.of(context).colorScheme;
    final recipes = {
      for (final r in project['results'] ?? const [])
        if (r['operation'] == 'sheet_grid') r['id']: r['params']
    };
    return Card.filled(
        margin: const EdgeInsets.symmetric(vertical: 6),
        color: Color.alphaBlend(
            colors.primaryContainer.withValues(alpha: .35), colors.surface),
        child: ExpansionTile(
            key: ValueKey('recalc-$active-${record?["id"]}'),
            initiallyExpanded: tasks.length <= 2,
            leading: Icon(Icons.pending_actions, color: colors.primary),
            title: Text('派生版本待重算 · ${tasks.length}'),
            subtitle: const Text('使用新表的完整数据和列设置。已有结果、论文表和出版包保留原版本。'),
            children: [
              for (final item in tasks)
                Padding(
                    padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
                    child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          Text(
                              '${files[item["asset"]]} → ${files[item["target"]]}'),
                          if (recipes[item['result']] case final Map grid)
                            Text([
                              grid['palette'],
                              if (grid['mode'] == 'contour')
                                '${grid["levels"]} 级',
                              if (const ['surface', 'waterfall']
                                  .contains(grid['mode']))
                                '方位 ${grid["azimuth"]}° · 仰角 ${grid["elevation"]}°',
                              if (grid['xReverse'] == true) 'X 反向',
                              if (grid['yReverse'] == true) 'Y 反向'
                            ].join(' · ')),
                          Wrap(
                              spacing: 8,
                              crossAxisAlignment: WrapCrossAlignment.center,
                              children: [
                                Text([
                                  if (item['values'] == true) '表格内容变化',
                                  if (item['columns'] == true) '列设置变化'
                                ].join(' · ')),
                                TextButton(
                                    onPressed: busy
                                        ? null
                                        : () => openResult(item['result']),
                                    child: Text(
                                        '查看来源 v${item["version"] ?? "?"}')),
                                FilledButton.tonalIcon(
                                    onPressed:
                                        busy ? null : () => recalculate(item),
                                    icon: const Icon(Icons.refresh),
                                    label: Text(
                                        '重算${names[item["mode"] ?? item["operation"]] ?? "网格图"}'))
                              ])
                        ]))
            ]));
  }
}
