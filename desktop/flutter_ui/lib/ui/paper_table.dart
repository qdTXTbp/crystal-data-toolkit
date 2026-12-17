import 'package:flutter/material.dart';
import '../api.dart';

/// Table settings refer to result IDs, never to a mutable editor buffer.
class PaperTableDialog extends StatefulWidget {
  const PaperTableDialog(
      {super.key,
      required this.api,
      required this.project,
      required this.record,
      required this.records,
      required this.assets});
  final Api api;
  final String project;
  final Map record;
  final List records, assets;

  @override
  State<PaperTableDialog> createState() => _PaperTableDialogState();
}

class _PaperTableDialogState extends State<PaperTableDialog> {
  bool get revising => widget.record['operation'] == 'paper_table';
  late final Map previous = revising ? widget.record['params'] : {};
  late final ids =
      List<String>.from(previous['sources'] ?? [widget.record['id']]);
  late final labels = Map<String, String>.from(previous['labels'] ?? {});
  late final title = TextEditingController(text: previous['title'] ?? '样品分析结果');
  late final note = TextEditingController(text: previous['note'] ?? '');
  late String mode = previous['mode'] ?? 'separate';
  late int digits = previous['digits'] ?? 2;
  final columns = <String, Map<String, dynamic>>{};
  final selected = <String>[];
  Map? preview;
  String error = '';
  bool busy = false;
  late final Map<String, Map> byId = {
    for (final r in widget.records) r['id']: r
  };
  late final Map<String, String> names = {
    for (final a in widget.assets) a['id']: a['name']
  };

  @override
  void initState() {
    super.initState();
    for (final f in previous['fields'] ?? []) {
      selected.add(f['key']);
      columns[f['key']] = Map<String, dynamic>.from(f);
    }
    submit(false);
  }

  @override
  void dispose() {
    title.dispose();
    note.dispose();
    super.dispose();
  }

  void edit([VoidCallback? fn]) {
    if (busy) return;
    setState(() {
      preview = null;
      error = '';
      fn?.call();
    });
  }

  Map<String, dynamic> spec() => {
        'sources': ids.toList(),
        'labels': {
          for (final id in ids)
            if (labels.containsKey(id)) id: labels[id]
        },
        'mode': mode,
        'digits': digits,
        'title': title.text,
        'note': note.text,
        if (columns.isNotEmpty)
          'fields': [
            for (final k in selected)
              {
                'key': k,
                'alias': columns[k]!['alias'] ?? '',
                'decimals': columns[k]!['decimals']
              }
          ]
      };

  Future<void> submit(bool save) async {
    if (busy) return;
    setState(() {
      busy = true;
      error = '';
    });
    try {
      final key = {'project': widget.project, 'asset': widget.record['asset']};
      if (save) {
        final reply =
            await widget.api.postJson('/api/desktop/project/analyze', {
          ...key,
          'operation': 'paper_table',
          'options': spec(),
          if (revising) 'parent': widget.record['id']
        });
        if (mounted) Navigator.pop(context, Map<String, dynamic>.from(reply));
      } else {
        final result = await widget.api
            .postJson('/api/desktop/tables/paper', {...key, ...spec()});
        if (!mounted) return;
        final first = columns.isEmpty;
        for (final f in result['fields']) {
          final k = f['key'];
          if (first) selected.add(k);
          columns[k] = {...f, ...?columns[k]};
        }
        labels.addAll(Map<String, String>.from(result['labels']));
        preview = result;
      }
    } catch (e) {
      if (mounted) {
        error = e.toString();
        preview = null;
      }
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  String source(String id) {
    final r = byId[id];
    return '${names[r?['asset']] ?? id} · v${r?['params']?['provenance']?['version'] ?? "?"} · ${r?['created'] ?? ''}';
  }

  Future<void> rename(String id, {bool column = false}) async {
    String text = column ? columns[id]!['alias'] ?? '' : labels[id] ?? '';
    final result = await showDialog<String>(
        context: context,
        builder: (ctx) => AlertDialog(
                title: Text(column ? '修改列名' : '样品显示名'),
                content: TextFormField(
                    initialValue: text,
                    autofocus: true,
                    maxLength: column ? 60 : 80,
                    decoration: InputDecoration(
                        helperText: column ? '保留原单位。留空恢复默认列名。' : '留空使用文件名和版本。'),
                    onChanged: (v) => text = v),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(ctx),
                      child: const Text('取消')),
                  FilledButton(
                      onPressed: () => Navigator.pop(ctx, text.trim()),
                      child: const Text('确定'))
                ]));
    if (!mounted || result == null) return;
    edit(() {
      if (column) {
        columns[id]!['alias'] = result;
      } else if (result.isEmpty) {
        labels.remove(id);
      } else {
        labels[id] = result;
      }
    });
  }

