import 'package:flutter/material.dart';

import '../api.dart';
import 'import_technique.dart';

bool isSpcPath(String path) => path.toLowerCase().endsWith('.spc');

bool validTraceList(dynamic traces) {
  final seen = <int>{};
  return traces is List && traces.isNotEmpty &&
      traces.every((t) => t is Map && t['index'] is int && t['index'] >= 0 &&
          t['index'] < traces.length && seen.add(t['index']) &&
          t['grid'] is String && t['grid'].isNotEmpty);
}

/// Bind the selection to the inspected file. Never open UI from the automatic
/// inbox path or silently turn a multi-spectrum file into its first trace.
Future<Map<String, dynamic>?> selectSpc({
  required BuildContext context,
  required Api api,
  required String path,
  required String kind,
  required bool english,
  String? digest,
  ValueChanged<String>? onKindChanged,
  bool automatic = false,
  int index = 1,
  int count = 1,
}) async {
  String tr(String zh, String en) => english ? en : zh;
  if (!const {'ir', 'raman', 'uvvis'}.contains(kind)) {
    throw FormatException(tr('请为 SPC 选择红外、拉曼或 UV–Vis–NIR。', 'Choose IR, Raman or UV–Vis–NIR for SPC.'));
  }
  Future<Map> inspect(String candidate) async {
    final data = await api.postJson('/api/desktop/project/spc',
        {'path': path, 'kind': candidate}) as Map;
    final hash = data['sha256'];
    if (hash is! String || !RegExp(r'^[a-fA-F0-9]{64}$').hasMatch(hash) ||
        digest != null && hash.toLowerCase() != digest.toLowerCase()) {
      throw FormatException(tr('SPC 原件摘要不符，请刷新后重试。', 'SPC digest mismatch. Refresh the file and retry.'));
    }
    if (!validTraceList(data['traces'])) {
      throw FormatException(tr('SPC 子谱编号或网格信息不完整。', 'Missing SPC trace indices or grid identifiers.'));
    }
    return data;
  }

  if (onKindChanged != null && count == 1 && !automatic) {
    late String boundKind, boundHash;
    final selected = await showDialog<List<int>>(
      context: context, barrierDismissible: false,
      builder: (_) => TechniqueReview(
        kind: kind, english: english, load: inspect,
        builder: (data, current, control) {
          boundKind = current;
          boundHash = data['sha256'];
          return SpcImportDialog(
              data: data, english: english, index: index, count: count, technique: control);
        },
      ),
    );
    if (selected == null || !context.mounted) return null;
    onKindChanged(boundKind);
    return {'sha256': boundHash, 'indices': selected};
  }
  final data = await inspect(kind);
  if (!context.mounted) return null;
  final hash = data['sha256'];
  final traces = data['traces'];
  final warnings = data['warnings'] as List? ?? const [];
  if (traces.length == 1 && (automatic || warnings.isEmpty)) {
    return {'sha256': hash, 'indices': [traces.single['index']]};
  }
  if (automatic) {
    throw FormatException(tr('多子谱 SPC 请手动选择。', 'Select SPC spectra manually for this file.'));
  }
  final indices = await showDialog<List<int>>(
      context: context, barrierDismissible: false,
      builder: (_) => SpcImportDialog(data: data, english: english, index: index, count: count));
  if (indices == null) return null;
  return {'sha256': hash, 'indices': indices};
}

String traceDescription(Map trace, bool english, {bool opus = false}) {
  String quantity(String key) => '${trace[key]} ${trace["${key}_unit"] ?? ""}'.trim();
  return [
    if (opus) ...[
      if (trace['run'] != null) 'RUN ${trace["run"]}',
      for (final key in ['srt', 'ert'])
        if (trace[key] != null) '${key.toUpperCase()} ${trace[key]} ${trace["z_unit"] ?? ""}'.trim(),
      if (trace['csf'] != null) 'CSF ${trace["csf"]}',
    ] else if (trace['z'] != null) 'Z = ${quantity("z")}',
    if (trace['w'] != null) 'W = ${quantity("w")}',
    '${trace["first"]} → ${trace["last"]}',
    '${trace["points"]} ${english ? "points" : "点"}',
    if (trace['scans'] != null) '${english ? "Scans" : "扫描数"} ${trace["scans"]}',
    trace['encoding'],
  ].join(' · ');
}

