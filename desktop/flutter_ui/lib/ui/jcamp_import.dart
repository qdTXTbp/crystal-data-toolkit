import 'package:flutter/material.dart';

import '../api.dart';
import 'import_technique.dart';

const jcampKinds = {'xrd', 'ir', 'raman', 'uvvis'};
final _suffix = RegExp(r'\.(?:jdx|dx)$', caseSensitive: false);

bool isJcampPath(String path) => _suffix.hasMatch(path);

String jcampHint(bool english) => english
    ? 'JCAMP-DX (.jdx / .dx) · Review the axis and signal, then select one block. Import again for other blocks.'
    : 'JCAMP-DX（.jdx / .dx）请核对横轴和信号后选一个数据块。可再次导入同一原件，另选其他块。';

Future<Map<String, String>?> selectJcamp({
  required BuildContext context,
  required Api api,
  required String path,
  required String kind,
  required bool english,
  String? digest,
  ValueChanged<String>? onKindChanged,
  int index = 1,
  int count = 1,
}) async {
  String tr(String zh, String en) => english ? en : zh;
  if (!jcampKinds.contains(kind)) {
    throw FormatException(tr('请为 JCAMP-DX 选择红外、拉曼、UV–Vis–NIR 或粉末 XRD。',
        'Choose IR, Raman, UV–Vis–NIR or powder XRD for JCAMP-DX.'));
  }
  Future<Map> inspect(String candidate) async {
    final data = await api.postJson('/api/desktop/project/jcamp',
        {'path': path, 'kind': candidate}) as Map;
    final hash = data['sha256'];
    if (hash is! String || !RegExp(r'^[0-9a-fA-F]{64}$').hasMatch(hash) ||
        digest != null && hash.toLowerCase() != digest.toLowerCase()) {
      throw FormatException(tr('JCAMP-DX 原件摘要不符，请刷新后重试。',
          'JCAMP-DX file digest mismatch. Refresh and retry.'));
    }
    final ids = <String>{};
    final blocks = data['blocks'];
    if (blocks is! List || blocks.isEmpty ||
        !blocks.every((b) => b is Map && b['id'] is String &&
            b['id'].isNotEmpty && ids.add(b['id']))) {
      throw FormatException(tr('JCAMP-DX 数据块列表不完整或编号重复。',
          'Missing JCAMP-DX blocks or duplicate block IDs.'));
    }
    return data;
  }

  final switchable = onKindChanged != null && count == 1;
  final fixed = switchable ? null : await inspect(kind);
  if (!context.mounted) return null;
  late String boundKind, boundHash;
  Widget select(Map data, String candidate, Widget? control) {
    boundKind = candidate;
    boundHash = data['sha256'];
    return JcampImportDialog(data: data, kind: candidate, technique: control,
        english: english, index: index, count: count);
  }

  final id = await showDialog<String>(
      context: context, barrierDismissible: false,
      builder: (_) => fixed == null
          ? TechniqueReview(kind: kind, english: english, allowXrd: true,
              load: inspect, builder: select)
          : select(fixed, kind, null));
  if (id == null || !context.mounted) return null;
  onKindChanged?.call(boundKind);
  return {'block': id, 'sha256': boundHash};
}

String _title(Map block, bool english) {
  final title = block['title']?.toString().trim() ?? '';
  return '${block["id"]} · ${title.isEmpty ? (english ? "Untitled" : "未命名") : title}';
}

String _description(Map block, bool english) {
  String tr(String zh, String en) => english ? en : zh;
  String field(String key) {
    final value = block[key]?.toString().trim() ?? '';
    return value.isEmpty ? tr('未声明', 'Unspecified') : value;
  }
  return [
    [field('data_type'), field('format'), field('encoding')].join(' · '),
    [
      '${tr("横轴", "Axis")} · ${field("axis")}',
      if (block['first'] != null && block['last'] != null) '${block["first"]} → ${block["last"]}',
      if (block['points'] case final int n when n > 0) tr('$n 点', '$n points'),
    ].join(' · '),
    '${tr("信号", "Signal")} · ${field("signal")}',
  ].join('\n');
}

class JcampDetails extends StatelessWidget {
  const JcampDetails({super.key, required this.block, required this.english});
  final Map block;
  final bool english;

  @override
  Widget build(BuildContext context) {
    final count = block['count'];
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text('JCAMP-DX · ${english ? "$count blocks" : "共 $count 块"}',
          style: Theme.of(context).textTheme.titleSmall),
      SelectableText([
        block['original_name'], _title(block, english), _description(block, english),
        if (block['sha256'] != null) 'SHA-256 ${block["sha256"]}',
      ].join('\n')),
      for (final warning in block['warnings'] as List? ?? const [])
        Text('$warning', style: TextStyle(color: Theme.of(context).colorScheme.error)),
      const SizedBox(height: 8),
    ]);
  }
}

