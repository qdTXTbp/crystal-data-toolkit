import 'package:flutter/material.dart';
import '../api.dart';

String pointOf(Map asset) => (asset['metadata']?['conditions']?['point'] ??
        asset['metadata']?['observation']?['测点'] ??
        '未标注')
    .toString();
String runOf(Map asset) => (asset['metadata']?['conditions']?['run'] ??
        asset['metadata']?['observation']?['测次'] ??
        '未标注')
    .toString();

class SampleTree extends StatelessWidget {
  const SampleTree(
      {super.key,
      required this.assets,
      required this.records,
      required this.current,
      required this.result,
      required this.methods,
      required this.busy,
      required this.select,
      required this.open});
  final List<Map<String, dynamic>> assets;
  final List records;
  final Map<String, String> methods;
  final String? current, result;
  final bool busy;
  final ValueChanged<String> select, open;

  @override
  Widget build(BuildContext context) {
    String digestPrefix(Object? value) =>
        value is String && value.length >= 8 ? value.substring(0, 8) : '—';
    final points = <String, Map<String, List<Map>>>{};
    final versions = <String, List<Map>>{};
    for (final asset in assets) {
      final runs = points.putIfAbsent(pointOf(asset), () => {});
      runs.putIfAbsent(runOf(asset), () => []).add(asset);
    }
    for (final r in records) {
      versions.putIfAbsent(r['asset'], () => []).add(r);
    }
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      for (final point in points.entries)
        ExpansionTile(
            key: ValueKey((
              point.key,
              point.value.values.expand((v) => v).any((a) => a['id'] == current)
            )),
            initiallyExpanded: point.value.values
                .expand((v) => v)
                .any((a) => a['id'] == current),
            tilePadding: EdgeInsets.zero,
            dense: true,
            title: Text('测点 · ${point.key}'),
            children: [
              for (final run in point.value.entries)
                Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Text('测次 ${run.key}',
                          style: Theme.of(context).textTheme.labelMedium),
                      for (final a in run.value) ...[
                        ListTile(
                            key: ValueKey<String>(a['id']),
                            dense: true,
                            contentPadding:
                                const EdgeInsets.symmetric(horizontal: 8),
                            title: Text(a['name'],
                                maxLines: 2, overflow: TextOverflow.ellipsis),
                            subtitle: Text(
                                '${a["kind"]} · ${digestPrefix(a["sha256"])} · ${versions[a["id"]]?.length ?? 0} 版'),
                            selected: current == a['id'],
                            selectedTileColor: Theme.of(context)
                                .colorScheme
                                .secondaryContainer,
                            onTap: busy ? null : () => select(a['id'])),
                        if (current == a['id'])
                          for (final r in versions[a['id']] ?? const <Map>[])
                            ListTile(
                                key: ValueKey<String>(r['id']),
                                dense: true,
                                selected: r['id'] == result,
                                leading: const Icon(
                                    Icons.subdirectory_arrow_right,
                                    size: 16),
                                minLeadingWidth: 14,
                                title: Text(
                                    '${methods[r["operation"]] ?? r["operation"]} · v${r["params"]?["provenance"]?["version"] ?? "?"}'),
                                subtitle: Text(r['created'].toString()),
                                onTap: busy ? null : () => open(r['id'])),
                      ]
                    ])
            ])
    ]);
  }
}

class SourceView extends StatefulWidget {
  const SourceView(
      {super.key,
      required this.api,
      required this.project,
      required this.asset});
  final Api api;
  final String project, asset;
  @override
  State<SourceView> createState() => _SourceViewState();
}

class _SourceViewState extends State<SourceView> {
  int offset = 0;
  late Future<Map> page = load();
  Future<Map> load() async {
    final data = await widget.api.postJson('/api/desktop/project/source',
        {'project': widget.project, 'asset': widget.asset, 'offset': offset});
    if (data['project'] != widget.project || data['asset'] != widget.asset) {
      throw const FormatException('原件已切换，请重新选择。');
    }
    return data as Map;
  }

  void move(int step) => setState(() {
        offset += step;
        page = load();
      });