  Widget sources() {
    final candidates = byId.keys
        .where((id) =>
            byId[id]!['operation'] == byId[ids.first]?['operation'] &&
            !ids.contains(id))
        .toList();
    return ListView(children: [
      Text('已选 ${ids.length} / 32 · 首项为当前来源',
          style: Theme.of(context).textTheme.titleSmall),
      for (final (i, id) in ids.indexed)
        ListTile(
            dense: true,
            contentPadding: EdgeInsets.zero,
            title: Text(labels[id] ?? source(id)),
            subtitle: Text(source(id)),
            onTap: () => rename(id),
            trailing: Row(mainAxisSize: MainAxisSize.min, children: [
              if (i > 1)
                IconButton(
                    tooltip: '上移样品',
                    onPressed: () =>
                        edit(() => ids.insert(i - 1, ids.removeAt(i))),
                    icon: const Icon(Icons.arrow_upward)),
              if (i > 0)
                IconButton(
                    tooltip: '移除样品',
                    onPressed: () => edit(() {
                          ids.remove(id);
                          labels.remove(id);
                        }),
                    icon: const Icon(Icons.remove_circle_outline))
            ])),
      const Divider(),
      const Text('添加同方法结果 · 按选择顺序合并'),
      for (final id in candidates)
        ListTile(
            dense: true,
            contentPadding: EdgeInsets.zero,
            key: ValueKey('paper-source-$id'),
            title: Text(source(id)),
            trailing: const Icon(Icons.add),
            onTap: ids.length >= 32 ? null : () => edit(() => ids.add(id))),
    ]);
  }

  bool pairedField(Map? column) {
    if (column == null || mode == 'separate') return false;
    return column[mode == 'sheet' ? 'uncertainty' : 'error'] != null;
  }

  Widget field(String k) {
    final f = columns[k]!;
    final i = selected.indexOf(k);
    final merged = selected
        .any((key) => pairedField(columns[key]) && columns[key]?['error'] == k);
    final paired = pairedField(f);
    return Row(children: [
      Checkbox(
          value: i >= 0,
          onChanged: (v) => edit(() {
                if (v == true) {
                  selected.add(k);
                } else {
                  selected.remove(k);
                }
              })),
      Expanded(
          child: TextButton(
              onPressed: () => rename(k, column: true),
              child: Text(
                  (f['alias'] ?? '').isEmpty ? f['heading'] ?? k : f['alias'],
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis))),
      if (merged || paired)
        SizedBox(width: 92, child: Text(merged ? '并入估计值' : '按误差取位'))
      else
        DropdownButton<int>(
            value: f['decimals'] ?? -1,
            onChanged: (v) => edit(() => f['decimals'] = v == -1 ? null : v),
            items: [
              for (int n = -1; n <= 12; n++)
                DropdownMenuItem(value: n, child: Text(n < 0 ? '原值' : '$n 位小数'))
            ]),
      IconButton(
          tooltip: '左移列',
          onPressed: i > 0
              ? () => edit(() => selected.insert(i - 1, selected.removeAt(i)))
              : null,
          icon: const Icon(Icons.arrow_upward)),
      IconButton(
          tooltip: '右移列',
          onPressed: i >= 0 && i < selected.length - 1
              ? () => edit(() => selected.insert(i + 1, selected.removeAt(i)))
              : null,
          icon: const Icon(Icons.arrow_downward)),
    ]);
  }

