import 'package:flutter/material.dart';
import '../api.dart';

/// Read-only until the user accepts the checked column mapping.
class CurveImportDialog extends StatefulWidget {
  const CurveImportDialog(
      {super.key,
      required this.api,
      required this.path,
      required this.kind,
      required this.count,
      required this.projectName});
  final Api api;
  final String path, kind, projectName;
  final int count;

  @override
  State<CurveImportDialog> createState() => _CurveImportDialogState();
}

class _CurveImportDialogState extends State<CurveImportDialog> {
  Map<String, dynamic>? data;
  bool checking = true;
  final conditions = <String, String>{};
  Map<String, String> get fields => {
        'point': '测点编号',
        'run': '测次',
        'instrument': '仪器型号',
        'temperature_c': '温度 (°C)',
        'intensity_unit': '强度单位',
        if (const {'raman','ir','uvvis'}.contains(widget.kind)) ...{
          'direction':'测量方向',
          'treatment':'处理前 / 后',
          'path_mm':'光程 (mm)',
          'polarization': '偏振状态',
          'integration_s': '积分时间 (s)',
        },
        if (widget.kind == 'raman') ...{
          'laser_nm': '激光波长 (nm)',
          'power_mw': '功率 (mW)'
        },
        if (widget.kind == 'xrd') 'wavelength_angstrom': '衍射波长 (Å)',
      };
  String? error;

  @override
  void initState() {
    super.initState();
    check();
  }

  Future<void> check([int? x, List<int>? ys]) async {
    setState(() {
      checking = true;
      error = null;
    });
    try {
      final reply = await widget.api.postJson('/api/desktop/project/check', {
        'path': widget.path,
        'kind': widget.kind,
        if (x != null)
          'mapping': {'x_column': x, if (ys != null) 'y_columns': ys},
      }) as Map<String, dynamic>;
      if (!mounted) return;
      setState(() {
        data = reply;
        error = reply['error'] as String?;
      });
    } catch (e) {
      if (mounted)
        setState(() {
          data = null;
          error = e.toString();
        });
    } finally {
      if (mounted) setState(() => checking = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final choice = data?['mapping'] as Map?;
    final headers = (choice?['header'] as List? ?? []).cast<String>();
    final x = choice?['x_column'] as int? ?? 1;
    final ys = (choice?['y_columns'] as List? ?? []).cast<int>();
    final rows = data?['rows'] as List? ?? [];
    final quality = data?['quality'] as Map?;
    final theme = Theme.of(context);
    String label(int i) =>
        '第 $i 列 · ' + (headers[i - 1].isEmpty ? '未命名' : headers[i - 1]);
    return AlertDialog(
      title: Text('导入检查 · ' + widget.projectName,
          maxLines: 1, overflow: TextOverflow.ellipsis),
      content: SizedBox(
          width: 780,
          child: SingleChildScrollView(
              child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisSize: MainAxisSize.min,
            children: [
              if (checking) const LinearProgressIndicator(),
              if (data != null) ...[
                Text(data!['name'].toString(),
                    style: theme.textTheme.titleMedium),
                if (widget.count > 1)
                  Text(
                      '预览首个文本文件。共选中 ${widget.count} 个文件，其他文本曲线逐个核验表头和数据，不符合的文件将跳过。'),
                const SizedBox(height: 12),
                DropdownButtonFormField<int>(
                  key: ValueKey(x),
                  initialValue: x,
                  isExpanded: true,
                  decoration: InputDecoration(
                      labelText: '横坐标 · ${data!['axis']}',
                      border: const OutlineInputBorder()),
                  items: [
                    for (var i = 1; i <= headers.length; i++)
                      DropdownMenuItem(
                          value: i,
                          child:
                              Text(label(i), overflow: TextOverflow.ellipsis))
                  ],
                  onChanged: checking
                      ? null
                      : (v) {
                          if (v != null) check(v);
                        },
                ),
                const SizedBox(height: 12),
                const Text('强度通道 · 取消勾选可排除备注、误差或无效列'),
                Wrap(spacing: 6, runSpacing: 4, children: [
                  for (var i = 1; i <= headers.length; i++)
                    if (i != x)
                      FilterChip(
                          label: Text(label(i)),
                          selected: ys.contains(i),
                          onSelected: checking
                              ? null
                              : (selected) {
                                  final next = [...ys];
                                  if (selected) {
                                    next.add(i);
                                  } else {
                                    next.remove(i);
                                  }
                                  check(x, next..sort());
                                }),
                ]),
              ],
              if (error != null)
                SelectableText(error!,
                    style: TextStyle(color: theme.colorScheme.error)),
              if (!checking && quality != null)
                Padding(
                    padding: const EdgeInsets.symmetric(vertical: 10),
                    child: Text(
                        '全文件检查通过 · ${quality['points']} 点 · ${ys.length} 个通道 · ' +
                            (quality['direction'] == 'descending'
                                ? '降序采集'
                                : '升序采集'),
                        style: theme.textTheme.titleSmall
                            ?.copyWith(color: theme.colorScheme.primary))),
              ExpansionTile(
                title: const Text('测量条件 · 空白表示未知'),
                subtitle:
                    widget.count > 1 ? const Text('这些条件将应用于本批次全部曲线') : null,
                children: [
                  Wrap(spacing: 12, runSpacing: 12, children: [
                    for (final entry in fields.entries)
                      SizedBox(
                          width: 205,
                          child: TextFormField(
                            key: ValueKey(entry.key),
                            initialValue: conditions[entry.key],
                            onChanged: (v) => conditions[entry.key] = v.trim(),
                            decoration: InputDecoration(
                                labelText: entry.value,
                                border: const OutlineInputBorder()),
                          )),
                  ])
                ],
              ),
              if (rows.isNotEmpty) ...[
                const Text('原始数据预览 · 前 20 行'),
                SingleChildScrollView(
                    scrollDirection: Axis.horizontal,
                    child: DataTable(
                      columnSpacing: 20,
                      horizontalMargin: 10,
                      dataRowMinHeight: 32,
                      dataRowMaxHeight: 40,
                      headingRowHeight: 40,
                      columns: [
                        const DataColumn(label: Text('原行')),
                        for (var i = 1; i <= headers.length; i++)
                          DataColumn(
                              label: Text((i == x
                                      ? 'X  '
                                      : ys.contains(i)
                                          ? 'Y  '
                                          : '—  ') +
                                  label(i))),
                      ],
                      rows: [
                        for (final row in rows)
                          DataRow(cells: [
                            DataCell(Text(row[0].toString())),
                            for (var i = 0; i < headers.length; i++)
                              DataCell(Text(
                                  i < (row[1] as List).length
                                      ? row[1][i].toString()
                                      : '缺列',
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis)),
                          ])
                      ],
                    )),
              ],
            ],
          ))),
      actions: [
        TextButton(
            onPressed: () => Navigator.pop(context), child: const Text('取消')),
        if (data == null && !checking)
          TextButton(onPressed: check, child: const Text('重试')),
        FilledButton(
            onPressed: checking || quality == null || error != null
                ? null
                : () => Navigator.pop(context, {
                      'mapping': choice,
                      'sha256': data!['sha256'],
                      'conditions': conditions,
                      'checked_path': widget.path
                    }),
            child: const Text('确认单位并导入')),
      ],
    );
  }
}
