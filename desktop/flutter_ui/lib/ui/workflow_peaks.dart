import 'package:flutter/material.dart';
import 'fit_limits.dart';

/// Initial values are template parameters in the physical units of each input.
class WorkflowPeaks extends StatefulWidget {
  const WorkflowPeaks(
      {super.key, required this.initial, required this.changed});
  final List initial;
  final ValueChanged<List<Map<String, dynamic>>> changed;
  @override
  State<WorkflowPeaks> createState() => _WorkflowPeaksState();
}

class _WorkflowPeaksState extends State<WorkflowPeaks> {
  late final seeds = [
    for (final v in widget.initial) Map<String, dynamic>.from(v)
  ];
  void publish() {
    setState(() =>
        seeds.sort((a, b) => (a['center'] as num).compareTo(b['center'])));
    widget.changed(List.of(seeds));
  }

  Future<void> edit(int? i) async {
    final row = <String, dynamic>{if (i != null) ...seeds[i]};
    final values = {
      for (final k in ['center', 'height', 'fwhm']) k: row[k]?.toString() ?? ''
    };
    bool fixed = row['fixed'] == true;
    String? error;
    final saved = await showDialog<Map<String, dynamic>>(
        context: context,
        builder: (ctx) => StatefulBuilder(builder: (context, refresh) {
              bool check() {
                for (final entry in values.entries) {
                  final v = double.tryParse(entry.value);
                  if (v == null ||
                      !v.isFinite ||
                      entry.key != 'center' && v <= 0) {
                    refresh(() => error = '峰位需为有限数，峰高和半高全宽须为正。');
                    return false;
                  }
                  row[entry.key] = v;
                }
                if (seeds.indexed
                    .any((e) => e.$1 != i && e.$2['center'] == row['center'])) {
                  refresh(() => error = '初始峰位重复。');
                  return false;
                }
                return true;
              }

              Future<void> limits() async {
                if (!check()) return;
                final change = await showDialog<Map<String, dynamic>>(
                    context: ctx, builder: (_) => PeakLimits(row: row));
                if (!ctx.mounted || change == null) return;
                refresh(() {
                  error = null;
                  row.removeWhere((k, v) =>
                      const ['bounds', 'shape', 'area_ratio'].contains(k));
                  row.addAll(change);
                });
              }

              void apply() {
                if (!check()) return;
                for (final key in values.keys) {
                  final bounds = row['bounds']?[key];
                  if (bounds != null &&
                      (row[key] < bounds[0] || row[key] > bounds[1])) {
                    refresh(() => error = '初始值超出当前上下界，请更新分量约束。');
                    return;
                  }
                }
                Navigator.pop(ctx, {...row, 'fixed': fixed});
              }

              return AlertDialog(
                  scrollable: true,
                  title: Text(i == null ? '添加初始峰' : '编辑初始峰'),
                  content: SizedBox(
                      width: 360,
                      child: Column(mainAxisSize: MainAxisSize.min, children: [
                        for (final e in const {
                          'center': '峰位',
                          'height': '峰高',
                          'fwhm': '半高全宽'
                        }.entries)
                          TextFormField(
                              key: ValueKey('seed-${e.key}'),
                              initialValue: values[e.key],
                              decoration: InputDecoration(labelText: e.value),
                              onChanged: (s) => values[e.key] = s),
                        CheckboxListTile(
                            contentPadding: EdgeInsets.zero,
                            value: fixed,
                            title: const Text('固定峰位'),
                            onChanged: (b) => refresh(() => fixed = b!)),
                        TextButton.icon(
                            onPressed: limits,
                            icon: const Icon(Icons.tune),
                            label: const Text('峰型、上下界与面积比')),
                        Text(describe(row)),
                        if (error != null)
                          Text(error!,
                              style: TextStyle(
                                  color: Theme.of(context).colorScheme.error))
                      ])),
                  actions: [
                    TextButton(
                        onPressed: () => Navigator.pop(ctx),
                        child: const Text('取消')),
                    FilledButton(onPressed: apply, child: const Text('保存初始峰'))
                  ]);
            }));
    if (!mounted || saved == null) return;
    if (i == null) {
      seeds.add(saved);
    } else {
      seeds[i] = saved;
    }
    publish();
  }

  String describe(Map row) => [
        peakShapes[row['shape']] ?? '沿用整体峰型',
        if (row['area_ratio'] != null) '面积比 ${row["area_ratio"]}',
        if (row['bounds'] != null) '已设上下界'
      ].join(' · ');

  @override
  Widget build(BuildContext context) =>
      Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        const Divider(),
        const Text('手动初始峰按峰位升序排列，最小峰位为面积基准。留空时自动寻峰。模板复用前请核对单位与处理后量级。'),
        for (final (i, s) in seeds.indexed)
          ListTile(
              contentPadding: EdgeInsets.zero,
              onTap: () => edit(i),
              title: Text('${s["center"]} ${s["fixed"] == true ? "· 固定" : ""}'),
              subtitle:
                  Text('峰高 ${s["height"]} · 半高全宽 ${s["fwhm"]}\n${describe(s)}'),
              trailing: IconButton(
                  icon: const Icon(Icons.delete_outline),
                  tooltip: '移除初始峰',
                  onPressed: () {
                    seeds.removeAt(i);
                    publish();
                  })),
        OutlinedButton.icon(
            onPressed: seeds.length >= 8 ? null : () => edit(null),
            icon: const Icon(Icons.add),
            label: const Text('添加初始峰'))
      ]);
}