  @override
  Widget build(BuildContext context) => FutureBuilder<Map>(
      future: page,
      builder: (context, snap) {
        if (snap.connectionState != ConnectionState.done)
          return const LinearProgressIndicator();
        if (snap.hasError) return SelectableText('原件预览失败 · ${snap.error}');
        final data = snap.requireData;
        if (data['cell'] != null || data['fields'] != null) {
          final fields = (data['cell'] ?? data['fields']) as Map;
          final details = Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                for (final e in fields.entries)
                  SelectableText('${e.key}   ${e.value ?? "—"}')
              ]);
          if (data['sites'] == null) return details;
          final formatted = RecordTable(rows: data['sites']);
          return LayoutBuilder(
              builder: (_, box) => box.maxWidth >= 540
                  ? Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                          SizedBox(width: 185, child: details),
                          Expanded(child: formatted)
                        ])
                  : Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [details, formatted]));
        }
        final rows = data['rows'] as List;
        return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(data['note']),
          Wrap(crossAxisAlignment: WrapCrossAlignment.center, children: [
            IconButton(
                tooltip: '上一页',
                onPressed: offset > 0 ? () => move(-50) : null,
                icon: const Icon(Icons.chevron_left)),
            Text('第 ${offset ~/ 50 + 1} 页'),
            IconButton(
                tooltip: '下一页',
                onPressed: data['more'] == true ? () => move(50) : null,
                icon: const Icon(Icons.chevron_right))
          ]),
          SelectionArea(
              child: SingleChildScrollView(
                  scrollDirection: Axis.horizontal,
                  child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        for (final row in rows)
                          Row(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                SizedBox(
                                    width: 68,
                                    child: Text('#${row[0]}',
                                        style: Theme.of(context)
                                            .textTheme
                                            .labelSmall)),
                                for (final value in row[1])
                                  SizedBox(
                                      width: 132,
                                      child: Padding(
                                          padding: const EdgeInsets.only(
                                              right: 8, bottom: 6),
                                          child: Text(value)))
                              ])
                      ])))
        ]);
      });
}

class RecordTable extends StatefulWidget {
  const RecordTable(
      {super.key, required this.rows, this.selectedIndex, this.onSelectRow, this.columnLabel});
  final List rows;
  final int? selectedIndex;
  final ValueChanged<int>? onSelectRow;
  final String Function(String)? columnLabel;
  @override
  State<RecordTable> createState() => _RecordTableState();
}

class _RecordTableState extends State<RecordTable> {
  int offset = 0;
  @override
  Widget build(BuildContext context) {
    final rows = widget.rows;
    if (rows.isEmpty) return const Text('此结果没有表格行。');
    final keys = rows.expand((r) => (r as Map).keys).toSet().toList();
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Wrap(crossAxisAlignment: WrapCrossAlignment.center, children: [
        IconButton(
            onPressed: offset > 0 ? () => setState(() => offset -= 30) : null,
            icon: const Icon(Icons.chevron_left)),
        Text(
            '${offset + 1}–${(offset + 30).clamp(0, rows.length)} / ${rows.length}'),
        IconButton(
            onPressed: offset + 30 < rows.length
                ? () => setState(() => offset += 30)
                : null,
            icon: const Icon(Icons.chevron_right))
      ]),
      SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          child:
              DataTable(showCheckboxColumn: false, columnSpacing: 18, columns: [
            for (final k in keys)
              DataColumn(label: Text(widget.columnLabel?.call(k.toString()) ?? k.toString()))
          ], rows: [
            for (final (i, row) in rows.skip(offset).take(30).indexed)
              DataRow(
                selected: widget.selectedIndex == offset + i,
                onSelectChanged: widget.onSelectRow == null
                    ? null
                    : (_) => widget.onSelectRow!(offset + i),
                cells: [
                  for (final k in keys)
                    DataCell(SelectableText(row[k]?.toString() ?? '—',
                        onTap: widget.onSelectRow == null
                            ? null
                            : () => widget.onSelectRow!(offset + i)))
                ],
              )
          ]))
    ]);
  }
}
