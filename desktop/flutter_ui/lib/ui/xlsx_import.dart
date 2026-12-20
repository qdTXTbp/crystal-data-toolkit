import 'package:flutter/material.dart';

import '../api.dart';

bool isXlsxPath(String path) => path.toLowerCase().endsWith('.xlsx');

String xlsxHint(bool english) => english
    ? 'For XLSX, confirm one or more worksheets. Each opens as a separate table.'
    : 'XLSX 可选择一个或多个工作表，每张表独立归档和编辑。';

String _visibility(String state, bool english) => switch (state) {
  'hidden' => english ? 'Hidden' : '隐藏',
  'veryHidden' => english ? 'Very hidden' : '深度隐藏',
  _ => english ? 'Visible' : '可见',
};

String xlsxSource(Map info, bool english) =>
    'XLSX · ${info["original_name"]}\n#${info["index"]} · ${info["sheet"]} · '
    '${_visibility(info["state"], english)}';

typedef _Sheet = ({int index, String sheet, String state});

/// Confirmation binds the exact worksheet names to the inspected workbook.
Future<Map<String, dynamic>?> selectWorkbookSheets({
  required BuildContext context,
  required Api api,
  required String path,
  required bool english,
  required int index,
  required int count,
  String? digest,
}) async {
  String tr(String zh, String en) => english ? en : zh;
  final data = await api.postJson('/api/desktop/project/xlsx', {'path': path}) as Map;
  if (!context.mounted) return null;
  final hash = data['sha256'];
  if (hash is! String || !RegExp(r'^[a-fA-F0-9]{64}$').hasMatch(hash) ||
      digest != null && hash.toLowerCase() != digest.toLowerCase()) {
    throw FormatException(tr('工作簿摘要不符，请刷新后重试。', 'Workbook digest mismatch. Refresh and retry.'));
  }
  final items = data['items'];
  final invalid = FormatException(tr('工作表清单为空或不完整。', 'Empty or invalid worksheet list.'));
  if (items is! List || items.isEmpty) throw invalid;
  final sheets = <_Sheet>[];
  final names = <String>{};
  final indices = <int>{};
  for (final item in items) {
    if (item is! Map) throw invalid;
    final name = item['sheet'], number = item['index'], state = item['state'];
    if (name is! String || name.trim().isEmpty || !names.add(name) ||
        number is! int || number < 1 || !indices.add(number) ||
        state is! String || !const {'visible', 'hidden', 'veryHidden'}.contains(state)) {
      throw invalid;
    }
    sheets.add((index: number, sheet: name, state: state));
  }
  final chosen = await showDialog<List<String>>(
      context: context,
      barrierDismissible: false,
      builder: (_) => _WorkbookDialog(
          caption: '$index / $count · ${data["name"]}',
          english: english, sheets: sheets));
  if (chosen == null) return null;
  return {'sha256': hash, 'sheets': chosen};
}

class _WorkbookDialog extends StatefulWidget {
  const _WorkbookDialog({required this.caption, required this.english, required this.sheets});
  final String caption;
  final bool english;
  final List<_Sheet> sheets;

  @override
  State<_WorkbookDialog> createState() => _WorkbookDialogState();
}

class _WorkbookDialogState extends State<_WorkbookDialog> {
  static const limit = 32;
  final selected = <String>{};
  String query = '';
  String tr(String zh, String en) => widget.english ? en : zh;

  @override
  void initState() {
    super.initState();
    if (widget.sheets.length == 1 && widget.sheets.single.state == 'visible') {
      selected.add(widget.sheets.single.sheet);
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final matches = widget.sheets.where((s) => s.sheet.toLowerCase().contains(query)).toList();
    final batch = matches.where((s) => s.state == 'visible' && !selected.contains(s.sheet))
        .take(limit - selected.length).map((s) => s.sheet).toList();
    return Dialog(
      insetPadding: const EdgeInsets.all(16),
      child: SizedBox(width: 680, height: 620, child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Text(tr('选择 XLSX 工作表', 'Select XLSX worksheets'), style: theme.textTheme.titleLarge),
          Tooltip(message: widget.caption, child: Text(widget.caption,
              maxLines: 2, overflow: TextOverflow.ellipsis, style: theme.textTheme.titleSmall)),
          const Divider(),
          Expanded(child: CustomScrollView(slivers: [
            SliverToBoxAdapter(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(tr('每批最多选 32 张表，隐藏表需单独勾选。请使用纯值表。',
                  'Choose up to 32 value-only sheets. Select hidden sheets individually.')),
              const SizedBox(height: 6),
              Text(tr('归档会保留完整工作簿，包含未选中和隐藏的工作表。分享项目前请核查原件。',
                  'The archive retains the entire workbook, including unselected and hidden sheets. Review it before sharing.'),
                  style: theme.textTheme.bodyMedium?.copyWith(color: theme.colorScheme.primary)),
              const SizedBox(height: 12),
              TextField(onChanged: (value) => setState(() => query = value.toLowerCase()),
                  decoration: InputDecoration(prefixIcon: const Icon(Icons.search),
                      labelText: tr('按工作表名称筛选', 'Filter by worksheet name'))),
              Wrap(spacing: 8, children: [
                TextButton(onPressed: batch.isEmpty ? null : () => setState(() => selected.addAll(batch)),
                    child: Text(tr('勾选匹配的可见表（${batch.length}）', 'Select visible matches (${batch.length})'))),
                TextButton(onPressed: selected.isEmpty ? null : () => setState(selected.clear),
                    child: Text(tr('全部清空', 'Clear all'))),
              ]),
              if (matches.isEmpty) Text(tr('没有匹配的工作表。', 'No matching worksheets.')),
            ])),
            SliverList(delegate: SliverChildBuilderDelegate((context, i) {
              final item = matches[i];
              final checked = selected.contains(item.sheet);
              return CheckboxListTile(
                key: ValueKey(item.index),
                controlAffinity: ListTileControlAffinity.leading,
                title: Text('#${item.index} · ${item.sheet}'),
                subtitle: Text(_visibility(item.state, widget.english)),
                selected: checked, selectedTileColor: theme.colorScheme.primaryContainer,
                value: checked,
                onChanged: !checked && selected.length >= limit ? null : (_) => setState(() {
                  if (checked) {
                    selected.remove(item.sheet);
                  } else {
                    selected.add(item.sheet);
                  }
                }),
              );
            }, childCount: matches.length)),
          ])),
          const Divider(),
          Wrap(spacing: 8, alignment: WrapAlignment.end, crossAxisAlignment: WrapCrossAlignment.center, children: [
            Text(tr('已选 ${selected.length} / $limit', '${selected.length} / $limit selected')),
            TextButton(onPressed: () => Navigator.pop(context), child: Text(tr('取消', 'Cancel'))),
            FilledButton(onPressed: selected.isEmpty ? null : () => Navigator.pop(context, [
              for (final s in widget.sheets) if (selected.contains(s.sheet)) s.sheet,
            ]), child: Text(tr('确认选择', 'Confirm selection'))),
          ]),
        ]),
      )),
    );
  }
}
