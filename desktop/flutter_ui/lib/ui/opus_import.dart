import 'package:flutter/material.dart';

import '../api.dart';
import 'spc_import.dart';
import 'import_technique.dart';

const opusPath = '/api/desktop/project/opus';
const opusKinds = {'ir', 'raman', 'uvvis'};
final _suffix = RegExp(r'\.(?:opus|[0-9]{1,6})$', caseSensitive: false);

bool isOpusPath(String path) => _suffix.hasMatch(path);

class OpusHistory extends StatelessWidget {
  const OpusHistory({super.key, required this.history, required this.english, this.expanded=false});
  final Map history;
  final bool english, expanded;

  @override
  Widget build(BuildContext context) {
    final blocks = (history['blocks'] as List? ?? const []).whereType<Map>();
    final steps = (history['steps'] as List? ?? const []).whereType<Map>();
    const names = {'Baseline':'基线校正','Smooth':'平滑','ABTR':'吸光度与透过率转换',
      'Normalize':'归一化','Derivative':'导数','StraightLine':'直线处理'};
    return ExpansionTile(
      tilePadding: EdgeInsets.zero,
      initiallyExpanded: expanded,
      title: Text(english ? 'File history · ${steps.length} recognized entries'
          : '文件历史 · 识别 ${steps.length} 条操作'),
      children: [
        Align(alignment: Alignment.centerLeft, child: SelectableText([
          english ? 'File-level entries in directory order. Verify the processing of this block independently.'
              : '按文件目录顺序列出，无法据此判定所选谱块的处理链。请与原厂记录核对。',
          for (final s in steps)
            [
              "${s['block']} #${s['entry']}",
              english ? s['operation'] : names[s['operation']] ?? s['operation'],
              for (final v in (s['parameters'] as Map).entries) '${v.key}=${v.value}'
            ].join(' · '),
          if (history['limited']==true)
            english ? 'Some history could not be read within the size or encoding limits.'
                : '部分历史超过读取上限或无法解码。',
          for (final b in blocks)
            "${b['id']} · ${b['encoding'] ?? '—'} · ${english?'Skipped':'略过'} ${b['skipped']}\nSHA-256 ${b['sha256']}",
        ].join('\n'))),
      ]);
  }
}

class OpusDetails extends StatelessWidget {
  const OpusDetails({super.key, required this.block, required this.english});
  final Map block;
  final bool english;

  @override
  Widget build(BuildContext context) {
    final settings = block['settings'] as Map? ?? {};
    final series = block['series'] as Map?;
    final selected = (series?['selected'] as List? ?? const []).whereType<Map>();
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      SelectableText([
        "OPUS · ${block['id']} · ${block['label']}",
        block['original_name'],
        if (series == null)
          "${block['points']} · ${block['start']} → ${block['end']} ${block['axis']}"
        else
          "${block['axis']} · ${block['unit']}",
      ].join('\n')),
      if (series != null) ...[
        Text(english
            ? '${selected.length} of ${series["count"]} frames selected. ZIP contains all frames in this block.'
            : '已选 ${selected.length} / ${series["count"]} 帧。ZIP 包含所选谱块的全部帧。'),
        if (series['declared'] != null)
          Text(english ? 'Declared frames · ${series["declared"]}' : '声明帧数 · ${series["declared"]}'),
        for (final w in series['warnings'] as List? ?? const [])
          Text('$w', style: TextStyle(color: Theme.of(context).colorScheme.error)),
        ExpansionTile(
            tilePadding: EdgeInsets.zero,
            title: Text(english ? 'Channel and frame numbers (from 1)' : '通道与原始帧编号（从 1 开始）'),
            children: [
              for (final (i, trace) in selected.indexed)
                ListTile(
                    contentPadding: EdgeInsets.zero,
                    title: Text('${english ? "Channel" : "通道"} ${i + 1} → OPUS #${trace["index"] + 1}'),
                    subtitle: SelectableText(traceDescription(trace, english, opus: true))),
            ]),
      ],
      if (block['history'] case final Map history)
        OpusHistory(history: history, english: english),
      for (final item in settings.entries)
        if (item.value case final Map values)
          SelectableText([
            if (english)
              item.key
            else if (item.key == 'reference')
              '参考'
            else
              '样品',
            for (final entry in values.entries) '${entry.key} ${entry.value}',
          ].join(' · ')),
      const SizedBox(height: 8),
    ]);
  }
}

