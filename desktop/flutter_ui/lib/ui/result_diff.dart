import 'dart:convert';

import 'package:flutter/material.dart';

import '../api.dart';

List<Map> versionChoices(Map current, List records) {
  final trace = current['params']?['provenance'];
  if (trace?['version'] is! int || trace?['output_sha256'] == null) return [];
  final options = records
      .whereType<Map>()
      .where((r) =>
          r['asset'] == current['asset'] &&
          r['operation'] == current['operation'] &&
          r['id'] != current['id'] &&
          r['params']?['provenance']?['version'] is int &&
          r['params']?['provenance']?['output_sha256'] != null)
      .toList();
  final parent = options.indexWhere((r) => r['id'] == trace['parent']);
  if (parent > 0) options.insert(0, options.removeAt(parent));
  return options;
}

class ResultDiffDialog extends StatefulWidget {
  const ResultDiffDialog(
      {super.key,
      required this.api,
      required this.current,
      required this.choices,
      required this.labels});
  final Api api;
  final Map current;
  final List<Map> choices;
  final Map<String, String> labels;

  @override
  State<ResultDiffDialog> createState() => _ResultDiffState();
}

class _ResultDiffState extends State<ResultDiffDialog> {
  late String baseline;
  Map? diff;
  String? error;
  int _request = 0;
  bool onlyChanges = false;
  String group = '全部';
  static const changes = {
    'added': '新增',
    'removed': '移除',
    'changed': '改变',
    'same': '一致'
  };
  static const captions = {
    'temperature_c': '温度 (°C)',
    'laser_nm': '激光 (nm)',
    'point': '测点',
    'instrument': '仪器',
    'integration_s': '积分时间 (s)',
    'power_mw': '功率 (mW)',
    'path_mm': '光程 (mm)',
    'polarization': '偏振',
    'intensity_unit': '强度单位',
    'wavelength_angstrom': '波长 (Å)',
    'sha256': 'SHA-256',
    'parent': '父结果'
  };

  @override
  void initState() {
    super.initState();
    select(widget.choices.first['id']);
  }

  Future<void> select(String id) async {
    final request = ++_request;
    setState(() {
      baseline = id;
      diff = null;
      error = null;
    });
    final current = widget.current;
    try {
      final path = Uri(path: '/api/desktop/project/result', queryParameters: {
        'id': current['project'],
        'result': current['id'],
        'compare': id
      }).toString();
      final data = await widget.api.getJson(path) as Map;
      if (!mounted || request != _request || baseline != id) return;
      if (data['current']['id'] != current['id'] ||
          data['baseline']['id'] != id) {
        throw const FormatException('对比记录已变化，请重新打开。');
      }
      setState(() => diff = data);
    } catch (e) {
      if (mounted && request == _request && baseline == id) {
        setState(() => error = e.toString());
      }
    }
  }

  String showValue(Map row, String side) {
    if (!row.containsKey(side)) return '未记录';
    final value = row[side];
    if (value == null) return '空值';
    if (value is String) return value.isEmpty ? '空字符串' : value;
    return jsonEncode(value);
  }

  Widget line(String name, String left, String right,
      {bool header = false, bool changed = false}) {
    final theme = Theme.of(context);
    return Container(
        color: header
            ? theme.colorScheme.primaryContainer
            : changed
                ? theme.colorScheme.primary.withValues(alpha: .06)
                : null,
        padding: const EdgeInsets.all(9),
        child: DefaultTextStyle.merge(
            style: TextStyle(fontWeight: header ? FontWeight.bold : null),
            child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Expanded(flex: 3, child: Text(name)),
              const SizedBox(width: 12),
              Expanded(flex: 4, child: SelectableText(left)),
              const SizedBox(width: 12),
              Expanded(flex: 4, child: SelectableText(right))
            ])));
  }

  @override
  Widget build(BuildContext context) {
    final rows = (diff?['rows'] as List? ?? []).cast<Map>();
    final visible = rows
        .where((r) =>
            (group == '全部' || r['group'] == group) &&
            (!onlyChanges || r['change'] != 'same'))
        .toList();
    final changed = rows.where((r) => r['change'] != 'same').length;
    final comparesPeakRows = {'peaks', 'fit'}.contains(widget.current['operation']) ||
        rows.any((r) => r['path'] is List && (r['path'] as List)
            .any((p) => p.toString().contains('未匹配峰位')));
    return AlertDialog(
        title: const Text('分析版本差异'),
        content: SizedBox(
            width: 900,
            height: 570,
            child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  DropdownButton<String>(
                      value: baseline,
                      isExpanded: true,
                      items: [
                        for (final r in widget.choices)
                          DropdownMenuItem(
                              value: r['id'] as String,
                              child: Text(
                                  '基线 v${r['params']['provenance']['version']} · ${r['created']}',
                                  overflow: TextOverflow.ellipsis))
                      ],
                      onChanged: (v) {
                        if (v != null) select(v);
                      }),
                  if (error != null) ...[
                    SelectableText(error!,
                        style: TextStyle(
                            color: Theme.of(context).colorScheme.error)),
                    TextButton(
                        onPressed: () => select(baseline),
                        child: const Text('重试'))
                  ] else if (diff == null)
                    const LinearProgressIndicator()
                  else ...[
                    Text(
                        '已核对原件与输出摘要 · 共 ${rows.length} 项，${changed} 项有差异。按归档值逐项列出，未换算单位。'),
                    if (comparesPeakRows)
                      Text('峰表按行序比较，未匹配对应峰。增删或重排可造成错位，请勿据此判断峰位漂移。',
                          key: const ValueKey('peak-order-notice'),
                          style: TextStyle(color: Theme.of(context).colorScheme.primary,
                              fontWeight: FontWeight.w600)),
                    Wrap(
                        spacing: 6,
                        crossAxisAlignment: WrapCrossAlignment.center,
                        children: [
                          for (final key in const [
                            '全部',
                            '参数',
                            '条件',
                            '指标',
                            '摘要',
                            '来源'
                          ])
                            ChoiceChip(
                                label: Text(key),
                                selected: group == key,
                                onSelected: (_) => setState(() => group = key)),
                          FilterChip(
                              label: const Text('仅看差异'),
                              selected: onlyChanges,
                              onSelected: (v) =>
                                  setState(() => onlyChanges = v))
                        ]),
                    const SizedBox(height: 6),
                    line('字段 · 对照状态', '基线 v${diff!['baseline']['version']}',
                        '当前 v${diff!['current']['version']}',
                        header: true),
                    Expanded(
                        child: visible.isEmpty
                            ? const Center(child: Text('此范围内没有匹配项'))
                            : ListView.builder(
                                key: ValueKey('$baseline-$group-$onlyChanges'),
                                itemCount: visible.length,
                                itemBuilder: (context, i) {
                                  final row = visible[i];
                                  final field = (row['path'] as List)
                                      .map((k) =>
                                          widget.labels[k] ?? captions[k] ?? k)
                                      .join(' / ');
                                  return line(
                                      "${row['group']} · ${changes[row['change']]}\n$field",
                                      showValue(row, 'baseline'),
                                      showValue(row, 'current'),
                                      changed: row['change'] != 'same');
                                }))
                  ]
                ])),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(context), child: const Text('关闭'))
        ]);
  }
}
