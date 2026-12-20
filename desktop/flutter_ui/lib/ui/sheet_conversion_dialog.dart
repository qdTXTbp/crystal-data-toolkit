import 'dart:math' as math;
import 'package:flutter/material.dart';
import 'sheet_conversion.dart';
import 'sheet_issues.dart';
import 'sheet_range.dart';

class SheetConversionDialog extends StatefulWidget {
  const SheetConversionDialog(
      {super.key,
      required this.rows,
      required this.columns,
      required this.header,
      this.onInspect,
      required this.selection});
  final List<List<String>> rows;
  final List<Map> columns;
  final SheetRange selection;
  final bool header;
  final ValueChanged<SheetIssue>? onInspect;
  @override
  State<SheetConversionDialog> createState() => _SheetConversionDialogState();
}

class _SheetConversionDialogState extends State<SheetConversionDialog> {
  SheetType target = SheetType.decimal;
  bool full = false, removeZeros = false, checking = false;
  String prefix = 'S-', error = '';
  SheetIssue? issue;
  SheetConversionPlan? preview;

  void edit(VoidCallback fn) => setState(() {
        fn();
        error = '';
        issue = null;
        preview = null;
      });

  Future<void> check() async {
    edit(() => checking = true);
    try {
      final result = await planSheetConversion(
          rows: widget.rows,
          columns: widget.columns,
          selection: widget.selection,
          header: widget.header,
          target: target,
          full: full,
          removeZeros: removeZeros,
          prefix: prefix,
          cancelled: () => !mounted);
      if (mounted) preview = result;
    } on FormatException catch (e) {
      error = '${e.message} 本次未修改。';
      issue = sheetDiagnostic(e.message, widget.rows.length, widget.columns.length);
    } finally {
      if (mounted) setState(() => checking = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final (r, c, r2, c2) = widget.selection;
    final range = full
        ? '整列 C${math.min(c, c2) + 1} – C${math.max(c, c2) + 1}'
        : '选区 R${r + 1}C${c + 1} – R${r2 + 1}C${c2 + 1}';
    final plan = preview;
    return AlertDialog(
        title: const Text('类型转换'),
        scrollable: true,
        content: SizedBox(
            width: 540,
            child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisSize: MainAxisSize.min,
                children: [
                  Text('$range${widget.header ? " · 自动跳过表头" : ""}'),
                  CheckboxListTile(
                      contentPadding: EdgeInsets.zero,
                      value: full,
                      onChanged: checking ? null : (v) => edit(() => full = v!),
                      title: const Text('扩展到所选整列')),
                  Wrap(spacing: 8, children: [
                    for (final type in SheetType.values)
                      ChoiceChip(
                          label: Text(type.label),
                          selected: target == type,
                          onSelected: checking
                              ? null
                              : (_) => edit(() {
                                    target = type;
                                    removeZeros = false;
                                  }))
                  ]),
                  const SizedBox(height: 10),
                  Text(target.hint),
                  if (target.number)
                    CheckboxListTile(
                        contentPadding: EdgeInsets.zero,
                        value: removeZeros,
                        onChanged: checking
                            ? null
                            : (v) => edit(() => removeZeros = v!),
                        title: const Text('允许去除数值前导零')),
                  if (target == SheetType.identifier)
                    TextFormField(
                        initialValue: prefix,
                        enabled: !checking,
                        decoration: const InputDecoration(labelText: '编号前缀'),
                        onChanged: (s) => edit(() => prefix = s)),
                  const SizedBox(height: 8),
                  const Text(
                      '直接改写单元格原文，应用后可撤销。跳过空白、NA、N/A 和 —。转换时移除首尾空格。列角色、单位和显示精度保持不变。用于公式或误差计算时请先核对缺失标记。'),
                  if (target.number) const Text('不舍入。计数格式可能改变尾零含义，计算和绘图仍用双精度。'),
                  if (checking) const LinearProgressIndicator(),
                  if (error.isNotEmpty)
                    Text(error,
                        style: TextStyle(
                            color: Theme.of(context).colorScheme.error)),
                  if (plan != null) ...[
                    Text('将改写 ${plan.changed} 格 · 跳过 ${plan.skipped} 个缺失值',
                        style: Theme.of(context).textTheme.titleSmall),
                    for (final s in plan.samples) SelectableText(s)
                  ]
                ])),
        actions: [
          if (issue != null && widget.onInspect != null)
            TextButton(onPressed: () {
              widget.onInspect!(issue!);
              Navigator.pop(context);
            }, child: Text('定位 ${issue!.address}')),
          TextButton(
              onPressed: () => Navigator.pop(context), child: const Text('取消')),
          OutlinedButton(
              onPressed: checking ? null : check, child: const Text('检查转换')),
          FilledButton(
              onPressed: plan == null || plan.changed == 0
                  ? null
                  : () => Navigator.pop(context, plan),
              child: const Text('应用转换'))
        ]);
  }
}
