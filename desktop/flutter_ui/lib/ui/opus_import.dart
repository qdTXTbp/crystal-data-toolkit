import 'package:flutter/material.dart';

import '../api.dart';

const opusPath = '/api/desktop/project/opus';
const opusKinds = {'ir', 'raman', 'uvvis'};
final _suffix = RegExp(r'\.(?:opus|[0-9]{1,6})$', caseSensitive: false);

bool isOpusPath(String path) => _suffix.hasMatch(path);

class OpusDetails extends StatelessWidget {
  const OpusDetails({super.key, required this.block, required this.english});
  final Map block;
  final bool english;

  @override
  Widget build(BuildContext context) {
    final settings = block['settings'] as Map? ?? {};
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      SelectableText("OPUS · ${block['id']} · ${block['label']}\n"
          "${block['original_name']}\n"
          "${block['points']} · ${block['start']} → ${block['end']} ${block['axis']}"),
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
  });

  final Api api;
  final String path, kind;
  final bool english;
  final int index, count;

  @override
  State<OpusImportDialog> createState() => _OpusImportDialogState();
}

class _OpusImportDialogState extends State<OpusImportDialog> {
  late final Future<dynamic> _preview =
      widget.api.postJson(opusPath, {'path': widget.path, 'kind': widget.kind});
  String? _selected;
  String tr(String zh, String en) => widget.english ? en : zh;

  Widget _block(Map block) {
    final colors = Theme.of(context).colorScheme;
    final id = block['id'] as String;
    final enabled = block['available'] == true;
    final active = _selected == id;
    final details = [
      if (block['axis'] case final String axis when axis.isNotEmpty) axis,
      if (block['start'] != null && block['end'] != null)
        "${block['start']} → ${block['end']}",
      if (block['points'] case final int n when n > 0) tr('$n 点', '$n points'),
      if (block['unit'] case final String unit when unit.isNotEmpty) unit,
    ];
    final reason = block['reason']?.toString().trim() ?? '';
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
            future: _preview,
            builder: (context, snapshot) {
              final loading = snapshot.connectionState != ConnectionState.done;
              final data = snapshot.data;
              final info = data is Map ? data : const {};
              final hash = info['sha256'];
              final blocks = info['blocks'];
              final ids = <String>{};
              final valid = hash is String &&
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
              final selected = _selected;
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
                                  : () => Navigator.pop(
                                          context, <String, String>{
                                        'sha256': hash,
                                        'block': selected
                                      }),
                              child: Text(tr('使用此数据块', 'Use this block'))),
                        ])),
                  ]);
            },
          ),
        ),
      ),
    );
  }
}