class SpcDetails extends StatelessWidget {
  const SpcDetails({super.key, required this.info, required this.english});
  final Map info;
  final bool english;

  @override
  Widget build(BuildContext context) {
    final selected = (info['selected'] as List? ?? const []).whereType<Map>();
    final history = info['history'] as Map? ?? const {};
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      SelectableText('SPC · ${info["original_name"]}\n${info["axis"]} · ${info["signal"]}'),
      Text(english
          ? '${selected.length} of ${info["count"]} spectra selected. ZIP includes all spectra.'
          : '已选 ${selected.length} / ${info["count"]} 条子谱。ZIP 包含全部子谱。'),
      Text(english
          ? 'The UI numbers spectra and channels from 1. ZIP trace_index and selected_channel start at 0.'
          : '界面编号从 1 开始。ZIP 中的 trace_index 和 selected_channel 从 0 开始。',
          style: Theme.of(context).textTheme.bodySmall),
      for (final w in info['warnings'] as List? ?? const [])
        Text('$w', style: TextStyle(color: Theme.of(context).colorScheme.error)),
      ExpansionTile(
          tilePadding: EdgeInsets.zero,
          title: Text(english ? 'Channels and SPC indices' : '通道与原始子谱编号'),
          children: [
            for (final (i, trace) in selected.indexed)
              ListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text('${english ? "Channel" : "通道"} ${i + 1} → SPC #${trace["index"] + 1}'),
                  subtitle: SelectableText(traceDescription(trace, english))),
          ]),
      if (history.isNotEmpty)
        ExpansionTile(
            tilePadding: EdgeInsets.zero,
            title: Text(english ? 'SPC history' : 'SPC 历史记录'),
            children: [
              SelectableText([for (final e in history.entries) '${e.key} · ${e.value ?? "—"}'].join('\n')),
            ]),
      const SizedBox(height: 8),
    ]);
  }
}

class SpcImportDialog extends TraceSelectionDialog {
  const SpcImportDialog({super.key, required super.data, required super.english,
      required super.index, required super.count, super.technique});
}

/// Ordered channel assignment shared by SPC subfiles and OPUS series frames.
class TraceSelectionDialog extends StatefulWidget {
  const TraceSelectionDialog({super.key, required this.data, required this.english,
      required this.index, required this.count, this.opus = false, this.technique});
  final Widget? technique;
  final Map data;
  final bool english, opus;
  final int index, count;

  @override
  State<TraceSelectionDialog> createState() => _TraceSelectionDialogState();
}

class _TraceSelectionDialogState extends State<TraceSelectionDialog> {
  final _search = TextEditingController();
  final _grids = <String, int>{};
  final _selected = <int>[];
  final _traces = <int, Map>{};
  final _labels = <int, String>{};
  bool _review = false;
  bool _asking = false;
  String tr(String zh, String en) => widget.english ? en : zh;

  @override
  void initState() {
    super.initState();
    for (final trace in (widget.data['traces'] as List).cast<Map>()) {
      final int i = trace['index'];
      _traces[i] = trace;
      final n = _grids.putIfAbsent(trace['grid'], () => _grids.length + 1);
      _labels[i] = '#${i + 1} · ${tr("网格", "Grid")} $n · ${traceDescription(trace, widget.english, opus: widget.opus)}';
    }
    if (!widget.opus && _traces.length == 1) _selected.add(_traces.keys.single);
  }

  @override
  void dispose() {
    _search.dispose();
    super.dispose();
  }

  bool _matches(int i) => _selected.isEmpty ||
      _traces[i]!['grid'] == _traces[_selected.first]!['grid'];

