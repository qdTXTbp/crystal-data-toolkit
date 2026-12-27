import 'package:flutter/material.dart';
import 'fit_limits.dart';
import 'scientific_labels.dart';

class PeakSeeds extends StatelessWidget {
  const PeakSeeds(
      {super.key,
      required this.rows,
      required this.changed,
      required this.add,
      this.rawInputs,
      this.axis = '',
      this.signal = ''});
  final Expando<Map<String, String>>? rawInputs;
  final String axis, signal;

  String _boundText(String key, List bounds) {
    final label = const {'center': '峰位', 'height': '峰高', 'fwhm': '半高全宽'}[key]!;
    final unit = key == 'height' ? signal : axis;
    return '$label ${bounds.first}–${bounds.last} $unit'.trimRight();
  }

  final List<Map<String, dynamic>> rows;
  final VoidCallback changed;
  final VoidCallback? add;
  @override
  Widget build(BuildContext context) =>
      Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Wrap(crossAxisAlignment: WrapCrossAlignment.center, children: [
          TextButton.icon(
              onPressed: add,
              icon: const Icon(Icons.add),
              label: const Text('添加初始峰')),
          Text(rows.isEmpty ? '空列表使用自动寻峰' : '已使用人工初值，忽略自动寻峰的峰距与阈值。'),
        ]),
        for (final row in rows)
          Wrap(
              key: ObjectKey(row),
              spacing: 8,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                for (final field in const {
                  'center': '峰位',
                  'height': '峰高',
                  'fwhm': '半高全宽'
                }.entries)
                  SizedBox(
                      width: 100,
                      child: TextFormField(
                          initialValue: rawInputs?[row]?[field.key] ??
                              row[field.key]?.toString(),
                          decoration: InputDecoration(labelText: field.value),
                          onChanged: (v) {
                            final raw = rawInputs;
                            if (raw != null) {
                              (raw[row] ??= <String, String>{})[field.key] = v;
                            }
                            row[field.key] = double.tryParse(v);
                            changed();
                          })),
                Checkbox(
                    value: row['fixed'],
                    onChanged: (v) {
                      row['fixed'] = v!;
                      changed();
                    }),
                const Text('固定峰位'),
                TextButton.icon(
                    icon: const Icon(Icons.tune, size: 16),
                    label: Text([
                      peakShapes[row['shape']] ?? '峰型与约束',
                      if (row['bounds'] != null) ...[
                        '已设上下界',
                        for (final key in const ['center', 'height', 'fwhm'])
                          if (row['bounds'][key] != null)
                            _boundText(key, row['bounds'][key]),
                      ],
                      if (row['area_ratio'] != null) '面积比 ${row["area_ratio"]}'
                    ].join(' · ')),
                    onPressed: () async {
                      final options = await showDialog<Map<String, dynamic>>(
                          context: context,
                          builder: (_) =>
                              PeakLimits(row: row, axis: axis, signal: signal));
                      if (options == null || !context.mounted) return;
                      row.removeWhere((k, v) =>
                          ['shape', 'bounds', 'area_ratio'].contains(k));
                      row.addAll(options);
                      changed();
                    }),
                IconButton(
                    tooltip: '删除初始峰',
                    onPressed: () {
                      rows.remove(row);
                      changed();
                    },
                    icon: const Icon(Icons.remove_circle_outline))
              ])
      ]);
}

class FitDiagnostics extends StatelessWidget {
  const FitDiagnostics({super.key, required this.stats});
  final Map stats;
  String fmt(num n) => n.toStringAsPrecision(6);
  @override
  Widget build(BuildContext context) {
    final rows = stats['parameters'] as List;
    return ExpansionTile(
        title: Text('拟合诊断 · ${stats["n"]} 点 · ${stats["free"]} 个自由参数'),
        expandedCrossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text('信息准则仅用于相同数据、区间、处理与误差假设下的模型对照。固定参数不参与区间估计。'),
          if (stats['background_note'] != null) Text(stats['background_note']),
          if (stats['criteria_note'] != null) Text(stats['criteria_note']),
          if (stats['unavailable'] != null) Text(stats['unavailable']),
          if (rows.isNotEmpty) ...[
            Text(stats['method']),
            SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: DataTable(columns: [
                  for (final s in ['参数', '估计值', '标准误', '下限', '上限'])
                    DataColumn(label: Text(s))
                ], rows: [
                  for (final row in rows)
                    DataRow(cells: [
                      DataCell(Text(peakWidthLabel(row['name']))),
                      for (final key in ['value', 'se', 'low', 'high'])
                        DataCell(SelectableText(fmt(row[key])))
                    ])
                ])),
            for (final item
                in const {'correlation': '相关矩阵', 'covariance': '协方差矩阵'}.entries)
              ExpansionTile(title: Text(item.value), children: [
                SingleChildScrollView(
                    scrollDirection: Axis.horizontal,
                    child: Table(
                        defaultColumnWidth: const FixedColumnWidth(116),
                        children: [
                          TableRow(children: [
                            const SizedBox(),
                            for (final row in rows) Text(peakWidthLabel(row['name']))
                          ]),
                          for (int i = 0; i < rows.length; i++)
                            TableRow(children: [
                              Text(peakWidthLabel(rows[i]['name'])),
                              for (final v in stats[item.key][i])
                                SelectableText(fmt(v))
                            ])
                        ]))
              ])
          ]
        ]);
  }
}
