import 'dart:math' as math;
import 'package:flutter/material.dart';
import 'sheet_decimal.dart';

bool canPair(List<Map> columns, int j) {
  if (j < 0 ||
      j + 1 >= columns.length ||
      !const ['Y', '右Y', 'Z'].contains(columns[j]['role']) ||
      columns[j + 1]['role'] != '误差') return false;
  final unit = (columns[j + 1]['unit'] as String? ?? '').trim();
  return unit.isEmpty || unit == (columns[j]['unit'] as String? ?? '').trim();
}

String _fixed(String magnitude, int decimals) {
  if (decimals <= 0)
    return magnitude == '0'
        ? '0'
        : magnitude.padRight(magnitude.length - decimals, '0');
  final s = magnitude.padLeft(decimals + 1, '0');
  final dot = s.length - decimals;
  return '${s.substring(0, dot)}.${s.substring(dot)}';
}

String sheetMeasurement(String value, String error, int digits, String mode) {
  final raw = value.trim(), sigma = error.trim();
  final v = SheetDecimal.parse(raw), s = SheetDecimal.parse(sigma);
  if (sigma.isNotEmpty && (s == null || s.negative)) return '误差无效';
  if (raw.isEmpty) return '—';
  if (v == null) return '估计值无效';
  if (s == null) return raw;
  if (s.digits == '0') return '$raw ± 0';
  var place = s.order - digits + 1;
  var u = s.at(place);
  if (u.length > digits) u = s.at(++place);
  final estimate = v.at(place);
  final sign = v.negative && estimate != '0' ? '-' : '';
  if (mode == 'plusminus') {
    return '$sign${_fixed(estimate, -place)} ± ${_fixed(u, -place)}';
  }
  final power = place > 0 || place < -9
      ? math.max(estimate.length, u.length) - 1 + place
      : 0;
  return '$sign${_fixed(estimate, power - place)}($u)${power == 0 ? "" : "e$power"}';
}

Future<Map<String, dynamic>?> chooseUncertainty(
    BuildContext context, int j, Map? current, String value, String error) {
  String mode = current?['mode'] ?? 'bracket';
  int digits = current?['digits'] ?? 2;
  return showDialog<Map<String, dynamic>>(
      context: context,
      builder: (ctx) => StatefulBuilder(builder: (context, update) {
            final colors = Theme.of(context).colorScheme;
            return AlertDialog(
                title: Text('C${j + 1} · 不确定度显示'),
                scrollable: true,
                content: SizedBox(
                    width: 450,
                    child: Column(
                        mainAxisSize: MainAxisSize.min,
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text('将右邻 C${j + 2} 的误差作为同单位的绝对不确定度。请先核实含义。'),
                          const SizedBox(height: 12),
                          Wrap(spacing: 8, children: [
                            for (final entry in const {
                              'bracket': '括号',
                              'plusminus': '±'
                            }.entries)
                              ChoiceChip(
                                  label: Text(entry.value),
                                  selected: mode == entry.key,
                                  onSelected: (_) =>
                                      update(() => mode = entry.key)),
                            for (final n in [1, 2])
                              ChoiceChip(
                                  label: Text('误差 $n 位'),
                                  selected: digits == n,
                                  onSelected: (_) => update(() => digits = n))
                          ]),
                          const SizedBox(height: 12),
                          Container(
                              width: double.infinity,
                              padding: const EdgeInsets.all(14),
                              decoration: BoxDecoration(
                                  color: colors.primaryContainer,
                                  borderRadius: BorderRadius.circular(12)),
                              child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text('当前行预览',
                                        style: TextStyle(
                                            color: colors.onPrimaryContainer)),
                                    SelectableText(
                                        sheetMeasurement(
                                            value, error, digits, mode),
                                        style: Theme.of(context)
                                            .textTheme
                                            .titleLarge
                                            ?.copyWith(
                                                color:
                                                    colors.onPrimaryContainer))
                                  ])),
                          const SizedBox(height: 12),
                          const Text(
                              '按误差有效数字取位，优先于本列“有效数字”。缺失误差时显示原值。编辑、复制、计算和派生 CSV 保留原值。')
                        ])),
                actions: [
                  if (current != null)
                    TextButton(
                        onPressed: () =>
                            Navigator.pop(ctx, <String, dynamic>{}),
                        child: const Text('恢复分列')),
                  TextButton(
                      onPressed: () => Navigator.pop(ctx),
                      child: const Text('取消')),
                  FilledButton(
                      onPressed: () => Navigator.pop(ctx,
                          <String, dynamic>{'mode': mode, 'digits': digits}),
                      child: const Text('应用到本列'))
                ]);
          }));
}