  Widget settings() => ListView(children: [
        const Text('点击列名可改名，箭头调整列顺序。'),
        Wrap(spacing: 6, children: [
          for (final e in {
            'separate': '分列',
            'bracket': '括号',
            'plusminus': '±',
            if (mode == 'sheet' ||
                columns.values.any((v) => v['uncertainty'] != null))
              'sheet': '沿用数据表'
          }.entries)
            ChoiceChip(
                label: Text(e.value),
                selected: mode == e.key,
                onSelected: (_) => edit(() => mode = e.key)),
          if (mode == 'bracket' || mode == 'plusminus')
            for (final n in [1, 2])
              ChoiceChip(
                  selected: digits == n,
                  label: Text('误差 $n 位有效数字'),
                  onSelected: (_) => edit(() => digits = n))
        ]),
        if (mode == 'sheet')
          const Text('仅合并已设置不确定度的列，按各列格式取位。合并的样品须使用相同规则。')
        else if (mode != 'separate')
          const Text('合并对应误差列，缺失误差只显示估计值。'),
        for (final k in [
          ...selected,
          ...columns.keys.where((k) => !selected.contains(k))
        ])
          field(k)
      ]);

  Widget sample() {
    if (preview == null)
      return Center(child: Text(busy ? '正在核对结果版本…' : '修改后请更新预览'));
    final data = preview!;
    final head = data['headings'] as List;
    final rows = data['rows'] as List;
    final line =
        BorderSide(color: Theme.of(context).colorScheme.onSurface, width: 1.4);
    return SingleChildScrollView(
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text('${title.text} · 预览 ${rows.length} / ${data["count"]} 行',
          style: Theme.of(context).textTheme.titleMedium),
      SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          child: Table(
              defaultColumnWidth: const IntrinsicColumnWidth(),
              border: TableBorder(top: line, bottom: line),
              children: [
                for (final row in [null, ...rows])
                  TableRow(
                      decoration: row == null
                          ? BoxDecoration(
                              border: Border(bottom: line.copyWith(width: .8)))
                          : null,
                      children: [
                        for (final k in head)
                          Padding(
                              padding: const EdgeInsets.symmetric(
                                  horizontal: 10, vertical: 6),
                              child: SelectableText(
                                  row == null ? k : row[k].toString(),
                                  textAlign: k == head.first
                                      ? TextAlign.left
                                      : TextAlign.right,
                                  style: TextStyle(
                                      fontWeight: row == null
                                          ? FontWeight.bold
                                          : FontWeight.normal)))
                      ])
              ])),
      if (note.text.isNotEmpty) Text(note.text),
      for (final w in data['warnings'])
        Text('需复核 · $w',
            style: TextStyle(color: Theme.of(context).colorScheme.error))
    ]));
  }

  @override
  Widget build(BuildContext context) => PopScope(
      canPop: !busy,
      child: Dialog(
          insetPadding: const EdgeInsets.all(12),
          child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(children: [
                Row(children: [
                  Text('论文三线表', style: Theme.of(context).textTheme.titleLarge),
                  const SizedBox(width: 24),
                  Expanded(
                      child: TextField(
                          controller: title,
                          enabled: !busy,
                          decoration: const InputDecoration(labelText: '表题'),
                          onChanged: (_) => edit())),
                  const SizedBox(width: 10),
                  Expanded(
                      child: TextField(
                          controller: note,
                          enabled: !busy,
                          decoration: const InputDecoration(labelText: '表注'),
                          onChanged: (_) => edit()))
                ]),
                if (busy) const LinearProgressIndicator(),
                Expanded(
                    flex: 5,
                    child: AbsorbPointer(
                        absorbing: busy,
                        child: Row(children: [
                          Expanded(flex: 4, child: sources()),
                          const VerticalDivider(),
                          Expanded(flex: 6, child: settings())
                        ]))),
                const Divider(),
                Expanded(flex: 4, child: sample()),
                if (error.isNotEmpty)
                  Text(error,
                      style: TextStyle(
                          color: Theme.of(context).colorScheme.error)),
                Row(children: [
                  Expanded(child: Text('保存为独立结果，再通过「出版图表」导出。')),
                  TextButton(
                      onPressed: busy ? null : () => Navigator.pop(context),
                      child: const Text('取消')),
                  OutlinedButton(
                      onPressed: busy ? null : () => submit(false),
                      child: const Text('更新预览')),
                  FilledButton(
                      onPressed:
                          busy || preview == null ? null : () => submit(true),
                      child: const Text('保存三线表'))
                ])
              ]))));
}