/// A file may contain spectra on unrelated axes. Bind the choice to the
/// inspected bytes and never choose the first available block on the user's behalf.
class OpusImportDialog extends StatefulWidget {
  const OpusImportDialog({
    super.key,
    required this.api,
    required this.path,
    required this.kind,
    required this.english,
    required this.index,
    required this.count,
    this.onKindChanged,
  });

  final ValueChanged<String>? onKindChanged;
  final Api api;
  final String path, kind;
  final bool english;
  final int index, count;

  @override
  State<OpusImportDialog> createState() => _OpusImportDialogState();
}

class _OpusImportDialogState extends State<OpusImportDialog> {
  late String _kind = widget.kind;
  late Future<dynamic> _preview = _inspect(_kind);
  String? _selected, _digest;
  String tr(String zh, String en) => widget.english ? en : zh;

  Future<dynamic> _inspect(String kind) async {
    final data = await widget.api.postJson(opusPath, {'path': widget.path, 'kind': kind});
    final hash = data is Map ? data['sha256'] : null;
    if (hash is String && RegExp(r'^[a-fA-F0-9]{64}$').hasMatch(hash)) {
      if (_digest != null && _digest != hash.toLowerCase()) {
        throw FormatException(tr('原件已更改，请取消并重新选择文件。',
            'The original changed. Cancel and choose the file again.'));
      }
      _digest ??= hash.toLowerCase();
    }
    return data;
  }

  void _changeKind(String value) => setState(() {
    _kind = value;
    _selected = null;
    _preview = _inspect(value);
  });

  bool _validSeries(dynamic series) => series == null ||
      series is Map && validTraceList(series['traces']) &&
          series['count'] == series['traces'].length;

  Future<void> _choose(Map block, String hash, String name) async {
    final series = block['series'];
    List<int>? indices;
    if (series != null) {
      indices = await showDialog<List<int>>(
          context: context, barrierDismissible: false,
          builder: (_) => TraceSelectionDialog(
              opus: true, english: widget.english, index: widget.index, count: widget.count,
              data: {
                'name': '$name · ${block["id"]} · ${block["label"]}',
                'axis': block['axis'] ?? '', 'signal': block['unit'] ?? '',
                'traces': series['traces'], 'warnings': series['warnings'],
              }));
      if (!mounted || indices == null || _selected != block['id']) return;
    }
    widget.onKindChanged?.call(_kind);
    Navigator.pop(context, <String, dynamic>{
      'sha256': hash, 'block': block['id'],
      if (indices != null) 'indices': indices,
    });
  }