  Future<void> _cancel() async {
    if (_asking) return;
    if (_selected.isNotEmpty) {
      _asking = true;
      final discard = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: Text(tr('放弃当前选择？', 'Discard your selection?')),
          content: Text(tr('已选 ${_selected.length} 项。继续选择将保留通道顺序。',
              '${_selected.length} selected. Continue to keep your channel order.')),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, true),
                child: Text(tr('放弃选择', 'Discard selection'))),
            FilledButton(onPressed: () => Navigator.pop(ctx, false),
                child: Text(tr('保留并继续', 'Keep selecting'))),
          ],
        ),
      );
      _asking = false;
      if (!mounted || discard != true) return;
    }
    Navigator.pop(context);
  }

  void _move(int from, int to) {
    setState(() {
      final item = _selected.removeAt(from);
      _selected.insert(to, item);
    });
  }

  Widget _row(int i) {
    final position = _selected.indexOf(i);
    final selected = position >= 0;
    final enabled = selected || (_selected.length < 32 && _matches(i));
    final colors = Theme.of(context).colorScheme;
    final checkbox = CheckboxListTile(
        contentPadding: const EdgeInsets.symmetric(horizontal: 6),
        controlAffinity: ListTileControlAffinity.leading,
        value: selected,
        selected: selected,
        selectedTileColor: colors.primaryContainer,
        title: Text(_labels[i]!, style: selected ? TextStyle(color: colors.onPrimaryContainer) : null),
        subtitle: selected
            ? Text(tr('导入通道 ${position + 1}', 'Channel ${position + 1}'))
            : !_matches(i) ? Text(tr('网格不同，需分批导入', 'Different grid. Import separately.')) : null,
        onChanged: !enabled ? null : (value) => setState(() {
          if (selected) {
            _selected.remove(i);
            if (_selected.isEmpty) _review = false;
          } else {
            _selected.add(i);
          }
        }));
    return Row(key: ValueKey(i), children: [
      Expanded(child: checkbox),
      if (_review) ...[
        IconButton(icon: const Icon(Icons.arrow_upward),
            tooltip: tr('前移一个通道', 'Move up'),
            onPressed: position > 0 ? () => _move(position, position - 1) : null),
        IconButton(icon: const Icon(Icons.arrow_downward),
            tooltip: tr('后移一个通道', 'Move down'),
            onPressed: position >= 0 && position < _selected.length - 1
                ? () => _move(position, position + 1) : null),
      ],
    ]);
  }

  @override
  Widget build(BuildContext context) {
    final data = widget.data;
    final theme = Theme.of(context);
    final query = _search.text.trim().toLowerCase();
    final visible = _review ? List<int>.of(_selected) : [
      for (final i in _traces.keys)
        if (query.isEmpty || _labels[i]!.toLowerCase().contains(query)) i
    ];
    final gridKnown = _selected.isNotEmpty || _grids.length == 1;
    final batch = !gridKnown || _review ? const <int>[] : visible
        .where((i) => _matches(i) && !_selected.contains(i))
        .take(32 - _selected.length).toList();
    return PopScope<List<int>>(
        canPop: _selected.isEmpty,
        onPopInvokedWithResult: (didPop, _) {
          if (!didPop) _cancel();
        },
        child: Dialog(
        insetPadding: const EdgeInsets.all(16),
        child: SizedBox(width: 830, height: 720,
            child: Padding(padding: const EdgeInsets.all(16),
                child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Text(widget.opus ? tr('选择 OPUS 序列帧', 'Select OPUS frames') : tr('选择 SPC 子谱', 'Select SPC spectra'),
              style: theme.textTheme.titleLarge),
          Text('${widget.index} / ${widget.count} · ${data["name"]} · ${data["axis"]} · ${data["signal"]}',
              maxLines: 2, overflow: TextOverflow.ellipsis, style: theme.textTheme.titleSmall),
          const Divider(),
          Expanded(child: CustomScrollView(slivers: [
            SliverToBoxAdapter(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              if (widget.technique != null) widget.technique!,
              if (widget.opus)
                Text(tr('共 ${_traces.length} 帧、${_grids.length} 个网格。每批勾选 1–32 帧，须为同一网格。按勾选顺序导入，可再次打开此谱块分批选取。帧号从 1 开始，不代表采集时间。',
                    '${_traces.length} frames on ${_grids.length} grids. Select 1–32 frames on one grid in channel order. Reopen the block for other batches. Frame numbers start at 1 and do not indicate time.'))
              else
                Text(tr('共 ${_traces.length} 条子谱、${_grids.length} 个网格。每批选 1–32 条同网格子谱，按勾选顺序导入。可重新选择同一原件分批导入。',
                  '${_traces.length} spectra on ${_grids.length} grids. Select 1–32 spectra on one grid in channel order. Reopen the original for additional batches.')),
              for (final w in data['warnings'] as List? ?? const [])
                Text('$w', style: TextStyle(color: theme.colorScheme.error)),
              if (!_review) ...[
                const SizedBox(height: 10),
                TextField(controller: _search, onChanged: (_) => setState(() {}),
                    decoration: InputDecoration(
                        labelText: widget.opus
                            ? tr('按帧号、网格、RUN、SRT、ERT、CSF 或范围筛选', 'Filter by frame, grid, RUN, SRT, ERT, CSF or range')
                            : tr('按子谱编号、网格、Z、W、范围或编码筛选', 'Filter by number, grid, Z, W, range or encoding'),
                        prefixIcon: const Icon(Icons.search),
                        suffixIcon: IconButton(
                            onPressed: () => setState(_search.clear),
                            tooltip: tr('清除筛选', 'Clear filter'), icon: const Icon(Icons.close)))),
                if (!gridKnown)
                  Text(tr('先勾选一项确定网格，再批选筛选结果。', 'Select an item to set the grid for batch selection.')),
              ],
              Wrap(spacing: 6, crossAxisAlignment: WrapCrossAlignment.center, children: [
                if (!_review)
                  OutlinedButton(
                      onPressed: batch.isEmpty ? null : () => setState(() => _selected.addAll(batch)),
                      child: Text(widget.opus
                          ? tr('加入筛选结果中同网格的 ${batch.length} 帧', 'Add ${batch.length} matching frames on this grid')
                          : tr('加入筛选结果中同网格的 ${batch.length} 条', 'Add ${batch.length} matching spectra on this grid'))),
                OutlinedButton.icon(
                    onPressed: _selected.isEmpty ? null : () => setState(() => _review = !_review),
                    icon: Icon(_review ? Icons.arrow_back : Icons.swap_vert),
                    label: Text(_review ? tr('返回列表', 'Back to list') : tr('查看已选与排序', 'Review and reorder'))),
                if (_review)
                  TextButton(onPressed: () => setState(() => _selected.sort()),
                      child: Text(tr('按原始编号排序', 'Sort by original index'))),
                TextButton(onPressed: _selected.isEmpty ? null : () => setState(() {
                  _selected.clear();
                  _review = false;
                }), child: Text(tr('清空已选', 'Clear selection'))),
              ]),
              if (visible.isEmpty) Text(widget.opus
                  ? tr('没有匹配的帧。', 'No frames match the filter.')
                  : tr('没有匹配的子谱。', 'No spectra match the filter.')),
            ])),
            SliverList(delegate: SliverChildBuilderDelegate(
                (context, index) => _row(visible[index]), childCount: visible.length)),
          ])),
          const Divider(),
          Wrap(alignment: WrapAlignment.end, spacing: 8, crossAxisAlignment: WrapCrossAlignment.center, children: [
            Text(tr('已选 ${_selected.length} / 32', '${_selected.length} / 32 selected')),
            TextButton(onPressed: _cancel, child: Text(tr('取消', 'Cancel'))),
            FilledButton(
                onPressed: _selected.isEmpty ? null : () => Navigator.pop(context, List<int>.of(_selected)),
                child: Text(tr('确认选择', 'Confirm selection'))),
          ]),
        ])))));
  }
}