class JcampImportDialog extends StatefulWidget {
  const JcampImportDialog({super.key, required this.data, required this.kind,
      required this.english, required this.index, required this.count, this.technique});
  final Widget? technique;
  final Map data;
  final String kind;
  final bool english;
  final int index, count;

  @override
  State<JcampImportDialog> createState() => _JcampImportDialogState();
}

class _JcampImportDialogState extends State<JcampImportDialog> {
  late final List<Map> _blocks = (widget.data['blocks'] as List).cast<Map>();
  String? _selected;
  String tr(String zh, String en) => widget.english ? en : zh;

  @override
  void initState() {
    super.initState();
    // Only preselect an unambiguous single spectrum. A multi-block file always
    // needs an explicit choice, even when just one block matches the technique.
    if (_blocks.length == 1 && _blocks.single['available'] == true) {
      _selected = _blocks.single['id'];
    }
  }

  Widget _row(Map block) {
    final colors = Theme.of(context).colorScheme;
    final String id = block['id'];
    final enabled = block['available'] == true;
    final selected = id == _selected;
    final reason = block['reason']?.toString().trim() ?? '';
    return Card(
        margin: const EdgeInsets.only(bottom: 10),
        color: selected ? colors.primaryContainer : colors.surface,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12),
            side: BorderSide(color: selected ? colors.primary : colors.outlineVariant)),
        clipBehavior: Clip.antiAlias,
        child: ListTile(
            key: ValueKey('jcamp-block-$id'),
            enabled: enabled,
            selected: selected,
            selectedColor: colors.onPrimaryContainer,
            leading: Icon(!enabled ? Icons.block :
                selected ? Icons.radio_button_checked : Icons.radio_button_unchecked),
            title: Text(_title(block, widget.english)),
            subtitle: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(_description(block, widget.english)),
              if (!enabled)
                Text(reason.isEmpty ? tr('此块不适用于当前技术。', 'Unavailable for this technique.') : reason,
                    style: TextStyle(color: colors.error)),
              for (final warning in block['warnings'] as List? ?? const [])
                Text('$warning', style: TextStyle(color: colors.error)),
            ]),
            onTap: enabled ? () => setState(() => _selected = id) : null));
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final available = _blocks.where((b) => b['available'] == true).length;
    final kind = switch (widget.kind) {
      'xrd' => 'XRD · 2θ (°)',
      'uvvis' => 'UV–Vis–NIR · nm',
      'ir' => tr('红外 · cm⁻¹', 'IR · cm⁻¹'),
      _ => tr('拉曼 · cm⁻¹', 'Raman · cm⁻¹'),
    };
    return Dialog(
        insetPadding: const EdgeInsets.all(16),
        child: SizedBox(width: 690, height: 650,
            child: Padding(padding: const EdgeInsets.all(18),
                child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Text(tr('JCAMP-DX 数据块预览', 'JCAMP-DX block preview'),
              style: theme.textTheme.titleLarge),
          Text('${widget.index} / ${widget.count} · ${widget.data["name"]} · $kind',
              maxLines: 2, overflow: TextOverflow.ellipsis, style: theme.textTheme.titleSmall),
          const SizedBox(height: 8),
          Expanded(child: ListView.builder(
              itemCount: _blocks.length + 1,
              itemBuilder: (_, i) {
                if (i > 0) return _row(_blocks[i - 1]);
                return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  if (widget.technique != null) widget.technique!,
                  Text(jcampHint(widget.english)),
                  if (available == 0)
                    Text(tr('没有可用的数据块，请核对技术和横轴。', 'No compatible block. Check the technique and axis.'),
                        style: TextStyle(color: theme.colorScheme.error)),
                  for (final w in widget.data['warnings'] as List? ?? const [])
                    Text('$w', style: TextStyle(color: theme.colorScheme.error)),
                  const SizedBox(height: 10),
                ]);
              })),
          Wrap(spacing: 8, alignment: WrapAlignment.end,
              crossAxisAlignment: WrapCrossAlignment.center, children: [
            Text(tr('可用 $available / ${_blocks.length} 块', '$available / ${_blocks.length} available')),
            TextButton(onPressed: () => Navigator.pop(context), child: Text(tr('取消', 'Cancel'))),
            FilledButton(onPressed: _selected == null ? null : () => Navigator.pop(context, _selected),
                child: Text(_selected == null ? tr('使用此数据块', 'Use this block')
                    : tr('使用数据块 $_selected', 'Use block $_selected'))),
          ]),
        ]))));
  }
}