  Widget _block(Map block) {
    final colors = Theme.of(context).colorScheme;
    final id = block['id'] as String;
    final series = block['series'];
    final validSeries = _validSeries(series);
    final enabled = block['available'] == true && validSeries;
    final active = _selected == id;
    final details = [
      if (block['axis'] case final String axis when axis.isNotEmpty) axis,
      if (series is Map) tr('序列 · ${series["count"]} 帧', 'Series · ${series["count"]} frames'),
      if (series == null && block['start'] != null && block['end'] != null)
        "${block['start']} → ${block['end']}",
      if (block['points'] case final int n when n > 0 && series == null) tr('$n 点', '$n points'),
      if (block['unit'] case final String unit when unit.isNotEmpty) unit,
    ];
    final reason = !validSeries && block['available'] == true
        ? tr('序列帧索引或网格信息不完整。', 'Incomplete frame indices or grids.')
        : block['reason']?.toString().trim() ?? '';
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: Material(
        color: active ? colors.primaryContainer : colors.surface,
        shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(12),
            side: BorderSide(
                color: active ? colors.primary : colors.outlineVariant)),
        clipBehavior: Clip.antiAlias,
        child: ListTile(
          key: ValueKey('opus-block-$id'),
          enabled: enabled,
          selected: active,
          selectedColor: colors.onPrimaryContainer,
          leading: Icon(!enabled
              ? Icons.block
              : active
                  ? Icons.radio_button_checked
                  : Icons.radio_button_unchecked),
          title: Text(block['label']?.toString() ?? id),
          subtitle:
              Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text([id, ...details].join(' · ')),
            if (!enabled)
              Text(
                  reason.isEmpty
                      ? tr('当前数据类型不可用', 'Unavailable for this data type')
                      : reason,
                  style: TextStyle(color: colors.error)),
          ]),
          onTap: enabled ? () => setState(() => _selected = id) : null,
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final name = widget.path.split(RegExp(r'[/\\]')).last;
    return Dialog(
      insetPadding: const EdgeInsets.all(16),
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 620, maxHeight: 630),
        child: Padding(
          padding: const EdgeInsets.all(20),
          child: FutureBuilder<dynamic>(
            key: ObjectKey(_preview),
            future: _preview,
            builder: (context, snapshot) {
              final loading = snapshot.connectionState != ConnectionState.done;
              final data = snapshot.data;
              final info = data is Map ? data : const {};
              final hash = info['sha256'];
              final blocks = info['blocks'];
              final ids = <String>{};
              final valid = !loading && hash is String &&
                  RegExp(r'^[a-fA-F0-9]{64}$').hasMatch(hash) &&
                  blocks is List &&
                  blocks.every((b) =>
                      b is Map &&
                      b['id'] is String &&
                      b['id'].isNotEmpty &&
                      ids.add(b['id']));
              final rows = valid ? blocks.cast<Map>() : const <Map>[];
              final warnings = info['warnings'];
              final error = snapshot.hasError
                  ? snapshot.error.toString()
                  : !valid
                      ? tr('数据块列表或原件摘要不完整。',
                          'Incomplete block list or file digest.')
                      : rows.isEmpty
                          ? tr('未找到数据块。', 'No data blocks found.')
                          : null;
              final selected = rows.where((b) => b['id'] == _selected &&
                  b['available'] == true && _validSeries(b['series'])).firstOrNull;
              return Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(tr('选择 OPUS 数据块', 'Select an OPUS block'),
                        style: theme.textTheme.titleLarge),
                    const SizedBox(height: 6),
                    Text(
                        '${widget.index} / ${widget.count}  ·  ${info["name"] ?? name}',
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                        style: theme.textTheme.titleSmall),
                    if (widget.onKindChanged != null && widget.count == 1)
                      ImportTechnique(kind: _kind, english: widget.english,
                          onChanged: loading ? null : _changeKind),
                    const SizedBox(height: 12),
                    Expanded(
                        child: loading
                            ? const Center(child: CircularProgressIndicator())
                            : ListView.builder(
                                itemCount: rows.length + 1,
                                itemBuilder: (_, i) {
                                  if (i > 0) return _block(rows[i - 1]);
                                  return Padding(
                                      padding:
                                          const EdgeInsets.only(bottom: 14),
                                      child: Column(
                                          crossAxisAlignment:
                                              CrossAxisAlignment.start,
                                          children: [
                                            if (error != null)
                                              Text(error,
                                                  style: TextStyle(
                                                      color: theme
                                                          .colorScheme.error))
                                            else
                                              Text(tr(
                                                  '每个文件选一个数据块。重新导入同一文件可选择另一块，取消将放弃本批导入。',
                                                  'Select one block per file. Import the file again to choose another. Cancel discards the entire batch.')),
                                            if (info['history'] case final Map history)
                                              OpusHistory(history: history, english: widget.english),
                                            if (warnings is List)
                                              for (final warning in warnings)
                                                Padding(
                                                    padding:
                                                        const EdgeInsets.only(
                                                            top: 8),
                                                    child: Text(
                                                        warning.toString(),
                                                        style: TextStyle(
                                                            color: theme
                                                                .colorScheme
                                                                .error))),
                                          ]));
                                })),
                    const SizedBox(height: 8),
                    Align(
                        alignment: Alignment.centerRight,
                        child: Wrap(spacing: 8, children: [
                          TextButton(
                              onPressed: () => Navigator.pop(context),
                              child: Text(tr('取消', 'Cancel'))),
                          FilledButton(
                              onPressed: !valid || selected == null
                                  ? null
                                  : () => _choose(selected, hash, info['name'] ?? name),
                              child: Text(selected?['series'] != null
                                  ? tr('选择序列帧', 'Select frames')
                                  : tr('使用此数据块', 'Use this block'))),
                        ])),
                  ]);
            },
          ),
        ),
      ),
    );
  }
}
